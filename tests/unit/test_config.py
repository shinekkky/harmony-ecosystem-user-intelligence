from datetime import date
from pathlib import Path

import pytest

from harmony_intelligence.common.config import load_config

CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "config.toml"


def test_default_profile_is_synthetic_and_reproducible(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HARMONY_ENV", raising=False)
    config = load_config(CONFIG_PATH)
    assert config.environment == "development"
    assert (config.seed, config.window_start, config.window_days, config.user_count) == (
        20261207, date(2026, 1, 1), 90, 1000,
    )
    assert config.source == "synthetic"
    assert config == load_config(CONFIG_PATH)


def test_explicit_environment_overrides_process(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARMONY_ENV", "production")
    assert load_config(CONFIG_PATH).environment == "production"
    config = load_config(CONFIG_PATH, environment="test")
    assert (config.environment, config.seed, config.user_count) == ("test", 7, 3)


def test_unknown_environment_does_not_fall_back() -> None:
    with pytest.raises(ValueError, match="Unsupported environment"):
        load_config(CONFIG_PATH, environment="staging")


@pytest.mark.parametrize(
    ("key", "value"),
    [("seed", "true"), ("window_days", "0"), ("window_days", "9999999999"), ("user_count", "-1")],
)
def test_invalid_parameters_fail(tmp_path: Path, key: str, value: str) -> None:
    fields = {"seed": "1", "window_start": "2026-01-01", "window_days": "7", "user_count": "3"}
    fields[key] = value
    config = tmp_path / "config.toml"
    settings = "\n".join(f"{k} = {v}" for k, v in fields.items())
    config.write_text(f"[test]\n{settings}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=key):
        load_config(config, environment="test")
