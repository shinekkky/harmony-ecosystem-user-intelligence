"""Independent validation of generated datasets against Batch 0 and Batch 1.1 rules."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from harmony_intelligence.common.event_schema import (
    EventValidationError,
    validate_event_envelope,
)

from .config import SHANGHAI, TIERS, GenerationConfig
from .events import EVENT_NAMES, envelope
from .metadata import GeneratedDataset, dataset_digest

USER_REQUIRED = (
    "user_id",
    "anonymous_id",
    "created_at",
    "registration_status",
    "registration_time",
    "registration_channel",
    "country_region",
    "acquisition_channel",
    "user_type",
    "region",
    "device_primary_type",
    "account_status",
    "conversion_status",
    "updated_at",
    "source",
    "data_origin",
)
DEVICE_REQUIRED = (
    "device_id",
    "user_id",
    "device_type",
    "os_family",
    "os_version",
    "device_model",
    "network_type",
    "first_seen_at",
    "last_seen_at",
    "source",
    "data_origin",
)
APPLICATION_REQUIRED = (
    "app_id",
    "app_name",
    "app_category",
    "app_domain",
    "app_version",
    "service_type",
    "launch_date",
    "created_at",
    "source",
    "data_origin",
)
EVENT_REQUIRED = (
    "event_id",
    "event_name",
    "user_id",
    "anonymous_id",
    "device_id",
    "app_id",
    "app_version",
    "session_id",
    "event_timestamp",
    "event_date",
    "event_properties",
    "ingestion_timestamp",
    "source",
    "schema_version",
    "data_origin",
    "is_online_eligible",
    "is_late",
    "is_anomaly",
)
REGIONS = {"east", "central", "west", "northeast", "unknown"}
CHANNELS = {"organic", "campaign", "referral", "other"}
DEVICE_TYPES = {"phone", "tablet", "wearable", "other"}
NETWORKS = {"wifi", "cellular", "ethernet", "offline", "other"}
APP_CATEGORIES = {"travel", "shopping", "learning", "entertainment", "other"}
APP_DOMAINS = {
    "productivity",
    "entertainment",
    "shopping",
    "education",
    "finance",
    "travel",
    "health",
    "utility",
}
SERVICE_TYPES = {"content", "transactional", "mixed", "other"}
CONTENT_CATEGORIES = {"tourism_guide", "product_review", "course", "entertainment_media", "other"}
SERVICE_CATEGORIES = {
    "trip_booking",
    "retail_checkout",
    "course_enrollment",
    "entertainment_subscription",
    "other",
}


@dataclass(slots=True)
class ValidationIssue:
    entity: str
    record_key: str
    code: str
    severity: str
    message: str


@dataclass(slots=True)
class ValidationReport:
    total_records: int
    valid_records: int
    invalid_records: int
    validation_pass_rate: float
    error_counts_by_type: dict[str, int]
    warning_counts_by_type: dict[str, int]
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "validation_pass_rate": self.validation_pass_rate,
            "error_counts_by_type": self.error_counts_by_type,
            "warning_counts_by_type": self.warning_counts_by_type,
            "is_clean": self.is_clean,
        }


class _Collector:
    def __init__(self) -> None:
        self.errors: list[ValidationIssue] = []
        self.warnings: list[ValidationIssue] = []
        self.invalid_keys: set[str] = set()

    def error(self, entity: str, record_key: str, code: str, message: str) -> None:
        self.errors.append(ValidationIssue(entity, record_key, code, "error", message))
        self.invalid_keys.add(record_key)

    def warning(self, entity: str, record_key: str, code: str, message: str) -> None:
        self.warnings.append(ValidationIssue(entity, record_key, code, "warning", message))


def _uuid_text(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value.lower()
    except ValueError:
        return False


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _is_number(value: object) -> bool:
    return type(value) in (int, float)


def _validate_properties(event: dict[str, Any]) -> list[str]:
    name = event.get("event_name")
    props = event.get("event_properties")
    if not isinstance(props, dict):
        return ["event_properties must be an object"]
    allowed: dict[str, set[str]] = {
        "app_launch": {"launch_type"},
        "app_background": {"background_reason"},
        "page_view": {"page_id", "content_category", "service_category"},
        "search": {"keyword_category", "result_count", "search_source"},
        "click": {"target_id", "search_event_id", "content_category", "service_category"},
        "favorite": {"favorite_target_id", "content_category", "service_category"},
        "share": {
            "share_target_id",
            "share_channel",
            "content_category",
            "service_category",
        },
        "purchase": {
            "product_category",
            "transaction_amount",
            "currency",
            "payment_status",
            "transaction_id",
            "service_category",
        },
        "registration": {"registration_status", "registration_channel"},
        "login": {"login_status"},
    }
    if name not in allowed:
        return []
    unknown = set(props) - allowed[name]
    if unknown:
        return [f"unknown properties: {sorted(unknown)}"]
    errors: list[str] = []

    def require(*keys: str) -> None:
        for key in keys:
            if key not in props:
                errors.append(f"missing property {key}")

    def enum(key: str, values: set[str], nullable: bool = False) -> None:
        value = props.get(key)
        if value is None and nullable:
            return
        if value not in values:
            errors.append(f"{key} has invalid enum value {value!r}")

    if name == "app_launch":
        require("launch_type")
        enum("launch_type", {"cold", "warm"})
    elif name == "app_background":
        require("background_reason")
        enum("background_reason", {"user_leave", "system_interrupt", "other"})
    elif name == "page_view":
        require("page_id")
        if "page_id" in props and (not isinstance(props["page_id"], str) or not props["page_id"]):
            errors.append("page_id must be nonempty text")
        enum("content_category", CONTENT_CATEGORIES, nullable=True)
        enum("service_category", SERVICE_CATEGORIES, nullable=True)
    elif name == "search":
        require("keyword_category", "result_count", "search_source")
        enum("keyword_category", {"travel", "shopping", "learning", "entertainment", "other"})
        count = props.get("result_count")
        if type(count) is not int or not 0 <= count <= 2_147_483_647:
            errors.append("result_count must be a JSON integer in [0, 2147483647]")
        enum("search_source", {"global", "in_app", "recommendation", "other"})
    elif name == "click":
        require("target_id")
        if "target_id" in props and (
            not isinstance(props["target_id"], str) or not props["target_id"]
        ):
            errors.append("target_id must be nonempty text")
        ref = props.get("search_event_id")
        if ref is not None and not _uuid_text(ref):
            errors.append("search_event_id must be null or a UUID")
        enum("content_category", CONTENT_CATEGORIES, nullable=True)
        enum("service_category", SERVICE_CATEGORIES, nullable=True)
    elif name == "favorite":
        require("favorite_target_id")
        enum("content_category", CONTENT_CATEGORIES, nullable=True)
        enum("service_category", SERVICE_CATEGORIES, nullable=True)
    elif name == "share":
        require("share_target_id", "share_channel")
        enum("share_channel", {"in_app", "external_simulated", "copy_link", "other"})
        enum("content_category", CONTENT_CATEGORIES, nullable=True)
        enum("service_category", SERVICE_CATEGORIES, nullable=True)
    elif name == "purchase":
        require(
            "product_category",
            "transaction_amount",
            "currency",
            "payment_status",
            "transaction_id",
        )
        enum("product_category", {"digital_content", "physical_goods", "service", "other"})
        amount = props.get("transaction_amount")
        if not _is_number(amount) or not 0 <= float(amount) <= 9_999_999_999_999_999.99:
            errors.append("transaction_amount must be a nonnegative JSON number")
        elif round(float(amount), 2) != float(amount):
            errors.append("transaction_amount must have at most two decimal places")
        currency = props.get("currency")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isupper():
            errors.append("currency must be an uppercase ISO 4217 code")
        enum("payment_status", {"success", "failed", "pending"})
        if not _uuid_text(props.get("transaction_id")):
            errors.append("transaction_id must be a UUID")
        enum("service_category", SERVICE_CATEGORIES, nullable=True)
    elif name == "registration":
        require("registration_status", "registration_channel")
        enum("registration_status", {"success", "failed"})
        enum("registration_channel", CHANNELS)
    elif name == "login":
        require("login_status")
        enum("login_status", {"success", "failed"})
    return errors


def validate_dataset(dataset: GeneratedDataset, config: GenerationConfig) -> ValidationReport:
    collector = _Collector()
    users = dataset.users
    devices = dataset.devices
    apps = dataset.applications
    events = dataset.events
    users_by_id: dict[str, dict[str, Any]] = {}
    devices_by_id: dict[str, dict[str, Any]] = {}
    apps_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    events_by_id: dict[str, dict[str, Any]] = {}
    events_by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    events_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    events_by_anonymous: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for index, user in enumerate(users):
        key = f"user:{index}"
        for name in USER_REQUIRED:
            if name not in user:
                collector.error("user", key, "missing_field", f"missing {name}")
        user_id = user.get("user_id")
        if not isinstance(user_id, str) or not user_id:
            collector.error("user", key, "user_id_invalid", "user_id must be nonempty text")
        elif user_id in users_by_id:
            collector.error("user", key, "duplicate_primary_key", f"duplicate user_id {user_id}")
        else:
            users_by_id[user_id] = user
        if user.get("source") != "synthetic" or user.get("data_origin") != "synthetic":
            collector.error(
                "user", key, "data_origin_invalid", "source/data_origin must be synthetic"
            )
        if user.get("registration_status") not in {"registered", "anonymous"}:
            collector.error(
                "user", key, "registration_state_inconsistent", "bad registration_status"
            )
        created = _timestamp(user.get("created_at"))
        updated = _timestamp(user.get("updated_at"))
        if created is None or updated is None:
            collector.error("user", key, "invalid_time_logic", "created_at/updated_at invalid")
        else:
            if updated < created:
                collector.error("user", key, "invalid_time_logic", "updated_at precedes created_at")
            if not config.window_start <= created < config.window_end:
                collector.error("user", key, "time_range_violation", "created_at outside window")
        registration_time = user.get("registration_time")
        if user.get("registration_status") == "registered":
            if registration_time is None or user.get("registration_channel") is None:
                collector.error(
                    "user",
                    key,
                    "registration_state_inconsistent",
                    "registered user lacks time/channel",
                )
            else:
                parsed = _timestamp(registration_time)
                if parsed is None or created is None or parsed < created:
                    collector.error(
                        "user", key, "invalid_time_logic", "registration precedes user creation"
                    )
                if user.get("registration_channel") != user.get("acquisition_channel"):
                    collector.error(
                        "user", key, "registration_state_inconsistent", "channel mismatch"
                    )
        elif registration_time is not None or user.get("registration_channel") is not None:
            collector.error(
                "user",
                key,
                "registration_state_inconsistent",
                "anonymous user has registration data",
            )
        if user.get("country_region") not in REGIONS or user.get("region") not in REGIONS:
            collector.error("user", key, "registration_state_inconsistent", "invalid region")
        if user.get("acquisition_channel") not in CHANNELS:
            collector.error("user", key, "registration_state_inconsistent", "invalid channel")
        if user.get("user_type") not in TIERS:
            collector.error("user", key, "registration_state_inconsistent", "invalid user_type")
        if user.get("conversion_status") not in {
            "converted",
            "not_converted",
            "pending",
            "not_observed",
        }:
            collector.error(
                "user", key, "registration_state_inconsistent", "invalid conversion_status"
            )
        anonymous_id = user.get("anonymous_id")
        if not isinstance(anonymous_id, str) or not anonymous_id:
            collector.error("user", key, "missing_field", "anonymous_id must be nonempty")

    anonymous_seen: set[str] = set()
    for index, user in enumerate(users):
        anonymous_id = user.get("anonymous_id")
        if isinstance(anonymous_id, str):
            if anonymous_id in anonymous_seen:
                collector.error(
                    "user", f"user:{index}", "duplicate_primary_key", "duplicate anonymous_id"
                )
            anonymous_seen.add(anonymous_id)

    for index, device in enumerate(devices):
        key = f"device:{index}"
        for name in DEVICE_REQUIRED:
            if name not in device:
                collector.error("device", key, "missing_field", f"missing {name}")
        device_id = device.get("device_id")
        if not isinstance(device_id, str) or not device_id:
            collector.error("device", key, "missing_field", "device_id invalid")
        elif device_id in devices_by_id:
            collector.error("device", key, "duplicate_primary_key", f"duplicate {device_id}")
        else:
            devices_by_id[device_id] = device
        if device.get("user_id") not in users_by_id:
            collector.error("device", key, "foreign_key_missing", "unknown user_id")
        if device.get("device_type") not in DEVICE_TYPES:
            collector.error("device", key, "device_association_inconsistent", "invalid device_type")
        if device.get("network_type") not in NETWORKS:
            collector.error(
                "device", key, "device_association_inconsistent", "invalid network_type"
            )
        if (
            not device.get("os_family")
            or not device.get("os_version")
            or not device.get("device_model")
        ):
            collector.error("device", key, "missing_field", "device catalogue fields required")
        if device.get("source") != "synthetic" or device.get("data_origin") != "synthetic":
            collector.error(
                "device", key, "data_origin_invalid", "source/data_origin must be synthetic"
            )
        first = _timestamp(device.get("first_seen_at"))
        last = _timestamp(device.get("last_seen_at"))
        if first is None or last is None:
            collector.error("device", key, "missing_field", "first/last seen required")
        elif first > last:
            collector.error("device", key, "invalid_time_logic", "first_seen_at after last_seen_at")
        owner = users_by_id.get(str(device.get("user_id")))
        if owner and first and _timestamp(owner.get("created_at")):
            if first < _timestamp(owner.get("created_at")):  # type: ignore[operator]
                collector.error(
                    "device", key, "invalid_time_logic", "device seen before owner exists"
                )

    for index, app in enumerate(apps):
        key = f"application:{index}"
        for name in APPLICATION_REQUIRED:
            if name not in app:
                collector.error("application", key, "missing_field", f"missing {name}")
        app_key = (str(app.get("app_id")), str(app.get("app_version")))
        if app_key in apps_by_key:
            collector.error("application", key, "duplicate_primary_key", "duplicate app version")
        else:
            apps_by_key[app_key] = app
        if app.get("app_category") not in APP_CATEGORIES:
            collector.error("application", key, "event_properties_invalid", "invalid app_category")
        if app.get("app_domain") not in APP_DOMAINS:
            collector.error("application", key, "event_properties_invalid", "invalid app_domain")
        if app.get("service_type") not in SERVICE_TYPES:
            collector.error("application", key, "event_properties_invalid", "invalid service_type")
        launch = app.get("launch_date")
        if not isinstance(launch, str):
            collector.error("application", key, "invalid_time_logic", "launch_date invalid")
        else:
            try:
                launch_date = date.fromisoformat(launch)
            except ValueError:
                collector.error("application", key, "invalid_time_logic", "launch_date invalid")
            else:
                if launch_date > config.end_date:
                    collector.error(
                        "application", key, "time_range_violation", "launch after window"
                    )
        if app.get("source") != "synthetic" or app.get("data_origin") != "synthetic":
            collector.error(
                "application", key, "data_origin_invalid", "source/data_origin must be synthetic"
            )

    registration_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, event in enumerate(events):
        key = f"event:{index}"
        for name in EVENT_REQUIRED:
            if name not in event:
                collector.error("event", key, "missing_field", f"missing {name}")
        event_id = event.get("event_id")
        if not isinstance(event_id, str):
            collector.error("event", key, "missing_field", "event_id invalid")
        elif event_id in events_by_id:
            collector.error("event", key, "duplicate_primary_key", f"duplicate {event_id}")
        else:
            events_by_id[event_id] = event
        if event.get("event_name") not in EVENT_NAMES:
            collector.error("event", key, "event_name_invalid", "unknown event_name")
        if event.get("source") != "synthetic":
            collector.error("event", key, "data_origin_invalid", "source must be synthetic")
        if event.get("data_origin") != "synthetic":
            collector.error("event", key, "data_origin_invalid", "data_origin must be synthetic")
        if event.get("schema_version") != "1.0.0":
            collector.error("event", key, "event_field_missing", "schema_version must be 1.0.0")
        try:
            validate_event_envelope(envelope(event))
        except EventValidationError as exc:
            collector.error("event", key, "event_field_missing", str(exc))
        event_time = _timestamp(event.get("event_timestamp"))
        event_date = event.get("event_date")
        ingestion = _timestamp(event.get("ingestion_timestamp"))
        if event_time is None:
            collector.error("event", key, "invalid_time_logic", "event_timestamp invalid")
            collector.error("event", key, "time_range_violation", "event_timestamp invalid")
        else:
            if not config.window_start <= event_time < config.window_end:
                collector.error("event", key, "time_range_violation", "event outside window")
            derived_date = event_time.astimezone(SHANGHAI).date().isoformat()
            if derived_date != event_date:
                collector.error("event", key, "invalid_time_logic", "event_date not derived")
        if ingestion is None:
            collector.error("event", key, "invalid_time_logic", "ingestion_timestamp invalid")
        elif event_time is not None:
            if ingestion < event_time:
                collector.error("event", key, "invalid_time_logic", "ingestion precedes event")
            if ingestion > config.observation_cutoff:
                collector.error("event", key, "time_range_violation", "ingestion after cutoff")
            if isinstance(event_date, str):
                try:
                    cutoff = config.cutoff_for_event_date(date.fromisoformat(event_date))
                except ValueError:
                    cutoff = None
                if cutoff is not None:
                    expected_late = ingestion >= cutoff
                    if event.get("is_late") is not expected_late:
                        collector.error(
                            "event", key, "late_event_flag_inconsistent", "is_late mismatch"
                        )
                    if event.get("is_online_eligible") is not (not expected_late):
                        collector.error(
                            "event",
                            key,
                            "late_event_flag_inconsistent",
                            "is_online_eligible mismatch",
                        )
        for message in _validate_properties(event):
            collector.error("event", key, "event_properties_invalid", message)

        user_id = event.get("user_id")
        owner_id = user_id
        if owner_id is None:
            device_owner = devices_by_id.get(str(event.get("device_id")))
            owner_id = device_owner.get("user_id") if device_owner else None
        owner = users_by_id.get(str(owner_id)) if owner_id is not None else None
        if owner is not None and event_time is not None:
            owner_created = _timestamp(owner.get("created_at"))
            if owner_created is not None and event_time < owner_created:
                collector.error(
                    "event", key, "time_range_violation", "event precedes owning user creation"
                )
        app_record = apps_by_key.get(app_key)
        if app_record is not None and event_time is not None:
            try:
                if (
                    date.fromisoformat(str(app_record.get("launch_date")))
                    > event_time.astimezone(SHANGHAI).date()
                ):
                    collector.error(
                        "event", key, "time_range_violation", "event precedes app launch"
                    )
            except ValueError:
                pass
        if user_id is not None and user_id not in users_by_id:
            collector.error("event", key, "foreign_key_missing", f"unknown user_id {user_id}")
        device_id = event.get("device_id")
        if device_id not in devices_by_id:
            collector.error("event", key, "foreign_key_missing", f"unknown device_id {device_id}")
        app_key = (str(event.get("app_id")), str(event.get("app_version")))
        if app_key not in apps_by_key:
            collector.error("event", key, "foreign_key_missing", f"unknown app {app_key}")
        session_id = event.get("session_id")
        if not _uuid_text(session_id):
            collector.error("event", key, "session_lifecycle_invalid", "session_id is not UUID")
        if isinstance(session_id, str):
            events_by_session[session_id].append(event)
        if isinstance(user_id, str):
            events_by_user[user_id].append(event)
        anonymous_id = event.get("anonymous_id")
        if isinstance(anonymous_id, str):
            events_by_anonymous[anonymous_id].append(event)
        if (
            event.get("event_name") == "registration"
            and event.get("event_properties", {}).get("registration_status") == "success"
        ):
            if not isinstance(user_id, str) or user_id not in users_by_id:
                collector.error(
                    "event",
                    key,
                    "registration_event_inconsistent",
                    "success registration needs user",
                )
            else:
                registration_by_user[user_id].append(event)
        if (
            event.get("event_name") == "login"
            and event.get("event_properties", {}).get("login_status") == "success"
        ):
            if not isinstance(user_id, str) or user_id not in users_by_id:
                collector.error(
                    "event", key, "event_properties_invalid", "success login needs user"
                )
        if event.get("event_name") == "click" and isinstance(event.get("event_properties"), dict):
            ref = event["event_properties"].get("search_event_id")
            if ref is not None:
                target = events_by_id.get(str(ref))
                if target is None:
                    collector.error(
                        "event", key, "event_properties_invalid", "search reference missing"
                    )
                else:
                    search_time = _timestamp(target.get("event_timestamp"))
                    click_time = _timestamp(event.get("event_timestamp"))
                    if (
                        target.get("event_name") != "search"
                        or target.get("session_id") != session_id
                        or target.get("app_id") != event.get("app_id")
                        or target.get("user_id") != user_id
                        or search_time is None
                        or click_time is None
                        or not search_time < click_time < search_time + timedelta(minutes=30)
                    ):
                        collector.error(
                            "event", key, "event_properties_invalid", "invalid search attribution"
                        )

    # Session invariants and observed registration-start ordering.
    for session_id, group in events_by_session.items():
        group_sorted = sorted(group, key=lambda item: str(item.get("event_timestamp")))
        if len({event.get("device_id") for event in group}) != 1:
            collector.error("session", session_id, "session_lifecycle_invalid", "device changes")
        if len({event.get("app_id") for event in group}) != 1:
            collector.error("session", session_id, "session_lifecycle_invalid", "app changes")
        if len({event.get("anonymous_id") for event in group}) != 1:
            collector.error(
                "session", session_id, "session_lifecycle_invalid", "anonymous id changes"
            )
        non_null_users = {
            event.get("user_id") for event in group if event.get("user_id") is not None
        }
        if len(non_null_users) > 1:
            collector.error("session", session_id, "session_lifecycle_invalid", "multiple users")
        first_non_null = next(
            (index for index, event in enumerate(group_sorted) if event.get("user_id") is not None),
            None,
        )
        if first_non_null is not None:
            bound = group_sorted[first_non_null].get("user_id")
            for later in group_sorted[first_non_null:]:
                if later.get("user_id") not in {None, bound}:
                    collector.error(
                        "session", session_id, "session_lifecycle_invalid", "identity rebound"
                    )
        registrations = [
            event
            for event in group_sorted
            if event.get("event_name") == "registration"
            and event.get("event_properties", {}).get("registration_status") == "success"
        ]
        for registration in registrations:
            registration_time = _timestamp(registration.get("event_timestamp"))
            starts = [
                event
                for event in group_sorted
                if event.get("event_name") == "page_view"
                and event.get("event_properties", {}).get("page_id") == "registration_start"
            ]
            if not starts:
                collector.error(
                    "session",
                    session_id,
                    "registration_event_inconsistent",
                    "no registration start",
                )
            elif registration_time is not None and not any(
                (_timestamp(start.get("event_timestamp")) or registration_time) < registration_time
                for start in starts
            ):
                collector.error(
                    "session",
                    session_id,
                    "registration_event_inconsistent",
                    "start not before success",
                )
        if not group:
            collector.error("session", session_id, "session_lifecycle_invalid", "empty session")

    # User registration and conversion reconstruction.
    conversion_counts = Counter()
    for index, user in enumerate(users):
        key = f"user:{index}"
        user_id = str(user.get("user_id"))
        registration_events = sorted(
            registration_by_user.get(user_id, []),
            key=lambda event: (str(event.get("event_timestamp")), str(event.get("event_id"))),
        )
        registration_time = _timestamp(user.get("registration_time"))
        if registration_events:
            expected = _timestamp(registration_events[0].get("event_timestamp"))
            if user.get("registration_status") != "registered":
                collector.error(
                    "user",
                    key,
                    "registration_state_inconsistent",
                    "registration event but anonymous",
                )
            if registration_time != expected:
                collector.error(
                    "user", key, "registration_event_inconsistent", "registration_time mismatch"
                )
            if user.get("registration_channel") != registration_events[0]["event_properties"].get(
                "registration_channel"
            ):
                collector.error(
                    "user", key, "registration_event_inconsistent", "registration channel mismatch"
                )
        elif user.get("registration_status") == "registered":
            collector.error(
                "user", key, "registration_event_inconsistent", "registered without success event"
            )
        anonymous_id = user.get("anonymous_id")
        first_open = None
        if isinstance(anonymous_id, str):
            openings = [
                _timestamp(event.get("event_timestamp"))
                for event in events_by_anonymous.get(anonymous_id, [])
                if event.get("event_name") == "app_launch"
            ]
            first_open = min((value for value in openings if value is not None), default=None)
        expected_status = "not_observed"
        if first_open is not None:
            if registration_time is not None and registration_time <= first_open + timedelta(
                days=config.registration_window_days
            ):
                expected_status = "converted"
            elif config.observation_cutoff < first_open + timedelta(
                days=config.registration_window_days
            ):
                expected_status = "pending"
            else:
                expected_status = "not_converted"
        if user.get("conversion_status") != expected_status:
            collector.error(
                "user",
                key,
                "registration_event_inconsistent",
                f"conversion_status {user.get('conversion_status')} != {expected_status}",
            )
        conversion_counts[expected_status] += 1
        if expected_status == "not_observed":
            collector.warning("user", key, "user_without_events", "no first app launch")
        if expected_status == "pending":
            collector.warning("user", key, "pending_sample", "observation window not mature")

    # Metadata and counts.
    metadata = dataset.metadata
    if metadata.get("dataset_kind") != config.dataset_kind:
        collector.error("metadata", "metadata", "count_mismatch", "dataset_kind mismatch")
    if metadata.get("data_origin") != "synthetic":
        collector.error("metadata", "metadata", "data_origin_invalid", "metadata origin")
    counts = metadata.get("counts", {})
    actual_counts = {
        "users": len(users),
        "devices": len(devices),
        "applications": len(apps),
        "events": len(events),
        "registered_users": sum(
            1 for user in users if user.get("registration_status") == "registered"
        ),
        "anonymous_users": sum(
            1 for user in users if user.get("registration_status") == "anonymous"
        ),
    }
    for name, actual in actual_counts.items():
        if counts.get(name) != actual:
            collector.error("metadata", "metadata", "count_mismatch", f"{name} metadata mismatch")
    if actual_counts["users"] != config.user_count:
        collector.error("metadata", "metadata", "count_mismatch", "user_count mismatch")
    if actual_counts["applications"] != config.application_count:
        collector.error("metadata", "metadata", "count_mismatch", "application_count mismatch")
    if (
        not config.device_count_min * config.user_count
        <= len(devices)
        <= (config.device_count_max * config.user_count)
    ):
        collector.error("metadata", "metadata", "count_mismatch", "device_count out of range")
    if not events:
        collector.error("metadata", "metadata", "count_mismatch", "empty event set")
    actual_late = sum(1 for event in events if event.get("is_late") is True)
    if metadata.get("late_events", {}).get("count") != actual_late:
        collector.error(
            "metadata", "metadata", "late_event_flag_inconsistent", "late metadata mismatch"
        )
    actual_invalid = sum(1 for event in events if event.get("is_anomaly") is True)
    if metadata.get("invalid_events", {}).get("count") != actual_invalid:
        collector.error("metadata", "metadata", "count_mismatch", "invalid metadata mismatch")
    if metadata.get("dataset_digest") != dataset_digest(dataset):
        collector.error("metadata", "metadata", "count_mismatch", "dataset digest mismatch")
    registration_summary = metadata.get("registration", {})
    for status in ("converted", "not_converted", "pending", "not_observed"):
        if registration_summary.get(status) != conversion_counts[status]:
            collector.error(
                "metadata", "metadata", "count_mismatch", f"conversion {status} mismatch"
            )
    mature = conversion_counts["converted"] + conversion_counts["not_converted"]
    if registration_summary.get("mature_denominator") != mature:
        collector.error("metadata", "metadata", "count_mismatch", "mature denominator mismatch")
    pending = conversion_counts["pending"]
    if registration_summary.get("pending") != pending:
        collector.error("metadata", "metadata", "count_mismatch", "pending mismatch")
    if registration_summary.get("conversion_rate") != (
        round(conversion_counts["converted"] / mature, 6) if mature else None
    ):
        collector.error("metadata", "metadata", "count_mismatch", "conversion rate mismatch")

    if config.dataset_kind == "clean":
        if any(event.get("is_anomaly") for event in events):
            collector.error("metadata", "metadata", "anomaly_in_clean_dataset", "anomaly in clean")
        if config.invalid_event_ratio != 0:
            collector.error(
                "metadata", "metadata", "anomaly_in_clean_dataset", "invalid ratio nonzero"
            )
    elif actual_invalid == 0:
        collector.warning(
            "metadata", "metadata", "anomaly_missing", "anomaly profile has no anomalies"
        )

    device_event_ids = {str(event.get("device_id")) for event in events}
    for index, device in enumerate(devices):
        if str(device.get("device_id")) not in device_event_ids:
            collector.warning(
                "device", f"device:{index}", "device_without_events", "device never used"
            )
    user_event_ids = {
        str(event.get("user_id")) for event in events if event.get("user_id") is not None
    }
    for index, user in enumerate(users):
        if str(user.get("user_id")) not in user_event_ids:
            collector.warning(
                "user", f"user:{index}", "user_without_identified_events", "no identified event"
            )
    for index, event in enumerate(events):
        if event.get("is_late") is True:
            collector.warning("event", f"event:{index}", "late_event", "late synthetic event")

    total = len(users) + len(devices) + len(apps) + len(events)
    invalid_records = len(collector.invalid_keys)
    errors = collector.errors
    warnings = collector.warnings
    return ValidationReport(
        total_records=total,
        valid_records=total - invalid_records,
        invalid_records=invalid_records,
        validation_pass_rate=round((total - invalid_records) / total, 6) if total else 0.0,
        error_counts_by_type=dict(sorted(Counter(issue.code for issue in errors).items())),
        warning_counts_by_type=dict(sorted(Counter(issue.code for issue in warnings).items())),
        errors=errors,
        warnings=warnings,
    )


def report_as_json(report: ValidationReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
