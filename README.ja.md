# Criterion Loom (`semantic-guard` v2)

[English](README.md) · [移行記録と継承原則](docs/v2-migration-and-preserved-principles.md) · [Skill](skills/semantic-implementation/SKILL.md)

[![CI](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **自己申告と実測証拠の隔たりを、機械的に検査可能にする。**

AI エージェントと開発を進めると、事実・推測・証拠不足・人間受理の境界が会話の中に溶けて消えがちだ。
Criterion Loom (`semantic-guard` v2) は、これを **1 つの契約（`semantic-guard-audit/v2`）・1 つの CLI（`semantic-guard`）・1 つの MCP サーバー（`semantic-guard-mcp`、8 ツール）・1 つの Lean 4 カーネル（287 定理）** に統合して検査する監査エンジンだ。

## v2 で何ができるか

- **自己申告では通さない完了監査**: `semantic-guard exec -- <cmd>` が生成した改ざん検知付き実行レシート（`observed_tool`）がない限り、報告文にどれだけ「全テスト成功」と書いても `unproved` 止まり。失敗レシートや古いコミット SHA の使い回しは `block`。
- **実 `git diff` ベースの危険検出**: 作業ツリーの `git diff`（`observed_git`）から、テスト削除・`@unittest.skip` 注入・アサーション剥ぎ取り・宣言スコープ逸脱を自動検出して `block`。
- **日本語の曖昧性・方向拘束監査**: 登録済みの尺度・非尺度表現に対する方向欠落・競合を検査。v2 では BOM や語中不可視文字（ZWSP）を正規化してから形態素解析し、公開スパンは原文座標へ正確に復元する。
- **統合 Lean 4 カーネル（287 定理）**: 撤回・訂正のターゲット特定（`ClaimScope` 94 定理）、共通転記元・利用漏れ（`WorkVocabulary` / `Chain` / `Production` 178 定理）、証拠ランク上限・逆依存失効伝播（`Epistemic` 15 定理）を単一 `kernel/` に統合。Lean 未導入環境でも fail-closed で誠実に `unproved` を返す。
- **修復検証・失効伝播・受入パケット**: 修正前後で義務を消して黙らせたら `block`。上流変更後に下流を再監査していなければ `block`。最終判断は必ず `acceptance.status="pending"` のまま人間へ渡す。
- **隔離 LLM 査読（`candidate_only`）**: `codex` / `claude`（CLI 専用で任意 `command`）を隔離実行。出力は常に `candidate_only` で、単独承認や警告解除はできない。

## 5 分で試す最短実例

必要なのは Python 3.11+ と `uv`（Lean 4.36.0 と SudachiPy は用途に応じて任意導入）。

```sh
git clone https://github.com/mait2355n/criterion-loom.git
cd criterion-loom
uv sync --locked

# 1. 日本語の方向拘束監査（未指定なら warn と終了コード 3）
uv run semantic-guard spec --mode direction_binding \
  --text '横一列で、Aの次の項目はどれですか？' \
  --fail-on warn

# 2. コマンド実行を改ざん検知付きレシートへ記録し、完了監査へ渡す
uv run semantic-guard exec --out receipt.json -- python -c "print('tests ok')"
uv run semantic-guard completion \
  --text 'テスト実行を確認した。残余リスク: なし。' \
  --receipt receipt.json \
  --require-receipt

# 3. スキーマ・Lean カーネル整合性・品質検証
uv run semantic-guard verify --fixtures --metamorphic
```

## MCP（8 ツール）＋ Skill 連携

付属の [skills/semantic-implementation/](skills/semantic-implementation/SKILL.md) と単一 MCP サーバー `semantic-guard-mcp` を組み合わせて使う。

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

| MCP ツール | 役割 |
| --- | --- |
| `audit_spec` | 探索・対象理解・要求/文書・決定状態・規約・所属・要求関係・方向拘束 |
| `audit_plan` | 計画のスコープ・非目標・リスク/ロールバック・検証計画・完了証拠 |
| `audit_change` | 実 `git diff` / 供給 diff のテスト弱体化・スコープ逸脱・差分規則 |
| `audit_completion` | 自己申告と検証済み実行レシート（`observed_tool`）の突き合わせ |
| `audit_claims` | Lean 4 カーネルによる主張撤回・共通転記元・逆依存失効伝播 |
| `audit_repair_and_trace` | 修復前後の義務遷移検証（黙殺・回帰遮断）と工程間失効トレース |
| `independent_review` | 隔離 LLM 査読（`codex`/`claude`、`candidate_only`、`command` は MCP 拒否） |
| `acceptance_packet` | 人間最終判断パケットの生成・検証・v2 スキーマ取得 |

`audit_claims` の `kind="claim_scope"` には `payload={"text":"提案pを採る。"}` として日本語の採否文を渡せる。
注釈つきの履歴を渡すと、原文と照合してから撤回先を計算する。表現の解釈は日本語の規則に基づき、Lean はその解釈に沿った履歴の変化を検査する。
結果の `assessments` には、判断の対象・版・用途ごとに採否と理由、根拠の発言位置が残る。撤回先の番号と案名が食い違うと、関係した両案を保留し、ほかの案の判断を保つ。

[決定の撤回と原文の照合](docs/local-integration.md#主張と利用先を確かめる)と[共通の出所や転記先の漏れ](docs/local-integration.md#出所の重なりと転記先の漏れを調べる)の例で、結果を読む箇所を確認できる。接続設定とツールの一覧は [MCP 契約](skills/semantic-implementation/references/mcp-contract.md) を参照。

方向が未指定のときは、`findings[].spans` に該当する原文の範囲が入る。方向が対立するときは、相反する指定の位置も返す。
方向を確定できず[保留した場合](docs/local-integration.md#方向の判定を保留した場合)は、該当する文ごとに `evidence[].span` で原文と位置を返す。
`metadata.unknown_id` が `unknown.direction.indeterminate` の項目が該当する。解釈や次の行動は指定しない。
文字位置は正規化前の Unicode 符号位置で、先頭を 0 とし、終点は含めない。本文と補足の両方を渡した場合は間の改行 1 文字も数える。

## 共通語彙の版を揃える

[Work Vocabulary](https://github.com/mait2355n/work-vocabulary) のうち、判定で使う8モジュールを [kernel/WorkVocabulary](kernel/WorkVocabulary/) に同梱する。本体の実行とビルドに別のチェックアウトは要らない。編集は語彙側で行い、採用したコミットと各ファイルの SHA-256 を [work-vocabulary.lock.json](work-vocabulary.lock.json) に記録する。

本体のルートから、Python 3.11 以上で実行する。最初のコマンドは本体だけで確認できる。二つ目は隣に置いた語彙リポジトリの記録済みコミットとも照合する。

```sh
uv run --no-project --python 3.13 scripts/work_vocabulary.py check
uv run --no-project --python 3.13 scripts/work_vocabulary.py check --source ../work-vocabulary
```

別の版を取り込むときは、語彙側で必要な版を取得してから `update --source ../work-vocabulary --ref v0.2.0` のように版を明示する。未コミットの語彙は読み込まない。取り込みは手元で行い、送信やコミットは行わない。`kernel/WorkVocabulary/` と記録ファイルの差分を一緒に確認し、戻すときは同じ操作で以前のコミットを指定する。

## Python の共通処理

従来の `semantic_guard` と `semantic_guard_workflow` は、尺度、方向の判定、判断の前提、JSON Schema の厳密な検証に同じ実装を使う。
これらの規則は[共通部分](src/_semantic_guard_shared/)で改修する。どちらの読み込み方も同じ配布物で使える。

## 守るべき境界

- `disposition="pass"` は「選択した規則が停止条件を検出しなかった」だけであり、正しさの保証や人間受理ではない。
- 監査エンジン出力は常に `acceptance.status="pending"`。最終的な受理・差戻し・保留は人間が担う。
- `self_report`・`llm_candidate`・`nlp_signal` だけでは `observed_tool`・`observed_git`・`formal_lean` 義務を満たせない。
- 旧 `0.1.0` のバイト完全な履歴は Git タグ `v0.1.0` に保存されている。

## ライセンス

[MIT License](LICENSE)
