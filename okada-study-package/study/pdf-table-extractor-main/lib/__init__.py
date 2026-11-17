# 学習補足: __getattr__で必要なクラスをimportする。通常のWebアプリからは呼ばれない。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
"""罫線検出+VLMだけで表を読むライブラリ。

    from lib import VLMReader, visualizer
    r = VLMReader('三菱….pdf', 32, orient='row')
    r.where_col('形名', 'NF32-CVF').rows('極数').select()
    visualizer(r).show()          # 検出結果を pNNN_vis.png に描く

モジュール構成:
    reader        クエリAPI(cols/where_col/where_row/rows/select)。唯一の入口
    vlm           Qwen2.5-VLでのセル画像読み取り、簡体字→日本語字体の正規化
    cut_cells     セルの切り出しとVLM向け前処理
    query         クエリ層(CheckResult/col_filter)
    extractor     TableExtractor。セル結合の検出
    grid_detector 罫線からの格子点検出
    visualize     検出結果の描画。VLMReaderを渡して使う(公開名は visualizer)
"""

__all__ = ["VLMReader", "ensure_page_cells", "PageCells", "visualizer"]


# 学習補足: 公開属性を要求された時に対象モジュールを遅延importし、未知名にはAttributeErrorを返す。
def __getattr__(name):
    # readerはtorch/transformersを引き込むので、実際に触られるまで読み込まない。
    # 画像処理だけのモジュール(lib.cut_cells / lib.extractor など)を、
    # VLMの重い依存が入っていない環境でもimportできるようにするため。
    if name == "visualizer":
        # モジュール lib.visualize のクラスを visualizer という名前で公開する。
        # モジュール名とクラス名を分けているのは、`from lib import visualizer` が
        # サブモジュールに解決されてしまうのを避けるため
        from . import visualize
        return visualize.Visualizer
    if name in __all__:
        from . import reader
        return getattr(reader, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
