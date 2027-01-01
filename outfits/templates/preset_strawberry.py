# ===== このファイルの地図 =====
# 作る物: 肩出しの白いフリルブラウス、ふくらみ袖、桃色のハイウエストスカートと肩ひも、黄色の編み上げ、首のひも、髪飾り、猫耳、白ニーソと靴
# 呼ばれる順:
#   build
#     bodice → sleeves (→ sleeve_top_frill) → cuffs → skirt (→ flared)
#     → corset_belt (→ belt_rows → ease_steps)
#     → straps (→ strap_path → strap_point, shoulder_frill → strap_columns)
#     → placket → (胸のリボン) → choker → yellow_lacing → side_bow → legwear
#     → hair_pins (→ strawberry) → (猫耳)
# 関数の役割: 上から順に、身頃と袖、前立てと首、肩ひも、スカートと腰帯、黄色の飾り、頭、脚
# strap_columns は同じ名前の定義が 2 つあり、後の方 (点の座標を返す方) が使われる
# P は _preset_parts、F は _five_parts (同じフォルダの共通部品)

# 参考画像プリセット: 肩出しの白いフリルブラウス、桃色の肩ひも付きハイウエストスカート、黄色の編み上げ、白ニーソ。
import math, os, sys
import bpy
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F

NAME = "いちごのハイウエストスカート"
ORDER = 320
WHITE, PINK, ROSE, YELLOW = (251, 249, 252), (247, 160, 190), (232, 108, 150), (250, 214, 110)
WHITE_LOOK = ("cotton", WHITE, (214, 200, 224))
# 寸法はすべて基準の体の m。腰帯の上端、袖を切り落とす左右位置、首のひもの高さ
BELT_TOP, SHOULDER_CUT, CHOKER_Z = 1.150, 0.156, 1.408


# ===== 身頃 =====
# {
#   "責務": {"bodice": "胸元を水平に閉じた肩出しの白い身頃を作り、上の縁に下向きのフリルを回す"},
#   "処理": ["胸の高さより下だけの身頃を張る", "胸の谷を先に渡す", "縁にフリルと桃色寄りの縫い目を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bodice(f):
    # 裾は腰帯の中で終わらせ、スカートの外へ白がのぞかないようにする
    edge = F.camisole_bodice(f, WHITE, "blouse", hem_z=1.09)
    F.settle_chest(f)
    # 身頃の表面に沿わせて、胸元の縁に下向きのフリルと線を回す
    body = next(o for o in P.objs(f, "body") if "_blouse" in o.name)
    lay = T.layer(f, [body])
    outs = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in edge]
    path = [lay(p - Vector((0, 0, 0.002)), 0.0058) for p in edge]
    P.ruffle(f, "chestfrill", path, [o * 0.34 + Vector((0, 0, -1)) for o in outs], outs, 0.036, 28, WHITE_LOOK,
             "torso", depth=0.22, closed=True, lobe=0.09)
    P.trim(f, "chestfrill_seam", [p + o * 0.001 for p, o in zip(path, outs)], 0.0022, WHITE_LOOK[2], "torso", True)


# ===== 袖と手首 =====
# {
#   "責務": {"sleeves": "肩を出した別仕立てのふくらみ袖を作る"},
#   "処理": ["長袖の服を作って袖だけを残す", "肩側を切り落とす", "切り口に短いフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def sleeves(f):
    # 長袖の上着をいったん作り、袖以外の部品は消す
    before = set(f.coll.objects)
    T.top(f, WHITE, hem_z=1.10, sleeve=0.95, ease=0.010, collar="none", neck=0.045, frill=False, drape=0.8,
          sleeve_loose=0.022, stitch=(204, 196, 220), name="arm", placket=False)
    for o in [o for o in f.coll.objects if o not in before]:
        if not o.get("part", "").startswith("sleeve_"):
            F.remove(o)
    # 左右の袖を肩の位置で切り落とし、切り口にフリルを付ける
    for s, side in ((1, "R"), (-1, "L")):
        sleeve = next(o for o in P.objs(f, "sleeve_" + side) if "_arm_sleeve" in o.name)
        x = f.x(SHOULDER_CUT)
        F.cut_sleeve(sleeve, s, x)
        sleeve_top_frill(f, sleeve, s, side, x)


# {
#   "責務": {"sleeve_top_frill": "切り落とした袖の上の口に、肩側へ開くフリルを付ける"},
#   "処理": ["切り口の頂点を角度順に並べる", "肩の方へ開くフリルと縫い目を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "sleeve": "切った袖", "s": "左右の向き", "side": "R か L", "x": "切った左右位置 (この体の m)"},
#   "戻り値": []
# }
def sleeve_top_frill(f, sleeve, s, side, x):
    # 切り口の頂点を集め、中心のまわりの角度の順に並べる
    ring = [v.co.copy() for v in sleeve.data.vertices if abs(v.co.x * s - x) < 0.0006]
    c = sum(ring, Vector()) / len(ring)
    ring.sort(key=lambda p: math.atan2(p.y - c.y, p.z - c.z))
    outs = [Vector((0, p.y - c.y, p.z - c.z)).normalized() for p in ring]
    # 肩の側へ開くフリルと、桃色の縫い目
    P.ruffle(f, "armfrill" + side, ring, [o * 0.55 + Vector((-s, 0, 0)) for o in outs], outs, 0.013, 13,
             WHITE_LOOK,
             "arm", depth=0.18, closed=True, part="sleeve_" + side, lobe=0.09)
    P.trim(f, "armseam_" + side, [p + o * 0.001 for p, o in zip(ring, outs)], 0.0022, ROSE, "arm", True,
           "sleeve_" + side)


# {
#   "責務": {"cuffs": "手首にフリルと桃色のリボンを付ける"},
#   "処理": ["袖口のフリル", "帯", "蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cuffs(f):
    # 手首のフリル
    P.cuff_ruffle(f, 0.030, WHITE_LOOK, flare=0.55)
    # 左右の袖口に桃色の帯と、外側に蝶結び
    for s in (1, -1):
        ring, out = P.sleeve_end(f, s)
        path = [p + d * 0.004 - Vector((s * 0.006, 0, 0)) for p, d in zip(ring, out)]
        f.tube("cuffband", path, 0.0042, f.mat(ROSE), "arm", closed=True, part="cuff_" + ("R" if s > 0 else "L"))
        top = max(path, key=lambda p: p.y + p.z * 0.4)
        P.big_bow(f, "cuffbow", top + Vector((0, 0.008, 0.004)), (0, 1, 0.45), 0.020, P.cloth(f, "satin", ROSE),
                  "arm", tail=0.045, part="other")


# ===== 前立て =====
# {
#   "責務": {"placket": "胸のリボンの下に、両脇へ小さなフリルが付いた前立てとボタンを作る"},
#   "処理": ["前立ての線を身頃に沿わせる", "左右へ細いフリルを出す", "小さなボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def placket(f):
    lay = T.layer(f, P.objs(f, "body"))
    # 胸の中央を上から下へ 13 点取る
    line = [lay(Vector((0, 0.3, f.z(1.270 - 0.125 * i / 12))), 0.0025) for i in range(13)]
    front = [Vector((0, 1, 0))] * len(line)
    # 左右にフリル、中央に白い帯
    for s in (1, -1):
        path = [p + Vector((s * 0.006, 0, 0)) for p in line]
        P.ruffle(f, "placket_frill%d" % (s + 1), path, [Vector((s, 0.25, 0))] * len(path), front, 0.011, 9,
                 WHITE_LOOK, "torso", depth=0.25, lobe=0.1)
    f.grid("placket_band", [[p + Vector((x, 0.001, 0)) for p in line] for x in (-0.007, 0.0, 0.007)],
           P.cloth(f, "cotton", WHITE), "torso", 0.0006, loop=False, part="trim")
    # ボタン 2 個
    for z in (1.205, 1.175):
        p = lay(Vector((0, 0.3, f.z(z))), 0.0052)
        f.button("placket_button", p, Vector((0, 1, 0)), 0.0036, f.mat((236, 190, 210), gloss=0.8), "torso",
                 part="trim")


# ===== 首のひも =====
# {
#   "責務": {"choker": "首に桃色のひもを巻き、蝶結びとハートの飾りを下げる"},
#   "処理": ["首の肌の輪を測る", "細いひもを通す", "前に蝶結びとハートを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def choker(f):
    # 首の中心から光線を当てて、首の少し外を一周する輪を作る
    c = Vector((0, f.neck_y, f.z(CHOKER_Z)))
    dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / 48 for i in range(48))]
    ring = [c + d * ((f._ray(f.torso, c, d, 0.2) or 0.035) + 0.003) for d in dirs]
    f.tube("choker", ring, 0.0038, f.mat(ROSE), "torso", closed=True, part="other")
    # 前に蝶結びとハート
    p = ring[0] + Vector((0, 0.005, 0))
    P.big_bow(f, "chokerbow", p, (0, 1, 0.1), 0.017, P.cloth(f, "satin", ROSE), "torso", part="other")
    F.heart(f, "chokerheart", p + Vector((0, 0.010, -0.015)), Vector((0, 1, 0.1)), 0.0115, ROSE)


# ===== 肩ひもの列 =====
# {
#   "責務": {"strap_columns": "3列の帯でできた肩ひもの、左右の端と中央の頂点を列ごとに返す"},
#   "処理": ["頂点を3等分する"],
#   "引数": {"strap": "肩ひもの部品"},
#   "戻り値": {"cols": "列ごとの頂点の列"}
# }
def strap_columns(strap):
    verts = list(strap.data.vertices)
    n = len(verts) // 3
    return [verts[i * n:(i + 1) * n] for i in range(3)]


# ===== 肩ひもの通り道 =====
# {
#   "責務": {"strap_path": "腰帯の前から肩を越えて背中の腰帯へ渡る肩ひもの道を返す"},
#   "処理": ["前の上り、肩の上、後ろの下りの点を置く", "折れをならす", "肌に近い点を浮かせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "身頃と下着の面の BVH 木", "s": "左右"},
#   "戻り値": {"pts": "前の下端から後ろの下端までの点列"}
# }
def strap_path(f, tree, s):
    # z0 は腰帯の上端の少し下、z1 は肩の手前の高さ
    z0, z1 = BELT_TOP - 0.008, 1.362
    front, back = [], []
    # 前と背中を 25 点ずつ下から上へ取る
    for i in range(25):
        t = i / 24
        z = f.z(z0 + (z1 - z0) * t)
        front.append(strap_point(f, tree, s * (0.066 + 0.012 * T.smooth01(t * 1.2)), z, 1))
        # 背中は下着のひもの真上を通して隠す
        back.append(strap_point(f, tree, s * 0.0635, z, -1))
    # 肩の上は、真上から体に光線を当てて点を取る
    top = [f.torso.ray_cast(Vector((s * x, f.neck_y + d, f.z(1.55))), Vector((0, 0, -1)))[0]
           for d, x in ((0.030, 0.077), (0.015, 0.075), (0.0, 0.071), (-0.015, 0.067), (-0.030, 0.064))]
    top = [q + Vector((0, 0, 0.005)) for q in top if q is not None and q.z > f.z(1.30)]
    # 前 → 肩の上 → 背中 (逆順) の順につないでならし、肌から離す
    pts = P.W.smooth_points([q for q in front + top + back[::-1] if q is not None], 3)
    return F.lift_off_skin(f, pts, 0.0048)


# {
#   "責務": {"strap_point": "指定の左右位置と高さで、身頃・下着・肌のいちばん外側の少し外の点を返す"},
#   "処理": ["前か後ろから光線を当てて外側の当たりを選ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tree": "身頃と下着の面の BVH 木", "x": "左右位置", "z": "高さ (この体の m)", "front": "前なら 1、後ろなら -1"},
#   "戻り値": {"q": "点。当たらなければ None"}
# }
def strap_point(f, tree, x, z, front):
    # 前 (front=1) か後ろ (-1) の遠くから光線を飛ばし、身頃と肌のうち外側の点を選んで少し外へ出す
    start, ray = Vector((x, f.cy + 0.7 * front, z)), Vector((0, -front, 0))
    hits = [t.ray_cast(start, ray)[0] for t in (tree, f.torso)]
    hits = [h for h in hits if h is not None]
    if not hits:
        return None
    return max(hits, key=lambda h: h.y * front) - ray * 0.0042


# {
#   "責務": {"strap_columns": "3列の帯でできた肩ひもの、左右の端と中央の点を列ごとに返す"},
#   "処理": ["頂点を3等分する"],
#   "引数": {"strap": "肩ひもの部品"},
#   "戻り値": {"cols": "列ごとの点の列"}
# }
def strap_columns(strap):
    verts = [v.co.copy() for v in strap.data.vertices]
    n = len(verts) // 3
    return [verts[i * n:(i + 1) * n] for i in range(3)]


# ===== 肩のフリルと肩ひも =====
# {
#   "責務": {"shoulder_frill": "胸元の縁より上の肩ひもの外側に、肩の上で一番広いフリルを立てる"},
#   "処理": ["外側の縁のうち身頃より上を通る点を取る", "両端を細くしたフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右", "width": "一番広い丈"},
#   "戻り値": []
# }
def shoulder_frill(f, s, width):
    # 自分の側の肩ひもを取り、胸元の縁より上の、外側の列だけを道にする
    strap = next(o for o in f.coll.objects if "_strap_%d" % (s + 1) in o.name)
    top = F.chest_cover_z(f) + 0.006
    edge = max(strap_columns(strap), key=lambda c: sum(p.x * s for p in c))
    path = [p for p in edge if p.z > top]
    # 外向きを作り、中ほどが一番広い幅でフリルを立てる
    norms = [(p - Vector((0, f.cy, f.z(1.27)))).normalized() for p in path]
    outs = [(Vector((s * 0.8, 0.0, 0.3)) + n * 0.5).normalized() for n in norms]
    size = lambda u: width * (0.15 + 0.85 * math.sin(math.pi * min(max(u, 0.0), 1.0)) ** 0.6)
    P.ruffle(f, "shoulderfrill_%d" % (s + 1), [p + n * 0.002 for p, n in zip(path, norms)], outs, norms, size, 12,
             WHITE_LOOK, "torso", depth=0.16, part="strap", lobe=0.08)


# {
#   "責務": {"straps": "腰帯の前後をつなぐ、肩に白いフリルの付いた肩ひもと蝶結びを作る"},
#   "処理": ["腰帯の上端から肩を越えて背中の腰帯まで帯を渡す", "肩にフリルを立てる", "胸のフリルの上に小さな蝶結びを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def straps(f):
    # 下着も当たりの対象に入れて、肩ひもの道を決める
    bra = [o for o in bpy.data.objects if o.name == "bra" or o.name.startswith("bra_")]
    tree = P.W.surface_tree([o for o in P.objs(f, "body") if "_blouse" in o.name] + bra)
    # 左右の肩ひもとフリル
    for s in (1, -1):
        F.ribbon_strap(f, "strap_%d" % (s + 1), strap_path(f, tree, s), 0.013, ROSE)
        shoulder_frill(f, s, 0.024)
    # 肩ひもの上に蝶結び
    lay = T.layer(f, P.objs(f, "body", "trim", "strap"))
    for s in (1, -1):
        p = lay(Vector((s * 0.074, 0.3, f.z(1.320))), 0.006)
        P.big_bow(f, "strapbow", p, (s * 0.35, 1, 0.25), 0.019, P.cloth(f, "satin", PINK), "torso", part="strap")


# ===== スカート =====
# {
#   "責務": {"flared": "輪を返す関数に、切り替えより下の裾の広がりを足す"},
#   "処理": ["切り替えより下ほど外へ出した輪を返す関数を作る"],
#   "引数": {"bell": "元の輪の関数", "split": "広がり始める割合", "extra": "裾で足す距離 (m)"},
#   "戻り値": {"at": "割合を受けて (輪の点, 外向き) を返す関数"}
# }
def flared(bell, split, extra):
    # {
    #   "責務": {"at": "指定の割合の、広がりを足した輪を返す"},
    #   "処理": ["元の輪を外へ出す"],
    #   "引数": {"t": "腰からの割合"},
    #   "戻り値": ["輪の点", "外向き"]
    # }
    def at(t):
        # split より下だけ、外向きに広げる
        ring, outs = bell(t)
        add = extra * max((t - split) / (1 - split), 0.0) ** 0.8
        return [p + o * add for p, o in zip(ring, outs)], outs

    return at


# {
#   "責務": {"skirt": "ひだを寄せた本体と、下で波打って広がる裾の段を作り、白いフリルを付ける"},
#   "処理": ["本体を張る", "深い波の裾の段を張る", "裾に細かいギャザーの白フリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    # 裾の形を決め、下の方が広がる版 low を作る
    split = 0.64
    bell = P.skirt_bell(f, 1.042, 0.762, 0.232, 0.184, power=0.72)
    low = flared(bell, split, 0.022)
    m = P.cloth(f, "cotton", PINK)
    # 下の段を先に張り、上の段を少し浮かせて重ねる
    rows = P.skirt_tier(f, "skirt_bottom", low, (split - 0.06, 1.0), m, ROSE, wave=(13, 0.020), part="hem")
    P.skirt_tier(f, "skirt_top", bell, (0.0, split), m, ROSE, lift=0.008, wave=(22, 0.0065))
    # 裾に白いフリル
    outs = low(1.0)[1]
    path = [p + o * 0.002 + Vector((0, 0, 0.006)) for p, o in zip(rows[-1], outs)]
    P.ruffle(f, "skirt_frill", path, [o * 0.34 + Vector((0, 0, -1)) for o in outs], outs, 0.040, 40, WHITE_LOOK,
             f.skirt_weights, depth=0.30, closed=True, part="hem", hang=True, lobe=0.09)


# ===== 腰帯 =====
# {
#   "責務": {"belt_rows": "胴のくびれに沿い、下の服の有無で段ができない腰帯の輪を返す"},
#   "処理": ["角度ごとに服と肌の外側の半径を高さ順に測る", "縦の段をならす", "横にもならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z0": "下端 (この体の m)", "z1": "上端 (この体の m)", "n": "横の分割数", "k": "縦の分割数"},
#   "戻り値": {"rows": "下から上への輪"}
# }
def belt_rows(f, z0, z1, n=144, k=13):
    # 身頃とスカートの当たり判定を作り、144 方向 x 13 段で半径を測る
    tree = P.W.surface_tree(P.objs(f, "body", "skirt"))
    zs = [z0 + (z1 - z0) * j / (k - 1) for j in range(k)]
    dirs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / n for i in range(n))]
    cols = []
    for d in dirs:
        radii = []
        for z in zs:
            c = Vector((0, f.cy, z))
            # 身頃の裾とスカートの間は服が無いので、肌から身頃のゆとり分だけ浮かせる
            radii.append(max((f._ray(tree, c, d, 0.6) or 0.0) + 0.0045,
                             (f._ray(f.torso, c, d, 0.3) or 0.0) + 0.014))
        # 方向ごとに急な段をならした半径を使い、横方向もならして輪にする
        cols.append(ease_steps(radii))
    return [P.W.smooth_points([Vector((0, f.cy, z)) + d * c[j] for d, c in zip(dirs, cols)], 2, closed=True)
            for j, z in enumerate(zs)]


# {
#   "責務": {"ease_steps": "値の列の急な段を、元の値を下回らないようにならす"},
#   "処理": ["隣との平均の方が大きい点だけを持ち上げることを繰り返す"],
#   "引数": {"values": "値の列", "times": "繰り返す回数"},
#   "戻り値": {"out": "ならした列"}
# }
def ease_steps(values, times=8):
    out = list(values)
    # 両隣の平均が元の値より大きい所だけ持ち上げる、を times 回繰り返す
    for _ in range(times):
        out = [out[0]] + [max(b, (a + c) / 2) for a, b, c in zip(out, out[1:], out[2:])] + [out[-1]]
    return out


# {
#   "責務": {"corset_belt": "スカートの上端を覆って胸の下まで立ち上がる幅広の腰帯と、2列のハートのボタンを作る"},
#   "処理": ["帯の輪を測る", "帯と上下の縁を通す", "ハートを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def corset_belt(f):
    # 帯を張り、上下に縁、前にハートを 2 列 x 2 個
    rows = belt_rows(f, f.z(1.018), f.z(BELT_TOP))
    f.grid("waistband", rows, P.cloth(f, "cotton", PINK), "torso", 0.0008, part="sash")
    for r in (rows[0], rows[-1]):
        P.trim(f, "waistband_edge", r, 0.0030, ROSE, "torso", True, "sash")
    F.surface_hearts(f, P.objs(f, "sash"), [(s * 0.040, z) for s in (1, -1) for z in (1.122, 1.070)], 0.0125, ROSE)


# ===== 黄色の飾り =====
# {
#   "責務": {"yellow_lacing": "腰帯のすぐ下の前の片側に、黄色い平ひもの編み上げと大きな蝶結びを付ける"},
#   "処理": ["交差する平ひもをスカートの表面に沿わせる", "下で蝶結びにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def yellow_lacing(f):
    obs = P.objs(f, "skirt", "hem")
    lay = T.layer(f, obs)
    # cx は中心の左右位置、half は半分の幅、zs は交差の高さ
    cx, half, zs = 0.074, 0.028, (1.012, 0.975, 0.938)
    # 区間ごとに、斜めの平ひもを 2 本交差させる
    for a, b in zip(zs, zs[1:]):
        for d in (1, -1):
            pts = [lay(Vector((cx + d * half * (1 - 2 * t / 8), 0.3, f.z(a + (b - a) * t / 8))),
                       0.0050 + 0.0008 * d)
                   for t in range(9)]
            f.grid("yellowlace", [[p + Vector((0, 0, k * 0.0045)) for p in pts] for k in (-1, 1)], f.mat(YELLOW),
                   f.skirt_weights, 0.0008, loop=False, part="strap", hang=True)
    # 下の端に大きな蝶結び
    knot = lay(Vector((cx, 0.3, f.z(0.930))), 0.013)
    P.big_bow(f, "yellowbow", knot, (0.3, 1, 0.1), 0.042, P.cloth(f, "satin", YELLOW), f.skirt_weights, tail=0.095,
              tree=P.W.surface_tree(obs), part="strap", hang=True)


# {
#   "責務": {"side_bow": "反対側の脇の後ろ寄りに小さな黄色い蝶結びを付ける"},
#   "処理": ["スカートの表面の位置を測る", "垂れ付きの蝶結びを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def side_bow(f):
    obs = P.objs(f, "skirt", "hem")
    # 脇の後ろ寄りの向き n で、スカートの表面の少し外に蝶結び
    n = Vector((-1.0, -0.15, 0.0)).normalized()
    z = f.z(0.930)
    r = f._ray(P.W.surface_tree(obs), Vector((0, f.cy, z)), n, 0.6) or 0.18
    P.big_bow(f, "sidebow", Vector((0, f.cy, z)) + n * (r + 0.010), n, 0.034, P.cloth(f, "satin", YELLOW),
              f.skirt_weights, tail=0.070, tree=P.W.surface_tree(obs), part="strap", hang=True)


# ===== 髪飾り =====
# {
#   "責務": {"strawberry": "葉の付いた小さないちごの髪飾りを作る"},
#   "処理": ["下すぼまりの実を作る", "つぶを置く", "葉を広げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心", "n": "髪の外向き", "r": "半径"},
#   "戻り値": []
# }
def strawberry(f, c, n, r):
    head = lambda p: T.HEADW
    rows = []
    # 11 段の輪で、下がすぼまったいちごの形を作る
    for j in range(11):
        t = j / 10
        wide = r * math.sin(math.pi * min(0.04 + t * 0.92, 1.0)) ** 0.7 * (0.55 + 0.45 * min(t * 1.6, 1.0))
        rows.append([c + Vector((math.cos(a) * wide, math.sin(a) * wide, r * (2.1 * t - 1.0)))
                     for a in (2 * math.pi * i / 20 for i in range(20))])
    f.grid("berry", rows, f.mat((244, 118, 152), gloss=0.7), head, 0.0007, part="hat")
    # 表面に種を散らす。n の向きで d.dot(n) が 0.15 を超える物だけ置く
    for i in range(12):
        a = i * 2.4
        d = Vector((math.cos(a), math.sin(a), 0.25 - 0.5 * (i % 3) / 2)).normalized()
        if d.dot(n) > 0.15:
            f.button("seed", c + Vector((d.x * r * 0.93, d.y * r * 0.93, d.z * r * 0.6)), d, r * 0.09,
                     f.mat((255, 226, 176)), head, part="hat")
    # 上に 5 枚の葉
    top = c + Vector((0, 0, r * 1.05))
    for i in range(5):
        a = 2 * math.pi * i / 5
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0)) * r * 0.26
        f.grid("leaf", [[top - side * 0.4, top + side * 0.4], [top + d * r * 0.6 - side, top + d * r * 0.6 + side],
                        [top + d * r * 1.05 - Vector((0, 0, r * 0.2))] * 2], f.mat((122, 176, 96)), head, 0.0005,
               loop=False, part="hat")


# {
#   "責務": {"hair_pins": "ハートに矢の髪留め、青い星、いちごの髪飾りを付ける"},
#   "処理": ["左右の結び髪にいちごを付ける", "前髪にハートと矢を付ける", "反対側に星を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def hair_pins(f):
    head = lambda p: T.HEADW
    # 左右にいちご
    for s in (1, -1):
        p, n = F.hair_spot(f, (s * 0.92, 0.05, 0.38), 0.010)
        strawberry(f, p, n, 0.026)
    # ハートの髪留めと、それを斜めに通る矢
    p, n = F.hair_spot(f, (-0.34, 0.82, 0.46), 0.005)
    F.heart(f, "pinheart", p, n, 0.021, (246, 134, 170), head, part="hat")
    right, up, front = P.bow_axes(n)
    shaft = [p + right * (0.030 * k) - up * (0.022 * k) + front * 0.012 for k in (-1.0, -0.3, 0.4, 1.1)]
    f.tube("pinarrow", shaft, 0.0016, f.mat((250, 250, 255), gloss=0.8), head, part="hat")
    # 大小の半径を交互に置いて、青い星を作る
    q, m = F.hair_spot(f, (0.62, 0.66, 0.42), 0.006)
    r2, u2, f2 = P.bow_axes(m)
    ring = [q + (r2 * math.sin(a) + u2 * math.cos(a)) * (0.017 if i % 2 == 0 else 0.008)
            for i, a in enumerate(2 * math.pi * k / 12 for k in range(12))]
    f.grid("pinstar", [ring, [q + f2 * 0.006] * 12], f.mat((150, 196, 250), gloss=0.8), head, 0.0006, part="hat")


# ===== 脚 =====
# {
#   "責務": {"legwear": "白いニーソと桃色のストラップ靴を作る"},
#   "処理": ["靴下", "はき口のリボン", "靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    # 靴下は継ぎ目の裂け目を閉じてから、靴を履かせる
    T.socks(f, WHITE, top_z=0.69, band=(232, 226, 240))
    P.weld_socks(f)
    T.shoes(f, color=ROSE, sole_color=(176, 82, 118), style="strap", accent=PINK, gloss=0.6)
    # はき口の輪の一番前の点に蝶結び
    for s, side in ((1, "R"), (-1, "L")):
        ring, c = P.leg_ring(f, s, f.z(0.682), 0.004)
        p = max(ring, key=lambda q: q.y)
        P.big_bow(f, "sockbow", p + Vector((0, 0.003, 0)), (0, 1, 0), 0.015, P.cloth(f, "satin", PINK), side,
                  tail=0.0, part="socks_" + side)


# ===== 組み立て =====
# {
#   "責務": {"build": "いちごのハイウエストスカートの服を組み立てる"},
#   "処理": ["身頃と袖", "スカートと腰帯", "肩ひも", "胸元の飾り", "編み上げ", "脚まわり", "髪飾りと耳", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃、袖、スカート、腰帯
    bodice(f)
    sleeves(f)
    cuffs(f)
    skirt(f)
    corset_belt(f)
    # 肩ひもと胸まわり
    straps(f)
    placket(f)
    F.neck_bow(f, "chestbow", 0.0, 1.287, 0.038, ROSE, tail=0.078)
    choker(f)
    # 黄色の飾り、脚、頭。最後に陰を焼き込む
    yellow_lacing(f)
    side_bow(f)
    legwear(f)
    hair_pins(f)
    F.cat_ears(f, (240, 206, 164), PINK)
    P.finish(f)
