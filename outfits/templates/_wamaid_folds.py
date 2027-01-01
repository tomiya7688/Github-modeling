# 和風メイド服のしわ: 布が引かれる点から扇状に走り、先で消える谷と山を頂点の変位で作る。
"""wamaid_pink.py が使う部品。塗りは使わず、格子の点を面の外向きへ動かすだけ。"""
#
# 【このファイルの地図】和風メイド服のしわ
#   計算   … fold_rows が呼び口 (中で fold_field → crease_height、cloth_size、valley_lift)
#   しわ束 … fan と、場所ごとの sleeve_creases、apron_creases、bib_creases、sash_creases、gathers
#   しわ1本は (始点 u, v, 終点 u, v, 幅, 深さ, 曲がり) の 7 個の数。
import math
import random

import numpy as np
from mathutils import Vector


# ===== しわの高さの計算 =====

# {
#   "責務": {"crease_height": "しわ1本の高さの分布を返す"},
#   "処理": ["曲がった中心線からの距離を測る", "根元ですぐ深くなり先へ細く消える強さを掛ける", "丸い山の脇に鋭い谷を置く"],
#   "引数": {"crease": "(始点u, 始点v, 終点u, 終点v, 幅m, 深さm, 曲がりm)", "U": "横の位置の配列", "V": "縦の位置の配列", "size": "布の (横, 縦) の実寸", "turn": "一周する布で足す横のずれ"},
#   "戻り値": {"height": "高さの配列"}
# }
def crease_height(crease, U, V, size, turn):
    u0, v0, u1, v1, w, depth, bend = crease
    # 始点と終点を実寸に直す
    a = np.array((u0 * size[0], v0 * size[1]))
    ab = np.array((u1 * size[0], v1 * size[1])) - a
    length = np.linalg.norm(ab)
    px, py = (U + turn) * size[0] - a[0], V * size[1] - a[1]
    # 各点の、しわの線に沿った位置 t と、横へのずれ s
    t = (px * ab[0] + py * ab[1]) / length ** 2
    tc = np.clip(t, 0, 1)
    s = (ab[0] * py - ab[1] * px) / length - bend * np.sin(np.pi * tc)
    # 根元 (引かれる点) ですぐ深くなり、先へ向かって消える
    env = np.where((t > 0) & (t < 1), np.clip(tc / 0.12, 0, 1) * (1 - tc) ** 0.6, 0.0)
    # 先へ行くほど幅を広げる
    wt = w * (0.6 + 0.8 * tc)
    ridge = np.exp(-(s / wt) ** 2)
    if w >= 0.020:
        # 幅の広いしわは布の重さのたるみ: 谷を浅く丸くして、両端をなだらかにする
        env = env * np.clip((1 - tc) / 0.35, 0, 1) * np.clip(tc / 0.3, 0, 1)
        return depth * 1.3 * env * (ridge - 0.4 * np.exp(-((s - 1.5 * wt) / (0.9 * wt)) ** 2))
    # 細いしわは、山の横に谷を付ける
    valley = np.exp(-(np.abs(s - 1.25 * wt) / (0.55 * wt)) ** 1.4)
    return depth * 1.25 * env * (ridge - 0.9 * valley)


# {
#   "責務": {"fold_field": "しわの束を足し合わせた高さを返す"},
#   "処理": ["1本ずつの高さを足す", "一周する布は左右のつなぎ目をまたいで足す"],
#   "引数": {"creases": "しわの列", "U": "横の位置の配列", "V": "縦の位置の配列", "size": "布の実寸", "loop": "横が一周するか"},
#   "戻り値": {"height": "高さの配列"}
# }
def fold_field(creases, U, V, size, loop):
    height = np.zeros(U.shape)
    for crease in creases:
        # 一周する布は、継ぎ目をまたぐしわのために左右 1 周分も足す
        for turn in ((-1, 0, 1) if loop else (0,)):
            height += crease_height(crease, U, V, size, turn)
    return height


# {
#   "責務": {"cloth_size": "格子の布の横と縦の実寸を測る"},
#   "処理": ["横の辺と縦の辺の長さの平均を足す"],
#   "引数": {"rows": "格子", "loop": "横が一周するか"},
#   "戻り値": {"size": "(横, 縦) の長さ"}
# }
def cloth_size(rows, loop):
    # 行の長さと列の長さの平均を、布の横と縦の実寸にする
    wide = [sum((b - a).length for a, b in zip(r, r[1:] + ([r[0]] if loop else []))) for r in rows]
    cols = [list(c) for c in zip(*rows)]
    tall = [sum((b - a).length for a, b in zip(c, c[1:])) for c in cols]
    return sum(wide) / len(wide), sum(tall) / len(tall)


# {
#   "責務": {"valley_lift": "しわの谷が下の布へ沈まないよう、谷の周りだけ持ち上げる量を返す"},
#   "処理": ["谷の深さを周りへ広げる", "なだらかにならす"],
#   "引数": {"height": "高さの配列", "loop": "横が一周するか"},
#   "戻り値": {"lift": "持ち上げる量の配列"}
# }
def valley_lift(height, loop):
    lift = np.maximum(-height, 0)
    mode = "wrap" if loop else "edge"
    # 谷の深さを周りへ広げてから (前半 6 回)、ならす (後半 6 回)
    for step in range(12):
        pad = np.pad(np.pad(lift, ((1, 1), (0, 0)), mode="edge"), ((0, 0), (1, 1)), mode=mode)
        around = (pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:])
        lift = np.maximum(lift, np.max(around, axis=0)) if step < 6 else (lift + sum(around)) / 5
    return np.maximum(lift, -height)


# {
#   "責務": {"fold_rows": "格子の点をしわの高さだけ面の外へ動かす"},
#   "処理": ["下に布がある時は谷を持ち上げる", "隣の点から面の向きを出して外向きにする", "しわの高さを掛けて動かす"],
#   "引数": {"rows": "格子", "creases": "しわの列", "loop": "横が一周するか", "outward": "点の外向きを返す関数", "over": "下の布の上に重ねる布か"},
#   "戻り値": {"rows": "動かした格子"}
# }
def fold_rows(rows, creases, loop, outward, over=False):
    k, n = len(rows), len(rows[0])
    # 各点の布上の位置と、そこでのしわの高さ
    U, V = np.meshgrid(np.arange(n) / (n if loop else n - 1), np.arange(k) / (k - 1))
    height = fold_field(creases, U, V, cloth_size(rows, loop), loop)
    if over:
        height = height + valley_lift(height, loop)
    out = []
    # 隣の点から面の向きを出し、外向きにそろえて高さの分だけ動かす
    for j, row in enumerate(rows):
        new = []
        for i, p in enumerate(row):
            du = row[(i + 1) % n if loop else min(i + 1, n - 1)] - row[i - 1 if (loop or i) else 0]
            dv = rows[min(j + 1, k - 1)][i] - rows[max(j - 1, 0)][i]
            normal = du.cross(dv).normalized()
            if normal.dot(outward(p)) < 0:
                normal = -normal
            new.append(p + normal * float(height[j, i]))
        out.append(new)
    return out


# ===== 場所ごとのしわの束 =====

# {
#   "責務": {"fan": "引かれる1点から扇状に広がるしわの束を作る"},
#   "処理": ["根元を少しずつずらす", "深さと幅と曲がりを1本ずつ変える"],
#   "引数": {"origin": "根元の (u, v)", "tips": "先の (u, v) の列", "w": "幅 (m)", "depth": "深さ (m)"},
#   "戻り値": {"creases": "しわの列"}
# }
def fan(origin, tips, w, depth):
    # 同じ引数なら毎回同じ乱数になる
    rng = random.Random("%.3f %.3f %.3f" % (origin[0], origin[1], depth))
    out = []
    # 引かれる点から少し離れた所を始点にし、長さや深さをばらつかせる
    for u, v in tips:
        start = (origin[0] + (u - origin[0]) * rng.uniform(0.05, 0.26),
                 origin[1] + (v - origin[1]) * rng.uniform(0.05, 0.26))
        out.append(start + (u, v, w * rng.uniform(0.8, 1.2), depth * rng.uniform(0.75, 1.15), rng.uniform(-0.008, 0.008)))
    return out


# {
#   "責務": {"sleeve_creases": "袖の大きく少ないしわを返す (u=0 が上、0.25 が前、0.5 が下。v=0 が肩)"},
#   "処理": ["ひじの内側のたまり", "袖口の手前のたまり", "肩から袂へ落ちる長いたるみ"],
#   "引数": {},
#   "戻り値": {"creases": "(始点u, 始点v, 終点u, 終点v, 幅, 深さ, 曲がり) の列"}
# }
def sleeve_creases():
    # 肘、袖口、肩からのたるみ
    elbow = [(0.14, 0.50, 0.44, 0.66, 0.024, 0.019, 0.012), (0.16, 0.48, 0.40, 0.32, 0.022, 0.015, -0.010),
             (0.86, 0.52, 0.62, 0.68, 0.026, 0.016, -0.012)]
    cuff = [(0.06, 0.78, 0.46, 0.88, 0.024, 0.018, 0.016), (0.94, 0.80, 0.56, 0.90, 0.024, 0.016, -0.016)]
    drape = [(0.10, 0.04, 0.40, 0.92, 0.032, 0.017, 0.020), (0.90, 0.04, 0.62, 0.92, 0.032, 0.015, -0.020)]
    return elbow + cuff + drape


# {
#   "責務": {"apron_creases": "前掛けのしわを返す (v=0 が腰帯)"},
#   "処理": ["腰帯のギャザーから下へ流れる扇を左右と中央に置く", "脇の引かれる点から内へ向かうしわを足す"],
#   "引数": {},
#   "戻り値": {"creases": "しわの列"}
# }
def apron_creases():
    # 左、中央、右、両脇の束
    left = fan((0.22, -0.04), [(0.05, 0.58), (0.17, 0.90), (0.33, 0.50)], 0.008, 0.0070)
    middle = fan((0.50, -0.04), [(0.39, 0.72), (0.52, 0.42), (0.63, 0.84)], 0.007, 0.0060)
    right = fan((0.77, -0.04), [(0.68, 0.52), (0.82, 0.92), (0.96, 0.62)], 0.008, 0.0070)
    sides = fan((-0.02, 0.06), [(0.34, 0.38)], 0.007, 0.0060) + fan((1.02, 0.06), [(0.64, 0.42)], 0.007, 0.0060)
    return left + middle + right + sides


# {
#   "責務": {"bib_creases": "胸当てのしわを返す (v=0 が腰、1 が上端)"},
#   "処理": ["腰の中央から胸の丸みへ向かう扇", "脇から胸の先へ向かう扇を左右に置く"],
#   "引数": {},
#   "戻り値": {"creases": "しわの列"}
# }
def bib_creases():
    # 腰と左右から上へ
    waist = fan((0.50, -0.06), [(0.10, 0.52), (0.30, 0.60), (0.49, 0.40), (0.69, 0.62), (0.90, 0.50)], 0.0070, 0.0068)
    left = fan((-0.02, 0.36), [(0.30, 0.66), (0.24, 0.86)], 0.0070, 0.0060)
    right = fan((1.02, 0.36), [(0.70, 0.68), (0.77, 0.84)], 0.0070, 0.0060)
    return waist + left + right


# {
#   "責務": {"sash_creases": "腰帯のしわを返す (u=0 が正面、0.5 が背中の結び目)"},
#   "処理": ["脇の引かれる点から正面へ向かう扇", "背中の結び目から脇へ向かう扇"],
#   "引数": {},
#   "戻り値": {"creases": "しわの列"}
# }
def sash_creases():
    # 右、左、結び目の周り
    right = fan((0.20, 0.50), [(0.01, 0.20), (0.04, 0.55), (0.03, 0.88)], 0.0050, 0.0045)
    left = fan((-0.19, 0.46), [(-0.02, 0.36), (0.00, 0.72), (-0.04, 0.08)], 0.0050, 0.0045)
    knot = fan((0.50, 0.50), [(0.27, 0.18), (0.30, 0.78), (0.73, 0.24), (0.69, 0.84)], 0.0070, 0.0045)
    return right + left + knot


# {
#   "責務": {"gathers": "スカートの段の縫い目から下へ走る、長さと間隔がばらばらのしわを返す"},
#   "処理": ["間隔を乱しながら一周する", "縫い目を根元にして長さと傾きを変える"],
#   "引数": {"seed": "乱れの種", "count": "本数", "w": "幅 (m)", "depth": "深さ (m)"},
#   "戻り値": {"creases": "しわの列"}
# }
def gathers(seed, count, w, depth):
    rng = random.Random(seed)
    out = []
    # 均等に並べた位置を少しずらし、短いものと長いものを混ぜる
    for i in range(count):
        u = (i + rng.uniform(-0.35, 0.35)) / count
        end = rng.choice((rng.uniform(0.30, 0.55), rng.uniform(0.75, 1.05)))
        out.append((u, -0.04, u + rng.uniform(-0.035, 0.035), end, w * rng.uniform(0.7, 1.3),
                    depth * rng.uniform(0.6, 1.2), rng.uniform(-0.006, 0.006)))
    return out
