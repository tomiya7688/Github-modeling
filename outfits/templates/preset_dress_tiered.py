# 白から水色・藤色へ移る段フリルドレス。肩出しの身頃とパフ袖、首のフリルとリボン、手袋、小さな王冠。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P

NAME = "水色の段フリルドレス"
ORDER = 301
WHITE, SKY, LILAC = (250, 249, 254), (184, 222, 248), (188, 186, 240)
BLUE, GOLD, PEARL = (96, 112, 206), (236, 200, 108), (190, 224, 252)


# {
#   "責務": {"top_line": "肩出し身頃の上端の高さ (ゆるい波形) を返す"},
#   "処理": ["胸の左右に山を作り、中央と脇を少し下げる"],
#   "引数": {"f": "Fit", "th": "胴の中心軸まわりの角度 (0 が正面)"},
#   "戻り値": {"z": "高さ (この体の m)"}
# }
def top_line(f, th):
    a = abs(math.atan2(math.sin(th), math.cos(th)))
    hump = 0.017 * math.exp(-((a - 0.62) / 0.34) ** 2)          # 胸の左右の山
    side = -0.010 * math.exp(-((a - 1.62) / 0.42) ** 2)         # 脇は腕に当てない
    return f.z(P.neckline_floor(f) + hump + side)


# {
#   "責務": {"bodice_rows": "腰から上端の波形までの身頃の格子点を作る"},
#   "処理": ["胴の断面を高さごとに測る", "列ごとに上端の高さまで割り振る", "脇が腕へ広がらないようにする"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"rows": "下から上への輪の列"}
# }
def bodice_rows(f):
    hem, high = f.z(1.02), f.z(1.335)
    R, _ = T._torso_rows(f, hem, high, f.z(0.9), 0.008 * T.CLOTH_EASE_SCALE, f.cy, 0.95, False, False)
    step = (high - hem) / (len(R) - 1)
    under_arm = int((f.z(1.25) - hem) / step)
    n, rows = len(R[0]), []
    for j in range(25):
        row = []
        for i in range(n):
            th = 2 * math.pi * i / n
            z = hem + (top_line(f, th) - hem) * j / 24
            k = min(int((z - hem) / step), len(R) - 2)
            r = R[k][i] + (R[k + 1][i] - R[k][i]) * ((z - hem) / step - k)
            # 腰はスカートと肌が出ないよう少し外へ
            r += 0.007 * (1 - T.smooth01((z - f.z(1.05)) / 0.035))
            if z > f.z(1.25):
                r = min(r, R[under_arm][i] + 0.006 + 0.02 * abs(math.cos(th)))
            row.append(f.around(z, f.cy, th, r))
        rows.append(row)
    return rows


# {
#   "責務": {"bodice": "両肩を出し、胸の上で閉じる白い身頃を作る"},
#   "処理": ["面を張る", "上端に細い縁を通す", "はみ出る下着を隠す"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    rows = bodice_rows(f)
    cloth = f.cloth(WHITE, (("grad", 0.0, 1.0, T.shade_of(WHITE), 0.22),), size=(256, 256))
    top = f.grid("top_body", rows, cloth, "torso", part="body")
    f.tube("top_edge", rows[-1], 0.0030, f.mat((206, 214, 244)), "torso", closed=True, part="trim")
    P.hide_bra(f, top)
    return top


# {
#   "責務": {"puff_rows": "二の腕に付くパフ袖の格子点を作る"},
#   "処理": ["腕の軸に沿って丸くふくらませる", "ギャザーの凹凸を付ける"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": {"rows": "肩側から手先側への輪の列"}
# }
def puff_rows(f, s):
    rows = []
    for j in range(15):
        t = j / 14
        x = f.x(0.172 + 0.090 * t)
        axis = P.arm_axis(f, s, x)
        ring = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            d = Vector((0, math.cos(a), math.sin(a)))
            base = (f._ray(f.arms[s], axis, d, 0.075) or 0.028) + 0.004
            swell = 0.021 * math.sin(math.pi * t) ** 0.6 * (1 + 0.15 * math.sin(a * 11 + 2.0 * t))
            ring.append(axis + d * (base + swell))
        rows.append(ring)
    return rows


# {
#   "責務": {"puff_sleeve": "肩を出して二の腕に別に付くパフ袖を作る"},
#   "処理": ["ふくらみを張る", "両端をゴムの帯で締める", "両端にフリルを付ける"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": []
# }
def puff_sleeve(f, s):
    side = "R" if s > 0 else "L"
    rows, w = puff_rows(f, s), P.arm_w(f, s)
    f.grid("puff_" + side, rows, f.cloth(WHITE, (("grad", 0.5, 0.0, T.shade_of(WHITE), 0.28),), size=(256, 256)),
           w, 0.0007, part="sleeve_" + side)
    for name, ring, sx, width in (("puffband_up", rows[0], -s, 0.010), ("puffband_low", rows[-1], s, 0.022)):
        axis = P.arm_axis(f, s, abs(ring[0].x))
        radial = [(p - axis).normalized() for p in ring]
        f.tube(name + side, ring, 0.0038, f.mat(SKY), w, closed=True, part="cuff_" + side)
        f.frill(name + "_frill" + side, ring, [d * 0.55 + Vector((sx, 0, 0)) for d in radial], radial, width,
                f.mat(WHITE), w, pleats=15, part="cuff_" + side)


# {
#   "責務": {"base_skirt": "段フリルの土台になる広がったスカートを作る"},
#   "処理": ["短めのフレアスカートを作る"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def base_skirt(f):
    T.skirt(f, (216, 238, 253), length=0.36, waist_z=1.045, flare=0.17, ease=0.012)


# {
#   "責務": {"tier": "スカートに一段のフリルを重ねる"},
#   "処理": ["付け根の輪を取る", "下の段の外側にひだ布を垂らす"],
#   "引数": {"f": "Fit", "name": "部品名", "z": "付け根の高さ", "width": "丈", "rgb": "色", "gap": "浮き", "waves": "波の数", "spread": "開き", "depth": "ひだの深さ"},
#   "戻り値": []
# }
def tier(f, name, z, width, rgb, gap, waves, spread, depth):
    pts, outs = C.ring_on(f, C.pick(f, "body", "skirt") if z > 1.0 else C.pick(f, "skirt"), f.z(z), gap)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    rows = P.flounce_rows(f, pts, outs, width, spread, depth, waves, under)
    P.flounce(f, name, rows, rgb, C.skirt_w(f), waves, edge=T.light_of(rgb))


# {
#   "責務": {"tiers": "下から順に 3 段のフリルと白い腰フリルを重ねる"},
#   "処理": ["藤色", "水色", "淡い水色", "腰の白いペプラム"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def tiers(f):
    tier(f, "tier_low", 0.815, 0.135, LILAC, 0.004, 14, 0.62, 0.028)
    tier(f, "tier_mid", 0.895, 0.122, SKY, 0.008, 13, 0.66, 0.026)
    tier(f, "tier_up", 0.975, 0.105, (216, 238, 253), 0.008, 12, 0.66, 0.022)
    tier(f, "peplum", 1.052, 0.100, WHITE, 0.004, 9, 0.62, 0.018)


# {
#   "責務": {"waist_line": "身頃と腰フリルの切り替えに細い水色の線を通す"},
#   "処理": ["ウエストを一周する管を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def waist_line(f):
    pts, _ = C.ring_on(f, C.pick(f, "body", "skirt"), f.z(1.052), 0.002)
    f.tube("waistline", pts, 0.003, f.mat(SKY), "torso", closed=True, part="sash")


# {
#   "責務": {"choker": "首の白いフリル襟と青い帯を作る"},
#   "処理": ["首の輪を取る", "上下にフリルを開く", "帯を重ねる"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def choker(f):
    pts, outs = P.neck_ring(f, 1.424, 0.0025)
    for name, up, width in (("neckfrill_up", 0.8, 0.014), ("neckfrill_down", -1.0, 0.024)):
        f.frill(name, pts, [o * 0.8 + Vector((0, 0, up)) for o in outs], outs, width, f.mat(WHITE), "torso",
                pleats=20, part="collar")
    f.tube("neckband", [p + o * 0.001 for p, o in zip(pts, outs)], 0.0042, f.mat(BLUE), "torso", closed=True,
           part="collar")


# {
#   "責務": {"neck_ribbon": "首の帯に付けた金のブローチと、そこから垂れる青いリボンを作る"},
#   "処理": ["ブローチを首の前に置く", "左右の輪と垂れを肌と身頃に沿わせる"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def neck_ribbon(f, top):
    under = [f.body, top]
    front = P.skin_front(f, under, 0.0, f.z(1.410), 0.012)
    if not front:
        return
    P.brooch(f, front + Vector((0, 0.003, 0)), 0.0105, PEARL)
    for s in (1, -1):
        loop = [(0, 1.408), (0.028, 1.420), (0.044, 1.406), (0.034, 1.388), (0.004, 1.402)]
        tail = [(0.004, 1.402), (0.016, 1.372), (0.024, 1.338), (0.040, 1.298), (0.036, 1.245), (0.050, 1.170)]
        for name, path, width in (("loop", loop, 0.008), ("tail", tail, 0.0075)):
            dense = f.V.resample([Vector((s * x, 0.3, f.z(z))) for x, z in path], 40)
            pts = [P.skin_front(f, under, p.x, p.z, 0.0085) for p in dense]
            P.strip(f, "neckribbon_" + name, [p for p in pts if p], width, BLUE)


# {
#   "責務": {"back_closure": "切り替え線、背中の編み上げ、腰と首の後ろのリボンを作る"},
#   "処理": ["前後の切り替え線", "背中の編み上げ", "腰の大きいリボン", "首の帯の結び目"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def back_closure(f, top):
    P.princess_seams(f, [top], 1.305, (188, 190, 224))
    P.back_lacing(f, [top], 1.105, 1.295, 0.020, BLUE)
    p = P.face_point(f, [top] + C.pick(f, "sash", "hem"), 0.0, f.z(1.060), False, 0.014)
    if p:
        T.bow(f, "waist_bow", p, 0.066, SKY, normal=(0, -1, 0.15), tail=1.8)
    pts, _ = P.neck_ring(f, 1.424, 0.008)
    back = min(pts, key=lambda q: q.y)
    T.bow(f, "choker_tie", back + Vector((0, -0.003, 0)), 0.016, BLUE, normal=(0, -1, 0.1), tail=2.4)


# {
#   "責務": {"sleeve_ribbons": "パフ袖の下の帯に青いリボンを結ぶ"},
#   "処理": ["左右の帯の前側にリボンを置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def sleeve_ribbons(f):
    for s in (1, -1):
        pts, _ = P.arm_ring(f, s, f.x(0.262), 0.012)
        T.bow(f, "sleevebow", pts[0] + Vector((0, 0.006, 0.004)), 0.022, BLUE, normal=(s * 0.2, 1, 0.3),
              tail=1.6, weights="arm")


# {
#   "責務": {"gloves": "白い短手袋と手首の飾りを作る"},
#   "処理": ["手袋", "手首のフリル", "青いリボン"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def gloves(f):
    for s in (1, -1):
        P.glove(f, s, WHITE)
        P.wrist_frill(f, s, WHITE, BLUE)
        pts, _ = P.arm_ring(f, s, f.x(0.502), 0.007)
        T.bow(f, "wristbow", pts[8], 0.018, BLUE, normal=(0, 0.3, 1), tail=1.5, weights="arm")


# {
#   "責務": {"crown_frame": "王冠を載せる位置と向きを決める"},
#   "処理": ["頭の左上を選ぶ", "髪の外側に中心を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"base": "底の中心", "u": "左右の軸", "v": "前後の軸", "up": "上の軸"}
# }
def crown_frame(f):
    c, radius = T.head_frame(f)
    d = Vector((-0.50, 0.12, 0.86)).normalized()
    base = c + d * (radius(d) - 0.004)
    up = Vector((-0.34, 0.06, 0.94)).normalized()
    u = up.cross(Vector((0, 1, 0))).normalized()
    return base, u, up.cross(u).normalized(), up


# {
#   "責務": {"crown_band": "王冠の輪と尖った山を作る"},
#   "処理": ["上へ開く輪を積んで山形にする", "下の縁と山の玉を付ける"],
#   "引数": {"f": "Fit", "frame": "crown_frame の戻り値"},
#   "戻り値": []
# }
def crown_band(f, frame):
    base, u, v, up = frame
    gold = f.mat(GOLD, gloss=0.9, shadow=(0.80, 0.62, 0.46))
    n, rows = 80, []
    for t in (0.0, 0.35, 0.65, 1.0):
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            peak = 1 - abs(((i % 16) / 8) - 1)          # 16 分割ごとに山
            h = t * (0.018 + 0.026 * peak ** 1.6)
            r = 0.031 + 0.011 * t
            row.append(base + (u * math.sin(a) + v * math.cos(a)) * r + up * h)
        rows.append(row)
    f.grid("crown", rows, gold, P.head_w, 0.0008, part="hat")
    f.tube("crown_rim", rows[0], 0.0034, gold, P.head_w, closed=True, part="hat")
    f.tube("crown_edge", rows[-1], 0.0016, gold, P.head_w, closed=True, part="hat")
    for i in range(8, n, 16):
        P.ball(f, "crown_tip", rows[-1][i], 0.0048, gold, P.head_w)


# {
#   "責務": {"crown": "水色の玉を抱いた小さな王冠を作る"},
#   "処理": ["位置を決める", "輪を作る", "玉と前の石を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def crown(f):
    frame = crown_frame(f)
    base, u, v, up = frame
    crown_band(f, frame)
    P.ball(f, "crown_orb", base + up * 0.030, 0.027, f.mat(PEARL, gloss=1.0), P.head_w)
    n = (v if v.y > 0 else -v)
    f.button("crown_gem", base + n * 0.034 + up * 0.010, n, 0.0075, f.mat(BLUE, gloss=1.0), P.head_w)


# {
#   "責務": {"build": "段フリルドレス一式を組み立てる"},
#   "処理": ["身頃", "パフ袖", "土台スカート", "段フリル", "切り替え線", "首飾り", "後ろの閉じ", "袖リボン", "手袋", "王冠", "靴下と靴"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    top = bodice(f)
    for s in (1, -1):
        puff_sleeve(f, s)
    base_skirt(f)
    tiers(f)
    waist_line(f)
    choker(f)
    neck_ribbon(f, top)
    back_closure(f, top)
    sleeve_ribbons(f)
    gloves(f)
    crown(f)
    T.socks(f, (252, 244, 250), top_z=0.71, band=WHITE)
    T.shoes(f, color=WHITE, sole_color=(176, 180, 224), style="strap", accent=SKY, gloss=0.7)
