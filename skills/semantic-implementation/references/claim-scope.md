# Trace a decision or a withdrawal

Use `claim_scope` to check the consequences of a proposed reading. For “withdraw the
second decision”, supply the original words and mark the decisions in order. To
find work that depends on a withdrawn claim, supply the claims and their dependencies.

Run the commands from the repository root with Lean 4.36.0 available. For MCP, call
`audit_claims` with `kind="claim_scope"` and the **contents** of the linked JSON file
as the `payload` object. A path, a bare sentence and a lone `{"text": "..."}` do not
supply the annotations these examples require. See [inputs and diagnostics](mcp-contract.md#running-audit_claims).

## Which decision was withdrawn?

> 提案pを採る。提案qを採る。二つ目の決定を撤回する。

[withdrawal.json](../examples/withdrawal.json) records one reading of this passage.
The speaker adopts `p`, adopts `q` and withdraws the second decision.

```sh
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/withdrawal.json
```

In `evidence`, find the entry with `tier="formal_lean"`. Read
`metadata.kernel_output.reviews[0]` in that entry.

| Field | Expected result | What it tells you |
| --- | --- | --- |
| `consistent` | `true` | The frames are in order and their quoted spans match the source. |
| `links[2]` | `effect="cancel"`, `basis=[1]` | The third frame points back to the second vote. |
| `slots` | `p` is `current`, `q` is `withdrawn` | The history still contains both decisions. |
| `decisions` | `p` has `sign="support"`, `q` has `sign=null` | No current position on `q` follows from this history. |

A null sign alone cannot tell you why the position is open. Check `held`, `links` and
`slots` before reporting a withdrawal. Withdrawing support leaves rejection undecided.

To adapt `reviews[0]`, keep the source text and actor in `sources`, put the subjects
you want reported in `subjects` and record each interpretation in `frames`.

- `source` indexes `sources` from zero. `start` and `stop` count Unicode code points from
  zero, excluding `stop`. Copy the corresponding substring into `exact`, including
  punctuation. For example, `[7, 14)` selects 「提案qを採る。」.
- In this example, the first two frames are the speaker's own votes
  (`voice="self"`, `op="vote"`). The third is `op="cancel"` with `ordinal=2`.
  Ordinals count decisions from one. Frame references in `basis` start at zero.
- The review follows the actor of the last source in each review. Preserve attributed speech.
  A quoted proposal alone gives no authority to act. Check the interpretation of
  each frame against the original wording even when `consistent` is true. If `exact` differs from the source
  slice, this example returns `consistent=false` and `disposition="block"`.

## Which work used the withdrawn claim?

Suppose the speaker defines 「開いてる」 as “open for business” and 「近い」 as
“five minutes from the station”. A draft guide uses the second definition.
The speaker then withdraws that definition.

[dependent-claims.json](../examples/dependent-claims.json) encodes this history
as `through_end` and an ordered `events` array. This is a separate input shape.
Keep the source passages alongside your interpretation when using this form.

```sh
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/dependent-claims.json
```

Read `metadata.kernel_output` on the `formal_lean` evidence item. In `changes`,
`fix` has `state="applied"` and `chosen="near"`. In `claims`, `open` stays `active`,
`near` becomes `withdrawn` and `guide` becomes `affected` because it depends on
`near`. Recheck the five-minute estimate wherever the guide used it. A top-level
`pass` can coexist with an affected claim.

### Adapting the event history

- Keep all event fields shown in the file, including the empty arrays and strings.
  Supply the actor, originator and writer separately. Treat `directSpeech`,
  `linkClear` and `binding` as assertions you must justify from the source.
- Match the full `key`, including scope, time and version. Here
  `selector="ordinal"` and `ordinal=2` select the second meaning in scope `q1`.
  Questions, quotations and replacements do not count toward that number.
  Earlier entries retain their numbers after withdrawal.
- Put earlier claim IDs actually used in `depends`. A `needs` item specifies a
  `key`, `value` and `sign` to match. Inspect `unmet`, `clashes` and `reasons` in the
  returned claims. For an uncertain target, `selector="possible"` with candidate
  IDs in `refs` keeps even a single possible target open.
- If a number and a description disagree, inspect `changes[].state` and `held`.
  Preserve both references and ask which one applies before relying on the
  disputed claim. Use `through_end=false` for an incomplete history and inspect
  each resulting state. Missing later messages can change the interpretation.

The kernel only sees the supplied history and links. Verify speaker identity,
coverage and permission separately. Human acceptance remains pending.
