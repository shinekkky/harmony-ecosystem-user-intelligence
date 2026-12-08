from pathlib import Path

import pytest

from harmony_intelligence.generation.config import (
    GenerationConfigError,
    load_generation_config,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"


@pytest.mark.parametrize("profile", ["small", "medium", "large", "anomaly"])
def test_all_profiles_load(profile: str) -> None:
    config = load_generation_config(CONFIGS / f"generation_{profile}.toml")
    assert config.profile == profile
    assert config.timezone == "Asia/Shanghai"
    assert config.window_days >= 1
    assert config.observation_cutoff >= config.window_end
    assert config.config_sha256


def test_activity_distribution_and_ranges() -> None:
    config = load_generation_config(CONFIGS / "generation_small.toml")
    assert abs(sum(config.activity_distribution.values()) - 1.0) < 1e-9
    assert set(config.sessions_per_day) == {"power", "regular", "casual", "dormant"}
    assert all(low <= high for low, high in config.sessions_per_day.values())


def test_clean_profile_rejects_invalid_ratio(tmp_path: Path) -> None:
    text = (CONFIGS / "generation_small.toml").read_text(encoding="utf-8")
    broken = tmp_path / "broken.toml"
    broken.write_text(
        text.replace("invalid_event_ratio = 0.0", "invalid_event_ratio = 0.1"), encoding="utf-8"
    )
    with pytest.raises(GenerationConfigError, match="invalid_event_ratio"):
        load_generation_config(broken)


def test_cutoff_must_leave_late_room(tmp_path: Path) -> None:
    text = (CONFIGS / "generation_small.toml").read_text(encoding="utf-8")
    broken = tmp_path / "broken.toml"
    broken.write_text(
        text.replace(
            "observation_cutoff = 2026-02-06T00:00:00+08:00",
            "observation_cutoff = 2026-02-02T00:00:00+08:00",
        ),
        encoding="utf-8",
    )
    with pytest.raises(GenerationConfigError, match="72h"):
        load_generation_config(broken)
