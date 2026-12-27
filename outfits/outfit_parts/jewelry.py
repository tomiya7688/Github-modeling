# アクセサリー: ピアス、イヤリング、ネックレス、鎖、ヘアピン、かんざし。
# どれも薄く軽い面で作り、重ね順は一番外のアクセサリー層にする。腕輪・足輪は jewelry.json (共通の帯の初期値違い)。
import math

from mathutils import Vector

import outfit_place as P
import ring_band as B
from _oe_common import *

GOLD, PINK = (236, 214, 150), (238, 90, 140)
TIER = 4                    # layers.json のアクセサリー層
EAR = {"target": "head", "ref": [0.0845, -0.006, 0.022], "normal": [1.0, 0.0, 0.0]}      # 素の体の耳たぶ
CHARMS = "0=玉 1=ハート 2=星 3=雫 4=花"


# ---------------------------------------------------------------- 共通の形
# {
#   "責務": {"mark": "部品をアクセサリー層にする"},
#   "処理": ["層と順の印を付ける"],
#   "引数": {"ob": "オブジェクト"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def mark(ob):
    ob["oe_tier"], ob["oe_order"] = TIER, 1.0
    return ob


# {
#   "責務": {"metal": "つやのある材質を返す"},
#   "処理": ["色からトゥーン材質を作る"],
#   "引数": {"c": "部品の情報", "rgb": "色"},
#   "戻り値": {"m": "材質"}
# }
def metal(c, rgb):
    return c.f.mat(rgb, gloss=0.9)


# {
#   "責務": {"wire": "点列に沿った細い針金を作る"},
#   "処理": ["断面の少ない管にする"],
#   "引数": {"c": "部品の情報", "name": "名前", "pts": "点の列", "r": "太さ (m)", "rgb": "色", "closed": "輪にするか"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def wire(c, name, pts, r, rgb, closed=False):
    return mark(c.f.tube(name, pts, r, metal(c, rgb), "torso", closed=closed, seg=5, line=0.0))


# {
#   "責務": {"outline_of": "飾りの形の輪郭を返す"},
#   "処理": ["形の番号で輪郭を選ぶ"],
#   "引数": {"kind": "0=玉 1=ハート 2=星 3=雫 4=花", "r": "半径 (m)"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def outline_of(kind, r):
    if kind == 1:
        return heart_outline(r)
    if kind == 2:
        return star_outline(r * 1.15)
    ts = [2 * math.pi * i / 30 for i in range(30)]
    if kind == 3:                       # 上が尖って下が丸い
        return [(0.75 * r * math.sin(t) * math.sin(t / 2), r * math.cos(t)) for t in ts]
    if kind == 4:                       # 5枚の花びら
        return [(r * k * math.sin(t), r * k * math.cos(t)) for t in ts for k in (0.68 + 0.32 * abs(math.cos(2.5 * t)),)]
    return [(r * math.sin(t), r * math.cos(t)) for t in ts]


# {
#   "責務": {"charm": "表と裏がふくらんだ小さな飾りを作る"},
#   "処理": ["輪郭を中心へ縮めながら表と裏に盛り上げる"],
#   "引数": {"c": "部品の情報", "name": "名前", "p": "中心", "right": "右の向き", "up": "上の向き", "kind": "形の番号", "r": "半径 (m)", "rgb": "色"},
#   "戻り値": []
# }
def charm(c, name, p, right, up, kind, r, rgb):
    out = right.cross(up).normalized()
    pts = outline_of(kind, r)
    deep = r * (0.55 if kind == 0 else 0.3)
    for side, tag in ((1, "front"), (-1, "back")):
        rows = [[p + (right * x + up * y) * t + out * (side * deep * (1 - t * t)) for x, y in pts]
                for t in (1.0, 0.8, 0.45, 0.03)]
        mark(c.f.grid("%s_%s" % (name, tag), rows, metal(c, rgb), "torso", 0.00025, part="other"))


# {
#   "責務": {"ring_points": "平面上の輪の点を返す"},
#   "処理": ["角度を等分する"],
#   "引数": {"p": "中心", "a": "軸1", "b": "軸2", "r": "半径", "n": "点数"},
#   "戻り値": {"pts": "点の列"}
# }
def ring_points(p, a, b, r, n=20):
    return [p + (a * math.cos(t) + b * math.sin(t)) * r for t in (2 * math.pi * i / n for i in range(n))]


# ---------------------------------------------------------------- 鎖
# {
#   "責務": {"resample": "折れ線を同じ間隔の点に直す"},
#   "処理": ["長さを足しながら間隔ごとに点を取る"],
#   "引数": {"pts": "点の列", "step": "間隔 (m)", "closed": "輪にするか"},
#   "戻り値": {"out": "(点, 進む向き) の列"}
# }
def resample(pts, step, closed):
    pts = list(pts) + ([pts[0]] if closed else [])
    total = sum((b - a).length for a, b in zip(pts, pts[1:]))
    n = max(2, round(total / step))
    out, done, i = [], 0.0, 0
    for k in range(n if closed else n + 1):
        want = total * k / n
        while i < len(pts) - 2 and done + (pts[i + 1] - pts[i]).length < want:
            done += (pts[i + 1] - pts[i]).length
            i += 1
        d = pts[i + 1] - pts[i]
        out.append((pts[i] + d * ((want - done) / max(d.length, 1e-9)), d.normalized()))
    return out


# {
#   "責務": {"link_mesh": "鎖の輪1個分の頂点と面を足す"},
#   "処理": ["長円の芯に沿って細い断面を並べる"],
#   "引数": {"verts": "頂点の列", "faces": "面の列", "p": "中心", "along": "長い向き", "side": "幅の向き", "size": "長さ (m)", "r": "針金の太さ (m)"},
#   "戻り値": []
# }
def link_mesh(verts, faces, p, along, side, size, r):
    n, seg, base = 10, 4, len(verts)
    normal = along.cross(side).normalized()
    for i in range(n):
        t = 2 * math.pi * i / n
        core = p + along * (math.cos(t) * size / 2) + side * (math.sin(t) * size * 0.32)
        out = (along * (math.cos(t) * 0.64) + side * math.sin(t)).normalized()
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(core + (out * math.cos(a) + normal * math.sin(a)) * r)
    for i in range(n):
        for k in range(seg):
            j, m = (i + 1) % n, (k + 1) % seg
            faces.append((base + i * seg + k, base + j * seg + k, base + j * seg + m, base + i * seg + m))


# {
#   "責務": {"chain_along": "点列に沿って輪を互い違いにつないだ鎖を作る"},
#   "処理": ["輪の間隔で点を取り直す", "1つおきに90度ひねって輪を足し、1つのメッシュにする"],
#   "引数": {"c": "部品の情報", "name": "名前", "pts": "点の列", "size": "輪の長さ (m)", "r": "針金の太さ (m)", "closed": "輪にするか"},
#   "戻り値": []
# }
def chain_along(c, name, pts, size, r, closed=False):
    verts, faces = [], []
    for i, (p, along) in enumerate(resample(pts, size * 0.72, closed)):
        a = along.orthogonal().normalized() if abs(along.z) > 0.9 else along.cross(Vector((0, 0, 1))).normalized()
        b = along.cross(a).normalized()
        side = (a + b).normalized() if i % 2 == 0 else (a - b).normalized()
        link_mesh(verts, faces, p, along, side, size, r)
    mark(c.f.mesh(name, verts, faces, metal(c, c.color), "torso", 0.0, part="other"))


# {
#   "責務": {"span_path": "始点と終点の間を面の外に沿う折れ線にする"},
#   "処理": ["間の点を外の面に当てる", "たるみの分だけ下げる"],
#   "引数": {"c": "部品の情報 (c.end に終点と法線)", "lift": "浮き (m)"},
#   "戻り値": {"pts": "点の列"}
# }
def span_path(c, lift):
    a, n0 = c.place.origin, c.place.n
    b, n1 = c.end
    pts = []
    for i in range(41):
        t = i / 40
        n = n0.lerp(n1, t).normalized()
        q = a.lerp(b, t)
        hit = c.place.surf.outer(q, n, 0.08)
        p = (hit if hit is not None else q) + n * lift
        p.z -= c.p["sag"] / 100 * math.sin(math.pi * t)
        pts.append(p)
    return pts


# {
#   "責務": {"loop_path": "周長を指定した輪を置いた部位に掛ける折れ線にする"},
#   "処理": ["帯と同じ方法で部位の軸を取る", "周長から半径を出し、余りの分は下へ垂らす", "面より内側には入れない"],
#   "引数": {"c": "部品の情報", "lift": "浮き (m)"},
#   "戻り値": {"pts": "点の列"}
# }
def loop_path(c, lift):
    anchor = c.item.get("anchor") or c.anchor
    p = c.place.origin + c.place.v * c.place.shift[1]
    frame = B.band_frame(c, B.region_of(c, anchor), p, 1 if p.x >= 0 else -1)
    centre, e0, e1, axis, reach, inner, s = frame
    dirs = [(e0 * math.cos(a) + e1 * math.sin(a)).normalized() for a in (2 * math.pi * i / 72 for i in range(72))]
    near = [B.band_radius(c.place.surf, centre, d, reach, inner, s) for d in dirs]
    known = [r for r in near if r is not None] or [0.03]
    mean = sum(known) / len(known)
    big = max(c.p["loop"] / 100 / (2 * math.pi), mean + lift)
    drop = big - mean - lift
    level = abs(axis.z) < 0.5                       # 腕のように軸が寝ている輪は丸ごと垂れる
    pts = []
    for d, r in zip(dirs, near):
        q = centre + d * max(big, (r if r is not None else mean) + lift)
        q.z -= drop if level else drop * max(0.0, d.y)
        pts.append(q)
    return pts


# {
#   "責務": {"chain": "鎖を作る (周長 0 は2点の間、他は輪)"},
#   "処理": ["道筋を決める", "鎖を通す"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def chain(c):
    size, r = c.p["link"] / 1000 * c.place.scale[2], c.p["thick"] / 1000 * c.place.scale[2]
    lift = size * 0.32 + r + c.p["gap"] / 1000
    closed = c.p["loop"] > 0
    chain_along(c, "chain", loop_path(c, lift) if closed else span_path(c, lift), size, r, closed)


# ---------------------------------------------------------------- ネックレス
# {
#   "責務": {"neck_path": "首の後ろから胸の一番下の点まで一周する道筋を返す"},
#   "処理": ["向きごとに目標の高さを決める", "胸の内側から外向きの線で一番外の面を取る"],
#   "引数": {"c": "部品の情報", "low": "一番下 (正面) の点", "lift": "浮き (m)"},
#   "戻り値": {"pts": "点の列"}
# }
def neck_path(c, low, lift):
    f = c.base
    top = f.z(1.43)
    core = Vector((0, f.neck_y, top - 0.10))
    drop = max(top - low.z, 0.01)
    pts = []
    for i in range(96):
        a = 2 * math.pi * i / 96
        k = max(0.0, math.cos(a)) ** 3
        aim = Vector((0.047 * math.sin(a) * (1 - 0.25 * k), f.neck_y + (0.05 + 0.06 * k) * math.cos(a),
                      top - drop * ((1 + math.cos(a)) / 2) ** 2.2))
        d = (aim - core).normalized()
        hit = c.place.surf.tree.ray_cast(core + d * 0.19, -d, 0.19)[0]
        pts.append((hit if hit is not None else aim) + d * lift)
    return pts


# {
#   "責務": {"necklace": "鎖かひもと下げ飾りのネックレスを作る"},
#   "処理": ["置いた点を一番下にして道筋を作る", "鎖かひもを通す", "下げ飾りを付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def necklace(c):
    size, r = c.p["link"] / 1000 * c.place.scale[2], c.p["thick"] / 1000 * c.place.scale[2]
    pts = neck_path(c, c.place.put(0, 0, 0), size * 0.32 + r + 0.0008)
    if c.p["style"] >= 0.5:
        wire(c, "necklace_cord", pts, r * 1.5, c.color, closed=True)
    else:
        chain_along(c, "necklace_chain", pts, size, r, closed=True)
    half = c.p["charm_size"] / 2000 * c.place.scale[2]
    if half > 0:
        front = pts[0] + Vector((0, 0.002, -half - 0.003))
        wire(c, "necklace_bail", ring_points(pts[0] + Vector((0, 0.001, -0.003)), Vector((0, 0, 1)),
                                             Vector((1, 0, 0)), 0.003, 12), 0.0005, c.color, closed=True)
        charm(c, "pendant", front, Vector((1, 0, 0)), Vector((0, 0, 1)), int(round(c.p["charm"])), half, c.color2)


# ---------------------------------------------------------------- 耳
# {
#   "責務": {"ear_points": "飾りを付ける耳の点と向きを返す"},
#   "処理": ["置き直していなければ耳たぶの記録をそのまま使う", "両耳なら左右反転も返す"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": {"ears": "(名前, 点, 前の向き, 上の向き, 外の向き) の列"}
# }
def ear_points(c):
    p = c.place.put(0, 0, 0)
    if not c.item.get("anchor"):                # 既定の場所は髪の表面ではなく耳たぶ
        du, dv, dw = c.place.shift
        p = P.anchor_point(c.base, c.anchor)[0] + c.place.u * du + c.place.v * dv + c.place.n * dw
    ears = [("a", p, c.place.u, c.place.v, c.place.n)]
    if c.p["pair"] >= 0.5 and not c.item.get("mirror"):
        flip = lambda q: Vector((-q.x, q.y, q.z))
        ears.append(("b", flip(p), flip(c.place.u), c.place.v, flip(c.place.n)))
    return ears


# {
#   "責務": {"pierce": "耳たぶに留めるピアスを作る"},
#   "処理": ["輪の形は耳たぶを通す輪、他は耳たぶの上に飾りを置く"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def pierce(c):
    r = c.p["size"] / 2000 * c.place.scale[2]
    kind = int(round(c.p["style"]))
    for name, p, u, v, n in ear_points(c):
        if kind == 5:
            wire(c, "hoop_" + name, ring_points(p - v * (r * 1.6), n, v, r * 1.9), 0.0007, c.color, closed=True)
        else:
            charm(c, "stud_" + name, p + n * (r * 0.5 + 0.001), u, v, kind, r, c.color)


# {
#   "責務": {"earring": "耳たぶから下がるイヤリングを作る"},
#   "処理": ["留め具の玉を付ける", "鎖を垂らす", "先に飾りを下げる"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def earring(c):
    r = c.p["size"] / 2000 * c.place.scale[2]
    drop = c.p["drop"] / 100 * c.place.scale[1]
    for name, p, u, v, n in ear_points(c):
        top = p + n * 0.003
        charm(c, "clip_" + name, top, u, v, 0, 0.0025, c.color)
        end = top + Vector((0, 0, -drop))
        chain_along(c, "drop_chain_" + name, [top, end], 0.004, 0.00045)
        charm(c, "drop_" + name, end + Vector((0, 0, -r)), u, Vector((0, 0, 1)), int(round(c.p["style"])), r, c.color2)


# ---------------------------------------------------------------- 髪の飾り
# {
#   "責務": {"hairpin": "飾りの付いた細いヘアピンを作る"},
#   "処理": ["髪に沿う2本の足を通す", "片端に飾りを付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def hairpin(c):
    half = c.p["length"] / 200
    for k, y in enumerate((0.0018, -0.0018)):
        wire(c, "pin%d" % k, [c.place.put(half * (i / 6 - 1), y, 0.0025) for i in range(13)], 0.0011, c.color)
    r = c.p["charm_size"] / 200 * c.place.scale[2]
    if r > 0:
        charm(c, "pin_charm", c.place.put(half, 0, 0.0045 + r * 0.2), c.place.u, c.place.v,
              int(round(c.p["charm"])), r, c.color2)


# {
#   "責務": {"kanzashi": "髪に挿すかんざしを作る"},
#   "処理": ["根元を髪の中に隠した棒を通す", "先に花を付ける", "下がり飾りを垂らす"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def kanzashi(c):
    u, v, n = c.place.u, c.place.v, c.place.n
    s = c.place.scale[2]
    length = c.p["length"] / 100 * s
    base = c.place.put(0, 0, 0)
    head = base + (u * 0.75 + v * 0.45 + n * 0.5).normalized() * (length * 0.55)
    tail = base - (head - base) * 0.8
    wire(c, "stick", [tail.lerp(head, i / 8) for i in range(9)], 0.0017 * s, c.color)
    r = c.p["charm_size"] / 200 * s
    right = n.cross(v).normalized()
    charm(c, "kanzashi_flower", head, right, v, 4, r, c.color2)
    charm(c, "kanzashi_eye", head + right.cross(v).normalized() * (r * 0.35), right, v, 0, r * 0.28, c.color)
    kanzashi_dangles(c, head + Vector((0, 0, -r * 0.7)), right, r)


# {
#   "責務": {"kanzashi_dangles": "かんざしの下がり飾りを作る"},
#   "処理": ["本数だけ鎖を垂らして先に雫を付ける"],
#   "引数": {"c": "部品の情報", "top": "付け根", "right": "並べる向き", "r": "花の半径"},
#   "戻り値": []
# }
def kanzashi_dangles(c, top, right, r):
    n = int(round(c.p["strands"]))
    for i in range(n):
        a = top + right * ((i - (n - 1) / 2) * r * 0.55)
        end = a + Vector((0, 0, -c.p["drop"] / 100 * c.place.scale[1] * (1 - 0.15 * (i % 2))))
        chain_along(c, "dangle%d" % i, [a, end], 0.0038, 0.0004)
        charm(c, "dangle_drop%d" % i, end + Vector((0, 0, -0.005)), right, Vector((0, 0, 1)), 3, 0.0055, c.color2)


LINK = {"link": ("輪の長さ mm", 7.0, 3.0, 30.0), "thick": ("線の太さ mm", 0.7, 0.3, 3.0)}
CHAIN = dict(LINK, loop=("輪の周長 cm (0=始点と終点を結ぶ)", 0.0, 0.0, 150.0), sag=("たるみ cm (2点の時)", 2.0, -5.0, 30.0),
             gap=("浮き mm", 0.8, 0.3, 30.0), region=B.BAND_PARAMS["region"], head_mode=B.BAND_PARAMS["head_mode"],
             tilt=B.BAND_PARAMS["tilt"])
NECKLACE = dict(LINK, link=("輪の長さ mm", 4.5, 3.0, 30.0), style=("ひも (0=鎖 1=ひも)", 0, 0, 1),
                charm=("下げ飾り (" + CHARMS + ")", 1, 0, 4), charm_size=("下げ飾りの大きさ mm (0=無し)", 16.0, 0.0, 60.0))
PAIR = ("両耳 (0/1)", 1, 0, 1)

PARTS = [
    part("pierce", "ピアス", "アクセサリー", pierce, "point",
         {"size": ("大きさ mm", 8.0, 3.0, 30.0), "style": ("形 (" + CHARMS + " 5=輪)", 0, 0, 5), "pair": PAIR},
         color=GOLD, anchor=EAR, conform=False),
    part("earring", "イヤリング (下がり)", "アクセサリー", earring, "point",
         {"size": ("飾りの大きさ mm", 13.0, 4.0, 50.0), "drop": ("下がる長さ cm", 2.0, 0.3, 12.0),
          "style": ("形 (" + CHARMS + ")", 3, 0, 4), "pair": PAIR},
         color=GOLD, color2=PINK, anchor=EAR, conform=False),
    part("necklace", "ネックレス", "アクセサリー", necklace, "point", NECKLACE, color=GOLD, color2=PINK,
         anchor={"target": "body", "ref": [0.0, 0.14, 1.33], "normal": [0.0, 1.0, 0.0]}),
    part("chain", "鎖", "アクセサリー", chain, "point", CHAIN, color=(196, 200, 214),
         anchor={"target": "body", "ref": [-0.08, 0.14, 1.02], "normal": [0.0, 1.0, 0.0]},
         anchor2={"target": "body", "ref": [0.08, 0.14, 1.02], "normal": [0.0, 1.0, 0.0]}),
    part("hairpin", "ヘアピン (飾り付き)", "髪飾り", hairpin, "point",
         {"length": ("長さ cm", 4.5, 2.0, 10.0), "charm": ("飾り (" + CHARMS + ")", 2, 0, 4),
          "charm_size": ("飾りの大きさ cm (0=無し)", 1.6, 0.0, 5.0)},
         color=GOLD, color2=PINK,
         anchor={"target": "head", "ref": [-0.025, 0.1, 0.17], "normal": [-0.2, 0.75, 0.6]}),
    part("kanzashi", "かんざし", "髪飾り", kanzashi, "point",
         {"length": ("棒の長さ cm", 14.0, 8.0, 24.0), "charm_size": ("花の大きさ cm", 3.6, 1.5, 8.0),
          "strands": ("下がりの本数", 3, 0, 5), "drop": ("下がりの長さ cm", 4.0, 1.0, 12.0)},
         color=GOLD, color2=(206, 70, 96), conform=False,
         anchor={"target": "head", "ref": [-0.09, -0.02, 0.15], "normal": [-0.85, -0.2, 0.45]}),
]
