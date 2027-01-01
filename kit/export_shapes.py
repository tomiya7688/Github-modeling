# 書き出す写しの表情キーに、行き先で分かる名前を付ける。割合の表は export_model.json。
#
# ===== このファイルの地図 =====
# name_keys: target_<番号> を元の名前に直す
# add_mixed: 元のキーを足し合わせて、表情と口の形のキーを作る
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


# {
#   "責務": {"name_keys": "番号だけの表情キーに元の名前を付ける"},
#   "処理": ["expressions.json の名前の順と番号を対応させる"],
#   "引数": {"face": "写した顔のオブジェクト"},
#   "戻り値": []
# }
def name_keys(face):
    with open(os.path.join(HERE, "expressions.json"), encoding="utf-8") as f:
        names = json.load(f)["targets"]
    blocks = face.data.shape_keys.key_blocks
    # 読み込んだ時点で名前がある素体は、そのままにする
    for i, name in enumerate(names):
        key = blocks.get("target_%d" % i)
        if key:
            key.name = name


# {
#   "責務": {"add_mixed": "元のキーを混ぜた新しいキーを作る"},
#   "処理": ["基準の形との差を割合で足す", "元に無いキーを使う形は作らない"],
#   "引数": {"face": "写した顔のオブジェクト", "table": "名前 → {元のキー名: 割合}"},
#   "戻り値": {"count": "作った数"}
# }
def add_mixed(face, table):
    blocks = face.data.shape_keys.key_blocks
    n = len(face.data.vertices)

    # {
    #   "責務": {"coords": "キーの頂点位置を配列にする"}, "処理": ["まとめて読む"],
    #   "引数": {"key": "表情キー"}, "戻り値": {"co": "(頂点数*3) の配列"}
    # }
    def coords(key):
        co = np.empty(n * 3, dtype=np.float32)
        key.data.foreach_get("co", co)
        return co

    basis = coords(face.data.shape_keys.reference_key)
    count = 0
    for name, mix in table.items():
        if name in blocks or any(k not in blocks for k in mix):
            continue
        co = basis.copy()
        for source, weight in mix.items():
            co += (coords(blocks[source]) - basis) * weight
        # 今の表情を混ぜずに作ってから、位置を書き込む
        key = face.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", co)
        # 作った直後は効いた状態になることがあるので、切っておく
        key.value = 0.0
        count += 1
    return count
