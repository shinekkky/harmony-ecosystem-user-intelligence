"""Dataset container, deterministic digest, JSONL export and inspectable summaries."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import GenerationConfig


@dataclass(slots=True)
class GeneratedDataset:
    users: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    applications: list[dict[str, Any]]
    events: list[dict[str, Any]]
    metadata: dict[str, Any] = field(default_factory=dict)


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dataset_digest(dataset: GeneratedDataset) -> str:
    digest = hashlib.sha256()
    for name, records in (
        ("users", dataset.users),
        ("devices", dataset.devices),
        ("applications", dataset.applications),
        ("events", dataset.events),
    ):
        digest.update(name.encode("ascii"))
        for record in records:
            digest.update(_canonical(record).encode("utf-8"))
    return digest.hexdigest()


def build_metadata(
    config: GenerationConfig,
    dataset: GeneratedDataset,
    *,
    conversion_summary: dict[str, object],
    elapsed_seconds: float | None = None,
    peak_memory_bytes: int | None = None,
) -> dict[str, Any]:
    event_counts = Counter(str(event["event_name"]) for event in dataset.events)
    user_counts = Counter(str(user["user_type"]) for user in dataset.users)
    timestamps = sorted(str(event["event_timestamp"]) for event in dataset.events)
    late_count = sum(1 for event in dataset.events if event["is_late"])
    invalid_count = sum(1 for event in dataset.events if event["is_anomaly"])
    total_events = len(dataset.events)
    metadata: dict[str, Any] = {
        "dataset_kind": config.dataset_kind,
        "data_origin": "synthetic",
        "generation_version": config.generation_version,
        "profile": config.profile,
        "random_seed": config.random_seed,
        "config_sha256": config.config_sha256,
        "timezone": config.timezone,
        "observation_cutoff": config.observation_cutoff.isoformat(),
        "start_date": config.start_date.isoformat(),
        "end_date": config.end_date.isoformat(),
        "window_days": config.window_days,
        "registration_window_days": config.registration_window_days,
        "configured_counts": {
            "users": config.user_count,
            "applications": config.application_count,
            "device_count_min": config.device_count_min,
            "device_count_max": config.device_count_max,
        },
        "counts": {
            "users": len(dataset.users),
            "devices": len(dataset.devices),
            "applications": len(dataset.applications),
            "events": total_events,
            "registered_users": sum(
                1 for user in dataset.users if user["registration_status"] == "registered"
            ),
            "anonymous_users": sum(
                1 for user in dataset.users if user["registration_status"] == "anonymous"
            ),
        },
        "event_type_distribution": dict(sorted(event_counts.items())),
        "activity_distribution": {
            tier: {
                "users": count,
                "share": round(count / len(dataset.users), 6) if dataset.users else 0.0,
            }
            for tier, count in sorted(user_counts.items())
        },
        "registration": conversion_summary,
        "late_events": {
            "count": late_count,
            "ratio": round(late_count / total_events, 6) if total_events else 0.0,
            "configured_ratio": config.late_event_ratio,
        },
        "invalid_events": {
            "count": invalid_count,
            "ratio": round(invalid_count / total_events, 6) if total_events else 0.0,
            "configured_ratio": config.invalid_event_ratio,
            "isolated_from_clean": config.dataset_kind == "anomaly_test",
        },
        "time_range": {
            "first_event_timestamp": timestamps[0] if timestamps else None,
            "last_event_timestamp": timestamps[-1] if timestamps else None,
            "first_event_date": min(
                (str(event["event_date"]) for event in dataset.events), default=None
            ),
            "last_event_date": max(
                (str(event["event_date"]) for event in dataset.events), default=None
            ),
        },
        "performance": {
            "elapsed_seconds": round(elapsed_seconds, 3) if elapsed_seconds is not None else None,
            "peak_memory_bytes": peak_memory_bytes,
        },
        "notes": [
            "All records are synthetic; no real HarmonyOS internal data is used.",
            "event_source/event_version/data_origin map to source/schema_version/synthetic.",
            "anonymous_id is session-scoped generator metadata; "
            "Batch 0 analytics do not stitch it.",
            "app_domain is a generation-only dimension used to provide category diversity.",
            "The canonical event envelope remains Batch 0 schema_version 1.0.0.",
        ],
    }
    metadata["dataset_digest"] = dataset_digest(dataset)
    return metadata


def write_dataset(dataset: GeneratedDataset, output_dir: str | Path) -> Path:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    file_names = {
        "users": "users.jsonl",
        "devices": "devices.jsonl",
        "applications": "applications.jsonl",
        "events": "events.jsonl",
    }
    files: dict[str, dict[str, object]] = {}
    for key, filename in file_names.items():
        path = destination / filename
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for record in getattr(dataset, key):
                stream.write(_canonical(record) + "\n")
        files[filename] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "records": len(getattr(dataset, key)),
        }
    metadata = dict(dataset.metadata)
    metadata["files"] = files
    metadata["generated_at_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
    metadata_path = destination / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    dataset.metadata = metadata
    return destination


def load_dataset(input_dir: str | Path) -> GeneratedDataset:
    source = Path(input_dir)
    metadata_path = source / "metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"metadata.json not found under {source}")

    def read_jsonl(filename: str) -> list[dict[str, Any]]:
        path = source / filename
        if not path.is_file():
            raise FileNotFoundError(f"Dataset file not found: {path}")
        with path.open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream if line.strip()]

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    return GeneratedDataset(
        users=read_jsonl("users.jsonl"),
        devices=read_jsonl("devices.jsonl"),
        applications=read_jsonl("applications.jsonl"),
        events=read_jsonl("events.jsonl"),
        metadata=metadata,
    )


def dataset_summary(dataset: GeneratedDataset) -> dict[str, Any]:
    metadata = dataset.metadata
    counts = metadata.get("counts", {})
    return {
        "dataset_kind": metadata.get("dataset_kind"),
        "data_origin": metadata.get("data_origin"),
        "profile": metadata.get("profile"),
        "random_seed": metadata.get("random_seed"),
        "observation_cutoff": metadata.get("observation_cutoff"),
        "users": counts.get("users", len(dataset.users)),
        "devices": counts.get("devices", len(dataset.devices)),
        "applications": counts.get("applications", len(dataset.applications)),
        "events": counts.get("events", len(dataset.events)),
        "registered_users": counts.get("registered_users"),
        "anonymous_users": counts.get("anonymous_users"),
        "conversion": metadata.get("registration"),
        "event_type_distribution": metadata.get("event_type_distribution"),
        "activity_distribution": metadata.get("activity_distribution"),
        "time_range": metadata.get("time_range"),
        "late_events": metadata.get("late_events"),
        "dataset_digest": metadata.get("dataset_digest"),
    }
