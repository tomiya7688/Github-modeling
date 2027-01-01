# クラシックメイドと星月ドレスで使う、ひだの陰影を塗った布と、面に沿う帯の部品。
"""preset_*.py が使う部品。衣装の一覧には出ない (ファイル名が _ で始まる)。"""
#
# 【このファイルの地図】ひだの陰影と、服の面に沿う帯の部品
#   布の材質 … tone_mat が呼び口 (中で tone_image が画像を作る)。pleat はひだ1周期の形。
#   面に沿う帯 … surface_band (細い帯)、surface_panel (当て布)。どちらも chest_point で点を取る。
#   縁の帯   … edge_band (格子の縁に重ねる)
import math

import bpy
import numpy as np
from mathutils import Vector

import outfit_templates as T


# ===== ひだの陰影を塗った布 =====

# {
#   "責務": {"tone_image": "ひだの明暗の分布を、アニメ塗りの3色の画像にする"},
#   "処理": ["分布を画像の大きさへ補間する", "境目を少しぼかして陰色と明色を混ぜる", "画像を作って詰める"],
#   "引数": {"name": "画像の名前", "base": "地の色", "shade": "谷の色", "light": "山の色", "field": "行が格子の上下、列が横の -1..1 の配列"},
#   "戻り値": {"img": "画像"}
# }
def tone_image(name, base, shade, light, field):
    W, H = 1024, 256
    # field は「場所ごとの明るさ」の表。横を W、次に縦を H へ引き伸ばす
    k, n = field.shape
    wide = np.array([np.interp(np.linspace(0, 1, W), np.linspace(0, 1, n), r) for r in field])
    a = np.array([np.interp(np.linspace(0, 1, H), np.linspace(0, 1, k), c) for c in wide.T]).T
    # 全体をまず地の色で塗る
    col = np.ones((H, W, 4), np.float32)
    col[..., :3] = np.array(base, np.float32) / 255
    # 値が低い所を影の色へ、高い所を光の色へ寄せる (境目は少しぼかす)
    for rgb, amount in ((shade, np.clip((-a - 0.15) / 0.25, 0, 1)), (light, np.clip((a - 0.45) / 0.25, 0, 1))):
        col[..., :3] += amount[..., None] * (np.array(rgb, np.float32) / 255 - col[..., :3])
    # Blender の画像にして、ファイルへ埋め込む
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.pixels.foreach_set(col.astype(np.float32).ravel())
    img.pack()
    return img


# {
#   "責務": {"tone_mat": "ひだの明暗を塗った布の材質を作る"},
#   "処理": ["明暗の画像を作る", "トゥーン材質にする", "重なりの陰の色を覚えさせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "colors": "(地, 谷, 山) の色", "field": "明暗の配列"},
#   "戻り値": {"m": "材質"}
# }
def tone_mat(f, name, colors, field):
    # 画像を作り、アニメ塗りの材質にする
    full = f.prefix + "_tone_" + name
    img = tone_image(full, *colors, field)
    # 影の段の出方と色味を指定する
    m = f.V.toon(full, img, shadow=(0.80, 0.74, 0.90), lit_range=(-0.10, 0.20))
    T.soft_steps(m)
    m["wm_tint"] = (0.78, 0.72, 0.88)
    return m


# {
#   "責務": {"pleat": "丸い山と狭い谷を持つ、ひだ1周期の高さを返す"},
#   "処理": ["半分の位相の正弦の絶対値をつぶす"],
#   "引数": {"ph": "位相"},
#   "戻り値": {"h": "-1 (谷) から 1 (山) の高さ"}
# }
def pleat(ph):
    # 指数 0.7 で山を丸く、谷を狭くする。戻り値は -1 から 1
    return 2 * abs(math.sin(ph / 2)) ** 0.7 - 1


# ===== 服の面に沿う帯 =====

# {
#   "責務": {"chest_point": "胸の谷に沈まない、身頃の前面の点を返す"},
#   "処理": ["その位置の表面を測る", "胸の高さの中央寄りでは左右の山を結んだ線より奥へ入れない"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃", "x": "左右位置", "z": "この体の高さ", "gap": "浮き"},
#   "戻り値": {"point": "表面の点 (当たらなければ None)"}
# }
def chest_point(f, ob, x, z, gap):
    # まず普通に表面の点を取る
    p = f.surface(ob, x, z, gap=gap)
    side = 0.042
    # 中央寄り (幅 ±0.042) で胸の高さ以外なら、そのまま返す
    if p is None or abs(x) >= side or not f.z(1.19) < z < f.z(1.345):
        return p
    # 胸の高さでは左右の点を結ぶ線より奥へ沈まないようにする
    left, right = f.surface(ob, -side, z, gap=gap), f.surface(ob, side, z, gap=gap)
    if left and right:
        p.y = max(p.y, left.y + (right.y - left.y) * (x + side) / (2 * side))
    return p


# {
#   "責務": {"surface_band": "服の面に沿った、幅の変わる平らな帯を張る"},
#   "処理": ["道を細かくする", "道に直交する向きへ幅を取る", "各点を服の表面へ当てて格子にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "ob": "下の服", "path": "(x, 基準の高さ) の列", "widths": "(始点, 中央, 終点) の幅", "m": "材質", "gap": "浮き", "part": "部品の分類"},
#   "戻り値": []
# }
def surface_band(f, name, ob, path, widths, m, gap=0.0036, part="trim"):
    # 指定の道すじを 40 点にならし、横 4 列を用意する
    mid = f.V.resample([Vector((x, 0, f.z(z))) for x, z in path], 40)
    rows = [[] for _ in range(4)]
    for i, p in enumerate(mid):
        # 道の向きに直角な方向を求め、その場所の幅 (始め・中・終わり) だけ左右に広げる
        d = (mid[min(i + 1, len(mid) - 1)] - mid[max(i - 1, 0)]).normalized()
        side = Vector((-d.z, 0, d.x))
        w = float(np.interp(i / (len(mid) - 1), (0, 0.5, 1), widths))
        pts = [chest_point(f, ob, p.x + side.x * w * k, p.z + side.z * w * k, gap) for k in (-0.5, -0.17, 0.17, 0.5)]
        # 4 点すべてが表面に取れた所だけ帯に使う
        if all(q is not None for q in pts):
            for row, q in zip(rows, pts):
                row.append(q)
    f.grid(name, rows, m, "torso", 0.0004, loop=False, part=part)


# {
#   "責務": {"surface_panel": "服の面に沿った、左右対称の当て布を張る"},
#   "処理": ["高さごとの半分の幅を補間する", "各点を服の表面へ当てて格子にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "ob": "下の服", "keys": "上から下の (基準の高さ, 半分の幅) の列", "m": "材質", "gap": "浮き"},
#   "戻り値": {"edge": "左の縁を下りて右の縁を上る点列"}
# }
def surface_panel(f, name, ob, keys, m, gap):
    # 補間には高さが小さい順の表が要るので、逆順にする
    zs = [k[0] for k in keys][::-1]
    halves = [k[1] for k in keys][::-1]
    rows = []
    # 上から下へ 25 段。各段の半幅を補間し、横 13 点を左右対称に取る
    for j in range(25):
        z = keys[0][0] + (keys[-1][0] - keys[0][0]) * j / 24
        half = float(np.interp(z, zs, halves))
        rows.append([chest_point(f, ob, half * (i / 6 - 1), f.z(z), gap) for i in range(13)])
    # 布を張り、外周の点列を返す (呼ぶ側の縁取り用)
    f.grid(name, rows, m, "torso", 0.0005, loop=False, part="trim")
    return [r[0] for r in rows] + rows[-1][1:-1] + [r[-1] for r in rows[::-1]]


# ===== 縁に重ねる帯 =====

# {
#   "責務": {"edge_band": "格子の縁に沿って、内側へ幅を持つ平らな帯を重ねる"},
#   "処理": ["縁と内側の列の向きから幅を取る", "胴の軸の外へ少し浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "edge": "縁の点列", "inner": "内側の点列", "width": "幅", "m": "材質", "weights": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def edge_band(f, name, edge, inner, width, m, weights, part, hang):
    # 外側の列と、内側へ width だけ入った列の 2 列を作る。少し外へ出して重なりを防ぐ
    rows = [[], []]
    for a, b in zip(edge, inner):
        out = Vector((a.x, a.y - f.cy, 0)).normalized() * 0.0022
        rows[0].append(a + out)
        rows[1].append(a + (b - a).normalized() * width + out)
    f.grid(name, rows, m, weights, 0.0003, loop=False, part=part, hang=hang)
