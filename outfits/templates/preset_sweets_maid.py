# 参考画像プリセット: 桃色のメイド風ワンピース、大きい衿と胸のリボン、前立てのフリル、白い幅広の帯とエプロン、白ニーソ、桃色の靴、猫耳。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F
import _sweets_parts as S

NAME = "桃色スイーツメイド"
ORDER = 324
WHITE, PINK, PALE, ROSE, SHOE = (252, 250, 253), (246, 184, 206), (253, 214, 228), (228, 132, 170), (214, 112, 160)
BLUE = (182, 188, 232)
COLLAR, RIBBON = (242, 166, 194), (232, 140, 178)
WHITE_LOOK = ("cotton", WHITE, (222, 202, 224))
PINK_LOOK = ("cotton", PINK, ROSE)


# {
#   "責務": {"bodice": "パフ半袖の桃色の身頃と、大きい衿と胸の前立てを組み立てる"},
#   "処理": ["身頃と半袖", "大きい衿", "前立て"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bodice(f):
    top = blouse(f)
    for side in (1, -1):
        S.collar_half(f, top, side, COLLAR, ROSE, WHITE)
    chest_placket(f, top)


# {
#   "責務": {"blouse": "襟と前立ての無い桃色の身頃とパフ半袖を作る"},
#   "処理": ["身頃と半袖を作る", "既定のリブ襟を外す", "胸の谷を渡す", "袖口にフリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def blouse(f):
    top = T.top(f, PINK, hem_z=1.030, sleeve=0.34, ease=0.010, collar="none", neck=0.038, drape=0.8, puff=0.022,
                cuff_color=WHITE, placket=False, stitch=ROSE)
    F.drop(f, "top_neck")
    F.settle_chest(f)
    P.cuff_ruffle(f, 0.022, WHITE_LOOK, flare=0.7, name="sleeveruffle")
    return top


# {
#   "責務": {"chest_placket": "衿の合わせ目から帯まで下りる前立てと、両脇の桃色のフリルとボタンを作る"},
#   "処理": ["帯", "左右のフリル", "4個のボタン"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def chest_placket(f, top):
    S.placket_band(f, top, 1.098, 1.346, 0.014, PINK)
    for side in (1, -1):
        S.placket_frill(f, top, side, 1.100, 1.332, 0.014, 0.022, ("cotton", PALE, ROSE))
    S.surface_buttons(f, "frontbutton", top, (0.0,), (1.268, 1.228, 1.188, 1.148), 0.0050, WHITE, "other", 0.0052)


# {
#   "責務": {"skirt": "桃色の2段スカートと内側の白いフリルを作る"},
#   "処理": ["内側のフリル", "桃色の段と裾フリル"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    bell = P.skirt_bell(f, 1.050, 0.752, 0.235, 0.192, power=0.72)
    ring, outs = bell(0.93)
    P.ring_frill(f, "underfrill", ring, outs, 0.034, WHITE_LOOK, 34, spread=0.45)
    F.tiered_skirt(f, bell, PINK, ROSE, WHITE_LOOK, split=0.66, width=0.028)


# {
#   "責務": {"apron": "2列ボタンの白い腰帯とフリルのエプロン、肩のフリルひも、背中の結びを作る"},
#   "処理": ["腰帯と2列のボタン", "前のエプロン", "肩ひもを背中の帯までつなぐ", "背中の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron(f):
    waist_band(f)
    F.front_apron(f, "apron_front", 1.035, 0.860, (52, 46), WHITE_LOOK, width=0.028)
    F.shoulder_straps(f, WHITE, width=0.020, look=WHITE_LOOK, frill=0.026, z0=1.095)
    F.back_tie(f, "apron_backbow", 1.062, 0.066, 0.19, WHITE)


# {
#   "責務": {"waist_band": "胸の下までの白い幅広の帯と、2列の桃色のボタンを作る"},
#   "処理": ["帯", "左右3個ずつのボタン"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def waist_band(f):
    F.high_waist(f, "apron_band", 1.025, 1.102, WHITE, WHITE_LOOK[2])
    band = next(o for o in P.objs(f, "sash") if o.name.endswith("_apron_band"))
    S.surface_buttons(f, "bandbutton", band, (-0.026, 0.026), (1.087, 1.069, 1.051), 0.0058, ROSE, "sash", 0.0022)


# {
#   "責務": {"legs": "白ニーソと桃色の靴、足首の大きな蝶結びを作る"},
#   "処理": ["靴下", "靴", "足首の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legs(f):
    T.socks(f, WHITE, top_z=0.66, band=(236, 228, 240))
    P.weld_socks(f)
    T.shoes(f, color=SHOE, sole_color=(166, 82, 126), style="strap", accent=PINK, gloss=0.75, sole_h=0.030)
    for s, side in ((1, "R"), (-1, "L")):
        ring = P.leg_ring(f, s, f.z(0.128), 0.004)[0]
        p = max(ring, key=lambda q: q.y)
        P.big_bow(f, "anklebow", p + Vector((0, 0.004, 0)), (0, 1, 0.1), 0.036, P.cloth(f, "satin", PINK), side,
                  tail=0.045, part="socks_" + side)


# {
#   "責務": {"head_hands": "別体の袖口、髪のリボンと飾り、猫耳を付ける"},
#   "処理": ["手首の袖口", "髪の左右のリボンと赤い実", "耳が無ければ猫耳"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def head_hands(f):
    F.wrist_cuffs(f, WHITE, WHITE_LOOK)
    F.hair_bows(f, BLUE, size=0.030, tail=0.085)
    for s in (1, -1):
        p, n = F.hair_spot(f, (s * 0.85, 0.35, 0.40), 0.020)
        F.heart(f, "hairberry", p, n, 0.014, (236, 96, 132), lambda q: T.HEADW, part="hat")
    F.cat_ears(f, PALE, ROSE)


# {
#   "責務": {"build": "桃色スイーツメイドを組み立てる"},
#   "処理": ["身頃", "スカート", "エプロン", "衿の合わせ目の胸のリボン", "脚", "手首と頭", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    bodice(f)
    skirt(f)
    apron(f)
    S.chest_ribbon(f, 1.354, RIBBON, WHITE)
    legs(f)
    head_hands(f)
    P.finish(f)
