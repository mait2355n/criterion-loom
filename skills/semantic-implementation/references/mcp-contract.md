# MCP Contract — `semantic-guard-mcp` (v2)

Single stdio MCP server exposing **exactly 8 tools**. All audit tools return sealed `semantic-guard-audit/v2` envelopes whose `envelope_digest` is verified and whose `acceptance.status` is always `"pending"`.

## Client Registration

### Claude Code / Generic MCP JSON

```json
{
  "mcpServers": {
    "semantic-guard": {
      "command": "uv",
      "args": ["run", "--locked", "semantic-guard-mcp"],
      "cwd": "/absolute/path/to/criterion-loom"
    }
  }
}
```

### Codex (`~/.codex/config.toml` or `<project>/.codex/config.toml`)

```toml
[mcp_servers.semantic_guard]
command = "uv"
args = ["--directory", "/absolute/path/to/criterion-loom", "run", "--locked", "semantic-guard-mcp"]
required = false

# Optional: allow audit_change repo_root and independent_review working_directory
# outside the MCP server's own working directory.
[mcp_servers.semantic_guard.env]
SEMANTIC_GUARD_WORKDIR_ROOTS = "/absolute/path/to/your-project"
```

On Windows, prefer the full path to `uv.exe` when the Codex desktop runtime does not inherit the user's shell `PATH`. Copy `skills/semantic-implementation/` into `~/.codex/skills/semantic-implementation/` (global) or `<project>/.agents/skills/semantic-implementation/` (workspace).

## Tool Inventory (8 Tools)

| Tool | Purpose | Key Security / Epistemic Rules |
| --- | --- | --- |
| `audit_spec` | Exploration, target understanding, requirement/document checks, decision state, conventions, artifact membership, requirement relations, Japanese `direction_binding` | `morphology` is `nlp_signal` (`signal_only`); `dependency` and `llm_candidate_bundle` are `llm_candidate` (`candidate_only`) |
| `audit_plan` | Scope, non-goals, risk/rollback, verification plan, completion evidence | Returns `warn`/`block` on missing obligations |
| `audit_change` | Live `git diff` (`observed_git`) or supplied diff (`structured_doc`) + test-weakening + declared scope checks | `repo_root` is restricted to server cwd or `SEMANTIC_GUARD_WORKDIR_ROOTS` (symlink-safe) |
| `audit_completion` | Completion claims checked against verified `execution-receipt/v2` records | `summary` is always `self_report` and never satisfies `ob.completion.observed-execution`; tampered or stale-commit receipts fail closed |
| `audit_claims` | `claim_scope`, `production`, and `invalidation` via the unified Lean 4 kernel | Fail-closed (`unproved`/`warn`) when Lean 4.36.0 is unavailable; `invalidation` uses an explicit Python BFS mirror with `formal-proof=unproved` |
| `audit_repair_and_trace` | Before/after repair cycle (`mode="repair"`) or lifecycle invalidation trace (`mode="trace"`) | Omitted or regressed obligations block repair; stale downstream stages block trace |
| `independent_review` | Isolated LLM reviewer (`action`: `plan`/`run`/`if_needed`/`start`/`status`) | Only `codex` and `claude` allowed (`command` rejected); [preview with `plan` before execution](#independent-review), always `authority="candidate_only"`; workdir restricted to `SEMANTIC_GUARD_WORKDIR_ROOTS` |
| `acceptance_packet` | Build/validate `semantic-guard-acceptance-packet/v2` or retrieve closed v2 JSON schemas | `build` always leaves `final_human_decision.status="pending"`; `validate` enforces digest and actor/time/rationale when decided |

## Separating inputs by role

Suppose the request is to fix a list's sort order. An old guide limited a
different task to documentation. The implementer later reports using a browser
only for UI tests. Neither statement limits which files may change today.

Keep the old guide in the background record with its source. Use relevant facts
in a separate `audit_spec(mode="understand")` call. Do not forward the whole conversation
to `context` on every call. In particular, `audit_change` checks scope against
the **combined** `intent` and `context`. Adding a heading or quoting a sentence
does not isolate it from that check.

Use these MCP arguments for `audit_change` in a checkout where the change
touches `src/listing.py`. Set `repo_root` to the actual allowed checkout and
use the agreed paths for `declared_scope`.

```json
{
  "repo_root": "/absolute/path/to/checkout",
  "intent": "一覧の並び順を修正する。",
  "declared_scope": ["src/listing.py", "tests/test_listing.py"]
}
```

Send the work report separately to `audit_completion`. Add the sealed
`receipts` and the checkout's `expected_git_head_sha` for a real run.
The example deliberately lacks receipts, so observed execution must block.

```json
{
  "summary": "一覧の並び順を修正した。",
  "evidence_text": "画面試験だけに既存のブラウザーを使った。",
  "require_receipt": true
}
```

On the CLI use `change --intent` with a `--scope` per path and omit
`--context`. Use `completion --text` for the summary, `--evidence-text` for
details, `--receipt` for each execution record, `--expected-sha` for the
verified commit and `--require-receipt` to require evidence. Both prose
fields remain `self_report`.

To check the distinction, hold the diff and paths fixed. The report above
must leave the change findings unchanged. If the requester actually adds
`試験だけを変更する。` (“change only tests”), include that sentence in
`intent`, even if it arrived as a follow-up note. The same source edit should
now trigger `diff.traceability.intent_scope_conflict`. Keep other findings
visible and preserve both runs when correcting a misrouted input.

## Independent review

Call `independent_review` with these arguments to preview a plan review. The same input works with either supported backend, `codex` or `claude`.

```json
{
  "action": "plan",
  "backend": "codex",
  "payload": {
    "phase": "audit_plan",
    "candidate": "Implement saving and check what happens if saving fails."
  }
}
```

Read `prompt` and `command`. A preview returns `executed=false`, `execution_status="dry_run"` and `valid=false` because there is no reply yet. Treat the prompt as potentially sensitive. Only send it to a configured backend once sharing the contents is permitted.

- To wait for the reply in the same call, set `action="run"` and `execute=true` on the request. Check `valid` before reading `review`. With `execute=false`, `run` only previews the request.
- Use `action="plan"` for a preview. On older versions, `start` could launch a job even with `execute=false`.
- For background execution, set `action="start"` and `execute=true` on the same request. Use a JSON boolean. Clients that used to omit `execute` must add it for approved requests. If omitted or false, the server returns `state="input_error"` and `job_id=null` before starting a job. Otherwise keep the returned `job_id` or check `errors` if no job was admitted.
- Call `independent_review` again on the **same server process** with the following arguments. Substitute the returned ID. Job state is kept in memory.

```json
{"action":"status","job_id":"<returned job_id>","include_result":true}
```

While `running=true`, check again later. Once `done=true`, read `review_result.review` only if `review_received` and `valid` are both true. Otherwise inspect `state`, `response_state` and `errors`. A missing job after a restart does not establish whether a previous request was sent. All results have `authority="candidate_only"`.

## Running `audit_claims`

Pick a `kind` and pass a JSON object as `payload`. For a Japanese decision, use
`{"kind":"claim_scope","payload":{"text":"提案pを採る。"}}`. You can also pass
the parsed object from a linked example as `payload`.
The files travel with the skill in `examples/`. The CLI examples in the guides
assume a repository checkout.

| `kind` | Input | Where to read the answer |
| --- | --- | --- |
| `claim_scope` | Japanese decisions as `{"text":"…"}`, [votes and a withdrawal](../examples/withdrawal.json) or [dependent claims](../examples/dependent-claims.json) | [Decision history, changes and affected claims](claim-scope.md) |
| `production` | [Survey wording](../examples/survey.json), [shared tally](../examples/shared-origin.json) or [notice](../examples/notice.json) | [Changed axes, sources and uses](production.md) or [condition checks](production-conditions.md) |
| `invalidation` | An edge list and starting IDs, as below | `governance.invalidated_targets` |

For example, these are the complete MCP arguments for `audit_claims`.

```json
{
  "kind": "invalidation",
  "payload": {"edges": [["spec", "plan"], ["plan", "diff"]], "changed": ["spec"]}
}
```

The equivalent CLI call takes just the inner object as JSON.

```sh
uv run --locked semantic-guard claims --kind invalidation --text '{"edges":[["spec","plan"],["plan","diff"]],"changed":["spec"]}'
```

The result includes `spec`, `plan` and `diff`. Inspect `ob.invalidation.formal-proof`
in `obligations`. The Python fallback can list all three while that obligation is
`unproved`.

### Checking the result

1. For file input, use `--file path.json`. For standard input, omit both `--text`
   and `--file`. In this version `--file -` looks for a file named `-`.
   Files and stdin take one JSON object. Only `claim_scope --text` also accepts
   inline Japanese decisions. JSON objects, arrays and quoted JSON strings use
   strict JSON processing. A malformed object exits `2`.
2. For a Japanese decision or annotated `reviews`, examine `ev.nlp.decision-source`.
   An annotation mismatch blocks the affected submission before replay. A
   `source_check_withheld` reason explains the missing Lean result. For a
   completed `claim_scope` or `production` replay, find `tier="formal_lean"` in `evidence`
   and read that item's `metadata.kernel_output`. A `warn` with formal evidence
   can be the expected result of a check, as in the shared tally example.
3. For `production`, the CLI returns exit code `2` and MCP reports an input
   error for malformed fields before calling Lean. Follow the path in the
   diagnostic, for example `production.parents[0]`. For `production` and
   `claim_scope`, an unavailable kernel gives `formal_kernel_unavailable`.
   An execution failure gives `kernel_execution_failed`. Both leave the
   formal check `unproved`. Check the installed Lean 4.36.0 toolchain and
   try a supplied example. An incomplete production response also counts as
   an execution failure.
4. Check `disposition` and the detailed result even on exit `0`. The default
   `--fail-on never` leaves the exit status at zero for a returned warning.
   Human acceptance stays pending.

## Closed v2 Schemas

- `audit-envelope` → `semantic-guard-audit/v2`
- `execution-receipt` → `semantic-guard-execution-receipt/v2`
- `acceptance-packet` → `semantic-guard-acceptance-packet/v2`

## Exit Codes (Unified CLI `semantic-guard`)

- `0`: transport/verification OK (or audit below `--fail-on` threshold)
- `1`: runtime/verification failure (e.g., `verify` failed or `kernel-build` unavailable)
- `2`: invalid CLI usage, bad JSON, tampered receipt, or epistemic invariant error (no traceback)
- `3`: audit JSON emitted cleanly, and `disposition` met `--fail-on` (`warn` or `block`)
