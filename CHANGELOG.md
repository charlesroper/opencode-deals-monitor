# Changelog

This changelog records notable changes to OpenCode Go Deals Monitor. Versions use calendar versioning (CalVer, `YYYY.M.D`) and match `pyproject.toml`. The first CalVer release, `2026.11.30`, includes the initial `0.1.0` work from 22-30 November 2026. This changelog omits automated deployments that only refresh monitor state and bump the version.

`README.md` documents current behaviour; `GLOSSARY.md` defines domain terms.

## 2026.12.21

### Changed

- Replaced the Pydantic AI benchmark columns with **Arena** and **Epoch ECI** columns. **Arena score** comes from Arena.ai's Code Arena leaderboard under CC BY 4.0, and **Epoch ECI** comes from Epoch AI's ECI CSV under CC BY 4.0. Both columns sort numerically, link to each source, and show `—` when unscored.
- Recorded benchmark matching and failure handling in ADR 0004, covering deterministic matching, variant tie-breaking, independent per-source guards and the non-tracked display-metadata boundary. Updated `GLOSSARY.md`, `README.md` and `AGENTS.md`.
- Moved Epoch AI model page links into the **Epoch ECI** column and removed the Epoch chip from the Links column. The page footer credits Arena.ai and Epoch AI under CC BY 4.0.
- Replaced the Pydantic AI match report with `scripts/benchmark_report.py` and `docs/agents/benchmark-match-report.md`, covering **Arena score** and **Epoch ECI** coverage and unmatched models.
- Trimmed **Model started** **Change entries** in **Recent changes** and the Atom feed. An entry now lists only the starting **Tracked field** values that are set, and shows `No allowances or Estimated requests` in place of four `none` lines when a model has no **Go allowance**, **Go Plus allowance** or **Estimated requests**.

### Removed

- Removed the Pydantic AI benchmark enrichment, configuration, column, tests and match report tooling. Existing state files with retired fields load cleanly.

## 2026.12.17

### Added

- Added starting **Tracked field** values to **Model started** **Change entries** in **Recent changes** and the Atom feed. New entries store these values. Older entries use values from the current snapshot.

### Fixed

- Fixed the `is_deprecated` **Tracked field** to render as `yes` or `no` instead of `True` or `False`.

## 2026.12.16

### Added

- Added the canonical model version to **Model identity**. A canonical version change under one **Provider listing** creates **Model ended** and **Model started** events. A display-name change remains a **Tracked field** update. The page refreshes cached review links and OpenCode links when the name or canonical ID changes.
- Recorded the DeepSeek V4.1 Flash transition from canonical version 1017 to 1214 as **Model ended** and **Model started** entries.

### Changed

- Changed **Subscribe** to link directly to the Atom feed. The feed icon now sits inside the link.

## 2026.12.12

### Added

- Added a segmented toggle for the light/dark theme. The toggle follows the system preference by default and saves an override.
- Added a segmented toggle for **Research search** with `Brave Ask` and `Google AI Mode` options.
- Added a thumb that slides between options on both toggles. Both toggles respect `prefers-reduced-motion`.

### Changed

- Replaced DuckDuckGo AI search with Google AI Mode in **Research search**.
- Migrated stored DuckDuckGo choices to Google AI Mode.
- Kept Brave Ask as the default in static HTML and Atom feed links.
- Changed **Deprecated model** status to follow any provider that marks a model deprecated.
- Recorded deprecation flips as **Change entries**. Deprecation counts against the reader; restoration counts in their favour.
- Changed unlimited allowance inference to fill only empty fields. The inference keeps Console-supplied estimates and applies only to models that `models.dev` marks free.

## 2026.12.10

### Fixed

- Fixed **Go model** membership for free models in the `opencode-go` provider. These models remain **Go models** even when the Go console omits them from its allowance table. They receive unlimited Go and Go Plus allowances and **Estimated requests**.
- Excluded **Deprecated models** from **Go model** membership.

## 2026.12.9

### Added

- Added `pydantic_ai_score`, `pydantic_ai_combined_score`, `pydantic_ai_url` and `pydantic_ai_checked` from the Pydantic AI Model Registry to model data and `deals.json`.
- Added a sortable column for **Pydantic AI** to the status page. The column links each model's 0-100 **Pydantic AI registry score** to its registry page. It shows the **Pydantic AI Combined score** beneath the score.
- The monitor refreshes registry data on every normal run. Failed, malformed, empty or sharply reduced responses keep the previous values and check date. The monitor never applies partial pages.
- Added `scripts/pydantic_ai_report.py` and `docs/agents/pydantic-ai-match-report.md` to report matched and unmatched models. The matcher uses exact signals only and no alias map.

### Changed

- Treated changes to a **Pydantic AI registry score** as display metadata, not **Change entries**. They do not appear in **Recent changes**, the Atom feed, **Last changed** dates or **Trend** markers.

## 2026.12.6

### Changed

- Changed the monitor schedule to run every 6 hours at 02:23, 08:23, 14:23 and 20:23 UTC.
- Deployments now bump the CalVer version automatically. They also render the page against the deployed commit.
- Changed local preview from Node to Python (`scripts/preview.py`).

## 2026.12.5

### Changed

- Improved sortable table headers with sort indicators in inline SVG and sort announcements in a live region. `aria-sort` now appears only on the active column. Allowance, capacity, date and trend columns now start descending. The page does not sort the Links column.
- Added a footer byline and reworked the footer into lists for Data and Sources. The lists align link icons and include an always-visible link note.
- Enlarged the type scale and softened link underlines and PageSpeed score rings. Aligned the **Go filter** with the **Table key**. Kept "OpenCode Go" together on one line.

## 2026.12.4

### Added

- Wrapped **Recent changes** in a closed **Disclosure**. A `#chg-...` link now opens the **Disclosure** and scrolls to the **Change entry**.
- Added a light/dark theme toggle with JavaScript. The toggle follows the system preference by default and saves an override in `localStorage`. The page omits the toggle when JavaScript is disabled.
- Bounded table scroll regions and made column headers sticky. Made the **Model** column sticky. Made the **Table key** and **Go filter** stick to the top of the viewport.
- Added the site icon beside the page title.

### Changed

- Clarified status notices and CLI error messages for degraded console scrapes, invalid `--render-only` use and `models.dev` failures.
- Updated screen-reader labels for **Estimated requests** to say "per five hours".

## 2026.12.2

### Added

- Tracked Go and Go Plus **Estimated requests** from the Go console in `deals.json` (`go_estimated_requests_per_5h`, `go_plus_estimated_requests_per_5h`).
- Added **Request bar pairs** to the status page with one logarithmic scale across the page. Bars show exact figures and use `∞` for unlimited values.
- Self-hosted a subset of the Iosevka Charon Mono font and its OFL licence. The page makes no requests to third-party assets.
- Added a description, canonical URL, Open Graph tags and Twitter card tags for search engine optimisation (SEO).
- Added `robots.txt`, `sitemap.xml` and a 512px site icon.
- Added a Content Security Policy with SHA-256 hashes.
- Added PageSpeed Insights scores to the footer.
- Added an on-demand Lighthouse check (`scripts/lighthouse_check.mjs`). The check requires scores of 100 for Accessibility, Best practices and SEO.

### Changed

- Grouped **Recent changes** and Atom entries by model with **Trend** markers and colours.
- Flipped the **Go filter** to `Show models not in Go` and left it unchecked by default. The checkbox adds **Not in Go** rows when checked.
- Improved contrast, sticky-focus clearance, colourblind-safe trend colours and scroll restoration.
- Trimmed table row DOM and added `content-visibility` to table containers and **Recent changes** entries.

### Fixed

- Fixed numeric sort order for unlimited allowances (`∞`).
- Fixed fragment scroll offsets and table alignment.

## 2026.11.30

### Added

- Added the `opencode-monitor` CLI and a GitHub Actions workflow that ran daily.
- The workflow fetches `models.dev` and the OpenCode Go console. It merges model records with allowances and badges. It diffs snapshots and publishes `index.html`, `feed.xml`, `deals.json` and `icon.png` to GitHub Pages.
- The workflow commits state changes. It pushes a keepalive commit after 45 days without repository activity.
- Added CLI flags `--dry-run`, `--force`, `--render-only`, `--verbose`, `--json-fixture`, `--html-fixture` and `--no-link-check`. Quiet days exit `0` without writes. A `models.dev` failure exits `1` without writes. A degraded console scrape carries forward previous allowances and exits `2`.
- Added a status page with collapsed **Disclosures** for **New**, **Free models**, **Limited time** and **All tracked models**, plus **Recent changes**. Readers can sort tables by column with **Go order** tie-breaks. The page works without JavaScript; inline JavaScript adds sort controls and saved UI state.
- The page shows **Heat tiers** and flags for **New** and **Recently changed** models. It also shows **Trend** markers, a **Table key** and a **Go filter**.
- Model names link to OpenCode, Artificial Analysis or Brave Ask research. The page prefers OpenCode links, then Artificial Analysis links. The Links column lists Brave Ask, OpenCode, Artificial Analysis and Epoch AI where each exists. External links open in a new tab.
- **Recent changes** and Atom entries add research links to Brave Ask. The page uses embedded icons and the feed links to a 128px PNG icon. The page makes no third-party asset requests.
- Added an Atom feed with valid metadata and links to **Recent changes** permalinks. It published the `deals.json` snapshot and stored monitor state in `data/state.json` and `data/history.json`.

### Changed

- Switched package version from `0.1.0` to CalVer (`2026.11.30`). The page footer now shows the version, git short SHA and a link to the source on GitHub.
