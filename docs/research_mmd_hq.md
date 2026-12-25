# MMD 向け高品質アニメ系モデルの調査メモ

調査日: 2026-12-25 (UTC)。出典 URL を各項目に付けた。確認できなかった点は「未確認」と書いた。
参考画像は保存していない (refs_research/ は未作成、.gitignore も未作成)。

## 1. 表情モーフ (標準名)

- MMD に公式の標準モーフ名セットは無い。コミュニティの慣習で名前が揃っているだけ。
  - 出典: https://boggy-venom-2c5.notion.site/MMD-Warudo-335ef6b6bf728075be0af5d11a93eaad (「公式の固定規格はなく、緩い慣習」と記載)
- PMX のモーフはパネル分類を持つ (眉 / 目 / 口 / その他)。
  - 出典: 未確認 (PMX 仕様書 pmx_format.md の取得が 404 で失敗。仕様の再確認が必要)
- 実務上よく使われる名前 (日本語名。英語名は一般的な慣習で、未確認):
  - 目: まばたき / 笑い / ウィンク / ウィンク右 / ウィンク２ / 目を大きく など
  - 口: あ / い / う / え / お (母音口形)、にやり など
  - 眉: 困る / 怒り / 上 / 下 など
- 推奨: 日本語のモーフ名で統一し、表情の再現は 母音 5 種 + まばたき + 笑い + 怒り 程度を最低限にする。
  名前の一覧は 未確認。MMD 向けチュートリアルや PMX Editor の標準モーフ一覧で要確認。

## 2. トゥーン (トゥーンテクスチャ) とスフィアマップ

- トゥーン: 影の付き方を決めるグラデーション。MMD は toon01〜toon10 の共有トゥーン画像を持ち、材質ごとに番号を指定できる。
  - 出典: https://art.cleberg.net/post/taemojitsu/MMD-Toon-explanation-and-shader-download-821367388 (トゥーンは影の色を戻す役割、トゥーンが無いと光と影で同じに見える場合がある、と記載)
  - 出典: 中国語ガイド (トゥーン値 1 で明暗の境界が最もくっきり、と記載): https://www.bilibili.com/read/cv28273801/
  - 共有 toon01〜10 の中身の詳細は 未確認。
- スフィアマップ (.sph / .spa):
  - .spa は加算、.sph は乗算として適用されるのが一般的理解。ただし確認できた出典は「球面に巻いたキューブマップ的な画像」という説明のみ。
  - 出典: https://answers.unrealengine.com/questions/191518/view.html
  - 乗算 / 加算の詳細、サブテクスチャの扱いは 未確認。
- PMX では材質ごとに sphere texture index と toon index を持つ。
  - 出典: https://noname0310.github.io/babylon-mmd/docs/reference/understanding-mmd-behaviour/introduction-to-pmx-and-pmd

### Blender での再現方針 (未検証の提案)
- トゥーン: Shader to RGB / Color Ramp を使い、ライトの内積 (または Shader の Lambert 系) を 2〜3 段に分けるカスタムシェーダーを作る。
- スフィアマップ: Normal を view 空間に変換し、(n.xy * 0.5 + 0.5) で UV を作ってテクスチャを引く。加算 (Add) / 乗算 (Multiply) を Mix ノードで切り替える。
- 両方とも Cycles / EEVEE どちらでも組めるが、Blender 5.x の具体的なノード名は未確認。

## 3. 揺れ物ボーンと物理

- MMD の物理は 剛体 (Rigid Body) と ジョイント (Constraint) で構成。
  - 剛体は dynamic (ボーンから離れて物理制御) と kinematic (ボーンに追従) の 2 種類。
  - ジョイントは 2 つの剛体を結ぶ。髪や服の鎖に使う。
  - 出典: https://noname0310.github.io/babylon-mmd/docs/reference/understanding-mmd-behaviour/introduction-to-pmx-and-pmd
- MMD は Bullet 2.75 を使う。babylon-mmd は Bullet 3.26 で、結果が一部異なる。
  - 出典: 同上
- ジョイントの初期値 (回転 ±10 度、移動制限なし、ばね 0) から調整して揺れを出す。
  - 出典: https://art.cleberg.net/post/amenrenet/MMD-PMX-Tutorial-Create-Basic-Physics-Easily-925673930 (要約のみ取得)
- 質量・減衰・反発の日本語解説は 未確認。
- Blender 側の提案: 物理を Blender の Rigid Body / Bone Constraints で再現する場合、必要なときだけベイクし、本番レンダリング直前に組む。
  - 出典: https://github.com/powroupi/blender_mmd_tools/wiki/Documentation (mmd_tools は物理を組むと負荷が大きく、必要時のみ推奨)

## 4. Blender の MMD 関連ツール

- blender_mmd_tools (MMD-Blender/blender_mmd_tools)
  - ライセンス: GPLv3 (or later)。Blender 拡張の掲載情報でも GPL v3 以降。
  - 機能: PMD / PMX / VMD / VPD の import / export。PMX の bone ID や表示枠を保持。
  - 出典: https://github.com/MMD-Blender/blender_mmd_tools , https://extensions.blender.org/add-ons/mmd-tools/versions
  - 注意: 一部フォーク (Andrew869/blender_mmd_tools) は MIT と記載しており、GPL 版と矛盾する。使う版の LICENSE を必ず確認すること。
  - 注意: 本リポジトリの方針 (インストールしない) に従い、導入はしていない。

## 5. CC0 素材 (髪・肌・布・トゥーン)

- Poly Haven (CC0): テクスチャ・HDRI・モデルは CC0。クレジット不要。ただしサイトの文章や画像は CC0 対象外。
  - 出典: https://www.polyhaven.com/license
  - アニメ系の髪・肌テクスチャは Poly Haven に無い (写実系が中心)。未確認。
- OpenGameArt: 一部に CC0 の髪テクスチャ / 髪アルファがある。ただしアニメ調の Blender 用トゥーン髪テクスチャは見つからなかった。個別ページで CC0 表記を確認する必要あり。
  - 出典: https://opengameart.org/content/hair-texture-0 , https://opengameart.org/content/hair-alphas-for-days-hair38png (CC0 表記は検索結果の説明文による。個別ページ未確認)
  - 出典: https://opengameart.org/content/toonlow-poly-dread-ponytail (CC0 とされる低ポリ髪 3D モデル。作者ページで要確認)
- 非 CC0 (要注意): Gumroad の無料アニメ髪テクスチャは「クレジット必須」「用途制限あり」。CGTrader の無料アニメ髪は再販禁止のロイヤリティフリー (CC0 ではない)。
  - 出典: https://23mink.gumroad.com/l/AnimeHairTex/FreeTexture2 , https://www.cgtrader.com/free-3d-models/character/man/anime-hair-style-20-female-character-hair
- Blender Studio Human Base Meshes: CC0 と公開されている (v1.4.1 / Blender 4.2 LTS 以降)。ただし今回の依頼は MMD アニメ調なので、ベースとしての適性は別途判断。
  - 出典: https://www.cgchannel.com/2023/06/download-blender-studios-free-human-base-meshes (2023 年記事, 17 メッシュ含む)

## 6. 未確認・今後の調査候補

- MMD 標準モーフ名の完全な一覧 (PMX Editor / MMD 公式 wiki で確認)
- toon01〜10 の画像内容、spa / sph のブレンド式
- Blender 5.x の Shader ノードでトゥーンを組むときの具体的なノード構成
- アニメ調の CC0 髪テクスチャ (OpenGameArt の CC0 フィルタで個別確認)
- Blender 5.x の Cycles / EEVEE における Toon 系のノード名
- 物理パラメータ (質量・減衰・反発) の日本語解説

## 出典 URL 一覧
- https://boggy-venom-2c5.notion.site/MMD-Warudo-335ef6b6bf728075be0af5d11a93eaad
- https://art.cleberg.net/post/taemojitsu/MMD-Toon-explanation-and-shader-download-821367388
- https://www.bilibili.com/read/cv28273801/
- https://answers.unrealengine.com/questions/191518/view.html
- https://noname0310.github.io/babylon-mmd/docs/reference/understanding-mmd-behaviour/introduction-to-pmx-and-pmd
- https://art.cleberg.net/post/amenrenet/MMD-PMX-Tutorial-Create-Basic-Physics-Easily-925673930
- https://github.com/powroupi/blender_mmd_tools/wiki/Documentation
- https://github.com/MMD-Blender/blender_mmd_tools
- https://extensions.blender.org/add-ons/mmd-tools/versions
- https://www.polyhaven.com/license
- https://opengameart.org/content/hair-texture-0
- https://opengameart.org/content/hair-alphas-for-days-hair38png
- https://opengameart.org/content/toonlow-poly-dread-ponytail
- https://23mink.gumroad.com/l/AnimeHairTex/FreeTexture2
- https://www.cgtrader.com/free-3d-models/character/man/anime-hair-style-20-female-character-hair
- https://www.cgchannel.com/2023/06/download-blender-studios-free-human-base-meshes
