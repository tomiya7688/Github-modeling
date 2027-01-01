# ===== このファイルの地図 =====
# 魔女のキャラの定義。組み立ては chara_common.run が行う。
#   FRONT / TAILS -> style / decorate (リボン)
# 直接実行のときは先に M.install() で extra を有効にする。

# 白魔女 (巻き毛の 2 本結い)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_witch.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_witch.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hair_marked as M
import chara_hairkit as K
import maid_hair as MH


# ===== 顔の横の房 =====
# 頬の横の短い巻き毛と、肩の外へ逃がす細い毛 (顔と胸の前には垂らさない)
FRONT = [
    {"name": "cheek", "w": 0.028, "wave": (0.004, 1.2, 0.0), "coil": (0.010, 1.0, 0.72), "wisps": 2,
     "pts": [(0.044, 0.066, 0.198), (0.088, 0.075, 0.140), (0.105, 0.064, 0.060), (0.101, 0.064, 0.004),
             (0.094, 0.072, -0.032), (0.106, 0.070, -0.058)]},
    {"name": "outer", "w": 0.017, "wave": (0.008, 1.5, 1.0), "coil": (0.013, 1.2, 0.70), "wisps": 1,
     "pts": [(0.085, 0.040, 0.160), (0.116, 0.038, 0.070), (0.124, 0.040, -0.010),
             ("clear", 0.150, 0.025, -0.065),
             ("clear", 0.176, 0.010, -0.115)]},
]
# ===== 2本結い =====
# 帽子のつばの下で結ぶ、ふわっと巻いた 2 本の束
TAILS = {"tie": (100, 22), "n": 13, "w": 0.042, "coil": 0.020, "amp": 0.016, "twist": 2.4,
         "spine": [(0.104, -0.018, 0.132), (0.148, -0.030, 0.128), (0.190, -0.040, 0.078),
                   (0.212, -0.045, -0.012),
                   (0.202, -0.040, -0.115), (0.236, -0.048, -0.235), (0.230, -0.048, -0.335)],
         "radius": [(0, 0.005), (0.10, 0.017), (0.40, 0.038), (0.75, 0.032), (1.0, 0.024)]}


# ===== 髪型 =====
# {
#   "責務": {"style": "巻いた 2 本結いと桃紫の長い後ろ髪の定義を返す"},
#   "処理": ["前髪・背中の幕・左右の結び髪・頬の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.0),
            "sheets": [K.back_sheet(-0.66, spread=1.1, amp=0.010)],
            "extra": [lambda B: M.twin_tails(B, TAILS), lambda B: M.F.front_locks(B, FRONT)]}


# ===== 髪飾り =====
# {
#   "責務": {"decorate": "左右の結び目に小さなリボンを付ける"},
#   "処理": ["結び目の位置にリボンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    for s in (1, -1):
        p, n = M.tie_spot(d.hair.B, TAILS["tie"], s, 0.026)
        d.bow(p, n, 0.045, (96, 78, 76), 1.4)


# ===== 直接実行 =====
if __name__ == "__main__":
    M.install()
    C.run("witch", style, decorate)
