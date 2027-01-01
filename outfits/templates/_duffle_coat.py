# ダッフルコートの部品 (身頃、袖、フード、肩あて、留め具、ポケット、袖口のベルト)。
# ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】ダッフルコートの部品
#   身頃   … body が呼び口 (中で _lower_rows、_drape_front、_refine、_body_weights、_cover_skin、_open_hem)
#   飾り用 … Front (身頃の前面に点を置く道具)
#   留め具 … toggles (中で _leather、_cord、_horn)
#   そのほか … pockets、placket、back_seam、shoulder_flaps、hood、sleeves、cuff_straps
import math

import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T

COAT, SHADE, STITCH = (216, 184, 116), (190, 156, 94), (164, 130, 78)
LEATHER, HORN, CORD = (86, 74, 62), (124, 104, 82), (70, 62, 56)
HEM_Z = 0.882                                   # コートの裾 (基準の体の m)


# ===== 身頃の形を作る計算 =====

# {
#   "責務": {"_bump": "中心からの距離で 1 から 0 へ下がる重みを返す"},
#   "処理": ["ガウス関数を計算する"],
#   "引数": {"v": "値", "c": "中心", "w": "広がり"},
#   "戻り値": {"k": "0〜1 の重み"}
# }
def _bump(v, c, w):
    return math.exp(-((v - c) / w) ** 2)


# {
#   "責務": {"_folds": "身頃の布のしわと前合わせの段差を外向きの量で返す"},
#   "処理": ["脇の下の斜めじわ", "腰の曲がりじわ", "裾の波", "上前を重ねる段差を足し合わせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "身頃の点", "th": "胴の軸まわりの角度"},
#   "戻り値": {"d": "外へ出す量 (m)"}
# }
def _folds(f, p, th):
    # 高さ z、横向きの度合い side、前向き front で、しわの場所を決める
    z, side, front = p.z, abs(math.sin(th)), math.cos(th)
    # 胸の脇、腰の脇、胸の下の斜めじわ
    d = 0.0038 * _bump(z, f.z(1.215), 0.035) * side ** 3 * max(0.0, math.sin((z + abs(p.x) * 0.9) * 190))
    d += 0.0042 * _bump(z, f.z(1.075), 0.040) * side ** 2 * max(0.0, math.sin(z * 205 + 2.2 * math.sin(th * 2)))
    d += 0.0028 * _bump(z, f.z(1.135), 0.050) * max(0.0, front) * max(0.0, math.sin((z - abs(p.x) * 0.7) * 150)) * _bump(side, 0.65, 0.25)
    # 裾へ向かって広がる縦の波
    low = T.smooth01((f.z(1.02) - z) / (f.z(1.02) - f.z(HEM_Z)))
    d += 0.0050 * low * max(0.0, math.sin(th * 8 + 1.3))
    # 上前: x が -0.016 より右側を一段持ち上げる
    if front > 0 and z < f.z(1.36):
        d += 0.0016 * T.smooth01((p.x + 0.0100) / 0.004) * (1 - T.smooth01((p.x - 0.030) / 0.055))
    return d


# {
#   "責務": {"_straight": "縦の 1 列の半径を、くびれないまっすぐな落ち方にする"},
#   "処理": ["高さと半径の上側の凸包を取り、その線より内側を持ち上げる"],
#   "引数": {"zs": "高さの列", "col": "半径の列"},
#   "戻り値": {"out": "半径の列"}
# }
def _straight(zs, col):
    # 下から順に点を見て、内側に凹む点を捨てる
    hull = []
    for z, r in zip(zs, col):
        while len(hull) > 1 and ((hull[-1][0] - hull[-2][0]) * (r - hull[-2][1])
                                 - (hull[-1][1] - hull[-2][1]) * (z - hull[-2][0])) >= 0:
            hull.pop()
        hull.append((z, r))
    # 残した点を直線で結び直した半径を返す
    return [T.interp(z, [h[0] for h in hull], [h[1] for h in hull]) for z in zs]


# {
#   "責務": {"_lower_rows": "裾から脇の下までの身頃の輪を作る"},
#   "処理": ["体の断面にゆとりを足す", "上の張り出しから布をまっすぐ下げる", "ならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"R": "高さと角度ごとの半径", "rows": "下から上への輪"}
# }
def _lower_rows(f):
    # 裾から脇の下まで 30 段
    z0, z1, count = f.z(HEM_Z), f.z(1.29), 30
    zs = [z0 + (z1 - z0) * j / (count - 1) for j in range(count)]
    # 下の方は脚も含めて体の断面を測り、少し外に置く
    trees = [f.torso, f.legs[1], f.legs[-1]]
    R = [[r + 0.0070 for r in f.section(trees if z < f.z(1.07) else [f.torso], z, f.cy)] for z in zs]
    # 上から下へ、急にすぼまらないようにする
    for j in range(count - 2, -1, -1):
        drop = 0.10 * (zs[j + 1] - zs[j])
        R[j] = [max(a, b - drop) for a, b in zip(R[j], R[j + 1])]
    # ダッフルは箱形なので、胸から腰へ絞らない (くびれの 8 割を埋める)
    # 縦 1 列ごとにまっすぐにした半径を混ぜる
    cols = [_straight(zs, [R[j][i] for j in range(count)]) for i in range(T.N)]
    R = [[R[j][i] + 0.8 * (cols[i][j] - R[j][i]) for i in range(T.N)] for j in range(count)]
    # 上下の段でならす (内側へは少ししか動かさない)
    for _ in range(6):
        R = [[max(R[j][i] - 0.0015, (R[max(j - 1, 0)][i] + 2 * R[j][i] + R[min(j + 1, count - 1)][i]) / 4)
              for i in range(T.N)] for j in range(count)]
    # 半径を点にする
    rows = [[f.around(z, f.cy, 2 * math.pi * i / T.N, R[j][i]) for i in range(T.N)] for j, z in enumerate(zs)]
    return R, rows


# {
#   "責務": {"_refine": "輪の点数を 2 倍にしてしわを形で付ける"},
#   "処理": ["間の点を滑らかに補間する", "胴の軸から外へしわの量だけ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "row": "一周の点列"},
#   "戻り値": {"out": "2 倍の点数の輪"}
# }
def _refine(f, row):
    n, dense = len(row), []
    # 隣り合う点の間に 1 点足す
    for i in range(n):
        a, b, c, d = (row[(i + k) % n] for k in (-1, 0, 1, 2))
        dense += [b, (b * 9 + c * 9 - a - d) / 16]
    out = []
    # しわの量だけ外へ出す
    for p in dense:
        v = Vector((p.x, p.y - f.cy, 0))
        out.append(p + v.normalized() * _folds(f, p, math.atan2(v.x, v.y)))
    return out


# {
#   "責務": {"_drape_front": "胸の張り出しを出さないよう、前の縦の線をゆるく落とす"},
#   "処理": ["列ごとに高さと半径の凸包を取る", "前側ほど凸包へ近づける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "下から上への身頃の輪"},
#   "戻り値": {"rows": "直した輪"}
# }
def _drape_front(f, rows):
    # 前を向く列ほど強く効かせる
    for i in range(T.N):
        front = max(0.0, math.cos(2 * math.pi * i / T.N)) ** 1.5
        idx = []
        for j, row in enumerate(rows):                 # 高さが増える間だけを対象にする
            if not idx or row[i].z > rows[idx[-1]][i].z + 1e-4:
                idx.append(j)
        # その列をまっすぐな落ち方に寄せる
        zs = [rows[j][i].z for j in idx]
        rad = [math.hypot(rows[j][i].x, rows[j][i].y - f.cy) for j in idx]
        for j, r, h in zip(idx, rad, _straight(zs, rad)):
            if r > 1e-4:
                k = 1 + 0.85 * front * (h - r) / r
                p = rows[j][i]
                rows[j][i] = Vector((p.x * k, f.cy + (p.y - f.cy) * k, p.z))
    return rows


# {
#   "責務": {"_body_weights": "身頃の骨の重みを返す。脇の付け根は肌と同じ重みにする"},
#   "処理": ["胴と脚の重みと、近くの肌の重みを混ぜる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"w": "骨の重み"}
# }
def _body_weights(f, p):
    base = f.skirt_weights(p)
    # 脇の上の方ほど、肌の重みの割合を増やす
    k = T.smooth01((abs(p.x) - 0.050) / 0.035) * T.smooth01((p.z - f.z(1.23)) / 0.05)
    if k <= 0:
        return base
    skin = f.weights_at(p, "all")
    return {n: base.get(n, 0.0) * (1 - k) + skin.get(n, 0.0) * k for n in set(base) | set(skin)}


# ===== 身頃の仕上げと組み立て =====

# {
#   "責務": {"_cover_skin": "脇の前で肌が身頃より外へ出る所を覆う"},
#   "処理": ["脇の付け根の肌の点を集める", "身頃の外側にある深さを求めて周りの布を押し出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃"},
#   "戻り値": []
# }
def _cover_skin(f, ob):
    # 身頃の当たり判定と、頂点ごとの押し出し量を用意する
    me = ob.data
    co = [v.co.copy() for v in me.vertices]
    tree = BVHTree.FromPolygons(co, [list(p.vertices) for p in me.polygons])
    push = [Vector() for _ in co]
    # 脇の前の肌の頂点を調べ、身頃から出そうな量を求める
    for u in (v.co for v in f.body.data.vertices):
        if not (0.060 < abs(u.x) < 0.140 and f.z(1.22) < u.z < f.z(1.36)):
            continue
        loc = tree.find_nearest(u, 0.02)[0]
        if loc is None:
            continue
        out = Vector((u.x, u.y - f.cy, 0)).normalized()
        depth = (u - loc).dot(out) + 0.0085
        if depth <= 0.001:
            continue
        # 近くの身頃の頂点を、距離に応じて外へ押す
        for i, p in enumerate(co):
            d = (p - loc).length
            if d < 0.022:
                want = out * min(depth, 0.012) * min(1.0, (0.022 - d) / 0.012)
                if want.length > push[i].length:
                    push[i] = want
    for v, m in zip(me.vertices, push):
        v.co += m
    me.update()


# {
#   "責務": {"_open_hem": "前合わせの下を本当に切り離して、左右の身頃が分かれる裾にする"},
#   "処理": ["前合わせの列の縦の辺を切る", "裾へ向かって左右へ開く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "身頃"},
#   "戻り値": []
# }
def _open_hem(f, ob):
    top = f.z(0.945)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    # 前の下側で、中心の少し右の縦の線を探して切り離す
    low = [v for v in bm.verts if v.co.z < top and v.co.y > f.cy]
    x0 = min(low, key=lambda v: abs(v.co.x + 0.008)).co.x
    seam = [e for e in bm.edges if all(v.co.z < top and v.co.y > f.cy and abs(v.co.x - x0) < 0.0025 for v in e.verts)]
    bmesh.ops.split_edges(bm, edges=seam)
    # 切り口を左右へ、下ほど広く離す
    for v in bm.verts:
        if v.co.z < top and v.co.y > f.cy and abs(v.co.x - x0) < 0.0025 and v.link_faces:
            side = 1 if sum(p.calc_center_median().x for p in v.link_faces) / len(v.link_faces) > v.co.x else -1
            v.co.x += side * 0.0050 * ((top - v.co.z) / (top - f.z(HEM_Z))) ** 1.5
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"body": "裾から襟ぐりまで継ぎ目のないコートの身頃を作る"},
#   "処理": ["胴の輪と肩の輪を作る", "細かくしてしわを付ける", "裾の縫い目と前の裾の開きと襟ぐりの縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"ob": "身頃"}
# }
def body(f):
    # 身頃の輪を作り、肩と襟ぐりまでつなぐ
    R, rows = _lower_rows(f)
    _, rows = T._shoulder_rows(f, f.cy, f.z(1.29), 0.042, R, 0.0075, rows)
    # 前を落とし、しわを付けて張る
    rows = [_refine(f, r) for r in _drape_front(f, rows)]
    w = lambda p: _body_weights(f, p)
    ob = f.grid("coat_body", rows, f.mat(COAT), w, part="body", hang=True)
    # 組み立て後の共通補正を先にかけ、後で載せる飾りが埋もれないようにする
    T.clear_under(f, [ob])
    _cover_skin(f, ob)
    T.bridge_chest([ob], f.z(1.19), f.z(1.32), f.cy)
    f.tube("coat_hemstitch", [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0004 for p in rows[4]],
           # 肌の覆いと胸の谷の橋渡し
           0.0008, f.mat(STITCH), w, closed=True, part="body", line=0, hang=True)
    _open_hem(f, ob)
    f.tube("coat_neckedge", rows[-1], 0.0022, f.mat(SHADE), "torso", closed=True, part="collar")
    # 裾の縫い目、前の開き、襟ぐりの縁
    return ob


# ===== 前面に飾りを置く道具 =====

# {
#   "責務": {"Front": "身頃の前面に飾りを沿わせる"},
#   "フィールド": {"f": "体型情報 Fit", "tree": "身頃の当たり判定"},
#   "処理": ["当たり判定を作る", "左右位置と高さから表面の外の点を返す"]
# }
class Front:
    # {
    #   "責務": {"__init__": "身頃の当たり判定を作る"},
    #   "処理": ["BVH を作る"],
    #   "引数": {"self": "このインスタンス", "f": "体型情報 Fit", "ob": "身頃"},
    #   "戻り値": []
    # }
    def __init__(self, f, ob):
        self.f = f
        self.tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])

    # {
    #   "責務": {"__call__": "前面の表面から浮かせた点を返す"},
    #   "処理": ["前から光線を当てる", "外れたら近い面を使う"],
    #   "引数": {"self": "このインスタンス", "x": "左右位置", "z": "基準の体の高さ", "gap": "浮き"},
    #   "戻り値": {"p": "点"}
    # }
    def __call__(self, x, z, gap):
        # 前から光線を当て、外れたら一番近い面を使う
        h = self.tree.ray_cast(Vector((x, 0.7, self.f.z(z))), Vector((0, -1, 0)))[0]
        if h is None:
            h = self.tree.find_nearest(Vector((x, 0.2, self.f.z(z))))[0]
        return h + Vector((0, gap, 0))

    # {
    #   "責務": {"w": "飾りのウェイトを身頃と同じにする"},
    #   "処理": ["スカート用の重みを使う"],
    #   "引数": {"self": "このインスタンス", "p": "点"},
    #   "戻り値": {"weights": "骨の重み"}
    # }
    def w(self, p):
        return self.f.skirt_weights(p)


# ===== 留め具とポケット、縫い目 =====

# {
#   "責務": {"_leather": "留め具の根元の三角の革を片側に付ける"},
#   "処理": ["外へ尖る三角を面に沿わせる", "縁を丸める", "縫い目の鋲を打つ"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front", "s": "左右の向き", "z": "基準の体の高さ"},
#   "戻り値": []
# }
def _leather(f, on, s, z):
    # 内側の広い辺から先へ 7 段の三角形
    rows = []
    for k in range(7):
        t = k / 6                              # 0 が内側の広い辺、1 が尖った先
        half = 0.0135 * (1 - t) + 0.0012
        x = s * (0.036 + 0.027 * t)
        rows.append([on(x, z + half * v, 0.0008 + (0.0004 if abs(v) < 0.9 else 0)) for v in (-1, -0.6, 0, 0.6, 1)])
    f.grid("toggle_patch", rows, f.mat(LEATHER), on.w, 0.0006, loop=False, part="strap", hang=True)
    # 縁のひもと、先の留め鋲
    edge = [r[0] for r in rows] + [r[-1] for r in rows[::-1]]
    f.tube("toggle_patchedge", edge, 0.0009, f.mat(CORD), on.w, closed=True, part="strap", line=0.0003, hang=True)
    p = on(s * 0.043, z, 0.0020)
    f.button("toggle_rivet", p, Vector((0, 1, 0)), 0.0030, f.mat(HORN, gloss=0.6), on.w, part="strap", hang=True)


# {
#   "責務": {"_cord": "革から中央へ渡すひもの輪を片側に付ける"},
#   "処理": ["上下 2 本に分かれて中央で閉じる細長い輪を作る"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front", "s": "左右の向き", "z": "基準の体の高さ"},
#   "戻り値": []
# }
def _cord(f, on, s, z):
    loop = []
    # 中央寄りに楕円のひもの輪を置く
    for k in range(20):
        a = 2 * math.pi * k / 20
        x = s * (0.019 + 0.020 * math.cos(a))
        loop.append(on(x, z + 0.0068 * math.sin(a), 0.0026 + 0.0015 * (1 - abs(x) / 0.04)))
    f.tube("toggle_cord", loop, 0.0016, f.mat(CORD), on.w, closed=True, part="strap", line=0.0004, hang=True)


# {
#   "責務": {"_horn": "中央の角形トグルを付ける"},
#   "処理": ["両端が細い反った角を太さを変えながら作る"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front", "z": "基準の体の高さ"},
#   "戻り値": []
# }
def _horn(f, on, z):
    rows = []
    for k in range(13):
        # 両端が細い 13 段の角を作る
        t = k / 12 * 2 - 1
        r = 0.0064 * (1 - 0.72 * t * t) * (1 + 0.10 * math.cos(t * 9))
        c = on(t * 0.0045, z + t * 0.019, 0.0082 - 0.002 * t * t)
        rows.append([c + Vector((math.cos(a) * r, math.sin(a) * r, 0))
                     for a in (2 * math.pi * i / 10 for i in range(10))])
    # 両端を 1 点で閉じる
    for end, r in ((0, rows[0]), (-1, rows[-1])):
        mid = sum(r, Vector()) / len(r)
        rows.insert(0 if end == 0 else len(rows), [mid] * 10)
    f.grid("toggle_horn", rows, f.mat(HORN, gloss=0.7), on.w, 0.0007, part="strap", hang=True)


# {
#   "責務": {"toggles": "角形トグルと紐の留め具を 3 段付ける"},
#   "処理": ["段ごとに左右の革とひも、中央の角を作る"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front"},
#   "戻り値": []
# }
def toggles(f, on):
    # 3 つの高さそれぞれに、左右の革とひも、中央の角を付ける
    for z in (1.252, 1.160, 1.068):
        for s in (1, -1):
            _leather(f, on, s, z)
            _cord(f, on, s, z)
        _horn(f, on, z)


# {
#   "責務": {"pockets": "斜めの箱ポケットの口を左右に付ける"},
#   "処理": ["傾いた帯を面に沿わせて中ほどを膨らませる", "周りに縫い目の縁を通す"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front"},
#   "戻り値": []
# }
def pockets(f, on):
    for s in (1, -1):
        rows = []
        # 斜めに下がる 10 段の帯を作る
        for k in range(10):
            t = k / 9
            x, z = s * (0.082 - 0.016 * t), 0.985 - 0.072 * t + 0.01
            rows.append([on(x + s * dx, z - dx * 0.22 * s * s, g) for dx, g in
                         ((-0.0085, 0.0006), (-0.0065, 0.0014), (0.0, 0.0017), (0.0065, 0.0014), (0.0085, 0.0006))])
        # 布を張り、縫い目の線を付ける
        f.grid("coat_welt", rows, f.mat(COAT), on.w, 0.0006, loop=False, part="body", hang=True)
        edge = [r[1] for r in rows] + [r[-2] for r in rows[::-1]]
        f.tube("coat_weltedge", edge, 0.0011, f.mat(STITCH), on.w, closed=True, part="body", line=0, hang=True)


# {
#   "責務": {"placket": "上前の端に縫い目の線を通す"},
#   "処理": ["段差に沿う線を 2 本通す"],
#   "引数": {"f": "体型情報 Fit", "on": "前面の点を返す Front"},
#   "戻り値": []
# }
def placket(f, on):
    # 太さの違う 2 本の線
    for x, r in ((-0.0080, 0.0011), (-0.0015, 0.0006)):
        pts = [on(x, 0.995 + 0.335 * k / 120, 0.0008) for k in range(121)]
        f.tube("coat_placket", pts, r, f.mat(STITCH), on.w, part="body", line=0, hang=True)


# {
#   "責務": {"back_seam": "背中の中心に左右の身頃を縫い合わせる線を通す"},
#   "処理": ["後ろから面を探して裾まで線を通す"],
#   "引数": {"f": "体型情報 Fit", "on": "身頃の Front"},
#   "戻り値": []
# }
def back_seam(f, on):
    pts = []
    # 裾の少し上から背中の上まで、後ろから光線を当てた点をつなぐ
    for k in range(61):
        z = f.z(HEM_Z + 0.004 + (1.33 - HEM_Z) * k / 60)
        h = on.tree.ray_cast(Vector((0, -0.7, z)), Vector((0, 1, 0)))[0]
        if h is not None:
            pts.append(h + Vector((0, -0.0006, 0)))
    f.tube("coat_backseam", pts, 0.0008, f.mat(STITCH), on.w, part="body", line=0, hang=True)


# ===== 肩あて =====

# {
#   "責務": {"_flap_path": "肩あて布が前の胸から肩を越えて背中へ回る点を返す"},
#   "処理": ["前の下端から肩の上、背中の下端へつなぐ"],
#   "引数": {"f": "体型情報 Fit", "x": "左右位置", "v": "0 が前の下端、1 が背中の下端", "low": "前の下端の高さ (基準の体の m)"},
#   "戻り値": {"p": "布に載せる前の点"}
# }
def _flap_path(f, x, v, low):
    # v は 0 が前の下、1 が背中の下。前、肩の上の弧、後ろの 3 区間
    if v < 0.34:
        return Vector((x, 0.3, f.z(low + (1.345 - low) * v / 0.34)))
    if v > 0.66:
        return Vector((x, -0.3, f.z(1.345 - (1.345 - 1.25) * (v - 0.66) / 0.34)))
    a = math.pi * (v - 0.34) / 0.32
    return Vector((x, f.neck_y + 0.045 * math.cos(a), f.z(1.40)))


# {
#   "責務": {"shoulder_flaps": "両肩のあて布を作る"},
#   "処理": ["身頃と袖の外に沿う格子を作る", "端を内へ折って厚みを出す", "縫い目を通す"],
#   "引数": {"f": "体型情報 Fit", "put": "布の外の点を返す関数"},
#   "戻り値": []
# }
def shoulder_flaps(f, put):
    # 左右それぞれ 33 段、横 11 点の布を身頃に沿わせる
    for s in (1, -1):
        rows = []
        for j in range(33):
            v = j / 32
            row = []
            for i in range(11):
                u = i / 10
                x = s * (0.044 + 0.070 * u)
                low = 1.272 - 0.030 * u + 0.018 * max(0.0, u - 0.8) / 0.2
                gap = 0.0011 if 0 < i < 10 and 0 < j < 32 else 0.0005
                row.append(put(_flap_path(f, x, v, low), gap))
            rows.append(row)
        f.grid("coat_flap", rows, f.mat(COAT), "torso", 0.0009, loop=False, part="collar")
        # 少し内側に一周の縫い目
        ring = [rows[j][1] for j in range(1, 32)] + rows[31][2:9] + [rows[j][9] for j in range(31, 0, -1)] + rows[1][8:1:-1]
        f.tube("coat_flapstitch", ring, 0.0008, f.mat(STITCH), "torso", closed=True, part="collar", line=0)


# ===== フード =====

# {
#   "責務": {"_hood_point": "背中に垂れたフードの表面の点を返す"},
#   "処理": ["首の後ろの縁から下の丸い先へつなぐ", "背中の面から膨らませて中央の縫い目と垂れじわを付ける"],
#   "引数": {"f": "体型情報 Fit", "tree": "身頃の当たり判定", "u": "左右 -1〜1", "t": "上の縁 0 から下の端 1"},
#   "戻り値": {"p": "点"}
# }
def _hood_point(f, tree, u, t):
    # u は左右 -1 から 1、t は 0 が襟ぐり、1 が下端
    a = math.pi + u * 1.75
    top = Vector((math.sin(a) * 0.058, f.neck_y + math.cos(a) * 0.052, f.z(1.405)))
    end = Vector((u * 0.100, top.y, f.z(1.405) - 0.200 * (1 - abs(u) ** 2.4) - 0.018))
    # 上の縁は身頃の襟ぐりに縫い付ける
    loc, nor = tree.find_nearest(top)[:2]
    top = loc + Vector((math.sin(a), math.cos(a), 0.4)).normalized() * 0.0008
    # 上と下を直線で結び、横へ広げる
    p = top.lerp(end, t)
    p.x = top.x + (end.x - top.x) * t + u * 0.034 * math.sin(math.pi * t)
    # 中ほどほど後ろへ膨らませ、中央の溝としわを足す
    puff = math.sin(math.pi * min(t * 0.92 + 0.04, 1.0)) ** 0.6 * (1 - u * u)
    gap = 0.005 + 0.046 * puff - 0.012 * puff * _bump(u, 0.0, 0.10)
    gap += 0.008 * puff * math.sin(u * 7 + t * 5) * math.sin(math.pi * t)
    # 背中の身頃より後ろになるようにする
    h = tree.ray_cast(Vector((p.x, -0.7, p.z)), Vector((0, 1, 0)))[0]
    if h is not None:
        k = T.smooth01(t / 0.35)
        p.y = min(p.y, h.y - gap) * k + min(p.y, h.y - gap * 0.5) * (1 - k)
    return p


# {
#   "責務": {"hood": "背中に垂れる厚みのあるフードを作る"},
#   "処理": ["膨らんだ面を作る", "顔まわりの縁を折り返す", "中央の縫い目を通す"],
#   "引数": {"f": "体型情報 Fit", "on": "身頃の Front"},
#   "戻り値": []
# }
def hood(f, on):
    # 点を並べて布を張る
    rows = [[_hood_point(f, on.tree, i / 16 - 1, j / 18) for i in range(33)] for j in range(19)]
    f.grid("coat_hood", rows, f.mat(COAT), "torso", 0.0009, loop=False, part="hood")
    # 外周の縁、下の縫い目、中央の縫い目
    edge = [r[0] for r in rows[::-1]] + rows[0][1:-1] + [r[-1] for r in rows]
    f.tube("coat_hoodedge", edge, 0.0046, f.mat(SHADE), "torso", part="hood")
    f.tube("coat_hoodhem", rows[-1], 0.0022, f.mat(STITCH), "torso", part="hood", line=0.0006)
    f.tube("coat_hoodseam", [r[16] + Vector((0, -0.0006, 0)) for r in rows], 0.0012, f.mat(STITCH), "torso",
           part="hood", line=0)


# ===== 袖と袖口のベルト =====

# {
#   "責務": {"sleeves": "しわを形で付けた両袖を作る"},
#   "処理": ["単色の布で袖を作る"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def sleeves(f):
    # 左右の袖は共通の _sleeve で作る
    for s in (1, -1):
        T._sleeve(f, s, 1.0, 0.0055, 0.015, 0.0, "coat", f.mat(COAT), None, COAT, False, None, None)

# 袖の当たり判定と、指定位置の中心を求める

# {
#   "責務": {"_arm_ring": "袖の指定位置の一周を角度つきで返す"},
#   "処理": ["近い頂点を角度順にする", "角度から半径を引く関数を作る"],
#   "引数": {"f": "体型情報 Fit", "side": "R か L", "x": "左右位置 (m)"},
#   "戻り値": {"at": "(左右位置, 角度, 浮き) から点を返す関数"}
# }
def _arm_ring(f, side, x):
    ob = next(o for o in f.coll.objects if "coat_sleeve" in o.name and o.get("part") == "sleeve_" + side)
    tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    near = [v.co for v in ob.data.vertices if abs(abs(v.co.x) - x) < 0.012]
    c = sum(near, Vector()) / len(near)

    # {
    #   "責務": {"at": "袖の軸まわりの角度の表面の外の点を返す"},
    #   "処理": ["外から軸へ光線を当てる"],
    #   "引数": {"px": "左右位置 (m)", "a": "上 0 から前への角度", "gap": "浮き"},
    #   "戻り値": {"p": "点"}
    # }
    def at(px, a, gap):
        # 角度 a の向きの外から光線を当てる
        s = 1 if side == "R" else -1
        d = Vector((0, math.sin(a), math.cos(a)))
        o = Vector((s * px, c.y, c.z))
        h = tree.ray_cast(o + d * 0.2, -d, 0.2)[0]
        return (h if h else o + d * 0.035) + d * gap

    return at


# {
#   "責務": {"cuff_straps": "袖口の手前のベルトとボタンを両腕に付ける"},
#   "処理": ["袖を一周する帯を巻く", "外側に先の尖ったつまみを重ねる", "ボタンを打つ"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def cuff_straps(f):
    # 袖口の手前にベルトを一周
    for side in ("R", "L"):
        x = f.x(0.470)
        at = _arm_ring(f, side, x)
        band = [[at(x + dx, 2 * math.pi * i / 40, g) for i in range(40)]
                for dx, g in ((-0.010, 0.0004), (-0.008, 0.0010), (0.008, 0.0010), (0.010, 0.0004))]
        f.grid("coat_strap", band, f.mat(COAT), "arm", 0.0006, part="cuff_" + side)
        # ベルトの上に重ねる舌状の帯。先を細くする
        rows = []
        for k in range(9):
            t = k / 8
            a = -1.0 + 1.55 * t
            half = 0.012 if t < 0.75 else 0.012 * (1 - (t - 0.75) / 0.25) + 0.001
            rows.append([at(x + half * v, a, 0.0022 if abs(v) < 0.9 else 0.0014) for v in (-1, -0.7, 0, 0.7, 1)])
        f.grid("coat_tab", rows, f.mat(COAT), "arm", 0.0008, loop=False, part="cuff_" + side)
        edge = [r[1] for r in rows] + [r[-2] for r in rows[::-1]]
        f.tube("coat_tabstitch", edge, 0.0007, f.mat(STITCH), "arm", closed=True, part="cuff_" + side, line=0)
        # その上にボタン
        a = 0.22
        p = at(x, a, 0.0030)
        f.button("coat_tabbtn", p, Vector((0, math.sin(a), math.cos(a))), 0.0062, f.mat(SHADE, gloss=0.5), "arm")
