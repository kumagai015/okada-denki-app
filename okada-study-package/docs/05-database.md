# 05 SQLiteの構造とSQLの基本

学べる内容：実データの表、型、結合関係、NULLと型変換。  
読了目安：7分

[学習目次へ](../README.md)


## DBは1つのファイル

`breaker_all_for_data.db`には次の11表があります。件数は今回の読取時点です。実際の列型・制約は[全列の一覧](reference/db-schema.md)を参照してください。

|表|行数|内容|
|---|---:|---|
|extra_info|0|条件別の任意追加項目|
|Sheet1|496|型式の基本情報|
|Sheet2|3,161|電圧と遮断容量|
|Sheet3|9,011|内部付属装置と備考|
|Sheet4|870|寸法と操作とって|
|Sheet5|929|極数・フレーム別の価格/重量|
|Sheet6|2,958|接続方式とカバー|
|Sheet7|768|ハンドルロック|
|Sheet8|2,223|フレームとトリップ|
|Sheet9|858|感度電流（現API未使用）|
|Sheet10|164|メグ測定スイッチ（現API未使用）|

## 関係はコードで作っている

各表のmodel_nameで基本情報と仕様を対応付けます。ただしDBに外部キー・主キー・UNIQUE制約・索引は宣言されていません。ER図の線をDBが保証していると説明するのは不正確です。Sheet1も496行に対し型式名は405種類です。

概念的には型式に複数の電圧・極数・価格等がつながります。検索ではSheet5とSheet1を型式で結び、さらに必要な仕様表を条件に応じて加えます。モデル名の表記が違うと、同じ製品のつもりでも結合されません。

## 型は見た目から判断しない

- Sheet5.poles / frame_af：REAL（小数型）。
- Sheet3.poles：TEXT。
- Sheet5.price / weight、Sheet2.capacity：TEXT。
- Sheet8.trip_at：TEXT。
- extra_info.items：BLOB。

SQLiteは宣言型だけで全セルを厳密に固定するDBではありませんが、今回のpriceの数値文字列も実際にtextで保存されていました。`MIN(price)`が数値の最安値とは限らない理由です。

```sql
SELECT price, typeof(price) FROM Sheet5;
```

typeofは実際の保存値の型を調べます。`PRAGMA table_info("Sheet5")`は表定義の宣言型を調べます。両者は確認対象が違います。

## よく出るSQL

|構文|役割と本アプリでの用途|
|---|---|
|SELECT / FROM|返す列と読む表を選ぶ|
|WHERE|検索条件に合う行に絞る|
|DISTINCT|選択肢の重複を除く|
|JOIN ... ON|型式などで別表を対応付ける|
|GROUP BY / MIN|同じ仕様の組をまとめ価格を集約|
|ORDER BY|結果の順序を決める|
|CAST(... AS REAL)|容量文字列を数値比較用へ変換|
|IS NULL / IS ?|欠損判定・NULLも含む同値照合|
|INSERT / UPDATE / DELETE|新規保存、既存更新、型式単位の削除|

## NULL・空文字・ハイフン

SQL NULL、`""`、`"-"`は別の値です。Python NoneはSQLiteへ渡すとNULLになります。変換スクリプトは空文字をNoneにしますが、ハイフンをNULLにはしません。PDF説明書で「空欄または-」とされていても、プログラム上の扱いは同一ではありません。

`IS NULL`は欠損の判定です。追加項目では保存条件のNULLを「指定なし/共通」として使います。容量NULLは検索時の除外対象です。同じNULLでも意味は使う列とコードによります。

関連：[検索](07-search.md)、[JSONB](09-extra.md)
