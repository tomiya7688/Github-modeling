# ミント色のセーラーワンピース。白い大襟、二本線の裾、紺のリボン、金ボタン。
#
# 【このファイルの地図】ミント色のセーラーワンピースを作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. bodice       … 身頃とセーラー襟
#     2. sailor_skirt … 二本線のプリーツ
#     3. 袖口の帯
#     4. trimmings    … 腰帯、スカーフ、金ボタン
#     5. 靴下と靴
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "ミントのセーラーワンピース"
ORDER = 202
MINT, WHITE, NAVY, DEEP = (158, 216, 208), (250, 252, 252), (48, 66, 108), (96, 170, 166)


# ===== 身頃 =====

# {
#   "責務": {"bodice": "半袖の身頃とセーラー襟を作る"},
#   "処理": ["身頃を作る", "白い大襟を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    # 大襟を後から重ねるので、身頃の襟は無し
    top = T.top(f, MINT, hem_z=1.03, sleeve=0.32, ease=0.010, collar="none", neck=0.038, drape=0.8, puff=0.014,
                placket=False)
    # 白い大襟に紺の線
    C.sailor_collar(f, top, WHITE, NAVY)
    return top


# ===== スカート =====

# {
#   "責務": {"sailor_skirt": "裾に二本線の入ったプリーツスカートを作る"},
#   "処理": ["ひだスカートを作る", "裾に白い帯を二本重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def sailor_skirt(f):
    # ひだ 18 本のプリーツスカート
    T.skirt(f, MINT, length=0.45, waist_z=1.055, flare=0.105, pleats=18)
    # 裾の 2 か所を測り、太い線と細い線を 1 本ずつ回す
    for z, wide in ((0.665, 0.0085), (0.692, 0.004)):
        pts, _ = C.ring_on(f, C.pick(f, "skirt", "hem"), f.z(z), 0.003, n=180)
        f.tube("stripe", pts, wide, f.mat(WHITE), C.skirt_w(f), closed=True, part="hemline", hang=True, line=0.0003)


# ===== 飾り =====

# {
#   "責務": {"trimmings": "腰帯、スカーフ、ボタンを飾る"},
#   "処理": ["紺の腰帯を巻く", "襟の合わせ目にスカーフを結ぶ", "前に金ボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def trimmings(f, top):
    # 紺の腰帯と胸元のスカーフ
    C.band(f, "belt", C.pick(f, "body", "skirt"), 1.030, 1.075, NAVY, edge=WHITE, gap=0.008)
    C.bow_on(f, top, "scarf", 0.0, 1.228, 0.072, NAVY, gap=0.024, tail=1.8, knot=(240, 210, 130))
    # 今作った帯を取り出し、帯と身頃の左右に金ボタンを並べる
    belt = C.pick(f, "sash")[0]
    for x in (-0.028, 0.028):
        C.buttons(f, belt, x, (1.052,), 0.008, (240, 210, 130))
        C.buttons(f, top, x, (1.135, 1.100), 0.0068, (240, 210, 130))


# ===== 組み立て =====

# {
#   "責務": {"build": "セーラーワンピースを組み立てる"},
#   "処理": ["身頃", "スカート", "袖口", "飾り", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、スカート、袖口、飾り
    top = bodice(f)
    sailor_skirt(f)
    C.sleeve_band(f, None, WHITE)
    trimmings(f, top)
    # 靴下と靴
    T.socks(f, WHITE, top_z=0.50, band=MINT)
    T.shoes(f, color=(60, 76, 116), sole_color=(36, 46, 72), style="strap", accent=DEEP)
