# 歴史マスター v2.0.0 安定版

前回の GitHub Release v1.7.2 からの主な変更です。[変更履歴](https://github.com/ohtsufsh-glitch/history-master/compare/v1.7.2...7af9d45b60d36fa1a43edf53a68a863885fce128)

## 学習

- 時代別の出題で未習得の問題を優先し、習得済みの問題も復習に出るようにしました。[#53](https://github.com/ohtsufsh-glitch/history-master/pull/53)
- 画像つき問題に対応し、新規追加・既存問題の更新・タグ付けの取り込み窓口を統合しました。大きな画像つき問題の書き出しは、Safariでもダウンロードしやすいよう分割できます。[#150](https://github.com/ohtsufsh-glitch/history-master/pull/150) [#196](https://github.com/ohtsufsh-glitch/history-master/pull/196)

## ぬいぐるみキャッチャー・わくわくペット

- キャッチャーの演出を調整し、ぬいぐるみの収集状況に応じて隠し景品が解放されるようにしました。[#51](https://github.com/ohtsufsh-glitch/history-master/issues/51)
- わくわくペットでは、お迎えしたペットをなでて育てたり、コインでお世話アイテムを購入したりできます。ペットが見つけたプレゼントを開けて図鑑に集められます。[#175](https://github.com/ohtsufsh-glitch/history-master/pull/175) [#184](https://github.com/ohtsufsh-glitch/history-master/pull/184)

## わくわくランナー

- 全8ステージ（S01〜S08）が正式対応しました。ステージ・キャラクター選択、プレイの途中保存・再開、結果と記録に対応しています。S07・S08は無料試遊でも遊べます。[#97](https://github.com/ohtsufsh-glitch/history-master/pull/97) [#101](https://github.com/ohtsufsh-glitch/history-master/pull/101) [#231](https://github.com/ohtsufsh-glitch/history-master/pull/231)
- S07・S08の新規プレイと無料試遊にはコース版2を使用します。鳥と移動トゲの動き、岩の落下速度はキャラクターの走行速度から独立し、岩の落下開始距離とリフトの速度補正は維持します。コース版1の途中保存は版1で再開できます。版2の両ステージはしば犬で攻略を確認しました。[#234](https://github.com/ohtsufsh-glitch/history-master/pull/234) [実機確認の記録](https://github.com/ohtsufsh-glitch/history-master/issues/232#issuecomment-7878672126)

## Safari・保存とバックアップ

- ランナーのスクロール位置、縦横画面での配置とタッチ操作を改善しました。ペット画像は Q90 WebP で軽量化し、Safariでの読み込み失敗から再購入せずに復帰できるようにしました。[#103](https://github.com/ohtsufsh-glitch/history-master/pull/103) [#112](https://github.com/ohtsufsh-glitch/history-master/pull/112) [#168](https://github.com/ohtsufsh-glitch/history-master/pull/168) [#192](https://github.com/ohtsufsh-glitch/history-master/pull/192) [#204](https://github.com/ohtsufsh-glitch/history-master/pull/204)
- ペットとプレゼントの記録を完全バックアップに含められます。DB版と完全バックアップ版はともに12で、旧版のバックアップにも対応します。問題JSONの `schemaVersion` は1、ランナーのプレイ記録は `schemaVersion` 1、途中保存のスナップショットは版2です。[#184](https://github.com/ohtsufsh-glitch/history-master/pull/184) [#234](https://github.com/ohtsufsh-glitch/history-master/pull/234)

## 自動テストと既知の課題

- アプリ版の自動検査、問題画像の互換性検査、Chromium・WebKit でのランナー試遊やペットのテスト、Q90画像の配信監査を整備しました。[#54](https://github.com/ohtsufsh-glitch/history-master/issues/54) [#150](https://github.com/ohtsufsh-glitch/history-master/pull/150) [#192](https://github.com/ohtsufsh-glitch/history-master/pull/192) [#224](https://github.com/ohtsufsh-glitch/history-master/pull/224)
- WebKit のCIで、別タブを閉じた直後にテストモードの個別初期化に必要なロックを取得できないことがあります。原因は未確定で、調査は保留中です。[#213](https://github.com/ohtsufsh-glitch/history-master/issues/213)
- #234 の関連ランナーCIは成功しました。同PRの `pet-webkit` ジョブでは、当時の公開版 v1.7.104 の画像取得1件が HTTP 503 で失敗しました。v2.0.0 の Pages 配信・Q90画像の公開監査と、iPhone/iPad Safari での版表示、既存学習履歴・コインの維持、テストモードでのランナー起動と全8ステージ表示は、マージ後の確認項目です。[#234 のCI](https://github.com/ohtsufsh-glitch/history-master/actions/runs/50478815738) [#232](https://github.com/ohtsufsh-glitch/history-master/issues/232)
