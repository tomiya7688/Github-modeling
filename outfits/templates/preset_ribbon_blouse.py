# ===== このファイルの地図 =====
# 作る物: 桃色のパフ袖ブラウス、背中の大リボン、黒い段スカートとレース、腰帯、長い靴下と黒ブーツ
# 呼ばれる順:
#   build
#     blouse → collar_frill → front_details → (背中の開き)
#     → skirt_upper → skirt_lower → waist → corset_band → corset_buttons
#     → back_ribbon → legwear
# 関数の役割:
#   blouse〜front_details … 上の服
#   skirt_upper / skirt_lower … スカート 2 段とレース
#   corset_band / corset_buttons / waist … 腰まわり
#   back_ribbon … 背中のリボン
#   legwear … 靴下とブーツ
# P は _preset_parts、X は _waist_parts (同じフォルダの共通部品)

# 衣装の型: 桃色のパフ袖ブラウス、背中の大きなリボン、黒い段スカートとレース、長い靴下と黒ブーツ。
"""桃色ブラウスと黒い段スカートの服。"""
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _waist_parts as X

NAME = "背中リボンの桃色ブラウス"
ORDER = 220
PINK, PINK_DARK, PINK_PALE = (248, 188, 204), (214, 138, 166), (255, 222, 230)
BLACK, BLACK_EDGE, LACE = (58, 48, 56), (96, 80, 92), (255, 238, 240)
PINK_LOOK = ("satin", PINK, PINK_DARK)


# ===== ブラウスと襟 =====
# {
#   "責務": {"blouse": "パフ袖で首元と袖口にフリルのある桃色ブラウスを作る"},
#   "処理": ["型の上着を作る", "手首に広がるフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def blouse(f):
    top = T.top(f, PINK, hem_z=1.028, sleeve=0.97, ease=0.010, collar="stand", neck=0.038, frill=False,
                drape=0.75, sleeve_loose=0.014, puff=0.022, cuff_color=PINK, stitch=PINK_DARK)
    P.cuff_ruffle(f, 0.034, PINK_LOOK, flare=0.6)
    return P.bridge_top(f, top)


# {
#   "責務": {"collar_frill": "立ち襟の付け根に下向きのフリルを一周させる"},
#   "処理": ["襟の下端を測る", "肩へ寝かせたフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def collar_frill(f, top):
    # 身頃の頂点の最後の一周分 (T.N 個) を、襟の下端の輪として使う
    neck = [v.co.copy() for v in top.data.vertices][-P.T.N:]
    c = sum(neck, Vector()) / len(neck)
    # 輪の中心から外へ向く方向を作り、少し下向き (肩へ寝かせる) のフリルを付ける
    outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in neck]
    P.ruffle(f, "collarfrill", [p + o * 0.004 + Vector((0, 0, 0.006)) for p, o in zip(neck, outs)],
               [o + Vector((0, 0, -0.55)) for o in outs], [Vector((0, 0, 1))] * len(neck), 0.024, 22, PINK_LOOK,
               "torso", depth=0.14, closed=True, part="collar", lobe=0.08)


# ===== 前立て =====
# {
#   "責務": {"front_details": "胸元の前立てにパールのボタンを並べる"},
#   "処理": ["前立ての両脇に細い縁を通す", "ボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def front_details(f, top):
    # 中央の左右に細い縁を 2 本
    for s in (1, -1):
        P.trim(f, "placket_line", P.on_body(f, top, [(s * 0.016, 1.34), (s * 0.016, 1.07)], 0.0065), 0.0016,
               PINK_DARK)
    # ボタンを 4 個
    P.C.buttons(f, top, 0.0, (1.31, 1.25, 1.19, 1.13), 0.0058, (255, 246, 248), gap=0.0068)


# ===== スカート =====
# {
#   "責務": {"skirt_upper": "黒いスカートの上の段を作る"},
#   "処理": ["腰から膝の上まで広がる形を決めて段を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def skirt_upper(f):
    # 腰から膝の上まで広がる形 (bell) を決め、上の段はその 0〜70% に張る
    bell = P.skirt_bell(f, 1.055, 0.72, 0.268, 0.222, power=0.8)
    P.skirt_tier(f, "skirt_top", bell, (0.0, 0.70), P.cloth(f, "cotton", BLACK), BLACK_EDGE, lift=0.024,
                 wave=(12, 0.014))
    return bell


# {
#   "責務": {"skirt_lower": "黒い下の段と裾の2重レースを作る"},
#   "処理": ["下の段を張る", "裾と内側にレースを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def skirt_lower(f, bell):
    rows = P.skirt_tier(f, "skirt_bottom", bell, (0.52, 1.0), P.cloth(f, "cotton", BLACK), BLACK_EDGE,
                        wave=(18, 0.008), part="hem")
    # 下の段 (52〜100%、上の段と少し重なる) の裾にレースを垂らす
    ring, outs = rows[-1], bell(1.0)[1]
    P.lace_ring(f, "skirt_lace", [p + Vector((0, 0, 0.006)) for p in ring], outs, 0.040, LACE, spread=0.35)


# ===== 腰帯 =====
# {
#   "責務": {"corset_band": "スカートと同じ黒の、高い位置まである腰帯を体に沿わせて張る"},
#   "処理": ["帯を張る", "上下の縁と前の2本の縫い目を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "スカートの輪の関数"},
#   "戻り値": {"rows": "下から上の輪"}
# }
def corset_band(f, bell):
    # 帯の輪を作って張る
    rows = X.belt_rows(f, 1.012, 1.114, 0.0092, bell)
    f.grid("corset", rows, P.cloth(f, "cotton", BLACK), "torso", 0.0009, part="sash")
    # 上下の縁と、前の左右の縫い目
    for r in (rows[0], rows[-1]):
        P.trim(f, "corset_edge", r, 0.0022, BLACK_EDGE, closed=True, part="sash")
    for i in (13, -13):
        path = [r[i] + Vector((0, 0.0014, 0)) for r in rows]
        P.trim(f, "corset_seam", path, 0.0014, BLACK_EDGE, part="sash")
    return rows


# {
#   "責務": {"corset_buttons": "腰帯の前に2列の丸い飾りボタンを並べる"},
#   "処理": ["前の縫い目の内側にボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "腰帯の輪"},
#   "戻り値": []
# }
def corset_buttons(f, rows):
    # 帯の 3 段に、左右 1 個ずつボタンを置く
    for j in (1, 3, 5):
        for i in (8, -8):
            p = rows[j][i]
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            f.button("corsetbutton", p + out * 0.001, out, 0.0052, f.mat(PINK_PALE, gloss=0.8), "torso",
                     part="sash")


# ===== 腰まわり =====
# {
#   "責務": {"waist": "裾を入れてふくらませた身頃、黒い腰帯、脇から背中へ回る桃色の結びひもを作る"},
#   "処理": ["身頃の裾", "腰帯とボタン", "結びひもと脇の留めボタン"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "スカートの輪の関数"},
#   "戻り値": {"rows": "結びひもの列"}
# }
def waist(f, bell):
    # 身頃の裾をふくらませ、腰帯とボタンを付ける
    X.blouson(f, "blouson", 1.098, 1.180, 0.023, P.cloth(f, "cotton", PINK))
    corset_buttons(f, corset_band(f, bell))
    # 脇から背中へ回る桃色のひもと、両端の留めボタン
    rows = X.side_band(f, 1.056, 1.098, 0.0132, P.cloth(f, "satin", PINK), PINK_DARK)
    for i in (0, -1):
        p = rows[2][i]
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        f.button("tiebutton", p + out * 0.002, out, 0.0085, f.mat(PINK_DARK, gloss=0.5), "torso", part="sash")
    return rows


# ===== 背中のリボン =====
# {
#   "責務": {"back_ribbon": "背中の大きなリボンと、先にレースの付いた長い垂れを作る"},
#   "処理": ["結びひもの背中の中央にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "結びひもの列"},
#   "戻り値": []
# }
def back_ribbon(f, rows):
    # ひもの輪でいちばん後ろの点を探し、その高さの背中の中央を結ぶ位置にする
    c = min(rows[2], key=lambda p: p.y)
    c = Vector((0.0, c.y - 0.010, c.z))
    # 垂れが服にめり込まないように、服の当たり判定を渡す
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    X.ribbon(f, "backbow", c, (0, -1, 0), 0.118, P.cloth(f, "satin", PINK), f.skirt_weights, tail=0.27, tree=tree,
             lines=((-1.0, PINK_DARK), (1.0, PINK_DARK)), edge=PINK_DARK, lace=LACE)


# ===== 脚まわり =====
# {
#   "責務": {"legwear": "黒い長い靴下と、ひざ下までの黒ブーツを作る"},
#   "処理": ["靴下", "厚底の靴", "筒を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    # 靴下 → 靴 → 靴の上に筒を重ねてブーツにする
    T.socks(f, (50, 40, 48), top_z=0.70, band=(78, 62, 74), ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=(48, 36, 42), sole_color=(30, 24, 30), style="loafer", sole_h=0.030, gloss=0.08)
    P.boot_shafts(f, 0.43, (48, 36, 42), (100, 78, 90))


# ===== 組み立て =====
# {
#   "責務": {"build": "桃色ブラウスの服を組み立てる"},
#   "処理": ["ブラウス", "襟と前の飾りと背中の開き", "スカート", "腰まわりと背中のリボン", "脚まわり", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 上の服と、背中の開き
    top = blouse(f)
    collar_frill(f, top)
    front_details(f, top)
    P.back_opening(f, top, 1.10, 1.385, P.cloth(f, "satin", PINK), PINK_DARK, (255, 246, 248))
    # スカート → 腰まわりと背中のリボン → 脚。最後に陰を焼き込む
    bell = skirt_upper(f)
    skirt_lower(f, bell)
    back_ribbon(f, waist(f, bell))
    legwear(f)
    P.finish(f)
