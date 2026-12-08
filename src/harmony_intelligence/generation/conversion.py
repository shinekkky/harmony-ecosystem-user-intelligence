"""Mature registration-observation derivation from generated users and events."""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import GenerationConfig
from .distributions import parse_timestamp
from .users import UserPlan


def _first_open(
    plan: UserPlan, events_by_anonymous: dict[str, list[dict[str, object]]]
) -> datetime | None:
    anonymous_id = plan.user.get("anonymous_id")
    if not isinstance(anonymous_id, str):
        return None
    openings = [
        parse_timestamp(str(event["event_timestamp"]))
        for event in events_by_anonymous.get(anonymous_id, [])
        if event["event_name"] == "app_launch"
    ]
    return min(openings) if openings else None


def _first_registration(
    plan: UserPlan, events_by_user: dict[str, list[dict[str, object]]]
) -> dict[str, object] | None:
    user_id = str(plan.user["user_id"])
    candidates = [
        event
        for event in events_by_user.get(user_id, [])
        if event["event_name"] == "registration"
        and event["event_properties"].get("registration_status") == "success"
    ]
    if not candidates:
        return None
    return min(
        candidates, key=lambda event: (str(event["event_timestamp"]), str(event["event_id"]))
    )


def finalize_registration_and_conversion(
    plans: list[UserPlan], events: list[dict[str, object]], config: GenerationConfig
) -> dict[str, int]:
    """Update user rows and return status counts. Pending samples are excluded from the rate."""
    events_by_anonymous: dict[str, list[dict[str, object]]] = {}
    events_by_user: dict[str, list[dict[str, object]]] = {}
    for event in events:
        anonymous_id = event.get("anonymous_id")
        if isinstance(anonymous_id, str):
            events_by_anonymous.setdefault(anonymous_id, []).append(event)
        user_id = event.get("user_id")
        if isinstance(user_id, str):
            events_by_user.setdefault(user_id, []).append(event)

    counts = {"converted": 0, "not_converted": 0, "pending": 0, "not_observed": 0}
    window = timedelta(days=config.registration_window_days)
    for plan in plans:
        first_open = _first_open(plan, events_by_anonymous)
        registration = _first_registration(plan, events_by_user)
        user = plan.user
        if first_open is not None:
            user["anonymous_id"] = user.get("anonymous_id")
        if registration is not None:
            registration_time = parse_timestamp(str(registration["event_timestamp"]))
            user["registration_status"] = "registered"
            user["registration_time"] = registration["event_timestamp"]
            user["registration_channel"] = registration["event_properties"]["registration_channel"]
            user["updated_at"] = max(str(user["updated_at"]), str(registration["event_timestamp"]))
            plan.registration_time = registration_time
            plan.registration_event_id = str(registration["event_id"])
        else:
            user["registration_status"] = "anonymous"
            user["registration_time"] = None
            user["registration_channel"] = None

        if first_open is None:
            status = "not_observed"
        elif registration is not None and parse_timestamp(str(registration["event_timestamp"])) <= (
            first_open + window
        ):
            status = "converted"
        elif config.observation_cutoff < first_open + window:
            status = "pending"
        else:
            status = "not_converted"
        user["conversion_status"] = status
        counts[status] += 1
    return counts


def mature_conversion_summary(counts: dict[str, int]) -> dict[str, object]:
    denominator = counts["converted"] + counts["not_converted"]
    rate = counts["converted"] / denominator if denominator else None
    return {
        "converted": counts["converted"],
        "not_converted": counts["not_converted"],
        "pending": counts["pending"],
        "not_observed": counts["not_observed"],
        "mature_denominator": denominator,
        "conversion_rate": round(rate, 6) if rate is not None else None,
    }
