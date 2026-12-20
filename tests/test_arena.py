"""Arena enrichment tests: Parquet fetch, matching, sitemap links and guards."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from opencode_monitor.arena import (
    ARENA_LEADERBOARD_URL,
    ArenaError,
    ArenaIndex,
    ArenaModel,
    arena_score_collapse,
    arena_slug,
    enrich_arena_snapshot,
    fetch_arena_models,
    fetch_arena_sitemap,
    normalise_arena_name,
    parse_arena_sitemap,
)
from opencode_monitor.fetcher import FetchError
from opencode_monitor.models import ModelEntry, Snapshot

FIXTURES = Path(__file__).parent / "fixtures"
PARQUET_FIXTURE = FIXTURES / "arena-webdev-latest.parquet"
SITEMAP_FIXTURE = FIXTURES / "arena-sitemap.xml"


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


def _fake_fetch(
    monkeypatch: pytest.MonkeyPatch,
    *,
    listing: object,
    parquet: bytes,
    text_url: str = "https://example.test/tree",
    file_url: str = "https://example.test/resolve/webdev/latest.parquet",
) -> tuple[list[str], list[str]]:
    text_urls: list[str] = []
    file_urls: list[str] = []

    def fake_text(url: str, **_: object) -> str:
        text_urls.append(url)
        return json.dumps(listing)

    def fake_bytes(url: str, **_: object) -> bytes:
        file_urls.append(url)
        return parquet

    monkeypatch.setattr("opencode_monitor.arena.fetch_text", fake_text)
    monkeypatch.setattr("opencode_monitor.arena.fetch_bytes", fake_bytes)
    return text_urls, file_urls


def test_fetch_reads_latest_parquet_from_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = [
        {"type": "file", "path": "webdev/full-00000-of-00001.parquet"},
        {"type": "file", "path": "webdev/latest-00000-of-00001.parquet"},
        {"type": "directory", "path": "webdev/latest-dir.parquet"},
    ]
    text_urls, file_urls = _fake_fetch(
        monkeypatch,
        listing=listing,
        parquet=PARQUET_FIXTURE.read_bytes(),
        file_url="https://example.test/resolve/webdev/latest-00000-of-00001.parquet",
    )
    models = fetch_arena_models(
        tree_url="https://example.test/tree",
        resolve_url="https://example.test/resolve",
    )
    assert text_urls == ["https://example.test/tree"]
    assert file_urls == ["https://example.test/resolve/webdev/latest-00000-of-00001.parquet"]
    names = {model.name: model.rating for model in models}
    assert names["Kimi K3"] == pytest.approx(1550.4)
    assert names["DeepSeek-V4.1-Flash-20261017 (Max)"] == pytest.approx(1656.5676960431995)
    assert "Should Ignore" not in names
    assert "NaN Model" not in names
    assert "Inf Model" not in names
    assert "Null Model" not in names


@pytest.mark.parametrize(
    "listing",
    [
        "not json",
        {"files": []},
        [{"type": "file", "path": "webdev/full-00000-of-00001.parquet"}],
        [],
    ],
)
def test_fetch_rejects_bad_or_empty_listing(
    monkeypatch: pytest.MonkeyPatch, listing: object
) -> None:
    def fake_text(url: str, **_: object) -> str:
        return listing if isinstance(listing, str) else json.dumps(listing)

    monkeypatch.setattr("opencode_monitor.arena.fetch_text", fake_text)
    with pytest.raises(ArenaError):
        fetch_arena_models(tree_url="https://example.test/tree", resolve_url="https://e.test")


def test_fetch_rejects_corrupt_parquet(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_fetch(
        monkeypatch,
        listing=[{"type": "file", "path": "webdev/latest-00000-of-00001.parquet"}],
        parquet=b"not a parquet file",
    )
    with pytest.raises(ArenaError):
        fetch_arena_models(tree_url="https://example.test/tree", resolve_url="https://e.test")


def test_fetch_rejects_empty_dataset(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    empty = tmp_path / "empty.parquet"
    with duckdb.connect() as con:
        con.execute(
            "COPY (SELECT 'Other' AS model_name, 1.0 AS rating, 'text' AS category) "
            f"TO '{empty}' (FORMAT PARQUET)"
        )
    _fake_fetch(
        monkeypatch,
        listing=[{"type": "file", "path": "webdev/latest-00000-of-00001.parquet"}],
        parquet=empty.read_bytes(),
    )
    with pytest.raises(ArenaError):
        fetch_arena_models(tree_url="https://example.test/tree", resolve_url="https://e.test")


def test_sitemap_parsing_and_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    urls = parse_arena_sitemap(SITEMAP_FIXTURE.read_text(encoding="utf-8"))
    assert urls
    assert all("leaderboard/code/webdev/models/" in url for url in urls)
    assert not any("leaderboard/agent/models/" in url for url in urls)

    monkeypatch.setattr(
        "opencode_monitor.arena.fetch_text",
        lambda url, **_: SITEMAP_FIXTURE.read_text(encoding="utf-8"),
    )
    assert fetch_arena_sitemap(url="https://arena.ai/sitemap-models.xml") == urls


def test_sitemap_rejects_malformed_xml(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ArenaError):
        parse_arena_sitemap("<urlset><url>")
    monkeypatch.setattr("opencode_monitor.arena.fetch_text", lambda url, **_: "<urlset><url>")
    with pytest.raises(ArenaError):
        fetch_arena_sitemap(url="https://arena.ai/sitemap-models.xml")


def test_sitemap_fetch_error_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(url: str, **_: object) -> str:
        raise FetchError(url, 503, "server error")

    monkeypatch.setattr("opencode_monitor.arena.fetch_text", fail)
    with pytest.raises(FetchError):
        fetch_arena_sitemap(url="https://arena.ai/sitemap-models.xml")


def test_slug_normalisation_and_matching_rules() -> None:
    assert arena_slug("Claude Opus 5.5 (Max)") == "claude-opus-5.5-max"
    assert normalise_arena_name("GPT-6.3 Astra (Max)") == "gpt 6 3 astra"

    models = [
        ArenaModel("Alpha (Max)", 200.0),
        ArenaModel("Alpha", 100.0),
        ArenaModel("Beta", 120.0),
        ArenaModel("Gamma (Max)", 130.0),
        ArenaModel("Gamma (High)", 140.0),
        ArenaModel("DeepSeek-V4.1-Flash-20261214 (Max)", 1709.0),
        ArenaModel("DeepSeek-V4.1-Flash-20261017 (Max)", 1656.0),
        ArenaModel("Delta 1", 110.0),
        ArenaModel("Step 5", 150.0),
    ]
    index = ArenaIndex(models, [])
    # Unqualified row wins over a higher-rated qualified variant.
    assert index.match(_entry(name="Alpha")).rating == 100.0  # type: ignore[union-attr]
    # Local ID suffix stripping.
    assert index.match(_entry(id="beta-free", name="Unrelated")).rating == 120.0  # type: ignore[union-attr]
    assert index.match(_entry(id="gamma-contributor", name="Gamma")).rating == 140.0  # type: ignore[union-attr]
    # Canonical model id model part.
    canonical_entry = _entry(
        id="canonical-no-match",
        name="Unrelated",
        canonical_model_id="vendor/delta-1",
    )
    assert index.match(canonical_entry).rating == 110.0  # type: ignore[union-attr]
    # Build-date suffix rule picks the entry whose date ends with the version.
    dated = index.match(
        _entry(
            name="DeepSeek V4.1 Flash 1017",
            id="deepseek-v4.1-flash",
            canonical_model_id="deepseek/deepseek-v4.1-flash-1017",
        )
    )
    assert dated is not None and dated.rating == 1656.0
    # All qualified variants tie-break by highest rating.
    assert index.match(_entry(id="gamma-other", name="Gamma")).rating == 140.0  # type: ignore[union-attr]
    # No preview/variant alias guessing.
    assert index.match(_entry(id="preview-no-match", name="Step 5 Preview")) is None
    assert index.match(_entry(id="unknown-no-match", name="Unknown")) is None


def test_sitemap_url_join_unique_ambiguous_and_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "opencode_monitor.arena.fetch_text",
        lambda url, **_: SITEMAP_FIXTURE.read_text(encoding="utf-8"),
    )
    urls = fetch_arena_sitemap(url="https://arena.ai/sitemap-models.xml")
    index = ArenaIndex([ArenaModel("Kimi K3", 1.0), ArenaModel("GLM-5.3", 2.0)], urls)
    assert (
        index.url_for(index.models[0])
        == "https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"
    )
    assert index.url_for(index.models[1]) == ARENA_LEADERBOARD_URL
    missing = ArenaModel("GPT-6 Luna", 3.0)
    assert index.url_for(missing) == ARENA_LEADERBOARD_URL


def test_collapse_guard_warns_on_more_than_half_drop() -> None:
    snapshot = _snapshot(
        _entry(key="a", id="a", name="Alpha", arena_rating=1.0),
        _entry(key="b", id="b", name="Beta", arena_rating=2.0),
        _entry(key="c", id="c", name="Gamma", arena_rating=3.0),
    )
    warning = arena_score_collapse(snapshot, [ArenaModel("Alpha", 1.0)])
    assert warning is not None and "down from 3" in warning
    assert (
        arena_score_collapse(
            snapshot,
            [ArenaModel("Alpha", 1.0), ArenaModel("Beta", 2.0)],
        )
        is None
    )


def test_enrich_sets_fields_and_checked_date_without_a_change_on_recheck(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "opencode_monitor.arena.fetch_text",
        lambda url, **_: SITEMAP_FIXTURE.read_text(encoding="utf-8"),
    )
    urls = fetch_arena_sitemap(url="https://arena.ai/sitemap-models.xml")
    entry = _entry(name="Kimi K3", id="kimi-k3")
    snapshot = _snapshot(entry)
    models = [ArenaModel("Kimi K3", 1550.6)]

    assert enrich_arena_snapshot(snapshot, models, urls, "2026-12-20") is True
    assert entry["arena_rating"] == 1550.6
    assert entry["arena_url"] == "https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"
    assert entry["arena_checked"] == "2026-12-20"

    assert enrich_arena_snapshot(snapshot, models, urls, "2026-12-21") is False
    assert entry["arena_checked"] == "2026-12-20"

    assert (
        enrich_arena_snapshot(
            snapshot,
            [ArenaModel("Kimi K3", 1560.0)],
            [],
            "2026-12-22",
        )
        is True
    )
    assert entry["arena_rating"] == 1560.0
    assert entry["arena_url"] == ARENA_LEADERBOARD_URL
    assert entry["arena_checked"] == "2026-12-22"


def test_enrich_clears_unmatched_values() -> None:
    entry = _entry(
        arena_rating=1500.0,
        arena_url="https://arena.ai/leaderboard/code/webdev/models/alpha-abcd",
        arena_checked="2026-12-19",
    )
    snapshot = _snapshot(entry)
    assert enrich_arena_snapshot(snapshot, [ArenaModel("Other", 1.0)], [], "2026-12-20") is True
    assert entry["arena_rating"] is None
    assert entry["arena_url"] is None
    assert entry["arena_checked"] == "2026-12-20"
