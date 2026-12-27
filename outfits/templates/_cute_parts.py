# かわいい衣装で共通に使う部品 (段フリル、帯、縁取り、ボタン、ポケット、玉飾り、袖口など)。
# ファイル名が _ で始まるので衣装の一覧には出ない。
import math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import outfit_templates as T


# {
#   "責務": {"pick": "衣装の中から指定の部品のオブジェクトを集める"},
#   "処理": ["part 属性が一致するものを選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "parts": "部品名の列"},
#   "戻り値": {"objs": "一致したオブジェクトの列"}
# }
def pick(f, *parts):
    return [o for o in f.coll.objects if o.get("part") in parts]


# {
#   "責務": {"skirt_w": "スカート用のウェイト関数を返す"},
#   "処理": ["Fit.skirt_weights を包む"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"fn": "座標から骨の重みを返す関数"}
# }
def skirt_w(f):
    return lambda p: f.skirt_weights(p)


# {
#   "責務": {"ring_on": "服の表面を高さ z で一周する点列を求める"},
#   "処理": ["対象の面をまとめて当たり判定を作る", "外側から中心へ光線を飛ばす", "外れた方向は直前の距離を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "対象オブジェクトの列", "z": "高さ (この体の m)", "gap": "面から浮かせる距離", "n": "分割数"},
#   "戻り値": {"pts": "一周する点列", "outs": "各点の外向き"}
# }
def ring_on(f, obs, z, gap=0.004, n=96):
    lay_v, lay_p = [], []
    for o in obs:
        b = len(lay_v)
        lay_v += [v.co.copy() for v in o.data.vertices]
        lay_p += [[b + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(lay_v, lay_p)
    c = Vector((0, f.cy, z))
    outs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    radii = [f._ray(tree, c, d, 0.6) for d in outs]
    last = next((r for r in radii if r), 0.12)
    pts = []
    for d, r in zip(outs, radii):
        last = r or last
        pts.append(c + d * (last + gap))
    return pts, outs


# {
#   "責務": {"ruffle": "波打つ厚みのあるフリルを一周させる"},
#   "処理": ["付け根の輪を細かくする", "下ほど深く前後に波打たせる", "裾に縁取りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "付け根の輪の点列", "outs": "外向きの列", "width": "丈", "m": "材質", "edge": "裾の縁の材質", "weights": "ウェイトの取り方", "waves": "波の数", "spread": "外への開き"},
#   "戻り値": []
# }
def ruffle(f, name, pts, outs, width, m, edge, weights, waves, spread=0.36):
    n = waves * 10
    P, O = f.V.resample(pts, n, True), f.V.resample(outs, n, True)
    rows = []
    for j in range(7):
        t = j / 6
        row = []
        for i in range(n):
            ph = 2 * math.pi * i / 10 + 0.9 * math.sin(2 * math.pi * i / n * 5)
            o = O[i].normalized()
            out = width * spread * t + 0.0105 * t ** 0.8 * math.sin(ph)
            drop = width * t * (1 + 0.07 * math.cos(ph) * t)
            row.append(P[i] + o * out + Vector((0, 0, -drop)))
        rows.append(row)
    f.grid(name, rows, m, weights, 0.0007, part="hem", hang=True)
    f.tube(name + "_edge", rows[-1], 0.0022, edge, weights, closed=True, part="hem", hang=True, line=0.0003)


# {
#   "責務": {"tier": "スカートの表面に垂れるフリルを一段付ける"},
#   "処理": ["表面を一周する位置を求める", "波打つフリルを作る", "付け根に縫い代の細い縁を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名の接頭辞", "z": "付け根の高さ (基準の体の m)", "width": "丈", "rgb": "布の色", "gap": "表面から浮かせる距離", "waves": "波の数", "seam": "付け根の縁の色", "trim": "裾の縁の色"},
#   "戻り値": []
# }
def tier(f, name, z, width, rgb, gap, waves, seam, trim):
    pts, outs = ring_on(f, pick(f, "skirt", "hem"), f.z(z), gap)
    w = skirt_w(f)
    cloth = f.cloth(rgb, (("gather", 40, 0.0, 0.55, 0.7), ("grad", 0.5, 0.0, T.shade_of(rgb), 0.3),
                          ("hline", 0.86, 0.015, T.light_of(rgb), 160)), size=(1024, 256))
    ruffle(f, name, pts, outs, width, cloth, f.mat(trim), w, waves)
    f.tube(name + "_seam", [p + o * 0.002 for p, o in zip(pts, outs)], 0.0036, f.mat(seam), w, closed=True,
           part="hem", hang=True, line=0.0004)


# {
#   "責務": {"band": "服の上に重ねる厚みのある帯を一周させる"},
#   "処理": ["4 つの高さで表面を測る", "中ほどを膨らませた帯を張る", "上下に縁取りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "obs": "下に着ているオブジェクトの列", "z0": "下端 (基準の体の m)", "z1": "上端", "rgb": "帯の色", "edge": "縁の色", "gap": "浮かせる距離", "weights": "ウェイトの取り方", "stitch": "点線の色"},
#   "戻り値": {"rows": "下から順の輪の列"}
# }
def band(f, name, obs, z0, z1, rgb, edge=None, gap=0.007, weights="torso", stitch=None):
    rows = []
    for t, extra in ((0.0, -0.002), (0.18, 0.002), (0.82, 0.002), (1.0, -0.002)):
        rows.append(ring_on(f, obs, f.z(z0 + (z1 - z0) * t), gap + extra)[0])
    st = stitch or T.light_of(rgb)
    m = f.cloth(rgb, (("grad", 0.4, 0.0, T.shade_of(rgb), 0.5), ("hline", 0.2, 0.016, st, 90),
                      ("hline", 0.8, 0.016, st, 90)), size=(1024, 128))
    f.grid(name, rows, m, weights, 0.0007, part="sash")
    for r in (rows[0], rows[-1]):
        f.tube(name + "_edge", r, 0.0022, f.mat(edge or T.shade_of(rgb, 0.6)), weights, closed=True,
               part="sash", line=0.0004)
    return rows


# {
#   "責務": {"lift": "飾りが服にめり込まないように面の外へ持ち上げる"},
#   "処理": ["各頂点の真下の布の位置を調べる", "内側にある頂点を外へ出す"],
#   "引数": {"ob": "下の布", "objs": "持ち上げる飾りの列", "front": "前側か", "gap": "最低限の浮き"},
#   "戻り値": []
# }
def lift(ob, objs, front=True, gap=0.004):
    tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    s = 1 if front else -1
    for o in objs:
        for v in o.data.vertices:
            h = tree.ray_cast(Vector((v.co.x, 0.7 * s, v.co.z)), Vector((0, -s, 0)))
            if h[0] is not None and (v.co.y - h[0].y) * s < gap:
                v.co.y = h[0].y + gap * s
        o.data.update()


# {
#   "責務": {"bow_on": "服の表面の指定位置にリボンを結ぶ"},
#   "処理": ["前か後ろから表面を探す", "リボンを作る", "布にめり込んだ所を持ち上げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "付ける先のオブジェクト", "name": "部品名", "x": "左右位置", "z": "高さ (基準の体の m)", "width": "幅", "rgb": "色", "front": "前側か", "gap": "浮かせる距離", "tail": "垂れの長さ", "knot": "中心のハートの色", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def bow_on(f, ob, name, x, z, width, rgb, front=True, gap=0.010, tail=1.3, knot=None, weights="torso"):
    p = f.surface(ob, x, f.z(z), front=front, gap=gap)
    if p:
        before = set(f.coll.objects)
        T.bow(f, name, p, width, rgb, normal=(0, 1 if front else -1, 0.1), tail=tail, knot=knot, weights=weights)
        lift(ob, [o for o in f.coll.objects if o not in before], front)


# {
#   "責務": {"buttons": "服の前面に縦に並ぶボタンを付ける"},
#   "処理": ["高さごとに表面を探してボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "付ける先", "x": "左右位置", "zs": "高さ (基準の体の m) の列", "r": "半径", "rgb": "色", "gap": "浮かせる距離", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def buttons(f, ob, x, zs, r, rgb, gap=0.006, weights="torso"):
    m = f.mat(rgb, gloss=0.8)
    for z in zs:
        p = f.surface(ob, x, f.z(z), gap=gap)
        if p:
            f.button("button", p, Vector((0, 1, 0)), r, m, weights)


# {
#   "責務": {"pocket": "厚みのある丸底の貼りポケットを付ける"},
#   "処理": ["表面に沿う格子を作り中央を膨らませる", "周りに縫い目の縁を付ける", "はき口に折り返しを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "付ける先", "name": "部品名", "x": "中心の左右位置", "z": "上端 (基準の体の m)", "w": "幅", "h": "高さ", "rgb": "布の色", "edge": "縁の色", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def pocket(f, ob, name, x, z, w, h, rgb, edge, weights="torso"):
    rows = []
    for j in range(8):
        t = j / 7
        half = w / 2 * (1 - 1.6 * max(0.0, t - 0.55) ** 2)
        row = []
        for i in range(11):
            u = i / 5 - 1
            bulge = 0.006 * (1 - u * u) * math.sin(math.pi * min(t * 0.9, 1.0)) + 0.0035
            p = f.surface(ob, x + half * u, f.z(z) - h * t, gap=bulge)
            if p is None:
                return
            row.append(p)
        rows.append(row)
    f.grid(name, rows, f.cloth(rgb, (("grad", 0.0, 1.0, T.shade_of(rgb), 0.45), ("hline", 0.86, 0.02, edge, 30)),
                               size=(256, 256)), weights, 0.0007, loop=False, part="body")
    ring = rows[0] + [r[-1] for r in rows[1:]] + rows[-1][::-1][1:] + [r[0] for r in rows[::-1][1:]]
    f.tube(name + "_edge", ring, 0.0022, f.mat(edge), weights, part="body", line=0.0003)
    f.tube(name + "_mouth", [p + Vector((0, 0.003, 0)) for p in rows[0]], 0.0042, f.mat(edge), weights, part="body")


# {
#   "責務": {"pom": "丸い玉飾り (ぽんぽん) を作る"},
#   "処理": ["表面を少し波打たせた球を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "r": "半径", "rgb": "色", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def pom(f, name, c, r, rgb, weights="torso"):
    rows = []
    for j in range(9):
        e = -math.pi / 2 + math.pi * j / 8
        rows.append([c + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
                     * r * (1 + 0.07 * math.sin(a * 7 + j * 2.3))
                     for a in (2 * math.pi * i / 20 for i in range(20))])
    f.grid(name, rows, f.mat(rgb), weights, 0.0007, part="other")


# {
#   "責務": {"sleeve_band": "袖の指定位置にゴム帯とフリルの袖口を重ねる"},
#   "処理": ["左右の袖の断面を取る", "帯を一周させる", "指定があれば先にフリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "x": "肩からの位置 (基準の体の m、None なら袖の先)", "rgb": "帯の色", "frill": "フリルの色 (None なら無し)", "width": "フリルの丈"},
#   "戻り値": []
# }
def sleeve_band(f, x, rgb, frill=None, width=0.024):
    for s, side in ((1, "R"), (-1, "L")):
        sl = next((o for o in f.coll.objects if o.get("part") == "sleeve_" + side and "_sleeve" in o.name), None)
        if sl is None:
            continue
        end = max(v.co.x * s for v in sl.data.vertices) - 0.004 if x is None else f.x(x)
        near = [v.co for v in sl.data.vertices if abs(v.co.x * s - end) < 0.008]
        if len(near) < 8:
            continue
        c = sum(near, Vector()) / len(near)
        pts = sorted(near, key=lambda p: math.atan2(p.y - c.y, p.z - c.z))
        radial = [Vector((0, p.y - c.y, p.z - c.z)).normalized() for p in pts]
        ring = [Vector((s * end, p.y, p.z)) + d * 0.003 for p, d in zip(pts, radial)]
        f.tube("armband_" + side, ring, 0.0055, f.mat(rgb), "arm", closed=True, part="cuff_" + side)
        if frill:
            f.frill("armfrill_" + side, ring, [d * 0.5 + Vector((s, 0, 0)) for d in radial], radial, width,
                    f.mat(frill), "arm", pleats=16, part="cuff_" + side)


# {
#   "責務": {"drape": "肩では上から、胸と背中では前後から布に沿わせる関数を作る"},
#   "処理": ["下の服の当たり判定を作る", "高さに応じて光線の向きを選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "下に着ているオブジェクトの列"},
#   "戻り値": {"put": "(点, 浮き) を受けて布の上の点を返す関数"}
# }
def drape(f, obs):
    verts, polys = [], []
    for o in obs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(verts, polys)
    near = T.layer(f, obs)

    # {
    #   "責務": {"put": "指定の点を布の外側へ移す"},
    #   "処理": ["肩より上は真上から、下は前後から当てる", "外れたら一番近い面に置く"],
    #   "引数": {"p": "置きたい点", "gap": "浮かせる距離"},
    #   "戻り値": {"point": "布の上の点"}
    # }
    def put(p, gap):
        s = 1 if p.y > f.neck_y else -1
        if p.z > f.z(1.335):
            h = tree.ray_cast(Vector((p.x, p.y, f.z(1.55))), Vector((0, 0, -1)))
            if h[0] is not None and h[0].z > f.z(1.30):
                return h[0] + Vector((0, 0, gap))
        h = tree.ray_cast(Vector((p.x, 0.7 * s, p.z)), Vector((0, -s, 0)))
        return near(p, gap) if h[0] is None else h[0] + Vector((0, gap * s, 0))

    return put


# {
#   "責務": {"sailor_collar": "身頃に浮かせて重ねる大きなセーラー襟を作る"},
#   "処理": ["首から胸元と背中への内外の線を取る", "間を細かい格子で埋めて布から浮かせる", "外周を縁取り、内側に線を二本通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃", "rgb": "襟の色", "line": "線の色"},
#   "戻り値": []
# }
def sailor_collar(f, body, rgb, line):
    lay = drape(f, [body])
    z, ny = f.z, f.neck_y
    for s in (1, -1):
        inner = [(0.000, 0.3, z(1.235)), (0.020, 0.3, z(1.30)), (0.034, 0.3, z(1.355)), (0.046, ny + 0.02, z(1.41)),
                 (0.040, ny - 0.05, z(1.41)), (0.000, -0.3, z(1.385))]
        outer = [(0.008, 0.3, z(1.215)), (0.070, 0.3, z(1.275)), (0.100, 0.02, z(1.43)), (0.105, f.neck_y - 0.02, z(1.43)),
                 (0.100, -0.3, z(1.270)), (0.000, -0.3, z(1.245))]
        dense = lambda pts: f.V.resample([Vector((s * x, y, h)) for x, y, h in pts], 60)
        a, b = dense(inner), dense(outer)
        rows = [[lay(p.lerp(q, j / 14), 0.0095 + 0.004 * j / 14) for p, q in zip(a, b)] for j in range(15)]
        f.grid("sailor", rows, f.cloth(rgb, (("grad", 0.5, 0.0, T.shade_of(rgb), 0.35),), size=(256, 256)),
               "torso", 0.0009, loop=False, part="collar")
        f.tube("sailor_edge", rows[-1], 0.0026, f.mat(line), "torso", part="collar", line=0.0003)
        for j in (9, 11):
            lifted = [lay(p.lerp(q, j / 14), 0.0125 + 0.004 * j / 14) for p, q in zip(a, b)]
            f.tube("sailor_line", lifted, 0.0017, f.mat(line), "torso", part="collar", line=0)
