# Criterion Loom 3.0.0

[Install and try the CLI](README.md) · [日本語](README.ja.md) · [Using the tools](docs/getting-started.md)

This page describes the v3.0.0 interface in [mait2355n/criterion-loom](https://github.com/mait2355n/criterion-loom) (repository ID `1270877024`). The package name is `semantic-guard`. Check the [GitHub releases](https://github.com/mait2355n/criterion-loom/releases) for published versions and `semantic-guard --version` for the version installed locally.

## Commands

| Task | Command |
|---|---|
| Inspect a requirement, plan or Git diff | `semantic-guard spec`, `plan`, `change` |
| Record a command and review a completion claim | `semantic-guard exec`, `completion` |
| Examine decisions, shared sources or invalidation | `semantic-guard claims` |
| Compare a repair or trace downstream changes | `semantic-guard repair`, `trace` |
| Request a separate review or prepare a human decision | `semantic-guard review`, `acceptance` |
| Read a schema, prepare Lean or check installed files | `semantic-guard schema`, `kernel-build`, `verify` |

Run `semantic-guard COMMAND --help` for inputs. The [stdio server](skills/semantic-implementation/references/mcp-contract.md) is `semantic-guard-mcp`. Its eight tools share the [v2 schemas](schemas/v2/). The [companion skill](skills/semantic-implementation/) is available separately in this checkout.

## Python comparisons

[The advisory API](docs/advisory-evidence.md) in `semantic_guard.advisory` compares explicit conditions and groups evidence by claim and edition. It leaves the original audit intact. A logical difference still needs a concrete example in the applicable domain. The v2 record schemas, commands and eight MCP tools remain in use.

## What ships

The Python packages, schemas and Lean source files include the eight modules selected by the [Work Vocabulary lock](work-vocabulary.lock.json). Lean 4.36.0 is needed to compile and run the formal kernel. Japanese morphology and dependency parsing use optional extras.

The [regression suite](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom) runs separately against the product. Neither the wheel nor the source distribution includes test code or fixture data. The former `verify --fixtures` and `verify --metamorphic` options return a migration message and exit code `2`. The previous `semantic_guard_workflow.evaluation` and `semantic_guard_workflow.metamorphic` development helpers now live in the external suite.

## Interpreting the result

An audit can record evidence or report missing support. A language analysis or a review suggestion alone cannot establish that a command ran. A Lean computation checks the supplied interpretation. The person responsible for acceptance decides whether the outcome is suitable.

See the [v2 migration notes](docs/v2-migration-and-preserved-principles.md) and the [v2.0.0 snapshot](https://github.com/mait2355n/criterion-loom/blob/5547f029d5b986083b2f2535df0441fed6ecbb20/PUBLIC-SNAPSHOT.md) for earlier interfaces.
