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
The status-page toggle (`Show models not in Go`) that controls whether **Not in Go** models appear in tables.
_Avoid_: Unavailable filter, row filter

**Model started**:
A tracked model appearing for the first time in a snapshot, whether a **Go model** or **Not in Go**.
_Avoid_: New model (reserved for the `New` **Disclosure**)

**Model ended**:
A tracked model that is no longer present in the latest snapshot.
_Avoid_: Removed model, deleted model

**Recent changes**:
The reverse-chronological log of **Change entries** published on the status page.
_Avoid_: Changelog, history log

**Change entry**:
A timestamped record of **Model started** events, **Model ended** events, and tracked-field updates between two snapshots, published in **Recent changes** and the Atom feed.
_Avoid_: Changelog entry, diff entry, history item
