# 衣装の型: 白ブラウスと黒スカート。outfits.py が読み込んで build(f) を呼ぶ。
"""白ブラウスと黒スカート、コルセットベルトと肩ひも。"""
import math
import outfit_templates as T
from mathutils import Vector
NAME = "白ブラウスと黒スカート"
ORDER = 1                                        # 一覧に並べる順


# {
#   "責務": {"_corset_belt": "ハイウエストのコルセットベルトを作る"},
#   "処理": ["胴の外に帯を作る", "縁と編み上げを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lilac": "薄紫の色", "pink": "ピンクの色や材質"},
#   "戻り値": {"bc": "帯の色"}
# }
def _corset_belt(f, lilac, pink):
    bc = (70, 56, 88)
    rows = []
    for z, g in ((1.046, 0.016), (1.052, 0.021), (1.090, 0.014), (1.135, 0.013), (1.142, 0.009)):
        zz = f.z(z)
        sec = f.section([f.torso], zz, f.cy)
        rows.append([f.around(zz, f.cy, 2 * math.pi * i / T.N, sec[i] + g + 0.004) for i in range(T.N)])
    cm = f.cloth(bc, (("vline", 0.07, 0.003, lilac, True), ("vline", 0.93, 0.003, lilac, True),
                      ("vline", 0.25, 0.002, lilac, False), ("vline", 0.75, 0.002, lilac, False),
                      ("hline", 0.08, 0.012, lilac, 120), ("hline", 0.92, 0.012, lilac, 120),
                      ("fold", 0.16, 1.0, 0.0, 0.02, 0.02, 0.8), ("fold", 0.84, 1.0, 0.0, 0.02, -0.02, 0.8)), size=(1024, 256))
    corset = f.grid("corset", rows, cm, "torso", 0.0008, part="sash")
    for row in (rows[0], rows[-1]):
        f.tube("corset_edge", row, 0.0024, f.mat(lilac), "torso", closed=True, part="sash")
    T.lacing(f, corset, f.z(1.064), f.z(1.130), 0.022, pink, rows=3)
    return bc


# {
#   "責務": {"_suspenders": "肩ひもとボタンを付ける"},
#   "処理": ["胸の面に沿う帯を作る", "根元にボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト", "bc": "帯の色", "lilac": "薄紫の色"},
#   "戻り値": []
# }
def _suspenders(f, top, bc, lilac):
    for s in (1, -1):
        path = [(s * (0.052 + 0.014 * t / 10), f.z(1.135) + (f.z(1.335) - f.z(1.135)) * t / 10) for t in range(11)]
        strap = [[f.surface(top, x + dx, z, gap=g) for dx, g in ((-0.009, 0.004), (0.0, 0.006), (0.009, 0.004))]
                 for x, z in path]
        strap = [r for r in strap if all(r)]
        f.grid("strap", strap, f.cloth(bc, (("vline", 0.15, 0.02, lilac, False), ("vline", 0.85, 0.02, lilac, False)),
                                       size=(128, 256)), "torso", 0.0007, loop=False, part="strap")
        f.button("strap_btn", strap[0][1] + Vector((0, 0.002, 0.008)), Vector((0, 1, 0)), 0.0065,
                 f.mat((232, 214, 150), gloss=0.9), part="strap")


# {
#   "責務": {"build": "白ブラウスと黒スカートを作る"},
#   "処理": ["ブラウスとスカートを作る", "ベルトと肩ひもを付ける", "靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    black, white, pink = (58, 50, 72), (250, 248, 253), (238, 132, 172)
    lilac = (214, 198, 240)
    top = T.top(f, white, hem_z=1.0, sleeve=1.0, ease=0.008, collar="peter", collar_color=(226, 214, 246), frill=True,
                sleeve_loose=0.012, cuff_color=(226, 214, 244), drape=0.7, puff=0.016, stitch=(196, 182, 228),
                motif=(222, 212, 244),
                decor=[{"type": "button", "at": "chest", "count": 4, "size": 0.0058, "spacing": 0.030, "color": pink}])
    T.skirt(f, black, length=0.50, flare=0.095, pleats=20, band_color=(44, 36, 58), hem_line=(196, 172, 232),
            petticoat=0.032, frill_color=(244, 238, 252))
    # ハイウエストのコルセットベルトと肩ひも
    bc = _corset_belt(f, lilac, pink)
    _suspenders(f, top, bc, lilac)
    p = f.surface(top, 0.0, f.z(1.348), gap=0.012)
    if p:
        T.bow(f, "neck_bow", p, 0.046, pink, tail=1.7, knot=(240, 112, 154))
    T.socks(f, white, top_z=0.34, band=lilac)
    T.sock_trim(f, lace=white, top_z=0.34)
    T.shoes(f, color=(112, 70, 76), sole_color=(70, 46, 54), style="loafer", accent=(84, 50, 62), sole_h=0.022)
