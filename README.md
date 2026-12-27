# Modeling

Blender 用のモデリング素材です。動作確認は Blender 5.3.1 (Linux) だけで、Windows 版と GUI の画面操作は未確認です。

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
- PMX の書き出しは未対応です。
- `.glb` には輪郭線とトゥーンの影が入りません。
- 髪は、板状や直線的に見える角度が残っています。
- 旧版 (`legacy/`) には、ボーンと表情モーフがありません。

## 出どころ
`models/` と現行のキャラは、VRoid のサンプルモデル (モデル内の表記は CC0、公式ページでは未確認) を土台にしています。`legacy/mmd_base.py` と `legacy/girl_*.py` は新規に書いたものです。
