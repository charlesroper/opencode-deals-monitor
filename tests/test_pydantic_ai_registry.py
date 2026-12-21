"""Pydantic AI registry tests: pagination, matching, and cache-safe enrichment."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import pytest

from opencode_monitor.fetcher import FetchError
from opencode_monitor.models import ModelEntry, Snapshot
from opencode_monitor.pydantic_ai_registry import (
    API_PARAMS,
    PydanticAIError,
    PydanticAIIndex,
    PydanticAIModel,
    enrich_pydantic_ai_snapshot,
    fetch_pydantic_ai_models,
    parse_pydantic_ai_model,
    pydantic_ai_score_collapse,
)


def _raw(
    slug: str,
    name: str,
    *,
    index: float | None = None,
    combined: float | None = None,
) -> dict[str, object]:
    return {
        "slug": slug,
        "name": name,
        "bench": {"index": index, "pydantic_ai": combined},
    }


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
    )
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def _snapshot(*entries: ModelEntry) -> Snapshot:
    return Snapshot(
        updated_at="2026-12-08T08:23:00Z",
        console_html_verified_at="2026-12-08T08:23:00Z",
        console_html_degraded=False,
        models={entry["key"]: entry for entry in entries},
    )


def test_fetch_pages_until_total(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []
    pages = {
        0: {"total": 3, "models": [_raw("a", "A"), _raw("b", "B")]},
        2: {"total": 3, "models": [_raw("c", "C")]},
    }

    def fake_fetch(url: str, **_: object) -> str:
        urls.append(url)
        offset = int(parse_qs(urlparse(url).query)["offset"][0])
        return json.dumps(pages[offset])

    monkeypatch.setattr("opencode_monitor.pydantic_ai_registry.fetch_text", fake_fetch)
    models = fetch_pydantic_ai_models(base_url="https://example.test/models")

    assert [model.slug for model in models] == ["a", "b", "c"]
    assert len(urls) == 2
    query = parse_qs(urlparse(urls[0]).query)
    assert query["limit"] == ["200"]
    assert query["offset"] == ["0"]
    assert query["intent"] == [API_PARAMS["intent"]]
    assert query["stack"] == [API_PARAMS["stack"]]
    assert query["harness"] == [API_PARAMS["harness"]]


def test_fetch_uses_a_later_page_total(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        0: {"total": 2, "models": [_raw("a", "A")]},
        1: {"total": 3, "models": [_raw("b", "B")]},
        2: {"total": 3, "models": [_raw("c", "C")]},
    }
    calls = 0

    def fake_fetch(url: str, **_: object) -> str:
        nonlocal calls
        calls += 1
        offset = int(parse_qs(urlparse(url).query)["offset"][0])
        return json.dumps(pages[offset])

    monkeypatch.setattr("opencode_monitor.pydantic_ai_registry.fetch_text", fake_fetch)
    models = fetch_pydantic_ai_models(base_url="https://example.test/models")

    assert calls == 3
    assert [model.slug for model in models] == ["a", "b", "c"]


def test_fetch_shrinking_total_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        0: {"total": 3, "models": [_raw("a", "A")]},
        1: {"total": 1, "models": [_raw("b", "B")]},
    }

    def fake_fetch(url: str, **_: object) -> str:
        offset = int(parse_qs(urlparse(url).query)["offset"][0])
        return json.dumps(pages[offset])

    monkeypatch.setattr("opencode_monitor.pydantic_ai_registry.fetch_text", fake_fetch)
    with pytest.raises(PydanticAIError, match="expected 1"):
        fetch_pydantic_ai_models(base_url="https://example.test/models")


def test_fetch_empty_registry_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "opencode_monitor.pydantic_ai_registry.fetch_text",
        lambda url, **_: json.dumps({"total": 0, "models": []}),
    )
    with pytest.raises(PydanticAIError, match="no models"):
        fetch_pydantic_ai_models(base_url="https://example.test/models")


def test_fetch_malformed_payload_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "opencode_monitor.pydantic_ai_registry.fetch_text",
        lambda url, **_: json.dumps({"total": 1, "models": "nope"}),
    )
    with pytest.raises(PydanticAIError, match="no models list"):
        fetch_pydantic_ai_models(base_url="https://example.test/models")


def test_fetch_failure_on_later_page_returns_no_partial_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fake_fetch(url: str, **_: object) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return json.dumps({"total": 2, "models": [_raw("a", "A")]})
        raise FetchError(url, 500, "server error")

    monkeypatch.setattr("opencode_monitor.pydantic_ai_registry.fetch_text", fake_fetch)
    with pytest.raises(FetchError):
        fetch_pydantic_ai_models(base_url="https://example.test/models")


def test_fetch_incomplete_page_set_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def fake_fetch(url: str, **_: object) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return json.dumps({"total": 3, "models": [_raw("a", "A")]})
        return json.dumps({"total": 3, "models": []})

    monkeypatch.setattr("opencode_monitor.pydantic_ai_registry.fetch_text", fake_fetch)
    with pytest.raises(PydanticAIError, match="incomplete"):
        fetch_pydantic_ai_models(base_url="https://example.test/models")


def test_parse_rounds_scores_and_ignores_missing_bench() -> None:
    model = parse_pydantic_ai_model(
        {"slug": "x", "name": "X", "bench": {"index": 84.66, "pydantic_ai": 89.34}}
    )
    assert model is not None
    assert model.score == 84.7
    assert model.combined_score == 89.3

    unbenchmarked = parse_pydantic_ai_model({"slug": "y", "name": "Y"})
    assert unbenchmarked is not None
    assert unbenchmarked.score is None
    assert unbenchmarked.combined_score is None


def test_parse_rejects_non_finite_scores() -> None:
    model = parse_pydantic_ai_model(
        {
            "slug": "x",
            "name": "X",
            "bench": {"index": float("nan"), "pydantic_ai": float("inf")},
        }
    )
    assert model is not None
    assert model.score is None
    assert model.combined_score is None


def test_parse_rejects_entries_without_slug_or_name() -> None:
    assert parse_pydantic_ai_model({"name": "No slug"}) is None
    assert parse_pydantic_ai_model({"slug": "no-name"}) is None
    assert parse_pydantic_ai_model("not a model") is None


def test_match_prefers_canonical_id_over_local_id_and_name() -> None:
    index = PydanticAIIndex(
        [
            PydanticAIModel("deepseek-v4.1-flash", "DeepSeek V4.1 Flash", 59.7, None),
            PydanticAIModel("deepseek-v4.1-flash-1017", "DeepSeek V4.1 Flash 1017", 72.0, None),
        ]
    )
    entry = _entry(
        id="deepseek-v4.1-flash",
        name="DeepSeek V4.1 Flash 1017",
        canonical_model_id="deepseek/deepseek-v4.1-flash-1017",
    )
    match = index.match(entry)
    assert match is not None
    assert match.slug == "deepseek-v4.1-flash-1017"


def test_match_strips_free_and_contributor_suffixes() -> None:
    index = PydanticAIIndex([PydanticAIModel("muse-spark-1.2", "Muse Spark 1.2", 62.3, None)])
    entry = _entry(
        id="muse-spark-1.2-contributor-free",
        name="Muse Spark 1.2 Contributor Free",
    )
    match = index.match(entry)
    assert match is not None
    assert match.slug == "muse-spark-1.2"


def test_match_unique_normalised_name() -> None:
    index = PydanticAIIndex([PydanticAIModel("glm-5.3", "GLM-5.3", 75.4, None)])
    entry = _entry(id="glm53", name="GLM 5.3")
    match = index.match(entry)
    assert match is not None
    assert match.slug == "glm-5.3"


def test_match_ambiguous_name_returns_none() -> None:
    index = PydanticAIIndex(
        [
            PydanticAIModel("one", "Same Name", 1.0, None),
            PydanticAIModel("two", "Same Name", 2.0, None),
        ]
    )
    assert index.match(_entry(id="no-match", name="Same Name")) is None


def test_match_prefers_exact_slug_over_normalised_collision() -> None:
    index = PydanticAIIndex(
        [
            PydanticAIModel("glm-5.3", "GLM 5.3", 1.0, None),
            PydanticAIModel("glm53", "GLM 53", 2.0, None),
        ]
    )
    entry = _entry(
        id="no-match",
        name="Unknown Model",
        canonical_model_id="zhipuai/glm-5.3",
    )
    match = index.match(entry)
    assert match is not None
    assert match.slug == "glm-5.3"


def test_pydantic_ai_score_collapse_detects_a_drop() -> None:
    snapshot = _snapshot(
        _entry(pydantic_ai_score=70.0),
        _entry(key="beta", id="beta", name="Beta", pydantic_ai_score=80.0),
    )
    warning = pydantic_ai_score_collapse(snapshot, [PydanticAIModel("other", "Other", None, None)])
    assert warning is not None
    assert "down from 2" in warning


def test_pydantic_ai_score_collapse_returns_none_when_scores_hold() -> None:
    snapshot = _snapshot(_entry(pydantic_ai_score=70.0))
    assert (
        pydantic_ai_score_collapse(snapshot, [PydanticAIModel("alpha", "Alpha", 70.0, None)])
        is None
    )


def test_enrich_sets_fields_and_checked_date_without_a_change_on_recheck() -> None:
    entry = _entry()
    snapshot = _snapshot(entry)
    models = [PydanticAIModel("alpha", "Alpha", 84.6, 89.3)]

    assert enrich_pydantic_ai_snapshot(snapshot, models, "2026-12-08") is True
    assert entry["pydantic_ai_score"] == 84.6
    assert entry["pydantic_ai_combined_score"] == 89.3
    assert entry["pydantic_ai_url"] == "https://pydantic.dev/models/list/alpha/"
    assert entry["pydantic_ai_checked"] == "2026-12-08"

    assert enrich_pydantic_ai_snapshot(snapshot, models, "2026-12-09") is False
    assert entry["pydantic_ai_checked"] == "2026-12-08"


def test_enrich_keeps_checked_null_when_nothing_has_ever_been_set() -> None:
    entry = _entry()
    snapshot = _snapshot(entry)
    assert (
        enrich_pydantic_ai_snapshot(
            snapshot, [PydanticAIModel("other", "Other", 1.0, None)], "2026-12-08"
        )
        is False
    )
    assert entry["pydantic_ai_checked"] is None


def test_enrich_reports_score_changes_and_clears_unmatched_values() -> None:
    entry = _entry()
    snapshot = _snapshot(entry)
    assert enrich_pydantic_ai_snapshot(
        snapshot, [PydanticAIModel("alpha", "Alpha", 84.6, 89.3)], "2026-12-08"
    )

    assert enrich_pydantic_ai_snapshot(
        snapshot, [PydanticAIModel("alpha", "Alpha", 85.0, 89.3)], "2026-12-09"
    )
    assert entry["pydantic_ai_score"] == 85.0

    assert enrich_pydantic_ai_snapshot(
        snapshot, [PydanticAIModel("other", "Other", 1.0, None)], "2026-12-10"
    )
    assert entry["pydantic_ai_score"] is None
    assert entry["pydantic_ai_combined_score"] is None
    assert entry["pydantic_ai_url"] is None


def test_enrich_keeps_url_and_combined_score_when_index_is_missing() -> None:
    entry = _entry()
    snapshot = _snapshot(entry)
    assert enrich_pydantic_ai_snapshot(
        snapshot, [PydanticAIModel("alpha", "Alpha", None, 70.9)], "2026-12-08"
    )
    assert entry["pydantic_ai_score"] is None
    assert entry["pydantic_ai_combined_score"] == 70.9
    assert entry["pydantic_ai_url"] == "https://pydantic.dev/models/list/alpha/"
