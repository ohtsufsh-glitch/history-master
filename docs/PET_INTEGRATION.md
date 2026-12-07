# わくわくペット 正式連携（段階⑤）

Refs #174、Refs #170。基準main a043e61701b095b433640d36e62395e2f0ce9f8a、v1.7.79 → v1.7.80。
最新Issueの承認済み仕様を優先し、以前の独立試作・性格仕様は実装履歴として扱う。

## 画面と権限

ホームに入場無料・最初の1匹無料・所有匹数・入口を追加する。学習の後に置く。
本体の履歴ルート `pet` に同一オリジン `pet/formal.html` iframeを表示する。
戻る/進む・再読み込みは本体の既存history経路で復元する。退出・プロフィール切替・DB versionchangeではiframeと連携セッションを破棄する。
親がprofile、DB接続、画面寿命、取引APIを所有する。子が受け取る凍結済み橋渡しは自身のWindow、現行iframe、親のprofileと画面を毎操作時・TX内・完了後に照合する。
URLは正式UIの選択にしか使用しない。親の有効セッションがなければ読出しも操作も失敗し、試用DBへのフォールバックはしない。
静的Webアプリの整合性検証であり、端末所有者によるソース/DB改変をサーバ認証で防ぐものではない。

子は既存pet.js、PetModel、画像と育成モデルを共有する。正式保存の入口ではload/select/stroke/buy/adopt/adopt-freeのみ許可する。
試用コイン付与・試用初期化・調整・プレビューのイベント入口にも正式モードの拒否を入れる。CSS非表示だけに依存しない。
独立 `/pet/` は既存DB名・DB_VERSION=3・schemaVersion=3を維持する。正式版から試用DBを開かず、移行・削除も行わない。

親の自然なスクロールを使用し、子mainのResizeObserverでiframe高を更新する。部屋高は親のvisualViewportを基準にし、iframeの高さとの循環を避ける。
回転・復帰・読み込みでscrollToを呼ばない。iframeへの初回フォーカスによる再読込でクリックを失わないよう、子のfocusと親の復帰通知を分ける。
非表示中は親が取引を拒否し、子は既存の入力解除・描画停止・復帰時の正本読直しを行う。

## DB v11と保存形式

DB名 `history-master-sample-v1` を維持し、旧17ストアを再作成しない。新規2ストアのみ追加する。
全19ストアを単一readonly TXで完全バックアップし、復元/初期化は単一readwrite TXで扱う。

`petStates` はkeyPath `profile`、最大2レコード。正式版の初回は両profileとも未所有。

```js
{
  schemaVersion: 1,
  profile: 'student', // またはtest
  epoch: 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx',
  selectedPetId: null, // 未所有時のみnull、所有時はpetsのキー
  pets: {
    // shiba/sloth/bear、それぞれ最大1匹
    // shiba: {petId:'shiba',points:0,fullness:70,mood:70,
    //   updatedAt:1796688000000,strokeDay:20795,strokes:0,lastStrokeAt:null}
  }
}
```

pointsは整数0〜900、fullness/moodは有限数0〜100。updatedAtは有効な非負整数ミリ秒、高水位を保持。
strokeDayはJST日番号、strokesは0〜6、lastStrokeAtはnullまたはupdatedAt以下。既存モデルで全員の減衰・10秒制限・日次6回・レベルを維持する。
Lvや残高は保存しない。`epoch`は永続的な世代UUIDであり、画面セッションが初回load完了時に固定する。

`petTransactions` はkeyPath `id`、最大100,000レコード。

```js
{
  id: 'UUID', profile: 'student', game: 'pet',
  action: 'adopt-free', // adoptまたはbuy
  petId: 'sloth', itemId: null, // buyはmeal/snack/feast/ball/plush
  at: '2026-12-07T22:00:00.000Z', amount: 0
}
// coinSpendsには同じid/profile/game/at/amountの1レコード
```

各所有ペットにはお迎え取引がちょうど1件必要。所有のあるprofileにはadopt-freeがちょうど1件必要。
取引の対象は所有必須で、無料お迎え以前/対象のお迎え以前の取引を拒否する。育成履歴を推測して再計算しない。
取引と支出はID・profile・金額・日時が1対1で一致し、他ゲームとのID重複を拒否する。
無料操作も0枚支出を保存する。load/select/strokeは支出を作らない。

## 原子的な操作

親はpetStates/petTransactions/coinEvents/reviewEvents/coinSpends/arcadePlays/runnerPlaysを同一readwrite TXで読む。
現行セッション・固定profile・epoch・正本の形式と取引対応・明示対象・所有・初回条件・重複・残高・商品効果MAXを再確認する。
残高の正本は既存の `coinEvents + reviewEvents - coinSpends` だけ。student追加お迎え1000、商品50/80/150/80/120。testはすべて0。
無料でも元の購入条件を省略せず、表示用に実コインを増額しない。
状態・取引・支出を一括確定し、oncomplete後だけ子へ成功を返す。同期例外・非同期書込失敗は全ロールバック。
既存他ゲーム/学習とcoinSpends/報酬ストアが重なるため、IDBが競合するTXを直列化する。
同じ取引IDはprofile/action/petId/itemIdと支出が一致する場合のみ再送を成功扱いにする（育成・演出の追加適用なし）。異なる内容は拒否する。

復元はバックアップ内のepochを再利用せず新規発行する。既存正式状態があったprofileは旧バックアップ復元後も空の世代レコードを残す。
履歴初期化も対象profileの所有・取引・支出を消去し、正式状態があった場合は新epochの空レコードを残す。
完全初期化も同様。未利用profileには不要なレコードを作らない。対象外profileのepoch・所有・取引は変更しない。
古いタブはloadを含め世代不一致で拒否され、ホームから新たに開く必要がある。初期化前の操作が後から所有を復活させることはない。

## バックアップv11・旧版互換

v1〜v10を明示受入、旧版ではpetStates/petTransactionsを空にする。旧版へ新しいpet支出が混入した場合は拒否する。
v11ではschema/profile/ペットID/選択/育成値/時刻/日次枠/所有と取引/商品/価格/全ゲームID/支出1対1/負残高を検証する。
未知版・未知フィールド・不正値は推測修復しない。既存questionFeedback/新モード/ランナーの旧互換を維持する。
旧版復元プレビューと最終確認に両profileの正式ペット消去を明示し、新版では匹数と所有・育成・取引の置換を明示する。キャンセルでは変更しない。
履歴初期化のプレビュー/確認には対象profileのペット匹数と取引件数を含める。試用DBは本体のバックアップ・復元・初期化の対象外。

## なまけもの最新JSON

walkMax=9、sleepMin=7.5、sleepMax=20.5、walkWeight=16.5、depthWeight=10.5、sleepWeight=82.5、jumpAir=.8、jumpLand=.3。
sitWeight=8を維持し、合計117.5をそのまま正規化。ほかの値としば犬/くまは維持する。
調整パネル・個別初期化・JSON出力は同じ設定正本を使う。旧85/5や93〜95%の目標は現行受入条件にしない。

固定seed170、24時間、dt=.05、部屋幅1000・サイズ250の実PetModel比較（時間割合%、ジャンプ回/分）：

| 版/個体 | 左右歩行 | 奥行き | 座る | 睡眠 | 待機 | 跳躍 | 跳躍頻度 |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1.7.79 なまけもの | .254 | .290 | 1.320 | 93.164 | 4.189 | .783 | .5875 |
| v1.7.80 なまけもの | 4.593 | 16.385 | 4.374 | 53.313 | 19.823 | 1.512 | .7257 |
| しば犬（両版一致） | 41.341 | 9.552 | 9.280 | 4.800 | 28.611 | 6.417 | 5.5000 |
| くま（両版一致） | 16.905 | 8.475 | 14.261 | 21.235 | 36.364 | 2.760 | 2.3660 |

選択重みは時間占有率ではない。奥行き移動は端までの移動時間を含む。上記は観察値であり、調整を追加確定する根拠にしない。

## 利用端末でDB更新前に行うこと

1. 現行版v1.7.79を利用している各iPhone/iPad・ブラウザで「保護者用」→「バックアップ」から完全バックアップを書き出す。
2. ファイルが「ファイル」アプリ等へ保存され、空ファイルでないことを確認する。学習データなので公開GitHub/PRへ添付しない。
3. 別の歴史マスタータブを閉じてから更新する。更新待ち表示ではデータを削除せず、旧タブを閉じる。
4. 更新後に学習履歴・残高・景品・ランナー中断を確認し、v11の完全バックアップも別名で保存する。

DB v11へ更新後、古いアプリによるDB v10接続はVersionErrorになる。旧アプリへ戻すためにサイトデータを削除しない。旧版バックアップ復元は現在の正式ペットを消す。
Safari実機・VoiceOver・実BFCache・OSによる終了・ストレージ容量不足は公開前の実機評価が必要。ブラウザ自動検証はそれらの代替ではない。
マージ・タグ・デプロイ・Issueクローズは禁止し、ドラフトPRで停止する。
