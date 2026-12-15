---
name: semantic-implementation
description: Route non-trivial development work through the canonical requirement-relation and direction-binding audits or the explicitly selected workflow and governed-candidate interfaces. Preserve intent, engineering basis, uncertainty, provenance, authority ceilings, result-contract boundaries, and final human judgment. Use for design, implementation, migration, documentation, public contracts, and completion claims whose meaning could drift. Check which statements a correction affects and whether changes to a premise, source, or use alter a production decision. Do not label workflow results as canonical v1, adopt candidate governance, or claim unrestricted natural-language coverage.
---

# Semantic Implementation

Keep the original purpose visible: expose whether development requirements, plans, actions, realization methods, and evidence are justified by explicit engineering knowledge. Use the canonical runtime for the requirement-relation and independent direction-binding slices. The 1.2.0.dev0 development installation additionally exposes explicit workflow and governed-candidate interfaces; their outputs are not canonical v1 results.

Do not approve, reject, certify, accept risk, adopt policy, or make the final human decision.

## Explicit integration interfaces

For plan, diff, completion, convention, claim, production, or artifact-membership audits, select
`semantic-guard workflow COMMAND` or connect `semantic-guard-workflow-mcp`.
Keep the workflow result contract distinct from canonical v1. Select
`semantic-guard candidate COMMAND` or `semantic-guard-vnext-mcp` only to inspect
the unadopted governed candidate; its unresolved block and absent formal authority
are expected. Do not invoke external LLM jobs merely because a server is connected.
When an isolated reviewer is wanted, choose its agent per call: `--backend codex` (default)
or `--backend claude`, also available as `backend` on the MCP tools. `--backend command` runs
an operator-supplied template and is CLI-only. Every backend is validated against the same
schema, and the result records which `backend` answered. The CLI and the synchronous MCP
reviewer tools launch an external reviewer only with `--execute` / `execute=true`. The asynchronous `*_start_tool` MCP
tools have no such switch and start the reviewer as soon as they are called, so calling one
is consent to send the material to that agent.
See [the integration guide](../../docs/local-integration.md). Existing deployed
clients are not changed automatically.

## Public v1 surface

Prefer the MCP server when available:

- `audit_requirement_relations_tool`: audit one structured functional requirement.
- `audit_direction_binding_tool`: audit one bounded scalar or non-scalar direction-open expression under its independent v1 contract.
- `shadow_compare_legacy_tool`: compare v1 with an operator-pinned external 0.1.0 execution root.
- `semantic_guard_schema_tool`: retrieve one closed v1 schema.

Use the CLI fallback from the repository root:

```sh
uv run --locked semantic-guard audit-requirement --file requirement.txt
uv run --locked semantic-guard audit-direction-binding \
  --text '体重が重い順に並べたとき、Cの次に体重が重い人は誰か。' \
  --context '候補集合は現在の表だけを使う。' \
  --morphology sudachi
uv run --locked semantic-guard shadow-compare \
  --file requirement.txt \
  --legacy-root /absolute/operator-owned/legacy-root \
  --require-legacy
uv run --locked semantic-guard schema audit-result
```

Read [references/mcp-contract.md](references/mcp-contract.md) when invoking or changing the public surface. Read [references/audit-rubric.md](references/audit-rubric.md) when judging requirement quality, relation coverage, evidence, or claim boundaries.

## Route the work

1. State the target, purpose, stakeholder, desired state, non-goals, constraints, unknowns, and validation route before editing.
2. Separate a functional requirement from examples, notes, plans, implementation ideas, historical statements, and acceptance decisions.
3. Give the requirement auditor one bounded requirement record at a time. Do not feed an entire plan or release note and rename the output a plan audit.
4. Give the direction-binding auditor one bounded direction-open expression in `text` plus only its current auxiliary context. A context-only question cannot become the primary operation, and postposed context does not substitute for direct attachment. Do not merge its result into `audit-result/v0`.
5. Retrieve the current schema when producing or consuming durable JSON.
6. Preserve every `undetermined`, `indeterminate`, `partial`, `failed`, challenge, hold, and unresolved obligation. Never coerce absence into success.
7. Map audit material into a plan, implementation change, verification step, or human question outside the audit engine. Keep that mapping explicit.
8. Record commands, exact results, checks not run, residual risks, and pending human decisions before claiming completion.

## Use the analysis chain correctly

The requirement audit proceeds through structured fields and direct rules, unresolved-obligation reassessment, optional morphology signals, optional dependency candidates, and optional caller-supplied LLM candidates.

- Treat morphology as `signal_only`.
- Treat dependency and LLM results as `candidate_only`.
- Require source digest, spans, provider identity, resource version, requested and fulfilled capabilities, and coverage where the contract calls for them.
- Do not let analyzer agreement create support, apply a hold, release a hold, or decide acceptance.
- Use `analysis_mode="assurance"` by default.
- Use `conditional` only when deliberately evaluating the unresolved gate; it is not a proven safe shortcut for practical-domain recall.
- Use `shadow_all` for observation without granting analyzer decision authority.

When submitting LLM candidates, retrieve `llm-candidate-input`, bind the candidate bundle to the exact input digest and source spans, and treat it as untrusted candidate material. The audit core does not call a particular model API.

## Audit direction binding independently

Use `audit-direction-binding` or `audit_direction_binding_tool` only for the closed Japanese scalar and explicit non-scalar direction registries. Its primary question is whether a direction-open expression has exactly one effective direction-limiting expression directly attached to the same target and operation.

- Keep morphology at `signal_only`; a token, lemma, or part of speech never asserts the direction.
- Treat numeric projections as auxiliary `impact_evidence` only. They cannot change the primary rule, emitter, state, confidence, or workflow disposition.
- Read `primary_rule_evaluation.state` as `satisfied`, `gap`, `conflict`, `indeterminate`, `not_applicable`, or `invalid`.
- Read `indeterminate` with reason `successor_selection_outside_registry` as "a successor selection is present, but neither registry covers it". It is not a gap finding and not a pass; whether a direction is needed is for the requirement owner.
- Read `workflow_disposition.status` separately as `pass`, `warn`, or `block`.
- Treat an unconfigured, partial, failed, or invalid morphology execution as visible uncertainty, never as a direction finding or unconditional pass.
- Never choose the direction for the caller and never treat workflow pass as human acceptance.

The result validates against `semantic-guard-direction-binding-audit/v1`. It is an additive public contract, not a field or projection of the requirement-relation audit.

## Interpret the result

Keep these axes separate:

- outcome: `satisfied`, `refuted`, `undetermined`, `not_applicable`, `invalid`;
- finality: `provisional`, `terminal`, `invalid`;
- challenge: `none`, `open`, `conflict`;
- coverage: `complete`, `partial`, `not_evaluated`, `failed`;
- workflow disposition: `pass`, `warn`, `block`.

Treat `pass` only as “the selected versioned audit policy does not stop this workflow.” It is not correctness probability, field validation, security approval, human acceptance, policy adoption, or proof that an external AI action occurred.

## Select workflow audits for other lifecycle work

For plans, diffs, completion evidence, conventions, reviewer material, and other lifecycle phases:

1. Select the matching command under `semantic-guard workflow` or its separate MCP server.
2. Keep its workflow result and rule provenance distinct from canonical v1 results.
3. Use the archived 0.1.0 runtime only for an explicitly chosen historical comparison; it is not the current workflow implementation.
4. Mark any unsupported analysis as unverified and never present an old heuristic result as current truth or formal acceptance.

The publication-repaired archive lives at `legacy/semantic-guard-v0.1.0/` in the repository. Its runtime, schemas, and tests are unchanged by the publication repair, while its public prose is not the original byte snapshot; original 0.1.0 content is anchored by annotated tag `v0.1.0` and commit `e0a3dd39f17385b66f6361ade25eb44bed6e1ab3`. Running the archived runtime is an explicit compatibility action, not a transparent fallback. Repository preservation alone does not satisfy the trust-root requirements of v1 `shadow-compare`.

### Check the decision that depends on a statement

- [Trace a claim](references/claim-scope.md) when asked to inspect individual statements or when a change of speaker, wording, time, version, or withdrawal target could affect the work. Use `audit_claim_scope_tool` or `semantic-guard workflow audit-claim-scope`. Check the original words before deciding which claims and downstream uses to revisit.
- [Review a production decision](references/production.md) when a requirement becomes binding, a choice or premise changes, a claim is reused, or a handoff relies on uncertain evidence. Use `audit_production_tool` or `semantic-guard workflow audit-production` at that point even if the user did not name the tool. Compare the source, audience, and use. Follow up on possible shared errors and missing uses. For explicit conditions and dependent tasks, see [the worked example](references/production-conditions.md).

Skip these extra checks for ordinary conversation and edits that preserve meaning and use. A workflow hint to inspect the context leaves the evidence unchecked. Both checks leave human decisions and permission to act with their owners.

Lean is optional for the rest of the workflow, including production hints. To run claim review or structured production evaluation from source, install Lean 4.36.0 through elan in `ELAN_HOME` (default `~/.elan`). The checks do not install it. For repeated runs on Linux or macOS, optionally build the local native caches from the repository root in the environment that runs the workflow.

```sh
uv run --locked python -m semantic_guard_workflow.claim_scope.build
uv run --locked python -m semantic_guard_workflow.production.build
```

If the engine is unavailable, report the affected check as unverified. Do not use the archived runtime to fill the gap.

## Preserve decision ownership

Keep these decisions outside the audit engine:

- accepting, revising, deferring, or rejecting the work;
- accepting residual risk;
- adopting an engineering rule pack or lifecycle profile;
- authorizing external or irreversible action;
- switching an operational default;
- retiring a predecessor deployment.

Record an unresolved item with an owner, needed-for target, blocking state, next action, evidence reference, and resolution condition when it affects correctness or authority.

## Close the task

Before reporting completion:

- trace each material change to the purpose or requirement;
- verify affected schemas, CLI, MCP, packaging, migration, documentation, and archive boundaries;
- run the relevant tests and validators;
- distinguish current observations from dated historical evidence;
- state field validity, external authenticity, human adoption, and operational qualification as unestablished unless separately evidenced;
- leave final human acceptance pending until the human decides.
