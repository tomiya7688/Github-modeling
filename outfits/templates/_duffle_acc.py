# ダッフルコートの衣装の小物 (マフラー、ショートパンツ、虎柄の獣耳、ひまわりの髪飾り)。
# ファイル名が _ で始まるので一覧には出ない。
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T

RED, RED_D = (184, 58, 40), (150, 40, 32)
NAVY, GREEN = (52, 64, 98), (112, 180, 76)
TAN, STRIPE, PINK, FLUFF = (218, 176, 112), (104, 72, 52), (232, 156, 160), (250, 244, 232)


# {
#   "責務": {"_smooth_ring": "一周の値を元より小さくせずにならす"},
#   "処理": ["隣と平均して大きい方を残す", "最後にもう一度ならす"],
#   "引数": {"v": "一周の値の列"},
#   "戻り値": {"v": "ならした列"}
# }
def _smooth_ring(v):
    n = len(v)
    for _ in range(24):
        v = [max(v[i], (v[i - 2] + v[i - 1] + v[i] + v[(i + 1) % n] + v[(i + 2) % n]) / 5) for i in range(n)]
    for _ in range(8):
        v = [(v[i - 1] + 2 * v[i] + v[(i + 1) % n]) / 4 for i in range(n)]
    return v


# {
#   "責務": {"_wrap_path": "首に巻くマフラー 1 周分の中心線を返す"},
#   "処理": ["前を下げた楕円を作る", "肩では上へ、胸では外へ布をよける", "高さと半径をならす"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定", "spec": "(横の半径, 前後の半径, 後ろの高さ, 前の下がり, 断面の高さの半分)", "n": "点の数"},
#   "戻り値": {"path": "一周の点列"}
# }
def _wrap_path(f, tree, spec, n):
    rx, ry, z, dip, hh = spec
    zs, rs, dirs = [], [], []
    for k in range(n):
        a = 2 * math.pi * k / n
        front = max(0.0, math.cos(a)) ** 2
        p = Vector((math.sin(a) * rx, math.cos(a) * ry, f.z(z) - dip * front))
        d = Vector((p.x, p.y, 0)).normalized()
        r = math.hypot(p.x, p.y)
        for dz in (-hh * 0.7, 0.0):            # 胸の面より内側にならないように
            axis = Vector((0, f.neck_y, p.z + dz))
            hit = tree.ray_cast(axis + d * 0.3, -d, 0.3)[0]
            if hit is not None and math.cos(a) > 0.6:
                r = max(r, (hit - axis).length + 0.015)
        top = tree.ray_cast(Vector((d.x * r, f.neck_y + d.y * r, f.z(1.55))), Vector((0, 0, -1)))[0]
        zs.append(max(p.z, top.z + hh * 0.55) if top is not None and top.z > f.z(1.25) else p.z)
        rs.append(r)
        dirs.append(d)
    zs, rs = _smooth_ring(zs), _smooth_ring(rs)
    return [Vector((d.x * r, f.neck_y + d.y * r, h)) for d, r, h in zip(dirs, rs, zs)]


# {
#   "責務": {"_wrap": "厚みと巻きじわのあるマフラーを首に 1 周巻く"},
#   "処理": ["中心線に沿って潰れた楕円の断面を並べる", "断面をねじれる溝で波打たせる"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定", "name": "部品名", "spec": "_wrap_path の指定", "twist": "溝の位相"},
#   "戻り値": []
# }
def _wrap(f, tree, name, spec, twist):
    rows, n, m = [], 96, 32
    hh = spec[4]
    for k, c in enumerate(_wrap_path(f, tree, spec, n)):
        a = 2 * math.pi * k / n
        out = Vector((math.sin(a), math.cos(a), 0))
        up = (Vector((0, 0, 1)) + out * 0.45).normalized()      # 上ほど外へ倒れて肩に載る
        side = (out - up * out.dot(up)).normalized()
        row = []
        for i in range(m):
            q = 2 * math.pi * i / m
            fold = max(0.0, math.sin(q * 3 + twist + 2.2 * math.sin(a * 2 + twist) + a * 2)) ** 0.5
            swell = 0.80 + 0.24 * fold + 0.07 * math.sin(a * 5 + twist * 2 + q)
            row.append(c + (side * (math.cos(q) * 0.017) + up * (math.sin(q) * hh)) * swell)
        rows.append(row)
    rows.append(rows[0])
    f.grid(name, rows, f.mat(RED), "torso", 0.0009, part="other")


# {
#   "責務": {"_tail_rows": "胸の前へ垂れるマフラーの端の断面の輪を作る"},
#   "処理": ["服の面に沿って下げる", "縦の折れと横のたわみを付ける", "表と裏を一周の輪にする"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定"},
#   "戻り値": {"rows": "上から下への輪", "lows": "下端の表の点"}
# }
def _tail_rows(f, tree):
    rows, last = [], None
    for k in range(33):
        t = k / 32
        z = f.z(1.392 - 0.290 * t)
        cx, half = -0.048 - 0.050 * T.smooth01(t / 0.5), 0.022 + 0.011 * t
        face, back = [], []
        for i in range(17):
            v = i / 8 - 1
            x = cx + half * v
            h = tree.ray_cast(Vector((x, 0.7, z)), Vector((0, -1, 0)))[0]
            y = h.y if h else (last[i] if last else 0.06)
            fold = 0.0062 * math.sin(v * 4.6 + t * 3.0) * (0.55 + 0.45 * t) + 0.0028 * math.sin(t * 19 + v * 2.2)
            y += 0.0150 + fold + 0.022 * math.exp(-(t / 0.16) ** 2)
            thick = 0.0040 * (1 - v ** 6) + 0.0008
            face.append(Vector((x, y + thick, z)))
            back.append(Vector((x, y - thick, z)))
        last = [p.y - 0.0150 for p in face]
        rows.append(face + back[::-1])
    return rows, rows[-1][:17]


# {
#   "責務": {"_fringe": "マフラーの端に房を付ける"},
#   "処理": ["下端に沿って長さをずらした細い房を垂らす"],
#   "引数": {"f": "体型情報 Fit", "lows": "下端の点"},
#   "戻り値": []
# }
def _fringe(f, lows):
    for i in range(14):
        a = lows[1].lerp(lows[-2], i / 13)
        j = int(i / 13 * 14) + 1
        a.y = lows[j].y - 0.003
        length = 0.036 + 0.006 * math.sin(i * 2.7)
        sway = 0.0035 * math.sin(i * 1.9)
        pts = [a + Vector((0, 0, 0.003)), a + Vector((sway * 0.4, 0.001, -length * 0.5)), a + Vector((sway, 0, -length))]
        f.tube("muffler_fringe", pts, 0.0019, f.mat(RED if i % 2 else RED_D), "torso", part="other", line=0.0003)


# {
#   "責務": {"muffler": "首に二重に巻いて端を垂らした赤いマフラーを作る"},
#   "処理": ["下の巻きと上の巻き", "垂れた端と房"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定"},
#   "戻り値": []
# }
def muffler(f, tree):
    _wrap(f, tree, "muffler_low", (0.070, 0.063, 1.392, 0.036, 0.025), 0.4)
    _wrap(f, tree, "muffler_high", (0.053, 0.048, 1.427, 0.020, 0.022), 2.6)
    rows, lows = _tail_rows(f, tree)
    f.grid("muffler_tail", rows, f.mat(RED), "torso", 0.0009, part="other")
    _fringe(f, lows)


# {
#   "責務": {"_shorts_hip": "ショートパンツの腰から股までを作る"},
#   "処理": ["体の断面を積む", "股をふさぐ"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def _shorts_hip(f):
    cy = f.cy - 0.004
    top, crotch = f.z(0.955), f.z(0.845)     # 上はコートに隠れるので低く止める
    rows, prev = [], None
    for j in range(15):
        z = top - (top - crotch) * j / 14
        r = [x + 0.0034 for x in f.section([f.torso, f.legs[1], f.legs[-1]], z, cy, default=0.05)]
        r = [max(a, b - 0.004) for a, b in zip(r, prev)] if prev else r
        prev = r
        rows.append([f.around(z, cy, 2 * math.pi * i / T.N, r[i]) for i in range(T.N)])
    rows.append([Vector((p.x * 0.75, cy + (p.y - cy) * 0.55, crotch - 0.022)) for p in rows[-1]])
    w = lambda p: f.skirt_weights(p, 0.99, 0.15)
    f.grid("shorts_hip", rows, f.mat(NAVY), w, part="hip", hang=True)


# {
#   "責務": {"_shorts_leg": "ショートパンツの片脚と緑の縁取りを作る"},
#   "処理": ["脚の断面からゆとりのある筒を作る", "股から外へ寄るしわを付ける", "裾と脇の切れ込みに縁を通す"],
#   "引数": {"f": "体型情報 Fit", "s": "左右の向き"},
#   "戻り値": []
# }
def _shorts_leg(f, s):
    n, k = 64, 24
    side = "R" if s > 0 else "L"
    hi, lo = f.z(0.93), f.z(0.792)
    legrows = T._leg_sections(f, k, hi, lo, f.zs[2], f.zs[1], s, n)
    out = T._leg_surface(f, legrows, k, n, 0.0, s)
    for j, row in enumerate(out):
        c = legrows[j][0]
        for i, p in enumerate(row):
            a = 2 * math.pi * i / n
            front, inner = max(0.0, math.cos(a)), max(0.0, -s * math.sin(a))
            g = -0.0030 + 0.0040 * T.smooth01((f.z(0.86) - c.z) / 0.06)
            g += 0.0032 * front * max(0.0, math.sin((c.z - inner * 0.03 + 0.012 * math.sin(a)) * 240)) * math.exp(-((c.z - f.z(0.84)) / 0.03) ** 2)
            row[i] = p + Vector((p.x - c.x, p.y - c.y, 0)).normalized() * g
    zc = f.z(0.86)
    w = lambda p: f.skirt_weights(p, 0.99, 0.15) if p.z > zc else f.weights_at(p, side)
    f.grid("shorts_leg", out, f.mat(NAVY), w, part="leg_" + side, hang=True)
    f.tube("shorts_piping", out[-1], 0.0029, f.mat(GREEN), w, closed=True, part="trim", line=0.0004, hang=True)
    q = n // 4 if s > 0 else 3 * n // 4                       # 真横の列
    vent = []
    for m in range(9):
        t = m / 8
        i = (q - s * round(5 * (1 - t) ** 2)) % n              # 裾で前へ曲がって裾の縁につながる
        j = k - 1 - round(t * 8)
        c = legrows[j][0]
        p = out[j][i]
        vent.append(p + Vector((p.x - c.x, p.y - c.y, 0)).normalized() * 0.0018)
    f.tube("shorts_vent", vent, 0.0024, f.mat(GREEN), w, part="trim", line=0.0003, hang=True)


# {
#   "責務": {"shorts": "緑の縁取りが入った紺のショートパンツを作る"},
#   "処理": ["腰", "左右の脚"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def shorts(f):
    _shorts_hip(f)
    for s in (1, -1):
        _shorts_leg(f, s)


# {
#   "責務": {"_ear_rows": "くぼみのある獣耳の断面の輪を作る"},
#   "処理": ["根元から先へ幅を細める", "後ろはふくらませ、前はくぼませる"],
#   "引数": {"base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": {"rows": "根元から先への輪"}
# }
def _ear_rows(base, up, side, front):
    rows = []
    for j in range(17):
        t = j / 16
        hw = 0.043 * (1 - t ** 1.7) ** 0.9 + 0.0012
        c = base + up * (0.084 * t)
        back = [c + side * (hw * u) - front * (0.024 * (1 - u * u) * (1 - t * 0.8) + 0.002) for u in (i / 8 - 1 for i in range(17))]
        face = [c + side * (hw * u) + front * (0.008 * u * u * (1 - t) - 0.004 * (1 - u * u) + 0.0015)
                for u in (1 - i / 8 for i in range(17))]
        rows.append(back + face[1:-1])
    return rows


# {
#   "責務": {"_ear_colors": "獣耳の面に内側の桃色と虎の縞を塗り分ける"},
#   "処理": ["材質を足す", "面の位置で番号を選ぶ"],
#   "引数": {"f": "体型情報 Fit", "ob": "耳のメッシュ", "base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": []
# }
def _ear_colors(f, ob, base, up, side, front):
    me = ob.data
    me.materials.append(f.mat(STRIPE))
    me.materials.append(f.mat(PINK))
    for poly in me.polygons:
        d = poly.center - base
        t, u = d.dot(up) / 0.084, d.dot(side) / (0.043 * max(1 - (d.dot(up) / 0.084) ** 1.7, 0.05) ** 0.9)
        wave = t + 0.10 * abs(u)
        striped = any(abs(wave - c) < 0.050 * min(1.0, abs(u) * 2.2) for c in (0.30, 0.56, 0.80))
        if poly.normal.dot(front) > 0.1 and abs(u) < 0.66 - 0.1 * t and t < 0.78:
            poly.material_index = 2
        else:
            poly.material_index = 1 if striped else 0


# {
#   "責務": {"_ear_tufts": "耳の内側に白い毛の束を生やす"},
#   "処理": ["根元の外寄りから先の細い束を何本か伸ばす"],
#   "引数": {"f": "体型情報 Fit", "base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": []
# }
def _ear_tufts(f, base, up, side, front):
    for i in range(11):
        u = i / 5 - 1
        root = base + side * (0.024 * u) + up * (0.006 + 0.008 * abs(u)) + front * 0.003
        length = 0.014 + 0.012 * abs(u) + 0.004 * math.sin(i * 2.3)
        d = (up + side * (u * 0.75) + front * 0.20).normalized()
        rows = []
        for t, r in ((0.0, 0.0038), (0.35, 0.0032), (0.7, 0.0018), (1.0, 0.0001)):
            c = root + d * (length * t)
            rows.append([c + (side * math.cos(a) + front * math.sin(a) * 0.6) * r for a in (k * math.pi / 3 for k in range(6))])
        f.grid("ear_tuft", rows, f.mat(FLUFF), lambda p: T.HEADW, 0.0004, part="hat")


# {
#   "責務": {"ears": "虎柄の獣耳を頭の左右に付ける"},
#   "処理": ["髪の外側を測る", "耳の形と塗り分けと毛を作る"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def ears(f):
    c, radius = T.head_frame(f)
    for s in (1, -1):
        d = Vector((s * 0.66, 0.24, 0.72)).normalized()
        base = c + d * (radius(d) - 0.006)
        up = Vector((s * 0.45, 0.0, 0.89)).normalized()
        front = Vector((0, 1, 0))
        front = (front - up * front.dot(up)).normalized()
        side = up.cross(front).normalized()
        ob = f.grid("ear", _ear_rows(base, up, side, front), f.mat(TAN), lambda p: T.HEADW, 0.0009, part="hat")
        _ear_colors(f, ob, base, up, side, front)
        _ear_tufts(f, base, up, side, front)


# {
#   "責務": {"_petal": "反った花びらや葉を 1 枚作る"},
#   "処理": ["根元から先へ幅を変えて中央を盛り上げる"],
#   "引数": {"f": "体型情報 Fit", "name": "部品名", "c": "根元", "d": "伸びる向き", "n": "表の向き", "length": "長さ", "width": "幅の半分", "rgb": "色"},
#   "戻り値": []
# }
def _petal(f, name, c, d, n, length, width, rgb):
    side = n.cross(d).normalized()
    rows = []
    for t, k in ((0.0, 0.35), (0.3, 0.9), (0.6, 1.0), (0.85, 0.65), (1.0, 0.04)):
        p = c + d * (length * t) + n * (0.0022 * math.sin(math.pi * t))
        rows.append([p - side * width * k, p + n * 0.0012 * k, p + side * width * k])
    f.grid(name, rows, f.mat(rgb), lambda p: T.HEADW, 0.00045, loop=False, part="hat")


# {
#   "責務": {"sunflower": "左の髪にひまわりの髪飾りを付ける"},
#   "処理": ["髪の外側の位置を決める", "葉、二重の花びら、盛り上がった芯を作る"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def sunflower(f):
    c, radius = T.head_frame(f)
    n = Vector((-0.88, 0.45, 0.12)).normalized()
    p = c + n * (radius(n) + 0.004)
    u = n.orthogonal().normalized()
    v = n.cross(u)
    for a in (3.6, 5.2):
        d = Vector((math.cos(a) * -0.6, math.cos(a) * -0.6, math.sin(a))).normalized()
        d = (d - n * d.dot(n)).normalized()
        _petal(f, "flower_leaf", p - n * 0.001, d, n, 0.030, 0.008, (96, 156, 70))
    for layer, count, length, rgb in ((0.0010, 13, 0.022, (238, 196, 70)), (0.0032, 13, 0.018, (252, 222, 104))):
        for i in range(count):
            a = 2 * math.pi * (i + layer * 160) / count
            d = u * math.cos(a) + v * math.sin(a)
            _petal(f, "flower_petal", p + n * layer + d * 0.004, d, n, length - 0.004, 0.0038, rgb)
    f.button("flower_core", p + n * 0.0048, n, 0.0078, f.mat((136, 90, 50)), lambda q: T.HEADW, part="hat")
    for i in range(7):
        a = 2 * math.pi * i / 6
        d = (u * math.cos(a) + v * math.sin(a)) * (0.0036 if i < 6 else 0.0)
        f.button("flower_seed", p + d + n * 0.0090, n, 0.0014, f.mat((92, 60, 38)), lambda q: T.HEADW, part="hat")
