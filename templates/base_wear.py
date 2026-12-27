# ベースモデル用の普段着: 半袖Tシャツと、太もも中ほどの短パン
import outfit_templates as T

NAME = "体操着 (Tシャツと短パン)"


# {
#   "責務": { "build_tshirt": "半袖の無地Tシャツを作る" },
#   "処理": ["テンプレートの上着を半袖・丸首で作る"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_tshirt(f):
    T.top(f, color=(248, 248, 252), hem_z=0.99, sleeve=0.35, ease=0.007, collar="none", neck=0.030)


# {
#   "責務": { "build_shorts": "太もも中ほどの短パンを作る" },
#   "処理": ["テンプレートのズボンを短い裾で作る"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_shorts(f):
    T.pants(f, color=(92, 104, 140), ankle_z=0.66, waist_z=1.05, ease=0.018, loose=0.006, name="shorts")


# {
#   "責務": { "build": "Tシャツと短パンを順に作る" },
#   "処理": ["Tシャツを作る", "短パンを作る"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build(f):
    build_tshirt(f)
    build_shorts(f)
