# ===== このファイルの地図 =====
# 作る物: 桃色の和風上着 (衿合わせ、広い袖)、黒の 2 段スカートと白フリル、白いフリルエプロン (前掛け、胸当て、肩ひも、腰帯、背中のリボン)、白ニーハイ、靴
# 呼ばれる順:
#   build → config
#     upper_wear → kimono_body → (衿などは _wamaid_kimono) → wide_sleeve (左右)
#     black_skirt → skirt_profile → skirt_tier (→ tier_rows)
#     skirt_tiers → skirt_ruffle
#     apron → apron_skirt → apron_bib (→ bib_rows, bib_frill) → apron_straps (→ shoulder_frame, shoulder_ruffles)
#           → layer_apron → apron_waist (→ sash_ring) → back_bow (→ bow_loop, bow_tail)
#     legwear → (接している所の影を焼き込む)
# 関数の役割: 上から順に、設定、上着と袖、スカート、エプロン、背中のリボン、足元、組み立て
# C は _wamaid_cloth、D は _wamaid_folds、K は _wamaid_kimono (同じフォルダの共通部品)。数値と色は wamaid_pink.json

# 衣装の型: 桃色の和風上着と白いフリルエプロン、黒と白の段フリルスカート、白ニーハイ。
"""桃色の和風メイド服。衿合わせ・広い袖・フリルエプロン・段フリルスカート。設定値は wamaid_pink.json。"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import _wamaid_cloth as C
import _wamaid_folds as D
import _wamaid_kimono as K
import outfit_templates as T

NAME = "桃色の和風メイド"
ORDER = 209


# ===== 共通の道具 =====
# {
#   "責務": {"config": "この衣装の設定を読む"},
#   "処理": ["同じ名前の json を読み、色はタプルにする"],
#   "引数": {},
#   "戻り値": {"config": "設定の辞書"}
# }
def config():
    # このファイルと同じ名前の .json を読む。配列は色などに使えるように tuple にする
    with open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", encoding="utf-8") as fh:
        data = json.load(fh)
    return {k: tuple(v) if isinstance(v, list) else v for k, v in data.items()}


# {
#   "責務": {"pick": "衣装の中から指定の部品のオブジェクトを集める"},
#   "処理": ["part 属性が一致するものを選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "parts": "部品名の列"},
#   "戻り値": {"objs": "一致したオブジェクトの列"}
# }
def pick(f, *parts):
    return [o for o in f.coll.objects if o.get("part") in parts]


# {
#   "責務": {"white_cloth": "エプロンの白い綿の材質を返す"},
#   "処理": ["指定のしわと縫い目を描いた布を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定", "ops": "塗り指示の列"},
#   "戻り値": {"m": "材質"}
# }
def white_cloth(f, cfg, ops=()):
    return C.fabric(f, "cotton", cfg["white"], ops)


# {
#   "責務": {"white_look": "白いフリルの見た目の組を返す"},
#   "処理": ["布の種類と地の色と縁の色を並べる"],
#   "引数": {"cfg": "設定"},
#   "戻り値": {"look": "(布の種類, 色, 縁の色)"}
# }
def white_look(cfg):
    return ("cotton", cfg["white"], cfg["white_edge"])


# ===== 上着の身頃 =====
# {
#   "責務": {"kimono_body": "桃色の上着の身頃を作る"},
#   "処理": ["袖の無い身頃を作る", "型が付けるリブの襟を外す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": {"top": "身頃"}
# }
def kimono_body(f, cfg):
    s = cfg["top"]
    body = T.top(f, cfg["pink"], hem_z=s["hem_z"], sleeve=0, ease=s["ease"], collar="none", neck=s["neck"],
                 drape=s["drape"], placket=False)
    # 和服の衿は自前で作るので、型のリブ襟は消す
    for o in pick(f, "collar"):
        bpy.data.objects.remove(o)
    return body


# ===== 広い袖 =====
# {
#   "責務": {"sleeve_weights": "袖のウェイトを腕の左右位置で上腕と前腕に分ける関数を返す"},
#   "処理": ["ひじの前後でなめらかに混ぜる"],
#   "引数": {"side": "R か L", "elbow": "ひじの左右位置 (絶対値)", "blend": "混ぜる幅"},
#   "戻り値": {"fn": "座標から骨の重みを返す関数"}
# }
def sleeve_weights(side, elbow, blend):
    # {
    #   "責務": {"weights": "1点の袖の重みを返す"},
    #   "処理": ["ひじからの距離で割合を決める"],
    #   "引数": {"p": "頂点座標"},
    #   "戻り値": {"weights": "骨名と重み"}
    # }
    def weights(p):
        # 左右位置が肘より手先なら前腕、肩側なら上腕。blend の幅でなめらかに切り替える
        t = T.smooth01((abs(p.x) - elbow + blend) / (2 * blend))
        return {"J_Bip_%s_UpperArm" % side: 1 - t, "J_Bip_%s_LowerArm" % side: t}

    return weights


# {
#   "責務": {"sleeve_ring": "広い袖の断面の、しわを入れる前の輪を1つ返す"},
#   "処理": ["根元は腕の円、先ほど下へ長い袋にする", "袖口の下の角を丸める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "x": "左右の位置 (絶対値)", "t": "肩から袖口への割合", "spec": "袖の設定", "z": "腕の高さ"},
#   "戻り値": {"ring": "点の一覧"}
# }
def sleeve_ring(f, s, x, t, spec, z):
    # t は付け根 (0) から袖口 (1)。横の半径 ry と上の高さ up を先ほど広げる
    r0 = spec["root_r"] * (0.88 + 0.12 * T.smooth01(t / 0.16))
    k = t ** 1.3
    ry = r0 + (spec["end_ry"] - r0) * k
    up = r0 + (spec["end_up"] - r0) * k
    # 下側は肩の近くから落として、四角い袂にする
    down = r0 + (spec["end_down"] - r0) * T.smooth01((t - 0.24) / 0.70)
    down *= 1 - 0.09 * max(t - 0.82, 0) ** 2 / 0.18 ** 2
    ring = []
    # 128 点の輪。下半分の指数を変えて、角張った袋の形にする
    for i in range(128):
        a = 2 * math.pi * i / 128
        sa, cz = math.sin(a), math.cos(a)
        hang = max(-cz, 0.0)
        # 垂れ布は角張った袋に
        cz = math.copysign(abs(cz) ** (0.72 if cz < 0 else 1.0), cz)
        sa = math.copysign(abs(sa) ** (1.0 - 0.3 * hang), sa)
        ring.append(Vector((s * x, f.arm_y + sa * ry, z + cz * (up if cz > 0 else down))))
    return ring


# {
#   "責務": {"hanging_weights": "袖の垂れた部分が前腕に振り回されないようにした重みの関数を返す"},
#   "処理": ["上腕と前腕の重みを取る", "腕の軸より下ほど上腕へ寄せる"],
#   "引数": {"side": "R か L", "elbow": "ひじの左右位置 (絶対値)", "blend": "混ぜる幅", "z": "腕の高さ"},
#   "戻り値": {"fn": "座標から骨の重みを返す関数"}
# }
def hanging_weights(side, elbow, blend, z):
    base = sleeve_weights(side, elbow, blend)

    # {
    #   "責務": {"weights": "1点の袖の重みを返す"},
    #   "処理": ["下がり具合で前腕の割合を減らす"],
    #   "引数": {"p": "頂点座標"},
    #   "戻り値": {"weights": "骨名と重み"}
    # }
    def weights(p):
        upper, lower = "J_Bip_%s_UpperArm" % side, "J_Bip_%s_LowerArm" % side
        w = base(p)
        # 袖の下の方に垂れた点ほど、前腕の重みを上腕へ移す
        moved = w[lower] * 0.7 * T.smooth01((z - p.z - 0.04) / 0.16)
        w[lower] -= moved
        w[upper] += moved
        return w

    return weights


# {
#   "責務": {"sleeve_cloth": "袖の1枚の布の材質を返す"},
#   "処理": ["縫い目と端の折り返しを描いた布を作る", "裏側の色を濃くする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": {"outer": "材質"}
# }
def sleeve_cloth(f, cfg):
    # 縫い目の線を入れた布を作り、裏の色を変える (two_tone)
    stitch = (("hline", 0.20, 0.003, cfg["pink_dark"], 0), ("hline", 0.945, 0.0025, cfg["pink_dark"], 0),
              ("hline", 0.992, 0.016, cfg["pink_dark"], 0))
    outer = C.fabric(f, "kimono", cfg["pink"], stitch, size=(1024, 1024))
    return C.two_tone(outer, (0.62, 0.42, 0.52))


# {
#   "責務": {"wide_sleeve": "片腕の広い袖を、深い折りじわと袖口の縁取りつきで作る"},
#   "処理": ["肩から前腕まで輪を並べる", "肩とひじから走るしわを形で付けて表を張る", "端の下を閉じて袂と袖口にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "右なら 1、左なら -1", "cfg": "設定"},
#   "戻り値": []
# }
def wide_sleeve(f, s, cfg):
    spec, side = cfg["sleeve"], "R" if s > 0 else "L"
    # 腕の骨の位置から、袖の付け根 x0 と先 x1、腕の高さ z を決める
    shoulder, elbow, hand = f.arm_x[1], f.arm_x[2], f.arm_x[3]
    z = f.arm.data.bones["J_Bip_%s_UpperArm" % side].head_local.z
    f.arm_z = z
    w = hanging_weights(side, elbow, spec["elbow_blend"], z)
    x0 = shoulder + spec["start"]
    x1 = elbow + (hand - elbow) * spec["end"]
    # 111 段の輪を作り、折りじわを付ける
    rows = [sleeve_ring(f, s, x0 + (x1 - x0) * i / 110, i / 110, spec, z) for i in range(111)]
    rows = D.fold_rows(rows, D.sleeve_creases(), True, lambda p: p - Vector((p.x, f.arm_y, z)))
    outer = sleeve_cloth(f, cfg)
    # 袖の筒を張り、袖口の端を仕上げる
    f.grid("sleeve_" + side, rows, outer, w, 0.0009, part="sleeve_" + side)
    K.tamoto_end(f, rows[-1], side, spec["cuff"], (outer, f.mat(cfg["pink_dark"])), w)


# ===== 黒いスカート =====
# {
#   "責務": {"black_skirt": "黒い短いスカートを、丸くふくらむ上下2段で作る"},
#   "処理": ["型のスカートから高さごとの太さを測る", "型のスカートを外す", "上の段と下の段を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": []
# }
def black_skirt(f, cfg):
    s = cfg["skirt"]
    T.skirt(f, cfg["black"], length=s["length"], waist_z=s["waist_z"], flare=s["flare"], ease=0.014, style="flare")
    # 型でいったんスカートを作り、形 (高さごとの輪) だけを写し取って消す
    base = pick(f, "skirt", "hem")
    top, bottom = f.z(s["waist_z"]), min(v.co.z for o in base for v in o.data.vertices) + 0.008
    profile = skirt_profile(f, base, top, bottom)
    for o in base:
        bpy.data.objects.remove(o)
    # 写し取った形を使って、上下 2 段を張り直す。(範囲, ふくらみ, 形の係数)
    skirt_tier(f, cfg, profile, "skirt_up", "skirt", (0.0, 0.55), 0.032, (0.70, 0.0))
    skirt_tier(f, cfg, profile, "skirt_low", "hem", (0.48, 1.0), 0.030, (0.84, 0.020))


# {
#   "責務": {"skirt_profile": "型のスカートの、高さの割合ごとの輪を返す関数を作る"},
#   "処理": ["高さを区切って一周測る", "割合から輪を補間する"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "型のスカートの部品", "top": "上端の高さ", "bottom": "下端の高さ"},
#   "戻り値": {"at": "割合 (0 が上端) を受けて (輪の点, 外向き) を返す関数"}
# }
def skirt_profile(f, obs, top, bottom):
    # 裾から上端まで 17 段の輪を測っておく
    samples = [K.ring_on(f, obs, top + (bottom - top) * j / 16 - (0.002 if j == 0 else 0), 0.0, n=200)
               for j in range(17)]
    outs = samples[0][1]

    # {
    #   "責務": {"at": "指定の高さの割合の輪を返す"},
    #   "処理": ["上下の測定値を混ぜる"],
    #   "引数": {"t": "上端からの割合"},
    #   "戻り値": ["輪の点", "外向き"]
    # }
    def at(t):
        # 測った 2 段の間を補間して、ならす
        x = min(max(t, 0.0), 1.0) * 16
        j = min(int(x), 15)
        ring = [a.lerp(b, x - j) for a, b in zip(samples[j][0], samples[j + 1][0])]
        return C.smooth_points(ring, 8, closed=True), outs

    return at


# {
#   "責務": {"tier_rows": "スカート1段の、丸くふくらんで裾が内へ巻く格子を返す"},
#   "処理": ["上の縫い目から下へ、ふくらみと裾の揺れを足した輪を積む", "裾を内側へ巻き込む"],
#   "引数": {"profile": "高さの割合から輪を返す関数", "span": "(上端の割合, 下端の割合)", "puff": "ふくらみの量 (m)", "shape": "(ふくらみの頂点から裾までの曲がり具合, 上端を内へ引っ込める量)"},
#   "戻り値": {"rows": "格子 (上 → 下)"}
# }
def tier_rows(profile, span, puff, shape):
    # 57 段。swell はふくらみ、wave は裾ほど大きい上下の揺れ
    rows = []
    for j in range(57):
        s = j / 56
        ring, outs = profile(span[0] + (span[1] - span[0]) * s)
        swell = puff * math.sin(math.pi * shape[0] * s) ** 0.9 - shape[1] * (1 - s) if s else -shape[1]
        # 裾に向かうほど、ギャザーで寄った縁が上下に揺れる
        wave = [math.sin(13 * a + 1.7 * math.sin(3 * a)) for a in (2 * math.pi * i / len(ring)
            for i in range(len(ring)))]
        rows.append([p + o * (swell + 0.001 + 0.004 * w * s ** 3) - Vector((0, 0, 0.007 * w * s ** 3))
                     for p, o, w in zip(ring, outs, wave)])
    # 最後に 8 段足して、裾を内側へ丸く巻き込む
    end = rows[-1]
    for k in range(1, 9):
        a = k / 8 * math.pi / 2
        rows.append([p - o * puff * 0.9 * (1 - math.cos(a)) - Vector((0, 0, 0.008 * math.sin(a))) for p,
                     o in zip(end, outs)])
    return rows


# {
#   "責務": {"skirt_tier": "黒いスカートの段を、縫い目のギャザーじわつきで張る"},
#   "処理": ["丸い格子を作る", "縫い目から走るしわを形で付ける", "裾の線は画像に描く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定", "profile": "高さの割合から輪を返す関数", "name": "部品名", "part": "部品の分類", "span": "(上端の割合, 下端の割合)", "puff": "ふくらみの量 (m)", "shape": "(裾の曲がり具合, 上端を引っ込める量)"},
#   "戻り値": []
# }
def skirt_tier(f, cfg, profile, name, part, span, puff, shape):
    # ギャザーのじわを付け、縁の線を入れたサテンで張る
    rows = tier_rows(profile, span, puff, shape)
    creases = D.gathers(name, 26, 0.0085, 0.0075)
    rows = D.fold_rows(rows, creases, True, lambda p: Vector((p.x, p.y - f.cy, 0)))
    hem = (("hline", 0.885, 0.014, cfg["black_edge"], 0),)
    satin = C.fabric(f, "satin", cfg["black"], hem, size=(64, 512))
    f.grid(name, rows, satin, f.skirt_weights, 0.0009, part=part, hang=True)


# {
#   "責務": {"skirt_ruffle": "スカートの表面を一周する丸いフリルを一段付ける"},
#   "処理": ["表面を一周する位置を求める", "外へ開きながら下がるフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "z": "付け根の高さ (基準の体の m)", "width": "丈", "look": "(布の種類, 色, 縁の色)", "gap": "浮かせる距離", "waves": "波の数", "spread": "外への開き"},
#   "戻り値": []
# }
def skirt_ruffle(f, name, z, width, look, gap, waves, spread):
    # 表面の点の輪をならして、下向きのフリルを出す
    points, outs = K.ring_on(f, pick(f, "skirt", "hem"), f.z(z), gap, n=120)
    points = C.smooth_points(points, 6, closed=True)
    C.ruffle(f, name, points, [o * spread + Vector((0, 0, -1)) for o in outs], outs, width, waves, look,
             f.skirt_weights, depth=0.17, closed=True, part="hem", hang=True, lobe=0.10)


# {
#   "責務": {"skirt_tiers": "黒いスカートの裾からのぞく2重の白いフリルを付ける"},
#   "処理": ["長さと開きの違う白いフリルを2段付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": []
# }
def skirt_tiers(f, cfg):
    s = cfg["skirt"]
    low = s["waist_z"] - s["length"]
    # (高さ, 幅, 内側への量, 波の数, 開き) の違う 2 段
    # 白は内側に付けて、裾の下からだけ見せる
    skirt_ruffle(f, "tier_white", low + 0.018, s["frill_w"] + 0.012, white_look(cfg), -0.014, 21, 0.34)
    skirt_ruffle(f, "tier_white_up", low + 0.034, s["frill_w"] + 0.010, white_look(cfg), -0.007, 18, 0.38)


# ===== エプロンの前掛け =====
# {
#   "責務": {"apron_rows": "前掛けの布をスカートの前に垂らした格子にする"},
#   "処理": ["丸い裾の形を取る", "下の服の外へ出し、上の段より内側へ戻らないようにする", "折りじわを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の BVH 木", "cfg": "設定"},
#   "戻り値": {"rows": "布の格子"}
# }
def apron_rows(f, tree, cfg):
    s = cfg["apron_skirt"]
    rows, radius = [], [0.0] * 121
    # 73 段 x 121 点。裾は両端が上がる丸い形
    for j in range(73):
        t = j / 72
        row = []
        for i in range(121):
            u = i / 60 - 1
            z = f.z(s["top_z"] + (s["low_z"] + s["round"] * u ** 4 - s["top_z"]) * t)
            half = s["top_half"] + (s["low_half"] - s["top_half"]) * t ** 0.8
            center = Vector((0, f.cy, z))
            # 列ごとに、上の段までの最大の半径を引き継いで、スカートの外へ置く
            d = Vector((u * half, 0.14, 0)).normalized()
            radius[i] = max(radius[i], (f._ray(tree, center, d, 0.6) or 0.08) + s["gap"])
            row.append(center + d * radius[i])
        rows.append(row)
    # 縦方向にならしてから、じわを足す
    cols = [C.smooth_points(list(c), 8) for c in zip(*rows)]
    rows = [list(r) for r in zip(*cols)]
    rows = D.fold_rows(rows, D.apron_creases(), False, lambda p: Vector((p.x, p.y - f.cy, 0)), over=True)
    # じわの谷がスカートへ沈まないようにする
    return [[C.outside(f, tree, p, 0.005) for p in r] for r in rows]


# {
#   "責務": {"edge_directions": "格子の布の左右と下の縁の道と、外へ伸びる向きを返す"},
#   "処理": ["左を下り下辺を通って右を上る点を並べる", "内側の隣の点との差を向きにする", "向きをならす"],
#   "引数": {"rows": "布の格子"},
#   "戻り値": ["縁の点", "外へ伸びる向き"]
# }
def edge_directions(rows):
    # path は左の辺 → 下の辺 → 右の辺。inner は内側の点で、差から外向きを作る
    path = [r[0] for r in rows] + rows[-1][1:-1] + [r[-1] for r in rows[::-1]]
    inner = [r[8] for r in rows] + rows[-10][1:-1] + [r[-10] for r in rows[::-1]]
    outs = [(a - b).normalized() for a, b in zip(path, inner)]
    return C.smooth_points(path, 8), C.smooth_points(outs, 100)


# {
#   "責務": {"apron_skirt": "エプロンの前掛けと2重の裾フリルを作る"},
#   "処理": ["しわのある布を垂らす", "大きい裾フリルを付ける", "根元に小さいフリルを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": []
# }
def apron_skirt(f, cfg):
    s = cfg["apron_skirt"]
    # スカートと身頃の当たり判定の外に、前掛けを張る
    tree = C.surface_tree(pick(f, "skirt", "hem", "body"))
    rows = apron_rows(f, tree, cfg)
    f.grid("apron", rows, white_cloth(f, cfg), f.skirt_weights, 0.0009, loop=False, part="apron", hang=True)
    path, outs = edge_directions(rows)
    # 腰帯に隠れる高さにはフリルを付けない
    shown = [i for i, q in enumerate(path) if q.z <= f.z(1.016)]
    path, outs = [path[i] for i in shown], [outs[i] for i in shown]
    # 裾と左右に、幅の広いフリルと、その上の狭いフリルを重ねる
    keep = lambda p: C.outside(f, tree, p, 0.006)
    radial = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in path]
    C.ruffle(f, "apron_frill", path, outs, radial, s["frill_w"], 12, white_look(cfg), f.skirt_weights,
             depth=0.14, over=True, hang=True, keep=keep)
    over = [p + n * 0.0008 for p, n in zip(path, radial)]
    C.ruffle(f, "apron_frill_up", over, outs, radial, s["frill_w"] * 0.45, 18, white_look(cfg), f.skirt_weights,
             depth=0.2, over=True, hang=True, keep=lambda p: C.outside(f, tree, p, 0.007))


# ===== 胸当て =====
# {
#   "責務": {"bib_rows": "胸の丸みに沿う胸当ての格子を返す"},
#   "処理": ["身頃の前面へ載せる", "縦の段差をならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "身頃の外へ載せる関数", "cfg": "設定"},
#   "戻り値": {"rows": "布の格子 (下 → 上)"}
# }
def bib_rows(f, lay, cfg):
    s = cfg["bib"]
    rows = []
    # 49 段 x 65 点。上ほど幅を変えながら、服の表面に載せる
    for j in range(49):
        t = j / 48
        half = s["low_half"] + (s["top_half"] - s["low_half"]) * t ** 0.7
        z = f.z(s["low_z"] + (s["top_z"] - s["low_z"]) * t)
        row = []
        for i in range(65):
            u = i / 32 - 1
            row.append(lay(Vector((u * half, 0.3, z)), s["gap"]))
        rows.append(row)
    # 縦方向にならして、下の服の凹凸を拾いすぎないようにする
    cols = [C.smooth_points(list(c), 10) for c in zip(*rows)]
    return [list(r) for r in zip(*cols)]


# {
#   "責務": {"bib_frill": "胸当ての上端に上下2枚のフリルを付ける"},
#   "処理": ["上へ立つ小さいフリル", "下へ垂れるフリル"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "path": "上端の点", "lay": "身頃の外へ載せる関数", "cfg": "設定"},
#   "戻り値": []
# }
def bib_frill(f, path, lay, cfg):
    # 胸当て自体も下の布に数える (しわの山がフリルを突き抜けないように)
    lay = T.layer(f, pick(f, "body", "collar") + [o for o in pick(f, "apron") if o.name.endswith("_bib")])
    w = cfg["bib"]["frill_w"]
    # 上向きの短いフリルと、下向きの長いフリルの 2 枚
    n = len(path)
    front = [Vector((0, 1, 0))] * n
    # 胸当てのしわの山より手前に置き、フリルがちぎれて見えないようにする
    keep = lambda p: Vector((p.x, max(p.y, lay(Vector((p.x, 0.3, p.z)), 0.008).y), p.z))
    lifted = [p + Vector((0, 0.0008, 0)) for p in path]
    C.ruffle(f, "bib_frill_up", lifted, [Vector((0, 0.15, 1))] * n, front, w * 0.55, 9, white_look(cfg), "torso",
             depth=0.18, over=True, lobe=0.10, keep=keep)
    C.ruffle(f, "bib_frill", [p + Vector((0, 0.0016, 0)) for p in path], [Vector((0, 0.1, -1))] * n, front, w,
             8, white_look(cfg), "torso", depth=0.2, over=True, lobe=0.14, keep=keep)


# {
#   "責務": {"apron_bib": "胸当て (しわと縫い目とフリルつき) を作る"},
#   "処理": ["腰と脇から走るしわのある布を張る", "上端にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def apron_bib(f, top, cfg):
    # 服と衿の帯の上に胸当ての格子を作り、じわを付ける
    lay = T.layer(f, [top] + [o for o in pick(f, "collar") if "eri_band" in o.name])
    rows = D.fold_rows(bib_rows(f, lay, cfg), D.bib_creases(), False, lambda p: Vector((0, 1, 0)), over=True)
    # 縫い目と縁の線を布に描いて張り、上端にフリルを付ける
    ops = tuple(("vline", u, 0.003, cfg["white_edge"], True) for u in (0.30, 0.70))
    ops += tuple(("vline", u, 0.014, cfg["white_edge"], 0) for u in (0.006, 0.994))
    f.grid("bib", rows, white_cloth(f, cfg, ops), "torso", 0.0009, loop=False, part="apron")
    bib_frill(f, rows[-1], lay, cfg)


# ===== 肩ひもと肩フリル =====
# {
#   "責務": {"strap_path": "肩ひもが通る胸当てから背中の腰までの点列を返す"},
#   "処理": ["前を上がる", "肩の上を越える", "背中で交差して反対の腰へ下りる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "身頃の外へ載せる関数", "s": "左右の向き", "cfg": "設定"},
#   "戻り値": {"path": "点の一覧"}
# }
def strap_path(f, lay, s, cfg):
    # 前は胸当てを下から上へ → 肩の上 → 背中を斜めに下りて反対側へ
    x, gap = cfg["strap"]["x"], cfg["strap"]["gap"]
    zs = (1.10, 1.13, 1.17, 1.22, 1.27, 1.31, 1.345)
    front = [lay(Vector((s * x, 0.3, f.z(z))), gap) for z in zs]
    top = [lay(Vector((s * x, f.cy + y, f.z(1.43))), gap) for y in (0.035, 0.0, -0.035)]
    # 背中で交差させて反対側の腰へ。重なる所は片方を 0.8mm 高くする
    lift = gap + (0.0008 if s < 0 else 0.0)
    back = [lay(Vector((s * x * k, -0.3, f.z(z))), lift) for z, k in
            ((1.34, 0.90), (1.28, 0.55), (1.22, 0.10), (1.16, -0.35), (1.09, -0.66))]
    return front + top + back


# {
#   "責務": {"shoulder_frame": "肩ひもの道を細かくし、面の外向きと合わせて返す"},
#   "処理": ["等間隔に取り直してならす", "各点の面の法線を求める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lay": "身頃の外へ載せる関数", "s": "左右の向き", "cfg": "設定"},
#   "戻り値": ["点の列", "法線の列"]
# }
def shoulder_frame(f, lay, s, cfg):
    # 道を 72 点に取り直してならし、各点の面の外向きも求める
    path = C.smooth_points(f.V.resample(strap_path(f, lay, s, cfg), 72), 8)
    normals = C.smooth_points([(lay(p, 0.02) - lay(p, 0.0)).normalized() for p in path], 10)
    return path, normals


# {
#   "責務": {"over_sleeve": "肩のフリルの点が袖の付け根の筒の中へ入らないようにする関数を返す"},
#   "処理": ["腕の軸からの距離を測る", "筒より内側なら放射方向へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "cfg": "設定", "gap": "浮かせる距離"},
#   "戻り値": {"keep": "点を受けて外へ出した点を返す関数"}
# }
def over_sleeve(f, s, cfg, gap):
    # 袖の付け根の位置と高さを取る
    spec = cfg["sleeve"]
    start = f.arm_x[1] + spec["start"]
    height = f.arm.data.bones["J_Bip_%s_UpperArm" % ("R" if s > 0 else "L")].head_local.z

    # {
    #   "責務": {"keep": "1点を袖の筒の外へ出す"},
    #   "処理": ["袖のある範囲だけ、軸からの距離を広げる"],
    #   "引数": {"p": "点"},
    #   "戻り値": {"point": "直した点"}
    # }
    def keep(p):
        axis = Vector((p.x, f.arm_y, height))
        out = p - axis
        # 付け根の外側ほど強く効かせて、段差を作らない
        weight = T.smooth01((s * p.x - start + 0.012) / 0.024)
        short = spec["root_r"] + gap - out.length
        return p + out.normalized() * (short * weight) if short > 0 and weight > 0 else p

    return keep


# {
#   "責務": {"shoulder_ruffles": "肩で一番広がる2段の大きなフリルを付ける"},
#   "処理": ["肩の上ほど丈を長く、向きを上げる", "身頃と袖の外へ出す", "下の大きい段と上の小さい段を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "path": "肩ひもの道", "normals": "面の外向き", "s": "左右の向き", "cfg": "設定"},
#   "戻り値": []
# }
def shoulder_ruffles(f, path, normals, s, cfg):
    width = cfg["strap"]["frill_w"]
    last = len(path) - 1
    # peak は道の中ほどで 1。肩の上ほどフリルを真横へ開き、幅も広くする
    peak = [math.sin(math.pi * i / last) ** 2 for i in range(len(path))]
    outs = [Vector((s, 0.0, 0.05 + 0.75 * k)).normalized() for k in peak]
    size = lambda u: 0.30 + 0.70 * math.sin(math.pi * min(max(u, 0.02), 0.98)) ** 1.6
    # 身頃のしわの山がフリルを突き抜けて角ばった切れ端にならないよう、身頃の外へも出す
    under = pick(f, "body") + [o for o in pick(f, "apron") if o.name.endswith("_bib")]
    stay = C.stay_over(under, Vector((0, f.cy, f.z(1.22))), 0.004)
    wide, small = over_sleeve(f, s, cfg, 0.002), over_sleeve(f, s, cfg, 0.005)
    # 肩の頂上 (道の後ろ寄り) は波が上下に立ってくしゃくしゃに見えるので浅くする
    flat = lambda u: 1.0 - 0.75 * T.smooth01((u - 0.58) / 0.14)
    # 大きいフリルの上に、小さいフリルをもう 1 段重ねる
    C.ruffle(f, "strap_frill%d" % s, path, outs, normals, lambda u: width * size(u), 8, white_look(cfg),
             "torso", depth=lambda u: 0.18 * flat(u), over=True, lobe=0.08, keep=lambda p: stay(wide(p)),
             soften=14)
    over = [p + n * 0.003 for p, n in zip(path, normals)]
    lifted = [(o + n * 0.3).normalized() for o, n in zip(outs, normals)]
    C.ruffle(f, "strap_frill_up%d" % s, over, lifted, normals, lambda u: width * 0.56 * size(u) * flat(u), 11,
             white_look(cfg), "torso", depth=lambda u: 0.14 * flat(u), over=True, lobe=0.07,
             keep=lambda p: stay(small(p)),
             soften=14)


# {
#   "責務": {"apron_straps": "平たい肩ひもと肩フリルを左右に作る"},
#   "処理": ["胸当てと身頃の上に道を取る", "身頃の外へ出した幅のある肩ひもを張る", "肩フリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def apron_straps(f, top, cfg):
    bib = [o for o in pick(f, "apron") if o.name.endswith("_bib")]
    # 胸当ての上に載せて、肩ひもとフリルが胸当てを出入りしないようにする
    lay = T.layer(f, [top] + bib + [o for o in pick(f, "collar") if "eri_band" in o.name])
    cloth = white_cloth(f, cfg, (("vline", 0.5, 0.012, cfg["white_edge"], True),
                                 ("vline", 0.04, 0.08, cfg["white_edge"], 0)))
    for s in (1, -1):
        path, normals = shoulder_frame(f, lay, s, cfg)
        # 左右ごとに、幅 5 点の帯を道に沿って作る
        rows = [[lay(p + Vector((s * dx, 0, 0)), cfg["strap"]["gap"] + 0.0004)
                 for dx in (-0.014, -0.007, 0, 0.005, 0.008)]
                for p in path]
        # 肩の上で身頃の角が肩ひもを突き抜けないようにする
        stay = C.stay_over(pick(f, "body"), Vector((0, f.cy, f.z(1.22))), 0.0035)
        rows = [[stay(p) for p in row] for row in rows]
        f.grid("strap%d" % s, rows, cloth, "torso", 0.0008, loop=False, part="apron")
        # フリルは肩まわりだけ (背中で交差する所には付けない)
        shoulder_ruffles(f, path[:47], normals[:47], s, cfg)


# ===== 腰帯 =====
# {
#   "責務": {"apron_waist": "しわと縁取りのある白い腰帯を一周させる"},
#   "処理": ["下の服の外に段を積む", "脇と結び目から走るしわを形で付けて帯を張る", "上下の縁は画像に描く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": {"belt": "腰帯のオブジェクト"}
# }
def apron_waist(f, cfg):
    # 下の服の外を回る輪を 33 段作り、じわを付けて、上下の縁の線入りで張る
    under = pick(f, "body", "skirt", "hem") + [o for o in pick(f, "apron") if o.name.endswith(("_bib", "_apron"))]
    rows = [sash_ring(f, under, cfg, j / 32) for j in range(33)]
    rows = D.fold_rows(rows, D.sash_creases(), True, lambda p: Vector((p.x, p.y - f.cy, 0)), over=True)
    edges = (("hline", 0.02, 0.05, cfg["white_edge"], 0), ("hline", 0.98, 0.05, cfg["white_edge"], 0))
    belt = f.grid("waist", rows, white_cloth(f, cfg, edges), "torso", 0.0008, part="sash")
    return belt


# {
#   "責務": {"sash_ring": "腰帯の1段を、下の服の外を回る輪にする"},
#   "処理": ["段の高さと上下の近くで下の服を測る", "一番外に合わせてならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "under": "下の服", "cfg": "設定", "t": "帯の下から上への割合"},
#   "戻り値": {"ring": "点の一覧"}
# }
def sash_ring(f, under, cfg, t):
    w = cfg["waist"]
    z = f.z(w["z0"] + (w["z1"] - w["z0"]) * t)
    # 上下に少しずらした 5 か所で測り、一番外の半径を使う
    tries = [K.ring_on(f, under, z + dz, 0.0045, n=160) for dz in (-0.008, -0.004, 0.0, 0.004, 0.008)]
    center = Vector((0, f.cy, z))
    outs = tries[2][1]
    radius = [max((pts[i] - Vector((0, f.cy, pts[i].z))).length for pts, _ in tries) for i in range(160)]
    # 隣とならして 8 回。元の半径より内へは入れない
    for _ in range(8):
        soft = [(radius[i - 1] + 2 * radius[i] + radius[(i + 1) % 160]) / 4 for i in range(160)]
        radius = [max(a, b) for a, b in zip(soft, radius)]
    swell = math.sin(math.pi * t) * 0.0015
    return [center + o * (r + swell) for o, r in zip(outs, radius)]


# ===== 背中のリボン =====
# {
#   "責務": {"bow_loop": "後ろリボンの片方の輪を作る"},
#   "処理": ["結び目から外へ出て戻る布を、先ほど幅広にして張る", "結び目に向かうしわを入れる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "結び目の位置", "s": "左右の向き", "cfg": "設定"},
#   "戻り値": []
# }
def bow_loop(f, c, s, cfg):
    # 29 段 x 13 点。out は結び目からの出方で、中ほどが一番外
    length = cfg["back_bow"]["width"]
    rows = []
    for i in range(29):
        u = i / 28
        out = math.sin(math.pi * u) ** 0.6
        side = math.cos(math.pi * u)
        row = []
        for k in range(13):
            v = k / 6 - 1
            fold = 0.007 * math.cos(v * math.pi * 2.5) * (1 - out * 0.6)
            z = v * (0.012 + 0.036 * out) + side * 0.030 * out + 0.028 * out
            row.append(c + Vector((s * length * out, -0.016 - 0.016 * side - fold, z)))
        rows.append(row)
    # 上下の縁に線を入れた白い布で、輪の帯を張る
    cloth = white_cloth(f, cfg, (("hline", 0.06, 0.008, cfg["white_edge"], 0),
                                 ("hline", 0.94, 0.008, cfg["white_edge"], 0)))
    f.grid("back_bow_loop%d" % s, rows, cloth, "torso", 0.0009, loop=False, part="sash", swap=True)


# {
#   "責務": {"bow_tail": "後ろリボンの長い垂れを、先を切り込んで作る"},
#   "処理": ["結び目から外下へ流れる道を作る", "先ほど幅広にしてねじる", "スカートの外へ出す", "縁は画像に描く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "結び目の位置", "s": "左右の向き", "tree": "下の服の BVH 木", "cfg": "設定"},
#   "戻り値": []
# }
def bow_tail(f, c, s, tree, cfg):
    b = cfg["back_bow"]
    # c (結び目) から裾の方の高さ tail_z まで垂らす
    drop = c.z - f.z(b["tail_z"])
    rows = []
    for i in range(33):
        u = i / 32
        mid = c + Vector((s * (0.02 + b["tail_out"] * u ** 0.8), -0.02 - 0.05 * math.sin(math.pi * u * 0.5),
                          -drop * u ** 1.1))
        # 下ほど幅を広げ、先は中央を上げて切り込みにする。スカートの外へ出す
        half = 0.016 + 0.024 * u
        row = []
        for k in range(9):
            v = k / 4 - 1
            notch = 0.035 * (1 - abs(v)) * max(u - 0.75, 0) / 0.25
            wave = 0.007 * math.sin(u * 11 + v * 2.2) * u
            p = mid + Vector((s * v * half * 0.9, -wave - 0.004 * math.cos(v * 4.7),
                              v * half * 0.55 * s * s + notch))
            row.append(C.outside(f, tree, p, 0.008))
        rows.append(row)
    edges = tuple(("vline", u, 0.04, cfg["white_edge"], 0) for u in (0.02, 0.98))
    f.grid("back_bow_tail%d" % s, rows, white_cloth(f, cfg, edges), f.skirt_weights, 0.0009, loop=False,
           part="sash",
           hang=True, swap=True)


# {
#   "責務": {"back_bow": "腰帯の後ろに大きなリボンを結ぶ"},
#   "処理": ["帯の背面の点を取る", "左右の輪と垂れを作る", "結び目を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "belt": "腰帯", "cfg": "設定"},
#   "戻り値": []
# }
def back_bow(f, belt, cfg):
    b = cfg["back_bow"]
    c = f.surface(belt, 0.0, f.z(b["z"]), front=False, gap=b["gap"])
    # 腰帯の後ろの点が取れない時は何もしない
    if not c:
        return
    tree = C.surface_tree(pick(f, "skirt", "hem"))
    # 左右の輪と垂れ、最後に中央の結び目
    for s in (1, -1):
        bow_loop(f, c, s, cfg)
        bow_tail(f, c, s, tree, cfg)
    knot = [c + Vector((0, -0.028, z)) for z in (-0.026, -0.012, 0.0, 0.012, 0.026)]
    f.tube("back_bow_knot", knot, 0.019, white_cloth(f, cfg), "torso", part="sash")


# ===== 足元と上着 =====
# {
#   "責務": {"legwear": "白いニーハイと靴を作る"},
#   "処理": ["靴下を作る", "ベルト付きの靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": []
# }
def legwear(f, cfg):
    T.socks(f, cfg["sock"], top_z=cfg["socks"]["top_z"])
    T.shoes(f, color=cfg["shoe"], sole_color=cfg["black"], style="strap")


# {
#   "責務": {"upper_wear": "桃色の上着 (身頃・衿・袖) を作る"},
#   "処理": ["身頃を作り下着の分をふくらませる", "衿合わせ", "背中と脇の縫い目と身八つ口", "腰紐", "左右の袖"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cfg": "設定"},
#   "戻り値": {"top": "身頃"}
# }
def upper_wear(f, cfg):
    # 身頃を作り、下着の分を入れてから、衿・背中の線・脇の開き・腰ひも・袖を付ける
    top = kimono_body(f, cfg)
    # 下着の分のふくらみを先に入れる (後から入ると衿やエプロンを突き抜ける)
    T.clear_under(f, [top])
    K.kimono_collar(f, top, cfg)
    K.back_seams(f, top, cfg)
    K.side_openings(f, top, cfg)
    K.koshi_himo(f, top, cfg)
    for s in (1, -1):
        wide_sleeve(f, s, cfg)
    return top


# ===== エプロンのまとめ =====
# {
#   "責務": {"layer_apron": "エプロンの部品が下の服へ沈まないように重ね順を整える"},
#   "処理": ["前掛けとフリルをスカートと身頃の外へ出す", "胸当ての布を身頃の外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def layer_apron(f):
    # 前掛けと胸当てを、下の服の外へ押し出す
    aprons = pick(f, "apron")
    lower_skirt = [o for o in aprons if "_apron" in o.name]
    C.push_over(f, lower_skirt, pick(f, "skirt", "hem", "body"), 0.001, 1.06)
    bib = [o for o in aprons if o.name.endswith("_bib")]
    C.push_over(f, bib, pick(f, "body"), 0.001, 1.26)
    keep = C.stay_over(pick(f, "body", "collar"), Vector((0, f.cy, f.z(1.15))), 0.0016)
    for v in (v for o in bib for v in o.data.vertices):
        v.co = keep(v.co)


# {
#   "責務": {"apron": "白いエプロン一式を作る"},
#   "処理": ["前掛け", "胸当て", "肩ひも", "帯と後ろの帯結び", "前掛けの紐の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃", "cfg": "設定"},
#   "戻り値": []
# }
def apron(f, top, cfg):
    # 前掛け → 胸当て → 肩ひも → 重ね順の調整 → 腰帯とリボン → ひも
    apron_skirt(f, cfg)
    apron_bib(f, top, cfg)
    apron_straps(f, top, cfg)
    layer_apron(f)
    back_bow(f, apron_waist(f, cfg), cfg)
    strings = white_cloth(f, cfg, tuple(("vline", u, 0.07, cfg["white_edge"], 0) for u in (0.04, 0.96)))
    K.apron_strings(f, pick(f, "body", "skirt", "hem"), cfg, strings)


# ===== 組み立て =====
# {
#   "責務": {"build": "和風メイド服を組み立てる"},
#   "処理": ["上着", "スカートと段フリル", "エプロン", "靴下と靴", "重なりの陰を焼き込む"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    cfg = config()
    top = upper_wear(f, cfg)
    black_skirt(f, cfg)
    skirt_tiers(f, cfg)
    apron(f, top, cfg)
    legwear(f, cfg)
    C.bake_contact_shade(f)
