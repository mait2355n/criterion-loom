# v2 移行記録と継承した設計原則・反例知見

## 何を統合し、何を切り離したか

Criterion Loom (`semantic-guard`) v2 では、旧 4 系統（v1 / `workflow` / `vnext` / `u10_broker`）＋旧版アーカイブ（`legacy/`）の並存と重複を解消し、**単一パッケージ・単一結果契約（`semantic-guard-audit/v2`）・単一 CLI（`semantic-guard`）・単一 MCP サーバー（`semantic-guard-mcp`、8 ツール）・単一 Lean 4 カーネル（`kernel/`、287 定理）**へ刷新した。

### 統合・昇華したもの
| 旧資産 | v2 での統合先 |
| --- | --- |
| `claim_scope` (94 定理) + `production/kernel` (178 定理) | 単一 Lake プロジェクト `kernel/` + 新設 `Epistemic/` (15 定理) ＝ 計 **287 定理**。クロスプラットフォームランナー `semantic_guard.formal` |
| 日本語 NLP・方向拘束監査（旧 v1 と workflow で二重化） | `semantic_guard.nlp` + `semantic_guard.audit.direction`。BOM / 不可視文字（`Cf`）で Sudachi 境界が揺れる既知バグを正規化前処理＋原文座標復元で解消 |
| 構造化要求関係監査 (`semantic_guard.engine`) | `semantic_guard.audit.requirement`。弱証拠 (`nlp_signal` / `llm_candidate`) の昇格禁止をコア不変条件で強制 |
| 工程別監査（77 規則・探索・計画・差分・完了・決定状態・規約・所属） | `semantic_guard.audit.{spec,plan,change,completion}`。実 `git diff` と改ざん検知付き実行レシート (`semantic_guard.evidence`) へ直結 |
| 隔離 LLM 査読 (`codex` / `claude` / CLI専用 `command`) | `semantic_guard.review`。全返答に `authority="candidate_only"` を付与、MCP からは `command` と範囲外 `working_directory` を拒否 |
| 未接続契約群の核 (`action_evidence`, `repair_loop`, `lifecycle_trace`, `lifecycle_requalification`) | `audit_completion_v2`（自己申告禁止）、`audit_repair_cycle_v2`（義務黙殺・回帰の遮断）、`audit_lifecycle_trace_v2`（逆依存失効伝播）、`acceptance_packet`（人間受理の外部保持）として実働経路へ接続 |
| `u10_broker` の証跡ハッシュ束縛思想 | 汎用・クロスプラットフォームな `semantic-guard-execution-receipt/v2`（`semantic-guard exec`）として実装 |

### 切り離したもの（歴史保存先）
- `legacy/semantic-guard-v0.1.0/`: Git タグ `v0.1.0` に永久保存されているため本体ツリーから撤去。
- `src/semantic_guard_vnext/` / `candidate_tests/`: コピペ重複と未採用統治スキーマ群を撤去し、有用な原則のみ v2 へ統合。
- `src/semantic_guard_u10_broker/`: macOS root 特権実行基盤は監査ツール本体の非目標であるため撤去（ハッシュ束縛の実行証跡モデルのみ継承）。
- 未接続の組織運用・統計実験モジュール（`secure_operation`, `operational_qualification`, `transition_control`, `operational_outcomes`, `field_sample_intake`, `field_evaluation`）: 実運用・実データ収集が始まるまで本体コードの重荷にしないよう撤去。

## v2 コアへ刻み込んだ敵対的反例知見

1. **自己申告の昇格禁止**: 完了報告や LLM 出力 (`self_report`, `llm_candidate`, `nlp_signal`) だけで `observed_tool` / `observed_git` / `formal_lean` 義務を `satisfied` にすることを `core/envelope.py` と `kernel/Epistemic/Evidence.lean` の双方で禁止。
2. **改ざん・使い回し防止**: `envelope_digest` / `receipt_digest` / `packet_digest` の SHA-256 再計算検証、および `expected_git_head_sha` 不一致・`git_dirty=true` 検出。
3. **義務の黙殺による見かけ上の修復防止**: `audit_repair_cycle_v2` で `before` に存在した義務が `after` から消えた場合は `invalid_omission` として必ず `block`。
4. **上流変更後の下流証拠失効**: `audit_lifecycle_trace_v2` で変更ステージから到達可能な下流ステージの `recorded_at` が古い場合は `stale_downstream_stage` として `block`。
5. **厳格 JSON / パターン検証**: 重複キー・`NaN`/`Infinity`・ネスト過多・末尾改行付きパターン偽装 (`"sha256:...\n"`) を拒否。
6. **人間判断の外部保持**: 監査エンジン出力では `acceptance.status == "pending"` を強制し、決定済み受入パケットには `decided_by` / `decided_at` / `rationale` を必須化。
7. **不可視文字耐性**: BOM (`\ufeff`)・ZWSP (`\u200b`)・全角半角・濁点分離・改行差異を正規化してから形態素解析・規則判定を行い、公開スパンは原文座標へ正確に復元。
