# 外出着プリセット4着 (preset_witch / cat_hoodie / school / pink_jersey) で使う部品。
# 裾の線、脚の輪、ルーズソックス、立体のリボン、上着の前開き。ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】外出着プリセット4着の部品。上から順に次のまとまり。
#   裾の線     … skirt_lines (中で _row_above)
#   脚と靴下   … leg_axis → leg_ring → loose_socks (片脚は _loose_sock)
#   リボン     … ribbon (中で _ribbon_loop、_ribbon_tail)
#   上着とシャツ … open_front、tuck_in
#   切り抜き布 … shell_patch (中で _cut、_clip、_fan)、contour (中で _chains)
#   仕上げの手直し … strip、thin_lines、drop_above、cover_under
#   かばんのひも … flat_strap (中で _strap_edge、_level_rows)
import math

import bmesh
import bpy
from mathutils import Vector

import outfit_templates as T


# ===== 裾の線 =====

# {
#   "責務": {"skirt_lines": "プリーツスカートの裾に、ひだに沿った線を重ねる"},
#   "処理": ["裾の段の格子を取り出す", "指定の割合の高さを段の間で補間する", "少し外へ出して細い帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "count": "スカートの一周の点数", "lines": "(裾から上への距離 m, 太さ m) の列", "rgb": "線の色", "gloss": "つや"},
#   "戻り値": []
# }
def skirt_lines(f, count, lines, rgb, gloss=0.0):
    # スカートの段の頂点を、1 周 count 個ずつの行に分ける
    hem = next(o for o in f.coll.objects if o.name == f.prefix + "_skirt_tier")
    co = [v.co.copy() for v in hem.data.vertices]
    rows = [co[i:i + count] for i in range(0, len(co), count)]
    w = lambda p: f.skirt_weights(p)
    # 線ごとに、幅の分だけ離れた 2 本の輪を作って帯にする
    for k, (up, width) in enumerate(lines):
        pair = [_row_above(f, rows, up + d) for d in (width, 0.0)]
        f.grid("hemstripe%d" % k, pair, f.mat(rgb, gloss=gloss), w, 0, part="hemline", hang=True)


# {
#   "責務": {"_row_above": "裾から指定の距離だけ上の輪を求めて外へ出す"},
#   "処理": ["列ごとに下から長さを積む", "届いた区間で補間する", "胴の軸から外へ 1.2mm 出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "上から下への輪の列", "up": "裾からの距離 (m)"},
#   "戻り値": {"row": "点の列"}
# }
def _row_above(f, rows, up):
    out = []
    for i in range(len(rows[0])):
        # 裾 (最後の行) から上へ、布に沿った長さが up になる点を探す
        left, p = up, rows[0][i]
        for j in range(len(rows) - 1, 0, -1):
            a, b = rows[j][i], rows[j - 1][i]
            seg = (b - a).length
            if left <= seg:
                p = a.lerp(b, left / max(seg, 1e-6))
                break
            left -= seg
        # 少し外へ出して布との重なりを防ぐ
        out.append(p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0012)
    return out


# ===== 脚の輪とルーズソックス =====

# {
#   "責務": {"leg_axis": "脚の骨から指定の高さの軸の点を求める"},
#   "処理": ["股・ひざ・足首の骨を高さで補間する"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "z": "この体の高さ (m)"},
#   "戻り値": {"point": "軸の点"}
# }
def leg_axis(f, s, z):
    side = "R" if s > 0 else "L"
    # z が膝より上なら腿の骨、下ならすねの骨の上で軸の点を決める
    a, b, c = (f.arm.data.bones["J_Bip_%s_%s" % (side, n)].head_local for n in ("UpperLeg", "LowerLeg", "Foot"))
    hi, lo = (a, b) if z > b.z else (b, c)
    t = min(max((z - lo.z) / (hi.z - lo.z), 0.0), 1.0)
    p = lo.lerp(hi, t)
    return Vector((p.x, p.y, z))


# {
#   "責務": {"leg_ring": "脚の表面を一周する点列を求める"},
#   "処理": ["軸から外向きに光線で肌を測る", "谷をならす", "指定の浮きを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "z": "この体の高さ (m)", "gap": "角度を受けて浮き (m) を返す関数", "n": "分割数"},
#   "戻り値": {"ring": "点の列"}
# }
def leg_ring(f, s, z, gap, n=64):
    axis = leg_axis(f, s, z)
    # 軸から n 方向に脚の表面までの距離を測る
    dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    radii = [f._ray(f.legs[s], axis, d, 0.09) or 0.035 for d in dirs]
    # 凹んだ所を両隣の平均まで出す (2 回)
    for _ in range(2):
        radii = [max(radii[i], (radii[i - 1] + radii[(i + 1) % n]) / 2) for i in range(n)]
    return [axis + d * (radii[i] + gap(2 * math.pi * i / n)) for i, d in enumerate(dirs)]


# {
#   "責務": {"loose_socks": "たるみを形で作った厚手のルーズソックスを両脚に履かせる"},
#   "処理": ["左右のたるみを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "色", "top_z": "はき口の高さ (基準の体の m)"},
#   "戻り値": []
# }
def loose_socks(f, color=(248, 247, 250), top_z=0.40):
    for s in (1, -1):
        _loose_sock(f, s, color, top_z)


# {
#   "責務": {"_loose_sock": "片脚のたるんだ靴下を作る"},
#   "処理": ["下ほど太くする", "斜めにうねる横のたるみと縦のリブを形で付ける", "一枚の面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "color": "色", "top_z": "はき口の高さ (基準の体の m)"},
#   "戻り値": []
# }
def _loose_sock(f, s, color, top_z):
    side = "R" if s > 0 else "L"
    z0, z1 = f.z(top_z), f.z(0.082)
    # 上から足首まで 57 段。puff は浮き、amp はたるみの深さで、下ほど大きい
    rows = []
    for j in range(57):
        t = j / 56
        puff = 0.0012 + 0.010 * T.smooth01((t - 0.15) / 0.75)
        amp = 0.0045 * T.smooth01((t - 0.12) / 0.4)

        # たるみの山は角度で高さがずれる (そろった輪にしない)
        # {
        #   "責務": {"gap": "角度ごとの靴下の浮きを返す"},
        #   "処理": ["太さに斜めのたるみと縦のリブを足す"],
        #   "引数": {"a": "脚を一周する角度", "t": "はき口からの割合", "puff": "太さ", "amp": "たるみの深さ"},
        #   "戻り値": {"gap": "肌からの浮き (m)"}
        # }
        def gap(a, t=t, puff=puff, amp=amp):
            wave = math.sin(t * 40 + 1.7 * math.sin(a + 2.0 * s) + 0.8 * math.sin(a * 2 + t * 9))
            return puff + amp * wave + 0.0006 * math.sin(a * 24)

        rows.append(leg_ring(f, s, z0 + (z1 - z0) * t, gap, n=96))
    # 布の材質と、骨の重みの取り方
    m = f.cloth(color, (("grad", 0.55, 0.0, T.shade_of(color), 0.3),), size=(256, 256))
    w = lambda p: f.weights_at(p, side)
    f.grid("loose_" + side, rows, m, w, 0.0008, part="socks_" + side)


# ===== 胸のリボン =====

# {
#   "責務": {"ribbon": "輪と垂れのある布のリボンを服の胸に結ぶ"},
#   "処理": ["左右の輪を作る", "左右の垂れを作る", "結び目を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z": "結び目の高さ (基準の体の m)", "width": "片側の輪の長さ (m)", "rgb": "色", "part": "部品名 (柄の指定に使う)", "tail": "垂れの長さ (m)"},
#   "戻り値": []
# }
def ribbon(f, z, width, rgb, part="ribbon", tail=0.075):
    # 身頃と襟に沿わせる関数と布
    lay = T.layer(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar")])
    zc = f.z(z)
    m = f.cloth(rgb, (("grad", 0.0, 1.0, T.shade_of(rgb), 0.3),), size=(256, 256))
    # 左右の輪と垂れを作り、中央に結び目の管を置く
    for s in (1, -1):
        _ribbon_loop(f, lay, zc, s, width, m, part)
        _ribbon_tail(f, lay, zc, s, tail, m, part)
    knot = [lay(Vector((dx, 0.3, zc)), 0.008) for dx in (-0.009, 0.0, 0.009)]
    f.tube("ribbon_knot", knot, 0.0060, m, "torso", part=part)


# {
#   "責務": {"_ribbon_loop": "リボンの輪を片側作る"},
#   "処理": ["上の面を外へ、下の面を戻して一つの輪にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "点を服の外へ載せる関数", "zc": "結び目の高さ", "s": "左右の向き", "width": "輪の長さ", "m": "材質", "part": "部品名"},
#   "戻り値": []
# }
def _ribbon_loop(f, lay, zc, s, width, m, part):
    rows = []
    # u は 0 から 1 で、結び目を出て先を回り戻る
    for k in range(21):
        u = k / 20
        x = s * width * math.sin(math.pi * u) ** 0.8
        far = math.sin(math.pi * u) ** 0.8
        half = 0.006 + 0.017 * far
        mid = zc + 0.007 * far * math.cos(math.pi * u)
        gap = 0.003 + (0.008 if u < 0.5 else 0.001) * math.sin(math.pi * u)
        rows.append([lay(Vector((x, 0.3, mid + half * v)), gap + 0.003 * (1 - v * v) * far) for v in (-1, -0.4, 0.3, 1)])
    f.grid("ribbon_loop", rows, m, "torso", 0.0007, loop=False, part=part)


# {
#   "責務": {"_ribbon_tail": "リボンの垂れを片側作る"},
#   "処理": ["外へ開きながら下げる", "先を斜めに切る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "点を服の外へ載せる関数", "zc": "結び目の高さ", "s": "左右の向き", "length": "垂れの長さ", "m": "材質", "part": "部品名"},
#   "戻り値": []
# }
def _ribbon_tail(f, lay, zc, s, length, m, part):
    rows = []
    # 下へ行くほど幅広
    for k in range(13):
        t = k / 12
        half = 0.007 + 0.008 * t
        x = s * (0.006 + 0.030 * t)
        row = []
        for v in (-1, -0.35, 0.35, 1):
            # 先を斜めに切る
            cut = 0.014 * t ** 6 * (v * s + 1) / 2
            row.append(lay(Vector((x + half * v, 0.3, zc - length * t + cut)), 0.0028 + 0.0012 * math.sin(v * 3 + t * 5)))
        rows.append(row)
    f.grid("ribbon_tail", rows, m, "torso", 0.0007, loop=False, part=part)


# ===== 上着の前開きとシャツの裾 =====

# {
#   "責務": {"open_front": "上着の前を縦にまっすぐ開ける"},
#   "処理": ["高さで変わらない左右の面で切る", "中央の前側の面を消す", "開いた縁の座標を集める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "上着のオブジェクトの列", "half": "開きの半幅 (m)"},
#   "戻り値": {"edges": "左右の向きごとの、下から上への縁の点列"}
# }
def open_front(f, obs, half):
    edges = {1: [], -1: []}
    # オブジェクトごとに x = ±half で面を切る
    for o in obs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        for x in (-half, half):
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(x, 0, 0), plane_no=(1, 0, 0))
        # 前側で 2 本の切り口の間にある面を消す
        gone = [p for p in bm.faces if p.calc_center_median().y > f.cy and abs(p.calc_center_median().x) < half]
        bmesh.ops.delete(bm, context="FACES", geom=gone)
        # 身頃の切り口の点は、後で縁取りに使えるように集める
        if o.name.endswith("_body"):
            for v in bm.verts:
                if v.co.y > f.cy and abs(abs(v.co.x) - half) < 1e-5:
                    edges[1 if v.co.x > 0 else -1].append(v.co.copy())
        bm.to_mesh(o.data)
        bm.free()
    # 下から上の順に並べて返す
    for s in edges:
        edges[s].sort(key=lambda p: p.z)
    return edges


# {
#   "責務": {"tuck_in": "シャツの裾をスカートのウエストの中へしまう"},
#   "処理": ["ウエスト帯より下のシャツの面を消す", "帯の高さに残る頂点を帯の内側へ入れる", "空になった部品を消す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "prefix": "しまうシャツの部品名の接頭辞"},
#   "戻り値": []
# }
def tuck_in(f, prefix):
    # ウエストの帯の上端を調べ、そこから 3cm 下を裾の下限にする
    waist = [o for o in f.coll.objects if o.get("part") in ("skirt", "sash")]
    band = [o for o in f.coll.objects if o.get("part") == "sash"] or waist
    top = max(v.co.z for o in band for v in o.data.vertices)
    low = top - 0.030
    tree = T.BVHTree.FromPolygons(*_merged(band))
    start = f.prefix + "_" + prefix
    # 下限より下の面を消す
    for o in [o for o in f.coll.objects if o.name.startswith(start) and o.get("part") == "body"]:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, context="FACES", geom=[p for p in bm.faces if p.calc_center_median().z < low])
        # ウエストの辺りの頂点は、帯の内側へ引き込む
        for v in [v for v in bm.verts if v.co.z < top + 0.004]:
            axis = Vector((0, f.cy, min(v.co.z, top - 0.004)))
            out = Vector((v.co.x, v.co.y - f.cy, 0))
            hit = tree.ray_cast(axis, out.normalized(), 0.4)[0]
            if hit and out.length > (hit - axis).length - 0.004:
                d = out.normalized() * ((hit - axis).length - 0.004)
                v.co.x, v.co.y = d.x, f.cy + d.y
        bm.to_mesh(o.data)
        bm.free()
        if not o.data.vertices:          # 全部しまった裾の縁は残さない
            bpy.data.objects.remove(o)


# ===== 下の服から写し取る襟やケープ =====

# {
#   "責務": {"_merged": "複数のオブジェクトの頂点と面を一つにまとめる"},
#   "処理": ["番号をずらしながら足す"],
#   "引数": {"obs": "対象オブジェクトの列"},
#   "戻り値": ["頂点の列", "面の列"]
# }
def _merged(obs):
    # 複数の物の面の番号を、足した頂点の分だけずらしてまとめる
    verts, polys = [], []
    for o in obs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return verts, polys


# {
#   "責務": {"shell_patch": "下の服の面を写し取り、少し浮かせた一枚の襟やケープにする"},
#   "処理": ["縁からの距離の帯ごとに下の服の三角形を切り抜く", "面の法線の向きへ浮かせる", "帯ごとの材質を持つ一つのメッシュにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "sources": "写し取る服の列", "inside": "点を受けて縁からの距離 (内側が正) を返す関数", "gap": "浮き (m)", "bands": "(始まりの距離, 終わりの距離, 材質) の列", "part": "部品の分類"},
#   "戻り値": {"tris": "浮かせる前の切り抜いた三角形 (飾りの線に使う)", "lift": "点を浮かせた位置へ移す関数"}
# }
def shell_patch(f, name, sources, inside, gap, bands, part="collar"):
    # {
    #   "責務": {"lift": "点を法線の向きへ浮かせる"},
    #   "処理": ["下の服の外向きを保って足す"],
    #   "引数": {"p": "点", "n": "法線", "extra": "追加の浮き"},
    #   "戻り値": {"point": "浮かせた点"}
    # }
    def lift(p, n, extra=0.0):
        out = Vector((p.x, p.y - f.cy, 0))
        return p + (n if n.dot(out) >= 0 or n.z > 0.5 else -n).normalized() * (gap + extra)

    # bands は (下限, 上限, 材質) の並び。inside の値がその範囲の部分を切り出す
    verts, faces, kinds, kept = [], [], [], []
    for k, (lo, hi, _m) in enumerate(bands):
        # 下限で切り、残りを上限で切る
        tris = _cut(sources, lambda p: inside(p) - lo)
        tris = [piece for t in tris for piece in _fan(_clip(t, lambda p: hi - inside(p)))]
        kept += tris
        # 浮かせた点で面を作る
        for t in tris:
            faces.append(tuple(range(len(verts), len(verts) + 3)))
            verts += [lift(p, n) for p, n in t]
            kinds.append(k)
    # まとめて 1 つの物にし、面ごとに材質を割り当てる
    ob = f.mesh(name, verts, faces, bands[0][2], "all", 0, part=part)
    for _lo, _hi, m in bands[1:]:
        ob.data.materials.append(m)
    ob.data.polygons.foreach_set("material_index", kinds)
    return kept, lift


# {
#   "責務": {"_cut": "服の三角形のうち内側にある部分を集める"},
#   "処理": ["三角形ごとに切り抜いて三角形に分け直す"],
#   "引数": {"sources": "服の列", "inside": "内側が正の距離を返す関数"},
#   "戻り値": {"tris": "(位置, 法線) の3つ組の列"}
# }
def _cut(sources, inside):
    tris = []
    for o in sources:
        # 三角形ごとに、頂点と法線の組を内側の部分だけ切り出す
        o.data.calc_loop_triangles()
        nor = [v.normal.copy() for v in o.data.vertices]
        for t in o.data.loop_triangles:
            tris += _fan(_clip([(o.data.vertices[i].co.copy(), nor[i]) for i in t.vertices], inside))
    return tris


# {
#   "責務": {"_fan": "多角形を扇状の三角形に分ける"},
#   "処理": ["最初の点から順に三角形を作る"],
#   "引数": {"poly": "点の列"},
#   "戻り値": {"tris": "三角形の列"}
# }
def _fan(poly):
    return [[poly[0], poly[i], poly[i + 1]] for i in range(1, len(poly) - 1)]


# ===== 帯と手直し =====

# {
#   "責務": {"strip": "二本の点列を一枚の細い帯にする"},
#   "処理": ["二列の格子を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "a": "片側の点列", "b": "もう片側の点列", "m": "材質", "weights": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def strip(f, name, a, b, m, weights="torso", part="trim", hang=False):
    f.grid(name, [a, b], m, weights, 0, loop=False, part=part, hang=hang)


# {
#   "責務": {"thin_lines": "衣装の輪郭線をごく細くする"},
#   "処理": ["輪郭線のモディファイアの厚みを 0.1mm までに抑える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def thin_lines(f):
    for o in f.coll.objects:
        mod = o.modifiers.get("outline")
        if mod:
            mod.thickness = min(mod.thickness, 0.0001)


# {
#   "責務": {"drop_above": "上の服に隠れる高さの面を消す"},
#   "処理": ["指定の高さより上の面を消す"],
#   "引数": {"ob": "対象オブジェクト", "z": "この体の高さ (m)"},
#   "戻り値": []
# }
def drop_above(ob, z):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[p for p in bm.faces if p.calc_center_median().z > z])
    bm.to_mesh(ob.data)
    bm.free()


# ===== 切り抜きの計算と縁の線 =====

# {
#   "責務": {"_clip": "三角形のうち内側にある部分を多角形で返す"},
#   "処理": ["辺を順にたどり、境目をまたぐ所で位置と法線を補間する"],
#   "引数": {"tri": "(位置, 法線) の3つ組", "inside": "内側が正の距離を返す関数"},
#   "戻り値": {"poly": "(位置, 法線) の列"}
# }
def _clip(tri, inside):
    # 3 頂点の内外の値 (0 以上が内側)
    d = [inside(p) for p, _ in tri]
    poly = []
    # 辺を順にたどり、内側の頂点と、境目をまたぐ点を集める
    for i in range(3):
        j = (i + 1) % 3
        if d[i] >= 0:
            poly.append(tri[i])
        if (d[i] >= 0) != (d[j] >= 0):
            t = d[i] / (d[i] - d[j])
            poly.append((tri[i][0].lerp(tri[j][0], t), tri[i][1].lerp(tri[j][1], t)))
    return poly


# {
#   "責務": {"contour": "切り抜いた布の上の、縁から一定の距離の線を点列にする"},
#   "処理": ["三角形ごとに線分を求める", "端の一致する線分をつなぐ"],
#   "引数": {"tris": "切り抜いた三角形", "lift": "浮かせる関数", "inside": "縁からの距離の関数", "level": "縁からの距離 (m)", "extra": "線をさらに浮かせる量"},
#   "戻り値": {"lines": "点列の列"}
# }
def contour(tris, lift, inside, level, extra=0.0008):
    # 近い点を同じ点とみなすための丸め
    key = lambda p: (round(p.x, 4), round(p.y, 4), round(p.z, 4))
    links, pos = {}, {}
    # 三角形ごとに、値が level になる所の線分を 1 本取る
    for tri in tris:
        d = [inside(p) - level for p, _ in tri]
        ends = []
        for i in range(3):
            j = (i + 1) % 3
            if (d[i] > 1e-7) != (d[j] > 1e-7):
                t = d[i] / (d[i] - d[j])
                p = lift(tri[i][0].lerp(tri[j][0], t), tri[i][1].lerp(tri[j][1], t), extra)
                ends.append(key(p))
                pos[ends[-1]] = p
        # 線分の両端を互いにつながっていると記録する
        if len(ends) == 2 and ends[0] != ends[1]:
            links.setdefault(ends[0], set()).add(ends[1])
            links.setdefault(ends[1], set()).add(ends[0])
    return _chains(links, pos)


# {
#   "責務": {"_chains": "線分のつながりを長い点列にまとめる"},
#   "処理": ["端の点から順にたどる", "輪になっている分もたどる", "短いものは捨てる"],
#   "引数": {"links": "点ごとの隣の点", "pos": "点の座標"},
#   "戻り値": {"lines": "点列の列"}
# }
def _chains(links, pos):
    lines = []
    # つながりの少ない点 (端) から順にたどる
    for start in sorted(links, key=lambda k: len(links[k])):
        while links[start]:
            path, cur = [start], start
            while links[cur]:
                nxt = links[cur].pop()
                links[nxt].discard(cur)
                path.append(nxt)
                cur = nxt
            # 短すぎる線は捨てる
            if len(path) > 4:
                lines.append([pos[k] for k in path])
    return lines


# ===== スカートの下の見え防止 =====

# {
#   "責務": {"cover_under": "スカートの上の方から肌と下着が出ないように、その外へ広げる"},
#   "処理": ["高さごとに胴の断面 (下着込み) を測る", "内側にある頂点を 1mm 外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cover_under(f):
    cache = {}
    # 腰まわりの高い所だけを対象にする
    for o in [o for o in f.coll.objects if o.get("part") in ("skirt", "hem", "sash")]:
        for v in o.data.vertices:
            if v.co.z < f.z(0.92):
                continue
            # 6mm 刻みの高さごとに胴の断面を測って使い回す
            z = round(v.co.z / 0.006) * 0.006
            if z not in cache:
                cache[z] = f.section([f.torso], z, f.cy, n=72)
            # 胴より内側の頂点は、胴の外まで広げる
            a, r = math.atan2(v.co.x, v.co.y - f.cy) % (2 * math.pi), math.hypot(v.co.x, v.co.y - f.cy)
            i = a / (2 * math.pi) * 72
            need = max(cache[z][int(i) % 72], cache[z][(int(i) + 1) % 72]) + 0.001
            if 1e-4 < r < need:
                v.co.x *= need / r
                v.co.y = f.cy + (v.co.y - f.cy) * need / r


# ===== かばんの平たいひも =====

# {
#   "責務": {"flat_strap": "かばんのひもを、前から肩を越えて背中まで一枚の平たい帯にする"},
#   "処理": ["型が作った丸ひもを消す", "前・肩の上・後ろの道筋を作る", "両端をそれぞれ服の外へ当てて帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "色", "width": "幅 (m)"},
#   "戻り値": []
# }
def flat_strap(f, rgb, width=0.011):
    # 古いひもを消す
    old = next(o for o in f.coll.objects if o.name.endswith("bag_strap"))
    bpy.data.objects.remove(old)
    # かばんの位置から、掛ける側と反対の肩を決める
    bag = next(o for o in f.coll.objects if o.name == f.prefix + "_bag")
    xs, top = [v.co.x for v in bag.data.vertices], max(v.co.z for v in bag.data.vertices)
    side = 1 if sum(xs) > 0 else -1
    bx, shoulder = sum(xs) / len(xs), -side * 0.070
    # 下の服をまとめた当たり判定
    under = [o for o in f.coll.objects if o.get("part") in ("body", "collar", "ribbon", "skirt", "sash")
             or "_sleeve" in o.name]
    tree = T.BVHTree.FromPolygons(*_merged(under))
    # 縁を 3 本作り、奥行きをそろえて帯にする
    rows = [_strap_edge(f, tree, bx + dx, shoulder + dx, top) for dx in (-width / 2, 0.0, width / 2)]
    # 三本の縁で同じ位置は一番外の奥行きにそろえ、ねじれと食い込みを防ぐ
    _level_rows(f, rows)
    f.grid("bag_strap", rows, f.mat(rgb), "torso", 0.0001, loop=False, part="bag")


# {
#   "責務": {"_strap_edge": "帯の片側の縁の点列を作る"},
#   "処理": ["前は前から、肩は真上から、後ろは後ろから光線を当てる", "面から 3.5mm 浮かせる", "外れた点は直前の奥行きを使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の当たり判定", "bx": "かばん側の左右位置", "sx": "肩側の左右位置", "top": "かばんの上端の高さ"},
#   "戻り値": {"pts": "点列"}
# }
def _strap_edge(f, tree, bx, sx, top):
    high = f.z(1.350)
    pts = []
    for s in (1, -1):                        # 1 は前、-1 は後ろ
        # かばんから肩の高さまで 81 点。当たらない所は直前の奥行きを使う
        half, y = [], f.cy + s * 0.07
        for k in range(81):
            t = k / 80
            x, z = bx + (sx - bx) * t ** 0.85, top - 0.004 + (high - top) * t
            hit = tree.ray_cast(Vector((x, 0.7 * s, z)), Vector((0, -s, 0)))[0]
            y = hit.y + 0.0035 * s if hit else y
            half.append(Vector((x, y, z)))
        pts.append(half)
    front, back = pts
    # 肩の上を上からの当たりでつなぐ
    over = []
    for k in range(1, 32):
        y = front[-1].y + (back[-1].y - front[-1].y) * k / 32
        hit = tree.ray_cast(Vector((sx, y, f.z(1.56))), Vector((0, 0, -1)))[0]
        over.append(Vector((sx, y, hit.z + 0.0035 if hit and hit.z > high else high)))
    return front + over + back[::-1]


# {
#   "責務": {"_level_rows": "帯の幅方向の点を一番外の奥行きにそろえ、谷をならす"},
#   "処理": ["同じ番号の点の胴軸からの前後距離と高さの最大を取る", "前後の点の最大も加味する"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "帯の点列の組 (書き換える)"},
#   "戻り値": []
# }
def _level_rows(f, rows):
    # 列ごとに一番外の奥行きを取り、前後2点の範囲でならす
    n = len(rows[0])
    front = [max(r[i].y for r in rows) if rows[0][i].y > f.cy else min(r[i].y for r in rows) for i in range(n)]
    for r in rows:
        for i in range(n):
            near = [front[j] for j in range(max(i - 2, 0), min(i + 3, n)) if (front[j] > f.cy) == (front[i] > f.cy)]
            r[i].y = max(near) if front[i] > f.cy else min(near)

