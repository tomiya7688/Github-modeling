# ベージュと茶のクラシカルなロリータ。姫袖、段フリル、ヘッドドレス、ドロワーズ、編み上げの靴下と厚底靴。
import math, os, sys
import bpy
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P

NAME = "ベージュのクラシカルロリータ"
ORDER = 302
BEIGE, WHITE, BROWN = (226, 206, 168), (253, 250, 244), (112, 80, 66)
DARK, GOLD, AMBER = (88, 62, 52), (232, 196, 104), (240, 190, 90)


# {
#   "責務": {"bodice": "胸元を閉じた身頃とふくらんだ上袖を作る"},
#   "処理": ["二の腕までの袖の上着を丸首で作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    return T.top(f, BEIGE, hem_z=1.02, sleeve=0.34, ease=0.009, collar="stand", neck=0.035, collar_color=WHITE,
                 frill=False, puff=0.020, drape=0.9, placket=False, cuff_color=BROWN,
                 parts={"body": {"color": BEIGE}, "sleeve": {"color": BEIGE}})


# {
#   "責務": {"yoke_points": "胸当ての外周の点を布の上に並べる"},
#   "処理": ["角の位置を前から投影する"],
#   "引数": {"f": "Fit", "top": "身頃", "gap": "浮き"},
#   "戻り値": {"rows": "上から下への点列の列"}
# }
def yoke_points(f, top, gap):
    rows = []
    for j in range(12):
        t = j / 11
        z = 1.338 - 0.150 * t
        half = 0.052 - 0.010 * t
        row = [P.front_y(f, top, half * (i / 6 - 1), f.z(z), gap=gap) for i in range(13)]
        rows.append([p for p in row if p])
    return [r for r in rows if len(r) == 13]


# {
#   "責務": {"yoke": "白い胸当てとその周りのフリル、ボタンを作る"},
#   "処理": ["胸当ての面", "左右と上のフリル", "茶の縁", "小さなボタン"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def yoke(f, top):
    rows = yoke_points(f, top, 0.0075)
    if len(rows) < 2:
        return
    f.grid("yoke", rows, f.cloth(WHITE, (("pleat", 8, 0.5),), size=(512, 512)), "torso", 0.0006, loop=False,
           part="trim")
    for s, i in ((-1, 0), (1, -1)):
        side = [r[i] + Vector((0, 0.002, 0)) for r in rows]
        f.frill("yokefrill", side, [Vector((s, 0.25, 0))] * len(side), [Vector((0, 1, 0))] * len(side), 0.020,
                f.mat(WHITE), "torso", closed=False, pleats=11, part="trim")
        f.tube("yokeline", [p + Vector((0, 0.002, 0)) for p in side], 0.0030, f.mat(BROWN), "torso", part="trim")
    f.tube("yoketop", [p + Vector((0, 0.002, 0)) for p in rows[0]], 0.0034, f.mat(BROWN), "torso", part="trim")
    C.buttons(f, top, 0.0, (1.245, 1.215), 0.0055, BROWN, gap=0.010)


# {
#   "責務": {"chest_bow": "胸当ての上に大きいリボンと金のブローチを付ける"},
#   "処理": ["胸当てより前の点を求める", "リボンとブローチを置く"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def chest_bow(f, top):
    p = P.front_y(f, top, 0.0, f.z(1.305), gap=0.018)
    if p:
        T.bow(f, "chestbow", p, 0.046, BROWN, normal=(0, 1, 0.15), tail=1.7)
        P.brooch(f, p + Vector((0, 0.012, 0)), 0.013, AMBER)


# {
#   "責務": {"collar_tie": "首の茶色い帯と小さなリボンを作る"},
#   "処理": ["首の帯", "首の小さなリボン"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def collar_tie(f, top):
    pts, _ = P.neck_ring(f, 1.425, 0.004)
    f.tube("choker", pts, 0.0045, f.mat(BROWN), "torso", closed=True, part="collar")
    C.bow_on(f, top, "neckbow", 0.0, 1.392, 0.024, BROWN, gap=0.012, tail=2.2)


# {
#   "責務": {"bell_rows": "肘から手首へ広がる姫袖の格子点を作る"},
#   "処理": ["腕の軸に沿って半径を広げる", "先ほど深いひだを付ける", "下側を少し垂らす"],
#   "引数": {"f": "Fit", "s": "左右", "x0": "付け根 (基準の体の m)", "x1": "袖口", "r0": "付け根の半径", "r1": "袖口の半径"},
#   "戻り値": {"rows": "付け根から袖口への輪の列"}
# }
def bell_rows(f, s, x0, x1, r0, r1):
    rows = []
    for j in range(14):
        t = j / 13
        x = f.x(x0 + (x1 - x0) * t)
        axis = P.arm_axis(f, s, x)
        row = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            r = r0 + (r1 - r0) * t ** 1.5 + 0.0085 * t * P.fold_wave(i / 72, 9)
            droop = 0.018 * t ** 2 * max(0.0, -math.sin(a))
            row.append(axis + Vector((0, math.cos(a) * r, math.sin(a) * r - droop)))
        rows.append(row)
    return rows


# {
#   "責務": {"arm_w": "腕の軸の位置からウェイトを決める関数を返す"},
#   "処理": ["同じ左右位置の軸の点の重みを使う"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": {"fn": "座標から骨の重みを返す関数"}
# }
def arm_w(f, s):
    return lambda p: f.weights_at(P.arm_axis(f, s, abs(p.x)), "arm")


# {
#   "責務": {"bell_layer": "姫袖の布を一枚張り、縁を通す"},
#   "処理": ["ひだの影を焼いた布を張る", "袖口の縁を付ける"],
#   "引数": {"f": "Fit", "name": "部品名", "s": "左右", "rows": "格子点", "rgb": "布の色", "edge": "縁の色"},
#   "戻り値": []
# }
def bell_layer(f, name, s, rows, rgb, edge):
    part = "cuff_" + ("R" if s > 0 else "L")
    w = arm_w(f, s)
    f.grid(name, rows, P.valley_cloth(f, rgb, 9), w, 0.0007, part=part)
    f.tube(name + "_edge", rows[-1], 0.0022, f.mat(edge), w, closed=True, part=part, line=0.0003)


# {
#   "責務": {"hime_sleeve": "片腕の姫袖と白いフリル、茶の帯、リボンを作る"},
#   "処理": ["下の白フリル 2 段", "ベージュの外袖", "茶の帯", "肘のリボン"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": []
# }
def hime_sleeve(f, s):
    bell_layer(f, "bell_under2", s, bell_rows(f, s, 0.36, 0.505, 0.033, 0.064), WHITE, (214, 204, 196))
    bell_layer(f, "bell_under1", s, bell_rows(f, s, 0.32, 0.478, 0.038, 0.068), WHITE, (214, 204, 196))
    outer = bell_rows(f, s, 0.275, 0.450, 0.040, 0.072)
    bell_layer(f, "bell", s, outer, BEIGE, WHITE)
    w = arm_w(f, s)
    f.tube("bellband", [a.lerp(b, 0.5) * 1.0 for a, b in zip(outer[10], outer[11])], 0.0048, f.mat(BROWN), w,
           closed=True, part="cuff_" + ("R" if s > 0 else "L"))
    pts, _ = P.arm_ring(f, s, f.x(0.262), 0.013)
    f.tube("elbowband", pts, 0.0050, f.mat(BROWN), "arm", closed=True, part="trim")
    T.bow(f, "elbowbow", pts[0] + Vector((0, 0.008, 0)), 0.024, BROWN, normal=(s * 0.2, 1, 0.2), tail=1.5,
          weights="arm")


# {
#   "責務": {"tier": "スカートに段フリルを一段重ねて帯を通す"},
#   "処理": ["付け根の輪を取る", "ひだ布を垂らす"],
#   "引数": {"f": "Fit", "name": "部品名", "z": "付け根の高さ", "width": "丈", "rgb": "色", "gap": "浮き", "waves": "波の数", "edge": "裾の縁", "seam": "付け根の色"},
#   "戻り値": {"rows": "格子点"}
# }
def tier(f, name, z, width, rgb, gap, waves, edge, seam=None):
    pts, outs = C.ring_on(f, C.pick(f, "skirt"), f.z(z), gap)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    rows = P.flounce_rows(f, pts, outs, width, 0.48, 0.016, waves, under)
    P.flounce(f, name, rows, rgb, C.skirt_w(f), waves, edge=edge, seam=seam)
    return rows


# {
#   "責務": {"skirt_layers": "ベージュのスカートと茶と白の裾を重ねる"},
#   "処理": ["土台", "茶の裾", "白フリル", "ベージュの上スカート"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"over": "上スカートの格子点"}
# }
def skirt_layers(f):
    T.skirt(f, BEIGE, length=0.32, waist_z=1.045, flare=0.15, ease=0.012)
    tier(f, "hem_brown", 0.825, 0.100, BROWN, 0.004, 16, WHITE)
    tier(f, "hem_white", 0.892, 0.122, WHITE, 0.007, 18, (214, 204, 196))
    return tier(f, "over_skirt", 1.040, 0.176, BEIGE, 0.008, 9, WHITE, seam=WHITE)


# {
#   "責務": {"skirt_bows": "上スカートの裾に沿う茶の線と左右のリボンを付ける"},
#   "処理": ["裾の少し上に線を通す", "前の左右にリボンを置く"],
#   "引数": {"f": "Fit", "rows": "上スカートの格子点"},
#   "戻り値": []
# }
def skirt_bows(f, rows):
    w = C.skirt_w(f)
    line = [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0022 for p in rows[-2]]
    f.tube("over_line", line, 0.0034, f.mat(BROWN), w, closed=True, part="hem", hang=True)
    n = len(line)
    for a in (0.62, -0.62):
        p = line[int(a / (2 * math.pi) * n) % n]
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        T.bow(f, "hembow", p + out * 0.010 + Vector((0, 0, 0.006)), 0.042, BROWN, normal=(out.x, out.y, 0.25),
              tail=1.6, weights=w, part="hem", hang=True)


# {
#   "責務": {"sash": "腰の白い帯と後ろの大きいリボンを作る"},
#   "処理": ["帯を巻く", "後ろに結ぶ"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def sash(f):
    C.band(f, "sash", C.pick(f, "body", "skirt"), 1.030, 1.068, WHITE, edge=BROWN, gap=0.008)
    C.bow_on(f, C.pick(f, "sash")[0], "back_bow", 0.0, 1.050, 0.085, WHITE, front=False, gap=0.018, tail=1.7)


# {
#   "責務": {"drawers": "白いドロワーズと裾の帯・フリルを作る"},
#   "処理": ["ゆったりした短いズボンを作る", "脚ごとに裾の輪を取ってフリルを付ける"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def drawers(f):
    T.pants(f, WHITE, ankle_z=0.685, waist_z=1.03, ease=0.008, loose=0.012,
            parts={"hip": {"color": WHITE}, "leg": {"color": WHITE}})
    # ズボン型の帯・ベルト・金具・縫い目は下着風の服には要らないので外す
    for o in list(f.coll.objects):
        if "_pants" in o.name and any(k in o.name for k in ("band", "belt", "buckle", "loop", "fly", "pocket", "btn", "cargo")):
            bpy.data.objects.remove(o)
    for side in ("R", "L"):
        legs = [o for o in C.pick(f, "leg_" + side)]
        if not legs:
            continue
        low = min(v.co.z for o in legs for v in o.data.vertices)
        near = [v.co for o in legs for v in o.data.vertices if v.co.z < low + 0.006]
        c = sum(near, Vector()) / len(near)
        pts = sorted(near, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in pts]
        ring = [p + o * 0.002 + Vector((0, 0, 0.012)) for p, o in zip(pts, outs)]
        f.frill("drawer_frill_" + side, ring, [o * 0.4 + Vector((0, 0, -1)) for o in outs], outs, 0.030,
                f.mat(WHITE), side, pleats=18, part="leg_" + side)
        f.tube("drawer_band_" + side, ring, 0.0038, f.mat(BROWN), side, closed=True, part="leg_" + side)


# {
#   "責務": {"headdress_arc": "髪の外に沿う頭の弧を求める"},
#   "処理": ["左右の耳の上まで点を並べる", "なめらかにする"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"pts": "弧の点列", "dirs": "外向きの列"}
# }
def headdress_arc(f):
    c, radius = T.head_frame(f)
    pts = []
    for i in range(33):
        th = math.radians(-82 + 164 * i / 32)
        d = Vector((math.sin(th), 0.22, math.cos(th))).normalized()
        pts.append(c + d * (radius(d) + 0.004))
    for _ in range(8):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, 32)] + [pts[-1]]
    return pts, [(p - c).normalized() for p in pts]


# {
#   "責務": {"headdress": "フリルと茶の帯のヘッドドレスを作る"},
#   "処理": ["前後のフリル", "帯", "両端のリボンと白い玉"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def headdress(f):
    pts, dirs = headdress_arc(f)
    fwd = [Vector((0, 1, 0))] * len(pts)
    for name, tilt, width in (("hd_front", 0.35, 0.036), ("hd_back", -0.45, 0.030)):
        f.frill(name, pts, [d + Vector((0, tilt, 0.05)) for d in dirs], fwd, width, f.mat(WHITE), P.head_w,
                closed=False, pleats=18, part="hat")
    f.tube("hd_band", [p + d * 0.004 for p, d in zip(pts, dirs)], 0.0075, f.mat(BROWN), P.head_w, part="hat")
    for i in (1, -2):
        p, d = pts[i] + dirs[i] * 0.012, dirs[i]
        T.bow(f, "hd_bow", p + Vector((0, 0.012, 0)), 0.030, BROWN, normal=(d.x * 0.6, 0.8, 0.1), tail=1.6,
              weights=P.head_w)
        P.ball(f, "hd_pom", p + Vector((0, 0.008, -0.045)), 0.012, f.mat(WHITE), P.head_w)


# {
#   "責務": {"footwear": "茶の折り返しと編み上げの白い靴下、リボン付きの厚底靴を作る"},
#   "処理": ["靴下", "はき口のフリルと編み上げ", "靴", "靴のリボン"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def footwear(f):
    T.socks(f, WHITE, top_z=0.53, band=BROWN)
    T.sock_trim(f, lace=WHITE, laceup=BROWN, top_z=0.53)
    T.shoes(f, color=(232, 214, 180), sole_color=(150, 116, 90), style="strap", accent=BROWN, sole_h=0.034,
            gloss=0.7,
            decor=[{"type": "ribbon", "at": "shoe", "side": "both", "size": 0.024, "color": BROWN}])


# {
#   "責務": {"build": "クラシカルロリータ一式を組み立てる"},
#   "処理": ["身頃", "胸当て", "首元", "胸のリボン", "姫袖", "スカート", "帯", "ドロワーズ", "ヘッドドレス", "靴下と靴"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    top = bodice(f)
    yoke(f, top)
    collar_tie(f, top)
    chest_bow(f, top)
    for s in (1, -1):
        hime_sleeve(f, s)
    skirt_bows(f, skirt_layers(f))
    sash(f)
    drawers(f)
    headdress(f)
    footwear(f)
