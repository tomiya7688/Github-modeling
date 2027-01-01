# 赤いケープコート。白いもこもこ縁、トグルボタン、首元のぽんぽん。
#
# 【このファイルの地図】赤いケープコートを作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. coat        … 長袖の A ラインコートと腰の帯
#     2. toggles     … 前合わせの木の留め具
#     3. fur         … 裾の毛皮 (ケープの中でも使う)
#     4. cape        … 肩のケープ
#     5. 首元のリボンとぽんぽん、靴下、靴
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T
from mathutils.bvhtree import BVHTree

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "赤ずきん色のケープコート"
ORDER = 208
RED, DARK, FUR, WOOD = (192, 58, 76), (128, 36, 58), (254, 248, 240), (150, 104, 70)


# ===== コート本体 =====

# {
#   "責務": {"coat": "長袖の A ラインコートを作る"},
#   "処理": ["身頃を作る", "裾の広がるスカートをつなげる", "腰に帯を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def coat(f):
    # 上半身
    top = T.top(f, RED, hem_z=1.02, sleeve=1.0, ease=0.018, collar="stand", neck=0.042, drape=0.7,
                sleeve_loose=0.012, placket=False)
    # 下に広がる部分
    T.skirt(f, RED, length=0.45, waist_z=1.06, ease=0.024, flare=0.115)
    # 身頃とスカートのつなぎ目に帯を重ねる
    C.band(f, "belt", C.pick(f, "body", "skirt"), 1.025, 1.068, DARK, edge=DARK, gap=0.007, stitch=FUR)
    return top


# ===== 毛皮の縁 =====

# {
#   "責務": {"fur": "服の縁にもこもこの白い毛皮を一周させる"},
#   "処理": ["点列を細かくして波打たせ、太い管にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "一周または片道の点列", "r": "太さ", "weights": "ウェイトの取り方", "closed": "一周させるか", "hang": "腰から垂れる目印を付けるか"},
#   "戻り値": []
# }
def fur(f, name, pts, r, weights, closed=True, hang=False):
    # 点を増やして、波打たせられる細かさにする
    dense = f.V.resample(pts, max(120, len(pts) * 3), closed)
    # 各点を x, y, z に少しずつずらす (ずれ幅は太さの 28%)。これでもこもこに見える
    wav = [p + Vector((math.sin(i * 2.1), math.cos(i * 1.7), math.sin(i * 2.9))) * (r * 0.28)
           for i, p in enumerate(dense)]
    # 太い管にする
    f.tube(name, wav, r, f.mat(FUR), weights, closed=closed, seg=10, part="trim", hang=hang)


# ===== ケープ =====

# {
#   "責務": {"cape": "肩から二の腕を覆うケープを作る"},
#   "処理": ["首の輪から外へ広げ、下の服より上に載せてまっすぐ垂らす", "裾に毛皮を付ける", "裏の厚みの縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"rows": "首から裾への輪の列"}
# }
def cape(f):
    # 下の服に載せる関数と、身頃の当たり判定を用意する
    lay = T.layer(f, C.pick(f, "body", "sleeve_R", "sleeve_L", "collar"))
    body = next(o for o in C.pick(f, "body") if o.name.endswith("_body"))
    tree = BVHTree.FromPolygons([v.co for v in body.data.vertices], [list(p.vertices) for p in body.data.polygons])
    # 1 周 96 点。reach は方向ごとの「ここまで外へ出た」半径の記録
    n, rows = 96, []
    reach = [0.0] * n
    # 首の輪から裾まで 20 段。t は 0 が首、1 が裾
    for j in range(20):
        t = j / 19
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            # まず楕円で広げる。横は前後より大きく広がる
            rx, ry = 0.040 + 0.165 * t, 0.040 + 0.095 * t
            # 高さは下がっていく。前後の中央ほど長く垂れる
            z = f.z(1.415) - (0.055 + 0.160 * abs(d.y) ** 0.7) * t ** 1.3
            # 裾へ行くほど細かい波を付ける
            r = math.hypot(rx * d.x, ry * d.y) * (1 + 0.045 * t * math.sin(a * 14))
            for dz in (-0.012, 0.0, 0.012):              # 下の身頃より必ず外へ出す
                hit = f._ray(tree, Vector((0, f.cy, z + dz)), d, 0.3)
                if hit and abs(d.y) > 0.4:
                    r = max(r, hit + 0.018)
            r = max(r, reach[i])                         # 胸の下で体に沿わせず、そのまま垂らす
            reach[i] = r
            # 点を決め、下の服より内側なら上へ持ち上げる (真ん前と真後ろに近い所は除く)
            p = Vector((d.x * r, f.cy + d.y * r, z))
            near = lay(p, 0.014)
            if near.z > p.z and abs(d.y) < 0.75:
                p.z = near.z
            row.append(p)
        rows.append(row)
    # 布の模様を作る (濃淡、白い線、ひし形の柄)
    m = f.cloth(RED, (("grad", 0.35, 1.0, T.shade_of(RED), 0.45), ("hline", 0.88, 0.01, FUR, 70),
                      ("motif", "diamond", 40, 5, 0.66, 0.80, FUR, 0.7)), size=(1024, 512))
    # 格子を張り、裾と首元に毛皮を回す
    f.grid("cape", rows, m, "all", 0.0009, part="other")
    fur(f, "cape_fur", rows[-1], 0.013, "all")
    fur(f, "cape_neck", rows[0], 0.012, "torso")
    return rows


# ===== トグルボタン =====

# {
#   "責務": {"toggles": "前合わせにトグルボタンを並べる"},
#   "処理": ["左右のひもの輪を向かい合わせに置く", "中央に横向きの木の留め具を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def toggles(f, top):
    # 身頃に 2 段、スカートに 2 段付ける。ウェイトは付ける先に合わせる
    sk = C.pick(f, "skirt")[0]
    for ob, zs, w in ((top, (1.135, 1.090), "torso"), (sk, (0.965, 0.880), C.skirt_w(f))):
        for z in zs:
            # 左右のひもの輪
            for s in (1, -1):
                loop = [f.surface(ob, s * x, f.z(z) + dz, gap=0.007) for x, dz in
                        ((0.006, 0.0), (0.030, 0.008), (0.046, 0.0), (0.030, -0.008))]
                if all(loop):
                    f.tube("toggle_loop", loop, 0.0030, f.mat(FUR), w, closed=True, part="strap")
            # 輪の間に渡す横向きの木の棒
            bar = [f.surface(ob, x, f.z(z), gap=0.012) for x in (-0.019, 0.0, 0.019)]
            if all(bar):
                f.tube("toggle", bar, 0.0062, f.mat(WOOD, gloss=0.6), w, part="other")


# ===== 組み立て =====

# {
#   "責務": {"build": "ケープコートを組み立てる"},
#   "処理": ["コート", "トグルと裾の毛皮", "ケープと首元の飾り", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # コートと留め具
    top = coat(f)
    toggles(f, top)
    # 裾の高さを一周測って毛皮を付ける
    pts, _ = C.ring_on(f, C.pick(f, "skirt", "hem"), f.z(0.625), 0.004)
    fur(f, "hem_fur", pts, 0.014, C.skirt_w(f), hang=True)
    # 袖口にも白い帯
    C.sleeve_band(f, None, FUR)
    # ケープを作り、8 段目の先頭 (真ん前) を飾りの基準点にする
    rows = cape(f)
    front = rows[7][0]
    T.bow(f, "cape_bow", front + Vector((0, 0.016, 0)), 0.060, DARK, tail=1.6, weights="torso")
    # 首元のぽんぽんを左右に 2 つ
    for s in (1, -1):
        C.pom(f, "neckpom", front + Vector((s * 0.028, 0.020, -0.085)), 0.022, FUR)
    # 靴下と靴
    T.socks(f, (78, 48, 62), top_z=0.55, band=RED)
    T.shoes(f, color=(118, 66, 52), sole_color=(70, 40, 34), style="strap", accent=DARK, sole_h=0.030)
