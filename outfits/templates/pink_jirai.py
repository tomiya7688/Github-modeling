# ===== このファイルの地図 =====
# 作る物: 薄桃ブラウス、黒のハイウエストスカート (腰帯、編み上げ、裾フリル)、サスペンダー、靴下、靴
# 呼ばれる順:
#   build → build_clothes
#     blouse → blouse_body → sleeve (→ wrinkle_sleeve, cuff) → pintucks → placket_frills → buttons
#            → chest_ribbon (→ chest_tails, brooch)
#     suspenders (→ strap_points, strap_frill → V_frill_taper)
#     skirt → waist_corset → pleated_rows → pleated_skirt → skirt_hem (→ ruffle) → lacing
#     socks → shoes
# 関数の役割:
#   adopt / vbow / ellipsoid / wrinkle … 共通の道具
#   body_section / ring_point / belt_point … 胴の形を測る道具
# V は build で f.V を入れる補助モジュール (リボンや輪郭線を作る)

# 衣装の型: 薄桃ブラウスと黒サスペンダースカート。outfits.py が読み込んで build(f) を呼ぶ。
"""薄桃ブラウスと黒サスペンダースカート。"""
import math
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import outfit_templates as T

# ===== 色と共通の値 =====
V = None                                          # build で f.V (vr_maid) を入れる
NAME = "薄桃ブラウスと黒サスペンダースカート"
ORDER = 4                                        # 一覧に並べる順
BLOUSE = (242, 206, 226)
BLACK = (68, 58, 80)
CORSET = (58, 49, 70)
LACE = (24, 19, 31)
FRILL_BK = (84, 72, 98)
DEEP = (0.34, 0.27, 0.48)                     # 黒い布のしわが見える濃い影


# ================================================================ 服
# {
#   "責務": {"adopt": "作った物を衣装に入れて骨に追従させる"},
#   "処理": ["新しい物を登録してウェイトを付け変形を先頭にする"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "before": "作る前のオブジェクト集合", "part": "部品名", "weights": "ウェイトの付け方", "hang": "垂れる部品か"},
#   "戻り値": []
# }
def adopt(f, before, part, weights="torso", hang=False):
    """V の部品関数で作った物を衣装に入れて、骨に追従させる。"""
    # before の後で増えたオブジェクトだけを衣装に入れる。アーマチュアはモディファイアの先頭へ
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = part
        f.bind(o, weights, hang=hang)
        o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"vbow": "衣装の部品の蝶結びを作る"},
#   "処理": ["作って衣装に取り込む"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "name": "名前", "c": "中心", "n": "正面の向き", "w": "大きさ", "rgb": "色", "part": "部品名", "tail": "垂れの長さ", "roll": "傾き", "weights": "ウェイトの付け方", "hang": "垂れる部品か"},
#   "戻り値": []
# }
def vbow(f, name, c, n, w, rgb, part="other", tail=1.0, roll=0.0, weights="torso", hang=False):
    # V.bow は衣装の外に作るので、作る前の一覧を控えて後で取り込む
    before = set(bpy.data.objects)
    V.bow(name, c, n.normalized(), w, f.mat(rgb, gloss=0.15), tail=tail, roll=roll)
    adopt(f, before, part, weights, hang)


# {
#   "責務": {"ellipsoid": "衣装の部品の楕円体を作る"},
#   "処理": ["輪を重ねて格子にする"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "name": "名前", "c": "中心", "rx": "左右の半径", "ry": "前後の半径", "rz": "上下の半径", "m": "材質", "part": "部品名"},
#   "戻り値": {"object": "部品"}
# }
def ellipsoid(f, name, c, rx, ry, rz, m, part="other"):
    # 緯度 e ごとの輪を積む。端がつぶれて穴にならないよう、k は 0.03 を下限にする
    nu, nv = 24, 9
    rows = []
    for j in range(nv):
        e = -math.pi / 2 + math.pi * j / (nv - 1)
        k = max(math.cos(e), 0.03)
        rows.append([c + Vector((rx * k * math.cos(a), ry * math.sin(e), rz * k * math.sin(a)))
                     for a in (2 * math.pi * i / nu for i in range(nu))])
    return f.grid(name, rows, m, "torso", 0.0005, part=part)


# {
#   "責務": {"wrinkle": "頂点を動かして布のしわを付ける"},
#   "処理": ["fn の移動量を足して更新する"],
#   "引数": {"ob": "布", "fn": "移動量を返す関数"},
#   "戻り値": []
# }
def wrinkle(ob, fn):
    """布のしわ: 頂点を fn(座標) だけ動かす。"""
    for v in ob.data.vertices:
        v.co += fn(v.co)
    ob.data.update()


# ===== ブラウスの身頃 =====
# {
#   "責務": {"blouse_body": "ブラウスの身頃と襟を作る"},
#   "処理": ["土台の上着を作り胴にしわを付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": {"top": "身頃"}
# }
def blouse_body(f):
    top = T.top(f, BLOUSE, hem_z=1.03, sleeve=0.95, ease=0.008, collar="peter", neck=0.040, frill=True,
                frill_color=(250, 224, 238), drape=0.75, sleeve_loose=0.020, placket=False)
    cy = f.cy

    # {
    #   "責務": {"torso_fold": "胴のしわの移動量を返す"},
    #   "処理": ["腰の高さ付近で波を作る"],
    #   "引数": {"p": "頂点座標"},
    #   "戻り値": {"offset": "移動量"}
    # }
    def torso_fold(p):                      # 腰帯へたくし込むしわ
        # 胴の軸からの向き d と角度 th。軸の真上の点は動かさない
        d = Vector((p.x, p.y - cy, 0))
        if d.length < 1e-4:
            return Vector()
        th = math.atan2(d.x, d.y)
        # k は高さ 1.175 の近くで強くなる係数。角度と高さの波でしわを作り、外へ出す
        k = math.exp(-((p.z - f.z(1.175)) / 0.035) ** 2)
        return d.normalized() * (0.0042 * k * max(0.0, math.sin(th * 17 + 2.2 * math.sin(th * 5) + p.z * 60)))

    wrinkle(top, torso_fold)
    return top


# ===== 袖とカフス =====
# {
#   "責務": {"wrinkle_sleeve": "片袖のしわとふくらみを付ける"},
#   "処理": ["肘と袖口手前に波を作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "sl": "袖", "s": "左右の符号", "x_end": "袖先の位置"},
#   "戻り値": []
# }
def wrinkle_sleeve(f, sl, s, x_end):
    # 袖の中心線の通る点
    axis = Vector((0, f.arm_y + 0.012, f.z(1.368)))

    # {
    #   "責務": {"fold": "袖のしわの移動量を返す"},
    #   "処理": ["波とふくらみを計算する"],
    #   "引数": {"p": "頂点座標", "s": "左右の符号", "x_end": "袖先の位置", "axis": "腕の軸の点"},
    #   "戻り値": {"offset": "移動量"}
    # }
    def fold(p, s=s, x_end=x_end, axis=axis):
        d = Vector((0, p.y - axis.y, p.z - axis.z))
        x = p.x * s
        a = math.atan2(d.y, d.z)
        # ひじの辺りと袖口の手前の 2 か所でしわを強くする
        k = (math.exp(-((x - f.x(0.33)) / 0.040) ** 2) + 1.3 * math.exp(-((x - x_end + 0.050) / 0.040) ** 2))
        puff = 0.011 * math.exp(-((x - x_end + 0.050) / 0.040) ** 2)        # 袖口の手前をふくらませる
        return d.normalized() * (puff + 0.0055 * k * max(0.0, math.sin(x * 190 + a * 2 + math.sin(a * 3))))

    wrinkle(sl, fold)


# {
#   "責務": {"cuff": "片側のカフスを作る"},
#   "処理": ["帯とフリルとひもと蝶結びを付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "sl": "袖", "s": "左右の符号", "side": "R か L", "x_end": "袖先の位置"},
#   "戻り値": []
# }
def cuff(f, sl, s, side, x_end):
    # 袖口: 黒いひもと蝶結び、その先の広いフリル
    # 袖の先の頂点を集め、中心 c、外向き radial、平均の半径 R を求める
    ring = [v.co.copy() for v in sl.data.vertices if abs(v.co.x * s - x_end) < 0.006]
    c = sum(ring, Vector()) / len(ring)
    ring.sort(key=lambda p: math.atan2(p.y - c.y, p.z - c.z))
    radial = [Vector((0, p.y - c.y, p.z - c.z)).normalized() for p in ring]
    R = sum((p - c).length for p in ring) / len(ring)
    # 袖口の帯
    f.grid("cuffband_" + side, [[Vector((s * x, c.y, c.z)) + d * (R * 0.90) for d in radial]
                                for x in (x_end - 0.034, x_end + 0.002)], f.mat(BLOUSE), "arm", 0.0007,
           part="cuff_" + side)
    # 帯の先に広いフリル
    f.frill("cuffruffle_" + side, [Vector((s * x_end, c.y, c.z)) + d * (R * 0.90) for d in radial],
            [d * 0.55 + Vector((s, 0, 0)) for d in radial], radial, 0.040, f.mat(BLOUSE), "arm", pleats=14,
            part="cuff_" + side)
    # 黒いひもを 2 本と、斜め上に蝶結び
    for x in (x_end - 0.030, x_end - 0.006):
        f.tube("cufflace_" + side, [Vector((s * x, c.y, c.z)) + d * (R * 0.90 + 0.003) for d in radial], 0.0022,
               f.mat(LACE), "arm", closed=True, part="other")
    n = Vector((0, 0.55, 0.85)).normalized()
    vbow(f, "cuffbow_" + side, Vector((s * (x_end - 0.018), c.y, c.z)) + n * (R + 0.006), n, 0.046, LACE,
         tail=2.1, roll=-s * math.pi / 2, weights="arm")


# {
#   "責務": {"sleeve": "片袖を仕上げる"},
#   "処理": ["しわを付けてカフスを作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "s": "左右の符号", "side": "R か L"},
#   "戻り値": []
# }
def sleeve(f, s, side):
    # 袖のオブジェクトと、その先端の位置を調べる
    sl = next(o for o in f.coll.objects if o.get("part") == "sleeve_" + side)
    x_end = max(v.co.x * s for v in sl.data.vertices)
    wrinkle_sleeve(f, sl, s, x_end)
    cuff(f, sl, s, side, x_end)


# ===== 前立てまわり =====
# {
#   "責務": {"pintucks": "前立てと左右のピンタックを作る"},
#   "処理": ["身頃の表面に沿う細い管を並べる"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体"},
#   "戻り値": []
# }
def pintucks(f, top):
    # 前立てと左右のピンタック
    zt = f.z(1.335)
    # (左右位置, 太さ, 色) ごとに、首の下から腹まで細い管を通す
    for x, r, rgb in ((-0.010, 0.0016, BLOUSE), (0.010, 0.0016, BLOUSE), (-0.038, 0.0014, BLOUSE),
                      (0.038, 0.0014, BLOUSE), (-0.049, 0.0014, BLOUSE), (0.049, 0.0014, BLOUSE)):
        path = [f.surface(top, x, zt - (zt - f.z(1.16)) * k / 14, gap=0.0014) for k in range(15)]
        f.tube("pintuck", [p for p in path if p], r, f.mat(rgb), "torso", part="body", line=0.0005)


# {
#   "責務": {"placket_frills": "前立て脇のフリルを作る"},
#   "処理": ["左右にひだを付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体"},
#   "戻り値": []
# }
def placket_frills(f, top):
    zt = f.z(1.335)
    for s in (1, -1):
        # 中央の左右に、服の表面に沿う道を取ってフリルを付ける
        path = [f.surface(top, s * 0.019, zt - (zt - f.z(1.165)) * k / 12, gap=0.003) for k in range(13)]
        path = [p for p in path if p]
        f.frill("placketfrill", path, [Vector((s, 0.25, 0))] * len(path), [Vector((0, 1, 0))] * len(path), 0.017,
                f.mat((250, 226, 240)), "torso", closed=False, pleats=13, part="trim")


# {
#   "責務": {"buttons": "前ボタンを作る"},
#   "処理": ["身頃の中央に4つ置く"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体"},
#   "戻り値": []
# }
def buttons(f, top):
    # 胸の中央に 30mm 間隔で 4 個
    for k in range(4):
        p = f.surface(top, 0.0, f.z(1.275) - 0.030 * k, gap=0.005)
        if p:
            ellipsoid(f, "button", p, 0.0058, 0.004, 0.0058, f.mat(LACE, gloss=0.9))


# ===== 胸元のリボンとブローチ =====
# {
#   "責務": {"chest_tails": "胸元リボンの垂れを作る"},
#   "処理": ["服の面に沿う帯を左右に作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体", "p": "リボンの位置"},
#   "戻り値": []
# }
def chest_tails(f, top, p):
    # 胸元リボンの垂れは服の面に沿わせて下げる
    # 9 段。下ほど外へ開き、幅も広がる
    for s in (1, -1):
        rows = []
        for k in range(9):
            t = k / 8
            x = s * (0.007 + 0.024 * t)
            z = p.z - 0.008 - 0.100 * t
            w = 0.008 + 0.006 * t
            # 3 点ずつ服の表面に取る。最後の段は中央を上げて、先を V に切った形にする
            row = []
            for j in (-1, 0, 1):
                xx = x + j * w
                zz = z + (0.010 if k == 8 and j == 0 else 0)
                h = f.surface(top, xx, zz, gap=0.011 - 0.004 * t + (0.0015 if j == 0 else 0))
                row.append(h if h else Vector((xx, p.y, zz)))
            rows.append(row)
        f.grid("chesttail", rows, f.mat(LACE, gloss=0.15), "torso", 0.0008, loop=False, part="other")


# {
#   "責務": {"brooch": "胸元のブローチを作る"},
#   "処理": ["枠と石と周りの粒を置く"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "q": "中心"},
#   "戻り値": []
# }
def brooch(f, q):
    # 縁の楕円と桃色の石
    ellipsoid(f, "brooch_rim", q, 0.0125, 0.0055, 0.0160, f.mat((236, 232, 244), gloss=0.9))
    ellipsoid(f, "brooch_gem", q + Vector((0, 0.0045, 0)), 0.0090, 0.0055, 0.0122,
              f.mat((226, 62, 170), gloss=1.0))
    # 周りに 14 個の小さな玉
    for i in range(14):
        a = 2 * math.pi * i / 14
        ellipsoid(f, "brooch_bead", q + Vector((0.0128 * math.cos(a), 0.003, 0.0163 * math.sin(a))),
                  0.0024, 0.0024, 0.0024, f.mat((252, 250, 255), gloss=1.0))


# {
#   "責務": {"chest_ribbon": "胸元の黒リボンとブローチを作る"},
#   "処理": ["蝶結び・垂れ・ブローチを作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体"},
#   "戻り値": []
# }
def chest_ribbon(f, top):
    # 胸元の黒リボンと桃色のブローチ
    # 蝶結びを置き、そこから垂れとブローチを付ける
    p = f.surface(top, 0.0, f.z(1.342), gap=0.020)
    vbow(f, "chestbow", p, Vector((0, 1, 0.15)), 0.092, LACE, tail=0)
    chest_tails(f, top, p)
    brooch(f, p + Vector((0, 0.018, 0.001)))


# ===== ブラウス全体 =====
# {
#   "責務": {"blouse": "薄桃のブラウスと飾りを順に作る"},
#   "処理": ["身頃と左右の袖を作る", "前立てとボタンと胸元の飾りを作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": {"top": "身頃"}
# }
def blouse(f):
    top = blouse_body(f)
    for s, side in ((1, "R"), (-1, "L")):
        sleeve(f, s, side)
    pintucks(f, top)
    placket_frills(f, top)
    buttons(f, top)
    chest_ribbon(f, top)
    return top


# ===== 裾のフリル =====
# {
#   "責務": {"ruffle": "裾の波打つフリルを作る"},
#   "処理": ["経路を取り直す", "下ほど深い波の格子を作る", "谷を濃くして輪郭線を足す"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "name": "名前", "path": "付け根の経路", "out": "外向き", "width": "幅", "amp": "波の深さ", "waves": "波の数", "m": "材質", "weights": "ウェイトの付け方"},
#   "戻り値": []
# }
def ruffle(f, name, path, out, width, amp, waves, m, weights):
    """裾の大きく波打つフリル (下へ行くほど波が深い)。"""
    n, nv = waves * 10, 6
    # 道と外向きを、波の数の 10 倍の点に取り直す
    P, O = V.resample(path, n, True), V.resample(out, n, True)
    rows = []
    # 6 段。下の段ほど外へ広げ、波 a を大きくし、下げる
    for j in range(nv):
        t = j / (nv - 1)
        row = []
        for i in range(n):
            ph = 2 * math.pi * i / 10
            o = O[i].normalized()
            a = amp * t ** 0.8 * (math.sin(ph) + 0.3 * math.sin(ph * 0.37 + 1.0))
            row.append(P[i] + o * (width * 0.45 * t + a) +
                       Vector((0, 0, -width * t * (1 + 0.10 * math.sin(ph * 0.5 + i * 0.07)))))
        rows.append(row)
    # 面を張り、波の谷の面だけ濃い材質にする
    ob = f.grid(name, rows, m, weights, 0, part="hem", hang=True)
    ob.data.materials.append(f.mat((52, 43, 64), shadow=DEEP))           # 波の谷は一段濃く塗る
    for p in ob.data.polygons:
        i = min(p.vertices) % n
        p.material_index = 1 if p.center.z < path[0].z and math.sin(2 * math.pi * (i + 0.5) / 10) < -0.35 else 0
    V.add_outline(ob, 0.0007)


# ===== 胴の形を測る道具 =====
# {
#   "責務": {"body_section": "高さ z の胴の方位ごとの半径を返す"},
#   "処理": ["胴 (腰より下は脚も) の断面に余白を足す"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "z": "高さ", "e": "余白", "n": "方位の分割数"},
#   "戻り値": {"radii": "半径の一覧"}
# }
def body_section(f, z, e, n):
    """高さ z の胴 (腰より下は脚も含む) の方位ごとの半径に e を足す。"""
    # 腰より上は胴だけ、下は両脚も含めて断面を取る
    objs = [f.torso] if z > f.z(1.0) else [f.torso, f.legs[1], f.legs[-1]]
    return [r + e for r in f.section(objs, z, f.cy, n=n, default=0.05)]


# {
#   "責務": {"ring_point": "方位番号と半径から点を返す"},
#   "処理": ["胴の中心の周りの座標にする"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "z": "高さ", "i": "方位番号", "n": "分割数", "r": "半径"},
#   "戻り値": {"point": "座標"}
# }
def ring_point(f, z, i, n, r):
    return f.around(z, f.cy, 2 * math.pi * i / n, r)


# ===== 腰帯 =====
# {
#   "責務": {"waist_corset": "ハイウエストの腰帯を作る"},
#   "処理": ["断面の輪を重ねる", "上下の縁を付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "hi": "上端", "mid": "下端", "N": "方位の分割数"},
#   "戻り値": {"corset": "腰帯"}
# }
def waist_corset(f, hi, mid, N):
    # 11 段の輪を、胴の少し外に作る
    zs = [hi + (mid - hi) * j / 10 for j in range(11)]
    belt = []
    for j, z in enumerate(zs):
        r = body_section(f, z, 0.0135, N)
        belt.append([ring_point(f, z, i, N, r[i]) for i in range(N)])
    # 面を張り、上下の端にひも状の縁
    corset = f.grid("corset", belt, f.mat(CORSET, shadow=DEEP), "torso", 0.0009, part="sash")
    for row in (belt[0], belt[-1]):
        f.tube("corset_edge", row, 0.0030, f.mat(FRILL_BK), "torso", closed=True, part="sash")
    return corset


# ===== スカート本体 =====
# {
#   "責務": {"pleated_rows": "ひだのあるスカートの点の段を作る"},
#   "処理": ["断面を上からの最大半径にする", "下へ広げてひだを足す"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top_z": "上端", "bottom": "裾の高さ", "N": "方位の分割数"},
#   "戻り値": {"rows": "段ごとの点"}
# }
def pleated_rows(f, top_z, bottom, N):
    """ひだのあるスカートの点の段を上から作る。"""
    k = 36
    R, rows = None, []
    for j in range(k):
        t = j / (k - 1)
        z = top_z + (bottom - top_z) * t
        r = body_section(f, z, 0.013, N)
        # R: 上からの最大半径。下の段が内側へ戻らないようにする
        R = [max(a, b) for a, b in zip(r, R)] if R else r
        if not j:
            r0 = R
        # avg は半径の平均。下へ行くほど、くぼんだ向きを平均へ寄せ、全体を広げる
        avg = sum(R) / N
        row = []
        for i in range(N):
            th = 2 * math.pi * i / N
            base = R[i] + (max(avg, R[i]) - R[i]) * T.smooth01(t * 2.2) * 0.5 + 0.118 * t ** 1.15
            # ひだの波 w。指数 0.7 で山を平たくし、細かいしわを足す
            w = math.sin(th * 14 + 0.9 * math.sin(th * 3 + 1.0))
            w = math.copysign(abs(w) ** 0.7, w) + 0.25 * math.sin(th * 31 + 4 * t)     # 大きいひだ + 細かいしわ
            # 高さも少し波打たせる。腰の半径 r0 より内側へは入れない
            row.append(ring_point(f, z + 0.008 * t * t * math.sin(th * 7 + 1.3), i, N,
                                  max(base + (0.003 + 0.027 * t) * w * T.smooth01(t * 4), r0[i])))
        rows.append(row)
    return rows


# {
#   "責務": {"pleated_skirt": "スカート本体を作る"},
#   "処理": ["点の段を格子にする"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "rows": "段ごとの点"},
#   "戻り値": []
# }
def pleated_skirt(f, rows):
    # 裾まで張る。スカート用の重みを付ける
    f.grid("skirt", rows, f.mat(BLACK, shadow=DEEP), lambda p: f.skirt_weights(p), part="skirt", hang=True)


# ===== 裾の仕上げ =====
# {
#   "責務": {"skirt_hem": "裾のフリルと縫い目を作る"},
#   "処理": ["裾の外向きを求めて付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "edge": "裾の点"},
#   "戻り値": []
# }
def skirt_hem(f, edge):
    # 裾のフリルと縫い目
    # 外向きを求めて、裾フリルと縫い目の管を付ける
    cy = f.cy
    wt = lambda p: f.skirt_weights(p)
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in edge]
    ruffle(f, "hemfrill", [p + o * 0.001 for p, o in zip(edge, out)], out, 0.066, 0.015, 30,
           f.mat(FRILL_BK, shadow=DEEP), wt)
    f.tube("hemseam", [p + o * 0.002 for p, o in zip(edge, out)], 0.0022, f.mat(LACE), wt, closed=True,
           part="hemline", hang=True)


# ===== 編み上げ =====
# {
#   "責務": {"belt_point": "腰帯の表面の点を返す"},
#   "処理": ["中心から光線を当てて少し外にする"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "tree": "腰帯の判定", "th": "方位角", "z": "高さ", "gap": "浮き"},
#   "戻り値": {"point": "座標"}
# }
def belt_point(f, tree, th, z, gap=0.003):
    # 胴の軸から角度 th の向きへ光線を当て、表面から gap だけ外の点を返す。当たらない時は半径 0.1
    cy = f.cy
    d = Vector((math.sin(th), math.cos(th), 0))
    h = f._ray(tree, Vector((0, cy, z)), d)
    return Vector((0, cy, z)) + d * ((h or 0.1) + gap)


# {
#   "責務": {"lacing": "正面と脇の編み上げを作る"},
#   "処理": ["ひも・はと目・蝶結びを作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "corset": "腰帯"},
#   "戻り値": []
# }
def lacing(f, corset):
    # 編み上げ: 正面と左右の脇
    from mathutils.bvhtree import BVHTree
    # ひもとはと目の材質、腰帯の当たり判定
    lace, eye = f.mat(LACE, gloss=0.5), f.mat((196, 184, 214), gloss=1.0)
    tree = BVHTree.FromPolygons([v.co for v in corset.data.vertices], [list(p.vertices)
        for p in corset.data.polygons])
    # はと目を置く 4 つの高さ
    levels = [f.z(z) for z in (1.155, 1.133, 1.111, 1.089)]
    # (中心の角度, 半分の幅, リボンの大きさ): 正面、右脇、左脇
    for th0, half, size in ((0.0, 0.25, 0.038), (1.35, 0.17, 0.024), (-1.35, 0.17, 0.024)):
        # 高さの区間ごとに、斜めのひもを 2 本交差させる
        for a, b in zip(levels, levels[1:]):
            for s in (1, -1):
                f.tube("lacing", [belt_point(f, tree, th0 + s * half * (1 - 2 * t / 6), a + (b - a) * t / 6,
                                             0.0035 + 0.0008 * s) for t in range(7)], 0.0024, lace, "torso",
                       part="other")
        # はと目を置き、一番下に蝶結びを付ける
        for z in levels:
            for s in (1, -1):
                ellipsoid(f, "eyelet", belt_point(f, tree, th0 + s * half, z, 0.002), 0.0040, 0.0034, 0.0040, eye)
        p = belt_point(f, tree, th0, levels[-1], 0.010)
        vbow(f, "lacebow", p, Vector((math.sin(th0), math.cos(th0), 0.05)), size, LACE, tail=2.6)


# ===== スカート全体 =====
# {
#   "責務": {"skirt": "腰帯・スカート・裾・編み上げを順に作る"},
#   "処理": ["腰帯を作る", "スカートを作る", "裾と編み上げを付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": []
# }
def skirt(f):
    """ハイウエストの腰帯 + ひだのあるフレアスカート (ひざ上) + 裾フリル。"""
    # N は一周の点の数。hi と mid は腰帯の上端と下端
    N = 144
    hi, mid = f.z(1.165), f.z(1.070)
    corset = waist_corset(f, hi, mid, N)
    rows = pleated_rows(f, mid + 0.004, f.z(0.728), N)
    pleated_skirt(f, rows)
    skirt_hem(f, rows[-1])
    lacing(f, corset)


# ===== サスペンダー =====
# {
#   "責務": {"strap_points": "肩ひもの通り道を求める"},
#   "処理": ["正面・肩の上・背中から光線を当てる"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "tree": "ブラウスの判定", "s": "左右の符号"},
#   "戻り値": {"pts": "点の一覧"}
# }
def strap_points(f, tree, s):
    # {
    #   "責務": {"hit": "表面の少し手前の点を返す"},
    #   "処理": ["光線を当てて浮かせる"],
    #   "引数": {"o": "始点", "d": "向き"},
    #   "戻り値": {"point": "座標。外れは None"}
    # }
    def hit(o, d):
        h = tree.ray_cast(o, d)
        return None if h[0] is None else h[0] - d * 0.006

    # xz は、下から上へ少し外へ広がる線の (x, 高さ)
    xz = lambda t: (s * (0.066 + 0.018 * t), f.z(1.158) + (f.z(1.372) - f.z(1.158)) * t)
    # 前は正面から、肩の上は真上から、背中は後ろから光線を当てて点を取る
    front = [hit(Vector((xz(k / 12)[0], 0.7, xz(k / 12)[1])), Vector((0, -1, 0))) for k in range(13)]
    over = [hit(Vector((s * 0.086, y, f.z(1.44))), Vector((0, 0, -1))) for y in (0.012, -0.008, -0.028)]
    back = [hit(Vector((xz(k / 12)[0], -0.7, xz(k / 12)[1])), Vector((0, 1, 0))) for k in range(12, -1, -1)]
    return [p for p in front + over + back if p]


# {
#   "責務": {"strap_frill": "肩ひもの外側のフリルを作る"},
#   "処理": ["肩で広い幅にして付ける"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "pts": "通り道", "side": "外向き"},
#   "戻り値": []
# }
def strap_frill(f, pts, side):
    # 外側の黒フリル (胸の上から背中の上まで)
    # 高さ 1.20 より上の点だけにフリルを付ける
    edge = [p for p in pts if p.z > f.z(1.20)]
    outs, nrm = [], []
    # 点ごとの幅の係数 k と、外向きを作る
    for i, p in enumerate(edge):
        t = i / (len(edge) - 1)
        k = 0.45 + 0.75 * math.sin(math.pi * t) ** 0.7                 # 肩でいちばん広い
        n = Vector((0, p.y - f.cy, max(0.0, p.z - f.z(1.30)) * 2)).normalized()
        outs.append((side + n * 0.45) * k)
        nrm.append(n)
    V_frill_taper(f, "strapfrill", [p + side * 0.010 for p in edge], outs, nrm, 0.030, 17)


# {
#   "責務": {"suspenders": "左右のサスペンダーを作る"},
#   "処理": ["帯とフリルを作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "top": "ブラウス本体"},
#   "戻り値": []
# }
def suspenders(f, top):
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co for v in top.data.vertices], [list(p.vertices) for p in top.data.polygons])
    # 左右それぞれに、幅 3 点の帯を張ってフリルを付ける
    for s in (1, -1):
        pts = strap_points(f, tree, s)
        side = Vector((s, 0, 0))
        f.grid("strap", [[p + side * dx for dx in (-0.012, 0.0, 0.012)] for p in pts], f.mat(BLACK, shadow=DEEP),
               "torso", 0.0008, loop=False, part="strap")
        strap_frill(f, pts, side)


# {
#   "責務": {"V_frill_taper": "幅の変わるフリルを衣装に入れる"},
#   "処理": ["作って飾りとして取り込む"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx", "name": "名前", "path": "経路", "outs": "広がる向き", "normals": "前後する向き", "width": "幅", "pleats": "ひだの数"},
#   "戻り値": []
# }
def V_frill_taper(f, name, path, outs, normals, width, pleats):
    # V.frill_taper も衣装の外に作るので、後で取り込む
    before = set(bpy.data.objects)
    V.frill_taper(name, path, outs, normals, width, pleats, 0.0060, f.mat(FRILL_BK, shadow=DEEP))
    adopt(f, before, "trim")


# ===== 足元と組み立て =====
# {
#   "責務": {"socks": "長い靴下を作る"},
#   "処理": ["土台の靴下を指定の色と丈で呼ぶ"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": []
# }
def socks(f):
    T.socks(f, (44, 37, 52), top_z=0.695, band=(84, 72, 98), ease=0.0026)


# {
#   "責務": {"shoes": "靴を作る"},
#   "処理": ["土台の靴をストラップ形で呼ぶ"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": []
# }
def shoes(f):
    T.shoes(f, color=(40, 33, 48), sole_color=(28, 23, 34), style="strap", accent=(70, 58, 84), gloss=0.8)


# {
#   "責務": {"build_clothes": "服一式を組み立てる"},
#   "処理": ["ブラウス・肩ひも・スカート・靴下・靴の順に作る"],
#   "引数": {"f": "衣装を組み立てる outfits の Ctx"},
#   "戻り値": []
# }
def build_clothes(f):
    top = blouse(f)
    suspenders(f, top)
    skirt(f)
    socks(f)
    shoes(f)


# {
#   "責務": { "build": "薄桃ブラウスと黒サスペンダースカート一式を組み立てる" },
#   "処理": ["部品作りで使う補助モジュールを受け取る", "部位ごとの関数を順に呼ぶ"],
#   "引数": { "f": "衣装作成の文脈 (outfits.Ctx)" },
#   "戻り値": {}
# }
def build(f):
    global V
    V = f.V                                             # 材質や部品を作る補助モジュール
    build_clothes(f)
