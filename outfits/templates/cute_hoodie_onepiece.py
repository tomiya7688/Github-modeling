# ラベンダーのパーカーワンピース。フード、ふくらむ大ポケット、ぽんぽん付きのひも、しま靴下。
#
# 【このファイルの地図】ラベンダーのパーカーワンピースを作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. hoodie       … フード付きの身頃と裾
#     2. front_pocket … お腹の大ポケット
#     3. drawstrings  … 胸のひもとぽんぽん
#     4. しま靴下とスニーカー
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "ラベンダーのパーカーワンピ"
ORDER = 204
LAV, DEEP, CREAM, PINK = (188, 170, 232), (132, 110, 184), (255, 248, 236), (246, 156, 188)


# ===== 身頃と裾 =====

# {
#   "責務": {"hoodie": "大きめのパーカー身頃とワンピースの裾を作る"},
#   "処理": ["同じ色のスカートを作る", "裾リブとフード付きの身頃を上からかぶせる", "スカートの裾にリブを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def hoodie(f):
    # 下半分はタイトスカートで作る
    T.skirt(f, LAV, length=0.36, waist_z=1.05, ease=0.006, flare=0.050, style="tight")
    # その上にフード付きの身頃を重ねる
    top = T.top(f, LAV, hem_z=0.93, sleeve=1.0, ease=0.026, collar="hood", neck=0.046, drape=0.15,
                sleeve_loose=0.022, cuff_color=DEEP, hem_band=DEEP, placket=False)
    # 裾を一周測って、濃い色の太いリブを付ける
    pts, _ = C.ring_on(f, C.pick(f, "hem", "skirt"), f.z(0.715), 0.003)
    f.tube("hem_rib", pts, 0.011, f.mat(DEEP), C.skirt_w(f), closed=True, part="hem", hang=True)
    return top


# ===== お腹のポケット =====

# {
#   "責務": {"front_pocket": "お腹の大ポケットを付ける"},
#   "処理": ["身頃の表面に沿う台形を膨らませる", "縁とはき口を縫い取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def front_pocket(f):
    # ポケットを沿わせる身頃を選ぶ
    sk = next(o for o in C.pick(f, "body") if o.name.endswith("_body"))
    w = "torso"
    rows = []
    # 上から下へ 9 段。下ほど横幅を広げて台形にする
    for j in range(9):
        t = j / 8
        half = 0.048 + 0.040 * min(t * 1.6, 1.0)
        row = []
        # 横 13 点。中央ほど、高さの中ほどほど浮かせて膨らみを出す
        for i in range(13):
            u = i / 6 - 1
            gap = 0.005 + 0.010 * (1 - u * u) * math.sin(math.pi * t)
            row.append(f.surface(sk, half * u, f.z(1.140) - 0.090 * t, gap=gap))
        rows.append(row)
    # 格子に布を張る
    f.grid("kangaroo", rows, f.cloth((200, 184, 240), (("grad", 0.0, 1.0, T.shade_of(LAV), 0.5),), size=(256, 256)),
           w, 0.0009, loop=False, part="body")
    # 外周を順につないで縁取りする (上の辺、右、下、左)
    ring = rows[0] + [r[-1] for r in rows[1:]] + rows[-1][::-1][1:] + [r[0] for r in rows[::-1][1:]]
    f.tube("kangaroo_edge", ring, 0.0030, f.mat(DEEP), w, part="body")
    # ポケットの中ほどにピンクのリボン
    heart = f.surface(sk, 0.0, f.z(1.100), gap=0.021)
    T.bow(f, "pocket_bow", heart, 0.040, PINK, tail=0.8, weights=w)


# ===== 胸のひも =====

# {
#   "責務": {"drawstrings": "胸に垂れるひもとぽんぽんを作る"},
#   "処理": ["左右のひもを身頃に沿わせる", "先に玉を付ける", "結び目にリボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def drawstrings(f, top):
    # 身頃の上に沿わせる関数
    lay = T.layer(f, [top])
    # 左右で長さを変えて (1.180 と 1.205) ひもを垂らす
    for s, low in ((-1, 1.180), (1, 1.205)):
        pts = [lay(Vector((s * (0.026 + 0.010 * t), 0.3, f.z(1.345) + (f.z(low) - f.z(1.345)) * t)), 0.012)
               for t in (i / 10 for i in range(11))]
        # ひもを作り、先にぽんぽんを付ける
        f.tube("cord", pts, 0.0036, f.mat(CREAM), "torso", part="other")
        C.pom(f, "cordpom", pts[-1] + Vector((0, 0.006, -0.012)), 0.017, CREAM)


# ===== 組み立て =====

# {
#   "責務": {"build": "パーカーワンピースを組み立てる"},
#   "処理": ["身頃と裾", "ポケットとひも", "しま靴下とスニーカー"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、ポケット、ひも
    top = hoodie(f)
    front_pocket(f)
    drawstrings(f, top)
    # しま靴下とスニーカー
    T.socks(f, CREAM, top_z=0.60, band=DEEP,
            parts={"socks": {"color": CREAM, "pattern": "stripe", "color2": LAV, "scale": 5, "angle": 90}})
    T.shoes(f, color=(250, 246, 252), sole_color=(214, 196, 240), style="sneaker", accent=PINK, sole_h=0.030)
