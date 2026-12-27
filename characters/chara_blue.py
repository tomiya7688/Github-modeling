"""水色の長いストレート髪に黒いウサ耳の子 (立ち姿・膝丈の黒いワンピース)。
素体と顔: bases/Victoria_Rubin.vrm (CC0, 顔の形は変えず色だけ。耳の先だけ少し尖らせる)
実行: blender -b --factory-startup --python-exit-code 1 --python chara_blue.py -- [--quick] [--views=front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os, sys, math, random
sys.dont_write_bytecode = True
os.environ["MAID_FACE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import vr_maid as V
import maid_hair
import hair_style
import outfits
import outfit_templates as T

OUT = os.path.join(ROOT, "output", "blue")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS
HEAD = "J_Bip_C_Head"
HAIR_COLOR = (172, 220, 246)

BLACK = (58, 52, 76)
WHITE = (250, 248, 253)
PINK = (244, 142, 178)


def cloth(key, rgb, shadow=(0.62, 0.56, 0.80), rim=0.0, gloss=0.0):
    return V.mat(key, rgb, shadow=shadow, rim=rim, gloss=gloss)


def mats():
    # 黒は面の向きの差が見えにくいので、影を深く・縁を明るくしてしわを出す
    return dict(black=cloth("blue_black", BLACK, shadow=(0.46, 0.43, 0.56), rim=0.2),
                fold=cloth("blue_fold", (92, 84, 116), shadow=(0.55, 0.5, 0.66)),
                white=cloth("blue_white", WHITE, shadow=(0.70, 0.66, 0.86)),
                frill=cloth("blue_frill", (240, 236, 250), shadow=(0.64, 0.56, 0.82)),
                lace=cloth("blue_lace", (182, 200, 236)),
                pink=cloth("blue_pink", PINK, shadow=(0.74, 0.48, 0.66), rim=0.15),
                pink2=cloth("blue_pink2", (255, 190, 212), gloss=0.7),
                ear=cloth("blue_ear", (36, 32, 46), shadow=(0.55, 0.5, 0.65), rim=0.35),
                earin=cloth("blue_earin", (112, 78, 104), shadow=(0.7, 0.55, 0.7)),
                plush=cloth("blue_plush", (253, 240, 232), shadow=(0.82, 0.68, 0.76), rim=0.25),
                eye=cloth("blue_eye", (52, 34, 52), gloss=0.9))


# ---------------------------------------------------------------- 顔と体 (色だけ)
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    a[..., :3] = V.ramp(V.luma(a), [(0.12, (30, 28, 84)), (0.3, (60, 66, 148)), (0.5, (92, 116, 208)),
                                    (0.68, (150, 164, 240)), (0.85, (236, 214, 255))])
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 30, 232, 20, 24), (cx + 30, 300, 9, 9)):
            dot = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1
            a[..., :3][dot & (a[..., 3] > 0.5)] = 1.0
    return a


def materials(body, face):
    iris = None
    skin_img = None
    for m in body.data.materials:
        if "Body_00_SKIN" in m.name:
            skin_img = V.tex_of(m)
    for m in face.data.materials:
        if "EyeIris" in m.name:
            iris = V.new_img("iris_blue", paint_iris(V.get_px(V.tex_of(m))))
    skin = V.new_img("body_blue", V.paint_body_tex(V.get_px(skin_img)))
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n, img = m.name, V.tex_of(m)
            if "Body_00_SKIN" in n:
                nm = V.toon(n, skin, shadow=(0.84, 0.60, 0.60), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Face_00_SKIN" in n:
                nm = V.toon(n, img, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = V.toon(n, iris, shadow=(0.85, 0.8, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = V.toon(n, img, tint=V.lin((118, 164, 212)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n or "Eyeline" in n:
                nm = V.toon(n, img, tint=V.lin((70, 64, 104)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = V.toon(n, img, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm


def point_ears(face, head):
    """耳の上のふちだけを外上へ引いて尖らせる (顔の輪郭は変えない)。全シェイプキーに同じ移動。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    skin = {v for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    base = [k.co.copy() for k in keys[0].data]
    for s in (1, -1):
        ear = [i for i in skin if base[i].x * s > 0.068 and base[i].y < head.y + 0.025
               and head.z + 0.0 < base[i].z < head.z + 0.12]
        if not ear:
            continue
        tip = max(ear, key=lambda i: base[i].z + 0.6 * abs(base[i].x))
        tp = base[tip].copy()
        for i in ear:
            w = max(0.0, 1 - (base[i] - tp).length / 0.036) ** 1.8
            if w <= 0:
                continue
            d = Vector((s * 0.050, -0.010, 0.020)) * w
            for k in keys:
                k.data[i].co += d
        print("EAR", s, len(ear), tuple(round(c, 3) for c in tp))
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = {i for i, n in enumerate(names) if "Tops" in n or "Shoes" in n or "HairBack" in n}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gone], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(body.data)
    bm.free()
    for i in sorted(gone, reverse=True):
        body.data.materials.pop(index=i)
    body.data.attributes.new("rest_z", "FLOAT", "POINT").data.foreach_set(
        "value", [v.co.z for v in body.data.vertices])
    materials(body, face)
    V.add_underwear(arm, body)
    head = arm.matrix_world @ arm.data.bones[HEAD].head_local
    point_ears(face, head)
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    return arm, body, face, head


# ---------------------------------------------------------------- 服
class Surf:
    """服の表面を前後左右から探る。"""

    def __init__(self, objs):
        vs, ps = [], []
        for o in objs:
            b = len(vs)
            vs += [v.co.copy() for v in o.data.vertices]
            ps += [[b + i for i in p.vertices] for p in o.data.polygons]
        self.t = BVHTree.FromPolygons(vs, ps)

    def at(self, x, z, side=1, gap=0.004):
        h = self.t.ray_cast(Vector((x, 0.8 * side, z)), Vector((0, -side, 0)))
        return None if h[0] is None else h[0] + Vector((0, gap * side, 0))

    def around(self, z, th, cy, gap=0.004):
        d = Vector((math.sin(th), math.cos(th), 0))
        h = self.t.ray_cast(Vector((0, cy, z)) + d * 0.7, -d)
        return (Vector((0, cy, z)) + d * 0.1) if h[0] is None else h[0] + d * gap


def wrinkle(f, coll):
    """黒い服にしわを彫る: スカートは下へ深くなる縦ひだ、胴は腰の寄りじわ、袖は肘のしわ。"""
    zw, ze = f.z(1.05), f.z(0.53)
    for o in coll.objects:
        part = o.get("part", "")
        me = o.data
        if part in ("skirt", "hem", "body"):
            for v in me.vertices:
                c = v.co
                r = Vector((c.x, c.y - f.cy, 0))
                if r.length < 1e-5:
                    continue
                th = math.atan2(r.x, r.y)
                if part == "body":
                    k = math.exp(-((c.z - zw - 0.035) / 0.045) ** 2)
                    d = 0.0030 * k * math.sin(th * 26 + 3 * math.sin(th * 5)) * math.sin((c.z - zw) * 60 + 1)
                    d = max(d, -0.0006)
                else:
                    t = min(max((zw - c.z) / (zw - ze), 0.0), 1.0)
                    wave = math.sin(th * 14 + 1.3 * math.sin(th * 3)) + 0.3 * math.sin(th * 33 + 2)
                    d = (0.002 + 0.019 * t ** 1.1) * wave * min(1.0, t * 5 + 0.25)
                    d = max(d, -0.009 * t)
                v.co += r.normalized() * d
        elif part.startswith("sleeve"):
            elbow = f.x(0.33)
            for v in me.vertices:
                c = v.co
                radial = Vector((0, c.y - f.arm_y, c.z - (f.z(1.378) - 0.006)))
                if radial.length < 1e-5:
                    continue
                x = abs(c.x)
                k = math.exp(-((x - elbow) / 0.04) ** 2) + 0.7 * math.exp(-((x - f.x(0.49)) / 0.025) ** 2)
                a = math.atan2(radial.z, radial.y)
                v.co += radial.normalized() * max(0.0, 0.0034 * k * math.sin(x * 330 + 2.2 * math.sin(a * 2)))
        me.update()


def puffs(f, m):
    """長袖の上に重ねるパフスリーブと、袖口の白いカフス。"""
    for s, side in ((1, "R"), (-1, "L")):
        def axis(x):
            t = min(max((x - f.x(0.33)) / (f.x(0.52) - f.x(0.33)), 0), 1)
            return Vector((s * x, f.arm_y + 0.001 + 0.016 * t, f.z(1.378) - 0.006 - 0.004 * t))

        def rad(x):
            o = axis(x)
            rr = [f._ray(f.arms[s], o, Vector((0, math.cos(i * math.pi / 8), math.sin(i * math.pi / 8))), 0.08)
                  for i in range(16)]
            rr = sorted(r for r in rr if r)
            return rr[len(rr) // 2] if rr else 0.03

        n, k = 64, 16
        xa, xb = f.x(0.118), f.x(0.225)
        r0, r1 = rad(f.x(0.16)) + 0.012, rad(xb) + 0.012
        rows = []
        for j in range(k):
            t = j / (k - 1)
            bulge = max(0.0, math.sin(math.pi * (0.08 + 0.92 * t))) ** 0.8
            gather = 1 - math.sin(math.pi * t) * 0.6
            row = []
            for i in range(n):
                a = 2 * math.pi * i / n
                r = r0 + (r1 - r0) * t + 0.020 * bulge + 0.0035 * gather * math.sin(a * 13 + 1.5 * math.sin(a * 3))
                row.append(axis(xa + (xb - xa) * t) + Vector((0, math.cos(a), math.sin(a))) * r)
            rows.append(row)
        f.grid("puff_" + side, rows, m["black"], "arm", part="puff")
        ring = [p.copy() for p in rows[-1]]
        f.tube("puff_band_" + side, [axis(xb) + (p - axis(xb)) * 0.99 for p in ring], 0.0045, m["white"], "arm",
               closed=True, part="trim")
        # カフス
        x0, x1 = f.x(0.468), f.x(0.515)
        cuff = []
        for x, g in ((x0, 0.012), ((x0 + x1) / 2, 0.0125), (x1, 0.012)):
            cuff.append([axis(x) + Vector((0, math.cos(a), math.sin(a) * 0.85)) * (rad(x) + g)
                         for a in (2 * math.pi * i / 40 for i in range(40))])
        f.grid("cuff_" + side, cuff, m["white"], "arm", part="cuff")
        radial = [(p - axis(x1)).normalized() for p in cuff[-1]]
        f.frill("cuff_frill_" + side, [p.copy() for p in cuff[-1]],
                [d * 0.55 + Vector((s, 0, 0)) * 0.8 for d in radial], radial, 0.022, m["frill"], "arm", pleats=14)


def button(name, c, n, r):
    """丸ボタンの (名前, 頂点, 面)。"""
    a, u, n = V.frame_of(n)
    N = 16
    verts = [c + (a * math.cos(t) + u * math.sin(t)) * (r * k) + n * h
             for k, h in ((1.0, 0.0), (0.8, r * 0.55)) for t in (2 * math.pi * i / N for i in range(N))]
    verts.append(c + n * r * 0.7)
    faces = [(i, (i + 1) % N, N + (i + 1) % N, N + i) for i in range(N)]
    faces += [(N + i, N + (i + 1) % N, 2 * N) for i in range(N)]
    return name, verts, faces


def fbow(f, name, c, normal, w, m, weights, tail=1.0, roll=0.0, hang=False):
    """vr_maid のリボンを作って衣装の部品にする。"""
    before = set(bpy.data.objects)
    V.bow(name, c, normal, w, m, tail=tail, roll=roll)
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = "trim"
        f.bind(o, weights, hang)
        o.modifiers.move(o.modifiers.find("arm"), 0)


def collar(f, coll, m):
    """詰め襟の下に重ねる白い丸襟 (前で左右に分かれる)。胸の中の一点から服の面をなぞって置く。"""
    s = Surf([o for o in coll.objects if o.get("part") in ("body", "apron", "strap")])
    c = Vector((0, f.neck_y, f.z(1.27)))
    r0 = max(math.hypot(v.co.x, v.co.y - f.neck_y) for o in coll.objects if o.name.endswith("stand_collar")
             for v in o.data.vertices if abs(v.co.x) < 0.006 and v.co.y > f.neck_y and v.co.z < f.z(1.43))

    def ray(th, phi, gap):
        d = Vector((math.sin(th) * math.cos(phi), math.cos(th) * math.cos(phi), math.sin(phi)))
        h = s.t.ray_cast(c + d * 0.5, -d)
        return None if h[0] is None else h[0] + d * gap

    for sx in (1, -1):
        rows = [[], [], [], [], []]
        for a in range(33):
            u = a / 32                                   # 0 = 前の中心, 1 = 後ろの中心
            th = sx * (0.02 + u * (math.pi - 0.02))
            lo, hi = math.radians(5), math.radians(89)
            for _ in range(20):                          # 首まわりの半径になる角度
                mid = (lo + hi) / 2
                p = ray(th, mid, 0)
                if p is not None and math.hypot(p.x, p.y - f.neck_y) > r0 + 0.004:
                    lo = mid
                else:
                    hi = mid
            start = ray(th, lo, 0.004)
            width = 0.040 * (0.35 + 0.65 * T.smooth01(u / 0.2) ** 0.5)
            span = width / max((start - c).length, 0.05)
            for k, row in enumerate(rows):
                t = k / 4
                row.append(ray(th, lo - span * t, 0.012 + 0.003 * math.sin(t * math.pi)) or start)
        f.grid("round_collar", rows, m["white"], "torso", 0.0008, loop=False, part="collar")
        edge = [r[0] for r in rows] + rows[-1][1:]
        f.tube("round_collar_lace", [p + Vector((0, 0, 0.001)) for p in edge], 0.0022, m["lace"], "torso", part="trim")


def stand_collar(f, coll, m):
    """首に沿って閉じる黒い詰め襟 (上の縁に白い細い線)。"""
    for o in [o for o in coll.objects if "_collar" in o.name and not o.name.endswith("round_collar")
              and "round_collar" not in o.name]:
        bpy.data.objects.remove(o)
    s = Surf([o for o in coll.objects if o.get("part") == "body"])
    c = Vector((0, f.neck_y, f.z(1.27)))
    n, k, rows = 72, 7, []
    zt = f.z(1.447)
    for i in range(n):
        th = 2 * math.pi * i / n
        d = Vector((math.sin(th), math.cos(th), 0))
        neck = max(f._ray(f.torso, Vector((0, f.neck_y, z)), d, 0.07) or 0.028 for z in (f.z(1.43), zt))
        neck = min(neck, 0.040)
        top = Vector((0, f.neck_y, zt - 0.006 * max(0.0, math.cos(th)))) + d * (neck + 0.0048)
        v1 = (top - c).normalized()
        v0 = Vector((d.x * math.cos(1.0), d.y * math.cos(1.0), math.sin(1.0)))
        lo, hi = math.radians(5), math.radians(89)
        for _ in range(20):                                  # 身頃の上で首まわりになる向き
            mid = (lo + hi) / 2
            v = Vector((d.x * math.cos(mid), d.y * math.cos(mid), math.sin(mid)))
            h = s.t.ray_cast(c + v * 0.5, -v)
            if h[0] is not None and math.hypot(h[0].x, h[0].y - f.neck_y) > neck + 0.050:
                lo, v0 = mid, v
            else:
                hi = mid
        col = []
        for j in range(k - 1):
            v = v0.slerp(v1, j / (k - 1))
            hits = [t.ray_cast(c + v * 0.5, -v) for t in (s.t, f.torso)]
            r = max([(h[0] - c).length + 0.005 for h in hits if h[0] is not None] or [(top - c).length])
            col.append(c + v * r)
        rows.append(col + [top])
    top = [r[-1] for r in rows]
    f.grid("stand_collar", [[r[j] for r in rows] for j in range(k)], m["black"], "torso", 0.0007, part="collar")
    f.tube("stand_edge", top, 0.0018, m["white"], "torso", closed=True, part="trim")


def apron(f, coll, m):
    s = Surf([o for o in coll.objects if o.get("part") in ("body", "skirt", "hem")])
    sw = lambda p: f.skirt_weights(p)
    zw = f.z(1.05)
    # ---- 前掛け (ひだつき)
    nu, nv = 49, 26
    zb = f.z(0.70)

    def point(q, t):
        half = (0.078 + 0.060 * T.smooth01(t * 1.5)) * (1 if t < 0.72 else math.sqrt(max(0.05, 1 - ((t - 0.72) / 0.36) ** 2)))
        x = q * half
        z = zw - 0.012 + (zb - zw) * t + 0.010 * q * q * t
        return x, z

    grid = []
    for i in range(nu):
        q = i / (nu - 1) * 2 - 1
        col = []
        for j in range(nv):
            x, z = point(q, j / (nv - 1))
            p = s.at(x, z, gap=0.0)
            col.append(p if p else Vector((x, 0.1, z)))
        grid.append(col)
    # 布は服のひだの山に乗り、谷には沈まない
    for _ in range(4):
        for j in range(nv):
            ys = [grid[i][j].y for i in range(nu)]
            for i in range(1, nu - 1):
                grid[i][j].y = max(ys[i], (ys[i - 1] + ys[i + 1]) / 2)
    for i in range(nu):
        q = i / (nu - 1) * 2 - 1
        for j in range(nv):
            t = j / (nv - 1)
            grid[i][j].y += 0.009 + 0.0045 * t * math.sin(q * math.pi * 7) + 0.0015 * math.sin(q * 23) * (1 - t)
    f.grid("apron", grid, m["white"], sw, 0.0008, loop=False, part="apron", hang=True)
    border = [grid[0][j] for j in range(1, nv)] + [grid[i][-1] for i in range(1, nu)] + \
             [grid[-1][j] for j in range(nv - 2, 0, -1)]
    cen = Vector((0, 0, zw - 0.07))
    outs = [Vector((p.x, 0, p.z - cen.z)).normalized() for p in border]
    front = [Vector((0, 1, 0))] * len(border)
    f.frill("apron_frill", [p + Vector((0, 0.001, 0)) for p in border], outs, front, 0.030, m["frill"], sw,
            closed=False, pleats=34, hang=True)
    f.tube("apron_lace", [p + Vector((0, 0.003, 0)) for p in border], 0.0022, m["lace"], sw, part="trim", hang=True)
    # ポケットとうさぎの刺しゅう
    for sx in (1, -1):
        rows = []
        for j in range(5):
            t = j / 4
            row = []
            for i in range(9):
                u = i / 8 * 2 - 1
                x = sx * 0.062 + u * 0.028 * (1 - 0.25 * t * t * u * u)
                z = zw - 0.095 - 0.050 * t * (1 - 0.18 * u * u)
                i_ = (x / 0.138 + 1) / 2 * (nu - 1)
                j_ = (z - zw + 0.012) / (zb - zw) * (nv - 1)
                y = max(grid[min(max(int(i_) + a, 0), nu - 1)][min(max(int(j_) + b, 0), nv - 1)].y
                        for a in (0, 1) for b in (0, 1))
                row.append(Vector((x, y + 0.006, z)))
            rows.append(row)
        f.grid("pocket", rows, m["white"], sw, 0.0008, loop=False, part="apron", hang=True)
        f.tube("pocket_top", [p + Vector((0, 0.002, 0)) for p in rows[0]], 0.0026, m["pink"], sw, part="trim", hang=True)
        fbow(f, "pocket_bow", rows[0][4] + Vector((0, 0.006, -0.002)), Vector((0, 1, 0)), 0.018, m["pink"], sw,
             tail=0.9, hang=True)
    # ---- 胸当てと肩ひも
    z0, z1 = zw + 0.012, f.z(1.215)
    bib = []
    for j in range(9):
        t = j / 8
        half = 0.052 + 0.016 * t
        z = z0 + (z1 - z0) * t
        bib.append([s.at(half * (i / 6 - 1), z, gap=0.011) or Vector((half * (i / 6 - 1), 0.1, z)) for i in range(13)])
    f.grid("bib", bib, m["white"], "torso", 0.0008, loop=False, part="apron")
    f.tube("bib_top", [p + Vector((0, 0.002, 0)) for p in bib[-1]], 0.0028, m["lace"], "torso", part="trim")
    f.frill("bib_frill", [p.copy() for p in bib[-1]], [Vector((0, 0.1, 1))] * 13, [Vector((0, 1, 0))] * 13,
            0.016, m["frill"], "torso", closed=False, pleats=10)
    top_z = f.z(1.36)
    for sx in (1, -1):
        def strap(side):
            pts = []
            for k in range(13):
                t = k / 12
                z = (z0 if side > 0 else zw) + (top_z - (z0 if side > 0 else zw)) * t
                x = sx * ((0.048 if side > 0 else 0.022) + (0.022 if side > 0 else 0.050) * t ** 1.2)
                p = s.at(x, z, side, 0.013)
                if p:
                    pts.append(p)
            return pts

        fr, bk = strap(1), strap(-1)
        h = s.t.ray_cast(Vector((sx * 0.072, f.neck_y, f.z(1.45))), Vector((0, 0, -1)))
        over = [h[0] + Vector((0, 0, 0.012))] if h[0] is not None else []
        path = fr + over + bk[::-1]
        for _ in range(2):
            path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, len(path) - 1)] + [path[-1]]
        nrm = [Vector((0, p.y - f.cy, max(0.0, p.z - f.z(1.3)) * 2)).normalized() for p in path]
        f.grid("strap", [[p + Vector((dx, 0, 0)) + n * (0.0015 if dx == 0 else 0) for dx in (-0.009, 0, 0.009)]
                         for p, n in zip(path, nrm)], m["white"], "torso", 0.0007, loop=False, part="strap")
        outs = [(Vector((sx, 0, 0)) + n * 0.55) * (0.25 + 0.75 * max(0.0, math.sin(math.pi * i / (len(path) - 1))) ** 0.5)
                for i, n in enumerate(nrm)]
        f.frill("strap_frill", [p + Vector((sx * 0.008, 0, 0)) + n * 0.003 for p, n in zip(path, nrm)], outs, nrm, 0.018, m["frill"], "torso",
                closed=False, pleats=22)
    # ---- 腰帯と背中の大きなリボン・たれ紐
    for z, mm, gap, nm in ((zw - 0.004, "white", 0.009, "waist"),):
        rows = [[s.around(z + dz, 2 * math.pi * i / 72, f.cy, 0.0075 + g + gap * max(0.0, math.cos(2 * math.pi * i / 72)) ** 2)
                 for i in range(72)]
                for dz, g in ((-0.028, 0.0), (-0.011, 0.002), (0.0, -0.001), (0.011, 0.002), (0.028, 0.0))]
        f.grid(nm, rows, m[mm], "torso", 0.0008, part="sash")
        for k in (0, -1):
            f.tube(nm + "_edge", rows[k], 0.0022, m["lace"], "torso", closed=True, part="trim")
    back = s.around(zw, math.pi, f.cy, 0.016)
    fbow(f, "back_bow", back, Vector((0, -1, 0)), 0.105, m["white"], "torso", tail=0.0)
    for sx in (1, -1):
        rows = []
        for k in range(15):
            t = k / 14
            z = zw - 0.012 - 0.27 * t
            x = sx * (0.012 + 0.070 * t ** 1.3 + 0.008 * math.sin(t * 7))
            p = s.at(x, z, -1, 0.014 + 0.012 * t) or back
            w = 0.010 + 0.014 * t
            rows.append([p + Vector((dx * w, -0.004 * math.cos(dx * 4) * math.sin(t * 9), 0.006 * abs(dx) if k == 14 else 0))
                         for dx in (-1, -0.5, 0, 0.5, 1)])
        f.grid("tie", rows, m["white"], sw, 0.0008, loop=False, part="trim", hang=True)
    # ---- 襟もとのリボンと胸のボタン
    p = s.at(0, f.z(1.318), gap=0.023)
    if p:
        fbow(f, "neck_bow", p, Vector((0, 1, 0.2)), 0.040, m["pink"], "torso", tail=1.6)
    for z in (1.275, 1.248, 1.221):
        q = s.at(0, f.z(z), gap=0.003)
        if q:
            f.mesh(*button("btn", q, Vector((0, 1, 0)), 0.0055), m["pink2"], "torso", part="trim")
    # ---- 背中の合わせ (閉じた前立てとボタン)
    line = [s.at(0, f.z(1.07 + 0.30 * k / 12), -1, 0.0015) for k in range(13)]
    f.tube("back_placket", [p for p in line if p], 0.0024, m["fold"], "torso", part="trim")
    for z in (1.12, 1.18, 1.24, 1.30):
        q = s.at(0, f.z(z), -1, 0.004)
        if q:
            f.mesh(*button("back_btn", q, Vector((0, -1, 0)), 0.005), m["white"], "torso", part="trim")
    # ---- 白い丸いしっぽ
    zt = f.z(0.945)
    base = s.at(0, zt, -1, 0.0) or Vector((0, -0.12, zt))
    c = base + Vector((0, -0.046, -0.012))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    bm.verts.ensure_lookup_table()
    verts = []
    for v in bm.verts:
        d = v.co.normalized()
        fuzz = math.sin(d.x * 17 + 1) * math.sin(d.y * 19) * math.sin(d.z * 16 + 2)
        verts.append(c + d * (0.058 + 0.008 * abs(fuzz) ** 0.5))
    faces = [[v.index for v in fc.verts] for fc in bm.faces]
    bm.free()
    f.mesh("pompon", verts, faces, m["white"], sw, line=0.0011, part="other", hang=True)


def build_dress(f):
    m = mats()
    mat0 = f.mat                                             # 型の派生色が小数でも材質名を作れるように
    f.mat = lambda rgb, *a, **k: mat0(tuple(int(round(c)) for c in rgb), *a, **k)
    T.dress(f, BLACK, length=0.50, sleeve=1.0, ease=0.009, flare=0.085, collar="stand", collar_color=BLACK,
            neck=0.033, frill=False, sash_color=BLACK)
    coll = f.coll
    wrinkle(f, coll)
    T.clear_under(f, list(coll.objects))
    puffs(f, m)
    stand_collar(f, coll, m)
    apron(f, coll, m)
    collar(f, coll, m)
    # 裾のレースと白フリル
    skirt_ob = next(o for o in coll.objects if o.name.endswith("_skirt_tier"))
    zmin = min(v.co.z for v in skirt_ob.data.vertices)
    ring = sorted((v.co.copy() for v in skirt_ob.data.vertices if v.co.z < zmin + 1e-3),
                  key=lambda p: math.atan2(p.x, p.y - f.cy))
    out = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in ring]
    w = lambda p: f.skirt_weights(p)
    f.frill("hem_frill", [p - o * 0.003 + Vector((0, 0, 0.004)) for p, o in zip(ring, out)],
            [o * 0.25 + Vector((0, 0, -1)) for o in out], out, 0.026, m["frill"], w, pleats=60, hang=True)
    for dz, r, mm in ((0.030, 0.0030, "white"), (0.046, 0.0018, "lace")):
        pts = [Surf([skirt_ob]).around(zmin + dz, 2 * math.pi * i / 144, f.cy, 0.0022) for i in range(144)]
        f.tube("hem_line", pts, r, m[mm], w, closed=True, part="hemline", hang=True)
    # 靴下 (横じま) と靴
    T.socks(f, WHITE, top_z=0.70, band=(52, 48, 68), ease=0.0016)
    stripe_socks(f, coll, cloth("blue_sock_dark", (84, 100, 156), shadow=(0.66, 0.6, 0.82)))
    T.shoes(f, color=(36, 32, 46), sole_color=(28, 24, 34), style="strap", accent=(62, 54, 78), gloss=0.8)


def stripe_socks(f, coll, dark):
    top, h = f.z(0.70) - 0.022, 0.036
    for o in [o for o in coll.objects if o.get("part", "").startswith("socks")]:
        o.data.materials.append(dark)                        # 2: 輪郭線の後ろに足す
        idx = len(o.data.materials) - 1
        bm = bmesh.new()
        bm.from_mesh(o.data)
        for k in range(20):
            z = top - h * k
            bmesh.ops.bisect_plane(bm, geom=list(bm.faces) + list(bm.edges) + list(bm.verts),
                                   plane_co=(0, 0, z), plane_no=(0, 0, 1))
        for x in bm.faces:
            z = x.calc_center_median().z
            if z < top and int((top - z) / h) % 2 == 0 and z > f.z(0.12):
                x.material_index = idx
        bm.to_mesh(o.data)
        bm.free()


# ---------------------------------------------------------------- 髪と頭の飾り
# 根元から毛先まで水色で通す (毛先はわずかに青みを足す)
HAIR_PAL = {"stops": [0.0, 0.16, 0.45, 0.75, 1.0],
            "grad": [(160, 208, 244), (184, 228, 250), (170, 218, 248), (156, 204, 246), (164, 196, 246)],
            "dark": (112, 164, 224), "light": (232, 248, 255), "ring": (242, 252, 255),
            "shadow": (0.66, 0.74, 0.90), "shadow_back": (0.64, 0.72, 0.90)}


def make_hair(arm, face, body, head):
    style = dict(maid_hair.definition("long"), palette=HAIR_PAL)
    b = hair_style.Builder(V, head, face, body, style, length=0.76, volume=0.95)
    A, B = b.build()
    head_m, back_m = b.materials("blue_")
    hm, back = A.mesh("blue_headhair", head_m), B.mesh("blue_back_hair", back_m)
    for o in (hm, back):
        maid_hair.attach(arm, o)
        V.add_outline(o, 0.0009)
    return hm, back


def loft(name, spine, widths, thick, mat_, arm, front=Vector((0, 1, 0)), seg=20, line=0.001):
    """平たい断面の筒 (ウサ耳・ぬいぐるみの耳)。"""
    path = V.bez(spine, 8)
    n = len(path)
    rows = []
    for i, p in enumerate(path):
        t = i / (n - 1)
        d = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = d.cross(front).normalized()
        nr = side.cross(d).normalized()
        w = float(np.interp(t, [k for k, _ in widths], [v for _, v in widths]))
        rows.append([p + side * (math.cos(a) * w / 2) + nr * (math.sin(a) * thick * min(1, w / 0.02))
                     for a in (2 * math.pi * k / seg for k in range(seg))])
    faces = [(r * seg + k, r * seg + (k + 1) % seg, (r + 1) * seg + (k + 1) % seg, (r + 1) * seg + k)
             for r in range(n - 1) for k in range(seg)]
    faces += [tuple(range(seg))[::-1], tuple(range((n - 1) * seg, n * seg))]
    return V.mesh_obj(name, [p for r in rows for p in r], faces, mat_, line=line,
                      group=HEAD if arm else None, arm=arm)


def cover_ears(face, head, hairs):
    """耳の根元に刺さる髪を外へ逃がし、尖った先だけを髪の間から出す。"""
    skin = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
    t = V.bvh_of(face, mats=skin)
    for o in hairs:
        for v in o.data.vertices:
            c = v.co
            if not (head.z - 0.01 < c.z < head.z + 0.085 and head.y - 0.04 < c.y < head.y + 0.035 and abs(c.x) > 0.05):
                continue
            s = 1 if c.x > 0 else -1
            h = t.ray_cast(Vector((s * 0.5, c.y, c.z)), Vector((-s, 0, 0)))
            if h[0] is not None and abs(h[0].x) + 0.005 > abs(c.x) and abs(h[0].x) < 0.110:
                c.x = s * (abs(h[0].x) + 0.005)


def head_items(arm, head, hairs):
    m = mats()
    bvh = V.bvh_of(hairs[0])
    center = Vector((0, head.y + 0.002, head.z + 0.085))

    def onhead(th, yoff, out):
        d = Vector((math.sin(th), yoff, math.cos(th))).normalized()
        hit = bvh.ray_cast(center + d * 0.5, -d)
        return (hit[0] if hit[0] else center + d * 0.13) + d * out

    pts = [onhead(math.radians(-72 + 144 * i / 36), -0.02, 0.005) for i in range(37)]
    for _ in range(8):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    V.tube("band", pts, 0.0065, m["ear"], group=HEAD, arm=arm)
    # ウサ耳: 右は立て、左は先を少し折る
    widths = [(0, 0.022), (0.15, 0.034), (0.55, 0.054), (0.82, 0.044), (1.0, 0.006)]
    for s in (1, -1):
        b = onhead(math.radians(s * 27), -0.02, -0.004)
        if s > 0:
            rel = [(0, 0, 0), (0.014, -0.006, 0.052), (0.030, -0.014, 0.112), (0.046, -0.022, 0.170), (0.056, -0.028, 0.208)]
        else:
            rel = [(0, 0, 0), (0.014, -0.006, 0.055), (0.030, -0.010, 0.110), (0.058, -0.002, 0.148), (0.100, 0.020, 0.140)]
        sp = [b + Vector((s * x, y, z)) for x, y, z in rel]
        loft("ear", sp, widths, 0.0085, m["ear"], arm)
        inner = [p + Vector((0, 0.0085, 0)) for p in sp]
        inner[0] = inner[0].lerp(inner[1], 0.45)
        inner[-1] = inner[-1].lerp(inner[-2], 0.3)
        loft("ear_in", inner, [(0, 0.008), (0.5, 0.028), (0.85, 0.018), (1.0, 0.003)], 0.0022, m["earin"], arm, line=0)
    # 黒いリボン (左右の横髪) と桃色の飾り
    def on_hair(x, z, lift):
        hit = bvh.ray_cast(Vector((x, 0.6, head.z + z)), Vector((0, -1, 0)))
        y = max(bvh.ray_cast(Vector((x + dx, 0.6, head.z + z + dz)), Vector((0, -1, 0)))[0].y
                for dx in (-0.008, 0, 0.008) for dz in (-0.008, 0, 0.008)
                if bvh.ray_cast(Vector((x + dx, 0.6, head.z + z + dz)), Vector((0, -1, 0)))[0]) if hit[0] else head.y + 0.06
        return Vector((x, y + lift, head.z + z))

    black = cloth("blue_ribbon_black", (34, 30, 44), shadow=(0.6, 0.55, 0.7), rim=0.3)
    for s in (1, -1):
        p = on_hair(s * 0.084, 0.152, 0.014)
        V.bow("hair_bow", p, Vector((s * 0.55, 1, 0.15)), 0.046, black, tail=2.1, roll=-s * 0.3, group=HEAD, arm=arm)
        V.heart("hair_bow_gem", p + Vector((s * 0.006, 0.014, 0)), Vector((s * 0.5, 1, 0.1)), 0.010, m["pink2"],
                group=HEAD, arm=arm)

    def flower(c, n, r):
        a, u, n = V.frame_of(n)
        for k in range(5):
            t = 2 * math.pi * k / 5 + 0.3
            d = a * math.cos(t) + u * math.sin(t)
            V.heart("flower_petal", c + d * r * 0.72, n, r * 0.62, m["pink"], depth=0.3,
                    roll=t - math.pi / 2, group=HEAD, arm=arm)
        V.heart("flower_core", c + n * r * 0.35, n, r * 0.34, m["white"], group=HEAD, arm=arm)

    flower(on_hair(0.052, 0.170, 0.009), Vector((0.45, 1, 0.3)), 0.020)
    flower(on_hair(0.072, 0.192, 0.008), Vector((0.6, 1, 0.5)), 0.012)
    for k, dz in enumerate((0.0, -0.017)):
        a = on_hair(-0.064, 0.140 + dz, 0.007)
        b = on_hair(-0.036, 0.150 + dz, 0.007)
        V.tube("hair_pin", [a, (a + b) / 2 + Vector((0, 0.004, 0)), b], 0.0036, m["pink" if k == 0 else "pink2"],
               group=HEAD, arm=arm)


# ---------------------------------------------------------------- ポーズとぬいぐるみ
def pose(arm):
    bpy.context.view_layer.update()
    # 右手: ぬいぐるみを胸の下で支える
    V.ik(arm, "R", Vector((0.130, 0.200, 1.050)), Vector((0.8, -0.35, -0.7)), 0)
    V.aim_hand(arm, "R", (-0.85, 0.45, 0.15), (-0.15, -0.15, 0.95))
    V.curl_fingers(arm, "R", {"Index": (18, 26, 18), "Middle": (24, 32, 22), "Ring": (30, 38, 24), "Little": (34, 40, 26)})
    # 左手: 体の横へ自然に下ろす
    V.ik(arm, "L", Vector((-0.270, 0.040, 0.880)), Vector((-0.6, -0.8, 0.1)), 0)
    V.aim_hand(arm, "L", (-0.30, 0.10, -0.95), (0.95, 0.15, -0.30))
    V.curl_fingers(arm, "L", {"Index": (8, 14, 10), "Middle": (14, 22, 14), "Ring": (20, 28, 18), "Little": (22, 28, 18)})
    V.rot_world(arm, "J_Bip_C_Neck", V.Q((0, 1, 0), -2))
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), -5))
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, "J_Bip_%s_UpperLeg" % side, V.Q((0, 1, 0), s * 1.0))


def ellipsoid(name, c, r, mat_, rot=None, line=0.001):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    bm.verts.ensure_lookup_table()
    R = rot or Matrix.Identity(3)
    verts = [c + R @ Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2])) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return V.mesh_obj(name, verts, faces, mat_, line=line)


def plush(arm):
    m = mats()
    hand = V.pbhead(arm, "J_Bip_R_Middle1").lerp(V.pbhead(arm, "J_Bip_R_Hand"), 0.3)
    o = hand + Vector((-0.012, 0.028, 0.050))          # 胴の中心
    before = set(bpy.data.objects)
    R = Matrix.Rotation(math.radians(9), 3, "Y")
    at = lambda x, y, z: o + R @ Vector((x, y, z))
    ellipsoid("plush_body", o, (0.043, 0.036, 0.047), m["plush"], R)
    head = at(0, 0.006, 0.076)
    ellipsoid("plush_head", head, (0.052, 0.045, 0.044), m["plush"], R)
    for s in (1, -1):
        ellipsoid("plush_leg", at(s * 0.028, 0.026, -0.034), (0.018, 0.028, 0.017), m["plush"], R)
        ellipsoid("plush_arm", at(s * 0.040, 0.020, 0.008), (0.014, 0.018, 0.028), m["plush"],
                  Matrix.Rotation(math.radians(s * 28), 3, "Y") @ R)
        ellipsoid("plush_eye", at(s * 0.019, 0.048, 0.082), (0.0062, 0.004, 0.0078), m["eye"], R, line=0)
        ellipsoid("plush_glint", at(s * 0.019 + 0.002, 0.0523, 0.085), (0.0022, 0.0012, 0.0022), m["white"], R, line=0)
        ellipsoid("plush_cheek", at(s * 0.031, 0.042, 0.066), (0.0085, 0.003, 0.0055), m["pink2"], R, line=0)
        tip = (s * 0.052, -0.008, 0.190) if s > 0 else (s * 0.085, 0.006, 0.150)
        sp = [at(s * 0.020, 0, 0.108), at(s * 0.032, -0.004, 0.150), at(*tip)]
        loft("plush_ear", sp, [(0, 0.020), (0.55, 0.031), (1.0, 0.012)], 0.0075, m["plush"], None)
        loft("plush_earin", [p + Vector((0, 0.0076, 0)) for p in sp],
             [(0, 0.006), (0.55, 0.016), (1.0, 0.004)], 0.0016, m["pink2"], None, line=0)
    ellipsoid("plush_muzzle", at(0, 0.044, 0.064), (0.017, 0.010, 0.012), m["white"], R, line=0.0005)
    ellipsoid("plush_nose", at(0, 0.0545, 0.069), (0.0052, 0.003, 0.0038), m["pink"], R, line=0)
    V.bow("plush_bow", at(0, 0.043, 0.036), Vector((0, 1, 0)), 0.030, m["pink"], tail=1.0)
    coll = bpy.data.collections.new("plush")
    bpy.context.scene.collection.children.link(coll)
    bpy.context.view_layer.update()
    for ob in set(bpy.data.objects) - before:
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        mw = ob.matrix_world.copy()
        ob.parent, ob.parent_type, ob.parent_bone = arm, "BONE", "J_Bip_R_Hand"
        bpy.context.view_layer.update()
        ob.matrix_world = mw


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
    head = V.pbhead(arm, HEAD)
    full = (2.08, (0, 0, 0.955), (900, 1500))
    views = {"front": (0,) + full, "angle": (35,) + full, "back": (180,) + full,
             "face": (0, 0.64, (0, 0, head.z + 0.095), (1200, 1200)),
             "chest": (20, 0.62, (0, 0, 1.17), (1000, 1000)), "hip": (140, 0.7, (0, 0, 0.95), (900, 900)),
             "feet": (25, 0.5, (0, 0, 0.17), (900, 900)), "ear": (65, 0.2, (0.05, 0, head.z + 0.06), (700, 700))}
    only = [a.split("=")[1].split(",") for a in ARGS if a.startswith("--views=")]
    only = only[0] if only else ["front", "angle", "back", "face"]
    scale = 0.6 if QUICK else 1.0
    for name in only:
        yaw, size, tgt, res = views[name]
        y = math.radians(yaw)
        tgt = Vector(tgt)
        co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        sc.render.resolution_x, sc.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
        sc.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)
        V.background(sc.render.filepath)
    if {"front", "angle", "back", "face"} <= set(only):
        compare()


def compare():
    """正面・斜め・後ろ・顔を横に並べる。"""
    ims = []
    for n in ("front", "angle", "back", "face"):
        im = bpy.data.images.load(os.path.join(OUT, n + ".png"))
        ims.append(V.get_px(im))
        bpy.data.images.remove(im)
    H = max(a.shape[0] for a in ims)
    ims = [np.pad(a, (((H - a.shape[0]) // 2, H - a.shape[0] - (H - a.shape[0]) // 2), (0, 0), (0, 0)),
                  constant_values=1) for a in ims]
    a = np.concatenate(ims, 1)
    out = bpy.data.images.new("cmp", a.shape[1], H, alpha=True)
    out.pixels.foreach_set(np.ascontiguousarray(a[::-1], np.float32).ravel())
    out.filepath_raw, out.file_format = os.path.join(OUT, "compare.png"), "PNG"
    out.save()
    bpy.data.images.remove(out)


def build():
    arm, body, face, head = load()
    outfits.OUTFITS["chara_blue"] = "黒ワンピースとエプロン"
    outfits._BUILDERS["chara_blue"] = build_dress
    ctx = outfits.Ctx(V, arm, body, head)
    outfits.build_outfit("chara_blue", ctx)
    outfits.follow_underwear(ctx)
    V.add_outline(body, 0.00105)
    hairs = make_hair(arm, face, body, head)
    cover_ears(face, head, hairs)
    head_items(arm, head, hairs)
    pose(arm)
    maid_hair.settle(V, arm, hairs)
    plush(arm)
    return arm


if __name__ == "__main__":
    arm = build()
    render(arm)
    if not QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "blue.blend"), compress=True)
    print("DONE")
