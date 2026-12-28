# 制服 (金の編み込みロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_school_long.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_school_long.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hair_marked as M
import chara_hairkit as K
import maid_hair as MH


# 胸の前へ S 字に流れる房と、耳の脇の房
FRONT = [
    {"name": "frame", "w": 0.032, "wave": (0.016, 1.6, 0.4), "coil": (0.018, 1.0, 0.76), "wisps": 3,
     "pts": [(0.045, 0.066, 0.198), (0.090, 0.076, 0.140), (0.108, 0.062, 0.050), (0.112, 0.060, -0.030),
             ("clear", 0.104, 0.060, -0.110), ("clear", 0.104, 0.058, -0.190), ("clear", 0.118, 0.055, -0.265)]},
    {"name": "ear", "w": 0.040, "wave": (0.004, 1.0, 1.0), "wisps": 2,
     "pts": [(0.060, 0.030, 0.196), (0.110, 0.022, 0.120), (0.122, 0.010, 0.055), (0.118, 0.022, -0.010),
             ("clear", 0.108, 0.040, -0.075), ("clear", 0.116, 0.040, -0.130)]},
]
# 背中の髪: 内側で厚みを作り、外側を大きく波打たせて広げる
BACK = [
    {"n": 11, "w": 0.072, "end": -0.54, "spread": 1.10, "depth": 0.000, "amp": 0.028, "cycles": 1.5},
    {"n": 15, "w": 0.057, "end": -0.64, "spread": 1.80, "depth": 0.016, "amp": 0.046, "cycles": 1.7,
     "coil": 0.022, "wisps": True},
    # 肩の後ろで横へふくらむ外側の層
    {"n": 8, "w": 0.050, "end": -0.44, "spread": 2.20, "depth": 0.030, "amp": 0.036, "cycles": 1.4, "coil": 0.024},
]


# {
#   "責務": {"style": "金の大きく波打つ長い髪と編み込みの定義を返す"},
#   "処理": ["前髪・左右の三つ編み・背中の層・胸と耳の脇の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    way = [(50, 42, 0.014), (74, 30, 0.020), (100, 20, 0.022), (128, 12, 0.022), (178, 10, 0.022)]
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.002), "braids": [("braid", way, 1.0)], "nape": True,
            "extra": [lambda B: M.loose_back(B, BACK), lambda B: M.F.front_locks(B, FRONT)]}


# {
#   "責務": {"decorate": "左のこめかみに青い花の髪留めを付ける"},
#   "処理": ["花を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    p, n = d.spot(-0.066, 0.135, 0.014)
    d.flower(p, n, 0.020, (150, 160, 226), (236, 232, 250))


if __name__ == "__main__":
    M.install()
    C.run("school_long", style, decorate)
