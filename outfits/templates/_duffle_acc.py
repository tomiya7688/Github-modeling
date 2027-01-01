# ダッフルコートの衣装の小物 (マフラー、ショートパンツ、虎柄の獣耳、ひまわりの髪飾り)。
# ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】ダッフルコート衣装の小物。呼び口は公開名の 4 つ。
#   muffler   … マフラー (中で _wrap、_tail_rows、_fringe。道すじは _wrap_path、_smooth_ring)
#   shorts    … ショートパンツ (中で _plain_pants、_trim_hip、_split_leg、_tidy_leg、_pull_in、_hem_loop)
#   ears      … 虎柄の獣耳 (中で _ear_rows、_ear_colors、_ear_tufts)
#   sunflower … ひまわりの髪飾り (花びらは _petal)
import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T

RED, RED_D = (184, 58, 40), (150, 40, 32)
NAVY, GREEN = (52, 64, 98), (112, 180, 76)
LOW_WRAP = (0.070, 0.063, 1.392, 0.036, 0.025)  # 下の巻き (_wrap_path の指定)
SHORTS_HEM = 0.755                              # 裾の高さ (基準の体の m)
TAN, STRIPE, PINK, FLUFF = (218, 176, 112), (104, 72, 52), (232, 156, 160), (250, 244, 232)


# ===== マフラー =====

# {
#   "責務": {"_smooth_ring": "一周の値を元より小さくせずにならす"},
#   "処理": ["隣と平均して大きい方を残す", "最後にもう一度ならす"],
#   "引数": {"v": "一周の値の列"},
#   "戻り値": {"v": "ならした列"}
# }
def _smooth_ring(v):
    n = len(v)
    # 周りより凹んだ値を平均まで持ち上げる (24 回)
    for _ in range(24):
        v = [max(v[i], (v[i - 2] + v[i - 1] + v[i] + v[(i + 1) % n] + v[(i + 2) % n]) / 5) for i in range(n)]
    # 仕上げに全体を軽くならす
    for _ in range(8):
        v = [(v[i - 1] + 2 * v[i] + v[(i + 1) % n]) / 4 for i in range(n)]
    return v


# {
#   "責務": {"_wrap_path": "首に巻くマフラー 1 周分の中心線を返す"},
#   "処理": ["前を下げた楕円を作る", "肩では上へ、胸では外へ布をよける", "高さと半径をならす"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定", "spec": "(横の半径, 前後の半径, 後ろの高さ, 前の下がり, 断面の高さの半分)", "n": "点の数"},
#   "戻り値": {"path": "一周の点列"}
# }
def _wrap_path(f, tree, spec, n):
    rx, ry, z, dip, hh = spec
    zs, rs, dirs = [], [], []
    # 首を一周しながら点を決める。front は前で 1 になる重み (前ほど下げる)
    for k in range(n):
        a = 2 * math.pi * k / n
        front = max(0.0, math.cos(a)) ** 2
        p = Vector((math.sin(a) * rx, math.cos(a) * ry, f.z(z) - dip * front))
        d = Vector((p.x, p.y, 0)).normalized()
        r = math.hypot(p.x, p.y)
        # 胸より内側なら外へ出す
        for dz in (-hh * 0.7, 0.0):            # 胸の面より内側にならないように
            axis = Vector((0, f.neck_y, p.z + dz))
            hit = tree.ray_cast(axis + d * 0.3, -d, 0.3)[0]
            if hit is not None and math.cos(a) > 0.6:
                r = max(r, (hit - axis).length + 0.015)
        # 上から光線を当て、肩があればその上に載せる
        top = tree.ray_cast(Vector((d.x * r, f.neck_y + d.y * r, f.z(1.55))), Vector((0, 0, -1)))[0]
        zs.append(max(p.z, top.z + hh * 0.55) if top is not None and top.z > f.z(1.25) else p.z)
        rs.append(r)
        dirs.append(d)
    # 高さと半径をならして点にする
    zs, rs = _smooth_ring(zs), _smooth_ring(rs)
    return [Vector((d.x * r, f.neck_y + d.y * r, h)) for d, r, h in zip(dirs, rs, zs)]


# {
#   "責務": {"_wrap": "厚みと巻きじわのあるマフラーを首に 1 周巻く"},
#   "処理": ["中心線に沿って潰れた楕円の断面を並べる", "断面をねじれる溝で波打たせる"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定", "name": "部品名", "spec": "_wrap_path の指定", "twist": "溝の位相"},
#   "戻り値": []
# }
def _wrap(f, tree, name, spec, twist):
    rows, n, m = [], 96, 32
    hh = spec[4]
    # 中心線の各点に、じわの付いた楕円の断面を置く
    for k, c in enumerate(_wrap_path(f, tree, spec, n)):
        a = 2 * math.pi * k / n
        out = Vector((math.sin(a), math.cos(a), 0))
        up = (Vector((0, 0, 1)) + out * 0.45).normalized()      # 上ほど外へ倒れて肩に載る
        side = (out - up * out.dot(up)).normalized()
        row = []
        for i in range(m):
            q = 2 * math.pi * i / m
            fold = max(0.0, math.sin(q * 3 + twist + 2.2 * math.sin(a * 2 + twist) + a * 2)) ** 0.5
            swell = 0.80 + 0.24 * fold + 0.07 * math.sin(a * 5 + twist * 2 + q)
            row.append(c + (side * (math.cos(q) * 0.017) + up * (math.sin(q) * hh)) * swell)
        rows.append(row)
    # 最初の輪を足して閉じる
    rows.append(rows[0])
    f.grid(name, rows, f.mat(RED), "torso", 0.0009, part="other")


# {
#   "責務": {"_tail_rows": "胸の前へ垂れるマフラーの端の断面の輪を作る"},
#   "処理": ["根元を下の巻きにつなぐ", "服の面に沿って下げる", "1 枚の面に縦の折れを付ける"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定"},
#   "戻り値": {"rows": "上から下への列", "lows": "下端の点"}
# }
def _tail_rows(f, tree):
    path = _wrap_path(f, tree, LOW_WRAP, 96)
    # 下の巻きの前左を、垂れの根元にする
    knot = min(path[:24] + path[72:], key=lambda p: abs(p.x + 0.050))     # 下の巻きの前左
    rows, last = [], None
    # 上から下へ 33 段。下ほど外へ寄り、幅が広がる
    for k in range(33):
        t = k / 32
        z = f.z(1.392 - 0.290 * t)
        cx, half = -0.048 - 0.050 * T.smooth01(t / 0.5), 0.022 + 0.011 * t
        tie = 1 - T.smooth01(t / 0.22)
        row = []
        # 横 17 点を胸の表面に合わせて置く
        for i in range(17):
            v = i / 8 - 1
            x = cx + half * v
            h = tree.ray_cast(Vector((x, 0.7, z)), Vector((0, -1, 0)))[0]
            y = h.y if h else (last[i] if last else 0.06)
            fold = 0.0050 * math.sin(v * 4.6 + t * 3.0) * (0.3 + 0.7 * t) + 0.0022 * math.sin(t * 19 + v * 2.2) * t
            p = Vector((x, y + 0.0085 + fold, z))
            # 根元は巻きの中へ差し込み、そこから服の面へ下ろす
            row.append(p.lerp(Vector((knot.x + half * v * 0.8, knot.y + 0.008, knot.z)), tie))
        last = [p.y - 0.0085 for p in row]
        rows.append(row)
    return rows, rows[-1]


# {
#   "責務": {"_fringe": "マフラーの端に房を付ける"},
#   "処理": ["下端に沿って長さをずらした細い房を垂らす"],
#   "引数": {"f": "体型情報 Fit", "lows": "下端の点"},
#   "戻り値": []
# }
def _fringe(f, lows):
    # 端に 14 本の房を、長さと揺れを変えて垂らす
    for i in range(14):
        a = lows[1].lerp(lows[-2], i / 13)
        j = min(int(i / 13 * 14) + 1, len(lows) - 1)
        a.y = lows[j].y
        length = 0.036 + 0.006 * math.sin(i * 2.7)
        sway = 0.0035 * math.sin(i * 1.9)
        pts = [a + Vector((0, 0, 0.003)), a + Vector((sway * 0.4, 0.001, -length * 0.5)), a + Vector((sway, 0, -length))]
        f.tube("muffler_fringe", pts, 0.0019, f.mat(RED if i % 2 else RED_D), "torso", part="other", line=0.0003)


# {
#   "責務": {"muffler": "首に二重に巻いて端を垂らした赤いマフラーを作る"},
#   "処理": ["下の巻きと上の巻き", "垂れた端と房"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定"},
#   "戻り値": []
# }
def muffler(f, tree):
    # 下と上の 2 周を巻き、垂れと房を付ける
    _wrap(f, tree, "muffler_low", LOW_WRAP, 0.4)
    _wrap(f, tree, "muffler_high", (0.053, 0.048, 1.427, 0.020, 0.022), 2.6)
    rows, lows = _tail_rows(f, tree)
    f.grid("muffler_tail", rows, f.mat(RED), "torso", 0.0004, loop=False, part="other")
    _fringe(f, lows)


# ===== ショートパンツ =====

# {
#   "責務": {"_plain_pants": "共通のズボンを短丈で作り、デニム向けの飾りと塗りを外す"},
#   "処理": ["T.pants を短丈で呼ぶ", "ベルト・前あき・ポケットを消す", "無地の紺にする"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": {"parts": "腰と左右の脚のオブジェクト"}
# }
def _plain_pants(f):
    # 今ある部品を覚えて、共通のズボンを作る
    before = set(f.coll.objects)
    T.pants(f, color=NAVY, ankle_z=SHORTS_HEM, waist_z=0.955, loose=0.004, name="shorts")
    parts = {}
    # 腰と脚の本体だけ残して紺にし、飾りは消す
    for o in [o for o in f.coll.objects if o not in before]:
        if o["part"] in ("hip", "leg_R", "leg_L") and len(o.data.polygons) > 100 and "line" not in o.name:
            o.data.materials[0] = f.mat(NAVY)
            parts[o["part"]] = o
        else:
            bpy.data.objects.remove(o)
    return parts


# {
#   "責務": {"_leg_axis": "脚の骨から指定の高さの軸の点を求める"},
#   "処理": ["股・ひざ・足首の骨を高さで補間する"],
#   "引数": {"f": "体型情報 Fit", "s": "左右の向き", "z": "高さ (この体の m)"},
#   "戻り値": {"point": "軸の点"}
# }
def _leg_axis(f, s, z):
    side = "R" if s > 0 else "L"
    # 脚の 3 本の骨の位置から、z がどの区間かを選んで軸の点を補間する
    a, b, c = (f.arm.data.bones["J_Bip_%s_%s" % (side, n)].head_local for n in ("UpperLeg", "LowerLeg", "Foot"))
    hi, lo = (a, b) if z > b.z else (b, c)
    p = lo.lerp(hi, min(max((z - lo.z) / (hi.z - lo.z), 0.0), 1.0))
    return Vector((p.x, p.y, z))


# {
#   "責務": {"_split_leg": "片脚の筒を股で左右に分け、裾を股と脇で上げた形にする"},
#   "処理": ["反対の脚への重なりを戻す", "内またと脇の裾を持ち上げる"],
#   "引数": {"f": "体型情報 Fit", "ob": "脚のオブジェクト", "s": "左右の向き"},
#   "戻り値": []
# }
def _split_leg(f, ob, s):
    # 股の高さより下の頂点だけを作り替える
    top, low = f.z(0.882), f.z(SHORTS_HEM)
    for v in ob.data.vertices:
        p = v.co
        if p.z >= top:
            continue
        # 軸から見た横向きの度合い (side) を求める
        d = p - _leg_axis(f, s, p.z)
        side = s * d.x / max(math.hypot(d.x, d.y), 1e-6)
        # 股より下は中央に細いすき間を残し、脚ごとの筒にする
        k = T.smooth01((top - p.z) / (top - f.z(0.855)))
        inner = -0.0012 + 0.0038 * T.smooth01((f.z(0.830) - p.z) / 0.03)    # 股の近くは左右が合わさる
        p.x = s * (s * p.x + (max(s * p.x, inner) - s * p.x) * k)
        # 裾の高さを股側と脇側で持ち上げ、その裾に合わせて縦に縮める
        hem = low + (f.z(0.838) - low) * max(0.0, -side) ** 5 + (f.z(0.772) - low) * max(0.0, side) ** 8
        p.z = top - (top - p.z) * (top - hem) / (top - low)
    ob.data.update()


# {
#   "責務": {"_pull_in": "腰と脚が重なる高さで布を内へ寄せ、面の交差と上着からの突き抜けを防ぐ"},
#   "処理": ["指定の高さの範囲で脚の軸へ向けて寄せる"],
#   "引数": {"f": "体型情報 Fit", "ob": "対象オブジェクト", "amount": "寄せる量 (m)", "weight": "高さから 0〜1 を返す関数"},
#   "戻り値": []
# }
def _pull_in(f, ob, amount, weight):
    # 重み weight に応じて、脚の軸へ向けて amount まで寄せる
    for v in ob.data.vertices:
        k = weight(v.co.z)
        if k > 0:
            d = v.co - _leg_axis(f, 1 if v.co.x > 0 else -1, v.co.z)
            v.co -= Vector((d.x, d.y, 0)).normalized() * (amount * k)
    ob.data.update()


# {
#   "責務": {"_tidy_leg": "脚の筒の細かい凹凸をならし、腰に隠れて重なる上の面を消す"},
#   "処理": ["裾以外の頂点をならす", "股より上に隠れる面を削除する"],
#   "引数": {"f": "体型情報 Fit", "ob": "脚のオブジェクト"},
#   "戻り値": []
# }
def _tidy_leg(f, ob):
    # 境目以外の頂点をならし、上の隠れる面を消す
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    inner = [v for v in bm.verts if not v.is_boundary]
    for _ in range(10):
        bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    hidden = [p for p in bm.faces if min(v.co.z for v in p.verts) > f.z(0.896)]
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"_hem_loop": "脚の筒の下の開口を一周の点列にする"},
#   "処理": ["境目の辺を集める", "低い方の輪を順にたどる"],
#   "引数": {"ob": "脚のオブジェクト"},
#   "戻り値": {"pts": "裾の一周の点列"}
# }
def _hem_loop(ob):
    # 端の辺 (面が片側だけの辺) を集める
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    left = {e for e in bm.edges if e.is_boundary}
    # 一番低い点から辺を順にたどる
    start = min((v for e in left for v in e.verts), key=lambda v: v.co.z)   # 一番低い輪が裾
    pts, v = [], start
    while True:
        e = next((e for e in v.link_edges if e in left), None)
        if e is None:
            break
        left.remove(e)
        pts.append(v.co.copy())
        v = e.other_vert(v)
    bm.free()
    return pts


# {
#   "責務": {"_trim_hip": "脚の筒の内側に隠れる腰の下の面を消す"},
#   "処理": ["指定の高さより下の面を削除する"],
#   "引数": {"f": "体型情報 Fit", "ob": "腰のオブジェクト"},
#   "戻り値": []
# }
def _trim_hip(f, ob):
    bm = bmesh.new()
    # 裾側の面を消す (脚の筒と重なる所)
    bm.from_mesh(ob.data)
    hidden = [p for p in bm.faces if max(v.co.z for v in p.verts) < f.z(0.872)]
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"shorts": "両脚に分かれた紺のショートパンツに緑の裾線を付ける"},
#   "処理": ["共通のズボンを短丈で作る", "股の底を上げる", "脚を左右に分ける", "裾に沿って縁を通す"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def shorts(f):
    # ズボンを作り、腰の底を持ち上げて整える
    parts = _plain_pants(f)
    for v in parts["hip"].data.vertices:              # 腰の底が脚の間へ垂れないようにする
        v.co.z = max(v.co.z, f.z(0.850))
    _pull_in(f, parts["hip"], 0.0030, lambda z: T.smooth01((f.z(0.91) - z) / 0.025))
    _trim_hip(f, parts["hip"])
    # 左右の脚を股で分けて整え、裾に緑の線を付ける
    for s, side in ((1, "R"), (-1, "L")):
        ob = parts["leg_" + side]
        _split_leg(f, ob, s)
        _tidy_leg(f, ob)
        _pull_in(f, ob, 0.0028, lambda z: T.smooth01((z - f.z(0.835)) / 0.025))
        w = lambda p, side=side: f.skirt_weights(p, 0.99, 0.15) if p.z > f.z(0.86) else f.weights_at(p, side)
        f.tube("shorts_piping", _hem_loop(ob), 0.0022, f.mat(GREEN), w, closed=True, part="trim", line=0.0004)


# ===== 虎柄の獣耳 =====

# {
#   "責務": {"_ear_rows": "くぼみのある獣耳の断面の輪を作る"},
#   "処理": ["根元から先へ幅を細める", "後ろはふくらませ、前はくぼませる"],
#   "引数": {"base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": {"rows": "根元から先への輪"}
# }
def _ear_rows(base, up, side, front):
    rows = []
    # 付け根から先まで 17 段。先ほど細い
    for j in range(17):
        t = j / 16
        hw = 0.043 * (1 - t ** 1.7) ** 0.9 + 0.0012
        c = base + up * (0.084 * t)
        # 後ろの面は外へ膨らませ、前の面は内側をへこませて一周にする
        back = [c + side * (hw * u) - front * (0.024 * (1 - u * u) * (1 - t * 0.8) + 0.002)
                for u in (i / 8 - 1 for i in range(17))]
        face = [c + side * (hw * u) + front * (0.008 * u * u * (1 - t) - 0.004 * (1 - u * u) + 0.0015)
                for u in (1 - i / 8 for i in range(17))]
        rows.append(back + face[1:-1])
    return rows


# {
#   "責務": {"_ear_colors": "獣耳の面に内側の桃色と虎の縞を塗り分ける"},
#   "処理": ["材質を足す", "面の位置で番号を選ぶ"],
#   "引数": {"f": "体型情報 Fit", "ob": "耳のメッシュ", "base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": []
# }
def _ear_colors(f, ob, base, up, side, front):
    # 縞の色と内側の桃色を材質に足す
    me = ob.data
    me.materials.append(f.mat(STRIPE))
    me.materials.append(f.mat(PINK))
    # 面の位置 (t は高さ、u は横) で、桃色・縞・地の色を選ぶ
    for poly in me.polygons:
        d = poly.center - base
        t, u = d.dot(up) / 0.084, d.dot(side) / (0.043 * max(1 - (d.dot(up) / 0.084) ** 1.7, 0.05) ** 0.9)
        wave = t + 0.10 * abs(u)
        striped = any(abs(wave - c) < 0.050 * min(1.0, abs(u) * 2.2) for c in (0.30, 0.56, 0.80))
        if poly.normal.dot(front) > 0.1 and abs(u) < 0.66 - 0.1 * t and t < 0.78:
            poly.material_index = 2
        else:
            poly.material_index = 1 if striped else 0


# {
#   "責務": {"_ear_tufts": "耳の内側に白い毛の束を生やす"},
#   "処理": ["根元の外寄りから先の細い束を何本か伸ばす"],
#   "引数": {"f": "体型情報 Fit", "base": "根元の中心", "up": "耳の向き", "side": "横の向き", "front": "前の向き"},
#   "戻り値": []
# }
def _ear_tufts(f, base, up, side, front):
    # 耳の内側に 11 本の白い毛束。向きと長さを少しずつ変える
    for i in range(11):
        u = i / 5 - 1
        root = base + side * (0.024 * u) + up * (0.006 + 0.008 * abs(u)) + front * 0.003
        length = 0.014 + 0.012 * abs(u) + 0.004 * math.sin(i * 2.3)
        d = (up + side * (u * 0.75) + front * 0.20).normalized()
        rows = []
        for t, r in ((0.0, 0.0038), (0.35, 0.0032), (0.7, 0.0018), (1.0, 0.0001)):
            c = root + d * (length * t)
            rows.append([c + (side * math.cos(a) + front * math.sin(a) * 0.6) * r for a in (k * math.pi / 3 for k in range(6))])
        f.grid("ear_tuft", rows, f.mat(FLUFF), lambda p: T.HEADW, 0.0004, part="hat")


# {
#   "責務": {"ears": "虎柄の獣耳を頭の左右に付ける"},
#   "処理": ["髪の外側を測る", "耳の形と塗り分けと毛を作る"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def ears(f):
    # 頭の中心と半径から、左右の耳の付け根と向きを決める
    c, radius = T.head_frame(f)
    for s in (1, -1):
        d = Vector((s * 0.66, 0.24, 0.72)).normalized()
        base = c + d * (radius(d) - 0.006)
        up = Vector((s * 0.45, 0.0, 0.89)).normalized()
        front = Vector((0, 1, 0))
        front = (front - up * front.dot(up)).normalized()
        side = up.cross(front).normalized()
        # 形を作り、色を塗り分け、毛を足す
        ob = f.grid("ear", _ear_rows(base, up, side, front), f.mat(TAN), lambda p: T.HEADW, 0.0009, part="hat")
        _ear_colors(f, ob, base, up, side, front)
        _ear_tufts(f, base, up, side, front)


# ===== ひまわりの髪飾り =====

# {
#   "責務": {"_petal": "反った花びらや葉を 1 枚作る"},
#   "処理": ["根元から先へ幅を変えて中央を盛り上げる"],
#   "引数": {"f": "体型情報 Fit", "name": "部品名", "c": "根元", "d": "伸びる向き", "n": "表の向き", "length": "長さ", "width": "幅の半分", "rgb": "色"},
#   "戻り値": []
# }
def _petal(f, name, c, d, n, length, width, rgb):
    # 向き d に伸びる 5 段の花びら。中ほどが幅広
    side = n.cross(d).normalized()
    rows = []
    for t, k in ((0.0, 0.35), (0.3, 0.9), (0.6, 1.0), (0.85, 0.65), (1.0, 0.04)):
        p = c + d * (length * t) + n * (0.0022 * math.sin(math.pi * t))
        rows.append([p - side * width * k, p + n * 0.0012 * k, p + side * width * k])
    f.grid(name, rows, f.mat(rgb), lambda p: T.HEADW, 0.00045, loop=False, part="hat")


# {
#   "責務": {"sunflower": "左の髪にひまわりの髪飾りを付ける"},
#   "処理": ["髪の外側の位置を決める", "葉、二重の花びら、盛り上がった芯を作る"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def sunflower(f):
    # 左の髪の位置と、その面内の 2 軸
    c, radius = T.head_frame(f)
    n = Vector((-0.88, 0.45, 0.12)).normalized()
    p = c + n * (radius(n) + 0.004)
    u = n.orthogonal().normalized()
    v = n.cross(u)
    # 葉を 2 枚
    for a in (3.6, 5.2):
        d = Vector((math.cos(a) * -0.6, math.cos(a) * -0.6, math.sin(a))).normalized()
        d = (d - n * d.dot(n)).normalized()
        _petal(f, "flower_leaf", p - n * 0.001, d, n, 0.030, 0.008, (96, 156, 70))
    # 花びらを 2 層
    for layer, count, length, rgb in ((0.0010, 13, 0.022, (238, 196, 70)), (0.0032, 13, 0.018, (252, 222, 104))):
        for i in range(count):
            a = 2 * math.pi * (i + layer * 160) / count
            d = u * math.cos(a) + v * math.sin(a)
            _petal(f, "flower_petal", p + n * layer + d * 0.004, d, n, length - 0.004, 0.0038, rgb)
    # 中心と種
    f.button("flower_core", p + n * 0.0048, n, 0.0078, f.mat((136, 90, 50)), lambda q: T.HEADW, part="hat")
    for i in range(7):
        a = 2 * math.pi * i / 6
        d = (u * math.cos(a) + v * math.sin(a)) * (0.0036 if i < 6 else 0.0)
        f.button("flower_seed", p + d + n * 0.0090, n, 0.0014, f.mat((92, 60, 38)), lambda q: T.HEADW, part="hat")
