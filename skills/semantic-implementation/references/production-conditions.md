# Compare conditions and trace affected tasks

The request for a notice requires **both** a date and an opening time. Its
specification permits **either**. The opening time itself has conflicting
sources. Which notices satisfy the specification but fail the request, and
which tasks depend on the disputed time?

[notice.json](../examples/notice.json) places two independent checks in the
`chain` field of a [production input](production.md). Run this command from
the repository root with Lean 4.36.0 available.

```sh
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/notice.json
```

For MCP, pass the entire file as the `payload` object of `audit_claims` with
`kind="production"`. The inner `chain` alone lacks the other production fields.
See [inputs and diagnostics](mcp-contract.md#running-audit_claims).

This example returns `disposition="pass"` even though the specification is
weaker than the request. Read `metadata.kernel_output.chain` in the `formal_lean`
evidence item. The top-level production findings cover source and usage checks.
The following answers are inside `chain`.

## Which notices would slip through?

In `rules[0]`, read bits in the order of `fields`. A `1` means the field is present.

| Bits | Notice contains | Request `[[1, 2]]` | Specification `[[1], [2]]` |
| --- | --- | --- | --- |
| `00` | Neither field | Fails | Fails |
| `01` | Time only | Fails | Meets |
| `10` | Date only | Fails | Meets |
| `11` | Both fields | Meets | Meets |

The two counterexamples are `rules[0]["weak-spec"] = ["01", "10"]`.
Check whether allowing a missing date or time was intended. Setting `spec` to
`[[1, 2]]` removes both counterexamples.

For another rule, name 1–10 distinct fields and number them from one. A negative
number negates a field. Every condition in a group must hold, and at least one
group must hold. Thus `[]` is impossible and `[[]]` is unconditional.

Supply at least one of `request`, `spec` or `design` with conditions and set
unwritten stages to `null`. Inspect `weak-design`, `lost-at-spec` and
`lost-at-design` for further differences. Set `seen` to `null` if there is no
sample. For a partial sample such as `[true, null]`, inspect
`observed.request.depends` for an unknown field that can change the verdict.

## Which tasks need to wait for the time?

In `flow[0].jobs`, both 案内本文 (the text) and 冊子 (the booklet) have
`value="conflict"` with `時刻` in `reasons`. 略図 (the sketch map) uses only the
name and map data, so its value stays `met`. Correcting the specification alone
leaves this conflict in place.

- Use `met`, `unmet`, `missing`, `unconfirmed` or `conflict` for each fact.
- Reference two earlier results by name in each job. Use `and` if both are
  needed or `or` if either suffices. Supply the underlying fact names in
  `expected` to compare them with `reads`, including indirect inputs.
  Omitting `expected` skips that comparison.
- Inspect `value`, `reasons` and `comparison` together. A broken reference or
  mismatch may leave `value` null even when `computed` has an intermediate result.

Keep `chain.schema` as `production-chain/draft-v1` for this format. To run
only one comparison, leave the unused list (`rules` or `flow`) empty.
