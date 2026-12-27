"""MMD 風アニメ素体と部品の API (Blender 5.3 / Cycles CPU)。

最小の使い方::

    import mmd_base as mb
    mb.reset()                                   # 空のシーン
    b = mb.Body(height=1.50, pose=mb.A_POSE)    # 素体 (約6頭身)
    face = mb.face_texture("MyFace", iris=(40, 170, 230), mouth="open")
    head = mb.Head(b, face)                      # 顔テクスチャ付きの頭
    hair = mb.toon("Hair", (200, 170, 240), shadow=(160, 130, 215))
    mb.hair_cap(head, hair)                      # 頭を覆う下地の髪
    mb.strand([p0, p1, p2], 0.03, hair, center=head.center)   # 房を1本
    mb.shoot("out/front.png", "front")           # 撮影
    mb.export_glb("out/A.glb")

部品一覧 (詳しい引数は各 docstring)::

    reset(samples=24)                         toon(name, color, shadow, image, edge, band)
    face_texture(name, iris, mouth, ...)      Body(...) / BodyParams / Head(body, face)
    loft(name, rings, mat) / tube(name, points, radii, mat, rb, round_ends)
    hair_cap(head, mat, front, side, back)    strand(points, width, mat, center, wave, ...)
    frill(path, down, mat, length, waves)     ribbon(points, width, mat)
    bow(pos, size, mat) / heart(pos, size, mat)
    skin_layer(body, name, mat, z_bottom, z_top)   # 靴下・タイツ・水着・インナー
    outline(ob, width, color) / outline_all()
    group(name) / register_outfit / wear / undress / penetration / check
    shoot(path, view, size, target, frame) / side_by_side(paths, out) / export_glb(path)

    ob["line"] = 線の太さ(0で無し), ob["line_color"] = (r,g,b) で線を個別指定。

座標系: 単位 m。足裏が Z=0、正面は -Y、キャラ自身の右手側が -X (画面左)。
色はすべて 0-255 の sRGB タプル。メッシュはすべて原点置きのワールド座標。
体型は BodyParams (身長m + 各部の倍率) で指定する::

    b = mb.Body(height=1.42, head=1.05, hips=0.95, shin=0.9)
    b = mb.Body(mb.BodyParams(height=1.55, shoulder=1.08), pose=...)

服や髪の寸法は「基準座標」(身長1.50 / 頭0.245 / 倍率1.0) で書き、b.p(x,y,z) で
実寸へ変換する。胴や脚に沿う服は b.section / b.torso_point / b.torso_ring /
b.leg_tube / b.arm_point を使うと体型の変更に自動で追従する。
胴から離れた固定座標 (スカートの裾など) には b.params の倍率を掛ける。

素体は肌色一色のなめらかなマネキンで、服の下まで一体 (穴なし)。乳首などの
細部は作らない。服は別オブジェクトにし、衣装ごとのコレクション Outfit_<名前>
に入れて着せ替える。素体の形と色は衣装で変わらない。

    def build(body):            # body を受け取り、服のオブジェクトを作る関数
        ...
    mb.register_outfit("maid", build)
    mb.wear(body, "maid")       # 着る (他の衣装は非表示になる)
    mb.undress()                # 脱ぐ (非表示)。delete=True で削除

髪やアクセサリは mb.group("Hair") のように別コレクションへまとめる。
penetration(body, 服) で素体が服を突き抜けていないか数えられる。

単体で Blender のアドオンとして入れると、3Dビュー > サイドバー(N) > MMD から
体型を指定して素体を追加できる (追加後、左下のパネルで各項目を変更できる)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import contextlib
import json
import math
import os
from dataclasses import asdict, dataclass, fields

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

bl_info = {
    "name": "MMD Base",
    "author": "Claude",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "3Dビュー > サイドバー(N) > MMD",
    "category": "Mesh",
}

# 体型の各項目の (表示名, 既定, 下限)。下限はメッシュが壊れないためだけのもので上限はない。
PARAM_SPEC = {
    "height": ("身長 (m)", 1.50, 0.50),
    "head": ("頭の大きさ", 1.0, 0.30),
    "shoulder": ("肩幅", 1.0, 0.30),
    "underbust": ("胸 (アンダー)", 1.0, 0.30),
    "bust": ("胸 (トップ)", 1.0, 0.30),
    "waist": ("腰 (ウエスト)", 1.0, 0.30),
    "hips": ("おしり回り", 1.0, 0.30),
    "thigh_upper": ("腿 (付け根側)", 1.0, 0.30),
    "thigh_lower": ("腿 (膝側)", 1.0, 0.30),
    "shin": ("脛 (ふくらはぎ)", 1.0, 0.30),
    "foot": ("足のサイズ", 1.0, 0.30),
}
HEAD_MAX = 4.0      # これより大きいと頭が身長を超え、体が作れない


@dataclass
class BodyParams:
    """体型。height は m、他は基準を 1.0 とする倍率。

    underbust と bust は別々に指定でき、差を付けられる。腿は付け根側と膝側が別。
    上限はない (head だけは体が作れなくなるので HEAD_MAX まで)。下限は PARAM_SPEC。
    """
    height: float = 1.50
    head: float = 1.0
    shoulder: float = 1.0
    underbust: float = 1.0
    bust: float = 1.0
    waist: float = 1.0
    hips: float = 1.0
    thigh_upper: float = 1.0
    thigh_lower: float = 1.0
    shin: float = 1.0
    foot: float = 1.0

    def __post_init__(self):
        for f in fields(self):
            setattr(self, f.name, float(max(getattr(self, f.name), PARAM_SPEC[f.name][2])))
        self.head = min(self.head, HEAD_MAX)

    @property
    def head_h(self):
        """頭の高さ(m)。身長に比例し、head 倍率を掛ける。"""
        return REF_HEAD * self.height / REF_H * self.head


REF_H, REF_HEAD = 1.50, 0.245
REF_CHIN = REF_H - REF_HEAD          # 基準のあごの高さ (1.255)
TAU = math.tau


# ====================================================================
# 基本
# ====================================================================
def reset(samples=24, threads=0):
    """空のシーンを作り、Cycles(CPU)・Standard 表示に設定する。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_denoising = False
    c.use_adaptive_sampling = True
    c.max_bounces = 2
    c.transparent_max_bounces = 96       # 輪郭線の透明面を何枚も抜けるため
    c.filter_width = 1.3
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    if threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = threads


def lin(rgb):
    """sRGB(0-255) -> リニア(0-1)。"""
    return tuple((v / 255 / 12.92) if v <= 10 else (((v / 255) + 0.055) / 1.055) ** 2.4 for v in rgb)


def catmull(pts, n):
    """制御点列を Catmull-Rom で n 点に補間する。pts は数値でもベクトルでもよい。"""
    P = np.array([tuple(p) if hasattr(p, "__len__") else (p,) for p in pts], float)
    m = len(P)
    ext = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(n):
        t = i / (n - 1) * (m - 1)
        k = min(int(t), m - 2)
        f = t - k
        p0, p1, p2, p3 = ext[k:k + 4]
        out.append(0.5 * (2 * p1 + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3))
    out = np.array(out)
    if not hasattr(pts[0], "__len__"):
        return [float(v) for v in out[:, 0]]
    return [Vector(v) for v in out]


def new_object(name, verts, faces, mat=None, smooth=True, recalc=True):
    """頂点と面からオブジェクトを作り、シーンに置く。"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if recalc:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def loft(name, rings, mat=None, cap=True, closed=True, **kw):
    """同じ点数の断面(リング)をつないで面を張る。cap=True で両端を閉じる。"""
    n = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        a, b = i * n, (i + 1) * n
        for k in range(n if closed else n - 1):
            j = (k + 1) % n
            faces.append((a + k, a + j, b + j, b + k))
    if cap and closed:
        for ring, start, rev in ((rings[0], 0, True), (rings[-1], (len(rings) - 1) * n, False)):
            c = len(verts)
            verts.append(sum((Vector(v) for v in ring), Vector()) / n)
            for k in range(n):
                j = (k + 1) % n
                f = (start + k, start + j, c)
                faces.append(f[::-1] if rev else f)
    return new_object(name, verts, faces, mat, **kw)


def _frames(path, up):
    """path の各点の (接線, 軸A, 軸B)。軸A は up に近い向きを保つ。"""
    out, prev = [], Vector(up)
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        a = prev - t * prev.dot(t)
        if a.length < 1e-6:
            a = t.orthogonal()
        a.normalize()
        prev = a
        out.append((t, a, t.cross(a).normalized()))
    return out


def tube(name, points, ra, mat=None, rb=None, segs=20, n=None, up=(1, 0, 0), cap=True,
         round_ends=False):
    """なめらかな管。points: 制御点, ra/rb: 半径(数値か制御点ごとの列)。

    ra は断面の up 方向、rb はそれに直交する方向の半径 (省略時 ra と同じ)。
    """
    n = n or max(8, len(points) * 8)
    path = catmull([Vector(p) for p in points], n)
    rad = lambda r: catmull(list(r), n) if hasattr(r, "__len__") else [r] * n
    A, B = rad(ra), rad(ra if rb is None else rb)
    rings = []
    for p, (t, a, b), x, y in zip(path, _frames(path, up), A, B):
        rings.append([p + a * (max(x, 0) * math.cos(TAU * k / segs))
                      + b * (max(y, 0) * math.sin(TAU * k / segs)) for k in range(segs)])
    if round_ends:                                   # 両端を半球状にする
        for end, step in ((0, -1), (-1, 1)):
            p, ring = path[end], rings[end]
            t = (path[-1] - path[-2] if end else path[1] - path[0]).normalized() * step
            r = min(A[end], B[end])
            extra = [[p + (v - p) * math.cos(a) + t * (r * math.sin(a)) for v in ring]
                     for a in (0.45, 0.9, 1.3)]
            rings = rings + extra if end else extra[::-1] + rings
    return loft(name, rings, mat, cap)


def apply_solidify(ob, thickness, offset=0.0):
    """薄い面に厚みを付ける (モディファイアのまま)。"""
    m = ob.modifiers.new("Thick", "SOLIDIFY")
    m.thickness = thickness
    m.offset = offset
    return ob


# ====================================================================
# 材質 (トゥーン / 輪郭線)
# ====================================================================
LIGHT = Vector((-0.45, 0.55, 0.70)).normalized()   # カメラ空間の光 (左上手前)


def toon(name, color=(255, 255, 255), shadow=None, image=None, edge=0.12, soft=0.05,
         band=None):
    """2階調のトゥーン材質 (発光シェーダなので照明不要・ノイズなし)。

    color/shadow: 明部と影の色。shadow 省略時は自動。image: テクスチャを使う場合。
    edge: 影の境目 (小さいほど影が少ない。顔は -0.35 程度)。
    band: 髪の天使の輪。(Z高さ, 半幅, 色)。
    """
    old = bpy.data.materials.get(name)
    if old and old.get("base_rgb"):
        return old
    if shadow is None:
        shadow = (int(color[0] * 0.84), int(color[1] * 0.76), int(color[2] * 0.86))
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new

    def math_(op, a, b=None):
        nd = N("ShaderNodeMath")
        nd.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                L(v, nd.inputs[i])
        return nd.outputs[0]

    def mix(fac, a, b, mode="MIX"):
        nd = N("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = mode
        for sock, v in ((nd.inputs[0], fac), (nd.inputs[6], a), (nd.inputs[7], b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            elif isinstance(v, tuple):
                sock.default_value = (*v, 1)
            else:
                L(v, sock)
        return nd.outputs[2]

    geo = N("ShaderNodeNewGeometry")
    vt = N("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    L(geo.outputs["Normal"], vt.inputs[0])
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    L(vt.outputs[0], dot.inputs[0])
    # シェーダのカメラ空間は +Z が画面奥
    dot.inputs[1].default_value = (LIGHT.x, LIGHT.y, -LIGHT.z)
    mr = N("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    L(dot.outputs["Value"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value = edge - soft
    mr.inputs["From Max"].default_value = edge + soft

    if image:
        tex = N("ShaderNodeTexImage")
        tex.image = image
        tex.extension = "EXTEND"
        lit = tex.outputs["Color"]
        ratio = tuple(a / max(b, 1e-4) for a, b in zip(lin(shadow), lin(color)))
        dark = mix(1.0, lit, ratio, "MULTIPLY")
    else:
        lit, dark = lin(color), lin(shadow)
    col = mix(mr.outputs[0], dark, lit)

    if band:
        z0, half, hcol = band
        sep = N("ShaderNodeSeparateXYZ")
        L(geo.outputs["Position"], sep.inputs[0])
        zig = math_("MULTIPLY", math_("SINE", math_("MULTIPLY", sep.outputs["X"], 230)), half * 0.9)
        d = math_("ABSOLUTE", math_("SUBTRACT", math_("SUBTRACT", sep.outputs["Z"], z0), zig))
        inside = math_("LESS_THAN", d, half)
        col = mix(math_("MULTIPLY", inside, mr.outputs[0]), col, lin(hcol))

    em = N("ShaderNodeEmission")
    L(col, em.inputs["Color"])
    out = N("ShaderNodeOutputMaterial")
    L(em.outputs[0], out.inputs["Surface"])
    m["base_rgb"] = list(color)
    m["shadow_rgb"] = list(shadow)
    m.diffuse_color = (*lin(color), 1)
    return m


def _shade(mat, suffix, depth=1.0):
    """mat の影色を明部にした材質 (しわや毛の筋の描き込み用)。depth: 影色へ寄せる割合。"""
    base = tuple(mat.get("base_rgb", (200, 200, 200)))
    dark = tuple(mat.get("shadow_rgb", base))
    col = tuple(int(a + (b - a) * depth) for a, b in zip(base, dark))
    return toon(mat.name + suffix, col, tuple(int(v * 0.88) for v in dark))


def outline_material(color=(92, 58, 92)):
    """裏返しハル用の線の材質。手前側(裏面)は透明になる。"""
    name = "Line_%02X%02X%02X" % tuple(color)
    if bpy.data.materials.get(name):
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*lin(color), 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Backfacing"], mx.inputs[0])
    nt.links.new(em.outputs[0], mx.inputs[1])
    nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    m.use_backface_culling = True
    return m


def outline(ob, width=0.0014, color=(92, 58, 92)):
    """輪郭線(裏返しハル)を付ける。toon 材質を付けた後で呼ぶ。"""
    mat = outline_material(color)
    n = len(ob.data.materials)
    ob.data.materials.append(mat)
    m = ob.modifiers.new("Outline", "SOLIDIFY")
    m.thickness = width
    m.offset = 1.0
    m.use_flip_normals = True
    m.use_even_offset = False
    m.use_rim = False
    m.material_offset = n
    m.material_offset_rim = n
    return ob


def outline_all(width=0.0014, color=(92, 58, 92)):
    """まだ輪郭線の無い全メッシュに線を付ける。ob["line"]=幅 で個別指定(0で無し)。"""
    for ob in bpy.context.scene.collection.all_objects:
        if ob.type != "MESH" or "Outline" in ob.modifiers:
            continue
        w = ob.get("line", width)
        if w > 0:
            col = tuple(ob["line_color"]) if "line_color" in ob else color
            outline(ob, w, col)


# ====================================================================
# 顔テクスチャ
# ====================================================================
class _Canvas:
    """頭の単位(頭の高さ=1)で描くキャンバス。X:-0.45..0.45, Z:0..0.9。"""
    def __init__(self, size, bg):
        self.n = size * 2
        self.s = self.n / 0.9
        self.a = np.empty((self.n, self.n, 3), np.float32)
        self.a[:] = np.array(bg, np.float32) / 255

    def _box(self, x0, z0, x1, z1):
        s, n = self.s, self.n
        i0 = max(int((x0 + 0.45) * s) - 2, 0)
        i1 = min(int((x1 + 0.45) * s) + 3, n)
        j0 = max(int(z0 * s) - 2, 0)
        j1 = min(int(z1 * s) + 3, n)
        X = (np.arange(i0, i1) + 0.5) / s - 0.45
        Z = (np.arange(j0, j1) + 0.5) / s
        X, Z = np.meshgrid(X, Z)
        return (slice(j0, j1), slice(i0, i1)), X, Z

    def blend(self, sl, cov, color):
        col = np.asarray(color, np.float32) / 255
        cov = np.clip(cov, 0, 1).astype(np.float32)[..., None]
        self.a[sl] = self.a[sl] * (1 - cov) + col * cov

    def poly(self, pts, color, alpha=1.0, clip=None, grad=None):
        """多角形を塗る。grad=(下の色, 上の色)。clip=別の多角形の内側だけ。"""
        P = np.array(pts, float)
        sl, X, Z = self._box(*P.min(0), *P.max(0))
        m = _inside(X, Z, P)
        if clip is not None:
            m &= _inside(X, Z, np.array(clip, float))
        if grad:
            t = np.clip((Z - P[:, 1].min()) / max(np.ptp(P[:, 1]), 1e-6), 0, 1)[..., None]
            color = np.array(grad[0]) * (1 - t) + np.array(grad[1]) * t
        self.blend(sl, m * alpha, color)

    def soft(self, cx, cz, rx, rz, color, alpha, clip=None):
        sl, X, Z = self._box(cx - rx, cz - rz, cx + rx, cz + rz)
        d = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2)
        cov = np.clip(1 - d, 0, 1) ** 0.7 * alpha
        if clip is not None:
            cov = cov * _inside(X, Z, np.array(clip, float))
        self.blend(sl, cov, color)

    def stroke(self, pts, widths, color, alpha=1.0, n=40):
        """太さが変化する線。widths は制御点ごと(両端を細くすると筆の線)。"""
        P = np.array([tuple(v) for v in catmull([Vector((x, z, 0)) for x, z in pts], n)])[:, :2]
        W = np.array(catmull(list(widths), n)) if hasattr(widths, "__len__") else np.full(n, widths)
        pad = W.max()
        sl, X, Z = self._box(*(P.min(0) - pad), *(P.max(0) + pad))
        best = np.full(X.shape, -1.0)
        for k in range(n - 1):
            a, b = P[k], P[k + 1]
            d = b - a
            t = np.clip(((X - a[0]) * d[0] + (Z - a[1]) * d[1]) / max(d @ d, 1e-12), 0, 1)
            dist = np.hypot(X - a[0] - t * d[0], Z - a[1] - t * d[1])
            best = np.maximum(best, (W[k] * (1 - t) + W[k + 1] * t) / 2 - dist)
        self.blend(sl, (best > 0) * alpha, color)

    def image(self, name):
        a = (self.a[0::2, 0::2] + self.a[1::2, 0::2] + self.a[0::2, 1::2] + self.a[1::2, 1::2]) / 4
        n = self.n // 2
        rgba = np.ones((n, n, 4), np.float32)
        rgba[..., :3] = a
        img = bpy.data.images.new(name, n, n, alpha=True)
        img.pixels.foreach_set(rgba.ravel())
        img.pack()
        return img


def _inside(X, Z, P):
    m = np.zeros(X.shape, bool)
    for (x0, z0), (x1, z1) in zip(P, np.roll(P, -1, axis=0)):
        if z0 == z1:
            continue
        m ^= ((z0 > Z) != (z1 > Z)) & (X < (x1 - x0) * (Z - z0) / (z1 - z0) + x0)
    return m


def _ell(cx, cz, rx, rz, n=60):
    return [(cx + rx * math.cos(TAU * k / n), cz + rz * math.sin(TAU * k / n)) for k in range(n)]


def _heart2d(cx, cz, r, n=40):
    out = []
    for k in range(n):
        t = TAU * k / n
        x = 16 * math.sin(t) ** 3
        z = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        out.append((cx + x / 16 * r, cz + z / 16 * r))
    return out


def _curve(pts, n=30):
    return [(v.x, v.y) for v in catmull([Vector((x, z, 0)) for x, z in pts], n)]


def face_texture(name="Face", iris=(45, 175, 235), iris_top=None, skin=(255, 228, 214),
                 lash=(74, 42, 70), brow=(150, 104, 170), mouth="open", blush=1.0,
                 highlight="heart", eye_scale=1.0, eye_dx=0.178, eye_z=0.385, tareme=0.0,
                 size=1024, hair_shadow=True):
    """アニメ顔のテクスチャ(目・眉・鼻・口・頬)を描いて bpy の画像を返す。

    iris: 瞳の下側の明るい色, iris_top: 上側の濃い色(省略時自動), skin: 肌色,
    brow: 眉色(髪に合わせる), mouth: "open" | "smile" | "cat" | "small",
    blush: 頬の濃さ 0..1, highlight: "heart"(瞳にハート) か None,
    eye_scale: 目の大きさ, eye_dx: 目の左右間隔の半分, eye_z: 目の高さ(頭=1),
    tareme: たれ目(+)/つり目(-) 目尻の高さを -0.02..0.02 で調整。
    hair_shadow: 前髪が額に落とす影を描くか (髪なしの素体では False)。
    """
    iris_top = iris_top or tuple(int(v * f) for v, f in zip(iris, (0.35, 0.3, 0.6)))
    c = _Canvas(size, skin)
    shade = (int(skin[0] * 0.98), int(skin[1] * 0.83), int(skin[2] * 0.83))
    # 前髪が額に落とす影
    if hair_shadow:
        c.poly([(-0.45, 0.9), (-0.45, 0.50), (-0.30, 0.60), (-0.2, 0.555), (-0.12, 0.61), (-0.02, 0.535),
            (0.07, 0.61), (0.17, 0.56), (0.28, 0.61), (0.45, 0.50), (0.45, 0.9)], shade, 0.75)

    for side in (-1, 1):
        cx, cz, k = side * eye_dx, eye_z, eye_scale

        def q(u, v):                      # u:+ は外側(目尻)
            lift = -tareme * max(u, 0) / 0.11
            return (cx + side * u * k, cz + (v + lift) * k)

        up = _curve([q(-0.098, 0.022), q(-0.070, 0.078), q(-0.010, 0.106), q(0.060, 0.094),
                     q(0.108, 0.048)])
        low = _curve([q(0.108, 0.048), q(0.090, -0.040), q(0.040, -0.092), q(-0.030, -0.095),
                      q(-0.075, -0.060), q(-0.098, 0.022)])
        eye = up + low
        c.poly(eye, (255, 253, 252))
        c.soft(*q(0.0, 0.10), 0.16 * k, 0.07 * k, (170, 160, 205), 0.9, clip=eye)
        ix, iz = q(-0.002, -0.004)
        rx, rz = 0.076 * k, 0.103 * k
        c.poly(_ell(ix, iz, rx * 1.08, rz * 1.05), lash, clip=eye)
        c.poly(_ell(ix, iz, rx * 0.93, rz * 0.94), iris, clip=eye,
               grad=(iris, iris_top))
        c.soft(ix, iz - rz * 0.55, rx * 0.9, rz * 0.45,
               tuple(min(255, int(v * 0.5 + 135)) for v in iris), 0.95, clip=eye)
        c.poly(_ell(ix, iz + 0.004, rx * 0.40, rz * 0.45), tuple(v // 3 for v in iris_top),
               clip=eye)
        c.soft(ix, iz + rz * 0.75, rx * 1.3, rz * 0.6, (28, 24, 70), 0.85, clip=eye)
        # ハイライト (左右とも同じ向き)
        c.poly(_ell(ix - 0.030 * k, iz + 0.042 * k, 0.025 * k, 0.029 * k), (255, 255, 255))
        c.poly(_ell(ix + 0.032 * k, iz - 0.046 * k, 0.012 * k, 0.012 * k), (255, 255, 255))
        if highlight == "heart":
            c.poly(_heart2d(ix + 0.016 * k, iz + 0.018 * k, 0.019 * k), (255, 130, 185), clip=eye)
        c.poly(_ell(ix - 0.038 * k, iz - 0.035 * k, 0.006 * k, 0.006 * k), (225, 250, 255))
        # まつ毛・二重・下まつ毛
        c.stroke([q(-0.102, 0.018), q(-0.070, 0.082), q(-0.010, 0.110), q(0.062, 0.098),
                  q(0.112, 0.050)], [0.008, 0.022, 0.030, 0.031, 0.020], lash)
        c.stroke([q(0.075, 0.090), q(0.115, 0.062), q(0.138, 0.028)], [0.024, 0.016, 0.001], lash)
        c.stroke([q(0.095, 0.082), q(0.132, 0.078), q(0.148, 0.072)], [0.012, 0.007, 0.001], lash)
        c.stroke([q(0.025, -0.099), q(0.070, -0.078), q(0.093, -0.040)], [0.001, 0.009, 0.002], lash)
        c.stroke([q(-0.055, 0.135), q(0.000, 0.147), q(0.060, 0.134)], [0.001, 0.007, 0.001],
                 (176, 112, 112))
        c.stroke([q(-0.070, 0.180), q(0.005, 0.198), q(0.090, 0.178)], [0.005, 0.012, 0.003], brow)
        # 頬
        if blush:
            bx, bz = side * (eye_dx + 0.045), eye_z - 0.145
            c.soft(bx, bz, 0.105, 0.052, (255, 128, 140), 0.55 * blush)
            for j in (-1, 0, 1):
                x = bx + j * 0.030
                c.stroke([(x - 0.008, bz - 0.020), (x + 0.010, bz + 0.018)],
                         [0.0045, 0.0045], (240, 112, 130), 0.75 * blush, n=8)

    # 鼻 (点のような影だけ)
    c.stroke([(0.000, 0.272), (0.007, 0.262), (0.004, 0.253)], [0.001, 0.008, 0.001],
             (214, 140, 130))
    m = 0.172
    line = (150, 62, 82)
    if mouth == "open":
        top = _curve([(-0.066, m + 0.022), (-0.03, m + 0.012), (0, m + 0.010), (0.03, m + 0.012),
                      (0.066, m + 0.022)])
        bot = _curve([(0.066, m + 0.022), (0.043, m - 0.028), (0, m - 0.052), (-0.043, m - 0.028),
                      (-0.066, m + 0.022)])
        shape = top + bot
        c.poly(shape, (186, 66, 90))
        c.poly(_ell(0, m - 0.052, 0.048, 0.033), (250, 134, 142), clip=shape)
        c.stroke(shape + [shape[0]], 0.0062, line, n=90)
    elif mouth == "cat":
        c.stroke([(-0.055, m + 0.015), (-0.028, m - 0.005), (0, m + 0.012)], [0.002, 0.008, 0.005], line)
        c.stroke([(0, m + 0.012), (0.028, m - 0.005), (0.055, m + 0.015)], [0.005, 0.008, 0.002], line)
    elif mouth == "small":
        c.poly(_ell(0, m, 0.020, 0.024), (186, 66, 90))
        c.stroke(_ell(0, m, 0.020, 0.024) + [(0.02, m)], 0.005, line, n=60)
    else:
        c.stroke([(-0.050, m + 0.014), (0, m - 0.008), (0.050, m + 0.014)], [0.002, 0.009, 0.002], line)
    return c.image(name)


# ====================================================================
# 素体
# ====================================================================
# 基準座標の腕: (肩, 肘, 手首)。hand_dir は指先の向き、palm は手のひらの向き。
A_POSE = {
    s: {"arm": [(x * 0.112, 0.008, 1.158), (x * 0.205, 0.016, 0.962), (x * 0.285, -0.004, 0.778)],
        "hand_dir": (x * 0.36, -0.08, -0.93), "palm": (-x * 0.93, -0.05, -0.36), "curl": 0.25}
    for s, x in (("R", -1), ("L", 1))
}

# 胴の断面: (Z, 半幅, 前の奥行き, 後ろの奥行き)。基準は控えめな凹凸。
TORSO = [
    (0.738, 0.040, 0.034, 0.040),
    (0.765, 0.084, 0.050, 0.064),
    (0.815, 0.108, 0.058, 0.076),
    (0.865, 0.098, 0.056, 0.064),
    (0.945, 0.070, 0.050, 0.044),
    (1.005, 0.076, 0.055, 0.049),
    (1.042, 0.082, 0.058, 0.052),
    (1.075, 0.090, 0.064, 0.056),
    (1.130, 0.102, 0.056, 0.056),
    (1.170, 0.104, 0.043, 0.048),
    (1.197, 0.066, 0.030, 0.038),
    (1.215, 0.030, 0.022, 0.026),
]
# 脚: (Z, X中心, Y中心, 半幅, 半奥行き)
LEG = [
    (0.815, 0.054, 0.006, 0.052, 0.062),
    (0.745, 0.058, 0.004, 0.055, 0.060),
    (0.640, 0.058, 0.002, 0.045, 0.048),
    (0.520, 0.057, 0.001, 0.033, 0.035),
    (0.445, 0.056, -0.002, 0.030, 0.032),
    (0.385, 0.056, 0.008, 0.033, 0.036),
    (0.310, 0.056, 0.012, 0.033, 0.036),
    (0.180, 0.056, 0.010, 0.024, 0.026),
    (0.078, 0.056, 0.012, 0.018, 0.020),
    (0.040, 0.056, 0.012, 0.022, 0.026),
]


class Body:
    """約6頭身の素体 (首から下 + 手足)。肌色一色の一体メッシュで、服の下も省略しない。
    乳首などの解剖学的な細部は持たない。

    params: BodyParams。省略して height=, head=, shoulder=, waist=,
    hips=, thigh_upper=, thigh_lower=, shin=, foot= (underbust=, bust=) を
    キーワードで直接渡してもよい。
    pose: {"R": {...}, "L": {...}} 形式 (A_POSE 参照)。片側だけ上書きしてよい。
    skin: 肌色。name: 材質名の接頭辞。

    属性: obj(素体メッシュ), params, skin(肌の材質), chin_z,
    k(首から下の倍率), hk(頭の倍率), head_h, torso / leg(体型を反映した断面表),
    leg_x(足の中心の X, 基準単位)。
    メソッド: p(x,y,z) 基準座標→実寸, section(z), torso_point, torso_ring,
    leg_points(side), leg_tube(...), arm_point(side, t), arm_radius(t), hand_frame(side)。
    """
    def __init__(self, params=None, pose=None, skin=(255, 228, 214), name="Body", **sizes):
        self._setup(params, pose, skin, name, sizes)
        self.obj = self._build()
        self.obj["mmd_body"] = json.dumps({
            "params": asdict(self.params), "pose": self.pose, "skin": list(skin), "name": name})

    @classmethod
    def from_object(cls, obj):
        """作成済みの素体オブジェクトから Body を復元する (形は作り直さない)。"""
        d = json.loads(obj["mmd_body"])
        b = cls.__new__(cls)
        b._setup(BodyParams(**d["params"]), d["pose"], tuple(d["skin"]), d["name"], {})
        b.obj = obj
        return b

    def _setup(self, params, pose, skin, name, sizes):
        P = BodyParams(**{**(asdict(params) if params else {}), **sizes})
        self.params = P
        self.height, self.head_h = P.height, P.head_h
        self.chin_z = P.height - P.head_h
        self.k = self.chin_z / REF_CHIN
        self.hk = P.head_h / REF_HEAD
        self.pose = {s: dict(A_POSE[s], **((pose or {}).get(s, {}))) for s in "RL"}
        for s, sign in (("R", -1), ("L", 1)):           # 肩幅に合わせて腕をずらす
            dx = sign * 0.112 * (P.shoulder - 1)
            self.pose[s]["arm"] = [(x + dx, y, z) for x, y, z in self.pose[s]["arm"]]

        def blend(z, table):                             # 高さごとの倍率
            return float(np.interp(z, *zip(*table)))

        self.torso = []
        for z, w, f, bk in TORSO:
            sh = blend(z, [(1.08, 1), (1.14, P.shoulder), (1.185, P.shoulder), (1.215, 1)])
            ub = blend(z, [(0.99, 1), (1.035, P.underbust), (1.045, P.underbust), (1.075, 1)])
            bu = blend(z, [(1.045, 1), (1.072, P.bust), (1.085, P.bust), (1.165, 1)])
            wa = blend(z, [(0.87, 1), (0.93, P.waist), (0.97, P.waist), (1.04, 1)])
            hp = blend(z, [(0.73, 1), (0.77, P.hips), (0.86, P.hips), (0.92, 1)])
            # トップは主に前の奥行き、アンダーは胴回り全体に効く
            self.torso.append((z, w * sh * ub * wa * hp * (1 + 0.45 * (bu - 1)),
                               f * ub * wa * hp * bu, bk * ub * wa * hp * (1 + 0.15 * (bu - 1))))
        self.leg_x = 0.056 * (1 + 0.6 * (P.hips - 1) + 0.25 * max(P.thigh_upper - 1, 0))
        self.leg = []
        for z, x, y, w, d in LEG:
            m = blend(z, [(0.04, 1), (0.10, 1), (0.20, P.shin), (0.39, P.shin), (0.46, 1),
                          (0.52, P.thigh_lower), (0.57, P.thigh_lower), (0.69, P.thigh_upper),
                          (0.76, P.thigh_upper), (0.815, (P.thigh_upper + P.hips) / 2)])
            if z < 0.09:
                m = P.foot ** 0.5
            self.leg.append((z, x * self.leg_x / 0.056, y, w * m, d * m))

        self.skin = toon(name + "Skin", skin,
                         (int(skin[0] * 0.97), int(skin[1] * 0.84), int(skin[2] * 0.85)), edge=-0.05)
        self.skin_rgb = skin
        self.name = name

    # ---- 寸法 ----
    def p(self, x, y, z):
        """基準座標を実寸へ。"""
        return Vector((x * self.k, y * self.k, z * self.k))

    def section(self, z_ref):
        """基準の高さ z の胴の (半幅, 前奥行き, 後奥行き) を基準単位で返す。"""
        zs = [t[0] for t in self.torso]
        return tuple(float(np.interp(z_ref, zs, [t[i] for t in self.torso])) for i in (1, 2, 3))

    def body_ring(self, z_ref, off=0.0):
        """高さ z で服が覆うべき素体の輪郭点 (胴と両脚, 基準単位の (x, y))。"""
        pts = []
        angs = [TAU * i / 48 for i in range(48)]
        if z_ref >= self.torso[0][0]:
            w, f, b = self.section(z_ref)
            for a in angs:
                c, s = math.cos(a), math.sin(a)
                pts.append(((w + off) * s, -(f + off) * c if c > 0 else -(b + off) * c))
        if z_ref <= self.leg[0][0] + 0.01:
            zs = [t[0] for t in self.leg][::-1]
            x, y, rx, ry = (float(np.interp(z_ref, zs, [t[i] for t in self.leg][::-1]))
                            for i in (1, 2, 3, 4))
            for side in (-1, 1):
                pts += [(side * x + (rx + off) * math.cos(a), y + (ry + off) * math.sin(a))
                        for a in angs]
        return pts

    def torso_point(self, z_ref, ang, off=0.0):
        """胴の表面の点。ang: 0=正面, +=+X側。off: 表面からの浮き(基準単位)。"""
        w, f, b = self.section(z_ref)
        c, s = math.cos(ang), math.sin(ang)
        x = (w + off) * math.copysign(abs(s) ** 0.9, s)
        y = -(f + off) * abs(c) ** 0.9 if c > 0 else (b + off) * abs(c) ** 0.9
        return self.p(x, y, z_ref)

    def torso_ring(self, z_ref, off=0.0, segs=64, arc=TAU):
        closed = arc >= TAU - 1e-6
        return [self.torso_point(z_ref, TAU * k / segs if closed else arc * (k / (segs - 1) - 0.5), off)
                for k in range(segs)]

    def leg_points(self, side):
        """脚の中心線と半径。side: -1 (キャラの右) / +1。上から下の順。"""
        return ([self.p(side * x, y, z) for z, x, y, _, _ in self.leg],
                [t[3] * self.k for t in self.leg], [t[4] * self.k for t in self.leg])

    def leg_tube(self, name, side, z_top, z_bottom, off, mat):
        """脚に沿う筒 (ソックスや靴下用)。z は基準高さ。"""
        zs = [t[0] for t in self.leg][::-1]
        cols = [[t[i] for t in self.leg][::-1] for i in (1, 2, 3, 4)]
        rings = []
        for i in range(40):
            z = z_top + (z_bottom - z_top) * i / 39
            x, y, a, b = (float(np.interp(z, zs, c)) for c in cols)
            rings.append([self.p(side * x + (a + off) * math.cos(TAU * j / 28),
                                 y + (b + off) * math.sin(TAU * j / 28), z) for j in range(28)])
        return loft(name, rings, mat)

    def arm_point(self, side, t):
        """腕の中心線。t: 0=肩, 1=肘, 2=手首。(点, 進行方向) を返す。"""
        s, e, w = (self.p(*v) for v in self.pose["R" if side < 0 else "L"]["arm"])
        a, b, f = (s, e, t) if t <= 1 else (e, w, t - 1)
        return a.lerp(b, f), (b - a).normalized()

    ARM_R = [(0.0, 0.026), (0.3, 0.0272), (0.75, 0.023), (1.0, 0.0205), (1.25, 0.0235),
             (1.6, 0.019), (2.0, 0.0145)]

    def arm_radius(self, t):
        return float(np.interp(t, *zip(*self.ARM_R))) * self.k

    # ---- 形状 ----
    def _build(self):
        k = self.k
        parts = []
        zs = catmull([t[0] for t in self.torso], 70)
        parts.append(loft("t", [self.torso_ring(z) for z in zs], cap=True))
        # 首
        parts.append(tube("n", [self.p(0, 0.012, 1.15), self.p(0, 0.010, 1.215),
                                self.p(0, 0.008, 1.265), self.p(0, 0.006, 1.305)],
                          [0.042 * k, 0.0285 * k, 0.027 * k, 0.029 * k], segs=28))
        for side in (-1, 1):
            pts, ra, rb = self.leg_points(side)
            parts.append(tube("l", pts, ra, rb=rb, segs=28, n=70))
            # 足
            F = self.params.foot
            foot = [self.p(side * self.leg_x, 0.012 + (y - 0.012) * F, z) for y, z in
                    ((0.040, 0.030), (0.010, 0.034), (-0.035, 0.028), (-0.080, 0.018), (-0.098, 0.015))]
            parts.append(tube("f", foot, [v * k * F for v in (0.018, 0.027, 0.028, 0.026, 0.010)],
                              rb=[v * k * F for v in (0.022, 0.033, 0.025, 0.015, 0.008)], segs=24,
                              round_ends=True))
            # 腕
            ts = [0.14, 0.25, 0.45, 0.75, 1.0, 1.25, 1.6, 1.85, 2.0]
            apts = [self.arm_point(side, t)[0] for t in ts]
            parts.append(tube("a", apts, [self.arm_radius(t) for t in ts], segs=24, n=60,
                              round_ends=True))
            # 肩のつなぎ (首の付け根から二の腕へなだらかに下げる)
            sw = side * self.params.shoulder
            parts.append(tube("s", [self.p(sw * 0.030, 0.010, 1.176), self.p(sw * 0.074, 0.009, 1.163),
                                    self.arm_point(side, 0.10)[0], self.arm_point(side, 0.32)[0]],
                              [v * k for v in (0.022, 0.0255, 0.0265, 0.0255)], segs=20,
                              round_ends=True))
            parts += self._hand(side)
        ob = self._merge(parts, 0.0022 * k)
        ob.data.materials.clear()
        ob.data.materials.append(self.skin)
        ob.name = ob.data.name = self.name
        ob["line"] = 0.0012 * k
        return ob

    def hand_frame(self, side):
        """(手首位置, 指先方向, 手のひら法線, 親指側方向)。"""
        h = self.pose["R" if side < 0 else "L"]
        wrist = self.arm_point(side, 2)[0]
        d = Vector(h["hand_dir"]).normalized()
        n = Vector(h["palm"])
        n = (n - d * n.dot(d)).normalized()
        t = d.cross(n).normalized() * (1 if side < 0 else -1)
        # A ポーズで親指が前(-Y)を向くようにする
        return wrist, d, n, t

    def _hand(self, side):
        k = self.k
        wrist, d, n, t = self.hand_frame(side)
        curl = self.pose["R" if side < 0 else "L"].get("curl", 0.25)

        def pt(u, v, w=0.0):              # u: 指先方向, v: 親指側, w: 手のひら側
            return wrist + (d * u + t * v + n * w) * k

        parts = [tube("p", [pt(-0.012, 0), pt(0.010, 0.001), pt(0.033, 0.001), pt(0.052, 0.000)],
                      [v * k for v in (0.0135, 0.0215, 0.0245, 0.0205)],
                      rb=[v * k for v in (0.012, 0.0115, 0.0100, 0.0072)], up=t, segs=20)]
        for v, length, c in ((0.0165, 0.050, 0.8), (0.0055, 0.057, 1.0), (-0.0057, 0.054, 1.15),
                             (-0.0165, 0.043, 1.3)):
            a, pos, ang = [pt(0.038, v * 0.85)], pt(0.050, v), 0.0
            a.append(pos)
            for j, seg in enumerate((0.45, 0.32, 0.23)):
                ang += curl * c * (0.55 if j == 0 else 0.75)
                pos = pos + (d * math.cos(ang) + n * math.sin(ang) + t * (v * 3.0)) * (length * seg * k)
                a.append(pos)
            parts.append(tube("g", a, [r * k for r in (0.0070, 0.0064, 0.0059, 0.0055, 0.0047)],
                              up=t, segs=14, n=24))
        th = [pt(0.008, 0.012), pt(0.026, 0.028, 0.004), pt(0.045, 0.036, 0.008 + curl * 0.01),
              pt(0.060, 0.038, 0.012 + curl * 0.022)]
        parts.append(tube("th", th, [r * k for r in (0.0105, 0.0082, 0.0065, 0.0052)], up=d,
                          segs=14, n=24))
        return parts

    def _merge(self, parts, voxel):
        for o in bpy.context.scene.collection.all_objects:
            o.select_set(False)
        for o in parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        ob = parts[0]
        ob.data.remesh_voxel_size = voxel
        ob.data.remesh_voxel_adaptivity = 0.0
        bpy.ops.object.voxel_remesh()
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for _ in range(5):
            bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)
        k = self.k
        joint = [v for v in bm.verts if 0.68 * k < v.co.z < 0.90 * k and abs(v.co.x) < 0.2 * k]
        for _ in range(40):                              # 脚の付け根と股の段差をならす
            bmesh.ops.smooth_vert(bm, verts=joint, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)
        bm.to_mesh(ob.data)
        bm.free()
        mod = ob.modifiers.new("Dec", "DECIMATE")
        mod.ratio = 0.22
        bpy.ops.object.modifier_apply(modifier="Dec")
        ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
        ob.data.update()
        return ob

# ====================================================================
# 頭
# ====================================================================
# (高さ u(あご0..頭頂1), 半幅, 前Y, 後Y)  単位は頭の高さ
HEAD = [
    (0.000, 0.030, -0.305, -0.265), (0.035, 0.112, -0.338, -0.150), (0.090, 0.200, -0.352, -0.030),
    (0.160, 0.292, -0.362, 0.110), (0.240, 0.352, -0.370, 0.250), (0.330, 0.394, -0.370, 0.350),
    (0.430, 0.405, -0.368, 0.415), (0.550, 0.416, -0.385, 0.455), (0.680, 0.420, -0.392, 0.460),
    (0.800, 0.392, -0.360, 0.420), (0.900, 0.312, -0.280, 0.330), (0.965, 0.195, -0.170, 0.205),
    (1.000, 0.012, -0.010, 0.020),
]


class Head:
    """アニメ顔の頭 (小さいあご・ほぼ鼻なし) と耳。face は face_texture() の画像。

    属性: obj, center(房の向き計算に使う中心), h(頭の高さ)。
    surface(u, theta, off): 頭の表面の点。u: 0=あご..1=頭頂, theta: 0=正面,
    +=+X 側, π=後ろ。off: 表面からの浮き(m)。髪や髪飾りの位置決めに使う。
    """
    def __init__(self, body, face, name="Head"):
        self.body = body
        self.h = h = body.head_h
        self.z0 = body.chin_z
        us = [t[0] for t in HEAD]
        fine = np.linspace(0, 1, 201)
        ctrl = catmull([Vector((t[1], t[2], t[3])) for t in HEAD], 12 * (len(HEAD) - 1) + 1)
        uu = np.interp(np.arange(len(ctrl)) / 12, np.arange(len(us)), us)
        self._tab = [np.interp(fine, uu, [v[i] for v in ctrl]) for i in range(3)]
        self._fine = fine
        self.center = Vector((0, 0.02 * h, self.z0 + 0.55 * h))
        col = tuple(body.skin_rgb)
        shadow = (int(col[0] * 0.97), int(col[1] * 0.84), int(col[2] * 0.85))
        self.mat = toon(name + "Face", col, shadow, image=face, edge=-0.42, soft=0.06)

        nu, nt = 90, 96
        rings = []
        for i in range(nu):
            u = 0.5 - 0.5 * math.cos(math.pi * i / (nu - 1))
            u = 0.6 * u + 0.4 * i / (nu - 1)
            rings.append([self._raw(u, TAU * k / nt) for k in range(nt)])
        self.obj = loft(name, rings, self.mat)
        me = self.obj.data
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            front = poly.center.y < self.center.y + 0.02 * h
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                if front:
                    uv.data[li].uv = (v.x / (0.9 * h) + 0.5, (v.z - self.z0) / (0.9 * h))
                else:
                    uv.data[li].uv = (0.003, 0.003)
        self.obj["line"] = 0.0011 * body.hk
        self.ears = []
        for s in (-1, 1):
            pts = [self.surface(u, s * math.radians(96), off) for u, off in
                   ((0.27, -0.004), (0.33, 0.004), (0.42, 0.008), (0.47, -0.002))]
            e = tube("Ear", pts, [v * h for v in (0.02, 0.035, 0.05, 0.02)], body.skin,
                     rb=[v * h for v in (0.015, 0.022, 0.025, 0.012)], up=(0, 1, 0), segs=14)
            self.ears.append(e)

    def _raw(self, u, theta):
        h = self.h
        w, yf, yb = (float(np.interp(u, self._fine, t)) for t in self._tab)
        yc = yf + (yb - yf) * 0.56
        c, s = math.cos(theta), math.sin(theta)
        n = 2.25 if c > 0 else 2.05
        x = w * math.copysign(abs(s) ** (2 / n), s)
        y = yc - (yc - yf) * abs(c) ** (2 / n) if c > 0 else yc + (yb - yc) * abs(c) ** (2 / n)
        if c > 0:      # ごく小さな鼻
            y -= 0.016 * math.exp(-(x / 0.022) ** 2 - ((u - 0.275) / 0.028) ** 2)
        return Vector((x * h, y * h, self.z0 + u * h))

    def surface(self, u, theta, off=0.0):
        p = self._raw(u, theta)
        if off:
            uu = min(max(u, 0.01), 0.985)
            du = self._raw(min(uu + 0.008, 1), theta) - self._raw(uu - 0.008, theta)
            dt = self._raw(uu, theta + 0.02) - self._raw(uu, theta - 0.02)
            n = dt.cross(du).normalized()
            if n.dot(p - self.center) < 0:
                n = -n
            if u > 0.97:
                n = n.lerp(Vector((0, 0, 1)), (u - 0.97) / 0.03).normalized()
            p = p + n * off
        return p


# ====================================================================
# 髪
# ====================================================================
def hair_cap(head, mat, off=0.012, front=0.80, side=0.42, back=0.16, name="HairCap"):
    """頭を覆う下地の髪。front/side/back は各方向の生え際の高さ u。"""
    nt, nu = 96, 36
    rings = []
    for i in range(nu):
        ring = []
        for k in range(nt):
            th = TAU * k / nt
            a = abs(math.atan2(math.sin(th), math.cos(th)))
            low = float(np.interp(a, [0, 0.75, 1.25, 1.75, 2.3, math.pi],
                                  [front, front - 0.08, side + 0.12, side, back + 0.05, back]))
            u = low + (1 - low) * math.sin(i / (nu - 1) * math.pi / 2)
            ring.append(head.surface(min(u, 0.999), th, off * head.body.hk))
        rings.append(ring)
    ob = loft(name, rings, mat, cap=False)
    top = sum(rings[-1], Vector()) / nt + Vector((0, 0, 0.001))
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    c = bm.verts.new(top)
    last = bm.verts[(nu - 1) * nt:nu * nt]
    for k in range(nt):
        bm.faces.new((last[k], last[(k + 1) % nt], c)).smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    apply_solidify(ob, 0.004, -1.0)
    return ob


def strand(points, width, mat, center=None, thick=None, profile=None, n=36, segs=16,
           name="Strand", twist=0.0, wave=0.0, waves=1.5, phase=0.0, depth_wave=0.0,
           roll=0.0, streak=True):
    """先細りの髪の房。断面は平たいレンズ形で、平らな面が center の外を向く。

    points: 根元→毛先の制御点, width: 最大の半幅(m), thick: 半厚(省略時 width*0.46),
    profile: 長さ方向の幅の割合の列, twist: 毛先側のねじれ(rad)。
    wave: 毛先へ向けて大きくなる左右のうねりの幅(m), waves: うねりの回数,
    phase: うねりの位相, depth_wave: 前後方向のうねりの幅(m)。
    roll: 根元より先の断面を全体に回す角度(rad)。隣の房と向きを変えると板に見えにくい。
    streak: 太めの房の表面に毛の流れの影線を描く。
    """
    path = catmull([Vector(p) for p in points], n)
    if wave or depth_wave:
        src = [p.copy() for p in path]
        for i, p in enumerate(src):
            u = i / (n - 1)
            t = (src[min(i + 1, n - 1)] - src[max(i - 1, 0)]).normalized()
            front = Vector((0, 1, 0))
            lat = t.cross(front).normalized()
            env = max(0.0, u - 0.2) / 0.8
            a = TAU * waves * u + phase
            path[i] = p + lat * (wave * env * math.sin(a)) + front * (depth_wave * env * math.cos(a))
    profile = profile or [0.45, 0.85, 1.0, 0.92, 0.70, 0.38, 0.02]
    W = [max(0.0003, v) * width for v in catmull(profile, n)]
    T = thick if thick is not None else width * 0.46
    Th = [max(0.00025, v) * T for v in catmull(profile, n)]
    center = Vector(center) if center is not None else path[0] - Vector((0, 0.1, 0))
    rings, prev = [], None
    for i, p in enumerate(path):
        t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        out = p - Vector((center.x, center.y, min(p.z, center.z)))
        out = out - t * out.dot(t)
        if out.length < 1e-5:
            out = prev or t.orthogonal()
        out.normalize()
        if prev and prev.dot(out) < 0.0:
            out = -out
        prev = out
        side = t.cross(out).normalized()
        u = i / (n - 1)
        a = twist * u + roll * min(u / 0.35, 1.0)          # 根元は頭に沿わせる
        side, nrm = side * math.cos(a) + out * math.sin(a), out * math.cos(a) - side * math.sin(a)
        ring = []
        for k in range(segs):
            c, s = math.cos(TAU * k / segs), math.sin(TAU * k / segs)
            # 外側を丸く、内側を浅くした断面
            ring.append(p + side * (W[i] * c) + nrm * (Th[i] * s * (1.0 if s > 0 else 0.75)
                                                       - Th[i] * 0.55 * c * c))
        rings.append(ring)
    ob = loft(name, rings, mat)
    if streak and width >= 0.012 and "base_rgb" in mat:
        ob.data.materials.append(_shade(mat, "Streak", 0.6))
        for i, poly in enumerate(ob.data.polygons[:(n - 1) * segs]):
            row, k = divmod(i, segs)
            u = row / (n - 1)
            # 外側の面の片寄った位置に1本。中ほどから始めて毛先の手前で消す
            if k == segs // 8 * 2 - 1 - segs // 16 and 0.32 < u < 0.90:
                poly.material_index = 1
    return ob


# ====================================================================
# 衣装の部品
# ====================================================================
def skin_layer(body, name, mat, z_bottom, z_top, off=0.0022, x_max=None):
    """素体の表面そのものを少し外へ膨らませた服 (靴下・タイツ・水着・インナー用)。

    z_bottom〜z_top (基準高さ) の範囲を切り出す。体型がどう変わっても食い込まない。
    x_max: この |x| (基準単位) より外 (腕や手) を除く。省略時は脚の外側まで。
    前腕と手は、体の近くに置いたポーズでも切り出さない。
    """
    k = body.k
    if x_max is None:
        x_max = max(t[1] + t[3] for t in body.leg) + 0.012
    bm = bmesh.new()
    bm.from_mesh(body.obj.data)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * (off * k)
    for z, no in ((z_bottom, -1), (z_top, 1)):
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z * k), plane_no=(0, 0, no),
                               clear_outer=True)
    for sx in (-1, 1):                       # 切り口がまっすぐになるよう先に面を割る
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx * x_max * k, 0, 0), plane_no=(1, 0, 0))
    arm = _forearm_test(body, (off + 0.005) * k)
    doomed = [f for f in bm.faces
              if abs(f.calc_center_median().x) > x_max * k or arm(f.calc_center_median())]
    bmesh.ops.delete(bm, context="FACES", geom=doomed)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat)
    for poly in me.polygons:
        poly.material_index = 0
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _forearm_test(body, margin):
    """点が前腕か手の表面 (余裕 margin) にあるかを返す関数。"""
    k = body.k
    capsules = []                                        # (始点, 終点, 半径)
    for side in (-1, 1):
        ts = (1.0, 1.25, 1.5, 1.75, 2.0)
        for t0, t1 in zip(ts, ts[1:]):
            r = max(body.arm_radius(t0), body.arm_radius(t1))
            capsules.append((body.arm_point(side, t0)[0], body.arm_point(side, t1)[0], r))
        wrist, d, _, _ = body.hand_frame(side)
        capsules.append((wrist, wrist + d * (0.095 * k), 0.040 * k))

    def test(p):
        for a, b, r in capsules:
            ab = b - a
            t = min(max((p - a).dot(ab) / ab.length_squared, 0.0), 1.0)
            if (p - a - ab * t).length < r + margin:
                return True
        return False

    return test


def frill(path, down, mat, length=0.03, waves=20, amp=0.008, normal=None, closed=False,
          thick=0.0022, scallop=0.14, name="Frill"):
    """path に沿ったフリル(波打つ帯)。

    down: 帯が伸びる向き。ベクトル1つ、または path の点ごとの列。
    normal: 波の向き(省略時は down と進行方向の外積)。closed: 輪にする。
    """
    m = len(path)
    pts = [Vector(p) for p in path]
    downs = [Vector(d) for d in down] if isinstance(down, list) else [Vector(down)] * m
    norms = ([Vector(v) for v in normal] if isinstance(normal, list)
             else [Vector(normal)] * m if normal is not None else None)
    if closed:
        pts, downs = pts + pts[:1], downs + downs[:1]
        norms = norms + norms[:1] if norms else None
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + (b - a).length)
    n = max(int(waves * 10), 24)

    def at(arr, s):
        i = max(0, min(int(np.searchsorted(cum, s)) - 1, len(arr) - 2))
        f = (s - cum[i]) / max(cum[i + 1] - cum[i], 1e-9)
        return arr[i].lerp(arr[i + 1], f)

    cols, rows = [], 6
    count = n if closed else n + 1
    for k in range(count):
        s = cum[-1] * k / n
        p, d = at(pts, s), at(downs, s).normalized()
        if norms:
            nr = at(norms, s).normalized()
        else:
            tg = at(pts, min(s + cum[-1] / n, cum[-1])) - at(pts, max(s - cum[-1] / n, 0))
            nr = tg.cross(d).normalized()
        ph = TAU * waves * k / n
        col = []
        for j in range(rows):
            v = j / (rows - 1)
            ext = length * v * (1 + scallop * (abs(math.sin(ph / 2)) - 0.5) * 2 * v)
            col.append(p + d * ext + nr * (amp * math.sin(ph) * v ** 0.8))
        cols.append(col)
    ob = loft(name, cols + (cols[:1] if closed else []), mat, cap=False, closed=False)
    if closed:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()
    apply_solidify(ob, thick)
    ob["line"] = 0.0008
    return ob


def ribbon(points, width, mat, normal=(0, -1, 0), thick=0.0012, notch=True, n=20, name="Ribbon"):
    """平たいリボン(垂れ)。normal は面の向き。notch で先をV字に切る。"""
    path = catmull([Vector(p) for p in points], n)
    W = catmull(list(width), n) if hasattr(width, "__len__") else [width] * n
    nr = Vector(normal).normalized()
    cols = []
    for i, p in enumerate(path):
        t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = t.cross(nr).normalized()
        row = []
        for j in range(7):
            v = j / 6 * 2 - 1
            q = p + side * (v * W[i])
            if notch and i == n - 1:
                q -= t * ((1 - abs(v)) * W[i] * 0.9)
            row.append(q)
        cols.append(row)
    ob = loft(name, cols, mat, cap=False, closed=False)
    apply_solidify(ob, thick)
    ob["line"] = 0.0008
    return ob


def bow(pos, size, mat, normal=(0, -1, 0), up=(0, 0, 1), tails=True, tail_len=1.0, knot=None,
        name="Bow"):
    """蝶結びリボン。size は片側の輪の長さ(m)、knot は結び目の材質。"""
    pos = Vector(pos)
    nr = Vector(normal).normalized()
    up = Vector(up)
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    fold = _shade(mat, "Crease")
    out = []
    for s in (-1, 1):
        rings = []
        for i in range(16):
            u = i / 15
            x = size * u
            hh = size * (0.10 + 0.40 * math.sin(min(u, 0.999) * math.pi * 0.70) ** 0.9)
            tt = size * (0.07 + 0.10 * math.sin(math.pi * u))
            if u > 0.86:                       # 先を丸める
                f = math.sqrt(max(0.02, 1 - ((u - 0.86) / 0.14) ** 2))
                hh *= f
                tt *= f
            c = pos + rt * (s * x) + up * (size * 0.10 * u)
            ring = []
            for k in range(24):
                a = TAU * k / 24
                # しわの影の面が先細りになるように、隣の頂点を溝へ寄せる
                near = {1: 2, 23: 22, 11: 10, 13: 14}.get(k)
                if near is not None:
                    a += TAU * (near - k) / 24 * min(1.0, u / 0.66)
                # 結び目から扇状に伸びる2本のしわ (30度と-30度の位置をへこませる)
                groove = math.exp(-((abs(math.sin(a)) - 0.5) / 0.16) ** 2)
                pinch = 1 - 0.7 * groove * max(0.0, 1 - u / 0.75)
                ring.append(c + up * (hh * math.sin(a)) + nr * (tt * math.cos(a) * pinch))
            rings.append(ring)
        ob = loft(name, rings, mat)
        ob.data.materials.append(fold)
        for i, poly in enumerate(ob.data.polygons[:15 * 24]):
            row, k = divmod(i, 24)
            # 正面と背面の溝に影色。先へ行くほど細くなって消える
            if k in (1, 10, 13, 22) and row < 10:
                poly.material_index = 1
        out.append(ob)
    if tails:
        for s in (-1, 1):
            out.append(ribbon([pos - nr * size * 0.02,
                               pos + rt * (s * size * 0.30) - up * (size * 0.55 * tail_len) + nr * size * 0.06,
                               pos + rt * (s * size * 0.55) - up * (size * 1.25 * tail_len) + nr * size * 0.04],
                              [size * 0.12, size * 0.20, size * 0.25], mat, normal=nr))
    out.append(tube(name + "Knot", [pos - up * size * 0.19, pos + up * size * 0.19],
                    size * 0.17, knot or mat, rb=size * 0.20, up=rt, segs=16))
    return out


def heart(pos, size, mat, normal=(0, -1, 0), up=(0, 0, 1), depth=0.35, name="Heart"):
    """ふくらんだハート。size は半幅(m)。"""
    pos, nr = Vector(pos), Vector(normal).normalized()
    up = Vector(up)
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    base = _heart2d(0, 0.12, 1.0, 48)
    rings = []
    for a in np.linspace(-math.pi / 2 * 0.93, math.pi / 2 * 0.93, 9):
        s, d = math.cos(a) ** 0.6, math.sin(a) * depth
        rings.append([pos + (rt * (x * s) + up * (z * s) + nr * d) * size for x, z in base])
    ob = loft(name, rings, mat)
    ob["line"] = 0.0007
    return ob


# ====================================================================
# 撮影 / 出力
# ====================================================================
VIEWS = {"front": 0, "angle": 35, "side": 90, "back": 180}


def bounds(objects=None):
    objs = objects or [o for o in bpy.context.scene.collection.all_objects
                       if o.type == "MESH" and not o.hide_render
                       and not all(c.hide_render for c in o.users_collection)]
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def shoot(path, view="front", size=(900, 1350), target=None, frame=None, bg=(252, 232, 239),
          elev=3.0, lens=110):
    """輪郭線を付けた状態で撮影する。

    view: "front" | "angle" | "side" | "back" または角度(度, +はキャラの左側へ回る)。
    target: 注視点, frame: 画面の縦に収める長さ(m)。省略時は全身を収める。
    顔の寄り: shoot(p, "front", (1000,1000), target=head.center, frame=0.34)
    """
    sc = bpy.context.scene
    lo, hi = bounds()
    if target is None:
        target = Vector(((lo.x + hi.x) / 2, 0, (lo.z + hi.z) / 2))
    if frame is None:
        asp = size[1] / size[0]
        width = max(abs(lo.x - target.x), abs(hi.x - target.x),
                    abs(lo.y - target.y), abs(hi.y - target.y)) * 2
        frame = max(hi.z - lo.z, width * asp) * 1.06
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36
    dist = frame * lens / 36
    az = math.radians(VIEWS.get(view, view) if isinstance(view, str) else view)
    el = math.radians(elev)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    if not w.node_tree:
        w.use_nodes = True
    node = w.node_tree.nodes["Background"]
    node.inputs["Color"].default_value = (*lin(bg), 1)
    node.inputs["Strength"].default_value = 1.0
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)


def export_glb(path, objects=None):
    """GLB に書き出す。トゥーン材質は色/テクスチャだけの PBR に置き換え、輪郭線は外す。"""
    objs = objects or [o for o in bpy.context.scene.collection.all_objects
                       if o.type == "MESH" and not all(c.hide_render for c in o.users_collection)]
    cache, saved, hidden = {}, [], []

    def pbr(m):
        if m.name not in cache:
            p = bpy.data.materials.new(m.name + "_glb")
            if not p.node_tree:
                p.use_nodes = True
            b = p.node_tree.nodes["Principled BSDF"]
            b.inputs["Roughness"].default_value = 0.95
            b.inputs["Specular IOR Level"].default_value = 0.0
            b.inputs["Base Color"].default_value = (*lin(m.get("base_rgb", (200, 200, 200))), 1)
            tex = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"), None)
            if tex:
                t = p.node_tree.nodes.new("ShaderNodeTexImage")
                t.image = tex.image
                p.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
            cache[m.name] = p
        return cache[m.name]

    for o in bpy.context.scene.collection.all_objects:
        o.select_set(o in objs)
    for o in objs:
        if "Outline" in o.modifiers:
            mod = o.modifiers["Outline"]
            hidden.append((mod, mod.show_viewport, mod.show_render))
            mod.show_viewport = mod.show_render = False
        mats = list(o.data.materials)
        saved.append((o, mats))
        for i, m in enumerate(mats):
            if not m.name.startswith("Line_"):
                o.data.materials[i] = pbr(m)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(path), export_format="GLB",
                              use_selection=True, export_apply=True)
    for o, mats in saved:
        for i, m in enumerate(mats):
            o.data.materials[i] = m
    for mod, v, r in hidden:
        mod.show_viewport, mod.show_render = v, r
    for p in cache.values():
        bpy.data.materials.remove(p)


def check(objects=None):
    """非多様体辺の数を返す (モディファイア適用後・輪郭線を除く)。{名前: 数}。"""
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for o in objects or [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]:
        mod = o.modifiers.get("Outline")
        shown = mod.show_viewport if mod else False
        if shown:
            mod.show_viewport = False
            dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(me)
        bad = sum(not e.is_manifold for e in bm.edges)
        bm.free()
        ev.to_mesh_clear()
        if shown:
            mod.show_viewport = True
        if bad:
            out[o.name] = bad
    return out


# ====================================================================
# グループ / 着せ替え / 貫通検査
# ====================================================================
OUTFITS = {}        # 名前 -> build(body)


@contextlib.contextmanager
def group(name):
    """この with 内で作ったオブジェクトをコレクション name にまとめる。"""
    root = bpy.context.scene.collection
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in root.children:
        root.children.link(col)
    before = set(root.objects)
    yield col
    for ob in [o for o in root.objects if o not in before]:
        col.objects.link(ob)
        root.objects.unlink(ob)


def show_group(name, visible=True):
    col = bpy.data.collections.get(name)
    if col:
        col.hide_render = col.hide_viewport = not visible


def register_outfit(name, build):
    """衣装を登録する。build(body) は服のオブジェクトを作る関数。"""
    OUTFITS[name] = build


def wear(body, name):
    """衣装 name を着せる。未作成なら作る (輪郭線も付ける)。他の衣装は非表示にする。"""
    for other in [c.name for c in bpy.data.collections if c.name.startswith("Outfit_")]:
        show_group(other, False)
    cname = "Outfit_" + name
    if not bpy.data.collections.get(cname):
        with group(cname) as col:
            OUTFITS[name](body)
        for ob in col.objects:
            _outline_default(ob)
    show_group(cname, True)
    return bpy.data.collections[cname]


def undress(name=None, delete=False):
    """衣装を脱ぐ (name 省略で全部)。delete=True ならオブジェクトごと消す。"""
    names = ["Outfit_" + name] if name else [c.name for c in bpy.data.collections
                                             if c.name.startswith("Outfit_")]
    for cname in names:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        if delete:
            for ob in list(col.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.collections.remove(col)
        else:
            show_group(cname, False)


def _outline_default(ob):
    if ob.type != "MESH" or "Outline" in ob.modifiers or not ob.data.materials:
        return
    col = ob.get("line_color")
    if col is None:
        rgb = ob.data.materials[0].get("base_rgb", (200, 200, 200))
        col = (rgb[0] * 0.45, rgb[1] * 0.34, rgb[2] * 0.48)
    w = ob.get("line", 0.0012)
    if w > 0:
        outline(ob, w, tuple(int(v) for v in col))


def _mesh_data(objects):
    """モディファイア適用後(輪郭線を除く)の頂点と面。"""
    mods = [o.modifiers["Outline"] for o in objects if "Outline" in o.modifiers]
    state = [m.show_viewport for m in mods]
    for m in mods:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objects:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        n = len(verts)
        verts += [v.co.copy() for v in me.vertices]
        polys += [[n + i for i in p.vertices] for p in me.polygons]
        ev.to_mesh_clear()
    for m, v in zip(mods, state):
        m.show_viewport = v
    return verts, polys


def penetration(body, garments, tol=0.0015):
    """素体が服を突き抜けている量を数える。{"inside": 服の頂点で素体に潜った数,
    "poke": 胴と脚で服の外に出た素体の頂点数, "covered": 調べた素体の頂点数}。

    poke は、胴や脚の軸から外向きに見て、素体の頂点より内側にしか服が無い点。
    inside は肩の袖ぐり (腕が服を通り抜ける所) を数えない。
    """
    bverts, bpolys = _mesh_data([body.obj])
    gverts, gpolys = _mesh_data(garments)
    B = BVHTree.FromPolygons(bverts, bpolys)
    G = BVHTree.FromPolygons(gverts, gpolys)
    inside = 0
    for v in gverts:
        loc, nr, _, dist = B.find_nearest(v)
        if loc.z > 1.09 * body.k and abs(loc.x) > 0.070 * body.params.shoulder * body.k \
                and loc.z < 1.22 * body.k:
            continue                                 # 袖ぐり
        if tol < dist < 0.05 and (v - loc).dot(nr) < 0:
            inside += 1
    k = body.k
    zs = [t[0] for t in body.leg][::-1]
    lx = [t[1] for t in body.leg][::-1]
    ly = [t[2] for t in body.leg][::-1]
    poke = covered = 0
    for v in bverts:
        z = v.z / k
        if 0.90 <= z <= 1.12:                        # 胴
            if abs(v.x / k) > body.section(z)[0] - 0.008:
                continue
            axis = Vector((0, 0, v.z))
        elif 0.10 <= z <= 0.66:                      # 脚
            x = float(np.interp(z, zs, lx)) * k
            axis = Vector((math.copysign(x, v.x), float(np.interp(z, zs, ly)) * k, v.z))
        else:
            continue
        d = v - axis
        d.z = 0
        if d.length < 1e-5:
            continue
        dn = d.normalized()
        origin, far = axis, -1.0
        for _ in range(12):                          # いちばん外側の服までの距離
            hit = G.ray_cast(origin, dn, 0.5)
            if hit[0] is None:
                break
            far = (hit[0] - axis).length
            origin = hit[0] + dn * 1e-5
        if far < 0:
            continue                                 # 服が無い所は対象外
        covered += 1
        if far < d.length - tol:
            poke += 1
    return {"inside": inside, "poke": poke, "covered": covered}


def side_by_side(paths, out):
    """同じ高さの画像を横に並べて保存する。"""
    arrs = []
    for p in paths:
        im = bpy.data.images.load(os.path.abspath(p))
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        arrs.append(a.reshape(h, w, 4))
        bpy.data.images.remove(im)
    a = np.concatenate(arrs, axis=1)
    im = bpy.data.images.new("sbs", a.shape[1], a.shape[0], alpha=True)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw = os.path.abspath(out)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


# ====================================================================
# Blender の画面 (アドオンとして入れた場合)
# ====================================================================
class MMD_OT_add_body(bpy.types.Operator):
    """体型を指定して素体(頭つき)を追加する"""
    bl_idname = "mmd.add_body"
    bl_label = "MMD 素体を追加"
    bl_options = {"REGISTER", "UNDO"}

    # soft_min/soft_max はドラッグの範囲。数値を打てばその外も指定できる。
    __annotations__ = {k: bpy.props.FloatProperty(
        name=label, default=d, min=lo, soft_min=d * 0.7, soft_max=d * 1.4,
        **({"max": HEAD_MAX} if k == "head" else {}))
        for k, (label, d, lo) in PARAM_SPEC.items()}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        name, i = "Body", 1
        while bpy.data.objects.get(name):
            i += 1
            name = f"Body{i}"
        col = context.scene.collection
        before = set(col.all_objects)
        context.view_layer.active_layer_collection = context.view_layer.layer_collection
        body = Body(BodyParams(**{k: getattr(self, k) for k in PARAM_SPEC}), name=name)
        face = face_texture(name + "FaceTex", mouth="smile", highlight=None)
        head = Head(body, face, name=name + "Head")
        new = [o for o in col.all_objects if o not in before]
        for o in new:
            outline(o, o.get("line", 0.0012))
            o.modifiers["Outline"].show_viewport = False    # レンダー時だけ線を出す
            if o is not body.obj:
                o.parent = body.obj
        for o in context.selected_objects:
            o.select_set(False)
        body.obj.select_set(True)
        context.view_layer.objects.active = body.obj
        body.obj.location = context.scene.cursor.location
        return {"FINISHED"}


class MMD_OT_load_outfits(bpy.types.Operator):
    """register_outfit() を呼ぶ衣装スクリプト(.py)を読み込む"""
    bl_idname = "mmd.load_outfits"
    bl_label = "衣装ファイルを読み込む"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        import importlib.util
        import sys
        sys.modules.setdefault("mmd_base", sys.modules[__name__])
        path = bpy.path.abspath(self.filepath)
        spec = importlib.util.spec_from_file_location(
            os.path.splitext(os.path.basename(path))[0], path)
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        return {"FINISHED"}


def _outfit_items(self, context):
    _outfit_items.cache = [(n, n, "") for n in OUTFITS] or [("NONE", "(衣装なし)", "")]
    return _outfit_items.cache


def _active_body(context):
    ob = context.active_object
    while ob and "mmd_body" not in ob:
        ob = ob.parent
    return ob or next((o for o in context.scene.objects if "mmd_body" in o), None)


class MMD_OT_wear(bpy.types.Operator):
    """選んだ素体に衣装を着せる"""
    bl_idname = "mmd.wear"
    bl_label = "衣装を着せる"
    bl_options = {"REGISTER", "UNDO"}
    outfit: bpy.props.EnumProperty(name="衣装", items=_outfit_items)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_body(context) is not None

    def execute(self, context):
        if self.outfit not in OUTFITS:
            self.report({"ERROR"}, "衣装が読み込まれていません")
            return {"CANCELLED"}
        wear(Body.from_object(_active_body(context)), self.outfit)
        return {"FINISHED"}


class MMD_OT_undress(bpy.types.Operator):
    """衣装を外す (非表示。「削除」を入れると消す)"""
    bl_idname = "mmd.undress"
    bl_label = "衣装を外す"
    bl_options = {"REGISTER", "UNDO"}
    delete: bpy.props.BoolProperty(name="削除", default=False)

    def execute(self, context):
        undress(delete=self.delete)
        return {"FINISHED"}


class MMD_PT_panel(bpy.types.Panel):
    bl_label = "MMD 素体"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD"

    def draw(self, context):
        col = self.layout.column()
        col.operator("mmd.add_body")
        col.separator()
        col.operator("mmd.load_outfits")
        col.operator_menu_enum("mmd.wear", "outfit", text="衣装を着せる")
        col.operator("mmd.undress")
        cols = [c for c in bpy.data.collections if c.name.startswith(("Outfit_", "Hair", "Acc"))]
        if cols:
            col.separator()
        for c in cols:
            col.prop(c, "hide_viewport", text=c.name, invert_checkbox=True, toggle=True)


_CLASSES = (MMD_OT_add_body, MMD_OT_load_outfits, MMD_OT_wear, MMD_OT_undress, MMD_PT_panel)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)
