# 解説付きソースの読み方

学べる内容：元コードを保った補足コメントと資料の行き来。  
読了目安：2分

[学習目次](../README.md) / [確認された注意点](../docs/12-cautions.md)

`学習補足:`のコメントだけを追加しています。既存コメント・コード・処理順は保持し、不具合の修正も行っていません。PythonのAST一致と、追加コメントを除いたバイト列の一致を検証しています。

- [app.py](app.py)：URL、検索SQL、詳細、項目登録、Excelアップロード、起動。
- [excel_to_sqlite.py](excel_to_sqlite.py)：表の変換・型式単位の更新・未知列の保存。
- [templates/index.html](templates/index.html)：CSS、入力、fetch、JSONから画面への変換。
- [PDF抽出コード](pdf-table-extractor-main/README.md)：Webから呼ばれない補助ライブラリ。

このフォルダにもDB・Excel・requirementsとtemplatesをコピーしています。依存関係のあるPython環境で、このフォルダのapp.pyを実行できます。ただし起動後に操作すると、このフォルダ内のDBが更新されます。原本の保存場所はoriginalです。

HTMLコメントはHTML本文の一部になるため、HTTP応答のバイト列やDOMのコメントノードは増えます。JavaScript/CSSの実処理は変更していません。ソースの行番号は増えるため、資料の行番号参照はoriginalを基準とします。
