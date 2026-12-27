"""銀の長い髪・紫の瞳・黒いゴシックドレスの女の子。
土台: bases/Victoria_Rubin.vrm (体・靴) + bases/Sendagaya_Shino.vrm (顔4。形は変えず色だけ)。どちらも CC0。
実行: blender -b --factory-startup --python-exit-code 1 --python chara_black.py -- [--quick] [--views=front,face]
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
os.environ["MAID_FACE"] = "4"
os.environ["MAID_OUT"] = os.path.join(ROOT, "output", "black")
sys.path.insert(0, ROOT)
import vr_maid as V
import maid_hair as MH
import hair_style as HS

random.seed(5)
FACE_OWNER = "Sendagaya_Shino"
MOUTH_SHRINK = V.MOUTH_SHRINK
HEM = 0.40                       # スカートの裾 (膝 0.585 より下)
UP = Vector((0, 0, 1))


# ---------------------------------------------------------------- 材質と布地
def cloth(key, rgb, **kw):
    kw.setdefault("shadow", (0.46, 0.40, 0.58))
    kw.setdefault("lit_range", (-0.35, 0.85))
    kw.setdefault("rim", 0.10)
    return V.mat(key, rgb, **kw)


def mats():
    return dict(
        dress=cloth("k_dress", (50, 42, 60), lit_range=(-0.15, 0.65)),
        skirt2=cloth("k_skirt2", (60, 50, 74), lit_range=(-0.15, 0.65)),
        satin=cloth("k_satin", (36, 30, 46), gloss=0.22, rim=0.25),
        velvet=cloth("k_velvet", (30, 25, 38), rim=0.22),
        piping=cloth("k_piping", (104, 92, 122), gloss=0.3),
        ribbon=cloth("k_ribbon", (34, 28, 42), gloss=0.25, rim=0.3),
        silver=V.mat("k_silver", (196, 196, 214), shadow=(0.45, 0.45, 0.62), lit_range=(0.0, 0.5), gloss=1.0, rim=0.6),
        gem=V.mat("k_gem", (112, 52, 190), shadow=(0.35, 0.25, 0.60), lit_range=(0.1, 0.6), gloss=1.0, rim=0.7),
        gem_hi=V.mat("k_gem_hi", (222, 190, 255), shadow=(0.8, 0.7, 0.9), gloss=1.0),
        stripe=cloth("k_stripe", (150, 140, 170)),
    )


def lace_texture(name, rgb, edge=True):
    """レースの柄。横は繰り返し。v: 上 = 縫い付け側, 下 = 波形の縁 (edge=False は総レース地)。"""
    W, H = 256, 160
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = xx / W, yy / H

    def ring(cx, cy, r, w):
        dx = np.minimum(np.abs(u - cx), 1 - np.abs(u - cx))
        d = np.hypot(dx * W, (v - cy) * H)
        return np.abs(d - r) < w

    def flower(cx, cy, r, n=6):
        m = ring(cx, cy, r * 0.28, 2.6)
        for k in range(n):
            a = 2 * math.pi * k / n
            m |= ring((cx + math.cos(a) * r * 0.66 / W) % 1.0, cy + math.sin(a) * r * 0.66 / H, r * 0.34, 2.4)
        return m

    net = (np.abs(((xx + yy) % 20) - 10) < 1.4) | (np.abs(((xx - yy) % 20) - 10) < 1.4)
    if edge:
        a = net & (v < 0.72)
        a |= (v < 0.10) | (np.abs(v - 0.17) < 0.018)
        a |= flower(0.25, 0.46, 30) | flower(0.75, 0.46, 30)
        a |= flower(0.0, 0.62, 17) | flower(0.5, 0.62, 17)
        scal = 0.74 + 0.22 * np.abs(np.sin(u * math.pi * 4)) ** 0.6
        a &= v < scal
        a |= (np.abs(v - scal + 0.03) < 0.035)
        for k in range(4):
            a |= ring((k + 0.5) / 4, 0.77, 9, 2.6)
    else:
        a = net
        for cx, cy in ((0.0, 0.0), (0.5, 0.0), (0.0, 1.0), (0.5, 1.0), (0.25, 0.5), (0.75, 0.5)):
            a |= flower(cx, cy, 30)
    img = np.zeros((H, W, 4), np.float32)
    img[..., :3] = np.array(rgb, np.float32) / 255
    img[..., 3] = a
    return V.new_img(name, img)


def uv_mesh(name, verts, faces, uvs, m, arm=None, weights=None, line=0.0):
    o = V.mesh_obj(name, verts, faces, m, line=0)
    me = o.data
    if uvs is not None:
        lay = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            for li in p.loop_indices:
                lay.data[li].uv = uvs[me.loops[li].vertex_index]
    if weights:
        bind(o, arm, weights)
    if line:
        V.add_outline(o, line)
    return o


def bind(o, arm, weights):
    """weights: 頂点ごとの {骨名: 重み}。"""
    for i, w in enumerate(weights):
        for b, x in w.items():
            if x > 1e-4:
                g = o.vertex_groups.get(b) or o.vertex_groups.new(name=b)
                g.add([i], x, "REPLACE")
    o.parent = arm
    o.modifiers.new("arm", "ARMATURE").object = arm
    o.modifiers.move(len(o.modifiers) - 1, 0)


def lace(name, path, outdirs, normals, width, m, arm=None, group=None, loop=False, gather=0.006, repeat=0.045,
         step=0.0035, weights=None):
    """path から outdirs へ垂れるレース飾り。gather: ひだの深さ。"""
    total = sum((b - a).length for a, b in zip(path, path[1:] + ([path[0]] if loop else [])))
    reps = max(1, round(total / repeat))
    n = max(int(total / step), reps * 8) + (0 if loop else 1)
    P = V.resample(path, n, loop)
    O, N = V.resample(outdirs, n, loop), V.resample(normals, n, loop)
    nv = 5
    cols = n + (1 if loop else 0)
    verts, uvs, wt = [], [], []
    for i in range(cols):
        s = i / (cols - 1)
        k = i % n
        ph = s * reps * 2 * math.pi
        o, nn = O[k].normalized(), N[k].normalized()
        for j in range(nv):
            t = j / (nv - 1)
            verts.append(P[k] + o * (width * t) + nn * (math.sin(ph) * gather * t + 0.0008))
            uvs.append((s * reps, 1 - t * 0.998 - 0.001))
    faces = V.grid_faces(cols, nv)
    o = uv_mesh(name, verts, faces, uvs, m)
    if group:
        bind(o, arm, [{group: 1.0}] * len(verts))
    elif weights:
        bind(o, arm, [weights(p) for p in verts])
    return o


def ball(name, c, r, m, sq=1.0, normal=Vector((0, 1, 0)), group=None, arm=None, line=0.0005):
    rx, up, n = V.frame_of(normal)
    nu, nv = 12, 7
    verts = []
    for j in range(nv):
        a = -math.pi / 2 + math.pi * j / (nv - 1)
        for i in range(nu):
            b = 2 * math.pi * i / nu
            verts.append(c + rx * (r * math.cos(a) * math.cos(b)) + up * (r * math.cos(a) * math.sin(b))
                         + n * (r * sq * math.sin(a)))
    faces = [(j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i)
             for j in range(nv - 1) for i in range(nu)]
    return V.mesh_obj(name, verts, faces, m, line=line, group=group, arm=arm)


def gem(name, c, normal, w, h, M, group=None, arm=None):
    """銀の台座にはめた楕円の面取り宝石と周りの粒。"""
    rx, up, n = V.frame_of(normal)

    def at(a, k, d):
        return c + rx * (math.cos(a) * w * k) + up * (math.sin(a) * h * k) + n * d

    N = 10
    verts = [at(2 * math.pi * i / N, 1.0, 0.001) for i in range(N)]
    verts += [at(2 * math.pi * (i + 0.5) / N, 0.58, 0.0075) for i in range(N)]
    verts.append(c + n * 0.009)
    faces = []
    for i in range(N):
        j = (i + 1) % N
        faces += [(i, j, N + i), (j, N + j, N + i), (N + i, N + j, 2 * N)]
    V.mesh_obj(name, verts, faces, M["gem"], smooth=False, line=0, group=group, arm=arm)
    V.tube(name + "_bezel", [at(2 * math.pi * i / 32, 1.12, 0.002) for i in range(33)], 0.0024, M["silver"],
           seg=8, group=group, arm=arm, line=0.0005, cap=False)
    for i in range(8):
        a = 2 * math.pi * (i + 0.5) / 8
        ball(name + "_bead", at(a, 1.42, 0.002), 0.0028, M["silver"], group=group, arm=arm)
    ball(name + "_spark", at(2.2, 0.42, 0.0095), 0.0022, M["gem_hi"], group=group, arm=arm, line=0)


# ---------------------------------------------------------------- 体と顔
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    c = V.ramp(V.luma(a), [(0.12, (52, 10, 84)), (0.3, (104, 26, 150)), (0.5, (168, 52, 204)),
                           (0.68, (222, 104, 232)), (0.85, (255, 206, 250))])
    a[..., :3] = c
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 32, 226, 22, 27), (cx + 30, 296, 10, 10)):
            d = (((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1) & (a[..., 3] > 0.5)
            a[..., :3][d] = (1.0, 0.97, 1.0)
    return a


def paint_blush(a):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (322, 702):
        r = ((xx - cx) / 62.0) ** 2 + ((yy - 668) / 24.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.5 * 0.38)[..., None]
        a[..., :3] = a[..., :3] * (1 - k) + np.array([1.0, 0.64, 0.70], np.float32) * k
    return a


def paint_shoes(a):
    a = a.copy()
    lum = V.luma(a)
    a[..., :3] = V.ramp(lum, [(0.0, (20, 16, 26)), (0.6, (38, 30, 48)), (1.0, (72, 60, 90))])
    return a


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    face = V.swap_face(arm, face, FACE_OWNER)

    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = [f for f in bm.faces if "Tops" in names[f.material_index] or "HairBack" in names[f.material_index]]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])

    def img_of(o, key):
        return next(V.tex_of(m) for m in o.data.materials if key in m.name)

    iris = V.new_img("iris_violet", paint_iris(V.get_px(img_of(face, "EyeIris"))))
    fimg = V.new_img("face_k", paint_blush(V.get_px(img_of(face, "Face_00_SKIN"))))
    shoe = V.new_img("shoes_k", paint_shoes(V.get_px(img_of(body, "Shoes"))))
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n = m.name
            img = V.tex_of(m)
            if "Tops" in n or "HairBack" in n:
                continue
            elif "Body_00_SKIN" in n:
                nm = V.toon(n, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Shoes" in n:
                nm = V.toon(n, shoe, gloss=0.6, rim=0.3)
            elif "Face_00_SKIN" in n:
                nm = V.toon(n, fimg, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = V.toon(n, iris, shadow=(0.82, 0.76, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = V.toon(n, img, tint=V.lin((178, 164, 190)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n or "Eyeline" in n:
                nm = V.toon(n, img, tint=V.lin((104, 56, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = V.toon(n, img, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm
    return arm, face, body


def skin_index(body):
    return next(i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name)


def tights(arm, body, m):
    """薄い黒タイツ: 脚の肌を少し浮かせた面。"""
    o = body.copy()
    o.data = body.data.copy()
    o.name = "tights"
    bpy.context.scene.collection.objects.link(o)
    si = skin_index(body)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index != si
                                                or f.calc_center_median().z > 0.80])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * 0.0009
    bm.to_mesh(o.data)
    bm.free()
    o.data.materials.clear()
    o.data.materials.append(m)
    for p in o.data.polygons:
        p.material_index = 0
    V.add_outline(o, 0.0006)


# ---------------------------------------------------------------- 身頃
def bodice(arm, body, M):
    """胴の肌を写し、ならして浮かせた身頃。ウエストと胸下に布のしわを入れる。"""
    si = skin_index(body)
    skin = V.bvh_of(body, pred=lambda c: abs(c.x) < 0.3 and c.z > 0.9, mats={si})
    o = body.copy()
    o.data = body.data.copy()
    o.name = "bodice"
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index != si])

    def cut(co, no):
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)

    cut((0, 0, 1.04), (0, 0, 1))
    cut((0, 0, 1.432), (0, 0, 1))
    cut((0.128, 0, 0), (1, 0, 0))
    cut((-0.128, 0, 0), (1, 0, 0))

    def outside(f):
        c = f.calc_center_median()
        neck = math.hypot(c.x, c.y + 0.012) < 0.040 and c.z > 1.372
        return not 1.04 < c.z < 1.432 or abs(c.x) > 0.128 or neck

    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if outside(f)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.010
    inner = [v for v in bm.verts if not v.is_boundary]
    for it in range(14):
        bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        for v in inner:   # 肌から 10mm 以内には入れない
            p, n, _, _ = skin.find_nearest(v.co)
            if p is not None:
                d = (v.co - p).dot(n)
                if d < 0.010:
                    v.co += n * (0.010 - d)
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        x, y, z = v.co
        th = math.atan2(x, y)
        g = lambda m, w: math.exp(-((z - m) / w) ** 2)
        fold = 0.0022 * math.sin(th * 17 + z * 40) * g(1.175, 0.035)            # 胸下の寄せひだ
        fold += 0.0016 * math.sin(z * 260 + th * 3) * g(1.19, 0.02) * min(1, abs(th))  # 脇の横じわ
        fold += 0.0014 * math.sin((z + abs(x) * 0.8) * 190) * g(1.33, 0.03) * min(1, abs(x) / 0.06)
        v.co += n * max(fold, -0.002)
    bm.to_mesh(o.data)
    bm.free()
    o.data.materials.clear()
    o.data.materials.append(M["dress"])
    for p in o.data.polygons:
        p.material_index = 0
        p.use_smooth = True
    V.add_outline(o, 0.001)
    return o


class Torso:
    def __init__(self, obj):
        self.bvh = V.bvh_of(obj)

    def front(self, x, z, off=0.003):
        h = self.bvh.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
        if h[0] is None:
            h = self.bvh.find_nearest(Vector((x, 0.12, z)))
        return h[0] + Vector((0, off, 0))

    def radial(self, z, th, off=0.0):
        d = Vector((math.sin(th), math.cos(th), 0))
        h = self.bvh.ray_cast(Vector((0, 0, z)) + d * 0.5, -d)
        if h[0] is None:
            return Vector((0, 0, z)) + d * 0.11
        return h[0] + d * off


def torso_weight(p):
    z = p.z
    keys = [("J_Bip_C_Hips", 1.03), ("J_Bip_C_Spine", 1.10), ("J_Bip_C_Chest", 1.22), ("J_Bip_C_UpperChest", 1.33)]
    if z <= keys[0][1]:
        return {keys[0][0]: 1}
    for (a, za), (b, zb) in zip(keys, keys[1:]):
        if z <= zb:
            t = (z - za) / (zb - za)
            return {a: 1 - t, b: t}
    return {keys[-1][0]: 1}


def chest_details(arm, T, M):
    lace_edge = V.toon("k_lace_edge", lace_texture("lace_edge", (112, 98, 134)), shadow=(0.55, 0.5, 0.7))
    lace_field = V.toon("k_lace_field", lace_texture("lace_field", (104, 91, 124), edge=False), shadow=(0.55, 0.5, 0.7))
    UC = "J_Bip_C_UpperChest"

    def low(x):                                     # 胸元レース (ヨーク) の下の縁
        return 1.243 + 0.092 * min(abs(x) / 0.105, 1.1) ** 1.8

    # ヨーク: 総レースの地
    nu, nv = 61, 30
    verts, uvs = [], []
    for i in range(nu):
        x = -0.094 + 0.188 * i / (nu - 1)
        z0, z1 = low(x), 1.366
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            verts.append(T.front(x, z, 0.0022))
            uvs.append((x / 0.04, z / 0.025))
    o = uv_mesh("yoke", verts, V.grid_faces(nu, nv), uvs, lace_field)
    bind(o, arm, [torso_weight(p) for p in verts])
    # ヨークの縁: 二段のレースと銀灰の細紐
    xs = [-0.108 + 0.216 * i / 60 for i in range(61)]
    path = [T.front(x, low(x), 0.004) for x in xs]
    down = [Vector((0, 0.25, -1))] * len(path)
    fwd = [Vector((0, 1, 0))] * len(path)
    lace("yoke_lace", path, down, fwd, 0.030, lace_edge, arm=arm, gather=0.0035, weights=torso_weight)
    lace("yoke_lace_up", path, [Vector((0, 0.15, 1))] * len(path), fwd, 0.012, lace_edge, arm=arm, gather=0.0015,
         repeat=0.022, weights=torso_weight)
    V.tube("yoke_piping", [T.front(x, low(x), 0.006) for x in xs], 0.0017, M["piping"], seg=6, line=0,
           group=UC, arm=arm)
    # 肩から胸へのレースの縁取り
    for s in (1, -1):
        pts = [T.front(s * x, z, 0.004) for x, z in ((0.052, 1.376), (0.074, 1.360), (0.092, 1.338), (0.102, 1.305),
                                                      (0.100, 1.272))]
        pts = V.bez(pts, 8)
        lace("shoulder_lace", pts, [Vector((s, 0.3, 0.1))] * len(pts), [Vector((0, 1, 0))] * len(pts), 0.024,
             lace_edge, arm=arm, gather=0.005, repeat=0.03, weights=torso_weight)
    # 前立てとボタン
    zs = [1.168 + (1.368 - 1.168) * i / 40 for i in range(41)]
    verts = [T.front(x, z, 0.0048 if x else 0.0058) for z in zs for x in (-0.0105, 0, 0.0105)]
    o = uv_mesh("placket", verts, V.grid_faces(len(zs), 3), None, M["satin"])
    bind(o, arm, [torso_weight(p) for p in verts])
    for x in (-0.0115, 0.0115):
        V.tube("placket_edge", [T.front(x, z, 0.0055) for z in zs], 0.0012, M["piping"], seg=6, line=0,
               group=UC, arm=arm)
    for z in (1.183, 1.212, 1.241, 1.270, 1.299, 1.328):
        ball("button", T.front(0, z, 0.0085), 0.0052, M["silver"], sq=0.6, group=UC, arm=arm)
    # ピンタック
    for x in (0.024, 0.036, 0.048):
        for s in (1, -1):
            V.tube("pintuck", [T.front(s * (x * (1 + 0.18 * t / 12)), 1.163 + (low(x) - 0.03 - 1.163) * t / 12, 0.0015)
                               for t in range(13)], 0.0016, M["dress"], seg=6, line=0.0004, group="J_Bip_C_Chest",
                   arm=arm)


def collar(arm, body, face, M):
    """詰め襟と上下のレース、黒リボン、宝石ブローチ。"""
    si = skin_index(body)
    tree = V.bvh_of(body, pred=lambda c: abs(c.x) < 0.09 and 1.33 < c.z < 1.50, mats={si})
    cy = -0.012
    top = min(V.chin_z(face) - 0.008, 1.452)
    nu, nv = 72, 8
    verts = []

    def neck_r(z, th):
        d = Vector((math.sin(th), math.cos(th), 0))
        o = Vector((0, cy, min(z, 1.435)))
        h = tree.ray_cast(o, d, 0.09)
        return min((h[0] - o).length if h[0] is not None else 0.034, 0.046)

    rows = []
    for i in range(nu):
        th = 2 * math.pi * i / nu
        front = max(0.0, math.cos(th))
        z0, z1 = 1.366 - 0.006 * front ** 4, top - 0.006 * front ** 8
        col = []
        for j in range(nv):
            t = j / (nv - 1)
            z = z0 + (z1 - z0) * t
            r = neck_r(z, th) + 0.0065 + 0.017 * (1 - t) ** 2
            col.append(Vector((math.sin(th) * r, cy + math.cos(th) * r, z)))
        rows.append(col)
        verts += col
    o = uv_mesh("collar", verts, V.grid_faces(nu, nv, loop=True), None, M["dress"])
    bind(o, arm, [{"J_Bip_C_Neck": min(1, max(0, (p.z - 1.37) / 0.05)),
                   "J_Bip_C_UpperChest": 1 - min(1, max(0, (p.z - 1.37) / 0.05))} for p in verts])
    V.add_outline(o, 0.0008)
    lace_edge = V.MATS.get("k_lace_tip") or V.toon("k_lace_tip", lace_texture("lace_tip", (98, 85, 118)),
                                                   shadow=(0.55, 0.5, 0.7))
    out = [Vector((math.sin(2 * math.pi * i / nu), math.cos(2 * math.pi * i / nu), 0)) for i in range(nu)]
    lace("collar_frill", [c[-1] - out[i] * 0.001 for i, c in enumerate(rows)], [d * 0.55 + UP for d in out], out,
         0.021, lace_edge, arm=arm, group="J_Bip_C_Neck", loop=True, gather=0.0048, repeat=0.019, step=0.0016)
    lace("collar_frill_low", [c[-2] + out[i] * 0.002 for i, c in enumerate(rows)], [d + UP * 0.2 for d in out], out,
         0.013, lace_edge, arm=arm, group="J_Bip_C_Neck", loop=True, gather=0.0035, repeat=0.017, step=0.0016)
    V.tube("collar_piping", [c[-1] for c in rows] + [rows[0][-1]], 0.0017, M["piping"], seg=6, line=0,
           group="J_Bip_C_Neck", arm=arm, cap=False)
    V.tube("collar_piping2", [c[1] + out[i] * 0.001 for i, c in enumerate(rows)] + [rows[0][1] + out[0] * 0.001],
           0.0019, M["satin"], seg=6, line=0, group="J_Bip_C_UpperChest", arm=arm, cap=False)


def brooch(arm, T, M):
    UC = "J_Bip_C_UpperChest"
    p = T.front(0, 1.362, 0.014)
    n = Vector((0, 1, 0.32)).normalized()
    V.bow("neck_ribbon", p + Vector((0, -0.002, -0.002)), n, 0.052, M["ribbon"], tail=1.5, group=UC, arm=arm,
          knot=False)
    gem("brooch", p + n * 0.012, n, 0.0105, 0.0150, M, group=UC, arm=arm)
    V.tube("brooch_chain", [p + n * 0.01 + Vector((0, 0, -0.022)), p + Vector((0, 0.009, -0.034))], 0.0012,
           M["silver"], seg=6, group=UC, arm=arm, line=0)
    ball("brooch_drop", p + Vector((0, 0.011, -0.039)), 0.0042, M["gem"], group=UC, arm=arm)


# ---------------------------------------------------------------- 腰
def corset(arm, T, M):
    nu, nv = 96, 12

    def zlim(th):
        c = max(0.0, math.cos(th))
        return 1.052 - 0.030 * c ** 10, 1.160 + 0.012 * c ** 6 * abs(math.sin(th * 7)) - 0.004 * c ** 20

    def pt(th, z, off=0.0075):
        zz = max(z, 1.062)
        p = T.radial(zz, th, off)
        p.z = z
        return p

    verts = []
    for i in range(nu):
        th = 2 * math.pi * i / nu
        z0, z1 = zlim(th)
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            verts.append(pt(th, z, 0.0075 + 0.001 * (i % 12 == 6)))
    o = uv_mesh("corset", verts, V.grid_faces(nu, nv, loop=True), None, M["velvet"])
    bind(o, arm, [torso_weight(p) for p in verts])
    V.add_outline(o, 0.001)
    SP = "J_Bip_C_Spine"
    for k in (0, 1):
        pts = [pt(2 * math.pi * i / nu, zlim(2 * math.pi * i / nu)[k], 0.009) for i in range(nu + 1)]
        V.tube("corset_edge", pts, 0.0024, M["piping"], seg=8, cap=False, line=0, group=SP, arm=arm)
    for i in range(8):                                   # 骨 (縦の切り替え線)
        th = 2 * math.pi * (i + 0.5) / 8
        z0, z1 = zlim(th)
        V.tube("corset_bone", [pt(th, z0 + (z1 - z0) * t / 10, 0.0085) for t in range(11)], 0.0015, M["satin"],
               seg=6, line=0, group=SP, arm=arm)
    # 中央の編み上げ
    zs = [1.052, 1.077, 1.102, 1.127, 1.152]
    for a, b in zip(zs, zs[1:]):
        for s in (1, -1):
            V.tube("lacing", [T.front(s * 0.022 * (1 - 2 * t / 8), max(1.062, a + (b - a) * t / 8), 0.012)
                              + Vector((0, 0, min(0, a + (b - a) * t / 8 - 1.062))) for t in range(9)],
                   0.0019, M["piping"], seg=6, line=0.0003, group=SP, arm=arm)
    for z in zs:
        for s in (1, -1):
            ball("eyelet", T.front(s * 0.023, max(1.062, z), 0.011) + Vector((0, 0, min(0, z - 1.062))), 0.0035,
                 M["silver"], sq=0.5, group=SP, arm=arm)
    for x in (-0.050, 0.050):
        for z in (1.133, 1.088):
            p = T.front(x, z, 0.011)
            nrm = Vector((x * 6, 1, 0))
            ball("corset_btn", p, 0.0085, M["silver"], sq=0.55, normal=nrm, group=SP, arm=arm)
            V.tube("corset_btn_ring", [p + nrm.normalized() * 0.003 + Vector((math.cos(a) * 0.0055, 0,
                                       math.sin(a) * 0.0055)) for a in [i * math.pi / 8 for i in range(17)]],
                   0.001, M["piping"], seg=6, line=0, group=SP, arm=arm, cap=False)
    # 腰の鎖
    for s in (1, -1):
        for drop, z in ((0.030, 1.050), (0.050, 1.046)):
            pts = []
            for i in range(17):
                t = i / 16
                th = s * (0.25 + 0.85 * t)
                p = T.radial(1.062, th, 0.028 + 0.02 * math.sin(math.pi * t))
                p.z = z - drop * math.sin(math.pi * t)
                pts.append(p)
            V.tube("chain", pts, 0.0013, M["silver"], seg=6, line=0, group="J_Bip_C_Hips", arm=arm)


# ---------------------------------------------------------------- スカート
def sstep(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


class Skirt:
    """腰の輪郭から裾へ広がる面。th: 0 = 前。"""

    def __init__(self, T):
        self.T = T
        self.top = {}

    def waist(self, th):
        k = round(th, 4)
        if k not in self.top:
            self.top[k] = math.hypot(*self.T.radial(1.066, th).xy)
        return self.top[k]

    def point(self, th, z, rx, ry, pleats, amp, phase, grow=0.0, z0=1.075, zh=HEM):
        t = min(max((z0 - z) / (z0 - zh), 0.0), 1.0)
        w = self.waist(th) + 0.004 + grow
        s, c = math.sin(th), math.cos(th)
        end = 1.0 / math.hypot(s / rx, c / ry) + grow
        r = w + (end - w) * (0.62 * math.sin(t * math.pi / 2) ** 1.0 + 0.38 * t)
        r = max(r, 0.155 * sstep(t * 5) + w * (1 - sstep(t * 5)))          # 腰骨の外を通す
        a = pleats * th + phase + 0.9 * math.sin(th * 3 + phase)
        wave = math.asin(0.92 * math.sin(a)) / 1.17 + 0.28 * math.sin(2.3 * a + 1.7 + t * 3)
        r += amp * wave * min(1.0, t * 1.5) ** 0.9 + 0.002 * math.sin(z * 75 + th * 9) * t
        return Vector((s * r, c * r, z))


def hips_weight(p):
    return {"J_Bip_C_Hips": 1.0}


def sheet(arm, name, fn, nu, nv, m, loop=True, line=0.0012):
    verts = [fn(i, j / (nv - 1)) for i in range(nu) for j in range(nv)]
    o = uv_mesh(name, verts, V.grid_faces(nu, nv, loop=loop), None, m)
    bind(o, arm, [hips_weight(p) for p in verts])
    V.add_outline(o, line)
    return o


def skirts(arm, T, M):
    S = Skirt(T)
    lace_hem = V.toon("k_lace_hem", lace_texture("lace_hem", (108, 95, 130)), shadow=(0.55, 0.5, 0.7))
    TAU = 2 * math.pi
    nu = 288
    ths = [TAU * i / nu for i in range(nu)]
    out = [Vector((math.sin(t), math.cos(t), 0)) for t in ths]
    down = [Vector((d.x * 0.25, d.y * 0.25, -1)) for d in out]
    hips = "J_Bip_C_Hips"

    def base(i, z):
        return S.point(ths[i], z, 0.305, 0.285, 20, 0.030, 0.4)

    # 1) 下のスカートと裾のフリル・レース
    sheet(arm, "skirt_base", lambda i, t: base(i, 1.068 + (0.455 - 1.068) * t), nu, 30, M["dress"])

    def ruffle(i, t):
        z = 0.485 + (HEM + 0.008 - 0.022 * abs(math.sin(ths[i] * 8)) + 0.012 - 0.485) * t
        p = base(i, z) + out[i] * (0.004 + 0.024 * t + 0.017 * t * math.sin(ths[i] * 52 + 2 * math.sin(ths[i] * 7)))
        return p

    sheet(arm, "skirt_ruffle", ruffle, nu, 10, M["skirt2"])
    V.tube("ruffle_seam", [ruffle(i, 0.0) + out[i] * 0.002 for i in range(nu)] + [ruffle(0, 0.0) + out[0] * 0.002],
           0.0032, M["satin"], seg=6, line=0.0004, group=hips, arm=arm, cap=False)
    V.tube("ruffle_piping", [ruffle(i, 0.12) + out[i] * 0.002 for i in range(nu)] + [ruffle(0, 0.12) + out[0] * 0.002],
           0.0015, M["piping"], seg=6, line=0, group=hips, arm=arm, cap=False)
    lace("hem_lace", [ruffle(i, 0.90) + out[i] * 0.004 for i in range(nu)], down, out, 0.042, lace_hem, arm=arm,
         group=hips, loop=True, gather=0.008, repeat=0.055)

    # 2) 中段: 前を少し開け、裾を波打たせた重ね
    def mid_z(th):
        return 0.645 - 0.035 * abs(math.sin(th * 4)) + 0.055 * max(0.0, math.cos(th)) ** 3 - 0.06 * max(0, -math.cos(th))

    def mid(i, t):
        th = ths[i]
        z = 1.070 + (mid_z(th) - 1.070) * t
        return S.point(th, z, 0.305, 0.285, 13, 0.027, 2.1, grow=0.018 * min(1, t * 3))

    sheet(arm, "skirt_mid", mid, nu, 24, M["skirt2"])
    lace("mid_lace", [mid(i, 0.965) + out[i] * 0.003 for i in range(nu)], down, out, 0.052, lace_hem, arm=arm,
         group=hips, loop=True, gather=0.007, repeat=0.06)
    V.tube("mid_piping", [mid(i, 0.93) + out[i] * 0.004 for i in range(nu)] + [mid(0, 0.93) + out[0] * 0.004],
           0.0022, M["piping"], seg=6, line=0, group=hips, arm=arm, cap=False)

    # 3) 上段: 腰の飾り布 (左右と後ろの尖り。前は開く)
    n3 = 100
    for s in (1, -1):
        def th_of(i, s=s):
            return s * (0.36 + (math.pi - 0.36) * i / (n3 - 1))

        def pep_z(th):
            return 0.985 - 0.165 * max(0.0, math.sin(abs(th) * 1.25 - 0.20)) ** 3 - 0.175 * sstep((abs(th) - 2.5) / 0.6)

        def pep(i, t, s=s):
            th = th_of(i)
            z = 1.066 + (pep_z(th) - 1.066) * t
            return S.point(th, z, 0.305, 0.285, 9, 0.010, 0.9, grow=0.034 * min(1, t * 2.2) + 0.006)

        sheet(arm, "peplum", pep, n3, 16, M["dress"], loop=False)
        edge = [pep(i, 0.96) for i in range(n3)]
        o3 = [Vector((math.sin(th_of(i)), math.cos(th_of(i)), 0)) for i in range(n3)]
        lace("peplum_lace", [p + d * 0.003 for p, d in zip(edge, o3)], [d * 0.3 - UP for d in o3], o3, 0.040,
             lace_hem, arm=arm, group=hips, gather=0.005, repeat=0.048)
        V.tube("peplum_piping", [pep(i, 0.93) + o3[i] * 0.004 for i in range(n3)], 0.0022, M["piping"], seg=6,
               line=0, group=hips, arm=arm)
        side = [pep(0, t / 20) + o3[0] * 0.003 for t in range(21)]
        lace("front_lace", side, [Vector((-s, 0.15, -0.15))] * 21, [o3[0]] * 21, 0.028, lace_hem, arm=arm,
             group=hips, gather=0.004, repeat=0.04)
        for t in (0.35, 0.62):
            ball("peplum_btn", pep(5, t) + o3[5] * 0.008, 0.0065, M["silver"], sq=0.55, normal=o3[5], group=hips,
                 arm=arm)
    # 腰の後ろのリボンと前の小リボン
    p = S.point(math.pi, 1.045, 0.305, 0.285, 9, 0.0, 0, grow=0.06)
    V.bow("back_bow", p, Vector((0, -1, 0.1)), 0.11, M["ribbon"], tail=2.1, group=hips, arm=arm)
    for s in (1, -1):
        th = s * 0.80
        p = mid(int(round((th % TAU) / TAU * nu)) % nu, 0.74) + Vector((math.sin(th), math.cos(th), 0)) * 0.028
        V.bow("skirt_bow", p, Vector((math.sin(th), math.cos(th), 0.15)), 0.040, M["ribbon"], tail=2.0, group=hips,
              arm=arm)
        gem("skirt_gem", p + Vector((math.sin(th), math.cos(th), 0)) * 0.012, Vector((math.sin(th), math.cos(th), 0.1)),
            0.006, 0.008, M, group=hips, arm=arm)


# ---------------------------------------------------------------- 袖
def sleeves(arm, body, M):
    si = skin_index(body)
    skin = V.bvh_of(body, pred=lambda c: 0.09 < abs(c.x) < 0.56 and c.z > 1.25, mats={si})
    lace_cuff = V.toon("k_lace_cuff", lace_texture("lace_cuff", (104, 90, 126)), shadow=(0.55, 0.5, 0.7))
    prof_x = [0.086, 0.110, 0.135, 0.175, 0.215, 0.243, 0.262, 0.30, 0.34, 0.40, 0.455, 0.478, 0.495, 0.510, 0.524]
    prof_r = [0.030, 0.050, 0.064, 0.068, 0.058, 0.040, 0.037, 0.040, 0.038, 0.034, 0.031, 0.030, 0.035, 0.040, 0.044]

    for s, side in ((1, "R"), (-1, "L")):
        bone = lambda n: arm.data.bones[f"J_Bip_{side}_{n}"].head_local
        a, b, c = bone("UpperArm"), bone("LowerArm"), bone("Hand")

        def axis(x, a=a, b=b, c=c, s=s):
            p, q = (a, b) if x < abs(b.x) else (b, c)
            t = (x - abs(p.x)) / (abs(q.x) - abs(p.x))
            return Vector((s * x, p.y + (q.y - p.y) * t, p.z + (q.z - p.z) * t - 0.001))

        def weight(p, side=side):
            x = abs(p.x)
            k = sstep((x - 0.295) / 0.07)
            sh = 0.55 * (1 - sstep((x - 0.09) / 0.055))
            return {f"J_Bip_{side}_UpperArm": (1 - k) * (1 - sh), f"J_Bip_{side}_LowerArm": k,
                    f"J_Bip_{side}_Shoulder": sh}

        n, nu = 64, 150

        def pt(x, i, extra=0.0):
            ang = 2 * math.pi * i / n
            d = Vector((0, math.cos(ang), math.sin(ang)))
            o = axis(x)
            r = float(np.interp(x, prof_x, prof_r))
            g = lambda m, w: math.exp(-((x - m) / w) ** 2)
            puff = sstep((x - 0.10) / 0.05) * (1 - sstep((x - 0.20) / 0.05))
            r *= 1 + 0.20 * max(0.0, math.sin(ang)) * puff
            # 袖山と絞り口のギャザー、ひじのしわ、前腕のねじれじわ
            r += 0.0042 * math.sin(ang * 15 + math.sin(ang * 4) * 2) * (g(0.238, 0.022) + 0.6 * g(0.115, 0.02))
            r += 0.0020 * math.sin(ang * 6 + x * 40) * g(0.175, 0.045)
            r += 0.0036 * math.sin(x * 300 + 2.2 * math.sin(ang)) * g(0.335, 0.032) * (0.6 + 0.4 * math.cos(ang))
            r += 0.0017 * math.sin(x * 150 - ang * 2) * g(0.40, 0.05)
            r += 0.005 * math.sin(ang * 9) * sstep((x - 0.480) / 0.04)
            if 0.245 < x < 0.49:
                h = skin.ray_cast(o, d, 0.08)
                if h[0] is not None:
                    r = max(r, (h[0] - o).length + 0.0055)
            sag = -0.004 * g(0.40, 0.07) * max(0.0, -math.sin(ang))
            return o + d * (r + extra) + Vector((0, 0, sag))

        verts = [pt(0.086 + (0.524 - 0.086) * j / (nu - 1), i) for i in range(n) for j in range(nu)]
        o = uv_mesh("sleeve", verts, V.grid_faces(n, nu, loop=True), None, M["dress"])
        bind(o, arm, [weight(p) for p in verts])
        V.add_outline(o, 0.001)

        def ring(x, extra):
            return [pt(x, i, extra) for i in range(n)]

        def band(name, x0, x1, extra, m):
            vs = [pt(x0 + (x1 - x0) * j / 6, i, extra) for i in range(n) for j in range(7)]
            o = uv_mesh(name, vs, V.grid_faces(n, 7, loop=True), None, m)
            bind(o, arm, [weight(p) for p in vs])
            V.add_outline(o, 0.0008)
            for x in (x0, x1):
                r = ring(x, extra + 0.0008)
                tube_w(arm, name + "_edge", r + [r[0]], 0.0017, M["piping"], weight)

        dirs = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
        fwd = Vector((s, 0, 0))
        band("puff_band", 0.240, 0.256, 0.003, M["satin"])
        lace("puff_lace", ring(0.254, 0.002), [(d * 0.45 + fwd) for d in dirs], dirs, 0.030, lace_cuff, arm=arm,
             group=f"J_Bip_{side}_UpperArm", loop=True, gather=0.005, repeat=0.04)
        band("cuff_band", 0.440, 0.488, 0.0035, M["velvet"])
        for x in (0.450, 0.464, 0.478):
            p = pt(x, 0, 0.0075)        # i = 0 は手首の前側
            ball("cuff_btn", p, 0.0048, M["silver"], sq=0.55, normal=Vector((0, 1, 0)),
                 group=f"J_Bip_{side}_LowerArm", arm=arm)
        lace("cuff_lace_a", ring(0.480, 0.004), [(d * 0.60 + fwd) for d in dirs], dirs, 0.046, lace_cuff, arm=arm,
             group=f"J_Bip_{side}_LowerArm", loop=True, gather=0.008, repeat=0.038, step=0.002)
        lace("cuff_lace_b", ring(0.505, 0.002), [(d * 0.80 + fwd) for d in dirs], dirs, 0.030, lace_cuff, arm=arm,
             group=f"J_Bip_{side}_LowerArm", loop=True, gather=0.007, repeat=0.032, step=0.002)

    # 袖に隠れる腕の肌は消す (ひじでの突き抜け防止)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index == si
                                                and 0.15 < abs(f.calc_center_median().x) < 0.50])
    bm.to_mesh(body.data)
    bm.free()


def tube_w(arm, name, pts, rad, m, weight):
    o = V.tube(name, pts, rad, m, seg=6, line=0, cap=False)
    bind(o, arm, [weight(v.co) for v in o.data.vertices])
    return o


# ---------------------------------------------------------------- 髪
PALETTE = {
    "stops": [0.0, 0.16, 0.42, 0.72, 1.0],
    "grad": [(214, 212, 228), (232, 232, 244), (220, 220, 240), (210, 206, 242), (222, 196, 238)],
    "dark": (150, 142, 188), "light": (255, 254, 255), "ring": (255, 255, 255),
    "shadow": (0.70, 0.68, 0.86), "shadow_back": (0.68, 0.64, 0.85),
}

BANGS = [
    ("b_mid", 0.018, [(0.008, 0.165), (0.000, 0.122), (-0.005, 0.086), (-0.012, 0.052)], 0.019, 0.0085),
    ("b_mid2", 0.020, [(0.015, 0.164), (0.012, 0.126), (0.009, 0.098), (0.003, 0.070)], 0.012, 0.0050),
    ("b_r1", 0.022, [(0.033, 0.168), (0.046, 0.132), (0.052, 0.104), (0.053, 0.080)], 0.028, 0.0055),
    ("b_r2", 0.030, [(0.052, 0.162), (0.067, 0.124), (0.073, 0.092), (0.074, 0.056)], 0.028, 0.0040),
    ("b_r3", 0.040, [(0.068, 0.152), (0.083, 0.108), (0.087, 0.060), (0.084, 0.010)], 0.022, 0.0065),
    ("b_rw", 0.024, [(0.034, 0.150), (0.038, 0.116), (0.033, 0.092), (0.024, 0.074)], 0.006, 0.0100),
    ("b_l1", 0.016, [(-0.006, 0.170), (-0.026, 0.136), (-0.033, 0.104), (-0.031, 0.070)], 0.026, 0.0060),
    ("b_l2", 0.012, [(-0.022, 0.170), (-0.047, 0.134), (-0.057, 0.102), (-0.058, 0.070)], 0.028, 0.0045),
    ("b_l3", 0.000, [(-0.046, 0.164), (-0.070, 0.125), (-0.080, 0.085), (-0.079, 0.040)], 0.026, 0.0060),
    ("b_lw", 0.014, [(-0.012, 0.158), (-0.024, 0.116), (-0.018, 0.088), (-0.006, 0.064)], 0.006, 0.0110),
    ("b_u1", 0.020, [(0.030, 0.165), (0.032, 0.130), (0.028, 0.108), (0.017, 0.092)], 0.022, 0.0015),
    ("b_u2", -0.020, [(-0.018, 0.165), (-0.022, 0.130), (-0.018, 0.108), (-0.010, 0.090)], 0.022, 0.0015),
    ("b_u3", 0.048, [(0.062, 0.152), (0.075, 0.114), (0.077, 0.092), (0.068, 0.076)], 0.022, 0.0012),
    ("b_u4", -0.044, [(-0.060, 0.152), (-0.072, 0.114), (-0.072, 0.092), (-0.065, 0.076)], 0.022, 0.0012),
]

STRANDS = [
    {"name": "frame", "w": 0.028, "th": 0.009, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.040, 0.066, 0.200), (0.084, 0.076, 0.140), (0.100, 0.064, 0.060), (0.100, 0.064, -0.020),
             (0.092, 0.070, -0.085), ("clear", 0.082, 0.070, -0.165), ("clear", 0.092, 0.060, -0.250)]},
    {"name": "frame2", "w": 0.036, "th": 0.009, "face": "head", "prof": (0.55, 0.45, 1.6), "gap": 0.022,
     "pts": [(0.060, 0.050, 0.195), (0.100, 0.050, 0.125), (0.112, 0.054, 0.030), (0.108, 0.056, -0.060),
             ("clear", 0.102, 0.060, -0.150), ("clear", 0.110, 0.060, -0.260), ("clear", 0.098, 0.050, -0.360),
             ("clear", 0.122, 0.050, -0.450)]},
    {"name": "side", "w": 0.030, "th": 0.008, "prof": (0.6, 0.35, 1.4), "gap": 0.016,
     "pts": [(0.076, 0.030, 0.175), (0.110, 0.030, 0.070), (0.116, 0.032, -0.030), (0.124, 0.040, -0.110),
             ("clear", 0.132, 0.040, -0.200), (0.152, 0.075, -0.310), (0.170, 0.070, -0.430), (0.156, 0.060, -0.540)]},
]

BACK = [
    {"name": "back", "seed": 13, "n": 19, "half": 0.100, "end": -0.80, "spread": 1.50, "amp": 0.048, "flick": 0.15,
     "ripple": 2.0, "w": (0.056, 0.074), "thin": 0.75, "curl": (-12, -8, 6, 10, 14), "curl_from": 0.80,
     "prof": (0.5, 0.5, 3.0)},
    {"name": "inner", "seed": 29, "n": 13, "half": 0.106, "end": -0.62, "spread": 1.15, "amp": 0.036, "flick": 0.2,
     "ripple": 1.2, "w": (0.052, 0.068), "thin": 0.85, "curl": (-12, -6, 6, 12), "curl_from": 0.78,
     "prof": (0.6, 0.5, 3.0)},
]


def nape(B):
    """耳の後ろとうなじを覆う内側の房。"""
    for i, az in enumerate(range(96, 265, 12)):
        a = math.radians(az)
        x, y = math.sin(a), math.cos(a)
        pts = [B.on_dome(az, 30, 0.001), B.on_dome(az, 2, 0.004), B.on_dome(az, -24, 0.002),
               B.P(0.092 * x, 0.094 * y - 0.012, -0.040), B.P(0.098 * x, 0.085 * y - 0.040, -0.120),
               B.P(0.100 * x, 0.060 * y - 0.075, -0.215 - 0.02 * (i % 3))]
        B.A.add("nape%02d" % i, pts, 0.040, 0.008, B.radial, HS.prof(0.6, 0.45, 2.4), 8, cup=0.3)


def braid(B, s):
    """こめかみから後頭部の中央へ渡る三つ編み。"""
    way = [(52, 44), (72, 28), (92, 16), (116, 9), (146, 7), (174, 8)]
    pts = [B.on_dome(s * az, el, 0.019) for az, el in way]
    path = V.bez(pts, 40)
    d = [0.0]
    for a, b in zip(path, path[1:]):
        d.append(d[-1] + (b - a).length)
    for k in range(3):
        ctrl = []
        n = 70
        j = 0
        for i in range(n):
            u = d[-1] * i / (n - 1)
            while j < len(d) - 2 and d[j + 1] < u:
                j += 1
            p = path[j].lerp(path[j + 1], (u - d[j]) / max(d[j + 1] - d[j], 1e-9))
            T = (path[j + 1] - path[j]).normalized()
            N = B.radial(p, 0)
            N = (N - T * N.dot(T)).normalized()
            S = T.cross(N).normalized()
            ph = u / 0.052 * 2 * math.pi + k * 2 * math.pi / 3
            ctrl.append(p + S * (0.0115 * math.sin(ph)) + N * (0.0055 * math.sin(2 * ph)))
        B.A.add("braid%d_%d" % (k, s), ctrl, 0.0175, 0.0125, B.radial,
                lambda t: 0.55 + 0.45 * sstep(t * 8) - 0.35 * sstep((t - 0.9) / 0.1), samples=2, cup=0.05)


def hair(arm, face, body, head, dress, M):
    style = {"crown": MH.CROWN, "bangs": BANGS, "strands": STRANDS, "sheets": BACK, "palette": PALETTE}
    B = HS.Builder(V, head, face, body, style)
    vs, fs = [], []
    for o in dress:
        base = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        fs += [[base + i for i in p.vertices] for p in o.data.polygons]
    for v in body.data.vertices:
        vs.append(v.co.copy())
    B.body_bvh = BVHTree.FromPolygons(vs, fs)
    B.crown()
    B.bangs()
    B.strands()
    B.sheets()
    B.cap()
    nape(B)
    for g, a, b in B.A.groups:                      # 胸より下の横髪をゆるく波打たせる
        if g.startswith(("frame", "side_")):
            s = 1 if g.endswith("_r") else -1
            for p in B.A.verts[a:b]:
                t = sstep((head.z - 0.10 - p.z) / 0.14)
                ph = (p.z - head.z) * 21 + (1.7 if g.startswith("side") else 0.0)
                p.x += s * 0.018 * t * math.sin(ph)
                p.y += 0.006 * t * math.cos(ph)
    braid(B, 1)
    braid(B, -1)
    head_m, back_m = B.materials("k_")
    A, L = B.A.mesh("k_headhair", head_m), B.B.mesh("k_back_hair", back_m)

    # 後ろ髪はドレスの外を通す (首より下だけ)
    tree = BVHTree.FromPolygons(vs, fs)
    z0 = head.z - 0.07
    for v in L.data.vertices:
        co = v.co
        if co.z > z0:
            continue
        ys = []
        for dz in (-0.02, 0.0, 0.02):
            h = tree.ray_cast(Vector((co.x, -1.0, co.z + dz)), Vector((0, 1, 0)))
            if h[0] is not None and h[0].y < 0.05:
                ys.append(h[0].y)
        if ys:
            limit = min(ys) - 0.016 + 0.18 * (co.y + 0.14)
            if co.y > limit:
                co.y += (limit - co.y) * sstep((z0 - co.z) / 0.06)
    for o in (A, L):
        MH.attach(arm, o)
        V.add_outline(o, 0.0008)
    head_accessories(arm, head, B, A, M)
    return A, L


def head_accessories(arm, head, B, A, M):
    hg = "J_Bip_C_Head"
    # 後ろ: 編み込みの合わせ目の黒リボン
    p = B.on_dome(180, 8, 0.030)
    V.bow("hair_bow", p, Vector((0, -1, 0.15)), 0.085, M["ribbon"], tail=2.6, group=hg, arm=arm)
    gem("hair_bow_gem", p + Vector((0, -0.020, 0)), Vector((0, -1, 0.1)), 0.008, 0.011, M, group=hg, arm=arm)
    # 後ろから正面にも見えるリボンの羽
    for s in (1, -1):
        p = B.on_dome(s * 108, 17, 0.028)
        V.bow("braid_bow", p, Vector((s, -0.15, 0.25)).normalized(), 0.040, M["ribbon"], tail=2.2, group=hg, arm=arm)
    # 左のこめかみ (正面画像の右側) の髪飾り: 宝石の花と垂れる縞リボン
    p = B.on_dome(-58, 36, 0.024)
    n = (p - B.center).normalized() * 0.6 + Vector((0, 0.8, 0))
    n.normalize()
    V.bow("side_bow", p - n * 0.006, n, 0.046, M["ribbon"], tail=0, roll=-0.55, group=hg, arm=arm, knot=False)
    rx, up, nn = V.frame_of(n)
    for i in range(6):
        a = 2 * math.pi * i / 6 + 0.3
        d = rx * math.cos(a) + up * math.sin(a)
        V.tube("petal", [p + d * 0.010 + nn * 0.006, p + d * 0.020 + nn * 0.008, p + d * 0.031 + nn * 0.003],
               [0.0025, 0.0048, 0.0004], M["silver"], seg=8, group=hg, arm=arm, line=0.0004)
    gem("side_gem", p + nn * 0.008, nn, 0.0085, 0.0100, M, group=hg, arm=arm)
    for k, (dx, ln, w) in enumerate(((-0.004, 0.19, 0.013), (-0.022, 0.14, 0.011))):
        path = V.bez([p + nn * 0.004, p + Vector((dx - 0.012, 0.012, -0.05)), p + Vector((dx - 0.026, 0.004, -ln * 0.65)),
                      p + Vector((dx - 0.018, 0.016, -ln))], 8)
        for off, wid, m in ((0.0, w, M["ribbon"]), (0.0012, w * 0.22, M["stripe"])):
            verts = []
            for i, q in enumerate(path):
                t = i / (len(path) - 1)
                tw = 0.35 + 0.65 * abs(math.cos(t * 3.4 + k))
                for u in (-1, 0, 1):
                    notch = 0.012 * (1 - abs(u)) if i == len(path) - 1 else 0
                    verts.append(q + rx * (u * wid / 2 * tw) + nn * (off + (0.002 if u == 0 else 0)) + up * notch)
            V.mesh_obj("side_tail", verts, V.grid_faces(len(path), 3), m, line=0.0005 if not off else 0,
                       group=hg, arm=arm)


# ---------------------------------------------------------------- ポーズと撮影
def pose(arm):
    bpy.context.view_layer.update()
    V.ik(arm, "R", Vector((0.050, 0.150, 1.035)), Vector((1.0, -0.45, -0.1)), 0)
    V.ik(arm, "L", Vector((-0.046, 0.168, 1.028)), Vector((-1.0, -0.45, -0.1)), 0)
    V.aim_hand(arm, "R", (-0.88, 0.22, -0.30), (-0.05, -1.0, 0.0))
    V.aim_hand(arm, "L", (0.86, 0.20, -0.36), (0.05, -1.0, 0.0))
    V.curl_fingers(arm, "R", {"Index": (14, 18, 12), "Middle": (18, 22, 14), "Ring": (22, 26, 16), "Little": (26, 30, 18)})
    V.curl_fingers(arm, "L", {"Index": (10, 16, 10), "Middle": (16, 22, 14), "Ring": (20, 26, 16), "Little": (24, 30, 18)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), -3))
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, f"J_Bip_{side}_UpperLeg", V.Q((0, 1, 0), s * 1.0))


def background(path):
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    bg = V.ramp(np.linspace(0, 1, h)[:, None] * np.ones((1, w)),
                [(0, (236, 240, 252)), (0.5, (246, 236, 250)), (1, (222, 226, 244))]).astype(np.float32)
    out = np.ones((h, w, 4), np.float32)
    al = a[..., 3:4]
    out[..., :3] = a[..., :3] * al + bg * (1 - al)
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def build():
    arm, face, body = load()
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    M = mats()
    V.add_underwear(arm, body)                       # 下着は共通の 1 組をそのまま使う
    tights(arm, body, cloth("k_tights", (58, 46, 62), shadow=(0.62, 0.52, 0.66), gloss=0.12))
    top = bodice(arm, body, M)
    T = Torso(top)
    chest_details(arm, T, M)
    collar(arm, body, face, M)
    brooch(arm, T, M)
    corset(arm, T, M)
    skirts(arm, T, M)
    before = set(bpy.data.objects)
    sleeves(arm, body, M)
    arms = set(bpy.data.objects) - before
    dress = [o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0] in
             ("bodice", "yoke", "corset", "skirt_base", "skirt_mid", "skirt_ruffle", "peplum", "collar",
              "yoke_lace", "placket")]
    V.add_outline(body, 0.00105)
    face.data.shape_keys.key_blocks["target_25"].value = 0.22   # 表情: 閉じ口の微笑み
    V.shape_mouth(face, shrink=MOUTH_SHRINK, lift=0.0)
    A, L = hair(arm, face, body, head, dress, M)
    pose(arm)
    MH.settle(V, arm, [A, L])
    A.modifiers["outline"].thickness = 0.00065
    L.modifiers["outline"].thickness = 0.00065
    return arm


V.background = background

if __name__ == "__main__":
    arm = build()
    V.render(arm)
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(V.OUT, "black.blend"), compress=True)
    print("DONE")
