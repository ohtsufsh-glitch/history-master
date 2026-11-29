# Issue #145 PR-A 操作配置・局所スクロール抑止

基点: main `cbabe8743bc1803bdc9743da83410b4ca0c83e1d` / v1.7.59。変更後 v1.7.60。
ローカルHTTP、一時Chromium、公開可能な合成IndexedDBを使用。正式購入・実iframeで撮影。
実時間のゲーム進行だけを止め、既存bridgeで0.3ゲーム秒進めた画面。Safari実機画像ではありません。

## 実装

- 子iframeの幅700px以上・高さ501px以上では開始系を左、ジャンプを右に配置。ジャンプは高さ80px以上、左右の空き48px以上。
- その他は開始系→ジャンプの縦配置、間隔20px。低い横画面では既存のCanvas左／HUDと操作右を維持。
- DOM・Tab順を表示と揃えるため、縦配置も開始系が上、ジャンプが下。44 CSS px以上を維持。
- ジャンプだけ `touch-action: none` と `-webkit-touch-callout: none`。既存pointerdown即時入力、detail=0 click、マウス・キーボード経路は無変更。追加のtouchイベント処理は不要と判断（Chromium検証の範囲）。
- 親ページ・iframeのサイズ/スクロール処理、物理/能力/アニメ/コース/保存/料金は無変更。PR-Bは対象外。

## 代表画面

| 表示領域 | 走行中 |
| --- | --- |
| iPhone縦 375×667 | [画像](375x667-running.png) |
| iPhone縦 390×844 | [画像](390x844-running.png) |
| iPhone横 844×390 | [画像](844x390-running.png) |
| iPad縦 820×1180 | [画像](820x1180-running.png) |
| iPad横 1024×768 | [画像](1024x768-running.png) |
| iPad横 1180×820 | [画像](1180x820-running.png) |
| Split View相当 507×768 | [画像](507x768-running.png) |

1024×768: [開始前](1024x768-ready.png) / [停止中](1024x768-paused.png) / [結果](1024x768-result.png)。
390×844: [結果](390x844-result.png) / [子の文字200%の結果](390x844-result-text200.png)。
[通常文字の実測値](measurements.json)は自動スクロールするclick操作より前に取得。
文字拡大・極小画面では結果を切り捨てず、documentのスクロールで全項目と操作に到達できることを確認。

## 検証

ローカルで変更関連14件と版管理9件、計23件成功（再実行は重複加算しない）。

- `runner_layout_test` 5件: 11表示条件で開始前/走行/停止/再開/ゲームオーバー/再挑戦/保存待ち/クリア/保存失敗/無料復旧の位置固定、親子の表示範囲、44px、16:9、文字200%、極小画面、Split View、wheel/回転/復帰。
- `runner_controls_test` 3件: CDPネイティブタッチで390×844・1024×768の長押し、指移動（ボタン外へ120px）、解放、キャンセル、操作途中の停止、再開後の入力。要求回数を直接計測し、clickとの二重実行・押し続けによる再実行なし。HUDでは親が自然にスクロール。5表示条件でDOM/Tab順とマウス/Space/Enter/detail=0 click。
- `runner_integration_test` 2件: representative_touch_layout_and_single_engine、home_formal_purchase_reload_resume_return。
- `runner_safari_test` 3件: scroll_resize_visibility_bfcache_preserve_frame_and_selection、delayed_initial_frame_does_not_override_user_scroll、history_traversal_does_not_apply_entry_scroll。Safari対策のChromium回帰であり、実機Safari検証ではない。
- `runner_header_test` 1件: sizes_initial_and_playing_coordinates_and_title。
- `app_version_test` 9件。親/子インラインJS・game.js構文、配信識別子、差分空白、コミット済み版検査。

初回はローカルsocket制限で起動できず、許可された環境で再実行。新規テストのPlaywright tap設定をCDPへ統一。
最初のレイアウト試験では保存失敗通知がiPhoneで6pxはみ出したため、通知側の余白を調整し全状態を再実行して成功。
無関係な学習/UFOの全面回帰、全ステージ攻略、全キャラクター組合せは実施していません。既存CIの検査項目は削除・無効化していません。

## iOS Safari / VoiceOver 実機で未検証

- iPhone/iPad Safariの実iframeで、タップ直後にジャンプし、長押し・指を外へ動かす・解放・OSによるキャンセル・停止再開で親が意図せずスクロールしないこと。
- HUD/余白/選択欄で自然に親をスクロールできること。既存Canvasの `touch-action: none` は今回変更していません。
- SafariのSafe Area、アドレスバー伸縮、縦横回転、Split View、BFCache/アプリ切替後の位置維持。
- OSの文字拡大、VoiceOverの読み上げ/フォーカス順、ダブルタップでの1回入力。DOM順・detail=0 click検査は実機VoiceOverの代わりにはなりません。

`touch-action`によるジェスチャー判定、長押しコールアウト、OS割込みはSafari実装に依存します。Chromiumの成功をiOS実機の保証として扱いません。
