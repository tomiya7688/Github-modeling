# ===== このファイルの地図 =====
# 2本結いのキャラの定義。組み立ては chara_common.run が行う。
#   FRONT / TAILS -> style / decorate (リボンと石)
# 直接実行のときは先に M.install() で extra を有効にする。

# 背中リボン (茶色の横結い)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_ribbon.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_ribbon.py [-- --quick]"""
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
# 頬に沿って胸元で内へ巻く房
FRONT = [
    {"name": "frame", "w": 0.028, "wave": (0.006, 1.2, 0.0), "coil": (0.017, 1.1, 0.74), "wisps": 3,
     "pts": [(0.042, 0.066, 0.198), (0.087, 0.076, 0.140), (0.104, 0.063, 0.050), (0.104, 0.064, -0.020),
             ("clear", 0.106, 0.058, -0.085), ("clear", 0.122, 0.052, -0.140)]},
]
# ===== 2本結い =====
# 耳の上の高い位置で結ぶ 2 本の束: 根元は細く絞り、外へ出てから弧を描いて落ちる
TAILS = {"tie": (105, 42), "n": 15, "w": 0.048, "coil": 0.016, "amp": 0.010, "twist": 1.5,
         "spine": [(0.098, -0.028, 0.188), (0.134, -0.040, 0.212), (0.176, -0.055, 0.180),
                   (0.198, -0.062, 0.075),
                   (0.188, -0.058, -0.070), (0.208, -0.066, -0.220), (0.245, -0.064, -0.350),
                   (0.232, -0.055, -0.455)],
         "radius": [(0, 0.008), (0.08, 0.013), (0.28, 0.036), (0.55, 0.043), (0.80, 0.033), (1.0, 0.018)]}


# ===== 髪型 =====
# {
#   "責務": {"style": "左右の高い位置で結んだ茶色の 2 本結いの定義を返す"},
#   "処理": ["そろえた前髪・結び目へ引き寄せる流れと束・頬の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"bangs": K.blunt_bangs(0.068, 13, 0.0015),
            "extra": [lambda B: M.twin_tails(B, TAILS), lambda B: M.F.front_locks(B, FRONT)]}


# ===== 髪飾り =====
# {
#   "責務": {"decorate": "左右の結び目に黒いリボンと桃色の石を付ける"},
#   "処理": ["結び目ごとにリボンと石を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    for s in (1, -1):
        p, n = M.tie_spot(d.hair.B, TAILS["tie"], s, 0.044)
        # 結び目にリボンを置き、その手前に石を重ねる
        d.bow(p, n, 0.078, (58, 40, 46), 0.8)
        d.disc(p + n * 0.016, n, [0.012, 0.010, 0.009, 0.011, 0.014, 0.011, 0.009, 0.010], (246, 130, 168))


# ===== 直接実行 =====
if __name__ == "__main__":
    M.install()
    C.run("ribbon", style, decorate)
