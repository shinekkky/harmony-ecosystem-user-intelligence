from datetime import datetime, timedelta

from harmony_intelligence.generation.config import SHANGHAI
from harmony_intelligence.generation.conversion import mature_conversion_summary
from harmony_intelligence.generation.metadata import GeneratedDataset


def _first_open(dataset: GeneratedDataset, user: dict[str, object]) -> datetime | None:
    anonymous_id = user["anonymous_id"]
    openings = [
        datetime.fromisoformat(str(event["event_timestamp"]))
        for event in dataset.events
        if event["anonymous_id"] == anonymous_id and event["event_name"] == "app_launch"
    ]
    return min(openings) if openings else None


def test_conversion_statuses_are_reconstructible(
    small_dataset: GeneratedDataset, small_config
) -> None:
    window = timedelta(days=small_config.registration_window_days)
    for user in small_dataset.users:
        first_open = _first_open(small_dataset, user)
        registration = user["registration_time"]
        if first_open is None:
            expected = "not_observed"
        elif registration is not None and datetime.fromisoformat(
            str(registration)
        ) <= first_open + window:
            expected = "converted"
        elif small_config.observation_cutoff < first_open + window:
            expected = "pending"
        else:
            expected = "not_converted"
        assert user["conversion_status"] == expected
        if user["conversion_status"] == "converted":
            assert registration is not None
            assert datetime.fromisoformat(str(registration)) >= first_open
        if user["conversion_status"] == "pending":
            assert registration is None
            assert small_config.observation_cutoff < first_open + window


def test_pending_samples_are_excluded_from_mature_rate(small_dataset: GeneratedDataset) -> None:
    summary = small_dataset.metadata["registration"]
    assert summary["pending"] > 0
    assert summary["mature_denominator"] == summary["converted"] + summary["not_converted"]
    assert summary["mature_denominator"] < len(small_dataset.users)
    assert 0.0 <= summary["conversion_rate"] <= 1.0


def test_mature_summary_handles_empty_denominator() -> None:
    summary = mature_conversion_summary(
        {"converted": 0, "not_converted": 0, "pending": 3, "not_observed": 0}
    )
    assert summary["mature_denominator"] == 0
    assert summary["conversion_rate"] is None
    assert summary["pending"] == 3


def test_registration_event_and_user_record_agree(small_dataset: GeneratedDataset) -> None:
    registration_events: dict[str, list[dict[str, object]]] = {}
    for event in small_dataset.events:
        if event["event_name"] == "registration":
            registration_events.setdefault(str(event["user_id"]), []).append(event)
    for user in small_dataset.users:
        events = registration_events.get(str(user["user_id"]), [])
        if user["registration_status"] == "registered":
            assert len(events) == 1
            event = events[0]
            assert event["event_properties"]["registration_status"] == "success"
            assert event["event_timestamp"] == user["registration_time"]
            assert event["event_properties"]["registration_channel"] == user[
                "registration_channel"
            ]
        else:
            assert events == []


def test_registration_start_precedes_success(small_dataset: GeneratedDataset) -> None:
    sessions: dict[str, list[dict[str, object]]] = {}
    for event in small_dataset.events:
        sessions.setdefault(str(event["session_id"]), []).append(event)
    for group in sessions.values():
        ordered = sorted(group, key=lambda event: str(event["event_timestamp"]))
        for index, event in enumerate(ordered):
            if event["event_name"] != "registration":
                continue
            starts = [
                earlier
                for earlier in ordered[:index]
                if earlier["event_name"] == "page_view"
                and earlier["event_properties"]["page_id"] == "registration_start"
            ]
            assert starts
            start_time = datetime.fromisoformat(str(starts[-1]["event_timestamp"]))
            assert start_time < datetime.fromisoformat(str(event["event_timestamp"]))
            assert event["event_date"] == datetime.fromisoformat(
                str(event["event_timestamp"])
            ).astimezone(SHANGHAI).date().isoformat()
