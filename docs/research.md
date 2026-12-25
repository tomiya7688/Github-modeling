# Blender 5.3 で MMD 風アニメ調の女の子モデルを作るための素材・OSS 調査

調査日: 2026-12-25 (UTC)。何もインストールしていない。確認できなかった点は「未確認」と記載。
取得に失敗したページ (403 / DNS 解決失敗) は、検索結果のスニペットに基づく情報であることを明記する。

---

## 1. MMD 関連 Blender アドオン (mmd_tools)

| 項目 | 内容 | 出典 |
|---|---|---|
| 名称 | mmd_tools (MMD-Blender/blender_mmd_tools) | https://github.com/MMD-Blender/blender_mmd_tools |
| ライセンス | GPL-3.0 (README の "Distributed under the GPLv3" と サイドバーの "GPL-3.0 license") | 同上 |
| Blender 対応 | README の表: **Blender 4.2–5.2 → MMD Tools v4.x (main ブランチ)**、Blender 3.6 → v2.x (blender-v3 ブランチ、保守終了) | 同上 |
| Blender 5.3 対応 | README の範囲上限は 5.2。**5.3 での動作は未確認** (5.3 で試す場合は実機検証が必要) | 同上 |
| PMX 書き出し | 対応。README に「Exporting model data (.pmx), motion data (.vmd), and pose data (.vpd) are supported」 | 同上 |
| 入手 URL | Blender Extensions: https://extensions.blender.org/add-ons/mmd-tools/ (ページは 403 で本文未取得。検索スニペットでは対応範囲が「4.2 — 5.-1」と表示され、表記が崩れている) / GitHub: https://github.com/MMD-Blender/blender_mmd_tools | 同上 |
| 既知の注意 | UuuNyaa フォークの Issue に、PMX 書き出し → 再インポートで見た目が変わるとの報告あり (Blender バージョン不明) | https://www.github.com/UuuNyaa/blender_mmd_tools/issues/116 (検索スニペットのみ) |
| 既知の注意 | 5.0 で add-on の実行時の変更範囲が制限された影響で動かないアドオンがある、との報告 (mmd_tools 固有の情報ではない) | 検索スニペット (MCprep 関連の記述) |

**要点**: 5.2 までは README 上で対応。5.3 は未確認。PMX 書き出しは可能。本プロジェクトは「Python スクリプトで作る」なので、mmd_tools は PMX 出力の検証用・比較用として使うのが現実的。

---

## 2. アニメ調トゥーン表現 (Cycles / EEVEE) と輪郭線

### 2-1. 輪郭線: インバーテッドハル (Solidify 方式)

- 手順の骨子: 対象オブジェクトに **Solidify モディファイア** を追加、Normals Flip を有効化、**マテリアルオフセット 1** で 2 つ目のマテリアル (黒・バックフェイスカリング有効) を輪郭用に割り当てる。Thickness で線の太さを制御。
- 制約: 背面側の輪郭のみ。前面のエッジには線が出ない。
- Solidify の厚み頂点グループで線の太さを部位ごとに変えられる (studio.blender.org のスレッドで言及)。
- 出典: https://www.blendernation.com/2020/02/28/daily-blender-tip-inverted-hull-toon-outline (検索スニペット) / https://bnpr.gitbook.io/bnpr/outline/inverse-hull-method / https://theouterlinux.gitlab.io/Public/Docs/Blender/HTML/ToonOutline.html
- 注意 (Blender 5.x): **5.x 向けの専用チュートリアルは見つからず**。記事の多くは 2.8x 時代。Backface Culling の場所はバージョンで変わってきたため、メニュー位置は実機で確認すること。Solidify の挙動に関する既知 Issue: https://projects.blender.org/blender/blender/issues/109849 (詳細未確認)
- Python 実装時の注意: Solidify の `use_flip_normals`、`material_offset`、マテリアルの `use_backface_culling` を bpy で設定する。プロパティ名は 5.3 で変わっていないか**未確認**。

### 2-2. 輪郭線: Geometry Nodes / Freestyle

- Geometry Nodes で反転ハル相当を作る方法がある (BlenderNation の roundup 記事に言及あり)。
- Freestyle: 5.1 のバグ修正ノートに「Freestyle crash in FRS_do_stroke_rendering when rendering during geometry updates」が記載 (https://developer.blender.org/docs/release_notes/5.1/bugfixes/ 検索スニペット)。Freestyle の 5.0/5.3 での仕様変更は**未確認**。
- 5.0 では Line Art 関連の改善として Grease Pencil 側のアンチエイリアス改善が報告 (https://developer.blender.org/docs/release_notes/5.0/grease_pencil/ 検索スニペット)。

### 2-3. トゥーン陰影 / EEVEE

- EEVEE の内部識別子が BLENDER_EEVEE_NEXT → BLENDER_EEVEE に変わったとの記載 (https://developer.blender.org/docs/release_notes/5.0/eevee/ 検索スニペット)。スクリプトで engine 名を指定する場合は 5.3 の値を実機で確認。
- EEVEE のトゥーン手法 (Shader to RGB + ColorRamp、Diffuse BSDF の Toon 代替など) の 5.3 での変更点: **未確認** (https://developer.blender.org/docs/release_notes/5.3/eevee/ は取得 403。検索で存在のみ確認)。
- 参考 (手法): BlendNation "How to Make a Toon Shader With Dynamic Outlines" https://www.blendernation.com/2020/02/06/how-to-make-a-toon-shader-with-dynamic-outlines/ (2020 年記事、5.x 向け検証なし)

### 2-4. 推奨 (調査からの判断)

- 輪郭: 反転ハル (Solidify) が最も単純で Python から組みやすい。
- 陰影: Principled BSDF 単体ではなく、Diffuse/Emission 系とカラーランプでの 2〜3 段階陰影を組む方式が無難。
- 5.3 での細かい挙動は実機確認が必要 (未確認)。

---

## 3. MMD モデルの体型・ボーン構成

### 3-1. 標準ボーン

- 標準ボーン = MMD 同梱の「あにまさ式ミク」のボーンから、服・髪などを除いたもの。**総数 64**。ネクタイ等はモデルによって無いため標準に含めない。
- 出典: https://scrapbox.io/motoso/%E6%A8%99%E6%BA%96%E3%83%9C%E3%83%BC%E3%83%B3 (取得成功)
- 準標準ボーン: 後から追加された、よく使われる補助ボーン (同ページ)。
- ボーン名は厳密に定義されているわけではなく、モデルごとに違う (同ページの注記)。

### 3-2. 主要ボーン名 (日本語)

検索スニペットで確認できた範囲:

- 根・体幹: 全ての親, センター, グルーブ, 上半身, 上半身2, 下半身
- 頭部: 首, 頭
- 腕 (左/右): 肩, 腕, ひじ, 手首 (指は別途)
- 出典: https://art.cleberg.net/post/harryhack91/PMX-Bone-reference-tutorial-part-1-601581593 (**取得失敗 (DNS 解決不可)**。検索スニペットのみ。セッションの許可ホストに追加されれば再取得すること)
- 補足: https://gist.github.com/tracebox55/8881942 の一覧に 首, 頭, 左腕, 左ひじ, 右腕, 右ひじ の並び。
- 脚・足 (足, ひざ, 足首) と指・目などの全件: **未確認** (完全な 64 ボーン一覧は取得できず)。

### 3-3. 頭身・比率

- **頭身の基準値 (例: 8 頭身 など)は未確認**。調査範囲では確認できず。
- 参考情報: 初音ミクの身長 158cm が MMD で「20 数ユニット」程度 (MMD に公式の実寸単位はない)。出典: https://art.cleberg.net/post/trackdancer/MMD-Tutorial-on-Chibi-sizing-Motion-Data-319113205 (検索スニペット) / https://hogarth-mmd.deviantart.com/journal/1-MMD-unit-in-real-world-units-685870002 (検索スニペット)
- 実務上の目安: 日本人の女性 (約 155〜160cm) を基準に、頭の高さ (顎〜頭頂) で身長を割った値を頭身として PMX 上で計測する方法が現実的。具体値は**未確認**のため、実モデル計測で決めること。
- 注意 (ユーザー指摘と一致): 欧米基準の成人 CC0 素体は身長・肩幅が大柄になりやすい。

---

## 4. 利用・改変できる素体・素材

すべて出典 URL 付き。ライセンスは各ページの表記。最終利用前に各ページで再確認すること。

### 4-1. CC0 候補 (女性)

| 素材 | ライセンス | 内容 | 出典 |
|---|---|---|---|
| VRoid Studio CC0 models (base_female.zip, 約 13MB) | CC0 (OpenGameArt 表記) | VRoid Studio 0.14.0 で書き出されたサンプル。alpha 版由来で VRoid が CC0 公開と記載。VRoid 公式の利用条件ページで確認が必要 | https://opengameart.org/content/vroid-studio-cc0-models (**取得 403**、スニペットのみ) / https://opengameart.org/node/170868 |
| Feminine Humanoid base mesh | CC0 (OGA 表記、2025 年 6 月投稿、Blender/anime タグ) | 女性ベースメッシュ。頭部の有無は未確認 | https://opengameart.org/content/feminine-humanoid-base-mesh (スニペット) |
| Stylized Low Poly Female Base Mesh (WIP) | CC0 (OGA 表記) | ローポリ・リギングタグ付き。WIP | https://opengameart.org/content/stylized-low-poly-female-base-mesh-wip (スニペット) |
| Character base mesh version 1 (CGTrader) | CC0 (CGTrader 表記) | .blend あり、Blender 4.2.0 表記。UV 付き | https://www.cgtrader.com/3d-models/character/woman/character-base-mesh-version-1-license-cc0 (スニペット) |

### 4-2. 要注意・対象外

- **BlendSwap 13616 "Female Anime Base Mesh"**: CC0 1.0 だが、Blender 2.7x 向け (2014 年頃)、ページに "Explicit content" ラベルあり。**性的表現を含む可能性があるため対象外として扱う** (内容は未確認。利用前に本人が確認すること)。 https://www.blendswap.com/blend/13616 (取得成功)
- 有料マーケットプレイス (Superhive, CGTrader, TurboSquid の "Anime Base Mesh" 等): "Royalty Free" 等で **CC0 ではない**。ライセンス条件を満たさないため除外。
- VRoid Hub 上のモデル: 個別のライセンス。例として FDL 1.0 の表記がある。**VRoid Hub = CC0 ではない**。各モデルのページで確認。 https://hub.vroid.com/ (スニペット)

### 4-3. 素体の選び方 (調査からの推奨)

- 大人の体型が中心の CC0 素体は、頭身を変えるとリギング・ウェイトが崩れやすい。
- 推奨の進め方: (a) VRoid の CC0 base_female を参考に、頭身・身長を PMX 上で調整 → (b) 自作スクリプトで頭部を大きく・脚を短く再構成 → (c) 顔・髪は別パーツとして生成、の順。
- ユーザー提供の AI 生成画像・自作ドット絵は参照用。ライセンス確認 (AI 生成物の利用条件) は**未確認**。

---

## 未確認事項まとめ

1. mmd_tools の Blender 5.3 動作。README は 5.2 まで。
2. Blender 5.3 の EEVEE・Freestyle・Solidify の仕様変更 (developer.blender.org が 403 で取得不可)。
3. 完全な標準ボーン 64 本の一覧 (特に脚・足・指・目)。
4. 頭身・各部比率の基準値。
5. VRoid base_female の現行ライセンス条件 (VRoid 公式ヘルプ未取得)。
6. BlendSwap 13616 の実際の内容 (性的表現の有無)。
7. art.cleberg.net が DNS 解決不可だったため、ボーン名の完全な確認は未完了。セッションのネットワーク設定で許可されれば再取得する。

---

## 出典一覧 (取得済み / スニペットのみを区別)

取得成功:
- https://github.com/MMD-Blender/blender_mmd_tools
- https://scrapbox.io/motoso/%E6%A8%99%E6%BA%96%E3%83%9C%E3%83%BC%E3%83%B3
- https://www.blendswap.com/blend/13616
- https://gist.github.com/tracebox55/8881942

検索スニペット / 取得失敗 (403 または DNS 不可):
- https://extensions.blender.org/add-ons/mmd-tools/ (403)
- https://opengameart.org/content/vroid-studio-cc0-models (403)
- https://developer.blender.org/docs/release_notes/5.3/eevee/ (403)
- https://developer.blender.org/docs/release_notes/5.0/python_api/ (403)
- https://art.cleberg.net/post/harryhack91/PMX-Bone-reference-tutorial-part-1-601581593 (DNS 不可)
- https://www.blendernation.com/2020/02/28/daily-blender-tip-inverted-hull-toon-outline
- https://www.blendernation.com/2020/02/06/how-to-make-a-toon-shader-with-dynamic-outlines/
- https://bnpr.gitbook.io/bnpr/outline/inverse-hull-method
- https://developer.blender.org/docs/release_notes/5.0/eevee/
- https://developer.blender.org/docs/release_notes/5.1/bugfixes/
- https://developer.blender.org/docs/release_notes/5.0/grease_pencil/
- https://www.github.com/UuuNyaa/blender_mmd_tools/issues/116
- https://projects.blender.org/blender/blender/issues/109849
- https://opengameart.org/content/feminine-humanoid-base-mesh
- https://opengameart.org/content/stylized-low-poly-female-base-mesh-wip
- https://www.cgtrader.com/3d-models/character/woman/character-base-mesh-version-1-license-cc0
- https://hub.vroid.com/en/characters/6703853890911762830/models/8711326286836611313
- https://art.cleberg.net/post/trackdancer/MMD-Tutorial-on-Chibi-sizing-Motion-Data-319113205
- https://hogarth-mmd.deviantart.com/journal/1-MMD-unit-in-real-world-units-685870002
