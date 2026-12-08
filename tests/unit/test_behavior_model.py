from collections import Counter, defaultdict
from datetime import datetime

from harmony_intelligence.generation.config import SHANGHAI
from harmony_intelligence.generation.metadata import GeneratedDataset


def _events_by_owner(dataset: GeneratedDataset) -> dict[str, list[dict[str, object]]]:
    device_owner = {str(device["device_id"]): str(device["user_id"]) for device in dataset.devices}
    result: dict[str, list[dict[str, object]]] = defaultdict(list)
    for event in dataset.events:
        result[device_owner[str(event["device_id"])]].append(event)
    return result


def test_activity_tiers_have_observable_differences(small_dataset: GeneratedDataset) -> None:
    by_user = _events_by_owner(small_dataset)
    tier_of = {str(user["user_id"]): str(user["user_type"]) for user in small_dataset.users}
    event_means: dict[str, float] = {}
    day_means: dict[str, float] = {}
    for tier in ("power", "regular", "casual", "dormant"):
        owners = [user_id for user_id, value in tier_of.items() if value == tier]
        event_means[tier] = sum(len(by_user[user_id]) for user_id in owners) / len(owners)
        day_means[tier] = sum(
            len({event["event_date"] for event in by_user[user_id]}) for user_id in owners
        ) / len(owners)
    assert event_means["power"] > event_means["regular"] > event_means["casual"]
    assert event_means["casual"] > event_means["dormant"]
    assert day_means["power"] > day_means["casual"] > day_means["dormant"]


def test_daytime_and_weekend_distribution(small_dataset: GeneratedDataset) -> None:
    hours = Counter(
        datetime.fromisoformat(str(event["event_timestamp"])).astimezone(SHANGHAI).hour
        for event in small_dataset.events
    )
    peak = sum(
        count
        for hour, count in hours.items()
        if 7 <= hour < 9 or 12 <= hour < 14 or 19 <= hour < 22
    )
    assert peak / len(small_dataset.events) > 0.5
    assert hours[21] > hours[3]

    weekend: Counter = Counter()
    weekday: Counter = Counter()
    for event in small_dataset.events:
        day = datetime.fromisoformat(str(event["event_timestamp"])).astimezone(SHANGHAI).date()
        (weekend if day.weekday() >= 5 else weekday)[day] += 1
    weekend_average = sum(weekend.values()) / len(weekend)
    weekday_average = sum(weekday.values()) / len(weekday)
    assert weekend_average > weekday_average * 1.1


def test_sessions_have_ordered_activity(small_dataset: GeneratedDataset) -> None:
    sessions: dict[str, list[dict[str, object]]] = defaultdict(list)
    for event in small_dataset.events:
        sessions[str(event["session_id"])].append(event)
    assert all(len(group) >= 1 for group in sessions.values())
    for group in sessions.values():
        ordered = sorted(group, key=lambda event: str(event["event_timestamp"]))
        if len(ordered) == 1:
            assert ordered[0]["event_name"] == "app_launch"
        else:
            assert ordered[-1]["event_name"] in {
                "app_background",
                "page_view",
                "click",
                "search",
                "favorite",
                "share",
                "purchase",
                "login",
                "registration",
            }
