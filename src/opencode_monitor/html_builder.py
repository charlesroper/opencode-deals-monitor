"""Self-contained, accessible static HTML page generation.

Design notes:
- Single file: inline ``<style>`` and one inline vanilla-JS table sorter.
  No third-party requests; the only asset is a self-hosted WOFF2 subset under
  ``fonts/``, paired with a metric-matched system fallback.
- Monospace design: Iosevka Charon Mono with a system mono fallback.
- MaintainableCSS: semantic lowerCamelCase module classes
  (``.module-component``), flat single-class selectors, ``@media`` co-located
  with the owning module.
- Cascade layers: ``reset, tokens, base, layout, components``.
- Collapsible tables: every table ships inside a closed ``<details>``
  Disclosure; opening needs no JavaScript.
- Sortable tables: column headers ship as plain ``<th>`` (with ``data-sort-type``,
  ``data-sort-id``, optional ``data-sort-default``, and ``aria-sort`` only on
  the active column); the inline script injects ``<button>`` controls when JS
  runs and sorts rows by ``data-value``.
- WCAG 2.2 AA: skip link, landmarks, table captions, ``th scope``, scrollable
  regions with ``role="region"``, ``<time>`` stamps, visible ``:focus-visible``
  outlines, >= 24x24px interactive targets, text labels for badges (never colour
  alone), and contrast-checked light/dark tokens.
"""

from __future__ import annotations

import base64
import hashlib
import html
import os
import subprocess
from datetime import date
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from math import isfinite
from pathlib import Path
from typing import Any

from .arena import ARENA_LEADERBOARD_URL
from .atom_builder import (
    degraded_refresh_sentence,
    entry_anchor,
    format_change_text,
    format_starting_lines,
    format_timestamp,
    group_changes_by_model,
    resolve_starting_values,
)
from .config import Settings
from .discovery import (
    LLMS_FILENAME,
    PAGE_DESCRIPTION,
    REPO_URL,
    SCHEMA_FILENAME,
    SOCIAL_CARD_FILENAME,
    SOCIAL_CARD_HEIGHT,
    SOCIAL_CARD_WIDTH,
    build_structured_data_json,
)
from .epoch_eci import EPOCH_ECI_URL
from .models import (
    BRAVE_AI_URL_PREFIX,
    ESTIMATED_REQUEST_FIELDS,
    GOOGLE_AI_URL_PREFIX,
    HistoryEntry,
    ModelEntry,
    Snapshot,
    brave_ai_url,
    is_go_model,
    numeric_plan_value,
)

# Days a model stays flagged New, or a change stays flagged Recently changed.
RECENT_WINDOW_DAYS = 7

# Shared by both model tables so screen readers get one Estimated requests label.
# Starts with the visible header so the accessible name contains it (WCAG 2.5.3).
_ESTIMATED_REQUESTS_ARIA_LABEL = "Est. req. / 5 hr, estimated requests per five hours"

# Mobile PageSpeed Insights snapshot: 100 in all four categories.
_PAGESPEED_URL = (
    "https://pagespeed.web.dev/analysis/"
    "https-charlesroper-github-io-opencode-deals-monitor/"
    "q1wgj69it2if7s2tb3q8ul?form_factor=mobile"
)
_PAGESPEED_CATEGORIES = ("Performance", "Accessibility", "Best practices", "SEO")
_PAGESPEED_SCORES = (
    '<span class="pageFooter-scoreGroup" aria-hidden="true">'
    + "".join('<span class="pageFooter-score">100</span>' for _ in _PAGESPEED_CATEGORIES)
    + "</span>"
)
_PAGESPEED_LABEL = "PageSpeed Insights mobile report: " + ", ".join(
    f"{category} 100" for category in _PAGESPEED_CATEGORIES
)
_GITHUB_ICON = (
    '<svg class="pageFooter-sourceIcon" viewBox="0 0 16 16" width="22" height="22" '
    'aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 '
    "3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37"
    "-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 "
    "1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64"
    "-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 "
    "2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 "
    "1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25"
    ".54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 "
    '16 8c0-4.42-3.58-8-8-8"/></svg>'
)

_BYLINE_URL = "https://charlesroper.com/"
_BYLINE_ICON = (
    '<svg class="pageFooter-bylineIcon" viewBox="-2 -2 104 104" width="28" height="28" '
    'aria-hidden="true">'
    "<defs>"
    '<g id="cr-letters">'
    '<path d="M 43.5 57.5 C 39 66.5 32.5 73.5 25 73.5 C 17 73.5 13.8 66.5 15 57.5 '
    "C 16.5 46.5 25.5 26 38.5 26 C 44.5 26 47.2 29.8 45.5 35 C 44 40 41 46.5 37 46.5 "
    "C 34.5 46.5 33.2 44.8 34.5 43 C 36 40.5 38.5 38.2 39.2 35.5 C 39.8 33 38.8 32 37 32 "
    "C 29.5 32 23.2 46.5 22 57.5 C 21.2 64 23 67.5 27 67.5 C 33 67.5 38 62.5 42 56.5 "
    'C 42.8 55.4 44.3 56.3 43.5 57.5 Z"/>'
    '<path d="M 58.3 34.5 C 59 31.8 65.2 33 64.5 36.2 C 61.5 48 56.8 61.5 53 73.5 '
    'C 52 76 47.4 75.2 47.6 72.4 C 51.2 60 55.4 46.5 58.3 34.5 Z"/>'
    '<path d="M 47.2 43.5 C 46.5 34.5 56.5 22 72 22 C 81 22 86 26.5 85.5 32.5 '
    "C 85 39.5 80.5 44.5 73 47.5 C 65.5 51 56.5 54.5 48.5 56 C 46.2 56.2 46 52.8 48 52.2 "
    "C 55.5 50.2 64 46.5 70.5 42.5 C 75.5 39.2 76.8 36 75.5 33 C 74.5 30 73 28.5 70.5 28.5 "
    'C 59.5 28.5 52.5 36.5 51.5 44 C 51 46.2 47.4 45.8 47.2 43.5 Z"/>'
    '<path d="M 64.5 50.5 C 68.5 59.5 74.5 69.5 81.5 74 C 86.5 77 91 76.5 94.5 73.5 '
    "C 95.8 72.4 96.8 73.8 95.2 75.6 C 90.5 80.5 83.5 81.5 76.5 78 "
    'C 68.5 74 62 64.5 56.5 53 Z"/>'
    "</g>"
    '<mask id="cr-ring-mask">'
    '<rect x="-2" y="-2" width="104" height="104" fill="white"/>'
    '<use href="#cr-letters" fill="black" stroke="black" stroke-width="6.4" '
    'stroke-linejoin="round" stroke-linecap="round"/>'
    "</mask>"
    "</defs>"
    '<path d="M 47 10 A 40 40 0 1 1 47 90 A 40 40 0 1 1 47 10 Z '
    'M 47 18.5 A 31.5 31.5 0 1 0 47 81.5 A 31.5 31.5 0 1 0 47 18.5 Z" '
    'fill="currentColor" fill-rule="evenodd" mask="url(#cr-ring-mask)"/>'
    '<use href="#cr-letters" fill="currentColor"/>'
    "</svg>"
)

# Inline site and destination icons. Embedded as data URIs so the page keeps
# making no external asset requests.
#
# Raster destination icons are 32x32 PNGs, except Brave and Google at 64x64
# so the 18px toggle icons stay sharp on DPR-3 phone screens. To replace one,
# save the source favicon as a PNG and optimise it with the picrunch skill,
# then base64-encode the output into the matching constant. SVG icons can be
# base64-encoded directly; no raster optimisation is needed. Record the source
# URL above the constant when it is known, and check the source alpha channel
# survives: flattening services composite transparent glyphs onto white.
_FAVICON_SITE = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2"
    "NCI+PHJlY3Qgd2lkdGg9IjY0IiBoZWlnaHQ9IjY0IiBmaWxsPSIjMWExYTFhIiByeD0iMTQiLz48"
    "cGF0aCBmaWxsPSIjZmZkOWEwIiBkPSJNMTIgMTRoMjJsMTYgMTYtMjQgMjQtMTQtMTR6Ii8+PHBh"
    "dGggZmlsbD0iIzFhMWExYSIgZD0ibTE4IDMzIDYgNiAxOC0yMCA2IDYtMjQgMjItMTEtMTFaIi8+"
    "PC9zdmc+"
)
# Feed readers and Open Graph previews need a raster file, so the icon is
# published as a file: the site icon rasterised to a 512px 16-colour PNG.
SITE_ICON_PNG = base64.b64decode(
    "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"
)

_FAVICON_AA = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAMAAABEpIrGAAAAXVBMVEVHcEyTF/GHQfyJQf6KQv6I"
    "Qv2IQv2IQvyIQv2IQfz////8+//48//w6P/o2/7Ywf7NsP7IqP6/mv65kf6xhP6hav2aX/2QT/2M"
    "Rf+JQ/6IQv2HQf6FPf2DOv1/Nf2oAOyDAAAACnRSTlMAAR4zXpPF2+799/0wnAAAAYdJREFUeNpc"
    "kgfW4yAMhMEJBOKO/zWShXP/Y67K80v5UuUZ2iBneO9cdw8x5ZxiuHf25A0Xt/DIAHgcCJAf4aYP"
    "33oXEsCRD4F/AFLozGH6LQJmk82SEeJNHaY/4FKRBPHAwxxvXWnA4PHh8L6Ll44HbRNTGqojdt6z"
    "J+B7/NY/maXZHBj0fEkqFEj1vl8boD5MctogC9ApiC6sLy5IFgmcgOyQ6h9TVO/neZWqkuyzc3ce"
    "j20fRVO94Fn4d9xlI/nueAUz9KYXwlb6/jmxQdZwEd8ziN7ocwaMLplhGpRCtVYowzhMZkhOMyD4"
    "p+xUJmaVv0CahRgYagof1I7J/0mFLEswCAwSH7S3oOxCZImINsPJr3dQXJAaoh2T6lZKWVQflrUw"
    "WyU75m9Qw197fQalUb+DEp2D4kIMGrUPZrjGn/gOSi7LrvsKauTxiLzZQYLS67aGIdiNpkeq8hfI"
    "GsY7aTlqBr5jI2u5q2nROAxk/g8jWaMBiDzBjEM46xHOvIjsz4g9+wMAYkE+UxJjdtUAAAAASUVO"
    "RK5CYII="
)

# Source: https://www.google.com/s2/favicons?domain=search.brave.com&sz=128
# (128x128 resized to 64x64), optimised with pngquant then oxipng per the
# recipe above.
_FAVICON_BRAVE = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAMFBMVEVHcEz/UQv/LgD/PQD/PQD/"
    "SgL/LQD///7/SgP/QgH/JQD/OAH/39b/cUf/vqz/lnfV5p0bAAAAB3RSTlMA/v0xfMO5jU6HiAAA"
    "AxVJREFUeNqdV4u24iAMXGiriQHy/3+7RAojj1085vbcU6szzAwB8c+yTuJawnLX8efrOlxHUCj8"
    "4/gafxExU6/Ai4Bhj18p8GDY442ARgWZYYc9joLvJAg3Bv8oH1qjz8vlv8tBwKjAGB4+/zuXyp1z"
    "5KjWnIGYhJddr9fjWOCtRrhhOwUZbwWGYXy7MIVMLkZnJA2dLzD0+KogqkbnjCVqCs9nSFo47B0y"
    "/b4wdK2bsVVCeGZQRqWMrpU0cwW7kVercyIgu9Lzv6V+SXA0B/rcVGwEXQjX7SCGHUFwNUWg4WGP"
    "RwznOAstgJCsEOH9TOszxSwMGZQAgtpk1kksT97N4MVp+IjhmBxEAOjdxDEU1+8m5qjhNsHw0PWR"
    "QrE1DzOF8nkRcZpgSEcPBwSAQx0UOO3fk8HDsZyCxLHcRE54CgJ/jBYGgkBaCUZqP07DtZKQKN2W"
    "pVeQXAlx00chUk1d4tSL81qYckxcPQXiNOLXa8EYIEBig8jn83+shVGDMmsFRZE04uEABGSXhhvU"
    "EfgIPBzMi8FR2xGUOJPdW5pwqnhvYHQBQrgVgCFFbKrxdpDxHhHMHgpBC1+p7OukbT59IzhHAmzr"
    "RgARZU2CYBkBOsEExM8Vxfy5jtxr/GJBXU1B6tqxa0IFAZBdCDUCtD1ewoNHBJ0HwjcL2hFNCIJp"
    "ErGkTQEsJMfcMajH99pUV82guVbD53IJ68ivCdDN6KQUiYWsj9ruqj6XReCXJww0goaQMpKdpved"
    "CMV8F8UPEcwhUKl8Y3C0pHhxjPMBHEwhVArAC0VGi7QTChxM3XxX2xcwoV68FAWIYA6hKdDnTCBi"
    "eEQwe4ACJg09HsckRDB7gALmrgOdWNUQ4WDhoREwWlLJ0FUBHMwTCQnMXG0E7c6ZcLD0gBCMIYbb"
    "PhSgDZcSiBwEMHNMZh8KcMzdSyhFLNwrsAT2DFyr4pEBDKwZmgACBRTgpL/7wULr07753zKc8NAz"
    "eDl/+dUGBRj+CxGLEE/g93VegwW4/1pEY7BaDb8XAQsX4D+IEMbwP4gQxvA/idgN/xdwBE9+S3wR"
    "cAAAAABJRU5ErkJggg=="
)

# Source: https://www.google.com/s2/favicons?domain=www.google.com&sz=128
# (128x128 resized to 64x64), optimised with pngquant then oxipng per the
# recipe above.
_FAVICON_GOOGLE = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAMFBMVEVHcEz3+Pj5+vr7+/v7+fr/"
    "///i1dCd1Kv5vSaQt/hvvXZmnPVEnaNHifQ6q1jsU0VnvzWoAAAABXRSTlMALl2f4yk4RkgAAAHH"
    "SURBVHja3ZdRcoMwDERrWZLBJPT+t23jpjD2A4d4pj99k68ku0grg/HH3xGCSCyIhPC2WqKqbahG"
    "Ce+pDWiUq3K1E5QWRKJ1eFlFQPFoJPT19pKeA7oHTIL6cQfq/QkdLujVp8+NyeEAgtbyzwavfw/9"
    "/B9y4NUs0IDtPIsnWjmgAVyenDcRoX+vCdFLek6CBWhfjxKQwFRJXNXUvdEzhYgGGoXXepRwVMDU"
    "LCwjyg58wuUJexDbDSZMvIMggunBKz1D0L2AAho4QxnBD9UAfG4+2oYgunfwxHaW+3KvmWFgrYHb"
    "ht7B0qTYN7BlxMD6FehABV2D8QxULkyhG2LAOqDBvLGcjJErMa9uRuZjA94L67pm22CcXt0LNFgf"
    "JAMzhxAPbue8FjKaUEZggU+koqdD0aMDDXwmpqJmF77pl6NnYrCmhEJO/ivP640FqHBnLf/dyTl9"
    "k8tXNyQQq60VTZBbPQITbO6vHRY/e9kSveTghgQ4iJIDwGhj9w0nH+q5qaAJFMHLswFOouCJSwIT"
    "QAytR0o55dSqGQAdCPXjDjLwto38Bh04PxJ14LyBQ8uAHBbjch78eHAkpJxbtVDOruMH4I9/zxe4"
    "xU3ufNiiIwAAAABJRU5ErkJggg=="
)


_FAVICON_OPENCODE = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAMAAABEpIrGAAAAYFBMVEUTEBAUEREPDAwjICDv7+//"
    "///u7u4kISHt7e1SUFBgXV3x8fFkYmJXVVVlY2NhX19ta2vz8vL+/v79/f3z8/Pf398hHh4zMDAQ"
    "DQ0LCAgpJiZaWFhbWVlcWlpVU1MYFRXKM2MqAAAArUlEQVR42r3TRYKDMABA0Ym71ovd/5aDO2RV"
    "/gZ7ePJ3YWDVBsBVmwsgtgiB5WH4fFBOxzh9PCFYAHQni+5oDWi8RdJXr9INwPVuTNtwTfEOIPj1"
    "ZHXPV72+C+jz84bw/XnSI8AgaNbZIfiCqg58j4CSoqwTUh0Ba4o8L4w9BNrkWZYb/UOQfAZXmrrS"
    "HYHgndXaOh/2QYyhL8YapH93esCkh1x60CaGfWLiXNc/BA8P0wSsq9EAAAAASUVORK5CYII="
)

# Source: https://arena.ai/favicon.ico (32x32 frame, transparent),
# optimised losslessly with picrunch (oxipng+ect-9). The dark variant is
# the same frame with RGB inverted so the near-black glyph stays visible
# on dark row tints; alpha is unchanged.
_FAVICON_ARENA = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAACWUlEQVR42u1WA6xkQRCcs601Hvbt"
    "2bZtMzwh1tm245Pis23btm2rKumzjT+d1KD6TXcNd5U2baZpzDXN8LE/hGkKRTvgtmma9S0rXPc3"
    "oTFyPkLdRFmWlZwCSNq2bfwOWJbRGvkuIXeCV9swFuSL34ze6pVlypQpfiAQSGUYRmE4nqIuxf7P"
    "BGLW5LLbdjAH+7lz546n3jfH8XuwGgcg4gKWaOvPBJJfRr0lGo2mUR8zOMsi+V1gFT7uhEPZ4mcC"
    "k+qK2JsQ+ypWI49624LBYEo6gA7oxuZW/OyTb9vhfIgdCzkGQsiJ1weQBoXNSPIDfDwTah9wv3hY"
    "yH/vPcf4U4zxKh4wrnjx4nER8xryVHlr+Y0ufJCgyscBqDNBlJ/XE6tRWn2nIUkdxLsYiUTSygF/"
    "5jhOMvDr+P68LaARBBx3u92JRflubgW4g/RlyuRLLUs3FIHSK1g4HM4AbhgwgKeaHEXj+1FAbyZi"
    "EozZIHGPgt/l8/kSoX0F31ZQYvIYGefgGE612K+iUFkV/ceOEwzxyYR/B7AJmCOzm4f2RmAnMEUm"
    "soaHGDgAjLXtUHYuPepiSFgCedKhPx6+/bz66m1jUi4Xl13UPuf1oY8D+FJy3+A7K9w59smD20cO"
    "9R0R34YzJyexnoE7gvoe6r3cYvUx41JhiSty2TGwF+rNkuwAXtCG8FViYuHOs0+eAoW7K3vdiqsj"
    "K3UY/faMyavOmX/lr2So+c8SANRR32pagBagBWgB8i95hgRezN8GvuevnljW7JOnX5LtBZdbXr3p"
    "wi3j66q0afuEvQRTHwrY+2iHIwAAAABJRU5ErkJggg=="
)

_FAVICON_ARENA_DARK = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAACV0lEQVR42u1WA8xeQRC82rYR17Zt"
    "W2GFWLVtx5Xi2ral9+HhPqG2hZl0a1tvk8n+N3tvd24P369cc822nbW2rZ3fhGUQoPsBN23bbm9Z"
    "uu0vQmfUfADfRVmWlZYCSJqmWfBXwLKc3qh3AbWTvdyGuSCf/WKMVi/NMIykoVAog+M4lRF4DF+L"
    "4x8J5GzJtptmsATHR48eTaLeNZ8vnBPd8ELEObTo6I8Eil+EP+L1ejOpDxmCdVH8NrALkwfhUPb4"
    "kcCihiL3IeS+jG6Ueat4MBhMzwAw4NmzZwm5FT/65JumLofcCVBjIoQEXh1AGhR2I8kJmLwSau9x"
    "v+Cfkf/We47vQ8zxMh8wb+fOnYmR8wrqNHmj/c4QkGuhKjc/gC8EUXl4PdGN2uobDUXaIN95v9+f"
    "WQ74E5/Plwb8Pr4/bwroBAE6Ho+nFOWnuRXgfIwZRiSjtG4qEmVVMK11NnDTgAk81eQoGvNnAaNZ"
    "iEXwzQHJa4M/FYlEUuDvS5jbQInJY+TEEJhOtdivqlDZFOOHPl8wP59MxE8Ah4A1srp1+PsgcBJY"
    "IgvZw0MMeIG5phkoztbDV0PBGqiTBeP5iHl49dWbxqJsF9suap/y+jDGD/hSAk0QiwoX45g8OIMc"
    "/C0R34crF85m68FZ8Hfgz3KL1YeMrUKLG77YEj0K/rAU85qm0xGxRiwsXJxj8hQo3G3Z617sjnTK"
    "xLg/c/Kqc+Vf+CsZ6P7jBOg26mvNFeAKcAW4AuS/5BWSeDN/G/iev3xi6Tkmz7gUOwuutLx6y4Xb"
    "xtf1Y3Vcc+05UrO0nLloGWAAAAAASUVORK5CYII="
)

# Source: https://epoch.ai/favicon.svg (transparent), optimised with
# picrunch (svgo).
_FAVICON_EPOCH = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIzMiIgaGVpZ2h0"
    "PSIzMiIgZmlsbD0ibm9uZSIgdmlld0JveD0iMCAwIDMyIDMyIj48cGF0aCBmaWxsPSIjZTZmZWYz"
    "IiBmaWxsLXJ1bGU9ImV2ZW5vZGQiIGQ9Ik0zLjQ0MiAyMC41NDMgMzAuNiA3Ljg4QTIuNDIgMi40"
    "MiAwIDAgMCAzMiA1LjY4MmMwLTEuNzc0LTEuODQzLTIuOTQ4LTMuNDUtMi4xOTdMMS4zOTYgMTYu"
    "MTU4QTIuNDIgMi40MiAwIDAgMCAwIDE4LjM1MWMwIDEuNzcgMS44MzggMi45NCAzLjQ0MiAyLjE5"
    "Mm0yMC40LTQuNDk3TDEuMzk3IDI2LjUxM0EyLjQyIDIuNDIgMCAwIDAgMCAyOC43MDVjMCAxLjc3"
    "IDEuODM4IDIuOTQgMy40NDEgMi4xOTNMMjUuODg3IDIwLjQzYTIuNDIgMi40MiAwIDAgMCAxLjM5"
    "Ni0yLjE5MmMwLTEuNzctMS44MzctMi45NC0zLjQ0MS0yLjE5M00xMS40OCAxLjEwMiAxLjM5NyA1"
    "LjgwNUEyLjQyIDIuNDIgMCAwIDAgMCA3Ljk5N2MwIDEuNzcgMS44MzggMi45NCAzLjQ0MSAyLjE5"
    "M2wxMC4wODQtNC43MDNhMi40MiAyLjQyIDAgMCAwIDEuMzk3LTIuMTkyYzAtMS43Ny0xLjgzOC0y"
    "Ljk0LTMuNDQxLTIuMTkzIiBjbGlwLXJ1bGU9ImV2ZW5vZGQiIHN0eWxlPSJmaWxsOiMwMGE1YTY7"
    "ZmlsbC1vcGFjaXR5OjEiLz48L3N2Zz4="
)

_ICON_FEED = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2"
    "NCI+PHJlY3Qgd2lkdGg9IjY0IiBoZWlnaHQ9IjY0IiByeD0iMTQiIGZpbGw9IiNlZTgwMmYiLz48"
    "Y2lyY2xlIGN4PSIxOCIgY3k9IjQ2IiByPSI2IiBmaWxsPSIjZmZmIi8+PHBhdGggZmlsbD0ibm9u"
    "ZSIgc3Ryb2tlPSIjZmZmIiBzdHJva2Utd2lkdGg9IjciIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIg"
    "ZD0iTTE4IDI4YTE4IDE4IDAgMCAxIDE4IDE4TTE4IDE0YTMyIDMyIDAgMCAxIDMyIDMyIi8+PC9z"
    "dmc+"
)


FONT_DIR = Path(__file__).with_name("fonts")
_FONT_FACES = (
    ("IosevkaCharonMono-Regular-subset.woff2", 400),
    ("IosevkaCharonMono-Bold-subset.woff2", 700),
)
FONT_FILES = (*(name for name, _ in _FONT_FACES), "OFL.txt")

# Iosevka advances 0.5em; the named system monos advance ~0.6em, so the
# fallback is scaled to match and the swap causes only minor hinting shifts.
# The overrides match the subset's hhea metrics (ascent 1015, descent -265,
# lineGap 0 of 1000 upm) so fallback line boxes keep the webfont's height;
# they are pre-divided by size-adjust, which Chrome applies on top of them.
_FONT_FACE_CSS = (
    "".join(
        f"""  @font-face {{
    font-family: "Iosevka Charon Mono Subset";
    font-style: normal;
    font-weight: {weight};
    font-display: swap;
    src: url("fonts/{name}") format("woff2");
    unicode-range: U+0020-007E,U+00A0-00FF,U+2013-2014,U+2018-201D,U+2026,U+221E,U+25B2,U+25BC;
  }}
"""
        for name, weight in _FONT_FACES
    )
    + """  @font-face {
    font-family: "Iosevka Fallback";
    src: local("DejaVu Sans Mono"), local("Liberation Mono"), local("Menlo"),
         local("Cascadia Mono"), local("SFMono-Regular");
    size-adjust: 83.3333%;
    ascent-override: 121.8%;
    descent-override: 31.8%;
    line-gap-override: 0%;
  }
"""
)

_STYLESHEET = """
@layer reset, tokens, base, layout, components;

@layer reset {
  :where(*, *::before, *::after) { box-sizing: border-box; }
  :where(body, h1, h2, h3, h4, p, ul, ol, dl, dd, hr, figure) { margin: 0; }
  :where(ul, ol) { padding: 0; list-style: none; }
  :where(hr) { border: 0; }
  :where(table) { border-collapse: separate; border-spacing: 0; }
}

@layer tokens {
  :root {
    color-scheme: light dark;
    --color-bg: light-dark(#ffffff, #141414);
    --color-surface: light-dark(#f7f7f7, #1e1e1e);
    --color-text: light-dark(#1a1a1a, #f2f2f2);
    --color-text-muted: light-dark(#565656, #b8b8b8);
    --color-border: light-dark(#767676, #6e6e6e);
    --color-notice-bg: light-dark(#fff4d6, #2b2617);
    --color-tier1-bg: light-dark(#f8f3e6, #33311a);
    --color-tier2-bg: light-dark(#fbf1e6, #312711);
    --color-tier3-bg: light-dark(#f8ece6, #2f1e11);
    --color-tier4-bg: light-dark(#f6edf2, #2e2229);
    --color-tier5-bg: light-dark(#e6f1f8, #1d2a32);
    --color-new-bg: light-dark(#e6f2ef, #112721);
    --color-changed-bg: light-dark(#e8edfb, #192131);
    --color-tier1-accent: light-dark(#e0c200, #f0e442);
    --color-tier2-accent: light-dark(#c86800, #e69f00);
    --color-tier3-accent: light-dark(#8f2900, #d55e00);
    --color-tier4-accent: light-dark(#9e4279, #cc79a7);
    --color-tier5-accent: light-dark(#0077b6, #56b4e9);
    --color-new-accent: light-dark(#00664a, #009e73);
    --color-changed-accent: light-dark(#1d4ed8, #3b73e0);
    --color-up: light-dark(#00664a, #00c28d);
    --color-down: light-dark(#8f2900, #ff7c14);
    --color-score-ring: light-dark(#2b6f4e, #2ca36a);
    --color-request-go: light-dark(#005f8f, #7cc7ef);
    --color-request-go-plus: light-dark(#8a5a00, #ffb000);
    --color-request-track: light-dark(#e4e4e4, #3a3a3a);
    --color-request-track-border: light-dark(#767676, #8a8a8a);
    --radius-pill: 999px;
    --font-mono: "Iosevka Charon Mono Subset", "Iosevka Fallback",
                 ui-monospace, "Cascadia Mono", SFMono-Regular, Menlo,
                 Consolas, "DejaVu Sans Mono", monospace;
    --space-xs: 0.25rem;
    --space-s: 0.5rem;
    --space-m: 0.75rem;
    --space-l: 1.25rem;
    --space-xl: 1.5rem;
    --radius-s: 4px;
    --request-track-width: 7rem;
    --toggle-stack-clearance: 4.5rem;
    /* Arena's favicon glyph is near-black, so dark schemes use an
       RGB-inverted copy with the same alpha. */
    --favicon-arena: url("__FAVICON_ARENA__");
  }

  @media (prefers-color-scheme: dark) {
    :root { --favicon-arena: url("__FAVICON_ARENA_DARK__"); }
  }

  :root[data-theme="light"] {
    color-scheme: light;
    --favicon-arena: url("__FAVICON_ARENA__");
  }
  :root[data-theme="dark"] {
    color-scheme: dark;
    --favicon-arena: url("__FAVICON_ARENA_DARK__");
  }
}

@layer base {
__FONT_FACE_CSS__
  :where(html) {
    scroll-padding-top: 14rem;
    -webkit-text-size-adjust: 100%;
    text-size-adjust: 100%;
  }

  @media (max-width: 40rem) {
    :where(html) { scroll-padding-top: 17rem; }
  }

  :where(body) {
    font-family: var(--font-mono);
    font-size: 1rem;
    line-height: 1.5;
    background: var(--color-bg);
    color: var(--color-text);
  }

  :where(h1) { font-size: 1.625rem; line-height: 1.18; text-wrap: balance; }
  :where(h2) { font-size: 1.3125rem; line-height: 1.3; }
  :where(h3) { font-size: 1.0625rem; line-height: 1.4; }
  :where(h4) { font-size: 1rem; line-height: 1.4; }
  :where(p) { text-wrap: pretty; }

  :where(a) {
    color: var(--color-text);
    text-decoration: underline;
    text-decoration-thickness: 1px;
    text-underline-offset: 0.25em;
    text-decoration-color: var(--color-border);
  }

  :where(a:hover),
  :where(a:focus-visible) { text-decoration-color: currentColor; }

  :focus-visible {
    outline: 2px solid var(--color-text);
    outline-offset: 2px;
  }
}

@layer layout {
  .page {
    max-width: 72rem;
    margin: 0 auto;
    padding: var(--space-l);
  }

  .page > * + * { margin-top: var(--space-xl); }

  .page-main { margin-top: var(--space-l); }

  .page-main > * + * { margin-top: var(--space-xl); }

  @media (max-width: 40rem) {
    .page { padding: var(--space-m); }
    .page > * + * { margin-top: var(--space-l); }
    .page-main { margin-top: 1rem; }
    .page-main > * + * { margin-top: var(--space-l); }
  }
}

@layer components {
  .skipLink {
    position: absolute;
    left: -9999px;
    padding: var(--space-s) var(--space-m);
    background: var(--color-bg);
    color: var(--color-text);
  }

  .skipLink:focus { left: var(--space-l); }

  .toggleStack {
    position: fixed;
    top: var(--space-m);
    right: var(--space-m);
    z-index: 20;
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: var(--space-s);
    animation: toggleStack-in 300ms ease both;
  }

  @keyframes toggleStack-in {
    from { opacity: 0; }
    to { opacity: 1; }
  }

  .segmentedToggle {
    position: relative;
    display: inline-flex;
    align-items: center;
    padding: 1px;
    border: 1px solid var(--color-border);
    border-radius: var(--radius-pill);
    background: var(--color-surface);
  }

  /* Segments are wider than tall and edge-to-edge, so the indicator is the
     outer pill inset by border + padding on every side: concentric stadiums
     with a uniform gap, instead of a near-circular thumb bulging to the ring. */
  .segmentedToggle-indicator {
    position: absolute;
    top: 1px;
    left: 1px;
    width: 2.125rem;
    height: 1.875rem;
    border-radius: var(--radius-pill);
    background: var(--color-text);
    transition: transform 220ms ease-out;
  }

  .segmentedToggle-indicator-isSecond { transform: translateX(2.125rem); }

  .segmentedToggle-segment {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 2.125rem;
    height: 1.875rem;
    padding: 0;
    border: 0;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--color-text);
    cursor: pointer;
    /* The sliding indicator is the tap feedback; the default Android tap
       highlight is a faint blue square that ignores the pill radius. */
    -webkit-tap-highlight-color: transparent;
    transition: color 220ms ease, transform 220ms ease;
  }

  .segmentedToggle-segment-isSelected {
    color: var(--color-bg);
    transform: scale(1.08);
  }

  .segmentedToggle-segment:active { transform: scale(0.94); }

  @media (prefers-reduced-motion: reduce) {
    .toggleStack { animation: none; }
    .segmentedToggle-indicator { transition: none; }
    .segmentedToggle-segment { transition: none; }
    .segmentedToggle-segment:active { transform: none; }
  }

  .segmentedToggle-icon {
    flex: none;
    width: 18px;
    height: 18px;
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
  }

  .segmentedToggle-icon--brave { background-image: url("__FAVICON_BRAVE__"); }
  .segmentedToggle-icon--google { background-image: url("__FAVICON_GOOGLE__"); }

  .pageHeader { padding-right: var(--toggle-stack-clearance); }

  .pageHeader-heading {
    display: flex;
    align-items: center;
    gap: var(--space-s);
    margin-top: var(--space-s);
  }

  .pageHeader-icon { flex: none; }

  /* 0.875rem, not 0.9375rem: at 15px the webfont advance rounds to 8px/char
     and the Last-updated line wraps where the fallback (7px/char) fits,
     shifting main on font swap; at 14px both round to 7px and wrap alike. */
  .pageHeader-meta { color: var(--color-text-muted); font-size: 0.875rem; }
  .pageHeader-meta--version { margin-top: 0.125rem; font-size: 0.8125rem; }
  .pageHeader-meta--subscribe { margin-top: var(--space-s); }

  .pageIntro { max-width: 68ch; }

  .statusBanner {
    padding: var(--space-m);
    background: var(--color-notice-bg);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-s);
  }

  .tableControls {
    position: sticky;
    top: 0;
    z-index: 10;
    display: grid;
    grid-template-columns: auto auto;
    justify-content: start;
    align-items: start;
    gap: var(--space-s) var(--space-xl);
    padding: var(--space-s) 0;
    background: var(--color-bg);
    border-bottom: 1px solid var(--color-border);
    font-size: clamp(0.625rem, 0.1rem + 2.6vw, 0.875rem);
  }

  @media (max-width: 40rem) {
    .tableControls { gap: var(--space-s); }
  }

  .rowKey { display: contents; }

  .rowKey-group {
    display: flex;
    flex-direction: column;
    gap: var(--space-xs);
  }

  .rowKey-group--allowance { grid-column: 1 / -1; grid-row: 2; }
  .rowKey-group--recent {
    grid-column: 2;
    grid-row: 1;
    padding-right: var(--toggle-stack-clearance);
  }
  .rowKey-group--trend { grid-column: 1; grid-row: 3; }
  .rowKey-group--requests { grid-column: 1; grid-row: 1; }

  .rowKey-heading {
    color: var(--color-text);
    font-weight: 700;
  }

  .rowKey-list {
    display: flex;
    flex-wrap: nowrap;
    align-items: center;
    gap: var(--space-xs) var(--space-m);
    color: var(--color-text-muted);
  }

  @media (max-width: 40rem) {
    .rowKey-list { gap: var(--space-xs); }
  }

  .rowKey-item {
    display: flex;
    align-items: center;
    gap: var(--space-xs);
    white-space: nowrap;
  }

  .rowKey-swatch {
    flex: none;
    width: 1rem;
    height: 0.75rem;
    border: 1px solid var(--color-border);
    border-radius: 2px;
  }

  @media (max-width: 40rem) {
    .rowKey-swatch {
      width: 0.875rem;
      height: 0.625rem;
    }
  }

  .rowKey-swatch--tier1 {
    background: var(--color-tier1-bg);
    box-shadow: inset 5px 0 0 var(--color-tier1-accent);
  }
  .rowKey-swatch--tier2 {
    background: var(--color-tier2-bg);
    box-shadow: inset 5px 0 0 var(--color-tier2-accent);
  }
  .rowKey-swatch--tier3 {
    background: var(--color-tier3-bg);
    box-shadow: inset 5px 0 0 var(--color-tier3-accent);
  }
  .rowKey-swatch--tier4 {
    background: var(--color-tier4-bg);
    box-shadow: inset 5px 0 0 var(--color-tier4-accent);
  }
  .rowKey-swatch--tier5 {
    background: var(--color-tier5-bg);
    box-shadow: inset 5px 0 0 var(--color-tier5-accent);
  }
  .rowKey-swatch--new {
    background: var(--color-new-bg);
    box-shadow: inset 5px 0 0 var(--color-new-accent);
  }
  .rowKey-swatch--changed {
    background: var(--color-changed-bg);
    box-shadow: inset 5px 0 0 var(--color-changed-accent);
  }
  .rowKey-swatch--requestGo {
    background: var(--color-request-go);
    border-radius: var(--radius-pill);
  }
  .rowKey-swatch--requestGoPlus {
    background: var(--color-request-go-plus);
    border-radius: var(--radius-pill);
  }

  .goFilter {
    grid-column: 2;
    grid-row: 3;
    align-self: end;
    justify-self: start;
    display: inline-flex;
    align-items: center;
    gap: var(--space-xs);
    min-height: 1.5rem;
    margin-block: calc((1.5em - 1.5rem) / 2);
    color: var(--color-text-muted);
    font-size: inherit;
    white-space: nowrap;
    cursor: pointer;
  }

  .goFilter-input {
    width: 1rem;
    height: 1rem;
    margin: 0;
    accent-color: var(--color-text);
    cursor: pointer;
  }

  @media (max-width: 40rem) {
    .goFilter-input {
      width: 0.875rem;
      height: 0.875rem;
    }
  }

  .disclosure {
    border: 1px solid var(--color-border);
    border-radius: var(--radius-s);
    overflow: clip;
  }

  .disclosure + .disclosure { margin-top: var(--space-m); }

  .disclosure-toggle {
    display: flex;
    align-items: center;
    gap: var(--space-s);
    padding: var(--space-s) var(--space-m);
    cursor: pointer;
    list-style: none;
  }

  .disclosure-toggle:hover { background: var(--color-surface); }

  .disclosure-toggle:focus-visible { outline-offset: -2px; }

  .disclosure-toggle::-webkit-details-marker { display: none; }

  /* Disclosure triangle: a CSS shape, so it never enters the accessible
     name, sized up and coloured for a clear collapsed/open cue. */
  .disclosure-toggle::before {
    content: "";
    flex: none;
    width: 0;
    height: 0;
    border-top: 0.45rem solid transparent;
    border-bottom: 0.45rem solid transparent;
    border-left: 0.6rem solid var(--color-text);
    transition: transform 120ms ease;
  }

  .disclosure[open] > .disclosure-toggle::before {
    transform: rotate(90deg);
  }

  @media (prefers-reduced-motion: reduce) {
    .disclosure-toggle::before { transition: none; }
  }

  .disclosure-title { font-size: 1.125rem; margin: 0; }

  .tableScroll {
    content-visibility: auto;
    contain-intrinsic-size: auto 20rem;
    max-height: 75dvh;
    overflow: auto;
    scroll-padding-top: 3rem;
    scroll-padding-left: 16rem;
  }

  @media (max-width: 40rem) {
    .tableScroll { scroll-padding-left: 10.5rem; }
  }

  .tableScroll:focus-visible { outline-offset: -2px; }

  .modelTable { width: 100%; }

  .modelTable-caption {
    padding: 0 var(--space-m) var(--space-m);
    text-align: left;
    color: var(--color-text-muted);
  }

  .modelTable-headCell,
  .modelTable-cell {
    padding: var(--space-s) var(--space-m);
    border-top: 1px solid var(--color-border);
    text-align: left;
    vertical-align: top;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .modelTable-headCell {
    --table-head-shadow: 0 -2px 0 var(--color-bg), inset 0 -1px 0 var(--color-border);
    position: sticky;
    top: 0;
    z-index: 2;
    background: var(--color-surface);
    box-shadow: var(--table-head-shadow);
  }

  .modelTable-headCell-isSortable { padding: 0; }

  .modelTable-headCell--first {
    left: 0;
    z-index: 3;
    box-shadow: var(--table-head-shadow), inset -1px 0 0 var(--color-border);
  }

  .modelTable-cell--first {
    position: sticky;
    left: 0;
    z-index: 1;
    background: var(--row-bg, var(--color-bg));
    box-shadow:
      inset 4px 0 0 var(--row-accent, transparent),
      inset -1px 0 0 var(--color-border);
  }

  @media (max-width: 40rem) {
    .modelTable-headCell--first,
    .modelTable-cell--first {
      max-width: 10rem;
      white-space: normal;
    }
  }

  .requestBars {
    display: inline-grid;
    gap: var(--space-s);
  }

  /* Match the 24px link rows so stacked plans line up with wrapped links. */
  .requestBars-plan {
    display: grid;
    grid-template-columns: var(--request-track-width) minmax(7ch, max-content);
    align-items: center;
    justify-content: start;
    gap: var(--space-s);
    min-height: 24px;
  }

  .requestBars-track {
    display: block;
    height: 0.625rem;
    overflow: hidden;
    background: var(--color-request-track);
    border: 1px solid var(--color-request-track-border);
    border-radius: var(--radius-pill);
  }

  /* Request bar pairs: log1p from the smallest finite estimate. */
  .requestBars-fill {
    display: block;
    height: 100%;
    width: 0; /* Fallback when CSS log() is unsupported. */
    border-radius: inherit;
    width: max(
      2px,
      calc(
        log(1 + var(--request-value) / var(--request-min))
        / log(1 + var(--request-max) / var(--request-min))
        * 100%
      )
    );
  }

  .requestBars-fill--go { background: var(--color-request-go); }
  .requestBars-fill--goPlus { background: var(--color-request-go-plus); }

  .requestBars-fill--unlimited { width: 100%; }

  .requestBars-value {
    grid-column: 2;
    text-align: right;
  }

  .modelTable-modelLink {
    display: inline-flex;
    align-items: center;
    min-height: 24px;
  }

  .modelTable-modelLink::before {
    content: "";
    flex: none;
    width: 12px;
    height: 12px;
    margin-right: var(--space-xs);
    background-size: contain;
    background-repeat: no-repeat;
  }

  .modelTable-modelLink--aa::before { background-image: url("__FAVICON_AA__"); }
  .modelTable-modelLink--brave::before { background-image: url("__FAVICON_BRAVE__"); }
  .modelTable-modelLink--google::before { background-image: url("__FAVICON_GOOGLE__"); }
  .modelTable-modelLink--opencode::before { background-image: url("__FAVICON_OPENCODE__"); }

  .modelTable-sort {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-xs);
    width: 100%;
    min-height: 24px;
    padding: var(--space-s) var(--space-m);
    border: 0;
    margin: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .modelTable-sort:hover,
  .modelTable-sort:focus-visible {
    text-decoration: underline;
  }

  .modelTable-sort:focus-visible {
    outline-offset: -2px;
  }

  .modelTable-sort-isAsc,
  .modelTable-sort-isDesc {
    box-shadow: inset 0 -2px 0 var(--color-text);
  }

  .modelTable-sortIcon {
    flex: none;
    width: 0.75em;
    height: 1em;
    color: var(--color-text-muted);
  }

  .modelTable-sortIcon-isActive {
    color: var(--color-text);
  }

  .modelTable-row { background: var(--row-bg, transparent); }

  .modelTable-row--tier1 {
    --row-bg: var(--color-tier1-bg);
    --row-accent: var(--color-tier1-accent);
  }
  .modelTable-row--tier2 {
    --row-bg: var(--color-tier2-bg);
    --row-accent: var(--color-tier2-accent);
  }
  .modelTable-row--tier3 {
    --row-bg: var(--color-tier3-bg);
    --row-accent: var(--color-tier3-accent);
  }
  .modelTable-row--tier4 {
    --row-bg: var(--color-tier4-bg);
    --row-accent: var(--color-tier4-accent);
  }
  .modelTable-row--tier5 {
    --row-bg: var(--color-tier5-bg);
    --row-accent: var(--color-tier5-accent);
  }

  /* Models not in Go (no Go or Go Plus allowance and no badge).
     0.72 keeps text above WCAG AA on both backgrounds. */
  .modelTable-row-isNotInGo { opacity: 0.72; }

  main:has(.goFilter-input:not(:checked)) .modelTable-row-isNotInGo { display: none; }

  /* Recency states override tier tints when both apply. */
  .modelTable-row-isNew {
    --row-bg: var(--color-new-bg);
    --row-accent: var(--color-new-accent);
  }
  .modelTable-row-isChanged {
    --row-bg: var(--color-changed-bg);
    --row-accent: var(--color-changed-accent);
  }

  .badges {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-s);
    white-space: normal;
  }

  .badges-item {
    display: inline-block;
    padding: 0.125rem var(--space-s);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-s);
    font-size: 0.875rem;
    white-space: nowrap;
  }

  /* Inherits row text colour so opacity: 0.72 on Not in Go rows stays >= 4.5:1. */
  .badges-item--muted {
    border-style: dashed;
  }

  .trend {
    color: var(--color-up);
    font-weight: 700;
  }

  .trend--down { color: var(--color-down); }

  .linkIcon {
    display: inline-block;
    width: 12px;
    height: 12px;
    margin-right: var(--space-xs);
    vertical-align: -1px;
    background-size: contain;
    background-repeat: no-repeat;
  }

  .linkIcon--research {
    flex: none;
    width: 1rem;
    margin-right: 0;
  }

  .linkIcon--brave { background-image: url("__FAVICON_BRAVE__"); }
  .linkIcon--google { background-image: url("__FAVICON_GOOGLE__"); }
  .linkIcon--feed { background-image: url("__ICON_FEED__"); }

  .linksCell {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-s);
  }

  .linksCell-link {
    display: inline-flex;
    align-items: center;
    min-height: 24px;
    white-space: nowrap;
  }

  .linksCell-link::before {
    content: "";
    flex: none;
    width: 12px;
    height: 12px;
    margin-right: var(--space-xs);
    background-size: contain;
    background-repeat: no-repeat;
  }

  .linksCell-link--aa::before { background-image: url("__FAVICON_AA__"); }
  .linksCell-link--brave::before { background-image: url("__FAVICON_BRAVE__"); }
  .linksCell-link--google::before { background-image: url("__FAVICON_GOOGLE__"); }
  .linksCell-link--opencode::before { background-image: url("__FAVICON_OPENCODE__"); }

  .arenaCell-link {
    display: inline-flex;
    align-items: center;
    min-height: 24px;
  }

  .arenaCell-link::before {
    content: "";
    flex: none;
    width: 12px;
    height: 12px;
    margin-right: var(--space-xs);
    background-image: var(--favicon-arena);
    background-size: contain;
    background-repeat: no-repeat;
  }

  .epochEciCell-link {
    display: inline-flex;
    align-items: center;
    min-height: 24px;
  }

  .epochEciCell-link::before {
    content: "";
    flex: none;
    width: 12px;
    height: 12px;
    margin-right: var(--space-xs);
    background-image: url("__FAVICON_EPOCH__");
    background-size: contain;
    background-repeat: no-repeat;
  }

  .visuallyHidden {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
    border: 0;
  }

  .emptyState {
    padding: var(--space-m);
    border-top: 1px solid var(--color-border);
    color: var(--color-text-muted);
  }

  .changesLog {
    padding: var(--space-m);
    border-top: 1px solid var(--color-border);
  }

  .changesLog-entry {
    margin-top: var(--space-m);
    padding-top: var(--space-m);
    border-top: 1px solid var(--color-border);
    scroll-margin-top: var(--space-m);
  }

  .changesLog-entry:first-child {
    margin-top: 0;
    padding-top: 0;
    border-top: 0;
  }

  .changesLog-entry:target { background: var(--color-surface); }

  .changesLog-entryTitle {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: var(--space-xs) var(--space-s);
    font-size: 1rem;
  }

  .changesLog-time {
    order: -1;
    flex: 0 0 100%;
    color: var(--color-text-muted);
    font-size: 0.875rem;
    font-weight: 400;
  }

  .changesLog-permalink {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 24px;
    min-height: 24px;
    font-weight: 400;
  }

  .changesLog-detail { margin-top: var(--space-s); }

  .changesLog-label {
    margin-top: var(--space-s);
    color: var(--color-text-muted);
    font-size: 0.875rem;
  }

  .changesLog-research {
    display: flex;
    align-items: baseline;
    gap: var(--space-s);
    margin-top: var(--space-s);
    font-size: 0.875rem;
  }

  .changesLog-researchText { flex: 1 1 auto; min-width: 0; }

  .changesLog-researchLabel { color: var(--color-text-muted); }

  .changesLog-items { margin-top: var(--space-xs); }

  /* Two-column rows: the marker column is fixed, so wrapped lines always
     align under the text. */
  .changesLog-item {
    display: flex;
    align-items: baseline;
    gap: var(--space-s);
  }

  .changesLog-item + .changesLog-item { margin-top: var(--space-xs); }

  .changesLog-marker { flex: none; width: 1em; color: var(--color-up); }

  .changesLog-marker--down { color: var(--color-down); }

  .changesLog-text { flex: 1 1 auto; min-width: 0; }

  .changesLog-modelGroup { margin-top: var(--space-xs); }
  .changesLog-modelGroup + .changesLog-modelGroup { margin-top: var(--space-s); }

  .changesLog-model {
    display: flex;
    align-items: baseline;
    gap: var(--space-s);
    font-size: 1rem;
  }

  .changesLog-modelItems {
    margin-top: var(--space-xs);
    margin-left: calc(1em + var(--space-s));
    padding-left: var(--space-m);
    list-style: disc;
  }

  .changesLog-modelItem + .changesLog-modelItem { margin-top: var(--space-xs); }

  .changesLog-note { color: var(--color-text-muted); }
  .changesLog-note + .changesLog-note { margin-top: var(--space-s); }

  .pageFooter {
    padding-top: var(--space-l);
    border-top: 1px solid var(--color-border);
    color: var(--color-text-muted);
    font-size: 0.9375rem;
  }

  .pageFooter-meta {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-s) var(--space-l);
    align-items: baseline;
  }

  .pageFooter-metaLabel { color: var(--color-text); }
  .pageFooter-metaValue { min-width: 0; }

  .pageFooter-text { margin-top: var(--space-l); }

  .pageFooter-divider {
    margin-top: var(--space-l);
    border-top: 1px solid var(--color-border);
  }

  .pageFooter-link {
    display: inline-flex;
    align-items: center;
    gap: var(--space-s);
    min-height: 1.5rem;
    margin-block: calc((1.5em - 1.5rem) / 2);
  }

  .pageFooter-sourceIcon {
    flex: none;
    width: 1.375rem;
    height: 1.375rem;
    margin-inline: 0.1875rem;
  }

  .pageFooter-scores {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    column-gap: var(--space-xs);
    row-gap: var(--space-m);
    margin-top: var(--space-l);
  }

  /* Overhang the text row without changing its line-box height. */
  .pageFooter-scoresLabel {
    display: inline-flex;
    align-items: center;
    margin-block: calc((1.5em - 1.5rem) / 2);
  }

  .pageFooter-scoresLink {
    display: inline-flex;
    align-items: center;
    min-height: 1.5rem;
  }

  .pageFooter-scoreGroup {
    display: inline-flex;
    align-items: center;
    gap: var(--space-xs);
    margin-block: calc((1.5em - 1.75rem) / 2);
  }

  .pageFooter-score {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.75rem;
    height: 1.75rem;
    border: 2px solid var(--color-score-ring);
    border-radius: 50%;
    background: var(--color-new-bg);
    color: var(--color-score-ring);
    font-size: 0.75rem;
    font-weight: 700;
  }

  .pageFooter-source,
  .pageFooter-byline {
    display: flex;
    align-items: center;
    margin-top: var(--space-m);
  }

  .pageFooter-bylineIcon {
    flex: none;
    width: 1.75rem;
    height: 1.75rem;
    margin-block: calc((1.5em - 1.75rem) / 2);
  }

}
"""

_STYLESHEET = (
    _STYLESHEET.replace("__FAVICON_AA__", _FAVICON_AA)
    .replace("__FAVICON_BRAVE__", _FAVICON_BRAVE)
    .replace("__FAVICON_GOOGLE__", _FAVICON_GOOGLE)
    .replace("__ICON_FEED__", _ICON_FEED)
    .replace("__FAVICON_OPENCODE__", _FAVICON_OPENCODE)
    .replace("__FAVICON_ARENA_DARK__", _FAVICON_ARENA_DARK)
    .replace("__FAVICON_ARENA__", _FAVICON_ARENA)
    .replace("__FAVICON_EPOCH__", _FAVICON_EPOCH)
    .replace("__FONT_FACE_CSS__", _FONT_FACE_CSS)
)

_THEME_KEY = "opencode-deals-theme"
_RESEARCH_SEARCH_KEY = "opencode-deals-research-search"
_HEAD_SCRIPT = (
    "try{const t=window.localStorage.getItem("
    f'"{_THEME_KEY}"'
    ');if(t==="light"||t==="dark"){document.documentElement.dataset.theme=t;}}catch(_){}'
)

_SCRIPT = """
"use strict";
const STATE_KEY = "opencode-deals-ui-state";
const THEME_KEY = "__THEME_KEY__";
const RESEARCH_SEARCH_KEY = "__RESEARCH_SEARCH_KEY__";
const BRAVE_URL_PREFIX = "__BRAVE_URL_PREFIX__";
const GOOGLE_AI_URL_PREFIX = "__GOOGLE_AI_URL_PREFIX__";
const SORT_ALIASES = { "Go": "go-monthly", "Go Plus": "go-plus-monthly" };
const SUN_ICON =
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" ' +
  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<circle cx="12" cy="12" r="4"/>' +
  '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41' +
  'M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>';
const MOON_ICON =
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" ' +
  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
const darkQuery = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

function systemTheme() {
  return darkQuery && darkQuery.matches ? "dark" : "light";
}

function currentTheme() {
  const override = document.documentElement.dataset.theme;
  return override === "light" || override === "dark" ? override : systemTheme();
}

function createSegmentedToggle(config) {
  const group = document.createElement("div");
  group.className = "segmentedToggle " + config.className;
  group.setAttribute("role", "radiogroup");
  group.setAttribute("aria-label", config.label);
  const indicator = document.createElement("div");
  indicator.className = "segmentedToggle-indicator";
  group.appendChild(indicator);
  const segments = config.values.map(function (value) {
    const segment = document.createElement("button");
    segment.type = "button";
    segment.className = "segmentedToggle-segment";
    segment.dataset.value = value;
    segment.setAttribute("role", "radio");
    segment.setAttribute("aria-label", config.segmentLabel(value));
    const icon = config.icon(value);
    if (typeof icon === "string") { segment.innerHTML = icon; } else { segment.appendChild(icon); }
    segment.addEventListener("click", function () { choose(value, true); });
    group.appendChild(segment);
    return segment;
  });
  function choose(value, notify) {
    segments.forEach(function (segment) {
      const selected = segment.dataset.value === value;
      segment.setAttribute("aria-checked", selected ? "true" : "false");
      segment.tabIndex = selected ? 0 : -1;
      segment.classList.toggle("segmentedToggle-segment-isSelected", selected);
    });
    const selectedIndex = segments.findIndex(function (segment) {
      return segment.dataset.value === value;
    });
    indicator.classList.toggle("segmentedToggle-indicator-isSecond", selectedIndex > 0);
    if (notify) { config.onSelect(value); }
  }
  group.addEventListener("keydown", function (event) {
    const keys = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp", "Home", "End"];
    if (!keys.includes(event.key)) { return; }
    const current = segments.indexOf(document.activeElement);
    if (current < 0) { return; }
    let next = current;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      next = (current + 1) % segments.length;
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      next = (current - 1 + segments.length) % segments.length;
    } else if (event.key === "Home") {
      next = 0;
    } else {
      next = segments.length - 1;
    }
    event.preventDefault();
    segments[next].focus();
    choose(segments[next].dataset.value, true);
  });
  choose(config.initial, false);
  return { group: group, choose: function (value) { choose(value, false); } };
}

const themeToggle = createSegmentedToggle({
  className: "themeToggle",
  label: "Theme",
  values: ["light", "dark"],
  initial: currentTheme(),
  segmentLabel: function (value) { return value === "light" ? "Light" : "Dark"; },
  icon: function (value) { return value === "light" ? SUN_ICON : MOON_ICON; },
  onSelect: function (value) {
    if (value === systemTheme()) {
      delete document.documentElement.dataset.theme;
      try { window.localStorage.removeItem(THEME_KEY); } catch (_) {}
    } else {
      document.documentElement.dataset.theme = value;
      try { window.localStorage.setItem(THEME_KEY, value); } catch (_) {}
    }
  },
});
if (darkQuery && darkQuery.addEventListener) {
  darkQuery.addEventListener("change", function () {
    if (!document.documentElement.dataset.theme) { themeToggle.choose(systemTheme()); }
  });
}

const RESEARCH_LABELS = { brave: "Brave Ask", google: "Google AI Mode" };

function storedResearchSearch() {
  try {
    const stored = window.localStorage.getItem(RESEARCH_SEARCH_KEY);
    // "duck" migrates to Google AI Mode and is rewritten to match.
    if (stored === "duck") { window.localStorage.setItem(RESEARCH_SEARCH_KEY, "google"); }
    return stored === "google" || stored === "duck" ? "google" : "brave";
  } catch (_) { return "brave"; }
}

function applyResearchSearch(target) {
  const other = target === "google" ? "brave" : "google";
  const prefix = target === "google" ? GOOGLE_AI_URL_PREFIX : BRAVE_URL_PREFIX;
  document.querySelectorAll("a").forEach(function (anchor) {
    if (!anchor.href.includes("search.brave.com/ask")
        && !anchor.href.includes("google.com/search")) { return; }
    const prompt = new URL(anchor.href).searchParams.get("q");
    if (prompt === null) { return; }
    anchor.href = prefix + new URLSearchParams({ q: prompt }).toString().slice(2);
    if (anchor.classList.contains("modelTable-modelLink--" + other)) {
      anchor.classList.remove("modelTable-modelLink--" + other);
      anchor.classList.add(target === "google" ? "modelTable-modelLink--google"
        : "modelTable-modelLink--brave");
    }
    if (anchor.classList.contains("linksCell-link--" + other)) {
      anchor.classList.remove("linksCell-link--" + other);
      anchor.classList.add(target === "google" ? "linksCell-link--google"
        : "linksCell-link--brave");
    }
    const aria = anchor.getAttribute("aria-label");
    if (aria && aria.startsWith(RESEARCH_LABELS[other] + " research for")) {
      anchor.setAttribute(
        "aria-label", RESEARCH_LABELS[target] + aria.slice(RESEARCH_LABELS[other].length));
    }
    if (anchor.textContent.trim() === RESEARCH_LABELS[other]) {
      anchor.textContent = RESEARCH_LABELS[target];
    }
  });
  document.querySelectorAll(".linkIcon--brave, .linkIcon--google").forEach(function (icon) {
    icon.classList.remove("linkIcon--" + other);
    icon.classList.add(target === "google" ? "linkIcon--google" : "linkIcon--brave");
  });
  document.querySelectorAll(".changesLog-researchLabel").forEach(function (label) {
    label.textContent = RESEARCH_LABELS[target] + ":";
  });
}

const researchSearchToggle = createSegmentedToggle({
  className: "researchSearchToggle",
  label: "Research search",
  values: ["brave", "google"],
  initial: storedResearchSearch(),
  segmentLabel: function (value) { return RESEARCH_LABELS[value]; },
  icon: function (value) {
    const icon = document.createElement("span");
    if (value === "google") {
      icon.className = "segmentedToggle-icon segmentedToggle-icon--google";
    }
    else { icon.className = "segmentedToggle-icon segmentedToggle-icon--brave"; }
    icon.setAttribute("aria-hidden", "true");
    return icon;
  },
  onSelect: function (value) {
    try { window.localStorage.setItem(RESEARCH_SEARCH_KEY, value); } catch (_) {}
    applyResearchSearch(value);
  },
});
applyResearchSearch(storedResearchSearch());

const toggleStack = document.createElement("div");
toggleStack.className = "toggleStack";
toggleStack.appendChild(themeToggle.group);
toggleStack.appendChild(researchSearchToggle.group);
const pageHeader = document.querySelector(".pageHeader");
if (pageHeader) { pageHeader.prepend(toggleStack); }

function readState() {
  try {
    const raw = window.sessionStorage.getItem(STATE_KEY);
    if (!raw) { return null; }
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
  } catch (_) {
    return null;
  }
}

function writeState(state) {
  try {
    window.sessionStorage.setItem(STATE_KEY, JSON.stringify(state));
  } catch (_) {}
}

function sortValue(cell, type) {
  const raw = cell.dataset.value !== undefined ? cell.dataset.value
    : cell.textContent.trim();
  if (type === "num") {
    const number = Number.parseFloat(raw);
    return Number.isNaN(number) ? -Infinity : number;
  }
  return raw.toLowerCase();
}

function disclosureIdFor(el) {
  const disclosure = el.closest("details.disclosure");
  const title = disclosure ? disclosure.querySelector(".disclosure-title") : null;
  return title ? title.id : "";
}

const SORT_SVG_NS = "http://www.w3.org/2000/svg";
const SORT_ICON_PATHS = {
  none:
    '<path fill="none" stroke="currentColor" stroke-width="1.5" ' +
    'stroke-linecap="round" stroke-linejoin="round" d="M3 6l3-3 3 3M3 10l3 3 3-3"/>',
  ascending: '<path fill="currentColor" d="M6 4L10.5 11.5H1.5Z"/>',
  descending: '<path fill="currentColor" d="M6 12L10.5 4.5H1.5Z"/>',
};

const sortStatus = document.createElement("div");
sortStatus.className = "visuallyHidden";
sortStatus.setAttribute("role", "status");
sortStatus.setAttribute("aria-live", "polite");
sortStatus.setAttribute("aria-atomic", "true");
const mainRegion = document.querySelector("main");
if (mainRegion) { mainRegion.appendChild(sortStatus); }

let announceFrame = 0;

function announceSort(th, direction) {
  const button = th.querySelector("button");
  const label = (button && button.getAttribute("aria-label")) || th.textContent.trim();
  const message = "Sorted by " + label + ", " + direction + ".";
  if (announceFrame) {
    cancelAnimationFrame(announceFrame);
    announceFrame = 0;
  }
  if (sortStatus.textContent === message) {
    // Clear and re-set next frame so identical announcements across tables still fire.
    sortStatus.textContent = "";
    announceFrame = requestAnimationFrame(function () {
      announceFrame = 0;
      sortStatus.textContent = message;
    });
  } else {
    sortStatus.textContent = message;
  }
}

function syncHeaderState(th) {
  const button = th.querySelector("button");
  if (!button) { return; }
  const sort = th.getAttribute("aria-sort");
  const isAsc = sort === "ascending";
  const isDesc = sort === "descending";
  button.classList.toggle("modelTable-sort-isAsc", isAsc);
  button.classList.toggle("modelTable-sort-isDesc", isDesc);
  const icon = button.querySelector(".modelTable-sortIcon");
  if (icon) {
    icon.classList.toggle("modelTable-sortIcon-isActive", isAsc || isDesc);
    icon.innerHTML = isAsc
      ? SORT_ICON_PATHS.ascending
      : isDesc ? SORT_ICON_PATHS.descending : SORT_ICON_PATHS.none;
  }
}

function headCells(table) {
  return table.tHead ? Array.from(table.tHead.rows[0].cells) : [];
}

function sortTable(table, th, direction) {
  const body = table.tBodies[0];
  const headers = headCells(table);
  if (!body || !headers.length) { return; }
  const index = headers.indexOf(th);
  if (index < 0) { return; }
  const goIndex = headers.findIndex(function (cell) {
    return cell.textContent.trim() === "Go monthly";
  });
  headers.forEach(function (other) {
    other.removeAttribute("aria-sort");
    syncHeaderState(other);
  });
  th.setAttribute("aria-sort", direction);
  syncHeaderState(th);
  const type = th.dataset.sortType || "text";
  const dir = direction === "ascending" ? 1 : -1;
  // Precompute sort keys once per row to avoid DOM reads inside the comparator.
  const keyed = Array.from(body.rows, function (row) {
    const tieRaw = row.cells[index].dataset.tieValue;
    return {
      row: row,
      primary: sortValue(row.cells[index], type),
      tie: tieRaw === undefined ? null : Number.parseFloat(tieRaw),
      go: goIndex >= 0 ? sortValue(row.cells[goIndex], "num") : 0,
    };
  });
  keyed.sort(function (a, b) {
    if (a.primary < b.primary) { return -dir; }
    if (a.primary > b.primary) { return dir; }
    if (a.tie !== null && b.tie !== null && a.tie !== b.tie) {
      return a.tie < b.tie ? -dir : dir;
    }
    // Other columns fall back to the Go monthly column: ties order by the
    // most generous allowance first.
    if (goIndex < 0) { return 0; }
    return a.go < b.go ? 1 : a.go > b.go ? -1 : 0;
  });
  const frag = document.createDocumentFragment();
  keyed.forEach(function (item) { frag.appendChild(item.row); });
  body.appendChild(frag);
}

const filterInput = document.querySelector(".goFilter-input");
const disclosures = Array.from(document.querySelectorAll("details.disclosure"));
const tables = Array.from(document.querySelectorAll("table"));
const tableScrolls = Array.from(document.querySelectorAll(".tableScroll"));

function collectState() {
  const openDisclosures = {};
  disclosures.forEach(function (disclosure) {
    const id = disclosureIdFor(disclosure);
    if (id) { openDisclosures[id] = disclosure.open; }
  });
  const sorts = {};
  tables.forEach(function (table) {
    const id = disclosureIdFor(table);
    if (!id) { return; }
    const active = headCells(table).find(function (th) {
      const sort = th.getAttribute("aria-sort");
      return sort === "ascending" || sort === "descending";
    });
    if (active) {
      sorts[id] = {
        col: active.dataset.sortId || active.textContent.trim(),
        dir: active.getAttribute("aria-sort"),
      };
    }
  });
  return {
    showNotInGo: filterInput ? filterInput.checked : false,
    disclosures: openDisclosures,
    sorts: sorts,
    scrollY: window.scrollY,
  };
}

function saveState() {
  writeState(collectState());
}

tables.forEach(function (table) {
  const headers = headCells(table);
  if (!table.tBodies[0] || !headers.length) { return; }
  headers.forEach(function (th) {
    if (!th.dataset.sortId) { return; }
    let button = th.querySelector("button");
    if (!button) {
      button = document.createElement("button");
      button.type = "button";
      button.className = "modelTable-sort";
      button.textContent = th.textContent;
      const fullLabel = th.getAttribute("aria-label");
      if (fullLabel) {
        button.setAttribute("aria-label", fullLabel);
        th.removeAttribute("aria-label");
      }
      const icon = document.createElementNS(SORT_SVG_NS, "svg");
      icon.classList.add("modelTable-sortIcon");
      icon.setAttribute("viewBox", "0 0 12 16");
      icon.setAttribute("width", "12");
      icon.setAttribute("height", "16");
      icon.setAttribute("aria-hidden", "true");
      icon.setAttribute("focusable", "false");
      button.appendChild(icon);
      th.replaceChildren(button);
      th.classList.add("modelTable-headCell-isSortable");
      syncHeaderState(th);
    }
    button.addEventListener("click", function () {
      const current = th.getAttribute("aria-sort");
      const direction = current === "ascending"
        ? "descending"
        : current === "descending"
          ? "ascending"
          : (th.dataset.sortDefault || "ascending");
      sortTable(table, th, direction);
      announceSort(th, direction);
      saveState();
    });
  });
});

let isRestoring = false;

function restoreScroll(savedY) {
  // Skipped tableScroll regions only expose their 320px placeholder height.
  // Reveal them so scrollTo can reach a saved position near the page end.
  tableScrolls.forEach(function (element) {
    element.style.contentVisibility = "visible";
  });
  void document.documentElement.scrollHeight;
  window.scrollTo(0, savedY);
  requestAnimationFrame(function () {
    requestAnimationFrame(function () {
      tableScrolls.forEach(function (element) {
        element.style.contentVisibility = "";
      });
    });
  });
}

function openDisclosureForHash(forceScroll) {
  const hash = window.location.hash;
  if (!hash || hash.length < 2) { return; }
  let id = hash.slice(1);
  try { id = decodeURIComponent(id); } catch (_) {}
  const target = document.getElementById(id);
  const disclosure = target ? target.closest("details.disclosure") : null;
  if (!disclosure) { return; }
  const wasClosed = !disclosure.open;
  if (wasClosed) { disclosure.open = true; }
  if (wasClosed || forceScroll) { target.scrollIntoView(); }
}

function restoreState() {
  const saved = readState();
  if (!saved) {
    openDisclosureForHash(true);
    return;
  }
  isRestoring = true;
  if (filterInput && typeof saved.showNotInGo === "boolean") {
    filterInput.checked = saved.showNotInGo;
  }
  if (saved.disclosures && typeof saved.disclosures === "object") {
    disclosures.forEach(function (disclosure) {
      const id = disclosureIdFor(disclosure);
      if (id && typeof saved.disclosures[id] === "boolean") {
        disclosure.open = saved.disclosures[id];
      }
    });
  }
  if (saved.sorts && typeof saved.sorts === "object") {
    tables.forEach(function (table) {
      const id = disclosureIdFor(table);
      const spec = id ? saved.sorts[id] : null;
      if (!spec || (spec.dir !== "ascending" && spec.dir !== "descending")) { return; }
      const savedCol = SORT_ALIASES[spec.col] || spec.col;
      const th = headCells(table).find(function (cell) {
        return Boolean(cell.dataset.sortId) && (
          cell.dataset.sortId === savedCol || cell.textContent.trim() === spec.col
        );
      });
      if (th && th.getAttribute("aria-sort") !== spec.dir) {
        sortTable(table, th, spec.dir);
      }
    });
  }
  if (
    !window.location.hash
    && typeof saved.scrollY === "number"
    && Number.isFinite(saved.scrollY)
  ) {
    if ("scrollRestoration" in window.history) {
      window.history.scrollRestoration = "manual";
    }
    restoreScroll(saved.scrollY);
  } else if ("scrollRestoration" in window.history) {
    window.history.scrollRestoration = "auto";
  }
  openDisclosureForHash(true);
  setTimeout(function () { isRestoring = false; }, 0);
}

restoreState();

window.addEventListener("hashchange", function () {
  openDisclosureForHash(false);
  saveState();
});

if (filterInput) {
  filterInput.addEventListener("change", saveState);
}
disclosures.forEach(function (disclosure) {
  disclosure.addEventListener("toggle", function () {
    if (!isRestoring) { saveState(); }
  });
});

let scrollTimer = 0;
window.addEventListener("scroll", function () {
  if (isRestoring) { return; }
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(saveState, 100);
}, { passive: true });
window.addEventListener("pagehide", saveState);
// Re-apply saved UI state on every pageshow so non-bfcache back navigations
// cannot overwrite checkbox or scroll state after synchronous script execution.
window.addEventListener("pageshow", restoreState);
"""


_SCRIPT = (
    _SCRIPT.replace("__THEME_KEY__", _THEME_KEY)
    .replace("__RESEARCH_SEARCH_KEY__", _RESEARCH_SEARCH_KEY)
    .replace("__BRAVE_URL_PREFIX__", BRAVE_AI_URL_PREFIX)
    .replace("__GOOGLE_AI_URL_PREFIX__", GOOGLE_AI_URL_PREFIX)
)


def _csp_hash(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return f"'sha256-{base64.b64encode(digest).decode('ascii')}'"


# Omit frame-ancestors because browsers ignore it inside <meta> CSP with a console warning.
# style-src-attr permits inline custom properties used to size Request bar pairs;
# style elements and scripts stay hash-locked. connect-src 'self' lets Lighthouse
# fetch robots.txt from the page context; scripts cannot send data off-origin.
_CSP_CONTENT = (
    "default-src 'none'; "
    f"script-src {_csp_hash(_HEAD_SCRIPT)} {_csp_hash(_SCRIPT)}; "
    f"style-src {_csp_hash(_STYLESHEET)}; "
    "style-src-attr 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'"
)


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


@lru_cache(maxsize=1)
def _git_short_sha() -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
    except OSError, subprocess.SubprocessError:
        return None
    return out or None


def _source_version() -> str:
    try:
        calver = version("opencode-deals-monitor")
    except PackageNotFoundError:
        calver = "dev"
    sha = os.environ.get("GITHUB_SHA", "").strip()[:7] or _git_short_sha()
    return f"{calver}+{sha}" if sha else calver


def _fmt_cost(value: float | None) -> str:
    return "—" if value is None else f"${value:.2f}"


def _number_sort_value(value: float | int | None) -> str:
    return "-Infinity" if value is None else str(value)


def _fmt_score(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}"


def _fmt_int(value: int | None) -> str:
    return "—" if value is None else f"{value:,}"


def _plan_sort_value(value: str | None) -> str:
    if value is None:
        return "-Infinity"
    if "∞" in value:
        return "Infinity"
    digits = value.replace("$", "").replace(",", "")
    return digits or "-Infinity"


def _allowance_float(value: str | None) -> float:
    return float(_plan_sort_value(value))


RequestScale = tuple[float, float]

_REQUEST_CAPTION = (
    "Bars for Estimated requests share one logarithmic scale; printed figures are exact."
)


def _request_number(value: str | None) -> float | None:
    """Finite numeric Estimated requests value, excluding ``∞`` and missing."""
    number = numeric_plan_value(value)
    return number if isfinite(number) and number >= 0 else None


def _request_number_text(value: float) -> str:
    return f"{value:g}"


def _shared_request_scale(entries: list[ModelEntry]) -> RequestScale:
    """Smallest positive and largest finite estimates across all plans."""
    values = [
        number
        for entry in entries
        for field_name in ESTIMATED_REQUEST_FIELDS
        if (number := _request_number(entry.get(field_name))) is not None
    ]
    positive = [number for number in values if number > 0]
    return min(positive, default=1), max(values, default=1)


def _request_scale_style(scale: RequestScale) -> str:
    request_min, request_max = scale
    return (
        f'style="--request-min: {_request_number_text(request_min)}; '
        f'--request-max: {_request_number_text(request_max)}"'
    )


def _order_by_allowance(entries: list[ModelEntry]) -> list[ModelEntry]:
    """Default order: the most generous Go allowances rise to the top."""
    return sorted(
        entries,
        key=lambda entry: (
            -_allowance_float(entry["go_allowance"]),
            entry["name"].casefold(),
        ),
    )


def _allowance_tier(entry: ModelEntry) -> int:
    """Heat tier from the Go allowance: 1 (hottest) to 5, 0 for no listing.

    Unlimited allowances are the hottest tier; paid allowances tier at
    $100 / $50 / $20 thresholds, with every remaining paid tier at 5.
    """
    value = entry["go_allowance"]
    if value is None:
        return 0
    if "∞" in value:
        return 1
    amount = _allowance_float(value)
    if amount >= 100:
        return 2
    if amount >= 50:
        return 3
    if amount >= 20:
        return 4
    if amount >= 1:
        return 5
    return 0


def _tier_class(entry: ModelEntry) -> str:
    tier = _allowance_tier(entry)
    return f" modelTable-row--tier{tier}" if tier else ""


def _days_before(today: str, date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        parsed_today = date.fromisoformat(today)
        parsed = date.fromisoformat(date_str)
    except ValueError:
        return None
    return (parsed_today - parsed).days


def _is_within_window(today: str, date_str: str | None) -> bool:
    days = _days_before(today, date_str)
    return days is not None and days <= RECENT_WINDOW_DAYS


def _computed_flags(entry: ModelEntry, today: str, baseline_date: str | None) -> list[str]:
    """New and Recently changed labels for the All tracked models table.

    ``New`` marks models that first appeared after monitoring began (the
    baseline date), so the starting inventory never lights up. The label
    holds for ``RECENT_WINDOW_DAYS`` days.
    """
    flags: list[str] = []
    seen_after_baseline = baseline_date is None or entry["first_seen"] > baseline_date
    if seen_after_baseline and _is_within_window(today, entry["first_seen"]):
        flags.append("New")
    last_changed = entry.get("last_changed")
    changed_after_first_seen = last_changed and last_changed > entry["first_seen"]
    if changed_after_first_seen and _is_within_window(today, last_changed):
        flags.append("Recently changed")
    return flags


def _fmt_date(value: str | None) -> str:
    if not value:
        return "—"
    return f'<time datetime="{_esc(value)}">{_esc(value)}</time>'


def _empty_sort_value(value: Any) -> str | None:
    """Emit empty data-value only when a text cell renders '—'."""
    return None if value else ""


def _badge_span(badge: str) -> str:
    cls = "badges-item"
    if badge == "Not in Go":
        cls += " badges-item--muted"
    return f'<span class="{cls}">{_esc(badge)}</span>'


def _badge_list(badges: list[str]) -> str:
    if len(badges) == 1:
        return _badge_span(badges[0])
    spans = "".join(_badge_span(badge) for badge in badges)
    return f'<span class="badges">{spans}</span>'


def _badges(entry: ModelEntry) -> str:
    badges = list(entry["badges"])
    if entry["is_free"] and "Free" not in badges:
        badges.append("Free")
    if not is_go_model(entry):
        badges.append("Not in Go")
    badges = list(dict.fromkeys(badges))
    if not badges:
        return "—"
    return _badge_list(badges)


def _th(
    label: str,
    sort_type: str | None = None,
    sort_id: str | None = None,
    *,
    initial_sort: str | None = None,
    first_dir: str | None = None,
    aria_label: str | None = None,
    extra_class: str | None = None,
) -> str:
    classes = f"modelTable-headCell {extra_class}" if extra_class else "modelTable-headCell"
    attrs = [f'class="{classes}"', 'scope="col"']
    if initial_sort in {"ascending", "descending"}:
        attrs.append(f'aria-sort="{initial_sort}"')
    if sort_id is not None:
        attrs.append(f'data-sort-type="{sort_type or "text"}"')
        attrs.append(f'data-sort-id="{_esc(sort_id)}"')
    if first_dir in {"ascending", "descending"}:
        attrs.append(f'data-sort-default="{first_dir}"')
    if aria_label:
        attrs.append(f'aria-label="{_esc(aria_label)}"')
    return f"<th {' '.join(attrs)}>{_esc(label)}</th>"


def _td(
    content: str,
    *,
    value: str | None = None,
    tie_value: str | None = None,
    extra_class: str | None = None,
) -> str:
    classes = f"modelTable-cell {extra_class}" if extra_class else "modelTable-cell"
    data = f' data-value="{_esc(value)}"' if value is not None else ""
    tie = f' data-tie-value="{_esc(tie_value)}"' if tie_value is not None else ""
    return f'<td class="{classes}"{data}{tie}>{content}</td>'


def _model_heading_cell(entry: ModelEntry) -> str:
    name = _esc(entry["name"])
    if entry.get("opencode_url"):
        icon_variant, href = "opencode", entry["opencode_url"]
    elif entry.get("info_url"):
        icon_variant, href = "aa", entry["info_url"]
    else:
        icon_variant, href = "brave", brave_ai_url(entry["name"])
    return (
        f'<th class="modelTable-cell modelTable-cell--first" scope="row">'
        f'<a class="modelTable-modelLink modelTable-modelLink--{icon_variant}" '
        f'href="{_esc(href)}" target="_blank" rel="noopener noreferrer">{name}</a></th>'
    )


def _links_cell(entry: ModelEntry) -> str:
    """Destinations in a fixed order: Brave Ask, OpenCode, then AA."""
    name = entry["name"]
    destinations = [
        (
            "brave",
            brave_ai_url(name),
            "Brave Ask",
            f"Brave Ask research for {name}",
        )
    ]
    if entry.get("opencode_url"):
        destinations.append(
            ("opencode", entry["opencode_url"], "OpenCode", f"OpenCode page for {name}")
        )
    if entry.get("info_url"):
        destinations.append(("aa", entry["info_url"], "AA", f"Artificial Analysis page for {name}"))
    links = "".join(
        f'<a class="linksCell-link linksCell-link--{variant}" href="{_esc(href)}" '
        f'target="_blank" rel="noopener noreferrer" '
        f'aria-label="{_esc(aria)}">{_esc(label)}</a>'
        for variant, href, label, aria in destinations
    )
    return f'<td class="modelTable-cell"><div class="linksCell">{links}</div></td>'


def _arena_cell(entry: ModelEntry) -> str:
    """Arena score rounded to a whole number, linked to its source page."""
    rating = entry.get("arena_rating")
    url = entry.get("arena_url") or ARENA_LEADERBOARD_URL
    label = f"Arena score for {entry['name']}"
    label += f": {rating:.0f}" if rating is not None else ": no Arena score"
    primary = "—" if rating is None else f"{rating:.0f}"
    link = (
        f'<a class="arenaCell-link" href="{_esc(url)}" target="_blank" '
        f'rel="noopener noreferrer" aria-label="{_esc(label)}">{primary}</a>'
    )
    return _td(link, value=_number_sort_value(rating))


def _epoch_eci_cell(entry: ModelEntry) -> str:
    """Epoch ECI to one decimal place, linked to its Epoch AI page or index."""
    eci = entry.get("epoch_eci")
    url = entry.get("epoch_url") or EPOCH_ECI_URL
    label = f"Epoch ECI for {entry['name']}"
    label += f": {eci:.1f}" if eci is not None else ": no Epoch ECI score"
    primary = _fmt_score(eci)
    link = (
        f'<a class="epochEciCell-link" href="{_esc(url)}" target="_blank" '
        f'rel="noopener noreferrer" aria-label="{_esc(label)}">{primary}</a>'
    )
    return _td(link, value=_number_sort_value(eci))


def _trend_cell(entry: ModelEntry) -> str:
    trend = entry.get("last_trend")
    if trend == "up":
        content = (
            '<span class="trend" aria-hidden="true">▲</span>'
            '<span class="visuallyHidden">better</span>'
        )
    elif trend == "down":
        content = (
            '<span class="trend trend--down" aria-hidden="true">▼</span>'
            '<span class="visuallyHidden">worse</span>'
        )
    else:
        content = "—"
    return _td(content, value=trend or "")


def _change_marker(direction: int) -> str:
    if direction > 0:
        return (
            '<span class="visuallyHidden">Better: </span>'
            '<span class="changesLog-marker" aria-hidden="true">▲</span>'
        )
    if direction < 0:
        return (
            '<span class="visuallyHidden">Worse: </span>'
            '<span class="changesLog-marker changesLog-marker--down" '
            'aria-hidden="true">▼</span>'
        )
    return '<span class="changesLog-marker" aria-hidden="true"></span>'


def _has_badge(entry: ModelEntry, badge: str) -> bool:
    return badge in entry["badges"]


def _request_bar(label: str, modifier: str, value: str | None) -> str:
    text = _esc(value or "—")
    value_span = (
        '<span class="requestBars-value">'
        f'<span class="visuallyHidden">{_esc(label)}: </span>{text}</span>'
    )
    if value is None:
        return f'<div class="requestBars-plan">{value_span}</div>'
    fill = ""
    if "∞" in value:
        fill = (
            f'<span class="requestBars-fill requestBars-fill--{modifier} '
            'requestBars-fill--unlimited"></span>'
        )
    else:
        number = _request_number(value)
        if number:
            fill = (
                f'<span class="requestBars-fill requestBars-fill--{modifier}" '
                f'style="--request-value: {_request_number_text(number)}"></span>'
            )
    track = f'<span class="requestBars-track" aria-hidden="true">{fill}</span>'
    return f'<div class="requestBars-plan">{track}{value_span}</div>'


def _request_bars_cell(entry: ModelEntry) -> str:
    plans = (
        ("Go", "go", entry.get("go_estimated_requests_per_5h")),
        ("Go Plus", "goPlus", entry.get("go_plus_estimated_requests_per_5h")),
    )
    content = (
        '<div class="requestBars">'
        + "".join(_request_bar(label, modifier, value) for label, modifier, value in plans)
        + "</div>"
    )
    return _td(
        content,
        value=_plan_sort_value(entry.get("go_estimated_requests_per_5h")),
        tie_value=_plan_sort_value(entry.get("go_plus_estimated_requests_per_5h")),
        extra_class="modelTable-cell--requests",
    )


def _deal_row(entry: ModelEntry) -> str:
    go = _esc(entry["go_allowance"] or "—")
    go_plus = _esc(entry["go_plus_allowance"] or "—")
    go_value = _plan_sort_value(entry["go_allowance"])
    go_plus_value = _plan_sort_value(entry["go_plus_allowance"])
    badges = " ".join(entry["badges"])
    in_cost = _fmt_cost(entry["input_cost_per_m"])
    out_cost = _fmt_cost(entry["output_cost_per_m"])
    in_value = _number_sort_value(entry["input_cost_per_m"])
    out_value = _number_sort_value(entry["output_cost_per_m"])
    since = _fmt_date(entry["allowance_since"])
    since_value = _empty_sort_value(entry["allowance_since"])
    row_classes = "modelTable-row" + _tier_class(entry)
    if not is_go_model(entry):
        row_classes += " modelTable-row-isNotInGo"
    return (
        f'<tr class="{row_classes}">'
        f"{_model_heading_cell(entry)}"
        f"{_trend_cell(entry)}"
        f"{_links_cell(entry)}"
        f"{_arena_cell(entry)}"
        f"{_epoch_eci_cell(entry)}"
        f"{_request_bars_cell(entry)}"
        f"{_td(go, value=go_value)}"
        f"{_td(go_plus, value=go_plus_value)}"
        f"{_td(_badges(entry), value=badges)}"
        f"{_td(in_cost, value=in_value)}"
        f"{_td(out_cost, value=out_value)}"
        f"{_td(since, value=since_value)}"
        f"</tr>"
    )


def _model_row(
    entry: ModelEntry,
    today: str,
    baseline_date: str | None,
) -> str:
    providers = ", ".join(entry["providers"]) or "—"
    go = _esc(entry["go_allowance"] or "—")
    go_plus = _esc(entry["go_plus_allowance"] or "—")
    go_value = _plan_sort_value(entry["go_allowance"])
    go_plus_value = _plan_sort_value(entry["go_plus_allowance"])
    context = _fmt_int(entry["context_limit"])
    output = _fmt_int(entry["output_limit"])
    context_value = _number_sort_value(entry["context_limit"])
    output_value = _number_sort_value(entry["output_limit"])
    in_cost = _fmt_cost(entry["input_cost_per_m"])
    out_cost = _fmt_cost(entry["output_cost_per_m"])
    in_value = _number_sort_value(entry["input_cost_per_m"])
    out_value = _number_sort_value(entry["output_cost_per_m"])
    flags = _computed_flags(entry, today, baseline_date)
    badges = [*entry["badges"], *flags]
    if entry["is_free"]:
        badges.append("Free")
    if not is_go_model(entry):
        badges.append("Not in Go")
    badges = list(dict.fromkeys(badges))  # dedupe, preserve order
    row_classes = (
        "modelTable-row"
        + _tier_class(entry)
        + (" modelTable-row-isNew" if "New" in flags else "")
        + (" modelTable-row-isChanged" if "Recently changed" in flags else "")
        + ("" if is_go_model(entry) else " modelTable-row-isNotInGo")
    )
    badge_block = _badge_list(badges) if badges else "—"
    return (
        f'<tr class="{row_classes}">'
        f"{_model_heading_cell(entry)}"
        f"{_trend_cell(entry)}"
        f"{_links_cell(entry)}"
        f"{_arena_cell(entry)}"
        f"{_epoch_eci_cell(entry)}"
        f"{_request_bars_cell(entry)}"
        f"{_td(go, value=go_value)}"
        f"{_td(go_plus, value=go_plus_value)}"
        f"{_td(badge_block, value=' '.join(entry['badges']))}"
        f"{_td(in_cost, value=in_value)}"
        f"{_td(out_cost, value=out_value)}"
        f"{_td(_esc(entry['id']))}"
        f"{_td(_esc(providers), value=_empty_sort_value(entry['providers']))}"
        f"{_td(context, value=context_value)}"
        f"{_td(output, value=output_value)}"
        f"{_td(_fmt_date(entry['first_seen']), value=_empty_sort_value(entry['first_seen']))}"
        f"{_td(_fmt_date(entry['last_changed']), value=_empty_sort_value(entry['last_changed']))}"
        f"</tr>"
    )


def _shared_head_cells() -> str:
    request_header = _th(
        "Est. req. / 5 hr",
        "num",
        "estimated-requests",
        first_dir="descending",
        aria_label=_ESTIMATED_REQUESTS_ARIA_LABEL,
    )
    go_header = _th(
        "Go monthly",
        "num",
        "go-monthly",
        initial_sort="descending",
        first_dir="descending",
    )
    arena_header = _th(
        "Arena",
        "num",
        "arena-rating",
        first_dir="descending",
        aria_label="Arena score",
    )
    epoch_header = _th(
        "Epoch ECI",
        "num",
        "epoch-eci",
        first_dir="descending",
        aria_label="Epoch ECI",
    )
    return (
        f"{_th('Model', 'text', 'model', extra_class='modelTable-headCell--first')}"
        f"{_th('Trend', 'text', 'trend', first_dir='descending')}"
        f"{_th('Links')}"
        f"{arena_header}"
        f"{epoch_header}"
        f"{request_header}"
        f"{go_header}"
        f"{_th('Go Plus monthly', 'num', 'go-plus-monthly', first_dir='descending')}"
        f"{_th('Badges', 'text', 'badges')}"
        f"{_th('In $/M', 'num', 'input-cost')}"
        f"{_th('Out $/M', 'num', 'output-cost')}"
    )


def _deal_table(
    entries: list[ModelEntry],
    heading_id: str,
    caption: str,
    empty_text: str,
    request_scale: RequestScale,
) -> str:
    if not entries:
        return f'<p class="emptyState">{_esc(empty_text)}</p>'
    head = (
        f"<tr>{_shared_head_cells()}"
        f"{_th('Active since', 'text', 'active-since', first_dir='descending')}</tr>"
    )
    rows = "".join(_deal_row(entry) for entry in _order_by_allowance(entries))
    table = (
        f'<table class="modelTable" '
        f"{_request_scale_style(request_scale)}>"
        f'<caption class="modelTable-caption">{_esc(caption)} '
        f"{_REQUEST_CAPTION}</caption>"
        f"<thead>{head}</thead>"
        f"<tbody>{rows}</tbody>"
        f"</table>"
    )
    return (
        f'<div class="tableScroll" tabindex="0" role="region" '
        f'aria-labelledby="{heading_id}">{table}</div>'
    )


def _all_models_table(
    entries: list[ModelEntry],
    today: str,
    baseline_date: str | None,
    request_scale: RequestScale,
) -> str:
    head = (
        f"<tr>{_shared_head_cells()}"
        f"{_th('ID', 'text', 'model-id')}"
        f"{_th('Providers', 'text', 'providers')}"
        f"{_th('Context', 'num', 'context', first_dir='descending')}"
        f"{_th('Output cap', 'num', 'output-cap', first_dir='descending')}"
        f"{_th('First seen', 'text', 'first-seen', first_dir='descending')}"
        f"{_th('Last changed', 'text', 'last-changed', first_dir='descending')}</tr>"
    )
    ordered = _order_by_allowance(entries)
    rows = "".join(_model_row(entry, today, baseline_date) for entry in ordered)
    return (
        f'<div class="tableScroll" tabindex="0" role="region" '
        f'aria-labelledby="all-models-heading">'
        f'<table class="modelTable" '
        f"{_request_scale_style(request_scale)}>"
        f'<caption class="modelTable-caption">'
        f"All tracked models from models.dev and the Go console. "
        f"Arena scores come from Arena.ai's Code Arena. "
        f"Epoch ECI scores come from Epoch AI. "
        f"Sorted by Go monthly allowance, with ties broken in Go order. "
        f"Models not in Go are untinted. {_REQUEST_CAPTION}</caption>"
        f"<thead>{head}</thead>"
        f"<tbody>{rows}</tbody>"
        f"</table></div>"
    )


def _key_group(heading: str, items: list[str], modifier: str) -> str:
    return (
        f'<div class="rowKey-group rowKey-group--{modifier}">'
        f'<span class="rowKey-heading">{_esc(heading)}</span>'
        f'<ul class="rowKey-list">{"".join(items)}</ul>'
        "</div>"
    )


def _swatch_item(variant: str, label: str) -> str:
    return (
        f'<li class="rowKey-item">'
        f'<span class="rowKey-swatch rowKey-swatch--{variant}" aria-hidden="true"></span>'
        f"{_esc(label)}</li>"
    )


_ROW_CONTROLS = (
    '<div class="tableControls">'
    '<div class="rowKey" role="group" aria-label="Table key">'
    + _key_group(
        "Go allowance",
        [
            _swatch_item(variant, label)
            for variant, label in [
                ("tier1", "Unlimited"),
                ("tier2", "$100+"),
                ("tier3", "$50+"),
                ("tier4", "$20+"),
                ("tier5", "Under $20"),
            ]
        ],
        "allowance",
    )
    + _key_group(
        f"Last {RECENT_WINDOW_DAYS} days",
        [
            _swatch_item("new", "New"),
            _swatch_item("changed", "Changed"),
        ],
        "recent",
    )
    + _key_group(
        "Estimated requests",
        [
            _swatch_item("requestGo", "Go"),
            _swatch_item("requestGoPlus", "Go Plus"),
        ],
        "requests",
    )
    + _key_group(
        "Trend",
        [
            '<li class="rowKey-item">'
            '<span class="trend" aria-hidden="true">▲</span>Better deal</li>',
            '<li class="rowKey-item">'
            '<span class="trend trend--down" aria-hidden="true">▼</span>Worse deal</li>',
        ],
        "trend",
    )
    + "</div>"
    + '<label class="goFilter">'
    + '<input class="goFilter-input" type="checkbox">'
    + "Show models not in Go"
    + "</label>"
    + "</div>"
)


def _disclosure(heading_id: str, title: str, inner: str) -> str:
    # Tables ship collapsed: no `open` attribute, so the page opens small.
    return (
        f'<details class="disclosure">'
        f'<summary class="disclosure-toggle">'
        f'<h2 class="disclosure-title" id="{heading_id}">{_esc(title)}</h2>'
        f"</summary>"
        f"{inner}</details>"
    )


def _banner(snapshot: Snapshot) -> str:
    verified = snapshot["console_html_verified_at"]
    if not snapshot["console_html_degraded"]:
        return ""
    when = _fmt_date((verified or "").split("T")[0]) if verified else "an earlier check"
    return (
        f'<div class="statusBanner" role="status">'
        f"<p>{degraded_refresh_sentence()} "
        f"Showing figures from the last successful check on "
        f"{when}.</p></div>"
    )


def _model_label(names: dict[str, str], models: dict[str, ModelEntry], key: str) -> str:
    current = models.get(key)
    return names.get(key) or (current["name"] if current else key)


def _changes_log(history: list[HistoryEntry], models: dict[str, ModelEntry]) -> str:
    if not history:
        return '<p class="emptyState">No changes recorded yet.</p>'
    items: list[str] = []
    for entry in reversed(history):
        anchor = entry_anchor(entry["id"])
        names = entry.get("names") or {}
        affected_keys = list(
            dict.fromkeys(
                [
                    *entry["added"],
                    *(change["key"] for change in entry["changed"]),
                    *entry["removed"],
                ]
            )
        )

        def label(key: str, entry_names: dict[str, str] = names) -> str:
            return _model_label(entry_names, models, key)

        details: list[str] = []
        if entry.get("note"):
            details.append(f'<p class="changesLog-note">{_esc(entry["note"])}</p>')
        if entry["added"]:
            groups: list[str] = []
            for key in entry["added"]:
                values = resolve_starting_values(entry, key, models)
                items_html = (
                    '<ul class="changesLog-modelItems">'
                    + "".join(
                        f'<li class="changesLog-modelItem">{_esc(line)}</li>'
                        for line in format_starting_lines(values)
                    )
                    + "</ul>"
                    if values
                    else ""
                )
                groups.append(
                    f'<div class="changesLog-modelGroup">'
                    f'<h4 class="changesLog-model">{_change_marker(1)}'
                    f'<span class="changesLog-text">{_esc(label(key))}</span></h4>'
                    f"{items_html}</div>"
                )
            details.append(f'<p class="changesLog-label">Starting</p>{"".join(groups)}')
        if entry["changed"]:
            groups: list[str] = []
            for key, trend, group in group_changes_by_model(entry["changed"]):
                direction = 1 if trend == "up" else -1 if trend == "down" else 0
                items_html = "".join(
                    f'<li class="changesLog-modelItem">{_esc(format_change_text(change))}</li>'
                    for change in group
                )
                groups.append(
                    f'<div class="changesLog-modelGroup">'
                    f'<h4 class="changesLog-model">{_change_marker(direction)}'
                    f'<span class="changesLog-text">{_esc(label(key))}</span></h4>'
                    f'<ul class="changesLog-modelItems">{items_html}</ul>'
                    f"</div>"
                )
            details.append(f'<p class="changesLog-label">Changed</p>{"".join(groups)}')
        if entry["removed"]:
            ended = "".join(
                f'<li class="changesLog-item">{_change_marker(-1)}'
                f'<span class="changesLog-text">{_esc(label(key))}</span></li>'
                for key in entry["removed"]
            )
            details.append(
                f'<p class="changesLog-label">Ended</p><ul class="changesLog-items">{ended}</ul>'
            )
        if affected_keys:
            research_links = ", ".join(
                f'<a href="{_esc(brave_ai_url(label(key)))}" '
                f'target="_blank" rel="noopener noreferrer" '
                f'aria-label="Brave Ask research for {_esc(label(key))}">'
                f"{_esc(label(key))}</a>"
                for key in affected_keys
            )
            details.append(
                '<p class="changesLog-research">'
                '<span class="linkIcon linkIcon--brave linkIcon--research" '
                'aria-hidden="true"></span>'
                '<span class="changesLog-researchText">'
                '<span class="changesLog-researchLabel">Brave Ask:</span> '
                f"{research_links}</span></p>"
            )
        if entry["degraded"]:
            details.append(
                f'<p class="changesLog-note">{degraded_refresh_sentence()} '
                "The figures were carried forward from the last successful check.</p>"
            )
        if not details:
            continue
        timestamp = entry["timestamp"]
        items.append(
            f'<li class="changesLog-entry" id="{_esc(anchor)}">'
            f'<h3 class="changesLog-entryTitle">'
            f"<span>{_esc(entry['title'])}</span> "
            f'<time class="changesLog-time" datetime="{_esc(timestamp)}">'
            f"{_esc(format_timestamp(timestamp))}</time> "
            f'<a class="changesLog-permalink" href="#{_esc(anchor)}" '
            f'aria-label="Link to this entry">#</a>'
            f"</h3>"
            f'<div class="changesLog-detail">{"".join(details)}</div>'
            f"</li>"
        )
    if not items:
        return '<p class="emptyState">No changes recorded yet.</p>'
    return f'<ol class="changesLog">{"".join(items)}</ol>'


def build_page(snapshot: Snapshot, history: list[HistoryEntry], settings: Settings) -> str:
    """Render the full self-contained status page."""
    models = snapshot["models"]
    new_entries = [entry for entry in models.values() if _has_badge(entry, "New")]
    free_entries = [entry for entry in models.values() if entry["is_free"]]
    limited_entries = [entry for entry in models.values() if _has_badge(entry, "Limited time")]
    updated = snapshot["updated_at"]
    updated_human = format_timestamp(updated)
    today = updated.split("T")[0]
    baseline_date = history[0]["timestamp"].split("T")[0] if history else None
    request_scale = _shared_request_scale(list(models.values()))
    news = _deal_table(
        new_entries,
        "new-heading",
        "Models marked New on the Go console.",
        "No models are marked New.",
        request_scale,
    )
    frees = _deal_table(
        free_entries,
        "free-heading",
        "Models with a free tier.",
        "No models have a free tier.",
        request_scale,
    )
    limiteds = _deal_table(
        limited_entries,
        "limited-heading",
        "Models marked Limited time on the Go console.",
        "No models are marked Limited time.",
        request_scale,
    )
    all_models = _all_models_table(list(models.values()), today, baseline_date, request_scale)
    base = settings.base_url
    canonical_url = f"{base}/"
    card_url = f"{base}/{SOCIAL_CARD_FILENAME}"
    escaped_title = _esc(settings.feed_title)
    heading_title = escaped_title.replace("OpenCode Go", "OpenCode&nbsp;Go")
    escaped_desc = _esc(PAGE_DESCRIPTION)
    escaped_url = _esc(canonical_url)
    escaped_card = _esc(card_url)
    og_image_alt = (
        "OpenCode Go Deals Monitor: allowances, prices, Arena scores and Epoch ECI, "
        "checked every 6 hours"
    )
    structured_data = build_structured_data_json(snapshot, settings)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{_CSP_CONTENT}">
<script>{_HEAD_SCRIPT}</script>
<title>{escaped_title}</title>
<meta name="description" content="{escaped_desc}">
<link rel="canonical" href="{escaped_url}">
<meta property="og:type" content="website">
<meta property="og:title" content="{escaped_title}">
<meta property="og:description" content="{escaped_desc}">
<meta property="og:url" content="{escaped_url}">
<meta property="og:image" content="{escaped_card}">
<meta property="og:image:width" content="{SOCIAL_CARD_WIDTH}">
<meta property="og:image:height" content="{SOCIAL_CARD_HEIGHT}">
<meta property="og:image:alt" content="{og_image_alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{escaped_title}">
<meta name="twitter:description" content="{escaped_desc}">
<meta name="twitter:image" content="{escaped_card}">
<link rel="icon" type="image/svg+xml" href="{_FAVICON_SITE}">
<link rel="alternate" type="application/atom+xml" title="OpenCode Go Deals" href="feed.xml">
<link rel="alternate" type="application/json" title="OpenCode Go Deals snapshot" href="deals.json">
<style>{_STYLESHEET}</style>
<script type="application/ld+json">{structured_data}</script>
</head>
<body>
<a class="skipLink" href="#main-content">Skip to main content</a>
<div class="page">
<header class="pageHeader">
<div class="pageHeader-heading">
<img class="pageHeader-icon" src="{_FAVICON_SITE}" alt="" width="40" height="40">
<h1 class="pageHeader-title">{heading_title}</h1>
</div>
<p class="pageHeader-meta">Last updated
<time datetime="{_esc(updated)}">{_esc(updated_human)}</time></p>
<p class="pageHeader-meta pageHeader-meta--version">Version
<span>{_esc(_source_version())}</span></p>
<p class="pageHeader-meta pageHeader-meta--subscribe"><a href="feed.xml"><span
class="linkIcon linkIcon--feed" aria-hidden="true"></span>Subscribe</a></p>
</header>
<main id="main-content" class="page-main">
{_banner(snapshot)}
<p class="pageIntro">Tracks OpenCode Go monthly allowances, Estimated requests, prices,
free models and promotional badges, plus Arena scores and Epoch ECI from Arena.ai and
Epoch AI. It checks every 6 hours and publishes only when something changes. Use the
<a href="feed.xml">Atom feed</a> or read the <a href="deals.json">JSON snapshot</a>.</p>
{_ROW_CONTROLS}
{_disclosure("changes-heading", "Recent changes", _changes_log(history, models))}
{_disclosure("new-heading", "New models", news)}
{_disclosure("free-heading", "Free models", frees)}
{_disclosure("limited-heading", "Limited time", limiteds)}
{_disclosure("all-models-heading", "All tracked models", all_models)}
</main>
<footer class="pageFooter">
<dl class="pageFooter-meta">
<dt class="pageFooter-metaLabel">Data:</dt>
<dd class="pageFooter-metaValue"><a href="deals.json">deals.json</a>,
<a href="{SCHEMA_FILENAME}">field schema</a> and
<a href="{LLMS_FILENAME}">guide for AI agents</a></dd>
<dt class="pageFooter-metaLabel">Sources:</dt>
<dd class="pageFooter-metaValue">models.dev, the OpenCode&nbsp;Go console,
<a href="https://arena.ai/leaderboard/code/webdev"
target="_blank" rel="noopener noreferrer">Arena.ai</a> (CC BY 4.0) and
<a href="https://epoch.ai/eci"
target="_blank" rel="noopener noreferrer">Epoch AI</a> (CC BY 4.0)</dd>
</dl>
<p class="pageFooter-text">Model names link to the OpenCode model page, or to Artificial
Analysis or a Research search (Brave Ask or Google AI Mode) where no page exists. The Links
column lists the Research search, OpenCode and Artificial Analysis destinations where
they exist. The Arena column shows Arena scores from Arena.ai under
CC BY 4.0, rounded to whole numbers, and links to each model's Code Arena page
or the Code Arena leaderboard. The Epoch ECI column shows Epoch ECI scores from
Epoch AI under CC BY 4.0 to one decimal place, and links to each model's Epoch AI
page or the Epoch Capabilities Index. External links open in a new tab.</p>
<hr class="pageFooter-divider">
<p class="pageFooter-scores">
<span class="pageFooter-scoresLabel"><a class="pageFooter-scoresLink"
href="{_PAGESPEED_URL}" target="_blank" rel="noopener noreferrer"
aria-label="{_PAGESPEED_LABEL}">PageSpeed Insights</a><span aria-hidden="true">:</span></span>
{_PAGESPEED_SCORES}</p>
<p class="pageFooter-source"><a class="pageFooter-link" href="{REPO_URL}"
target="_blank" rel="noopener noreferrer">{_GITHUB_ICON}Source on GitHub</a></p>
<p class="pageFooter-byline"><a class="pageFooter-link"
href="{_BYLINE_URL}" target="_blank"
rel="noopener noreferrer">{_BYLINE_ICON}A little project by Charles Roper</a></p>
</footer>
</div>
<script>{_SCRIPT}</script>
</body>
</html>
"""
