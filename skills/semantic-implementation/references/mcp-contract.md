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
| `independent_review` | Isolated LLM reviewer (`action`: `plan`/`run`/`if_needed`/`start`/`status`) | Only `codex` and `claude` allowed (`command` rejected); `execute=False` default; always `authority="candidate_only"`; workdir restricted to `SEMANTIC_GUARD_WORKDIR_ROOTS` |
| `acceptance_packet` | Build/validate `semantic-guard-acceptance-packet/v2` or retrieve closed v2 JSON schemas | `build` always leaves `final_human_decision.status="pending"`; `validate` enforces digest and actor/time/rationale when decided |

## Closed v2 Schemas

- `audit-envelope` → `semantic-guard-audit/v2`
- `execution-receipt` → `semantic-guard-execution-receipt/v2`
- `acceptance-packet` → `semantic-guard-acceptance-packet/v2`

## Exit Codes (Unified CLI `semantic-guard`)

- `0`: transport/verification OK (or audit below `--fail-on` threshold)
- `1`: runtime/verification failure (e.g., `verify` failed or `kernel-build` unavailable)
- `2`: invalid CLI usage, bad JSON, tampered receipt, or epistemic invariant error (no traceback)
- `3`: audit JSON emitted cleanly, and `disposition` met `--fail-on` (`warn` or `block`)
