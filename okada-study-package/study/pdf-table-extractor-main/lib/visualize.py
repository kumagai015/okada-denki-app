# 学習補足: VLMReaderの座標とテキストをPDF画像へ描く。青は表外枠、緑はセル、赤はヘッダー。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
"""visualize.py — 検出結果をページ画像に描いて目視確認するためのクラス。

出来上がった VLMReader を渡すだけで使う。ページやPDFの指定は reader が持って
いるものをそのまま使うので、ここでは指定しない。

    from lib import VLMReader, visualizer
    r = VLMReader("catalog.pdf", 173, orient="col", cache_path=..., cells_dir=...)
    V = visualizer(r)
    V.show()                  # 呼び出し元と同じ階層に p173_vis.png
    V.show("どこか/別名.png")   # 出力先を指定する場合
    V.show_all_header()       # 行/列ヘッダーを端末に一覧表示

（モジュール名を visualize、クラス名を Visualizer としているのは、
 `from lib import visualizer` がサブモジュールではなくクラスを指すようにするため。
 lib/__init__.py が visualizer という別名で公開している）

描き分け:
    青 : 表の外枠
    緑 : セルの区切り（結合セルは結合後の1枠として描く）
    赤 : ヘッダーのセル。左のラベル列(_rowheader_cols)か
         上のヘッダ行(_colheader_rows)に属するもの
    各セルの左上に、そのセルで検出した文字を小さく書く

座標は grid_detector.ZOOM 倍のピクセル系なので、描画も同じ倍率でレンダリングした
ページ画像に対して行う。
"""

import inspect
import os

import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .grid_detector import ZOOM

BLUE = (0, 90, 255)
GREEN = (0, 170, 60)
RED = (230, 30, 30)
TEXT = (190, 0, 190)
TEXT_HALO = (255, 255, 255)

# 線の太さ(px)。中身が見えなくならないよう細く保つ。区別は色でつける
CELL_W = 1
HEADER_W = 1
FRAME_W = 2

# 日本語が出せるフォント。無ければ PIL の既定フォントに落とす（英数字のみ）
_FONT_CANDIDATES = (
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", 0),
)


def _load_font(size: int):
    for path, index in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size, index=index)
            except OSError:
                continue
    return ImageFont.load_default()


class Visualizer:
    """VLMReader の検出結果を画像に描く。

        Visualizer(reader).show("out.png")
    """

    def __init__(self, reader):
        self._reader = reader

    def show_all_header(self):
        """行ヘッダー・列ヘッダーの両方を端末に並べて表示する。

        値そのものは reader.all_header() が返す。ここは整形だけを担当する。
        """
        header = self._reader.all_header()
        cols = [f"{key}({len(values)})" for key, values in header.items()]
        data = [[v.replace("\n", " / ") for v in values] for values in header.values()]
        nrows = max((len(d) for d in data), default=0)
        idx_width = max(len(str(nrows - 1)), 1) if nrows else 1
        col_widths = [max([len(c)] + [len(v) for v in d], default=len(c))
                      for c, d in zip(cols, data)]

        head = " " * idx_width + "  " + "  ".join(c.ljust(w) for c, w in zip(cols, col_widths))
        print(head)
        print("-" * len(head))
        for i in range(nrows):
            row = ((d[i] if i < len(d) else "").ljust(w) for d, w in zip(data, col_widths))
            print(str(i).rjust(idx_width) + "  " + "  ".join(row))
        print()

    def _page_image(self) -> Image.Image:
        r = self._reader
        doc = fitz.open(r._pdf_path)
        page = doc[r._page - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM))
        # frombuffer は pix のメモリを参照するだけなので、doc を閉じる前に複製する
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
        return Image.fromarray(img.copy())

    def _default_path(self) -> str:
        """未指定なら、show() を呼んだスクリプトと同じ階層に pNNN_vis.png を出す。

        lib 内のフレームを飛ばして最初の呼び出し元を探す。対話実行のように
        実体のあるファイルから呼ばれていない場合はカレントディレクトリに出す。
        """
        here = os.path.dirname(os.path.abspath(__file__))
        caller = os.getcwd()
        for frame in inspect.stack(0)[1:]:
            d = os.path.dirname(os.path.abspath(frame.filename))
            if d != here:
                caller = d if os.path.isdir(d) else os.getcwd()
                break
        return os.path.join(caller, f"p{self._reader._page:03d}_vis.png")

    def show(self, path: str | None = None, *, text: bool = True, font_size: int = 9,
             margin: int | None = 30, scale: float = 1.0) -> str:
        """検出結果を描いた画像を path に保存し、そのパスを返す。

        path      : 出力先。None なら呼び出し元と同じ階層の pNNN_vis.png
        text      : セルの文字を書き込むか
        font_size : 文字の大きさ(px)。セル幅に収まらない分は末尾を落とす
        margin    : 表の外側に残す余白(px)。None ならページ全体を出す
        scale     : 保存前の拡大率。細かい字を読みたいときに上げる
        """
        path = path or self._default_path()
        r = self._reader
        r._ensure_loaded()
        pc = r._page_cells
        if pc is None or not pc.rows or not pc.cols:
            raise ValueError(
                f"page {r._page} に表が検出されていないので描くものがない")

        rows, cols = pc.rows, pc.cols
        nr, nc = len(rows) - 1, len(cols) - 1
        img = self._page_image()
        draw = ImageDraw.Draw(img)

        def bbox(ri, ci, rs, cs):
            return (cols[ci], rows[ri],
                    cols[min(ci + cs, nc)], rows[min(ri + rs, nr)])

        # 緑→赤の順に描き、ヘッダーの枠が通常セルの枠に上書きされないようにする
        headers = []
        for (ri, ci), (rs, cs) in pc.cell_idx2span.items():
            if ci in r._rowheader_cols or ri in r._colheader_rows:
                headers.append((ri, ci, rs, cs))
            else:
                draw.rectangle(bbox(ri, ci, rs, cs), outline=GREEN, width=CELL_W)
        for ri, ci, rs, cs in headers:
            draw.rectangle(bbox(ri, ci, rs, cs), outline=RED, width=HEADER_W)

        draw.rectangle((cols[0], rows[0], cols[-1], rows[-1]),
                       outline=BLUE, width=FRAME_W)

        if text:
            font = _load_font(font_size)
            for (ri, ci), (rs, cs) in pc.cell_idx2span.items():
                s = " ".join((pc.cell_idx2text.get((ri, ci)) or "").split())
                if not s:
                    continue
                x1, y1, x2, _ = bbox(ri, ci, rs, cs)
                # セル幅からはみ出すぶんは落とす。全角基準で見積もる
                limit = max(1, int((x2 - x1 - 4) / max(1, font_size)))
                if len(s) > limit:
                    s = s[:limit] + "…"
                draw.text((x1 + 2, y1 + 1), s, font=font, fill=TEXT,
                          stroke_width=2, stroke_fill=TEXT_HALO)

        if margin is not None:
            img = img.crop((max(0, cols[0] - margin), max(0, rows[0] - margin),
                            min(img.width, cols[-1] + margin),
                            min(img.height, rows[-1] + margin)))
        if scale != 1.0:
            img = img.resize((round(img.width * scale), round(img.height * scale)),
                             Image.LANCZOS)

        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        img.save(path)
        return path
