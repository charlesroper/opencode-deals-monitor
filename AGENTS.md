# opencode-deals-monitor

Run project Python commands through `uv`. Use `GLOSSARY.md` terms in all prose, comments, tests, and identifiers.
Before finishing a code change, `uv run ruff check . && uv run ruff format --check . && uv run ty check && uv run pytest` must pass.
**Fresh clone:** `git config core.hooksPath .githooks` first — no hook runs until set (`pre-commit` runs `ruff check`, `ruff format --check` and `ty`; `pre-push` runs `pytest` and `browser_ui_check.mjs`).
Before pushing to `main`, run `git fetch && git pull --ff-only` (or `git rebase origin/main` if `.github/workflows/monitor.yml` committed `data/` updates directly to `main`).
Leave `data/` refreshes to the monitor workflow. If you run the generator locally to verify a change, keep the resulting data changes out of the feature commit: discard them or commit them separately.
Pushing to `main` runs `ci.yml` only; run `gh workflow run monitor.yml -f force=true` to deploy status-page changes immediately.
For monitor-state rebase conflicts, reseeding, and deployment verification, read `docs/agents/deploy.md`.

Local CLI flags, checks, and preview (`scripts/preview.py`, `scripts/lighthouse_check.mjs`): see `README.md` ("Run it yourself").

## Navigation pointers

- `src/opencode_monitor/html_builder.py` — for HTML/CSS/JS changes or review, read `CODING_STANDARDS.md` and `.agents/skills/maintainable-css/SKILL.md`.
- **Research search** value changes: prefixes and `_research_prompt` in `src/opencode_monitor/models.py`, toggle/JS/icons in `src/opencode_monitor/html_builder.py` (favicon recipe above the constants), values in `GLOSSARY.md`, behaviour locked in `tests/browser_ui_check.mjs` §6b.
- `src/opencode_monitor/merger.py` + `src/opencode_monitor/models_api.py` + `src/opencode_monitor/models.py` (`is_go_model`) — for **Go model** / **Not in Go** classification or allowance inference: provenance runs models.dev → merger (Console join/inference) → builder (classification); raw models.dev fields the parser drops (e.g. `status`) are visible only in the payload, and selectability in OpenCode is checked with `opencode models`.
- **Model identity** / canonical model version changes: read **Provider listing** and **Model identity** in `GLOSSARY.md`; `src/opencode_monitor/merger.py` owns the Console join and identity key, `src/opencode_monitor/differ.py` owns tracked fields, and `data/history.json` carries the resulting **Change entries**.
- **Recent changes** / Atom feed formatting or **Model started** values: shared labels, values and `STARTING_FIELDS`/`resolve_starting_values` in `src/opencode_monitor/atom_builder.py` (used by `src/opencode_monitor/html_builder.py` `_changes_log` and the feed); `src/opencode_monitor/cli.py` `_history_entry` persists `starting_values`; `src/opencode_monitor/models.py` `HistoryEntry` is the shape and `src/opencode_monitor/differ.py` owns `TRACKED_FIELDS`.
- **Live freshness:** `public/` is untracked generated output and local `data/` can lag monitor commits on `origin/main` — judge last update and row/entry presence from live `deals.json` `updated_at` (https://charlesroper.github.io/opencode-deals-monitor/deals.json), never local `public/` or stale local `data/`.
- **Arena score** / **Epoch ECI** enrichment fields, matching and failure guards: read `docs/agents/benchmark-enrichment.md` and `docs/adr/0004-arena-and-epoch-eci-benchmark-enrichment.md` first; code is in `src/opencode_monitor/arena.py` and `src/opencode_monitor/epoch_eci.py`.
- **Arena score / Epoch ECI icons**: `_FAVICON_ARENA` / `_FAVICON_ARENA_DARK` / `_FAVICON_EPOCH`, the `--favicon-arena` token and `_arena_cell` / `_epoch_eci_cell` in `src/opencode_monitor/html_builder.py`; transparency locked in `tests/test_builders.py`.
- `src/opencode_monitor/fonts/README.md` — read before changing the type stack on the status page.
- `tests/test_builders.py` — search `src/` and `tests/*.py` so minified files in `tests/fixtures/` do not flood grep output.
- `tests/browser_ui_check.mjs` — headless Chromium suite; run `node tests/browser_ui_check.mjs` (or `--screenshots <dir>`) after HTML/CSS/JS changes (requires `~/.config/agent/browsers.json`); tables ship collapsed, so verify rows in the DOM or `deals.json`, not visually.
- `scripts/benchmark_report.py` — regenerates `docs/agents/benchmark-match-report.md` from the enriched deals snapshot; run after a monitor update.

## Agent skills

### Issue tracker

GitHub Issues in `charlesroper/opencode-deals-monitor` via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root, if present). See `docs/agents/domain.md`.
