# Modeling

Blender 用のモデリング素材です。動作確認は Blender 5.3.1 (Linux) だけで、Windows 版と GUI 操作は未確認です。

## 中身
| ファイル | 内容 |
|---|---|
| `modeling_kit.py` | 補助アドオン（左右対称、原点整理、名前一括変更、ポリゴンチェック、一括書き出し、ドット絵の立体化） |
| `mmd_base.py` | MMD 風の素体。体型の調整と着せ替え。アドオンとしても登録できる |
| `girl_*.py` | 素体を使った改造モデル5体 |
| `output/mmd/` | レンダリング画像、`.glb`、`.blend` |

作り直し: `blender -b --factory-startup --python girl_maid.py`
テスト: `blender -b --factory-startup --python-exit-code 1 --python test_mmd.py`（`test_kit.py` も同様）

## 現状の制限
ボーン、表情モーフ、PMX はありません。`.glb` には輪郭線とトゥーンの影が入りません。髪は板状に見える角度があり、手は単純な形です。

## 出どころ
コードは新規に書いたもので、外部の OSS コードやモデルは含みません。
