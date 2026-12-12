# 追加高速化 Phase 2 / Issue #191

開始main・原本保全コミット: `4b5a4dc57b92ec157c4a88f8dcd32e5a7142081d` (v1.7.88)。予定版v1.7.89。Refs #191。
PR #190マージ後の実機4/4 OK・代表比較によるQ90承認に基づき、キャラクター63枚のみ正式採用する。未マージのドラフトであり、公開成功を意味しない。

## 素材と原本保全

しば犬/なまけもの/くま各21枚。Pillow 12.3.0 / libwebp 1.6.0、WebP 512×512、RGB非可逆、quality=90、method=6、exact=True、alpha_quality=100。
原本63枚のSHA-256/bytesは既存 [capacity.json](pet-loading-189/capacity.json) のcandidate=originalに全件記録済み。Q90の承認値は同じファイルのcandidate=q90。既存原本メタデータは変更しない。配信ディレクトリに原本複製を追加しない。

|素材|原本 bytes|Q90 bytes|
|---|---:|---:|
|全63枚|9,289,024|2,329,572|
|sleep3枚|410,628|111,376|
|しば犬|3,276,616|781,928|
|なまけもの|3,099,214|789,426|
|くま|2,913,194|758,218|

削減率74.92%。圧縮後も512×512 RGBAの画素数は同じであり、デコード後メモリが74.92%減るとは限らない。実機メモリは未測定。

再生成・採用手順（checkout外に出力）:

```sh
python -m pip install Pillow==12.3.0 numpy==2.3.5
python scripts/pet_originals.py /tmp/pet191-originals
python scripts/compare_pet_compression.py /tmp/pet191-private --qualities 90
python scripts/adopt_pet_q90.py /tmp/pet191-private/q90
python scripts/pet_image_hashes.py --write
```

libwebpは`python -c "from PIL import features; print(features.version('webp'))"`で1.6.0を確認する。採用スクリプトは63件全ての承認SHA/容量一致を先に検査し、不一致なら置換しない。再生成元は常に固定コミット。現在の配信Q90を再圧縮しない。浅いcloneでは固定コミットをfetchしてから実行する。
比較用アプリ準備もalpha比較の基準を固定原本へ変更した。旧AssetTestは一時抽出原本へ向け、SHA/容量/VP8L/領域外RGB完全一致/feet/口アンカー/メタデータの全assertを維持。別のpet_q90_testで全登録・承認SHA/bytes・WebP/512・alpha画素完全一致・bbox・元メタデータ不変・現行ハッシュ表を検査する。RGBの非可逆変化を原本検査の免除に使わない。

復旧する場合は専用ブランチで以下を実施し、通常版を更新して回帰・配信監査の承認値を原本に対応させたPRを作成する。mainへ直接実行しない。

```sh
git restore --source=4b5a4dc57b92ec157c4a88f8dcd32e5a7142081d -- assets/pet/shiba assets/pet/sloth assets/pet/bear
python scripts/pet_image_hashes.py --write
```

## 配信監査とキャッシュ

公開監査は公開ページAPP_VERSIONから明示的にv1.7.88=original、v1.7.89=q90の承認manifestを選ぶ。未知版・不正hash表・MIME・容量・SHA・参照版の不一致を失敗とする。公開版63件とPR checkoutのバイト比較を廃し、未公開PRのQ90素材検査とは分離する。旧/新配信・不正素材・不正識別子を模擬HTTP応答で試験する。今後のアプリ版追加時には素材が同じでも監査の承認版を明示追加する。
PRのCI成功は未公開PRのデプロイ成功を意味しない。マージ後のPages監査は別途必要。

63枚すべてのasset=SHAクエリが原本からQ90へ変わるため、v1.7.89初回は再取得が発生する。その後、画像不変のアプリ更新では同じassetクエリを維持する。明示再試行は既存のretryクエリを維持する。
クエリは過去のバイト内容の保管を保証しない。旧タブの既取得画像はキャッシュから原本を使う場合があり、未取得・eviction後・retryでは旧キーでも配信切替後Q90を受け取る可能性がある。既存loaderはSHAの実行時照合をせず、同寸法/alpha/登録の互換素材として表示する。切替途中の混在・キャッシュ滞留リスクは残る。履歴付きURLやSWは導入しない。

## 性能・画面・回帰

結果は [正式入口実測](pet-loading-191/RESULTS.md) を参照。正式学習ホームの#open-petクリック起点、合成DB・独立context・実HTTPキャッシュ、既存Phase 1計測コードを使う。各5回、1/3匹、冷/同版再訪/素材不変アプリ更新、通常/接続別500kB/s/共有500kB/s近似/画像毎80ms。親DB・iframe・module・所有確定を含め全区間・GET/304/payload/cache/失敗を記録する。Resource Timingの可視性はDOM観測であり実ディスプレイ描画完了ではない。共有帯域は送信枠予約の近似で実回線ではない。

実機Safari性能/メモリ/画質・VoiceOver・物理回線・大量学習履歴・OS強制終了は未確認。自動WebKitを実機Safariと同一視しない。

実機手順: 安全なテスト端末にレビュー済みビルドを用意し、端末/OS/回線/低電力/動き軽減を記録。1/3匹の冷/再訪/素材不変更新を各5回、Web Inspectorでキャッシュ無効化せず入口→可視/お世話可/全取得と転送量・失敗を記録。全63画像の通常/拡大/明暗で顔・毛・境界・足元・口・色にじみを確認し、歩行/奥行き/ジャンプ/睡眠/おすわり/まばたき/食事/なでる/遊びのちらつきを確認する。お迎え、失敗→再試行、部分保持、背景復帰、回転、図鑑/iframe/親スクロール、発見・個別/一括開封・図鑑、プロフィール分離・保存復元も確認する。実データを試験に使用しない。

本番動作コードは画像ハッシュと通常版参照の更新のみ。全体3並列・個体内逐次・sleep優先・15/45秒タイムアウト・全画像ready条件・承認UI・育成/コイン・抽選/保存・DB12/backup12/22ストア/40MiB・学習/他ゲーム・iframeは維持。27プレゼント画像は不変。先読み・PWA/SW・解像度変更は行わない。
