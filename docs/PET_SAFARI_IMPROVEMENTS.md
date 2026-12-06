# 段階① Safari評価後の限定改善

Refs #152。基準main: `392917a6eb662ac662c82e71e355ef0c37f88e84`。
APP_VERSION: **v1.7.64 → v1.7.65**。配信参照の版も同期する。
起動は [PET_PHASE1.md](PET_PHASE1.md) の手順で `/pet/` を開く。

## 原因と修正

- 連続撫で：従来は累積6 CSS pxごとの入力をpet/afterglow中に破棄し、余韻終了時に必ず通常状態へ戻っていた。Safari固有のイベント欠落を確認したわけではない。6px判定は維持し、成立時刻1個だけをモデルに保持する。余韻終了時、直近**0.4秒**以内の移動があればその場で次のpetへ移る。小刻みな入力（2px/0.1秒なら6px/0.3秒）に余裕を持たせ、古い入力を残さないための値。移動停止直後0.4秒以内は継続扱いになり得るが、その後は反復しない。単なる長押しは移動時刻を更新しない。
- 指離し・cancel・lostcapture・leave・領域外・非表示・pagehide・モード変更・リセットで移動履歴を解除。現在の反応は完了するが、次の予約はない。単一rAFと状態機械を維持し、キュー・追加タイマー・追加ハートは作らない。ハート1個は反応開始時に膨らみ、余韻中に薄くなる。
- pointerdownで即反応し、ポインター由来のclick（detail>0）は無視する。長押し後に反応が終わってからclickが届く二重反応も防ぐ。detail=0のキーボード・支援技術の起動は保持する。
- 黒枠：標準のタップハイライト、フォーカス枠、buttonのネイティブ外観が候補。Safari実機で原因確定はできていない。`#pet`だけに透明tap-highlight、appearance:none、`:focus:not(:focus-visible)`のoutline抑止を設定。既存の3px focus-visibleとaria-label/native buttonは保持。他の操作要素は変更しない。
- 横画面：従来の55svh/min150pxと縦積みヘッダーで、部屋が低く操作ボタンも画面外だった。低高さ横画面だけヘッダーを横並び・折返しにし、部屋72svh（vhフォールバック）/min220px、Safe Areaを考慮した余白に変更。画面固定・スクロール禁止・自動スクロールは追加しない。

## 寸法と比較画像

Chromium、CSS px、既定設定・静止idle。ペットサイズは透明余白も含む共通キャンバスの一辺。
同じ現行ページで基準mainのCSSと修正CSSを比較。SafariのブラウザUIやSafe Areaの実測ではない。
`python scripts/capture_pet_safari.py` で再現可能。生データは [measurements.json](pet-safari/measurements.json)。

| viewport | 部屋高 前→後 | ペット 前→後 | 撫でるボタン下端 前→後 |
|---|---:|---:|---:|
| 667×375 | 206.3→270.0 | 157.8→157.8 | 399.6→363.0 |
| 844×390 | 214.5→280.8 | 182.8→202.0 | 414.9→373.8 |
| 874×402 | 221.1→289.4 | 188.7→209.5 | 421.5→382.4 |
| 667×280（短い領域） | 154.0→220.0 | 123.2→157.8 | 347.4→313.0 |

既存の表示比率25%と収容補正は変更していない。部屋が広がり高さ制限による縮小が緩和されたサイズ差。
通常の横画面3サイズは部屋とボタンが同時に入り、280px高では自然な縦スクロールで操作する。

| viewport | 変更前 | 変更後 |
|---|---|---|
| 667×375 | ![](pet-safari/667x375-before.png) | ![](pet-safari/667x375-after.png) |
| 844×390 | ![](pet-safari/844x390-before.png) | ![](pet-safari/844x390-after.png) |
| 874×402 | ![](pet-safari/874x402-before.png) | ![](pet-safari/874x402-after.png) |
| 667×280 | ![](pet-safari/667x280-before.png) | ![](pet-safari/667x280-after.png) |

## 検証と限界

- ペット14件：素材ハッシュ、モデル、10秒のネイティブタッチ注入による小移動と複数反応、位置固定、停止、長押し解除click、各解除経路、連打・単一rAF/ハート、非表示復帰、キーボードフォーカス、本体起動を検証。
- 横画面4サイズ、縦390×844、iPad820×1180/1180×820、Split View320×900/700×500で全8フレーム収容・反転・横はみ出し、回転による位置補正、パネルへの自然なスクロールと自動スクロールなしを検証。
- 版検査10件、画像問題/容量/編集19件と限定ランナー回帰、JS構文、diff検査。最終HEADのリモートCI結果はPR本文を参照。
- WebKitの起動は実行ファイル未導入で失敗。標準 `python -m playwright install webkit` もcdn.playwright.dev / playwright.download.prss.microsoft.comのHTTP 403 Domain forbiddenで失敗。WebKit合格とは扱わない。
- タッチ注入はChromium CDP、非表示/BFCacheは合成ライフサイクルイベント。実iOSや実BFCacheを再現した検査ではない。

Safari実機で公開前に再確認する項目：5〜10秒のゆっくりした撫で・停止/指離し・領域外・長押し・連打とハート、黒枠の消失、Tab/Enter/SpaceとVoiceOver、実アドレスバー伸縮・Safe Area・縦横回転・Split View・調整パネル、別アプリからの復帰と実BFCache。端末/OS/Safari版と設定を記録する。
未解決：Safari実機上で3件が改善したかは未確認。OSの停止・長時間利用も未検証。

## 変更境界

`pet/pet.js`、`pet/style.css`が動作修正。`pet/index.html`は配信版のみ。
`index.html`、`runner/index.html`、`runner/game.js`はAPP_VERSION/キャッシュ識別子のみ。
テスト、比較生成スクリプト、本文書と画像を追加。
素材8枚・元JSON・共通足元Y=438・config.jsの初期値は不変。
学習/キャッチャー/ランナーのロジック・iframe構成・コイン/カード/履歴・DB/backup/PWAは変更しない。
マージ・タグ・デプロイ・Issueクローズは行わない。
