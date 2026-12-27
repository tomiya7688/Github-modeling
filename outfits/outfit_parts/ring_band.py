# 共通の「帯 (輪)」部品。脚・腕・首・頭・腰のどこにでも巻け、切って開くとカチューシャにもなる。
# チョーカー、腕輪、足輪、カチューシャ、はちまきは、この部品の初期値違い (jewelry.json)。
import math

from mathutils import Vector

import outfit_templates as T
from _oe_common import *

REGIONS = ("auto", "leg", "arm", "neck", "head", "waist")
TIER = 4                    # layers.json のアクセサリー層
FRONT, SIDE, UP = Vector((0, 1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))


# {
#   "責務": {"region_of": "置いた場所から帯を巻く部位を決める"},
#   "処理": ["指定があればそれを使う", "頭の記録なら頭、他は基準の体の寸法で分ける"],
#   "引数": {"c": "部品の情報", "anchor": "置き場所の記録"},
#   "戻り値": {"region": "leg / arm / neck / head / waist"}
# }
def region_of(c, anchor):
    pick = REGIONS[int(round(c.p["region"]))]
    if pick != "auto":
        return pick
    if anchor["target"] == "head":
        return "head"
    x, _, z = anchor["ref"]
    if abs(x) > 0.15 and z > 1.2:
        return "arm"
    return "leg" if z < 0.84 else "neck" if z > 1.40 else "waist"


# {
#   "責務": {"bone_line": "骨の付け根を結んだ線上の点を返す"},
#   "処理": ["指定の軸の値で隣り合う骨の間を補間する"],
#   "引数": {"f": "Fit", "names": "骨名の列", "value": "調べる値", "axis": "調べる軸 (0=x 2=z)"},
#   "戻り値": {"p": "線上の点"}
# }
def bone_line(f, names, value, axis):
    heads = sorted((f.arm.data.bones["J_Bip_" + n].head_local for n in names), key=lambda h: h[axis])
    for a, b in zip(heads, heads[1:]):
        if value <= b[axis]:
            break
    t = min(max((value - a[axis]) / ((b[axis] - a[axis]) or 1e-6), 0.0), 1.0)
    return a.lerp(b, t)


# {
#   "責務": {"limb_frame": "脚と腕に巻く輪の中心と軸を決める"},
#   "処理": ["骨の線から中心を取る"],
#   "引数": {"c": "部品の情報", "region": "leg か arm", "p": "置いた点", "s": "左右"},
#   "戻り値": {"frame": "(中心, 角度0の向き, 角度90の向き, 帯の幅の向き, 距離の限度, 内側の面を使うか, 左右の区切り)"}
# }
def limb_frame(c, region, p, s):
    side = "L_" if (c.f.arm.data.bones["J_Bip_L_Foot"].head_local.x > 0) == (s > 0) else "R_"
    if region == "leg":
        q = bone_line(c.f, [side + n for n in ("UpperLeg", "LowerLeg", "Foot")], p.z, 2)
        return Vector((q.x, q.y, p.z)), FRONT, SIDE, UP, 0.11, True, s
    q = bone_line(c.f, [side + n for n in ("UpperArm", "LowerArm", "Hand")], p.x, 0)
    return Vector((p.x, q.y, q.z)), FRONT, UP, SIDE, 0.09, False, 0


# {
#   "責務": {"band_frame": "帯の輪の中心と軸を部位ごとに決める"},
#   "処理": ["手足は骨の線、首と頭と腰はそれぞれの中心を使う"],
#   "引数": {"c": "部品の情報", "region": "部位", "p": "置いた点", "s": "左右"},
#   "戻り値": {"frame": "limb_frame と同じ組"}
# }
def band_frame(c, region, p, s):
    f = c.f
    if region in ("leg", "arm"):
        return limb_frame(c, region, p, s)
    if region == "neck":
        return Vector((0, f.neck_y, p.z)), FRONT, SIDE, UP, 0.085, True, 0
    if region == "head":
        head = T.head_frame(f)[0]
        if c.p["head_mode"] >= 0.5:                 # 頭の上を通る輪 (カチューシャ)
            tilt = math.radians(c.p["tilt"])
            top = Vector((0, math.sin(tilt), math.cos(tilt)))
            return head, top, SIDE, top.cross(SIDE), 0.2, False, 0
        return Vector((head.x, head.y, p.z)), FRONT, SIDE, UP, 0.2, False, 0
    return Vector((0, f.cy, p.z)), FRONT, SIDE, UP, 0.35, False, 0


# {
#   "責務": {"band_radius": "角度の向きの面までの距離を返す"},
#   "処理": ["脚と首は内側 (肌や靴下) の面、他は外側の面に当てる"],
#   "引数": {"surf": "面", "centre": "中心", "d": "向き", "reach": "限度", "inner": "内側の面を使うか", "s": "左右 (0 は区切らない)"},
#   "戻り値": {"r": "距離。当たらなければ None"}
# }
def band_radius(surf, centre, d, reach, inner, s):
    if inner:
        hit = surf.tree.ray_cast(centre, d, reach)[0]
    else:
        hit = surf.tree.ray_cast(centre + d * reach, -d, reach)[0]
    if hit is None or (s and hit.x * s < 0):
        return None
    return (hit - centre).length


# {
#   "責務": {"band_rows": "帯の格子と、各列の外向きを作る"},
#   "処理": ["切る位置と開き角で角度の範囲を決める", "面の太さか指定の大きさで半径を決める", "幅の向きに4段並べる"],
#   "引数": {"c": "部品の情報", "frame": "輪の中心と軸"},
#   "戻り値": {"rows": "下から上の点の格子", "outs": "列ごとの外向き", "closed": "閉じた輪か", "axis": "幅の向き"}
# }
def band_rows(c, frame):
    centre, e0, e1, axis, reach, inner, s = frame
    gap, cut = math.radians(c.p["open"]), math.radians(c.p["cut"])
    closed, n = gap < 1e-3, 64
    if closed:
        angles = [2 * math.pi * i / n for i in range(n)]
    else:
        angles = [cut + gap / 2 + (2 * math.pi - gap) * i / (n - 1) for i in range(n)]
    dirs = [(e0 * math.cos(a) + e1 * math.sin(a)).normalized() for a in angles]
    half = c.p["width"] / 200 * c.place.scale[1] / max(c.place.scale[2], 1e-6)
    mids = [centre + axis * (half * t) for t in (-1.0, -0.6, 0.6, 1.0)]
    table = band_radii(c, mids, dirs, reach, inner, s, centre.z > c.base.zs[-2] + 0.04, closed)
    rows = []
    for t, mid, radii in zip((-1.0, -0.6, 0.6, 1.0), mids, table):
        lift = c.p["gap"] / 1000 + (c.p["thick"] / 1000 if abs(t) < 1 else 0.0)
        rows.append([mid + d * ((r + lift) * c.place.scale[2]) for d, r in zip(dirs, radii)])
    return rows, dirs, closed, axis


# {
#   "責務": {"band_radii": "帯の4段それぞれの半径を返す"},
#   "処理": ["指定の大きさか面までの距離を使う", "当たらない所は平均で埋める", "頭は髪の凹凸と猫耳をならす"],
#   "引数": {"c": "部品の情報", "mids": "段ごとの中心", "dirs": "向き", "reach": "限度", "inner": "内側の面を使うか", "s": "左右", "head": "頭の帯か", "closed": "閉じた輪か"},
#   "戻り値": {"table": "段ごとの半径の列"}
# }
def band_radii(c, mids, dirs, reach, inner, s, head, closed):
    if c.p["radius"] > 0:
        return [[c.p["radius"] / 100] * len(dirs) for _ in mids]
    table = []
    for mid in mids:
        found = [band_radius(c.place.surf, mid, d, reach, inner, s) for d in dirs]
        known = [r for r in found if r is not None] or [0.05]
        table.append([r if r is not None else sum(known) / len(known) for r in found])
    if not head:
        return table
    smooth = smooth_radii([max(column) for column in zip(*table)], closed)
    return [smooth] * len(mids)


# {
#   "責務": {"smooth_radii": "頭の帯の半径をなめらかにする"},
#   "処理": ["飛び出し (猫耳・ツインテール) を中央値の近くに抑える", "近くの最大を取ってから平均する"],
#   "引数": {"radii": "半径の列", "closed": "閉じた輪か"},
#   "戻り値": {"out": "半径の列"}
# }
def smooth_radii(radii, closed):
    n, top = len(radii), sorted(radii)[len(radii) // 2] + 0.018
    at = lambda values, i: values[i % n] if closed else values[min(max(i, 0), n - 1)]
    capped = [min(r, top) for r in radii]
    peak = [max(at(capped, i + k) for k in range(-3, 4)) for i in range(n)]
    return [sum(at(peak, i + k) for k in range(-4, 5)) / 9 for i in range(n)]


# {
#   "責務": {"band_body": "帯の面と上下の縁を作る"},
#   "処理": ["格子を面にする", "縁に細い管を通す"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "closed": "閉じた輪か"},
#   "戻り値": []
# }
def band_body(c, rows, closed):
    m = c.f.mat(c.color, gloss=c.p["gloss"])
    c.f.grid("band", rows, m, "torso", 0.0004, loop=closed, part="other")
    for name, row in (("low", rows[0]), ("top", rows[-1])):
        c.f.tube("band_%s_edge" % name, row, 0.0004, m, "torso", closed=closed, seg=5, line=0.0, part="other")


# {
#   "責務": {"band_trim": "帯の上下にフリルかレースを付ける"},
#   "処理": ["上下の縁から外へ広がるフリルを作る"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き", "closed": "閉じた輪か", "axis": "幅の向き"},
#   "戻り値": []
# }
def band_trim(c, rows, outs, closed, axis):
    kind = int(round(c.p["trim"]))
    if not kind:
        return
    for name, row, sign in (("top", rows[-1], 1), ("low", rows[0], -1)):
        c.f.frill("band_%s_frill" % name, row, [o * 0.35 + axis * sign for o in outs], outs,
                  c.p["trim_width"] / 100, c.f.mat(c.color2), "torso", closed=closed,
                  lace=c.color2 if kind == 2 else None)


# {
#   "責務": {"band_charm": "帯の金具 (ハート・バックル・丸輪) を付ける"},
#   "処理": ["金具の向きに一番近い列を選ぶ", "形ごとに作る"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き", "axis": "幅の向き"},
#   "戻り値": []
# }
def band_charm(c, rows, outs, axis):
    kind = int(round(c.p["metal"]))
    if not kind:
        return
    f = c.f
    want = math.radians(c.p["metal_at"])
    aim = Vector((math.sin(want), math.cos(want), 0))
    front = max(range(len(outs)), key=lambda i: outs[i].dot(aim))
    n, p = outs[front], (rows[1][front] + rows[2][front]) / 2 + outs[front] * 0.003
    u = axis.cross(n).normalized()
    size = c.p["width"] / 200 * 1.3 + 0.004
    gold = f.mat((236, 214, 150), gloss=0.9)
    if kind == 1:
        ring = [[p + u * (x * t) + axis * (y * t) + n * (0.003 * (1 - t * t)) for x, y in heart_outline(size)]
                for t in (1.0, 0.7, 0.35, 0.02)]
        f.grid("band_heart", ring, gold, "torso", 0.0003, part="other")
    else:
        k = 4 if kind == 2 else 20
        a0 = math.pi / 4 if kind == 2 else 0.0
        pts = [p + (u * math.cos(a0 + 2 * math.pi * i / k) + axis * math.sin(a0 + 2 * math.pi * i / k)) * size
               for i in range(k)]
        f.tube("band_metal", pts, 0.0015, gold, "torso", closed=True, seg=5, line=0.0, part="other")


# {
#   "責務": {"band_cross": "帯の上に交差する紐を通す"},
#   "処理": ["上下の縁の間をジグザグに2本通す"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き"},
#   "戻り値": []
# }
def band_cross(c, rows, outs):
    if c.p["cross"] < 0.5:
        return
    for start in (0, 1):
        ids = range(0, len(outs), 4)
        pts = [(rows[-1] if (k + start) % 2 else rows[0])[i] + outs[i] * 0.003 for k, i in enumerate(ids)]
        c.f.tube("band_lace%d" % start, pts, 0.0015, c.f.mat(c.color2), "torso", seg=5, part="other")


# {
#   "責務": {"band": "帯を1本作る"},
#   "処理": ["部位と輪を決める", "帯、フリル、金具、紐の順に作る", "アクセサリー層の印を付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def band(c):
    anchor = c.item.get("anchor") or c.anchor
    region = region_of(c, anchor)
    p = c.place.origin + c.place.v * c.place.shift[1]
    s = 1 if p.x >= 0 else -1
    rows, outs, closed, axis = band_rows(c, band_frame(c, region, p, s))
    band_body(c, rows, closed)
    band_trim(c, rows, outs, closed, axis)
    band_charm(c, rows, outs, axis)
    band_cross(c, rows, outs)
    for o in c.f.coll.objects:
        o["oe_tier"], o["oe_order"] = TIER, 0.0


BAND_PARAMS = {
    "region": ("巻く所 (0=置いた場所から 1=脚 2=腕 3=首 4=頭 5=腰)", 0, 0, 5),
    "width": ("幅 cm", 2.0, 0.3, 12.0), "thick": ("中央のふくらみ mm", 0.0, 0.0, 10.0), "gap": ("浮き mm", 0.8, 0.3, 30.0),
    "radius": ("太さの半径 cm (0=自動)", 0.0, 0.0, 30.0), "cut": ("切る位置 度 (0=前 180=後ろ・下)", 180.0, 0.0, 360.0),
    "open": ("開く角度 度 (0=輪)", 0.0, 0.0, 270.0), "head_mode": ("頭の向き (0=はちまき 1=カチューシャ)", 0, 0, 1),
    "tilt": ("頭の上の傾き 度", 12.0, -45.0, 60.0), "trim": ("縁 (0=無し 1=フリル 2=レース)", 0, 0, 2),
    "trim_width": ("縁の幅 cm", 2.0, 0.5, 8.0), "metal": ("金具 (0=無し 1=ハート 2=バックル 3=丸輪)", 0, 0, 3),
    "metal_at": ("金具の向き 度 (0=前)", 0.0, -180.0, 180.0), "cross": ("交差紐 (0/1)", 0, 0, 1),
    "gloss": ("つや (0-1)", 0.0, 0.0, 1.0),
}

PARTS = [
    part("band", "帯 (輪)", "帯・チョーカー", band, "point", BAND_PARAMS, color=(52, 46, 60), color2=(250, 248, 253),
         anchor={"target": "body", "ref": [0.07, 0.1, 0.66], "normal": [0.0, 1.0, 0.0]}),
]
