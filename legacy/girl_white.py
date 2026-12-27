"""銀髪・赤い瞳・白ブラウスと青灰色ロングスカートの女の子。
blender -b --factory-startup --python-exit-code 1 --python girl_white.py [-- --only front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_common as gc
import mmd_base as mb

V, TAU = gc.V, gc.TAU
OUT = os.path.join(gc.HERE, "output", "mmd", "white")

# 体型は服を着た参考画像の輪郭に合わせる
SIZES = mb.BodyParams(height=1.50, underbust=0.97, bust=1.10, waist=0.97, hips=1.04,
                      thigh_upper=1.04)

POSE = {
    "R": {"arm": [(-0.112, 0.008, 1.158), (-0.196, 0.016, 0.966), (-0.245, -0.035, 0.800)],
          "hand_dir": (-0.45, -0.25, -0.86), "palm": (0.85, -0.15, -0.45), "curl": 0.30},
    "L": {"arm": [(0.112, 0.008, 1.158), (0.196, 0.016, 0.966), (0.245, -0.035, 0.800)],
          "hand_dir": (0.45, -0.25, -0.86), "palm": (-0.85, -0.15, -0.45), "curl": 0.30},
}


def materials():
    T = mb.toon
    return dict(white=T("WhiteBlouse", (250, 250, 253), (205, 211, 230), edge=0.08),
                trim=T("WhiteTrim", (253, 253, 255), (214, 218, 236), edge=0.0),
                skirt=T("BlueGray", (118, 148, 166), (88, 114, 138), edge=0.15),
                fold=T("BlueGrayFold", (96, 123, 146), (74, 97, 122), edge=0.15),
                belt=T("Belt", (98, 122, 144), (70, 90, 114), edge=0.15),
                navy=T("Navy", (52, 62, 108), (34, 40, 78), edge=0.15),
                sky=T("SkyRibbon", (104, 152, 198), (72, 110, 162), edge=0.1),
                button=T("ShellButton", (214, 222, 236), (170, 180, 206)),
                sock=T("WhiteSock", (246, 246, 250), (204, 208, 228)),
                shoe=T("NavyShoe", (58, 64, 98), (38, 42, 70), edge=0.2),
                sole=T("NavySole", (34, 34, 52), (24, 24, 40)))


def outfit(b):
    """衣装だけを作る (素体は変えない)。"""
    m = materials()
    blouse(b, m)
    skirt(b, m)
    mb.skin_layer(b, "Sock", m["sock"], 0.0, 0.40)
    gc.shoes(b, m["shoe"], m["sole"])


mb.register_outfit("white", outfit)


def collar(b, m, s):
    """胴の表面に沿う折り襟 (s: 左右)。"""
    def curve(ctrl, i):
        return gc.V((*mb.catmull([V((z, a, 0)) for z, a in ctrl], 13)[i][:2], 0))
    inner = [(1.214, 0.22), (1.188, 0.055), (1.158, 0.0)]
    outer = [(1.200, 1.75), (1.163, 0.95), (1.140, 0.40)]
    cols = []
    for i in range(13):
        a, o = curve(inner, i), curve(outer, i)
        col = []
        for j in range(9):
            z, ang = a.x + (o.x - a.x) * j / 8, a.y + (o.y - a.y) * j / 8
            col.append(b.torso_point(z, s * ang, 0.0125))
        cols.append(col)
    ob = mb.loft("CollarFlap", cols, m["trim"], cap=False, closed=False)
    mb.apply_solidify(ob, 0.0025)
    edge = [c[-1] for c in cols] + cols[-1][::-1][1:]                  # 縁の細い線
    out = [p + V((p.x, p.y - 0.01 * b.k, 0)).normalized() * 0.0022 for p in edge]
    mb.tube("CollarPiping", out, 0.0016, m["sky"], segs=8, n=64, up=(0, 0, 1))


def blouse(b, m):
    mb.skin_layer(b, "Blouse", m["white"], 0.93, 1.224, off=0.0062, x_max=0.146 * b.params.shoulder)
    for s in (-1, 1):
        collar(b, m, s)
    angs = [TAU * i / 48 for i in range(48)]
    neck = [b.p(0.0318 * math.sin(a), -0.0318 * math.cos(a) + 0.009, 1.226) for a in angs]
    mb.tube("Collar", neck + neck[:1], 0.0055, m["trim"], rb=0.005, up=(0, 0, 1), segs=12, n=64)
    zs = (1.140, 1.105, 1.07, 1.04, 1.02)
    mb.ribbon([b.torso_point(z, 0.0, 0.0100) for z in zs], 0.010, m["trim"], notch=False,
              name="Placket")
    for z in (1.110, 1.074, 1.038):
        p = b.torso_point(z, 0, 0.0125)
        mb.tube("Button", [p, p + V((0, -0.0035, 0))], 0.0042, m["button"], segs=12, n=8)
    # 胸元の細いリボン
    p = b.torso_point(1.153, 0, 0.022)
    mb.bow(p, 0.040, m["navy"], tails=False)
    for s, mat, ln in ((-1, m["navy"], 1.0), (1, m["navy"], 0.9), (-1, m["sky"], 0.75),
                       (1, m["sky"], 1.15)):
        k = 1.0 if mat == m["navy"] else 1.9
        mb.ribbon([p + V((0, -0.004, 0)), p + V((s * 0.015 * k, -0.012, -0.045 * ln)),
                   p + V((s * 0.028 * k, -0.010, -0.110 * ln))], [0.0045, 0.0055, 0.0065], mat)
    # 半袖
    for side in (-1, 1):
        gc.sleeve(b, side, [(0.06, 0.007), (0.28, 0.012), (0.55, 0.016), (0.80, 0.018)],
                  m["white"], ripple=0.07)
        r, p, d = gc.arm_ring(b, side, 0.775, b.arm_radius(0.775) + 0.0185 * b.k)
        mb.tube("SleeveHem", r + r[:1], 0.0030, m["trim"], segs=8, n=64, up=d)


def skirt(b, m):
    rings = gc.skirt_rings(b, 0.945, 0.215, 0.255, 0.014, 0.100, rows=44, power=0.62, folds=11,
                           sway=(-0.040, 0.020))
    ob = mb.loft("Skirt", rings, m["skirt"], cap=False)
    gc.paint_folds(ob, rings, m["fold"], 11)
    mb.apply_solidify(ob, 0.003)
    edge = rings[-1]
    mb.tube("SkirtHem", edge + edge[:1], 0.0028, m["skirt"], segs=8, n=384, up=(0, 0, 1))
    gc.band_loft(b, "Waist", 0.925, 0.985, 0.0155, m["belt"])
    for z in (0.927, 0.983):
        ring = b.torso_ring(z, 0.0170, 64)
        mb.tube("WaistTrim", ring + ring[:1], 0.0024, m["belt"], segs=8, n=96, up=(0, 0, 1))
    for a in (-0.9, -0.35, 0.35, 0.9, math.pi - 0.6, math.pi + 0.6):
        mb.ribbon([b.torso_point(z, a, 0.0195) for z in (0.990, 0.955, 0.920)], 0.0065, m["belt"],
                  normal=(math.sin(a), -math.cos(a), 0), notch=False, name="Loop")


# ====================================================================
def hairdo(b, head, hair, hair2, tip):
    h = b.head_h
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.44, back=0.14)
    gc.bangs(b, head, hair, [
        (-57, 0.22, 0.018, -32), (-42, 0.44, 0.022, -18), (-27, 0.565, 0.021, -8),
        (-12, 0.54, 0.017, 6), (3, 0.45, 0.014, 16), (-4, 0.39, 0.009, 18),
        (16, 0.575, 0.020, 20), (31, 0.55, 0.021, 28), (45, 0.42, 0.021, 30),
        (58, 0.26, 0.019, 38)])
    gc.crown(b, head, hair)
    gc.side_locks(b, head, hair, ends=(1.02, 1.01), thin=hair2)
    gc.back_hair(b, head, [hair, hair2, hair, tip], zend=0.68, drift=-0.14, spread=1.08, seed=11,
                 wave=0.036, puff=0.026)
    S = lambda u, deg, off=0.016: gc.surf(b, head, u, deg, off)
    # 横の髪を後ろで留める房 (ハーフアップ)
    for s in (-1, 1):
        for j, u in enumerate((0.74, 0.68)):
            mb.strand([S(0.93, s * 34, 0.014), S(u + 0.05, s * 62, 0.026), S(u - 0.04, s * 90, 0.026),
                       S(u - 0.10, s * 130, 0.028), S(u - 0.16 - 0.02 * j, s * 172, 0.022)],
                      (0.011 - 0.002 * j) * b.hk, hair2, center=head.center, thick=0.0045,
                      profile=[0.4, 0.9, 1.0, 0.7, 0.02], name="HalfUp")
    # 風になびく房
    for i, (ex, ez, w) in enumerate(((0.37, 0.94, 0.040), (0.34, 0.80, 0.046), (0.28, 0.68, 0.042),
                                     (0.40, 1.08, 0.024))):
        deg = -112 - 8 * i
        pts = [S(0.88, deg, 0.008), S(0.50, deg, 0.018), S(0.18, deg - 10, 0.018),
               b.p(-0.135 - 0.008 * i, 0.095, 1.150), b.p(-0.22 - 0.008 * i, 0.125, 1.01),
               b.p(-(0.22 + ex) / 2, 0.14, (1.01 + ez) / 2), b.p(-ex, 0.12, ez)]
        mb.strand(pts, w * b.hk, tip if i % 3 == 2 else hair2, center=head.center, thick=w * 0.34,
                  n=56, profile=[0.35, 0.8, 1.0, 0.95, 0.8, 0.52, 0.02], wave=0.022, waves=1.6,
                  phase=i * 1.3, depth_wave=0.012, name="Wind")


def petal(pos, nr, rt, up, ang, length, width, fill, rim):
    d = rt * math.cos(ang) + up * math.sin(ang)
    s = d.cross(nr).normalized()
    pts = [pos + d * (length * (0.5 - 0.5 * math.cos(t)))
           + s * (width * math.sin(t) * (0.55 + 0.45 * (0.5 - 0.5 * math.cos(t))))
           for t in (TAU * i / 32 for i in range(32))]
    ob = mb.loft("Petal", [[p + nr * o for p in pts] for o in (0.0, 0.003)], fill)
    ob["line"] = 0
    mb.tube("PetalRim", [p + nr * 0.0035 for p in pts + pts[:1]], 0.0016, rim, segs=8, n=64,
            up=nr)


def ornaments(b, head, m):
    h, hk, c = b.head_h, b.hk, head.center
    gold = mb.toon("Gold", (232, 204, 130), (176, 140, 84), edge=0.2)
    glass = mb.toon("PetalGlass", (170, 176, 232), (122, 126, 190), edge=0.1)
    glass2 = mb.toon("PetalGlass2", (222, 226, 250), (170, 176, 218))
    # 右側: 紺と水色のリボン + 花の髪飾り
    p = gc.surf(b, head, 0.60, -88, 0.042)
    nr = V((-0.80, -0.58, 0.14)).normalized()
    up = V((0, 0, 1))
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    mb.bow(p, 0.066 * hk, m["navy"], normal=nr, up=(0, 0.15, 1), tails=False)
    mb.bow(p - nr * 0.006 - up * 0.012 * hk, 0.056 * hk, m["sky"], normal=nr,
           up=(0, 0.75, 0.75), tails=False)
    for mat, pts, w in (
            (m["navy"], ((-0.01, 0.015, -0.07), (-0.065, 0.045, -0.13), (-0.135, 0.060, -0.165)), 0.012),
            (m["navy"], ((0.00, -0.005, -0.08), (-0.020, 0.010, -0.17), (-0.050, 0.020, -0.25)), 0.012),
            (m["sky"], ((0.00, 0.040, -0.05), (-0.050, 0.090, -0.075), (-0.150, 0.110, -0.070)), 0.009)):
        mb.ribbon([p] + [p + V(q) * hk for q in pts], [w * 0.6, w * 0.9, w, w * 1.1], mat,
                  normal=nr)
    f = p + nr * 0.022 + up * 0.014 * hk + rt * 0.004
    for i in range(6):
        a = math.radians(90 + 60 * i)
        petal(f, nr, rt, up, a, 0.046 * hk, 0.013 * hk, glass if i % 2 == 0 else glass2, gold)
    mb.tube("FlowerCore", [f + nr * 0.002, f + nr * 0.011], 0.0075 * hk, gold, segs=16, n=6,
            round_ends=True)
    # 左側: 水色のリボン型ヘアピン
    q = gc.surf(b, head, 0.815, 42, 0.033)
    n2 = (q - c).normalized()
    u2 = V((0, 0, 1))
    u2 = (u2 - n2 * u2.dot(n2)).normalized()
    r2 = u2.cross(n2).normalized()
    for a, ln in ((60, 0.030), (140, 0.026), (15, 0.018)):
        petal(q, n2, r2, u2, math.radians(a), ln * hk, 0.008 * hk, glass2, gold)
    for d0, d1, mat in (((-0.6, 0.5), (0.9, -0.9), m["sky"]), ((-0.2, 0.7), (0.3, -1.4), m["navy"])):
        a = q + (r2 * d0[0] + u2 * d0[1]) * 0.022 * hk
        e = q + (r2 * d1[0] + u2 * d1[1]) * 0.028 * hk
        mb.tube("Clip", [a, q + n2 * 0.006, e], 0.0052 * hk, mat, rb=0.0022, up=n2, segs=10, n=10)


def build():
    mb.reset(threads=2)
    skin = (255, 233, 225)
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="White", skin=skin)
        img = mb.face_texture("WhiteFace", iris=(246, 62, 112), iris_top=(130, 4, 44), skin=skin,
                              brow=(150, 130, 160), lash=(92, 30, 56), mouth="small",
                              highlight=None, blush=1.0, tareme=0.006)
        spots = []
        for s in (-1, 1):
            spots.append((s * 0.172, 0.322, 0.050, 0.032, (120, 176, 250), 0.85))
            spots.append((s * 0.222, 0.245, 0.095, 0.045, (255, 130, 140), 0.25))
        head = mb.Head(b, gc.paint_face(img, spots))
    h = b.head_h
    hair = mb.toon("Hair", (233, 231, 240), (190, 188, 214), edge=0.06,
                   band=(b.chin_z + 0.862 * h, 0.0034, (255, 255, 255)))
    hair2 = mb.toon("HairLong", (230, 228, 239), (186, 184, 212), edge=0.06)
    tip = mb.toon("HairTip", (242, 228, 238), (208, 184, 210), edge=0.06)
    with mb.group("Hair") as col:
        hairdo(b, head, hair, hair2, tip)
    for ob in col.objects:
        ob["line_color"], ob["line"] = (124, 114, 156), 0.0009
    with mb.group("Acc"):
        ornaments(b, head, materials())
    mb.wear(b, "white")
    gc.clear_skirt(b, col, "white")
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    b, head = build()
    gc.finish(b, head, OUT, "white", (208, 220, 240), -32,
              ("Blouse", "Waist", "Skirt", "Sock"))
