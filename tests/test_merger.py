"""Merger tests: joining, retention, first_seen, degradation, recovery."""

from __future__ import annotations

from datetime import UTC, datetime

from opencode_monitor.merger import is_console_degraded, merge_snapshot
from opencode_monitor.models import ApiModel, ConsoleModel, Snapshot

NOW = datetime(2026, 11, 23, 8, 23, tzinfo=UTC)
TODAY = "2026-11-23"


def _api(
    key: str,
    *,
    is_free: bool = False,
    is_deprecated: bool = False,
    providers: tuple[str, ...] = ("opencode-go",),
) -> ApiModel:
    return ApiModel(
        key=key,
        id=key,
        name=key.upper(),
        canonical_model_id=None,
        providers=providers,
        context_limit=1000,
        output_limit=100,
        input_cost_per_m=1.0,
        output_cost_per_m=2.0,
        is_free=is_free,
        is_deprecated=is_deprecated,
    )


def _console(
    key: str,
    go: str = "$60",
    go_plus: str = "$120",
    go_requests: str = "600",
    go_plus_requests: str = "1,200",
    badges: tuple[str, ...] = (),
) -> ConsoleModel:
    return ConsoleModel(
        key=key,
        name=key.upper(),
        go_allowance=go,
        go_plus_allowance=go_plus,
        go_estimated_requests_per_5h=go_requests,
        go_plus_estimated_requests_per_5h=go_plus_requests,
        badges=badges,
        is_free=False,
    )


def _snapshot(models: dict, *, verified_at: str | None = "2026-11-22T08:23:00Z") -> Snapshot:
    return Snapshot(
        updated_at="2026-11-22T08:23:00Z",
        console_html_verified_at=verified_at,
        console_html_degraded=False,
        models=models,
    )


def _previous_entry(**overrides: object) -> dict:
    base = {
        "key": "alpha",
        "id": "alpha",
        "name": "ALPHA",
        "canonical_model_id": None,
        "providers": ["opencode-go"],
        "context_limit": 1000,
        "output_limit": 100,
        "input_cost_per_m": 1.0,
        "output_cost_per_m": 2.0,
        "go_allowance": "$60",
        "go_plus_allowance": "$120",
        "go_estimated_requests_per_5h": None,
        "go_plus_estimated_requests_per_5h": None,
        "badges": [],
        "is_free": False,
        "is_deprecated": False,
        "first_seen": "2026-11-01",
        "allowance_since": "2026-11-02",
        "last_changed": "2026-11-02",
        "last_trend": None,
        "info_url": None,
        "info_checked": None,
        "epoch_url": None,
        "epoch_checked": None,
        "opencode_url": None,
        "opencode_checked": None,
        "pydantic_ai_score": None,
        "pydantic_ai_combined_score": None,
        "pydantic_ai_url": None,
        "pydantic_ai_checked": None,
    }
    base.update(overrides)
    return base


def test_join_by_normalised_key() -> None:
    console = _console("glm53", "$500", "$1,000")
    snapshot = merge_snapshot({"glm53": _api("glm53")}, {"glm53": console}, None, now=NOW)
    entry = snapshot["models"]["glm53"]
    assert entry["go_allowance"] == "$500"
    assert entry["go_plus_allowance"] == "$1,000"
    assert entry["go_estimated_requests_per_5h"] == "600"
    assert entry["go_plus_estimated_requests_per_5h"] == "1,200"
    assert entry["first_seen"] == TODAY
    assert entry["allowance_since"] == TODAY


def test_unmatched_entries_retained() -> None:
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")},
        {"beta": _console("beta")},
        None,
        now=NOW,
    )
    assert "alpha" in snapshot["models"]
    beta = snapshot["models"]["beta"]
    assert beta["go_allowance"] == "$60"
    assert beta["providers"] == []
    assert beta["first_seen"] == TODAY


def test_first_seen_preserved_and_allowance_since_resets() -> None:
    previous = _snapshot({"alpha": _previous_entry()})
    # Same allowance: first_seen and allowance_since carry over.
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    entry = snapshot["models"]["alpha"]
    assert entry["first_seen"] == "2026-11-01"
    assert entry["allowance_since"] == "2026-11-02"

    # Allowance changed: allowance_since resets to today.
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha", "$90")}, previous, now=NOW
    )
    assert snapshot["models"]["alpha"]["allowance_since"] == TODAY


def test_pydantic_ai_fields_carry_forward() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                pydantic_ai_score=84.6,
                pydantic_ai_combined_score=89.3,
                pydantic_ai_url="https://pydantic.dev/models/list/alpha/",
                pydantic_ai_checked="2026-11-22",
            )
        }
    )
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    entry = snapshot["models"]["alpha"]
    assert entry["pydantic_ai_score"] == 84.6
    assert entry["pydantic_ai_combined_score"] == 89.3
    assert entry["pydantic_ai_url"] == "https://pydantic.dev/models/list/alpha/"
    assert entry["pydantic_ai_checked"] == "2026-11-22"


def test_degraded_scrape_carries_fields_forward() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                go_estimated_requests_per_5h="700",
                go_plus_estimated_requests_per_5h="1,400",
                badges=["Promo"],
            )
        }
    )
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {}, previous, now=NOW, html_fetch_failed=True
    )
    entry = snapshot["models"]["alpha"]
    assert snapshot["console_html_degraded"] is True
    assert snapshot["console_html_verified_at"] == "2026-11-22T08:23:00Z"
    assert entry["go_allowance"] == "$60"
    assert entry["go_plus_allowance"] == "$120"
    assert entry["go_estimated_requests_per_5h"] == "700"
    assert entry["go_plus_estimated_requests_per_5h"] == "1,400"
    assert entry["badges"] == ["Promo"]
    assert entry["allowance_since"] == "2026-11-02"


def test_recovery_clears_degraded_flag() -> None:
    previous = _snapshot({"alpha": _previous_entry()})
    previous["console_html_degraded"] = True
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    assert snapshot["console_html_degraded"] is False
    assert snapshot["console_html_verified_at"] == "2026-11-23T08:23:00Z"


def test_drop_over_half_is_degraded() -> None:
    previous_models = {
        f"m{i}": {
            "key": f"m{i}",
            "id": f"m{i}",
            "name": f"M{i}",
            "providers": [],
            "context_limit": None,
            "output_limit": None,
            "input_cost_per_m": None,
            "output_cost_per_m": None,
            "go_allowance": "$60",
            "go_plus_allowance": "$120",
            "badges": [],
            "is_free": False,
            "first_seen": "2026-11-01",
            "allowance_since": "2026-11-01",
            "last_changed": "2026-11-01",
            "last_trend": None,
            "info_url": None,
            "info_checked": None,
            "epoch_url": None,
            "epoch_checked": None,
            "opencode_url": None,
            "opencode_checked": None,
        }
        for i in range(10)
    }
    previous = _snapshot(previous_models)
    surviving = {f"m{i}": _console(f"m{i}") for i in range(4)}
    assert is_console_degraded(surviving, previous, html_fetch_failed=False) is True
    healthy = {f"m{i}": _console(f"m{i}") for i in range(6)}
    assert is_console_degraded(healthy, previous, html_fetch_failed=False) is False


def test_last_changed_backfilled_from_known_dates() -> None:
    previous_models = {
        "alpha": {
            "key": "alpha",
            "id": "alpha",
            "name": "ALPHA",
            "canonical_model_id": None,
            "providers": ["opencode-go"],
            "context_limit": 1000,
            "output_limit": 100,
            "input_cost_per_m": 1.0,
            "output_cost_per_m": 2.0,
            "go_allowance": "$60",
            "go_plus_allowance": "$120",
            "badges": [],
            "is_free": False,
            "first_seen": "2026-11-01",
            "allowance_since": "2026-11-10",
            # No last_changed key: state predates the field.
        }
    }
    previous = _snapshot(previous_models)
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    # Falls back to the later of first_seen and allowance_since.
    assert snapshot["models"]["alpha"]["last_changed"] == "2026-11-10"


def test_models_sorted_deterministically() -> None:
    snapshot = merge_snapshot(
        {"zeta": _api("zeta"), "alpha": _api("alpha")},
        {"mid": _console("mid")},
        None,
        now=NOW,
    )
    assert list(snapshot["models"]) == ["alpha", "mid", "zeta"]


def test_is_free_or_from_console() -> None:
    console = _console("alpha")
    console = ConsoleModel(
        key="alpha",
        name="ALPHA",
        go_allowance="$60",
        go_plus_allowance="$120",
        go_estimated_requests_per_5h="600",
        go_plus_estimated_requests_per_5h="1,200",
        badges=(),
        is_free=True,
    )
    snapshot = merge_snapshot({"alpha": _api("alpha")}, {"alpha": console}, None, now=NOW)
    assert snapshot["models"]["alpha"]["is_free"] is True


def test_free_go_model_without_console_allowance_infers_unlimited() -> None:
    snapshot = merge_snapshot({"ember": _api("ember", is_free=True)}, {}, None, now=NOW)
    entry = snapshot["models"]["ember"]
    assert entry["go_allowance"] == "∞"
    assert entry["go_plus_allowance"] == "∞"
    assert entry["go_estimated_requests_per_5h"] == "∞"
    assert entry["go_plus_estimated_requests_per_5h"] == "∞"
    assert entry["allowance_since"] == TODAY


def test_deprecated_free_go_model_gets_no_inferred_allowance() -> None:
    api = _api("oldfree", is_free=True, is_deprecated=True)
    snapshot = merge_snapshot({"oldfree": api}, {}, None, now=NOW)
    assert snapshot["models"]["oldfree"]["go_allowance"] is None
    assert snapshot["models"]["oldfree"]["is_deprecated"] is True


def test_free_opencode_only_model_gets_no_inferred_allowance() -> None:
    api = _api("pickle", is_free=True, providers=("opencode",))
    snapshot = merge_snapshot({"pickle": api}, {}, None, now=NOW)
    assert snapshot["models"]["pickle"]["go_allowance"] is None


def test_console_allowance_not_overwritten_by_inference() -> None:
    snapshot = merge_snapshot(
        {"alpha": _api("alpha", is_free=True)}, {"alpha": _console("alpha")}, None, now=NOW
    )
    entry = snapshot["models"]["alpha"]
    assert entry["go_allowance"] == "$60"
    assert entry["go_estimated_requests_per_5h"] == "600"


def test_console_estimates_preserved_when_allowance_inferred() -> None:
    console = ConsoleModel(
        key="ember",
        name="EMBER",
        go_allowance=None,
        go_plus_allowance=None,
        go_estimated_requests_per_5h="600",
        go_plus_estimated_requests_per_5h="1,200",
        badges=(),
        is_free=False,
    )
    snapshot = merge_snapshot(
        {"ember": _api("ember", is_free=True)}, {"ember": console}, None, now=NOW
    )
    entry = snapshot["models"]["ember"]
    assert entry["go_allowance"] == "∞"
    assert entry["go_plus_allowance"] == "∞"
    assert entry["go_estimated_requests_per_5h"] == "600"
    assert entry["go_plus_estimated_requests_per_5h"] == "1,200"


def test_console_derived_free_is_not_inferred() -> None:
    console = ConsoleModel(
        key="alpha",
        name="ALPHA",
        go_allowance=None,
        go_plus_allowance=None,
        go_estimated_requests_per_5h=None,
        go_plus_estimated_requests_per_5h=None,
        badges=(),
        is_free=True,
    )
    snapshot = merge_snapshot({"alpha": _api("alpha")}, {"alpha": console}, None, now=NOW)
    entry = snapshot["models"]["alpha"]
    assert entry["is_free"] is True
    assert entry["go_allowance"] is None
