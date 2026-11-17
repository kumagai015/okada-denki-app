#!/usr/bin/env python3
"""
Excel → SQLite 変換スクリプト
使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx>
"""

import sys
import sqlite3
import re
import json
import pandas as pd
from pathlib import Path

# アプリ側のextra_infoと同じ条件カラム（この順で保存する）
EXTRA_COND_COLS = ["model_name", "poles", "frame_af", "trip_at",
                   "voltage", "connection_type", "options"]


def sanitize_table_name(name: str) -> str:
    """シート名をSQLiteのテーブル名として使えるよう正規化する"""
    name = str(name).strip()
    name = re.sub(r"[^\w぀-ヿ一-鿿]", "_", name)
    if name and name[0].isdigit():
        name = "t_" + name
    return name or "sheet"


def drop_sparse_rows(df: pd.DataFrame, threshold: float = 0.8) -> tuple[pd.DataFrame, int]:
    """充填率がthreshold以上の列にNULLがある行を不完全とみなして削除する"""
    if len(df) <= 1:
        return df, 0
    fill_rates = df.notna().mean()
    required_cols = fill_rates[fill_rates >= threshold].index.tolist()
    if not required_cols:
        return df, 0
    before = len(df)
    df = df.dropna(subset=required_cols)
    return df, before - len(df)


def _py(v):
    """numpy型のままだとSQLiteやjsonに渡せないので素のPython型に直す"""
    return v.item() if hasattr(v, "item") else v


def save_new_items(conn, df, new_cols) -> int:
    """既存テーブルにない名前付き列を、追加項目としてextra_infoにJSONBで保存する"""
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
    saved = 0
    where = " AND ".join(f"{c} IS ?" for c in EXTRA_COND_COLS)
    for _, row in df.iterrows():
        items = {c: _py(row[c]) for c in new_cols if pd.notna(row[c])}
        if not items or pd.isna(row.get("model_name")):
            continue
        # その行にある条件カラムの値をそのまま登録条件にする（無い条件はNULL）
        cond = [_py(row[c]) if c in df.columns and pd.notna(row[c]) else None
                for c in EXTRA_COND_COLS]
        found = conn.execute(
            f"SELECT rowid, items FROM extra_info WHERE {where}", cond).fetchone()
        if found:
            merged = json.loads(found[1])
            merged.update(items)
            conn.execute("UPDATE extra_info SET items = ? WHERE rowid = ?",
                         (json.dumps(merged, ensure_ascii=False, default=str), found[0]))
        else:
            marks = ", ".join("?" for _ in EXTRA_COND_COLS)
            conn.execute(
                f"INSERT INTO extra_info ({', '.join(EXTRA_COND_COLS)}, items)"
                f" VALUES ({marks}, ?)",
                cond + [json.dumps(items, ensure_ascii=False, default=str)])
        saved += 1
    return saved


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
        for sheet in sheet_names:
            df = pd.read_excel(excel_path, sheet_name=sheet, header=0)
            df.columns = [
                sanitize_table_name(c) if str(c).startswith("Unnamed") else str(c).strip()
                for c in df.columns
            ]
            df = df.replace("", None)  # 空文字列はすべてNULLに統一
            if "model_name" in df.columns:
                before = len(df)
                df = df.dropna(subset=["model_name"])
                dropped = before - len(df)
                if dropped:
                    print(f"    （model_name空白の行を{dropped}件削除）")
            df, dropped = drop_sparse_rows(df)
            if dropped:
                print(f"    （他行と比べて空白が多い不完全な行を{dropped}件削除）")
            table = sanitize_table_name(sheet)
            # appendモードでは「型式単位の入れ替え」にする：
            # アップロードに含まれる型式の既存行を消してから入れるので、
            # 同じファイルの再アップロードは重複ではなく上書きになる
            if mode == "append" and "model_name" in df.columns:
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                    (table,)).fetchone()
                if not exists:
                    # 追加時の新しいシート＝新項目の一覧とみなす。
                    # テーブルは作らず、条件カラム以外の列をextra_infoへ保存する
                    item_cols = [c for c in df.columns if c not in EXTRA_COND_COLS]
                    if item_cols:
                        n = save_new_items(conn, df, item_cols)
                        print(f"  ✓ 新しいシート「{sheet}」→ 追加項目 {', '.join(item_cols)} を{n}件保存")
                    continue
                if exists:
                    # 既存テーブルにない列＝新しい項目。extra_infoにJSONBで保存する
                    existing_cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
                    new_cols = [c for c in df.columns if c not in existing_cols]
                    if new_cols:
                        n = save_new_items(conn, df, new_cols)
                        print(f"    （新しい項目 {', '.join(new_cols)} を追加項目として{n}件保存）")
                        df = df.drop(columns=new_cols)
                    models = df["model_name"].dropna().unique().tolist()
                    if models:
                        marks = ",".join("?" for _ in models)
                        cur = conn.execute(
                            f'DELETE FROM "{table}" WHERE model_name IN ({marks})', models)
                        if cur.rowcount:
                            print(f"    （既存の{cur.rowcount}行を新しいデータで入れ替え）")
            df.to_sql(table, conn, if_exists=mode, index=False)
            print(f"  ✓ シート「{sheet}」→ テーブル「{table}」({len(df)}行)")
        conn.commit()
    finally:
        conn.close()

    print(f"\nDB保存先: {db_path}")
    return str(db_path)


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


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python3 excel_to_sqlite.py <Excelファイル.xlsx> [出力.db]")
        sys.exit(1)

    excel_file = sys.argv[1]
    out_db = sys.argv[2] if len(sys.argv) > 2 else None

    db_file = excel_to_sqlite(excel_file, out_db)
    show_tables(db_file)

#コマンド
# python3 sys.argv[0] sys.argv[1] sys.argv[2]