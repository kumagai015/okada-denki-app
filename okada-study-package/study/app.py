# 学習補足: FlaskがURLとPython関数を結び、requestが入力、jsonifyがJSON応答、render_templateがHTML応答を担当する。
# 学習補足: このファイルの補足は説明だけ。既知の不整合もそのまま残している。docs/12-cautions.md参照。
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

# 学習補足: 別ファイルの変換関数と追加項目用テーブル作成関数を再利用する。Web更新とCLI変換が共通処理になる。
from excel_to_sqlite import excel_to_sqlite, ensure_extra_table

# 学習補足: 入力は相対パス、出力はPath。getattrの第3引数は属性がない場合の既定値。
# 学習補足: EXE内に展開された読み取り用HTMLと、外置きの更新用DBは基準フォルダを分けている。
def resource_path(relative_path: str) -> Path:
    """
    HTMLなど、PyInstallerに同梱したファイルの場所を取得する。
    通常起動とEXE起動の両方に対応。
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent

    return base_path / relative_path


# 学習補足: __file__はこのPythonファイルの場所。resolve().parentで絶対パスの親を得る。
# 学習補足: EXE起動時のsys.executableは実行ファイルを指す。起動した作業フォルダには依存しない。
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

# 学習補足: template_folderを明示するため、index()のrender_templateがTEMPLATE_DIRを探せる。
app = Flask(
    __name__,
    template_folder=str(TEMPLATE_DIR)
)

# DBの置き忘れを分かりやすく検出
# 学習補足: sqlite3.connectだけなら存在しないDBを作るため、先に存在確認して置き忘れを検出する。
if not Path(DB).exists():
    raise FileNotFoundError(
        f"データベースが見つかりません。\n"
        f"次の場所に breaker_all_for_data.dbを置いてください。\n{DB}"
    )

# 追加項目の保存先テーブルを起動時に用意する
# 学習補足: モジュールをimportした時点でも実行される初期化。検証時には必ずDBごとコピーしてからimportする。
_conn = sqlite3.connect(DB)
ensure_extra_table(_conn)
_conn.commit()
_conn.close()


# 学習補足: SQL文字列と値の列を受け取り、辞書のリストを返す共通読み取り処理。空なら[]。
# 学習補足: 呼ぶたびに接続して閉じる。例外時はcloseまで到達しない点に注意。
def query(sql, params=()):
    conn = sqlite3.connect(DB)
    # 学習補足: sqlite3.Rowにより列名で参照できる。dict(r)への変換後はjsonifyでJSON化しやすい。
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    # 学習補足: ?プレースホルダーにparamsを順番に束縛する。値をSQL文字列へ直接埋め込まない。
    # 学習補足: ?の個数とparamsの個数が一致しないとProgrammingErrorになる。
    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# 学習補足: ソート用のタプルを返す。第1要素で単一数値→区切り文字を含む値→その他に分類する。
# 学習補足: 同じ分類では第2要素を比較する。範囲の包含検索を行う関数ではない。
def trip_sort_key(value):
    s = str(value).strip()

    try:
        return (0, float(s))
    # 学習補足: floatにできない文字列だけを捕捉し、次の形式判定を試す。異常をすべて握り潰す処理ではない。
    except ValueError:
        pass

    # 学習補足: 区切り文字の先頭側だけを数値化する。10-20と125-150-175も同じ分類になる。
    for sep in ["~", "～", "-"]:
        if sep in s:
            try:
                return (1, float(s.split(sep)[0]))
            except ValueError:
                pass

    return (2, s)


# --- フィルター用の選択肢を返す ---

# 学習補足: GET /api/optionsでoptions()を実行。index.htmlのloadOptions()が呼び出す。
@app.route("/api/options")
def options():
    # 学習補足: 内包表記で辞書のリストから1列を取り出す。DISTINCTは重複除去、ORDER BYは整列。
    # 学習補足: 各選択肢は全DBから取得し、他の選択条件と連動して候補を減らす処理はない。
    types    = [r["device_type"] for r in query("SELECT DISTINCT device_type FROM Sheet1 ORDER BY device_type")]
    markers   = [r["marker"]   for r in query("SELECT DISTINCT marker FROM Sheet1 ORDER BY marker")]
    poles    = [r["poles"]   for r in query("SELECT DISTINCT poles FROM Sheet5 ORDER BY poles")]
    frames   = [r["frame_af"] for r in query("SELECT DISTINCT frame_af FROM Sheet5 ORDER BY frame_af")]
    
    trips = [r["trip_at"] for r in query("SELECT DISTINCT trip_at FROM Sheet8")]
    # 学習補足: SQLではなくPythonで並べ直すため、数値と範囲表記を混在させて扱える。
    trips.sort(key=trip_sort_key)
    
    voltages = [r["voltage"] for r in query("SELECT DISTINCT voltage FROM Sheet2 ORDER BY voltage")]
    conns    = [r["connection_type"] for r in query("SELECT DISTINCT connection_type FROM Sheet6 ORDER BY connection_type")]
    accs     = [r["options"] for r in query("SELECT DISTINCT options FROM Sheet3 WHERE options IS NOT NULL ORDER BY options")]
    # 学習補足: JSONのキー名がJavaScriptのopt.device_types、opt.markersなどに対応する。
    return jsonify(device_types=types, markers=markers, poles=poles, frames=frames,
                   trips=trips, voltages=voltages, connections=conns, accessories=accs)


# --- 条件に合致する型式一覧（価格昇順）---

# 学習補足: GETのクエリ文字列を受ける。HTMLのdoSearch→fetch→この関数→query→JSON→renderCandidatesの順。
@app.route("/api/search")
def search():
    dtype   = request.args.get("device_type")#機器種別タブ
    marker   = request.args.get("marker")#メーカー選択
    # 学習補足: type=intは変換失敗時に既定値Noneを返す。文字列1.0はintにできず、極数条件が外れる。
    poles   = request.args.get("poles", type=int)#極数
    frame   = request.args.get("frame_af")#フレーム
    trip    = request.args.get("trip_at")#トリップ
    voltage = request.args.get("voltage")#使用電圧
    cap     = request.args.get("capacity", type=float)#必要遮断量
    conn_t  = request.args.get("connection_type")#接続方式
    acc     = request.args.get("accessory")#内部付属装置
    
    
    
    

    # 学習補足: 条件のSQL断片と値を別リストに蓄積する。追加する順番が対応している必要がある。
    wheres = [] #条件文のリスト
    params = []

    # Sheet5(価格・極数・フレーム) を基点にJOIN。形名単位に集約して重複を排除
    # 学習補足: Sheet5の各仕様を起点にSheet1の基本情報を結合。SQLのs1/s5はテーブルの別名。
    # 学習補足: 既存コメントは形名単位とするが、末尾のGROUP BYは型式・極数・フレームの3列単位。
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
    # 学習補足: 検索側はtripを文字列のまま完全一致。Sheet5とSheet8は型式に加えフレームも照合する。
    if trip:
        # Sheet8で trip_at が一致する model_name に絞る
        sql += " JOIN Sheet8 s8 ON s5.model_name = s8.model_name AND REPLACE(s5.frame_af,'AF','') = CAST(s8.frame_af AS TEXT)"
        wheres.append("s8.trip_at = ?"); params.append(trip)
    # 学習補足: 指定時のみSheet2をJOINする。容量はNULLを除外し、CAST(... AS REAL)で数値比較する。
    # 学習補足: 0はPythonでは偽なのでif capを通らない。非数値文字列のCAST結果にも注意。
    if voltage or cap:
        sql += " JOIN Sheet2 s2 ON s5.model_name = s2.model_name"
        wheres.append("s2.capacity IS NOT NULL")  # NULL=非対応なので除外
        if voltage:
            wheres.append("s2.voltage = ?"); params.append(voltage)
        if cap:
            wheres.append("CAST(s2.capacity AS REAL) >= ?"); params.append(cap)
    # 学習補足: 接続方式がある時のみSheet6と型式・極数でJOINする。
    if conn_t:
        sql += " JOIN Sheet6 s6 ON s5.model_name = s6.model_name AND s5.poles = s6.poles"
        wheres.append("s6.connection_type = ?"); params.append(conn_t)
        # 学習補足: 既知の不整合: この位置に対応する?は追加されていない。接続方式指定時に束縛数が不一致になる。
        params.append(cap)
    # 学習補足: 付属装置の完全一致。極数指定時にはSheet3のNULLを全極数共通として含める。
    if acc:
        sql += " JOIN Sheet3 s3 ON s5.model_name = s3.model_name"
        wheres.append("s3.options = ?"); params.append(acc)
        if poles:
            # Sheet3のpoles空欄は「全極数対応」の意味なので、空欄か一致のどちらかでよい
            wheres.append("(s3.poles IS NULL OR s3.poles = ?)"); params.append(poles)

    # 学習補足: 空ならWHERE句を作らない。ANDで全条件を同時に満たす行だけを残す。
    if wheres:
        sql += " WHERE " + " AND ".join(wheres)
    # 学習補足: NULL価格を後ろに送る式とMIN価格で整列する。ただし実DBのpriceはTEXTで、数値の安い順とは限らない。
    sql += " GROUP BY s1.model_name,s5.poles, s5.frame_af ORDER BY (MIN(s5.price) IS NULL), MIN(s5.price) ASC"

    return jsonify(query(sql, params)) #whereの?にparamsの値を入れてSQLを実行その結果をブラウザへ


# --- 型式の詳細情報 ---

# 学習補足: <model>はURLの一部を関数引数に渡す可変部分。refreshDetail()が型式をURLエンコードして呼ぶ。
@app.route("/api/detail/<model>")
def detail(model):
    poles   = request.args.get("poles",   type=int)
    frame   = request.args.get("frame_af")
    # 学習補足: 検索側と異なりfloat変換する。10-20等はNoneになり、詳細側でトリップ条件が外れる。
    trip    = request.args.get("trip_at", type=float)
    voltage = request.args.get("voltage")
    conn_t  = request.args.get("connection_type")
    acc     = request.args.get("accessory")

    # 学習補足: (model,)は要素1個のタプル。末尾カンマがない(model)は単なる括弧付き変数になる。
    basic = query("SELECT * FROM Sheet1 WHERE model_name=?", (model,))

    # Sheet2: 電圧で絞り込み
    # 学習補足: 詳細は巨大なJOINではなく、表ごとに必要な条件を組み立てる。配列が別々なので件数は一致しなくてよい。
    p2_w, p2_p = ["model_name=?"], [model]
    if voltage: p2_w.append("voltage=?"); p2_p.append(voltage)
    caps = query(f"SELECT voltage, capacity FROM Sheet2 WHERE {' AND '.join(p2_w)} ORDER BY voltage", p2_p)

    # Sheet4: 極数で絞り込み
    p4_w, p4_p = ["model_name=?"], [model]
    if poles: p4_w.append("poles=?"); p4_p.append(poles)
    dims = query(f"SELECT poles, dim_l, dim_w, dim_h, handle FROM Sheet4 WHERE {' AND '.join(p4_w)} ORDER BY poles", p4_p)

    # Sheet5: 極数・フレームで絞り込み
    p5_w, p5_p = ["model_name=?"], [model]
    if poles: p5_w.append("poles=?");    p5_p.append(poles)
    if frame: p5_w.append("frame_af=?"); p5_p.append(frame)
    prices = query(f"SELECT poles, frame_af, price, weight FROM Sheet5 WHERE {' AND '.join(p5_w)} ORDER BY price", p5_p)

    # Sheet6: 極数・接続方式で絞り込み
    p6_w, p6_p = ["model_name=?"], [model]
    if poles:  p6_w.append("poles=?");            p6_p.append(poles)
    if conn_t: p6_w.append("connection_type=?");  p6_p.append(conn_t)
    covers = query(f"SELECT poles, connection_type, cover_type FROM Sheet6 WHERE {' AND '.join(p6_w)} ORDER BY poles", p6_p)

    hlocks = query("SELECT handle_lock, handle_notes FROM Sheet7 WHERE model_name=?", (model,))

    # Sheet8: トリップ電流で絞り込み
    # 学習補足: この詳細SQLはframe_afで絞っていない。tripsはJSONに含まれるが、現HTMLの詳細表では使われない。
    p8_w, p8_p = ["model_name=?"], [model]
    if trip: p8_w.append("trip_at=?"); p8_p.append(trip)
    trips = query(f"SELECT frame_af, trip_at FROM Sheet8 WHERE {' AND '.join(p8_w)} ORDER BY trip_at", p8_p)

    # Sheet3: 極数・付属装置で絞り込み（poles空欄の行は全極数対応なので常に含める）
    p3_w, p3_p = ["model_name=?", "options IS NOT NULL"], [model]
    if poles: p3_w.append("(poles IS NULL OR poles=?)"); p3_p.append(poles)
    if acc:   p3_w.append("options=?"); p3_p.append(acc)
    accs = query(f"SELECT options, poles, notes FROM Sheet3 WHERE {' AND '.join(p3_w)}", p3_p)

    # extra_info: 登録済みの追加項目。
    # 条件カラムがNULLの行は「その条件では絞らず登録された」＝何にでも当てはまる扱い。
    # 条件が細かい行ほど後にマージして、具体的な値で上書きされるようにする。
    # 学習補足: 追加情報照合用の条件。辞書のキーはプログラム内の固定名で、SQL識別子に使う。
    cond = {"poles": poles, "frame_af": frame, "trip_at": trip,
            "voltage": voltage, "connection_type": conn_t, "options": acc}
    # 絞っていない条件（?がNULL）は制限しない。絞った条件だけ、
    # 「登録時に条件なし(NULL) or 一致」の行に限定する
    # 学習補足: 選択なし、保存行が共通、値が一致、のいずれかを許す。1条件につき同じ値を2回束縛する。
    where = " AND ".join(f"(? IS NULL OR {c} IS NULL OR {c} IS ?)" for c in cond)
    # 学習補足: NULLでない条件数を足す。条件数の少ない行から取り出し、具体的な行を後で上書きする。
    # 学習補足: 同じ条件数の行どうしの優先順位は明示されていない。
    specificity = " + ".join(f"({c} IS NOT NULL)" for c in cond)
    params = [model]
    for v in cond.values():
        params += [v, v]
    extra_rows = query(
        f"SELECT json(items) AS items FROM extra_info WHERE model_name = ? AND {where}"
        f" ORDER BY ({specificity})",
        params)
    # extra_rows = list( dict[str] -> str ,...)
    # exrta_rows = list( {"items": '{"newcol1":"v"}'}, {"items": '{"newcol2":"test1"}'},)
    extra = {}
    for r in extra_rows:
        # 学習補足: json(items)でBLOBをJSON文字列へ、json.loadsで辞書へ戻す。updateは同じキーを後の値で上書きする。
        extra.update(json.loads(r["items"]))#json.loads(str):str-> dict

    return jsonify(basic=basic, capacities=caps, dimensions=dims, prices=prices,
                   covers=covers, handle_locks=hlocks, trips=trips, accessories=accs,
                   extra=extra)


# 学習補足: 最初のHTMLを返す入口。テンプレートへ検索結果の変数を渡してはいない。
@app.route("/")
def index():
    return render_template("index.html")


#一つの個体に対して項目を追加したいならここをつかう
# 学習補足: POST専用の項目追加API。現在のHTMLは別URLに送るため、このAPIへつながっていない。
@app.route("/api/new_col", methods=["POST"])
def insert_new_col():
    #いま選択している詳細情報の条件を貰う（絞っていない条件はNone→NULLで保存）
    cond = {
        "model_name":      request.form.get("model_name"),
        "poles":           request.form.get("poles",   type=int),
        "frame_af":        request.form.get("frame_af"),
        "trip_at":         request.form.get("trip_at"),
        "voltage":         request.form.get("voltage"),
        "connection_type": request.form.get("connection_type"),
        "options":         request.form.get("accessory"),
    }
    #ユーザー入力:登録したい項目名とその項目の値をうけとる
    # 学習補足: 欠落値Noneをorで空文字に置き換えてからstripする。空白だけの項目名も必須チェックで弾く。
    new_column     = (request.form.get("new_column") or "").strip()
    new_column_val = request.form.get("new_column_value")

    if not cond["model_name"] or not new_column:
        return jsonify(ok=False, error="型式と項目名は必須です"), 400

    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    # 同じ条件の行がすでにあるか（NULL同士も一致させたいので = ではなく IS）
    # 学習補足: ISはNULLどうしも一致として扱う。既存の同条件行をrowid付きで探し、更新/新規挿入を選ぶ。
    where = " AND ".join(f"{c} IS ?" for c in cond)
    row = cur.execute(f"SELECT rowid, json(items) FROM extra_info WHERE {where}",
                      list(cond.values())).fetchone()
    if row:
        items = json.loads(row[1])
        items[new_column] = new_column_val  # 同じ項目名なら値を上書き
        # 学習補足: JSONBで保存する。SQLの列自体を増やすALTER TABLEではなくitems辞書のキーを増やす。
        cur.execute("UPDATE extra_info SET items = jsonb(?) WHERE rowid = ?",
                    (json.dumps(items, ensure_ascii=False), row[0]))
    else:#条件に一致する型式のなかのextra_infoになにもはいっていなかったら
        cols  = ", ".join(cond)
        marks = ", ".join("?" for _ in cond)
        cur.execute(f"INSERT INTO extra_info ({cols}, items) VALUES ({marks}, jsonb(?))",
                    list(cond.values()) + [json.dumps({new_column: new_column_val},
                                                      ensure_ascii=False)])
    # 学習補足: 更新を確定する。読み取り用queryとは異なり、書き込み後にcommitが必要。
    conn.commit()
    conn.close()
    return jsonify(ok=True, message=f"{new_column_val}を{new_column}に登録しました")


#まったく新しいデータはこちらから更新
# 学習補足: Excelアップロードの入口。request.formの文字列とは別に、request.filesからファイルを受け取る。
@app.route("/api/new_data", methods=["POST"])
def add_new_data():
    excelfile = request.files.get("excel_file")

    if excelfile is None or excelfile.filename == "":
        return jsonify(
            ok=False,
            error="Excelファイルが選択されていません"
        ), 400

    tmp_path = None
    # 学習補足: 固定名の作業DBを使う。同時アップロード同士の排他制御は実装されていない。
    db_tmp = DB + ".uploading"

    try:
        # アップロードされたExcelを一時ファイルとして保存
        # 学習補足: withで一時ファイルを開き、delete=Falseで閉じた後も残す。後片付けはfinallyに集約する。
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
        if os.path.exists(db_tmp):
            os.remove(db_tmp)

        # 元のDBをコピー
        # 学習補足: 既存DBのコピーを加工し、変換途中の失敗で元DBを直接壊すリスクを抑える。
        shutil.copyfile(DB, db_tmp)

        # コピーしたDBにExcelデータを追加
        # 学習補足: mode=appendだが、実装はシート内の対象型式の既存行を削除して入れ直す。単純な追記ではない。
        excel_to_sqlite(
            tmp_path,
            db_path=db_tmp,
            mode="append"
        )

        # 追加に成功した場合だけ本物のDBと入れ替える
        # 学習補足: 変換成功後にファイルを置換する。後のfinallyが失敗すると、更新済みでもHTTPエラーになり得る。
        os.replace(db_tmp, DB)

        return jsonify(
            ok=True,
            message=f"{excelfile.filename} のデータを追加しました"
        )

    # 学習補足: 取り込み本体の例外をログとJSONにする。finally内で新たに起きた例外はこのexceptでは捕捉されない。
    except Exception as e:
        # 黒い画面にも詳しいエラーを表示
        app.logger.exception("Excelデータの追加に失敗しました")

        return jsonify(
            ok=False,
            error=f"取り込みに失敗しました: {e}"
        ), 500

    # 学習補足: 成功・失敗どちらでも後片付けする。WindowsではExcelの読取ハンドルが残ると削除失敗を確認した。
    finally:
        # 一時Excelを削除
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

        # 失敗して一時DBが残っていた場合は削除
        if os.path.exists(db_tmp):
            os.remove(db_tmp)


def open_browser():
    webbrowser.open_new("http://127.0.0.1:5000")


# 学習補足: 直接起動した場合のみサーバーとタイマーを開始。importした検証ではサーバーは起動しない。
if __name__ == "__main__":
    # サーバーが起動してからブラウザを開くため、1秒待つ
    # 学習補足: 1秒後にブラウザーを開く予約。サーバーの準備完了を検査しているわけではない。
    threading.Timer(1.0, open_browser).start()

    # 本番用サーバーWaitressでFlaskアプリを起動
    # 学習補足: WaitressがHTTPを受けFlaskへ渡す。127.0.0.1は同じPCからの利用、threads=4は処理スレッド数。
    serve(app, host="127.0.0.1", port=5000, threads=4)
