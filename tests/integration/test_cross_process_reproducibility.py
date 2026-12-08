import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = """
import sys
sys.path.insert(0, 'src')
from harmony_intelligence.generation.config import load_generation_config
from harmony_intelligence.generation.generator import generate_dataset
from harmony_intelligence.generation.metadata import dataset_digest
print(dataset_digest(generate_dataset(load_generation_config('configs/generation_small.toml'))))
"""


def test_hash_seed_does_not_change_generation() -> None:
    digests: list[str] = []
    for hash_seed in ("1", "2"):
        environment = dict(os.environ, PYTHONHASHSEED=hash_seed)
        result = subprocess.run(
            [sys.executable, "-c", SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=ROOT,
            env=environment,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        digests.append(result.stdout.strip())
    assert digests[0] == digests[1]
