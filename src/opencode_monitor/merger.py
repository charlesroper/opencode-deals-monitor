"""Merges models.dev and Console HTML data into a snapshot."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import TypedDict

from .models import (
    ESTIMATED_REQUEST_FIELDS,
    ApiModel,
    ConsoleModel,
    ModelEntry,
    Snapshot,
    is_go_provider_model,
    normalise_key,
)

_DEGRADATION_DROP_RATIO = 0.5


def _date(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%d")


def _iso(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_console_degraded(
    console_models: dict[str, ConsoleModel],
    previous: Snapshot | None,
    html_fetch_failed: bool,
) -> bool:
    """True when the Console scrape failed, parsed nothing, or dropped >50%."""
    if html_fetch_failed or not console_models:
        return True
    if previous is None:
        return False
    previous_count = sum(
        1 for entry in previous["models"].values() if entry["go_allowance"] is not None
    )
    return previous_count > 0 and len(console_models) < previous_count * _DEGRADATION_DROP_RATIO


def _console_fields(entry: ModelEntry, console: ConsoleModel, today: str) -> None:
    entry["go_allowance"] = console.go_allowance
    entry["go_plus_allowance"] = console.go_plus_allowance
    entry["go_estimated_requests_per_5h"] = console.go_estimated_requests_per_5h
    entry["go_plus_estimated_requests_per_5h"] = console.go_plus_estimated_requests_per_5h
    entry["badges"] = list(console.badges)
    entry["allowance_since"] = today
    entry["is_free"] = entry["is_free"] or console.is_free


def _infer_unlimited_allowance_and_estimates(entry: ModelEntry, today: str) -> None:
    """Infer unlimited allowances for a free Go model the Console gives no allowance."""
    for field_name in (
        "go_allowance",
        "go_plus_allowance",
        "go_estimated_requests_per_5h",
        "go_plus_estimated_requests_per_5h",
    ):
        if entry[field_name] is None:
            entry[field_name] = "∞"
    entry["allowance_since"] = today


def _carry_forward(entry: ModelEntry, previous_entry: ModelEntry | None) -> None:
    """On a degraded scrape, keep the previous Console-derived fields."""
    if previous_entry is None:
        return
    entry["go_allowance"] = previous_entry["go_allowance"]
    entry["go_plus_allowance"] = previous_entry["go_plus_allowance"]
    for field_name in ESTIMATED_REQUEST_FIELDS:
        if field_name in previous_entry:
            entry[field_name] = previous_entry[field_name]
        else:
            entry.pop(field_name, None)
    entry["badges"] = previous_entry["badges"]
    entry["allowance_since"] = previous_entry["allowance_since"]
    # is_free stays models.dev-derived: masking a real free-tier change on a
    # degraded day would hide a genuine deal signal.


class _CarriedPydanticAI(TypedDict):
    pydantic_ai_score: float | None
    pydantic_ai_combined_score: float | None
    pydantic_ai_url: str | None
    pydantic_ai_checked: str | None


def _carried_pydantic_ai(previous_entry: ModelEntry | None) -> _CarriedPydanticAI:
    """Pydantic AI fields kept when the registry cannot be refreshed."""
    return _CarriedPydanticAI(
        pydantic_ai_score=previous_entry.get("pydantic_ai_score") if previous_entry else None,
        pydantic_ai_combined_score=(
            previous_entry.get("pydantic_ai_combined_score") if previous_entry else None
        ),
        pydantic_ai_url=previous_entry.get("pydantic_ai_url") if previous_entry else None,
        pydantic_ai_checked=previous_entry.get("pydantic_ai_checked") if previous_entry else None,
    )


class _CarriedArena(TypedDict):
    arena_rating: float | None
    arena_url: str | None
    arena_checked: str | None


def _carried_arena(previous_entry: ModelEntry | None) -> _CarriedArena:
    """Arena fields kept when Arena cannot be refreshed."""
    return _CarriedArena(
        arena_rating=previous_entry.get("arena_rating") if previous_entry else None,
        arena_url=previous_entry.get("arena_url") if previous_entry else None,
        arena_checked=previous_entry.get("arena_checked") if previous_entry else None,
    )


class _CarriedEpochEci(TypedDict):
    epoch_eci: float | None
    epoch_checked: str | None


def _carried_epoch_eci(previous_entry: ModelEntry | None) -> _CarriedEpochEci:
    """Epoch ECI fields kept when the CSV cannot be refreshed."""
    if previous_entry is None:
        return _CarriedEpochEci(epoch_eci=None, epoch_checked=None)
    # Legacy epoch_checked tracked Epoch page verification, not ECI scores.
    return _CarriedEpochEci(
        epoch_eci=previous_entry.get("epoch_eci"),
        epoch_checked=(
            previous_entry.get("epoch_checked") if "epoch_eci" in previous_entry else None
        ),
    )


class _LinkFields(TypedDict):
    info_url: str | None
    info_checked: str | None
    epoch_url: str | None
    epoch_url_checked: str | None
    opencode_url: str | None
    opencode_checked: str | None


def _carried_epoch_url_checked(previous_entry: ModelEntry) -> str | None:
    """Epoch page verification date, migrating the legacy epoch_checked value."""
    if "epoch_url_checked" in previous_entry:
        return previous_entry.get("epoch_url_checked")
    if "epoch_eci" not in previous_entry:
        return previous_entry.get("epoch_checked")
    return None


def _carried_links(
    previous_entry: ModelEntry | None,
    keep_links: bool,
) -> _LinkFields:
    """Cached review and OpenCode links kept while the Model identity is stable."""
    if previous_entry is None or not keep_links:
        return _LinkFields(
            info_url=None,
            info_checked=None,
            epoch_url=None,
            epoch_url_checked=None,
            opencode_url=None,
            opencode_checked=None,
        )
    return _LinkFields(
        info_url=previous_entry.get("info_url"),
        info_checked=previous_entry.get("info_checked"),
        epoch_url=previous_entry.get("epoch_url"),
        epoch_url_checked=_carried_epoch_url_checked(previous_entry),
        opencode_url=previous_entry.get("opencode_url"),
        opencode_checked=previous_entry.get("opencode_checked"),
    )


def _backfill_last_changed(previous_entry: ModelEntry | None) -> str | None:
    """Best-known change date for models tracked before last_changed existed."""
    if previous_entry is None:
        return None
    explicit = previous_entry.get("last_changed")
    if explicit:
        return explicit
    candidates = [previous_entry["first_seen"]]
    allowance_since = previous_entry.get("allowance_since")
    if allowance_since:
        candidates.append(allowance_since)
    return max(candidates)


def _canonical_changed(
    previous_entry: ModelEntry,
    canonical_model_id: str | None,
) -> bool:
    """True when the canonical model identifier differs from the previous snapshot."""
    return previous_entry.get("canonical_model_id") != canonical_model_id


def _model_identity_key(
    listing_key: str,
    canonical_model_id: str | None,
    previous_key: str,
) -> str:
    """Deterministic tracked key for a Model started under one Provider listing."""
    canonical = canonical_model_id or ""
    model = canonical.partition("/")[2] or canonical
    token = normalise_key(model) or "unversioned"
    if token.startswith(listing_key) and len(token) > len(listing_key):
        token = token[len(listing_key) :]
    candidate = f"{listing_key}--{token}"
    if candidate == previous_key:
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]
        candidate = f"{candidate}-{digest}"
    return candidate


def _links_invalidated(
    previous_entry: ModelEntry,
    name: str,
    canonical_model_id: str | None,
) -> bool:
    return previous_entry.get("name") != name or _canonical_changed(
        previous_entry, canonical_model_id
    )


def merge_snapshot(
    api_models: dict[str, ApiModel],
    console_models: dict[str, ConsoleModel],
    previous: Snapshot | None,
    *,
    now: datetime,
    html_fetch_failed: bool = False,
) -> Snapshot:
    """Build the merged snapshot.

    Console rows join onto models.dev Provider listings by normalised key.
    Unmatched entries from either source are retained. When the Console scrape
    is degraded, previous allowances, badges, and the verified-at timestamp
    are carried forward so no false "deal ended" diffs are emitted.
    """
    today = _date(now)
    degraded = is_console_degraded(console_models, previous, html_fetch_failed)
    previous_models = previous["models"] if previous else {}
    previous_by_listing: dict[str, ModelEntry] = {}
    for previous_entry in previous_models.values():
        previous_by_listing.setdefault(normalise_key(previous_entry["id"]), previous_entry)

    entries: dict[str, ModelEntry] = {}
    matched_listing_keys: set[str] = set()

    for listing_key, api in api_models.items():
        previous_listing_entry = previous_by_listing.get(listing_key) or previous_models.get(
            listing_key
        )
        previous_entry = previous_listing_entry
        if previous_entry is not None and _canonical_changed(
            previous_entry, api.canonical_model_id
        ):
            tracked_key = _model_identity_key(
                listing_key,
                api.canonical_model_id,
                previous_entry["key"],
            )
            previous_entry = None
        elif previous_entry is not None:
            tracked_key = previous_entry["key"]
        else:
            tracked_key = listing_key
        keep_links = previous_entry is not None and not _links_invalidated(
            previous_entry,
            api.name,
            api.canonical_model_id,
        )
        entry = ModelEntry(
            key=tracked_key,
            id=api.id,
            name=api.name,
            canonical_model_id=api.canonical_model_id,
            providers=list(api.providers),
            context_limit=api.context_limit,
            output_limit=api.output_limit,
            input_cost_per_m=api.input_cost_per_m,
            output_cost_per_m=api.output_cost_per_m,
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
            is_free=api.is_free,
            is_deprecated=api.is_deprecated,
            first_seen=previous_entry["first_seen"] if previous_entry else today,
            allowance_since=None,
            last_changed=_backfill_last_changed(previous_entry) or today,
            last_trend=previous_entry.get("last_trend") if previous_entry else None,
            **_carried_links(previous_entry, keep_links),
            **_carried_epoch_eci(previous_entry),
            **_carried_pydantic_ai(previous_entry),
            **_carried_arena(previous_entry),
        )
        console = console_models.get(listing_key)
        if console is not None:
            _console_fields(entry, console, today)
            matched_listing_keys.add(listing_key)
        elif degraded:
            _carry_forward(entry, previous_listing_entry)
        if entry["go_allowance"] is None and api.is_free and is_go_provider_model(entry):
            _infer_unlimited_allowance_and_estimates(entry, today)
        entries[tracked_key] = entry

    for listing_key, console in console_models.items():
        if listing_key in matched_listing_keys:
            continue
        previous_entry = previous_by_listing.get(listing_key) or previous_models.get(listing_key)
        tracked_key = previous_entry["key"] if previous_entry else listing_key
        canonical_model_id = previous_entry.get("canonical_model_id") if previous_entry else None
        keep_links = previous_entry is not None and not _links_invalidated(
            previous_entry,
            console.name,
            canonical_model_id,
        )
        entry = ModelEntry(
            key=tracked_key,
            id=console.name,
            name=console.name,
            canonical_model_id=canonical_model_id,
            providers=[],
            context_limit=None,
            output_limit=None,
            input_cost_per_m=None,
            output_cost_per_m=None,
            go_allowance=console.go_allowance,
            go_plus_allowance=console.go_plus_allowance,
            go_estimated_requests_per_5h=console.go_estimated_requests_per_5h,
            go_plus_estimated_requests_per_5h=(console.go_plus_estimated_requests_per_5h),
            badges=list(console.badges),
            is_free=console.is_free,
            is_deprecated=False,
            first_seen=previous_entry["first_seen"] if previous_entry else today,
            allowance_since=today,
            last_changed=_backfill_last_changed(previous_entry) or today,
            last_trend=previous_entry.get("last_trend") if previous_entry else None,
            **_carried_links(previous_entry, keep_links),
            **_carried_epoch_eci(previous_entry),
            **_carried_pydantic_ai(previous_entry),
            **_carried_arena(previous_entry),
        )
        entries[tracked_key] = entry

    # allowance_since only resets when the allowance value actually changed.
    if previous is not None and not degraded:
        for key, entry in entries.items():
            previous_entry = previous_models.get(key)
            if previous_entry is None:
                continue
            if (
                entry["go_allowance"] == previous_entry["go_allowance"]
                and entry["go_plus_allowance"] == previous_entry["go_plus_allowance"]
                and entry["allowance_since"] is not None
            ):
                entry["allowance_since"] = previous_entry["allowance_since"]

    verified_at: str | None
    if degraded:
        verified_at = previous["console_html_verified_at"] if previous else None
    else:
        verified_at = _iso(now)

    return Snapshot(
        updated_at=_iso(now),
        console_html_verified_at=verified_at,
        console_html_degraded=degraded,
        models=dict(sorted(entries.items())),
    )
