# 焦げ茶の髪に桃色の内側・桃紫の瞳・うさぎの髪飾りの子を組み立てる Blender スクリプト。
# ここは髪型の定義と飾りだけ。組み立ては chara_preset_run.py、服は templates/preset_lounge_cardigan.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_lounge_cardigan.py -- [--quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_preset_run as R
import chara_preset_hair as H
import chara_preset_deco as D
import maid_hair as MH


# {
#   "責務": {"bangs": "目の上で切りそろえた厚い前髪の定義を返す"},
#   "処理": ["額の横方向に毛先の高さがそろう房を並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の房の一覧"}
# }
def bangs():
    out = []
    for i in range(11):
        x = -0.066 + 0.132 * i / 10
        end = 0.082 - 0.006 * abs(x) / 0.066 + 0.002 * (i % 2)
        pts = [(x * 0.62, 0.166), (x * 0.88, 0.134), (x, 0.108), (x * 1.0, end)]
        out.append(("blunt%02d" % i, x * 0.3, pts, 0.022, 0.0042 + 0.0028 * (i % 2)))
    return out


# {
#   "責務": {"sides": "頬の横で切りそろえて胸へ下りる房の定義を返す"},
#   "処理": ["もみあげと横髪を指定する"],
#   "引数": {},
#   "戻り値": {"strands": "横の房の一覧"}
# }
def sides():
    return [MH.FRAME[0],
            {"name": "side", "w": 0.038, "th": 0.010, "prof": (0.7, 0.45, 2.6), "face": "head",
             "pts": [(0.066, 0.052, 0.190), (0.099, 0.056, 0.110), (0.108, 0.056, 0.030), (0.105, 0.056, -0.050),
                     (0.092, 0.060, -0.105)]}]


# {
#   "責務": {"style": "肩までの髪と低めの二つ結び、桃色の内側の房の定義を返す"},
#   "処理": ["地肌・前髪・横・短い幕・束を指定する", "内側の色の房を別に指定する"],
#   "引数": {},
#   "戻り値": {"style": "髪型の定義"}
# }
def style():
    tails = {"spine": [(0.092, -0.025, 0.150), (0.148, -0.040, 0.145), (0.176, -0.050, 0.070),
                       (0.176, -0.050, -0.010), (0.180, -0.045, -0.080)],
             "radius": [(0, 0.008), (0.2, 0.028), (0.6, 0.034), (1.0, 0.024)],
             "locks": H.tail_locks("tail", 9, 0.024, (30.0, -22.0, 40.0)), "points": 16, "gather": 0.6, "tip": 1.8}
    back = dict(MH.BACK, name="inback", n=11, half=0.086, end=-0.150, spread=0.45, amp=0.004, flick=0.2,
                ripple=0.3, ragged=0.4, w=(0.040, 0.050), thin=0.9)
    inner = [{"name": "instrand", "w": 0.026, "th": 0.006, "prof": (0.7, 0.45, 2.0), "gap": 0.010,
              "pts": [(0.082, 0.010, 0.120), (0.104, 0.022, 0.030), (0.108, 0.026, -0.060), (0.096, 0.030, -0.135)]}]
    return {"crown": MH.CROWN, "bangs": bangs(), "strands": sides(),
            "curtain": {"az": list(range(62, 299, 12)), "end": -0.105, "w": 0.050}, "bundles": [tails],
            "nape": -0.110, "accent": {"sheets": [back], "strands": inner}}


# {
#   "責務": {"deco": "うさぎの髪飾り、赤い小リボン、にんじんの髪留め、結び目の飾りを付ける"},
#   "処理": ["片側の結び目にうさぎ", "反対の前髪にリボンと髪留め"],
#   "引数": {"d": "飾りを作る Deco", "head": "頭の位置", "face": "顔"},
#   "戻り値": []
# }
def deco(d, head, face):
    D.charm(d, 68, 36, (250, 238, 242))
    D.ribbon(d, -44, 16, (150, 40, 62), 0.015, 0.0)
    D.clip(d, -42, 9, (236, 142, 70), -35, 0.030, 0.0048)
    D.tie(d, (0.140, -0.040, 0.146), (250, 196, 214), 0.020, head, 0.8)


if __name__ == "__main__":
    R.run("lounge_cardigan", style(), deco)
