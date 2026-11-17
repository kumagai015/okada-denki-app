# 学習補足: SQLではなく矩形の重なりで行/列の範囲を絞る。階層を再帰探索し、重複しないpath/valueを作る。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
"""
query.py — col()/row()/select() のクエリ層

col_filter : where_col のキーで列窓を絞った CheckResult を返す
CheckResult : text_with_bbox の空間探索でセル値を返す（見つからなければ空リスト）

"""

import re

_RE_WS = re.compile(r'[\s　]+/[\s　]+|[\s　]+')


def _norm(s: str) -> str:
    return _RE_WS.sub('', s)


def col_filter(text_with_bbox, *keys, image_cells=None, label_right=None):
    """keys（名前, 値, ...）で列窓を絞る CheckResult を返す。"""
    return CheckResult(text_with_bbox=text_with_bbox, col_keys=keys,
                       image_cells=image_cells, label_right=label_right)



class CheckResult:
    """col_filter() の返り値。.row(key).select() で結果を取得する。"""

    def __init__(self, text_with_bbox=None,
                 col_keys=(), image_cells=None, row_keys=(), label_right=None):
        self._text_with_bbox: list = text_with_bbox if text_with_bbox is not None else []
        self._col_keys: tuple = col_keys
        self._row_keys: tuple = row_keys
        self._col0: str | None = None
        self._image_cells: set = image_cells if image_cells is not None else set()
        self._label_right: int | None = label_right  # 行ラベルゾーン右端x（extractor由来）
        self._col_x_ranges: list[tuple[float, float]] = []
        self._split: bool = False

    def row(self, key: str, split: bool = False) -> "CheckResult":
        c = CheckResult(text_with_bbox=self._text_with_bbox, col_keys=self._col_keys,
                        image_cells=self._image_cells, label_right=self._label_right)
        c._col_x_ranges = list(self._col_x_ranges)
        c._col0 = key
        c._split = split
        return c

    # 学習補足: split指定時は空白ごとの複数値、通常は空白を除いた単一値に変換する。
    def _emit_values(self, raw: str) -> list:
        """値セルの生テキスト（空白保持）を出力形式にする。
        split=True なら空白・改行ごとに分割、通常は従来通り空白除去で1値。"""
        if self._split:
            return [v for v in raw.split() if v]
        n = _norm(raw)
        return [n] if n else []

    # 学習補足: pathとvalueのタプルをseen集合で調べ、同じ結果を重複追加しない。
    def _add_result(self, results, seen, path, raw):
        """raw を emit し、(path, value) が未出のものだけ results に積む。"""
        for value in self._emit_values(raw):
            key = (tuple(path), value)
            if key not in seen:
                seen.add(key)
                results.append({'path': list(path), 'value': value})

    # 範囲の解決（列x / 行y 共通）

    # 学習補足: 名前と値のペアごとに候補の帯を狭める。Noneは未制限、空リストは該当なし。
    def _stage_ranges(self, keys, extract):
        """keys（名前, 値, ...）を 2 つずつのペアで段階的に窓を絞り込む。
        extract(cell) -> (lo, hi, t1, t2)。lo,hi が範囲軸の帯、t1,t2 が直交軸の帯。
        値セルの候補は名前セルと直交軸の帯が重なるものを優先する。
        同値のセルが複数残れば窓も複数（曖昧なクエリは全組み合わせを返す方針）。
        Returns: 各段の窓リスト [[(lo, hi), ...], ...]"""
        stages = []
        windows = None  # None = まだ無制限
        for i in range(0, len(keys) - 1, 2):
            name = _norm(str(keys[i]))
            target = _norm(str(keys[i + 1]))

            # 名前ラベルのセルの直交軸帯（例: 列絞りなら名前セルの y 帯）
            name_bands = [extract(c)[2:4] for c in self._text_with_bbox
                          if _norm(c[0]) == name]

            cands = []
            for c in self._text_with_bbox:
                if _norm(c[0]) != target:
                    continue  # テキスト不一致
                e = extract(c) #横幅で絞り込むならc:(text, x1, y1, x2, y2) -> (x1, x2, y1, y2)
                if windows is None or any(e[0] < w2 and e[1] > w1
                                          for w1, w2 in windows):
                    cands.append(e)  # 前段のどれかの窓と重なるものだけ

            # 名前セルと同じ帯にいる候補を優先（同値が別ヘッダ行にいる場合の混同防止）。
            # 名前セルが見つからない/帯が合う候補がないときは従来どおり全候補
            named = []
            for e in cands:
                for b1, b2 in name_bands:
                    if e[2] < b2 and e[3] > b1:  # 候補の帯が名前セルの帯と重なる
                        named.append(e)
                        break
            if named:
                cands = named

            if not cands:
                stages.append([])  # 条件を満たすセルなし。空の窓 = 該当なしの印
                break
            windows = sorted({(e[0], e[1]) for e in cands})  # 候補全部の帯が窓
            stages.append(windows)
        return stages

    # 学習補足: 列条件のx範囲を取得し、求めた段階別の範囲を保持する。
    def _find_col_x_range(self):
        """
        where()でキャッシュした横幅範囲を参照する
        すでにあったら一番最近、なかったら_stage_ranges
        """
        if not self._col_keys or not self._text_with_bbox:
            return None
        if self._col_x_ranges:
            return self._col_x_ranges[-1]
        # extract: (x1, x2, y1, y2)
        self._col_x_ranges = self._stage_ranges(
            self._col_keys,
            lambda c: (c[1], c[3], c[2], c[4]))
        return self._col_x_ranges[-1] if self._col_x_ranges else None

    # 学習補足: 行条件のy範囲を取得。列方向の処理と軸を入れ替える。
    def _find_row_y_range(self):
        """row_keys（where_row）の y 窓リスト。_find_col_x_range の転置版。"""
        if not self._row_keys or not self._text_with_bbox:
            return None
        # extract: (y1, y2, x1, x2)
        stages = self._stage_ranges(
            self._row_keys,
            lambda c: (c[2], c[4], c[1], c[3]))
        return stages[-1] if stages else None

    # 絵セル判定

    def _is_image_cell(self, x1, y1, x2, y2, tol=8) -> bool:
        return any(abs(x1 - ix1) <= tol and abs(y1 - iy1) <= tol and
                   abs(x2 - ix2) <= tol and abs(y2 - iy2) <= tol
                   for ix1, iy1, ix2, iy2 in self._image_cells)

    def _is_diagram_label(self, text, cx1, cy1, cy2, anchor_x2, tol=8) -> bool:
        if len(_norm(text)) > 3 or abs(cx1 - anchor_x2) > tol:
            return False
        return any(abs(ix2 - cx1) <= tol and iy1 < cy2 and iy2 > cy1
                   for _, iy1, ix2, iy2 in self._image_cells)


    # 学習補足: 親の右側に接する子を列挙して再帰へ渡す。隣の兄弟までの高さで有効範囲を制限する。
    def _traverse_children(self, parent_x2, parent_y1, parent_y2, threshold_x, tol=8):
        """親の右辺 parent_x2 に接し [parent_y1, parent_y2] に重なる子セルを列挙し、
        各子を DFS してリーフを集める。
        子の上端は親の帯にクランプする。掲載ページ欄のように複数の親行を
        またぐ縦マージセルでも子は子（操作にとって→F形→231）だが、帯まで
        マージ元の高さのままだと兄弟行の帯が上に伸び、
        値が「帯を丸ごと覆うセルなし」で落ちる
        Returns: [(path, leaf_y1, leaf_y2), ...]"""
        cells = sorted(
            [(t, x1, max(y1, parent_y1), x2, y2) for t, x1, y1, x2, y2 in self._text_with_bbox
             if parent_x2 - tol <= x1 <= parent_x2 + tol * 2
             and y1 < parent_y2 and y2 > parent_y1
             and x2 <= threshold_x + tol],
            key=lambda c: c[2]
            
        )
        results = []
        for i, cell in enumerate(cells):
            effective_y2 = cells[i + 1][2] if i + 1 < len(cells) else parent_y2  # 次兄弟の上端 or 親の下端
            results += self._traverse_hierarchy(cell, effective_y2, parent_x2, threshold_x, tol)
        return results

    # 学習補足: 子孫のpathを作り、値境界または子なしで葉にする。図注記はpathへ加えず通過する。
    def _traverse_hierarchy(self, node, effective_y2, parent_x2, threshold_x, tol=8):
        """
        Returns: [(path_parts, leaf_y1, leaf_y2), ...]
        """
        text, cx1, cy1, cx2, cy2 = node

        # リーフ: 右辺が値境界に到達
        if abs(cx2 - threshold_x) <= tol:
            return [([text], cy1, effective_y2)]

        sub = self._traverse_children(cx2, cy1, effective_y2, threshold_x, tol)

        # 図注記スキップ: パスに名乗らず素通し。リーフ昇格もしない
        if (self._is_image_cell(cx1, cy1, cx2, cy2, tol) or
                self._is_diagram_label(text, cx1, cy1, cy2, parent_x2, tol)):
            return sub

        if sub:
            return [([text] + sp, ly1, ly2) for sp, ly1, ly2 in sub]
        return [([text], cy1, effective_y2)]  # 子なし: 自分がリーフ

    # 値セル取得

    # 学習補足: 対象の縦帯を覆い、選択した列範囲に属する値セルを探す。
    def _find_value_cells(self, y_top, y_bot, col_x_windows, tol=8):
        """
        y=[y_top, y_bot] の帯を丸ごと覆い、col_x_windows のどれかに入るセルを返す。
        全被覆条件なので縦マージセル（複数行共通の値）も各サブ行で拾える。
        境界を数px またぐだけの隣接行セルは帯を覆えないので混入しない。
        """
        if not col_x_windows:
            return [] 
        parent_ws = self._col_x_ranges[-2] if len(self._col_x_ranges) >= 2 else None

        def in_range(x1, x2):
            for w1, w2 in col_x_windows:
                # 窓を丸ごと覆うマージセルは常に含める（複数列共通の値）
                if x1 <= w1 + tol and x2 >= w2 - tol:
                    return True
                if x1 < w2 and x2 > w1:
                    # 多段絞り込み時は x1 が親窓の中にあること（隣列の混入防止）
                    if parent_ws is None or any(p1 - tol <= x1 < p2
                                                for p1, p2 in parent_ws):
                        return True
            return False

        cells = sorted(
            [(x1, text) for text, x1, y1, x2, y2 in self._text_with_bbox
             if (y1 <= y_top + tol and y2 >= y_bot - tol) #yが範囲ないか
             and in_range(x1, x2)],# xが範囲内か
            key=lambda c: c[0]
        )
        return [t for _, t in cells]

    # 空間探索

    def _select_col0_spatial(self):
        anchor = _norm(self._col0) if self._col0 else None
        if not anchor or not self._text_with_bbox:
            return []  # 座標データなしでは探索しない

        exact = [(t, x1, y1, x2, y2) for t, x1, y1, x2, y2 in self._text_with_bbox
                 if _norm(t) == anchor]
        anchor_cells = exact or [(t, x1, y1, x2, y2) for t, x1, y1, x2, y2 in self._text_with_bbox
                                  if anchor.startswith(_norm(t)) and len(_norm(t)) >= 2]

        if not anchor_cells:
            return []  # アンカーのセルがページにない → 該当なし

        col_x_windows = self._find_col_x_range()
        if col_x_windows is not None and not col_x_windows:
            return []  # where の条件を満たすセルがページにない → 該当なし
        results = []
        seen: set = set()

        label_right = self._label_right  # extractor の rowheader_cols 由来の構造値

        for atext, _, ay1, ax2, ay2 in anchor_cells:
            # path の先頭はアンカー（rows() の引数）自身。前方一致で拾った
            # 場合は引数ではなく実際のセルのテキストを入れる
            anchor_path = [_norm(atext)]
            if col_x_windows is None:
                threshold_x = ax2
            else:
                # ラベル｜値の境界 = ラベルゾーン右端（構造値）
                threshold_x = (label_right if label_right is not None
                               else min(w1 for w1, _ in col_x_windows))

            hierarchy = self._traverse_children(ax2, ay1, ay2, threshold_x)
            #[[path1,path2,...], y1, y2]がかえってくる(row()のばあい)

            # ギャップジャンプ: 子が見つからない場合ラベルゾーン内から再探索。
            if not hierarchy and threshold_x > ax2 + 8:
                cand = {(x1, x2) for _, x1, y1, x2, y2 in self._text_with_bbox
                        if y1 < ay2 and y2 > ay1 and x1 > ax2 + 8
                        and x2 <= threshold_x + 8 and (x2 - x1) >= 20}
                inner_starts = [x1 for x1, _ in sorted(cand, key=lambda c: (-c[1], c[0]))]
                for inner_x in inner_starts:
                    h = self._traverse_children(inner_x, ay1, ay2, threshold_x)
                    if h and any(ly2 < ay2 - 4 for _, _, ly2 in h):
                        hierarchy = h
                        break

            if hierarchy:
                for path_parts, ly1, ly2 in hierarchy:
                    norm_path = anchor_path + [_norm(p) for p in path_parts]
                    for raw in self._find_value_cells(ly1, ly2, col_x_windows):#Y[ly1,ly2] Xがwindowのなかにはいるセルを抽出
                        self._add_result(results, seen, norm_path, raw)
            elif col_x_windows:#アンカーセルの子がないとき
                pws = self._col_x_ranges[-2] if len(self._col_x_ranges) >= 2 else None

                def in_flat(x1, x2):
                    # x はセル中心で判定（境界を数px またぐ隣列テキストの混入を防ぐ）
                    cx = (x1 + x2) / 2
                    for w1, w2 in col_x_windows:
                        # 窓を丸ごと覆うマージセルは中心が外れていても含める
                        if x1 <= w1 + 8 and x2 >= w2 - 8:
                            return True
                        if w1 - 8 <= cx <= w2 + 8:
                            if pws is not None:
                                if any(p1 - 8 <= x1 < p2 for p1, p2 in pws):
                                    return True
                            elif x1 >= w1 - 8:
                                return True
                    return False

                # y は 4px マージン（境界で接するだけの隣接行セルを除外）
                flat = sorted((y1, text) for text, x1, y1, x2, y2 in self._text_with_bbox
                              if y1 < ay2 - 4 and y2 > ay1 + 4 and in_flat(x1, x2))
                for _, raw in flat:
                    self._add_result(results, seen, anchor_path, raw)
            else:
                # フィルタなし: アンカーと同じ横帯（y中心がアンカー内）のセルを行の値として返す
                flat = sorted((x1, text) for text, x1, y1, _, y2 in self._text_with_bbox
                              if ay1 <= (y1 + y2) / 2 <= ay2
                              and x1 >= ax2 - 8 and text.strip())
                for _, raw in flat:
                    self._add_result(results, seen, anchor_path, raw)

        return results  # 見つからなければ空


    # 学習補足: 親列ヘッダー直下の子を再帰的にたどり、葉のx範囲とpathを返す。
    def _find_col_leaves(self, x_left, x_right, y_start, y_limit, tol=8):
        """y_start 直下かつ y_limit 未満の列ヘッダーを再帰的に探索してリーフを返す。
        Returns: [([path], leaf_x1, leaf_x2), ...]
        """
        children = sorted(
            [(t, cx1, cy1, cx2, cy2) for t, cx1, cy1, cx2, cy2 in self._text_with_bbox
             if cy1 >= y_start - tol and cy1 <= y_start + tol * 3
             and cy1 < y_limit
             and cx1 < x_right - tol and cx2 > x_left + tol],
            key=lambda c: c[1],
        )
        if not children:
            return [([], x_left, x_right)]
        results = []
        for t, cx1, _, cx2, cy2 in children:
            for path, lx1, lx2 in self._find_col_leaves(cx1, cx2, cy2, y_limit, tol):
                results.append(([t] + path, lx1, lx2))
        return results

    # 学習補足: 列ヘッダーの階層を展開し、行条件に合う値をpath/valueで返す。
    def col_tree_select(self, col_parent: str, split: bool = False) -> list:
        """col_parent 以下の列階層を path として全列挙する（空間探索）。
        path は col_parent 自身から始まる。
        split=True なら row(split=True) と同じく値セルを空白・改行で分割する。"""
        # このメソッドは終端（listを返す）なので row() のように子を作らず
        # 自分に持たせる。reader 側はクエリごとに CheckResult を作り直す
        self._split = split
        norm_cp = _norm(col_parent)
        tol = 8

        if not self._text_with_bbox:
            return []

        parent_cells = [(x1, y1, x2, y2) for t, x1, y1, x2, y2 in self._text_with_bbox
                        if _norm(t) == norm_cp]
        if not parent_cells:
            return []

        # where_row による行絞り込み（y範囲）
        wr_range = self._find_row_y_range()

        # 左端列のx座標（行ヘッダー境界の検出に使う）
        x_min = min(cx1 for _, cx1, _, _, _ in self._text_with_bbox)

        results = []
        seen: set = set()

        for px1, _, px2, py2 in parent_cells:
            # 列ヘッダー終端: 左端列でparent下方から始まる最初のセルのy1
            leftmost_below = [cy1 for _, cx1, cy1, _, _ in self._text_with_bbox
                              if abs(cx1 - x_min) <= tol * 2 and cy1 >= py2]
            y_limit = min(leftmost_below) if leftmost_below else float('inf')

            leaves = self._find_col_leaves(px1, px2, py2, y_limit, tol)

            for col_path, lx1, lx2 in leaves:
                if wr_range is not None:
                    # where_row で絞った y 帯のセルだけ。中心が帯内（行高は
                    # 十数pxなので tol なしの厳密判定。境界越し混入防止）、
                    # または帯を丸ごと覆うマージセル（列覆いルールの転置）
                    hits = [t for t, cx1, cy1, cx2, cy2 in self._text_with_bbox
                            if lx1 - tol <= (cx1 + cx2) / 2 <= lx2 + tol
                            and any(wy1 <= (cy1 + cy2) / 2 <= wy2
                                    or (cy1 <= wy1 + tol and cy2 >= wy2 - tol)
                                    for wy1, wy2 in wr_range)]
                else:
                    hits = [t for t, cx1, cy1, cx2, _ in self._text_with_bbox
                            if lx1 - tol <= (cx1 + cx2) / 2 <= lx2 + tol
                            and cy1 >= y_limit - tol]
                # path の先頭は cols() の引数（親ヘッダ）自身
                norm_path = [norm_cp] + [_norm(p) for p in col_path]
                for raw in hits:
                    self._add_result(results, seen, norm_path, raw)

        return results

    def select(self):
        return self._select_col0_spatial()

