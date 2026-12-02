# Iosevka Charon Mono Subset

Two static WOFF2 faces of
[Iosevka Charon Mono](https://github.com/google/fonts/tree/8064df88b17c53a56c84330e31566fbb972726cb/ofl/iosevkacharonmono),
built with the sibling `font-subsetting` repo:

```sh
uv run font-subset build iosevka-charon-mono
```

The 203-codepoint subset covers printable ASCII, Latin-1, and the symbols the
status page uses (middle dot, em dash, ellipsis, infinity, up/down triangles).

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `IosevkaCharonMono-Regular-subset.woff2` | 14072 | `976c67b94bd914e8094c93a52cad5a4c072d0adf110ea3784bec215662730e35` |
| `IosevkaCharonMono-Bold-subset.woff2` | 13856 | `b0b209873ff2f9060f28c9c148aee7f20efc603de218cef9e45b42e7a83217f0` |

Upstream commit `8064df88b17c53a56c84330e31566fbb972726cb` (2026-11-14) of
`google/fonts` at `ofl/iosevkacharonmono`.

Copyright 2015-2025 The Iosevka Project Authors. Licensed under the SIL Open
Font License 1.1; see `OFL.txt`.

Budget: 32 KB per face. To update, re-copy both faces and `OFL.txt` from the
`font-subsetting` repo's `dist/`, then update the hashes here and in
`tests/test_builders.py`.
