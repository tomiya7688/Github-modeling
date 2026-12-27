# 衣装の型: 黒地に金の縁取り、紫の薄いマント、宝石の飾りの長いドレス (独自の意匠: 星と三日月)。
"""星月の夜をもとにした独自の幻想ドレス。特定の作品の衣装は写していない。"""
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P

NAME = "星月の黒金ドレス"
ORDER = 223
BLACK, NIGHT = (46, 38, 62), (98, 62, 150)
GOLD, GOLD_DARK, PURPLE, GEM = (232, 190, 92), (168, 126, 54), (142, 104, 208), (186, 96, 226)
GOLD_LOOK = ("satin", GOLD, GOLD_DARK)


# {
#   "責務": {"gold_line": "金の平らな縁取りを通す"},
#   "処理": ["つやのある細い帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "点列", "r": "半分の幅", "weights": "ウェイト", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def gold_line(f, name, pts, r, weights="torso", closed=False, part="trim", hang=False):
    P.trim(f, name, pts, r, GOLD, weights, closed, part, hang, gloss=0.7)


# {
#   "責務": {"star": "厚みの無い金の星を面の上に置く"},
#   "処理": ["正面の向きから軸を作る", "中心と尖りを結んだ面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "normal": "正面の向き", "size": "半径", "weights": "ウェイト", "points": "尖りの数", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def star(f, name, c, normal, size, weights="torso", points=4, part="trim", hang=False):
    r, u, n = P.bow_axes(normal)
    ring = []
    for i in range(points * 2):
        a = math.pi * i / points
        d = size * (1.0 if i % 2 == 0 else 0.34)
        ring.append(c + r * math.sin(a) * d + u * math.cos(a) * d)
    f.grid(name, [ring, [c + n * size * 0.22] * len(ring)], f.mat(GOLD, gloss=0.9), weights, 0.0003, part=part,
           hang=hang)


# {
#   "責務": {"bodice": "黒い詰め襟・長袖の身頃と、金縁の広がる袖口を作る"},
#   "処理": ["型の上着を作る", "手首に紫の薄いフリルと金縁の黒いフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    top = T.top(f, BLACK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.037, drape=0.85,
                sleeve_loose=0.010, puff=0.012, placket=False, stitch=NIGHT)
    P.cuff_ruffle(f, 0.052, ("satin", PURPLE, GOLD), flare=0.50, back=0.004, name="cuff_violet")
    P.cuff_ruffle(f, 0.034, ("satin", BLACK, GOLD), flare=0.42, back=0.024, name="cuff_black")
    return P.bridge_top(f, top)


# {
#   "責務": {"bodice_gold": "身頃の前に金の縁取りと宝石を付ける"},
#   "処理": ["襟元から腰へ向かう2本の線を引く", "胸の下に弓形の線を引く", "中央に宝石と星を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def bodice_gold(f, top):
    for s in (1, -1):
        gold_line(f, "front_v", P.on_body(f, top, [(s * 0.050, 1.345), (s * 0.026, 1.250), (s * 0.010, 1.180),
                                                   (s * 0.022, 1.080)], 0.0042, n=48), 0.0022)
    under = [(-0.085, 1.205), (-0.045, 1.170), (0.0, 1.182), (0.045, 1.170), (0.085, 1.205)]
    gold_line(f, "under_arc", P.on_body(f, top, under, 0.0046, n=48), 0.0022)
    c = f.surface(top, 0.0, f.z(1.300), gap=0.007)
    star(f, "chest_star", c + Vector((0, -0.002, 0)), (0, 1, 0.1), 0.034)
    P.gem(f, "chest_gem", c, 0.0105, GEM)
    for z in (1.235, 1.145, 1.100):
        P.gem(f, "button_gem", f.surface(top, 0.0, f.z(z), gap=0.005), 0.0050, GEM)


# {
#   "責務": {"long_skirt": "黒い長いスカートを、紫の内布がのぞく二段で作る"},
#   "処理": ["長いスカートを張る", "裾に紫の段を足して金の帯を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def long_skirt(f):
    bell = P.skirt_bell(f, 1.055, 0.300, 0.292, 0.252, power=0.66)
    P.skirt_tier(f, "skirt_night", bell, (0.82, 1.0), P.cloth(f, "satin", NIGHT), GOLD, lift=0.006, wave=(20, 0.010),
                 part="hem")
    rows = P.skirt_tier(f, "skirt_black", bell, (0.0, 0.90), P.cloth(f, "cotton", BLACK), GOLD, lift=0.016,
                        wave=(14, 0.012))
    gold_line(f, "hem_band", [r for r in rows[-4]], 0.0045, f.skirt_weights, True, "hem", True)
    return bell


# {
#   "責務": {"over_petals": "腰から下がる、先の尖った金縁の重ね布を作る"},
#   "処理": ["向きごとに下端の尖った布を張る", "縁に金の線を通す", "先に宝石を下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def over_petals(f, bell):
    m = P.cloth(f, "cotton", BLACK)
    for k, mid in enumerate((20, 60, 100, 140)):
        rows = []
        for j in range(25):
            s = j / 24
            row = []
            for i in range(-18, 19):
                t = s * (0.62 - 0.30 * (abs(i) / 18) ** 0.8)
                ring, outs = bell(t)
                q = (mid + i) % P.N
                # 腰では帯の下へ沿わせ、下へ行くほど浮かせる
                lift = 0.0085 + (0.012 + 0.012 * s) * min(t * 6, 1.0)
                row.append(ring[q] + outs[q] * (lift + 0.004 * math.cos(i * 0.5) * s))
            rows.append(row)
        f.grid("petal%d" % k, rows, m, f.skirt_weights, 0.0006, loop=False, part="skirt", hang=True)
        edge = [r[0] for r in rows] + rows[-1][1:-1] + [r[-1] for r in rows[::-1]]
        gold_line(f, "petal_edge", edge, 0.0036, f.skirt_weights, False, "hem", True)
        tip = rows[-1][18]
        out = Vector((tip.x, tip.y - f.cy, 0)).normalized()
        star(f, "petal_star", tip + out * 0.006 + Vector((0, 0, 0.040)), out, 0.022, f.skirt_weights, part="hem",
             hang=True)
        P.gem(f, "petal_gem", tip + out * 0.004 + Vector((0, 0, -0.014)), 0.0085, GEM, f.skirt_weights, out)


# {
#   "責務": {"belt": "金の細い腰帯と、三日月の留め飾りを作る"},
#   "処理": ["帯を張る", "前に三日月と宝石を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def belt(f, bell):
    rows = P.waist_belt(f, "waistband", bell, 1.092, P.cloth(f, "satin", NIGHT), GOLD)
    c = max(rows[1], key=lambda p: p.y)
    crescent(f, "belt_moon", Vector((0, c.y + 0.008, c.z + 0.002)), (0, 1, 0), 0.030, "torso", "sash")
    P.gem(f, "belt_gem", Vector((0, c.y + 0.008, c.z + 0.004)), 0.0085, GEM)


# {
#   "責務": {"crescent": "厚みの無い金の三日月を作る"},
#   "処理": ["外の弧と内の弧の間を面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "normal": "正面の向き", "size": "半径", "weights": "ウェイト", "part": "部品の分類"},
#   "戻り値": []
# }
def crescent(f, name, c, normal, size, weights, part):
    r, u, _ = P.bow_axes(normal)
    outer, inner = [], []
    for i in range(33):
        a = math.radians(95 + 350 * i / 32 * 0.5)
        t = math.sin(math.pi * i / 32)
        outer.append(c + r * math.cos(a) * size + u * math.sin(a) * size)
        inner.append(c + r * math.cos(a) * size * (1 - 0.42 * t) + u * (math.sin(a) * size * (1 - 0.42 * t)))
    f.grid(name, [outer, inner], f.mat(GOLD, gloss=0.9), weights, 0.0004, loop=False, part=part)


# {
#   "責務": {"mantle_rows": "肩から背中へ垂れる薄いマントの格子を返す"},
#   "処理": ["肩を回る角度を後ろ側に取る", "下へ行くほど広げて深いひだを付ける", "下の服より外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の BVH 木"},
#   "戻り値": {"rows": "上から下の格子"}
# }
def mantle_rows(f, tree):
    rows, reach = [], [0.0] * 73
    for j in range(49):
        t = j / 48
        z = f.z(1.405) - (f.z(1.405) - f.z(0.40)) * t
        row = []
        for i in range(73):
            u = i / 36 - 1
            a = math.pi + u * (1.15 - 0.12 * math.sin(math.pi * min(t * 2, 1.0)))
            d = Vector((math.sin(a), math.cos(a), 0))
            base = 0.082 + 0.026 * abs(math.sin(a)) + 0.29 * t ** 0.62
            fold = math.sin(u * 16 + 1.3 * math.sin(u * 5)) * 0.022 * t ** 0.7
            hit = f._ray(tree, Vector((0, f.cy, z)), d, 0.6) or 0.0
            reach[i] = max(reach[i], hit + 0.008)
            r = max(base + fold, reach[i] + max(fold, 0.0) * 0.5)
            row.append(Vector((0, f.cy, z + 0.020 * t * abs(u) ** 2)) + d * r)
        rows.append(row)
    return rows


# {
#   "責務": {"sheer": "材質を透ける布にする"},
#   "処理": ["発光の出力に透明を混ぜる"],
#   "引数": {"m": "元の材質", "alpha": "残す濃さ", "name": "新しい材質の名前"},
#   "戻り値": {"m": "透ける材質"}
# }
def sheer(m, alpha, name):
    new = m.copy()
    new.name = name
    nt = new.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = alpha
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(src, mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return new


# {
#   "責務": {"mantle": "紫の薄いマントを金の縁付きで作る"},
#   "処理": ["格子を作って透ける材質を張る", "両端と裾に金の線を通す", "裾に小さな星を散らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"rows": "格子"}
# }
def mantle(f):
    # 素の姿勢では袖が真横に伸びているので、袖は当たりの対象にしない
    under = P.objs(f, "body", "skirt", "hem", "sash", "strap", "collar")
    rows = mantle_rows(f, P.W.surface_tree(under))
    m = sheer(P.cloth(f, "satin", PURPLE), 0.70, f.prefix + "_sheer")
    ob = f.grid("mantle", rows, m, "all", 0, loop=False, part="hood")
    ob["wm_sheer"] = True
    for line in ([r[0] for r in rows], [r[-1] for r in rows], rows[-1]):
        gold_line(f, "mantle_edge", line, 0.0032, "all", False, "trim")
    for i in range(6, 73, 12):
        for j, size in ((42, 0.016), (33, 0.009)):
            p = rows[j][i + (6 if j == 33 and i < 66 else 0)]
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            star(f, "mantle_star", p + out * 0.002, out, size, "all")
    return rows


# {
#   "責務": {"mantle_clasps": "マントを肩で留める宝石と、胸の前の金の鎖を作る"},
#   "処理": ["左右の肩の前に金の星と宝石を置く", "たるむ鎖を2本渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "マントの格子"},
#   "戻り値": []
# }
def mantle_clasps(f, rows):
    put = P.C.drape(f, P.objs(f, "body", "collar"))
    ends = []
    for s in (1, -1):
        p = put(Vector((s * 0.084, 0.3, f.z(1.350))), 0.008)
        star(f, "clasp_star", p, (s * 0.25, 1, 0.2), 0.026)
        P.gem(f, "clasp_gem", p + Vector((0, 0.004, 0)), 0.0090, GEM)
        start = min((rows[0][0], rows[0][-1]), key=lambda q: abs(q.x - s * 0.1))
        over = [put(Vector((s * 0.088, y, f.z(1.43))), 0.009) for y in (f.neck_y - 0.02, f.neck_y + 0.02)]
        gold_line(f, "clasp_strap", [start] + over + [p], 0.0042, "torso", False, "strap")
        ends.append(p)
    for sag, z_gap in ((0.028, 0.0085), (0.052, 0.0095)):
        pts = []
        for i in range(25):
            t = i / 24
            q = ends[0].lerp(ends[1], t) - Vector((0, 0, sag * math.sin(math.pi * t)))
            pts.append(put(Vector((q.x, 0.3, q.z)), z_gap))
        gold_line(f, "chain", pts, 0.0018, "torso", False, "strap")


# {
#   "責務": {"circlet": "金の額飾りを、三日月と宝石と薄い星付きで作る"},
#   "処理": ["髪の外に沿う弧へ帯を通す", "中央に三日月と宝石を置く", "左右に星を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def circlet(f):
    pts, dirs = P.head_arc(f, tilt=0.55, span=68, gap=0.007)
    head = lambda p: T.HEADW
    rows = [[p + d * 0.002 for p, d in zip(pts, dirs)],
            [p + d * 0.004 + Vector((0, 0, 0.011)) for p, d in zip(pts, dirs)]]
    f.grid("circlet", rows, f.mat(GOLD, gloss=0.9), head, 0.0004, loop=False, part="hat")
    mid = pts[24] + dirs[24] * 0.008
    crescent(f, "circlet_moon", mid + Vector((0, 0, 0.030)), dirs[24], 0.028, head, "hat")
    P.gem(f, "circlet_gem", mid + Vector((0, 0, 0.004)), 0.0085, GEM, head, dirs[24])
    for i, size in ((9, 0.015), (16, 0.020), (32, 0.020), (39, 0.015)):
        star(f, "circlet_star", pts[i] + dirs[i] * 0.006 + Vector((0, 0, 0.022)), dirs[i], size, head, part="hat")


# {
#   "責務": {"legwear": "黒紫の靴下と、金縁のブーツを作る"},
#   "処理": ["靴下", "靴", "筒を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    T.socks(f, (58, 40, 86), top_z=0.70, band=GOLD, ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=BLACK, sole_color=(40, 30, 48), style="loafer", accent=GOLD, sole_h=0.034, gloss=0.2)
    P.boot_shafts(f, 0.40, BLACK, GOLD)


# {
#   "責務": {"upper_wear": "身頃と飾りを作る"},
#   "処理": ["身頃", "金の縁取り", "背中の編み上げ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    top = bodice(f)
    bodice_gold(f, top)
    P.back_lacing(f, top, 1.11, 1.33, 0.028, GOLD)


# {
#   "責務": {"lower_wear": "スカートと腰まわりを作る"},
#   "処理": ["長いスカート", "尖った重ね布", "腰帯"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def lower_wear(f):
    bell = long_skirt(f)
    over_petals(f, bell)
    belt(f, bell)


# {
#   "責務": {"build": "星月の黒金ドレスを組み立てる"},
#   "処理": ["上半身", "下半身", "脚", "マントと留め具", "額飾り", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    upper_wear(f)
    lower_wear(f)
    legwear(f)
    mantle_clasps(f, mantle(f))
    circlet(f)
    P.finish(f)
