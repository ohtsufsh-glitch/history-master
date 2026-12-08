# 段階⑥ UI改善（v1.7.80 → v1.7.81）

Refs #176。基準main: `7ea1151abdd157d977e882010e93d996aba280c9`。

## 変更

- ホームのペットカードを既存ARCADE構造に揃え、🐕 🦥 🧸と指定説明を追加。既存2カードは不変。
- 正式版の通常案内・footerを除去。care-messageは正式版では更新せず非表示。save-statusは正常時のみ空にし、`:empty`で余白を除去するため、異常メッセージが入れば再表示する。
- DOMは部屋→操作→育成状態→お迎え。親viewportによる横画面判定、iframe高さ連携、親スクロールは維持。
- 一時的なsaving/activePointerだけのロックはnative disabledを保ち、正式版専用クラスで通常色を維持。購入関数先頭の同期selectionLockedガードも維持。保存障害・不足・未準備・購入中は従来の灰色。
- 正式版のお迎えDOM再生成は所有ID集合の変化時のみ。料金は初回かどうかで決まり、残高・ロック・不足理由は既存renderCareで更新。
- APP_VERSIONと既存25配信参照をv1.7.81へ同期。試用版/ランナーの変更は配信参照のみ。DB11/BACKUP11/試用DB3・取引・価格・効果・素材・動作設定は変更なし。

## 確認画像

全て合成データ。`python scripts/capture_pet_ui.py docs/pet-ui-176 7ea1151`で再生成可能。

| 画面 | 修正前 | 修正後 |
|---|---|---|
| ホーム | [before](pet-ui-176/before-home.png) | [after](pet-ui-176/after-home.png) |
| 390×844 | [before](pet-ui-176/before-390x844.png) | [after](pet-ui-176/after-390x844.png) |
| 844×390 | [before](pet-ui-176/before-844x390.png) | [after](pet-ui-176/after-844x390.png) |
| 820×1180 | [before](pet-ui-176/before-820x1180.png) | [after](pet-ui-176/after-820x1180.png) |
| 1180×820 | [before](pet-ui-176/before-1180x820.png) | [after](pet-ui-176/after-1180x820.png) |
| 320×900 | [before](pet-ui-176/before-320x900.png) | [after](pet-ui-176/after-320x900.png) |
| 500×700 | [before](pet-ui-176/before-500x700.png) | [after](pet-ui-176/after-500x700.png) |

## 検証

Chromiumで修正前に実マウス押下で灰色・白文字化を再現。修正後は通常色・文字色・不透明度が一致しnative disabledがtrueのまま。
追加の正式UIテストで6サイズの連続リサイズ（縦横回転/Split View相当）と200%文字拡大、DOM/視覚順、通常文言なし、保存失敗・再読込復帰、押下前/中/後の色一致、Enter/Spaceイベント・合成click・連打の拒否、通常購入、不足表示、対象選択の遅延保存中の購入拒否、DOM同一性を確認。
既存PR #175の6サイズ×2商品種×2スクロール位置=24パターン・親スクロール・フォーカス復帰テストは変更せず実行。
正常保存文言を待っていた2箇所は、保存確定後careReadyにより有効になるペット操作ボタンを待つ条件へ変更。

ローカルWebKitは未導入で、ブラウザ配布先がネットワークポリシーにより403 Domain forbidden。既存WebKit CIで検証する。4ワークフロー/7ジョブは一切削除・無効化していない。
実機iPhone/iPad Safari、VoiceOver読み上げ、OSの文字サイズ設定は未確認。公開前に本PRのプレビュー/ローカル環境で部屋→操作→状態→お迎えの読み順、タッチ撫で、購入/キャンセル後のフォーカス復帰、保存再読込を確認する。

ローカル既存ペット99件、追加3件、版テスト11件、care/personalityモデルが成功。初回CIでは新規色比較のhover条件差と既存購入テストのマウス経路による撫で加点が発生。比較前にhoverを解除し、購入ヘルパーを実タッチ操作へ揃えて検証条件を分離した（製品の撫で挙動・購入効果は不変）。WebKitでも追加3件と24パターンの成功を確認。
