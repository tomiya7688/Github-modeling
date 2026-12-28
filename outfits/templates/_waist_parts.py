# 腰まわりと結びリボンの部品: 体に沿う帯、ふくらんで帯にかぶさる身頃の裾、縁取りのあるリボン。
"""preset_ribbon_blouse.py と preset_gothic_cape.py が使う部品。衣装の一覧には出ない。高さは基準の体の m。"""
import math
import os
import sys

from mathutils import Vector

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P


# {
#   "責務": {"body_ring": "指定の高さで、身頃とスカートの両方より外を通る一周の輪を返す"},
#   "処理": ["身頃の断面を測る", "スカートの高さならスカートより外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z": "基準の体の高さ", "gap": "身頃からの浮き", "bell": "スカートの輪の関数か None", "span": "(スカートの上端, 裾) の高さ"},
#   "戻り値": {"ring": "正面から左回りの点列"}
# }
def body_ring(f, z, gap, bell=None, span=(1.055, 0.72)):
    pts, outs = P.C.ring_on(f, P.objs(f, "body"), f.z(z), gap, n=P.N)
    if bell is None or z > span[0]:
        return pts
    skirt = bell((span[0] - z) / (span[0] - span[1]))[0]
    axis = Vector((0, f.cy, f.z(z)))
    out = []
    for p, q, d in zip(pts, skirt, outs):
        r = max((p - axis).to_2d().length, (q - axis).to_2d().length + 0.005)
        out.append(axis + d * r)
    return out


# {
#   "責務": {"belt_rows": "帯の下端から上端までの輪の並びを作る"},
#   "処理": ["高さを等分して輪を測る", "輪の細かい凹凸をならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z0": "下端", "z1": "上端", "gap": "浮き", "bell": "スカートの輪の関数か None", "n": "段の数"},
#   "戻り値": {"rows": "下から上の輪"}
# }
def belt_rows(f, z0, z1, gap, bell=None, n=6):
    return [P.W.smooth_points(body_ring(f, z0 + (z1 - z0) * j / n, gap, bell), 4, closed=True)
            for j in range(n + 1)]


# {
#   "責務": {"blouson": "帯の上へふくらんでかぶさる、ギャザーの寄った身頃の裾を作る"},
#   "処理": ["下ほど外へふくらませる", "縦のひだで半径と高さを揺らす", "下端は帯の内側へ戻す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z0": "下端", "z1": "上端", "bulge": "ふくらみ", "m": "材質"},
#   "戻り値": []
# }
def blouson(f, name, z0, z1, bulge, m):
    rows = []
    for j in range(13):
        s = j / 12
        ring = body_ring(f, z1 + (z0 - z1) * s, 0.0048)
        swell = math.sin(math.pi / 2 * min(s / 0.72, 1.0)) - 0.9 * max(s - 0.72, 0.0) / 0.28
        row = []
        for i, p in enumerate(ring):
            a = 2 * math.pi * i / len(ring)
            fold = math.sin(24 * a + 1.6 * math.sin(3 * a))
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            r = bulge * swell * (1 + 0.14 * math.sin(2 * a + 0.7)) + 0.0032 * fold * math.sin(math.pi * s * 0.85)
            row.append(p + out * r + Vector((0, 0, -0.005 * fold * swell * s)))
        rows.append(row)
    f.grid(name, rows, m, "torso", 0.0008, part="body")


# {
#   "責務": {"side_band": "帯の上に、脇の縫い目から背中を回る結びひもを重ねる"},
#   "処理": ["脇から反対の脇までの範囲だけを張る", "上下の縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z0": "下端", "z1": "上端", "gap": "浮き", "m": "材質", "edge": "縁の色", "start": "正面から数えた始まりの角度の割合"},
#   "戻り値": {"rows": "下から上の列"}
# }
def side_band(f, z0, z1, gap, m, edge, start=0.21):
    a, b = int(P.N * start), int(P.N * (1 - start))
    rows = [r[a:b + 1] for r in belt_rows(f, z0, z1, gap, n=4)]
    f.grid("tieband", rows, m, "torso", 0.0008, loop=False, part="sash")
    for r in (rows[0], rows[-1]):
        P.trim(f, "tieband_edge", r, 0.0015, edge, part="sash")
    return rows


# {
#   "責務": {"ribbon_loop": "結び目で寄せたひだと縁の筋を持つ、リボンの輪を片側作る"},
#   "処理": ["手前と奥の面を一周させる", "結び目から広がるひだを彫る", "指定の位置へ筋を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "put": "座標の関数", "s": "左右", "size": "輪の長さ", "m": "材質", "w": "ウェイト", "lines": "(幅の中の位置 -1..1, 色) の列", "part": "部品の分類"},
#   "戻り値": []
# }
def ribbon_loop(f, name, put, s, size, m, w, lines, part):
    rows = []
    for j in range(37):
        a = 2 * math.pi * j / 36
        u = (1 - math.cos(a)) / 2
        half = size * (0.09 + 0.25 * math.sin(math.pi / 2 * min(u * 1.2, 1.0)) ** 1.2) * (1 - 0.12 * u ** 8)
        depth = size * 0.17 * math.sin(a) * math.sin(math.pi * min(u * 0.9 + 0.05, 1.0)) ** 0.5
        row = []
        for i in range(17):
            v = i / 8 - 1
            fold = size * 0.075 * math.cos(v * 7.6) * (1 - u) ** 0.7 * min(u * 8, 1.0)
            tip = size * 0.07 * (1 - v * v) * u ** 6
            row.append(put(s * (size * u + tip), v * half + size * (0.20 * u - 0.05 * u ** 3),
                           depth + fold + size * 0.07))
        rows.append(row)
    f.grid(name, rows, m, w, 0.0008, loop=False, part=part, hang=part != "collar")
    for v, rgb in lines:
        i = int(round((v + 1) * 8))
        path = [r[i] + (put(0, 0, 0.0014) - put(0, 0, 0)) for r in rows[1:19]]
        P.trim(f, name + "_line", path, size * 0.028, rgb, w, part=part, hang=part != "collar")


# {
#   "責務": {"ribbon_tails": "縁の筋と先のレースを持つ垂れを2本作る"},
#   "処理": ["先割れの帯を作る", "両端の近くに筋を通す", "先にレースを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "put": "座標の関数", "size": "輪の長さ", "length": "垂れの長さ", "m": "材質", "w": "ウェイト", "tree": "下の服の BVH 木", "edge": "筋の色か None", "lace": "先のレースの色か None", "part": "部品の分類"},
#   "戻り値": []
# }
def ribbon_tails(f, name, put, size, length, m, w, tree, edge, lace, part):
    hang = part != "collar"
    front = put(0, 0, 1) - put(0, 0, 0)
    for s in (1, -1):
        rows = P.bow_tail(f, name, put, s, size, length, m, w, tree, part, hang)
        if edge:
            for i in (1, 7):
                path = [r[i] + front * 0.0016 for r in rows]
                P.trim(f, name + "_edge", path, min(size * 0.05, 0.0028), edge, w, part=part, hang=hang)
        if lace:
            end = rows[-1]
            f.frill(name + "_lace", end, [Vector((0, 0, -1))] * len(end), [front] * len(end), size * 0.16, None, w,
                    closed=False, pleats=7, part=part, hang=hang, lace=lace)


# {
#   "責務": {"ribbon": "ひだのある輪2つと垂れと結び目のリボンを作る"},
#   "処理": ["左右の輪", "垂れ", "結び目"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "結び目の位置", "normal": "正面の向き", "size": "輪の長さ", "m": "材質", "w": "ウェイト", "tail": "垂れの長さ", "tree": "垂れを外へ出す相手", "lines": "輪の筋", "edge": "垂れの筋の色", "lace": "垂れの先のレースの色", "part": "部品の分類"},
#   "戻り値": []
# }
def ribbon(f, name, c, normal, size, m, w="torso", tail=0.0, tree=None, lines=(), edge=None, lace=None, part="sash"):
    put = P.place(c, normal)
    for s in (1, -1):
        ribbon_loop(f, name + "_loop", put, s, size, m, w, lines, part)
    if tail:
        ribbon_tails(f, name + "_tail", put, size, tail, m, w, tree, edge, lace, part)
    P.bow_knot(f, name, put, size, m, w, part, part != "collar")
