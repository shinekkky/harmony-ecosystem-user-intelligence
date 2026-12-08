"""Batch 0 event envelopes and per-name event_properties builders."""

from __future__ import annotations

import random
from datetime import date, datetime

from .config import GenerationConfig
from .distributions import (
    business_date,
    new_uuid,
    on_time_ingestion,
    sample_amount,
    sample_late_ingestion,
    to_utc_iso,
)

EVENT_NAMES = (
    "app_launch",
    "app_background",
    "page_view",
    "search",
    "click",
    "favorite",
    "share",
    "purchase",
    "registration",
    "login",
)
SCHEMA_VERSION = "1.0.0"


def make_event(
    *,
    event_name: str,
    user_id: str | None,
    anonymous_id: str,
    device_id: str,
    app_id: str,
    app_version: str,
    session_id: str,
    timestamp: datetime,
    properties: dict[str, object],
    rng: random.Random,
) -> dict[str, object]:
    if event_name not in EVENT_NAMES:
        raise ValueError(f"Unsupported event_name: {event_name}")
    return {
        "event_id": new_uuid(rng),
        "event_name": event_name,
        "user_id": user_id,
        "anonymous_id": anonymous_id,
        "device_id": device_id,
        "app_id": app_id,
        "app_version": app_version,
        "session_id": session_id,
        "event_timestamp": to_utc_iso(timestamp),
        "event_date": business_date(timestamp).isoformat(),
        "event_properties": properties,
        "ingestion_timestamp": None,
        "source": "synthetic",
        "schema_version": SCHEMA_VERSION,
        "data_origin": "synthetic",
        "is_online_eligible": None,
        "is_late": None,
        "is_anomaly": False,
        "anomaly_type": None,
    }


def attach_ingestion(
    event: dict[str, object], config: GenerationConfig, rng: random.Random
) -> None:
    event_time = datetime.fromisoformat(str(event["event_timestamp"]))
    event_day = date.fromisoformat(str(event["event_date"]))
    cutoff = config.cutoff_for_event_date(event_day)
    ingestion: datetime | None = None
    if config.late_event_ratio > 0 and rng.random() < config.late_event_ratio:
        ingestion = sample_late_ingestion(rng, cutoff, config.observation_cutoff)
    if ingestion is None:
        ingestion = on_time_ingestion(rng, event_time, config.observation_cutoff)
    eligible = ingestion < cutoff
    event["ingestion_timestamp"] = to_utc_iso(ingestion)
    event["is_online_eligible"] = eligible
    event["is_late"] = not eligible


def envelope(event: dict[str, object]) -> dict[str, object]:
    """Project a generated event onto the Batch 0 client envelope."""
    keys = (
        "event_id",
        "event_name",
        "user_id",
        "device_id",
        "app_id",
        "app_version",
        "session_id",
        "event_timestamp",
        "event_properties",
        "schema_version",
        "source",
    )
    projected = {key: event[key] for key in keys}
    if event.get("scene_id") is not None:
        projected["scene_id"] = event["scene_id"]
    return projected


def launch_properties(rng: random.Random, *, cold: bool) -> dict[str, object]:
    return {"launch_type": "cold" if cold else "warm"}


def background_properties(rng: random.Random) -> dict[str, object]:
    return {"background_reason": rng.choice(("user_leave", "system_interrupt", "other"))}


def page_view_properties(
    rng: random.Random,
    *,
    page_id: str,
    content_category: str | None,
    service_category: str | None,
) -> dict[str, object]:
    return {
        "page_id": page_id,
        "content_category": content_category,
        "service_category": service_category,
    }


def search_properties(
    rng: random.Random, *, keyword_category: str, search_source: str
) -> dict[str, object]:
    result_count = 0 if rng.random() < 0.12 else rng.randint(1, 60)
    return {
        "keyword_category": keyword_category,
        "result_count": result_count,
        "search_source": search_source,
    }


def click_properties(
    rng: random.Random,
    *,
    target_id: str,
    search_event_id: str | None,
    content_category: str | None,
    service_category: str | None,
) -> dict[str, object]:
    return {
        "target_id": target_id,
        "search_event_id": search_event_id,
        "content_category": content_category,
        "service_category": service_category,
    }


def favorite_properties(
    rng: random.Random,
    *,
    target_id: str,
    content_category: str | None,
    service_category: str | None,
) -> dict[str, object]:
    return {
        "favorite_target_id": target_id,
        "content_category": content_category,
        "service_category": service_category,
    }


def share_properties(
    rng: random.Random,
    *,
    target_id: str,
    content_category: str | None,
    service_category: str | None,
) -> dict[str, object]:
    return {
        "share_target_id": target_id,
        "share_channel": rng.choice(("in_app", "external_simulated", "copy_link", "other")),
        "content_category": content_category,
        "service_category": service_category,
    }


def purchase_properties(rng: random.Random, *, service_category: str | None) -> dict[str, object]:
    return {
        "product_category": rng.choice(("digital_content", "physical_goods", "service", "other")),
        "transaction_amount": sample_amount(rng),
        "currency": "CNY",
        "payment_status": "success",
        "transaction_id": new_uuid(rng),
        "service_category": service_category,
    }


def registration_properties(*, channel: str) -> dict[str, object]:
    return {"registration_status": "success", "registration_channel": channel}


def login_properties(*, success: bool) -> dict[str, object]:
    return {"login_status": "success" if success else "failed"}
