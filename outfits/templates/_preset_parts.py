# プリセット服4着で共通に使う部品: 釣鐘形のスカート、段、フリル、立体リボン、ケープ、ブーツ、頭飾り。
"""preset_*.py が使う部品。衣装の一覧には出ない (ファイル名が _ で始まる)。高さは基準の体の m。"""
#
# 【このファイルの地図】preset_*.py が共通で使う部品。上から順に次のまとまり。
#   準備       … objs (部品集め)、cloth (材質)
#   スカート   … skirt_bell (形) → skirt_tier (段。中で tier_rows)、ring_frill、lace_ring
#   帯と裾の色 … trim、split_hem、color_hem、ruffle
#   リボン     … on_body、place、bow_axes、big_bow (中で bow_loop、bow_tail、bow_knot)、gem
#   袖口       … sleeve_end → cuff_ruffle
#   ケープ     … cape_rows (中で cape_radius、level_radii)
#   ブーツ     … boot_shafts (中で shaft_rows、leg_ring、boot_laces)
#   頭飾りと腰 … head_arc → headdress、waist_belt、fluff
#   足もと     … weld_socks、tuck_feet
#   背中と仕上げ … back_opening、back_lacing、strap_path → frill_straps、cover_underwear、bridge_top、finish
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _wamaid_cloth as W
import _wamaid_folds as D

GOLD = (226, 184, 92)
N = 160


# ===== 準備 (部品集めと材質) =====

# {
#   "責務": {"objs": "衣装の中から指定の部品のオブジェクトを集める"},
#   "処理": ["part 属性が一致するものを選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "parts": "部品名の列"},
#   "戻り値": {"objs": "一致したオブジェクトの列"}
# }
def objs(f, *parts):
    return [o for o in f.coll.objects if o.get("part") in parts]


# {
#   "責務": {"cloth": "布の種類に合った材質を返す"},
#   "処理": ["_wamaid_cloth の材質を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "kind": "cotton / satin / kimono", "rgb": "色", "ops": "塗り指示の列"},
#   "戻り値": {"m": "材質"}
# }
def cloth(f, kind, rgb, ops=()):
    return W.fabric(f, kind, rgb, ops, size=(512, 512))


# ===== 釣鐘形のスカートと段 =====

# {
#   "責務": {"skirt_bell": "腰の形から裾の楕円へなめらかに広がるスカートの輪を返す関数を作る"},
#   "処理": ["身頃の腰まわりを測ってならす", "裾の楕円までの半径を高さで混ぜる", "腰骨の高さでは体より外にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "waist_z": "上端", "hem_z": "下端", "rx": "裾の左右半径", "ry": "裾の前後半径", "power": "広がり方 (小さいほど腰から丸く出る)"},
#   "戻り値": {"at": "割合 (0 が腰) を受けて (輪の点, 外向き) を返す関数"}
# }
def skirt_bell(f, waist_z, hem_z, rx, ry, power=0.65):
    # 腰の高さで身頃の外を一周測り、軸からの距離を控える
    top, bottom = f.z(waist_z), f.z(hem_z)
    pts, outs = C.ring_on(f, objs(f, "body"), top, 0.0055, n=N)
    base = [(p - Vector((0, f.cy, top))).length for p in W.smooth_points(pts, 6, closed=True)]
    # お尻の断面は一度測ったら使い回す
    hips = {}

    # {
    #   "責務": {"at": "指定の高さの割合の輪を返す"},
    #   "処理": ["腰と裾の半径を混ぜる", "体の断面より内側へ入れない"],
    #   "引数": {"t": "腰からの割合"},
    #   "戻り値": ["輪の点", "外向き"]
    # }
    def at(t):
        # t は 0 が腰、1 が裾
        z = top + (bottom - top) * t
        # 高めの位置では胴の断面も測る
        if z > f.z(0.86) and round(z, 3) not in hips:
            hips[round(z, 3)] = f.section([f.torso], z, f.cy, n=N)
        sec = hips.get(round(z, 3))
        ring = []
        # 腰の半径から裾の楕円の半径へ徐々に移る (power で広がり方が決まる)
        for i, d in enumerate(outs):
            end = 1 / math.hypot(d.x / rx, d.y / ry)
            r = base[i] + (end - base[i]) * max(t, 0.0) ** power
            # 胴より内側にはしない
            if sec:
                r = max(r, sec[i] + 0.006)
            ring.append(Vector((0, f.cy, z)) + d * r)
        return ring, outs

    return at


# {
#   "責務": {"tier_rows": "スカート1段の格子を、ひだの凹凸を付けて作る"},
#   "処理": ["輪を積む", "裾へ向かって波を深くする", "縫い目から走るしわを形で足す"],
#   "引数": {"bell": "輪を返す関数", "span": "(上端の割合, 下端の割合)", "lift": "外へ浮かせる距離", "wave": "(波の数, 裾の波の深さ)", "seed": "乱れの種", "cy": "胴の前後中心"},
#   "戻り値": {"rows": "上から下の格子"}
# }
def tier_rows(bell, span, lift, wave, seed, cy):
    # wave は (ひだの数, 深さ)。上から下へ 33 段
    rows, (count, depth) = [], wave
    for j in range(33):
        s = j / 32
        ring, outs = bell(span[0] + (span[1] - span[0]) * s)
        row = []
        for i, (p, o) in enumerate(zip(ring, outs)):
            # ひだの位相。少し揺らして不ぞろいにする。seed の長さで段ごとにずれる
            ph = 2 * math.pi * count * i / len(ring)
            ph += 0.8 * math.sin(3 * 2 * math.pi * i / len(ring) + len(seed))
            # ひだは下ほど深い
            fold = math.sin(ph) * depth * s ** 1.2
            row.append(p + o * (lift * min(s * 4, 1.0) + fold) + Vector((0, 0, -0.004 * math.cos(ph) * s ** 3)))
        rows.append(row)
    # 布のしわを足す
    creases = D.gathers(seed, 26, 0.008, 0.0045)
    folded = D.fold_rows(rows, creases, True, lambda p: Vector((p.x, p.y - cy, 0)))
    # 上端の数列はしわを効かせない (腰で内側へ入ると体がのぞく)
    return [[a.lerp(b, min(j / 5, 1.0)) for a, b in zip(r, q)] for j, (r, q) in enumerate(zip(rows, folded))]


# {
#   "責務": {"skirt_tier": "スカートの段を張り、裾に細い縁を通す"},
#   "処理": ["格子を作る", "布を張る", "裾の縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "bell": "輪を返す関数", "span": "(上端, 下端) の割合", "m": "材質", "edge": "裾の縁の色", "lift": "外へ浮かせる距離", "wave": "(波の数, 深さ)", "part": "skirt か hem"},
#   "戻り値": {"rows": "張った格子 (裾の手前に細い列がある)"}
# }
def skirt_tier(f, name, bell, span, m, edge, lift=0.0, wave=(14, 0.012), part="skirt"):
    # 裾に細い列を足してから張り、その列を縁の色で塗る
    rows = split_hem(tier_rows(bell, span, lift, wave, name, f.cy))
    ob = f.grid(name, rows, m, f.skirt_weights, 0.0006, part=part, hang=True)
    color_hem(f, ob, rows, edge)
    return rows


# {
#   "責務": {"ring_frill": "輪の全体か一部にフリルを垂らす"},
#   "処理": ["指定の範囲の点を取る", "外へ開きながら下がるフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "ring": "付け根の輪", "outs": "外向き", "width": "丈", "look": "(布の種類, 色, 縁の色)", "waves": "波の数", "spread": "外への開き", "lift": "浮かせる距離", "sector": "使う番号の列 (None で一周)"},
#   "戻り値": []
# }
def ring_frill(f, name, ring, outs, width, look, waves, spread=0.35, lift=0.0, sector=None):
    # sector を指定すると輪の一部だけを使う
    ids = range(len(ring)) if sector is None else sector
    path = [ring[i % len(ring)] + outs[i % len(ring)] * lift for i in ids]
    o = [outs[i % len(ring)] for i in ids]
    ruffle(f, name, path, [d * spread + Vector((0, 0, -1)) for d in o], o, width, waves, look, f.skirt_weights,
             depth=0.17, closed=sector is None, part="hem", hang=True, lobe=0.10)


# {
#   "責務": {"lace_ring": "透かし模様の細いレースを輪に垂らす"},
#   "処理": ["型のレース付きフリルを浅いひだで作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "ring": "付け根の輪", "outs": "外向き", "width": "丈", "rgb": "色", "spread": "外への開き", "lift": "浮かせる距離"},
#   "戻り値": []
# }
def lace_ring(f, name, ring, outs, width, rgb, spread=0.3, lift=0.002):
    # 少し外に置いた輪から、下向き斜め外へレースを垂らす
    path = [p + o * lift for p, o in zip(ring, outs)]
    f.frill(name, path, [o * spread + Vector((0, 0, -1)) for o in outs], outs, width, None, f.skirt_weights,
            pleats=44, part="hem", hang=True, lace=rgb)


# ===== 細い帯、裾の塗り分け、フリル =====

# {
#   "責務": {"trim": "点列に沿う、厚みの無い1枚の細い帯を通す"},
#   "処理": ["各点で胴の軸から外向きと進む向きを出す", "直交する向きへ幅を取って面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "点列", "r": "帯の半分の幅", "rgb": "色", "weights": "ウェイト", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか", "gloss": "つや"},
#   "戻り値": []
# }
def trim(f, name, pts, r, rgb, weights="torso", closed=False, part="trim", hang=False, gloss=0.0):
    pts = list(pts)
    n = len(pts)
    # 点ごとに道の向きと外向きを求め、両側に r だけ離した 2 列を作る
    left, right = [], []
    for i, p in enumerate(pts):
        d = (pts[(i + 1) % n if closed else min(i + 1, n - 1)] - pts[i - 1 if (closed or i) else 0]).normalized()
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        side = d.cross(out)
        side = side.normalized() * r if side.length > 1e-4 else Vector((0, 0, r))
        left.append(p - side)
        right.append(p + side)
    # 一周させる場合は始点をもう一度足す
    if closed:
        left.append(left[0])
        right.append(right[0])
    f.grid(name, [left, right], f.mat(rgb, gloss=gloss), weights, 0, loop=False, part=part, hang=hang)


# {
#   "責務": {"split_hem": "塗り分け用に、格子の裾の手前へ細い列を足す"},
#   "処理": ["裾の少し手前を補間した列を差し込む"],
#   "引数": {"rows": "上から下の格子"},
#   "戻り値": {"rows": "細い列を足した格子"}
# }
def split_hem(rows):
    # 裾から 2.2mm 手前に点を足す
    near = [a.lerp(b, max(0.0, 1 - 0.0022 / max((b - a).length, 1e-4))) for a, b in zip(rows[-2], rows[-1])]
    return rows[:-1] + [near, rows[-1]]


# {
#   "責務": {"color_hem": "裾の細い列の面を縁の色で塗り分ける"},
#   "処理": ["裾の点だけでできた面を探して材質番号を替える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "対象オブジェクト", "rows": "格子", "rgb": "縁の色"},
#   "戻り値": []
# }
def color_hem(f, ob, rows, rgb):
    # 裾の 2 列に含まれる頂点を集める
    edge = {tuple(round(c, 5) for c in p) for r in rows[-2:] for p in r}
    # 縁の色の材質を足し、その頂点だけでできた面に割り当てる
    slot = len(ob.data.materials)
    ob.data.materials.append(f.mat(rgb))
    for poly in ob.data.polygons:
        if all(tuple(round(c, 5) for c in ob.data.vertices[i].co) in edge for i in poly.vertices):
            poly.material_index = slot


# {
#   "責務": {"ruffle": "厚みも縁の管も無い1枚の丸いフリルを付ける"},
#   "処理": ["波打つ格子を作る", "先の細い列だけを縁の色にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "path": "付け根の点", "outs": "広がる向き", "norms": "波打つ向き", "width": "丈 (数値か関数)", "waves": "波の数", "look": "(布の種類, 色, 縁の色)", "weights": "ウェイト", "depth": "波の深さ", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか", "lobe": "先の出入りの大きさ"},
#   "戻り値": {"ob": "フリル"}
# }
def ruffle(f, name, path, outs, norms, width, waves, look, weights, depth=0.2, closed=False, part="trim",
           hang=False, lobe=0.1):
    # フリルの格子はほかの部品 (_wamaid_cloth) で作る
    rows = W.ruffle_rows(f, path, outs, norms, width, waves, depth, closed, sum(map(ord, name)), lobe)
    if closed:
        rows.append(rows[0])
    # 付け根→先の列が並んでいるので、縁の列を足すために向きを入れ替える
    # 裾の色を付けるための列を足して張り、塗り分ける
    cols = split_hem([list(c) for c in zip(*rows)])
    ob = f.grid(name, cols, cloth(f, look[0], look[1]), weights, 0.0004, loop=False, part=part, hang=hang)
    color_hem(f, ob, cols, look[2])
    return ob


# ===== 置き場所の計算とリボン =====

# {
#   "責務": {"on_body": "服の前面か背面に沿う点列を作る"},
#   "処理": ["指定の (x, 高さ) の列を細かくして表面へ当てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "下の服", "path": "(x, 基準の高さ) の列", "gap": "浮き", "front": "前側か", "n": "点の数"},
#   "戻り値": {"pts": "表面の点列"}
# }
def on_body(f, ob, path, gap, front=True, n=24):
    # 道すじを n 点にならし、表面に当たった点だけ返す
    dense = f.V.resample([Vector((x, 0, f.z(z))) for x, z in path], n)
    pts = [f.surface(ob, p.x, p.z, front=front, gap=gap) for p in dense]
    return [p for p in pts if p is not None]


# {
#   "責務": {"place": "リボンなどの局所座標を世界座標にする関数を作る"},
#   "処理": ["正面の向きから右と上の軸を作る"],
#   "引数": {"c": "中心", "normal": "正面の向き"},
#   "戻り値": {"put": "(右, 上, 前) を受けて点を返す関数"}
# }
def place(c, normal):
    # c を原点にした右・上・前の座標
    r, u, n = bow_axes(normal)
    return lambda x, y, z: c + r * x + u * y + n * z


# {
#   "責務": {"bow_axes": "正面の向きから右・上・前の軸を返す"},
#   "処理": ["上向きとの外積を取る"],
#   "引数": {"normal": "正面の向き"},
#   "戻り値": ["右", "上", "前"]
# }
def bow_axes(normal):
    n = Vector(normal).normalized()
    # 右は上向きと正面の両方に直角な向き
    r = Vector((0, 0, 1)).cross(n).normalized()
    return r, n.cross(r), n


# {
#   "責務": {"bow_loop": "結び目から膨らんで戻る、折りじわのあるリボンの輪を片側作る"},
#   "処理": ["手前の面と奥の面を一周の輪にする", "結び目で幅をしぼり折り目を寄せる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "put": "座標の関数", "s": "左右", "size": "輪の長さ", "m": "材質", "w": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def bow_loop(f, name, put, s, size, m, w, part, hang):
    rows = []
    # 結び目から出て戻る 1 周を 33 点。u は 0 が結び目、1 が先
    for j in range(33):
        a = 2 * math.pi * j / 32
        u = (1 - math.cos(a)) / 2
        # その位置の幅の半分と奥行き
        half = size * (0.10 + 0.27 * math.sin(math.pi / 2 * min(u * 1.25, 1.0)) ** 1.4)
        depth = size * 0.15 * math.sin(a) * math.sin(math.pi * min(u * 0.9 + 0.05, 1.0)) ** 0.5
        row = []
        # 幅方向 13 点。折りじわを入れ、先の角を少し丸める
        for i in range(13):
            v = i / 6 - 1
            crease = size * 0.045 * math.cos(v * 4.4) * (1 - 0.75 * u)
            end = 1 - 0.12 * v * v * u ** 4
            row.append(put(s * size * u * end, v * half + size * 0.10 * u, depth + crease + size * 0.05))
        rows.append(row)
    f.grid(name, rows, m, w, 0.0008, loop=False, part=part, hang=hang)


# {
#   "責務": {"bow_tail": "結び目から垂れる、波打つ先割れの帯を作る"},
#   "処理": ["下へ広がる帯を作る", "下の服があれば外へ出す", "先を V 字に切る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "put": "座標の関数", "s": "左右", "size": "輪の長さ", "length": "垂れの長さ", "m": "材質", "w": "ウェイト", "tree": "下の服の BVH 木か None", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": {"rows": "帯の格子"}
# }
def bow_tail(f, name, put, s, size, length, m, w, tree, part, hang):
    rows = []
    # 上 (j=0) から下へ 25 段
    for j in range(25):
        t = j / 24
        # 下ほど幅広
        half = size * (0.09 + 0.17 * t ** 0.7)
        row = []
        for i in range(9):
            v = i / 4 - 1
            # 先を V 字に割る切れ込みと、波打ち
            notch = length * 0.14 * (1 - abs(v)) * t ** 8
            wave = size * 0.07 * math.sin(v * 3.6 + t * 4) * (0.3 + t)
            p = put(s * (size * 0.08 + size * 0.55 * t ** 1.2) + v * half, -length * t + notch,
                    size * 0.03 + wave * 0.6)
            # tree があれば服の外へ逃がす
            row.append(W.outside(f, tree, p, 0.008 + max(wave, 0)) if tree else p)
        rows.append(row)
    f.grid(name, rows, m, w, 0.0008, loop=False, part=part, hang=hang)
    return rows


# {
#   "責務": {"big_bow": "厚みのある立体リボン (輪2つ・垂れ2本・結び目) を作る"},
#   "処理": ["左右の輪を作る", "垂れがあれば作る", "結び目を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "結び目の位置", "normal": "正面の向き", "size": "輪の長さ", "m": "材質", "w": "ウェイト", "tail": "垂れの長さ (0 で無し)", "tree": "垂れを外へ出す相手", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": {"tails": "垂れの格子の列"}
# }
def big_bow(f, name, c, normal, size, m, w="torso", tail=0.0, tree=None, part="other", hang=False):
    put, tails = place(c, normal), []
    # 左右の輪と垂れ、最後に結び目
    for s in (1, -1):
        bow_loop(f, name + "_loop", put, s, size, m, w, part, hang)
        if tail:
            tails.append(bow_tail(f, name + "_tail", put, s, size, tail, m, w, tree, part, hang))
    bow_knot(f, name, put, size, m, w, part, hang)
    return tails


# {
#   "責務": {"bow_knot": "リボンの中央に巻いた結び目を作る"},
#   "処理": ["横に絞った丸い筒を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "put": "座標の関数", "size": "輪の長さ", "m": "材質", "w": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def bow_knot(f, name, put, size, m, w, part, hang):
    rows = []
    # 中央が少し細い筒を 9 段作る
    for j in range(9):
        y = (j / 8 - 0.5) * size * 0.34
        r = size * (0.13 + 0.03 * math.cos(y / size * 9))
        rows.append([put(math.cos(a) * r, y, size * 0.09 + math.sin(a) * r * 0.9)
                     for a in (2 * math.pi * i / 20 for i in range(20))])
    # 両端を 1 点に閉じる
    rows = [[put(0, -size * 0.19, size * 0.09)] * 20] + rows + [[put(0, size * 0.19, size * 0.09)] * 20]
    f.grid(name + "_knot", rows, m, w, 0.0007, part=part, hang=hang)


# {
#   "責務": {"gem": "金の台座に載った宝石を付ける"},
#   "処理": ["台座を置く", "丸い石を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "p": "位置", "r": "半径", "rgb": "石の色", "w": "ウェイト", "normal": "正面の向き"},
#   "戻り値": []
# }
def gem(f, name, p, r, rgb, w="torso", normal=(0, 1, 0)):
    n = Vector(normal).normalized()
    # 台座を置き、少し手前に石を置く
    f.button(name + "_base", p, n, r * 1.45, f.mat(GOLD, gloss=0.9), w)
    f.button(name, p + n * r * 0.55, n, r, f.mat(rgb, gloss=1.0), w)


# ===== 袖口 =====

# {
#   "責務": {"sleeve_end": "袖口の断面の輪を返す"},
#   "処理": ["袖の先の頂点を角度順に並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "右なら 1、左なら -1"},
#   "戻り値": ["輪の点", "軸から外向き"]
# }
def sleeve_end(f, s):
    # その側の袖の一番先の頂点を集め、角度順に並べる
    sl = next(o for o in objs(f, "sleeve_R" if s > 0 else "sleeve_L") if "_sleeve" in o.name)
    end = max(v.co.x * s for v in sl.data.vertices)
    near = [v.co.copy() for v in sl.data.vertices if v.co.x * s > end - 0.003]
    c = sum(near, Vector()) / len(near)
    near.sort(key=lambda p: math.atan2(p.y - c.y, p.z - c.z))
    return near, [Vector((0, p.y - c.y, p.z - c.z)).normalized() for p in near]


# {
#   "責務": {"cuff_ruffle": "両手首に、手の方へ広がるフリルの袖口を付ける"},
#   "処理": ["袖口の輪を取る", "少し内側からフリルを広げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "width": "丈", "look": "(布の種類, 色, 縁の色)", "flare": "外への開き", "back": "付け根を袖の内側へ戻す距離", "name": "部品名"},
#   "戻り値": []
# }
def cuff_ruffle(f, width, look, flare=0.55, back=0.006, name="cuffruffle"):
    for s, side in ((1, "R"), (-1, "L")):
        # 袖口の輪を少し手前に引いた所から、手の方へ開くフリル
        ring, out = sleeve_end(f, s)
        path = [p + d * 0.001 - Vector((s * back, 0, 0)) for p, d in zip(ring, out)]
        ruffle(f, name + side, path, [d * flare + Vector((s, 0, 0)) for d in out], out, width, 9, look, "arm",
                 depth=0.16, closed=True, part="cuff_" + side, lobe=0.08)


# ===== ケープ =====

# {
#   "責務": {"cape_radius": "ケープの1点の水平半径を、下の服より外になるように求める"},
#   "処理": ["楕円の半径にひだの波を足す", "胴の服に当たるなら外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "身頃の BVH 木", "d": "向き", "z": "高さ", "t": "首からの割合", "size": "(左右の半径, 前後の半径)", "wave": "(ひだの数, 深さの比)", "a": "角度"},
#   "戻り値": {"r": "半径"}
# }
def cape_radius(f, tree, d, z, t, size, wave, a):
    # 首から裾へ広がる楕円に波を足す
    rx, ry = 0.040 + (size[0] - 0.040) * t ** 0.8, 0.040 + (size[1] - 0.040) * t ** 0.8
    r = 1 / math.hypot(d.x / rx, d.y / ry) * (1 + wave[1] * t ** 1.4 * math.sin(a * wave[0]))
    # 下の服より内側なら外へ出す
    for dz in (-0.012, 0.0, 0.012):
        hit = f._ray(tree, Vector((0, f.cy, z + dz)), d, 0.3)
        if hit and abs(d.y) > 0.4:
            r = max(r, hit + 0.016)
    return r


# {
#   "責務": {"level_radii": "胸の左右の山と谷を埋めて、布がまっすぐ垂れる半径の列にする"},
#   "処理": ["周りの大きい値を取る", "平均してならし、元より内側へは入れない"],
#   "引数": {"radii": "横に並んだ半径の列", "reach": "調べる幅"},
#   "戻り値": {"radii": "ならした半径の列"}
# }
def level_radii(radii, reach=9):
    n = len(radii)
    near = lambda a, i: a[max(i - reach, 0):min(i + reach + 1, n)]
    high = [max(near(radii, i)) for i in range(n)]
    return [max(r, sum(near(high, i)) / len(near(high, i)) * 0.985) for i, r in enumerate(radii)]


# {
#   "責務": {"cape_rows": "首から二の腕へ垂れる、前開きのケープの格子を作る"},
#   "処理": ["首の輪から外へ広げる", "下の服の上に載せて胸の下はまっすぐ垂らす", "前を角度で開ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "size": "(左右, 前後) の裾の半径", "drop": "(横の下がり, 前後の下がり)", "gape": "(首の開き角, 裾の開き角)", "wave": "(ひだの数, 深さの比)", "n": "横の分割数"},
#   "戻り値": {"rows": "首から裾への格子"}
# }
def cape_rows(f, size, drop, gape, wave=(14, 0.04), n=96):
    # 下の服に載せる関数と身頃の当たり判定
    lay = T.layer(f, objs(f, "body", "sleeve_R", "sleeve_L", "collar"))
    body = next(o for o in objs(f, "body") if o.name.endswith("_body"))
    tree = BVHTree.FromPolygons([v.co for v in body.data.vertices], [list(p.vertices) for p in body.data.polygons])
    rows, reach = [], {}
    # 首から裾まで 24 段
    for j in range(24):
        t = j / 23
        # g は前の開き角。下へ行くと gape の 2 つ目の値になる
        row, g = [], gape[0] + (gape[1] - gape[0]) * t
        for i in range(n + 1):
            a = g + (2 * math.pi - 2 * g) * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            # 前後の中央ほど長く垂らす
            z = f.z(1.418) - (drop[0] + (drop[1] - drop[0]) * abs(d.y) ** 1.5) * t ** 1.3
            # 上の段より内側へ戻らないようにする
            r = max(cape_radius(f, tree, d, z, t, size, wave, a), reach.get(i, 0.0))
            reach[i] = r
            row.append((d, z, r))
        # 周方向の凹みを埋める
        radii = level_radii([r for _, _, r in row])
        ring, row = row, []
        # 点にして、下の服より内側なら持ち上げる
        for (d, z, _), r in zip(ring, radii):
            p = Vector((d.x * r, f.cy + d.y * r, z))
            near = lay(p, 0.012)
            if near.z > p.z and abs(d.y) < 0.75:
                p.z = near.z
            row.append(p)
        rows.append(row)
    return rows


# ===== ブーツ =====

# {
#   "責務": {"leg_ring": "脚の表面から浮かせた一周の輪を返す"},
#   "処理": ["脚の中心を2回の測定で合わせる", "周りから光線を当てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右", "z": "この体の高さ", "gap": "浮き", "n": "分割数"},
#   "戻り値": ["輪の点", "中心"]
# }
def leg_ring(f, s, z, gap, n=40):
    # 高さに応じて脚の中心の左右位置を補間する
    u = T.smooth01((z - f.zs[1]) / max(f.zs[2] - f.zs[1], 1e-3))
    c = Vector((s * (f.leg_x[2] + (f.leg_x[1] - f.leg_x[2]) * u), 0.0, z))
    dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    # 測った点の平均を取り直して、中心を脚の中へ合わせる (2 回)
    for _ in range(2):
        radii = [f._ray(f.legs[s], c, d, 0.11) or 0.035 for d in dirs]
        hits = [c + d * r for d, r in zip(dirs, radii)]
        c = sum(hits, Vector()) / n
        c.z = z
    # 合わせた中心から測り直し、gap だけ外に置く
    radii = [f._ray(f.legs[s], c, d, 0.11) or 0.035 for d in dirs]
    return [c + d * (r + gap) for d, r in zip(dirs, radii)], c


# {
#   "責務": {"shaft_rows": "足首からはき口まで、出っ張りをならした筒の格子を作る"},
#   "処理": ["高さごとに脚の輪を測る", "一部だけ飛び出す測定値を上下の値に抑える", "足首のしわを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右", "z0": "下端", "z1": "上端"},
#   "戻り値": {"rows": "下から上の格子"}
# }
def shaft_rows(f, s, z0, z1):
    # 30 段の輪を測る
    zs = [z0 + (z1 - z0) * j / 29 for j in range(30)]
    rings = [leg_ring(f, s, z, 0.0) for z in zs]
    radii = [[(p - c).to_2d().length for p in ring] for ring, c in rings]
    rows = []
    for j, (ring, c) in enumerate(rings):
        t, row = j / 29, []
        # 足首の上あたりに小さなしわを付ける
        crease = 0.0028 * math.sin(t * 60) * math.exp(-((t - 0.17) / 0.11) ** 2)
        for i, p in enumerate(ring):
            # 上下 7 段より出っ張った所はならす
            r = min(radii[j][i], max(radii[max(j - 7, 0)][i], radii[min(j + 7, 29)][i]))
            row.append(c + (p - c).normalized() * (r + 0.0062 + crease + 0.002 * t ** 6))
        rows.append(row)
    return rows


# {
#   "責務": {"boot_laces": "ブーツの前に交差する編み上げひもを通す"},
#   "処理": ["前の端の点をたどって左右から交差させる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "side": "R か L", "rows": "筒の格子", "rgb": "色"},
#   "戻り値": []
# }
def boot_laces(f, side, rows, rgb):
    # 各段の一番前の点を使う
    fronts = [max(ring, key=lambda p: p.y) + Vector((0, 0.002, 0)) for ring in rows]
    # 4 段おきに、左右から斜めに渡す
    for k in range(3, 26, 4):
        for d in (1, -1):
            pts = [fronts[k] + Vector((-0.011 * d, -0.001, 0)), fronts[k + 2] + Vector((0, 0.001, 0)),
                   fronts[min(k + 4, 29)] + Vector((0.011 * d, -0.001, 0))]
            trim(f, "boot_lace_" + side, pts, 0.0013, rgb, side, part="shoes_" + side)


# {
#   "責務": {"boot_shafts": "靴の上に足首からの筒を重ねてブーツにする"},
#   "処理": ["筒を張る", "はき口の縁を付ける", "前の編み上げを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top_z": "はき口の高さ", "rgb": "色", "edge": "縁の色", "laces": "編み上げを付けるか"},
#   "戻り値": []
# }
def boot_shafts(f, top_z, rgb, edge, laces=True):
    # 両足に筒と上の縁を作り、指定があればひもを通す
    for s, side in ((1, "R"), (-1, "L")):
        rows = shaft_rows(f, s, f.z(0.092), f.z(top_z))
        f.grid("boot_" + side, rows, f.mat(rgb, gloss=0.08), side, 0.0009, part="shoes_" + side)
        trim(f, "boot_top_" + side, rows[-1], 0.0035, edge, side, True, "shoes_" + side)
        if laces:
            boot_laces(f, side, rows, edge)


# ===== 頭飾り =====

# {
#   "責務": {"head_arc": "髪の外側に沿う、左右の耳を結ぶ弧を作る"},
#   "処理": ["向きごとに髪の外の距離を測る", "ならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tilt": "前後の傾き (正で前)", "span": "左右の角度 (度)", "gap": "浮き"},
#   "戻り値": ["弧の点", "頭の中心から外向き"]
# }
def head_arc(f, tilt=0.25, span=72, gap=0.006):
    # 頭の形 (中心と方向ごとの半径) を取り、弧の点を置く
    c, radius = T.head_frame(f)
    pts = []
    for i in range(49):
        th = math.radians(-span + 2 * span * i / 48)
        d = Vector((math.sin(th), tilt, math.cos(th))).normalized()
        pts.append(c + d * (radius(d) + gap))
    # なめらかにして、外向きも返す
    pts = W.smooth_points(pts, 14)
    return pts, [(p - c).normalized() for p in pts]


# {
#   "責務": {"headdress": "フリルを2列並べたカチューシャと両脇のリボンを作る"},
#   "処理": ["前向きと後ろ向きのフリルを立てる", "帯を通す", "両端にリボンと垂れひもを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "look": "(布の種類, フリルの色, 縁の色)", "band": "帯の色", "ribbon": "リボンの色", "pompom": "玉飾りの色か None"},
#   "戻り値": {"ends": "弧の両端の点"}
# }
def headdress(f, look, band, ribbon, pompom=None):
    pts, dirs = head_arc(f)
    head = lambda p: T.HEADW
    # 前後に傾けた 2 列のフリル
    for name, lean, width in (("hd_front", 0.45, 0.030), ("hd_back", -0.45, 0.026)):
        ruffle(f, name, pts, [d + Vector((0, lean, 0)) for d in dirs], [Vector((0, 1, 0))] * len(pts), width, 17,
                 look, head, depth=0.20, part="trim", lobe=0.12)
    # 土台の帯
    f.tube("headband", [p + d * 0.003 for p, d in zip(pts, dirs)], 0.0075, f.mat(band), head, part="other")
    # 両端に大きいリボン、指定があれば玉飾り
    for i, s in ((0, -1), (-1, 1)):
        p = pts[i] + Vector((0, 0.022, 0))
        big_bow(f, "hd_bow", p, (s * 0.4, 1, 0), 0.030, cloth(f, "satin", ribbon), head, tail=0.10, part="other")
        if pompom:
            C.pom(f, "hd_pom", p + Vector((s * 0.012, 0.004, -0.040)), 0.017, pompom, head)
    return pts[0], pts[-1]


# ===== 腰帯と毛の縁 =====

# {
#   "責務": {"waist_belt": "スカートの上端と胴をつなぐ、体に沿った腰帯を作る"},
#   "処理": ["下はスカートの腰の輪、上は身頃の輪を測る", "間を帯にして上下に縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "bell": "スカートの輪の関数", "top_z": "帯の上端の高さ", "m": "材質", "edge": "縁の色"},
#   "戻り値": {"rows": "下から上の輪"}
# }
def waist_belt(f, name, bell, top_z, m, edge):
    # 下端はスカートの一番上の輪より少し外で少し下
    low, outs = bell(0.0)
    low = [p + o * 0.0075 + Vector((0, 0, -0.016)) for p, o in zip(low, outs)]
    body = objs(f, "body")
    rows = [low]
    # 上へ 3 段、身頃を測って輪を足す
    for k in (1, 2, 3):
        z = low[0].z + (f.z(top_z) - low[0].z) * k / 3
        ring = W.smooth_points(C.ring_on(f, body, z, 0.0055 if k < 3 else 0.0035, n=N)[0], 4, closed=True)
        rows.append(ring)
    f.grid(name, rows, m, "torso", 0.0008, part="sash")
    # 上下を縁取る
    for r in (rows[0], rows[-1]):
        trim(f, name + "_edge", r, 0.0022, edge, "torso", True, "sash")
    return rows


# {
#   "責務": {"fluff": "点列に沿う、もこもこした毛の縁を作る"},
#   "処理": ["点を細かく取る", "場所と向きで半径を揺らした輪を並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "点列", "r": "太さ", "rgb": "色", "weights": "ウェイト", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def fluff(f, name, pts, r, rgb, weights, closed=False, part="trim", hang=False):
    # 長さに合わせて点を増やす
    length = sum((b - a).length for a, b in zip(pts, pts[1:]))
    n = max(60, int(length / r * 3.2))
    path = f.V.resample(pts, n, closed)
    rows = []
    for i, p in enumerate(path):
        # 道に直角な 2 方向を作り、太さを不規則に変えた輪を並べる
        d = (path[(i + 1) % n if closed else min(i + 1, n - 1)] - path[i - 1 if (closed or i) else 0]).normalized()
        u = d.orthogonal().normalized()
        v = d.cross(u)
        # 開いた線は両端を細くする
        taper = 1.0 if closed else min(1.0, 0.45 + min(i, n - 1 - i) / 4)
        rows.append([p + (u * math.cos(a) + v * math.sin(a)) * r * taper
                     * (1 + 0.16 * math.sin(i * 1.9 + 3 * a) + 0.11 * math.sin(i * 0.77 - 5 * a))
                     for a in (2 * math.pi * k / 14 for k in range(14))])
    if closed:
        rows.append(rows[0])
    f.grid(name, rows, cloth(f, "cotton", rgb), weights, 0.0008, part=part, hang=hang)


# ===== 靴下の手直し =====

# {
#   "責務": {"weld_socks": "靴下・タイツの継ぎ目にできた細い裂け目を閉じる"},
#   "処理": ["ふくらませて離れた境目の頂点だけを寄せてつなぐ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "dist": "つなぐ距離"},
#   "戻り値": []
# }
def weld_socks(f, dist=0.008):
    for ob in objs(f, "socks_R", "socks_L"):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        # 縁の頂点だけを対象に、近いもの同士をくっつける
        border = [v for v in bm.verts if v.is_boundary]
        bmesh.ops.remove_doubles(bm, verts=border, dist=dist)
        bm.to_mesh(ob.data)
        bm.free()


# {
#   "責務": {"tuck_feet": "靴の中に入る靴下の下の方を肌へ寄せて、靴から突き抜けないようにする"},
#   "処理": ["指定の高さより下の頂点を法線の内側へ戻す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "depth": "戻す距離", "z": "この高さより下を戻す"},
#   "戻り値": []
# }
def tuck_feet(f, depth=0.0024, z=0.095):
    for ob in objs(f, "socks_R", "socks_L"):
        ob.data.update()
        # 指定の高さより下の頂点を、下ほど強く内側へ寄せる
        for v, n in [(v, v.normal.copy()) for v in ob.data.vertices]:
            if v.co.z < f.z(z):
                v.co -= n * depth * T.smooth01((f.z(z) - v.co.z) / 0.012)
        ob.data.update()


# ===== 背中の開きと肩ひも =====

# {
#   "責務": {"back_opening": "背中の開き (持ち出し布とボタンの列) を身頃の上に重ねる"},
#   "処理": ["後ろの中心に沿う帯を張る", "両脇に縫い目を通す", "帯の上にボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "z0": "下端の高さ", "z1": "上端の高さ", "m": "帯の材質", "line": "縫い目の色", "button": "ボタンの色", "count": "ボタンの数"},
#   "戻り値": []
# }
def back_opening(f, top, z0, z1, m, line, button, count=6):
    # 背中に 3 本の縦線を取り、布にする
    cols = [on_body(f, top, [(x, z1), (x, (z0 + z1) / 2), (x, z0)], gap, front=False, n=40)
            for x, gap in ((-0.012, 0.0022), (0.0, 0.0034), (0.012, 0.0022))]
    rows = [list(r) for r in zip(*cols)]
    f.grid("backplacket", rows, m, "torso", 0.0007, loop=False, part="strap")
    # 両端に線、中央にボタンを並べる
    for i in (0, 2):
        trim(f, "backplacket_line", [r[i] for r in rows], 0.0013, line, part="strap")
    for k in range(count):
        p = rows[int((k + 0.5) * len(rows) / count)][1]
        f.button("backbutton", p, Vector((0, -1, 0)), 0.0050, f.mat(button, gloss=0.8), "torso")


# {
#   "責務": {"back_lacing": "背中をはと目と交差するひもで締める"},
#   "処理": ["左右にはと目を並べる", "はと目の間へひもを交差させる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "z0": "下端の高さ", "z1": "上端の高さ", "half": "はと目の左右の位置", "rgb": "ひもの色", "rows": "交差の数"},
#   "戻り値": []
# }
def back_lacing(f, top, z0, z1, half, rgb, rows=5):
    # rows 段に分け、左右から斜めにひもを渡す
    zs = [z0 + (z1 - z0) * i / rows for i in range(rows + 1)]
    for s in (1, -1):
        for a, b in zip(zs, zs[1:]):
            pts = on_body(f, top, [(s * half, a), (0.0, (a + b) / 2), (-s * half, b)], 0.0048 + 0.001 * s,
                          front=False, n=13)
            trim(f, "backlace", pts, 0.0022, rgb, part="strap")
        # 各段の両端にはと目
        for z in zs:
            p = f.surface(top, s * half, f.z(z), front=False, gap=0.004)
            if p:
                f.button("backeyelet", p, Vector((0, -1, 0)), 0.0042, f.mat(GOLD, gloss=0.9), "torso", part="strap")


# {
#   "責務": {"strap_path": "前の帯から肩を越え、背中で交差して腰へ下りる道を返す"},
#   "処理": ["通る点を決めて細かくし、下の服の外へ載せる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "put": "布の上へ載せる関数", "s": "左右", "dx": "帯の幅の中でのずれ", "gap": "浮き", "foot": "前後の下端の高さ"},
#   "戻り値": {"pts": "点列"}
# }
def strap_path(f, put, s, dx, gap, foot):
    # 前 → 肩の上 → 背中で反対側へ、という道すじ
    keys = ((0.070, 0.3, foot), (0.080, 0.3, 1.215), (0.082, 0.3, 1.300), (0.080, 0.3, 1.350), (0.078, f.neck_y, 1.43),
            (0.068, -0.3, 1.340), (0.032, -0.3, 1.245), (-0.052, -0.3, foot))
    pts = f.V.resample([Vector((s * (x + dx), y, f.z(z))) for x, y, z in keys], 72)
    return W.smooth_points([put(p, gap) for p in pts], 3)


# {
#   "責務": {"frill_straps": "背中で交差する肩ひもと、肩で大きく広がるフリルを作る"},
#   "処理": ["左右の帯を下の服より上に張る", "前から肩の後ろまでの外側の縁にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "under": "下に着ているオブジェクトの列", "foot": "前後の下端の高さ", "look": "(布の種類, 色, 縁の色)", "width": "フリルの一番広い丈"},
#   "戻り値": []
# }
def frill_straps(f, under, foot, look, width=0.050):
    # 下の服に沿わせる関数と布
    put = C.drape(f, under)
    m = cloth(f, look[0], look[1])
    for s, side in ((1, "R"), (-1, "L")):
        # 背中の交差で重ならないよう、右の帯を一段上にする
        # 帯の幅方向に 5 本の道を作って張り、両端に縫い目
        cols = [strap_path(f, put, s, dx, 0.008 + (0.0015 if s > 0 else 0.0), foot)
                for dx in (-0.012, -0.006, 0.0, 0.006, 0.012)]
        rows = [list(r) for r in zip(*cols)]
        f.grid("strap_" + side, rows, m, "torso", 0.0008, loop=False, part="strap")
        for i in (0, 4):
            trim(f, "strap_stitch_" + side, [r[i] for r in rows], 0.0012, look[2], part="strap")
        # 帯の外側の点を使い、肩の上が一番広いフリルを付ける
        outer = [max(r, key=lambda p: p.x * s) for r in rows][2:48]
        outs = [Vector((s, 0, 0.35)).normalized()] * len(outer)
        norms = [Vector((0, p.y - f.neck_y, max(p.z - f.z(1.33), 0.0) * 6)).normalized() for p in outer]
        flare = lambda u: 0.008 + (width - 0.008) * math.sin(math.pi * min(max(u, 0.02), 0.98)) ** 0.9
        ruffle(f, "strap_frill_" + side, outer, outs, norms, flare, 12, look, "torso", depth=0.18,
                 part="strap", lobe=0.1)


# ===== 仕上げ =====

# {
#   "責務": {"cover_underwear": "下着のレースが身頃から出る所だけ、身頃を外へ出す"},
#   "処理": ["下着のレースの頂点を集める", "近くの身頃の頂点を、水平の軸から見て下着より外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "gap": "下着より外へ出す距離"},
#   "戻り値": []
# }
def cover_underwear(f, gap=0.0024):
    # 下着 (bra と bra_lace) の頂点を集める
    pts = [o.matrix_world @ v.co for o in bpy.data.objects if o.name == "bra" or o.name.startswith("bra_lace")
           for v in o.data.vertices]
    # 身頃と袖だけを対象にする
    tops = [o for o in objs(f, "body", "sleeve_R", "sleeve_L") if "_body" in o.name or "_sleeve" in o.name]
    for ob in tops:
        for v in ob.data.vertices:
            # 頂点の近くに下着の点があれば、その外まで押し出す
            axis = Vector((0, f.cy, v.co.z))
            d = v.co - axis
            for p in pts:
                if abs(p.z - v.co.z) < 0.012 and (p - v.co).length < 0.016:
                    need = (p - Vector((0, f.cy, p.z))).length + gap
                    if need > d.length:
                        v.co = axis + d.normalized() * need
                        d = v.co - axis
        ob.data.update()


# {
#   "責務": {"bridge_top": "身頃の胸の間を先に張っておき、上に付ける物が後で沈まないようにする"},
#   "処理": ["衣装の仕上げと同じ胸の張り渡しを身頃に掛ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": {"top": "身頃"}
# }
def bridge_top(f, top):
    T.bridge_chest([top], f.z(1.19), f.z(1.32), f.cy)
    return top


# {
#   "責務": {"finish": "重なりの陰を布に焼き込んで仕上げる"},
#   "処理": ["下着がのぞく所を覆う", "接触影を焼く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def finish(f):
    cover_underwear(f)
    # 袖の陰の向きを決めるのに腕の高さが要る
    f.arm_z = f.z(1.372)
    W.bake_contact_shade(f)
