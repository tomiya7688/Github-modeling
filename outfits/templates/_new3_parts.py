# 追加プリセット3着 (cardigan_shirt / rain_gothic / frill_jumper) で使う部品。
# 腕に沿う筒、下の服を包む胴の布、透ける布、表面の帯、尖り襟、肩ひも。ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】追加プリセット3着の部品
#   腕まわり … arm_rows (筒)、arm_frill、arm_bow
#   胴の布   … wrap_rows (中で wrap_radii、smooth_down)、push_rows
#   表面の線と透ける布 … surface_line、sheer_mat
#   襟       … collar_point (尖り襟)、collar_stand (立ち襟)
#   肩ひも   … cover_strap (面の点は outer_hit)
#   P は _preset_parts.py、A は _presetA_parts.py、F は _five_parts.py。
import math
import os
import sys

import bpy
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _presetA_parts as A
import _five_parts as F


# ===== 腕まわり =====

# {
#   "責務": {"arm_rows": "腕を包む筒の格子を、下の服より外に作る"},
#   "処理": ["位置ごとに腕の軸から下の服と肌まで測る", "指定の浮きを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右 (1 は右)", "xs": "基準の体の左右位置の列", "gap": "(割合, 角度) を受けて浮きを返す関数", "under": "下の服の当たり判定か None", "n": "一周の分割数"},
#   "戻り値": {"rows": "肩側から手先側への輪の列", "outs": "最後に測った外向きの列"}
# }
def arm_rows(f, s, xs, gap, under=None, n=48):
    # 腕の軸の回りを n 方向に分ける
    radial = [Vector((0, math.cos(a), math.sin(a))) for a in (2 * math.pi * i / n for i in range(n))]
    # 腕と、指定があれば下の服も当たり判定にする
    trees = [f.arms[s]] + ([under] if under else [])
    rows, prev = [], [0.030] * n
    # 腕に沿って輪を 1 つずつ作る
    for k, x in enumerate(xs):
        axis = A.arm_axis(f, s, f.x(x))
        t = k / max(len(xs) - 1, 1)
        # 方向ごとに一番外の面までの距離を測る
        radii = []
        for i, d in enumerate(radial):
            hit = max((f._ray(tree, axis, d, 0.085) or 0.0) for tree in trees)
            # 指の間などで測れない所は、手前の輪の太さを引き継ぐ
            radii.append(hit if hit > 0.008 else prev[i])
        prev = radii
        # 測った太さに gap を足して輪にする
        rows.append([axis + d * (r + gap(t, 2 * math.pi * i / n)) for i, (d, r) in enumerate(zip(radial, radii))])
    return rows, radial


# {
#   "責務": {"arm_frill": "腕の輪から手先へ開くフリルを付ける"},
#   "処理": ["輪を少し太らせた所からフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "s": "左右", "ring": "付け根の輪", "radial": "外向きの列", "width": "丈", "look": "(布の種類, 色, 縁の色)", "flare": "外への開き", "back": "手先の逆を向くか", "part": "部品の分類"},
#   "戻り値": []
# }
def arm_frill(f, name, s, ring, radial, width, look, flare=0.55, back=False, part=None):
    # d は開く向き (back なら逆向き)
    d = -s if back else s
    side = "R" if s > 0 else "L"
    # 輪を少し外へ出し、手先側へ開くフリルにする
    P.ruffle(f, name + "_" + side, [p + o * 0.0008 for p, o in zip(ring, radial)],
             [o * flare + Vector((d, 0, 0)) for o in radial], radial, width, 11, look, "arm", depth=0.15,
             closed=True, part=part or "cuff_" + side, lobe=0.08)


# {
#   "責務": {"arm_bow": "腕の外側に、腕を下ろしたとき正しい向きになるリボンを留める"},
#   "処理": ["上を肩の向き、正面を腕の外側にした座標を作る", "輪と垂れと結び目を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "s": "左右", "c": "結び目の位置", "size": "輪の長さ", "m": "材質", "tail": "垂れの長さ"},
#   "戻り値": []
# }
def arm_bow(f, name, s, c, size, m, tail=0.0):
    # 腕に合わせた座標系を作る (up が肩の方向)
    up = Vector((-s, 0, 0))
    front = Vector((0, 0.45, 1)).normalized()
    right = up.cross(front).normalized()
    put = lambda x, y, z: c + right * x + up * y + front * z
    part = "cuff_" + ("R" if s > 0 else "L")
    # 左右の輪と垂れ、最後に結び目
    for side in (1, -1):
        P.bow_loop(f, name + "_loop", put, side, size, m, "arm", part, False)
        if tail:
            P.bow_tail(f, name + "_tail", put, side, size, tail, m, "arm", None, part, False)
    P.bow_knot(f, name, put, size, m, "arm", part, False)


# ===== 胴を包む布 =====

# {
#   "責務": {"wrap_rows": "胴と下の服を包み、角度ごとに上端の高さが違う布の格子を作る"},
#   "処理": ["角度ごとに上端から裾まで高さを割る", "中心軸から下の服の外側を測る", "縦にならす", "縦ひだを足して点にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "trees": "下の服と体の当たり判定の列", "top": "角度を受けて上端の基準の高さを返す関数", "hem": "裾の基準の高さ", "gap": "浮き", "fold": "裾での縦ひだの深さ", "n": "一周の分割数", "k": "縦の段数"},
#   "戻り値": {"rows": "上から下への輪の列"}
# }
def wrap_rows(f, trees, top, hem, gap, fold=0.0, n=180, k=36):
    # 角度ごとの向きと上端の高さ、そこから裾までの各段の高さを用意する
    angles = [2 * math.pi * i / n for i in range(n)]
    dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in angles]
    tops = [f.z(top(a)) for a in angles]
    zs = [[z + (f.z(hem) - z) * j / k for z in tops] for j in range(k + 1)]
    # 下の服より外になる半径を測り、くびれをならす
    radii = smooth_down(wrap_radii(f, trees, dirs, zs))
    rows = []
    # 半径に gap とひだを足して点にする
    for j, (row_z, row_r) in enumerate(zip(zs, radii)):
        # 裾へ向かって深くなる、不ぞろいな縦ひだ
        waves = [fold * (j / k) ** 1.4 * (1 + math.sin(11 * a + 1.7 * math.sin(3 * a))) for a in angles]
        rows.append([Vector((0, f.cy, z)) + d * (r + gap + w) for d, z, r, w in zip(dirs, row_z, row_r, waves)])
    return rows


# {
#   "責務": {"wrap_radii": "段と角度ごとに、下の服より外になる半径を測る"},
#   "処理": ["中心軸から光線を当てる", "下の段は上の段より急に絞らない", "一周のつなぎ目もならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "trees": "当たり判定の列", "dirs": "角度ごとの向き", "zs": "段ごとの高さの列"},
#   "戻り値": {"rows": "段ごとの半径の列"}
# }
def wrap_radii(f, trees, dirs, zs):
    # 上の段から順に測る
    rows, prev = [], [0.0] * len(dirs)
    for row_z in zs:
        radii = []
        for d, z, p in zip(dirs, row_z, prev):
            hit = max((f._ray(tree, Vector((0, f.cy, z)), d, 0.45) or 0.0) for tree in trees)
            # 上の段より急に細くならないようにする
            radii.append(max(hit, p - 0.0022))
        # 周方向にもならす (継ぎ目が出ないように両端を足してから切り落とす)
        radii = P.level_radii(radii[-8:] + radii + radii[:8], 4)[8:-8]
        prev = radii
        rows.append(radii)
    return rows


# {
#   "責務": {"smooth_down": "縦方向のくびれや段を、外側へだけならす"},
#   "処理": ["上下の段の平均が大きければそこまで広げる、を繰り返す"],
#   "引数": {"rows": "段ごとの半径の列", "times": "繰り返す回数"},
#   "戻り値": {"rows": "ならした半径の列"}
# }
def smooth_down(rows, times=16):
    # 上下の段の平均より内側の点だけ、平均まで出す。これを繰り返す
    for _ in range(times):
        mid = [[max(r, (a + b) / 2) for a, r, b in zip(rows[j - 1], rows[j], rows[j + 1])]
               for j in range(1, len(rows) - 1)]
        rows = [rows[0]] + mid + [rows[-1]]
    return rows


# {
#   "責務": {"push_rows": "格子の点を胴の軸から外向きにずらす"},
#   "処理": ["各点を水平の外向きへ動かす。波の指定があれば縦のうねを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "輪の列", "lift": "浮かせる距離", "ribs": "うねの数 (0 で無し)", "depth": "うねの深さ"},
#   "戻り値": {"rows": "ずらした輪の列"}
# }
def push_rows(f, rows, lift, ribs=0, depth=0.0):
    out = []
    # 点ごとに軸から外向きへ lift だけ出し、指定があれば縦の畝を足す
    for row in rows:
        new = []
        for i, p in enumerate(row):
            d = Vector((p.x, p.y - f.cy, 0)).normalized()
            wave = depth * (0.5 + 0.5 * math.cos(2 * math.pi * ribs * i / len(row))) if ribs else 0.0
            new.append(p + d * (lift + wave))
        out.append(new)
    return out


# ===== 表面の線と透ける布 =====

# {
#   "責務": {"surface_line": "服の表面に沿う平らな帯を前か後ろに重ねる"},
#   "処理": ["指定の道を表面の外へ載せる", "帯を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "下の服の列", "name": "部品名", "path": "(x, 基準の高さ) の列", "half": "帯の半分の幅", "rgb": "色", "gap": "浮き", "back": "後ろ側か", "part": "部品の分類", "weights": "ウェイト"},
#   "戻り値": {"pts": "帯の中心の点列"}
# }
def surface_line(f, obs, name, path, half, rgb, gap=0.0012, back=False, part="trim", weights="torso"):
    # 表面に沿わせる関数と、道すじを 24 点にならしたものを用意する
    lay = T.layer(f, obs)
    dense = f.V.resample([Vector((x, 0, f.z(z))) for x, z in path], 24)
    # 前か後ろから表面に当てて、帯にする
    pts = [lay(Vector((p.x, -0.3 if back else 0.3, p.z)), gap) for p in dense]
    P.trim(f, name, pts, half, rgb, weights, part=part)
    return pts


# {
#   "責務": {"sheer_mat": "向こうが透ける薄い布の材質を作る"},
#   "処理": ["透明と単色の発光を指定の割合で混ぜる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "材質名の末尾", "rgb": "色 (sRGB 0-255)", "alpha": "不透明の割合"},
#   "戻り値": {"m": "材質"}
# }
def sheer_mat(f, name, rgb, alpha):
    # 新しい材質を作り、標準の部品を全部消す
    m = bpy.data.materials.new("%s_%s" % (f.prefix, name))
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    # 色を発光で出すノードと、透明のノード
    color = nt.nodes.new("ShaderNodeRGB")
    color.outputs[0].default_value = (*f.V.lin(rgb)[:3], 1.0)
    emit = nt.nodes.new("ShaderNodeEmission")
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    # 2 つを alpha の割合で混ぜて出力へつなぐ
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = alpha
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(color.outputs[0], emit.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emit.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    # 透けて表示される設定
    m.blend_method = "BLEND"
    m.diffuse_color = (*f.V.lin(rgb)[:3], alpha)
    return m


# ===== 襟 =====

# {
#   "責務": {"collar_point": "胸に寝かせる尖った襟の片側を作る"},
#   "処理": ["首の付け根の線と外の線を決める", "下の服の表面に載せて張る", "縁に縫い目を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "obs": "下の服の列", "s": "左右", "rgb": "布の色", "edge": "縫い目の色"},
#   "戻り値": []
# }
def collar_point(f, name, obs, s, rgb, edge):
    lay = T.layer(f, obs)
    # 内側の線と外側の線 (x, z)
    inner = [(0.004, 1.362), (0.018, 1.366), (0.032, 1.378), (0.042, 1.398)]
    outer = [(0.040, 1.305), (0.056, 1.327), (0.071, 1.348), (0.070, 1.386)]
    cols = []
    # 13 列。線の 3 区間を直線でつないで点を取る
    for k in range(13):
        u = k / 12 * 3
        i, t = min(int(u), 2), u - min(int(u), 2)
        a = Vector((s * inner[i][0], 0, inner[i][1])).lerp(Vector((s * inner[i + 1][0], 0, inner[i + 1][1])), t)
        b = Vector((s * outer[i][0], 0, outer[i][1])).lerp(Vector((s * outer[i + 1][0], 0, outer[i + 1][1])), t)
        col = []
        # 内から外へ 8 点。外ほど少し浮かせる
        for j in range(8):
            q = a.lerp(b, j / 7)
            col.append(lay(Vector((q.x, 0.3, f.z(q.z))), 0.0022 + 0.0024 * j / 7))
        cols.append(col)
    # 布を張って縁取る
    f.grid(name, cols, P.cloth(f, "cotton", rgb), "torso", 0.0006, loop=False, part="collar")
    rim = cols[0] + [c[-1] for c in cols[1:]]
    P.trim(f, name + "_edge", [p + Vector((0, 0.0006, 0)) for p in rim], 0.0019, edge, "torso", part="collar")


# {
#   "責務": {"collar_stand": "首に沿う襟の立ち上がりと、後ろへ折り返した部分を作る"},
#   "処理": ["首の輪を2段測って帯にする", "後ろ側だけ外へ折り返した帯を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "rgb": "布の色", "edge": "縫い目の色"},
#   "戻り値": []
# }
def collar_stand(f, name, rgb, edge):
    # 首の回りの下の輪と上の輪を張って立ち上がりにする
    low, _ = A.neck_ring(f, 1.392, 0.0034, n=48)
    high, _ = A.neck_ring(f, 1.409, 0.0022, n=48)
    f.grid(name, [low, high], P.cloth(f, "cotton", rgb), "torso", 0.0006, part="collar")
    # 後ろ側だけ、外へ折り返した部分を作る
    back = range(10, 39)
    fold, _ = A.neck_ring(f, 1.380, 0.015, n=48)
    f.grid(name + "_fold", [[high[i] for i in back], [fold[i] for i in back]], P.cloth(f, "cotton", rgb), "torso",
           0.0006, loop=False, part="collar")
    P.trim(f, name + "_edge", [fold[i] for i in back], 0.0012, edge, "torso", part="collar")


# ===== 肩ひも =====

# {
#   "責務": {"cover_strap": "下着の肩ひもの真上を通る肩ひもを作り、下着が見えないようにする"},
#   "処理": ["肌と下着の肩ひもの外側を通る道を作る", "平たい帯を張る", "指定があれば外側にフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "s": "左右 (1 は右)", "width": "幅", "rgb": "色", "look": "フリルの (布の種類, 色, 縁の色) か None", "frill": "フリルの幅", "z0": "下端の基準の高さ", "over": "さらに外側を通したい服の列"},
#   "戻り値": []
# }
def cover_strap(f, name, s, width, rgb, look=None, frill=0.012, z0=1.295, over=()):
    # 下着の肩ひもなどがあれば当たり判定に加え、その外を通るようにする
    under = [o for o in bpy.data.objects if o.name.startswith("bra_strap")] + list(over)
    trees = [f.torso] + ([P.W.surface_tree(under)] if under else [])
    put = lambda p, gap: outer_hit(f, trees, p, gap)
    # 肩を越える道すじを作って帯にする
    pts = F.shoulder_path(f, put, s, 0.062, 0.062, z0, 0.0036)
    rows = F.ribbon_strap(f, name, P.W.smooth_points(pts, 2), width, rgb)
    # 指定があればフリルを付ける
    if look:
        F.strap_frill(f, name + "_frill", rows, s, frill, look)


# {
#   "責務": {"outer_hit": "前後か上から見て一番外側の面の点を返す"},
#   "処理": ["上と前後の順に各当たり判定へ光線を飛ばす", "一番手前の点から浮かせる", "外れたら一番近い面を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "trees": "当たり判定の列", "p": "置きたい点", "gap": "浮き"},
#   "戻り値": {"q": "載せた点"}
# }
def outer_hit(f, trees, p, gap):
    # 前か後ろかを決め、肩より上は真上からも当てる
    front = 1 if p.y > f.neck_y else -1
    side = (Vector((p.x, 0.7 * front, p.z)), Vector((0, -front, 0)))
    casts = [(Vector((p.x, p.y, f.z(1.55))), Vector((0, 0, -1))), side] if p.z > f.z(1.335) else [side]
    # 先に当たった方法の、一番手前の面を使う
    for start, ray in casts:
        hits = [tree.ray_cast(start, ray)[0] for tree in trees]
        hits = [h for h in hits if h is not None]
        if hits:
            return min(hits, key=lambda h: (h - start).length) - ray * gap
    # 肩より上で前後にも外れた点は、一番近い面に置く
    loc, nor, _, _ = f.torso.find_nearest(p)
    return p if loc is None else loc + nor * gap
