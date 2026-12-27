# 背中リボン (茶色の横結い)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_ribbon.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_ribbon.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hairkit as K
import maid_hair as MH


# {
#   "責務": {"style": "右の高い位置で結んだ茶色の長い髪の定義を返す"},
#   "処理": ["そろえた前髪・巻いた横の房・片側の束・短い背中の幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    tail = K.tail_bundle([(0.095, -0.040, 0.190), (0.165, -0.085, 0.215), (0.235, -0.095, 0.120),
                          (0.250, -0.090, -0.060), (0.235, -0.095, -0.270), (0.285, -0.100, -0.470),
                          (0.260, -0.100, -0.640)],
                         [(0, 0.008), (0.14, 0.034), (0.5, 0.056), (1.0, 0.030)], mirror=False, amp=0.018, count=18)
    return {"crown": MH.CROWN, "bangs": K.blunt_bangs(0.068, 13, 0.0015), "bundles": [tail],
            "strands": [K.side_lock("frame", -0.24, wave=0.006, curl=0.03), K.side_lock("side", -0.08, x=0.108)],
            "sheets": [K.back_sheet(-0.30, spread=0.5, amp=0.016)]}



# {
#   "責務": {"decorate": "結び目に黒いリボンと桃色の石を付ける"},
#   "処理": ["リボンと石を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    from mathutils import Vector
    p = d.hair.B.on_dome(78, 42, 0.040)
    n = Vector((0.55, 0.8, 0.25))
    d.bow(p, n, 0.075, (58, 40, 46), 0.8)
    d.disc(p + n.normalized() * 0.016, n, [0.013, 0.011, 0.010, 0.012, 0.016, 0.012, 0.010, 0.011] , (246, 130, 168))


if __name__ == "__main__":
    C.run("ribbon", style, decorate)
