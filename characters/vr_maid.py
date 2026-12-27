"""CC0 VRoid 素体を改造して猫耳メイドの女の子を作る。
素体: bases/Victoria_Rubin.vrm (顔・体・服) + bases/HairSample_Female.vrm (ツインテール・猫耳)
      + bases/Sendagaya_Shino.vrm (後ろの長い髪)
実行: blender -b --factory-startup --python-exit-code 1 --python vr_maid.py -- [--quick]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, os, sys, shutil, tempfile, random
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("MAID_OUT") or os.path.join(ROOT, "output", "vr_maid")
# 目の形: a=つり目寄り (従来) / b=丸いたれ目 / c=b に大きい瞳と光
EYE = os.environ.get("MAID_EYE", "a")
# 素顔モード: "1" = Victoria_Rubin / "4" = Sendagaya_Shino の顔を形を変えずに使う (変えるのは色だけ)。空なら従来の改造顔
RAW = os.environ.get("MAID_FACE", "")
RAW_OWNER = {"1": "Victoria_Rubin", "4": "Sendagaya_Shino"}.get(RAW)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS
random.seed(7)

LIGHT = Vector((0.55, 0.62, 0.55)).normalized()
SOCK_Z = 0.712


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
    grad = ramp(yy, [(1068, (214, 104, 150)), (1180, (244, 132, 174)), (1500, (255, 158, 194)), (1750, (255, 188, 212))])
    shade = (1 - 0.3 * np.clip((0.45 - pleat) * 3, 0, 1) * np.clip((yy - 1100) / 300, 0, 1))[..., None]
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
    deco = fr & (hue > 18) & (hue < 55) & (sat > 0.3)  # 裾の金飾り
    a[..., :3][deco] = (0.97, 0.94, 0.98)
    a[..., 3][deco & (yy > 1850)] = 0.0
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


def paint_face(a):
    """目のくぼみの描き込みと目の下の赤茶色を周囲の肌色で埋め、頬紅は下に淡く描き直す"""
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    mask = np.zeros((h, w), bool)
    for cx in (355, 669):
        mask |= (((xx - cx) / 118.0) ** 2 + ((yy - 585) / 92.0) ** 2 < 1) & (yy > 548)
    skin = np.median(a[int(690 * s):int(720 * s), int(480 * s):int(545 * s), :3].reshape(-1, 3), axis=0)
    rgb = a[..., :3].copy()
    rgb[mask] = skin
    for _ in range(1500):  # 周囲の色を内側へ拡散
        avg = (np.roll(rgb, 1, 0) + np.roll(rgb, -1, 0) + np.roll(rgb, 1, 1) + np.roll(rgb, -1, 1)) / 4
        rgb[mask] = avg[mask]
    # 縁に残る暗さは肌色を下限にして持ち上げる
    near = np.zeros((h, w), np.float32)
    for cx in (355, 669):
        r = np.sqrt(((xx - cx) / 150.0) ** 2 + ((yy - 600) / 110.0) ** 2)
        near = np.maximum(near, np.clip((1.15 - r) / 0.35, 0, 1) * np.clip((yy - 545) / 25, 0, 1))
    rgb = rgb + (np.maximum(rgb, skin) - rgb) * near[..., None]
    for cx in (325, 699):
        r = ((xx - cx) / 62.0) ** 2 + ((yy - 668) / 26.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.5 * 0.55)[..., None]
        rgb = rgb * (1 - k) + np.array([1.0, 0.70, 0.73], np.float32) * k
    a[..., :3] = rgb
    return a


def paint_eyeline(a):
    """下まぶた側の帯を消す (目の下の影に見えるため)"""
    a = a.copy()
    h = a.shape[0]
    a[int(h * 119 / 256):, :, 3] = 0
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
        if EYE == "c":
            for hx, hy, rx, ry in ((cx - 34, 222, 30, 36), (cx + 34, 286, 12, 12), (cx + 20, 305, 6, 6)):
                dot = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1
                a[..., :3][dot & (a[..., 3] > 0.5)] = (1.0, 1.0, 1.0)
    return a


def paint_hair(a):
    a = a.copy()
    h, w = a.shape[:2]
    lum = luma(a)
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 99.5)
    t = np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1)
    v = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    root = ramp(t, [(0, (180, 134, 216)), (0.35, (214, 168, 238)), (0.7, (238, 204, 250)), (1, (254, 240, 255))])
    mid = ramp(t, [(0, (192, 146, 224)), (0.35, (224, 182, 244)), (0.7, (244, 214, 252)), (1, (255, 246, 255))])
    tip = ramp(t, [(0, (158, 156, 228)), (0.35, (188, 188, 244)), (0.7, (218, 218, 252)), (1, (244, 245, 255))])
    k1 = np.clip((v - 0.15) / 0.3, 0, 1)[..., None]
    k2 = np.clip((v - 0.6) / 0.35, 0, 1)[..., None]
    a[..., :3] = (root * (1 - k1) + mid * k1) * (1 - k2) + tip * k2
    return a


# ---------------------------------------------------------------- マテリアル
def toon(name, img=None, color=None, tint=(1, 1, 1), alpha="CLIP", shadow=(0.70, 0.56, 0.74),
         ao=0.0, rim=0.0, hair_z=None, outline=False, gloss=0.0, cull=False,
         lit_range=(0.0, 0.45), sock=None, neck=None):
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
        col = mix(1.0, base, (0.22, 0.11, 0.22), "MULTIPLY")
    else:
        dot = N("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        L(geo.outputs["Normal"], dot.inputs[0])
        dot.inputs[1].default_value = LIGHT
        lit = smooth(dot.outputs["Value"], *lit_range)
        if ao:
            an = N("ShaderNodeAmbientOcclusion")
            an.inputs["Distance"].default_value = ao
            an.samples = 8
            lit = math_("MINIMUM", lit, smooth(an.outputs["AO"], 0.3, 0.75))
        col = mix(lit, mix(1.0, base, shadow, "MULTIPLY"), base)
        if sock is not None:
            # 脚の素の高さ (rest_z) より下を靴下にする。UV に依らないので縁がまっすぐになる
            at = N("ShaderNodeAttribute")
            at.attribute_name = "rest_z"
            white_ = lin((255, 251, 253))
            sc_ = mix(lit, mix(1.0, white_, lin((212, 196, 232)), "MULTIPLY"), white_)
            col = mix(math_("LESS_THAN", at.outputs["Fac"], sock), col, sc_)
            # 口ゴムの細い帯
            band = math_("MULTIPLY", math_("LESS_THAN", at.outputs["Fac"], sock),
                         math_("GREATER_THAN", at.outputs["Fac"], sock - 0.011))
            col = mix(band, col, mix(lit, lin((182, 160, 212)), lin((232, 214, 244))))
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
    if neck is not None and not outline:
        # あご下の影: 顔と首の境目を出す
        at = N("ShaderNodeAttribute")
        at.attribute_name = "rest_z"
        f = smooth(at.outputs["Fac"], neck - 0.034, neck - 0.012)
        col = mix(f, col, mix(1.0, col, lin((236, 188, 190)), "MULTIPLY"))
    if outline and sock is not None:
        at = N("ShaderNodeAttribute")
        at.attribute_name = "rest_z"
        col = mix(math_("LESS_THAN", at.outputs["Fac"], sock), col, lin((132, 104, 148)))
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


def chin_z(face):
    """顔の肌のいちばん下 (あご先) の高さ。"""
    idx = {i for i, m in enumerate(face.data.materials) if "Face_00" in m.name or "Face_00_SKIN" in m.name}
    return min(face.data.vertices[v].co.z for p in face.data.polygons if p.material_index in idx
               for v in p.vertices if abs(face.data.vertices[v].co.x) < 0.012)


def shape_jaw(face):
    """顔の輪郭を片側 2 回折れにする: こめかみ→(口の高さで折れ)→あご先へ直線→あご先。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    base = [k.co.copy() for k in keys[0].data]
    skin = {v for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    z0 = chin_z(face)
    # 今の輪郭の半幅は、肌の辺を高さで切った交点から測る (頂点を区切って測ると段ができる)
    zs = np.arange(0.0, 0.1011, 0.002)
    edges = [(a, b) for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name
             for a, b in p.edge_keys]

    def width(z):
        best = 0.012
        for a, b in edges:
            p, q = base[a], base[b]
            if (p.z - z) * (q.z - z) <= 0 and p.z != q.z:
                u = (z - p.z) / (q.z - p.z)
                best = max(best, abs(p.x + (q.x - p.x) * u))
        return best

    now = [width(z0 + max(z, 0.001)) for z in zs]
    # (あご先からの高さ, 半幅)。折れ目はこの点の並び
    # 角で折らない。あご先は丸く幅を持たせ、頬の下がふくらんだまま口の高さへ曲がっていく
    want_z = [-0.004, 0.0, 0.003, 0.008, 0.016, 0.026, 0.038, 0.052, 0.070, 0.092, 0.101]
    want_w = [0.005, 0.009, 0.017, 0.029, 0.048, 0.064, 0.078, 0.090, 0.101,
              float(np.interp(0.092, zs, now)), float(now[-1])]
    fine = np.arange(-0.012, 0.112, 0.001)
    k_ = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2)
    curve = np.convolve(np.pad(np.interp(fine, want_z, want_w), 6, mode="edge"), k_ / k_.sum(), mode="valid")
    for i in range(len(base)):
        co = base[i]
        h = co.z - z0
        if not -0.004 < h < 0.092:
            continue
        w = float(np.interp(h, zs, now))
        t = min(max((abs(co.x) / w - 0.22) / 0.70, 0.0), 1.0)
        t = t * t * (3 - 2 * t)
        ratio = float(np.interp(h, fine, curve)) / w
        dx = co.x * (ratio - 1) * t
        for k in keys:
            k.data[i].co.x += dx
    # 頬からあごの面をならす (段や凹みを消す)。全シェイプキーに同じ移動量を足す
    nb = {i: set() for i in skin}
    for a, b in edges:
        nb[a].add(b)
        nb[b].add(a)
    region = [i for i in skin if -0.004 < base[i].z - z0 < 0.085 and abs(base[i].x) > 0.022 and nb[i]]
    before = {i: keys[0].data[i].co.copy() for i in skin}
    cur = {i: c.copy() for i, c in before.items()}
    for it in range(24):
        f = 0.55 if it % 2 == 0 else -0.57      # Taubin: 縮ませずにならす
        new = {i: cur[i] + (sum((cur[j] for j in nb[i]), Vector()) / len(nb[i]) - cur[i]) * f for i in region}
        cur.update(new)
    for i in region:
        d = cur[i] - before[i]
        for k in keys:
            k.data[i].co += d
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


def open_side_hair(hair, face):
    """目より下の横髪を外へ逃がし、頬の丸みが隠れないようにする。"""
    z0 = chin_z(face)
    for v in hair.data.vertices:
        co = v.co
        if co.y <= 0.0 or not 0.035 < abs(co.x) < 0.13 or co.z > z0 + 0.085:
            continue
        t = min((z0 + 0.085 - co.z) / 0.045, 1.0)
        co.x += math.copysign(0.022 * t * t * (3 - 2 * t), co.x)


def add_jawline(face, thickness, arm=None):
    """口より下のあごと頬の輪郭線。顔の複製から下側の肌だけ残して外へ押し出し、裏面だけ描く。
    顔本体に Solidify を掛けると厚み 0 の面が重なって目の周りが壊れるので、別オブジェクトにする。"""
    z0 = chin_z(face)
    idx = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
    ob = face.copy()
    ob.data = face.data.copy()
    ob.name = "Jawline"
    bpy.context.scene.collection.objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in idx
                                               or f.calc_center_median().z > z0 + 0.072])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.to_mesh(ob.data)
    bm.free()
    me = ob.data
    push = [v.normal * thickness for v in me.vertices]
    for k in me.shape_keys.key_blocks:
        for i, d in enumerate(push):
            k.data[i].co += d
    me.flip_normals()
    line = toon("jawline", color=lin((168, 104, 104)), outline=True)
    me.materials.clear()
    me.materials.append(line)
    for p in me.polygons:
        p.material_index = 0
    return ob


MOUTH_SHRINK = 0.24


def shape_mouth(face, shrink=0.30, lift=0.14):
    """口を小さくし、口からあご先までを詰める (全シェイプキーに同じ変形)。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    base = [k.co.copy() for k in keys[0].data]
    mouth = {v for p in me.polygons if "Mouth" in me.materials[p.material_index].name for v in p.vertices}
    mz = float(np.median([base[i].z for i in mouth]))
    front = max(base[i].y for i in range(len(base)) if abs(base[i].x) < 0.01 and abs(base[i].z - mz) < 0.006)
    z0 = chin_z(face)
    for i, co in enumerate(base):
        r2 = (co.x / 0.030) ** 2 + ((co.z - mz) / 0.018) ** 2
        near = math.exp(-r2 * r2) * min(max((co.y - front + 0.045) / 0.02, 0.0), 1.0)
        dx = -co.x * shrink * near
        t = min(max((mz - co.z) / (mz - z0), 0.0), 1.0) if z0 - 0.004 < co.z < mz else 0.0
        dz = (mz - co.z) * lift * t
        for k in keys:
            k.data[i].co.x += dx
            k.data[i].co.z += dz
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


LASH_TEX = {}


def add_lashes(face):
    """上まぶたの縁に沿って、先の細いまつ毛の房を立てる。表情キーは根元の頂点の動きを写す。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    base = [k.co.copy() for k in keys[0].data]
    # まつ毛と目の線の「絵が描かれている場所」を面上で拾う (頂点だけだと二重の線に根元が付く)
    uv = me.uv_layers.active.data
    pts = []   # (位置, 近い頂点)
    grid = [(i / 8, j / 8) for i in range(9) for j in range(9 - i)]
    me.calc_loop_triangles()
    cache = {}
    for tri in me.loop_triangles:
        img = LASH_TEX.get(tri.material_index)
        if img is None:
            continue
        if tri.material_index not in cache:
            cache[tri.material_index] = get_px(img)[..., 3]
        al = cache[tri.material_index]
        h, w = al.shape
        for u_, v_ in grid:
            bc = (1 - u_ - v_, u_, v_)
            tc = [sum(uv[l].uv[k] * c for l, c in zip(tri.loops, bc)) for k in (0, 1)]
            if al[int((1 - tc[1] % 1) * (h - 1)), int(tc[0] % 1 * (w - 1))] < 0.6:
                continue
            p = sum((base[i] * c for i, c in zip(tri.vertices, bc)), Vector())
            pts.append((p, tri.vertices[max(range(3), key=lambda n: bc[n])]))
    iris = {v for p in me.polygons if "EyeIris" in me.materials[p.material_index].name for v in p.vertices}
    xmax = max(abs(base[i].x) for i in iris) + 0.006   # これより外の線は髪の下なので房を付けない
    verts, faces, roots = [], [], []
    for s_ in (1, -1):
        zc = sum(base[i].z for i in iris) / len(iris)
        q = [(p, r) for p, r in pts if p.x * s_ > 0 and abs(p.x) < xmax and p.z > zc]
        x0, x1 = min(abs(p.x) for p, _ in q), max(abs(p.x) for p, _ in q)

        def lid(t):
            x = x0 + (x1 - x0) * t
            near = sorted((e for e in q if abs(abs(e[0].x) - x) < 0.0018), key=lambda e: e[0].z)
            if not near:
                return None
            groups = [[near[0]]]
            for e in near[1:]:
                if e[0].z - groups[-1][-1][0].z > 0.0012:
                    groups.append([])
                groups[-1].append(e)
            return max(groups, key=len)[-1]   # いちばん太い線 (まつ毛) の上端

        # (まぶた上の位置 0=目頭 1=目尻, 長さ, 根元の幅)
        for t, ln, wd in ((0.42, 0.0045, 0.0022), (0.55, 0.0060, 0.0028), (0.67, 0.0075, 0.0034),
                          (0.78, 0.0092, 0.0040), (0.88, 0.0105, 0.0046), (0.96, 0.0100, 0.0042)):
            r = lid(t)
            if r is None:
                continue
            p, r = r
            p = p + Vector((0, 0.0012, -0.0008))
            tip_dir = Vector((s_ * (0.25 + 0.85 * t), 0.30, 1.0 - 0.35 * t)).normalized()
            side = Vector((s_ * 1.0, 0, -0.15)).normalized() * wd * 0.5
            n0 = len(verts)
            mid = p + tip_dir * ln * 0.55
            if EYE != "a":
                ln *= 0.6
                mid = p + tip_dir * ln * 0.55
            tip = p + tip_dir * ln + Vector((s_ * ln * 0.30, 0, -ln * 0.05))
            verts += [p - side, p + side, mid + side * 0.45, mid - side * 0.45, tip]
            faces += [(n0, n0 + 1, n0 + 2, n0 + 3), (n0 + 3, n0 + 2, n0 + 4)]
            roots += [r] * 5
    lm = bpy.data.meshes.new("Lashes")
    lm.from_pydata([tuple(v) for v in verts], [], faces)
    ob = bpy.data.objects.new("Lashes", lm)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = face.matrix_world.copy()
    lm.materials.append(toon("lashes", color=lin((74, 38, 82)), shadow=(1, 1, 1)))
    for n, k in enumerate(keys):
        sk = ob.shape_key_add(name=k.name, from_mix=False)
        if n:
            for i, r in enumerate(roots):
                sk.data[i].co = verts[i] + (k.data[r].co - base[r])
            sk.value = k.value
    for g in face.vertex_groups:
        nv = ob.vertex_groups.new(name=g.name)
        for i, r in enumerate(roots):
            for ge in me.vertices[r].groups:
                if ge.group == g.index:
                    nv.add([i], ge.weight, "REPLACE")
    ob.parent = face.parent
    for m in face.modifiers:
        if m.type == "ARMATURE":
            ob.modifiers.new("arm", "ARMATURE").object = m.object
    return ob


def add_outline(obj, thickness, only=None):
    """反転ハルの輪郭線。only: 輪郭を付ける元材質番号の集合"""
    me = obj.data
    n = len(me.materials)
    for i in range(n):
        src = me.materials[i]
        img = tex_of(src)
        col = None if img else tuple(next(nd for nd in src.node_tree.nodes if nd.type == "RGB").outputs[0].default_value)[:3]
        sock = None                             # 靴下は outfits の別オブジェクト
        me.materials.append(toon(src.name + "_line", img=img, color=col, outline=True, sock=sock))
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
        add_outline(o, line * 1.35)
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


def frill_taper(name, path, outdirs, normals, width, pleats, amp, m, per=8, surf=None):
    """outdirs の長さで幅を変えられるフリル"""
    n = pleats * per
    P, O, Nn = resample(path, n), resample(outdirs, n), resample(normals, n)
    verts, nv = [], 4
    for i in range(n):
        ph = 2 * math.pi * i / per
        for j in range(nv):
            t = j / (nv - 1)
            q = P[i] + O[i] * (width * t) + Nn[i] * (math.sin(ph) * amp * t * O[i].length)
            if surf and j:  # 服の表面より手前に出す
                hit = surf.ray_cast(Vector((q.x, 0.8, q.z)), Vector((0, -1, 0)))
                if hit[0] is not None and q.y > -0.02:
                    q.y = max(q.y, hit[0].y + 0.004 + 0.004 * t + math.sin(ph) * amp * t * 0.5)
            verts.append(q)
    return mesh_obj(name, verts, grid_faces(n, nv), m, line=0.0006)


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
def owner_part(arm, owner, part):
    """別の土台の部品を、頭の位置を合わせて持ってくる。"""
    S = import_vrm(owner)
    sarm, ob = S["Armature"], S[part]
    d = (arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
         - sarm.matrix_world @ sarm.data.bones["J_Bip_C_Head"].head_local)
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.modifiers.clear()
    ob.matrix_world = Matrix.Identity(4)
    for_keys = ob.data.shape_keys.key_blocks if ob.data.shape_keys else []
    ob.data.transform(Matrix.Translation(d) @ mw, shape_keys=bool(for_keys))
    for o in S["_all"]:
        try:
            if o != ob:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    if ob.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(ob)
    return ob


def swap_face(arm, old, owner):
    new = owner_part(arm, owner, "Face")
    bpy.data.objects.remove(old)
    new.parent = arm
    new.modifiers.new("arm", "ARMATURE").object = arm
    return new


def swap_bangs(arm, hair, head, material):
    """メイドの髪の前髪を消し、素顔の持ち主の前髪に差し替える。"""
    def front(me):
        out = []
        for c in components(me):
            co = [me.vertices[i].co for i in c]
            cy = sum(p.y for p in co) / len(co) - head.y
            cx = sum(p.x for p in co) / len(co)
            if cy > 0.035 and abs(cx) < 0.085 and max(p.z for p in co) - head.z > 0.07:
                out.append(set(c))
        return set().union(*out) if out else set()

    def keep_only(ob, verts, invert):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        dele = [v for v in bm.verts if (v.index in verts) == invert]
        bmesh.ops.delete(bm, geom=dele, context="VERTS")
        bm.to_mesh(ob.data)
        bm.free()

    keep_only(hair, front(hair.data), True)
    bangs = owner_part(arm, RAW_OWNER, "Hair001")
    keep_only(bangs, front(bangs.data), False)
    bangs.data.materials.clear()
    bangs.data.materials.append(material)
    for p in bangs.data.polygons:
        p.material_index = 0
    bangs.name = "Bangs"
    bangs.parent = arm
    vg = bangs.vertex_groups.get("J_Bip_C_Head") or bangs.vertex_groups.new(name="J_Bip_C_Head")
    for g in list(bangs.vertex_groups):
        if g.name != "J_Bip_C_Head":
            bangs.vertex_groups.remove(g)
    vg = bangs.vertex_groups["J_Bip_C_Head"]
    vg.add(range(len(bangs.data.vertices)), 1.0, "REPLACE")
    bangs.modifiers.new("arm", "ARMATURE").object = arm
    add_outline(bangs, 0.0009)


def add_underwear(arm, body):
    """服の下の下着: ブラ、ショーツ、ドロワーズ。覆う面の広い形で、メイド服の色 (白・水色・ピンク) に揃える。
    肌の面を少し浮かせて作るので体型と骨に追従する。着脱できるようコレクション "underwear" にまとめる。"""
    coll = bpy.data.collections.new("underwear")
    bpy.context.scene.collection.children.link(coll)
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    tree = bvh_of(body, pred=lambda c: abs(c.x) < 0.2, mats=skin)
    inner = toon("underwear_inner", color=lin((244, 232, 240)), shadow=(0.72, 0.64, 0.82))
    outer = toon("underwear_outer", color=lin((250, 248, 253)), shadow=(0.70, 0.66, 0.84))
    lace = mat("underwear_lace", (158, 217, 242))
    ribbon = mat("underwear_ribbon", (250, 134, 176))
    frill_m = mat("underwear_frill", (244, 236, 250), shadow=(0.62, 0.50, 0.82))

    def to_coll(objs):
        for o in objs:
            for u in list(o.users_collection):
                u.objects.unlink(o)
            coll.objects.link(o)

    def layer(name, z0, z1, xmax, thick, material, leg=0.0):
        """肌のうち z0..z1 の帯を浮かせる。leg: 脚ぐりの切り上がり (中央から外へ上がる傾き)。"""
        ob = body.copy()
        ob.data = body.data.copy()
        ob.name = name
        coll.objects.link(ob)
        for m in list(ob.modifiers):
            if m.type != "ARMATURE":
                ob.modifiers.remove(m)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in skin])

        def cut(co, no, faces=None):
            fs = list(bm.faces) if faces is None else faces
            geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)

        cut((0, 0, z0), (0, 0, 1))
        cut((0, 0, z1), (0, 0, 1))
        if leg:
            for sx in (1, -1):
                cut((sx * 0.02, 0, z0), (-sx * leg, 0, 1), [f for f in bm.faces if f.calc_center_median().x * sx > 0])

        def outside(f):
            c = f.calc_center_median()
            low = z0 + leg * max(abs(c.x) - 0.02, 0.0)
            return not (low <= c.z <= z1) or abs(c.x) > xmax

        bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if outside(f)])
        bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
        bm.normal_update()
        for v, n in [(v, v.normal.copy()) for v in bm.verts]:
            v.co += n * thick
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.materials.clear()
        ob.data.materials.append(material)
        for p in ob.data.polygons:
            p.material_index = 0
        print("UNDERWEAR", name, len(ob.data.polygons), "faces")
        return ob

    def trim(ob, z, side=0):
        ring = [v.co for v in ob.data.vertices if abs(v.co.z - z) < 0.004 and (not side or v.co.x * side > 0)]
        if len(ring) < 8:
            return
        c = sum(ring, Vector()) / len(ring)
        ring = sorted(ring, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        before = set(bpy.data.objects)
        tube(ob.name + "_lace", [p.copy() for p in ring] + [ring[0].copy()], 0.0028, lace, seg=6, cap=False, line=0)
        to_coll(set(bpy.data.objects) - before)

    def straps(name, z, x, gap, w=0.006):
        """前身頃の上端 → 肩 → 後ろ身頃の上端。肌に光線を当てて沿わせる。"""
        def hit(origin, d):
            h = tree.ray_cast(origin, d)
            return None if h[0] is None else h[0] - d * gap

        for sx in (1, -1):
            front = [hit(Vector((sx * x, 0.6, z + (1.385 - z) * t / 8)), Vector((0, -1, 0))) for t in range(9)]
            top = [hit(Vector((sx * x, y, 1.40)), Vector((0, 0, -1))) for y in (0.02, 0.0, -0.02)]   # 頭に当てない高さから
            back = [hit(Vector((sx * x, -0.6, z + (1.385 - z) * t / 8)), Vector((0, 1, 0))) for t in range(8, -1, -1)]
            pts = [p for p in front + top + back if p is not None]
            verts = [p + Vector((dx, 0, 0)) for p in pts for dx in (-w, w)]
            before = set(bpy.data.objects)
            mesh_obj(name + "_strap", verts, grid_faces(len(pts), 2), outer, line=0, group="J_Bip_C_UpperChest", arm=arm)
            to_coll(set(bpy.data.objects) - before)

    panties = layer("panties", 0.825, 0.945, 0.20, 0.0018, inner, leg=0.55)
    drawers = layer("drawers", 0.755, 0.995, 0.22, 0.011, outer)   # ふくらんだ形。中の飾りが突き抜けない余裕
    bra = layer("bra", 1.195, 1.305, 0.135, 0.0018, inner)
    trim(drawers, 0.995)
    trim(bra, 1.195)
    trim(bra, 1.305)
    straps("bra", 1.29, 0.062, 0.003)

    def ribbon_at(name, ob, z, size):
        near = [v.co for v in ob.data.vertices if abs(v.co.x) < 0.012 and abs(v.co.z - z) < 0.012]
        if not near:
            return
        y = max(c.y for c in near)
        before = set(bpy.data.objects)
        bow(name, Vector((0, y + 0.004, z)), Vector((0, 1, 0.1)), size, ribbon, tail=0.8)
        to_coll(set(bpy.data.objects) - before)

    ribbon_at("bra_bow", bra, 1.262, 0.017)
    ribbon_at("panties_bow", panties, 0.938, 0.010)
    ribbon_at("drawers_bow", drawers, 0.985, 0.022)
    # ドロワーズの裾: 脚ごとのフリルと水色の縁
    for side in (1, -1):
        ring = [v.co.copy() for v in drawers.data.vertices if abs(v.co.z - 0.755) < 0.004 and v.co.x * side > 0]
        if len(ring) < 8:
            continue
        c = sum(ring, Vector()) / len(ring)
        ring.sort(key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        ring.append(ring[0].copy())
        out = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in ring]
        before = set(bpy.data.objects)
        frill("drawers_frill", ring, [Vector((0, 0, -1))] * len(ring), out, 0.024, 16, 0.005, frill_m)
        tube("drawers_hem", ring, 0.0028, lace, seg=6, cap=False, line=0)
        to_coll(set(bpy.data.objects) - before)
    return coll


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    V = import_vrm("Victoria_Rubin")
    H = import_vrm("HairSample_Female")
    arm, face, body = V["Armature"], V["Face"], V["Body"]
    if RAW_OWNER and RAW_OWNER != "Victoria_Rubin":
        face = swap_face(arm, face, RAW_OWNER)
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
    cut = 0.112 + 0.22 * 1.34  # 袖ぐりの面: |x| + 0.22 z = cut
    for sx_ in (1, -1):  # 平面で切ってまっすぐな縁にする
        fs = [f for f in bm.faces if f.material_index == tops and f.calc_center_median().z > 1.24
              and f.calc_center_median().x * sx_ > 0.05]
        geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx_ * 0.112, 0, 1.34), plane_no=(sx_, 0, 0.22))
    dele = [f for f in bm.faces if f.material_index == hb or
            (f.material_index == tops and f.calc_center_median().z > 1.24
             and abs(f.calc_center_median().x) + 0.22 * f.calc_center_median().z > cut)]
    bmesh.ops.delete(bm, geom=dele, context="FACES")
    # 脇で肌が服を抜けないように身頃をわずかに外へ
    bm.normal_update()
    moves = [(v, v.normal.copy()) for v in bm.verts if v.co.z > 1.15 and any(f.material_index == tops for f in v.link_faces)]
    for v, n_ in moves:
        v.co += n_ * 0.0022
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
    # 脚の輪郭が角ばらないよう肌の脚だけ細分化
    bm = bmesh.new()
    bm.from_mesh(body.data)
    sk_i = next(i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name)
    le = [e for e in bm.edges if all(0.1 < v.co.z < 0.93 for v in e.verts)
          and all(f.material_index == sk_i for f in e.link_faces)]
    bmesh.ops.subdivide_edges(bm, edges=le, cuts=1, use_grid_fill=True, smooth=0.8)
    bm.to_mesh(body.data)
    bm.free()
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])
    sculpt_legs(body)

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
    face_img = new_img("face_clear", paint_face(get_px(img_named(face, "Face_00_SKIN"))))
    liner = new_img("eyeline_upper", paint_eyeline(get_px(img_named(face, "Eyeline"))))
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
                nm = toon(n, one, shadow=(0.66, 0.52, 0.76), rim=0.1)
            elif "Body_00_SKIN" in n:
                nm = toon(n, skin, shadow=(0.82, 0.55, 0.55), lit_range=(-0.05, 0.4), neck=chin_z(face))
            elif "Shoes" in n:
                nm = toon(n, shoe, gloss=0.5)
            elif "HairBack" in n:
                continue
            elif "Face_00_SKIN" in n:
                nm = toon(n, img if RAW else face_img, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = toon(n, iris, shadow=(0.85, 0.8, 0.9), ao=0, alpha="BLEND")
            elif "Brow" in n:
                nm = toon(n, img, tint=lin((184, 148, 222)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n:
                nm = toon(n, img, tint=lin((96, 54, 112)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyeline" in n:
                nm = toon(n, img if RAW else liner, tint=lin((100, 58, 110)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = toon(n, img, ao=0, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = toon(n, img, ao=0, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm
    # EyeExtra (演出用の目) は使わないので削除
    bm = bmesh.new()
    bm.from_mesh(face.data) if False else None
    bm.free()

    mh = toon("hair", hair1, shadow=(0.72, 0.58, 0.84), rim=0.3, hair_z=head.z + 0.175)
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

    sys.path.insert(0, ROOT)
    import maid_hair                                                    # 髪は maid_hair.py の房に差し替える
    back_hair = maid_hair.build(sys.modules[__name__], arm, hair, face, body, head)

    # 目を一回り大きく (周りの肌ごと、全シェイプキーに同じ変形)
    ii = next(i for i, m in enumerate(face.data.materials) if "EyeIris" in m.name)
    skip = {i for i, m in enumerate(face.data.materials) if "Brow" in m.name or "Mouth" in m.name}
    skipv = {v for p in face.data.polygons if p.material_index in skip for v in p.vertices}
    iv = {v for p in face.data.polygons if p.material_index == ii for v in p.vertices}
    keys = face.data.shape_keys.key_blocks
    for s_ in (() if RAW else (1, -1)):
        q = [keys[0].data[i].co for i in iv if keys[0].data[i].co.x * s_ > 0]
        c = sum(q, Vector()) / len(q)
        for k in keys:
            for i in range(len(face.data.vertices)):
                b = keys[0].data[i].co
                if i in skipv or b.x * s_ <= 0 or b.y < 0.03:
                    continue
                r = math.hypot((b.x - c.x) / 1.2, b.z - c.z)
                t = max(0.0, min(1.0, (r - 0.024) / 0.022))
                w = 1 - t * t * (3 - 2 * t)
                if w <= 0:
                    continue
                co = k.data[i].co
                co.x += (co.x - c.x) * 0.13 * w
                co.z += (co.z - c.z) * 0.16 * w
                if EYE != "a":
                    co.z += (co.z - c.z) * 0.14 * w                  # 縦に大きく
                    co.z -= (co.x - c.x) * s_ * 0.13 * w             # 目尻を下げる
                    co.z -= 0.0025 * w                               # 少し下げて幼い配置に
        if EYE == "c":
            for k in keys:
                for i in iv:
                    if keys[0].data[i].co.x * s_ > 0:
                        co = k.data[i].co
                        co.x = c.x + (co.x - c.x) * 1.10
                        co.z = c.z - 0.0025 + (co.z - c.z + 0.0025) * 1.10

    # 眉は細く短く (全シェイプキーに同じ変形)
    bi = next(i for i, m in enumerate(face.data.materials) if "Brow" in m.name)
    bv = sorted({v for p in face.data.polygons if p.material_index == bi for v in p.vertices})
    keys = face.data.shape_keys.key_blocks
    for s_ in (() if RAW else (1, -1)):
        side = [i for i in bv if keys[0].data[i].co.x * s_ > 0]
        c = sum((keys[0].data[i].co for i in side), Vector()) / len(side)
        for k in keys:
            for i in side:
                co = k.data[i].co
                co.z = c.z + (co.z - c.z) * 0.6 - 0.001
                co.x = c.x + (co.x - c.x) * 0.9

    # 表情: 口は閉じたまま、口角だけ少し上げる (キー番号は targetNames の順)
    keys["target_25"].value = 0.0 if RAW else 0.35  # Fcl_MTH_Fun
    keys["target_7"].value = 0.0 if RAW else 0.2    # Fcl_BRW_Joy

    enlarge_bust(body)
    add_underwear(arm, body)
    import outfits                                                      # 服はコレクション outfit_maid にまとめる
    outfits.build_outfit("maid", outfits.Ctx(sys.modules[__name__], arm, body, head, hair, off))

    add_outline(body, 0.00105)
    if RAW:
        shape_mouth(face, shrink=MOUTH_SHRINK, lift=0.0)     # 依頼者指定: 口は少し小さく (顔の他の形は素のまま)
    if not RAW:
        shape_mouth(face)
        shape_jaw(face)
        open_side_hair(hair, face)
        add_jawline(face, 0.0009)
        LASH_TEX.update({i: tex_of(m) for i, m in enumerate(face.data.materials)
                         if "Eyeline" in m.name or "Eyelash" in m.name})
        add_lashes(face)
    add_outline(hair, 0.0009)
    add_outline(back_hair, 0.0009)

    pose(arm)
    maid_hair.finish(sys.modules[__name__], arm)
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


def sculpt_legs(body):
    """太ももの肉付き、膝のくびれ、ふくらはぎのふくらみを高さごとの断面で付ける"""
    me = body.data
    skin = {v for p in me.polygons if "Body_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    legs = [me.vertices[i] for i in skin if me.vertices[i].co.z < 0.93]
    zs = np.linspace(0.14, 0.93, 40)
    centers = {}
    for s_ in (1, -1):
        cx, cy = [], []
        for z in zs:
            q = [v.co for v in legs if v.co.x * s_ > 0 and abs(v.co.z - z) < 0.025]
            cx.append((min(c.x for c in q) + max(c.x for c in q)) / 2)
            cy.append((min(c.y for c in q) + max(c.y for c in q)) / 2)
        centers[s_] = (cx, cy)
    # 腿から膝へはなだらかに細くする (膝の上をくびれさせない)
    prof_z = [0.15, 0.21, 0.30, 0.43, 0.49, 0.545, 0.59, 0.65, 0.74, 0.84, 0.93]
    wide = [1.0, 0.91, 0.94, 1.03, 1.04, 1.05, 1.07, 1.11, 1.13, 1.10, 1.0]
    deep = [1.0, 0.93, 0.95, 1.02, 1.02, 1.02, 1.04, 1.06, 1.08, 1.06, 1.0]
    gauss = lambda z, m, w: math.exp(-((z - m) / w) ** 2)
    for v in me.vertices:
        z = v.co.z
        if v.index not in skin or not 0.14 < z < 0.93:
            continue
        s_ = 1 if v.co.x > 0 else -1
        cx = float(np.interp(z, zs, centers[s_][0]))
        cy = float(np.interp(z, zs, centers[s_][1]))
        dx, dy = v.co.x - cx, v.co.y - cy
        x = cx + dx * float(np.interp(z, prof_z, wide))
        y = cy + dy * float(np.interp(z, prof_z, deep))
        back = min(1.0, max(0.0, -dy / 0.03))
        front = min(1.0, max(0.0, dy / 0.03))
        y += -0.008 * gauss(z, 0.455, 0.085) * back + 0.004 * gauss(z, 0.585, 0.03) * front
        x += s_ * 0.003 * gauss(z, 0.45, 0.08) * (1 if dx * s_ > 0 else 0)
        v.co.x = s_ * max(x * s_, 0.003)
        v.co.y = y


BUST = 0.030          # 胸の前への盛り (m)。元絵のシルエットに合わせる


def enlarge_bust(body):
    """服を着せる前に胸の前側を盛る (飾りは後から面に沿って置かれるので追従する)。"""
    def fall(t):
        t = min(max(t, 0.0), 1.0)
        return (1 - t * t) ** 2

    for v in body.data.vertices:
        co = v.co
        if co.y <= 0.0 or abs(co.x) > 0.16:
            continue
        ex = (abs(co.x) - 0.052) / 0.078
        ez = (co.z - 1.255) / (0.062 if co.z < 1.255 else 0.10)
        k = fall(math.sqrt(ex * ex + ez * ez)) * min(co.y / 0.04, 1.0)
        co.y += BUST * k
        co.x += math.copysign(0.006 * k, co.x)
        co.z -= 0.006 * k


def back_hair_object(arm, head):
    """Sendagaya_Shino の後ろ髪を移植して腰まで伸ばし、波打たせる"""
    S = import_vrm("Sendagaya_Shino")
    sarm, hair = S["Armature"], S["Hair001"]
    shead = sarm.matrix_world @ sarm.data.bones["J_Bip_C_Head"].head_local
    mw = hair.matrix_world.copy()
    hair.parent = None
    hair.modifiers.clear()
    hair.matrix_world = Matrix.Identity(4)
    hair.data.transform(mw)
    hair.data.transform(Matrix.Translation(head - shead))
    for o in S["_all"]:
        try:
            if o != hair:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    me = hair.data
    z_h = head.z
    keep = set()
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        if min(p.z for p in co) - z_h < -0.12 and (min(p.y for p in co) + max(p.y for p in co)) / 2 < head.y - 0.005:
            keep |= set(c)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in keep], context="VERTS")
    long_e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.018]
    bmesh.ops.subdivide_edges(bm, edges=long_e, cuts=3, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()
    rnd = random.Random(11)
    z0 = z_h - 0.02
    for c in components(me):
        K, ph, amp = rnd.uniform(1.8, 2.45), rnd.uniform(0, 6.3), rnd.uniform(0.02, 0.045)
        jit = rnd.uniform(-0.035, 0.0)
        fan = rnd.uniform(0.3, 0.9)
        for i in c:
            v = me.vertices[i]
            d = v.co.z - z0
            if d >= 0:
                continue
            t = min(1.0, -d / 0.34)
            z = z0 + d * (1 + (K - 1) * min(1.0, t * 1.5))
            x = v.co.x * (1 + fan * t) + amp * math.sin(t * 9 + ph) * t
            ymax = float(np.interp(z, [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45], [-0.27, -0.29, -0.23, -0.15, -0.13, -0.12, -0.06]))
            y = min(v.co.y - 0.02 * t, ymax + jit * t + amp * 0.6 * math.sin(t * 7 + ph) * t)
            v.co = (x, y, z)
    img = new_img("back_hair_lav", paint_hair(get_px(tex_of(me.materials[0]))))
    m = toon("back_hair", img, shadow=(0.70, 0.56, 0.82), rim=0.3)
    for i in range(len(me.materials)):
        me.materials[i] = m
    if hair.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(hair)
    hair.name = "back_hair"
    for g in list(hair.vertex_groups):
        hair.vertex_groups.remove(g)
    hair.vertex_groups.new(name="J_Bip_C_Head").add(range(len(me.vertices)), 1.0, "REPLACE")
    hair.parent = arm
    hair.modifiers.new("arm", "ARMATURE").object = arm
    return hair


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
        fat = 1 + 0.85 * math.sin(min(t * 1.15, 1) * math.pi)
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
        for extra in range(2):
            d = bmesh.ops.duplicate(bm, geom=faces)
            copies.append([g for g in d["geom"] if isinstance(g, bmesh.types.BMVert)])
        for k, vv in enumerate([verts] + copies):
            K = rnd.uniform(2.0, 3.0) + (0.3 if k else 0)
            ph = rnd.uniform(0, 1.6) + (0 if s > 0 else 0.4) + k * 1.3
            spread = rnd.uniform(0.08, 0.20) + k * 0.04
            back = rnd.uniform(-0.01, 0.07) + (0.04 if k == 1 else -0.015 if k == 2 else 0)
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
    white = mat("white", (255, 250, 252), shadow=(0.62, 0.52, 0.80))
    blue = mat("blue", (158, 217, 242), shadow=(0.52, 0.55, 0.80), rim=0.1)
    pink = mat("pink", (250, 134, 176), shadow=(0.62, 0.36, 0.62), rim=0.12)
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
        pts = [cring(z, 2 * math.pi * i / nu, 0.0064) for i in range(nu + 1)]
        tube("corset_edge", pts, 0.0017, white, seg=8, cap=False, line=0)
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
            x = s * (0.052 + 0.022 * t)
            p = front(x, z, 0.007)
            if p is None:
                continue
            pts.append(p)
        hit = anyb.ray_cast(Vector((s * 0.076, -0.005, 1.42)), Vector((0, 0, -1)))
        topz = hit[0].z if hit[0] else 1.4
        pts.append(Vector((s * 0.076, pts[-1].y * 0.55, min(topz, 1.41) + 0.004)))
        pts.append(Vector((s * 0.078, -0.005, min(topz, 1.41) + 0.006)))
        verts = []
        for i, p in enumerate(pts):
            for dx in (-0.011, 0, 0.011):
                verts.append(p + Vector((dx, 0.001 if dx == 0 else 0, 0)))
        mesh_obj("strap", verts, grid_faces(len(pts), 3), blue)
        path = [p + Vector((s * 0.011, -0.001, 0)) for p in pts]
        outd = []
        for i in range(len(path)):
            t = i / (len(path) - 1)
            w_ = 0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.05)) ** 0.6 if t < 0.95 else 0.3
            outd.append(Vector((s, 0.0, -0.1)).normalized() * w_)
        frill_taper("strap_frill", path, outd, [Vector((0, 1, 0))] * len(path), 0.026, 13, 0.006, mat("frill_w", (244, 236, 250), shadow=(0.62, 0.50, 0.82)), surf=anyb)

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

    # ---- 二の腕のふくらみ袖 (肩は出す)
    askin = bvh_of(body, pred=lambda c: 0.12 < abs(c.x) < 0.34 and c.z > 1.25,
                   mats={i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name})
    for s, side in ((1, "R"), (-1, "L")):
        a = arm.data.bones[f"J_Bip_{side}_UpperArm"].head_local
        b = arm.data.bones[f"J_Bip_{side}_LowerArm"].head_local

        def axis(x):
            t = (x - abs(a.x)) / (abs(b.x) - abs(a.x))
            return Vector((s * x, a.y + (b.y - a.y) * t + 0.002, a.z + (b.z - a.z) * t - 0.002))

        n, nu_ = 48, 14
        xa, xb = 0.172, 0.262
        dirs = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
        base_r = []
        for i in range(n):
            o_ = axis(0.20)
            hit = askin.ray_cast(o_, dirs[i], 0.09)
            base_r.append((hit[0] - o_).length if hit[0] else 0.033)
        r0 = sum(base_r) / n
        verts = []
        for i in range(n):
            for k in range(nu_):
                t = k / (nu_ - 1)
                puff = math.sin(math.pi * min(1.0, t * 1.02)) ** 0.7
                gather = 0.0022 * math.sin(i / n * 2 * math.pi * 12) * (1 - 0.6 * math.sin(math.pi * t))
                rr = r0 + 0.004 + 0.02 * puff + gather
                verts.append(axis(xa + (xb - xa) * t) + dirs[i] * rr)
        g = f"J_Bip_{side}_UpperArm"
        mesh_obj("puff", verts, grid_faces(n, nu_, loop=True), white, group=g, arm=arm)
        path = [axis(xa) + d * (r0 + 0.003) for d in dirs]
        frill("puff_frill", path, [(d * 0.8 + Vector((-s * 0.7, 0, 0))).normalized() for d in dirs], dirs,
              0.019, 16, 0.0045, white, loop=True, group=g, arm=arm, per=8)

    # ---- 袖口の帯・手首のカフス
    for s, side in ((1, "R"), (-1, "L")):
        for x, rad, group, wid in ((0.262, 0.038, "UpperArm", 0.018), (0.497, 0.027, "LowerArm", 0.022)):
            g = f"J_Bip_{side}_{group}"
            a = arm.data.bones[g].head_local
            b = arm.data.bones[g].tail_local
            yc = a.y + (0.016 if x > 0.4 else 0.002)
            zc = a.z - 0.002
            n = 40
            ringdir = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
            flat = 1.0
            if x > 0.4:  # 手首は前後に広く上下に薄い
                yc, zc, rad, flat = a.y + 0.012, a.z + 0.001, 0.0263, 0.82
            x0, x1 = (x - 0.006, x + 0.014) if x < 0.4 else (x - 0.018, x + 0.027)
            verts = []
            for i in range(n):
                for xx in (x0, (x0 + x1) / 2, x1):
                    verts.append(Vector((s * xx, yc, zc)) + Vector((0, ringdir[i].y, ringdir[i].z * flat)) * rad)
            mesh_obj("cuff", verts, grid_faces(n, 3, loop=True), blue, group=g, arm=arm)
            for xx, sgn in (((x0, -1), (x1, 1)) if x > 0.4 else ((x1, 1),)):
                path = [Vector((s * xx, yc, zc)) + Vector((0, d.y, d.z * flat)) * (rad - 0.001) for d in ringdir]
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
    for x, z, sz, m_, roll in ((0.070, 0.162, 0.021, mat("lilac", (214, 180, 246), gloss=0.9), 0.3),
                               (-0.076, 0.146, 0.022, hotpink, -0.25)):
        hit = bhair.ray_cast(Vector((x, 0.6, head.z + z)), Vector((0, -1, 0)))
        p = (hit[0] if hit[0] else Vector((x, 0.1, head.z + z))) + Vector((0, 0.012, 0))
        nrm = Vector((x * 4, 1, 0.3))
        heart("pin_heart", p, nrm, sz, m_, roll=roll, group=hg, arm=arm)
        q = p + Vector((0.004 if x > 0 else -0.004, -0.002, -0.027))
        for a in (0.6, -0.6):
            d = Vector((math.cos(a), 0, math.sin(a))) * 0.018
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


def aim_hand(arm, side, fingers, palm):
    """手を「指の向き + 手のひらの向き」で置く。ひねりは前腕に6割持たせて手首がつぶれないようにする"""
    def frame():
        W = pbhead(arm, f"J_Bip_{side}_Hand")
        u, m, v = (pbhead(arm, f"J_Bip_{side}_{n}1") - W for n in ("Index", "Middle", "Little"))
        n = u.cross(v).normalized() * (1 if side == "R" else -1)
        return basis(m, n)

    def basis(f, n):
        x = f.normalized()
        y = (n - x * n.dot(x)).normalized()
        return Matrix((x, y, x.cross(y))).transposed()

    goal = basis(Vector(fingers), Vector(palm))
    q = (goal @ frame().inverted()).to_quaternion()
    axis = (pbhead(arm, f"J_Bip_{side}_Hand") - pbhead(arm, f"J_Bip_{side}_LowerArm")).normalized()
    tw = math.degrees(2 * math.atan2(Vector((q.x, q.y, q.z)).dot(axis), q.w))
    tw = (tw + 180) % 360 - 180
    rot_world(arm, f"J_Bip_{side}_LowerArm", Q(axis, tw * 0.6))
    rot_world(arm, f"J_Bip_{side}_Hand", (goal @ frame().inverted()).to_quaternion())


def curl_fingers(arm, side, curls):
    """指ごとの (付け根, 中, 先) の曲げ角。開きは中指へ寄せて揃える"""
    W = pbhead(arm, f"J_Bip_{side}_Hand")
    u, m, v = (pbhead(arm, f"J_Bip_{side}_{n}1") - W for n in ("Index", "Middle", "Little"))
    palm = u.cross(v).normalized() * (1 if side == "R" else -1)

    def seg(f, k):
        nxt = f"J_Bip_{side}_{f}{k + 1}" if k < 3 else f"J_Bip_{side}_{f}3_end"
        return (pbhead(arm, nxt) - pbhead(arm, f"J_Bip_{side}_{f}{k}")).normalized()

    mid = seg("Middle", 1)
    for f, degs in curls.items():
        d = seg(f, 1)
        flat = d - palm * d.dot(palm)
        mflat = mid - palm * mid.dot(palm)
        rot_world(arm, f"J_Bip_{side}_{f}1", Quaternion().slerp(flat.rotation_difference(mflat), 0.45))
        for k, deg in enumerate(degs, 1):
            axis = seg(f, k).cross(palm).normalized()
            rot_world(arm, f"J_Bip_{side}_{f}{k}", Q(axis, deg))


def touch_thumb(arm, side, target, amount=1.0):
    """親指の先を目標点へ寄せる (CCD)。曲げすぎないよう関節ごとに上限をかける"""
    limit = {1: 50.0, 2: 35.0, 3: 35.0}
    used = dict.fromkeys(limit, 0.0)
    for _ in range(12):
        for k in (3, 2, 1):
            n = f"J_Bip_{side}_Thumb{k}"
            o = pbhead(arm, n)
            q = (pbhead(arm, f"J_Bip_{side}_Thumb3_end") - o).rotation_difference(target - o)
            step = min(math.degrees(q.angle) * 0.5 * amount, limit[k] - used[k])
            if step > 0.05:
                used[k] += step
                rot_world(arm, n, Q(q.axis, step))


def pose(arm):
    bpy.context.view_layer.update()
    # 右手: 飴の棒を親指と人差し指でつまみ、中指〜小指は順に深く握る
    ik(arm, "R", Vector((0.232, 0.095, 1.308)), Vector((0.75, 0.35, -1)), 0)
    aim_hand(arm, "R", (-0.50, 0.15, 0.85), (-0.68, 0.73, 0.05))
    curl_fingers(arm, "R", {"Index": (30, 34, 22), "Middle": (50, 58, 38), "Ring": (62, 70, 45), "Little": (70, 76, 48)})
    touch_thumb(arm, "R", pbhead(arm, "J_Bip_R_Index3_end").lerp(pbhead(arm, "J_Bip_R_Index3"), 0.35))
    # 左手: 下げた手は甲を見せ、手首を少し外へ返して指を人差し指から小指へ順に丸める
    ik(arm, "L", Vector((-0.30, 0.045, 0.935)), Vector((-0.8, -0.6, 0.1)), 0)
    aim_hand(arm, "L", (-0.62, 0.22, -0.75), (0.55, -0.72, -0.40))
    curl_fingers(arm, "L", {"Index": (8, 16, 12), "Middle": (20, 28, 18), "Ring": (30, 36, 24), "Little": (26, 30, 20)})
    touch_thumb(arm, "L", pbhead(arm, "J_Bip_L_Index2"), 0.45)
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
    # ハートのキャンディ (右手の親指と人差し指でつまむ)
    a = pbhead(arm, "J_Bip_R_Index3_end").lerp(pbhead(arm, "J_Bip_R_Index3"), 0.35)
    b = pbhead(arm, "J_Bip_R_Thumb3_end").lerp(pbhead(arm, "J_Bip_R_Thumb3"), 0.35)
    grip = (a + b) / 2
    d = Vector((-0.70, 0.14, 0.70)).normalized()
    tube("stick", [grip - d * 0.028, grip + d * 0.085], 0.0034, mat("stick", (250, 246, 250)), seg=10)
    c = grip + d * 0.122
    candy = mat("candy", (252, 150, 184), shadow=(0.75, 0.5, 0.7), gloss=1.0, rim=0.5)
    heart("candy", c, Vector((0, 1, 0)), 0.047, candy, depth=0.28, roll=0.45)
    heart("candy_in", c + Vector((0, 0.011, -0.002)), Vector((0, 1, 0)), 0.027, mat("candy2", (255, 188, 210), gloss=1.0), depth=0.25, roll=0.45)

    # しっぽ (腰の後ろから左手の先へ)
    pts = [Vector((0.0, -0.09, 1.02)), Vector((-0.02, -0.25, 0.98)), Vector((-0.13, -0.36, 0.80)),
           Vector((-0.33, -0.32, 0.64)), Vector((-0.45, -0.22, 0.68)), Vector((-0.48, -0.18, 0.86)),
           Vector((-0.41, -0.16, 0.96))]
    path = bez(pts, 12)
    tm = mat("tail", (88, 66, 108), shadow=(0.6, 0.5, 0.7), rim=0.35)
    rad = [0.023 - 0.007 * max(0, (i / len(path) - 0.75) * 4) for i in range(len(path))]
    tube("tail", path, rad, tm, seg=16)
    for k, sz in ((int(len(path) * 0.62), 0.062), (int(len(path) * 0.86), 0.05)):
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
