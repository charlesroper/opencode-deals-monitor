# OpenCode Go Deals Monitor

[![Monitor](https://img.shields.io/github/actions/workflow/status/charlesroper/opencode-deals-monitor/monitor.yml?label=monitor)](https://github.com/charlesroper/opencode-deals-monitor/actions/workflows/monitor.yml)
[![CI](https://img.shields.io/github/actions/workflow/status/charlesroper/opencode-deals-monitor/ci.yml?label=ci)](https://github.com/charlesroper/opencode-deals-monitor/actions/workflows/ci.yml)
[![Site](https://img.shields.io/website?url=https%3A%2F%2Fcharlesroper.github.io%2Fopencode-deals-monitor%2F&label=site)](https://charlesroper.github.io/opencode-deals-monitor/)
[![PageSpeed Insights](https://img.shields.io/badge/PageSpeed_Insights-100-brightgreen)](https://pagespeed.web.dev/analysis/https-charlesroper-github-io-opencode-deals-monitor/q1wgj69it2if7s2tb3q8ul?form_factor=mobile)
[![Python](https://img.shields.io/badge/python-3.14-blue)](https://www.python.org/)
[![Licence](https://img.shields.io/github/license/charlesroper/opencode-deals-monitor?label=licence)](https://github.com/charlesroper/opencode-deals-monitor/blob/main/LICENSE)
[![Feed](https://img.shields.io/badge/feed-Atom-orange)](https://charlesroper.github.io/opencode-deals-monitor/feed.xml)

**Live site:** https://charlesroper.github.io/opencode-deals-monitor/

A Python CLI that checks OpenCode Go model deals every 6 hours and publishes what
changed. It runs on GitHub Actions in a public repository, needs no secrets,
and costs nothing to run.

Four live sources feed it: models.dev for model data and prices, the OpenCode
Go console for monthly allowances, Estimated requests and promotional badges,
Arena.ai's Code Arena leaderboard for Arena scores, and Epoch AI's ECI CSV for
Epoch ECI. Arena.ai and Epoch AI data are used under CC BY 4.0.

## What gets published

Each publishing run writes static files to `public/` and deploys them to GitHub Pages:

- **`feed.xml`** is an Atom 1.0 feed for readers and RSS-to-email services.
- **`index.html`** is a static status page, described below.
- **`deals.json`** is a self-describing JSON snapshot for scripts and AI agents. It includes
  a schema pointer, source links and attribution.
- **`deals.schema.json`** defines every field in `deals.json`.
- **`llms.txt`** is a short guide for AI agents that links to the status page, snapshot,
  schema and feed.
- **`icon.png`**, **`social-card.png`**, **`robots.txt`** and **`sitemap.xml`** provide the
  site icon, link preview card and crawler metadata.

Quiet days with no deal, **Arena score**, Arena link or **Epoch ECI** change write
nothing and exit `0`, so the live site stays untouched.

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
  estimate. The **Arena** and **Epoch ECI** columns sort numerically; their
  first clicks are highest first, so unscored rows fall last.
- **Arena and Epoch ECI.** The **Arena** column shows the model's **Arena score**
  rounded to a whole number, linked to its Code Arena model page or the Code
  Arena leaderboard. The **Epoch ECI** column shows each model's **Epoch ECI** to
  one decimal place, linked to its verified Epoch AI page or the Epoch
  Capabilities Index page. An unscored cell shows `—`; an unscored **Epoch ECI**
  cell still links to a verified Epoch AI page when one exists. Refreshes are
  display metadata, not **Change entries**, so they do not appear in **Recent changes**
  or the Atom feed, and do not move **Last changed** or **Trend** markers. The
  page footer credits Arena.ai and Epoch AI under CC BY 4.0.
- **Estimated requests.** A **Request bar pair** compares Go and Go Plus
  estimates in a five-hour window. Bars share one logarithmic scale across
  the page, normalised from the smallest finite estimate to the largest,
  while printed figures stay exact. Unlimited values fill the track and print
  `∞`; missing values print `—` without a track.
- **Trend.** `▲` marks a change in your favour and `▼` one against. The Trend
  column and each Recent changes item carry the same marker.
- **Links.** A Links column follows each model name: Brave Ask research
  first, then the OpenCode model page and Artificial Analysis where they exist.
  Model names link to the OpenCode page when there is one. External model links
  open in a new tab.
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

## Discovery

The status page and data carry discovery metadata for people, crawlers and AI agents:

- The page head includes a description, canonical URL, large-image link preview tags, Atom
  and JSON alternate links, and factual website and dataset structured data.
- The page lead states what is tracked, the six-hour check cadence and where the feed and
  snapshot live. The footer links `deals.json`, `deals.schema.json` and `llms.txt`.
- `deals.json` adds top-level metadata to the snapshot: description, source links,
  documented CC BY 4.0 attribution for Arena.ai and Epoch AI, update cadence and a schema
  pointer. Monitor code is MIT-licensed; the compiled snapshot claims no blanket licence.
  Per-model entries match `data/state.json`.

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
command. One run follows seven steps:

1. **Fetch.** Get `models.dev/api.json` and the Go console page. Both requests retry transient failures twice.
2. **Parse.** Read the JSON directly. Read the console table with BeautifulSoup; the table ships complete in the HTML.
3. **Merge.** Join on a normalised key, keep models found in only one source, and carry forward allowances and badges when the console scrape degrades.
4. **Enrich.** Refresh **Arena score** and its sitemap links, then **Epoch ECI**, from their sources. Each source keeps its previous values and check dates if it fails, returns malformed or empty data, or loses more than half its scored models.
5. **Diff.** Compare with the last snapshot. Sort the result into models that started, changed or ended, and stamp each change with its date and trend.
6. **Publish.** Stop on a quiet day and write nothing. Otherwise write state and history, run the link check, then write the Atom feed, status page, JSON snapshot, site icon and crawler metadata.
7. **Deploy.** The workflow commits state changes. When a deploy happens and `pyproject.toml` is not already at today's UTC date, it bumps the CalVer version (`YYYY.M.D`) in `pyproject.toml` and `uv.lock`, commits it and re-renders the page. It then uploads the site and deploys it from a second job. On failure GitHub sends an email.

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

Every normal monitor run refreshes Arena scores, Arena model links and Epoch ECI
scores. The first publishing run also checks every model against OpenCode,
Artificial Analysis and Epoch AI, which adds about 75 seconds for 49 models.
Later runs check only new models, and misses are rechecked monthly. Failed
Epoch ECI refreshes keep previous values and check dates. A failed Arena
sitemap fetch falls back to the Code Arena leaderboard without stopping Arena
score updates.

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
| `ARENA_DATASET_TREE_URL` | `https://huggingface.co/api/datasets/lmarena-ai/leaderboard-dataset/tree/main/webdev` | Arena Code Arena latest split file listing |
| `ARENA_DATASET_RESOLVE_URL` | `https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/resolve/main` | Base URL for Arena Parquet downloads |
| `ARENA_SITEMAP_URL` | `https://arena.ai/sitemap-models.xml` | Arena model page sitemap |
| `EPOCH_ECI_CSV_URL` | `https://epoch.ai/data/eci_scores.csv` | Epoch ECI CSV endpoint |
| `CONSOLE_GO_URL` | `https://opencode.ai/console/go` | OpenCode Go console page |
| `PUBLIC_BASE_URL` | `https://<owner>.github.io/<repo>` | Base URL for Atom links, page metadata, schema, `llms.txt`, robots.txt and sitemap |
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
- **Arena.ai**: the Code Arena (`webdev`, `overall`) `latest` Parquet split from
  the Hugging Face `lmarena-ai/leaderboard-dataset` dataset, located through the
  dataset tree listing, for **Arena score**. `arena.ai/sitemap-models.xml`
  supplies per-model Code Arena links. Arena.ai data is published under CC BY
  4.0.
- **`epoch.ai/data/eci_scores.csv`**: Epoch AI's Epoch Capabilities Index CSV,
  read from the `Model` and `eci` columns under CC BY 4.0. Verified
  `epoch.ai/models/...` pages supply per-model links, with `epoch.ai/eci` as the
  fallback.

Entries join on a normalised key: the name or ID is lowercased, with
punctuation and spaces removed. `GLM-5.3-Flash` and `glm-5.3-flash` both become
`glm53flash`. A model found in only one source is kept.

A tracked model is its provider listing plus its `canonical_model_id`. When
that canonical version changes under the same provider listing, the previous
model ends and the new version starts as a separate tracked model, while still
inheriting the Console allowance from that listing. A display-name-only change
is a tracked-field update, and invalidates cached review and OpenCode links so
they are re-checked.

**Arena score** matching tries the model's display name, local `id` with
`-free` and `-contributor` suffixes removed, or the model part of
`canonical_model_id`, after lowercasing, stripping parenthesised qualifiers and
collapsing punctuation to spaces. If the canonical model id ends with a
four-digit build version, an Arena row dated with an eight-digit date ending in
those digits may match when the base names agree. When several rows match, an
unqualified row wins; otherwise the highest rating wins. Arena links join the
selected model name to the sitemap by slug against slugs with trailing
four-character ids removed. One unique match wins; ambiguous matches and
sitemap failures fall back to the Code Arena leaderboard. No alias map is
applied.

**Epoch ECI** matching tries exact normalised names across the display name,
local `id` with suffixes removed, and `canonical_model_id`. Two extra rules
apply: drop a leading vendor word from Epoch's model name when the remainder
matches, and drop a trailing parameter specification such as `-501b-a23b` from
our canonical model id when the remainder matches. When several rows match, an
unqualified row wins, then the highest **Epoch ECI**. No alias map is applied.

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

**Arena score** and **Epoch ECI** fields are display metadata. `arena_rating`
holds the rating from Arena.ai, `arena_url` holds the resolved Code Arena page
or leaderboard fallback, and `arena_checked` holds the date the rating or URL
last changed. `epoch_eci` holds the Epoch ECI value and `epoch_checked` holds
the date it last changed. The verified Epoch AI page stays in `epoch_url` with
its check date in `epoch_url_checked`. `arena_rating`, `epoch_eci` and
`arena_url` are `null` when no match exists; the status page still links an
unscored cell to the leaderboard, the Epoch ECI index or a verified Epoch AI
page. `epoch_url` may exist without an Epoch ECI score. Check dates stay `null`
until a value first changes on that model, and quiet rechecks do not move them.

The unified match report lives in
[`docs/agents/benchmark-match-report.md`](docs/agents/benchmark-match-report.md);
regenerate it with `uv run python scripts/benchmark_report.py`.

Fault tolerance differs by source:

- If `models.dev` fails after two retries, the run stops with exit `1` and
  writes nothing.
- If the console scrape fails, parses zero models or drops by more than
  half, the run carries forward the previous allowances, Estimated requests,
  and badges. It shows a stale-data notice, publishes what it has and exits
  `2`.
- If the **Arena score** dataset fetch fails, returns malformed or empty data,
  or its scored model count drops by more than half, the run keeps the previous
  `arena_rating`, `arena_url` and `arena_checked` values, then publishes deal
  and **Epoch ECI** data normally. If the Arena sitemap fails, scores still
  refresh and Arena links fall back to the Code Arena leaderboard.
- If the **Epoch ECI** CSV fetch fails, returns malformed or empty data, or its
  scored model count drops by more than half, the run keeps the previous
  `epoch_eci` and `epoch_checked` values, then publishes deal and **Arena score**
  data normally. Epoch AI page links are verified separately and keep their
  previous metadata when verification fails.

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

The monitor has three runtime dependencies. Everything else comes from the
Python standard library. Exact versions are pinned in `uv.lock`.

| Package | Role |
| :--- | :--- |
| `httpx` | HTTP client for source fetches and the link check |
| `beautifulsoup4` | HTML parser for the Go console table |
| `duckdb` | Parquet reader for Arena's Code Arena dataset |

`httpx` was chosen over `requests` for three reasons:

- Separate connect and total timeouts, so a slow server cannot hang a run.
- `httpx.MockTransport`, which lets the tests run with no network.
- One client type for sync and async code, though the monitor uses only sync.

The link check reuses one client for all HEAD requests, so connections stay
open. The first full check takes about 75 seconds. A new connection for each
request took over three minutes.

`httpx` and `beautifulsoup4` bring their own short chain: `httpcore` and `h11`
for transport, `anyio` for the async backend, `certifi` for CA certificates,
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

The code is released under the MIT licence. Arena.ai's Code Arena data and
Epoch AI's ECI data are used under CC BY 4.0 and credited in the page footer.
The destination icons for OpenCode, Brave, Artificial Analysis and Epoch AI
remain the trademarks of their owners. They appear only as link markers.

The status page ships a two-face subset of Iosevka Charon Mono from
`src/opencode_monitor/fonts/` (published to `/fonts/` with `OFL.txt`). It is
Copyright 2015-2025 The Iosevka Project Authors and licensed under the SIL Open
Font License 1.1; see `src/opencode_monitor/fonts/OFL.txt`.

The bundled `maintainable-css` skill in `.agents/skills/` keeps its own
CC BY-NC-SA 4.0 licence and sits outside the MIT grant.
