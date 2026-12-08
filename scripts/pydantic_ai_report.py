"""Print the Pydantic AI match report from the generated public/deals.json."""

from __future__ import annotations

import json

from opencode_monitor.config import Settings


def _is_console_go(entry: dict) -> bool:
    return bool(
        entry.get("badges")
        or entry.get("go_allowance") is not None
        or entry.get("go_plus_allowance") is not None
        or entry.get("go_estimated_requests_per_5h") is not None
        or entry.get("go_plus_estimated_requests_per_5h") is not None
    )


def main() -> None:
    settings = Settings.from_env()
    snapshot = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    entries = snapshot["models"].values()
    if not any("pydantic_ai_score" in entry for entry in entries):
        raise SystemExit(
            "public/deals.json has no Pydantic AI fields; "
            "run `uv run opencode-monitor --force` first"
        )

    go = [entry for entry in entries if "opencode-go" in entry["providers"]]
    console_go = [entry for entry in go if _is_console_go(entry)]
    scored = [entry for entry in go if entry["pydantic_ai_score"] is not None]
    matched_no_score = [
        entry for entry in go if entry["pydantic_ai_url"] and entry["pydantic_ai_score"] is None
    ]
    unmatched = sorted(entry["id"] for entry in go if not entry["pydantic_ai_url"])

    print("Pydantic AI registry matches in public/deals.json")
    print(f"opencode-go provider entries: {len(go)}")
    print(f"  with Pydantic AI registry score: {len(scored)}")
    print(f"console Go models: {len(console_go)}")
    print(
        "  with Pydantic AI registry score: "
        f"{sum(1 for entry in console_go if entry['pydantic_ai_score'] is not None)}"
    )
    print(f"matched without a score: {len(matched_no_score)}")
    print(f"unmatched: {len(unmatched)}")
    for model_id in unmatched:
        print(f"  {model_id}")


if __name__ == "__main__":
    main()
