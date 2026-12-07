# Safari実機評価後の修正 v1.7.76

Refs #165。基準main: f059a33c6a344d69b98f4786f23933af7380a9e5（v1.7.75）。

## 原因と修正

v1.7.65の b2a14c7 と PET_SAFARI_IMPROVEMENTS.md を確認した。
当時の `#pet` が複数個体対応で `.pet` となり、一般の `button:hover` より詳細度が低くなったため、hover背景が四角く描画される。Safari固有の枠の実機原因は未確定。
ペットに限定した `button.pet` と hover/active/focus/focus-visible の背景・border・box-shadow を透明/なしに設定。既存の appearance、透明tap-highlight、touch-callout抑止を保持。ポインター由来の不要outlineを抑え、focus-visibleの3px表示は維持する。一般ボタン・影・ハート・入力処理・disabled時opacity=1は維持する。

追加ペットの購入ボタンは、所有があれば PET_PRICE（1000）と保存済み残高から不足枚数を計算し、無効・灰色表示とする。初回無料は対象外。理由は各ボタンの直下に表示しaria-describedbyで関連付ける。再読込・付与・購入・既存の他タブ復帰時同期で更新する。
確定時の不足・重複・所有状態変更は購入欄直下の専用live statusへ表示する。保存障害は「お迎えを保存できませんでした」と区別し、既存の保存保護を維持。成功結果も同じ位置へ表示する。スクロールやフォーカス移動は追加しない。

## 変更境界

- 動作: pet/style.css、pet/pet.js、pet/storage.js、pet/index.html。
- APP_VERSIONと19配信参照のみ: index.html、runner/index.html、runner/game.js（pet内の参照も同期）。
- テスト: tests/pet_safari_purchase_test.py追加、tests/pet_phase4b_test.pyの購入エラー表示先を更新。
- CI: .github/workflows/pet-phase1.ymlで既存Chromium/WebKitジョブへ新テスト追加。削除・無効化なし。
- 本資料: docs/PET_SAFARI_PURCHASE_FIX.md。

試用DB_VERSION=3/schemaVersion=3、価格・育成効果・標準値・承認素材は変更しない。正式DB・バックアップ・学習・他ゲームの動作は変更しない。

## 検証と未確認事項

追加テストは残高0/999/1000/1001、無料、キャンセル、1000枚消費、付与による再有効化、確定直前の不足/重複/所有消失、保存失敗時のデータ維持、全3種のマウス/タップ/合成touch pointer/キーボードの背景・枠・opacity、狭幅と縦横の不足表示を対象とする。既存の継続撫で・長押し・食事/遊び・複数タブ・画像失敗/再試行/個体別管理テストも維持する。

ローカルChromiumで検証。ローカルWebKitは未導入、ダウンロード先が403 Domain forbiddenで取得不能。WebKitの成否はPRの既存WebKit CIを参照する。最終HEADのCIと実行結果はPR本文に記載する。

実Safari（iPhone/iPad）での枠消失、長押し・撫で・指離し・回転、VoiceOver、OS固有ハイライト、画像復旧は未確認。公開前に端末/OS/Safari版を記録し確認が必要。WebKit自動テストはSafari実機確認の代替ではない。

ドラフトPRで停止。マージ・タグ・デプロイ・Issueクローズは行わない。
