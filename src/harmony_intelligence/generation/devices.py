"""Synthetic device catalogue and per-user device allocation."""

from __future__ import annotations

import random
from datetime import datetime

from .config import GenerationConfig
from .distributions import new_token, to_utc_iso, weighted_choice
from .users import UserPlan

DEVICE_TYPES = ("phone", "tablet", "wearable", "other")
NETWORK_TYPES = ("wifi", "cellular", "ethernet", "offline", "other")
OS_FAMILIES = ("aurora_os", "nimbus_os", "lumen_os")
_MODELS = {
    "phone": (
        "Aurora P1",
        "Aurora P2",
        "Nimbus M3",
        "Nimbus M4",
        "Lumen S1",
        "Lumen S2",
    ),
    "tablet": ("Aurora Tab 8", "Nimbus Slate 10", "Lumen Canvas 11"),
    "wearable": ("Aurora Band", "Nimbus Loop", "Lumen Halo"),
    "other": ("Aurora Hub", "Nimbus Mini", "Lumen Dock"),
}
_TYPE_WEIGHTS = {"phone": 0.72, "tablet": 0.18, "wearable": 0.07, "other": 0.03}
_NETWORK_WEIGHTS = {
    "wifi": 0.58,
    "cellular": 0.30,
    "ethernet": 0.04,
    "offline": 0.03,
    "other": 0.05,
}


def generate_devices(
    config: GenerationConfig, plans: list[UserPlan], rng: random.Random
) -> list[dict[str, object]]:
    devices: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    for plan in plans:
        count = rng.randint(config.device_count_min, config.device_count_max)
        for _ in range(count):
            device_id = new_token("dev_", rng, 12)
            while device_id in seen_ids:
                device_id = new_token("dev_", rng, 12)
            seen_ids.add(device_id)
            device_type = weighted_choice(rng, _TYPE_WEIGHTS)
            os_family = OS_FAMILIES[rng.randrange(len(OS_FAMILIES))]
            os_version = f"{rng.randint(1, 5)}.{rng.randint(0, 9)}.{rng.randint(0, 9)}"
            device = {
                "device_id": device_id,
                "user_id": plan.user["user_id"],
                "device_type": device_type,
                "os_family": os_family,
                "os_version": os_version,
                "device_model": _MODELS[device_type][rng.randrange(len(_MODELS[device_type]))],
                "network_type": weighted_choice(rng, _NETWORK_WEIGHTS),
                "first_seen_at": None,
                "last_seen_at": None,
                "source": "synthetic",
                "data_origin": "synthetic",
            }
            plan.devices.append(device)
            devices.append(device)
        if plan.devices:
            plan.user["device_primary_type"] = plan.devices[0]["device_type"]
    return devices


def finalize_device_seen(devices: list[dict[str, object]], plans: list[UserPlan]) -> None:
    """Fill first/last observed instants; unused synthetic devices share the user creation time."""
    for plan in plans:
        for device in plan.devices:
            if device["first_seen_at"] is None:
                created = str(plan.user["created_at"])
                device["first_seen_at"] = created
                device["last_seen_at"] = created
    for device in devices:
        for key in ("first_seen_at", "last_seen_at"):
            value = device[key]
            if isinstance(value, datetime):
                device[key] = to_utc_iso(value)
