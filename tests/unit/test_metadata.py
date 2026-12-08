from collections import Counter

from harmony_intelligence.generation.metadata import GeneratedDataset, dataset_digest


def test_metadata_counts_match_records(small_dataset: GeneratedDataset) -> None:
    metadata = small_dataset.metadata
    assert metadata["counts"]["users"] == len(small_dataset.users)
    assert metadata["counts"]["devices"] == len(small_dataset.devices)
    assert metadata["counts"]["applications"] == len(small_dataset.applications)
    assert metadata["counts"]["events"] == len(small_dataset.events)
    assert metadata["counts"]["users"] == metadata["configured_counts"]["users"]
    assert metadata["counts"]["applications"] == metadata["configured_counts"]["applications"]


def test_metadata_distributions_and_time_range(small_dataset: GeneratedDataset) -> None:
    metadata = small_dataset.metadata
    expected_events = Counter(str(event["event_name"]) for event in small_dataset.events)
    assert metadata["event_type_distribution"] == dict(sorted(expected_events.items()))
    assert sum(metadata["event_type_distribution"].values()) == len(small_dataset.events)
    assert sum(item["users"] for item in metadata["activity_distribution"].values()) == len(
        small_dataset.users
    )
    timestamps = sorted(str(event["event_timestamp"]) for event in small_dataset.events)
    assert metadata["time_range"]["first_event_timestamp"] == timestamps[0]
    assert metadata["time_range"]["last_event_timestamp"] == timestamps[-1]


def test_metadata_origin_seed_and_digest(small_dataset: GeneratedDataset, small_config) -> None:
    metadata = small_dataset.metadata
    assert metadata["data_origin"] == "synthetic"
    assert metadata["random_seed"] == small_config.random_seed
    assert metadata["dataset_kind"] == "clean"
    assert metadata["dataset_digest"] == dataset_digest(small_dataset)
    assert metadata["late_events"]["count"] == sum(
        1 for event in small_dataset.events if event["is_late"]
    )
