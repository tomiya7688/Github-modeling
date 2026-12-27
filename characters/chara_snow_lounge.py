# 銀の長い髪・青い瞳・雪豹の耳と尻尾の子を組み立てる Blender スクリプト。
# ここは髪型の定義と飾りだけ。組み立ては chara_preset_run.py、服は templates/preset_snow_lounge.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_snow_lounge.py -- [--quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_preset_run as R
import chara_preset_deco as D
import maid_hair as MH


# {
#   "責務": {"bangs": "片側へ流れる前髪の定義を返す"},
#   "処理": ["流れる房と下に敷く房を並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の房の一覧"}
# }
def bangs():
    return [
        ("b_sw1", 0.030, [(0.018, 0.166), (-0.002, 0.130), (-0.018, 0.100), (-0.030, 0.076)], 0.028, 0.0085),
        ("b_sw2", 0.034, [(0.030, 0.164), (0.016, 0.124), (0.004, 0.094), (-0.008, 0.060)], 0.020, 0.0065),
        ("b_r1", 0.036, [(0.048, 0.166), (0.056, 0.130), (0.052, 0.104), (0.040, 0.080)], 0.028, 0.0050),
        ("b_r2", 0.044, [(0.068, 0.156), (0.080, 0.118), (0.082, 0.086), (0.074, 0.052)], 0.028, 0.0042),
        ("b_l1", 0.014, [(-0.014, 0.170), (-0.038, 0.132), (-0.050, 0.104), (-0.054, 0.078)], 0.030, 0.0058),
        ("b_l2", -0.002, [(-0.040, 0.168), (-0.064, 0.126), (-0.074, 0.090), (-0.074, 0.048)], 0.028, 0.0045),
        ("b_u1", 0.024, [(0.028, 0.165), (0.026, 0.132), (0.020, 0.110), (0.010, 0.092)], 0.024, 0.0015),
        ("b_u2", -0.020, [(-0.018, 0.165), (-0.026, 0.130), (-0.028, 0.108), (-0.026, 0.090)], 0.024, 0.0015),
    ]


# {
#   "責務": {"style": "腿まで届く銀の長い髪の定義を返す"},
#   "処理": ["地肌・前髪・横・背中2層を指定する"],
#   "引数": {},
#   "戻り値": {"style": "髪型の定義"}
# }
def style():
    side = {"name": "side", "w": 0.034, "th": 0.008, "prof": (0.6, 0.35, 1.4), "gap": 0.018,
            "pts": [(0.070, 0.036, 0.185), (0.110, 0.036, 0.085), (0.116, 0.040, -0.030), ("clear", 0.118, 0.045, -0.130),
                    ("clear", 0.135, 0.045, -0.230), ("clear", 0.128, 0.040, -0.340), ("clear", 0.155, 0.035, -0.430)]}
    back = dict(MH.BACK, n=19, half=0.104, end=-0.66, spread=1.10, amp=0.018, flick=0.25, ripple=0.8, ragged=0.8,
                w=(0.052, 0.066), thin=0.75, curl=(-20, -12, 0, 12, 20), curl_from=0.80, prof=(0.5, 0.5, 2.6))
    inner = dict(back, name="inner", seed=29, n=12, half=0.096, end=-0.54, spread=0.8)
    return {"crown": MH.CROWN, "bangs": bangs(), "strands": [MH.FRAME[0], side], "sheets": [back, inner],
            "nape": -0.16}


# {
#   "責務": {"deco": "青い髪留め、左右の青い小リボン、真珠の耳飾りを付ける"},
#   "処理": ["前髪に髪留め", "耳の下にリボンと真珠"],
#   "引数": {"d": "飾りを作る Deco", "head": "頭の位置", "face": "顔"},
#   "戻り値": []
# }
def deco(d, head, face):
    D.clip(d, 40, 24, (120, 150, 200), 24, 0.040, 0.0040)
    D.clip(d, 40, 19, (170, 196, 234), 24, 0.032, 0.0028)
    for s in (1, -1):
        D.ribbon(d, s * 74, 30, (132, 168, 224), 0.017, 0.7)
        D.ball(d, "pearl", d.spot(s * 70, 34, 0.020)[0], 0.0058, (255, 255, 255))


if __name__ == "__main__":
    R.run("snow_lounge", style(), deco)
