# 衣装の型: どの素体でも着られるメイド服。outfits.py が読み込んで build(f) を呼ぶ。
"""メイド服。どの素体でも骨と体の寸法から作る。"""
import math
import bpy
import outfit_templates as T
from mathutils import Vector
NAME = "メイド服"
ORDER = 0                                        # 一覧に並べる順
MAID_WHITE, MAID_BLUE, MAID_PINK, MAID_HOT = (250, 248, 253), (158, 217, 242), (250, 150, 190), (240, 112, 154)


# {
#   "責務": {"_headdress": "メイドの頭飾りを作る"},
#   "処理": ["髪の外に沿う弧を作る", "フリルと帯を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def _headdress(f):
    c, radius = T.head_frame(f)
    pts = []
    for i in range(33):
        th = math.radians(-70 + 140 * i / 32)
        d = Vector((math.sin(th), 0.25, math.cos(th))).normalized()
        pts.append(c + d * (radius(d) + 0.006))
    for _ in range(5):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    dirs = [(p - c).normalized() for p in pts]
    w = lambda p: T.HEADW
    f.frill("headdress", pts, [d + Vector((0, -0.12, 0.1)) for d in dirs], [Vector((0, 1, 0))] * len(pts), 0.040, None, w,
            closed=False, pleats=17, part="trim", lace=MAID_WHITE)
    f.tube("headband", [p + Vector((0, 0.009, 0)) for p in pts], 0.006, f.mat(MAID_BLUE), w, part="other")


# {
#   "責務": {"_maid_corset": "コルセットと編み上げを作る"},
#   "処理": ["胴の断面の外に帯を作る", "縁と編み上げを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "blue": "青の色や材質", "white": "白の色や材質"},
#   "戻り値": {"corset": "コルセットのオブジェクト"}
# }
def _maid_corset(f, blue, white):
    rows = []                                          # コルセットと肩ひも
    for z, g in ((1.050, 0.020), (1.056, 0.025), (1.11, 0.014), (1.17, 0.013), (1.178, 0.009)):
        zz = f.z(z)
        sec = f.section([f.torso], zz, f.cy)
        rows.append([f.around(zz, f.cy, 2 * math.pi * i / T.N, sec[i] + g + 0.004) for i in range(T.N)])
    corset = f.grid("corset", rows, f.cloth(blue, (("vline", 0.07, 0.003, white, True), ("vline", 0.93, 0.003, white, True),
                                                   ("hline", 0.09, 0.015, white, 120), ("hline", 0.91, 0.015, white, 120)),
                                            size=(1024, 256)), "torso", 0.0008, part="sash")
    for row in (rows[0], rows[-1]):
        f.tube("corset_edge", row, 0.0024, f.mat(white), "torso", closed=True, part="sash")
    T.lacing(f, corset, f.z(1.085), f.z(1.160), 0.022, MAID_HOT, rows=3)
    return corset


# {
#   "責務": {"_maid_straps": "フリル付きの肩ひもを作る"},
#   "処理": ["胸の面に沿う帯を作る", "外側にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト", "blue": "青の色や材質", "white": "白の色や材質"},
#   "戻り値": []
# }
def _maid_straps(f, top, blue, white):
    lay = T.layer(f, [top])
    for s in (1, -1):
        path = [Vector((s * (0.052 + 0.022 * t / 12), 0.3, f.z(1.17) + (f.z(1.355) - f.z(1.17)) * t / 12)) for t in range(13)]
        strap = [[lay(p + Vector((dx, 0, 0)), 0.006) for dx in (-0.010, 0, 0.010)] for p in path]
        f.grid("strap", strap, f.mat(blue), "torso", 0.0007, loop=False, part="strap")
        f.frill("strap_frill", [r[0 if s < 0 else 2] for r in strap], [Vector((s, 0.2, 0))] * len(strap),
                [Vector((0, 1, 0))] * len(strap), 0.022, None, "torso", closed=False, part="strap", lace=white)


# {
#   "責務": {"_maid_apron_cloth": "エプロンの前掛けとフリルを作る"},
#   "処理": ["スカートの外に面を作る", "周りにフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "white": "白の色や材質", "w": "幅、または重みを返す関数"},
#   "戻り値": {"grid": "点の格子"}
# }
def _maid_apron_cloth(f, white, w):
    front = T.layer(f, [o for o in f.coll.objects if o.get("part") in ("skirt", "hem")])
    ztop, zbot = f.z(1.050), f.z(0.82)
    grid = []
    for j in range(15):
        t = j / 14
        half = (0.078 + 0.055 * math.sin(min(t * 1.3, 1) * math.pi / 2)) * \
               (math.sqrt(max(0.05, 1 - ((t - 0.55) / 0.5) ** 2)) if t > 0.55 else 1.0)
        zz = ztop + (zbot - ztop) * t
        row = []
        for i in range(17):
            x = (i / 8 - 1) * half
            p = front(Vector((x, 0.35, zz)), 0.014)
            row.append(Vector((x, p.y + 0.004 * t, zz)))
        grid.append(row)
    am = f.cloth(white, (("fold", 0.25, 0.0, 1.0, 0.03, 0.04, 0.7), ("fold", 0.75, 0.0, 1.0, 0.03, -0.04, 0.7),
                         ("fold", 0.5, 0.2, 1.0, 0.02, 0.0, 0.5), ("hline", 0.93, 0.005, (214, 190, 232), 60)))
    f.grid("apron", grid, am, w, 0.0008, loop=False, part="apron", hang=True)
    border = [r[0] for r in grid] + grid[-1][1:] + [r[-1] for r in grid[::-1][1:]]
    outs = [Vector((p.x, 0, p.z - f.z(0.98))).normalized() for p in border]
    f.frill("apron_frill", [p + Vector((0, 0.002, 0)) for p in border], outs, [Vector((0, 1, 0))] * len(border), 0.040,
            None, w, closed=False, part="apron", hang=True, lace=white)
    return grid


# {
#   "責務": {"_maid_apron_heart": "エプロンのハートを付ける"},
#   "処理": ["ハートを作る", "衣装に移してウェイトを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "grid": "点の格子", "w": "幅、または重みを返す関数"},
#   "戻り値": []
# }
def _maid_apron_heart(f, grid, w):
    before = set(bpy.data.objects)
    f.V.heart("apron_heart", Vector((0.060, grid[5][12].y + 0.010, grid[5][12].z)), Vector((0.2, 1, 0.05)), 0.030,
              f.mat(MAID_HOT, gloss=0.8))
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = "apron"
        f.bind(o, w, hang=True)
        o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"_maid_ribbons": "胸と背中のリボンを付ける"},
#   "処理": ["服の表面に位置を取ってリボンを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト", "pink": "ピンクの色や材質", "corset": "コルセットのオブジェクト", "white": "白の色や材質"},
#   "戻り値": []
# }
def _maid_ribbons(f, top, pink, corset, white):
    p = f.surface(top, 0.0, f.z(1.345), gap=0.016)
    if p:
        T.bow(f, "neck_bow", p, 0.070, pink, tail=1.1, knot=MAID_HOT)
    back = f.surface(corset, 0.0, f.z(1.065), front=False, gap=0.026)
    if back:
        T.bow(f, "back_bow", back, 0.13, white, normal=(0, -1, 0), tail=1.3)


# {
#   "責務": {"_maid_cuff": "片手首のカフスを作る"},
#   "処理": ["腕の外に輪を作る", "両端にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "side": "左右などの側の指定", "blue": "青の色や材質", "white": "白の色や材質"},
#   "戻り値": []
# }
def _maid_cuff(f, s, side, blue, white):
    x0, x1 = f.x(0.475), f.x(0.515)
    rows = []
    for x, g in ((x0, 0.004), ((x0 + x1) / 2, 0.006), (x1, 0.004)):
        axis = Vector((s * x, f.arm_y + 0.014, f.z(1.378) - 0.009))
        rows.append([axis + d * ((f._ray(f.arms[s], axis, d, 0.07) or 0.027) + g)
                     for d in (Vector((0, math.cos(a), math.sin(a))) for a in (2 * math.pi * i / 40 for i in range(40)))])
    f.grid("cuff_" + side, rows, f.mat(blue), "arm", part="cuff_" + side)
    for row, sgn in ((rows[0], -1), (rows[-1], 1)):
        c = sum(row, Vector()) / len(row)
        radial = [(p - c).normalized() for p in row]
        f.frill("cuff_frill_" + side, row, [d * 0.8 + Vector((s * sgn * 0.75, 0, 0)) for d in radial], radial, 0.018,
                None, "arm", pleats=13, part="cuff_" + side, lace=white)


# {
#   "責務": {"build": "どの素体でも着られるメイド服を作る"},
#   "処理": ["上着とスカートを作る", "コルセット・エプロン・飾りを付ける", "靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    """素体専用の服が使えない体向けのメイド服。骨と体の寸法だけから作る。"""
    white, blue, pink = MAID_WHITE, MAID_BLUE, MAID_PINK
    top = T.top(f, white, hem_z=1.02, sleeve=0.36, ease=0.009, collar="peter", frill=True, drape=0.8, puff=0.022,
                stitch=(196, 190, 226))
    T.skirt(f, pink, length=0.40, flare=0.155, ease=0.020, tier=True, petticoat=0.055, hem_line=white, frill_color=white)
    corset = _maid_corset(f, blue, white)
    _maid_straps(f, top, blue, white)
    w = lambda p: f.skirt_weights(p)                   # エプロン
    grid = _maid_apron_cloth(f, white, w)
    _maid_apron_heart(f, grid, w)
    _maid_ribbons(f, top, pink, corset, white)
    for s, side in ((1, "R"), (-1, "L")):              # 手首のカフス
        _maid_cuff(f, s, side, blue, white)
    _headdress(f)
    T.socks(f, (255, 251, 253), top_z=0.712, band=(198, 180, 224))
    T.sock_trim(f, lace=white, top_z=0.712)
    T.shoes(f, color=(250, 170, 200), sole_color=(232, 140, 176), style="strap", accent=(255, 251, 253), sole_h=0.030,
            gloss=0.6)
