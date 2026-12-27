# 参考画像プリセット: からし色のダッフルコート、赤いマフラー、紺のショートパンツ、虎の耳、ひまわりの髪飾り。
import os, sys
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _duffle_coat as D
import _duffle_acc as A

NAME = "ダッフルコートと赤いマフラー"
ORDER = 304


# {
#   "責務": {"coat": "ダッフルコートを部位ごとに組み立てる"},
#   "処理": ["身頃と袖", "前の飾り", "肩あてと袖口のベルト", "フード"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"on": "身頃の前面の Front"}
# }
def coat(f):
    body = D.body(f)
    on = D.Front(f, body)
    D.sleeves(f)
    D.placket(f, on)
    D.back_seam(f, on)
    D.toggles(f, on)
    D.pockets(f, on)
    D.shoulder_flaps(f, C.drape(f, C.pick(f, "body", "sleeve_R", "sleeve_L")))
    D.cuff_straps(f)
    D.hood(f, on)
    return on


# {
#   "責務": {"build": "ダッフルコートの衣装を組み立てる"},
#   "処理": ["ショートパンツ", "コート", "マフラー", "靴下と靴", "耳と髪飾り"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    A.shorts(f)
    on = coat(f)
    A.muffler(f, on.tree)
    T.socks(f, color=(246, 244, 240), top_z=0.24)
    T.shoes(f, color=(112, 78, 58), sole_color=(66, 46, 38), style="loafer", accent=(86, 58, 44), sole_h=0.022)
    A.ears(f)
    A.sunflower(f)
