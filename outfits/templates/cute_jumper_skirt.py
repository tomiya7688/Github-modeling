# 空色のジャンパースカートと白いパフ袖ブラウス。胸当て、肩ひも、大ポケット、裾の白フリル。
#
# 【このファイルの地図】空色のジャンパースカートを作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. blouse … 中の白ブラウス
#     2. スカート (build の中で直接作る)
#     3. bib    … 胸当て
#     4. straps … 肩ひも
#     5. 腰帯、ポケット、ボタン、リボン、靴下、靴
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "空色ジャンパースカート"
ORDER = 206
SKY, NAVY, WHITE, YELLOW = (132, 172, 228), (70, 96, 160), (254, 252, 250), (250, 214, 110)


# ===== ブラウス =====

# {
#   "責務": {"blouse": "中に着るパフ袖の白ブラウスを作る"},
#   "処理": ["丸襟の長袖ブラウスを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "ブラウスの身頃"}
# }
def blouse(f):
    # 丸襟、パフ袖、空色のカフス
    return T.top(f, WHITE, hem_z=1.03, sleeve=1.0, ease=0.007, collar="peter", neck=0.038, frill=True,
                 frill_color=WHITE, puff=0.020, drape=0.85, sleeve_loose=0.010, cuff_color=SKY, placket=False)


# ===== 胸当て =====

# {
#   "責務": {"bib": "ブラウスの上に重ねる胸当てを一周させる"},
#   "処理": ["高さごとに表面を測って筒にする", "上端を前後で高く脇で低くする", "上端を縁取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "ブラウスの身頃"},
#   "戻り値": {"ob": "胸当て"}
# }
def bib(f, top):
    # 身頃とスカートの表面を 11 の高さで一周ずつ測る
    under = C.pick(f, "body", "skirt")
    levels = [C.ring_on(f, under, f.z(1.04 + 0.21 * j / 10), 0.008)[0] for j in range(11)]
    n = len(levels[0])
    rows = []
    # 段ごとに点を組み直す。前後は上まで上げ、脇は低くする
    for j in range(11):
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            # high が脇ほど小さくなる割合。脇では測った輪の低い段を使う
            high = 1.0 if abs(math.sin(a)) < 0.45 else max(0.35, 1.0 - (abs(math.sin(a)) - 0.45) * 2.2)
            # 段の間は直線でつなぐ
            k = j * high
            lo = int(k)
            row.append(levels[lo][i].lerp(levels[min(lo + 1, 10)][i], k - lo))
        rows.append(row)
    # 布を張る。濃淡、白い横線、紺の縦線 2 本
    ob = f.grid("bib", rows, f.cloth(SKY, (("grad", 0.45, 0.0, T.shade_of(SKY), 0.45), ("hline", 0.9, 0.012, WHITE, 90),
                                           ("vline", 0.3, 0.0016, NAVY, True), ("vline", 0.7, 0.0016, NAVY, True)),
                                     size=(1024, 512)), "torso", 0.0009, part="body")
    # 上端を白く縁取る
    f.tube("bib_edge", rows[-1], 0.0038, f.mat(WHITE), "torso", closed=True, part="body")
    return ob


# ===== 肩ひも =====

# {
#   "責務": {"straps": "肩ひもを掛けて前をボタンで留める"},
#   "処理": ["前から肩を越えて後ろへ帯を通す", "つけ根にボタンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bib_ob": "胸当て"},
#   "戻り値": []
# }
def straps(f, bib_ob):
    # 肩は上から、胸と背中は前後から布に沿わせる関数
    lay = C.drape(f, C.pick(f, "body"))
    for s in (1, -1):
        # 前の胸元 → 肩の上 → 背中 へ通る道すじ。左右は s で反転する
        way = [(0.058, 0.3, 1.240), (0.064, 0.3, 1.300), (0.072, 0.3, 1.355), (0.074, 0.02, 1.43),
               (0.072, -0.3, 1.355), (0.064, -0.3, 1.300), (0.058, -0.3, 1.240)]
        path = f.V.resample([Vector((s * x, y, f.z(z))) for x, y, z in way], 40)
        # 道すじに幅を持たせて帯にする。中央を少し高くする
        rows = [[lay(p + Vector((s * dx, 0, 0)), gap) for dx, gap in ((-0.011, 0.010), (0.0, 0.014), (0.011, 0.010))]
                for p in path]
        # 白い線 2 本の布を張る
        f.grid("strap", rows, f.cloth(SKY, (("vline", 0.18, 0.02, WHITE, False), ("vline", 0.82, 0.02, WHITE, False)),
                                      size=(128, 512)), "torso", 0.0009, loop=False, part="strap")
        # 胸当てとのつけ根にボタン
        C.buttons(f, bib_ob, s * 0.058, (1.232,), 0.0095, YELLOW, gap=0.012)


# ===== 組み立て =====

# {
#   "責務": {"build": "ジャンパースカートを組み立てる"},
#   "処理": ["ブラウス", "スカートと胸当てと肩ひも", "ポケットとリボン", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # ブラウスとスカート
    top = blouse(f)
    T.skirt(f, SKY, length=0.47, waist_z=1.055, ease=0.018, flare=0.11, petticoat=0.028, frill_color=WHITE)
    # 胸当てと肩ひも
    b = bib(f, top)
    straps(f, b)
    # つなぎ目を腰帯で覆う
    C.band(f, "waist", C.pick(f, "body", "skirt"), 1.030, 1.062, NAVY, edge=WHITE, gap=0.013)
    # スカートの左右に大ポケット
    sk = C.pick(f, "skirt")[0]
    for x in (-0.078, 0.078):
        C.pocket(f, sk, "pocket", x, 0.945, 0.070, 0.072, SKY, WHITE, weights=C.skirt_w(f))
    # 胸当てのボタンと襟元のリボン
    C.buttons(f, b, 0.0, (1.175, 1.130, 1.085), 0.008, YELLOW)
    C.bow_on(f, top, "collar_bow", 0.0, 1.325, 0.048, NAVY, gap=0.016, tail=1.7)
    # 靴下と靴
    T.socks(f, WHITE, top_z=0.30, band=SKY)
    T.shoes(f, color=(86, 60, 66), sole_color=(56, 38, 44), style="strap", accent=(120, 86, 90))
