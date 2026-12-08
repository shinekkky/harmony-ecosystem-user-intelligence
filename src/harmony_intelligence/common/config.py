"""Load and validate reproducibility parameters without ambient secrets."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, cast

Environment = Literal["development", "test", "production"]
_ENVIRONMENTS = frozenset({"development", "test", "production"})
_FIELDS = frozenset({"seed", "window_start", "window_days", "user_count"})


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    environment: Environment
    seed: int
    window_start: date
    window_days: int
    user_count: int
    source: Literal["synthetic"] = "synthetic"


def load_config(path: Path, *, environment: str | None = None) -> ProjectConfig:
    """Read a TOML profile: explicit argument > HARMONY_ENV > development."""
    selected = environment if environment is not None else os.getenv("HARMONY_ENV", "development")
    if selected not in _ENVIRONMENTS:
        raise ValueError(f"Unsupported environment: {selected!r}")

    with path.open("rb") as stream:
        contents = tomllib.load(stream)
    profile = contents.get(selected)
    if not isinstance(profile, dict) or profile.keys() != _FIELDS:
        raise ValueError(f"Profile {selected!r} must contain exactly {', '.join(sorted(_FIELDS))}")

    seed, window_days, user_count = (profile[key] for key in ("seed", "window_days", "user_count"))
    start = profile["window_start"]
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if type(start) is not date:
        raise ValueError("window_start must be a TOML local date")
    if type(window_days) is not int or not 1 <= window_days <= (date.max - start).days:
        raise ValueError("window_days must be positive with a representable exclusive window end")
    if type(user_count) is not int or user_count < 1:
        raise ValueError("user_count must be a positive integer")
    return ProjectConfig(cast(Environment, selected), seed, start, window_days, user_count)
