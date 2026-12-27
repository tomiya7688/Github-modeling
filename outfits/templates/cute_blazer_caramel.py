# キャメル色のブレザー制服。赤チェックのプリーツ、大きなリボンタイ、胸の星章。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "キャメルブレザーと赤チェック"
ORDER = 203
CAMEL, BROWN, WINE, GOLD, WHITE = (196, 148, 100), (122, 82, 60), (166, 48, 68), (236, 204, 118), (250, 249, 250)


# {
#   "責務": {"blouse": "中に着る白いシャツを作る"},
#   "処理": ["襟付きの袖なしシャツを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"shirt": "シャツの身頃"}
# }
def blouse(f):
    return T.top(f, WHITE, hem_z=1.04, sleeve=0.0, ease=0.007, collar="shirt", drape=0.9, name="shirt",
                 placket=False)


# {
#   "責務": {"v_bottom": "上着の V の下端を前立ての布でふさぐ"},
#   "処理": ["上着の面の高さに沿う帯を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "shirt": "中のシャツ"},
#   "戻り値": []
# }
def v_bottom(f, shirt):
    lay = T.layer(f, [shirt])
    rows = [[lay(Vector((x * (1 - 0.3 * j / 8), 0.3, f.z(1.105) + (f.z(1.178) - f.z(1.105)) * j / 8)), 0.0145)
             for x in (-0.020, -0.010, 0.0, 0.010, 0.020)] for j in range(9)]
    f.grid("front_panel", rows, f.cloth(CAMEL, (("vline", 0.62, 0.01, BROWN, False),), size=(128, 256)), "torso",
           0.0006, loop=False, part="body")


# {
#   "責務": {"jacket": "前を開けた上着を作る"},
#   "処理": ["長袖の上着を作る", "前を V に開けて折り襟を付ける", "ポケットのふたを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "shirt": "中のシャツ"},
#   "戻り値": {"body": "上着の身頃"}
# }
def jacket(f, shirt):
    before = set(f.coll.objects)
    T.top(f, CAMEL, hem_z=0.95, sleeve=1.0, ease=0.019, collar="none", neck=0.048, drape=0.5, sleeve_loose=0.008,
          cuff_color=BROWN, placket=False, name="jacket", stitch=(150, 108, 72))
    body = T.jacket_open(f, before, 1.17, 0.062, lapel=(212, 168, 118), edge=BROWN)
    for x in (-0.072, 0.072):
        C.pocket(f, body, "flap", x, 1.110, 0.052, 0.024, BROWN, GOLD)
    v_bottom(f, shirt)
    return body


# {
#   "責務": {"emblem": "胸に星の校章風ワッペンを付ける"},
#   "処理": ["盾形の縁取りを置く", "中に星を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "上着の身頃"},
#   "戻り値": []
# }
def emblem(f, body):
    shape = ((-1, 1), (1, 1), (1, -0.1), (0, -1.1), (-1, -0.1))
    pts = [f.surface(body, -0.068 + 0.016 * x, f.z(1.215) + 0.016 * z, gap=0.006) for x, z in shape]
    if all(pts):
        f.tube("emblem", pts, 0.0026, f.mat(GOLD, gloss=0.8), "torso", closed=True, part="other")
        mid = f.surface(body, -0.068, f.z(1.215), gap=0.006)
        f.button("emblem_core", mid, Vector((0, 1, 0)), 0.0085, f.mat(WINE, gloss=0.6))


# {
#   "責務": {"build": "ブレザー制服を組み立てる"},
#   "処理": ["シャツとリボン", "上着と校章", "チェックのスカート", "靴下と靴とかばん"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    shirt = blouse(f)
    C.bow_on(f, shirt, "ribbon_tie", 0.0, 1.305, 0.066, WINE, gap=0.036, tail=1.3, knot=GOLD)
    body = jacket(f, shirt)
    emblem(f, body)
    T.skirt(f, WINE, length=0.43, waist_z=1.05, flare=0.095, pleats=16, band_color=BROWN, plaid=(92, 40, 62))
    C.band(f, "waist", C.pick(f, "body", "skirt", "sash"), 1.025, 1.070, BROWN, edge=GOLD, gap=0.006)
    T.socks(f, (58, 46, 66), top_z=0.55, band=WINE)
    T.shoes(f, color=(112, 66, 46), sole_color=(70, 40, 30), style="loafer", accent=BROWN, sole_h=0.022)
