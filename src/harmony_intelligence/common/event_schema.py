"""Batch 0 event envelope checks; no ingestion or event-specific validation."""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID

EVENT_NAMES = frozenset(
    {
        "app_launch", "app_background", "page_view", "search", "click",
        "favorite", "share", "purchase", "registration", "login",
    }
)
SCHEMA_VERSION = "1.0.0"
_REQUIRED = frozenset(
    {
        "event_id", "event_name", "user_id", "device_id", "app_id", "app_version",
        "session_id", "event_timestamp", "event_properties", "schema_version", "source",
    }
)
_ALLOWED = _REQUIRED | {"scene_id"}
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


class EventValidationError(ValueError):
    """An incoming event does not meet the basic envelope contract."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise EventValidationError(f"{field} must be nonempty text without surrounding whitespace")
    return value


def _uuid(value: object, field: str) -> str:
    text = _text(value, field)
    try:
        parsed = UUID(text)
    except ValueError as exc:
        raise EventValidationError(f"{field} must be a hyphenated UUID") from exc
    if str(parsed) != text.lower():
        raise EventValidationError(f"{field} must be a hyphenated UUID")
    return str(parsed)


def _timestamp(value: object) -> datetime:
    text = _text(value, "event_timestamp")
    if not _TIMESTAMP.fullmatch(text) or text.endswith("-00:00"):
        raise EventValidationError("event_timestamp requires RFC 3339 with a known UTC offset")
    try:
        return datetime.fromisoformat(text).astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise EventValidationError("event_timestamp is invalid or outside the UTC range") from exc


def validate_event_envelope(payload: Mapping[str, object]) -> dict[str, object]:
    """Validate envelope fields and return a shallow copy with canonical UUIDs and UTC time."""
    if _REQUIRED.difference(payload):
        missing = ", ".join(sorted(_REQUIRED.difference(payload)))
        raise EventValidationError(f"Missing event fields: {missing}")
    if payload.keys() - _ALLOWED:
        raise EventValidationError("Unknown envelope fields; put extensions in event_properties")
    if payload["source"] != "synthetic":
        raise EventValidationError("source must be synthetic")
    if payload["schema_version"] != SCHEMA_VERSION:
        raise EventValidationError(f"Unsupported schema_version; expected {SCHEMA_VERSION}")
    if _text(payload["event_name"], "event_name") not in EVENT_NAMES:
        raise EventValidationError("Unknown event_name")
    for field in ("device_id", "app_id", "app_version"):
        _text(payload[field], field)
    for field in ("user_id", "scene_id"):
        if payload.get(field) is not None:
            _text(payload[field], field)
    properties = payload["event_properties"]
    if not isinstance(properties, dict) or any(not isinstance(key, str) for key in properties):
        raise EventValidationError("event_properties must be an object with string keys")
    return {
        **payload,
        "event_id": _uuid(payload["event_id"], "event_id"),
        "session_id": _uuid(payload["session_id"], "session_id"),
        "event_timestamp": _timestamp(payload["event_timestamp"]),
    }
