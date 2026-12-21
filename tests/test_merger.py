"""Merger tests: joining, retention, first_seen, degradation, recovery."""

from __future__ import annotations

from datetime import UTC, datetime

from opencode_monitor.differ import diff_snapshots
from opencode_monitor.merger import is_console_degraded, merge_snapshot
from opencode_monitor.models import ApiModel, ConsoleModel, Snapshot

NOW = datetime(2026, 11, 23, 8, 23, tzinfo=UTC)
TODAY = "2026-11-23"


def _api(
    key: str,
    *,
    name: str | None = None,
    canonical_model_id: str | None = None,
    is_free: bool = False,
    is_deprecated: bool = False,
    providers: tuple[str, ...] = ("opencode-go",),
) -> ApiModel:
    return ApiModel(
        key=key,
        id=key,
        name=name or key.upper(),
        canonical_model_id=canonical_model_id,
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
    name: str | None = None,
) -> ConsoleModel:
    return ConsoleModel(
        key=key,
        name=name or key.upper(),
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
        "epoch_url_checked": None,
        "epoch_eci": None,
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


def test_canonical_change_records_model_ended_and_started() -> None:
    previous = _snapshot(
        {
            "deepseekv41flash": _previous_entry(
                key="deepseekv41flash",
                id="deepseek-v4.1-flash",
                name="DeepSeek V4.1 Flash 1017",
                canonical_model_id="deepseek/deepseek-v4.1-flash-1017",
                info_url="https://example.test/1017",
                info_checked="2026-11-01",
                pydantic_ai_score=80.1,
            )
        }
    )
    api = _api(
        "deepseekv41flash",
        name="DeepSeek V4.1 Flash 1214",
        canonical_model_id="deepseek/deepseek-v4.1-flash-1214",
    )
    console = _console("deepseekv41flash", "$100", "$200")
    snapshot = merge_snapshot(
        {"deepseekv41flash": api},
        {"deepseekv41flash": console},
        previous,
        now=NOW,
    )

    started_key = "deepseekv41flash--1214"
    assert set(snapshot["models"]) == {started_key}
    entry = snapshot["models"][started_key]
    assert entry["name"] == "DeepSeek V4.1 Flash 1214"
    assert entry["go_allowance"] == "$100"
    assert entry["first_seen"] == TODAY
    assert entry["allowance_since"] == TODAY
    assert entry["info_url"] is None
    assert entry["pydantic_ai_score"] is None
    diff = diff_snapshots(previous, snapshot)
    assert diff.added == [started_key]
    assert diff.removed == ["deepseekv41flash"]
    assert diff.changed == []

    next_snapshot = merge_snapshot(
        {"deepseekv41flash": api},
        {"deepseekv41flash": console},
        snapshot,
        now=datetime(2026, 11, 24, 8, 23, tzinfo=UTC),
    )
    assert set(next_snapshot["models"]) == {started_key}
    assert next_snapshot["models"][started_key]["first_seen"] == TODAY
    assert diff_snapshots(snapshot, next_snapshot).is_empty()

    api_v2 = _api(
        "deepseekv41flash",
        name="DeepSeek V4.1 Flash 1315",
        canonical_model_id="deepseek/deepseek-v4.1-flash-1315",
    )
    later_snapshot = merge_snapshot(
        {"deepseekv41flash": api_v2},
        {"deepseekv41flash": console},
        next_snapshot,
        now=datetime(2026, 11, 25, 8, 23, tzinfo=UTC),
    )
    second_started_key = "deepseekv41flash--1315"
    assert set(later_snapshot["models"]) == {second_started_key}
    bump_diff = diff_snapshots(next_snapshot, later_snapshot)
    assert bump_diff.added == [second_started_key]
    assert bump_diff.removed == [started_key]


def test_name_change_keeps_identity_and_invalidates_links() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                canonical_model_id="org/alpha-1",
                go_estimated_requests_per_5h="600",
                go_plus_estimated_requests_per_5h="1,200",
                info_url="https://example.test/aa",
                info_checked="2026-11-01",
                epoch_url="https://example.test/epoch",
                epoch_checked="2026-11-01",
                opencode_url="https://example.test/opencode",
                opencode_checked="2026-11-01",
            )
        }
    )
    api = _api("alpha", name="Alpha Renamed", canonical_model_id="org/alpha-1")
    snapshot = merge_snapshot(
        {"alpha": api},
        {"alpha": _console("alpha")},
        previous,
        now=NOW,
    )

    assert set(snapshot["models"]) == {"alpha"}
    entry = snapshot["models"]["alpha"]
    assert entry["name"] == "Alpha Renamed"
    assert entry["info_url"] is None
    assert entry["info_checked"] is None
    assert entry["epoch_url"] is None
    assert entry["opencode_url"] is None
    diff = diff_snapshots(previous, snapshot)
    assert [(change.key, change.field) for change in diff.changed] == [("alpha", "name")]


def test_canonical_missing_id_changes_identity() -> None:
    previous = _snapshot({"alpha": _previous_entry()})
    console = _console("alpha")
    api = _api("alpha", canonical_model_id="org/alpha-1")
    snapshot = merge_snapshot({"alpha": api}, {"alpha": console}, previous, now=NOW)

    started_key = "alpha--1"
    assert set(snapshot["models"]) == {started_key}
    assert snapshot["models"][started_key]["first_seen"] == TODAY
    diff = diff_snapshots(previous, snapshot)
    assert diff.added == [started_key]
    assert diff.removed == ["alpha"]
    assert diff.changed == []

    api_without_canonical = _api("alpha", canonical_model_id=None)
    later_snapshot = merge_snapshot(
        {"alpha": api_without_canonical},
        {"alpha": console},
        snapshot,
        now=datetime(2026, 11, 24, 8, 23, tzinfo=UTC),
    )
    unversioned_key = "alpha--unversioned"
    assert set(later_snapshot["models"]) == {unversioned_key}
    later_diff = diff_snapshots(snapshot, later_snapshot)
    assert later_diff.added == [unversioned_key]
    assert later_diff.removed == [started_key]


def test_console_only_name_change_invalidates_links() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                key="alpha",
                id="Alpha",
                name="Alpha",
                input_cost_per_m=None,
                output_cost_per_m=None,
                go_estimated_requests_per_5h="600",
                go_plus_estimated_requests_per_5h="1,200",
                info_url="https://example.test/aa",
                info_checked="2026-11-01",
                epoch_url="https://example.test/epoch",
                epoch_checked="2026-11-01",
                opencode_url="https://example.test/opencode",
                opencode_checked="2026-11-01",
            )
        }
    )
    console = _console("alpha", name="Alpha Renamed")
    snapshot = merge_snapshot({}, {"alpha": console}, previous, now=NOW)

    entry = snapshot["models"]["alpha"]
    assert entry["first_seen"] == "2026-11-01"
    assert entry["info_url"] is None
    assert entry["info_checked"] is None
    assert entry["epoch_url"] is None
    assert entry["opencode_url"] is None
    diff = diff_snapshots(previous, snapshot)
    assert [(change.key, change.field) for change in diff.changed] == [("alpha", "name")]


def test_console_only_entry_keeps_identity_when_api_appears() -> None:
    previous = _snapshot(
        {
            "alphakey": _previous_entry(
                key="alphakey",
                id="Alpha Model",
                name="Alpha Model",
                go_estimated_requests_per_5h="600",
                go_plus_estimated_requests_per_5h="1,200",
                info_url="https://example.test/aa",
                info_checked="2026-11-01",
                epoch_url="https://example.test/epoch",
                epoch_checked="2026-11-01",
                opencode_url="https://example.test/opencode",
                opencode_checked="2026-11-01",
            )
        }
    )
    api = _api("alphakey", name="Alpha Model")
    console = _console("alphakey", name="Alpha Model")
    snapshot = merge_snapshot(
        {"alphakey": api},
        {"alphakey": console},
        previous,
        now=NOW,
    )

    assert set(snapshot["models"]) == {"alphakey"}
    entry = snapshot["models"]["alphakey"]
    assert entry["first_seen"] == "2026-11-01"
    assert entry["info_url"] == "https://example.test/aa"
    assert diff_snapshots(previous, snapshot).is_empty()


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


def test_epoch_eci_fields_carry_forward() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                epoch_url="https://epoch.ai/models/alpha",
                epoch_url_checked="2026-11-21",
                epoch_eci=158.48,
                epoch_checked="2026-11-22",
            )
        }
    )
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    entry = snapshot["models"]["alpha"]
    assert entry["epoch_url"] == "https://epoch.ai/models/alpha"
    assert entry["epoch_url_checked"] == "2026-11-21"
    assert entry["epoch_eci"] == 158.48
    assert entry["epoch_checked"] == "2026-11-22"


def test_legacy_epoch_checked_is_not_carried_as_eci_check_date() -> None:
    previous = _snapshot(
        {
            "alpha": _previous_entry(
                epoch_url="https://epoch.ai/models/alpha",
                epoch_checked="2026-11-01",
            )
        }
    )
    previous_entry = previous["models"]["alpha"]
    previous_entry.pop("epoch_eci")
    previous_entry.pop("epoch_url_checked")
    snapshot = merge_snapshot(
        {"alpha": _api("alpha")}, {"alpha": _console("alpha")}, previous, now=NOW
    )
    entry = snapshot["models"]["alpha"]
    assert entry["epoch_eci"] is None
    assert entry["epoch_checked"] is None
    assert entry["epoch_url_checked"] == "2026-11-01"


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
            "epoch_url_checked": None,
            "epoch_eci": None,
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
