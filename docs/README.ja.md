# Criterion Loom 文書一覧

[English](README.md) · [プロジェクト概要](../README.ja.md)

初めて使うときは、[Criterion Loom の導入と使い方](local-integration.md)から始めよう。バージョン 3.0.0 の設定や実行例をまとめている。

ここでは、現行の仕様や使い方、旧版の設計、検証当時の記録、検討中の案を分けて紹介する。英語の資料には「英語」と添えた。

[Python で要求と仕様を比較し、主張ごとに根拠を確認する](advisory-evidence.md)

## 目的から選ぶ

| したいこと | 最初に読む | 次に読む |
| --- | --- | --- |
| どんな場面で使えるか知りたい | [プロジェクト概要](../README.ja.md) | [コマンドと配布内容](../PUBLIC-SNAPSHOT.md)（英語） |
| コマンドを試したい | [最初の例](../README.ja.md#最初の例) | [セットアップと検証](local-integration.md#1-セットアップと検証) |
| AI エージェントから使いたい | [MCP サーバーと付属スキルの設定](local-integration.md#mcp) | [CLI と MCP の入力](local-integration.md#cli-と-mcp-の入力)と[MCP の仕様](../skills/semantic-implementation/references/mcp-contract.md)（英語） |
| 別の AI に査読を頼みたい | [送信前の確認](local-integration.md#review) | [MCP での査読の開始と結果の取得](../skills/semantic-implementation/references/mcp-contract.md#independent-review)（英語） |
| どの決定が撤回されたか、資料の出所に重複がないか、転記先に漏れがないか調べたい | [主張と利用先を確かめる](local-integration.md#主張と利用先を確かめる) | [判断の履歴](../skills/semantic-implementation/references/claim-scope.md)・[資料の出所と使い道](../skills/semantic-implementation/references/production.md)・[条件の比較](../skills/semantic-implementation/references/production-conditions.md)（英語） |
| 日本語の文に方向や順序の指定があるか調べたい | [方向の指定を比べる](local-integration.md#方向の指定を比べる) | [判定を保留した箇所の原文と位置](local-integration.md#方向の判定を保留した場合) |
| 表現を変えても同じ規則が適用されるか試したい | [開発用の試験](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom) | [規則一覧の整合性を調べる試験](https://github.com/mait2355n/repository-tests/blob/main/criterion-loom/workflow_tests/test_rule_catalog_consistency.py) |
| 旧版で何を実装し、どこまで確かめたか知りたい | [実装の状況](implementation-status.md) | [証拠・監査記録](#証拠監査記録) |
| v1 で機能要求を監査した記録を読みたい | [要求の入力例](operations.md#要求関係入力契約) | [解析の流れ](operations.md#解析の流れ)と[終了コード・監査状態](operations.md#終了コードと監査状態) |
| 0.1.0 から 1.0.0 への移行で何が変わったか知りたい | [移行手引](migration-v0.1.0-to-v1.0.0.md)（英語） | [1.0.0 を正式採用した経緯](canonical-promotion-decision.md)（英語） |
| 変更を提案したい、問題を報告したい | [変更の提案](../CONTRIBUTING.md)（英語） | [利用上の相談](../SUPPORT.md)（英語）・[セキュリティの報告](../SECURITY.md)（英語） |

## 現行の正式な基準と参照資料

- [インストール](../README.ja.md#インストール)と[MCP の接続設定](local-integration.md#mcp)
- [コマンドと配布内容](../PUBLIC-SNAPSHOT.md)（英語）と[v2 のスキーマ](../schemas/v2/)
- [日本語で書かれた採否の判断を原文と照合する例](local-integration.md#主張と利用先を確かめる)
- [共通語彙](https://github.com/mait2355n/work-vocabulary)と[本体が採用した版](../work-vocabulary.lock.json)
- 目的を定める[原点要求](prototypes/origin-requirement.md)と、権限の範囲を定める[基幹憲法](../constitution/semantic-guard-constitution.yaml)

[実装状態](implementation-status.md)、[運用手引](operations.md)、[方向拘束監査](direction-binding-audit.md)は旧版の記録。現在使えるコマンドは上の導入案内で確認できる。

## 旧版の契約と保証設計

以下の資料には、内部で使う補助機能のほか、検討中の案や設計上の制約も含まれる。公開された CLI や MCP から使えるか、人が正式に採用したかは、各文書に明記された範囲で判断する。

| 領域 | 文書作成時の状況 | 文書 |
| --- | --- | --- |
| 行為の証拠と保証の範囲 | 内部向けに実装済み。公開機能には未統合 | [行為証拠・保証プロファイル](action-evidence-and-assurance-profile.md) |
| 対象とする工程 | 候補。採用するかは未決定 | [工程プロファイル台帳](lifecycle-profile-registry.md) |
| 工程の追跡と合成 | 内部で試作済み。公開機能には未統合 | [工程追跡・合成](lifecycle-trace-and-composition.md) |
| 変更後の状態の妥当性 | 明示的に有効にした場合に限り内部で利用可能。公開機能には未統合 | [状態評価・再評価](state-assessment-and-requalification.md) |
| 修正と責任 | 明示的に有効にした場合に限り内部で利用可能。実務での効果は未評価 | [修正循環・責任材料](repair-loop-and-responsibility-material.md) |
| 実地評価の設計 | 旧版の評価方法。v2 では提供していない | [実地評価・除去比較](field-evaluation-and-ablation.md) |
| 今後収集する標本の取り込み | 旧版の手順。v2 では提供していない。評価方針は草案 | [取り込みの条件](field-sample-intake.md)と[評価方針の草案](field-evaluation-policy-draft-2026-08-28.md) |
| 成果の評価 | 評価の仕組みを実装済み。実際の参加者や成果はなし | [運用成果評価](operational-outcome-evaluation.md) |
| 運用への移行 | 内部向けに実装済み。運用に適しているかは未確認。切り替えも未実施 | [運用適格性と移行](operational-qualification-and-transition.md) |
| 安全な運用の条件 | 内部の整合性を調べる機能を実装済み。安全性は未判定 | [安全に運用できる範囲](secure-operation-boundary.md)（英語） |
| 工学上の規則の管理 | 候補。実行時の権限は `none` | [工学規則集の統治](engineering-rule-pack-governance.md) |

## 証拠・監査記録

各記録から分かるのは、そこに記された版を、その環境で、その日に調べた結果まで。いまのコードと比較するときは、記録にあるコミットやソースコードのハッシュ値を確かめる。

| 記録 | 確認できること |
| --- | --- |
| [公開文書の監査、2026-08-27](audits/public-document-audit-2026-08-27.md) | 統合前に点検した説明の構成、日本語、文書間のリンク、仕様の範囲と手元での検証結果 |
| [方向拘束監査の統合、2026-08-23](audits/direction-binding-integration-2026-08-23.md) | 1.1.0 のソースコード、配布物、登録した事例、GitHub での統合結果 |
| [リポジトリの統一、2026-08-24](repository-unification-2026-08-24.md)（英語） | 移管前のリポジトリの識別情報と転送の範囲 |
| [移管後の確認、2026-08-24](audits/repository-transfer-observation-2026-08-24.md)（英語） | 移管後に改めて調べた結果 |
| [v1.0.0 正式採用時の監査、2026-07-17](audits/canonicalization-audit-v1.0.0-2026-07-17.md)（英語） | 1.0.0 を正式採用した際の根拠。1.1.0 については別途確認が必要 |
| [v1.0.0 公開時の記録、2026-07-17](audits/public-snapshot-v1.0.0-2026-07-17.md)（英語） | 1.0.0 の公開時点で使えた機能とその仕様 |
| [試作全体の評価、2026-07-11](audits/semantic-guard-full-evaluation-2026-07-11.md) | 公開用に整理した当時の試作の評価 |
| [影響度と実行順、2026-07-16](impact-and-execution-order-2026-07-16.md)（英語） | 候補を検討していた時点での優先順位 |

旧版の検証基準が定める各項目の正式な状態は、[`validation/verification-source.json`](https://github.com/mait2355n/repository-tests/blob/c2c3db7589007522e728b22ebb7494de073154ee/criterion-loom/history/v1/validation/verification-source.json)で確認する。
日付付きの報告書は当時の状況をまとめたものだ。`active_draft` にはその後の観測結果がすべて反映されているわけではない。1.1.0 の検証結果を現在の版にも適用できるかは、改めて確かめる必要がある。

## 試作・履歴

- [原点要求](prototypes/origin-requirement.md)の `OR-01` から `OR-03` は、試作と同じ場所に置かれているが、現在もプロジェクトの目的を定める正式な基準である。この扱いは、同じ場所にあるほかの試作には及ばない。
- [正式採用の判断、2026-07-17](canonical-promotion-decision.md)（英語）には、1.0.0 を正式採用した理由と、その時点では裏付けられなかったことが記されている。
- [要求関係監査の設計、2026-07-12](prototypes/requirement-relation-audit-charter-2026-07-12.md)（英語）は、v1 で機能の一部を正式に採用する前の設計案。
- [立証義務保証グラフの設計、2026-07-16](prototypes/proof-obligation-assurance-graph-charter-2026-07-16.md)と[検証台帳の完全性に関する設計、2026-07-16](prototypes/verification-register-completeness-charter-2026-07-16.md)（いずれも英語）は、公開機能としての採用が決まっていない案。
- [0.1.0 から 1.0.0 への移行](migration-v0.1.0-to-v1.0.0.md)（英語）は、仕様がどう変わったか、旧版をどう呼び出すか、旧コマンドを新版の別名として使えない理由を説明している。
- [移行時の対応表](https://github.com/mait2355n/criterion-loom/blob/3eb82ff54ac0015706d13cbfd722a10bfe8a0ffb/migration/migration-map.md)（英語）には、何を維持し、置き換え、保管し、あるいは延期したかが記されている。
- [`legacy/semantic-guard-v0.1.0/`](https://github.com/mait2355n/criterion-loom/tree/3eb82ff54ac0015706d13cbfd722a10bfe8a0ffb/legacy/semantic-guard-v0.1.0/) は公開用に修復した旧版の保管先。修復前の内容をたどるための Git の参照先は目録にある。

過去の GitHub URL には当時の所有者名を残している。リポジトリ ID の対応と転送の範囲は、[リポジトリの統一記録](repository-unification-2026-08-24.md)（英語）を参照。

## 状態と同一性の記法

「状態」は各資料の使い道を示す。二つの記録が同じ対象を指しているかを調べるときは、次の表なら `・` の右側の UUID を照合する。別の仕様で `entity_id` が定められている場合は、その仕様に従って識別子を比べる。表示名、保存先、役割、内容のハッシュ値が一致するだけでは、同じ対象とは断定できない。

| 状態 | 該当する資料と識別子 | 読み方 |
| --- | --- | --- |
| `current` | プロジェクト概要と公開仕様（`canonical current・11c55966-ff12-50b9-b069-7bec6ed37cc4`） | 現行版で正式に使える範囲を示す。実務での有効性や人による受理は別に確かめる。 |
| `reference` | `direction-binding-audit.md` と日付のない仕様書・設計書（`direction-binding public slice・245dad95-accf-581c-8b0a-ae1c1f557de4`） | 意図した意味と制約を説明する。記述と食い違う場合はスキーマと検証済みの挙動を優先する。 |
| `evidence` | `docs/audits/` と別に保管している旧版の検証記録 | 記録された対象、ソースコードのハッシュ値、環境、観測時点に限って参照する。 |
| `archive` | 旧版や廃止した仕様の資料（`publication-repaired legacy archive・3fd59352-b0d9-58f6-8279-9309c8960631`） | 履歴の確認や版の比較に使う。Git に原本を残し、公開用の修復箇所を明示している。現行版の代用や正誤の判定には使わない。 |
| `experimental` | `docs/prototypes/` のうち `origin-requirement.md` を除く設計書（`candidate_ref: local vnext candidate・32646741-8cec-5fe3-b9f3-2971a8a787f0`） | 検討中の案。正式採用や移行が決まったとはみなさない。 |
| `local-only` | 方向拘束監査のソース対応表にある手元の資料（`derived_from: local feature source snapshot・2b62dfa0-6d90-5c31-ae2d-34ec55c94895`） | 公式リポジトリの外にある。統合できるのは明示的に選び、ハッシュ値で内容を特定したソースだけ。ディレクトリ全体の複写は認められていない。 |

`canonical current・11c55966-ff12-50b9-b069-7bec6ed37cc4` が指すのは、このプロジェクトが現在採用している基準である。GitHub 上のリポジトリ自体には、別の識別子 `canonical repository object・51d473df-7d86-466d-a9f4-47a01ff70d44` がある。

## 参加・保守

- [変更の提案](../CONTRIBUTING.md)（英語）
- [利用上の相談](../SUPPORT.md)（英語）
- [セキュリティ方針](../SECURITY.md)（英語）
- [行動規範](../CODE_OF_CONDUCT.md)（英語）
- [変更履歴](../CHANGELOG.md)（英語）
- [MIT License](../LICENSE)（英語）

成果の受理、差し戻し、保留、棄却は人が決める。残るリスクを引き受けるか、方針を採用するか、運用を切り替えるかも人の判断に委ねる。
