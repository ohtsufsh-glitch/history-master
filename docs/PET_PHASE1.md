# わくわくペット 段階①：独立試作

Safari実機評価後の限定改善（v1.7.65）の現行動作と検証は [PET_SAFARI_IMPROVEMENTS.md](PET_SAFARI_IMPROVEMENTS.md) を参照。以下は初回実装時の記録。

Refs #152。基準mainは `01fb8e652db6c7921bc442cebee784df02167b2a`、APP_VERSION v1.7.63 → v1.7.64。
しば犬の動き・操作感だけを評価する無料・記録なしの画面。ホーム入口は追加しない。

## 安全な起動とアクセス

このブランチをローカルへ取得し、リポジトリ直下で以下を実行する。

```sh
python3 -m http.server 3000 --bind 127.0.0.1
```

同じコンピュータで `http://127.0.0.1:3000/pet/` を開く。file://ではモジュールを読み込めない。
今回、公開・デプロイ・mainマージはしていない。GitHub Pagesの `/pet/` で開けるとは扱わない。
本体ページを開かず `/pet/` を直接使用すれば、本体のIndexedDBや学習データを開かない。

iPhone/iPad実機からローカルで評価するときは、評価用PCと端末を信頼できる同じLANへ接続する。
教材・バックアップ・認証情報を置いていない評価用チェックアウトで、
`python3 -m http.server 3000 --bind 0.0.0.0` を起動し、端末から `http://<PCのLAN内IP>:3000/pet/` を開く。
OSのファイアウォールは信頼できるLAN内だけに限定し、外部公開・ポート転送はしない。終了後はCtrl-Cで停止する。
LANのHTTPではクリップボードAPIが使えないことがあるため、JSONの手動コピーも用意している。
Cloud環境には今回HTTPプレビューポートが設定されていないため、認証付きprivate HTTPS URLは発行していない。

## 構成・既存機能との境界

- `pet/index.html`、`style.css`：独立UI、CSSの仮の部屋、44px以上の操作ボタン、折りたたみパネル。
- `pet/config.js`：しば犬定義、全初期値、調整項目。一匹のため追加の共通基盤は作らない。
- `pet/pet.js`：時間・乱数を注入できるPetModelと画面・入力制御。
- `assets/pet/shiba/`：受領した8枚とfeet_positions.jsonをバイト変更せず収録。
- `docs/PET_ASSET_MEASUREMENTS.json`：元メタデータと分離したalpha>0実測値。
- `tests/pet_phase1_test.py`、`.github/workflows/pet-phase1.yml`：新機能の検査。
- `scripts/capture_pet_phase1.py`：公開可能な試作だけのキャプチャ生成。

本体とランナーの既存ファイル変更はAPP_VERSIONと配信参照の `?v=1.7.64` / `&v=1.7.64` 同期のみ。
版更新は既存 `scripts/bump_app_version.py` を使用。`is_app_path`にpet/を追加し、新設・変更・削除・移動の版検査を追加した。
本体・ランナーの処理、既存素材、DB v10、backup v10、snapshot v2、問題schemaVersion 1は変更しない。
IndexedDB・Storage・課金・親iframe連携・Service Worker・外部CDNへの依存は試作にない。設定はメモリ内だけ。

## 状態と入力

単一のrequestAnimationFrameループで、idle → walk → idleを繰り返す。
まばたきはidleだけに割り込み、blink → idleへ戻る。まばたきで残り待機時間を延ばさない。
歩行の位相は `dt * fps`、位置は `dt * speed * roomWidth` で独立計算。
左右端では共通キャンバス全体が入る中心範囲へ収め、方向を反転する。
サイズ変更はResizeObserverとvisualViewportで再計算し、その場で範囲内へクランプする。

タップ・マウス/タッチの移動・キーボード/VoiceOverのボタン起動で即時petへ移行し歩行を中断。
pet_1 → pet_2 → afterglow（idle画像）→ 通常行動。切替でpet_2 → pet_1 → idleの比較もできる。
**petとafterglowの間は再受付・キュー追加・時間延長をしない。** 余韻が終わった後の次の入力を受け付ける。
一つのハート要素を再利用する。連打やドラッグでタイマー・ループ・ハートが増えない。
ドラッグは移動距離を累積し、6 CSS pxごとに要求する（解除時に累積値もリセット）。マウスはホバーでの撫でも受付。
Pointer Captureは操作中のみ。up/cancel/leave/領域外移動/lostcapture/非表示で解除。
`touch-action:none`はペットボタンの共通キャンバス領域に限定し、ページスクロールを許可する。

全画像をdecodeしてから操作・ループを開始する。読み込みエラー時は明示し操作を開始しない。
visibilitychange/pagehideでループ取消・入力解除。復帰で前回時刻を破棄し、pageshowの重複でも予約は一つ。
通常は経過秒を使用し、前景での極端な処理停止は1回0.25秒に制限する（通常の30/60/120Hzで速度は同じ）。
BFCacheは既存のイベントとループを再利用し、復帰時の再初期化・再登録はしない。

## 初期値と調整

| 項目 | 初期値 |
|---|---|
| 表示キャンバス | 部屋幅の25%、幅/高さ不足時は全体が入るよう縮小 |
| 歩行速度 / fps | 部屋幅12%/秒 / 6fps |
| 歩行 / 待機 | 3〜6秒 / 2〜5秒 |
| まばたき間隔 / 閉眼 | 待機中3〜6秒 / 0.15秒 |
| 呼吸 | 周期3秒、Y倍率0〜0.8%増加、足元基準で変形 |
| 歩行上下動 | 表示サイズの1.5%、上向きのみ |
| 撫でる / 余韻 | pet_1 0.2秒 → pet_2 0.8秒 / 1秒 |
| 復帰方式 | 直接idle（pet_1経由も選択可能） |
| 足元基準 | 共通Y=438、438/512（JSONの丸め値から生成しない） |

呼吸と歩行上下動は独立した意図的演出。全画像の表示サイズと足元基準、左右反転の原点は共通。
トリミング・画像ごとの倍率/位置補正はしない。
動きを減らすOS設定では自動歩行・呼吸・歩行上下動を抑える。パネルで歩行を明示選択した場合は水平歩行・フレーム確認を可能にする。

パネルは初期折りたたみ。数値は即時反映し、モードは自動/歩行/待機・まばたき/撫でる/フレーム静止を選択できる。
フレーム静止では呼吸も止める。左右反転は歩行以外の向きを切り替え、歩行中は端での反転を優先する。
JSONコピー失敗時はテキスト欄を選択し手動コピー。復元は初期値へ戻すだけで保存しない。
開閉や値変更ではスクロール・フォーカスをプログラムで移動しない（手動コピー時のみpreventScrollで選択）。

推奨調整順序：①表示サイズ → ②速度 → ③fps → ④上下動 → ⑤呼吸 → ⑥まばたき → ⑦撫でる時間と復帰方式 → ⑧余韻。

## 素材検証と許可

2026-12-06のユーザー再開指示で8枚と元feet_positions.jsonの公開GitHub収録・アプリ配信を承認済み。
同指示で、外接矩形不一致だけを理由とする停止条件を解除。元JSONは修正せず保持する。
受領ZIP SHA-256：`992ca1aa10ccce3359f9d4b3d7d9e3943bf52b310729f3613bfd8e9c472c98b6`。
8枚とも512×512、RGBA、透明度0〜255、WebP VP8Lロスレス。8枚のサイズとSHA-256は元JSONに一致。
SHA-256全件は元JSONと実測JSONに記載し、自動テストで照合する。

座標は左上原点、単位px。外接矩形はalpha>0の画素領域 `[left,top,right,bottom]`、right/bottomは含まない。
元JSONのforeground_bboxは測定閾値が不明のため、実測と区別する。最下端と足元基準438の一致は要求しない。

| フレーム | 元JSONの外接矩形 | 実測alpha>0 |
|---|---|---|
| idle | 40,56,473,438 | 38,54,480,440 |
| blink | 40,56,474,438 | 37,54,476,441 |
| walk_1 | 41,58,474,438 | 38,56,479,443 |
| walk_2 | 41,59,473,438 | 38,58,475,440 |
| walk_3 | 40,55,472,438 | 38,54,475,440 |
| walk_4 | 41,57,473,438 | 39,54,475,440 |
| pet_1 | 40,32,474,438 | 38,30,479,440 |
| pet_2 | 41,81,468,438 | 39,76,471,440 |

一覧とブラウザ描画・デモのフレームを確認し、明らかな欠損や開発停止が必要な重大な位置ずれは見られなかった。
共通キャンバスの位置はフレーム間で固定。左右反転でも表示領域・足元原点は一致する。
画像自体は頭・体・足の形が変わるので、見た目の接地感・自然さは実機評価を残す。

## 検証

```sh
python -m unittest discover -s tests -p 'pet_phase1_test.py' -v
python -m unittest discover -s tests -p 'app_version_test.py' -v
PYTHONPATH=tests python -m unittest -v question_image_test question_image_capacity_test question_editor_test
node --input-type=module --check < pet/pet.js
node --input-type=module --check < pet/config.js
python scripts/check_app_version.py --base origin/main --head HEAD
git diff --check origin/main...HEAD
```

ローカルChromium：試作10件、版検査10件、既存画像問題/編集19件を確認。
試作は乱数0.5・仮想経過時間で再現。モデルの速度/fps/境界/状態、タップ・移動・ボタン・キーボード、連打、pointercancel/領域外解除、復帰後の単一ループ、設定反映/復元/コピー両経路、画像エラー、軽減設定、DB非接続、本体起動を検査。
5種類の表示幅で8枚の共通倍率・足元原点・領域内収容・反転を検査。ライフサイクルはイベントを合成して検証しており、実際のSafari BFCache退避やOSのプロセス終了を再現したものではない。
本体ページでのAPP_VERSION、DB/backup v10とホームの起動を別コンテキストで確認。
構文検査は本体埋込JS、question-images.js、pet/config.js、pet/pet.jsを対象とする。

WebKitインストールはcdn.playwright.devとplaywright.download.prss.microsoft.comが環境の通信規則によりHTTP 403 Domain forbiddenとなり未実施。
WebKitが用意できる環境では `PET_BROWSER=webkit python -m unittest discover -s tests -p 'pet_phase1_test.py' -v` で再実行できる。
**iPhone/iPad Safari実機未検証。** VoiceOverの読み上げ、指の感触、アドレスバー伸縮、実BFCache、長時間利用は要確認。
既存CIは削除・緩和せず、同一HEADのリモート結果はPR本文へ記録する。

## 実機評価とフィードバック

1. `/pet/` を開き、「無料・記録なし」「独立試作」を確認。自動行動を30秒観察する。
2. 待機・まばたきモードで、まばたき時の頭/足元ずれ、呼吸時の接地を確認。
3. 歩行ループで4コマ順序、足元の上下動、端の反転、ちらつきと接地感を確認。上下動を0にして素材由来と演出を比較する。
4. 歩行中に直接タップ、指を動かす、ボタンを押す。即停止、pet_1→pet_2、余韻、自動復帰を確認。
5. 連打・長い撫で・指を領域外へ移動・OS操作によるcancel後でも、操作とスクロールが戻ることを確認。
6. 各フレーム静止/左右反転、pet_1経由復帰を比較し、設定JSONをコピーする。
7. iPhone縦横・iPad縦横・Split View、パネル開閉、アドレスバー伸縮、バックグラウンド30秒後の復帰、戻る/進むを確認。
8. ペット以外でスクロールできること、外付けキーボードのTab/Enter/Space、VoiceOver、OSの動き軽減設定を確認。

評価記録には端末名・OS/Safari版・向き/画面幅・モード・設定JSON・現象・再現操作・短い録画を添える。

デザインチャットへの候補：alpha外接矩形の測定方法を正式素材で明文化すること、438より下の薄い画素（最大443）と接地の見え方、まばたきの輪郭差、walk各コマの足の滑り、pet_2の頭の低下と復帰の段差。画像修正はこの段階では行わない。
企画チャットへの候補：iPhone縦で25%表示は小さめに見えること、反応中と余韻中に追加入力を受け付けない方式の自然さ、余韻1秒の長さ、直接復帰とpet_1経由の好み、ホバーでも反応する操作の評価。
これらは実機で確定した不具合ではなく、評価時に返す観点。

## 評価用キャプチャ

以下はすべてChromiumのビューポートによるキャプチャであり、Safari実機画像ではない。
横画面はページ全体を撮影しているため、画像高さはビューポートより長い。

- [iPhone相当・縦390×844](pet-phase1/iphone-portrait.png)
- [iPhone相当・横844×390](pet-phase1/iphone-landscape.png)
- [iPad相当・縦820×1180](pet-phase1/ipad-portrait.png)
- [iPad相当・横1180×820](pet-phase1/ipad-landscape.png)
- [Split View相当・320×900](pet-phase1/split-view.png)
- [歩行・撫でる短いデモ](pet-phase1/demo.mp4)

`python scripts/capture_pet_phase1.py --video` で再生成（既存Playwright/Chromiumとffmpegが必要）。
動画はブラウザ画面を連続撮影し12fpsで符号化した操作例。撮影処理時間を含むため、速度・フレームレートの計測には使用しない。
