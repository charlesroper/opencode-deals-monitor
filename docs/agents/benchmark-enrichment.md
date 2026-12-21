# Benchmark enrichment fields

Snapshot metadata for **Arena score**, **Epoch ECI** and (until retired) Pydantic AI registry scores. These fields are display metadata, not **Tracked fields**.

## Field ownership

| Concern | Where |
| :--- | :--- |
| Snapshot field shapes | `src/opencode_monitor/models.py` (`ModelEntry`) |
| Carry-forward and legacy migration | `src/opencode_monitor/merger.py` (`_carried_*`, `_carried_links`) |
| Source fetch, collapse guards and publish flags | `src/opencode_monitor/cli.py` |
| Epoch page verification timestamp | `src/opencode_monitor/cli.py` (`_refresh_model_links`) |
| Rendering | `src/opencode_monitor/html_builder.py` (`_arena_cell`, `_epoch_eci_cell`, `_score_cell`, `_links_cell`) |
| Arena matching and guards | `src/opencode_monitor/arena.py` |
| Epoch ECI matching and guards | `src/opencode_monitor/epoch_eci.py` |
| Pydantic AI registry matching and guards | `src/opencode_monitor/pydantic_ai_registry.py` |

## Field meanings

- `arena_rating`, `arena_url`, `arena_checked`: Arena score, resolved Code Arena page or leaderboard fallback, and the date the rating or URL last changed.
- `epoch_eci`, `epoch_checked`: Epoch ECI and the date `epoch_eci` last changed. A quiet recheck does not move the date.
- `epoch_url`, `epoch_url_checked`: verified Epoch AI model page and the date that page link was last verified by `_refresh_model_links`.
- `info_url`, `info_checked`: verified Artificial Analysis page and its check date.
- `opencode_url`, `opencode_checked`: verified OpenCode model page and its check date.
- `pydantic_ai_score`, `pydantic_ai_combined_score`, `pydantic_ai_url`, `pydantic_ai_checked`: Pydantic AI registry score metadata; removed by issue #12.

## Non-tracked boundary

Keep every field above out of `differ.py::TRACKED_FIELDS`. A score-only or URL-only change must mark the source as changed so the CLI writes state and publishes, without adding a **Change entry**, moving **Last changed** or setting **Trend** markers.

## Independent failure handling

Each source runs in its own `try` block in `cli.py`. An HTTP error, malformed payload, empty dataset or >50% drop in scored count aborts that source only and keeps its previous values and check date. A schema gap in the saved snapshot forces a state write with null fields even when the refresh fails. `--dry-run` skips all enrichment fetches; `--render-only` renders saved state only.

## Legacy state migration

Older snapshots have `epoch_checked` set to the Epoch page-verification date and no `epoch_eci` or `epoch_url_checked` keys. In `merger.py`, `_carried_epoch_url_checked` moves that legacy value to `epoch_url_checked`, while `_carried_epoch_eci` resets `epoch_checked` to `null` until the next Epoch ECI refresh. Keep a legacy-state merge test when changing these fields. Never reuse an existing snapshot key with new semantics.
