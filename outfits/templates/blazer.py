# 衣装の型: ブレザー制服。outfits.py が読み込んで build(f) を呼ぶ。
"""ブレザー制服: 白シャツ + ネクタイ + 前を V に開けた上着 + チェックのプリーツスカート。"""
import outfit_templates as T

NAME = "ブレザー制服"
NAVY, GOLD = (50, 58, 92), (226, 194, 112)


# {
#   "責務": {"build": "ブレザー制服を作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    shirt = T.top(f, (250, 250, 253), hem_z=1.04, sleeve=0.0, ease=0.007, collar="shirt", drape=0.9, name="shirt",
                  placket=False)
    T.necktie(f, shirt, f.z(1.335), 0.19)
    before = set(f.coll.objects)
    T.top(f, NAVY, hem_z=0.95, sleeve=1.0, ease=0.019, collar="none", neck=0.048, drape=0.5, sleeve_loose=0.008,
          cuff_color=(62, 72, 110), placket=False, name="jacket", stitch=(120, 132, 176))
    jacket = T.jacket_open(f, before, 1.17, 0.062, lapel=(60, 70, 108), edge=GOLD)
    for s in (1, -1):                                  # 腰ポケットのふた
        rows = [[f.surface(jacket, s * (0.052 + 0.052 * i / 6), f.z(1.045) - d, gap=g) for i in range(7)]
                for d, g in ((0.0, 0.002), (0.010, 0.006), (0.026, 0.005))]
        if all(p for r in rows for p in r):
            f.grid("flap", rows, f.cloth((60, 70, 108), (("hline", 0.8, 0.02, GOLD, 0),), size=(256, 128)), "torso",
                   0.0007, loop=False, part="body")
    T.skirt(f, (92, 96, 120), length=0.49, flare=0.095, pleats=16, band_color=NAVY, plaid=(58, 64, 100))
    T.socks(f, (44, 46, 68), top_z=0.50, band=(70, 74, 104))
    T.shoes(f, color=(66, 46, 52), sole_color=(44, 30, 36), style="loafer", accent=(52, 34, 40), sole_h=0.022)
