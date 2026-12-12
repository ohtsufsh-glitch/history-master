# 個体内並列取得 Phase 3 / Issue #193

基準はmain `f7c4de0171fe4e8dd2b95b6e651abe765b93cc35` / v1.7.89、予定版v1.7.90。PR #192マージ、Q90正式承認済み。Refs #193。

## 方式と状態遷移

従来は全体上限3でも個体内21枚が逐次で、1匹は1枠、2匹は2枠しか使えなかった。sleep先行は維持し、後続20枚を個体・AbortController（試行世代）・frameを持つ共有ジョブにする。取得中は最大3件で、キューのPromise生成は全画像の一斉HTTP取得を意味しない。

採用候補は選択個体2回→非選択個体1回の重み付きdispatch。非選択はround robinで交互に選ぶ。選択個体の未取得がなくなれば他個体へ全枠を使い、1匹でも3枠を使う。これは固定の個体別枠予約ではなく、完了ごとのdispatch比率である。異なる転送時間では瞬間的な個体別の実行数は変わる。選択IDをdispatch時に読み、選択変更だけで正常な取得をabortしない。非選択が待つのは最大2回の選択dispatchで、非選択2匹は交互に進む。待ち時間の秒数を保証するものではなく15秒/45秒の期限も維持する。

全所有sleepの結果が確定するまで後続を開始しない。新規お迎えのsleepも未開始の後続より優先し、既存の取得中画像をむやみに中断しない。sleep成功直後から既存rAFで睡眠・呼吸を描画する。中央文字は1匹でも表示された時点で非表示。live region・動き軽減・エラー・配置・通常モデルは維持する。

`paused → loading → ready / failed`。正常な離脱・hiddenでは既存stopがpausedにしてabortし、復帰時に別controllerを発行する。所有削除ではentityの一致検査、再試行ではcontrollerの一致検査で古い反映を拒否する。正常中断は失敗通知しない。

sleep後に未取得frameだけを一度ずつ登録する。成功ごとにpartialImagesへ即時保存し、失敗しても成功分は破棄しない。最初の実エラーを保持して同試行controllerをabortする。待機ジョブはabort listenerでキューから除去してrejectし、取得中ジョブは既存frameImageのabort処理でsettleする。実行中枠はrunのfinallyだけで一度解放し、未開始ジョブは枠を減らさない。全後続PromiseはallSettledで回収し、失敗通知は試行に一度だけ行う。同時失敗の診断は最初に観測した実エラーであり、後続のcancelledで上書きしない。

1画像15秒は枠取得後から、1試行45秒はキュー待ちも含む。試行timeoutも全ジョブを排出した後failedに確定する。実失敗後の明示再試行だけ既存imageRetryを使用し、成功済み画像は同じImageオブジェクトを再利用する。正常中断・再訪・素材不変更新では画像キーを変更しない。

全ジョブ成功かつ現行entity/controllerの場合にだけentity.imagesを設定する。お世話・購入・撫でるの既存readyガード、全21枚の条件、睡眠から通常への位置・奥行き・向き・行動設定は維持する。

## 比較と測定

`scripts/measure_pet_formal_loading.py`を拡張。実際の学習ホーム#open-petクリック起点、合成テストDBのみ。所有数1/2/3で期待リソース数は23/43/63（未所有サムネイル2/1/0を含む）。選択IDと個体別readyを実行時に記録してfixtureを検証する。選択対象はお迎え順により1匹=shiba、2匹=sloth、3匹=bear。

現行逐次、上限2/3、均等round robin/選択優先を比較する。予備比較は遅延・共有帯域近似を各2回、採用候補と基準は全36条件を各5回。候補切替は測定サーバーの配信レスポンスだけで行い、基準の逐次構造は変えない。

通信は通常、接続別500,000 bytes/s、共有500,000 bytes/sの送信枠予約近似、各画像80ms追加遅延。実HTTPキャッシュ（max-age=3600、SHA256 ETag）を利用し、routeやキャッシュ無効化は性能根拠に使わない。各反復で独立context、冷→再訪→素材不変版更新。版更新は配信レスポンスのquery置換のみで、画像URL集合は不変をassertする。

各区間・個体別ready・HTTP/304/payload・Resource Timing・失敗数・論理最大枠・完了後JSヒープを保存する。logical_maxはスケジューラの実行枠、http_maxはサーバーの同時画像HTTPハンドラー数（未所有サムネイルを含む）でTCP接続数ではない。resource_overlapはサムネイルを含むResource Timingの期間の重なりであり、TCPの物理通信数ではない。物理通信の厳密な同時数・画像デコードメモリ・peak RSS・端末電力/熱は未測定。JSヒープはブラウザーの粗い指標で、画像やGPUメモリ、Safariメモリを示さない。

全値と範囲、環境、圧縮生データは [測定結果](pet-loading-193/RESULTS.md) に記録する。5msポーリングのDOM可視・readyであり、画面への実描画完了ではない。単一Linuxホスト・固定順の結果を実機一般に外挿しない。

## 影響範囲と監査

実装はpet/pet.js。その他は通常のAPP_VERSION/79参照同期、公開監査のv1.7.90=q90追加、測定・集計・画像試験・文書。全63枚Q90と登録ハッシュ、原本保全・承認manifest・27プレゼント画像を変更しない。DB12/backup12/22ストア/40MiB・学習・他ゲーム・育成/コイン・ギフト確率/保存・iframe・承認UI配置は不変。ホーム先読み・SW/PWA・再圧縮は対象外。

公開監査はv1.7.88=original / v1.7.89=q90 / v1.7.90=q90のみ承認し未知版は失敗する。公開v1.7.89の読取監査はローカルで試みたが403 Forbiddenで起点を取得できず、成功と扱わない。未公開PRの素材検証・CIとは別であり、v1.7.90の公開成功を意味しない。

## Safari実機評価手順・未確認

実ユーザーデータを使わないレビュー済みビルドで、端末/OS/回線/低電力/動き軽減を記録する。1/2/3匹×冷/再訪/素材不変更新を各5回、キャッシュ無効化なしでWeb Inspectorの時刻・転送量・失敗を採取する。選択変更しながら非選択の準備が進むこと、全ready前の操作ガード、睡眠/呼吸/通常移行、VoiceOver通知、失敗/再試行/部分保持、ホーム・背景復帰・再訪・所有追加削除・プロフィール・初期化復元を確認する。

通常の性格/行動・お世話/お迎え・コイン/育成・発見演出・個別/一括開封・図鑑・保存復元・プロフィール分離・縦横/回転・iframeと親スクロールも確認する。メモリ警告・OS終了・Safari再読込・熱・電池を記録する。自動WebKitはSafari実機の性能/メモリ/安定性を保証しない。実機、実VoiceOver、実回線、大量履歴、OS強制終了は未確認。

## 予備比較・採用理由

各2回、冷キャッシュの中央値ms（選択個体お世話可 / 全画像完了）。全条件の範囲・再訪/更新・個体別値は [予備比較](pet-loading-193/preliminary/RESULTS.md) と圧縮生データを参照。

|方式|1匹 遅延|2匹 遅延|3匹 遅延|3匹 共有近似|
|---|---:|---:|---:|---:|
|均等2|1136 / 1124|1984 / 1979|2837 / 2835|5054 / 5047|
|選択優先2|1162 / 1157|1629 / 1965|1712 / 2927|2764 / 4966|
|均等3|806 / 799|1635 / 1620|2007 / 1993|5046 / 5039|
|選択優先3|803 / 791|1158 / 1414|1174 / 2018|2885 / 5008|

選択優先3を採用する。遅延条件の1匹・2匹で空き枠を活用し、3匹でも均等3より選択個体のお世話開始を約42%短縮する。3匹の全画像完了は同程度。共有帯域近似では全体転送量が支配的で並列数による総時間短縮は期待しないが、選択個体への配分により先に準備できる。上限2は3匹遅延の総時間が約2.8–2.9秒となり上限3の約2秒より長い。予備比較は少数・固定順であり小差を一般化しない。最終採用の評価は基準版との5回再測定による。

予備測定中、ナビゲーション終了時の対象外リソース送信にBrokenPipeが1回出たが、対象画像の観測・assert・失敗数は正常。予備段階のhttp_maxは未計測とし、最終測定にHTTPハンドラー同時数を追加した。計測フック参照不備による初回未完了試行は集計しない。

再現例（性能採取中は同じホストの他のブラウザー試験を停止する）:

```sh
mkdir -p /tmp/pet193-base
git archive f7c4de0171fe4e8dd2b95b6e651abe765b93cc35 | tar -x -C /tmp/pet193-base
python scripts/measure_pet_formal_loading.py . /tmp/pet193-pre-fair3.json --repeats 2 --networks latency shared --policy fair
python scripts/measure_pet_formal_loading.py . /tmp/pet193-pre-selected2.json --repeats 2 --networks latency shared --parallel 2
# --policy fair / selected と --parallel 2 / 3 の4組を比較する。
python scripts/measure_pet_formal_loading.py /tmp/pet193-base /tmp/pet193-before.json
python scripts/measure_pet_formal_loading.py . /tmp/pet193-after.json
python scripts/summarize_pet_formal_loading.py docs/pet-loading-193 /tmp/pet193-before.json /tmp/pet193-after.json
PYTHONPATH=tests python -m unittest -v pet_images_test
PET_BROWSER=webkit PYTHONPATH=tests python -m unittest -v pet_images_test
```

測定サーバーの通信制限は既存どおり `/assets/pet/` 配下WebPに適用する。表とpayload集計はキャラクターのみでギフトは除外し、アプリ全通信量ではない。HTTPハンドラー数もキャラクターだけを観測する。
