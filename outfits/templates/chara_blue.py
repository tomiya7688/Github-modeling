# 衣装の型: 黒ワンピースとエプロン。outfits.py が読み込んで build(f) を呼ぶ。
"""黒ワンピースとフリルのエプロン。"""
#
# 【このファイルの地図】黒ワンピースとエプロン (outfits.py が build を呼ぶ)
#   build → build_dress が全体の順番。build_dress が呼ぶ順は次のとおり。
#     1. mats, T.dress   … 材質と土台のワンピース
#     2. wrinkle         … しわ (wrinkle_body_skirt、wrinkle_sleeve)
#     3. puffs           … パフ袖 (puff_sleeve) とカフス (cuff)
#     4. stand_collar    … 詰め襟 (stand_collar_column)
#     5. apron           … エプロン一式 (中で apron_skirt、bib、shoulder_strap、sash、back_bow、chest_front、back_placket、tail_pompon)
#     6. collar          … 白い丸襟 (round_collar_rows、collar_ray)
#     7. hem_trim        … 裾のフリルと線
#     8. legwear         … しま靴下 (stripe_socks) と靴
#   部品は、材質 → 表面を探る道具 (Surf) → しわ → 袖 → 襟 → 前掛け → 裾と足もと の順に並ぶ。
import math
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import outfit_templates as T

V = None                                          # build で f.V (vr_maid) を入れる
NAME = "黒ワンピースとエプロン"
ORDER = 6                                        # 一覧に並べる順
BLACK = (58, 52, 76)
WHITE = (250, 248, 253)
PINK = (244, 142, 178)


# ===== 材質 =====

# {
#   "責務": {"cloth": "布のマテリアルを作る"},
#   "処理": ["V.mat に影色などを渡す"],
#   "引数": {"key": "マテリアル名", "rgb": "色", "shadow": "影に掛ける色", "rim": "縁の明るさ", "gloss": "光沢"},
#   "戻り値": {"mat": "マテリアル"}
# }
def cloth(key, rgb, shadow=(0.62, 0.56, 0.80), rim=0.0, gloss=0.0):
    return V.mat(key, rgb, shadow=shadow, rim=rim, gloss=gloss)


# {
#   "責務": {"mats": "衣装と小物で使うマテリアルを作る"},
#   "処理": ["色ごとに cloth で作る"],
#   "引数": {},
#   "戻り値": {"m": "名前→マテリアルの辞書"}
# }
def mats():
    # 黒は面の向きの差が見えにくいので、影を深く・縁を明るくしてしわを出す
    return dict(black=cloth("blue_black", BLACK, shadow=(0.46, 0.43, 0.56), rim=0.2),
                fold=cloth("blue_fold", (92, 84, 116), shadow=(0.55, 0.5, 0.66)),
                white=cloth("blue_white", WHITE, shadow=(0.70, 0.66, 0.86)),
                frill=cloth("blue_frill", (240, 236, 250), shadow=(0.64, 0.56, 0.82)),
                lace=cloth("blue_lace", (182, 200, 236)),
                pink=cloth("blue_pink", PINK, shadow=(0.74, 0.48, 0.66), rim=0.15),
                pink2=cloth("blue_pink2", (255, 190, 212), gloss=0.7),
                ear=cloth("blue_ear", (36, 32, 46), shadow=(0.55, 0.5, 0.65), rim=0.35),
                earin=cloth("blue_earin", (112, 78, 104), shadow=(0.7, 0.55, 0.7)),
                plush=cloth("blue_plush", (253, 240, 232), shadow=(0.82, 0.68, 0.76), rim=0.25),
                eye=cloth("blue_eye", (52, 34, 52), gloss=0.9))


# ---------------------------------------------------------------- 服
# {
#   "責務": {"Surf": "服の表面を前後左右から探る"},
#   "フィールド": {"t": "服全体の探索木"},
#   "処理": ["服の面を集める", "光線を当てて表面の点を返す"]
# }
class Surf:
    # {
    #   "責務": {"__init__": "対象の服から探索木を作る"},
    #   "処理": ["全オブジェクトの頂点と面をまとめて BVH にする"],
    #   "引数": {"objs": "服のオブジェクト一覧"},
    #   "戻り値": []
    # }
    def __init__(self, objs):
        # 全部の服の頂点と面を 1 つにまとめる
        vs, ps = [], []
        for o in objs:
            b = len(vs)
            vs += [v.co.copy() for v in o.data.vertices]
            ps += [[b + i for i in p.vertices] for p in o.data.polygons]
        self.t = BVHTree.FromPolygons(vs, ps)

    # {
    #   "責務": {"at": "前か後ろから光線を当てた表面の点を返す"},
    #   "処理": ["y 方向に光線を飛ばして浮かせる"],
    #   "引数": {"x": "横位置", "z": "高さ", "side": "1 で前、-1 で後ろ", "gap": "面からの浮き"},
    #   "戻り値": {"p": "点 (当たらなければ None)"}
    # }
    def at(self, x, z, side=1, gap=0.004):
        # 前 (side=1) か後ろ (side=-1) から真っすぐ当てる
        h = self.t.ray_cast(Vector((x, 0.8 * side, z)), Vector((0, -side, 0)))
        return None if h[0] is None else h[0] + Vector((0, gap * side, 0))

    # {
    #   "責務": {"around": "胴の軸まわりの角度で表面の点を返す"},
    #   "処理": ["外から軸へ光線を飛ばして浮かせる"],
    #   "引数": {"z": "高さ", "th": "角度", "cy": "軸の前後位置", "gap": "面からの浮き"},
    #   "戻り値": {"p": "点 (当たらなければ半径 0.1 の点)"}
    # }
    def around(self, z, th, cy, gap=0.004):
        # 角度 th の外から胴の軸へ向けて当てる。外れたら軸から 0.1 の点
        d = Vector((math.sin(th), math.cos(th), 0))
        h = self.t.ray_cast(Vector((0, cy, z)) + d * 0.7, -d)
        return (Vector((0, cy, z)) + d * 0.1) if h[0] is None else h[0] + d * gap


# ---- しわ
# {
#   "責務": {"wrinkle_body_skirt": "スカートと胴の頂点にしわを彫る"},
#   "処理": ["胴は腰の寄りじわ、スカートは下へ深くなる縦ひだを半径方向に足す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "me": "メッシュ", "part": "部位名", "zw": "腰の高さ", "ze": "裾の高さ"},
#   "戻り値": []
# }
def wrinkle_body_skirt(f, me, part, zw, ze):
    for v in me.vertices:
        # 胴の軸から外向きの方向と、その角度を使う
        c = v.co
        r = Vector((c.x, c.y - f.cy, 0))
        if r.length < 1e-5:
            continue
        th = math.atan2(r.x, r.y)
        # 身頃は腰のすぐ上にだけ細かいしわ
        if part == "body":
            k = math.exp(-((c.z - zw - 0.035) / 0.045) ** 2)
            d = 0.0030 * k * math.sin(th * 26 + 3 * math.sin(th * 5)) * math.sin((c.z - zw) * 60 + 1)
            d = max(d, -0.0006)
        # スカートは裾へ行くほど深いひだ。t は腰 0、裾 1
        else:
            t = min(max((zw - c.z) / (zw - ze), 0.0), 1.0)
            wave = math.sin(th * 14 + 1.3 * math.sin(th * 3)) + 0.3 * math.sin(th * 33 + 2)
            d = (0.002 + 0.019 * t ** 1.1) * wave * min(1.0, t * 5 + 0.25)
            d = max(d, -0.009 * t)
        # 外向きに d だけ動かす
        v.co += r.normalized() * d


# {
#   "責務": {"wrinkle_sleeve": "袖の頂点に肘と手首寄りのしわを彫る"},
#   "処理": ["腕の軸から外向きに波を足す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "me": "袖のメッシュ"},
#   "戻り値": []
# }
def wrinkle_sleeve(f, me):
    elbow = f.x(0.33)
    # 肘と手首寄りの位置で強くなる波を、腕の軸から外向きに足す
    for v in me.vertices:
        c = v.co
        radial = Vector((0, c.y - f.arm_y, c.z - (f.z(1.378) - 0.006)))
        if radial.length < 1e-5:
            continue
        x = abs(c.x)
        k = math.exp(-((x - elbow) / 0.04) ** 2) + 0.7 * math.exp(-((x - f.x(0.49)) / 0.025) ** 2)
        a = math.atan2(radial.z, radial.y)
        v.co += radial.normalized() * max(0.0, 0.0034 * k * math.sin(x * 330 + 2.2 * math.sin(a * 2)))


# {
#   "責務": {"wrinkle": "黒い服全体にしわを彫る"},
#   "処理": ["部位ごとに胴とスカートか袖の関数を呼ぶ"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション"},
#   "戻り値": []
# }
def wrinkle(f, coll):
    # 腰と裾の高さ
    zw, ze = f.z(1.05), f.z(0.53)
    for o in coll.objects:
        part = o.get("part", "")
        me = o.data
        # 部品の種類で彫り方を変える
        if part in ("skirt", "hem", "body"):
            wrinkle_body_skirt(f, me, part, zw, ze)
        elif part.startswith("sleeve"):
            wrinkle_sleeve(f, me)
        me.update()


# ---- 袖
# {
#   "責務": {"arm_axis": "腕の中心線の点を返す"},
#   "処理": ["肘から手首にかけて前と下へ少しずらす"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "s": "左右の符号", "x": "体の中心からの距離"},
#   "戻り値": {"p": "中心線の点"}
# }
def arm_axis(f, s, x):
    t = min(max((x - f.x(0.33)) / (f.x(0.52) - f.x(0.33)), 0), 1)
    return Vector((s * x, f.arm_y + 0.001 + 0.016 * t, f.z(1.378) - 0.006 - 0.004 * t))


# {
#   "責務": {"arm_radius": "その位置の腕の半径を返す"},
#   "処理": ["16方向に光線を当てて中央値を取る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "s": "左右の符号", "x": "体の中心からの距離"},
#   "戻り値": {"r": "半径"}
# }
def arm_radius(f, s, x):
    o = arm_axis(f, s, x)
    # 腕の軸の回り 16 方向を測り、真ん中の値 (中央値) を使う
    rr = [f._ray(f.arms[s], o, Vector((0, math.cos(i * math.pi / 8), math.sin(i * math.pi / 8))), 0.08)
          for i in range(16)]
    rr = sorted(r for r in rr if r)
    return rr[len(rr) // 2] if rr else 0.03


# ===== 袖 (パフ袖とカフス) =====

# {
#   "責務": {"puff_sleeve": "長袖の上に重ねるパフスリーブと縁の帯を作る"},
#   "処理": ["ふくらみとギャザーのある輪を並べる", "下端に白い帯を回す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "左右の符号", "side": "左右 (-1: キャラの右, 1: 左)"},
#   "戻り値": []
# }
def puff_sleeve(f, m, s, side):
    # 肩寄りの区間と、両端の太さ
    n, k = 64, 16
    xa, xb = f.x(0.118), f.x(0.225)
    r0, r1 = arm_radius(f, s, f.x(0.16)) + 0.012, arm_radius(f, s, xb) + 0.012
    rows = []
    # 16 段の輪。中ほどを膨らませ、両端寄りに細かいひだを付ける
    for j in range(k):
        t = j / (k - 1)
        bulge = max(0.0, math.sin(math.pi * (0.08 + 0.92 * t))) ** 0.8
        gather = 1 - math.sin(math.pi * t) * 0.6
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            r = r0 + (r1 - r0) * t + 0.020 * bulge + 0.0035 * gather * math.sin(a * 13 + 1.5 * math.sin(a * 3))
            row.append(arm_axis(f, s, xa + (xb - xa) * t) + Vector((0, math.cos(a), math.sin(a))) * r)
        rows.append(row)
    f.grid("puff_" + side, rows, m["black"], "arm", part="puff")
    # 下の端に白い帯
    ring = [p.copy() for p in rows[-1]]
    f.tube("puff_band_" + side, [arm_axis(f, s, xb) + (p - arm_axis(f, s, xb)) * 0.99 for p in ring], 0.0045,
           m["white"], "arm", closed=True, part="trim")


# {
#   "責務": {"cuff": "袖口の白いカフスとフリルを作る"},
#   "処理": ["手首に短い筒を作る", "手先側へフリルを付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "左右の符号", "side": "左右 (-1: キャラの右, 1: 左)"},
#   "戻り値": []
# }
def cuff(f, m, s, side):
    # 手首寄りに 3 段の白いカフス
    x0, x1 = f.x(0.468), f.x(0.515)
    rows = []
    for x, g in ((x0, 0.012), ((x0 + x1) / 2, 0.0125), (x1, 0.012)):
        rows.append([arm_axis(f, s, x) + Vector((0, math.cos(a), math.sin(a) * 0.85)) * (arm_radius(f, s, x) + g)
                     for a in (2 * math.pi * i / 40 for i in range(40))])
    f.grid("cuff_" + side, rows, m["white"], "arm", part="cuff")
    # カフスの先にフリル
    radial = [(p - arm_axis(f, s, x1)).normalized() for p in rows[-1]]
    f.frill("cuff_frill_" + side, [p.copy() for p in rows[-1]],
            [d * 0.55 + Vector((s, 0, 0)) * 0.8 for d in radial], radial, 0.022, m["frill"], "arm", pleats=14)


# {
#   "責務": {"puffs": "両腕のパフスリーブとカフスを作る"},
#   "処理": ["片腕ずつパフとカフスを作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def puffs(f, m):
    for s, side in ((1, "R"), (-1, "L")):
        puff_sleeve(f, m, s, side)
        cuff(f, m, s, side)


# ===== ボタンとリボン =====

# {
#   "責務": {"button": "丸ボタンの形を作る"},
#   "処理": ["2段の円と中央の頂点で面を張る"],
#   "引数": {"name": "名前", "c": "中心", "n": "面の向き", "r": "半径"},
#   "戻り値": {"mesh": "(名前, 頂点, 面)"}
# }
def button(name, c, n, r):
    # 面の向き n に合わせた円を 2 段と中心の頂点で作る
    a, u, n = V.frame_of(n)
    N = 16
    verts = [c + (a * math.cos(t) + u * math.sin(t)) * (r * k) + n * h
             for k, h in ((1.0, 0.0), (0.8, r * 0.55)) for t in (2 * math.pi * i / N for i in range(N))]
    verts.append(c + n * r * 0.7)
    # 側面の四角と、上面の三角
    faces = [(i, (i + 1) % N, N + (i + 1) % N, N + i) for i in range(N)]
    faces += [(N + i, N + (i + 1) % N, 2 * N) for i in range(N)]
    return name, verts, faces


# {
#   "責務": {"fbow": "vr_maid のリボンを作って衣装の部品にする"},
#   "処理": ["リボンを作る", "増えたオブジェクトを衣装に取り込み骨に結ぶ"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "name": "オブジェクト名", "c": "中心", "normal": "面の向き", "w": "幅", "m": "名前→マテリアルの辞書", "weights": "骨の重み指定", "tail": "垂れの長さ", "roll": "傾き", "hang": "垂れ下がる部品か"},
#   "戻り値": []
# }
def fbow(f, name, c, normal, w, m, weights, tail=1.0, roll=0.0, hang=False):
    # vr_maid のリボンを作り、新しく増えた物を衣装の部品にして骨を付ける
    before = set(bpy.data.objects)
    V.bow(name, c, normal, w, m, tail=tail, roll=roll)
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = "trim"
        f.bind(o, weights, hang)
        o.modifiers.move(o.modifiers.find("arm"), 0)


# ===== 襟 (丸襟と詰め襟) =====

# ---- 襟
# {
#   "責務": {"collar_ray": "胸の中の一点から光線を当て服の面の点を返す"},
#   "処理": ["角度で向きを決め外から当てる"],
#   "引数": {"s": "服の探索 (Surf)", "c": "中心", "th": "左右の角度", "phi": "上下の角度", "gap": "面からの浮き"},
#   "戻り値": {"p": "点 (当たらなければ None)"}
# }
def collar_ray(s, c, th, phi, gap):
    # 中心 c から角度 (th, phi) の向きの外から内へ当てる
    d = Vector((math.sin(th) * math.cos(phi), math.cos(th) * math.cos(phi), math.sin(phi)))
    h = s.t.ray_cast(c + d * 0.5, -d)
    return None if h[0] is None else h[0] + d * gap


# {
#   "責務": {"round_collar_rows": "丸襟の片側の面を作る点の段を返す"},
#   "処理": ["首まわりの半径になる角度を二分探索する", "そこから襟の幅だけ下へ点を取る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "s": "服の探索 (Surf)", "c": "中心", "sx": "左右の符号", "r0": "首まわりの半径"},
#   "戻り値": {"rows": "内側から外側への段"}
# }
def round_collar_rows(f, s, c, sx, r0):
    rows = [[], [], [], [], []]
    for a in range(33):
        u = a / 32                                   # 0 = 前の中心, 1 = 後ろの中心
        th = sx * (0.02 + u * (math.pi - 0.02))
        lo, hi = math.radians(5), math.radians(89)
        # 首の半径に近くなる角度を、2 分探索で求める
        for _ in range(20):                          # 首まわりの半径になる角度
            mid = (lo + hi) / 2
            p = collar_ray(s, c, th, mid, 0)
            if p is not None and math.hypot(p.x, p.y - f.neck_y) > r0 + 0.004:
                lo = mid
            else:
                hi = mid
        # 付け根の点と、そこから下がる幅 (前の中心は細い)
        start = collar_ray(s, c, th, lo, 0.004)
        width = 0.040 * (0.35 + 0.65 * T.smooth01(u / 0.2) ** 0.5)
        span = width / max((start - c).length, 0.05)
        # 付け根から先へ 5 段
        for k, row in enumerate(rows):
            t = k / 4
            row.append(collar_ray(s, c, th, lo - span * t, 0.012 + 0.003 * math.sin(t * math.pi)) or start)
    return rows


# {
#   "責務": {"collar": "詰め襟の下に重ねる白い丸襟を作る (前で左右に分かれる)"},
#   "処理": ["服の面と首まわりの半径を求める", "片側ずつ面とレースの縁を作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def collar(f, coll, m):
    # 服の表面を探る道具と、首の半径を用意する
    s = Surf([o for o in coll.objects if o.get("part") in ("body", "apron", "strap")])
    c = Vector((0, f.neck_y, f.z(1.27)))
    r0 = max(math.hypot(v.co.x, v.co.y - f.neck_y) for o in coll.objects if o.name.endswith("stand_collar")
             for v in o.data.vertices if abs(v.co.x) < 0.006 and v.co.y > f.neck_y and v.co.z < f.z(1.43))
    # 左右の襟を張り、外周にレースを通す
    for sx in (1, -1):
        rows = round_collar_rows(f, s, c, sx, r0)
        f.grid("round_collar", rows, m["white"], "torso", 0.0008, loop=False, part="collar")
        edge = [r[0] for r in rows] + rows[-1][1:]
        f.tube("round_collar_lace", [p + Vector((0, 0, 0.001)) for p in edge], 0.0022, m["lace"], "torso", part="trim")


# {
#   "責務": {"stand_collar_column": "詰め襟の1方向ぶんの縦の点列を作る"},
#   "処理": ["首の太さと上端を決める", "身頃の上の付け根の向きを探す", "間を球面補間する"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "s": "服の探索 (Surf)", "c": "中心", "th": "角度", "k": "段数", "zt": "襟の上端の高さ"},
#   "戻り値": {"col": "下から上への点列"}
# }
def stand_collar_column(f, s, c, th, k, zt):
    d = Vector((math.sin(th), math.cos(th), 0))
    # 首の太さを測り、上の縁の点を決める
    neck = max(f._ray(f.torso, Vector((0, f.neck_y, z)), d, 0.07) or 0.028 for z in (f.z(1.43), zt))
    neck = min(neck, 0.040)
    top = Vector((0, f.neck_y, zt - 0.006 * max(0.0, math.cos(th)))) + d * (neck + 0.0048)
    v1 = (top - c).normalized()
    v0 = Vector((d.x * math.cos(1.0), d.y * math.cos(1.0), math.sin(1.0)))
    lo, hi = math.radians(5), math.radians(89)
    # 身頃の上で首の回りになる角度を 2 分探索で求める
    for _ in range(20):                                  # 身頃の上で首まわりになる向き
        mid = (lo + hi) / 2
        v = Vector((d.x * math.cos(mid), d.y * math.cos(mid), math.sin(mid)))
        h = s.t.ray_cast(c + v * 0.5, -v)
        if h[0] is not None and math.hypot(h[0].x, h[0].y - f.neck_y) > neck + 0.050:
            lo, v0 = mid, v
        else:
            hi = mid
    col = []
    # 身頃の点から上の縁まで、向きを少しずつ変えてつなぐ
    for j in range(k - 1):
        v = v0.slerp(v1, j / (k - 1))
        hits = [t.ray_cast(c + v * 0.5, -v) for t in (s.t, f.torso)]
        r = max([(h[0] - c).length + 0.005 for h in hits if h[0] is not None] or [(top - c).length])
        col.append(c + v * r)
    return col + [top]


# {
#   "責務": {"stand_collar": "首に沿って閉じる黒い詰め襟を作る (上の縁に白い細い線)"},
#   "処理": ["型が作った襟を消す", "周方向の点列を作る", "面と縁を作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def stand_collar(f, coll, m):
    # 土台の型が作った襟は消す
    for o in [o for o in coll.objects if "_collar" in o.name and not o.name.endswith("round_collar")
              and "round_collar" not in o.name]:
        bpy.data.objects.remove(o)
    s = Surf([o for o in coll.objects if o.get("part") == "body"])
    c = Vector((0, f.neck_y, f.z(1.27)))
    n, k = 72, 7
    zt = f.z(1.447)
    # 一周 72 本の縦の列を作って張り、上の縁に白い線
    rows = [stand_collar_column(f, s, c, 2 * math.pi * i / n, k, zt) for i in range(n)]
    top = [r[-1] for r in rows]
    f.grid("stand_collar", [[r[j] for r in rows] for j in range(k)], m["black"], "torso", 0.0007, part="collar")
    f.tube("stand_edge", top, 0.0018, m["white"], "torso", closed=True, part="trim")


# ===== 前掛け (エプロン) =====

# ---- 前掛け
# {
#   "責務": {"apron_point": "前掛けの布の上の位置を返す"},
#   "処理": ["下ほど幅を広げ下端を丸める"],
#   "引数": {"q": "横位置 (-1〜1)", "t": "上下位置 (0: 腰, 1: 裾)", "zw": "腰の高さ", "zb": "裾の高さ"},
#   "戻り値": {"pos": "(x, z)"}
# }
def apron_point(q, t, zw, zb):
    # 半幅は下へ広がり、下の方は丸くすぼまる
    half = (0.078 + 0.060 * T.smooth01(t * 1.5)) * (1 if t < 0.72 else
                                                    math.sqrt(max(0.05, 1 - ((t - 0.72) / 0.36) ** 2)))
    x = q * half
    z = zw - 0.012 + (zb - zw) * t + 0.010 * q * q * t
    return x, z


# {
#   "責務": {"apron_grid": "前掛けの格子点を作る"},
#   "処理": ["スカート前面に投影する", "谷をならす", "浮きとひだを足す"],
#   "引数": {"s": "服の探索 (Surf)", "nu": "横の分割数", "nv": "縦の分割数", "zw": "腰の高さ", "zb": "裾の高さ"},
#   "戻り値": {"grid": "列ごとの点"}
# }
def apron_grid(s, nu, nv, zw, zb):
    # 布の表面の点を格子状に取る
    grid = []
    for i in range(nu):
        q = i / (nu - 1) * 2 - 1
        col = []
        for j in range(nv):
            x, z = apron_point(q, j / (nv - 1), zw, zb)
            p = s.at(x, z, gap=0.0)
            col.append(p if p else Vector((x, 0.1, z)))
        grid.append(col)
    # 布は服のひだの山に乗り、谷には沈まない
    for _ in range(4):
        for j in range(nv):
            ys = [grid[i][j].y for i in range(nu)]
            for i in range(1, nu - 1):
                grid[i][j].y = max(ys[i], (ys[i - 1] + ys[i + 1]) / 2)
    # 表面より少し浮かせ、下ほど波を付ける
    for i in range(nu):
        q = i / (nu - 1) * 2 - 1
        for j in range(nv):
            t = j / (nv - 1)
            grid[i][j].y += 0.009 + 0.0045 * t * math.sin(q * math.pi * 7) + 0.0015 * math.sin(q * 23) * (1 - t)
    return grid


# {
#   "責務": {"apron_border": "前掛けの縁のフリルとレースを作る"},
#   "処理": ["左・下・右の縁の点を集める", "フリルとレースを付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "grid": "前掛けの格子点", "sw": "スカートの重み指定", "zw": "腰の高さ"},
#   "戻り値": []
# }
def apron_border(f, m, grid, sw, zw):
    nu, nv = len(grid), len(grid[0])
    # 左の辺 → 下の辺 → 右の辺 の順の縁
    border = [grid[0][j] for j in range(1, nv)] + [grid[i][-1] for i in range(1, nu)] + \
             [grid[-1][j] for j in range(nv - 2, 0, -1)]
    cen = Vector((0, 0, zw - 0.07))
    outs = [Vector((p.x, 0, p.z - cen.z)).normalized() for p in border]
    front = [Vector((0, 1, 0))] * len(border)
    # 縁にフリルとレース
    f.frill("apron_frill", [p + Vector((0, 0.001, 0)) for p in border], outs, front, 0.030, m["frill"], sw,
            closed=False, pleats=34, hang=True)
    f.tube("apron_lace", [p + Vector((0, 0.003, 0)) for p in border], 0.0022, m["lace"], sw, part="trim", hang=True)


# {
#   "責務": {"pocket": "片側のポケットとうさぎ色のリボンを作る"},
#   "処理": ["前掛けの表面より手前に点を置く", "面・口の縁・リボンを作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "grid": "前掛けの格子点", "sw": "スカートの重み指定", "sx": "左右の符号", "zw": "腰の高さ", "zb": "裾の高さ"},
#   "戻り値": []
# }
def pocket(f, m, grid, sw, sx, zw, zb):
    nu, nv = len(grid), len(grid[0])
    # 5 段 9 点。下ほど丸くすぼめる
    rows = []
    for j in range(5):
        t = j / 4
        row = []
        for i in range(9):
            u = i / 8 * 2 - 1
            x = sx * 0.062 + u * 0.028 * (1 - 0.25 * t * t * u * u)
            z = zw - 0.095 - 0.050 * t * (1 - 0.18 * u * u)
            # その位置の前掛けの布より手前に置く
            i_ = (x / 0.138 + 1) / 2 * (nu - 1)
            j_ = (z - zw + 0.012) / (zb - zw) * (nv - 1)
            y = max(grid[min(max(int(i_) + a, 0), nu - 1)][min(max(int(j_) + b, 0), nv - 1)].y
                    for a in (0, 1) for b in (0, 1))
            row.append(Vector((x, y + 0.006, z)))
        rows.append(row)
    # 布を張り、口の縁とリボン
    f.grid("pocket", rows, m["white"], sw, 0.0008, loop=False, part="apron", hang=True)
    f.tube("pocket_top", [p + Vector((0, 0.002, 0)) for p in rows[0]], 0.0026, m["pink"], sw, part="trim", hang=True)
    fbow(f, "pocket_bow", rows[0][4] + Vector((0, 0.006, -0.002)), Vector((0, 1, 0)), 0.018, m["pink"], sw,
         tail=0.9, hang=True)


# {
#   "責務": {"apron_skirt": "腰から下の前掛けを作る (ひだ・縁飾り・ポケット)"},
#   "処理": ["格子点を作って面を張る", "縁飾りを付ける", "ポケットを左右に作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "sw": "スカートの重み指定", "zw": "腰の高さ"},
#   "戻り値": []
# }
def apron_skirt(f, m, s, sw, zw):
    # 腰から膝寄り (0.70) まで、本体、縁、左右のポケット
    nu, nv = 49, 26
    zb = f.z(0.70)
    grid = apron_grid(s, nu, nv, zw, zb)
    f.grid("apron", grid, m["white"], sw, 0.0008, loop=False, part="apron", hang=True)
    apron_border(f, m, grid, sw, zw)
    for sx in (1, -1):
        pocket(f, m, grid, sw, sx, zw, zb)


# {
#   "責務": {"bib": "胸当てと上端の飾りを作る"},
#   "処理": ["胸の面に沿う段を張る", "上端にレースとフリルを付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "z0": "下端の高さ"},
#   "戻り値": []
# }
def bib(f, m, s, z0):
    z1 = f.z(1.215)
    # 上へ行くほど少し広い 9 段の布
    rows = []
    for j in range(9):
        t = j / 8
        half = 0.052 + 0.016 * t
        z = z0 + (z1 - z0) * t
        rows.append([s.at(half * (i / 6 - 1), z, gap=0.011) or Vector((half * (i / 6 - 1), 0.1, z))
                     for i in range(13)])
    f.grid("bib", rows, m["white"], "torso", 0.0008, loop=False, part="apron")
    # 上端にレースとフリル
    f.tube("bib_top", [p + Vector((0, 0.002, 0)) for p in rows[-1]], 0.0028, m["lace"], "torso", part="trim")
    f.frill("bib_frill", [p.copy() for p in rows[-1]], [Vector((0, 0.1, 1))] * 13, [Vector((0, 1, 0))] * 13,
            0.016, m["frill"], "torso", closed=False, pleats=10)


# {
#   "責務": {"strap_points": "肩ひもの前半分か後ろ半分の点列を作る"},
#   "処理": ["服の面に沿って下から肩へ点を取る"],
#   "引数": {"s": "服の探索 (Surf)", "sx": "左右の符号", "side": "1 で前、-1 で後ろ", "z0": "前側の下端", "zw": "後ろ側の下端", "top_z": "上端の高さ"},
#   "戻り値": {"pts": "点列"}
# }
def strap_points(s, sx, side, z0, zw, top_z):
    pts = []
    # 前は腰帯の上から、後ろは腰から肩の高さまで。前後で左右の開き方を変える
    for k in range(13):
        t = k / 12
        z = (z0 if side > 0 else zw) + (top_z - (z0 if side > 0 else zw)) * t
        x = sx * ((0.048 if side > 0 else 0.022) + (0.022 if side > 0 else 0.050) * t ** 1.2)
        p = s.at(x, z, side, 0.013)
        if p:
            pts.append(p)
    return pts


# {
#   "責務": {"shoulder_strap": "片側の肩ひもとフリルを作る"},
#   "処理": ["前後の点列を肩の上でつないでならす", "帯を張る", "外側にフリルを付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "sx": "左右の符号", "z0": "前側の下端", "zw": "後ろ側の下端"},
#   "戻り値": []
# }
def shoulder_strap(f, m, s, sx, z0, zw):
    top_z = f.z(1.36)
    # 前と後ろの点列を、肩の上の 1 点でつなぐ
    fr, bk = strap_points(s, sx, 1, z0, zw, top_z), strap_points(s, sx, -1, z0, zw, top_z)
    h = s.t.ray_cast(Vector((sx * 0.072, f.neck_y, f.z(1.45))), Vector((0, 0, -1)))
    over = [h[0] + Vector((0, 0, 0.012))] if h[0] is not None else []
    path = fr + over + bk[::-1]
    # ならす
    for _ in range(2):
        path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, len(path) - 1)] + [path[-1]]
    # 各点の面の向き
    nrm = [Vector((0, p.y - f.cy, max(0.0, p.z - f.z(1.3)) * 2)).normalized() for p in path]
    # 帯を張り、外側にフリル。フリルは肩の上ほど張り出す
    f.grid("strap", [[p + Vector((dx, 0, 0)) + n * (0.0015 if dx == 0 else 0) for dx in (-0.009, 0, 0.009)]
                     for p, n in zip(path, nrm)], m["white"], "torso", 0.0007, loop=False, part="strap")
    outs = [(Vector((sx, 0, 0)) + n * 0.55) * (0.25 + 0.75 * max(0.0, math.sin(math.pi * i / (len(path) - 1))) ** 0.5)
            for i, n in enumerate(nrm)]
    f.frill("strap_frill", [p + Vector((sx * 0.008, 0, 0)) + n * 0.003 for p, n in zip(path, nrm)], outs, nrm,
            0.018, m["frill"], "torso", closed=False, pleats=22)


# {
#   "責務": {"sash": "白い腰帯と上下のレースを作る"},
#   "処理": ["胴を一周する段を張る (前は少し浮かせる)", "縁にレースを回す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "zw": "腰の高さ"},
#   "戻り値": []
# }
def sash(f, m, s, zw):
    # 腰の高さに 5 段の帯を一周させる。前側は gap の分だけ浮かせる
    for z, mm, gap, nm in ((zw - 0.004, "white", 0.009, "waist"),):
        rows = [[s.around(z + dz, 2 * math.pi * i / 72, f.cy,
                          0.0075 + g + gap * max(0.0, math.cos(2 * math.pi * i / 72)) ** 2)
                 for i in range(72)]
                for dz, g in ((-0.028, 0.0), (-0.011, 0.002), (0.0, -0.001), (0.011, 0.002), (0.028, 0.0))]
        f.grid(nm, rows, m[mm], "torso", 0.0008, part="sash")
        # 上下にレース
        for k in (0, -1):
            f.tube(nm + "_edge", rows[k], 0.0022, m["lace"], "torso", closed=True, part="trim")


# {
#   "責務": {"back_bow": "背中の大きなリボンと2本のたれ紐を作る"},
#   "処理": ["腰の後ろに蝶結びを置く", "下へ広がる帯を垂らす"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "sw": "スカートの重み指定", "zw": "腰の高さ"},
#   "戻り値": []
# }
def back_bow(f, m, s, sw, zw):
    # 中央の大きい結び目
    back = s.around(zw, math.pi, f.cy, 0.016)
    fbow(f, "back_bow", back, Vector((0, -1, 0)), 0.105, m["white"], "torso", tail=0.0)
    # 左右の垂れを 15 段で作る。下ほど外へ広がり、幅も太くなる
    for sx in (1, -1):
        rows = []
        for k in range(15):
            t = k / 14
            z = zw - 0.012 - 0.27 * t
            x = sx * (0.012 + 0.070 * t ** 1.3 + 0.008 * math.sin(t * 7))
            p = s.at(x, z, -1, 0.014 + 0.012 * t) or back
            w = 0.010 + 0.014 * t
            rows.append([p + Vector((dx * w, -0.004 * math.cos(dx * 4) * math.sin(t * 9),
                                     0.006 * abs(dx) if k == 14 else 0))
                         for dx in (-1, -0.5, 0, 0.5, 1)])
        f.grid("tie", rows, m["white"], sw, 0.0008, loop=False, part="trim", hang=True)


# {
#   "責務": {"chest_front": "襟もとの桃色リボンと胸のボタンを作る"},
#   "処理": ["胸の面の手前にリボンを置く", "ボタンを3個付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)"},
#   "戻り値": []
# }
def chest_front(f, m, s):
    # 襟もとのリボン
    p = s.at(0, f.z(1.318), gap=0.023)
    if p:
        fbow(f, "neck_bow", p, Vector((0, 1, 0.2)), 0.040, m["pink"], "torso", tail=1.6)
    # 胸に縦 3 個のボタン
    for z in (1.275, 1.248, 1.221):
        q = s.at(0, f.z(z), gap=0.003)
        if q:
            f.mesh(*button("btn", q, Vector((0, 1, 0)), 0.0055), m["pink2"], "torso", part="trim")


# {
#   "責務": {"back_placket": "背中の合わせ (閉じた前立てとボタン) を作る"},
#   "処理": ["背中の中心に線を通す", "ボタンを4個付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)"},
#   "戻り値": []
# }
def back_placket(f, m, s):
    # 中心の線と 4 個のボタン
    line = [s.at(0, f.z(1.07 + 0.30 * k / 12), -1, 0.0015) for k in range(13)]
    f.tube("back_placket", [p for p in line if p], 0.0024, m["fold"], "torso", part="trim")
    for z in (1.12, 1.18, 1.24, 1.30):
        q = s.at(0, f.z(z), -1, 0.004)
        if q:
            f.mesh(*button("back_btn", q, Vector((0, -1, 0)), 0.005), m["white"], "torso", part="trim")


# {
#   "責務": {"tail_pompon": "白い丸いしっぽを作る"},
#   "処理": ["背中側の位置を探す", "球に凹凸を付ける"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "m": "名前→マテリアルの辞書", "s": "服の探索 (Surf)", "sw": "スカートの重み指定"},
#   "戻り値": []
# }
def tail_pompon(f, m, s, sw):
    zt = f.z(0.945)
    # 背中の表面の少し後ろを中心にする
    base = s.at(0, zt, -1, 0.0) or Vector((0, -0.12, zt))
    c = base + Vector((0, -0.046, -0.012))
    # 球を細かく分割し、表面を不規則に出してふわふわにする
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    bm.verts.ensure_lookup_table()
    verts = []
    for v in bm.verts:
        d = v.co.normalized()
        fuzz = math.sin(d.x * 17 + 1) * math.sin(d.y * 19) * math.sin(d.z * 16 + 2)
        verts.append(c + d * (0.058 + 0.008 * abs(fuzz) ** 0.5))
    faces = [[v.index for v in fc.verts] for fc in bm.faces]
    bm.free()
    f.mesh("pompon", verts, faces, m["white"], sw, line=0.0011, part="other", hang=True)


# {
#   "責務": {"apron": "エプロンと腰まわりの飾り一式を作る"},
#   "処理": ["前掛け・胸当て・肩ひも・腰帯・背中リボン・胸飾り・背中の合わせ・しっぽの順に作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def apron(f, coll, m):
    # 服の表面を探る道具、スカートの重み、腰の高さ
    s = Surf([o for o in coll.objects if o.get("part") in ("body", "skirt", "hem")])
    sw = lambda p: f.skirt_weights(p)
    zw = f.z(1.05)
    # 下の前掛け → 胸当て → 肩ひも → 腰帯 → 背中のリボン → 胸の飾り → 背中の合わせ → しっぽ
    apron_skirt(f, m, s, sw, zw)
    z0 = zw + 0.012
    bib(f, m, s, z0)
    for sx in (1, -1):
        shoulder_strap(f, m, s, sx, z0, zw)
    sash(f, m, s, zw)
    back_bow(f, m, s, sw, zw)
    chest_front(f, m, s)
    back_placket(f, m, s)
    tail_pompon(f, m, s, sw)


# ===== 裾・靴下・靴 =====

# ---- 裾・靴下・靴
# {
#   "責務": {"hem_trim": "スカートの裾に白フリルと2本の線を付ける"},
#   "処理": ["裾の輪を取り出す", "フリルを付ける", "線を回す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def hem_trim(f, coll, m):
    skirt_ob = next(o for o in coll.objects if o.name.endswith("_skirt_tier"))
    # スカートの一番下の輪を角度順に取り出す
    zmin = min(v.co.z for v in skirt_ob.data.vertices)
    ring = sorted((v.co.copy() for v in skirt_ob.data.vertices if v.co.z < zmin + 1e-3),
                  key=lambda p: math.atan2(p.x, p.y - f.cy))
    out = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in ring]
    w = lambda p: f.skirt_weights(p)
    # 白いフリル
    f.frill("hem_frill", [p - o * 0.003 + Vector((0, 0, 0.004)) for p, o in zip(ring, out)],
            [o * 0.25 + Vector((0, 0, -1)) for o in out], out, 0.026, m["frill"], w, pleats=60, hang=True)
    # その上に太さの違う 2 本の線
    for dz, r, mm in ((0.030, 0.0030, "white"), (0.046, 0.0018, "lace")):
        pts = [Surf([skirt_ob]).around(zmin + dz, 2 * math.pi * i / 144, f.cy, 0.0022) for i in range(144)]
        f.tube("hem_line", pts, r, m[mm], w, closed=True, part="hemline", hang=True)


# {
#   "責務": {"legwear": "横じまの靴下と靴を作る"},
#   "処理": ["靴下を作って縞を付ける", "ストラップ靴を作る"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション"},
#   "戻り値": []
# }
def legwear(f, coll):
    T.socks(f, WHITE, top_z=0.70, band=(52, 48, 68), ease=0.0016)
    stripe_socks(f, coll, cloth("blue_sock_dark", (84, 100, 156), shadow=(0.66, 0.6, 0.82)))
    T.shoes(f, color=(36, 32, 46), sole_color=(28, 24, 34), style="strap", accent=(62, 54, 78), gloss=0.8)


# {
#   "責務": {"build_dress": "黒ワンピースとエプロン一式を作る (outfits から呼ばれる)"},
#   "処理": ["型のドレスを作る", "しわと下の面の整理", "袖・襟・エプロン・裾・靴下と靴を足す"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)"},
#   "戻り値": []
# }
def build_dress(f):
    # 材質と、元の f.mat の控え
    m = mats()
    mat0 = f.mat                                             # 型の派生色が小数でも材質名を作れるように
    f.mat = lambda rgb, *a, **k: mat0(tuple(int(round(c)) for c in rgb), *a, **k)
    # 土台のワンピースを作る
    T.dress(f, BLACK, length=0.50, sleeve=1.0, ease=0.009, flare=0.085, collar="stand", collar_color=BLACK,
            neck=0.033, frill=False, sash_color=BLACK)
    coll = f.coll
    # しわを彫り、隠れる部分を整える
    wrinkle(f, coll)
    T.clear_under(f, list(coll.objects))
    # 袖 → 詰め襟 → エプロン → 丸襟 → 裾 → 足もと
    puffs(f, m)
    stand_collar(f, coll, m)
    apron(f, coll, m)
    collar(f, coll, m)
    hem_trim(f, coll, m)
    legwear(f, coll)


# {
#   "責務": {"stripe_socks": "靴下に横じまを付ける"},
#   "処理": ["一定間隔で面を割る", "1つおきに濃い色を割り当てる"],
#   "引数": {"f": "衣装作成の文脈 (outfits.Ctx)", "coll": "衣装のコレクション", "dark": "縞のマテリアル"},
#   "戻り値": []
# }
def stripe_socks(f, coll, dark):
    top, h = f.z(0.70) - 0.022, 0.036
    for o in [o for o in coll.objects if o.get("part", "").startswith("socks")]:
        # 元の材質の後ろに濃い色を足す
        o.data.materials.append(dark)                        # 2: 輪郭線の後ろに足す
        idx = len(o.data.materials) - 1
        bm = bmesh.new()
        bm.from_mesh(o.data)
        # 3.6cm 刻みで面を切る
        for k in range(20):
            z = top - h * k
            bmesh.ops.bisect_plane(bm, geom=list(bm.faces) + list(bm.edges) + list(bm.verts),
                                   plane_co=(0, 0, z), plane_no=(0, 0, 1))
        # 1 段おきに濃い色を割り当てる (足先は除く)
        for x in bm.faces:
            z = x.calc_center_median().z
            if z < top and int((top - z) / h) % 2 == 0 and z > f.z(0.12):
                x.material_index = idx
        bm.to_mesh(o.data)
        bm.free()


# {
#   "責務": { "build": "黒ワンピースとエプロン一式を組み立てる" },
#   "処理": ["部品作りで使う補助モジュールを受け取る", "部位ごとの関数を順に呼ぶ"],
#   "引数": { "f": "衣装作成の文脈 (outfits.Ctx)" },
#   "戻り値": {}
# }
def build(f):
    global V
    V = f.V                                             # 材質や部品を作る補助モジュール
    build_dress(f)
