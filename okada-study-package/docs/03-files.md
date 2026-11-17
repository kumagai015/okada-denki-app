# 03 フォルダと全ファイルの役割

学べる内容：原本・学習版・教材の配置と、本体に必要なファイル。  
読了目安：5分

[学習目次へ](../README.md)


## 納品フォルダ

|フォルダ/ファイル|用途|
|---|---|
|README.md|学習の入口。GitHubで最初に開く|
|original/|元ファイルをバイト単位で保存したコピー|
|study/|原本と同じ配置に学習コメントを追加した版|
|docs/|テーマ別のMarkdown教材|
|docs/reference/|DB定義、関数位置、原本ハッシュなどの確認資料|

Webアプリの最小構成はapp.py、excel_to_sqlite.py、breaker_all_for_data.db、templates/index.htmlと依存環境です。Excelは検索時には読みません。データ編集・追加時に使います。

## 原本のファイル一覧

|相対パス|役割|
|---|---|
|[.gitignore](../original/.gitignore)|仮想環境、キャッシュ、.env等のGit除外設定|
|[app.py](../original/app.py)|Web API、検索・詳細・登録、Waitress起動|
|[breaker_all_for_data.db](../original/breaker_all_for_data.db)|アプリが実際に参照・更新するSQLite DB|
|[breaker_all_for_data.xlsx](../original/breaker_all_for_data.xlsx)|製品データの編集・投入元|
|[excel_to_sqlite.py](../original/excel_to_sqlite.py)|Excel変換、型式単位更新、追加情報保存、CLI|
|[Excelファイルの目的・その他説明.pdf](../original/Excelファイルの目的・その他説明.pdf)|既存の入力・配置説明。メタデータに個人名|
|[pdf-table-extractor-main/img/no_outer_border.png](../original/pdf-table-extractor-main/img/no_outer_border.png)|外枠なし表の検出例画像|
|[pdf-table-extractor-main/img/p032_cells.png](../original/pdf-table-extractor-main/img/p032_cells.png)|セル分割の可視化例画像|
|[pdf-table-extractor-main/infra/Dockerfile](../original/pdf-table-extractor-main/infra/Dockerfile)|補助ライブラリ用Ubuntu/CUDA環境の定義|
|[pdf-table-extractor-main/infra/README.md](../original/pdf-table-extractor-main/infra/README.md)|補助ライブラリの実行環境説明|
|[pdf-table-extractor-main/infra/requirements.txt](../original/pdf-table-extractor-main/infra/requirements.txt)|GPU認識・画像処理側の依存一覧|
|[pdf-table-extractor-main/lib/__init__.py](../original/pdf-table-extractor-main/lib/__init__.py)|公開APIと遅延import|
|[pdf-table-extractor-main/lib/cut_cells.py](../original/pdf-table-extractor-main/lib/cut_cells.py)|セル画像の前処理|
|[pdf-table-extractor-main/lib/extractor.py](../original/pdf-table-extractor-main/lib/extractor.py)|結合セルの検出|
|[pdf-table-extractor-main/lib/grid_detector.py](../original/pdf-table-extractor-main/lib/grid_detector.py)|罫線と格子点の検出|
|[pdf-table-extractor-main/lib/query.py](../original/pdf-table-extractor-main/lib/query.py)|座標を使う表の問い合わせ|
|[pdf-table-extractor-main/lib/reader.py](../original/pdf-table-extractor-main/lib/reader.py)|読取処理とクエリAPIの統合|
|[pdf-table-extractor-main/lib/visualize.py](../original/pdf-table-extractor-main/lib/visualize.py)|読取結果の可視化|
|[pdf-table-extractor-main/lib/vlm.py](../original/pdf-table-extractor-main/lib/vlm.py)|VLM推論と字体変換|
|[pdf-table-extractor-main/README.md](../original/pdf-table-extractor-main/README.md)|PDF表抽出ライブラリの既存解説|
|[requirements.txt](../original/requirements.txt)|Webアプリの依存パッケージの固定一覧|
|[templates/index.html](../original/templates/index.html)|画面、内蔵CSS、JavaScript通信と描画|
|[遮断器検索システム/breaker_all_for_data.db](../original/遮断器検索システム/breaker_all_for_data.db)|別フォルダのDBコピー。app.pyの既定参照先ではない|

## 含めないもの

`.git`、仮想環境、Pythonキャッシュ、build/distは納品コピーから除外しています。原本側から削除したものはありません。実行依存関係はrequirements.txtに保持しています。新環境への全固定版のインストールは未検証です。

## 別フォルダのDBについて

`遮断器検索システム/breaker_all_for_data.db`も保存しています。読み取り時点でルートのDBとSHA-256が一致しました。ただしapp.pyが参照するのは自身と同じフォルダのDBです。どちらを開いたかによって更新結果の見え方が違わないよう、パスを意識してください。

## 既存説明書との差

説明PDFは入力書式と配置の資料です。一部列名に`reverce_connection`、`conection_type`などの表記がありますが、実DB・コードは`reverse_connection`、`connection_type`です。寸法列も実物の`dim_l`を基準にします。学習資料は実コード・実DBを優先しています。
