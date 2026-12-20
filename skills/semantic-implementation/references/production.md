# Check a revision, its sources and its uses

Use `production` to compare two readings, trace a shared source or find consumers
missing from the declared list. Keep the original passages and the revision they
belong to alongside your input. The kernel compares the relations you supply.

Run the examples from the repository root with Lean 4.36.0 available. For MCP,
call `audit_claims` with `kind="production"` and the linked JSON file's contents
as the `payload` object. Read `metadata.kernel_output` in the `evidence` item whose
`tier` is `formal_lean`. See [inputs and diagnostics](mcp-contract.md#running-audit_claims).

## Did the population change?

| Revision | Wording | Population encoded in the example |
| --- | --- | --- |
| Original | 回答した来場者の半数が希望した。 | Visitors who responded |
| Revised | 来場者の半数が希望した。 | All visitors |

[survey.json](../examples/survey.json) records the same proportion on the `claim`
axis and different populations on the `scope` axis. The reader supplied this
interpretation. Check the actual survey before extending the result to all visitors.

```sh
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/survey.json
```

Expect `changed_axes=["scope"]` inside the kernel output. The overall `disposition`
is `pass` because this input raises no source or usage finding. The example provides
no observation that could justify the broader claim.

Each `reading` entry names an `axis` with two arrays of strings, `before` and `after`.
The kernel compares membership in the arrays. Reordering the same values leaves
the axis unchanged. Use the same label for the same meaning and keep each quantity
attached to the population it describes.

## Did the check reuse the same count? Who else used it?

[shared-origin.json](../examples/shared-origin.json) models a ticket count. The
worksheet and the document used to check it both draw on one tally. The declared list
ends at the website, but an observed link continues to the printed sign.

```sh
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/shared-origin.json
```

This example should return `disposition="warn"` with `formal_lean` evidence.
Two different findings explain why.

| `findings[].rule_id` | Detail in the kernel output | Follow-up |
| --- | --- | --- |
| `production.origin.shared` | `claims[0].checks[0]` has `relation="shared"` and `roots=["ticket"]` | Check the count against an independent observation. |
| `production.usage.missing` | `usage.missing` contains `["web","sign"]` | Add the sign to the register and recheck it when the website changes. |

`usage.review` contains `web` and `sign`. The map appears in `usage.outside` because
the supplied paths do not reach it. Check for unrecorded uses before ruling it out.

## Preparing another input

Start from a complete example. The current v2 entry points read all twelve
top-level fields below. Use `[]` for unused lists and `null` for an unused `chain`.
The older `production-check/v1` event needs to be mapped to these fields first.

The input is checked before calling Lean. A missing field, an invalid pair or
a malformed condition reports the field path, such as `production.parents[0]`.
The CLI exits with code `2` and MCP returns an input error. An unresolved
reference in a well-formed graph is still passed to Lean for review.

If the kernel is unavailable, the reason is `formal_kernel_unavailable`.
Execution failure or an incomplete response gives `kernel_execution_failed`.
Either leaves the formal check `unproved` without formal evidence.

| Fields | How to supply them |
| --- | --- |
| `ids`, `parents`, `roots`, `unknown` | List source IDs. Each parent pair points **from copy to source**. `["sheet","ticket"]` means the sheet copied the ticket tally. Distinguish known roots from sources whose ancestry is unknown. |
| `claims` | Give each claim an `id`, its `source` ID and a `checks` list of comparison source IDs. Inspect `origins` for incomplete traces and cycles. |
| `changed`, `outputs` | List the starting IDs and the outputs whose dependence you want to check. |
| `declared`, `observed`, `probes` | Each pair points **from input to consumer**. `["web","sign"]` means the sign uses the website. Keep recorded dependencies, observed uses and possible links separate. Inspect `usage.probe_only` before treating a possible link as established. |
| `reading` | Supply the axes to compare, as in the survey example. |
| `chain` | Supply a [condition and task comparison](production-conditions.md) when the requirements can be expressed as observable conditions. |

Check the evidence item as well as the result. A `warn` with `unproved` and no
`formal_lean` evidence cannot establish a shared origin or missing use. A `pass`
can still contain a change of scope or a counterexample inside `chain`.

For an artifact review, run `audit_spec(mode="artifact_membership", ...)` on the
exact candidate body separately. Record which revision the production input
describes. Recheck affected links and readings after an edit. No result grants
permission to publish or records a human decision.
