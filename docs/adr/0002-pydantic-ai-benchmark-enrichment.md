> Superseded by [ADR 0004](0004-arena-and-epoch-eci-benchmark-enrichment.md).

# Pydantic AI benchmark enrichment

## Context

OpenCode Go deal tracking already publishes allowances, Estimated requests, prices and promotional badges. Pydantic AI registry scores are useful context for choosing between models, but they come from a separate source that changes independently of the deal data. The Pydantic AI Model Registry exposes an unauthenticated, paginated list endpoint with a 0–100 Intelligence Index, a Pydantic AI Combined score and a public page per model. Pydantic AI is the AI model registry, not the Pydantic Python validation library.

Two behaviours needed deciding: whether Pydantic AI registry score movements belong in **Recent changes**, and how often to refresh them. Putting them in **Recent changes** would mix model re-evaluations with allowance and price events. Refreshing only when a deal changes would leave the displayed scores stale for weeks.

## Decision

- Fetch the registry on every normal monitor run, and publish the status page when a score or registry URL changes even if no deal field changed.
- Keep `pydantic_ai_score` and `pydantic_ai_combined_score` out of the tracked fields. They are display metadata, not **Change entries**, so they do not affect **Recent changes**, the Atom feed, `last_changed` or trend arrows.
- Match exact signals in order: the model part of `canonical_model_id`, the local `id` with `-free` and `-contributor` suffixes removed, then a normalised name only when exactly one registry model has it. Do not add an alias map yet; the unmatched-model report is `docs/agents/pydantic-ai-match-report.md`, regenerated with `scripts/pydantic_ai_report.py`.
- A failed page, malformed payload, empty registry or network error aborts the refresh and keeps the previous values and `pydantic_ai_checked` date. A successful response whose scored count collapses by more than half is treated the same way. Partial pages are never applied.

## Consequences

A score-only change deploys the page and updates `data/state.json` without adding a **Change entry**. If the registry cannot be reached for several runs, the page keeps the last good scores and their check date. Adding Pydantic AI registry score movements to **Recent changes** later means adding the two fields to the tracked set, defining that higher is better, and labelling them in the feed and page.
