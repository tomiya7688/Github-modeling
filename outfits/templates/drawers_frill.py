# 裾にフリルと茶の帯が付いたドロワーズ (服)。「下」か「重ね履き」の枠で選ぶ
"""白いドロワーズ。裾にフリルと茶の帯。"""
import math, os, sys
import bmesh
import bpy
from mathutils import Vector
import outfit_templates as T
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P
import _mark_fix as M

NAME = "フリル付きドロワーズ"
# 布の白と帯の茶 (クラシックロリータと同じ色)
WHITE, BROWN = (253, 250, 244), (112, 80, 66)


# {
#   "責務": {"build": "白いドロワーズと裾の帯・フリルを作る"},
#   "処理": ["ゆったりした短いズボンを作る", "脚ごとに裾の輪を取ってフリルを付ける"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    # ズボンの型で、ひざ上までの白い筒を作る
    T.pants(f, WHITE, ankle_z=0.685, waist_z=1.03, ease=0.008, loose=0.012,
            parts={"hip": {"color": WHITE}, "leg": {"color": WHITE}})
    # ズボン型の帯・ベルト・金具・縫い目は下着風の服には要らないので外す
    # 名前に _pants を含む部品のうち、帯や金具などを消す
    for o in list(f.coll.objects):
        if "_pants" in o.name and any(k in o.name for k in ("band", "belt", "buckle", "loop", "fly", "pocket",
                                                            "btn", "cargo")):
            bpy.data.objects.remove(o)
    # 脚ごとに裾の近くの点を集める。脚の部品が無ければ飛ばす
    for side in ("R", "L"):
        legs = [o for o in C.pick(f, "leg_" + side)]
        if not legs:
            continue
        low = min(v.co.z for o in legs for v in o.data.vertices)
        near = [v.co for o in legs for v in o.data.vertices if v.co.z < low + 0.006]
        c = sum(near, Vector()) / len(near)
        # 裾の点を角度の順に並べて輪を作り、下向きのフリルと茶の帯を付ける
        pts = sorted(near, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in pts]
        ring = [p + o * 0.002 + Vector((0, 0, 0.012)) for p, o in zip(pts, outs)]
        f.frill("drawer_frill_" + side, ring, [o * 0.4 + Vector((0, 0, -1)) for o in outs], outs, 0.030,
                f.mat(WHITE), side, pleats=18, part="leg_" + side)
        f.tube("drawer_band_" + side, ring, 0.0038, f.mat(BROWN), side, closed=True, part="leg_" + side)
