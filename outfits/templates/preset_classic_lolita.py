# ===== このファイルの地図 =====
# 作る物: ベージュと茶のロリータ (角襟ぐりの身頃、胸当て、姫袖、段フリルスカート、腰帯、ドロワーズ、ヘッドドレス、靴下、厚底靴)
# 呼ばれる順:
#   build
#     bodice → cut_square → yoke (→ yoke_points) → square_frill (→ square_path, frill_rows)
#     → (下着隠し) → collar_tie → back_closure (→ neck_binding) → chest_bow → neck_ribbon_v
#     → hime_sleeve (→ bell_rows, bell_layer) → skirt_layers (→ tier, skirt_lace) → skirt_bows
#     → hem_bows → sash → drawers → headdress (→ headdress_arc) → footwear
# 関数の役割: 上から順に、身頃、襟ぐりと胸、首と背中、姫袖、スカートと腰、ドロワーズ、頭、足
# C は _cute_parts、P は _presetA_parts、M は _mark_fix (同じフォルダの共通部品)

# ベージュと茶のクラシカルなロリータ。姫袖、段フリル、ヘッドドレス、ドロワーズ、編み上げの靴下と厚底靴。
import math, os, sys
import bmesh
import bpy
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P
import _mark_fix as M

NAME = "ベージュのクラシカルロリータ"
ORDER = 302
BEIGE, WHITE, BROWN = (226, 206, 168), (253, 250, 244), (112, 80, 66)
DARK, GOLD, AMBER = (88, 62, 52), (232, 196, 104), (240, 190, 90)


# ===== 身頃 =====
# {
#   "責務": {"bodice": "二の腕までのふくらんだ袖を持つ身頃を作る"},
#   "処理": ["上着を作る", "丸首の縁のリブを外す (あとで角襟ぐりに切る)"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    top = T.top(f, BEIGE, hem_z=1.02, sleeve=0.34, ease=0.009, collar="none", neck=0.035,
                 frill=False, puff=0.012, drape=0.9, placket=False, cuff_color=BROWN,
                 parts={"body": {"color": BEIGE}, "sleeve": {"color": BEIGE}})
    # 型が付けるリブ襟の部品は消す
    for o in [o for o in f.coll.objects if "_neckrib" in o.name or "_neckedge" in o.name]:
        bpy.data.objects.remove(o)
    # ===== 角襟ぐり =====
    return top


# 角襟ぐりの半分の幅と下端の高さ (基準の体の m)。下端は胸の谷間より上で、下着より上
SQ_HALF = 0.062                  # 下端の高さは共通の P.neckline_floor で決める


# {
#   "責務": {"cut_square": "身頃の前を角形に切り抜いて襟元の肌を出す"},
#   "処理": ["左右と下の線で面を分割する", "内側の面を消す"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def cut_square(f, top):
    # 切り口の左右の位置と下の高さ
    half, low = SQ_HALF, f.z(P.neckline_floor(f))
    bm = bmesh.new()
    bm.from_mesh(top.data)
    # 左右の縦の線と下の横の線で、面を先に分ける
    for co, no in (((half, 0, 0), (1, 0, 0)), ((-half, 0, 0), (1, 0, 0)), ((0, 0, low), (0, 0, 1))):
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)
    # 前側の、角の内側の面を消す
    gone = [x for x in bm.faces if abs(x.calc_center_median().x) < half and x.calc_center_median().z > low
            and x.calc_center_median().y > f.neck_y - 0.004]
    bmesh.ops.delete(bm, context="FACES", geom=gone)
    bm.to_mesh(top.data)
    bm.free()


# {
#   "責務": {"square_path": "角襟ぐりの切り口を左上から右上へ順に並べる"},
#   "処理": ["切り口の辺の頂点を集める", "左辺は上から下、下辺は左から右、右辺は下から上に並べる", "胸の前面より前へ出す"],
#   "引数": {"f": "Fit", "top": "切り抜いた身頃"},
#   "戻り値": {"pts": "点列", "outs": "開き口から外へ向かう列"}
# }
def square_path(f, top):
    half, low, eps = SQ_HALF, f.z(P.neckline_floor(f)), 2e-4
    # 切り口にあたる前側の頂点を集め、左辺 (上から下) → 下辺 → 右辺 (下から上) の順に並べる
    front = [v.co.copy() for v in top.data.vertices if v.co.y > f.neck_y - 0.01
             and low - eps < v.co.z < f.z(1.392)]
    left = sorted((p for p in front if abs(p.x + half) < eps and p.z > low + eps), key=lambda p: -p.z)
    bottom = sorted((p for p in front if abs(p.z - low) < eps and abs(p.x) < half + eps), key=lambda p: p.x)
    right = sorted((p for p in front if abs(p.x - half) < eps and p.z > low + eps), key=lambda p: p.z)
    pts = []
    for p in left + bottom + right:
        # 低い所の点は身頃の前面まで出して、フリルが沈まないようにする
        q = P.front_y(f, top, p.x * 1.04, p.z - 0.002, gap=0.005) if p.z < f.z(1.33) else None
        pts.append(Vector((p.x, max(p.y + 0.004, q.y if q else p.y), p.z)))
    # 辺ごとの開く向き。角は隣と平均して斜めにする
    outs = [Vector((-1, 0.1, 0))] * len(left) + [Vector((0, 0.1, -1))] * len(bottom) + [Vector((1, 0.1,
        0))] * len(right)
    for i in range(1, len(outs) - 1):                       # 角のフリルは斜めに開く
        outs[i] = (outs[i - 1] + outs[i] * 2 + outs[i + 1]).normalized()
    return pts, outs


# {
#   "責務": {"frill_rows": "切り口から外へ開くフリルを布の上に波打たせた格子にする"},
#   "処理": ["切り口を細かくする", "外へ広げながら身頃と胸当てに沿わせる", "ひだの山を手前へ浮かせる"],
#   "引数": {"f": "Fit", "top": "身頃", "pts": "切り口の点列", "outs": "外向きの列", "width": "幅", "pleats": "ひだの数"},
#   "戻り値": {"rows": "付け根から先への点列の列"}
# }
def frill_rows(f, top, pts, outs, width, pleats):
    # 道を pleats の 8 倍の点に取り直す
    put = C.drape(f, C.pick(f, "body", "trim"))
    n = pleats * 8
    path, out = f.V.resample(pts, n, False), f.V.resample(outs, n, False)
    # 切り口から外へ 6 段。8 点で 1 山の波を付け、外ほど浮かせる
    rows = []
    for j in range(6):
        t = j / 5
        row = []
        for i in range(n):
            wave = math.sin(2 * math.pi * i / 8)
            d = Vector((out[i].x, 0, out[i].z)).normalized()
            q = path[i] + d * width * t * (1 + 0.10 * wave)
            gap = 0.006 + 0.0065 * t * (0.5 + 0.5 * wave)
            high = q.z > f.z(1.335)                     # 肩の上は真上から、胸は前から沿わせる
            hit = put(q if high else Vector((q.x, 0.3, q.z)), gap)
            front = None if high else P.front_y(f, top, q.x, q.z, gap=gap)
            y = hit.y if high else max(hit.y, front.y if front else hit.y)
            row.append(Vector((q.x, y, max(hit.z, q.z) if high else q.z)))
        rows.append(row)
    return rows


# {
#   "責務": {"square_frill": "角襟ぐりを縁取る白いひだフリルと茶の線を付ける"},
#   "処理": ["切り口の点列を取る", "ひだのある面を張る", "先と付け根に線を通す"],
#   "引数": {"f": "Fit", "top": "切り抜いた身頃"},
#   "戻り値": []
# }
def square_frill(f, top):
    # 切り口の道が取れなければ何もしない
    pts, outs = square_path(f, top)
    if len(pts) < 4:
        return
    # フリルを張り、外の端と切り口に線を通す
    rows = frill_rows(f, top, pts, outs, 0.030, 26)
    f.grid("neckfrill", rows, P.valley_cloth(f, WHITE, 26), "torso", 0.0008, loop=False, part="trim")
    f.tube("neckfrill_tip", rows[-1], 0.0014, f.mat((214, 204, 196)), "torso", part="trim", line=0.0003)
    f.tube("neckline", rows[0], 0.0028, f.mat(BROWN), "torso", part="trim")


# ===== 胸当て =====
# {
#   "責務": {"yoke_points": "胸当ての外周の点を布の上に並べる"},
#   "処理": ["角の位置を前から投影する"],
#   "引数": {"f": "Fit", "top": "身頃", "gap": "浮き"},
#   "戻り値": {"rows": "上から下への点列の列"}
# }
def yoke_points(f, top, gap):
    rows = []
    # 12 段。下ほど幅を少し狭くして、身頃の前面の少し外に点を取る
    for j in range(12):
        t = j / 11
        z = P.neckline_floor(f) - 0.006 - 0.126 * t
        half = 0.052 - 0.010 * t
        row = [P.front_y(f, top, half * (i / 6 - 1), f.z(z), gap=gap) for i in range(13)]
        rows.append([p for p in row if p])
    # 13 点そろった段だけ使う
    return [r for r in rows if len(r) == 13]


# {
#   "責務": {"yoke": "白い胸当てとその周りのフリル、ボタンを作る"},
#   "処理": ["胸当ての面", "左右と上のフリル", "茶の縁", "小さなボタン"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def yoke(f, top):
    rows = yoke_points(f, top, 0.0075)
    if len(rows) < 2:
        return
    # ひだ模様の白い布を張る
    f.grid("yoke", rows, f.cloth(WHITE, (("pleat", 8, 0.5),), size=(512, 512)), "torso", 0.0006, loop=False,
           part="trim")
    # 左右の辺にフリルと茶の線
    for s, i in ((-1, 0), (1, -1)):
        side = [r[i] + Vector((0, 0.002, 0)) for r in rows]
        f.frill("yokefrill", side, [Vector((s, 0.25, 0))] * len(side), [Vector((0, 1, 0))] * len(side), 0.020,
                f.mat(WHITE), "torso", closed=False, pleats=11, part="trim")
        f.tube("yokeline", [p + Vector((0, 0.002, 0)) for p in side], 0.0030, f.mat(BROWN), "torso", part="trim")
    # 上の辺の茶の線と、ボタン 2 個
    f.tube("yoketop", [p + Vector((0, 0.002, 0)) for p in rows[0]], 0.0034, f.mat(BROWN), "torso", part="trim")
    C.buttons(f, top, 0.0, (1.245, 1.215), 0.0055, BROWN, gap=0.010)


# ===== 首まわりとリボン =====
# {
#   "責務": {"neck_ribbon_v": "襟元の左右から胸のブローチへ V 字に下りる茶のリボンを作る"},
#   "処理": ["首の帯の脇から胸の中央へ道を作る", "肌と身頃の前に沿う細いひもを通す"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def neck_ribbon_v(f, top):
    under = [f.body, top]
    for s in (1, -1):
        # 首の左右から胸へ向かう道を、肌と身頃の少し外に取る。左右で V の字になる
        path = [(s * 0.034, 1.418), (s * 0.030, 1.385), (s * 0.018, 1.350), (s * 0.004, 1.312)]
        dense = f.V.resample([Vector((x, 0.3, f.z(z))) for x, z in path], 30, False)
        pts = [P.skin_front(f, under, p.x, p.z, 0.012) for p in dense]
        f.tube("neckv", [p for p in pts if p], 0.0024, f.mat(BROWN), "torso", part="trim")


# {
#   "責務": {"chest_bow": "胸当ての上に大きいリボンと金の台のブローチを付ける"},
#   "処理": ["胸当てより前の点を求める", "リボンとブローチを置く"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def chest_bow(f, top):
    # 前の位置が取れたら、大きいリボンと金の台のブローチを置く
    p = P.front_y(f, top, 0.0, f.z(1.305), gap=0.018)
    if p:
        T.bow(f, "chestbow", p, 0.062, BROWN, normal=(0, 1, 0.15), tail=2.2)
        P.brooch(f, p + Vector((0, 0.013, 0)), 0.018, AMBER)


# {
#   "責務": {"collar_tie": "肌の上の茶色い首の帯と細いリボンを作る"},
#   "処理": ["首の帯", "首の小さなリボン"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def collar_tie(f, top):
    # 首の帯を一周させ、前に細いリボンを結ぶ
    pts, _ = P.neck_ring(f, 1.425, 0.004)
    f.tube("choker", pts, 0.0045, f.mat(BROWN), "torso", closed=True, part="collar")
    p = P.skin_front(f, [f.body], 0.0, f.z(1.415), 0.009)
    if p:
        T.bow(f, "neckbow", p, 0.022, BROWN, normal=(0, 1, 0.1), tail=2.8)


# {
#   "責務": {"neck_binding": "後ろの襟ぐりに茶の縁取りを通す"},
#   "処理": ["切り口の後ろ側の辺を角度順に並べる", "細い管を通す"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def neck_binding(f, top):
    # 身頃の端の辺から、首の後ろ寄りの高い点だけを集める
    bm = bmesh.new()
    bm.from_mesh(top.data)
    pts = {tuple(v.co) for e in bm.edges if e.is_boundary for v in e.verts
           if v.co.z > f.z(1.35) and v.co.y < f.neck_y + 0.004}
    bm.free()
    # 角度の順に並べて、縁取りの管にする
    path = sorted((Vector(p) for p in pts), key=lambda p: math.atan2(p.x, -(p.y - f.neck_y - 0.01)))
    if len(path) > 3:
        f.tube("neckbinding", path, 0.0022, f.mat(BROWN), "torso", part="trim")


# ===== 背中 =====
# {
#   "責務": {"back_closure": "前後の切り替え線と背中の編み上げを作る"},
#   "処理": ["前後の切り替え線", "背中の編み上げ", "後ろの襟ぐりの縁"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def back_closure(f, top):
    # 切り替え線、編み上げ、後ろの襟ぐりの縁
    P.princess_seams(f, [top], 1.30, (176, 154, 120))
    P.back_lacing(f, [top], 1.105, 1.305, 0.022, BROWN)
    neck_binding(f, top)


# ===== 姫袖 =====
# {
#   "責務": {"bell_rows": "肘から手首へ広がる姫袖の格子点を作る"},
#   "処理": ["腕の軸に沿って半径を広げる", "先ほど深いひだを付ける", "下側を少し垂らす"],
#   "引数": {"f": "Fit", "s": "左右", "x0": "付け根 (基準の体の m)", "x1": "袖口", "r0": "付け根の半径", "r1": "袖口の半径"},
#   "戻り値": {"rows": "付け根から袖口への輪の列"}
# }
def bell_rows(f, s, x0, x1, r0, r1):
    rows = []
    # 14 段。先へ行くほど半径を広げて 9 山のひだを付け、下側は垂らす
    for j in range(14):
        t = j / 13
        x = f.x(x0 + (x1 - x0) * t)
        axis = P.arm_axis(f, s, x)
        row = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            r = r0 + (r1 - r0) * t ** 1.5 + 0.0085 * t * P.fold_wave(i / 72, 9)
            droop = 0.018 * t ** 2 * max(0.0, -math.sin(a))
            row.append(axis + Vector((0, math.cos(a) * r, math.sin(a) * r - droop)))
        rows.append(row)
    return rows


# {
#   "責務": {"bell_layer": "姫袖の布を一枚張り、縁を通す"},
#   "処理": ["ひだの影を焼いた布を張る", "袖口の縁を付ける"],
#   "引数": {"f": "Fit", "name": "部品名", "s": "左右", "rows": "格子点", "rgb": "布の色", "edge": "縁の色"},
#   "戻り値": []
# }
def bell_layer(f, name, s, rows, rgb, edge):
    part = "cuff_" + ("R" if s > 0 else "L")
    w = P.arm_w(f, s)
    # ひだの布を張り、先に縁を通す
    f.grid(name, rows, P.valley_cloth(f, rgb, 9), w, 0.0007, part=part)
    f.tube(name + "_edge", rows[-1], 0.0022, f.mat(edge), w, closed=True, part=part, line=0.0003)


# {
#   "責務": {"hime_sleeve": "片腕の姫袖と白いフリル、茶の帯、リボンを作る"},
#   "処理": ["下の白フリル 2 段", "ベージュの外袖", "茶の帯", "肘のリボン"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": []
# }
def hime_sleeve(f, s):
    # 内側の白い 2 枚、外側のベージュの順に、少しずつ肩寄りで短い布を重ねる
    bell_layer(f, "bell_under2", s, bell_rows(f, s, 0.36, 0.505, 0.033, 0.064), WHITE, (214, 204, 196))
    bell_layer(f, "bell_under1", s, bell_rows(f, s, 0.32, 0.478, 0.038, 0.068), WHITE, (214, 204, 196))
    outer = bell_rows(f, s, 0.275, 0.450, 0.040, 0.072)
    bell_layer(f, "bell", s, outer, BEIGE, WHITE)
    w = P.arm_w(f, s)
    # 外側の布の途中に茶の帯
    f.tube("bellband", [a.lerp(b, 0.5) * 1.0 for a, b in zip(outer[10], outer[11])], 0.0048, f.mat(BROWN), w,
           closed=True, part="cuff_" + ("R" if s > 0 else "L"))
    # ひじの帯とリボン
    pts, _ = P.arm_ring(f, s, f.x(0.262), 0.013)
    f.tube("elbowband", pts, 0.0050, f.mat(BROWN), "arm", closed=True, part="trim")
    T.bow(f, "elbowbow", pts[0] + Vector((0, 0.008, 0)), 0.024, BROWN, normal=(s * 0.2, 1, 0.2), tail=1.5,
          weights="arm")


# ===== 段フリルのスカート =====
# {
#   "責務": {"tier": "スカートに段フリルを一段重ねて帯を通す"},
#   "処理": ["付け根の輪を取る", "ひだ布を垂らす"],
#   "引数": {"f": "Fit", "name": "部品名", "z": "付け根の高さ", "width": "丈", "rgb": "色", "gap": "浮き", "waves": "波の数", "edge": "裾の縁", "seam": "付け根の色"},
#   "戻り値": {"rows": "格子点"}
# }
def tier(f, name, z, width, rgb, gap, waves, edge, seam=None):
    # 付け根の輪を取り、下のスカートの当たり判定の外にひだ布を張る
    pts, outs = C.ring_on(f, C.pick(f, "skirt"), f.z(z), gap)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    rows = P.flounce_rows(f, pts, outs, width, 0.48, 0.016, waves, under)
    P.flounce(f, name, rows, rgb, C.skirt_w(f), waves, edge=edge, seam=seam)
    return rows


# {
#   "責務": {"skirt_lace": "上スカートの裾に白い小さなひだのレースを付ける"},
#   "処理": ["裾の輪から下へ細いフリルを垂らす"],
#   "引数": {"f": "Fit", "rows": "上スカートの格子点"},
#   "戻り値": []
# }
def skirt_lace(f, rows):
    # 裾の点から、下向きに白い小さなフリルを出す
    edge = rows[-1]
    outs = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in edge]
    f.frill("over_lace", edge, [o * 0.55 + Vector((0, 0, -1)) for o in outs], outs, 0.016, f.mat(WHITE),
            C.skirt_w(f), pleats=46, part="hem", hang=True)


# {
#   "責務": {"hem_bows": "下の段の左右に大きい茶のリボンを付ける"},
#   "処理": ["裾の段の上の面の位置を求める", "リボンを置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def hem_bows(f):
    # 下の段の左右 (角度 1.05 と -1.05) の位置にリボン
    pts, outs = C.ring_on(f, M.named(f, "hem_brown", "hem_white"), f.z(0.815), 0.022)
    for a in (1.05, -1.05):
        i = int(a / (2 * math.pi) * len(pts)) % len(pts)
        T.bow(f, "brownbow", pts[i], 0.066, BROWN, normal=(outs[i].x, outs[i].y, 0.45), tail=1.6,
              weights=C.skirt_w(f), part="sash", hang=True)


# {
#   "責務": {"skirt_layers": "ベージュのスカートと茶と白の裾を重ねる"},
#   "処理": ["土台", "茶の裾", "白フリル", "ベージュの上スカート", "下の段を上の段の内側へ入れる", "上スカートの裾のレース"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"over": "上スカートの格子点"}
# }
def skirt_layers(f):
    # 土台の短いスカートを作る
    T.skirt(f, BEIGE, length=0.27, waist_z=1.045, flare=0.13, ease=0.012)
    base = C.pick(f, "skirt", "hem")
    # 茶 → 白 → ベージュの順に段を重ね、上の段が外になるようにそろえてから、レースを付ける
    tier(f, "hem_brown", 0.862, 0.140, BROWN, 0.003, 16, WHITE)
    tier(f, "hem_white", 0.935, 0.128, WHITE, 0.004, 18, (214, 204, 196))
    rows = tier(f, "over_skirt", 1.040, 0.176, BEIGE, 0.008, 9, WHITE, seam=WHITE)
    M.tuck_tiers(f, [M.named(f, "over_skirt"), M.named(f, "hem_white"), M.named(f, "hem_brown"), base])
    skirt_lace(f, rows)
    return rows


# {
#   "責務": {"skirt_bows": "上スカートの裾に沿う茶の線と左右のリボンを付ける"},
#   "処理": ["裾の少し上に線を通す", "前の左右にリボンを置く"],
#   "引数": {"f": "Fit", "rows": "上スカートの格子点"},
#   "戻り値": []
# }
def skirt_bows(f, rows):
    w = C.skirt_w(f)
    # 裾の 1 つ内側の段に沿って茶の線を通し、左右にリボン
    line = [p + Vector((p.x, p.y - f.cy, 0)).normalized() * 0.0022 for p in rows[-2]]
    f.tube("over_line", line, 0.0034, f.mat(BROWN), w, closed=True, part="hem", hang=True)
    n = len(line)
    for a in (0.62, -0.62):
        p = line[int(a / (2 * math.pi) * n) % n]
        out = Vector((p.x, p.y - f.cy, 0)).normalized()
        T.bow(f, "hembow", p + out * 0.010 + Vector((0, 0, 0.006)), 0.042, BROWN, normal=(out.x, out.y, 0.25),
              tail=1.6, weights=w, part="hem", hang=True)

# ===== 腰帯 =====

# {
#   "責務": {"sash": "腰の白い帯と後ろの大きいリボンを作る"},
#   "処理": ["帯を巻く", "後ろに結ぶ"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def sash(f):
    # 白い帯と、後ろの大きいリボン
    C.band(f, "sash", C.pick(f, "body", "skirt"), 1.030, 1.068, WHITE, edge=BROWN, gap=0.008)
    C.bow_on(f, C.pick(f, "sash")[0], "back_bow", 0.0, 1.050, 0.085, WHITE, front=False, gap=0.018, tail=1.7)


# ===== ドロワーズ =====
# {
#   "責務": {"drawers": "白いドロワーズと裾の帯・フリルを作る"},
#   "処理": ["ゆったりした短いズボンを作る", "脚ごとに裾の輪を取ってフリルを付ける"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def drawers(f):
    # ズボンの型で、ひざ上までの白い筒を作る
    T.pants(f, WHITE, ankle_z=0.685, waist_z=1.03, ease=0.008, loose=0.012,
            parts={"hip": {"color": WHITE}, "leg": {"color": WHITE}})
    # ズボン型の帯・ベルト・金具・縫い目は下着風の服には要らないので外す
    # 名前に _pants を含む部品のうち、帯や金具などを消す
    for o in list(f.coll.objects):
        if "_pants" in o.name and any(k in o.name for k in ("band", "belt", "buckle", "loop", "fly", "pocket",
                                                            "btn", "cargo")):
            bpy.data.objects.remove(o)
    # 脚ごとに裾の近くの点を集める。脚の部品が無ければ飛ばす
    for side in ("R", "L"):
        legs = [o for o in C.pick(f, "leg_" + side)]
        if not legs:
            continue
        low = min(v.co.z for o in legs for v in o.data.vertices)
        near = [v.co for o in legs for v in o.data.vertices if v.co.z < low + 0.006]
        c = sum(near, Vector()) / len(near)
        # 裾の点を角度の順に並べて輪を作り、下向きのフリルと茶の帯を付ける
        pts = sorted(near, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in pts]
        ring = [p + o * 0.002 + Vector((0, 0, 0.012)) for p, o in zip(pts, outs)]
        f.frill("drawer_frill_" + side, ring, [o * 0.4 + Vector((0, 0, -1)) for o in outs], outs, 0.030,
                f.mat(WHITE), side, pleats=18, part="leg_" + side)
        f.tube("drawer_band_" + side, ring, 0.0038, f.mat(BROWN), side, closed=True, part="leg_" + side)


# ===== ヘッドドレス =====
# {
#   "責務": {"headdress_arc": "髪の外に沿う頭の弧を求める"},
#   "処理": ["左右の耳の上まで点を並べる", "なめらかにする"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"pts": "弧の点列", "dirs": "外向きの列"}
# }
def headdress_arc(f):
    # 左右 -82 度から 82 度の、髪の少し外の弧を作る
    c, radius = T.head_frame(f)
    pts = []
    for i in range(33):
        th = math.radians(-82 + 164 * i / 32)
        d = Vector((math.sin(th), 0.22, math.cos(th))).normalized()
        pts.append(c + d * (radius(d) + 0.004))
    # 隣と平均して 8 回ならす
    for _ in range(8):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, 32)] + [pts[-1]]
    return pts, [(p - c).normalized() for p in pts]


# {
#   "責務": {"headdress": "フリルと茶の帯のヘッドドレスを作る"},
#   "処理": ["前後のフリル", "帯", "両端のリボンと白い玉"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def headdress(f):
    pts, dirs = headdress_arc(f)
    # 前と後ろの 2 列のフリル
    fwd = [Vector((0, 1, 0))] * len(pts)
    for name, tilt, width in (("hd_front", 0.35, 0.036), ("hd_back", -0.45, 0.030)):
        f.frill(name, pts, [d + Vector((0, tilt, 0.05)) for d in dirs], fwd, width, f.mat(WHITE), P.head_w,
                closed=False, pleats=18, part="hat")
    # 茶の帯と、両端近くのリボンと下がる玉
    f.tube("hd_band", [p + d * 0.004 for p, d in zip(pts, dirs)], 0.0075, f.mat(BROWN), P.head_w, part="hat")
    for i in (1, -2):
        p, d = pts[i] + dirs[i] * 0.012, dirs[i]
        T.bow(f, "hd_bow", p + Vector((0, 0.012, 0)), 0.030, BROWN, normal=(d.x * 0.6, 0.8, 0.1), tail=1.6,
              weights=P.head_w)
        P.ball(f, "hd_pom", p + Vector((0, 0.008, -0.045)), 0.012, f.mat(WHITE), P.head_w)


# ===== 足元 =====
# {
#   "責務": {"footwear": "茶の折り返しと編み上げの白い靴下、リボン付きの厚底靴を作る"},
#   "処理": ["靴下", "はき口のフリルと編み上げ", "靴", "靴のリボン"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def footwear(f):
    # 靴下 (茶の折り返しと編み上げ) と、リボン付きの厚底靴
    T.socks(f, WHITE, top_z=0.53, band=BROWN)
    T.sock_trim(f, lace=WHITE, laceup=BROWN, top_z=0.53)
    T.shoes(f, color=(232, 214, 180), sole_color=(150, 116, 90), style="strap", accent=BROWN, sole_h=0.034,
            gloss=0.7,
            decor=[{"type": "ribbon", "at": "shoe", "side": "both", "size": 0.024, "color": BROWN}])


# ===== 組み立て =====
# {
#   "責務": {"build": "クラシカルロリータ一式を組み立てる"},
#   "処理": ["身頃", "角襟ぐりとフリル", "胸当て", "首元", "胸のリボン", "首の V 字リボン", "後ろの閉じ", "姫袖", "スカート", "裾のリボン", "帯", "ドロワーズ", "ヘッドドレス", "靴下と靴"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃と胸まわり
    top = bodice(f)
    cut_square(f, top)
    yoke(f, top)
    square_frill(f, top)
    # 下着を隠してから、首、背中、胸の飾り
    P.hide_bra(f, top)
    collar_tie(f, top)
    back_closure(f, top)
    chest_bow(f, top)
    neck_ribbon_v(f, top)
    # 姫袖
    for s in (1, -1):
        hime_sleeve(f, s)
    # スカート、腰、ドロワーズ、頭、足
    skirt_bows(f, skirt_layers(f))
    hem_bows(f)
    sash(f)
    drawers(f)
    headdress(f)
    footwear(f)
