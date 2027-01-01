# ===== このファイルの地図 =====
# 流れる髪のキャラが使う飾りの部品。strip (垂れる帯のリボン) の1つだけ。

# 流れのある飾り (cardigan_cat・rain_gothic・frill_twin で使う): なびく帯リボン。
"""座標は世界座標。Deco は chara_preset_deco.Deco。"""
# ===== 読み込みの準備 =====
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math

from mathutils import Vector

import chara_preset_deco as D


# ===== 垂れる帯 =====
# {
#   "責務": {"strip": "ひねりながら垂れる帯のリボンを1本作る"},
#   "処理": ["曲線に沿って幅のある面を張る", "先を斜めに切る"],
#   "引数": {"d": "Deco", "ctrl": "通る点", "width": "幅", "rgb": "色", "twist": "ひねり (ラジアン)"},
#   "戻り値": []
# }
def strip(d, ctrl, width, rgb, twist=1.6):
    # 通る点をなめらかにし、各点に左右2頂点を置く
    path = d.V.bez(ctrl, 10)
    verts = []
    for i, p in enumerate(path):
        t = i / (len(path) - 1)
        tan = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = tan.cross(Vector((0, 1, 0))).normalized()
        front = tan.cross(side).normalized()
        # 下へ行くほど少し幅を広げながら、ひねる。先端は片側をずらして斜めに切る
        a = math.sin(t * 4.0) * twist
        w = width * (0.8 + 0.3 * t) * 0.5
        s = side * math.cos(a) + front * math.sin(a)
        cut = tan * (width * 0.6) if i == len(path) - 1 else Vector()
        verts += [p - s * w + cut, p + s * w]
    # 隣り合う段を四角の面でつなぐ
    faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(path) - 1)]
    d.V.mesh_obj("flow_ribbon", verts, faces, d.mat(rgb), group=D.HEAD, arm=d.arm, line=0)
