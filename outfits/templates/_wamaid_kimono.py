# 和服の構造: うなじから帯の下まで1本でつながる衿、縫い目、身八つ口、袂、腰紐、エプロンの紐。
"""wamaid_pink.py が使う部品。どれも厚みを付けない1枚の面。衣装の一覧には出ない (ファイル名が _ で始まる)。"""
#
# 【このファイルの地図】和服の構造の部品
#   道具   … ring_on、on_front、neckline_ring
#   衿     … kimono_collar が呼び口。中で呼ぶ順に
#            collar_path → across_dirs → band_base (smooth_envelope) → collar_gaps → band_sheet → open_neck
#   縫い目 … back_seams、side_openings (身八つ口)
#   袖と紐 … tamoto_end、koshi_himo、apron_strings (中で apron_string_path、flat_ribbon、string_bow)
#   C は _wamaid_cloth.py。
import math

import bmesh
import bpy
from mathutils import Vector

import _wamaid_cloth as C
import outfit_templates as T


# ===== 点を測る道具 =====

# {
#   "責務": {"ring_on": "服の表面を高さ z で一周する点列を求める"},
#   "処理": ["対象の面をまとめて当たり判定を作る", "中心から外へ光線を当てる", "外れた向きは直前の距離を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "対象オブジェクトの列", "z": "この体での高さ", "gap": "浮かせる距離", "n": "分割数"},
#   "戻り値": ["点の一覧", "外向きの一覧"]
# }
def ring_on(f, obs, z, gap, n=96):
    tree = C.surface_tree(obs)
    center = Vector((0, f.cy, z))
    outs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    # 方向ごとに光線で距離を測る。外れたら直前の距離を使う
    last, points = 0.12, []
    for d in outs:
        last = f._ray(tree, center, d, 0.6) or last
        points.append(center + d * (last + gap))
    return points, outs


# {
#   "責務": {"on_front": "身頃の前面の点を返す (襟ぐりより上なら当たる高さまで下げる)"},
#   "処理": ["前から面を探す", "外れたら少しずつ下げて探し直す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "x": "左右の位置", "z": "高さ"},
#   "戻り値": {"point": "座標"}
# }
def on_front(f, top, x, z):
    # 当たるまで 3mm ずつ下げて探す
    for i in range(40):
        p = f.surface(top, x, z - 0.003 * i, gap=0.0)
        if p:
            return p
    raise ValueError("身頃の前面が見つかりません x=%.3f z=%.3f" % (x, z))


# {
#   "責務": {"neckline_ring": "身頃の襟ぐりの点を首のまわりの角度順に返す"},
#   "処理": ["1つの面にしか使われない辺のうち首の高さのものを集める", "首の軸まわりの角度で並べる", "凹凸をならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": {"ring": "点の一覧 (うなじ → 左 → 前 → 右 → うなじ)"}
# }
def neckline_ring(f, top):
    # 1 枚の面にしか属さない辺が、開いている縁
    count = {}
    for p in top.data.polygons:
        for key in p.edge_keys:
            count[key] = count.get(key, 0) + 1
    # 首に近い高い所の点だけ残し、角度順に並べてならす
    ids = {i for key, n in count.items() if n == 1 for i in key}
    ring = [top.data.vertices[i].co.copy() for i in ids]
    ring = [p for p in ring if p.z > f.z(1.30) and abs(p.x) < 0.09]
    ring.sort(key=lambda p: math.atan2(p.x, p.y - f.neck_y))
    return C.smooth_points(ring, 60, closed=True)


# ===== 衿 =====

# {
#   "責務": {"collar_path": "右の帯下 → うなじ → 左の帯下 とつながる衿の道を返す"},
#   "処理": ["襟ぐりの後ろ半分を取る", "両端から反対側の帯の下へ向かう前の道を足す", "等間隔にしてならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": ["道全体", "右の前側の道", "左の前側の道", "うなじ側の始まりと終わりの位置 (0〜1)"]
# }
def collar_path(f, top, cfg):
    c = cfg["collar"]
    ring = neckline_ring(f, top)
    angle = lambda p: math.atan2(p.x, p.y - f.neck_y)
    # 左右の衿が下り始める点と、その間の首の後ろ側
    front = [p for p in ring if p.y > f.neck_y]
    starts = {s: min(front, key=lambda p: abs(p.x - s * c["neck_x"])) for s in (1, -1)}
    back = [p for p in ring if angle(p) > angle(starts[1])] + [p for p in ring if angle(p) < angle(starts[-1])]
    # 左右それぞれ、胸の前を斜めに下りる 25 点
    downs = {}
    for s in (1, -1):
        start, down = starts[s], []
        for t in (i / 24 for i in range(25)):
            x = start.x + (s * c["end_x"] - start.x) * t
            down.append(on_front(f, top, x, start.z - 0.004 - (start.z - 0.004 - f.z(c["low_z"])) * t))
        downs[s] = down
    # 右の下 → うなじ → 左の下 の順につなぎ、首の後ろの区間の割合も返す
    parts = [downs[1][::-1], back, downs[-1]]
    lengths = [sum((b - a).length for a, b in zip(p, p[1:])) for p in parts]
    total = sum(lengths)
    path = C.smooth_points(f.V.resample(parts[0] + parts[1] + parts[2], 220), 12)
    return path, downs[1], downs[-1], (lengths[0] / total, (lengths[0] + lengths[1]) / total)


# {
#   "責務": {"across_dirs": "衿の道の各点で、開きから肩へ向かう幅の向きと面の向きを返す"},
#   "処理": ["面の法線をならす", "道の向きとの外積を幅の向きにする", "左の下で外側を向くように符号を決める"],
#   "引数": {"path": "衿の道", "lay": "身頃の外へ載せる関数"},
#   "戻り値": ["幅の向きの列", "面の外向きの列"]
# }
def across_dirs(path, lay):
    # 面の向き (離した点との差) を求める
    normals = C.smooth_points([(lay(p, 0.02) - lay(p, 0.0)).normalized() for p in path], 18)
    dirs = []
    for i, (p, normal) in enumerate(zip(path, normals)):
        tangent = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        dirs.append(normal.cross(tangent).normalized())
    # 左右の向きがそろうように符号を決める
    sign = 1 if dirs[-16].x < 0 else -1
    return C.smooth_points([d * sign for d in dirs], 12), [n.normalized() for n in normals]


# {
#   "責務": {"smooth_envelope": "値の列を、元の値より下げずになめらかにする"},
#   "処理": ["隣との平均を取り、元を下回ったら元へ戻す", "仕上げに軽くならす"],
#   "引数": {"values": "数値の列"},
#   "戻り値": {"values": "なめらかな列"}
# }
def smooth_envelope(values):
    out = list(values)
    # ならしながら、最初の 52 回は元の値より下げない
    for step in range(60):
        out = [(out[max(i - 1, 0)] + 2 * x + out[min(i + 1, len(out) - 1)]) / 4 for i, x in enumerate(out)]
        if step < 52:
            out = [max(a, b) for a, b in zip(out, values)]
    return out


# {
#   "責務": {"band_base": "衿の帯が身頃に沈まず波打たない土台の高さを求める"},
#   "処理": ["幅の各位置で身頃の高さを測る", "幅方向の傾きを直線にまとめる", "道に沿ってなめらかにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "frame": "(道, 幅の向き, 面の向き)", "lay": "身頃の外へ載せる関数", "span": "(内側の端, 外側の端)"},
#   "戻り値": ["道の各点の高さ", "幅 1m あたりの傾き"]
# }
def band_base(f, frame, lay, span):
    heights, slopes = [], []
    # 道の各点で、幅方向 9 点の身頃との高さの差を測る
    for p, d, n in zip(*frame):
        hs = []
        for k in range(9):
            w = span[0] + (span[1] - span[0]) * k / 8
            q = p + d * w
            # 前の部分は正面から投影する (近い面を拾うと波打つ)
            front = q.y > f.neck_y and q.z < f.z(1.36)
            hit = lay(Vector((q.x, 0.3, q.z)), 0.0) if front else lay(q, 0.0)
            hs.append(((hit - q).dot(n), w))
        # 傾きを決め、どの点も沈まない高さを採る
        slope = max(min((hs[-1][0] - hs[0][0]) / (span[1] - span[0]), 1.2), -1.2)
        slopes.append(slope)
        heights.append(max(h - slope * w for h, w in hs))
    for _ in range(20):
        slopes = [(slopes[max(i - 1, 0)] + 2 * x + slopes[min(i + 1, len(slopes) - 1)]) / 4 for i, x in enumerate(slopes)]
    return smooth_envelope(heights), slopes


# {
#   "責務": {"band_sheet": "衿の道に沿った、幅が一定の1枚の帯を作る"},
#   "処理": ["幅の向きに点を並べて面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "frame": "(道, 幅の向き, 面の向き, 高さ, 傾き, 浮かせる距離)", "span": "(内側の端, 外側の端)", "m": "材質 (縁の線は画像に描く)"},
#   "戻り値": []
# }
def band_sheet(f, name, frame, span, m):
    rows = []
    # 幅 9 点を、土台の高さ・傾き・浮かせ量で置く
    for p, d, n, h, slope, gap in zip(*frame):
        widths = [span[0] + (span[1] - span[0]) * k / 8 for k in range(9)]
        rows.append([p + d * w + n * (h + slope * w + gap) for w in widths])
    f.grid(name, rows, m, "torso", 0.0006, loop=False, part="collar")


# {
#   "責務": {"collar_gaps": "右の身頃が下、左の身頃が上になる、道の各点の浮かせ量を返す"},
#   "処理": ["右の前は低く、うなじで持ち上げ、左の前は高くする"],
#   "引数": {"count": "点の数", "marks": "うなじ側の始まりと終わりの位置 (0〜1)", "under": "下になる側の浮き", "over": "上になる側の浮き"},
#   "戻り値": {"gaps": "浮かせる距離の列"}
# }
def collar_gaps(count, marks, under, over):
    return [under + (over - under) * T.smooth01((i / (count - 1) - marks[0]) / (marks[1] - marks[0]))
            for i in range(count)]


# {
#   "責務": {"open_neck": "衿合わせの内側の身頃を切り取って、首元の素肌を出す"},
#   "処理": ["高さごとに左右の衿の道の位置を求める", "その間にある前面の面を消す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "right": "右の前の道", "left": "左の前の道"},
#   "戻り値": []
# }
def open_neck(f, top, right, left):
    # {
    #   "責務": {"x_at": "衿の道の指定の高さでの左右位置を返す"},
    #   "処理": ["前側の点を高さ順にして補間する"],
    #   "引数": {"path": "衿の道", "z": "高さ"},
    #   "戻り値": {"x": "左右位置。道の範囲外は端の値"}
    # }
    def x_at(path, z):
        # 高さから左右位置を補間する
        pts = sorted((p.z, p.x) for p in path)
        return T.interp(z, [a for a, _ in pts], [b for _, b in pts])

    bm = bmesh.new()
    bm.from_mesh(top.data)
    doomed = []
    # 左右の衿にはさまれた胸の面を集めて消す
    for face in bm.faces:
        p = face.calc_center_median()
        if p.y > f.neck_y - 0.01 and p.z > f.z(1.24):
            xr, xl = x_at(right, p.z), x_at(left, p.z)
            if xr - xl > 0.004 and xl - 0.004 < p.x < xr + 0.004:
                doomed.append(face)
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bm.to_mesh(top.data)
    bm.free()


# {
#   "責務": {"kimono_collar": "本衿と半衿を、うなじから帯の下まで1本の帯として打ち合わせる"},
#   "処理": ["道と向きと土台の高さを求める", "白い半衿を内側に通す", "本衿を重ねる", "衿の間の身頃を切り取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def kimono_collar(f, top, cfg):
    c = cfg["collar"]
    # 道と、幅の向き、土台の高さを求める
    lay = T.layer(f, [top])
    path, right, left, marks = collar_path(f, top, cfg)
    dirs, normals = across_dirs(path, lay)
    heights, slopes = band_base(f, (path, dirs, normals), lay, (-c["inner_w"], c["outer_w"]))
    # 重なる順に浮かせ量を付ける
    # 左右が交わる所は 半衿→本衿→半衿→本衿 の順に 0.8mm ずつ重ねる
    gaps = collar_gaps(len(path), marks, 0.0008, 0.0026)
    # 半衿を張り、その上に本衿を張る
    han = C.fabric(f, "cotton", cfg["haneri"], (("vline", 0.04, 0.05, cfg["white_edge"], 0),), size=(128, 64))
    band_sheet(f, "eri_han", (path, dirs, normals, heights, slopes, gaps), (-c["inner_w"], 0.003), han)
    edges = (("vline", 0.035, 0.07, cfg["pink_dark"], 0), ("vline", 0.965, 0.07, cfg["pink_dark"], 0))
    pink = C.fabric(f, "kimono", cfg["pink_light"], edges, size=(256, 64))
    band_sheet(f, "eri_band", (path, dirs, normals, heights, slopes, [g + 0.0008 for g in gaps]), (0.0, c["outer_w"]),
               pink)
    # 衿の内側の身頃を切り取る
    open_neck(f, top, right, left)


# ===== 縫い目と身八つ口 =====

# {
#   "責務": {"back_seams": "身頃の背中心と肩山の縫い目を通す"},
#   "処理": ["背中の中央を帯まで下る線", "肩の上を衿から袖へ向かう線"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def back_seams(f, top, cfg):
    lay = T.layer(f, [top])
    m = f.mat(cfg["pink_dark"])
    out = lambda p: Vector((p.x, p.y - f.cy, 0)).normalized()
    # 背中心の線
    center = [lay(Vector((0.0, -0.3, f.z(1.36 - 0.30 * i / 30))), 0.0004) for i in range(31)]
    C.flat_line(f, "seam_back", center, 0.0016, m, "torso", out, "body")
    # 左右の肩山の線
    for s in (1, -1):
        shoulder = [lay(Vector((s * (0.060 + 0.055 * i / 10), f.cy - 0.006, f.z(1.43))), 0.0004) for i in range(11)]
        C.flat_line(f, "seam_shoulder%d" % s, shoulder, 0.0014, m, "torso", lambda p: Vector((0, 0, 1)), "body")


# {
#   "責務": {"side_openings": "脇の縫い目と、袖の下の身八つ口を作る"},
#   "処理": ["脇の線の点を高さごとに測る", "帯から身八つ口の下まで縫う", "その上を縁取りのある切れ目にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def side_openings(f, top, cfg):
    edge, shade = f.mat(cfg["pink_dark"]), f.mat((104, 36, 62))
    # 脇を 25 の高さで測る
    levels = [ring_on(f, [top], f.z(1.07 + 0.19 * i / 24), 0.0006, n=64)[0] for i in range(25)]
    for s, k in ((1, 16), (-1, 48)):
        out = lambda p, s=s: Vector((s, 0, 0))
        line = C.smooth_points([ring[k] for ring in levels], 4)
        # 下半分は縫い目
        C.flat_line(f, "seam_side%d" % s, line[:13], 0.0016, edge, "torso", out, "body")
        # 身八つ口: 肌は見せず、重なった内側の影の色で口を表す
        # 上半分は口を影の色で表し、両側を縁取る
        slit = line[12:]
        wide = [0.0075 * math.sin(math.pi * i / (len(slit) - 1)) for i in range(len(slit))]
        rows = [[p + Vector((s * 0.0005, d, 0)), p + Vector((s * 0.0005, -d, 0))] for p, d in zip(slit, wide)]
        f.grid("yatsukuchi%d" % s, rows, shade, "torso", 0, loop=False, part="body")
        for j in (0, 1):
            C.flat_line(f, "yatsukuchi_edge%d_%d" % (s, j), [r[j] for r in rows], 0.0022, edge, "torso", out, "body")


# ===== 袂と腰紐 =====

# {
#   "責務": {"tamoto_end": "袖の端の下側を閉じて、四角い袂と上だけ開いた袖口にする"},
#   "処理": ["袖口の下端になる位置を探す", "そこから下の前後をつなぐ面を張る", "袖口の下端に縫い目を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ring": "袖の端の輪 (0 が真上)", "side": "R か L", "cuff": "腕の高さから袖口の下端までの距離", "cloth": "(表の材質, 縁の材質)", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def tamoto_end(f, ring, side, cuff, cloth, weights):
    n = len(ring)
    # 袖の断面の下側の点を探し、前後を面でつなぐ
    start = next(i for i in range(n // 2) if ring[i].z < f.arm_z - cuff)
    rows = []
    for k in range(9):
        rows.append([ring[i].lerp(ring[(n - i) % n], k / 8) for i in range(start, n // 2 + 1)])
    f.grid("sleeve_tamoto_" + side, rows, cloth[0], weights, 0.0006, loop=False, part="sleeve_" + side)
    # 下端に太い線
    s = 1 if side == "R" else -1
    C.flat_line(f, "sleeve_cuffend_" + side, [r[0] for r in rows], 0.005, cloth[1], weights,
                lambda p: Vector((s, 0, 0)), "cuff_" + side)


# {
#   "責務": {"koshi_himo": "帯の下に締める腰紐を一周させる (帯を外すと見える)"},
#   "処理": ["身頃の外を一周測って平たい紐を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def koshi_himo(f, top, cfg):
    ring = ring_on(f, [top], f.z(cfg["waist"]["z0"] + 0.012), 0.0002, n=96)[0]
    C.flat_line(f, "koshi_himo", C.smooth_points(ring, 4, closed=True), 0.012, f.mat(cfg["haneri"]), "torso",
                lambda p: Vector((p.x, p.y - f.cy, 0)).normalized(), "sash", closed=True)


# ===== エプロンの紐 =====

# {
#   "責務": {"flat_ribbon": "道に沿った平たい紐を1枚の面で作る"},
#   "処理": ["幅の向きに点を並べて面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "path": "道", "across": "点ごとの幅の向き", "half": "幅の半分", "m": "材質 (縁の線は画像に描く)", "weights": "ウェイトの取り方"},
#   "戻り値": []
# }
def flat_ribbon(f, name, path, across, half, m, weights):
    # 道の各点を幅方向に 5 点へ広げる
    rows = [[p + a * half * v for v in (-1, -0.5, 0, 0.5, 1)] for p, a in zip(path, across)]
    f.grid(name, rows, m, weights, 0.0006, loop=False, part="sash", hang=True)


# {
#   "責務": {"apron_string_path": "前掛けの脇から背中の中央へ回る紐の道を返す"},
#   "処理": ["下の服の外を脇から後ろへ測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "under": "下の服", "s": "左右の向き", "z": "紐の高さ (基準の体の m)"},
#   "戻り値": {"path": "点の一覧"}
# }
def apron_string_path(f, under, s, z):
    # 一周の輪のうち、脇から背中の中央までを取る
    ring = ring_on(f, under, f.z(z), 0.0012, n=128)[0]
    ids = range(28, 65) if s > 0 else range(100, 63, -1)
    return C.smooth_points([ring[i % 128] for i in ids], 4)


# {
#   "責務": {"string_bow": "紐の蝶結びの輪と垂れを左右1組作る"},
#   "処理": ["結び目から出て戻る輪を作る", "下へ垂れる端を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "knot": "結び目の位置", "s": "左右の向き", "tree": "下の服の BVH 木", "m": "材質"},
#   "戻り値": []
# }
def string_bow(f, knot, s, tree, m):
    loop, across = [], []
    # 蝶結びの輪
    for i in range(25):
        a = 2 * math.pi * i / 24
        out = (1 - math.cos(a)) / 2
        loop.append(knot + Vector((s * 0.070 * out, -0.004 - 0.012 * out, 0.022 * math.sin(a) + 0.012 * out)))
        across.append(Vector((0, 0.3, 1)).normalized())
    flat_ribbon(f, "apron_string_loop%d" % s, loop, across, 0.0075, m, "torso")
    # 下へ垂れる端。服より外へ出す
    tail = [C.outside(f, tree, knot + Vector((s * (0.008 + 0.045 * u), -0.008, -0.150 * u)), 0.004)
            for u in (i / 20 for i in range(21))]
    flat_ribbon(f, "apron_string_tail%d" % s, tail, [Vector((1, 0, s * 0.3)).normalized()] * 21, 0.0085, m,
                f.skirt_weights)


# {
#   "責務": {"apron_strings": "エプロンの紐を背中へ回して蝶結びにする"},
#   "処理": ["左右の紐を背中へ回す", "結び目と輪と垂れを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "under": "下の服", "cfg": "設定", "m": "縁の線を描いた白い布の材質"},
#   "戻り値": []
# }
def apron_strings(f, under, cfg, m):
    z = cfg["waist"]["z0"] - 0.010
    tree = C.surface_tree(under)
    # 左右の紐を背中へ回す
    for s in (1, -1):
        path = apron_string_path(f, under, s, z)
        flat_ribbon(f, "apron_string%d" % s, path, [Vector((0, 0, 1))] * len(path), 0.0085, m, "torso")
    # 背中の中央に結び目
    knot = apron_string_path(f, under, 1, z)[-1] + Vector((0, -0.004, 0))
    f.tube("apron_string_knot", [knot + Vector((0, -0.002, dz)) for dz in (-0.010, -0.003, 0.003, 0.010)], 0.006, m,
           "torso", part="sash")
    # 左右の輪と垂れ
    for s in (1, -1):
        string_bow(f, knot, s, tree, m)
