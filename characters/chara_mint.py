# ===== このファイルの地図 =====
# 若草色の髪のキャラの定義。組み立ては chara_common.run が行う。
#   FRONT / BACK / TAILS (房の定義) -> style
#   decorate (青いリボンと交差ピン)
# 直接実行のときは先に M.install() で extra を有効にする。

# 水色ドレス用の別の子 (若草色の高い一本結び)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_mint.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_mint.py [-- --quick]"""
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
# 頬の横の房と、肩の外へ流れる細い毛
FRONT = [
    {"name": "cheek", "w": 0.028, "wave": (0.006, 1.1, 0.0), "wisps": 3,
     "pts": [(0.044, 0.066, 0.198), (0.090, 0.075, 0.140), (0.108, 0.060, 0.055), (0.106, 0.062, -0.010),
             (0.098, 0.068, -0.055), ("clear", 0.104, 0.060, -0.105)]},
    {"name": "flow", "w": 0.016, "wave": (0.018, 1.4, 1.5), "wisps": 2,
     "pts": [(0.085, 0.030, 0.150), (0.120, 0.030, 0.050), (0.135, 0.020, -0.040),
             ("clear", 0.160, 0.005, -0.100),
             ("clear", 0.195, -0.020, -0.180), ("clear", 0.235, -0.050, -0.240)]},
    {"name": "ear", "w": 0.040, "wave": (0.004, 1.0, 1.0), "wisps": 2,
     "pts": [(0.060, 0.030, 0.196), (0.110, 0.022, 0.120), (0.122, 0.010, 0.055), (0.118, 0.022, -0.010),
             ("clear", 0.108, 0.040, -0.075), ("clear", 0.116, 0.040, -0.130)]},
]
# ===== 後ろ髪の2層 =====
# 腰より下まで下ろした長い髪
BACK = [
    {"n": 11, "w": 0.060, "end": -0.56, "spread": 0.90, "depth": 0.000, "amp": 0.014, "cycles": 1.2},
    {"n": 15, "w": 0.044, "end": -0.66, "spread": 1.45, "depth": 0.014, "amp": 0.024, "cycles": 1.3,
     "wisps": True},
]
# ===== 小さな2本結い =====
# 耳の上で少しだけ取って結ぶ小さな 2 本結い (下ろした髪は残すので引き寄せない)
TAILS = {"tie": (96, 30), "pull": False, "n": 9, "w": 0.032, "coil": 0.003, "amp": 0.005, "twist": 1.2,
         "spine": [(0.108, -0.010, 0.160), (0.148, -0.018, 0.180), (0.185, -0.022, 0.142),
                   (0.196, -0.018, 0.062),
                   (0.214, -0.018, -0.022)],
         "radius": [(0, 0.005), (0.14, 0.012), (0.45, 0.023), (0.75, 0.018), (1.0, 0.006)]}


# ===== 髪型 =====
# {
#   "責務": {"style": "若草色の下ろした長い髪と小さな 2 本結いの定義を返す"},
#   "処理": ["前髪・背中の層・小さな束・横の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(-0.002), "nape": True,
            "extra": [lambda B: M.loose_back(B, BACK), lambda B: M.twin_tails(B, TAILS),
                      lambda B: M.F.front_locks(B, FRONT)]}


# ===== 髪飾り =====
# {
#   "責務": {"decorate": "結び目の青いリボンと前髪の脇の交差ピンを付ける (王冠は衣装の部品)"},
#   "処理": ["左右の結び目にリボンを置く", "左右に交差ピンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    # 左右の結び目にリボン、前髪の脇にピン
    for s in (1, -1):
        p, n = M.tie_spot(d.hair.B, TAILS["tie"], s, 0.022)
        d.bow(p, n, 0.052, (96, 112, 204), 2.2)
        d.cross_pin(s * 0.070, 0.112, (48, 44, 60), 0.012)


# ===== 直接実行 =====
if __name__ == "__main__":
    M.install()
    C.run("mint", style, decorate)
