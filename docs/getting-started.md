# Use Criterion Loom

[Install](../README.md#install) · [日本語](local-integration.md) · [CLI and MCP reference](../skills/semantic-implementation/references/mcp-contract.md)

These examples use the two commands provided by the installation. You can run them from your own project. The commands below do not need a test checkout.

## Record a command

In an empty working directory, save the output of a version check as a receipt. Then supply that receipt to the same audit used in the [first example](../README.md#quick-start).

```sh
semantic-guard exec --out receipt.json -- semantic-guard --version
semantic-guard completion --text "I checked the installed version." --receipt receipt.json --require-receipt
```

Look in `obligations` for `ob.completion.observed-execution`. With a successful, valid receipt, its `state` is `satisfied`. Other obligations can still block the report. For example, the report may not say what result the task required.

The command after `--` actually runs. Choose a command you trust. Receipts can contain paths, arguments and excerpts of output. Inspect them before sharing.

For a command run in a Git repository, pass the full commit ID you want to check to `completion` with `--expected-sha`. If the receipt's `git_head_sha` differs, the audit returns `block`. A matching commit alone cannot tell you which uncommitted changes were present during the check.

## Inspect a proposed change

Use `spec` for a requirement, `plan` for a proposed implementation and `change` in a Git repository for the working diff. Replace the example paths with the files and directories you intend to review.

```sh
semantic-guard spec --mode requirement --file requirement.md
semantic-guard plan --file plan.md
semantic-guard change --repo-root . --scope src/ --scope docs/
```

Inspect `findings` for the reasons and `unknowns` for unresolved questions. Use `--staged` to examine staged changes. `--fail-on warn` returns exit code `3` on either `warn` or `block`. A usage error returns `2` and a runtime failure returns `1`.

## Japanese input

The Japanese direction reader can flag an ordering question that does not specify which way to read a row. With Japanese morphology installed, try both sentences.

```sh
semantic-guard spec --mode direction_binding --morphology sudachi --text "横一列で、Aの次の項目はどれですか？"
semantic-guard spec --mode direction_binding --morphology sudachi --text "横一列を左から右へ辿るとき、Aの次の項目はどれですか？"
```

The first example returns `warn` and locates the clause in `findings[].spans`. The second specifies left to right and returns `pass` for this check. Context determines whether that direction makes sense for a particular problem. If the reading remains indeterminate, use the matching `evidence[].span` to recover the source passage. Positions count Unicode code points from zero and exclude the end. If text and context are supplied, count the separating newline once.

## Optional features

Choose the extras you need when installing. For Japanese morphology, use this in place of the basic install command.

```sh
uv tool install --python 3.13 "semantic-guard[nlp-ja] @ git+https://github.com/mait2355n/criterion-loom.git@v3.0.0"
```

Use `semantic-guard[nlp-ja,nlp-ja-dependency]` in that command for dependency parsing as well. For an existing uv tool installation, add `--reinstall` when switching extras. To try these features without changing the installed tool, run `uv run --locked --extra nlp-ja semantic-guard` followed by the same arguments in a checkout of this repository.

Formal replay of the history below requires Lean 4.36.0 and Lake. The first native build can take time. If the formal engine is unavailable, the corresponding obligation remains `unproved`.

```sh
semantic-guard kernel-build
semantic-guard claims --kind claim_scope --text "提案pを採る。提案qを採る。二つ目の決定を撤回する。"
```

The withdrawal points to the second decision. See [how to read the assessment for each proposal](../skills/semantic-implementation/references/claim-scope.md). Some findings and examples are in Japanese.

## Preview a review

Save this JSON as `review-input.json` in UTF-8. The `phase` selects guidance for a plan and `candidate` contains the text to review.

```json
{
  "phase": "audit_plan",
  "candidate": "Implement saving and check what happens if saving fails."
}
```

```sh
semantic-guard review --action plan --file review-input.json
```

Inspect `command` and `prompt`. The values `execution_status="dry_run"` and `executed=false` mean no reviewer ran. At this stage `valid=false` means there is no response to validate. It says nothing about the quality of the plan.

To send the request, first check that you can share the prompt and that the selected reviewer CLI is configured. Replace `--action plan` with `--action run --execute`. The default backend is `codex`. For Claude, add `--backend claude` to both preview and execution. Check `valid` even if the exit code is zero. Read `review` when it is true, or inspect `execution_status` and `errors` otherwise.

For an MCP preview, use `action="plan"`. To run a background review, set both `action="start"` and `execute=true` after confirming that the prompt may be shared. If your client previously sent just `start`, update it before retrying. An omitted or false `execute` returns `state="input_error"` and `job_id=null` without submitting a job. See [how to retrieve the result](../skills/semantic-implementation/references/mcp-contract.md#independent-review). All review output is advisory.

## Connect an MCP client

Use a local stdio server. Set its working directory to the project you want to inspect. This example is for clients that accept `mcpServers` and `cwd`.

```json
{
  "mcpServers": {
    "semantic-guard": {
      "command": "semantic-guard-mcp",
      "args": [],
      "cwd": "/absolute/path/to/your-project"
    }
  }
}
```

If a desktop client cannot find the server, use its absolute executable path. `uv tool dir --bin` shows the directory. For Codex, use the following table in the client configuration.

```toml
[mcp_servers.semantic_guard]
command = "semantic-guard-mcp"
args = []
required = false
```

Direct diff reads and independent reviews are limited to the server's working directory and configured roots. See [working directories and tool inputs](../skills/semantic-implementation/references/mcp-contract.md). The [companion skill](../skills/semantic-implementation/) is available from this source repository.

## Installation checks and older commands

`semantic-guard verify` checks the packaged schemas and Lean sources. It compares all eight Work Vocabulary modules with the SHA-256 digests in the bundled `work-vocabulary.lock.json`. Look for `ok=true` and `kernel.work_vocabulary.module_count=8`. A missing lock or a changed module returns exit code `1` and details in `kernel.work_vocabulary.errors`. The comparison checks local consistency only. It cannot authenticate the publisher.

The command works offline without compiling Lean or running regression tests. The older `--fixtures` and `--metamorphic` options now return exit code `2` and a link to the [external regression suite](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom). Normal use needs neither option.
