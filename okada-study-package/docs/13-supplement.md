# 13 同梱PDF抽出ライブラリの位置づけ

学べる内容：Webアプリとは別の処理経路と各モジュールの役割。  
読了目安：6分

[学習目次へ](../README.md)


## 今回見つかった補助コード

`pdf-table-extractor-main/`はPDF上の表を画像として処理し、セルを読み取るライブラリです。Webアプリのapp.py / excel_to_sqlite.pyには、このライブラリをimport・実行する記述がありません。既存DB作成時に実際に使ったか、開発者が誰かはファイルだけでは確定しません。

## 処理のまとまり

|ファイル|入力→処理→出力|
|---|---|
|lib/__init__.py|公開名→遅延import→VLMReader等のクラス|
|grid_detector.py|PDFページ→画像化・二値化・罫線抽出・座標補正→格子点と行列座標|
|extractor.py|格子点と二値画像→縦横境界を探し結合セル判定→セル位置とspan|
|cut_cells.py|セル画像→罫線除去・記号判定・拡大・余白付与→画像と記号|
|vlm.py|セル画像→Qwen2.5-VL推論・字体変換→テキスト|
|reader.py|PDF・ページ・条件→検出/読取/キャッシュ/クエリ→抽出結果|
|query.py|テキストと座標→行列の範囲絞り込み・階層探索→path/valueの配列|
|visualize.py|読取結果→セル枠と文字の描画→確認用PNG|
|infra/|Ubuntu/CUDA向け依存環境の定義|

## コードのつながり

`VLMReader._ensure_loaded()`が`ensure_page_cells()`を一度呼び、格子検出→結合セル→画像セル除外→キャッシュ確認→未読セルの認識を行います。記号として判定できたセルはVLMを使いません。モデルは必要になるまでロードしません。

`ZOOM=2`の検出座標と`CROP_ZOOM=6`の切出し座標を比率で変換します。これは画面のCSS座標ではなく、PDFを画像化したピクセル座標です。

クエリは`where_col(...).rows(...).select()`、または`where_row(...).cols(...).select()`。前者は列を絞って行の値、後者は行を絞って列の値を取ります。SQLのWHEREではなく、セルの矩形座標の重なりを使う独自処理です。

`select()`はfinallyでクエリ条件をリセットします。読込済みページは保持するため、次の問い合わせで同じ認識を繰り返さずに済みます。JSONキャッシュはページ・行・列がキーで、PDFごとの保存先分離が必要です。

## READMEと実コードの差

同梱READMEには`VLMReader(page, pdf_path)`形式の例がありますが、実際のコンストラクターは`VLMReader(pdf_path, page, ...)`です。補助資料を参照する場合も実コードを優先してください。

## 検証範囲

Python構文とモジュール構成は確認しましたが、GPU推論、Dockerビルド、認識精度、元カタログへの照合は未実施です。`vlm.py`はCUDAとLinuxのOpenCCパスを使います。Webアプリ用requirementsだけでは動きません。

補助コードにも学習用コメントを加えていますが、今回の主教材はWebアプリの検索・詳細・更新です。補助ライブラリの全アルゴリズムの行単位解説や性能評価は扱っていません。

関連：[補助コードの既存README](../original/pdf-table-extractor-main/README.md)、[解説付き入口](../study/pdf-table-extractor-main/lib/reader.py)
