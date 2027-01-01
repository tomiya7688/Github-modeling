# 好きな点に置く飾り: リボン、肉球・ハート・星などのスタンプ、画像、ボタン、ポケット、フリル、レース、紐、ポンポン、花、宝石、胸元の垂れ布。
# 飾りの名前・分類・色・調整の範囲は、隣の _decor.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  リボン          ribbon → ribbon_tail (垂れ)
#  スタンプ        paw (肉球) / shape_stamp (ハート・星) / image_stamp (画像)
#  小さな飾り      button / pocket / pom / gem / flower
#  帯と紐          strip (フリル・レース) / lacing (編み上げ) / clip (ヘアピン)
#  胸元と結び紐    jabot (垂れ布) / cord (2点を結ぶ)
#  部品一覧        BUILDERS (一覧表の「作り」→ 作る処理) と PARTS
# 読む順: 下の BUILDERS で部品に対応する関数を探し、その関数を読む。
# 座標は (右, 上, 面からの浮き)。c.place が置き場所の面に沿った世界座標へ変える。
import math

import bpy

import _cute_parts as C
import _preset_parts as PP
from _oe_common import *


# ===== リボン =====
# {
#   "責務": {"ribbon": "立体の蝶結びリボンを置く"},
#   "処理": ["左右の輪と垂れを作る", "結び目を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def ribbon(c):
    # 大きさは cm → m
    f, size = c.f, c.p["size"] / 100
    m = f.mat(c.color)
    # リボンの型へ渡す座標の変換 (面から 1 mm 浮かせる)
    put = lambda x, y, z: c.place.put(x, y, z + 0.001)
    # 左右の輪。垂れの長さが 0 なら垂れは作らない
    for s in (1, -1):
        PP.bow_loop(f, "bow_loop%d" % s, put, s, size, m, "torso", "other", False)
        if c.p["tail"] > 0:
            ribbon_tail(c, s, size, size * c.p["tail"])
    # 真ん中の結び目
    PP.bow_knot(f, "bow", put, size, m, "torso", "other", False)


# {
#   "責務": {"ribbon_tail": "リボンの垂れを片側作る"},
#   "処理": ["下へ開きながら広がる帯を作る"],
#   "引数": {"c": "部品の情報", "s": "左右", "size": "輪の大きさ", "length": "垂れの長さ"},
#   "戻り値": []
# }
def ribbon_tail(c, s, size, length):
    rows = []
    # 上から下へ17段の帯
    for j in range(17):
        t = j / 16
        # 下ほど太くし、中心を外へ開く
        half = size * (0.09 + 0.13 * t)
        cx = s * (size * 0.08 + size * 0.45 * t)
        # 下端の両角だけを下げて、切れ込みの形にする
        rows.append([(cx + half * v, -length * t + 0.14 * length * abs(v) * t ** 8, 0.001) for v in (-1, -0.5, 0, 0.5, 1)])
    # 面に沿わせて布にする
    sheet(c, "bow_tail%d" % s, c.place.rows(rows), c.color)


# ===== スタンプ =====
# {
#   "責務": {"paw": "肉球のスタンプを押す"},
#   "処理": ["大きい肉球と指4つを面に貼る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def paw(c):
    # 大きさ (cm) の半分を m に直した半径
    r = c.p["size"] / 200
    # 下の大きい肉球
    flat(c, "stamp_paw", ellipse(0, -0.28 * r, 0.62 * r, 0.50 * r), c.color, centre=(0, -0.28 * r), line=0)
    # 上に弧状に並ぶ指4つ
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
    # dome が 0 なら平らなスタンプ、あれば盛り上げて輪郭線とつやを付ける
    flat(c, "shape", outline(r), c.color, dome=r * dome, line=0.0005 if dome else 0, gloss=0.6 if dome else 0.0)


# {
#   "責務": {"image_stamp": "好きな画像を面に沿って貼る"},
#   "処理": ["画像を読んで blend に取り込む (透過は抜く)", "格子を面に沿わせて画像を貼る"],
#   "引数": {"c": "部品の情報 (item の image にファイル)"},
#   "戻り値": [],
#   "エラー": {"ValueError": "画像が指定されていない"}
# }
def image_stamp(c):
    # 画像の指定が無ければ作れない
    if not c.item.get("image"):
        raise ValueError("画像ファイルを指定してください")
    # 読み込んで blend に同梱する (別の PC で開いても画像が残る)
    img = bpy.data.images.load(bpy.path.abspath(c.item["image"]), check_existing=True)
    img.pack()
    # 幅は指定の大きさ、高さは画像の縦横比に合わせる
    w = c.p["size"] / 100
    h = w * img.size[1] / max(img.size[0], 1)
    # 15×15 点の格子にして面に沿わせる
    rows = [[((i / 14 - 0.5) * w, (j / 14 - 0.5) * h, 0.0008) for i in range(15)] for j in range(15)]
    # 画像を貼った材質で面にする (輪郭線なし)
    m = c.f.V.toon("%s_%s" % (c.f.prefix, img.name), img)
    c.f.grid("stamp_image", c.place.rows(rows), m, "torso", 0, loop=False)


# ===== 小さな飾り =====
# {
#   "責務": {"button": "丸ボタンを縦に並べる"},
#   "処理": ["間隔をあけて盛り上げた丸を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def button(c):
    r = c.p["size"] / 200
    # 個数ぶん、置いた点から下へ間隔 (cm → m) をあけて並べる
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
    # 幅は指定の大きさ、高さは少し縦長 (cm → m)
    w, h = c.p["size"] / 100, c.p["size"] / 100 * 1.05
    rows = []
    # 上から下へ11段。下の4割は幅を絞って角を丸くする
    for j in range(11):
        t = j / 10
        half = w / 2 * (1 - 0.35 * max(0, t - 0.6) ** 2 * 2.5)
        rows.append([(half * (i / 5 - 1), h / 2 - h * t, 0.001) for i in range(11)])
    # 袋の面と、口の縁 (color2)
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
    # 玉が面にめり込まないように、半径の8割だけ浮かせる
    C.pom(c.f, "pom", c.place.put(0, 0, r * 0.8), r, c.color)


# {
#   "責務": {"gem": "金の台座の宝石ブローチを置く"},
#   "処理": ["型の宝石の部品を使う"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def gem(c):
    r = c.p["size"] / 200
    # 面から少し浮かせて、面の外向きに台座を向ける
    PP.gem(c.f, "gem", c.place.put(0, 0, r * 0.4), r, c.color, normal=c.place.n)


# {
#   "責務": {"flower": "5枚の花びらの花飾りを置く"},
#   "処理": ["花びらを並べて中心を置く"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def flower(c):
    r = c.p["size"] / 200
    # 花びら5枚を72度ずつ並べる
    for k in range(5):
        a = 2 * math.pi * k / 5
        x, y = r * 0.55 * math.sin(a), r * 0.55 * math.cos(a)
        # 重なりがちらつかないように、1枚ごとに浮きを少し増やす
        flat(c, "petal%d" % k, ellipse(x, y, r * 0.46, r * 0.46, 20), c.color, lift=0.0025 + k * 0.0002,
             dome=r * 0.12, centre=(x, y))
    # 中心の丸 (color2)
    flat(c, "flower_eye", ellipse(0, 0, r * 0.27, r * 0.27, 16), c.color2, lift=0.006, dome=r * 0.18)


# ===== 帯と紐 =====
# {
#   "責務": {"strip": "まっすぐなフリルかレースの帯を置く"},
#   "処理": ["横一線の付け根を面に沿わせる", "下へ垂れるフリルを作る"],
#   "引数": {"c": "部品の情報", "lace": "レースにするか"},
#   "戻り値": []
# }
def strip(c, lace):
    # 長さと幅は cm → m
    L, w = c.p["length"] / 100, c.p["width"] / 100
    # 置いた点を中心にした横一線の付け根 (21点)
    path = [c.place.put(L * (i / 20 - 0.5), 0, 0.001) for i in range(21)]
    # 垂れる向きは下で、少し面の外へ
    down = [-c.place.v + c.place.n * 0.3] * len(path)
    # ひだの数は長さ 10 cm あたりの指定から計算する (最低3)
    c.f.frill("strip", path, down, [c.place.n] * len(path), w, c.f.mat(c.color), "torso", closed=False,
              pleats=max(3, int(c.p["length"] * c.p["pleats"] / 10)), lace=c.color if lace else None)
    # 付け根を隠す細い管
    c.f.tube("strip_edge", path, 0.0006, c.f.mat(c.color), "torso", line=0.0003)


# {
#   "責務": {"lacing": "交差する編み上げひもを置く"},
#   "処理": ["段ごとに斜めの紐を2本渡す", "下で蝶結びにする"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def lacing(c):
    # 幅の半分と全体の長さ (cm → m)、段数
    w, h, n = c.p["width"] / 200, c.p["length"] / 100, int(round(c.p["rows"]))
    # 段ごとに右下がりと左下がりの2本を渡して交差させる
    for k in range(n):
        top, low = h / 2 - h * k / n, h / 2 - h * (k + 1) / n
        for s in (1, -1):
            tube_uv(c, "lacing%d_%d" % (k, s), [(-s * w, top, 0.005), (s * w, low, 0.005)], 0.0022, c.color)
    # 下端の蝶結び: 左右それぞれ、輪を描いて中心へ戻り、垂れを出す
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
    # 傾きを反対にした2本で X 字にする
    for s in (1, -1):
        tube_uv(c, "clip%d" % s, [(-r, -s * r * 0.35, 0.004), (r, s * r * 0.35, 0.004)], 0.0028, c.color)


# ===== 胸元と結び紐 =====
# {
#   "責務": {"jabot": "胸元に垂らすひだの布を置く"},
#   "処理": ["下ほど広がる波打つ面を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def jabot(c):
    # 幅と丈は cm → m
    w, h = c.p["width"] / 100, c.p["length"] / 100
    rows = []
    # 上から下へ13段。下ほど広げる
    for j in range(13):
        t = j / 12
        half = w / 2 * (0.25 + 0.75 * t)
        # 横25点。下端を波形にし、下ほど前後のひだを深くする
        rows.append([(half * (i / 12 - 1), -h * t + 0.006 * abs(math.sin(i * math.pi / 4)) * t ** 4,
                      0.006 + 0.005 * math.sin(i * math.pi / 3) * t) for i in range(25)])
    # 面に沿わせて布にする
    sheet(c, "jabot", c.place.rows(rows), c.color)


# {
#   "責務": {"cord": "始点と終点を結ぶ紐を渡す"},
#   "処理": ["2点の間を面の外に沿わせ、たるみを足す", "両端に結び目か蝶結びを付ける"],
#   "引数": {"c": "部品の情報 (c.end に終点と法線)"},
#   "戻り値": []
# }
def cord(c):
    # 始点と終点、それぞれの面の外向き
    a, n0 = c.place.origin, c.place.n
    b, n1 = c.end
    # 太さは mm → m
    m, r = c.f.mat(c.color), c.p["thick"] / 1000
    pts = []
    # 2点の間を40分割する
    for i in range(41):
        t = i / 40
        n = n0.lerp(n1, t).normalized()
        q = a.lerp(b, t)
        # 直線上の点を一番外の面へ当て、紐の太さぶん浮かせる (当たらなければ直線のまま)
        hit = c.place.surf.outer(q, n, 0.08)
        p = (hit if hit is not None else q) + n * (r + 0.0006)
        # 中央ほど大きく下げて、たるみ (cm → m) を出す
        p.z -= c.p["sag"] / 100 * math.sin(math.pi * t)
        pts.append(p)
    # 点を管にする
    c.f.tube("cord", pts, r, m, "torso", part="other")
    # 両端の飾り: 1 は結び目、2 は結び目と蝶結び
    for name, p, n in (("start", pts[0], n0), ("end", pts[-1], n1)):
        if int(round(c.p["ends"])) >= 1:
            c.f.button("cord_knot_" + name, p, n, r * 2.2, m, "torso")
        if int(round(c.p["ends"])) == 2:
            PP.big_bow(c.f, "cord_bow_" + name, p, n, 0.025, m, "torso", tail=0.035)


# ===== 部品一覧 =====
# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {
    "蝶結びリボン": ("ribbon", ribbon),
    "肉球のスタンプ": ("stamp_paw", paw),
    "ハートのスタンプ": ("stamp_heart", lambda c: shape_stamp(c, heart_outline, 0.0)),
    "星のスタンプ": ("stamp_star", lambda c: shape_stamp(c, star_outline, 0.0)),
    "画像のスタンプ": ("stamp_image", image_stamp),
    "立体のハート": ("heart", lambda c: shape_stamp(c, heart_outline, 0.45)),
    "立体の星": ("star", lambda c: shape_stamp(c, star_outline, 0.35)),
    "ボタン": ("button", button),
    "ポケット": ("pocket", pocket),
    "ポンポン": ("pom", pom),
    "宝石": ("gem", gem),
    "花": ("flower", flower),
    "ヘアピン": ("hair_clip", clip),
    "フリルの帯": ("frill_strip", lambda c: strip(c, False)),
    "レースの帯": ("lace_strip", lambda c: strip(c, True)),
    "編み上げ紐": ("lacing", lacing),
    "結ぶ紐": ("cord", cord),
    "垂れ布": ("jabot", jabot),
}
# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {
    "大きさ": "size", "長さ": "length", "幅": "width", "ひだ": "pleats", "垂れの長さ": "tail", "個数": "count",
    "間隔": "gap", "段数": "rows", "下の蝶結び": "knot", "太さ": "thick", "たるみ": "sag", "端": "ends",
}

PARTS = parts_from_settings("decor", BUILDERS, PARAM_KEYS)
