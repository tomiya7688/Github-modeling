# 服の下の下着の形と材質を作る Blender 用コード。
"""着せる処理がまだ未実装なため実装する必要あり
骨への追従とコレクションへの配置が必要。
"""
import json
import math
import os

import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# 寸法と色は、隣の _inner_wear.json で変える
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_inner_wear.json"), encoding="utf-8") as _f:
    CFG = json.load(_f)
# 設定の日本語の部品名と、Blender のオブジェクト名の対応
PARTS = {"ショーツ": "panties", "ドロワーズ": "drawers", "ブラ": "bra"}


# {
#   "責務": {"underwear_materials": "下着の材質を用意する"},
#   "処理": ["内側・外側・レース・リボン・フリルを作る"],
#   "引数": {"V": "vr_maid モジュール"},
#   "戻り値": {"m": "用途名 → 材質"}
# }
def underwear_materials(V):
    # 設定の用途 (内側・外側・レース・リボン・フリル) ごとに材質を1つ作る
    made = {}
    for use, c in CFG["材質"].items():
        # 設定の色は 0〜255 なので、トゥーン材質に渡すリニア色へ直す
        color = V.lin(tuple(c["色"]))
        if use in ("内側", "外側"):           # 本体はトゥーン、飾りは単色
            made[use] = V.toon(c["名前"], color=color, shadow=tuple(c["影"]))
        else:
            # 影の色は指定がある材質だけ渡し、無ければ V.mat の既定に任せる
            extra = {"shadow": tuple(c["影"])} if "影" in c else {}
            made[use] = V.mat(c["名前"], tuple(c["色"]), **extra)
    return made


# {
#   "責務": {"bisect": "平面でメッシュを切って縁をまっすぐにする"},
#   "処理": ["面とその辺・頂点を平面で二分する"],
#   "引数": {"bm": "BMesh", "co": "平面上の点", "no": "平面の法線", "faces": "対象の面。None なら全部"},
#   "戻り値": []
# }
def bisect(bm, co, no, faces=None):
    # 切る面が指定されていなければ全ての面を対象にする
    # bisect_plane は面・辺・頂点をまとめて渡さないと切れないので、面に属する辺と頂点も集める
    fs = list(bm.faces) if faces is None else faces
    geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)


# {
#   "責務": {"cut_underwear_shape": "肌を下着の形に切り抜く この処理は外す"},
#   "処理": ["肌以外を消す", "高さと脚ぐりの平面で切る", "範囲外を消す"],
#   "引数": {"bm": "体の複製の BMesh", "skin": "肌の材質番号", "z0": "下端の高さ", "z1": "上端の高さ", "xmax": "左右の範囲", "leg": "脚ぐりの傾き"},
#   "戻り値": []
# }
def cut_underwear_shape(bm, skin, z0, z1, xmax, leg):
    # 髪や服の材質の面は下着に要らないので、先に肌の面だけを残す
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in skin])
    # 上端と下端を水平な平面で切り、縁がギザギザにならないようにする
    bisect(bm, (0, 0, z0), (0, 0, 1))
    bisect(bm, (0, 0, z1), (0, 0, 1))
    # 脚ぐりがある場合は、中央の少し外側から斜めに上がる平面で左右それぞれを切る
    if leg:
        # sx は左右の符号。右脚の平面で左脚の面まで切らないよう、同じ側の面だけを渡す
        for sx in (1, -1):
            bisect(bm, (sx * CFG["脚ぐりの開始幅"], 0, z0), (-sx * leg, 0, 1),
                   [f for f in bm.faces if f.calc_center_median().x * sx > 0])

    # {
    #   "責務": {"outside": "面が下着の範囲外かを判定する"},
    #   "処理": ["面の中心を高さと左右の範囲と比べる"],
    #   "引数": {"f": "面"},
    #   "戻り値": {"outside": "範囲外なら True"}
    # }
    def outside(f):
        # 面の中心で内外を決める。下端は中央から離れるほど高くして脚ぐりの形にする
        c = f.calc_center_median()
        low = z0 + leg * max(abs(c.x) - CFG["脚ぐりの開始幅"], 0.0)
        return not (low <= c.z <= z1) or abs(c.x) > xmax

    # 範囲外の面を消した後、どの面にも使われない頂点も消して掃除する
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if outside(f)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])


# {
#   "責務": {"underwear_layer": "肌の帯を浮かせて下着の1枚を作る"},
#   "処理": ["体を複製する", "形に切って法線方向へ浮かせる", "材質を付ける"],
#   "引数": {"body": "体", "name": "名前", "z0": "下端の高さ", "z1": "上端の高さ", "xmax": "左右の範囲", "thick": "肌からの浮き", "material": "材質", "leg": "脚ぐりの傾き"},
#   "戻り値": {"ob": "下着のオブジェクト (未配置)"}
# }
def underwear_layer(body, name, z0, z1, xmax, thick, material, leg=0.0):
    """肌のうち z0..z1 の帯を浮かせる。leg: 脚ぐりの切り上がり (中央から外へ上がる傾き)。"""
    # 体の材質のうち肌の番号を調べる (体の部品には服の材質も混ざっている)
    skin = {i for i, m in enumerate(body.data.materials) if CFG["肌の材質名"] in m.name}
    # 元の体を変えないように、オブジェクトとメッシュの両方を複製する
    ob = body.copy()
    ob.data = body.data.copy()
    ob.name = name
    # 体の複製なので骨のウェイトとアーマチュアは引き継ぐ。ほかのモディファイアは外す
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    # 頂点を直接編集するために BMesh へ読み込み、下着の形に切る
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    cut_underwear_shape(bm, skin, z0, z1, xmax, leg)
    # 切った後の形で法線を計算し直し、法線の向きに浮かせて肌との重なりを防ぐ
    # 動かすと法線が変わるので、先に全頂点の法線を控えてから動かす
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * thick
    # 結果をメッシュへ書き戻して BMesh を解放する
    bm.to_mesh(ob.data)
    bm.free()
    # 肌の材質を捨てて下着の材質1つにし、全ての面をそれに割り当てる
    ob.data.materials.clear()
    ob.data.materials.append(material)
    for p in ob.data.polygons:
        p.material_index = 0
    print("UNDERWEAR", name, len(ob.data.polygons), "faces")
    return ob


# {
#   "責務": {"created_since": "指定時点より後にできたオブジェクトを返す"},
#   "処理": ["差分を名前順にする"],
#   "引数": {"before": "作る前のオブジェクト集合"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def created_since(before):
    """before より後にできたオブジェクトを名前順で返す。"""
    # 集合の順番は毎回変わるので、名前順にして結果を同じにする
    return sorted(set(bpy.data.objects) - before, key=lambda o: o.name)


# {
#   "責務": {"underwear_trim": "指定の高さの縁にレースを作る"},
#   "処理": ["縁の頂点を一周の順に並べて管を作る"],
#   "引数": {"V": "vr_maid モジュール", "ob": "下着", "z": "縁の高さ", "material": "材質", "side": "片脚だけなら 1 か -1、0 は全周"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def underwear_trim(V, ob, z, material, side=0):
    c_ = CFG["レース"]
    # 指定の高さの近くにある頂点を縁とみなす (side があれば片脚の側だけ)
    ring = [v.co for v in ob.data.vertices if abs(v.co.z - z) < c_["縁を拾う幅"] and (not side or v.co.x * side > 0)]
    # 頂点が少なすぎると輪にならないので何も作らない
    if len(ring) < c_["最少点数"]:
        return []
    # 縁の中心から見た角度の順に並べて、一周する道筋にする
    c = sum(ring, Vector()) / len(ring)
    ring = sorted(ring, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
    # 管を作る関数はオブジェクトを返さないので、作る前後の差分で拾う
    # 最後に始点をもう一度足して輪を閉じる
    before = set(bpy.data.objects)
    V.tube(ob.name + "_lace", [p.copy() for p in ring] + [ring[0].copy()], c_["太さ"], material, seg=c_["分割"], cap=False, line=0)
    return created_since(before)


# {
#   "責務": {"lay_on": "下着の飾りを下着の表面に沿わせ、浮きをなくす"},
#   "処理": ["下着の面の探索木を作る", "飾りの各頂点の正面方向の面を調べる", "奥行きを薄くして面の 0.1mm 上へ移す"],
#   "引数": {"objs": "飾りのオブジェクト一覧", "ob": "飾りを乗せる下着"},
#   "戻り値": {"objs": "渡した飾りの一覧"}
# }
def lay_on(objs, ob):
    # 下着の表面を光線で調べられるように、面の探索木を作る
    tree = BVHTree.FromPolygons([ob.matrix_world @ v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    for o in objs:
        if o.type != "MESH" or not o.data.vertices:
            continue
        # 頂点はオブジェクト座標なので、ワールド座標で計算してから元の座標へ戻す
        # back は飾りの一番奥の位置。ここからの距離を奥行きとして使う
        inv = o.matrix_world.inverted()
        pts = [o.matrix_world @ v.co for v in o.data.vertices]
        back = min(p.y for p in pts)
        for v, p in zip(o.data.vertices, pts):
            # 正面 (+Y) の少し手前から後ろ向きに光線を当て、下着の表面の位置を調べる
            hit = tree.ray_cast(Vector((p.x, p.y + CFG["飾りの沿わせ方"]["光線の開始"], p.z)), Vector((0, -1, 0)), CFG["飾りの沿わせ方"]["光線の長さ"])[0]
            if hit is not None:
                # 立体感は元の奥行きの 1 割だけ残す
                v.co = inv @ Vector((p.x, hit.y + CFG["飾りの沿わせ方"]["浮き"] + (p.y - back) * CFG["飾りの沿わせ方"]["残す奥行き"], p.z))
    return objs


# {
#   "責務": {"underwear_ribbon": "下着の正面中央のリボンを作る"},
#   "処理": ["正面の奥行きを調べてリボンを作る"],
#   "引数": {"V": "vr_maid モジュール", "name": "名前", "ob": "付ける下着", "z": "高さ", "size": "大きさ", "material": "材質"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def underwear_ribbon(V, name, ob, z, size, material):
    c = CFG["リボン"]
    # 中央付近で指定の高さにある頂点から、下着の一番手前の位置を調べる
    w = c["中央を拾う幅"]
    near = [v.co for v in ob.data.vertices if abs(v.co.x) < w and abs(v.co.z - z) < w]
    if not near:
        return []
    y = max(co.y for co in near)
    # リボンを下着の少し手前に作り、位置が確定してから表面に沿わせる
    before = set(bpy.data.objects)
    V.bow(name, Vector((0, y + c["浮き"], z)), Vector(c["向き"]), size, material, tail=c["垂れの長さ"])
    bpy.context.view_layer.update()
    return lay_on(created_since(before), ob)


# {
#   "責務": {"bra_straps": "左右の肩ひもを肌に沿う形で作る"},
#   "処理": ["前・肩の上・後ろから光線を当てて帯を作る"],
#   "引数": {"V": "vr_maid モジュール", "tree": "肌の判定", "material": "材質", "name": "名前の接頭辞", "z": "身頃の上端の高さ", "x": "左右の位置", "gap": "肌からの浮き", "w": "半分の幅"},
#   "戻り値": {"straps": "肩ひもの一覧"}
# }
def bra_straps(V, tree, material, name, z, x, gap, w=CFG["肩ひも"]["半分の幅"]):
    """前身頃の上端 → 肩 → 後ろ身頃の上端。肌に光線を当てて沿わせる。"""
    c = CFG["肩ひも"]
    # {
    #   "責務": {"hit": "肌の手前の点を返す"},
    #   "処理": ["光線を当てて当たった点を浮かせる"],
    #   "引数": {"origin": "始点", "d": "向き"},
    #   "戻り値": {"point": "座標。当たらなければ None"}
    # }
    def hit(origin, d):
        h = tree.ray_cast(origin, d)
        # 体を外れた光線が脚や足に当たると肩ひもが下まで伸びるので、身頃より下の点は捨てる
        return None if h[0] is None or h[0].z < z - c["下側の許容"] else h[0] - d * gap

    straps = []
    # n は縦の分割数、top_z は肩の高さ、reach は光線を出す前後の距離
    n, top_z, reach = c["分割数"], c["肩の高さ"], c["前後の光線の距離"]
    # 左右それぞれ、前 → 肩の上 → 後ろの順に点を拾うと1本の帯の順番になる
    for sx in (1, -1):
        front = [hit(Vector((sx * x, reach, z + (top_z - z) * t / n)), Vector((0, -1, 0))) for t in range(n + 1)]
        top = [hit(Vector((sx * x, y, c["上の光線の高さ"])), Vector((0, 0, -1))) for y in c["肩の上の奥行き"]]   # 頭に当てない高さから
        back = [hit(Vector((sx * x, -reach, z + (top_z - z) * t / n)), Vector((0, 1, 0))) for t in range(n, -1, -1)]
        # 当たらなかった点を除き、各点を左右に広げて幅のある帯の頂点にする
        pts = [p for p in front + top + back if p is not None]
        verts = [p + Vector((dx, 0, 0)) for p in pts for dx in (-w, w)]
        straps.append(V.mesh_obj(name + "_strap", verts, V.grid_faces(len(pts), 2), material, line=0))
    return straps


# {
#   "責務": {"drawers_hem": "ドロワーズの裾のフリルと縁を作る"},
#   "処理": ["脚ごとに裾を一周させて付ける"],
#   "引数": {"V": "vr_maid モジュール", "drawers": "ドロワーズ", "frill_m": "フリルの材質", "lace": "縁の材質"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def drawers_hem(V, drawers, frill_m, lace):
    # ドロワーズの裾: 脚ごとのフリルと水色の縁
    trim, hem = CFG["レース"], CFG["裾"]
    z = CFG["本体"]["ドロワーズ"]["下端"]
    made = []
    # 左右の脚を別々に処理する (side は x の符号)
    for side in (1, -1):
        # 裾の高さにある、その脚の側の頂点を集める
        ring = [v.co.copy() for v in drawers.data.vertices if abs(v.co.z - z) < trim["縁を拾う幅"] and v.co.x * side > 0]
        if len(ring) < trim["最少点数"]:
            continue
        # 脚の中心から見た角度の順に並べ、始点を足して輪を閉じる
        c = sum(ring, Vector()) / len(ring)
        ring.sort(key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        ring.append(ring[0].copy())
        # フリルが広がる向きは、脚の中心から外への水平方向
        out = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in ring]
        # 作った部品は前後の差分で拾う
        before = set(bpy.data.objects)
        V.frill("drawers_frill", ring, [Vector((0, 0, -1))] * len(ring), out, hem["フリルの幅"], hem["ひだの数"], hem["波の高さ"], frill_m)
        V.tube("drawers_hem", ring, hem["縁の太さ"], lace, seg=hem["分割"], cap=False, line=0)
        made += created_since(before)
    return made


# {
#   "責務": {"layer_from_config": "設定の寸法で下着の本体を1枚作る"},
#   "処理": ["設定を読んで帯を作る"],
#   "引数": {"body": "体", "name": "設定の本体の名前", "m": "材質の辞書"},
#   "戻り値": {"ob": "下着の本体"}
# }
def layer_from_config(body, name, m):
    # 設定の寸法を underwear_layer の引数に当てはめる。オブジェクト名は英語の部品名にする
    c = CFG["本体"][name]
    return underwear_layer(body, PARTS[name], c["下端"], c["上端"], c["幅"], c["浮き"], m[c["材質"]], leg=c["脚ぐり"])


# {
#   "責務": {"make_panties": "ショーツの本体を作る"},
#   "処理": ["脚ぐりのある帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ショーツ"}
# }
def make_panties(body, m):
    return layer_from_config(body, "ショーツ", m)


# {
#   "責務": {"make_drawers": "ドロワーズの本体を作る"},
#   "処理": ["肌から大きく浮かせた帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ドロワーズ"}
# }
def make_drawers(body, m):
    # 体に沿う形。大きくふくらませるとスカートの腰まわりが太って見える
    return layer_from_config(body, "ドロワーズ", m)


# {
#   "責務": {"make_bra": "ブラの本体を作る"},
#   "処理": ["胸の高さの帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ブラ"}
# }
def make_bra(body, m):
    return layer_from_config(body, "ブラ", m)


# {
#   "責務": {"make_laces": "下着の縁のレースを作る"},
#   "処理": ["ドロワーズの上端とブラの上下に付ける"],
#   "引数": {"V": "vr_maid モジュール", "drawers": "ドロワーズ", "bra": "ブラ", "m": "材質の辞書"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def make_laces(V, drawers, bra, m):
    # どの部品のどの縁に付けるかは設定の「付ける縁」で決める
    layers = {"ドロワーズ": drawers, "ブラ": bra}
    made = []
    for name, edge in CFG["レース"]["付ける縁"]:
        made += underwear_trim(V, layers[name], CFG["本体"][name][edge], m["レース"])
    return made


# {
#   "責務": {"make_bra_straps": "ブラの肩ひもを作る"},
#   "処理": ["肌の判定を作って左右に作る"],
#   "引数": {"V": "vr_maid モジュール", "body": "体のメッシュ", "m": "材質の辞書"},
#   "戻り値": {"straps": "肩ひもの一覧"}
# }
def make_bra_straps(V, body, m):
    c = CFG["肩ひも"]
    # 肩ひもは肌に沿わせるので、胴の肌の面だけで判定を作る (幅を絞って腕を除く)
    skin = {i for i, mm in enumerate(body.data.materials) if CFG["肌の材質名"] in mm.name}
    tree = V.bvh_of(body, pred=lambda p: abs(p.x) < c["肌を探す幅"], mats=skin)
    return bra_straps(V, tree, m[c["材質"]], "bra", c["身頃の上端"], c["左右の位置"], c["浮き"], c["半分の幅"])


# {
#   "責務": {"make_ribbons": "3枚の下着のリボンを作る"},
#   "処理": ["ブラ・ショーツ・ドロワーズの順に作る"],
#   "引数": {"V": "vr_maid モジュール", "panties": "ショーツ", "drawers": "ドロワーズ", "bra": "ブラ", "m": "材質の辞書"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def make_ribbons(V, panties, drawers, bra, m):
    # 設定の順番で作る。順番が変わるとオブジェクト名の連番が変わる
    layers = {"ブラ": bra, "ショーツ": panties, "ドロワーズ": drawers}
    made = []
    for name, c in CFG["リボン"]["順番"].items():
        made += underwear_ribbon(V, PARTS[name] + "_bow", layers[name], c["高さ"], c["大きさ"], m[CFG["リボン"]["材質"]])
    return made


# {
#   "責務": {"make_underwear": "下着一式の見た目を作る"},
#   "処理": ["材質と3枚の本体を作る", "レース・肩ひも・リボン・裾飾りを作る"],
#   "引数": {"V": "vr_maid モジュール", "body": "体のメッシュ"},
#   "戻り値": {"pieces": "(オブジェクト, 骨名または None) の一覧"}
# }
def make_underwear(V, body):
    """下着一式を作り (オブジェクト, 追従させる骨名または None) の一覧を返す。
    覆う面の広い形で、メイド服の色 (白・水色・ピンク) に揃える。肌の面を少し浮かせて作る。"""
    m = underwear_materials(V)
    # 本体の3枚は体の複製なので、骨のウェイトをそのまま持つ (骨の指定は None)
    panties, drawers, bra = make_panties(body, m), make_drawers(body, m), make_bra(body, m)
    pieces = [(o, None) for o in (panties, drawers, bra)]                    
    #飾りのない下着。プリセットは後に追加予定
    pieces += [(o, "J_Bip_C_UpperChest") for o in make_bra_straps(V, body, m)]
    return pieces


# {
#   "責務": {"build": "下着一式を作って着せる (ほかの服の型と同じ入口)"},
#   "処理": ["部品を作る", "衣装の置き場へ移す", "骨の指定がある部品は骨に追従させる"],
#   "引数": {"f": "衣装の採寸と部品置き場 (outfit_templates.Fit)"},
#   "戻り値": []
# }
def build(f):
    for ob, bone in make_underwear(f.V, f.body):
        f.adopt(ob)
        if bone:
            # 肩ひものように体の複製でない部品は、指定の骨だけに付ける
            f.bind(ob, lambda p: {bone: 1.0})
