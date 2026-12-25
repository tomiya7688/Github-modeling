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
    # 部位ごとの太さ・大きさの倍率
    PARTS = ("shoulder", "under", "top", "waist", "pelvis", "hip", "thigh_top", "thigh_knee", "shin", "foot")
    shoulder = under = top = waist = pelvis = hip = thigh_top = thigh_knee = shin = foot = 1.0

    @classmethod
    def H(cls):
        return cls.height

    @classmethod
    def hh(cls):
        return M["head_h"] * cls.height * cls.head


def chin_u():
    return P.H() - P.hh()


TORSO_U = [0.49, 0.52, 0.555, 0.595, 0.635, 0.672, 0.712, 0.743, 0.775, 0.805, 0.83]


def torso_scale(u):
    """高さ u (身長比) での胴の倍率 (横, 前, 後)"""
    def at(vals):
        return float(np.interp(u, TORSO_U, vals))

    def w(centre):
        return [max(0.0, 1 - abs(i - centre) / 1.0) for i in range(len(TORSO_U))]

    pelvis = at([0, .5, 1, 1, .4, 0, 0, 0, 0, 0, 0]) * (P.pelvis - 1)
    hip = at([0, .35, .75, .85, .35, 0, 0, 0, 0, 0, 0]) * (P.hip - 1)
    waist = at(w(5)) * (P.waist - 1)
    under = at(w(6)) * (P.under - 1)
    top = at(w(7)) * (P.top - 1)
    sh = at([0, 0, 0, 0, 0, 0, 0, 0, .6, 1, .2]) * (P.shoulder - 1)
    thigh = at([.6, .55, .3, .05, 0, 0, 0, 0, 0, 0, 0]) * (P.thigh_top - 1)
    side = 1 + thigh + pelvis + hip * 0.35 + waist + under + top * 0.35 + sh
    front = 1 + pelvis * 0.3 + waist + under + top * 1.6
    back = 1 + pelvis * 0.3 + hip * 1.6 + waist + under + top * 0.1
    return side, front, back


def shoulder_dx():
    """肩幅の調整で腕全体が左右に動く量 (身長比)"""
    return (P.shoulder - 1) * M["bone_leftUpperArm"][0]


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


def outline(ob, width, color=(0.42, 0.22, 0.2), skip=None):
    """反転ハル。裏面は透明にする。skip(co) が真の頂点には線を出さない"""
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
    slots = ob.data.materials
    if skip:  # 線を出さない面は、反転ハル側が透明の材質になる欄へ割り当てる
        clear = bpy.data.materials.new("outline")
        clear.use_nodes = True
        ct = clear.node_tree
        ct.nodes.clear()
        cout, ctr = ct.nodes.new("ShaderNodeOutputMaterial"), ct.nodes.new("ShaderNodeBsdfTransparent")
        ct.links.new(ctr.outputs[0], cout.inputs["Surface"])
        slots.append(slots[0])
        slots.append(mat)
        slots.append(clear)
        for poly in ob.data.polygons:
            if all(skip(ob.data.vertices[i].co) for i in poly.vertices):
                poly.material_index = 1
    else:
        slots.append(mat)
    mod = ob.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = width
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = 2 if skip else len(slots) - 1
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
    if t < 0.06:  # あご先は小さく丸める
        w = min(w, 0.46 * math.sqrt(max(t, 0.0) + 0.0001))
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


def under_floor(f):
    """頭の下面の高さ (t)。あご先は 0、首の付け根へ少し上がり、後頭部はうなじの高さで終わる"""
    return float(np.interp(f, [-0.45, -0.3, -0.18, -0.05, 0.13, 0.19, 0.25, 0.31], [0.17, 0.12, 0.075, 0.055, 0.045, 0.028, 0.012, 0.0]))


def lifted(t, f):
    return t + under_floor(f) * max(0.0, 1 - t / 0.3)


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


UNDER_UV = (0.985, 0.02)


def face_texture(res=1024):
    X, T = grid_xy(res, (-TEX_W / 2, TEX_W / 2), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = SKIN
    blend(img, soft_ellipse(X, T, 0, 0.34, 0.30, 0.34, 1.6), (1.0, 0.915, 0.86), 0.75)
    ecx, et = M["eye_cx"], M["eye_t"]
    mt = M["mouth_t"]
    mw = 0.060
    for s in (-1, 1):
        blend(img, soft_ellipse(X, T, s * 0.205, 0.27, 0.10, 0.055, 1.6) * np.clip((0.30 - np.abs(X)) / 0.07, 0, 1),
              (0.98, 0.66, 0.62), 0.28)
        blend(img, soft_ellipse(X, T, s * ecx, et + 0.045, 0.095, 0.05, 1.4), (0.96, 0.72, 0.68), 0.25)
        u2 = (X - s * ecx) / 0.085
        blend(img, np.clip(1 - np.abs(T - (et + 0.070 - 0.020 * u2 * u2)) / 0.028, 0, 1) * np.clip(1.3 - np.abs(u2), 0, 1),
              (0.90, 0.62, 0.58), 0.25)
        # 二重の線
        u = (X - s * ecx) * s / 0.075
        line = np.clip(1 - np.abs(T - (et + 0.096 - 0.022 * u * u)) / 0.0035, 0, 1) * (np.abs(u - 0.1) < 0.75)
        blend(img, line, (0.70, 0.40, 0.34), 0.7)
    # 鼻: 小さな影の線
    blend(img, soft_ellipse(X, T, 0.008, NOSE_T - 0.016, 0.004, 0.015, 0.9), (0.80, 0.50, 0.43), 0.6)
    # 口
    u = X / mw
    curve = mt + 0.006 * u * u - 0.003
    line = np.clip(1.6 - np.abs(T - curve) / 0.0028, 0, 1) * np.clip((1 - np.abs(u)) * 4, 0, 1)
    blend(img, soft_ellipse(X, T, 0, mt - 0.017, 0.038, 0.015, 1.5), (0.95, 0.62, 0.60), 0.4)
    blend(img, line, (0.62, 0.27, 0.25), 0.95)
    blend(img, soft_ellipse(X, T, 0, mt - 0.012, 0.012, 0.005, 1.0), (1.0, 0.93, 0.9), 0.55)
    blend(img, np.clip((0.04 - T) / 0.05, 0, 1), (0.93, 0.72, 0.66), 0.35)
    img[(X > 0.40) & (T < 0.06), :3] = SKIN * (0.975, 0.89, 0.885)  # あご裏の影色 (UNDER_UV)
    return image("tex_face", img)


def eye_white_texture(res=256):
    X, T = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = (0.97, 0.955, 0.955)
    arch = 0.42 - 0.35 * X * X  # 上まぶたに沿う影
    blend(img, np.clip((T - arch + 0.42) / 0.5, 0, 1), (0.72, 0.62, 0.70), 0.85)
    blend(img, np.clip((T - arch - 0.02) / 0.3, 0, 1), (0.52, 0.40, 0.50), 0.8)
    blend(img, np.clip((np.abs(X) - 0.6) / 0.4, 0, 1), (0.93, 0.80, 0.80), 0.5)
    return image("tex_eyewhite", img)


def iris_texture(res=768):
    """層: 地の縦グラデ → 放射の筋 → 内側の明るい輪 → 瞳孔 → 下の三日月 → 上まぶたの影 → 外周"""
    rng = np.random.default_rng(5)
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    R = np.sqrt(X * X + Y * Y)
    ang = np.arctan2(Y, X)
    img = np.zeros((res, res, 4))
    k = np.clip((0.6 - Y) / 1.5, 0, 1)[..., None]
    img[..., :3] = IRIS * 0.35 * (1 - k) + np.clip(IRIS * 1.6, 0, 1) * k
    light = np.clip(IRIS * 1.7 + 0.25, 0, 1)
    warm = np.clip(IRIS * 0.9 + (0.30, 0.22, 0.02), 0, 1)
    for n, colour, r0, r1, amp in ((70, IRIS * 0.35, 0.36, 0.92, 0.55), (55, light, 0.34, 0.75, 0.45), (26, warm, 0.30, 0.55, 0.5)):
        for _ in range(n):
            a0, width = rng.uniform(-math.pi, math.pi), rng.uniform(0.012, 0.04)
            a, b = r0 + rng.uniform(0, 0.12), r1 - rng.uniform(0, 0.2)
            d = np.abs(np.angle(np.exp(1j * (ang - a0))))
            m = np.clip(1 - d / width, 0, 1) * np.clip((R - a) * 12, 0, 1) * np.clip((b - R) * 12, 0, 1)
            blend(img, m, colour, amp)
    ragged = 0.47 + 0.035 * np.sin(ang * 17) + 0.02 * np.sin(ang * 29 + 2)
    blend(img, np.clip(1 - np.abs(R - ragged) / 0.07, 0, 1), light, 0.45)
    blend(img, soft_ellipse(X, Y, 0, 0.03, 0.30, 0.37, 0.18), IRIS * 0.10, 1.0)
    outer = soft_ellipse(X, Y, 0, -0.50, 0.70, 0.40, 0.45) * (1 - soft_ellipse(X, Y, 0, -0.24, 0.60, 0.33, 0.4))
    blend(img, outer, light, 0.9)
    blend(img, soft_ellipse(X, Y, 0, -0.68, 0.38, 0.11, 0.9), (0.90, 1.0, 0.95), 0.75)
    lid = np.clip((Y - (0.34 - 0.3 * X * X)) / 0.34, 0, 1)
    blend(img, lid, IRIS * 0.10, 0.92)
    blend(img, soft_ellipse(X, Y, 0, 0.36, 0.55, 0.10, 1.2), IRIS * 0.9, 0.35)
    blend(img, np.clip((R - 0.80) / 0.10, 0, 1), IRIS * 0.13, 0.95)
    blend(img, np.clip(1 - np.abs(R - 0.79) / 0.035, 0, 1) * (Y < 0.1), IRIS * 1.1, 0.4)
    img[..., 3] = np.clip((1.0 - R) / 0.015, 0, 1)
    return image("tex_iris", img)


def hilite_texture(res=256):
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    a = soft_ellipse(X, Y, 0.34, 0.34, 0.20, 0.16, 0.3)
    b = soft_ellipse(X, Y, -0.36, -0.40, 0.09, 0.07, 0.4) * 0.85
    c = soft_ellipse(X, Y, 0.52, 0.10, 0.07, 0.06, 0.5) * 0.9
    d = soft_ellipse(X, Y, -0.18, -0.55, 0.035, 0.03, 0.6) * 0.8
    img[..., 3] = np.maximum.reduce([a, b, c, d])
    return image("tex_hilite", img)


# ---------------------------------------------------------------- 頭
def jaw_profile():
    """正面の輪郭 (高さ t, 半幅)。折れは口の高さとあご先の 2 回で、間の区間は外へ軽くふくらむ"""
    t = np.linspace(0.0, 0.37, 371)
    w = np.interp(t, [0.0, 0.010, 0.135, 0.37], [0.006, 0.036, 0.272, 0.338])
    for lo, hi, bulge in ((0.010, 0.135, 0.014), (0.135, 0.37, 0.016)):
        u = np.clip((t - lo) / (hi - lo), 0, 1)
        w += bulge * 4 * u * (1 - u)
    # 角は少しだけ丸める (両端はそのまま)
    soft = np.convolve(np.pad(w, 9, mode="reflect", reflect_type="odd"), np.ones(19) / 19, mode="valid")
    return t, soft


JAW_T, JAW_W = jaw_profile()


def shape_jaw(bm, hh):
    """下半分の外側を横に寄せ、正面の投影が JAW の折れ線になるようにする"""
    def rel(v):
        return v.co.x / hh, (v.co.z - chin_u()) / hh

    # 今の輪郭の半幅は、辺と水平面の交点から取る (頂点の区間最大だと段になる)
    e = np.array([[*rel(a), *rel(b)] for a, b in (ed.verts for ed in bm.edges)])
    x0, t0, x1, t1 = e.T
    zs = np.arange(0.0, 0.4601, 0.0025)
    now = []
    for z in zs:
        m = (t0 - z) * (t1 - z) <= 0
        q = np.clip((z - t0[m]) / np.where(t1[m] == t0[m], 1, t1[m] - t0[m]), 0, 1)
        now.append(np.abs(x0[m] + (x1[m] - x0[m]) * q).max(initial=0.012))
    top = float(np.interp(0.45, zs, now))
    want = np.interp(zs, np.append(JAW_T, 0.45), np.append(JAW_W, top))
    for v in bm.verts:
        x, t = rel(v)
        if not -0.01 < t < 0.45:
            continue
        w = float(np.interp(t, zs, now))
        k = min(max((abs(x) / w - 0.20) / 0.75, 0.0), 1.0)
        v.co.x *= 1 + (float(np.interp(t, zs, want)) / w - 1) * k * k * (3 - 2 * k)
    # 頬の肉: 斜めから見て前にも張るように、口の少し上の外寄りを前へ出す
    for v in bm.verts:
        x, t = rel(v)
        if -v.co.y > M["head_axis_f"] * P.H() + 0.1 * hh:
            v.co.y -= 0.018 * hh * math.exp(-((abs(x) - 0.19) / 0.07) ** 2 - ((t - 0.20) / 0.085) ** 2)


def build_head(mats):
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    ts = np.unique(np.concatenate([
        [0.0008, 0.004, 0.009], np.linspace(0.017, 0.12, 11), np.linspace(0.12, 0.34, 34), np.linspace(0.34, 0.56, 24),
        np.linspace(0.56, 0.96, 30), [0.975, 0.988, 0.996]]))
    rings = [[W(x * hh, f0 + f * hh, chin_u() + lifted(t, f) * hh) for x, f in head_ring(t)] for t in ts]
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

    def punch(cx, ct, ea, eb, side, mid_co, rim_co, cut):
        """楕円の範囲を抜き、外周 → 中間の輪 → 開口の縁 と三角形で繋ぐ (角度0は side の向き)"""
        N = len(rim_co)

        def rho(v):
            x, t = xt(v)
            return math.hypot((x - cx) / ea, (t - ct) / eb)

        def front(v):
            return -v.co.y > f0 + 0.1 * hh

        dead = [v for v in bm.verts if front(v) and rho(v) < cut]
        bmesh.ops.delete(bm, geom=dead, context="VERTS")
        edges = [e for e in bm.edges if e.is_boundary and all(rho(v) < cut + 1.2 and front(v) for v in e.verts)]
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
            return math.atan2((t - ct) / eb, (x - cx) * side / ea) % (2 * math.pi)

        turns = sum(((ang(loop[(i + 1) % len(loop)]) - ang(loop[i]) + math.pi) % (2 * math.pi) - math.pi)
                    for i in range(len(loop)))
        if turns < 0:
            loop.reverse()
        k0 = min(range(len(loop)), key=lambda i: ang(loop[i]))
        loop = loop[k0:] + loop[:k0]
        mid = [bm.verts.new(c) for c in mid_co]
        rim = [bm.verts.new(c) for c in rim_co]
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

    N = 48
    for side in (1, -1):
        mid_pts, edge_pts = eye_outline(N, 1.2, side), eye_outline(N, 1.0, side)
        punch(side * M["eye_cx"], M["eye_t"], M["eye_w"] / 2, M["eye_h"] / 2, side,
              [head_point(p[0], p[1]) for p in mid_pts],
              [W(p[0] * hh, f0 + p[2] * hh, chin_u() + p[1] * hh) for p in edge_pts], 1.42)
    # 口: 閉じた細い切れ目 (開くのは表情キー)
    mid_co, rim_co = [], []
    for i in range(N):
        a = 2 * math.pi * i / N
        x = MOUTH_HW * math.cos(a)
        rim_co.append(head_point(x, mouth_curve(x) + 0.0007 * math.sin(a)))
        x2 = 0.068 * math.cos(a)
        mid_co.append(head_point(x2, M["mouth_t"] + 0.028 * math.sin(a)))
    punch(0.0, M["mouth_t"], 0.068, 0.028, 1, mid_co, rim_co, 1.3)

    under = [v for v in bm.verts
             if (v.co.z - chin_u()) / hh < 0.24 and not v.is_boundary
             and (-v.co.y < f0 + 0.27 * hh or (abs(v.co.x) > 0.09 * hh and v.co.z > chin_u() + 0.03 * hh))]
    for _ in range(18):
        bmesh.ops.smooth_vert(bm, verts=under, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    shape_jaw(bm, hh)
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
    for name in VOWELS:
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, v in enumerate(me.vertices):
            key.data[i].co = v.co + mouth_offset(v.co, name)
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


MOUTH_HW = 0.044
# 母音ごとの (半幅の倍率, 上へ開く量, 下へ開く量, 前へ出す量, 歯を下げる量)  長さは頭の高さ比
VOWELS = {
    "A": (0.92, 0.009, 0.040, 0.000, 0.004),
    "I": (1.18, 0.007, 0.011, 0.000, 0.012),
    "U": (0.48, 0.008, 0.012, 0.016, 0.000),
    "E": (1.04, 0.008, 0.023, 0.000, 0.008),
    "O": (0.62, 0.013, 0.031, 0.010, 0.000),
}


def mouth_curve(x):
    u = x / 0.060
    return M["mouth_t"] + 0.006 * u * u - 0.003


def mouth_offset(co, name):
    hh = P.hh()
    x, t = co.x / hh, (co.z - chin_u()) / hh
    if -co.y < M["head_axis_f"] * P.H() + 0.2 * hh or abs(x) > 0.14 or abs(t - M["mouth_t"]) > 0.11:
        return Vector((0, 0, 0))
    wk, up, down, fwd, _ = VOWELS[name]
    d = t - mouth_curve(max(-0.060, min(0.060, x)))
    u = min(abs(x) / MOUTH_HW, 1.0)
    shape = math.sqrt(max(0.0, 1 - u * u))
    near = max(0.0, 1 - max(0.0, abs(d) - 0.0015) / (0.05 if d > 0 else 0.085)) ** 1.5
    side = max(0.0, 1 - max(0.0, abs(x) - MOUTH_HW) / 0.06)
    dt = (up if d > 0 else -down) * shape * near * side
    dx = x * (wk - 1) * near * side
    return Vector((dx * hh, -fwd * hh * near * side * (0.4 + 0.6 * shape), dt * hh))


def mouth_parts(mats):
    """切れ目の奥の口腔、上の歯、舌。開いたときだけ見える"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    mt = M["mouth_t"]

    def patch(name, mat, xr, tr, depth, nx=16, nt=10):
        verts, faces = [], []
        for j in range(nt):
            q = j / (nt - 1)
            for i in range(nx):
                p = i / (nx - 1) * 2 - 1
                x = p * xr
                lo, hi = tr(p)
                t = lo + (hi - lo) * q
                verts.append(W(x * hh, f0 + (front_f(t, x) - depth(p, q)) * hh, chin_u() + t * hh))
        for j in range(nt - 1):
            for i in range(nx - 1):
                a = j * nx + i
                faces.append((a, a + 1, a + nx + 1, a + nx))
        return new_obj(name, verts, faces, mat)

    cave = patch("mouth_cavity", mats["mouth"], 0.085, lambda p: (mt - 0.065, mt + 0.028),
                 lambda p, q: 0.012 + 0.05 * (1 - p * p) * math.sin(math.pi * q))
    teeth = patch("teeth", mats["teeth"], 0.042,
                  lambda p: (mouth_curve(p * 0.042) + 0.004, mouth_curve(p * 0.042) + 0.018),
                  lambda p, q: 0.009 + 0.012 * p * p)
    tongue = patch("tongue", mats["tongue"], 0.040, lambda p: (mt - 0.052, mt - 0.052 + 0.024 * math.sqrt(max(0, 1 - p * p))),
                   lambda p, q: 0.040 - 0.022 * q)
    teeth.shape_key_add(name="Basis")
    for name, v in VOWELS.items():
        key = teeth.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, vert in enumerate(teeth.data.vertices):
            key.data[i].co = vert.co + Vector((0, 0, -v[4] * hh))
    return [cave, teeth, tongue]


def lid_curves(x, side):
    """開口の上縁と下縁の高さ t"""
    rim = eye_outline(96, 1.0, side)
    ct = M["eye_t"]
    out = []
    for sel in (rim[rim[:, 1] >= ct - 0.002], rim[rim[:, 1] <= ct + 0.002]):
        sel = sel[np.argsort(sel[:, 0])]
        out.append(float(np.interp(x, sel[:, 0], sel[:, 1])))
    return out


def blink_offset(co, sides, lash=False, flip=False):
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
            tn = closed + (t - top) * (-0.35 if flip else 0.4)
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
        icx, ict = side * M["iris_cx"], M["iris_t"]
        rx, rt = M["iris_vis_w"] / 2 * 1.02, M["iris_vis_h"] / 2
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


def jaw_line(head, mats):
    """あごの下縁 (正面で見える下の輪郭) に沿う線。反転ハルは下面の折り重なりで途切れるので別に引く"""
    hh, f0 = P.hh(), M["head_axis_f"] * P.H()
    co = [v.co for v in head.data.vertices]
    e = np.array([[*co[a], *co[b]] for a, b in (ed.vertices for ed in head.data.edges)])
    a, b = e[:, :3], e[:, 3:]
    front = (-a[:, 1] > f0) & (-b[:, 1] > f0)
    xs = np.linspace(-0.279, 0.279, 121)
    depth = []  # 下の縁の奥行き。頂点そのままだと前後に暴れるので、左右を合わせて強く均す
    for x in xs * hh:
        m = front & ((a[:, 0] - x) * (b[:, 0] - x) <= 0) & (a[:, 0] != b[:, 0])
        q = (x - a[m, 0]) / (b[m, 0] - a[m, 0])
        hit = a[m] + (b[m] - a[m]) * q[:, None]
        low = hit[hit[:, 2] < chin_u() + 0.3 * hh]
        depth.append(low[np.argmin(low[:, 2]), 1])
    depth = (np.array(depth) + np.array(depth)[::-1]) / 2
    depth = np.convolve(np.pad(depth, 7, mode="edge"), np.ones(15) / 15, mode="valid")
    r = 0.00042 * P.H() / 1.6
    # 高さは shape_jaw の折れ線そのもの。線が面に埋もれないよう半径ぶん下と前へ出す
    pts = np.stack([xs * hh, depth - 0.7 * r, chin_u() + np.interp(np.abs(xs), JAW_W, JAW_T) * hh - 0.5 * r], axis=1)
    radii = r * np.clip((1.04 - np.abs(np.linspace(-1, 1, len(pts)))) / 0.16, 0.2, 1.0)
    verts, faces = tube(pts, radii, 8)
    # 線より後ろのあご裏は首と同じ影の色にする (顔テクスチャの隅の影色へ UV を寄せる)
    uv = head.data.uv_layers.active.data
    for p in head.data.polygons:
        x, t = p.center.x / hh, (p.center.z - chin_u()) / hh
        if t < np.interp(abs(x), JAW_W, JAW_T) + 0.035 and abs(x) < 0.26 and p.normal.z < -0.25 and -p.center.y < -np.interp(x * hh, xs * hh, depth) - 0.004 * hh:
            for i in p.loop_indices:
                uv[i].uv = UNDER_UV
    ob = new_obj("jaw_line", verts, faces, mats["jawline"])
    recalc(ob)
    return ob


def face_lines(mats):
    ecx, et, ew, eh = M["eye_cx"], M["eye_t"], M["eye_w"] / 2, M["eye_h"] / 2
    rim = eye_outline(96)
    upper = rim[(rim[:, 1] >= et - 0.004)]
    upper = upper[np.argsort(upper[:, 0])]
    lo, hi = upper[0, 0], upper[-1, 0]
    line_x = M["line_cx"] + np.linspace(-1, 1, len(M["line_top"])) * M["line_halfw"]
    lash = []
    for x in np.linspace(lo - 0.014, hi + 0.040, 40):
        if x < lo:
            edge = float(upper[0, 1]) - (lo - x) * 0.3
        elif x <= hi:
            edge = float(np.interp(x, upper[:, 0], upper[:, 1]))
        else:  # 目尻の外は少し下がって消える
            edge = float(upper[-1, 1]) - 0.002 + (x - hi) * 0.5
        s = (x - lo) / (hi + 0.040 - lo)
        thick = float(np.interp(s, [-0.06, 0.12, 0.45, 0.75, 0.88, 1.0], [0.002, 0.016, 0.027, 0.031, 0.023, 0.002]))
        lash.append((x, edge - 0.001, edge + thick))
    objs = ribbon("lash", lash, mats["lash"], 0.0018)
    # 毛束: 上まぶたに沿う先細りの曲がった束 (目尻ほど長い)
    for side in (1, -1):
        verts, faces = [], []
        for s0, length, width, lean in ((0.45, 0.012, 0.012, 0.15), (0.68, 0.018, 0.018, 0.6), (0.86, 0.026, 0.022, 1.05),
                                        (1.0, 0.028, 0.020, 1.5)):
            bx = lo + (hi - lo) * s0
            edge = float(np.interp(bx, upper[:, 0], upper[:, 1]))
            s1 = (bx - lo) / (hi + 0.040 - lo)
            top = edge + float(np.interp(s1, [-0.06, 0.12, 0.45, 0.75, 0.88, 1.0], [0.002, 0.016, 0.027, 0.031, 0.023, 0.002]))
            dx, dt = math.sin(lean * 0.8), math.cos(lean * 0.8)
            a = len(verts)
            mx, mt_ = bx + dx * length * 0.55, top + dt * length * 0.55
            tx, tt = bx + dx * length * 1.25, top + dt * length * 0.72
            verts += [head_point(side * (bx - width / 2), top - 0.008, 0.0021), head_point(side * (bx + width / 2), top - 0.008, 0.0021),
                      head_point(side * (mx + width * 0.22), mt_ - 0.004, 0.0028), head_point(side * (mx - width * 0.18), mt_, 0.0028),
                      head_point(side * tx, tt, 0.0032)]
            faces += [(a, a + 1, a + 2, a + 3), (a + 3, a + 2, a + 4)]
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
        mid, half = (b + t) / 2, max((t - b) / 2 * 1.1, 0.0015)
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
                    key.data[i].co = v.co + blink_offset(v.co, sides, lash=upper,
                                                         flip=ob.name.startswith("flick")) + Vector((0, -0.0015, 0))
    return objs


def ears(mats):
    """耳: 中央から外周への同心の輪。くぼみ(耳甲介)、対耳輪の高まり、外へ巻く耳輪を持つ"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    out = []
    xmax, fmin, fmax, tmin, tmax = M["ear_box"]
    tc, half_t = (tmin + tmax) / 2, (tmax - tmin) / 2
    fc, half_f = (fmin + fmax) / 2, (fmax - fmin) / 2
    root = float(head_section(tc)[0]) - 0.035
    N = 40
    # (中心からの割合, 外への出, 内側の影の濃さ)
    profile = [(0.18, 0.000, 1.0), (0.36, -0.004, 0.9), (0.52, 0.016, 0.3), (0.66, 0.002, 0.75), (0.80, 0.006, 0.8),
               (0.90, 0.028, 0.0), (1.00, 0.018, 0.0), (0.97, -0.006, 0.0), (0.60, -0.035, 0.0)]
    for side in (1, -1):
        rings, shade = [], []
        for q, depth, dark in profile:
            ring = []
            for i in range(N):
                a = 2 * math.pi * i / N  # 0=前, 90°=上
                c, sn = math.cos(a), math.sin(a)
                wide = half_f * (1 + 0.15 * sn) * (1 - 0.25 * max(0.0, -sn) ** 2)
                back = max(0.0, -c)
                front = max(0.0, c)
                d = depth
                if q >= 0.9:  # 前の付け根側は耳輪を寝かせ、耳珠は少し立てる
                    d = depth * (1 - 0.75 * front ** 2)
                if 0.5 <= q <= 0.8:
                    d += 0.016 * front ** 6 * max(0.0, 1 - abs(sn + 0.15) * 1.8)
                # 後ろの縁が一番外へ開く
                flare = (xmax - root - 0.012) * q * (0.30 + 0.70 * min(1.0, back + 0.35 * max(0.0, sn))) * (0.68 + 0.32 * sn)
                f = fc + q * wide * c - 0.030 * q * sn
                t = tc + q * half_t * sn * (1.0 if sn > 0 else 0.92)
                ring.append(W(side * (root + d + flare) * hh, f0 + f * hh, chin_u() + t * hh))
                shade.append(dark)
            rings.append(ring)
        verts, faces = loft(rings, cap_start=True, cap_end=True)
        shade += [profile[0][2], 0.0]
        ob = new_obj(f"ear_{side}", verts, faces, mats["bodyskin"])
        recalc(ob)
        layer = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
        for i, k in enumerate(shade):
            layer.data[i].color = (1 - 0.14 * k, 1 - 0.38 * k, 1 - 0.40 * k, 1.0)
        out.append(ob)
    return out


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
        low = float(np.interp(u, [us[0], us[0] + 0.012, us[0] + 0.035], [0.90, 0.97, 1.0]))
        ks, kf, kb = torso_scale(u)
        half = []
        for i, a in enumerate(ta):
            sn, cs = math.sin(math.radians(a)), math.cos(math.radians(a))
            kd = kf if cs >= 0 else kb
            half.append((r[i] * sn * g * low * ks, r[i] * cs * g * low * (ks + (kd - ks) * abs(cs))))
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
                            ((0.012, 0.0, 0.822), (0.042 * P.shoulder, -0.001, 0.808),
                             (0.068 * P.shoulder, 0.0, 0.801))],
                           [0.015 * H * g, 0.0175 * H * g, 0.019 * H * g]))

    la = META["LIMB_A"]
    dirs = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in la]
    for side in (1, -1):
        cen, lr = np.array(M["leg_cen"]), np.array(M["leg_rad"])
        sv = np.array(META["LEG_S"])
        ks = np.interp(sv, [0.0, 0.3, 0.72, 0.94, 1.0, 1.15, 1.75, 1.96],
                       [P.thigh_top, P.thigh_top, P.thigh_knee, P.thigh_knee,
                        (P.thigh_knee + P.shin) / 2, P.shin, P.shin, (P.shin + 1) / 2])
        # 太くした分だけ中心を外へ逃がし、骨盤の幅にも追従させる
        cen[:, 0] *= np.interp(sv, [0, 1, 1.96], [g * P.pelvis, 1 + (g * P.pelvis - 1) * 0.5, 1.0])
        # 腰・尻を変えたら脚の付け根も合わせて、胴との段をなくす
        ks = ks * (1 + ((P.hip - 1) * 0.5 + (P.pelvis - 1) * 0.6) * np.interp(sv, [0.0, 0.15, 0.6], [1.0, 0.8, 0.0]))
        cen[:, 0] += np.maximum(0, ks - 1) * lr.mean(axis=1) * 0.3
        lr = lr * ks[:, None]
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
        fl, fw, back, cx = M["foot_len"] * P.foot, M["foot_width"] * P.foot, M["foot_back"], cen[-1][0] - 0.001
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
        cen[:, 0] += shoulder_dx()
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
    blend_seams(ob)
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


def blend_seams(ob):
    """部品の継ぎ目 (肩・首の付け根・股・尻) をならす"""
    H = P.H()
    crotch = M["crotch_u"] * H
    bm = bmesh.new()
    bm.from_mesh(ob.data)

    def band(u, lo, hi):
        return lo * H < u < hi * H

    shoulder, hips = [], []
    for v in bm.verts:
        x, u = abs(v.co.x), v.co.z
        if x < (0.115 + shoulder_dx()) * H and band(u, 0.755, 0.852):
            shoulder.append(v)
        elif -0.062 * H < u - crotch < 0.095 * H and x < 0.25 * H:
            hips.append(v)
    for verts, count in ((shoulder, 45), (hips, 70)):
        for _ in range(count):
            bmesh.ops.smooth_vert(bm, verts=verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(ob.data)
    bm.free()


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
        return W(side * (x + shoulder_dx()) * H, f * H, u * H)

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
HAIR_VARIANTS = 4


def hair_texture(res=1024):
    """横に4種類の房を並べた絵。各房は縁が少し濃く、筋とやわらかいツヤを持つ (V=0 毛先, 1 根元)"""
    rng = np.random.default_rng(3)
    X, V = grid_xy(res, (0, 1), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = HAIR
    blend(img, np.clip((V - 0.72) / 0.28, 0, 1), HAIR * 0.74, 0.8)
    blend(img, np.clip((0.40 - V) / 0.40, 0, 1), np.clip(HAIR * 1.32, 0, 1), 0.7)
    for n, col, amp in ((90, HAIR * 0.62, 0.45), (110, np.clip(HAIR * 1.45, 0, 1), 0.28)):
        for _ in range(n):
            x, v0, v1, w = rng.random(), rng.random() * 0.6, 0.4 + rng.random() * 0.6, 0.001 + rng.random() * 0.004
            m = np.clip(1 - np.abs(X - x) / w, 0, 1) * np.clip((V - v0) * 5, 0, 1) * np.clip((v1 - V) * 5, 0, 1)
            blend(img, m, col, amp)
    local = (X * HAIR_VARIANTS) % 1.0
    edge = np.clip((np.abs(local - 0.5) - 0.27) / 0.23, 0, 1)
    blend(img, edge * np.clip((V - 0.05) * 3, 0, 1), HAIR * 0.66, 0.42)
    # ツヤ: 房ごとに高さが少し違うぼけた帯。縦の筋で途切れる
    cell = np.minimum((X * HAIR_VARIANTS).astype(int), HAIR_VARIANTS - 1)
    centre = np.array([0.725, 0.700, 0.740, 0.712])[cell] + 0.035 * (local - 0.5) ** 2
    noise = np.interp(X, np.linspace(0, 1, 160), rng.uniform(0.35, 1.0, 160))
    glow = np.exp(-((V - centre) / 0.055) ** 2) * np.clip(1 - (np.abs(local - 0.5) * 2) ** 3, 0, 1)
    blend(img, glow * noise, np.clip(HAIR * 1.35 + 0.16, 0, 1), 0.55)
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


def strand(theta, t_end, width, layer, curl, mat, name, sway=0.0, taper=1.0, variant=0, wave=0.0, flick=0.0,
           thick=0.22):
    """つむじから毛先まで、5列の反った帯を1本作る。wave は途中のうねり、flick は毛先の横への流れ (rad)"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    rows, cols = 22, 5
    grow = 1.085 + layer
    t_top = HAIR_TOP + (grow - 1.085) * 0.5 - 0.004
    centre = []
    for i in range(rows):
        s = i / (rows - 1)
        a = s ** 1.35
        t = t_top + (t_end - t_top) * a
        th = theta + sway * s * s + wave * math.sin(math.pi * 2.2 * s) * s + flick * max(0.0, s - 0.6) ** 2 * 6
        x, f = hair_shell(th, t, grow)
        if t < 0.3:  # 毛先の内巻き / 外はね
            k = min((0.3 - t) / 0.5, 1.0) ** 1.5
            x, f = x * (1 + curl * k), f * (1 + curl * k)
        centre.append(Vector((x, f, t)))
    verts, uvs, faces = [], [], []
    v_lo = min(t_end, 0.2)
    for i, p in enumerate(centre):
        s = i / (rows - 1)
        d = (centre[min(i + 1, rows - 1)] - centre[max(i - 1, 0)]).normalized()
        out = Vector((p.x, p.y, max(0.0, p.z - HAIR_MID) * 0.7)).normalized()
        across = d.cross(out).normalized()
        wd = width * min(1.0, 0.25 + s * 2.5) * max(0.0, 1 - max(0.0, s - 0.45 * taper) / (1 - 0.45 * taper)) ** 0.7
        for k in range(cols):
            u = k / (cols - 1) * 2 - 1
            q = p + across * (u * wd / 2) + out * ((1 - u * u) * wd * thick - abs(u) * 0.004)
            verts.append(W(q.x * hh, f0 + q.y * hh, chin_u() + q.z * hh))
            v = 1 - (t_top - p.z) / (t_top - v_lo)
            uvs.append(((variant % HAIR_VARIANTS + 0.02 + 0.96 * k / (cols - 1)) / HAIR_VARIANTS, min(max(v, 0.0), 1.0)))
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
            lim = float(np.interp(tt, [0.1, 0.7, 0.82, 0.9, 1.1], [86, 66, 35, 0, 0]))
            th = math.radians(lim + (360 - 2 * lim) * i / n)
            x, f = hair_shell(th, tt, 1.04)
            rings.append(W(x * hh, f0 + f * hh, chin_u() + tt * hh))
            uvs.append(((i / n * 9) % 1.0 / HAIR_VARIANTS, j / (len(ts) - 1)))
    for j in range(len(ts) - 1):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    top = len(rings)
    rings.append(W(0, f0, chin_u() + (HAIR_TOP - 0.008) * hh))
    uvs.append((0.12, 0.97))
    a = (len(ts) - 1) * (n + 1)
    faces += [(a + i, a + i + 1, top) for i in range(n)]
    objs.append(new_obj("hair_shell", rings, faces, mats["hairback"], uvs))

    def add(theta_deg, t_end, width, layer, curl=-0.06, label="back", **kw):
        kw.setdefault("variant", int(rng.integers(HAIR_VARIANTS)))
        objs.append(strand(math.radians(theta_deg), t_end, width, layer, curl, mat, f"hair_{label}{len(objs)}", **kw))

    # 後ろと横: 太い房の間に細い房を挟み、長さ・重なり・毛先の向きを散らす
    for layer, count, base, t_end, spread in ((0.0, 15, 0.25, -0.80, 118), (0.03, 13, 0.19, -0.58, 112)):
        for i in range(count):
            th = 180 + (i / (count - 1) * 2 - 1) * spread + rng.uniform(-5, 5)
            width = base * rng.uniform(0.7, 1.3)
            end = t_end + rng.uniform(-0.17, 0.14)
            add(th, end, width, layer + rng.uniform(0, 0.022), rng.uniform(-0.16, 0.07), sway=rng.uniform(-0.09, 0.09),
                wave=rng.uniform(-0.035, 0.035), flick=rng.uniform(-0.12, 0.12), taper=rng.uniform(0.85, 1.25))
            if rng.random() < 0.6:  # 毛先の遊び: 細い束が少し離れて出る
                add(th + rng.uniform(-7, 7), end + rng.uniform(-0.10, 0.16), width * 0.28, layer + 0.028,
                    rng.uniform(-0.18, 0.14), sway=rng.uniform(-0.16, 0.16), wave=rng.uniform(-0.05, 0.05),
                    flick=rng.uniform(-0.22, 0.22), taper=1.2)
    # 顔まわりの段: 頬の高さ、あご下、胸元の3段
    for side in (1, -1):
        for th, t_end, width, layer, curl, sway in (
                (55, 0.22, 0.075, 0.078, -0.10, 0.07), (63, -0.08, 0.11, 0.062, -0.08, 0.05),
                (60, -0.42, 0.055, 0.070, -0.05, -0.02), (73, -0.38, 0.13, 0.046, -0.07, 0.02),
                (86, -0.66, 0.17, 0.034, -0.05, 0.0), (100, -0.78, 0.19, 0.022, -0.08, -0.02)):
            add(side * th, t_end + rng.uniform(-0.04, 0.04), width, layer, curl, "side", sway=side * sway,
                wave=side * rng.uniform(0.0, 0.03), taper=1.15)
    # 前髪: 太さと長さを不揃いにし、細い毛を重ねる
    for th, t_end, width, sway, layer in (
            (-47, 0.27, 0.11, -0.10, 0.050), (-38, 0.40, 0.17, -0.07, 0.042), (-27, 0.47, 0.11, -0.01, 0.060),
            (-18, 0.41, 0.19, 0.05, 0.046), (-8, 0.45, 0.10, -0.03, 0.064), (1, 0.38, 0.14, -0.06, 0.052),
            (10, 0.47, 0.09, 0.01, 0.066), (19, 0.42, 0.18, -0.03, 0.044), (30, 0.45, 0.12, 0.06, 0.060),
            (39, 0.37, 0.16, 0.05, 0.048), (49, 0.25, 0.09, 0.09, 0.058)):
        add(th, t_end, width, layer, 0.0, "bang", sway=sway, taper=1.35, thick=0.14)
    for th, t_end, sway in ((-33, 0.36, 0.08), (-12, 0.38, 0.10), (5, 0.44, 0.07), (25, 0.36, -0.08), (43, 0.31, -0.03)):
        add(th, t_end, 0.035, 0.074, 0.0, "bang", sway=sway, taper=1.3)
    # つむじから放射状の上の房
    for i in range(20):
        th = 360 * i / 20 + 6 + rng.uniform(-5, 5)
        if abs(math.atan2(math.sin(math.radians(th)), math.cos(math.radians(th)))) < 1.0:
            continue
        add(th, 0.42 + rng.uniform(-0.16, 0.10), rng.uniform(0.12, 0.24), 0.046 + rng.uniform(0, 0.014), 0.0, "top",
            sway=rng.uniform(-0.14, 0.14), taper=1.1, thick=0.12)
    return objs


def build_rig(body, head_parts):
    H = P.H()
    arm = bpy.data.armatures.new("Armature")
    rig = bpy.data.objects.new("Armature", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def pos(name, side=1):
        p = M["bone_" + name]
        x = p[0]
        if any(k in name for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")):
            x += shoulder_dx()
        return Vector(W(side * x * H, p[1] * H, p[2] * H))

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
        "mouth": toon("mouth", (0.42, 0.12, 0.13), shift=-1.0),
        "teeth": toon("teeth", (0.97, 0.94, 0.92), shift=-1.0),
        "tongue": toon("tongue", (0.86, 0.42, 0.42), shift=-1.0),
        "jawline": toon("jawline", (0.55, 0.32, 0.29), shift=-1.0),
        "lash": toon("lash", (0.27, 0.12, 0.11), shift=-1.0),
        "lowlash": toon("lowlash", (0.50, 0.27, 0.24), shift=-1.0),
        "brow": toon("brow", tuple(HAIR * 0.85), shift=-1.0),
        "hair": toon("hair", shade=(0.72, 0.60, 0.68), shift=0.1, img=hair_img),
        "hairback": toon("hairback", shade=(0.72, 0.60, 0.68), shift=0.2, img=hair_img),
    }
    body = build_body(mats)
    head = build_head(mats)
    parts = [head] + eye_parts(mats) + mouth_parts(mats) + face_lines(mats) + ears(mats)
    parts.append(jaw_line(head, mats))
    hair = build_hair(mats)
    rig = build_rig(body, parts + hair)
    k = P.H() / 1.6
    hh, f0 = P.hh(), M["head_axis_f"] * P.H()
    outline(body, 0.0008 * k, skip=lambda co: co.z > chin_u() - 0.06 * hh and abs(co.x) < 0.3 * hh)
    # 下向きの面 (あご裏) と口まわりは線を出さない。あごの下縁は jaw_line が引く
    under = {tuple(v.co) for v in head.data.vertices if v.normal.z < -0.6 and v.co.z < chin_u() + 0.13 * hh}
    outline(head, 0.0007 * k, skip=lambda co: tuple(co) in under or (
        abs(co.x) < 0.09 * hh and chin_u() + 0.08 * hh < co.z < chin_u() + 0.2 * hh))
    for ob in parts:
        if ob.name.startswith("ear"):
            outline(ob, 0.00055 * k)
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
    for part in P.PARTS:
        ap.add_argument("--" + part.replace("_", "-"), type=float, default=1.0)
    ap.add_argument("--blend")
    ap.add_argument("--render")
    ap.add_argument("--views", help="描画する視点名 (カンマ区切り)")
    ap.add_argument("--prefix", default="gen")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    P.height, P.girth, P.head = a.height, max(a.girth, 0.3), max(a.head, 0.3)
    for part in P.PARTS:  # 上限は付けない。破綻を防ぐ最小値だけ
        setattr(P, part, max(getattr(a, part), 0.5))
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
