# Coding Standards

Judgement-call standards for code review (`/code-review`). Mechanical formatting, imports, and lint rules are enforced by `ruff`, `pytest`, and `tests/browser_ui_check.mjs` and are omitted here.

## Domain vocabulary

- Match [GLOSSARY.md](./GLOSSARY.md) in issue titles, test names, and new identifiers (**Go model**, **Not in Go**, **Disclosure**, **Go filter**); avoid drifted synonyms (`unavailable`, `unlisted`, `panel`, `curated`).

## Status page (`src/opencode_monitor/html_builder.py`)

- **MaintainableCSS:** Keep cascade layers in order (`reset, tokens, base, layout, components`), name classes in `lowerCamelCase` (`.module-component`, `-isState`, `--modifier`), prefer flat single-class selectors, and co-locate `@media` rules with their owning module. Two intentional zero-JS exceptions are permitted so progressive enhancement works without JS state classes: `.disclosure[open] > .disclosure-toggle::before` (native `<details>` state) and `main:has(.goFilter-input:checked) .modelTable-row-isNotInGo` (CSS-only **Go filter**).
- **Progressive enhancement:** Ship usable plain HTML (`<details>` **Disclosures**, CSS `:has()` **Go filter**, plain `<th>` headers with no dead `<button>` controls). JavaScript only enhances headers, sorts rows, and adds `sessionStorage` persistence with silent `try/catch` degradation.
- **WCAG 2.2 AA:** Preserve skip link, landmarks, table captions, `th scope`, text equivalents alongside visual cues (never colour alone), visible `:focus-visible` outlines, and contrast-checked light/dark tokens.
- **Self-contained output:** Keep `index.html` free of external network assets, web fonts, or third-party scripts.
