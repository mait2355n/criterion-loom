# ローカル統合・エージェント接続ガイド（v2）

`semantic-guard 2.0.0.dev0`（Criterion Loom v2）は、旧 `v1` / `workflow` / `vnext` の複数契約を整理し、**単一エンベロープ契約（`semantic-guard-audit/v2`）・単一 CLI（`semantic-guard`）・単一 MCP サーバー（`semantic-guard-mcp`、8 ツール）・単一 Lean 4.36.0 カーネル（`kernel/`、287 定理）** に統合した。

移行経緯と保持した原則は [v2-migration-and-preserved-principles.md](v2-migration-and-preserved-principles.md)、MCP 契約詳細は [mcp-contract.md](../skills/semantic-implementation/references/mcp-contract.md) を参照。

## 1. セットアップと検証

必要なのは Python 3.11+ と `uv`（Lean 4.36.0 と SudachiPy は用途に応じて任意導入）。

```sh
uv sync --locked
uv run --locked semantic-guard --version
uv run --locked semantic-guard verify --fixtures --metamorphic
```

| 終了コード | 意味 |
| --- | --- |
| `0` | 処理成功（監査は `--fail-on` 閾値未満） |
| `1` | 実行時失敗（`verify` 不合格や `kernel-build` 利用不可など） |
| `2` | 引数不正、壊れた JSON、改ざん済みレシート、認識論的不変条件違反 |
| `3` | 監査 JSON 出力完了かつ `disposition` が `--fail-on`（`warn` / `block`）に到達 |

## 2. 単一 CLI（`semantic-guard`）

```sh
# 仕様・要求・方向拘束監査
uv run --locked --extra nlp-ja semantic-guard spec --mode direction_binding \
  --text '横一列で、Aの次の項目はどれですか？' --morphology sudachi --fail-on warn

# 計画書を plan.md に保存した場合の計画監査と、作業中の差分の監査
uv run --locked semantic-guard plan --file plan.md
uv run --locked semantic-guard change --repo-root . --scope src/ --scope tests_v2/

# 改ざん検知付き実行レシート生成と完了監査（自己申告のみでは block）
uv run --locked semantic-guard exec --out receipt.json -- python -m unittest discover -s tests_v2
uv run --locked semantic-guard completion --text 'テスト成功。残余リスク: なし。' \
  --receipt receipt.json --require-receipt --fail-on block
```

### 主張と利用先を確かめる

「提案pを採る。提案qを採る。二つ目の決定を撤回する。」と書かれていたら、どちらの決定が残るか。
[撤回の入力例](../skills/semantic-implementation/examples/withdrawal.json)では、原文を三つの発言に区切り、最初の二つを採用の意思表示、三つ目を撤回と読んだ。この読み方を入力して、撤回がどの決定に及ぶかを検査する。

Lean 4.36.0 を用意し、リポジトリの直下で次のコマンドを実行する。`elan` を使う場合は `~/.elan` または `ELAN_HOME` に指定した場所にあるツールチェーンを参照する。
`kernel-build` はこの環境で使う実行ファイルを作る。各例は個別に実行できる。

```sh
uv run --locked semantic-guard kernel-build
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/withdrawal.json
```

結果の `evidence` から `tier` が `formal_lean` の項目を探し、`metadata.kernel_output.reviews[0]` を開く。
`decisions` では `p` に `support` が残り、`q` の `sign` は `null` になる。
`slots` にある `q` の `state` が `withdrawn` なので、支持を撤回したと分かる。反対に転じたかは分からない。

### 出所の重なりと転記先の漏れを調べる

[転記の入力例](../skills/semantic-implementation/examples/shared-origin.json)では、集計表と照合用の控えが同じ集計記録を使っている。
また、ウェブサイトの数字を看板にも載せたのに、転記先の一覧はサイトで途切れている。

```sh
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/shared-origin.json
```

この例で期待する判定は `warn`。`findings[].rule_id` に `production.usage.missing` と `production.origin.shared` が並ぶ。
`metadata.kernel_output` にある `claims[0].checks[0].roots` から共通の出所 `ticket` を、
`usage.missing` から一覧にない転記 `["web", "sign"]` を確認できる。

### 同じ形式で別の例を試す

```sh
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/dependent-claims.json
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/survey.json
uv run --locked semantic-guard claims --kind production --file skills/semantic-implementation/examples/notice.json
```

| 入力例 | `metadata.kernel_output` で確かめること |
| --- | --- |
| [撤回後の案内文](../skills/semantic-implementation/examples/dependent-claims.json) | `claims` では「駅から五分」の根拠 `near` が `withdrawn` になり、それを使った案内文 `guide` が `affected` になる。 |
| [アンケートの母集団](../skills/semantic-implementation/examples/survey.json) | 「回答した来場者」が「来場者全員」に変わったため、`changed_axes` に `scope` が残る。全員に当てはまるかは元の調査で確かめる。 |
| [日付と開場時刻](../skills/semantic-implementation/examples/notice.json) | 要求では両方が必要だが、仕様は片方だけでも満たせる。`chain.rules[0]["weak-spec"]` に時刻だけの `01` と日付だけの `10` が出る。`chain.flow[0].jobs` では時刻の不一致が案内本文と冊子に及び、略図には及ばない。 |

この3例の全体判定はいずれも `pass`。変更箇所や反例は上表の欄に残る。
`acceptance.status` は `pending` のままで、採否は人が判断する。

### CLI と MCP の入力

- `semantic-guard claims` の `--file` には UTF-8 の JSON ファイルを、`--text` には JSON オブジェクトを文字列で渡す。標準入力を読むときは両方省く。`--file -` は `-` という名前のファイルを開く。
- MCP の `audit_claims` には `kind` と `payload` を渡す。`kind` は上の `--kind` と同じ値にし、`payload` にはファイルの中身を JSON オブジェクトとして入れる。付属スキルだけをコピーした場合の入力例は、そのスキルの `examples/` にある。
- `claims` で日本語の文だけを `--text` に渡すと JSON として読めず、終了コードは `2` になる。`{"text":"…"}` だけの入力や旧 `production-check/v1` の例は、この版の検査に必要な欄が足りない。

`formal_kernel_unavailable` と `unproved` が出たら、まず上の `kernel-build` と同梱例を試す。
Lean の起動失敗と入力形式の不一致で同じ表示になることがある。同梱例で `formal_lean` を確認できたら、自分の入力と例の欄や型を比べる。
終了コードだけでは検査の成否を区別できない。`--fail-on warn` を付けると、警告または停止の判定では JSON の出力後に `3` で終了する。

### 変更が及ぶ工程をたどる

```sh
uv run --locked semantic-guard claims --kind invalidation --text '{"edges":[["spec","plan"],["plan","diff"]],"changed":["spec"]}'
```

`governance.invalidated_targets` に `spec`、`plan`、`diff` が含まれる。
Lean が使えない場合も Python が依存先を列挙する。そのとき `ob.invalidation.formal-proof` は `unproved` となる。

## 3. エージェント別の MCP・Skill 接続

単一サーバー `semantic-guard-mcp`（stdio、8 ツール）と付属スキル [skills/semantic-implementation/](../skills/semantic-implementation/SKILL.md) を組み合わせて使う。`skills/semantic-implementation/agents/openai.yaml` は Codex 用のメタデータで、MCP サーバー名 `semantic_guard` を参照する。

### Codex（`~/.codex/config.toml` または `<project>/.codex/config.toml`）

```toml
[mcp_servers.semantic_guard]
command = "uv"
args = ["--directory", "/absolute/path/to/criterion-loom", "run", "--locked", "semantic-guard-mcp"]
required = false

# 別リポジトリに対して audit_change / independent_review を実行する場合のみ指定
[mcp_servers.semantic_guard.env]
SEMANTIC_GUARD_WORKDIR_ROOTS = "/absolute/path/to/your-project"
```

- Windows の Codex デスクトップ版で `PATH` が引き継がれない場合は、`command` に `uv.exe` の絶対パスを指定する。
- スキルは `~/.codex/skills/semantic-implementation/`（グローバル）または `<project>/.agents/skills/semantic-implementation/`（ワークスペース）へ配置する。

### Claude Code / 汎用 MCP クライアント

```sh
claude mcp add semantic-guard -- uv --directory /absolute/path/to/criterion-loom run --locked semantic-guard-mcp
```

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

## 4. MCP の 8 ツールとセキュリティ境界

| MCP ツール | 役割 |
| --- | --- |
| `audit_spec` | `explore` / `understand` / `requirement` / `document` / `decision_state` / `conventions` / `artifact_membership` / `requirement_relations` / `direction_binding` |
| `audit_plan` | スコープ・非目標・リスク/ロールバック・検証計画・完了証拠 |
| `audit_change` | 実 `git diff`（`observed_git`）または供給 diff のテスト弱体化・スコープ逸脱検出 |
| `audit_completion` | 自己申告と改ざん検知付き実行レシート（`observed_tool`）の照合 |
| `audit_claims` | `claim_scope` / `production` / `invalidation`（Lean 4.36.0 カーネル） |
| `audit_repair_and_trace` | 修復前後の義務遷移検証（`mode="repair"`）と工程間失効トレース（`mode="trace"`） |
| `independent_review` | 隔離 LLM 査読（`codex` / `claude` のみ、`command` は MCP 拒否、既定 `execute=False`、常に `authority="candidate_only"`） |
| `acceptance_packet` | 人間最終判断パケットの生成・検証・v2 スキーマ取得 |

- `audit_change` の `repo_root` と `independent_review` の `working_directory` は、MCP サーバーの cwd または `SEMANTIC_GUARD_WORKDIR_ROOTS` 配下に限定される（シンボリックリンク解決後に判定）。
- 機密ディレクトリを `SEMANTIC_GUARD_WORKDIR_ROOTS` やサーバー cwd に入れない。
- `independent_review` の `backend="command"` は任意プロセス起動のため CLI（`semantic-guard review --backend command ...`）専用で、MCP からは常に拒否される。

## 5. 信頼階層と不変条件

- `observed_tool` / `observed_git` / `formal_lean` を要求する義務は、`self_report` / `llm_candidate` / `nlp_signal` / `structured_doc` では満たせない。
- 監査エンジンと受入パケット生成（`acceptance_packet(action="build")`）は、常に `acceptance.status="pending"` / `final_human_decision.status="pending"` を保つ。
- 日本語方向拘束監査は BOM や語中不可視文字（ZWSP 等）を正規化してから形態素解析し、公開スパンは原文座標へ復元する。
- 旧 `0.1.0` のバイト完全な履歴は Git タグ `v0.1.0` に保存されている。
