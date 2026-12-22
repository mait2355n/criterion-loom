# Criterion Loom の導入と使い方

[日本語の概要](../README.ja.md) · [English](getting-started.md) · [MCP の入出力](../skills/semantic-implementation/references/mcp-contract.md)

## 1. セットアップと検証

### コマンドを入れて使う

Git と uv を用意し、[インストール手順](../README.ja.md#インストール)に従う。`semantic-guard` と `semantic-guard-mcp` が使えるようになる。コマンドの場所は `uv tool dir --bin` で確認できる。

`semantic-guard --version` で版を表示できる。導入したファイルを確かめるには `semantic-guard verify` を実行する。スキーマと Lean の原稿を調べ、共通語彙8件の SHA-256 を同梱の `work-vocabulary.lock.json` と照合する。Lean のコンパイル、回帰試験、外部からの取得は行わない。

全体の `ok` が `true` なら構成確認は成功。`kernel.work_vocabulary.module_count` は照合できた件数で、正常なら `8` になる。ロックファイルの欠落や原稿の不一致があれば終了コードは `1` になり、`kernel.work_vocabulary.errors` に理由が出る。照合で分かるのは手元の記録との一致まで。配布元を確かめるには別に出所を確認する。

### 追加機能

日本語の形態素解析を使う場合は、通常のインストールの代わりに次を実行する。

```sh
uv tool install --python 3.13 "semantic-guard[nlp-ja] @ git+https://github.com/mait2355n/criterion-loom.git@v3.0.0"
```

係り受け解析も使う場合は `[nlp-ja,nlp-ja-dependency]` に替える。すでに uv で導入したツールの構成を変更するときは `uv tool install` に `--reinstall` を加える。判断履歴の形式検査には Lean 4.36.0 と付属の Lake を用意する。

### ソースを手元に置いて使う

スキルや入力例をまとめて使う場合は、このリポジトリだけを取得する。

```sh
git clone --branch v3.0.0 https://github.com/mait2355n/criterion-loom.git
cd criterion-loom
uv sync --locked --python 3.13
uv run --locked semantic-guard --version
```

以下の `uv run --locked` で始まる例はリポジトリの直下で実行する。ツールとしてインストール済みなら、その例の `semantic-guard` から後ろを直接実行できる。入力ファイルには実際の保存先を指定する。

### 終了コード

| 終了コード | 意味 |
| --- | --- |
| `0` | 既定では、監査結果が出れば `block` でも `0`。判定は JSON の `disposition` で確認する |
| `1` | 実行時失敗（`verify` 不合格や `kernel-build` 利用不可など） |
| `2` | 引数不正、壊れた JSON、改ざん済みレシート、認識論的不変条件違反 |
| `3` | 監査 JSON 出力完了かつ `disposition` が `--fail-on`（`warn` / `block`）に到達 |

<a id="cli"></a>

## 2. 単一 CLI（`semantic-guard`）

```sh
# 仕様・要求・方向拘束監査
uv run --locked --extra nlp-ja semantic-guard spec --mode direction_binding \
  --text '横一列で、Aの次の項目はどれですか？' --morphology sudachi --fail-on warn

# 計画書を plan.md に保存した場合の計画監査と、作業中の差分の監査
uv run --locked semantic-guard plan --file plan.md
uv run --locked semantic-guard change --repo-root . --scope src/ --scope docs/
```

### 実行記録を渡す

空の作業ディレクトリで、まず導入したコマンドの版を調べ、その記録を完了報告と一緒に監査する。

```sh
semantic-guard exec --out receipt.json -- semantic-guard --version
semantic-guard completion --text "導入した版を確認した。" --receipt receipt.json --require-receipt
```

`obligations` から `ob.completion.observed-execution` を探す。有効な成功記録があると `state` は `satisfied` になる。実行の裏付けがあっても、どの版が必要だったかなど報告の内容に不足があれば全体の判定は `block` になり得る。

`--` に続くコマンドは実際に実行される。記録には作業場所、引数、出力の抜粋が入るため、外部に渡す前に内容を確認する。

Git リポジトリで実行したコマンドの記録なら、`completion` に `--expected-sha` を付けて、照合したいコミットのハッシュ値を省略せずに指定できる。記録の `git_head_sha` と一致しなければ、判定は `block` になる。コミットが同じでも、実行時に未コミットの変更があると、どの変更を含めて検査したかは確定できない。

### 方向の指定を比べる

形態素解析を導入した環境で、次の二つの文を比べる。

```sh
semantic-guard spec --mode direction_binding --morphology sudachi --text "横一列で、Aの次の項目はどれですか？"
semantic-guard spec --mode direction_binding --morphology sudachi --text "横一列を左から右へ辿るとき、Aの次の項目はどれですか？"
```

一つ目では向きの指定を見つけられず、判定は `warn` となる。`findings[].spans` で、どの部分が対象になったかを確かめられる。二つ目では「左から右へ」が結び付き、この検査は `pass` になる。指定された向きがその問題に適しているかは別途判断する。

### 方向の判定を保留した場合

「横一列を『左から右へ』辿るとき、Aの次の項目はどれですか？」では、括弧の使い方によって読みが分かれる。
CLI の `spec --mode direction_binding` と MCP の `audit_spec` は、保留理由を `unknowns[].reason` に残す。
該当する原文は、`metadata.unknown_id` がその `unknown_id` と一致する `evidence` の項目に入る。次はその抜粋。

```json
{
  "span": {
    "start": 0,
    "end": 29,
    "excerpt": "横一列を『左から右へ』辿るとき、Aの次の項目はどれですか？"
  },
  "metadata": {"unknown_id": "unknown.direction.indeterminate"}
}
```

位置は正規化前の本文の先頭を 0 とする Unicode 符号位置で、`end` は範囲に含めない。同じ文が二度出れば、別々の位置を返す。
本文中の該当箇所を特定できない場合は、抜粋を付けない。補足だけに現れる問いや文書全体を代用しない。

この保留は `warn` で、方向の有無は未確定のまま。原文は方向を確定する根拠に数えない。
`unknowns[].owner` は `unassigned`、`human_decisions_required` は空で、解釈の仕方や次の行動は指定しない。
監査の最終受入は引き続き `pending` となる。

### 主張と利用先を確かめる

「提案pを採る。提案qを採る。二つ目の決定を撤回する。」と書かれていたら、どちらの決定が残るか。
`claim_scope` には、この日本語をそのまま渡せる。

Lean 4.36.0 を用意し、リポジトリの直下で次のコマンドを実行する。
`kernel-build` は実行ファイルを作って保存する。`elan` で導入した場合は `~/.elan` または `ELAN_HOME` に指定した場所を参照する。

```sh
uv run --locked semantic-guard kernel-build
uv run --locked semantic-guard claims --kind claim_scope --text '提案pを採る。提案qを採る。二つ目の決定を撤回する。'
```

MCP の `audit_claims` には次の引数を渡す。

```json
{
  "kind": "claim_scope",
  "payload": {"text": "提案pを採る。提案qを採る。二つ目の決定を撤回する。"}
}
```

`evidence` の各項目は `tier` で見分ける。

| `tier` | 読む欄 | この例で分かること |
| --- | --- | --- |
| `nlp_signal` | `metadata.reviews[0].frames` | 日本語の解析規則が二つの採用と一つの撤回を拾う。最後の `ordinal` は `2`。 |
| `formal_lean` | `metadata.kernel_output.reviews[0]` | その読み方で履歴をたどると、`slots` で `p` が `current`、`q` が `withdrawn` になる。 |

`decisions` で `q` の `sign` は `null` になる。`assessments` では `verdict="unknown"`、`reasons=["withdrawn"]` となる。
採用を撤回しただけで、不採用の判断は生じない。

### 番号と案名が食い違うとき

```sh
uv run --locked semantic-guard claims --kind claim_scope --text '提案pを採る。提案qを採る。提案rを採る。二つ目の提案pを撤回する。'
```

「二つ目」は q、案名は p を指す。原文にこの食い違いがあるので結果は `warn` になる。
`metadata.kernel_output.reviews[0]` の `links[3].basis` に両方の参照先が残り、どの採用も取り消されない。
原文の「二つ目」は判断を1から数える。`basis` の番号は、引用なども含む `nlp_signal` の `metadata.reviews[0].frames` を0から数える。

| 案 | `assessments[].verdict` | `reasons` | `basis` |
| --- | --- | --- | --- |
| p | `held` | `["differentMatter"]` | `[0, 3]` |
| q | `held` | `["differentMatter"]` | `[1, 3]` |
| r | `accepted` | `[]` | `[2]` |

共通語彙の採否規則は、同じ話者について、案と文案（`target_kind`）、識別子（`subject`）、版（`version`）、明記された用途（`purpose`）を区別して使う。
たとえば「文案pを採る」「表紙には提案pを採る」は、用途を限らない提案pの採用欄には移さない。版の `0` は版の指定がないことを表す。
対象の同一性や話者の本人性、実行権限はこの検査では確定しない。

| 発言や資料の状態 | 結果の読み方 |
| --- | --- |
| 「提案pを保留する」 | `held` と `explicit_hold`。本人が保留を表明したと読める。履歴の照合は `pass` になり得る。 |
| 「一つ目の決定を保留に訂正する」 | 一件目の判断を保留に改める。この訂正を撤回しても訂正前の採用は復活しない。 |
| 「やっぱり後のほうはナシで」 | `held` と `unresolved`。何を変えるか読み取れず確認が要る。 |
| 同じ対象に採用と不採用が残る | `conflict`。両方の根拠を残す。 |
| 資料の続きが未読 | `{"text":"提案pを採る。","through_end":false}` を渡すと `unconfirmed` になり、履歴だけが残る。注釈つきなら各 `reviews[]` に指定する。 |

`through_end` を省くと、渡した本文の末尾までを対象に判定する。外部の資料がすべて揃っているかは別途確認する。

### 原文と注釈を照合する

[同じ発言に注釈を付けた例](../skills/semantic-implementation/examples/withdrawal.json)でも試せる。

```sh
uv run --locked semantic-guard claims --kind claim_scope --file skills/semantic-implementation/examples/withdrawal.json
```

原文の全体から発言を読み直し、順番、引用範囲、話者の扱い、操作、対象、採否、版、番号などを注釈と照合する。
同じ話者が続く場合、資料をまたいだ前置きや後から付けた条件も読む。

`subjects` は要約欄 `decisions` に表示する対象を選ぶ。例の `subjects` を `[]` にすると要約は空になるが、詳細欄 `assessments` には p の採用と q の撤回が残る。要約に出さない対象も原文と照合する。

| 試す変更 | 結果 |
| --- | --- |
| 原文は「二つ目」のまま、最後の注釈の `ordinal` だけを `1` にする | `block`。`claim_scope.source_mismatch` が出る。食い違った注釈での履歴の計算は行わない。 |
| 原文だけを入力し、末尾を「一つ目の決定を撤回する。」に替える | `p` の決定を撤回し、`q` の支持が残る。 |
| 原文だけを入力し、末尾を「やっぱり後のほうはナシで。」に替える | `warn`。どの判断をどう変えるかは保留する。 |

最初の例では `nlp_signal` の `metadata.issues` に `field="ordinal"`、`expected=2`、`supplied=1` が残る。
`start=14`、`stop=26` は原文の三文目に当たる。文字位置は Unicode の符号位置を 0 から数え、末尾の `stop` は含めない。

この読み取りは `p` や `plan-2` のような英数字の識別子を使った日本語の採否表現に対応する。単純な採否・保留・撤回・訂正は、別の規則でも語句を照合する。全体をこの規則で照合できた履歴の番号は `metadata.literal_reviews` に残る。
読み方の妥当性、話者の本人性、元の記録に欠落がないかは別に確かめる。`events` 形式の履歴と `production` には従来どおり構造化した入力を渡す。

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

- `claim_scope` の `--text` は日本語の採否文と JSON オブジェクトに対応する。ファイルと標準入力は UTF-8 の JSON オブジェクトを読む。標準入力を使うときは `--file` と `--text` を両方省く。`--file -` は `-` という名前のファイルを開く。
- MCP では `kind` と `payload` を渡す。`payload` には `{"text":"提案pを採る。"}` か、目的に合う JSON ファイルの中身を入れる。付属スキルの `examples/` に各例がある。
- 日本語原文は1資料1,200文字まで。注釈形式は合計8,192文字、64資料、32件の検査までで、1件あたり発言と対象をそれぞれ128件まで指定できる。入力形式の誤りや上限超過では CLI が終了コード `2` を返す。

`ob.claim-scope.formal-check` が `unproved` なら `reason` を見る。`source_check_withheld` は注釈が原文と食い違ったか、照合しきれずに計算を見送った場合。`formal_kernel_unavailable` は Lean を使えない場合、`kernel_execution_failed` は計算が失敗した場合に出る。

`production` は Lean の起動前に[入力の12項目](../skills/semantic-implementation/references/production.md#preparing-another-input)とその中身を調べる。未使用の一覧には `[]`、条件を比較しないときの `chain` には `null` を指定する。

| 結果 | 次に確認すること |
|---|---|
| CLI が終了コード `2` を返す、または MCP が入力エラーを返す | `production.parents[0]` のように示された欄と型を確認する。添字は 0 から数える。 |
| `formal_kernel_unavailable` | Lean の導入状況や利用可能なカーネルを確認する。 |
| `kernel_execution_failed` | 処理が失敗したか必要な応答を得られなかった。付属例で実行環境を確認する。 |

後の2つは `warn` となり、形式検査は `unproved` のまま残る。出所の共有などを示す通常の警告には `formal_lean` の根拠がある。
終了コードだけでは検査の成否を区別できない。`--fail-on warn` を付けると、警告または停止の判定では JSON の出力後に `3` で終了する。

### 変更が及ぶ工程をたどる

```sh
uv run --locked semantic-guard claims --kind invalidation --text '{"edges":[["spec","plan"],["plan","diff"]],"changed":["spec"]}'
```

`governance.invalidated_targets` に `spec`、`plan`、`diff` が含まれる。
Lean が使えない場合も Python が依存先を列挙する。そのとき `ob.invalidation.formal-proof` は `unproved` となる。

<a id="review"></a>

### 査読を依頼する前に

別の AI に計画を読ませるときは、まず送信内容を手元で確かめる。次の JSON を UTF-8 の `review-input.json` に保存する。`phase` は点検する工程、`candidate` は査読してほしい本文を表す。

```json
{
  "phase": "audit_plan",
  "candidate": "保存処理を実装し、失敗時の挙動を確認する。"
}
```

```sh
semantic-guard review --action plan --file review-input.json
```

`command` に予定のコマンド、`prompt` に査読先へ渡す内容が出る。`execution_status` が `dry_run` で `executed` が `false` なら、外部の査読処理は動いていない。このときの `valid=false` は、まだ返答がないために出る。計画の良否を示す値ではない。

実行する場合は、選んだ査読先の CLI を利用できる環境で、本文や付記を送ってよいことを確かめてから、上の `--action plan` を `--action run --execute` に替える。既定は `codex`。Claude を使うときは準備と実行の両方で `--backend claude` を指定する。`valid=true` なら `review` に返答がある。終了コードが `0` でも、返答が読めない場合は `execution_status` と `errors` を確認する。

MCP の `independent_review` では、下見に `action="plan"` を使う。非同期で実行するときは `action="start"` と `execute=true` を一緒に渡す。以前の呼び出しで `start` だけを指定していた場合は、送信してよい依頼だけに `execute` を加える。

`execute` を省くか `false` にすると、`state="input_error"`、`job_id=null` が返り、ジョブは作成されない。値には JSON の真偽値を使う。起動したら[同じサーバーから結果を取得する](../skills/semantic-implementation/references/mcp-contract.md#independent-review)。返答は `authority="candidate_only"` の助言として扱う。

<a id="mcp"></a>

## 3. エージェント別の MCP・Skill 接続

単一サーバー `semantic-guard-mcp`（stdio、8 ツール）と付属スキル [skills/semantic-implementation/](../skills/semantic-implementation/SKILL.md) を組み合わせて使う。`skills/semantic-implementation/agents/openai.yaml` は Codex 用のメタデータで、MCP サーバー名 `semantic_guard` を参照する。

ツールとしてインストールした場合は `semantic-guard-mcp` を標準入出力で起動する。端末以外のクライアントで実行ファイルを見つけられない場合は、`uv tool dir --bin` に表示されるディレクトリから絶対パスを指定する。

```toml
[mcp_servers.semantic_guard]
command = "semantic-guard-mcp"
args = []
required = false
```

以下はソースから起動する場合の設定例。上の方式とどちらか一方を選び、パスを手元のものに替える。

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
| `independent_review` | 隔離 LLM 査読（`codex` / `claude` のみ、`command` は MCP 拒否、[送信前の確認は `plan`](#review)、常に `authority="candidate_only"`） |
| `acceptance_packet` | 人間最終判断パケットの生成・検証・v2 スキーマ取得 |

- `audit_change` の `repo_root` と `independent_review` の `working_directory` は、MCP サーバーの cwd または `SEMANTIC_GUARD_WORKDIR_ROOTS` 配下に限定される（シンボリックリンク解決後に判定）。
- 機密ディレクトリを `SEMANTIC_GUARD_WORKDIR_ROOTS` やサーバー cwd に入れない。
- `independent_review` の `backend="command"` は任意プロセス起動のため CLI（`semantic-guard review --backend command ...`）専用で、MCP からは常に拒否される。

## 5. 信頼階層と不変条件

- `observed_tool` / `observed_git` / `formal_lean` を要求する義務は、`self_report` / `llm_candidate` / `nlp_signal` / `structured_doc` では満たせない。
- 監査エンジンと受入パケット生成（`acceptance_packet(action="build")`）は、常に `acceptance.status="pending"` / `final_human_decision.status="pending"` を保つ。
- 日本語方向拘束監査は BOM や語中不可視文字（ZWSP 等）を正規化してから形態素解析し、公開スパンは原文座標へ復元する。
- 旧 `0.1.0` のバイト完全な履歴は Git タグ `v0.1.0` に保存されている。

## 旧版からの変更

`verify --fixtures` と `verify --metamorphic` は[開発用の回帰試験](https://github.com/mait2355n/repository-tests/tree/main/criterion-loom)に移った。旧指定は `regression_suite_moved` と移転先を返し、終了コードは `2` になる。導入先の構成を確かめる場合は `semantic-guard verify` を使う。開発時の試験と利用者向けの確認は目的が異なる。

[移行経緯と継承した原則](v2-migration-and-preserved-principles.md)
