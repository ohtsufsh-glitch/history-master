# プレゼント開封結果の復旧表示と確認操作（Issue #207）

基準main: `d4e601077cef228d4fabee597f4b7a51ec494f2d` / v1.7.95。提案版はv1.7.96。AGENTS.md、REQUIREMENTS、DECISIONS_AND_TESTS、PET_GIFTS_UI、P2〜P4・P5/P6の保存契約、Issue本文・追加要望を確認し、開始時open PRは0件だった。合成データだけを使用する。

## 調査で確認できたこと

- 正式ホーム→ペットiframeと独立プレゼント試用の両方で、結果を最後まで表示して閉じた場合はack完了後に対象receiptだけが消え、次回は未開封一覧になる。確認保存完了済みの同じreceiptが再表示される現象は今回の試験では再現しなかった。
- 演出中に閉じると未確認receiptが保持され、次の入口で復旧表示される。表示エラー、保存直後の離脱、未確認のままリロード、hidden、複数pending、バックアップ復元も保護対象であり、再表示そのものは不具合ではない。
- 旧版は未確認結果にも新規開封と同じ「プレゼントを開けたよ！」「1個ゲット！」を使う。旧mainのgift-ui.js・正式HTMLをテスト応答に使って実際に再現した。復旧でも獲得数は増えず、同じreceiptだった。
- 旧closeの再試行関数は可変のresultId/画面状態を参照する。通常操作での実機競合は未確認だが、対象を捕捉しない遅延処理への防御を追加した。
- ユーザー報告の具体的な閉じ方・通信/保存状態・端末は未取得である。上の合成再現を、実機報告の根本原因の特定とは扱わない。

## 表示と確認処理

|場面|見出し・数値|処理|
|---|---|---|
|新規開封|プレゼントを開けたよ！ / N個ゲット！ / K種類のプレゼントを獲得|従来の900ms（動き軽減時0ms）の箱演出と保存済みreceipt|
|未確認結果の復旧|前回の開封結果 / N個獲得済み / K種類のプレゼントを獲得済み|前回の結果である説明と開封日時、箱振りなし|
|保存成功後の表示再試行|同じ復旧表示|同じ操作のreceiptを使用し、openGiftsを再実行しない|

復旧はreceipt.groupsの今回個数・累積数・NEW・UR・コンプリートをそのまま使う。完成結果の復旧でも過去の完成を明示する。新たな抽選、獲得、集計更新はない。既存のお祝いclaimは維持する。

閉鎖要求は、ダイアログセッション・receipt ID・その操作時点の描画完了状態を捕捉する。古い閉鎖/保存再試行は別セッションへ適用しない。確認保存中の追加の閉じる/Escapeは重ねず、演出中の閉鎖要求は最初の未確認状態を保持し、描画完了後の確認へ読み替えない。

ackは既存store.acknowledgeをawaitし、成功後だけ閉じる。失敗時は結果・receiptを保持し、既存のエラー/再試行を使う。showで結果状態をクリアし、図鑑や一覧を結果確認と扱わない。対象は1receiptだけ。複数pendingは従来の入口を通じて1件ずつ確認し、他のreceiptは保持する。

**DB処理は版参照以外に変更しない。** gift-formal.js、gift-storage.js、親の正式保存処理、gift-opening.jsの保存・epoch・TX完了・集約契約を維持する。hidden/pagehide/離脱ではackしない。

## 見出しのフォーカス

正式HTMLのローカルCSSへ `#gift-title:focus {outline:none}` だけを追加。共通見出しを使う未開封一覧・新規結果・復旧結果・図鑑・詳細に適用する。tabindex=-1、showのpreventScroll focus、aria-labelledby、ボタンの可視フォーカス、Tab/Escape、閉鎖後の入口への復帰、内部スクロールを維持する。既存shop-title対策は変更しない。独立試用は共通の表示/確認処理を検証し、開発パネルを維持する。

## 追加試験

`PYTHONPATH=tests python3 -m unittest -v pet_gift_receipt_test`。正式13件+復元1件、試用13件の計27件を既存Chromium/WebKitジョブへ追加する。故障や状態観測は配信するテスト応答内だけで、製品に設定を残さない。

- 旧mainでの正常ackと演出中閉鎖→旧文言の復旧を再現。
- 単品、同種5個、異種一括、残り一覧/0個一覧、確認済み結果の非再表示。
- 演出中の連打/Escape、DOM構築エラー→同じreceipt表示再試行、未表示のまま閉鎖、リロード、hidden/復帰。
- 開封保存完了後の応答を保留して離脱。未表示receiptが復旧できること。
- 確認保存の応答を保留し、画面が閉じずreceiptが残り、連打/Escapeでも確認は1回であること。
- 実IndexedDBのack TXを非同期abortして全データ保持、再試行成功。古い再試行関数を別ダイアログ表示後に遅延実行しても影響しないこと。
- 複数pendingと未開封を共存させ、表示中の1receiptだけ削除。別タブで先に確認したreceiptへのackも安全。
- NEW25件/UR5件/コンプリートの新規結果→リロード→復旧でreceipt・個数・履歴を保持。
- 正式の実バックアップファイルdownload→プレビュー検証→復元→同じ未確認結果の表示、旧iframeの操作拒否。
- 正式/試用の5画面の見出しfocus、ボタンのキーボード可視focus、Escape/元ボタン復帰。390×844、844×390、820×1180、1180×820、320×900、500×700、500×320、文字100/200%で図鑑/詳細/閉じるの操作と横溢れを検査。

保存の各段階でDBを取得する。正式は全ストアsnapshotと既存backup12検証器、試用はmeta/finds/resultsを使う。確認による差は対象receiptの削除だけで、発見履歴、集計/ペット別数、所有、ポイント、コイン/支出は照合する。再入場/別タブloadを挟む比較だけは、通常の経時変化（fullness/moodの非増加・下限0、updatedAtの非減少）を別検査し、その3項目以外を全一致で照合する。

既存の未表示receipt保護試験を含む保存/復旧/競合assertは削除・緩和しない。既存試験は復旧時の見出し・獲得済み文言の期待値だけ更新する。既存4ワークフロー・7ジョブを維持する。

ローカルChromium: 追加27件一括成功（107.703秒）。その後、描画完了直後の遅延閉鎖をテスト応答に注入する検査と、pending ID集合の厳密照合を追加し、該当4件も成功（23.044秒）。既存の独立試用/共有UI36件成功（147.160秒）、正式プレゼント/復元/長期容量17件成功（288.042秒）、版/配信13件成功（4.772秒）。27素材・63内容ハッシュ・JS構文・差分検査も成功した。最終HEADの両ブラウザと全CIはPR本文の確定結果を参照する。

## 画面証跡

Chromiumの合成データ。各PNGと同名JSONに見出し、表示、receipt、computed styleを保存した。[computed値一覧](computed-styles-chromium.json)。Chromiumは旧版からoutline-styleがnoneのため、iOSの青枠をChromiumで再現したとは扱わない。WebKitの前後値と全27件の結果は最終PRのCI証跡で確認する。

|画面|修正前|修正後|
|---|---|---|
|未開封一覧|[前](formal-before-inbox-chromium.png)|[後](formal-after-inbox-chromium.png)|
|新規結果|[前](formal-before-new-chromium.png)|[後](formal-after-new-chromium.png)|
|復旧結果|[前](formal-before-recovery-chromium.png)|[後](formal-after-recovery-chromium.png)|
|図鑑|[前](formal-before-book-chromium.png)|[後](formal-after-book-chromium.png)|
|詳細|[前](formal-before-detail-chromium.png)|[後](formal-after-detail-chromium.png)|

[試用・修正前の復旧](trial-before-recovery-chromium.png) / [試用・復旧後](trial-recovered-result-chromium.png) / [正式・コンプリート復旧](formal-recovered-completion-chromium.png)。CIは両エンジンの `/tmp/pet207/*` を既存成果物へ保存する。

## 維持範囲・実機未確認

v1.7.95→v1.7.96、既存80配信参照を同期し、v1.7.96=Q90を監査へ追加、未知版は拒否する。25種類/27画像、確率/発見/上限/図鑑/時間モデル、DB12/backup12/22ストア/40MiB、育成/コイン/価格、試用分離、個別初期化、購入操作/ジャンプ/青枠対策、画像自動復旧/優先取得/診断、Q90の63枚・内容ハッシュ、学習/他ゲーム、iframe/親スクロールを維持する。

実機iPhone/iPad Safariの青枠消失、VoiceOver、ネイティブキーボード/OS文字拡大、実Split View、バックグラウンド/強制終了/BFCache、実機報告の操作順は未確認。Linux自動WebKitと区別する。ドラフトPRで停止し、マージ・公開・タグ・Issueクローズ・実ユーザーデータ操作は行わない。
