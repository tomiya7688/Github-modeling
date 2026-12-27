# 衣装の型: 黒茶のケープと白いもこもこ縁、段フリルスカート、ヘッドドレス、柄タイツ、厚底靴、日傘。
"""黒茶のケープのゴシック服。胸元は閉じている。日傘は閉じた状態で右手に持つ。"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P

NAME = "黒茶ケープのゴシック服"
ORDER = 221
DARK, DARK_EDGE, DEEP = (78, 58, 66), (122, 96, 104), (50, 36, 44)
WHITE, WHITE_EDGE = (252, 248, 250), (212, 202, 214)
AMETHYST = (158, 108, 190)
WHITE_LOOK = ("cotton", WHITE, WHITE_EDGE)


# {
#   "責務": {"bodice": "黒茶の長袖の身頃を作る"},
#   "処理": ["型の上着を立ち襟で作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    return P.bridge_top(f, T.top(f, DARK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.038, drape=0.8,
                                 sleeve_loose=0.016, placket=False, stitch=DARK_EDGE))


# {
#   "責務": {"front_panel": "胸元を閉じる白い飾り前身頃を、縦のひだ付きで作る"},
#   "処理": ["体の前に沿う格子を作る", "縦のひだを浮き沈みで付ける", "両脇にフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def front_panel(f, top):
    rows = []
    for j in range(25):
        z = f.z(1.325 - (1.325 - 1.068) * j / 24)
        half = 0.030 + 0.018 * math.sin(math.pi * min(j / 16, 1) / 2)
        row = []
        for i in range(21):
            u = i / 10 - 1
            gap = 0.0042 + 0.0022 * max(0.0, math.cos(u * 11)) * (1 - abs(u) ** 4)
            row.append(f.surface(top, u * half, z, gap=gap))
        if all(row):
            rows.append(row)
    f.grid("panel", rows, P.cloth(f, "cotton", WHITE), "torso", 0.0007, loop=False, part="body")
    for s in (1, -1):
        path = [r[0 if s < 0 else -1] for r in rows]
        P.ruffle(f, "panel_frill_%d" % s, path, [Vector((s, 0.25, -0.2))] * len(path),
                   [Vector((0, 1, 0))] * len(path), 0.018, 13, WHITE_LOOK, "torso", depth=0.2, part="body", lobe=0.1)


# {
#   "責務": {"panel_ribbons": "飾り前身頃に黒いリボンの帯とボタンを重ねる"},
#   "処理": ["胸の下を横切る帯を2本通す", "下にボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def panel_ribbons(f, top):
    for z in (1.225, 1.160):
        path = P.on_body(f, top, [(-0.060, z + 0.008), (0.0, z - 0.006), (0.060, z + 0.008)], 0.0095)
        P.trim(f, "panel_band", path, 0.0042, DEEP, part="strap")
    P.C.buttons(f, top, 0.0, (1.195, 1.130, 1.100), 0.0065, DEEP, gap=0.009)


# {
#   "責務": {"sleeve_lacing": "袖の前にひもを交差させ、手首に縞の白いフリルを付ける"},
#   "処理": ["前腕の表面にひもを交差させる", "上下をリボンで結ぶ", "白いフリルの袖口と黒い帯を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def sleeve_lacing(f):
    for s, side in ((1, "R"), (-1, "L")):
        sl = next(o for o in P.objs(f, "sleeve_" + side) if "_sleeve" in o.name)
        z, x0, x1 = f.z(1.368), f.x(0.385), f.x(0.480)
        for d in (1, -1):
            pts = [f.surface(sl, s * (x0 + (x1 - x0) * i / 24), z + d * 0.014 * math.cos(math.pi * i / 6), gap=0.0035)
                   for i in range(25)]
            P.trim(f, "sleeve_lace", [p for p in pts if p], 0.0022, DEEP, "arm", part="sleeve_" + side)
    P.cuff_ruffle(f, 0.040, WHITE_LOOK, flare=0.75, name="cuff_white")
    P.cuff_ruffle(f, 0.022, ("cotton", DARK, DARK_EDGE), flare=0.62, back=0.022, name="cuff_dark")


# {
#   "責務": {"cape": "前が開く短いケープと、白いもこもこの縁を作る"},
#   "処理": ["ひだのあるケープの格子を張る", "裾と前端にもこもこを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"rows": "首から裾の格子"}
# }
def cape(f):
    rows = P.cape_rows(f, (0.196, 0.130), (0.105, 0.178), (0.06, 0.34), wave=(13, 0.05))
    f.grid("cape", rows, P.cloth(f, "satin", DARK), "all", 0.0009, loop=False, part="other")
    P.trim(f, "cape_line", rows[-3], 0.0018, DARK_EDGE, "all")
    P.fluff(f, "cape_fur", [p + Vector((0, 0, -0.004)) for p in rows[-1]], 0.0125, WHITE, "all")
    for i in (0, -1):
        P.fluff(f, "cape_fur_front", [r[i] for r in rows[9:]], 0.0095, WHITE, "all")
    return rows


# {
#   "責務": {"cape_collar": "ケープの上に重ねる、白いフリル縁の襟を作る"},
#   "処理": ["ケープの上の方を少し浮かせて襟にする", "縁にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": []
# }
def cape_collar(f, rows):
    top = []
    for j in range(10):
        row = []
        for p in rows[j]:
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            row.append(p + out * 0.005 + Vector((0, 0, 0.007)))
        top.append(row)
    f.grid("capecollar", top, P.cloth(f, "satin", DEEP), "all", 0.0008, loop=False, part="collar")
    end = top[-1]
    outs = [(a - b).normalized() for a, b in zip(end, top[-3])]
    norms = [Vector((p.x, p.y - f.cy, 0.6)).normalized() for p in end]
    P.ruffle(f, "capecollar_frill", end, outs, norms, 0.022, 26, WHITE_LOOK, "all", depth=0.16, part="collar",
               lobe=0.1)


# {
#   "責務": {"brooch": "首元の縞リボンと紫の石のブローチを付ける"},
#   "処理": ["前の首元にリボンを結ぶ", "中央に金の台座と石を置く", "下にしずくを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": []
# }
def brooch(f, rows):
    y = max(rows[6][0].y, rows[6][-1].y) + 0.012
    c = Vector((0, y, f.z(1.352)))
    tree = P.W.surface_tree([o for o in P.objs(f, "body", "other") if o.name.endswith(("_body", "_panel", "_cape"))])
    P.big_bow(f, "neckbow", c, (0, 1, 0.1), 0.050, P.cloth(f, "satin", DEEP), "torso", tail=0.095, tree=tree,
              part="collar")
    for x in (-0.030, 0.030):
        P.trim(f, "neckbow_stripe", [c + Vector((x, 0.0185, -0.012)), c + Vector((x * 1.04, 0.0185, 0.014))],
               0.0022, WHITE, part="collar")
    P.gem(f, "brooch", c + Vector((0, 0.019, 0.001)), 0.0115, AMETHYST)
    P.gem(f, "brooch_drop", c + Vector((0, 0.017, -0.024)), 0.0045, AMETHYST)


# {
#   "責務": {"skirt_base": "黒茶の土台スカートと裾の白いフリルを作る"},
#   "処理": ["土台を張る", "裾に白いフリルを2段付ける", "裾の上にレースを通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def skirt_base(f):
    bell = P.skirt_bell(f, 1.055, 0.735, 0.262, 0.218, power=0.72)
    P.skirt_tier(f, "skirt_base", bell, (0.0, 1.0), P.cloth(f, "cotton", DARK), DARK_EDGE, wave=(16, 0.006))
    ring, outs = bell(0.93)
    P.ring_frill(f, "white_low", ring, outs, 0.058, WHITE_LOOK, 24, spread=0.52, lift=0.006)
    ring, outs = bell(0.80)
    P.lace_ring(f, "base_lace", ring, outs, 0.022, WHITE, spread=0.2, lift=0.006)
    return bell


# {
#   "責務": {"front_tiers": "スカートの前に白い段フリルを3段重ねる"},
#   "処理": ["下の段から順に、前の範囲だけの段を張る", "段の裾にフリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def front_tiers(f, bell):
    ids = range(-19, 20)
    for k, (span, lift) in enumerate((((0.55, 0.84), 0.017), ((0.30, 0.62), 0.023), ((0.02, 0.38), 0.029))):
        rows = P.tier_rows(bell, span, lift, (20, 0.006), "front_tier%d" % k, f.cy)
        cut = [[r[i % P.N] for i in ids] for r in rows]
        f.grid("front_tier%d" % k, cut, P.cloth(f, "cotton", WHITE), f.skirt_weights, 0.0008, loop=False, part="hem",
               hang=True)
        P.ring_frill(f, "front_frill%d" % k, rows[-1], bell(span[1])[1], 0.026, WHITE_LOOK, 8, spread=0.5,
                     lift=0.001, sector=ids)


# {
#   "責務": {"overskirt": "前が開いた黒茶の上スカートと、もこもこの縁を作る"},
#   "処理": ["前を除いた範囲の格子を張る", "裾と前端にもこもこを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": {"rows": "上スカートの格子"}
# }
def overskirt(f, bell):
    full = P.tier_rows(bell, (0.0, 0.66), 0.040, (10, 0.010), "overskirt", f.cy)
    cut = [16 + int(7 * j / 32) for j in range(33)]
    rows = [[r[(c + (P.N - 2 * c) * i // 120) % P.N] for i in range(121)] for r, c in zip(full, cut)]
    f.grid("overskirt", rows, P.cloth(f, "cotton", DARK), f.skirt_weights, 0.0009, loop=False, part="skirt", hang=True)
    P.fluff(f, "over_fur", rows[-1], 0.0125, WHITE, f.skirt_weights, part="hem", hang=True)
    for i in (0, -1):
        P.fluff(f, "over_fur_front", [r[i] for r in rows[5:]], 0.0085, WHITE, f.skirt_weights, part="hem", hang=True)
    return rows


# {
#   "責務": {"skirt_bows": "上スカートの脇に小さなリボンを留める"},
#   "処理": ["左右の脇の表面にリボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "上スカートの格子"},
#   "戻り値": []
# }
def skirt_bows(f, rows):
    for i in (24, 96):
        p = rows[22][i]
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        P.big_bow(f, "sidebow", p + out * 0.010, out + Vector((0, 0, 0.25)), 0.036, P.cloth(f, "satin", DEEP),
                  f.skirt_weights, tail=0.075, part="hem", hang=True)


# {
#   "責務": {"waist": "腰帯と、前のリボンとレースの垂れを作る"},
#   "処理": ["帯を張る", "前にリボンを結ぶ", "垂れに白いレースの筋を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def waist(f, bell):
    rows = P.waist_belt(f, "waistband", bell, 1.098, P.cloth(f, "satin", DEEP), WHITE_EDGE)
    c = max(rows[1], key=lambda p: p.y)
    c = Vector((0, c.y + 0.012, c.z))
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    tails = P.big_bow(f, "waistbow", c, (0, 1, 0.1), 0.068, P.cloth(f, "satin", DEEP), f.skirt_weights, tail=0.19,
                      tree=tree, part="sash", hang=True)
    for t in tails:
        line = [P.W.outside(f, tree, r[4], 0.013) for r in t]
        P.trim(f, "waist_lace", line, 0.0030, WHITE, f.skirt_weights, part="sash", hang=True)


# {
#   "責務": {"tights_image": "薄手の茶のタイツに、外側のバラのレース柄を描いた画像を返す"},
#   "処理": ["地の色に前の明るさを付ける", "波打つつるを描く", "花と葉を並べる"],
#   "引数": {"name": "画像名"},
#   "戻り値": {"img": "画像 (横は脚の一周、縦は足先から上)"}
# }
def tights_image(name):
    W_, H = 512, 1024
    u, v = np.meshgrid((np.arange(W_) + 0.5) / W_ - 0.5, (np.arange(H) + 0.5) / H)
    base = np.array((112, 86, 92), np.float32) / 255
    deep = np.array((48, 32, 40), np.float32) / 255
    # 正面は肌が透けて明るく、輪郭側は糸が重なって濃い
    sheer = np.clip(np.cos((u + 0.16) * 2 * np.pi), 0, 1) ** 2
    rgb = base + sheer[..., None] * np.array((0.13, 0.09, 0.08), np.float32)
    x, y = u * 0.27, v * 0.90                           # 脚の周と高さのおよその実寸 (m)
    cx = 0.045 + 0.007 * np.sin(y * 52)
    ink = np.abs(x - cx) < 0.0016
    rng = random.Random(name)
    for k in range(17):
        yy = 0.06 + k * 0.047
        px = 0.045 + 0.007 * math.sin(yy * 52) + rng.uniform(-0.006, 0.006)
        r = np.hypot(x - px, y - yy)
        a = np.arctan2(y - yy, x - px)
        ink |= (r < 0.0125 * (1 + 0.22 * np.cos(5 * a + k))) & ~((r > 0.0045) & (r < 0.0072))
        for s in (-1, 1):
            ink |= (((x - px - s * 0.014) / 0.008) ** 2 + ((y - yy - 0.022 + s * 0.006) / 0.0045) ** 2) < 1
    rgb[ink] = deep
    img = bpy.data.images.new(name, W_, H, alpha=True)
    img.pixels.foreach_set(np.dstack([rgb, np.ones((H, W_))]).astype(np.float32).ravel())
    img.pack()
    return img


# {
#   "責務": {"leg_uv": "タイツに脚の周と高さの UV を付ける"},
#   "処理": ["脚の中心からの角度を横、高さを縦にする", "つなぎ目は内側に置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "タイツ", "s": "左右", "top": "はき口の高さ"},
#   "戻り値": []
# }
def leg_uv(f, ob, s, top):
    layer = ob.data.uv_layers.get("outfit_uv") or ob.data.uv_layers.new(name="outfit_uv")
    layer.active_render = True
    centers = {}
    for poly in ob.data.polygons:
        us = []
        for li in poly.loop_indices:
            co = ob.data.vertices[ob.data.loops[li].vertex_index].co
            k = int(co.z / 0.03)
            if k not in centers:
                centers[k] = P.leg_ring(f, s, (k + 0.5) * 0.03, 0.0, n=12)[1]
            c = centers[k]
            us.append((math.atan2(s * (co.x - c.x), co.y - c.y) / (2 * math.pi) + 0.25, co.z / top, li))
        wrap = max(a for a, _, _ in us) - min(a for a, _, _ in us) > 0.5
        for a, b, li in us:
            a = a - 1 if wrap and a > 0.25 else a
            layer.data[li].uv = ((a + 0.25) % 2.0 if not wrap else a + 0.25, b)


# {
#   "責務": {"tights": "バラの柄の薄手タイツを履かせる"},
#   "処理": ["型の靴下を腰まで作る", "脚の UV を付ける", "柄の材質に差し替える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def tights(f):
    T.socks(f, (104, 80, 86), top_z=0.90, ease=0.0032)
    P.weld_socks(f)
    top = f.z(0.90)
    for s, side in ((1, "R"), (-1, "L")):
        ob = next(o for o in P.objs(f, "socks_" + side))
        leg_uv(f, ob, s, top)
        m = f.V.toon("%s_tights" % f.prefix, tights_image(f.prefix + "_tights_img"), shadow=(0.78, 0.66, 0.80),
                     lit_range=(-0.02, 0.30))
        ob.data.materials[0] = m
        ob.data.materials[1] = m


# {
#   "責務": {"footwear": "白いフリルの短い靴下と、厚底のストラップ靴を作る"},
#   "処理": ["靴下とはき口のレース", "厚底靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def footwear(f):
    T.socks(f, WHITE, top_z=0.155, ease=0.0042, name="anklet")
    T.sock_trim(f, lace=WHITE, top_z=0.155, name="anklet")
    P.tuck_feet(f, 0.0034, 0.108)
    T.shoes(f, color=(66, 46, 54), sole_color=(44, 30, 38), style="strap", accent=(96, 72, 82), sole_h=0.052,
            gloss=0.35)
    for s in (1, -1):
        toe = [v.co for o in P.objs(f, "shoes_R" if s > 0 else "shoes_L") for v in o.data.vertices]
        front = max(toe, key=lambda p: p.y)
        P.C.pom(f, "shoe_pom", Vector((s * f.leg_x[2], front.y - 0.028, f.z(0.092))), 0.011, WHITE,
                "R" if s > 0 else "L")


# {
#   "責務": {"parasol_frame": "右手に持つ日傘の軸の向きと、握る位置を返す"},
#   "処理": ["手の骨の少し下を握りにする", "腕の先へ伸びる向きと直交する2軸を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": ["握りの位置", "軸の向き", "直交軸1", "直交軸2"]
# }
def parasol_frame(f):
    grip = f.arm.data.bones["J_Bip_R_Hand"].head_local + Vector((0.052, 0.008, -0.026))
    axis = Vector((1.0, 0.10, -0.04)).normalized()
    u = axis.orthogonal().normalized()
    return grip, axis, u, axis.cross(u)


# {
#   "責務": {"parasol_canopy": "たたんだ傘の布を、縦のひだと白いレース縁付きで作る"},
#   "処理": ["軸に沿う紡錘形に深いひだを付ける", "手元側の縁にフリルを付ける", "布を留める帯とリボンを巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def parasol_canopy(f):
    grip, axis, u, v = parasol_frame(f)
    hand = lambda p: {"J_Bip_R_Hand": 1.0}

    # {
    #   "責務": {"ring": "軸の上の1か所の輪を返す"},
    #   "処理": ["ひだの深さを角度で揺らす"],
    #   "引数": {"s": "握りからの距離", "r": "半径", "fold": "ひだの深さの比"},
    #   "戻り値": {"points": "輪の点"}
    # }
    def ring(s, r, fold):
        return [grip + axis * s + (u * math.cos(a) + v * math.sin(a)) * r * (1 + fold * math.sin(9 * a + s * 9))
                for a in (2 * math.pi * i / 72 for i in range(72))]

    shape = ((0.115, 0.030, 0.30), (0.16, 0.043, 0.34), (0.26, 0.040, 0.30), (0.40, 0.031, 0.26),
             (0.54, 0.018, 0.18), (0.63, 0.006, 0.05))
    f.grid("parasol", [ring(*q) for q in shape], P.cloth(f, "satin", (132, 110, 128)), hand, 0.0009, part="other")
    lace = ring(0.118, 0.031, 0.30)
    outs = [(p - (grip + axis * 0.118)).normalized() for p in lace]
    f.frill("parasol_lace", lace, [o * 0.4 - axis for o in outs], outs, 0.030, None, hand, pleats=18, lace=WHITE)
    band = ring(0.37, 0.042, 0.02)
    f.tube("parasol_tie", band, 0.0045, f.mat(DEEP), hand, closed=True)
    top = max(band, key=lambda p: p.y)
    P.big_bow(f, "parasol_bow", top + Vector((0, 0.006, 0)), (0, 1, 0), 0.026, P.cloth(f, "satin", DEEP), hand,
              tail=0.045)


# {
#   "責務": {"parasol_handle": "傘の軸と曲がった持ち手、先の石突きを作る"},
#   "処理": ["握りの手前を下へ曲げた管にする", "軸を通す", "石突きを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def parasol_handle(f):
    grip, axis, _, _ = parasol_frame(f)
    hand = lambda p: {"J_Bip_R_Hand": 1.0}
    down = Vector((0, 0, -1))
    hook = [grip - axis * (0.040 + 0.026 * math.sin(a)) + down * 0.026 * (1 - math.cos(a))
            for a in (math.pi * 1.15 * i / 14 for i in range(15))]
    f.tube("parasol_hook", hook[::-1] + [grip], 0.0068, f.mat((92, 64, 62), gloss=0.6), hand)
    f.tube("parasol_shaft", [grip - axis * 0.01, grip + axis * 0.66], 0.0042, f.mat(P.GOLD, gloss=0.8), hand)
    f.tube("parasol_tip", [grip + axis * 0.63, grip + axis * 0.70], 0.0058, f.mat(DEEP, gloss=0.6), hand)


# {
#   "責務": {"upper_wear": "身頃とケープまわりを作る"},
#   "処理": ["身頃", "飾り前身頃", "袖の飾り", "背中の編み上げ", "ケープと襟とブローチ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    top = bodice(f)
    front_panel(f, top)
    panel_ribbons(f, top)
    sleeve_lacing(f)
    P.back_lacing(f, top, 1.11, 1.30, 0.030, DEEP)
    rows = cape(f)
    cape_collar(f, rows)
    brooch(f, rows)


# {
#   "責務": {"lower_wear": "スカートと腰まわりを作る"},
#   "処理": ["土台", "前の段フリル", "上スカートと脇のリボン", "腰帯"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def lower_wear(f):
    bell = skirt_base(f)
    front_tiers(f, bell)
    skirt_bows(f, overskirt(f, bell))
    waist(f, bell)


# {
#   "責務": {"build": "黒茶ケープのゴシック服を組み立てる"},
#   "処理": ["上半身", "下半身", "タイツと靴", "頭飾りと日傘", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    upper_wear(f)
    lower_wear(f)
    tights(f)
    footwear(f)
    P.headdress(f, WHITE_LOOK, DARK, DEEP, pompom=WHITE)
    parasol_canopy(f)
    parasol_handle(f)
    P.finish(f)
