# ===== このファイルの地図 =====
# 金の長い髪のキャラの定義。組み立ては chara_common.run が行う。
#   SIDES / BACK -> style / decorate (青い花)
# 直接実行のときは先に M.install() で extra を有効にする。

# 制服 (金の編み込みロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_school_long.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_school_long.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_clump_hair as H
import chara_common as C
import chara_hair_marked as M
import chara_hairkit as K
import maid_hair as MH


# ===== 横の房 =====
# 胸の前へ S 字に流れる大きな束と、耳を覆う横の束
SIDES = [
    {"name": "frame", "w": 0.046, "wave": (0.016, 1.3, 0.4), "coil": (0.018, 0.9, 0.78),
     "pts": [(0.045, 0.066, 0.200), (0.092, 0.074, 0.140), (0.112, 0.060, 0.050), (0.114, 0.058, -0.030),
             ("clear", 0.104, 0.060, -0.110), ("clear", 0.102, 0.058, -0.200),
             ("clear", 0.116, 0.055, -0.300)]},
    {"name": "ear", "w": 0.064, "face": (0.45, 1.0, 0.05), "wave": (0.012, 1.2, 1.4),
     "coil": (0.018, 0.8, 0.8),
     "pts": [(0.028, 0.004, 0.203), (0.088, 0.010, 0.166), (0.108, 0.012, 0.085), (0.106, 0.016, 0.010),
             (0.110, 0.020, -0.075), ("clear", 0.142, 0.020, -0.170), ("clear", 0.156, 0.020, -0.260)]},
]
# 背中の髪: 内側の幅広い束で面を作り、外側の束を同じうねりで広げる
# ===== 後ろの束。手前に5束、その後ろに巻きのある6束 =====
BACK = [
    {"u": u, "end": end, "w": 0.100, "spread": 0.95, "depth": 0.000, "wave": (0.022, 1.25, u * 1.2)}
    for u, end in ((-0.82, -0.44), (-0.42, -0.55), (0.0, -0.58), (0.42, -0.54), (0.82, -0.45))
] + [
    {"u": u, "end": end, "w": w, "spread": spread, "depth": 0.020, "wave": (0.036, 1.35, 1.6 + u * 1.4),
     "coil": (0.024, 0.8, 0.80, way), "drift": u * 0.05, "wisp": wisp}
    for u, end, w, spread, way, wisp in (
        (-0.96, -0.42, 0.074, 1.6, -1, 0.0), (-0.66, -0.60, 0.076, 1.5, -1, 0.03),
        (-0.22, -0.66, 0.084, 1.1, -1, 0.0), (0.22, -0.63, 0.084, 1.1, 1, 0.0),
        (0.66, -0.57, 0.076, 1.5, 1, 0.0), (0.96, -0.43, 0.074, 1.6, 1, 0.03))
]


# ===== 髪型 =====
# {
#   "責務": {"style": "金の大きく波打つ長い髪と編み込みの定義を返す"},
#   "処理": ["前髪・左右の三つ編み・背中の大きな束・胸と耳の脇の束を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    # 編み込みが通る点 (方位角, 仰角, 浮かせ量)
    way = [(50, 42, 0.014), (74, 30, 0.020), (100, 20, 0.022), (128, 12, 0.022), (178, 10, 0.022)]
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.002), "braids": [("braid", way, 1.0)], "nape": True,
            "extra": [lambda B: H.back_clumps(B, BACK), lambda B: H.side_clumps(B, SIDES)]}


# ===== 髪飾り =====
# {
#   "責務": {"decorate": "左のこめかみに青い花の髪留めを付ける"},
#   "処理": ["花を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    p, n = d.spot(-0.066, 0.135, 0.014)
    d.flower(p, n, 0.020, (150, 160, 226), (236, 232, 250))


# ===== 直接実行 =====
if __name__ == "__main__":
    M.install()
    C.run("school_long", style, decorate)
