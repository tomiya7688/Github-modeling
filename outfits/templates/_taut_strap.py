# 斜めがけかばんの肩ひもと向きを直す部品 (preset_witch / sailor で使う)。ファイル名が _ で始まるので一覧には出ない。
# ひもは引っ張られた革の帯として、胸の谷やくびれに沿わせず張った線にする。
#
# 【このファイルの地図】斜めがけかばんの部品
#   face_front … かばんの向きと大きさを直す (古いひもは消す)
#   taut_strap … 張った革ひもを作り直す。中で呼ぶ順は次のとおり。
#     _under_tree  … ひもを載せる服の当たり判定
#     _strap_edge  … 帯の縁1本 (前と後ろは _taut_half)
#     _clasp       … 根元の留め金
import bpy
from mathutils import Matrix, Vector

import outfit_templates as T


# ===== かばんの向き =====

# {
#   "責務": {"face_front": "腰の横のかばんを斜め前へ向けて少し大きくする"},
#   "処理": ["型の丸ひもを消す", "かばんの部品を本体の中心まわりに回して拡大する", "スカートに食い込まないよう外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "angle": "上から見て回す角度 (ラジアン)", "scale": "拡大率", "out": "外へ出す距離 (m)"},
#   "戻り値": {"bag": "かばん本体"}
# }
def face_front(f, angle=-1.0, scale=1.18, out=0.016):
    # 古いひもを消す
    bpy.data.objects.remove(next(o for o in f.coll.objects if o.name.endswith("bag_strap")))
    # かばんの中心を求め、体の左右どちらにあるかを調べる
    bag = next(o for o in f.coll.objects if o.name == f.prefix + "_bag")
    c = sum((v.co for v in bag.data.vertices), Vector()) / len(bag.data.vertices)
    side = 1 if c.x > 0 else -1
    # 回す向きと、外側へずらす量を決める
    turn = Matrix.Rotation(-side * angle, 3, "Z")
    move = Vector((side * out, out * 0.6, 0))
    # かばんの部品すべてを、中心を軸に回して拡大し、ずらす
    for o in [o for o in f.coll.objects if o.get("part") == "bag"]:
        for v in o.data.vertices:
            v.co = turn @ ((v.co - c) * scale) + c + move
        o.data.update()
    return bag


# ===== 革ひも本体 =====

# {
#   "責務": {"taut_strap": "かばんから反対の肩を越えて背中へ回る、張った平たい革ひもを作る"},
#   "処理": ["下の服の当たり判定を作る", "前と後ろを張った線にする", "肩の上を渡して一枚の帯にする", "根元に金具を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bag": "かばん本体", "rgb": "革の色", "metal": "金具の色", "width": "幅 (m)"},
#   "戻り値": {"strap": "帯のオブジェクト"}
# }
def taut_strap(f, bag, rgb, metal, width=0.019):
    # ひもの付け根はかばんの上端、反対側の肩は x = ±0.066
    co = [v.co for v in bag.data.vertices]
    top = max(v.z for v in co)
    bx = sum(v.x for v in co) / len(co)
    sx = -0.066 if bx > 0 else 0.066
    # 縁を 3 本 (左端、中央、右端) 作り、帯にする
    tree = _under_tree(f)
    rows = [_strap_edge(f, tree, bx + d, sx + d, top) for d in (-width / 2, 0.0, width / 2)]
    strap = f.grid("bag_strap", rows, f.mat(rgb), "torso", 0.0005, loop=False, part="bag")
    # 中央の列を使って、前と後ろに留め金を付ける
    for s in (1, -1):
        _clasp(f, rows[1], s, metal, width)
    return strap


# ===== ひもの通り道 =====

# {
#   "責務": {"_under_tree": "ひもを載せる服の当たり判定を作る"},
#   "処理": ["身頃・襟・袖・腰帯・スカートの面をまとめる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"tree": "当たり判定"}
# }
def _under_tree(f):
    # 身頃、襟、スカートなどと袖を 1 つの当たり判定にまとめる
    verts, polys = [], []
    for o in f.coll.objects:
        if o.get("part") in ("body", "collar", "skirt", "sash", "trim") or "_sleeve" in o.name:
            b = len(verts)
            verts += [v.co.copy() for v in o.data.vertices]
            polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return T.BVHTree.FromPolygons(verts, polys)


# {
#   "責務": {"_taut_half": "かばんから肩までの片側を、張ったひもの線にする"},
#   "処理": ["高さごとに前か後ろから光線を当てる", "出っ張りを結ぶ凸の線にして谷を渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の当たり判定", "s": "1 は前、-1 は後ろ", "bx": "かばん側の左右位置", "sx": "肩側の左右位置", "top": "かばんの上端の高さ"},
#   "戻り値": {"pts": "下から上への点列"}
# }
def _taut_half(f, tree, s, bx, sx, top):
    high, n = f.z(1.350), 60
    # line は (x, z)、depth はその位置の体の奥行き
    line, depth, last = [], [], 0.05
    # かばんから肩の高さまで 60 分割し、前 (s=1) か後ろ (s=-1) から光線を当てる
    for k in range(n + 1):
        t = k / n
        x, z = bx + (sx - bx) * t, top - 0.006 + (high - top) * t
        hit = tree.ray_cast(Vector((x, 0.7 * s, z)), Vector((0, -s, 0)))[0]
        last = max(s * hit.y, 0.0) if hit else last
        # 表面より少し外に置く
        line.append((x, z))
        depth.append(last + 0.0038)
    # へこみを飛ばして、出っ張りだけを結ぶ (ひもを張った状態にする)
    hull = []
    for k, d in enumerate(depth):
        # 直前の点が前後の点を結ぶ線より内側なら取り除く
        while (len(hull) > 1 and (depth[hull[-1]] - depth[hull[-2]]) * (k - hull[-2])
               <= (d - depth[hull[-2]]) * (hull[-1] - hull[-2])):
            hull.pop()
        hull.append(k)
    # 残した点の間は直線で埋める
    pts = []
    for a, b in zip(hull, hull[1:]):
        for k in range(a, b):
            d = depth[a] + (depth[b] - depth[a]) * (k - a) / (b - a)
            pts.append(Vector((line[k][0], s * d, line[k][1])))
    return pts + [Vector((line[n][0], s * depth[n], line[n][1]))]


# {
#   "責務": {"_strap_edge": "帯の片側の縁を、前・肩の上・後ろの順につなぐ"},
#   "処理": ["前後の張った線を作る", "肩の上は真上から当てて渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の当たり判定", "bx": "かばん側の左右位置", "sx": "肩側の左右位置", "top": "かばんの上端の高さ"},
#   "戻り値": {"pts": "点列"}
# }
def _strap_edge(f, tree, bx, sx, top):
    # 前側と後ろ側の線を作る
    front, back = (_taut_half(f, tree, s, bx, sx, top) for s in (1, -1))
    high, over = f.z(1.350), []
    # 肩の上は、前の端から後ろの端まで 23 点を、上からの当たりの高さに置く
    for k in range(1, 24):
        y = front[-1].y + (back[-1].y - front[-1].y) * k / 24
        hit = tree.ray_cast(Vector((sx, y, f.z(1.56))), Vector((0, 0, -1)))[0]
        over.append(Vector((sx, y, hit.z + 0.004 if hit and hit.z > high else high)))
    # 後ろは逆順にしてつなぐと、前から後ろへ一本になる
    return front + over + back[::-1]


# ===== 留め金 =====

# {
#   "責務": {"_clasp": "ひもの根元に留め金の輪を付ける"},
#   "処理": ["端の少し上に小さな四角い輪を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "line": "帯の中央の点列", "s": "1 は前の端、-1 は後ろの端", "rgb": "色", "width": "帯の幅 (m)"},
#   "戻り値": []
# }
def _clasp(f, line, s, rgb, width):
    # 端から 3 点目を中心に、四角い輪を置く
    p = line[2] if s > 0 else line[-3]
    w, h = width * 0.66, 0.008
    ring = [p + Vector((dx * w, s * 0.002, dz * h)) for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    f.tube("bag_clasp", ring, 0.0022, f.mat(rgb, gloss=0.8), "torso", closed=True, seg=6, part="bag")
