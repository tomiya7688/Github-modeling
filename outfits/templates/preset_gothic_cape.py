# ===== このファイルの地図 =====
# 作る物: 黒茶の身頃と白い前飾り、広がる袖口、ケープと襟とブローチ、段フリルスカートと腰帯、柄タイツ、厚底靴、ヘッドドレス、日傘
# 呼ばれる順:
#   build
#     upper_wear → bodice → front_panel → panel_ribbons → sleeve_lacing
#                → bell_cuffs (→ bell_rows) → (背中の編み上げ)
#                → cape (→ cape_hem) → cape_collar (→ collar_rows) → brooch (→ oval_gem)
#     lower_wear → skirt_base → front_tiers → overskirt → skirt_bows → waist (→ waist_band)
#     tights (→ tights_image ← rose_mask, leg_uv) → footwear → (ヘッドドレス)
#     → parasol_canopy → parasol_handle (どちらも parasol_frame を使う)
# 関数の役割: 上から順に、上半身、ケープ、スカート、腰、脚、靴、傘
# P は _preset_parts、X は _waist_parts (同じフォルダの共通部品)

# 衣装の型: 黒茶のケープと白いもこもこ縁、段フリルスカート、ヘッドドレス、柄タイツ、厚底靴、日傘。
"""黒茶のケープのゴシック服。胸元は閉じている。日傘は閉じた状態で右手に持つ。"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _waist_parts as X

NAME = "黒茶ケープのゴシック服"
ORDER = 221
DARK, DARK_EDGE, DEEP = (78, 58, 66), (122, 96, 104), (50, 36, 44)
WHITE, WHITE_EDGE = (252, 248, 250), (212, 202, 214)
AMETHYST = (158, 108, 190)
WHITE_LOOK = ("cotton", WHITE, WHITE_EDGE)


# ===== 身頃と前飾り =====
# {
#   "責務": {"bodice": "黒茶の長袖の身頃を作る"},
#   "処理": ["型の上着を立ち襟で作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    return P.bridge_top(f, T.top(f, DARK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.038,
                                 drape=0.8,
                                 sleeve_loose=0.016, placket=False, stitch=DARK_EDGE))


# {
#   "責務": {"front_panel": "胸元を閉じる白い飾り前身頃を、縦のひだ付きで作る"},
#   "処理": ["体の前に沿う格子を作る", "縦のひだを浮き沈みで付ける", "両脇にフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def front_panel(f, top):
    rows = []
    # 25 段。半分の幅 half は上から下へ広がる
    for j in range(25):
        z = f.z(1.325 - (1.325 - 1.068) * j / 24)
        half = 0.030 + 0.018 * math.sin(math.pi * min(j / 16, 1) / 2)
        row = []
        # 1 段 21 点。縦のひだの分だけ浮かせる (両端は浮かせない)
        for i in range(21):
            u = i / 10 - 1
            gap = 0.0042 + 0.0022 * max(0.0, math.cos(u * 11)) * (1 - abs(u) ** 4)
            row.append(f.surface(top, u * half, z, gap=gap))
        # 全部の点が取れた段だけ使う
        if all(row):
            rows.append(row)
    f.grid("panel", rows, P.cloth(f, "cotton", WHITE), "torso", 0.0007, loop=False, part="body")
    # 左右の辺に白いフリル
    for s in (1, -1):
        path = [r[0 if s < 0 else -1] for r in rows]
        P.ruffle(f, "panel_frill_%d" % s, path, [Vector((s, 0.25, -0.2))] * len(path),
                   [Vector((0, 1, 0))] * len(path), 0.018, 13, WHITE_LOOK, "torso", depth=0.2, part="body",
                   lobe=0.1)


# {
#   "責務": {"panel_ribbons": "飾り前身頃に黒い縦の筋と胸の下の帯とボタンを重ねる"},
#   "処理": ["両脇寄りに縦の筋を2本通す", "胸の下を横切る帯を通す", "帯の下にボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def panel_ribbons(f, top):
    # 前飾りの面の上に、縦の筋 2 本、胸の下の帯、ボタン 2 個を重ねる
    panel = next(o for o in P.objs(f, "body") if o.name.endswith("_panel"))
    for x in (-0.026, 0.026):
        P.trim(f, "panel_stripe", P.on_body(f, panel, [(x, 1.262), (x * 1.08, 1.11)], 0.0022), 0.0024, DEEP,
               part="strap")
    path = P.on_body(f, panel, [(-0.046, 1.252), (0.0, 1.228), (0.046, 1.252)], 0.0032)
    P.trim(f, "panel_band", path, 0.0058, DEEP, part="strap")
    P.C.buttons(f, panel, 0.0, (1.196, 1.163), 0.0068, DEEP, gap=0.0042)


# ===== 袖 =====
# {
#   "責務": {"sleeve_lacing": "前腕の前にひもを交差させ、上下を小さなリボンで結ぶ"},
#   "処理": ["前腕の表面にひもを交差させる", "両端にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def sleeve_lacing(f):
    for s, side in ((1, "R"), (-1, "L")):
        # 袖のオブジェクトと、ひもを通す範囲 (x0〜x1) を取る
        sl = next(o for o in P.objs(f, "sleeve_" + side) if "_sleeve" in o.name)
        z, x0, x1 = f.z(1.368), f.x(0.335), f.x(0.425)
        # 上下に振れる 2 本のひもを、逆向きに重ねて交差させる
        for d in (1, -1):
            pts = [f.surface(sl, s * (x0 + (x1 - x0) * i / 24), z + d * 0.014 * math.cos(math.pi * i / 6),
                             gap=0.0035)
                   for i in range(25)]
            P.trim(f, "sleeve_lace", [p for p in pts if p], 0.0022, DEEP, "arm", part="sleeve_" + side)
        # 両端に小さなリボン
        for x in (x0, x1):
            p = f.surface(sl, s * x, z, gap=0.006)
            if p:
                X.ribbon(f, "sleevebow", p, (0, 1, 0), 0.017, P.cloth(f, "cotton", DEEP), "arm", tail=0.028,
                         part="sleeve_" + side)


# {
#   "責務": {"bell_rows": "前腕の途中から手首の先へ大きく広がる袖の格子を作る"},
#   "処理": ["付け根の袖の太さを測る", "先ほど太くし、下側を長く垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "右なら 1、左なら -1", "length": "広がる部分の長さ", "mouth": "袖口の半径"},
#   "戻り値": {"rows": "付け根から袖口への輪"}
# }
def bell_rows(f, s, length, mouth):
    # 袖口の中心 end と、広がり始める位置 x0 を決める
    ring, _ = P.sleeve_end(f, s)
    end = sum(ring, Vector()) / len(ring)
    sl = next(o for o in P.objs(f, "sleeve_R" if s > 0 else "sleeve_L") if "_sleeve" in o.name)
    x0 = end.x * s - length
    # 中の袖と袖口の頂点を集める
    inside = [v.co.copy() for o in P.objs(f, "sleeve_R" if s > 0 else "sleeve_L", "cuff_R" if s > 0 else "cuff_L")
              for v in o.data.vertices]
    # x0 の位置の袖の中心 c と半径 r0
    near = [v.co for v in sl.data.vertices if abs(v.co.x * s - x0) < 0.012]
    c = sum(near, Vector()) / len(near)
    r0 = sum(math.hypot(p.y - c.y, p.z - c.z) for p in near) / len(near) + 0.0012
    rows = []
    # 17 段。先へ行くほど半径を広げ、中心は下へ垂らす
    for j in range(17):
        t = j / 16
        r = r0 + (mouth - r0) * t ** 1.5
        cy, cz = c.y + (end.y - c.y) * t, c.z + (end.z - c.z) * t - 0.020 * t * t
        # 中の袖が突き抜けないように、同じ位置の袖より外にする
        xj = x0 + length * t
        under = [(math.atan2(p.y - cy, p.z - cz), math.hypot(p.y - cy, p.z - cz))
                 for p in inside if abs(p.x * s - xj) < 0.009]
        row = []
        # 8 山のひだを付け、中の袖より内側にならないようにする
        for i in range(48):
            a = 2 * math.pi * i / 48
            fold = 1 + 0.10 * t * math.sin(8 * a) * min(t * 2, 1.0)
            x = x0 + (length + 0.004) * t + 0.020 * t * t * max(0.0, -math.cos(a))
            floor = max([d for b, d in under if math.cos(a - b) > 0.95], default=0.0) + 0.0016
            ri = max(r * fold, floor)
            row.append(Vector((s * x, cy + math.sin(a) * ri, cz + math.cos(a) * ri)))
        rows.append(row)
    return rows


# {
#   "責務": {"bell_cuffs": "両手首に、広がる袖と中からのぞく白いフリルと白い筋を付ける"},
#   "処理": ["広がる袖を張る", "袖口の手前に白い筋を通す", "袖口の内側から白いフリルを出す", "袖口を縁取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bell_cuffs(f):
    # 左右ごとに、広がる袖を張る
    for s, side in ((1, "R"), (-1, "L")):
        rows = bell_rows(f, s, 0.090, 0.056)
        part = "cuff_" + side
        f.grid("bellcuff_" + side, rows, P.cloth(f, "cotton", DARK), "arm", 0.0009, part=part)
        # 11 と 13 番目の輪を少し外へ出して、白い筋にする
        mid = [sum(r, Vector()) / len(r) for r in rows]
        band = [[p + (p - mid[j]).normalized() * 0.0014 for p in rows[j]] for j in (11, 13)]
        f.grid("bellband_" + side, band, f.mat(WHITE), "arm", 0, part=part)
        # 内側に少し縮めた輪から白いフリルをのぞかせ、袖口に縁を通す
        inner = [mid[14] + (p - mid[14]) * 0.86 for p in rows[14]]
        outs = [(p - mid[14]).normalized() for p in inner]
        P.ruffle(f, "bellfrill_" + side, inner, [o * 0.42 + Vector((s, 0, 0)) for o in outs], outs, 0.034, 13,
                 WHITE_LOOK, "arm", depth=0.20, closed=True, part=part, lobe=0.12)
        f.tube("belledge_" + side, rows[-1], 0.0022, f.mat(DARK_EDGE), "arm", closed=True, part=part)


# ===== ケープ =====
# {
#   "責務": {"cape": "前が開く短いケープと、白いもこもこの縁と下からのぞくフリルを作る"},
#   "処理": ["ひだのあるケープの格子を張る", "裾にフリルともこもこを付ける", "前端にもこもこを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"rows": "首から裾の格子"}
# }
def cape(f):
    # ケープを張り、裾の飾りを付ける
    rows = P.cape_rows(f, (0.196, 0.130), (0.105, 0.178), (0.06, 0.34), wave=(11, 0.06))
    f.grid("cape", rows, P.cloth(f, "cotton", DARK), "all", 0.0009, loop=False, part="other")
    cape_hem(f, rows)
    # 前の左右の辺に毛の縁
    for i in (0, -1):
        P.fluff(f, "cape_fur_front", [r[i] for r in rows[7:]], 0.0095, WHITE, "all")
    return rows


# {
#   "責務": {"cape_hem": "ケープの裾に、丸いフリルと太い毛の縁を重ねる"},
#   "処理": ["裾の下へ向きを合わせてフリルを垂らす", "裾の上に毛の縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": []
# }
def cape_hem(f, rows):
    # 裾の点ごとの、外向きと下向きを作る
    norms = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in rows[-1]]
    downs = [(a - b).normalized() + Vector((0, 0, -0.5)) for a, b in zip(rows[-1], rows[-4])]
    # 丸いフリルの外側に、太い毛の縁
    P.ruffle(f, "cape_frill", rows[-1], downs, norms, 0.030, 30, WHITE_LOOK, "all", depth=0.18, part="trim",
             lobe=0.1)
    P.fluff(f, "cape_fur", [p + n * 0.005 for p, n in zip(rows[-1], norms)], 0.0150, WHITE, "all")


# ===== ケープの襟 =====
# {
#   "責務": {"collar_rows": "ケープの上に寝る、端が胸元へ向かって V 字に下がる襟の格子を作る"},
#   "処理": ["列ごとに襟の深さを決める", "ケープの格子を深さまで読み直して浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": {"grid": "首から襟の端への格子"}
# }
def collar_rows(f, rows):
    # 11 段。ケープの格子の上をなぞって作る
    grid, n = [], len(rows[0])
    for k in range(11):
        line = []
        for i in range(n):
            a = 2 * math.pi * i / (n - 1)
            # 正面は胸元の石まで下がり、横へ 60 度ほどで浅くなって、後ろは深くする
            # turn は正面からの角度。depth は襟の先がケープのどこまで下がるかの割合
            turn = abs(math.atan2(math.sin(a), math.cos(a)))
            depth = 0.24 + 0.32 * max(0.0, 1 - turn / 1.1) + 0.30 * T.smooth01((turn - 1.1) / 1.6)
            # ケープの段の間を補間して、少し外と上へ浮かせる
            at = depth * (len(rows) - 1) * k / 10
            j = min(int(at), len(rows) - 2)
            p = rows[j][i].lerp(rows[j + 1][i], at - j)
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            line.append(p + out * 0.0065 + Vector((0, 0, 0.0075)))
        grid.append(line)
    return grid


# {
#   "責務": {"cape_collar": "ケープに重ねる大きな襟と、フリルの縁を作る"},
#   "処理": ["襟を張る", "端にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": []
# }
def cape_collar(f, rows):
    # 襟を張り、端にフリルを付ける
    top = collar_rows(f, rows)
    f.grid("capecollar", top, P.cloth(f, "cotton", DEEP), "all", 0.0009, loop=False, part="collar")
    end = top[-1]
    outs = [(a - b).normalized() for a, b in zip(end, top[-3])]
    norms = [Vector((p.x, p.y - f.cy, 0.6)).normalized() for p in end]
    P.ruffle(f, "capecollar_frill", end, outs, norms, 0.026, 28, WHITE_LOOK, "all", depth=0.18, part="collar",
             lobe=0.1)


# ===== ブローチ =====
# {
#   "責務": {"oval_gem": "正面を向く楕円の石を金の台座に載せ、上に小さな金の飾りを付ける"},
#   "処理": ["台座と石を丸みのある楕円で張る", "上に金の粒を3つ置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心", "rx": "左右の半径", "rz": "上下の半径"},
#   "戻り値": []
# }
def oval_gem(f, c, rx, rz):
    # (名前, 大きさ, 奥行き, 高さ, 色) の組で、金の台座と紫の石を重ねる
    layers = (("brooch_base", 1.42, 0.0, 0.003, P.GOLD), ("brooch", 1.0, 0.003, 0.006, AMETHYST))
    for name, scale, back, high, rgb in layers:
        rows = []
        for j in range(6):
            t = j / 5 * math.pi / 2
            rows.append([c + Vector((math.cos(a) * rx * scale * math.cos(t), back + high * math.sin(t),
                                     math.sin(a) * rz * scale * math.cos(t)))
                         for a in (2 * math.pi * i / 24 for i in range(24))])
        f.grid(name, rows, f.mat(rgb, gloss=0.9), "torso", 0.0006, part="collar")
    # 上に小さな金の飾りを 3 つ
    for x, z, r in ((0.0, 1.75, 0.0042), (-0.75, 1.45, 0.0030), (0.75, 1.45, 0.0030)):
        f.button("brooch_crown", c + Vector((x * rx, 0.003, z * rz)), Vector((0, 1, 0)), r,
                 f.mat(P.GOLD, gloss=0.9),
                 "torso", part="collar")


# {
#   "責務": {"brooch": "首元の白い筋のリボンと長い垂れ、紫の石のブローチを付ける"},
#   "処理": ["ケープの前にリボンを結ぶ", "結び目にブローチを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "ケープの格子"},
#   "戻り値": []
# }
def brooch(f, rows):
    # 襟の前の端より手前の位置を決める
    y = max(rows[11][0].y, rows[11][-1].y) + 0.016
    c = Vector((0, y, f.z(1.345)))
    # 服の当たり判定を渡して、白い筋のリボンと長い垂れを結ぶ
    tree = P.W.surface_tree([o for o in P.objs(f, "body", "other", "collar", "strap", "trim")
                             if o.name.endswith(("_body", "_panel", "_cape", "_cape_fur_front", "_panel_band"))])
    X.ribbon(f, "neckbow", c, (0, 1, 0.08), 0.056, P.cloth(f, "cotton", DEEP), "torso", tail=0.165, tree=tree,
             lines=((-0.5, WHITE), (0.5, WHITE)), edge=DARK_EDGE, part="collar")
    # リボンの上に石を載せる
    oval_gem(f, c + Vector((0, 0.016, 0.001)), 0.0095, 0.0125)


# ===== スカート =====
# {
#   "責務": {"skirt_base": "黒茶の土台スカートと裾の白いフリルを作る"},
#   "処理": ["土台を張る", "裾に白いフリルを2段付ける", "裾の上にレースを通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def skirt_base(f):
    # 土台の段を張る
    bell = P.skirt_bell(f, 1.055, 0.735, 0.238, 0.205, power=0.72)
    P.skirt_tier(f, "skirt_base", bell, (0.0, 1.0), P.cloth(f, "cotton", DARK), DARK_EDGE, wave=(16, 0.006))
    # 裾に白いフリル、少し上にレース
    ring, outs = bell(0.93)
    P.ring_frill(f, "white_low", ring, outs, 0.058, WHITE_LOOK, 24, spread=0.52, lift=0.006)
    ring, outs = bell(0.80)
    P.lace_ring(f, "base_lace", ring, outs, 0.022, WHITE, spread=0.2, lift=0.006)
    return bell


# {
#   "責務": {"front_tiers": "スカートの前に白い段フリルを3段重ねる"},
#   "処理": ["下の段から順に、前の範囲だけの段を張る", "段の裾にフリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def front_tiers(f, bell):
    # ids は正面の 39 点ぶん
    ids = range(-19, 20)
    # 下の段から 3 段。上の段ほど外へ浮かせ、前だけを切り出して張る
    for k, (span, lift) in enumerate((((0.55, 0.84), 0.017), ((0.30, 0.62), 0.023), ((0.02, 0.38), 0.029))):
        rows = P.tier_rows(bell, span, lift, (20, 0.006), "front_tier%d" % k, f.cy)
        cut = [[r[i % P.N] for i in ids] for r in rows]
        f.grid("front_tier%d" % k, cut, P.cloth(f, "cotton", WHITE), f.skirt_weights, 0.0008, loop=False,
               part="hem",
               hang=True)
        P.ring_frill(f, "front_frill%d" % k, rows[-1], bell(span[1])[1], 0.026, WHITE_LOOK, 8, spread=0.5,
                     lift=0.001, sector=ids)


# {
#   "責務": {"overskirt": "前が開いた黒茶の上スカートと、もこもこの縁を作る"},
#   "処理": ["前を除いた範囲の格子を張る", "裾と前端にもこもこを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": {"rows": "上スカートの格子"}
# }
def overskirt(f, bell):
    # 上スカートの格子を作る
    full = P.tier_rows(bell, (0.0, 0.66), 0.030, (10, 0.010), "overskirt", f.cy)
    # 前を開ける: 段ごとに左右から c 点ずつ除く (下ほど広く開く)
    cut = [16 + int(7 * j / 32) for j in range(33)]
    rows = [[r[(c + (P.N - 2 * c) * i // 120) % P.N] for i in range(121)] for r, c in zip(full, cut)]
    # 布を張り、裾と前の左右の辺に毛の縁
    f.grid("overskirt", rows, P.cloth(f, "cotton", DARK), f.skirt_weights, 0.0009, loop=False, part="skirt",
           hang=True)
    P.fluff(f, "over_fur", rows[-1], 0.0125, WHITE, f.skirt_weights, part="hem", hang=True)
    for i in (0, -1):
        P.fluff(f, "over_fur_front", [r[i] for r in rows[5:]], 0.0085, WHITE, f.skirt_weights, part="hem",
                hang=True)
    return rows


# {
#   "責務": {"skirt_bows": "上スカートの脇に小さなリボンを留める"},
#   "処理": ["左右の脇の表面にリボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "上スカートの格子"},
#   "戻り値": []
# }
def skirt_bows(f, rows):
    # 左右の脇の位置にリボン
    for i in (24, 96):
        p = rows[22][i]
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        P.big_bow(f, "sidebow", p + out * 0.010, out + Vector((0, 0, 0.25)), 0.036, P.cloth(f, "satin", DEEP),
                  f.skirt_weights, tail=0.075, part="hem", hang=True)


# ===== 腰 =====
# {
#   "責務": {"waist_band": "体に沿う黒茶の腰帯と、上下の白い縁と縫い目を作る"},
#   "処理": ["帯を張る", "上下の縁と縫い目を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": {"rows": "下から上の輪"}
# }
def waist_band(f, bell):
    # 帯を張り、上下の白い縁と、下の縫い目を通す
    rows = X.belt_rows(f, 1.022, 1.108, 0.0095, bell)
    f.grid("waistband", rows, P.cloth(f, "cotton", DEEP), "torso", 0.0009, part="sash")
    for r, rgb in ((rows[0], WHITE), (rows[-1], WHITE), (rows[-2], DARK_EDGE)):
        P.trim(f, "waistband_edge", r, 0.0021, rgb, closed=True, part="sash")
    return rows


# {
#   "責務": {"waist": "腰帯と、前の白いレース縁のリボンと長い垂れを作る"},
#   "処理": ["帯を張る", "前の中央にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def waist(f, bell):
    # 帯の前のいちばん手前の点を結び目にして、白い縁のリボンと長い垂れを付ける
    rows = waist_band(f, bell)
    c = max(rows[3], key=lambda p: p.y)
    c = Vector((0, c.y + 0.012, c.z))
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    X.ribbon(f, "waistbow", c, (0, 1, 0.08), 0.078, P.cloth(f, "cotton", DEEP), f.skirt_weights, tail=0.23,
             tree=tree, lines=((-0.88, WHITE), (0.88, WHITE)), edge=WHITE, lace=WHITE)


# ===== タイツの柄 =====
# {
#   "責務": {"rose_mask": "1輪のレースのバラの、色を置く画素を返す"},
#   "処理": ["花びらの出入りのある円を作る", "中の花びらの境を弧で抜く", "両脇に葉を置く"],
#   "引数": {"x": "横の座標の配列 (m)", "y": "高さの座標の配列 (m)", "px": "花の横位置", "py": "花の高さ", "size": "花の半径", "turn": "花びらの向き"},
#   "戻り値": {"ink": "色を置く画素"}
# }
def rose_mask(x, y, px, py, size, turn):
    # 中心 (px, py) からの距離 r と角度 a で、6 枚の花びらの輪郭を作る
    r = np.hypot(x - px, y - py) / size
    a = np.arctan2(y - py, x - px) + turn
    ink = r < 1.0 + 0.10 * np.cos(6 * a)
    # 外側の花びら、内側の花びら、芯の順に弧を抜く
    # 弧の形に抜いて、花びらの重なりに見せる
    for radius, phase, width in ((0.72, 0.0, 0.075), (0.45, 2.2, 0.070), (0.20, 4.1, 0.060)):
        ink &= ~((np.abs(r - radius) < width) & (np.cos(a * 1.5 + phase) > -0.55))
    # 左右の下に葉を足す
    for s in (-1, 1):
        lx, ly = x - px - s * size * 1.05, y - py - size * 0.95
        u, v = (lx + s * ly) * 0.707, (ly - s * lx) * 0.707
        ink |= (u / (size * 0.62)) ** 2 + (v / (size * 0.30)) ** 2 < 1
    return ink


# {
#   "責務": {"tights_image": "薄手の茶のタイツに、外側を通る黒いバラのレースの帯を描いた画像を返す"},
#   "処理": ["地の色に前の明るさを付ける", "帯の下地と縁の線を描く", "重なるほど詰めてバラを並べる"],
#   "引数": {"name": "画像名"},
#   "戻り値": {"img": "画像 (横は脚の一周、縦は足先から上)"}
# }
def tights_image(name):
    W_, H = 512, 1024
    # u は脚の周、v は高さの画像の座標
    u, v = np.meshgrid((np.arange(W_) + 0.5) / W_ - 0.5, (np.arange(H) + 0.5) / H)
    base = np.array((112, 86, 92), np.float32) / 255
    deep = np.array((40, 26, 34), np.float32) / 255
    # 地の色。正面ほど明るくする
    # 正面は肌が透けて明るく、輪郭側は糸が重なって濃い
    sheer = np.clip(np.cos(u * 2 * np.pi), 0, 1) ** 2
    rgb = base + sheer[..., None] * np.array((0.13, 0.09, 0.08), np.float32)
    # 実寸に直して、外側を通るレースの帯の中心 cx と幅 half を決める
    x, y = u * 0.34, v * 0.90                           # 脚の周と高さのおよその実寸 (m)
    cx = 0.062
    half = 0.012 + 0.008 * np.clip(y / 0.75, 0, 1)      # 足首は細く、太ももは太い帯
    # 帯の波形の縁と、網目を描く
    edge = np.abs(np.abs(x - cx) - half - 0.0015 * np.abs(np.sin(y * 330))) < 0.0012
    lace = (np.abs(x - cx) < half) & (np.sin(x * 1500) * np.sin(y * 1500) > 0.25)
    rgb[lace] = rgb[lace] * 0.45 + deep * 0.55
    # 下から上へ、バラを左右に少しずらしながら並べる。乱数は name で固定
    ink, rng, yy, k = edge, random.Random(name), 0.05, 0
    while yy < 0.86:
        size = 0.012 + 0.006 * min(yy / 0.75, 1.0)
        ink = ink | rose_mask(x, y, cx + (k % 2 - 0.5) * size * 0.55, yy, size, rng.uniform(0, 6.3))
        yy, k = yy + size * 1.75, k + 1
    rgb[ink] = deep
    # Blender の画像にして詰める
    img = bpy.data.images.new(name, W_, H, alpha=True)
    img.pixels.foreach_set(np.dstack([rgb, np.ones((H, W_))]).astype(np.float32).ravel())
    img.pack()
    return img


# ===== タイツ =====
# {
#   "責務": {"leg_uv": "タイツに脚の周と高さの UV を付ける"},
#   "処理": ["脚の中心からの角度を横、高さを縦にする", "つなぎ目は内側に置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "タイツ", "s": "左右", "top": "はき口の高さ"},
#   "戻り値": []
# }
def leg_uv(f, ob, s, top):
    # UV の層を用意する
    layer = ob.data.uv_layers.get("outfit_uv") or ob.data.uv_layers.new(name="outfit_uv")
    layer.active_render = True
    centers = {}
    # 面ごとに、脚の中心からの角度を横、高さを縦にする。中心は 3cm ごとに測って覚える
    for poly in ob.data.polygons:
        us = []
        for li in poly.loop_indices:
            co = ob.data.vertices[ob.data.loops[li].vertex_index].co
            k = int(co.z / 0.03)
            if k not in centers:
                centers[k] = P.leg_ring(f, s, (k + 0.5) * 0.03, 0.0, n=12)[1]
            c = centers[k]
            us.append((math.atan2(s * (co.x - c.x), co.y - c.y) / (2 * math.pi) + 0.25, co.z / top, li))
        # 一周の継ぎ目をまたぐ面は、値をそろえる
        wrap = max(a for a, _, _ in us) - min(a for a, _, _ in us) > 0.5
        for a, b, li in us:
            a = a - 1 if wrap and a > 0.25 else a
            layer.data[li].uv = ((a + 0.25) % 2.0 if not wrap else a + 0.25, b)


# {
#   "責務": {"tights": "バラの柄の薄手タイツを履かせる"},
#   "処理": ["型の靴下を腰まで作る", "脚の UV を付ける", "柄の材質に差し替える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def tights(f):
    # タイツを作って継ぎ目を閉じる
    T.socks(f, (104, 80, 86), top_z=0.90, ease=0.0032)
    P.weld_socks(f)
    top = f.z(0.90)
    # 左右ごとに UV を付け、柄の画像の材質に差し替える
    for s, side in ((1, "R"), (-1, "L")):
        ob = next(o for o in P.objs(f, "socks_" + side))
        leg_uv(f, ob, s, top)
        m = f.V.toon("%s_tights" % f.prefix, tights_image(f.prefix + "_tights_img"), shadow=(0.78, 0.66, 0.80),
                     lit_range=(-0.02, 0.30))
        ob.data.materials[0] = m
        ob.data.materials[1] = m


# ===== 靴下と靴 =====
# {
#   "責務": {"footwear": "白いフリルの短い靴下と、厚底のストラップ靴を作る"},
#   "処理": ["靴下とはき口のレース", "厚底靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def footwear(f):
    # 短い靴下とレース → 靴の中の靴下を肌へ寄せる → 厚底の靴
    T.socks(f, WHITE, top_z=0.155, ease=0.0042, name="anklet")
    T.sock_trim(f, lace=WHITE, top_z=0.155, name="anklet")
    P.tuck_feet(f, 0.0034, 0.108)
    T.shoes(f, color=(66, 46, 54), sole_color=(44, 30, 38), style="strap", accent=(96, 72, 82), sole_h=0.052,
            gloss=0.35)
    # つま先のいちばん前の位置に、白いぽんぽん
    for s in (1, -1):
        toe = [v.co for o in P.objs(f, "shoes_R" if s > 0 else "shoes_L") for v in o.data.vertices]
        front = max(toe, key=lambda p: p.y)
        P.C.pom(f, "shoe_pom", Vector((s * f.leg_x[2], front.y - 0.028, f.z(0.092))), 0.011, WHITE,
                "R" if s > 0 else "L")


# ===== 日傘 =====
# {
#   "責務": {"parasol_frame": "右手に持つ日傘の軸の向きと、握る位置を返す"},
#   "処理": ["手の骨の少し下を握りにする", "腕の先へ伸びる向きと直交する2軸を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": ["握りの位置", "軸の向き", "直交軸1", "直交軸2"]
# }
def parasol_frame(f):
    # 握る位置は右手の骨の少し先。axis は傘の軸、u, v は軸に直角な 2 方向
    grip = f.arm.data.bones["J_Bip_R_Hand"].head_local + Vector((0.052, 0.008, -0.026))
    axis = Vector((1.0, 0.10, -0.04)).normalized()
    u = axis.orthogonal().normalized()
    return grip, axis, u, axis.cross(u)


# {
#   "責務": {"parasol_canopy": "たたんだ傘の布を、縦のひだと白いレース縁付きで作る"},
#   "処理": ["軸に沿う紡錘形に深いひだを付ける", "手元側の縁にフリルを付ける", "布を留める帯とリボンを巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def parasol_canopy(f):
    grip, axis, u, v = parasol_frame(f)
    # 傘は右手の骨だけで動かす
    hand = lambda p: {"J_Bip_R_Hand": 1.0}

    # {
    #   "責務": {"ring": "軸の上の1か所の輪を返す"},
    #   "処理": ["ひだの深さを角度で揺らす"],
    #   "引数": {"s": "握りからの距離", "r": "半径", "fold": "ひだの深さの比"},
    #   "戻り値": {"points": "輪の点"}
    # }
    def ring(s, r, fold):
        return [grip + axis * s + (u * math.cos(a) + v * math.sin(a)) * r * (1 + fold * math.sin(9 * a + s * 9))
                for a in (2 * math.pi * i / 72 for i in range(72))]

    # (軸の上の距離, 太さ, ひだの深さ) の 6 か所で布の形を決める
    shape = ((0.115, 0.030, 0.30), (0.16, 0.043, 0.34), (0.26, 0.040, 0.30), (0.40, 0.031, 0.26),
             (0.54, 0.018, 0.18), (0.63, 0.006, 0.05))
    f.grid("parasol", [ring(*q) for q in shape], P.cloth(f, "satin", (132, 110, 128)), hand, 0.0009, part="other")
    # 手元側の縁に白いレース
    lace = ring(0.118, 0.031, 0.30)
    outs = [(p - (grip + axis * 0.118)).normalized() for p in lace]
    f.frill("parasol_lace", lace, [o * 0.4 - axis for o in outs], outs, 0.030, None, hand, pleats=18, lace=WHITE)
    # 留め帯と、そのいちばん手前の点にリボン
    band = ring(0.37, 0.042, 0.02)
    f.tube("parasol_tie", band, 0.0045, f.mat(DEEP), hand, closed=True)
    top = max(band, key=lambda p: p.y)
    P.big_bow(f, "parasol_bow", top + Vector((0, 0.006, 0)), (0, 1, 0), 0.026, P.cloth(f, "satin", DEEP), hand,
              tail=0.045)


# {
#   "責務": {"parasol_handle": "傘の軸と曲がった持ち手、先の石突きを作る"},
#   "処理": ["握りの手前を下へ曲げた管にする", "軸を通す", "石突きを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def parasol_handle(f):
    grip, axis, _, _ = parasol_frame(f)
    hand = lambda p: {"J_Bip_R_Hand": 1.0}
    down = Vector((0, 0, -1))
    # 持ち手の曲がりの点を作る
    hook = [grip - axis * (0.040 + 0.026 * math.sin(a)) + down * 0.026 * (1 - math.cos(a))
            for a in (math.pi * 1.15 * i / 14 for i in range(15))]
    # 持ち手 → 軸 → 先端の順に管を置く
    f.tube("parasol_hook", hook[::-1] + [grip], 0.0068, f.mat((92, 64, 62), gloss=0.6), hand)
    f.tube("parasol_shaft", [grip - axis * 0.01, grip + axis * 0.66], 0.0042, f.mat(P.GOLD, gloss=0.8), hand)
    f.tube("parasol_tip", [grip + axis * 0.63, grip + axis * 0.70], 0.0058, f.mat(DEEP, gloss=0.6), hand)


# ===== 組み立て =====
# {
#   "責務": {"upper_wear": "身頃とケープまわりを作る"},
#   "処理": ["身頃", "飾り前身頃", "袖の飾りと広がる袖口", "背中の編み上げ", "ケープと襟とブローチ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    top = bodice(f)
    front_panel(f, top)
    panel_ribbons(f, top)
    sleeve_lacing(f)
    bell_cuffs(f)
    P.back_lacing(f, top, 1.11, 1.30, 0.030, DEEP)
    rows = cape(f)
    cape_collar(f, rows)
    brooch(f, rows)


# {
#   "責務": {"lower_wear": "スカートと腰まわりを作る"},
#   "処理": ["土台", "前の段フリル", "上スカートと脇のリボン", "腰帯"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def lower_wear(f):
    bell = skirt_base(f)
    front_tiers(f, bell)
    skirt_bows(f, overskirt(f, bell))
    waist(f, bell)


# {
#   "責務": {"build": "黒茶ケープのゴシック服を組み立てる"},
#   "処理": ["上半身", "下半身", "タイツと靴", "頭飾りと日傘", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 上半身 → スカートと腰 → 脚と靴
    upper_wear(f)
    lower_wear(f)
    tights(f)
    footwear(f)
    # ヘッドドレスと日傘。最後に陰を焼き込む
    P.headdress(f, WHITE_LOOK, DARK, DEEP, pompom=WHITE)
    parasol_canopy(f)
    parasol_handle(f)
    P.finish(f)
