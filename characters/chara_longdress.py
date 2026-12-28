# 付け襟ドレス (黒茶の乱れ髪ロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_longdress.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_longdress.py [-- --quick]"""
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


# 目の上で止め、目の外側だけ少し長くした前髪 (名前, 根元 x, [(x, z)...], 幅, 浮き)
BANGS = [
    ("b_mid", 0.004, [(0.002, 0.150), (-0.002, 0.110), (-0.008, 0.076)], 0.016, 0.006),
    ("b_r1", 0.014, [(0.026, 0.150), (0.028, 0.115), (0.017, 0.086)], 0.022, 0.004),
    ("b_r2", 0.030, [(0.050, 0.148), (0.057, 0.115), (0.048, 0.088)], 0.022, 0.003),
    ("b_r3", 0.046, [(0.072, 0.142), (0.084, 0.100), (0.081, 0.058)], 0.020, 0.004),
    ("b_l1", -0.010, [(-0.022, 0.150), (-0.031, 0.115), (-0.022, 0.085)], 0.022, 0.004),
    ("b_l2", -0.028, [(-0.047, 0.148), (-0.056, 0.116), (-0.049, 0.088)], 0.022, 0.003),
    ("b_l3", -0.046, [(-0.072, 0.142), (-0.084, 0.100), (-0.081, 0.058)], 0.020, 0.004),
]
# 顔の横は輪郭の外を通し、胸の上で止める
FRONT = [
    {"name": "frame", "w": 0.026, "wave": (0.008, 1.3, 0.0), "wisps": 2,
     "pts": [(0.046, 0.062, 0.198), (0.093, 0.070, 0.140), (0.112, 0.052, 0.060), (0.112, 0.050, -0.010),
             (0.108, 0.056, -0.060), ("clear", 0.122, 0.048, -0.130)]},
    {"name": "ear", "w": 0.040, "wave": (0.004, 1.0, 1.0), "wisps": 2,
     "pts": [(0.060, 0.030, 0.196), (0.110, 0.022, 0.120), (0.122, 0.010, 0.055), (0.118, 0.022, -0.010),
             ("clear", 0.108, 0.040, -0.075), ("clear", 0.116, 0.040, -0.130)]},
]
# 背中の髪: 腰の前へ回り込まないように広がりを抑える
BACK = [
    {"n": 11, "w": 0.060, "end": -0.58, "spread": 0.55, "depth": 0.000, "amp": 0.018, "cycles": 1.4},
    {"n": 15, "w": 0.044, "end": -0.70, "spread": 0.80, "depth": 0.014, "amp": 0.028, "cycles": 1.6,
     "wisps": True},
]


# {
#   "責務": {"style": "黒茶のゆるくうねる長い髪の定義を返す"},
#   "処理": ["目にかからない前髪・背中の層・顔の横の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "nape": True,
            "extra": [lambda B: M.F.bangs(B, BANGS), lambda B: M.loose_back(B, BACK),
                      lambda B: M.F.front_locks(B, FRONT)]}


# {
#   "責務": {"decorate": "右のこめかみの後ろに赤い細リボンを付ける"},
#   "処理": ["目にかからない横の位置にリボンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    p, n = M.tie_spot(d.hair.B, (68, 32), -1, 0.020)
    d.bow(p, n, 0.042, (170, 48, 66), 0.9)


if __name__ == "__main__":
    M.install()
    C.run("longdress", style, decorate)
