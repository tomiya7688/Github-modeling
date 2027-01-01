# 共通の「帯 (輪)」部品。脚・腕・首・頭・腰のどこにでも巻け、切って開くとカチューシャにもなる。
# チョーカー、腕輪、足輪、カチューシャ、はちまきは、この部品の初期値違い (jewelry.json)。
# 部品の名前・分類・色・調整の範囲は、隣の _ring_band.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  どこに巻くか    region_of (部位) / bone_line / limb_frame / band_frame (輪の中心と軸)
#  輪の形          band_radius → band_radii → smooth_radii → band_rows (帯の格子)
#  帯を作る        band_body (面と縁) / band_trim (フリル・レース) / band_charm (金具) / band_cross (交差紐)
#  まとめ          band        … 上の処理を順に呼ぶ
#  部品一覧        BAND_PARAMS / BUILDERS / PARTS
# 読む順: 一番下の band から。jewelry.py の鎖も region_of / band_frame / band_radius を使う。
import math

from mathutils import Vector

import outfit_templates as T
from _oe_common import *

REGIONS = ("auto", "leg", "arm", "neck", "head", "waist")
TIER = 4                    # layers.json のアクセサリー層
GOLD = (236, 214, 150)      # 金具の色
# 体の向き: 前・横・上
FRONT, SIDE, UP = Vector((0, 1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))


# ===== どこに巻くか =====
# {
#   "責務": {"region_of": "置いた場所から帯を巻く部位を決める"},
#   "処理": ["指定があればそれを使う", "頭の記録なら頭、他は基準の体の寸法で分ける"],
#   "引数": {"c": "部品の情報", "anchor": "置き場所の記録"},
#   "戻り値": {"region": "leg / arm / neck / head / waist"}
# }
def region_of(c, anchor):
    # 調整で部位を指定していればそれを使う
    pick = REGIONS[int(round(c.p["region"]))]
    if pick != "auto":
        return pick
    # 頭に置いた記録なら頭
    if anchor["target"] == "head":
        return "head"
    # 基準の体の寸法で分ける: 横に離れて高いのは腕、低いのは脚、高いのは首、間は腰
    x, _, z = anchor["ref"]
    if abs(x) > 0.15 and z > 1.2:
        return "arm"
    return "leg" if z < 0.84 else "neck" if z > 1.40 else "waist"


# {
#   "責務": {"bone_line": "骨の付け根を結んだ線上の点を返す"},
#   "処理": ["指定の軸の値で隣り合う骨の間を補間する"],
#   "引数": {"f": "Fit", "names": "骨名の列", "value": "調べる値", "axis": "調べる軸 (0=x 2=z)"},
#   "戻り値": {"p": "線上の点"}
# }
def bone_line(f, names, value, axis):
    # 骨の付け根を、調べる軸の順に並べる
    heads = sorted((f.arm.data.bones["J_Bip_" + n].head_local for n in names), key=lambda h: h[axis])
    # 値を挟む2本の骨を探す
    for a, b in zip(heads, heads[1:]):
        if value <= b[axis]:
            break
    # 2本の間を補間する (範囲の外は端に止める。0 除算は避ける)
    t = min(max((value - a[axis]) / ((b[axis] - a[axis]) or 1e-6), 0.0), 1.0)
    return a.lerp(b, t)


# {
#   "責務": {"limb_frame": "脚と腕に巻く輪の中心と軸を決める"},
#   "処理": ["骨の線から中心を取る"],
#   "引数": {"c": "部品の情報", "region": "leg か arm", "p": "置いた点", "s": "左右"},
#   "戻り値": {"frame": "(中心, 角度0の向き, 角度90の向き, 帯の幅の向き, 距離の限度, 内側の面を使うか, 左右の区切り)"}
# }
def limb_frame(c, region, p, s):
    # 置いた側の骨を選ぶ (体の向きで L がどちら側かが違う)
    side = "L_" if (c.f.arm.data.bones["J_Bip_L_Foot"].head_local.x > 0) == (s > 0) else "R_"
    # 脚: 高さで骨の線上の中心を取り、軸は上向き
    if region == "leg":
        q = bone_line(c.f, [side + n for n in ("UpperLeg", "LowerLeg", "Foot")], p.z, 2)
        return Vector((q.x, q.y, p.z)), FRONT, SIDE, UP, 0.11, True, s
    # 腕: 横位置で中心を取り、軸は横向き
    q = bone_line(c.f, [side + n for n in ("UpperArm", "LowerArm", "Hand")], p.x, 0)
    return Vector((p.x, q.y, q.z)), FRONT, UP, SIDE, 0.09, False, 0


# {
#   "責務": {"band_frame": "帯の輪の中心と軸を部位ごとに決める"},
#   "処理": ["手足は骨の線、首と頭と腰はそれぞれの中心を使う"],
#   "引数": {"c": "部品の情報", "region": "部位", "p": "置いた点", "s": "左右"},
#   "戻り値": {"frame": "limb_frame と同じ組"}
# }
def band_frame(c, region, p, s):
    f = c.f
    # 手足は骨の線から
    if region in ("leg", "arm"):
        return limb_frame(c, region, p, s)
    # 首は首の中心の縦の軸
    if region == "neck":
        return Vector((0, f.neck_y, p.z)), FRONT, SIDE, UP, 0.085, True, 0
    # 頭は頭の中心を使う
    if region == "head":
        head = T.head_frame(f)[0]
        if c.p["head_mode"] >= 0.5:                 # 頭の上を通る輪 (カチューシャ)
            tilt = math.radians(c.p["tilt"])
            top = Vector((0, math.sin(tilt), math.cos(tilt)))
            return head, top, SIDE, top.cross(SIDE), 0.2, False, 0
        # はちまき: 置いた高さの水平な輪
        return Vector((head.x, head.y, p.z)), FRONT, SIDE, UP, 0.2, False, 0
    # 残りは腰: 胴の中心の水平な輪
    return Vector((0, f.cy, p.z)), FRONT, SIDE, UP, 0.35, False, 0


# ===== 輪の形 =====
# {
#   "責務": {"band_radius": "角度の向きの面までの距離を返す"},
#   "処理": ["脚と首は内側 (肌や靴下) の面、他は外側の面に当てる"],
#   "引数": {"surf": "面", "centre": "中心", "d": "向き", "reach": "限度", "inner": "内側の面を使うか", "s": "左右 (0 は区切らない)"},
#   "戻り値": {"r": "距離。当たらなければ None"}
# }
def band_radius(surf, centre, d, reach, inner, s):
    # inner は中心から外へ光線を出して最初の面、そうでなければ外から中心へ当てる
    if inner:
        hit = surf.tree.ray_cast(centre, d, reach)[0]
    else:
        hit = surf.tree.ray_cast(centre + d * reach, -d, reach)[0]
    # 反対側の手足に当たった分は捨てる
    if hit is None or (s and hit.x * s < 0):
        return None
    return (hit - centre).length


# {
#   "責務": {"band_rows": "帯の格子と、各列の外向きを作る"},
#   "処理": ["切る位置と開き角で角度の範囲を決める", "面の太さか指定の大きさで半径を決める", "幅の向きに4段並べる"],
#   "引数": {"c": "部品の情報", "frame": "輪の中心と軸"},
#   "戻り値": {"rows": "下から上の点の格子", "outs": "列ごとの外向き", "closed": "閉じた輪か", "axis": "幅の向き"}
# }
def band_rows(c, frame):
    centre, e0, e1, axis, reach, inner, s = frame
    # 開く角度が 0 なら閉じた輪
    gap, cut = math.radians(c.p["open"]), math.radians(c.p["cut"])
    closed, n = gap < 1e-3, 64
    # 閉じた輪は一周を等分、開いた輪は切る位置の両側を空ける
    if closed:
        angles = [2 * math.pi * i / n for i in range(n)]
    else:
        angles = [cut + gap / 2 + (2 * math.pi - gap) * i / (n - 1) for i in range(n)]
    # 角度ごとの外向き
    dirs = [(e0 * math.cos(a) + e1 * math.sin(a)).normalized() for a in angles]
    # 幅の半分 (cm → m)。後で掛ける太さの拡大率で割って、高さの拡大率だけが効くようにする
    half = c.p["width"] / 200 * c.place.scale[1] / max(c.place.scale[2], 1e-6)
    mids = [centre + axis * (half * t) for t in (-1.0, -0.6, 0.6, 1.0)]
    # 4段それぞれの半径 (首より上の高さなら頭の帯として扱う)
    table = band_radii(c, mids, dirs, reach, inner, s, centre.z > c.base.zs[-2] + 0.04, closed)
    rows = []
    # 半径に浮き (mm → m) を足して点にする。中の2段は中央のふくらみも足す
    for t, mid, radii in zip((-1.0, -0.6, 0.6, 1.0), mids, table):
        lift = c.p["gap"] / 1000 + (c.p["thick"] / 1000 if abs(t) < 1 else 0.0)
        rows.append([mid + d * ((r + lift) * c.place.scale[2]) for d, r in zip(dirs, radii)])
    return rows, dirs, closed, axis


# {
#   "責務": {"band_radii": "帯の4段それぞれの半径を返す"},
#   "処理": ["指定の大きさか面までの距離を使う", "当たらない所は平均で埋める", "頭は髪の凹凸と猫耳をならす"],
#   "引数": {"c": "部品の情報", "mids": "段ごとの中心", "dirs": "向き", "reach": "限度", "inner": "内側の面を使うか", "s": "左右", "head": "頭の帯か", "closed": "閉じた輪か"},
#   "戻り値": {"table": "段ごとの半径の列"}
# }
def band_radii(c, mids, dirs, reach, inner, s, head, closed):
    # 半径の指定があれば、面を測らずにその大きさの輪にする
    if c.p["radius"] > 0:
        return [[c.p["radius"] / 100] * len(dirs) for _ in mids]
    table = []
    # 段ごと・方向ごとに面までの距離を測る
    for mid in mids:
        found = [band_radius(c.place.surf, mid, d, reach, inner, s) for d in dirs]
        known = [r for r in found if r is not None] or [0.05]
        table.append([r if r is not None else sum(known) / len(known) for r in found])
    # 頭以外は測ったまま使う
    if not head:
        return table
    # 頭は4段の最大を取ってならし、全段を同じ半径にする
    smooth = smooth_radii([max(column) for column in zip(*table)], closed)
    return [smooth] * len(mids)


# {
#   "責務": {"smooth_radii": "頭の帯の半径をなめらかにする"},
#   "処理": ["飛び出し (猫耳・ツインテール) を中央値の近くに抑える", "近くの最大を取ってから平均する"],
#   "引数": {"radii": "半径の列", "closed": "閉じた輪か"},
#   "戻り値": {"out": "半径の列"}
# }
def smooth_radii(radii, closed):
    # 中央値より 1.8 cm 以上の飛び出しは切る
    n, top = len(radii), sorted(radii)[len(radii) // 2] + 0.018
    # 閉じた輪は番号を回り込ませ、開いた輪は端で止める
    at = lambda values, i: values[i % n] if closed else values[min(max(i, 0), n - 1)]
    capped = [min(r, top) for r in radii]
    # 近くの最大 (前後3) を取ってから平均 (前後4) すると、面に潜らずになめらかになる
    peak = [max(at(capped, i + k) for k in range(-3, 4)) for i in range(n)]
    return [sum(at(peak, i + k) for k in range(-4, 5)) / 9 for i in range(n)]


# ===== 帯を作る =====
# {
#   "責務": {"band_body": "帯の面と上下の縁を作る"},
#   "処理": ["格子を面にする", "縁に細い管を通す"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "closed": "閉じた輪か"},
#   "戻り値": []
# }
def band_body(c, rows, closed):
    # 帯の面
    m = c.f.mat(c.color, gloss=c.p["gloss"])
    c.f.grid("band", rows, m, "torso", 0.0004, loop=closed, part="other")
    # 上下の端を細い管で仕上げる
    for name, row in (("low", rows[0]), ("top", rows[-1])):
        c.f.tube("band_%s_edge" % name, row, 0.0004, m, "torso", closed=closed, seg=5, line=0.0, part="other")


# {
#   "責務": {"band_trim": "帯の上下にフリルかレースを付ける"},
#   "処理": ["上下の縁から外へ広がるフリルを作る"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き", "closed": "閉じた輪か", "axis": "幅の向き"},
#   "戻り値": []
# }
def band_trim(c, rows, outs, closed, axis):
    # 0 は無し、1 はフリル、2 はレース
    kind = int(round(c.p["trim"]))
    if not kind:
        return
    # 上の端は上へ、下の端は下へ広げる
    for name, row, sign in (("top", rows[-1], 1), ("low", rows[0], -1)):
        c.f.frill("band_%s_frill" % name, row, [o * 0.35 + axis * sign for o in outs], outs,
                  c.p["trim_width"] / 100, c.f.mat(c.color2), "torso", closed=closed,
                  lace=c.color2 if kind == 2 else None)


# {
#   "責務": {"band_charm": "帯の金具 (ハート・バックル・丸輪) を付ける"},
#   "処理": ["金具の向きに一番近い列を選ぶ", "形ごとに作る"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き", "axis": "幅の向き"},
#   "戻り値": []
# }
def band_charm(c, rows, outs, axis):
    # 0 は無し、1 はハート、2 はバックル、3 は丸輪
    kind = int(round(c.p["metal"]))
    if not kind:
        return
    f = c.f
    # 指定の角度に一番近い向きの列を金具の位置にする
    want = math.radians(c.p["metal_at"])
    aim = Vector((math.sin(want), math.cos(want), 0))
    front = max(range(len(outs)), key=lambda i: outs[i].dot(aim))
    n, p = outs[front], (rows[1][front] + rows[2][front]) / 2 + outs[front] * 0.003
    # 帯の面の上の横向きと、帯の幅に合わせた金具の大きさ
    u = axis.cross(n).normalized()
    size = c.p["width"] / 200 * 1.3 + 0.004
    gold = f.mat(GOLD, gloss=0.9)
    # ハートは中央が少し盛り上がった面
    if kind == 1:
        ring = [[p + u * (x * t) + axis * (y * t) + n * (0.003 * (1 - t * t)) for x, y in heart_outline(size)]
                for t in (1.0, 0.7, 0.35, 0.02)]
        f.grid("band_heart", ring, gold, "torso", 0.0003, part="other")
    # バックルは4角、丸輪は20角の管 (バックルは45度回して辺を帯に沿わせる)
    else:
        k = 4 if kind == 2 else 20
        a0 = math.pi / 4 if kind == 2 else 0.0
        pts = [p + (u * math.cos(a0 + 2 * math.pi * i / k) + axis * math.sin(a0 + 2 * math.pi * i / k)) * size
               for i in range(k)]
        f.tube("band_metal", pts, 0.0015, gold, "torso", closed=True, seg=5, line=0.0, part="other")


# {
#   "責務": {"band_cross": "帯の上に交差する紐を通す"},
#   "処理": ["上下の縁の間をジグザグに2本通す"],
#   "引数": {"c": "部品の情報", "rows": "帯の格子", "outs": "外向き"},
#   "戻り値": []
# }
def band_cross(c, rows, outs):
    # 指定が無ければ付けない
    if c.p["cross"] < 0.5:
        return
    # 4列おきに上下の端を交互に通る。2本目は上下を逆にして交差させる
    for start in (0, 1):
        ids = range(0, len(outs), 4)
        pts = [(rows[-1] if (k + start) % 2 else rows[0])[i] + outs[i] * 0.003 for k, i in enumerate(ids)]
        c.f.tube("band_lace%d" % start, pts, 0.0015, c.f.mat(c.color2), "torso", seg=5, part="other")


# ===== まとめ =====
# {
#   "責務": {"band": "帯を1本作る"},
#   "処理": ["部位と輪を決める", "帯、フリル、金具、紐の順に作る", "アクセサリー層の印を付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def band(c):
    # 巻く部位と、置いた点、左右を決める
    anchor = c.item.get("anchor") or c.anchor
    region = region_of(c, anchor)
    p = c.place.origin + c.place.v * c.place.shift[1]
    s = 1 if p.x >= 0 else -1
    # 輪の軸から帯の格子を作る
    rows, outs, closed, axis = band_rows(c, band_frame(c, region, p, s))
    # 面、フリル、金具、紐の順に足す
    band_body(c, rows, closed)
    band_trim(c, rows, outs, closed, axis)
    band_charm(c, rows, outs, axis)
    band_cross(c, rows, outs)
    # 作った物をアクセサリー層にする
    for o in c.f.coll.objects:
        o["oe_tier"], o["oe_order"] = TIER, 0.0


# ===== 部品一覧 =====
# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {
    "巻く所": "region", "幅": "width", "中央のふくらみ": "thick", "浮き": "gap", "太さの半径": "radius", "切る位置": "cut",
    "開く角度": "open", "頭の向き": "head_mode", "頭の上の傾き": "tilt", "縁": "trim", "縁の幅": "trim_width",
    "金具": "metal", "金具の向き": "metal_at", "交差紐": "cross", "つや": "gloss",
}
# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {"帯": ("band", band)}

PARTS = parts_from_settings("ring_band", BUILDERS, PARAM_KEYS)
# 鎖 (jewelry.py) が同じ調整を借りるので、帯の調整の定義を名前で参照できるようにする
BAND_PARAMS = PARTS[0]["params"]
