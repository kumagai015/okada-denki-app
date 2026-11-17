# 11 重要関数を役割で整理する

学べる内容：呼び出し関係、戻り値、副作用を短時間で復習する。  
読了目安：5分

[学習目次へ](../README.md)


## サーバー側

|関数|入力→出力・副作用|
|---|---|
|resource_path|相対パス→HTML資源のPath|
|application_dir|実行形態→外置きDBの親フォルダ|
|query|SQLと値→辞書のリスト。毎回DB接続|
|trip_sort_key|値→分類番号と比較値のタプル|
|options|DB→選択肢JSON|
|search|args→動的JOIN/WHERE→候補JSON|
|detail|型式とargs→複数の表→詳細JSON|
|index|テンプレート→HTML|
|insert_new_col|form→extra_infoへ挿入/更新→結果JSON|
|add_new_data|files→作業DBを更新・置換→結果JSON|
|open_browser|固定URLをブラウザーで開く|

## Excel側

|関数|入力→出力・副作用|
|---|---|
|ensure_extra_table|接続→追加情報表がなければ作成|
|_py|NumPy等の値→Python標準値|
|save_new_items|DataFrameと未知列→JSONB保存、処理行数|
|excel_to_sqlite|Excel・出力・mode→DB更新、保存先文字列|
|show_tables|DB→件数と列名を端末へ表示|

## ブラウザー側

|関数/イベント|役割|
|---|---|
|setConds|共通6条件をURLSearchParams/FormDataへ格納|
|loadOptions|APIから選択肢を取得しselect・タブを生成|
|renderTypeTabs / syncTypeTabs|タブ生成と選択色更新|
|doSearch|検索APIを呼びrenderCandidatesへ渡す|
|renderCandidates|候補配列→カード。0件メッセージも担当|
|selectModel|型式と選択色を保持して詳細取得|
|refreshDetail|現在条件で詳細APIを呼ぶ|
|renderDetail|複数配列を仕様表の行に変換|
|btn-add-col click|項目名・値を送る（現送信先に不整合）|
|btn-upload click|Excel送信、結果表示、ボタン状態復元|

## 3つのまとまりで復習

検索は「setConds→doSearch→search→query→renderCandidates」。詳細は「selectModel→refreshDetail→detail→renderDetail」。Excel更新は「btn-upload→add_new_data→excel_to_sqlite→loadOptions/doSearch」です。

関数を読むときは、入力値が文字列か数値か、返すのがPython値かHTTP応答か、DBや画面を書き換えるか、の3点を確認してください。変換境界が不整合の起きやすい場所です。

[原本への関数リンク](reference/functions.md) / [解説付きPython](../study/app.py) / [解説付きHTML](../study/templates/index.html)
