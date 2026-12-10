# Go model membership follows the models.dev provider, with a Deprecated model carve-out

A free model listed in `models.dev`'s `opencode-go` provider but absent from the Go console allowance table (e.g. Muse Ember 1.1 Free) was classified Not in Go and hidden by the Go filter, so Go model membership now follows `opencode-go` provider presence — unioned with the previous console allowance/estimate/badge evidence — while a **Deprecated model** in `models.dev` is never a Go model, and a free Go model with no console allowance infers unlimited (`∞`) Go and Go Plus allowances and Estimated requests. This matches reality: the Go console table omits free-tier rows, but `status: "deprecated"` in `models.dev` reliably marks models that are not selectable in OpenCode.

## Considered Options

- Console-allowance-only membership (the previous rule): rejected because it misclassifies every free Go model the console does not list with an allowance.
- A free-only provider patch: rejected because paid provider-only models would need a second, divergent rule.
- Excluding Deprecated models at ingestion: rejected because it would drop ~76 tracked models in one churn event and erase their history if a status later flips back.

## Consequences

- `status` from `models.dev` is ingested as `is_deprecated` (deprecated in any provider counts), and deprecation flips are tracked change events: becoming a Deprecated model counts against the reader, restoration favours them.
- The first run after this change emits one-off change events for models whose allowances are newly inferred (allowance `None → ∞`), which then age out of Recently changed.
- A non-deprecated provider-only model with no console allowance now shows as a Go model with `—` allowance cells until/unless the console lists it.
- Inference derives from `models.dev` (free, in the `opencode-go` provider, not deprecated), so it also applies when the Go console scrape is degraded; carried-forward and Console-supplied values are never overwritten, and each allowance or estimate field is filled only when empty.
