# =============================================================================
# このファイルの役割
# =============================================================================
# Flaskで作られたWebアプリの本体です。
# ブラウザから受け取った検索条件をSQLに組み立て、SQLiteから遮断器の
# 情報を取得してJSONまたはHTMLとして返します。また、追加項目の登録や
# Excelファイルからのデータ追加も担当します。
#
# 学習するときの大きな流れ:
#   1. 起動準備: ファイルやDBの場所を決める
#   2. 共通処理: query() でSQLを実行する
#   3. API: options() / search() / detail() などがブラウザに応答する
#   4. 更新処理: insert_new_col() / add_new_data() がDBを更新する
#   5. 最後の if __name__ == "__main__": からサーバーを起動する
#
# 注意: 学習用コメントだけを追加し、元の処理は変更していません。
# =============================================================================

from flask import Flask, jsonify, render_template, request
import sqlite3
import json
import os
import shutil
import tempfile


import threading
import webbrowser
from waitress import serve


import sys
from pathlib import Path
# -----------------------------------------------------------------------------
# resource_path(relative_path)
# 役割: HTMLテンプレートなど、アプリに同梱したファイルの実際の場所を返す。
# 実行場面: Flaskアプリを作る前に、templatesフォルダの場所を決めるとき。
# 入力: relative_path = 基準位置から見た相対パス。
# 戻り値: pathlib.Path型の完全なパス。
# 通常のPython実行とPyInstallerで作ったEXEでは基準位置が異なるため、
# sys.frozenとsys._MEIPASSを確認して両方に対応しています。
# -----------------------------------------------------------------------------

from excel_to_sqlite import excel_to_sqlite, ensure_extra_table

def resource_path(relative_path: str) -> Path:
    """
    HTMLなど、PyInstallerに同梱したファイルの場所を取得する。
    通常起動とEXE起動の両方に対応。
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent
# -----------------------------------------------------------------------------
# application_dir()
# 役割: ユーザーが実際に起動したapp.pyまたはEXEのあるフォルダを返す。
# 実行場面: 更新可能なSQLiteデータベースの保存場所を決めるとき。
# 入力: なし。
# 戻り値: pathlib.Path型のフォルダパス。
# resource_path()は「同梱ファイル」、こちらは「更新されるファイル」の
# 置き場所を求める点が違います。
# -----------------------------------------------------------------------------

    return base_path / relative_path


def application_dir() -> Path:
    """
    実際に起動したapp.pyまたはEXEが置かれているフォルダを取得する。
    更新されるDBは、このフォルダに置く。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parent


# HTMLテンプレートの場所
TEMPLATE_DIR = resource_path("templates")

# 更新可能なデータベースは、app.pyまたはEXEの横に置く
DB = str(application_dir() / "breaker_all_for_data.db")

app = Flask(
# 起動時の安全確認です。DBがない状態で検索を始めるより、ここで明確な
# エラーを出した方が、配置ミスの原因を見つけやすくなります。
    __name__,
    template_folder=str(TEMPLATE_DIR)
)

# DBの置き忘れを分かりやすく検出
if not Path(DB).exists():
    raise FileNotFoundError(
        f"データベースが見つかりません。\n"
        f"次の場所に breaker_all_for_data.dbを置いてください。\n{DB}"
    )

# 追加項目の保存先テーブルを起動時に用意する
_conn = sqlite3.connect(DB)
# -----------------------------------------------------------------------------
# query(sql, params=())
# 役割: SQLiteに接続し、受け取ったSQLを実行して全行を辞書のリストで返す。
# 実行場面: 選択肢、検索結果、型式詳細など、DBを読むほぼすべてのAPI。
# 入力:
#   sql    = 実行するSQL文字列。値の部分には原則として ? を置く。
#   params = ? に順番に入れる値。省略時は空のタプル。
# 戻り値: [{列名: 値, ...}, ...] という形のリスト。
# sqlite3.Rowを使うことで、行を列番号ではなく列名で扱えるようにします。
# -----------------------------------------------------------------------------
ensure_extra_table(_conn)
_conn.commit()
_conn.close()


def query(sql, params=()):
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
# cur.execute(sql, params) は、SQL中の ? とparamsの値を対応させます。
# 値をSQL文字列へ直接連結しないため、引用符の扱いが安全になります。
    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def trip_sort_key(value):
# -----------------------------------------------------------------------------
# trip_sort_key(value)
# 役割: トリップ電流の値を、数値、範囲表記、その他の順で並べるキーを作る。
# 実行場面: options()でtrip_atの選択肢を見やすく並べるとき。
# 入力: DBから取得したtrip_atの値。
# 戻り値: sort()が比較に使うタプル。
# 例: "20" -> (0, 20.0)、"20~30" -> (1, 20.0)、文字列 -> (2, 文字列)
# -----------------------------------------------------------------------------
    s = str(value).strip()

    try:
        return (0, float(s))
    except ValueError:
        pass

    for sep in ["~", "～", "-"]:
        if sep in s:
            try:
                return (1, float(s.split(sep)[0]))
            except ValueError:
                pass

    return (2, s)

# -----------------------------------------------------------------------------
# options()
# 役割: 検索画面のプルダウン等に表示する選択肢をDBから集める。
# 実行場面: ブラウザがGET /api/optionsへアクセスしたとき。
# 入力: URL上の入力値は使わない。
# 戻り値: jsonify()で作るJSONレスポンス。
# SELECT DISTINCTは同じ値の重複を除き、ORDER BYは表示順を整えます。
# -----------------------------------------------------------------------------

# --- フィルター用の選択肢を返す ---

@app.route("/api/options")
def options():
    types    = [r["device_type"] for r in query("SELECT DISTINCT device_type FROM Sheet1 ORDER BY device_type")]
    markers   = [r["marker"]   for r in query("SELECT DISTINCT marker FROM Sheet1 ORDER BY marker")]
    poles    = [r["poles"]   for r in query("SELECT DISTINCT poles FROM Sheet5 ORDER BY poles")]
    frames   = [r["frame_af"] for r in query("SELECT DISTINCT frame_af FROM Sheet5 ORDER BY frame_af")]
    
    trips = [r["trip_at"] for r in query("SELECT DISTINCT trip_at FROM Sheet8")]
    trips.sort(key=trip_sort_key)
    
    voltages = [r["voltage"] for r in query("SELECT DISTINCT voltage FROM Sheet2 ORDER BY voltage")]
    conns    = [r["connection_type"] for r in query("SELECT DISTINCT connection_type FROM Sheet6 ORDER BY connection_type")]
    accs     = [r["options"] for r in query("SELECT DISTINCT options FROM Sheet3 WHERE options IS NOT NULL ORDER BY options")]
    return jsonify(device_types=types, markers=markers, poles=poles, frames=frames,
                   trips=trips, voltages=voltages, connections=conns, accessories=accs)

# -----------------------------------------------------------------------------
# search()
# 役割: ブラウザから受け取った条件に合う型式を検索し、価格順で返す。
# 実行場面: 検索画面からGET /api/searchが呼ばれたとき。
# 入力: request.args内の機器種別、メーカー、極数、電圧など。
# 戻り値: 条件に合う型式の一覧をJSONで返す。
#
# この関数の中心は「wheresに条件文」「paramsに実際の値」を同じ順番で
# 追加し、最後に1本のSQLへ組み立てる処理です。
# -----------------------------------------------------------------------------

# --- 条件に合致する型式一覧（価格昇順）---

@app.route("/api/search")
def search():
    dtype   = request.args.get("device_type")#機器種別タブ
    marker   = request.args.get("marker")#メーカー選択
    poles   = request.args.get("poles", type=int)#極数
    frame   = request.args.get("frame_af")#フレーム
    trip    = request.args.get("trip_at")#トリップ
    voltage = request.args.get("voltage")#使用電圧
    cap     = request.args.get("capacity", type=float)#必要遮断量
    conn_t  = request.args.get("connection_type")#接続方式
    acc     = request.args.get("accessory")#内部付属装置
    
    
# wheresとparamsは必ず対応して増やします。
# 例: wheresへ "s1.marker = ?" を追加したら、paramsへmarkerを追加します。
    
    
    wheres = [] # SQLの条件文(WHERE句)を保存するリスト
    params = [] # SQLの?に対応する値を保存するリスト  

# SQLの基点は価格・極数・フレームを持つSheet5です。
# JOINにより、同じmodel_nameを持つSheet1の基本情報を横につなげます。
# MIN(s5.price)は同じグループ内の最小価格を代表値として取得します。
    # Sheet5(価格・極数・フレーム) を基点にJOIN。形名単位に集約して重複を排除
    sql = """
        SELECT
            s1.model_name,
            s1.marker AS maker, 
            s1.device_type,
            s5.poles,
            s5.frame_af,
            MIN(s5.price) AS price
        FROM Sheet5 s5
        JOIN Sheet1 s1 ON s5.model_name = s1.model_name
"""

    if dtype:
        wheres.append("s1.device_type = ?"); params.append(dtype)
    if marker:
        wheres.append("s1.marker = ?"); params.append(marker)
    if poles:
        wheres.append("s5.poles = ?"); params.append(poles)
    if frame:
        wheres.append("s5.frame_af = ?"); params.append(frame)
# 条件が指定されたときだけJOINを追加します。不要な表を常に結合しないため、
# 検索条件に応じてSQLの形が変わります。
    if trip:
        # Sheet8で trip_at が一致する model_name に絞る
        sql += " JOIN Sheet8 s8 ON s5.model_name = s8.model_name AND REPLACE(s5.frame_af,'AF','') = CAST(s8.frame_af AS TEXT)"
        wheres.append("s8.trip_at = ?"); params.append(trip)
    if voltage or cap:
        sql += " JOIN Sheet2 s2 ON s5.model_name = s2.model_name"
        wheres.append("s2.capacity IS NOT NULL")  # NULL=非対応なので除外
# capacityがNULLの行は対応情報がないため除外します。
# CAST(... AS REAL)で文字列として保存された値も数値比較できる形にします。
        if voltage:
            wheres.append("s2.voltage = ?"); params.append(voltage)
        if cap:
            wheres.append("CAST(s2.capacity AS REAL) >= ?"); params.append(cap)
    if conn_t:
        sql += " JOIN Sheet6 s6 ON s5.model_name = s6.model_name AND s5.poles = s6.poles"
        wheres.append("s6.connection_type = ?"); params.append(conn_t)
        params.append(cap)
# 注意: 次の params.append(cap) も元コードの実行内容としてそのまま残しています。
# connection_typeの条件には ? が1個だけなので、conn_t指定時のparams個数を
# 学習・デバッグする際は、SQL中の ? の個数との対応を確認してください。
    if acc:
        sql += " JOIN Sheet3 s3 ON s5.model_name = s3.model_name"
        wheres.append("s3.options = ?"); params.append(acc)
        if poles:
            # Sheet3のpoles空欄は「全極数対応」の意味なので、空欄か一致のどちらかでよい
            wheres.append("(s3.poles IS NULL OR s3.poles = ?)"); params.append(poles)

    if wheres:
        sql += " WHERE " + " AND ".join(wheres)
# " AND ".join(wheres) は、複数条件を AND で連結します。
# wheresが空ならWHERE句自体を付けず、全候補を対象にします。
    sql += " GROUP BY s1.model_name,s5.poles, s5.frame_af ORDER BY (MIN(s5.price) IS NULL), MIN(s5.price) ASC"

    return jsonify(query(sql, params)) #whereの?にparamsの値を入れてSQLを実行その結果をブラウザへ


# --- 型式の詳細情報 ---

# -----------------------------------------------------------------------------
# detail(model)
# 役割: 選択された1つの型式について、各Sheetの詳細情報をまとめて返す。
# 実行場面: GET /api/detail/<model> が呼ばれたとき。
# 入力:
#   model = URLの一部として渡される型式名。
#   その他の絞り込み条件 = request.argsから取得。
# 戻り値: 基本情報、容量、寸法、価格などをまとめたJSON。
# 各SheetごとにWHERE句とparamsを作るため、p2_w/p2_pのように番号を
# 対応させています。
# -----------------------------------------------------------------------------
@app.route("/api/detail/<model>")
def detail(model):
    poles   = request.args.get("poles",   type=int)
    frame   = request.args.get("frame_af")
    trip    = request.args.get("trip_at", type=float)
    voltage = request.args.get("voltage")
    conn_t  = request.args.get("connection_type")
    acc     = request.args.get("accessory")

    basic = query("SELECT * FROM Sheet1 WHERE model_name=?", (model,))

    # Sheet2: 電圧で絞り込み
    p2_w, p2_p = ["model_name=?"], [model]
    if voltage: 
        p2_w.append("voltage=?"); p2_p.append(voltage)
    caps = query(f"SELECT voltage, capacity FROM Sheet2 WHERE {' AND '.join(p2_w)} ORDER BY voltage", p2_p)

    # Sheet4: 極数で絞り込み
    p4_w, p4_p = ["model_name=?"], [model]
# f文字列の中に入れているのは、プログラム側で作った条件文です。
# ユーザーが指定した値はp2_pとして ? に渡している点が重要です。
    if poles: 
        p4_w.append("poles=?"); p4_p.append(poles)
    dims = query(f"SELECT poles, dim_l, dim_w, dim_h, handle FROM Sheet4 WHERE {' AND '.join(p4_w)} ORDER BY poles", p4_p)

    # Sheet5: 極数・フレームで絞り込み
    p5_w, p5_p = ["model_name=?"], [model]
    if poles: 
        p5_w.append("poles=?");    p5_p.append(poles)
    if frame: 
        p5_w.append("frame_af=?"); p5_p.append(frame)
    prices = query(f"SELECT poles, frame_af, price, weight FROM Sheet5 WHERE {' AND '.join(p5_w)} ORDER BY price", p5_p)

    # Sheet6: 極数・接続方式で絞り込み
    p6_w, p6_p = ["model_name=?"], [model]
    if poles:  
        p6_w.append("poles=?");            p6_p.append(poles)
    if conn_t: 
        p6_w.append("connection_type=?");  p6_p.append(conn_t)
    covers = query(f"SELECT poles, connection_type, cover_type FROM Sheet6 WHERE {' AND '.join(p6_w)} ORDER BY poles", p6_p)

    hlocks = query("SELECT handle_lock, handle_notes FROM Sheet7 WHERE model_name=?", (model,))

    # Sheet8: トリップ電流で絞り込み
    p8_w, p8_p = ["model_name=?"], [model]
    if trip: 
        p8_w.append("trip_at=?"); p8_p.append(trip)
    trips = query(f"SELECT frame_af, trip_at FROM Sheet8 WHERE {' AND '.join(p8_w)} ORDER BY trip_at", p8_p)

    # Sheet3: 極数・付属装置で絞り込み（poles空欄の行は全極数対応なので常に含める）
    p3_w, p3_p = ["model_name=?", "options IS NOT NULL"], [model]
    if poles: 
        p3_w.append("(poles IS NULL OR poles=?)"); p3_p.append(poles)
    if acc:  
        p3_w.append("options=?"); p3_p.append(acc)
    accs = query(f"SELECT options, poles, notes FROM Sheet3 WHERE {' AND '.join(p3_w)}", p3_p)

    # extra_info: 登録済みの追加項目。
# extra_infoは、既存Sheetにない自由な追加項目をJSONとして保存する表です。
# NULL条件は「その項目では限定しない」という意味で扱います。
# specificityは条件が何個指定された行かを数えるSQL式です。一般的な行を先、
# 具体的な行を後に取得し、後のextra.update()で具体的な値を優先します。
    # 条件カラムがNULLの行は「その条件では絞らず登録された」＝何にでも当てはまる扱い。
    # 条件が細かい行ほど後にマージして、具体的な値で上書きされるようにする。
    cond = {"poles": poles, "frame_af": frame, "trip_at": trip,
            "voltage": voltage, "connection_type": conn_t, "options": acc}
    # 絞っていない条件（?がNULL）は制限しない。絞った条件だけ、
    # 「登録時に条件なし(NULL) or 一致」の行に限定する
    where = " AND ".join(f"(? IS NULL OR {c} IS NULL OR {c} IS ?)" for c in cond)
    specificity = " + ".join(f"({c} IS NOT NULL)" for c in cond)
    params = [model]
    for v in cond.values():
        params += [v, v]
    extra_rows = query(
        f"SELECT json(items) AS items FROM extra_info WHERE model_name = ? AND {where}"
        f" ORDER BY ({specificity})",
# condの各値はSQL内で2回使われるため、同じ値を2回ずつparamsへ追加します。
        params)
    # extra_rows = list( dict[str] -> str ,...)
    # exrta_rows = list( {"items": '{"newcol1":"v"}'}, {"items": '{"newcol2":"test1"}'},)
    extra = {}
    for r in extra_rows:
        extra.update(json.loads(r["items"]))#json.loads(str):str-> dict

    return jsonify(basic=basic, capacities=caps, dimensions=dims, prices=prices,
                   covers=covers, handle_locks=hlocks, trips=trips, accessories=accs,
                   extra=extra)

# 辞書.update()は同じキーがあると後の値で上書きします。
# その性質を使い、より具体的な条件の追加項目を最終結果へ反映します。

@app.route("/")
def index():
    return render_template("index.html")


#一つの個体に対して項目を追加したいならここをつかう
# -----------------------------------------------------------------------------
# index()
# 役割: アプリの最初の画面としてtemplates/index.htmlを表示する。
# 実行場面: ブラウザがルートURL / にアクセスしたとき。
# 入力: なし。戻り値: Flaskが返すHTMLレスポンス。
# render_template()がPython側からHTML側への画面表示を担当します。
# -----------------------------------------------------------------------------
@app.route("/api/new_col", methods=["POST"])
def insert_new_col():
    #いま選択している詳細情報の条件を貰う（絞っていない条件はNone→NULLで保存）
    cond = {
        "model_name":      request.form.get("model_name"),
        "poles":           request.form.get("poles",   type=int),
# -----------------------------------------------------------------------------
# insert_new_col()
# 役割: 現在選択中の型式・条件に、任意の「項目名と値」を追加登録する。
# 実行場面: POST /api/new_colへフォームが送信されたとき。
# 入力: request.formに入った条件、new_column、new_column_value。
# 戻り値: 成功または入力エラーを示すJSON。
# 同じ条件の行があればUPDATE、なければINSERTします。
# -----------------------------------------------------------------------------
        "frame_af":        request.form.get("frame_af"),
        "trip_at":         request.form.get("trip_at"),
        "voltage":         request.form.get("voltage"),
        "connection_type": request.form.get("connection_type"),
        "options":         request.form.get("accessory"),
    }
    #ユーザー入力:登録したい項目名とその項目の値をうけとる
    new_column     = (request.form.get("new_column") or "").strip()
    new_column_val = request.form.get("new_column_value")

    if not cond["model_name"] or not new_column:
        return jsonify(ok=False, error="型式と項目名は必須です"), 400

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    # 同じ条件の行がすでにあるか（NULL同士も一致させたいので = ではなく IS）
    where = " AND ".join(f"{c} IS ?" for c in cond)
    row = cur.execute(f"SELECT rowid, json(items) FROM extra_info WHERE {where}",
                      list(cond.values())).fetchone()
    if row:
        items = json.loads(row[1])
# 必須値が不足している場合は、DBを触る前にHTTP 400で終了します。
        items[new_column] = new_column_val  # 同じ項目名なら値を上書き
        cur.execute("UPDATE extra_info SET items = jsonb(?) WHERE rowid = ?",
                    (json.dumps(items, ensure_ascii=False), row[0]))
    else:#条件に一致する型式のなかのextra_infoになにもはいっていなかったら
        cols  = ", ".join(cond)
        marks = ", ".join("?" for _ in cond)
# SQLのISはNULL同士も一致として扱えます。各条件列に対して ? を1個作り、
# list(cond.values())を同じ辞書順で渡します。
        cur.execute(f"INSERT INTO extra_info ({cols}, items) VALUES ({marks}, jsonb(?))",
                    list(cond.values()) + [json.dumps({new_column: new_column_val},
                                                      ensure_ascii=False)])
    conn.commit()
    conn.close()
# 既存行がある場合はJSONを辞書に戻し、新しいキーと値を統合してUPDATEします。
    return jsonify(ok=True, message=f"{new_column_val}を{new_column}に登録しました")


#まったく新しいデータはこちらから更新
@app.route("/api/new_data", methods=["POST"])
def add_new_data():
# 既存行がない場合は、列名(cols)と同数の ? (marks)を作ってINSERTします。
# items列には追加項目をJSON文字列として保存します。
    excelfile = request.files.get("excel_file")

    if excelfile is None or excelfile.filename == "":
        return jsonify(
            ok=False,
            error="Excelファイルが選択されていません"
        ), 400

    tmp_path = None
    db_tmp = DB + ".uploading"

# -----------------------------------------------------------------------------
# add_new_data()
# 役割: アップロードされたExcelの内容を既存DBへ安全に追加する。
# 実行場面: POST /api/new_dataへExcelファイルが送信されたとき。
# 入力: request.files内のexcel_file。
# 戻り値: 成功、入力不足、取込失敗のいずれかを表すJSON。
#
# 本物のDBを直接編集せず、コピーした一時DBで変換を完了してから
# os.replace()で入れ替えるため、途中失敗で元DBを壊しにくい構成です。
# -----------------------------------------------------------------------------
    try:
        # アップロードされたExcelを一時ファイルとして保存
        with tempfile.NamedTemporaryFile(
            suffix=".xlsx",
            delete=False
        ) as tmp:
            excelfile.save(tmp.name)
            tmp_path = tmp.name

        # 元のDBが存在するか確認
        if not os.path.exists(DB):
            raise FileNotFoundError(
                f"データベースが見つかりません: {os.path.abspath(DB)}"
            )

        # 前回失敗時の一時DBが残っていたら削除
# try / except / finally の役割:
#   try     = 通常の取込処理
#   except  = 途中で例外が起きたときのエラー応答
#   finally = 成功・失敗に関係なく一時ファイルを削除
        if os.path.exists(db_tmp):
            os.remove(db_tmp)

        # 元のDBをコピー
        shutil.copyfile(DB, db_tmp)

        # コピーしたDBにExcelデータを追加
        excel_to_sqlite(
            tmp_path,
            db_path=db_tmp,
            mode="append"
        )

        # 追加に成功した場合だけ本物のDBと入れ替える
        os.replace(db_tmp, DB)

        return jsonify(
            ok=True,
            message=f"{excelfile.filename} のデータを追加しました"
        )

    except Exception as e:
        # 黒い画面にも詳しいエラーを表示
        app.logger.exception("Excelデータの追加に失敗しました")

        return jsonify(
            ok=False,
            error=f"取り込みに失敗しました: {e}"
        ), 500

    finally:
        # 一時Excelを削除
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

        # 失敗して一時DBが残っていた場合は削除
        if os.path.exists(db_tmp):
            os.remove(db_tmp)


def open_browser():
    webbrowser.open_new("http://127.0.0.1:5000")


if __name__ == "__main__":
    # サーバーが起動してからブラウザを開くため、1秒待つ
    threading.Timer(1.0, open_browser).start()

# -----------------------------------------------------------------------------
# open_browser()
# 役割: OSの既定ブラウザでローカルアプリのURLを開く。
# 実行場面: main処理からTimer経由で1回呼ばれる。
# 入力・戻り値: なし。
# -----------------------------------------------------------------------------
    # 本番用サーバーWaitressでFlaskアプリを起動
    serve(app, host="127.0.0.1", port=5000, threads=4)
