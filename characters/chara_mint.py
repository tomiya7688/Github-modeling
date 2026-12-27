# 水色ドレス用の別の子 (若草色の高い一本結び)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_mint.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_mint.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hairkit as K
import maid_hair as MH


# {
#   "責務": {"style": "若草色の高い一本結びの定義を返す (元の絵の子とは別の髪型)"},
#   "処理": ["引き上げる流れと後ろの束を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    pony = MH.ponytail_definition()
    bundle = dict(pony["bundles"][0], spine=[(0.0, -0.092, 0.195), (0.02, -0.165, 0.245), (0.09, -0.215, 0.160),
                                             (0.16, -0.205, 0.000), (0.19, -0.225, -0.170), (0.24, -0.245, -0.330),
                                             (0.20, -0.250, -0.460)])
    return {"bangs": K.parted_bangs(-0.002), "pull": pony["pull"], "bundles": [bundle],
            "strands": [K.side_lock("frame", -0.14, wave=0.012, curl=0.016)]}



# {
#   "責務": {"decorate": "結び目のリボンと桃色の花の髪飾りを付ける"},
#   "処理": ["花とリボンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    from mathutils import Vector
    d.bow(d.hair.B.on_dome(180, 52, 0.040), Vector((0.2, -0.6, 0.8)), 0.080, (250, 176, 150), 2.0)
    for x, z, r in ((0.070, 0.140, 0.022), (0.090, 0.108, 0.014)):
        p, n = d.spot(x, z, 0.016)
        d.flower(p, n, r, (255, 182, 160), (255, 232, 150))


if __name__ == "__main__":
    C.run("mint", style, decorate)
