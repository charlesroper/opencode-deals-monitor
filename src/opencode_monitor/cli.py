"""CLI entrypoint: fetch, merge, diff, and publish."""

from __future__ import annotations

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .arena import (
    ArenaError,
    arena_score_collapse,
    enrich_arena_snapshot,
    fetch_arena_models,
    fetch_arena_sitemap,
)
from .atom_builder import build_feed, entry_id, format_diff_title, starting_values_for_model
from .config import Settings
from .console_html import parse_console_html
from .differ import diff_snapshots, has_missing_tracked_fields, trend_for_changes
from .epoch_eci import (
    EpochECIError,
    enrich_epoch_snapshot,
    epoch_eci_collapse,
    fetch_epoch_models,
)
from .fetcher import FetchError, fetch_text, make_client, url_exists
from .html_builder import FONT_DIR, FONT_FILES, SITE_ICON_PNG, build_page
from .merger import merge_snapshot
from .models import (
    ApiModel,
    Change,
    ConsoleModel,
    DiffResult,
    HistoryEntry,
    ModelEntry,
    Snapshot,
    artificial_analysis_url,
    epoch_ai_url,
    opencode_model_url,
)
from .models_api import parse_models_api
from .pydantic_ai_registry import (
    PydanticAIError,
    enrich_pydantic_ai_snapshot,
    fetch_pydantic_ai_models,
    pydantic_ai_score_collapse,
)
from .state_store import load_json, write_bytes_atomic, write_json_atomic, write_text_atomic

# Models without a verified info link are rechecked this often.
INFO_RECHECK_DAYS = 30


def _diff_title(diff: DiffResult) -> str:
    return format_diff_title(len(diff.added), len(diff.changed), len(diff.removed))


def _is_promo(entry: ModelEntry) -> bool:
    """Count any badged or free model (broader than the New and Limited time Disclosures)."""
    return bool(entry["badges"]) or entry["is_free"]


def _load_models_api(args: argparse.Namespace, settings: Settings) -> dict[str, ApiModel]:
    if args.json_fixture:
        text = Path(args.json_fixture).read_text(encoding="utf-8")
    else:
        text = fetch_text(settings.models_api_url)
    return parse_models_api(json.loads(text))


def _load_console_html(args: argparse.Namespace, settings: Settings) -> str | None:
    if args.html_fixture:
        return Path(args.html_fixture).read_text(encoding="utf-8")
    try:
        return fetch_text(settings.console_go_url)
    except FetchError as exc:
        print(f"warning: console scrape failed: {exc}", file=sys.stderr)
        return None


def _history_entry(
    snapshot: Snapshot,
    diff: DiffResult,
    timestamp: str,
    *,
    first_run: bool,
    names: dict[str, str] | None = None,
) -> HistoryEntry:
    if first_run:
        promo_count = sum(1 for entry in snapshot["models"].values() if _is_promo(entry))
        return HistoryEntry(
            id=entry_id(timestamp, [], [], []),
            timestamp=timestamp,
            title=f"Monitoring started: {len(snapshot['models'])} models tracked",
            added=[],
            changed=[],
            removed=[],
            degraded=snapshot["console_html_degraded"],
            note=f"Baseline snapshot: {promo_count} models have an active promo or free tier.",
            names={},
            starting_values={},
        )
    return HistoryEntry(
        id=entry_id(timestamp, diff.added, [asdict(c) for c in diff.changed], diff.removed),
        timestamp=timestamp,
        title=_diff_title(diff),
        added=list(diff.added),
        changed=[asdict(c) for c in diff.changed],
        removed=list(diff.removed),
        degraded=snapshot["console_html_degraded"],
        note="",
        names=dict(names or {}),
        starting_values={
            key: starting_values_for_model(snapshot["models"][key])
            for key in diff.added
            if key in snapshot["models"]
        },
    )


def _step_summary_path() -> Path | None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    return Path(summary) if summary else None


def _append_step_summary(
    snapshot: Snapshot,
    diff: DiffResult,
    *,
    first_run: bool,
    settings: Settings,
    pydantic_ai_changed: bool = False,
    arena_changed: bool = False,
    epoch_changed: bool = False,
) -> None:
    path = _step_summary_path()
    if path is None:
        return
    degraded = snapshot["console_html_degraded"]
    if first_run:
        status = "initialised" + (" (degraded)" if degraded else "")
    elif degraded:
        status = "degraded update"
    else:
        status = "updated"
    lines = [
        f"## {settings.feed_title}",
        "",
        f"- Status: {status}",
        f"- Models tracked: {len(snapshot['models'])}",
        "- Console scrape: "
        + (
            f"degraded, allowances carried forward from {snapshot['console_html_verified_at']}"
            if degraded
            else f"healthy, verified {snapshot['console_html_verified_at']}"
        ),
    ]
    if pydantic_ai_changed:
        lines.append("- Pydantic AI registry scores refreshed")
    if arena_changed:
        lines.append("- Arena scores refreshed")
    if epoch_changed:
        lines.append("- Epoch ECI scores refreshed")
    if not diff.is_empty():
        lines.append(f"- {_diff_title(diff)}")
        for label, items in (("Starting", diff.added), ("Ended", diff.removed)):
            if items:
                shown = ", ".join(items[:10]) + ("…" if len(items) > 10 else "")
                lines.append(f"- {label}: {shown}")
        if diff.changed:
            shown = ", ".join(f"{c.key} ({c.field})" for c in diff.changed[:10])
            lines.append(f"- Changed: {shown}" + ("…" if len(diff.changed) > 10 else ""))
    path.open("a", encoding="utf-8").write("\n".join(lines) + "\n")


def _print_diff(diff: DiffResult, snapshot: Snapshot, *, first_run: bool) -> None:
    if first_run:
        promo_count = sum(1 for entry in snapshot["models"].values() if _is_promo(entry))
        print(
            f"First run: would track {len(snapshot['models'])} models, "
            f"{promo_count} with an active promo or free tier."
        )
        return
    print(_diff_title(diff))
    for name in diff.added:
        print(f"  started: {name}")
    for change in diff.changed:
        print(f"  changed: {change.key}: {change.field} {change.old!r} -> {change.new!r}")
    for name in diff.removed:
        print(f"  ended: {name}")


def _to_snapshot(payload: Any) -> Snapshot | None:
    """Validate a loaded state.json payload before trusting it."""
    if payload is None:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), dict):
        msg = "data/state.json is not a valid snapshot"
        raise ValueError(msg)
    return payload  # type: ignore[return-value]


def _needs_link_check(entry: ModelEntry, url_key: str, checked_key: str, today: str) -> bool:
    if entry.get(url_key):
        return False
    checked = entry.get(checked_key)
    if not checked:
        return True
    try:
        age = (date.fromisoformat(today) - date.fromisoformat(checked)).days
    except ValueError:
        return True
    return age >= INFO_RECHECK_DAYS


def _refresh_model_links(snapshot: Snapshot, today: str) -> bool:
    """Verify Artificial Analysis and Epoch AI pages for every model.

    Runs on publishing and force runs, so a quiet day never pays for
    network checks. Unknown answers (network trouble, 5xx) are retried on
    the next run; clear misses are rechecked monthly. Returns True when
    any model's link metadata changed.
    """
    checks = (
        ("info_url", "info_checked", lambda entry: artificial_analysis_url(entry["name"])),
        ("epoch_url", "epoch_url_checked", lambda entry: epoch_ai_url(entry["name"])),
        (
            "opencode_url",
            "opencode_checked",
            lambda entry: opencode_model_url(entry.get("canonical_model_id")),
        ),
    )
    changed = False
    with make_client() as client:
        for url_key, checked_key, url_for in checks:
            pending = [
                entry
                for entry in snapshot["models"].values()
                if _needs_link_check(entry, url_key, checked_key, today)
            ]
            for entry in pending:
                url = url_for(entry)
                if url is None:
                    # No canonical id means no OpenCode page can ever exist.
                    entry[checked_key] = today
                    entry[url_key] = None
                    changed = True
                    continue
                result = url_exists(url, client=client)
                if result is None:
                    continue
                entry[checked_key] = today
                entry[url_key] = url if result else None
                changed = True
    return changed


def _robots_txt(settings: Settings) -> str:
    """Render robots.txt pointing crawlers to sitemap.xml."""
    return f"User-agent: *\nAllow: /\nSitemap: {settings.base_url}/sitemap.xml\n"


def _sitemap_xml(snapshot: Snapshot, settings: Settings) -> str:
    """Render sitemap.xml listing the canonical status page URL."""
    urlset = ET.Element("urlset", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"})
    url = ET.SubElement(urlset, "url")
    ET.SubElement(url, "loc").text = f"{settings.base_url}/"
    ET.SubElement(url, "lastmod").text = snapshot["updated_at"]
    ET.indent(urlset)
    return ET.tostring(urlset, encoding="utf-8", xml_declaration=True).decode("utf-8")


def _publish_outputs(snapshot: Snapshot, history: list[HistoryEntry], settings: Settings) -> None:
    """Write all static public outputs atomically."""
    write_text_atomic(settings.feed_path, build_feed(history, settings, snapshot["models"]))
    write_text_atomic(settings.html_path, build_page(snapshot, history, settings))
    settings.icon_path.write_bytes(SITE_ICON_PNG)
    for name in FONT_FILES:
        write_bytes_atomic(settings.fonts_dir / name, (FONT_DIR / name).read_bytes())
    write_json_atomic(settings.deals_path, snapshot)
    write_text_atomic(settings.robots_path, _robots_txt(settings))
    write_text_atomic(settings.sitemap_path, _sitemap_xml(snapshot, settings))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="opencode-monitor",
        description="Monitor OpenCode Go model deals and publish changes.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the computed diff without writing files",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="rebuild public outputs even when no diff is detected",
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="rebuild public outputs from saved state without fetching",
    )
    parser.add_argument("--verbose", action="store_true", help="log quiet runs")
    parser.add_argument(
        "--no-link-check",
        action="store_true",
        help="skip Artificial Analysis link verification",
    )
    parser.add_argument(
        "--json-fixture", metavar="PATH", help="read models.dev JSON from a local file"
    )
    parser.add_argument(
        "--html-fixture", metavar="PATH", help="read Console HTML from a local file"
    )
    args = parser.parse_args(argv)
    if args.render_only and args.dry_run:
        parser.error("--render-only cannot be combined with --dry-run")
    settings = Settings.from_env()
    if args.render_only:
        saved = _to_snapshot(load_json(settings.state_path))
        if saved is None:
            print(
                f"error: no saved state at {settings.state_path}; "
                "run without --render-only to fetch data",
                file=sys.stderr,
            )
            return 1
        history: list[HistoryEntry] = load_json(settings.history_path) or []
        _publish_outputs(saved, history, settings)
        print("Rebuilt public outputs from saved state.")
        return 0
    now = datetime.now(UTC)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. models.dev is the primary source: a failure here is fatal.
    try:
        api_models = _load_models_api(args, settings)
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"error: models.dev fetch or parse failed: {exc}", file=sys.stderr)
        return 1
    if not api_models:
        print(
            "error: models.dev payload contained no tracked models; check the models.dev response",
            file=sys.stderr,
        )
        return 1

    # 2. Console HTML is degradable: a failure here means carried-forward
    #    allowances and a stale-data notice, never a false "deal ended".
    html_text = _load_console_html(args, settings)
    console_models: dict[str, ConsoleModel] = (
        parse_console_html(html_text) if html_text is not None else {}
    )
    if html_text is not None and not console_models:
        print(
            "warning: console HTML parsed 0 models; treating scrape as degraded",
            file=sys.stderr,
        )

    previous = _to_snapshot(load_json(settings.state_path))
    history: list[HistoryEntry] = load_json(settings.history_path) or []
    first_run = previous is None
    pydantic_ai_schema_gap = previous is not None and any(
        "pydantic_ai_score" not in entry for entry in previous["models"].values()
    )
    arena_schema_gap = previous is not None and any(
        "arena_rating" not in entry for entry in previous["models"].values()
    )
    epoch_schema_gap = previous is not None and any(
        "epoch_eci" not in entry or "epoch_checked" not in entry
        for entry in previous["models"].values()
    )

    snapshot = merge_snapshot(
        api_models,
        console_models,
        previous,
        now=now,
        html_fetch_failed=html_text is None,
    )
    if snapshot["console_html_degraded"]:
        print(
            "warning: console scrape degraded; Go / Go Plus allowances and "
            "Estimated requests carried forward from "
            f"{snapshot['console_html_verified_at']}",
            file=sys.stderr,
        )

    # Pydantic AI registry scores are cache-safe enrichment: a failed fetch keeps
    # the previous snapshot values and never blocks publishing deal changes.
    today = now.strftime("%Y-%m-%d")
    pydantic_ai_changed = False
    if not args.dry_run:
        try:
            with make_client() as client:
                pydantic_ai_models = fetch_pydantic_ai_models(
                    client=client, base_url=settings.pydantic_ai_api_url
                )
        except (FetchError, PydanticAIError) as exc:
            print(f"warning: Pydantic AI registry fetch failed: {exc}", file=sys.stderr)
        else:
            warning = pydantic_ai_score_collapse(snapshot, pydantic_ai_models)
            if warning is not None:
                print(f"warning: {warning}", file=sys.stderr)
            else:
                pydantic_ai_changed = enrich_pydantic_ai_snapshot(
                    snapshot, pydantic_ai_models, today
                )

    # Arena scores and links are independently cache-safe: failure keeps the
    # previous snapshot values, and a sitemap failure only drops per-model links.
    arena_changed = False
    if not args.dry_run:
        with make_client() as client:
            arena_sitemap: list[str] = []
            try:
                arena_sitemap = fetch_arena_sitemap(client=client, url=settings.arena_sitemap_url)
            except (FetchError, ArenaError) as exc:
                print(f"warning: Arena sitemap fetch failed: {exc}", file=sys.stderr)
            try:
                arena_models = fetch_arena_models(
                    client=client,
                    tree_url=settings.arena_dataset_tree_url,
                    resolve_url=settings.arena_dataset_resolve_url,
                )
            except (FetchError, ArenaError) as exc:
                print(f"warning: Arena fetch failed: {exc}", file=sys.stderr)
            else:
                warning = arena_score_collapse(snapshot, arena_models)
                if warning is not None:
                    print(f"warning: {warning}", file=sys.stderr)
                else:
                    arena_changed = enrich_arena_snapshot(
                        snapshot, arena_models, arena_sitemap, today
                    )

    # Epoch ECI scores are independently cache-safe: failure keeps the
    # previous snapshot values and never blocks deal or Arena updates.
    epoch_changed = False
    if not args.dry_run:
        try:
            with make_client() as client:
                epoch_models = fetch_epoch_models(client=client, url=settings.epoch_eci_csv_url)
        except (FetchError, EpochECIError) as exc:
            print(f"warning: Epoch ECI fetch failed: {exc}", file=sys.stderr)
        else:
            warning = epoch_eci_collapse(snapshot, epoch_models)
            if warning is not None:
                print(f"warning: {warning}", file=sys.stderr)
            else:
                epoch_changed = enrich_epoch_snapshot(snapshot, epoch_models, today)

    diff = DiffResult() if first_run else diff_snapshots(previous, snapshot)
    tracked_field_gap = previous is not None and has_missing_tracked_fields(previous)

    # A tracked-field change stamps the model's last_changed date and trend.
    for change in diff.changed:
        changed_entry = snapshot["models"].get(change.key)
        if changed_entry is not None:
            changed_entry["last_changed"] = today
    changes_by_key: dict[str, list[Change]] = {}
    for change in diff.changed:
        changes_by_key.setdefault(change.key, []).append(change)
    for key, changes in changes_by_key.items():
        changed_entry = snapshot["models"].get(key)
        if changed_entry is not None:
            changed_entry["last_trend"] = trend_for_changes(changes)
    for key in diff.added:
        added_entry = snapshot["models"].get(key)
        if added_entry is not None:
            added_entry["last_trend"] = "up"

    # A run that flips the degradation flag must publish even with no diff:
    # the state file records the flag, and recovery must clear it on disk.
    degraded_flip = (
        previous is not None
        and previous["console_html_degraded"] != snapshot["console_html_degraded"]
    )
    quiet = (
        not first_run
        and diff.is_empty()
        and not tracked_field_gap
        and not snapshot["console_html_degraded"]
        and not degraded_flip
        and not pydantic_ai_changed
        and not pydantic_ai_schema_gap
        and not arena_changed
        and not arena_schema_gap
        and not epoch_changed
        and not epoch_schema_gap
    )
    if quiet and not args.force:
        if args.dry_run:
            _print_diff(diff, snapshot, first_run=first_run)
        elif args.verbose:
            print("No changes; nothing written.")
        return 0

    if args.dry_run:
        _print_diff(diff, snapshot, first_run=first_run)
        return 2 if snapshot["console_html_degraded"] else 0

    # 3. Persist state and history when something actually changed. A pure
    #    --force rebuild touches only the public outputs, unless the link
    #    check adds new metadata.
    write_state = (
        first_run
        or not diff.is_empty()
        or tracked_field_gap
        or snapshot["console_html_degraded"]
        or degraded_flip
        or pydantic_ai_changed
        or pydantic_ai_schema_gap
        or arena_changed
        or arena_schema_gap
        or epoch_changed
        or epoch_schema_gap
    )
    should_check_links = not args.no_link_check and (write_state or args.force)
    if should_check_links and _refresh_model_links(snapshot, today):
        write_state = True
    if write_state:
        if first_run or not diff.is_empty():
            names: dict[str, str] = {}
            for key in [*diff.added, *(change.key for change in diff.changed)]:
                current_entry = snapshot["models"].get(key)
                if current_entry is not None:
                    names[key] = current_entry["name"]
            for key in diff.removed:
                if previous is not None and key in previous["models"]:
                    names[key] = previous["models"][key]["name"]
            history_entry = _history_entry(
                snapshot, diff, timestamp, first_run=first_run, names=names
            )
            history = [*history, history_entry][-settings.history_limit :]
            write_json_atomic(settings.history_path, history)
        write_json_atomic(settings.state_path, snapshot)

    # 4. Publish the static outputs atomically.
    _publish_outputs(snapshot, history, settings)

    _append_step_summary(
        snapshot,
        diff,
        first_run=first_run,
        settings=settings,
        pydantic_ai_changed=pydantic_ai_changed,
        arena_changed=arena_changed,
        epoch_changed=epoch_changed,
    )

    if first_run:
        promo_count = sum(1 for entry in snapshot["models"].values() if _is_promo(entry))
        print(
            f"Initialised: tracking {len(snapshot['models'])} models, "
            f"{promo_count} with an active promo or free tier."
        )
    elif diff.is_empty():
        refreshed = []
        if pydantic_ai_changed:
            refreshed.append("Pydantic AI registry scores")
        if arena_changed:
            refreshed.append("Arena scores")
        if epoch_changed:
            refreshed.append("Epoch ECI scores")
        if refreshed:
            print(f"Rebuilt public outputs; {' and '.join(refreshed)} refreshed.")
        else:
            print("Rebuilt public outputs; no model changes.")
    else:
        print(f"Updated {_diff_title(diff)}; {len(snapshot['models'])} models tracked.")
    return 2 if snapshot["console_html_degraded"] else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
