# 下着の型: 飾りのないショーツ・ドロワーズ・ブラ。inner_wear.py が読み込んで build(f) を呼ぶ。
# 寸法と色は、隣の basic.json で変える。
import json
import os

import inner_parts as P

NAME = "無地の下着 (ショーツ・ドロワーズ・ブラ)"
with open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", encoding="utf-8") as _f:
    CFG = json.load(_f)


# {
#   "責務": {"build_layers": "下着の本体3枚を作る"},
#   "処理": ["ショーツ・ドロワーズ・ブラを順に作って衣装に入れる"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)", "m": "材質の辞書"},
#   "戻り値": []
# }
def build_layers(f, m):
    # 本体の3枚は体の複製なので、骨のウェイトをそのまま持つ (骨の付け直しはしない)
    layers = [P.make_panties(CFG, f.body, m), P.make_drawers(CFG, f.body, m), P.make_bra(CFG, f.body, m)]
    for ob in layers:
        f.adopt(ob)


# {
#   "責務": {"build_straps": "ブラの肩ひもを作る"},
#   "処理": ["左右の肩ひもを作る", "衣装に入れて胸の骨に追従させる"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)", "m": "材質の辞書"},
#   "戻り値": []
# }
def build_straps(f, m):
    for ob in P.make_bra_straps(CFG, f.V, f.body, m):
        f.adopt(ob)
        f.bind(ob, lambda p: {"J_Bip_C_UpperChest": 1.0})


# {
#   "責務": {"build": "下着一式を作る (服の型と同じ入口)"},
#   "処理": ["材質を用意する", "本体を作る", "肩ひもを作る"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)"},
#   "戻り値": []
# }
def build(f):
    m = P.underwear_materials(CFG, f.V)
    build_layers(f, m)
    #飾りのない下着。プリセットは後に追加予定
    build_straps(f, m)
