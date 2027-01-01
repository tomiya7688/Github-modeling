# 朝顔柄の浴衣。打ち合わせの衿、おはしょり、たもと袖、ふんわり兵児帯、下駄。
#
# 【このファイルの地図】朝顔柄の浴衣を作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. robe   … 身頃、足首丈の裾、おはしょり
#     2. eri    … 打ち合わせの衿 (片側ずつは eri_side)
#     3. tamoto … 左右のたもと
#     4. obi    … 兵児帯と後ろの蝶結び
#     5. 袖口、足袋、下駄
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "朝顔の浴衣"
ORDER = 207
BASE, BLOOM, LEAF = (232, 240, 250), (112, 118, 214), (110, 170, 140)
OBI, OBI2, EDGE = (236, 108, 140), (250, 206, 110), (250, 250, 252)


# ===== 身頃と裾 =====

# {
#   "責務": {"robe": "身頃と足首丈の裾を作る"},
#   "処理": ["身頃を作る", "裾を作る", "おはしょりの折り返しを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def robe(f):
    # 身頃と、花柄の長いタイトな裾
    top = T.top(f, BASE, hem_z=1.03, sleeve=0.68, ease=0.012, collar="none", neck=0.040, drape=0.6,
                sleeve_loose=0.030, placket=False, motif=BLOOM)
    T.skirt(f, BASE, length=0.91, waist_z=1.06, ease=0.014, flare=0.014, motif=BLOOM, motif_shape="flower",
            motif_rows=(10, 0.10, 0.95), style="tight")
    # 腰の少し下を一周測り、上下にずらした 2 本の輪を作る
    pts, _ = C.ring_on(f, C.pick(f, "body", "skirt"), f.z(0.960), 0.006)
    low = [Vector((p.x, p.y, p.z - 0.030)) for p in pts]
    mid = [Vector((p.x * 1.02, f.cy + (p.y - f.cy) * 1.02, p.z + 0.030)) for p in pts]
    # 2 本の輪の間に布を張っておはしょりの折り返しにする
    f.grid("ohashori", [low, mid], f.cloth(BASE, (("grad", 0.4, 0.0, T.shade_of(BASE), 0.4),
                                                  ("motif", "flower", 16, 2, 0.0, 1.0, BLOOM, 0.75)),
                                          size=(1024, 128)), C.skirt_w(f), 0.0009, part="hem", hang=True)
    # 折り返しの下端を濃い色で縁取る
    f.tube("ohashori_edge", low, 0.0024, f.mat(T.shade_of(BASE, 0.7)), C.skirt_w(f), closed=True, part="hem",
           hang=True)
    return top


# ===== 衿 =====

# {
#   "責務": {"eri_side": "片側の衿を幅のある帯として身頃に重ねる"},
#   "処理": ["首の後ろから胸の前へ斜めに通す", "指定の割合で止める", "内側に白い半衿をのぞかせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "身頃に沿わせる関数", "s": "右なら 1、左なら -1", "end": "斜めの線をどこまで引くか (0〜1)", "gap": "浮かせる距離"},
#   "戻り値": []
# }
def eri_side(f, lay, s, end, gap):
    # 首もとから胸へ斜めに下りる道すじ。end でどこまで引くかを決める
    top_z, bottom_z = f.z(1.385), f.z(1.165)
    path = [Vector((s * (0.042 - 0.092 * t), 0.3, top_z - (top_z - bottom_z) * t))
            for t in (end * i / 20 for i in range(21))]
    # 先頭に首の後ろ寄りの 1 点を足す
    path = [Vector((s * 0.036, f.neck_y - 0.02, f.z(1.405)))] + path
    # 色の衿 (eri) と、内側の白い半衿 (haneri) の 2 本を作る
    for name, offs, rgb, lift in (("eri", (-0.002, 0.010, 0.022), BLOOM, 0.003),
                                  ("haneri", (-0.011, -0.006, -0.001), EDGE, 0.0)):
        rows = [[lay(p + Vector((s * dx, 0, 0)), gap + lift) for dx in offs] for p in path]
        f.grid(name, rows, f.cloth(rgb, (("vline", 0.82, 0.02, EDGE, False),), size=(128, 512)), "torso", 0.0009,
               loop=False, part="collar")


# {
#   "責務": {"eri": "打ち合わせの衿を左右の上下を付けて重ねる"},
#   "処理": ["下になる衿を交わる所まで引く", "上になる衿を帯まで引く", "首の後ろをつなぐ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def eri(f, top):
    # 身頃の上に沿わせる関数
    lay = T.layer(f, [top])
    # 下になる側は途中 (0.50) まで、上になる側は最後まで。gap の大きい方が上に重なる
    eri_side(f, lay, -1, 0.50, 0.0055)
    eri_side(f, lay, 1, 1.0, 0.0100)
    # 首の後ろを弧でつなぐ
    back = [Vector((0.040 * math.sin(a), f.neck_y + 0.046 * math.cos(a) - 0.004, f.z(1.405)))
            for a in (math.pi * (0.55 + 0.9 * i / 12) for i in range(13))]
    f.tube("eri_back", back, 0.008, f.mat(BLOOM), "torso", part="collar")


# ===== たもと =====

# {
#   "責務": {"tamoto": "片側の振れるたもとを作る"},
#   "処理": ["腕の下へ手先寄りに丸みのある袋を垂らす (腕を下げると真下に下がる)", "前後の二枚で厚みを出す", "縁取りする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "右なら 1、左なら -1"},
#   "戻り値": []
# }
def tamoto(f, s):
    side = "R" if s > 0 else "L"
    # 折りじわ、花柄、裾の線を持つ布
    cloth = f.cloth(BASE, (("fold", 0.3, 0.1, 1.0, 0.04, 0.02, 0.8), ("fold", 0.7, 0.1, 1.0, 0.04, -0.02, 0.8),
                           ("motif", "flower", 4, 4, 0.2, 0.95, BLOOM, 0.85), ("hline", 0.96, 0.02, BLOOM, 0)))
    # 袋の 2 枚 (dy が正と負) を順に作る
    for dy in (0.018, -0.022):
        rows = []
        # 上から下へ 9 段、腕に沿った向きに 17 点
        for j in range(9):
            t = j / 8
            row = []
            for i in range(17):
                u = i / 16
                # x は腕の位置、drop はたもとの深さ (端は浅く丸くなる)、puff は 2 枚の間のふくらみ
                x = f.x(0.29) + (f.x(0.47) - f.x(0.29)) * u
                drop = 0.085 * min(1.0, 3 * u * (1 - u) + 0.6)
                puff = dy * (0.6 + math.sin(math.pi * min(t, 0.9)) * 0.6) * (1 - 0.6 * t ** 4)
                row.append(Vector((s * (x + 0.6 * drop * t), f.arm_y + 0.004 + puff, f.z(1.378) - 0.030 - drop * t)))
            rows.append(row)
        # 布を張り、下端を縁取る
        f.grid("tamoto_" + side, rows, cloth, "arm", 0.0008, loop=False, part="sleeve_" + side)
        f.tube("tamoto_edge_" + side, rows[-1], 0.0030, f.mat(BLOOM), "arm", part="sleeve_" + side)


# ===== 帯 =====

# {
#   "責務": {"obi": "二色の兵児帯と帯締めと後ろの大きな蝶結びを作る"},
#   "処理": ["太い帯を巻く", "細い帯を重ねる", "後ろに二重の蝶結び、前に小さい飾りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def obi(f):
    # 太い帯と、その上の細い帯
    C.band(f, "obi", C.pick(f, "body", "skirt"), 1.015, 1.170, OBI, edge=EDGE, gap=0.012)
    wide = C.pick(f, "sash")[0]
    C.band(f, "obi_over", [wide], 1.080, 1.118, OBI2, edge=EDGE, gap=0.004)
    # 背中に大小 2 つの蝶結び
    C.bow_on(f, wide, "obi_bow", 0.0, 1.135, 0.175, OBI, front=False, gap=0.030, tail=1.5)
    C.bow_on(f, wide, "obi_bow2", 0.0, 1.100, 0.120, OBI2, front=False, gap=0.052, tail=1.2)
    # 後ろから 3 番目の sash 部品を取り出し、前に小さい結び飾りを付ける
    over = C.pick(f, "sash")[-3]
    C.bow_on(f, over, "obi_knot", -0.055, 1.099, 0.036, EDGE, gap=0.012, tail=1.6, knot=OBI)


# ===== 組み立て =====

# {
#   "責務": {"build": "浴衣を組み立てる"},
#   "処理": ["身頃と裾", "衿とたもと", "帯", "足袋と下駄"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、衿、左右のたもと
    top = robe(f)
    eri(f, top)
    for s in (1, -1):
        tamoto(f, s)
    # 帯と袖口
    obi(f)
    C.sleeve_band(f, None, BLOOM)
    # 足袋と下駄
    T.socks(f, (252, 252, 252), top_z=0.19)
    T.geta(f, thong=OBI)
