# 衣装の型: セーラー服とかばん。outfits.py が読み込んで build(f) を呼ぶ。
"""セーラー服 (長袖・ひざ丈プリーツ) と肩かけかばん。"""
import outfit_templates as T
from mathutils import Vector

NAME = "セーラー服"
NAVY, WHITE, RED = (44, 56, 100), (250, 250, 253), (204, 60, 82)


# {
#   "責務": {"build": "セーラー服とかばんを作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    top = T.top(f, WHITE, hem_z=1.0, sleeve=1.0, ease=0.014, collar="none", neck=0.040, drape=0.35, sleeve_loose=0.012,
                cuff_color=NAVY, placket=False)
    T.skirt(f, NAVY, length=0.50, flare=0.095, pleats=22, band_color=NAVY)
    T.sailor_collar(f, top, color=NAVY)
    p = T.layer(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar")])(Vector((0, 0.3, f.z(1.235))), 0.014)
    T.bow(f, "scarf", p, 0.060, RED, tail=1.5)
    T.socks(f, (40, 44, 66), top_z=0.50, band=(62, 70, 100))
    T.shoes(f, color=(92, 56, 50), sole_color=(58, 38, 38), style="loafer", accent=(70, 42, 40), sole_h=0.022)
    T.bag(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar", "sash")], color=(98, 66, 60))
