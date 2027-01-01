---
name: semantic-implementation
description: Route non-trivial development work through Criterion Loom (semantic-guard) v3 via the unified semantic-guard-mcp server (8 tools) and semantic-guard CLI. Separate facts, observed tool/git evidence, formal Lean 4 checks, NLP signals, LLM candidates, self-reports, and final human acceptance. Use for specs, Japanese direction-binding disambiguation, plans, live git diffs, execution-receipt-backed completion claims, claim/origin impact tracing, repair cycles, and human acceptance packets.
---

# Semantic Implementation (v3)

Criterion Loom (`semantic-guard` v3) exposes **one unified contract** (`semantic-guard-audit/v2`), **one MCP server** (`semantic-guard-mcp`, 8 tools), **one CLI** (`semantic-guard`), and **one unified Lean 4 kernel** (`kernel/`, 287 theorems across `ClaimScope`, `WorkVocabulary`, `Chain`, `Production`, and `Epistemic`).

Its core rule is non-negotiable: **self-reports, LLM candidates, and NLP signals never prove observed execution or grant human acceptance.**

## Separate inputs before each audit

Split mixed messages by what each statement does. Keep the source and wording of each part.

- **Requirements.** Pass the request and all adopted constraints, including later clarifications, to `audit_plan.request` and `audit_change.intent`. Set `declared_scope` from the agreed paths. If a limit might be a quotation or an active instruction, record the uncertainty and resolve it before relying on the scope check.
- **Background.** Keep examples, prior decisions and environment notes in the task record. Use relevant facts for a separate `audit_spec(mode="understand")` check. Leave `audit_change.context` empty. Scope checks read it together with `intent`, even when the text has a heading like “Background”.
- **Work report.** Send what happened to `audit_completion.summary` and `evidence_text`. Keep execution receipts separate. Never append a report to the request or change inputs, even during repair.

See the [paired scope checks](references/mcp-contract.md#separating-inputs-by-role) for MCP and CLI usage.

## Core Workflow (MCP-First + CLI Execution Receipts)

Prefer `semantic-guard-mcp` (8 tools) during agent sessions, and capture real command executions via `semantic-guard exec`:

1. **Clarify specs and ambiguity** → `audit_spec`
   - `mode`: `explore`, `understand`, `requirement`, `document`, `decision_state`, `conventions`, `artifact_membership`, `requirement_relations`, or `direction_binding`.
   - Use `mode="direction_binding"` with `morphology="sudachi"` for Japanese scalar/non-scalar direction ambiguity. Invisible characters (BOM/ZWSP) are normalized before tokenization while spans map back to original coordinates.
2. **Audit the implementation plan** → `audit_plan`
   - Verify scope, non-goals, risk/rollback, verification plan, and completion evidence before editing code.
3. **Audit the real diff** → `audit_change`
   - Pass `repo_root` (bounded to server cwd or `SEMANTIC_GUARD_WORKDIR_ROOTS`) and `declared_scope` to inspect live `git diff` (`observed_git`), detect test deletions/skips/assertion stripping, and catch out-of-scope edits.
4. **Capture real execution receipts & audit completion**
   - Run verification commands through the CLI wrapper:
     ```sh
     uv run semantic-guard exec --out receipt.json -- pytest
     ```
   - Pass the sealed receipt JSON to `audit_completion(summary=..., receipts=[receipt], expected_git_head_sha=..., require_receipt=True)`.
   - Without verified `observed_tool` receipts, `ob.completion.observed-execution` stays `unproved` (or `refuted` / `block` when `require_receipt=True` / `--require-receipt`). Failed or stale-commit receipts block completion.
5. **Trace claims, shared origins, and invalidation** → `audit_claims`
   - `kind`: `claim_scope`, `production`, or `invalidation`.
   - For a Japanese decision, use `kind="claim_scope"` with `payload={"text":"提案pを採る。"}`. For an annotated `reviews` object, check the whole source against the frames. Inspect `ev.nlp.decision-source` for uncertain readings and mismatches. A mismatch blocks replay. Never use a suggested reading as proof of the original intent.
   - In the Lean result, read `reviews[].assessments` by target, edition and purpose. Check `reasons` and `basis` before acting on a null sign. Distinguish an explicit hold from an unresolved reference. If the history continues beyond the supplied text, set `through_end=false` on the text input or each incomplete review.
   - For structured inputs start with the [claim history](references/claim-scope.md), [source and usage](references/production.md) or [condition](references/production-conditions.md) examples. For these checks, read `metadata.kernel_output` in the `formal_lean` evidence item even on `pass`. See [input and failure examples](references/mcp-contract.md#running-audit_claims).
   - Runs on the unified Lean 4 kernel (`formal_lean`). If Lean 4.36.0 is unavailable, `claim_scope` and `production` fail closed (`unproved` / `warn`), and `invalidation` uses a transparent Python BFS mirror while leaving `ob.invalidation.formal-proof` as `unproved`.
   - For explicit Boolean requirements and specifications, use the optional Python helper `semantic_guard.advisory.compare_conditions(fields=..., request=..., spec=...)` in the installed v3 environment. Recheck both `weak-spec` and `lost-at-spec` against the current text and real inputs. Keep missing conditions and `Hold` unresolved. These comparisons leave the v2 audit and acceptance unchanged.
6. **Verify repairs and downstream freshness** → `audit_repair_and_trace`
   - `mode="repair"`: compares sealed `before_envelope` and `after_envelope`. Dropping an obligation (`omitted`) or regressing a satisfied one blocks the cycle.
   - `mode="trace"`: propagates reverse-dependency invalidation across lifecycle stages and blocks stale downstream stages.
7. **Run isolated LLM review when needed** → `independent_review`
   - `backend`: `codex` or `claude` only (`command` is rejected from MCP).
   - Use `action="plan"` to inspect the prompt locally. Only send approved content. Supply `execute=true` explicitly for `action="start"` or `action="run"`. Without it, `start` returns `state="input_error"` without a job, while `run` previews the request.
   - For background jobs, retrieve `review_result.review` using `action="status"` with the returned `job_id` on the same server. Check `done`, `valid` and `review_received`. Every result has `authority="candidate_only"`. See the [review example](references/mcp-contract.md#independent-review).
8. **Prepare human handoff** → `acceptance_packet`
   - `action="build"` aggregates sealed envelopes, execution receipts, open findings, unknowns, and required human decisions with `final_human_decision.status="pending"`.
   - `action="validate"` verifies schema, `packet_digest`, and decision completeness.
   - `action="schema"` returns any closed v2 schema (`audit-envelope`, `execution-receipt`, `acceptance-packet`).

## Evidence Trust Tiers

| Tier | Meaning | Can satisfy `observed_*` / `formal_lean`? |
| --- | --- | --- |
| `observed_tool` | Verified `execution-receipt/v2` from `semantic-guard exec` | Yes (`observed_tool` only) |
| `observed_git` | Live `git diff` collected directly from a repo | Yes (`observed_git` only) |
| `formal_lean` | Result computed by the pinned Lean 4.36.0 kernel | Yes (`formal_lean` only) |
| `structured_doc` | Caller-supplied structured document / diff text | No |
| `nlp_signal` | Morphology signal (`signal_only`) | No |
| `llm_candidate` | Dependency or isolated LLM output (`candidate_only`) | No |
| `self_report` | Prose completion summary or assertion | No |

## Non-Negotiable Boundaries

- Never set `acceptance.status` to anything other than `pending` from an automated run.
- Never treat `disposition="pass"` as correctness proof, security approval, or human acceptance.
- Never drop failing obligations or reuse receipts from an older git commit.
- Read [references/mcp-contract.md](references/mcp-contract.md) when calling or changing the MCP surface.
