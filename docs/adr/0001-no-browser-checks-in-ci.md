# No browser checks in CI

## Context

GitHub Actions runs linting, typing and Python tests on every push and pull request for `main`. The browser suite needs Chromium and `~/.config/agent/browsers.json`, which CI does not provide. Provisioning both would slow every CI and deploy run.

## Decision

GitHub Actions (`ci.yml`) runs `ruff`, `ty`, and `pytest` only, omitting `tests/browser_ui_check.mjs` to keep CI and deploy runs fast without provisioning Chromium. Browser UI checks run locally before push via `.githooks/pre-push` when `~/.config/agent/browsers.json` is present.

## Consequences

Browser UI regressions can reach `main` when the pre-push hook is skipped or the browser config is absent. Authors must run `node tests/browser_ui_check.mjs` locally after HTML, CSS or JS changes, and verify the deployed status page after a forced deployment.
