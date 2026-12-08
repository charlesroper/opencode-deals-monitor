# opencode-deals-monitor

Run project Python commands through `uv`. Use `GLOSSARY.md` terms in all prose, comments, tests, and identifiers.
Before finishing a code change, `uv run ruff check . && uv run ty check && uv run pytest` must pass.
Enable the tracked hooks once per clone: `git config core.hooksPath .githooks` (`pre-commit` runs `ruff` and `ty`; `pre-push` runs `pytest` and `browser_ui_check.mjs`).
Before pushing to `main`, run `git fetch && git pull --ff-only` (or `git rebase origin/main` if `.github/workflows/monitor.yml` committed `data/` updates directly to `main`).
Leave `data/` refreshes to the monitor workflow. If you run the generator locally to verify a change, keep the resulting data changes out of the feature commit: discard them or commit them separately.
Pushing to `main` runs `ci.yml` only; run `gh workflow run monitor.yml -f force=true` to deploy status-page changes immediately.
For monitor-state rebase conflicts, reseeding, and deployment verification, read `docs/agents/deploy.md`.

Local CLI flags, checks, and preview (`scripts/preview.py`, `scripts/lighthouse_check.mjs`): see `README.md` ("Run it yourself").

## Navigation pointers

- `src/opencode_monitor/html_builder.py` — for HTML/CSS/JS changes or review, read `CODING_STANDARDS.md` and `.agents/skills/maintainable-css/SKILL.md`.
- `src/opencode_monitor/pydantic_ai_registry.py` — for Pydantic AI registry score fetching, matching or history changes, read `docs/adr/0002-pydantic-ai-benchmark-enrichment.md` first.
- `src/opencode_monitor/fonts/README.md` — read before changing the type stack on the status page.
- `tests/test_builders.py` — search `src/` and `tests/*.py` so minified files in `tests/fixtures/` do not flood grep output.
- `tests/browser_ui_check.mjs` — headless Chromium suite; run `node tests/browser_ui_check.mjs` (or `--screenshots <dir>`) after HTML/CSS/JS changes (requires `~/.config/agent/browsers.json`).
- `scripts/pydantic_ai_report.py` — regenerates `docs/agents/pydantic-ai-match-report.md` from the enriched `public/deals.json`; run after a monitor update.

## Agent skills

### Issue tracker

GitHub Issues in `charlesroper/opencode-deals-monitor` via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root, if present). See `docs/agents/domain.md`.
