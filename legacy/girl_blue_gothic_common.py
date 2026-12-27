"""girl_blue.py / girl_gothic.py で共有する部品と実行処理 (mmd_base は変更しない)。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb

V = Vector
TAU = math.tau
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


ONLY = opt("--only").split(",") if opt("--only") else None
SCALE = float(opt("--scale", 1.0))          # 下見用: 画像の縮小率
SAMPLES = int(opt("--samples", 24))
THREADS = int(opt("--threads", 2))


def reset():
    mb.reset(samples=SAMPLES, threads=THREADS)


# ---- 表面・筒 ----------------------------------------------------------
def bvh(objects):
    return BVHTree.FromPolygons(*mb._mesh_data(objects))


def on_surface(tree, p, off):
    """p に最も近い tree の面の点を off だけ外へ浮かせて返す。"""
    loc, nr, _, _ = tree.find_nearest(V(p))
    return loc + nr * off


def push_out(objects, garments, margin=0.008, z_max=None):
    """髪などの頂点が胴まわりの服より内側にあれば、外側へ押し出す。"""
    tree = bvh(garments)
    for ob in objects:
        for v in ob.data.vertices:
            p = v.co
            if z_max is not None and p.z > z_max:
                continue
            axis = V((0, 0, p.z))
            d = p - axis
            r = d.length
            if r < 1e-5:
                continue
            d /= r
            origin, far = axis, 0.0
            for _ in range(10):                       # いちばん外側の面
                hit = tree.ray_cast(origin, d, 0.8)
                if hit[0] is None:
                    break
                far = (hit[0] - axis).length
                origin = hit[0] + d * 1e-5
            if far and r < far + margin:
                v.co = axis + d * (far + margin + 0.08 * max(r - far + 0.02, 0))
        ob.data.update()


def arm_ring(b, side, t, rad, segs=64):
    p, d = b.arm_point(side, t)
    a = d.orthogonal().normalized()
    c = d.cross(a)
    return [p + (a * math.cos(TAU * k / segs) + c * math.sin(TAU * k / segs)) * rad
            for k in range(segs)], p, d


def sleeve(b, name, side, ts, offs, mat, thick=0.0018):
    """素体の腕と同じ曲線に沿う袖。ts: 腕の位置, offs: 肌からの浮き(m)。"""
    pts = [b.arm_point(side, t)[0] for t in ts]
    ob = mb.tube(name, pts, [b.arm_radius(t) + o for t, o in zip(ts, offs)], mat,
                 segs=32, n=60, cap=False)
    return mb.apply_solidify(ob, thick)


def puff(b, name, side, t0, t1, mat, swell, base=0.006, pleat=0.05):
    rings = []
    for i in range(24):
        f = i / 23
        t = t0 + (t1 - t0) * f
        ring, p, d = arm_ring(b, side, t, 1.0, 72)
        rad = b.arm_radius(t) + base + swell * math.sin(math.pi * (0.07 + 0.88 * f)) ** 0.8
        rings.append([p + (v - p) * (rad * (1 + pleat * math.sin(math.pi * f)
                                            * math.sin(12 * TAU * k / 72)))
                      for k, v in enumerate(ring)])
    return mb.apply_solidify(mb.loft(name, rings, mat, cap=False), 0.0018)


def cuff_frill(b, side, t, off, sign, mat, length, waves):
    ring, p, d = arm_ring(b, side, t, b.arm_radius(t) + off, 48)
    down = [((v - p).normalized() * 0.55 + d * sign).normalized() for v in ring]
    return mb.frill(ring, down, mat, length=length, waves=waves, amp=0.004, closed=True,
                    normal=[(v - p).normalized() for v in ring])


def drop_front(ob, y_min):
    """y < y_min の面を消す。skin_layer は高さだけで切り出すので、胸の前に置いた手も
    服の色で切り出される。その分を取り除く。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES",
                     geom=[f for f in bm.faces if f.calc_center_median().y < y_min])
    bm.to_mesh(ob.data)
    bm.free()
    return ob


# ---- スカート ----------------------------------------------------------
def skirt_rings(b, z0, z1, r_end, off, pleat, folds=16, segs=192, rows=30, power=0.85):
    """腰から広がる輪。どの高さでも胴と脚の外側になるように広げる (girl_maid と同じ考え方)。"""
    w, f, bk = b.section(z0)
    r_end = r_end * (0.4 + 0.6 * max(b.params.hips, b.params.waist))
    rings, need = [], 1.0
    for i in range(rows):
        t = i / (rows - 1)
        g = t ** power
        z = z0 + (z1 - z0) * t
        rx = (w + off) + (r_end - w - off) * g
        ry = [d + off + (r_end * 0.86 - d - off) * g for d in (f, bk)]
        out = max([math.hypot(x / rx, y / ry[y > 0]) for x, y in b.body_ring(z, off)] or [0])
        need = max(need * 0.98 ** (23 / (rows - 1)), out)
        rx, ry = rx * need, [v * need for v in ry]
        ring = []
        for k in range(segs):
            a = TAU * k / segs
            s, c = math.sin(a), math.cos(a)
            d = ry[0] if c > 0 else ry[1]
            fold = 1 + pleat * t ** 1.1 * max(math.sin(folds * a)
                                              + 0.35 * math.sin(2 * folds * a + 1.3), -0.3)
            ring.append(b.p(rx * s * fold, -d * c * fold, z))
        rings.append(ring)
    return rings


def skirt_shade(ob, rings, mat, folds, start=0.2):
    """ひだの谷を影色に塗る。"""
    ob.data.materials.append(mat)
    n = len(rings[0])
    for i, poly in enumerate(ob.data.polygons):
        row, k = divmod(i, n)
        a = TAU * (k + 0.5) / n
        t = row / len(rings)
        poly.material_index = int(t > start and math.sin(folds * a) < -1.02 + 0.5 * t)


def hem(rings, length, amp, waves, mat, thick=0.002):
    edge = rings[-1]
    down = [(edge[i] - rings[-3][i]).normalized() for i in range(len(edge))]
    rad = [V((p.x, p.y, 0)).normalized() for p in edge]
    return mb.frill(edge, down, mat, length=length, waves=waves, amp=amp, closed=True,
                    normal=rad, thick=thick)


# ---- 形 ----------------------------------------------------------------
def ellipsoid(name, center, radii, mat, segs=32, rows=20):
    c = V(center)
    rings = []
    for i in range(rows):
        ph = -math.pi / 2 + math.pi * (i + 0.5) / rows
        ring = []
        for k in range(segs):
            th = TAU * k / segs
            ring.append(c + V((radii[0] * math.cos(ph) * math.sin(th),
                               -radii[1] * math.cos(ph) * math.cos(th),
                               radii[2] * math.sin(ph))))
        rings.append(ring)
    return mb.loft(name, rings, mat)


def shoes(b, shoe, sole, strap=True):
    F = b.params.foot
    k = b.k * F
    for side in (-1, 1):
        x = side * b.leg_x
        P = lambda dx, y, z: b.p(x + dx * F, 0.012 + (y - 0.012) * F, z * F)
        pts = [P(0, y, z) for y, z in ((0.048, 0.034), (0.018, 0.040), (-0.035, 0.034),
                                       (-0.085, 0.026), (-0.108, 0.022))]
        mb.tube("Shoe", pts, [v * k for v in (0.023, 0.033, 0.035, 0.034, 0.014)], shoe,
                rb=[v * k for v in (0.023, 0.030, 0.029, 0.024, 0.012)], segs=28, n=30,
                round_ends=True)
        spts = [P(0, y, 0.010) for y in (0.052, 0.018, -0.035, -0.085, -0.110)]
        mb.tube("Sole", spts, [v * k for v in (0.023, 0.035, 0.037, 0.035, 0.015)], sole,
                rb=0.010 * k, segs=24, n=30)
        if strap:
            st = [P(0.030 * math.cos(a), -0.008, 0.043 + 0.032 * math.sin(a))
                  for a in (math.pi * i / 10 for i in range(11))]
            mb.tube("ShoeStrap", st, 0.0075 * F, shoe, rb=0.0026, up=(0, 1, 0), segs=10, n=24)


def set_line(col, color, width=None):
    for ob in col.objects:
        ob["line_color"] = color
        if width is not None:
            ob["line"] = width


def poke_without_arms(b, garments, tol=0.0015):
    """mb.penetration は胴の前にある腕や手も「突き抜け」に数えるので、腕の頂点を除いて数え直す。"""
    verts, polys = mb._mesh_data([b.obj])
    segs = [(b.arm_point(s, t)[0], b.arm_point(s, t + 0.1)[0]) for s in (-1, 1)
            for t in (i / 10 for i in range(1, 20))]
    hand = [b.hand_frame(s)[0] + b.hand_frame(s)[1] * 0.05 * b.k for s in (-1, 1)]

    def is_arm(v):
        if any((v - h).length < 0.085 * b.k for h in hand):
            return True
        for a, c in segs:
            d = c - a
            t = max(0, min(1, (v - a).dot(d) / d.length_squared))
            if (v - a - d * t).length < 0.034 * b.k:
                return True
        return False

    tmp = bpy.data.meshes.new("_noarm")
    idx, keep = {}, []
    for i, v in enumerate(verts):
        if not is_arm(v):
            idx[i] = len(keep)
            keep.append(tuple(v))
    tmp.from_pydata(keep, [], [[idx[i] for i in p] for p in polys if all(i in idx for i in p)])
    ob = bpy.data.objects.new("_noarm", tmp)
    bpy.context.scene.collection.objects.link(ob)
    proxy = type("B", (), {"obj": ob, "k": b.k, "leg": b.leg, "params": b.params,
                           "section": b.section})()
    r = mb.penetration(proxy, garments, tol)
    bpy.data.objects.remove(ob)
    return {"poke": r["poke"], "covered": r["covered"]}


# ---- 実行 --------------------------------------------------------------
def run(prefix, out, make, garment_names, outfit, bg, face_view=6, face_z=-0.012):
    """撮影・検査・書き出し。make() は (body, head) を返す。"""
    os.makedirs(out, exist_ok=True)
    b, head = make()
    sz = lambda w, h: (int(w * SCALE), int(h * SCALE))
    want = lambda n: ONLY is None or n in ONLY
    for name, view in (("front", "front"), ("angle", 32), ("side", "side"), ("back", "back")):
        if (ONLY is None and name != "side") or (ONLY and name in ONLY):
            mb.shoot(os.path.join(out, name + ".png"), view, sz(900, 1350), bg=bg)
    if want("face"):
        mb.shoot(os.path.join(out, "face.png"), face_view, sz(1000, 1000),
                 target=head.center + V((0, 0, face_z)), frame=0.45 * b.hk, bg=bg)
    if ONLY is None or "check" in ONLY:
        col = bpy.data.collections["Outfit_" + outfit]
        g = [o for o in col.objects if o.name.split(".")[0] in garment_names]
        print(prefix, "non-manifold body/head:", mb.check([b.obj, head.obj]))
        print(prefix, "non-manifold all:", mb.check())
        print(prefix, "penetration:", mb.penetration(b, g))
        print(prefix, "poke (arms excluded):", poke_without_arms(b, g))
    if ONLY is None or "export" in ONLY:
        mb.export_glb(os.path.join(out, prefix + ".glb"))
        for ob in bpy.context.scene.collection.all_objects:
            if "Outline" in ob.modifiers:
                ob.modifiers["Outline"].show_viewport = False
        bpy.ops.file.pack_all()
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, prefix + ".blend"), compress=True)
    if ONLY and "undress" in ONLY:                  # 着脱の確認 (下見用)
        mb.undress()
        mb.shoot(os.path.join(out, "_undress.png"), "front", sz(600, 900), bg=bg)
        mb.wear(b, outfit)
