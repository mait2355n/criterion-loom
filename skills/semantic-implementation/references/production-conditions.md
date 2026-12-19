# Compare conditions and trace affected tasks

Use the optional `chain` field of a [production check](production.md) when a
requirement can be expressed as observable conditions. Keep an ambiguous reading
open until its meaning is clear enough to encode. The two checks below are
independent. Supply an empty array for the unused one.

Save this complete input as `notice.json`. Run
`uv run --locked semantic-guard claims --kind production --file notice.json`
or pass the object as `payload` with `kind="production"` to `audit_claims` on
`semantic-guard-mcp`.

```json
{
  "schema_version": "production-check/v1",
  "context": "production",
  "phase": "decide",
  "artifact": "notice",
  "revision": "r1",
  "chain": {
    "schema": "production-chain/draft-v1",
    "rules": [{
      "name": "notice",
      "fields": ["日付", "開場時刻"],
      "request": [[1, 2]],
      "spec": [[1], [2]],
      "design": null,
      "seen": null
    }],
    "flow": [{
      "name": "案内",
      "facts": [
        {"name": "時刻", "value": "conflict"},
        {"name": "名称", "value": "met"},
        {"name": "地図", "value": "met"}
      ],
      "jobs": [
        {"name": "案内本文", "op": "and", "left": "時刻", "right": "名称", "expected": ["時刻", "名称"]},
        {"name": "略図", "op": "and", "left": "名称", "right": "地図", "expected": ["名称", "地図"]},
        {"name": "冊子", "op": "and", "left": "案内本文", "right": "略図", "expected": ["名称", "時刻", "地図"]}
      ]
    }]
  }
}
```

## Compare a request with its specification

The requester wants both a date and an opening time. The specification allows
either. In `analysis.chain.rules`, `weak-spec` includes `01` (time alone) and
`10` (date alone). Either example satisfies the specification while failing the
request. Check whether the difference was intended.

- Number 1–10 `fields` starting at 1. A negative number negates that field.
  Require every condition inside one group and at least one group overall.
  Thus `[]` is impossible and `[[]]` is unconditional.
- Supply at least one of `request`, `spec` or `design` with conditions. Set unwritten
  stages to `null`. Set `seen` to `null` for no sample or supply one observed value
  per field, such as `[true, null]` when only the date is known.
- Inspect `weak-spec` and `weak-design` for counterexamples. Inspect `lost-at-spec`
  and `lost-at-design` for options that a later stage excludes. For a partial sample,
  check `observed` for `depends` pairs where one unknown field changes the result.
  Confirm that the input allows those fields to vary independently in practice.

## Trace the consequences for work

In `analysis.chain.flow`, the conflicting time affects the text (案内本文) and
booklet (冊子). The map (略図) requires only the name and map data, so its value
remains `met`.

Use `met`, `unmet`, `missing`, `unconfirmed` or `conflict` for each fact.
Reference two earlier results by name in each job. Use `and` if both are needed
or `or` if either suffices. For an independent comparison, supply the underlying
fact names in `expected`, including those used through intermediate jobs.
Omitting `expected` skips that comparison.

Check `reads` for direct and indirect inputs and `reasons` for facts supporting
the outcome. A broken reference or mismatch can leave `value` null downstream.
Keep that uncertainty visible even if `computed` contains an intermediate value.
No job result grants permission to act.
