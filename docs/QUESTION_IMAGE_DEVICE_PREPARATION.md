# PR #150 実機検証準備（提案・未実施）

2026-12-04確認。PR #150の確認済みHEAD `7279cb08be19b2d98234a9ab33e07afd0fabb406`、main `2a243721cafccf2edd9b2e888caab9751c506671`、対象アプリv1.7.63。PRはdraft/open。GitHub APIでPRブランチが `feat/question-images-v1-7-62` であることと、確認済みHEADの次のCIがすべてcompleted/successであることを確認した。ブランチ名に含まれる版番号は現在のAPP_VERSIONとは異なるが、clone手順では実在するPRブランチ名を使用する。

| CI | 確認済みHEADの結果 |
|---|---|
| [Question image compatibility](https://github.com/ohtsufsh-glitch/history-master/actions/runs/47287370370) | success |
| [App version](https://github.com/ohtsufsh-glitch/history-master/actions/runs/47287370315) | success |
| [Runner iframe layout](https://github.com/ohtsufsh-glitch/history-master/actions/runs/47287370576) | success |

上記は文書更新前の確認済みHEADのCI結果であり、本書の更新コミットのCI結果やSafari実機検証結果ではない。更新後のCI結果はPRに記録する。iPhone・iPad Safari実機テストは未実施。関連Issue #54（版管理）、#74（選択的検証）、#49/#15（Safari画像操作）を参照。仕様の根拠は現行実装と画像仕様変更案。Issueは更新・クローズしない。

## 必須条件と推奨環境

**本番サイトとは別オリジンの、証明書が正常に信頼されたHTTPSが必須。** 現行 `index.html` は `crypto.subtle.digest()`（問題ハッシュ等）と `crypto.randomUUID()`（回答イベント等）を使用する。LAN IPのHTTPはSecure Contextにならず、一部機能が動かないため正式な実機検証には使わない。PC自身のlocalhostで動いてもiPhone/iPadのLANアクセスで動く根拠にはならない。証明書警告を無視して進む方法も採用しない。

| 方法 | 分離・公開範囲 | 判断 |
|---|---|---|
| 手元PCの自己管理CAによるLAN内HTTPS | 本番と別host/portのorigin。信頼できるLAN内のみ | 第一候補。下記の証明書・端末信頼設定と開始前チェックが必要 |
| 既存private CodespacesのHTTPSポート転送 | github.ioと別origin。GitHub認証付き | 代替。既存の利用枠内で、両端末の認証と開始前チェックを確認。publicへ変更しない |
| LAN内HTTP | 本番とは別originだがSecure Contextでない | 正式検証には不採用 |
| 別リポジトリのGitHub Pages | 同じ owner.github.io 配下は同origin | パス変更では分離不可。別hostでの公開・権限変更は今回実施しない |
| 同じPagesの /preview/ や ?test=1 | path/queryはoriginに含まれずDBを共有 | 不採用。testプロフィールも問題マスターの隔離にはならない |
| Actions artifact / file:// | Safari用HTTPSサイトではない | 実機検証URLの代わりにしない |

originはscheme＋host＋port。DB名を変えず別originで隔離する。Safariプライベートブラウズは一時データ消失等があるため主検証にしない。

このクラウド環境とユーザー端末は同一LANではない。実機用URLは未発行。以下はユーザーの手元で行う準備手順であり、こちらで端末への証明書導入・信頼設定は行っていない。

## 手元PCで自己管理証明書を使うHTTPS手順

macOS/Linuxのシェル、Python 3、OpenSSL 1.1.1以降（`-addext`対応）が前提。`python3 --version`、`openssl version` で確認する。Windowsでは同等の環境が必要。証明書はこの検証専用に自分で作る。**第三者から渡された不明なルート証明書は絶対に信頼しない。** CAの信頼は強い権限なので、管理端末の制限がある場合は回避せずCodespaces案を使う。

1. 本番Safariで問題620問、student/testの理解度・回答履歴等を控え、完全バックアップを非公開の保存先へ保存。端末ごとに行う。バックアップをGitHub・配信フォルダ・Codespaceへ置かない。以降、本番は検証操作に使わない。
2. 手元PCの新しいフォルダで取得し、HEADをPR最新値と照合。対象アプリv1.7.63を確認する。PRブランチ名は上記のGitHub API確認値を使い、版番号から推測して変更しない。

```sh
git clone --branch feat/question-images-v1-7-62 --single-branch https://github.com/ohtsufsh-glitch/history-master.git history-master-device
cd history-master-device
git rev-parse HEAD
```

3. PCのプライベートIPv4をOSのネットワーク設定で調べる。以下の `192.168.1.20` は実際の値に置換。同じシェルで順に実行する。PCのIPが変わると証明書SANも合わなくなるため、検証中は固定する。公開ネットワーク、ルータのポート開放は使わない。

```sh
export PREVIEW_IP=192.168.1.20
export PREVIEW_DIR=$(mktemp -d)
export TLS_DIR=$(mktemp -d)
chmod 700 "$TLS_DIR"
cp index.html question-images.js "$PREVIEW_DIR/"
cp -R assets runner "$PREVIEW_DIR/"
```

4. 一時ディレクトリに検証専用CAとIP用サーバー証明書を作る（秘密鍵・証明書はリポジトリや配信ディレクトリに置かない）。CAは14日、サーバーは7日の短期有効。PC/端末の日時も正しく設定する。

```sh
(umask 077
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 14 \
  -keyout "$TLS_DIR/ca.key" -out "$TLS_DIR/ca.pem" \
  -subj '/CN=History Master Device Test CA' \
  -addext 'basicConstraints=critical,CA:TRUE' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl req -new -newkey rsa:2048 -nodes -sha256 \
  -keyout "$TLS_DIR/server.key" -out "$TLS_DIR/server.csr" \
  -subj '/CN=History Master Device Test'
cat > "$TLS_DIR/server.ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:$PREVIEW_IP
EOF
openssl x509 -req -in "$TLS_DIR/server.csr" \
  -CA "$TLS_DIR/ca.pem" -CAkey "$TLS_DIR/ca.key" -CAcreateserial \
  -out "$TLS_DIR/server.pem" -days 7 -sha256 -extfile "$TLS_DIR/server.ext"
openssl x509 -in "$TLS_DIR/ca.pem" -outform DER -out "$TLS_DIR/history-device-ca.cer"
)
openssl verify -CAfile "$TLS_DIR/ca.pem" "$TLS_DIR/server.pem"
openssl x509 -in "$TLS_DIR/ca.pem" -noout -fingerprint -sha256
```

`server.pem: OK`を確認し、CAのSHA-256指紋を手元に控える。秘密鍵 `ca.key` / `server.key` はPCから出さない。PCのシステム全体にCAを信頼登録する必要はない。

5. **公開証明書 `history-device-ca.cer` だけ**を自分のAirDropや管理下のUSB/ファイル転送でiPhoneとiPadへ渡す。メール・公開URL・GitHubで配布しない。端末で証明書プロファイルを開き、「設定 → 一般 → VPNとデバイス管理」（OSにより「プロファイルがダウンロード済み」）からインストールする。名称・発行者・詳細のSHA-256指紋をPCの値と照合し、不一致なら中止。その後「設定 → 一般 → 情報 → 証明書信頼設定」で **History Master Device Test CAだけ**の完全な信頼を有効にする。両端末で実施。証明書の信頼確認ができない場合は先へ進まない。

6. アプリを開く前の機能確認ページを配信専用フォルダに作る。これは保存データを操作しない。ゲームコードには追加しない。

```sh
cat > "$PREVIEW_DIR/secure-context-check.html" <<'HTML'
<!doctype html><meta charset="utf-8"><title>実機検証 開始前確認</title>
<h1>実機検証 開始前確認</h1><pre id="result">確認中…</pre>
<script>
(async () => {
  const r = { origin: location.origin, https: location.protocol === 'https:',
    isSecureContext: window.isSecureContext,
    subtle: typeof window.crypto?.subtle?.digest === 'function',
    randomUUID: typeof window.crypto?.randomUUID === 'function' };
  try {
    if (!r.https || !r.isSecureContext || !r.subtle || !r.randomUUID)
      throw new Error('HTTPS / Secure Context / crypto APIの条件を満たしていません');
    r.digestBytes = (await crypto.subtle.digest('SHA-256', new TextEncoder().encode('device-check'))).byteLength;
    r.uuidOK = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(crypto.randomUUID());
    r.pass = r.digestBytes === 32 && r.uuidOK;
  } catch (e) { r.pass = false; r.error = String(e); }
  document.getElementById('result').textContent = JSON.stringify(r, null, 2);
})();
</script>
HTML
```

7. HTTPSサーバーを起動（Pythonの簡易HTTPサーバーをTLSでラップ）。公開アプリファイルだけを配信し、`.git`、証明書、鍵、非公開JSONは配信しない。LAN内の受信だけをPCファイアウォールで許可する。

```sh
python3 - <<'PYHTTPS'
import os, ssl
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
handler = partial(SimpleHTTPRequestHandler, directory=os.environ['PREVIEW_DIR'])
server = ThreadingHTTPServer((os.environ['PREVIEW_IP'], 8762), handler)
tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
tls.minimum_version = ssl.TLSVersion.TLSv1_2
base = Path(os.environ['TLS_DIR'])
tls.load_cert_chain(str(base / 'server.pem'), str(base / 'server.key'))
server.socket = tls.wrap_socket(server.socket, server_side=True)
print(f"https://{os.environ['PREVIEW_IP']}:8762/secure-context-check.html", flush=True)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    server.server_close()
PYHTTPS
```

8. 同じWi-FiのiPhone/iPad Safari通常タブで `https://192.168.1.20:8762/secure-context-check.html`（IP置換）を開く。証明書警告が出たら停止し、SANのIP・期限・指紋・信頼設定を修正する。警告の迂回、HTTPへの切替は不可。接続できなければゲストWi-Fiの端末隔離、VPN、PCファイアウォールを確認する。端末のlocalhostはPCではない。
9. **両端末で** `https` / `isSecureContext` / `subtle` / `randomUUID` / `uuidOK` / `pass` がすべてtrue、`digestBytes` が32であること、表示originが本番と異なることを確認。日時・機種・OS・HEAD・検証originと結果を記録する。ひとつでも失敗なら取り込み・更新・回答を始めない。
10. 同じoriginの `/` を開き版を確認。620問や実学習履歴が見えたら停止（初期サンプルは正常）。合成問題だけを端末の「ファイル」から取り込む。[既存13ステップ](QUESTION_IMAGE_CAPACITY_REVIEW.md)はこのHTTPS originで実施し、本番DBを復元/初期化しない。再開時も同じIP/ポートを使い開始前チェックを再実施する。

### 検証後の停止・証明書削除

- Ctrl-Cでサーバー停止。検証用URLを閉じる。
- iPhone/iPadそれぞれで「一般 → 情報 → 証明書信頼設定」の該当CAの完全な信頼をオフにし、「一般 → VPNとデバイス管理」から **今回のCAプロファイルだけ**を削除する。信頼設定/プロファイルから消えたことを確認。管理プロファイル等を一括削除しない。転送した `.cer` ファイルも「ファイル」等から削除する。
- PCの `$TLS_DIR`（CA/サーバー秘密鍵・証明書等）と `$PREVIEW_DIR`（一時配信物）をパスを目視確認してから削除する。PCの信頼ストアには登録していないが、別途登録した場合は今回のCAだけ削除する。次回は新しいCAを作る。
- Safariの全Webサイトデータ削除は禁止。本番も消えるため、検証データの消去は対象ホストを十分確認する。本番で620問・控えた履歴等が変わっていないことを照合する。非公開バックアップは削除対象に含めない。

## 代替：既存private CodespacesのHTTPS転送

既存Codespaceと利用可能枠がある場合のみ。新規契約・公開設定変更はしない。残り枠や料金を確認し、枠不足なら実行を止める。転送URLの秘密性だけに頼らず、ポートの可視性を必ず **Private** にする。

1. Codespaceで対象ブランチと最新HEADを確認する。上記手順3の公開アプリだけの一時配信コピー、および手順6の開始前確認HTMLを作る。CA・端末の証明書設定は不要。非公開教材/JSON/バックアップ/履歴はCodespaceへアップロードしない。
2. Codespace内で次を起動する。バックエンドはHTTPだが、Safariからの入口はGitHub管理の信頼されたHTTPSとなる。

```sh
python3 -m http.server 8762 --bind 0.0.0.0 --directory "$PREVIEW_DIR"
```

3. VS Codeの「Ports」で8762を転送し、VisibilityがPrivate、転送プロトコルがHTTP（上記バックエンドに対応）であることを確認。**Safariで開くURLはPortsからコピーした `https://…-8762.app.github.dev/`** とする。publicや組織全体への公開に変更しない。
4. iPhone/iPadでそれぞれアクセス権を持つGitHubアカウントにログインし、転送URLの `/secure-context-check.html` を開く。上記手順9の全条件と本番とのorigin分離を確認。認証ループ/アクセス拒否が続く場合はpublic化で回避せず、手元HTTPS案へ戻る。
5. 同じ転送originの `/` で版・合成データを確認し既存13ステップを実行。Codespaceを作り直すとURL/originも変わり得る。終了後サーバー停止、転送を解除、Codespaceを停止し、一時配信物を削除。検証データを持ち帰る場合も非公開保存先だけを使う。

両方式とも実機Safariの動作は未検証。PWA/Service Worker未実装でオフライン起動は保証しない。実620問の互換性確認が必要なら別の非公開ローカル環境へバックアップのコピーを復元する別工程とし、まず合成データの試験を完了する。

## 128KiB画質試験（試験方法、結果は未取得）

外部教材の転載はしない。写真は自分で撮影し撮影/利用が許される文化財（施設規則・写り込んだ人等も確認）。用意できなければ写真試験は保留。地図は架空の地形に自作の地名・境界・凡例を描く。史料は自作文「慶長五年（1600年）九月十五日／注：年号・漢字の判読試験」等を画像化。各素材の作者・利用条件・作成日を非公開記録へ残す。自作地図は史実資料の代表性に限界がある。

同一原本から無劣化参照PNGとWebP品質90/75/60/45（必要なら解像度1600/1200/800px）を制作し、実byte数を測る。品質値だけで128KiB以下とは判断しない。PNG/WebP losslessも比較し、上限超過版はアプリへ取り込まず原本比較用に保持する。既存スクリプトで変換する：

```sh
python3 scripts/encode_question_image.py sample.webp --alt '自作の視認性試験素材' --output image-field.json
```

出力はimageフィールドのみ。既存テストの `entry()` を参考に教材と無関係なschemaVersion=1問題へ組み込む。IDは `DEVICE-IMAGE-` 等、画像なし対照・写真・地図・史料の4問を別々に用意する。既存問題の更新JSONとは混同しない。

各画像で必要情報を先に10点決める（写真の装飾、地名/凡例、漢字/年号/注釈）。通常表示とアプリ拡大で独立に採点し、必要10点をすべて読めることを合格条件とする。通常表示は全体関係と設問に必要な情報、細部は拡大で確認する設問設計も記録。拡大しても画素の情報は増えない。

| 種類 | 注目点 | 128KiB超が必要になる判断例（仮説） |
|---|---|---|
| 写真 | 輪郭・表情・装飾、WebPの色むら | 細かな彫刻/背景まで問う、高解像度が必要 |
| 地図 | 小地名・河川・境界線・凡例の色、文字周辺のにじみ | 広域全体と小地名を同時に読む必要があり、切抜きで文脈を失う |
| 文字史料 | 旧字体・濁点・数字・細い筆画・注釈 | 密度が高く縮小/圧縮で字形が変わる。可逆形式でも収まらない |

iPhone縦横、iPad縦横/Split Viewで同じ画像を比較。ページズーム・ダイアログ・ピンチ操作の可否、閉じるボタン、VoiceOver、ブラウザバー伸縮も記録。OS/機種/日時/HEAD/画像寸法/byte数/圧縮条件/通常10点/拡大10点/所要時間/読めない箇所/再現手順を1画像1端末につき記入する。すべて**未実機検証**。128KiBで写真が足りそうという見込みを合格扱いしない。参照画像では読めるが128KiB以下の候補すべてで必須情報が欠け、切抜き/分図/文章化も不適切な場合に上限緩和を別途承認対象として提示する。

## 読み込み失敗時の現行実装と将来案

### 現行実装（v1.7.63、実機Safari未検証）

画像付き問題は、画像の読み込み成功まで答え合わせを無効化し、採点処理本体でも拒否する。読み込み途中・失敗中は採点による回答履歴・連続正解・習得・コイン・カードを更新しない。失敗時はエラーと「画像をもう一度読み込む」を表示し、保存済みdata URIの読み込みを再試行できる。読み込み成功後に答え合わせが可能になる。画像なし問題の回答方法は従来どおり。

再試行は外部からの通信再取得ではないため、破損ファイル自体は再試行で直らず管理者の画像更新が必要。問題切替・画面離脱時は古い読み込み通知を無効化し、復帰時に読み直す。実機試験中に画像を読み込めない場合は、その問題の採点を進めず試験を止める。

### 将来案（未実装・要承認）

**画像必須フラグと、採点なしスキップは未実装。** 現行は画像付き問題すべてに上記の採点禁止を適用し、補助画像だから失敗中も採点できるという区別はない。画像なしで解ける補助画像と必須画像を区別する明示属性、任意画像では警告後に解答を継続できる方式は将来案であり、正式JSON仕様への追加は別承認とする。既存画像の必須/任意を自動推定せず、作者による分類と既存問題の扱いも合わせて決める。

必須画像に「採点せずスキップ」を提供する場合も別途設計・承認する案。誤答/正答、連続正解、習得度、回答履歴、コイン、カード条件を変更せず、回答イベントを保存しない設計を検討する。セッション移動だけを原子的に扱い、再開/二重タップで採点や報酬が発生しないことを試験する。同じ壊れた問題の連続再抽選をセッション内で避け、全問が失敗したら終了案内を出すことも将来案。診断を残す場合も学習履歴とは分離し個人情報を公開しない。現行で採点なしスキップが使えるとは約束しない。

## 100〜300画像の見通し（机上計算）

N枚、平均b byteの元画像なら実体Nb、Base64部分は各 `4*ceil(b/3)` byte。ASCIIのdata URIヘッダはWebPなら23文字/枚。以下JSON欄は画像srcのみの概算MiB（他の問題文・メタデータ・整形・履歴は別途加算）。

| 平均KiB | 100枚 実体 / JSON | 200枚 実体 / JSON | 300枚 実体 / JSON | 20MiBまでの枚数※ |
|---|---|---|---|---|
| 32 | 3.125 / 4.169 | 6.250 / 8.338 | 9.375 / 12.507 | 479 |
| 64 | 6.250 / 8.336 | 12.500 / 16.672 | 18.750 / 25.007 | 239 |
| 96 | 9.375 / 12.502 | 18.750 / 25.004 | 28.125 / 37.507 | 159 |
| 128 | 12.500 / 16.669 | 25.000 / 33.338 | 37.500 / 50.008 | 119 |

※全画像がその平均と同サイズのWebP、既存画像ゼロで `floor(20971520/(4*ceil(b/3)+23))`。実際は全問題のsrc文字数合計で判定。200枚は平均約76.8KiB未満、300枚は約51.2KiB未満が理論上の目安（余裕が必要）。20MiBは圧縮実体で約15MiBに相当。既存620問の文章・履歴サイズは未取得で、端末全体の必要容量は断定できない。

新規/更新入力8MiB制限は20MiBより先に到達し得る。新規追加は制作時に別IDの小さいJSONへ分け、更新は現行の8MiB以下分割書出しを利用。完全バックアップ40MiBには履歴・他ストア・整形も入るため、画像上限内でも超える可能性がある。Safariのquota、UTF-16等の文字列表現、parse/clone、画像展開メモリは別問題。1600×1200 RGBAだけで約7.3MiB/画像となるため、圧縮サイズだけでメモリ安全とは判断しない。実機では合成100→200→300問を小容量から段階投入し、保存/書出し/復元/再起動/速度/クラッシュを確認し、拒否された段階で停止する。

本資料は準備・設計案。アプリ、DB/バックアップ/JSON版、128KiB/20MiB上限、正式仕様書は変更しない。
