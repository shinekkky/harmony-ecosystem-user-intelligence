from pathlib import Path

import pytest

from harmony_intelligence.generation.config import load_generation_config
from harmony_intelligence.generation.generator import generate_dataset
from harmony_intelligence.generation.metadata import GeneratedDataset
from harmony_intelligence.generation.validators import validate_dataset

ROOT = Path(__file__).resolve().parents[2]


def test_clean_dataset_has_zero_contract_errors(
    small_dataset: GeneratedDataset, small_config
) -> None:
    report = validate_dataset(small_dataset, small_config)
    assert report.is_clean
    assert report.invalid_records == 0
    assert report.validation_pass_rate == 1.0
    assert report.error_counts_by_type == {}


def test_late_event_flags_are_identified(small_dataset: GeneratedDataset, small_config) -> None:
    report = validate_dataset(small_dataset, small_config)
    assert "late_event" in report.warning_counts_by_type
    late_events = [event for event in small_dataset.events if event["is_late"]]
    assert late_events
    for event in late_events:
        from datetime import date, datetime

        event_day = date.fromisoformat(event["event_date"])
        cutoff = small_config.cutoff_for_event_date(event_day)
        assert datetime.fromisoformat(event["ingestion_timestamp"]) >= cutoff
        assert event["is_online_eligible"] is False


def test_anomaly_profile_is_isolated_and_detected(tmp_path: Path) -> None:
    config = load_generation_config(ROOT / "configs" / "generation_anomaly.toml")
    dataset = generate_dataset(config)
    assert dataset.metadata["dataset_kind"] == "anomaly_test"
    assert dataset.metadata["invalid_events"]["isolated_from_clean"] is True
    assert dataset.metadata["invalid_events"]["count"] > 0
    report = validate_dataset(dataset, config)
    assert not report.is_clean
    assert report.invalid_records > 0
    assert {
        "duplicate_primary_key",
        "event_name_invalid",
        "invalid_time_logic",
        "data_origin_invalid",
    } <= set(report.error_counts_by_type)


def test_clean_profile_never_contains_anomalies(small_dataset: GeneratedDataset) -> None:
    assert small_dataset.metadata["dataset_kind"] == "clean"
    assert small_dataset.metadata["invalid_events"]["count"] == 0
    assert all(event["is_anomaly"] is False for event in small_dataset.events)


def test_validation_output_contract(small_dataset: GeneratedDataset, small_config) -> None:
    report = validate_dataset(small_dataset, small_config)
    payload = report.to_dict()
    for field in (
        "total_records",
        "valid_records",
        "invalid_records",
        "validation_pass_rate",
        "error_counts_by_type",
        "warning_counts_by_type",
        "is_clean",
    ):
        assert field in payload
    assert payload["total_records"] == (
        len(small_dataset.users)
        + len(small_dataset.devices)
        + len(small_dataset.applications)
        + len(small_dataset.events)
    )


@pytest.mark.parametrize("mutation", ["duplicate", "bad_origin"])
def test_validator_catches_explicit_contract_breaks(
    small_dataset: GeneratedDataset, small_config, mutation: str
) -> None:
    import copy

    dataset = copy.deepcopy(small_dataset)
    if mutation == "duplicate":
        dataset.events[1]["event_id"] = dataset.events[0]["event_id"]
    else:
        dataset.events[0]["data_origin"] = "external"
    dataset.metadata["dataset_digest"] = ""
    report = validate_dataset(dataset, small_config)
    assert not report.is_clean
    assert (mutation == "duplicate" and "duplicate_primary_key" in report.error_counts_by_type) or (
        mutation == "bad_origin" and "data_origin_invalid" in report.error_counts_by_type
    )
