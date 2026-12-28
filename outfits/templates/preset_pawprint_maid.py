# 参考画像プリセット: 黒と白の猫メイド。付け襟と黒いタイ、別袖、肩ひも、黒い太ベルト、肉球のエプロン、黒の段スカート。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _presetA_parts as A
import _five_parts as F

NAME = "肉球の黒白猫メイド"
ORDER = 325
WHITE, BLACK, EDGE, BLUE, PAW = (251, 250, 253), (68, 60, 74), (106, 96, 116), (128, 158, 232), (156, 168, 238)
WHITE_LOOK = ("cotton", WHITE, (208, 204, 228))
BLACK_LOOK = ("cotton", BLACK, EDGE)


# {
#   "責務": {"bodice": "胸元を谷間が出ない高さで閉じた白い身頃と縁のフリルを作る (部品 body)"},
#   "処理": ["袖なしの閉じた身頃を作る", "胸元の縁にフリルを立てる", "縁の左右に黒いリボンを飾りとして置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bodice(f):
    edge = F.camisole_bodice(f, WHITE, "bodice", hem_z=1.030)
    F.neckline_frill(f, "bodicefrill", edge, WHITE_LOOK, width=0.022)
    F.ribbon_decor(f, 0.070, 1.306, 0.022, BLACK, side="both", tail=0.9)


# {
#   "責務": {"detached_sleeves": "身頃から分かれた黒い別袖を左右に作る (部品 sleeve_R / sleeve_L)"},
#   "処理": ["袖だけを残す", "二の腕より肩側を切り落とす", "上下の口にフリルを付ける", "編み上げの紐を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def detached_sleeves(f):
    before = set(f.coll.objects)
    T.top(f, BLACK, hem_z=1.200, sleeve=1.0, ease=0.012, collar="none", sleeve_loose=0.022, name="det",
          placket=False, cuff_color=BLACK)
    for o in [o for o in f.coll.objects if o not in before and not str(o.get("part")).startswith("sleeve")]:
        F.remove(o)
    for s, side in ((1, "R"), (-1, "L")):
        sleeve = next(o for o in P.objs(f, "sleeve_" + side) if o.name.startswith(f.prefix + "_det"))
        F.cut_sleeve(sleeve, s, f.x(0.215))
        sleeve_top(f, s, side)
        sleeve_lacing(f, sleeve, s, side)
    P.cuff_ruffle(f, 0.026, BLACK_LOOK, flare=0.6, name="detcuff")


# {
#   "責務": {"sleeve_top": "別袖の上の口に黒い帯と白いフリルを巻く"},
#   "処理": ["腕の輪を測る", "帯と両側へ開くフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "side": "R か L"},
#   "戻り値": []
# }
def sleeve_top(f, s, side):
    near, radial = A.arm_ring(f, s, f.x(0.212), 0.0052)
    far = A.arm_ring(f, s, f.x(0.236), 0.0090)[0]
    f.grid("detband_" + side, [near, far], f.mat(BLACK), "arm", 0.0006, part="sleeve_" + side)
    P.W.ruffle(f, "detfrill_" + side, near, [d * 0.45 + Vector((-s, 0, 0)) for d in radial], radial, 0.018, 11,
               WHITE_LOOK, "arm", depth=0.15, closed=True, part="sleeve_" + side, lobe=0.08)


# {
#   "責務": {"sleeve_lacing": "別袖の前側に白い交差の紐を通す"},
#   "処理": ["袖の表面に斜めの紐を2本ずつ置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "sleeve": "袖", "s": "左右の向き", "side": "R か L"},
#   "戻り値": []
# }
def sleeve_lacing(f, sleeve, s, side):
    zc = f.z(1.368)
    for cx in (f.x(0.365), f.x(0.425)):
        for d in (1, -1):
            pts = [f.surface(sleeve, s * (cx + 0.014 * (t / 4 - 1)), zc + d * 0.010 * (t / 4 - 1), gap=0.0022)
                   for t in range(9)]
            F.ribbon_strap(f, "detlace_" + side, P.W.smooth_points([p for p in pts if p], 3), 0.0075, WHITE,
                           part="sleeve_" + side)


# {
#   "責務": {"collar_point": "付け襟の尖った襟先を片側作る"},
#   "処理": ["首の付け根から胸へ下がる三角の面を肌から浮かせて作る", "黒い線を2本通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き"},
#   "戻り値": []
# }
def collar_point(f, s):
    put = P.C.drape(f, P.objs(f, "body"))
    on = lambda x, z, g: skin_front(f, put, s * x, z, g)
    rows = []
    for j in range(9):
        t = j / 8
        a = (0.004 + 0.012 * t, 1.402 - 0.052 * t)
        b = (0.040 + 0.020 * t, 1.412 - 0.040 * t)
        rows.append([on(a[0] + (b[0] - a[0]) * i / 8, a[1] + (b[1] - a[1]) * i / 8, 0.0052) for i in range(9)])
    f.grid("detcollar", rows, f.mat(WHITE), "torso", 0.0006, loop=False, part="collar")
    for k in (6, 7):
        line = [r[k] + Vector((0, 0.0009, 0)) for r in rows]
        P.trim(f, "detcollar_line", line, 0.0012, BLACK, "torso", part="collar")


# {
#   "責務": {"skin_front": "胴の肌か服の前面の点を返す"},
#   "処理": ["前から光線を当てる", "服より内側なら服の外にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "put": "服の上へ載せる関数", "x": "左右位置", "z": "基準の高さ", "gap": "浮き"},
#   "戻り値": {"p": "点"}
# }
def skin_front(f, put, x, z, gap):
    hit = f.torso.ray_cast(Vector((x, 0.7, f.z(z))), Vector((0, -1, 0)))[0]
    if hit is None:
        return put(Vector((x, f.neck_y + 0.3, f.z(z))), gap)
    return hit + Vector((0, gap, 0))


# {
#   "責務": {"collar_and_tie": "首の帯、尖った付け襟、黒いひだのタイを作る (部品 collar)"},
#   "処理": ["首の帯", "左右の襟先", "下へ広がるタイ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def collar_and_tie(f):
    low = A.neck_ring(f, 1.404, 0.0042)[0]
    high = A.neck_ring(f, 1.424, 0.0042)[0]
    f.grid("neckband", [low, high], f.mat(WHITE), "torso", 0.0006, part="collar")
    put = P.C.drape(f, P.objs(f, "body", "trim"))
    rows = []
    for j in range(13):
        t = j / 12
        half, z = 0.010 + 0.030 * t, 1.398 - 0.052 * t   # 胸当てに掛からない短めの丈 (依頼者指定)
        rows.append([skin_front(f, put, half * (i / 8 - 1), z, 0.0036 + 0.0030 * t * (1 + math.sin(i * 1.6)))
                     for i in range(17)])
    f.grid("tie", rows, P.cloth(f, "satin", BLACK), "torso", 0.0007, loop=False, part="collar")
    for s in (1, -1):
        collar_point(f, s)


# {
#   "責務": {"straps": "黒い肩ひもと肩の白いフリルを背中の帯までつなぐ (部品 strap / trim)"},
#   "処理": ["黒いひもにフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def straps(f):
    F.shoulder_straps(f, BLACK, width=0.012, look=WHITE_LOOK, frill=0.040, z0=1.300)


# {
#   "責務": {"skirt": "黒の段スカートと白い裾フリルを作り、両脇に青い細リボンを置く"},
#   "処理": ["内側の白いフリル", "黒の2段と裾フリル", "脇の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    bell = P.skirt_bell(f, 1.050, 0.752, 0.238, 0.195, power=0.72)
    ring, outs = bell(0.93)
    P.ring_frill(f, "underfrill", ring, outs, 0.036, WHITE_LOOK, 34, spread=0.45)
    F.tiered_skirt(f, bell, BLACK, EDGE, WHITE_LOOK, split=0.66, width=0.028)
    F.ribbon_decor(f, 0.165, 0.872, 0.024, BLUE, side="both", tail=1.8)


# {
#   "責務": {"belt_apron": "黒い太ベルトと肉球のエプロン、背中の結びを作る"},
#   "処理": ["ベルトとボタンの飾り", "前のエプロン", "青いリボンと肉球の飾り", "背中の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def belt_apron(f):
    F.high_waist(f, "belt", 1.030, 1.105, BLACK, EDGE)
    for z in (1.085, 1.052):
        f.decor.append({"type": "button", "side": "both", "x": 0.020, "z": z, "size": 0.0055, "color": (214, 206, 228)})
    F.front_apron(f, "apron_front", 1.038, 0.842, (50, 50), WHITE_LOOK, width=0.030)
    # 配置は参考どおり (x が正の側は、正面から見て左)
    F.ribbon_decor(f, 0.062, 0.990, 0.036, BLUE, tail=1.6)
    for x, z, r, angle in ((0.018, 0.886, 0.040, 0.0), (0.072, 0.911, 0.023, 20.0), (0.040, 0.936, 0.013, 0.0),
                           (-0.040, 0.885, 0.013, -10.0)):
        f.decor.append({"type": "paw", "x": x, "z": z, "size": r, "angle": angle, "color": PAW})
    F.back_tie(f, "apron_backbow", 1.066, 0.068, 0.19, WHITE)


# {
#   "責務": {"head": "黒いひもと青いリボンのヘッドドレス、肉球の髪留め、猫耳を付ける"},
#   "処理": ["ヘッドドレス", "頂点の青いリボン", "前髪の肉球", "耳が無ければ猫耳"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def head(f):
    P.headdress(f, WHITE_LOOK, WHITE, BLACK)
    top, out = P.head_arc(f, gap=0.020)
    w = lambda p: T.HEADW
    P.big_bow(f, "hd_topbow", top[24] + out[24] * 0.014 + Vector((0, 0.012, 0)), (0, 1, 0.35), 0.042,
              P.cloth(f, "satin", BLUE), w, part="other")
    p, n = F.hair_spot(f, (-0.40, 0.80, 0.42), 0.006)
    hair_paw(f, p, n, 0.017)
    F.cat_ears(f, BLACK, (190, 150, 170))


# {
#   "責務": {"hair_paw": "白い台に青い肉球の髪留めを作る"},
#   "処理": ["台の丸と指の丸を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "位置", "n": "外向き", "r": "半径"},
#   "戻り値": []
# }
def hair_paw(f, p, n, r):
    right, up, front = P.bow_axes(n)
    head = lambda q: T.HEADW
    pads = ((0.0, -0.25, 0.62), (-0.68, 0.34, 0.27), (-0.24, 0.72, 0.28), (0.24, 0.72, 0.28), (0.68, 0.34, 0.27))
    for x, y, k in pads:
        c = p + right * (x * r) + up * (y * r)
        f.button("hairpaw_base", c, front, r * k * 1.3, f.mat(WHITE), head, part="hat")
        f.button("hairpaw", c + front * 0.0036, front, r * k * 0.85, f.mat(PAW), head, part="hat")


# {
#   "責務": {"legs": "白ニーソと黒い靴、付け外しできる太ももの帯を作る"},
#   "処理": ["靴下と靴", "フリル付きの帯を飾りとして置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legs(f):
    T.socks(f, WHITE, top_z=0.62, band=(234, 230, 244))
    P.weld_socks(f)
    T.shoes(f, color=BLACK, sole_color=(44, 38, 50), style="strap", accent=EDGE, gloss=0.6, sole_h=0.028)
    F.legband_decor(f, BLACK, frill=True, z=0.695, size=0.012, side="left")


# {
#   "責務": {"build": "肉球の黒白猫メイドを組み立てる"},
#   "処理": ["身頃", "別袖", "付け襟とタイ", "肩ひも", "スカート", "ベルトとエプロン", "頭", "脚", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    bodice(f)
    detached_sleeves(f)
    collar_and_tie(f)
    straps(f)
    skirt(f)
    belt_apron(f)
    head(f)
    legs(f)
    P.finish(f)
