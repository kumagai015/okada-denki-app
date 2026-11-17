# 学習補足: PDFをZOOM倍で画像化し、二値化・縦横のモルフォロジー処理・最大連結成分・外枠補完を経て座標を返す。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
import cv2
import fitz
import numpy as np

# ページ描画に使うズーム倍率。ピクセル座標 = PDFポイント座標 * ZOOM。
# rows/cols/grid_points をピクセルで持つ以上、PDF座標と行き来する箇所は
# すべてこの値を使う（cut_cells / extractor が import して使う）
ZOOM = 2

# px 単位のしきい値。ZOOM を変えたときに一緒にずれないよう pt から導出する
COORD_MIN_GAP = round(2.5 * ZOOM)   # これ未満しか離れていない座標は同じ罫線
LINE_TOL = round(1.0 * ZOOM)        # 罫線位置の許容ずれ(_has_vline/_has_hline)
CORNER_TOL = round(5.0 * ZOOM)      # 格子点と理論座標の対応づけ許容ずれ
SNAP_MAX = round(2.0 * ZOOM)        # 格子点座標を罫線本体へ寄せる最大距離


# 学習補足: 長さしきい値未満でも上下が横罫線に接する短い縦線を救う。
def _rescue_short_vlines(binary, v_lines, h_lines, line_min_length, min_len=8):
    """line_min_length に満たず消えた短い縦仕切り線（例: 極数の 3|4）を救済する。
    上下両端が横線に接する縦線候補だけを罫線とみなす（文字ストロークは接しない）。"""
    v_short = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((min_len, 1), np.uint8))
    v_short = cv2.subtract(v_short, v_lines)
    h_near = cv2.dilate(h_lines, np.ones((3, 1), np.uint8))

    rescued = np.zeros_like(binary)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(v_short, connectivity=8)
    for i in range(1, num):
        x, y, w, h = stats[i, :4]
        if h >= line_min_length or w > 4:
            continue
        top = h_near[y, x:x + w].any()
        bot = h_near[y + h - 1, x:x + w].any()
        if top and bot:
            
            region = labels[y:y + h, x:x + w] == i
            rescued[y:y + h, x:x + w][region] = 255
    return rescued


# 学習補足: 座標近傍の罫線画素数を比較し、強い線へ寄せて近接候補をまとめる。
def _resolve_coords(coords, profile, max_shift=SNAP_MAX, min_gap=COORD_MIN_GAP):
    """格子点由来の座標を、実際の罫線の位置に合わせて整える。
    coordsはcolsかrows罫線の座標が要素

    profile は軸ごとの罫線画素数（valid_v/valid_h の投影）。
    """
    if profile is None or not len(coords):
        return coords
    n = len(profile)
    snapped = []
    for c in coords:
        if not (0 <= c < n): #表の座標の範囲内か
            snapped.append(c)
            continue
        lo, hi = max(0, c - max_shift), min(n, c + max_shift + 1)
        seg = profile[lo:hi]
        best = lo + int(np.argmax(seg)) #[lo, hi]の範囲内で一番画素が多いポイントを探索
        snapped.append(best if seg.max() > profile[c] else c)

    def strength(c):
        return profile[c] if 0 <= c < n else 0

    out = []
    # 線を本来の本数にもどす
    for c in sorted(set(snapped)):
        if out and c - out[-1] < min_gap: # 座標がちかすぎるもの
            if strength(c) > strength(out[-1]): # ｃのほうが画素数が多い
                out[-1] = c 
        else:
            out.append(c)
    return out


# 学習補足: 画像化→二値化→縦横罫線→最大成分→外枠補完→交点の重心→座標補正の入口。
def extract_grid_points(doc, page_index):
    """
    PDFページから格子点を検出する
    """
    page = doc[page_index]
    pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM))
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 4
    )

    line_min_length = 15
    v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((line_min_length, 1), np.uint8))
    h_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((1, line_min_length), np.uint8))
    v_lines = cv2.bitwise_or(v_lines, _rescue_short_vlines(binary, v_lines, h_lines, line_min_length))

    # かすれで表が分断されないよう、ラベリング前に少し太らせて繋ぐ
    all_lines = cv2.dilate(cv2.bitwise_or(v_lines, h_lines), np.ones((3, 3), np.uint8))

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(all_lines, connectivity=8)
    main_table_mask = np.zeros_like(binary)
    if num_labels > 1:
        largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        main_table_mask[labels == largest_label] = 255
    else:
        main_table_mask = all_lines

    valid_v = cv2.bitwise_and(v_lines, main_table_mask)
    valid_h = cv2.bitwise_and(h_lines, main_table_mask)

    ys, xs = np.where(cv2.bitwise_or(valid_v, valid_h) > 0)
    if len(ys):
        # 外枠合成
        t, b, l, r = ys.min(), ys.max(), xs.min(), xs.max()
        valid_h[t:t + 2, l:r + 1] = 255 #上枠
        valid_h[b - 1:b + 1, l:r + 1] = 255 #下枠
        valid_v[t:b + 1, l:l + 2] = 255  #左枠
        valid_v[t:b + 1, r - 1:r + 1] = 255 #右枠
        
    v_thick = cv2.dilate(valid_v, np.ones((3, 3), np.uint8))
    h_thick = cv2.dilate(valid_h, np.ones((1, 3), np.uint8))

    joints = cv2.bitwise_and(v_thick, h_thick) #交点
    _, _, _, centroids = cv2.connectedComponentsWithStats(joints) #ラベリング交点重心

    grid_points = [(int(round(p[1])), int(round(p[0]))) for p in centroids[1:]]
    cols = sorted(set(p[1] for p in grid_points))
    rows = sorted(set(p[0] for p in grid_points))

    # 重心座標を罫線本体へ寄せて束ねる。表の内側だけを数え、表外のノイズに引かれないようにする
    if len(ys):
        cols = _resolve_coords(cols, (valid_v[t:b + 1, :] > 0).sum(axis=0))
        rows = _resolve_coords(rows, (valid_h[:, l:r + 1] > 0).sum(axis=1))

    return img, binary, grid_points, rows, cols
