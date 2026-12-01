# No browser checks in CI

GitHub Actions (`ci.yml`) runs `ruff`, `ty`, and `pytest` only, omitting `tests/browser_ui_check.mjs` to keep CI and deploy runs fast without provisioning Chromium. Browser UI checks run locally before push via `.githooks/pre-push` when `~/.config/agent/browsers.json` is present.
