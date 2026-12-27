# 生成りのケーブル編みニットと茶色チェックのプリーツ。赤いリボンと白い丸襟。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "ケーブルニットとプリーツ"
ORDER = 205
IVORY, BROWN, CHOCO, RED, WHITE = (242, 230, 208), (164, 116, 94), (112, 76, 66), (196, 60, 70), (252, 250, 248)


# {
#   "責務": {"sweater": "ゆったりしたリブ裾のニットを作る"},
#   "処理": ["丸首のニットを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def sweater(f):
    return T.top(f, IVORY, hem_z=0.99, sleeve=1.06, ease=0.022, collar="none", neck=0.043, drape=0.2,
                 sleeve_loose=0.018, hem_band=(230, 212, 184), placket=False)


# {
#   "責務": {"cable": "身頃に縄編みを一本立体で編み込む"},
#   "処理": ["交差する二本の縄を表面に沿わせる", "両脇に細い畝を添える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "x": "中心の左右位置", "front": "前側か"},
#   "戻り値": []
# }
def cable(f, top, x, front=True):
    zs = [f.z(1.035) + (f.z(1.300) - f.z(1.035)) * i / 70 for i in range(71)]
    yarn = f.mat((246, 236, 216))
    for phase in (0.0, math.pi):
        pts = [f.surface(top, x + 0.0085 * math.sin(i * 0.42 + phase), z, front=front,
                         gap=0.0028 + 0.0022 * math.cos(i * 0.42 + phase)) for i, z in enumerate(zs)]
        f.tube("cable", [p for p in pts if p], 0.0046, yarn, "torso", part="body", line=0.0005)
    for dx in (-0.019, 0.019):
        pts = [f.surface(top, x + dx, z, front=front, gap=0.0015) for z in zs[::3]]
        f.tube("ridge", [p for p in pts if p], 0.0024, yarn, "torso", part="body", line=0.0004)


# {
#   "責務": {"collar_points": "首元に白い丸襟をのぞかせる"},
#   "処理": ["左右の丸い襟を身頃の上に張る", "縁取りする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def collar_points(f, top):
    lay = T.layer(f, [top])
    for s in (1, -1):
        rows = []
        for i in range(13):
            t = i / 12
            x, z = 0.004 + 0.056 * t, 1.352 + 0.030 * t * t
            drop = 0.010 + 0.040 * math.sin(math.pi * min(t * 0.85 + 0.1, 1.0)) ** 0.6
            rows.append([lay(Vector((s * x * (1 + 0.15 * q), 0.3, f.z(z) - drop * q)), 0.007 + 0.004 * q)
                         for q in (0.0, 0.35, 0.7, 1.0)])
        f.grid("round_collar", rows, f.cloth(WHITE, (("grad", 0.5, 0.0, T.shade_of(WHITE), 0.3),), size=(256, 256)),
               "torso", 0.0009, loop=False, part="collar")
        f.tube("round_collar_edge", [rows[0][0]] + [r[-1] for r in rows] + [rows[-1][0]], 0.0018, f.mat(BROWN),
               "torso", part="collar", line=0.0003)


# {
#   "責務": {"build": "ニットとプリーツの組み合わせを作る"},
#   "処理": ["ニットと縄編み", "襟とリボン", "スカート", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    top = sweater(f)
    for x in (-0.052, 0.052):
        cable(f, top, x)
        cable(f, top, x, front=False)
    collar_points(f, top)
    C.bow_on(f, top, "neck_bow", 0.0, 1.335, 0.046, RED, gap=0.028, tail=1.9)
    T.skirt(f, BROWN, length=0.40, waist_z=1.03, ease=0.020, flare=0.095, pleats=16, plaid=CHOCO)
    T.socks(f, CHOCO, top_z=0.52, band=IVORY)
    T.shoes(f, color=(150, 78, 56), sole_color=(88, 48, 38), style="loafer", accent=CHOCO, sole_h=0.024)
