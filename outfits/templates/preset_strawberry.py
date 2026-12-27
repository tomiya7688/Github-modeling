# 参考画像プリセット: 白いフリル襟の長袖ブラウス、桃色の肩ひも付きハイウエストスカート、黄色の編み上げ、白ニーソ。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F

NAME = "いちごのハイウエストスカート"
ORDER = 320
WHITE, PINK, ROSE, YELLOW = (251, 249, 252), (247, 160, 190), (232, 108, 150), (250, 214, 110)
WHITE_LOOK = ("cotton", WHITE, (214, 200, 224))


# {
#   "責務": {"blouse": "胸元の閉じたフリル襟の長袖ブラウスを作る"},
#   "処理": ["丸襟の身頃とふくらみ袖を作る", "胸元の高い位置に横のフリルを渡す", "手首にフリルと桃色のリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def blouse(f):
    T.top(f, WHITE, hem_z=1.03, sleeve=0.95, ease=0.010, collar="peter", neck=0.038, frill=False, drape=0.8,
          sleeve_loose=0.022, stitch=(204, 196, 220))
    F.drop(f, "top_hem")
    F.yoke_frill(f, "yokefrill", 1.298, 0.028, WHITE_LOOK)
    P.cuff_ruffle(f, 0.030, WHITE_LOOK, flare=0.55)
    for s in (1, -1):
        ring, out = P.sleeve_end(f, s)
        path = [p + d * 0.004 - Vector((s * 0.006, 0, 0)) for p, d in zip(ring, out)]
        f.tube("cuffband", path, 0.0042, f.mat(ROSE), "arm", closed=True, part="cuff_" + ("R" if s > 0 else "L"))
        top = max(path, key=lambda p: p.y + p.z * 0.4)
        P.big_bow(f, "cuffbow", top + Vector((0, 0.008, 0.004)), (0, 1, 0.45), 0.020, P.cloth(f, "satin", ROSE),
                  "arm", tail=0.045, part="other")


# {
#   "責務": {"high_skirt": "ハイウエストの2段スカートと太い腰の切り替えを作る"},
#   "処理": ["太もも中ほどまでの段スカートを張る", "胸の下まで腰帯を立ち上げる", "ハートのボタンを2列に並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "スカートの輪の関数"}
# }
def high_skirt(f):
    bell = P.skirt_bell(f, 1.052, 0.745, 0.235, 0.190, power=0.75)
    F.tiered_skirt(f, bell, PINK, ROSE, WHITE_LOOK, split=0.70, width=0.030)
    F.high_waist(f, "waistband", 1.010, 1.150, PINK, ROSE)
    F.surface_hearts(f, P.objs(f, "sash"), [(s * 0.048, z) for s in (1, -1) for z in (1.128, 1.085)], 0.0095, ROSE)
    return bell


# {
#   "責務": {"suspenders": "腰帯から肩を越えるフリル付きの肩ひもを作る"},
#   "処理": ["左右のひもを身頃に沿わせる", "外側に白いフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def suspenders(f):
    put = P.C.drape(f, P.objs(f, "body", "collar", "sash"))
    for s in (1, -1):
        pts = F.shoulder_path(f, put, s, 0.066, 0.082, 1.142, 0.006)
        rows = F.ribbon_strap(f, "suspender", pts, 0.017, PINK)
        F.strap_frill(f, "suspender_frill_%d" % (s + 1), rows, s, 0.032, WHITE_LOOK)
        P.big_bow(f, "strapbow", put(Vector((s * 0.078, f.neck_y + 0.3, f.z(1.300))), 0.014), (s * 0.4, 1, 0.3), 0.017,
                  P.cloth(f, "satin", PINK), "torso", tail=0.0, part="strap")


# {
#   "責務": {"yellow_lacing": "スカートの前の片側に黄色い編み上げと蝶結びを付ける"},
#   "処理": ["交差するひもをスカートの表面に沿わせる", "下で蝶結びにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def yellow_lacing(f):
    obs = P.objs(f, "skirt", "hem")
    lay = T.layer(f, obs)
    m = f.mat(YELLOW)
    cx, zs = -0.072, (1.035, 1.004, 0.973, 0.942)
    for a, b in zip(zs, zs[1:]):
        for d in (1, -1):
            pts = [lay(Vector((cx + d * 0.020 * (1 - 2 * t / 8), 0.3, f.z(a + (b - a) * t / 8))), 0.0045)
                   for t in range(9)]
            f.tube("yellowlace", pts, 0.0027, m, f.skirt_weights, part="strap", hang=True)
    knot = lay(Vector((cx, 0.3, f.z(0.930))), 0.012)
    P.big_bow(f, "yellowbow", knot, (-0.3, 1, 0.1), 0.034, P.cloth(f, "satin", YELLOW), f.skirt_weights, tail=0.085,
              tree=P.W.surface_tree(obs), part="strap", hang=True)


# {
#   "責務": {"strawberry": "葉の付いた小さないちごの髪飾りを作る"},
#   "処理": ["下すぼまりの実を作る", "つぶを置く", "葉を広げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心", "n": "髪の外向き", "r": "半径"},
#   "戻り値": []
# }
def strawberry(f, c, n, r):
    head = lambda p: T.HEADW
    rows = []
    for j in range(11):
        t = j / 10
        wide = r * math.sin(math.pi * min(0.04 + t * 0.92, 1.0)) ** 0.7 * (0.55 + 0.45 * min(t * 1.6, 1.0))
        rows.append([c + Vector((math.cos(a) * wide, math.sin(a) * wide, r * (2.1 * t - 1.0)))
                     for a in (2 * math.pi * i / 20 for i in range(20))])
    f.grid("berry", rows, f.mat((244, 118, 152), gloss=0.7), head, 0.0007, part="hat")
    for i in range(12):
        a = i * 2.4
        d = Vector((math.cos(a), math.sin(a), 0.25 - 0.5 * (i % 3) / 2)).normalized()
        if d.dot(n) > 0.15:
            f.button("seed", c + Vector((d.x * r * 0.93, d.y * r * 0.93, d.z * r * 0.6)), d, r * 0.09,
                     f.mat((255, 226, 176)), head, part="hat")
    top = c + Vector((0, 0, r * 1.05))
    for i in range(5):
        a = 2 * math.pi * i / 5
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0)) * r * 0.26
        f.grid("leaf", [[top - side * 0.4, top + side * 0.4], [top + d * r * 0.6 - side, top + d * r * 0.6 + side],
                        [top + d * r * 1.05 - Vector((0, 0, r * 0.2))] * 2], f.mat((122, 176, 96)), head, 0.0005,
               loop=False, part="hat")


# {
#   "責務": {"hair_pins": "ハートに矢の髪留め、青い星、いちごの髪飾りを付ける"},
#   "処理": ["左右の結び髪にいちごを付ける", "前髪にハートと矢を付ける", "反対側に星を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hair_pins(f):
    head = lambda p: T.HEADW
    for s in (1, -1):
        p, n = F.hair_spot(f, (s * 0.92, 0.05, 0.38), 0.010)
        strawberry(f, p, n, 0.026)
    p, n = F.hair_spot(f, (-0.34, 0.82, 0.46), 0.005)
    F.heart(f, "pinheart", p, n, 0.021, (246, 134, 170), head, part="hat")
    right, up, front = P.bow_axes(n)
    shaft = [p + right * (0.030 * k) - up * (0.022 * k) + front * 0.012 for k in (-1.0, -0.3, 0.4, 1.1)]
    f.tube("pinarrow", shaft, 0.0016, f.mat((250, 250, 255), gloss=0.8), head, part="hat")
    q, m = F.hair_spot(f, (0.62, 0.66, 0.42), 0.006)
    r2, u2, f2 = P.bow_axes(m)
    ring = [q + (r2 * math.sin(a) + u2 * math.cos(a)) * (0.017 if i % 2 == 0 else 0.008)
            for i, a in enumerate(2 * math.pi * k / 12 for k in range(12))]
    f.grid("pinstar", [ring, [q + f2 * 0.006] * 12], f.mat((150, 196, 250), gloss=0.8), head, 0.0006, part="hat")


# {
#   "責務": {"legwear": "白いニーソと桃色のストラップ靴を作る"},
#   "処理": ["靴下", "はき口のリボン", "靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    T.socks(f, WHITE, top_z=0.69, band=(232, 226, 240))
    P.weld_socks(f)
    T.shoes(f, color=ROSE, sole_color=(176, 82, 118), style="strap", accent=PINK, gloss=0.6)
    for s, side in ((1, "R"), (-1, "L")):
        ring, c = P.leg_ring(f, s, f.z(0.682), 0.004)
        p = max(ring, key=lambda q: q.y)
        P.big_bow(f, "sockbow", p + Vector((0, 0.003, 0)), (0, 1, 0), 0.015, P.cloth(f, "satin", PINK), side,
                  tail=0.0, part="socks_" + side)


# {
#   "責務": {"build": "いちごのハイウエストスカートの服を組み立てる"},
#   "処理": ["ブラウス", "スカート", "肩ひも", "胸のリボンと首のひも", "編み上げ", "脚まわり", "髪飾りと耳", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    blouse(f)
    high_skirt(f)
    suspenders(f)
    F.neck_bow(f, "chestbow", 0.0, 1.245, 0.036, ROSE, tail=0.075)
    yellow_lacing(f)
    legwear(f)
    hair_pins(f)
    F.cat_ears(f, (240, 206, 164), PINK)
    P.finish(f)
