# app_explained.py 学習資料

> 対象: Flask・SQLite初学者 / 目的: AIで作成したコードを自分で説明できるようになる

## 学習順序

|優先度|範囲|到達目標|
|---|---|---|
|A|Flask、query()、options()、search()|検索画面からJSON応答まで説明できる|
|B|detail()、追加項目、Excel取込|詳細表示とDB更新を説明できる|
|C|パス、EXE対応、起動|アプリを支える補助処理を説明できる|

## 1. アプリ全体の地図（優先度導入）

**目標:** ブラウザ、Flask、SQLiteの役割とデータの往復を把握する。

### 全体フロー

```python
ブラウザ
  ↓ GET / POST
Flaskのルート関数
  ↓ requestで入力を受け取る
SQLを組み立てる
  ↓ sqlite3で実行
検索結果をPythonの辞書・リストへ変換
  ↓ jsonify / render_template
ブラウザへJSONまたはHTMLを返す
```

### コード・関数の意味

- **`ブラウザ`**: 利用者の操作を受け、URLパラメーター、フォーム、ファイルとしてFlaskへ送る。
- **`Flask`**: URLとPython関数を対応させ、入力受付と応答を担当する。
- **`SQLite`**: 遮断器データを保存し、SQLで検索・追加・更新する。

### 学習ポイント

- 最初は「request → SQL → query() → jsonify()」の一本線を説明できればよい。

## 2. ライブラリとFlaskアプリの準備（優先度A）

**目標:** 各importと、app・DB・templatesの準備を理解する。

### 主要import

```python
from flask import Flask, jsonify, render_template, request
import sqlite3
import json
from waitress import serve
from pathlib import Path
```

### アプリ作成

```python
TEMPLATE_DIR = resource_path("templates")
DB = str(application_dir() / "breaker_all_for_data.db")
app = Flask(__name__, template_folder=str(TEMPLATE_DIR))
```

### コード・関数の意味

- **`Flask`**: Webアプリ本体を作るクラス。作成したappにURLを登録する。
- **`jsonify`**: 辞書やリストをJSON形式のHTTPレスポンスに変換する。
- **`render_template`**: templatesフォルダのHTMLを読み込み、画面として返す。
- **`request`**: ブラウザから届いたURLパラメーター、フォーム、ファイルを参照する。
- **`sqlite3`**: PythonからSQLiteへ接続してSQLを実行する。
- **`__name__`**: 現在のモジュール名。Flaskが基準位置を判断するために使う。

## 3. 共通DB処理 query()（優先度A）

**目標:** SQL実行の共通関数を1行ずつ理解する。

### query()

```python
def query(sql, params=()):
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows
```

### コード・関数の意味

- **`sql`**: 実行するSQL文字列。値を入れる場所は原則として?にする。
- **`params=()`**: ?へ順番に入れる値。省略時は空タプル。
- **`sqlite3.connect(DB)`**: DBファイルへ接続し、Connectionオブジェクトを返す。
- **`row_factory = sqlite3.Row`**: 取得行を列番号だけでなく列名でも扱えるようにする。
- **`cursor()`**: SQLを実行する操作用オブジェクトを作る。
- **`execute(sql, params)`**: SQLの?とparamsを対応させて安全に実行する。
- **`fetchall()`**: 検索結果をすべて取得する。
- **`[dict(r) for r in ...]`**: 各行を辞書へ変換し、辞書のリストにするリスト内包表記。
- **`close()`**: DB接続を終了する。
- **`return rows`**: 呼び出し元へ検索結果を返す。

### 学習ポイント

- ?の個数とparamsの要素数は必ず一致させる。
- 値をf文字列でSQLへ直接埋め込まず、paramsで渡す。

## 4. 最初の画面 index()（優先度A）

**目標:** URLと関数、HTML表示の関係を理解する。

### index()

```python
@app.route("/")
def index():
    return render_template("index.html")
```

### コード・関数の意味

- **`@app.route("/")`**: ルートURL / へのアクセスを、すぐ下のindex()へ結び付けるデコレーター。
- **`def index():`**: 最初の画面を返す関数を定義する。
- **`render_template("index.html")`**: templates/index.htmlを読み込み、HTMLレスポンスとして返す。

## 5. 選択肢API options()（優先度A）

**目標:** プルダウンの候補をDBから取り出してJSONで返す。

### 代表部分

```python
@app.route("/api/options")
def options():
    types = [r["device_type"] for r in query(
        "SELECT DISTINCT device_type FROM Sheet1 ORDER BY device_type"
    )]
    trips = [r["trip_at"] for r in query(
        "SELECT DISTINCT trip_at FROM Sheet8"
    )]
    trips.sort(key=trip_sort_key)
    return jsonify(device_types=types, trips=trips)
```

### コード・関数の意味

- **`SELECT DISTINCT`**: 同じ値の重複を除いて取得する。
- **`ORDER BY`**: 指定列で並べ替える。
- **`r["device_type"]`**: query()が返した各辞書からdevice_type列だけを取り出す。
- **`sort(key=trip_sort_key)`**: 各値をtrip_sort_key()で比較可能なキーに変換して並べ替える。
- **`jsonify(...)`**: PythonのデータをJSONレスポンスにし、ブラウザへ返す。

## 6. 検索条件の受け取り request.args.get()（優先度A）

**目標:** GETリクエストの検索条件と型変換を理解する。

### search()の入力

```python
dtype = request.args.get("device_type")
marker = request.args.get("marker")
poles = request.args.get("poles", type=int)
cap = request.args.get("capacity", type=float)
```

### URL例

```python
/api/search?marker=三菱電機&poles=3&capacity=10.5
```

### コード・関数の意味

- **`request`**: ブラウザから届いた現在のHTTPリクエスト。
- **`request.args`**: URLの?以降にあるクエリパラメーターを扱う。
- **`.get("marker")`**: markerという名前の値を取得する。未指定ならNone。
- **`type=int`**: 文字列を整数へ変換して取得する。
- **`type=float`**: 文字列を小数対応の数値へ変換して取得する。

### 学習ポイント

- 上のURL例ではmarkerは「三菱電機」、polesは整数3、capacityは浮動小数点数10.5になる。

## 7. 検索SQLの組み立て search()（優先度A）

**目標:** 条件に応じてJOIN・WHERE・paramsを増やす流れを理解する。

### 土台と条件リスト

```python
wheres = []
params = []
sql = """
SELECT s1.model_name, s1.marker AS maker, s1.device_type,
       s5.poles, s5.frame_af, MIN(s5.price) AS price
FROM Sheet5 s5
JOIN Sheet1 s1 ON s5.model_name = s1.model_name
"""
```

### 条件追加

```python
if marker:
    wheres.append("s1.marker = ?")
    params.append(marker)
if poles:
    wheres.append("s5.poles = ?")
    params.append(poles)
```

### WHERE完成と実行

```python
if wheres:
    sql += " WHERE " + " AND ".join(wheres)
sql += " GROUP BY s1.model_name, s5.poles, s5.frame_af"
sql += " ORDER BY (MIN(s5.price) IS NULL), MIN(s5.price) ASC"
return jsonify(query(sql, params))
```

### コード・関数の意味

- **`wheres`**: WHERE句へ追加する条件文のリスト。
- **`params`**: SQLの?へ入れる実値のリスト。wheresと同じ順序で増やす。
- **`.append()`**: リスト末尾へ要素を1つ追加する。
- **`" AND ".join(wheres)`**: 複数の条件文字列をANDで連結する。
- **`JOIN`**: 共通列model_nameなどを使い、複数テーブルの列を横につなげる。
- **`GROUP BY`**: 同じ型式・極数・フレームの行をグループ化する。
- **`MIN(price)`**: 各グループで最も小さい価格を代表値にする。
- **`ORDER BY ... ASC`**: 価格がある商品を先にし、安い順へ並べる。

### 学習ポイント

- 重要: wheresへ?を1個追加したら、paramsへ値も1個追加する。
- conn_t処理にある余分なparams.append(cap)は、?との個数不一致を起こす不具合候補。

## 8. 条件付きJOIN（優先度A）

**目標:** 指定された条件に必要なテーブルだけを結合する。

### 電圧・遮断容量

```python
if voltage or cap:
    sql += " JOIN Sheet2 s2 ON s5.model_name = s2.model_name"
    wheres.append("s2.capacity IS NOT NULL")
    if voltage:
        wheres.append("s2.voltage = ?")
        params.append(voltage)
    if cap:
        wheres.append("CAST(s2.capacity AS REAL) >= ?")
        params.append(cap)
```

### 接続方式（修正推奨）

```python
if conn_t:
    sql += " JOIN Sheet6 s6 ON s5.model_name = s6.model_name AND s5.poles = s6.poles"
    wheres.append("s6.connection_type = ?")
    params.append(conn_t)
    # 元コードの params.append(cap) は削除推奨
```

### コード・関数の意味

- **`if voltage or cap`**: 電圧か遮断容量のどちらかが指定された場合に実行する。
- **`IS NOT NULL`**: 値が未登録の行を除外する。
- **`CAST(... AS REAL)`**: 保存値を数値として比較できる形式へ変換する。
- **`>= ?`**: 要求容量以上の製品を候補にする。

## 9. 詳細取得 detail(model)（優先度B）

**目標:** URLから型式を受け取り、複数Sheetの詳細をまとめる。

### ルートと型式

```python
@app.route("/api/detail/<model>")
def detail(model):
    poles = request.args.get("poles", type=int)
    basic = query("SELECT * FROM Sheet1 WHERE model_name=?", (model,))
```

### Sheet別条件

```python
p5_w, p5_p = ["model_name=?"], [model]
if poles:
    p5_w.append("poles=?")
    p5_p.append(poles)
prices = query(
    f"SELECT poles, frame_af, price, weight FROM Sheet5 "
    f"WHERE {' AND '.join(p5_w)} ORDER BY price",
    p5_p
)
```

### コード・関数の意味

- **`<model>`**: URLの一部を変数として受け取る。/api/detail/NF125ならmodelはNF125。
- **`(model,)`**: 要素が1個のタプル。カンマが必要。
- **`p5_w / p5_p`**: Sheet5専用の条件文リストと値リスト。
- **`f文字列`**: プログラムが作った条件文をSQLへ組み込む。利用者の値は?とparamsで渡す。

### 学習ポイント

- basic、capacities、dimensions、prices、covers、handle_locks、trips、accessories、extraを1つのJSONへまとめて返す。

## 10. 追加情報 extra_infoの統合（優先度B）

**目標:** 一般条件と具体条件を重ね、具体的な追加情報を優先する。

### 条件とマージ

```python
cond = {"poles": poles, "frame_af": frame, "trip_at": trip,
        "voltage": voltage, "connection_type": conn_t, "options": acc}
where = " AND ".join(
    f"(? IS NULL OR {c} IS NULL OR {c} IS ?)" for c in cond
)
params = [model]
for v in cond.values():
    params += [v, v]
extra = {}
for r in extra_rows:
    extra.update(json.loads(r["items"]))
```

### コード・関数の意味

- **`cond`**: 現在の絞り込み条件を辞書にまとめる。
- **`params += [v, v]`**: 各条件値をSQL内で2回使うため、同じ値を2回追加する。
- **`json.loads()`**: DB内のJSON文字列をPythonの辞書へ戻す。
- **`dict.update()`**: 辞書へ内容を統合する。同じキーは後の値で上書きされる。

### 学習ポイント

- 一般的な追加情報を先、具体的な追加情報を後に取得することで、具体条件の値を優先できる。

## 11. 追加項目登録 insert_new_col()（優先度B）

**目標:** POSTフォームの受信、入力検証、UPDATE/INSERTを理解する。

### フォーム受信

```python
@app.route("/api/new_col", methods=["POST"])
def insert_new_col():
    model = request.form.get("model_name")
    poles = request.form.get("poles", type=int)
    new_column = (request.form.get("new_column") or "").strip()
```

### 入力検証

```python
if not model or not new_column:
    return jsonify(ok=False, error="型式と項目名は必須です"), 400
```

### 更新または追加

```python
row = cur.execute(SELECT_SQL, values).fetchone()
if row:
    items = json.loads(row[1])
    items[new_column] = new_column_val
    cur.execute(UPDATE_SQL, (..., row[0]))
else:
    cur.execute(INSERT_SQL, values)
conn.commit()
```

### コード・関数の意味

- **`methods=["POST"]`**: このURLはデータ送信用のPOSTだけを受け付ける。
- **`request.form.get()`**: POSTされたフォーム本文から値を取得する。
- **`or ""`**: 値がNoneでもstrip()を実行できるよう空文字へ置き換える。
- **`HTTP 400`**: 入力内容に問題があることを表すステータスコード。
- **`fetchone()`**: 検索結果の先頭1行を取得する。なければNone。
- **`UPDATE`**: 既存行を書き換える。
- **`INSERT`**: 新しい行を追加する。
- **`commit()`**: DBへの変更を確定する。

## 12. Excel追加 add_new_data()（優先度B）

**目標:** アップロード、一時ファイル、安全なDB差し替えを理解する。

### ファイル受信

```python
excelfile = request.files.get("excel_file")
if excelfile is None or excelfile.filename == "":
    return jsonify(ok=False, error="Excelファイルが選択されていません"), 400
```

### 安全な更新

```python
with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
    excelfile.save(tmp.name)
    tmp_path = tmp.name
shutil.copyfile(DB, db_tmp)
excel_to_sqlite(tmp_path, db_path=db_tmp, mode="append")
os.replace(db_tmp, DB)
```

### 後片付け

```python
try:
    # 取込処理
except Exception as e:
    return jsonify(ok=False, error=f"取り込みに失敗しました: {e}"), 500
finally:
    if tmp_path and os.path.exists(tmp_path):
        os.remove(tmp_path)
```

### コード・関数の意味

- **`request.files.get()`**: アップロードされたファイルを名前で取得する。
- **`NamedTemporaryFile`**: 一時ファイルを作る。
- **`shutil.copyfile`**: 本番DBを一時DBへコピーする。
- **`mode="append"`**: 既存データを消さずに追加する。
- **`os.replace`**: 更新成功後に一時DBを本番DBへ置き換える。
- **`try`**: 通常処理を書く。
- **`except`**: 例外時の応答を書く。
- **`finally`**: 成功・失敗にかかわらず必ず行う後片付けを書く。
- **`HTTP 500`**: サーバー内部の処理失敗を示す。

### 学習ポイント

- 本番DBを直接更新しないため、変換途中の失敗で元DBを壊しにくい。

## 13. パス、並べ替え、起動処理（優先度C）

**目標:** EXE対応とローカルサーバー起動を理解する。

### resource_path()

```python
def resource_path(relative_path: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent
    return base_path / relative_path
```

### 起動

```python
def open_browser():
    webbrowser.open_new("http://127.0.0.1:5000")

if __name__ == "__main__":
    threading.Timer(1.0, open_browser).start()
    serve(app, host="127.0.0.1", port=5000, threads=4)
```

### コード・関数の意味

- **`getattr(..., False)`**: 属性があれば取得し、なければFalseを返す。
- **`hasattr()`**: 指定属性が存在するか確認する。
- **`__file__`**: 現在のPythonファイルのパス。
- **`.resolve().parent`**: 絶対パスにし、その親フォルダを取得する。
- **`if __name__ == "__main__"`**: このファイルを直接実行したときだけ起動処理を行う。
- **`Timer(1.0, ... )`**: 1秒後にブラウザを開く。
- **`serve()`**: WaitressでFlaskアプリを起動する。
- **`127.0.0.1`**: 自分のPCを表すローカルアドレス。
- **`threads=4`**: 最大4スレッドでリクエストを処理する設定。

## 重要な不具合候補

元コードの接続方式条件には、SQL側の `?` に対応しない `params.append(cap)` があります。接続方式指定時にバインド数不一致を起こす可能性があるため、削除を推奨します。

```python
if conn_t:
    sql += " JOIN Sheet6 s6 ON s5.model_name = s6.model_name AND s5.poles = s6.poles"
    wheres.append("s6.connection_type = ?")
    params.append(conn_t)
    # params.append(cap) は削除
```

## 関数・メソッド早見表

|コード|意味|
|---|---|
|`request.args.get`|URLのクエリパラメーターを取得|
|`request.form.get`|POSTフォームの値を取得|
|`request.files.get`|アップロードファイルを取得|
|`list.append`|リスト末尾へ1要素を追加|
|`str.join`|文字列リストを区切り文字で連結|
|`cursor.execute`|SQLを実行|
|`fetchall`|全行を取得|
|`fetchone`|先頭1行を取得|
|`jsonify`|JSONレスポンスを作成|
|`json.loads`|JSON文字列をPython値へ変換|
|`json.dumps`|Python値をJSON文字列へ変換|
|`dict.update`|辞書を統合|
|`commit`|DB変更を確定|
|`close`|DB接続を終了|

## 理解度確認問題

1. `request.args` と `request.form` の違いを説明してください。
2. `wheres` と `params` を別々に持つ理由は何ですか。
3. SQLの `?` が3個ある場合、`params` は何要素必要ですか。
4. `query()` の戻り値はどのような型・構造ですか。
5. `jsonify()` は何をしてブラウザへ返しますか。
6. `GROUP BY` と `MIN(price)` を組み合わせる目的は何ですか。
7. `finally` で一時ファイルを削除する理由は何ですか。

## 学習チェックリスト

- [ ] `/` へアクセスすると `index()` が動く理由を説明できる
- [ ] `request.args.get("poles", type=int)` を説明できる
- [ ] `wheres` と `params` の対応を具体例で示せる
- [ ] `query()` を上から1行ずつ説明できる
- [ ] `JOIN`・`WHERE`・`GROUP BY`・`ORDER BY` の役割を説明できる
- [ ] `detail(model)` の `<model>` がどこから来るか説明できる
- [ ] `request.form` と `request.files` の使い分けを説明できる
- [ ] 一時DBを使う利点を説明できる
- [ ] `try / except / finally` の役割を説明できる
- [ ] 不具合候補 `params.append(cap)` の問題を説明できる
