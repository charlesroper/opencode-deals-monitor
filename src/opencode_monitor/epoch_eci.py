"""Epoch ECI enrichment from Epoch AI's official ECI CSV."""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass

import httpx

from .fetcher import fetch_text
from .models import ModelEntry, Snapshot, strip_model_suffixes

EPOCH_ECI_URL = "https://epoch.ai/eci"
_QUALIFIER = re.compile(r"\([^()]*\)")
_PARAMETER_SPEC = re.compile(r"-\d+(?:\.\d+)?[bmt](?:-[a-z0-9]+)*$", re.IGNORECASE)


class EpochECIError(Exception):
    """Raised when Epoch ECI data cannot be fetched, parsed or validated."""


@dataclass(frozen=True, slots=True)
class EpochModel:
    """One scored model row from Epoch AI's ECI CSV."""

    name: str
    eci: float


def normalise_epoch_name(value: str) -> str:
    """Lowercase, strip parenthesised qualifiers and collapse punctuation to spaces."""
    stripped = _QUALIFIER.sub(" ", value.casefold())
    return re.sub(r"[^a-z0-9]+", " ", stripped).strip()


def parse_epoch_eci_csv(text: str) -> list[EpochModel]:
    """Parse scored Epoch ECI rows, skipping non-finite or incomplete rows."""
    models: list[EpochModel] = []
    try:
        reader = csv.DictReader(io.StringIO(text.removeprefix("\ufeff")), strict=True)
        fieldnames = reader.fieldnames or []
        if "Model" not in fieldnames or "eci" not in fieldnames:
            raise EpochECIError("Epoch ECI CSV is missing Model or eci columns")
        for row in reader:
            raw_name = row.get("Model")
            raw_eci = row.get("eci")
            if not isinstance(raw_name, str) or not raw_name.strip():
                continue
            if not isinstance(raw_eci, str) or not raw_eci.strip():
                continue
            try:
                eci = float(raw_eci)
            except ValueError:
                continue
            if not math.isfinite(eci):
                continue
            models.append(EpochModel(name=raw_name.strip(), eci=eci))
    except csv.Error as exc:
        raise EpochECIError(f"invalid Epoch ECI CSV: {exc}") from exc
    if not models:
        raise EpochECIError("Epoch ECI CSV returned no scored models")
    models.sort(key=lambda model: (model.name, model.eci))
    return models


def fetch_epoch_models(*, client: httpx.Client | None = None, url: str) -> list[EpochModel]:
    """Fetch and parse Epoch AI's ECI CSV."""
    return parse_epoch_eci_csv(fetch_text(url, client=client))


def _best_match(matches: list[EpochModel]) -> EpochModel:
    """Prefer an unqualified row, then the highest ECI, then the name."""
    unqualified = [model for model in matches if not _QUALIFIER.search(model.name)]
    pool = unqualified or matches
    return min(pool, key=lambda model: (-model.eci, model.name))


class EpochIndex:
    """Deterministic Epoch ECI lookup."""

    def __init__(self, models: list[EpochModel]) -> None:
        self.models = list(models)
        self.by_name: dict[str, list[EpochModel]] = {}
        self.by_vendor_dropped: dict[str, list[EpochModel]] = {}
        for model in self.models:
            key = normalise_epoch_name(model.name)
            if not key:
                continue
            self.by_name.setdefault(key, []).append(model)
            tokens = key.split()
            if len(tokens) > 1:
                self.by_vendor_dropped.setdefault(" ".join(tokens[1:]), []).append(model)

    def _entry_keys(self, entry: ModelEntry) -> tuple[list[str], list[str]]:
        exact: list[str] = []
        canonical = entry.get("canonical_model_id")
        stripped: list[str] = []
        if canonical:
            model_part = canonical.split("/", 1)[-1]
            exact.append(normalise_epoch_name(model_part))
            exact.append(normalise_epoch_name(canonical))
            parameter_stripped = _PARAMETER_SPEC.sub("", model_part)
            if parameter_stripped != model_part:
                stripped.append(normalise_epoch_name(parameter_stripped))
        exact.append(normalise_epoch_name(strip_model_suffixes(entry["id"])))
        exact.append(normalise_epoch_name(entry["name"]))
        return [key for key in dict.fromkeys(exact) if key], [
            key for key in dict.fromkeys(stripped) if key
        ]

    def match(self, entry: ModelEntry) -> EpochModel | None:
        exact_keys, stripped_keys = self._entry_keys(entry)
        for table, keys in (
            (self.by_name, exact_keys),
            (self.by_name, stripped_keys),
            (self.by_vendor_dropped, exact_keys),
            (self.by_vendor_dropped, stripped_keys),
        ):
            for key in keys:
                if matches := table.get(key):
                    return _best_match(matches)
        return None


def epoch_eci_collapse(snapshot: Snapshot, models: list[EpochModel]) -> str | None:
    """Warn when a successful Epoch ECI fetch would erase most cached scores."""
    index = EpochIndex(models)
    entries = list(snapshot["models"].values())
    previous = sum(1 for entry in entries if entry.get("epoch_eci") is not None)
    new = sum(
        1
        for entry in entries
        if (match := index.match(entry)) is not None and match.eci is not None
    )
    if previous and new * 2 < previous:
        return f"Epoch ECI returned {new} scores, down from {previous}; keeping previous values"
    return None


def enrich_epoch_snapshot(snapshot: Snapshot, models: list[EpochModel], check_date: str) -> bool:
    """Set Epoch ECI fields on every entry; return True when a score changed.

    ``check_date`` is written only to entries whose Epoch ECI value changed, so
    a quiet recheck does not move the date or force a publish.
    """
    index = EpochIndex(models)
    changed = False
    for entry in snapshot["models"].values():
        match = index.match(entry)
        eci = match.eci if match else None
        if entry.get("epoch_eci") != eci:
            changed = True
            entry["epoch_checked"] = check_date
        entry["epoch_eci"] = eci
    return changed
