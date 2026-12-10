# Modern MaintainableCSS reference patterns

Worked before/after patterns and branch-specific examples for [SKILL.md](../SKILL.md), grounded in Adam Silver's [MaintainableCSS](https://maintainablecss.com/) and augmented with modern CSS.

## 1. Encapsulation and cascade bleed

Unscoped descendant tag selectors in a parent module (`.site-header a`) bleed into nested child modules. Scope parent parts with `.module-component` classes and extract independent children as `.module`.

**Before (cascade bleed and ambiguous hyphens):**

```html
<div class="site-header">
  <a href="/">Brand</a>
  <div class="user-menu">
    <a href="/profile">Profile</a> <!-- Inherits .site-header a -->
  </div>
</div>
```

```css
.site-header a { font-size: 2rem; font-weight: bold; }
.user-menu a { font-size: 1rem; font-weight: normal; /* Forced override */ }
```

**After (explicit component hook + independent child module):**

```html
<div class="siteHeader">
  <a class="siteHeader-logo" href="/">Brand</a>
  <div class="userMenu">
    <a class="userMenu-link" href="/profile">Profile</a>
  </div>
</div>
```

```css
.siteHeader-logo { font-size: 2rem; font-weight: 700; }
.userMenu-link { font-size: 1rem; }
```

**Valid tag-selector exceptions:**
- Leaf prose container that hosts zero child modules: `.prose p`, `.prose ul`.
- Uniform global element design: `:where(h1) { font-size: var(--text-2xl); }`, encapsulating to `.module-heading` as soon as headings diverge across modules.

---

## 2. Opt-in reuse vs separate modules

### Separate distinct domain concepts

`.basket` and `.orderSummary` both show a title and product list, but differ in behaviour (removing items) and visual evolution. Keep them separate rather than entangling one template with overrides.

```html
<div class="basket">
  <h1 class="basket-title">Your basket</h1>
  <div class="basket-item">
    <h2 class="basket-productTitle">Product title</h2>
    <button class="basket-removeButton" type="submit">Remove</button>
  </div>
</div>

<div class="orderSummary">
  <h2 class="orderSummary-title">Order summary</h2>
  <div class="orderSummary-item">Product title</div>
</div>
```

### Opt-in comma-delimited context-free rules

Share only context-free visual rules (colour, padding) and keep layout (`margin`, `width`, `grid-area`) on each unique component. Remove a selector from the list if it deviates.

```css
.basket-removeButton,
.login-submitButton {
  background: var(--color-action);
  color: var(--color-on-action);
  padding: var(--space-2) var(--space-4);
}

.basket-removeButton { margin-inline-start: auto; }
.login-submitButton { width: 100%; }
```

### Wrapper-module upgrade

When a multi-element pattern repeats identically (such as checkout navigation across steps), upgrade the group into a dedicated module instead of forcing one generic `.button` to handle every layout context.

```html
<div class="checkoutActions">
  <button class="checkoutActions-continue" type="submit">Continue</button>
  <a class="checkoutActions-back" href="/previous">Back</a>
</div>
```

---

## 3. State, ARIA, and 3-tier JS state

### Flat state + ARIA only when needed

Apply both base and owner-prefixed state classes; never chain `.basket.isEmpty`. Use ARIA for assistive technology, not as a styling hook.

```html
<div class="basket basket-isEmpty" aria-live="polite">
  <p class="basket-emptyMessage">Your basket is empty.</p>
</div>
```

```css
.basket { background: var(--color-surface); }
.basket-isEmpty { background: var(--color-surface-muted); }
```

### 3-tier JS state pattern

1. **Module-specific state class** (visuals differ per module):

```js
new Collapser(searchFilterEl, { cssHideClass: 'searchFilter-isCollapsed' });
new Collapser(basketEl, { cssHideClass: 'basket-isHidden' });
```

2. **Global state class** (visual rendering is identical everywhere):

```css
.globalState-isHidden { display: none; }
```

3. **Best of both worlds** (default to `.globalState-isHidden`, override per instance when a module looks different):

```js
class Collapser {
  constructor(el, { cssHideClass = 'globalState-isHidden' } = {}) {
    this.el = el;
    this.cssHideClass = cssHideClass;
  }
}

new Collapser(simplePanelEl); // Uses .globalState-isHidden
new Collapser(searchFilterEl, { cssHideClass: 'searchFilter-isCollapsed' });
```

Optional escape hatch for shared JS widgets decoupled from styling: bind behaviour via `data-module="collapsible"` while toggling the module-prefixed or `.globalState-*` class.

---

## 4. Modifiers vs standalone modules

Use `--modifier` for small visual deltas on identical structure:

```html
<button class="button button--primary" type="button">Checkout</button>
<button class="button button--secondary" type="button">Cancel</button>
```

```css
.button {
  --button-bg: var(--color-surface);
  --button-fg: var(--color-text);
  background: var(--button-bg);
  color: var(--button-fg);
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
}

.button--primary {
  --button-bg: var(--color-action);
  --button-fg: var(--color-on-action);
}

.button--secondary {
  --button-bg: var(--color-surface-muted);
}
```

When a "compact basket" in the header drops thumbnails, uses a popover layout, and changes typography, create `.miniBasket` instead of `.basket--mini`.

---

## 5. Parallel versioning

Duplicate the module during A/B tests or redesigns so neither version overrides the other. Delete the retired module in one edit once rollout finishes.

```html
<!-- Variant A -->
<div class="basket">
  <h2 class="basket-title">Your basket</h2>
</div>

<!-- Variant B -->
<div class="basket2">
  <h2 class="basket2-title">Bag summary</h2>
</div>
```

---

## 6. Folder organisation

Choose one layout consistently across the project:

**Option A: Feature / module folders (preferred for co-locating HTML, JS, and CSS):**

```text
global/
  css/
    reset.css
    tokens.css
    base.css
basket/
  basket.html
  basket.js
  basket.css
header/
  header.html
  header.css
```

**Option B: Single CSS directory:**

```text
css/
  vendor/
    thirdParty.css
  yourApp/
    tokens.css
    global.css
    basket.css
    header.css
```

---

## 7. Modern CSS augmentations

### Cascade layers and `:where()` resets

```css
@layer reset, base, modules, states;

@layer reset {
  :where(*, *::before, *::after) { box-sizing: border-box; }
}

@layer base {
  :where(body) { margin: 0; font-family: var(--font-sans); }
}

@layer modules {
  .productGrid {
    container-type: inline-size;
    display: grid;
    grid-template-columns: 1fr;
    gap: var(--space-4);
  }

  @container (min-width: 40rem) {
    .productGrid {
      grid-template-columns: repeat(3, 1fr);
      gap: var(--space-6);
    }
  }
}

@layer states {
  .globalState-isHidden { display: none; }
}
```

### Restricted native nesting

**Allowed (pseudo-classes and co-located queries inside a flat selector):**

```css
.nav-link {
  color: var(--color-text);

  &:hover,
  &:focus-visible {
    color: var(--color-action);
  }

  @media (min-width: 48em) {
    padding-inline: var(--space-4);
  }
}
```

**Avoid (breaks grep-ability and reintroduces cascade bleed):**

```css
/* Breaks grep for .nav-link and .nav--compact */
.nav {
  &-link { color: inherit; }
  &--compact { padding: 0; }
  a { text-decoration: none; } /* Cascade bleed into nested modules */
}
```
