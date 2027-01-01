# アクセサリー: ピアス、イヤリング、ネックレス、鎖、ヘアピン、かんざし。
# どれも薄く軽い面で作り、重ね順は一番外のアクセサリー層にする。腕輪・足輪は jewelry.json (共通の帯の初期値違い)。
# 部品の名前・分類・色・調整の範囲は、隣の _jewelry.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  共通の形        mark (層の印) / metal (材質) / wire (針金) / outline_of (飾りの輪郭)
#                  charm (ふくらんだ飾り) / ring_points (輪の点)
#  鎖              resample → link_mesh → chain_along (点列を鎖にする)
#                  span_path (2点の間) / loop_path (輪) → chain (部品)
#  ネックレス      neck_path (首まわりの道筋) → necklace (部品)
#  耳              ear_points → pierce (ピアス) / earring (イヤリング)
#  髪の飾り        hairpin / kanzashi → kanzashi_dangles
#  部品一覧        BUILDERS (一覧表の「作り」→ 作る処理) と PARTS
# 読む順: 下の BUILDERS で部品に対応する関数を探し、そこから呼ぶ共通の形と鎖を読む。
import math

from mathutils import Vector

import outfit_place as P
import ring_band as B
from _oe_common import *

TIER = 4                    # layers.json のアクセサリー層


# ===== 共通の形 =====
# {
#   "責務": {"mark": "部品をアクセサリー層にする"},
#   "処理": ["層と順の印を付ける"],
#   "引数": {"ob": "オブジェクト"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def mark(ob):
    # 重ね順の仕組み (layers) がこの印を読んで、服より外に置く
    ob["oe_tier"], ob["oe_order"] = TIER, 1.0
    return ob


# {
#   "責務": {"metal": "つやのある材質を返す"},
#   "処理": ["色からトゥーン材質を作る"],
#   "引数": {"c": "部品の情報", "rgb": "色"},
#   "戻り値": {"m": "材質"}
# }
def metal(c, rgb):
    # つやを強くして金属らしく見せる
    return c.f.mat(rgb, gloss=0.9)


# {
#   "責務": {"wire": "点列に沿った細い針金を作る"},
#   "処理": ["断面の少ない管にする"],
#   "引数": {"c": "部品の情報", "name": "名前", "pts": "点の列", "r": "太さ (m)", "rgb": "色", "closed": "輪にするか"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def wire(c, name, pts, r, rgb, closed=False):
    # 細いので断面は5角形、輪郭線は付けない
    return mark(c.f.tube(name, pts, r, metal(c, rgb), "torso", closed=closed, seg=5, line=0.0))


# {
#   "責務": {"outline_of": "飾りの形の輪郭を返す"},
#   "処理": ["形の番号で輪郭を選ぶ"],
#   "引数": {"kind": "0=玉 1=ハート 2=星 3=雫 4=花", "r": "半径 (m)"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def outline_of(kind, r):
    # ハートと星は共通の輪郭を使う
    if kind == 1:
        return heart_outline(r)
    if kind == 2:
        return star_outline(r * 1.15)
    # 残りは一周30点の角度から作る
    ts = [2 * math.pi * i / 30 for i in range(30)]
    if kind == 3:                       # 上が尖って下が丸い
        return [(0.75 * r * math.sin(t) * math.sin(t / 2), r * math.cos(t)) for t in ts]
    if kind == 4:                       # 5枚の花びら
        return [(r * k * math.sin(t), r * k * math.cos(t)) for t in ts for k in (0.68 + 0.32 * abs(math.cos(2.5 * t)),)]
    # 0 は丸 (玉)
    return [(r * math.sin(t), r * math.cos(t)) for t in ts]


# {
#   "責務": {"charm": "表と裏がふくらんだ小さな飾りを作る"},
#   "処理": ["輪郭を中心へ縮めながら表と裏に盛り上げる"],
#   "引数": {"c": "部品の情報", "name": "名前", "p": "中心", "right": "右の向き", "up": "上の向き", "kind": "形の番号", "r": "半径 (m)", "rgb": "色"},
#   "戻り値": []
# }
def charm(c, name, p, right, up, kind, r, rgb):
    # 表の向きと輪郭
    out = right.cross(up).normalized()
    pts = outline_of(kind, r)
    # 厚みの半分。玉は丸く、他は薄くする
    deep = r * (0.55 if kind == 0 else 0.3)
    # 表と裏を別々の面にして、中心へ行くほど盛り上げる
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
    # 2つの軸が張る平面の上に n 点を並べる
    return [p + (a * math.cos(t) + b * math.sin(t)) * r for t in (2 * math.pi * i / n for i in range(n))]


# ===== 鎖 =====
# {
#   "責務": {"resample": "折れ線を同じ間隔の点に直す"},
#   "処理": ["長さを足しながら間隔ごとに点を取る"],
#   "引数": {"pts": "点の列", "step": "間隔 (m)", "closed": "輪にするか"},
#   "戻り値": {"out": "(点, 進む向き) の列"}
# }
def resample(pts, step, closed):
    # 輪は始点を末尾に足して閉じる
    pts = list(pts) + ([pts[0]] if closed else [])
    # 全長を測り、指定の間隔に近くなる分割数を決める
    total = sum((b - a).length for a, b in zip(pts, pts[1:]))
    n = max(2, round(total / step))
    out, done, i = [], 0.0, 0
    # 輪は終点が始点と重なるので1点少ない
    for k in range(n if closed else n + 1):
        # 始点から want の長さの位置がある線分まで進む
        want = total * k / n
        while i < len(pts) - 2 and done + (pts[i + 1] - pts[i]).length < want:
            done += (pts[i + 1] - pts[i]).length
            i += 1
        # その線分の上を補間して、点と進む向きを記録する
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
    # 芯は10点、断面は4角形。base はこの輪の最初の頂点番号
    n, seg, base = 10, 4, len(verts)
    normal = along.cross(side).normalized()
    # 頂点: 長円の芯の各点のまわりに断面を置く
    for i in range(n):
        t = 2 * math.pi * i / n
        core = p + along * (math.cos(t) * size / 2) + side * (math.sin(t) * size * 0.32)
        out = (along * (math.cos(t) * 0.64) + side * math.sin(t)).normalized()
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(core + (out * math.cos(a) + normal * math.sin(a)) * r)
    # 面: 隣り合う断面どうしを四角形でつなぐ (最後は最初へ戻る)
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
    # 輪の長さの 0.72 倍の間隔で置くと、隣の輪と噛み合う
    for i, (p, along) in enumerate(resample(pts, size * 0.72, closed)):
        a = along.orthogonal().normalized() if abs(along.z) > 0.9 else along.cross(Vector((0, 0, 1))).normalized()
        b = along.cross(a).normalized()
        # 1つおきに幅の向きを90度ひねる (鎖のつながり方)
        side = (a + b).normalized() if i % 2 == 0 else (a - b).normalized()
        link_mesh(verts, faces, p, along, side, size, r)
    # 全部の輪を1つのメッシュにする
    mark(c.f.mesh(name, verts, faces, metal(c, c.color), "torso", 0.0, part="other"))


# {
#   "責務": {"span_path": "始点と終点の間を面の外に沿う折れ線にする"},
#   "処理": ["間の点を外の面に当てる", "たるみの分だけ下げる"],
#   "引数": {"c": "部品の情報 (c.end に終点と法線)", "lift": "浮き (m)"},
#   "戻り値": {"pts": "点の列"}
# }
def span_path(c, lift):
    # 始点と終点、それぞれの面の外向き
    a, n0 = c.place.origin, c.place.n
    b, n1 = c.end
    pts = []
    # 40分割して、1点ずつ面の外へ載せる
    for i in range(41):
        t = i / 40
        n = n0.lerp(n1, t).normalized()
        q = a.lerp(b, t)
        hit = c.place.surf.outer(q, n, 0.08)
        p = (hit if hit is not None else q) + n * lift
        # 中央ほど大きく下げて、たるみ (cm → m) を出す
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
    # 置き場所の記録と置いた点から、巻く部位と輪の軸を帯の部品と同じ方法で決める
    anchor = c.item.get("anchor") or c.anchor
    p = c.place.origin + c.place.v * c.place.shift[1]
    frame = B.band_frame(c, B.region_of(c, anchor), p, 1 if p.x >= 0 else -1)
    centre, e0, e1, axis, reach, inner, s = frame
    # 一周72方向の、面までの距離 (当たらない方向は平均で代用、全部外れたら 3 cm)
    dirs = [(e0 * math.cos(a) + e1 * math.sin(a)).normalized() for a in (2 * math.pi * i / 72 for i in range(72))]
    near = [B.band_radius(c.place.surf, centre, d, reach, inner, s) for d in dirs]
    known = [r for r in near if r is not None] or [0.03]
    mean = sum(known) / len(known)
    # 指定の周長の半径と、面に必要な半径の大きい方。余った分 (drop) は下へ垂らす
    big = max(c.p["loop"] / 100 / (2 * math.pi), mean + lift)
    drop = big - mean - lift
    level = abs(axis.z) < 0.5                       # 腕のように軸が寝ている輪は丸ごと垂れる
    pts = []
    # 方向ごとに点を置く。面より内側には入れない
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
    # 輪の長さと線の太さ (mm → m) に拡大率を掛ける
    size, r = c.p["link"] / 1000 * c.place.scale[2], c.p["thick"] / 1000 * c.place.scale[2]
    # 鎖が面にめり込まない高さ
    lift = size * 0.32 + r + c.p["gap"] / 1000
    # 周長の指定があれば輪、0 なら始点と終点を結ぶ
    closed = c.p["loop"] > 0
    chain_along(c, "chain", loop_path(c, lift) if closed else span_path(c, lift), size, r, closed)


# ===== ネックレス =====
# {
#   "責務": {"neck_path": "首の後ろから胸の一番下の点まで一周する道筋を返す"},
#   "処理": ["向きごとに目標の高さを決める", "胸の内側から外向きの線で一番外の面を取る"],
#   "引数": {"c": "部品の情報", "low": "一番下 (正面) の点", "lift": "浮き (m)"},
#   "戻り値": {"pts": "点の列"}
# }
def neck_path(c, low, lift):
    f = c.base
    # 首の後ろの高さ、輪の内側の中心、後ろから一番下までの落差
    top = f.z(1.43)
    core = Vector((0, f.neck_y, top - 0.10))
    drop = max(top - low.z, 0.01)
    pts = []
    # 首を一周96方向。a = 0 が正面
    for i in range(96):
        a = 2 * math.pi * i / 96
        k = max(0.0, math.cos(a)) ** 3
        # 正面ほど下げて前へ出し、横幅は少し絞った目標の点
        aim = Vector((0.047 * math.sin(a) * (1 - 0.25 * k), f.neck_y + (0.05 + 0.06 * k) * math.cos(a),
                      top - drop * ((1 + math.cos(a)) / 2) ** 2.2))
        # 目標の向きへ外側から光線を当てて、一番外の面を取る (当たらなければ目標の点)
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
    # 輪の長さと線の太さ (mm → m)
    size, r = c.p["link"] / 1000 * c.place.scale[2], c.p["thick"] / 1000 * c.place.scale[2]
    # 置いた点を一番下にした首まわりの道筋
    pts = neck_path(c, c.place.put(0, 0, 0), size * 0.32 + r + 0.0008)
    # ひもなら1本の針金、そうでなければ鎖
    if c.p["style"] >= 0.5:
        wire(c, "necklace_cord", pts, r * 1.5, c.color, closed=True)
    else:
        chain_along(c, "necklace_chain", pts, size, r, closed=True)
    # 下げ飾りの半径。0 なら付けない
    half = c.p["charm_size"] / 2000 * c.place.scale[2]
    if half > 0:
        # 一番下の点の下に、つなぎの小さい輪と飾りを下げる
        front = pts[0] + Vector((0, 0.002, -half - 0.003))
        wire(c, "necklace_bail", ring_points(pts[0] + Vector((0, 0.001, -0.003)), Vector((0, 0, 1)),
                                             Vector((1, 0, 0)), 0.003, 12), 0.0005, c.color, closed=True)
        charm(c, "pendant", front, Vector((1, 0, 0)), Vector((0, 0, 1)), int(round(c.p["charm"])), half, c.color2)


# ===== 耳 =====
# {
#   "責務": {"ear_points": "飾りを付ける耳の点と向きを返す"},
#   "処理": ["置き直していなければ耳たぶの記録をそのまま使う", "両耳なら左右反転も返す"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": {"ears": "(名前, 点, 前の向き, 上の向き, 外の向き) の列"}
# }
def ear_points(c):
    # 置いた点
    p = c.place.put(0, 0, 0)
    if not c.item.get("anchor"):                # 既定の場所は髪の表面ではなく耳たぶ
        du, dv, dw = c.place.shift
        p = P.anchor_point(c.base, c.anchor)[0] + c.place.u * du + c.place.v * dv + c.place.n * dw
    # (名前, 点, 前, 上, 外) で返す
    ears = [("a", p, c.place.u, c.place.v, c.place.n)]
    # 両耳の指定なら左右を反転した側も足す (左右対称の複製がある時は足さない)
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
    # 大きさ (mm) の半分を m に
    r = c.p["size"] / 2000 * c.place.scale[2]
    kind = int(round(c.p["style"]))
    for name, p, u, v, n in ear_points(c):
        # 形 5 は耳たぶの下へ下がる輪、他は耳たぶの表に飾りを付ける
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
    # 飾りの半径 (mm → m) と下がる長さ (cm → m)
    r = c.p["size"] / 2000 * c.place.scale[2]
    drop = c.p["drop"] / 100 * c.place.scale[1]
    for name, p, u, v, n in ear_points(c):
        # 耳たぶの表の留め玉
        top = p + n * 0.003
        charm(c, "clip_" + name, top, u, v, 0, 0.0025, c.color)
        # 真下へ鎖を垂らし、その先に飾り (color2)
        end = top + Vector((0, 0, -drop))
        chain_along(c, "drop_chain_" + name, [top, end], 0.004, 0.00045)
        charm(c, "drop_" + name, end + Vector((0, 0, -r)), u, Vector((0, 0, 1)), int(round(c.p["style"])), r, c.color2)


# ===== 髪の飾り =====
# {
#   "責務": {"hairpin": "飾りの付いた細いヘアピンを作る"},
#   "処理": ["髪に沿う2本の足を通す", "片端に飾りを付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def hairpin(c):
    # 長さ (cm) の半分を m に
    half = c.p["length"] / 200
    # 少し離した2本の足
    for k, y in enumerate((0.0018, -0.0018)):
        wire(c, "pin%d" % k, [c.place.put(half * (i / 6 - 1), y, 0.0025) for i in range(13)], 0.0011, c.color)
    # 片端の飾り。大きさ 0 なら付けない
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
    # 置き場所の右・上・外の向きと拡大率
    u, v, n = c.place.u, c.place.v, c.place.n
    s = c.place.scale[2]
    # 棒は右上の外へ斜めに出し、反対側の端は髪の中に隠れる
    length = c.p["length"] / 100 * s
    base = c.place.put(0, 0, 0)
    head = base + (u * 0.75 + v * 0.45 + n * 0.5).normalized() * (length * 0.55)
    tail = base - (head - base) * 0.8
    # 棒
    wire(c, "stick", [tail.lerp(head, i / 8) for i in range(9)], 0.0017 * s, c.color)
    # 先端の花 (形 4) と、中央の玉
    r = c.p["charm_size"] / 200 * s
    right = n.cross(v).normalized()
    charm(c, "kanzashi_flower", head, right, v, 4, r, c.color2)
    charm(c, "kanzashi_eye", head + right.cross(v).normalized() * (r * 0.35), right, v, 0, r * 0.28, c.color)
    # 花の下から下がり飾り
    kanzashi_dangles(c, head + Vector((0, 0, -r * 0.7)), right, r)


# {
#   "責務": {"kanzashi_dangles": "かんざしの下がり飾りを作る"},
#   "処理": ["本数だけ鎖を垂らして先に雫を付ける"],
#   "引数": {"c": "部品の情報", "top": "付け根", "right": "並べる向き", "r": "花の半径"},
#   "戻り値": []
# }
def kanzashi_dangles(c, top, right, r):
    # 下がりの本数
    n = int(round(c.p["strands"]))
    for i in range(n):
        # 横に等間隔で付け根を並べ、長さは1本おきに少し短くする
        a = top + right * ((i - (n - 1) / 2) * r * 0.55)
        end = a + Vector((0, 0, -c.p["drop"] / 100 * c.place.scale[1] * (1 - 0.15 * (i % 2))))
        # 鎖を垂らして先に雫 (形 3)
        chain_along(c, "dangle%d" % i, [a, end], 0.0038, 0.0004)
        charm(c, "dangle_drop%d" % i, end + Vector((0, 0, -0.005)), right, Vector((0, 0, 1)), 3, 0.0055, c.color2)


# ===== 部品一覧 =====
# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {
    "ピアス": ("pierce", pierce),
    "下がるイヤリング": ("earring", earring),
    "ネックレス": ("necklace", necklace),
    "鎖": ("chain", chain),
    "飾りのヘアピン": ("hairpin", hairpin),
    "かんざし": ("kanzashi", kanzashi),
}
# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {
    # 鎖とネックレス
    "輪の長さ": "link", "線の太さ": "thick", "輪の周長": "loop", "たるみ": "sag", "浮き": "gap", "ひも": "style",
    "下げ飾り": "charm", "下げ飾りの大きさ": "charm_size",
    # 帯の部品から借りる調整 (輪の掛け方)
    "巻く所": "region", "頭の向き": "head_mode", "頭の上の傾き": "tilt",
    # 耳の飾り
    "大きさ": "size", "耳飾りの大きさ": "size", "形": "style", "両耳": "pair", "下がる長さ": "drop",
    # 髪の飾り
    "長さ": "length", "棒の長さ": "length", "飾り": "charm", "飾りの大きさ": "charm_size", "花の大きさ": "charm_size",
    "下がりの本数": "strands", "下がりの長さ": "drop",
}
# 一覧表で「帯と同じ」と書いた調整の定義
BORROW = {key: B.BAND_PARAMS[key] for key in ("region", "head_mode", "tilt")}

PARTS = parts_from_settings("jewelry", BUILDERS, PARAM_KEYS, borrow=BORROW)
