# 参考画像プリセット: 白ブラウス、大きな襟、縞のリボン、こげ茶プリーツと金の線、白い魔女帽子、ななめがけかばん。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _outing_parts as P

NAME = "白魔女のおでかけ"
ORDER = 300
WHITE, DARK, GOLD, LEATHER = (248, 247, 250), (74, 56, 54), (214, 168, 84), (112, 68, 54)
STRIPE = (214, 70, 156)


# {
#   "責務": {"blouse": "ふくらんだ袖とフリル袖口の白ブラウスを作る"},
#   "処理": ["身頃と袖を作る", "袖口にフリルを付ける", "黒いボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def blouse(f):
    body = T.top(f, WHITE, hem_z=1.035, sleeve=0.98, ease=0.014, collar="shirt", drape=0.55, sleeve_loose=0.024,
                 stitch=(200, 198, 214))
    C.sleeve_band(f, None, WHITE, frill=WHITE, width=0.028)
    C.buttons(f, body, 0.0, (1.175, 1.130, 1.085), 0.0052, (44, 32, 36), gap=0.007)
    return body


# {
#   "責務": {"collar_edge": "大きな襟の縁から内側への距離を返す"},
#   "処理": ["前は V に開いて下を丸め、後ろは四角くする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def collar_edge(f, p):
    x, z = abs(p.x), p.z
    front = p.y > f.neck_y
    low = f.z(1.240) + (0.45 * x if front else 0.0)
    gap = 0.45 * max(0.0, z - f.z(1.245)) if front else 1.0
    return min(z - low, 0.108 - x, x - gap if front else 1.0)


# {
#   "責務": {"wide_collar": "茶色の二本線と山形のレース縁が付いた一枚の大きな襟を付ける"},
#   "処理": ["身頃の面を写して襟の形に切り抜き、線を面の色分けにする", "外周にレースを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def wide_collar(f, body):
    T.bridge_chest([body], f.z(1.19), f.z(1.32), f.cy)
    inside = lambda p: collar_edge(f, p)
    white, dark = f.mat(WHITE), f.mat(DARK)
    bands = ((0.0, 0.007, white), (0.007, 0.0105, dark), (0.0105, 0.0135, white), (0.0135, 0.0158, dark),
             (0.0158, 1.0, white))
    tris, lift = P.shell_patch(f, "wide_collar", [body], inside, 0.0014, bands)
    for line in P.contour(tris, lift, inside, 0.0004, extra=0.0002):
        pts = f.V.resample(line, max(8, int(sum((b - a).length for a, b in zip(line, line[1:])) / 0.0016)))
        lace = [p + Vector((0, 0.0005, -0.0012 - 0.0030 * abs(math.sin(i * math.pi / 6)))) for i, p in enumerate(pts)]
        P.strip(f, "wide_lace", pts, lace, dark, part="collar")


# {
#   "責務": {"witch_skirt": "金の二本線とレースがのぞくこげ茶のプリーツを作る"},
#   "処理": ["太もも丈のプリーツと裾レースを作る", "裾に金の線を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def witch_skirt(f):
    rows = T.skirt(f, DARK, length=0.38, waist_z=1.06, flare=0.085, pleats=18, band_color=(58, 42, 42),
                   petticoat=0.014)
    P.skirt_lines(f, len(rows[0]), ((0.016, 0.0045), (0.032, 0.0045)), GOLD, gloss=0.6)
    P.cover_under(f)
    P.tuck_in(f, "top")


# {
#   "責務": {"satchel": "金の縁取りがある革のななめがけかばんを下げる"},
#   "処理": ["かばんを作る", "ふたの縁に金の線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def satchel(f, body):
    T.bag(f, [body], color=LEATHER, side=-1)
    P.flat_strap(f, LEATHER)
    flap = next((o for o in f.coll.objects if o.name.endswith("bag_flap")), None)
    if flap:
        co = [v.co for v in flap.data.vertices][-9:]
        f.tube("bag_gold", [p + Vector((-0.0015, 0, 0.002)) for p in co], 0.0017, f.mat(GOLD, gloss=0.8),
               lambda p: {"J_Bip_C_Hips": 1.0}, part="bag", line=0)


# {
#   "責務": {"witch_hat": "つばの波打つ大きな白い魔女帽子をかぶせる"},
#   "処理": ["頭と髪の大きさを測る", "つば・とんがり・帯・つばのフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def witch_hat(f):
    c, radius = T.head_frame(f)
    up = Vector((0.08, -0.40, 1)).normalized()
    u = Vector((1, 0, 0))
    u = (u - up * u.dot(up)).normalized()
    base = c + up * (radius(up) * 0.62)
    R = max(radius((base + d * 0.1 - c).normalized()) for d in (u, -u, up.cross(u), -up.cross(u))) * 0.82 + 0.008
    frame = (c, radius, base, up, u, up.cross(u), R)
    _brim(f, frame)
    _crown(f, frame)


# {
#   "責務": {"_clear_head": "帽子の点が髪にめり込まないように外へ出す"},
#   "処理": ["頭の中心からの向きで髪の外側を測る", "内側なら押し出す"],
#   "引数": {"frame": "帽子の座標系", "p": "点", "gap": "浮き"},
#   "戻り値": {"point": "点"}
# }
def _clear_head(frame, p, gap=0.006):
    c, radius = frame[0], frame[1]
    d = p - c
    r = radius(d.normalized(), 0.0)
    return p if d.length >= r + gap else c + d.normalized() * (r + gap)


# {
#   "責務": {"_brim": "波打つ広いつばと外周のフリルを作る"},
#   "処理": ["外へ行くほど垂らして波を付ける", "内側寄りにフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "frame": "帽子の座標系"},
#   "戻り値": []
# }
def _brim(f, frame):
    c, radius, base, up, u, v, R = frame
    n = 96
    rows = []
    for j in range(9):
        t = j / 8
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = u * math.cos(a) + v * math.sin(a)
            wave = 0.011 * math.sin(a * 5 + 0.6) * t ** 1.5 + 0.004 * math.sin(a * 11) * t * t
            drop = -0.040 * t * t + 1.3 * wave
            row.append(_clear_head(frame, base + d * (R + 0.140 * t) + up * drop, 0.004))
        rows.append(row)
    m = f.cloth(WHITE, (("grad", 0.7, 0.0, T.shade_of(WHITE), 0.45), ("hline", 0.86, 0.012, (206, 202, 218), 60)),
                size=(512, 256))
    w = lambda p: T.HEADW
    f.grid("hat_brim", rows, m, w, 0.0001, part="hat")
    outs = [(p - base).normalized() for p in rows[-1]]
    f.frill("hat_frill", [p.copy() for p in rows[-2]], [o * 0.9 - up * 0.45 for o in outs], [up] * n, 0.019,
            f.mat((238, 236, 244)), w, pleats=40, part="hat")


# {
#   "責務": {"_crown": "先の折れたとんがりと茶色の帯を作る"},
#   "処理": ["上へ細くしながら後ろへ曲げる", "折れ目のしわを形で付ける", "帯を二本斜めに巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "frame": "帽子の座標系"},
#   "戻り値": []
# }
def _crown(f, frame):
    c, radius, base, up, u, v, R = frame
    n = 48
    H = 0.270

    # {
    #   "責務": {"at": "とんがりの表面の点を返す"},
    #   "処理": ["細くしながら後ろへ曲げる", "折れ目のしわを足して髪の外へ出す"],
    #   "引数": {"t": "根元からの割合", "a": "一周の角度", "over": "帯を浮かせる量"},
    #   "戻り値": {"point": "点"}
    # }
    def at(t, a, over=0.0):
        d = u * math.cos(a) + v * math.sin(a)
        r = R * (1 - t) ** 0.85 + 0.003 + over
        bend = u * (0.075 * T.smooth01((t - 0.45) / 0.55) ** 1.5) - up * (0.050 * T.smooth01((t - 0.7) / 0.3))
        crease = 0.0075 * math.exp(-((t - 0.55) / 0.07) ** 2) * math.sin(a * 3 + t * 22)
        return _clear_head(frame, base + d * (r + crease) + up * (H * t) + bend, 0.004 + over)

    rows = [[at(j / 24, 2 * math.pi * i / n) for i in range(n)] for j in range(25)]
    m = f.cloth(WHITE, (("grad", 0.0, 1.0, T.shade_of(WHITE), 0.25),), size=(512, 512))
    w = lambda p: T.HEADW
    f.grid("hat_crown", rows, m, w, 0.001, part="hat")
    for phase, level in ((0.0, 0.15), (math.pi, 0.19)):
        rows = [[at(level + 0.085 * math.sin(2 * math.pi * i / n + phase) + dt, 2 * math.pi * i / n, 0.0012)
                 for i in range(n)] for dt in (-0.014, 0.014)]
        f.grid("hat_band", rows, f.mat(DARK), w, 0, part="hat")


# {
#   "責務": {"build": "白魔女の服を組み立てる"},
#   "処理": ["ブラウスと大きな襟", "スカート", "縞のリボン", "靴下と靴", "かばん", "帽子"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    body = blouse(f)
    wide_collar(f, body)
    witch_skirt(f)
    f.parts.setdefault("ribbon", {}).update(color=(96, 78, 76), pattern="stripe", color2=STRIPE, scale=1.5, angle=45)
    P.ribbon(f, 1.300, 0.056, (96, 78, 76), tail=0.070)
    satchel(f, body)
    T.socks(f, color=WHITE, top_z=0.22)
    T.shoes(f, color=(104, 64, 52), sole_color=(62, 38, 34), style="strap", accent=GOLD, sole_h=0.026)
    witch_hat(f)
    P.thin_lines(f)
