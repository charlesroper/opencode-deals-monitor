# Coding Standards

Judgement-call standards for code review (`/code-review`). Mechanical formatting, imports, CSS grammar/glossary checks, and browser assertions are enforced by `ruff`, `ty`, `pytest`, and `tests/browser_ui_check.mjs` and are omitted here.

## Domain vocabulary

- Match [GLOSSARY.md](./GLOSSARY.md) in issue titles, test names, prose, and new identifiers; avoid drifted synonyms (`unavailable`, `unlisted`, `panel`, `curated`).

## Field provenance

- When a later stage synthesizes a field (e.g. allowance inference in `merger.py`), gate on the source-of-record value from the raw source, fill per-field only where empty, and apply exclusion states (e.g. **Deprecated model**) across every provider or source that carries the field.
- **Snapshot metadata:** before adding or renaming a `ModelEntry` key, check every writer and carry-forward site; migrate legacy values under their old meaning and add a legacy-state merge test. Never reuse an existing key with new semantics.

## Renames

- After a rename, read every changed hunk in the diff before running tests; a replace-all that also rewrites newly written code (e.g. a just-added migration check) passes `pytest` when the logic lives in a JS string, and only the browser suite sees it.

## Status page (`src/opencode_monitor/html_builder.py`)

- **MaintainableCSS:** Follow [.agents/skills/maintainable-css/SKILL.md](./.agents/skills/maintainable-css/SKILL.md) for module boundaries, single-class selectors, and co-located `@media` rules. Two intentional zero-JS exceptions are permitted so progressive enhancement works without JS state classes: `.disclosure[open] > .disclosure-toggle::before` (native `<details>` state) and `main:has(.goFilter-input:not(:checked)) .modelTable-row-isNotInGo` (CSS-only **Go filter**). Sticky first-column table overrides (sticky positioning, `z-index`, mask shadows, and mobile wrapping) are permitted on `.modelTable-headCell--first` and `.modelTable-cell--first`.
- **Progressive enhancement:** Ship usable plain HTML (`<details>` **Disclosures**, CSS `:has()` **Go filter**, plain `<th>` headers with no dead `<button>` controls). JavaScript only enhances headers, sorts rows, injects the theme and **Research search** toggles, and adds `sessionStorage`/`localStorage` persistence with silent `try/catch` degradation.
- **WCAG 2.2 AA:** Preserve skip link, landmarks, table captions, `th scope`, text equivalents alongside visual cues (never colour alone), visible `:focus-visible` outlines, and contrast-checked light/dark tokens.
- **Self-contained output:** Keep `index.html` free of third-party network assets and scripts; self-hosted fonts under `fonts/` are allowed.
- **Embedded icons:** Verify alpha against the source asset before embedding; flattening services composite transparent glyphs onto white. Ship a theme variant when glyph luminance is near a theme background.
