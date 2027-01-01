# 和風メイド服の共通部品: 布の材質、丸いフリル、布を垂らす処理、接触影の焼き込み。
"""wamaid_pink.py が使う部品。衣装の一覧には出ない (ファイル名が _ で始まる)。"""
#
# 【このファイルの地図】和風メイド服の共通部品。上から順に次のまとまり。
#   材質       … fabric (質感は下の FABRICS 表)、two_tone
#   点と当たり判定 … smooth_points、surface_tree、outside、flat_line
#   フリル     … ruffle (格子の点は ruffle_rows)
#   接触影     … bake_contact_shade が呼び口 (中で surface_tree、occlusion、raster、shaded_copy。hemisphere は occlusion が使う)
#   重なり直し … stay_over、push_over
import math
import random

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T

# 布の種類ごとの質感: 影の色、明暗の切り替え位置、つや、接触影に掛ける色
FABRICS = {
    "kimono": {"shadow": (0.80, 0.56, 0.74), "lit": (0.12, 0.42), "gloss": 0.0, "tint": (0.76, 0.54, 0.70)},
    "cotton": {"shadow": (0.76, 0.76, 0.93), "lit": (0.08, 0.40), "gloss": 0.0, "tint": (0.76, 0.76, 0.91)},
    "satin": {"shadow": (0.52, 0.46, 0.62), "lit": (0.05, 0.30), "gloss": 0.16, "tint": (0.55, 0.50, 0.66)},
}


# ===== 材質と点の道具 =====

# {
#   "責務": {"fabric": "布の種類に合った質感の材質を返す"},
#   "処理": ["縫い目やしわを描いた画像を作る", "同じ材質が無ければ作る", "接触影の色を覚える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "kind": "FABRICS の種類名", "rgb": "地の色", "ops": "塗り指示の列", "size": "画像の大きさ"},
#   "戻り値": {"m": "材質"}
# }
def fabric(f, kind, rgb, ops=(), size=(512, 512)):
    spec = FABRICS[kind]
    # 模様の画像を作り、材質がまだ無ければアニメ塗りで作る
    img = T.paint(tuple(rgb), tuple(ops), size)
    name = "%s_%s_%s" % (f.prefix, kind, img.name)
    m = bpy.data.materials.get(name)
    if not m:
        m = f.V.toon(name, img, shadow=spec["shadow"], lit_range=spec["lit"], gloss=spec["gloss"])
        T.soft_steps(m)
    m["wm_tint"] = spec["tint"]
    return m


# {
#   "責務": {"smooth_points": "点列の凹凸をならす"},
#   "処理": ["両隣との平均を繰り返す (開いた列は両端を動かさない)"],
#   "引数": {"pts": "点の列", "times": "繰り返し回数", "closed": "一周する列か"},
#   "戻り値": {"pts": "ならした点の列"}
# }
def smooth_points(pts, times, closed=False):
    pts = list(pts)
    n = len(pts)
    for _ in range(times):
        # 隣との重み付き平均を繰り返す。開いた線は両端を固定する
        new = [(pts[i - 1] + pts[i] * 2 + pts[(i + 1) % n]) / 4 for i in range(n)]
        if not closed:
            new[0], new[-1] = pts[0], pts[-1]
        pts = new
    return pts


# {
#   "責務": {"surface_tree": "複数の服の面をまとめた当たり判定を作る"},
#   "処理": ["頂点と面をつなげて BVH 木にする"],
#   "引数": {"obs": "対象オブジェクトの列"},
#   "戻り値": {"tree": "BVH 木"}
# }
def surface_tree(obs):
    verts, polys = [], []
    for o in obs:
        # 全部の頂点と面を 1 つにまとめる
        base = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[base + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


# {
#   "責務": {"outside": "点が服の内側に沈んでいたら外へ出す"},
#   "処理": ["胴の軸から水平に服の表面を測る", "足りない分だけ半径を広げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の BVH 木", "p": "点", "gap": "浮かせる距離"},
#   "戻り値": {"point": "外へ出した点"}
# }
def outside(f, tree, p, gap):
    center = Vector((0, f.cy, p.z))
    d = p - center
    r = d.length
    if r < 1e-6:
        return p
    # 中心軸から同じ向きに光線を飛ばし、面より内側なら外へ出す
    d /= r
    hit = f._ray(tree, center, d, 0.6)
    return p if hit is None or r >= hit + gap else center + d * (hit + gap)


# {
#   "責務": {"flat_line": "道に沿った細い線を、厚みの無い1枚の帯で作る"},
#   "処理": ["面の外向きと道の向きから幅の向きを出す", "0.4mm 浮かせて張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "道", "width": "幅", "m": "材質", "weights": "ウェイトの取り方", "outward": "点の外向きを返す関数", "part": "部品の分類", "closed": "一周するか"},
#   "戻り値": []
# }
def flat_line(f, name, pts, width, m, weights, outward, part, closed=False):
    pts = list(pts) + ([pts[0]] if closed else [])
    rows = []
    for i, p in enumerate(pts):
        # 各点で道の向きと面の外向きから横の向きを出し、2 列にする
        tangent = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        n = outward(p)
        side = n.cross(tangent).normalized() * (width / 2)
        rows.append([p + n * 0.0004 - side, p + n * 0.0004 + side])
    f.grid(name, rows, m, weights, 0, loop=False, part=part)


# {
#   "責務": {"two_tone": "1枚の布の裏側だけ色を濃くした材質を返す"},
#   "処理": ["材質を複製する", "裏を向いた面では画像の色に濃さを掛ける"],
#   "引数": {"m": "画像を貼った材質", "tint": "裏に掛ける色 (0〜1)"},
#   "戻り値": {"m": "材質"}
# }
def two_tone(m, tint):
    # 材質を複製し、画像の色がつながっていた先を控える
    m = m.copy()
    nt = m.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    targets = [link.to_socket for link in nt.links if link.from_socket == tex.outputs["Color"]]
    # 裏面の時だけ色を掛けるノードをはさむ
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[7].default_value = (*tint, 1)
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
    nt.links.new(tex.outputs["Color"], mix.inputs[6])
    for socket in targets:
        nt.links.new(mix.outputs[2], socket)
    return m


# ===== 丸いフリル =====

# {
#   "責務": {"ruffle_rows": "丸くうねるフリルの格子の点を作る"},
#   "処理": ["経路と向きを取り直す", "波ごとに深さと長さを揺らす", "先を横へ流して丸い重なりにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "path": "付け根の点", "outs": "広がる向き", "norms": "波打つ向き", "width": "丈 (数値か、位置 0〜1 を受ける関数)", "waves": "波の数", "depth": "丈に対する波の深さ (数値か、位置 0〜1 を受ける関数)", "closed": "一周するか", "seed": "波の乱れの種", "lobe": "先の丸い出入りの大きさ", "over": "下の布の上に載るフリルか"},
#   "戻り値": {"rows": "経路方向に並んだ点の列 (各列は付け根→先)"}
# }
def ruffle_rows(f, path, outs, norms, width, waves, depth, closed, seed, lobe=0.18, over=False):
    n = waves * 16
    # 点数は波の数の 16 倍。道、外向き、面の向きをそろえる
    R = f.V.resample
    P, O, N = R(path, n, closed), R(outs, n, closed), R(norms, n, closed)
    wf = width if callable(width) else (lambda u: width)
    df = depth if callable(depth) else (lambda u: depth)
    # seed で波の出だしをずらす
    shift = random.Random(seed).uniform(0, 6.28)
    rows = []
    # 道に沿って列を作る。波の間隔と大きさを不ぞろいにする
    for i in range(n):
        u = i / (n if closed else n - 1)
        x = 2 * math.pi * waves * u
        ph = x + 0.9 * math.sin(x * 0.31 + shift) + 0.5 * math.sin(x * 0.17 + 2 * shift)
        big = 1 + 0.28 * math.sin(ph / 2.7 + shift)
        tang = (P[(i + 1) % n if closed else min(i + 1, n - 1)] - P[i - 1 if (closed or i) else 0]).normalized()
        w, d = wf(u), df(u)
        row = []
        # 付け根 t=0 から先 t=1 まで 9 点
        for j in range(9):
            t = j / 8
            length = w * t * (1 + lobe * (math.sin(ph + 0.9) + 0.3 * math.sin(ph * 2)) * t * t)
            # 下に布がある時は波を外側だけにする (内側へ振れると下の布が突き抜けて棘に見える)
            swing = (math.sin(ph) + 1) * 0.6 if over else math.sin(ph)
            wave = swing * big * d * w * t ** 1.1
            sway = math.cos(ph) * w * lobe * 0.2 * t * t
            row.append(P[i] + O[i].normalized() * length + N[i].normalized() * wave + tang * sway)
        rows.append(row)
    return rows


# {
#   "責務": {"ruffle": "丸いフリルを縁の折り返し線つきで付ける"},
#   "処理": ["格子の点を作る", "必要なら下の服の外へ出してならす", "先の折り返し線を描いた布を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "path": "付け根の点", "outs": "広がる向き", "norms": "波打つ向き", "width": "丈 (数値か関数)", "waves": "波の数", "look": "(布の種類, 色, 縁の色)", "weights": "ウェイトの取り方", "depth": "波の深さ (数値か関数)", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか", "keep": "点を服の外へ出す関数", "lobe": "先の丸い出入りの大きさ", "over": "下の布の上に載るフリルか", "soften": "服の外へ出した後に経路の向きへならす回数"},
#   "戻り値": {"ob": "フリルのオブジェクト"}
# }
def ruffle(f, name, path, outs, norms, width, waves, look, weights, depth=0.24, closed=False, part="apron",
           hang=False, keep=None, lobe=0.05, over=False, soften=0):
    # 点を作り、指定があれば keep で下の布の外へ出す
    rows = ruffle_rows(f, path, outs, norms, width, waves, depth, closed, sum(map(ord, name)), lobe, over)
    if keep:
        rows = [[keep(p) for p in r] for r in rows]
    if soften:
        # 外へ出す処理で隣の列と段差ができるので、経路の向きにならす (付け根の列は道のまま)
        cols = [list(rows_at) for rows_at in zip(*rows)]
        cols = cols[:1] + [smooth_points(c, soften) for c in cols[1:]]
        rows = [list(r) for r in zip(*cols)]
    if closed:
        rows.append(rows[0])
    kind, rgb, edge = look
    # 先の折り返し線を描いた布で張る
    # ひだの影は塗らず、波の形そのものの陰影に任せる。先の折り返し線だけ画像の端に描く
    cloth = fabric(f, kind, rgb, (("vline", 0.975, 0.04, edge, 0),), size=(256, 64))
    return f.grid(name, rows, cloth, weights, 0.0006, loop=False, part=part, hang=hang, swap=True)


# ===== 接触影の焼き込み =====

# {
#   "責務": {"hemisphere": "法線まわりの半球に散らした向きを返す"},
#   "処理": ["黄金角で均等に並べる"],
#   "引数": {"n": "法線", "count": "本数"},
#   "戻り値": {"dirs": "向きの列"}
# }
def hemisphere(n, count):
    # 法線の周りの半球に、向きをほぼ均等に散らす
    u = n.orthogonal().normalized()
    v = n.cross(u)
    dirs = []
    for i in range(count):
        r = math.sqrt((i + 0.5) / count) * 0.95
        a = i * 2.39996
        dirs.append(u * (r * math.cos(a)) + v * (r * math.sin(a)) + n * math.sqrt(1 - r * r))
    return dirs


# {
#   "責務": {"occlusion": "頂点ごとの周りの布に隠れる度合いを求める"},
#   "処理": ["外向きの法線を選ぶ", "半球へ光線を飛ばし近い当たりほど重く数える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "対象オブジェクト", "tree": "服全体の BVH 木", "reach": "影が出る距離"},
#   "戻り値": {"occ": "頂点順の 0〜1 の配列 (隣の頂点とならした値)"}
# }
def occlusion(f, ob, tree, reach=0.035):
    me = ob.data
    occ = np.zeros(len(me.vertices))
    # 袖は腕の軸、ほかは胴の軸から見て外向きに法線をそろえる
    sleeve = str(ob.get("part", "")).startswith("sleeve")
    for v in me.vertices:
        axis = Vector((v.co.x, f.arm_y, f.arm_z)) if sleeve else Vector((0, f.cy, v.co.z))
        n = v.normal if v.normal.dot(v.co - axis) >= 0 else -v.normal
        # 20 方向へ光線を飛ばし、近くに布があるほど値を足す
        total = 0.0
        for d in hemisphere(n, 20):
            dist = tree.ray_cast(v.co + n * 0.0015, d, reach)[3]
            if dist is not None:
                total += 1 - (dist / reach) ** 2
        occ[v.index] = total / 20
    # 隣の頂点とならす (3 回)
    edges = np.array([e.vertices for e in me.edges])
    count = np.bincount(edges.ravel(), minlength=len(occ)) + 1
    for _ in range(3):
        acc = occ.copy()
        np.add.at(acc, edges[:, 0], occ[edges[:, 1]])
        np.add.at(acc, edges[:, 1], occ[edges[:, 0]])
        occ = acc / count
    return occ


# {
#   "責務": {"raster": "頂点の値を UV 画像へ塗り広げる"},
#   "処理": ["面を三角形に分ける", "UV の三角形の中を重心座標で補間する"],
#   "引数": {"me": "UV を持つメッシュ", "values": "頂点ごとの値", "W": "画像の幅", "H": "画像の高さ"},
#   "戻り値": {"img": "H×W の値の配列"}
# }
def raster(me, values, W, H):
    # UV の三角形ごとに、内側の画素を頂点の値の補間で塗る
    out = np.zeros((H, W), np.float32)
    uv = me.uv_layers["outfit_uv"].data
    me.calc_loop_triangles()
    for tri in me.loop_triangles:
        p = np.array([(uv[i].uv.x * W - 0.5, uv[i].uv.y * H - 0.5) for i in tri.loops])
        lo = np.maximum(np.floor(p.min(0) - 1), 0).astype(int)
        hi = np.minimum(np.ceil(p.max(0) + 1), (W - 1, H - 1)).astype(int)
        e1, e2 = p[1] - p[0], p[2] - p[0]
        den = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(den) < 1e-9 or hi[0] < lo[0] or hi[1] < lo[1]:
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1) - p[0][0], np.arange(lo[1], hi[1] + 1) - p[0][1])
        a = (x * e2[1] - y * e2[0]) / den
        b = (y * e1[0] - x * e1[1]) / den
        inside = (a >= -0.03) & (b >= -0.03) & (a + b <= 1.03)
        val = [values[i] for i in tri.vertices]
        z = val[0] + a * (val[1] - val[0]) + b * (val[2] - val[0])
        view = out[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
        view[inside] = z[inside]
    return out


# {
#   "責務": {"shaded_copy": "布の画像に接触影を段にして掛けた画像を作る"},
#   "処理": ["影の度合いを2段に切る", "影の色を掛けて画像にする"],
#   "引数": {"src": "元の画像", "occ": "影の度合いの配列", "tint": "影に掛ける色", "name": "画像名"},
#   "戻り値": {"img": "画像"}
# }
def shaded_copy(src, occ, tint, name):
    H, W = occ.shape
    # 元の画像を読み、指定の大きさに拡大縮小する
    a = np.empty(src.size[0] * src.size[1] * 4, np.float32)
    src.pixels.foreach_get(a)
    a = a.reshape(src.size[1], src.size[0], 4)
    yi = np.arange(H) * src.size[1] // H
    xi = np.arange(W) * src.size[0] // W
    a = a[yi][:, xi].copy()
    # やわらかい境目の2段 (アニメ塗りの 1影・2影)
    k = 0.75 * np.clip((occ - 0.17) / 0.10, 0, 1) + 0.45 * np.clip((occ - 0.42) / 0.12, 0, 1)
    # 影の度合いに応じて影の色を掛け、新しい画像にする
    a[..., :3] *= 1 - k[..., None] * (1 - np.array(tint, np.float32))
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.pixels.foreach_set(np.clip(a, 0, 1).astype(np.float32).ravel())
    img.pack()
    return img


# {
#   "責務": {"bake_contact_shade": "重なりの陰を布ごとの画像に焼き込む"},
#   "処理": ["服全体の当たり判定を作る", "身頃以外の画像を貼った部品ごとに影を求める", "部品専用の材質へ差し替える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bake_contact_shade(f):
    # 衣装の全部品から当たり判定を作る
    obs = [o for o in f.coll.objects if o.type == "MESH"]
    tree = surface_tree(obs)
    # 画像のある布ごとに影を計算する (身頃は除く)
    for ob in obs:
        m = ob.data.materials[0]
        tex = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        if not tex or "outfit_uv" not in ob.data.uv_layers or ob.get("part") == "body":
            continue
        W, H = min(tex.image.size[0], 1024), max(min(tex.image.size[1], 512), 128)
        occ = raster(ob.data, occlusion(f, ob, tree), W, H)
        tint = m.get("wm_tint", (0.76, 0.66, 0.86))
        # 材質を複製して画像を差し替える
        new = m.copy()
        node = next(n for n in new.node_tree.nodes if n.type == "TEX_IMAGE")
        node.image = shaded_copy(tex.image, occ, tuple(tint), ob.name + "_shade")
        ob.data.materials[0] = new


# ===== 重なり直し =====

# {
#   "責務": {"stay_over": "フリルの点が下の布の面より内側に入らないようにする関数を返す"},
#   "処理": ["下の布の当たり判定を作る", "いちばん近い面の外側へ、足りない分だけ出す"],
#   "引数": {"obs": "下の布の列", "center": "面の外向きを決める内側の点", "gap": "浮かせる距離"},
#   "戻り値": {"keep": "点を受けて外へ出した点を返す関数"}
# }
def stay_over(obs, center, gap):
    tree = surface_tree(obs)

    # {
    #   "責務": {"keep": "1点を下の布の外へ出す"},
    #   "処理": ["近い面の外向きの高さを測る", "低ければ持ち上げる"],
    #   "引数": {"p": "点"},
    #   "戻り値": {"point": "直した点"}
    # }
    def keep(p):
        # 近くに下の面が無ければそのまま
        loc, normal, _, dist = tree.find_nearest(p, 0.04)
        if loc is None:
            return p
        # 中心から外向きに法線をそろえ、面から gap の高さまで出す
        if normal.dot(loc - center) < 0:
            normal = -normal
        height = (p - loc).dot(normal)
        return p + normal * (gap - height) if height < gap else p

    return keep


# {
#   "責務": {"push_over": "上に重なる部品の沈んだ頂点を、下の服の外へ出す"},
#   "処理": ["胴の軸から水平に下の服を測る", "内側にある頂点だけ外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "uppers": "上に重なる部品の列", "lowers": "下の服の列", "gap": "浮かせる距離", "top": "対象にする高さの上限"},
#   "戻り値": []
# }
def push_over(f, uppers, lowers, gap, top):
    # top より低い頂点だけ外へ出す
    tree = surface_tree(lowers)
    limit = f.z(top)
    for ob in uppers:
        for v in ob.data.vertices:
            if v.co.z < limit:
                v.co = outside(f, tree, v.co, gap)
        ob.data.update()
