"""Arena score enrichment from Arena.ai's Code Arena leaderboard."""

from __future__ import annotations

import json
import math
import re
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import duckdb
import httpx

from .fetcher import fetch_bytes, fetch_text
from .models import ModelEntry, Snapshot, strip_model_suffixes

ARENA_LEADERBOARD_URL = "https://arena.ai/leaderboard/code/webdev"
SITEMAP_MODEL_PREFIX = "https://arena.ai/leaderboard/code/webdev/models/"
_QUALIFIER = re.compile(r"\([^()]*\)")
_SITEMAP_ID = re.compile(r"-[a-z0-9]{4}$")
_BUILD_VERSION = re.compile(r"^(?P<base>.+?)-(?P<version>\d{4})$")
_ARENA_DATE = re.compile(r"^(?P<base>.+?)-(?P<date>\d{8})$")


class ArenaError(Exception):
    """Raised when Arena data cannot be fetched, parsed or validated."""


@dataclass(frozen=True, slots=True)
class ArenaModel:
    """One overall Code Arena model row."""

    name: str
    rating: float


def normalise_arena_name(value: str) -> str:
    """Lowercase, strip parenthesised qualifiers and collapse punctuation to spaces."""
    stripped = _QUALIFIER.sub(" ", value.casefold())
    return re.sub(r"[^a-z0-9]+", " ", stripped).strip()


def strip_qualifiers(value: str) -> str:
    """Drop parenthesised qualifiers from an Arena model name."""
    return _QUALIFIER.sub(" ", value).strip()


def has_qualifier(value: str) -> bool:
    """True when an Arena model name contains a parenthesised qualifier."""
    return _QUALIFIER.search(value) is not None


def arena_slug(value: str) -> str:
    """Deterministic sitemap slug for an Arena model name."""
    lowered = value.casefold().replace("(", "").replace(")", "")
    return re.sub(r"[^a-z0-9.]+", "-", lowered).strip("-")


def parse_arena_sitemap(xml_text: str) -> list[str]:
    """Code Arena model page URLs listed in the Arena model sitemap."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ArenaError(f"invalid Arena sitemap XML: {exc}") from exc
    urls: list[str] = []
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "loc" or not element.text:
            continue
        loc = element.text.strip()
        if loc.startswith(SITEMAP_MODEL_PREFIX) and loc not in urls:
            urls.append(loc)
    return urls


def fetch_arena_sitemap(*, client: httpx.Client | None = None, url: str) -> list[str]:
    """Fetch and parse Arena's model sitemap."""
    return parse_arena_sitemap(fetch_text(url, client=client))


def _validate_overall_rows(rows: list[tuple[object, object]]) -> list[ArenaModel]:
    models: list[ArenaModel] = []
    for raw_name, raw_rating in rows:
        if not isinstance(raw_name, str) or not raw_name.strip():
            continue
        if isinstance(raw_rating, bool) or not isinstance(raw_rating, (int, float)):
            continue
        rating = float(raw_rating)
        if not math.isfinite(rating):
            continue
        models.append(ArenaModel(name=raw_name.strip(), rating=rating))
    if not models:
        raise ArenaError("Arena Code Arena returned no scored models")
    models.sort(key=lambda model: (model.name, model.rating))
    return models


def fetch_arena_models(
    *,
    client: httpx.Client | None = None,
    tree_url: str,
    resolve_url: str,
) -> list[ArenaModel]:
    """Fetch the latest Code Arena overall scores from the Hugging Face dataset."""
    try:
        listing = json.loads(fetch_text(tree_url, client=client))
    except ValueError as exc:
        raise ArenaError(f"invalid Arena dataset listing JSON: {exc}") from exc
    if not isinstance(listing, list):
        raise ArenaError("Arena dataset listing is not a JSON list")
    parquet_paths: list[str] = []
    for entry in listing:
        if not isinstance(entry, dict):
            continue
        if entry.get("type", "file") != "file":
            continue
        path = entry.get("path")
        if not isinstance(path, str) or not path:
            continue
        filename = path.rsplit("/", 1)[-1]
        if filename.startswith("latest") and filename.endswith(".parquet"):
            parquet_paths.append(path)
    if not parquet_paths:
        raise ArenaError("Arena dataset listing has no latest Parquet files")

    with tempfile.TemporaryDirectory(prefix="arena-") as tmp:
        local_paths: list[str] = []
        for index, path in enumerate(sorted(parquet_paths)):
            parquet_url = f"{resolve_url.rstrip('/')}/{path.lstrip('/')}"
            payload = fetch_bytes(parquet_url, client=client)
            local_path = Path(tmp) / f"part-{index}.parquet"
            local_path.write_bytes(payload)
            local_paths.append(str(local_path))
        try:
            with duckdb.connect() as con:
                rows = con.execute(
                    "SELECT model_name, rating FROM read_parquet(?) WHERE category = 'overall'",
                    [local_paths],
                ).fetchall()
        except duckdb.Error as exc:
            raise ArenaError(f"invalid Arena Parquet payload: {exc}") from exc
    return _validate_overall_rows(rows)


class ArenaIndex:
    """Deterministic Arena match and sitemap URL lookup."""

    def __init__(self, models: list[ArenaModel], sitemap_urls: list[str]) -> None:
        self.models = list(models)
        self.sitemap: dict[str, list[str]] = {}
        for url in sitemap_urls:
            path = url.rstrip("/").rsplit("/", 1)[-1].casefold()
            base_slug = _SITEMAP_ID.sub("", path)
            self.sitemap.setdefault(base_slug, []).append(url)

    def url_for(self, model: ArenaModel) -> str:
        matches = self.sitemap.get(arena_slug(model.name), [])
        if len(matches) == 1:
            return matches[0]
        return ARENA_LEADERBOARD_URL

    def match(self, entry: ModelEntry) -> ArenaModel | None:
        keys = {
            normalise_arena_name(entry["name"]),
            normalise_arena_name(strip_model_suffixes(entry["id"])),
        }
        canonical = entry.get("canonical_model_id")
        base_and_version: tuple[str, str] | None = None
        if canonical:
            model_part = canonical.split("/", 1)[-1]
            keys.add(normalise_arena_name(model_part))
            version = _BUILD_VERSION.match(model_part)
            if version:
                base_and_version = (normalise_arena_name(version["base"]), version["version"])
        keys.discard("")

        candidates = [model for model in self.models if normalise_arena_name(model.name) in keys]
        if not candidates and base_and_version is not None:
            base_key, version_digits = base_and_version
            for model in self.models:
                arena_date = _ARENA_DATE.match(strip_qualifiers(model.name))
                if arena_date is None:
                    continue
                if normalise_arena_name(arena_date["base"]) != base_key:
                    continue
                if arena_date["date"].endswith(version_digits):
                    candidates.append(model)
        if not candidates:
            return None
        unqualified = [model for model in candidates if not has_qualifier(model.name)]
        pool = unqualified or candidates
        return min(pool, key=lambda model: (-model.rating, model.name))


def arena_score_collapse(snapshot: Snapshot, models: list[ArenaModel]) -> str | None:
    """Warn when a successful Arena fetch would erase most cached scores."""
    index = ArenaIndex(models, [])
    entries = list(snapshot["models"].values())
    previous = sum(1 for entry in entries if entry.get("arena_rating") is not None)
    new = sum(
        1
        for entry in entries
        if (match := index.match(entry)) is not None and match.rating is not None
    )
    if previous and new * 2 < previous:
        return (
            f"Arena Code Arena returned {new} scores, down from {previous}; keeping previous values"
        )
    return None


def enrich_arena_snapshot(
    snapshot: Snapshot,
    models: list[ArenaModel],
    sitemap_urls: list[str],
    check_date: str,
) -> bool:
    """Set Arena fields on every entry; return True when a rating or URL changed.

    ``check_date`` is written only to entries whose Arena values changed, so
    a quiet recheck does not move the date or force a publish.
    """
    index = ArenaIndex(models, sitemap_urls)
    changed = False
    for entry in snapshot["models"].values():
        match = index.match(entry)
        rating = match.rating if match else None
        url = index.url_for(match) if match else None
        if entry.get("arena_rating") != rating or entry.get("arena_url") != url:
            changed = True
            entry["arena_checked"] = check_date
        entry["arena_rating"] = rating
        entry["arena_url"] = url
    return changed
