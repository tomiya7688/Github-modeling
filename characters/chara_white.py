"""銀髪・赤い瞳の制服の子 (白の半袖ブラウス + 紺の細タイ + 青灰色の膝丈スカート)。
土台: bases/Victoria_Rubin.vrm の素の顔 (顔1) と素体。顔の形は変えず、色だけで特徴を出す (口は少し小さく)。
髪型 (先に決めたもの): 長いストレート + 右後ろのハーフアップ (紺リボンと花飾り)。前髪は斜めに流れる束、
胸の前に長いもみあげ、後ろは腰まで毛先がゆるく広がる。
実行: blender -b --factory-startup --python-exit-code 1 -t 2 --python chara_white.py -- [--quick] [--views=front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MAID_FACE"] = "1"
import vr_maid as V, maid_hair as mh, hair_style as hs, outfits, outfit_templates as T, outfit_decor as D

OUT = os.path.join(ROOT, "output", "white")
REF = os.environ.get("WHITE_REF", "/root/.claude/uploads/22df2a8b-3cc9-57bf-bd5d-3f7f4b6326ef/6543cda2-image.webp")
HEAD = mh.HEAD_BONE

WHITE = (244, 246, 252)
WHITE_LINE = (168, 174, 200)
BLUEGRAY = (108, 134, 156)
BLUEGRAY_DARK = (74, 96, 120)
NAVY = (40, 46, 78)
NAVY_EDGE = (128, 170, 208)
GOLD = (226, 200, 136)


# ---------------------------------------------------------------- 顔の色
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    a[..., :3] = V.ramp(V.luma(a), [(0.10, (62, 6, 30)), (0.28, (138, 10, 44)), (0.45, (208, 24, 62)),
                                    (0.66, (246, 66, 100)), (0.85, (255, 184, 196))])
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    solid = a[..., 3] > 0.5
    for cx in (256, 768):
        # 下側の青い反射と上の白い光
        for hx, hy, rx, ry, col, k in ((cx, 318, 62, 30, (0.55, 0.66, 1.0), 0.65), (cx - 36, 214, 24, 30, (1, 1, 1), 1.0),
                                       (cx + 38, 290, 11, 11, (1, 1, 1), 1.0)):
            r = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2
            m = (np.clip((1.15 - r) / 0.3, 0, 1) * k * solid)[..., None]
            a[..., :3] = a[..., :3] * (1 - m) + np.array(col, np.float32) * m
    return a


def paint_blush(a):
    """肌の絵はそのまま、頬の赤みと斜めの線だけ足す。"""
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (322, 702):
        r = ((xx - cx) / 82.0) ** 2 + ((yy - 662) / 34.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.2 * 0.40)[..., None]
        a[..., :3] = a[..., :3] * (1 - k) + np.array([1.0, 0.54, 0.58], np.float32) * k
        for dx in (-32, -6, 20):
            d = np.abs((xx - cx - dx) + (yy - 662) * 0.7)
            m = (np.clip(1 - d / 3.2, 0, 1) * (np.abs(yy - 662) < 15) * 0.3)[..., None]
            a[..., :3] = a[..., :3] * (1 - m) + np.array([0.93, 0.40, 0.48], np.float32) * m
    return a


def materials(face, body):
    def img_of(o, key):
        return next(V.tex_of(m) for m in o.data.materials if key in m.name)

    iris = V.new_img("iris_red", paint_iris(V.get_px(img_of(face, "EyeIris"))))
    skin_face = V.new_img("face_blush", paint_blush(V.get_px(img_of(face, "Face_00_SKIN"))))
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n, img = m.name, V.tex_of(m)
            if "Body_00_SKIN" in n:
                nm = V.toon(n, img, tint=(1.0, 0.955, 0.93), shadow=(0.90, 0.72, 0.74), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Face_00_SKIN" in n:
                nm = V.toon(n, skin_face, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = V.toon(n, iris, shadow=(0.9, 0.85, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = V.toon(n, img, tint=V.lin((188, 180, 200)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n:
                nm = V.toon(n, img, tint=V.lin((112, 76, 92)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyeline" in n:
                nm = V.toon(n, img, tint=V.lin((104, 68, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            elif img is not None:
                nm = V.toon(n, img, shadow=(1, 1, 1), cull=True)
            else:
                continue
            o.data.materials[i] = nm


# ---------------------------------------------------------------- 髪
PAL = {"stops": [0.0, 0.2, 0.5, 0.78, 1.0],
       "grad": [(206, 202, 218), (222, 220, 232), (228, 226, 238), (230, 222, 238), (240, 220, 234)],
       "dark": (176, 168, 198), "light": (250, 250, 255), "ring": (255, 255, 255),
       "shadow": (0.82, 0.78, 0.89), "shadow_back": (0.80, 0.75, 0.88)}

# 前髪: (名前, 根元 x, [(x, z) ...], 幅, 浮き)。+x 側へ斜めに流れ、眉の下で束になる
BANGS = [
    ("b_mid", -0.016, [(-0.012, 0.165), (-0.002, 0.122), (0.008, 0.088), (0.010, 0.056)], 0.020, 0.0085),
    ("b_mid2", 0.000, [(0.010, 0.162), (0.022, 0.126), (0.027, 0.098), (0.026, 0.076)], 0.018, 0.0060),
    ("b_cross", 0.020, [(0.006, 0.166), (-0.006, 0.128), (-0.014, 0.100), (-0.020, 0.080)], 0.012, 0.0110),
    ("b_r1", -0.004, [(0.026, 0.170), (0.044, 0.134), (0.052, 0.104), (0.054, 0.074)], 0.028, 0.0050),
    ("b_r2", 0.012, [(0.046, 0.166), (0.064, 0.128), (0.072, 0.096), (0.076, 0.062)], 0.028, 0.0038),
    ("b_r3", 0.030, [(0.068, 0.152), (0.083, 0.112), (0.089, 0.076), (0.090, 0.038)], 0.024, 0.0060),
    ("b_rw", 0.000, [(0.028, 0.158), (0.042, 0.114), (0.040, 0.090), (0.032, 0.066)], 0.005, 0.0100),
    ("b_u1", -0.010, [(0.000, 0.166), (0.006, 0.130), (0.010, 0.106), (0.012, 0.086)], 0.022, 0.0015),
    ("b_u2", 0.030, [(0.040, 0.160), (0.050, 0.122), (0.050, 0.100), (0.044, 0.084)], 0.020, 0.0015),
    ("b_u3", -0.030, [(-0.030, 0.165), (-0.030, 0.128), (-0.026, 0.106), (-0.018, 0.088)], 0.022, 0.0015),
    ("b_l1", -0.020, [(-0.036, 0.166), (-0.042, 0.128), (-0.040, 0.100), (-0.033, 0.074)], 0.026, 0.0050),
    ("b_l2", -0.036, [(-0.056, 0.162), (-0.064, 0.124), (-0.064, 0.096), (-0.058, 0.068)], 0.026, 0.0035),
    ("b_l3", -0.048, [(-0.072, 0.150), (-0.084, 0.110), (-0.086, 0.074), (-0.082, 0.036)], 0.026, 0.0060),
    ("b_lw", -0.012, [(-0.024, 0.160), (-0.048, 0.118), (-0.056, 0.092), (-0.052, 0.062)], 0.005, 0.0105),
]
FRAME = [
    {"name": "frame", "w": 0.026, "th": 0.008, "gap": 0.018, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.042, 0.064, 0.200), (0.085, 0.076, 0.138), (0.102, 0.064, 0.062), (0.100, 0.060, -0.010),
             ("clear", 0.092, 0.058, -0.080), ("clear", 0.082, 0.05, -0.150)]},
    {"name": "frame2", "w": 0.036, "th": 0.009, "gap": 0.020, "face": "head", "prof": (0.55, 0.45, 1.6),
     "pts": [(0.060, 0.048, 0.195), (0.100, 0.050, 0.120), (0.110, 0.052, 0.040), (0.106, 0.050, -0.045),
             ("clear", 0.108, 0.05, -0.130), ("clear", 0.096, 0.05, -0.230), ("clear", 0.114, 0.04, -0.320)]},
    {"name": "framew", "w": 0.012, "th": 0.0045, "gap": 0.020, "prof": (0.6, 0.3, 1.5),
     "pts": [(0.080, 0.052, 0.160), (0.118, 0.050, 0.040), (0.102, 0.052, -0.060), ("clear", 0.132, 0.050, -0.150),
             ("clear", 0.124, 0.04, -0.260), ("clear", 0.148, 0.03, -0.360)]},
]
SIDES = [
    {"name": "side", "w": 0.044, "th": 0.009, "gap": 0.020, "prof": (0.6, 0.45, 2.2),
     "pts": [(0.070, 0.025, 0.190), (0.111, 0.025, 0.085), (0.113, 0.028, -0.025), ("clear", 0.124, 0.02, -0.110),
             ("clear", 0.138, 0.018, -0.220), ("clear", 0.134, 0.015, -0.330), ("clear", 0.155, 0.0, -0.420)]},
    {"name": "side2", "w": 0.050, "th": 0.009, "prof": (0.6, 0.45, 2.2),
     "pts": [(0.070, -0.010, 0.195), (0.114, -0.012, 0.085), (0.116, -0.018, -0.040), (0.132, -0.035, -0.150),
             (0.150, -0.050, -0.270), (0.146, -0.065, -0.380), (0.176, -0.075, -0.480)]},
]
KNOT_AZ, KNOT_EL = 118, 36          # ハーフアップの結び目 (右後ろ)


class Hair(hs.Builder):
    def behind(self, x, y, z, gap=0.022):
        """体と服の後ろへ出した点。"""
        for t in (self.body_bvh, self.skirt_bvh):
            for dx in (-0.02, 0.0, 0.02):
                hit = t.ray_cast(Vector((x + dx, -1.0, z)), Vector((0, 1, 0)))
                if hit[0] is not None:
                    y = min(y, hit[0].y - gap)
        return Vector((x, y, z))

    def half_up(self):
        knot = self.on_dome(KNOT_AZ, KNOT_EL, 0.012)
        self.knot = knot
        for i, (az, el) in enumerate(((44, 40), (58, 32), (70, 24), (84, 20), (300, 36), (285, 28), (270, 22))):
            a1 = az if az < 180 else az - 360
            pts = [self.on_dome(a1, el + 8, 0.006)]
            for k in (0.33, 0.66):
                if az < 180:
                    q, e = a1 + (KNOT_AZ - a1) * k, el + (KNOT_EL - el) * k
                else:                                   # 反対側は後ろ頭を回って結び目へ
                    q, e = a1 + (KNOT_AZ - 360 - a1) * k, el + (KNOT_EL - el) * k
                pts.append(self.on_dome(q, e, 0.011))
            pts.append(knot)
            self.A.add("half%d" % i, pts, 0.026, 0.007, self.radial, hs.prof(0.45, 0.4, 2.6), 8, cup=0.25)
        rnd = random.Random(5)
        for i in range(7):                              # 結び目から流れ出る束
            dx = 0.026 + 0.009 * i + rnd.uniform(-0.008, 0.008)
            end = -0.20 - 0.043 * ((i * 4) % 7)
            pts = [knot, knot + Vector((0.020 + dx * 0.2, -0.015, -0.045)),
                   self.P(0.095 + dx * 0.7, -0.085 - 0.004 * i, 0.030),
                   self.P(0.095 + dx * 0.6, -0.11 - 0.005 * i, -0.070),
                   self.P(0.110 + dx * 1.2, -0.13 - 0.004 * i, end * 0.75),
                   self.P(0.105 + dx * 1.7, -0.14 - 0.004 * i, end - 0.07),
                   self.P(0.125 + dx * 2.0, -0.135, end - 0.13)]
            w = 0.040 if i % 3 else 0.022
            self.B.add("tail%d" % i, pts, w, w * 0.25, lambda p, t: Vector((0.55, -0.55, 0.2)),
                       hs.prof(0.25, 0.45, 2.2), 6, cup=0.3)

    def back(self):
        """背中の長い髪: 3 層。下へ行くほど広がり、毛先はゆるい S 字。"""
        rnd = random.Random(17)
        for layer, (n, half, spread, end, w, dy) in enumerate(((13, 0.092, 0.90, -0.60, 0.072, 0.0),
                                                                (12, 0.100, 1.15, -0.54, 0.054, -0.014),
                                                                (6, 0.090, 1.30, -0.44, 0.024, -0.026))):
            for i in range(n):
                u = i / (n - 1) * 2 - 1
                g = (i + layer) % 3
                x0 = u * half
                zend = end - 0.030 * (g == 0) + 0.025 * (g == 2) + rnd.uniform(-0.012, 0.012)
                ph = g * 0.9 + u * 1.6 + layer
                ctrl = [self.P(x0 * 0.4, self.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                        self.P(x0, self.dome_y(x0, 0.085, -1, 0.007 - dy * 0.3), 0.085)]
                for k in range(1, 10):
                    t = k / 9
                    z = self.head.z + 0.02 + (zend - 0.02) * t
                    x = x0 * (1 + spread * t ** 1.4) + 0.026 * math.sin(t * 2 * math.pi * 1.35 + ph) * min(1, t * 1.6)
                    y = self.head.y - float(np.interp(t, [0, .25, .5, 1], [0.105, 0.115, 0.14, 0.17])) + dy \
                        + 0.016 * math.sin(t * 8 + ph) * t
                    ctrl.append(self.behind(x, y, z, 0.018 - dy * 0.5))
                ctrl[-1].x += math.copysign(0.022 + 0.014 * (g == 1), u if u else 1) * (1 if g != 2 else -0.5)
                ctrl[-1].z += 0.015 * (g == 1)
                ctrl = hs.curled(ctrl, 0.72, (38, -26, 22)[min(int((u + 1) * 1.5), 2)])    # 大束ごとの毛先の流れ
                self.B.add("back%d_%02d" % (layer, i), ctrl, w * rnd.uniform(0.85, 1.1), 0.010,
                           lambda p, t: Vector((p.x * 2, -1, 0.15)), hs.prof(0.5, 0.45, 1.9), 6, cup=0.3)

    def build(self):
        self.crown()
        self.bangs()
        self.strands()
        self.half_up()
        self.back()
        self.cap()
        return self.A, self.B


def keep_outside(locks, tree, head, gap=0.007):
    """胸の前へ下りる房が服に潜らないよう、輪 (10 点) ごとに手前へ出す。前後の輪でならして折れを防ぐ。"""
    for name, base, end in locks.groups:
        if name == "cap":
            continue
        starts = list(range(base, end - 2, 10))
        need = []
        for r in starts:
            d = 0.0
            for v in locks.verts[r:r + 10]:
                if v.z < head.z - 0.04 and v.y > head.y - 0.02:
                    hit = tree.ray_cast(Vector((v.x, 1.0, v.z)), Vector((0, -1, 0)))
                    if hit[0] is not None:
                        d = max(d, hit[0].y + gap - v.y)
            need.append(d)
        for _ in range(4):
            need = [max(d, (need[max(i - 1, 0)] + need[min(i + 1, len(need) - 1)]) / 2) for i, d in enumerate(need)]
        for r, d in zip(starts, need):
            for i in range(r, r + 10):
                locks.verts[i] = locks.verts[i] + Vector((0, d, 0))


def make_hair(arm, face, body, head, skirt_bvh):
    style = {"palette": PAL, "crown": mh.CROWN, "bangs": BANGS, "strands": FRAME + SIDES}
    b = Hair(V, head, face, body, style)
    b.skirt_bvh = skirt_bvh
    b.body_bvh = skirt_bvh                          # 胸の前の房は肌ではなく服の表面より外を通す
    A, B = b.build()
    keep_outside(A, skirt_bvh, head)
    ma, mb = b.materials("white_")
    hair = [A.mesh("white_headhair", ma), B.mesh("white_longhair", mb)]
    for o in hair:
        mh.attach(arm, o)
        V.add_outline(o, 0.0009)
    return hair, b.knot


# ---------------------------------------------------------------- 髪飾り
def mat(key, rgb, **kw):
    return V.mat("w_" + key, rgb, **kw)


def strip(name, pts, widths, m, normal, arm, group=HEAD, line=0.0006, fold=0.0022):
    """平たいリボンの帯。pts を通り、normal の側を表にする。"""
    path = V.bez([Vector(p) for p in pts], 10)
    n = len(path)
    verts = []
    for i, p in enumerate(path):
        t = i / (n - 1)
        d = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = d.cross(Vector(normal)).normalized()
        front = side.cross(d).normalized()
        if front.dot(Vector(normal)) < 0:
            front = -front
        w = float(np.interp(t, np.linspace(0, 1, len(widths)), widths))
        for j in range(5):
            q = j / 4 * 2 - 1
            notch = d * (-w * 0.45 * (1 - abs(q))) if i == n - 1 else Vector()
            verts.append(p + side * (q * w / 2) + front * (fold * math.cos(q * math.pi) * math.sin(t * 9 + 1)) + notch)
    return V.mesh_obj(name, verts, V.grid_faces(n, 5), m, group=group, arm=arm, line=line)


def hair_accessories(arm, head, knot, hair):
    navy = mat("navy", NAVY, gloss=0.35, shadow=(0.55, 0.55, 0.75))
    blue = mat("blue", (84, 126, 176), gloss=0.5)
    gold = mat("gold", GOLD, gloss=0.9, shadow=(0.72, 0.6, 0.5))
    petal = mat("petal", (176, 186, 232), gloss=0.7)
    gem = mat("gem", (70, 86, 160), gloss=1.0)
    nrm = Vector((0.82, 0.45, 0.35)).normalized()           # 斜め前からも見える向き
    r, u, n = V.frame_of(nrm)
    c = knot + nrm * 0.020
    V.bow("white_bigbow", c, nrm, 0.084, navy, tail=0.0, roll=-0.25, group=HEAD, arm=arm)
    V.bow("white_bigbow2", c - nrm * 0.008 - u * 0.012, nrm, 0.068, blue, tail=0.0, roll=0.55, group=HEAD, arm=arm, knot=False)
    hx, hy = head.x, head.y
    for i, (dx, dy, dz, ex, ln, m) in enumerate(((0.020, -0.030, -0.01, 0.075, 0.33, navy),
                                               (-0.012, -0.050, -0.01, 0.030, 0.38, navy),
                                               (0.030, -0.005, -0.02, 0.100, 0.24, blue))):
        p0 = c + Vector((0, 0, -0.005))
        pts = [p0, p0 + Vector((dx + 0.01, dy * 0.6, -0.05)), p0 + Vector((ex * 0.5, dy - 0.03, -ln * 0.4)),
               p0 + Vector((ex * 0.55 + dx, dy - 0.06, -ln * 0.7)), p0 + Vector((ex, dy - 0.05, -ln))]
        strip("white_tail%d" % i, pts, [0.012, 0.020, 0.024, 0.022], m, (0.6, 0.6, 0.2), arm)

    def petal_shape(name, centre, ang, length, width, m, lift):
        d = r * math.cos(ang) + u * math.sin(ang)
        s = n.cross(d)
        ring = []
        for k in range(20):
            a = 2 * math.pi * k / 20
            x = 0.5 - 0.5 * math.cos(a)
            y = math.sin(a) * width / 2 * (0.35 + 0.65 * x)
            ring.append(centre + d * (x * length) + s * y + n * (lift * x))
        mid = centre + d * (length * 0.55) + n * (lift * 0.5 + 0.003)
        faces = [(k, (k + 1) % 20, 20) for k in range(20)]
        V.mesh_obj(name, ring + [mid], faces, m, group=HEAD, arm=arm, line=0.0004)
        V.tube(name + "_rim", ring + [ring[0]], 0.0013, gold, seg=6, group=HEAD, arm=arm, line=0.0004, cap=False)

    fc = c + n * 0.024 + u * 0.006 + r * 0.004
    for k in range(6):
        petal_shape("white_petal%d" % k, fc, math.pi / 2 + k * math.pi / 3, 0.033, 0.022, petal, 0.006)
    for k in range(3):
        petal_shape("white_petal_in%d" % k, fc + n * 0.006, math.pi / 6 + k * 2 * math.pi / 3, 0.017, 0.010, gem, 0.004)
    V.heart("white_flower_core", fc + n * 0.011, n, 0.006, gold, group=HEAD, arm=arm)

    # 左の前髪の髪留め: 紺と水色の 2 本 + 金の小さな蝶
    bvh = V.bvh_of(hair)

    def surf(x, z):
        hit = bvh.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
        return Vector((x, (hit[0].y if hit[0] else head.y + 0.08) + 0.006, z))

    cx, cz = -0.066, head.z + 0.146
    for i, (ang, ln, m) in enumerate(((0.95, 0.052, blue), (-0.12, 0.040, navy), (0.95, 0.036, navy))):
        off = Vector((0.008, 0, -0.004)) * (i == 2)
        d = Vector((math.cos(ang), 0, math.sin(ang)))
        pts = [surf(cx + off.x + d.x * ln * (t - 0.5), cz + off.z + d.z * ln * (t - 0.5)) + Vector((0, 0.0015 * i, 0))
               for t in (0, 0.25, 0.5, 0.75, 1)]
        y = max(p.y for p in pts)
        pts = [Vector((p.x, (p.y + y) / 2, p.z)) for p in pts]
        V.tube("white_clip%d" % i, pts, 0.0033, m, seg=8, group=HEAD, arm=arm)
    b0 = surf(cx + 0.010, cz + 0.024) + Vector((0, 0.004, 0))
    for s in (1, -1):
        for j, (ang, ln) in enumerate(((0.7, 0.019), (-0.5, 0.012))):
            d = Vector((s * math.cos(ang), 0, math.sin(ang)))
            w = Vector((-d.z, 0, d.x)) * ln * 0.32
            V.tube("white_fly%d%d" % (s + 1, j), [b0, b0 + d * ln * 0.6 + w, b0 + d * ln, b0 + d * ln * 0.55 - w, b0],
                   0.0013, gold, seg=6, group=HEAD, arm=arm, cap=False)


# ---------------------------------------------------------------- 服
def shaded(ob):
    """型が塗った材質の複製に、頂点の属性 fold (0..1) の所を影色にする段を足す。"""
    m = ob.data.materials[0].copy()
    nt = m.node_tree
    em = next(x for x in nt.nodes if x.type == "EMISSION")
    src = em.inputs["Color"].links[0].from_socket
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "fold"
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    nt.links.new(at.outputs["Fac"], mul.inputs[0])
    nt.links.new(src, mul.inputs[6])
    mul.inputs[7].default_value = (*V.lin((188, 196, 224)), 1)
    nt.links.new(mul.outputs[2], em.inputs["Color"])
    ob.data.materials[0] = m


def subdivide(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.layers.deform.verify()
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    bm.to_mesh(ob.data)
    bm.free()


def crease(a, b, p0, p1, width):
    """(a, b) 平面の線分 p0-p1 に沿う、両端が消える細い谷。a, b は同じ長さの単位。"""
    ax, ay = p1[0] - p0[0], p1[1] - p0[1]
    t = ((a - p0[0]) * ax + (b - p0[1]) * ay) / (ax * ax + ay * ay)
    if not 0 < t < 1:
        return 0.0
    d = abs((a - p0[0]) * ay - (b - p0[1]) * ax) / math.hypot(ax, ay)
    return math.sin(t * math.pi) ** 0.7 * max(0.0, 1 - (d / width) ** 2)


def paint_folds(ob, fn):
    """fn(頂点座標) -> (影の濃さ 0..1, 移動ベクトル)"""
    me = ob.data
    res = [fn(v.co.copy()) for v in me.vertices]
    for v, (_, d) in zip(me.vertices, res):
        v.co += d
    at = me.attributes.get("fold") or me.attributes.new("fold", "FLOAT", "POINT")
    at.data.foreach_set("value", [min(1.0, max(0.0, s)) for s, _ in res])
    me.update()


def bvh(obs):
    vs, ps = [], []
    for o in obs:
        b = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        ps += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(vs, ps)


def build_outfit(f):
    T.top(f, WHITE, hem_z=1.0, sleeve=0.40, ease=0.008, collar="shirt", neck=0.040, drape=0.75,
          collar_color=(236, 240, 250), sleeve_loose=0.008)
    T.skirt(f, BLUEGRAY, length=0.505, waist_z=1.075, ease=0.017, flare=0.068)
    T.socks(f, (248, 249, 253), top_z=0.27, band=(214, 222, 240))
    T.shoes(f, color=(58, 48, 66), sole_color=(38, 32, 46), style="loafer", accent=(84, 72, 94), gloss=0.7)
    obs = {o.name.split("white_", 1)[-1]: o for o in f.coll.objects}
    body, skirt, tier = obs["top_body"], obs["skirt"], obs["skirt_tier"]
    sleeves = [o for o in f.coll.objects if o.get("part", "").startswith("sleeve")]

    def paint_cloth(o, color, ops, size=(1024, 512)):
        o.data.materials[0] = f.cloth(color, ops, size=size)

    st = T.shade_of(WHITE, 1.3)
    soft = ("grad", 0.55, 0.0, T.shade_of(WHITE), 0.28)
    paint_cloth(body, WHITE, [soft, ("vline", 0.25, 0.0016, st, True), ("vline", 0.75, 0.0016, st, True)])
    for o in sleeves:
        paint_cloth(o, WHITE, [("grad", 0.45, 1.0, T.shade_of(WHITE), 0.25), ("vline", 0.75, 0.002, st, True),
                               ("hline", 0.93, 0.008, st, 60)], (512, 512))
    for o, extra in ((skirt, []), (tier, [("hline", 0.90, 0.008, T.light_of(BLUEGRAY, 0.6), 150)])):
        paint_cloth(o, BLUEGRAY, extra)

    # ---- 半袖: 袖口へ向けてまっすぐ広がる形にする
    x0, x1 = f.x(0.14), max(v.co.x for o in sleeves for v in o.data.vertices)
    ax_z = f.z(1.378) - 0.006
    for o in sleeves:
        subdivide(o)
        for v in o.data.vertices:
            t = min(max((abs(v.co.x) - x0) / (x1 - x0), 0), 1)
            k = 1 + 0.30 * t ** 1.4
            v.co.y = f.arm_y + (v.co.y - f.arm_y) * k
            v.co.z = ax_z + (v.co.z - ax_z) * k - 0.006 * t
        shaded(o)

        def sfold(p, s=1 if o.get("part").endswith("R") else -1):
            a = math.atan2(p.z - ax_z, p.y - f.arm_y)
            x, u = abs(p.x), a * 0.04
            d = sum(crease(u, x, (a0 * 0.04, x0 - 0.02), (a1 * 0.04, x1 - 0.02), w)
                    for a0, a1, w in ((1.3, 0.4, 0.008), (2.2, 2.8, 0.007), (-0.3, -1.3, 0.008), (-2.0, -2.5, 0.006)))
            rad = Vector((0, p.y - f.arm_y, p.z - ax_z)).normalized()
            return d, rad * (-0.003 * d)

        paint_folds(o, sfold)

    # ---- 身頃: 裾をスカートに入れ、ウエストの上にたるみとしわ
    subdivide(body)
    shaded(body)
    cy, zw = f.cy, f.z(1.075)

    def bfold(p):
        th = math.atan2(p.x, p.y - cy)
        u = th * 0.11
        lines = (  # (u, z) の線分。u は中心からの周の長さ
            (0.012, 1.10, 0.040, 1.165), (-0.014, 1.095, -0.050, 1.15), (0.065, 1.085, 0.082, 1.16),
            (-0.070, 1.09, -0.092, 1.175), 
            (0.150, 1.10, 0.175, 1.20), (-0.150, 1.11, -0.170, 1.21), (0.230, 1.08, 0.245, 1.15),
            (-0.235, 1.085, -0.250, 1.16), (0.305, 1.10, 0.270, 1.18), (-0.300, 1.095, -0.268, 1.19),
            )
        d = sum(crease(u, p.z, (a, f.z(b)), (c, f.z(e)), 0.0065) for a, b, c, e in lines)
        puff = math.exp(-((p.z - zw - 0.022) / 0.018) ** 2) * (0.004 + 0.002 * math.sin(th * 13))
        rad = Vector((p.x, p.y - cy, 0)).normalized()
        return d * 0.9, rad * (puff - 0.0028 * d) if p.z < f.z(1.3) else Vector()

    paint_folds(body, bfold)

    # ---- スカート: ふぞろいの大きなひだ
    rnd = random.Random(8)
    folds = [(-math.pi + 2 * math.pi * (i + rnd.uniform(-0.2, 0.2)) / 15, rnd.uniform(0.55, 1.0),
              rnd.uniform(0.0, 0.22)) for i in range(15)]
    top_z, bot = f.z(1.075), f.z(1.075 - 0.505)
    for o in (skirt, tier):
        subdivide(o)
        shaded(o)

        def kfold(p):
            t = min(max((top_z - p.z) / (top_z - bot), 0), 1)
            th = math.atan2(p.x, p.y - cy)
            wave, shade = 0.0, 0.0
            for c, k, start in folds:
                d = (th - c + math.pi) % (2 * math.pi) - math.pi
                grow = min(max((t - start) * 1.8, 0), 1)
                wave += k * grow * (math.exp(-((d - 0.10) / 0.10) ** 2) - math.exp(-((d + 0.02) / 0.07) ** 2))
                if 0 > d + 0.02 > -0.12 or abs(d + 0.02) < 0.05:
                    shade = max(shade, k * grow)
                if t < 0.2:                               # ウエストの寄せじわ
                    shade = max(shade, max(0, 1 - ((d - 0.2) / 0.035) ** 2) * (0.2 - t) * 4 * (t > 0.06))
            rad = Vector((p.x, p.y - cy, 0)).normalized()
            return shade * 0.95, rad * (wave * (0.004 + 0.011 * t))

        paint_folds(o, kfold)

    # ---- 縫い目・帯・ボタン
    seam = f.mat((178, 186, 214))
    kseam = f.mat(BLUEGRAY_DARK)
    tb, tk, ts = bvh([body]), bvh([skirt, tier]), {s: bvh([o for o in sleeves if (o.data.vertices[0].co.x > 0) == (s > 0)])
                                                  for s in (1, -1)}

    def cast(tree, origin, d, gap):
        h = tree.ray_cast(origin, d)
        return None if h[0] is None else h[0] - d * gap

    def line(name, pts, r, m, weights="torso", closed=False, part="trim", hang=False):
        pts = [p for p in pts if p is not None]
        if len(pts) > 2:
            f.tube(name, pts, r, m, weights, closed=closed, seg=6, line=0, part=part, hang=hang)

    def ring(tree, z, gap, n=96):
        out = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            out.append(cast(tree, Vector((0, cy, z)) + d * 0.5, -d, gap))
        return out

    for s in (1, -1):
        line("sideseam", [cast(tb, Vector((s * 0.4, cy - 0.005, z)), Vector((-s, 0, 0)), 0.001)
                          for z in np.linspace(zw + 0.02, f.z(1.25), 16)], 0.0009, seam)
        line("shoulderseam", [cast(tb, Vector((s * x, cy - 0.008, 1.8)), Vector((0, 0, -1)), 0.001)
                              for x in np.linspace(f.x(0.055), f.x(0.115), 10)], 0.0009, seam)
        m0 = Vector((s * (f.x(0.135)), cy, f.z(1.345)))   # 袖付け
        pts = []
        for i in range(24):
            a = math.pi * i / 23
            d = Vector((0, math.cos(a), math.sin(a)))
            pts.append(cast(ts[s], m0 + d * 0.2, -d, 0.001))
        line("armhole", pts, 0.001, seam, "torso")
    for k in range(5):
        h = cast(tb, Vector((0, 0.6, zw + 0.035 + k * (f.z(1.245) - zw - 0.035) / 4)), Vector((0, -1, 0)), 0.0026)
        if h is not None:
            D._disc(f, "button", h, Vector((0, 1, 0)), 0.0055, f.mat((226, 232, 250), gloss=0.9))
            for dx in (-0.0017, 0.0017):
                D._disc(f, "hole", h + Vector((dx, 0.0033, 0)), Vector((0, 1, 0)), 0.0009, f.mat((110, 118, 156)))

    # ウエストの帯 (スカートの上端)
    def band_ring(z, gap):
        return ring(bvh([skirt, body]), z, gap)

    bm_ = f.mat((96, 120, 144))
    zt, zb = f.z(1.092), f.z(1.045)
    tree = bvh([skirt, body])
    rows = [[p for p in ring(tree, z, g)] for z, g in ((zt, 0.0045), ((zt + zb) / 2, 0.0055), (zb, 0.0055))]
    f.grid("waistband", rows, bm_, "torso", 0.0007, part="sash")
    tw = bvh([f.coll.objects[f.prefix + "_waistband"]])
    for z in (zt - 0.006, zb + 0.006):
        line("waiststitch", ring(tw, z, 0.0008), 0.0008, f.mat((158, 182, 204)), closed=True, part="sash")
    for th in (-2.6, -1.5, -0.55, 0.55, 1.5, 2.6):   # ベルト通し
        rows = []
        for z in np.linspace(zt + 0.006, zb - 0.006, 6):
            row = []
            for da in (-0.045, 0.0, 0.045):
                d = Vector((math.sin(th + da), math.cos(th + da), 0))
                row.append(cast(tw, Vector((0, cy, min(max(z, zb + 0.002), zt - 0.002))) + d * 0.5, -d, 0.004))
                row[-1].z = z
            rows.append(row)
        f.grid("loop", rows, f.mat((88, 112, 136)), "torso", 0.0007, loop=False, part="sash")
    w = lambda p: f.skirt_weights(p)
    for th in (-math.pi / 2, math.pi / 2, math.pi):  # 脇と後ろの縫い目
        d = Vector((math.sin(th), math.cos(th), 0))
        line("skirtseam", [cast(tk, Vector((0, cy, z)) + d * 0.6, -d, 0.0009) for z in np.linspace(zb - 0.004, bot + 0.004, 40)],
             0.0011, kseam, w, hang=True)
    # ---- 細い紺のタイ
    navy = f.mat(NAVY, gloss=0.3, shadow=(0.55, 0.55, 0.75))
    edge = f.mat(NAVY_EDGE, gloss=0.3)
    tfront = bvh([o for o in f.coll.objects if o.get("part") in ("body", "collar")])

    def on(x, z, gap=0.007):
        p = cast(tfront, Vector((x, 0.6, z)), Vector((0, -1, 0)), gap)
        return p if p is not None else Vector((x, 0.09, z))

    zk = f.z(1.335)
    k = on(0, zk, 0.009)
    before = set(bpy.data.objects)
    V.bow("tie", k, Vector((0, 1, 0.25)).normalized(), 0.033, navy, tail=0.0)
    for s, ln, out in ((1, 0.205, 0.040), (-1, 0.170, 0.030)):
        ys = [on(s * out * t, zk - ln * t, 0.0085).y for t in (0, 0.25, 0.5, 0.75, 1)]
        for j in range(1, 5):
            ys[j] = max(ys[j], ys[j - 1] - 0.012)
        pts = [Vector((s * (0.004 + out * t), ys[j] + 0.001 * j, zk - ln * t))
               for j, t in enumerate((0, 0.25, 0.5, 0.75, 1))]
        strip("tie_tail", pts, [0.007, 0.010, 0.012, 0.013], navy, (0, 1, 0), f.arm, "J_Bip_C_Chest", fold=0.0008)
        strip("tie_edge", [p + Vector((s * 0.0056 + s * 0.001 * j, 0.0016, 0)) for j, p in enumerate(pts)],
              [0.0032, 0.0042], edge, (0, 1, 0), f.arm, "J_Bip_C_Chest", line=0, fold=0.0008)
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = "other"
        o.parent = f.arm
        if not o.modifiers.get("arm"):
            o.modifiers.new("arm", "ARMATURE").object = f.arm
        solid = o.modifiers.get("outline")
        f.bind(o, "torso")
        if solid:
            o.modifiers.move(o.modifiers.find("arm"), 0)


# ---------------------------------------------------------------- 本体
def pose(arm):
    bpy.context.view_layer.update()
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * 0.215, 0.012, 0.915)), Vector((s * 0.35, -1, 0)), 0)
        V.aim_hand(arm, side, (s * 0.06, 0.10, -1), (-s, 0.05, -0.06))
        V.curl_fingers(arm, side, {"Index": (8, 12, 8), "Middle": (14, 18, 10), "Ring": (18, 24, 14), "Little": (20, 26, 16)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), 4))


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    for o in list(bpy.data.objects):
        if o.name.startswith(("Icosphere", "Hair")):
            bpy.data.objects.remove(o)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    gone = {i for i, m in enumerate(body.data.materials) if any(k in m.name for k in ("Tops", "Shoes", "HairBack"))}
    bmesh.ops.delete(bm, geom=[x for x in bm.faces if x.material_index in gone], context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    head = arm.matrix_world @ arm.data.bones[HEAD].head_local
    materials(face, body)
    V.add_underwear(arm, body)                      # 既存の下着をそのまま
    outfits.OUTFITS["white"] = "白ブラウスと青灰スカート"
    outfits._BUILDERS["white"] = build_outfit
    ctx = outfits.Ctx(V, arm, body, head)
    coll = outfits.build_outfit("white", ctx)
    outfits.follow_underwear(ctx)
    V.add_outline(body, 0.0008)
    V.shape_mouth(face, shrink=0.40, lift=0.0)      # 口だけ少し小さく (顔の他の形は素のまま)
    skirt_bvh = bvh([o for o in coll.objects if o.get("part") in ("skirt", "hem", "sash", "body", "collar")])
    hair, knot = make_hair(arm, face, body, head, skirt_bvh)
    before = set(bpy.data.objects)
    hair_accessories(arm, head, knot, hair[0])
    acc = list(set(bpy.data.objects) - before)
    pose(arm)
    mh.settle(V, arm, hair)
    for name, objs in (("hair_white", hair + acc),):
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
        for o in objs:
            mh.move_to(o, c)
    return arm


def render(arm):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8 if V.QUICK else 24
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 48
    sc.cycles.filter_width = 1.3
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = True
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    head = V.pbhead(arm, HEAD)
    full = (1.80, (0, 0, 0.855), (800, 1450))
    views = {"front": (0,) + full, "angle": (35,) + full, "side": (90,) + full, "back": (180,) + full,
             "face": (0, 0.46, (0, 0, head.z + 0.05), (900, 900)),
             "face34": (32, 0.50, (0, 0, head.z + 0.04), (900, 900)),
             "chest": (20, 0.62, (0, 0, 1.17), (900, 900))}
    only = [a.split("=")[1].split(",") for a in V.ARGS if a.startswith("--views=")]
    only = only[0] if only else ["front", "angle", "side", "back", "face", "face34"]
    scale = 0.6 if V.QUICK else 1.0
    for name in only:
        yaw, size, tgt, res = views[name]
        y = math.radians(yaw)
        co.location = Vector(tgt) + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        sc.render.resolution_x, sc.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
        path = os.path.join(OUT, name + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path)
        a = V.get_px(img)
        bpy.data.images.remove(img)
        al = a[..., 3:4]
        a[..., :3] = a[..., :3] * al + np.array([0.965, 0.962, 0.975], np.float32) * (1 - al)
        a[..., 3] = 1
        im = bpy.data.images.new("bg", a.shape[1], a.shape[0], alpha=True)
        im.pixels.foreach_set(a[::-1].ravel())
        im.filepath_raw, im.file_format = path, "PNG"
        im.save()
        bpy.data.images.remove(im)


def compare():
    """参考と描画を横に並べる。"""
    paths = [REF] + [os.path.join(OUT, n + ".png") for n in ("front", "angle", "back", "face")]
    if not all(os.path.isfile(p) for p in paths):
        return
    H = 1280
    cols = []
    for p in paths:
        img = bpy.data.images.load(p)
        w, h = img.size
        nw = int(w * H / h) if "face" not in os.path.basename(p) else 900
        nh = H if "face" not in os.path.basename(p) else int(h * 900 / w)
        img.scale(nw, nh)
        a = V.get_px(img)
        bpy.data.images.remove(img)
        col = np.ones((H, nw, 4), np.float32)
        col[(H - nh) // 2:(H - nh) // 2 + nh] = a
        cols += [col, np.ones((H, 12, 4), np.float32)]
    out = np.concatenate(cols[:-1], 1)
    out[..., 3] = 1
    im = bpy.data.images.new("cmp", out.shape[1], H, alpha=True)
    im.pixels.foreach_set(out[::-1].astype(np.float32).ravel())
    im.filepath_raw, im.file_format = os.path.join(OUT, "compare.png"), "PNG"
    im.save()


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    arm = build()
    render(arm)
    compare()
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "white.blend"), compress=True)
    print("DONE")
