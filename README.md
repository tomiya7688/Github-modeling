# Modeling

Blender 用のモデリング素材です。動作確認は Blender 5.3.1 (Linux) だけで、Windows 版と GUI の画面操作は未確認です。

## 中身
| ファイル | 内容 |
|---|---|
| `models/` | 完成モデル (ベースモデルとキャラ)。詳細は `models/README.md` |
| `base_model.py` | 着衣のベースモデルを作る |
| `vr_maid.py`, `chara_*.py` | VRoid 素体を改造したキャラ |
| `vr_body.py` | 体型と身長の調整 |
| `dressup_ui.py` | 着せ替え・髪型・体型のパネル |
| `outfits.py`, `outfit_templates.py`, `templates/` | 衣装と服のテンプレート |
| `modeling_kit.py` | 補助アドオン |
| `mmd_base.py`, `girl_*.py` | 旧版の自作素体と改造モデル |

テスト: `blender -b --factory-startup --python-exit-code 1 --python test_kit.py` (`test_mmd.py` も同様)

## 現状
- `models/` の VRoid 系モデルには、ボーンと表情モーフがあります。
- PMX の書き出しは未対応です。
- `.glb` には輪郭線とトゥーンの影が入りません。
- 髪は、板状や直線的に見える角度が残っています。
- 旧版 (`mmd_base.py`, `girl_*.py`) には、ボーンと表情モーフがありません。

## 出どころ
`models/` と現行のキャラは、VRoid のサンプルモデル (モデル内の表記は CC0、公式ページでは未確認) を土台にしています。`mmd_base.py` と `girl_*.py` は新規に書いたものです。
