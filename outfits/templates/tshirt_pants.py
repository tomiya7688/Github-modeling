# ===== このファイルの地図 =====
# 作る物: T シャツ、ひざ丈のハーフパンツ、胸の丸いプリント、靴下、スニーカー、麦わら帽子
# 呼ばれ方: outfits.py がこのファイルを読み込んで build(f) を呼ぶ
# 関数: build(f) の 1 つだけ。服 → 胸の飾り → 足元と帽子の順

# 衣装の型: T シャツとハーフパンツと帽子。outfits.py が読み込んで build(f) を呼ぶ。
"""Tシャツとひざ丈のハーフパンツ、麦わら帽子。"""
import outfit_templates as T
from mathutils import Vector

NAME = "Tシャツとハーフパンツ"


# ===== 衣装を組み立てる =====
# {
#   "責務": {"build": "T シャツとハーフパンツと帽子を作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # --- T シャツとハーフパンツ ---
    # sleeve は袖丈 (0 = なし、1 = 手首)
    top = T.top(f, (250, 249, 244), hem_z=0.97, sleeve=0.40, ease=0.016, collar="none", neck=0.043, drape=0.2,
                sleeve_loose=0.012, placket=False, hem_band=(96, 148, 196), stitch=(150, 170, 200))
    T.pants(f, (86, 112, 150), ankle_z=0.60, loose=0.016, cuff_color=(110, 138, 176))
    # --- 胸のプリント ---
    # 服の表面の点が取れたら、平たい丸 (ボタンと同じ作り) を置く
    p = f.surface(top, 0.0, f.z(1.235), gap=0.006)
    if p:
        f.button("print", p, Vector((0, 1, 0.1)), 0.030, f.mat((246, 186, 80)))
    # --- 靴下、靴、帽子 ---
    T.socks(f, (250, 250, 252), top_z=0.20, band=(96, 148, 196))
    T.shoes(f, color=(244, 244, 248), sole_color=(96, 148, 196), style="sneaker", accent=(70, 100, 150),
            sole_h=0.026, gloss=0.2)
    T.hat(f, "straw", color=(230, 202, 140), band=(86, 112, 150))
