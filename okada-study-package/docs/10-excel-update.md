# 10 ExcelからDBへ反映する

学べる内容：replace/appendの実際の意味、未知列、DBコピー、例外と後片付け。  
読了目安：9分

[学習目次へ](../README.md)


## 入力から表への変換

`pd.ExcelFile()`でシート一覧を得て、各シートを`read_excel(..., header=0)`でDataFrameへ読みます。DataFrameは列名・行を持つ表です。列名の前後空白をstripし、空文字をNoneへ、型式の欠損行をdropnaで除きます。

実Excelのmax_rowには空行や書式だけの行も含まれ得ます。例えばSheet1の最終行番号は657、DBは496行です。最終行番号を製品件数として扱わないでください。Excelの有効データとDBの比較結果は[検証](14-verification.md)に記載します。

## replaceとappend

|モード|実装の動き|
|---|---|
|replace（既定）|Excelに存在する各シートの表をto_sqlで作り直す|
|append（Web指定）|既存表のうち、Excelに載った型式の行を先に削除し、Excel行を追加する|

replaceでもExcelにない表をすべて削除するわけではありません。`ensure_extra_table()`も既存extra_infoを空にしません。「DB全体の完全初期化」とは異なります。

## appendは型式単位の入れ替え

```python
models = df["model_name"].dropna().unique().tolist()
marks = ",".join("?" for _ in models)
```

その後、`DELETE FROM 表 WHERE model_name IN (...)`で対象型式を削除し、`to_sql(..., if_exists="append", index=False)`で挿入します。index=FalseはDataFrameの行番号をDB列にしない指定です。

例：Sheet5に型式Aの2極・3極・4極があり、Excelに3極だけを入れると、型式Aの既存3行を削除して3極1行を入れます。**既存仕様を維持したいなら、そのシートの対象型式に必要な行をそろえる必要があります。** SQLの1行単位の差分更新ではありません。シートがなければその表は変更されません。

## 未知のシート・列

appendかつmodel_name列がある場合、既存表がなければ条件列以外をextra_infoへ保存し、新しい表は作りません。既存表なら新しい列だけをextra_infoへ送り、既存列で通常の入れ替えをします。

ただしmodel_name列がなければこの特別分岐に入らずto_sqlへ進みます。列・シートの完全な入力検証が実装されているわけではありません。表名をSQLへ組み込む箇所もあるため、想定した書式のExcelを前提とする処理です。

## Web取り込みの成功・失敗

```mermaid
flowchart TD
 A[Excel受信] --> B[一時Excelを保存]
 B --> C[既存DBをコピー]
 C --> D[コピーへ変換]
 D -->|成功| E[元DBへ置換]
 D -->|失敗| F[エラー応答を準備]
 E --> G[一時ファイルの後片付け]
 F --> G
 G -->|正常| H[応答を返す]
 G -->|例外| I[500になる可能性]
```

DBコピー方式により、変換途中の失敗が元DBへ直接反映されるのを避けています。ただしこれは同時操作の排他制御ではありません。固定名の`.uploading`を共有し、書込中の別リクエストとの整合性も保証していません。

今回のWindows検証では変換・DB置換後、finallyの`os.remove(tmp_path)`がWinError 32になりました。`pd.ExcelFile`を明示的に閉じていないことが原因候補です（残ったハンドルの所有者までは追跡していません）。更新済みでも失敗表示になるので、失敗応答だけで「元DBは変わっていない」と判断できません。

## CLI実行

`python excel_to_sqlite.py 入力.xlsx 出力.db`で変換し、`show_tables()`が件数と列名を表示します。出力省略時はExcelと同じ場所・同じ名前の.dbになります。学習用に試す際は新しい出力名を指定してください。元ファイルを上書きする必要はありません。

関連：[変換コード](../study/excel_to_sqlite.py)、[追加項目](09-extra.md)
