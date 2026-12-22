# Criterion Loom

[日本語](README.ja.md) · [Documentation](docs/README.md) · [MCP tools](skills/semantic-implementation/references/mcp-contract.md)

[![CI](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

When an AI agent says the tests passed, which command ran? Was it run on the commit you are reviewing? Criterion Loom checks a completion report against execution receipts and can compare the recorded commit with the one you specify. It also flags ambiguous requirements and changes outside the intended scope. Each audit returns JSON with findings and supporting evidence.

In 3.0.0, the [Python comparison helpers](docs/advisory-evidence.md) show which combinations a proposed rule admits or excludes relative to a requirement. You supply the conditions. The CLI, eight MCP tools and v2 audit records keep their existing behavior.

## Install

With [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git installed, run this command to install Criterion Loom 3.0.0 from GitHub in an isolated environment. Criterion Loom supports Python 3.11 and later. This example uses Python 3.13.

```sh
uv tool install --python 3.13 git+https://github.com/mait2355n/criterion-loom.git@v3.0.0
```

This installs the `semantic-guard` command and the `semantic-guard-mcp` server. The first example works without Lean, Japanese dictionaries, an LLM account or a separate repository checkout.

If your terminal cannot find the command, run `uv tool update-shell` and reopen the terminal. Use `uv tool list` to check the installation.

## Quick start

Ask for a completion audit that requires a record of execution, then supply only a written claim.

```sh
semantic-guard completion --text "The task is complete." --require-receipt
```

The record is deliberately missing. Look for these fields in the output.

| Field | Value | Meaning |
|---|---|---|
| `disposition` | `block` | The claim lacks the required evidence. Whether the work happened is still unknown. |
| `findings` | List of findings | Explains what is missing, including the required execution receipt. |
| `acceptance.status` | `pending` | A person makes the acceptance decision. |

By default the command exits with `0` when it produces an audit, even for `block`. Add `--fail-on block` to return `3` when the disposition is `block`.

Compare this with [the example that includes a receipt](docs/getting-started.md#record-a-command). Other missing evidence can still block a report.

A `pass` means the selected rules found no blocking condition. Interpretation of the input, the truth of a claim and human acceptance remain separate questions.

## Choose a task

| Goal | Where to start |
|---|---|
| Record a command, then audit its result | [Execution receipts](docs/getting-started.md#record-a-command) |
| Review a requirement, plan or Git diff | [Command examples](docs/getting-started.md#inspect-a-proposed-change) |
| Preview a separate review before sending anything | [Review input and results](docs/getting-started.md#preview-a-review) |
| Locate an ambiguous direction in Japanese text | [Japanese input and original offsets](docs/getting-started.md#japanese-input) |
| Check withdrawals, corrections or shared sources | [Decision history](skills/semantic-implementation/references/claim-scope.md) · [Source use](skills/semantic-implementation/references/production.md) |
| Connect an agent to the eight MCP tools | [MCP setup](docs/getting-started.md#connect-an-mcp-client) · [Companion skill](skills/semantic-implementation/) |

Japanese morphology uses the `nlp-ja` extra. Dependency parsing uses `nlp-ja-dependency`. Formal replay of a decision history requires Lean 4.36.0. See [optional features](docs/getting-started.md#optional-features) for setup.

An unresolved direction has a reason in `unknowns`. Where a clause can be located, its `evidence[].span` contains the original text and zero-based Unicode code point offsets with an exclusive end. The caller decides how to handle the passage.

## Update or remove

The [install command](#install) pins the installation to `@v3.0.0`. To switch versions, choose a tag from [Releases](https://github.com/mait2355n/criterion-loom/releases), replace the tag after `@` in the install command and add `--reinstall` to `uv tool install`. If you use [optional features](docs/getting-started.md#optional-features), keep those extras in the command.

Check the installed version with `semantic-guard --version`. To remove the tool, run `uv tool uninstall semantic-guard`.

If installation files appear to be missing, `semantic-guard verify` checks the schemas and Lean source layout, then compares all eight vocabulary modules with the bundled lock file. You can use the application without running a regression suite.

## Further reading

Criterion Loom bundles the eight [Work Vocabulary](https://github.com/mait2355n/work-vocabulary) modules it uses. See the [pinned revision](work-vocabulary.lock.json), [contributor guide](CONTRIBUTING.md) and [migration notes](docs/v2-migration-and-preserved-principles.md).

[Support](SUPPORT.md) · [Security](SECURITY.md) · [MIT License](LICENSE)
