# OpenCode Go Deals Monitor

Tracks OpenCode Go model allowances, Estimated requests, promotional badges, pricing changes and Pydantic AI registry scores from `models.dev`, the OpenCode Go console and the Pydantic AI Model Registry, and publishes a static status page, Atom feed and JSON snapshot.

## Language

**Go model**:
A tracked model in the `opencode-go` provider in `models.dev` that is not a **Deprecated model**, or listed on the OpenCode Go console with a Go allowance, Go Plus allowance, **Estimated requests** or promotional badge.
_Avoid_: Curated model, listed model, available model

**Not in Go**:
A tracked model that is not a **Go model** — absent from the `opencode-go` provider and the Go console allowance listing, or a **Deprecated model**.
_Avoid_: Unlisted model, uncurated model

**Deprecated model**:
A tracked model marked `deprecated` in `models.dev`. A **Deprecated model** is not selectable in OpenCode, whatever provider lists it.
_Avoid_: Removed model, unavailable model

**Arena score**:
A tracked model's Code Arena (`webdev`, `overall`) rating from Arena.ai's leaderboard dataset, stored as `arena_rating` and shown rounded to a whole number. A tracked model with no Arena match has no Arena score.
_Avoid_: Arena ELO, benchmark score

**Pydantic AI**:
The AI model registry and benchmark suite. It is not the Pydantic Python validation library.
_Avoid_: Pydantic without AI, Pydantic library

**Pydantic AI registry score**:
The Pydantic AI Model Registry's 0–100 Intelligence Index for a tracked model, shown to one decimal place. A tracked model with no registry match or no index has no Pydantic AI registry score.
_Avoid_: Benchmark score, AI score, model score, Pydantic score

**Pydantic AI Combined score**:
The Pydantic AI Model Registry's mean of its six Pydantic AI benchmarks, shown beneath the **Pydantic AI registry score** as a secondary figure. It is not part of the Intelligence Index.
_Avoid_: Pydantic AI score, combined benchmark

**Estimated requests**:
The estimated number of requests included with Go or Go Plus for a **Go model** in a five-hour window, rather than observed usage or requests remaining.
_Avoid_: Request count, five-hour usage, requests remaining

**Request bar pair**:
The stacked Go and Go Plus bars that compare one model's **Estimated requests**, displayed alongside their exact figures.
_Avoid_: Usage meter, progress bar, requests-remaining chart

**Shared request maximum**:
The largest finite **Estimated requests** value across all models and both plans in the current snapshot. `∞` and missing values do not contribute.
_Avoid_: Chart maximum, page maximum

**Disclosure**:
A collapsible section on the status page that holds a model table (`New models`, `Free models`, `Limited time` or `All tracked models`) or **Recent changes**.
_Avoid_: Panel, accordion, drawer

**Table key**:
The key inside the sticky controls bar above the **Disclosures** that explains **Request bar pairs**, **Last 7 days** flags, **Heat tiers** and **Trend** markers.
_Avoid_: Legend bar, colour guide

**Go filter**:
The status-page toggle (`Show models not in Go`) that controls whether **Not in Go** models appear in tables.
_Avoid_: Unavailable filter, row filter

**Research search**:
The selectable anonymous AI search behind the status page research links. Its values are Brave Ask and Google AI Mode.
_Avoid_: Anonymous AI search, AI search provider, search engine

**Provider listing**:
A model entry under one provider in `models.dev`, identified by its provider model ID. A Console row joins to a Provider listing.
_Avoid_: Provider entry, model slot

**Model identity**:
A tracked model's Provider listing together with its canonical model version. A change of canonical model version ends the previous tracked model and starts a new one; a display-name change updates the same tracked model.
_Avoid_: Versioned ID

**Tracked field**:
A model attribute compared between snapshots: Go allowance, Go Plus allowance, **Estimated requests**, input and output prices, free tier, deprecation, badges, display name and canonical model identifier.
_Avoid_: Watched field, changed field

**Model started**:
A tracked model appearing for the first time in a snapshot, whether a **Go model** or **Not in Go**. Its **Change entry** shows its starting **Tracked field** values.
_Avoid_: New model (reserved for the `New models` **Disclosure**)

**Model ended**:
A tracked model that is no longer present in the latest snapshot.
_Avoid_: Removed model, deleted model

**Recent changes**:
The reverse-chronological log of **Change entries** published on the status page.
_Avoid_: Changelog, history log

**Change entry**:
A timestamped record of **Model started** events, **Model ended** events and **Tracked field** updates between two snapshots, published in **Recent changes** and the Atom feed.
_Avoid_: Changelog entry, diff entry, history item

**Go order**:
The default order of table rows, from the highest Go allowance down, with ties broken by model name. Sorting a column falls back to this order when two rows tie.
_Avoid_: Console order, alphabetical order

**Heat tiers**:
The five row tints that group **Go model** rows by Go allowance: unlimited, $100 and above, $50 and above, $20 and above, and lower paid allowances. Rows with no Go allowance are untinted.
_Avoid_: Row colours, allowance bands

**Recently changed**:
A flag on a tracked model in the `All tracked models` **Disclosure** when its **Last changed** date is within seven days and later than its **Model started** date.
_Avoid_: Recently updated, changed flag

**Last changed**:
The date of a tracked model's most recent **Change entry**, or its **Model started** date when no tracked field has changed.
_Avoid_: Updated date, modified date
