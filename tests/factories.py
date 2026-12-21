"""Shared ModelEntry test factory."""

from __future__ import annotations

from opencode_monitor.models import ModelEntry


def make_entry(**overrides: object) -> ModelEntry:
    """Return a complete ModelEntry with test defaults, then apply overrides."""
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
    return {**base, **overrides}
