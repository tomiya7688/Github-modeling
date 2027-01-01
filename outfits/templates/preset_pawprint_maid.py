# ===== このファイルの地図 =====
# 作る物: 黒と白の猫メイド (白い身頃、黒い別袖、付け襟とタイ、肩ひも、黒の段スカート、太ベルトと肉球エプロン、ヘッドドレス、猫耳、ニーソと靴)
# 呼ばれる順:
#   build
#     bodice → detached_sleeves (→ sleeve_top, sleeve_lacing)
#     → collar_and_tie (→ neck_band, neck_tie, collar_point ← skin_spot)
#     → straps → skirt → belt_apron → head (→ hair_paw) → legs
# 関数の役割:
#   bodice … 身頃
#   detached_sleeves / sleeve_top / sleeve_lacing … 別袖
#   skin_spot … 首元の肌の少し外の点
#   neck_band / neck_tie / collar_point / collar_and_tie … 首まわり
#   straps, skirt, belt_apron, head, hair_paw, legs … 名前の部位
# P は _preset_parts、A は _presetA_parts、F は _five_parts (同じフォルダの共通部品)

# 参考画像プリセット: 黒と白の猫メイド。付け襟と黒いタイ、別袖、肩ひも、黒い太ベルト、肉球のエプロン、黒の段スカート。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _presetA_parts as A
import _five_parts as F

NAME = "肉球の黒白猫メイド"
ORDER = 325
WHITE, BLACK, EDGE, BLUE, PAW = (251, 250, 253), (68, 60, 74), (106, 96, 116), (128, 158, 232), (156, 168, 238)
WHITE_LOOK = ("cotton", WHITE, (208, 204, 228))
BLACK_LOOK = ("cotton", BLACK, EDGE)


# ===== 身頃 =====
# {
#   "責務": {"bodice": "胸元を谷間が出ない高さで閉じた白い身頃と縁のフリルを作る (部品 body)"},
#   "処理": ["袖なしの閉じた身頃を作る", "胸元の縁にフリルを立てる", "縁の左右に黒いリボンを飾りとして置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bodice(f):
    # 閉じた身頃 → 胸元のフリル → 左右の黒いリボン
    edge = F.camisole_bodice(f, WHITE, "bodice", hem_z=1.030)
    F.neckline_frill(f, "bodicefrill", edge, WHITE_LOOK, width=0.022)
    F.ribbon_decor(f, 0.070, 1.306, 0.022, BLACK, side="both", tail=0.9)


# ===== 別袖 =====
# {
#   "責務": {"detached_sleeves": "身頃から分かれた黒い別袖を左右に作る (部品 sleeve_R / sleeve_L)"},
#   "処理": ["袖だけを残す", "二の腕より肩側を切り落とす", "上下の口にフリルを付ける", "編み上げの紐を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def detached_sleeves(f):
    before = set(f.coll.objects)
    # 長袖の上着をいったん作り、袖以外の部品は消す
    T.top(f, BLACK, hem_z=1.200, sleeve=1.0, ease=0.012, collar="none", sleeve_loose=0.022, name="det",
          placket=False, cuff_color=BLACK)
    for o in [o for o in f.coll.objects if o not in before and not str(o.get("part")).startswith("sleeve")]:
        F.remove(o)
    # 左右の袖ごとに、肩側を切り落とし、上の口の飾りと編み上げを付ける
    for s, side in ((1, "R"), (-1, "L")):
        sleeve = next(o for o in P.objs(f, "sleeve_" + side) if o.name.startswith(f.prefix + "_det"))
        F.cut_sleeve(sleeve, s, f.x(0.215))
        sleeve_top(f, s, side)
        sleeve_lacing(f, sleeve, s, side)
    # 袖口にフリル
    P.cuff_ruffle(f, 0.026, BLACK_LOOK, flare=0.6, name="detcuff")


# {
#   "責務": {"sleeve_top": "別袖の上の口に黒い帯と白いフリルを巻く"},
#   "処理": ["腕の輪を測る", "帯と両側へ開くフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "side": "R か L"},
#   "戻り値": []
# }
def sleeve_top(f, s, side):
    # 腕の輪を 2 つ取って黒い帯を張り、肩の向きへ開くフリルを付ける
    near, radial = A.arm_ring(f, s, f.x(0.212), 0.0052)
    far = A.arm_ring(f, s, f.x(0.236), 0.0090)[0]
    f.grid("detband_" + side, [near, far], f.mat(BLACK), "arm", 0.0006, part="sleeve_" + side)
    P.W.ruffle(f, "detfrill_" + side, near, [d * 0.45 + Vector((-s, 0, 0)) for d in radial], radial, 0.018, 11,
               WHITE_LOOK, "arm", depth=0.15, closed=True, part="sleeve_" + side, lobe=0.08)


# {
#   "責務": {"sleeve_lacing": "別袖の前側に白い交差の紐を通す"},
#   "処理": ["袖の表面に斜めの紐を2本ずつ置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "sleeve": "袖", "s": "左右の向き", "side": "R か L"},
#   "戻り値": []
# }
def sleeve_lacing(f, sleeve, s, side):
    # 袖の 2 か所に、向きの違う斜めの紐を重ねて交差させる
    zc = f.z(1.368)
    for cx in (f.x(0.365), f.x(0.425)):
        for d in (1, -1):
            pts = [f.surface(sleeve, s * (cx + 0.014 * (t / 4 - 1)), zc + d * 0.010 * (t / 4 - 1), gap=0.0022)
                   for t in range(9)]
            F.ribbon_strap(f, "detlace_" + side, P.W.smooth_points([p for p in pts if p], 3), 0.0075, WHITE,
                           part="sleeve_" + side)


# ===== 首まわり: 肌の上の点 =====
# {
#   "責務": {"skin_spot": "首元の肌の少し外の点を返す"},
#   "処理": ["前の斜め上から光線を当てる", "外れたら一番近い肌を使う", "面の外向きと光線の向きの中間へ浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "x": "左右位置", "z": "基準の体の高さ", "gap": "肌からの浮き (m)"},
#   "戻り値": {"p": "点"}
# }
def skin_spot(f, x, z, gap):
    # 前の斜め上の方向 d から胴へ光線を当てる。外れた時は一番近い肌の点を使う
    d = Vector((0, 1, 0.6)).normalized()
    start = Vector((x, f.neck_y, f.z(z))) + d * 0.3
    hit, normal = f.torso.ray_cast(start, -d)[:2]
    if hit is None:
        hit, normal = f.torso.find_nearest(Vector((x, f.neck_y, f.z(z))))[:2]
    # 面の向きが裏なら反転してから、面の外向きと d の中間の方向へ gap だけ浮かせる
    if normal.dot(d) < 0:
        normal = -normal
    return hit + (normal + d).normalized() * gap


# ===== 首まわり: 付け襟とタイ =====
# {
#   "責務": {"collar_point": "付け襟の尖った襟先を片側作る"},
#   "処理": ["首の脇と前中央から外の縁と襟先へ広がる面を肌に沿わせる", "外の縁と平行に黒い線を2本通す", "外周に縁の線を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き"},
#   "戻り値": []
# }
def collar_point(f, s):
    # 内側の縁は首の脇から前中央、外側の縁は肩寄りの角から襟先 (x, z)
    inner, outer = ((0.033, 1.444), (0.002, 1.428)), ((0.062, 1.414), (0.036, 1.374))
    # 13 段 x 11 点の面を、内側の線から外側の線へ向けて肌に沿わせる
    rows = []
    for j in range(13):
        t = j / 12
        (ax, az), (bx, bz) = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in (inner, outer)]
        rows.append([skin_spot(f, s * (ax + (bx - ax) * i / 10), az + (bz - az) * i / 10, 0.0062)
                     for i in range(11)])
    f.grid("detcollar", rows, f.mat(WHITE), "torso", 0.0008, loop=False, part="collar")
    # 外の縁と平行な黒い線を 2 本 (7, 8 番目の列)
    lift = Vector((0, 0.0010, 0.0006))
    for k in (7, 8):
        P.trim(f, "detcollar_line", [r[k] + lift for r in rows], 0.0009, BLACK, "torso", part="collar")
    # 外周をつないで縁の線にする
    edge = rows[0] + [r[-1] for r in rows[1:]] + rows[-1][::-1][1:]
    P.trim(f, "detcollar_edge", [q + lift * 0.5 for q in edge], 0.0005, EDGE, "torso", part="collar")


# {
#   "責務": {"neck_band": "首の細い所に付け襟の台になる白い帯を巻く"},
#   "処理": ["首の輪を上下で測る", "2本の輪の間に面を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def neck_band(f):
    # 首の上下 2 つの輪の間に、白い帯を張る
    low = A.neck_ring(f, 1.430, 0.0030)[0]
    high = A.neck_ring(f, 1.446, 0.0026)[0]
    f.grid("neckband", [low, high], f.mat(WHITE), "torso", 0.0007, part="collar")


# {
#   "責務": {"neck_tie": "襟の合わせ目から下へ広がる黒いひだのタイを作る"},
#   "処理": ["段ごとに幅を広げて肌に沿わせる", "下ほど深いひだを付ける", "上端に結び目を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def neck_tie(f):
    rows = []
    # 段を下るほど幅を広げ、下ほど深いひだ (sin) を付ける
    for j in range(15):
        t = j / 14
        half, z = 0.006 + 0.024 * t, 1.424 - 0.070 * t   # 胸当てに掛からない短めの丈 (依頼者指定)
        rows.append([skin_spot(f, half * (i / 8 - 1), z, 0.0050 + 0.0008 * t * (1 + math.sin(i * 1.6)))
                     for i in range(17)])
    satin = P.cloth(f, "satin", BLACK)
    f.grid("tie", rows, satin, "torso", 0.0007, loop=False, part="collar")
    # 上端に結び目
    knot = skin_spot(f, 0.0, 1.425, 0.0080)
    f.button("tie_knot", knot, Vector((0, 1, 0.6)), 0.0075, satin, "torso", part="collar")


# {
#   "責務": {"collar_and_tie": "首の帯、黒いひだのタイ、尖った付け襟を作る (部品 collar)"},
#   "処理": ["首の帯", "下へ広がるタイ", "左右の襟先"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def collar_and_tie(f):
    neck_band(f)
    # 帯 → タイ → 左右の襟先
    neck_tie(f)
    for s in (1, -1):
        collar_point(f, s)


# ===== 肩ひもとスカート =====
# {
#   "責務": {"straps": "黒い肩ひもと肩の白いフリルを背中の帯までつなぐ (部品 strap / trim)"},
#   "処理": ["黒いひもにフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def straps(f):
    F.shoulder_straps(f, BLACK, width=0.012, look=WHITE_LOOK, frill=0.040, z0=1.300)


# {
#   "責務": {"skirt": "黒の段スカートと白い裾フリルを作り、両脇に青い細リボンを置く"},
#   "処理": ["内側の白いフリル", "黒の2段と裾フリル", "脇の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    # 裾の形を決め、内側の白いフリル → 黒の 2 段と裾フリル → 脇の青いリボン
    bell = P.skirt_bell(f, 1.050, 0.752, 0.238, 0.195, power=0.72)
    ring, outs = bell(0.93)
    P.ring_frill(f, "underfrill", ring, outs, 0.036, WHITE_LOOK, 34, spread=0.45)
    F.tiered_skirt(f, bell, BLACK, EDGE, WHITE_LOOK, split=0.66, width=0.028)
    F.ribbon_decor(f, 0.165, 0.872, 0.024, BLUE, side="both", tail=1.8)


# ===== ベルトとエプロン =====
# {
#   "責務": {"belt_apron": "黒い太ベルトと肉球のエプロン、背中の結びを作る"},
#   "処理": ["ベルトとボタンの飾り", "前のエプロン", "青いリボンと肉球の飾り", "背中の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def belt_apron(f):
    F.high_waist(f, "belt", 1.030, 1.105, BLACK, EDGE)
    # ベルトを張り、左右 2 個ずつのボタンは飾りの一覧 (f.decor) に登録する
    for z in (1.085, 1.052):
        f.decor.append({"type": "button", "side": "both", "x": 0.020, "z": z, "size": 0.0055,
                        "color": (214, 206, 228)})
    # 前掛け
    F.front_apron(f, "apron_front", 1.038, 0.842, (50, 50), WHITE_LOOK, width=0.030)
    # 配置は参考どおり (x が正の側は、正面から見て左)
    # 青いリボンと、大きさの違う肉球 4 個 (x, 高さ, 大きさ, 角度)
    F.ribbon_decor(f, 0.062, 0.990, 0.036, BLUE, tail=1.6)
    for x, z, r, angle in ((0.018, 0.886, 0.040, 0.0), (0.072, 0.911, 0.023, 20.0), (0.040, 0.936, 0.013, 0.0),
                           (-0.040, 0.885, 0.013, -10.0)):
        f.decor.append({"type": "paw", "x": x, "z": z, "size": r, "angle": angle, "color": PAW})
    # 背中の蝶結び
    F.back_tie(f, "apron_backbow", 1.066, 0.068, 0.19, WHITE)


# ===== 頭 =====
# {
#   "責務": {"head": "黒いひもと青いリボンのヘッドドレス、肉球の髪留め、猫耳を付ける"},
#   "処理": ["ヘッドドレス", "頂点の青いリボン", "前髪の肉球", "耳が無ければ猫耳"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def head(f):
    # ヘッドドレスを作り、頭の弧の頂点 (24 番目) に青いリボンを置く
    P.headdress(f, WHITE_LOOK, WHITE, BLACK)
    top, out = P.head_arc(f, gap=0.020)
    w = lambda p: T.HEADW
    P.big_bow(f, "hd_topbow", top[24] + out[24] * 0.014 + Vector((0, 0.012, 0)), (0, 1, 0.35), 0.042,
              P.cloth(f, "satin", BLUE), w, part="other")
    # 前髪に肉球の髪留め、最後に猫耳
    p, n = F.hair_spot(f, (-0.40, 0.80, 0.42), 0.006)
    hair_paw(f, p, n, 0.017)
    F.cat_ears(f, BLACK, (190, 150, 170))


# {
#   "責務": {"hair_paw": "白い台に青い肉球の髪留めを作る"},
#   "処理": ["台の丸と指の丸を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "位置", "n": "外向き", "r": "半径"},
#   "戻り値": []
# }
def hair_paw(f, p, n, r):
    # 台の向きから右・上の軸を取る
    right, up, front = P.bow_axes(n)
    head = lambda q: T.HEADW
    # (右へ, 上へ, 大きさ) を 5 組: 大きい丸 1 つと指の丸 4 つ
    pads = ((0.0, -0.25, 0.62), (-0.68, 0.34, 0.27), (-0.24, 0.72, 0.28), (0.24, 0.72, 0.28), (0.68, 0.34, 0.27))
    # 白い台の丸の少し前に、青い丸を重ねる
    for x, y, k in pads:
        c = p + right * (x * r) + up * (y * r)
        f.button("hairpaw_base", c, front, r * k * 1.3, f.mat(WHITE), head, part="hat")
        f.button("hairpaw", c + front * 0.0036, front, r * k * 0.85, f.mat(PAW), head, part="hat")


# ===== 脚 =====
# {
#   "責務": {"legs": "白ニーソと黒い靴、付け外しできる太ももの帯を作る"},
#   "処理": ["靴下と靴", "フリル付きの帯を飾りとして置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legs(f):
    # 靴下 → 継ぎ目を閉じる → 靴 → 太ももの帯
    T.socks(f, WHITE, top_z=0.62, band=(234, 230, 244))
    P.weld_socks(f)
    T.shoes(f, color=BLACK, sole_color=(44, 38, 50), style="strap", accent=EDGE, gloss=0.6, sole_h=0.028)
    F.legband_decor(f, BLACK, frill=True, z=0.695, size=0.012, side="left")


# ===== 組み立て =====
# {
#   "責務": {"build": "肉球の黒白猫メイドを組み立てる"},
#   "処理": ["身頃", "別袖", "付け襟とタイ", "肩ひも", "スカート", "ベルトとエプロン", "頭", "脚", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 上の服 → スカートとエプロン → 頭と脚。最後に陰を焼き込む
    bodice(f)
    detached_sleeves(f)
    collar_and_tie(f)
    straps(f)
    skirt(f)
    belt_apron(f)
    head(f)
    legs(f)
    P.finish(f)
