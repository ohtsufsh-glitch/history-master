# プレゼント P5/P6 正式統合

開始main: df1b3b16956e35599fc5f9847fdbf4380c5c8f78 (v1.7.84)。Refs #183 / #181。

## 実装前設計・内部レビュー

DB12/backup12、旧19ストアを保持し3ストアを追加する。独立試作DB・旧試用DBを開かず移行しない。
petGiftStatesはprofile key、schema=1、正式pet epoch、高水位high、days、seen、counts、unopened、complete、celebrated、offlineNotice、leaseを保持する。最大2件。leaseは実行時のみでexport/restoreはnull。
petGiftDiscoveriesはid key、profile、giftId、petId、level(1..10)、at(非負安全整数ms)、mode(active/inactive)、opened(0/1)、開封後のみopenedAt/resultIdを保存する。profileとqueue=[profile,opened,at,id]索引。最大100,000件。
petGiftResultsはid key、profile、at、ids、groups(giftId/count/isNew/total)、complete。profile索引。未確認のみ保存、最大100,000件。確認後も発見履歴のresultId/openedAtを残し、初回公開・累積・完成を再検証可能にする。

親のみ時刻・乱数・プロフィール・所有育成を決める。既存bridgeのroute/source/固定profile/epochをTX内と完了時に照合する。正式childから開発操作は提供しない。
育成操作は既存コインTXにgift state/discoveryを追加し、旧所有・旧Lvでsettle後、既存applyを実行。同一TXで失敗時全rollback、成功後のみUI更新。replayでは追加育成しない。heartbeat/開封はpetStatesと新3ストアのみ。全学習/コイン履歴をheartbeatで読まない。
5秒観測/15秒リース、非所有者はrenewしない。未観測時間inactive、JST5/2上限、inactive直近24h先切詰めで跨日最大4個。P1パラメータ不変。
初回有効化はDB upgrade時刻。復元はepoch更新、high=max(保存値,復元時刻)、lease=nullで空白を抽選しない。旧backup1..11はgift空開始、両profileのgift消去警告と事前backup案内を表示する。初期化は対象profileのみ消去、問題非表示では保持。

内部レビュー観点：原子性、未知profile、旧iframe、未開封秘匿、旧backup警告、試作非接続、同一区間再抽選防止。保存成功前の可視更新を禁止。集計とreceiptを履歴から検証し、壊れたbackupは書込み前拒否する。DB更新を削除で強制しない。

## 復旧・実機評価

利用端末で更新前に保護者用→バックアップから保存する。DB12後は旧アプリだけに戻すとVersionErrorとなり得る。サイトデータを削除せず、前進修正したアプリで復旧しバックアップを検証・復元する。
最初にtestプロフィールで部屋→お世話→プレゼント→ステータスの順、箱タップ、個別/一括/図鑑/詳細を確認する。正式版に強制発見は設けない。演出の短時間評価は独立試作の開発パネルを使用する。
実機Safari、VoiceOver、OS強制終了、実Split View、OS文字サイズ・アドレスバー伸縮は自動WebKit試験とは別に評価する。

## 検証記録

検証は以下に記録する。最終HEADのCIはPRのChecksと照合し、実機項目は別扱いとする。

## 確定した保存契約と実装

APP_VERSION v1.7.85、DB12/backup12/22ストア。P1の25種/27画像と確率は不変。
`gift-opening.js`の純粋なreveal reducerを独立試作・正式の両方から使用する。時間は既存`gift-clock.js`、図鑑・開封・発見演出は`gift-ui.js`を共有する。正式UIに試作adapterをimportしない。
`pet/pet.js`の正式adapterは親bridgeの許可操作のみ。正式bridgeにはforce/configure/simulate/grant/resetなどを追加しない。子が渡すnow/observedAtを採用せず、親が操作開始時に時刻を固定する。確定後の通知読出しが失敗しても、成功済み育成を失敗へ読み替えない。

### 状態フィールド

- `profile`: student/test、主キー。`schema`: 数値1、`epoch`: UUID、`high`: 0〜8,640,000,000,000,000の安全整数ms。
- `lastOpen`: 最終開封ms（未開封なら0）。同プロフィールの開封TXごとに単調増加させ、同一msで開始した複数開封も、確認済みreceipt削除後に順序を再構築できる。
- `days`: JST日番号→{active:0..5,inactive:0..2}。高水位当日と前日だけ保持し、履歴の該当日の実発見数と一致する。全所有ペット共用。
- `seen`: 未開封を含む一意なgiftId集合（最大25）。`counts`: 開封したgiftId→{count,firstAt,firstPet,firstId,pets}。count/petsは正の整数、firstは開封済み履歴の最古at/id。未開封の内容を公開集計に含めない。
- `unopened`: 未開封履歴数、`complete/celebrated`: boolean、celebratedはcompleteの場合のみtrue。`offlineNotice`: 未確認の留守番通知数、非負整数で全inactive履歴数以下。
- `lease`: runtimeのみ{owner,observedAt,until}またはnull。所有者だけ5秒観測・15秒更新。exportはnullに正規化し、復元では引き継がない。

各履歴は既存の所有ペット・お迎え取引以降でなければならず、キャラ限定とLv1..10・現在到達Lv以下を検査する。openedは0/1、開封後だけopenedAt/resultIdが存在する。openedAt>=at。
発見ID/結果IDはUUID、同ストア内の重複を拒否。発見と結果は全体各100,000件を上限とし、書込み側も上限超過でTXを中止する。未開封・履歴の自動削除はしない。既存学習ストアの上限と40MiBは変更しない。
確認済み結果はresultsから除くが、開封履歴のresultId/同じopenedAtからバッチを再構築し、NEW/累積/完成を検証する。未確認receiptは同プロフィールの実在する開封済み履歴ID集合・集約・日時・完成と完全一致が必要。未知フィールド/不正型/未知ID/参照不一致は書込み前に拒否する。

### トランザクションと実行時世代

upgradeは新3ストアと索引の作成だけ。旧petStatesが存在するprofileにはupgrade時刻のgift状態を作り、以前の育成期間を抽選しない。v11の19ストアに合成レコードを入れた前後比較は全一致。
育成TXでは、petStates・既存取引/コインストア・giftStates・giftDiscoveriesを使用。giftDiscoveriesの読出しは存在しない単一キーを指定し、全履歴を読み込まない。旧育成条件のsettle、発見追加、時間/枠/seen、育成とコインを一括確定する。replayでも同じ区間は高水位によって再抽選しない。
heartbeat/一覧/開封/確認はpetStatesと新3ストアだけを使用する。queue複合索引から同profile未開封を安定順で先頭50件取得、一括対象は開始時のID集合を固定。結果と開封履歴・集計は一括TX。
長い開封・DB待機中もheartbeatをUIの操作ロックから独立させる。TX開始が遅れても、親が5秒ごとに捕捉した観測時刻を順番に確定し、処理待ちをinactiveへ誤分類しない。17秒の書込みロックを使う実DB試験で検証する。

復元・対象profile初期化・完全初期化は新epochを発行する。既存petStatesがあれば同じepochの空状態/復元状態を保存する。未利用profileには既存petStatesを新設せず、新giftStatesに空の実行時世代印を置き、初回load未完了の古いiframeも拒否する。この空世代印は所有・履歴ではなく、対応petStatesがない場合はbackupから除外する。新しい正式入口は世代を捕捉し、初回loadでそのepochのpetStatesを作る。
バックアップ復元時は全ストアを単一TXで置換し、epoch再発行とgift.high=max(保存high,復元時刻)、旧日次枠の整理、lease破棄も同じTX。旧版はgift空開始。問題非表示だけではgiftを消さない。

## UIと画面証跡

縦DOMはroom→actions→gift-entry→care-status→adoptions、横は部屋を左、右に同順序。既存正式部屋の高さ方針を保持。既存`/pet/`の配置は変えない。
閉じ箱は部屋右下72pxの代表1個と個数バッジ。アクセシブル名に未開封数、子画像は装飾扱い。0個で非表示、未確認結果は通常入口に残る。他タブは5秒以内の次の観測で保存済み数へ同期する。
頭上の！は暖色・丸い吹き出しと控えめな影。1800/700msと演出キューを維持。箱の常時表示とは独立。
正式dialogは親visualViewport/固定header/iframe矩形の表示可能範囲に合わせる。閉じるはsticky、復帰focusはpreventScroll。親スクロールを維持する。

[縦390×844](pet-gifts-p5-p6/390x844.png) / [横1180×820](pet-gifts-p5-p6/1180x820.png) / [844×390](pet-gifts-p5-p6/844x390.png) / [820×1180](pet-gifts-p5-p6/820x1180.png) / [320×900](pet-gifts-p5-p6/320x900.png) / [500×700](pet-gifts-p5-p6/500x700.png)

[発見吹き出し・常時箱](pet-gifts-p5-p6/discovery.png) / [個別開封](pet-gifts-p5-p6/single.png) / [一括開封](pet-gifts-p5-p6/bulk.png) / [図鑑](pet-gifts-p5-p6/book.png) / [コンプリート](pet-gifts-p5-p6/complete.png) / [backup12プレビュー](pet-gifts-p5-p6/backup-preview.png) / [旧版警告](pet-gifts-p5-p6/legacy-warning.png)
すべてローカルの合成データで取得。実ユーザーの教材・履歴ではない。

## 長期容量・性能

[Chromiumの測定JSON](pet-gifts-p5-p6/performance-chromium.json)。2プロフィール各7個/日、365日/年、全未開封で計5,110/25,550/51,100件。既存合成学習データも含むJSONサイズ。book読出は25種のメタデータ、図鑑描画は正式iframeの25カード・画像decode・2フレーム描画待ちまで、inboxは索引先頭50件、openは1プロフィール全件一括TX。描画とSafari実機速度は別評価。

| 年 | JSON bytes | origin DB bytes | 発見ms | 図鑑読出ms | 図鑑描画ms | 一覧ms | 一括開封ms | snapshot ms | 検証ms | 復元ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 899321 | 3620864 | 13.8 | 5.6 | 520.6 | 14.1 | 1189.6 | 246.1 | 387.0 | 2590.7 |
| 5 | 4191636 | 17543168 | 137.9 | 60.5 | 482.1 | 28.1 | 6236.5 | 1260.0 | 373.9 | 5703.9 |
| 10 | 8307011 | 34553856 | 25.1 | 10.0 | 510.2 | 6.5 | 17676.0 | 1977.9 | 1501.0 | 23079.6 |

同じCloudで他の回帰/シミュレーションも走る条件での観測値。DB使用量はIndexedDBのorigin概算でファイル容量とは異なる。10年のJSONは約7.92MiBで40MiB以内。学習データも増えれば合計40MiBに達し得るため、既存制限を変更せず実利用端末でも定期バックアップを確認する。大規模一括/復元は十数〜二十数秒かかるため閉じずに完了を待つ。容量不足時はTXをロールバックし、保存済み箱・履歴を維持する。未開封や履歴を削除して回避しない。

## 既存試験の期待値変更の理由

DB/BACKUPの期待値だけ11→12、ストア数19→22へ更新する。旧v9/v11 fixture自体の版は保持し、新3ストアが空で追加されたことを別に検査して旧ストアを比較する。正式復元試験はepochの新規発行と空世代印を独立に検査し、既存19ストア/育成/取引の内容比較を維持する。合成petOp準備処理も新gift epochと整合させる。試行数・既存テスト・既存ワークフロー/ジョブを減らさない。

## 実機での短時間評価手順

1. 更新前に各端末の保護者用→バックアップでv11の完全バックアップを保存する。公開PRやGitHubへ添付しない。
2. 他タブを閉じ、レビュー済み版を導入後、管理画面でv1.7.85/DB12を確認し、v12のバックアップも別名保存する。
3. 最初はtestプロフィール。ペットの部屋・お世話・プレゼント・育成・お迎えの順、縦横/回転/Split View/文字拡大で切れないことを確認。testのお世話無料・残高不変を確認。
4. 演出の確認は独立試作gift-trial.htmlの開発パネルで、指定品・複数箱・残り1を使用する。通常/動き軽減で吹き出しが約1.8/0.7秒、箱が演出後も残り、一部開封で減り全開封で消えることを確認。試作の結果を正式へ移さない。
5. 正式では通常の発見または留守番後に箱を確認する。強制発見はない。箱→個別、入口→一括、結果を閉じず再訪→未確認結果、図鑑→詳細、別タブ開封の同期を確認する。
6. VoiceOverで部屋/お世話/プレゼント/育成の順、箱の個数、dialogの閉じる/戻る/再試行を読み上げる。アドレスバー伸縮と親スクロール、OS文字サイズ、OS強制終了後の保存状態を確認する。
7. studentはバックアップ後、既存の所有・育成・残高・学習・他ゲームを非破壊で確認する。復元/初期化の破壊的評価は隔離したテスト端末と合成バックアップを使う。旧版復元では両profileのgiftが消える警告を読む。キャンセルなら不変。

実機Safari・実VoiceOver・実OSスリープ/強制終了・実Split View・実BFCache・OS容量不足は未確認。WebKit CI成功を代替にしない。

## ローカル検証結果

- P1: 27画像SHA/品質、純粋抽選、旧承認実コードとの完全同等性、240,000サンプルの追加照合成功。既存10条件と追加13条件を各20,000試行完走、基準平均30.1406日を維持。確率は変更していない。
- 時間モデル既存9件成功（統計20,000試行×分割条件を維持）。
- 独立試作既存20件成功。共有開封reducerとUIを使用し、保存障害/描画復旧/未表示receipt/キュー/複数タブの既存検査を維持する。
- 新規正式検証11件の一括実行成功。その後、実際のv12ファイルdownload/previewと、正式UI保存失敗→同じ対象の再試行→最後の箱消去→入口へのfocus復帰を追加・再実行して成功。新規正式検証は計12件。
- 既存正式ペット18件成功（6サイズ/200%文字/既存購入24パターン/コイン・他ゲーム競合を含む）。
- 既存データ回帰101件成功（runner保存、キャッチャー、学習コイン、新モード、指摘、旧バックアップ）。問題編集7件、版管理11件も成功。
- 正式の破損検証は発見・集計17条件、未確認結果8条件を拒否。新giftストアでの非同期復元失敗は全22ストアの変更がロールバックされることを確認。v11合成19ストアは全内容保持。
- 13枚の画面証跡、1/5/10年の容量/性能を保存。親スクロール検査は、利用者が入口までスクロールした位置を基準とし、テストツールによる自動スクロールと区別した。
- ローカルWebKitは公式配布先cdn.playwright.dev / playwright.download.prss.microsoft.comが403 Domain forbiddenのため取得できなかった。WebKitは既存CIで同じ試験を実行する。最終HEADの全4ワークフロー/7ジョブの結果・URLはPRへ記録する。

レビューで見つけた修正：未利用profileにも既存petStatesを新設する案は採用せず、実行時世代印を新ストアに分離した。既存19ストアの契約を保ち、初回load前の古いセッションを拒否する。保存待ち時刻の捕捉、正式の合成準備処理のepoch整合、消えた箱へのfocus復帰、export前のgift整合性検証を追加した。

未確認項目は実機評価節のとおり。デプロイ・mainへのマージ・タグ・Issueクローズ・実ユーザーデータ操作は行わない。

日時境界の追加検証：復元した最終開封時刻がDateの最大値の場合も、次の単調増加値を範囲外の日時として保存しない。開封TXを拒否し全データを保持する試験が成功。新規正式検証はこの境界条件を含め計13件。

CIでの追加修正：WebKitの回転検査は親の縦横属性とvisualViewport高さの反映完了を待ってから、既存の配置/200%文字/幅/高さ検査を実施する。狭幅横画面は760px未満で1列を維持するCSSへ補強し、500×320も追加検査した。既存キャッチャー試験はcatchボタンだけでなく非同期render末尾のrAF開始まで待ってから、従来どおり再開・支出・景品の不変性を確認する。いずれもローカル再検証成功。テスト削除・検査省略・試行数削減はしていない。
