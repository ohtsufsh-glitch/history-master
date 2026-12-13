# ペット画像の自動復旧 / Issue #202

> sleep優先制御は[レビュー対応](review-sleep-priority/README.md)で更新しています。既存330観測は初回レビュー対象HEADの記録として保持し、新しい測定と区別します。

基準main: `07f74f39b4c65fa993062a7137af7d3819068e6f` / v1.7.94。
提案版: v1.7.95。Issue #202の追記に従い購入見出しの枠だけを併せて修正する。

## 確認した事実と未確定事項

正式ホームの実際のボタンから入ったv1.7.94で、後続blinkの初回をネットワーク失敗にすると、sleep表示を保持したまま赤いエラーと手動再読み込みが表示された。該当URLの取得は1回。旧loadImagesは最初の後続フレーム失敗で同一個体のcontrollerをabortする。これにより画像表示と読み込みエラーが両立することを確認した。

これは合成障害での旧失敗経路の再現であり、実機で失敗したフレーム・通信条件・Safariキャッシュ挙動を特定したものではない。通信障害、個別timeout、Safariの取得/キャッシュ挙動、その他のライフサイクル競合は仮説のまま。

サムネイルのidle取得を保留したままくまを実際にお迎えし、選択を他個体へ切り替えてから、削除されたサムネイル側の要求を中断・キャラクター側を解放する試験を追加。これだけで元の実機エラーの原因がサムネイル削除と証明されるわけではない。

## 再試行と終了条件

- 正常初回は既存の内容ハッシュURL。失敗したフレームだけ200ms、500ms後に再試行する。初回を含め最大3取得。間隔の変更なし。
- `onerror`（通信障害と不正バイト列をブラウザAPIだけでは区別不可）、15秒の個別timeoutを候補とする。未登録素材、load後の明確な寸法不正、正常キャンセルは再試行しない。decodeを成功条件に追加しない。既存の素材登録・512×512検証を維持する。
- 個体試行45秒にはキューと待機時間も含む。キュー登録前、dispatch時、結果適用前、個体完了時にも単調時計で期限を検査する。期限でcontrollerをabortし、キューと実行中をsettleしてfailedへ収束する。
- 自動再試行のURLだけ`imageRetry`に試行識別子を付ける。手動再試行は従来の識別子を維持。成功済みpartialImagesは同じImageオブジェクトを保持し、未取得分だけ再開する。
- 1枚の失敗で正常な同居フレームをabortしない。後続PromiseはallSettledで回収し、全21枚成功時だけreadyにする。sleepが最終失敗しても残る20枚は取得を続ける。
- 実取得の共有枠は従来どおり最大3。imageSlotの外で再試行待機するため待機中は枠を占有しない。全所有sleepの結果確定を先行し、成功時は直ちに早期表示。sleepのfinallyで、成功/失敗/中断/期限の全経路をsettleする。
- 選択2回→非選択round robinの既存dispatchを維持する。選択変更ではabortしない。未所有サムネイルは従来どおりこの共有枠の対象外であり、HTTP全体の同時数と論理枠数を混同しない。

## 表示・診断・データ保護

自動復旧中は既存の準備通知を維持し、赤エラーと手動ボタンは表示しない。別個体の確定エラーは隠さず、その個体の手動再試行を他個体のloading中も利用可能にする。正常な個体のお世話は従来のready条件で継続できる。

既存の折り畳み「画像読込の詳細」に、character/frame/URL/reason/attempts/elapsedMs/origin/outcome/retryDelayMsを記録する。通常成功では記録せず、復旧後も直近の履歴を参照可能。上限60件のメモリ内記録で、ページ/iframe破棄で消える。新規DB保存・個人情報・外部送信はない。`attempts`はその個体試行における実取得回数（キャンセルされたキュー待ちは数えない）、`elapsedMs`は個体試行開始からの時間。`origin`はentity生成時のentry/adoption、`outcome`はretrying/recovered/failed。

例（実測JSONはdiagnostics.json参照）:

```json
{"character":"sloth","frame":"blink","reason":"load error (network or invalid image)","attempts":3,"elapsedMs":900,"origin":"entry","outcome":"recovered"}
```

hidden/pagehideはpausedにしてabortし、復帰時に未取得分だけ再開する。待機タイマーとabort listenerを解放し、キューのabort listenerを除去、実取得枠は既存run.finallyで一度だけ減らす。entity参照とcontroller世代の両方を検査し、旧試行のcatch/finallyが新しい状態・画像・sleep障壁を上書きしない。プロフィール変更、個別初期化、バックアップ復元では既存親処理がiframeを破棄する。所有消失は既存acceptRecordがabortしてentityを削除する。画像処理は保存APIを呼ばず、お迎え・コイン・育成の再実行を行わない。

正式入口の初回loadでは既存仕様の経過減衰を保存し得るため、画像試験のデータ不変比較はそのloadの終了後から行う。お迎え試験では実トランザクション1件・支出1件だけ増えることを区別して検査する。すべて隔離ブラウザ内の公開可能な合成fixtureを使用する。

## 購入見出し

`pet/formal.html`のローカルCSSに`#shop-title:focus {outline:none}`だけを追加した。h2のtabindex=-1、autofocus、ダイアログのラベル、select・ボタン、購入予約、ジャンプ制御、フォーカス復帰は維持する。

修正前後のcomputed outline、border、box-shadowを証跡に記録する。Chromiumの旧見出しは`outline-style:none`（幅3px）、border/shadowなしであり、iOS実機の青枠をChromium上で再現したとは扱わない。WebKitの結果とiOS Safari/VoiceOverは別に評価する。outlineの限定抑制はIssue追記の案に一致するが、実機青枠の描画元の最終確認は実機評価が必要。

## テストと証跡

`tests/pet_image_recovery_test.py`は正式ホーム→iframeの実入口を使用する。故障・時計境界・内部状態観測は試験時に配信するレスポンスにのみ注入し、製品に公開設定を残さない。

|観点|追加試験|
|---|---|
|正常1/2/3匹、追加要求なし、最大3枠|normal_one/two/three|
|後続1枚初回失敗、お迎え由来、取引重複なし|single_additional_adoption_recovers_first_failure|
|sleep/複数フレームの2回失敗→3回目復旧|transient_multiple_sleep_and_followup|
|sleep恒久失敗、他個体操作、部分保持、未取得のみ手動復旧|permanent_sleep_and_frame_manual_missing_only|
|明確な寸法不正1回終了、別個体loadingでも確定エラー表示|dimensions_are_not_retried_and_other_error_stays_visible|
|個別timeoutから復旧、全体期限sleep/後続|frame_timeout_recovers / overall_timeout_sleep_and_background|
|期限±1msで最後のフレーム完了、loading残留なし|deadline_completion_before_and_after_clock_boundary|
|サムネイル取得中のお迎えと選択変更|thumbnail_pending_adopt_and_selection|
|再試行待機hidden/復帰、取得中離脱/再訪|hidden_during_retry_resumes_partial_without_old_retry / sleep_retry_hidden_settles_barrier_and_resumes / leave_and_reenter_during_fetch|
|即時中断→復帰、旧finally世代拒否|immediate_pause_resume_old_finally_and_selection|
|画像処理中の個別初期化と同じキャラの再お迎え|reset_during_retry_and_readopt_same_character|
|プロフィール切替とバックアップ復元|profile_switch_and_backup_restore_discard_old_fetches|
|未登録素材1回終了、診断60件上限|unregistered_frame_is_not_retried_and_diagnostics_are_bounded|
|旧失敗の再現と旧見出しoutline採取|baseline_failure_and_title_evidence|
|ごはん/玩具の見出し・Tab・select・ボタン・Escape復帰|shop_title_focus_and_keyboard|

追加21件と既存pet_images_testの14件を実行する。既存14件を維持。個別timeoutの期待要求数のみ、自動再試行仕様に合わせ1→3へ更新した。既存の正式購入・ジャンプ・キャンセル・メニュー位置・保存・個別初期化・独立試用回帰も維持する。4ワークフロー/7ジョブの構成は維持し、両エンジンの既存ジョブに新試験と証跡保存を追加した。

PNG: before-error、retrying、recovered、failed、before-shop、after-shop-food/toy。CIでは各エンジンの既存成果物に`/tmp/pet202/*`を保存する。合成データだけを撮影する。

## 性能測定方法

既存`scripts/measure_pet_formal_loading.py`をそのまま再利用。1/2/3匹、normal/画像80ms追加遅延、cold/revisit/app-update、各5回をv1.7.94とv1.7.95で比較する（各90観測）。

追加`scripts/measure_pet_adoption_loading.py`は同じHTTP/cache/ETagサーバーを再利用し、1/2/3匹目のお迎え、normal/latency、cold/revisitを各5回（各60観測）。既存個体と未所有サムネイルの取得完了後、実お迎えボタンを押す時刻が起点。新個体のidleはサムネイルから同じ文書のメモリ内で再利用され、追加のResource Timingは残り20枚になる。coldはこの20枚がcoldであることを意味する。キャッシュ測定の前に合成DBだけを同じ未所有条件に戻す。route・キャッシュ無効化は使用しない。

単一Linuxホストで他のブラウザ試験を止め、基準→提案の固定順で測定する。各時刻は5msポーリングのDOM可視/お世話readyであり画面への実描画完了ではない。logical_maxは取得枠、http_maxはサムネイルを含むHTTPハンドラー数でTCP接続数ではない。測定結果はRESULTS.mdと圧縮JSON、環境JSONに保存する。実機一般の性能を保証する測定ではない。

## 維持する範囲・実機未確認

Q90キャラクター63枚、プレゼント27枚、内容ハッシュと承認素材、育成・価格・確率・ジャンプ、DB12/backup12/22ストア/40MiB、学習/他ゲーム、正式/試用データ分離、iframe/自然な親スクロールは変更しない。APP_VERSIONと80配信参照をv1.7.95へ同期し、Q90対応版を追加、未知版拒否を維持する。

iPhone/iPad Safariの青枠消失、ネイティブselectの自動展開防止/手動変更、VoiceOver、実BFCache/メモリ圧迫/実通信障害は未確認。実機では端末/OS/回線を記録し、お迎え直後に自動復旧すること、失敗が残る場合は「画像読込の詳細」を採取する。ユーザーの画像・保存データを公開リポジトリへ添付しない。

## 正常時の測定結果と限界

全330観測（通常入口180、お迎え120、交互追加30）は画像失敗0、論理最大枠3。元の全表・範囲は[RESULTS.md](RESULTS.md)に保存した。

coldの中央値ms。各欄「最初の表示 / 選択個体お世話可 / 全画像完了」。

|入口|匹|通信|v1.7.94|v1.7.95|
|---|---:|---|---|---|
|通常入口|1|normal|184 / 247 / 247|279 / 377 / 377|
|通常入口|2|normal|242 / 378 / 399|264 / 350 / 417|
|通常入口|3|normal|290 / 404 / 540|204 / 319 / 413|
|通常入口|1|latency|343 / 959 / 959|302 / 908 / 901|
|通常入口|2|latency|297 / 1186 / 1512|309 / 1174 / 1514|
|通常入口|3|latency|365 / 1358 / 2191|281 / 1181 / 2036|
|お迎え|1|normal|37 / 124 / 124|33 / 108 / 108|
|お迎え|2|normal|36 / 86 / 86|38 / 109 / 109|
|お迎え|3|normal|38 / 130 / 130|53 / 144 / 144|
|お迎え|1|latency|109 / 722 / 722|111 / 722 / 722|
|お迎え|2|latency|111 / 717 / 717|114 / 733 / 733|
|お迎え|3|latency|111 / 714 / 714|115 / 732 / 732|

正常時のネットワーク要求は全反復で同値。通常入口coldは1/2/3匹で23/43/63 GET、再訪/素材不変更新は全条件0 GET・0 payload。お迎えcoldは対象の残り20枚=20 GET、再訪は0 GET・0 payload。logical_maxは両版とも全条件3、HTTPハンドラー最大は通常入口coldで3、お迎えcoldで2–3。後者が2となる試行でも論理最大枠3であり、異なる計測層を区別する。

初回の固定順比較では1匹normalの入口が95ms、お世話が130ms悪化した。画像モジュール実行開始前が106→210ms、親DBマーカーが60→127msと遅れており、この部分では変更した画像処理はまだ実行されていない。モジュール開始→お世話の中央値も142→168msと悪化していた。悪化を隠さず、実行順・環境変動の影響を調べるため、同じ1匹normalを前後/後前で交互に5組、cold/revisit/app-updateの計30観測を追加した。

交互測定coldの「中央値 [最小–最大]」ms:

|項目|v1.7.94|v1.7.95|
|---|---|---|
|モジュール実行開始|187 [111–368]|188 [128–223]|
|最初の表示|280 [190–484]|252 [192–307]|
|お世話/全画像完了|373 [251–604]|336 [272–404]|
|モジュール開始→お世話（中央値）|187|148|

同方向の悪化は交互測定で再現しなかった。2/3匹お迎えnormalの+23/+14ms、latencyの+16/+18msも元の測定値として残す。単一ホスト・各5回・5ms観測で、細かな差や実機での統計的同等性を断定できない。一貫した大幅退行や正常時の要求増加は検出していないが、実機性能の確認は引き続き必要。

後続blinkを初回1回だけ失敗させた正式入口の復旧時間を別に5回測定した。失敗観測→復旧は中央値213ms [209–216]、個体試行開始→復旧は254ms [239–266]。全5回とも2回目で復旧し、手動操作不要。`recovery-timing.json`に各値と定義を保存した。

[旧エラー画面](before-error.png)・[再試行中](retrying.png)・[自動復旧後](recovered.png)・[最終エラー](failed.png)・[旧購入見出し](before-shop.png)・[修正後ごはん](after-shop-food.png)・[修正後あそぶもの](after-shop-toy.png)。[診断実測](diagnostics.json)と修正前後のtitle JSONも保存した。

## ローカル検証結果

- Chromium: 新規21件成功（20件一括60.462秒、sleep待機hidden追加1件4.643秒）。既存画像14件成功（追加試験と合わせた初回30件83.456秒）。
- 正式連携23件、独立ギフト試用21件、基本ペット22件の計66件成功、229.430秒。購入予約・ジャンプ・保存・キャンセル・フォーカス復帰・コイン競合・試用の開発操作を含む。
- 版管理11件、旧/新/未知版配信監査2件、63画像の内容キー照合、27ギフト素材検査、JS/Python構文、git diff --checkが成功。
- ローカルWebKit導入は配布先の403 Domain forbiddenで失敗。WebKitの製品試験結果とは解釈しない。最終HEADの既存4ワークフロー/7ジョブと両エンジンの結果はPR本文に記録する。
- 初期の追加fixtureでは、入口load時の既存経過減衰と画像処理を混同した比較、同じ文書のサムネイルidle再利用をResource Timing 21件と誤認したassert、再ロード後の試験ヘルパー消失があった。比較起点・期待値・fixtureを修正し、製品検証を省略せず再実行した。最終成功した上記の試験と330観測だけを採用した。


初回CIのWebKitでは既存画像14件のうち選択優先試験1件が失敗した。3匹のsleepを一括解放したとき、選択個体のsleepが最後に完了すると、その個体の後続キュー登録より先に他個体の待機ジョブがdispatchされるため、最初の3件に必ず選択個体が2件含まれるというfixtureの前提が成り立たなかった。選択個体のsleepを先に解放し、後続20件の登録と残るsleep実行数を確認してから他のsleepを解放するよう試験条件を固定した。選択2件というassert・sleep障壁・容量・重複/枠排出の検証は維持し、障壁の追加assertも加えた。製品コードは変更しておらず、330観測の対象コードと同一である。

初回Chromium CIでは、新規の他個体操作試験が育成値0 != 5で1件失敗していた。旧fixtureは選択保存完了を待たず、撫で後もsaving=falseのみを見ていた。実装では選択保存中の操作は保留され、ジャンプ中の撫でも着地まで延期されるため、そのflagだけで育成値の保存完了を証明できない。CI上の瞬間的なmodel/保存状態は未採取で、どちらの順序だったかは断定しない。選択保存を待ち、ジャンプ条件を明示し、UIの5 Pt表示後にDBの同じ5 Pt・取引・手動画像復旧時のDB不変を照合するよう修正した。assertを緩和せず、製品のジャンプ/育成処理は変更しない。
