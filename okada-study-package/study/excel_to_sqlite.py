#!/usr/bin/env python3
"""
Excel → SQLite 変換スクリプトex
使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx>
"""

import sys
import sqlite3
import json
# 学習補足: pandasのDataFrameでExcelを表として扱う。sqlite3はPython標準ライブラリ。
import pandas as pd
from pathlib import Path

# アプリ側のextra_infoと同じ条件カラム（この順で保存する）
# 学習補足: 追加項目の登録単位となる7列。SQLの?の並びとcondの値の並びを統一する基準。
EXTRA_COND_COLS = ["model_name", "poles", "frame_af", "trip_at",
                   "voltage", "connection_type", "options"]


# 学習補足: CREATE TABLE IF NOT EXISTSは未作成時だけ作る。既存表の型・制約を修正する機能はない。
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


# 学習補足: NumPyスカラーのitem()があればPython標準の数値等へ変換する。JSON化とSQLite束縛の互換性を補う。
def _py(v):
    """numpy型のままだとSQLiteやjsonに渡せないので素のPython型に直す"""
    return v.item() if hasattr(v, "item") else v


# 学習補足: 入力は接続、DataFrame、未知列名リスト。出力は保存対象になった行数（新規行数だけではない）。
def save_new_items(conn, df, new_cols) -> int:
    """既存テーブルにない名前付き列を、追加項目としてextra_infoにJSONBで保存する"""
    ensure_extra_table(conn)
    saved = 0
    where = " AND ".join(f"{c} IS ?" for c in EXTRA_COND_COLS)
    # 学習補足: 行番号は使わず各行をSeriesとして読む。未知列のうち欠損でない値だけitemsにする。
    for _, row in df.iterrows():
        items = {c: _py(row[c]) for c in new_cols if pd.notna(row[c])}
        # 学習補足: 値がない行、型式がない行はcontinueで飛ばす。空の追加情報を登録しない。
        if not items or pd.isna(row.get("model_name")):
            continue
        # その行にある条件カラムの値をそのまま登録条件にする（無い条件はNULL）
        # 学習補足: 条件列が無い・値が欠損ならNone→SQL NULLにする。条件のない共通情報として扱われる。
        cond = [_py(row[c]) if c in df.columns and pd.notna(row[c]) else None
                for c in EXTRA_COND_COLS]
        # 学習補足: IS ?でNULLも照合する。fetchoneは最初の1行かNone。複数の同条件行を防ぐUNIQUE制約はない。
        found = conn.execute(
            f"SELECT rowid, json(items) FROM extra_info WHERE {where}", cond).fetchone()
        if found:#もし既存の条件を満たす個体があったらrowid指定で更新
            merged = json.loads(found[1])
            # 学習補足: 同条件行に辞書をマージし、同名の項目は新しい値に置換。元の別キーは維持する。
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


# 学習補足: 型注釈str | Noneは文字列またはNone。戻り値は保存先の文字列。
# 学習補足: 既定replaceは各Excelシートのテーブル再作成、Webからはappendを明示する。
def excel_to_sqlite(excel_path: str, db_path: str | None = None, mode: str = "replace") -> str:
    """mode="replace": テーブルを作り直す（初回変換用）
    mode="append": 既存テーブルに行を追加する（アプリからのデータ追加用）"""
    excel_path = Path(excel_path)
    if not excel_path.exists():
        raise FileNotFoundError(f"Excelファイルが見つかりません: {excel_path}")

    # 学習補足: 出力パス省略時は入力Excelの拡張子だけ.dbに変える。アプリ側DBの名前を自動参照するわけではない。
    if db_path is None:
        db_path = excel_path.with_suffix(".db")
    db_path = Path(db_path)

    # 学習補足: シート一覧を取得。現実装はxls.close()を呼ばず、Windowsで後の一時Excel削除に影響し得る。
    xls = pd.ExcelFile(excel_path)
    sheet_names: list[str] = xls.sheet_names
    print(f"シート数: {len(sheet_names)}")

    conn = sqlite3.connect(db_path)
    try:
        ensure_extra_table(conn)  # DBを作り直したときも追加項目テーブルが揃うように
        for sheet in sheet_names:
            # 学習補足: header=0は1行目を列名にする。先頭の列名に付いた空白は次の処理で削る。
            df = pd.read_excel(excel_path, sheet_name=sheet, header=0)
            df.columns = [str(c).strip() for c in df.columns]
            df = df.replace("", None)  # 空文字列はすべてNULLに統一
            if "model_name" in df.columns:
                before = len(df)
                # 学習補足: 型式のない行を除外。Excelの最終行番号とDBのレコード数が違う理由の一つ。
                df = df.dropna(subset=["model_name"])

            table = str(sheet).strip()
            # appendモードでは「型式単位の入れ替え」にする：
            # アップロードに含まれる型式の既存行を消してから入れるので、
            # 同じファイルの再アップロードは重複ではなく上書きになる
            # 学習補足: 既存表・型式列のあるシートに対する特別処理。この条件を満たさない場合は後のto_sqlへ直行する。
            if mode == "append" and "model_name" in df.columns:
                # そのsheetのテーブルが存在するか
                # 学習補足: sqlite_masterはDBの表などの定義を持つ管理情報。ユーザーの製品データではない。
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                    (table,)).fetchone()
                # 学習補足: 未知シートは新テーブルを作らず、条件列以外を追加情報として保存して次シートへ進む。
                if not exists:
                    # 既存でないテーブルのとき
                    # テーブルは作らず、条件カラム以外の列をextra_infoへ保存する
                    new_cols = [c for c in df.columns if c not in EXTRA_COND_COLS]
                    if new_cols:
                        n = save_new_items(conn, df, new_cols)
                    continue
                
                # 学習補足: PRAGMA table_infoの各行の2番目が列名。既存スキーマとExcel列名を比較する。
                existing_cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]#既存テーブルの列名一覧
                new_cols = [c for c in df.columns if c not in existing_cols]#その中に含まれていない項目はあたらしい項目
                if new_cols:
                    n = save_new_items(conn, df, new_cols)
                    print(f"    （新しい項目 {', '.join(new_cols)} を追加項目として{n}件保存）")
                    df = df.drop(columns=new_cols)
                # 学習補足: 欠損除去→重複除去→リスト化。削除対象はExcelに載った型式の集合。
                models = df["model_name"].dropna().unique().tolist()
                if models:
                    # 学習補足: IN (?, ?, ...)を型式数に合わせて作る。ここに実際の型式文字列を直接連結しない。
                    marks = ",".join("?" for _ in models)
                    cur = conn.execute(
                        f'DELETE FROM "{table}" WHERE model_name IN ({marks})', models)
                    if cur.rowcount:
                        print(f"    （既存の{cur.rowcount}行を新しいデータで入れ替え）")
            # 学習補足: DataFrameを表に書き込む。index=FalseはDataFrameの行番号を余分なDB列にしない。
            # 学習補足: append前のDELETEと合わせて、シートごと・型式ごとの入れ替えになる。
            df.to_sql(table, conn, if_exists=mode, index=False)
            print(f"  ✓ シート「{sheet}」→ テーブル「{table}」({len(df)}行)")
        conn.commit()
    # 学習補足: 変換途中の例外でもDB接続を閉じる。すべてのシート更新が単一トランザクションとは断定できない。
    finally:
        conn.close()

    print(f"\nDB保存先: {db_path}")
    return str(db_path)


# 学習補足: CLI確認用。COUNT(*)で行数、PRAGMAで列名を表示する。Web画面は呼び出さない。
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


# 学習補足: コマンドライン実行時だけ引数を読み変換する。app.pyからのimportではこの部分は実行されない。
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx> [出力.db]")
        sys.exit(1)

    excel_file = sys.argv[1]
    out_db = sys.argv[2] if len(sys.argv) > 2 else None

    db_file = excel_to_sqlite(excel_file, out_db)
    show_tables(db_file)