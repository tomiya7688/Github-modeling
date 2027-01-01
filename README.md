# Modeling

Blender 用のモデリング素材です。動作確認は Blender 5.3.1 (Linux) だけで、Windows 版と GUI の画面操作は未確認です。

## 着せ替えアプリの起動
Windows は `start.bat`、Linux / macOS は `./start.sh` を実行します。モデルを指定する場合は `start.bat models\maid_face1.blend` のようにします。
Blender の場所が違う場合は、環境変数 `BLENDER` に blender.exe の場所を設定します。起動後、3D ビュー右側の「着せ替え」パネルで操作します。

## フォルダ
| 場所 | 内容 |
|---|---|
| `models/` | 完成モデル (ベースモデルとキャラ)。詳細は `models/README.md` |
| `characters/` | `base_model.py` (着衣のベースモデル)、`vr_maid.py`・`chara_*.py` (VRoid 素体を改造したキャラ) |
| `kit/` | 体型と身長の調整 (`vr_body.py`)、ポーズ、着せ替えパネル (`dressup_ui.py`) |
| `outfits/` | 衣装の仕組みと服のテンプレート (`outfits/templates/`) |
| `hair/` | 髪型 |
| `tests/`, `tools/` | テストと検査の道具 |
| `docs/` | 手順書。調査メモは `docs/research/` |
| `legacy/` | 使っていない旧版 (自作素体、`girl_*`、`hq_*`、補助アドオンなど) と、その出力 |

テスト: `blender -b --factory-startup --python-exit-code 1 --python legacy/test_kit.py` (`legacy/test_mmd.py` も同様)

## 現状
- `models/` の VRoid 系モデルには、ボーンと表情モーフがあります。
- FBX (Unity / VRChat 向け) は、着せ替えパネルの「書き出し」か `blender -b model.blend --python kit/export_model.py -- 出力.fbx` で作れます。画像は1枚、材質は不透明と透過の2つにまとまります。表情キーには A/I/U/E/O、Blink、Joy などと、VRChat の口の形 (vrc.v_*) の名前が付きます (割合と画像の大きさは `kit/export_model.json`)。トゥーンの影と輪郭線は入らないので、行き先のシェーダーで付けます。網やひし形模様の柄は地の色になります。Unity での読み込みは未確認です。
- VRM と PMX の書き出しは未対応です。
- `.glb` には輪郭線とトゥーンの影が入りません。
- 髪は、板状や直線的に見える角度が残っています。
- 旧版 (`legacy/`) には、ボーンと表情モーフがありません。

## 出どころ
`models/` と現行のキャラは、VRoid のサンプルモデル (CC0) を土台にしています。`legacy/mmd_base.py` と `legacy/girl_*.py` は新規に書いたものです。
