# 下着の形。上端と下端の高さを、位置 (中央・内側・外側・脇) と前後で別々の数値にする。
# 数値はすべて型の json にあり、このファイルは制限を持たない。
#
# ===== このファイルの地図 =====
# values_of: 設定から、1つの端の4点の高さを出す
# curve: 4点の間を直線でつないで、任意の左右位置の高さを出す
# cut: 体の複製の BMesh を、その曲線の形に切る
import bmesh
import numpy as np

# 左右の位置の名前。中央から脇へ向かう順
POINTS = ("中央", "内側", "外側", "脇")
SIDES = ("前", "後ろ")


# {
#   "責務": {"values_of": "1つの端の4点の高さを返す"},
#   "処理": ["設定の前後ぶんを POINTS の順に並べる"],
#   "引数": {"item": "設定の本体の1品", "edge": "上端か下端", "side": "前か後ろ"},
#   "戻り値": {"values": "POINTS の順の高さ4つ"}
# }
def values_of(item, edge, side):
    return [float(item[edge][side][p]) for p in POINTS]


# {
#   "責務": {"curve": "左右の位置に対する高さを返す"},
#   "処理": ["4点の間を直線でつなぐ (脇より外は脇の高さ)"],
#   "引数": {"xs": "4点の左右距離", "values": "4点の高さ", "x": "左右の位置"},
#   "戻り値": {"z": "高さ"}
# }
def curve(xs, values, x):
    return float(np.interp(abs(x), xs, values))


# {
#   "責務": {"cut": "肌の面を下着の形に切り抜く"},
#   "処理": ["肌以外を消す", "前後と左右の区切りで面を分ける", "区画ごとに斜めの平面で切る", "範囲外を消す"],
#   "引数": {"bm": "体の複製の BMesh", "skin": "肌の材質番号", "xs": "4点の左右距離", "edges": "(端, 前後) → 4点の高さ", "xmax": "左右の範囲", "bisect": "平面で切る関数"},
#   "戻り値": []
# }
def cut(bm, skin, xs, edges, xmax, bisect):
    # 髪や服の材質の面は要らないので、肌の面だけを残す
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in skin])
    top = max(max(edges["上端", s]) for s in SIDES)
    bottom = min(min(edges["下端", s]) for s in SIDES)
    # 前後の境目は、下着の高さにある体の奥行きの真ん中
    ys = [v.co.y for v in bm.verts if bottom <= v.co.z <= top and abs(v.co.x) <= xmax]
    cy = (min(ys) + max(ys)) / 2
    # 曲線が折れる位置と左右の端で、面を縦に分けておく
    bisect(bm, (0, cy, 0), (0, 1, 0))
    for x in (0.0,) + tuple(xs[1:]) + (xmax,):
        for sx in (1, -1):
            bisect(bm, (sx * x, 0, 0), (1, 0, 0))

    # 区画 (前後・左右・区間) ごとに、その区間の傾きの平面で上端と下端を切る
    bounds = list(xs) + [max(xmax, xs[-1]) + 1.0]
    for side in SIDES:
        for sx in (1, -1):
            for i in range(len(bounds) - 1):
                a, b = bounds[i], bounds[i + 1]
                for edge in ("上端", "下端"):
                    za = curve(xs, edges[edge, side], a)
                    slope = (curve(xs, edges[edge, side], min(b, xs[-1])) - za) / (min(b, xs[-1]) - a) \
                        if a < xs[-1] else 0.0
                    # 面は切るたびに増えるので、区画に入る面を毎回選び直す
                    faces = [f for f in bm.faces
                             if _cell(f.calc_center_median(), cy) == (side, sx) and
                             a <= abs(f.calc_center_median().x) <= b]
                    if faces:
                        bisect(bm, (sx * a, 0, za), (-sx * slope, 0, 1), faces)

    # {
    #   "責務": {"outside": "面が下着の範囲外かを判定する"},
    #   "処理": ["面の中心をその位置の上端と下端に比べる"],
    #   "引数": {"f": "面"},
    #   "戻り値": {"outside": "範囲外なら True"}
    # }
    def outside(f):
        c = f.calc_center_median()
        side = _cell(c, cy)[0]
        low = curve(xs, edges["下端", side], c.x)
        high = curve(xs, edges["上端", side], c.x)
        return not (low <= c.z <= high) or abs(c.x) > xmax

    # 切り口が元の頂点のすぐそばを通ると極小の面ができ、法線が乱れて模様が出る。近い頂点はまとめる
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
    # 範囲外の面を消した後、どの面にも使われない頂点も消す
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if outside(f)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])


# {
#   "責務": {"_cell": "点が前後と左右のどちらにあるかを返す"},
#   "処理": ["奥行きと左右の符号を見る (体は +Y が前)"],
#   "引数": {"c": "点", "cy": "前後の境目"},
#   "戻り値": {"cell": "(前か後ろ, 左右の符号)"}
# }
def _cell(c, cy):
    return ("前" if c.y >= cy else "後ろ"), (1 if c.x >= 0 else -1)
