# Modern MaintainableCSS skill

An agent skill for writing, refactoring and reviewing semantic, modular CSS grounded in Adam Silver's [MaintainableCSS](https://maintainablecss.com/) and augmented with modern CSS features.

## Why it works for humans and agents

MaintainableCSS was designed so developers can edit or delete styles without breaking unrelated parts of a website. The same constraints solve the most common failure modes of coding agents:

- **One-grep traceability:** Full literal class names (`.basket-removeButton`, `.searchResults-isLoading`) let a human or agent locate HTML, CSS, JavaScript and automated tests in one search.
- **Low blast radius:** Encapsulated modules and flat single-class selectors let you edit or delete one module without reading the whole stylesheet to prevent regressions.
- **Small context footprint:** Feature folders and co-located `@media` and `@container` queries keep a module's rules in one file instead of spreading them across viewport stylesheets.
- **Deterministic cascade:** `@layer`, `:where()` and flat specificity remove the specificity arms race that leads agents to nest deep selectors or add `!important`.

## Core concepts

Every class follows one grammar using `lowerCamelCase` for multi-word tokens (`<module>[-<component>][-<state>|--<modifier>]`), keeping hyphens strictly as structural delimiters:

- **Semantic naming ([Semantics](https://maintainablecss.com/chapters/semantics/)):** Name elements by what they are (`.basket`, `.orderSummary`), never by appearance (`.red`, `.mt-4`), so one class serves HTML, CSS, JavaScript and tests.
- **Modules and components ([Modules](https://maintainablecss.com/chapters/modules/)):** Apply the standalone test – if a UI unit can exist outside its parent, make it a `.module` (`.userMenu`); otherwise make it a `.module-component` (`.siteHeader-logo`).
- **Encapsulation ([Conventions](https://maintainablecss.com/chapters/conventions/), [IDs](https://maintainablecss.com/chapters/ids/)):** Prefix components with their module name and style with single classes so parent rules cannot bleed into nested modules, reserving `id` attributes for labels, anchors and ARIA wiring.
- **State and three-tier JavaScript hooks ([State](https://maintainablecss.com/chapters/state/), [JavaScript](https://maintainablecss.com/chapters/javascript/)):** Style state with flat prefixed classes (`.basket-isEmpty`, `.searchResults-loading`) or `.globalState-isHidden` when visuals match everywhere, pairing ARIA attributes only where assistive technology needs them.
- **Modifiers and opt-in reuse ([Modifiers](https://maintainablecss.com/chapters/modifiers/), [Reuse](https://maintainablecss.com/chapters/reuse/)):** Use `--modifier` for small visual tweaks (`.button--secondary`), split divergent layouts into separate modules (`.miniBasket`) and opt in to shared rules via tokens, wrapper modules or comma-delimited context-free selectors.
- **Parallel versioning ([Versioning](https://maintainablecss.com/chapters/versioning/)):** For A/B tests and redesigns, duplicate the module under a new name (`.basket2`, `.basket2-title`) alongside `.basket` with zero shared overrides, then delete the retired version in one pass.
- **File organisation ([Organisation](https://maintainablecss.com/chapters/organisation/)):** Group stylesheets in feature folders (`basket/basket.css` plus `global/`) or a single CSS directory (`vendor/` and `yourApp/`).

## Modern CSS augmentations

This skill drops obsolete IE6 and IE9 browser-support rationales from the 2016 guide and adds five modern CSS practices with guardrails:

| Feature | Role | Guardrail |
| --- | --- | --- |
| `@layer` | Orders `reset`, `base`, `modules` and `states` explicitly. | Keep vendor and base rules below `modules`. |
| `:where()` | Sets reset and base element defaults at zero specificity. | Use for base rules so module classes always win. |
| Custom properties (`--*`) | Shares design tokens across modules and varies states cleanly. | Reuse existing tokens; avoid single-use local variables. |
| Co-located `@media` and `@container` | Keeps responsive rules beside the owning module. | Adapt to content and container size, not device breakpoints. |
| Native CSS nesting | Keeps pseudo-classes (`&:hover`) and queries beside the selector. | Avoid nested descendant selectors and `&-` / `&--` concatenation so grep stays exact. |

## Skill files

- [SKILL.md](./SKILL.md): Agent instructions, mode routing (author, refactor, review), core rules and the six-gate verification bar.
- [references/maintainable-css-manual.md](./references/maintainable-css-manual.md): Worked before-and-after patterns for cascade bleed, opt-in reuse, three-tier JavaScript state, parallel versioning, folder layout and modern CSS.

## Install

- Install this skill globally:

  ```bash
  npx skills add -g charlesroper/skills --skill maintainable-css
  ```

- Install this skill in the current repository:

  ```bash
  npx skills add charlesroper/skills --skill maintainable-css
  ```
