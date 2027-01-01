# 身に付ける小物: 靴下、靴、ブーツ、下駄、手袋、帽子、髪飾り、王冠、猫耳、フード、かばん、マフラー。
# 小物の名前・分類・色・調整の範囲は、隣の _accessories.json で変える。ここには作る処理だけを書く。
import json
import os

from mathutils.bvhtree import BVHTree

import outfit_templates as T
import _preset_parts as PP
import _presetA_parts as PA
import _duffle_acc as DA
import maid
import preset_cat_hoodie as CAT
import preset_dress_tiered as TIER
from _oe_common import *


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


# {
#   "責務": {"geta": "下駄を作る"},
#   "処理": ["型の下駄を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def geta(c):
    T.geta(c.f, c.color, c.color2)


# {
#   "責務": {"beret": "ベレー帽を作る"},
#   "処理": ["型の帽子をベレーの形で呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def beret(c):
    T.hat(c.f, "beret", c.color, c.color2)


# {
#   "責務": {"straw_hat": "麦わら帽子を作る"},
#   "処理": ["型の帽子を麦わらの形で呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def straw_hat(c):
    T.hat(c.f, "straw", c.color, c.color2)


# {
#   "責務": {"maid_headdress": "メイドの頭飾りを作る"},
#   "処理": ["メイド服の型の頭飾りを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def maid_headdress(c):
    maid._headdress(c.f)


# {
#   "責務": {"frill_headdress": "リボン付きのフリルのカチューシャを作る"},
#   "処理": ["共通の頭飾りを、綿の布と指定の2色で呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def frill_headdress(c):
    cloth = ("cotton", c.color, c.color)
    PP.headdress(c.f, cloth, c.color2, c.color2)


# {
#   "責務": {"crown": "王冠を作る"},
#   "処理": ["段フリルドレスの型の王冠を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def crown(c):
    TIER.crown(c.f)


# {
#   "責務": {"cat_hood": "かぶった状態の猫耳フードを作る"},
#   "処理": ["猫耳パーカーの型のフードを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def cat_hood(c):
    CAT.hood(c.f)


# 設定の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {
    "靴下": ("socks", socks),
    "ローファー": ("shoes_loafer", lambda c: shoes(c, "loafer")),
    "ストラップ靴": ("shoes_strap", lambda c: shoes(c, "strap")),
    "スニーカー": ("shoes_sneaker", lambda c: shoes(c, "sneaker")),
    "ブーツ": ("boots", boots),
    "下駄": ("geta", geta),
    "手袋": ("gloves", gloves),
    "手首フリル": ("wrist_frill", wrist),
    "ベレー帽": ("hat_beret", beret),
    "麦わら帽子": ("hat_straw", straw_hat),
    "メイドの頭飾り": ("headdress_maid", maid_headdress),
    "フリルのカチューシャ": ("headdress_frill", frill_headdress),
    "王冠": ("crown", crown),
    "猫耳": ("cat_ears", cat_ears),
    "猫耳フード": ("hood_up", cat_hood),
    "肩かけかばん": ("bag", bag),
    "マフラー": ("muffler", muffler),
}
# 設定の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {"はき口の高さ": "top", "筒の高さ": "top", "編み上げ": "laces", "手首側の端": "start", "左右": "side"}


# {
#   "責務": {"load_parts": "設定ファイルから小物の一覧を作る"},
#   "処理": ["設定を読む", "項目ごとに作る処理を選び、色と調整の範囲を付けて部品にする"],
#   "引数": {},
#   "戻り値": {"parts": "部品の一覧 (設定に書いた順)"}
# }
def load_parts():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_accessories.json")
    with open(path, encoding="utf-8") as fh:
        settings = json.load(fh)
    parts = []
    for name, item in settings.items():
        # "_" で始まる項目は説明なので部品にしない
        if name.startswith("_"):
            continue
        key, build = BUILDERS[item["作り"]]
        params = {PARAM_KEYS[label]: tuple(values) for label, values in item.get("調整", {}).items()}
        # 色の指定がない部品は、型が持つ色のままにする
        colors = {arg: tuple(item[label]) for label, arg in (("色", "color"), ("色2", "color2")) if label in item}
        parts.append(part(key, name, item["分類"], build, params=params, **colors))
    return parts


PARTS = load_parts()
