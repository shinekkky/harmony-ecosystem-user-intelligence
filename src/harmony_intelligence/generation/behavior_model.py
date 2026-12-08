"""Dependent user-behaviour simulation: active days, sessions, funnels and events."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from .applications import app_event_categories
from .config import GenerationConfig
from .distributions import (
    anonymous_id_for_session,
    new_token,
    new_uuid,
    parse_timestamp,
    weighted_choice,
)
from .events import (
    attach_ingestion,
    background_properties,
    click_properties,
    favorite_properties,
    launch_properties,
    login_properties,
    make_event,
    page_view_properties,
    purchase_properties,
    registration_properties,
    search_properties,
    share_properties,
)
from .lifecycle import choose_active_days, session_start_times
from .users import UserPlan

_REGISTRATION_WINDOW_LIMIT = timedelta(minutes=90)
_KEYWORD_BY_DOMAIN = {
    "travel": "travel",
    "shopping": "shopping",
    "education": "learning",
    "entertainment": "entertainment",
}


@dataclass(slots=True)
class SessionPlan:
    session_id: str
    start: datetime
    device: dict[str, object]
    app: dict[str, object]
    anonymous_id: str


def _choose_app(
    plan: UserPlan, apps: list[dict[str, object]], rng: random.Random
) -> dict[str, object]:
    if rng.random() < 0.10:
        return apps[rng.randrange(len(apps))]
    weights = [plan.preferred_categories.get(str(app["app_category"]), 1.0) for app in apps]
    return rng.choices(apps, weights=weights, k=1)[0]


def _choose_device(plan: UserPlan, index: int, rng: random.Random) -> dict[str, object]:
    if index < len(plan.devices):
        return plan.devices[index]
    return rng.choices(plan.devices, weights=[1.0] + [0.35] * (len(plan.devices) - 1), k=1)[0]


def _build_sessions(
    plan: UserPlan,
    config: GenerationConfig,
    apps: list[dict[str, object]],
    rng: random.Random,
) -> list[SessionPlan]:
    sessions: list[SessionPlan] = []
    for day in choose_active_days(plan, config, rng):
        count = rng.randint(*config.sessions_per_day[plan.tier])
        for start in session_start_times(plan, day, count, config, rng):
            sessions.append(
                SessionPlan(
                    session_id=new_uuid(rng),
                    start=start,
                    device=_choose_device(plan, len(sessions), rng),
                    app=_choose_app(plan, apps, rng),
                    anonymous_id="",
                )
            )
    sessions.sort(key=lambda item: item.start)
    for session in sessions:
        session.anonymous_id = anonymous_id_for_session(session.session_id)
    return sessions


def _registration_slot(
    plan: UserPlan, sessions: list[SessionPlan], config: GenerationConfig
) -> tuple[int, datetime] | None:
    if not plan.will_register or not sessions:
        return None
    first_open = sessions[0].start
    target = first_open + timedelta(days=plan.registration_delay_days)
    window_end = first_open + timedelta(days=config.registration_window_days)
    for index, session in enumerate(sessions):
        if session.start > window_end:
            break
        if session.start <= target <= session.start + _REGISTRATION_WINDOW_LIMIT:
            candidate = target
        elif session.start >= target:
            candidate = session.start + timedelta(minutes=3)
        else:
            continue
        candidate = max(candidate, session.start + timedelta(seconds=60))
        if candidate <= window_end and candidate < config.window_end:
            return index, candidate
    return None


def _advance(rng: random.Random, current: datetime, window_end: datetime) -> datetime:
    step = timedelta(seconds=rng.randint(15, 180))
    return min(current + step, window_end - timedelta(seconds=1))


def generate_events(
    config: GenerationConfig,
    plans: list[UserPlan],
    apps: list[dict[str, object]],
    rng: random.Random,
) -> list[dict[str, object]]:
    """Generate ordered events. Registration identity appears only from a success event onward."""
    events: list[dict[str, object]] = []
    for plan in plans:
        sessions = _build_sessions(plan, config, apps, rng)
        if not sessions:
            continue
        plan.first_open = sessions[0].start
        plan.first_session_id = sessions[0].session_id
        plan.user["anonymous_id"] = sessions[0].anonymous_id
        registration_slot = _registration_slot(plan, sessions, config)
        registration_index = registration_slot[0] if registration_slot else -1
        registration_at = registration_slot[1] if registration_slot else None
        user_id = str(plan.user["user_id"])
        channel = str(plan.user["acquisition_channel"])
        count_range = config.events_per_session[plan.tier]
        for index, session in enumerate(sessions):
            _generate_one_session(
                events=events,
                plan=plan,
                session=session,
                config=config,
                rng=rng,
                user_id=user_id,
                channel=channel,
                session_index=index,
                registration_index=registration_index,
                registration_at=registration_at,
                count_range=count_range,
            )
    return events


def _generate_one_session(
    *,
    events: list[dict[str, object]],
    plan: UserPlan,
    session: SessionPlan,
    config: GenerationConfig,
    rng: random.Random,
    user_id: str,
    channel: str,
    session_index: int,
    registration_index: int,
    registration_at: datetime | None,
    count_range: tuple[int, int],
) -> None:
    app = session.app
    app_id = str(app["app_id"])
    app_version = str(app["app_version"])
    device_id = str(session.device["device_id"])
    content_category, service_category = app_event_categories(app)
    window_end = config.window_end
    session_base = len(events)
    registered_before = registration_index >= 0 and session_index > registration_index
    registration_here = session_index == registration_index
    current_user: str | None = user_id if registered_before else None
    cursor = session.start
    # Session start is represented by app_launch; the first session uses a cold launch.
    cold = session_index == 0
    if not _add(
        events,
        event_name="app_launch",
        user_id=current_user,
        anonymous_id=session.anonymous_id,
        device_id=device_id,
        app_id=app_id,
        app_version=app_version,
        session_id=session.session_id,
        timestamp=cursor,
        properties=launch_properties(rng, cold=cold),
        config=config,
        rng=rng,
    ):
        return
    cursor = _advance(rng, cursor, window_end)

    if registered_before and rng.random() < config.event_probability["login"]:
        if _add(
            events,
            event_name="login",
            user_id=current_user,
            anonymous_id=session.anonymous_id,
            device_id=device_id,
            app_id=app_id,
            app_version=app_version,
            session_id=session.session_id,
            timestamp=cursor,
            properties=login_properties(success=True),
            config=config,
            rng=rng,
        ):
            cursor = _advance(rng, cursor, window_end)

    if registration_here:
        # Registration start is a page view; registration success is the separate event.
        if _add(
            events,
            event_name="page_view",
            user_id=None,
            anonymous_id=session.anonymous_id,
            device_id=device_id,
            app_id=app_id,
            app_version=app_version,
            session_id=session.session_id,
            timestamp=cursor,
            properties=page_view_properties(
                rng,
                page_id="registration_start",
                content_category=None,
                service_category=None,
            ),
            config=config,
            rng=rng,
        ):
            cursor = _advance(rng, cursor, window_end)
        if _add(
            events,
            event_name="click",
            user_id=None,
            anonymous_id=session.anonymous_id,
            device_id=device_id,
            app_id=app_id,
            app_version=app_version,
            session_id=session.session_id,
            timestamp=cursor,
            properties=click_properties(
                rng,
                target_id="registration_submit",
                search_event_id=None,
                content_category=None,
                service_category=None,
            ),
            config=config,
            rng=rng,
        ):
            cursor = _advance(rng, cursor, window_end)
        registration_time = max(
            registration_at or cursor + timedelta(seconds=1), cursor + timedelta(seconds=1)
        )
        if registration_time < window_end:
            if _add(
                events,
                event_name="registration",
                user_id=user_id,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=registration_time,
                properties=registration_properties(channel=channel),
                config=config,
                rng=rng,
            ):
                current_user = user_id
                cursor = registration_time

    # Main behaviour, including anonymous pre-registration activity.
    target_events = session_base + rng.randint(*count_range)
    last_search: dict[str, object] | None = None
    while len(events) < target_events and cursor < window_end - timedelta(seconds=1):
        mix = {
            key: config.event_probability[key]
            for key in ("page_view", "search", "click", "favorite", "share", "purchase")
        }
        choice = weighted_choice(rng, mix)
        if choice == "search":
            properties = search_properties(
                rng,
                keyword_category=_KEYWORD_BY_DOMAIN.get(str(app.get("app_domain")), "other"),
                search_source=rng.choice(("global", "in_app", "recommendation", "other")),
            )
            event = _add(
                events,
                event_name="search",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=properties,
                config=config,
                rng=rng,
            )
            if event is not None:
                last_search = event
        elif choice == "click":
            search_event_id = None
            if last_search is not None and last_search.get("user_id") == current_user:
                search_time = parse_timestamp(str(last_search["event_timestamp"]))
                if search_time < cursor < search_time + timedelta(minutes=30):
                    search_event_id = str(last_search["event_id"])
            _add(
                events,
                event_name="click",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=click_properties(
                    rng,
                    target_id=new_token("tgt_", rng, 8),
                    search_event_id=search_event_id,
                    content_category=content_category,
                    service_category=service_category,
                ),
                config=config,
                rng=rng,
            )
        elif choice == "favorite":
            _add(
                events,
                event_name="favorite",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=favorite_properties(
                    rng,
                    target_id=new_token("fav_", rng, 8),
                    content_category=content_category,
                    service_category=service_category,
                ),
                config=config,
                rng=rng,
            )
        elif choice == "share":
            _add(
                events,
                event_name="share",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=share_properties(
                    rng,
                    target_id=new_token("shr_", rng, 8),
                    content_category=content_category,
                    service_category=service_category,
                ),
                config=config,
                rng=rng,
            )
        elif (
            choice == "purchase"
            and current_user is not None
            and str(app.get("service_type")) in {"transactional", "mixed"}
        ):
            _add(
                events,
                event_name="purchase",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=purchase_properties(rng, service_category=service_category),
                config=config,
                rng=rng,
            )
        else:
            _add(
                events,
                event_name="page_view",
                user_id=current_user,
                anonymous_id=session.anonymous_id,
                device_id=device_id,
                app_id=app_id,
                app_version=app_version,
                session_id=session.session_id,
                timestamp=cursor,
                properties=page_view_properties(
                    rng,
                    page_id=rng.choice(("home", "discovery", "content_detail", "profile")),
                    content_category=content_category,
                    service_category=service_category,
                ),
                config=config,
                rng=rng,
            )
        cursor = _advance(rng, cursor, window_end)

    if (
        cursor < window_end - timedelta(seconds=1)
        and rng.random() < config.event_probability["background"]
    ):
        _add(
            events,
            event_name="app_background",
            user_id=current_user,
            anonymous_id=session.anonymous_id,
            device_id=device_id,
            app_id=app_id,
            app_version=app_version,
            session_id=session.session_id,
            timestamp=cursor,
            properties=background_properties(rng),
            config=config,
            rng=rng,
        )


def _add(
    events: list[dict[str, object]],
    *,
    event_name: str,
    user_id: str | None,
    anonymous_id: str,
    device_id: str,
    app_id: str,
    app_version: str,
    session_id: str,
    timestamp: datetime,
    properties: dict[str, object],
    config: GenerationConfig,
    rng: random.Random,
) -> dict[str, object] | None:
    if timestamp >= config.window_end:
        return None
    event = make_event(
        event_name=event_name,
        user_id=user_id,
        anonymous_id=anonymous_id,
        device_id=device_id,
        app_id=app_id,
        app_version=app_version,
        session_id=session_id,
        timestamp=timestamp,
        properties=properties,
        rng=rng,
    )
    attach_ingestion(event, config, rng)
    events.append(event)
    return event


def update_device_seen(devices: list[dict[str, object]], events: list[dict[str, object]]) -> None:
    seen: dict[str, list[datetime]] = {}
    for event in events:
        device_id = str(event["device_id"])
        timestamp = parse_timestamp(str(event["event_timestamp"]))
        if device_id not in seen:
            seen[device_id] = [timestamp, timestamp]
        else:
            seen[device_id][0] = min(seen[device_id][0], timestamp)
            seen[device_id][1] = max(seen[device_id][1], timestamp)
    for device in devices:
        values = seen.get(str(device["device_id"]))
        if values is not None:
            device["first_seen_at"] = values[0]
            device["last_seen_at"] = values[1]
