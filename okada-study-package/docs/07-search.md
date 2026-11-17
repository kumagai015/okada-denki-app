# 07 検索SQLを組み立てる

学べる内容：条件と値の対応、JOIN、集約、数値と文字列の違い。  
読了目安：9分

[学習目次へ](../README.md)


## 起点は価格・仕様表

```sql
FROM Sheet5 s5
JOIN Sheet1 s1 ON s5.model_name = s1.model_name
```

Sheet5を起点に基本情報を付けます。INNER JOINなので、Sheet1にしかない型式、Sheet5にしかない型式はこの段階で候補から落ちます。同じ型式に複数行があると結合結果は増えるため、末尾でGROUP BYします。

## 追加するのはSQL断片と値

```python
if frame:
    wheres.append("s5.frame_af = ?")
    params.append(frame)
```

例えば型式種別とフレームだけがあると、`wheres`は2個の文字列、`params`は2個の値になります。`" AND ".join(wheres)`は条件文字列を結び、`execute(sql, params)`は`?`へ値を束縛します。パラメーター化は入力値をSQL命令として解釈させないための方法ですが、列名・表名を`?`に置き換えることはできません。

## 条件の対応表

|条件|使用箇所|比較|
|---|---|---|
|機器種別|Sheet1.device_type|`=`|
|メーカー|Sheet1.marker|`=`|
|極数|Sheet5.poles|int変換後`=`|
|フレーム|Sheet5.frame_af|`=`|
|トリップ|Sheet8.trip_at|文字列として`=`|
|電圧|Sheet2.voltage|`=`|
|必要遮断容量|Sheet2.capacity|`CAST(... AS REAL) >= ?`|
|接続方式|Sheet6.connection_type|`=`、現状は束縛数エラー|
|内部付属装置|Sheet3.options|`=`|

この版にLIKEの部分一致や検索結果の昇降切替はありません。説明に別版の機能を混ぜないことが重要です。

## 必要な表だけJOIN

トリップ指定時にはSheet8を型式とフレームで結合します。

```sql
REPLACE(s5.frame_af,'AF','') = CAST(s8.frame_af AS TEXT)
```

左からAFという文字を除き、右を文字列にします。技術的には表記をそろえる働きがあります。ただし実DBの両列はREALで、例として30.0は両側とも`30.0`になります。この記述を選んだ開発時の理由まではコードから確定できません。

電圧または容量があればSheet2をJOINし、`capacity IS NOT NULL`を加えます。文字列`-`はNULLではないため残ります。CASTすると`-`は0として評価されます。空欄と記号を同じ意味とみなすには、別のデータ整備が必要です。

付属装置を指定し、極数も有効なら、`(s3.poles IS NULL OR s3.poles = ?)`を加えます。NULL極数を共通適用として扱う点は既存コメントにも明記されています。

## 集約の単位

```sql
GROUP BY s1.model_name, s5.poles, s5.frame_af
ORDER BY (MIN(s5.price) IS NULL), MIN(s5.price) ASC
```

1行は型式だけでなく極数・フレームの組です。価格のある組を先、NULLだけの組を後に送ります。ところがpriceはTEXTなのでMINも整列も文字列比較になります。実データの`100200`が`8560`より先に来ることがあり、「安い順」という画面表示と一致しません。

さらに、選択列のmaker/device_typeはGROUP BYに含まれません。同型式が複数基本行を持つ場合、どの行を代表するかを仕様として保証できません。型式名だけが主キーという制約もありません。

## 範囲表記の位置づけ

`trip_sort_key()`は単一数値を第0群、`10-20`のような値を第1群、その他を第2群にします。第1群は先頭の数値で並べます。これは選択肢の順序づけです。検索時に15が10-20へ包含されるような数値範囲判定はしていません。`125-150-175-200-225`のような列挙表記も同じ群に入るため、区切り記号だけで意味まで断定しないでください。

関連：[searchのソース](../study/app.py)、[不整合の実例](12-cautions.md)
