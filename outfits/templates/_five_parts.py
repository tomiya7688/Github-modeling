# 参考画像プリセット5着 (strawberry / lounge_cardigan / jersey_apron / snow_lounge / sweets_maid) で使う部品。
# 胸元の閉じたキャミソール、肩ひも、前だけのエプロン、ハート飾り、獣耳。ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】参考画像プリセット5着の部品。上から順に次のまとまり。
#   ハート       … heart、surface_hearts
#   胸元と肩ひも … trim_above、shoulder_path、ribbon_strap、strap_frill
#   エプロン     … sector_points → front_apron (縁は apron_frill)、bib (面の点は C_front)
#   耳と髪       … has_ears、cat_ears、ear_cover (中で _ear_faces)、hair_spot、hair_bows
#   スカートと飾り … tiered_skirt、neck_bow、high_waist、drop、yoke_frill、ribbon_decor、legband_decor
#   身頃         … chest_cover_z、camisole_bodice、neckline_frill、lift_off_skin、shoulder_straps
#   短パン       … split_shorts (中で split_leg、hug_leg、leg_hem)
#   その他       … press_under、wrist_cuffs、surface_lacing、back_tie、skirt_stripes、remove、cut_sleeve、settle_chest
#   P は _preset_parts.py、C は _cute_parts.py。
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _preset_parts as P

# 胸元の縁をここより下げない (基準の体の m。鎖骨 1.36 の少し下で、胸の谷間が出ない高さ)
CHEST_LIMIT_Z = 1.310


# ===== ハート飾り =====

# {
#   "責務": {"heart": "ふくらみのあるハート形の飾りを1つ付ける"},
#   "処理": ["ハートの輪郭を作る", "中心へ向かって縮めながら盛り上げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "n": "正面の向き", "size": "半幅 (m)", "rgb": "色", "w": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def heart(f, name, c, n, size, rgb, w="torso", part="other", hang=False):
    # 正面の向きから右・上・前の軸を作る
    right, up, front = P.bow_axes(n)
    ring = []
    # ハート形の式で輪郭 28 点を作る
    for i in range(28):
        a = 2 * math.pi * i / 28
        x = math.sin(a) ** 3
        y = (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) / 16
        ring.append((x * size, y * size))
    rows = []
    # 内側の輪ほど手前に出して、ふくらみを作る
    for k, d in ((1.0, 0.0), (0.96, 0.30), (0.72, 0.48), (0.34, 0.56), (0.02, 0.58)):
        rows.append([c + right * (x * k) + up * (y * k) + front * (d * size) for x, y in ring])
    f.grid(name, rows, f.mat(rgb, gloss=0.6), w, 0.0005, part=part, hang=hang)


# {
#   "責務": {"surface_hearts": "服の前面の指定位置にハート飾りを並べる"},
#   "処理": ["表面を探してハートを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "付ける先の列", "spots": "(左右位置, 基準の高さ) の列", "size": "半幅", "rgb": "色", "w": "ウェイト", "part": "部品の分類"},
#   "戻り値": []
# }
def surface_hearts(f, obs, spots, size, rgb, w="torso", part="sash"):
    lay = T.layer(f, obs)
    # 指定の位置の表面に点を取り、外向きに向ける
    for x, z in spots:
        p = lay(Vector((x, 0.3, f.z(z))), 0.001)
        n = Vector((p.x * 3, p.y - f.cy, 0)).normalized()
        heart(f, "heartbutton", p, n, size, rgb, w, part)


# ===== 胸元の縁と肩ひも =====

# {
#   "責務": {"trim_above": "服の指定の高さより上を切り取って、水平な胸元の縁を作る"},
#   "処理": ["高さの面で切る", "上の面を消す", "縁の頂点を角度順に並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃", "z": "残す上端 (この体の m)"},
#   "戻り値": {"edge": "上端の縁の点列 (一周)"}
# }
def trim_above(f, ob, z):
    # 高さ z で面を切り、上側の面を消す
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    bmesh.ops.delete(bm, context="FACES", geom=[p for p in bm.faces if p.calc_center_median().z > z])
    # 切り口の点を集め、角度順に並べて返す
    edge = [v.co.copy() for v in bm.verts if abs(v.co.z - z) < 1e-5]
    bm.to_mesh(ob.data)
    bm.free()
    edge.sort(key=lambda p: math.atan2(p.x, p.y - f.cy))
    return edge


# {
#   "責務": {"shoulder_path": "胸の前から肩を越えて背中へ渡る線を、下の服に沿わせて作る"},
#   "処理": ["前の上り、肩の上、後ろの下りの順に点を置く", "布の外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "put": "布の上へ移す関数", "s": "左右", "x0": "下端の左右位置", "x1": "肩の上の左右位置", "z0": "下端の基準の高さ", "gap": "浮き"},
#   "戻り値": {"pts": "前の下端から後ろの下端までの点列"}
# }
def shoulder_path(f, put, s, x0, x1, z0, gap):
    front, back = [], []
    # 前と後ろを、下から肩の高さまで 13 点ずつ作る
    for i in range(13):
        t = i / 12
        x = s * (x0 + (x1 - x0) * T.smooth01(t * 1.2))
        z = f.z(z0 + (1.362 - z0) * t)
        front.append(put(Vector((x, f.neck_y + 0.3, z)), gap))
        back.append(put(Vector((x, f.neck_y - 0.3, z)), gap))
    # 肩の上の 5 点
    top = [put(Vector((s * x1, f.neck_y + d, f.z(1.42))), gap) for d in (0.035, 0.015, -0.005, -0.025, -0.045)]
    # 首の後ろは真下への光線が体をすり抜けて腰の高さに当たることがあるので、低すぎる点は除く
    top = [q for q in top if q.z > f.z(1.30)]
    # 前、上、後ろ (逆順) の順につなぐ
    return front + top + back[::-1]


# {
#   "責務": {"ribbon_strap": "点列に沿う平たい肩ひもを作る"},
#   "処理": ["進む向きと体の外向きから幅の向きを決める", "3列の帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "点列", "width": "幅", "rgb": "色", "part": "部品の分類"},
#   "戻り値": {"rows": "左右の端と中央の点列"}
# }
def ribbon_strap(f, name, pts, width, rgb, part="strap"):
    rows = [[], [], []]
    # 道の向きと外向きから横の向きを求め、3 列にする。中央は少し浮かせる
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        out = (p - Vector((0, f.cy, min(p.z, f.z(1.30))))).normalized()
        side = d.cross(out).normalized() * (width / 2)
        for row, k in zip(rows, (-1, 0, 1)):
            row.append(p + side * k + out * (0.0012 if k == 0 else 0.0))
    f.grid(name, rows, f.mat(rgb), "torso", 0.0005, loop=False, part=part)
    return rows


# {
#   "責務": {"strap_frill": "肩ひもの外側に、肩の上ほど幅の広いフリルを立てる"},
#   "処理": ["外側の縁の点を取る", "肩の周りに絞る", "両端を細くしたフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "rows": "肩ひもの点列", "s": "左右", "width": "いちばん広い幅", "look": "(布の種類, 色, 縁の色)"},
#   "戻り値": []
# }
def strap_frill(f, name, rows, s, width, look):
    path = max((rows[0], rows[-1]), key=lambda r: sum(p.x * s for p in r))
    # フリルは肩の周りだけに付け、胸の下と背中の下はひもだけにする
    path = [p for p in path if p.z > f.z(1.215)]
    norms = [(p - Vector((0, f.cy, f.z(1.27)))).normalized() for p in path]
    # 胸の丸みへ潜らないように、外向きの成分を足して少し浮かせる
    path = [p + n * 0.0022 for p, n in zip(path, norms)]
    outs = [(Vector((s * 0.75, 0.0, 0.35)) + n * 0.55).normalized() for n in norms]
    # フリル幅は両端で細く、中央で太い
    size = lambda u: width * 0.85 * (0.12 + 0.88 * math.sin(math.pi * min(max(u, 0.0), 1.0)) ** 0.7)
    P.W.ruffle(f, name, path, outs, norms, size, 14, look, "torso", depth=0.18, part="trim", lobe=0.08)


# ===== エプロンと胸当て =====

# {
#   "責務": {"sector_points": "胴の前側の扇形の範囲で、下の服の外側の点の格子を作る"},
#   "処理": ["高さと角度ごとに外から光線を当てる", "横に並ぶ半径をならして外へ浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "下の服の列", "z0": "上端の基準の高さ", "z1": "下端の基準の高さ", "half0": "上端の半角 (度)", "half1": "下端の半角 (度)", "gap": "浮き", "n": "横の分割数", "k": "縦の分割数"},
#   "戻り値": {"rows": "上から下への点の列"}
# }
def sector_points(f, obs, z0, z1, half0, half1, gap, n=48, k=14):
    tree = P.W.surface_tree(obs)
    rows, prev = [], [0.0] * (n + 1)
    # 上から下へ k 段。扇形の角度の範囲で n+1 点
    for j in range(k):
        t = j / (k - 1)
        z = f.z(z0) + (f.z(z1) - f.z(z0)) * t
        half = math.radians(half0 + (half1 - half0) * t)
        dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in (half * (2 * i / n - 1) for i in range(n + 1))]
        # 下の服までの距離を測り、凹みを埋め、上の段より急に細くしない
        radii = [f._ray(tree, Vector((0, f.cy, z)), d, 0.6) or prev[i] for i, d in enumerate(dirs)]
        radii = P.level_radii(radii, 3)
        radii = [max(r, p - 0.003) for r, p in zip(radii, prev)]
        prev = radii
        rows.append([Vector((0, f.cy, z)) + d * (r + gap) for d, r in zip(dirs, radii)])
    return rows


# {
#   "責務": {"front_apron": "下の服に沿う丸裾の腰エプロンを、フリル付きで作る"},
#   "処理": ["前側の扇形に布を張る", "布にギャザーの縦波を形で付ける", "周りにフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z0": "上端", "z1": "下端", "halves": "(上端の半角, 下端の半角)", "look": "(布の種類, 色, 縁の色)", "width": "フリルの丈"},
#   "戻り値": {"rows": "張った格子"}
# }
def front_apron(f, name, z0, z1, halves, look, width=0.030):
    obs = P.objs(f, "skirt", "hem", "body", "sash")
    rows = sector_points(f, obs, z0, z1, halves[0], halves[1], 0.0022)
    n = len(rows[0]) - 1
    # 裾へ向かって波を付け、下の角を持ち上げる
    for j, row in enumerate(rows):
        t = j / (len(rows) - 1)
        for i, p in enumerate(row):
            d = Vector((p.x, p.y - f.cy, 0)).normalized()
            wave = 0.0042 * t ** 1.2 * (1 + math.sin(18 * math.pi * i / n + math.sin(i * 0.4)))
            up = 0.030 * t ** 4 * abs(2 * i / n - 1) ** 2.5            # 下の角を丸める
            row[i] = p + d * wave + Vector((0, 0, up))
    # スカートより内側へ入った点を外へ出してから張る
    under = P.W.surface_tree(P.objs(f, "skirt", "hem"))
    rows = [[P.W.outside(f, under, p, 0.0048) for p in row] for row in rows]
    m = P.cloth(f, look[0], look[1])
    f.grid(name, rows, m, f.skirt_weights, 0.0007, loop=False, part="apron", hang=True)
    apron_frill(f, name + "_frill", rows, look, width)
    return rows


# {
#   "責務": {"apron_frill": "エプロンの左右と下の縁に沿ってフリルを垂らす"},
#   "処理": ["左の端、下の端、右の端をつなぐ", "外へ開くフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "rows": "エプロンの格子", "look": "(布の種類, 色, 縁の色)", "width": "丈"},
#   "戻り値": []
# }
def apron_frill(f, name, rows, look, width):
    # 左の縁 → 下の縁 → 右の縁 の順に 1 本の道にする
    path = [r[0] for r in rows[2:-1]] + rows[-1] + [r[-1] for r in rows[-2:1:-1]]
    mid = Vector((0, f.cy, sum(p.z for p in rows[0]) / len(rows[0])))
    # 中央から外へ、下向きにフリルを開く
    outs = [((p - mid).normalized() * 0.5 + Vector((0, 0, -0.75))).normalized() for p in path]
    norms = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in path]
    P.W.ruffle(f, name, path, outs, norms, width, 26, look, f.skirt_weights, depth=0.16, part="apron", hang=True,
               lobe=0.08)


# {
#   "責務": {"bib": "胸当ての布を身頃に沿わせて作り、上の縁にフリルを立てる"},
#   "処理": ["胸の前の格子を身頃の外へ載せる", "布を張る", "上の縁のフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z0": "下端", "z1": "上端", "half0": "下の半幅", "half1": "上の半幅", "look": "(布の種類, 色, 縁の色)"},
#   "戻り値": {"rows": "下から上への格子"}
# }
def bib(f, name, z0, z1, half0, half1, look):
    body = next(o for o in P.objs(f, "body") if o.name.endswith("_body"))
    rows = []
    # 17 段、横 21 点を胸の表面に沿わせる
    for j in range(17):
        t = j / 16
        half = half0 + (half1 - half0) * t
        z = f.z(z0 + (z1 - z0) * t)
        rows.append([C_front(f, body, half * (i / 10 - 1), z, 0.0022) for i in range(21)])
    f.grid(name, rows, P.cloth(f, look[0], look[1]), "torso", 0.0007, loop=False, part="apron")
    # 上の縁にフリルを立てる
    top = rows[-1]
    P.W.ruffle(f, name + "_frill", top, [Vector((0, 0.12, 1)).normalized()] * len(top), [Vector((0, 1, 0))] * len(top),
               0.017, 9, look, "torso", depth=0.20, part="trim", lobe=0.10)
    return rows


# {
#   "責務": {"C_front": "胸の谷をまたいで張る布の前面の点を返す"},
#   "処理": ["_presetA_parts.front_y を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃", "x": "左右位置", "z": "この体の高さ", "gap": "浮き"},
#   "戻り値": {"p": "前面の点"}
# }
def C_front(f, ob, x, z, gap):
    # この中で import する (_presetA_parts の front_y を使う)。点が取れないときは T.layer で求める
    import _presetA_parts as A
    return A.front_y(f, ob, x, z, gap) or T.layer(f, [ob])(Vector((x, 0.3, z)), gap)


# ===== 獣耳と髪の飾り =====

# {
#   "責務": {"has_ears": "今の髪に獣耳があるかを調べる"},
#   "処理": ["耳の材質を持つ髪を探す"],
#   "引数": {},
#   "戻り値": {"found": "耳のある髪オブジェクトの列"}
# }
def has_ears():
    return [o for o in bpy.data.objects
            if o.type == "MESH" and any(m and m.name.startswith("ear_out") for m in o.data.materials)]


# {
#   "責務": {"cat_ears": "髪に獣耳が無いときだけ、猫耳を2つ足す"},
#   "処理": ["耳があれば何もしない", "外側と内側の三角の耳を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "outer": "外側の色", "inner": "内側の色"},
#   "戻り値": []
# }
def cat_ears(f, outer, inner):
    if has_ears():
        return
    # 頭の中心と、向きごとの半径
    c, radius = T.head_frame(f)
    for s in (1, -1):
        # 左右の耳の付け根と向き
        d = Vector((s * 0.55, 0.05, 0.83)).normalized()
        base = c + d * (radius(d) - 0.010)
        side = d.cross(Vector((0, 1, 0))).normalized()
        front = side.cross(d).normalized()
        front = front if front.y > 0 else -front
        # 外側の耳と、少し手前の内耳を作る
        for name, k, rgb, push in (("ear", 1.0, outer, 0.0), ("ear_in", 0.62, inner, 0.004)):
            rows = []
            # 付け根から先まで 9 段。先ほど細く薄くする
            for j in range(9):
                t = j / 8
                half = 0.044 * k * (1 - t ** 1.3) + 0.001
                deep = 0.018 * k * (1 - t) + 0.001
                mid = base + d * (0.082 * k * t + 0.006 * (1 - k)) + front * (push + 0.016 * (1 - k))
                rows.append([mid + side * (half * math.cos(a)) + front * (deep * math.sin(a))
                             for a in (2 * math.pi * i / 24 for i in range(24))])
            f.grid(name, rows, f.mat(rgb), lambda p: T.HEADW, 0.0008, part="hat")


# {
#   "責務": {"ear_cover": "髪の獣耳の面を写し取り、別の色の毛の耳カバーをかぶせる"},
#   "処理": ["耳の面だけを複製する", "法線の向きへ浮かせる", "縞の斑点を塗り分ける", "頭の骨に付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "fur": "毛の色", "inner": "内側の色", "spot": "斑点の色"},
#   "戻り値": []
# }
def ear_cover(f, fur, inner, spot):
    # 髪に耳が無ければ猫耳を足して終わり
    sources = has_ears()
    if not sources:
        cat_ears(f, fur, inner)
        return
    # 髪の耳の面を写し取り、3 色の材質を付ける
    for src in sources:
        verts, faces, slots = _ear_faces(src)
        mats = [f.mat(fur), f.mat(inner), f.mat(spot)]
        ob = f.mesh("earcover", verts, faces, mats[0], lambda p: T.HEADW, 0.0006, part="hat")
        ob.data.materials.append(mats[1])
        ob.data.materials.append(mats[2])
        # 内耳はそのまま、外側は式で作った模様で毛色と斑点に分ける
        for poly, k in zip(ob.data.polygons, slots):
            c = poly.center
            dots = math.sin(c.x * 260) * math.sin(c.z * 230 + c.x * 90) * math.sin(c.y * 210 + 1.0)
            poly.material_index = k if k else (2 if dots > 0.30 else 0)


# {
#   "責務": {"_ear_faces": "髪から耳の面を取り出して少し太らせる"},
#   "処理": ["耳の材質の面を選ぶ", "頂点を法線の向きへ出す"],
#   "引数": {"src": "耳を持つ髪オブジェクト"},
#   "戻り値": ["頂点の列", "面の列", "面ごとの材質番号 (0=外、1=内)"]
# }
def _ear_faces(src):
    me = src.data
    # 材質名で耳の面を見分ける (輪郭線用は除く)。内耳は 1、外側は 0
    kind = {i: (1 if m.name.startswith("ear_in") else 0) for i, m in enumerate(me.materials)
            if m and (m.name.startswith("ear_in") or m.name.startswith("ear_out")) and "_line" not in m.name}
    index, verts, faces, slots = {}, [], [], []
    # 耳の面だけ集め、法線の向きに少し太らせる
    for p in me.polygons:
        if p.material_index not in kind:
            continue
        for v in p.vertices:
            if v not in index:
                index[v] = len(verts)
                co = src.matrix_world @ me.vertices[v].co
                verts.append(co + me.vertices[v].normal * 0.0024)
        faces.append([index[v] for v in p.vertices])
        slots.append(kind[p.material_index])
    return verts, faces, slots


# {
#   "責務": {"hair_spot": "髪の外側の指定の向きの位置を返す"},
#   "処理": ["頭の中心から髪の外側までの距離を測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "d": "頭の中心からの向き", "gap": "浮き"},
#   "戻り値": ["位置", "外向き"]
# }
def hair_spot(f, d, gap=0.004):
    c, radius = T.head_frame(f)
    n = Vector(d).normalized()
    return c + n * (radius(n) + gap), n


# {
#   "責務": {"hair_bows": "髪の左右に小さなリボンを結ぶ"},
#   "処理": ["髪の外側の位置を測る", "立体リボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "色", "d": "右側の向き", "size": "輪の長さ", "tail": "垂れの長さ"},
#   "戻り値": []
# }
def hair_bows(f, rgb, d=(0.85, 0.35, 0.40), size=0.028, tail=0.055):
    for s in (1, -1):
        p, n = hair_spot(f, (s * d[0], d[1], d[2]))
        P.big_bow(f, "hairbow", p, n, size, P.cloth(f, "satin", rgb), lambda q: T.HEADW, tail=tail, part="other")


# ===== スカート、リボン、腰帯 =====

# {
#   "責務": {"tiered_skirt": "腰から広がる2段のスカートと裾の白フリルを作る"},
#   "処理": ["上の段を張る", "下の段を張る", "裾にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数", "rgb": "布の色", "edge": "縁の色", "frill": "裾のフリルの (布の種類, 色, 縁の色)", "split": "上の段が終わる割合", "width": "フリルの丈"},
#   "戻り値": {"rows": "下の段の格子"}
# }
def tiered_skirt(f, bell, rgb, edge, frill, split=0.66, width=0.032):
    m = P.cloth(f, "cotton", rgb)
    rows = P.skirt_tier(f, "skirt_bottom", bell, (split - 0.10, 1.0), m, edge, wave=(18, 0.008), part="hem")
    P.skirt_tier(f, "skirt_top", bell, (0.0, split), m, edge, lift=0.012, wave=(15, 0.009))
    # 下の段と上の段を重ね、下の裾に白フリル
    outs = bell(1.0)[1]
    P.ring_frill(f, "skirt_frill", [p + Vector((0, 0, 0.006)) for p in rows[-1]], outs, width, frill, 30, spread=0.3)
    return rows


# {
#   "責務": {"neck_bow": "胸元の服の表面に垂れ付きのリボンを結ぶ"},
#   "処理": ["表面の位置を測る", "垂れを服の外へ出しながら作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "x": "左右位置", "z": "基準の高さ", "size": "輪の長さ", "rgb": "色", "tail": "垂れの長さ"},
#   "戻り値": []
# }
def neck_bow(f, name, x, z, size, rgb, tail=0.06):
    obs = P.objs(f, "body", "collar", "apron", "trim", "sash")
    lay = T.layer(f, obs)
    p = lay(Vector((x, 0.3, f.z(z))), 0.008)
    P.big_bow(f, name, p, (x * 3, 1, 0.12), size, P.cloth(f, "satin", rgb), "torso", tail=tail,
              tree=P.W.surface_tree(obs), part="other")

# 表面に点を取ってリボンを作る

# {
#   "責務": {"high_waist": "スカートの上端に重ねて胸の下まで立ち上がる、体に沿った幅広の腰帯を作る"},
#   "処理": ["高さごとに身頃とスカートの外側を測る", "少し外へ出してならす", "帯を張り上下に縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "bottom_z": "下端の基準の高さ", "top_z": "上端の基準の高さ", "rgb": "布の色", "edge": "縁の色"},
#   "戻り値": {"rows": "下から上の輪"}
# }
def high_waist(f, name, bottom_z, top_z, rgb, edge):
    z0, z1 = f.z(bottom_z), f.z(top_z)
    obs = P.objs(f, "body", "skirt")
    rows = []
    for k in range(13):
        pts = C.ring_on(f, obs, z0 + (z1 - z0) * k / 12, 0.0018, n=144)[0]
        rows.append(P.W.smooth_points(pts, 3, closed=True))
    # 13 段の輪を測って帯にする
    f.grid(name, rows, P.cloth(f, "cotton", rgb), "torso", 0.0008, part="sash")
    for r in (rows[0], rows[-1]):
        P.trim(f, name + "_edge", r, 0.0024, edge, "torso", True, "sash")
    return rows
# 上下を縁取る


# {
#   "責務": {"drop": "名前が指定の接頭辞で始まる部品を衣装から取り除く"},
#   "処理": ["該当するオブジェクトを消す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "prefix": "接頭辞を除いた部品名の頭"},
#   "戻り値": []
# }
def drop(f, prefix):
    for o in [o for o in f.coll.objects if o.name.startswith(f.prefix + "_" + prefix)]:
        bpy.data.objects.remove(o, do_unlink=True)


# {
#   "責務": {"chest_cover_z": "胸の谷間が出ない胸元の下限の高さを返す"},
#   "処理": ["鎖骨の少し下の基準の高さをこの体の高さへ直す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"z": "胸元の縁がこれより下がらない高さ (この体の m)"}
# }
def chest_cover_z(f):
    return f.z(CHEST_LIMIT_Z)


# {
#   "責務": {"yoke_frill": "胸元の高い位置に、前を横切る下向きのフリルを渡す"},
#   "処理": ["胸の前面の点を横に並べる", "下向きのフリルと付け根の縫い目を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z": "付け根の基準の高さ", "width": "丈", "look": "(布の種類, 色, 縁の色)", "half": "半分の幅 (m)"},
#   "戻り値": []
# }
def yoke_frill(f, name, z, width, look, half=0.095):
    body = next(o for o in P.objs(f, "body") if o.name.endswith("_body"))
    xs = [half * (i / 16 - 1) for i in range(33)]
    path = [C_front(f, body, x, f.z(z) - 0.012 * (x / half) ** 2, 0.006) for x in xs]
    o = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in path]
    P.W.ruffle(f, name, path, [d * 0.16 + Vector((0, 0, -1)) for d in o], o, width, 13, look, "torso", depth=0.12,
               # 胸の前を横切る弧を作り、下向きのフリルと付け根の線を付ける
               part="trim", lobe=0.08)
    P.trim(f, name + "_seam", path, 0.0022, look[2], "torso", part="trim")


# {
#   "責務": {"ribbon_decor": "後から大きさと場所を変えられる飾りのリボンを登録する"},
#   "処理": ["outfit_decor の指定を作って衣装に積む"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "x": "左右位置 (基準の体の m、左右両方なら片側)", "z": "高さ (基準の体の m)", "size": "輪の長さ (m)", "rgb": "色", "side": "center か both", "tail": "垂れの長さの比", "at": "付ける面 (chest か back)"},
#   "戻り値": []
# }
def ribbon_decor(f, x, z, size, rgb, side="center", tail=1.1, at="chest"):
    f.decor.append({"type": "ribbon", "at": at, "side": side, "x": x, "z": z, "size": size, "color": rgb,
                    "tail": tail})


# {
#   "責務": {"legband_decor": "付け外しできる太ももの飾り帯を登録する"},
#   "処理": ["outfit_decor の足用チョーカーの指定を積む"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "帯の色", "frill": "フリルを付けるか", "z": "高さ (基準の体の m)", "size": "帯の幅 (m)", "side": "left / right / both"},
#   "戻り値": []
# }
def legband_decor(f, rgb, frill=False, z=0.705, size=0.012, side="left", cross=False):
    f.decor.append({"type": "legband", "side": side, "z": z, "size": size, "color": rgb, "frill": frill,
                    "cross": cross})


# ===== 身頃と肩ひも =====

# {
#   "責務": {"camisole_bodice": "胸元を谷間が出ない高さで閉じた、袖なしの身頃を作る"},
#   "処理": ["袖なしの身頃を作る", "襟ぐりと裾の余分な部品を外す", "下限の高さより上を水平に切る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "布の色", "name": "部品名の接頭辞", "hem_z": "裾の基準の高さ"},
#   "戻り値": {"edge": "胸元の縁の点列 (一周)"}
# }
def camisole_bodice(f, color, name, hem_z=1.02):
    # 袖なし・襟なしの身頃を作り、首と裾の縁の部品を消してから上を切る
    body = T.top(f, color, hem_z=hem_z, sleeve=0.0, ease=0.008, collar="none", neck=0.045, drape=0.85, name=name,
                 placket=False)
    drop(f, name + "_neck")
    drop(f, name + "_top_hem")
    drop(f, name + "_hem")
    return trim_above(f, body, chest_cover_z(f))


# {
#   "責務": {"neckline_frill": "胸元の縁の一周に小さなフリルを立てる"},
#   "処理": ["縁の点を少し外へ出す", "上向きの短いフリルと縁の線を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "edge": "胸元の縁の点列", "look": "(布の種類, 色, 縁の色)", "width": "丈"},
#   "戻り値": []
# }
def neckline_frill(f, name, edge, look, width=0.019):
    # 切り口の点を少し外へ出して、その上に小さなフリルを立てる
    outs = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in edge]
    path = [p + o * 0.0016 + Vector((0, 0, -0.004)) for p, o in zip(edge, outs)]
    P.W.ruffle(f, name, path, [Vector((0, 0, 1)) + o * 0.45 for o in outs], outs, width, 34, look, "torso",
               depth=0.16, closed=True, part="trim", lobe=0.08)
    P.trim(f, name + "_seam", path, 0.0016, look[2], "torso", True, "trim")


# {
#   "責務": {"lift_off_skin": "点列を細かくして、肌より内側や近すぎる点を肌の外へ出す"},
#   "処理": ["隣の点との間を分ける", "一番近い肌の面から法線の向きへ浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "pts": "点列", "gap": "肌からの浮き (m)"},
#   "戻り値": {"out": "直した点列"}
# }
def lift_off_skin(f, pts, gap):
    # 点の間を 3 分割する
    dense = [a.lerp(b, k / 3) for a, b in zip(pts, pts[1:]) for k in range(3)] + [pts[-1]]
    out = []
    for p in dense:
        loc, nor = f.torso.find_nearest(p)[:2]
        # 肌に近すぎる点は gap まで出す
        if loc is not None and (p - loc).dot(nor) < gap:
            p = loc + nor * gap
        out.append(p)
    return out


# {
#   "責務": {"shoulder_straps": "胸元の縁から肩を越えて背中の縁へつながる肩ひもを作る"},
#   "処理": ["左右のひもを肌と服に沿わせる", "指定があれば外側にフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "ひもの色", "width": "幅", "look": "フリルの (布の種類, 色, 縁の色) か None", "frill": "フリルの幅", "z0": "下端の基準の高さ"},
#   "戻り値": []
# }
def shoulder_straps(f, rgb, width=0.012, look=None, frill=0.030, z0=1.305):
    # 先に胸の谷を渡し、肌に沿わせる関数を作る
    settle_chest(f)
    skin = P.C.drape(f, P.objs(f, "body"))

    # {
    #   "責務": {"put": "服があれば服の上、無ければ肌の上へ点を載せる"},
    #   "処理": ["肌を前後か上から測る", "服の点と比べて外側を選ぶ"],
    #   "引数": {"p": "置きたい点", "gap": "浮き"},
    #   "戻り値": {"q": "載せた点"}
    # }
    def put(p, gap):
        front = 1 if p.y > f.neck_y else -1
        top = p.z > f.z(1.335)
        start = Vector((p.x, p.y, f.z(1.55))) if top else Vector((p.x, 0.7 * front, p.z))
        ray = Vector((0, 0, -1)) if top else Vector((0, -front, 0))
        hit = f.torso.ray_cast(start, ray)[0]
        if hit is None:
            return skin(p, gap)
        q = hit - ray * gap
        # 下に服があれば、肌と服のうち外側の方に載せる
        r = skin(p, gap)
        outer = (r.z > q.z) if top else ((r.y - q.y) * front > 0)
        return r if outer and (r - q).length < 0.05 else q

    # 左右の肩ひもを作り、指定があればフリルを付ける
    for s in (1, -1):
        path = lift_off_skin(f, shoulder_path(f, put, s, 0.066, 0.078, z0, 0.0026), 0.0030)
        rows = ribbon_strap(f, "strap_%d" % (s + 1), path, width, rgb)
        if look:
            strap_frill(f, "strapfrill_%d" % (s + 1), rows, s, frill, look)


# ===== 短パン =====

# {
#   "責務": {"hug_leg": "短パンの脚の部分を、脚の表面のすぐ外まで寄せる"},
#   "処理": ["股より下の頂点ごとに脚の中心から表面までの距離を測る", "それより外にある分を縮める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "短パンの脚の部品", "s": "左右", "gap": "脚からの浮き (m)"},
#   "戻り値": []
# }
def hug_leg(f, ob, s, gap=0.0016):
    knee, ankle = f.zs[2], f.zs[1]
    # 下へ行くほど強く寄せる。股の重なりは除く
    for v in ob.data.vertices:
        t = T.smooth01((f.z(0.860) - v.co.z) / 0.045)
        if t <= 0 or v.co.x * s < 0.010:          # 股の重なりは動かさない
            continue
        z = v.co.z
        # 高さから脚の中心位置を求める
        u = min(max((f.zs[3] - z) / (f.zs[3] - knee), 0), 1)
        u2 = min(max((knee - z) / (knee - ankle), 0), 1)
        c = Vector((s * T.interp(z, f.zs[1:4], f.leg_x[::-1]), 0.001 - 0.008 * u - 0.024 * u2, z))
        d = v.co - c
        dist = d.length
        # 脚の表面より離れた頂点を近づける
        hit = f._ray(f.legs[s], c, d.normalized(), 0.16) if dist > 0 else None
        if hit and dist > hit + gap:
            v.co = c + d.normalized() * (dist + (hit + gap - dist) * t)
    ob.data.update()


# {
#   "責務": {"split_shorts": "両脚が股で分かれ、脚ごとに裾がある短パンを共通の pants で作る"},
#   "処理": ["pants を作る", "ベルトやポケットを外す", "股下の内側を左右に離す", "脚ごとに裾の縁かフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "布の色", "hem_z": "裾の基準の高さ", "frill": "裾のフリルの (布の種類, 色, 縁の色) か None"},
#   "戻り値": []
# }
def split_shorts(f, color, hem_z=0.740, frill=None):
    # 共通の pants を作り、帯やボタンなどの飾りは消す
    T.pants(f, color=color, ankle_z=hem_z, waist_z=1.04, ease=0.0012, loose=0.0, band_color=color, name="shorts")
    for extra in ("belt", "buckle", "loop", "cargo", "fly", "waistbtn", "pocketline"):
        drop(f, "shorts_" + extra)
    # 脚ごとに、股を開き、肌へ寄せ、裾を付ける
    for ob in [o for o in f.coll.objects if o.name.startswith(f.prefix + "_shorts_leg")]:
        s = -1 if str(ob.get("part")).endswith("_L") else 1
        split_leg(f, ob, s)
        hug_leg(f, ob, s)
        leg_hem(f, ob, s, color, frill)


# {
#   "責務": {"split_leg": "股下の内側の布を自分の脚の側へ寄せて、左右の間を開ける"},
#   "処理": ["股より下の内側の頂点を、下ほど中央から離す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "片脚の布", "s": "左右の向き"},
#   "戻り値": []
# }
def split_leg(f, ob, s):
    # 下の方ほど中心線から離す
    for v in ob.data.vertices:
        low = T.smooth01((f.z(0.862) - v.co.z) / 0.035)
        least = 0.0006 + 0.0030 * low
        if low > 0 and v.co.x * s < least:
            v.co.x = s * least
    ob.data.update()


# {
#   "責務": {"leg_hem": "片脚の裾に折り返しの縁と、指定があればフリルを付ける"},
#   "処理": ["裾の輪を角度順に取り出す", "縁の線を通す", "フリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "片脚の布", "s": "左右の向き", "color": "布の色", "frill": "フリルの (布の種類, 色, 縁の色) か None"},
#   "戻り値": []
# }
def leg_hem(f, ob, s, color, frill):
    side = "R" if s > 0 else "L"
    # 一番下の頂点を集めて角度順に並べ、折り返しの縁とフリルを付ける
    low = min(v.co.z for v in ob.data.vertices)
    ring = [v.co.copy() for v in ob.data.vertices if v.co.z < low + 0.001]
    mid = sum(ring, Vector()) / len(ring)
    ring.sort(key=lambda p: math.atan2(p.x - mid.x, p.y - mid.y))
    outs = [Vector((p.x - mid.x, p.y - mid.y, 0)).normalized() for p in ring]
    P.trim(f, "shorts_hem_" + side, [p + o * 0.001 for p, o in zip(ring, outs)], 0.0022, T.shade_of(color, 0.7), side,
           True, "leg_" + side)
    if frill:
        P.W.ruffle(f, "shorts_frill_" + side, ring, [o * 0.3 + Vector((0, 0, -1)) for o in outs], outs, 0.018, 12,
                   frill, side, depth=0.14, closed=True, part="leg_" + side, lobe=0.08)


# ===== そのほかの手直しと飾り =====

# {
#   "責務": {"press_under": "下に着る部品が上の服から突き出ないように、服の内側へ押し込む"},
#   "処理": ["上の服の当たり判定を作る", "近くで外へ出ている頂点を、上の服の少し内側へ移す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lowers": "下の部品の列", "uppers": "上の服の列", "reach": "調べる距離", "gap": "内側へ残す間隔"},
#   "戻り値": []
# }
def press_under(f, lowers, uppers, reach=0.022, gap=0.0014):
    # 上の服の当たり判定
    tree = P.W.surface_tree(uppers)
    for ob in lowers:
        for v in ob.data.vertices:
            loc, nor, _, dist = tree.find_nearest(v.co, reach)
            if loc is None:
                continue
            # 法線を体の外向きにそろえる
            if nor.dot(loc - Vector((0, f.cy, min(loc.z, f.z(1.28))))) < 0:
                nor = -nor
            side = (v.co - loc).dot(nor)
            # 面の外にある (または近すぎる) 頂点だけを内側へ戻す
            if side > -gap and dist < abs(side) + 0.006:
                v.co = loc - nor * gap
        ob.data.update()


# {
#   "責務": {"wrist_cuffs": "手首に巻く別体の袖口 (フリルと留めボタン付き) を作る"},
#   "処理": ["腕の輪を2つ測って帯にする", "手の方へ開くフリルを付ける", "外側にボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rgb": "帯の色", "look": "フリルの (布の種類, 色, 縁の色)"},
#   "戻り値": []
# }
def wrist_cuffs(f, rgb, look):
    import _presetA_parts as A
    # 左右の手首に帯とフリル、一番前にボタン
    for s, side in ((1, "R"), (-1, "L")):
        near, radial = A.arm_ring(f, s, f.x(0.475), 0.0022)
        far = A.arm_ring(f, s, f.x(0.507), 0.0022)[0]
        f.grid("wristband_" + side, [near, far], f.mat(rgb), "arm", 0.0005, part="cuff_" + side)
        P.W.ruffle(f, "wristfrill_" + side, far, [d * 0.5 + Vector((s, 0, 0)) for d in radial], radial, 0.020, 11,
                   look, "arm", depth=0.15, closed=True, part="cuff_" + side, lobe=0.08)
        i = max(range(len(near)), key=lambda i: radial[i].y)
        f.button("wristbutton_" + side, (near[i] + far[i]) / 2, radial[i], 0.0048, f.mat((232, 200, 214), gloss=0.8),
                 "arm", part="cuff_" + side)


# {
#   "責務": {"surface_lacing": "服の表面に沿う交差した編み上げひもを通す"},
#   "処理": ["段ごとに斜めの2本を表面へ載せる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "下の服の列", "x": "中心の左右位置", "zs": "段の基準の高さ (上から)", "half": "半幅", "rgb": "色", "w": "ウェイト", "gap": "浮き"},
#   "戻り値": []
# }
def surface_lacing(f, obs, x, zs, half, rgb, w="torso", gap=0.0035):
    lay = T.layer(f, obs)
    # 隣り合う高さの間で、2 本のひもが左右に交差する
    for a, b in zip(zs, zs[1:]):
        for d in (1, -1):
            pts = [lay(Vector((x + d * half * (1 - 2 * t / 8), 0.3, f.z(a + (b - a) * t / 8))), gap) for t in range(9)]
            f.tube("lacing", pts, 0.0022, f.mat(rgb), w, part="strap")


# {
#   "責務": {"back_tie": "エプロンや腰帯を背中で結んだ蝶結びを作る"},
#   "処理": ["背中の表面の位置を測る", "後ろ向きの大きなリボンと垂れを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z": "基準の高さ", "size": "輪の長さ", "tail": "垂れの長さ", "rgb": "色"},
#   "戻り値": []
# }
def back_tie(f, name, z, size, tail, rgb):
    obs = P.objs(f, "body", "skirt", "hem", "sash")
    lay = T.layer(f, obs)
    # 背中の表面に点を取ってリボンを結ぶ
    p = lay(Vector((0.0, -0.3, f.z(z))), 0.007)
    P.big_bow(f, name, p, (0, -1, 0), size, P.cloth(f, "satin", rgb), f.skirt_weights, tail=tail,
              tree=P.W.surface_tree(obs), part="sash", hang=True)


# {
#   "責務": {"skirt_stripes": "スカートの段の裾に沿う白い二本線を付ける"},
#   "処理": ["段の格子の下の方の輪を外へ出して細い帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "段の格子 (上から下)", "rgb": "線の色"},
#   "戻り値": []
# }
def skirt_stripes(f, rows, rgb):
    # 裾から 6 行目と 4 行目の高さに、太さの違う 2 本の線
    for j, width in ((len(rows) - 6, 0.0026), (len(rows) - 4, 0.0016)):
        ring = [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0016 for p in rows[j]]
        P.trim(f, "skirt_stripe", ring, width, rgb, f.skirt_weights, True, "hemline", True)


# {
#   "責務": {"remove": "使わない部品を消す"},
#   "処理": ["オブジェクトをファイルから外す"],
#   "引数": {"ob": "消すオブジェクト"},
#   "戻り値": []
# }
def remove(ob):
    bpy.data.objects.remove(ob, do_unlink=True)


# {
#   "責務": {"cut_sleeve": "袖の肩側を切り落として別袖にする"},
#   "処理": ["指定の左右位置の面で切る", "肩側の面を消す"],
#   "引数": {"ob": "袖", "s": "左右の向き", "x": "残し始める左右位置 (この体の m)"},
#   "戻り値": []
# }
def cut_sleeve(ob, s, x):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    # x で面を切り、肩側を消す
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(s * x, 0, 0), plane_no=(1, 0, 0))
    bmesh.ops.delete(bm, context="FACES", geom=[p for p in bm.faces if p.calc_center_median().x * s < x])
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"settle_chest": "胸の布を重ねる前に、身頃の胸の谷を先に渡しておく"},
#   "処理": ["組み立て後に行われる胸渡しと同じ処理を身頃へ先にかける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def settle_chest(f):
    T.bridge_chest([o for o in f.coll.objects if o.get("part") == "body"], f.z(1.19), f.z(1.32), f.cy)
