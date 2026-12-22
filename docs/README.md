# Criterion Loom documentation

[日本語](README.ja.md) · [Project overview](../README.md)

This page routes readers by task. It deliberately separates current reference,
operating guidance, design candidates, dated evidence, and history: proximity in
the repository is not authority. Links to Japanese-language detail are marked
`Japanese`; this English map retains the corresponding role and claim boundary.

[Compare conditions and assess evidence in Python](advisory-evidence.md) (English and Japanese)

## Choose by task

| If you want to… | Start with | Then read |
| --- | --- | --- |
| Understand the project in a few minutes | [Project overview](../README.md) | [Current public surface](../PUBLIC-SNAPSHOT.md) |
| Try a command | [Quick start](../README.md#quick-start) | [Using the CLI and MCP](getting-started.md) |
| Review an earlier v1 requirement record | [Requirement example](operations.md#要求関係入力契約) (Japanese) | [Analysis flow](operations.md#解析の流れ) (Japanese) and [CLI/result states](operations.md#終了コードと監査状態) (Japanese) |
| Integrate an agent through MCP or the companion skill | [Client registration](../skills/semantic-implementation/references/mcp-contract.md#client-registration) | [MCP inputs and outputs](../skills/semantic-implementation/references/mcp-contract.md#running-audit_claims) and [per-agent setup](local-integration.md) (Japanese) |
| Trace a correction or check the use of a claim | [Claim scope](../skills/semantic-implementation/references/claim-scope.md) | [Production review](../skills/semantic-implementation/references/production.md) and [working with explicit conditions](../skills/semantic-implementation/references/production-conditions.md) |
| Request a separate review | [Preview the input](getting-started.md#preview-a-review) | [Start a review and retrieve its result](../skills/semantic-implementation/references/mcp-contract.md#independent-review) |
| Check how reliably workflow rules are applied | [External regression suite](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom) | [Rule catalog tests](https://github.com/mait2355n/repository-tests/blob/main/criterion-loom/workflow_tests/test_rule_catalog_consistency.py) |
| Interpret a direction or ordering question | [Japanese input](getting-started.md#japanese-input) | [Unresolved passages and offsets](local-integration.md#方向の判定を保留した場合) (Japanese) |
| Check what earlier versions implemented and tested | [Implementation status](implementation-status.md) (Japanese) | [Evidence and audit records](#evidence-and-audit-records) |
| Contribute or report a problem | [Contributing](../CONTRIBUTING.md) | [Support](../SUPPORT.md) or [Security](../SECURITY.md) |
| Understand the 0.1.0 break | [Migration guide](migration-v0.1.0-to-v1.0.0.md) | [Canonical promotion decision](canonical-promotion-decision.md) |

## Current reference

- [Install and try a command](../README.md#install) or [connect an MCP client](getting-started.md#connect-an-mcp-client).
- [Public interface](../PUBLIC-SNAPSHOT.md) and [v2 schemas](../schemas/v2/) describe Criterion Loom 3.0.0.
- [Japanese guide](local-integration.md) covers decisions, source positions and worked examples.
- [Pinned vocabulary](../work-vocabulary.lock.json) records the exact subset of [Work Vocabulary](https://github.com/mait2355n/work-vocabulary) included in the product.
- [Origin requirement](prototypes/origin-requirement.md) and [constitution](../constitution/semantic-guard-constitution.yaml) define the project purpose and authority boundary.

The [implementation record](implementation-status.md), [operations guide](operations.md) and [direction-binding reference](direction-binding-audit.md) cover earlier versions. Use the guides above for current commands.

## Earlier contracts and assurance design

The following documents describe implemented internal sidecars, candidate
profiles, or design constraints. Unless a document explicitly says otherwise,
their presence does not create a canonical public CLI/MCP workflow or human
adoption.

| Area | Status at the time of the document | Document |
| --- | --- | --- |
| Action evidence and bounded assurance | Implemented internal sidecar; no public workflow | [Action evidence and assurance profile](action-evidence-and-assurance-profile.md) (Japanese) |
| Lifecycle scope | Candidate; pending human adoption | [Lifecycle profile registry](lifecycle-profile-registry.md) (Japanese) |
| Trace and composition | Implemented internal prototype; no public workflow | [Lifecycle trace and composition](lifecycle-trace-and-composition.md) (Japanese) |
| State validity over change | Implemented internal opt-in contract; no public workflow | [State assessment and requalification](state-assessment-and-requalification.md) (Japanese) |
| Repair and responsibility | Implemented internal opt-in contract; practical effect untested | [Repair loop and responsibility material](repair-loop-and-responsibility-material.md) (Japanese) |
| Field evaluation design | Earlier evaluation design, removed in v2 | [Field evaluation and ablation](field-evaluation-and-ablation.md) (Japanese) |
| Prospective field-sample intake | Earlier intake API, removed in v2. The policy remains a draft. | [Intake gate](field-sample-intake.md) and [evaluation policy draft](field-evaluation-policy-draft-2026-08-28.md) (Japanese) |
| Outcome evaluation | Implemented evaluation contract; no real participants or outcomes | [Operational outcome evaluation](operational-outcome-evaluation.md) (Japanese) |
| Qualification and transition | Implemented internal contract; no operational qualification or cutover | [Operational qualification and transition](operational-qualification-and-transition.md) (Japanese) |
| Secure-operation boundary | Implemented internal-consistency audit; no security conclusion | [Secure-operation boundary](secure-operation-boundary.md) |
| Engineering-knowledge governance | Candidate; runtime authority `none` | [Engineering rule-pack governance](engineering-rule-pack-governance.md) (Japanese) |

## Evidence and audit records

Dated records support only their named subject, source digest or commit,
environment, and observation time. They are not silently refreshed when the
current tree changes.

| Record | Reading role |
| --- | --- |
| [Public-document audit, 2026-08-27](audits/public-document-audit-2026-08-27.md) (Japanese) | Pre-integration record for value-first structure, Japanese wording, local links, contract boundaries, and local verification |
| [Direction-binding integration, 2026-08-23](audits/direction-binding-integration-2026-08-23.md) (Japanese) | Dated 1.1.0 source, package, registered-case, and GitHub integration evidence |
| [Repository unification, 2026-08-24](repository-unification-2026-08-24.md) | Pre-transfer repository identity and redirect boundary |
| [Post-transfer observation, 2026-08-24](audits/repository-transfer-observation-2026-08-24.md) | Separate observation after the repository transfer |
| [v1.0.0 canonicalization audit, 2026-07-17](audits/canonicalization-audit-v1.0.0-2026-07-17.md) | Evidence for the 1.0.0 promotion subject, not an automatic 1.1.0 claim |
| [v1.0.0 public snapshot, 2026-07-17](audits/public-snapshot-v1.0.0-2026-07-17.md) | Frozen historical public-surface description |
| [Full prototype evaluation, 2026-07-11](audits/semantic-guard-full-evaluation-2026-07-11.md) (Japanese) | Publication-sanitized historical evaluation; not current runtime evidence |
| [Impact and execution order, 2026-07-16](impact-and-execution-order-2026-07-16.md) | Historical candidate-stage prioritization |

For the verification items it declares, the structured state authority is
[`validation/verification-source.json`](https://github.com/mait2355n/repository-tests/blob/c2c3db7589007522e728b22ebb7494de073154ee/criterion-loom/history/v1/validation/verification-source.json),
not a convenient summary of a dated report. Its `active_draft` scope does not
absorb every later observation or make dated 1.1.0 evidence current.

## Prototypes and history

- [Origin requirement](prototypes/origin-requirement.md) (Japanese) is the one path
  exception: its OR-01 through OR-03 statements remain the current purpose
  authority. That status does not promote every prototype beside it.
- [Canonical promotion decision, 2026-07-17](canonical-promotion-decision.md)
  records why 1.0.0 became canonical and what that historical decision did not
  prove. It is not the current command inventory.
- [Requirement-relation audit charter, 2026-07-12](prototypes/requirement-relation-audit-charter-2026-07-12.md)
  records the candidate-stage design that preceded the canonical v1 slice.
- [Proof-obligation assurance graph charter, 2026-07-16](prototypes/proof-obligation-assurance-graph-charter-2026-07-16.md)
  is candidate material, not an adopted public workflow.
- [Verification-register completeness charter, 2026-07-16](prototypes/verification-register-completeness-charter-2026-07-16.md)
  is candidate material, not an adopted public workflow.
- [Migration from 0.1.0 to 1.0.0](migration-v0.1.0-to-v1.0.0.md) explains the
  contract replacement, explicit legacy route, and non-alias boundary.
- [`migration/migration-map.md`](https://github.com/mait2355n/criterion-loom/blob/3eb82ff54ac0015706d13cbfd722a10bfe8a0ffb/migration/migration-map.md) classifies
  retained, replaced, archived, and deferred material.
- [`legacy/semantic-guard-v0.1.0/`](https://github.com/mait2355n/criterion-loom/tree/3eb82ff54ac0015706d13cbfd722a10bfe8a0ffb/legacy/semantic-guard-v0.1.0/) is a
  publication-repaired archive. Its manifest points to the original Git bytes.

Historical GitHub URLs are not rewritten as though an earlier event occurred
under a later owner label. Use the repository-unification records for the
repository-ID mapping and redirect boundary.

## Status and identity notation

The status below is a reading role for a placement, not entity identity. For
the compact references in this table, the UUID on the right of `・` is the
identity authority. Other contracts may use another stable `entity_id`; compare
that right-hand identifier under its defining contract, never the label, path,
role, or content digest alone.

| Status | Placement or lineage | Reading rule |
| --- | --- | --- |
| `current` | `canonical current・11c55966-ff12-50b9-b069-7bec6ed37cc4`; the repository overview and public interface | Describes the current canonical repository boundary. A current document is not by itself field-validity or human-acceptance evidence. |
| `reference` | `direction-binding public slice・245dad95-accf-581c-8b0a-ae1c1f557de4`; `direction-binding-audit.md` and the undated contract/design guides | Explains intended meaning and constraints. Machine schemas and verified behavior outrank explanatory prose. |
| `evidence` | Date- and subject-bound records in `docs/audits/` and the external v1 archive | Supports only the recorded subject, source digest, environment, and observation time. It does not automatically describe the current tree. |
| `archive` | `publication-repaired legacy archive・3fd59352-b0d9-58f6-8279-9309c8960631`; predecessor and superseded historical material | Preserved for history or explicit comparison. The historical Git anchor retains the original bytes; the readable archive includes disclosed publication repairs. It is never a transparent current fallback or truth oracle. |
| `experimental` | `candidate_ref: local vnext candidate・32646741-8cec-5fe3-b9f3-2971a8a787f0`; prototype charters under `docs/prototypes/` except `origin-requirement.md` | Candidate material only. Do not infer adoption, migration, or canonical authority. |
| `local-only` | `derived_from: local feature source snapshot・2b62dfa0-6d90-5c31-ae2d-34ec55c94895`; see the direction-binding source map | Exists outside the canonical repository boundary. Only explicitly selected, digest-bound sources may be integrated; no whole-root copy is authorized. |

`canonical current・11c55966-ff12-50b9-b069-7bec6ed37cc4` identifies the logical
project's current canonical state in this map. It is not the GitHub repository
object `canonical repository object・51d473df-7d86-466d-a9f4-47a01ff70d44`.

## Community and maintenance

- [Contributing](../CONTRIBUTING.md)
- [Support](../SUPPORT.md)
- [Security policy](../SECURITY.md)
- [Code of Conduct](../CODE_OF_CONDUCT.md)
- [Change log](../CHANGELOG.md)
- [MIT License](../LICENSE)

Final acceptance, revision, deferral, rejection, risk acceptance, policy
adoption, and operational cutover remain outside the audit engine.
