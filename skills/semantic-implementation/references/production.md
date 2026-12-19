# Review one production decision

Check what a requirement commits the author to, what a revision changes, or how a
claim is used. A change from survey respondents to all visitors matters even when
the number stays the same. Moving an example headcount into a purchase order also
changes its use. Skip ordinary conversation, purely visual reuse and edits with the
same meaning and use. Avoid repeating a completed check on the same evidence,
revision and use.

Use `audit_claims` with `kind="production"` on `semantic-guard-mcp` with one input object
as `payload`. For the CLI, save either example below as `event.json` and run from
the repository root. Use `--file -` for standard input. Structured checks use
[local Lean 4.36.0](../SKILL.md).

```sh
uv run --locked semantic-guard claims --kind production --file event.json
```

## Compare a revision

This example changes the population behind “half”. The AI supplied the interpretation
of the revision. Check that interpretation against the survey before reusing the claim.

```json
{
  "schema_version": "production-check/v1",
  "context": "production",
  "phase": "change",
  "artifact": "survey",
  "revision": "r2",
  "before": "回答した来場者の半数が希望した。",
  "after": "来場者の半数が希望した。",
  "reading": {
    "by": "ai",
    "purpose": "fact",
    "before": {"claim": ["半数が希望"], "scope": ["回答した来場者"]},
    "after": {"claim": ["半数が希望"], "scope": ["来場者全員"]}
  },
  "signals": ["premise"]
}
```

Expect `scope` in `analysis.changed_axes`. The example supplies neither the underlying
observation nor a list of uses. Inspect `unmapped_basis` and `coverage_gap` before
assuming the change is supported.

- Choose `phase` from `draft`, `decide`, `change`, `reuse`, `handoff`. For production,
  identify the artifact and revision and provide a passage, signal or structured
  evidence. Keep private text out of IDs. Use printable IDs of 1–128 characters
  without surrounding spaces. A valid `context=conversation` input skips the check.
- Attribute the reading to `ai` or `user`. In each of `reading.before` and
  `reading.after`, use short phrases for the relevant axes only. Use `claim` for the
  assertion, `scope` for who or what it covers, `basis` for the evidence, `use` for
  where it matters, `force` for proposal, obligation or decision, and `open` for
  unanswered questions. Use the same phrases for equivalent meanings. Preserve
  links between subjects and quantities. An initial draft can use an empty
  `reading.before` object.
- Set `reading.purpose` to `fact` for an external claim or supplied constraint,
  `definition` for an author's stipulation or hypothetical assumption, or `proposal`
  for an undecided suggestion. A number chosen for a design may need no measurement.
  A reported count needs a source. Leave the purpose out if unclear and record the
  uncertainty in `open`.
- In a long document, supply `focus.before`, `focus.after`, or both. Each takes
  exact `text` including relevant qualifications and exceptions. For repeated text,
  add a zero-based Unicode code point `start`. For `after` equal to `東と西と東`,
  select the second 東 with `"focus":{"after":{"text":"東","start":4}}`.
  A stale or ambiguous occurrence is invalid. Check
  `trigger.focus` and end-exclusive references such as `@after[4:5]`. The selection
  narrows wording cues while keeping explicit evidence and the full input binding.
- For a known concern, use `signals` from `requirement`, `choice`, `scope`, `premise`,
  `source`, `consumer`, `uncertain`, `conflict`. Explicit signals and structured
  checks can matter even if the wording is unchanged.

## Check for shared evidence and missing uses

Here two documents copy one ticket count. A sign takes its figure from the website,
but the work list stops at the website. Save this example as `program.json` for the
artifact check below.

```json
{
  "schema_version": "production-check/v1",
  "context": "production",
  "phase": "handoff",
  "artifact": "program",
  "revision": "r2",
  "sources": [
    {"id": "ticket", "parents": [], "method": "count"},
    {"id": "sheet", "parents": ["ticket"], "actor": "user"},
    {"id": "proof", "parents": ["ticket"], "actor": "ai"}
  ],
  "claims": [
    {"id": "capacity", "source": "sheet", "checks": ["proof"], "purpose": "fact", "speaker": "user", "reader": "ai"}
  ],
  "dependencies": {
    "changed": ["capacity"],
    "outputs": ["web", "sign", "map"],
    "uses": [["capacity", "web"]],
    "observed": [["capacity", "web"], ["web", "sign"]],
    "complete": true
  }
}
```

Expect `common_origin` for `capacity` and `missing_use` for `sign`. Recheck the count
against an independent observation, then inspect `web` and `sign`. No path to `map`
appears in these data. Check coverage before ruling it out.

- Describe the origin of the specific claim. Use `parents: []` for a known root and
  `parents: null` for unknown ancestry. Compare observation IDs (`origin`), methods
  (`method`) and matching content (`text` or `sha256`). Check whether the comparison
  sources also share an origin or method with each other. A common method can
  reproduce a mistake even across distinct sources. Treat matches as reasons to
  investigate. Source `actor`, claim `speaker` and `reader` are supplied roles
  (`user`, `ai`, `external` or `unknown`).
- Each dependency pair runs from a source to its consumer. Gather `observed`
  independently of the declared `uses`. Supply `declared_by` and `observed_by`
  as source IDs when known. Set `complete=true` only with explicit observations
  covering the intended range. Unobserved use can still exist.
- Optional `dependencies.documents` entries with `id` and `text` let the checker
  compare a subset of local Markdown links. The checker opens no files or URLs.
  In `dependencies.probes`, identify `source`, `target`, output SHA-256 values
  `before` and `after`, and whether the change was `isolated`. A link or a changed
  output warrants tracing the actual dependency.
- For requirements, specifications, designs, samples and task prerequisites,
  use [a structured condition comparison](production-conditions.md) in `chain`.
  Leave unknown conditions open.

## Attach evidence to an artifact

Plan, prose diff and artifact audits can highlight material that warrants rereading. When the handoff depends on a production check, run `audit_claims(kind="production", payload=...)` on `semantic-guard-mcp` (or `semantic-guard claims --kind production --file program.json`) alongside `audit_spec(mode="artifact_membership", ...)` on the exact candidate body.

```sh
uv run --locked semantic-guard spec --mode artifact_membership --file program.md
uv run --locked semantic-guard claims --kind production --file program.json
```

Keep the exact candidate body intact and verify `artifact` matches when reviewing a handoff. Re-run both checks after any edit to the body.

## Read the result

The unified CLI wraps the `production-result/v1` kernel output inside a sealed `semantic-guard-audit/v2` envelope on stdout. Without Lean 4.36.0, structured checks fail closed (`unproved` / `disposition="warn"`). Check `disposition`, `obligations`, `findings`, and the nested kernel `state` separately:

| State | Next step |
| --- | --- |
| `skipped` | Check why the event did not trigger a review. |
| `needs_input` | Add the relevant reading or evidence before relying on a structured check. |
| `review` | Inspect each finding's `evidence`, affected uses in `review`, and `next_action`. |
| `checked` | Report the scope checked and remaining unknowns. |

Invalid input exits `2`, runtime failures exit `1`, and `--fail-on warn|block` exits `3` after emitting JSON when the threshold is met.

Resolve what the source can establish. If evidence conflicts, pause affected
decisions and their dependents, continue independent work and show the competing
passages to the decision owner. Always keep `acceptance.status="pending"`. The audit writes no decision record and proves neither truth nor completeness.
