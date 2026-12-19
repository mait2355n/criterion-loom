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
uv run --locked semantic-guard spec --mode direction_binding \
  --text '横一列で、Aの次の項目はどれですか？' --morphology sudachi --fail-on warn

# 計画監査・実 git diff 監査
uv run --locked semantic-guard plan --file plan.md
uv run --locked semantic-guard change --repo-root . --scope src/ --scope tests_v2/

# 改ざん検知付き実行レシート生成と完了監査（自己申告のみでは block）
uv run --locked semantic-guard exec --out receipt.json -- python -m unittest discover -s tests_v2
uv run --locked semantic-guard completion --text 'テスト成功。残余リスク: なし。' \
  --receipt receipt.json --require-receipt --fail-on block

# 統合 Lean 4.36.0 カーネルによる主張撤回・共通転記元・失効伝播
uv run --locked semantic-guard claims --kind claim_scope --text '提案pを採る。提案qを採る。二つ目の決定を撤回する。'
uv run --locked semantic-guard claims --kind production --file event.json
uv run --locked semantic-guard claims --kind invalidation --text '{"edges":[["spec","plan"],["plan","diff"]],"changed":["spec"]}'
```

Lean 4.36.0（`elan` 管理、`~/.elan` または `ELAN_HOME`）を導入済みなら、カーネルをローカルビルドできる。未導入環境では `claim_scope` / `production` は fail-closed で `unproved` / `warn` を返し、`invalidation` は Python BFS ミラーを使いつつ `ob.invalidation.formal-proof` を `unproved` のまま残す。

```sh
uv run --locked semantic-guard kernel-build
```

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
