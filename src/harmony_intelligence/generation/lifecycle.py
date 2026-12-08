"""Active-day and session-timing rules for each synthetic user."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta

from .config import SHANGHAI, GenerationConfig
from .distributions import is_weekend, sample_session_start
from .users import UserPlan


def eligible_days(plan: UserPlan, config: GenerationConfig) -> list[date]:
    first = plan.created_at.astimezone(SHANGHAI).date()
    days: list[date] = []
    current = first
    while current <= config.end_date:
        days.append(current)
        current += timedelta(days=1)
    return days


def choose_active_days(plan: UserPlan, config: GenerationConfig, rng: random.Random) -> list[date]:
    """Bernoulli activity per eligible day, with a weekend multiplier and a nonempty guarantee."""
    base = config.active_day_probability[plan.tier]
    weekend_multiplier = float(config.time_distribution["weekend_activity_multiplier"])
    active: list[date] = []
    for day in eligible_days(plan, config):
        probability = base * (weekend_multiplier if is_weekend(day) else 1.0)
        if rng.random() < min(1.0, probability):
            active.append(day)
    if not active:
        first = plan.created_at.astimezone(SHANGHAI).date()
        span = max(0, (config.end_date - first).days)
        active = [first + timedelta(days=rng.randint(0, span))]
    return active


def session_start_times(
    plan: UserPlan, day: date, count: int, config: GenerationConfig, rng: random.Random
) -> list[datetime]:
    """Draw non-overlapping-ish starts; the behavior layer caps event times at the window end."""
    starts: list[datetime] = []
    floor = plan.created_at if plan.created_at.astimezone(SHANGHAI).date() == day else None
    for _ in range(count):
        candidate = sample_session_start(rng, day, config, earliest=floor)
        if candidate >= config.window_end:
            continue
        if starts and candidate < starts[-1] + timedelta(minutes=35):
            candidate = starts[-1] + timedelta(minutes=35)
            if candidate >= config.window_end:
                continue
        starts.append(candidate)
    if not starts:
        fallback = datetime.combine(day, time(20, 0), tzinfo=SHANGHAI)
        if floor is not None and fallback < floor:
            fallback = floor
        if fallback < config.window_end:
            starts = [fallback]
    return sorted(starts)


def registration_target(plan: UserPlan, config: GenerationConfig) -> datetime | None:
    if not plan.will_register or plan.first_open is None:
        return None
    if plan.registration_delay_days < 0:
        return None
    return plan.first_open + timedelta(days=plan.registration_delay_days)


def within_registration_window(plan: UserPlan, config: GenerationConfig, when: datetime) -> bool:
    if plan.first_open is None:
        return False
    return (
        plan.first_open <= when <= plan.first_open + timedelta(days=config.registration_window_days)
    )
