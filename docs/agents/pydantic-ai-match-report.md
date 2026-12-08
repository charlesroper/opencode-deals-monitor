# Pydantic AI match report

Pydantic AI is the AI model registry, not the Pydantic Python validation library.

Generated on 2026-12-08 from the enriched `public/deals.json` after a full
`uv run opencode-monitor --force` run. Regenerate after a deploy with:

```bash
uv run python scripts/pydantic_ai_report.py
```

The script reads the `pydantic_ai_*` fields already written by the generator; it
does not re-fetch or re-match the registry.

## Output

```text
Pydantic AI registry matches in public/deals.json
opencode-go provider entries: 48
  with Pydantic AI registry score: 22
console Go models: 30
  with Pydantic AI registry score: 19
matched without a score: 15
unmatched: 11
  cat-jam-free
  crouton-alpha-free
  hungerg-free
  iceman-contributor-free
  longcat-2.0
  longcat-2.5
  longcat-2.5-free
  longcat-2.5-preview-free
  qwen3.8-max
  space-bunny
  subq-savant-1.4-free
```

## Matched without a score

These `opencode-go` entries match a registry page but have no Intelligence
Index, so `pydantic_ai_score` is `null`:

`hy3`, `hy4`, `hy4-flash`, `hy4-preview`, `mimo-v2.5`, `mimo-v2.5-pro`,
`mimo-v2.6-flash`, `minimax-m2.7`, `minimax-m3.1-flash`,
`minimax-m3.1-flash-free`, `minimax-m4`, `qwen3.8-flash`, `step-5`,
`step-5-preview`, `step-5-preview-free`.

## Alias candidates

- `qwen3.8-max` has two near-matches in the registry, `qwen3.8-max-0902` and
  `qwen3.8-max-prime`. Neither is an exact match, so the field stays `null`.
- The LongCat entries have no registry model at all.
- `cat-jam-free`, `crouton-alpha-free`, `hungerg-free`,
  `iceman-contributor-free`, `space-bunny` and `subq-savant-1.4-free` have no
  registry entry.

No alias map is applied.
