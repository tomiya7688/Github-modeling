"""girl_pink.py / girl_white.py の共通部品 (素体 mmd_base は変更しない)。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb
from girl_blue_gothic_common import bvh, push_out

V = Vector
TAU = math.tau
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None


# ====================================================================
# 服の部品
# ====================================================================
def skirt_rings(b, z0, z1, r_end, off, pleat, segs=192, rows=28, power=0.8, folds=16,
                sway=(0.0, 0.0)):
    """腰から広がる裾。胴と脚の外側になるように段ごとに広げる (girl_maid と同じ考え方)。

    sway: 裾をなびかせるずれ (基準単位の x, y)。
    """
    w, f, bk = b.section(z0)
    r_end = r_end * (0.4 + 0.6 * max(b.params.hips, b.params.waist))
    rings, need = [], 1.0
    for i in range(rows):
        t = i / (rows - 1)
        g = t ** power
        z = z0 + (z1 - z0) * t
        rx = (w + off) + (r_end - w - off) * g
        ry = [d + off + (r_end * 0.84 - d - off) * g for d in (f, bk)]
        out = max(math.hypot(x / rx, y / ry[y > 0]) for x, y in b.body_ring(z, off))
        need = max(need * 0.98 ** (23 / (rows - 1)), out)
        rx, ry = rx * need, [v * need for v in ry]
        ring = []
        for k in range(segs):
            a = TAU * k / segs
            s, c = math.sin(a), math.cos(a)
            d = ry[0] if c > 0 else ry[1]
            fold = 1 + pleat * t ** 0.9 * max(math.sin(folds * a)
                                              + 0.35 * math.sin(folds * 2 * a + 1.3), -0.4)
            ring.append(b.p(rx * s * fold + sway[0] * t * t, -d * c * fold + sway[1] * t * t,
                            z + 0.006 * t ** 2 * math.sin(folds * a + 1.6)))
        rings.append(ring)
    return rings


def hem_frill(rings, length, amp, waves, mat, name="HemFrill"):
    edge = rings[-1]
    down = [(edge[i] - rings[-3][i]).normalized() for i in range(len(edge))]
    rad = [V((p.x, p.y, 0)).normalized() for p in edge]
    return mb.frill(edge, down, mat, length=length, waves=waves, amp=amp, closed=True,
                    normal=rad, name=name)


def paint_folds(ob, rings, mat, folds, th=-0.72):
    """ひだの谷に影色を塗る (ob は rings から作った loft。モディファイアを足す前でも後でもよい)。"""
    ob.data.materials.append(mat)
    idx = len(ob.data.materials) - 1
    n, rows = len(rings[0]), len(rings)
    for i, poly in enumerate(ob.data.polygons[:(rows - 1) * n]):
        row, k = divmod(i, n)
        a = TAU * (k + 0.5) / n
        if row >= rows * 0.18 and math.sin(folds * a) < th + 0.4 * row / rows - 0.25:
            poly.material_index = idx


def band_loft(b, name, z0, z1, off, mat, thick=0.0025, rows=12, segs=96):
    zs = [z0 + (z1 - z0) * i / (rows - 1) for i in range(rows)]
    ob = mb.loft(name, [b.torso_ring(z, off, segs) for z in zs], mat, cap=False)
    mb.apply_solidify(ob, thick)
    return ob


def arm_ring(b, side, t, rad, segs=48):
    p, d = b.arm_point(side, t)
    a = d.orthogonal().normalized()
    c = d.cross(a)
    return [p + (a * math.cos(TAU * k / segs) + c * math.sin(TAU * k / segs)) * rad
            for k in range(segs)], p, d


def sleeve(b, side, spec, mat, name="Sleeve", ripple=0.0):
    """腕に沿う袖。spec: [(t, 素の腕からの余り(基準単位)), ...]。両端は開ける。"""
    pts = [b.arm_point(side, t)[0] for t, _ in spec]
    rad = [b.arm_radius(t) + e * b.k for t, e in spec]
    ob = mb.tube(name, pts, rad, mat, segs=36, n=64, cap=False)
    if ripple:                                  # 袖口側のしわ
        me = ob.data
        n = 36
        for i in range(64):
            ring = [me.vertices[i * n + k] for k in range(n)]
            c = sum((v.co for v in ring), V()) / n
            f = i / 63
            for k, v in enumerate(ring):
                v.co = c + (v.co - c) * (1 + ripple * max(f - 0.4, 0) * math.sin(9 * TAU * k / n))
    mb.apply_solidify(ob, 0.002)
    return ob


def cuff_frill(b, side, t, extra, mat, length=0.026, waves=13, direction=1.0):
    r, p, d = arm_ring(b, side, t, b.arm_radius(t) + extra * b.k)
    down = [((v - p).normalized() * 0.45 + d * direction).normalized() for v in r]
    return mb.frill(r, down, mat, length=length, waves=waves, amp=0.0055, closed=True,
                    normal=[(v - p).normalized() for v in r], name="CuffFrill")


def shoes(b, mat, sole):
    F = b.params.foot
    k = b.k * F
    for side in (-1, 1):
        x = side * b.leg_x
        P = lambda y, z: b.p(x, 0.012 + (y - 0.012) * F, z * F)
        # かかとは素体の足 (後端 y≈0.06) を包むように後ろまで伸ばして丸める
        mb.tube("Shoe", [P(y, z) for y, z in ((0.058, 0.034), (0.022, 0.040), (-0.035, 0.033),
                                              (-0.085, 0.025), (-0.108, 0.022))],
                [v * k for v in (0.024, 0.033, 0.035, 0.033, 0.014)], mat,
                rb=[v * k for v in (0.027, 0.031, 0.029, 0.023, 0.012)], segs=28, n=30,
                round_ends=True)
        mb.tube("Sole", [P(y, 0.010) for y in (0.064, 0.022, -0.035, -0.085, -0.108)],
                [v * k for v in (0.022, 0.035, 0.037, 0.035, 0.014)], sole, rb=0.010 * k,
                segs=24, n=30)
        strap = [P(-0.006 + 0.0 * a, 0.043) + V((0.029 * k * math.cos(a), 0, 0.031 * k * math.sin(a)))
                 for a in (math.pi * i / 10 for i in range(11))]
        mb.tube("ShoeStrap", strap, 0.0065 * F, mat, rb=0.0025, up=(0, 1, 0), segs=10, n=24)


# ====================================================================
# 髪
# ====================================================================
LOCK = [0.45, 0.85, 1.0, 0.96, 0.82, 0.55, 0.02]


def surf(b, head, u, deg, off=0.016):
    return head.surface(u, math.radians(deg), off * b.hk)


def bangs(b, head, mat, table, thick=0.0055):
    """table: (毛先の角度, 毛先の高さu, 半幅, 根元の角度)。"""
    S = lambda *a: surf(b, head, *a)
    for i, (deg, u, w, root) in enumerate(table):
        lift = 0.019 + 0.0035 * (i % 3)
        mb.strand([S(0.965, root * 0.5, 0.012), S(0.87, root, lift + 0.002),
                   S(0.73, (root * 1.2 + deg) / 2.2, lift), S((u + 0.70) / 2, deg * 0.95, lift - 0.002),
                   S(u, deg + (deg - root) * 0.12, lift)],
                  w * b.hk, mat, center=head.center, thick=thick,
                  profile=[0.5, 0.9, 1.0, 0.75, 0.02], name="Bang")


def crown(b, head, mat, width=0.030):
    """頭頂から後ろ・横へ流れる房。"""
    S = lambda *a: surf(b, head, *a)
    for i, deg in enumerate((-165, -135, -105, -75, -45, 45, 75, 105, 135, 165, 180)):
        mb.strand([S(0.975, deg * 0.2, 0.012), S(0.93, deg * 0.8, 0.017 + 0.002 * (i % 2)),
                   S(0.78, deg, 0.016), S(0.58, deg * 1.03, 0.010)], width * b.hk, mat,
                  center=head.center, thick=0.006, profile=[0.3, 0.9, 1.0, 0.02], n=18,
                  name="Crown")


def back_hair(b, head, mats, zend=0.70, drift=0.0, spread=1.0, seed=0, wave=0.022, puff=0.0):
    """腰より長い後ろ髪。外側と内側の2層。drift: 毛先が流れる x (基準単位)。"""
    rng = np.random.default_rng(seed)
    c = head.center
    S = lambda *a: surf(b, head, *a)
    for layer, (n, span, yoff, w, ze) in enumerate(((19, 108, 0.0, 0.034, zend),
                                                    (13, 85, -0.028, 0.040, zend + 0.05))):
        for i in range(n):
            f = i / (n - 1) * 2 - 1
            deg = 180 + f * span
            sx = math.sin(math.radians(deg)) * spread
            back = 0.050 * abs(f) ** 1.5
            z_e = ze + 0.09 * abs(f) + rng.uniform(-0.07, 0.06)
            # 房を1つおきに前後へずらし、断面の向きも変えて、横から板に見えないようにする
            stagger = (-1) ** i * 0.014
            y3 = 0.108 + yoff - back + rng.uniform(-0.008, 0.008)
            pts = [S(0.94 - 0.03 * layer, deg, 0.010), S(0.66, deg, 0.022 - 0.008 * layer),
                   S(0.30, deg, 0.024 - 0.008 * layer),
                   b.p(sx * 0.135, y3, 1.160),
                   b.p(sx * (0.160 + puff * 0.5) + drift * 0.15, y3 + 0.022 + puff + stagger, 1.020),
                   b.p(sx * (0.200 + puff) + drift * 0.50, y3 + 0.030 + puff - stagger, 0.860),
                   b.p(sx * 0.235 + drift + rng.uniform(-0.03, 0.03), y3 + 0.015 + 2 * stagger, z_e)]
            mb.strand(pts, (w + rng.uniform(-0.006, 0.006)) * b.hk, mats[(i + layer) % len(mats)],
                      center=c, thick=0.011, profile=LOCK, n=56, wave=wave, waves=1.9,
                      phase=i * 0.55 + layer, depth_wave=wave * 0.7,
                      roll=0.55 * math.sin(i * 2.4 + layer), name="Back")


def clear_skirt(b, hair, outfit):
    """後ろ髪の毛先がスカートを突き抜けないよう外へ押し出す。服を着せた後に呼ぶ。"""
    skirt = [o for o in bpy.data.collections["Outfit_" + outfit].objects
             if o.name.split(".")[0] == "Skirt"]
    strands = [o for o in hair.objects if o.name.split(".")[0] in ("Back", "Wind")]
    push_out(strands, skirt, margin=0.008, z_max=0.93 * b.k)
    # 裾より下まで伸びる毛先は、裾の後ろ側より奥に置く (脚の間から覗かないように)
    tree = bvh(skirt)
    hem = min((o.matrix_world @ v.co).z for o in skirt for v in o.data.vertices) + 0.012
    for ob in strands:
        for v in ob.data.vertices:
            if v.co.z < hem:
                hit = tree.ray_cast(V((v.co.x, 1.0, hem)), V((0, -1, 0)))[0]
                if hit is not None and v.co.y < hit.y + 0.008:
                    v.co.y = hit.y + 0.008
        ob.data.update()


def side_locks(b, head, mat, ends=(1.02, 1.02), thin=None):
    """顔の横から胸へ下りる長い房。ends: (右, 左) の毛先の高さ。"""
    S = lambda *a: surf(b, head, *a)
    c, hk, sh = head.center, b.hk, b.params.shoulder
    front = lambda z, o: -(b.section(z)[1] + o)
    for s, ze in zip((-1, 1), ends):
        mb.strand([S(0.93, s * 40), S(0.72, s * 60, 0.024), S(0.45, s * 68, 0.024),
                   S(0.18, s * 68, 0.026), b.p(s * 0.098, -0.072, 1.190),
                   b.p(s * 0.112 * sh, front(1.11, 0.038), 1.110),
                   b.p(s * 0.108 * sh, front(1.07, 0.040), ze)],
                  0.019 * hk, mat, center=c, thick=0.006, profile=LOCK, n=48,
                  wave=s * 0.008, waves=1.4, name="Side")
        mb.strand([S(0.90, s * 56), S(0.62, s * 76, 0.022), S(0.32, s * 76, 0.022),
                   b.p(s * 0.112, -0.038, 1.215), b.p(s * 0.142 * sh, -0.040, 1.140),
                   b.p(s * 0.150 * sh, -0.035, ze + 0.02)], 0.014 * hk, thin or mat, center=c,
                  thick=0.005, profile=LOCK, wave=s * 0.012, waves=1.3, name="Side")


# ====================================================================
# 仕上げ
# ====================================================================
def finish(b, head, outdir, outfit, bg, angle, check_names, face_view=6):
    """撮影・検査・GLB・blend。"""
    os.makedirs(outdir, exist_ok=True)
    want = lambda n: ONLY is None or n in ONLY
    for name, view in (("front", "front"), ("angle", angle), ("back", "back")):
        if want(name):
            mb.shoot(os.path.join(outdir, name + ".png"), view, (900, 1350), bg=bg)
    if want("side"):
        mb.shoot(os.path.join(outdir, "side.png"), "side", (900, 1350), bg=bg)
    if want("face"):
        mb.shoot(os.path.join(outdir, "face.png"), face_view, (1000, 1000),
                 target=head.center + V((0, 0, -0.018)), frame=0.47 * b.hk, bg=bg)
    if ONLY is not None:
        return
    col = bpy.data.collections["Outfit_" + outfit]
    garments = [o for o in col.objects if o.name.split(".")[0] in check_names]
    print("CHECK non-manifold body/head:", mb.check([b.obj, head.obj]))
    print("CHECK penetration:", mb.penetration(b, garments))
    lo, hi = mb.bounds()
    print("CHECK bounds:", tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))
    mb.export_glb(os.path.join(outdir, outfit + ".glb"))
    for ob in bpy.context.scene.collection.all_objects:
        if "Outline" in ob.modifiers:
            ob.modifiers["Outline"].show_viewport = False
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, outfit + ".blend"), compress=True)


def paint_face(img, spots):
    """顔テクスチャに柔らかい色の点を足す。spots: (X, Z, rx, rz, color, alpha) 頭の単位。"""
    n = img.size[0]
    a = np.empty(n * n * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(n, n, 4)
    X = (np.arange(n) + 0.5) / n * 0.9 - 0.45
    Z = (np.arange(n) + 0.5) / n * 0.9
    X, Z = np.meshgrid(X, Z)
    for cx, cz, rx, rz, color, alpha in spots:
        d = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2)
        cov = (np.clip(1 - d, 0, 1) ** 0.6 * alpha)[..., None]
        a[..., :3] = a[..., :3] * (1 - cov) + np.array(color, np.float32) / 255 * cov
    img.pixels.foreach_set(a.ravel())
    img.pack()
    return img
