# 衣装の型: 黒の長袖ロングワンピース、たっぷりした白フリルエプロン、黒いヘッドドレス、白タイツ。
"""クラシックなロングのメイド服。"""
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P

NAME = "クラシックロングメイド"
ORDER = 222
BLACK, BLACK_EDGE = (50, 46, 62), (100, 94, 118)
WHITE, WHITE_EDGE, SILVER = (251, 249, 251), (208, 202, 218), (222, 226, 236)
WHITE_LOOK = ("cotton", WHITE, WHITE_EDGE)
BLACK_LOOK = ("cotton", BLACK, BLACK_EDGE)


# {
#   "責務": {"bodice": "黒い詰め襟・長袖の身頃と、広がる袖口を作る"},
#   "処理": ["型の上着を作る", "手首に黒いフリルと内側の白い細いフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    top = T.top(f, BLACK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.037, drape=0.85,
                sleeve_loose=0.015, puff=0.010, placket=False, stitch=BLACK_EDGE)
    P.cuff_ruffle(f, 0.046, BLACK_LOOK, flare=0.55, back=0.020, name="cuff_black")
    P.cuff_ruffle(f, 0.018, WHITE_LOOK, flare=0.35, back=0.0, name="cuff_white")
    return P.bridge_top(f, top)


# {
#   "責務": {"piping": "胸の下に白い切り替えの細い線を2本通す"},
#   "処理": ["身頃の前に沿う弧を作って管を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def piping(f, top):
    for z in (1.195, 1.176):
        path = P.on_body(f, top, [(-0.085, z + 0.022), (-0.045, z), (0.0, z - 0.004), (0.045, z), (0.085, z + 0.022)],
                         0.006, n=40)
        P.trim(f, "piping", path, 0.0017, SILVER, part="strap")


# {
#   "責務": {"leaf_brooch": "胸元に銀の葉の枝の飾りを付ける"},
#   "処理": ["枝を斜めに通す", "左右に葉を並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def leaf_brooch(f, top):
    stem = P.on_body(f, top, [(0.008, 1.335), (0.030, 1.300), (0.052, 1.280)], 0.0085, n=13)
    P.trim(f, "brooch_stem", stem, 0.0016, SILVER, gloss=0.9)
    m = f.mat(SILVER, gloss=0.9)
    for k in (1, 4, 7, 10):
        along = (stem[k + 1] - stem[k]).normalized()
        side = along.cross(Vector((0, 1, 0))).normalized()
        for s in (1, -1):
            tip = (side * s + along * 0.8).normalized()
            wide = tip.cross(Vector((0, 1, 0))).normalized()
            rows = [[stem[k] + tip * (0.019 * t) + wide * (w * math.sin(math.pi * t) * 0.0048)
                     + Vector((0, 0.0012 * (1 - abs(w)), 0)) for w in (-1, 0, 1)] for t in (i / 6 for i in range(7))]
            f.grid("brooch_leaf", rows, m, "torso", 0.0004, loop=False, part="trim")


# {
#   "責務": {"long_skirt": "黒いロングスカートと、裾の段フリルを作る"},
#   "処理": ["ふくらみのある長いスカートを張る", "裾に2重の黒いフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def long_skirt(f):
    bell = P.skirt_bell(f, 1.055, 0.335, 0.305, 0.262, power=0.62)
    m = P.cloth(f, "satin", BLACK)
    P.skirt_tier(f, "skirt_long", bell, (0.0, 0.90), m, BLACK_EDGE, wave=(18, 0.018))
    P.skirt_tier(f, "skirt_hem", bell, (0.83, 1.0), m, BLACK_EDGE, lift=0.022, wave=(34, 0.012), part="hem")
    ring, outs = bell(1.0)
    P.ring_frill(f, "hem_ruffle", ring, outs, 0.058, BLACK_LOOK, 30, spread=0.55, lift=0.010)
    ring, outs = bell(0.80)
    P.ring_frill(f, "mid_ruffle", ring, outs, 0.042, BLACK_LOOK, 28, spread=0.75, lift=0.020)
    return bell


# {
#   "責務": {"apron_rows": "前掛けの布をスカートの前に沿わせた格子にする"},
#   "処理": ["裾を丸くした形を取る", "スカートより外へ出し、下で内側へ戻らないようにする", "ギャザーからの折りじわを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木"},
#   "戻り値": {"rows": "上から下の格子"}
# }
def apron_rows(f, tree):
    rows, radius = [], [0.0] * 121
    for j in range(61):
        t = j / 60
        row = []
        for i in range(121):
            u = i / 60 - 1
            z = f.z(1.052 + (0.545 + 0.150 * abs(u) ** 3.5 - 1.052) * t)
            a = u * (0.92 + 0.22 * t ** 0.7)
            d = Vector((math.sin(a), math.cos(a), 0))
            center = Vector((0, f.cy, z))
            radius[i] = max(radius[i], (f._ray(tree, center, d, 0.6) or 0.08) + 0.009)
            row.append((center, d))
        # スカートのひだの谷を拾わないよう、横にならして外側へそろえる
        radius = P.level_radii(radius, 5)
        rows.append([c + d * r for (c, d), r in zip(row, radius)])
    rows = P.D.fold_rows(rows, P.D.apron_creases(), False, lambda p: Vector((p.x, p.y - f.cy, 0)))
    return [[P.W.outside(f, tree, p, 0.007) for p in r] for r in rows]


# {
#   "責務": {"apron_skirt": "前掛けと、その周りの大きな白いフリルを作る"},
#   "処理": ["前掛けを張る", "左右と下の縁をたどってフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron_skirt(f):
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem"))
    rows = apron_rows(f, tree)
    f.grid("apron", rows, P.cloth(f, "cotton", WHITE), f.skirt_weights, 0.0003, loop=False, part="apron", hang=True)
    path = [r[0] for r in rows] + rows[-1][1:-1] + [r[-1] for r in rows[::-1]]
    inner = [r[8] for r in rows] + rows[-9][1:-1] + [r[-9] for r in rows[::-1]]
    outs = P.W.smooth_points([(a - b).normalized() for a, b in zip(path, inner)], 60)
    norms = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in path]
    path = [p + n * 0.003 for p, n in zip(P.W.smooth_points(path, 6), norms)]
    P.ruffle(f, "apron_frill", path, [o + n * 0.22 for o, n in zip(outs, norms)], norms, 0.060, 30, WHITE_LOOK,
               f.skirt_weights, depth=0.17, part="apron", hang=True, lobe=0.10)


# {
#   "責務": {"waist_apron": "胸の下まである白い腰帯と背中の大きなリボンを作る"},
#   "処理": ["帯を張る", "背中にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def waist_apron(f, bell):
    rows = P.waist_belt(f, "waistband", bell, 1.140, P.cloth(f, "cotton", WHITE), WHITE_EDGE)
    c = min(rows[1], key=lambda p: p.y)
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    P.big_bow(f, "backbow", Vector((0, c.y - 0.014, c.z)), (0, -1, 0), 0.125, P.cloth(f, "cotton", WHITE),
              f.skirt_weights, tail=0.30, tree=tree, part="sash", hang=True)


# {
#   "責務": {"apron_straps": "前の腰帯から肩を越えて背中の腰帯へつながるエプロンの肩ひもを作る"},
#   "処理": ["身頃と袖と腰帯より上に肩ひもを掛ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron_straps(f):
    under = [o for o in P.objs(f, "body", "sleeve_R", "sleeve_L", "sash") if "_piping" not in o.name]
    P.frill_straps(f, under, 1.128, WHITE_LOOK, width=0.046)


# {
#   "責務": {"legwear": "白いタイツと黒いストラップ靴を作る"},
#   "処理": ["タイツを作って継ぎ目を閉じる", "靴を作る", "靴の中のタイツを引っ込める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    T.socks(f, (250, 248, 252), top_z=0.90, ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=(46, 38, 50), sole_color=(30, 24, 34), style="strap", accent=(70, 60, 76), sole_h=0.028,
            gloss=0.2)
    P.tuck_feet(f, 0.0026, 0.102)


# {
#   "責務": {"build": "ロングのメイド服を組み立てる"},
#   "処理": ["身頃と飾り", "ロングスカート", "エプロンと肩ひも", "背中の開き", "脚と頭飾り", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    top = bodice(f)
    piping(f, top)
    leaf_brooch(f, top)
    bell = long_skirt(f)
    apron_skirt(f)
    waist_apron(f, bell)
    apron_straps(f)
    P.back_opening(f, top, 1.150, 1.385, P.cloth(f, "cotton", BLACK), BLACK_EDGE, SILVER)
    legwear(f)
    P.headdress(f, BLACK_LOOK, (36, 32, 46), (28, 24, 36))
    P.finish(f)
