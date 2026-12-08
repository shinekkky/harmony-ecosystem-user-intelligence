"""Synthetic user plans and Batch 0 user-dimension projections."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from .applications import APP_CATEGORIES
from .config import SHANGHAI, GenerationConfig
from .distributions import new_token, to_utc_iso, weighted_choice

REGION_KEYS = ("east", "central", "west", "northeast", "unknown")
CHANNEL_KEYS = ("organic", "campaign", "referral", "other")


@dataclass(slots=True)
class UserPlan:
    user: dict[str, object]
    created_at: datetime
    tier: str
    will_register: bool
    registration_delay_days: int
    preferred_categories: dict[str, float]
    devices: list[dict[str, object]] = field(default_factory=list)
    first_open: datetime | None = None
    first_session_id: str | None = None
    registration_time: datetime | None = None
    registration_event_id: str | None = None


def _random_creation_time(rng: random.Random, config: GenerationConfig) -> datetime:
    creation_days = max(1, int(config.window_days * config.creation_window_ratio))
    offset = rng.randrange(creation_days)
    day = config.start_date + timedelta(days=offset)
    return datetime.combine(
        day, time(rng.randint(6, 22), rng.randrange(60), rng.randrange(60)), tzinfo=SHANGHAI
    )


def _preference_weights(rng: random.Random) -> dict[str, float]:
    base = {category: 1.0 for category in APP_CATEGORIES}
    primary = rng.choice(APP_CATEGORIES)
    base[primary] = 3.5
    return base


def generate_users(config: GenerationConfig, rng: random.Random) -> list[UserPlan]:
    """Create user plans; registration is decided by later events, not by a random flag alone."""
    plans: list[UserPlan] = []
    seen_ids: set[str] = set()
    delay_keys = [str(index) for index in range(len(config.registration_delay_weights))]
    delay_weights = {
        key: weight
        for key, weight in zip(delay_keys, config.registration_delay_weights, strict=True)
    }
    for _ in range(config.user_count):
        user_id = new_token("usr_", rng, 12)
        while user_id in seen_ids:
            user_id = new_token("usr_", rng, 12)
        seen_ids.add(user_id)
        tier = weighted_choice(rng, config.activity_distribution)
        created_at = _random_creation_time(rng, config)
        region = weighted_choice(rng, config.region_weights)
        channel = weighted_choice(rng, config.acquisition_channel_weights)
        will_register = rng.random() < config.registration_conversion[tier]
        delay = int(weighted_choice(rng, delay_weights)) if will_register else -1
        user = {
            "user_id": user_id,
            "anonymous_id": None,
            "created_at": to_utc_iso(created_at),
            "registration_status": "anonymous",
            "registration_time": None,
            "registration_channel": None,
            "country_region": region,
            "acquisition_channel": channel,
            "user_type": tier,
            "region": region,
            "device_primary_type": None,
            "account_status": "active",
            "conversion_status": "pending",
            "updated_at": to_utc_iso(created_at),
            "source": "synthetic",
            "data_origin": "synthetic",
        }
        plans.append(
            UserPlan(
                user=user,
                created_at=created_at,
                tier=tier,
                will_register=will_register,
                registration_delay_days=delay,
                preferred_categories=_preference_weights(rng),
            )
        )
    return plans
