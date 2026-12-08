"""Inspect and independently validate an exported synthetic dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from harmony_intelligence.generation.config import (  # noqa: E402
    GenerationConfigError,
    load_generation_config,
)
from harmony_intelligence.generation.metadata import (  # noqa: E402
    dataset_summary,
    load_dataset,
)
from harmony_intelligence.generation.validators import validate_dataset  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect a synthetic dataset")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--config", type=Path, help="explicit generation TOML path")
    return parser.parse_args()


def _check_file_hashes(input_dir: Path, metadata: dict[str, object]) -> dict[str, bool]:
    results: dict[str, bool] = {}
    files = metadata.get("files", {})
    if not isinstance(files, dict):
        return results
    for filename, info in files.items():
        path = input_dir / str(filename)
        if not path.is_file() or not isinstance(info, dict):
            results[str(filename)] = False
            continue
        results[str(filename)] = hashlib.sha256(path.read_bytes()).hexdigest() == info.get("sha256")
    return results


def main() -> int:
    args = _parse_args()
    try:
        dataset = load_dataset(args.input)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"LOAD ERROR: {exc}", file=sys.stderr)
        return 2
    profile = str(dataset.metadata.get("profile", "small"))
    config_path = args.config or ROOT / "configs" / f"generation_{profile}.toml"
    try:
        config = load_generation_config(config_path)
    except GenerationConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2
    report = validate_dataset(dataset, config)
    hashes = _check_file_hashes(args.input, dataset.metadata)
    print(json.dumps(dataset_summary(dataset), ensure_ascii=False, indent=2, sort_keys=True))
    print(
        json.dumps({"validation": report.to_dict()}, ensure_ascii=False, indent=2, sort_keys=True)
    )
    print(json.dumps({"file_hashes_match": hashes}, ensure_ascii=False, indent=2, sort_keys=True))
    if not all(hashes.values()):
        print("EXPORTED FILE HASH MISMATCH", file=sys.stderr)
        return 1
    if config.dataset_kind == "clean" and not report.is_clean:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
