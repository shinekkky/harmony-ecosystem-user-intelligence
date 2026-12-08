from datetime import datetime

from harmony_intelligence.generation.metadata import GeneratedDataset


def test_user_count_and_unique_ids(small_dataset: GeneratedDataset, small_config) -> None:
    users = small_dataset.users
    assert len(users) == small_config.user_count
    assert len({user["user_id"] for user in users}) == len(users)
    assert len({user["anonymous_id"] for user in users}) == len(users)
    assert all(user["source"] == "synthetic" for user in users)
    assert all(user["data_origin"] == "synthetic" for user in users)


def test_registration_state_is_consistent(small_dataset: GeneratedDataset) -> None:
    for user in small_dataset.users:
        created = datetime.fromisoformat(user["created_at"])
        if user["registration_status"] == "registered":
            assert user["registration_time"] is not None
            assert user["registration_channel"] is not None
            assert datetime.fromisoformat(user["registration_time"]) >= created
        else:
            assert user["registration_time"] is None
            assert user["registration_channel"] is None
        assert user["conversion_status"] in {
            "converted",
            "not_converted",
            "pending",
            "not_observed",
        }


def test_no_real_personal_identifiers(small_dataset: GeneratedDataset) -> None:
    forbidden = {"name", "email", "phone", "mobile", "id_card", "password", "address"}
    for user in small_dataset.users:
        assert not forbidden.intersection(user)
        assert user["user_id"].startswith("usr_")
        assert user["anonymous_id"].startswith("anon_")
