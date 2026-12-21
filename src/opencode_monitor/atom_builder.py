"""RFC 4287 Atom 1.0 feed generation, plus shared Recent changes formatting."""

from __future__ import annotations

import hashlib
import html
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from .config import Settings
from .differ import trend_for_changes
from .models import ESTIMATED_REQUEST_FIELDS, Change, HistoryEntry, ModelEntry, brave_ai_url

ATOM_NS = "http://www.w3.org/2005/Atom"

ET.register_namespace("", ATOM_NS)

# Readable names for the tracked change fields, shared by the feed and the page.
FIELD_LABELS = {
    "go_allowance": "Go allowance",
    "go_plus_allowance": "Go Plus allowance",
    "go_estimated_requests_per_5h": "Go estimated requests / 5 hr",
    "go_plus_estimated_requests_per_5h": "Go Plus estimated requests / 5 hr",
    "input_cost_per_m": "Input price",
    "output_cost_per_m": "Output price",
    "is_free": "Free tier",
    "is_deprecated": "Deprecated",
    "badges": "Badges",
    "name": "Name",
    "canonical_model_id": "Canonical model ID",
}

_GO_FIELDS = ("go_allowance", "go_plus_allowance", *ESTIMATED_REQUEST_FIELDS)

# User-facing tracked fields shown when a model starts. Name is the heading
# and canonical model ID is not a deal fact, so both are excluded.
STARTING_FIELDS = (
    *_GO_FIELDS,
    "input_cost_per_m",
    "output_cost_per_m",
    "is_free",
    "is_deprecated",
    "badges",
)


def entry_id(timestamp: str, added: list[str], changed: list[Any], removed: list[str]) -> str:
    """Deterministic entry id so republished runs never duplicate entries.

    The hash covers the UTC date and the diff content, so the same change
    republished on the same day keeps its id.
    """
    date = timestamp.split("T")[0]
    digest = hashlib.sha256(
        "\x00".join(
            [
                date,
                *added,
                *[f"{c['key']}:{c['field']}:{c['old']}->{c['new']}" for c in changed],
                *removed,
            ]
        ).encode("utf-8")
    ).hexdigest()[:10]
    return f"urn:opencode-deals:{date}:{digest}"


def entry_anchor(history_id: str) -> str:
    """DOM anchor for a history entry, e.g. ``chg-2026-11-23-abc123``."""
    return history_id.replace("urn:opencode-deals:", "chg-").replace(":", "-")


def field_label(field: str) -> str:
    """Readable label for a tracked field."""
    return FIELD_LABELS.get(field, field.replace("_", " "))


def format_value(field: str, value: Any) -> str:
    """Readable value for a tracked field: no Python reprs, no raw ``None``."""
    if value is None:
        return "none"
    if field == "badges":
        items = [str(item) for item in value] if isinstance(value, list) else [str(value)]
        return ", ".join(items) if items else "none"
    if field in {"is_free", "is_deprecated"}:
        return "yes" if value else "no"
    if field in {"input_cost_per_m", "output_cost_per_m"}:
        return f"${value:.2f}/M" if isinstance(value, (int, float)) else str(value)
    return str(value)


def format_timestamp(timestamp: str) -> str:
    """Human timestamp: ``2026-11-23T08:23:00Z`` -> ``23 November 2026, 08:23 UTC``."""
    try:
        stamp = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return timestamp
    return f"{stamp.day} {stamp.strftime('%B %Y')}, {stamp.strftime('%H:%M')} UTC"


def degraded_refresh_sentence() -> str:
    """Sentence shared when a check cannot refresh allowances and Estimated requests."""
    return "Could not refresh Go and Go Plus allowances, or Estimated requests."


def _escape(value: Any) -> str:
    return html.escape(_plain(value), quote=True)


def _plain(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(_plain(item) for item in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _entry_title(entry: HistoryEntry) -> str:
    if entry["title"]:
        return entry["title"]
    return format_diff_title(
        len(entry["added"]),
        len(entry["changed"]),
        len(entry["removed"]),
    )


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    if count == 1:
        return f"{count} {singular}"
    return f"{count} {plural or f'{singular}s'}"


def format_diff_title(added_count: int, changed_count: int, removed_count: int) -> str:
    """Summary title for snapshot additions, changes, and removals."""
    parts: list[str] = []
    if added_count:
        parts.append(_plural(added_count, "model started", "models started"))
    if changed_count:
        parts.append(_plural(changed_count, "change"))
    if removed_count:
        parts.append(_plural(removed_count, "model ended", "models ended"))
    return ", ".join(parts) or "No changes"


def _model_name(names: dict[str, str], key: str) -> str:
    return names.get(key) or key


def format_change_text(change: dict[str, Any]) -> str:
    """Plain human-readable description of a single tracked-field update."""
    field = change["field"]
    return (
        f"{field_label(field)} from "
        f"{format_value(field, change['old'])} to "
        f"{format_value(field, change['new'])}"
    )


def starting_values_for_model(model: ModelEntry) -> dict[str, Any]:
    """Starting tracked-field values for one model, badges copied."""
    values: dict[str, Any] = {}
    for field in STARTING_FIELDS:
        if field in model:
            value = model[field]
            values[field] = list(value) if isinstance(value, list) else value
    return values


def resolve_starting_values(
    entry: HistoryEntry,
    key: str,
    models: dict[str, ModelEntry] | None = None,
) -> dict[str, Any] | None:
    """Stored starting values, else current snapshot values, else ``None``."""
    stored = (entry.get("starting_values") or {}).get(key)
    if stored is not None:
        return {field: stored[field] for field in STARTING_FIELDS if field in stored}
    model = (models or {}).get(key)
    return starting_values_for_model(model) if model is not None else None


def format_starting_lines(values: dict[str, Any]) -> list[str]:
    """One ``Label: value`` line per starting field set, with one line standing in
    for four missing Go figures."""
    lines: list[str] = []
    for field in STARTING_FIELDS:
        value = values.get(field)
        if value is None or value is False or value == []:
            continue
        lines.append(f"{field_label(field)}: {format_value(field, value)}")
    if all(values.get(field) is None for field in _GO_FIELDS):
        lines.insert(0, "No allowances or Estimated requests")
    return lines


def group_changes_by_model(
    changed: list[dict[str, Any]],
) -> list[tuple[str, str | None, list[dict[str, Any]]]]:
    """Group field changes by model key in first-seen order, with overall trend."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for change in changed:
        grouped.setdefault(change["key"], []).append(change)
    result: list[tuple[str, str | None, list[dict[str, Any]]]] = []
    for key, items in grouped.items():
        trend = trend_for_changes(
            [
                Change(key=key, field=item["field"], old=item["old"], new=item["new"])
                for item in items
            ]
        )
        result.append((key, trend, items))
    return result


def _atom_marker(trend: str | None) -> str:
    # Okabe-Ito mid-tone colours keep 3:1+ contrast on both light and dark
    # reader themes; readers that strip inline styles fall back to glyphs.
    if trend == "up":
        return '<span style="color:#009e73">▲</span> '
    if trend == "down":
        return '<span style="color:#d55e00">▼</span> '
    return ""


def _entry_content_html(entry: HistoryEntry, models: dict[str, ModelEntry] | None = None) -> str:
    names = entry.get("names") or {}
    affected_keys = list(
        dict.fromkeys(
            [
                *entry["added"],
                *(change["key"] for change in entry["changed"]),
                *entry["removed"],
            ]
        )
    )
    lines: list[str] = []
    if entry.get("note"):
        lines.append(f"<p>{_escape(entry['note'])}</p>")
    if entry["added"]:
        lines.append("<p>Starting:</p>")
        for key in entry["added"]:
            lines.append(f"<h4>{_atom_marker('up')}{_escape(_model_name(names, key))}</h4>")
            values = resolve_starting_values(entry, key, models)
            if values:
                lines.append("<ul>")
                lines.extend(f"<li>{_escape(line)}</li>" for line in format_starting_lines(values))
                lines.append("</ul>")
    if entry["changed"]:
        lines.append("<p>Changed:</p>")
        for key, trend, group in group_changes_by_model(entry["changed"]):
            lines.append(f"<h4>{_atom_marker(trend)}{_escape(_model_name(names, key))}</h4>")
            lines.append("<ul>")
            lines.extend(f"<li>{_escape(format_change_text(change))}</li>" for change in group)
            lines.append("</ul>")
    if entry["removed"]:
        lines.append("<p>Ended:</p>")
        lines.append("<ul>")
        lines.extend(
            f"<li>{_atom_marker('down')}{_escape(_model_name(names, key))}</li>"
            for key in entry["removed"]
        )
        lines.append("</ul>")
    if affected_keys:
        research_links = ", ".join(
            f'<a href="{_escape(brave_ai_url(_model_name(names, key)))}" '
            f'target="_blank" rel="noopener noreferrer">'
            f"{_escape(_model_name(names, key))}</a>"
            for key in affected_keys
        )
        lines.append(f"<p>Brave Ask: {research_links}</p>")
    if entry["degraded"]:
        lines.append(
            f"<p>{degraded_refresh_sentence()} "
            "The figures were carried forward from the last successful check.</p>"
        )
    return "\n".join(lines) or "<p>No changes.</p>"


def build_feed(
    entries: list[HistoryEntry],
    settings: Settings,
    models: dict[str, ModelEntry] | None = None,
) -> str:
    """Render up to the latest history entries as an Atom 1.0 document."""
    feed = ET.Element("feed", {"xmlns": ATOM_NS})
    base = settings.base_url
    ET.SubElement(feed, "id").text = base
    ET.SubElement(feed, "title").text = settings.feed_title
    ET.SubElement(feed, "icon").text = f"{base}/icon.png"
    author = ET.SubElement(feed, "author")
    ET.SubElement(author, "name").text = settings.feed_title
    ET.SubElement(feed, "updated").text = (
        max(entry["timestamp"] for entry in entries) if entries else "1970-01-01T00:00:00Z"
    )
    ET.SubElement(
        feed,
        "link",
        {"rel": "self", "type": "application/atom+xml", "href": f"{base}/feed.xml"},
    )
    ET.SubElement(
        feed,
        "link",
        {"rel": "alternate", "type": "text/html", "href": f"{base}/"},
    )

    for entry in entries[-settings.history_limit :]:
        element = ET.SubElement(feed, "entry")
        ET.SubElement(element, "id").text = entry["id"]
        ET.SubElement(element, "title").text = _entry_title(entry)
        ET.SubElement(element, "updated").text = entry["timestamp"]
        ET.SubElement(
            element,
            "link",
            {
                "rel": "alternate",
                "type": "text/html",
                "href": f"{base}/#{entry_anchor(entry['id'])}",
            },
        )
        content = ET.SubElement(element, "content", {"type": "html"})
        content.text = _entry_content_html(entry, models)

    ET.indent(feed)
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True).decode("utf-8")
