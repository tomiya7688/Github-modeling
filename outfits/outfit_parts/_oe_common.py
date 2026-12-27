# 部品ファイルが共通で使う小さな道具。
# 部品の定義の作り方、下の服の参照、面に沿う平たい形と管。
import math

from mathutils import Vector

import outfit_templates as T

# 点で置く部品の既定の置き場所 (基準の体の寸法。outfit_place の記録と同じ形)
CHEST = {"target": "body", "ref": [0.05, 0.14, 1.22], "normal": [0.0, 1.0, 0.1]}
WAIST = {"target": "body", "ref": [0.0, 0.14, 1.05], "normal": [0.0, 1.0, 0.0]}
SKIRT = {"target": "body", "ref": [0.05, 0.16, 0.88], "normal": [0.0, 1.0, 0.0]}
HAIR = {"target": "head", "ref": [-0.07, 0.09, 0.14], "normal": [-0.55, 0.75, 0.35]}


# {
#   "責務": {"part": "部品の定義の辞書を作る"},
#   "処理": ["指定をまとめる"],
#   "引数": {"key": "キー", "name": "表示名", "category": "分類", "build": "作る関数", "kind": "body / point / edge", "params": "{名前: (表示名, 既定, 最小, 最大)}", "extra": "color, anchor, keep, conform, after など"},
#   "戻り値": {"part": "定義"}
# }
def part(key, name, category, build, kind="body", params=None, **extra):
    return dict(key=key, name=name, category=category, build=build, kind=kind, params=params or {}, **extra)


# {
#   "責務": {"cloth_of": "下にある服のオブジェクトを返す (無ければ体)"},
#   "処理": ["衣装本体のコレクションから分類で選ぶ"],
#   "引数": {"c": "部品の情報", "parts": "分類の列"},
#   "戻り値": {"objs": "オブジェクトの列"}
# }
def cloth_of(c, parts=("body", "skirt", "hem", "apron", "sash")):
    objs = [o for o in c.base.coll.objects if o.type == "MESH" and o.get("part") in parts and not o.get("oe_point")]
    return objs or [c.base.body]


# {
#   "責務": {"sheet": "点の格子を単色の布にする"},
#   "処理": ["格子を面にする"],
#   "引数": {"c": "部品の情報", "name": "名前", "rows": "点の格子", "rgb": "色", "part": "分類", "loop": "輪を閉じるか", "gloss": "つや", "line": "輪郭線", "weights": "ウェイト"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def sheet(c, name, rows, rgb, part="other", loop=False, gloss=0.0, line=0.0006, weights="torso"):
    return c.f.grid(name, rows, c.f.mat(rgb, gloss=gloss), weights, line, loop=loop, part=part)


# {
#   "責務": {"flat": "輪郭の形を面に沿う平たい (または盛り上がった) 部品にする"},
#   "処理": ["輪郭を中心へ縮めた輪を重ねる", "置き場所の局所座標で作る"],
#   "引数": {"c": "部品の情報", "name": "名前", "outline": "(x, y) の輪郭 (m)", "rgb": "色", "lift": "浮き (m)", "dome": "中央の盛り上がり (m)", "centre": "形の中心 (x, y)", "line": "輪郭線", "gloss": "つや"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def flat(c, name, outline, rgb, lift=0.0008, dome=0.0, centre=(0.0, 0.0), line=0.0005, gloss=0.0):
    cx, cy = centre
    rows = [[(cx + (x - cx) * t, cy + (y - cy) * t, lift + dome * (1 - t * t)) for x, y in outline]
            for t in (1.0, 0.82, 0.6, 0.38, 0.18, 0.02)]
    return sheet(c, name, c.place.rows(rows), rgb, loop=True, gloss=gloss, line=line)


# {
#   "責務": {"ellipse": "楕円の輪郭を返す"},
#   "処理": ["角度を等分する"],
#   "引数": {"cx": "中心 x", "cy": "中心 y", "rx": "横半径", "ry": "縦半径", "n": "点数"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def ellipse(cx, cy, rx, ry, n=28):
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in (2 * math.pi * i / n for i in range(n))]


# {
#   "責務": {"heart_outline": "ハートの輪郭を返す"},
#   "処理": ["媒介変数の式で描く"],
#   "引数": {"r": "半分の幅 (m)"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def heart_outline(r):
    out = []
    for i in range(40):
        t = 2 * math.pi * i / 40
        y = (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2.5) / 17
        out.append((r * 16 * math.sin(t) ** 3 / 17, r * y))
    return out


# {
#   "責務": {"star_outline": "星の輪郭を返す"},
#   "処理": ["尖りと谷を交互に並べる (辺の間に点を足す)"],
#   "引数": {"r": "半径 (m)", "inner": "谷の割合"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def star_outline(r, inner=0.46):
    tips = [(r * (1 if i % 2 == 0 else inner) * math.sin(math.pi * i / 5),
             r * (1 if i % 2 == 0 else inner) * math.cos(math.pi * i / 5)) for i in range(10)]
    return [(a[0] + (b[0] - a[0]) * k / 3, a[1] + (b[1] - a[1]) * k / 3)
            for a, b in zip(tips, tips[1:] + tips[:1]) for k in range(3)]


# {
#   "責務": {"tube_uv": "局所座標の点列に沿った管を作る"},
#   "処理": ["点を細かくして面に沿わせる"],
#   "引数": {"c": "部品の情報", "name": "名前", "pts": "(u, v, w) の列", "r": "太さ", "rgb": "色", "n": "区間の分割数"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def tube_uv(c, name, pts, r, rgb, n=10):
    path = []
    for a, b in zip(pts, pts[1:]):
        path += [c.place.put(*(a[k] + (b[k] - a[k]) * i / n for k in range(3))) for i in range(n)]
    path.append(c.place.put(*pts[-1]))
    return c.f.tube(name, path, r, c.f.mat(rgb), "torso", line=0.0003)
