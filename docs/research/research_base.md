# 素体・土台候補の調査（VRChat向けアニメ調女性キャラ）

調査日: 2026-12-25（UTC）。ダウンロード・インストールは一切していない。Web検索と公式ページの取得（一部は403で未取得）のみ。

## 前提
- 条件: 改造可能、ライセンス明確（CC0 最優先、次に改変・再配布条件が明示されたもの）。
- 環境: 画面なしの Blender 5.3 のみ。アカウントログイン不可。
- 「未確認」は検索結果や要約からの推測を含む。実ファイルでの確認はしていない。

## 上位3件

### 1. VRoid Studio 同梱の CC0 ベースモデル（OpenGameArt）【有望だが要確認】
- URL: https://opengameart.org/content/vroid-studio-cc0-models （ページ本体は403で未取得。検索結果の要約のみ）
- ライセンス: ページ上は「VRoid が CC0 で公開」と記載（検索要約）。ただし下記の矛盾あり。
- 形式: VRM 0.x（glTF 2.0 ベース）。base_female.zip（約13.1MB）、base_male.zip（約14.8MB）。VRoid Studio 0.14.0 から書き出し（要約）。
- 品質の根拠: 公式の基礎モデルとして作られたもの。ただし VRChat 向けに最適化されていない。アップロード者は最適化設定なしで書き出し、ゲーム用途ではテクスチャ統合の再書き出しを勧めている（要約）。
- **矛盾**: VRoid 公式ガイドライン（https://vroid.com/en/studio/guidelines 取得済み）は「pixiv が提供する基礎モデルを含む全コンテンツは CC0 ではない」と明記。pixiv が権利を保持し広く利用を許可する扱い。OpenGameArt の CC0 表示は alpha 期のファイルに限る可能性がある。
- 直接ダウンロードURL: 未確認（ページの zip リンクは未取得）。
- 判定: 公式ガイドラインと食い違うため、ZIP 内の VRM メタ情報（license 項目）と配布元の記述を実物で確認するまで CC0 とは扱わない。

### 2. MPFB 2（MakeHuman Plugin For Blender）【Blender 内で完結、ただしアニメ素体ではない】
- URL: https://extensions.blender.org/add-ons/mpfb/ （検索要約。ページ本体は403で未取得）、ソース: https://github.com/makehumancommunity/mpfb2
- ライセンス: アドオンのコードは GPL v3 以降（検索要約）。同梱アセット（ベースメッシュ、服、髪）は CC0 1.0 と記載（MakeHuman のライセンス説明、Superhive の製品ページ要約）。MakeHuman で作った出力も CC0 と記載あり。
- 形式: Blender アドオン。Blender 上で人体メッシュを生成し、FBX/ブレンド経由で改造可能。画面なしでもスクリプト実行は可能と思われる（未確認）。
- 品質の根拠: 写実的な人体生成器。アニメ調の顔・体型は含まれない（検索では確認できず）。アニメ化には大量の造形作業が必要。
- 直接ダウンロードURL: 未確認（拡張の配布は Blender 内の拡張機能経由が基本と思われる）。
- 判定: ライセンスは最も明快な部類。ただし見た目は土台として遠い。

### 3. VRoid Studio 本体（出力データの利用条件）【ツールとして】
- URL: https://vroid.com/en/studio/guidelines （取得済み）
- ライセンス要点（ガイドライン）: 作成者本人が作ったテクスチャと髪メッシュは作者に帰属。出力したモデルは、特別な条項がなければ商用利用・販売可。有償ライブ配信での利用も例示。自作の生成・出力ツールを作って VRoid のメッシュやテクスチャから出力する場合は別途 pixiv のライセンスが必要（個人用のみなら不要）。
- 形式: VRM。アニメ調のプリセット素体はあるが、基礎モデルの扱いは上記の矛盾に注意。
- コマンドライン: ガイドラインに記載なし（未確認）。VRoid Studio は GUI アプリで、この画面なし環境では実行できない。リバースエンジニアリングは禁止。ツール外の創作以外の利用も禁止（例外あり）。
- 判定: 生成元として使うなら出力データは比較的緩い。ただし自動化パイプラインで VRoid データを扱う場合は規約の再確認が必要。

## 参考（上位3件に入らなかったもの）
- CGTrader / TurboSquid / Booth の有償アニメ基礎メッシュ: 多くは非CC0。一部は VRChat 公開アバターへのアップロードを禁止（Booth の例、要約）。
- ToxSam/open-source-avatars（GitHub）: アバターのメタデータ集。素体本体ではない。レジストリ自体は CC0、各コレクションのライセンスは projects.json で個別確認（要約）。

## 未確認・注意
- OpenGameArt、VRoid Hub、Blender Extensions、MakeHuman のライセンスページは 403 または検索要約のみで、本文は未確認。
- VRoid 公式の基礎モデルの扱い（CC0 でない）と OpenGameArt の CC0 表示の矛盾は未解決。
- VRChat 公開アバターとしての規約適合性は未確認。
- アニメ調の CC0/MIT の素体は、今回の検索では見つからなかった。

## 出典
- VRoid Studio Guidelines: https://vroid.com/en/studio/guidelines
- OpenGameArt VRoid Studio CC0 models: https://opengameart.org/content/vroid-studio-cc0-models
- Blender Extensions MPFB: https://extensions.blender.org/add-ons/mpfb/
- MPFB2 リポジトリ: https://github.com/makehumancommunity/mpfb2
- MakeHuman ライセンス: https://static.makehumancommunity.org/about/license.html
- ToxSam open-source-avatars: https://github.com/toxsam/open-source-avatars
