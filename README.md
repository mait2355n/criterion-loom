# Criterion Loom (`semantic-guard` v2)

[日本語](README.ja.md) · [Migration & Preserved Principles](docs/v2-migration-and-preserved-principles.md) · [Skill](skills/semantic-implementation/SKILL.md)

[![CI](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Make the gap between self-reported claims and observed evidence machine-checkable.**

Criterion Loom (`semantic-guard` v2) consolidates the audit engine into **one contract (`semantic-guard-audit/v2`), one CLI (`semantic-guard`), one MCP server (`semantic-guard-mcp`, 8 tools), and one unified Lean 4 kernel (`kernel/`, 287 theorems)**.

## Key Capabilities

- **Receipt-backed completion audits**: `semantic-guard exec -- <cmd>` emits a SHA-256 sealed `execution-receipt/v2` (`observed_tool`). Prose self-reports alone leave execution obligations `unproved`; failed or stale-commit receipts `block`.
- **Live `git diff` audits**: Inspects real diffs (`observed_git`) for deleted/skipped tests, stripped assertions, and out-of-scope edits.
- **Japanese direction-binding & NLP normalization**: Normalizes BOM, invisible format characters (`Cf`), compatibility widths, and line endings before tokenization while mapping reported spans back to original coordinates.
- **Unified Lean 4 kernel (287 theorems)**: Combines `ClaimScope` (94), `WorkVocabulary` (87), `Chain` (74), `Production` (17), and new `Epistemic` (15) libraries under `kernel/`. Fails closed (`unproved`/`warn`) when Lean 4.36.0 is unavailable.
- **Repair-cycle integrity & lifecycle invalidation**: Blocks repairs that drop or regress obligations, and flags stale downstream stages after upstream changes.
- **Isolated LLM review (`candidate_only`)**: Supports `codex` and `claude` (plus CLI-only `command`). Outputs never approve or clear findings.

## Quick Start

```sh
git clone https://github.com/mait2355n/criterion-loom.git
cd criterion-loom
uv sync --locked

# 1. Direction-binding ambiguity check (exits 3 on --fail-on warn)
uv run semantic-guard spec --mode direction_binding \
  --text '横一列で、Aの次の項目はどれですか？' \
  --fail-on warn

# 2. Capture a tamper-evident execution receipt and audit completion
uv run semantic-guard exec --out receipt.json -- python -c "print('tests ok')"
uv run semantic-guard completion \
  --text 'Verified test execution. Residual risk: none.' \
  --receipt receipt.json \
  --require-receipt

# 3. Verify schemas, Lean kernel layout, fixtures, and metamorphic checks
uv run semantic-guard verify --fixtures --metamorphic
```

## MCP Server (8 Tools) + Skill Integration

Pair [skills/semantic-implementation/](skills/semantic-implementation/SKILL.md) with `semantic-guard-mcp`:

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

Tools: `audit_spec`, `audit_plan`, `audit_change`, `audit_completion`, `audit_claims`, `audit_repair_and_trace`, `independent_review`, `acceptance_packet`.
See the [MCP contract](skills/semantic-implementation/references/mcp-contract.md).

For `audit_claims` with `kind="claim_scope"`, try `payload={"text":"提案pを採る。"}`.
The Japanese reader can also check annotated decisions against the original
words before Lean replays the history. The reading remains a language signal.
In each replayed review, `assessments` gives the decision, reasons and frame
numbers for each target, edition and stated use. If a number and a proposal
name disagree, the review flags both and preserves unrelated decisions.
See [withdrawals and source checks](skills/semantic-implementation/references/claim-scope.md)
and [shared sources](skills/semantic-implementation/references/production.md) for CLI and MCP examples.

For a missing direction, `findings[].spans` locates the relevant clause in the
original input. A conflict also identifies the attached direction phrases.
For an indeterminate direction, each identifiable clause has an `evidence[].span`
with its original text and offsets. Its `metadata.unknown_id` is
`unknown.direction.indeterminate`. The audit leaves interpretation and follow-up open.
Offsets count Unicode code points from zero, with an exclusive end. When
both text and context are present, count the joining newline once.

## Shared vocabulary

[Work Vocabulary](https://github.com/mait2355n/work-vocabulary) maintains the Lean definitions. Criterion Loom bundles eight modules in [kernel/WorkVocabulary](kernel/WorkVocabulary/) for offline builds and execution. [work-vocabulary.lock.json](work-vocabulary.lock.json) records the selected Git commit and SHA-256 of each module.

From this checkout, use Python 3.11 or later. The first command checks the bundled files offline. The second also checks the recorded commit in a sibling clone.

```sh
uv run --no-project --python 3.13 scripts/work_vocabulary.py check
uv run --no-project --python 3.13 scripts/work_vocabulary.py check --source ../work-vocabulary
```

Edit definitions upstream. To import a revision from the clone, run the same script with `update --source ../work-vocabulary --ref v0.2.0`, substituting the intended tag or commit. It reads committed sources and leaves the changes for review. Commit the lock and modules together. To roll back a committed update, select the previous revision the same way.

## Shared Python rules

The existing `semantic_guard` and `semantic_guard_workflow` imports share the
same scales, direction rules, decision frames and strict JSON Schema validator.
Maintain those rules in [the internal package](src/_semantic_guard_shared/).
Both import paths ship in the same distribution.

## Non-Negotiable Boundaries

- `disposition="pass"` is never correctness proof, security approval, or human acceptance.
- Engine outputs always keep `acceptance.status="pending"`.
- `self_report`, `llm_candidate`, and `nlp_signal` can never satisfy `observed_tool`, `observed_git`, or `formal_lean` obligations.
- Historical `0.1.0` remains archived at Git tag `v0.1.0`.

## License

[MIT License](LICENSE)
