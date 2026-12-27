"""高精細版の部品 (hq_body / hq_face / hq_hair) を 1 体に組み上げる。衣装はメイド服。

blender -b --factory-startup --python-exit-code 1 --python hq_girl.py [-- --only front,face]
出力: output/hq/girl/ (front, angle, side, back, face の png と girl.blend, girl.glb)
--check DIR を付けると、首・表情などの確認用画像を DIR に出す。
"""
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
import hq_body
import hq_face
import hq_hair
import girl_maid as maid

OUT = os.path.join(HERE, "output", "hq", "girl")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None
CHECK = ARGS[ARGS.index("--check") + 1] if "--check" in ARGS else None
V = Vector
TAU = math.tau

# 髪の色 (基本, 影, 毛先, 天使の輪)
LAVENDER = ((206, 180, 244), (164, 134, 218), (194, 190, 248), (244, 236, 255))
# キャラの右手は指を体の中心へ向けて親指を上にし、縦の柄を握る (高精細版の手に合わせる)
POSE = {"R": dict(maid.POSE["R"], hand_dir=(0.90, -0.22, 0.38), palm=(0.20, 1.0, 0.0),
                  curl=1.05),
        "L": maid.POSE["L"]}


def build():
    """シーンを作り直し、(body, head, 髪の一覧) を返す。"""
    mb.reset(samples=16, threads=1)
    with mb.group("Body"):
        b = hq_body.HQBody(maid.SIZES, pose=POSE, name="HQGirl")
        head = hq_face.HQHead(b, hq_face.FaceStyle(
            iris=(68, 200, 238), iris_top=(30, 56, 156), brow=(150, 108, 172),
            lash=(68, 40, 70)), name="HQGirlHead")
    hair = hq_hair.make_hair(b, head, "twintail", color=LAVENDER, length=0.60,
                             band_color=(250, 150, 188), outline=False, name="HQGirlHair")
    mb.wear(b, "maid")
    yoke(b)
    with mb.group("Outfit_maid"):
        shoes(b)
        tuck_apron(b)
    with mb.group("Acc"):
        head_acc(b, head, hair)
        tail(b)
        candy(b)
    mb.outline_all()
    return b, head, hair


def yoke(b):
    """ブラウスの胸元から立ち襟までをふさぐ身ごろ。素体の面から切り出すので浮かない。"""
    white = maid.materials()["white"]
    with mb.group("Outfit_maid"):
        hq_body.layer(b, "Yoke", white, off=0.0048, torso=(1.165, 1.222), arm=(0.0, 0.36))
        mb.outline(bpy.data.objects["Yoke"], 0.0010, (112, 92, 128))


def shoes(b):
    """足の面から切り出す丸い靴。maid の管の靴は足に合わないので置き換える。"""
    for o in [o for o in bpy.context.scene.collection.all_objects
              if o.name.startswith(("Shoe", "Sole"))
              or (o.name.startswith(("Bow", "Ribbon")) and o.type == "MESH"
                  and max(v.co.z for v in o.data.vertices) < 0.12)]:
        bpy.data.objects.remove(o)
    k, F = b.k, b.params.foot
    pink = mb.toon("HQShoe", (240, 112, 162), (196, 76, 132))
    sole = mb.toon("HQSole", (255, 244, 248), (214, 196, 220))
    ob = hq_body.layer(b, "HQShoes", pink, off=0.0062, foot=True)
    me = ob.data
    me.materials.append(sole)
    top = 0.052 * F * k
    for v in me.vertices:
        v.co.z = max(min(v.co.z, top), 0.0)          # 履き口は水平に、底は平らに
        if v.co.z < 0.010 * k:
            cx = math.copysign(b.leg_x * k, v.co.x)
            v.co.x = cx + (v.co.x - cx) * 1.07
    bm = bmesh.new()                                 # 底の色の境目をまっすぐにする
    bm.from_mesh(me)
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                           plane_co=(0, 0, 0.011 * k), plane_no=(0, 0, 1))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        if p.center.z < 0.011 * k:
            p.material_index = 1
    ob["line"] = 0.0010 * k
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons])

    def down(x, y):
        hit = bvh.ray_cast(V((x, y, 0.3)), V((0, 0, -1)))[0]
        return None if hit is None else hit + V((0, 0, 0.0015))

    for side in (-1, 1):
        x = side * b.leg_x * k
        y = (0.012 - 0.050 * F) * k
        strap = [down(x + 0.030 * F * k * i / 6, y) for i in range(-6, 7)]
        mb.tube("ShoeStrap", [p for p in strap if p], 0.0052 * F, pink, rb=0.0028, up=(0, 1, 0),
                segs=10, n=24, round_ends=True)
        toe = down(x, (0.012 - 0.092 * F) * k)
        mb.bow(toe + V((0, -0.002, 0.004)), 0.019 * F, mb.toon("HQShoeBow", (255, 178, 206)),
               normal=(0, -0.55, 0.85), up=(0, 1, 0.5), tails=False)


def tuck_apron(b):
    """浮いて見えるエプロン (縁のフリルと飾りも一緒) と背中のリボンを体に寄せる。"""
    objs = [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]
    apron = next(o for o in objs if o.name.split(".")[0] == "Apron")
    bvh = BVHTree.FromPolygons([v.co.copy() for v in apron.data.vertices],
                               [list(p.vertices) for p in apron.data.polygons])

    def near(o, tol):
        d = [bvh.find_nearest(v.co)[3] for v in o.data.vertices]
        return sum(x < tol for x in d) > 0.8 * len(d)

    front = [apron] + [o for o in objs if o.name.startswith(("Frill", "Heart")) and near(o, 0.045)]
    for o in front:
        for v in o.data.vertices:
            v.co -= V((v.co.x, v.co.y, 0)).normalized() * 0.0075
    waist_y = b.torso_point(0.962, math.pi, 0.0).y
    for o in objs:                                     # 背中の大きなリボン
        if o.name.startswith(("Ribbon", "Bow", "Knot")):
            c = sum((v.co for v in o.data.vertices), V()) / len(o.data.vertices)
            if c.y > waist_y and 0.80 * b.k < c.z < 1.02 * b.k:
                for v in o.data.vertices:
                    v.co.y -= 0.012


def tail(b):
    """スカートの裾の下から出る猫のしっぽ。付け根は服の中に隠れる。"""
    black = mb.toon("Black", (78, 62, 84), (50, 40, 62))
    pink = mb.toon("Pink", (255, 178, 206))
    pts = [b.torso_point(0.815, math.pi, -0.015)]
    pts += [b.p(*v) for v in ((0.012, 0.100, 0.725), (0.050, 0.150, 0.610), (0.150, 0.195, 0.515),
                              (0.290, 0.165, 0.505), (0.385, 0.115, 0.600), (0.400, 0.095, 0.745),
                              (0.355, 0.100, 0.830))]
    mb.tube("Tail", pts, [0.011, 0.015, 0.0165, 0.017, 0.0165, 0.0155, 0.0135, 0.009], black,
            segs=18, n=64, round_ends=True)
    mb.bow(b.p(0.402, 0.078, 0.710), 0.042, pink, tail_len=1.3)
    mb.bow(b.p(0.215, 0.160, 0.505), 0.034, pink, tail_len=1.2)


def candy(b):
    """握りこぶしの中を通る柄のキャンディ。"""
    m = maid.materials()
    wrist, d, n, t = b.hand_frame(-1)
    grip = wrist + (d * 0.059 + n * 0.019) * b.k
    axis = (t + V((-0.22, -0.10, 0.10))).normalized()
    mb.tube("Stick", [grip - axis * 0.038, grip + axis * 0.030, grip + axis * 0.098], 0.0036,
            m["white"], segs=10, n=12, round_ends=True)
    c = grip + axis * 0.134
    mb.heart(c, 0.042, m["pink"], up=axis, depth=0.26, name="Candy")
    mb.heart(c + V((0, -0.0124, 0)), 0.024, mb.toon("CandyIn", (255, 146, 184), (224, 108, 160)),
             up=axis, depth=0.14, name="CandyIn")


def head_acc(b, head, hair):
    """ホワイトブリム・猫耳・リボン・ヘアピン。髪の表面に沿わせて置く。"""
    m = maid.materials()
    h, hk, c = b.head_h, b.hk, head.center
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for ob in [head.obj] + [o for o in hair if "_band_" not in o.name]:
        me = ob.data
        n = len(verts)
        verts += [v.co.copy() for v in me.vertices]
        polys += [[n + i for i in p.vertices] for p in me.polygons]
    bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
    del dg

    def on_hair(d, gap=0.0):
        d = V(d).normalized()
        hit = bvh.ray_cast(c + d * (1.5 * h), -d, 1.5 * h)[0]
        return (hit if hit is not None else c + d * (0.55 * h)) + d * gap

    # ホワイトブリム: 房の段差を拾わないように半径をならしてから帯にする
    dirs = [V((math.sin(a), -0.16, math.cos(a))).normalized()
            for a in (math.radians(-68 + 136 * i / 32) for i in range(33))]
    rad = [(on_hair(d) - c).length for d in dirs]
    env = [max(rad[max(i - 2, 0):i + 3]) for i in range(33)]
    for _ in range(6):
        env = [env[0]] + [(env[i - 1] + 2 * env[i] + env[i + 1]) / 4 for i in range(1, 32)] + [env[-1]]
    band = [c + d * (r + 0.004 * hk) for d, r in zip(dirs, env)]
    mb.tube("BrimBand", band, 0.0055 * hk, m["blue"], rb=0.010 * hk, up=(0, 1, 0), segs=14, n=64,
            round_ends=True)
    up = [(p - c).normalized() for p in band]
    for dy, lean, length, waves, mat in ((-0.004, -0.14, 0.034, 15, m["white"]),
                                         (0.012, 0.40, 0.022, 14, m["white"])):
        mb.frill([p + u * 0.003 + V((0, dy, 0)) for p, u in zip(band[2:-2], up[2:-2])],
                 [(u + V((0, lean, 0))).normalized() for u in up[2:-2]], mat,
                 length=length * hk, waves=waves, amp=0.006, normal=(0, 1, 0))

    # 猫耳
    for s in (-1, 1):
        root = on_hair((s * 0.70, 0.10, 0.70), -0.014)
        tip = root + V((s * 0.285 * h, 0.070 * h, 0.390 * h))
        side = (tip - root).normalized().cross(V((0, 1, 0))).normalized()
        for name, mat, sc, dy in (("CatEar", m["black"], 1.0, 0.0),
                                  ("CatEarIn", m["pink"], 0.60, -0.016)):
            rings = []
            for i in range(16):
                t = i / 15
                base = root.lerp(root.lerp(tip, 0.20), 1 - sc)
                p = base.lerp(base.lerp(tip, sc), t) + V((0, dy * 1.9 * (1 - t * 0.6), 0))
                w = 0.200 * h * sc * (1 - t ** 1.7) ** 0.75 + 0.0012
                d = 0.110 * h * sc * (1 - t ** 2) ** 0.6 + 0.0010
                rings.append([p + side * (w * math.cos(TAU * k / 24))
                              + V((0, d * math.sin(TAU * k / 24), 0)) for k in range(24)])
            mb.loft(name, rings, mat)

    # 結び目のリボン (髪の結びのリングの手前)
    for ob in [o for o in hair if "_band_" in o.name]:
        pts = [v.co for v in ob.data.vertices]
        mid = sum(pts, V()) / len(pts)
        s = 1 if mid.x > 0 else -1
        r = max((p - mid).length for p in pts)
        mb.bow(mid + V((s * 0.024, -r - 0.016, -0.008)), 0.052 * hk, m["pink"],
               normal=(s * 0.45, -0.9, 0.10), up=(s * 0.25, 0, 1), tail_len=1.25)

    # ヘアピン
    for s, d in ((-1, (-0.56, -0.66, 0.50)), (1, (0.60, -0.68, 0.42))):
        p = on_hair(d, 0.004)
        nr = (p - c).normalized()
        mb.heart(p, 0.016 * hk, m["hpink"], normal=nr)
        q = on_hair((d[0] * 1.03, d[1], d[2] - 0.22), 0.004)
        nq = (q - c).normalized()
        rt = V((0, 0, 1)).cross(nq).normalized()
        upv = nq.cross(rt).normalized()
        for a in (-1, 1):
            e = (rt + upv * 0.55 * a) * 0.015 * hk
            mb.tube("Pin", [q - e, q + nq * 0.002, q + e], 0.0024,
                    m["white"] if s < 0 else m["blue"], segs=10, n=10, up=nq)


def shots(b, head):
    os.makedirs(OUT, exist_ok=True)
    for name in ("front", "angle", "side", "back"):
        if ONLY is None or name in ONLY:
            mb.shoot(os.path.join(OUT, name + ".png"), name, (900, 1350))
    if ONLY is None or "face" in ONLY:
        mb.shoot(os.path.join(OUT, "face.png"), 8, (1000, 1000),
                 target=head.center + V((0, 0, -0.012)), frame=0.45 * b.hk)


def check_shots(b, head, path):
    """首のつなぎ目と表情の確認画像。"""
    os.makedirs(path, exist_ok=True)
    k = b.k

    def sheet(name, shots_, size):
        paths = []
        for i, kw in enumerate(shots_):
            paths.append(os.path.join(path, f"_{i}.png"))
            expr = kw.pop("expr", None)
            if expr:
                head.set_expression(expr)
            mb.shoot(paths[-1], size=size, **kw)
            head.reset_expression()
        mb.side_by_side(paths, os.path.join(path, name))
        for p in paths:
            os.remove(p)

    neck = dict(target=V((0, 0, 1.235 * k)), frame=0.20)
    hidden = [o for o in bpy.context.scene.collection.all_objects
              if o.name.startswith(("HQGirlHair", "Collar", "Frill"))]
    sheet("neck.png", [dict(view=v, **neck) for v in (0, 40, 90, 180)], (600, 600))
    for o in hidden:
        o.hide_render = True
    sheet("neck_bare.png", [dict(view=v, **neck) for v in (0, 40, 90, 180)], (600, 600))
    for o in hidden:
        o.hide_render = False
    face = dict(target=head.center + V((0, 0, -0.04)), frame=0.26 * b.hk)
    w = b.hand_frame(-1)[0]
    sheet("parts.png", [dict(view=0, target=w + V((0.02, 0, 0.07)), frame=0.24),
                        dict(view=-60, target=w + V((0.02, 0, 0.07)), frame=0.24),
                        dict(view=180, target=w + V((0.02, 0, 0.03)), frame=0.20),
                        dict(view=180, target=head.center, frame=0.36),
                        dict(view=90, target=head.center + V((0, 0, -0.03)), frame=0.36)], (600, 600))
    sheet("morph.png", [dict(view=15, expr=m, **face) for m in hq_face.MORPHS], (420, 420))


def save(b, head):
    """表情のシェイプキーを残して blend と GLB を保存する。"""
    for ob in [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]:
        for mod in list(ob.modifiers):                 # GLB に厚みが残るように適用する
            if mod.name != "Outline":
                bpy.context.view_layer.objects.active = ob
                while ob.modifiers[0] != mod:
                    ob.modifiers.move(ob.modifiers.find(mod.name), 0)
                bpy.ops.object.modifier_apply(modifier=mod.name)
    hq_face.export_glb(os.path.join(OUT, "girl.glb"))
    for ob in bpy.context.scene.collection.all_objects:
        if "Outline" in ob.modifiers:                  # 線はレンダー時だけ
            ob.modifiers["Outline"].show_viewport = False
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "girl.blend"), compress=True)


def main():
    b, head, hair = build()
    shots(b, head)
    if CHECK:
        check_shots(b, head, CHECK)
    if ONLY is None:
        col = bpy.data.collections["Outfit_maid"].objects
        cloth = [o for o in col if o.name.split(".")[0]
                 in ("Blouse", "Waist", "Skirt", "Petticoat", "Apron", "Sock")]
        print("RESULT penetration", mb.penetration(b, cloth))
        print("RESULT hair inside", hq_hair.inside_ratio(hair, b, head))
        print("RESULT nonmanifold", mb.check([b.obj, head.obj] + hair))
        save(b, head)
        print("RESULT keys", [k.name for k in head.obj.data.shape_keys.key_blocks])


if __name__ == "__main__":
    main()
