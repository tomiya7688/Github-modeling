# アニメ調キャラ制作の技法メモ（Blender 5.3 / Python 操作前提）

調査日: 2026-12-25（UTC）。出典URLは各項目の末尾に記載。
表記: [確認] = 出典本文または実機（Blender 5.3.1）で確認した事実 / [推測] = 出典から筆者が推測した内容 / [未確認] = 数値・手順の出典が見つからなかった項目。

---

## 1. アニメ顔の形（正面・横顔・斜め）

### 1-1. 正面: 顔の縦を5分割（数値は顔の縦＝クラウン〜あご先を100%とする）
- 顔の縦を等分して5区間: ①頭頂 ②生え際 ③目の線 ④鼻の下（鼻の付け根） ⑤あご先。[確認] 出典: https://www.clipstudio.net/oekaki/archives/176083
- 目の線は上まつ毛が ③ 上、下まつ毛は ③〜④の間。鼻の付け根は ④ 上。あごは ⑤ 付近。[確認] 同上
- 目の幅: 額の端〜正中線の中点の間に収まる。[確認] 同上
- 額は英語の入門解説では「顔の縦の約1/3」、目と鼻の区間も約1/3。[確認] 出典: https://www.alibaba.com/product-insights/how-to-draw-anime-characters-with-correct-proportions-step-by-step.html （商用解説サイト。信頼度は中程度）
- アニメ調では目を現実人体より低い位置に置くことが多い。[確認] 同上
- **スクリプト化**: 顔の高さ H を基準に z 座標を決める。目の線 z = top − 0.4H（③）、鼻の付け根 z = top − 0.6H（④）、あご先 z = top − H（⑤）。目の上端・下端は ③ を中心に上まつ毛を ③ 上へ。

### 1-2. 斜め（3/4）
- 手前の目の始点: 中心線〜側面ガイドの 1/4（女性）または 1/5（男性）。[確認] clipstudio 同上
- 手前の目の幅を 1 とすると、奥の目は約 0.7。目の間隔（中心線〜手前の目の内側角）を 1 とすると目と目の隙間は約 0.5。[確認] 同上
- 目の高さは頭頂〜あご先のほぼ中間。[確認] 同上
- 口幅（奥:手前）は女性 1:2、男性 1:3。[確認] 同上
- 口の下端は ④ とあご先の間の上 1/4。[確認] 同上

### 1-3. 横顔
- 額は頭の円に沿う（女性）、男性はやや平ら。[確認] clipstudio 同上
- 鼻先は ④ の下あたり、口は ④ のやや下。あごは ⑤ 付近。[確認] 同上
- 耳: 女性は ③〜④ の間。[確認] 同上
- **スクリプト化**: 横顔は正面の ①〜⑤ の z 値をそのまま流用し、x 方向（前後）だけ変える。鼻先 x = 顔の奥行き中心 + 0.5 * 顔の奥行き程度は [推測]。

### 1-4. 頬・あごの輪郭、メッシュの流れ
- あご: 若いキャラは尖らせ、年配や硬派なキャラは角張らせる。[確認] alibaba 同上
- 「顎が1段階」「口が気持ち悪い」などの問題は、この数値だけでは直らない。目・口周りのエッジループ流しが必要（後述 3 参照）。
- 出典（日本語の個人メモ）: 面長になりやすいので顎までの長さを縮める。顔のアタリは頭部と顔の中心線を分けて考える。 https://scrapbox.io/motoso/%E9%A1%94%E3%81%AE%E3%82%A2%E3%82%BF%E3%83%AA [確認、個人メモ]
- **頬・あご・口のエッジループ具体手順は未確認。** Blender Studio の stylized character 記事は 403 で本文取得不可。 https://studio.blender.org/training/stylized-character-workflow/5e54088c8faf011a381510e5

---

## 2. 顔の影を崩さない法線編集・転写

- Blender 5.3.1 で確認: `Mesh.normals_split_custom_set(normals)`、`Mesh.normals_split_custom_set_from_vertices(normals)`、`Mesh.corner_normals` が存在。`use_auto_smooth` は存在しない（4.1以降で削除）。[確認、実機 5.3.1 で hasattr 確認]
- 注意点（出典バグ報告）:
  - 単位長でないベクトルは挙動が不安定。単位ベクトルに正規化してから渡す。 https://projects.blender.org/blender/blender/issues/98910 [確認、報告ベース]
  - ゼロベクトルは自動法線のままのはずだが、変化が出る報告あり。 https://projects.blender.org/blender/blender/issues/44359 [確認、報告ベース]
  - 鋭いエッジ（sharp edge）フラグが勝手に変わる報告あり。 https://projects.blender.org/blender/blender/issues/110611 [確認、報告ベース]
  - 同じ値を二回設定すると正しく反映されたという古い報告あり。 https://projects.blender.org/blender/blender/issues/45984 [確認、報告ベース]
- 手順（推測）: 顔メッシュの loop ごとに法線を作る → `normals_split_custom_set` → sharp フラグを確認 → `mesh.update()`。
- 顔影の転写（別メッシュの法線を顔に持たせる）は Data Transfer モディファイアが公式手段。BNPR のカーブ髪も Data Transfer のみを使う。 https://bnpr.gitbook.io/bnpr/modeling/detailed-curve-hair [確認]
- 「顔の影を崩さない」具体的な数値手順は未確認。

---

## 3. 目の作り（くぼみ、別メッシュの瞳、まつ毛の板）

- 出典の主張（Blender Artists の議論）: 高密度トポロジーは瞼が不均一に潰れる。低ポリのベースに Subdivision をかける方法が使われる。 https://blenderartists.org/t/how-would-one-topologize-rig-a-tall-anime-eye/1650294.md [確認]
- 瞼のシェイプキー2段法: キー1で瞼の頂点を前へ、キー2で下へ閉じる（シェイプキーは頂点を直線で動かすため、一つでは弧を作れない）。 同上 [確認、ユーザー投稿]
- 「閉じた状態で作って、ボーンで開く」方法も提案あり。 同上 [確認、ユーザー投稿]
- 瞼の動きを骨で作る場合、Blender Studio の facial rigging 記事（瞼ボーン1本ずつがエッジループ1本に効く）が参照先。 https://studio.blender.org/training/facial-rigging/eyelids-deformation-bones/ [確認、検索結果の要約]
- VRChat の瞬き・目のキー: BlinkMend（Blender アドオン、Python のみ、4.2/5.2 LTS でテスト）。 https://superhivemarket.com/products/blinkmend [確認、販売ページの記述]
- くぼみ・瞳の別メッシュ・まつ毛の板: **具体的な数値・手順は未確認。** 出典なし。

---

## 4. アニメ髪の房（カーブ＋断面、重ね順、ハイライト、色の勾配）

### 4-1. カーブ髪（BNPR 出典）https://bnpr.gitbook.io/bnpr/modeling/detailed-curve-hair [確認]
- カーブは Bezier ではなく Path を使う（制御性が高い）。
- 断面（Bevel）は Bezier Circle。Resolution Preview U = 1 にすると四角になる。点を動かして台形断面にする。
- 断面を小さく複製（Shift+D）して主断面に重ねる。各断面を個別に拡大・回転する。
- 髪のモディファイアは Data Transfer のみ。
- ポリ数: Resolution Preview U を下げる。

### 4-2. 数値（Blender 5.3.1 で確認したプロパティ名・既定値）
- Curve: `bevel_depth`（既定値 0.0 を確認）, `bevel_resolution`, `taper_object`, `bevel_object`, `bevel_mode`, `fill_mode`, `resolution_u`, `use_fill_caps`, `taper_radius_mode`, `twist_mode` が存在。[確認、実機]
- 例（推測・未検証）:
```python
import bpy
cu = bpy.data.curves.new("hair_curve", "CURVE")
cu.dimensions = "3D"
cu.bevel_depth = 0.01        # 髪の太さ。値は推測
cu.bevel_resolution = 0      # 断面の細かさ。値は推測
cu.resolution_u = 12
```
- 房の重ね順: 断面 → 小さい断面（ハイライト用の別房）の順で追加。ドット単位の順番指定はカーブ同士の重なりの順序で決まる [推測]。

### 4-3. ハイライトと色の勾配
- 出典: CG Cookie の「big-medium-small」手順: 細い髪には複雑な Bevel を使わず、四角などの単純な断面で十分。完成時にはカーブを**メッシュに変換してから結合**する（そうしないと全部が同じ Bevel を使う）。 https://cgcookie.com/posts/how-to-model-hair-in-blender [確認、検索要約]
- Blender Studio フォーラム: カーブ髪は硬く切れる見た目になり、セル調に合う。 https://studio.blender.org/training/stylized-character-workflow/5d3a1c874980f083715e40f4 [確認、検索要約]
- ハイライト・色の勾配テクスチャの具体的な数値は**未確認**。

---

## 5. スクリプトで描き込み風テクスチャを作る方法

- 出典の範囲で確認できたのは、カーブ＋トゥーンシェーダーの組み合わせ（BNPR）のみ。 https://bnpr.gitbook.io/bnpr/modeling/detailed-curve-hair [確認]
- 描き込み風のテクスチャ生成（Python で画像を描いて UV に貼る等）の出典は見つからなかった。 [未確認]
- 推測: `bpy.data.images.new(name, w, h)` で画像を作り、`image.pixels` にRGBA値を書き込み、シェーダーの Image Texture に接続する方法。`pixels` は flat list 形式（[r,g,b,a]*w*h）。これは Blender API の一般的仕様で、今回の出典では未確認。

---

## 未解決・要検証
- 1-4（頬・あご・口のエッジループ流し）、2（顔影を崩さない法線転写の数値）、3（くぼみ・瞳・まつ毛の数値）、4-3（ハイライト・色の勾配の数値）、5（描き込みテクスチャ）は出典で数値確認できなかった。
- Blender の公式 API ドキュメント（docs.blender.org）は本環境から 403 で取得不可。プロパティ名は実機の Blender 5.3.1 で確認した。
- 市販 VRChat アバターの品質基準（参考画像の作品群）は今回のリサーチ対象外。

## 出典一覧
- https://www.clipstudio.net/oekaki/archives/176083 （横顔・斜め顔の比率）
- https://www.alibaba.com/product-insights/how-to-draw-anime-characters-with-correct-proportions-step-by-step.html （額・目・鼻の比率、目の位置）
- https://scrapbox.io/motoso/%E9%A1%94%E3%81%AE%E3%82%A2%E3%82%BF%E3%83%AA （顎・面長の個人メモ）
- https://blenderartists.org/t/how-would-one-topologize-rig-a-tall-anime-eye/1650294.md （瞼のトポロジー・シェイプキー）
- https://studio.blender.org/training/facial-rigging/eyelids-deformation-bones/ （瞼ボーン）
- https://superhivemarket.com/products/blinkmend （VRChat 瞬き用アドオン）
- https://bnpr.gitbook.io/bnpr/modeling/detailed-curve-hair （カーブ髪・トゥーン）
- https://cgcookie.com/posts/how-to-model-hair-in-blender （髪の細さ・変換手順）
- https://projects.blender.org/blender/blender/issues/98910 、/44359 、/110611 、/45984 （法線設定の挙動報告）
