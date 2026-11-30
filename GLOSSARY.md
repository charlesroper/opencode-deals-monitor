# OpenCode Go Deals Monitor

Tracks OpenCode Go model allowances, promotional badges, and pricing changes from `models.dev` and the OpenCode Go console, and publishes a static status page, Atom feed, and JSON snapshot.

## Language

**Go model**:
A tracked model listed on the OpenCode Go console with a Go allowance, Go Plus allowance, or promotional badge.
_Avoid_: Curated model, listed model, available model

**Not in Go**:
A tracked model present in `models.dev` that is not a **Go model** (no Go allowance, Go Plus allowance, or promotional badge on the Go console).
_Avoid_: Unlisted model, unavailable model, uncurated model

**Disclosure**:
A collapsible section on the status page that holds one model table (`New`, `Free models`, `Limited time`, or `All tracked models`).
_Avoid_: Panel, accordion, drawer

**Go filter**:
The status-page toggle (`Hide models not in Go`) that controls whether **Not in Go** models appear in tables.
_Avoid_: Unavailable filter, row filter
