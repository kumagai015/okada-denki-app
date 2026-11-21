# =============================================================================
# このファイルの役割
# Excelの各シートをSQLiteへ変換します。replaceは初回作成、appendは追加・入替です。
# 既存表にない列はextra_infoへJSON保存します。元の実行処理は変更していません。
# =============================================================================

#!/usr/bin/env python3
"""
Excel → SQLite 変換スクリプトex
使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx>
"""

import sys
import sqlite3
import json
import pandas as pd
from pathlib import Path

# アプリ側のextra_infoと同じ条件カラム（この順で保存する）
EXTRA_COND_COLS = ["model_name", "poles", "frame_af", "trip_at",
                   "voltage", "connection_type", "options"]


# -----------------------------------------------------------------------------
# ensure_extra_table(conn)
# 追加項目用テーブルがなければ作ります。入力はDB接続、戻り値はありません。
# NULLの条件列は「その条件では絞っていない」という意味です。
# -----------------------------------------------------------------------------
def ensure_extra_table(conn):
    """追加項目の保存先。条件カラムはNULL=「その条件では絞っていない」の意味"""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS extra_info (
            model_name      TEXT NOT NULL,
            poles           INTEGER,
            frame_af        TEXT,
            trip_at         REAL,
            voltage         TEXT,
            connection_type TEXT,
            options         TEXT,
            items           BLOB NOT NULL
        )
    """)


# -----------------------------------------------------------------------------
# _py(v)
# pandas/numpy由来の値をSQLiteやJSONが扱える通常のPython型へ変換します。
# item()を持つ値だけ変換し、それ以外はそのまま返します。
# -----------------------------------------------------------------------------
def _py(v):
    """numpy型のままだとSQLiteやjsonに渡せないので素のPython型に直す"""
    return v.item() if hasattr(v, "item") else v


# -----------------------------------------------------------------------------
# save_new_items(conn, df, new_cols)
# 既存テーブルにないExcel列をextra_infoへJSON保存します。append時に呼ばれます。
# 入力はDB接続、DataFrame、新列名。戻り値は保存対象として処理した件数です。
# 各行について、同条件があればUPDATE、なければINSERTします。
# -----------------------------------------------------------------------------
def save_new_items(conn, df, new_cols) -> int:
    """既存テーブルにない名前付き列を、追加項目としてextra_infoにJSONBで保存する"""
    ensure_extra_table(conn)
    saved = 0
    # 各条件列に ? を1個ずつ作ります。ISなのでNULL同士も一致します。
    where = " AND ".join(f"{c} IS ?" for c in EXTRA_COND_COLS)
    for _, row in df.iterrows():
        # 新しい列のうち、欠損していない値だけを辞書へ入れます。
        items = {c: _py(row[c]) for c in new_cols if pd.notna(row[c])}
        if not items or pd.isna(row.get("model_name")):
            continue
        # その行にある条件カラムの値をそのまま登録条件にする（無い条件はNULL）
        cond = [_py(row[c]) if c in df.columns and pd.notna(row[c]) else None
                for c in EXTRA_COND_COLS]
        found = conn.execute(
            f"SELECT rowid, json(items) FROM extra_info WHERE {where}", cond).fetchone()
        if found:#もし既存の条件を満たす個体があったらrowid指定で更新
            # 既存JSONを辞書へ戻し、新しい項目を統合してUPDATEします。
            merged = json.loads(found[1])
            merged.update(items)
            conn.execute("UPDATE extra_info SET items = jsonb(?) WHERE rowid = ?",
                         (json.dumps(merged, ensure_ascii=False, default=str), found[0])) # .dumps: 辞書 → JSON文字列（dump string）
        else:#なかったら挿入　条件をいれて
            marks = ", ".join("?" for _ in EXTRA_COND_COLS)
            conn.execute(
                f"INSERT INTO extra_info ({', '.join(EXTRA_COND_COLS)}, items)"
                f" VALUES ({marks}, jsonb(?))",
                cond + [json.dumps(items, ensure_ascii=False, default=str)])
        saved += 1
    return saved


# -----------------------------------------------------------------------------
# excel_to_sqlite(excel_path, db_path=None, mode="replace")
# Excelの全シートを同名のSQLiteテーブルへ保存する中心関数です。
# app.pyからの追加時、またはこのファイルの直接実行時に呼ばれます。
# 入力はExcelパス、出力DB、保存モード。戻り値はDBパスの文字列です。
# -----------------------------------------------------------------------------
def excel_to_sqlite(excel_path: str, db_path: str | None = None, mode: str = "replace") -> str:
    """mode="replace": テーブルを作り直す（初回変換用）
    mode="append": 既存テーブルに行を追加する（アプリからのデータ追加用）"""
    excel_path = Path(excel_path)
    if not excel_path.exists():
        raise FileNotFoundError(f"Excelファイルが見つかりません: {excel_path}")

    if db_path is None:
        db_path = excel_path.with_suffix(".db")
    db_path = Path(db_path)

    xls = pd.ExcelFile(excel_path)
    sheet_names: list[str] = xls.sheet_names
    print(f"シート数: {len(sheet_names)}")

    conn = sqlite3.connect(db_path)
    try:
        ensure_extra_table(conn)  # DBを作り直したときも追加項目テーブルが揃うように
        for sheet in sheet_names:
            # header=0はExcelの1行目を列名として読む指定です。
            df = pd.read_excel(excel_path, sheet_name=sheet, header=0)
            df.columns = [str(c).strip() for c in df.columns]
            df = df.replace("", None)  # 空文字列はすべてNULLに統一
            if "model_name" in df.columns:
                before = len(df)
                df = df.dropna(subset=["model_name"])

            table = str(sheet).strip()
            # appendモードでは「型式単位の入れ替え」にする：
            # アップロードに含まれる型式の既存行を消してから入れるので、
            # 同じファイルの再アップロードは重複ではなく上書きになる
            if mode == "append" and "model_name" in df.columns:
                # そのsheetのテーブルが存在するか
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                    (table,)).fetchone()
                if not exists:
                    # 既存でないテーブルのとき
                    # テーブルは作らず、条件カラム以外の列をextra_infoへ保存する
                    new_cols = [c for c in df.columns if c not in EXTRA_COND_COLS]
                    if new_cols:
                        n = save_new_items(conn, df, new_cols)
                    continue
                
                # PRAGMA table_infoで既存テーブルの列名一覧を取得します。
                existing_cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]#既存テーブルの列名一覧
                new_cols = [c for c in df.columns if c not in existing_cols]#その中に含まれていない項目はあたらしい項目
                if new_cols:
                    n = save_new_items(conn, df, new_cols)
                    print(f"    （新しい項目 {', '.join(new_cols)} を追加項目として{n}件保存）")
                    df = df.drop(columns=new_cols)
                models = df["model_name"].dropna().unique().tolist()
                if models:
                    marks = ",".join("?" for _ in models)
                    # 同じ型式の既存行を消してから追加し、再取込時の重複を防ぎます。
                    cur = conn.execute(
                        f'DELETE FROM "{table}" WHERE model_name IN ({marks})', models)
                    if cur.rowcount:
                        print(f"    （既存の{cur.rowcount}行を新しいデータで入れ替え）")
            # DataFrameをSQLiteへ保存します。modeでreplace/appendが切り替わります。
            df.to_sql(table, conn, if_exists=mode, index=False)
            print(f"  ✓ シート「{sheet}」→ テーブル「{table}」({len(df)}行)")
        conn.commit()
    finally:
        conn.close()

    print(f"\nDB保存先: {db_path}")
    return str(db_path)


# -----------------------------------------------------------------------------
# show_tables(db_path)
# DBのテーブル名、行数、列名を表示する確認用関数です。
# 入力はDBパス、戻り値はありません。直接実行後に呼ばれます。
# -----------------------------------------------------------------------------
def show_tables(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [r[0] for r in cur.fetchall()]
    print(f"\n--- テーブル一覧 ({db_path}) ---")
    for t in tables:
        cur.execute(f'SELECT COUNT(*) FROM "{t}"')
        count = cur.fetchone()[0]
        cur.execute(f'PRAGMA table_info("{t}")')
        cols = [r[1] for r in cur.fetchall()]
        print(f"  {t}: {count}行, 列={cols}")
    conn.close()


# 直接実行時の入口です。argv[1]がExcel、argv[2]が任意の出力DBです。
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx> [出力.db]")
        sys.exit(1)

    excel_file = sys.argv[1]
    out_db = sys.argv[2] if len(sys.argv) > 2 else None

    db_file = excel_to_sqlite(excel_file, out_db)
    show_tables(db_file)