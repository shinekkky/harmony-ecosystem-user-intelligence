"""End-to-end synthetic dataset generation and isolated anomaly injection."""

from __future__ import annotations

import random
from typing import Any

from .applications import generate_applications
from .behavior_model import generate_events, update_device_seen
from .config import GenerationConfig
from .conversion import finalize_registration_and_conversion, mature_conversion_summary
from .devices import finalize_device_seen, generate_devices
from .distributions import new_uuid, rng_for
from .metadata import GeneratedDataset, build_metadata, dataset_digest
from .users import generate_users

_ANOMALY_KINDS = (
    "duplicate_event_id",
    "missing_user_foreign_key",
    "invalid_event_name",
    "invalid_event_properties",
    "wrong_event_date",
    "invalid_data_origin",
    "session_device_mismatch",
    "registration_user_mismatch",
)


def _inject_anomalies(
    dataset: GeneratedDataset, config: GenerationConfig, rng: random.Random
) -> None:
    """Mutate an isolated anomaly profile only; never called for clean profiles."""
    if not dataset.events or config.invalid_event_ratio <= 0:
        return
    count = max(1, round(len(dataset.events) * config.invalid_event_ratio))
    indices = rng.sample(range(len(dataset.events)), min(count, len(dataset.events)))
    user_ids = [str(user["user_id"]) for user in dataset.users]
    device_ids = [str(device["device_id"]) for device in dataset.devices]
    for position, index in enumerate(indices):
        event = dataset.events[index]
        kind = _ANOMALY_KINDS[position % len(_ANOMALY_KINDS)]
        if kind == "duplicate_event_id" and len(dataset.events) > 1:
            event["event_id"] = dataset.events[(index + 1) % len(dataset.events)]["event_id"]
        elif kind == "missing_user_foreign_key":
            event["user_id"] = "usr_anomaly_missing"
        elif kind == "invalid_event_name":
            event["event_name"] = "anomaly_unknown_event"
        elif kind == "invalid_event_properties":
            event["event_properties"] = {}
        elif kind == "wrong_event_date":
            event["event_date"] = "1999-01-01"
        elif kind == "invalid_data_origin":
            event["data_origin"] = "external"
        elif kind == "session_device_mismatch":
            event["device_id"] = (
                device_ids[(index + 1) % len(device_ids)] if device_ids else "dev_anomaly_missing"
            )
        elif kind == "registration_user_mismatch" and user_ids:
            event["user_id"] = user_ids[(index + 1) % len(user_ids)]
            event["event_name"] = "registration"
            event["event_properties"] = {
                "registration_status": "success",
                "registration_channel": "organic",
            }
        event["is_anomaly"] = True
        event["anomaly_type"] = kind
    dataset.metadata["anomaly_types"] = list(_ANOMALY_KINDS)


def generate_dataset(
    config: GenerationConfig,
    *,
    elapsed_seconds: float | None = None,
    peak_memory_bytes: int | None = None,
) -> GeneratedDataset:
    """Build all entities. The same config and seed produce the same digest."""
    user_rng = rng_for(config.random_seed, "users")
    device_rng = rng_for(config.random_seed, "devices")
    app_rng = rng_for(config.random_seed, "applications")
    event_rng = rng_for(config.random_seed, "events")
    anomaly_rng = rng_for(config.random_seed, "anomalies")

    plans = generate_users(config, user_rng)
    devices = generate_devices(config, plans, device_rng)
    applications = generate_applications(config, app_rng)
    events = generate_events(config, plans, applications, event_rng)
    update_device_seen(devices, events)
    finalize_device_seen(devices, plans)
    conversion_counts = finalize_registration_and_conversion(plans, events, config)
    dataset = GeneratedDataset(
        users=[plan.user for plan in plans],
        devices=devices,
        applications=applications,
        events=events,
    )
    if config.dataset_kind == "anomaly_test":
        _inject_anomalies(dataset, config, anomaly_rng)
    dataset.metadata = build_metadata(
        config,
        dataset,
        conversion_summary=mature_conversion_summary(conversion_counts),
        elapsed_seconds=elapsed_seconds,
        peak_memory_bytes=peak_memory_bytes,
    )
    # Keep the digest stable after anomaly injection and before export.
    dataset.metadata["dataset_digest"] = dataset_digest(dataset)
    return dataset


def regenerate_digest(dataset: GeneratedDataset) -> str:
    """Recompute the data digest after a caller explicitly mutates records."""
    digest = dataset_digest(dataset)
    dataset.metadata["dataset_digest"] = digest
    return digest


def new_transaction_id(rng: random.Random) -> str:
    """Exposed for tests that need a synthetic UUID without importing internals."""
    return new_uuid(rng)


def event_sample(dataset: GeneratedDataset, count: int = 1) -> list[dict[str, Any]]:
    return dataset.events[:count]
