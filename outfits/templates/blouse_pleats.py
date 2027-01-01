# ===== このファイルの地図 =====
# 作る物: 丸襟ブラウス、チェックのプリーツスカート、胸のリボンとボタン、靴下、靴、ベレー帽
# 呼ばれ方: outfits.py がこのファイルを読み込んで build(f) を呼ぶ
# 関数: build(f) の 1 つだけ。服 → 胸の飾り → 足元と帽子の順

# 衣装の型: ブラウスとチェックのプリーツスカート。outfits.py が読み込んで build(f) を呼ぶ。
"""丸襟ブラウスとチェックのプリーツスカート、ベレー帽。"""
import outfit_templates as T
from mathutils import Vector

NAME = "ブラウスとチェックのプリーツスカート"


# ===== 衣装を組み立てる =====
# {
#   "責務": {"build": "ブラウスとチェックのプリーツスカートを作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # --- 服: ブラウスとスカート ---
    top = T.top(f, (250, 249, 253), hem_z=1.02, sleeve=1.0, ease=0.013, collar="peter", drape=0.6,
                sleeve_loose=0.018,
                cuff_color=(236, 232, 246), puff=0.014)
    T.skirt(f, (68, 76, 116), length=0.49, flare=0.10, pleats=18, band_color=(54, 60, 96), plaid=(150, 70, 96))
    # --- 胸の飾り ---
    # 服の表面の点が取れたら、首元にリボンを付ける
    p = f.surface(top, 0.0, f.z(1.345), gap=0.012)
    if p:
        T.bow(f, "neck_bow", p, 0.040, (168, 62, 90), tail=1.8, knot=(232, 200, 120))
    # その下にボタンを 4 個、36mm 間隔で並べる
    for i in range(4):
        q = f.surface(top, 0.0, f.z(1.28) - 0.036 * i, gap=0.007)
        if q:
            f.button("button", q, Vector((0, 1, 0)), 0.0055, f.mat((150, 160, 196), gloss=0.7))
    # --- 靴下、靴、ベレー帽 ---
    T.socks(f, (44, 46, 68), top_z=0.50, band=(70, 74, 104))
    T.shoes(f, color=(96, 60, 52), sole_color=(62, 40, 40), style="loafer", accent=(74, 44, 40), sole_h=0.022)
    T.hat(f, "beret", color=(68, 76, 116), band=(168, 62, 90))
