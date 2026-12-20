# Support

## Start here

For the GitHub development version, follow the [installation guide](README.md#install) or [日本語の導入手順](README.ja.md#インストール). Run these commands in the same environment as the affected client.

```sh
semantic-guard --version
semantic-guard --help
semantic-guard verify
```

If the command is missing after a uv tool installation, compare `uv tool list` and `uv tool dir --bin` with the executable in your client settings. Restart the client after changing the path. A successful `verify` reports `ok: true`. If `kernel.work_vocabulary.ok` is false, check `kernel.work_vocabulary.errors` for missing or changed files. Reinstall the complete package from a trusted source. The check works offline.

## Find the right example

| Question | Guide |
|---|---|
| Which command checks my input? | [Requirements, plans and changes](docs/getting-started.md#inspect-a-proposed-change) or [completion and receipts](docs/getting-started.md#record-a-command) |
| Why did a command return zero for a blocked audit? | [Exit codes and the audit result](README.md#quick-start) |
| How do I inspect a review request without sending it? | [Review preview](docs/getting-started.md#preview-a-review) and [MCP job status](skills/semantic-implementation/references/mcp-contract.md#independent-review) |
| Why is an older command or schema missing? | [v2 interface](PUBLIC-SNAPSHOT.md) and [migration notes](docs/v2-migration-and-preserved-principles.md) |

To inspect one of the three v2 schemas, run `semantic-guard schema audit-envelope`, `semantic-guard schema execution-receipt` or `semantic-guard schema acceptance-packet`.

## Asking for help

For a reproducible usage, documentation, packaging or rule problem, use the [issue chooser](https://github.com/mait2355n/criterion-loom/issues/new/choose). Include the installed version and installation method, operating system, Python version, optional language tools, and the smallest non-sensitive input that shows the problem. For CLI calls, include the command and exit code. For MCP, include the tool name and action. Describe the expected result and the relevant fields you actually received.

Review output before posting. Receipts, prompts and logs can contain source text, paths and command arguments. Remove personal data, secrets and private project details.

For a suspected vulnerability or conduct concern, follow [SECURITY.md](SECURITY.md). **Sensitive contact request** creates a public issue. Use it only to request a private channel with a minimal, non-sensitive description.

No response-time, repair-time or long-term maintenance guarantee is offered.
