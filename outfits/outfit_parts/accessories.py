# 身に付ける小物: 靴下、靴、ブーツ、下駄、手袋、帽子、髪飾り、王冠、猫耳、フード、かばん、マフラー。
from mathutils.bvhtree import BVHTree

import outfit_templates as T
import _preset_parts as PP
import _presetA_parts as PA
import _duffle_acc as DA
import maid
import preset_cat_hoodie as CAT
import preset_dress_tiered as TIER
from _oe_common import *

WHITE, BLACK = (250, 248, 253), (52, 46, 60)


# {
#   "責務": {"socks": "靴下を作る"},
#   "処理": ["型の靴下を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def socks(c):
    T.socks(c.f, c.color, top_z=c.p["top"], band=c.color2)


# {
#   "責務": {"shoes": "靴を作る"},
#   "処理": ["型の靴を呼ぶ"],
#   "引数": {"c": "部品の情報", "style": "loafer / strap / sneaker"},
#   "戻り値": []
# }
def shoes(c, style):
    T.shoes(c.f, color=c.color, sole_color=T.shade_of(c.color, 0.6), style=style)


# {
#   "責務": {"boots": "靴とすねの筒でブーツを作る"},
#   "処理": ["型の靴と筒を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def boots(c):
    T.shoes(c.f, color=c.color, sole_color=T.shade_of(c.color, 0.6), style="sneaker")
    PP.boot_shafts(c.f, c.p["top"], c.color, c.color2, laces=c.p["laces"] >= 0.5)


# {
#   "責務": {"gloves": "両手の手袋を作る"},
#   "処理": ["型の手袋を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def gloves(c):
    for s in (1, -1):
        PA.glove(c.f, s, c.color, x0=c.p["start"])


# {
#   "責務": {"wrist": "手首のフリルを作る"},
#   "処理": ["型の手首飾りを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def wrist(c):
    for s in (1, -1):
        PA.wrist_frill(c.f, s, c.color, c.color2)


# {
#   "責務": {"cat_ears": "猫耳を作る"},
#   "処理": ["型の耳を髪の上に作る", "色を差し替える"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def cat_ears(c):
    head, radius = T.head_frame(c.f)
    for s in (1, -1):
        CAT._ear(c.f, head, radius, s)
    for o in c.f.coll.objects:
        o["part"] = "other"
        o.data.materials[0] = c.f.mat(c.color2 if "inner" in o.name else c.color)


# {
#   "責務": {"bag": "肩かけかばんを作る"},
#   "処理": ["型のかばんを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def bag(c):
    T.bag(c.f, cloth_of(c), color=c.color, side=-1 if c.p["side"] >= 0.5 else 1)


# {
#   "責務": {"muffler": "マフラーを作る"},
#   "処理": ["下の服の当たり判定を作って型のマフラーを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def muffler(c):
    ob = cloth_of(c, ("body",))[0]
    DA.muffler(c.f, BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons]))


PARTS = [
    part("socks", "靴下・タイツ", "靴下", socks, params={"top": ("はき口の高さ m", 0.30, 0.18, 0.71)}, color=WHITE, color2=WHITE),
    part("shoes_loafer", "ローファー", "靴", lambda c: shoes(c, "loafer"), color=(104, 66, 70)),
    part("shoes_strap", "ストラップ靴", "靴", lambda c: shoes(c, "strap"), color=(72, 56, 70)),
    part("shoes_sneaker", "スニーカー", "靴", lambda c: shoes(c, "sneaker"), color=(250, 250, 252)),
    part("boots", "ブーツ", "靴", boots, params={"top": ("筒の高さ m", 0.34, 0.18, 0.55), "laces": ("編み上げ (0/1)", 1, 0, 1)},
         color=(104, 66, 70), color2=(236, 214, 150)),
    part("geta", "下駄", "靴", lambda c: T.geta(c.f, c.color, c.color2), color=(196, 150, 104), color2=(206, 70, 96)),
    part("gloves", "手袋", "小物", gloves, params={"start": ("手首側の端 (基準 m)", 0.50, 0.30, 0.56)}, color=WHITE),
    part("wrist_frill", "手首フリル", "小物", wrist, color=WHITE, color2=BLACK),
    part("hat_beret", "ベレー帽", "帽子", lambda c: T.hat(c.f, "beret", c.color, c.color2), color=(52, 60, 96),
         color2=(222, 190, 110)),
    part("hat_straw", "麦わら帽子", "帽子", lambda c: T.hat(c.f, "straw", c.color, c.color2), color=(226, 196, 130),
         color2=(206, 70, 96)),
    part("headdress_maid", "メイドの頭飾り", "髪飾り", lambda c: maid._headdress(c.f)),
    part("headdress_frill", "フリルのカチューシャ (リボン付き)", "髪飾り",
         lambda c: PP.headdress(c.f, ("cotton", c.color, c.color), c.color2, c.color2), color=WHITE, color2=BLACK),
    part("crown", "王冠", "髪飾り", lambda c: TIER.crown(c.f)),
    part("cat_ears", "猫耳", "髪飾り", cat_ears, color=(70, 56, 64), color2=(248, 196, 214)),
    part("hood_up", "猫耳フード (かぶる)", "ケープ・フード", lambda c: CAT.hood(c.f)),
    part("bag", "肩かけかばん", "かばん", bag, params={"side": ("左右 (0=右 1=左)", 1, 0, 1)}, color=(120, 80, 62)),
    part("muffler", "マフラー", "小物", muffler),
]
