# ===== このファイルの地図 =====
# 作る物: 白ブラウス (半袖)、青灰スカート、靴下、ローファー、しわと縫い目、ボタン、腰帯とベルト通し、細い紺のタイ
# 呼ばれる順:
#   build → build_outfit
#     make_base_clothes → paint_clothes → shape_sleeves → shape_bodice (→ bodice_fold)
#     → shape_skirt (→ skirt_fold) → trim_tools → add_bodice_seams → add_buttons
#     → add_waistband → add_belt_loops → add_skirt_seams → add_necktie (→ add_tie_tails, adopt_tie)
# 関数の役割:
#   strip / shaded / subdivide / crease / paint_folds / bvh … 共通の道具
#   make_base_clothes / paint_clothes … 型で服を作って色を塗る
#   shape_* / *_fold … しわとひだ
#   add_* … 縫い目や小物
# V は build で f.V を入れる補助モジュール。maid_hair からは頭の骨の名前だけを使う

# 衣装の型: 白ブラウスと青灰スカート。outfits.py が読み込んで build(f) を呼ぶ。
"""白ブラウスと青灰スカート、紺のタイ。"""
import math
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import outfit_templates as T
import outfit_decor as D
import maid_hair as mh

# ===== 色と共通の値 =====
V = None                                          # build で f.V (vr_maid) を入れる
NAME = "白ブラウスと青灰スカート"
ORDER = 5                                        # 一覧に並べる順
HEAD = mh.HEAD_BONE
# 服の色 (0〜255)
WHITE = (244, 246, 252)
BLUEGRAY = (108, 134, 156)
BLUEGRAY_DARK = (74, 96, 120)
NAVY = (40, 46, 78)
NAVY_EDGE = (128, 170, 208)


# ===== 共通の道具 =====
# {
#   "責務": {"strip": "通過点に沿う平たいリボンの帯を作る"},
#   "処理": ["曲線を作る", "幅と波打ちを付けて面を張る", "末端に切り込みを入れる"],
#   "引数": {"name": "名前", "pts": "通る点の列", "widths": "幅の列", "m": "材質", "normal": "表を向ける方向", "arm": "アーマチュア", "group": "追従させる骨", "line": "輪郭線の太さ", "fold": "波打ちの深さ"},
#   "戻り値": {"ob": "帯のオブジェクト"}
# }
def strip(name, pts, widths, m, normal, arm, group=HEAD, line=0.0006, fold=0.0022):
    """平たいリボンの帯。pts を通り、normal の側を表にする。"""
    # 通過点をなめらかな曲線にする
    path = V.bez([Vector(p) for p in pts], 10)
    n = len(path)
    verts = []
    # 点ごとに、進む向き d、幅の向き side、表の向き front を決める
    for i, p in enumerate(path):
        t = i / (n - 1)
        d = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = d.cross(Vector(normal)).normalized()
        front = side.cross(d).normalized()
        if front.dot(Vector(normal)) < 0:
            front = -front
        # widths を線の長さに沿って補間した幅にする
        w = float(np.interp(t, np.linspace(0, 1, len(widths)), widths))
        # 幅方向に 5 点。最後の段は中央を引っ込めて先を V に切り、帯は少し波打たせる
        for j in range(5):
            q = j / 4 * 2 - 1
            notch = d * (-w * 0.45 * (1 - abs(q))) if i == n - 1 else Vector()
            verts.append(p + side * (q * w / 2) + front * (fold * math.cos(q * math.pi) * math.sin(t * 9 + 1))
                         + notch)
    return V.mesh_obj(name, verts, V.grid_faces(n, 5), m, group=group, arm=arm, line=line)


# ---------------------------------------------------------------- 服
# {
#   "責務": {"shaded": "服の材質を複製して影の塗り分けを足す"},
#   "処理": ["属性 fold の濃さで影色を掛ける段を挿入する"],
#   "引数": {"ob": "服のオブジェクト"},
#   "戻り値": []
# }
def shaded(ob):
    """型が塗った材質の複製に、頂点の属性 fold (0..1) の所を影色にする段を足す。"""
    # 今の材質の色を作っている接続元 src を調べる
    m = ob.data.materials[0].copy()
    nt = m.node_tree
    em = next(x for x in nt.nodes if x.type == "EMISSION")
    src = em.inputs["Color"].links[0].from_socket
    # 属性 fold を読み、その強さの分だけ影色を掛け合わせて、元の色の代わりにつなぐ
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "fold"
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    nt.links.new(at.outputs["Fac"], mul.inputs[0])
    nt.links.new(src, mul.inputs[6])
    mul.inputs[7].default_value = (*V.lin((188, 196, 224)), 1)
    nt.links.new(mul.outputs[2], em.inputs["Color"])
    ob.data.materials[0] = m


# {
#   "責務": {"subdivide": "メッシュを1段細分化する"},
#   "処理": ["ウェイト層を保ったまま辺を分割する"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": []
# }
def subdivide(ob):
    # 骨の重みの層を保ったまま、辺を 1 回分割する
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.layers.deform.verify()
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"crease": "線分に沿う細いしわの深さを求める"},
#   "処理": ["線分上の位置と距離を測る", "両端と幅方向を弱める"],
#   "引数": {"a": "点の横座標", "b": "点の縦座標", "p0": "線の始点", "p1": "線の終点", "width": "しわの幅"},
#   "戻り値": {"depth": "0〜1 の深さ"}
# }
def crease(a, b, p0, p1, width):
    """(a, b) 平面の線分 p0-p1 に沿う、両端が消える細い谷。a, b は同じ長さの単位。"""
    # t は線分に沿う位置 (0〜1)。線分の外は 0
    ax, ay = p1[0] - p0[0], p1[1] - p0[1]
    t = ((a - p0[0]) * ax + (b - p0[1]) * ay) / (ax * ax + ay * ay)
    if not 0 < t < 1:
        return 0.0
    # 線からの距離 d が width 以内ほど深く、両端へ行くほど消える
    d = abs((a - p0[0]) * ay - (b - p0[1]) * ax) / math.hypot(ax, ay)
    return math.sin(t * math.pi) ** 0.7 * max(0.0, 1 - (d / width) ** 2)


# {
#   "責務": {"paint_folds": "しわの変形と影の濃さをメッシュに適用する"},
#   "処理": ["頂点ごとに関数を評価する", "頂点を動かして属性 fold に書く"],
#   "引数": {"ob": "対象オブジェクト", "fn": "頂点座標から (影の濃さ, 移動量) を返す関数"},
#   "戻り値": []
# }
def paint_folds(ob, fn):
    """fn(頂点座標) -> (影の濃さ 0..1, 移動ベクトル)"""
    me = ob.data
    # 全頂点の結果を先に計算してから動かし、影の濃さは属性 fold に書く
    res = [fn(v.co.copy()) for v in me.vertices]
    for v, (_, d) in zip(me.vertices, res):
        v.co += d
    at = me.attributes.get("fold") or me.attributes.new("fold", "FLOAT", "POINT")
    at.data.foreach_set("value", [min(1.0, max(0.0, s)) for s, _ in res])
    me.update()


# {
#   "責務": {"bvh": "複数オブジェクトをまとめた探索木を作る"},
#   "処理": ["頂点と面を連結する"],
#   "引数": {"obs": "オブジェクトの列"},
#   "戻り値": {"tree": "BVHTree"}
# }
def bvh(obs):
    vs, ps = [], []
    # 複数の頂点と面を、番号をずらしながら 1 つにまとめる
    for o in obs:
        b = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        ps += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(vs, ps)


# ===== 型で服を作る =====
# {
#   "責務": {"make_base_clothes": "型から上衣・スカート・靴下・靴を作る"},
#   "処理": ["各型を呼ぶ", "作った部品を取り出す"],
#   "引数": {"f": "服の作成コンテキスト"},
#   "戻り値": {"body": "身頃", "skirt": "スカート", "tier": "重ね", "sleeves": "袖"}
# }
def make_base_clothes(f):
    T.top(f, WHITE, hem_z=1.0, sleeve=0.40, ease=0.008, collar="shirt", neck=0.040, drape=0.75,
          collar_color=(236, 240, 250), sleeve_loose=0.008)
    T.skirt(f, BLUEGRAY, length=0.505, waist_z=1.075, ease=0.017, flare=0.068)
    T.socks(f, (248, 249, 253), top_z=0.27, band=(214, 222, 240))
    T.shoes(f, color=(58, 48, 66), sole_color=(38, 32, 46), style="loafer", accent=(84, 72, 94), gloss=0.7)
    # 作った部品を名前の後ろの部分で引けるようにする
    obs = {o.name.split("white_", 1)[-1]: o for o in f.coll.objects}
    body, skirt, tier = obs["top_body"], obs["skirt"], obs["skirt_tier"]
    sleeves = [o for o in f.coll.objects if o.get("part", "").startswith("sleeve")]
    return body, skirt, tier, sleeves


# ===== 色を塗る =====
# {
#   "責務": {"paint_clothes": "身頃・袖・スカートに布の材質を塗る"},
#   "処理": ["縫い線や帯の描き込みを指定して塗る"],
#   "引数": {"f": "服の作成コンテキスト", "body": "体または身頃のオブジェクト", "skirt": "スカート本体", "tier": "スカートの重ね", "sleeves": "袖のオブジェクトの列"},
#   "戻り値": []
# }
def paint_clothes(f, body, skirt, tier, sleeves):
    # {
    #   "責務": {"paint_cloth": "服1点に布の材質を塗る"},
    #   "処理": ["指定の描き込みで材質を作って割り当てる"],
    #   "引数": {"o": "対象オブジェクト", "color": "地の色", "ops": "描き込みの指定列", "size": "テクスチャの大きさ"},
    #   "戻り値": []
    # }
    def paint_cloth(o, color, ops, size=(1024, 512)):
        o.data.materials[0] = f.cloth(color, ops, size=size)

    # 布の描き込み
    st = T.shade_of(WHITE, 1.3)
    # st は縫い目の色、soft は下から上への薄い影
    soft = ("grad", 0.55, 0.0, T.shade_of(WHITE), 0.28)
    paint_cloth(body, WHITE, [soft, ("vline", 0.25, 0.0016, st, True), ("vline", 0.75, 0.0016, st, True)])
    for o in sleeves:
        paint_cloth(o, WHITE, [("grad", 0.45, 1.0, T.shade_of(WHITE), 0.25), ("vline", 0.75, 0.002, st, True),
                               ("hline", 0.93, 0.008, st, 60)], (512, 512))
    for o, extra in ((skirt, []), (tier, [("hline", 0.90, 0.008, T.light_of(BLUEGRAY, 0.6), 150)])):
        paint_cloth(o, BLUEGRAY, extra)


# ===== 半袖の形 =====
# {
#   "責務": {"shape_sleeves": "半袖を袖口へ広がる形にしてしわを付ける"},
#   "処理": ["細分化して断面を広げる", "影の段を足してしわを適用する"],
#   "引数": {"f": "服の作成コンテキスト", "sleeves": "袖のオブジェクトの列"},
#   "戻り値": []
# }
def shape_sleeves(f, sleeves):
    # x0 はふくらみ始め、x1 は袖の先。ax_z は腕の軸の高さ
    x0, x1 = f.x(0.14), max(v.co.x for o in sleeves for v in o.data.vertices)
    ax_z = f.z(1.378) - 0.006
    for o in sleeves:
        subdivide(o)
        # 先ほど太くし、少し下げる
        for v in o.data.vertices:
            t = min(max((abs(v.co.x) - x0) / (x1 - x0), 0), 1)
            k = 1 + 0.30 * t ** 1.4
            v.co.y = f.arm_y + (v.co.y - f.arm_y) * k
            v.co.z = ax_z + (v.co.z - ax_z) * k - 0.006 * t
        shaded(o)

        # {
        #   "責務": {"sfold": "袖のしわを頂点ごとに計算する"},
        #   "処理": ["腕の軸まわりの展開座標でしわの線を評価する", "外向きの移動量にする"],
        #   "引数": {"p": "頂点座標", "s": "袖の左右"},
        #   "戻り値": {"shade": "影の濃さ", "move": "移動量"}
        # }
        def sfold(p, s=1 if o.get("part").endswith("R") else -1):
            a = math.atan2(p.z - ax_z, p.y - f.arm_y)
            x, u = abs(p.x), a * 0.04
            # 4 本の斜めの線分に沿うしわを足し、その深さだけ内へ凹ませる
            d = sum(crease(u, x, (a0 * 0.04, x0 - 0.02), (a1 * 0.04, x1 - 0.02), w)
                    for a0, a1, w in ((1.3, 0.4, 0.008), (2.2, 2.8, 0.007), (-0.3, -1.3, 0.008),
                                      (-2.0, -2.5, 0.006)))
            rad = Vector((0, p.y - f.arm_y, p.z - ax_z)).normalized()
            return d, rad * (-0.003 * d)

        paint_folds(o, sfold)


# ===== 身頃のしわ =====
# {
#   "責務": {"bodice_fold": "身頃のしわとウエストのたるみを計算する"},
#   "処理": ["しわの線を評価する", "ウエスト上をふくらませる"],
#   "引数": {"f": "服の作成コンテキスト", "p": "頂点座標", "cy": "胴の中心の前後位置", "zw": "ウエストの高さ"},
#   "戻り値": {"shade": "影の濃さ", "move": "移動量"}
# }
def bodice_fold(f, p, cy, zw):
    th = math.atan2(p.x, p.y - cy)
    u = th * 0.11
    lines = (  # (u, z) の線分。u は中心からの周の長さ
        (0.012, 1.10, 0.040, 1.165), (-0.014, 1.095, -0.050, 1.15), (0.065, 1.085, 0.082, 1.16),
        (-0.070, 1.09, -0.092, 1.175), 
        (0.150, 1.10, 0.175, 1.20), (-0.150, 1.11, -0.170, 1.21), (0.230, 1.08, 0.245, 1.15),
        (-0.235, 1.085, -0.250, 1.16), (0.305, 1.10, 0.270, 1.18), (-0.300, 1.095, -0.268, 1.19),
        )
    d = sum(crease(u, p.z, (a, f.z(b)), (c, f.z(e)), 0.0065) for a, b, c, e in lines)
    # d はしわの深さ、puff はウエストのすぐ上のたるみ
    puff = math.exp(-((p.z - zw - 0.022) / 0.018) ** 2) * (0.004 + 0.002 * math.sin(th * 13))
    rad = Vector((p.x, p.y - cy, 0)).normalized()
    return d * 0.9, rad * (puff - 0.0028 * d) if p.z < f.z(1.3) else Vector()


# {
#   "責務": {"shape_bodice": "身頃にしわを付ける"},
#   "処理": ["細分化して影の段を足す", "しわを適用する"],
#   "引数": {"f": "服の作成コンテキスト", "body": "体または身頃のオブジェクト"},
#   "戻り値": {"cy": "胴の中心", "zw": "ウエストの高さ"}
# }
def shape_bodice(f, body):
    subdivide(body)
    shaded(body)
    cy, zw = f.cy, f.z(1.075)

    # {
    #   "責務": {"bfold": "身頃のしわ関数に基準位置を渡す"},
    #   "処理": ["bodice_fold を呼ぶ"],
    #   "引数": {"p": "頂点座標"},
    #   "戻り値": {"fold": "(影の濃さ, 移動量)"}
    # }
    def bfold(p):
        return bodice_fold(f, p, cy, zw)

    paint_folds(body, bfold)
    return cy, zw


# ===== スカートのひだ =====
# {
#   "責務": {"skirt_fold": "スカートのひだと寄せじわを計算する"},
#   "処理": ["各ひだの波と影を足し合わせる", "ウエスト際に寄せじわを足す"],
#   "引数": {"p": "頂点座標", "folds": "ひだの (角度, 強さ, 開始) の列", "top_z": "スカート上端の高さ", "bot": "スカート裾の高さ", "cy": "胴の中心の前後位置"},
#   "戻り値": {"shade": "影の濃さ", "move": "移動量"}
# }
def skirt_fold(p, folds, top_z, bot, cy):
    t = min(max((top_z - p.z) / (top_z - bot), 0), 1)
    th = math.atan2(p.x, p.y - cy)
    wave, shade = 0.0, 0.0
    # (中心の角度, 強さ, 始まる位置) ごとに、山と谷の組を作る
    for c, k, start in folds:
        d = (th - c + math.pi) % (2 * math.pi) - math.pi
        grow = min(max((t - start) * 1.8, 0), 1)
        wave += k * grow * (math.exp(-((d - 0.10) / 0.10) ** 2) - math.exp(-((d + 0.02) / 0.07) ** 2))
        if 0 > d + 0.02 > -0.12 or abs(d + 0.02) < 0.05:
            shade = max(shade, k * grow)
        if t < 0.2:                               # ウエストの寄せじわ
            shade = max(shade, max(0, 1 - ((d - 0.2) / 0.035) ** 2) * (0.2 - t) * 4 * (t > 0.06))
    # 角度の波を、下の段ほど大きく外へ動かす
    rad = Vector((p.x, p.y - cy, 0)).normalized()
    return shade * 0.95, rad * (wave * (0.004 + 0.011 * t))


# {
#   "責務": {"shape_skirt": "スカートに大きなひだを付ける"},
#   "処理": ["ひだの位置を乱数で決める", "本体と重ねに適用する"],
#   "引数": {"f": "服の作成コンテキスト", "skirt": "スカート本体", "tier": "スカートの重ね", "cy": "胴の中心の前後位置"},
#   "戻り値": {"bot": "裾の高さ"}
# }
def shape_skirt(f, skirt, tier, cy):
    # 乱数の種を固定して、15 本のふぞろいなひだを決める
    rnd = random.Random(8)
    folds = [(-math.pi + 2 * math.pi * (i + rnd.uniform(-0.2, 0.2)) / 15, rnd.uniform(0.55, 1.0),
              rnd.uniform(0.0, 0.22)) for i in range(15)]
    top_z, bot = f.z(1.075), f.z(1.075 - 0.505)
    for o in (skirt, tier):
        subdivide(o)
        shaded(o)

        # {
        #   "責務": {"kfold": "ひだ関数に寸法を渡す"},
        #   "処理": ["skirt_fold を呼ぶ"],
        #   "引数": {"p": "頂点座標"},
        #   "戻り値": {"fold": "(影の濃さ, 移動量)"}
        # }
        def kfold(p):
            return skirt_fold(p, folds, top_z, bot, cy)

        paint_folds(o, kfold)
    return bot


# ===== 縫い目と帯の道具 =====
# {
#   "責務": {"trim_tools": "縫い目などを服の表面に沿わせる関数の組を作る"},
#   "処理": ["点取り・管作り・1周の関数を定義する"],
#   "引数": {"f": "服の作成コンテキスト", "cy": "胴の中心の前後位置"},
#   "戻り値": {"cast": "点を返す関数", "line": "管を作る関数", "ring": "1周の点列を返す関数"}
# }
def trim_tools(f, cy):
    # {
    #   "責務": {"cast": "光線を当てて表面から浮かせた点を返す"},
    #   "処理": ["当たらなければ None にする"],
    #   "引数": {"tree": "探索木", "origin": "始点", "d": "向き", "gap": "浮かせる量"},
    #   "戻り値": {"point": "点または None"}
    # }
    def cast(tree, origin, d, gap):
        h = tree.ray_cast(origin, d)
        return None if h[0] is None else h[0] - d * gap

    # {
    #   "責務": {"line": "表面の点列に沿う管を作る"},
    #   "処理": ["当たらなかった点を除く", "3点以上なら管を作る"],
    #   "引数": {"name": "名前", "pts": "点の列", "r": "太さ", "m": "材質", "weights": "骨の重みの指定", "closed": "輪にするか", "part": "服の部位名", "hang": "垂れとして扱うか"},
    #   "戻り値": []
    # }
    def line(name, pts, r, m, weights="torso", closed=False, part="trim", hang=False):
        pts = [p for p in pts if p is not None]
        if len(pts) > 2:
            f.tube(name, pts, r, m, weights, closed=closed, seg=6, line=0, part=part, hang=hang)

    # {
    #   "責務": {"ring": "指定の高さで服を1周する点列を取る"},
    #   "処理": ["外側から中心へ光線を当てる"],
    #   "引数": {"tree": "探索木", "z": "高さ", "gap": "浮かせる量", "n": "分割数"},
    #   "戻り値": {"out": "点の列"}
    # }
    def ring(tree, z, gap, n=96):
        out = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            out.append(cast(tree, Vector((0, cy, z)) + d * 0.5, -d, gap))
        return out
    return cast, line, ring


# ===== 縫い目とボタン =====
# {
#   "責務": {"add_bodice_seams": "身頃の縫い目を作る"},
#   "処理": ["脇・肩・袖付けの線を引く"],
#   "引数": {"f": "服の作成コンテキスト", "tb": "身頃の探索木", "ts": "左右の袖の探索木", "seam": "白の縫い目の材質", "zw": "ウエストの高さ", "cy": "胴の中心の前後位置", "cast": "表面の点を返す関数", "line": "縫い目の管を作る関数"},
#   "戻り値": []
# }
def add_bodice_seams(f, tb, ts, seam, zw, cy, cast, line):
    for s in (1, -1):
        # 左右の脇の縫い目と肩の縫い目
        line("sideseam", [cast(tb, Vector((s * 0.4, cy - 0.005, z)), Vector((-s, 0, 0)), 0.001)
                          for z in np.linspace(zw + 0.02, f.z(1.25), 16)], 0.0009, seam)
        line("shoulderseam", [cast(tb, Vector((s * x, cy - 0.008, 1.8)), Vector((0, 0, -1)), 0.001)
                              for x in np.linspace(f.x(0.055), f.x(0.115), 10)], 0.0009, seam)
        # 袖付け: 付け根の点のまわりから内へ光線を当てて、一周の点を取る
        m0 = Vector((s * (f.x(0.135)), cy, f.z(1.345)))   # 袖付け
        pts = []
        for i in range(24):
            a = math.pi * i / 23
            d = Vector((0, math.cos(a), math.sin(a)))
            pts.append(cast(ts[s], m0 + d * 0.2, -d, 0.001))
        line("armhole", pts, 0.001, seam, "torso")


# {
#   "責務": {"add_buttons": "身頃の前ボタンを作る"},
#   "処理": ["前面に沿って5個と穴を置く"],
#   "引数": {"f": "服の作成コンテキスト", "tb": "身頃の探索木", "zw": "ウエストの高さ", "cast": "表面の点を返す関数"},
#   "戻り値": []
# }
def add_buttons(f, tb, zw, cast):
    # 前の中央に 5 個。それぞれに穴を 2 つ
    for k in range(5):
        h = cast(tb, Vector((0, 0.6, zw + 0.035 + k * (f.z(1.245) - zw - 0.035) / 4)), Vector((0, -1, 0)), 0.0026)
        if h is not None:
            D._disc(f, "button", h, Vector((0, 1, 0)), 0.0055, f.mat((226, 232, 250), gloss=0.9))
            for dx in (-0.0017, 0.0017):
                D._disc(f, "hole", h + Vector((dx, 0.0033, 0)), Vector((0, 1, 0)), 0.0009, f.mat((110, 118, 156)))


# ===== 腰帯とベルト通し =====
# {
#   "責務": {"add_waistband": "腰帯とステッチを作る"},
#   "処理": ["帯の面を張る", "上下に縫い線を引く"],
#   "引数": {"f": "服の作成コンテキスト", "skirt": "スカート本体", "body": "体または身頃のオブジェクト", "ring": "服を1周する点列を返す関数", "line": "縫い目の管を作る関数"},
#   "戻り値": {"tw": "帯の探索木", "zt": "上端", "zb": "下端"}
# }
def add_waistband(f, skirt, body, ring, line):
    bm_ = f.mat((96, 120, 144))
    # (高さ, 浮き) の 3 段で帯を張る
    zt, zb = f.z(1.092), f.z(1.045)
    tree = bvh([skirt, body])
    rows = [[p for p in ring(tree, z, g)] for z, g in ((zt, 0.0045), ((zt + zb) / 2, 0.0055), (zb, 0.0055))]
    f.grid("waistband", rows, bm_, "torso", 0.0007, part="sash")
    # できた帯の表面に、上下のステッチを沿わせる
    tw = bvh([f.coll.objects[f.prefix + "_waistband"]])
    for z in (zt - 0.006, zb + 0.006):
        line("waiststitch", ring(tw, z, 0.0008), 0.0008, f.mat((158, 182, 204)), closed=True, part="sash")
    return tw, zt, zb


# {
#   "責務": {"add_belt_loops": "ベルト通しを作る"},
#   "処理": ["帯の表面に沿う短い面を6か所に張る"],
#   "引数": {"f": "服の作成コンテキスト", "tw": "腰帯の探索木", "zt": "腰帯の上端", "zb": "腰帯の下端", "cy": "胴の中心の前後位置", "cast": "表面の点を返す関数"},
#   "戻り値": []
# }
def add_belt_loops(f, tw, zt, zb, cy, cast):
    for th in (-2.6, -1.5, -0.55, 0.55, 1.5, 2.6):   # ベルト通し
        # 6 段 x 3 点の短い帯にする
        rows = []
        for z in np.linspace(zt + 0.006, zb - 0.006, 6):
            row = []
            for da in (-0.045, 0.0, 0.045):
                d = Vector((math.sin(th + da), math.cos(th + da), 0))
                row.append(cast(tw, Vector((0, cy, min(max(z, zb + 0.002), zt - 0.002))) + d * 0.5, -d, 0.004))
                row[-1].z = z
            rows.append(row)
        f.grid("loop", rows, f.mat((88, 112, 136)), "torso", 0.0007, loop=False, part="sash")


# ===== スカートの縫い目 =====
# {
#   "責務": {"add_skirt_seams": "スカートの脇と後ろの縫い目を作る"},
#   "処理": ["3方向の縦線を引く"],
#   "引数": {"f": "服の作成コンテキスト", "tk": "スカートの探索木", "kseam": "スカートの縫い目の材質", "zb": "腰帯の下端", "bot": "スカート裾の高さ", "cy": "胴の中心の前後位置", "cast": "表面の点を返す関数", "line": "縫い目の管を作る関数"},
#   "戻り値": []
# }
def add_skirt_seams(f, tk, kseam, zb, bot, cy, cast, line):
    w = lambda p: f.skirt_weights(p)
    for th in (-math.pi / 2, math.pi / 2, math.pi):  # 脇と後ろの縫い目
        d = Vector((math.sin(th), math.cos(th), 0))
        line("skirtseam", [cast(tk, Vector((0, cy, z)) + d * 0.6, -d, 0.0009)
                           for z in np.linspace(zb - 0.004, bot + 0.004, 40)],
             0.0011, kseam, w, hang=True)


# ===== タイ =====
# {
#   "責務": {"add_tie_tails": "タイの左右の垂れと縁を作る"},
#   "処理": ["服の前面に沿う点列で帯を作る"],
#   "引数": {"f": "服の作成コンテキスト", "on": "服の前面の点を返す関数", "zk": "タイの結び目の高さ", "navy": "紺の材質", "edge": "タイの縁の材質"},
#   "戻り値": []
# }
def add_tie_tails(f, on, zk, navy, edge):
    for s, ln, out in ((1, 0.205, 0.040), (-1, 0.170, 0.030)):
        # 垂れの道の前後位置を先に測り、急に奥へ引っ込まないように制限する
        ys = [on(s * out * t, zk - ln * t, 0.0085).y for t in (0, 0.25, 0.5, 0.75, 1)]
        for j in range(1, 5):
            ys[j] = max(ys[j], ys[j - 1] - 0.012)
        pts = [Vector((s * (0.004 + out * t), ys[j] + 0.001 * j, zk - ln * t))
               for j, t in enumerate((0, 0.25, 0.5, 0.75, 1))]
        # 紺の帯と、その外側の明るい縁
        strip("tie_tail", pts, [0.007, 0.010, 0.012, 0.013], navy, (0, 1, 0), f.arm, "J_Bip_C_Chest", fold=0.0008)
        strip("tie_edge", [p + Vector((s * 0.0056 + s * 0.001 * j, 0.0016, 0)) for j, p in enumerate(pts)],
              [0.0032, 0.0042], edge, (0, 1, 0), f.arm, "J_Bip_C_Chest", line=0, fold=0.0008)


# {
#   "責務": {"adopt_tie": "新しく作ったタイを服の管理下に入れる"},
#   "処理": ["コレクションに移して親子付けする", "胴の骨に結ぶ"],
#   "引数": {"f": "服の作成コンテキスト", "before": "作成前のオブジェクトの集合"},
#   "戻り値": []
# }
def adopt_tie(f, before):
    # 衣装に入れて、アーマチュアと胴の重みを付ける
    for o in set(bpy.data.objects) - before:
        f.adopt(o)
        o["part"] = "other"
        o.parent = f.arm
        if not o.modifiers.get("arm"):
            o.modifiers.new("arm", "ARMATURE").object = f.arm
        solid = o.modifiers.get("outline")
        f.bind(o, "torso")
        if solid:
            o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"add_necktie": "細い紺のタイを作る"},
#   "処理": ["結び目を作る", "垂れを作る", "服に取り込む"],
#   "引数": {"f": "服の作成コンテキスト", "cast": "表面の点を返す関数"},
#   "戻り値": []
# }
def add_necktie(f, cast):
    navy = f.mat(NAVY, gloss=0.3, shadow=(0.55, 0.55, 0.75))
    edge = f.mat(NAVY_EDGE, gloss=0.3)
    # 身頃と襟の前面に光線を当てる当たり判定を作る
    tfront = bvh([o for o in f.coll.objects if o.get("part") in ("body", "collar")])

    # {
    #   "責務": {"on": "服の前面上の点を返す"},
    #   "処理": ["前から光線を当てる", "外れたら既定の奥行きにする"],
    #   "引数": {"x": "左右の座標", "z": "高さ", "gap": "浮かせる量"},
    #   "戻り値": {"point": "点"}
    # }
    def on(x, z, gap=0.007):
        p = cast(tfront, Vector((x, 0.6, z)), Vector((0, -1, 0)), gap)
        return p if p is not None else Vector((x, 0.09, z))

    zk = f.z(1.335)
    k = on(0, zk, 0.009)
    # 結び目は V.bow で作り、垂れを足してから、まとめて衣装に取り込む
    before = set(bpy.data.objects)
    V.bow("tie", k, Vector((0, 1, 0.25)).normalized(), 0.033, navy, tail=0.0)
    add_tie_tails(f, on, zk, navy, edge)
    adopt_tie(f, before)


# ===== 組み立て =====
# {
#   "責務": {"build_outfit": "制服一式を作る"},
#   "処理": ["基本の服を作って塗る", "袖・身頃・スカートの形を整える", "縫い目・ボタン・腰帯・タイを足す"],
#   "引数": {"f": "服の作成コンテキスト"},
#   "戻り値": []
# }
def build_outfit(f):
    body, skirt, tier, sleeves = make_base_clothes(f)

    paint_clothes(f, body, skirt, tier, sleeves)

    # ---- 半袖: 袖口へ向けてまっすぐ広がる形にする
    shape_sleeves(f, sleeves)

    # ---- 身頃: 裾をスカートに入れ、ウエストの上にたるみとしわ
    cy, zw = shape_bodice(f, body)

    # ---- スカート: ふぞろいの大きなひだ
    bot = shape_skirt(f, skirt, tier, cy)

    # ---- 縫い目・帯・ボタン
    seam = f.mat((178, 186, 214))
    kseam = f.mat(BLUEGRAY_DARK)
    # 縫い目を沿わせる表面の探索木 (身頃, スカート, 左右の袖)
    tb, tk, ts = bvh([body]), bvh([skirt, tier]), {s: bvh([o for o in sleeves
                                                           if (o.data.vertices[0].co.x > 0) == (s > 0)])
                                                  for s in (1, -1)}

    cast, line, ring = trim_tools(f, cy)

    add_bodice_seams(f, tb, ts, seam, zw, cy, cast, line)
    add_buttons(f, tb, zw, cast)

    # ウエストの帯 (スカートの上端)
    # {
    #   "責務": {"band_ring": "スカートと身頃の表面を1周する点列を取る"},
    #   "処理": ["両方の探索木を作って ring を呼ぶ"],
    #   "引数": {"z": "高さ", "gap": "浮かせる量"},
    #   "戻り値": {"points": "点の列"}
    # }
    def band_ring(z, gap):
        return ring(bvh([skirt, body]), z, gap)

    tw, zt, zb = add_waistband(f, skirt, body, ring, line)
    add_belt_loops(f, tw, zt, zb, cy, cast)
    add_skirt_seams(f, tk, kseam, zb, bot, cy, cast, line)
    # ---- 細い紺のタイ
    add_necktie(f, cast)


# {
#   "責務": { "build": "白ブラウス・青灰スカート・紺タイ一式を組み立てる" },
#   "処理": ["部品作りで使う補助モジュールを受け取る", "部位ごとの関数を順に呼ぶ"],
#   "引数": { "f": "衣装作成の文脈 (outfits.Ctx)" },
#   "戻り値": {}
# }
def build(f):
    global V
    V = f.V                                             # 材質や部品を作る補助モジュール
    build_outfit(f)
