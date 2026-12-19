# Trace a correction or withdrawal

Use the workflow check to find the statement that changed and work that relied on it.
Keep a definition, a report about the world, a question, a proposal, a decision, and
permission to act separate. Withdrawing a statement leaves its opposite undecided.

## Start with the words

Run from the repository root with the [local Lean prerequisite](../SKILL.md).
On `semantic-guard-mcp`, call `audit_claims` with `kind="claim_scope"` and a single
`payload` object such as `{"text":"提案pを採る。提案qを採る。二つ目の決定を撤回する。"}`.

```sh
uv run --locked semantic-guard claims --kind claim_scope \
  --text '提案pを採る。提案qを採る。二つ目の決定を撤回する。'
uv run --locked semantic-guard claims --kind claim_scope \
  --text '「開いてる」は営業中の意味。「近い」は駅から五分のこと。二つ目の説明を撤回する。'
```

In the first example, `decision_review.decisions` retains support for `p` and gives
`q` a null sign. Look up the original and latest frames in `decision_review.slots`.
The withdrawal appears in the history of `q`. Inspect each frame's `voice`, reported
speaker (`actor`), zero-based `basis` references and source slice `[start, stop)` before
attributing a decision. A quotation or an acknowledgment alone cannot establish adoption.
The free-text label `speaker` is local to this input.

In the second example, the remaining candidate for 「開いてる」 means “open for business”.
The opening hours remain unknown. Read each candidate's `use`, `sign` and exact span.
Check `rows` for the occurrence and the clause that explains it, `edits` for changes,
and `timeline` for consistency. Keep the numbering of explanations separate from
that of decisions. Check `issues` and `unassessed` before relying on a reading.

Free text is limited to 1,200 characters. The rules cover selected Japanese expressions
for proposal decisions and four senses of 「開いてる」 (business, accepting requests,
physical opening and vacancy). Expect `mode=reading`, `coverage=partial` and
`answer=null`. For questions, use `review_questions` and `requirements_by_reading`
to check the target, time and relevant context. Empty candidates leave the issue open.

## Trace dependent claims

Save this synthetic input as `claims.json` and run
`uv run --locked semantic-guard claims --kind claim_scope --file claims.json`.
Use `--file -` for standard input. For MCP, pass the object itself as `payload`.

```json
{
  "schema_version": "claim-scope/v1",
  "through_end": true,
  "sources": [
    {"id": "s_open", "actor": "user", "text": "「開いてる」は営業中の意味。"},
    {"id": "s_near", "actor": "user", "text": "「近い」は駅から五分のこと。"},
    {"id": "s_guide", "actor": "ai", "text": "駅から五分と案内する案。"},
    {"id": "s_fix", "actor": "user", "text": "二つ目の説明を撤回する。"}
  ],
  "events": [
    {
      "id": "open", "source": "s_open", "span": [0, 14], "quote": "「開いてる」は営業中の意味。",
      "act": "assert", "value": "business", "origin": "user", "writer": "user", "binding": "explicit",
      "key": {"kind": "meaning", "subject": "open", "slot": "sense", "scope": "q1", "time": "t1", "version": 1}
    },
    {
      "id": "near", "source": "s_near", "span": [0, 14], "quote": "「近い」は駅から五分のこと。",
      "act": "assert", "value": "five_minutes", "origin": "user", "writer": "user", "binding": "explicit",
      "key": {"kind": "meaning", "subject": "near", "slot": "sense", "scope": "q1", "time": "t1", "version": 1}
    },
    {
      "id": "guide", "source": "s_guide", "span": [0, 12], "quote": "駅から五分と案内する案。",
      "act": "infer", "value": "5min", "origin": "ai", "writer": "ai", "binding": "explicit",
      "key": {"kind": "conclusion", "subject": "map", "slot": "route", "scope": "q1", "time": "t1", "version": 1},
      "depends": ["near"]
    },
    {
      "id": "fix", "source": "s_fix", "span": [0, 12], "quote": "二つ目の説明を撤回する。",
      "act": "withdraw", "origin": "user", "writer": "user", "binding": "explicit",
      "key": {"kind": "meaning", "subject": "near", "slot": "sense", "scope": "q1", "time": "t1", "version": 1},
      "target": {"ordinal": 2}
    }
  ]
}
```

Expect `mode=structured`. In `changes`, `fix` selects `near`. In `claims`, `open` remains
`active`, `near` becomes `withdrawn`, and `guide` becomes `affected`. Recheck the
five-minute walking estimate wherever it was used. Look for unrecorded uses too.

### Adapt the example

- Order 1–64 sources by occurrence, splitting at speaker changes. Limit each text to
  2,048 characters. Order 1–96 events by source and position. For each claim, copy
  the exact `quote` at its zero-based, end-exclusive Unicode code point `span`.
  Use distinct IDs within each list, matching `[A-Za-z][A-Za-z0-9_.-]{0,63}`.
- Distinguish the speaker (`actor`), originator (`origin`), drafter (`writer`) and
  optional interpreter (`interpreted_by`). Use `user`, `ai`, `external` or `unknown`.
  If the link to the subject is inferred, preserve that uncertainty with
  `binding=tentative` or `unknown`. For a separate mapping, supply `link` with
  `source`, `span`, `quote`, `by` and `basis` (`stated`, `inferred` or `assumed`).
- Match all six key fields, including the applicable time and positive integer version.
  Choose `kind` from `meaning`, `report`, `request`, `proposal`, `decision`, `conclusion`.
  Choose `act` from `assert`, `quote`, `ask`, `propose`, `infer`, `withdraw`, `replace`.
  Read each `value` together with its `sign` (`support` or `exclude`). Declare
  `multiplicity` as `single` or `multiple` only if established. The default is `unknown`.
- Use `depends` for earlier claim IDs actually used. A `needs` entry specifies a full
  `key`, `value` and `sign` to match against prior claims. Check `unmet` for gaps.
  An inference requires dependencies or needs.
- Only withdrawals and replacements take a `target`. Select by `id`, by `ordinal`
  (one-based within the same kind and scope), by `{"key":true}`, or list uncertain
  IDs in `possible`. Even a single possible target remains unconfirmed.
  Count past entries without renumbering after withdrawal.
  Exclude questions, quotations and replacements from ordinal numbering.
  Omit value, sign, dependencies and needs on withdrawals. A replacement also
  creates a successor, which counts toward the 96-entry limit.

## Review unresolved evidence

Inspect `claims[].state`, `reasons`, `issues` and the cited passages even if an individual
explanation looks convincing. If a number and a subject disagree, preserve both
references and check the mapping first. For a `mismatch`, examine `held` and seek
correction with both passages. Keep only dependent decisions on hold. A supported
clarification by the same speaker can name the earlier operation in `clarifies` and
the corrected claim in `target.id`. The direct check requires explicit wording such
as 「先の w の撤回先を訂正する。東の受付の named を撤回する。」, where `w` is the
earlier operation and `named` a claim it held. Never rewrite evidence to fit the
pattern. Preserve the earlier evidence and trace `resolved_by`.

Set `through_end=false` when the history may stop early. Keep earlier proposals apart
from current alternatives (“以前の案・現状未確認”). A mismatch with a separately kept
`witness.input_sha256` also leaves the current state unconfirmed. The structured
`control_sha256` covers selected trace fields. Neither hash authenticates speakers,
establishes complete history, or validates the interpretation of natural language.
Lean checks supplied positions, references and transitions within the model.

The CLI accepts up to 64 KiB of UTF-8 JSON and returns a sealed `semantic-guard-audit/v2`
envelope on stdout containing the `claim_scope` kernel output. Without Lean 4.36.0 it
fails closed (`unproved` / `disposition="warn"`). Invalid arguments or malformed JSON
exit `2`, runtime failures exit `1`, and `--fail-on warn|block` exits `3` after emitting
JSON when the threshold is met. The audit always keeps `acceptance.status="pending"`
and writes no decision record.
