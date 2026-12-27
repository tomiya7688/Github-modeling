# 衣装の型: 桃色のパフ袖ブラウス、背中の大きなリボン、黒い段スカートとレース、長い靴下と黒ブーツ。
"""桃色ブラウスと黒い段スカートの服。"""
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P

NAME = "背中リボンの桃色ブラウス"
ORDER = 220
PINK, PINK_DARK, PINK_PALE = (248, 188, 204), (214, 138, 166), (255, 222, 230)
BLACK, BLACK_EDGE, LACE = (58, 48, 56), (96, 80, 92), (255, 238, 240)
PINK_LOOK = ("satin", PINK, PINK_DARK)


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
    neck = [v.co.copy() for v in top.data.vertices][-P.T.N:]
    c = sum(neck, Vector()) / len(neck)
    outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in neck]
    P.ruffle(f, "collarfrill", [p + o * 0.004 + Vector((0, 0, 0.006)) for p, o in zip(neck, outs)],
               [o + Vector((0, 0, -0.55)) for o in outs], [Vector((0, 0, 1))] * len(neck), 0.024, 22, PINK_LOOK,
               "torso", depth=0.14, closed=True, part="collar", lobe=0.08)


# {
#   "責務": {"front_details": "胸元の前立てにパールのボタンを並べる"},
#   "処理": ["前立ての両脇に細い縁を通す", "ボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def front_details(f, top):
    for s in (1, -1):
        P.trim(f, "placket_line", P.on_body(f, top, [(s * 0.016, 1.34), (s * 0.016, 1.07)], 0.0065), 0.0016,
               PINK_DARK)
    P.C.buttons(f, top, 0.0, (1.31, 1.25, 1.19, 1.13), 0.0058, (255, 246, 248), gap=0.0068)


# {
#   "責務": {"skirt_upper": "黒いスカートの上の段を作る"},
#   "処理": ["腰から膝の上まで広がる形を決めて段を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def skirt_upper(f):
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
    ring, outs = rows[-1], bell(1.0)[1]
    P.lace_ring(f, "skirt_lace", [p + Vector((0, 0, 0.006)) for p in ring], outs, 0.040, LACE, spread=0.35)


# {
#   "責務": {"waist": "桃色の太い腰帯を巻く"},
#   "処理": ["スカートの上端から身頃へ帯を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "スカートの輪の関数"},
#   "戻り値": {"rows": "帯の輪"}
# }
def waist(f, bell):
    return P.waist_belt(f, "waistband", bell, 1.095, P.cloth(f, "kimono", PINK), PINK_DARK)


# {
#   "責務": {"back_ribbon": "背中の大きなリボンと、先にレースの付いた長い垂れを作る"},
#   "処理": ["帯の背中側にリボンを結ぶ", "垂れの先にレースを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "帯の輪"},
#   "戻り値": []
# }
def back_ribbon(f, rows):
    c = min(rows[1], key=lambda p: p.y)
    c = Vector((0.0, c.y - 0.012, c.z))
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    tails = P.big_bow(f, "backbow", c, (0, -1, 0), 0.135, P.cloth(f, "satin", PINK), f.skirt_weights, tail=0.25,
                      tree=tree, part="sash", hang=True)
    for t in tails:
        end = t[-2]
        f.frill("backbow_lace", end, [Vector((0, -0.15, -1))] * len(end), [Vector((0, -1, 0))] * len(end), 0.028, None,
                f.skirt_weights, closed=False, pleats=8, part="sash", hang=True, lace=LACE)


# {
#   "責務": {"legwear": "黒い長い靴下と、ひざ下までの黒ブーツを作る"},
#   "処理": ["靴下", "厚底の靴", "筒を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    T.socks(f, (50, 40, 48), top_z=0.70, band=(78, 62, 74), ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=(48, 36, 42), sole_color=(30, 24, 30), style="loafer", sole_h=0.030, gloss=0.08)
    P.boot_shafts(f, 0.43, (48, 36, 42), (100, 78, 90))


# {
#   "責務": {"build": "桃色ブラウスの服を組み立てる"},
#   "処理": ["ブラウス", "襟と前の飾りと背中の開き", "スカート", "腰帯と背中のリボン", "脚まわり", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    top = blouse(f)
    collar_frill(f, top)
    front_details(f, top)
    P.back_opening(f, top, 1.10, 1.385, P.cloth(f, "satin", PINK), PINK_DARK, (255, 246, 248))
    bell = skirt_upper(f)
    skirt_lower(f, bell)
    back_ribbon(f, waist(f, bell))
    legwear(f)
    P.finish(f)
