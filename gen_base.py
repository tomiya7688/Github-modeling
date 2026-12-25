"""解析の要約値 (output/gen/measure.json) から、アニメ調の女性型素体をゼロから作る。

    blender -b --factory-startup --python-exit-code 1 --python gen_base.py -- \
        [--height 1.59] [--girth 1.0] [--head 1.0] [--blend out.blend] [--render output/gen]

VRM の頂点も画像も読み込まない。形は断面の要約値から組み立て、テクスチャはここで描く。
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "output" / "gen" / "measure.json").read_text(encoding="utf-8"))
M, META = DATA["mean"], DATA["meta"]

SKIN = np.array([0.985, 0.855, 0.775])
SKIN_SHADE = (0.97, 0.82, 0.83)
HAIR = np.array([0.40, 0.25, 0.22])
IRIS = np.array([0.20, 0.45, 0.55])
LINE = (0.30, 0.13, 0.12)


class P:
    height = 1.59
    girth = 1.0
    head = 1.0

    @classmethod
    def H(cls):
        return cls.height

    @classmethod
    def hh(cls):
        return M["head_h"] * cls.height * cls.head


def chin_u():
    return P.H() - P.hh()


def W(x, f, u):
    """(左右, 前, 上) → Blender 座標 (正面は -Y)"""
    return (x, -f, u)


def smooth_interp(x, xs, ys):
    """Catmull-Rom 補間 (範囲外は端の値)"""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    x = np.clip(np.asarray(x, float), xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, x, side="right") - 1, 0, len(xs) - 2)
    m = np.gradient(ys, xs)
    h = xs[i + 1] - xs[i]
    s = (x - xs[i]) / h
    return ((2 * s ** 3 - 3 * s ** 2 + 1) * ys[i] + (s ** 3 - 2 * s ** 2 + s) * h * m[i]
            + (-2 * s ** 3 + 3 * s ** 2) * ys[i + 1] + (s ** 3 - s ** 2) * h * m[i + 1])


# ---------------------------------------------------------------- メッシュと材質の道具
def new_obj(name, verts, faces, mat=None, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    me.update()
    if uvs is not None:
        layer = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                layer.data[li].uv = uvs[me.loops[li].vertex_index]
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def image(name, rgba):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.pack()
    return img


def toon(name, color=(1, 1, 1), shade=SKIN_SHADE, shift=-0.1, img=None, alpha=False, attr=None):
    """カメラ空間の法線と光の向きで2階調にする発光材質 (照明不要)。色は sRGB で指定"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    lin = lambda c: tuple(float(v) ** 2.2 for v in c) + (1.0,)
    geo = N("ShaderNodeNewGeometry")
    vt = N("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    L(geo.outputs["Normal"], vt.inputs[0])
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    L(vt.outputs[0], dot.inputs[0])
    dot.inputs[1].default_value = Vector((-0.35, 0.45, -0.82)).normalized()
    ramp = N("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = shift - 0.06
    ramp.inputs["From Max"].default_value = shift + 0.06
    L(dot.outputs["Value"], ramp.inputs["Value"])
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    L(ramp.outputs[0], mix.inputs["Factor"])
    mix.inputs["A"].default_value = lin(shade)
    mix.inputs["B"].default_value = (1, 1, 1, 1)
    mul = N("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    L(mix.outputs["Result"], mul.inputs["A"])
    em = N("ShaderNodeEmission")
    L(mul.outputs["Result"], em.inputs["Color"])
    if img is None:
        mul.inputs["B"].default_value = lin(color)
        if attr:  # 頂点色を塗り分けの層として掛ける
            at = N("ShaderNodeAttribute")
            at.attribute_name = attr
            tint = N("ShaderNodeMix")
            tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
            tint.inputs["Factor"].default_value = 1.0
            tint.inputs["A"].default_value = lin(color)
            L(at.outputs["Color"], tint.inputs["B"])
            L(tint.outputs["Result"], mul.inputs["B"])
        L(em.outputs[0], out.inputs["Surface"])
        return mat
    tex = N("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "EXTEND"
    L(tex.outputs["Color"], mul.inputs["B"])
    if alpha:
        tr = N("ShaderNodeBsdfTransparent")
        ms = N("ShaderNodeMixShader")
        L(tex.outputs["Alpha"], ms.inputs["Fac"])
        L(tr.outputs[0], ms.inputs[1])
        L(em.outputs[0], ms.inputs[2])
        L(ms.outputs[0], out.inputs["Surface"])
    else:
        L(em.outputs[0], out.inputs["Surface"])
    return mat


def outline(ob, width, color=(0.42, 0.22, 0.2)):
    """反転ハル。裏面は透明にする"""
    mat = bpy.data.materials.new("outline")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out, ms, geo = N("ShaderNodeOutputMaterial"), N("ShaderNodeMixShader"), N("ShaderNodeNewGeometry")
    em, tr = N("ShaderNodeEmission"), N("ShaderNodeBsdfTransparent")
    em.inputs["Color"].default_value = tuple(v ** 2.2 for v in color) + (1,)
    L(geo.outputs["Backfacing"], ms.inputs["Fac"])
    L(em.outputs[0], ms.inputs[1])
    L(tr.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs["Surface"])
    ob.data.materials.append(mat)
    mod = ob.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = width
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = len(ob.data.materials) - 1
    mod.use_rim = False


def recalc(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def loft(rings, cap_start=True, cap_end=True):
    """同じ点数の閉じた輪を順に繋ぐ"""
    n = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    for flag, start in ((cap_start, 0), (cap_end, (len(rings) - 1) * n)):
        if flag:
            c = len(verts)
            verts.append(tuple(np.mean(verts[start:start + n], axis=0)))
            for k in range(n):
                faces.append((start + k, start + (k + 1) % n, c))
    return verts, faces


# ---------------------------------------------------------------- 頭の形
HT = META["HEAD_T"]
FS = META["FRONT_S"]
NOSE_T = M["nose_t"]


def head_section(t):
    """高さ t (0=あご, 1=頭頂) の断面の要約値 (頭の高さ比)"""
    ha = META["HEAD_A"]
    hr = np.array(M["head_rad"])
    w_face = smooth_interp(t, HT, M["face_halfw"])
    w_skull = smooth_interp(t, HT, hr[:, ha.index(90)])
    k = np.clip((t - 0.72) / 0.14, 0, 1)
    w = float(w_face * (1 - k) + w_skull * k)
    front = np.array(M["face_front"])
    fr = [float(smooth_interp(t, HT, front[:, i])) for i in range(len(FS))]
    top_front = float(smooth_interp(t, HT, hr[:, 0]))
    dome = [top_front * max(0.0, 1 - s * s) ** 0.3 for s in FS]
    fr = [a * (1 - k) + b * k for a, b in zip(fr, dome)]
    sk = np.array(M["skull_back"])
    back = [float(smooth_interp(t, HT, sk[:, i])) for i in range(sk.shape[1])]
    if t > 0.98:
        q = max(0.0, (1 - t) / 0.02) ** 0.55
        w, fr, back = w * q, [v * q for v in fr], [v * q for v in back]
    return w, fr, back


def front_f(t, x, sec=None):
    """前面の奥行き (頭の軸から)。x, 戻り値とも頭の高さ比"""
    w, fr, _ = sec or head_section(t)
    s = min(abs(x) / max(w, 1e-6), 1.0)
    base = list(fr)
    base[0] = fr[1] + 0.004  # 鼻は別の狭い山にする
    f = float(np.interp(s, FS, base))
    nose = max(0.0, fr[0] - base[0]) * math.exp(-(x / 0.022) ** 2)
    return f + nose


FRONT_N = 30
BACK_DEG = list(range(100, 181, 10))


def head_ring(t):
    """右耳側→正面→左→後ろ と一周する輪 (頭の高さ比の x, f)"""
    sec = head_section(t)
    w, fr, back = sec
    ss = np.sin(np.linspace(-math.pi / 2, math.pi / 2, FRONT_N * 2 + 1))
    ss = np.sign(ss) * np.abs(ss) ** 1.25
    pts = [(s * w, front_f(t, s * w, sec)) for s in ss]
    side_f = pts[-1][1]
    angs = [90, 110, 130, 155, 180]
    tail = []
    for a in BACK_DEG[:-1]:
        r = float(np.interp(a, angs, back))
        x = w * r / max(back[0], 1e-6) * math.sin(math.radians(a))
        f = r * math.cos(math.radians(a)) + side_f * (1 - (a - 90) / 90) ** 1.6
        tail.append((x, f))
    pts += tail + [(0.0, -back[-1])] + [(-x, f) for x, f in tail[::-1]]
    return pts


def head_point(x, t, offset=0.0):
    """前面の点を Blender 座標で返す (offset は m、前向き)"""
    hh = P.hh()
    f = front_f(t, x)
    return W(x * hh, M["head_axis_f"] * P.H() + f * hh + offset, chin_u() + t * hh)


def eye_outline(n=48, scale=1.0, side=1):
    """開口の輪郭: (x, t, f) の配列。角度0が目尻、90°が上"""
    loop = np.array(M["eye_loop"])
    dep = np.array(M["eye_loop_depth"])
    a0 = np.arange(len(loop)) * 2 * math.pi / len(loop)
    a = np.arange(n) * 2 * math.pi / n
    dx = np.interp(a, a0, loop[:, 0], period=2 * math.pi)
    dt = np.interp(a, a0, loop[:, 1], period=2 * math.pi)
    f = np.interp(a, a0, dep, period=2 * math.pi)
    return np.stack([side * (M["eye_cx"] + dx * scale), M["eye_t"] + dt * scale, f], axis=1)


def eye_depth(x, t, side):
    """白目の皿の奥行き。縁は開口の奥行き、中央は引っ込む"""
    loop = np.array(M["eye_loop"])
    cx, ct = side * M["eye_cx"], M["eye_t"]
    dx, dt = (x - cx) * side, t - ct
    a = math.atan2(dt / (M["eye_h"] / 2), dx / (M["eye_w"] / 2))
    a0 = np.arange(len(loop)) * 2 * math.pi / len(loop)
    ex = np.interp(a, a0, loop[:, 0], period=2 * math.pi)
    et = np.interp(a, a0, loop[:, 1], period=2 * math.pi)
    rho = min(1.0, math.hypot(dx, dt) / max(math.hypot(ex, et), 1e-6))
    edge = np.interp(a, a0, M["eye_loop_depth"], period=2 * math.pi)
    centre = np.mean(M["eye_loop_depth"]) - 0.03
    return float(centre + (edge - centre) * rho ** 2.2)


def eye_point(x, t, side, offset=0.0):
    hh = P.hh()
    return W(x * hh, M["head_axis_f"] * P.H() + eye_depth(x, t, side) * hh + offset, chin_u() + t * hh)


# ---------------------------------------------------------------- 顔の絵
TEX_W = 0.9  # 正面投影テクスチャが覆う幅 (頭の高さ比)


def face_uv(x, t):
    return (x / TEX_W + 0.5, t)


def grid_xy(res, xr, tr):
    x = np.linspace(xr[0], xr[1], res)
    t = np.linspace(tr[0], tr[1], res)
    return np.meshgrid(x, t)


def blend(img, mask, color, amount=1.0):
    a = np.clip(mask * amount, 0, 1)[..., None]
    img[..., :3] = img[..., :3] * (1 - a) + np.array(color) * a


def soft_ellipse(X, T, cx, ct, rx, rt, soft=1.0):
    d = np.sqrt(((X - cx) / rx) ** 2 + ((T - ct) / rt) ** 2)
    return np.clip((1 - d) / soft + 0.5, 0, 1)


def face_texture(res=1024):
    X, T = grid_xy(res, (-TEX_W / 2, TEX_W / 2), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = SKIN
    ecx, et = M["eye_cx"], M["eye_t"]
    mt = M["mouth_t"]
    mw = 0.078
    for s in (-1, 1):
        blend(img, soft_ellipse(X, T, s * 0.205, 0.27, 0.10, 0.055, 1.6) * np.clip((0.30 - np.abs(X)) / 0.07, 0, 1),
              (0.98, 0.66, 0.62), 0.28)
        blend(img, soft_ellipse(X, T, s * ecx, et + 0.045, 0.095, 0.05, 1.4), (0.95, 0.70, 0.65), 0.45)
        # 二重の線
        u = (X - s * ecx) * s / 0.075
        line = np.clip(1 - np.abs(T - (et + 0.096 - 0.022 * u * u)) / 0.0035, 0, 1) * (np.abs(u - 0.1) < 0.75)
        blend(img, line, (0.70, 0.40, 0.34), 0.7)
    # 鼻: 小さな影の線
    blend(img, soft_ellipse(X, T, 0.006, NOSE_T - 0.008, 0.008, 0.012, 0.8), (0.82, 0.52, 0.45), 0.75)
    # 口
    u = X / mw
    curve = mt + 0.006 * u * u - 0.003
    line = np.clip(1.6 - np.abs(T - curve) / 0.0028, 0, 1) * np.clip((1 - np.abs(u)) * 4, 0, 1)
    blend(img, soft_ellipse(X, T, 0, mt - 0.017, 0.048, 0.016, 1.5), (0.95, 0.62, 0.60), 0.4)
    blend(img, line, (0.62, 0.27, 0.25), 0.95)
    blend(img, soft_ellipse(X, T, 0, mt - 0.012, 0.012, 0.005, 1.0), (1.0, 0.93, 0.9), 0.55)
    blend(img, np.clip((0.04 - T) / 0.05, 0, 1), (0.93, 0.72, 0.66), 0.35)
    return image("tex_face", img)


def eye_white_texture(res=256):
    X, T = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = (0.97, 0.955, 0.955)
    blend(img, np.clip((T - 0.0) / 0.55, 0, 1), (0.74, 0.67, 0.73), 0.9)
    return image("tex_eyewhite", img)


def iris_texture(res=512):
    """層: 濃い外周 → 縦の明暗 → 瞳孔 → 下の明るい三日月"""
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    R = np.sqrt(X * X + Y * Y)
    img = np.zeros((res, res, 4))
    k = np.clip((0.55 - Y) / 1.45, 0, 1)[..., None]
    img[..., :3] = IRIS * 0.28 * (1 - k) + np.clip(IRIS * 1.55, 0, 1) * k
    ang = np.arctan2(Y, X)
    streak = 0.5 + 0.5 * np.sin(ang * 34) * np.sin(ang * 13 + 1)
    blend(img, streak * ((R > 0.42) & (R < 0.86)), IRIS * 0.55, 0.25)
    blend(img, soft_ellipse(X, Y, 0, 0.02, 0.33, 0.40, 0.25), IRIS * 0.16, 1.0)
    crescent = soft_ellipse(X, Y, 0, -0.56, 0.62, 0.34, 0.6) * (1 - soft_ellipse(X, Y, 0, -0.30, 0.55, 0.30, 0.5))
    blend(img, crescent, np.clip(IRIS * 1.6 + 0.35, 0, 1), 0.95)
    blend(img, np.clip((Y - 0.25) / 0.6, 0, 1), IRIS * 0.14, 0.85)
    blend(img, np.clip((R - 0.82) / 0.12, 0, 1), IRIS * 0.15, 0.95)
    img[..., 3] = np.clip((1.0 - R) / 0.02, 0, 1)
    return image("tex_iris", img)


def hilite_texture(res=256):
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    a = soft_ellipse(X, Y, 0.34, 0.34, 0.20, 0.16, 0.3)
    b = soft_ellipse(X, Y, -0.36, -0.40, 0.09, 0.07, 0.4) * 0.85
    img[..., 3] = np.maximum(a, b)
    return image("tex_hilite", img)


# ---------------------------------------------------------------- 頭
def build_head(mats):
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    ts = np.unique(np.concatenate([
        np.linspace(0.004, 0.12, 12), np.linspace(0.12, 0.34, 34), np.linspace(0.34, 0.56, 24),
        np.linspace(0.56, 0.96, 30), [0.975, 0.988, 0.996]]))
    rings = [[W(x * hh, f0 + f * hh, chin_u() + t * hh) for x, f in head_ring(t)] for t in ts]
    verts, faces = loft(rings, cap_start=False, cap_end=True)
    # あごの裏は首の中へ閉じる
    n = len(rings[0])
    c = len(verts)
    verts.append(W(0, f0 + 0.06 * hh, chin_u() + 0.12 * hh))
    faces += [((k + 1) % n, k, c) for k in range(n)]

    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    for f in faces:
        bm.faces.new([bv[i] for i in f])
    bm.verts.ensure_lookup_table()

    def xt(v):
        return v.co.x / hh, (v.co.z - chin_u()) / hh

    # 目の穴を開けて、開口まで同心の輪で繋ぐ
    for side in (1, -1):
        cx, ct = side * M["eye_cx"], M["eye_t"]

        def rho(v):
            x, t = xt(v)
            return math.hypot((x - cx) / (M["eye_w"] / 2), (t - ct) / (M["eye_h"] / 2))

        dead = [v for v in bm.verts if -v.co.y > f0 + 0.1 * hh and rho(v) < 1.42]
        bmesh.ops.delete(bm, geom=dead, context="VERTS")
        edges = [e for e in bm.edges if e.is_boundary
                 and all(rho(v) < 2.3 and -v.co.y > f0 + 0.1 * hh for v in e.verts)]
        adj = {}
        for e in edges:
            a, b = e.verts
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
        start = next(iter(adj))
        loop, prev = [start], None
        while True:
            cur = loop[-1]
            nxt = next(v for v in adj[cur] if v is not prev)
            if nxt is start:
                break
            prev = cur
            loop.append(nxt)

        def ang(v):
            x, t = xt(v)
            return math.atan2((t - ct) / M["eye_h"], (x - cx) * side / M["eye_w"]) % (2 * math.pi)

        # 目尻側が角度0になる向きに並べる
        turns = sum(((ang(loop[(i + 1) % len(loop)]) - ang(loop[i]) + math.pi) % (2 * math.pi) - math.pi)
                    for i in range(len(loop)))
        if turns < 0:
            loop.reverse()
        k0 = min(range(len(loop)), key=lambda i: ang(loop[i]))
        loop = loop[k0:] + loop[:k0]

        N = 48
        mid_pts, edge_pts = eye_outline(N, 1.2, side), eye_outline(N, 1.0, side)
        mid = [bm.verts.new(head_point(p[0], p[1])) for p in mid_pts]
        rim = [bm.verts.new(W(p[0] * hh, f0 + p[2] * hh, chin_u() + p[1] * hh)) for p in edge_pts]
        for i in range(N):
            j = (i + 1) % N
            bm.faces.new((mid[i], mid[j], rim[j], rim[i]))
        oa = [ang(v) for v in loop]
        for i in range(1, len(oa)):
            oa[i] = max(oa[i], oa[i - 1] + 1e-5)
        ia = [2 * math.pi * i / N for i in range(N)]
        i = j = 0
        L, K = len(loop), N
        while i < L or j < K:
            na = oa[i + 1] if i + 1 < L else oa[0] + 2 * math.pi
            nb = ia[j + 1] if j + 1 < K else 2 * math.pi
            if i < L and (na <= nb or j >= K):
                tri = (loop[i % L], loop[(i + 1) % L], mid[j % K])
                i += 1
            else:
                tri = (loop[i % L], mid[(j + 1) % K], mid[j % K])
                j += 1
            if len(set(tri)) == 3 and bm.faces.get(tri) is None:
                bm.faces.new(tri)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        back = -face.calc_center_median().y < f0 + 0.03 * hh
        for lp in face.loops:
            x, t = xt(lp.vert)
            lp[uv].uv = (0.02, 0.5) if back else face_uv(x, t)
    me = bpy.data.meshes.new("head")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("head", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mats["face"])

    # 影を平らにする法線編集: 面の法線と、軸から放射する滑らかな法線を混ぜる
    normals = []
    for v in me.vertices:
        g = Vector(v.normal)
        t = (v.co.z - chin_u()) / hh
        centre = Vector((0, -f0, chin_u() + min(max(t, 0.35), 0.62) * hh))
        s = (v.co - centre)
        s.z *= 0.6
        front = min(max((-v.co.y - f0) / (0.25 * hh), 0), 1)
        normals.append(g.lerp(s.normalized(), 0.75 * front).normalized())
    me.normals_split_custom_set_from_vertices(normals)

    # 表情キー
    ob.shape_key_add(name="Basis")
    for name, sides in (("Blink", (1, -1)), ("Blink_L", (1,)), ("Blink_R", (-1,))):
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, v in enumerate(me.vertices):
            key.data[i].co = v.co + blink_offset(v.co, sides)
    key = ob.shape_key_add(name="Joy_mouth", from_mix=False)
    key.value = 0.0
    for i, v in enumerate(me.vertices):
        x, t = v.co.x / hh, (v.co.z - chin_u()) / hh
        u = abs(x) / 0.065
        w = (min(u * u, 1.0) - 0.25) * math.exp(-max(0.0, u - 1) ** 2 * 4 - ((t - M["mouth_t"]) / 0.05) ** 2)
        if -v.co.y > f0 + 0.2 * hh:
            key.data[i].co = v.co + Vector((0, 0, 0.020 * hh * w))
    return ob


def lid_curves(x, side):
    """開口の上縁と下縁の高さ t"""
    rim = eye_outline(96, 1.0, side)
    ct = M["eye_t"]
    out = []
    for sel in (rim[rim[:, 1] >= ct - 0.002], rim[rim[:, 1] <= ct + 0.002]):
        sel = sel[np.argsort(sel[:, 0])]
        out.append(float(np.interp(x, sel[:, 0], sel[:, 1])))
    return out


def blink_offset(co, sides, lash=False):
    """上まぶたを下ろし、下まぶたを少し上げて閉じる変位"""
    hh = P.hh()
    x, t = co.x / hh, (co.z - chin_u()) / hh
    out = Vector((0, 0, 0))
    if -co.y < M["head_axis_f"] * P.H() + 0.15 * hh:
        return out
    ew = M["eye_w"] / 2
    for side in sides:
        dx = (x - side * M["eye_cx"]) * side / ew
        limit = 1.7 if lash else 1.45
        if abs(dx) > limit:
            continue
        top, bot = lid_curves(x, side)
        closed = bot + (top - bot) * 0.22
        side_fall = 1.0 if abs(dx) <= 1 else max(0.0, 1 - (abs(dx) - 1) / (limit - 1))
        if lash:  # まつ毛は下りながら細くなる
            tn = closed + (t - top) * 0.4
            dz = (tn - t) * side_fall
        elif t >= (top + bot) / 2:
            dz = (closed - top) * max(0.0, 1 - max(0.0, t - top) / 0.09) * side_fall
        elif t >= bot - 0.05:
            dz = (closed - bot) * max(0.0, 1 - max(0.0, bot - t) / 0.05) * side_fall
        else:
            continue
        forward = 0.045 * hh * max(0.0, 1 - min(abs(dx), 1.0) ** 2 * 0.6) * min(abs(dz) / 0.02, 1.0)
        out += Vector((0, -forward, dz * hh))
    return out


def eye_parts(mats):
    hh = P.hh()
    objs = []
    for side, tag in ((1, "L"), (-1, "R")):
        # 白目: 開口と同じ縁を持つ皿 (頭の穴を塞ぐ)
        N, K = 48, 8
        rim = eye_outline(N, 1.0, side)
        verts, uvs, faces = [], [], []
        cx, ct = side * M["eye_cx"], M["eye_t"]
        for k in range(K, 0, -1):
            q = k / K
            for i in range(N):
                x = cx + (rim[i, 0] - cx) * q * (1.0 if k < K else 1.0)
                t = ct + (rim[i, 1] - ct) * q
                verts.append(eye_point(x, t, side))
                uvs.append((0.5 + (x - cx) * side / M["eye_w"], 0.5 + (t - ct) / M["eye_h"]))
        verts.append(eye_point(cx, ct, side))
        uvs.append((0.5, 0.5))
        for k in range(K - 1):
            for i in range(N):
                j = (i + 1) % N
                faces.append((k * N + i, k * N + j, (k + 1) * N + j, (k + 1) * N + i))
        for i in range(N):
            faces.append(((K - 1) * N + i, (K - 1) * N + (i + 1) % N, K * N))
        objs.append(new_obj("eyewhite_" + tag, verts, faces, mats["white"], uvs))

        # 虹彩とハイライト: 白目の手前の別の面。開口の外は切る
        icx, ict = side * M["iris_cx"], M["iris_t"] - 0.004
        rx, rt = M["iris_w"] / 2 * 0.96, M["iris_h"] / 2 * 0.95
        loop = eye_outline(96, 0.995, side)
        ang_l = np.arctan2((loop[:, 1] - ct) / M["eye_h"], (loop[:, 0] - cx) / M["eye_w"])
        order = np.argsort(ang_l)

        def clamp(x, t):
            a = math.atan2((t - ct) / M["eye_h"], (x - cx) / M["eye_w"])
            lx = np.interp(a, ang_l[order], loop[order, 0], period=2 * math.pi)
            lt = np.interp(a, ang_l[order], loop[order, 1], period=2 * math.pi)
            d, lim = math.hypot(x - cx, t - ct), math.hypot(lx - cx, lt - ct)
            return (cx + (x - cx) * lim / d, ct + (t - ct) * lim / d) if d > lim else (x, t)

        for name, mat, off in (("iris", mats["iris"], 0.0006), ("hilite", mats["hilite"], 0.0011)):
            verts, uvs, faces = [], [], []
            for k in range(K, 0, -1):
                q = k / K
                for i in range(N):
                    a = 2 * math.pi * i / N
                    x, t = clamp(icx + rx * q * math.cos(a), ict + rt * q * math.sin(a))
                    verts.append(eye_point(x, t, side, off))
                    # ハイライトは左右とも同じ向きに入る
                    uvs.append((0.5 + (x - icx) / (2 * rx), 0.5 + (t - ict) / (2 * rt)))
            x, t = clamp(icx, ict)
            verts.append(eye_point(x, t, side, off))
            uvs.append((0.5 + (x - icx) / (2 * rx), 0.5 + (t - ict) / (2 * rt)))
            for k in range(K - 1):
                for i in range(N):
                    j = (i + 1) % N
                    faces.append((k * N + i, k * N + j, (k + 1) * N + j, (k + 1) * N + i))
            for i in range(N):
                faces.append(((K - 1) * N + i, (K - 1) * N + (i + 1) % N, K * N))
            objs.append(new_obj(f"{name}_{tag}", verts, faces, mat, uvs))
    return objs


def ribbon(name, pts, mat, lift=0.0012, sides=(1, -1)):
    """pts: (x, t下, t上) の列。顔の表面に沿う帯"""
    out = []
    for side in sides:
        verts, faces = [], []
        for x, tb, tt in pts:
            for k in range(3):
                t = tb + (tt - tb) * k / 2
                verts.append(head_point(side * x, t, lift))
        for i in range(len(pts) - 1):
            for k in range(2):
                a = i * 3 + k
                faces.append((a, a + 3, a + 4, a + 1))
        out.append(new_obj(f"{name}_{'L' if side > 0 else 'R'}", verts, faces, mat))
    return out


def face_lines(mats):
    ecx, et, ew, eh = M["eye_cx"], M["eye_t"], M["eye_w"] / 2, M["eye_h"] / 2
    rim = eye_outline(96)
    upper = rim[(rim[:, 1] >= et - 0.004)]
    upper = upper[np.argsort(upper[:, 0])]
    lo, hi = upper[0, 0], upper[-1, 0]
    line_x = M["line_cx"] + np.linspace(-1, 1, len(M["line_top"])) * M["line_halfw"]
    lash = []
    for x in np.linspace(lo - 0.004, hi + 0.028, 36):
        if x <= hi:
            edge = float(np.interp(x, upper[:, 0], upper[:, 1]))
        else:  # 目尻の外は少し下がって消える
            edge = float(upper[-1, 1]) - 0.002 + (x - hi) * 0.5
        s = (x - lo) / (hi + 0.028 - lo)
        thick = float(np.interp(s, [0, 0.12, 0.45, 0.8, 0.9, 1.0], [0.002, 0.011, 0.020, 0.025, 0.018, 0.001]))
        lash.append((x, edge - 0.004, edge + thick))
    objs = ribbon("lash", lash, mats["lash"], 0.0018)
    # 目尻のはね毛
    for side in (1, -1):
        verts, faces = [], []
        for dx, dt, lx, lt in ((0.000, -0.002, 0.026, 0.004), (-0.022, 0.012, 0.014, 0.018)):
            bx = hi + dx
            bt = float(np.interp(bx, upper[:, 0], upper[:, 1])) + 0.012 + dt * 0.3
            a = len(verts)
            verts += [head_point(side * (bx - 0.020), bt + 0.004, 0.0022), head_point(side * (bx + 0.006), bt - 0.008, 0.0022),
                      head_point(side * (bx + lx), bt + lt - 0.004, 0.0026)]
            faces.append((a, a + 1, a + 2))
        objs.append(new_obj(f"flick_{side}", verts, faces, mats["lash"]))
    lower = rim[rim[:, 1] < et]
    lower = lower[np.argsort(lower[:, 0])]
    low = []
    for x in np.linspace(ecx - 0.2 * ew, ecx + 0.92 * ew, 16):
        edge = float(np.interp(x, lower[:, 0], lower[:, 1]))
        s = (x - ecx + 0.2 * ew) / (1.12 * ew)
        thick = 0.0065 * math.sin(math.pi * min(max(s, 0.03), 0.97)) ** 0.6
        low.append((x, edge - thick, edge + 0.001))
    objs += ribbon("lowlash", low, mats["lowlash"], 0.0012)
    brow_x = M["brow_cx"] + np.linspace(-1, 1, len(M["brow_top"])) * M["brow_halfw"]
    brow = []
    for x, b, t in zip(brow_x, M["brow_bot"], M["brow_top"]):
        mid, half = (b + t) / 2, max((t - b) / 2 * 0.8, 0.0012)
        brow.append((x, mid - half, mid + half))
    objs += ribbon("brow", brow, mats["brow"], 0.0015)
    for ob in objs:
        if ob.name.startswith(("lash", "flick", "lowlash")):
            ob.shape_key_add(name="Basis")
            for name, sides in (("Blink", (1, -1)), ("Blink_L", (1,)), ("Blink_R", (-1,))):
                key = ob.shape_key_add(name=name, from_mix=False)
                key.value = 0.0
                for i, v in enumerate(ob.data.vertices):
                    upper = not ob.name.startswith("lowlash")
                    key.data[i].co = v.co + blink_offset(v.co, sides, lash=upper) + Vector((0, -0.0015, 0))
    return objs


def ears(mats):
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    out = []
    for side in (1, -1):
        rings = []
        t0 = 0.34
        w = float(head_section(t0)[0])
        for d, sc in ((-0.035, 0.75), (0.0, 1.0), (0.028, 0.95), (0.045, 0.6)):
            ring = []
            for i in range(20):
                a = 2 * math.pi * i / 20
                rt, rf = 0.105 * sc, 0.060 * sc * (1 + 0.35 * math.sin(a))
                f = -0.03 + rf * math.cos(a) + 0.02 * math.sin(a) - d * 0.5
                flare = 0.030 * sc * (0.5 - 0.5 * math.cos(a))
                ring.append(W(side * (w - 0.020 + d * 0.7 + flare) * hh, f0 + f * hh, chin_u() + (t0 + rt * math.sin(a)) * hh))
            rings.append(ring)
        v, f = loft(rings)
        ob = new_obj(f"ear_{side}", v, f, mats["skin"])
        recalc(ob)
        out.append(ob)
    return out


# ---------------------------------------------------------------- 体
def build_body(mats):
    H, g = P.H(), P.girth
    ta = META["TORSO_A"]
    us = np.array(M["torso_u"])
    rad = np.array(M["torso_rad"])
    fc = np.array(M["torso_fc"])
    pieces = []
    top = (chin_u() + 0.16 * P.hh()) / H
    base_u = np.linspace(us[0], us[-1], 60)
    # 首は頭の大きさに合わせて縦に伸縮する
    shift = lambda u: np.interp(u, [0, 0.80, us[-1], 2], [0, 0.80, top, 2 + top - us[-1]])
    rings = []
    for u in base_u:
        r = [float(smooth_interp(u, us, rad[:, i])) for i in range(len(ta))]
        c = float(smooth_interp(u, us, fc))
        low = float(np.interp(u, [us[0], us[0] + 0.012, us[0] + 0.035], [0.86, 0.96, 1.0]))
        half = [(r[i] * math.sin(math.radians(a)) * g * low, r[i] * math.cos(math.radians(a)) * g * low) for i, a in enumerate(ta)]
        ring = half + [(-x, f) for x, f in half[-2:0:-1]]
        rings.append([W(x * H, (c + f) * H, float(shift(u)) * H) for x, f in ring])
    # 股の下を丸く閉じる
    low = rings[0]
    cy = sum(v[1] for v in low) / len(low)
    for dz, k in ((0.008, 0.78), (0.015, 0.45)):
        rings.insert(0, [(x * k, cy + (y - cy) * k, z - dz * H) for x, y, z in low])
    pieces.append(loft(rings))
    for side in (1, -1):  # 首から肩への斜面
        pieces.append(tube([W(side * x * H, f * H, u * H) for x, f, u in
                            ((0.012, 0.0, 0.822), (0.042, -0.001, 0.808), (0.068, 0.0, 0.801))],
                           [0.015 * H * g, 0.0175 * H * g, 0.019 * H * g]))

    la = META["LIMB_A"]
    dirs = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in la]
    for side in (1, -1):
        cen, lr = np.array(M["leg_cen"]), np.array(M["leg_rad"])
        cen[:, 0] *= np.interp(np.arange(len(cen)), [0, 9, len(cen) - 1], [g, 1 + (g - 1) * 0.5, 1.0])
        rings = []
        for dz, dx, sc in ((0.065, -0.006, 0.62), (0.038, -0.001, 0.88)):
            c = cen[0]
            rings.append([W(side * (c[0] + dx + lr[0][k] * d[0] * sc * g) * H, (c[1] + lr[0][k] * d[1] * sc * 0.9 * g) * H,
                            (c[2] + dz) * H) for k, d in enumerate(dirs)])
        for i in range(len(cen) - 1):
            for q in np.linspace(0, 1, 4, endpoint=False):
                c = cen[i] * (1 - q) + cen[i + 1] * q
                r = lr[i] * (1 - q) + lr[i + 1] * q
                rings.append([W(side * (c[0] + r[k] * d[0] * g) * H, (c[1] + r[k] * d[1] * g) * H, c[2] * H)
                              for k, d in enumerate(dirs)])
        ankle = M["bone_leftFoot"]
        rings.append([W(side * (cen[-1][0] + lr[-1][k] * d[0] * g * 0.95) * H, (cen[-1][1] + lr[-1][k] * d[1] * g) * H,
                        ankle[2] * 0.62 * H) for k, d in enumerate(dirs)])
        pieces.append(loft(rings))

        # 足: かかと→つま先の断面
        fl, fw, back, cx = M["foot_len"], M["foot_width"], M["foot_back"], M["foot_cx"]
        rings = []
        for s, wk, hgt in ((0.0, 0.30, 0.030), (0.06, 0.55, 0.052), (0.2, 0.66, 0.072), (0.38, 0.68, 0.062),
                           (0.55, 0.82, 0.044), (0.7, 1.0, 0.030), (0.85, 0.90, 0.022), (0.95, 0.65, 0.017), (1.0, 0.30, 0.011)):
            f = back + fl * s
            toe = cx + 0.004 * s
            ring = []
            for i in range(14):
                a = 2 * math.pi * i / 14
                z = hgt / 2 + hgt / 2 * math.copysign(abs(math.sin(a)) ** 0.8, math.sin(a))
                ring.append(W(side * (toe + math.cos(a) * fw * wk / 2) * H, f * H, z * H))
            rings.append(ring)
        pieces.append(loft(rings))

        # 腕
        cen, ar = np.array(M["arm_cen"]), np.array(M["arm_rad"])
        ar[0] = ar[1] * 1.05  # 肩の断面は胴を含むので上腕の太さを使う
        rings = []
        first = cen[0].copy()
        first[0] -= 0.018
        rings.append([W(side * first[0] * H, (first[1] + ar[0][k] * d[0] * 0.68 * g) * H,
                        (first[2] - 0.008 + ar[0][k] * d[1] * 0.6 * g) * H) for k, d in enumerate(dirs)])
        for i in range(len(cen) - 1):
            for q in np.linspace(0, 1, 4, endpoint=False):
                c = cen[i] * (1 - q) + cen[i + 1] * q
                r = ar[i] * (1 - q) + ar[i + 1] * q
                rings.append([W(side * c[0] * H, (c[1] + r[k] * d[0] * g) * H, (c[2] + r[k] * d[1] * g) * H)
                              for k, d in enumerate(dirs)])
        pieces.append(loft(rings))
        pieces += hand(side)

    verts, faces = [], []
    for v, f in pieces:
        n = len(verts)
        verts += v
        faces += [tuple(i + n for i in face) for face in f]
    ob = new_obj("body", verts, faces, mats["bodyskin"])
    recalc(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    ob.data.remesh_voxel_size = 0.0022 * H / 1.6
    bpy.ops.object.voxel_remesh()
    sm = ob.modifiers.new("smooth", "LAPLACIANSMOOTH")
    sm.iterations, sm.lambda_factor, sm.use_volume_preserve = 2, 0.35, True
    bpy.ops.object.modifier_apply(modifier=sm.name)
    dec = ob.modifiers.new("dec", "DECIMATE")
    dec.ratio = min(1.0, 36000 / max(1, len(ob.data.polygons)))
    bpy.ops.object.modifier_apply(modifier=dec.name)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.select_set(False)
    paint(ob)
    return ob


def paint(ob):
    """肌の塗り層: あご下の影 (色は線形)"""
    layer = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
    hh = P.hh()
    for i, v in enumerate(ob.data.vertices):
        t = (v.co.z - chin_u()) / hh
        front = min(max((-v.co.y + 0.01) / 0.03, 0.0), 1.0)
        near = max(0.0, 1.0 - (v.co.x / (0.3 * hh)) ** 2)
        k = min(max((t + 0.20) / 0.17, 0.0), 1.0) * front * near
        layer.data[i].color = (1 - 0.10 * k, 1 - 0.26 * k, 1 - 0.27 * k, 1.0)


def tube(points, radii, n=12):
    """折れ線に沿う丸い管 (両端は丸める)"""
    pts = [Vector(p) for p in points]
    rings = []
    d0, d1 = (pts[1] - pts[0]).normalized(), (pts[-1] - pts[-2]).normalized()
    path = [(pts[0] - d0 * radii[0] * 0.6, radii[0] * 0.6, d0)]
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        path.append((p, radii[i], d))
    path += [(pts[-1] + d1 * radii[-1] * 0.6, radii[-1] * 0.75, d1), (pts[-1] + d1 * radii[-1], radii[-1] * 0.3, d1)]
    for p, r, d in path:
        a = d.orthogonal().normalized()
        up = Vector((0, 0, 1))
        a = (up - d * up.dot(d)).normalized()
        b = d.cross(a)
        rings.append([tuple(p + (a * math.cos(2 * math.pi * k / n) + b * math.sin(2 * math.pi * k / n)) * r)
                      for k in range(n)])
    return loft(rings)


def hand(side):
    H, g = P.H(), P.girth
    wr = M["bone_leftHand"]
    out = []

    def pt(x, f, u):
        return W(side * x * H, f * H, u * H)

    roots = []
    for name, r in (("Index", 0.0047), ("Middle", 0.0049), ("Ring", 0.0046), ("Little", 0.0040)):
        a, b = M[f"bone_left{name}Proximal"], M[f"bone_left{name}Distal"]
        mid = [(a[i] + b[i]) / 2 for i in range(3)]
        tip = [b[i] + (b[i] - a[i]) * 0.55 for i in range(3)]
        out.append(tube([pt(*a), pt(*mid), pt(*b), pt(*tip)], [r * H * g, r * 0.92 * H * g, r * 0.84 * H * g, r * 0.7 * H * g]))
        roots.append(a)
    a, b = M["bone_leftThumbProximal"], M["bone_leftThumbDistal"]
    tip = [b[i] + (b[i] - a[i]) * 0.5 for i in range(3)]
    out.append(tube([pt(*a), pt(*b), pt(*tip)], [0.0070 * H * g, 0.0052 * H * g, 0.0042 * H * g]))
    # 掌
    for root in roots:
        start = [wr[0] - 0.004, wr[1] + (root[1] - wr[1]) * 0.45, wr[2]]
        out.append(tube([pt(*start), pt(*root)], [0.0085 * H * g, 0.0055 * H * g]))
    return out


# ---------------------------------------------------------------- 髪
def hair_texture(res=512):
    rng = np.random.default_rng(3)
    X, V = grid_xy(res, (0, 1), (0, 1))  # V=0 毛先, 1 根元
    img = np.ones((res, res, 4))
    img[..., :3] = HAIR
    blend(img, np.clip((V - 0.75) / 0.25, 0, 1), HAIR * 0.72, 0.8)
    blend(img, np.clip((0.35 - V) / 0.35, 0, 1), np.clip(HAIR * 1.35, 0, 1), 0.7)
    for n, col, amp in ((26, HAIR * 0.6, 0.45), (40, np.clip(HAIR * 1.5, 0, 1), 0.3)):
        for _ in range(n):
            x, v0, v1, w = rng.random(), rng.random() * 0.6, 0.4 + rng.random() * 0.6, 0.003 + rng.random() * 0.008
            m = np.clip(1 - np.abs(X - x) / w, 0, 1) * np.clip((V - v0) * 6, 0, 1) * np.clip((v1 - V) * 6, 0, 1)
            blend(img, m, col, amp)
    zig = 0.006 * np.sin(X * 37) + 0.005 * np.sin(X * 91 + 2)
    ring = np.clip(1 - np.abs(V - 0.70 - zig) / 0.04, 0, 1) * np.clip(np.sin(math.pi * X) * 1.6, 0, 1)
    blend(img, ring, np.clip(HAIR * 1.4 + 0.18, 0, 1), 0.45)
    return image("tex_hair", img)


HAIR_TOP, HAIR_MID = 1.085, 0.60


def hair_shell(theta, t, grow=1.085):
    """髪の外形: 上は楕円のドーム、下は垂直に垂れる (頭の高さ比の x, f)"""
    s, c = math.sin(theta), math.cos(theta)
    w, fr, back = head_section(HAIR_MID)
    rx, r_f, r_b = w * grow, fr[0] * grow, max(back[-1], 0.44) * grow
    if t > HAIR_MID:
        k = math.sqrt(max(0.0, 1 - ((t - HAIR_MID) / (HAIR_TOP + (grow - 1.085) * 0.5 - HAIR_MID)) ** 2))
        k = k ** 0.9
    else:
        k = 1.0
        if t < 0.3:
            k = 1 - 0.12 * min((0.3 - t) / 0.4, 1.0) * max(c, 0)
    x = rx * math.copysign(abs(s) ** 0.95, s)
    f = (r_f if c > 0 else r_b) * math.copysign(abs(c) ** 0.95, c)
    return x * k, f * k


def strand(theta, t_end, width, layer, curl, mat, name, sway=0.0, taper=1.0):
    """つむじから毛先まで、5列の反った帯を1本作る"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    rows, cols = 18, 5
    grow = 1.085 + layer
    t_top = HAIR_TOP + (grow - 1.085) * 0.5 - 0.004
    centre = []
    for i in range(rows):
        s = i / (rows - 1)
        a = s ** 1.35  # 頭頂側を細かく
        t = t_top + (t_end - t_top) * a
        x, f = hair_shell(theta + sway * s * s, t, grow)
        if t < 0.3:  # 毛先は内巻き
            k = min((0.3 - t) / 0.5, 1.0)
            x, f = x * (1 + curl * k), f * (1 + curl * k)
        centre.append(Vector((x, f, t)))
    verts, uvs, faces = [], [], []
    for i, p in enumerate(centre):
        s = i / (rows - 1)
        d = (centre[min(i + 1, rows - 1)] - centre[max(i - 1, 0)]).normalized()
        out = Vector((p.x, p.y, max(0.0, p.z - HAIR_MID) * 0.7)).normalized()
        across = d.cross(out).normalized()
        wd = width * min(1.0, 0.25 + s * 2.5) * max(0.0, 1 - max(0.0, s - 0.45 * taper) / (1 - 0.45 * taper)) ** 0.75
        for k in range(cols):
            u = k / (cols - 1) * 2 - 1
            q = p + across * (u * wd / 2) + out * ((1 - u * u) * wd * 0.18 - abs(u) * 0.004)
            verts.append(W(q.x * hh, f0 + q.y * hh, chin_u() + q.z * hh))
            v = 1 - (t_top - p.z) / (t_top - min(t_end, 0.2))
            uvs.append((k / (cols - 1), min(max(v, 0.0), 1.0)))
    for i in range(rows - 1):
        for k in range(cols - 1):
            a = i * cols + k
            faces.append((a, a + 1, a + cols + 1, a + cols))
    return new_obj(name, verts, faces, mat, uvs)


def build_hair(mats):
    rng = np.random.default_rng(11)
    mat = mats["hair"]
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    objs = []
    # 裏髪の殻: 頭皮を覆う
    ts = np.linspace(0.16, HAIR_TOP - 0.012, 30)
    n = 48
    rings, uvs, faces = [], [], []
    for j, tt in enumerate(ts):
        for i in range(n + 1):
            # 生え際より下は顔を開ける
            lim = float(np.interp(tt, [0.1, 0.7, 0.82, 0.9, 1.1], [86, 66, 35, 0, 0]))
            th = math.radians(lim + (360 - 2 * lim) * i / n)
            x, f = hair_shell(th, tt, 1.045)
            rings.append(W(x * hh, f0 + f * hh, chin_u() + tt * hh))
            uvs.append((i / n * 4 % 1.0, j / (len(ts) - 1)))
    for j in range(len(ts) - 1):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    top = len(rings)
    rings.append(W(0, f0, chin_u() + (HAIR_TOP - 0.008) * hh))
    uvs.append((0.5, 0.97))
    a = (len(ts) - 1) * (n + 1)
    faces += [(a + i, a + i + 1, top) for i in range(n)]
    objs.append(new_obj("hair_shell", rings, faces, mats["hairback"], uvs))

    # 後ろと横の房 (内側の層, 外側の層)
    for layer, count, width, t_end, spread in ((0.0, 19, 0.22, -0.85, 118), (0.03, 17, 0.17, -0.65, 112)):
        for i in range(count):
            th = math.radians(180 + (i / (count - 1) * 2 - 1) * spread + rng.uniform(-3, 3))
            objs.append(strand(th, t_end + rng.uniform(-0.05, 0.05), width, layer + rng.uniform(0, 0.012),
                               -0.10, mat, f"hair_back{len(objs)}", rng.uniform(-0.06, 0.06)))
    # 顔の横の房
    for side in (1, -1):
        for th, t_end, width, layer in ((66, -0.45, 0.12, 0.05), (56, 0.05, 0.08, 0.07), (82, -0.70, 0.15, 0.035), (98, -0.75, 0.17, 0.025)):
            objs.append(strand(side * math.radians(th), t_end, width, layer, -0.08, mat, f"hair_side{len(objs)}", side * 0.04))
    # 前髪
    for th, t_end, width, sway in ((-46, 0.30, 0.14, -0.10), (-35, 0.40, 0.15, -0.06), (-25, 0.45, 0.16, 0.0),
                                   (-15, 0.43, 0.15, 0.05), (-5, 0.46, 0.14, -0.02), (4, 0.39, 0.11, -0.04),
                                   (12, 0.45, 0.14, 0.02), (22, 0.43, 0.16, -0.02), (32, 0.42, 0.15, 0.06),
                                   (44, 0.32, 0.14, 0.10)):
        objs.append(strand(math.radians(th), t_end, width, 0.04 + rng.uniform(0, 0.02), 0.0, mat,
                           f"hair_bang{len(objs)}", sway, taper=1.3))
    # つむじから放射状の上の房
    for i in range(20):
        th = 2 * math.pi * i / 20 + 0.1
        if abs(math.atan2(math.sin(th), math.cos(th))) < 1.0:
            continue
        objs.append(strand(th, 0.45 + rng.uniform(-0.08, 0.08), 0.2, 0.05, 0.0, mat, f"hair_top{i}",
                           rng.uniform(-0.12, 0.12)))
    return objs


# ---------------------------------------------------------------- 骨
def build_rig(body, head_parts):
    H = P.H()
    arm = bpy.data.armatures.new("Armature")
    rig = bpy.data.objects.new("Armature", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def pos(name, side=1):
        p = M["bone_" + name]
        return Vector(W(side * p[0] * H, p[1] * H, p[2] * H))

    def add(name, head, tail, parent=None):
        b = arm.edit_bones.new(name)
        b.head, b.tail = head, tail
        if parent:
            b.parent = arm.edit_bones[parent]

    chain = ["hips", "spine", "chest", "upperChest", "neck", "head"]
    for i, n in enumerate(chain):
        tail = pos(chain[i + 1]) if i + 1 < len(chain) else Vector((0, pos("head").y, H))
        head = pos(n)
        head.x = tail.x = 0
        add(n, head, tail, chain[i - 1] if i else None)
    for side, S in ((1, "left"), (-1, "right")):
        for names, root in ((["Shoulder", "UpperArm", "LowerArm", "Hand"], "upperChest"),
                            (["UpperLeg", "LowerLeg", "Foot", "Toes"], "hips")):
            par = root
            for i, n in enumerate(names):
                head = pos("left" + n, side)
                if i + 1 < len(names):
                    tail = pos("left" + names[i + 1], side)
                else:
                    tail = head + (Vector((side * 0.04 * H, 0, 0)) if n == "Hand" else Vector((0, -0.03 * H, 0)))
                add(S + n, head, tail, par)
                par = S + n
        for f in ("Thumb", "Index", "Middle", "Ring", "Little"):
            a, b = pos(f"left{f}Proximal", side), pos(f"left{f}Distal", side)
            add(f"{S}{f}Proximal", a, (a + b) / 2, S + "Hand")
            add(f"{S}{f}Intermediate", (a + b) / 2, b, f"{S}{f}Proximal")
            add(f"{S}{f}Distal", b, b + (b - a) * 0.5, f"{S}{f}Intermediate")
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bpy.context.view_layer.update()
    for ob in head_parts:
        mw = ob.matrix_world.copy()
        ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", "head"
        ob.matrix_world = mw
    rig.hide_render = True
    return rig


def build():
    hair_img = hair_texture()
    mats = {
        "skin": toon("skin", SKIN, SKIN_SHADE, -0.15),
        "bodyskin": toon("bodyskin", SKIN, SKIN_SHADE, -0.15, attr="paint"),
        "face": toon("face", shade=(0.98, 0.87, 0.89), shift=-0.55, img=face_texture()),
        "white": toon("eyewhite", shift=-1.0, img=eye_white_texture()),
        "iris": toon("iris", shift=-1.0, img=iris_texture(), alpha=True),
        "hilite": toon("hilite", shift=-1.0, img=hilite_texture(), alpha=True),
        "lash": toon("lash", (0.27, 0.12, 0.11), shift=-1.0),
        "lowlash": toon("lowlash", (0.50, 0.27, 0.24), shift=-1.0),
        "brow": toon("brow", tuple(HAIR * 0.85), shift=-1.0),
        "hair": toon("hair", shade=(0.72, 0.60, 0.68), shift=0.1, img=hair_img),
        "hairback": toon("hairback", shade=(0.72, 0.60, 0.68), shift=0.2, img=hair_img),
    }
    body = build_body(mats)
    head = build_head(mats)
    parts = [head] + eye_parts(mats) + face_lines(mats) + ears(mats)
    hair = build_hair(mats)
    rig = build_rig(body, parts + hair)
    k = P.H() / 1.6
    outline(body, 0.0008 * k)
    outline(head, 0.0007 * k)
    for ob in parts:
        if ob.name.startswith("ear"):
            outline(ob, 0.0007 * k)
    outline(bpy.data.objects["hair_shell"], 0.0011 * k, (0.16, 0.08, 0.09))
    return body, head, parts, hair, rig


# ---------------------------------------------------------------- 確認用の描画
VIEWS = {  # 名前: (方位角°, 中心の高さ(身長比), 画面の縦(身長比), 解像度)
    "face_front": (0, 0.915, 0.215, (600, 600)),
    "face_34": (35, 0.915, 0.215, (600, 600)),
    "face_side": (90, 0.915, 0.215, (600, 600)),
    "body_front": (0, 0.5, 1.08, (600, 900)),
    "body_side": (90, 0.5, 1.08, (360, 900)),
    "body_back": (180, 0.5, 1.08, (600, 900)),
}


def render(out_dir, prefix, height, front_sign=-1, views=VIEWS, samples=12):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 96
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    world = sc.world or bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.33, 0.36, 0.40, 1)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for name, (az, zc, span, res) in views.items():
        a = math.radians(az)
        d = Vector((math.sin(a) * -front_sign, math.cos(a) * front_sign, 0))
        cam.location = Vector((0, 0, zc * height)) + d * 4
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cam_data.ortho_scale = span * height * (1 if res[1] >= res[0] else res[0] / res[1])
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = str(Path(out_dir) / f"{prefix}_{name}.png")
        bpy.ops.render.render(write_still=True)


def check(body):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    print(f"body: faces={len(body.data.polygons)} non_manifold_edges={bad}")
    assert bad == 0, "素体が閉じていない"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--height", type=float, default=round(M["height_m"], 3))
    ap.add_argument("--girth", type=float, default=1.0)
    ap.add_argument("--head", type=float, default=1.0)
    ap.add_argument("--blend")
    ap.add_argument("--render")
    ap.add_argument("--views", help="描画する視点名 (カンマ区切り)")
    ap.add_argument("--prefix", default="gen")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    P.height, P.girth, P.head = a.height, max(a.girth, 0.3), max(a.head, 0.3)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body, *_ = build()
    check(body)
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(a.blend).resolve()))
    if a.render:
        views = {k: VIEWS[k] for k in a.views.split(",")} if a.views else VIEWS
        render(a.render, a.prefix, P.height, views=views)


if __name__ == "__main__":
    main()
