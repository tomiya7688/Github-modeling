# Blender 5.3 製アニメ調キャラの変換先別調査

調査日: 2026-12-25 (UTC)。インストールは一切していない。「未確認」は一次情報で確かめられなかった項目。

## 共通の前提
- Blender 5.3 は検索結果では確認できなかった(VRM アドオンの説明に "Blender 2.93 to 5.3" とあり、5.3 対応は示唆される)。
- 各ツールの対応版は、ツール側の表記に従う。表記がないものは「未確認」。

## 1. MMD (PMX)
| 項目 | 内容 |
|---|---|
| ツール | mmd_tools (MMD-Blender/blender_mmd_tools) |
| URL | https://github.com/MMD-Blender/blender_mmd_tools / https://extensions.blender.org/add-ons/mmd-tools/ |
| ライセンス | GPL-3.0 |
| 対応 Blender 版 | 公式表記 "Blender 4.2-5.2" (v4.x, latest)。5.3 は未確認。v2.x (3.6) はメンテ終了 |
| 最終更新 | 未確認(リリース欄が空で日付を取れず) |
| 入出力 | 取込: PMD/PMX, VMD, VPD。書出: PMX, VMD, VPD (PMD 書出は記載なし) |
| 必要なモデル側準備 | 公式の細かい要件は未確認。一般的には PMX 用のボーン名 (日本語名/英語名のマッピング)、材質・モーフの整理が必要(要確認) |
| ポリゴン上限 / テクスチャ | 未確認 |
| できないこと | 本調査範囲では未確認 |
| 変換手順 | FBX を Blender で読み込み → mmd_tools で PMX 書出。FBX のボーン向きに補正が必要な場合あり (Blender FBX マニュアル) |
| 利用規約 | GPL-3.0 のツール。MMD 側の配布規約は未確認 |

専用の「FBX→PMX 変換器」は検索では見つからなかった。mmd_tools が事実上の標準。

出典:
- https://github.com/MMD-Blender/blender_mmd_tools
- https://extensions.blender.org/add-ons/mmd-tools/
- https://docs.blender.org/manual/ja/5.0/addons/import_export/scene_fbx.html

## 2. VRChat
| 項目 | 内容 |
|---|---|
| ツール | VRM Add-on for Blender (saturday06) / Cats Blender Plugin (teamneoneko) |
| URL | https://github.com/saturday06/VRM-Addon-for-Blender / https://github.com/teamneoneko/Cats-Blender-Plugin/wiki/Version-Support |
| ライセンス | VRM: MIT / GPL-3.0 (デュアル)。Cats: 未確認 |
| 対応 Blender 版 | VRM: "Blender 2.93 to 5.3" (GitHub About)。Cats: "Cats for Blender 5.0 is fully supported"、5.0 未満は非対応 |
| 最終更新 | 未確認(リリース欄が空) |
| 必要なモデル側準備 | Cats: Humanoid 命名 (Armature/Mesh 名)、シェイプキー名。VRM 経由なら VRM の Humanoid ボーン構成。ポリゴン上限・テクスチャ上限は未確認(VRChat 公式の上限表が必要) |
| できないこと | VRChat SDK は VRM を直接読めない。Unity での取り込みが前提 (未確認: 最新 SDK の仕様) |

手順:
- 経路A (VRM 経由): VRM Add-on で VRM 0.x に書出 → Unity に UniVRM で取り込み → VRChat 向けに変換 (Booth の解説では PhysBone 変換まで自動化する有料アドオンあり)。
- 経路B (Cats 経由): Cats で整形 → FBX 書出 → Unity → VRChat SDK。
- 有料の "VRM Export Pro" (Booth) は Blender 5.0 対応を謳うが販売者の主張で、一次確認は未確認。

出典:
- https://github.com/saturday06/VRM-Addon-for-Blender
- https://github.com/teamneoneko/Cats-Blender-Plugin/wiki/Version-Support
- https://booth.pm/zh-cn/items/7909331 (販売者の説明)

## 3. Minecraft (Java / 統合版 / 映像用)
| 項目 | 内容 |
|---|---|
| 実用経路 | Blender → glTF 2.0 (.glb) → Blockbench (Java/Bedrock 向けモデル化) |
| Blender 側 | 公式 glTF 2.0 アドオン (File > Export > glTF 2.0)。ライセンス等は Blender 本体に準じる |
| Blockbench 側 | 公式 glTF インポータープラグインあり。アーマチュア非対応・メッシュ/テクスチャ/グループ/アニメのみ (plugin README)。Blockbench の書出は Java/Bedrock 専用形式もあるが、Blender から戻す場合は DAE または glTF を推奨 (公式 export guide) |
| Bedrock 向け | Mcblend (Blender アドオン)。Bedrock の .geo.json を扱う。ライセンス・対応 Blender 版は未確認 |
| Mine-imator | **未確認**。公式サイト (www.mine-imator.com) は今回のサンドボックスから名前解決できず、検索でも対応形式が取れなかった。公式マニュアルでの確認が必要 |
| 必要なモデル側準備 | 四角ボックス (1 ブロック単位) 基準のスケール、材質はシェーダーではなく単純なテクスチャ色。Blender の PBR 材質は glTF に変換される |
| ポリゴン上限 | 未確認 |
| できないこと | glTF は quad/n-gon を三角化 (Blender→Blockbench→Blender で三角化される報告あり)。Blockbench の glTF 取込ではアーマチュア不可 |

出典:
- https://www.blockbench.net/wiki/guides/export-formats
- https://www.blockbench.net/wiki/blockbench/formats
- https://cdn.jsdelivr.net/gh/JannisX11/blockbench-plugins@master/plugins/gltf_importer/about.md
- https://docs.blender.org/manual/en/4.1/addons/import_export/scene_gltf2.html
- https://mcblend.readthedocs.io/en/v9.4.0.1/ (Mcblend)

## 4. コイカツ (Koikatsu / Koikatsu Party)
| 項目 | 内容 |
|---|---|
| ツール | KK Blender Porter Pack (KKBP)。公式 wiki: https://kkbpwiki.github.io |
| URL | https://github.com/justpumpkinhead/KK-Blender-Porter-Pack / https://github.com/FlailingFog/KK-Blender-Porter-Pack |
| ライセンス | 未確認 |
| 対応 Blender 版 | wiki では Blender 4.2 LTS を案内。KKBP 8.0 beta の対応版は未確認。5.3 は未確認 |
| 最終更新 | 未確認 |
| 方向 | **コイカツ → Blender** のみ確認。Blender → コイカツ の取込経路は未確認 |
| 必要な準備 | BepInEx + KKBP_Exporter.DLL (plugins へ)、mmd_tools または CATS、KKBP Importer アドオン |
| 注意 | "Freeze current pose" はアーマチュアが動かなくなる場合あり。服の見た目はゲーム内物理前提の場合あり |
| KKManager | 検索で情報なし(未確認) |

結論: 今回の Blender 製キャラを**コイカツに入れる既知の公式経路は見つからなかった**。KKBP は逆方向。

出典:
- https://kkbpwiki.github.io
- https://kkbpwiki.github.io/faq
- https://github.com/justpumpkinhead/KK-Blender-Porter-Pack

## 5. 利用規約上の注意
- 各ツールの個別ライセンスは上記のとおり。ゲーム (VRChat, コイカツ, Minecraft) やアバター配布の規約は本調査では未確認。
- 他人の VRM/PMX/モデルの再配布は、作者と各プラットフォームの規約を確認すること。

## 未確認の一覧
- Blender 5.3 での mmd_tools / KKBP / Mcblend 動作
- Mine-imator のインポート形式 (公式サイト未到達)
- Cats のライセンス、KKBP のライセンス、Mcblend の対応版
- 各ツールの最終更新日 (リリース欄が空だった)
- VRChat/MMD/Minecraft のポリゴン上限・テクスチャ上限
- Blender → コイカツ の取込経路
- KKManager の役割

## 推奨する次の確認
1. 手元の Blender 5.3 で mmd_tools と VRM Add-on のインストール可否を確認 (ユーザー判断で実施)。
2. Mine-imator の公式マニュアルを直接確認 (サンドボックスでは www.mine-imator.com が未解決)。
3. VRChat SDK の最新 Avatar 要件 (ポリゴン・ボーン数) を公式で確認。
