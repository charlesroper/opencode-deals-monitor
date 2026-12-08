"""Pydantic AI Model Registry enrichment.

This is the Pydantic AI model registry (the AI model catalogue), not the
Pydantic Python validation library.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from .fetcher import fetch_text
from .models import ModelEntry, Snapshot, normalise_key

PAGE_LIMIT = 200
API_PARAMS = {
    "intent": "find Pydantic AI registry scores for tracked OpenCode Go models",
    "stack": "python,httpx",
    "harness": "opencode-deals-monitor CLI",
}
_SUFFIXES = re.compile(r"(?:-(?:free|contributor))+$")


class PydanticAIError(Exception):
    """Raised when the registry cannot be fetched or parsed."""


@dataclass(frozen=True, slots=True)
class PydanticAIModel:
    """One model from the Pydantic AI Model Registry."""

    slug: str
    name: str
    score: float | None
    combined_score: float | None


def _rounded_benchmark(bench: dict[str, Any], key: str) -> float | None:
    """Round a benchmark to one decimal place; ignore missing, invalid or non-finite values."""
    value = bench.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        if math.isfinite(number):
            return round(number, 1)
    return None


def parse_pydantic_ai_model(raw: Any) -> PydanticAIModel | None:
    """Parse one registry model, or None when the required slug or name is missing."""
    if not isinstance(raw, dict):
        return None
    slug = raw.get("slug")
    name = raw.get("name")
    if not isinstance(slug, str) or not slug or not isinstance(name, str) or not name:
        return None
    bench = raw.get("bench")
    bench = bench if isinstance(bench, dict) else {}
    return PydanticAIModel(
        slug=slug,
        name=name,
        score=_rounded_benchmark(bench, "index"),
        combined_score=_rounded_benchmark(bench, "pydantic_ai"),
    )


def _page_url(base_url: str, offset: int) -> str:
    query = urlencode({**API_PARAMS, "limit": PAGE_LIMIT, "offset": offset})
    return f"{base_url}?{query}"


def fetch_pydantic_ai_models(
    *, client: httpx.Client | None = None, base_url: str
) -> list[PydanticAIModel]:
    """Fetch every registry page, or raise without returning a partial set."""
    models: dict[str, PydanticAIModel] = {}
    offset = 0
    total: int | None = None
    while total is None or offset < total:
        try:
            payload = json.loads(fetch_text(_page_url(base_url, offset), client=client))
        except ValueError as exc:
            raise PydanticAIError(f"invalid registry JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise PydanticAIError("Pydantic AI registry payload is not a JSON object")
        raw_models = payload.get("models")
        if not isinstance(raw_models, list):
            raise PydanticAIError("Pydantic AI registry payload has no models list")
        raw_total = payload.get("total")
        page_total = raw_total if type(raw_total) is int and raw_total >= 0 else None
        if page_total is not None:
            total = page_total
        for raw in raw_models:
            model = parse_pydantic_ai_model(raw)
            if model is not None:
                models[model.slug] = model
        if not raw_models:
            if total is not None and offset < total:
                raise PydanticAIError("Pydantic AI registry returned an incomplete page set")
            break
        offset += len(raw_models)
        if page_total is None and len(raw_models) < PAGE_LIMIT:
            break
    if not models:
        raise PydanticAIError("Pydantic AI registry returned no models")
    if total is not None and len(models) != total:
        raise PydanticAIError(
            f"Pydantic AI registry returned {len(models)} models, expected {total}"
        )
    return list(models.values())


def pydantic_ai_url(slug: str) -> str:
    """Public registry page for one model."""
    return f"https://pydantic.dev/models/list/{slug}/"


class PydanticAIIndex:
    """Registry lookup ordered by match strength."""

    def __init__(self, models: list[PydanticAIModel]) -> None:
        self.by_slug: dict[str, PydanticAIModel] = {model.slug: model for model in models}
        self.by_name: dict[str, list[PydanticAIModel]] = {}
        for model in models:
            self.by_name.setdefault(normalise_key(model.name), []).append(model)

    def match(self, entry: ModelEntry) -> PydanticAIModel | None:
        """Exact canonical ID, exact stripped local ID, then a unique normalised name."""
        canonical = entry.get("canonical_model_id")
        if canonical:
            hit = self.by_slug.get(canonical.split("/", 1)[-1])
            if hit is not None:
                return hit
        local_id = _SUFFIXES.sub("", entry["id"])
        hit = self.by_slug.get(local_id)
        if hit is not None:
            return hit
        hits = self.by_name.get(normalise_key(entry["name"]), [])
        return hits[0] if len(hits) == 1 else None


def pydantic_ai_score_collapse(snapshot: Snapshot, models: list[PydanticAIModel]) -> str | None:
    """Warn when a successful registry set would erase most cached Pydantic AI scores."""
    index = PydanticAIIndex(models)
    entries = list(snapshot["models"].values())
    previous = sum(1 for entry in entries if entry.get("pydantic_ai_score") is not None)
    new = sum(
        1
        for entry in entries
        if (match := index.match(entry)) is not None and match.score is not None
    )
    if previous and new * 2 < previous:
        return (
            f"Pydantic AI registry returned {new} scores, down from {previous}; "
            "keeping previous values"
        )
    return None


def enrich_pydantic_ai_snapshot(
    snapshot: Snapshot, models: list[PydanticAIModel], check_date: str
) -> bool:
    """Set Pydantic AI fields on every entry; return True when a score or URL changed.

    ``check_date`` is written only to entries whose Pydantic AI values changed, so
    a quiet recheck does not move the date or force a publish. It stays ``None``
    until a model first gets a score, combined score or registry URL.
    """
    index = PydanticAIIndex(models)
    changed = False
    for entry in snapshot["models"].values():
        match = index.match(entry)
        score = match.score if match else None
        combined_score = match.combined_score if match else None
        url = pydantic_ai_url(match.slug) if match else None
        entry_changed = (
            entry.get("pydantic_ai_score") != score
            or entry.get("pydantic_ai_combined_score") != combined_score
            or entry.get("pydantic_ai_url") != url
        )
        if entry_changed:
            changed = True
            entry["pydantic_ai_checked"] = check_date
        entry["pydantic_ai_score"] = score
        entry["pydantic_ai_combined_score"] = combined_score
        entry["pydantic_ai_url"] = url
    return changed
