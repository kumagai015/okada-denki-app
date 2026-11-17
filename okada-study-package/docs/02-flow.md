# 02 ファイルをまたぐ処理の流れ

学べる内容：初回表示、検索、詳細、更新のデータがどこを通るか。  
読了目安：6分

[学習目次へ](../README.md)


## 役割を分けて捉える

HTMLを配る処理と、製品データを返す処理は別です。ブラウザーは最初にHTMLを受け取り、その中のJavaScriptが追加のHTTP要求を送ります。

```mermaid
flowchart TD
  B[ブラウザー] -->|GET /| F[Flask app.py]
  F -->|render_template| H[templates/index.html]
  H -->|HTML応答| B
  B -->|fetch API| F
  F -->|queryとSQL| D[SQLite DB]
  D -->|行データ| F
  F -->|JSON応答| B
  X[Excel] -->|アップロード| F
  F -->|変換呼び出し| C[excel_to_sqlite.py]
  C -->|作業DBを更新| D
```

図の更新経路は概略です。実際には本番DBを直接加工せず、`.uploading` のコピーを更新して置換します。

## 初回表示

1. `GET /` → `index()` → `render_template("index.html")`。
2. ブラウザーがHTMLと内蔵CSSを解釈し、JavaScriptを実行。
3. `loadOptions()` → `/api/options` → 各テーブルの`SELECT DISTINCT`。
4. JSONの配列からselectのoptionと機器種別タブを作る。
5. `.then(doSearch)`によって初回検索。選択操作前でも候補が出る。

## 検索を1本つなぐ

例えばAPIへ `poles=3&frame_af=100` を送ると、`request.args`が受け取り、`wheres`へ2条件、`params`へ対応する2値が入ります。`query()`がSQLiteの行を辞書へ変換し、`jsonify()`がJSON配列を返します。ブラウザーの`res.json()`で配列となり、`renderCandidates()`がカードへ変換します。

ここでの`poles=3`は仕組みの説明例です。DB値が3.0でもJSONをJavaScriptの数値として読むと、option.valueへの代入では通常`"3"`になります。APIへ直接`poles=3.0`という文字列を送る場合とは区別してください。

## 詳細への受け渡し

カードクリックで渡すのは`r.model_name`とカード要素だけです。`selectedModel`へ型式を保存し、左パネルの現在の条件を`setConds()`で再収集します。候補行に含まれていた極数・フレームをそのまま引き継ぐ設計ではありません。

`detail(model)`は表ごとの配列をまとめて返し、`renderDetail()`が見せたい項目だけを取り出します。DB列があること、APIが返すこと、画面に出ることを分けて追うのがポイントです。

## 更新後の流れ

Excel更新成功時は`loadOptions()`と`doSearch()`を再実行します。追加項目API成功後の画面処理には`refreshDetail()`がありますが、現在の登録ボタンは送信先を誤っており、成功経路につながりません。

関連ソース：[app.py](../study/app.py)、[HTML](../study/templates/index.html)、[変換処理](../study/excel_to_sqlite.py)
