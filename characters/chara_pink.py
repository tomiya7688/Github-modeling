"""桃色の長い髪の女の子 (薄桃ブラウス + 黒のハイウエストサスペンダースカート + 黒の長い靴下)。
土台: bases/Victoria_Rubin.vrm (素顔 1 と素体。形は変えず、色で特徴を出す。口だけ少し小さく)。
実行: blender -b --factory-startup -t 2 --python-exit-code 1 --python chara_pink.py -- [--quick] [--views=front,face]
出力: output/pink/ (compare.png, pink.blend)

服は outfits の仕組みに "pink_jirai" として登録する (部品ごとの色・柄、飾り、体型調整がそのまま使える)。
髪型 (docs/hair_guide.md の順で決めたもの): ツーサイドアップ + 腰下までのゆるい波。
  分け目はつむじ放射 / 束ね位置は頭の左右上 (黒リボン) / 前髪は目の上の束感 / もみあげは胸まで / 毛先はゆるく外へ。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math, os, random, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "pink")
REF = os.environ.get("PINK_REF", "/root/.claude/uploads/22df2a8b-3cc9-57bf-bd5d-3f7f4b6326ef/0ef85abf-image.webp")
os.environ["MAID_FACE"] = "1"
os.environ["MAID_OUT"] = OUT
sys.path.insert(0, ROOT)

import bpy, bmesh
import numpy as np
from mathutils import Vector

import vr_maid as V
import maid_hair as mh
import hair_style
import outfits
import outfit_templates as T

KEY = "pink_jirai"
NAME = "薄桃ブラウスと黒サスペンダースカート"
BLOUSE = (242, 206, 226)
BLACK = (68, 58, 80)
CORSET = (58, 49, 70)
LACE = (24, 19, 31)
FRILL_BK = (84, 72, 98)
DEEP = (0.34, 0.27, 0.48)                     # 黒い布のしわが見える濃い影
# 根元から毛先まで桃色 (毛先は少し淡く明るい)
HAIR_PAL = {"stops": mh.PALETTE["stops"], "grad": [(226, 166, 206), (242, 188, 224), (240, 184, 222), (246, 200, 232),
                                                   (252, 222, 242)],
            "dark": (208, 134, 186), "light": (255, 238, 250), "ring": (255, 240, 250),
            "shadow": (0.86, 0.66, 0.82), "shadow_back": (0.83, 0.63, 0.82)}


# ================================================================ 顔の色
def paint_iris(a):
    a = a.copy()
    a[..., :3] = V.ramp(V.luma(a), [(0.10, (48, 8, 78)), (0.28, (102, 24, 148)), (0.48, (168, 52, 206)),
                                    (0.68, (224, 112, 240)), (0.88, (252, 208, 255))])
    s = a.shape[1] / 1024
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]] / s
    on = a[..., 3] > 0.5
    for cx in (256, 768):
        low = np.clip(1 - (((xx - cx) / 70) ** 2 + ((yy - 318) / 36) ** 2), 0, 1) * on
        V.blend(a, low * 0.8, np.array((1.0, 0.72, 1.0), np.float32))
        for hx, hy, rx, ry in ((cx - 30, 226, 24, 28), (cx + 30, 290, 11, 11), (cx + 14, 312, 6, 6)):
            a[..., :3][((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1 & on] = 1.0
    return a


def paint_face(a):
    """頬の赤みを足すだけ (形や描き込みはそのまま)。"""
    a = a.copy()
    s = a.shape[1] / 1024
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]] / s
    for cx in (322, 702):
        k = np.clip(1 - (((xx - cx) / 70) ** 2 + ((yy - 668) / 30) ** 2), 0, 1) ** 1.3
        V.blend(a, k * 0.45, np.array((1.0, 0.60, 0.68), np.float32))
    return a


def materials(body, face):
    lin, toon = V.lin, V.toon

    def tex(o, key):
        return V.tex_of(next(m for m in o.data.materials if key in m.name))

    skin = V.new_img("body_pink", V.paint_body_tex(V.get_px(tex(body, "Body_00_SKIN"))))
    iris = V.new_img("iris_violet", paint_iris(V.get_px(tex(face, "EyeIris"))))
    cheek = V.new_img("face_pink", paint_face(V.get_px(tex(face, "Face_00_SKIN"))))
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n, img = m.name, V.tex_of(m)
            if "Body_00_SKIN" in n:
                nm = toon(n, skin, shadow=(0.86, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Face_00_SKIN" in n:
                nm = toon(n, cheek, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = toon(n, iris, shadow=(0.85, 0.8, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = toon(n, img, tint=lin((190, 120, 164)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n or "Eyeline" in n:
                nm = toon(n, img, tint=lin((104, 44, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = toon(n, img, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm


# ================================================================ 髪
def side_locks(s, sk):
    """ツーサイドアップの細めの束: 大束 3 つで毛先をそろえる。"""
    rnd = random.Random(51 if s > 0 else 63)
    out = []
    for i in range(10):
        g = i % 3
        out.append({"name": "up_%s%02d" % (sk, i), "ang": 2 * math.pi * i / 10 + rnd.uniform(-0.15, 0.15),
                    "rad": rnd.uniform(0.5, 1.0), "len": [1.0, 0.9, 0.8][g] + rnd.uniform(-0.04, 0.0),
                    "ph": g * 0.8 + (0.4 if s > 0 else 1.3), "amp": 0.030, "w": rnd.uniform(0.032, 0.048),
                    "flare": [0.02, -0.015, 0.01][g], "curl": (35.0, -30.0, 22.0)[g],
                    "to": (2 * math.pi * g / 3 + 0.3, 0.7)})
    return out


def hair_definition():
    strands = [dict(st, gap=st.get("gap", 0.012) + 0.012) for st in mh.FRAME + mh.SIDES]
    return {"crown": mh.CROWN, "bangs": mh.BANGS, "strands": strands,
            "sheets": [dict(mh.BACK, n=19, half=0.108, end=-0.64, spread=0.9, amp=0.030, flick=0.35,
                            w=(0.058, 0.076), thin=0.9, prof=(0.5, 0.45, 1.7))],
            "bundles": [{"spine": [(0.102, -0.012, 0.165), (0.160, -0.030, 0.158), (0.200, -0.040, 0.075),
                                   (0.192, -0.040, -0.040), (0.222, -0.050, -0.165), (0.262, -0.055, -0.270),
                                   (0.258, -0.060, -0.380)],
                         "radius": [(0, 0.005), (0.12, 0.022), (0.4, 0.040), (0.65, 0.038), (1.0, 0.024)],
                         "locks": side_locks, "points": 18, "gather": 0.75, "curl_from": 0.78, "tip": 2.0}],
            "palette": HAIR_PAL}


def make_hair(arm, face, body, head):
    b = hair_style.Builder(V, head, face, body, hair_definition())
    A, B = b.build()
    head_m, back_m = b.materials("pink_")
    objs = [A.mesh("pink_headhair", head_m), B.mesh("pink_backhair", back_m)]
    for o in objs:
        mh.attach(arm, o)
        V.add_outline(o, 0.0009)
    coll = mh.collection("pink_two_side_up")
    for o in objs:
        mh.move_to(o, coll)
    ribbon = V.mat("hair_ribbon", BLACK, shadow=(0.6, 0.52, 0.72), rim=0.2)
    before = set(bpy.data.objects)
    for s in (1, -1):
        c = head + Vector((s * 0.128, 0.030, 0.170))
        V.bow("tie_bow_%s" % ("R" if s > 0 else "L"), c, Vector((s * 0.45, 1, 0.25)).normalized(), 0.070, ribbon,
              tail=2.3, roll=-s * 0.22, group=hair_style.HEAD_BONE, arm=arm)
    for o in set(bpy.data.objects) - before:
        mh.move_to(o, coll)
    return objs


# ================================================================ 服
def adopt(f, before, part, weights="torso", hang=False):
    """V の部品関数で作った物を衣装に入れて、骨に追従させる。"""
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = part
        f.bind(o, weights, hang=hang)
        o.modifiers.move(o.modifiers.find("arm"), 0)


def vbow(f, name, c, n, w, rgb, part="other", tail=1.0, roll=0.0, weights="torso", hang=False):
    before = set(bpy.data.objects)
    V.bow(name, c, n.normalized(), w, f.mat(rgb, gloss=0.15), tail=tail, roll=roll)
    adopt(f, before, part, weights, hang)


def ellipsoid(f, name, c, rx, ry, rz, m, part="other"):
    nu, nv = 24, 9
    rows = []
    for j in range(nv):
        e = -math.pi / 2 + math.pi * j / (nv - 1)
        k = max(math.cos(e), 0.03)
        rows.append([c + Vector((rx * k * math.cos(a), ry * math.sin(e), rz * k * math.sin(a)))
                     for a in (2 * math.pi * i / nu for i in range(nu))])
    return f.grid(name, rows, m, "torso", 0.0005, part=part)


def wrinkle(ob, fn):
    """布のしわ: 頂点を fn(座標) だけ動かす。"""
    for v in ob.data.vertices:
        v.co += fn(v.co)
    ob.data.update()


def blouse(f):
    top = T.top(f, BLOUSE, hem_z=1.03, sleeve=0.95, ease=0.008, collar="peter", neck=0.040, frill=True,
                frill_color=(250, 224, 238), drape=0.75, sleeve_loose=0.020, placket=False)
    cy = f.cy

    def torso_fold(p):                      # 腰帯へたくし込むしわ
        d = Vector((p.x, p.y - cy, 0))
        if d.length < 1e-4:
            return Vector()
        th = math.atan2(d.x, d.y)
        k = math.exp(-((p.z - f.z(1.175)) / 0.035) ** 2)
        return d.normalized() * (0.0042 * k * max(0.0, math.sin(th * 17 + 2.2 * math.sin(th * 5) + p.z * 60)))

    wrinkle(top, torso_fold)
    for s, side in ((1, "R"), (-1, "L")):
        sl = next(o for o in f.coll.objects if o.get("part") == "sleeve_" + side)
        x_end = max(v.co.x * s for v in sl.data.vertices)
        axis = Vector((0, f.arm_y + 0.012, f.z(1.368)))

        def fold(p, s=s, x_end=x_end, axis=axis):
            d = Vector((0, p.y - axis.y, p.z - axis.z))
            x = p.x * s
            a = math.atan2(d.y, d.z)
            k = (math.exp(-((x - f.x(0.33)) / 0.040) ** 2) + 1.3 * math.exp(-((x - x_end + 0.050) / 0.040) ** 2))
            puff = 0.011 * math.exp(-((x - x_end + 0.050) / 0.040) ** 2)        # 袖口の手前をふくらませる
            return d.normalized() * (puff + 0.0055 * k * max(0.0, math.sin(x * 190 + a * 2 + math.sin(a * 3))))

        wrinkle(sl, fold)
        # 袖口: 黒いひもと蝶結び、その先の広いフリル
        xc = x_end - 0.020
        ring = [v.co.copy() for v in sl.data.vertices if abs(v.co.x * s - x_end) < 0.006]
        c = sum(ring, Vector()) / len(ring)
        ring.sort(key=lambda p: math.atan2(p.y - c.y, p.z - c.z))
        radial = [Vector((0, p.y - c.y, p.z - c.z)).normalized() for p in ring]
        R = sum((p - c).length for p in ring) / len(ring)
        f.grid("cuffband_" + side, [[Vector((s * x, c.y, c.z)) + d * (R * 0.90) for d in radial]
                                    for x in (x_end - 0.034, x_end + 0.002)], f.mat(BLOUSE), "arm", 0.0007,
               part="cuff_" + side)
        f.frill("cuffruffle_" + side, [Vector((s * x_end, c.y, c.z)) + d * (R * 0.90) for d in radial],
                [d * 0.55 + Vector((s, 0, 0)) for d in radial], radial, 0.040, f.mat(BLOUSE), "arm", pleats=14,
                part="cuff_" + side)
        for x in (x_end - 0.030, x_end - 0.006):
            f.tube("cufflace_" + side, [Vector((s * x, c.y, c.z)) + d * (R * 0.90 + 0.003) for d in radial], 0.0022,
                   f.mat(LACE), "arm", closed=True, part="other")
        n = Vector((0, 0.55, 0.85)).normalized()
        vbow(f, "cuffbow_" + side, Vector((s * (x_end - 0.018), c.y, c.z)) + n * (R + 0.006), n, 0.046, LACE,
             tail=2.1, roll=-s * math.pi / 2, weights="arm")
    # 前立てと左右のピンタック
    zt = f.z(1.335)
    for x, r, rgb in ((-0.010, 0.0016, BLOUSE), (0.010, 0.0016, BLOUSE), (-0.038, 0.0014, BLOUSE),
                      (0.038, 0.0014, BLOUSE), (-0.049, 0.0014, BLOUSE), (0.049, 0.0014, BLOUSE)):
        path = [f.surface(top, x, zt - (zt - f.z(1.16)) * k / 14, gap=0.0014) for k in range(15)]
        f.tube("pintuck", [p for p in path if p], r, f.mat(rgb), "torso", part="body", line=0.0005)
    for s in (1, -1):
        path = [f.surface(top, s * 0.019, zt - (zt - f.z(1.165)) * k / 12, gap=0.003) for k in range(13)]
        path = [p for p in path if p]
        f.frill("placketfrill", path, [Vector((s, 0.25, 0))] * len(path), [Vector((0, 1, 0))] * len(path), 0.017,
                f.mat((250, 226, 240)), "torso", closed=False, pleats=13, part="trim")
    for k in range(4):
        p = f.surface(top, 0.0, f.z(1.275) - 0.030 * k, gap=0.005)
        if p:
            ellipsoid(f, "button", p, 0.0058, 0.004, 0.0058, f.mat(LACE, gloss=0.9))
    # 胸元の黒リボンと桃色のブローチ
    p = f.surface(top, 0.0, f.z(1.342), gap=0.020)
    vbow(f, "chestbow", p, Vector((0, 1, 0.15)), 0.092, LACE, tail=0)
    for s in (1, -1):                                  # 垂れは服の面に沿わせて下げる
        rows = []
        for k in range(9):
            t = k / 8
            x = s * (0.007 + 0.024 * t)
            z = p.z - 0.008 - 0.100 * t
            w = 0.008 + 0.006 * t
            row = []
            for j in (-1, 0, 1):
                xx = x + j * w
                zz = z + (0.010 if k == 8 and j == 0 else 0)
                h = f.surface(top, xx, zz, gap=0.011 - 0.004 * t + (0.0015 if j == 0 else 0))
                row.append(h if h else Vector((xx, p.y, zz)))
            rows.append(row)
        f.grid("chesttail", rows, f.mat(LACE, gloss=0.15), "torso", 0.0008, loop=False, part="other")
    q = p + Vector((0, 0.018, 0.001))
    ellipsoid(f, "brooch_rim", q, 0.0125, 0.0055, 0.0160, f.mat((236, 232, 244), gloss=0.9))
    ellipsoid(f, "brooch_gem", q + Vector((0, 0.0045, 0)), 0.0090, 0.0055, 0.0122, f.mat((226, 62, 170), gloss=1.0))
    for i in range(14):
        a = 2 * math.pi * i / 14
        ellipsoid(f, "brooch_bead", q + Vector((0.0128 * math.cos(a), 0.003, 0.0163 * math.sin(a))),
                  0.0024, 0.0024, 0.0024, f.mat((252, 250, 255), gloss=1.0))
    return top


def ruffle(f, name, path, out, width, amp, waves, m, weights):
    """裾の大きく波打つフリル (下へ行くほど波が深い)。"""
    n, nv = waves * 10, 6
    P, O = V.resample(path, n, True), V.resample(out, n, True)
    rows = []
    for j in range(nv):
        t = j / (nv - 1)
        row = []
        for i in range(n):
            ph = 2 * math.pi * i / 10
            o = O[i].normalized()
            a = amp * t ** 0.8 * (math.sin(ph) + 0.3 * math.sin(ph * 0.37 + 1.0))
            row.append(P[i] + o * (width * 0.45 * t + a) +
                       Vector((0, 0, -width * t * (1 + 0.10 * math.sin(ph * 0.5 + i * 0.07)))))
        rows.append(row)
    ob = f.grid(name, rows, m, weights, 0, part="hem", hang=True)
    ob.data.materials.append(f.mat((52, 43, 64), shadow=DEEP))           # 波の谷は一段濃く塗る
    for p in ob.data.polygons:
        i = min(p.vertices) % n
        p.material_index = 1 if p.center.z < path[0].z and math.sin(2 * math.pi * (i + 0.5) / 10) < -0.35 else 0
    V.add_outline(ob, 0.0007)


def skirt(f):
    """ハイウエストの腰帯 + ひだのあるフレアスカート (ひざ上) + 裾フリル。"""
    cy, N = f.cy, 144
    sec = lambda z, e: [r + e for r in f.section([f.torso] if z > f.z(1.0) else [f.torso, f.legs[1], f.legs[-1]],
                                                 z, cy, n=N, default=0.05)]
    around = lambda z, i, r: f.around(z, cy, 2 * math.pi * i / N, r)
    hi, mid = f.z(1.165), f.z(1.070)
    zs = [hi + (mid - hi) * j / 10 for j in range(11)]
    belt = []
    for j, z in enumerate(zs):
        r = sec(z, 0.0135)
        belt.append([around(z, i, r[i]) for i in range(N)])
    corset = f.grid("corset", belt, f.mat(CORSET, shadow=DEEP), "torso", 0.0009, part="sash")
    for row in (belt[0], belt[-1]):
        f.tube("corset_edge", row, 0.0030, f.mat(FRILL_BK), "torso", closed=True, part="sash")

    top_z, bottom = mid + 0.004, f.z(0.728)
    k = 36
    R, rows = None, []
    for j in range(k):
        t = j / (k - 1)
        z = top_z + (bottom - top_z) * t
        r = sec(z, 0.013)
        R = [max(a, b) for a, b in zip(r, R)] if R else r
        if not j:
            r0 = R
        avg = sum(R) / N
        row = []
        for i in range(N):
            th = 2 * math.pi * i / N
            base = R[i] + (max(avg, R[i]) - R[i]) * T.smooth01(t * 2.2) * 0.5 + 0.118 * t ** 1.15
            w = math.sin(th * 14 + 0.9 * math.sin(th * 3 + 1.0))
            w = math.copysign(abs(w) ** 0.7, w) + 0.25 * math.sin(th * 31 + 4 * t)     # 大きいひだ + 細かいしわ
            row.append(around(z + 0.008 * t * t * math.sin(th * 7 + 1.3), i,
                              max(base + (0.003 + 0.027 * t) * w * T.smooth01(t * 4), r0[i])))
        rows.append(row)
    wt = lambda p: f.skirt_weights(p)
    f.grid("skirt", rows, f.mat(BLACK, shadow=DEEP), wt, part="skirt", hang=True)
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in rows[-1]]
    ruffle(f, "hemfrill", [p + o * 0.001 for p, o in zip(rows[-1], out)], out, 0.066, 0.015, 30,
           f.mat(FRILL_BK, shadow=DEEP), wt)
    f.tube("hemseam", [p + o * 0.002 for p, o in zip(rows[-1], out)], 0.0022, f.mat(LACE), wt, closed=True,
           part="hemline", hang=True)

    # 編み上げ: 正面と左右の脇
    lace, eye = f.mat(LACE, gloss=0.5), f.mat((196, 184, 214), gloss=1.0)

    def on_belt(th, z, gap=0.003):
        d = Vector((math.sin(th), math.cos(th), 0))
        h = f._ray(tree, Vector((0, cy, z)), d)
        return Vector((0, cy, z)) + d * ((h or 0.1) + gap)

    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co for v in corset.data.vertices], [list(p.vertices) for p in corset.data.polygons])
    levels = [f.z(z) for z in (1.155, 1.133, 1.111, 1.089)]
    for th0, half, size in ((0.0, 0.25, 0.038), (1.35, 0.17, 0.024), (-1.35, 0.17, 0.024)):
        for a, b in zip(levels, levels[1:]):
            for s in (1, -1):
                f.tube("lacing", [on_belt(th0 + s * half * (1 - 2 * t / 6), a + (b - a) * t / 6,
                                          0.0035 + 0.0008 * s) for t in range(7)], 0.0024, lace, "torso",
                       part="other")
        for z in levels:
            for s in (1, -1):
                ellipsoid(f, "eyelet", on_belt(th0 + s * half, z, 0.002), 0.0040, 0.0034, 0.0040, eye)
        p = on_belt(th0, levels[-1], 0.010)
        vbow(f, "lacebow", p, Vector((math.sin(th0), math.cos(th0), 0.05)), size, LACE, tail=2.6)


def suspenders(f, top):
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co for v in top.data.vertices], [list(p.vertices) for p in top.data.polygons])

    def hit(o, d):
        h = tree.ray_cast(o, d)
        return None if h[0] is None else h[0] - d * 0.006

    for s in (1, -1):
        xz = lambda t: (s * (0.066 + 0.018 * t), f.z(1.158) + (f.z(1.372) - f.z(1.158)) * t)
        front = [hit(Vector((xz(k / 12)[0], 0.7, xz(k / 12)[1])), Vector((0, -1, 0))) for k in range(13)]
        over = [hit(Vector((s * 0.086, y, f.z(1.44))), Vector((0, 0, -1))) for y in (0.012, -0.008, -0.028)]
        back = [hit(Vector((xz(k / 12)[0], -0.7, xz(k / 12)[1])), Vector((0, 1, 0))) for k in range(12, -1, -1)]
        pts = [p for p in front + over + back if p]
        side = Vector((s, 0, 0))
        f.grid("strap", [[p + side * dx for dx in (-0.012, 0.0, 0.012)] for p in pts], f.mat(BLACK, shadow=DEEP), "torso", 0.0008,
               loop=False, part="strap")
        # 外側の黒フリル (胸の上から背中の上まで)
        edge = [p for p in pts if p.z > f.z(1.20)]
        outs, nrm = [], []
        for i, p in enumerate(edge):
            t = i / (len(edge) - 1)
            k = 0.45 + 0.75 * math.sin(math.pi * t) ** 0.7                 # 肩でいちばん広い
            n = Vector((0, p.y - f.cy, max(0.0, p.z - f.z(1.30)) * 2)).normalized()
            outs.append((side + n * 0.45) * k)
            nrm.append(n)
        V_frill_taper(f, "strapfrill", [p + side * 0.010 for p in edge], outs, nrm, 0.030, 17)


def V_frill_taper(f, name, path, outs, normals, width, pleats):
    before = set(bpy.data.objects)
    V.frill_taper(name, path, outs, normals, width, pleats, 0.0060, f.mat(FRILL_BK, shadow=DEEP))
    adopt(f, before, "trim")


def build_clothes(f):
    top = blouse(f)
    suspenders(f, top)
    skirt(f)
    T.socks(f, (44, 37, 52), top_z=0.695, band=(84, 72, 98), ease=0.0026)
    T.shoes(f, color=(40, 33, 48), sole_color=(28, 23, 34), style="strap", accent=(70, 58, 84), gloss=0.8)


# ================================================================ 本体
def lift_bra_straps(body):
    """vr_maid の肩ひもは、肩の上を測る光線が体の内側から出ると点が脚まで落ちる (黒い靴下から白く出る)。
    落ちた点だけ肩の上へ戻す。下着の形と色は変えない。"""
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    tree = V.bvh_of(body, mats=skin)
    for o in bpy.data.objects:
        if o.name.startswith("bra_strap"):
            for v in o.data.vertices:
                if v.co.z < 1.1:
                    h = tree.ray_cast(Vector((v.co.x, v.co.y, 1.46)), Vector((0, 0, -1)))
                    v.co.z = (h[0].z if h[0] else 1.40) + 0.003


def pose(arm):
    bpy.context.view_layer.update()
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * 0.262, 0.035, 0.975)), Vector((s * 0.7, -0.7, 0)), 0)
        V.aim_hand(arm, side, (s * 0.28, 0.10, -1), (-s, 0.12, -0.2))
        V.curl_fingers(arm, side, {"Index": (8, 14, 10), "Middle": (16, 22, 16), "Ring": (22, 28, 20),
                                   "Little": (24, 30, 22)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), 4))
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, "J_Bip_%s_UpperLeg" % side, V.Q((0, 1, 0), s * 1.0))


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    imp = V.import_vrm("Victoria_Rubin")
    arm, face, body = imp["Armature"], imp["Face"], imp["Body"]
    bpy.data.objects.remove(imp["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    bm = bmesh.new()                                   # 元の服・靴・後ろ髪を外して素体にする
    bm.from_mesh(body.data)
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.to_mesh(body.data)
    bm.free()
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    materials(body, face)
    V.add_underwear(arm, body)
    lift_bra_straps(body)
    outfits.OUTFITS[KEY], outfits._BUILDERS[KEY] = NAME, build_clothes
    ctx = outfits.Ctx(V, arm, body, head)
    outfits.build_outfit(KEY, ctx)
    outfits.follow_underwear(ctx)
    V.add_outline(body, 0.00105)
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    hair = make_hair(arm, face, body, head)
    pose(arm)
    mh.settle(V, arm, hair)
    return arm


def compare():
    """参考画像 | 正面 | 斜め | 後ろ | 顔 を 1 枚に並べる。"""
    H = 1200
    tiles = []
    for path in (REF, *(os.path.join(OUT, n + ".png") for n in ("front", "angle", "back", "face"))):
        if not os.path.isfile(path):
            continue
        img = bpy.data.images.load(path)
        w, h = img.size
        hh = H if not path.endswith("face.png") else H * 3 // 4
        img.scale(w * hh // h, hh)
        a = V.get_px(img)
        bpy.data.images.remove(img)
        t = np.ones((H, a.shape[1], 4), np.float32)
        t[(H - hh) // 2:(H - hh) // 2 + hh] = a
        t[..., 3] = 1
        tiles.append(t)
    a = np.concatenate(tiles, 1)
    img = V.new_img("compare", a)
    img.filepath_raw = os.path.join(OUT, "compare.png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


if __name__ == "__main__":
    arm = build()
    V.render(arm)
    compare()
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "pink.blend"), compress=True)
    print("DONE")
