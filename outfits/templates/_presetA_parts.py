# 参考画像プリセット 3 着で共通に使う部品 (ひだの段フリル、首と腕と脚の輪、平たいリボン、球、手袋など)。
# ファイル名が _ で始まるので衣装の一覧には出ない。
import math
import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import outfit_templates as T


# {
#   "責務": {"head_w": "頭の骨だけに付けるウェイト関数"},
#   "処理": ["固定の重みを返す"],
#   "引数": {"p": "頂点の位置"},
#   "戻り値": {"w": "骨名と重みの辞書"}
# }
def head_w(p):
    return T.HEADW


# {
#   "責務": {"tree_of": "複数の服をまとめた当たり判定を作る"},
#   "処理": ["頂点と面を連結する", "BVH 木にする"],
#   "引数": {"obs": "対象オブジェクトの列"},
#   "戻り値": {"tree": "当たり判定"}
# }
def tree_of(obs):
    verts, polys = [], []
    for o in obs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


# {
#   "責務": {"push_out": "点が下の布より内側なら胴の中心軸から外へ出す"},
#   "処理": ["同じ高さで外側から光線を飛ばす", "半径が足りなければ広げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の布の当たり判定", "p": "点", "gap": "最低限の浮き"},
#   "戻り値": {"p": "外へ出した点"}
# }
def push_out(f, tree, p, gap):
    c = Vector((0, f.cy, p.z))
    d = p - c
    if d.length < 1e-6:
        return p
    r = f._ray(tree, c, d.normalized(), 0.6)
    return c + d.normalized() * (r + gap) if r and d.length < r + gap else p


# {
#   "責務": {"fold_wave": "大小が不ぞろいな丸いひだの波形を返す"},
#   "処理": ["位相を少しずらす", "基本の波に倍の波を混ぜる"],
#   "引数": {"u": "一周の割合 0〜1", "waves": "波の数"},
#   "戻り値": {"v": "-1〜1 程度の張り出し"}
# }
def fold_wave(u, waves):
    a = 2 * math.pi * u
    ph = a * waves + 0.9 * math.sin(a * 3 + 1.0) + 0.5 * math.sin(a * 7)
    amp = 0.82 + 0.28 * math.sin(a * 5 + 2.0)
    return amp * (math.sin(ph) + 0.25 * math.sin(2 * ph + 0.7))


# {
#   "責務": {"flounce_rows": "付け根の輪から垂れるひだ布の格子点を作る"},
#   "処理": ["下ほど外へ開く", "ひだの山と谷を深くする", "付け根に細かいギャザーを寄せる", "裾の高さを波打たせる", "下の布の外へ出す"],
#   "引数": {"f": "Fit", "pts": "付け根の点列", "outs": "外向きの列", "width": "丈", "spread": "開き", "depth": "ひだの深さ", "waves": "波の数", "under": "下の布の当たり判定 (無ければ None)"},
#   "戻り値": {"rows": "上から下への輪の列"}
# }
def flounce_rows(f, pts, outs, width, spread, depth, waves, under):
    n = waves * 14
    P, O = f.V.resample(pts, n, True), f.V.resample(outs, n, True)
    rows = []
    for j in range(10):
        t = j / 9
        row = []
        for i in range(n):
            u = i / n
            w = fold_wave(u, waves)
            out = width * spread * math.sin(t * math.pi / 2) + depth * t ** 0.75 * w
            drop = width * t * (1 + 0.09 * fold_wave(u + 0.37, max(3, waves // 3)) * t - 0.14 * w * t)
            # 付け根の細かいギャザー
            out += 0.0022 * math.sin(2 * math.pi * u * waves * 3) * math.sin(math.pi * min(t * 2.4, 1.0))
            p = P[i] + O[i].normalized() * out + Vector((0, 0, -drop))
            row.append(push_out(f, under, p, 0.002 + 0.002 * t) if under and j else p)
        rows.append(row)
    return rows


# {
#   "責務": {"valley_cloth": "ひだの形に合わせた谷の影を焼き込んだ布の材質を作る"},
#   "処理": ["格子の UV と同じ波形で谷の位置を求める", "付け根側が尖る影を画像にする", "トゥーン材質にする"],
#   "引数": {"f": "Fit", "rgb": "布の色", "waves": "波の数"},
#   "戻り値": {"m": "材質"}
# }
def valley_cloth(f, rgb, waves):
    name = "%s_valley_%02x%02x%02x_%d" % (f.prefix, *rgb, waves)
    m = bpy.data.materials.get(name)
    if m:
        return m
    W, H = 1024, 128
    wave = np.array([fold_wave((i + 0.5) / W, waves) for i in range(W)])
    t = ((np.arange(H) + 0.5) / H)[:, None]
    dark = np.clip((-0.45 - 0.75 * np.clip(0.8 - t, 0, None) - wave[None, :]) / 0.08 + 0.5, 0, 1)
    top = np.clip(1 - t / 0.5, 0, 1) * 0.35                  # 上の段の下に入る影
    base, shade = np.array(rgb) / 255.0, np.array(T.shade_of(rgb, 0.75)) / 255.0
    mix = np.clip(np.maximum(dark, top), 0, 1)[:, :, None]
    px = np.ones((H, W, 4), dtype=np.float32)
    px[:, :, :3] = base * (1 - mix) + shade * mix
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    m = f.V.toon(name, img, shadow=(0.76, 0.69, 0.86), lit_range=(-0.02, 0.22))
    T.soft_steps(m)
    return m


# {
#   "責務": {"flounce": "ひだの深い段フリルを一周させる"},
#   "処理": ["谷の影を焼いた布を張る", "裾の縁を通す", "付け根の切り替え線を通す"],
#   "引数": {"f": "Fit", "name": "部品名", "rows": "格子点", "rgb": "布の色", "weights": "ウェイト", "waves": "波の数", "edge": "裾の縁の色", "seam": "付け根の色", "hang": "腰から垂れる目印"},
#   "戻り値": {"ob": "布のオブジェクト"}
# }
def flounce(f, name, rows, rgb, weights, waves, edge=None, seam=None, hang=True):
    ob = f.grid(name, rows, valley_cloth(f, rgb, waves), weights, 0.0007, part="hem", hang=hang)
    f.tube(name + "_edge", rows[-1], 0.0017, f.mat(edge or T.light_of(rgb)), weights, closed=True,
           part="hem", hang=hang, line=0.0003)
    if seam:
        f.tube(name + "_seam", rows[0], 0.003, f.mat(seam), weights, closed=True, part="hem", hang=hang,
               line=0.0004)
    return ob


# {
#   "責務": {"front_y": "胸の谷間をまたいで張った布の前面の点を返す"},
#   "処理": ["左右に離れた所も調べる", "いちばん前の位置を使う (あとで胸の谷が橋渡しされても埋まらない)"],
#   "引数": {"f": "Fit", "ob": "身頃", "x": "左右位置", "z": "高さ (この体の m)", "gap": "浮き"},
#   "戻り値": {"p": "前面の点 (面が無ければ None)"}
# }
def front_y(f, ob, x, z, gap=0.004):
    base = f.surface(ob, x, z, gap=0.0)
    if base is None:
        return None
    ys = [base.y]
    if abs(x) < 0.05 and f.z(1.17) < z < f.z(1.33):
        for dx in (-0.045, -0.03, 0.03, 0.045):
            h = f.surface(ob, dx, z, gap=0.0)
            if h:
                ys.append(h.y)
    return Vector((x, max(ys) + gap, z))


# {
#   "責務": {"neck_ring": "首のまわりを一周する点列を求める"},
#   "処理": ["首の中心へ光線を飛ばす"],
#   "引数": {"f": "Fit", "z": "高さ (基準の体の m)", "gap": "首からの浮き", "n": "分割数"},
#   "戻り値": {"pts": "点列", "outs": "外向きの列"}
# }
def neck_ring(f, z, gap, n=40):
    c = Vector((0, f.neck_y, f.z(z)))
    outs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    radii = [min(f._ray(f.torso, c, d, 0.055) or 0.036, 0.046) for d in outs]
    return [c + d * (r + gap) for d, r in zip(outs, radii)], outs


# {
#   "責務": {"arm_axis": "腕の中心軸の点を返す"},
#   "処理": ["袖の型と同じ式で軸を求める"],
#   "引数": {"f": "Fit", "s": "左右 (1 は右)", "x": "左右位置 (この体の m)"},
#   "戻り値": {"p": "軸の点"}
# }
def arm_axis(f, s, x):
    t = min(max((x - f.x(0.33)) / (f.x(0.52) - f.x(0.33)), 0), 1)
    return Vector((s * x, f.arm_y + 0.001 + 0.016 * t, f.z(1.378) - 0.006 - 0.004 * t))


# {
#   "責務": {"arm_ring": "腕を一周する点列を求める"},
#   "処理": ["軸のまわりへ光線を飛ばす"],
#   "引数": {"f": "Fit", "s": "左右", "x": "左右位置 (この体の m)", "gap": "肌からの浮き", "n": "分割数"},
#   "戻り値": {"pts": "点列", "radial": "外向きの列"}
# }
def arm_ring(f, s, x, gap, n=32):
    axis = arm_axis(f, s, x)
    radial = [Vector((0, math.cos(a), math.sin(a))) for a in (2 * math.pi * i / n for i in range(n))]
    return [axis + d * ((f._ray(f.arms[s], axis, d, 0.075) or 0.028) + gap) for d in radial], radial


# {
#   "責務": {"strip": "点列に沿う平たいリボンを作る"},
#   "処理": ["正面に沿う横方向へ幅を広げる"],
#   "引数": {"f": "Fit", "name": "部品名", "pts": "通る点列", "width": "幅", "rgb": "色", "weights": "ウェイト"},
#   "戻り値": []
# }
def strip(f, name, pts, width, rgb, weights="torso"):
    left, right = [], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = d.cross(Vector((0, 1, 0))).normalized() * (width / 2)
        left.append(p + side)
        right.append(p - side)
    f.grid(name, [left, right], f.mat(rgb, gloss=0.6), weights, 0.0005, loop=False, part="other")


# {
#   "責務": {"ball": "なめらかな球を作る"},
#   "処理": ["緯線の輪を積む"],
#   "引数": {"f": "Fit", "name": "部品名", "c": "中心", "r": "半径", "m": "材質", "weights": "ウェイト"},
#   "戻り値": []
# }
def ball(f, name, c, r, m, weights):
    rows = []
    for j in range(11):
        e = -math.pi / 2 + math.pi * j / 10
        rows.append([c + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * r
                     for a in (2 * math.pi * i / 22 for i in range(22))])
    f.grid(name, rows, m, weights, 0.0006, part="other")


# {
#   "責務": {"brooch": "金の台に石をはめた丸いブローチを作る"},
#   "処理": ["台のボタンを置く", "石を重ねる"],
#   "引数": {"f": "Fit", "p": "位置", "r": "半径", "stone": "石の色"},
#   "戻り値": []
# }
def brooch(f, p, r, stone):
    n = Vector((0, 1, 0.1))
    f.button("brooch_base", p, n, r, f.mat((232, 196, 104), gloss=0.9), "torso")
    f.button("brooch_stone", p + n.normalized() * r * 0.45, n, r * 0.62, f.mat(stone, gloss=1.0), "torso")


# {
#   "責務": {"glove": "片手の肌の面から薄い手袋を作る"},
#   "処理": ["体を複製して手首より先の肌だけ残す", "膨らませて材質と輪郭線を付ける"],
#   "引数": {"f": "Fit", "s": "左右 (1 は右)", "rgb": "色", "x0": "手首側の端 (基準の体の m)"},
#   "戻り値": []
# }
def glove(f, s, rgb, x0=0.50):
    ob = f.body.copy()
    ob.data = f.body.data.copy()
    ob.name = "%s_glove_%s" % (f.prefix, "R" if s > 0 else "L")
    f.coll.objects.link(ob)
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    skin = {i for i, m in enumerate(ob.data.materials)
            if "SKIN" in m.name and "Body" in m.name and m.name[-5:] != "_line"}
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin
                                                or x.calc_center_median().x * s < f.x(x0)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * 0.0011
    for x in bm.faces:
        x.material_index = 0
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.materials.clear()
    ob.data.materials.append(f.mat(rgb, gloss=0.3))
    ob["part"] = "other"
    f.V.add_outline(ob, 0.0005)


# {
#   "責務": {"wrist_frill": "手首に指先側へ開くフリルと細いリボンを付ける"},
#   "処理": ["手首の輪を取る", "フリルを足す", "帯を巻く"],
#   "引数": {"f": "Fit", "s": "左右", "rgb": "フリルの色", "tie": "帯の色"},
#   "戻り値": []
# }
def wrist_frill(f, s, rgb, tie):
    pts, radial = arm_ring(f, s, f.x(0.502), 0.003)
    side = "R" if s > 0 else "L"
    w = "arm"
    f.frill("wristfrill_" + side, pts, [d * 0.55 + Vector((s, 0, 0)) for d in radial], radial, 0.024,
            f.mat(rgb), w, pleats=14, part="cuff_" + side)
    f.tube("wristtie_" + side, pts, 0.0032, f.mat(tie), w, closed=True, part="cuff_" + side)


# {
#   "責務": {"arm_w": "腕の軸の位置からウェイトを決める関数を返す"},
#   "処理": ["同じ左右位置の軸の点の重みを使う"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": {"fn": "座標から骨の重みを返す関数"}
# }
def arm_w(f, s):
    return lambda p: f.weights_at(arm_axis(f, s, abs(p.x)), "arm")


# {
#   "責務": {"skin_front": "肌と身頃のうち前にある方の面の点を返す"},
#   "処理": ["それぞれ前から調べる", "いちばん前を使う"],
#   "引数": {"f": "Fit", "obs": "調べるオブジェクトの列", "x": "左右位置", "z": "高さ (この体の m)", "gap": "浮き"},
#   "戻り値": {"p": "点 (面が無ければ None)"}
# }
def skin_front(f, obs, x, z, gap):
    hits = [front_y(f, o, x, z, gap) for o in obs]
    hits = [h for h in hits if h]
    return max(hits, key=lambda h: h.y) if hits else None


# {
#   "責務": {"hide_bra": "胸を覆う身頃を着ている間だけ、縁がはみ出る上の下着を隠す"},
#   "処理": ["上の下着の部品に全頂点の Mask を付ける", "服が表示されている時だけ効くようにドライバーを付ける"],
#   "引数": {"f": "Fit", "cloth_ob": "この衣装の身頃 (表示の目印)"},
#   "戻り値": [],
#   "副作用": {"underwear の bra*": "衣装ごとの Mask 修飾子を追加する"}
# }
def hide_bra(f, cloth_ob):
    under = bpy.data.collections.get("underwear")
    for o in (under.objects if under else []):
        if not o.name.startswith("bra") or o.type != "MESH":
            continue
        name = "strapless_" + f.prefix
        old = o.modifiers.get(name)
        if old:
            old.driver_remove("show_viewport")
            old.driver_remove("show_render")
            o.modifiers.remove(old)
        g = o.vertex_groups.get("strapless") or o.vertex_groups.new(name="strapless")
        g.add(range(len(o.data.vertices)), 1.0, "REPLACE")
        mod = o.modifiers.new(name, "MASK")
        mod.vertex_group, mod.invert_vertex_group = g.name, True
        for prop in ("show_viewport", "show_render"):
            _follow_visibility(mod.driver_add(prop).driver, f.coll, cloth_ob)


# {
#   "責務": {"_follow_visibility": "衣装が見えている時だけ 1 になるドライバーを組む"},
#   "処理": ["コレクションと身頃の非表示を読む", "どちらかが非表示なら 0 にする"],
#   "引数": {"drv": "ドライバー", "coll": "衣装のコレクション", "cloth_ob": "身頃"},
#   "戻り値": []
# }
def _follow_visibility(drv, coll, cloth_ob):
    for name, kind, target in (("a", "COLLECTION", coll), ("b", "OBJECT", cloth_ob)):
        v = drv.variables.new()
        v.name, v.type = name, "SINGLE_PROP"
        v.targets[0].id_type = kind
        v.targets[0].id = target
        v.targets[0].data_path = "hide_render"
    drv.type = "SCRIPTED"
    drv.expression = "1 - max(a, b)"


# {
#   "責務": {"neckline_floor": "胸の谷間が出ない襟ぐりの下限の高さを返す"},
#   "処理": ["胸の盛り上がりより上の高さに決め、下着の上端より下げない"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"z": "高さ (基準の体の m)。襟ぐりの下端はこれより下げない"}
# }
def neckline_floor(f):
    under = bpy.data.collections.get("underwear")
    tops = [v.co.z for o in (under.objects if under else []) if o.type == "MESH" and o.name.startswith("bra")
            and "strap" not in o.name for v in o.data.vertices]
    floor = 1.313
    while tops and f.z(floor) < max(tops) + 0.002 and floor < 1.36:
        floor += 0.002
    return floor


# {
#   "責務": {"face_point": "重ねた布の前面か背面でいちばん外の点を返す"},
#   "処理": ["対象ごとに面を調べる", "いちばん外側を選ぶ"],
#   "引数": {"f": "Fit", "obs": "下の布の列", "x": "左右位置", "z": "高さ (この体の m)", "front": "前面か", "gap": "浮き"},
#   "戻り値": {"p": "点 (面が無ければ None)"}
# }
def face_point(f, obs, x, z, front, gap):
    if front:
        return skin_front(f, obs, x, z, gap)
    hits = [f.surface(o, x, z, front=False, gap=gap) for o in obs]
    hits = [h for h in hits if h]
    return min(hits, key=lambda h: h.y) if hits else None


# {
#   "責務": {"seam": "身頃の切り替え (縫い目) を布の上の細い線で通す"},
#   "処理": ["指定の点を細かくする", "前か後ろから布に沿わせる"],
#   "引数": {"f": "Fit", "obs": "下の布の列", "path": "(左右, 高さ) の列。高さは基準の体の m", "front": "前面か", "rgb": "糸の色"},
#   "戻り値": []
# }
def seam(f, obs, path, front, rgb):
    dense = f.V.resample([Vector((x, 0.0, f.z(z))) for x, z in path], 24, False)
    pts = [face_point(f, obs, p.x, p.z, front, 0.0009) for p in dense]
    pts = [p for p in pts if p]
    if len(pts) > 2:
        f.tube("seam", pts, 0.0008, f.mat(rgb), "torso", part="trim", line=0)


# {
#   "責務": {"princess_seams": "前後の身頃に胸と背を通る左右の切り替え線を入れる"},
#   "処理": ["前に左右 1 本ずつ", "後ろに左右 1 本ずつと中心線"],
#   "引数": {"f": "Fit", "obs": "身頃の列", "top_z": "上端の高さ (基準の体の m)", "rgb": "糸の色"},
#   "戻り値": []
# }
def princess_seams(f, obs, top_z, rgb):
    for s in (1, -1):
        seam(f, obs, [(s * 0.050, 1.055), (s * 0.052, 1.14), (s * 0.066, 1.23), (s * 0.070, top_z)], True, rgb)
        seam(f, obs, [(s * 0.046, 1.055), (s * 0.050, 1.15), (s * 0.062, top_z)], False, rgb)
    seam(f, obs, [(0.001, 1.055), (0.001, 1.18), (0.001, top_z - 0.005)], False, rgb)


# {
#   "責務": {"back_lacing": "背中の開きを交差するひもで締めてちょう結びにする"},
#   "処理": ["はと目を左右に並べる", "ひもを交差させる", "下端を結んで垂らす"],
#   "引数": {"f": "Fit", "obs": "身頃の列", "z0": "下端 (基準の体の m)", "z1": "上端", "half": "開きの半分の幅", "rgb": "ひもの色"},
#   "戻り値": []
# }
def back_lacing(f, obs, z0, z1, half, rgb):
    m, metal = f.mat(rgb), f.mat((232, 214, 150), gloss=0.9)
    zs = [f.z(z0 + (z1 - z0) * i / 5) for i in range(6)]
    for sx in (1, -1):
        for a, b in zip(zs, zs[1:]):
            pts = [face_point(f, obs, sx * half * (1 - 2 * t / 6), a + (b - a) * t / 6, False, 0.003)
                   for t in range(7)]
            f.tube("backlace", [p for p in pts if p], 0.0016, m, "torso", part="strap")
        for z in zs:
            p = face_point(f, obs, sx * half, z, False, 0.0015)
            if p:
                f.button("backeyelet", p, Vector((0, -1, 0)), 0.0038, metal, "torso", part="strap")
    p = face_point(f, obs, 0.0, zs[0], False, 0.006)
    if p:
        T.bow(f, "backlace_bow", p, 0.020, rgb, normal=(0, -1, 0.1), tail=2.0, part="strap")


# {
#   "責務": {"back_buttons": "後ろ中心の開きを前立てとくるみボタンで閉じる"},
#   "処理": ["前立ての両端の線を通す", "ボタンを縦に並べる"],
#   "引数": {"f": "Fit", "obs": "身頃の列", "z0": "下端 (基準の体の m)", "z1": "上端", "count": "ボタンの数", "rgb": "ボタンの色", "line": "線の色"},
#   "戻り値": []
# }
def back_buttons(f, obs, z0, z1, count, rgb, line):
    for x in (-0.010, 0.010):
        seam(f, obs, [(x, z0), (x, (z0 + z1) / 2), (x, z1)], False, line)
    for i in range(count):
        p = face_point(f, obs, 0.0, f.z(z0 + (z1 - z0) * (i + 0.5) / count), False, 0.0015)
        if p:
            f.button("backbutton", p, Vector((0, -1, 0)), 0.0055, f.mat(rgb, gloss=0.6), "torso", part="strap")
