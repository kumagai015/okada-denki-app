# 学習補足: 検出・認識・キャッシュ・空間クエリをつなぐ。select後は条件をリセットし、ページの読取結果は保持する。 Webアプリ本体とは別系統。docs/13-supplement.md参照。


import json
import os
from pathlib import Path

import cv2
import fitz
from PIL import Image

from .extractor import TableExtractor
from .query import CheckResult, col_filter, _norm
from .cut_cells import (
    dedup_coords, detect_image_cells,
    render_crop_image, preprocess_cell, CROP_ZOOM, ZOOM,
)
from .grid_detector import extract_grid_points
from .vlm import load_model, predict, SimplifiedToJapanese

# リポジトリ直下(lib/ の親)。絶対パスを直書きするとディレクトリを動かすたびに
# 壊れるので、このファイルの位置から辿る
ROOT = Path(__file__).resolve().parent.parent

DEFAULT_PDF = str(ROOT / "三菱ノーヒューズ遮断器・漏電遮断器　低圧遮断器総合カタログ 25A版.pdf")
DEFAULT_CACHE = str(ROOT / "cache" / "cells.json")
DEFAULT_CELLS_DIR = str(ROOT / "cells_preprocessed")


MIN_GRID_ROWS = 5
MIN_GRID_COLS = 3
SAVE_EVERY = 20


class PageCells:
    def __init__(self, rows, cols, cell_idx2span, cell_idx2text, image_cells_bbox):
        self.rows = rows
        self.cols = cols
        self.cell_idx2span = cell_idx2span
        self.cell_idx2text = cell_idx2text
        self.image_cells_bbox = image_cells_bbox

    @classmethod
    def empty(cls) -> "PageCells":
        """表ではないページ用。クエリは素直に空リストを返す。"""
        return cls([], [], {}, {}, set())


# 学習補足: JSON配列を(page,row,col)キーの辞書へ変え、検索しやすくする。
def _load_cache(path: str) -> dict:
    """キャッシュ(json)を読み、(page, row, col) で引ける dict にして返す。"""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    return {(r["page"], r["row"], r["col"]): r for r in records}


# 学習補足: 一時JSONを書き終わってからos.replaceで置換する。途中までのファイルを本体にしない。
def _save_cache(path: str, cell_by_key: dict):
    """キャッシュを書き出す。書き切ってから置き換えるので、
    途中で中断されても既存ファイルが壊れない。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(list(cell_by_key.values()), f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# 学習補足: 既存キャッシュの矩形も照合し、未読セルだけ前処理と認識を行う。必要時にモデルをロード。
def ensure_page_cells(page: int, pdf_path: str = DEFAULT_PDF,
                       cache_path: str = DEFAULT_CACHE,
                       cells_dir: str = DEFAULT_CELLS_DIR,
                       min_rows: int = MIN_GRID_ROWS,
                       min_cols: int = MIN_GRID_COLS) -> PageCells:
    doc = fitz.open(pdf_path)
    ext = TableExtractor()
    ext.img, ext._binary, ext.grid_points, ext.rows, ext.cols = \
        extract_grid_points(doc, page - 1)   # 罫線検出
    ext.cols = dedup_coords(ext.cols)
    ext.rows = dedup_coords(ext.rows)

    nrows, ncols = len(ext.rows) - 1, len(ext.cols) - 1
    if nrows < min_rows or ncols < min_cols:
        # 表ではないページ。ここで抜けないと、写真や図から拾った罫線ノイズで
        # 作られたゴミセルをVLMに読ませ、キャッシュにも書き込んでしまう
        return PageCells.empty()

    cell_idx2span = ext.detect_merges()
    image_cell_rc = detect_image_cells(doc, page - 1, cell_idx2span, ext.cols, ext.rows)

    cell_by_key = _load_cache(cache_path)
    cache_dirty = False

    os.makedirs(cells_dir, exist_ok=True)

    crop_img = None
    model = processor = to_jp = None
    cell_idx2text: dict = {}
    image_cells_bbox: set = set()

    def span2bbox(r, c, rs, cs):
        x1, y1 = ext.cols[c], ext.rows[r]
        x2 = ext.cols[min(c + cs, ncols)]
        y2 = ext.rows[min(r + rs, nrows)]
        return x1, y1, x2, y2

    for (r, c), (rs, cs) in cell_idx2span.items():
        key = (page, r, c)
        x1, y1, x2, y2 = span2bbox(r, c, rs, cs)
        
        #絵画判定
        if (r, c) in image_cell_rc:
            image_cells_bbox.add((x1, y1, x2, y2))
            continue
        
        # キャッシュされたものを採用
        cached_cell = cell_by_key.get(key) #keyのレコード(dict)
        if (cached_cell is not None and cached_cell.get("bbox") == [x1, y1, x2, y2] #<-本当にいま必要なセル範囲の一致するか（page,r,cだけでは変更があったとき一意に判別できない）
                and cached_cell.get("vlm_text") is not None):
            cell_idx2text[(r, c)] = cached_cell["vlm_text"]
            continue


        # クロップ+前処理からやり直し、必要ならVLMで読み直す
        if crop_img is None:
            crop_img = render_crop_image(doc, page - 1)
        Hc, Wc = crop_img.shape[:2]
        crop_scale = CROP_ZOOM / ZOOM
        xc1, yc1 = max(0, round(x1 * crop_scale)), max(0, round(y1 * crop_scale))
        xc2, yc2 = min(Wc, round(x2 * crop_scale)), min(Hc, round(y2 * crop_scale))
        crop = crop_img[yc1:yc2, xc1:xc2]
        cell_img, symbol = preprocess_cell(crop)

        fname = f"p{page:03d}_r{r:03d}c{c:03d}.png"
        cv2.imwrite(os.path.join(cells_dir, fname), cell_img)

        if symbol:
            # 図形判定されていた場合VLMにとおさない
            text = symbol
        else:
            if model is None:
                model, processor = load_model()
                to_jp = SimplifiedToJapanese()
            pil_image = Image.fromarray(cv2.cvtColor(cell_img, cv2.COLOR_BGR2RGB))
            text = to_jp(predict(model, processor, pil_image))

        cell_by_key[key] = {
            "image": fname, "page": page, "row": r, "col": c,
            "bbox": [x1, y1, x2, y2],
            "symbol": symbol, "vlm_text": text,
        }
        cache_dirty = True
        cell_idx2text[(r, c)] = text

        # 途中で中断されてもそれまでの結果が失われないよう定期的に書き出す
        if len(cell_by_key) % SAVE_EVERY == 0:
            _save_cache(cache_path, cell_by_key)

    if cache_dirty:
        _save_cache(cache_path, cell_by_key)

    return PageCells(ext.rows, ext.cols, cell_idx2span, cell_idx2text, image_cells_bbox)


class VLMReader:

    # メソッドが使える表の向き。row=左に項目、col=上に項目
    _ROW_METHODS = ("where_col", "rows")   # 左項目表: 行ラベルから右へ値を取る
    _COL_METHODS = ("cols", "where_row")  # 上項目表: 列ヘッダから下へ値を取る

    def __init__(self, pdf_path: str, page: int,
                 orient: str | None = None,
                 cache_path: str | None = None,
                 cells_dir: str | None = None,
                 min_rows: int = MIN_GRID_ROWS, min_cols: int = MIN_GRID_COLS):
        if orient not in (None, "row", "col"):
            raise ValueError(f"orient は 'row'/'col'/None のいずれか（受取: {orient!r}）")
        self._orient = orient
        self._pdf_path = pdf_path
        # キャッシュはページ番号をキーにするため、PDFごとに分けないと
        # 別PDFの同じページ番号のキャッシュを取り違える
        self._cache_path = cache_path or DEFAULT_CACHE
        self._cells_dir = cells_dir or DEFAULT_CELLS_DIR
        self._page = page
        self._min_rows = min_rows
        self._min_cols = min_cols
        self._loaded = False
        self._col_keys: tuple = ()
        self._row_keys: tuple = ()
        self._row_anchor: str | None = None
        self._row_split: bool = False
        self._col_tree_parent: str | None = None
        self._col_split: bool = False
        self._text_with_bbox: list = []
        self._label_right: int | None = None
        self._header_bottom: int | None = None
        self._image_cells: set = set()
        # 可視化(lib.Visualizer)が使う。クエリ層は _text_with_bbox しか見ない
        self._page_cells: PageCells | None = None
        self._rowheader_cols: set = set()
        self._colheader_rows: set = set()

    # 学習補足: _loadedを確認して読取処理の繰返しを避ける。ページデータはクエリ条件と別に保持。
    def _ensure_loaded(self):
        if self._loaded:
            return
        pc = ensure_page_cells(self._page, pdf_path=self._pdf_path,
                                cache_path=self._cache_path,
                                cells_dir=self._cells_dir,
                                min_rows=self._min_rows, min_cols=self._min_cols)

        ext = TableExtractor()
        ext.rows, ext.cols = pc.rows, pc.cols
        # 左のラベル帯と上のヘッダ帯は同時に存在しうる（クロス集計表）。
        # orient はクエリの向きであって表の構造ではないので、両方とも見る
        rhc = ext._rowheader_cols(pc.cell_idx2span)
        self._label_right = ext.cols[max(rhc) + 1] if rhc else None
        chr_ = ext._colheader_rows(pc.cell_idx2span)
        self._header_bottom = ext.rows[max(chr_) + 1] if chr_ else None
        self._text_with_bbox = ext._text_with_bbox(pc.cell_idx2text, pc.cell_idx2span)
        self._image_cells = pc.image_cells_bbox
        self._page_cells = pc
        self._rowheader_cols, self._colheader_rows = rhc, chr_
        self._loaded = True

    # 学習補足: orientと操作方向が違えばValueErrorにする。誤った軸の操作を早く検出する。
    def _require(self, method: str, need: str):
        """orient が指定されていて need と一致しなければ弾く。
        orient=None（未指定）なら従来どおり無制限に通す。"""
        if self._orient is not None and self._orient != need:
            other = self._COL_METHODS if need == "col" else self._ROW_METHODS
            raise ValueError(
                f"orient={self._orient!r} の表に {method}() は使えない"
                f"（{need} 向きメソッド）。{other} を使うか orient を見直す")

    @staticmethod
    def norm(s: str) -> str:
        """空白・改行を除去した照合用テキストを返す。
        select結果のpathやall_header()のラベルを部分一致で調べるときに使う"""
        return _norm(s)

    # 学習補足: 選択条件だけを空に戻す。画像・読取済みページのキャッシュは消さない。
    def _reset_query(self):
        self._col_keys = ()
        self._row_keys = ()
        self._row_anchor = None
        self._row_split = False
        self._col_tree_parent = None
        self._col_split = False

    def all_header(self) -> dict:
        """
        全コラムを返す。
        """
        self._ensure_loaded()
        cell_list = self._text_with_bbox

        if not cell_list:
            return {'vertical': [], 'horizontal': []}

        tol = 8

        # 縦コラム閾値: extractor が構造検出した行ラベルゾーン右端。
        # 検出できないページ（左端に縦結合なし）は最左セルの右端で代用
        if self._label_right is not None:
            v_threshold = self._label_right
        else:
            x_left = min(x1 for _, x1, _, _, _ in cell_list)
            v_threshold = max((x2 for _, x1, _, x2, _ in cell_list
                               if abs(x1 - x_left) <= tol), default=x_left)

        vertical = [t for t, x1, y1, x2, y2 in
                    sorted(cell_list, key=lambda c: (c[2], c[1]))
                    if x2 <= v_threshold + tol and t]

        # 横コラム: 縦コラム右辺より右にあるセルの最上段 + その下の子ヘッダ
        h_cells = [(t, x1, y1, x2, y2) for t, x1, y1, x2, y2 in cell_list
                   if x1 >= v_threshold - tol and t.strip()]
        if h_cells:
            top_y1 = min(y1 for _, _, y1, _, _ in h_cells)
            top = [c for c in h_cells if abs(c[2] - top_y1) <= tol]
            # ヘッダ帯の下端 = 最上段セルが届く一番下（縦結合しているセルの下辺）。
            # extractor が構造から出せていればそれを使う。bbox から測ると
            # 文字の無い結合セルが top に入らず帯が浅く出ることがある
            band_bottom = (self._header_bottom if self._header_bottom is not None
                           else max(c[4] for c in top))

            header = list(top)
            # 最上段より浅いセル(=帯の途中で終わるセル)の真下に、その x 範囲に
            # 収まる子ヘッダがあれば追加する。データ行まで飲み込まないよう
            # 「帯の中」かつ「親の真下」の両方を満たすセルだけを対象にする
            queue = list(top)
            while queue:
                _, px1, _, px2, py2 = queue.pop()
                if py2 >= band_bottom - tol:
                    continue
                for c in h_cells:
                    t, x1, y1, x2, y2 = c
                    if (abs(y1 - py2) <= tol and y2 <= band_bottom + tol
                            and x1 >= px1 - tol and x2 <= px2 + tol
                            and c not in header):
                        header.append(c)
                        queue.append(c)

            horizontal = [t for t, x1, y1, x2, y2 in
                          sorted(header, key=lambda c: (c[2], c[1]))]
        else:
            horizontal = []

        return {'vertical': vertical, 'horizontal': horizontal}

    def cols(self, parent_val: str, split: bool = False) -> "VLMReader":
        self._require("cols", "col")
        self._ensure_loaded()
        self._col_tree_parent = parent_val
        self._col_split = split
        return self

    def where_col(self, name: str, val: str) -> "VLMReader":
        self._require("where_col", "row")
        self._ensure_loaded()
        self._col_keys = self._col_keys + (str(name), str(val))
        return self

    def where_row(self, name: str, val: str) -> "VLMReader":
        self._require("where_row", "col")
        self._ensure_loaded()
        self._row_keys = self._row_keys + (str(name), str(val))
        return self

    def rows(self, label: str, split: bool = False) -> "VLMReader":
        self._require("rows", "row")
        self._ensure_loaded()
        self._row_anchor = str(label)
        self._row_split = split
        return self

    def select(self) -> list:
        try:
            return self._select()
        finally:
            # クエリ状態をリセット。次のチェーンに where 等が持ち越されない
            self._reset_query()

    def _select(self) -> list:
        self._ensure_loaded()

        cell_list = self._text_with_bbox
        image_cells = self._image_cells
        label_right = self._label_right

        if self._col_tree_parent is not None:
            if self._col_keys:
                # col_tree_select は where_col の列絞りを参照しないため、
                # 黙って無視するのではなくエラーにする
                raise ValueError(
                    "where_col() と cols() は併用できない。"
                    "行を絞って列の値を取るには where_row().cols() を使う")
            if self._row_anchor is not None:
                raise ValueError(
                    "cols() と rows() は併用できない。"
                    "行を絞るには where_row().cols() を使う")
            cr = CheckResult(text_with_bbox=cell_list,
                             image_cells=image_cells, row_keys=self._row_keys,
                             label_right=label_right)
            return cr.col_tree_select(self._col_tree_parent, split=self._col_split)

        if self._row_keys:
            # rows() ルートは where_row の行絞りを参照しないため、
            # 黙って無視するのではなくエラーにする
            raise ValueError(
                "where_row() は cols() と組み合わせてのみ有効。"
                "列を絞って行の値を取るには where_col().rows() を使う")

        if self._row_anchor is None:
            # 値の取り出しは空間探索(行アンカー or 列ツリー)でしか行わないため、
            # どちらも指定されていなければ返すものがない
            raise ValueError(
                "rows() か cols() のどちらかが必要。"
                "行ラベルから値を取るなら rows('ラベル')、"
                "列ヘッダから値を取るなら cols('ヘッダ') を指定する")

        # col_keys が空なら col_filter は列窓を持たない CheckResult を
        # 返すだけなので、where_col() の有無で分岐する必要はない
        cr = col_filter(cell_list, *self._col_keys,
                        image_cells=image_cells, label_right=label_right)
        return cr.row(self._row_anchor, split=self._row_split).select()
