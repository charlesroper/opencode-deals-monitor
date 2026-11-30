# opencode-deals-monitor

Run project Python commands through uv. Before finishing a code change,
`uv run ruff check . && uv run pytest` must pass.

Local runs and flags: README "Run it yourself". To rebuild `public/` from
saved `data/` files for local preview, run `uv run opencode-monitor --render-only`.

## Where things live

- `src/opencode_monitor/cli.py` — CLI flags, summary counts (`_is_promo` counts any badged or free model, unlike the page's `New`/`Limited time` panels), and the fetch → merge → publish pipeline.
- `src/opencode_monitor/html_builder.py` — status page HTML, CSS and changelog rendering.
- `tests/test_builders.py` — page, feed, contrast and changelog builder tests. Search `src/` and `tests/*.py` so minified files in `tests/fixtures/` do not flood grep output.
- Visual checks — verify light and dark layouts against rendered `public/index.html` using `~/.config/agent/browsers.json`.
