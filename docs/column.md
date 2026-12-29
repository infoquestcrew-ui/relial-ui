# 採用コラムの運用

[確認用のコラム一覧](https://infoquestcrew-ui.github.io/relial-ui/column/) ／ [テスト・公開の実行画面](https://github.com/infoquestcrew-ui/relial-ui/actions/workflows/column.yml)

**確認用の HTML をエックスサーバーにコピーしないでください。** 確認用には検索除けの `noindex` が入ります。公開には下記の `publish` を使います。リポジトリと確認用サイトは公開されており、下書きもURLを知る人は読めます。機密情報は入れないでください。

## 1. 記事を追加して確認する

Codex に原稿と出典を添えて、次のように依頼できます。

> 建設の採用コラムにこの原稿を下書きで追加してください。公開予定日は○年○月○日です。確認用ページを再生成し、原稿と一緒に main へ反映してください。本番には送信しないでください。

数分後に確認用のコラム一覧を開き、見出し、日付、出典、相談先を確認します。修正時も原稿を直して確認用を再生成します。HTML を直接編集すると、次の生成時に上書きされます。

## 2. 承認する

確認が終わったら、Codex に「○○の記事だけを approved にしてください。公開日は○年○月○日、更新日は○年○月○日です。確認用を再生成して main に反映し、テスト実行までお願いします」と依頼できます。

- `draft` は下書きです。確認用にだけ表示されます。
- `approved` は承認済みです。公開日が日本時間の今日以前なら、次の公開操作の対象です。
- 承認だけでは本番に送られません。定期実行は停止中です。

## 3. テストして公開する

1. 上の「テスト・公開の実行画面」で **Run workflow** を押します。ブランチは **main** を選びます。
2. **test** を選んで実行し、実行結果を開きます。「公開対象の抽出・リンク検査・ファイル一覧」で意図した記事だけが対象か確認します。全公開記事と一覧、専用CSS、サイトマップが毎回対象になります。対象が0件のときはファイルも0件です。
3. 「FTPSの接続・ログイン確認」で接続・証明書検証とログインの成功を確認します。テストではサーバーに書き込みません。失敗した場合は公開に進まず、表示されたエラーを確認してください。
4. 本番に反映する日に同じ画面で **main** と **publish** を選んで実行します。テスト後に日付や原稿が変わったら先に再テストしてください。完了後、本番の `/column/` と対象の記事を確認します。

公開対象が0件の場合、公開処理は接続前に止まります。公開済みの記事を下書きに戻す、原稿を消す、URLを変えるといった操作でサーバー上の旧ファイルは削除されません。取り下げが必要なときはサーバー管理者に相談してください。

## 原稿を直接編集する場合

[建設の原稿例](../content/column/construction/site-manager-job-posting.md) を参考に `content/column/<カテゴリ>/<スラッグ>.md` を追加します。スラッグは記事のURL末尾で、半角英小文字・数字と区切りのハイフンを使います。

```markdown
---
title: 現場の魅力を求人票で伝えるには
description: 現場の責任者から話を聞き、応募者に伝えるまでの手順を紹介します。
category: construction
slug: job-posting-tips
publish_date: 2027-01-15
updated_date: 2027-01-15
status: draft
sources:
  - title: RELIAL株式会社「業種特化の採用支援サービス」建設
    url: recruitment-support.html#industry-construction
---

導入文をここに書きます。

## 現場の責任者に聞くこと

本文をここに書きます。
```

- `title` は記事名、`description` は一覧や検索結果に使う短い紹介文です。`publish_date` は公開日、`updated_date` は更新日です。初回は同じ日付で構いません。
- 本文の `## 見出し` が目次になります。最低1つ入れます。小見出しは `###`、箇条書きは `- ` で始めます。HTMLタグは文字として扱われます。
- `sources` に出典を1件以上記入します。書籍などは `title` だけでも構いません。外部URLは `https://`、サイト内のリンクはトップから見たファイル名（例 `news-767.html#hiring`）や `column/ses/project-description/` を使います。本番向けのフォルダ形式への変換は自動です。
- 原稿の変更だけでは確認用の HTML は更新されません。下記の生成を行うか、Codex に再生成と反映を依頼してください。

| カテゴリ | 表示名 |
| --- | --- |
| ses | SES・SIer |
| construction | 建設 |
| realestate | 不動産 |
| manufacturing | 製造 |
| service | サービス・店舗 |
| care | 介護 |
| rpo | 採用代行 |
| scout | スカウト |
| graduate | 新卒採用 |

## 開発者向け

リポジトリのルートで実行します。依存パッケージは GitHub Actions と同じ Linux x86_64、Python 3.12 用です。

```sh
python3.12 -m venv ../column-venv
../column-venv/bin/python -m pip install --only-binary=:all: --require-hashes -r scripts/column/requirements.txt
../column-venv/bin/python -B scripts/column/test_column.py -v
../column-venv/bin/python -B scripts/column/build.py preview
```

原稿と `column/` の差分を確認して一緒にコミットします。確認用の生成では、原稿がなくなった場合に生成済みマーク付きの古い確認用ページだけを片付けます。

本番の生成は Actions の一時ディレクトリ内で行います。記事・一覧・目次は今回の生成結果と照合し、サイト内の既存ページ・共通素材・外部出典は HTTPS で確認します。アクセス拒否やタイムアウトも安全のため中止します。FTPS は明示的TLS（21番）で、ログイン先をそのまま送信先にします。接続先、ユーザー名、パスワードは GitHub Actions の Secrets だけで管理します。テストではアップロードの権限までは確認しません。

定期実行は `.github/workflows/column.yml` のコメントで停止中です。毎朝8時37分（日本時間）は UTC の前日23時37分です。明示的な指示があるまで有効にしません。
