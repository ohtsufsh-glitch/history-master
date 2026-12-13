# Issue #199 検証記録

合成データのみを一時ブラウザDBに登録。実ユーザーデータ・教材は使用しない。

![ホームと3ゲームの比較](comparison.png)

親index.htmlに既存 `.test-banner` / `.small-action` / `strong` / `.small` をそのまま使用。ホームのCSS・HTMLは変更しない。通常モードは枠全体をhiddenにする。

## データ契約

- ペット：testのpetStates / petGiftStatesを同じ新epochへ。petTransactions / petGiftDiscoveries / petGiftResults / pet支出を消去。
- キャッチャー：testのarcadePlays / arcadePrizes / arcadeBoards / crane支出を消去し、既存initialArcadeBoardで再構成。
- ランナー：testのrunnerPlays / runner支出を消去。最高点・クリアは履歴から算出するため同時に初期状態となる。
- student全データ、学習・カード・報酬・残高・他ゲーム・問題・指摘・独立試用DBは保持。
- DB12 / backup12 / 22ストア / 40MiBは変更なし。新しい永続レコード形式・ストアなし。

固定対象・viewContext・profile・画面を実行前とTX内で確認。最初のawait前にresettingを取得。処理中は対象sectionをinertにして、購入・保存・バックアップとの競合を拒否する。処理中のペット操作、クレーン動作、走行中ランナー、開いたダイアログは拒否。ランナー中断セッションは停止・保存完了を待つ。既存整合性検証と削除を同じreadwrite TXで行い、例外時は全件rollbackする。コミット後の表示失敗は削除失敗と区別して通知する。

全アプリタブが共有Web Lockを保持し、初期化は自タブの共有ロックを解放して排他ロックを即時取得する。他タブが開いていれば安全側に拒否する（他タブは閉じる必要がある）。Web Locks非対応環境でも初期化は拒否。旧iframeはepoch検査、削除済みプレイは存在検査で拒否。旧バージョンのコードはこの新ロックに参加しないため、導入時には旧タブをすべて閉じる必要がある。

キャッチャー初期化はゆにこを未解放に戻すがrunnerPlaysを削除しない。testのゆにこactive記録があればTX内で初期化全体を拒否。対象の非0支出や不整合（旧クレーンの支出日時不一致を含む）も全体拒否し、残高を変更しない。

## 自動検証

`tests/test_game_reset_test.py`：正式入口、両プロフィールの学習・コイン・3ゲーム・ペット・未開封/開封ギフトを使用。

- 対象外レコードとstudent全記録の前後比較、残高不変、backup12検証・復元往復
- キャンセル、通常プロフィール直接呼び出し拒否、旧非0支出拒否
- 書き込み途中の例外による全件rollback
- 別タブ拒否、削除済みrunner/crane保存拒否、ペット旧epoch拒否
- ゆにこの中断プレイ拒否・runner個別初期化後の解除
- 画面離脱・二重呼び出し・コミット後表示失敗の区別
- 共通CSS計算値比較、390×844 / 844×390 / 768×1024 / 1024×768 / 375×1024、150%文字、44px操作領域、通常枠非表示

Chromium追加6件成功。既存ランナーの画面先頭検証は通常モードのタイトル検証を維持してtestの枠表示・順序検証を追加（2件成功）。ダイアログの既存テストはまとめ実行で一度失敗、単独再実行で成功。既存pet_formal_test 19件、app_version_test 11件成功。WebKitローカル導入は配布ドメイン制限403のため未実行。追加テストは既存Chromium/WebKit CI双方に組み込み。

## 未確認・制限

iPhone/iPad Safari実機のタッチ・VoiceOver・文字拡大・Split Viewは未確認。旧バージョンのタブを開いたままの保守ロックは保証しない。WebKit・残りの既存回帰・最終HEADのCI結果はPR本文に追記する。
