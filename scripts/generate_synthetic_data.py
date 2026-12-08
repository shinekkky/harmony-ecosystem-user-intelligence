"""Generate a reproducible synthetic dataset. No ODS, database or warehouse write occurs."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from harmony_intelligence.generation.config import (  # noqa: E402
    GenerationConfigError,
    load_generation_config,
)
from harmony_intelligence.generation.generator import generate_dataset  # noqa: E402
from harmony_intelligence.generation.metadata import (  # noqa: E402
    dataset_summary,
    write_dataset,
)
from harmony_intelligence.generation.validators import validate_dataset  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a synthetic dataset")
    parser.add_argument(
        "--profile", choices=("small", "medium", "large", "anomaly"), default="small"
    )
    parser.add_argument("--config", type=Path, help="explicit generation TOML path")
    parser.add_argument("--seed", type=int, help="override the configured random seed")
    parser.add_argument("--output", type=Path, help="output directory")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    config_path = args.config or ROOT / "configs" / f"generation_{args.profile}.toml"
    try:
        config = load_generation_config(config_path)
    except GenerationConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2
    if args.seed is not None:
        if args.seed < 0:
            print("CONFIG ERROR: seed must be nonnegative", file=sys.stderr)
            return 2
        config = replace(config, random_seed=args.seed)

    tracemalloc.start()
    started = time.perf_counter()
    dataset = generate_dataset(config)
    elapsed = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    dataset.metadata["performance"] = {
        "elapsed_seconds": round(elapsed, 3),
        "peak_memory_bytes": peak,
    }
    report = validate_dataset(dataset, config)
    output = args.output or ROOT / "data" / "generated" / config.profile
    print(json.dumps(dataset_summary(dataset), ensure_ascii=False, indent=2, sort_keys=True))
    print(
        json.dumps({"validation": report.to_dict()}, ensure_ascii=False, indent=2, sort_keys=True)
    )
    print(
        json.dumps(
            {
                "elapsed_seconds": round(elapsed, 3),
                "peak_memory_bytes": peak,
                "output": str(output),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    if config.dataset_kind == "clean" and not report.is_clean:
        print("REFUSING TO EXPORT A CLEAN DATASET WITH CONTRACT ERRORS", file=sys.stderr)
        return 1
    write_dataset(dataset, output)
    print(f"Wrote synthetic dataset to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
