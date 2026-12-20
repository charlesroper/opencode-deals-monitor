# OpenCode Go Deals Monitor

[![Monitor](https://img.shields.io/github/actions/workflow/status/charlesroper/opencode-deals-monitor/monitor.yml?label=monitor)](https://github.com/charlesroper/opencode-deals-monitor/actions/workflows/monitor.yml)
[![CI](https://img.shields.io/github/actions/workflow/status/charlesroper/opencode-deals-monitor/ci.yml?label=ci)](https://github.com/charlesroper/opencode-deals-monitor/actions/workflows/ci.yml)
[![Site](https://img.shields.io/website?url=https%3A%2F%2Fcharlesroper.github.io%2Fopencode-deals-monitor%2F&label=site)](https://charlesroper.github.io/opencode-deals-monitor/)
[![Python](https://img.shields.io/badge/python-3.14-blue)](https://www.python.org/)
[![Licence](https://img.shields.io/github/license/charlesroper/opencode-deals-monitor?label=licence)](https://github.com/charlesroper/opencode-deals-monitor/blob/main/LICENSE)
[![Feed](https://img.shields.io/badge/feed-Atom-orange)](https://charlesroper.github.io/opencode-deals-monitor/feed.xml)
[![Runtime deps](https://img.shields.io/badge/runtime_deps-2-brightgreen)](https://github.com/charlesroper/opencode-deals-monitor/blob/main/pyproject.toml)

**Live site:** https://charlesroper.github.io/opencode-deals-monitor/

A Python CLI that checks OpenCode Go model deals every 6 hours and publishes what
changed. It runs on GitHub Actions in a public repository, needs no secrets,
and costs nothing to run.

Three live sources feed it: models.dev for model data and prices, the
OpenCode Go console for monthly allowances, Estimated requests and promotional
badges, and the Pydantic AI Model Registry for Pydantic AI registry scores.
Pydantic AI is the AI model registry, not the Pydantic Python validation library.

## What gets published

Each publishing run writes static files to `public/` and deploys them to GitHub Pages:

- **`feed.xml`** is an Atom 1.0 feed for readers and RSS-to-email services.
- **`index.html`** is a static status page, described below.
- **`deals.json`** is a JSON snapshot for scripts and dashboards.
- **`icon.png`**, **`robots.txt`** and **`sitemap.xml`** provide the site icon and crawler metadata.

Quiet days with no deal or Pydantic AI registry score changes write nothing and exit `0`, so the
live site stays untouched.

## The status page

The page loads no third-party assets, works with JavaScript disabled and uses
inline JavaScript for sorting, session state and a light/dark theme toggle.

- **Disclosures.** **Recent changes**, New models, Free models, Limited time and
  All tracked models start collapsed. Following a `#chg-...` fragment link
  auto-opens **Recent changes** and scrolls to that entry.
- **Sticky controls and table heads.** The **Table key** and **Go filter** stick
  to the top of the viewport. Tables scroll inside bounded regions with sticky
  column headers and a sticky `Model` column.
- **Theme toggle.** Follows the system `prefers-color-scheme` by default.
  JavaScript injects a floating top-right two-state toggle that saves an
  override in `localStorage` and clears it when clicked back to the system
  theme. Nothing is rendered when JavaScript is disabled.
- **Sorting.** Every table opens sorted by Go monthly allowance, largest first.
  Click any column to re-sort; ties fall back to Go order. The paired
  **Estimated requests** column sorts by its Go estimate, then its Go Plus
  estimate. The **Pydantic AI** column sorts numerically; its first click is
  highest first, so missing scores fall last.
- **Pydantic AI registry scores.** The **Pydantic AI** column shows the registry's 0–100
  Intelligence Index, linked to the model's registry page. The Pydantic AI
  Combined score appears beneath it as `Combined n`. A model with no registry match
  or no index shows `—`; a matched model with only a combined score still
  links its page. Pydantic AI registry score refreshes are not **Change entries**, so they
  do not appear in **Recent changes** or the Atom feed.
- **Estimated requests.** A **Request bar pair** compares Go and Go Plus
  estimates in a five-hour window. Bars share one logarithmic scale across
  the page, normalised from the smallest finite estimate to the largest,
  while printed figures stay exact. Unlimited values fill the track and print
  `∞`; missing values print `—` without a track.
- **Trend.** `▲` marks a change in your favour and `▼` one against. The Trend
  column and each Recent changes item carry the same marker.
- **Links.** A Links column follows each model name: Brave Ask research
  first, then the OpenCode model page, Artificial Analysis and Epoch AI
  pages where they exist. Model names link to the OpenCode page when
  there is one. External model links open in a new tab.
- **Heat tiers.** Rows are tinted in five tiers by Go monthly allowance using
  the colourblind-safe Okabe-Ito palette: unlimited, $100 and up, $50 and up,
  $20 and up, then lower paid tiers.
- **Models not in Go.** Rows for models that are not **Go models** — absent
  from the `opencode-go` provider and the Go console allowance listing, or a
  **Deprecated model** — are faded and marked **Not in Go**, and the
  **Go filter** (`Show models not in Go`) leaves them hidden until checked.
  Free **Go models** the console does not list with an allowance carry
  unlimited Go allowances.
- **New and Recently changed.** Models that arrived after monitoring began,
  or that changed in the last 7 days, are flagged. The starting inventory is
  never flagged New.
- **Recent changes.** Lists every deal event, newest first. Each entry has a
  permalink and Brave Ask research links for its affected models. Atom entries
  link straight to their Recent changes entry and include the same research links.

## Accessibility

The status page targets WCAG 2.2 AA while keeping plain HTML usable without
JavaScript:

- **Colour and meaning.** Heat-tier row accents and light or dark
  themes use the same colourblind-safe palette as the status page.
  Text tokens are tested to meet at least 4.5:1 contrast on every
  background, and every colour tint or symbol (`▲`, `▼`, **Not in Go**) is
  paired with visible or screen-reader text rather than colour alone. Request
  bar tracks are decorative, colour-coded pairs have a visible plan key, and
  each bar carries its exact figure and hidden plan label in semantic markup.
- **Keyboard and targets.** A skip link jumps to the main content, all
  controls keep `:focus-visible` outlines, wide tables scroll inside
  keyboard-focusable regions (`tabindex="0"` and `role="region"`) and
  interactive targets (sort buttons, model links, Recent changes permalinks, the
  **Go filter** toggle and **Disclosure** headers) meet a 24x24px minimum.
- **Semantics and no-JS baseline.** Landmarks, table captions, `<th scope>`,
  `aria-sort` attributes and `<time>` elements expose structure to assistive
  technology. With JavaScript disabled, native `<details>` **Disclosures**
  and the CSS `:has()` **Go filter** still work, and column headers render as
  plain `<th>` elements without dead buttons.
- **Reflow.** Automated browser checks verify zero horizontal page overflow
  in light and dark modes from `320x568` (WCAG Reflow) up to `1280x800`.

## How it works

The run happens on GitHub Actions, in this public repository. A cron
schedule starts it every 6 hours at 02:23, 08:23, 14:23 and 20:23 UTC. To start it by hand, open
**Actions**, pick **Monitor**, then **Run workflow**. The optional `force`
input rebuilds the site even when nothing changed.

The runner installs Python 3.14 with `uv` and runs the `opencode-monitor`
command. One run follows six steps:

1. **Fetch.** Get `models.dev/api.json` and the Go console page. Both requests retry transient failures twice.
2. **Parse.** Read the JSON directly. Read the console table with BeautifulSoup; the table ships complete in the HTML.
3. **Merge.** Join on a normalised key, keep models found in only one source, and carry forward allowances and badges when the console scrape degrades.
4. **Diff.** Compare with the last snapshot. Sort the result into models that started, changed or ended, and stamp each change with its date and trend.
5. **Publish.** Stop on a quiet day and write nothing. Otherwise write state and history, run the link check, then write the Atom feed, status page, JSON snapshot, site icon and crawler metadata.
6. **Deploy.** The workflow commits state changes. When a deploy happens and `pyproject.toml` is not already at today's UTC date, it bumps the CalVer version (`YYYY.M.D`) in `pyproject.toml` and `uv.lock`, commits it and re-renders the page. It then uploads the site and deploys it from a second job. On failure GitHub sends an email.

## Set up the repository

1. Create a public GitHub repository and push this code to `main`.
2. Open **Settings**, then **Pages**, and set **Source** to **GitHub Actions**.
3. Open your account's **Settings**, then **Notifications**, then **Actions**,
   and turn on email alerts for failed workflow runs.
4. Open **Actions**, pick **Monitor**, then **Run workflow** for the first run.
   It seeds `data/state.json` and `data/history.json` and deploys the site.
5. Add `https://<owner>.github.io/<repo>/feed.xml` to your feed reader, or
   read `https://<owner>.github.io/<repo>/deals.json` from your scripts.

The schedule runs every 6 hours at 02:23, 08:23, 14:23 and 20:23 UTC, off the hour to reduce cron jitter.
GitHub disables schedules after 60 days without repository activity, so the
workflow pushes a keepalive commit when `main` has been idle for 45 days.

## Run it yourself

### Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. Sync the environment. The repository pins Python 3.14 in `.python-version`;
   `uv` installs it:

   ```bash
   uv sync
   ```

### Run the monitor

Try a run without writing anything:

```bash
uv run opencode-monitor --dry-run
```

`opencode-monitor` takes these flags:

- `--dry-run`: print the computed diff without writing files.
- `--force`: rebuild the public outputs even when nothing changed.
- `--render-only`: rebuild `public/` from saved `data/` files without fetching.
- `--verbose`: log quiet runs instead of exiting silently.
- `--json-fixture=<path>`: read the models.dev payload from a local file.
- `--html-fixture=<path>`: read the console page from a local file.
- `--no-link-check`: skip the link check against the review sites.

Every normal monitor run refreshes Pydantic AI registry scores from the Pydantic AI Model Registry. The
first publishing run also checks every model against OpenCode, Artificial
Analysis and Epoch AI, which adds about 75 seconds for 49 models. Later runs
check only new models, and misses are rechecked monthly.

### Check and preview

1. Lint, typecheck and test:

   ```bash
   uv run ruff check .
   uv run ty check
   uv run pytest
   ```

2. Run the headless Chromium suite after HTML, CSS or JavaScript changes. It
   needs `~/.config/agent/browsers.json`; add `--screenshots` to save images:

   ```bash
   node tests/browser_ui_check.mjs
   ```

3. Preview the status page. This rebuilds `public/` and starts or reuses the
   local server:

   ```bash
   uv run python scripts/preview.py
   ```

4. Check Lighthouse scores. The script builds a compressed local copy and
   fails unless desktop Accessibility, Best practices, and SEO all score
   `100`. Performance is reported separately because host CPU speed affects
   it; add `--strict` to require Performance `100` as well:

   ```bash
   node scripts/lighthouse_check.mjs
   ```

### Configuration

All settings have defaults and can be overridden with environment variables:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MODELS_API_URL` | `https://models.dev/api.json` | Structured models JSON endpoint |
| `PYDANTIC_AI_API_URL` | `https://pydantic.dev/models/api/models` | Pydantic AI Model Registry endpoint |
| `CONSOLE_GO_URL` | `https://opencode.ai/console/go` | OpenCode Go console page |
| `PUBLIC_BASE_URL` | `https://<owner>.github.io/<repo>` | Base URL for Atom links, canonical/OG tags, robots.txt and sitemap |
| `FEED_TITLE` | `OpenCode Go Deals Monitor` | Page and feed title |
| `HISTORY_LIMIT` | `30` | Entries kept in `data/history.json` and `feed.xml` |
| `DATA_DIR` | `data` | Directory for `state.json` and `history.json` |
| `PUBLIC_DIR` | `public` | Directory for the published files |

## Data sources

- **`models.dev/api.json`**: model IDs, context and output limits, per-token
  prices and free tiers under the `opencode-go` and `opencode` providers.
- **`opencode.ai/console/go`**: monthly Go and Go Plus allowances, Estimated
  requests for the next five hours, plus badges such as `New` or
  `Limited time`.
- **`pydantic.dev/models/api/models`**: the Pydantic AI Model Registry's 0–100
  Intelligence Index and the Pydantic AI Combined score. This is the AI model
  registry, not the Pydantic Python validation library. The endpoint needs no
  key and pages with `limit` and `offset`; the monitor reads every page.

Entries join on a normalised key: the name or ID is lowercased, with
punctuation and spaces removed. `GLM-5.3-Flash` and `glm-5.3-flash` both become
`glm53flash`. A model found in only one source is kept.

A tracked model is its provider listing plus its `canonical_model_id`. When
that canonical version changes under the same provider listing, the previous
model ends and the new version starts as a separate tracked model, while still
inheriting the Console allowance from that listing. A display-name-only change
is a tracked-field update, and invalidates cached review and OpenCode links so
they are re-checked.

Pydantic AI registry entries match on exact signals only: the model part of
`canonical_model_id` first, then the local `id` with any `-free` or
`-contributor` suffixes removed, then a normalised name when exactly one
registry model has it. Ambiguous names and missing signals leave the model
unmatched rather than guessed. No alias map is applied.

The console page is server-rendered, so the parser reads the static DOM:

- Rows: `tr[data-model]`.
- Names: `span[data-layer="model-name"]`.
- Allowances: `td[data-allowance-type="usage"]`, reading its `data-plan`
  spans.
- Estimated requests: `td[data-allowance-type="requests"]`, reading the same
  `data-plan` spans.
- Badges: `span.console-go-models-new` and `span.console-go-models-note`.

The table ships complete in the HTML, so no hydration payload is parsed.
`deals.json` stores each estimate in `go_estimated_requests_per_5h` and
`go_plus_estimated_requests_per_5h`; values keep the console format.
Pydantic AI registry scores are stored in `pydantic_ai_score` and
`pydantic_ai_combined_score`, rounded to one decimal place, with the registry page
in `pydantic_ai_url` and the date of the last Pydantic AI registry score change in
`pydantic_ai_checked`. The scores and URL are `null` when no exact match exists.
`pydantic_ai_checked` is `null` until a model first gets a score, combined score or
registry URL; a quiet recheck that changes nothing does not move the date.

The unmatched-model report lives in
[`docs/agents/pydantic-ai-match-report.md`](docs/agents/pydantic-ai-match-report.md);
regenerate it with `uv run python scripts/pydantic_ai_report.py`.

Fault tolerance differs by source:

- If `models.dev` fails after two retries, the run stops with exit `1` and
  writes nothing.
- If the console scrape fails, parses zero models or drops by more than
  half, the run carries forward the previous allowances, Estimated requests,
  and badges. It shows a stale-data notice, publishes what it has and exits
  `2`.
- If the Pydantic AI registry fails, returns malformed data, returns no models, or
  its scored count collapses by more than half, the run keeps the previous
  Pydantic AI values and their `pydantic_ai_checked` date, then publishes the deal
  data normally. A partial set of registry pages is never applied.

## Exit codes

| Code | Meaning |
| :--- | :--- |
| `0` | Clean run: quiet day, update published or first run. |
| `1` | Fatal: `models.dev/api.json` could not be fetched or parsed. Nothing written. |
| `2` | Partial degradation: the console scrape failed or dropped by more than half. Previous allowances carried forward; run still published. |

## Troubleshooting

- **The job fails with exit code 1.** `models.dev/api.json` was unreachable
  or invalid. Check the URL, then rerun the workflow.
- **The job fails with exit code 2.** The console scrape degraded. Open
  `https://opencode.ai/console/go` in a browser to check the page structure.
  The previous allowances stay live until a healthy scrape arrives.
- **The feed shows nothing new.** The day was quiet: no diff, no writes. Run
  the workflow manually with the `force` input to rebuild the page.
- **GitHub Pages does not update.** Check whether the failing run built
  `public/index.html`. The deploy job only runs when that file exists.

## Dependencies

The monitor has two runtime dependencies. Everything else comes from the
Python standard library. Exact versions are pinned in `uv.lock`.

| Package | Role |
| :--- | :--- |
| `httpx` | HTTP client for both source fetches and the link check |
| `beautifulsoup4` | HTML parser for the Go console table |

`httpx` was chosen over `requests` for three reasons:

- Separate connect and total timeouts, so a slow server cannot hang a run.
- `httpx.MockTransport`, which lets the tests run with no network.
- One client type for sync and async code, though the monitor uses only sync.

The link check reuses one client for all HEAD requests, so connections stay
open. The first full check takes about 75 seconds. A new connection for each
request took over three minutes.

Those two packages bring their own short chain: `httpcore` and `h11` for
transport, `anyio` for the async backend, `certifi` for CA certificates,
`idna` for hostnames, `soupsieve` for CSS selectors and `typing-extensions`.

Development tools:

| Package | Role |
| :--- | :--- |
| `pytest` | Test runner |
| `ruff` | Linter and formatter |
| `ty` | Type checker |
| `hatchling` | Build backend that creates the package and the `opencode-monitor` command |

The standard library covers the rest:

- **Atom feed:** `xml.etree.ElementTree`.
- **JSON and atomic writes:** `json`, `os.replace` and `pathlib`.
- **Recent changes ids:** `hashlib`.
- **HTML escaping:** `html`.
- **Search prompts:** `urllib.parse`.
- **CLI:** `argparse`.

The project does not use a web framework, a template engine, a feed library
or a test double library. The tests use `httpx.MockTransport` instead.

## Licence

The code is released under the MIT licence. The destination icons for
OpenCode, Brave, Artificial Analysis and Epoch AI remain the trademarks
of their owners. They appear only as link markers.

The status page ships a two-face subset of Iosevka Charon Mono from
`src/opencode_monitor/fonts/` (published to `/fonts/` with `OFL.txt`). It is
Copyright 2015-2025 The Iosevka Project Authors and licensed under the SIL Open
Font License 1.1; see `src/opencode_monitor/fonts/OFL.txt`.

The bundled `maintainable-css` skill in `.agents/skills/` keeps its own
CC BY-NC-SA 4.0 licence and sits outside the MIT grant.
