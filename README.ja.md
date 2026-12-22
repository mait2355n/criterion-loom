# Criterion Loom

[English](README.md) · [導入と使い方](docs/local-integration.md) · [文書一覧](docs/README.ja.md)

[![CI](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

AI から「テストは通った」と報告があっても、その一言だけでは、どのコミットで何を実行したのか分からない。

Criterion Loom は、AI の完了報告を実行記録と照らし合わせる。どのコマンドを実行し、どんな結果が出たかを確認できる。レビュー中のコミットを指定すれば、テストを実行したときのコミットと一致するかも分かる。

要求の曖昧な箇所や、Git の差分に含まれる予定外の変更も調べられる。指摘とその根拠は JSON で返す。

3.0.0 では、[Python で要求と仕様の条件を比較](docs/advisory-evidence.md)できる。条件を式で渡すと、仕様が余分に通す場合と、要求を満たすのに退ける場合が分かる。CLI、MCP の8ツール、監査記録の形式は従来どおり。

## インストール

[uv](https://docs.astral.sh/uv/getting-started/installation/) と Git を用意し、次のコマンドで Criterion Loom 3.0.0 をインストールする。Python 3.11 以上に対応している。ここでは 3.13 を使う。

```sh
uv tool install --python 3.13 git+https://github.com/mait2355n/criterion-loom.git@v3.0.0
```

専用の環境に、端末で使う `semantic-guard` と、AI クライアントから呼び出す `semantic-guard-mcp` が入る。次の例は Lean や日本語辞書、LLM のアカウントがなくても試せる。ほかのリポジトリを取得する必要もない。

端末でコマンドが見つからないときは、`uv tool update-shell` を実行して端末を開き直す。インストール済みのツールは `uv tool list` で確認できる。

## 最初の例

`--require-receipt` を付けると、完了報告の裏付けに実行記録が必要になる。ここでは、あえて報告文だけを渡してみよう。

```sh
semantic-guard completion --text "作業は完了した。" --require-receipt
```

出力された JSON のうち、まず次の 3 項目を見る。

| 項目 | この例での値 | 読み方 |
|---|---|---|
| `disposition` | `block` | 完了を裏付ける記録が足りない。実際に作業を終えたかどうかは、この報告だけでは分からない。 |
| `findings` | 指摘の一覧 | 必須の実行記録が添えられていないことなど、判定の理由が分かる。 |
| `acceptance.status` | `pending` | 成果を受け入れるかどうかは、人が判断する。 |

この例の判定は `block` だが、終了コードは `0` になる。既定では、監査結果を出力できればコマンドは正常に終了するためだ。末尾に `--fail-on block` を加えると、判定が `block` のときに終了コード `3` を返す。

[実行記録を添えた例](docs/local-integration.md#実行記録を渡す)では、コマンドを実行したことを確認できる。それでも、完了の条件を満たしたかどうかが報告から読み取れない場合は、判定が `block` になることがある。

`pass` は、今回適用した規則の範囲では作業を止める理由が見つからなかったという意味だ。原文の解釈や報告の真偽は別に確かめる必要がある。

## 目的別の使い方

| したいこと | 手順と実行例 |
|---|---|
| コマンドの実行結果を記録し、完了報告と照らし合わせる | [実行記録を渡す](docs/local-integration.md#実行記録を渡す) |
| 要求や計画を点検したり、Git の変更範囲を確かめたりする | [コマンドの使い方](docs/local-integration.md#cli) |
| 別の AI に査読を頼む前に、送る内容を確かめる | [送信前の確認と結果の読み方](docs/local-integration.md#review) |
| 「A の次」を探すとき、指示文に左右の指定があるか調べる | [方向の指定を比べる](docs/local-integration.md#方向の指定を比べる) |
| どの提案を採用し、どの決定を撤回・訂正したかを原文と照合する | [判断の履歴と資料の出所](docs/local-integration.md#主張と利用先を確かめる) |
| Codex などから 8 つの MCP ツールを使う | [MCP の設定](docs/local-integration.md#mcp) · [付属スキル](skills/semantic-implementation/) |

日本語の形態素解析や係り受け解析を使う場合は、インストール時に[追加機能](docs/local-integration.md#追加機能)を指定する。形態素解析には `nlp-ja`、係り受け解析には `nlp-ja-dependency` を使う。判断の履歴を形式的に検査するには Lean 4.36.0 が必要になる。

[方向の判定を保留した場合](docs/local-integration.md#方向の判定を保留した場合)は、`unknowns` に理由が残る。該当箇所を特定できたときは、`evidence[].span` で原文と位置も確認できる。位置は原文の先頭を 0 として Unicode のコードポイントで数え、終端は範囲に含めない。保留した箇所をどう扱うかは利用者が決める。

## 更新とアンインストール

[インストール](#インストール)の例では、末尾の `@v3.0.0` で版を固定している。更新するときは、`@` の後ろを[リリース一覧](https://github.com/mait2355n/criterion-loom/releases)にある目的のタグに書き換え、`uv tool install` に `--reinstall` を加えて実行する。[追加機能](docs/local-integration.md#追加機能)を使っている場合は、更新時にも同じ機能を指定する。

インストールしたバージョンは `semantic-guard --version` で確認できる。ファイルが揃っているか調べるには `semantic-guard verify` を使う。スキーマと Lean のファイル構成を点検し、同梱した[共通語彙](https://github.com/mait2355n/work-vocabulary)の 8 モジュールを[記録されたハッシュ値](work-vocabulary.lock.json)と照合する。普段使うときに開発用の試験を実行する必要はない。

アンインストールするには `uv tool uninstall semantic-guard` を実行する。

## 関連資料

[旧版からの移行](docs/v2-migration-and-preserved-principles.md) · [試験と開発の手順](CONTRIBUTING.md) · [利用上の相談](SUPPORT.md) · [セキュリティの報告](SECURITY.md) · [MIT License](LICENSE)
