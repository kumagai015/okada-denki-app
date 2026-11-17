# 06 HTML・CSS・JavaScriptとFlask

学べる内容：Jinja2の実使用範囲、DOM更新、非同期通信、画面状態。  
読了目安：7分

[学習目次へ](../README.md)


## Jinja2は何をしているか

`index()`は`render_template("index.html")`を呼びますが、検索結果などの引数を渡していません。現HTMLには`{{ ... }}`や`{% ... %}`の独自記述もありません。Jinja2経由でHTMLを返した後、実データの表示はJavaScriptが担当します。

「Jinja2のforでDB結果を表に展開している」という説明は、この版には当てはまりません。HTMLにCSSとJavaScriptも内蔵されており、独立したstaticファイルは確認できません。

## IDがHTMLとJavaScriptを結ぶ

```javascript
const selectors = {
  marker: document.getElementById("f-marker"),
  poles: document.getElementById("f-poles"),
  // 他の入力も同じ構造
};
```

DOMはブラウザーが持つHTML要素の構造です。`getElementById()`で対象を取得し、`.value`で入力値を読みます。数値入力・selectでもvalueは文字列です。Python側の型変換まで追って初めて検索条件が確定します。

## 非同期通信の2段階

```javascript
const res = await fetch("/api/options");
const opt = await res.json();
```

1つ目のawaitはHTTP応答、2つ目は本文の読取・JSON解析を待ちます。`async`関数はPromise（将来の完了を表す値）を返すため、`loadOptions().then(doSearch)`で順序をつなげられます。

`fetch`はHTTP 400/500だけでは自動で例外になりません。Excelアップロード処理は`res.ok`と`j.ok`の両方を判定します。検索・詳細処理にはその検査と画面向けcatchがありません。

## 条件の再利用

`setConds(target)`は`.set()`を持つ`URLSearchParams`と`FormData`の両方を受け取ります。未選択の空文字は送らず、サーバー側でNoneになるようにしています。URLの文字列化、POSTのmultipart本文化はそれぞれの入れ物が担当します。

検索だけは機器種別・メーカー・容量を追加します。詳細と項目登録へはその3条件を送りません。型式の同定と詳細の絞り込みに必要な条件を再収集する構造ですが、カード自身の極数/フレームは保持しません。

## 表示でよく使う構文

|構文|このコードでの用途|
|---|---|
|`arr.map(...)`|DBの各行を表示文字列へ変換|
|`arr.filter(...)`|handleのnullを除去|
|`[...new Set(arr)]`|重量などの表示重複を除く|
|`value ?? "—"`|null/undefinedだけを代替表示。0や空文字は残す|
|`p.price?.toLocaleString()`|価格がnull/undefinedでなければメソッドを呼ぶ|
|`Object.entries(extra)`|追加情報のキーと値を列挙|
|`classList.toggle("active", 条件)`|選択タブのCSSを切り替える|

カードは`textContent`、詳細表は`innerHTML`です。後者は文字列をHTMLとして解釈するため、追加項目などの入力文字をそのまま使う点に注意が必要です。

## CSSと画面状態

flexで左の条件と右の候補・詳細を配置し、overflowでスクロール領域を分けています。選択色はactive/selectedクラス、詳細の初期非表示は`display:none`です。viewport設定やメディアクエリによるスマートフォン専用調整はありません。今回のMarkdown資料のスマートフォン対応と、元アプリの画面対応は別です。

検索で候補が0件になっても、前の詳細とselectedModelを消す処理はありません。条件変更後に古い詳細を見続ける可能性があります。またinput/change両方から検索し、通信の完了順制御はないため、古い応答が後から画面を上書きする可能性もあります。

関連：[HTMLの解説付き版](../study/templates/index.html)、[詳細処理](08-detail.md)
