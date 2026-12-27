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

## 6. 追記 (続きの調査)

### 6-1. MMD の表情モーフ名・標準ボーン名
- 標準ボーンは「アニマサ式ミク」(MMD 同梱モデル) から髪・服などを除いた約 64 本とされる。個別の名前の完全な列挙は出典で取れず 未確認。
  - 出典: https://scrapbox.io/motoso/%E6%A8%99%E6%BA%96%E3%83%9C%E3%83%BC%E3%83%B3 (名前の列挙は無し。「標準ボーンの全設定」(まめピカ) を参照先として挙げている)
- 描画用リストに「首」「頭」「上半身2」「上半身」「左腕」「右足」が並ぶ。これは描画対象リストであり標準ボーン一覧そのものではない。
  - 出典: https://gist.github.com/tracebox55/8881942 (検索結果の抜粋のみ、未確認)
- センター・IK (右足ＩＫ など) が標準に含まれるかは 未確認。
- 一般的に使われる名前 (未確認。慣習としての記憶ベース): センター, 上半身, 上半身2, 首, 頭, 左肩, 左腕, 左ひじ, 左手首, 左足ＩＫ, 左足, 左ひざ, 左足首 (右も同様)
- 運用上の注意 (出典は同上): 名前は厳密に統一されていない。モーションを配布・流用する場合は標準・準標準ボーンのみを打つべき。
- モーフ名: 公式規格なし。日本語名の慣習のみ (出典: https://boggy-venom-2c5.notion.site/MMD-Warudo-335ef6b6bf728075be0af5d11a93eaad)。完全一覧は 未確認。

### 6-2. スフィアマップ・トゥーンの Blender ノード構成 (EEVEE 向け)
出典: https://github.com/TehMerow/Tutorials/wiki/Toon-Shading-with-Eevee
- 基本: Principled BSDF を外し、Diffuse BSDF → Shader to RGB に接続する。
- 方式 A: Shader to RGB → Color Ramp (Interpolation = Constant)、止め位置を手動で置く。
- 方式 B (作者推奨): Shader to RGB → Map Range (Interpolation = Stepped Linear, Steps = 2 で 3 段 / 1 で 2 段)。From Min / From Max で影の境界を調整。具体的な数値は 未確認。
- 影の色の合成: MixRGB (Multiply) で「影の Map Range」を Color2、色テクスチャを Color1 に入れ、Factor で影の暗さを調整。
- ハイライト: 別の Map Range で作り、MixRGB (Screen) で加算。出力は Material Output の Surface (または Emission)。
- 注意: 色テクスチャを Diffuse の Color に直接つなぐとグレースケール化され影に影響する。Color Ramp の止めは入力値が大きいと左に寄るので、間に Map Range を入れると調整しやすい。
- 影 (Is Shadow Ray など) の扱いは 未確認 (この記事には無い)。
- 球面マップ (spa / sph) の Blender での再現: 本文 2 節の提案のまま。ノードの実機検証は未実施。

### 6-3. 揺れ物の剛体・ジョイント設定値の目安
- 数値の目安は 未確認。見つかったのは以下のみ:
  - MMD の PMX 物理チュートリアルでは、ボーンから作ったジョイントの初期値は回転 ±10 度、移動制限なし、ばね 0。
    - 出典: https://art.cleberg.net/post/amenrenet/MMD-PMX-Tutorial-Create-Basic-Physics-Easily-925673930
  - babylon-mmd: 重力は (0, -98, 0) (= -9.8 × 10) が例。剛体の質量・減衰・反発・摩擦の具体値は記載なし。
    - 出典: https://noname0310.github.io/babylon-mmd/docs/reference/runtime/apply-physics-to-mmd-models
  - MMD は Bullet 2.75、babylon-mmd は 3.25 系。拘束の挙動が違うため、拘束が不安定なときは disableOffsetForConstraintFrame = true で 2.75 寄りの挙動にできる (ただし数値的に不安定になりやすい)。
    - 出典: 同上
- Blender 側の髪シミュレーション (Hair Dynamics) の剛性・減衰は曲げ剛性・曲げ減衰であり、MMD の移動・回転減衰と同じ意味ではない。
  - 出典: https://docs.blender.org/manual/ja/3.3/physics/particles/hair/dynamics.html (検索抜粋)

### 6-4. 板に見えないアニメ髪のメッシュ作成手法 (ヘアカード系)
- 基本: 髪束を平面の細いカード (分割した板) にし、髪テクスチャ (カラー) + 別のグレースケールのアルファで抜く。Blender では Alpha Clip または Hashed を使う。
  - 出典: https://80.lv/articles/tutorial-create-game-ready-hair-with-hair-cards-in-blender , https://sketchfab.com/blogs/community/tutorial-real-time-fur-hair
- テクスチャ作成: パーティクルヘアをパッチに生やし、正投影でレンダリングしてアルベドとアルファを作る。
  - 出典: 同上 (検索抜粋)
- カードの形: 細長い分割平面。カーブするカードは根元と先端を固定して UV の歪みを抑える。
  - 出典: https://sidney-eliot.github.io/3d-artists-handbook/mesh/hair
- カーブ / パーティクルはメッシュに変換 (Convert, または Hair Tool アドオン) してから扱う。
- 頭への追従: パーティクル修飾子をアーマチュア修飾子より下に置くと、スキニングに追従する。
- アニメらしさは形状より シェーディング (アルファマスク + カラーランプ) で作る傾向。ただしアニメ髪への適用は 未確認。
  - 出典: https://trungduyng.substack.com/p/tutorial-blender-anime-foliage-pipeline (森の例)
- 「板に見えない」工夫 (束の分割、根元の影、先端の細化) の具体的な手順は 未確認。

## 6-5. blender_mmd_tools ソースから抽出した日本語⇔英語対応 (3 回目の調査)
取得元: https://raw.githubusercontent.com/MMD-Blender/blender_mmd_tools/main/mmd_tools/translations.py , .../mmd_tools/core/bone.py , .../mmd_tools/core/morph.py , .../mmd_tools/core/model.py
注: translations.py の対応は「部分文字列の置換」であり、完全なボーン名の辞書ではない。抽出は WebFetch の要約経由 (原文の全行確認は未実施)。

| 日本語 | 英語 | 種別 | 出典ファイル |
|---|---|---|---|
| 全ての親 | ParentNode (model.py では Root) | ボーン | translations.py / model.py |
| 操作中心 | ControlNode | ボーン | translations.py |
| センター | Center | ボーン | translations.py |
| 上半身 | UpperBody | ボーン | translations.py |
| 下半身 | LowerBody | ボーン | translations.py |
| 首 | Neck | ボーン | translations.py |
| 頭 | Head | ボーン | translations.py |
| 顔 | Face | ボーン | translations.py |
| 両目 / 目 | Eyes / Eye | ボーン | translations.py |
| 腰 | Waist | ボーン | translations.py |
| 肩 | Shoulder | ボーン | translations.py |
| 鎖骨 | Clavicle | ボーン | translations.py |
| 腕 / うで | Arm | ボーン | translations.py |
| ひじ / 肘 | Elbow | ボーン | translations.py |
| 手首 | Wrist | ボーン | translations.py |
| 手 | Hand | ボーン | translations.py |
| 親指 / 人指 / 中指 / 薬指 / 小指 | Thumb / IndexFinger / MiddleFinger / RingFinger / LittleFinger | ボーン | translations.py |
| 足 | Leg | ボーン | translations.py |
| ひざ | Knee | ボーン | translations.py |
| 足首 | Ankle | ボーン | translations.py |
| つま | Toe | ボーン | translations.py |
| 左肩 / 左腕 / 左ひじ / 左手首 (右も同様) | (英訳なし。日本語名で照合) | ボーン | core/bone.py |
| 左腕捩 / 左手捩 / 左肩P / 左ダミー (右も同様) | (英訳なし) | 準標準ボーン | core/bone.py |
| 表情 | Facial | 表示枠 | model.py |
| 眉 / 舌 / 涙 / 泣き / 照れ / 怒 / 汗 など | Eyebrow / Tongue / Tears / Cry / Blush / Anger / Sweat など | モーフ関連の語 (断片) | translations.py |
| (カテゴリ) | MOUTH / EYEBROW / EYE | モーフ分類 | core/morph.py |

- 取れなかった項目 (未確認): 上半身2, 左足ＩＫ / 右足ＩＫ, 足ＩＫ, 左足, 左ひざ, 左足首, グルーブ, 足D、表情モーフの個別名 (まばたき, あ い う え お, 笑い, 怒り, ウィンク など)。
- 表情モーフの個別名は mmd_tools のソースには無く、ボーン名も英訳を持たない。標準名の完全一覧は引き続き 未確認。

## 6-6. 表情モーフの個別名 (4 回目の調査)

| 日本語 (MMD) | 英語 / 対応 | 出典 |
|---|---|---|
| まばたき | blink 系 (BLINK_L / BLINK_R が VRM 側の名前) | 検索抜粋: https://booth.pm/en/items/3696116 (「まばたき」「あ」〜「お」を表情選択に使う記述) / https://www.animaze.us/manual/vrmavatar/vrmanimations (VRM の BLINK_L, BLINK_R, A, E, I, O, U 等) |
| あ い う え お | A / I / U / E / O (VRM の母音表情) | 同上 (Booth / Animaze) |
| ウィンク / ウィンク右 | blink_L / blink_R 相当 (英訳は未確認) | 検索抜粋: https://docs.warudo.app/docs/tutorials/3d-primer (Warudo 文書の MMD モーフ名一覧) |
| 笑い / にこり / 怒り / 困る / 真面目 | JOY / ANGRY / SORROW 相当 (英訳は未確認。ARKit の直接対応は無し) | 検索抜粋: 同上 (Warudo)。VRM 側の名前は https://www.animaze.us/manual/vrmavatar/vrmanimations |
| 口角上げ | (英訳未確認) | 検索抜粋: 同上 (Warudo) |

- MMD と VRM / ARKit の完全な対応表は見つからず 未確認。VRM 標準表情は NEUTRAL, JOY, FUN, ANGRY, SORROW, SURPRISED, BLINK_L, BLINK_R, A, E, O, U, I (出典: Animaze マニュアル)。
- 対応ツール (ソース確認は未実施。README の要約のみ):
  - VRC ARKit BlendShape Generator (limit7412, MIT, Unity): MMD のシェイプキーから ARKit (PerfectSync) 用キーを非破壊生成。マッピング設定あり。 出典: https://booth.pm/en/items/7937591
  - MMD BlendShape 双方向翻訳器 (Unity, MIT): 日本語 / MMD 英語 / VRChat 名を相互変換。 出典: https://booth.pm/ja/items/8339916
  - Copy to MMD Visemes (ShyWolf42): 英語の母音キーを MMD の日本語名へ対応付け。 出典: https://github.com/ShyWolf42/Copy-to-MMD-Visemes
  - elijah-atkins/ARKitBlendshapeHelper: 名前は見えたが中身は未確認。 出典: https://github.com/elijah-atkins/ARKitBlendshapeHelper
- 注意: Warudo 文書 (https://boggy-venom-2c5.notion.site/MMD-Warudo-335ef6b6bf728075be0af5d11a93eaad) は取得時に本文が空で、上の名前は検索抜粋 (モーフ一覧の断片) に基づく。原文は未確認。
- カテゴリ (目 / 口 / 眉 / その他) の公的な分類表は 未確認。scrapbox の blend_shape 記事には無し (https://scrapbox.io/motoso/blend_shape)。

## 7. 未確認・今後の調査候補

- MMD 標準モーフ名・標準ボーン名の完全な一覧 (まめピカ「標準ボーンの全設定」、PMX Editor で確認)
- toon01〜10 の画像内容、spa / sph のブレンド式
- 影 (Is Shadow Ray) を使ったトゥーン分岐の Blender ノード構成
- 剛体の質量・減衰・反発・ジョイントばね値の目安 (MMD 向け解説の再検索が必要)
- アニメ調 CC0 髪テクスチャ (OpenGameArt の CC0 フィルタで個別確認)
- 物理パラメータの日本語解説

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
