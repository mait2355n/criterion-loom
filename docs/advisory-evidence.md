# Compare requirements and specifications in Python

[日本語](#要求と仕様を比較する) · [Commands and records](../PUBLIC-SNAPSHOT.md)

Use Python 3.11 or newer in an environment containing Criterion Loom 3.0.0. To run the example from a source checkout, use `uv run --locked python`. A CLI installed with `uv tool install` has its own environment.

Suppose a requirement accepts a request with a valid ticket, but the implementation accepts any request with a reservation. Those two checks disagree in both directions.

```python
from semantic_guard.advisory import compare_conditions

result = compare_conditions(
    fields=["ticket", "reservation"],
    request="ticket",
    spec="reservation",
)
print(result["weak-spec"])     # ['01']
print(result["lost-at-spec"])  # ['10']
```

Each bit follows the order in `fields`. A reservation without a ticket passes only the specification. A ticket without a reservation passes only the requirement. If the booking system always issues both together, neither combination occurs. Check that an example can actually occur before using it as a counterexample.

## Inputs and limits

- Use a field name or a list such as `["and", "ticket", ["not", "expired"]]`. The other operators are `or` and `if` (implication with two operands). Supply unique names and use the same order for both sides. The caller interprets the text, including amendments and exceptions.
- The result includes `fields`, the satisfying assignments in `request` and `spec`, both differences, and `acceptance="pending"`. An unwritten side (`None`) leaves both differences unknown. An empty list of satisfying assignments means the condition is impossible.
- `compile_formula(tree, fields)` produces signed, one-based clauses for production rules. A negative number negates the referenced field. Conditions within a clause must all hold. Any one matching clause suffices. Here `[]` means false and `[[]]` means true.
- The compiler checks the generated formula against the tree on every assignment. Limits are 10 fields, 128 clauses, 40 references per clause, depth 20, 1,024 nodes and a cumulative expansion budget of 100,000. Unsupported or oversized expressions raise `Hold`. Keep the interpretation open for review.

## Evidence and scope

These helpers are available from `semantic_guard.advisory`. They do not issue execution receipts or grant human acceptance.

- `production_view(envelope, payload)` checks a v2 production audit against its input and reads both differences beside the overall verdict. Check `formal_result` before relying on a comparison. Missing Lean evidence leaves it unavailable.
- `assess_claim(claim=..., conditions=..., binding=..., evidence=...)` evaluates one claim. Supply a fresh lowercase SHA-256 binding for the source, edition, method and settings. Each evidence item names its `id`, `claim`, `binding`, `conditions`, `origins` and `kind`. Direct observations can support a condition. Derived observations also need `premises` with direct support. Necessary checks and candidates cannot establish the claim. Counterexamples, conflicts, failed controls and ambiguous interpretations remain visible. The caller verifies execution and the accuracy of these declarations.
- `compare_report(summary, receipt=..., expected_command=..., archived=..., unavailable=...)` preserves the original audit and offers a second reading for a narrowly formatted archived count. This requires an exact count in a complete, successful command record and an explicit Japanese reference to past missing submissions. The returned `archive_span` is absent when there is no match.

## 要求と仕様を比較する

上の例では、要求は有効な切符、仕様は予約の有無で判断する。左の桁が切符、右の桁が予約を表し、1 は条件が成立することを示す。

- `weak-spec` の `01` は、予約だけで通してしまう場合。
- `lost-at-spec` の `10` は、切符を持つ人を予約がないために退ける場合。

切符と予約が必ず同時に発行されるなら、どちらの例も実際には起きない。論理上の差が見つかったら、今の規則と実際の入力で確かめる。

入力する条件は呼出し側が原文から読み取る。変更があれば引用と有効な指示を読み直す。両側から同じ条件を落とすと、式だけを比較しても欠落には気づけない。未記入の側には `None` を渡す。条件が成立する組合せが一つもない場合、成立する組合せの一覧は空になる。解釈できない式や上限を超えた式では `Hold` が発生する。

`production_view` は元の監査結果と条件ごとの差を並べる。`assess_claim` は対象の違う証拠や古い版の根拠を区別し、直接確認した前提だけを導出に使う。同じ出所の証拠は一組にまとめる。`compare_report` は、過去に回答を取得できなかった件数を引用した場合に、所定の書式と実行記録が一致すれば別の読みも返す。元の監査と今回の実行結果は保持し、受入の判断は人に残す。
