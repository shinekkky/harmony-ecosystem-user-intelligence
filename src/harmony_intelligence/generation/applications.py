"""Fictional application catalogue and category mapping."""

from __future__ import annotations

import random
from datetime import timedelta

from .config import GenerationConfig
from .distributions import day_start, new_token, to_utc_iso

APP_CATEGORIES = ("travel", "shopping", "learning", "entertainment", "other")
APP_DOMAINS = (
    "productivity",
    "entertainment",
    "shopping",
    "education",
    "finance",
    "travel",
    "health",
    "utility",
)
_DOMAIN_TO_CATEGORY = {
    "productivity": "other",
    "entertainment": "entertainment",
    "shopping": "shopping",
    "education": "learning",
    "finance": "other",
    "travel": "travel",
    "health": "other",
    "utility": "other",
}
_DOMAIN_TO_SERVICE = {
    "productivity": "mixed",
    "entertainment": "content",
    "shopping": "transactional",
    "education": "content",
    "finance": "transactional",
    "travel": "transactional",
    "health": "mixed",
    "utility": "other",
}
_DOMAIN_TO_CONTENT_SERVICE = {
    "travel": ("tourism_guide", "trip_booking"),
    "shopping": ("product_review", "retail_checkout"),
    "education": ("course", "course_enrollment"),
    "entertainment": ("entertainment_media", "entertainment_subscription"),
}
_DOMAIN_SUFFIX = {
    "productivity": " Tasks",
    "entertainment": " Play",
    "shopping": " Shop",
    "education": " Learn",
    "finance": " Wallet",
    "travel": " Trip",
    "health": " Care",
    "utility": " Tools",
}
_SYNTHETIC_STEMS = (
    "Auralyn",
    "Blythra",
    "Corvane",
    "Dralune",
    "Elystra",
    "Fenwick",
    "Glintra",
    "Harrowyn",
    "Ivrelle",
    "Jorvane",
    "Kelstra",
    "Lunvora",
    "Myrren",
    "Nyxora",
    "Orveth",
    "Pallune",
    "Quorina",
    "Ravelin",
    "Sovren",
    "Tamsin",
)


def generate_applications(config: GenerationConfig, rng: random.Random) -> list[dict[str, object]]:
    """Build a deterministic fictional catalogue; no real brand or app is referenced."""
    apps: list[dict[str, object]] = []
    used_names: set[str] = set()
    for index in range(config.application_count):
        domain = APP_DOMAINS[index % len(APP_DOMAINS)]
        stem = _SYNTHETIC_STEMS[
            (index * 7 + rng.randrange(len(_SYNTHETIC_STEMS))) % len(_SYNTHETIC_STEMS)
        ]
        app_name = f"{stem}{_DOMAIN_SUFFIX[domain]}"
        suffix = 2
        while app_name in used_names:
            app_name = f"{stem}{_DOMAIN_SUFFIX[domain]} {suffix}"
            suffix += 1
        used_names.add(app_name)
        launch_offset = rng.randint(30, 400)
        launch_day = config.start_date - timedelta(days=launch_offset)
        apps.append(
            {
                "app_id": new_token("app_", rng, 10),
                "app_name": app_name,
                "app_category": _DOMAIN_TO_CATEGORY[domain],
                "app_domain": domain,
                "app_version": "1.0.0",
                "service_type": _DOMAIN_TO_SERVICE[domain],
                "launch_date": launch_day.isoformat(),
                "created_at": to_utc_iso(day_start(launch_day)),
                "source": "synthetic",
                "data_origin": "synthetic",
            }
        )
    return apps


def app_event_categories(app: dict[str, object]) -> tuple[str | None, str | None]:
    mapping = _DOMAIN_TO_CONTENT_SERVICE.get(str(app.get("app_domain")))
    return mapping if mapping is not None else (None, None)


def app_categories(apps: list[dict[str, object]]) -> dict[str, float]:
    counts: dict[str, int] = {category: 0 for category in APP_CATEGORIES}
    for app in apps:
        category = str(app["app_category"])
        counts[category] = counts.get(category, 0) + 1
    total = sum(counts.values())
    return {category: count / total for category, count in counts.items() if count}
