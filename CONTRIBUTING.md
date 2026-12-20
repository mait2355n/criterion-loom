# Contributing

Changes to `semantic-guard` must preserve its audit-only authority boundary and keep claims proportional to evidence.

Start a bug report, documentation correction, or rule-gap proposal with the
[issue chooser](https://github.com/mait2355n/criterion-loom/issues/new/choose).
Use [SUPPORT.md](SUPPORT.md) for usage questions and [SECURITY.md](SECURITY.md)
for vulnerabilities or sensitive reports. Code changes should follow the
[pull request template](.github/pull_request_template.md).

## Before changing code or contracts

Describe the following before proposing a change.

- the requirement, affected public surface, and intended value;
- what remains unchanged and what is explicitly out of scope;
- schema, CLI, MCP, migration, archive, and evidence impact;
- verification commands and the evidence that would justify completion;
- unresolved human decisions.

Do not treat a detector warning, parser candidate, LLM output, test pass, or prior-version result as release approval.

## Maintaining the product

The v2 CLI and MCP share the packages under `src/`. The shared Python rules live in [the internal package](src/_semantic_guard_shared/). Update the Lean definitions in [Work Vocabulary](https://github.com/mait2355n/work-vocabulary), then review changes to the eight bundled modules and [lock](work-vocabulary.lock.json) together. Use Python 3.11 or later.

```sh
uv lock --check
uv run --locked semantic-guard verify
uv run --no-project --python 3.13 scripts/work_vocabulary.py check
```

A local clone of the vocabulary is optional. With one in a sibling directory, add `--source ../work-vocabulary` to the check. To select a new version, use `update --source ../work-vocabulary --ref v0.2.0` with the intended tag or commit. The importer reads committed files without fetching. To roll back a committed update, select the previous revision.

## External checks

Keep tests, fixtures and expectations in [repository-tests/criterion-loom](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom). A change to a rule needs examples that should trigger it and examples that should not. Preserve earlier expectations unless you can explain a change in the expected behavior. Never copy the corpus into the package to make a test pass.

[CI](.github/workflows/ci.yml) calls the external workflow by commit. When updating the suite, review the external changes and set both the workflow reference and `suite_ref` to that same commit. To run exactly the selected revision locally, clone the test repository next to this checkout and switch that clone to the recorded commit. Run the following commands from this repository using Python 3.13 and Lean 4.36.0.

```sh
uv run --no-project --python 3.13 ../repository-tests/criterion-loom/run.py . --candidate
uv run --no-project --python 3.13 ../repository-tests/criterion-loom/check_distribution.py .
```

The first command checks committed source in a temporary directory. The second builds the current checkout and checks the installed wheel. CI records the clean Git commit, tree and hashes of both archives on Linux. macOS and Windows check that same pair against the separately recorded manifest hash before installing the wheel. Each also tests a native build. This checks consistency across hosts, without establishing who built the files. See the [suite guide](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom) for exact revision matching, calibration and rollback checks.

Use `--candidate` to check a committed product change against the existing suite without changing either pin. Omit the flag to require the recorded product objects. The test data must match the suite manifest in both modes.

A product diff covers only this repository. When updating the test pin, also inspect the changes between the two test commits in the test checkout. For example, with the new test commit checked out, replace `OLD_TEST_COMMIT` with the previous `suite_ref` and run `semantic-guard change --repo-root ../repository-tests --base-ref OLD_TEST_COMMIT`. Review the expectations as well as the test counts.

Previous verification programs and dated records are preserved in the [v1 archive](https://github.com/mait2355n/repository-tests/tree/c2c3db7589007522e728b22ebb7494de073154ee/criterion-loom/history/v1/). Keep their original contents and scope. New evidence belongs in a separate record.

## Documentation changes

`README.md` is the English public entry point and `README.ja.md` is its Japanese
counterpart. `docs/README.md` and `docs/README.ja.md` provide the matching
task-oriented documentation maps. When a change affects value, current scope,
commands, result semantics, evidence, or non-claims, update both languages in
the same change or state the deliberate divergence in the pull request.

Detailed reference and dated evidence may remain in their source language. Do
not rewrite a historical observation merely to make the language surfaces
symmetrical. Keep links from both documentation maps accurate, and classify
each document as current reference, operating guidance, candidate design,
dated evidence, migration, or archive material.

Keep overview examples concrete enough to run, but explain their significance
as stable project behavior. Put exhaustive field paths, paired negative
controls, and dated execution detail in the relevant reference, test, or
evidence record, then link to them from the overview. Do not strip away the
proof, and do not let one fixture stand in for the project's purpose.

In Japanese documentation, use ordinary Japanese for explanatory prose. Keep
commands, schema names, field names, enum values, paths, versions, and other
machine contracts exact and set them in code spans. Explain a specialized
concept in Japanese at first use; do not replace it with an unexplained literal
translation. Japanese and English documents must preserve the same claim
boundaries, but they need not mirror each sentence word for word.

## Pull requests

Include the following details in the pull request.

- objective and non-goals;
- affected files and public contracts;
- migration and compatibility effects;
- commands run and exact outcomes;
- checks not run and why;
- residual risks and pending human decisions.

Human review remains the final acceptance gate.
