# ===== このファイルの地図 =====
# 作る物: 黒の長袖ロングワンピース、銀の枝の飾り、白フリルエプロン (前掛け、胸当て、腰帯、肩ひも)、黒いヘッドドレス、白タイツ、靴
# 呼ばれる順:
#   build
#     bodice → thorn_brooch (→ thorn_points, thorn_triangles)
#     → long_skirt (→ gathered_rows, flounce)
#     → apron_skirt (→ apron_rows ← apron_fold, apron_frill) → apron_bib → waist_apron
#     → apron_straps (→ lift_front) → (背中の開き) → legwear → (ヘッドドレス)
# 関数の役割:
#   bodice / thorn_* … 身頃と飾り
#   gathered_rows / flounce / long_skirt … ロングスカート
#   apron_* / waist_apron … エプロン
#   lift_front … 肩ひもが胸に沈まないようにする
#   legwear … タイツと靴
# P は _preset_parts、D は _drape_parts (同じフォルダの共通部品)

# 衣装の型: 黒の長袖ロングワンピース、たっぷりした白フリルエプロン、黒いヘッドドレス、白タイツ。
"""クラシックなロングのメイド服。"""
import math
import bmesh
from mathutils.geometry import tessellate_polygon
import os
import sys

import numpy as np
from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _drape_parts as D
import _preset_parts as P

NAME = "クラシックロングメイド"
ORDER = 222
BLACK, BLACK_EDGE = (50, 46, 62), (100, 94, 118)
WHITE, WHITE_EDGE, SILVER = (251, 249, 251), (208, 202, 218), (222, 226, 236)
WHITE_LOOK = ("cotton", WHITE, WHITE_EDGE)
BLACK_LOOK = ("cotton", BLACK, BLACK_EDGE)


# ===== 身頃 =====
# {
#   "責務": {"bodice": "黒い詰め襟・長袖の身頃と、広がる袖口を作る"},
#   "処理": ["型の上着を作る", "手首に黒いフリルと内側の白い細いフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    top = T.top(f, BLACK, hem_z=1.028, sleeve=0.97, ease=0.009, collar="stand", neck=0.037, drape=0.85,
                sleeve_loose=0.015, puff=0.010, placket=False, stitch=BLACK_EDGE)
    # 袖口は、黒い大きなフリルの内側に白い細いフリルを重ねる
    P.cuff_ruffle(f, 0.046, BLACK_LOOK, flare=0.55, back=0.020, name="cuff_black")
    P.cuff_ruffle(f, 0.018, WHITE_LOOK, flare=0.35, back=0.0, name="cuff_white")
    return P.bridge_top(f, top)


# 銀の枝の輪郭 (参考画像を起こして拡大した図の上の座標)
THORN_OUTLINE = [
    (372, 915), (362, 790), (342, 715), (385, 690), (395, 645), (280, 660), (300, 625), (400, 590),
    (425, 545), (440, 515), (340, 485), (380, 470), (455, 485), (500, 450), (525, 410), (480, 350),
    (515, 348), (560, 385), (610, 375), (640, 320), (580, 260), (585, 238), (615, 232), (640, 265),
    (690, 285), (715, 272), (740, 292), (775, 300), (840, 315), (915, 320), (985, 295), (950, 335),
    (870, 345), (785, 345), (770, 362), (705, 375), (665, 405), (695, 410), (640, 440), (600, 448),
    (580, 490), (620, 500), (600, 520), (530, 535), (500, 585), (495, 620), (530, 665), (495, 680),
    (455, 660), (455, 720), (465, 755), (420, 800), (390, 865)]


# ===== 銀の枝の飾り =====
# {
#   "責務": {"thorn_points": "枝の輪郭を、胸の上の位置 (左右, 基準の高さ) に直す"},
#   "処理": ["図の上の横と縦を、胸に置く幅と高さへ縮める"],
#   "引数": {},
#   "戻り値": {"points": "(x, 基準の高さ) の列"}
# }
def thorn_points():
    # 画面の右はキャラの左右の負の向き
    return [(0.054 - (u - 280) / 705 * 0.088, 1.340 - (v - 232) / 683 * 0.082) for u, v in THORN_OUTLINE]


# {
#   "責務": {"thorn_triangles": "輪郭の内側を、胸の丸みに沿える細かさの三角形に分ける"},
#   "処理": ["輪郭を三角形に分ける", "辺を分けて点を増やす"],
#   "引数": {"points": "(x, 高さ) の輪郭"},
#   "戻り値": ["点の列", "面の列"]
# }
def thorn_triangles(points):
    # 輪郭の点を平面に置いて、三角形に分ける
    bm = bmesh.new()
    verts = [bm.verts.new((x, z, 0)) for x, z in points]
    for tri in tessellate_polygon([[Vector((x, z, 0)) for x, z in points]]):
        bm.faces.new([verts[i] for i in tri])
    # 辺を 2 回分割して点を増やす。胸の丸みに沿わせられる細かさにする
    for _ in range(2):
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.verts.index_update()
    out = [(v.co.x, v.co.y) for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return out


# {
#   "責務": {"thorn_brooch": "詰め襟の下から胸へ斜めに伸びる、とげと鉤のある銀の枝の飾りを付ける"},
#   "処理": ["輪郭を三角形に分ける", "各点を身頃の表面へ当てる", "1枚の飾りにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def thorn_brooch(f, top):
    # 各点を身頃の表面に当てる
    points, faces = thorn_triangles(thorn_points())
    on_body = [D.chest_point(f, top, x, f.z(z), 0.0066) for x, z in points]
    # 表面が取れなかった点を含む面は捨ててから、1 枚のメッシュにする
    faces = [face for face in faces if all(on_body[i] is not None for i in face)]
    f.mesh("brooch_thorn", [q or Vector((0, 0, f.z(1.3))) for q in on_body], faces,
           f.mat(SILVER, gloss=0.9), "torso", 0.0005, part="trim")


# ===== ロングスカート =====
# {
#   "責務": {"gathered_rows": "輪の段を、丸いひだの寄った格子にする"},
#   "処理": ["高さごとの輪を取る", "位相を乱したひだを裾へ向かって深くする", "裾を波打たせる"],
#   "引数": {"bell": "輪を返す関数", "span": "(上端, 下端) の割合", "lift": "(上端, 下端) の浮き", "waves": "ひだの数", "depth": "裾のひだの深さ", "seed": "位相のずれ"},
#   "戻り値": ["上から下の格子", "明暗の配列"]
# }
def gathered_rows(bell, span, lift, waves, depth, seed):
    rows, field = [], []
    # 上から下へ 21 段
    for j in range(21):
        s = j / 20
        ring, outs = bell(span[0] + (span[1] - span[0]) * s)
        row, tone = [], []
        # h はひだの波。複数の sin を混ぜて位相を乱し、そろいすぎないようにする
        for i, (p, o) in enumerate(zip(ring, outs)):
            x = 2 * math.pi * i / len(ring)
            h = D.pleat(waves * x + 2.1 * math.sin(3 * x + seed) + 1.3 * math.sin(7 * x + 2 * seed) + 0.6 * s)
            # ひだの深さ amp は裾ほど大きい。off は体から離す量
            amp = depth * (0.25 + 0.75 * s ** 0.8) * (1 + 0.45 * math.sin(5 * x + seed))
            off = lift[0] + (lift[1] - lift[0]) * s ** 0.8 + h * amp
            # 裾の近くは上下にも波打たせる
            row.append(p + o * off + Vector((0, 0, -(0.006 * h + 0.007 * math.sin(9 * x + seed)) * s ** 3)))
            tone.append(h)
        # 一周が閉じるように、最初の点を末尾にもう一度足す
        rows.append(row + [row[0]])
        field.append(tone + [tone[0]])
    return rows, np.array(field)


# {
#   "責務": {"flounce": "ひだを寄せた段フリルを張り、付け根と裾に細い線を通す"},
#   "処理": ["ひだの格子を作る", "明暗を塗った布で張る", "付け根の切り替えと裾の縁を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "bell": "輪を返す関数", "span": "(上端, 下端) の割合", "lift": "(上端, 下端) の浮き", "waves": "ひだの数", "depth": "深さ", "seed": "位相のずれ"},
#   "戻り値": []
# }
def flounce(f, name, bell, span, lift, waves, depth, seed):
    # 格子と明暗を作り、明暗を塗った布で張る
    rows, field = gathered_rows(bell, span, lift, waves, depth, seed)
    m = D.tone_mat(f, name, (BLACK, (27, 24, 37), (68, 62, 88)), field)
    f.grid(name, rows, m, f.skirt_weights, 0.0007, loop=False, part="hem", hang=True)
    # 付け根 (太め) と裾 (細め) に線を通す
    for line, r in ((rows[0], 0.0030), (rows[-1], 0.0016)):
        P.trim(f, name + "_line", line[:-1], r, BLACK_EDGE, f.skirt_weights, True, "hem", True)


# {
#   "責務": {"long_skirt": "黒いロングスカートと、裾の2段の段フリルを作る"},
#   "処理": ["ひだの陰を塗ったスカートを張る", "上の段フリルを重ねる", "下の段フリルを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def long_skirt(f):
    # 裾の形を決めて、本体のひだスカートを上 80% に張る
    bell = P.skirt_bell(f, 1.055, 0.335, 0.300, 0.258, power=0.62)
    rows, field = gathered_rows(bell, (0.0, 0.80), (0.0, 0.004), 13, 0.012, 0.4)
    # 腰の近くは前掛けの下になるので、ひだを立てない
    f.grid("skirt_long", rows, D.tone_mat(f, "skirt", (BLACK, (31, 28, 42), (74, 68, 94)), field * 0.9),
           f.skirt_weights, 0.0006, loop=False, part="skirt", hang=True)
    # 段フリルを上下 2 段重ねる
    flounce(f, "flounce_upper", bell, (0.69, 0.87), (0.012, 0.034), 26, 0.014, 1.7)
    flounce(f, "flounce_lower", bell, (0.83, 1.0), (0.016, 0.050), 24, 0.020, 3.1)
    return bell


# ===== 前掛け =====
# {
#   "責務": {"apron_fold": "前掛けの1点のひだの高さと明暗を返す"},
#   "処理": ["腰帯の下の細かいギャザーを作る", "裾へ向かって深くなる大きいひだを足す"],
#   "引数": {"u": "横の位置 -1..1", "t": "腰帯からの割合"},
#   "戻り値": ["外へ出す距離", "ひだの深さの上限", "明暗 -1..1"]
# }
def apron_fold(u, t):
    # fine は腰帯の下の細かいギャザー (下へ行くと消える)
    fine = D.pleat(u * 38 + 1.6 * math.sin(u * 7)) * max(1 - t / 0.34, 0.0) ** 1.3
    # big は裾へ向かって深くなる大きいひだ
    big = D.pleat(u * 11.5 + 1.2 * math.sin(u * 4.3) + 2.2) * min(t / 0.55, 1.0) ** 1.2
    amp = 0.0036 * max(1 - t / 0.34, 0.0) + 0.0125 * min(t / 0.55, 1.0) ** 1.2
    height = 0.0036 * fine + 0.0125 * big
    return height, amp, max(-1.0, min(1.0, fine * 0.9 + big))


# {
#   "責務": {"apron_rows": "前掛けの布を、ギャザーと大きいひだの付いた格子にする"},
#   "処理": ["裾を丸くした形を取る", "ひだの谷がスカートへ沈まない半径を取る", "引きじわを足してスカートの外へ出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "スカートの BVH 木"},
#   "戻り値": ["上から下の格子", "明暗の配列"]
# }
def apron_rows(f, tree):
    rows, field, radius = [], [], [0.0] * 121
    # 61 段 x 121 点。裾は中央が低く、端が丸く上がる
    for j in range(61):
        t = j / 60
        row, folds = [], []
        for i in range(121):
            u = i / 60 - 1
            z = f.z(1.128 + (0.555 + 0.150 * abs(u) ** 3.5 - 1.128) * t)
            # a は正面からの角度。下の段ほど広く回り込む。スカートに光線を当てて半径を測る
            a = u * (0.86 + 0.26 * t ** 0.7)
            d = Vector((math.sin(a), math.cos(a), 0))
            center = Vector((0, f.cy, z))
            radius[i] = max(radius[i], (f._ray(tree, center, d, 0.6) or 0.08) + 0.008)
            row.append((center, d))
            folds.append(apron_fold(u, t))
        # スカートのひだの谷を拾わないよう、横にならして外側へそろえる
        # 半径を横方向にならしてから、ひだの凹凸を足して点にする
        radius = P.level_radii(radius, 6)
        rows.append([c + d * (r + amp + h) for (c, d), r, (h, amp, _) in zip(row, radius, folds)])
        field.append([tone for _, _, tone in folds])
    # 引きじわを足し、スカートの外へ出す
    rows = P.D.fold_rows(rows, P.D.apron_creases(), False, lambda p: Vector((p.x, p.y - f.cy, 0)))
    return [[P.W.outside(f, tree, p, 0.007) for p in r] for r in rows], np.array(field)


# {
#   "責務": {"apron_frill": "前掛けの左右と裾を、深いギャザーのフリルと切り替え線で縁取る"},
#   "処理": ["左右と下の縁の道を取る", "外へ開くフリルを付ける", "付け根に切り替え線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "前掛けの格子"},
#   "戻り値": []
# }
def apron_frill(f, rows):
    # path は左の辺 → 下の辺 → 右の辺。inner はその少し内側の点で、差から外向きを作る
    path = [r[0] for r in rows[6:]] + rows[-1][1:-1] + [r[-1] for r in rows[:5:-1]]
    inner = [r[8] for r in rows[6:]] + rows[-9][1:-1] + [r[-9] for r in rows[:5:-1]]
    outs = P.W.smooth_points([(a - b).normalized() for a, b in zip(path, inner)], 60)
    norms = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in path]
    # 道をならし、少し手前へ出す
    path = [p + n * 0.003 for p, n in zip(P.W.smooth_points(path, 6), norms)]
    # 上の端は細くして腰帯へ消す
    width = lambda u: 0.020 + 0.052 * min(min(u, 1 - u) / 0.14, 1.0)
    # フリルを付け、付け根に切り替え線を通す
    P.ruffle(f, "apron_frill", path, [o + n * 0.32 for o, n in zip(outs, norms)], norms, width, 34, WHITE_LOOK,
             f.skirt_weights, depth=0.24, part="apron", hang=True, lobe=0.14)
    seam = [p + n * 0.006 for p, n in zip(path, norms)]
    P.trim(f, "apron_seam", seam, 0.0022, WHITE_EDGE, f.skirt_weights, False, "apron", True)


# {
#   "責務": {"apron_skirt": "ひだのある前掛けと、その周りのフリルを作る"},
#   "処理": ["前掛けを張る", "縁にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron_skirt(f):
    # スカートの当たり判定を作り、その外側に前掛けを張ってから、縁のフリルを付ける
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem"))
    rows, field = apron_rows(f, tree)
    m = D.tone_mat(f, "apron", (WHITE, (198, 190, 220), (255, 255, 255)), field)
    f.grid("apron", rows, m, f.skirt_weights, 0.0005, loop=False, part="apron", hang=True)
    apron_frill(f, rows)


# ===== 胸当て =====
# {
#   "責務": {"apron_bib": "胸の下を覆う胸当てと、上の縁の立ちフリルを作る"},
#   "処理": ["上端が脇で上がる布を身頃へ沿わせる", "縦のギャザーを寄せる", "上の縁にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "身頃"},
#   "戻り値": []
# }
def apron_bib(f, top):
    rows, field = [], []
    # 17 段 x 61 点。上端は脇 (u の端) で高くなる
    for j in range(17):
        s = j / 16
        row, tone = [], []
        for i in range(61):
            u = i / 30 - 1
            z = 1.128 + (1.196 + 0.026 * abs(u) ** 2 - 1.128) * s
            # 縦のギャザー h を付けて身頃の表面へ沿わせる。上ほど浅くする
            h = D.pleat(u * 30 + 1.4 * math.sin(u * 5))
            row.append(f.surface(top, u * (0.066 + 0.018 * s), f.z(z), gap=0.0048 + 0.0018 * h * (1 - 0.6 * s)))
            tone.append(h * (1 - 0.6 * s))
        rows.append(row)
        field.append(tone)
    # 明暗を塗った白い面を張る
    m = D.tone_mat(f, "bib", (WHITE, (198, 190, 220), (255, 255, 255)), np.array(field))
    f.grid("apron_bib", rows, m, "torso", 0.0005, loop=False, part="sash")
    edge = rows[-1]
    # フリルが胸へ沈まないよう、付け根を手前へ出して前へ傾ける
    path = [p + Vector((0, 0.006, -0.002)) for p in edge]
    ups = [Vector((0, 0.40, 1)).normalized()] * len(edge)
    P.ruffle(f, "bib_frill", path, ups, [Vector((0, 1, -0.40)).normalized()] * len(edge), 0.028, 9, WHITE_LOOK,
             "torso", depth=0.10, part="sash", lobe=0.10)


# ===== 腰帯と肩ひも =====
# {
#   "責務": {"waist_apron": "胸の下まである白い腰帯と背中の大きなリボンを作る"},
#   "処理": ["帯を張る", "背中にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def waist_apron(f, bell):
    # 白い帯を張る
    rows = P.waist_belt(f, "waistband", bell, 1.140, P.cloth(f, "cotton", WHITE), WHITE_EDGE)
    # 帯の上下の縫い目は、帯の面より少し外へ置いて見えるようにする
    for ring in (rows[0], rows[-1]):
        line = [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.003 for p in ring]
        P.trim(f, "waist_seam", line, 0.0020, WHITE_EDGE, "torso", True, "sash")
    # いちばん後ろの点を探し、背中に大きなリボンを結ぶ
    c = min(rows[1], key=lambda p: p.y)
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem", "sash", "body"))
    P.big_bow(f, "backbow", Vector((0, c.y - 0.014, c.z)), (0, -1, 0), 0.125, P.cloth(f, "cotton", WHITE),
              f.skirt_weights, tail=0.30, tree=tree, part="sash", hang=True)


# {
#   "責務": {"apron_straps": "前の腰帯から肩を越えて背中の腰帯へつながるエプロンの肩ひもを作る"},
#   "処理": ["身頃と袖と腰帯より上に肩ひもを掛ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron_straps(f):
    # 縁取り (_piping) 以外の身頃・袖・腰帯の上を通るように、フリル付きの肩ひもを作る
    under = [o for o in P.objs(f, "body", "sleeve_R", "sleeve_L", "sash") if "_piping" not in o.name]
    P.frill_straps(f, under, 1.128, WHITE_LOOK, width=0.046)
    lift_front(f, [o for o in P.objs(f, "strap") if "strap_" in o.name], 0.009)


# {
#   "責務": {"lift_front": "肩ひもの前側が胸の身頃へ沈まないよう外へ出す"},
#   "処理": ["前側の頂点を身頃の表面より指定の距離だけ手前にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "対象オブジェクトの列", "gap": "身頃からの距離"},
#   "戻り値": []
# }
def lift_front(f, obs, gap):
    # 身頃の当たり判定を作る
    tree = P.W.surface_tree([o for o in P.objs(f, "body") if o.name.endswith("_body")])
    for ob in obs:
        for v in ob.data.vertices:
            # 胴の軸より前の頂点だけ調べ、身頃の表面 + gap より奥にあれば手前へ出す
            if v.co.y > f.cy + 0.02:
                hit = tree.ray_cast(Vector((v.co.x, 0.7, v.co.z)), Vector((0, -1, 0)))[0]
                if hit is not None and v.co.y < hit.y + gap:
                    v.co.y = hit.y + gap
        ob.data.update()


# ===== 脚まわり =====
# {
#   "責務": {"legwear": "白いタイツと黒いストラップ靴を作る"},
#   "処理": ["タイツを作って継ぎ目を閉じる", "靴を作る", "靴の中のタイツを引っ込める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    # タイツ → 継ぎ目を閉じる → 靴 → 靴の中のタイツを肌へ寄せる
    T.socks(f, (250, 248, 252), top_z=0.90, ease=0.0024)
    P.weld_socks(f)
    T.shoes(f, color=(46, 38, 50), sole_color=(30, 24, 34), style="strap", accent=(70, 60, 76), sole_h=0.028,
            gloss=0.2)
    P.tuck_feet(f, 0.0026, 0.102)


# ===== 組み立て =====
# {
#   "責務": {"build": "ロングのメイド服を組み立てる"},
#   "処理": ["身頃と飾り", "ロングスカート", "前掛けと胸当てと肩ひも", "背中の開き", "脚と頭飾り", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃と飾り → スカート → エプロン一式
    top = bodice(f)
    thorn_brooch(f, top)
    bell = long_skirt(f)
    apron_skirt(f)
    apron_bib(f, top)
    waist_apron(f, bell)
    apron_straps(f)
    # 背中の開き、脚、ヘッドドレス。最後に陰を焼き込む
    P.back_opening(f, top, 1.150, 1.385, P.cloth(f, "cotton", BLACK), BLACK_EDGE, SILVER)
    legwear(f)
    P.headdress(f, BLACK_LOOK, (36, 32, 46), (28, 24, 36))
    P.finish(f)
