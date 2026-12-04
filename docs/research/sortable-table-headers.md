# Accessible, user-friendly sortable table headers

Primary-source research on accessible ascending and descending sortable table headers, tailored to the single-file, progressively enhanced, MaintainableCSS status page in `opencode-deals-monitor`.

## 1. Executive summary and top recommendations

The current status page already gets two foundational patterns right: it ships plain `<th>` headers without JavaScript and injects `<button type="button">` controls only when JavaScript runs, and it places `aria-sort` on `<th>` rather than `<button>`. Five high-value gaps remain: there is no visible sort indicator on any column, screen readers receive no live announcement when rows reorder, clicking an unsorted numeric or date column sorts ascending instead of highest or newest first, `aria-sort="none"` is emitted on every unsorted `<th>` even without JavaScript, and the `Links` column is given a meaningless sort button.

Recommended changes for `opencode-deals-monitor`, ordered by user impact:

1. **Add inline SVG sort indicators inside each sort button.** Render a single inline `<svg aria-hidden="true" focusable="false">` using `currentColor`: dual up-and-down chevrons for unsorted sortable columns, a solid upward triangle (`ascending`) and a solid downward triangle (`descending`). Pair the state with single-class MaintainableCSS hooks on the button (`.modelTable-sort-isAsc`, `.modelTable-sort-isDesc`) so active state changes shape as well as colour (WCAG 1.4.1 and 1.4.11) and survives `forced-colors` mode.
2. **Announce sort changes through a polite live region.** Add one visually hidden status container (`class="visuallyHidden" role="status" aria-live="polite" aria-atomic="true"`) per table (or a single shared region at the bottom of `<main>`) and update its text on user-triggered sorts (eg `"Sorted by Go monthly, descending."`). Do not announce on initial page load or `sessionStorage` restore.
3. **Omit `aria-sort` on unsorted columns and in no-JS HTML (or keep it only on the active column).** Apply `aria-sort="ascending"` or `aria-sort="descending"` to the single actively sorted `<th>` only, removing `aria-sort` from all other headers via `removeAttribute("aria-sort")`. Keep `aria-sort="descending"` on `Go monthly` in static HTML only if documenting the server-rendered **Go order**, or apply it cleanly via JS – either way, never emit `aria-sort="none"` across all inactive headers.
4. **Use context-appropriate first-click sort directions.** Add a `data-sort-default="desc"` attribute on columns where users want highest or newest first (**Go monthly**, **Go Plus monthly**, **Estimated requests**, **Context**, **Output cap**, **Active since**, **First seen**, **Last changed**), while keeping ascending first for alphabetical text (**Model**, **ID**, **Providers**) and prices (**In $/M**, **Out $/M**, where cheapest first is more useful).
5. **Exclude non-meaningful columns from sorting.** Mark `Links` as non-sortable (no `data-sort-id`, no button, plain `<th>`). Keep `Trend` and `Badges` sortable only if their sort keys group rows usefully; otherwise drop `Links` at minimum and update `tests/test_builders.py` and `tests/browser_ui_check.mjs` accordingly.
6. **Avoid duplicating `aria-label` on both `<th>` and `<button>`.** On `Est. req. / 5 hr`, move the expanded label (`Estimated requests per five-hour window`) onto the `<button>` when JS enhances the header (or use a visually hidden expansion inside the header) so screen readers do not hear the full phrase twice.

## 2. Primary source synthesis

Five primary sources define the consensus on accessible sortable tables:

| Source | Markup and `aria-sort` | Visual indicator | Screen reader feedback | Progressive enhancement and notes |
| --- | --- | --- | --- | --- |
| **MOJ Design System** ([sortable table](https://design-patterns.service.justice.gov.uk/components/sortable-table/), [moj-frontend](https://github.com/ministryofjustice/moj-frontend)) | `<button>` inside `<th>`; `aria-sort` on `<th>` (`ascending`, `descending`, `none`). | Directional triangles (`▲` / `▼`) in header buttons. | Visually hidden `aria-live="polite"` status box (`govuk-visually-hidden`) announcing column and direction. | Plain `<th>` without JS; JS injects `<button>` and status box. |
| **GOV.UK Design System** ([table component](https://design-system.service.gov.uk/components/table/), [backlog](https://github.com/alphagov/govuk-design-system/issues/6006)) | Native `<table>`, `<thead>`, `<th scope="col">`; delegates sortable tables to ecosystem patterns (MOJ, NHS). | Stresses discoverability without relying on colour alone. | Flags inconsistent native `aria-sort` announcements as a key blocker. | Prioritises usable static HTML and generous touch targets. |
| **W3C WAI-ARIA 1.2 & APG** ([aria-sort](https://www.w3.org/TR/wai-aria-1.2/#aria-sort), [Sortable Table Example](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/)) | Native HTML table (not `role="grid"`); `<button>` inside `<th>`; `aria-sort` on `<th>` only, on one column at a time; omits `aria-sort` on unsorted headers; non-sortable columns omit `<button>`. | `<span aria-hidden="true">` inside `<button>` for triangle glyphs so icons never leak into the accessible name. | Relies on `aria-sort` on `<th>`; removes `aria-sort` from previously sorted header on change. | Explicitly distinguishes sortable headers from plain non-sortable `<th>` cells. |
| **USWDS** ([table component](https://designsystem.digital.gov/components/table/)) | `data-sortable` on `<th>` opts columns into sorting; JS injects `.usa-table__header__button`; `aria-sort` on `<th>`. | Dual-arrow SVG when unsorted; single directional arrow when sorted; active column highlight. | Dedicated `.usa-table__announcement-region` (`aria-live="polite"`) after the table; warns authors not to hardcode conflicting `aria-label`s. | Opt-in per column via `data-sortable`; plain `<th>` without JS. |
| **Adrian Roselli** ([Sortable Table Columns](https://adrianroselli.com/2021/04/sortable-table-columns.html)) | `<button>` inside `<th>`; `aria-sort` on `<th>` only; **remove** `aria-sort` when unsorted rather than setting `aria-sort="none"`. | Inline SVG: hollow/stroked dual chevrons when unsorted, solid filled triangle when sorted; explicit `forced-colors` support using system colours (`ButtonText` / `CanvasText`). | Uses an `aria-live` region because screen readers inconsistently announce `aria-sort` mutations on click; cautions against verbose custom button labels. | Pairs with [Under-Engineered Responsive Tables](https://adrianroselli.com/2020/11/under-engineered-responsive-tables.html) (`role="region"`, `tabindex="0"`, `aria-labelledby`), which this project already uses. |

**WCAG 2.2 AA requirements directly governing sortable headers:**

- **1.4.1 Use of Color** ([Understanding 1.4.1](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)): Colour cannot be the sole means of showing that a column is sorted or which direction is active. Shape change (dual chevron -> single directional triangle) satisfies this.
- **1.4.11 Non-text Contrast** ([Understanding 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)): Sort icons and focus indicators are UI component visuals and must achieve at least **3:1** contrast against the header background (`--color-surface`).
- **2.4.7 Focus Visible** ([Understanding 2.4.7](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html)): Keyboard focus on every sort button must remain clearly visible and unclipped inside sticky `<th>` cells.
- **2.5.8 Target Size (Minimum)** ([Understanding 2.5.8](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)): Pointer targets must be at least **24 by 24 CSS pixels**.
- **4.1.2 Name, Role, Value** ([Understanding 4.1.2](https://www.w3.org/WAI/WCAG22/Understanding/name-role-value.html)): Sortable headers must expose a button role, an accurate accessible name without icon noise, and programmatic sort state via `aria-sort`.
- **4.1.3 Status Messages** ([Understanding 4.1.3](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html)): Reordering table rows without moving focus is a status change that must be programmatically determinable via a live region (`role="status"` or `aria-live="polite"`).

## 3. Detailed guidance by topic

### Markup and progressive enhancement

All primary sources agree on the same core pattern: keep native `<table>`, `<thead>`, `<th scope="col">` and `<tbody>` semantics, and place a native `<button type="button">` inside each sortable `<th>` rather than attaching click handlers to `<th>` ([W3C APG](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/), [Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html)). Never reach for ARIA `role="grid"` for a read-only data table.

For progressive enhancement, ship plain `<th>` text in HTML and inject `<button type="button">` via JavaScript on load ([MOJ](https://design-patterns.service.justice.gov.uk/components/sortable-table/), [USWDS](https://designsystem.digital.gov/components/table/)). Without JavaScript, users get clean table headers with no dead interactive controls, which matches `CODING_STANDARDS.md`.

### Visual sort indicators and forced-colors

**Discoverability of unsorted columns:** Sighted users cannot tell a column is sortable if headers look identical to static text until hovered. Both [USWDS](https://designsystem.digital.gov/components/table/) and [Adrian Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html) display a neutral dual up-and-down indicator on unsorted sortable columns so sortability is visible at rest without clutter.

**Arrow direction convention:** The dominant web convention – used by [USWDS](https://designsystem.digital.gov/components/table/), [MOJ](https://design-patterns.service.justice.gov.uk/components/sortable-table/) and general UX guidance – is:

- **Ascending** (`A -> Z`, `0 -> 9`, oldest -> newest): upward-pointing arrow or triangle.
- **Descending** (`Z -> A`, `9 -> 0`, newest -> oldest): downward-pointing arrow or triangle.

While a minority of desktop tools invert this (visualising a small-to-large pyramid), upward = ascending and downward = descending is the standard across web design systems. Keeping a consistent directional glyph paired with the active column's visible rows removes ambiguity.

**Rendering mechanism for a single-file page:**

| Approach | Pros | Cons | Verdict |
| --- | --- | --- | --- |
| **Inline SVG** (`aria-hidden="true"`, `currentColor`) | Crisp at any zoom; zero font-fallback variance; shape can change between dual stroked chevrons (unsorted) and solid filled triangle (sorted); respects `forced-colors` automatically when using `currentColor`. | Adds a few bytes per header when injected by JS. | **Recommended.** |
| **CSS border triangles** (`::after`) | Zero markup. | Borders disappear or invert unpredictably in Windows High Contrast (`forced-colors`) mode; harder to draw crisp dual chevrons. | Avoid. |
| **Unicode glyphs** (`▲`, `▼`, `⇅`) | Minimal code. | Font fallback varies across OSes; `▲`/`▼` are already used for **Trend** markers in this page's `Trend` column; unhidden pseudo-element content can be read aloud by some screen readers unless suppressed. | Avoid for sort headers. |

Following [Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html), using **dual chevrons** (stroked lines, muted or secondary ink with >= 3:1 contrast against `--color-surface`) when unsorted and switching to a **solid filled triangle** (primary text ink `currentColor`) when sorted gives a clear shape change (WCAG 1.4.1), avoids visual collision with the `Trend` column's coloured `▲`/`▼` glyphs, and adapts cleanly to `@media (forced-colors: active)` where `currentColor` maps to `ButtonText`.

### Accessible names and `aria-sort`

- **Placement:** Put `aria-sort` on `<th>`, never on `<button>` ([W3C ARIA 1.2](https://www.w3.org/TR/wai-aria-1.2/#aria-sort), [W3C APG](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/), [Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html)).
- **Single active column; omit `aria-sort="none"`:** WAI-ARIA 1.2 states that authors should apply `aria-sort` to only one header at a time. Both [W3C APG](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/) and [Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html) recommend removing `aria-sort` completely (`th.removeAttribute("aria-sort")`) on inactive columns rather than setting `aria-sort="none"`, which adds redundant verbosity or noise in some screen readers.
- **Keep button labels clean:** Do not bake the current sort state into the button's `aria-label` when `aria-sort` is already on `<th>`, as this causes double announcements or contradictory cues ([Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html), [USWDS](https://designsystem.digital.gov/components/table/)).
- **Abbreviated headers (`Est. req. / 5 hr`):** If `aria-label` is set on `<th>` in static HTML to expand an abbreviation, copying it onto `<button>` while leaving it on `<th>` can cause screen readers to read the expanded label twice (once for the column header, once for the button). Either move `aria-label` from `<th>` to `<button>` during JS enhancement (removing it from `<th>`), or render the abbreviation with an `aria-hidden="true"` visible label and a `.visuallyHidden` full label inside the header so both `<th>` and `<button>` derive one clean name.

### Live announcements (`aria-live`)

Screen readers do not reliably announce `aria-sort` attribute mutations when a user activates a sort button ([Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html), [MOJ](https://github.com/ministryofjustice/moj-frontend), [USWDS](https://designsystem.digital.gov/components/table/)). Without an explicit status message, a blind user clicking a sort header may hear nothing at all and not know whether the rows reordered or in which direction (WCAG 4.1.3).

All three practical design-system sources ([MOJ](https://github.com/ministryofjustice/moj-frontend), [USWDS](https://designsystem.digital.gov/components/table/) and [Roselli](https://adrianroselli.com/2021/04/sortable-table-columns.html)) solve this with a visually hidden polite live region:

```html
<div class="visuallyHidden" role="status" aria-live="polite" aria-atomic="true"></div>
```

On user click, write a short sentence naming the column and new direction, eg `"Sorted by Go monthly, descending."`. Keep two edge cases in mind:

- **Do not populate on page load or `sessionStorage` restore**, only on explicit user interaction, so screen readers do not interrupt page load.
- **Clear or vary text if needed**, though because every click toggles direction (`ascending` <-> `descending`), the string naturally changes on every activation.

### First-click sort direction and column sortability

**Context-driven first click:** Defaulting every unsorted column to ascending forces users to click twice on metrics and dates where the highest or newest rows are almost always the target. UX guidance recommends matching first-click direction to the data type:

- **Descending first (highest or newest at top):** Allowances and capacities (**Go monthly**, **Go Plus monthly**, **Estimated requests**, **Context**, **Output cap**), and dates (**Active since**, **First seen**, **Last changed**).
- **Ascending first (A -> Z or cheapest at top):** Text labels (**Model**, **ID**, **Providers**, **Badges**) and prices (**In $/M**, **Out $/M**).

Subsequent clicks on the active column simply toggle between `ascending` and `descending`.

**Excluding non-sortable columns:** Both [W3C APG](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/) (which leaves `Address` as a plain `<th>`) and [USWDS](https://designsystem.digital.gov/components/table/) (which opts columns in with `data-sortable`) leave columns non-sortable when ordering them has no user value. Adding dead or arbitrary sort buttons increases Tab-stop fatigue for keyboard users and implies meaningful ordering where none exists.

In `opencode-deals-monitor`:

- **`Links`** has no `data-value` and renders nearly identical destination badges (`AA`, `Brave`, `Console`) on every row; sorting it produces arbitrary alphabetical ordering of concatenated link labels. It should be **non-sortable**.
- **`Trend`** sorts on `data-value` (`"up"`, `"down"`, `""`) and **`Badges`** sorts on space-joined badge names. Both can group rows, though `Trend` would be clearer if `data-value` were numeric (`2` = better, `1` = worse, `0` = none) with descending first so improved models rise to the top.

### Target size, focus visibility and MaintainableCSS

- **Target size (WCAG 2.5.8):** `min-height: 24px` with `width: 100%` and full-cell padding (`padding: var(--space-s) var(--space-m)`) already meets the 24×24px minimum. Increasing `min-height` slightly (or keeping comfortable vertical padding so rendered button height sits around 36–44px) improves touch usability without breaking dense table rows.
- **Focus visibility inside sticky headers (WCAG 2.4.7):** Because `.modelTable-headCell` is `position: sticky; top: 0` inside `.tableScroll { overflow: auto }`, a standard outward focus ring gets clipped at the top and left edges. Keeping `outline-offset: -2px` on `.modelTable-sort:focus-visible` (already present in `html_builder.py`) ensures the focus ring stays visible inside the cell bounds.
- **MaintainableCSS compliance:** `.agents/skills/maintainable-css/SKILL.md` (Section 3, *State and ARIA pairing*) explicitly instructs: *"Use `aria-expanded`, `aria-selected`, `aria-invalid` and `hidden` for assistive technology, and apply the matching `.module-isState` class for visual styling rather than styling `[aria-*]` attribute selectors alone."* Therefore, do **not** style sort arrows with `th[aria-sort="ascending"] .modelTable-sort`. Instead, toggle single-class state hooks on the button (or icon):
  - `.modelTable-sort` (base button: flex layout aligning label text and icon)
  - `.modelTable-sort-icon` (inline SVG wrapper)
  - `.modelTable-sort-isAsc` / `.modelTable-sort-isDesc` (state classes on the button, paired with `aria-sort="ascending"` / `aria-sort="descending"` on the parent `<th>`)

  Using single-class selectors keeps specificity flat (`0,1,0`) and satisfies every rule in `CODING_STANDARDS.md` and `tests/test_builders.py`.

## 4. Gap analysis against `src/opencode_monitor/html_builder.py`

| Area | Current implementation (`html_builder.py`) | Gap | Minimal, constraint-compliant fix |
| --- | --- | --- | --- |
| **Visual sort indicators** | Lines 736–757: `.modelTable-sort` only underlines on `:hover` / `:focus-visible`. No arrow or icon exists. | Sighted users cannot tell which column is sorted, which direction is active, or which columns are sortable. | Inject a small inline `<svg class="modelTable-sort-icon" aria-hidden="true" focusable="false">` inside each `.modelTable-sort` button. Style unsorted dual chevrons by default and swap to a single filled up/down triangle via `.modelTable-sort-isAsc` and `.modelTable-sort-isDesc` (single-class MaintainableCSS). |
| **Live announcements** | Lines 1174–1213 (`sortTable`): updates DOM and `aria-sort`, with no live region. | Screen readers may announce nothing when rows reorder (WCAG 4.1.3). | Add one `<div class="visuallyHidden" role="status" aria-live="polite" aria-atomic="true"></div>` (reusing existing `.visuallyHidden`) and set its `textContent` on user click only (not on `restoreState`). |
| **`aria-sort="none"`** | Lines 1622–1631 (`_th`) and 1183–1186 (`sortTable`): emits `aria-sort="none"` on all inactive headers in static HTML and JS. | Adds unnecessary ARIA attributes in no-JS HTML and inactive headers against W3C APG and Roselli guidance. | Omit `aria-sort` in `_th` unless `default` is `"ascending"` or `"descending"`. In `sortTable`, call `other.removeAttribute("aria-sort")` instead of `setAttribute("aria-sort", "none")`. |
| **First-click direction** | Lines 1268–1271: always sets `ascending` when `aria-sort !== "ascending"`. | Clicking **Est. req. / 5 hr**, **Go Plus monthly**, **Context**, **Active since** or **Last changed** sorts lowest/oldest first, forcing a second click. | Add `default_dir` (`data-sort-default="descending"`) on numeric allowance/capacity/date headers in `_th`. On click of an unsorted header, use `th.dataset.sortDefault \|\| "ascending"`; on click of an active header, flip direction. |
| **Non-sortable `Links` column** | Lines 1880 (`_shared_head_cells`) and 1256–1267: wraps `Links` in a sort button despite no `data-value` in `_links_cell` (line 1692). | Arbitrary sort order and an unnecessary Tab stop. | Make `Links` a plain `<th class="modelTable-headCell" scope="col">Links</th>` with no `data-sort-id`. In JS, enhance only `headers` that have `th.dataset.sortId`. Update `test_every_column_is_sortable` in `tests/test_builders.py` and the `thCount === btnCount` assertion in `tests/browser_ui_check.mjs`. |
| **Duplicate `aria-label` on `Est. req. / 5 hr`** | Lines 1263–1264: copies `aria-label` from `<th>` onto `<button>` without removing it from `<th>`. | Screen readers can read the expanded label twice (header + button). | When copying `aria-label` onto `<button>`, call `th.removeAttribute("aria-label")` so only the interactive control carries it (or use a `.visuallyHidden` span inside the header text). |
| **Sticky header & focus** | Lines 631–646 & 755–757: `outline-offset: -2px` and `min-height: 24px`. | Already sound. | Preserve `outline-offset: -2px` and flex alignment so the sort icon never wraps awkwardly or clips focus outlines. |

## 5. Sources

- Ministry of Justice Design System – Sortable table component: https://design-patterns.service.justice.gov.uk/components/sortable-table/
- Ministry of Justice `moj-frontend` repository (sortable table source and accessibility discussions): https://github.com/ministryofjustice/moj-frontend
- GOV.UK Design System – Table component: https://design-system.service.gov.uk/components/table/
- GOV.UK Design System – Table backlog discussion (Issue #6006): https://github.com/alphagov/govuk-design-system/issues/6006
- W3C WAI-ARIA 1.2 – `aria-sort` specification: https://www.w3.org/TR/wai-aria-1.2/#aria-sort
- W3C WAI-ARIA Authoring Practices Guide (APG) – Sortable Table Example: https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/
- U.S. Web Design System (USWDS) – Table component (Sortable table rows): https://designsystem.digital.gov/components/table/
- Adrian Roselli – Sortable Table Columns: https://adrianroselli.com/2021/04/sortable-table-columns.html
- Adrian Roselli – Under-Engineered Responsive Tables: https://adrianroselli.com/2020/11/under-engineered-responsive-tables.html
- W3C WCAG 2.2 – Understanding 1.4.1 Use of Color: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html
- W3C WCAG 2.2 – Understanding 1.4.11 Non-text Contrast: https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html
- W3C WCAG 2.2 – Understanding 2.4.7 Focus Visible: https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html
- W3C WCAG 2.2 – Understanding 2.5.8 Target Size (Minimum): https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html
- W3C WCAG 2.2 – Understanding 4.1.2 Name, Role, Value: https://www.w3.org/WAI/WCAG22/Understanding/name-role-value.html
- W3C WCAG 2.2 – Understanding 4.1.3 Status Messages: https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html
