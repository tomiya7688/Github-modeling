# 水色の長いツインテール (毛先は巻き)、黒いリボン、青い目の子を組み立てる Blender スクリプト。
# ここは髪型の定義と飾りだけ。組み立ては chara_preset_run.py、房の部品は chara_flow_hair.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_frill_twin.py -- [--quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_flow_deco as FD
import chara_flow_hair as F
import chara_preset_deco as D
import chara_preset_run as R
import maid_hair as MH

# 結び目の位置 (正面画像の左側)
TIE = (0.103, -0.014, 0.172)
BLACK = (44, 46, 62)


# {
#   "責務": {"bangs": "束の間が透ける軽い前髪の定義を返す"},
#   "処理": ["束ごとの通る点を並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の房の一覧"}
# }
def bangs():
    return [
        ("b_mid", 0.008, [(0.010, 0.162), (0.004, 0.120), (-0.003, 0.084), (-0.004, 0.056)], 0.020, 0.0080),
        ("b_mid2", -0.012, [(-0.018, 0.160), (-0.024, 0.122), (-0.021, 0.094), (-0.015, 0.074)], 0.022, 0.0050),
        ("b_r1", 0.020, [(0.028, 0.162), (0.030, 0.124), (0.026, 0.094), (0.018, 0.071)], 0.024, 0.0055),
        ("b_r2", 0.032, [(0.050, 0.158), (0.056, 0.121), (0.053, 0.095), (0.044, 0.076)], 0.028, 0.0040),
        ("b_r3", 0.044, [(0.069, 0.150), (0.081, 0.108), (0.079, 0.072), (0.068, 0.040)], 0.022, 0.0065),
        ("b_l1", -0.024, [(-0.040, 0.160), (-0.046, 0.122), (-0.043, 0.095), (-0.035, 0.073)], 0.026, 0.0045),
        ("b_l2", -0.040, [(-0.062, 0.154), (-0.070, 0.117), (-0.067, 0.092), (-0.058, 0.074)], 0.026, 0.0035),
        ("b_l3", -0.048, [(-0.073, 0.146), (-0.083, 0.104), (-0.081, 0.068), (-0.071, 0.034)], 0.020, 0.0065),
        ("b_u1", 0.000, [(0.004, 0.162), (0.012, 0.128), (0.012, 0.102), (0.008, 0.082)], 0.026, 0.0015),
        ("b_u2", 0.040, [(0.052, 0.150), (0.067, 0.116), (0.066, 0.092), (0.058, 0.072)], 0.026, 0.0012),
    ]


# {
#   "責務": {"front_items": "顔の横から胸へ巻きながら垂れる房の定義を返す"},
#   "処理": ["毛先の巻いた横髪を並べる"],
#   "引数": {},
#   "戻り値": {"items": "front_locks の定義の一覧"}
# }
def front_items():
    return [
        {"name": "temple", "w": 0.030, "wave": (0.008, 1.4, 0.4), "coil": (0.015, 1.2, 0.68), "wisps": 3,
         "pts": [(0.040, 0.064, 0.202), (0.089, 0.074, 0.128), (0.102, 0.064, 0.045), (0.096, 0.066, -0.030),
                 ("clear", 0.084, 0.068, -0.095), ("clear", 0.090, 0.068, -0.165)]},
        {"name": "chest", "w": 0.022, "wave": (0.012, 1.5, 2.6), "coil": (0.019, 1.3, 0.66),
         "pts": [(0.060, 0.050, 0.198), (0.105, 0.052, 0.110), (0.114, 0.052, 0.015), ("clear", 0.110, 0.055, -0.070),
                 ("clear", 0.122, 0.055, -0.140), ("clear", 0.108, 0.055, -0.215)]},
    ]


# {
#   "責務": {"tails": "左右の長いツインテールを作る"},
#   "処理": ["結び目から外へ流れて下りる束を左右に作る"],
#   "引数": {"B": "髪の組み立て役"},
#   "戻り値": []
# }
def tails(B):
    spec = {"spine": [TIE, (0.165, -0.028, 0.170), (0.215, -0.040, 0.085), (0.225, -0.045, -0.060),
                      (0.250, -0.055, -0.210), (0.300, -0.050, -0.350), (0.285, -0.045, -0.480),
                      (0.320, -0.030, -0.600)],
            "radius": [(0, 0.008), (0.10, 0.028), (0.35, 0.044), (0.62, 0.060), (0.85, 0.058), (1.0, 0.048)],
            "n": 21, "w": 0.036, "coil": 0.026, "amp": 0.020, "twist": 2.2}
    for s, sk in ((1, "r"), (-1, "l")):
        F.tail(B, spec, s, "tail_" + sk)


# {
#   "責務": {"nape": "後頭部から結び目へ集まる房を作る"},
#   "処理": ["生え際から左右の結び目へ引き上げる房を足す", "生え際の下へ短い後れ毛を足す"],
#   "引数": {"B": "髪の組み立て役"},
#   "戻り値": []
# }
def nape(B):
    import hair_style as HS
    for i, az in enumerate(range(96, 265, 8)):
        s = 1 if az < 180 else -1
        end = B.P(s * TIE[0], TIE[1], TIE[2])
        low = B.on_dome(az, -30, 0.004)
        pts = [low, B.on_dome(az, -4, 0.008), B.on_dome(az + (110 - az if s > 0 else 250 - az) * 0.5, 22, 0.010), end]
        B.A.add("nape%02d" % i, F.resample(B, pts, 18), 0.030, 0.007, B.radial, HS.prof(0.35, 0.45, 2.0), 2,
                cup=0.3)
        # 生え際の短い後れ毛 (殻の切り口を直線に見せない)
        tip = low + (B.on_dome(az, -30, 0.002) - B.on_dome(az, -12, 0.002)) * (0.8 + 0.5 * (i % 3))
        B.A.add("nape_tip%02d" % i, F.resample(B, [B.on_dome(az, -10, 0.004), low, tip], 12), 0.020, 0.004,
                B.radial, HS.prof(0.6, 0.3, 1.5), 2, cup=0.3)


# {
#   "責務": {"style": "ツインテールの定義を返す"},
#   "処理": ["地肌・前髪・横・うなじ・束を指定する"],
#   "引数": {},
#   "戻り値": {"style": "髪型の定義"}
# }
def style():
    return {"crown": MH.CROWN, "extra": [
        F.crown_strands, lambda B: F.bangs(B, bangs()), lambda B: F.front_locks(B, front_items()), nape, tails]}


# {
#   "責務": {"tie_ribbon": "片側の結び目の黒いリボンと長い垂れを作る"},
#   "処理": ["蝶結びを置く", "帯を3本流す"],
#   "引数": {"d": "Deco", "head": "頭の位置", "s": "左右の符号"},
#   "戻り値": []
# }
def tie_ribbon(d, head, s):
    from mathutils import Vector
    p = head + Vector((s * (TIE[0] + 0.022), TIE[1] + 0.030, TIE[2] + 0.010))
    d.V.bow("tie_bow", p, Vector((s * 0.5, 0.85, 0.15)).normalized(), 0.052, d.mat(BLACK), tail=1.2,
            roll=-s * 0.5, group=D.HEAD, arm=d.arm)
    D.ball(d, "hairtie", p - Vector((s * 0.014, 0.020, 0.004)), 0.017, BLACK)
    for dx, dy, length in ((0.050, 0.020, 0.30), (0.095, -0.020, 0.22), (-0.004, 0.028, 0.20)):
        FD.strip(d, [p, p + Vector((s * dx * 0.7, dy, -0.05)), p + Vector((s * dx, dy + 0.012, -length * 0.55)),
                     p + Vector((s * dx * 0.7, dy + 0.030, -length * 0.8)),
                     p + Vector((s * dx * 1.3, dy, -length))], 0.013, BLACK)


# {
#   "責務": {"deco": "アホ毛と結び目の黒いリボンを付ける"},
#   "処理": ["アホ毛を作る", "左右のリボンを作る"],
#   "引数": {"d": "飾りを作る Deco", "head": "頭の位置", "face": "顔"},
#   "戻り値": []
# }
def deco(d, head, face):
    D.ahoge(d, (188, 214, 244))
    for s in (1, -1):
        tie_ribbon(d, head, s)


if __name__ == "__main__":
    R.run("frill_twin", style(), deco)
