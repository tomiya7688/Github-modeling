# 参考画像プリセット: 襟の尖った白シャツ、紺の交差リボンと襟の十字、肩を落とした紺のリブ編みカーディガン、紺のひだスカート。
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _new3_parts as N

NAME = "落ち肩カーディガンと白シャツ"
ORDER = 330
WHITE, SHADE, NAVY = (250, 250, 254), (142, 156, 196), (62, 72, 104)
RIB, DEEP, TIE, BLUE = (52, 60, 90), (36, 40, 60), (40, 40, 66), (116, 140, 182)


# {
#   "責務": {"shirt": "尖った襟と前立てのある白い長袖シャツを作る"},
#   "処理": ["型の上着を作る", "胸の谷を布で渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def shirt(f):
    top = T.top(f, WHITE, hem_z=1.010, sleeve=0.92, ease=0.014, collar="none", neck=0.038, drape=0.8,
                sleeve_loose=0.004, stitch=SHADE, name="blouse")
    return P.bridge_top(f, top)


# {
#   "責務": {"shirt_collar": "首の立ち上がりと、胸に寝る尖った襟を付ける"},
#   "処理": ["立ち上がり", "左右の襟先"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def shirt_collar(f):
    N.collar_stand(f, "shirtcollar", WHITE, SHADE)
    obs = [o for o in P.objs(f, "body") if o.name.endswith("_body")]
    for s, side in ((1, "R"), (-1, "L")):
        N.collar_point(f, "shirtcollar_" + side, obs, s, WHITE, SHADE)


# {
#   "責務": {"shirt_buttons": "前立てに白いボタンを並べる"},
#   "処理": ["胸からみぞおちへ置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def shirt_buttons(f, top):
    P.C.buttons(f, top, 0.0, (1.250, 1.190, 1.140), 0.0052, (214, 222, 240), gap=0.0060)


# {
#   "責務": {"cross_tie": "襟の下で交差する紺のリボンと、中央の留めを作る"},
#   "処理": ["左右から斜めに帯を通す", "先を明るい青にする", "交点に留めを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cross_tie(f):
    obs = [o for o in P.objs(f, "body", "collar") if "edge" not in o.name]
    for s in (1, -1):
        gap = 0.0046 + (0.0009 if s > 0 else 0.0)
        N.surface_line(f, obs, "crosstie", [(s * 0.022, 1.345), (0.0, 1.307), (-s * 0.026, 1.279)], 0.0068, TIE, gap)
        N.surface_line(f, obs, "crosstie_tip", [(-s * 0.026, 1.279), (-s * 0.056, 1.248)], 0.0080, BLUE, gap)
    lay = T.layer(f, obs)
    p = lay(Vector((0.0, 0.3, f.z(1.307))), 0.0050)
    f.button("crosstie_pin", p, Vector((0, 1, 0)), 0.0048, f.mat(BLUE, gloss=0.8), "torso")


# {
#   "責務": {"collar_cross": "左の襟先に小さな紺の十字を付ける"},
#   "処理": ["襟の表面へ縦と横の帯を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def collar_cross(f):
    obs = [o for o in P.objs(f, "body", "collar") if "edge" not in o.name]
    x, z = -0.046, 1.327
    N.surface_line(f, obs, "collarcross_v", [(x, z + 0.011), (x, z - 0.011)], 0.0028, TIE, 0.0042)
    N.surface_line(f, obs, "collarcross_h", [(x - 0.010, z + 0.001), (x + 0.010, z + 0.001)], 0.0028, TIE, 0.0050)


# {
#   "責務": {"skirt_and_legs": "紺のひだスカート、紺のハイソックス、茶のローファーを作る"},
#   "処理": ["太もも丈のスカート", "靴下", "靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt_and_legs(f):
    T.skirt(f, (74, 82, 112), length=0.36, waist_z=1.045, ease=0.010, flare=0.075, pleats=24, band_color=RIB,
            hem_line=BLUE)
    T.socks(f, (44, 48, 74), top_z=0.50, band=(66, 74, 106), ease=0.0016)
    P.weld_socks(f)
    T.shoes(f, color=(86, 56, 58), sole_color=(50, 34, 40), style="loafer", sole_h=0.022, gloss=0.35)


# {
#   "責務": {"neck_line": "カーディガンの胸元の上端の高さを角度から返す"},
#   "処理": ["前は中央が低い V 字、脇と後ろは胸の下の高さにする"],
#   "引数": {"a": "正面を 0 とする角度"},
#   "戻り値": {"z": "基準の体の高さ"}
# }
def neck_line(a):
    if math.cos(a) <= 0:
        return 1.250
    return 1.092 + 0.158 * abs(math.sin(a)) ** 1.1


# {
#   "責務": {"cardigan_body": "肩を落として羽織ったカーディガンの胴を一周の布で作る"},
#   "処理": ["シャツとスカートを包む格子を測る", "布を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"rows": "上から下への輪の列"}
# }
def cardigan_body(f):
    under = P.W.surface_tree([o for o in P.objs(f, "body", "skirt", "hem", "hemline", "sash")])
    rows = N.wrap_rows(f, [under, f.torso, f.legs[1], f.legs[-1]], neck_line, 0.800, 0.0060, fold=0.0035)
    cloth = P.cloth(f, "cotton", NAVY)
    f.grid("cardigan_body", rows, cloth, cardigan_weights(f), 0.0009, part="other", hang=True)
    return rows


# {
#   "責務": {"cardigan_weights": "胴は胸の骨、腰から下はスカートと同じ動きにする重みの関数を返す"},
#   "処理": ["高さで使い分ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"fn": "座標から重みを返す関数"}
# }
def cardigan_weights(f):
    return lambda p: f.weights_at(p, "torso") if p.z > f.z(1.04) else f.skirt_weights(p)


# {
#   "責務": {"cardigan_ribs": "胸元の上端と裾に、縦うねのリブ帯を重ねる"},
#   "処理": ["上の段を浮かせてうねを付ける", "裾の段も同じにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "胴の輪の列"},
#   "戻り値": []
# }
def cardigan_ribs(f, rows):
    w = cardigan_weights(f)
    for name, part_rows in (("cardigan_neckrib", rows[:5]), ("cardigan_hemrib", rows[-4:])):
        band = N.push_rows(f, part_rows, 0.0012, ribs=44, depth=0.0017)
        f.grid(name, band, P.cloth(f, "cotton", RIB), w, 0.0006, part="other", hang=True)
    P.trim(f, "cardigan_topline", N.push_rows(f, rows[:1], 0.0030)[0], 0.0022, DEEP, w, True)


# {
#   "責務": {"cardigan_placket": "前の合わせの帯と大きいボタンを付ける"},
#   "処理": ["中央の布に沿う帯を通す", "ボタンを3つ置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "胴の輪の列"},
#   "戻り値": []
# }
def cardigan_placket(f, rows):
    w = cardigan_weights(f)
    n = len(rows[0])
    for i in (-2, 2):
        line = [row[i % n] + Vector((0, 0.0032, 0)) for row in rows]
        P.trim(f, "cardigan_placket", line, 0.0015, DEEP, w)
    for j in (6, 14, 23):
        p = rows[j][0] + Vector((0, 0.0035, 0))
        f.button("cardigan_button", p, Vector((0, 1, 0)), 0.0085, f.mat(DEEP, gloss=0.6), w)


# {
#   "責務": {"cardigan_sleeve": "二の腕の途中から手の甲まで覆う、たるんだ袖を作る"},
#   "処理": ["シャツの袖の外側を測る", "上端にたるみのうねを付ける", "袖口と上端にリブを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def cardigan_sleeve(f, s):
    side = "R" if s > 0 else "L"
    under = P.W.surface_tree(P.objs(f, "sleeve_" + side))
    xs = [0.200 + (0.548 - 0.200) * k / 40 for k in range(41)]
    # 肩側は重なったしわ、手首は少し絞る
    loose = lambda t, a: (0.0065 + 0.009 * math.sin(math.pi * min(t * 1.15, 1.0))
                          + 0.0048 * max(0.0, math.sin(t * 34 + 1.6 * math.sin(a * 2))) * max(0.0, 1 - t * 2.6)
                          + 0.0022 * math.sin(t * 19 + a * 3) * t)
    rows, radial = N.arm_rows(f, s, xs, loose, under)
    f.grid("cardigan_sleeve_" + side, rows, P.cloth(f, "cotton", NAVY), "arm", 0.0009, part="sleeve_" + side)
    for name, part_rows in (("cardigan_armrib_", rows[:3]), ("cardigan_cuffrib_", rows[-5:])):
        band = [[p + radial[i] * (0.0012 + 0.0014 * (i % 2)) for i, p in enumerate(r)] for r in part_rows]
        f.grid(name + side, band, P.cloth(f, "cotton", RIB), "arm", 0.0006, part="sleeve_" + side)


# {
#   "責務": {"cardigan": "肩を落としたカーディガン一式を作る"},
#   "処理": ["胴", "リブ帯", "前の合わせ", "左右の袖"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cardigan(f):
    rows = cardigan_body(f)
    cardigan_ribs(f, rows)
    cardigan_placket(f, rows)
    for s in (1, -1):
        cardigan_sleeve(f, s)


# {
#   "責務": {"build": "落ち肩カーディガンと白シャツの服を組み立てる"},
#   "処理": ["シャツ", "襟と襟元の飾り", "スカートと脚まわり", "カーディガン", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    top = shirt(f)
    shirt_collar(f)
    shirt_buttons(f, top)
    cross_tie(f)
    collar_cross(f)
    skirt_and_legs(f)
    cardigan(f)
    P.finish(f)
