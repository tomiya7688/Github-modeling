# 参考画像プリセット: 猫耳フードのもこもこパーカーワンピース、ポンポン、白ニーソ、もこもこブーツ。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _outing_parts as P

NAME = "猫耳もこもこパーカーワンピ"
ORDER = 302
WHITE, ICE, BLUE, PINK = (249, 248, 254), (196, 216, 248), (148, 176, 232), (248, 196, 214)


# {
#   "責務": {"parka": "ふわっとしたパーカーワンピースの身頃と裾を作る"},
#   "処理": ["太もも中ほどまでの裾を作る", "長いふくらみ袖の身頃を重ねる", "前の合わせの縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def parka(f):
    T.skirt(f, WHITE, length=0.29, waist_z=1.05, ease=0.012, flare=0.050, style="tight")
    body = T.top(f, WHITE, hem_z=0.93, sleeve=1.0, ease=0.026, collar="stand", neck=0.044, drape=0.2,
                 sleeve_loose=0.030, placket=False, stitch=(208, 212, 236), frill_color=ICE)
    front_trim(f)
    waist_seam(f)
    return body


# {
#   "責務": {"front_trim": "首から裾まで前の合わせに水色の波の帯を通す"},
#   "処理": ["身頃とスカートの前面に沿う左右の点を取る", "波打つ一枚の帯を二本張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def front_trim(f):
    lay = T.layer(f, C.pick(f, "body", "skirt", "hem"))
    low = min(v.co.z for o in C.pick(f, "hem") for v in o.data.vertices)
    top = f.z(1.34)
    for s in (1, -1):
        a, b = [], []
        for k in range(121):
            z = top + (low + 0.006 - top) * k / 120
            x = s * (0.014 + 0.003 * math.sin(k * 0.9))
            a.append(lay(Vector((x - 0.003, 0.3, z)), 0.0012))
            b.append(lay(Vector((x + 0.003, 0.3, z)), 0.0012))
        P.strip(f, "front_braid", a, b, f.mat(ICE), lambda p: f.skirt_weights(p), hang=True)


# {
#   "責務": {"waist_seam": "身頃と裾の境目に水色の切り替えの帯を通し、隠れる裾の上側を消す"},
#   "処理": ["身頃の下端を一周する帯を張る", "身頃の内側に隠れるスカートの面を消す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def waist_seam(f):
    body = next(o for o in f.coll.objects if o.name.endswith("top_body"))
    low = min(v.co.z for v in body.data.vertices)
    pts, outs = C.ring_on(f, C.pick(f, "body", "skirt", "hem"), low + 0.012, 0.0012)
    under = [p - Vector((0, 0, 0.015)) for p in pts]
    f.grid("waist_seam", [pts, under], f.mat(ICE), C.skirt_w(f), 0, part="trim", hang=True)
    P.drop_above(next(o for o in f.coll.objects if o.name == f.prefix + "_skirt"), low + 0.02)


# {
#   "責務": {"hem_ruffle": "裾に水色のフリルを付ける"},
#   "処理": ["裾の高さの輪を求める", "波打つフリルと付け根の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hem_ruffle(f):
    low = min(v.co.z for o in C.pick(f, "hem") for v in o.data.vertices)
    pts, outs = C.ring_on(f, C.pick(f, "hem", "skirt"), low + 0.012, 0.002)
    w = C.skirt_w(f)
    cloth = f.cloth(ICE, (("gather", 34, 0.0, 0.5, 0.6),), size=(1024, 128))
    C.ruffle(f, "hemfrill", pts, outs, 0.028, cloth, f.mat(WHITE), w, 24, spread=0.25)
    f.tube("hem_seam", [p + o * 0.0015 for p, o in zip(pts, outs)], 0.0050, f.mat(WHITE), w, closed=True,
           part="hem", hang=True, line=0.0004)


# {
#   "責務": {"fluffy_ring": "毛のようにでこぼこした厚い縁を一周させる"},
#   "処理": ["経路に沿って太さを揺らした管を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "一周する点列", "r": "太さ", "rgb": "色", "weights": "ウェイトの取り方", "part": "部品の分類"},
#   "戻り値": []
# }
def fluffy_ring(f, name, pts, r, rgb, weights, part):
    n = len(pts)
    pts = f.V.resample(pts, 96, True)
    n = len(pts)
    center = sum(pts, Vector()) / n
    along = (pts[1] - pts[0]).cross(pts[n // 4] - center).normalized()
    rows = []
    for i, p in enumerate(pts):
        tang = (pts[(i + 1) % n] - pts[i - 1]).normalized()
        a = (p - center).normalized()
        b = tang.cross(a).normalized()
        row = []
        for k in range(16):
            th = 2 * math.pi * k / 16
            bump = 1 + 0.10 * math.sin(i * 1.3 + th * 3) + 0.07 * math.sin(i * 2.9 - th * 5)
            row.append(p + (a * math.cos(th) + b * math.sin(th)) * r * bump)
        rows.append(row)
    rows.append(rows[0])
    f.grid(name, rows, f.mat(rgb), weights, 0.0007, part=part)


# {
#   "責務": {"cuffs": "袖先にもこもこのカフスを巻く"},
#   "処理": ["左右の袖先の断面を取る", "厚い縁を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cuffs(f):
    for s, side in ((1, "R"), (-1, "L")):
        sl = next((o for o in C.pick(f, "sleeve_" + side) if "_sleeve" in o.name), None)
        if sl is None:
            continue
        end = max(v.co.x * s for v in sl.data.vertices) - 0.008
        near = [v.co for v in sl.data.vertices if abs(v.co.x * s - end) < 0.009]
        c = sum(near, Vector()) / len(near)
        r = sum(math.hypot(p.y - c.y, p.z - c.z) for p in near) / len(near)
        ring = [Vector((s * end, c.y + math.cos(a) * r, c.z + math.sin(a) * r))
                for a in (2 * math.pi * i / 32 for i in range(32))]
        fluffy_ring(f, "cuff_" + side, ring, 0.014, WHITE, "arm", "cuff_" + side)


# {
#   "責務": {"cape_edge": "ケープの縁から内側への距離を返す"},
#   "処理": ["前は少し開き、前後は丸い裾、肩の先で終える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def cape_edge(f, p):
    x, z = abs(p.x), p.z
    low = f.z(1.255) + 1.6 * max(0.0, x - 0.08) ** 1.5
    gap = x - 0.004 - 0.16 * max(0.0, f.z(1.34) - z) if p.y > f.neck_y else 1.0
    return min(z - low, 0.175 - x, gap)


# {
#   "責務": {"capelet": "肩をおおう水色の短い一枚のケープを重ねる"},
#   "処理": ["身頃の面を写してケープの形に切り抜き、縁を白い面にする", "小さなリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def capelet(f, body):
    T.bridge_chest([body], f.z(1.19), f.z(1.32), f.cy)
    inside = lambda p: cape_edge(f, p)
    bands = ((0.0, 0.010, f.mat(WHITE)), (0.010, 1.0, f.mat(ICE)))
    P.shell_patch(f, "capelet", [body], inside, 0.002, bands)
    for s in (1, -1):
        C.bow_on(f, body, "cape_bow", s * 0.052, 1.292, 0.020, BLUE, gap=0.008, tail=0.9)


# {
#   "責務": {"chest_poms": "胸に垂れる二本のひもとぽんぽんを付ける"},
#   "処理": ["左右のひもを身頃に沿わせる", "先にぽんぽんを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def chest_poms(f):
    lay = T.layer(f, C.pick(f, "body", "collar", "trim"))
    for s, low in ((1, 1.150), (-1, 1.170)):
        pts = [lay(Vector((s * (0.018 + 0.030 * t), 0.3, f.z(1.335) + (f.z(low) - f.z(1.335)) * t)), 0.012)
               for t in (i / 10 for i in range(11))]
        f.tube("pomcord", pts, 0.0028, f.mat(WHITE), "torso", part="other")
        C.pom(f, "chestpom", pts[-1] + Vector((0, 0.010, -0.012)), 0.020, WHITE)


# {
#   "責務": {"pockets": "お腹の左右に毛の口が付いたポケットを作る"},
#   "処理": ["左右に貼りポケットを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def pockets(f, body):
    skirt = next(o for o in f.coll.objects if o.name == f.prefix + "_skirt")
    target = body if f.surface(body, 0.07, f.z(0.99)) else skirt
    for s, name in ((1, "pocket_R"), (-1, "pocket_L")):
        C.pocket(f, target, name, s * 0.070, 1.030, 0.052, 0.050, WHITE, ICE,
                 weights=lambda p: f.skirt_weights(p))


# {
#   "責務": {"hood": "頭にかぶった猫耳フードを作る"},
#   "処理": ["髪の外側を測って殻を作る", "顔の開きに水色の編み縁を付ける", "耳と飾りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hood(f):
    c, radius = T.head_frame(f)
    rows = _hood_rows(f, c, radius)
    w = lambda p: T.HEADW if p.z > f.z(1.47) else f.weights_at(p, "torso")
    m = f.cloth(ICE, (("grad", 0.55, 1.0, T.shade_of(ICE), 0.25),), size=(512, 512))
    f.grid("hood", rows, m, w, 0.001, loop=False, part="hood")
    _hood_trim(f, c, rows[0], w)
    for s in (1, -1):
        _ear(f, c, radius, s)


# {
#   "責務": {"_hood_rows": "顔を開けたフードの格子を作る"},
#   "処理": ["正面の軸からの角度ごとに髪の外側を測る", "半径をならす", "首より下へ出ないようにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "radius": "髪の外側を返す関数"},
#   "戻り値": {"rows": "開きから後ろへ向かう点の列 (各列は下端の左から頭頂を通り右へ)"}
# }
def _hood_rows(f, c, radius):
    n, k = 57, 17
    gap_angle = math.radians(42)                 # 下の首まわりは開ける
    angles = [-math.pi + gap_angle + 2 * (math.pi - gap_angle) * i / (n - 1) for i in range(n)]
    dirs, R = [], []
    for j in range(k):
        phi = math.radians(58) + math.radians(116) * j / (k - 1)
        row = [Vector((math.sin(phi) * math.sin(a), math.cos(phi), math.sin(phi) * math.cos(a))) for a in angles]
        dirs.append(row)
        R.append([max(radius(d, 0.0) + 0.011, 0.118) for d in row])
    for _ in range(4):
        R = [[max(R[j][i] - 0.004, (R[max(j - 1, 0)][i] + R[min(j + 1, k - 1)][i] + R[j][max(i - 1, 0)]
                                    + R[j][min(i + 1, n - 1)]) / 4) for i in range(n)] for j in range(k)]
    rows = []
    for j in range(k):
        row = []
        for i, d in enumerate(dirs[j]):
            p = c + d * R[j][i]
            p.z = max(p.z, f.z(1.425) + 0.02 * (j / k))
            row.append(p)
        rows.append(row)
    return rows


# {
#   "責務": {"_hood_trim": "顔の開きに沿う二重の編み縁とぽんぽんを付ける"},
#   "処理": ["より合わせた二本の管を通す", "両端にぽんぽんを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "edge": "開きの点列", "w": "ウェイトを返す関数"},
#   "戻り値": []
# }
def _hood_trim(f, c, edge, w):
    pts = f.V.resample(edge, 200)
    for phase, rgb in ((0.0, WHITE), (math.pi, (226, 234, 252))):
        twisted = []
        for i, p in enumerate(pts):
            out = (p - c).normalized()
            twisted.append(p + out * (0.004 + 0.0045 * math.sin(i * 0.33 + phase))
                           + Vector((0, 0.0045 * math.cos(i * 0.33 + phase), 0)))
        f.tube("hood_braid", twisted, 0.0075, f.mat(rgb), w, part="hood", line=0.0005)
    for end in (pts[0], pts[-1]):
        C.pom(f, "hoodpom", end + Vector((0, 0.034, -0.014)), 0.024, WHITE, weights=lambda p: T.HEADW)


# {
#   "責務": {"_ear": "フードの上の猫耳を片側作る"},
#   "処理": ["根元から先へすぼめる", "前の面に桃色の内側を重ねる", "根元に水色のリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "radius": "髪の外側を返す関数", "s": "左右の向き"},
#   "戻り値": []
# }
def _ear(f, c, radius, s):
    d = Vector((s * 0.60, -0.02, 0.80)).normalized()
    base = c + d * (max(radius(d, 0.0) + 0.011, 0.118) - 0.012)
    side = d.cross(Vector((0, 1, 0))).normalized()
    front = side.cross(d).normalized()
    if front.y < 0:
        front = -front
    w = lambda p: T.HEADW
    rows = []
    for j in range(9):
        t = j / 8
        half, deep = 0.045 * (1 - t ** 1.4) + 0.002, 0.020 * (1 - t) + 0.002
        rows.append([base + d * (0.076 * t) + side * (half * math.cos(a)) + front * (deep * math.sin(a))
                     for a in (2 * math.pi * i / 24 for i in range(24))])
    f.grid("ear", rows, f.mat(ICE), w, 0.001, part="hood")
    inner = [[base + d * (0.012 + 0.040 * t) + side * (0.022 * (1 - t) * v)
              + front * (0.020 * (1 - 0.012 / 0.066 - t * 0.6) + 0.0035) for v in (-1, -0.5, 0, 0.5, 1)]
             for t in (j / 6 for j in range(7))]
    f.grid("ear_inner", inner, f.mat(PINK), w, 0.0005, loop=False, part="hood")
    T.bow(f, "earbow", base + front * 0.030 + d * 0.008, 0.026, BLUE, normal=tuple(front), tail=0.0, weights=w)


# {
#   "責務": {"boot": "毛の縁とぽんぽんの付いたもこもこブーツの筒を片脚に作る"},
#   "処理": ["足首まわりにふくらんだ筒を作る", "はき口に毛の縁を巻く", "前にぽんぽんを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き"},
#   "戻り値": []
# }
def boot(f, s):
    side = "R" if s > 0 else "L"
    z0, z1 = f.z(0.215), f.z(0.072)
    rows = []
    for j in range(17):
        t = j / 16
        puff = 0.011 + 0.010 * math.sin(math.pi * min(t * 0.9, 1.0))
        fold = 0.0035 * math.exp(-((t - 0.78) / 0.07) ** 2) - 0.0030 * math.exp(-((t - 0.66) / 0.06) ** 2)
        rows.append(P.leg_ring(f, s, z0 + (z1 - z0) * t, lambda a: puff + fold * (1 + 0.5 * math.sin(a * 3 + s))))
    w = lambda p: f.weights_at(p, side)
    m = f.cloth(ICE, (("grad", 0.2, 1.0, T.shade_of(ICE), 0.3),), size=(256, 256))
    f.grid("boot_" + side, rows, m, w, 0.001, part="shoes_" + side)
    fluffy_ring(f, "bootfur_" + side, rows[0], 0.012, WHITE, w, "shoes_" + side)
    front = max(rows[3], key=lambda p: p.y)
    for dx in (-0.018, 0.018):
        tie = [front + Vector((0, 0.006, 0)), front + Vector((dx, 0.012, -0.030))]
        f.tube("boot_cord_" + side, tie, 0.0022, f.mat(WHITE), w, part="shoes_" + side)
        C.pom(f, "bootpom_" + side, tie[-1] + Vector((0, 0.004, -0.008)), 0.012, WHITE, weights=w)


# {
#   "責務": {"build": "猫耳パーカーワンピースを組み立てる"},
#   "処理": ["身頃と裾フリル", "袖口とケープと飾り", "フード", "ニーソとブーツ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    body = parka(f)
    hem_ruffle(f)
    pockets(f, body)
    cuffs(f)
    capelet(f, body)
    chest_poms(f)
    hood(f)
    T.socks(f, color=(252, 251, 255), top_z=0.69, band=(232, 232, 246))
    T.shoes(f, color=ICE, sole_color=WHITE, style="sneaker", accent=WHITE, sole_h=0.026)
    for s in (1, -1):
        boot(f, s)
    P.thin_lines(f)
