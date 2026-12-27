"""銀髪と紫の瞳、黒いゴシックドレスの女の子 (mmd_base の素体を利用)。
blender -b --factory-startup --python-exit-code 1 --python girl_gothic.py
  [-- --only front,face --scale 0.5 --samples 8]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_blue_gothic_common as gc
import mmd_base as mb

V, TAU = Vector, math.tau
OUT = os.path.join(gc.HERE, "output", "mmd", "gothic")

# 服を着た輪郭を参考に合わせる
SIZES = mb.BodyParams(height=1.57, head=0.97, underbust=0.97, bust=1.10, waist=0.96)

# 直立し、胸の前で両手を合わせる
POSE = {
    s: {"arm": [(x * 0.112, 0.008, 1.158), (x * 0.188, -0.008, 0.966), (x * 0.020, -0.138, 1.030)],
        "hand_dir": (-x * 0.10, -0.38, 0.92), "palm": (-x * 1.0, 0.0, 0.0), "curl": 0.0}
    for s, x in (("R", -1), ("L", 1))
}


def materials():
    T = mb.toon
    return dict(black=T("Gown", (64, 54, 76), (40, 32, 52), edge=0.22),
                deep=T("GownFold", (44, 36, 56), (29, 23, 40)),
                sheer=T("GownSheer", (86, 70, 102), (58, 46, 76)),
                lace=T("Lace", (112, 98, 130), (74, 62, 96), edge=0.1),
                silver=T("Silver", (214, 214, 232), (138, 134, 170), edge=0.35),
                gem=T("Gem", (138, 82, 224), (78, 36, 150), edge=0.3),
                glint=T("Glint", (232, 214, 255), (200, 176, 246)),
                shoe=T("GothicShoe", (48, 40, 58), (30, 24, 40), edge=0.35),
                sole=T("GothicSole", (78, 66, 86), (52, 42, 62)),
                stock=T("Tights", (58, 48, 68), (38, 30, 48)))


# ====================================================================
# 衣装
# ====================================================================
def lace_band(path, down, mat, length, waves, closed=True, normal=None):
    return mb.frill(path, down, mat, length=length, waves=waves, amp=0.003, closed=closed,
                    normal=normal, scallop=0.34, name="Lace")


def button(m, p, r, nr=(0, -1, 0)):
    p, nr = V(p), V(nr).normalized()
    gc.ellipsoid("Button", p, (r, r * 0.6, r), m["silver"], segs=20, rows=10)
    gc.ellipsoid("ButtonTop", p + nr * r * 0.45, (r * 0.45, r * 0.35, r * 0.45), m["glint"],
                 segs=12, rows=8)


def gown(b):
    m = materials()
    black, lace = m["black"], m["lace"]
    k = b.k

    # 上半身: 肩の上は素体の表面から、胴はなめらかな筒
    yoke = mb.skin_layer(b, "Yoke", black, 1.10, 1.224, off=0.0050,
                         x_max=0.150 * b.params.shoulder)
    gc.drop_front(yoke, -0.092 * k)                 # 合わせた手を除く
    zs = [0.925 + (1.150 - 0.925) * i / 24 for i in range(25)]
    mb.apply_solidify(mb.loft("Bodice", [b.torso_ring(z, 0.0090, 96) for z in zs], black,
                              cap=False), 0.002)
    tree = gc.bvh([yoke])
    mb.apply_solidify(yoke, 0.001, 1.0)

    # 立ち襟と、そのふちのレース
    rows = []
    for z, r in ((1.198, 0.040), (1.210, 0.0340), (1.230, 0.0315), (1.247, 0.0325)):
        rows.append([b.p(r * math.sin(a), 0.0092 - r * math.cos(a), z + 0.004 * (1 - math.cos(a)))
                     for a in (TAU * i / 64 for i in range(64))])
    mb.apply_solidify(mb.loft("StandCollar", rows, black, cap=False), 0.0022)
    top = rows[-1]
    out = [V((p.x, p.y - 0.0092 * k, 0)).normalized() for p in top]
    lace_band(top, [(o * 0.55 + V((0, 0, 0.85))).normalized() for o in out], lace,
              0.011 * k, 22, normal=out)

    # 胸元のレース切り替え (左右のV字) と前立て
    def front(x, z, lift):
        """服の正面の点 (基準座標の x, z)。"""
        w, f, bk = b.section(z)
        a = math.asin(max(-1, min(1, x / (w + 0.009))))
        if z > 1.148:
            return gc.on_surface(tree, b.torso_point(z, a, 0.02), (0.002 + lift) * k)
        return b.torso_point(z, a, 0.009 + lift)

    for s in (-1, 1):
        path = [front(s * x, z, 0.005) for x, z in
                ((0.066, 1.176), (0.064, 1.150), (0.054, 1.120), (0.036, 1.090), (0.014, 1.068))]
        mb.tube("BibEdge", path, 0.0022 * k, lace, segs=10, n=30)
        lace_band(path, (s * 0.9, -0.2, -0.4), lace, 0.016 * k, 9, closed=False, normal=(0, -1, 0))
    mb.ribbon([front(0, z, 0.0035) for z in (1.165, 1.13, 1.10, 1.07, 1.055)], 0.0095 * k,
              m["deep"], notch=False)
    for z in (1.140, 1.113, 1.086):
        button(m, front(0, z, 0.0075), 0.0050 * k)

    # 襟元の黒リボンと紫のブローチ
    mb.bow(front(0, 1.180, 0.010), 0.034 * k, m["deep"], tail_len=0.85)
    c = front(0, 1.184, 0.024)
    gc.ellipsoid("BroochRim", c, (0.0125 * k, 0.0060 * k, 0.0165 * k), m["silver"])
    gc.ellipsoid("Brooch", c + V((0, -0.0040 * k, 0)), (0.0092 * k, 0.0055 * k, 0.0128 * k), m["gem"])
    gc.ellipsoid("BroochShine", c + V((-0.0032 * k, -0.0094 * k, 0.0042 * k)),
                 (0.0026 * k, 0.0012 * k, 0.0034 * k), m["glint"], segs=12, rows=8)
    for s in (-1, 1):
        gc.ellipsoid("BroochBead", c + V((0, 0, s * 0.020 * k)), (0.0035 * k,) * 3, m["silver"],
                     segs=12, rows=8)

    # パフスリーブ + 細い袖 + 広がるレースの袖口
    for side in (-1, 1):
        gc.puff(b, "Puff", side, 0.06, 0.66, black, swell=0.022, base=0.007, pleat=0.07)
        gc.sleeve(b, "Sleeve", side, [0.55, 0.75, 1.0, 1.25, 1.55], [0.008, 0.006, 0.0065, 0.008, 0.010],
                  black)
        gc.sleeve(b, "Flare", side, [1.52, 1.66, 1.78, 1.87], [0.010, 0.011, 0.017, 0.025],
                  m["sheer"])
        gc.cuff_frill(b, side, 1.54, 0.011, -0.8, lace, 0.016, 13)
        gc.cuff_frill(b, side, 1.86, 0.026, 1.0, lace, 0.019, 15)
        gc.cuff_frill(b, side, 1.80, 0.020, 1.0, m["deep"], 0.012, 13)
        ring = gc.arm_ring(b, side, 1.55, b.arm_radius(1.55) + 0.0115, 40)[0]
        mb.tube("CuffTrim", ring + ring[:1], 0.0026, m["silver"], segs=8, n=64, up=(0, 0, 1))

    # コルセット (下が少し尖る) と編み上げ
    rows = []
    for i in range(13):
        t = i / 12
        ring = []
        for j in range(128):
            a = TAU * j / 128
            d = math.atan2(math.sin(a), math.cos(a))
            z0 = 0.938 - 0.028 * max(0, 1 - abs(d) / 0.9)
            z1 = 1.040 - 0.014 * max(0, 1 - abs(d) / 0.45) + 0.006 * math.exp(-((abs(d) - 0.8) / 0.3) ** 2)
            ring.append(b.torso_point(z0 + (z1 - z0) * t, a, 0.0145))
        rows.append(ring)
    mb.apply_solidify(mb.loft("Corset", rows, m["deep"], cap=False), 0.003)
    for edge in (rows[0], rows[-1]):
        mb.tube("CorsetTrim", edge + edge[:1], 0.0028 * k, lace, segs=8, n=160, up=(0, 0, 1))
    for a in (-0.95, -0.5, 0.5, 0.95, math.pi - 0.45, math.pi + 0.45):
        mb.tube("Boning", [b.torso_point(z, a, 0.0165) for z in (0.940, 0.975, 1.01, 1.036)],
                0.0017 * k, black, segs=8, n=20)
    zz = [0.940, 0.962, 0.984, 1.006, 1.028]
    for i in range(len(zz) - 1):
        for s in (-1, 1):
            mb.tube("Lacing", [b.torso_point(zz[i], -s * 0.26, 0.0185),
                               b.torso_point((zz[i] + zz[i + 1]) / 2, 0, 0.0195),
                               b.torso_point(zz[i + 1], s * 0.26, 0.0185)],
                    0.0017 * k, m["silver"] if s > 0 else lace, segs=8, n=16)
    for z in zz:
        for s in (-1, 1):
            button(m, b.torso_point(z, s * 0.29, 0.019), 0.0040 * k,
                   (s * math.sin(0.29), -math.cos(0.29), 0))

    # 長いスカート: 下段・中段・腰の重ね。それぞれ裾にレース
    def tier(name, z0, z1, r, off, pleat, folds, mat, power, rows=34):
        rings = gc.skirt_rings(b, z0, z1, r, off, pleat, folds=folds, rows=rows, power=power)
        ob = mb.loft(name, rings, mat, cap=False)
        gc.skirt_shade(ob, rings, m["deep"], folds)
        mb.apply_solidify(ob, 0.003)
        return rings

    under = tier("SkirtUnder", 0.940, 0.085, 0.340, 0.010, 0.085, 20, m["sheer"], 0.95, 44)
    gc.hem(under, 0.052, 0.012, 56, black)
    lace_band(under[-3], [V((p.x * 0.15, p.y * 0.15, -1)).normalized() for p in under[-3]], lace,
              0.022 * k, 48, normal=[V((p.x, p.y, 0)).normalized() for p in under[-3]])
    mid = tier("SkirtMid", 0.945, 0.430, 0.335, 0.017, 0.080, 16, black, 0.95)
    gc.hem(mid, 0.050, 0.012, 42, m["lace"])
    lace_band([p + V((p.x, p.y, 0)).normalized() * 0.004 for p in mid[-5]],
              [V((p.x * 0.3, p.y * 0.3, -1)).normalized() for p in mid[-5]], black,
              0.040 * k, 40, normal=[V((p.x, p.y, 0)).normalized() for p in mid[-5]])
    over = gc.skirt_rings(b, 0.950, 0.735, 0.262, 0.026, 0.040, folds=10, rows=16, power=0.88)
    for j, ring in enumerate(over):                   # 前が開いて横へ長くなるペプラム
        t = j / (len(over) - 1)
        for i, p in enumerate(ring):
            a = TAU * i / len(ring)
            p.z += t * 0.075 * k * max(math.cos(a), 0) ** 2
    pep = mb.loft("Peplum", over, m["deep"], cap=False)
    mb.apply_solidify(pep, 0.003)
    lace_band(over[-1], [(over[-1][i] - over[-4][i]).normalized() for i in range(len(over[-1]))],
              lace, 0.028 * k, 34, normal=[V((p.x, p.y, 0)).normalized() for p in over[-1]])
    mb.bow(b.torso_point(0.970, math.pi, 0.026), 0.072 * k, m["deep"], normal=(0, 1, 0),
           tail_len=1.9)

    mb.skin_layer(b, "Tights", m["stock"], 0.0, 0.60).modifiers.new("Thick", "SOLIDIFY").thickness = 0.001
    gc.shoes(b, m["shoe"], m["sole"])


mb.register_outfit("gothic", gown)


# ====================================================================
# 髪と髪飾り
# ====================================================================
def hairdo(b, head, hair, hair2, hair3):
    h, c, hk = b.head_h, head.center, b.hk
    S = lambda u, deg, off=0.016: head.surface(u, math.radians(deg), off * hk)
    mb.hair_cap(head, hair, off=0.011, front=0.82, side=0.45, back=0.14)
    sh = b.params.shoulder

    # 前髪: (毛先の角度, 毛先の高さ, 半幅, 根元の角度, 浮き)。キャラの左寄りで分けて流す
    bangs = [(-52, 0.30, 0.018, -6, 0.022), (-40, 0.40, 0.022, 6, 0.024),
             (-27, 0.51, 0.024, 16, 0.026), (-14, 0.45, 0.018, 20, 0.022),
             (-4, 0.36, 0.010, 22, 0.026), (2, 0.53, 0.021, 22, 0.021),
             (17, 0.56, 0.016, 27, 0.022), (34, 0.43, 0.018, 30, 0.024),
             (47, 0.36, 0.019, 36, 0.022), (60, 0.24, 0.016, 40, 0.024)]
    for deg, u, w, root, lift in bangs:
        mb.strand([S(0.965, root, 0.012), S(0.885, (root * 2 + deg) / 3, lift + 0.002),
                   S(0.74, (root + deg * 1.4) / 2.4, lift), S((u + 0.70) / 2, deg * 0.97, lift - 0.001),
                   S(u, deg - 3 if deg < 20 else deg + 3, lift)],
                  w * hk, hair, center=c, thick=0.0052, n=44, profile=[0.45, 0.9, 1.0, 0.75, 0.02])

    for s in (-1, 1):                                  # 顔の横から胸の前へ落ちる長い房
        for j, (deg, w, zend, xo, yo) in enumerate(((64, 0.020, 0.86, 0.118, -0.100),
                                                    (76, 0.015, 0.74, 0.175, -0.072))):
            mb.strand([S(0.93, s * (deg - 26)), S(0.72, s * deg, 0.025), S(0.42, s * (deg + 5), 0.027),
                       S(0.13, s * (deg + 6), 0.032),
                       b.p(s * (0.100 + 0.03 * j) * sh, -0.066 + 0.02 * j, 1.180),
                       b.p(s * (0.128 + 0.030 * j) * sh, -0.092 + 0.02 * j, 1.075),
                       b.p(s * xo, yo, 0.96),
                       b.p(s * (xo + 0.07), yo + 0.030, zend)],
                      w * hk, hair if j == 0 else hair2, center=c, thick=0.0062, n=64,
                      profile=[0.45, 0.85, 1.0, 0.95, 0.75, 0.5, 0.02], wave=s * 0.022,
                      waves=1.6, phase=j * 2.0, depth_wave=0.008)

    # 後ろ髪: ふくらはぎまで。外側の毛先は大きく流す
    n = 15
    for i in range(n):
        f = i / (n - 1) * 2 - 1
        deg = 180 + f * 100
        sx = math.sin(math.radians(deg))
        zend = 0.36 + 0.24 * abs(f) + 0.08 * math.sin(i * 1.9)
        flow = 0.10 * abs(f) * math.copysign(1, sx or 1)
        mb.strand([S(0.94, deg, 0.010), S(0.66, deg, 0.022), S(0.30, deg, 0.025),
                   b.p(sx * 0.135, 0.108 - 0.045 * abs(f), 1.150),
                   b.p(sx * 0.165, 0.135 - 0.055 * abs(f), 0.98),
                   b.p(sx * 0.200, 0.190 - 0.06 * abs(f), 0.76),
                   b.p(sx * 0.245 + flow * 0.5, 0.205 - 0.07 * abs(f), 0.56),
                   b.p(sx * 0.290 + flow + 0.03 * math.sin(i * 2.6), 0.215 - 0.08 * abs(f), zend)],
                  (0.034 + 0.014 * (i % 2)) * hk, (hair, hair2, hair3, hair2)[i % 4], center=c,
                  thick=0.013, profile=[0.45, 0.85, 1.0, 0.98, 0.85, 0.55, 0.02], n=72,
                  wave=0.034, waves=2.0, phase=i * 0.95, depth_wave=0.016,
                  roll=0.50 * math.sin(i * 2.4))
    for s in (-1, 1):                                  # 宙になびく細い毛束
        for j, (z, x, y) in enumerate(((0.90, 0.30, 0.06), (0.56, 0.34, 0.10))):
            mb.strand([S(0.62, s * (92 + 14 * j), 0.018), S(0.20, s * (96 + 14 * j), 0.028),
                       b.p(s * 0.155, 0.075, 1.16), b.p(s * 0.215, 0.095 + y * 0.3, (1.16 + z) / 2),
                       b.p(s * x, y, z), b.p(s * (x + 0.055), y - 0.02, z + 0.035)],
                      0.018 * hk, hair3, center=V((0, 1.2, 1.0)), thick=0.005, n=56,
                      profile=[0.4, 0.9, 1.0, 0.8, 0.5, 0.02], wave=s * 0.020, waves=1.7,
                      phase=j * 1.7)

    # 頭頂の流れ (分け目から)
    for deg in (-165, -130, -95, -62, -30, 55, 85, 115, 148, 180):
        mb.strand([S(0.985, 20 if abs(deg) < 100 else deg * 0.2, 0.012), S(0.93, deg * 0.8, 0.018),
                   S(0.79, deg, 0.016), S(0.60, deg * 1.04, 0.009)], 0.030 * hk, hair, center=c,
                  thick=0.006, profile=[0.3, 0.9, 1.0, 0.02], n=20)

    # ハーフアップの編み込み: 両こめかみから後ろへ
    for s in (-1, 1):
        path = mb.catmull([S(0.78, s * 62, 0.026), S(0.72, s * 90, 0.030), S(0.67, s * 125, 0.033),
                           S(0.63, s * 158, 0.034), S(0.61, s * 178, 0.034)], 17)
        for i in range(16):
            a, d = path[i], path[i + 1] - path[i]
            up = V((0, 0, 1))
            side = 1 if i % 2 else -1
            mb.strand([a + up * 0.010 * side * hk - d * 0.35, a + d * 0.5 + (a - c).normalized() * 0.003,
                       a - up * 0.008 * side * hk + d * 1.35],
                      0.0085 * hk, hair if i % 2 else hair2, center=c, thick=0.0050,
                      profile=[0.35, 1.0, 0.35], n=12, segs=12, name="Braid")


def ribbons(b, head, black, silver, gem):
    hk, c = b.hk, head.center
    for s in (-1, 1):
        p = head.surface(0.70, math.radians(s * 92), 0.050 * hk)
        nr = V((s * 0.9, -0.42, 0.1)).normalized()
        mb.bow(p, 0.048 * hk, black, normal=nr, up=(0, 0, 1), tails=False)
        for j, (dx, ln) in enumerate(((0.010, 0.13), (0.030, 0.17))):
            mb.ribbon([p + V((s * 0.004, 0.004 * j, -0.004)),
                       p + V((s * dx, 0.010, -ln * 0.45 * b.k)),
                       p + V((s * (dx + 0.028), 0.022 + 0.012 * j, -ln * b.k))],
                      [0.008 * hk, 0.013 * hk, 0.017 * hk], black, normal=nr)
    p = head.surface(0.745, math.radians(78), 0.050 * hk)
    nr = (p - c).normalized()
    mb.heart(p + nr * 0.006, 0.013 * hk, silver, normal=nr, depth=0.4)
    gc.ellipsoid("HairGem", p + nr * 0.013, (0.0062 * hk,) * 3, gem, segs=16, rows=10)


def make():
    gc.reset()
    m = materials()
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="Gothic")
        face = mb.face_texture("GothicFace", iris=(206, 92, 214), iris_top=(70, 22, 122),
                               lash=(66, 44, 74), brow=(150, 140, 176), mouth="smile",
                               highlight=None, blush=0.55, eye_scale=0.92,
                               tareme=-0.008)
        head = mb.Head(b, face)
    col = mb.wear(b, "gothic")
    names = ("Bodice", "Yoke", "Corset", "SkirtUnder", "SkirtMid", "Peplum", "StandCollar",
             "Puff", "Sleeve", "Flare")
    body_clothes = [o for o in col.objects if o.name.split(".")[0] in names[:7]]

    h = b.head_h
    hair = mb.toon("Silver1", (232, 230, 244), (178, 172, 212), edge=0.10,
                   band=(b.chin_z + 0.865 * h, 0.0030, (255, 255, 255)))
    hair2 = mb.toon("Silver2", (222, 220, 240), (170, 164, 208), edge=0.10)
    hair3 = mb.toon("Silver3", (232, 222, 244), (186, 170, 218), edge=0.08)
    with mb.group("Hair") as hc:
        hairdo(b, head, hair, hair2, hair3)
    gc.set_line(hc, (112, 100, 150), 0.0009)
    gc.push_out([o for o in hc.objects if o.name.startswith("Strand")], body_clothes,
                margin=0.012, z_max=1.19 * b.k)
    with mb.group("Acc"):
        ribbons(b, head, mb.toon("HairRibbon", (54, 44, 66), (32, 26, 44), edge=0.3),
                m["silver"], m["gem"])
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    gc.run("girl_gothic", OUT, make,
           ("Bodice", "Yoke", "Corset", "SkirtUnder", "SkirtMid", "Tights", "Puff", "Sleeve"),
           "gothic", bg=(178, 170, 208))
