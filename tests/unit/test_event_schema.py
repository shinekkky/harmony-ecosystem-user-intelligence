from datetime import UTC, datetime

import pytest

from harmony_intelligence.common.event_schema import EventValidationError, validate_event_envelope


@pytest.fixture
def event() -> dict[str, object]:
    return {
        "event_id": "dc44ad4e-be44-4ff4-9c2f-b8a7d6b95a24",
        "event_name": "search",
        "user_id": None,
        "device_id": "syn_device_01",
        "app_id": "syn_app_01",
        "app_version": "1.0.0",
        "session_id": "a1576412-cd97-4c00-b7da-58a2595a6ead",
        "event_timestamp": "2026-01-02T00:30:00+08:00",
        "event_properties": {"keyword_category": "learning", "result_count": 2},
        "schema_version": "1.0.0",
        "source": "synthetic",
    }


def test_normalizes_time_without_mutating_payload(event: dict[str, object]) -> None:
    result = validate_event_envelope(event)
    assert result["event_timestamp"] == datetime(2026, 1, 1, 16, 30, tzinfo=UTC)
    assert event["event_timestamp"] == "2026-01-02T00:30:00+08:00"
    assert result["user_id"] is None
    assert result["event_properties"] == event["event_properties"]


def test_canonicalizes_uuids_and_accepts_utc_instant(event: dict[str, object]) -> None:
    event["event_id"] = "DC44AD4E-BE44-4FF4-9C2F-B8A7D6B95A24"
    event["event_timestamp"] = "2026-01-01T16:30:00Z"
    result = validate_event_envelope(event)
    assert result["event_id"] == "dc44ad4e-be44-4ff4-9c2f-b8a7d6b95a24"
    assert result["event_timestamp"] == datetime(2026, 1, 1, 16, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("event_timestamp", "2026-01-01T16:30:00"),
        ("event_timestamp", "2026-01-01T16:30:00-00:00"),
        ("event_timestamp", "2026-02-30T16:30:00Z"),
        ("event_timestamp", "0001-01-01T00:00:00+01:00"),
        ("event_id", "bad-id"),
        ("session_id", "{a1576412-cd97-4c00-b7da-58a2595a6ead}"),
        ("device_id", " "),
        ("event_name", "unknown"),
        ("event_properties", []),
        ("event_properties", {1: "not a JSON object key"}),
        ("schema_version", "2.0.0"),
        ("source", "external"),
    ],
)
def test_invalid_envelope_value(event: dict[str, object], field: str, value: object) -> None:
    event[field] = value
    expected = "event_name" if field == "event_name" else field
    with pytest.raises(EventValidationError, match=expected):
        validate_event_envelope(event)


def test_requires_identity_key_even_if_anonymous(event: dict[str, object]) -> None:
    del event["user_id"]
    with pytest.raises(EventValidationError, match="Missing.*user_id"):
        validate_event_envelope(event)


def test_rejects_client_supplied_ingestion_time(event: dict[str, object]) -> None:
    event["ingestion_timestamp"] = "2026-01-01T16:31:00Z"
    with pytest.raises(EventValidationError, match="Unknown envelope fields"):
        validate_event_envelope(event)
