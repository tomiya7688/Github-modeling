# ===== このファイルの地図 =====
# 作る物: 白ブラウス、大きな襟、縞のリボン、こげ茶プリーツと金の線、かばんと肩ひも、靴下、靴、白い魔女帽子
# 呼ばれる順:
#   build
#     blouse → wide_collar (← collar_edge) → witch_skirt
#     → shoulder_frills (← _sleeve_arc) → collar_badge
#     → satchel (→ bag_gold) → (縞のリボン、靴下、靴)
#     → witch_hat → _brim / _crown (どちらも _clear_head を使う)
# 関数の役割:
#   blouse … ブラウス
#   collar_edge / wide_collar / collar_badge … 大きな襟
#   witch_skirt … スカート
#   satchel / bag_gold … かばん
#   shoulder_frills / _sleeve_arc … 肩のフリル
#   witch_hat / _clear_head / _brim / _crown … 帽子
# C は _cute_parts、P は _outing_parts、S は _taut_strap (同じフォルダの共通部品)

# 参考画像プリセット: 白ブラウス、大きな襟、縞のリボン、こげ茶プリーツと金の線、白い魔女帽子、ななめがけかばん。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _outing_parts as P
import _taut_strap as S

NAME = "白魔女のおでかけ"
ORDER = 300
WHITE, DARK, GOLD, LEATHER = (248, 247, 250), (74, 56, 54), (214, 168, 84), (112, 68, 54)
STRIPE = (214, 70, 156)


# ===== ブラウス =====
# {
#   "責務": {"blouse": "ふくらんだ袖とフリル袖口の白ブラウスを作る"},
#   "処理": ["身頃と袖を作る", "袖口にフリルを付ける", "黒いボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def blouse(f):
    body = T.top(f, WHITE, hem_z=1.035, sleeve=0.98, ease=0.014, collar="shirt", drape=0.55, sleeve_loose=0.024,
                 stitch=(200, 198, 214))
    # 袖口のフリルと、前の黒いボタン 3 個
    C.sleeve_band(f, None, WHITE, frill=WHITE, width=0.028)
    C.buttons(f, body, 0.0, (1.175, 1.130, 1.085), 0.0052, (44, 32, 36), gap=0.007)
    return body


# ===== 大きな襟 =====
# {
#   "責務": {"collar_edge": "大きな襟の縁から内側への距離を返す"},
#   "処理": ["前は V に開いて下を丸め、後ろは四角くする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def collar_edge(f, p):
    x, z = abs(p.x), p.z
    front = p.y > f.neck_y
    # low は襟の下の線 (前は外へ行くほど高い)。gap は前の V の開き (上ほど広い)
    low = f.z(1.240) + (0.45 * x if front else 0.0)
    gap = 0.45 * max(0.0, z - f.z(1.245)) if front else 1.0
    # 下の線、左右の端、前の開きのうち、いちばん厳しい値を返す
    return min(z - low, 0.108 - x, x - gap if front else 1.0)


# {
#   "責務": {"wide_collar": "茶色の二本線と山形のレース縁が付いた一枚の大きな襟を付ける"},
#   "処理": ["身頃の面を写して襟の形に切り抜き、線を面の色分けにする", "外周にレースを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def wide_collar(f, body):
    # 胸の谷を先に渡す
    T.bridge_chest([body], f.z(1.19), f.z(1.32), f.cy)
    inside = lambda p: collar_edge(f, p)
    white, dark = f.mat(WHITE), f.mat(DARK)
    # (縁からの距離の始め, 終わり, 色) で、白と茶色の線を塗り分けて、襟を切り抜く
    bands = ((0.0, 0.007, white), (0.007, 0.0105, dark), (0.0105, 0.0135, white), (0.0135, 0.0158, dark),
             (0.0158, 1.0, white))
    tris, lift = P.shell_patch(f, "wide_collar", [body], inside, 0.0014, bands)
    # 外周の線を細かい点に分け、1 つおきに下へ出し入れして山形のレースにする
    for line in P.contour(tris, lift, inside, 0.0004, extra=0.0002):
        pts = f.V.resample(line, max(8, int(sum((b - a).length for a, b in zip(line, line[1:])) / 0.0016)))
        lace = [p + Vector((0, 0.0005, -0.0012 - 0.0030 * abs(math.sin(i * math.pi / 6)))) for i,
                p in enumerate(pts)]
        P.strip(f, "wide_lace", pts, lace, dark, part="collar")


# ===== スカート =====
# {
#   "責務": {"witch_skirt": "金の二本線とレースがのぞくこげ茶のプリーツを作る"},
#   "処理": ["太もも丈のプリーツと裾レースを作る", "裾に金の線を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def witch_skirt(f):
    # 短めのプリーツに金の線を 2 本。下の肌や下着が出ないように広げ、ブラウスの裾を中へしまう
    rows = T.skirt(f, DARK, length=0.38, waist_z=1.06, flare=0.085, pleats=18, band_color=(58, 42, 42),
                   petticoat=0.014)
    P.skirt_lines(f, len(rows[0]), ((0.016, 0.0045), (0.032, 0.0045)), GOLD, gloss=0.6)
    P.cover_under(f)
    P.tuck_in(f, "top")


# ===== かばんと肩ひも =====
# {
#   "責務": {"satchel": "金の縁取りがある革のかばんと、胸を斜めに渡る肩ひもを作る"},
#   "処理": ["かばんを作って斜め前へ向ける", "ふたの縁に金の線を通す", "張った肩ひもを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": {"strap": "肩ひも"}
# }
def satchel(f, body):
    # かばんを作って斜め前へ向け、金の線を付けてから、肩ひもを張る
    T.bag(f, [body], color=LEATHER, side=-1)
    bag = S.face_front(f)
    bag_gold(f)
    return S.taut_strap(f, bag, LEATHER, GOLD)


# {
#   "責務": {"bag_gold": "かばんのふたの下の縁に金の線を通す"},
#   "処理": ["ふたの下端の列を取り、少し外へ出して管にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bag_gold(f):
    # ふたの頂点の最後の 9 個 (下の端) を少し外へ出して、金の管にする。腰の骨で動かす
    flap = next(o for o in f.coll.objects if o.name.endswith("bag_flap"))
    co = [v.co.copy() for v in flap.data.vertices][-9:]
    out = Vector((-0.55, 0.83, 0)) * 0.002
    f.tube("bag_gold", [p + out for p in co], 0.0022, f.mat(GOLD, gloss=0.8), lambda p: {"J_Bip_C_Hips": 1.0},
           part="bag", line=0)


# ===== 肩のフリル =====
# {
#   "責務": {"shoulder_frills": "肩の袖付けに沿う白いフリルを付ける"},
#   "処理": ["左右の袖の付け根の上側の弧を測る", "手先の向きへ広がるフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def shoulder_frills(f):
    for s, side in ((1, "R"), (-1, "L")):
        # 袖ごとに、付け根の弧を取ってフリルを垂らす
        sleeve = next(o for o in f.coll.objects if o.get("part") == "sleeve_" + side and "_sleeve" in o.name)
        path, outs, normals = _sleeve_arc(f, sleeve, s, f.x(0.128))
        f.frill("shoulder_frill_" + side, path, outs, normals, 0.024, f.mat(WHITE),
                lambda p: f.weights_at(p, side), closed=False, pleats=14, part="sleeve_" + side)


# {
#   "責務": {"_sleeve_arc": "袖の指定の位置を、前から上を通って後ろへ回る弧を返す"},
#   "処理": ["断面の中心を求める", "中心から光線を当てて袖の表面を取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "sleeve": "袖", "s": "左右の向き", "x": "腕に沿う位置 (m)"},
#   "戻り値": ["弧の点列", "フリルの広がる向き", "ひだが前後する向き"]
# }
def _sleeve_arc(f, sleeve, s, x):
    # 指定の x に近い頂点から、断面の中心 c を求める
    near = [v.co for v in sleeve.data.vertices if abs(v.co.x * s - x) < 0.014]
    c = Vector((s * x, sum(v.y for v in near) / len(near), sum(v.z for v in near) / len(near)))
    tree = T.BVHTree.FromPolygons([v.co for v in sleeve.data.vertices],
                                  [list(p.vertices) for p in sleeve.data.polygons])
    path, outs, normals = [], [], []
    # 前から上を通って後ろへ (-105 度から 105 度)、外から中心へ光線を当てて表面の点を取る。外れたら 0.035 の円で代える
    for i in range(25):
        a = math.radians(-105 + 210 * i / 24)
        d = Vector((0, math.sin(a), math.cos(a)))
        hit = tree.ray_cast(c + d * 0.2, -d, 0.2)[0]
        path.append((hit or c + d * 0.035) + d * 0.0015)
        outs.append((d * 0.55 + Vector((s, 0, 0))).normalized())
        normals.append(d)
    return path, outs, normals


# ===== 襟の飾り =====
# {
#   "責務": {"collar_badge": "大きな襟の左胸に金と桃色の丸い飾りを付ける"},
#   "処理": ["襟の面の上の点を取る", "金の輪と桃色の玉を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def collar_badge(f):
    # 襟の上の点に、金の丸と桃色の玉を重ねる
    lay = T.layer(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar")])
    p = lay(Vector((-0.064, 0.3, f.z(1.268))), 0.002)
    n = Vector((-0.3, 1, 0.1))
    f.button("badge", p, n, 0.0105, f.mat(GOLD, gloss=0.9), part="trim")
    f.button("badge_gem", p + n.normalized() * 0.0045, n, 0.0064, f.mat((240, 120, 170), gloss=0.6), part="trim")


# ===== 帽子 =====
# {
#   "責務": {"witch_hat": "つばの波打つ大きな白い魔女帽子をかぶせる"},
#   "処理": ["頭と髪の大きさを測る", "つば・とんがり・帯・つばのフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def witch_hat(f):
    # 頭の中心 c と、向きごとの髪の外までの距離 radius を取る
    c, radius = T.head_frame(f)
    # 帽子の軸 up は後ろへ傾ける。u は up に直角な横向き
    up = Vector((0.08, -0.40, 1)).normalized()
    u = Vector((1, 0, 0))
    u = (u - up * u.dot(up)).normalized()
    # かぶる位置 base と、かぶり口の半径 R を髪の大きさから決める
    base = c + up * (radius(up) * 0.62)
    R = max(radius((base + d * 0.1 - c).normalized()) for d in (u, -u, up.cross(u), -up.cross(u))) * 0.82 + 0.008
    frame = (c, radius, base, up, u, up.cross(u), R)
    # つばと、とんがりを作る
    _brim(f, frame)
    _crown(f, frame)


# ===== 帽子の部品 =====
# {
#   "責務": {"_clear_head": "帽子の点が髪にめり込まないように外へ出す"},
#   "処理": ["頭の中心からの向きで髪の外側を測る", "内側なら押し出す"],
#   "引数": {"frame": "帽子の座標系", "p": "点", "gap": "浮き"},
#   "戻り値": {"point": "点"}
# }
def _clear_head(frame, p, gap=0.006):
    c, radius = frame[0], frame[1]
    # 髪の外側 + gap より内側の点は、同じ向きのまま外へ押し出す
    d = p - c
    r = radius(d.normalized(), 0.0)
    return p if d.length >= r + gap else c + d.normalized() * (r + gap)


# {
#   "責務": {"_brim": "波打つ広いつばと外周のフリルを作る"},
#   "処理": ["外へ行くほど垂らして波を付ける", "内側寄りにフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "frame": "帽子の座標系"},
#   "戻り値": []
# }
def _brim(f, frame):
    c, radius, base, up, u, v, R = frame
    n = 96
    rows = []
    # 9 段の輪を外へ広げる。t は内側から外周への割合で、外ほど下がり、波が大きい
    for j in range(9):
        t = j / 8
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = u * math.cos(a) + v * math.sin(a)
            wave = 0.011 * math.sin(a * 5 + 0.6) * t ** 1.5 + 0.004 * math.sin(a * 11) * t * t
            drop = -0.040 * t * t + 1.3 * wave
            row.append(_clear_head(frame, base + d * (R + 0.140 * t) + up * drop, 0.004))
        rows.append(row)
    # 白い布に影と点線を入れて、面を張る
    m = f.cloth(WHITE, (("grad", 0.7, 0.0, T.shade_of(WHITE), 0.45), ("hline", 0.86, 0.012, (206, 202, 218), 60)),
                size=(512, 256))
    w = lambda p: T.HEADW
    f.grid("hat_brim", rows, m, w, 0.0001, part="hat")
    # 外周の 1 つ内側の輪から、フリルを垂らす
    outs = [(p - base).normalized() for p in rows[-1]]
    f.frill("hat_frill", [p.copy() for p in rows[-2]], [o * 0.9 - up * 0.45 for o in outs], [up] * n, 0.019,
            f.mat((238, 236, 244)), w, pleats=40, part="hat")


# {
#   "責務": {"_crown": "先の折れたとんがりと茶色の帯を作る"},
#   "処理": ["上へ細くしながら後ろへ曲げる", "折れ目のしわを形で付ける", "帯を二本斜めに巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "frame": "帽子の座標系"},
#   "戻り値": []
# }
def _crown(f, frame):
    c, radius, base, up, u, v, R = frame
    n = 48
    H = 0.270

    # {
    #   "責務": {"at": "とんがりの表面の点を返す"},
    #   "処理": ["細くしながら後ろへ曲げる", "折れ目のしわを足して髪の外へ出す"],
    #   "引数": {"t": "根元からの割合", "a": "一周の角度", "over": "帯を浮かせる量"},
    #   "戻り値": {"point": "点"}
    # }
    def at(t, a, over=0.0):
        d = u * math.cos(a) + v * math.sin(a)
        r = R * (1 - t) ** 0.85 + 0.003 + over
        bend = u * (0.075 * T.smooth01((t - 0.45) / 0.55) ** 1.5) - up * (0.050 * T.smooth01((t - 0.7) / 0.3))
        crease = 0.0075 * math.exp(-((t - 0.55) / 0.07) ** 2) * math.sin(a * 3 + t * 22)
        return _clear_head(frame, base + d * (r + crease) + up * (H * t) + bend, 0.004 + over)

    # 25 段 x 48 点でとんがりを作る
    rows = [[at(j / 24, 2 * math.pi * i / n) for i in range(n)] for j in range(25)]
    m = f.cloth(WHITE, (("grad", 0.0, 1.0, T.shade_of(WHITE), 0.25),), size=(512, 512))
    w = lambda p: T.HEADW
    f.grid("hat_crown", rows, m, w, 0.001, part="hat")
    # 茶色の帯を 2 本。位相をずらした波で、斜めに交差させる
    for phase, level in ((0.0, 0.15), (math.pi, 0.19)):
        rows = [[at(level + 0.085 * math.sin(2 * math.pi * i / n + phase) + dt, 2 * math.pi * i / n, 0.0012)
                 for i in range(n)] for dt in (-0.014, 0.014)]
        f.grid("hat_band", rows, f.mat(DARK), w, 0, part="hat")


# ===== 組み立て =====
# {
#   "責務": {"build": "白魔女の服を組み立てる"},
#   "処理": ["ブラウスと大きな襟", "スカート", "肩のフリルと襟の飾り", "かばんと肩ひも", "縞のリボン", "靴下と靴", "帽子"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # ブラウス、大きな襟、スカート
    body = blouse(f)
    wide_collar(f, body)
    witch_skirt(f)
    # この衣装のリボンは縞模様にする指定を、先に入れておく
    f.parts.setdefault("ribbon", {}).update(color=(96, 78, 76), pattern="stripe", color2=STRIPE, scale=1.5,
                                            angle=45)
    # 肩のフリルと襟の飾り
    shoulder_frills(f)
    collar_badge(f)
    # ひもを先に掛け、リボンを結ぶ間だけ襟の一部として扱ってひもの上に載せる
    strap = satchel(f, body)
    strap["part"] = "collar"
    P.ribbon(f, 1.300, 0.056, (96, 78, 76), tail=0.070)
    strap["part"] = "bag"
    # 靴下、靴、帽子。最後に全体の輪郭線を細くする
    T.socks(f, color=WHITE, top_z=0.22)
    T.shoes(f, color=(104, 64, 52), sole_color=(62, 38, 34), style="strap", accent=GOLD, sole_h=0.026)
    witch_hat(f)
    P.thin_lines(f)
