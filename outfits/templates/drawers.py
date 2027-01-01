# 服の型: ドロワーズ (下着ではなく服)。ふわっと広がるスカートの衣装には outfit_build.py が重ねて作る。
# 寸法と色は、隣の _drawers.json で変える。
import json
import os

import bpy

import outfit_templates as T

NAME = "ドロワーズ"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_drawers.json"), encoding="utf-8") as _f:
    CFG = json.load(_f)
# 短いはきものには要らない、ズボンの型の飾り (名前の一部で見分ける)
UNUSED = ("band", "belt", "buckle", "loop", "fly", "pocket", "btn", "cargo")


# {
#   "責務": {"build_shape": "ドロワーズの形を作る"},
#   "処理": ["ズボンの型で短い丈を作る"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)"},
#   "戻り値": {"made": "今作った部品の一覧"}
# }
def build_shape(f):
    before = set(f.coll.objects)
    color = tuple(CFG["色"])
    # 寸法はクラシックロリータの衣装のドロワーズと同じ
    T.pants(f, color, ankle_z=CFG["裾の高さ"], waist_z=CFG["腰の高さ"], ease=CFG["ゆとり"], loose=CFG["ふくらみ"],
            parts={"hip": {"color": color}, "leg": {"color": color}})
    return [o for o in f.coll.objects if o not in before]


# {
#   "責務": {"remove_unused": "ズボンの型の帯や金具を外す"},
#   "処理": ["今作った部品のうち、飾りの名前を含むものを消す"],
#   "引数": {"made": "今作った部品の一覧"},
#   "戻り値": []
# }
def remove_unused(made):
    for o in made:
        if any(word in o.name for word in UNUSED):
            bpy.data.objects.remove(o)


# {
#   "責務": {"build": "ドロワーズを作る (服の型の入口)"},
#   "処理": ["形を作る", "要らない飾りを外す"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)"},
#   "戻り値": []
# }
def build(f):
    remove_unused(build_shape(f))
