# 水色ジャージのエプロン (preset_jersey_apron) 専用の部品。肩ひも、胸の飾り、腰の編み上げ、脇のリボン。
# ファイル名が _ で始まるので一覧には出ない。
import math
import os
import sys

from mathutils import Vector

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F

# 肩ひもが前から肩の丸みへ移る高さ (基準の体の m)
SHOULDER_Z = 1.33


# {
#   "責務": {"hit": "軸の点から指定の向きに見た、いちばん外側の面の点と法線を返す"},
#   "処理": ["外から内へ光線を当てる", "法線を外向きにそろえる"],
#   "引数": {"tree": "当てる先の BVH 木", "c": "軸の点", "d": "外向きの単位ベクトル"},
#   "戻り値": {"hit": "(点, 外向き法線)。当たらなければ None"}
# }
def hit(tree, c, d):
    p, n = tree.ray_cast(c + d * 0.6, -d, 0.6)[:2]
    if p is None:
        return None
    return p, n if n.dot(d) > 0 else -n


# {
#   "責務": {"strap_line": "帯の上端の前から肩を越えて背中の帯まで、服の表面の上の線を作る"},
#   "処理": ["前面を下から上へ測る", "肩の上を半円で測る", "背面を上から下へ測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の BVH 木", "x0": "下端の左右位置", "x1": "肩の上の左右位置", "z0": "下端の基準の高さ", "gap": "浮き"},
#   "戻り値": {"pts": "前の下端から後ろの下端までの点列"}
# }
def strap_line(f, tree, x0, x1, z0, gap):
    low, high = f.z(z0), f.z(SHOULDER_Z)
    rise = [(i / 40, low + (high - low) * i / 40) for i in range(40)]
    rays = [(x0 + (x1 - x0) * t, Vector((0, f.cy, z)), Vector((0, 1, 0))) for t, z in rise]
    rays += [(x1, Vector((0, f.neck_y, high)), Vector((0, math.cos(a), math.sin(a))))
             for a in (math.pi * k / 24 for k in range(25))]
    rays += [(x0 + (x1 - x0) * t, Vector((0, f.cy, z)), Vector((0, -1, 0))) for t, z in reversed(rise)]
    pts = []
    for x, c, d in rays:
        h = hit(tree, c + Vector((x, 0, 0)), d)
        if h:
            pts.append(h[0] + h[1] * gap)
    return pts


# {
#   "責務": {"apron_strap": "服の表面に乗る幅のある肩ひもを作る"},
#   "処理": ["幅方向の5列をそれぞれ表面に沿わせる", "線をならして帯を張る", "両端の縫い目を入れる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "width": "幅", "z0": "下端の基準の高さ", "look": "(布の種類, 色, 縁の色)"},
#   "戻り値": {"rows": "内側から外側へ並ぶ5列の点列"}
# }
def apron_strap(f, s, width, z0, look):
    tree = P.W.surface_tree(P.objs(f, "body", "sash", "collar"))
    rows = []
    for i in range(5):
        dx = (i / 4 - 0.5) * width
        line = strap_line(f, tree, s * (0.064 + dx), s * (0.076 + dx), z0, 0.0042)
        rows.append(P.W.smooth_points(line, 2))
    side = "R" if s > 0 else "L"
    f.grid("apron_strap_" + side, rows, P.cloth(f, look[0], look[1]), "torso", 0.0006, loop=False, part="apron")
    for edge in (rows[0], rows[-1]):
        P.trim(f, "apron_strapseam_" + side, edge, 0.0010, look[2], "torso", part="apron")
    return rows


# {
#   "責務": {"apron_strap_frill": "肩ひもの外側に、前後とも大きなフリルを付ける"},
#   "処理": ["胸の下より上の外側の点を取る", "両端を細くしたフリルを外へ開く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "rows": "肩ひもの点列", "width": "いちばん広い幅", "look": "(布の種類, 色, 縁の色)"},
#   "戻り値": []
# }
def apron_strap_frill(f, s, rows, width, look):
    outer = max((rows[0], rows[-1]), key=lambda r: sum(p.x * s for p in r))
    path = [p for p in outer if p.z > f.z(1.16)]
    norms = [(p - Vector((0, f.cy, min(p.z, f.z(1.27))))).normalized() for p in path]
    path = [p + n * 0.0015 for p, n in zip(path, norms)]
    outs = [(Vector((s * 0.9, 0.0, 0.2)) + n * 0.45).normalized() for n in norms]
    size = lambda u: width * (0.22 + 0.78 * math.sin(math.pi * min(max(u, 0.0), 1.0)) ** 0.6)
    P.ruffle(f, "apron_strapfrill_" + ("R" if s > 0 else "L"), path, outs, norms, size, 20, look, "torso",
             depth=0.17, part="apron", lobe=0.09)


# {
#   "責務": {"strap_point": "肩ひもの前側で、指定の高さに近い中央の点と向きを返す"},
#   "処理": ["前側の半分から高さの近い点を選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "肩ひもの点列", "z": "基準の高さ"},
#   "戻り値": ["点", "正面の向き"]
# }
def strap_point(f, rows, z):
    mid = rows[len(rows) // 2]
    p = min(mid[:len(mid) // 2], key=lambda p: abs(p.z - f.z(z)))
    return p, Vector((p.x * 1.5, 1.0, 0.10)).normalized()


# {
#   "責務": {"strap_ribbon": "肩ひもの上に青いリボンを重ねる"},
#   "処理": ["ひもの点の少し手前に厚みのあるリボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "肩ひもの点列", "z": "基準の高さ", "size": "輪の長さ", "rgb": "色"},
#   "戻り値": []
# }
def strap_ribbon(f, rows, z, size, rgb):
    p, n = strap_point(f, rows, z)
    tree = P.W.surface_tree(P.objs(f, "body", "sash", "apron"))
    P.big_bow(f, "apron_ribbon", p + n * 0.007, n, size, P.cloth(f, "satin", rgb), "torso", tail=size * 1.2,
              tree=tree, part="apron")


# {
#   "責務": {"name_badge": "肩ひもに白い文字線の入ったハート形の名札を付ける"},
#   "処理": ["ハートを置く", "名前に見える2本の線を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "肩ひもの点列", "z": "基準の高さ", "size": "半幅", "rgb": "色"},
#   "戻り値": []
# }
def name_badge(f, rows, z, size, rgb):
    p, n = strap_point(f, rows, z)
    F.heart(f, "apron_badge", p + n * 0.006, n, size, rgb, "torso", part="apron")
    put = P.place(p + n * (0.006 + size * 0.66), n)
    for y, half in ((0.10, 0.55), (-0.22, 0.34)):
        line = [put(size * half * (k / 3 - 1), size * y, 0) for k in range(7)]
        f.tube("apron_badgeline", line, size * 0.055, f.mat((255, 244, 248)), "torso", part="apron")


# {
#   "責務": {"pet_toy": "肩ひもの下端から紐で下げる、携帯ゲーム機の形の飾りを作る"},
#   "処理": ["紐を下げる", "卵形の本体と画面とボタンを重ねる", "横にビーズの飾りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "x": "左右位置", "top": "紐の上端の基準の高さ", "z": "本体の中心の基準の高さ"},
#   "戻り値": []
# }
def pet_toy(f, x, top, z):
    tree = P.W.surface_tree(P.objs(f, "body", "sash", "apron", "skirt"))
    front = lambda px, pz, gap: hit(tree, Vector((px, f.cy, pz)), Vector((0, 1, 0)))[0] + Vector((0, gap, 0))
    zc = f.z(z)
    c = Vector((x, max(front(x + dx, zc + dz, 0.004).y for dx in (-0.016, 0.016) for dz in (-0.018, 0.018)), zc))
    for d in (-1, 1):
        cord = [front(x + d * 0.010, f.z(top), 0.004).lerp(c + Vector((0, 0.004, 0.017)), k / 8) for k in range(9)]
        f.tube("apron_toycord", cord, 0.0013, f.mat((74, 82, 120)), "torso", part="apron")
    toy_body(f, c)
    for k in range(4):
        bead = c + Vector((-0.022 - 0.008 * k, 0.003, 0.006 - 0.0015 * k))
        P.gem(f, "apron_toybead", bead, 0.0036, (238, 110, 150))


# {
#   "責務": {"toy_body": "携帯ゲーム機の本体・画面・ボタンを作る"},
#   "処理": ["丸い板を大きい順に重ねる", "下にボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "本体の中心"},
#   "戻り値": []
# }
def toy_body(f, c):
    # (部品名, 半径, 縦の比, 手前への浮き, 角の丸さ (小さいほど四角), 色)
    layers = (("shell", 0.017, 1.15, 0.0, 1.0, (160, 226, 226)), ("frame", 0.0110, 0.95, 0.006, 0.55, (246, 168, 196)),
              ("screen", 0.0078, 0.90, 0.0085, 0.30, (112, 122, 140)))
    for name, r, tall, lift, power, rgb in layers:
        ring = [(math.cos(a), math.sin(a)) for a in (2 * math.pi * i / 32 for i in range(32))]
        ring = [(math.copysign(abs(x) ** power, x), math.copysign(abs(y) ** power, y)) for x, y in ring]
        rows = [[c + Vector((r * k * x, lift + d, r * tall * k * y)) for x, y in ring]
                for k, d in ((1.0, 0.0), (0.96, 0.0030), (0.75, 0.0050), (0.02, 0.0056))]
        f.grid("apron_toy_" + name, rows, f.mat(rgb, gloss=0.5), "torso", 0.0004, part="apron")
    for k in (-1, 0, 1):
        f.button("apron_toybtn", c + Vector((k * 0.006, 0.0075, -0.0138)), Vector((0, 1, 0)), 0.0018,
                 f.mat((250, 214, 120), gloss=0.8), "torso", part="apron")


# {
#   "責務": {"waist_lacing": "腰帯の中央に、左右の縫い目で挟んだ青い編み上げを作る"},
#   "処理": ["交差するひもを帯の表面に通す", "左右に白い切り替えの縁を立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "ひもの色", "edge": "切り替えの色"},
#   "戻り値": []
# }
def waist_lacing(f, rgb, edge):
    band = P.objs(f, "sash")
    before = set(f.coll.objects)
    F.surface_lacing(f, band, 0.0, (1.088, 1.069, 1.050, 1.034), 0.020, rgb, gap=0.0030)
    for o in set(f.coll.objects) - before:
        o["part"] = "apron"
    tree = P.W.surface_tree(band)
    for x in (-0.029, 0.029):
        hits = [hit(tree, Vector((x, f.cy, f.z(1.033 + 0.060 * k / 10))), Vector((0, 1, 0))) for k in range(11)]
        line = [h[0] + h[1] * 0.0024 for h in hits if h]
        P.trim(f, "apron_lacingedge", line, 0.0030, edge, "torso", part="apron")


# {
#   "責務": {"side_point": "スカートの脇で、指定の角度と高さの表面の点と向きを返す"},
#   "処理": ["胴の軸から水平に外の面を測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木", "s": "左右の向き", "deg": "正面からの角度", "z": "基準の高さ", "gap": "浮き"},
#   "戻り値": ["点", "胴の軸からの水平な向き"]
# }
def side_point(f, tree, s, deg, z, gap):
    a = math.radians(deg)
    d = Vector((s * math.sin(a), math.cos(a), 0))
    return hit(tree, Vector((0, f.cy, f.z(z))), d)[0] + d * gap, d


# {
#   "責務": {"side_panel": "脇の編み上げの下に敷く、濃い水色の当て布と縁を作る"},
#   "処理": ["角度と高さの格子をスカートに沿わせる", "左右の端に白い縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木", "s": "左右の向き", "deg": "中心の角度", "z0": "上端", "z1": "下端", "rgb": "布の色", "edge": "縁の色"},
#   "戻り値": []
# }
def side_panel(f, tree, s, deg, z0, z1, rgb, edge):
    rows = [[side_point(f, tree, s, deg + 9 * (i / 3 - 1), z0 + (z1 - z0) * j / 14, 0.0040)[0] for i in range(7)]
            for j in range(15)]
    f.grid("skirt_sidepanel", rows, f.mat(rgb), f.skirt_weights, 0.0006, loop=False, part="hip", hang=True)
    for i in (0, -1):
        P.trim(f, "skirt_sideedge", [r[i] for r in rows], 0.0022, edge, f.skirt_weights, part="hip", hang=True)


# {
#   "責務": {"side_lacing": "脇の当て布の上に交差する編み上げひもを通す"},
#   "処理": ["段ごとに斜めの2本を表面へ載せる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木", "s": "左右の向き", "deg": "中心の角度", "zs": "段の基準の高さ", "rgb": "色"},
#   "戻り値": []
# }
def side_lacing(f, tree, s, deg, zs, rgb):
    for a, b in zip(zs, zs[1:]):
        for d in (1, -1):
            pts = [side_point(f, tree, s, deg + d * 7 * (1 - t / 4), a + (b - a) * t / 8, 0.0068)[0]
                   for t in range(9)]
            f.tube("skirt_sidelacing", pts, 0.0022, f.mat(rgb), f.skirt_weights, part="hip", hang=True)


# {
#   "責務": {"side_ribbon": "脇の編み上げの下端に、外へ張り出す大きなリボンを付ける"},
#   "処理": ["スカートの表面から浮かせて置く", "垂れはスカートの外を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木", "s": "左右の向き", "deg": "角度", "z": "基準の高さ", "size": "輪の長さ", "rgb": "色"},
#   "戻り値": []
# }
def side_ribbon(f, tree, s, deg, z, size, rgb):
    p, d = side_point(f, tree, s, deg, z, 0.016)
    # 正面からもリボンの面が見えるように、向きを少し前へ寄せる
    n = (d + Vector((0, 1.1, 0))).normalized()
    P.big_bow(f, "skirt_sidebow", p, n, size, P.cloth(f, "satin", rgb), f.skirt_weights, tail=size * 1.8,
              tree=tree, part="hip", hang=True)


# {
#   "責務": {"cuff_lines": "ジャージの袖口のリブの表面に白い二本線を巻く"},
#   "処理": ["金の留めボタンと隠れていた線を外す", "袖口の外側を一周測って線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "線の色"},
#   "戻り値": []
# }
def cuff_lines(f, rgb):
    F.drop(f, "jersey_cuffbtn")
    for s, side in ((1, "R"), (-1, "L")):
        cuff = [o for o in P.objs(f, "cuff_" + side)]
        tree = P.W.surface_tree(cuff)
        verts = [v.co for o in cuff for v in o.data.vertices]
        lo, hi = min(v.x * s for v in verts), max(v.x * s for v in verts)
        mid = Vector((0, (min(v.y for v in verts) + max(v.y for v in verts)) / 2,
                      (min(v.z for v in verts) + max(v.z for v in verts)) / 2))
        for k in (0.36, 0.64):
            c = mid + Vector((s * (lo + (hi - lo) * k), 0, 0))
            hits = [hit(tree, c, Vector((0, math.sin(a), math.cos(a)))) for a in
                    (2 * math.pi * i / 48 for i in range(48))]
            ring = [h[0] + h[1] * 0.0018 for h in hits if h]
            f.tube("cuffline", ring, 0.0022, f.mat(rgb), "arm", closed=True, part="cuff_" + side)
