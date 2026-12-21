"""Dataclasses, TypedDicts, and shared normalisation for snapshots and diffs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, NotRequired, TypedDict
from urllib.parse import quote_plus

ESTIMATED_REQUEST_FIELDS = (
    "go_estimated_requests_per_5h",
    "go_plus_estimated_requests_per_5h",
)


def normalise_key(value: str) -> str:
    """Normalise a model name or ID for joining sources.

    Lowercases and strips punctuation and whitespace so that
    ``GLM-5.3-Flash`` and ``glm-5.3-flash`` both become ``glm53flash``.
    """
    lowered = value.casefold()
    stripped = re.sub(r"[^a-z0-9]+", "", lowered)
    return stripped


_MODEL_SUFFIXES = re.compile(r"(?:-(?:free|contributor))+$")


def strip_model_suffixes(value: str) -> str:
    """Drop trailing ``-free``/``-contributor`` suffixes from a local model ID."""
    return _MODEL_SUFFIXES.sub("", value)


def numeric_plan_value(value: str | None) -> float:
    """Numeric value for a monthly allowance or request estimate; ``∞`` is infinite."""
    if value is None:
        return float("-inf")
    if "∞" in value:
        return float("inf")
    digits = value.replace("$", "").replace(",", "")
    try:
        return float(digits)
    except ValueError:
        return float("-inf")


BRAVE_AI_URL_PREFIX = "https://search.brave.com/ask?q="
# udm=50 selects Google AI Mode.
GOOGLE_AI_URL_PREFIX = "https://www.google.com/search?udm=50&q="


def _research_prompt(name: str) -> str:
    return (
        f"What is {name}? Summarise OpenCode announcements and changelog "
        "notes, plus wider context window, pricing, coding benchmarks and "
        "broad community opinion. Cite sources."
    )


def brave_ai_url(name: str) -> str:
    """Brave Ask research link for a model without a verified review page.

    Opens Ask with the existing prompt for a summary grounded in search results.
    """
    return BRAVE_AI_URL_PREFIX + quote_plus(_research_prompt(name))


def google_ai_url(name: str) -> str:
    """Google AI Mode research link, sharing the Brave Ask prompt verbatim."""
    return GOOGLE_AI_URL_PREFIX + quote_plus(_research_prompt(name))


def _model_slug(name: str) -> str:
    """URL slug shared by review sites: lowercased, dots and spaces dashed."""
    slug = name.casefold().replace(".", "-")
    return re.sub(r"[^a-z0-9]+", "-", slug).strip("-")


def artificial_analysis_url(name: str) -> str:
    """Artificial Analysis page URL for a model display name."""
    return f"https://artificialanalysis.ai/models/{_model_slug(name)}"


def epoch_ai_url(name: str) -> str:
    """Epoch AI model page URL for a model display name."""
    return f"https://epoch.ai/models/{_model_slug(name)}"


def opencode_model_url(canonical_model_id: str | None) -> str | None:
    """OpenCode model page URL from a models.dev canonical id.

    ``deepseek/deepseek-v4.1-flash`` becomes
    ``opencode.ai/data/deepseek/deepseek-v4-1-flash``.
    """
    if not canonical_model_id:
        return None
    org, _, model = canonical_model_id.partition("/")
    if not org or not model:
        return None
    return f"https://opencode.ai/data/{_model_slug(org)}/{_model_slug(model)}"


@dataclass(frozen=True, slots=True)
class ApiModel:
    """A model parsed from models.dev/api.json."""

    key: str
    id: str
    name: str
    canonical_model_id: str | None
    providers: tuple[str, ...]
    context_limit: int | None
    output_limit: int | None
    input_cost_per_m: float | None
    output_cost_per_m: float | None
    is_free: bool
    is_deprecated: bool


@dataclass(frozen=True, slots=True)
class ConsoleModel:
    """A model parsed from the OpenCode Go console page."""

    key: str
    name: str
    go_allowance: str | None
    go_plus_allowance: str | None
    go_estimated_requests_per_5h: str | None
    go_plus_estimated_requests_per_5h: str | None
    badges: tuple[str, ...]
    is_free: bool


class ModelEntry(TypedDict):
    """One model in the merged snapshot (data/state.json and public/deals.json)."""

    key: str
    id: str
    name: str
    canonical_model_id: str | None
    providers: list[str]
    context_limit: int | None
    output_limit: int | None
    input_cost_per_m: float | None
    output_cost_per_m: float | None
    go_allowance: str | None
    go_plus_allowance: str | None
    go_estimated_requests_per_5h: str | None
    go_plus_estimated_requests_per_5h: str | None
    badges: list[str]
    is_free: bool
    is_deprecated: bool
    first_seen: str
    allowance_since: str | None
    last_changed: str | None
    last_trend: str | None
    info_url: str | None
    info_checked: str | None
    epoch_url: str | None
    epoch_url_checked: str | None
    epoch_eci: float | None
    epoch_checked: str | None
    opencode_url: str | None
    opencode_checked: str | None
    arena_rating: float | None
    arena_url: str | None
    arena_checked: str | None


def is_go_provider_model(entry: ModelEntry) -> bool:
    """True for a model in the opencode-go provider that is not a Deprecated model."""
    return not entry.get("is_deprecated") and "opencode-go" in entry["providers"]


def is_go_model(entry: ModelEntry) -> bool:
    """True for a Go model: in the opencode-go provider, or on the Go console with
    an allowance, estimate, or badge. A Deprecated model is never a Go model."""
    if entry.get("is_deprecated"):
        return False
    return bool(
        is_go_provider_model(entry)
        or entry["badges"]
        or entry["go_allowance"] is not None
        or entry["go_plus_allowance"] is not None
        or entry.get("go_estimated_requests_per_5h") is not None
        or entry.get("go_plus_estimated_requests_per_5h") is not None
    )


class Snapshot(TypedDict):
    """The merged snapshot written to data/state.json and public/deals.json."""

    updated_at: str
    console_html_verified_at: str | None
    console_html_degraded: bool
    models: dict[str, ModelEntry]


@dataclass(frozen=True, slots=True)
class Change:
    """A single tracked-field change between two snapshots."""

    key: str
    field: str
    old: Any
    new: Any


@dataclass(frozen=True, slots=True)
class DiffResult:
    """Diff between the previous and current snapshot."""

    added: list[str] = field(default_factory=list)
    changed: list[Change] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not self.added and not self.changed and not self.removed


class HistoryEntry(TypedDict):
    """One diff event in data/history.json and the Atom feed."""

    id: str
    timestamp: str
    title: str
    added: list[str]
    changed: list[dict[str, Any]]
    removed: list[str]
    degraded: bool
    note: str
    names: dict[str, str]
    # Starting tracked-field values per started model key. Absent on entries
    # recorded before this was stored; renderers fall back to current values.
    starting_values: NotRequired[dict[str, dict[str, Any]]]
