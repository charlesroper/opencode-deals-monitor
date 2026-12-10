---
name: maintainable-css
description: >-
  MaintainableCSS (modernised) for authoring semantic modular CSS, refactoring
  high-specificity or utility-class stylesheets, and reviewing HTML and CSS
  architecture.
license: CC BY-NC-SA 4.0 concepts from maintainablecss.com, adapted for project use
metadata:
  author: Charles Roper
  based_on: Adam Silver's MaintainableCSS
  source: https://maintainablecss.com/
  version: "3.0"
---

# Modern MaintainableCSS

Semantic, encapsulated, flat-specificity CSS grounded in Adam Silver's MaintainableCSS and augmented with modern CSS (`@layer`, custom properties, `@container`, `:where()`).

## Modes and reference

- **Author:** Check existing module and `--*` token names in the repo first, map boundaries with the **standalone test**, then write semantic markup and flat single-class CSS.
- **Refactor:** Grep every target class across HTML, CSS, JS, and tests before renaming; update markup and callers together, then rewrite selectors and remove dead rules.
- **Review:** Audit markup and CSS against every rule below and report failures against the Verification bar.

Read [references/maintainable-css-manual.md](references/maintainable-css-manual.md) when resolving nested **cascade bleed**, **opt-in reuse** (comma-delimited selectors vs wrapper modules), **3-tier JS state**, **parallel versioning**, folder organisation, or modern CSS patterns (`@layer`, custom properties, restricted nesting).

## Core rules

### 1. Naming and flat specificity

Every class follows one delimiter grammar with `lowerCamelCase` for multi-word tokens:

```css
.<module>[-<component>][-<state>|--<modifier>]
```

- **Hyphens are delimiters:** Write `.searchResults-heading`, keeping multi-word tokens in `lowerCamelCase` so module, component, state, and modifier segments parse unambiguously.
- **Semantic hooks:** Name elements by domain role (`.basket`, `.orderSummary`, `.primaryNav`) so one full literal class name serves HTML, CSS, JS, automated tests, and single-grep lookup.
- **Flat specificity:** Target classes directly (`.searchResults-heading`). Reserve `id` attributes for label associations, fragment anchors, and `aria-*` wiring. Reserve `!important` strictly for overriding unmodifiable inline third-party styles.

### 2. Modules and encapsulation

- **Standalone test:** Ask whether a UI unit can exist independently outside its parent. Independent units become `.module` (`.logo`, `.userMenu`); dependent parts become `.module-component` (`.siteHeader-logo`, `.basket-title`).
- **Encapsulation:** Prefix every component with its module name (`.basket-heading`, not `.basket .heading`) and put explicit component classes on children of any container that can host nested modules to prevent **cascade bleed**.
- **Tag-selector exceptions:** Unscoped descendant tag selectors (`.prose p`, `.prose ul`) are safe in leaf prose containers that host zero child modules. Global element rules (`h1 {}`) are safe only when semantic HTML matches one uniform visual design site-wide.

### 3. State, JavaScript, and ARIA

- **Flat prefixed states:** Apply both the base class and the owner-prefixed state class (`<div class="basket basket-isEmpty">`, `.searchResults-loading`, `.basket-hasProducts`, `.nav-item-isActive`), styled as a single flat selector.
- **3-tier JS state:**
  1. Pass a module-specific state class (`moduleA-isHidden`) when visual transitions vary per module.
  2. Use `.globalState-*` (`.globalState-isHidden`) when visual rendering is identical everywhere.
  3. Default shared JS components to `.globalState-*` and accept a per-instance override when a module looks different.
- **JS and test hooks:** Use semantic classes by default; use `data-*` attributes as an optional escape hatch for shared JS widgets decoupled from styling.
- **ARIA:** Add ARIA attributes (`aria-expanded`, `aria-selected`, `aria-invalid`, `hidden`) when assistive technology needs them, paired with state classes rather than styling `[aria-*]` selectors alone.

### 4. Modifiers and opt-in reuse

- **Bounded modifiers:** Use `--modifier` (`.button--secondary`, `.categoryHeader--boys`) only for small, well-understood visual deltas where structure and behaviour stay identical. Split structural or layout divergences into a separate module (`.miniBasket`, `.orderSummary`).
- **Separate domain concepts:** Keep distinct concepts in separate modules even when their CSS looks similar today (`.basket` vs `.orderSummary`).
- **Opt-in reuse** (in order of preference):
  1. Share design values via global CSS custom properties (`--*` tokens).
  2. Upgrade a repeated multi-element pattern into a standalone wrapper module (`.checkoutActions`).
  3. Comma-delimit context-free visual rules (`.basket-removeButton, .login-submitButton`) while keeping layout properties (`margin`, `width`, `grid-area`) on each unique component; remove a selector the moment it deviates. Grep full class names across the repo before editing or deleting a module so cross-file comma lists stay in sync.
  4. Use preprocessor mixins judiciously only for patterns vanilla CSS cannot express cleanly.

### 5. Parallel versioning and organisation

- **Parallel versioning:** For A/B tests and redesigns, duplicate the module under a new name (`.basket2`, `.basket2-title`) alongside `.basket` with zero shared overrides, then delete the retired module in one edit.
- **Organisation:** Group stylesheets either in feature/module folders (`basket/basket.css` + `global/`) or a single CSS directory (`vendor/`, `yourApp/global.css`, `yourApp/basket.css`) so every module is easy to find and delete.

### 6. Modern CSS augmentations

- **Cascade layers (`@layer`):** Declare explicit layer order (`@layer reset, base, modules, states;`) so vendor and base rules stay below modules.
- **Zero-specificity resets (`:where()`):** Wrap global element defaults in `:where(...)` so module classes always win.
- **Custom properties (`--*`):** Reuse existing global `--*` tokens for shared design values; add module-scoped `--*` properties only when a state, modifier, or breakpoint varies that value.
- **Co-located `@media` and `@container`:** Place responsive and container queries directly beside the owning module, adapting layout to content and container size rather than device breakpoints.
- **Restricted native nesting:** Nest only pseudo-classes (`&:hover`, `&:focus-visible`) and co-located `@media` / `@container` rules inside a flat selector. Keep descendant selectors unnested and write full literal class names (omit `&-` / `&--` concatenation) to preserve **encapsulation** and one-grep traceability.

## Verification bar

Every authored, refactored, or reviewed template and stylesheet satisfies all six gates:

1. **Grammar:** Multi-word tokens use `lowerCamelCase`; every class fits `.<module>[-<component>][-<state>|--<modifier>]` with full literal names (zero `&-` / `&--` concatenation).
2. **Encapsulation:** Independent units are `.module`; dependent parts are `.module-component`; zero **cascade bleed** into nested modules.
3. **Flat specificity:** Single-class selectors throughout; `id` reserved for labels/anchors/ARIA; zero chained `.module.isState` selectors; zero unapproved `!important`.
4. **Bounded reuse:** Modifiers cover minor visual deltas only; divergent modules are split; custom properties avoid single-use sprawl; HTML, CSS, JS, and test callers are grepped and updated together.
5. **State and ARIA:** States use module-prefixed flat classes or `.globalState-*`; ARIA appears where assistive technology needs it, paired with classes.
6. **Co-location and cascade:** `@layer`, `:where()` resets, co-located `@media` / `@container` queries, and **parallel versioning** keep every module self-contained and deletable in one pass.
