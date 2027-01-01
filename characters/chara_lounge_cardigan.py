# ===== このファイルの地図 =====
# 部屋着カーディガンのキャラの定義。組み立ては chara_preset_run が行う。
#   style (bangs, sides, tails -> tail_locks, back_hair) / deco (髪飾り)

# 焦げ茶の髪に桃色の内側・桃紫の瞳・うさぎの髪飾りの子を組み立てる Blender スクリプト。
# ここは髪型の定義と飾りだけ。組み立ては chara_preset_run.py、服は templates/preset_lounge_cardigan.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_lounge_cardigan.py -- [--quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_preset_run as R
import chara_preset_deco as D
import maid_hair as MH


# ===== 前髪 =====
# {
#   "責務": {"bangs": "目の上で切りそろえた厚い前髪の定義を返す"},
#   "処理": ["額の横方向に毛先の高さがそろう房を並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の房の一覧"}
# }
def bangs():
    out = []
    # 左右に11本を等間隔に並べ、端ほど少し下げる
    for i in range(11):
        x = -0.066 + 0.132 * i / 10
        end = 0.082 - 0.006 * abs(x) / 0.066 + 0.002 * (i % 2)
        pts = [(x * 0.62, 0.166), (x * 0.88, 0.134), (x, 0.108), (x * 1.0, end)]
        out.append(("blunt%02d" % i, x * 0.3, pts, 0.022, 0.0042 + 0.0028 * (i % 2)))
    return out


# ===== 横髪 =====
# {
#   "責務": {"sides": "頬の横を通り、毛先があごの高さでゆるく内へ向く横髪の定義を返す"},
#   "処理": ["首元を横切らないもみあげと横髪を指定する"],
#   "引数": {},
#   "戻り値": {"strands": "横の房の一覧"}
# }
def sides():
    # 共通の横の房の通り道だけを差し替える
    frame = dict(MH.FRAME[0], pts=[(0.040, 0.066, 0.200), (0.083, 0.078, 0.140), (0.101, 0.066, 0.065),
                                   (0.104, 0.062, -0.002), (0.099, 0.064, -0.044), (0.080, 0.070, -0.072)])
    side = {"name": "side", "w": 0.040, "th": 0.010, "prof": (0.7, 0.45, 2.0), "face": "head",
            "pts": [(0.066, 0.052, 0.190), (0.100, 0.056, 0.110), (0.114, 0.054, 0.030),
                    (0.112, 0.054, -0.030),
                    (0.099, 0.058, -0.074), (0.077, 0.062, -0.092)]}
    return [frame, side]


# ===== 二つ結びの束 =====
# {
#   "責務": {"tail_locks": "毛先が1つの流れにまとまる二つ結びの房の一覧を返す"},
#   "処理": ["幅の広い房を同じ向きに曲げて毛先を1か所へ寄せる"],
#   "引数": {"s": "左右の符号", "sk": "左右の文字"},
#   "戻り値": {"out": "房の設定の一覧"}
# }
def tail_locks(s, sk):
    rnd = random.Random(21 if s > 0 else 37)
    out = []
    for i in range(8):
        # 長さを少しだけ変えて、毛先が2段の房に見えるようにする
        out.append({"name": "tail%02d_%s" % (i, sk), "ang": 2 * math.pi * i / 8 + rnd.uniform(-0.1, 0.1),
                    "rad": 0.45, "len": (1.0, 0.94)[i % 2] + rnd.uniform(-0.01, 0.0), "amp": 0.002, "ph": 0.0,
                    "w": 0.046, "curl": 46.0 + 6.0 * (i % 2), "to": (0.0, 0.10), "samples": 8})
    return out


# ===== 束の通り道 =====
# {
#   "責務": {"tails": "低めの二つ結びの束の定義を返す"},
#   "処理": ["内へ少し寄ってから毛先が外へ流れる芯と太さを指定する"],
#   "引数": {},
#   "戻り値": {"bundle": "bundles の1件"}
# }
def tails():
    return {"spine": [(0.092, -0.025, 0.150), (0.148, -0.040, 0.145), (0.174, -0.050, 0.075),
                      (0.172, -0.050, 0.000), (0.166, -0.045, -0.070)],
            "radius": [(0, 0.008), (0.2, 0.024), (0.55, 0.028), (0.8, 0.019), (1.0, 0.008)],
            "locks": tail_locks, "points": 20, "gather": 0.95, "curl_from": 0.55, "tip": 2.8}


# ===== 内側の髪 =====
# {
#   "責務": {"back_hair": "首の後ろで毛先が内へ向く桃色の内側の髪の定義を返す"},
#   "処理": ["背中の短い幕を指定する"],
#   "引数": {},
#   "戻り値": {"sheet": "sheets の1件"}
# }
def back_hair():
    return dict(MH.BACK, name="inback", n=11, half=0.064, end=-0.098, spread=0.20, amp=0.002, flick=0.0,
                ripple=0.0, ragged=0.15, w=(0.022, 0.028), thin=1.0, curl=(34, 22, 0, -22, -34),
                curl_from=0.62,
                prof=(0.5, 0.5, 2.6))


# ===== 髪型全体 =====
# {
#   "責務": {"style": "肩までの髪と低めの二つ結び、桃色の内側の房の定義を返す"},
#   "処理": ["地肌・前髪・横・短い幕・束を指定する", "内側の色の房を別に指定する"],
#   "引数": {},
#   "戻り値": {"style": "髪型の定義"}
# }
def style():
    # 内側に入れる細い房
    inner = [{"name": "instrand", "w": 0.028, "th": 0.006, "prof": (0.7, 0.45, 2.0), "gap": 0.010,
              "pts": [(0.082, 0.010, 0.120), (0.106, 0.022, 0.030), (0.108, 0.028, -0.055),
                      (0.084, 0.036, -0.095)]}]
    return {"crown": MH.CROWN, "bangs": bangs(), "strands": sides(),
            "curtain": {"az": list(range(62, 299, 12)), "end": -0.108, "w": 0.052}, "bundles": [tails()],
            "nape": -0.108, "accent": {"sheets": [back_hair()], "strands": inner}}


# ===== 髪飾り =====
# {
#   "責務": {"deco": "うさぎの髪飾り、赤い小リボン、にんじんの髪留め、結び目の飾りを付ける"},
#   "処理": ["片側の結び目にうさぎ", "反対の前髪にリボンと髪留め"],
#   "引数": {"d": "飾りを作る Deco", "head": "頭の位置", "face": "顔"},
#   "戻り値": []
# }
def deco(d, head, face):
    # 左右の飾り、髪留め、結び目の飾り
    D.charm(d, 68, 36, (250, 238, 242))
    D.ribbon(d, -44, 16, (150, 40, 62), 0.015, 0.0)
    D.clip(d, -42, 9, (236, 142, 70), -35, 0.030, 0.0048)
    D.tie(d, (0.140, -0.040, 0.146), (250, 196, 214), 0.020, head, 0.8)


# ===== 直接実行 =====
if __name__ == "__main__":
    R.run("lounge_cardigan", style(), deco)
