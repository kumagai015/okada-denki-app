# 04 FlaskとPythonの読み方

学べる内容：ルーティング、3種類の入力、JSON、接続、起動処理。  
読了目安：7分

[学習目次へ](../README.md)


## URLと関数を結びつける

```python
@app.route("/api/detail/<model>")
def detail(model):
    poles = request.args.get("poles", type=int)
```

`@...`はデコレーターです。この関数をURLに対応する処理として登録します。`<model>`はURLから切り出される値、`poles`は`?poles=3`のようなクエリ文字列から取り出す値です。GETが既定で、更新用APIだけ`methods=["POST"]`を指定します。

|URL|関数|入力|出力|
|---|---|---|---|
|`/`|index|なし|HTML|
|`/api/options`|options|なし|選択肢JSON|
|`/api/search`|search|args|候補の配列JSON|
|`/api/detail/<model>`|detail|URLとargs|詳細JSON|
|`/api/new_col`|insert_new_col|form|成功/失敗JSON|
|`/api/new_data`|add_new_data|files|成功/失敗JSON|

`request.args`はURLの検索条件、`request.form`はPOST本文の文字列、`request.files`はアップロードファイルです。HTMLの`FormData`に入れた値でも、文字列とFileでは受け取り先が異なります。

## 値がない・変換できない場合

`get()`は欠落時に既定値（ここではNone）を返します。`type=int`や`type=float`で変換できない場合もNoneになります。`if poles:`はNoneだけでなく0も偽です。「値が指定されたか」と「値が真か」は同一ではありません。

`(request.form.get("new_column") or "").strip()`は、欠落を空文字へ置き換えてから前後の空白を削ります。この順ならNoneに`strip()`して落ちません。

## DBの行からJSONまで

```python
conn.row_factory = sqlite3.Row
cur.execute(sql, params)
rows = [dict(r) for r in cur.fetchall()]
```

`row_factory`で行を列名で扱えるようにし、内包表記で辞書のリストへ変換します。これを`jsonify()`へ渡すとHTTP応答になります。Pythonの辞書そのものをネットワークへ送るのではなく、JSONという文字列表現へ変換して送ります。

`(model,)`は1要素タプルです。`execute(..., (model,))`で1個の`?`へ渡せます。`(model)`は文字列のままなので、別物です。

## ファイル位置と起動

`resource_path()`はHTMLなどの同梱資源、`application_dir()`は更新可能な外置きDBの場所を決めます。通常は両方ともapp.pyのフォルダ、EXE時は前者が`sys._MEIPASS`、後者がEXEのフォルダです。これはコードで確認できる対応で、今回EXEのビルド検証はしていません。

`if __name__ == "__main__":`内は直接実行時だけ動きます。Waitressを`127.0.0.1:5000`で動かし、タイマーで1秒後にブラウザーを開きます。ただしDB存在チェックと`ensure_extra_table()`はこの条件の外なので、import時にも実行されます。

## 例外の範囲

`trip_sort_key()`は数値変換のValueErrorだけを捕捉します。Excel更新は広いExceptionを捕捉し、500とJSONを返します。一方、検索SQLの例外はこの関数では捕捉せず、Flaskの500応答になります。フロントの`res.json()`はHTML形式のエラー本文を解析できず、さらに失敗し得ます。

関連：[解説付きapp.py](../study/app.py)、[検証結果](14-verification.md)
