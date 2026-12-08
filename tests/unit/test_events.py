from datetime import datetime

import pytest

from harmony_intelligence.common.event_schema import validate_event_envelope
from harmony_intelligence.generation.config import SHANGHAI
from harmony_intelligence.generation.events import EVENT_NAMES, envelope
from harmony_intelligence.generation.metadata import GeneratedDataset


def test_event_envelope_contract(small_dataset: GeneratedDataset) -> None:
    assert len({event["event_id"] for event in small_dataset.events}) == len(
        small_dataset.events
    )
    assert {event["event_name"] for event in small_dataset.events} <= set(EVENT_NAMES)
    for event in small_dataset.events:
        validated = validate_event_envelope(envelope(event))
        assert validated["event_id"] == event["event_id"]
        assert event["source"] == "synthetic"
        assert event["data_origin"] == "synthetic"
        assert event["schema_version"] == "1.0.0"


def test_event_dates_and_ingestion(small_dataset: GeneratedDataset) -> None:
    for event in small_dataset.events:
        timestamp = datetime.fromisoformat(event["event_timestamp"])
        ingestion = datetime.fromisoformat(event["ingestion_timestamp"])
        assert ingestion >= timestamp
        assert event["event_date"] == timestamp.astimezone(SHANGHAI).date().isoformat()
        assert event["is_online_eligible"] is (not event["is_late"])



@pytest.mark.parametrize(
    "event_name",
    [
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
    ],
)
def test_each_event_name_has_properties(small_dataset: GeneratedDataset, event_name: str) -> None:
    matching = [event for event in small_dataset.events if event["event_name"] == event_name]
    assert matching, event_name
    assert all(isinstance(event["event_properties"], dict) for event in matching)


def test_registration_success_has_identified_user(small_dataset: GeneratedDataset) -> None:
    users = {str(user["user_id"]) for user in small_dataset.users}
    for event in small_dataset.events:
        if event["event_name"] == "registration":
            assert event["event_properties"]["registration_status"] == "success"
            assert event["user_id"] in users
        if event["event_name"] == "login":
            assert event["event_properties"]["login_status"] == "success"
            assert event["user_id"] in users


def test_session_invariants(small_dataset: GeneratedDataset) -> None:
    sessions: dict[str, list[dict[str, object]]] = {}
    for event in small_dataset.events:
        sessions.setdefault(str(event["session_id"]), []).append(event)
    for session_events in sessions.values():
        ordered = sorted(session_events, key=lambda event: str(event["event_timestamp"]))
        assert ordered[0]["event_name"] == "app_launch"
        assert len({event["device_id"] for event in ordered}) == 1
        assert len({event["app_id"] for event in ordered}) == 1
        identified = [event["user_id"] for event in ordered if event["user_id"] is not None]
        assert len(set(identified)) <= 1


def test_event_properties_are_not_free_text(small_dataset: GeneratedDataset) -> None:
    for event in small_dataset.events:
        props = event["event_properties"]
        assert "password" not in props
        assert "phone" not in props
        assert "email" not in props
