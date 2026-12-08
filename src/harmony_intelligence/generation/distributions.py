"""Deterministic randomness, identifiers, time and weighted-sampling helpers."""

from __future__ import annotations

import hashlib
import random
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import TypeVar

from .config import SHANGHAI, GenerationConfig

T = TypeVar("T")


def rng_for(seed: int, stream: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{stream}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def weighted_choice(rng: random.Random, weights: Mapping[str, float]) -> str:
    total = sum(weights.values())
    if total <= 0:
        raise ValueError("weights must have a positive sum")
    target = rng.random() * total
    cumulative = 0.0
    for key, weight in weights.items():
        cumulative += weight
        if target < cumulative:
            return key
    return next(reversed(weights))


def new_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def new_token(prefix: str, rng: random.Random, length: int = 12) -> str:
    alphabet = "0123456789abcdef"
    return prefix + "".join(rng.choice(alphabet) for _ in range(length))


def anonymous_id_for_session(session_id: str) -> str:
    return "anon_" + session_id.replace("-", "")


def iso_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


def to_utc_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


def business_date(value: datetime) -> date:
    return value.astimezone(SHANGHAI).date()


def event_date_iso(value: datetime) -> str:
    return business_date(value).isoformat()


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=SHANGHAI)


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def sample_time_of_day(rng: random.Random, config: GenerationConfig) -> time:
    timing = config.time_distribution
    peak_share = float(timing["peak_share"])
    night_share = float(timing["night_share"])
    windows: Sequence[tuple[float, float]] = timing["peak_windows"]
    draw = rng.random()
    if draw < peak_share:
        low, high = windows[rng.randrange(len(windows))]
        hour = rng.uniform(low, high)
    elif draw < peak_share + night_share:
        hour = rng.uniform(0.0, 6.0)
    else:
        hour = rng.uniform(6.0, 23.5)
    hour = min(hour, 23.99)
    whole_hour = int(hour)
    minute = int((hour - whole_hour) * 60)
    second = rng.randrange(60)
    return time(whole_hour, minute, second)


def sample_session_start(
    rng: random.Random, day: date, config: GenerationConfig, *, earliest: datetime | None = None
) -> datetime:
    candidate = datetime.combine(day, sample_time_of_day(rng, config), tzinfo=SHANGHAI)
    if earliest is not None and candidate < earliest:
        candidate = earliest
    return candidate


def on_time_ingestion(rng: random.Random, event_time: datetime, cutoff: datetime) -> datetime:
    if rng.random() < 0.90:
        delay = timedelta(seconds=rng.randint(2, 1_800))
    else:
        delay = timedelta(seconds=rng.randint(1_801, 21_600))
    return min(event_time + delay, cutoff)


def sample_late_ingestion(
    rng: random.Random, cutoff: datetime, observation_cutoff: datetime
) -> datetime | None:
    if observation_cutoff <= cutoff:
        return None
    span_microseconds = int((observation_cutoff - cutoff).total_seconds() * 1_000_000)
    offset = rng.randint(1, max(1, span_microseconds))
    return cutoff + timedelta(microseconds=offset)


def sample_amount(rng: random.Random) -> float:
    """Return a CNY amount with exactly two decimal places, nonnegative."""
    cents = rng.choice((0, 990, 1_990, 2_990, 4_990, 9_900, 19_900, 29_900, 49_900))
    return round(cents / 100, 2)


def sample_count(rng: random.Random, low: int, high: int) -> int:
    return rng.randint(low, high)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
