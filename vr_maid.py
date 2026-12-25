"""CC0 VRoid 素体を改造して猫耳メイドの女の子を作る。
素体: bases/Victoria_Rubin.vrm (顔・体・服) + bases/HairSample_Female.vrm (髪・猫耳)
実行: blender -b --factory-startup --python-exit-code 1 --python vr_maid.py -- [--quick]
"""
import bpy, bmesh, math, os, sys, shutil, tempfile, random
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output", "vr_maid")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS
random.seed(7)

LIGHT = Vector((0.55, 0.62, 0.55)).normalized()


def lin(c):
    """sRGB (0-255) -> linear"""
    r = []
    for v in c:
        v /= 255
        r.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return tuple(r)


# ---------------------------------------------------------------- 読み込み
def import_vrm(name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".glb")
    shutil.copy(os.path.join(ROOT, "bases", name + ".vrm"), p)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=p)
    shutil.rmtree(d, ignore_errors=True)
    new = [o for o in bpy.data.objects if o not in before]
    r = {o.name.split(".")[0]: o for o in new}
    r["_all"] = new
    return r


def tex_of(mat):
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            return n.image
    return None


def get_px(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)[::-1].copy()


def new_img(name, a):
    h, w = a.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(np.clip(a, 0, 1)[::-1], np.float32).ravel())
    img.pack()
    return img


# ---------------------------------------------------------------- 色加工
def luma(a):
    return a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11


def ramp(t, stops):
    xs = [s[0] for s in stops]
    out = np.empty(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, xs, [s[1][c] / 255 for s in stops])
    return out


def hue_sat(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    dd = np.where(d == 0, 1, d)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60
    return h, d / np.where(mx == 0, 1, mx)


def blend(a, mask, rgb):
    m = mask[..., None]
    a[..., :3] = a[..., :3] * (1 - m) + rgb * m


def paint_onepiece(a):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 2048
    yy, xx = np.mgrid[0:h, 0:w] / s
    hue, sat = hue_sat(a)
    lum = luma(a)
    top = yy < 1068
    # 金の飾りと紐 -> 水色
    gold = top & (hue > 18) & (hue < 55) & (sat > 0.42)
    blend(a, gold.astype(np.float32), ramp(lum, [(0.3, (110, 170, 205)), (0.8, (185, 232, 244)), (1, (240, 252, 255))]))
    asc = top & (xx > 930) & (xx < 1118) & (yy > 585) & (yy < 915) & (sat > 0.13)
    blend(a, asc.astype(np.float32), ramp(lum, [(0.4, (222, 208, 232)), (0.75, (250, 244, 250)), (1, (255, 255, 255))]))
    gold &= ~asc
    # 胸下の生成り色 -> 水色
    cream = top & (yy > 930) & (xx > 530) & (xx < 1520) & (hue > 15) & (hue < 50) & (sat > 0.08) & ~gold
    blend(a, cream.astype(np.float32), ramp(lum, [(0.65, (150, 200, 226)), (0.92, (196, 232, 244))]))
    # 袖口の桃色レース -> 水色
    cuff = top & ((xx < 535) | (xx > 1515)) & (yy > 780)
    pink = cuff & (sat > 0.10)
    blend(a, pink.astype(np.float32), ramp(lum, [(0.5, (140, 195, 225)), (0.85, (198, 234, 246)), (1, (255, 255, 255))]))
    low = top & (xx > 535) & (xx < 1515) & (yy > 880)
    blend(a, low.astype(np.float32), ramp(lum, [(0.6, (232, 224, 242)), (0.95, (255, 253, 255))]))
    # 上半身の白は少し明るくして紫の影を弱める
    wh = top & (sat < 0.12)
    a[..., :3][wh] = a[..., :3][wh] * 0.7 + 0.3 * np.array([1.0, 0.985, 0.99], np.float32)
    # スカート: 上側を桃色に塗り替え (ひだの陰影と白線つき)
    sk = ~top
    u = xx / 2048
    pleat = 0.5 + 0.5 * np.sin(u * 2 * math.pi * 22 + np.sin(u * 2 * math.pi * 5) * 1.2)
    edge = 1745 + 14 * np.abs(np.sin(u * math.pi * 30))  # 裾の波
    grad = ramp(yy, [(1068, (226, 140, 172)), (1180, (250, 172, 199)), (1500, (255, 190, 212)), (1750, (255, 214, 228))])
    shade = (1 - 0.13 * np.clip((0.45 - pleat) * 3, 0, 1) * np.clip((yy - 1100) / 300, 0, 1))[..., None]
    col = grad * shade + (1 - shade) * np.array([0.55, 0.3, 0.55], np.float32)
    stripe = (np.abs(yy - 1668) < 11) | (np.abs(yy - 1704) < 4)
    col[stripe] = (1.0, 0.97, 0.98)
    body = sk & (yy < edge)
    a[..., :3][body] = col[body]
    a[..., 3][body] = np.where(yy[body] < 1900, 1.0, a[..., 3][body])
    # 裾の下は白フリル
    fr = sk & (yy >= edge)
    g = np.clip((lum - 0.6) / 0.4, 0, 1)
    fcol = ramp(g, [(0, (214, 196, 226)), (0.6, (244, 236, 248)), (1, (255, 254, 255))])
    a[..., :3][fr] = fcol[fr]
    line = sk & (yy >= edge) & (yy < edge + 9)
    a[..., :3][line] = (0.86, 0.62, 0.76)
    return a


def paint_body_tex(a):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 2048
    yy, xx = np.mgrid[0:h, 0:w] / s
    hue, sat = hue_sat(a)
    legs = ((xx < 500) | (xx > 1548)) & (yy > 1300)
    gold = legs & (sat > 0.1) & (yy > 1290) & (yy < 1420) & (hue > 20) & (hue < 65)
    blend(a, gold.astype(np.float32), np.array([0.985, 0.96, 0.975], np.float32))
    return a


def paint_shoes(a):
    a = a.copy()
    hue, sat = hue_sat(a)
    gold = (hue > 18) & (hue < 55) & (sat > 0.3)
    blend(a, gold.astype(np.float32), ramp(luma(a), [(0.3, (110, 170, 205)), (0.8, (185, 232, 244)), (1, (240, 252, 255))]))
    return a


def paint_mouth(a):
    """口の中を明るい桃赤にして暗く見えないようにする"""
    a = a.copy()
    hue, sat = hue_sat(a)
    red = ((hue < 25) | (hue > 320)) & (sat > 0.25)
    soft = ramp(luma(a), [(0.2, (168, 74, 94)), (0.4, (214, 104, 122)), (0.6, (242, 146, 156))])
    blend(a, red.astype(np.float32), soft)
    return a


def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    lum = luma(a)
    c = ramp(lum, [(0.12, (20, 40, 110)), (0.3, (30, 80, 170)), (0.5, (38, 150, 214)),
                   (0.68, (80, 205, 238)), (0.85, (180, 244, 250))])
    a[..., :3] = c
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        # 下側に桃色のハート
        x = (xx - cx) / 30.0
        y = -(yy - 312) / 30.0
        heart = ((x * x + y * y - 1) ** 3 - x * x * y ** 3) < 0
        heart &= a[..., 3] > 0.5
        a[..., :3][heart] = (1.0, 0.55, 0.78)
    return a


def paint_hair(a):
    a = a.copy()
    h, w = a.shape[:2]
    lum = luma(a)
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 99.5)
    t = np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1)
    v = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    root = ramp(t, [(0, (190, 150, 222)), (0.35, (214, 178, 240)), (0.7, (233, 204, 250)), (1, (253, 241, 255))])
    mid = ramp(t, [(0, (200, 160, 228)), (0.35, (224, 190, 244)), (0.7, (240, 214, 252)), (1, (255, 246, 255))])
    tip = ramp(t, [(0, (176, 176, 232)), (0.35, (198, 200, 246)), (0.7, (220, 224, 252)), (1, (244, 247, 255))])
    k1 = np.clip((v - 0.15) / 0.3, 0, 1)[..., None]
    k2 = np.clip((v - 0.6) / 0.35, 0, 1)[..., None]
    a[..., :3] = (root * (1 - k1) + mid * k1) * (1 - k2) + tip * k2
    return a


# ---------------------------------------------------------------- マテリアル
def toon(name, img=None, color=None, tint=(1, 1, 1), alpha="CLIP", shadow=(0.70, 0.56, 0.74),
         ao=0.0, rim=0.0, hair_z=None, outline=False, gloss=0.0, cull=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new

    def math_(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate([a, b]):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def mix(f, a, b, kind="MIX"):
        n = N("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = kind
        for idx, v in ((0, f), (6, a), (7, b)):
            if isinstance(v, (int, float)):
                n.inputs[idx].default_value = v
            elif isinstance(v, tuple):
                n.inputs[idx].default_value = (*v, 1)
            else:
                L(v, n.inputs[idx])
        return n.outputs[2]

    def smooth(v, lo, hi):
        n = N("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        n.inputs["From Min"].default_value = lo
        n.inputs["From Max"].default_value = hi
        L(v, n.inputs["Value"])
        return n.outputs["Result"]

    tex = None
    if img:
        tex = N("ShaderNodeTexImage")
        tex.image = img
        base = tex.outputs["Color"]
        if tint != (1, 1, 1):
            base = mix(1.0, base, tint, "MULTIPLY")
    else:
        rgb = N("ShaderNodeRGB")
        rgb.outputs[0].default_value = (*color, 1)
        base = rgb.outputs[0]
    geo = N("ShaderNodeNewGeometry")
    sep = N("ShaderNodeSeparateXYZ")
    if outline:
        col = mix(1.0, base, (0.36, 0.22, 0.34), "MULTIPLY")
    else:
        dot = N("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        L(geo.outputs["Normal"], dot.inputs[0])
        dot.inputs[1].default_value = LIGHT
        lit = smooth(dot.outputs["Value"], -0.1, 0.55)
        if ao:
            an = N("ShaderNodeAmbientOcclusion")
            an.inputs["Distance"].default_value = ao
            an.samples = 8
            lit = math_("MINIMUM", lit, smooth(an.outputs["AO"], 0.3, 0.75))
        col = mix(lit, mix(1.0, base, shadow, "MULTIPLY"), base)
        if hair_z is not None:
            # 天使の輪: 頭部の一定の高さに細い毛束状の光
            L(geo.outputs["Position"], sep.inputs[0])
            ang = math_("ARCTAN2", sep.outputs["X"], sep.outputs["Y"])
            wave = math_("ADD", math_("MULTIPLY", math_("SINE", math_("MULTIPLY", ang, 30)), 0.004),
                         math_("MULTIPLY", math_("SINE", math_("MULTIPLY", ang, 13)), 0.005))
            d = math_("ABSOLUTE", math_("SUBTRACT", math_("ADD", sep.outputs["Z"], wave), hair_z))
            band = math_("SUBTRACT", 1.0, smooth(d, 0.002, 0.014), True)
            col = mix(math_("MULTIPLY", band, 0.4), col, (1.0, 0.93, 1.0))
        if rim:
            lw = N("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.25
            col = mix(math_("MULTIPLY", smooth(lw.outputs["Facing"], 0.55, 0.95), rim), col, (1.0, 0.9, 1.0))
        if gloss:
            h = (LIGHT + Vector((0, 1, 0))).normalized()
            d2 = N("ShaderNodeVectorMath")
            d2.operation = "DOT_PRODUCT"
            L(geo.outputs["Normal"], d2.inputs[0])
            d2.inputs[1].default_value = h
            col = mix(math_("MULTIPLY", smooth(d2.outputs["Value"], 0.93, 0.97), gloss), col, (1.0, 1.0, 1.0))
    em = N("ShaderNodeEmission")
    L(col, em.inputs["Color"])
    tr = N("ShaderNodeBsdfTransparent")
    ms = N("ShaderNodeMixShader")
    a = None
    if tex and alpha:
        a = tex.outputs["Alpha"]
        if alpha == "CLIP":
            a = math_("GREATER_THAN", a, 0.5)
    if outline:
        front = math_("SUBTRACT", 1.0, geo.outputs["Backfacing"])
        lp = N("ShaderNodeLightPath")
        front = math_("MULTIPLY", front, lp.outputs["Is Camera Ray"])
        a = front if a is None else math_("MULTIPLY", a, front)
    if cull:
        front = math_("SUBTRACT", 1.0, geo.outputs["Backfacing"])
        a = front if a is None else math_("MULTIPLY", a, front)
    if a is None:
        ms.inputs[0].default_value = 1.0
    else:
        L(a, ms.inputs[0])
    L(tr.outputs[0], ms.inputs[1])
    L(em.outputs[0], ms.inputs[2])
    o = N("ShaderNodeOutputMaterial")
    L(ms.outputs[0], o.inputs["Surface"])
    return m


def add_outline(obj, thickness, only=None):
    """反転ハルの輪郭線。only: 輪郭を付ける元材質番号の集合"""
    me = obj.data
    n = len(me.materials)
    for i in range(n):
        src = me.materials[i]
        img = tex_of(src)
        col = None if img else tuple(next(nd for nd in src.node_tree.nodes if nd.type == "RGB").outputs[0].default_value)[:3]
        me.materials.append(toon(src.name + "_line", img=img, color=col, outline=True))
    mod = obj.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = n
    mod.use_rim = False
    if only is not None:
        vg = obj.vertex_groups.new(name="line_w")
        vs = {v for p in me.polygons if p.material_index in only for v in p.vertices}
        vg.add(list(vs), 1.0, "REPLACE")
        mod.vertex_group = vg.name
        mod.thickness_vertex_group = 0.0


# ---------------------------------------------------------------- 形の部品
MATS = {}


def mat(key, rgb=None, **kw):
    if key not in MATS:
        MATS[key] = toon(key, color=lin(rgb), **kw)
    return MATS[key]


def mesh_obj(name, verts, faces, m, smooth=True, line=0.0007, group=None, arm=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    if group:
        vg = o.vertex_groups.new(name=group)
        vg.add(range(len(verts)), 1.0, "REPLACE")
        mod = o.modifiers.new("arm", "ARMATURE")
        mod.object = arm
    if line:
        add_outline(o, line)
    return o


def grid_faces(nu, nv, base=0, loop=False):
    f = []
    for i in range(nu if loop else nu - 1):
        j2 = (i + 1) % nu
        for j in range(nv - 1):
            f.append((base + i * nv + j, base + j2 * nv + j, base + j2 * nv + j + 1, base + i * nv + j + 1))
    return f


def resample(pts, n, loop=False):
    p = list(pts) + ([pts[0]] if loop else [])
    d = [0.0]
    for a, b in zip(p, p[1:]):
        d.append(d[-1] + (b - a).length)
    out = []
    k = 0
    for i in range(n):
        s = d[-1] * i / (n if loop else n - 1)
        while k < len(d) - 2 and d[k + 1] < s:
            k += 1
        t = (s - d[k]) / max(d[k + 1] - d[k], 1e-9)
        out.append(p[k].lerp(p[k + 1], t))
    return out


def frill(name, path, outdirs, normals, width, pleats, amp, m, loop=False, group=None, arm=None, per=10, edge_m=None):
    """path に沿ったひだ飾り。outdirs: 広がる向き, normals: ひだが前後する向き"""
    n = pleats * per
    P = resample(path, n, loop)
    O = resample(outdirs, n, loop)
    Nn = resample(normals, n, loop)
    verts = []
    nv = 5
    total = n + (1 if loop else 0)
    for i in range(n):
        ph = 2 * math.pi * i / per
        o, nn = O[i].normalized(), Nn[i].normalized()
        for j in range(nv):
            t = j / (nv - 1)
            scallop = 1 - 0.16 * (1 - abs(math.sin(ph / 2))) if j == nv - 1 else 1
            verts.append(P[i] + o * (width * t * scallop) + nn * (math.sin(ph) * amp * t ** 0.8 + 0.3 * amp * math.sin(2 * ph) * t * t))
    obj = mesh_obj(name, verts, grid_faces(n, nv, loop=loop), m, group=group, arm=arm, line=0.0006)
    return obj


def tube(name, pts, radii, m, seg=12, group=None, arm=None, line=0.0007, cap=True):
    verts = []
    prev = None
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev is None:
            ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
            u = d.cross(ref).normalized()
        else:
            u = (prev - d * prev.dot(d)).normalized()
        prev = u
        v = d.cross(u)
        r = radii[i] if isinstance(radii, list) else radii
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(p + (u * math.cos(a) + v * math.sin(a)) * r)
    n = len(pts)
    faces = []
    for i in range(n - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    if cap:
        faces.append(tuple(range(seg))[::-1])
        faces.append(tuple(range((n - 1) * seg, n * seg)))
    return mesh_obj(name, verts, faces, m, group=group, arm=arm, line=line)


def frame_of(normal, up=Vector((0, 0, 1))):
    n = normal.normalized()
    r = up.cross(n)
    if r.length < 1e-4:
        r = Vector((1, 0, 0))
    r.normalize()
    u = n.cross(r)
    return r, u, n


def heart(name, center, normal, size, m, depth=0.45, roll=0.0, group=None, arm=None):
    r, u, n = frame_of(normal)
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)
    N = 40
    outline = []
    for i in range(N):
        t = 2 * math.pi * i / N
        x = 16 * math.sin(t) ** 3 / 17
        y = (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2.5) / 17
        outline.append((x, y))
    rings = [(1.0, 0.0), (0.93, 0.55), (0.75, 0.85), (0.45, 1.0)]
    verts, faces = [], []
    for side in (1, -1):
        base = len(verts)
        for s, z in rings:
            for x, y in outline:
                verts.append(center + (r * x * s + u * (y * s)) * size + n * (side * z * depth * size))
        verts.append(center + n * (side * depth * size * 1.05) + u * (0.05 * size))
        for k in range(len(rings) - 1):
            for i in range(N):
                a = base + k * N + i
                b = base + k * N + (i + 1) % N
                q = (a, b, b + N, a + N)
                faces.append(q if side < 0 else q[::-1])
        c = len(verts) - 1
        last = base + (len(rings) - 1) * N
        for i in range(N):
            t = (last + i, last + (i + 1) % N, c)
            faces.append(t if side < 0 else t[::-1])
    o = mesh_obj(name, verts, faces, m, group=group, arm=arm, line=0.0008)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


def bow(name, center, normal, w, m, tail=1.0, roll=0.0, group=None, arm=None, knot=True, heart_m=None):
    r, u, n = frame_of(normal)
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)

    def P(x, y, z):
        return center + r * (x * w) + u * (y * w) + n * (z * w)

    # 輪 (左右)
    for s in (1, -1):
        nu, nv = 14, 9
        verts = []
        for i in range(nu):
            t = i / (nu - 1)
            x = 0.05 + 0.95 * math.sin(t * math.pi / 2) ** 0.9
            hh = 0.07 + 0.36 * math.sin(min(t * 1.08, 1) * math.pi * 0.62) * (1 - 0.55 * max(0, t - 0.78) / 0.22)
            for j in range(nv):
                q = j / (nv - 1) * 2 - 1
                z = 0.13 * math.sin(t * math.pi) + 0.055 * math.cos(q * math.pi * 2.2) * math.sin(t * math.pi * 0.9)
                verts.append(P(s * x * (1 - 0.08 * (1 - abs(q)) * (t > 0.9)), q * hh + 0.06 * t, z))
        mesh_obj(name + "_loop", verts, grid_faces(nu, nv), m, group=group, arm=arm)
        if tail:
            nu, nv = 10, 5
            verts = []
            for i in range(nu):
                t = i / (nu - 1)
                for j in range(nv):
                    q = j / (nv - 1) * 2 - 1
                    notch = 0.14 * (1 - abs(q)) if i == nu - 1 else 0
                    x = s * (0.08 + 0.48 * t + q * (0.07 + 0.1 * t))
                    y = -0.08 - tail * 0.95 * t + notch * tail
                    z = 0.06 * math.sin(t * math.pi * 1.5) + 0.03 * math.cos(q * math.pi) - 0.03
                    verts.append(P(x, y, z))
            mesh_obj(name + "_tail", verts, grid_faces(nu, nv), m, group=group, arm=arm)
    if knot:
        if heart_m:
            heart(name + "_knot", P(0, 0, 0.16), n, w * 0.3, heart_m, roll=roll, group=group, arm=arm)
        else:
            tube(name + "_knot", [P(0, 0.17, 0.08), P(0, 0.06, 0.15), P(0, -0.06, 0.15), P(0, -0.17, 0.08)],
                 [w * 0.09, w * 0.15, w * 0.15, w * 0.09], m, group=group, arm=arm)


# ---------------------------------------------------------------- 本体
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    V = import_vrm("Victoria_Rubin")
    H = import_vrm("HairSample_Female")
    arm, face, body = V["Armature"], V["Face"], V["Body"]
    harm, hair = H["Armature"], H["Hair001"]
    bone = lambda a, n: a.matrix_world @ a.data.bones[n].head_local
    off = bone(arm, "J_Bip_C_Head") - bone(harm, "J_Bip_C_Head")

    # 髪を移植
    mw = hair.matrix_world.copy()
    hair.parent = None
    hair.modifiers.clear()
    hair.matrix_world = Matrix.Identity(4)
    hair.data.transform(mw)
    hair.data.transform(Matrix.Translation(off))
    bpy.data.objects.remove(V["Hair001"])
    for o in H["_all"]:
        try:
            if o != hair:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    for c in bpy.context.scene.collection.children_recursive:
        pass
    if hair.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(hair)

    # Victoria の後ろ髪と長袖の中間を削除
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    hb = next(i for i, n in enumerate(names) if "HairBack" in n)
    tops = next(i for i, n in enumerate(names) if "Tops" in n)
    dele = [f for f in bm.faces if f.material_index == hb or
            (f.material_index == tops and 0.232 < abs(f.calc_center_median().x)
             and f.calc_center_median().z > 1.25)]
    bmesh.ops.delete(bm, geom=dele, context="FACES")
    # 残った袖を肩先のふくらみに絞る
    for v in bm.verts:
        if not any(f.material_index == tops for f in v.link_faces):
            continue
        x, z = abs(v.co.x), v.co.z
        if x > 0.13 and z > 1.27 and x < 0.3:
            axis = Vector((v.co.x, -0.003, 1.375))
            d = v.co - axis
            t = max(0.0, min(1.0, (x - 0.135) / 0.097))
            limit = 0.036 + 0.032 * math.sin(min(t * 1.25, 1.0) * math.pi * 0.93)
            if t > 0.1 and d.length > 1e-4:
                L = d.length
                target = limit if t > 0.5 else min(L, limit + 0.01)
                v.co = axis + d * (target / L)
    # スカートをふんわり広げる
    for v in bm.verts:
        if not any(f.material_index == tops for f in v.link_faces):
            continue
        if v.co.z < 1.03 and abs(v.co.x) < 0.45:
            t = min(1.0, (1.03 - v.co.z) / 0.3)
            k = 1 + 0.24 * t ** 0.8
            v.co.x *= k
            v.co.y *= k
            v.co.z += 0.03 * t * t
    bm.to_mesh(body.data)
    bm.free()

    # ---- テクスチャとマテリアル
    head = bone(arm, "J_Bip_C_Head")

    def img_named(o, key):
        for m in o.data.materials:
            if key in m.name:
                return tex_of(m)

    one = new_img("onepiece_maid", paint_onepiece(get_px(img_named(body, "Tops"))))
    skin = new_img("body_maid", paint_body_tex(get_px(img_named(body, "Body_00_SKIN"))))
    shoe = new_img("shoes_maid", paint_shoes(get_px(img_named(body, "Shoes"))))
    iris = new_img("iris_aqua", paint_iris(get_px(img_named(face, "EyeIris"))))
    hair1 = new_img("hair_lav", paint_hair(get_px(img_named(hair, "HAIR_01"))))
    mouth = new_img("mouth_pink", paint_mouth(get_px(img_named(face, "FaceMouth"))))
    ear_in = get_px(img_named(hair, "HAIR_02"))
    ear_in[..., :3] = ramp(luma(ear_in), [(0.75, (232, 148, 180)), (0.97, (255, 210, 226))])
    ear_in = new_img("ear_inner", ear_in)
    ear_out = get_px(img_named(hair, "HAIR_01"))
    ear_out[..., :3] = ramp(luma(ear_out), [(0.05, (62, 46, 76)), (0.35, (102, 80, 120))])
    ear_out = new_img("ear_outer", ear_out)

    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n = m.name
            img = tex_of(m)
            if "Tops" in n:
                nm = toon(n, one, shadow=(0.80, 0.70, 0.86), rim=0.15)
            elif "Body_00_SKIN" in n:
                nm = toon(n, skin, shadow=(0.90, 0.72, 0.74))
            elif "Shoes" in n:
                nm = toon(n, shoe, gloss=0.5)
            elif "HairBack" in n:
                continue
            elif "Face_00_SKIN" in n:
                nm = toon(n, img, shadow=(0.95, 0.78, 0.79), ao=0.02)
            elif "FaceMouth" in n:
                nm = toon(n, mouth, ao=0, shadow=(1, 1, 1), cull=True)
            elif "EyeIris" in n:
                nm = toon(n, iris, shadow=(0.85, 0.8, 0.9), ao=0, alpha="BLEND")
            elif "Brow" in n:
                nm = toon(n, img, tint=lin((184, 148, 222)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n:
                nm = toon(n, img, tint=lin((96, 54, 112)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyeline" in n:
                nm = toon(n, img, tint=lin((100, 58, 110)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = toon(n, img, ao=0, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = toon(n, img, ao=0, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm
    # EyeExtra (演出用の目) は使わないので削除
    bm = bmesh.new()
    bm.from_mesh(face.data) if False else None
    bm.free()

    mh = toon("hair", hair1, shadow=(0.76, 0.66, 0.88), rim=0.35, hair_z=head.z + 0.175)
    hair.data.materials[0] = mh
    hair.data.materials[1] = toon("ear_in", ear_in)
    hair.data.materials.append(toon("ear_out", ear_out, rim=0.4))

    shape_hair(hair, off)

    # 髪は頭の骨に追従
    hair.parent = arm
    vg = hair.vertex_groups.get("J_Bip_C_Head") or hair.vertex_groups.new(name="J_Bip_C_Head")
    for g in list(hair.vertex_groups):
        if g != vg:
            hair.vertex_groups.remove(g)
    vg = hair.vertex_groups["J_Bip_C_Head"]
    vg.add(range(len(hair.data.vertices)), 1.0, "REPLACE")
    hair.modifiers.new("arm", "ARMATURE").object = arm

    # 眉は細く短く (全シェイプキーに同じ変形)
    bi = next(i for i, m in enumerate(face.data.materials) if "Brow" in m.name)
    bv = sorted({v for p in face.data.polygons if p.material_index == bi for v in p.vertices})
    keys = face.data.shape_keys.key_blocks
    for s_ in (1, -1):
        side = [i for i in bv if keys[0].data[i].co.x * s_ > 0]
        c = sum((keys[0].data[i].co for i in side), Vector()) / len(side)
        for k in keys:
            for i in side:
                co = k.data[i].co
                co.z = c.z + (co.z - c.z) * 0.6 - 0.001
                co.x = c.x + (co.x - c.x) * 0.9

    # 表情
    def key(suffix, v):
        for k in keys:
            if k.name.endswith(suffix):
                k.value = v
                return
        idx = {"Fcl_MTH_Joy": 26, "Fcl_BRW_Joy": 7, "Fcl_MTH_Fun": 25}[suffix]
        keys[idx + 1].value = v
    key("Fcl_MTH_Joy", 0.46)
    key("Fcl_BRW_Joy", 0.35)

    dress(arm, body, hair, off, head)

    add_outline(body, 0.0008)
    add_outline(hair, 0.0006)

    pose(arm)
    props(arm)
    return arm


def components(me):
    par = list(range(len(me.vertices)))

    def fd(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    seen = {}
    for v in me.vertices:
        k = tuple(round(c, 5) for c in v.co)
        if k in seen:
            par[fd(v.index)] = fd(seen[k])
        else:
            seen[k] = v.index
    for e in me.edges:
        par[fd(e.vertices[0])] = fd(e.vertices[1])
    comp = {}
    for v in me.vertices:
        comp.setdefault(fd(v.index), []).append(v.index)
    return list(comp.values())


def shape_hair(hair, off):
    """ツインテールを長く波打たせて束を重ねる。猫耳は濃色にして少し大きくする"""
    me = hair.data
    zH = off.z
    tails, ears = [], []
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        zmin = min(p.z for p in co) - zH
        zmax = max(p.z for p in co) - zH
        cx = (min(p.x for p in co) + max(p.x for p in co)) / 2
        if zmin < 1.385 and abs(cx) > 0.09:
            tails.append((c, 1 if cx > 0 else -1))
        elif zmax > 1.6615:
            ears.append((set(c), 1 if cx > 0 else -1))
    inner = {v for p in me.polygons if p.material_index == 1 for v in p.vertices}
    earset = set()
    for c, s in ears:
        earset |= c
    for p in me.polygons:
        if p.material_index == 0 and p.vertices[0] in earset:
            p.material_index = 2
    for s in (1, -1):
        vs = [i for i in earset | inner if me.vertices[i].co.x * s > 0]
        base = Vector((s * 0.07, off.y + 0.0, 1.61 + zH))
        for i in vs:
            v = me.vertices[i]
            v.co = base + (v.co - base) * 1.22 + Vector((s * 0.004, 0, 0.004))

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    info = []
    for c, s in tails:
        info.append(([bm.verts[i] for i in c], s))
    groups = []
    for verts, s in info:
        vset = set(verts)
        faces = list({f for v in verts for f in v.link_faces})
        groups.append((faces, s))

    def deform(p, s, K, ph, spread, back, amp):
        tie = Vector((s * 0.095, -0.025, 1.60 + zH))
        d = p - tie
        if d.z > 0:
            return p.copy()
        t = min(1.0, -d.z / 0.29)
        z = tie.z + d.z * (1 + (K - 1) * min(1.0, t * 1.6)) + 0.16 * max(0.0, t - 0.8) ** 1.3
        fat = 1 + 0.55 * math.sin(min(t * 1.15, 1) * math.pi)
        x = tie.x + d.x * fat + s * (spread * t ** 1.3 + amp * math.sin(t * 8.5 + ph) * t + 0.11 * max(0.0, t - 0.72) ** 1.2)
        y = tie.y + d.y * fat - back * t + amp * 1.1 * math.sin(t * 7.0 + ph * 1.7) * t
        return Vector((x, y, z))

    newgeo = []
    for gi, (faces, s) in enumerate(groups):
        edges = list({e for f in faces for e in f.edges})
        long_e = [e for e in edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.018]
        r = bmesh.ops.subdivide_edges(bm, edges=long_e, cuts=3, use_grid_fill=True)
    bm.verts.ensure_lookup_table()
    bm.to_mesh(me)
    bm.free()

    # 細分化後にもう一度束を拾って変形・複製
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    tails = []
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        zmin = min(p.z for p in co) - zH
        cx = (min(p.x for p in co) + max(p.x for p in co)) / 2
        if zmin < 1.385 and abs(cx) > 0.09:
            tails.append(([bm.verts[i] for i in c], 1 if cx > 0 else -1))
    rnd = random.Random(3)
    for n, (verts, s) in enumerate(tails):
        faces = list({f for v in verts for f in v.link_faces})
        copies = []
        for extra in range(2 if n % 2 == 0 else 1):
            d = bmesh.ops.duplicate(bm, geom=faces)
            copies.append([g for g in d["geom"] if isinstance(g, bmesh.types.BMVert)])
        for k, vv in enumerate([verts] + copies):
            K = rnd.uniform(2.0, 3.0) + (0.3 if k else 0)
            ph = rnd.uniform(0, 1.6) + (0 if s > 0 else 0.4) + k * 1.3
            spread = rnd.uniform(0.09, 0.22) + k * 0.05
            back = rnd.uniform(0.0, 0.09) + k * 0.02
            amp = rnd.uniform(0.065, 0.10)
            for v in vv:
                v.co = deform(v.co, s, K, ph, spread, back, amp)
    bm.to_mesh(me)
    bm.free()
    me.update()


def bvh_of(obj, pred=None, mats=None):
    me = obj.data
    vs = [v.co.copy() for v in me.vertices]
    polys = []
    for p in me.polygons:
        if mats is not None and p.material_index not in mats:
            continue
        if pred and not all(pred(vs[i]) for i in p.vertices):
            continue
        polys.append(list(p.vertices))
    return BVHTree.FromPolygons(vs, polys)


def dress(arm, body, hair, off, head):
    white = mat("white", (255, 252, 253), shadow=(0.72, 0.64, 0.86))
    blue = mat("blue", (190, 229, 244), shadow=(0.66, 0.66, 0.86), rim=0.2)
    pink = mat("pink", (249, 165, 194), shadow=(0.72, 0.48, 0.68), rim=0.2)
    hotpink = mat("hotpink", (240, 112, 154), shadow=(0.70, 0.40, 0.60), gloss=0.8)
    aqua = mat("aqua", (120, 205, 228), gloss=0.6)

    tops = [i for i, m in enumerate(body.data.materials) if "Tops" in m.name]
    torso = bvh_of(body, pred=lambda c: abs(c.x) < 0.2, mats=set(tops))
    anyb = bvh_of(body, pred=lambda c: abs(c.x) < 0.2)

    def radial(z, th, off_=0.0, tree=torso):
        d = Vector((math.sin(th), math.cos(th), 0))
        hit = tree.ray_cast(Vector((0, 0, z)) + d * 0.6, -d)
        if hit[0] is None:
            return Vector((0, 0, z)) + d * 0.1, d
        return hit[0] + d * off_, d

    def front(x, z, off_=0.006):
        hit = torso.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            hit = anyb.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            return None
        return hit[0] + Vector((0, off_, 0))

    def cring(z, th, o_):
        """胴に沿う帯。スカート上端の張り出しを拾わないよう半径を抑える"""
        p, d = radial(z, th, 0.0)
        ref, _ = radial(1.12, th, 0.0)
        r = min(Vector((p.x, p.y, 0)).length, Vector((ref.x, ref.y, 0)).length * 1.08)
        return Vector((0, 0, z)) + d * (r + o_)

    # ---- コルセット (胸下〜腰)
    z0, z1 = 1.072, 1.19
    nu, nv = 72, 7
    ring = []
    for i in range(nu):
        th = 2 * math.pi * i / nu
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            ring.append(cring(z, th, 0.0065))
    mesh_obj("corset", ring, grid_faces(nu, nv, loop=True), blue)
    for z in (z0, z1):
        pts = [cring(z, 2 * math.pi * i / nu, 0.0078) for i in range(nu + 1)]
        tube("corset_edge", pts, 0.0028, white, seg=8)
    for sx in (-0.036, 0.036):
        for z in (1.155, 1.1):
            p = front(sx, z, 0.012)
            if p:
                heart("corset_btn", p, Vector((sx * 3, 1, 0)), 0.0105, hotpink)

    # ---- 肩ひも
    for s in (1, -1):
        pts, dirs, nrm = [], [], []
        for k in range(16):
            t = k / 15
            z = 1.185 + (1.365 - 1.185) * t
            x = s * (0.056 + 0.03 * t)
            p = front(x, z, 0.007)
            if p is None:
                continue
            pts.append(p)
        hit = anyb.ray_cast(Vector((s * 0.09, -0.005, 1.7)), Vector((0, 0, -1)))
        topz = hit[0].z if hit[0] else 1.4
        pts.append(Vector((s * 0.09, pts[-1].y * 0.55, min(topz, 1.41) + 0.004)))
        pts.append(Vector((s * 0.092, -0.005, min(topz, 1.41) + 0.008)))
        verts = []
        for i, p in enumerate(pts):
            for dx in (-0.011, 0, 0.011):
                verts.append(p + Vector((dx, 0.001 if dx == 0 else 0, 0)))
        mesh_obj("strap", verts, grid_faces(len(pts), 3), blue)
        path = [p + Vector((s * 0.011, -0.001, 0)) for p in pts]
        frill("strap_frill", path, [Vector((s, 0.05, 0.25))] * len(path), [Vector((0, 1, 0))] * len(path),
              0.028, 13, 0.006, white)

    # ---- エプロン
    skirtb = bvh_of(body, pred=lambda c: abs(c.x) < 0.45, mats=set(tops))

    def apron_pt(x, z, off_=0.014):
        hit = skirtb.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
        y = hit[0].y if hit[0] is not None else 0.1
        return Vector((x, y + off_, z))

    ztop, zbot = 1.072, 0.80

    def half(t):
        base = 0.082 + 0.052 * math.sin(min(t * 1.3, 1) * math.pi / 2)
        if t > 0.55:
            base *= math.sqrt(max(0.0, 1 - ((t - 0.55) / 0.5) ** 2))
        return base

    nu, nv = 25, 22
    grid = [[None] * nv for _ in range(nu)]
    for i in range(nu):
        q = i / (nu - 1) * 2 - 1
        for j in range(nv):
            t = j / (nv - 1)
            x = q * half(t)
            z = ztop + (zbot - ztop) * t - 0.012 * (1 - q * q) * t
            grid[i][j] = apron_pt(x, z)
    # 縦方向に凸凹をならす
    for _ in range(3):
        for i in range(nu):
            for j in range(1, nv - 1):
                y = (grid[i][j - 1].y + grid[i][j + 1].y) / 2
                grid[i][j].y = max(grid[i][j].y, y)
    verts = [grid[i][j] for i in range(nu) for j in range(nv)]
    mesh_obj("apron", verts, grid_faces(nu, nv), white)
    border = [grid[0][j] for j in range(1, nv)] + [grid[i][nv - 1] for i in range(1, nu)] + [grid[nu - 1][j] for j in range(nv - 2, 0, -1)]
    cen = Vector((0, 0, 0.99))
    outd = []
    for p in border:
        d = Vector((p.x, 0, (p.z - cen.z) * 0.9)).normalized()
        outd.append(d)
    frill("apron_frill", [p + Vector((0, 0.002, 0)) for p in border], outd, [Vector((0, 1, 0))] * len(border),
          0.04, 30, 0.009, white)
    tube("apron_line", [p + Vector((0, 0.004, 0)) for p in border], 0.0022, mat("lace", (232, 206, 232)), seg=6, line=0)
    p = apron_pt(0.066, 1.012, 0.03)
    heart("apron_heart", p, Vector((0.25, 1, 0.05)), 0.033, hotpink, roll=0.12)

    # ---- 胸元の大きなリボン
    p = front(0, 1.372, 0.02)
    bow("neck_bow", p, Vector((0, 1, 0.18)), 0.075, pink, tail=1.05, heart_m=hotpink)
    for z in (1.272, 1.235, 1.208):
        q = front(0, z, 0.007)
        if q:
            heart("button", q, Vector((0, 1, 0)), 0.0065, aqua)

    # ---- 背中の大きなリボン
    p, d = radial(1.07, math.pi, 0.03, tree=torso)
    bow("back_bow", p, Vector((0, -1, 0)), 0.14, white, tail=1.3)

    # ---- 裾のペチコートフリル
    skirt_mesh = body.data
    nseg = 96
    hv = [skirt_mesh.vertices[k].co for k in {k for p in skirt_mesh.polygons if p.material_index in tops for k in p.vertices}]
    hv = [c for c in hv if c.z < 0.95 and abs(c.x) < 0.45]
    hem = []
    for i in range(nseg):
        th = 2 * math.pi * i / nseg
        sec = [c for c in hv if abs(math.remainder(math.atan2(c.x, c.y) - th, 2 * math.pi)) < 0.3]
        zmin = min(c.z for c in sec)
        low = [c for c in sec if c.z < zmin + 0.035]
        hem.append((zmin, max(math.hypot(c.x, c.y) for c in low)))
    for _ in range(4):
        hem = [tuple((hem[i - 1][k] + 2 * hem[i][k] + hem[(i + 1) % nseg][k]) / 4 for k in (0, 1)) for i in range(nseg)]
    # 前開きから脚の付け根が見えないように、内側に白いペチコートを重ねる
    zb = float(np.median([h[0] for h in hem])) + 0.03
    zt, nvp = 1.06, 10
    under, path, outd, nrm = [], [], [], []
    for i, (z, r) in enumerate(hem):
        th = 2 * math.pi * i / nseg
        d = Vector((math.sin(th), math.cos(th), 0))
        rt = math.hypot(*radial(1.085, th)[0].xy) * 0.96
        rb = r * 0.88
        wave = math.sin(th * 24)
        for j in range(nvp):
            t = j / (nvp - 1)
            zc = zt + (zb - zt) * t
            rr = rt + (rb - rt) * t ** 1.15 + 0.006 * wave * t
            for dz in (-0.03, 0.0, 0.03):  # 表のスカートより必ず内側
                hit = skirtb.ray_cast(Vector((0, 0, zc + dz)), d)
                if hit[0] is not None and j > 0:
                    rr = min(rr, max(math.hypot(hit[0].x, hit[0].y) - 0.014, rt * 0.9))
            under.append(d * rr + Vector((0, 0, zc)))
        p = under[-1]
        path.append(p + Vector((0, 0, 0.006)))
        outd.append(Vector((d.x * 0.45, d.y * 0.45, -0.9)).normalized())
        nrm.append(d)
    mesh_obj("petticoat", under, grid_faces(nseg, nvp, loop=True), white)
    frill("petti", path, outd, nrm, 0.045, 48, 0.009, white, loop=True)

    # ---- 袖のふくらみの口・手首のカフス
    for s, side in ((1, "R"), (-1, "L")):
        for x, rad, group, wid in ((0.227, 0.041, "UpperArm", 0.022), (0.497, 0.027, "LowerArm", 0.022)):
            g = f"J_Bip_{side}_{group}"
            a = arm.data.bones[g].head_local
            b = arm.data.bones[g].tail_local
            yc = a.y + (0.016 if x > 0.4 else 0.0)
            zc = a.z - 0.002
            n = 40
            ringdir = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
            x0, x1 = (x - 0.008, x + 0.014) if x < 0.4 else (x - 0.018, x + 0.028)
            verts = []
            for i in range(n):
                for xx in (x0, (x0 + x1) / 2, x1):
                    verts.append(Vector((s * xx, yc, zc)) + ringdir[i] * rad)
            mesh_obj("cuff", verts, grid_faces(n, 3, loop=True), blue, group=g, arm=arm)
            for xx, sgn in ((x0, -1), (x1, 1)):
                path = [Vector((s * xx, yc, zc)) + d * (rad - 0.001) for d in ringdir]
                outd = [(d * 0.8 + Vector((s * sgn * 0.75, 0, 0))).normalized() for d in ringdir]
                frill("cuff_frill", path, outd, ringdir, wid if x > 0.4 else 0.018, 13, 0.0055, white,
                      loop=True, group=g, arm=arm, per=8)
            p = Vector((s * (x0 + x1) / 2, yc + rad + 0.004, zc))
            heart("cuff_heart", p, Vector((0, 1, 0)), 0.009, hotpink, group=g, arm=arm)

    # ---- 頭まわり
    hg = "J_Bip_C_Head"
    hairb = bvh_of(hair, pred=lambda c: abs(c.x) < 0.125 and c.z > head.z + 0.03, mats={0})
    center = Vector((0, head.y + 0.005, head.z + 0.085))

    def onhead(th, y_off, out=0.004):
        d = Vector((math.sin(th), y_off, math.cos(th))).normalized()
        hit = hairb.ray_cast(center + d * 0.5, -d)
        if hit[0] is None:
            return center + d * 0.13, d
        return hit[0] + d * out, d

    th = [math.radians(-74 + 148 * i / 36) for i in range(37)]
    band = [onhead(t, 0.25, 0.006) for t in th]
    pts = [b[0] for b in band]
    for _ in range(6):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    dirs = [(p - center).normalized() for p in pts]
    pts = [p + d * 0.004 for p, d in zip(pts, dirs)]
    frill("headdress", pts, [(d + Vector((0, -0.12, 0.1))).normalized() for d in dirs], [Vector((0, 1, 0))] * len(pts),
          0.042, 17, 0.009, white, group=hg, arm=arm)
    frill("headdress_in", [p + Vector((0, 0.006, 0)) for p in pts], [(d + Vector((0, 0.2, 0))).normalized() for d in dirs],
          [Vector((0, 1, 0))] * len(pts), 0.019, 22, 0.004, white, group=hg, arm=arm)
    tube("headband", [p + Vector((0, 0.011, 0)) for p in pts], 0.006, blue, group=hg, arm=arm)

    # ヘアピン (ハート + ×)
    bhair = bvh_of(hair, mats={0})
    for x, z, sz, m_, roll in ((0.067, 0.142, 0.022, mat("lilac", (214, 180, 246), gloss=0.9), 0.3),
                               (-0.07, 0.112, 0.024, hotpink, -0.25)):
        hit = bhair.ray_cast(Vector((x, 0.6, head.z + z)), Vector((0, -1, 0)))
        p = (hit[0] if hit[0] else Vector((x, 0.1, head.z + z))) + Vector((0, 0.012, 0))
        nrm = Vector((x * 4, 1, 0.3))
        heart("pin_heart", p, nrm, sz, m_, roll=roll, group=hg, arm=arm)
        q = p + Vector((0, -0.002, -0.03))
        for a in (0.6, -0.6):
            d = Vector((math.cos(a), 0, math.sin(a))) * 0.022
            hb = []
            for t in (-1, -0.5, 0, 0.5, 1):
                pt = q + d * t
                h2 = bhair.ray_cast(Vector((pt.x, 0.6, pt.z)), Vector((0, -1, 0)))
                hb.append(Vector((pt.x, max(pt.y, (h2[0].y if h2[0] else pt.y) + 0.004), pt.z)))
            tube("pin_x", hb, 0.0033, mat("pin", (246, 150, 196), gloss=0.9), seg=8, group=hg, arm=arm)
    # ツインテールの付け根のリボン
    for s in (1, -1):
        p = Vector((s * 0.128, head.y + 0.012, 1.595 + off.z))
        bow("tie_bow", p, Vector((s * 0.55, 1, 0.1)), 0.068, pink, tail=1.55, roll=-s * 0.35, group=hg, arm=arm)


# ---------------------------------------------------------------- ポーズ
def rot_world(arm, name, q):
    pb = arm.pose.bones[name]
    mw = arm.matrix_world
    pivot = mw @ pb.head
    M = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    pb.matrix = mw.inverted() @ M @ mw @ pb.matrix
    bpy.context.view_layer.update()


def Q(axis, deg):
    return Matrix.Rotation(math.radians(deg), 4, Vector(axis)).to_quaternion()


def pbhead(arm, n):
    return arm.matrix_world @ arm.pose.bones[n].head


def ik(arm, side, wrist, pole, twist):
    u, l, h = (f"J_Bip_{side}_{n}" for n in ("UpperArm", "LowerArm", "Hand"))
    S, E, W = pbhead(arm, u), pbhead(arm, l), pbhead(arm, h)
    a, b = (E - S).length, (W - E).length
    d = wrist - S
    L = min(d.length, a + b - 1e-4)
    d.normalize()
    ca = (a * a + L * L - b * b) / (2 * a * L)
    p = pole - d * pole.dot(d)
    p.normalize()
    elbow = S + d * (a * ca) + p * (a * math.sqrt(max(0, 1 - ca * ca)))
    rot_world(arm, u, (E - S).rotation_difference(elbow - S))
    E, W = pbhead(arm, l), pbhead(arm, h)
    rot_world(arm, l, (W - E).rotation_difference(S + d * L - E))
    E, W = pbhead(arm, l), pbhead(arm, h)
    axis = (W - E).normalized()
    rot_world(arm, l, Q(axis, twist * 0.5))
    rot_world(arm, h, Q(axis, twist * 0.5))


def pose(arm):
    bpy.context.view_layer.update()
    # 指を曲げる
    for side, s, amounts in (("R", 1, {"Index": 22, "Middle": 48, "Ring": 58, "Little": 64}),
                             ("L", -1, {"Index": 14, "Middle": 24, "Ring": 32, "Little": 40})):
        for f, deg in amounts.items():
            for k in (1, 2, 3):
                n = f"J_Bip_{side}_{f}{k}"
                if n in arm.pose.bones:
                    rot_world(arm, n, Q((0, 1, 0), s * deg * (1.0 if k < 3 else 0.7)))
        for k, deg in ((1, 10), (2, 22), (3, 22)):
            n = f"J_Bip_{side}_Thumb{k}"
            if n in arm.pose.bones:
                rot_world(arm, n, Q((0, 0, 1), -s * deg))
    ik(arm, "R", Vector((0.205, 0.125, 1.34)), Vector((0.7, -0.15, -1)), -95)
    ik(arm, "L", Vector((-0.30, 0.045, 0.935)), Vector((-0.8, -0.6, 0.1)), 12)
    rot_world(arm, "J_Bip_R_Hand", Q((0, 1, 0), -12))
    rot_world(arm, "J_Bip_C_Neck", Q((0, 1, 0), 3))
    rot_world(arm, "J_Bip_C_Head", Q((0, 1, 0), 6))
    rot_world(arm, "J_Bip_C_Head", Q((0, 0, 1), 3))
    for side, s in (("R", 1), ("L", -1)):
        rot_world(arm, f"J_Bip_{side}_UpperLeg", Q((0, 1, 0), s * 1.0))


def bez(pts, n):
    """Catmull-Rom"""
    P = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out = []
    for i in range(1, len(P) - 2):
        for k in range(n):
            t = k / n
            p0, p1, p2, p3 = P[i - 1:i + 3]
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return out


def props(arm):
    hotpink = MATS["hotpink"]
    pink = MATS["pink"]
    # ハートのキャンディ (右手の親指と人差し指の間)
    a = pbhead(arm, "J_Bip_R_Index2")
    b = pbhead(arm, "J_Bip_R_Thumb3")
    grip = (a + b) / 2 + Vector((0, 0.006, 0))
    d = Vector((-0.22, 0.28, 0.9)).normalized()
    tube("stick", [grip - d * 0.035, grip + d * 0.085], 0.0042, mat("stick", (250, 246, 250)), seg=10)
    c = grip + d * 0.122
    candy = mat("candy", (252, 150, 184), shadow=(0.75, 0.5, 0.7), gloss=1.0, rim=0.5)
    heart("candy", c, Vector((0, 1, 0)), 0.047, candy, depth=0.28, roll=0.45)
    heart("candy_in", c + Vector((0, 0.011, -0.002)), Vector((0, 1, 0)), 0.027, mat("candy2", (255, 188, 210), gloss=1.0), depth=0.25, roll=0.45)

    # しっぽ (腰の後ろから左手の先へ)
    hand = pbhead(arm, "J_Bip_L_Middle2")
    pts = [Vector((-0.02, -0.09, 0.95)), Vector((-0.12, -0.24, 0.78)), Vector((-0.30, -0.17, 0.62)),
           Vector((-0.43, -0.03, 0.69)), Vector((-0.41, 0.03, 0.85)), hand + Vector((-0.012, 0.0, 0.004)),
           hand + Vector((0.03, 0.01, 0.055))]
    path = bez(pts, 12)
    tm = mat("tail", (88, 66, 108), shadow=(0.6, 0.5, 0.7), rim=0.35)
    rad = [0.021 - 0.005 * max(0, (i / len(path) - 0.75) * 4) for i in range(len(path))]
    tube("tail", path, rad, tm, seg=16)
    for k, sz in ((int(len(path) * 0.36), 0.066), (int(len(path) * 0.68), 0.055)):
        bow("tail_bow", path[k] + Vector((0, 0.028, 0)), Vector((0, 1, 0)), sz, pink, tail=1.3, roll=0.25)


# ---------------------------------------------------------------- 撮影
def render(arm):
    os.makedirs(OUT, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8 if QUICK else 32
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
    head = pbhead(arm, "J_Bip_C_Head")
    views = {
        "front": (0, 1.86, (0, 0, 0.885), (900, 1500)),
        "angle": (35, 1.86, (0, 0, 0.885), (900, 1500)),
        "side": (90, 1.86, (0, 0, 0.885), (900, 1500)),
        "back": (180, 1.86, (0, 0, 0.885), (900, 1500)),
        "face": (0, 0.44, (head.x * 0.5, 0, head.z + 0.045), (1100, 1100)),
        "chest": (25, 0.62, (0, 0, 1.15), (900, 900)),
    }
    only = [a.split("=")[1].split(",") for a in ARGS if a.startswith("--views=")]
    only = only[0] if only else [v for v in views if v != "chest"]
    scale = 0.6 if QUICK else 1.0
    for name in only:
        yaw, size, tgt, res = views[name]
        y = math.radians(yaw)
        tgt = Vector(tgt)
        co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        sc.render.resolution_x = int(res[0] * scale)
        sc.render.resolution_y = int(res[1] * scale)
        path = os.path.join(OUT, name + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        background(path)


def background(path):
    """透明背景の画像に白と薄桃の枠を敷く"""
    img = bpy.data.images.load(path)
    a = get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    bg = np.ones((h, w, 3), np.float32)
    mx, my = int(w * 0.07), int(h * 0.05)
    bg[my:h - my, mx:w - mx] = (0.985, 0.875, 0.91)
    al = a[..., 3:4]
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = a[..., :3] * al + bg * (1 - al)
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


if __name__ == "__main__":
    arm = build()
    render(arm)
    if not QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "maid.blend"), compress=True)
    print("DONE")
