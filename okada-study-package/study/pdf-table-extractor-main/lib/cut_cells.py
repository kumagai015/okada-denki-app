# 学習補足: 画像セルとの重なり判定、罫線除去、幾何記号の判定、拡大と余白付与を行う。座標倍率の違いに注意。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
import cv2
import numpy as np
import fitz
from .grid_detector import ZOOM, COORD_MIN_GAP

CROP_ZOOM = 6


# 学習補足: セル矩形とPDF画像の重なり面積比から、読み取り対象外の画像セルを識別する。
def detect_image_cells(doc, page_index: int, cell_idx2span: dict, cols, rows,
                        overlap_threshold: float = 0.3) -> set:

    img_infos = doc[page_index].get_image_info()
    if not img_infos:
        return set()

    image_cells = set()
    ncols, nrows = len(cols) - 1, len(rows) - 1
    for (r, c), (rs, cs) in cell_idx2span.items():
        x1, y1 = cols[c], rows[r]
        x2 = cols[min(c + cs, ncols)]
        y2 = rows[min(r + rs, nrows)]
        cell_area = (x2 - x1) * (y2 - y1)
        if cell_area <= 0:
            continue

        px1, py1, px2, py2 = x1 / ZOOM, y1 / ZOOM, x2 / ZOOM, y2 / ZOOM
        overlap_area = 0.0
        for info in img_infos:
            bx0, by0, bx1, by1 = info["bbox"]
            ox1, oy1 = max(px1, bx0), max(py1, by0)
            ox2, oy2 = min(px2, bx1), min(py2, by1)
            if ox2 > ox1 and oy2 > oy1:
                overlap_area += (ox2 - ox1) * (oy2 - oy1) * ZOOM * ZOOM

        if overlap_area / cell_area >= overlap_threshold:
            image_cells.add((r, c))
    return image_cells


# 学習補足: 隣接座標の差が小さい候補を除く。入力の座標順が意味を持つ。
def dedup_coords(vals, min_gap: int = COORD_MIN_GAP) -> list:
    """罫線が互いに近すぎるとき間引く
    """
    if len(vals) <= 1:
        return vals
    arr = np.array(vals, dtype=float)
    # 先頭は比較相手がいないので無条件で残す(diffで1つ減る分をここで戻す)
    keep = np.concatenate(([True], np.diff(arr) >= min_gap))
    return [int(v) for v, k in zip(arr, keep) if k]


def render_crop_image(doc, page_index: int):
    """セル切り出し専用に、格子検出とは別倍率(CROP_ZOOM)でページを再レンダリングする。"""
    page = doc[page_index]
    pix = page.get_pixmap(matrix=fitz.Matrix(CROP_ZOOM, CROP_ZOOM))
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)



SCALE = 2
PAD = 8


def _erase_ruling_lines(gray, thin_px=8, edge_tol=1, fill_ratio=0.35):
    h, w = gray.shape
    ink = (gray < 180).astype(np.uint8)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    out = gray.copy()
    line_mask = np.zeros((h, w), np.uint8)
    for i in range(1, num):
        x, y, cw, ch, area = stats[i]
        spans_h = x <= edge_tol and x + cw >= w - edge_tol
        spans_v = y <= edge_tol and y + ch >= h - edge_tol
        is_line = (spans_h and ch <= thin_px) or (spans_v and cw <= thin_px)
        is_frame = spans_h and spans_v and area < fill_ratio * cw * ch
        if is_line or is_frame:
            line_mask[labels == i] = 1
    if line_mask.any():
        line_mask = cv2.dilate(line_mask, np.ones((5, 5), np.uint8))
        out[line_mask > 0] = 255
    return out


def _erase_faint_border_lines(gray, depth: int = 3, tol: int = 15, uniform: float = 0.9):
    """画像の縁に残る「芯まで薄い」罫線を削る。"""
    bg = float(np.median(gray))
    out = gray.copy()
    h, w = out.shape

    def is_faint_line(vec) -> bool:
        return float((vec < bg - tol).mean()) >= uniform

    for y in range(min(depth, h)):
        if not is_faint_line(out[y]):
            break
        out[y] = 255
    for y in range(h - 1, max(h - 1 - depth, -1), -1):
        if not is_faint_line(out[y]):
            break
        out[y] = 255
    for x in range(min(depth, w)):
        if not is_faint_line(out[:, x]):
            break
        out[:, x] = 255
    for x in range(w - 1, max(w - 1 - depth, -1), -1):
        if not is_faint_line(out[:, x]):
            break
        out[:, x] = 255
    return out

#切り取ったセルの中にある罫線を削除
def clean_cell_borders(gray):
    h, w = gray.shape
    if h > 4 and w > 4:
        gray = gray[1:h - 1, 1:w - 1]  # 罫線のアンチエイリアシングによる1px程度のにじみを除去
    return _erase_faint_border_lines(_erase_ruling_lines(gray))


SYMBOL_MIN_AREA = 50
SYMBOL_MIN_DOT_AREA = 20


# 学習補足: 輪郭数、穴、円形度、凸包、頂点数から単独記号を判定。判定不能ならNone。
def classify_symbol(gray, min_circ: float = 0.75, tri_circ=(0.45, 0.72), min_solidity: float = 0.85):
    """セルの中身が単独の幾何記号(○△⊙)ならその文字を返す。記号でなければNone。"""
    ink = (gray < 180).astype(np.uint8)
    cnts, hier = cv2.findContours(ink, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return None
    hier = hier[0]

    tops = [i for i in range(len(cnts)) if hier[i][3] == -1 and cv2.contourArea(cnts[i]) >= SYMBOL_MIN_AREA]
    if len(tops) != 1:
        return None
    i = tops[0]
    c = cnts[i]
    area = cv2.contourArea(c)
    perim = cv2.arcLength(c, True)
    if perim == 0:
        return None

    holes = [k for k in range(len(cnts)) if hier[k][3] == i]
    if len(holes) != 1:
        return None
    dots = [k for k in range(len(cnts))
            if hier[k][3] in holes and cv2.contourArea(cnts[k]) >= SYMBOL_MIN_DOT_AREA]

    hull = cv2.convexHull(c)
    hull_area = cv2.contourArea(hull)
    if hull_area <= 0 or area / hull_area < min_solidity:
        return None
    verts = len(cv2.approxPolyDP(hull, 0.04 * cv2.arcLength(hull, True), True))
    circ = 4 * np.pi * area / (perim * perim)

    if circ >= min_circ and verts >= 6:
        return "⊙" if dots else "○"
    if not dots and verts == 3 and tri_circ[0] <= circ <= tri_circ[1]:
        return "△"
    return None


# 学習補足: 切出し画像の罫線を消し、記号を分類してから拡大・余白追加した画像を返す。
def preprocess_cell(crop) -> tuple:
    """切り出したセル画像(BGR)を、VLMに渡せる状態まで後処理する。
    """
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = clean_cell_borders(gray)
    symbol = classify_symbol(gray)
    img = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    img = cv2.resize(img, (img.shape[1] * SCALE, img.shape[0] * SCALE), interpolation=cv2.INTER_CUBIC)
    img = cv2.copyMakeBorder(img, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    return img, symbol
