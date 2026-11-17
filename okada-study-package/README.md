# オカダ電気 遮断器検索アプリ 学習資料

学べる内容：実コードを根拠に、画面操作からSQL・DB更新までを自分の言葉で説明するための構造理解。  
読了目安：この目次は3分。各章は4〜9分程度。

## 最初に

`original/`は元ファイル、`study/`はコメントだけを加えた学習版です。コードの修正はしていません。実装と現在の挙動が食い違う点は、本文と[注意点](docs/12-cautions.md)で明示しています。面接の想定質問・模範回答は含めていません。

**公開前の注意：ExcelとPDFのメタデータに個人名があります。DB・Excel・表画像等の配布可否は未確認です。** 原本保持のため削除・匿名化していません。

## 学習用目次

1. [概要・できること](docs/01-overview.md)
2. [システム全体とデータの流れ](docs/02-flow.md)
3. [フォルダ・全ファイルの役割](docs/03-files.md)
4. [FlaskとPython](docs/04-flask-python.md)
5. [SQLiteの構造とSQL](docs/05-database.md)
6. [HTML・CSS・JavaScriptとJinja2](docs/06-html-js.md)
7. [検索の詳しい仕組み](docs/07-search.md)
8. [詳細取得と表示](docs/08-detail.md)
9. [追加項目とJSONB](docs/09-extra.md)
10. [Excel取り込みとDB更新](docs/10-excel-update.md)
11. [重要関数の復習](docs/11-functions.md)
12. [工夫・不整合・公開時の注意](docs/12-cautions.md)
13. [同梱PDF抽出ライブラリ](docs/13-supplement.md)
14. [品質確認・未確認事項](docs/14-verification.md)

## 解説付きコード

- [学習版の読み方](study/README.md)
- [app.py：Flask・SQL・登録・更新](study/app.py)
- [excel_to_sqlite.py：Excel変換](study/excel_to_sqlite.py)
- [index.html：画面・CSS・JavaScript](study/templates/index.html)
- [DB全列一覧](docs/reference/db-schema.md)
- [原本の関数位置一覧](docs/reference/functions.md)

## 学ぶ順番

最初は01→02→07で「何をするか」「どこを通るか」「検索の中心」をつなぎます。その後、コードを開きながら04→05→06→08、更新機能は09→10へ進んでください。12は現在の不整合を誤って正常仕様として覚えないための章です。

移動中の5分なら1章だけ、PCならMarkdownとstudyのコードを並べると追いやすくなります。iPad miniでは先にMarkdownを読み、必要な関数だけリンクから開く使い方を想定しています。

## 元のアプリを実行する構成

ZIPを展開し、`original`を作業フォルダとして、依存関係のあるPythonで`python app.py`を実行します。`templates/index.html`と同じフォルダのDBの相対位置を崩さないでください。ブラウザーは`http://127.0.0.1:5000`を開きます。

依存関係は[requirements.txt](original/requirements.txt)です。既存PCの仮想環境ではテストしましたが、新規環境への全固定版インストール、EXE化、ブラウザーでの全操作は未検証です。元環境の`.venv`は同梱しません。

## GitHubで読む

展開したフォルダの中身を配置すると、このREADMEから相対リンクで移動できます。ZIPだけをアップするとMarkdownの目次としては使えません。企業資料・製品データ・個人名の確認が終わるまでは、公開範囲に注意してください。今回はGitHubへのアップロード自体は行っていません。

## 根拠と範囲

解析対象は、指定されたローカルフォルダの今回読み取ったファイルです。過去の添付や別版を混ぜていません。実ファイルから確定できない開発理由・担当範囲・権利は断定していません。[検証記録](docs/14-verification.md)に確認範囲を示します。
