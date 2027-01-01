# ===== このファイルの地図 =====
# 作る物: 猫耳フードのもこもこパーカーワンピース、袖先の毛の縁、肉球ミトン、ケープ、ぽんぽん、ポケット、ニーソ、靴ともこもこブーツ
# 呼ばれる順:
#   build
#     parka (→ fill_waist, join_hem → drop_below, front_trim → _front_edge)
#     → hem_ruffle → pockets (→ _pocket) → cuffs (→ fluffy_ring)
#     → mittens (→ _hand_size, _mitten_body, _mitten_pads)
#     → capelet (← cape_edge) → chest_poms → hood (→ _hood_rows, _hood_trim, _ear)
#     → (靴下と靴) → boot (左右)
# 関数の役割: 上から順に、身頃と裾、飾り、手、ケープ、フード、ブーツ
# C は _cute_parts、P は _outing_parts (同じフォルダの共通部品)

# 参考画像プリセット: 猫耳フードのもこもこパーカーワンピース、ポンポン、白ニーソ、もこもこブーツ。
import math, os, sys
import bmesh
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _outing_parts as P

NAME = "猫耳もこもこパーカーワンピ"
ORDER = 302
WHITE, ICE, BLUE, PINK = (249, 248, 254), (196, 216, 248), (148, 176, 232), (248, 196, 214)


# ===== 身頃と裾 =====
# {
#   "責務": {"parka": "ふわっとしたパーカーワンピースの身頃と裾を作る"},
#   "処理": ["太もも中ほどまでの裾を作る", "長いふくらみ袖の身頃を重ねる", "くびれを埋める", "境目をなくして一枚につなぐ", "前の合わせを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def parka(f):
    # 裾のスカートと身頃を作ってから、形を整えて前の縁を通す
    T.skirt(f, WHITE, length=0.29, waist_z=1.05, ease=0.012, flare=0.050, style="tight")
    body = T.top(f, WHITE, hem_z=0.93, sleeve=1.0, ease=0.026, collar="stand", neck=0.044, drape=0.2,
                 sleeve_loose=0.030, placket=False, stitch=(208, 212, 236), frill_color=ICE)
    fill_waist(f, body)
    join_hem(f, body)
    front_trim(f)
    return body


# {
#   "責務": {"fill_waist": "身頃のくびれを埋めて、胸の下から裾へまっすぐ落ちるゆったりした形にする"},
#   "処理": ["角度ごとに胸の下と下端の半径を測る", "二つを結ぶ線より内側の点を外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def fill_waist(f, body):
    # 身頃の当たり判定を作る。high は胸の下、low は裾の少し上の高さ
    tree = T.BVHTree.FromPolygons([v.co for v in body.data.vertices], [list(p.vertices)
        for p in body.data.polygons])
    high, low = f.z(1.165), min(v.co.z for v in body.data.vertices) + 0.012
    moves = []
    for v in body.data.vertices:
        # 範囲の中の点について、low と high の高さの表面を結んだ直線を求め、それより内側なら外へ出す
        out = Vector((v.co.x, v.co.y - f.cy, 0))
        if not low - 0.012 <= v.co.z < high or out.length < 1e-4:
            continue
        d = out.normalized()
        ends = [tree.ray_cast(Vector((0, f.cy, z)), d, 0.4)[0] for z in (low, high)]
        if None in ends:
            continue
        a, b = (math.hypot(p.x, p.y - f.cy) for p in ends)
        r = a + (b - a) * min(max((v.co.z - low) / (high - low), 0.0), 1.0)
        if r > out.length:
            moves.append((v, d * r))
    # 判定に使う形が崩れないよう、移動はまとめて最後に行う
    for v, p in moves:
        v.co.x, v.co.y = p.x, f.cy + p.y
    body.data.update()


# {
#   "責務": {"join_hem": "身頃の下端と裾の輪郭をそろえて、段差のない一枚の服にする"},
#   "処理": ["つなぐ高さの身頃の半径を測る", "裾の点をそこから裾へ向かう線より外へ広げる", "重なって隠れる面を消す", "身頃と裾の材質をそろえる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def join_hem(f, body):
    # join は身頃と裾をつなぐ高さ、bottom は裾の下端
    skirt = next(o for o in f.coll.objects if o.name == f.prefix + "_skirt")
    join = min(v.co.z for v in body.data.vertices) + 0.045
    bottom = min(v.co.z for v in skirt.data.vertices)
    tree = T.BVHTree.FromPolygons([v.co for v in body.data.vertices], [list(p.vertices)
        for p in body.data.polygons])
    for o in C.pick(f, "skirt", "hem"):
        # 裾の各点を、つなぐ高さの身頃の半径に合わせる。下ほど外へ広げる
        for v in o.data.vertices:
            out = Vector((v.co.x, v.co.y - f.cy, 0))
            if out.length < 1e-4:
                continue
            d = out.normalized()
            hit = tree.ray_cast(Vector((0, f.cy, join)), d, 0.4)[0]
            if hit is None:
                continue
            t = min(max((join - v.co.z) / (join - bottom), 0.0), 1.0)
            if t == 0.0:            # つなぐ高さより上の重なる帯は、身頃のわずかに内側へ置く
                r = (hit - Vector((0, f.cy, join))).length - 0.0008
            else:
                r = max(out.length, (hit - Vector((0, f.cy, join))).length + 0.028 * t)
            v.co.x, v.co.y = d.x * r, f.cy + d.y * r
        o.data.update()
        # 重なって不要になる面を、裾の上側と身頃の下側から消す
        P.drop_above(o, join + 0.006)
    drop_below(body, join - 0.004)
    # 身頃と裾を同じ無地にして、つなぎ目の色の差をなくす
    for o in [body, skirt]:
        for i in range(len(o.data.materials)):
            o.data.materials[i] = f.mat(WHITE)


# {
#   "責務": {"drop_below": "裾と重なって隠れる身頃の下の面を消す"},
#   "処理": ["指定の高さより下の面を消す"],
#   "引数": {"ob": "対象オブジェクト", "z": "この体の高さ (m)"},
#   "戻り値": []
# }
def drop_below(ob, z):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[p for p in bm.faces if p.calc_center_median().z < z])
    bm.to_mesh(ob.data)
    bm.free()


# ===== 前の合わせの飾り =====
# {
#   "責務": {"front_trim": "首元から裾まで、フリルの付いた二本の合わせの縁を通す"},
#   "処理": ["左右の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def front_trim(f):
    lay = T.layer(f, C.pick(f, "body", "skirt", "hem"))
    low = min(v.co.z for o in C.pick(f, "skirt") for v in o.data.vertices)
    for s in (1, -1):
        _front_edge(f, lay, s, f.z(1.345), low + 0.012)


# {
#   "責務": {"_front_edge": "合わせの縁を片側作る"},
#   "処理": ["下へ行くほど外へ開く線を服の前に沿わせる", "水色の編みひもを通す", "外側へひだのフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "点を服の外へ載せる関数", "s": "左右の向き", "top": "上端の高さ", "low": "下端の高さ"},
#   "戻り値": []
# }
def _front_edge(f, lay, s, top, low):
    # 49 点の道を服の表面に取る。下へ行くほど左右に開く
    path = []
    for k in range(49):
        t = k / 48
        path.append(lay(Vector((s * (0.011 + 0.048 * t * t), 0.3, top + (low - top) * t)), 0.0030))
    # 道に沿って青いひもと水色のフリルを付ける
    w = lambda p: f.skirt_weights(p)
    f.tube("front_braid", path, 0.0048, f.mat(BLUE), w, part="trim", hang=True, line=0.0003)
    f.frill("front_frill", path, [Vector((s, 0.12, 0))] * len(path), [Vector((0, 1, 0))] * len(path), 0.021,
            f.mat(ICE), w, closed=False, pleats=30, part="trim", hang=True)


# ===== 裾のフリルと毛の縁 =====
# {
#   "責務": {"hem_ruffle": "裾に水色のフリルを付ける"},
#   "処理": ["裾の高さの輪を求める", "波打つフリルと付け根の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hem_ruffle(f):
    # 裾の少し上を一周する点を取り、ギャザーの布のフリルと太い縫い目を付ける
    low = min(v.co.z for o in C.pick(f, "hem") for v in o.data.vertices)
    pts, outs = C.ring_on(f, C.pick(f, "hem", "skirt"), low + 0.012, 0.002)
    w = C.skirt_w(f)
    cloth = f.cloth(ICE, (("gather", 34, 0.0, 0.5, 0.6),), size=(1024, 128))
    C.ruffle(f, "hemfrill", pts, outs, 0.038, cloth, f.mat(WHITE), w, 24, spread=0.25)
    f.tube("hem_seam", [p + o * 0.0015 for p, o in zip(pts, outs)], 0.0050, f.mat(WHITE), w, closed=True,
           part="hem", hang=True, line=0.0004)


# {
#   "責務": {"fluffy_ring": "毛のようにでこぼこした厚い縁を一周させる"},
#   "処理": ["経路に沿って太さを揺らした管を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "一周する点列", "r": "太さ", "rgb": "色", "weights": "ウェイトの取り方", "part": "部品の分類"},
#   "戻り値": []
# }
def fluffy_ring(f, name, pts, r, rgb, weights, part):
    n = len(pts)
    # 輪を 96 点に取り直し、中心 center を求める
    pts = f.V.resample(pts, 96, True)
    n = len(pts)
    center = sum(pts, Vector()) / n
    along = (pts[1] - pts[0]).cross(pts[n // 4] - center).normalized()
    rows = []
    # 点ごとに、輪の外向き a と進行方向に直角な b を作り、16 角の断面を置く。bump で太さを乱して毛らしくする
    for i, p in enumerate(pts):
        tang = (pts[(i + 1) % n] - pts[i - 1]).normalized()
        a = (p - center).normalized()
        b = tang.cross(a).normalized()
        row = []
        for k in range(16):
            th = 2 * math.pi * k / 16
            bump = 1 + 0.10 * math.sin(i * 1.3 + th * 3) + 0.07 * math.sin(i * 2.9 - th * 5)
            row.append(p + (a * math.cos(th) + b * math.sin(th)) * r * bump)
        rows.append(row)
    # 最初の断面を末尾に足して、輪を閉じる
    rows.append(rows[0])
    f.grid(name, rows, f.mat(rgb), weights, 0.0007, part=part)


# ===== 袖先 =====
# {
#   "責務": {"cuffs": "袖先にもこもこのカフスを巻く"},
#   "処理": ["左右の袖先の断面を取る", "厚い縁を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cuffs(f):
    for s, side in ((1, "R"), (-1, "L")):
        sl = next((o for o in C.pick(f, "sleeve_" + side) if "_sleeve" in o.name), None)
        # 袖のオブジェクトが無い側は飛ばす
        if sl is None:
            continue
        # 袖の先の近くの頂点から中心 c と半径 r を求め、その輪に毛の縁を巻く
        end = max(v.co.x * s for v in sl.data.vertices) - 0.008
        near = [v.co for v in sl.data.vertices if abs(v.co.x * s - end) < 0.009]
        c = sum(near, Vector()) / len(near)
        r = sum(math.hypot(p.y - c.y, p.z - c.z) for p in near) / len(near)
        ring = [Vector((s * end, c.y + math.cos(a) * r, c.z + math.sin(a) * r))
                for a in (2 * math.pi * i / 32 for i in range(32))]
        fluffy_ring(f, "cuff_" + side, ring, 0.014, WHITE, "arm", "cuff_" + side)


# ===== 肉球ミトン =====
# {
#   "責務": {"mittens": "両手を包む大きな肉球ミトンと、手首に下がるぽんぽんを付ける"},
#   "処理": ["左右の手の大きさを測る", "ミトンの本体・親指・肉球・ぽんぽんを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def mittens(f):
    for s, side in ((1, "R"), (-1, "L")):
        # 手の大きさを測り、本体と肉球を作る。手の骨で動かす
        size = _hand_size(f, side, s)
        w = lambda p, side=side: {"J_Bip_%s_Hand" % side: 1.0}
        _mitten_body(f, side, s, size, w)
        _mitten_pads(f, side, s, size, w)
        wrist = size[0]
        # 手首の下に垂れるぽんぽん
        C.pom(f, "cuffpom_" + side, wrist + Vector((-s * 0.004, 0.032, -0.056)), 0.019, WHITE, weights=w)


# {
#   "責務": {"_hand_size": "曲げた指まで入る手の大きさを体の面から測る"},
#   "処理": ["手首より先の肌の点を集める", "親指を除いた幅と、指を曲げる分を足した厚みを出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "side": "R か L", "s": "左右の向き"},
#   "戻り値": ["手首の位置", "指先の少し先の点", "半分の幅 (m)", "半分の厚み (m)"]
# }
def _hand_size(f, side, s):
    # 手首の骨より先の体の頂点を集め、指の辺りの幅と厚みを測る
    bones = f.arm.data.bones
    wrist = bones["J_Bip_%s_Hand" % side].head_local.copy()
    hand = [v.co for v in f.body.data.vertices if v.co.x * s > wrist.x * s and abs(v.co.z - wrist.z) < 0.09]
    fingers = [p for p in hand if (p.x - wrist.x) * s > 0.085]
    ys, zs = [p.y for p in fingers], [p.z for p in hand]
    reach = max(p.x * s for p in hand)
    # 先端 tip と、少し余裕を足した半分の幅・厚みを返す
    tip = Vector((s * (reach + 0.016), (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2 - 0.012))
    return wrist, tip, (max(ys) - min(ys)) / 2 + 0.018, (max(zs) - min(zs)) / 2 + 0.022


# {
#   "責務": {"_mitten_body": "指先までを丸く包むミトンの本体と親指を作る"},
#   "処理": ["手首から指先の先まで楕円の輪を積んで閉じる", "親指の位置にふくらみを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "side": "R か L", "s": "左右の向き", "size": "手の大きさ", "w": "ウェイトを返す関数"},
#   "戻り値": []
# }
def _mitten_body(f, side, s, size, w):
    wrist, tip, wide, thick = size
    rows = []
    # 手首から指先まで 17 段。k は太さの割合で、最後の 3 割は丸く閉じる
    for j in range(17):
        t = j / 16
        # 手首は細く、指先まで太いまま丸く閉じる
        k = ((0.82 + 0.18 * math.sin(math.pi / 2 * min(t / 0.45, 1.0)))
             if t < 0.70 else math.sqrt(max(1 - ((t - 0.70) / 0.305) ** 2, 0.02)))
        c = wrist.lerp(tip, t) + Vector((-s * 0.030 * (1 - t) ** 3, 0, 0))
        rows.append([c + Vector((0, math.cos(a) * wide * k, math.sin(a) * thick * k))
                     for a in (2 * math.pi * i / 24 for i in range(24))])
    # 先端の輪の中心を足して、穴をふさぐ
    rows.append([sum(rows[-1], Vector()) / 24] * 24)
    f.grid("mitten_" + side, rows, f.mat(WHITE), w, 0.0006, part="cuff_" + side)
    # 親指は、骨の位置に玉を付ける
    thumb = f.arm.data.bones["J_Bip_%s_Thumb3" % side].head_local + Vector((0, 0.004, -0.006))
    C.pom(f, "mittenthumb_" + side, thumb, 0.027, WHITE, weights=w)


# {
#   "責務": {"_mitten_pads": "ミトンの甲に桃色の肉球を並べる"},
#   "処理": ["大きな一つと小さな三つを上の面に置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "side": "R か L", "s": "左右の向き", "size": "手の大きさ", "w": "ウェイトを返す関数"},
#   "戻り値": []
# }
def _mitten_pads(f, side, s, size, w):
    wrist, tip, wide, thick = size
    up = Vector((0, 0, 1))
    # (手首からの割合, 横のずれ, 大きさ): 大きい丸 1 つと指の丸 3 つ
    for t, dy, r in ((0.42, 0.0, 0.016), (0.70, -0.45, 0.007), (0.77, 0.0, 0.007), (0.70, 0.45, 0.007)):
        p = wrist.lerp(tip, t) + Vector((0, dy * wide, thick * math.sqrt(1 - dy * dy) * 0.98))
        f.button("mittenpad_" + side, p, up, r, f.mat(PINK), w, part="cuff_" + side)


# ===== ケープ =====
# {
#   "責務": {"cape_edge": "ケープの縁から内側への距離を返す"},
#   "処理": ["前は少し開き、前後は丸い裾、肩の先で終える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def cape_edge(f, p):
    x, z = abs(p.x), p.z
    # 下の線、左右の端、前の開きの 3 つの条件のうち、いちばん厳しい値を返す
    low = f.z(1.255) + 1.6 * max(0.0, x - 0.08) ** 1.5
    gap = x - 0.004 - 0.16 * max(0.0, f.z(1.34) - z) if p.y > f.neck_y else 1.0
    return min(z - low, 0.175 - x, gap)


# {
#   "責務": {"capelet": "肩をおおう水色の短い一枚のケープを重ねる"},
#   "処理": ["身頃の面を写してケープの形に切り抜き、縁を白い面にする", "小さなリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def capelet(f, body):
    # 胸の谷を先に渡してから、身頃の面をケープの形に切り抜く。縁は白、内側は水色
    T.bridge_chest([body], f.z(1.19), f.z(1.32), f.cy)
    inside = lambda p: cape_edge(f, p)
    bands = ((0.0, 0.010, f.mat(WHITE)), (0.010, 1.0, f.mat(ICE)))
    P.shell_patch(f, "capelet", [body], inside, 0.002, bands)
    # 左右の前に小さなリボン
    for s in (1, -1):
        C.bow_on(f, body, "cape_bow", s * 0.052, 1.292, 0.020, BLUE, gap=0.008, tail=0.9)


# ===== 胸のぽんぽんとポケット =====
# {
#   "責務": {"chest_poms": "胸に垂れる二本のひもとぽんぽんを付ける"},
#   "処理": ["左右のひもを身頃に沿わせる", "先にぽんぽんを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def chest_poms(f):
    lay = T.layer(f, C.pick(f, "body", "collar", "trim"))
    # 左右で長さの違うひもを服の表面に垂らし、先にぽんぽんを付ける
    for s, low in ((1, 1.150), (-1, 1.170)):
        pts = [lay(Vector((s * (0.018 + 0.030 * t), 0.3, f.z(1.335) + (f.z(low) - f.z(1.335)) * t)), 0.012)
               for t in (i / 10 for i in range(11))]
        f.tube("pomcord", pts, 0.0028, f.mat(WHITE), "torso", part="other")
        C.pom(f, "chestpom", pts[-1] + Vector((0, 0.010, -0.012)), 0.020, WHITE)


# {
#   "責務": {"pockets": "お腹の左右に水色の縁とフリルが付いた丸いポケットを作る"},
#   "処理": ["左右に貼りポケットを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def pockets(f):
    lay = T.layer(f, C.pick(f, "body", "skirt", "hem"))
    # 左右に 1 つずつ
    for s, name in ((1, "pocket_R"), (-1, "pocket_L")):
        _pocket(f, lay, name, s * 0.090, f.z(1.015), f.z(0.945))


# {
#   "責務": {"_pocket": "下が丸いポケットを片側作る"},
#   "処理": ["ふくらんだ面を服の前に載せる", "外周に縁を通す", "口にフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "点を服の外へ載せる関数", "name": "部品名", "x": "左右の位置", "top": "口の高さ", "low": "底の高さ"},
#   "戻り値": []
# }
def _pocket(f, lay, name, x, top, low):
    rows = []
    # 8 段。下の方は幅を狭めて丸くし、中ほどを浮かせる
    for j in range(8):
        t = j / 7
        half = 0.033 * (1 - max(0.0, t - 0.45) ** 2 * 2.2)
        rows.append([lay(Vector((x + half * u, 0.3, top + (low - top) * t)),
                         0.0045 + 0.007 * (1 - u * u) * math.sin(math.pi * (0.1 + 0.8 * t)))
                     for u in (i / 5 - 1 for i in range(11))])
    w = lambda p: f.skirt_weights(p)
    f.grid(name, rows, f.mat(WHITE), w, 0.0006, loop=False, part="trim", hang=True)
    # 左と下と右の縁をつないで管にし、上の口にフリルを付ける
    edge = [r[0] for r in rows] + rows[-1][1:] + [r[-1] for r in rows[-2::-1]]
    f.tube(name + "_edge", edge, 0.0030, f.mat(BLUE), w, part="trim", hang=True, line=0.0003)
    f.frill(name + "_frill", rows[0], [Vector((0, 0.35, -1)).normalized()] * 11, [Vector((0, 1, 0))] * 11, 0.020,
            f.mat(ICE), w, closed=False, pleats=10, part="trim", hang=True)


# ===== フード =====
# {
#   "責務": {"hood": "頭にかぶった猫耳フードを作る"},
#   "処理": ["髪の外側を測って殻を作る", "顔の開きに水色の編み縁を付ける", "耳と飾りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hood(f):
    # 頭の大きさからフードの格子を作る
    c, radius = T.head_frame(f)
    rows = _hood_rows(f, c, radius)
    # 高い所は頭の骨、低い所は胴の重みで動かす
    w = lambda p: T.HEADW if p.z > f.z(1.47) else f.weights_at(p, "torso")
    m = f.cloth(ICE, (("grad", 0.55, 1.0, T.shade_of(ICE), 0.25),), size=(512, 512))
    f.grid("hood", rows, m, w, 0.001, loop=False, part="hood")
    # 顔の開きの縁と、左右の耳
    _hood_trim(f, c, rows[0], w)
    for s in (1, -1):
        _ear(f, c, radius, s, size=1.36)


# {
#   "責務": {"_hood_rows": "顔を開けたフードの格子を作る"},
#   "処理": ["正面の軸からの角度ごとに髪の外側を測る", "半径をならす", "首より下へ出ないようにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "radius": "髪の外側を返す関数"},
#   "戻り値": {"rows": "開きから後ろへ向かう点の列 (各列は下端の左から頭頂を通り右へ)"}
# }
def _hood_rows(f, c, radius):
    n, k = 57, 17
    dirs, R = [], []
    for j in range(k):
        # phi は前から後ろへの角度。gap_angle は下の開き (顔) で、後ろほど閉じる
        phi = math.radians(58) + math.radians(121.5) * j / (k - 1)
        # 顔まわりの下は開け、後ろへ行くほど閉じる (後ろに角が出ない)
        gap_angle = math.radians(44) * (1 - T.smooth01(j / (k - 1) * 1.25))
        angles = [-math.pi + gap_angle + 2 * (math.pi - gap_angle) * i / (n - 1) for i in range(n)]
        row = [Vector((math.sin(phi) * math.sin(a), math.cos(phi), math.sin(phi) * math.cos(a))) for a in angles]
        dirs.append(row)
        # 上と後ろはふくらませて丸いフードにする
        # 髪より外の半径にし、上と後ろはふくらませる
        R.append([max(radius(d, 0.0) + 0.014, 0.122) + 0.016 * max(d.z, 0.0) + 0.010 * max(-d.y, 0.0)
                  for d in row])
    # 隣との平均で 4 回ならす (1 回に下げるのは 4mm まで)
    for _ in range(4):
        R = [[max(R[j][i] - 0.004, (R[max(j - 1, 0)][i] + R[min(j + 1, k - 1)][i] + R[j][max(i - 1, 0)]
                                    + R[j][min(i + 1, n - 1)]) / 4) for i in range(n)] for j in range(k)]
    rows = []
    for j in range(k):
        row = []
        for i, d in enumerate(dirs[j]):
            # 点にする。首より下へは行かないように高さを制限する
            p = c + d * R[j][i]
            p.z = max(p.z, f.z(1.412) + 0.014 * (j / k))
            row.append(p)
        rows.append(row)
    return rows


# {
#   "責務": {"_hood_trim": "顔の開きに沿う二重の編み縁とぽんぽんを付ける"},
#   "処理": ["より合わせた二本の管を通す", "両端にぽんぽんを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "edge": "開きの点列", "w": "ウェイトを返す関数"},
#   "戻り値": []
# }
def _hood_trim(f, c, edge, w):
    # 縁を 200 点に取り直し、位相をずらした 2 本の管をねじるように通す
    pts = f.V.resample(edge, 200)
    for phase, rgb in ((0.0, WHITE), (math.pi, (226, 234, 252))):
        twisted = []
        for i, p in enumerate(pts):
            out = (p - c).normalized()
            twisted.append(p + out * (0.004 + 0.0045 * math.sin(i * 0.33 + phase))
                           + Vector((0, 0.0045 * math.cos(i * 0.33 + phase), 0)))
        f.tube("hood_braid", twisted, 0.0090, f.mat(rgb), w, part="hood", line=0.0005)
    # 両端にぽんぽん
    for end in (pts[0], pts[-1]):
        C.pom(f, "hoodpom", end + Vector((0, 0.034, -0.014)), 0.024, WHITE, weights=lambda p: T.HEADW)


# {
#   "責務": {"_ear": "フードの上の猫耳を片側作る"},
#   "処理": ["根元から先へすぼめる", "前の面に桃色の内側を重ねる", "根元に水色のリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "頭の中心", "radius": "髪の外側を返す関数", "s": "左右の向き", "size": "耳の大きさの倍率"},
#   "戻り値": []
# }
def _ear(f, c, radius, s, size=1.0):
    # 頭の上の左右の方向 d と、耳の根元 base を決める
    d = Vector((s * 0.60, -0.02, 0.80)).normalized()
    # 大きい耳はふくらませたフードの面に根元を合わせる
    lift = 0.022 if size > 1.0 else 0.0
    base = c + d * (max(radius(d, 0.0) + 0.011, 0.118) - 0.012 + lift)
    # 耳の横向き side と、前向き front を作る
    side = d.cross(Vector((0, 1, 0))).normalized()
    front = side.cross(d).normalized()
    if front.y < 0:
        front = -front
    w = lambda p: T.HEADW
    rows = []
    # 先へ細くなる 9 段の輪で耳を作る
    for j in range(9):
        t = j / 8
        half, deep = size * 0.045 * (1 - t ** 1.4) + 0.002, 0.020 * (1 - t) + 0.002
        rows.append([base + d * (size * 0.076 * t) + side * (half * math.cos(a)) + front * (deep * math.sin(a))
                     for a in (2 * math.pi * i / 24 for i in range(24))])
    f.grid("ear", rows, f.mat(ICE), w, 0.001, part="hood")
    # 内側の桃色の面を少し前に張り、根元にリボンを付ける
    inner = [[base + d * (size * (0.012 + 0.040 * t)) + side * (size * 0.022 * (1 - t) * v)
              + front * (0.020 * (1 - 0.012 / 0.066 - t * 0.6) + 0.0035) for v in (-1, -0.5, 0, 0.5, 1)]
             for t in (j / 6 for j in range(7))]
    f.grid("ear_inner", inner, f.mat(PINK), w, 0.0005, loop=False, part="hood")
    T.bow(f, "earbow", base + front * 0.030 + d * 0.008 * size, 0.026 * size, BLUE, normal=tuple(front),
          tail=0.0, weights=w)


# ===== ブーツ =====
# {
#   "責務": {"boot": "毛の縁とぽんぽんの付いたもこもこブーツの筒を片脚に作る"},
#   "処理": ["足首まわりにふくらんだ筒を作る", "はき口に毛の縁を巻く", "前にぽんぽんを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き"},
#   "戻り値": []
# }
def boot(f, s):
    side = "R" if s > 0 else "L"
    z0, z1 = f.z(0.215), f.z(0.072)
    rows = []
    # 17 段。puff はふくらみ、fold は足首寄りの折りじわ
    for j in range(17):
        t = j / 16
        puff = 0.011 + 0.010 * math.sin(math.pi * min(t * 0.9, 1.0))
        fold = 0.0035 * math.exp(-((t - 0.78) / 0.07) ** 2) - 0.0030 * math.exp(-((t - 0.66) / 0.06) ** 2)
        rows.append(P.leg_ring(f, s, z0 + (z1 - z0) * t, lambda a: puff + fold * (1 + 0.5 * math.sin(a * 3 + s))))
    # 脚の重みで動かして筒を張り、はき口に毛の縁を付ける
    w = lambda p: f.weights_at(p, side)
    m = f.cloth(ICE, (("grad", 0.2, 1.0, T.shade_of(ICE), 0.3),), size=(256, 256))
    f.grid("boot_" + side, rows, m, w, 0.001, part="shoes_" + side)
    fluffy_ring(f, "bootfur_" + side, rows[0], 0.012, WHITE, w, "shoes_" + side)
    # 前にひも 2 本と、その先のぽんぽん
    front = max(rows[3], key=lambda p: p.y)
    for dx in (-0.018, 0.018):
        tie = [front + Vector((0, 0.006, 0)), front + Vector((dx, 0.012, -0.030))]
        f.tube("boot_cord_" + side, tie, 0.0022, f.mat(WHITE), w, part="shoes_" + side)
        C.pom(f, "bootpom_" + side, tie[-1] + Vector((0, 0.004, -0.008)), 0.012, WHITE, weights=w)


# ===== 組み立て =====
# {
#   "責務": {"build": "猫耳パーカーワンピースを組み立てる"},
#   "処理": ["身頃と裾フリル", "袖口とミトンとケープと飾り", "フード", "ニーソとブーツ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃と裾 → 飾りと手 → ケープとフード
    body = parka(f)
    hem_ruffle(f)
    pockets(f)
    cuffs(f)
    mittens(f)
    capelet(f, body)
    chest_poms(f)
    hood(f)
    # 靴下と靴を作ってから、ブーツの筒を重ねる。最後に輪郭線を細くする
    T.socks(f, color=(252, 251, 255), top_z=0.69, band=(232, 232, 246))
    T.shoes(f, color=ICE, sole_color=WHITE, style="sneaker", accent=WHITE, sole_h=0.026)
    for s in (1, -1):
        boot(f, s)
    P.thin_lines(f)
