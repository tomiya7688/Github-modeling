# 苺ミルク色の段フリルワンピース。白い丸襟、パフ袖、3段フリル、腰の大きいリボン。
#
# 【このファイルの地図】苺ミルク色の段フリルワンピースを作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. bodice       … 身頃
#     2. ruffle_skirt … スカートと 3 段フリル
#     3. 袖口の帯
#     4. ribbons      … 腰帯、リボン、ボタン
#     5. 靴下と靴
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "苺ミルクの段フリルワンピース"
ORDER = 201
PINK, ROSE, CREAM, RED = (248, 178, 198), (222, 92, 128), (255, 247, 240), (214, 62, 98)


# ===== 身頃 =====

# {
#   "責務": {"bodice": "白襟とパフ袖の身頃を作る"},
#   "処理": ["半袖の上着を作る", "水玉を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    # 白い丸襟とパフ袖。parts で胴と袖の両方に水玉を指定する
    return T.top(f, PINK, hem_z=1.03, sleeve=0.30, ease=0.009, collar="peter", neck=0.038, collar_color=CREAM,
                 frill=True, frill_color=CREAM, puff=0.022, drape=0.85, placket=False,
                 parts={"body": {"color": PINK, "pattern": "dot", "color2": (255, 236, 242), "scale": 2.6},
                        "sleeve": {"color": PINK, "pattern": "dot", "color2": (255, 236, 242), "scale": 2.6}})


# ===== スカート =====

# {
#   "責務": {"ruffle_skirt": "3段フリルのスカートを作る"},
#   "処理": ["土台のスカートを作る", "下の段から順にフリルを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def ruffle_skirt(f):
    # 土台のスカート (中にペチコート)
    T.skirt(f, PINK, length=0.43, waist_z=1.055, flare=0.12, petticoat=0.035, frill_color=CREAM)
    # フリルは下の段 (tier3) から順に作る。上の段ほど gap が大きく、下の段の外側に重なる
    C.tier(f, "tier3", 0.735, 0.085, PINK, 0.004, 40, RED, CREAM)
    C.tier(f, "tier2", 0.835, 0.092, CREAM, 0.010, 36, ROSE, ROSE)
    C.tier(f, "tier1", 0.935, 0.090, PINK, 0.016, 30, RED, CREAM)


# ===== 飾り =====

# {
#   "責務": {"ribbons": "腰帯と前後のリボン、胸のボタンを飾る"},
#   "処理": ["腰帯を巻く", "襟元と腰の前後にリボンを結ぶ", "ボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def ribbons(f, top):
    # 身頃とスカートの上に赤い腰帯を巻き、その帯をリボンの付け先にする
    under = C.pick(f, "body", "skirt")
    C.band(f, "sash", under, 1.025, 1.085, RED, edge=CREAM, gap=0.008)
    sash = C.pick(f, "sash")[0]
    # 襟元、腰の斜め前、背中 (大きいもの) の順にリボン
    C.bow_on(f, top, "collar_bow", 0.0, 1.338, 0.052, RED, gap=0.018, tail=1.5, knot=(255, 214, 120))
    C.bow_on(f, sash, "waist_bow", 0.062, 1.055, 0.048, RED, gap=0.010, tail=2.0)
    C.bow_on(f, sash, "back_bow", 0.0, 1.055, 0.125, RED, front=False, gap=0.020, tail=1.6)
    # 胸に縦 3 個のボタン
    C.buttons(f, top, 0.0, (1.255, 1.205, 1.155), 0.0065, CREAM)


# ===== 組み立て =====

# {
#   "責務": {"build": "段フリルワンピースを組み立てる"},
#   "処理": ["身頃", "スカート", "袖口", "飾り", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、スカート、袖口、飾り
    top = bodice(f)
    ruffle_skirt(f)
    C.sleeve_band(f, None, RED, frill=CREAM, width=0.022)
    ribbons(f, top)
    # 足もと。靴下にはリボンを付ける
    T.socks(f, CREAM, top_z=0.34, band=PINK,
            decor=[{"type": "ribbon", "at": "sock", "side": "both", "size": 0.020, "color": RED}])
    T.shoes(f, color=(196, 66, 100), sole_color=(120, 46, 70), style="strap", accent=CREAM, gloss=0.8)
