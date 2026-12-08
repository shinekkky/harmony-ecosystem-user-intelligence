import subprocess
import sys
from pathlib import Path

from harmony_intelligence.generation.config import load_generation_config

ROOT = Path(__file__).resolve().parents[2]


def test_small_medium_large_profiles_load() -> None:
    for profile in ("small", "medium", "large"):
        config = load_generation_config(ROOT / "configs" / f"generation_{profile}.toml")
        assert config.profile == profile
        assert config.dataset_kind == "clean"


def test_generate_and_inspect_cli(tmp_path: Path) -> None:
    output = tmp_path / "cli_dataset"
    generate = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "generate_synthetic_data.py"),
            "--profile",
            "small",
            "--seed",
            "99",
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
    )
    assert generate.returncode == 0, generate.stderr
    assert (output / "events.jsonl").is_file()
    inspect = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "inspect_synthetic_data.py"),
            "--input",
            str(output),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
    )
    assert inspect.returncode == 0, inspect.stderr
    assert '"is_clean": true' in inspect.stdout
    assert '"users": 120' in inspect.stdout
