"""Print the Arena score and Epoch ECI match report from public/deals.json."""

from __future__ import annotations

import json
from typing import Any

from opencode_monitor.config import Settings

REQUIRED_FIELDS = ("arena_rating", "arena_url", "epoch_eci", "epoch_url")


def _is_console_go(entry: dict[str, Any]) -> bool:
    return bool(
        entry.get("badges")
        or entry.get("go_allowance") is not None
        or entry.get("go_plus_allowance") is not None
        or entry.get("go_estimated_requests_per_5h") is not None
        or entry.get("go_plus_estimated_requests_per_5h") is not None
    )


def _is_go_model(entry: dict[str, Any]) -> bool:
    if entry.get("is_deprecated"):
        return False
    return "opencode-go" in entry.get("providers", []) or _is_console_go(entry)


def build_report(snapshot: dict[str, Any]) -> str:
    """Render the unified benchmark match report from a deals snapshot."""
    entries = list(snapshot["models"].values())
    if not all(all(field in entry for field in REQUIRED_FIELDS) for entry in entries):
        raise ValueError(
            "public/deals.json is missing benchmark fields; "
            "run `uv run opencode-monitor --force` first"
        )
    provider_entries = [entry for entry in entries if "opencode-go" in entry["providers"]]
    go_models = [entry for entry in entries if _is_go_model(entry)]
    console_go = [entry for entry in go_models if _is_console_go(entry)]

    lines = ["Benchmark matches in public/deals.json", ""]

    lines.append("Arena score matches")
    for label, group in (
        ("all tracked models", entries),
        ("Go models", go_models),
        ("console Go models", console_go),
    ):
        scored = sum(1 for entry in group if entry.get("arena_rating") is not None)
        lines.extend([f"  {label}: {len(group)}", f"    with Arena score: {scored}"])
    arena_without_score = sorted(
        entry["id"]
        for entry in go_models
        if entry.get("arena_url") and entry.get("arena_rating") is None
    )
    lines.append(f"  matched without a score: {len(arena_without_score)}")
    lines.extend(f"    {model_id}" for model_id in arena_without_score)
    lines.extend(
        _unmatched_lines("unmatched opencode-go provider entries", provider_entries, "arena_rating")
    )
    lines.extend(_unmatched_lines("unmatched Go models", go_models, "arena_rating"))

    lines.extend(["", "Epoch ECI matches"])
    for label, group in (
        ("all tracked models", entries),
        ("Go models", go_models),
        ("console Go models", console_go),
    ):
        scored = sum(1 for entry in group if entry.get("epoch_eci") is not None)
        lines.extend([f"  {label}: {len(group)}", f"    with Epoch ECI: {scored}"])
    epoch_without_score = sorted(
        entry["id"]
        for entry in go_models
        if entry.get("epoch_url") and entry.get("epoch_eci") is None
    )
    lines.append(f"  verified Epoch AI page without Epoch ECI: {len(epoch_without_score)}")
    lines.extend(f"    {model_id}" for model_id in epoch_without_score)
    lines.extend(
        _unmatched_lines("unmatched opencode-go provider entries", provider_entries, "epoch_eci")
    )
    lines.extend(_unmatched_lines("unmatched Go models", go_models, "epoch_eci"))
    return "\n".join(lines)


def _unmatched_lines(label: str, entries: list[dict[str, Any]], score_key: str) -> list[str]:
    unmatched = sorted(entry["id"] for entry in entries if entry.get(score_key) is None)
    return [f"  {label}: {len(unmatched)}", *(f"    {model_id}" for model_id in unmatched)]


def main() -> None:
    settings = Settings.from_env()
    snapshot = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    try:
        report = build_report(snapshot)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(report)


if __name__ == "__main__":
    main()
