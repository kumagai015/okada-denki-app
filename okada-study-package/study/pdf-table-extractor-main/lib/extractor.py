# 学習補足: 検出点を格子に対応付け、境界線まで横と縦のspanを伸ばす。visited集合で同じ領域を重複処理しない。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
"""
extractor.py — 表構造(罫線)から構造化データを抽出するパイプライン

  _text_with_bbox() 戻り値 : [(text, x1, y1, x2, y2), ...]（ピクセル座標）
  self.rows / self.cols  : 格子線のY/X座標リスト（ピクセル）
  r, c = セルを区間で見た時の区間idx
  cell_idx2span (detect_merges戻り値) : {(r, c): (span_r, span_c)}  マージセル左上 → スパン数
  _rowheader_cols() 戻り値 : {c1, c2,..} サブセルのcolインデックスが要素左側のヘッダーになるところまで
  _colheader_rows() 戻り値 : {r1, r2,..} 上記の転置。上のヘッダ帯になるところまでのrowインデックス
"""

import bisect
import numpy as np

from .grid_detector import LINE_TOL, CORNER_TOL


class TableExtractor:

    def __init__(self):
        # すべて extract_grid_points() の結果を呼び出し側が差し込む
        self.img = None
        self.grid_points = None
        self.rows = None
        self.cols = None
        self._binary = None

    # 学習補足: 指定帯のインク比率を列ごとに求め、最大値がしきい値以上なら縦境界ありとする。
    def _has_vline(self, y0, y1, x, tol=LINE_TOL, cov_threshold=0.9) -> bool:
        # (1) 高さ=y1-y0, 幅=5px の短冊を切り出す
        # (2) インクなら True の2次元配列
        # (3) 列ごとに縦方向の平均 → 長さ5の配列になる
        # (4) その5つのうち最大値だけ採用
        # (5) 0.9 以上か
    
        b = self._binary
        h, w = b.shape[:2]
        x_lo, x_hi = max(0, x - tol), min(w, x + tol + 1)
        y0c, y1c = max(0, y0), min(h, y1)
        if x_lo >= x_hi or y0c >= y1c:
            return False
        return float((b[y0c:y1c, x_lo:x_hi] > 0).mean(axis=0).max()) >= cov_threshold

    # 学習補足: 縦線判定の行列を入れ替えた処理。横境界のインク被覆率を見る。
    def _has_hline(self, y, x0, x1, tol=LINE_TOL, cov_threshold=0.9) -> bool:
        """_has_vlineの軸を入れ替えただけの対称版。"""
        b = self._binary
        h, w = b.shape[:2]
        y_lo, y_hi = max(0, y - tol), min(h, y + tol + 1)
        x0c, x1c = max(0, x0), min(w, x1)
        if y_lo >= y_hi or x0c >= x1c:
            return False
        return float((b[y_lo:y_hi, x0c:x1c] > 0).mean(axis=1).max()) >= cov_threshold

    def _rowheader_cols(self, cell_idx2span) -> set[int]:
        """行ラベル領域(左側の項目列)の列インデックス集合を返す。"""
        col0_spans = [cs for (_, c), (rs, cs) in cell_idx2span.items() if c == 0]
        if not any(rs > 1 for (_, c), (rs, cs) in cell_idx2span.items() if c == 0):
            return set()
        ncols = len(self.cols) - 1
        return set(range(min(max(col0_spans), ncols)))

    def _colheader_rows(self, cell_idx2span) -> set[int]:
        """列ヘッダー領域(上のヘッダ帯)の行インデックス集合を返す。
        _rowheader_cols の転置版。行0に錨を持つセルの縦スパン最大が帯の深さ。

        帯の深さを bbox から測る（最上段セルの下辺の最大）方法と違い、
        文字の無い結合セルも構造として数えるので帯が浅く出ない。
        """
        row0_spans = [rs for (r, _), (rs, cs) in cell_idx2span.items() if r == 0]
        if not any(cs > 1 for (r, _), (rs, cs) in cell_idx2span.items() if r == 0):
            return set()
        nrows = len(self.rows) - 1
        return set(range(min(max(row0_spans), nrows)))

    # マージセル検出

    # 学習補足: 格子角の存在と縦横境界を使い、各セルの開始位置と行列spanを辞書にする。
    def detect_merges(self, corner_tol=CORNER_TOL):
        """
        理論上の格子点と実際に検出した格子点を対応させる。
        対応しなかった箇所は罫線なし＝結合セルとみなし、
        対応できてる格子点だけをつかって結合セルを走査する。
        Returns: cell_idx2span : {(r, c): (span_r, span_c)}  マージセル左上 → スパン数
        """
        nrows = len(self.rows) - 1
        ncols = len(self.cols) - 1
        if nrows <= 0 or ncols <= 0:
            return {}

        rows_arr = self.rows
        cols_arr = self.cols
        nR, nC = len(rows_arr), len(cols_arr)
        ce = np.zeros((nR, nC), dtype=bool)
        for y, x in self.grid_points:
            r_idx = bisect.bisect_left(rows_arr, y)
            c_idx = bisect.bisect_left(cols_arr, x)
            
            min_dist = float('inf')
            best_ri = -1
            best_ci = -1
            
            for dr in [-1, 0]:
                for dc in [-1, 0]:
                    ri, ci = r_idx + dr, c_idx + dc
                    if 0 <= ri < nR and 0 <= ci < nC:
                        dy = abs(rows_arr[ri] - y)
                        dx = abs(cols_arr[ci] - x)
                        
                        # 許容範囲内に入っているか確認
                        if dy <= corner_tol and dx <= corner_tol:
                            dist = dy**2 + dx**2
                            
                            if dist < min_dist:
                                min_dist = dist
                                best_ri = ri
                                best_ci = ci
            
            # 最も近かった1点だけをTrueにする
            if best_ri != -1 and best_ci != -1:
                ce[best_ri, best_ci] = True
        cell_idx2span = {} #key:v:spanどこまでのびるか
        visited: set = set()

        for r in range(nrows):
            for c in range(ncols):
                if (r, c) in visited or not ce[r, c]:
                    visited.add((r, c))
                    continue

                yt, yb = self.rows[r], self.rows[r + 1]

                col_span = 1
                while c + col_span < ncols:
                    xb = self.cols[c + col_span]
                    if self._has_vline(yt, yb, xb):
                        break
                    col_span += 1

                row_span = 1
                while r + row_span < nrows:
                    yb2 = self.rows[r + row_span]
                    xl, xr = self.cols[c], self.cols[min(c + col_span, ncols)]
                    if self._has_hline(yb2, xl, xr):
                        break
                    row_span += 1

                cell_idx2span[(r, c)] = (row_span, col_span)
                for dr in range(row_span):
                    for dc in range(col_span):
                        visited.add((r + dr, c + dc))

        return cell_idx2span

    # 学習補足: 格子インデックスとspanを矩形座標へ変換し、空でない文字列と組にする。
    def _text_with_bbox(self, cell_idx2text, cell_idx2span) -> list:
        """[(text, x1, y1, x2, y2), ...] を返す。"""
        result = []
        for (r, c), (rs, cs) in cell_idx2span.items():
            text = cell_idx2text.get((r, c), "").strip()
            if not text:
                continue
            x1, y1 = self.cols[c], self.rows[r]
            x2 = self.cols[min(c + cs, len(self.cols) - 1)]
            y2 = self.rows[min(r + rs, len(self.rows) - 1)]
            result.append((text, x1, y1, x2, y2))
        return result


