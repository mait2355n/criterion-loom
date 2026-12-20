# Trace a decision or a withdrawal

## Which decision was withdrawn?

> 提案pを採る。提案qを採る。二つ目の決定を撤回する。

Run the following command from the repository root. Lean 4.36.0 can replay
the decisions. Without it, the reader still reports its interpretation and
the replay obligation stays `unproved`.

```sh
uv run --locked semantic-guard claims --kind claim_scope --text '提案pを採る。提案qを採る。二つ目の決定を撤回する。'
```

For MCP, call `audit_claims` with these arguments.

```json
{
  "kind": "claim_scope",
  "payload": {"text": "提案pを採る。提案qを採る。二つ目の決定を撤回する。"}
}
```

The source uses one local speaker. The result has two kinds of evidence.
Look up each item by `tier`.

| Tier | Where to look | Expected observation |
| --- | --- | --- |
| `nlp_signal` | `metadata.reviews[0].frames` | Two votes followed by `cancel` with `ordinal=2`. The last clause occupies `[14, 26)`. |
| `formal_lean` | `metadata.kernel_output.reviews[0].links[2]` | `effect="cancel"` and `basis=[1]`. The third frame points to the second vote. |
| `formal_lean` | `metadata.kernel_output.reviews[0].slots` | `p` is `current` and `q` is `withdrawn`. Both occurrences remain in the history. |
| `formal_lean` | `metadata.kernel_output.reviews[0].decisions` | `p` has `sign="support"`. The sign of `q` is `null`. |

The assessment for `q` has `verdict="unknown"` and `reasons=["withdrawn"]`.
Withdrawing support leaves rejection undecided. A separate rejection can
remain effective after the withdrawal.

## When the number and the name disagree

```sh
uv run --locked semantic-guard claims --kind claim_scope --text '提案pを採る。提案qを採る。提案rを採る。二つ目の提案pを撤回する。'
```

The speaker names `p` and points to the second vote, `q`. Expect `warn`.
Both readings agree with the words. The last link has `effect="unresolved"`
and points to both votes. All three original votes stay in `slots`.

In the `formal_lean` item, inspect `metadata.kernel_output.reviews[0].assessments`.
Each `basis` lists zero-based frames in the corresponding source reading.
Follow `links` to see the earlier frames for a correction or withdrawal.

| Subject | Verdict | Reasons | Basis |
| --- | --- | --- | --- |
| p | `held` | `["differentMatter"]` | `[0, 3]` |
| q | `held` | `["differentMatter"]` | `[1, 3]` |
| r | `accepted` | `[]` | `[2]` |

Lean shares the reference and verdict rules in `WorkVocabulary.Review` with
the Japanese replay. Each assessment is local to the speaker, `subject`,
`target_kind` (proposal or wording), `version` and recognized `purpose`.
Version zero means unspecified. For example, 「文案pを採る」 applies to wording
and 「表紙には提案pを採る」 applies to the cover. Neither supplies an unrestricted
proposal vote. Use `assessments` for these distinctions. The legacy
`decisions[].sign` summarizes unrestricted proposal votes across editions.
This reading supplies no authenticated actor, cross-document identity,
execution permission or human acceptance.

| Situation | What to expect |
| --- | --- |
| 「提案pを保留する」 | `held` with `explicit_hold`. This is a new judgment. It can pass the consistency check. |
| 「一つ目の決定を保留に訂正する」 | The correction replaces the first stance. Withdrawing that correction leaves the earlier stance retired. |
| 「やっぱり後のほうはナシで」 after two votes | `held` with `unresolved`. The reader cannot locate a unique change. |
| Conflicting votes within one scope | `conflict`. Check both current votes. |
| Missing, inactive or ambiguous prior decision | `missingPrior`, `inactivePrior` or `ambiguousPrior`. Inspect the unresolved link before using an affected judgment. |
| Incomplete history | `unconfirmed` with `partial_history`. Earlier votes remain visible. |

For an incomplete history send `{"text":"提案pを採る。","through_end":false}`,
or set `through_end` on each incomplete item in `reviews`. This flag takes a
JSON boolean. By default the replay covers the supplied text through its end.
External completeness requires separate evidence. The review's `held` list
tracks unresolved references. An empty string there covers all subjects.

## Check a proposed reading

[withdrawal.json](../examples/withdrawal.json) gives the same words with explicit
annotations. Pass the file contents as the MCP `payload` or run the CLI.

```sh
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/withdrawal.json
```

Change only the final `ordinal` from `2` to `1` in a copy. The quotation still
matches exactly, but the proposed withdrawal now targets the wrong decision.
Expect `disposition="block"` and `claim_scope.source_mismatch`. No Lean replay
runs on that submission. The `nlp_signal` item's `metadata.issues` locates
the conflict at review 0, frame 2, source 0, `[14, 26)` with `field="ordinal"`,
`expected=2` and `supplied=1`. With `--fail-on block` the CLI emits JSON and exits 3.

The decision reader derives a candidate from each complete source in order,
without taking the caller's frame labels as input. It compares occurrences,
quotes, voice, reported speaker spans, operation, subject, polarity, version,
time, ordinal, immediacy and labels. Omitting a later correction can change
the decision, so a partial list of frames also fails the comparison.

- `sources` supplies distinct IDs, actor labels and text. Adjacent sources by the
  same actor share context. A preface such as 「次は上司の発言だ。」 can change the
  attribution of the next sentence. The kernel follows the actor of the last source.
- `source` is a zero-based index. `start` and `stop` are Unicode code-point offsets
  within that source, excluding `stop`. Copy the slice to `exact`. Whitespace at the
  edges and a final Japanese full stop may be trimmed if the offsets agree.
  A question mark, a negation and attribution remain significant.
- `subjects` selects the summary rows in `decisions`. With `subjects: []`,
  the summary is empty. The source comparison still covers all frames and
  `assessments` retains the detailed outcomes. Ordinals count judgments, including
  fresh holds, from one. `basis` counts frames from zero.
  Retired decisions retain their numbers. Distinguish occurrences and versions
  even when the remaining position on a subject is unchanged.
- The reader derives `target_kind="wording"` for explicit 文案 labels. Existing
  annotations may omit this field. A supplied kind must agree with the text.
  For direct changes and votes, retain a recognized use such as 表紙 in `label`.
  A label used to select a named alternative has a separate role.

## Coverage and uncertainty

The reader handles selected Japanese decision expressions with ASCII proposal
labels such as `p`, `q` and `plan-2`. It adapts the decision rules from
`semantic_guard_workflow/claim_scope/decision.py` at `3eb82ff`. The CLI accepts
inline Japanese via `--text`. Files and standard input take a JSON object. Use
one input form per call. See [MCP inputs and diagnostics](mcp-contract.md#running-audit_claims).

- `metadata.mode` is `extracted` for text and `annotated` for submitted reviews.
  `metadata.literal_reviews` lists review indices that also fit a separate,
  narrow check of direct votes, holds, withdrawals and corrections. In mixed
  histories, eligible changes still receive a local literal check. Other wording
  relies on the reader's rules. Neither path authenticates the speaker or proves that
  an interpretation is faithful to an external source.
- Ambiguous references such as 「どちらかの決定を撤回する。」 and unresolved wording
  such as 「やっぱり後のほうはナシで。」 require review. Inspect `metadata.issues`
  and `unknowns`. A `warn` can also mean Lean was unavailable. Check the
  `reason` for `ob.claim-scope.formal-check` before using a decision.
- Input limits are 1,200 code points per source, 8,192 across all sources,
  64 sources in total, 32 reviews and 128 frames or subjects per review.
  Empty text, mixed input shapes and excessive sizes are input errors.
- This check compares annotations to the supplied text. Keep the original
  source and its revision independently. An edit made to both a passage and its
  annotations can agree internally.

## Which work used the withdrawn claim?

Suppose the speaker defines 「開いてる」 as “open for business” and 「近い」 as
“five minutes from the station”. A draft guide uses the second definition.
The speaker then withdraws that definition.

[dependent-claims.json](../examples/dependent-claims.json) encodes this history
as `through_end` and an ordered `events` array. This is a separate input shape.
Event histories and the lower-level timeline format (`text`, `rows` and `edits`)
retain their own replay rules. The decision reader does not check their wording.
Keep the source passages alongside your interpretation when using these forms.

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
