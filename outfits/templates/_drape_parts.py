# クラシックメイドと星月ドレスで使う、ひだの陰影を塗った布と、面に沿う帯の部品。
"""preset_*.py が使う部品。衣装の一覧には出ない (ファイル名が _ で始まる)。"""
import math

import bpy
import numpy as np
from mathutils import Vector

import outfit_templates as T


# {
#   "責務": {"tone_image": "ひだの明暗の分布を、アニメ塗りの3色の画像にする"},
#   "処理": ["分布を画像の大きさへ補間する", "境目を少しぼかして陰色と明色を混ぜる", "画像を作って詰める"],
#   "引数": {"name": "画像の名前", "base": "地の色", "shade": "谷の色", "light": "山の色", "field": "行が格子の上下、列が横の -1..1 の配列"},
#   "戻り値": {"img": "画像"}
# }
def tone_image(name, base, shade, light, field):
    W, H = 1024, 256
    k, n = field.shape
    wide = np.array([np.interp(np.linspace(0, 1, W), np.linspace(0, 1, n), r) for r in field])
    a = np.array([np.interp(np.linspace(0, 1, H), np.linspace(0, 1, k), c) for c in wide.T]).T
    col = np.ones((H, W, 4), np.float32)
    col[..., :3] = np.array(base, np.float32) / 255
    for rgb, amount in ((shade, np.clip((-a - 0.15) / 0.25, 0, 1)), (light, np.clip((a - 0.45) / 0.25, 0, 1))):
        col[..., :3] += amount[..., None] * (np.array(rgb, np.float32) / 255 - col[..., :3])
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
    full = f.prefix + "_tone_" + name
    img = tone_image(full, *colors, field)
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
    return 2 * abs(math.sin(ph / 2)) ** 0.7 - 1


# {
#   "責務": {"chest_point": "胸の谷に沈まない、身頃の前面の点を返す"},
#   "処理": ["その位置の表面を測る", "胸の高さの中央寄りでは左右の山を結んだ線より奥へ入れない"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃", "x": "左右位置", "z": "この体の高さ", "gap": "浮き"},
#   "戻り値": {"point": "表面の点 (当たらなければ None)"}
# }
def chest_point(f, ob, x, z, gap):
    p = f.surface(ob, x, z, gap=gap)
    side = 0.042
    if p is None or abs(x) >= side or not f.z(1.19) < z < f.z(1.345):
        return p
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
    mid = f.V.resample([Vector((x, 0, f.z(z))) for x, z in path], 40)
    rows = [[] for _ in range(4)]
    for i, p in enumerate(mid):
        d = (mid[min(i + 1, len(mid) - 1)] - mid[max(i - 1, 0)]).normalized()
        side = Vector((-d.z, 0, d.x))
        w = float(np.interp(i / (len(mid) - 1), (0, 0.5, 1), widths))
        pts = [chest_point(f, ob, p.x + side.x * w * k, p.z + side.z * w * k, gap) for k in (-0.5, -0.17, 0.17, 0.5)]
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
    zs = [k[0] for k in keys][::-1]
    halves = [k[1] for k in keys][::-1]
    rows = []
    for j in range(25):
        z = keys[0][0] + (keys[-1][0] - keys[0][0]) * j / 24
        half = float(np.interp(z, zs, halves))
        rows.append([chest_point(f, ob, half * (i / 6 - 1), f.z(z), gap) for i in range(13)])
    f.grid(name, rows, m, "torso", 0.0005, loop=False, part="trim")
    return [r[0] for r in rows] + rows[-1][1:-1] + [r[-1] for r in rows[::-1]]


# {
#   "責務": {"edge_band": "格子の縁に沿って、内側へ幅を持つ平らな帯を重ねる"},
#   "処理": ["縁と内側の列の向きから幅を取る", "胴の軸の外へ少し浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "edge": "縁の点列", "inner": "内側の点列", "width": "幅", "m": "材質", "weights": "ウェイト", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def edge_band(f, name, edge, inner, width, m, weights, part, hang):
    rows = [[], []]
    for a, b in zip(edge, inner):
        out = Vector((a.x, a.y - f.cy, 0)).normalized() * 0.0022
        rows[0].append(a + out)
        rows[1].append(a + (b - a).normalized() * width + out)
    f.grid(name, rows, m, weights, 0.0003, loop=False, part=part, hang=hang)
