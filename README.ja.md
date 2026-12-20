# Criterion Loom

[English](README.md) · [導入と使い方](docs/local-integration.md) · [文書一覧](docs/README.ja.md)

[![CI](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mait2355n/criterion-loom/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

AIから「作業が終わった」と報告されたとき、実行記録はあるか、検査した版と手元の版は同じかを調べられる。Criterion Loom は、要求の曖昧な箇所や、Git の変更が予定した範囲を越えていないかも確認できる。結果は根拠を辿れる JSON で返る。

## インストール

[uv](https://docs.astral.sh/uv/getting-started/installation/) と Git があれば、次の1行で GitHub の開発版を専用の環境にインストールできる。Python 3.11 以上に対応し、この例では 3.13 を使う。

```sh
uv tool install --python 3.13 git+https://github.com/mait2355n/criterion-loom.git
```

端末で使う `semantic-guard` と、AI クライアントから呼び出す `semantic-guard-mcp` が入る。下の例に Lean、日本語辞書、LLM の契約、ほかのリポジトリの取得は不要。

コマンドが見つからない場合は `uv tool update-shell` を実行して端末を開き直す。導入先を確認したいときは `uv tool list` を使う。

## 最初の例

実行記録を必須にして、報告文だけを渡してみる。

```sh
semantic-guard completion --text "作業は完了した。" --require-receipt
```

この例では記録を添えていないため、結果に次の項目が出る。

| 項目 | 値 | 読み方 |
|---|---|---|
| `disposition` | `block` | 完了の裏付けが足りない。実際に作業をしたかは、この文だけでは決まらない。 |
| `findings` | 指摘の一覧 | 必須の記録がない理由などを確認できる。 |
| `acceptance.status` | `pending` | 受け入れるかどうかは人が決める。 |

既定では、監査結果を出力できれば終了コードは `0`。判定が `block` のときに処理を止めたい場合は、末尾に `--fail-on block` を加えると終了コードが `3` になる。

## やりたいことから選ぶ

| やりたいこと | 入口 |
|---|---|
| 実際のコマンドと結果を記録し、完了報告と照らす | [実行記録と完了監査](docs/local-integration.md#実行記録を渡す) |
| 要求や計画を点検する、Git の変更範囲を確かめる | [CLI での監査](docs/local-integration.md#cli) |
| 別の AI に査読を頼む前に、送る内容を確かめる | [査読の準備と結果の読み方](docs/local-integration.md#review) |
| 日本語で指示した方向や順序の読みを調べる | [保留になった箇所の原文と位置](docs/local-integration.md#方向の判定を保留した場合) |
| 採用・撤回・訂正を原文と照合する | [判断の履歴と共通の出所](docs/local-integration.md#主張と利用先を確かめる) |
| Codex などから8つの機能を使う | [MCP の設定](docs/local-integration.md#mcp) · [付属スキル](skills/semantic-implementation/) |

方向の形態素解析には `nlp-ja`、係り受け解析には `nlp-ja-dependency` を使う。判断の履歴を形式的に検査する場合は Lean 4.36.0 が必要。準備方法は[追加機能](docs/local-integration.md#追加機能)にまとめた。

方向が定まらない場合、`unknowns` に理由を、対応する `evidence[].span` に原文と位置を残す。位置は先頭を0とし、終端を含めず Unicode のコードポイントで数える。保留後の扱いは受け手に委ねる。

## 更新と取り外し

上の方法でインストールした場合、更新は `uv tool upgrade semantic-guard`、削除は `uv tool uninstall semantic-guard`。導入したファイルを点検したいときは `semantic-guard verify` でスキーマ、Lean のファイル構成、共通語彙8件と同梱の記録との一致を確認できる。普段の利用に試験の実行は必要ない。

## 関連資料

[共通語彙](https://github.com/mait2355n/work-vocabulary)のうち必要な8モジュールを同梱している。[採用した版](work-vocabulary.lock.json)と[試験・開発手順](CONTRIBUTING.md)は個別に確認できる。旧版からの変更は[移行案内](docs/v2-migration-and-preserved-principles.md)を参照。

監査結果の `pass` は、調べた規則で停止条件が見つからなかったことを表す。原文の解釈、報告の真偽、人による受理は区別する。

[利用上の相談](SUPPORT.md) · [セキュリティの報告](SECURITY.md) · [MIT License](LICENSE)
