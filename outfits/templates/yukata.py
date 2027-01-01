# ===== このファイルの地図 =====
# 作る物: 浴衣 (身頃、打ち合わせの襟、たもと袖、足首までの裾)、帯と後ろの結び、足袋代わりの靴下、下駄
# 呼ばれる順:
#   build
#     (身頃と裾) → _eri → _tamoto (左右) → _obi → (帯の結び、靴下、下駄)
# 関数の役割:
#   _eri    … 前で重ねる襟と、首の後ろの襟
#   _tamoto … 片側のたもと袖
#   _obi    … 帯と帯締め
#   build   … 全体を順に組み立てる

# 衣装の型: 浴衣と帯と下駄。outfits.py が読み込んで build(f) を呼ぶ。
"""浴衣: 打ち合わせの身頃、たもと袖、足首までの裾、帯と後ろの結び、下駄。"""
import math
import outfit_templates as T
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NAME = "浴衣と帯"
BASE, FLOWER, OBI, EDGE = (62, 76, 132), (244, 206, 222), (232, 116, 140), (250, 246, 236)


# ===== 部品: 襟 =====
# {
#   "責務": {"_eri": "打ち合わせと後ろの襟を作る"},
#   "処理": ["左右の襟を服の外へ載せる", "首の後ろの管を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト"},
#   "戻り値": []
# }
def _eri(f, top):
    # lay は、上着の表面の少し上へ点を載せる関数
    lay = T.layer(f, [top])
    # 左右の襟。浮き (gap) を変えて、片方が上に重なるようにする
    for s, gap in ((-1, 0.0045), (1, 0.0075)):          # 打ち合わせ (着る人の左が上)
        # 首の横の高い所から、反対側の下へ斜めに下りる線
        path = [Vector((s * (0.040 - 0.095 * t), 0.3, f.z(1.385) - (f.z(1.385) - f.z(1.16)) * t)) for t in
                (i / 16 for i in range(17))]
        # 線の先頭に、首の後ろ側の点を足してつなげる
        path = [Vector((s * 0.035, f.neck_y - 0.02, f.z(1.40)))] + path
        # 幅方向に 3 点ずつ服へ載せて、帯にする
        rows = [[lay(p + Vector((s * dx, 0, 0)), gap) for dx in (-0.011, 0.0, 0.012)] for p in path]
        f.grid("eri", rows, f.cloth(EDGE, (("vline", 0.5, 0.004, (206, 196, 210), False),), size=(128, 512)),
               "torso",
               0.0007, loop=False, part="collar")
    # 首の後ろを回る丸い管
    f.tube("eri_back", [Vector((0.038 * math.sin(a), f.neck_y + 0.045 * math.cos(a) - 0.004, f.z(1.402))) for a in
                        (math.pi * (0.55 + 0.9 * i / 12) for i in range(13))], 0.007, f.mat(EDGE), "torso",
                        part="collar")


# ===== 部品: たもと袖 =====
# {
#   "責務": {"_tamoto": "片側のたもと袖を作る"},
#   "処理": ["下へ垂れる面を作る", "縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)"},
#   "戻り値": []
# }
def _tamoto(f, s):
    # z0 は袖の上の線の高さ
    side = "R" if s > 0 else "L"
    z0 = f.z(1.378) - 0.035
    # 上から下へ 10 段、腕に沿って 17 点
    rows = []
    for j in range(10):
        t = j / 9
        row = []
        for i in range(17):
            u = i / 16
            # x は腕に沿う位置。drop は垂れる長さで、中ほどが長く両端が短い
            x = f.x(0.27) + (f.x(0.47) - f.x(0.27)) * u
            drop = 0.155 * min(1.0, 4 * u * (1 - u) + 0.55)
            row.append(Vector((s * x, f.arm_y + 0.006 + 0.010 * u + 0.006 * math.sin(u * 9) * t, z0 - drop * t)))
        rows.append(row)
    # 花の地模様と折り影のある布を張る
    f.grid("tamoto_" + side, rows, f.cloth(BASE, (("fold", 0.25, 0.1, 1.0, 0.04, 0.02, 0.8),
                                                  ("fold", 0.7, 0.1, 1.0, 0.04, -0.02, 0.8),
                                                  ("motif", "flower", 5, 5, 0.3, 0.95, FLOWER, 0.8))),
           "arm", 0.0008, loop=False, part="sleeve_" + side)
    # 下の端に濃い色の縁
    f.tube("tamoto_edge_" + side, rows[-1], 0.0025, f.mat(T.shade_of(BASE, 0.6)), "arm", part="sleeve_" + side)


# ===== 部品: 帯と帯締め =====
# {
#   "責務": {"_obi": "帯と帯締めを作る"},
#   "処理": ["身頃の外に帯の輪を作る", "帯締めを巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト"},
#   "戻り値": {"obi": "帯のオブジェクト"}
# }
def _obi(f, top):
    # 上着の当たり判定を作る
    tree = BVHTree.FromPolygons([v.co for v in top.data.vertices], [list(p.vertices) for p in top.data.polygons])
    rows = []                                           # 帯
    # (高さ, 浮き) の 5 段で、帯の輪を作る
    for z, g in ((1.035, 0.016), (1.042, 0.022), (1.12, 0.019), (1.175, 0.017), (1.182, 0.010)):
        zz = f.z(z)
        sec = f.section([f.torso], zz, f.cy)
        ring = []
        for i in range(T.N):
            a = 2 * math.pi * i / T.N
            # 胴の断面と、上着の表面 (8mm 内側) の遠い方を基準にして、上着が帯から突き抜けないようにする
            hit = f._ray(tree, Vector((0, f.cy, zz)), Vector((math.sin(a), math.cos(a), 0)), 0.3) or 0.0
            ring.append(f.around(zz, f.cy, a, max(sec[i], hit - 0.008) + g))
        rows.append(ring)
    # 帯の布: 上下の線とひし形の地模様
    obi = f.grid("obi", rows, f.cloth(OBI, (("hline", 0.14, 0.02, EDGE, 0), ("hline", 0.86, 0.02, EDGE, 0),
                                            ("motif", "diamond", 30, 5, 0.2, 0.8, T.light_of(OBI), 0.6)),
                                      size=(1024, 256)), "torso", 0.0009, part="sash")
    # 中ほどの輪を少し外へ広げて、帯締めにする
    f.tube("obijime", [Vector((p.x * 1.02, f.cy + (p.y - f.cy) * 1.02, f.z(1.108))) for p in rows[2]], 0.0045,
           f.mat((236, 206, 120)), "torso", closed=True, part="strap")
    return obi


# ===== 組み立て =====
# {
#   "責務": {"build": "浴衣と帯と下駄を作る"},
#   "処理": ["身頃と裾を作る", "襟・たもと・帯を作る", "靴下と下駄を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # --- 身頃と裾 ---
    # 裾は style="tight" の長いスカートで作り、花の模様を入れる
    top = T.top(f, BASE, hem_z=1.03, sleeve=0.80, ease=0.012, collar="none", neck=0.040, drape=0.6,
                sleeve_loose=0.008,
                placket=False, motif=FLOWER)
    T.skirt(f, BASE, length=0.91, waist_z=1.06, ease=0.014, flare=0.012, motif=FLOWER, motif_shape="flower",
            motif_rows=(14, 0.15, 0.98), style="tight")
    # --- 襟、たもと、帯 ---
    _eri(f, top)
    for s in (1, -1):                                   # たもと
        _tamoto(f, s)
    obi = _obi(f, top)
    # --- 背中の帯の結び ---
    # 帯の後ろ側 (front=False) に点を取って、大きなリボンを付ける
    p = f.surface(obi, 0.0, f.z(1.12), front=False, gap=0.022)
    if p:
        T.bow(f, "obi_bow", p, 0.135, OBI, normal=(0, -1, 0), tail=1.1, part="sash")
    # --- 靴下と下駄 ---
    T.socks(f, (250, 250, 250), top_z=0.19)
    T.geta(f)
