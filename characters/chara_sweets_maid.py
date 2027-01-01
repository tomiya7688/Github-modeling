# ===== このファイルの地図 =====
# お菓子のメイドのキャラの定義。組み立ては chara_preset_run が行う。
#   style (bangs, frame, 横の房, 縦ロール) / deco (リボンといちご飾り)

# 紫と桃の半分ずつの髪と縦ロール・左右で違う瞳・猫耳の子を組み立てる Blender スクリプト。
# ここは髪型の定義と飾りだけ。組み立ては chara_preset_run.py、服は templates/preset_sweets_maid.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_sweets_maid.py -- [--quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_preset_run as R
import chara_preset_deco as D
import maid_hair as MH


# ===== 前髪 =====
# {
#   "責務": {"bangs": "中央で色が分かれる前髪の定義を返す"},
#   "処理": ["左右同じ形の房を写して並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の房の一覧"}
# }
def bangs():
    # 片側分を定義して、左右に反転して作る
    half = [("in", 0.010, [(0.012, 0.165), (0.010, 0.124), (0.004, 0.096), (0.001, 0.066)], 0.022, 0.0075),
            ("mid", 0.018, [(0.032, 0.166), (0.038, 0.130), (0.036, 0.106), (0.028, 0.084)], 0.030, 0.0050),
            ("out", 0.034, [(0.058, 0.160), (0.068, 0.122), (0.070, 0.096), (0.062, 0.076)], 0.030, 0.0038),
            ("end", 0.046, [(0.076, 0.146), (0.088, 0.102), (0.088, 0.052), (0.078, 0.014)], 0.026, 0.0060)]
    return [("b_%s_%s" % (name, sk), s * rx, [(s * x, z) for x, z in pts], w, lift)
            for s, sk in ((1, "r"), (-1, "l")) for name, rx, pts, w, lift in half]


# ===== もみあげ =====
# {
#   "責務": {"frame": "あごの高さで首に触れずに内へ丸まるもみあげの定義を返す"},
#   "処理": ["共通のもみあげの通る点を差し替える"],
#   "引数": {},
#   "戻り値": {"strand": "strands の1件"}
# }
def frame():
    return dict(MH.FRAME[0], pts=[(0.040, 0.066, 0.200), (0.083, 0.078, 0.140), (0.101, 0.066, 0.065),
                                  (0.104, 0.062, 0.005), (0.097, 0.066, -0.040), (0.081, 0.072, -0.062)])


# ===== 髪型全体 =====
# {
#   "責務": {"style": "短い髪と左右の大きな縦ロールの定義を返す"},
#   "処理": ["地肌・前髪・横・短い幕・縦ロールを指定する"],
#   "引数": {},
#   "戻り値": {"style": "髪型の定義"}
# }
def style():
    # 横の房
    side = {"name": "side", "w": 0.034, "th": 0.009, "prof": (0.65, 0.4, 1.8), "face": "head",
            "pts": [(0.066, 0.052, 0.190), (0.100, 0.055, 0.110), (0.111, 0.056, 0.020),
                    (0.108, 0.058, -0.035),
                    (0.095, 0.064, -0.066), (0.078, 0.068, -0.078)]}
    # 縦ロールの中心の通り道、半径、巻き数
    drills = {"spine": [(0.096, -0.020, 0.158), (0.160, -0.030, 0.155), (0.205, -0.030, 0.080),
                        (0.225, -0.025, -0.030), (0.240, -0.020, -0.150), (0.250, -0.015, -0.250)],
              "radius": 0.038, "turns": 3.6, "w": 0.036}
    return {"crown": MH.CROWN, "bangs": bangs(), "strands": [frame(), side],
            "curtain": {"az": list(range(62, 299, 12)), "end": -0.085, "w": 0.050}, "drills": drills,
            "nape": -0.09}


# ===== 飾り =====
# {
#   "責務": {"deco": "縦ロールの結び目のリボンといちご飾り、尻尾の白いリボンを付ける"},
#   "処理": ["左右の結び目に色違いの飾り", "尻尾に蝶結び"],
#   "引数": {"d": "飾りを作る Deco", "head": "頭の位置", "face": "顔"},
#   "戻り値": []
# }
def deco(d, head, face):
    from mathutils import Vector
    # 結び目の髪ゴム
    D.tie(d, (0.150, -0.026, 0.156), (232, 120, 160), 0.0, head, 0.0)
    # 左右の縦ロールの付け根に、色の違うリボンと玉を付ける
    for s, rgb in ((1, (244, 164, 196)), (-1, (196, 196, 246))):
        p = Vector((s * 0.162, head.y + 0.012, head.z + 0.150))
        d.V.bow("drill_bow", p, Vector((s * 0.5, 0.8, 0.1)).normalized(), 0.040, d.mat(rgb), tail=1.6,
                group=D.HEAD, arm=d.arm)
        D.ball(d, "cherry", p + Vector((0, 0.014, 0.016)), 0.013, (226, 84, 116))
    # 尻尾の先の位置にリボンを付ける
    hips = d.arm.matrix_world @ d.arm.data.bones[D.HIPS].head_local
    d.V.bow("tail_bow", hips + Vector((-0.300, -0.275, 0.170)), Vector((-0.4, 1, 0)).normalized(), 0.055,
            d.mat((255, 250, 252)), tail=1.4, group=D.HIPS, arm=d.arm)


# ===== 直接実行 =====
if __name__ == "__main__":
    R.run("sweets_maid", style(), deco)
