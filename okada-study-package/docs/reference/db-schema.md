# DB全列・型・制約

学べる内容：実DBのスキーマ。  
読了目安：5分

[目次](../../README.md) / [DB解説](../05-database.md)

## extra_info

条件別の任意追加項目。0行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|あり|なし|
|poles|INTEGER|なし|なし|
|frame_af|TEXT|なし|なし|
|trip_at|REAL|なし|なし|
|voltage|TEXT|なし|なし|
|connection_type|TEXT|なし|なし|
|options|TEXT|なし|なし|
|items|BLOB|あり|なし|

## Sheet1

型式の基本情報。496行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|marker|TEXT|なし|なし|
|device_type|TEXT|なし|なし|
|reverse_connection|TEXT|なし|なし|
|terminal|TEXT|なし|なし|
|lock_cover|TEXT|なし|なし|

## Sheet2

電圧と遮断容量。3,161行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|voltage|TEXT|なし|なし|
|capacity|TEXT|なし|なし|

## Sheet3

内部付属装置と備考。9,011行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|options|TEXT|なし|なし|
|poles|TEXT|なし|なし|
|notes|TEXT|なし|なし|

## Sheet4

寸法と操作とって。870行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|poles|REAL|なし|なし|
|dim_l|TEXT|なし|なし|
|dim_w|TEXT|なし|なし|
|dim_h|TEXT|なし|なし|
|handle|TEXT|なし|なし|

## Sheet5

極数・フレーム別の価格/重量。929行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|poles|REAL|なし|なし|
|frame_af|REAL|なし|なし|
|price|TEXT|なし|なし|
|weight|TEXT|なし|なし|

## Sheet6

接続方式とカバー。2,958行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|poles|REAL|なし|なし|
|connection_type|TEXT|なし|なし|
|cover_type|TEXT|なし|なし|

## Sheet7

ハンドルロック。768行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|handle_lock|TEXT|なし|なし|
|handle_notes|TEXT|なし|なし|

## Sheet8

フレームとトリップ。2,223行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|frame_af|REAL|なし|なし|
|trip_at|TEXT|なし|なし|

## Sheet9

感度電流（現API未使用）。858行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|frame_af|REAL|なし|なし|
|poles|REAL|なし|なし|
|sense_current|TEXT|なし|なし|

## Sheet10

メグ測定スイッチ（現API未使用）。164行。

|列|宣言型|NOT NULL|主キー|
|---|---|---|---|
|model_name|TEXT|なし|なし|
|frame_af|REAL|なし|なし|
|mg_switch|TEXT|なし|なし|

全表で外部キーと索引の定義は空でした。上記はPRAGMA table_info、foreign_key_list、index_listによる確認です。
