# ===== このファイルの地図 =====
# 作る物: 黒地に金縁のドレス (身頃と飾り、紫の段フリル、黒い尖った重ね布、腰帯、靴下とブーツ、透ける引き裾、肩掛け、額飾り)
# 呼ばれる順:
#   build
#     upper_wear → bodice → jabot → bodice_gold → (背中の編み上げ)
#     lower_wear → short_skirt → inner_skirt (→ ruffle_tier ← hem_end)
#                → over_petals (→ petal_rows ← ring_point, drop_gem) → belt (→ crescent)
#     legwear → mantle (→ train_rows, sheer) → capelet (→ capelet_frill) → circlet
# 関数の役割:
#   gold_line / star / crescent … 金の線、星、三日月 (共通の部品)
#   bodice / jabot / bodice_gold … 身頃と飾り
#   short_skirt 系 … スカート
#   mantle … 引き裾、capelet … 肩掛け、circlet … 額飾り
# P は _preset_parts、D は _drape_parts (同じフォルダの共通部品)

# 衣装の型: 黒地に金の縁取り、紫の段フリルと透ける引き裾、宝石の飾りのドレス (独自の意匠: 星と三日月)。
"""星月の夜をもとにした独自の幻想ドレス。特定の作品の衣装は写していない。"""
import math
import os
import sys

import numpy as np
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _drape_parts as D
import _preset_parts as P

NAME = "星月の黒金ドレス"
ORDER = 223
BLACK, NIGHT = (46, 38, 62), (98, 62, 150)
GOLD, GOLD_DARK, PURPLE, GEM = (232, 190, 92), (168, 126, 54), (142, 104, 208), (186, 96, 226)
GOLD_LOOK = ("satin", GOLD, GOLD_DARK)


# ===== 共通の飾り部品 =====
# {
#   "責務": {"gold_line": "金の平らな縁取りを通す"},
#   "処理": ["つやのある細い帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "pts": "点列", "r": "半分の幅", "weights": "ウェイト", "closed": "一周するか", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def gold_line(f, name, pts, r, weights="torso", closed=False, part="trim", hang=False):
    P.trim(f, name, pts, r, GOLD, weights, closed, part, hang, gloss=0.7)


# {
#   "責務": {"star": "厚みの無い金の星を面の上に置く"},
#   "処理": ["正面の向きから軸を作る", "中心と尖りを結んだ面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "normal": "正面の向き", "size": "半径", "weights": "ウェイト", "points": "尖りの数", "part": "部品の分類", "hang": "腰から垂れるか"},
#   "戻り値": []
# }
def star(f, name, c, normal, size, weights="torso", points=4, part="trim", hang=False):
    # 面の向きから、横 r・縦 u・手前 n の軸を作る
    r, u, n = P.bow_axes(normal)
    ring = []
    # 外の点と内の点を交互に置いて星形にし、中心は少し手前へ出して張る
    for i in range(points * 2):
        a = math.pi * i / points
        d = size * (1.0 if i % 2 == 0 else 0.34)
        ring.append(c + r * math.sin(a) * d + u * math.cos(a) * d)
    f.grid(name, [ring, [c + n * size * 0.22] * len(ring)], f.mat(GOLD, gloss=0.9), weights, 0.0003, part=part,
           hang=hang)


# ===== 身頃と飾り =====
# {
#   "責務": {"bodice": "黒い詰め襟・長袖の身頃と、金縁の広がる袖口を作る"},
#   "処理": ["型の上着を作る", "手首に紫の薄いフリルと金縁の黒いフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    top = T.top(f, BLACK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.037, drape=0.85,
                sleeve_loose=0.010, puff=0.012, placket=False, stitch=NIGHT)
    # 袖口は紫と黒の 2 段のフリル
    P.cuff_ruffle(f, 0.052, ("satin", PURPLE, GOLD), flare=0.50, back=0.004, name="cuff_violet")
    P.cuff_ruffle(f, 0.034, ("satin", BLACK, GOLD), flare=0.42, back=0.024, name="cuff_black")
    return P.bridge_top(f, top)


# {
#   "責務": {"jabot": "詰め襟の下に、金縁の紫の胸当て布と黒いリボンを付ける"},
#   "処理": ["先の尖った布を胸へ沿わせる", "金の縁を重ねる", "襟元にリボンと宝石を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def jabot(f, top):
    # (高さ, 半分の幅) の 4 点で、下がとがった胸当て布の形を決める
    keys = [(1.362, 0.020), (1.325, 0.031), (1.285, 0.036), (1.240, 0.002)]
    # 縦の寄せひだを明暗で見せる
    field = np.array([[D.pleat(i * 1.55) for i in range(13)]] * 2)
    # 明暗を塗った紫の布を身頃の面に張る
    D.surface_panel(f, "jabot", top, keys, D.tone_mat(f, "jabot", (PURPLE, (104, 72, 166), (184, 152, 236)),
                                                      field), 0.0046)
    # 左右の縁に金の帯
    for s in (1, -1):
        path = [(s * half, z) for z, half in keys]
        D.surface_band(f, "jabot_gold", top, path, (0.004, 0.0065, 0.004), f.mat(GOLD, gloss=0.8), gap=0.0062)
    # 布の上端にリボンと宝石
    knot = D.chest_point(f, top, 0.0, f.z(1.352), 0.012)
    P.big_bow(f, "neck_bow", knot, (0, 1, 0.15), 0.030, P.cloth(f, "satin", BLACK), "torso", tail=0.045,
              part="trim")
    P.gem(f, "neck_gem", knot + Vector((0, 0.006, 0)), 0.0070, GEM)


# {
#   "責務": {"bodice_gold": "胸の下に、体に沿う幅の広い金の飾り帯と石座を付ける"},
#   "処理": ["胸を下から受ける弓形の帯を張る", "中央から上へ巻く飾りを足す", "腰へ向かう帯を足す", "宝石の台と石を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def bodice_gold(f, top):
    # 左右対称に、胸の下の弧・巻いた形・腰の線の 3 本の金の帯を置く
    m = f.mat(GOLD, gloss=0.8)
    for s in (1, -1):
        arc = [(s * 0.092, 1.245), (s * 0.072, 1.200), (s * 0.040, 1.178), (s * 0.016, 1.182), (0.0, 1.170)]
        D.surface_band(f, "under_gold", top, arc, (0.003, 0.012, 0.010), m)
        curl = [(s * 0.004, 1.200), (s * 0.018, 1.222), (s * 0.036, 1.228), (s * 0.048, 1.216), (s * 0.040, 1.208)]
        D.surface_band(f, "curl_gold", top, curl, (0.008, 0.006, 0.0015), m)
        low = [(s * 0.066, 1.165), (s * 0.038, 1.140), (s * 0.014, 1.128), (0.0, 1.103)]
        D.surface_band(f, "waist_gold", top, low, (0.002, 0.007, 0.009), m)
    # 中央に石座を張り、胸の宝石を載せる
    setting = [(1.222, 0.0015), (1.190, 0.018), (1.148, 0.0015)]
    D.surface_panel(f, "gem_setting", top, setting, m, 0.0060)
    c = D.chest_point(f, top, 0.0, f.z(1.190), 0.0075)
    P.gem(f, "chest_gem", c, 0.0100, GEM)


# ===== スカートの長さ =====
# {
#   "責務": {"hem_end": "向きごとのスカートの長さを、前を短く後ろを長くして返す"},
#   "処理": ["前向きの成分で裾の割合を混ぜる"],
#   "引数": {"out": "外向き"},
#   "戻り値": {"end": "腰から裾までの割合"}
# }
def hem_end(out):
    # 向き (out.y) が後ろほど大きい値を返す。前は 0.66 倍の長さ
    return 0.66 + 0.34 * T.smooth01((0.85 - out.y) / 1.7)


# ===== 紫の内側フリル =====
# {
#   "責務": {"ruffle_tier": "紫の内側フリルの1段を、丸いひだと明暗を付けて張る"},
#   "処理": ["前後で長さの違う輪を積む", "裾へ向かって深いひだを寄せる", "裾に明るい縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "bell": "輪を返す関数", "span": "長さに対する (上端, 下端) の割合", "lift": "(上端, 下端) の浮き", "waves": "ひだの数", "depth": "深さ", "colors": "(地, 谷, 山) の色"},
#   "戻り値": []
# }
def ruffle_tier(f, name, bell, span, lift, waves, depth, colors):
    rows, field = [], []
    # 21 段。各点は向きごとの長さ (end) に合わせて裾の位置を変える
    for j in range(21):
        s = j / 20
        row, tone = [], []
        for i in range(P.N):
            out = bell(0.0)[1][i]
            end = hem_end(out)
            ring = bell(end * (span[0] + (span[1] - span[0]) * s))[0]
            x = 2 * math.pi * i / P.N
            # h はひだの波。外への浮きは下の段ほど大きく、裾は上下にも波打つ
            h = D.pleat(waves * x + 1.8 * math.sin(3 * x + len(name)) + 1.1 * math.sin(7 * x))
            off = lift[0] + (lift[1] - lift[0]) * s + h * depth * (0.2 + 0.8 * s ** 0.8)
            row.append(ring[i] + out * off + Vector((0, 0, -0.008 * h * s ** 3)))
            tone.append(h)
        # 一周が閉じるように、最初の点を末尾にもう一度足す
        rows.append(row + [row[0]])
        field.append(tone + [tone[0]])
    # 明暗を塗った布で張り、裾に線を通す
    m = D.tone_mat(f, name, colors, np.array(field))
    f.grid(name, rows, m, f.skirt_weights, 0.0007, loop=False, part="hem", hang=True)
    P.trim(f, name + "_line", rows[-1][:-1], 0.0022, colors[2], f.skirt_weights, True, "hem", True)


# {
#   "責務": {"inner_skirt": "紫の内側スカートを3段のフリルで重ねる"},
#   "処理": ["腰から中ほどの下地を張る", "中の段を重ねる", "裾の段を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def inner_skirt(f, bell):
    # 上、中、裾の 3 段。下の段ほど明るい紫にする
    ruffle_tier(f, "frill_top", bell, (0.0, 0.64), (0.0, 0.012), 14, 0.008,
                ((98, 62, 150), (66, 40, 108), (128, 90, 186)))
    ruffle_tier(f, "frill_mid", bell, (0.56, 0.82), (0.006, 0.030), 20, 0.014,
                ((142, 104, 208), (102, 70, 164), (180, 146, 236)))
    ruffle_tier(f, "frill_hem", bell, (0.77, 1.0), (0.012, 0.046), 24, 0.018,
                ((198, 168, 238), (150, 116, 204), (230, 212, 252)))


# ===== 黒い尖った重ね布 =====
# {
#   "責務": {"ring_point": "正面からの角度で、ふくらませた重ね布の1点を返す"},
#   "処理": ["角度の両隣の輪の点を混ぜる", "高さに応じて外へふくらませる"],
#   "引数": {"bell": "輪を返す関数", "deg": "正面からの角度", "t": "腰からの割合", "lift": "浮き"},
#   "戻り値": ["点", "外向き"]
# }
def ring_point(bell, deg, t, lift):
    # 輪の中で一番前の番号 front と、角度が増える向き sense を調べる
    ring, outs = bell(t)
    front = max(range(P.N), key=lambda i: outs[i].y)
    sense = 1 if outs[(front + 10) % P.N].x > 0 else -1
    # 角度を番号に直し、隣の点との間を補間する
    x = front + sense * deg / 360 * P.N
    i, k = int(math.floor(x)) % P.N, x - math.floor(x)
    out = outs[i].lerp(outs[(i + 1) % P.N], k).normalized()
    return ring[i].lerp(ring[(i + 1) % P.N], k) + out * lift, out


# {
#   "責務": {"petal_rows": "先の尖った重ね布1枚の格子を返す"},
#   "処理": ["中央が長い下端を決める", "裾へ向かってふくらませる", "丸い縦ひだを足す"],
#   "引数": {"bell": "輪を返す関数", "mid": "中心の角度", "half": "半分の角度"},
#   "戻り値": ["上から下の格子", "明暗の配列"]
# }
def petal_rows(bell, mid, half):
    # 25 段 x 29 点。mid は布の中心の角度、half は半分の幅
    rows, field = [], []
    for j in range(25):
        s = j / 24
        row, tone = [], []
        for i in range(29):
            v = i / 14 - 1
            # 上の方は幅を少し狭くする
            deg = mid + half * v * (0.80 + 0.20 * min(s * 2, 1.0))
            end = hem_end(ring_point(bell, deg, 0.0, 0.0)[1])
            # 中央 (v = 0) ほど長く下げて、先をとがらせる
            t = s * end * (0.47 + 0.34 * (1 - abs(v)) ** 1.3)
            h = math.cos(v * math.pi * 2.5)
            # 腰では帯の下へ沿わせ、下へ行くほど内側フリルの外へ大きく浮かせる
            lift = 0.010 + 0.052 * s ** 0.7 + h * 0.008 * s
            row.append(ring_point(bell, deg, t, lift)[0])
            tone.append(h * min(s * 2.5, 1.0))
        rows.append(row)
        field.append(tone)
    return rows, np.array(field)


# {
#   "責務": {"drop_gem": "重ね布の先に下げる、しずく形の宝石を作る"},
#   "処理": ["金の留め金を置く", "下がふくらむしずくを回転体で作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tip": "吊る位置", "out": "外向き"},
#   "戻り値": []
# }
def drop_gem(f, tip, out):
    # 布の先の少し外に、金の留めを付ける
    top = tip + out * 0.006
    f.button("drop_cap", top, out, 0.0075, f.mat(GOLD, gloss=0.9), f.skirt_weights, part="hem", hang=True)
    # (下がる量, 太さ) の輪を積んで、しずく形にする
    rows = []
    for z, r in ((0.004, 0.0012), (0.012, 0.0035), (0.022, 0.0085), (0.030, 0.0095), (0.037, 0.0065),
                 (0.040, 0.001)):
        rows.append([top + Vector((math.cos(a) * r, math.sin(a) * r, -z))
                     for a in (2 * math.pi * k / 14 for k in range(14))])
    f.grid("drop_gem", rows, f.mat(GEM, gloss=1.0), f.skirt_weights, 0.0005, part="hem", hang=True)


# {
#   "責務": {"over_petals": "黒い尖った重ね布を、金の太い縁と細い線と宝石で飾る"},
#   "処理": ["前を開けて5枚張る", "左右と下の縁に金の帯を重ねる", "内側に細い金の線を通す", "先に宝石を下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def over_petals(f, bell):
    # 前の左右、脇の左右、後ろの 5 枚
    gold = f.mat(GOLD, gloss=0.3)
    for k, (mid, half) in enumerate(((46, 35), (-46, 35), (112, 34), (-112, 34), (180, 36))):
        rows, field = petal_rows(bell, mid, half)
        m = D.tone_mat(f, "petal%d" % k, (BLACK, (28, 22, 42), (80, 64, 110)), field)
        f.grid("petal%d" % k, rows, m, f.skirt_weights, 0.0007, loop=False, part="skirt", hang=True)
        # 左右の縁と裾に金の太い縁
        for edge, inner, width in (([r[0] for r in rows], [r[3] for r in rows], 0.008),
                                   ([r[-1] for r in rows], [r[-4] for r in rows], 0.008),
                                   (rows[-1], rows[-4], 0.010)):
            D.edge_band(f, "petal_edge", edge, inner, width, gold, f.skirt_weights, "hem", True)
        # 裾の少し上に細い金の線
        line = [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0025 for p in rows[-6][3:-3]]
        P.trim(f, "petal_line", line, 0.0016, GOLD, f.skirt_weights, False, "hem", True, gloss=0.8)
        # 裾の中央の点に、しずく形の宝石を下げる
        tip = rows[-1][14]
        drop_gem(f, tip, Vector((tip.x, tip.y - f.cy, 0)).normalized())


# ===== スカート全体と腰帯 =====
# {
#   "責務": {"short_skirt": "前が短く後ろが長い、重なる段でふくらむスカートを作る"},
#   "処理": ["ふくらみのある輪を作る", "紫の内側フリルを重ねる", "黒金の重ね布を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def short_skirt(f):
    # 裾の形を 1 つ決めて、内側フリルと重ね布で共有する
    bell = P.skirt_bell(f, 1.055, 0.42, 0.285, 0.265, power=0.55)
    inner_skirt(f, bell)
    over_petals(f, bell)
    return bell


# {
#   "責務": {"belt": "金の細い腰帯と、三日月の留め飾りを作る"},
#   "処理": ["帯を張る", "前に三日月と宝石を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def belt(f, bell):
    # 腰帯を張り、いちばん前の点に三日月と宝石を置く
    rows = P.waist_belt(f, "waistband", bell, 1.092, P.cloth(f, "satin", NIGHT), GOLD)
    c = max(rows[1], key=lambda p: p.y)
    crescent(f, "belt_moon", Vector((0, c.y + 0.008, c.z + 0.002)), (0, 1, 0), 0.030, "torso", "sash")
    P.gem(f, "belt_gem", Vector((0, c.y + 0.008, c.z + 0.004)), 0.0085, GEM)


# ===== 三日月 =====
# {
#   "責務": {"crescent": "厚みの無い金の三日月を作る"},
#   "処理": ["外の弧と内の弧の間を面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "c": "中心", "normal": "正面の向き", "size": "半径", "weights": "ウェイト", "part": "部品の分類"},
#   "戻り値": []
# }
def crescent(f, name, c, normal, size, weights, part):
    r, u, _ = P.bow_axes(normal)
    outer, inner = [], []
    # 外の弧と、中ほどで内へ寄せた弧の 2 列を作って面にする
    for i in range(33):
        a = math.radians(95 + 350 * i / 32 * 0.5)
        t = math.sin(math.pi * i / 32)
        outer.append(c + r * math.cos(a) * size + u * math.sin(a) * size)
        inner.append(c + r * math.cos(a) * size * (1 - 0.42 * t) + u * (math.sin(a) * size * (1 - 0.42 * t)))
    f.grid(name, [outer, inner], f.mat(GOLD, gloss=0.9), weights, 0.0004, loop=False, part=part)


# ===== 透ける引き裾 =====
# {
#   "責務": {"train_rows": "肩の後ろから流れる、深いひだと波打つ裾を持つ透ける布の格子を返す"},
#   "処理": ["肩は狭く寄せ、下へ行くほど広げる", "丸いひだを深くする", "裾を波打たせて中央を長くする", "下の服より外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "下の服の BVH 木"},
#   "戻り値": ["上から下の格子", "明暗の配列"]
# }
def train_rows(f, tree):
    rows, field, reach = [], [], [0.0] * 97
    # 61 段 x 97 点。reach は列ごとの「ここより内へ入れない」半径
    for j in range(61):
        t = j / 60
        row, tone = [], []
        for i in range(97):
            u = i / 48 - 1
            # low は裾の高さ。端ほど高く、波打たせる
            low = 0.34 + 0.22 * abs(u) ** 1.6 - 0.035 * abs(math.sin(u * 3.5 * math.pi))
            z = f.z(1.385) - (f.z(1.385) - f.z(low)) * t
            a = math.pi + u * (0.92 + 0.40 * t)
            d = Vector((math.sin(a), math.cos(a), 0))
            # h はひだ。下ほど深くする
            h = D.pleat(u * 23 + 1.4 * math.sin(u * 4))
            fold = h * (0.004 + 0.040 * t ** 0.9)
            # 中の服に光線を当て、上の段で当たった半径も引き継いで、服より外にする
            hit = f._ray(tree, Vector((0, f.cy, z)), d, 0.7) or 0.0
            reach[i] = max(reach[i], hit + 0.012)
            r = max(0.092 + 0.33 * t ** 0.75 + fold, reach[i] + max(fold, 0.0) * 0.6)
            row.append(Vector((0, f.cy, z)) + d * r)
            tone.append(h * min(t * 3, 1.0) - 0.25 * (1 - t))
        rows.append(row)
        field.append(tone)
    return rows, np.array(field)


# {
#   "責務": {"sheer": "材質を透ける布にする"},
#   "処理": ["発光の出力に透明を混ぜる"],
#   "引数": {"m": "元の材質", "alpha": "残す濃さ", "name": "新しい材質の名前"},
#   "戻り値": {"m": "透ける材質"}
# }
def sheer(m, alpha, name):
    # 材質の出力の手前に透明の材質を混ぜて、透ける布にする
    new = m.copy()
    new.name = name
    nt = new.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = alpha
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(src, mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return new


# {
#   "責務": {"mantle": "紫の透ける引き裾を、金の裾線と星付きで作る"},
#   "処理": ["ひだの格子に明暗を塗った透ける材質を張る", "両端と裾に細い金の線を通す", "裾に小さな星を散らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def mantle(f):
    # 素の姿勢では袖が真横に伸びているので、袖は当たりの対象にしない
    # 当たりの対象を集め、引き裾の格子と明暗を作る
    under = P.objs(f, "body", "skirt", "hem", "sash", "strap", "collar")
    rows, field = train_rows(f, P.W.surface_tree(under))
    cloth = D.tone_mat(f, "train", ((150, 112, 218), (96, 66, 164), (206, 176, 248)), field)
    # 透ける材質にして、色味と透ける布の目印 (wm_tint, wm_sheer) を付ける
    m = sheer(cloth, 0.66, f.prefix + "_sheer")
    m["wm_tint"] = (0.85, 0.80, 0.95)
    ob = f.grid("mantle", rows, m, "all", 0, loop=False, part="hood")
    ob["wm_sheer"] = True
    # 左右の辺と裾に金の線
    for line, r in (([row[0] for row in rows], 0.0022), ([row[-1] for row in rows], 0.0022), (rows[-1], 0.0034)):
        gold_line(f, "mantle_edge", line, r, "all", False, "trim")
    # 下の方の 2 段に、大小の星を散らす
    for i in range(6, 97, 12):
        for j, size in ((52, 0.015), (43, 0.009)):
            p = rows[j][i + (6 if j == 43 and i < 90 else 0)]
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            star(f, "mantle_star", p + out * 0.002, out, size, "all")


# ===== 肩掛け =====
# {
#   "責務": {"capelet_frill": "肩掛けの裾の下に、薄紫のフリルをのぞかせる"},
#   "処理": ["裾の列から下へ開くフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hem": "肩掛けの裾の点列"},
#   "戻り値": []
# }
def capelet_frill(f, hem):
    # 裾の少し内側から、下向きのフリルを出す
    outs = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in hem]
    path = [p - o * 0.004 for p, o in zip(hem, outs)]
    P.ruffle(f, "capelet_frill", path, [o * 0.45 + Vector((0, 0, -1)) for o in outs], outs, 0.040, 26,
             ("satin", (196, 162, 238), (232, 214, 252)), "all", depth=0.20, part="trim", lobe=0.10)


# {
#   "責務": {"capelet": "前の開いた黒い肩掛けを、金の縁と薄紫のフリルと宝石で作る"},
#   "処理": ["肩を覆う格子を張る", "裾と前端に金の帯を重ねる", "裾の下にフリルを付ける", "前の角に星と宝石を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def capelet(f):
    # 前の開いた肩掛けの格子を作る
    rows = P.cape_rows(f, (0.166, 0.122), (0.135, 0.125), (0.42, 1.00), wave=(16, 0.05))
    gold = f.mat(GOLD, gloss=0.3)
    # 黒い身頃と見分けられるよう、肩掛けは明暗を塗って紫寄りの艶を出す
    # 明暗を塗った紫寄りの布で張る
    field = np.array([[D.pleat(i * 0.55) * j / len(rows) for i in range(len(rows[0]))] for j in range(len(rows))])
    m = D.tone_mat(f, "capelet", ((58, 46, 82), (36, 28, 54), (112, 90, 152)), field)
    f.grid("capelet", rows, m, "all", 0.0009, loop=False, part="trim")
    # 裾と左右の辺に金の縁、下に薄紫のフリル
    for edge, inner, width in ((rows[-1], rows[-4], 0.010), ([r[0] for r in rows], [r[3] for r in rows], 0.007),
                               ([r[-1] for r in rows], [r[-4] for r in rows], 0.007)):
        D.edge_band(f, "capelet_gold", edge, inner, width, gold, "all", "trim", False)
    capelet_frill(f, rows[-1])
    # 前の合わせの左右に、星と宝石の留め飾り
    for p in (rows[-3][2], rows[-3][-3]):
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        star(f, "clasp_star", p + out * 0.005, out, 0.024, "all")
        P.gem(f, "clasp_gem", p + out * 0.008, 0.0075, GEM, "all", out)


# ===== 額飾り =====
# {
#   "責務": {"circlet": "金の額飾りを、三日月と宝石と薄い星付きで作る"},
#   "処理": ["髪の外に沿う弧へ帯を通す", "中央に三日月と宝石を置く", "左右に星を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def circlet(f):
    # 頭の弧を取り、幅 0.011 の金の帯にする
    pts, dirs = P.head_arc(f, tilt=0.55, span=68, gap=0.007)
    head = lambda p: T.HEADW
    rows = [[p + d * 0.002 for p, d in zip(pts, dirs)],
            [p + d * 0.004 + Vector((0, 0, 0.011)) for p, d in zip(pts, dirs)]]
    f.grid("circlet", rows, f.mat(GOLD, gloss=0.9), head, 0.0004, loop=False, part="hat")
    # 中央 (24 番目) に三日月と宝石
    mid = pts[24] + dirs[24] * 0.008
    crescent(f, "circlet_moon", mid + Vector((0, 0, 0.030)), dirs[24], 0.028, head, "hat")
    P.gem(f, "circlet_gem", mid + Vector((0, 0, 0.004)), 0.0085, GEM, head, dirs[24])
    # 左右に大きさの違う星
    for i, size in ((9, 0.015), (16, 0.020), (32, 0.020), (39, 0.015)):
        star(f, "circlet_star", pts[i] + dirs[i] * 0.006 + Vector((0, 0, 0.022)), dirs[i], size, head, part="hat")


# ===== 靴下とブーツ =====
# {
#   "責務": {"legwear": "黒紫の靴下と、金縁のブーツを作る"},
#   "処理": ["靴下", "靴", "筒を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    # 靴下 → 継ぎ目を閉じる → 靴 → 筒を重ねてブーツにする
    T.socks(f, (58, 40, 86), top_z=0.70, band=GOLD, ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=BLACK, sole_color=(40, 30, 48), style="loafer", accent=GOLD, sole_h=0.034, gloss=0.2)
    P.boot_shafts(f, 0.40, BLACK, GOLD)


# ===== 組み立て =====
# {
#   "責務": {"upper_wear": "身頃と飾りを作る"},
#   "処理": ["身頃", "胸の飾り布とリボン", "金の飾り帯", "背中の編み上げ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    top = bodice(f)
    jabot(f, top)
    bodice_gold(f, top)
    P.back_lacing(f, top, 1.11, 1.33, 0.028, GOLD)


# {
#   "責務": {"lower_wear": "スカートと腰まわりを作る"},
#   "処理": ["段を重ねた短めのスカート", "腰帯"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def lower_wear(f):
    bell = short_skirt(f)
    belt(f, bell)


# {
#   "責務": {"build": "星月の黒金ドレスを組み立てる"},
#   "処理": ["上半身", "下半身", "脚", "引き裾と肩掛け", "額飾り", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃 → スカート → 脚
    upper_wear(f)
    lower_wear(f)
    legwear(f)
    # 引き裾と肩掛けは中の服の後に作る。額飾りのあと、陰を焼き込む
    mantle(f)
    capelet(f)
    circlet(f)
    P.finish(f)
