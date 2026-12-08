"""Typed loading and validation of synthetic-generation profiles."""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

SHANGHAI = timezone(timedelta(hours=8), "Asia/Shanghai")
TIERS = ("power", "regular", "casual", "dormant")
DATASET_KINDS = ("clean", "anomaly_test")
PROFILES = ("small", "medium", "large", "anomaly")


class GenerationConfigError(ValueError):
    """The generation profile is missing or violates the Batch 0 contract."""


@dataclass(frozen=True, slots=True)
class GenerationConfig:
    dataset_kind: Literal["clean", "anomaly_test"]
    profile: str
    generation_version: str
    timezone: str
    output_format: str
    random_seed: int
    start_date: date
    end_date: date
    observation_cutoff: datetime
    user_count: int
    application_count: int
    device_count_min: int
    device_count_max: int
    creation_window_ratio: float
    registration_window_days: int
    registration_delay_weights: tuple[float, ...]
    late_event_ratio: float
    invalid_event_ratio: float
    activity_distribution: dict[str, float]
    region_weights: dict[str, float]
    acquisition_channel_weights: dict[str, float]
    registration_conversion: dict[str, float]
    active_day_probability: dict[str, float]
    sessions_per_day: dict[str, tuple[int, int]]
    events_per_session: dict[str, tuple[int, int]]
    event_probability: dict[str, float]
    time_distribution: dict[str, Any]
    config_sha256: str = ""
    config_path: Path | None = field(default=None, compare=False)

    @property
    def window_start(self) -> datetime:
        return datetime.combine(self.start_date, time.min, tzinfo=SHANGHAI)

    @property
    def window_end(self) -> datetime:
        return datetime.combine(self.end_date + timedelta(days=1), time.min, tzinfo=SHANGHAI)

    @property
    def window_days(self) -> int:
        return (self.end_date - self.start_date).days + 1

    def cutoff_for_event_date(self, event_date: date) -> datetime:
        """Exclusive 72-hour online-eligibility cutoff for one Shanghai business day."""
        day_end = datetime.combine(event_date + timedelta(days=1), time.min, tzinfo=SHANGHAI)
        return day_end + timedelta(hours=72)


def _as_mapping(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise GenerationConfigError(f"{label} must be a table")
    return value


def _ratio(mapping: dict[str, Any], key: str, label: str) -> float:
    value = mapping.get(key)
    if type(value) not in (int, float) or not 0.0 <= float(value) <= 1.0:
        raise GenerationConfigError(f"{label}.{key} must be a number in [0, 1]")
    return float(value)


def _tier_ratios(value: object, label: str, *, positive: bool = False) -> dict[str, float]:
    mapping = _as_mapping(value, label)
    if set(mapping) != set(TIERS):
        raise GenerationConfigError(f"{label} must define exactly {', '.join(TIERS)}")
    ratios = {tier: _ratio(mapping, tier, label) for tier in TIERS}
    if positive and any(ratio == 0.0 for ratio in ratios.values()):
        raise GenerationConfigError(f"{label} values must be positive")
    return ratios


def _range(value: object, label: str, upper: int) -> tuple[int, int]:
    if (
        not isinstance(value, list)
        or len(value) != 2
        or any(type(part) is not int for part in value)
    ):
        raise GenerationConfigError(f"{label} must be a two-integer array")
    low, high = value
    if not 1 <= low <= high <= upper:
        raise GenerationConfigError(f"{label} must satisfy 1 <= min <= max <= {upper}")
    return low, high


def load_generation_config(path: str | Path) -> GenerationConfig:
    config_path = Path(path)
    if not config_path.is_file():
        raise GenerationConfigError(f"Config file not found: {config_path}")
    raw_bytes = config_path.read_bytes()
    try:
        raw = tomllib.loads(raw_bytes.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise GenerationConfigError(f"Invalid TOML config: {exc}") from exc

    dataset = _as_mapping(raw.get("dataset"), "dataset")
    generation = _as_mapping(raw.get("generation"), "generation")
    if dataset.get("dataset_kind") not in DATASET_KINDS:
        raise GenerationConfigError("dataset.dataset_kind must be clean or anomaly_test")
    if dataset.get("output_format") != "jsonl":
        raise GenerationConfigError("dataset.output_format must be jsonl")
    if dataset.get("timezone") != "Asia/Shanghai":
        raise GenerationConfigError("dataset.timezone must be Asia/Shanghai")

    seed = generation.get("random_seed")
    if type(seed) is not int or seed < 0:
        raise GenerationConfigError("generation.random_seed must be a nonnegative integer")
    start = generation.get("start_date")
    end = generation.get("end_date")
    if type(start) is not date or type(end) is not date:
        raise GenerationConfigError("start_date and end_date must be TOML dates")
    if start > end:
        raise GenerationConfigError("start_date must not be after end_date")
    if (end - start).days + 1 > 730:
        raise GenerationConfigError("simulation window may not exceed 730 days")

    cutoff = generation.get("observation_cutoff")
    if type(cutoff) is not datetime or cutoff.tzinfo is None:
        raise GenerationConfigError("observation_cutoff must be a timezone-aware datetime")
    if cutoff.utcoffset() != timedelta(hours=8):
        raise GenerationConfigError("observation_cutoff must use a +08:00 offset")
    cutoff = cutoff.astimezone(SHANGHAI)
    window_end = datetime.combine(end + timedelta(days=1), time.min, tzinfo=SHANGHAI)
    if cutoff < window_end:
        raise GenerationConfigError("observation_cutoff must not precede the end of end_date")
    if cutoff > window_end + timedelta(days=366):
        raise GenerationConfigError("observation_cutoff is more than 366 days after the window")

    user_count = generation.get("user_count")
    application_count = generation.get("application_count")
    if type(user_count) is not int or user_count < 1:
        raise GenerationConfigError("generation.user_count must be a positive integer")
    if type(application_count) is not int or not 4 <= application_count <= 100:
        raise GenerationConfigError("generation.application_count must be between 4 and 100")

    device_min = generation.get("device_count_min")
    device_max = generation.get("device_count_max")
    if (
        type(device_min) is not int
        or type(device_max) is not int
        or not 1 <= device_min <= device_max <= 10
    ):
        raise GenerationConfigError("device count range must satisfy 1 <= min <= max <= 10")

    creation_ratio = generation.get("creation_window_ratio")
    if type(creation_ratio) not in (int, float) or not 0.0 < float(creation_ratio) <= 1.0:
        raise GenerationConfigError("generation.creation_window_ratio must be in (0, 1]")
    registration_days = generation.get("registration_window_days")
    if type(registration_days) is not int or not 1 <= registration_days <= 30:
        raise GenerationConfigError("generation.registration_window_days must be 1..30")
    delay_raw = generation.get("registration_delay_weights")
    if (
        not isinstance(delay_raw, list)
        or len(delay_raw) != registration_days
        or any(type(weight) not in (int, float) or float(weight) < 0 for weight in delay_raw)
    ):
        raise GenerationConfigError(
            "generation.registration_delay_weights must contain one nonnegative weight "
            "per registration window day"
        )
    delay_weights = tuple(float(weight) for weight in delay_raw)
    if sum(delay_weights) <= 0:
        raise GenerationConfigError("registration_delay_weights must have a positive sum")

    late_ratio = _ratio(generation, "late_event_ratio", "generation")
    invalid_ratio = _ratio(generation, "invalid_event_ratio", "generation")
    dataset_kind = str(dataset["dataset_kind"])
    if dataset_kind == "clean" and invalid_ratio != 0.0:
        raise GenerationConfigError("clean profiles require invalid_event_ratio = 0")
    if dataset_kind == "anomaly_test" and invalid_ratio <= 0.0:
        raise GenerationConfigError("anomaly_test requires a positive invalid_event_ratio")
    if late_ratio > 0.0 and cutoff < window_end + timedelta(hours=73):
        raise GenerationConfigError("late_event_ratio > 0 requires 72h+ of observation room")

    activity = _tier_ratios(raw.get("activity_distribution"), "activity_distribution")
    if abs(sum(activity.values()) - 1.0) > 1e-6:
        raise GenerationConfigError("activity_distribution must sum to 1")

    demographics = _as_mapping(raw.get("demographics"), "demographics")
    region_raw = _as_mapping(demographics.get("region"), "demographics.region")
    channel_raw = _as_mapping(
        demographics.get("acquisition_channel"), "demographics.acquisition_channel"
    )
    region_keys = ("east", "central", "west", "northeast", "unknown")
    channel_keys = ("organic", "campaign", "referral", "other")
    if set(region_raw) != set(region_keys):
        raise GenerationConfigError(
            "demographics.region must define " + ", ".join(sorted(region_keys))
        )
    if set(channel_raw) != set(channel_keys):
        raise GenerationConfigError(
            "demographics.acquisition_channel must define " + ", ".join(sorted(channel_keys))
        )
    region_weights = {key: _ratio(region_raw, key, "demographics.region") for key in region_keys}
    channel_weights = {
        key: _ratio(channel_raw, key, "demographics.acquisition_channel") for key in channel_keys
    }
    if abs(sum(region_weights.values()) - 1.0) > 1e-6:
        raise GenerationConfigError("region weights must sum to 1")
    if abs(sum(channel_weights.values()) - 1.0) > 1e-6:
        raise GenerationConfigError("acquisition channel weights must sum to 1")
    conversion = _tier_ratios(raw.get("registration_conversion"), "registration_conversion")
    active_day = _tier_ratios(
        raw.get("active_day_probability"), "active_day_probability", positive=True
    )
    sessions = _as_mapping(raw.get("sessions_per_day"), "sessions_per_day")
    events = _as_mapping(raw.get("events_per_session"), "events_per_session")
    if set(sessions) != set(TIERS) or set(events) != set(TIERS):
        raise GenerationConfigError("session/event ranges must define all four tiers")
    session_ranges = {
        tier: _range(sessions[tier], f"sessions_per_day.{tier}", 24) for tier in TIERS
    }
    event_ranges = {tier: _range(events[tier], f"events_per_session.{tier}", 50) for tier in TIERS}

    probabilities_raw = _as_mapping(raw.get("event_probability"), "event_probability")
    probability_keys = {
        "page_view",
        "search",
        "click",
        "favorite",
        "share",
        "purchase",
        "login",
        "background",
    }
    if set(probabilities_raw) != probability_keys:
        raise GenerationConfigError(
            "event_probability must define exactly " + ", ".join(sorted(probability_keys))
        )
    probabilities = {
        key: _ratio(probabilities_raw, key, "event_probability")
        for key in sorted(probability_keys)
    }
    mix_keys = {"page_view", "search", "click", "favorite", "share", "purchase"}
    if abs(sum(probabilities[key] for key in mix_keys) - 1.0) > 1e-6:
        raise GenerationConfigError("event_probability mix must sum to 1")

    timing = _as_mapping(raw.get("time_distribution"), "time_distribution")
    weekend = timing.get("weekend_activity_multiplier")
    peak_share = timing.get("peak_share")
    night_share = timing.get("night_share")
    if type(weekend) not in (int, float) or not 1.0 <= float(weekend) <= 3.0:
        raise GenerationConfigError("time_distribution.weekend_activity_multiplier must be 1..3")
    if type(peak_share) not in (int, float) or not 0.0 <= float(peak_share) <= 1.0:
        raise GenerationConfigError("time_distribution.peak_share must be in [0, 1]")
    if type(night_share) not in (int, float) or not 0.0 <= float(night_share) <= 0.2:
        raise GenerationConfigError("time_distribution.night_share must be in [0, 0.2]")
    if float(peak_share) + float(night_share) > 1.0:
        raise GenerationConfigError("peak_share + night_share must not exceed 1")
    windows = timing.get("peak_windows")
    if not isinstance(windows, list) or not windows:
        raise GenerationConfigError("time_distribution.peak_windows must be a nonempty array")
    parsed_windows: list[tuple[float, float]] = []
    for window in windows:
        if (
            not isinstance(window, list)
            or len(window) != 2
            or any(type(part) not in (int, float) for part in window)
        ):
            raise GenerationConfigError("each peak window must be [start_hour, end_hour]")
        low, high = float(window[0]), float(window[1])
        if not 0.0 <= low < high <= 24.0:
            raise GenerationConfigError("peak windows must satisfy 0 <= start < end <= 24")
        parsed_windows.append((low, high))
    if float(peak_share) > 0.0 and not parsed_windows:
        raise GenerationConfigError("peak_share > 0 requires peak windows")

    profile = dataset.get("profile")
    if profile not in PROFILES:
        raise GenerationConfigError("dataset.profile must be small, medium, large or anomaly")
    version = dataset.get("generation_version")
    if not isinstance(version, str) or not version.strip():
        raise GenerationConfigError("dataset.generation_version must be nonempty text")

    return GenerationConfig(
        dataset_kind=dataset_kind,  # type: ignore[arg-type]
        profile=str(profile),
        generation_version=version,
        timezone=str(dataset["timezone"]),
        output_format="jsonl",
        random_seed=seed,
        start_date=start,
        end_date=end,
        observation_cutoff=cutoff,
        user_count=user_count,
        application_count=application_count,
        device_count_min=device_min,
        device_count_max=device_max,
        creation_window_ratio=float(creation_ratio),
        registration_window_days=registration_days,
        registration_delay_weights=delay_weights,
        late_event_ratio=late_ratio,
        invalid_event_ratio=invalid_ratio,
        activity_distribution=activity,
        region_weights=region_weights,
        acquisition_channel_weights=channel_weights,
        registration_conversion=conversion,
        active_day_probability=active_day,
        sessions_per_day=session_ranges,
        events_per_session=event_ranges,
        event_probability=probabilities,
        time_distribution={
            "weekend_activity_multiplier": float(weekend),
            "peak_share": float(peak_share),
            "night_share": float(night_share),
            "peak_windows": parsed_windows,
        },
        config_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        config_path=config_path,
    )


def default_config_path(profile: str) -> Path:
    if profile not in PROFILES:
        raise GenerationConfigError(f"Unknown profile: {profile}")
    return Path("configs") / f"generation_{profile}.toml"
