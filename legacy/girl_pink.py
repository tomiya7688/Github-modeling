"""薄ピンクの長髪・黒ハイウエストスカートの女の子。
blender -b --factory-startup --python-exit-code 1 --python girl_pink.py [-- --only front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os

import bpy

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_common as gc
import mmd_base as mb

V, TAU = gc.V, gc.TAU
OUT = os.path.join(gc.HERE, "output", "mmd", "pink")

# 体型は服を着た参考画像の輪郭に合わせる
SIZES = mb.BodyParams(height=1.52, underbust=0.96, bust=1.16, waist=0.95, hips=1.04, thigh_upper=1.08)

POSE = {
    # キャラの右手 (画面左): 体の横で軽く開く
    "R": {"arm": [(-0.112, 0.008, 1.158), (-0.205, 0.014, 0.975), (-0.268, -0.030, 0.815)],
          "hand_dir": (-0.62, -0.20, -0.76), "palm": (0.70, -0.20, -0.62), "curl": 0.28},
    # キャラの左手 (画面右): 顔の横でスマホを持つ
    "L": {"arm": [(0.112, 0.008, 1.158), (0.212, -0.040, 1.040), (0.190, -0.125, 1.180)],
          "hand_dir": (-0.62, -0.05, 0.78), "palm": (0.05, 1.0, 0.10), "curl": 0.45},
}


def materials():
    T = mb.toon
    return dict(blouse=T("PinkBlouse", (246, 204, 222), (214, 160, 192), edge=0.05),
                trim=T("PinkTrim", (253, 224, 236), (222, 175, 204), edge=0.05),
                black=T("BlackCloth", (58, 50, 68), (36, 30, 46), edge=0.15),
                frill=T("BlackFrill", (80, 68, 90), (50, 42, 62), edge=0.10),
                ribbon=T("BlackRibbon", (44, 34, 50), (26, 20, 34), edge=0.2),
                lace=T("Lace", (22, 16, 28), (14, 10, 20)),
                sock=T("BlackSock", (54, 46, 62), (34, 28, 44), edge=0.05),
                gem=T("Gem", (232, 60, 170), (170, 30, 130), edge=0.2),
                silver=T("Silver", (236, 232, 240), (180, 174, 196)),
                shoe=T("PinkShoeBlack", (50, 40, 56), (30, 24, 38), edge=0.2))


def outfit(b):
    """衣装だけを作る (素体は変えない)。"""
    m = materials()
    blouse(b, m)
    skirt(b, m)
    sleeves(b, m)
    mb.skin_layer(b, "Sock", m["sock"], 0.0, 0.668)     # 上端はスカートの内側
    gc.shoes(b, m["shoe"], m["lace"])


mb.register_outfit("pink", outfit)


def blouse(b, m):
    mb.skin_layer(b, "Blouse", m["blouse"], 0.93, 1.222, off=0.0060, x_max=0.146 * b.params.shoulder)
    mb.skin_layer(b, "CollarFlat", m["trim"], 1.183, 1.224, off=0.0100, x_max=0.072)
    angs = [TAU * i / 48 for i in range(48)]
    neck = [b.p(0.0315 * math.sin(a), -0.0315 * math.cos(a) + 0.009, 1.226) for a in angs]
    mb.tube("Collar", neck + neck[:1], 0.0058, m["trim"], rb=0.005, up=(0, 0, 1), segs=12, n=64)
    mb.frill(neck, [V((math.sin(a) * 0.9, -math.cos(a) * 0.9, -0.62)) for a in angs], m["trim"],
             length=0.022, waves=18, amp=0.003, closed=True, normal=(0, 0, 1))
    # 前立て・ボタン・左右のフリル
    zs = (1.145, 1.11, 1.075, 1.045, 1.02)
    front = [b.torso_point(z, 0.0, 0.0100) for z in zs]
    mb.ribbon(front, 0.011, m["trim"], notch=False, name="Placket")
    for s in (-1, 1):
        mb.frill([p + V((s * 0.012, 0.000, 0)) for p in front], (s, -0.25, 0), m["trim"],
                 length=0.018, waves=11, amp=0.004, normal=(0, -1, 0))
    for z in (1.115, 1.083, 1.051):
        p = b.torso_point(z, 0, 0.014)
        mb.tube("Button", [p, p + V((0, -0.004, 0))], 0.0048, m["lace"], segs=12, n=8)
    # 胸元の黒リボンと宝石
    p = b.torso_point(1.162, 0, 0.022)
    mb.bow(p, 0.052, m["ribbon"], tail_len=1.0)
    g = p + V((0, -0.016, 0.002))
    for name, mat, r, d in (("GemRim", m["silver"], 0.015, 0.0), ("Gem", m["gem"], 0.011, -0.004)):
        rings = [[g + V((r * s * math.cos(a), d - 0.006 * (1 - s), r * 1.3 * s * math.sin(a)))
                  for a in angs] for s in (1.0, 0.75, 0.3)]
        mb.loft(name, rings, mat)


def skirt(b, m):
    # ハイウエストのコルセット部分
    gc.band_loft(b, "Waist", 0.925, 1.028, 0.0135, m["black"])
    for z in (0.927, 1.026):
        ring = b.torso_ring(z, 0.0150, 64)
        mb.tube("WaistTrim", ring + ring[:1], 0.0030, m["frill"], segs=8, n=96, up=(0, 0, 1))
    # 編み上げ (正面の X と蝶結び)
    zs = [1.018, 0.996, 0.974, 0.952]
    for s in (-1, 1):
        for z0, z1 in zip(zs, zs[1:]):
            mb.tube("LaceX", [b.torso_point(z0, -0.34 * s, 0.0175), b.torso_point((z0 + z1) / 2, 0, 0.0185),
                              b.torso_point(z1, 0.34 * s, 0.0175)], 0.0021, m["lace"], segs=8, n=12)
        for z in zs:
            p = b.torso_point(z, 0.34 * s, 0.0165)
            mb.tube("Eyelet", [p, p + V((0, -0.004, 0))], 0.0038, m["silver"], segs=10, n=6)
    p = b.torso_point(0.955, 0, 0.022)
    mb.bow(p, 0.027, m["lace"], tails=False)
    for s in (-1, 1):
        mb.ribbon([p, p + V((s * 0.018, -0.022, -0.045)), p + V((s * 0.040, -0.040, -0.115))],
                  [0.0032, 0.0036, 0.0045], m["lace"])

    # 肩ひも (外側に黒いフリル)
    for s in (-1, 1):
        def at(z, ang, off):
            return b.torso_point(z, s * ang, off)
        pts = [at(1.020, 0.62, 0.0150), at(1.085, 0.66, 0.0150), at(1.135, 0.72, 0.0150),
               at(1.175, 0.85, 0.0155), b.p(s * 0.076 * b.params.shoulder, 0.006, 1.212),
               at(1.175, math.pi - 0.75, 0.0150), at(1.10, math.pi - 0.62, 0.0140),
               at(1.020, math.pi - 0.62, 0.0140)]
        mb.tube("Strap", pts, 0.0095, m["black"], rb=0.0030, up=(1, 0, 0), segs=12, n=60)
        path = [p + V((s * 0.008, 0, 0)) for p in pts[1:7]]
        dirs = [V((s, -0.45, -0.1)), V((s, -0.4, 0.05)), V((s * 0.9, -0.3, 0.5)),
                V((s * 0.8, 0, 0.75)), V((s * 0.9, 0.3, 0.5)), V((s, 0.45, -0.05))]
        mb.frill(path, dirs, m["black"], length=0.038, waves=12, amp=0.008, normal=(0, -1, 0))

    # フレアスカート + 裾フリル
    rings = gc.skirt_rings(b, 0.935, 0.690, 0.295, 0.014, 0.100, power=0.70, folds=12,
                           sway=(0.040, 0.0))
    ob = mb.loft("Skirt", rings, m["black"], cap=False)
    gc.paint_folds(ob, rings, mb.toon("BlackFold", (38, 30, 48), (26, 20, 34)), 12)
    mb.apply_solidify(ob, 0.003)
    gc.hem_frill(rings, 0.040, 0.011, 34, m["frill"])
    under = gc.skirt_rings(b, 0.930, 0.672, 0.265, 0.008, 0.06, folds=12, sway=(0.022, 0.0))
    mb.apply_solidify(mb.loft("Petticoat", under, m["ribbon"], cap=False), 0.002)


def sleeves(b, m):
    for side in (-1, 1):
        gc.sleeve(b, side, [(0.06, 0.007), (0.35, 0.009), (0.75, 0.007), (1.0, 0.010),
                            (1.30, 0.012), (1.58, 0.021), (1.76, 0.017), (1.86, 0.004)],
                  m["blouse"], ripple=0.05)
        gc.cuff_frill(b, side, 1.855, 0.004, m["trim"], length=0.030, waves=11)
        # 袖口の黒いひもリボン
        r, p, d = gc.arm_ring(b, side, 1.82, b.arm_radius(1.82) + 0.010 * b.k)
        mb.tube("CuffBand", r + r[:1], 0.0028, m["lace"], segs=8, n=64, up=d)
        out = V((side * 0.55, -1, 0.1))
        out = (out - d * out.dot(d)).normalized()
        q = p + out * (b.arm_radius(1.82) + 0.016 * b.k)
        mb.bow(q, 0.022, m["lace"], normal=out, up=-d, tail_len=1.9)


# ====================================================================
def hairdo(b, head, hair, hair2, hair3):
    h = b.head_h
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.45, back=0.14)
    gc.bangs(b, head, hair, [
        (-58, 0.20, 0.018, -34), (-44, 0.40, 0.022, -20), (-28, 0.55, 0.022, -6),
        (-14, 0.545, 0.018, 8), (-1, 0.43, 0.015, 14), (-9, 0.50, 0.010, 16),
        (12, 0.57, 0.019, 18), (27, 0.585, 0.021, 24), (41, 0.47, 0.022, 28),
        (55, 0.30, 0.019, 36)])
    gc.crown(b, head, hair)
    gc.side_locks(b, head, hair, ends=(1.03, 1.04), thin=hair2)
    gc.back_hair(b, head, [hair2, hair2, hair3], zend=0.66, drift=-0.15, spread=1.08, seed=3,
                 wave=0.040, puff=0.028)

    # 風になびく房 (キャラの右へ広がる)
    for i, (ex, ez, w) in enumerate(((0.40, 0.90, 0.030), (0.36, 0.76, 0.034), (0.31, 0.66, 0.030),
                                     (0.45, 1.02, 0.018), (0.27, 0.60, 0.026))):
        S = lambda u, deg, off: gc.surf(b, head, u, deg, off)
        deg = -115 - 9 * i
        pts = [S(0.88, deg, 0.008), S(0.50, deg, 0.018), S(0.18, deg - 10, 0.018),
               b.p(-0.135 - 0.01 * i, 0.095, 1.150), b.p(-0.22 - 0.01 * i, 0.125, 1.01),
               b.p(-(0.22 + ex) / 2, 0.14, (1.01 + ez) / 2), b.p(-ex, 0.12, ez)]
        mb.strand(pts, w * b.hk, hair2 if i % 2 else hair3, center=head.center, thick=w * 0.34,
                  n=56, profile=[0.3, 0.75, 1.0, 0.9, 0.7, 0.4, 0.02], wave=0.038, waves=1.7,
                  phase=i * 1.3, depth_wave=0.022, name="Wind")

    # 片側 (キャラの右) の結んだ髪
    tie = V((-0.455 * h, 0.02 * h, b.chin_z + 0.780 * h))
    core = V((-0.14, 0.05, 1.2))
    locks = [  # (中間x, 中間z, 毛先x, 毛先y, 毛先z, 半幅, 位相)
        (0.200, 1.215, 0.300, 0.020, 0.860, 0.030, 0.0),
        (0.215, 1.180, 0.350, 0.060, 0.930, 0.024, 1.4),
        (0.180, 1.170, 0.245, -0.010, 0.920, 0.024, 2.6),
        (0.225, 1.240, 0.395, 0.030, 1.050, 0.017, 3.7),
        (0.185, 1.140, 0.280, 0.080, 0.790, 0.028, 4.9)]
    for j, (mx, mz, ex, ey, ez, w, ph) in enumerate(locks):
        pts = [tie + V((0.012, 0, 0.004)),
               tie + V((-0.040, 0.004 * j, 0.020 - 0.004 * j)),
               tie + V((-0.078, 0.006 * j - 0.01, -0.030)),
               b.p(-mx, 0.035, mz),
               b.p(-(mx + ex) / 2 - 0.01, (0.035 + ey) / 2, (mz + ez) / 2),
               b.p(-ex, ey, ez)]
        mb.strand(pts, w * b.hk, hair if j % 2 == 0 else hair2, center=core, thick=w * 0.36,
                  n=56, profile=[0.25, 0.75, 1.0, 0.95, 0.75, 0.45, 0.02], wave=-0.022,
                  waves=1.8, phase=ph, depth_wave=0.018, name="Tail")
    # アホ毛
    S = lambda *a: gc.surf(b, head, *a)
    mb.strand([S(0.975, 0, 0.012), S(1.0, -10, 0.040), S(0.93, -45, 0.052)], 0.004, hair,
              center=head.center, profile=[0.8, 1.0, 0.6, 0.02], n=16)

    # 黒いリボン
    rib = mb.toon("HairRibbon", (50, 38, 56), (28, 20, 36), edge=0.2)
    p = tie + V((-0.020, -0.032, 0.008))
    n = V((-0.42, -0.9, 0.08)).normalized()
    with mb.group("Acc"):
        mb.bow(p, 0.064 * b.hk, rib, normal=n, up=(-0.22, 0, 1), tails=False)
        for dx, ex, ez, w in ((-0.015, -0.040, -0.200, 0.011), (0.012, 0.022, -0.165, 0.010)):
            mb.ribbon([p + n * 0.004, p + V((dx - 0.012, -0.010, -0.070)),
                       p + V((ex, -0.004, ez))], [w * 0.6, w, w * 1.1], rib, normal=n)


def phone(b):
    body = mb.toon("PhoneBody", (222, 204, 220), (184, 164, 190), edge=0.1)
    dark = mb.toon("PhoneDark", (48, 40, 58), (30, 24, 40))
    lens = mb.toon("PhoneLens", (90, 90, 130), (50, 46, 80), edge=0.3)
    heart = mb.toon("PhoneHeart", (190, 180, 250), (150, 130, 220))
    wrist, d, n, t = b.hand_frame(1)
    c = wrist + (d * 0.052 + n * 0.022) * b.k + V((-0.008, 0, 0.044 * b.k))
    up = V((-0.20, 0.0, 1.0)).normalized()
    face = V((0.05, -1.0, 0.0))
    face = (face - up * face.dot(up)).normalized()
    rt = up.cross(face).normalized()

    def rrect(w, hh, r, off):
        ring = []
        for cx, cz, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for i in range(9):
                a = math.radians(a0 + i * 90 / 8)
                ring.append(c + rt * (cx * (w - r) + r * math.cos(a))
                            + up * (cz * (hh - r) + r * math.sin(a)) + face * off)
        return ring

    ob = mb.loft("Phone", [rrect(0.0345, 0.0715, 0.011, o) for o in (-0.0042, 0.0042)], body)
    ob["line"] = 0.0010
    base = c + up * 0.045 + rt * 0.011
    mb.loft("PhoneCam", [[base + face * o + rt * (0.017 * math.copysign(abs(math.cos(a)) ** 0.5, math.cos(a)))
                          + up * (0.017 * math.copysign(abs(math.sin(a)) ** 0.5, math.sin(a)))
                          for a in (TAU * i / 40 for i in range(40))] for o in (0.0040, 0.0062)], body)
    for dx, dz in ((0.008, 0.008), (0.008, -0.008), (-0.007, 0.0)):
        p = base + rt * dx + up * dz
        mb.tube("PhoneLensRim", [p + face * 0.005, p + face * 0.0085], 0.0068, dark, segs=20, n=6)
        mb.tube("PhoneLensGlass", [p + face * 0.008, p + face * 0.0095], 0.0036, lens, segs=16, n=6)
    mb.heart(c - up * 0.008 + face * 0.0055, 0.015, heart, normal=face, up=up, depth=0.18)


def build():
    mb.reset(threads=2)
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="Pink", skin=(255, 232, 222))
        face = mb.face_texture("PinkFace", iris=(214, 92, 238), iris_top=(70, 16, 130),
                               skin=(255, 232, 222), brow=(178, 112, 150), lash=(96, 36, 70),
                               mouth="small", highlight=None, blush=0.75, tareme=0.004)
        head = mb.Head(b, face)
    h = b.head_h
    hair = mb.toon("Hair", (242, 196, 232), (204, 150, 208), edge=0.06,
                   band=(b.chin_z + 0.862 * h, 0.0034, (255, 232, 250)))
    hair2 = mb.toon("HairLong", (240, 194, 232), (200, 148, 208), edge=0.06)
    hair3 = mb.toon("HairTip", (250, 214, 240), (214, 164, 220), edge=0.06)
    with mb.group("Hair") as col:
        hairdo(b, head, hair, hair2, hair3)
    for ob in col.objects:
        ob["line_color"], ob["line"] = (150, 84, 140), 0.0009
    with mb.group("Acc"):
        phone(b)
    mb.wear(b, "pink")
    gc.clear_skirt(b, col, "pink")
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    b, head = build()
    gc.finish(b, head, OUT, "pink", (236, 226, 244), 26,
              ("Blouse", "Waist", "Skirt", "Petticoat", "Sock"))
