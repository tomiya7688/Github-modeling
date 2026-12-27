# 白魔女 (巻き毛の 2 本結い)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_witch.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_witch.py [-- --quick]"""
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
#   "責務": {"style": "巻き毛の 2 本結いと桃紫の長い後ろ髪の定義を返す"},
#   "処理": ["前髪・横の房・巻いた束・背中の幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    tails = K.tail_bundle([(0.108, -0.012, 0.150), (0.170, -0.030, 0.140), (0.205, -0.030, 0.040),
                           (0.200, -0.035, -0.090), (0.235, -0.045, -0.230), (0.215, -0.045, -0.370)],
                          [(0, 0.006), (0.12, 0.028), (0.45, 0.046), (1.0, 0.030)], amp=0.020, cycles=3.0, count=14)
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.0), "bundles": [tails],
            "strands": [K.side_lock("frame", -0.20, wave=0.014, curl=0.02), K.side_lock("frame2", -0.10, x=0.112)],
            "sheets": [K.back_sheet(-0.66, spread=1.1, amp=0.010)]}



# {
#   "責務": {"decorate": "結び目の小さなリボンを付ける"},
#   "処理": ["左右の結び目にリボンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    for s in (1, -1):
        d.bow(d.hair.B.on_dome(s * 100, 26, 0.030), __import__("mathutils").Vector((s, 0.3, 0.1)), 0.045, (96, 78, 76), 1.4)


if __name__ == "__main__":
    C.run("witch", style, decorate)
