# Development Surface: Criterion Loom / semantic-guard 1.2.0.dev0

Documentation date: 2026-10-17

This file describes the current public source contract. It is not release-artifact evidence, a deployment record, or a claim that every repository document describes the current implementation.

## Identity

- Public project and repository name: Criterion Loom / `criterion-loom`
- Distribution: `semantic-guard`
- Version: `1.2.0.dev0` (integration development version)
- CLI: `semantic-guard`
- MCP server: `semantic-guard-mcp`
- Python package: `semantic_guard`
- Canonical repository object: `canonical repository object・51d473df-7d86-466d-a9f4-47a01ff70d44`, GitHub repository ID `1270877024`
- Publication-repaired predecessor: `legacy/semantic-guard-v0.1.0/`

The public project label and the technical package names are related labels, not interchangeable identity authorities. The dated [post-transfer observation](docs/audits/repository-transfer-observation-2026-08-24.md) records the current GitHub owner/name observation separately from the stable repository ID.

## Public execution surface

CLI commands:

- `audit-requirement`
- `audit-direction-binding`
- `shadow-compare`
- `schema`
- `workflow COMMAND` (separate workflow contract)
- `candidate COMMAND` (unadopted governed vNext contract)

Canonical MCP tools (unchanged):

- `audit_requirement_relations_tool`
- `audit_direction_binding_tool`
- `shadow_compare_legacy_tool`
- `semantic_guard_schema_tool`

The schema tool exposes 25 closed contract schemas, including the prospective field-sample intake sidecar. Schema availability does not assert that every sidecar has a public end-to-end workflow. Intake processing is a direct Python API; its policy remains a pending draft and no field collection is claimed.

The same installation additionally provides `semantic-guard-workflow` and
`semantic-guard-vnext`, and their separate `-mcp` servers with 29 and three tools
respectively. Their result contracts and schema stores are independent. See the
[integration guide](docs/local-integration.md) for selection and limits.

The workflow interface includes `audit-claim-scope` and `audit-production`,
available as `audit_claim_scope_tool` and `audit_production_tool` on
`semantic-guard-workflow-mcp`. The distribution includes their Lean sources.
Claim analysis and structured production evaluation use a local Lean 4.36.0
installation or an explicitly built local executable. An unavailable engine
leaves the check unverified. These checks leave authorship, truth and acceptance
with the people responsible for the material.

## Public source contents

- Canonical audit kernel under `src/semantic_guard/`
- Workflow implementation and resources under `src/semantic_guard_workflow/`
- Governed candidate under `src/semantic_guard_vnext/`; U10 code under `src/semantic_guard_u10_broker/` is not activated by installation
- Imported regression suites under `workflow_tests/` and `candidate_tests/`, with source mappings under `integration/`
- Closed schemas under `schemas/`
- Constitution under `constitution/`
- Unit and conformance tests under `tests/`
- Versioned verification source and generated projection under `validation/`
- Package verification and validation scripts under `scripts/`
- Repository companion Skill under `skills/semantic-implementation/`; it is excluded from wheel and sdist and is not installed automatically
- Publication-repaired 0.1.0 archive under `legacy/semantic-guard-v0.1.0/`; its manifest identifies the original Git anchor and disclosed repairs
- Publication, migration, operation, security, support, and contribution documents
- GitHub Actions checks for canonical, workflow, candidate, and archived legacy compatibility surfaces

## Evidence boundary

The current implementation status is summarized in `docs/implementation-status.md`. Dated records support only their identified subject, source, environment, and observation time. CI success establishes the checks run against its identified commit; it does not establish field validity, external authenticity, or human acceptance.

Package or release evidence must identify the exact commit, artifact digest, commands, environment, and outcomes. This documentation snapshot does not identify a published index artifact or deployed runtime.

## Explicit limits

This public surface does not establish:

- statistical accuracy or value on practical-domain documents;
- public workflow coverage for every development lifecycle phase;
- authenticity of external AI-agent actions or identities;
- human adoption of candidate rule packs or lifecycle profiles;
- security certification or operational qualification;
- equivalence between a selected local artifact and a hosted or index artifact;
- operational default cutover or irreversible predecessor retirement;
- final human acceptance.

The 1.0.0 snapshot is preserved as [dated historical evidence](docs/audits/public-snapshot-v1.0.0-2026-07-17.md). Canonicalization, repository transfer, deployment, policy adoption, and human acceptance remain separate facts.
