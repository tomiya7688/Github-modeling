"""素体(mmd_base)を改造した猫耳メイドの女の子。
blender -b --factory-startup --python-exit-code 1 --python girl_maid.py [-- --only maid_front,maid_face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb

OUT = os.path.join(HERE, "output", "mmd")
os.makedirs(OUT, exist_ok=True)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None
V = Vector
TAU = math.tau

# 体型を変えるときはここ。胸まわりは参考画像の服を着た輪郭に合わせて少しだけ調整。
SIZES = mb.BodyParams(underbust=0.97, bust=1.12)


def want(name):
    return ONLY is None or name in ONLY


# ====================================================================
# 素体
# ====================================================================
def neutral_face():
    return mb.face_texture("BaseFace", iris=(70, 160, 225), mouth="smile", highlight=None,
                           brow=(170, 120, 110), blush=0.0, hair_shadow=False)


def build_base():
    mb.reset()
    b = mb.Body(mb.BodyParams())                 # 素体は全項目が基準値
    head = mb.Head(b, neutral_face())
    mb.outline_all()
    for name, view in (("base_front", "front"), ("base_angle", "angle"),
                       ("base_side", "side"), ("base_back", "back")):
        if want(name):
            mb.shoot(os.path.join(OUT, name + ".png"), view, (720, 1200), bg=(236, 236, 244))
    if want("base_face"):
        mb.shoot(os.path.join(OUT, "base_face.png"), 20, (800, 800),
                 target=head.center - V((0, 0, 0.02)), frame=0.34, bg=(236, 236, 244))
    if ONLY is None:
        print("BASE non-manifold:", mb.check())
        mb.export_glb(os.path.join(OUT, "Base.glb"))


# ====================================================================
# メイド
# ====================================================================
POSE = {
    # キャラの右手 (画面左): 胸の横でキャンディを持つ
    "R": {"arm": [(-0.112, 0.008, 1.158), (-0.200, -0.004, 0.975), (-0.172, -0.118, 1.082)],
          "hand_dir": (0.20, -0.28, 0.93), "palm": (0.25, 0.95, 0.22), "curl": 0.95},
    # 左手: 体の横で軽く開く
    "L": {"arm": [(0.112, 0.008, 1.158), (0.216, 0.020, 0.978), (0.305, -0.020, 0.808)],
          "hand_dir": (0.55, -0.15, -0.82), "palm": (-0.80, -0.35, -0.48), "curl": 0.22},
}


def materials():
    T = mb.toon
    return dict(white=T("White", (255, 253, 255), (214, 206, 236), edge=0.0),
                pink=T("Pink", (255, 178, 206), (232, 134, 178)),
                skirt=T("Skirt", (255, 196, 220), (240, 164, 203), edge=0.40),
                hpink=T("HeartPink", (247, 108, 154), (205, 72, 128)),
                blue=T("Blue", (180, 232, 244), (138, 190, 225)),
                black=T("Black", (78, 62, 84), (50, 40, 62)),
                stock=T("Stocking", (255, 251, 253), (212, 202, 232), edge=0.05))


def maid_outfit(b):
    """衣装だけを作る (素体は変えない)。体型が変わっても b から寸法を取る。"""
    m = materials()
    dress(b, m["white"], m["pink"], m["skirt"], m["hpink"], m["blue"])
    arms_acc(b, m["white"], m["blue"], m["hpink"])
    legs_acc(b, m["stock"], m["pink"])


mb.register_outfit("maid", maid_outfit)


def make_maid(sizes=SIZES, pose=POSE):
    """シーンを初期化して素体・頭・髪・アクセサリ・衣装を作り、(body, head) を返す。"""
    mb.reset()
    m = materials()
    with mb.group("Body"):
        b = mb.Body(sizes, pose=pose, name="Maid")
        face = mb.face_texture("MaidFace", iris=(68, 205, 238), iris_top=(30, 62, 160),
                               brow=(150, 104, 176), mouth="open", highlight="heart")
        head = mb.Head(b, face)
    h = b.head_h
    hair = mb.toon("Hair", (206, 178, 244), (164, 134, 218), edge=0.08,
                   band=(b.chin_z + 0.862 * h, 0.0030, (230, 212, 254)))
    hair2 = mb.toon("HairLong", (206, 178, 244), (164, 134, 218), edge=0.08)
    hair3 = mb.toon("HairTip", (193, 184, 246), (152, 142, 220), edge=0.08)
    with mb.group("Hair") as col:
        hairdo(b, head, hair, hair2, hair3)
    for ob in col.objects:
        ob["line_color"], ob["line"] = (112, 78, 160), 0.0011
    with mb.group("Acc"):
        head_acc(b, head, m["white"], m["blue"], m["pink"], m["hpink"], m["black"])
        tail(b, m["black"], m["pink"])
        candy(b, m["white"], m["pink"], m["hpink"])
    mb.wear(b, "maid")
    mb.outline_all()
    return b, head


def garments():
    """貫通を調べる、体に沿う服。"""
    names = ("Blouse", "Waist", "Skirt", "Petticoat", "Apron", "Sock")
    return [o for o in bpy.data.collections["Outfit_maid"].objects
            if o.name.split(".")[0] in names]


def build_maid():
    b, head = make_maid()
    shots = {"maid_front": ("front", (900, 1350)), "maid_angle": (32, (900, 1350)),
             "maid_side": ("side", (900, 1350)), "maid_back": ("back", (900, 1350))}
    for name, (view, size) in shots.items():
        if want(name):
            mb.shoot(os.path.join(OUT, name + ".png"), view, size)
    if want("maid_face"):
        mb.shoot(os.path.join(OUT, "maid_face.png"), 8, (1000, 1000),
                 target=head.center + V((0, 0, -0.012)), frame=0.45 * b.hk)
    if ONLY is None:
        print("MAID non-manifold:", mb.check([b.obj, head.obj]))
        print("MAID penetration:", mb.penetration(b, garments()))
        mb.export_glb(os.path.join(OUT, "Maid.glb"))
        for ob in bpy.context.scene.collection.all_objects:
            if "Outline" in ob.modifiers:                  # 線はレンダー時だけ (画面を覆わないように)
                ob.modifiers["Outline"].show_viewport = False
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "maid.blend"), compress=True)
    if want("maid_swap"):                                  # シーンを作り直すので最後に
        swap_sheet(os.path.join(OUT, "maid_swap.png"))


def swap_sheet(path):
    """左: 素体のみ (中立の顔) / 右: 同じ素体に着せた状態。直立の A ポーズで並べる。"""
    b, head = make_maid(pose=mb.A_POSE)
    for ob in bpy.data.collections["Acc"].objects:         # A ポーズではキャンディを持たない
        if ob.name.startswith(("Stick", "Candy")):
            ob.hide_render = True
    lo, hi = mb.bounds()
    target, frame = V((0, 0, (lo.z + hi.z) / 2)), (hi.z - lo.z) * 1.06
    tmp = [os.path.join(OUT, f"_swap{i}.png") for i in range(2)]
    tex = next(n for n in head.mat.node_tree.nodes if n.type == "TEX_IMAGE")
    own, tex.image = tex.image, neutral_face()
    mb.undress()
    for g in ("Hair", "Acc"):
        mb.show_group(g, False)
    mb.shoot(tmp[0], "front", (800, 1350), target=target, frame=frame)
    tex.image = own
    for g in ("Hair", "Acc"):
        mb.show_group(g, True)
    mb.wear(b, "maid")
    mb.shoot(tmp[1], "front", (800, 1350), target=target, frame=frame)
    mb.side_by_side(tmp, path)
    for p in tmp:
        os.remove(p)


def hairdo(b, head, hair, hair2, hair3):
    h, c = b.head_h, head.center
    hk = b.hk
    S = lambda u, deg, off=0.016: head.surface(u, math.radians(deg), off * hk)
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.45, back=0.14)
    top = lambda deg: S(0.975, deg, 0.012)
    sh = b.params.shoulder

    # 前髪: (毛先の角度, 毛先の高さ, 半幅, 根元の角度)
    bangs = [(-56, 0.36, 0.022, -38), (-39, 0.50, 0.024, -28), (-24, 0.575, 0.022, -14),
             (-9, 0.53, 0.019, -5), (4, 0.43, 0.014, 6), (13, 0.555, 0.022, 10),
             (28, 0.585, 0.022, 20), (42, 0.50, 0.024, 30), (57, 0.36, 0.022, 40)]
    for i, (deg, u, w, root) in enumerate(bangs):
        lift = 0.020 + 0.003 * (i % 2)
        mb.strand([S(0.965, root * 0.5 + 6, 0.012), S(0.87, root, lift + 0.002),
                   S(0.73, (root + deg) / 2, lift), S((u + 0.70) / 2, deg * 0.93, lift - 0.002),
                   S(u, deg + (3 if deg < 0 else -5), lift)],
                  w * hk, hair, center=c, thick=0.0055,
                  profile=[0.5, 0.9, 1.0, 0.82, 0.02])
    # 顔の横の長い房
    for s in (-1, 1):
        mb.strand([S(0.93, s * 40), S(0.72, s * 62, 0.024), S(0.45, s * 67, 0.024),
                   S(0.18, s * 66, 0.028), b.p(s * 0.098, -0.082, 1.190),
                   b.p(s * 0.108 * sh, -(b.section(1.105)[1] + 0.033), 1.105),
                   b.p(s * 0.088 * sh, -(b.section(1.045)[1] + 0.033), 1.045)],
                  0.0215 * hk, hair, center=c, thick=0.0065,
                  profile=[0.45, 0.85, 1.0, 0.9, 0.78, 0.5, 0.02])
        mb.strand([S(0.90, s * 58), S(0.62, s * 76, 0.022), S(0.32, s * 75, 0.022),
                   b.p(s * 0.112, -0.050, 1.215), b.p(s * 0.138 * sh, -0.052, 1.150),
                   b.p(s * 0.128 * sh, -0.050, 1.100)], 0.015 * hk, hair, center=c, thick=0.005)

    # 後ろ髪 (腰の下まで。毛先へ向けて広がりながら波打つ)
    n = 13
    for i in range(n):
        f = i / (n - 1) * 2 - 1                      # -1..1
        deg = 180 + f * 98
        sx = math.sin(math.radians(deg))
        zend = 0.64 + 0.10 * abs(f) + 0.05 * math.sin(i * 1.7)
        mb.strand([S(0.94, deg, 0.010), S(0.66, deg, 0.022), S(0.30, deg, 0.022),
                   b.p(sx * 0.140, 0.105 - 0.045 * abs(f), 1.150),
                   b.p(sx * 0.165, 0.130 - 0.06 * abs(f), 1.00),
                   b.p(sx * 0.215, 0.145 - 0.05 * abs(f), 0.82),
                   b.p(sx * 0.260, 0.130 - 0.05 * abs(f), zend)],
                  (0.044 + 0.006 * (i % 2)) * hk, hair2 if i % 4 else hair3, center=c,
                  thick=0.012, profile=[0.45, 0.85, 1.0, 1.0, 0.92, 0.66, 0.02], n=60,
                  wave=0.030, waves=2.1, phase=i * 0.9, depth_wave=0.012,
                  roll=0.45 * math.sin(i * 2.4))

    # ツインテール: 結び目から外へふくらみ、波打って落ちる
    for s in (-1, 1):
        tie = V((s * 0.425 * h, 0.14 * h, b.chin_z + 0.79 * h))
        core = V((s * 0.20, 0.05, 1.0))
        # (dx, dy, 中間の張り出し, 毛先x, 毛先y, 毛先z, 半幅, 位相, 断面の向き)
        # 前後(dy, 毛先y)と断面の向きを房ごとに変え、横から見て1枚の板にならないようにする
        locks = [(0.000, 0.000, 0.245, 0.330, 0.035, 0.56, 0.040, 0.0, 0.0),
                 (0.004, -0.034, 0.215, 0.260, -0.065, 0.76, 0.029, 1.2, 0.9),
                 (0.004, 0.034, 0.228, 0.285, 0.135, 0.66, 0.037, 2.3, -0.8),
                 (0.012, -0.012, 0.285, 0.430, -0.010, 0.79, 0.027, 3.4, -0.5),
                 (-0.004, 0.028, 0.190, 0.205, 0.165, 0.61, 0.031, 4.2, 0.7),
                 (0.010, -0.024, 0.270, 0.425, -0.045, 0.95, 0.022, 5.1, 1.1),
                 (-0.004, -0.040, 0.185, 0.190, -0.050, 0.91, 0.022, 0.7, -1.0),
                 (0.008, 0.014, 0.255, 0.355, 0.105, 0.70, 0.019, 1.9, 1.2),
                 (0.000, 0.046, 0.210, 0.255, 0.175, 0.86, 0.018, 3.0, -1.1)]
        for j, (dx, dy, bulge, ex, ey, ez, w, ph, roll) in enumerate(locks):
            d = V((s * dx, dy, 0))
            zm = min(1.215, ez + 0.40)
            pts = [tie + d * 0.3,
                   tie + V((s * 0.055, 0.004, 0.024)) + d * 1.6,
                   tie + V((s * 0.100, 0.010, -0.028)) + d * 2.6,
                   b.p(s * bulge, 0.050 + dy * 2, zm),
                   b.p(s * (bulge + ex) * 0.49 - s * 0.012, (0.05 + ey) / 2 + dy * 2, (zm + ez) / 2),
                   b.p(s * ex * 0.90, ey, ez + 0.060),
                   b.p(s * ex, ey - 0.012, ez + (0.040 if j % 2 == 0 else -0.005))]
            mb.strand(pts, w * 0.90 * hk, hair2 if j % 3 != 2 else hair3, center=core,
                      thick=w * 0.50, n=64, twist=s * (0.45 if j % 2 else -0.3), roll=s * roll,
                      profile=[0.30, 0.70, 0.95, 1.0, 0.92, 0.60, 0.02],
                      wave=s * 0.026, waves=2.0, phase=ph, depth_wave=0.028)

    # 頭頂のふくらみ (分け目から流れる房)
    for deg in (-150, -110, -75, -35, 8, 45, 85, 125, 165):
        mb.strand([top(deg * 0.2), S(0.93, deg * 0.8, 0.017), S(0.80, deg, 0.015),
                   S(0.66, deg * 1.04, 0.008)], 0.030 * hk, hair, center=c, thick=0.006,
                  profile=[0.3, 0.9, 1.0, 0.02], n=18)
    mb.strand([top(0), S(1.0, 0, 0.045), S(0.92, 40, 0.060), S(0.90, 62, 0.045)], 0.006, hair,
              center=c, profile=[0.8, 1.0, 0.6, 0.02], n=16)


def head_acc(b, head, white, blue, pink, hpink, black):
    h, hk, c = b.head_h, b.hk, head.center
    S = lambda u, deg, off: head.surface(u, math.radians(deg), off * hk)

    # ホワイトブリム: 頭の上を左右に渡る帯とフリル
    band = []
    for i in range(33):
        a = -1 + i / 16                               # -1..1 (左右)
        u = 0.985 - 0.40 * abs(a) ** 2.0
        p = head.surface(u, math.radians(math.copysign(88, a) * min(1, abs(a) * 1.6)), 0.030 * hk)
        p.y = p.y * min(1, abs(a) * 1.3) - 0.07 * h
        p.z = max(p.z, b.chin_z + u * h + 0.028 * hk * (1 - abs(a)))
        band.append(p)
    mb.tube("BrimBand", band, 0.006 * hk, blue, rb=0.009 * hk, up=(0, 1, 0), segs=14, n=60)
    up = [(p - c).normalized() for p in band]
    mb.frill([p + u * 0.003 for p, u in zip(band, up)],
             [(u + V((0, -0.12, 0))).normalized() for u in up], white,
             length=0.036 * hk, waves=15, amp=0.008, normal=(0, 1, 0))
    mb.frill([p + u * 0.002 + V((0, 0.020, 0)) for p, u in zip(band, up)],
             [(u + V((0, 0.45, 0))).normalized() for u in up], white,
             length=0.022 * hk, waves=15, amp=0.004, normal=(0, 1, 0))

    # 猫耳
    for s in (-1, 1):
        root = V((s * 0.350 * h, 0.09 * h, b.chin_z + 0.930 * h))
        tip = root + V((s * 0.285 * h, 0.0, 0.440 * h))
        for name, mat, sc, dy in (("CatEar", black, 1.0, 0.0), ("CatEarIn", pink, 0.62, -0.017)):
            rings = []
            for i in range(14):
                t = i / 13
                base = root.lerp(root.lerp(tip, 0.16), 1 - sc)
                p = base.lerp(base.lerp(tip, sc), t) + V((0, dy * (1 - t * 0.6), 0))
                w = 0.225 * h * sc * (1 - t) ** 0.85 + 0.0012
                d = 0.060 * h * sc * (1 - t) + 0.001
                ax = V((s * 0.84, 0, -0.54))
                rings.append([p + ax * (w * math.cos(TAU * k / 24)) + V((0, d * math.sin(TAU * k / 24), 0))
                              for k in range(24)])
            mb.loft(name, rings, mat)
        # ツインテールの結び目のリボン
        tie = V((s * 0.49 * h, -0.03 * h, b.chin_z + 0.76 * h))
        mb.bow(tie + V((s * 0.016, -0.026, 0.004)), 0.056 * hk, pink,
               normal=(s * 0.45, -0.9, 0.05), up=(s * 0.25, 0, 1), tail_len=1.25)

    # ヘアピン (ハートと X)
    for s, u, deg in ((-1, 0.775, -43), (1, 0.715, 45)):
        p = S(u, deg, 0.032)
        n = (p - c).normalized()
        mb.heart(p, 0.019 * hk, hpink, normal=n)
        q = S(u - 0.105, deg + s * 2, 0.033)
        rt = V((0, 0, 1)).cross(n).normalized()
        upv = n.cross(rt).normalized()
        for a in (-1, 1):
            d = (rt + upv * 0.55 * a) * 0.017 * hk
            mb.tube("Pin", [q - d, q + n * 0.002, q + d], 0.0024, white if s < 0 else blue,
                    segs=10, n=10, up=n)


def skirt_rings(b, z0, z1, r_end, off, pleat, segs=192, rows=24, power=0.85):
    """腰から広がる円錐状の輪。どの高さでも胴と脚の外側になるように広げる。"""
    w, f, bk = b.section(z0)
    r_end = r_end * (0.4 + 0.6 * max(b.params.hips, b.params.waist))
    rings, need = [], 1.0
    for i in range(rows):
        t = i / (rows - 1)
        g = t ** power
        z = z0 + (z1 - z0) * t
        rx = (w + off) + (r_end - w - off) * g
        ry = [d + off + (r_end * 0.86 - d - off) * g for d in (f, bk)]     # 前, 後ろ
        # 体の輪郭が楕円からはみ出すぶんだけ広げる (下の段は上の段より狭めない)
        out = max(math.hypot(x / rx, y / ry[y > 0]) for x, y in b.body_ring(z, off))
        need = max(need * 0.98 ** (23 / (rows - 1)), out)        # 段数に依らない減り方
        rx, ry = rx * need, [v * need for v in ry]
        ring = []
        for k in range(segs):
            a = TAU * k / segs
            s, c = math.sin(a), math.cos(a)
            d = ry[0] if c > 0 else ry[1]
            fold = 1 + pleat * t ** 1.3 * max(math.sin(16 * a) + 0.35 * math.sin(32 * a + 1.3), -0.3)
            ring.append(b.p(rx * s * fold, -d * c * fold,
                            z + 0.006 * t ** 2 * math.sin(16 * a + 1.6) * (pleat > 0)))
        rings.append(ring)
    return rings


def dress(b, white, pink, skirt_m, hpink, blue):
    # --- 胴 (ブラウス) ---
    zs = [0.93 + (1.188 - 0.93) * i / 24 for i in range(25)]
    mb.apply_solidify(mb.loft("Blouse", [b.torso_ring(z, 0.0075, 96) for z in zs], white,
                              cap=False), 0.002)

    # 立ち襟とフリル
    angs = [TAU * i / 48 for i in range(48)]
    collar = [b.p(0.031 * math.sin(a), -0.029 * math.cos(a) + 0.009, 1.224) for a in angs]
    mb.tube("Collar", collar + collar[:1], 0.0075, white, rb=0.005, up=(0, 0, 1), segs=12, n=64)
    mb.frill(collar, [V((math.sin(a) * 0.9, -math.cos(a) * 0.9, -0.55)) for a in angs], white,
             length=0.030, waves=18, amp=0.004, closed=True, normal=(0, 0, 1))

    # 前立てのフリルとボタン
    front = [b.torso_point(z, 0.0, 0.0105) for z in (1.150, 1.11, 1.07, 1.03, 0.99)]
    for s in (-1, 1):
        mb.frill([p + V((s * 0.009, -0.001, 0)) for p in front], (s, -0.15, 0), white,
                 length=0.017, waves=9, amp=0.004, normal=(0, -1, 0))
    mb.ribbon([b.torso_point(z, 0, 0.0125) for z in (1.16, 1.07, 0.98)], 0.009, white, notch=False)
    for z in (1.09, 1.045, 1.00):
        mb.heart(b.torso_point(z, 0, 0.016), 0.0055, blue, depth=0.5)

    # サスペンダー(肩ひも)と肩のフリル
    for s in (-1, 1):
        def at(z, ang, off):
            return b.torso_point(z, s * ang, off)
        pts = [at(0.985, 0.66, 0.0145), at(1.06, 0.66, 0.0135), at(1.13, 0.68, 0.0135),
               at(1.175, 0.78, 0.014), b.p(s * 0.074 * b.params.shoulder, 0.004, 1.207),
               at(1.175, math.pi - 0.75, 0.014), at(1.09, math.pi - 0.62, 0.012),
               at(0.985, math.pi - 0.62, 0.012)]
        mb.tube("Strap", pts, 0.0105, blue, rb=0.0028, up=(1, 0, 0), segs=12, n=60)
        path = [p + V((s * 0.010, 0, 0)) for p in pts[1:7]]
        dirs = [V((s * 1.0, -0.5, -0.1)), V((s * 1.0, -0.4, 0.0)), V((s * 0.9, -0.3, 0.45)),
                V((s * 0.8, 0, 0.7)), V((s * 0.9, 0.3, 0.45)), V((s * 1.0, 0.5, -0.1))]
        mb.frill(path, dirs, white, length=0.030, waves=13, amp=0.006, normal=(0, -1, 0.0))

    # 胸元のリボン
    mb.bow(b.torso_point(1.158, 0, 0.026), 0.055, pink, tail_len=0.95)
    mb.heart(b.torso_point(1.158, 0, 0.042), 0.014, hpink)

    # --- コルセット風の水色ベルト ---
    zs = [0.918 + (1.012 - 0.918) * i / 10 for i in range(11)]
    mb.apply_solidify(mb.loft("Waist", [b.torso_ring(z, 0.0135, 96) for z in zs], blue, cap=False),
                      0.003)
    for z in (0.918, 1.012):
        ring = b.torso_ring(z, 0.0145, 64)
        mb.tube("WaistTrim", ring + ring[:1], 0.0028, white, segs=8, n=96, up=(0, 0, 1))
    for z in (0.989, 0.950):
        for s in (-1, 1):
            mb.heart(b.torso_point(z, s * 0.40, 0.018), 0.0085, hpink, normal=(s * 0.35, -1, 0))

    # --- スカート (ピンク2段 + 白フリル) ---
    under = skirt_rings(b, 0.935, 0.668, 0.288, 0.010, 0.060, power=0.72)
    mb.apply_solidify(mb.loft("Petticoat", under, white, cap=False), 0.003)
    over = skirt_rings(b, 0.940, 0.697, 0.300, 0.016, 0.065, power=0.72)
    skirt = mb.loft("Skirt", over, skirt_m, cap=False)
    # ひだの谷に影色を塗る (トゥーンは平らに見えるので描き足す)
    skirt.data.materials.append(mb.toon("SkirtFold", (241, 166, 204), (226, 146, 190)))
    n = len(over[0])
    for i, poly in enumerate(skirt.data.polygons):
        row, k = divmod(i, n)
        a = TAU * (k + 0.5) / n
        poly.material_index = int(row >= 5 and math.cos(16 * a) < -0.80 + 0.45 * row / len(over))
    mb.apply_solidify(skirt, 0.003)
    lines = skirt_rings(b, 0.940, 0.697, 0.300, 0.0185, 0.065, power=0.72)          # 裾の白い線
    mb.apply_solidify(mb.loft("SkirtLine", lines[19:21], white, cap=False), 0.0015)

    def hem(rings, length, amp, waves, mat):
        edge = rings[-1]
        down = [(edge[i] - rings[-3][i]).normalized() for i in range(len(edge))]
        rad = [V((p.x, p.y, 0)).normalized() for p in edge]
        mb.frill(edge, down, mat, length=length, waves=waves, amp=amp, closed=True, normal=rad)

    hem(under, 0.036, 0.010, 40, white)
    hem(over, 0.020, 0.007, 48, white)

    # --- エプロン ---
    full = skirt_rings(b, 0.940, 0.697, 0.300, 0.016, 0.065, segs=384, rows=48, power=0.72)
    full = [[p + V((p.x, p.y, 0)).normalized() * 0.011 for p in ring] for ring in full]
    cols = []
    half = 48
    for j in range(-half, half + 1):
        k = j % 384
        n_row = 47 * 0.84 * (1 - 0.34 * abs(j / half) ** 2.6)          # 下端を丸く
        col = []
        for i in range(16):
            r = n_row * i / 15
            i0 = min(int(r), 46)
            col.append(full[i0][k].lerp(full[i0 + 1][k], r - i0))
        cols.append(col)
    mb.apply_solidify(mb.loft("Apron", cols, white, cap=False, closed=False), 0.0025)
    edge = ([cols[0][i] for i in range(2, 16)] + [c[-1] for c in cols[1:-1]]
            + [cols[-1][i] for i in range(15, 1, -1)])
    mid_z = b.p(0, 0, 0.87).z
    down = []
    for i, p in enumerate(edge):
        t = (edge[min(i + 1, len(edge) - 1)] - edge[max(i - 1, 0)]).normalized()
        n = V((p.x, p.y, 0)).normalized()
        d = n.cross(t).normalized()
        if d.dot(p - V((0, p.y, mid_z))) < 0:
            d = -d
        down.append((d + n * 0.25).normalized())
    mb.frill(edge, down, white, length=0.030, waves=30, amp=0.006,
             normal=[V((p.x, p.y, 0)).normalized() for p in edge])
    p = full[14][-26 % 384]
    mb.heart(p + V((p.x, p.y, 0)).normalized() * 0.011, 0.026, hpink,
             normal=(p.x * 0.6, p.y, 0.25), depth=0.3)

    # 後ろの大きなリボン
    mb.bow(b.torso_point(0.962, math.pi, 0.028), 0.095, white, normal=(0, 1, 0), tail_len=1.35,
           knot=blue)


def arms_acc(b, white, blue, hpink):
    def ring(side, t, rad, segs=48):
        p, d = b.arm_point(side, t)
        a = d.orthogonal().normalized()
        c = d.cross(a)
        return [p + (a * math.cos(TAU * k / segs) + c * math.sin(TAU * k / segs)) * rad
                for k in range(segs)], p, d

    def cuff_frill(side, t, rad, direction, length, waves):
        r, p, d = ring(side, t, rad)
        down = [((v - p).normalized() * 0.55 + d * direction).normalized() for v in r]
        mb.frill(r, down, white, length=length, waves=waves, amp=0.005, closed=True,
                 normal=[(v - p).normalized() for v in r])

    def band(side, t0, t1, extra, mat, name):
        rings = []
        for i in range(8):
            t = t0 + (t1 - t0) * i / 7
            bulge = math.sin(math.pi * i / 7) * 0.0015
            rings.append(ring(side, t, b.arm_radius(t) + extra + bulge)[0])
        mb.apply_solidify(mb.loft(name, rings, mat, cap=False), 0.0025)

    for side in (-1, 1):
        # 独立したパフスリーブ
        rings = []
        for i in range(24):
            f = i / 23
            t = 0.30 + 0.45 * f
            r, p, d = ring(side, t, 1.0, 72)
            rad = b.arm_radius(t) + 0.004 + 0.024 * math.sin(math.pi * (0.06 + 0.88 * f)) ** 0.8
            rings.append([p + (v - p) * (rad * (1 + 0.06 * math.sin(math.pi * f)
                                                * math.sin(14 * TAU * k / 72)))
                          for k, v in enumerate(r)])
        mb.apply_solidify(mb.loft("Puff", rings, white, cap=False), 0.002)
        band(side, 0.74, 0.86, 0.005, blue, "PuffBand")
        cuff_frill(side, 0.31, b.arm_radius(0.31) + 0.010, -1, 0.022, 14)
        # 手首のカフス
        band(side, 1.70, 1.97, 0.0075, blue, "Cuff")
        cuff_frill(side, 1.71, b.arm_radius(1.71) + 0.008, -1, 0.020, 12)
        cuff_frill(side, 1.96, b.arm_radius(1.96) + 0.008, 1, 0.017, 12)
        for t, extra, size in ((1.84, 0.012, 0.009), (0.80, 0.009, 0.008)):
            p, d = b.arm_point(side, t)
            out = V((side * 0.6, -1, 0))
            out = (out - d * out.dot(d)).normalized()
            mb.heart(p + out * (b.arm_radius(t) + extra), size, hpink, normal=out, up=-d)


def legs_acc(b, stock, pink):
    shoe = mb.toon("Shoe", (240, 112, 162), (196, 76, 132))
    sole = mb.toon("Sole", (255, 244, 248), (214, 196, 220))
    F = b.params.foot
    k = b.k * F
    mb.skin_layer(b, "Sock", stock, 0.0, 0.715)                   # 上端はスカートの内側
    for side in (-1, 1):
        x = side * b.leg_x
        P = lambda dx, y, z: b.p(x + dx * F, 0.012 + (y - 0.012) * F, z * F)
        pts = [P(0, y, z) for y, z in ((0.060, 0.034), (0.018, 0.038), (-0.035, 0.033),
                                       (-0.085, 0.025), (-0.108, 0.022))]
        mb.tube("Shoe", pts, [v * k for v in (0.022, 0.032, 0.034, 0.033, 0.014)], shoe,
                rb=[v * k for v in (0.024, 0.031, 0.029, 0.023, 0.012)], segs=28, n=30, round_ends=True)
        spts = [P(0, y, 0.010) for y in (0.064, 0.018, -0.035, -0.085, -0.108)]
        mb.tube("Sole", spts, [v * k for v in (0.022, 0.034, 0.036, 0.034, 0.014)], sole,
                rb=0.010 * k, segs=24, n=30)
        strap = [P(0.027 * math.cos(a), -0.008, 0.043 + 0.030 * math.sin(a))
                 for a in (math.pi * i / 10 for i in range(11))]
        mb.tube("ShoeStrap", strap, 0.0075 * F, shoe, rb=0.0025, up=(0, 1, 0), segs=10, n=24)
        mb.bow(P(0, -0.082, 0.052), 0.019 * F, pink, normal=(0, -0.55, 0.85), up=(0, 1, 0.5),
               tails=False)


def tail(b, black, pink):
    pts = [b.torso_point(0.835, math.pi, -0.01)]
    pts += [b.p(*v) for v in ((0.070, 0.190, 0.735), (0.180, 0.215, 0.600), (0.310, 0.170, 0.535),
                              (0.395, 0.110, 0.625), (0.400, 0.095, 0.760), (0.355, 0.100, 0.835))]
    mb.tube("Tail", pts, [0.011, 0.014, 0.0155, 0.016, 0.0155, 0.0135, 0.008], black, segs=18, n=60,
            round_ends=True)
    mb.bow(b.p(0.405, 0.080, 0.725), 0.042, pink, tail_len=1.3)
    mb.bow(b.p(0.245, 0.150, 0.555), 0.034, pink, tail_len=1.2)


def candy(b, white, pink, hpink):
    wrist, d, n, t = b.hand_frame(-1)
    grip = wrist + (d * 0.062 + n * 0.019 + t * 0.012) * b.k
    axis = V((0.42, -0.25, 1.0)).normalized()
    mb.tube("Stick", [grip - axis * 0.040, grip + axis * 0.030, grip + axis * 0.092], 0.0033, white,
            segs=10, n=12)
    c = grip + axis * 0.128
    mb.heart(c, 0.044, pink, up=axis, depth=0.26, name="Candy")
    mb.heart(c + V((0, -0.0128, 0)), 0.025, mb.toon("CandyIn", (255, 146, 184), (224, 108, 160)),
             up=axis, depth=0.14, name="CandyIn")


if __name__ == "__main__":
    if ONLY is None or any(n.startswith("base") for n in ONLY):
        build_base()
    if ONLY is None or any(n.startswith("maid") for n in ONLY):
        build_maid()
