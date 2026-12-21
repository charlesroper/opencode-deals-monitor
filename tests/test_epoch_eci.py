"""Epoch ECI enrichment tests: CSV parsing, matching, and cache-safe enrichment."""

from __future__ import annotations

from pathlib import Path

import pytest

from opencode_monitor.epoch_eci import (
    EpochECIError,
    EpochIndex,
    EpochModel,
    enrich_epoch_snapshot,
    epoch_eci_collapse,
    fetch_epoch_models,
    parse_epoch_eci_csv,
)
from opencode_monitor.fetcher import FetchError
from opencode_monitor.models import ModelEntry, Snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "epoch-eci-scores.csv"


def _entry(**overrides: object) -> ModelEntry:
    base = ModelEntry(
        key="alpha",
        id="alpha",
        name="Alpha",
        canonical_model_id=None,
        providers=["opencode-go"],
        context_limit=1000,
        output_limit=100,
        input_cost_per_m=1.0,
        output_cost_per_m=2.0,
        go_allowance="$60",
        go_plus_allowance="$120",
        go_estimated_requests_per_5h="600",
        go_plus_estimated_requests_per_5h="1,200",
        badges=[],
        is_free=False,
        is_deprecated=False,
        first_seen="2026-11-01",
        allowance_since="2026-11-01",
        last_changed="2026-11-01",
        last_trend=None,
        info_url=None,
        info_checked=None,
        epoch_url=None,
        epoch_url_checked=None,
        epoch_eci=None,
        epoch_checked=None,
        opencode_url=None,
        opencode_checked=None,
        pydantic_ai_score=None,
        pydantic_ai_combined_score=None,
        pydantic_ai_url=None,
        pydantic_ai_checked=None,
        arena_rating=None,
        arena_url=None,
        arena_checked=None,
    )
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def _snapshot(*entries: ModelEntry) -> Snapshot:
    return Snapshot(
        updated_at="2026-12-20T08:23:00Z",
        console_html_verified_at="2026-12-20T08:23:00Z",
        console_html_degraded=False,
        models={entry["key"]: entry for entry in entries},
    )


def test_fetch_parses_scores_and_rejects_non_finite_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    urls: list[str] = []

    def fake_fetch(url: str, **_: object) -> str:
        urls.append(url)
        return FIXTURE.read_text(encoding="utf-8")

    monkeypatch.setattr("opencode_monitor.epoch_eci.fetch_text", fake_fetch)
    models = fetch_epoch_models(url="https://example.test/eci.csv")
    assert urls == ["https://example.test/eci.csv"]
    scores = {model.name: model.eci for model in models}
    assert scores["Alpha"] == pytest.approx(150.2)
    assert scores["Vendor Delta"] == pytest.approx(147.8)
    assert scores["Beam 1.0"] == pytest.approx(146.9)
    for rejected in ("NaN Model", "Inf Model", "Neg Inf Model", "Missing Model", "Text Model"):
        assert rejected not in scores


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "not,a,csv\na,b\n",
        "Model,eci\n",
        "Model,eci\nAlpha,nan\n",
        "Model,eci\nAlpha,inf\n",
        'Model,eci\n"unterminated,1.0\n',
    ],
)
def test_parse_rejects_malformed_and_empty_csv(payload: str) -> None:
    with pytest.raises(EpochECIError):
        parse_epoch_eci_csv(payload)


def test_fetch_error_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(url: str, **_: object) -> str:
        raise FetchError(url, 503, "server error")

    monkeypatch.setattr("opencode_monitor.epoch_eci.fetch_text", fail)
    with pytest.raises(FetchError):
        fetch_epoch_models(url="https://example.test/eci.csv")


def test_matching_uses_exact_signals_and_deterministic_rules() -> None:
    index = EpochIndex(
        [
            EpochModel("Alpha", 150.2),
            EpochModel("Beta", 149.7),
            EpochModel("Gamma", 148.4),
            EpochModel("Vendor Delta", 147.8),
            EpochModel("Beam 1.0", 146.9),
            EpochModel("Epsilon (0902)", 145.5),
        ]
    )
    assert index.match(_entry(name="Alpha")).eci == pytest.approx(150.2)  # type: ignore[union-attr]
    assert index.match(_entry(id="beta-free", name="Unrelated")).eci == pytest.approx(149.7)  # type: ignore[union-attr]
    assert index.match(
        _entry(id="canonical-no-match", name="Unrelated", canonical_model_id="vendor/gamma")
    ).eci == pytest.approx(148.4)  # type: ignore[union-attr]
    assert index.match(_entry(id="delta-id", name="Delta")).eci == pytest.approx(147.8)  # type: ignore[union-attr]
    assert index.match(
        _entry(
            id="beam-contributor",
            name="Beam Contributor",
            canonical_model_id="reflection/beam-1.0-501b-a23b",
        )
    ).eci == pytest.approx(146.9)  # type: ignore[union-attr]
    assert index.match(_entry(id="epsilon-id", name="Epsilon")).eci == pytest.approx(145.5)  # type: ignore[union-attr]
    assert index.match(_entry(id="preview-no-match", name="Preview")) is None


def test_matching_prefers_unqualified_row_on_normalised_collision() -> None:
    index = EpochIndex(
        [
            EpochModel("Qwen3.8 Max (0902)", 156.04),
            EpochModel("Qwen3.8 Max", 157.56),
        ]
    )
    match = index.match(_entry(id="qwen3.8-max", name="Qwen3.8 Max"))
    assert match is not None
    assert match.eci == pytest.approx(157.56)


def test_collapse_guard_warns_on_more_than_half_drop() -> None:
    snapshot = _snapshot(
        _entry(key="a", id="a", name="Alpha", epoch_eci=1.0),
        _entry(key="b", id="b", name="Beta", epoch_eci=2.0),
        _entry(key="c", id="c", name="Gamma", epoch_eci=3.0),
    )
    warning = epoch_eci_collapse(snapshot, [EpochModel("Alpha", 1.0)])
    assert warning is not None and "down from 3" in warning
    assert (
        epoch_eci_collapse(
            snapshot,
            [EpochModel("Alpha", 1.0), EpochModel("Beta", 2.0)],
        )
        is None
    )


def test_enrich_sets_checked_date_only_when_score_changes() -> None:
    entry = _entry(name="Alpha", id="alpha")
    snapshot = _snapshot(entry)
    models = [EpochModel("Alpha", 150.25)]

    assert enrich_epoch_snapshot(snapshot, models, "2026-12-20") is True
    assert entry["epoch_eci"] == pytest.approx(150.25)
    assert entry["epoch_checked"] == "2026-12-20"

    assert enrich_epoch_snapshot(snapshot, models, "2026-12-21") is False
    assert entry["epoch_checked"] == "2026-12-20"

    assert enrich_epoch_snapshot(snapshot, [EpochModel("Alpha", 151.5)], "2026-12-22") is True
    assert entry["epoch_eci"] == pytest.approx(151.5)
    assert entry["epoch_checked"] == "2026-12-22"


def test_enrich_clears_unmatched_values() -> None:
    entry = _entry(name="Alpha", id="alpha", epoch_eci=150.0, epoch_checked="2026-12-19")
    snapshot = _snapshot(entry)
    assert enrich_epoch_snapshot(snapshot, [EpochModel("Other", 1.0)], "2026-12-20") is True
    assert entry["epoch_eci"] is None
    assert entry["epoch_checked"] == "2026-12-20"
