"""Builder and CLI tests: Atom feed, HTML page, JSON export, and run flow."""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from opencode_monitor.arena import ArenaError, ArenaModel
from opencode_monitor.atom_builder import ATOM_NS, build_feed, entry_id, format_diff_title
from opencode_monitor.cli import _history_entry, main
from opencode_monitor.config import Settings
from opencode_monitor.epoch_eci import EpochECIError, EpochModel
from opencode_monitor.html_builder import (
    _PAGESPEED_URL,
    FONT_DIR,
    FONT_FILES,
    build_page,
)
from opencode_monitor.models import DiffResult, HistoryEntry, ModelEntry, Snapshot
from opencode_monitor.pydantic_ai_registry import PydanticAIError, PydanticAIModel

FIXTURES = Path(__file__).parent / "fixtures"
ATOM = f"{{{ATOM_NS}}}"

JSON_FIXTURE = str(FIXTURES / "models.dev.json")
HTML_FIXTURE = str(FIXTURES / "console-go.html")


@pytest.fixture(autouse=True)
def _no_link_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep CLI tests offline: link checks miss and the registry cannot be reached."""
    monkeypatch.setattr("opencode_monitor.cli.url_exists", lambda url, **_: False)

    def offline(**_: object) -> list[PydanticAIModel]:
        raise PydanticAIError("offline")

    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", offline)

    def arena_offline(**_: object) -> list[ArenaModel]:
        raise ArenaError("offline")

    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_models", arena_offline)
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", arena_offline)

    def epoch_offline(**_: object) -> list[EpochModel]:
        raise EpochECIError("offline")

    monkeypatch.setattr("opencode_monitor.cli.fetch_epoch_models", epoch_offline)


def _settings(tmp_path: Path) -> Settings:
    return Settings.from_env(
        {
            "DATA_DIR": str(tmp_path / "data"),
            "PUBLIC_DIR": str(tmp_path / "public"),
            "PUBLIC_BASE_URL": "https://owner.github.io/opencode-deals-monitor",
        }
    )


def _entry(**overrides) -> ModelEntry:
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
        badges=["New"],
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
    base.update(overrides)  # type: ignore[union-attr]
    return base


def _snapshot(**models: ModelEntry) -> Snapshot:
    return Snapshot(
        updated_at="2026-11-23T08:23:00Z",
        console_html_verified_at="2026-11-23T08:23:00Z",
        console_html_degraded=False,
        models=dict(sorted(models.items())),
    )


def _history(**overrides) -> HistoryEntry:
    base = HistoryEntry(
        id="urn:opencode-deals:2026-11-23:abc123",
        timestamp="2026-11-23T08:23:00Z",
        title="1 model started",
        added=["alpha"],
        changed=[],
        removed=[],
        degraded=False,
        note="",
        names={},
    )
    base.update(overrides)  # type: ignore[union-attr]
    return base


# --- Atom feed -----------------------------------------------------------


def test_feed_is_valid_atom() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp"))
    feed_xml = build_feed([_history()], settings)
    root = ET.fromstring(feed_xml)
    assert root.tag == f"{ATOM}feed"
    assert root.findtext(f"{ATOM}title") == "OpenCode Go Deals Monitor"
    assert root.findtext(f"{ATOM}id") == settings.public_base_url
    assert root.findtext(f"{ATOM}author/{ATOM}name") == "OpenCode Go Deals Monitor"
    assert root.find(f"{ATOM}link[@rel='self']") is not None
    assert root.find(f"{ATOM}link[@rel='alternate']") is not None
    assert root.findtext(f"{ATOM}icon") == f"{settings.public_base_url}/icon.png"
    entry = root.find(f"{ATOM}entry")
    assert entry is not None
    assert entry.findtext(f"{ATOM}id") == "urn:opencode-deals:2026-11-23:abc123"
    assert entry.findtext(f"{ATOM}updated") == "2026-11-23T08:23:00Z"
    feed_link = entry.find(f"{ATOM}link[@rel='alternate']")
    assert feed_link is not None
    assert feed_link.get("href", "").endswith("/#chg-2026-11-23-abc123")
    content = entry.find(f"{ATOM}content")
    assert content is not None
    assert content.get("type") == "html"
    assert "Starting" in (content.text or "")


def test_estimated_request_change_is_readable_in_feed_and_page() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-request-change"))
    history = [
        _history(
            title="1 model changed",
            added=[],
            changed=[
                {
                    "key": "alpha",
                    "field": "go_estimated_requests_per_5h",
                    "old": "600",
                    "new": "900",
                },
                {
                    "key": "alpha",
                    "field": "go_plus_estimated_requests_per_5h",
                    "old": "1,200",
                    "new": "1,000",
                },
            ],
            names={"alpha": "Alpha"},
        )
    ]
    root = ET.fromstring(build_feed(history, settings))
    content = root.find(f"{ATOM}entry/{ATOM}content")
    assert content is not None
    assert "Go estimated requests / 5 hr from 600 to 900" in (content.text or "")
    assert "Go Plus estimated requests / 5 hr from 1,200 to 1,000" in (content.text or "")

    soup = BeautifulSoup(build_page(_snapshot(alpha=_entry()), history, settings), "html.parser")
    text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "Go estimated requests / 5 hr from 600 to 900" in text
    assert "Go Plus estimated requests / 5 hr from 1,200 to 1,000" in text


def test_started_model_shows_stored_starting_values_in_feed_and_page() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-starting-stored"))
    history = [
        _history(
            added=["alpha"],
            names={"alpha": "Alpha"},
            starting_values={
                "alpha": {
                    "go_allowance": "$99",
                    "go_plus_allowance": "$198",
                    "go_estimated_requests_per_5h": "900",
                    "go_plus_estimated_requests_per_5h": "1,800",
                    "input_cost_per_m": 1.5,
                    "output_cost_per_m": 2.5,
                    "is_free": False,
                    "is_deprecated": False,
                    "badges": ["New"],
                }
            },
        )
    ]
    # Stored values win over the snapshot's current values ($60 here).
    root = ET.fromstring(build_feed(history, settings))
    content = root.find(f"{ATOM}entry/{ATOM}content")
    assert content is not None
    assert "Go allowance: $99" in (content.text or "")
    assert "Badges: New" in (content.text or "")

    soup = BeautifulSoup(build_page(_snapshot(alpha=_entry()), history, settings), "html.parser")
    text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "Go allowance: $99" in text
    assert "Go Plus allowance: $198" in text
    assert "Go estimated requests / 5 hr: 900" in text
    assert "Go Plus estimated requests / 5 hr: 1,800" in text
    assert "Input price: $1.50/M" in text
    assert "Output price: $2.50/M" in text
    assert "Free tier: no" in text
    assert "Deprecated: no" in text
    assert "False" not in text
    assert "Deprecated: no" in (content.text or "")


def test_started_model_falls_back_to_current_values() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-starting-fallback"))
    history = [_history(added=["alpha"], names={"alpha": "Alpha"})]
    alpha = _entry()
    soup = BeautifulSoup(build_page(_snapshot(alpha=alpha), history, settings), "html.parser")
    text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "Go allowance: $60" in text

    root = ET.fromstring(build_feed(history, settings, {"alpha": alpha}))
    content = root.find(f"{ATOM}entry/{ATOM}content")
    assert content is not None
    assert "Go allowance: $60" in (content.text or "")

    # No stored values and the model is no longer tracked: name only.
    soup = BeautifulSoup(build_page(_snapshot(), history, settings), "html.parser")
    text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "Alpha" in text
    assert "Go allowance: $60" not in text


def test_history_entry_stores_starting_values_for_started_models() -> None:
    entry = _history_entry(
        _snapshot(alpha=_entry()),
        DiffResult(added=["alpha"]),
        "2026-11-23T08:23:00Z",
        first_run=False,
        names={"alpha": "Alpha"},
    )
    starting = entry["starting_values"]["alpha"]
    assert starting["go_allowance"] == "$60"
    assert starting["go_plus_allowance"] == "$120"
    assert starting["badges"] == ["New"]
    assert "name" not in starting
    assert "canonical_model_id" not in starting


def test_degraded_feed_note_names_refresh_failure() -> None:
    settings = _settings(Path("/tmp/opencode/test-feed-degraded"))
    root = ET.fromstring(build_feed([_history(degraded=True)], settings))
    content = root.find(f"{ATOM}entry/{ATOM}content")
    assert content is not None
    assert "Could not refresh Go and Go Plus allowances, or Estimated requests." in (
        content.text or ""
    )


def test_feed_limits_entries_to_history_limit() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp2"))
    settings = Settings(
        models_api_url=settings.models_api_url,
        pydantic_ai_api_url=settings.pydantic_ai_api_url,
        epoch_eci_csv_url=settings.epoch_eci_csv_url,
        arena_dataset_tree_url=settings.arena_dataset_tree_url,
        arena_dataset_resolve_url=settings.arena_dataset_resolve_url,
        arena_sitemap_url=settings.arena_sitemap_url,
        console_go_url=settings.console_go_url,
        public_base_url=settings.public_base_url,
        feed_title=settings.feed_title,
        history_limit=3,
        data_dir=settings.data_dir,
        public_dir=settings.public_dir,
    )
    entries = [
        _history(id=f"urn:{i}", timestamp=f"2026-11-2{i % 10}T08:23:00Z", title=f"e{i}")
        for i in range(10)
    ]
    root = ET.fromstring(build_feed(entries, settings))
    assert len(root.findall(f"{ATOM}entry")) == 3


def test_entry_id_deterministic_per_day_and_content() -> None:
    a = entry_id("2026-11-23T08:23:00Z", ["x"], [], [])
    b = entry_id("2026-11-23T19:00:00Z", ["x"], [], [])
    c = entry_id("2026-11-23T08:23:00Z", ["y"], [], [])
    assert a == b
    assert a != c


def test_format_diff_title_pluralises_started_and_ended() -> None:
    assert format_diff_title(1, 1, 1) == "1 model started, 1 change, 1 model ended"
    assert format_diff_title(2, 3, 4) == "2 models started, 3 changes, 4 models ended"
    assert format_diff_title(0, 0, 0) == "No changes"


def test_saved_history_titles_have_valid_pluralisation() -> None:
    import re

    history_path = Path(__file__).resolve().parents[1] / "data" / "history.json"
    if not history_path.exists():
        pytest.skip("data/history.json not present")
    entries = json.loads(history_path.read_text(encoding="utf-8"))
    for entry in entries:
        title = entry.get("title", "")
        assert not re.search(r"\b\d+ model (?:started|ended)s\b", title), title


def test_saved_state_has_all_tracked_fields() -> None:
    from opencode_monitor.differ import TRACKED_FIELDS

    state_path = Path(__file__).resolve().parents[1] / "data" / "state.json"
    if not state_path.exists():
        pytest.skip("data/state.json not present")
    snapshot = json.loads(state_path.read_text(encoding="utf-8"))
    assert snapshot["updated_at"]
    assert isinstance(snapshot["console_html_degraded"], bool)
    models = snapshot["models"]
    assert models

    missing = [
        (key, field_name)
        for key, entry in models.items()
        for field_name in TRACKED_FIELDS
        if field_name not in entry
    ]
    assert missing == []


def test_feed_content_escapes_model_names() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp3"))
    evil = _history(added=["<script>&boom"])
    feed_xml = build_feed([evil], settings)
    assert "<script>" not in feed_xml
    root = ET.fromstring(feed_xml)
    content = root.find(f"{ATOM}entry/{ATOM}content")
    assert content is not None
    # The content is HTML embedded in XML: parsed once it must hold the
    # html-escaped text, so a reader renders it as inert text.
    assert "&lt;script&gt;&amp;boom" in (content.text or "")


# --- HTML page -----------------------------------------------------------


def test_page_structure_and_accessibility() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp4"))
    page = build_page(_snapshot(alpha=_entry()), [_history()], settings)
    assert '<link rel="alternate" type="application/atom+xml"' in page
    assert (
        '<a href="feed.xml"><span\n'
        'class="linkIcon linkIcon--feed" aria-hidden="true"></span>Subscribe</a>'
    ) in page
    assert "Atom feed</a>" not in page
    assert "__ICON_FEED__" not in page
    assert '<a class="skipLink" href="#main-content">Skip to main content</a>' in page
    assert '<main id="main-content" class="page-main">' in page
    assert 'role="status"' not in page  # not degraded
    assert '<caption class="modelTable-caption">' in page
    assert 'aria-sort="none"' not in page
    assert 'scope="col" aria-sort="descending"' in page
    assert '<th class="modelTable-headCell" scope="col">Links</th>' in page
    assert '<th class="modelTable-cell modelTable-cell--first" scope="row">' in page
    assert ">Alpha</a></th>" in page
    assert '<time datetime="2026-11-23T08:23:00Z">' in page
    assert 'tabindex="0" role="region"' in page
    assert "Last updated" in page
    assert "OpenCode&nbsp;Go Deals Monitor" in page
    assert "OpenCode&nbsp;Go console" in page
    # MaintainableCSS layers and tokens, monospace design.
    assert "@layer reset, tokens, base, layout, components;" in page
    assert "--color-text-muted" in page
    assert "prefers-color-scheme: dark" in page
    assert "--font-mono" in page
    assert "tabular-nums" in page
    assert "all: unset" not in page


def test_self_hosted_font_faces_and_metric_matched_fallback() -> None:
    page = build_page(_snapshot(alpha=_entry()), [], _settings(Path("/tmp/opencode/test-fonts")))
    assert page.count("@font-face") == 3
    assert 'font-family: "Iosevka Charon Mono Subset"' in page
    assert "font-display: swap" in page
    assert 'src: url("fonts/IosevkaCharonMono-Regular-subset.woff2") format("woff2")' in page
    assert "size-adjust: 83.3333%" in page
    assert "ascent-override: 121.8%" in page
    assert "descent-override: 31.8%" in page
    assert "line-gap-override: 0%" in page
    assert 'rel="preload"' not in page
    assert "font-src 'self'" in page
    # The page deploys under a repository subpath, so font URLs must be relative.
    assert 'url("/fonts/' not in page


def test_vendored_font_faces_are_pinned_and_within_budget() -> None:
    digests = {
        "IosevkaCharonMono-Regular-subset.woff2": (
            "976c67b94bd914e8094c93a52cad5a4c072d0adf110ea3784bec215662730e35"
        ),
        "IosevkaCharonMono-Bold-subset.woff2": (
            "b0b209873ff2f9060f28c9c148aee7f20efc603de218cef9e45b42e7a83217f0"
        ),
    }
    for name, digest in digests.items():
        path = FONT_DIR / name
        assert path.stat().st_size <= 32 * 1024
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest

    licence = FONT_DIR / "OFL.txt"
    assert (
        hashlib.sha256(licence.read_bytes()).hexdigest()
        == "b2aef7a8ad51392460dab003ae1ea352b7a46bf1ec732ca5fea723b69ce1d8aa"
    )


def test_site_favicon_is_embedded_svg() -> None:
    import base64

    from bs4 import BeautifulSoup

    page = build_page(_snapshot(alpha=_entry()), [], _settings(Path("/tmp/opencode/test-favicon")))
    link = BeautifulSoup(page, "html.parser").select_one('link[rel="icon"]')
    assert link is not None
    assert link["type"] == "image/svg+xml"
    href = link["href"]
    assert href.startswith("data:image/svg+xml;base64,")
    svg = base64.b64decode(href.split(",", 1)[1], validate=True)
    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.get("viewBox") == "0 0 64 64"


def test_page_head_includes_seo_and_social_metadata() -> None:
    from bs4 import BeautifulSoup

    settings = Settings.from_env(
        {
            "PUBLIC_BASE_URL": "https://owner.github.io/opencode-deals-monitor/",
            "FEED_TITLE": "OpenCode & Go Deals",
        }
    )
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")

    expected_url = "https://owner.github.io/opencode-deals-monitor/"
    expected_desc = (
        "Daily monitor of OpenCode Go monthly allowances, Estimated requests, "
        "promotional badges, free models, pricing changes and Pydantic AI registry scores, "
        "with an Atom feed and JSON snapshot."
    )

    canonical = soup.select_one('link[rel="canonical"]')
    assert canonical is not None
    assert canonical["href"] == expected_url

    desc = soup.select_one('meta[name="description"]')
    assert desc is not None
    assert desc["content"] == expected_desc

    og = {tag["property"]: tag["content"] for tag in soup.select("meta[property^='og:']")}
    assert og == {
        "og:type": "website",
        "og:title": "OpenCode & Go Deals",
        "og:description": expected_desc,
        "og:url": expected_url,
        "og:image": f"{expected_url}icon.png",
    }

    twitter = soup.select_one('meta[name="twitter:card"]')
    assert twitter is not None
    assert twitter["content"] == "summary"


def test_page_head_includes_hashed_csp() -> None:
    import base64
    import hashlib

    from bs4 import BeautifulSoup

    page = build_page(_snapshot(alpha=_entry()), [], _settings(Path("/tmp/opencode/test-csp")))
    soup = BeautifulSoup(page, "html.parser")
    head = soup.head
    assert head is not None

    csp_meta = head.select_one('meta[http-equiv="Content-Security-Policy"]')
    head_script = head.select_one("script")
    style_tag = head.select_one("style")
    script_tag = soup.select_one("body script")
    assert csp_meta is not None
    assert head_script is not None and head_script.string is not None
    assert style_tag is not None and style_tag.string is not None
    assert script_tag is not None and script_tag.string is not None

    head_tags = [tag for tag in head.contents if getattr(tag, "name", None)]
    assert head_tags.index(csp_meta) < head_tags.index(head_script) < head_tags.index(style_tag)

    def _sha256_b64(text: str) -> str:
        return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")

    directives = [part.strip() for part in str(csp_meta["content"]).split(";") if part.strip()]
    assert directives == [
        "default-src 'none'",
        (
            f"script-src 'sha256-{_sha256_b64(head_script.string)}' "
            f"'sha256-{_sha256_b64(script_tag.string)}'"
        ),
        f"style-src 'sha256-{_sha256_b64(style_tag.string)}'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
    ]


def test_tables_are_collapsible_and_closed() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp9"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    assert page.count("<details") == 5  # recent changes, new, free, limited time, all models
    assert page.count("<summary") == 5
    assert "<details open" not in page  # collapsed by default
    assert '<details class="disclosure">' in page
    assert '<summary class="disclosure-toggle">' in page
    assert "overflow: clip;" in page
    assert "border-collapse: separate;" in page
    assert "max-height: 75dvh;" in page
    assert "overflow: auto;" in page
    assert "modelTable-headCell--first" in page
    assert '<h2 class="disclosure-title" id="new-heading">New models</h2>' in page
    assert '<h2 class="disclosure-title" id="free-heading">Free models</h2>' in page
    assert '<h2 class="disclosure-title" id="limited-heading">Limited time</h2>' in page
    assert '<h2 class="disclosure-title" id="all-models-heading">All tracked models</h2>' in page
    assert '<h2 class="disclosure-title" id="changes-heading">Recent changes</h2>' in page
    assert page.index('id="changes-heading"') < page.index('id="new-heading"')


def test_row_colour_key_appears_above_tables() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-row-key"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    main_el = soup.find("main")
    assert main_el is not None
    controls = main_el.select_one("div.tableControls")
    assert controls is not None
    key = controls.select_one(".rowKey")
    assert key is not None
    assert key.get("aria-label") == "Table key"
    groups = {
        group.select_one(".rowKey-heading").get_text(): [
            li.get_text() for li in group.select(".rowKey-item")
        ]
        for group in key.select(".rowKey-group")
    }
    assert groups == {
        "Go allowance": ["Unlimited", "$100+", "$50+", "$20+", "Under $20"],
        "Last 7 days": ["New", "Changed"],
        "Estimated requests": ["Go", "Go Plus"],
        "Trend": ["▲Better deal", "▼Worse deal"],
    }
    assert ".rowKey-group--allowance { grid-column: 1 / -1; grid-row: 2; }" in page
    assert ".rowKey-group--requests { grid-column: 1; grid-row: 1; }" in page
    assert ".rowKey-group--trend { grid-column: 1; grid-row: 3; }" in page
    swatches = [
        cls
        for span in key.select(".rowKey-swatch")
        for cls in span.get("class", [])
        if cls.startswith("rowKey-swatch--")
    ]
    assert swatches == [
        "rowKey-swatch--tier1",
        "rowKey-swatch--tier2",
        "rowKey-swatch--tier3",
        "rowKey-swatch--tier4",
        "rowKey-swatch--tier5",
        "rowKey-swatch--new",
        "rowKey-swatch--changed",
        "rowKey-swatch--requestGo",
        "rowKey-swatch--requestGoPlus",
    ]
    filter_label = controls.select_one("label.goFilter")
    assert filter_label is not None
    assert filter_label.get_text(strip=True) == "Show models not in Go"
    checkbox = filter_label.select_one("input.goFilter-input")
    assert checkbox is not None
    assert checkbox.get("type") == "checkbox"
    assert not checkbox.has_attr("checked")
    assert (
        "main:has(.goFilter-input:not(:checked)) .modelTable-row-isNotInGo { display: none; }"
    ) in page
    assert "grid-template-columns: auto auto;" in page
    assert "justify-content: start;" in page
    assert "row.hidden" not in page
    assert "sessionStorage" in page
    assert "scrollRestoration" in page
    assert "pageshow" in page
    assert "location.hash" in page
    assert "position: sticky;" in page
    assert ":where(h1) { font-size: 1.625rem; line-height: 1.18; text-wrap: balance; }" in page
    assert ":where(p) { text-wrap: pretty; }" in page
    children = [child.name for child in main_el.find_all(recursive=False)]
    assert children.index("div") < children.index("details")


def test_sortable_columns_and_non_sortable_links() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp10"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    tables = soup.find_all("table")
    assert tables, "page should render tables"
    descending_first = {
        "trend",
        "arena-rating",
        "epoch-eci",
        "pydantic-ai-score",
        "estimated-requests",
        "go-monthly",
        "go-plus-monthly",
        "active-since",
        "context",
        "output-cap",
        "first-seen",
        "last-changed",
    }
    for table in tables:
        headers = table.thead.find_all("th")
        assert headers
        sort_ids = []
        for th in headers:
            assert th.find("button") is None, "plain th ships without dead buttons for no-JS"
            if th.get_text() == "Links":
                assert th.get("data-sort-id") is None
                assert th.get("data-sort-type") is None
                assert th.get("aria-sort") is None
                continue
            assert th.get("data-sort-type") in {"text", "num"}
            sort_id = th.get("data-sort-id")
            assert isinstance(sort_id, str) and sort_id
            sort_ids.append(sort_id)
            expected_default = "descending" if sort_id in descending_first else None
            assert th.get("data-sort-default") == expected_default
        assert len(sort_ids) == len(set(sort_ids))


def test_new_free_and_limited_time_tables() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp11"))
    snapshot = _snapshot(
        alpha=_entry(badges=["New"]),  # new only
        beta=_entry(key="beta", id="beta", name="Beta", is_free=True, badges=[]),  # free only
        gamma=_entry(
            key="gamma",
            id="gamma",
            name="Gamma",
            is_free=True,
            badges=["New", "Limited time"],
            go_allowance="$120",
        ),
        delta=_entry(
            key="delta",
            id="delta",
            name="Delta",
            badges=["Limited regions"],
            go_allowance="$60",
        ),
        epsilon=_entry(
            key="epsilon",
            id="epsilon",
            name="Epsilon",
            badges=["Limited time"],
            go_allowance="$30",
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    news = soup.select_one("#new-heading").find_parent("details")
    frees = soup.select_one("#free-heading").find_parent("details")
    limited = soup.select_one("#limited-heading").find_parent("details")
    new_names = [th.get_text() for th in news.select(".modelTable tbody th")]
    free_names = [th.get_text() for th in frees.select(".modelTable tbody th")]
    limited_names = [th.get_text() for th in limited.select(".modelTable tbody th")]
    # Deal tables default to the most generous Go allowance first.
    assert new_names == ["Gamma", "Alpha"]
    assert free_names == ["Gamma", "Beta"]
    assert limited_names == ["Gamma", "Epsilon"]


def test_models_table_has_last_changed_column() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp12"))
    page = build_page(_snapshot(alpha=_entry(last_changed="2026-11-20")), [], settings)
    assert "Last changed" in page
    assert '<time datetime="2026-11-20">2026-11-20</time>' in page


def test_sort_values_are_machine_readable() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp13"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    row = soup.select_one('[aria-labelledby="all-models-heading"] .modelTable tbody tr')
    cells = row.find_all("td")
    # Column order matches the deal tables, then the models-only columns.
    assert cells[0]["data-value"] == ""  # trend: no recorded change
    assert cells[1].select_one(".linksCell") is not None  # links: no sort value
    assert cells[2]["data-value"] == "-Infinity"  # Arena: no rating
    assert cells[3]["data-value"] == "-Infinity"  # Epoch ECI: no score
    assert cells[4]["data-value"] == "-Infinity"  # Pydantic AI: no score
    assert cells[5]["data-value"] == "600"  # Estimated requests: Go estimate
    assert cells[6]["data-value"] == "60"  # Go monthly: $60
    assert cells[7]["data-value"] == "120"  # Go Plus monthly: $120
    assert cells[8]["data-value"] == "New"  # badges sort as text
    assert cells[9]["data-value"] == "1.0"  # In $/M
    assert cells[10]["data-value"] == "2.0"  # Out $/M
    assert cells[11].get("data-value") is None  # ID: plain text
    assert cells[12].get("data-value") is None  # providers: matches cell text
    assert cells[13]["data-value"] == "1000"  # context
    assert cells[14]["data-value"] == "100"  # output cap
    assert cells[15].get("data-value") is None  # first seen: matches cell text
    assert cells[16].get("data-value") is None  # last changed: matches cell text
    # Single badge skips the flex wrapper span; missing text fields keep empty sort keys.
    assert cells[8].select_one(".badges") is None
    assert cells[8].select_one(".badges-item").get_text() == "New"

    bare = build_page(
        _snapshot(
            bare=_entry(
                key="bare",
                id="bare",
                name="Bare",
                badges=["New", "Free"],
                providers=[],
                last_changed=None,
                allowance_since=None,
            )
        ),
        [],
        settings,
    )
    bare_soup = BeautifulSoup(bare, "html.parser")
    bare_cells = bare_soup.select_one(
        '[aria-labelledby="all-models-heading"] .modelTable tbody tr'
    ).find_all("td")
    assert bare_cells[8].select_one(".badges") is not None
    assert bare_cells[12]["data-value"] == ""
    assert bare_cells[16]["data-value"] == ""
    new_cells = bare_soup.select_one(
        '[aria-labelledby="new-heading"] .modelTable tbody tr'
    ).find_all("td")
    assert new_cells[11]["data-value"] == ""


def test_estimated_requests_request_bar_pair_markup() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-request-bars"))
    snapshot = _snapshot(
        top=_entry(
            key="top",
            id="top",
            name="Top",
            go_estimated_requests_per_5h="9,800",
            go_plus_estimated_requests_per_5h="12,000",
        ),
        unlimited=_entry(
            key="unlimited",
            id="unlimited",
            name="Unlimited",
            go_estimated_requests_per_5h="∞",
            go_plus_estimated_requests_per_5h="200",
        ),
        zero=_entry(
            key="zero",
            id="zero",
            name="Zero",
            go_estimated_requests_per_5h="0",
            go_plus_estimated_requests_per_5h=None,
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    tables = soup.find_all("table")
    assert tables
    for table in tables:
        headers = [th.get_text() for th in table.thead.find_all("th")]
        assert headers.count("Est. req. / 5 hr") == 1
        assert "Go monthly" in headers
        assert "Go Plus monthly" in headers
        caption = table.caption.get_text()
        assert "Bars for Estimated requests share one logarithmic scale; " in caption
        assert "printed figures are exact." in caption
        assert table.get("style") == "--request-min: 200; --request-max: 12000"

    rows = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] tbody th')
    }
    request_header = next(
        th for th in tables[-1].thead.find_all("th") if th.get_text() == "Est. req. / 5 hr"
    )
    assert request_header["aria-label"] == "Estimated requests per five hours"
    request_index = [th.get_text() for th in tables[-1].thead.find_all("th")].index(
        "Est. req. / 5 hr"
    )
    top_cell = rows["Top"].find_all(["td", "th"])[request_index]
    assert top_cell["data-value"] == "9800"
    assert top_cell["data-tie-value"] == "12000"
    plans = top_cell.select(".requestBars-plan")
    assert len(plans) == 2
    assert plans[0].select_one(".requestBars-track")["aria-hidden"] == "true"
    assert plans[0].select_one(".requestBars-fill").get("style") == "--request-value: 9800"
    assert plans[1].select_one(".requestBars-fill").get("style") == "--request-value: 12000"
    assert plans[0].select_one(".requestBars-value").get_text(" ", strip=True) == "Go: 9,800"
    assert plans[1].select_one(".requestBars-value").get_text(" ", strip=True) == "Go Plus: 12,000"

    unlimited_plans = (
        rows["Unlimited"].find_all(["td", "th"])[request_index].select(".requestBars-plan")
    )
    assert "requestBars-fill--unlimited" in unlimited_plans[0].select_one(".requestBars-fill").get(
        "class", []
    )
    assert unlimited_plans[0].select_one(".requestBars-fill").get("style") is None

    zero_plans = rows["Zero"].find_all(["td", "th"])[request_index].select(".requestBars-plan")
    assert zero_plans[0].select_one(".requestBars-fill") is None
    assert zero_plans[0].select_one(".requestBars-track") is not None
    assert zero_plans[1].select_one(".requestBars-track") is None
    assert zero_plans[1].select_one(".requestBars-value").get_text(" ", strip=True) == "Go Plus: —"


def test_all_models_columns_match_deal_table_order() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp14"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    deal_headers = soup.select('[aria-labelledby="new-heading"] .modelTable thead th')
    model_headers = soup.select('[aria-labelledby="all-models-heading"] .modelTable thead th')
    deals_head = [th.get_text() for th in deal_headers]
    models_head = [th.get_text() for th in model_headers]
    # The shared columns keep the same relative order and stable sort IDs.
    shared = [
        "Model",
        "Trend",
        "Links",
        "Arena",
        "Epoch ECI",
        "Pydantic AI",
        "Est. req. / 5 hr",
        "Go monthly",
        "Go Plus monthly",
        "Badges",
        "In $/M",
        "Out $/M",
    ]
    shared_ids = [
        "model",
        "trend",
        None,
        "arena-rating",
        "epoch-eci",
        "pydantic-ai-score",
        "estimated-requests",
        "go-monthly",
        "go-plus-monthly",
        "badges",
        "input-cost",
        "output-cost",
    ]
    assert models_head[: len(shared)] == shared
    assert deals_head[: len(shared)] == shared
    assert [th.get("data-sort-id") for th in model_headers[: len(shared)]] == shared_ids
    assert [th.get("data-sort-id") for th in deal_headers[: len(shared)]] == shared_ids


def test_pydantic_ai_score_cell_links_and_sorts_numerically() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp16"))
    page = build_page(
        _snapshot(
            alpha=_entry(
                pydantic_ai_score=84.6,
                pydantic_ai_combined_score=89.3,
                pydantic_ai_url="https://pydantic.dev/models/list/alpha/",
                pydantic_ai_checked="2026-12-08",
            )
        ),
        [],
        settings,
    )
    soup = BeautifulSoup(page, "html.parser")
    header = next(
        th
        for th in soup.select('[aria-labelledby="new-heading"] thead th')
        if th.get_text() == "Pydantic AI"
    )
    assert header["data-sort-type"] == "num"
    assert header["data-sort-id"] == "pydantic-ai-score"
    assert header["aria-label"] == "Pydantic AI registry score"
    cell = soup.select_one('[aria-labelledby="new-heading"] tbody td .scoreCell').parent
    assert cell["data-value"] == "84.6"
    link = cell.select_one("a.scoreCell-link")
    assert link["href"] == "https://pydantic.dev/models/list/alpha/"
    assert link.get_text(strip=True) == "84.6"
    assert "Combined 89.3" in cell.get_text(" ", strip=True)
    style_text = "\n".join(tag.string or "" for tag in soup.select("style"))
    icon_rule = re.search(r"\.scoreCell-link::before\s*\{([^}]*)\}", style_text)
    assert icon_rule is not None
    assert 'background-image: url("data:image/png;base64,' in icon_rule.group(1)
    assert "width: 12px" in icon_rule.group(1)


def test_pydantic_ai_missing_index_still_links_and_shows_combined() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp17"))
    page = build_page(
        _snapshot(
            alpha=_entry(
                pydantic_ai_score=None,
                pydantic_ai_combined_score=70.9,
                pydantic_ai_url="https://pydantic.dev/models/list/alpha/",
                pydantic_ai_checked="2026-12-08",
            )
        ),
        [],
        settings,
    )
    soup = BeautifulSoup(page, "html.parser")
    cell = soup.select_one('[aria-labelledby="new-heading"] tbody td .scoreCell').parent
    assert cell["data-value"] == "-Infinity"
    link = cell.select_one("a.scoreCell-link")
    assert link["href"] == "https://pydantic.dev/models/list/alpha/"
    assert link.get_text(strip=True) == "—"
    assert "Combined 70.9" in cell.get_text(" ", strip=True)


def test_arena_cell_rounds_and_links_per_model_or_fallback() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp-arena"))
    page = build_page(
        _snapshot(
            scored=_entry(
                key="scored",
                id="scored",
                name="Scored",
                arena_rating=1620.6,
                arena_url="https://arena.ai/leaderboard/code/webdev/models/scored-abcd",
                arena_checked="2026-12-20",
            ),
            unscored=_entry(key="unscored", id="unscored", name="Unscored"),
        ),
        [],
        settings,
    )
    soup = BeautifulSoup(page, "html.parser")
    header = next(
        th
        for th in soup.select('[aria-labelledby="new-heading"] thead th')
        if th.get_text() == "Arena"
    )
    assert header["data-sort-type"] == "num"
    assert header["data-sort-id"] == "arena-rating"
    assert header["data-sort-default"] == "descending"
    assert header["aria-label"] == "Arena score"
    rows = {
        row.select_one("th").get_text(strip=True): row
        for row in soup.select('[aria-labelledby="new-heading"] tbody tr')
    }
    scored_cell = rows["Scored"].select_one(".arenaCell-link").parent
    assert scored_cell["data-value"] == "1620.6"
    scored_link = scored_cell.select_one(".arenaCell-link")
    assert scored_link["href"] == "https://arena.ai/leaderboard/code/webdev/models/scored-abcd"
    assert scored_link.get_text(strip=True) == "1621"
    assert scored_link["target"] == "_blank"
    assert scored_link["rel"] == ["noopener", "noreferrer"]
    assert scored_link["aria-label"] == "Arena score for Scored: 1621"
    unscored_cell = rows["Unscored"].select_one(".arenaCell-link").parent
    assert unscored_cell["data-value"] == "-Infinity"
    unscored_link = unscored_cell.select_one(".arenaCell-link")
    assert unscored_link["href"] == "https://arena.ai/leaderboard/code/webdev"
    assert unscored_link.get_text(strip=True) == "—"
    assert unscored_link["aria-label"] == "Arena score for Unscored: no Arena score"


def test_arena_attribution_in_footer() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp-arena-footer"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    footer = soup.find("footer")
    assert footer is not None
    link = footer.find("a", href="https://arena.ai/leaderboard/code/webdev")
    assert link is not None
    assert link.get_text(strip=True) == "Arena.ai"
    assert "CC BY 4.0" in footer.get_text(" ", strip=True)


def test_epoch_eci_cell_formats_links_and_falls_back() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp-epoch-cell"))
    page = build_page(
        _snapshot(
            scored_url=_entry(
                key="scored_url",
                id="scored-url",
                name="Scored Url",
                epoch_eci=158.48,
                epoch_url="https://epoch.ai/models/scored-url",
                epoch_checked="2026-12-20",
            ),
            scored_fallback=_entry(
                key="scored_fallback",
                id="scored-fallback",
                name="Scored Fallback",
                epoch_eci=150.0,
            ),
            unscored_url=_entry(
                key="unscored_url",
                id="unscored-url",
                name="Unscored Url",
                epoch_url="https://epoch.ai/models/unscored-url",
                epoch_checked="2026-12-20",
            ),
            unscored_fallback=_entry(
                key="unscored_fallback",
                id="unscored-fallback",
                name="Unscored Fallback",
            ),
        ),
        [],
        settings,
    )
    soup = BeautifulSoup(page, "html.parser")
    header = next(
        th
        for th in soup.select('[aria-labelledby="new-heading"] thead th')
        if th.get_text() == "Epoch ECI"
    )
    assert header["data-sort-type"] == "num"
    assert header["data-sort-id"] == "epoch-eci"
    assert header["data-sort-default"] == "descending"
    assert header["aria-label"] == "Epoch ECI"
    rows = {
        row.select_one("th").get_text(strip=True): row
        for row in soup.select('[aria-labelledby="new-heading"] tbody tr')
    }
    scored = rows["Scored Url"].select_one(".epochEciCell-link")
    assert scored is not None
    scored_cell = scored.parent
    assert scored_cell["data-value"] == "158.48"
    assert scored["href"] == "https://epoch.ai/models/scored-url"
    assert scored.get_text(strip=True) == "158.5"
    assert scored["target"] == "_blank"
    assert scored["rel"] == ["noopener", "noreferrer"]
    assert scored["aria-label"] == "Epoch ECI for Scored Url: 158.5"
    assert rows["Scored Url"].select_one(".linksCell a[href*='epoch.ai']") is None

    fallback = rows["Scored Fallback"].select_one(".epochEciCell-link")
    assert fallback is not None
    assert fallback["href"] == "https://epoch.ai/eci"
    assert fallback.get_text(strip=True) == "150.0"
    assert fallback["aria-label"] == "Epoch ECI for Scored Fallback: 150.0"

    unscored_linked = rows["Unscored Url"].select_one(".epochEciCell-link")
    assert unscored_linked is not None
    assert unscored_linked.parent["data-value"] == "-Infinity"
    assert unscored_linked["href"] == "https://epoch.ai/models/unscored-url"
    assert unscored_linked.get_text(strip=True) == "—"
    assert unscored_linked["aria-label"] == "Epoch ECI for Unscored Url: no Epoch ECI score"

    unscored_fallback = rows["Unscored Fallback"].select_one(".epochEciCell-link")
    assert unscored_fallback is not None
    assert unscored_fallback["href"] == "https://epoch.ai/eci"
    assert unscored_fallback.get_text(strip=True) == "—"
    assert rows["Unscored Url"].select_one(".linksCell a[href*='epoch.ai']") is None


def test_epoch_ai_attribution_in_footer() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp-epoch-footer"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    footer = soup.find("footer")
    assert footer is not None
    link = footer.find("a", href="https://epoch.ai/eci")
    assert link is not None
    assert link.get_text(strip=True) == "Epoch AI"
    footer_text = " ".join(footer.get_text().split())
    assert "CC BY 4.0" in footer_text
    assert "Epoch ECI column shows Epoch ECI scores" in footer_text
    assert "Links column lists the Research search, OpenCode and Artificial Analysis" in (
        footer_text
    )


def test_all_models_default_sorted_by_go_descending() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp15"))
    snapshot = _snapshot(
        paid60=_entry(key="paid60", id="paid60", name="Paid 60", go_allowance="$60"),
        paid500=_entry(key="paid500", id="paid500", name="Paid 500", go_allowance="$500"),
        unlimited=_entry(
            key="unlimited",
            id="unlimited",
            name="Unlimited",
            is_free=True,
            go_allowance="$∞",
        ),
        noallowance=_entry(
            key="noallowance", id="noallowance", name="No allowance", go_allowance=None
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    names = [
        th.get_text()
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    ]
    assert names == ["Unlimited", "Paid 500", "Paid 60", "No allowance"]


def test_go_column_defaults_to_descending_sort() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp16"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")
    for table in soup.find_all("table"):
        headers = table.thead.find_all("th")
        for th in headers:
            expected = "descending" if th.get_text() == "Go monthly" else None
            assert th.get("aria-sort") == expected


def test_heat_tiers_are_granular() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp17"))
    snapshot = _snapshot(
        unlimited=_entry(
            key="unlimited",
            id="unlimited",
            name="Unlimited",
            is_free=True,
            go_allowance="$∞",
        ),
        top=_entry(key="top", id="top", name="Top", go_allowance="$500"),
        high=_entry(key="high", id="high", name="High", go_allowance="$100"),
        mid=_entry(key="mid", id="mid", name="Mid", go_allowance="$60"),
        low=_entry(key="low", id="low", name="Low", go_allowance="$20"),
        basic=_entry(key="basic", id="basic", name="Basic", go_allowance="$15"),
        not_in_go=_entry(key="not-in-go", id="not-in-go", name="Outside Go", go_allowance=None),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    assert "modelTable-row--tier1" in by_name["Unlimited"].get("class", [])
    assert "modelTable-row--tier2" in by_name["Top"].get("class", [])
    assert "modelTable-row--tier2" in by_name["High"].get("class", [])
    assert "modelTable-row--tier3" in by_name["Mid"].get("class", [])
    assert "modelTable-row--tier4" in by_name["Low"].get("class", [])
    assert "modelTable-row--tier5" in by_name["Basic"].get("class", [])
    assert by_name["Outside Go"].get("class", []) == ["modelTable-row"]
    assert "Top allowance" not in page  # the single hot flag is gone


def test_heat_tiers_apply_to_deal_tables_too() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp20"))
    snapshot = _snapshot(
        promo=_entry(badges=["New"], go_allowance="$500"),
        freebie=_entry(key="freebie", id="freebie", name="Freebie", is_free=True),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    promo_row = soup.select_one('[aria-labelledby="new-heading"] .modelTable tbody tr')
    free_row = soup.select_one('[aria-labelledby="free-heading"] .modelTable tbody tr')
    assert "modelTable-row--tier2" in promo_row.get("class", [])
    assert "modelTable-row--tier3" in free_row.get("class", [])  # default $60


def test_allowance_tier_thresholds() -> None:
    from opencode_monitor.html_builder import _allowance_tier

    assert _allowance_tier(_entry(go_allowance="$∞")) == 1
    assert _allowance_tier(_entry(go_allowance="$1,000")) == 2
    assert _allowance_tier(_entry(go_allowance="$100")) == 2
    assert _allowance_tier(_entry(go_allowance="$99")) == 3
    assert _allowance_tier(_entry(go_allowance="$50")) == 3
    assert _allowance_tier(_entry(go_allowance="$49")) == 4
    assert _allowance_tier(_entry(go_allowance="$20")) == 4
    assert _allowance_tier(_entry(go_allowance="$19")) == 5
    assert _allowance_tier(_entry(go_allowance="$1")) == 5
    assert _allowance_tier(_entry(go_allowance=None)) == 0


def test_new_and_recently_changed_flags() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp18"))
    snapshot = _snapshot(
        fresh=_entry(
            key="fresh",
            id="fresh",
            name="Fresh",
            first_seen="2026-11-23",
            last_changed="2026-11-23",
        ),
        updated=_entry(
            key="updated",
            id="updated",
            name="Updated",
            first_seen="2026-11-01",
            last_changed="2026-11-22",
        ),
        stale=_entry(
            key="stale",
            id="stale",
            name="Stale",
            first_seen="2026-11-01",
            last_changed="2026-11-01",
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    fresh = by_name["Fresh"]
    assert "modelTable-row-isNew" in fresh.get("class", [])
    assert "New" in fresh.get_text()
    updated = by_name["Updated"]
    assert "modelTable-row-isChanged" in updated.get("class", [])
    assert "Recently changed" in updated.get_text()
    stale = by_name["Stale"]
    assert "modelTable-row-isNew" not in (stale.get("class", []))
    assert "modelTable-row-isChanged" not in (stale.get("class", []))


def test_baseline_inventory_is_not_flagged_new() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp19"))
    # Monitoring began today: everything first seen today is baseline stock.
    history = [_history(timestamp="2026-11-23T08:23:00Z", title="Monitoring started")]
    snapshot = _snapshot(
        launchday=_entry(
            key="launchday",
            id="launchday",
            name="Launchday",
            first_seen="2026-11-23",
            last_changed="2026-11-23",
        ),
        postlaunch=_entry(
            key="postlaunch",
            id="postlaunch",
            name="Postlaunch",
            first_seen="2026-11-23",
            last_changed="2026-11-23",
        ),
    )
    page = build_page(snapshot, history, settings)
    soup = BeautifulSoup(page, "html.parser")
    assert soup.select(".modelTable-row-isNew") == []

    # Monitoring began earlier: models first seen after that date get flagged.
    history = [_history(timestamp="2026-11-20T08:23:00Z", title="Monitoring started")]
    page = build_page(snapshot, history, settings)
    soup = BeautifulSoup(page, "html.parser")
    flagged = [th.get_text() for th in soup.select(".modelTable-row-isNew th")]
    assert flagged == ["Launchday", "Postlaunch"]


def test_plan_sort_values_handle_edge_cases() -> None:
    from opencode_monitor.html_builder import _plan_sort_value

    assert _plan_sort_value("$1,000") == "1000"
    assert _plan_sort_value("$∞") == "Infinity"
    assert _plan_sort_value(None) == "-Infinity"


def test_page_has_no_third_party_assets() -> None:
    import re

    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp5"))
    page = build_page(_snapshot(alpha=_entry()), [], settings)
    soup = BeautifulSoup(page, "html.parser")

    scripts = soup.select("script")
    assert scripts and all(tag.get("src") is None for tag in scripts)

    allowed_link_rels = {"canonical", "alternate", "icon"}
    for link in soup.select("link"):
        rels = set(link.get("rel") or [])
        assert rels and rels <= allowed_link_rels, f"Disallowed <link rel={rels!r}>"
        if "icon" in rels:
            assert str(link.get("href", "")).startswith("data:")

    asset_selector = (
        "img[src], iframe[src], video[src], audio[src], source[src], embed[src], object[data]"
    )
    for el in soup.select(asset_selector):
        ref = str(el.get("src") or el.get("data") or "")
        assert ref.startswith("data:"), f"Non-embedded asset breaks self-contained rule: {ref}"

    style_text = "\n".join(tag.string or "" for tag in soup.select("style"))
    assert "@import" not in style_text
    assert 'background-image: url("data:image/png;base64,' in style_text
    for _, url in re.findall(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", style_text):
        assert url.startswith(("data:", "fonts/")), (
            f"Non-self-hosted CSS url({url!r}) breaks third-party rule"
        )

    # External destinations exist only as user-facing links.
    assert 'href="https://search.brave.com/ask?q=' in page


def test_degraded_page_shows_status_banner() -> None:
    snapshot = _snapshot(alpha=_entry())
    snapshot["console_html_degraded"] = True
    snapshot["console_html_verified_at"] = "2026-11-20T08:23:00Z"
    page = build_page(snapshot, [], _settings(Path("/tmp/opencode/test-tmp6")))
    assert 'role="status"' in page
    assert "Could not refresh Go and Go Plus allowances, or Estimated requests." in page
    assert 'datetime="2026-11-20"' in page


def test_degraded_change_entry_note_names_refresh_failure() -> None:
    from bs4 import BeautifulSoup

    page = build_page(
        _snapshot(alpha=_entry()),
        [_history(degraded=True)],
        _settings(Path("/tmp/opencode/test-tmp6b")),
    )
    note = BeautifulSoup(page, "html.parser").select_one(".changesLog-note")
    assert note is not None
    assert "Could not refresh Go and Go Plus allowances, or Estimated requests." in (
        note.get_text()
    )


def test_page_escapes_html() -> None:
    snapshot = _snapshot(alpha=_entry(name="<b>Evil & Co</b>"))
    page = build_page(snapshot, [], _settings(Path("/tmp/opencode/test-tmp7")))
    assert "<b>Evil" not in page
    assert "&lt;b&gt;Evil &amp; Co&lt;/b&gt;" in page


def test_empty_states_render_copy() -> None:
    page = build_page(_snapshot(), [], _settings(Path("/tmp/opencode/test-tmp8")))
    assert "No models are marked New." in page
    assert "No models have a free tier." in page
    assert "No models are marked Limited time." in page
    assert "No changes recorded yet." in page


# --- CLI end-to-end ------------------------------------------------------


def _configure_cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = _settings(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("PUBLIC_DIR", str(settings.public_dir))
    monkeypatch.setenv("PUBLIC_BASE_URL", settings.public_base_url)
    return settings


def _public_paths(settings: Settings) -> tuple[Path, ...]:
    return (
        settings.html_path,
        settings.feed_path,
        settings.icon_path,
        settings.deals_path,
        settings.robots_path,
        settings.sitemap_path,
        *(settings.fonts_dir / name for name in FONT_FILES),
    )


def test_first_run_writes_everything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import struct

    settings = _configure_cli_env(tmp_path, monkeypatch)
    code = main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE])
    assert code == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state["console_html_degraded"] is False
    assert len(state["models"]) > 25
    assert settings.deals_path.exists()
    icon_bytes = settings.icon_path.read_bytes()
    assert icon_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", icon_bytes[16:24]) == (512, 512)
    assert settings.robots_path.read_text(encoding="utf-8") == (
        "User-agent: *\n"
        "Allow: /\n"
        "Sitemap: https://owner.github.io/opencode-deals-monitor/sitemap.xml\n"
    )
    sitemap_ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    sitemap = ET.fromstring(settings.sitemap_path.read_text(encoding="utf-8"))
    assert sitemap.tag == f"{{{sitemap_ns}}}urlset"
    urls = sitemap.findall(f"{{{sitemap_ns}}}url")
    assert len(urls) == 1
    assert urls[0].findtext(f"{{{sitemap_ns}}}loc") == (
        "https://owner.github.io/opencode-deals-monitor/"
    )
    assert urls[0].findtext(f"{{{sitemap_ns}}}lastmod") == state["updated_at"]
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'role="status"' not in page
    feed = ET.fromstring(settings.feed_path.read_text(encoding="utf-8"))
    assert feed.findtext(f"{ATOM}title") == "OpenCode Go Deals Monitor"
    first_entry = feed.find(f"{ATOM}entry")
    assert first_entry is not None
    assert "Monitoring started" in (first_entry.findtext(f"{ATOM}title") or "")
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1
    assert "Baseline snapshot" in history[0]["note"]


def test_second_run_is_quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    tracked_paths = (settings.state_path, settings.history_path, *_public_paths(settings))
    before = {path: path.read_bytes() for path in tracked_paths}
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = {path: path.read_bytes() for path in tracked_paths}
    assert before == after


def test_estimated_requests_seed_without_change_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0

    history_before = settings.history_path.read_text(encoding="utf-8")
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    last_changed = state["models"]["glm53"]["last_changed"]
    for entry in state["models"].values():
        entry.pop("go_estimated_requests_per_5h")
        entry.pop("go_plus_estimated_requests_per_5h")
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")

    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    seeded = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = seeded["models"]["glm53"]
    assert glm["go_estimated_requests_per_5h"] == "6,600"
    assert glm["go_plus_estimated_requests_per_5h"] == "13,200"
    assert glm["last_changed"] == last_changed
    assert settings.history_path.read_text(encoding="utf-8") == history_before
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    assert deals["models"]["glm53"]["go_estimated_requests_per_5h"] == "6,600"


def test_estimated_request_seed_after_degraded_scrape_has_no_change_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0

    history_before = settings.history_path.read_text(encoding="utf-8")
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    last_changed = state["models"]["glm53"]["last_changed"]
    for entry in state["models"].values():
        entry.pop("go_estimated_requests_per_5h")
        entry.pop("go_plus_estimated_requests_per_5h")
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")

    degraded_html = tmp_path / "degraded-console.html"
    degraded_html.write_text("<html><body></body></html>", encoding="utf-8")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", str(degraded_html)]) == 2
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0

    recovered = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = recovered["models"]["glm53"]
    assert glm["go_estimated_requests_per_5h"] == "6,600"
    assert glm["go_plus_estimated_requests_per_5h"] == "13,200"
    assert glm["last_changed"] == last_changed
    assert settings.history_path.read_text(encoding="utf-8") == history_before


def test_dry_run_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--dry-run", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert not settings.state_path.exists()
    for path in _public_paths(settings):
        assert not path.exists()


def test_publish_writes_font_assets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    for name in FONT_FILES:
        assert (settings.fonts_dir / name).read_bytes() == (FONT_DIR / name).read_bytes()


def test_force_rebuilds_public_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state_before = settings.state_path.read_text(encoding="utf-8")
    assert main(["--force", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert settings.state_path.read_text(encoding="utf-8") == state_before
    assert settings.html_path.exists()
    assert settings.feed_path.exists()


def test_render_only_rebuilds_public_from_saved_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state_before = settings.state_path.read_text(encoding="utf-8")
    history_before = settings.history_path.read_text(encoding="utf-8")
    public_paths = _public_paths(settings)
    for path in public_paths:
        path.unlink()
    settings.fonts_dir.rmdir()
    settings.public_dir.rmdir()

    assert main(["--render-only"]) == 0
    assert settings.state_path.read_text(encoding="utf-8") == state_before
    assert settings.history_path.read_text(encoding="utf-8") == history_before
    for path in public_paths:
        assert path.exists()


def test_render_only_without_state_returns_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--render-only"]) == 1
    assert not settings.html_path.exists()
    assert not settings.feed_path.exists()
    assert f"no saved state at {settings.state_path}; run without --render-only" in (
        capsys.readouterr().err
    )


def test_missing_json_fixture_is_fatal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    code = main(["--json-fixture", str(tmp_path / "nope.json")])
    assert code == 1
    assert not settings.state_path.exists()


def test_empty_models_payload_error_points_to_models_dev_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    _configure_cli_env(tmp_path, monkeypatch)
    payload = tmp_path / "empty.json"
    payload.write_text("{}", encoding="utf-8")
    assert main(["--json-fixture", str(payload)]) == 1
    assert "models.dev payload contained no tracked models; check the models.dev response" in (
        capsys.readouterr().err
    )


def test_degraded_console_exits_two_and_carries_forward(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    # Healthy first run.
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state_before = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm_before = state_before["models"]["glm53"]["go_allowance"]

    # Degraded run: empty HTML parses 0 models.
    empty_html = tmp_path / "empty.html"
    empty_html.write_text("<html><body></body></html>", encoding="utf-8")
    code = main(["--json-fixture", JSON_FIXTURE, "--html-fixture", str(empty_html)])
    assert code == 2
    state_after = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state_after["console_html_degraded"] is True
    assert state_after["models"]["glm53"]["go_allowance"] == glm_before
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'role="status"' in page

    # Recovery: healthy scrape clears the flag.
    code = main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE])
    assert code == 0
    state_final = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state_final["console_html_degraded"] is False


def test_history_appends_and_caps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setenv("HISTORY_LIMIT", "2")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1

    # Force a removal: delete an opencode-only model from the JSON fixture so
    # it disappears from both sources at once.
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    payload = json.loads(Path(JSON_FIXTURE).read_text(encoding="utf-8"))
    from opencode_monitor.models import normalise_key

    candidate = next(
        key
        for key, entry in sorted(state["models"].items())
        if entry["providers"] == ["opencode"] and entry["go_allowance"] is None
    )
    opencode_models = payload["opencode"]["models"]
    raw_id = next(rid for rid in opencode_models if normalise_key(rid) == candidate)
    del opencode_models[raw_id]
    trimmed_json = tmp_path / "trimmed.json"
    trimmed_json.write_text(json.dumps(payload), encoding="utf-8")

    code = main(["--json-fixture", str(trimmed_json), "--html-fixture", HTML_FIXTURE])
    assert code == 0
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 2
    assert history[-1]["removed"] == [candidate]


def test_change_stamps_last_changed_and_trend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = state["models"]["glm53"]
    baseline = glm["last_changed"]
    assert baseline is not None

    # Change GLM-5.3's input price and give it an older last_changed date,
    # as it would have after days of quiet runs.
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    state["models"]["glm53"]["last_changed"] = "2026-11-01"
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")
    payload = json.loads(Path(JSON_FIXTURE).read_text(encoding="utf-8"))
    payload["opencode-go"]["models"]["glm-5.3"]["cost"]["input"] = 2.75
    bumped = tmp_path / "bumped.json"
    bumped.write_text(json.dumps(payload), encoding="utf-8")
    assert main(["--json-fixture", str(bumped), "--html-fixture", HTML_FIXTURE]) == 0

    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = state["models"]["glm53"]
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    assert glm["input_cost_per_m"] == 2.75
    assert glm["last_changed"] == today  # stamped by the diff pass
    assert glm["last_trend"] == "down"  # a price rise goes against the reader
    assert glm["first_seen"] <= glm["last_changed"]


def test_estimated_request_change_is_published_without_resetting_active_since(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    active_since = state["models"]["glm53"]["allowance_since"]

    changed_html = Path(HTML_FIXTURE).read_text(encoding="utf-8").replace(">6,600<", ">7,600<", 1)
    changed_fixture = tmp_path / "changed-console.html"
    changed_fixture.write_text(changed_html, encoding="utf-8")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", str(changed_fixture)]) == 0

    updated = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = updated["models"]["glm53"]
    assert glm["go_estimated_requests_per_5h"] == "7,600"
    assert glm["last_trend"] == "up"
    assert glm["last_changed"] == datetime.now(UTC).strftime("%Y-%m-%d")
    assert glm["allowance_since"] == active_since
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert history[-1]["changed"] == [
        {
            "key": "glm53",
            "field": "go_estimated_requests_per_5h",
            "old": "6,600",
            "new": "7,600",
        }
    ]


def test_link_check_records_verified_urls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.url_exists",
        lambda url, **_: url.endswith("/glm-5-3"),
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    glm = state["models"]["glm53"]
    assert glm["info_url"] == "https://artificialanalysis.ai/models/glm-5-3"
    assert glm["info_checked"] is not None
    assert glm["epoch_url"] == "https://epoch.ai/models/glm-5-3"
    assert glm["epoch_url_checked"] is not None
    assert glm["opencode_url"] == "https://opencode.ai/data/zhipuai/glm-5-3"
    assert glm["opencode_checked"] is not None
    beam = state["models"]["beamfree"]
    assert beam["info_url"] is None
    assert beam["info_checked"] is not None
    assert beam["epoch_url"] is None
    assert beam["epoch_url_checked"] is not None
    assert beam["opencode_url"] is None
    assert beam["opencode_checked"] is not None
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://artificialanalysis.ai/models/glm-5-3"' in page
    assert 'href="https://epoch.ai/models/glm-5-3"' in page
    assert 'href="https://opencode.ai/data/zhipuai/glm-5-3"' in page


def test_no_link_check_flag_skips_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)

    def explode(url: str, **_: object) -> bool:
        raise AssertionError("link check should not run")

    monkeypatch.setattr("opencode_monitor.cli.url_exists", explode)
    code = main(["--no-link-check", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE])
    assert code == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state["models"]["glm53"]["info_url"] is None


def test_pydantic_ai_enrichment_sets_scores_and_page_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_pydantic_ai_models",
        lambda **_: [
            PydanticAIModel(
                slug="kimi-k3",
                name="Kimi K3",
                score=77.7,
                combined_score=81.1,
            )
        ],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    kimi = state["models"]["kimik3"]
    assert kimi["pydantic_ai_score"] == 77.7
    assert kimi["pydantic_ai_combined_score"] == 81.1
    assert kimi["pydantic_ai_url"] == "https://pydantic.dev/models/list/kimi-k3/"
    assert kimi["pydantic_ai_checked"] == datetime.now(UTC).strftime("%Y-%m-%d")
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://pydantic.dev/models/list/kimi-k3/"' in page
    assert "Combined 81.1" in page
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    assert deals["models"]["kimik3"]["pydantic_ai_score"] == 77.7
    assert deals["models"]["kimik3"]["pydantic_ai_checked"] == kimi["pydantic_ai_checked"]


def test_pydantic_ai_score_change_publishes_without_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    scores = iter([70.0, 71.0])

    def fetch(**_: object) -> list[PydanticAIModel]:
        return [PydanticAIModel("kimi-k3", "Kimi K3", next(scores), 80.0)]

    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", fetch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1

    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state["models"]["kimik3"]["pydantic_ai_score"] == 71.0
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1


def test_pydantic_ai_failure_keeps_previous_scores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_pydantic_ai_models",
        lambda **_: [PydanticAIModel("kimi-k3", "Kimi K3", 70.0, 80.0)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]

    def fail(**_: object) -> list[PydanticAIModel]:
        raise PydanticAIError("registry down")

    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", fail)
    assert main(["--force", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]
    assert after["pydantic_ai_score"] == before["pydantic_ai_score"]
    assert after["pydantic_ai_combined_score"] == before["pydantic_ai_combined_score"]
    assert after["pydantic_ai_url"] == before["pydantic_ai_url"]
    assert after["pydantic_ai_checked"] == before["pydantic_ai_checked"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", after["pydantic_ai_checked"])
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://pydantic.dev/models/list/kimi-k3/"' in page


def test_pydantic_ai_score_collapse_keeps_previous_scores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    first_models = [
        PydanticAIModel("kimi-k3", "Kimi K3", 70.0, 80.0),
        PydanticAIModel("glm-5.3", "GLM-5.3", 65.0, 55.0),
        PydanticAIModel("gpt-6-luna", "GPT-6 Luna", 57.9, 58.4),
    ]
    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", lambda **_: first_models)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]

    collapsed = [
        PydanticAIModel("kimi-k3", "Kimi K3", None, 80.0),
        PydanticAIModel("glm-5.3", "GLM-5.3", None, 55.0),
        PydanticAIModel("gpt-6-luna", "GPT-6 Luna", None, 58.4),
    ]
    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", lambda **_: collapsed)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]
    for key in ("gpt6luna", "glm53", "kimik3"):
        assert after[key]["pydantic_ai_score"] == before[key]["pydantic_ai_score"]
        assert after[key]["pydantic_ai_combined_score"] == before[key]["pydantic_ai_combined_score"]
        assert after[key]["pydantic_ai_url"] == before[key]["pydantic_ai_url"]
    assert "down from 3" in capsys.readouterr().err


def test_pydantic_ai_schema_gap_writes_null_fields_on_failed_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_pydantic_ai_models",
        lambda **_: [PydanticAIModel("kimi-k3", "Kimi K3", 70.0, 80.0)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for entry in state["models"].values():
        for key in (
            "pydantic_ai_score",
            "pydantic_ai_combined_score",
            "pydantic_ai_url",
            "pydantic_ai_checked",
        ):
            entry.pop(key, None)
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")

    def fail(**_: object) -> list[PydanticAIModel]:
        raise PydanticAIError("registry down")

    monkeypatch.setattr("opencode_monitor.cli.fetch_pydantic_ai_models", fail)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for payload in (deals, state):
        assert all("pydantic_ai_score" in entry for entry in payload["models"].values())
        assert all(entry["pydantic_ai_score"] is None for entry in payload["models"].values())


def test_pydantic_ai_quiet_recheck_does_not_rewrite_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_pydantic_ai_models",
        lambda **_: [PydanticAIModel("kimi-k3", "Kimi K3", 70.0, 80.0)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = settings.state_path.read_text(encoding="utf-8")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert settings.state_path.read_text(encoding="utf-8") == before


def test_arena_enrichment_sets_rating_url_and_page_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [
            ArenaModel("Kimi K3", 1550.6),
            ArenaModel("GLM-5.3", 1420.6),
        ],
    )
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_sitemap",
        lambda **_: ["https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    kimi = state["models"]["kimik3"]
    assert kimi["arena_rating"] == 1550.6
    assert kimi["arena_url"] == "https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"
    assert kimi["arena_checked"] == datetime.now(UTC).strftime("%Y-%m-%d")
    glm = state["models"]["glm53"]
    assert glm["arena_rating"] == 1420.6
    assert glm["arena_url"] == "https://arena.ai/leaderboard/code/webdev"
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"' in page
    assert ">1551</a>" in page
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    assert deals["models"]["kimik3"]["arena_rating"] == 1550.6
    assert deals["models"]["kimik3"]["arena_checked"] == kimi["arena_checked"]


def test_arena_score_change_publishes_without_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    scores = iter([70.0, 71.0])
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", next(scores))],
    )
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_sitemap",
        lambda **_: ["https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    state["models"]["kimik3"]["last_changed"] = "2026-12-19"
    state["models"]["kimik3"]["last_trend"] = None
    state["models"]["kimik3"]["arena_checked"] = "2026-12-19"
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1

    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    kimi = state["models"]["kimik3"]
    assert kimi["arena_rating"] == 71.0
    assert kimi["arena_checked"] == datetime.now(UTC).strftime("%Y-%m-%d")
    assert kimi["last_changed"] == "2026-12-19"
    assert kimi["last_trend"] is None
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1


def test_arena_quiet_recheck_does_not_rewrite_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", 1550.6)],
    )
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", lambda **_: [])
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = settings.state_path.read_text(encoding="utf-8")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert settings.state_path.read_text(encoding="utf-8") == before


def test_arena_failure_keeps_previous_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", 70.0)],
    )
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_sitemap",
        lambda **_: ["https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]

    def fail(**_: object) -> list[ArenaModel]:
        raise ArenaError("dataset down")

    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_models", fail)
    assert main(["--force", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]
    assert after["arena_rating"] == before["arena_rating"]
    assert after["arena_url"] == before["arena_url"]
    assert after["arena_checked"] == before["arena_checked"]
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"' in page


def test_arena_sitemap_failure_keeps_scores_and_falls_back_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    scores = iter([1500.0, 1600.0])
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", next(scores))],
    )
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_sitemap",
        lambda **_: ["https://arena.ai/leaderboard/code/webdev/models/kimi-k3-k1m2"],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0

    def fail(**_: object) -> list[str]:
        raise ArenaError("sitemap down")

    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", fail)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    kimi = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]
    assert kimi["arena_rating"] == 1600.0
    assert kimi["arena_url"] == "https://arena.ai/leaderboard/code/webdev"
    assert "Arena sitemap fetch failed" in capsys.readouterr().err
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://arena.ai/leaderboard/code/webdev"' in page


def test_arena_score_collapse_keeps_previous_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    first_models = [
        ArenaModel("Kimi K3", 1550.0),
        ArenaModel("GLM-5.3", 1420.0),
        ArenaModel("GPT-6 Luna", 1500.0),
    ]
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_models", lambda **_: first_models)
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", lambda **_: [])
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]

    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", 1550.0)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]
    for key in ("gpt6luna", "glm53", "kimik3"):
        assert after[key]["arena_rating"] == before[key]["arena_rating"]
        assert after[key]["arena_url"] == before[key]["arena_url"]
        assert after[key]["arena_checked"] == before[key]["arena_checked"]
    assert "down from 3" in capsys.readouterr().err


def test_arena_sitemap_is_fetched_even_when_dataset_fetch_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_cli_env(tmp_path, monkeypatch)
    sitemap_calls: list[str] = []

    def fail(**_: object) -> list[ArenaModel]:
        raise ArenaError("dataset down")

    def sitemap(**_: object) -> list[str]:
        sitemap_calls.append("called")
        return []

    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_models", fail)
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", sitemap)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert sitemap_calls == ["called"]


def test_arena_schema_gap_writes_null_fields_on_failed_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: [ArenaModel("Kimi K3", 1550.0)],
    )
    monkeypatch.setattr("opencode_monitor.cli.fetch_arena_sitemap", lambda **_: [])
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for entry in state["models"].values():
        for key in ("arena_rating", "arena_url", "arena_checked"):
            entry.pop(key, None)
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")

    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_arena_models",
        lambda **_: (_ for _ in ()).throw(ArenaError("dataset down")),
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for payload in (deals, state):
        assert all("arena_rating" in entry for entry in payload["models"].values())
        assert all(entry["arena_rating"] is None for entry in payload["models"].values())


def test_epoch_eci_enrichment_sets_score_checked_and_page_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: [
            EpochModel("Kimi K3", 158.48),
            EpochModel("GLM-5.3", 157.06),
        ],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    kimi = state["models"]["kimik3"]
    assert kimi["epoch_eci"] == pytest.approx(158.48)
    assert kimi["epoch_checked"] == datetime.now(UTC).strftime("%Y-%m-%d")
    glm = state["models"]["glm53"]
    assert glm["epoch_eci"] == pytest.approx(157.06)
    page = settings.html_path.read_text(encoding="utf-8")
    assert ">158.5</a>" in page
    assert "https://epoch.ai/eci" in page
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    assert deals["models"]["kimik3"]["epoch_eci"] == pytest.approx(158.48)
    assert deals["models"]["kimik3"]["epoch_checked"] == kimi["epoch_checked"]


def test_epoch_eci_score_change_publishes_without_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    scores = iter([150.0, 151.5])

    def fetch(**_: object) -> list[EpochModel]:
        return [EpochModel("Kimi K3", next(scores))]

    monkeypatch.setattr("opencode_monitor.cli.fetch_epoch_models", fetch)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    state["models"]["kimik3"]["last_changed"] = "2026-11-01"
    state["models"]["kimik3"]["last_trend"] = None
    state["models"]["kimik3"]["epoch_checked"] = yesterday
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1

    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    kimi = state["models"]["kimik3"]
    assert kimi["epoch_eci"] == pytest.approx(151.5)
    assert kimi["epoch_checked"] == datetime.now(UTC).strftime("%Y-%m-%d")
    assert kimi["last_changed"] == "2026-11-01"
    assert kimi["last_trend"] is None
    history = json.loads(settings.history_path.read_text(encoding="utf-8"))
    assert len(history) == 1
    page = settings.html_path.read_text(encoding="utf-8")
    assert ">151.5</a>" in page
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    assert deals["models"]["kimik3"]["epoch_eci"] == pytest.approx(151.5)


def test_epoch_eci_quiet_recheck_does_not_rewrite_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: [EpochModel("Kimi K3", 158.48)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = settings.state_path.read_text(encoding="utf-8")
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    assert settings.state_path.read_text(encoding="utf-8") == before


def test_epoch_eci_failure_keeps_previous_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: [EpochModel("Kimi K3", 158.48)],
    )
    monkeypatch.setattr(
        "opencode_monitor.cli.url_exists",
        lambda url, **_: url == "https://epoch.ai/models/kimi-k3",
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    state["models"]["kimik3"]["epoch_checked"] = yesterday
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")
    before = state["models"]["kimik3"]

    def fail(**_: object) -> list[EpochModel]:
        raise EpochECIError("CSV down")

    monkeypatch.setattr("opencode_monitor.cli.fetch_epoch_models", fail)
    assert main(["--force", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]["kimik3"]
    assert after["epoch_eci"] == before["epoch_eci"]
    assert after["epoch_checked"] == yesterday
    assert after["epoch_url"] == "https://epoch.ai/models/kimi-k3"
    assert "Epoch ECI fetch failed" in capsys.readouterr().err
    page = settings.html_path.read_text(encoding="utf-8")
    assert 'href="https://epoch.ai/models/kimi-k3"' in page
    assert ">158.5</a>" in page


def test_epoch_eci_score_collapse_keeps_previous_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.Capsys
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    first_models = [
        EpochModel("Kimi K3", 158.0),
        EpochModel("GLM-5.3", 157.0),
        EpochModel("GPT-6 Luna", 156.0),
    ]
    monkeypatch.setattr("opencode_monitor.cli.fetch_epoch_models", lambda **_: first_models)
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    before = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]

    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: [EpochModel("Kimi K3", 158.0)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    after = json.loads(settings.state_path.read_text(encoding="utf-8"))["models"]
    for key in ("gpt6luna", "glm53", "kimik3"):
        assert after[key]["epoch_eci"] == before[key]["epoch_eci"]
        assert after[key]["epoch_checked"] == before[key]["epoch_checked"]
    assert "down from 3" in capsys.readouterr().err


def test_epoch_eci_schema_gap_writes_null_fields_on_failed_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: [EpochModel("Kimi K3", 158.48)],
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for entry in state["models"].values():
        entry.pop("epoch_eci", None)
    settings.state_path.write_text(json.dumps(state), encoding="utf-8")

    monkeypatch.setattr(
        "opencode_monitor.cli.fetch_epoch_models",
        lambda **_: (_ for _ in ()).throw(EpochECIError("CSV down")),
    )
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    deals = json.loads(settings.deals_path.read_text(encoding="utf-8"))
    state = json.loads(settings.state_path.read_text(encoding="utf-8"))
    for payload in (deals, state):
        assert all("epoch_eci" in entry for entry in payload["models"].values())
        assert all("epoch_checked" in entry for entry in payload["models"].values())
        assert all(entry["epoch_eci"] is None for entry in payload["models"].values())
        assert all(entry["epoch_checked"] is None for entry in payload["models"].values())


def test_recent_changes_is_readable_anchored_and_newest_first() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp21"))
    history = [
        _history(
            id="urn:opencode-deals:2026-11-20:old111",
            timestamp="2026-11-20T08:00:00Z",
            title="1 model started",
            added=["oldmodel"],
            names={"oldmodel": "Old Model"},
        ),
        _history(
            id="urn:opencode-deals:2026-11-23:abc123",
            timestamp="2026-11-23T08:23:00Z",
            title="2 changes",
            added=[],
            changed=[
                {"key": "glm53", "field": "go_allowance", "old": "$500", "new": "$200"},
                {"key": "glm53", "field": "badges", "old": ["New"], "new": []},
            ],
            names={"glm53": "GLM-5.3"},
        ),
    ]
    snapshot = _snapshot(glm53=_entry(key="glm53", id="glm-5.3", name="GLM-5.3"))
    page = build_page(snapshot, history, settings)
    soup = BeautifulSoup(page, "html.parser")
    entries = soup.select(".changesLog-entry")
    # Reverse chronological: the newest entry renders first.
    assert [entry["id"] for entry in entries] == [
        "chg-2026-11-23-abc123",
        "chg-2026-11-20-old111",
    ]
    newest = entries[0]
    assert newest.select_one("h4.changesLog-model") is not None
    assert len(newest.select(".changesLog-modelItem")) == 2
    text = newest.get_text(" ", strip=True)
    assert "GLM-5.3" in text
    assert "Go allowance from $500 to $200" in text
    assert "Badges from New to none" in text
    assert "23 November 2026, 08:23 UTC" in text
    # No raw field names or Python reprs anywhere in Recent changes.
    recent_changes_text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "go_allowance" not in recent_changes_text
    assert "['" not in recent_changes_text
    assert "False" not in recent_changes_text
    assert "True" not in recent_changes_text
    # Each entry is linkable, and the permalink points at itself.
    permalink = newest.select_one(".changesLog-permalink")
    assert permalink["href"] == "#chg-2026-11-23-abc123"
    assert permalink.get("aria-label") == "Link to this entry"
    assert permalink.get("target") is None
    assert "#chg-2026-11-23-abc123" in page  # target highlight rule present
    assert "changesLog-entry:target" in page


def test_recent_changes_falls_back_to_snapshot_names() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp22"))
    history = [
        _history(
            title="1 change",
            added=[],
            changed=[{"key": "glm53", "field": "is_free", "old": False, "new": True}],
            names={},  # older entries carry no names map
        )
    ]
    snapshot = _snapshot(glm53=_entry(key="glm53", id="glm-5.3", name="GLM-5.3"))
    page = build_page(snapshot, history, settings)
    soup = BeautifulSoup(page, "html.parser")
    text = soup.select_one(".changesLog").get_text(" ", strip=True)
    assert "GLM-5.3" in text
    assert "Free tier from no to yes" in text


def test_brave_research_links_cover_recent_changes_and_feed() -> None:
    from bs4 import BeautifulSoup

    from opencode_monitor.models import brave_ai_url

    settings = _settings(Path("/tmp/opencode/test-research-links"))
    history = [
        _history(
            title="3 models affected",
            added=["a"],
            changed=[
                {"key": "b", "field": "go_allowance", "old": "$60", "new": "$120"},
                {"key": "b", "field": "is_free", "old": False, "new": True},
            ],
            removed=["c"],
            names={"a": "Model A", "b": "Model B", "c": "Model C"},
        )
    ]
    page = build_page(_snapshot(), history, settings)
    soup = BeautifulSoup(page, "html.parser")
    research = soup.select_one(".changesLog-research")
    assert research is not None
    assert research.name == "p"
    assert research.find("ul") is None
    assert "Brave Ask:" in research.get_text()
    assert research.select_one(".linkIcon--brave") is not None
    links = research.select("a")
    assert [link.get_text() for link in links] == ["Model A", "Model B", "Model C"]
    assert [link["href"] for link in links] == [
        brave_ai_url("Model A"),
        brave_ai_url("Model B"),
        brave_ai_url("Model C"),
    ]
    for link in links:
        assert link["target"] == "_blank"
        assert link["rel"] == ["noopener", "noreferrer"]

    root = ET.fromstring(build_feed(history, settings))
    content = root.findtext(f"{ATOM}entry/{ATOM}content") or ""
    feed_links = BeautifulSoup(content, "html.parser").select("a")
    assert [link.get_text() for link in feed_links] == ["Model A", "Model B", "Model C"]
    assert [link["href"] for link in feed_links] == [
        brave_ai_url("Model A"),
        brave_ai_url("Model B"),
        brave_ai_url("Model C"),
    ]


def test_atom_entry_links_match_recent_changes_anchors() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp23"))
    history = [
        _history(
            added=[],
            title="1 change",
            changed=[{"key": "glm53", "field": "input_cost_per_m", "old": 1.4, "new": 2.75}],
            names={"glm53": "GLM-5.3"},
        )
    ]
    feed_xml = build_feed(history, settings)
    root = ET.fromstring(feed_xml)
    entry = root.find(f"{ATOM}entry")
    link = entry.find(f"{ATOM}link[@rel='alternate']")
    assert link is not None
    assert link.get("href", "").endswith("/#chg-2026-11-23-abc123")
    content = entry.findtext(f"{ATOM}content") or ""
    assert '<h4><span style="color:#d55e00">▼</span> GLM-5.3</h4>' in content
    assert "<li>Input price from $1.40/M to $2.75/M</li>" in content

    snapshot = _snapshot(glm53=_entry(key="glm53", id="glm-5.3", name="GLM-5.3"))
    page = build_page(snapshot, history, settings)
    assert 'id="chg-2026-11-23-abc123"' in page


def test_feed_groups_changed_models_with_coloured_markers() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-feed-grouped"))
    history = [
        _history(
            added=["newbie"],
            changed=[
                {"key": "up", "field": "go_allowance", "old": "$60", "new": "$120"},
                {"key": "up", "field": "badges", "old": [], "new": ["New"]},
                {"key": "down", "field": "input_cost_per_m", "old": 1.0, "new": 2.0},
                {"key": "mixed", "field": "go_allowance", "old": "$60", "new": "$120"},
                {"key": "mixed", "field": "input_cost_per_m", "old": 1.0, "new": 2.0},
            ],
            removed=["leaver"],
            names={
                "newbie": "Newbie",
                "up": "Up Model",
                "down": "Down Model",
                "mixed": "Mixed Model",
                "leaver": "Leaver",
            },
        )
    ]
    root = ET.fromstring(build_feed(history, settings))
    content = root.findtext(f"{ATOM}entry/{ATOM}content") or ""
    soup = BeautifulSoup(content, "html.parser")
    headings = soup.find_all("h4")
    assert [h.get_text(" ", strip=True) for h in headings] == [
        "▲ Newbie",
        "▲ Up Model",
        "▼ Down Model",
        "Mixed Model",
    ]
    headings = headings[1:]  # Changed groups; Newbie has no values to list.
    assert headings[0].find("span", style="color:#009e73") is not None
    assert headings[1].find("span", style="color:#d55e00") is not None
    assert headings[2].find("span") is None
    lists = [h.find_next_sibling("ul") for h in headings]
    assert [li.get_text() for li in lists[0].find_all("li")] == [
        "Go allowance from $60 to $120",
        "Badges from none to New",
    ]
    assert [li.get_text() for li in lists[1].find_all("li")] == [
        "Input price from $1.00/M to $2.00/M",
    ]
    all_uls = soup.find_all("ul")
    assert headings[0].find("span", style="color:#009e73").get_text() == "▲"
    assert all_uls[-1].find("span", style="color:#d55e00").get_text() == "▼"


def test_trend_column_shows_direction() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp24"))
    snapshot = _snapshot(
        up=_entry(key="up", id="up", name="Up", last_trend="up"),
        down=_entry(key="down", id="down", name="Down", last_trend="down"),
        flat=_entry(key="flat", id="flat", name="Flat", last_trend=None),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    up_cell = by_name["Up"].find("td")
    assert "▲" in up_cell.get_text()
    assert up_cell.find("span", class_="trend") is not None
    down_cell = by_name["Down"].find("td")
    assert "▼" in down_cell.get_text()
    assert down_cell.find("span", class_="trend--down") is not None
    assert by_name["Flat"].find("td").get_text() == "—"
    # Model is first (sticky) and Trend is second in every table.
    for table in soup.find_all("table"):
        assert [th.get_text() for th in table.thead.find_all("th")[:2]] == ["Model", "Trend"]
    assert "--color-up" in page and "--color-down" in page
    assert "trend--down" in page


def test_recent_changes_markers_show_direction() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp25"))
    history = [
        _history(
            title="5 changes",
            added=[],
            changed=[
                {"key": "a", "field": "go_allowance", "old": "$60", "new": "$120"},
                {"key": "a", "field": "badges", "old": ["New"], "new": ["New", "Promo"]},
                {"key": "b", "field": "input_cost_per_m", "old": 1.0, "new": 2.0},
                {"key": "c", "field": "go_allowance", "old": "$60", "new": "$120"},
                {"key": "c", "field": "input_cost_per_m", "old": 1.0, "new": 2.0},
            ],
            names={"a": "Model A", "b": "Model B", "c": "Model C"},
        )
    ]
    page = build_page(_snapshot(), history, settings)
    soup = BeautifulSoup(page, "html.parser")
    heads = soup.select("h4.changesLog-model")
    assert len(heads) == 3
    # All better: green up triangle on heading with hidden "Better:" text.
    assert "▲" in heads[0].get_text()
    assert "Better:" in heads[0].get_text()
    assert heads[0].find("span", class_="changesLog-marker").get("aria-hidden") == "true"
    # Single worse change: still grouped under h4 with red down triangle.
    assert "▼" in heads[1].get_text()
    assert "Worse:" in heads[1].get_text()
    assert heads[1].find("span", class_="changesLog-marker--down") is not None
    # Mixed changes: blank marker slot, no ▲/▼ or Better/Worse label.
    assert "▲" not in heads[2].get_text()
    assert "▼" not in heads[2].get_text()
    assert "Better:" not in heads[2].get_text()
    assert "Worse:" not in heads[2].get_text()
    assert heads[2].find("span", class_="changesLog-marker") is not None
    # Field <li> items under model subheads carry no direction markers.
    field_items = soup.select(".changesLog-modelItem")
    assert len(field_items) == 5
    for item in field_items:
        assert item.find("span", class_="changesLog-marker") is None
        assert "▲" not in item.get_text()
        assert "▼" not in item.get_text()


def test_recent_changes_started_and_ended_markers() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp26"))
    history = [
        _history(
            title="1 model started, 1 model ended",
            added=["newbie"],
            removed=["leaver"],
            names={"newbie": "Newbie", "leaver": "Leaver"},
        )
    ]
    page = build_page(_snapshot(), history, settings)
    soup = BeautifulSoup(page, "html.parser")
    items = soup.select(".changesLog-items li")
    started = next(
        item
        for item in soup.select(".changesLog-modelGroup .changesLog-model")
        if "Newbie" in item.get_text()
    )
    ended = next(item for item in items if "Leaver" in item.get_text())
    assert "▲" in started.get_text() and "Better:" in started.get_text()
    assert "▼" in ended.get_text() and "Worse:" in ended.get_text()


def test_model_names_link_when_verified() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp27"))
    snapshot = _snapshot(
        linked=_entry(
            key="linked",
            id="linked",
            name="Linked",
            info_url="https://artificialanalysis.ai/models/linked",
        ),
        plain=_entry(key="plain", id="plain", name="Plain"),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    link = soup.select_one('a[href="https://artificialanalysis.ai/models/linked"]')
    assert link is not None
    assert link.get_text() == "Linked"
    assert link.find_previous_sibling("span") is None
    assert "modelTable-modelLink--aa" in link.get("class", [])
    assert "Brave Ask" in page


def test_uncovered_models_link_to_brave_ai() -> None:
    from urllib.parse import quote_plus

    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp29"))
    snapshot = _snapshot(plain=_entry(key="plain", id="plain", name="Plain Model"))
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    link = soup.find("a", string="Plain Model")
    assert link is not None
    href = link["href"]
    assert href.startswith("https://search.brave.com/ask?q=")
    expected_prompt = (
        "What is Plain Model? Summarise OpenCode announcements and changelog "
        "notes, plus wider context window, pricing, coding benchmarks and "
        "broad community opinion. Cite sources."
    )
    assert href == "https://search.brave.com/ask?q=" + quote_plus(expected_prompt)
    assert link.find_previous_sibling("span") is None
    assert "modelTable-modelLink--brave" in link.get("class", [])
    assert link["target"] == "_blank"
    assert link["rel"] == ["noopener", "noreferrer"]


def test_section_spacing_is_consistent() -> None:
    settings = _settings(Path("/tmp/opencode/test-tmp28"))
    page = build_page(_snapshot(), [_history()], settings)
    assert ".page-main { margin-top: var(--space-l); }" in page
    assert ".page-main > * + * { margin-top: var(--space-xl); }" in page
    assert ".disclosure + .disclosure { margin-top: var(--space-m); }" in page
    assert "font-size: 1rem;" in page
    assert ".pageHeader-meta { color: var(--color-text-muted); font-size: 0.875rem; }" in page
    assert ".pageHeader-meta--version { margin-top: 0.125rem; font-size: 0.8125rem; }" in page
    assert ".pageHeader-meta--subscribe { margin-top: var(--space-s); }" in page
    assert '<h2 class="disclosure-title" id="changes-heading">Recent changes</h2>' in page
    assert (
        ".changesLog {\n"
        "    padding: var(--space-m);\n"
        "    border-top: 1px solid var(--color-border);\n"
        "  }"
    ) in page
    assert ".pageFooter-meta {\n    display: grid;" in page
    assert ".pageFooter-text { margin-top: var(--space-l); }" in page
    assert ".pageFooter-divider {" in page
    assert ".pageFooter-scores {\n" in page
    # Recent changes heading tokens are space-separated in DOM text, and the time
    # sits visually above the title via flex order without altering DOM order.
    assert '</span> <time class="changesLog-time"' in page
    assert '</time> <a class="changesLog-permalink"' in page
    assert "order: -1;" in page
    assert "flex: 0 0 100%;" in page
    # Wrapped Recent changes lines align under the text: marker and text are
    # separate flex columns.
    assert ".changesLog-marker { flex: none; width: 1em;" in page
    assert ".changesLog-text { flex: 1 1 auto; min-width: 0; }" in page
    # Links are full-contrast text colour with a subtle offset underline that
    # brightens to currentColor on hover/focus.
    assert (
        ":where(a) {\n"
        "    color: var(--color-text);\n"
        "    text-decoration: underline;\n"
        "    text-decoration-thickness: 1px;\n"
        "    text-underline-offset: 0.25em;\n"
        "    text-decoration-color: var(--color-border);\n"
        "  }"
    ) in page
    assert (
        ":where(a:hover),\n  :where(a:focus-visible) { text-decoration-color: currentColor; }"
    ) in page
    assert "outline: 2px solid var(--color-text);" in page
    assert "solid var(--color-text);" in page
    assert "--color-accent" not in page


def test_force_run_populates_links_without_history_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _configure_cli_env(tmp_path, monkeypatch)
    assert (
        main(["--no-link-check", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE])
        == 0
    )
    history_before = settings.history_path.read_text(encoding="utf-8")
    state_before = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state_before["models"]["glm53"]["info_url"] is None

    monkeypatch.setattr(
        "opencode_monitor.cli.url_exists",
        lambda url, **_: url.endswith("/glm-5-3"),
    )
    assert main(["--force", "--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    state_after = json.loads(settings.state_path.read_text(encoding="utf-8"))
    assert state_after["models"]["glm53"]["info_url"].endswith("/glm-5-3")
    assert state_after["models"]["glm53"]["epoch_url"].endswith("/glm-5-3")
    assert state_after["models"]["glm53"]["opencode_url"].endswith("/glm-5-3")
    # A link-only metadata change must not add a Recent changes event.
    assert settings.history_path.read_text(encoding="utf-8") == history_before


def test_links_column_order_and_presence() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp30"))
    snapshot = _snapshot(
        full=_entry(
            key="full",
            id="full",
            name="Full Model",
            info_url="https://artificialanalysis.ai/models/full-model",
            epoch_url="https://epoch.ai/models/full-model",
            opencode_url="https://opencode.ai/data/maker/full-model",
        ),
        aa_only=_entry(
            key="aaonly",
            id="aaonly",
            name="AA Only",
            info_url="https://artificialanalysis.ai/models/aa-only",
        ),
        bare=_entry(key="bare", id="bare", name="Bare"),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    cells = {
        th.get_text(): th.find_parent("tr").select_one(".linksCell")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    full_links = [a.get_text() for a in cells["Full Model"].select("a")]
    assert full_links == ["Brave Ask", "OpenCode", "AA"]
    aa_links = [a.get_text() for a in cells["AA Only"].select("a")]
    assert aa_links == ["Brave Ask", "AA"]
    bare_links = [a.get_text() for a in cells["Bare"].select("a")]
    assert bare_links == ["Brave Ask"]
    # Destinations are named for assistive tech, not just by icon.
    assert cells["Full Model"].select_one("a")["aria-label"] == (
        "Brave Ask research for Full Model"
    )
    labels = [a["aria-label"] for a in cells["Full Model"].select("a")]
    assert labels[1] == "OpenCode page for Full Model"
    assert labels[2] == "Artificial Analysis page for Full Model"
    for cell in cells.values():
        for link in cell.select("a"):
            assert link["target"] == "_blank"
            assert link["rel"] == ["noopener", "noreferrer"]
            assert link.find("span") is None
        assert "epoch_url" not in str(cell)
    full_classes = [link.get("class", []) for link in cells["Full Model"].select("a")]
    assert [
        cls
        for link_classes in full_classes
        for cls in link_classes
        if cls.startswith("linksCell-link--")
    ] == [
        "linksCell-link--brave",
        "linksCell-link--opencode",
        "linksCell-link--aa",
    ]
    epoch_cell = next(
        th.find_parent("tr").select_one(".epochEciCell-link")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
        if th.get_text(strip=True) == "Full Model"
    )
    assert epoch_cell["href"] == "https://epoch.ai/models/full-model"
    for heading in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th'):
        link = heading.find("a")
        assert link is not None
        assert link["target"] == "_blank"
        assert link["rel"] == ["noopener", "noreferrer"]
    # The new column appears in every table.
    for table in soup.find_all("table"):
        headers = [th.get_text() for th in table.thead.find_all("th")]
        assert "Links" in headers


def test_model_name_prefers_opencode_page() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp31"))
    snapshot = _snapshot(
        page=_entry(
            key="page",
            id="page",
            name="Page Model",
            opencode_url="https://opencode.ai/data/maker/page-model",
            info_url="https://artificialanalysis.ai/models/page-model",
        ),
        fallback=_entry(
            key="fallback",
            id="fallback",
            name="Fallback",
            info_url="https://artificialanalysis.ai/models/fallback",
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    page_link = soup.find("a", string="Page Model")
    assert page_link["href"] == "https://opencode.ai/data/maker/page-model"
    assert page_link.find_previous_sibling("span") is None
    assert "modelTable-modelLink--opencode" in page_link.get("class", [])
    fallback_link = soup.find("a", string="Fallback")
    assert "artificialanalysis.ai" in fallback_link["href"]
    assert fallback_link.find_previous_sibling("span") is None
    assert "modelTable-modelLink--aa" in fallback_link.get("class", [])


def test_models_outside_the_go_sets_are_faded() -> None:
    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-tmp32"))
    snapshot = _snapshot(
        listed=_entry(key="listed", id="listed", name="Listed"),
        not_in_go=_entry(
            key="not-in-go",
            id="not-in-go",
            name="Outside Go",
            providers=["opencode"],
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
        ),
        go_provider_only=_entry(
            key="provider-only",
            id="provider-only",
            name="Provider Only",
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
        ),
        deprecated=_entry(
            key="deprecated-old",
            id="deprecated-old",
            name="Deprecated Old",
            is_deprecated=True,
            badges=[],
        ),
        badged=_entry(
            key="badged",
            id="badged",
            name="Badged",
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=["New"],
        ),
        freeonly=_entry(
            key="freeonly",
            id="freeonly",
            name="Free Only",
            is_free=True,
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
        ),
    )
    page = build_page(snapshot, [], settings)
    soup = BeautifulSoup(page, "html.parser")
    by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    assert "modelTable-row-isNotInGo" in by_name["Outside Go"].get("class", [])
    assert "Not in Go" in by_name["Outside Go"].get_text()
    muted = by_name["Outside Go"].select_one(".badges-item--muted")
    assert muted is not None and muted.get_text() == "Not in Go"
    assert "modelTable-row-isNotInGo" not in by_name["Listed"].get("class", [])
    assert "Not in Go" not in by_name["Listed"].get_text()
    # A badge keeps a model inside the Go set, even with no allowance.
    assert "modelTable-row-isNotInGo" not in by_name["Badged"].get("class", [])
    assert "Not in Go" not in by_name["Badged"].get_text()
    # The opencode-go provider alone keeps a model in Go, allowance or not.
    assert "modelTable-row-isNotInGo" not in by_name["Provider Only"].get("class", [])
    assert "Not in Go" not in by_name["Provider Only"].get_text()
    # A Deprecated model is never in Go, even with an allowance and the provider.
    assert "modelTable-row-isNotInGo" in by_name["Deprecated Old"].get("class", [])
    assert "Not in Go" in by_name["Deprecated Old"].get_text()
    # Free Go models without an allowance are in Go either (merger infers ∞).
    free_row = next(
        row
        for row in soup.select('[aria-labelledby="free-heading"] .modelTable tbody tr')
        if "Free Only" in row.get_text()
    )
    assert "modelTable-row-isNotInGo" not in free_row.get("class", [])
    assert "Not in Go" not in free_row.get_text()
    assert ".modelTable-row-isNotInGo { opacity: 0.72; }" in page
    assert ".badges-item--muted {" in page


def test_step_summary_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _configure_cli_env(tmp_path, monkeypatch)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert main(["--json-fixture", JSON_FIXTURE, "--html-fixture", HTML_FIXTURE]) == 0
    text = summary.read_text(encoding="utf-8")
    assert "Status: initialised" in text
    assert "Models tracked:" in text


def _rel_lum(hex_colour: str) -> float:
    channels = []
    for idx in (1, 3, 5):
        c = int(hex_colour[idx : idx + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(c1: str, c2: str) -> float:
    l1, l2 = _rel_lum(c1), _rel_lum(c2)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def test_atom_markers_meet_contrast() -> None:
    import re

    from opencode_monitor.atom_builder import _atom_marker

    for trend in ("up", "down"):
        match = re.search(r"color:(#[0-9a-fA-F]{6})", _atom_marker(trend))
        assert match is not None
        colour = match.group(1)
        for bg in ("#ffffff", "#141414"):
            ratio = _contrast(bg, colour)
            assert ratio >= 3.0, f"Atom {trend} marker {colour} on {bg} {ratio:.2f} < 3.0"


def test_css_tokens_meet_wcag_aa_contrast() -> None:
    import re

    from opencode_monitor.html_builder import _STYLESHEET

    token_re = re.compile(
        r"--(color-[a-z0-9-]+):\s*light-dark\(\s*(#[0-9a-fA-F]{6})\s*,\s*(#[0-9a-fA-F]{6})\s*\)\s*;"
    )
    matches = token_re.findall(_STYLESHEET)
    assert matches, "Expected light-dark() color tokens in _STYLESHEET"
    light_tokens = {name: light for name, light, _ in matches}
    dark_tokens = {name: dark for name, _, dark in matches}

    bg_names = [
        "color-bg",
        "color-surface",
        "color-notice-bg",
        "color-tier1-bg",
        "color-tier2-bg",
        "color-tier3-bg",
        "color-tier4-bg",
        "color-tier5-bg",
        "color-new-bg",
        "color-changed-bg",
    ]
    fg_names = ["color-text", "color-text-muted", "color-up", "color-down"]

    def blend(fg_hex: str, bg_hex: str, alpha: float) -> str:
        parts = []
        for idx in (1, 3, 5):
            f = int(fg_hex[idx : idx + 2], 16)
            b = int(bg_hex[idx : idx + 2], 16)
            parts.append(round(f * alpha + b * (1 - alpha)))
        return f"#{parts[0]:02x}{parts[1]:02x}{parts[2]:02x}"

    not_in_go_match = re.search(
        r"\.modelTable-row-isNotInGo\s*\{\s*opacity:\s*([0-9.]+)\s*;\s*\}",
        _STYLESHEET,
    )
    assert not_in_go_match is not None
    not_in_go_opacity = float(not_in_go_match.group(1))
    muted_badge_match = re.search(r"\.badges-item--muted\s*\{([^}]*)\}", _STYLESHEET)
    assert muted_badge_match is not None
    assert "color-text-muted" not in muted_badge_match.group(1)

    for mode, tokens in (("light", light_tokens), ("dark", dark_tokens)):
        for bg in bg_names:
            for fg in fg_names:
                ratio = _contrast(tokens[bg], tokens[fg])
                assert ratio >= 4.5, f"{mode} {fg} on {bg} contrast {ratio:.2f} < 4.5"
            dimmed_bg = blend(tokens[bg], tokens["color-bg"], not_in_go_opacity)
            dimmed_text = blend(tokens["color-text"], tokens["color-bg"], not_in_go_opacity)
            dimmed_ratio = _contrast(dimmed_bg, dimmed_text)
            assert dimmed_ratio >= 4.5, (
                f"{mode} Not in Go text on {bg} contrast {dimmed_ratio:.2f} < 4.5"
            )
            for trend_token in ("color-up", "color-down"):
                dimmed_trend = blend(tokens[trend_token], tokens["color-bg"], not_in_go_opacity)
                trend_ratio = _contrast(dimmed_bg, dimmed_trend)
                assert trend_ratio >= 3.0, (
                    f"{mode} Not in Go {trend_token} on {bg} contrast {trend_ratio:.2f} < 3.0"
                )
            track_border_ratio = _contrast(tokens[bg], tokens["color-request-track-border"])
            assert track_border_ratio >= 3.0, (
                f"{mode} request track border on {bg} contrast {track_border_ratio:.2f} < 3.0"
            )
        score_ring_ratio = _contrast(tokens["color-score-ring"], tokens["color-new-bg"])
        assert score_ring_ratio >= 3.0, (
            f"{mode} score ring on score fill contrast {score_ring_ratio:.2f} < 3.0"
        )
        tier_colours = {
            value
            for name, value in tokens.items()
            if name.startswith("color-tier") and name.endswith("-accent")
        }
        for fill_token in ("color-request-go", "color-request-go-plus"):
            fill_ratio = _contrast(tokens[fill_token], tokens["color-request-track"])
            assert fill_ratio >= 3.0, (
                f"{mode} {fill_token} on request track contrast {fill_ratio:.2f} < 3.0"
            )
            assert tokens[fill_token] not in tier_colours, (
                f"{mode} {fill_token} must not reuse a heat-tier colour"
            )


def test_inline_script_is_valid_javascript() -> None:
    import shutil
    import subprocess
    import tempfile

    from opencode_monitor.html_builder import _HEAD_SCRIPT, _SCRIPT

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    for source in (_HEAD_SCRIPT, _SCRIPT):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as tmp:
            tmp.write(source)
            tmp.flush()
            result = subprocess.run([node, "--check", tmp.name], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def test_toggles_are_progressive_enhancement() -> None:
    from bs4 import BeautifulSoup

    page = build_page(_snapshot(alpha=_entry()), [], _settings(Path("/tmp/opencode/test-theme")))
    soup = BeautifulSoup(page, "html.parser")
    assert soup.select_one(".themeToggle") is None
    assert soup.select_one(".researchSearchToggle") is None
    assert ':root[data-theme="light"]' in page
    assert ':root[data-theme="dark"]' in page
    assert "color-scheme: light;" in page
    assert "color-scheme: dark;" in page
    assert ".toggleStack {" in page
    assert ".segmentedToggle {" in page
    assert ".linkIcon--google" in page
    assert "localStorage" in page
    assert "opencode-deals-theme" in page
    assert "opencode-deals-research-search" in page
    # Static HTML defaults to Brave Ask; Google exists only as the JS rewrite target.
    assert 'href="https://search.brave.com/ask?q=' in page
    assert 'href="https://www.google.com/search' not in page
    assert "https://www.google.com/search?udm=50&q=" in page
    assert "Research search (Brave Ask or Google AI Mode)" in page


def test_header_shows_version_and_footer_shows_github_and_pagespeed_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import re
    from importlib.metadata import version

    from bs4 import BeautifulSoup

    monkeypatch.setenv("GITHUB_SHA", "abcdef1234567890")
    page = build_page(_snapshot(alpha=_entry()), [], _settings(Path("/tmp/opencode/test-footer")))
    soup = BeautifulSoup(page, "html.parser")
    header = soup.find("header")
    footer = soup.find("footer")
    assert header is not None
    assert footer is not None
    heading = header.select_one(".pageHeader-heading")
    assert heading is not None
    assert [child.name for child in heading.find_all(recursive=False)] == ["img", "h1"]
    icon = heading.find("img", class_="pageHeader-icon")
    assert icon is not None
    assert icon["alt"] == ""
    assert icon["src"].startswith("data:image/svg+xml;base64,")
    assert icon["width"] == "40"
    assert icon["height"] == "40"
    repo_link = footer.find("a", href="https://github.com/charlesroper/opencode-deals-monitor")
    assert repo_link is not None
    assert repo_link["target"] == "_blank"
    assert repo_link["rel"] == ["noopener", "noreferrer"]
    svg = repo_link.find("svg")
    assert svg is not None
    assert svg.get("aria-hidden") == "true"
    pkg_ver = version("opencode-deals-monitor")
    assert re.match(r"^\d{4}\.\d{1,2}\.\d{1,2}", pkg_ver), f"expected CalVer, got {pkg_ver}"
    header_meta = header.find_all("p", class_="pageHeader-meta")
    assert len(header_meta) == 3
    assert "Last updated" in header_meta[0].get_text()
    assert "pageHeader-meta--version" in header_meta[1].get("class", [])
    assert f"Version {pkg_ver}+abcdef1" in header_meta[1].get_text(" ", strip=True)
    assert "pageHeader-meta--subscribe" in header_meta[2].get("class", [])
    subscribe_link = header_meta[2].find("a", href="feed.xml")
    assert subscribe_link is not None
    assert subscribe_link.get_text(strip=True) == "Subscribe"
    assert f"{pkg_ver}+abcdef1" not in footer.get_text()

    scores_link = footer.find("a", href=_PAGESPEED_URL)
    assert scores_link is not None
    assert scores_link["target"] == "_blank"
    assert scores_link["rel"] == ["noopener", "noreferrer"]
    assert scores_link.get_text(strip=True) == "PageSpeed Insights"
    assert scores_link["aria-label"] == (
        "PageSpeed Insights mobile report: Performance 100, Accessibility 100, "
        "Best practices 100, SEO 100"
    )
    assert footer.find("details") is None
    assert [(el.name, el.get("class")) for el in footer.find_all(recursive=False)] == [
        ("dl", ["pageFooter-meta"]),
        ("p", ["pageFooter-text"]),
        ("hr", ["pageFooter-divider"]),
        ("p", ["pageFooter-scores"]),
        ("p", ["pageFooter-source"]),
        ("p", ["pageFooter-byline"]),
    ]
    meta = footer.select_one(".pageFooter-meta")
    assert meta is not None
    assert [dt.get_text(strip=True) for dt in meta.select(".pageFooter-metaLabel")] == [
        "Data:",
        "Sources:",
    ]
    meta_values = meta.select(".pageFooter-metaValue")
    assert len(meta_values) == 2
    assert meta_values[0].find("a", href="deals.json") is not None
    assert " ".join(meta_values[1].get_text().split()) == (
        "models.dev, the OpenCode Go console, the Pydantic AI Model Registry, "
        "Arena.ai (CC BY 4.0) and Epoch AI (CC BY 4.0)"
    )
    arena_link = meta_values[1].find("a", href="https://arena.ai/leaderboard/code/webdev")
    assert arena_link is not None
    epoch_link = meta_values[1].find("a", href="https://epoch.ai/eci")
    assert epoch_link is not None
    assert epoch_link.get_text(strip=True) == "Epoch AI"
    footer_text = footer.select_one(".pageFooter-text")
    assert footer_text is not None
    assert "Model names link to the OpenCode model page" in footer_text.get_text()

    scores_line = footer.select_one(".pageFooter-scores")
    assert scores_line is not None
    score_label = scores_line.select_one(".pageFooter-scoresLabel")
    assert score_label is not None
    assert score_label.get_text(strip=True) == "PageSpeed Insights:"
    score_group = scores_line.select_one(".pageFooter-scoreGroup")
    assert score_group is not None
    assert score_group.get("aria-hidden") == "true"
    scores = score_group.select(".pageFooter-score")
    assert [score.get_text(strip=True) for score in scores] == ["100"] * 4
    assert [child.get("class") for child in scores_line.find_all(recursive=False)] == [
        ["pageFooter-scoresLabel"],
        ["pageFooter-scoreGroup"],
    ]
    assert len(scores_line.find_all("a")) == 1
    source_line = footer.select_one(".pageFooter-source")
    assert source_line is not None
    source_link = source_line.select_one(".pageFooter-link")
    assert source_link is not None
    assert source_link.select_one("svg.pageFooter-sourceIcon") is not None
    assert source_link is not None
    assert source_link.get("href") == repo_link.get("href")
    assert source_link.get_text(" ", strip=True) == "Source on GitHub"
    byline = footer.select_one(".pageFooter-byline")
    assert byline is not None
    byline_link = byline.select_one(".pageFooter-link")
    assert byline_link is not None
    assert byline_link["href"] == "https://charlesroper.com/"
    assert byline_link["target"] == "_blank"
    assert byline_link["rel"] == ["noopener", "noreferrer"]
    assert byline_link.get_text(" ", strip=True) == "A little project by Charles Roper"
    assert byline_link.select_one(".visuallyHidden") is None
    byline_svg = byline_link.select_one("svg.pageFooter-bylineIcon")
    assert byline_svg is not None
    assert byline_link.contents[0] is byline_svg
    assert byline_svg.get("aria-hidden") == "true"
    assert byline_svg.select_one("#cr-letters") is not None
    assert byline_svg.select_one("#cr-ring-mask") is not None


def test_stylesheet_follows_maintainable_css_rules() -> None:
    import re

    from opencode_monitor.html_builder import _STYLESHEET

    assert _STYLESHEET.lstrip().startswith("@layer reset, tokens, base, layout, components;")
    assert "all: unset" not in _STYLESHEET

    # Strip comments and url(...) literals before checking selector headers for #id.
    stripped = re.sub(r"/\*.*?\*/", "", _STYLESHEET, flags=re.DOTALL)
    stripped = re.sub(r"url\([^)]*\)", "", stripped)
    # Keyframe steps (from/to/%) are not selectors. Drop whole @keyframes
    # blocks (one nesting level) so only real selectors are checked, wherever
    # the keyframes sit in the cascade layers.
    stripped = re.sub(r"@keyframes[^{]+\{(?:[^{}]|\{[^{}]*\})*\}", "", stripped)
    selectors = [
        sel.strip()
        for sel in re.findall(r"([^{};]+)\{", stripped)
        if not sel.lstrip().startswith("@")
    ]
    id_selectors = [sel for sel in selectors if "#" in sel]
    assert id_selectors == []
    chained_classes = [
        sel for sel in selectors if re.search(r"\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+", sel)
    ]
    assert chained_classes == []
    grammar = re.compile(r"^[a-z][a-zA-Z0-9]*(?:-[a-z][a-zA-Z0-9]*)*(?:--[a-z][a-zA-Z0-9]*)?$")
    css_classes = {cls for sel in selectors for cls in re.findall(r"\.([a-zA-Z0-9_-]+)", sel)}
    for cls in sorted(css_classes):
        assert grammar.match(cls), f"CSS class {cls!r} breaks MaintainableCSS grammar"
        assert not cls.startswith("is"), f"Unprefixed state class {cls!r} in CSS"

    allowed_zero_js = {
        ".disclosure[open] > .disclosure-toggle::before",
        "main:has(.goFilter-input:not(:checked)) .modelTable-row-isNotInGo",
    }
    for header in selectors:
        if header in allowed_zero_js:
            continue
        roots = {
            root
            for part in header.split(",")
            for root in re.findall(r"\.([a-z][a-zA-Z0-9]*)", part)
        }
        assert len(roots) <= 1, (
            f"Selector header {header!r} couples multiple root modules: {sorted(roots)}"
        )

    _, components_css = stripped.split("@layer components {", 1)
    component_selectors = [
        part.strip()
        for block in re.findall(r"([^{};]+)\{", components_css)
        if not block.lstrip().startswith("@")
        for part in block.split(",")
    ]
    single_class_re = re.compile(r"^\.[a-z][a-zA-Z0-9-]*(?::+[\w-]+)*$")
    sibling_re = re.compile(r"^(\.[a-z][a-zA-Z0-9-]*) \+ \1$")
    for sel in component_selectors:
        assert single_class_re.match(sel) or sibling_re.match(sel) or sel in allowed_zero_js, (
            f"Selector {sel!r} in @layer components breaks MaintainableCSS single-class rule"
        )


def test_stylesheet_has_no_unused_css_classes() -> None:
    import re

    from bs4 import BeautifulSoup

    from opencode_monitor.html_builder import _SCRIPT, _STYLESHEET

    stripped = re.sub(r"/\*.*?\*/", "", _STYLESHEET, flags=re.DOTALL)
    stripped = re.sub(r"url\([^)]*\)", "", stripped)
    selectors = [
        sel.strip()
        for sel in re.findall(r"([^{};]+)\{", stripped)
        if not sel.lstrip().startswith("@")
    ]
    css_classes = {cls for sel in selectors for cls in re.findall(r"\.([a-zA-Z0-9_-]+)", sel)}

    full_snapshot = _snapshot(
        unlimited=_entry(
            key="u",
            id="u",
            name="Unlimited",
            go_allowance="$∞",
            go_estimated_requests_per_5h="∞",
            go_plus_estimated_requests_per_5h="∞",
            last_trend="up",
            first_seen="2026-11-23",
            last_changed="2026-11-23",
            badges=["New", "Free", "Limited time"],
            opencode_url="https://opencode.ai/data/u",
            info_url="https://artificialanalysis.ai/models/u",
            epoch_url="https://epoch.ai/models/u",
            epoch_eci=158.48,
            pydantic_ai_score=84.6,
            pydantic_ai_combined_score=89.3,
            pydantic_ai_url="https://pydantic.dev/models/list/u/",
            pydantic_ai_checked="2026-11-23",
        ),
        top=_entry(
            key="t",
            id="t",
            name="Top",
            go_allowance="$200",
            last_trend="down",
            first_seen="2026-11-01",
            last_changed="2026-11-22",
            info_url="https://artificialanalysis.ai/models/t",
            badges=[],
        ),
        mid=_entry(key="m", id="m", name="Mid", go_allowance="$60", badges=[]),
        low=_entry(key="l", id="l", name="Low", go_allowance="$20", badges=[]),
        basic=_entry(key="b", id="b", name="Basic", go_allowance="$10", badges=[]),
        outside=_entry(
            key="o",
            id="o",
            name="Outside",
            providers=["opencode"],
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
        ),
    )
    full_snapshot["console_html_degraded"] = True
    full_history = [
        _history(
            timestamp="2026-11-01T08:00:00Z",
            note="Baseline snapshot",
            degraded=True,
            added=["u"],
            changed=[
                {"key": "u", "field": "go_allowance", "old": "$60", "new": "$∞"},
                {"key": "t", "field": "go_allowance", "old": "$500", "new": "$200"},
            ],
            removed=["gone"],
            names={"u": "Unlimited", "t": "Top", "gone": "Gone"},
        )
    ]
    settings = _settings(Path("/tmp/opencode/test-css-cov"))
    emitted_classes: set[str] = set()
    for snap, hist in ((full_snapshot, full_history), (_snapshot(), [])):
        soup = BeautifulSoup(build_page(snap, hist, settings), "html.parser")
        emitted_classes.update(
            cls for el in soup.find_all(class_=True) for cls in el.get("class", [])
        )
    for match in re.findall(r"(?:className\s*=|classList\.(?:add|toggle)\()\s*([^;\n)]+)", _SCRIPT):
        for token in re.findall(r"""['"]([a-z][a-zA-Z0-9-\s]+)['"]""", match):
            emitted_classes.update(token.split())
    unused_css = sorted(css_classes - emitted_classes)
    assert unused_css == [], f"Unused CSS classes in _STYLESHEET: {unused_css}"


def test_html_classes_follow_maintainable_css_and_glossary() -> None:
    import ast
    import io
    import re
    import tokenize

    from bs4 import BeautifulSoup

    settings = _settings(Path("/tmp/opencode/test-classes"))
    snapshot = _snapshot(
        listed=_entry(key="listed", id="listed", name="Go Alpha", last_trend="up"),
        changed=_entry(
            key="changed",
            id="changed",
            name="Changed",
            last_trend="down",
            first_seen="2026-11-23",
            last_changed="2026-11-23",
        ),
        outside=_entry(
            key="outside",
            id="outside",
            name="Outside Go",
            go_allowance=None,
            go_plus_allowance=None,
            go_estimated_requests_per_5h=None,
            go_plus_estimated_requests_per_5h=None,
            badges=[],
        ),
    )
    snapshot["console_html_degraded"] = True
    history = [
        _history(
            note="Snapshot note",
            degraded=True,
            added=["listed"],
            changed=[{"key": "changed", "field": "go_allowance", "old": "$60", "new": "$120"}],
            removed=["gone"],
            names={"listed": "Go Alpha", "changed": "Changed", "gone": "Gone"},
        )
    ]
    page = build_page(snapshot, history, settings)
    soup = BeautifulSoup(page, "html.parser")
    classes = {cls for el in soup.find_all(class_=True) for cls in el.get("class", [])}
    grammar = re.compile(r"^[a-z][a-zA-Z0-9]*(?:-[a-z][a-zA-Z0-9]*)*(?:--[a-z][a-zA-Z0-9]*)?$")
    project_root = Path(__file__).resolve().parents[1]
    avoided_terms: list[str] = []
    for line in (project_root / "GLOSSARY.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("_Avoid_:"):
            continue
        for raw_term in line.partition(":")[2].split(","):
            term = raw_term.split(" (", 1)[0].strip().rstrip(".")
            if term:
                avoided_terms.append(term)
    avoided_terms = list(dict.fromkeys(avoided_terms))
    assert avoided_terms

    def words(value: str) -> tuple[str, ...]:
        separated = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
        return tuple(re.findall(r"[a-z0-9]+", separated.casefold()))

    def identifier_drift(value: str) -> str | None:
        value_words = words(value)
        for start in range(len(value_words)):
            for end in range(start + 1, len(value_words) + 1):
                phrase = " ".join(value_words[start:end])
                if phrase in avoided_phrases:
                    return phrase
        return None

    avoided_phrases = {" ".join(words(term)) for term in avoided_terms if words(term)}
    phrase_terms = sorted(avoided_terms, key=len, reverse=True)
    prose_drift = re.compile(
        r"\b(?:"
        + "|".join(r"\s+".join(re.escape(part) for part in term.split()) for term in phrase_terms)
        + r")\b",
        re.IGNORECASE,
    )
    assert classes
    for cls in classes:
        assert grammar.match(cls), f"class {cls!r} breaks MaintainableCSS lowerCamelCase grammar"
        drifted = identifier_drift(cls)
        assert drifted is None, f"class {cls!r} uses drifted glossary term {drifted!r}"

    for tag in soup(["script", "style"]):
        tag.decompose()
    visible_text = soup.get_text(" ", strip=True)
    drifted_copy = prose_drift.search(visible_text)
    assert drifted_copy is None, (
        f"visible HTML copy uses drifted glossary term {drifted_copy.group(0)!r}"
    )

    source_files = [
        *sorted((project_root / "src").rglob("*.py")),
        *sorted((project_root / "tests").glob("test_*.py")),
    ]
    # The canonical Pydantic AI namespace may contain an avoided prose phrase;
    # those identifiers are the vocabulary, not drift.
    canonical_prefixes = ("pydantic_ai_", "test_pydantic_ai_")
    for source_file in source_files:
        text = source_file.read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            identifiers: list[str] = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                identifiers.append(node.name)
                docstring = ast.get_docstring(node, clean=False)
                if docstring:
                    drifted = prose_drift.search(docstring)
                    assert drifted is None, (
                        f"{source_file}:{node.lineno} docstring uses drifted "
                        f"glossary term {drifted.group(0)!r}"
                    )
            elif isinstance(node, ast.Module):
                docstring = ast.get_docstring(node, clean=False)
                if docstring:
                    drifted = prose_drift.search(docstring)
                    assert drifted is None, (
                        f"{source_file}:1 docstring uses drifted glossary term {drifted.group(0)!r}"
                    )
            elif isinstance(node, ast.Name):
                identifiers.append(node.id)
            elif isinstance(node, (ast.arg, ast.keyword)):
                if node.arg:
                    identifiers.append(node.arg)
            elif isinstance(node, ast.Attribute):
                identifiers.append(node.attr)
            for identifier in identifiers:
                if identifier.startswith(canonical_prefixes):
                    continue
                drifted = identifier_drift(identifier)
                assert drifted is None, (
                    f"{source_file}:{node.lineno} identifier {identifier!r} "
                    f"uses drifted glossary term {drifted!r}"
                )
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type != tokenize.COMMENT:
                continue
            drifted = prose_drift.search(token.string)
            assert drifted is None, (
                f"{source_file}:{token.start[0]} comment uses drifted "
                f"glossary term {drifted.group(0)!r}"
            )

    markdown_files = [
        project_root / "AGENTS.md",
        project_root / "CODING_STANDARDS.md",
        project_root / "README.md",
        *sorted((project_root / "docs").rglob("*.md")),
    ]
    for markdown_file in markdown_files:
        text = markdown_file.read_text(encoding="utf-8")
        text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        text = re.sub(r"`[^`\n]*`", "", text)
        drifted = prose_drift.search(text)
        assert drifted is None, f"{markdown_file} uses drifted glossary term {drifted.group(0)!r}"


def test_page_headings_follow_outline_and_reset_margins() -> None:
    import itertools
    import re

    from bs4 import BeautifulSoup

    from opencode_monitor.html_builder import _STYLESHEET

    settings = _settings(Path("/tmp/opencode/test-headings"))
    history = [
        _history(
            added=["a"],
            changed=[{"key": "b", "field": "go_allowance", "old": "$60", "new": "$120"}],
            removed=["c"],
            names={"a": "Model A", "b": "Model B", "c": "Model C"},
        )
    ]
    page = build_page(_snapshot(), history, settings)
    soup = BeautifulSoup(page, "html.parser")
    levels = [int(tag.name[1]) for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    assert levels and levels[0] == 1
    for prev, curr in itertools.pairwise(levels):
        assert curr <= prev + 1, f"heading level jumped from h{prev} to h{curr}"

    reset_block = re.search(r"@layer reset\s*\{(.*?)\n\}", _STYLESHEET, flags=re.DOTALL)
    assert reset_block is not None
    margin_reset = re.search(r"([^{}]+)\{\s*margin:\s*0;\s*\}", reset_block.group(1))
    assert margin_reset is not None
    reset_tags = {part.strip() for part in margin_reset.group(1).split(",")}
    for level in set(levels):
        assert f"h{level}" in reset_tags, (
            f"rendered <h{level}> is missing from @layer reset margin: 0"
        )


def test_disclosure_tables_stay_within_dom_and_containment_budget() -> None:
    import re

    from bs4 import BeautifulSoup

    from opencode_monitor.html_builder import _STYLESHEET

    assert _STYLESHEET.count("content-visibility:") == 1
    block = re.search(r"\.tableScroll\s*\{([^}]*)\}", _STYLESHEET)
    assert block is not None, "Missing CSS block for .tableScroll"
    assert "content-visibility: auto;" in block.group(1)
    assert "contain-intrinsic-size:" in block.group(1)

    settings = _settings(Path("/tmp/opencode/test-budget"))
    snapshot = _snapshot(
        standard=_entry(key="standard", id="standard", name="Standard", badges=["New"]),
        full=_entry(
            key="full",
            id="full",
            name="Full",
            badges=["New", "Free"],
            last_trend="up",
            info_url="https://artificialanalysis.ai/models/full",
            epoch_url="https://epoch.ai/models/full",
            opencode_url="https://opencode.ai/data/maker/full",
        ),
    )
    soup = BeautifulSoup(build_page(snapshot, [], settings), "html.parser")
    assert soup.select("table .linkIcon") == []
    by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="all-models-heading"] .modelTable tbody th')
    }
    assert len(by_name["Standard"].find_all(True)) <= 38
    assert len(by_name["Full"].find_all(True)) <= 45
    deal_by_name = {
        th.get_text(): th.find_parent("tr")
        for th in soup.select('[aria-labelledby="new-heading"] .modelTable tbody th')
    }
    assert len(deal_by_name["Standard"].find_all(True)) <= 32
    assert len(deal_by_name["Full"].find_all(True)) <= 39
