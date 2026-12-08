from datetime import datetime

from harmony_intelligence.generation.metadata import GeneratedDataset


def test_device_counts_and_ownership(small_dataset: GeneratedDataset, small_config) -> None:
    devices = small_dataset.devices
    users = {str(user["user_id"]) for user in small_dataset.users}
    assert small_config.device_count_min * len(users) <= len(devices) <= (
        small_config.device_count_max * len(users)
    )
    assert len({device["device_id"] for device in devices}) == len(devices)
    assert all(device["user_id"] in users for device in devices)
    per_user: dict[str, int] = {}
    for device in devices:
        per_user[str(device["user_id"])] = per_user.get(str(device["user_id"]), 0) + 1
    assert set(per_user) == users
    assert all(count >= 1 for count in per_user.values())


def test_device_time_and_catalogue_fields(small_dataset: GeneratedDataset) -> None:
    for device in small_dataset.devices:
        first = datetime.fromisoformat(device["first_seen_at"])
        last = datetime.fromisoformat(device["last_seen_at"])
        assert first <= last
        assert device["device_type"] in {"phone", "tablet", "wearable", "other"}
        assert device["os_family"] in {"aurora_os", "nimbus_os", "lumen_os"}
        assert device["os_version"]
        assert device["device_model"]
        assert device["data_origin"] == "synthetic"
