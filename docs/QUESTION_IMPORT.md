# 問題データの取り込み・書き出し（v1.7.91 / Issue #195）

問題制作データは端末内だけで処理する。公開リポジトリには教材・実際の問題JSON・個人の履歴を登録しない。

## 対応形式

| 用途 | 最上位の指定 | 行の更新元指定 |
|---|---|---|
| 従来の追加 | `schemaVersion: 1`, `questions` | base情報は禁止 |
| 従来の更新専用 | `questionUpdateFormat: "history-master-question-update"`, `formatVersion: 1`, `schemaVersion: 1`, `questions` | 全行にbaseRevisionとbaseHash必須 |
| 新規・修正混在 | `questionImportFormat: "history-master-question-import"`, `formatVersion: 1`, `schemaVersion: 1`, `questions` | 両方なし＝追加候補、両方あり＝更新候補 |

識別子の併記、未知の形式・版、片方だけのbase情報は拒否する。壊れた更新指定を追加として扱わない。書き出し形式は従来の更新専用のまま。全時代・時代別、画像、8MiB分割、各ファイルの明示保存を維持する。回答履歴・個人の学習情報・削除済み・内蔵サンプルは書き出さない。

問題必須項目は `id`, `eraId`, `question`, `type`, `options`, `correctAnswers`, `explanation`。選択肢は `{id,text}` の2〜6個。typeはsingleまたはmultiple、正解IDは選択肢に一致させる。任意項目は `shuffleOptions`, `difficulty`, `tag`, `image`。既存の検証と正規化を使用する。

## 合成データによる混在サンプル

以下のbaseHashは説明用の値である。実際の更新時は端末から書き出した値をそのまま使うこと。このサンプルの更新行を保存するには、対応する既存問題と一致するbase情報が必要。

```json
{
  "questionImportFormat": "history-master-question-import",
  "formatVersion": 1,
  "schemaVersion": 1,
  "questions": [
    {
      "id": "SYN-NEW", "eraId": "E01", "question": "合成データ：丸い図形はどれ？",
      "type": "single", "options": [{"id":"a","text":"丸"},{"id":"b","text":"四角"}],
      "correctAnswers": ["a"], "explanation": "検証用の独自文章です。"
    },
    {
      "id": "SYN-OLD", "eraId": "E01", "question": "合成データ：青い箱はどれ？",
      "type": "single", "options": [{"id":"a","text":"青"},{"id":"b","text":"赤"}],
      "correctAnswers": ["a"], "explanation": "修正した合成説明です。",
      "baseRevision": 1,
      "baseHash": "0000000000000000000000000000000000000000000000000000000000000000"
    }
  ]
}
```

エラー例：上の更新行からbaseHashだけを消す／formatVersionを2にする／questionUpdateFormatも併記する／同じIDの行を2つ入れる。いずれも保存不可。説明用ハッシュを実際の更新元に使っても照合エラーとなる。

## 判定・制作上の注意

* 追加候補のIDが未登録なら追加。同一IDの全編集可能項目（画像、解説、難易度、タグ、シャッフル含む）が同じなら変更なし、異なれば競合。削除済みを復活させない。
* 更新候補はbaseRevision・baseHashを変更なしの場合も照合する。未登録・削除済み・内蔵サンプルは更新不可。端末から最新のマスターを書き出して修正し、ハッシュを再計算しない。
* 異なるIDで内容完全一致の新規行は除外し、対象IDを表示。設問文の類似は補助情報。更新による完全一致はエラー。混在の最終状態で判定し、無関係な既存重複は妨げない。
* 画像は既存のPNG/JPEG/WebP data URI、alt必須、caption任意。1画像128KiB、保存画像合計20MiBの制限を維持。画像の意味が変わる更新には `resetProgressOnImageChange: true` を指定する。画像変更で習得を維持する場合は追加確認する。
* ファイルは8MiB以下、1〜5000問。実際に変更される既存問題は100問まで。新規・変更なしは100問に含めない。JSONにない問題は削除しない。

## 保存と学習履歴

ファイル選択は検査のみ。件数、差分、習得判定のリセット／維持を確認して保存する。既存contentKey・改訂処理は不変。実質的な問題文・選択肢・正解・時代変更で現行習得をリセットし、解説・難易度・ジャンルのみなら維持。シャッフル変更時は中断セッションを無効化する。両プロフィールの過去回答、カード、コイン、指摘、ミニゲームは消さない。

保存直前に再計画し承認済みプランと照合。questions・sessions・sampleSettingsを含む単一readwriteトランザクションで、保存直前の全問題・削除状態・サンプル設定を同期fingerprintで再確認する。非同期SHAはトランザクション外。新規登録・更新・中断解除は全件コミットまたは全件ロールバック。別タブ変更時は再プレビューする。連続ファイル選択は世代番号で古い結果を破棄する。コミット後の画面更新失敗は保存完了と区別して通知する。

DB12・バックアップ12・22ストア・40MiB制限、既存学習アルゴリズム、画像ハッシュ、ゲーム仕様は変更しない。

## Safari実機評価手順

実ユーザーデータのないテスト用端末・ブラウザで合成問題のみを使用する。iPhone/iPadの縦横・Split View・文字拡大で統合メニューを開き、入力欄が1つで上下の操作順が自然か、差分が折り返すか確認する。タッチ／キーボードで選択→差分確認→キャンセル→保存→再取り込みを行う。VoiceOverで検査結果・保存結果の状態通知を確認する。画像の習得維持追加確認、別タブ変更、バックアップ往復、両プロフィールの旧回答・カード・コイン保持を確認する。

実機Safariと実際のVoiceOver読み上げはCloudのChromium/WebKitによる自動確認では代替できないため未確認とする。
