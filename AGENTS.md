# opencode-deals-monitor

Run project Python commands through `uv`. Use `GLOSSARY.md` terms in all prose, comments, tests, and identifiers.
Before finishing a code change, `uv run ruff check . && uv run ty check && uv run pytest` must pass.
Enable the tracked hooks once per clone: `git config core.hooksPath .githooks` (`pre-commit` runs `ruff` and `ty`; `pre-push` runs `pytest` and `browser_ui_check.mjs`).
Before pushing to `main`, run `git fetch && git pull --ff-only` (or `git rebase origin/main` if `.github/workflows/monitor.yml` committed `data/` updates directly to `main`).
Pushing to `main` runs `ci.yml` only; run `gh workflow run monitor.yml -f force=true` to deploy status-page changes immediately.
For monitor-state rebase conflicts, reseeding, and deployment verification, read `docs/agents/deploy.md`.

Local runs and flags: README "Run it yourself". For local preview, run
`uv run python scripts/preview.py`; it rebuilds `public/` from saved `data/` files and
starts or reuses the server on `127.0.0.1:8000`.

## Where things live

- `src/opencode_monitor/config.py` — runtime settings and output path properties.
- `src/opencode_monitor/cli.py` — CLI flags, summary counts, fetch → merge → publish pipeline, and `robots.txt` / `sitemap.xml`.
- `src/opencode_monitor/atom_builder.py` — Atom feed and shared **Recent changes** formatting helpers used by `html_builder.py`.
- `src/opencode_monitor/html_builder.py` — status page (`index.html`) `<head>` metadata/CSP, HTML, CSS, JS, and **Recent changes** rendering. For HTML/CSS/JS changes or review, read `CODING_STANDARDS.md` and `.agents/skills/maintainable-css/SKILL.md`.
- `tests/test_builders.py` — page, feed, contrast, MaintainableCSS, and **Recent changes** tests. Search `src/` and `tests/*.py` so minified files in `tests/fixtures/` do not flood grep output.
- `tests/browser_ui_check.mjs` — headless Chromium suite (JS-off baseline, sorting, `sessionStorage`, tap targets, and light/dark reflow across `320`–`1280px`). Run `node tests/browser_ui_check.mjs` (or `--screenshots <dir>` for visual inspection) after HTML/CSS/JS changes (requires `~/.config/agent/browsers.json`).
- `src/opencode_monitor/fonts/README.md` — vendored font subset files, hashes and update procedure. Read before changing the type stack on the status page.

## Agent skills

### Issue tracker

GitHub Issues in `charlesroper/opencode-deals-monitor` via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root, if present). See `docs/agents/domain.md`.
