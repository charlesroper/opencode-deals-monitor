# Benchmark match report

Generated on 2026-12-21 from the enriched `public/deals.json`. Regenerate after a monitor update with:

```bash
uv run python scripts/benchmark_report.py
```

The script reads the `arena_*`, `epoch_eci` and `epoch_url` fields already written by the generator. It does not refetch or rematch either source, and no alias map is applied.

## Output

```text
Benchmark matches in public/deals.json

Arena score matches
  all tracked models: 184
    with Arena score: 124
  Go models: 32
    with Arena score: 26
  console Go models: 29
    with Arena score: 23
  matched without a score: 0
  unmatched opencode-go provider models: 13
    cat-jam-free
    crouton-alpha-free
    hungerg-free
    iceman-contributor-free
    longcat-2.0
    longcat-2.5
    longcat-2.5-free
    longcat-2.5-preview-free
    qwen3.7-plus
    qwen3.8-flash
    space-bunny
    step-5
    subq-savant-1.4-free
  unmatched Go models: 6
    iceman-contributor-free
    longcat-2.5
    qwen3.7-plus
    qwen3.8-flash
    step-5
    subq-savant-1.4-free

Epoch ECI matches
  all tracked models: 184
    with Epoch ECI: 99
  Go models: 32
    with Epoch ECI: 21
  console Go models: 29
    with Epoch ECI: 19
  verified Epoch AI page without Epoch ECI: 1
    mimo-v2.6-pro
  unmatched opencode-go provider models: 26
    cat-jam-free
    crouton-alpha-free
    deepseek-v4.1-flash-fast
    hungerg-free
    hy3
    hy4-flash
    hy4-preview
    iceman-contributor-free
    longcat-2.0
    longcat-2.5
    longcat-2.5-free
    longcat-2.5-preview-free
    mimo-v2.5
    mimo-v2.5-pro
    mimo-v2.6-flash
    mimo-v2.6-pro
    minimax-m2.7
    minimax-m3.1-flash
    minimax-m3.1-flash-free
    minimax-m4
    qwen3.8-flash
    space-bunny
    step-5
    step-5-preview
    step-5-preview-free
    subq-savant-1.4-free
  unmatched Go models: 11
    deepseek-v4.1-flash-fast
    hy4-flash
    iceman-contributor-free
    longcat-2.5
    mimo-v2.6-flash
    mimo-v2.6-pro
    minimax-m3.1-flash
    minimax-m4
    qwen3.8-flash
    step-5
    subq-savant-1.4-free
```
