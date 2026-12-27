# 好きな点に置く飾り: リボン、肉球・ハート・星などのスタンプ、画像、ボタン、ポケット、フリル、レース、紐、ポンポン、花、宝石、胸元の垂れ布。
import math

import bpy

import _cute_parts as C
import _preset_parts as PP
from _oe_common import *


# {
#   "責務": {"ribbon": "立体の蝶結びリボンを置く"},
#   "処理": ["左右の輪と垂れを作る", "結び目を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def ribbon(c):
    f, size = c.f, c.p["size"] / 100
    m = f.mat(c.color)
    put = lambda x, y, z: c.place.put(x, y, z + 0.001)
    for s in (1, -1):
        PP.bow_loop(f, "bow_loop%d" % s, put, s, size, m, "torso", "other", False)
        if c.p["tail"] > 0:
            ribbon_tail(c, s, size, size * c.p["tail"])
    PP.bow_knot(f, "bow", put, size, m, "torso", "other", False)


# {
#   "責務": {"ribbon_tail": "リボンの垂れを片側作る"},
#   "処理": ["下へ開きながら広がる帯を作る"],
#   "引数": {"c": "部品の情報", "s": "左右", "size": "輪の大きさ", "length": "垂れの長さ"},
#   "戻り値": []
# }
def ribbon_tail(c, s, size, length):
    rows = []
    for j in range(17):
        t = j / 16
        half = size * (0.09 + 0.13 * t)
        cx = s * (size * 0.08 + size * 0.45 * t)
        rows.append([(cx + half * v, -length * t + 0.14 * length * abs(v) * t ** 8, 0.001) for v in (-1, -0.5, 0, 0.5, 1)])
    sheet(c, "bow_tail%d" % s, c.place.rows(rows), c.color)


# {
#   "責務": {"paw": "肉球のスタンプを押す"},
#   "処理": ["大きい肉球と指4つを面に貼る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def paw(c):
    r = c.p["size"] / 200
    flat(c, "stamp_paw", ellipse(0, -0.28 * r, 0.62 * r, 0.50 * r), c.color, centre=(0, -0.28 * r), line=0)
    for i, (x, y) in enumerate(((-0.74, 0.20), (-0.27, 0.60), (0.27, 0.60), (0.74, 0.20))):
        flat(c, "stamp_toe%d" % i, ellipse(x * r, y * r, 0.20 * r, 0.25 * r), c.color, centre=(x * r, y * r), line=0)


# {
#   "責務": {"shape_stamp": "輪郭の形を1つ面に貼る (ハート・星のスタンプと立体の飾り)"},
#   "処理": ["輪郭を作って貼る"],
#   "引数": {"c": "部品の情報", "outline": "半径を受けて輪郭を返す関数", "dome": "盛り上がり (半径の割合)"},
#   "戻り値": []
# }
def shape_stamp(c, outline, dome):
    r = c.p["size"] / 200
    flat(c, "shape", outline(r), c.color, dome=r * dome, line=0.0005 if dome else 0, gloss=0.6 if dome else 0.0)


# {
#   "責務": {"image_stamp": "好きな画像を面に沿って貼る"},
#   "処理": ["画像を読んで blend に取り込む (透過は抜く)", "格子を面に沿わせて画像を貼る"],
#   "引数": {"c": "部品の情報 (item の image にファイル)"},
#   "戻り値": [],
#   "エラー": {"ValueError": "画像が指定されていない"}
# }
def image_stamp(c):
    if not c.item.get("image"):
        raise ValueError("画像ファイルを指定してください")
    img = bpy.data.images.load(bpy.path.abspath(c.item["image"]), check_existing=True)
    img.pack()
    w = c.p["size"] / 100
    h = w * img.size[1] / max(img.size[0], 1)
    rows = [[((i / 14 - 0.5) * w, (j / 14 - 0.5) * h, 0.0008) for i in range(15)] for j in range(15)]
    m = c.f.V.toon("%s_%s" % (c.f.prefix, img.name), img)
    c.f.grid("stamp_image", c.place.rows(rows), m, "torso", 0, loop=False)


# {
#   "責務": {"button": "丸ボタンを縦に並べる"},
#   "処理": ["間隔をあけて盛り上げた丸を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def button(c):
    r = c.p["size"] / 200
    for k in range(int(round(c.p["count"]))):
        y = -k * c.p["gap"] / 100
        flat(c, "button%d" % k, ellipse(0, y, r, r, 16), c.color, lift=0.0028, dome=r * 0.4, centre=(0, y), gloss=0.6)


# {
#   "責務": {"pocket": "下の角が丸いポケットを貼る"},
#   "処理": ["袋の面を面に沿わせる", "口の縁を通す"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def pocket(c):
    w, h = c.p["size"] / 100, c.p["size"] / 100 * 1.05
    rows = []
    for j in range(11):
        t = j / 10
        half = w / 2 * (1 - 0.35 * max(0, t - 0.6) ** 2 * 2.5)
        rows.append([(half * (i / 5 - 1), h / 2 - h * t, 0.001) for i in range(11)])
    sheet(c, "pocket", c.place.rows(rows), c.color)
    tube_uv(c, "pocket_edge", [(-w / 2, h / 2, 0.006), (w / 2, h / 2, 0.006)], 0.0024, c.color2)


# {
#   "責務": {"pom": "ポンポンを置く"},
#   "処理": ["型の玉の部品を使う"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def pom(c):
    r = c.p["size"] / 200
    C.pom(c.f, "pom", c.place.put(0, 0, r * 0.8), r, c.color)


# {
#   "責務": {"gem": "金の台座の宝石ブローチを置く"},
#   "処理": ["型の宝石の部品を使う"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def gem(c):
    r = c.p["size"] / 200
    PP.gem(c.f, "gem", c.place.put(0, 0, r * 0.4), r, c.color, normal=c.place.n)


# {
#   "責務": {"flower": "5枚の花びらの花飾りを置く"},
#   "処理": ["花びらを並べて中心を置く"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def flower(c):
    r = c.p["size"] / 200
    for k in range(5):
        a = 2 * math.pi * k / 5
        x, y = r * 0.55 * math.sin(a), r * 0.55 * math.cos(a)
        flat(c, "petal%d" % k, ellipse(x, y, r * 0.46, r * 0.46, 20), c.color, lift=0.0025 + k * 0.0002,
             dome=r * 0.12, centre=(x, y))
    flat(c, "flower_eye", ellipse(0, 0, r * 0.27, r * 0.27, 16), c.color2, lift=0.006, dome=r * 0.18)


# {
#   "責務": {"strip": "まっすぐなフリルかレースの帯を置く"},
#   "処理": ["横一線の付け根を面に沿わせる", "下へ垂れるフリルを作る"],
#   "引数": {"c": "部品の情報", "lace": "レースにするか"},
#   "戻り値": []
# }
def strip(c, lace):
    L, w = c.p["length"] / 100, c.p["width"] / 100
    path = [c.place.put(L * (i / 20 - 0.5), 0, 0.001) for i in range(21)]
    down = [-c.place.v + c.place.n * 0.3] * len(path)
    c.f.frill("strip", path, down, [c.place.n] * len(path), w, c.f.mat(c.color), "torso", closed=False,
              pleats=max(3, int(c.p["length"] * c.p["pleats"] / 10)), lace=c.color if lace else None)
    c.f.tube("strip_edge", path, 0.0006, c.f.mat(c.color), "torso", line=0.0003)


# {
#   "責務": {"lacing": "交差する編み上げひもを置く"},
#   "処理": ["段ごとに斜めの紐を2本渡す", "下で蝶結びにする"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def lacing(c):
    w, h, n = c.p["width"] / 200, c.p["length"] / 100, int(round(c.p["rows"]))
    for k in range(n):
        top, low = h / 2 - h * k / n, h / 2 - h * (k + 1) / n
        for s in (1, -1):
            tube_uv(c, "lacing%d_%d" % (k, s), [(-s * w, top, 0.005), (s * w, low, 0.005)], 0.0022, c.color)
    if c.p["knot"] >= 0.5:
        for s in (1, -1):
            tube_uv(c, "lacing_loop%d" % s, [(0, -h / 2, 0.007), (s * w * 1.3, -h / 2 + 0.008, 0.009),
                                             (s * w * 1.2, -h / 2 - 0.012, 0.009), (0, -h / 2, 0.007),
                                             (s * w * 0.7, -h / 2 - 0.045, 0.006)], 0.0018, c.color)


# {
#   "責務": {"clip": "交差した2本のヘアピンを置く"},
#   "処理": ["斜めの棒を2本作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def clip(c):
    r = c.p["size"] / 200
    for s in (1, -1):
        tube_uv(c, "clip%d" % s, [(-r, -s * r * 0.35, 0.004), (r, s * r * 0.35, 0.004)], 0.0028, c.color)


# {
#   "責務": {"jabot": "胸元に垂らすひだの布を置く"},
#   "処理": ["下ほど広がる波打つ面を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def jabot(c):
    w, h = c.p["width"] / 100, c.p["length"] / 100
    rows = []
    for j in range(13):
        t = j / 12
        half = w / 2 * (0.25 + 0.75 * t)
        rows.append([(half * (i / 12 - 1), -h * t + 0.006 * abs(math.sin(i * math.pi / 4)) * t ** 4,
                      0.006 + 0.005 * math.sin(i * math.pi / 3) * t) for i in range(25)])
    sheet(c, "jabot", c.place.rows(rows), c.color)


# {
#   "責務": {"cord": "始点と終点を結ぶ紐を渡す"},
#   "処理": ["2点の間を面の外に沿わせ、たるみを足す", "両端に結び目か蝶結びを付ける"],
#   "引数": {"c": "部品の情報 (c.end に終点と法線)"},
#   "戻り値": []
# }
def cord(c):
    a, n0 = c.place.origin, c.place.n
    b, n1 = c.end
    m, r = c.f.mat(c.color), c.p["thick"] / 1000
    pts = []
    for i in range(41):
        t = i / 40
        n = n0.lerp(n1, t).normalized()
        q = a.lerp(b, t)
        hit = c.place.surf.outer(q, n, 0.08)
        p = (hit if hit is not None else q) + n * (r + 0.0006)
        p.z -= c.p["sag"] / 100 * math.sin(math.pi * t)
        pts.append(p)
    c.f.tube("cord", pts, r, m, "torso", part="other")
    for name, p, n in (("start", pts[0], n0), ("end", pts[-1], n1)):
        if int(round(c.p["ends"])) >= 1:
            c.f.button("cord_knot_" + name, p, n, r * 2.2, m, "torso")
        if int(round(c.p["ends"])) == 2:
            PP.big_bow(c.f, "cord_bow_" + name, p, n, 0.025, m, "torso", tail=0.035)


SIZE = lambda d, lo=0.5, hi=25.0: {"size": ("大きさ cm", d, lo, hi)}
STRIP = {"length": ("長さ cm", 14.0, 2.0, 60.0), "width": ("幅 cm", 2.4, 0.5, 8.0), "pleats": ("ひだ /10cm", 6.0, 2.0, 14.0)}

PARTS = [
    part("ribbon", "リボン (蝶結び)", "飾り", ribbon, "point", dict(SIZE(4.0, 1.0, 20.0), tail=("垂れの長さ (倍)", 0.9, 0.0, 3.0)),
         color=(238, 132, 172), anchor=CHEST, conform=False),
    part("stamp_paw", "スタンプ: 肉球", "スタンプ", paw, "point", SIZE(7.0), color=(120, 140, 230), anchor=SKIRT),
    part("stamp_heart", "スタンプ: ハート", "スタンプ", lambda c: shape_stamp(c, heart_outline, 0.0), "point", SIZE(5.0),
         color=(238, 132, 172), anchor=SKIRT),
    part("stamp_star", "スタンプ: 星", "スタンプ", lambda c: shape_stamp(c, star_outline, 0.0), "point", SIZE(5.0),
         color=(250, 214, 100), anchor=SKIRT),
    part("stamp_image", "スタンプ: 画像ファイル", "スタンプ", image_stamp, "point", SIZE(8.0), anchor=SKIRT),
    part("heart", "ハートの飾り", "飾り", lambda c: shape_stamp(c, heart_outline, 0.45), "point", SIZE(3.0),
         color=(238, 90, 140), anchor=CHEST),
    part("star", "星の飾り", "飾り", lambda c: shape_stamp(c, star_outline, 0.35), "point", SIZE(3.0),
         color=(250, 214, 100), anchor=CHEST),
    part("button", "ボタン", "飾り", button, "point",
         dict(SIZE(1.3, 0.4, 5.0), count=("個数", 3, 1, 12), gap=("間隔 cm", 4.0, 1.0, 15.0)),
         color=(236, 214, 150), anchor=CHEST),
    part("pocket", "ポケット", "飾り", pocket, "point", SIZE(7.0, 3.0, 16.0), color=(250, 250, 252),
         color2=(150, 160, 220), anchor=SKIRT),
    part("pom", "ポンポン", "飾り", pom, "point", SIZE(3.4, 1.0, 12.0), color=(250, 250, 255), anchor=CHEST, conform=False),
    part("gem", "宝石ブローチ", "飾り", gem, "point", SIZE(2.2, 0.6, 7.0), color=(90, 140, 230), anchor=CHEST, conform=False),
    part("flower", "花飾り", "髪飾り", flower, "point", SIZE(4.5, 1.5, 15.0), color=(250, 170, 200),
         color2=(250, 220, 110), anchor=HAIR),
    part("hair_clip", "ヘアピン (交差)", "髪飾り", clip, "point", SIZE(4.0, 2.0, 10.0), color=(52, 46, 60), anchor=HAIR),
    part("frill_strip", "フリル (帯状)", "フリル・レース", lambda c: strip(c, False), "point", STRIP,
         color=(250, 248, 253), anchor=WAIST),
    part("lace_strip", "レース縁 (帯状)", "フリル・レース", lambda c: strip(c, True), "point", STRIP,
         color=(250, 248, 253), anchor=WAIST),
    part("lacing", "紐の交差 (編み上げ)", "飾り", lacing, "point",
         {"width": ("幅 cm", 4.0, 1.0, 14.0), "length": ("長さ cm", 9.0, 3.0, 35.0), "rows": ("段数", 3, 1, 10),
          "knot": ("下の蝶結び (0/1)", 1, 0, 1)}, color=(52, 46, 60), anchor=CHEST),
    part("cord", "紐 (始点と終点を結ぶ)", "飾り", cord, "point",
         {"thick": ("太さ mm", 1.2, 0.1, 5.0), "sag": ("たるみ cm", 0.0, -5.0, 10.0), "ends": ("端 (0=無し 1=結び目 2=蝶結び)", 1, 0, 2)},
         color=(52, 46, 60), anchor={"target": "body", "ref": [-0.07, 0.14, 1.24], "normal": [0.0, 1.0, 0.0]},
         anchor2={"target": "body", "ref": [0.07, 0.14, 1.24], "normal": [0.0, 1.0, 0.0]}),
    part("jabot", "胸元の垂れ布", "襟", jabot, "point",
         {"width": ("幅 cm", 9.0, 3.0, 20.0), "length": ("長さ cm", 9.0, 3.0, 25.0)}, color=(52, 46, 60),
         anchor={"target": "body", "ref": [0.0, 0.12, 1.34], "normal": [0.0, 1.0, 0.2]}),
]
