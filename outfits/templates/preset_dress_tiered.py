# ===== このファイルの地図 =====
# 作る物: 段フリルドレス (肩出しの身頃、パフ袖、3 段フリルと腰フリル)、リボン、首の飾り、手袋、王冠、靴下、靴
# 呼ばれる順:
#   build
#     bodice (→ bodice_rows → top_line) → puff_sleeve (→ puff_rows)
#     → base_skirt → tiers (→ tier, peplum → point_hem)
#     → hip_bow → choker → neck_ribbon → back_closure → sleeve_ribbons (→ streamer)
#     → gloves (→ glove_cuff) → crown (→ crown_frame, crown_band, crown_pin) → (靴下と靴)
# 関数の役割:
#   top_line / bodice_rows / bodice … 身頃
#   puff_rows / puff_sleeve … パフ袖
#   base_skirt / tier / point_hem / peplum / tiers … スカート
#   hip_bow〜sleeve_ribbons … 首・背中・袖のリボン
#   glove_cuff / gloves … 手袋
#   crown_* … 王冠
# C は _cute_parts、P は _presetA_parts、M は _mark_fix (同じフォルダの共通部品)

# 白から水色・藤色へ移る段フリルドレス。肩出しの身頃とパフ袖、首のフリルとリボン、手袋、小さな王冠。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P
import _mark_fix as M

NAME = "水色の段フリルドレス"
ORDER = 301
WHITE, SKY, LILAC = (250, 249, 254), (184, 222, 248), (188, 186, 240)
BLUE, GOLD, PEARL = (96, 112, 206), (236, 200, 108), (190, 224, 252)


# ===== 身頃 =====
# {
#   "責務": {"top_line": "肩出し身頃の上端の高さ (ゆるい波形) を返す"},
#   "処理": ["胸の左右に山を作り、中央は胸元が閉じる高さにして、脇を下げる"],
#   "引数": {"f": "Fit", "th": "胴の中心軸まわりの角度 (0 が正面)"},
#   "戻り値": {"z": "高さ (この体の m)"}
# }
def top_line(f, th):
    # a は正面から数えた角度の大きさ (0 = 正面)
    a = abs(math.atan2(math.sin(th), math.cos(th)))
    hump = 0.030 * math.exp(-((a - 0.62) / 0.34) ** 2)          # 胸の左右の山
    side = -0.010 * math.exp(-((a - 1.62) / 0.42) ** 2)         # 脇は腕に当てない
    center = 0.020 * math.exp(-(a / 0.40) ** 2)                 # 中央を上げて胸元を閉じる
    # 下着が隠れる最低の高さ (neckline_floor) に、山と脇と中央の調整を足す
    return f.z(P.neckline_floor(f) + hump + side + center)


# {
#   "責務": {"bodice_rows": "腰から上端の波形までの身頃の格子点を作る"},
#   "処理": ["胴の断面を高さごとに測る", "列ごとに上端の高さまで割り振る", "脇が腕へ広がらないようにする"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"rows": "下から上への輪の列"}
# }
def bodice_rows(f):
    # 裾と上端の高さを決め、胴の断面の半径 R を高さごとに取る
    hem, high = f.z(1.02), f.z(1.335)
    R, _ = T._torso_rows(f, hem, high, f.z(0.9), 0.008 * T.CLOTH_EASE_SCALE, f.cy, 0.95, False, False)
    # 段の間隔と、脇の下にあたる段の番号
    step = (high - hem) / (len(R) - 1)
    under_arm = int((f.z(1.25) - hem) / step)
    n, rows = len(R[0]), []
    # 25 段。列ごとに、裾から上端の波形までを等分する
    for j in range(25):
        row = []
        for i in range(n):
            th = 2 * math.pi * i / n
            z = hem + (top_line(f, th) - hem) * j / 24
            # 高さ z に当たる半径を、R の上下の段から補間する
            k = min(int((z - hem) / step), len(R) - 2)
            r = R[k][i] + (R[k + 1][i] - R[k][i]) * ((z - hem) / step - k)
            # 腰はスカートと肌が出ないよう少し外へ
            r += 0.007 * (1 - T.smooth01((z - f.z(1.05)) / 0.035))
            # 脇の下より上は半径を制限して、腕の方へ広がらないようにする
            if z > f.z(1.25):
                r = min(r, R[under_arm][i] + 0.006 + 0.02 * abs(math.cos(th)))
            row.append(f.around(z, f.cy, th, r))
        rows.append(row)
    return rows


# {
#   "責務": {"bodice": "両肩を出し、胸の上で閉じる白い身頃を作る"},
#   "処理": ["面を張る", "上端に細い縁を通す", "はみ出る下着を隠す"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    # 白い面を張り、上端に縁を通して、下着を隠す
    rows = bodice_rows(f)
    cloth = f.cloth(WHITE, (("grad", 0.0, 1.0, T.shade_of(WHITE), 0.22),), size=(256, 256))
    top = f.grid("top_body", rows, cloth, "torso", part="body")
    f.tube("top_edge", rows[-1], 0.0030, f.mat((206, 214, 244)), "torso", closed=True, part="trim")
    P.hide_bra(f, top)
    return top


# ===== パフ袖 =====
# {
#   "責務": {"puff_rows": "二の腕に付くパフ袖の格子点を作る"},
#   "処理": ["腕の軸に沿って丸くふくらませる", "ギャザーの凹凸を付ける"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": {"rows": "肩側から手先側への輪の列"}
# }
def puff_rows(f, s):
    rows = []
    # 腕に沿う 15 か所に輪を作る
    for j in range(15):
        t = j / 14
        x = f.x(0.172 + 0.090 * t)
        axis = P.arm_axis(f, s, x)
        ring = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            # 腕の表面の少し外 (base) に、中ほどが大きいふくらみ (swell) とギャザーの波を足す
            d = Vector((0, math.cos(a), math.sin(a)))
            base = (f._ray(f.arms[s], axis, d, 0.075) or 0.028) + 0.004
            swell = 0.027 * math.sin(math.pi * t) ** 0.6 * (1 + 0.15 * math.sin(a * 11 + 2.0 * t))
            ring.append(axis + d * (base + swell))
        rows.append(ring)
    return rows


# {
#   "責務": {"puff_sleeve": "肩を出して二の腕に別に付くパフ袖を作る"},
#   "処理": ["ふくらみを張る", "両端をゴムの帯で締める", "両端にフリルを付ける"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": []
# }
def puff_sleeve(f, s):
    # ふくらみを張る
    side = "R" if s > 0 else "L"
    rows, w = puff_rows(f, s), P.arm_w(f, s)
    f.grid("puff_" + side, rows, f.cloth(WHITE, (("grad", 0.5, 0.0, T.shade_of(WHITE), 0.28),), size=(256, 256)),
           w, 0.0007, part="sleeve_" + side)
    # 上下の口をゴムの帯で締め、外へ向くフリルを付ける
    for name, ring, sx, width in (("puffband_up", rows[0], -s, 0.010), ("puffband_low", rows[-1], s, 0.022)):
        axis = P.arm_axis(f, s, abs(ring[0].x))
        radial = [(p - axis).normalized() for p in ring]
        f.tube(name + side, ring, 0.0038, f.mat(SKY), w, closed=True, part="cuff_" + side)
        f.frill(name + "_frill" + side, ring, [d * 0.55 + Vector((sx, 0, 0)) for d in radial], radial, width,
                f.mat(WHITE), w, pleats=15, part="cuff_" + side)


# ===== スカート =====
# {
#   "責務": {"base_skirt": "段フリルの土台になる広がったスカートを作る"},
#   "処理": ["短めのフレアスカートを作る"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def base_skirt(f):
    T.skirt(f, (216, 238, 253), length=0.36, waist_z=1.045, flare=0.17, ease=0.012)


# {
#   "責務": {"tier": "スカートに一段のフリルを重ねる"},
#   "処理": ["付け根の輪を取る", "下の段の外側にひだ布を垂らす"],
#   "引数": {"f": "Fit", "name": "部品名", "z": "付け根の高さ", "width": "丈", "rgb": "色", "gap": "浮き", "waves": "波の数", "spread": "開き", "depth": "ひだの深さ"},
#   "戻り値": []
# }
def tier(f, name, z, width, rgb, gap, waves, spread, depth):
    # 付け根の輪を取る。腰より上の段は身頃も対象にする
    pts, outs = C.ring_on(f, C.pick(f, "body", "skirt") if z > 1.0 else C.pick(f, "skirt"), f.z(z), gap)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    # 下のスカートの当たり判定の外にひだ布を作って張る
    rows = P.flounce_rows(f, pts, outs, width, spread, depth, waves, under)
    P.flounce(f, name, rows, rgb, C.skirt_w(f), waves, edge=T.light_of(rgb))


# {
#   "責務": {"point_hem": "ひだ布の裾を下へとがった形にする"},
#   "処理": ["下の輪ほど三角の波の分だけ下げる"],
#   "引数": {"rows": "上から下への輪の列", "points": "とがりの数", "depth": "下げる量 (m)"},
#   "戻り値": {"rows": "直した輪の列"}
# }
def point_hem(rows, points, depth):
    n = len(rows[0])
    # t は下へ行くほど 1。tri は一周に points 個の三角の波
    for j, row in enumerate(rows):
        t = j / (len(rows) - 1)
        for i, p in enumerate(row):
            tri = abs((i / n * points) % 1.0 * 2 - 1)
            row[i] = p - Vector((0, 0, depth * t ** 2 * tri ** 1.5))
    return rows


# {
#   "責務": {"peplum": "裾がとがった白い腰フリルを重ねる"},
#   "処理": ["付け根の輪を取る", "ひだ布を作る", "裾をとがらせて張る"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def peplum(f):
    # 腰の輪からひだ布を作り、裾をとがらせて張る
    pts, outs = C.ring_on(f, C.pick(f, "body", "skirt"), f.z(1.052), 0.003)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    rows = point_hem(P.flounce_rows(f, pts, outs, 0.078, 0.62, 0.018, 9, under), 9, 0.050)
    P.flounce(f, "peplum", rows, WHITE, C.skirt_w(f), 9, edge=(206, 214, 244))


# {
#   "責務": {"tiers": "下から順に 3 段のフリルと白い腰フリルを重ね、上下の順をそろえる"},
#   "処理": ["藤色", "水色", "淡い水色", "腰の白いペプラム", "下の段を上の段の内側へ入れる"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def tiers(f):
    # 下の段から順に重ねる
    tier(f, "tier_low", 0.845, 0.165, LILAC, 0.003, 14, 0.62, 0.028)
    tier(f, "tier_mid", 0.925, 0.150, SKY, 0.004, 13, 0.66, 0.026)
    tier(f, "tier_up", 1.005, 0.135, (216, 238, 253), 0.004, 12, 0.66, 0.022)
    peplum(f)
    # 土台のスカートを名前で集め、上の段ほど外になるように重なりの順をそろえる
    base = [o for o in C.pick(f, "skirt", "hem") if "_tier_" not in o.name and "_peplum" not in o.name]
    M.tuck_tiers(f, [M.named(f, "peplum"), M.named(f, "tier_up"), M.named(f, "tier_mid"),
                     M.named(f, "tier_low"), base])


# ===== 腰・首のリボン =====
# {
#   "責務": {"hip_bow": "右の腰に大きい白いリボンを付ける"},
#   "処理": ["腰フリルの面の位置を求める", "水色の芯のリボンを置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def hip_bow(f):
    # 腰の輪の右側の点に、大きいリボンを置く
    pts, outs = C.ring_on(f, C.pick(f, "body", "skirt", "hem"), f.z(1.035), 0.012)
    i = int(0.95 / (2 * math.pi) * len(pts))
    T.bow(f, "hipbow", pts[i] + outs[i] * 0.030, 0.082, (206, 226, 252), normal=(outs[i].x, outs[i].y, 0.45),
          tail=1.9, knot=SKY,
          weights=C.skirt_w(f), part="sash", hang=True)


# {
#   "責務": {"choker": "首の白いフリル襟と青い帯を作る"},
#   "処理": ["首の輪を取る", "上下にフリルを開く", "帯を重ねる"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def choker(f):
    # 首の輪から、上向きと下向きのフリルを出して、青い帯を重ねる
    pts, outs = P.neck_ring(f, 1.424, 0.0025)
    for name, up, width in (("neckfrill_up", 0.8, 0.014), ("neckfrill_down", -1.0, 0.024)):
        f.frill(name, pts, [o * 0.8 + Vector((0, 0, up)) for o in outs], outs, width, f.mat(WHITE), "torso",
                pleats=20, part="collar")
    f.tube("neckband", [p + o * 0.001 for p, o in zip(pts, outs)], 0.0042, f.mat(BLUE), "torso", closed=True,
           part="collar")


# {
#   "責務": {"neck_ribbon": "首の帯に付けた金のブローチと、そこから垂れる青いリボンを作る"},
#   "処理": ["ブローチを首の前に置く", "左右の輪と垂れを肌と身頃に沿わせる"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def neck_ribbon(f, top):
    under = [f.body, top]
    # 首の前の肌の点が取れなければ何もしない
    front = P.skin_front(f, under, 0.0, f.z(1.410), 0.012)
    if not front:
        return
    # ブローチを置く
    P.brooch(f, front + Vector((0, 0.003, 0)), 0.0105, PEARL)
    # 左右それぞれに、輪 (loop) と垂れ (tail) の道を (x, 高さ) で指定し、肌と身頃に沿わせて帯にする
    for s in (1, -1):
        loop = [(0, 1.408), (0.028, 1.420), (0.044, 1.406), (0.034, 1.388), (0.004, 1.402)]
        tail = [(0.004, 1.402), (0.016, 1.372), (0.024, 1.338), (0.040, 1.298), (0.036, 1.245), (0.050, 1.170)]
        for name, path, width in (("loop", loop, 0.008), ("tail", tail, 0.0075)):
            dense = f.V.resample([Vector((s * x, 0.3, f.z(z))) for x, z in path], 40)
            pts = [P.skin_front(f, under, p.x, p.z, 0.0085) for p in dense]
            P.strip(f, "neckribbon_" + name, [p for p in pts if p], width, BLUE)


# ===== 背中 =====
# {
#   "責務": {"back_closure": "切り替え線、背中の編み上げ、腰と首の後ろのリボンを作る"},
#   "処理": ["前後の切り替え線", "背中の編み上げ", "腰の大きいリボン", "首の帯の結び目"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def back_closure(f, top):
    # 切り替え線と編み上げ
    P.princess_seams(f, [top], 1.305, (188, 190, 224))
    P.back_lacing(f, [top], 1.105, 1.295, 0.020, BLUE)
    # 腰のリボン (位置が取れた時)
    p = P.face_point(f, [top] + C.pick(f, "sash", "hem"), 0.0, f.z(1.060), False, 0.014)
    if p:
        T.bow(f, "waist_bow", p, 0.066, SKY, normal=(0, -1, 0.15), tail=1.8)
    # 首の帯のいちばん後ろに結び目
    pts, _ = P.neck_ring(f, 1.424, 0.008)
    back = min(pts, key=lambda q: q.y)
    T.bow(f, "choker_tie", back + Vector((0, -0.003, 0)), 0.016, BLUE, normal=(0, -1, 0.1), tail=2.4)


# ===== 袖のリボン =====
# {
#   "責務": {"streamer": "袖のリボンから外へなびく長い青いリボンを作る"},
#   "処理": ["腕を下ろすと垂れる向きへ波打つ道を作る", "平たい帯を張る"],
#   "引数": {"f": "Fit", "s": "左右", "start": "始点", "drift": "横へ流れる量 (m)", "length": "長さ (m)", "phase": "波の位相"},
#   "戻り値": []
# }
def streamer(f, s, start, drift, length, phase):
    pts = []
    # 28 点の道。t は根元から先への割合、sway は揺れ
    for k in range(28):
        t = k / 27
        sway = 0.012 * math.sin(t * 9 + phase) * t
        # 作るときは腕が横に伸びているので、腕を下ろすと真下になるように手先側へ傾ける
        down = Vector((s * 0.72, 0, -0.69))
        out = Vector((s * 0.69, 0, 0.72))
        pts.append(start + down * (length * t) + out * (drift * math.sin(t * math.pi / 2) + sway) + Vector((0,
            sway, 0)))
    P.strip(f, "streamer", pts, 0.009, BLUE, weights=P.arm_w(f, s))


# {
#   "責務": {"sleeve_ribbons": "パフ袖の下の帯に大きい青いリボンを結び、長い端を垂らす"},
#   "処理": ["左右の帯の前側にリボンを置く", "長いリボンの端を 2 本なびかせる"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def sleeve_ribbons(f):
    for s in (1, -1):
        # 袖の下の帯の前側にリボンを置き、長さと広がりの違う端を 2 本なびかせる
        pts, _ = P.arm_ring(f, s, f.x(0.262), 0.014)
        knot = pts[0] + Vector((0, 0.006, 0.004))
        T.bow(f, "sleevebow", knot, 0.034, BLUE, normal=(s * 0.2, 1, 0.3), tail=1.6, weights="arm")
        streamer(f, s, pts[0] + Vector((s * 0.012, 0.004, 0)), 0.030, 0.190, 0.5)
        streamer(f, s, pts[0] + Vector((s * 0.008, -0.012, 0)), 0.060, 0.140, 2.6)


# ===== 手袋 =====
# {
#   "責務": {"glove_cuff": "手首から腕の側へ大きく開く白いフリルの袖口を作る"},
#   "処理": ["手首の輪を取る", "2 段のフリルを開く", "青い帯を巻いてリボンを結ぶ"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": []
# }
def glove_cuff(f, s):
    side = "R" if s > 0 else "L"
    # 手首の輪から、広いフリルと内側のフリルを腕の側へ開く
    pts, radial = P.arm_ring(f, s, f.x(0.497), 0.003)
    for name, lean, width in (("cuffwide_" + side, 0.75, 0.040), ("cuffinner_" + side, 1.5, 0.030)):
        f.frill(name, pts, [d * 0.75 - Vector((s * lean, 0, 0)) for d in radial], radial, width, f.mat(WHITE),
                "arm", pleats=12, part="cuff_" + side)
    # 青い帯を巻いてリボンを結ぶ
    f.tube("cufftie_" + side, pts, 0.0042, f.mat(BLUE), "arm", closed=True, part="cuff_" + side)
    T.bow(f, "wristbow", pts[8] + Vector((0, 0, 0.004)), 0.030, BLUE, normal=(0, 0.3, 1), tail=2.2, weights="arm")


# {
#   "責務": {"gloves": "白い短手袋と手首の飾りを作る"},
#   "処理": ["手袋", "手首の指側のフリル", "腕側へ開く袖口"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def gloves(f):
    # 手袋 → 指の側のフリル → 腕の側の袖口
    for s in (1, -1):
        P.glove(f, s, WHITE)
        P.wrist_frill(f, s, WHITE, BLUE)
        glove_cuff(f, s)


# ===== 王冠 =====
# {
#   "責務": {"crown_frame": "王冠を載せる位置と向きを決める"},
#   "処理": ["頭の左上を選ぶ", "髪の外側に中心を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"base": "底の中心", "u": "左右の軸", "v": "前後の軸", "up": "上の軸"}
# }
def crown_frame(f):
    # 頭の左上の方向 d で、髪の外側に中心を置く
    c, radius = T.head_frame(f)
    d = Vector((-0.50, 0.12, 0.86)).normalized()
    base = c + d * (radius(d) - 0.004)
    # 王冠の軸 up と、それに直角な 2 方向
    up = Vector((-0.34, 0.06, 0.94)).normalized()
    u = up.cross(Vector((0, 1, 0))).normalized()
    return base, u, up.cross(u).normalized(), up


# {
#   "責務": {"crown_band": "王冠の輪と高く尖った 5 つの山を作る"},
#   "処理": ["上へ開く輪を積んで山形にする", "下の帯の縁を付ける", "山の先に尖った先を足す"],
#   "引数": {"f": "Fit", "frame": "crown_frame の戻り値"},
#   "戻り値": []
# }
def crown_band(f, frame):
    base, u, v, up = frame
    # 80 点の輪を 6 段積む。peak の所だけ高く外へ開いて、山になる
    gold = f.mat(GOLD, gloss=0.9, shadow=(0.80, 0.62, 0.46))
    n, rows = 80, []
    for t in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            peak = max(0.0, 1 - abs(((i % 16) / 8) - 1) * 1.5)      # 16 分割ごとに細い山
            h = t * (0.016 + 0.050 * peak ** 1.4)
            r = 0.031 + 0.012 * t + 0.014 * peak * t ** 2
            row.append(base + (u * math.sin(a) + v * math.cos(a)) * r + up * h)
        rows.append(row)
    # 面と、下の縁 2 本と上の縁
    f.grid("crown", rows, gold, P.head_w, 0.0008, part="hat")
    f.tube("crown_rim", rows[0], 0.0040, gold, P.head_w, closed=True, part="hat")
    f.tube("crown_rim2", rows[1], 0.0018, gold, P.head_w, closed=True, part="hat")
    f.tube("crown_edge", rows[-1], 0.0018, gold, P.head_w, closed=True, part="hat")
    # 山の先に小さな玉
    for i in range(8, n, 16):
        P.ball(f, "crown_tip", rows[-1][i], 0.0036, gold, P.head_w)


# {
#   "責務": {"crown_pin": "玉の上に立つ金の飾り棒と 2 枚の細い羽を作る"},
#   "処理": ["棒を立てる", "先の玉を置く", "左右へ開く羽を付ける"],
#   "引数": {"f": "Fit", "frame": "crown_frame の戻り値"},
#   "戻り値": []
# }
def crown_pin(f, frame):
    base, u, v, up = frame
    # 棒と先の玉を立てる
    gold = f.mat(GOLD, gloss=0.9, shadow=(0.80, 0.62, 0.46))
    root, head = base + up * 0.056, base + up * 0.084
    f.tube("crown_pin", [root, head], 0.0030, gold, P.head_w, part="hat")
    P.ball(f, "crown_pinhead", head, 0.0068, gold, P.head_w)
    # 左右に細い羽と、その先の玉
    for s in (1, -1):
        leaf = [head + u * (s * x) + up * y for x, y in ((0.002, 0.004), (0.010, 0.015), (0.016, 0.026))]
        f.tube("crown_wing", leaf, 0.0034, gold, P.head_w, part="hat")
        P.ball(f, "crown_wingtip", leaf[-1], 0.0040, gold, P.head_w)


# {
#   "責務": {"crown": "水色の玉を抱いた王冠を作る"},
#   "処理": ["位置を決める", "輪を作る", "玉と上の飾りと前の石を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def crown(f):
    # 輪、中の水色の玉、上の飾り
    frame = crown_frame(f)
    base, u, v, up = frame
    crown_band(f, frame)
    P.ball(f, "crown_orb", base + up * 0.033, 0.030, f.mat(PEARL, gloss=1.0), P.head_w)
    crown_pin(f, frame)
    # n は王冠の前側の向き。台と青い石を置く
    n = (v if v.y > 0 else -v)
    f.button("crown_seat", base + n * 0.035 + up * 0.012, n, 0.0115, f.mat(GOLD, gloss=0.9), P.head_w)
    f.button("crown_gem", base + n * 0.039 + up * 0.012, n, 0.0078, f.mat(BLUE, gloss=1.0), P.head_w)


# ===== 組み立て =====
# {
#   "責務": {"build": "段フリルドレス一式を組み立てる"},
#   "処理": ["身頃", "パフ袖", "土台スカート", "段フリル", "腰のリボン", "首飾り", "後ろの閉じ", "袖リボン", "手袋", "王冠", "靴下と靴"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、袖、スカート
    top = bodice(f)
    for s in (1, -1):
        puff_sleeve(f, s)
    base_skirt(f)
    tiers(f)
    # リボンと首飾り、背中
    hip_bow(f)
    choker(f)
    neck_ribbon(f, top)
    back_closure(f, top)
    sleeve_ribbons(f)
    # 手袋、王冠、靴下と靴
    gloves(f)
    crown(f)
    T.socks(f, (252, 244, 250), top_z=0.71, band=WHITE)
    T.shoes(f, color=WHITE, sole_color=(176, 180, 224), style="strap", accent=SKY, gloss=0.7)
