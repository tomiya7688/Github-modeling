# 服の下の下着の形と材質を作る Blender 用コード。着せる処理は含まない。
"""服の下の下着 (ブラ・ショーツ・ドロワーズ) の見た目 (形と材質) を作る。V は vr_maid モジュール。
骨への追従やコレクションへの配置はしない (着せる側の vr_maid.wear_underwear が行う)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math

import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


# {
#   "責務": {"underwear_materials": "下着の材質を用意する"},
#   "処理": ["内側・外側・レース・リボン・フリルを作る"],
#   "引数": {"V": "vr_maid モジュール"},
#   "戻り値": {"m": "用途名 → 材質"}
# }
def underwear_materials(V):
    return {"inner": V.toon("underwear_inner", color=V.lin((244, 232, 240)), shadow=(0.72, 0.64, 0.82)),
            "outer": V.toon("underwear_outer", color=V.lin((250, 248, 253)), shadow=(0.70, 0.66, 0.84)),
            "lace": V.mat("underwear_lace", (158, 217, 242)),
            "ribbon": V.mat("underwear_ribbon", (250, 134, 176)),
            "frill": V.mat("underwear_frill", (244, 236, 250), shadow=(0.62, 0.50, 0.82))}


# {
#   "責務": {"bisect": "平面でメッシュを切って縁をまっすぐにする"},
#   "処理": ["面とその辺・頂点を平面で二分する"],
#   "引数": {"bm": "BMesh", "co": "平面上の点", "no": "平面の法線", "faces": "対象の面。None なら全部"},
#   "戻り値": []
# }
def bisect(bm, co, no, faces=None):
    fs = list(bm.faces) if faces is None else faces
    geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)


# {
#   "責務": {"cut_underwear_shape": "肌を下着の形に切り抜く"},
#   "処理": ["肌以外を消す", "高さと脚ぐりの平面で切る", "範囲外を消す"],
#   "引数": {"bm": "体の複製の BMesh", "skin": "肌の材質番号", "z0": "下端の高さ", "z1": "上端の高さ", "xmax": "左右の範囲", "leg": "脚ぐりの傾き"},
#   "戻り値": []
# }
def cut_underwear_shape(bm, skin, z0, z1, xmax, leg):
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in skin])
    bisect(bm, (0, 0, z0), (0, 0, 1))
    bisect(bm, (0, 0, z1), (0, 0, 1))
    if leg:
        for sx in (1, -1):
            bisect(bm, (sx * 0.02, 0, z0), (-sx * leg, 0, 1),
                   [f for f in bm.faces if f.calc_center_median().x * sx > 0])

    # {
    #   "責務": {"outside": "面が下着の範囲外かを判定する"},
    #   "処理": ["面の中心を高さと左右の範囲と比べる"],
    #   "引数": {"f": "面"},
    #   "戻り値": {"outside": "範囲外なら True"}
    # }
    def outside(f):
        c = f.calc_center_median()
        low = z0 + leg * max(abs(c.x) - 0.02, 0.0)
        return not (low <= c.z <= z1) or abs(c.x) > xmax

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
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    ob = body.copy()
    ob.data = body.data.copy()
    ob.name = name
    # 体の複製なので骨のウェイトとアーマチュアは引き継ぐ。ほかのモディファイアは外す
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    cut_underwear_shape(bm, skin, z0, z1, xmax, leg)
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * thick
    bm.to_mesh(ob.data)
    bm.free()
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
    return sorted(set(bpy.data.objects) - before, key=lambda o: o.name)


# {
#   "責務": {"underwear_trim": "指定の高さの縁にレースを作る"},
#   "処理": ["縁の頂点を一周の順に並べて管を作る"],
#   "引数": {"V": "vr_maid モジュール", "ob": "下着", "z": "縁の高さ", "material": "材質", "side": "片脚だけなら 1 か -1、0 は全周"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def underwear_trim(V, ob, z, material, side=0):
    ring = [v.co for v in ob.data.vertices if abs(v.co.z - z) < 0.004 and (not side or v.co.x * side > 0)]
    if len(ring) < 8:
        return []
    c = sum(ring, Vector()) / len(ring)
    ring = sorted(ring, key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
    before = set(bpy.data.objects)
    V.tube(ob.name + "_lace", [p.copy() for p in ring] + [ring[0].copy()], 0.0008, material, seg=6, cap=False, line=0)
    return created_since(before)


# {
#   "責務": {"lay_on": "下着の飾りを下着の表面に沿わせ、浮きをなくす"},
#   "処理": ["下着の面の探索木を作る", "飾りの各頂点の正面方向の面を調べる", "奥行きを薄くして面の 0.1mm 上へ移す"],
#   "引数": {"objs": "飾りのオブジェクト一覧", "ob": "飾りを乗せる下着"},
#   "戻り値": {"objs": "渡した飾りの一覧"}
# }
def lay_on(objs, ob):
    tree = BVHTree.FromPolygons([ob.matrix_world @ v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    for o in objs:
        if o.type != "MESH" or not o.data.vertices:
            continue
        inv = o.matrix_world.inverted()
        pts = [o.matrix_world @ v.co for v in o.data.vertices]
        back = min(p.y for p in pts)
        for v, p in zip(o.data.vertices, pts):
            hit = tree.ray_cast(Vector((p.x, p.y + 0.08, p.z)), Vector((0, -1, 0)), 0.2)[0]
            if hit is not None:
                # 立体感は元の奥行きの 1 割だけ残す
                v.co = inv @ Vector((p.x, hit.y + 0.0001 + (p.y - back) * 0.1, p.z))
    return objs


# {
#   "責務": {"underwear_ribbon": "下着の正面中央のリボンを作る"},
#   "処理": ["正面の奥行きを調べてリボンを作る"],
#   "引数": {"V": "vr_maid モジュール", "name": "名前", "ob": "付ける下着", "z": "高さ", "size": "大きさ", "material": "材質"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def underwear_ribbon(V, name, ob, z, size, material):
    near = [v.co for v in ob.data.vertices if abs(v.co.x) < 0.012 and abs(v.co.z - z) < 0.012]
    if not near:
        return []
    y = max(c.y for c in near)
    before = set(bpy.data.objects)
    V.bow(name, Vector((0, y + 0.004, z)), Vector((0, 1, 0.1)), size, material, tail=0.8)
    bpy.context.view_layer.update()
    return lay_on(created_since(before), ob)


# {
#   "責務": {"bra_straps": "左右の肩ひもを肌に沿う形で作る"},
#   "処理": ["前・肩の上・後ろから光線を当てて帯を作る"],
#   "引数": {"V": "vr_maid モジュール", "tree": "肌の判定", "material": "材質", "name": "名前の接頭辞", "z": "身頃の上端の高さ", "x": "左右の位置", "gap": "肌からの浮き", "w": "半分の幅"},
#   "戻り値": {"straps": "肩ひもの一覧"}
# }
def bra_straps(V, tree, material, name, z, x, gap, w=0.006):
    """前身頃の上端 → 肩 → 後ろ身頃の上端。肌に光線を当てて沿わせる。"""
    # {
    #   "責務": {"hit": "肌の手前の点を返す"},
    #   "処理": ["光線を当てて当たった点を浮かせる"],
    #   "引数": {"origin": "始点", "d": "向き"},
    #   "戻り値": {"point": "座標。当たらなければ None"}
    # }
    def hit(origin, d):
        h = tree.ray_cast(origin, d)
        # 体を外れた光線が脚や足に当たると肩ひもが下まで伸びるので、身頃より下の点は捨てる
        return None if h[0] is None or h[0].z < z - 0.05 else h[0] - d * gap

    straps = []
    for sx in (1, -1):
        front = [hit(Vector((sx * x, 0.6, z + (1.385 - z) * t / 8)), Vector((0, -1, 0))) for t in range(9)]
        top = [hit(Vector((sx * x, y, 1.40)), Vector((0, 0, -1))) for y in (0.02, 0.0, -0.02)]   # 頭に当てない高さから
        back = [hit(Vector((sx * x, -0.6, z + (1.385 - z) * t / 8)), Vector((0, 1, 0))) for t in range(8, -1, -1)]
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
    made = []
    for side in (1, -1):
        ring = [v.co.copy() for v in drawers.data.vertices if abs(v.co.z - 0.755) < 0.004 and v.co.x * side > 0]
        if len(ring) < 8:
            continue
        c = sum(ring, Vector()) / len(ring)
        ring.sort(key=lambda p: math.atan2(p.x - c.x, p.y - c.y))
        ring.append(ring[0].copy())
        out = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in ring]
        before = set(bpy.data.objects)
        V.frill("drawers_frill", ring, [Vector((0, 0, -1))] * len(ring), out, 0.024, 16, 0.005, frill_m)
        V.tube("drawers_hem", ring, 0.0028, lace, seg=6, cap=False, line=0)
        made += created_since(before)
    return made


# {
#   "責務": {"make_panties": "ショーツの本体を作る"},
#   "処理": ["脚ぐりのある帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ショーツ"}
# }
def make_panties(body, m):
    return underwear_layer(body, "panties", 0.825, 0.945, 0.20, 0.0001, m["inner"], leg=0.55)


# {
#   "責務": {"make_drawers": "ドロワーズの本体を作る"},
#   "処理": ["肌から大きく浮かせた帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ドロワーズ"}
# }
def make_drawers(body, m):
    # 体に沿う形。大きくふくらませるとスカートの腰まわりが太って見える
    return underwear_layer(body, "drawers", 0.755, 0.995, 0.22, 0.0006, m["outer"])


# {
#   "責務": {"make_bra": "ブラの本体を作る"},
#   "処理": ["胸の高さの帯を作る"],
#   "引数": {"body": "体", "m": "材質の辞書"},
#   "戻り値": {"ob": "ブラ"}
# }
def make_bra(body, m):
    return underwear_layer(body, "bra", 1.195, 1.305, 0.135, 0.0001, m["inner"])


# {
#   "責務": {"make_laces": "下着の縁のレースを作る"},
#   "処理": ["ドロワーズの上端とブラの上下に付ける"],
#   "引数": {"V": "vr_maid モジュール", "drawers": "ドロワーズ", "bra": "ブラ", "m": "材質の辞書"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def make_laces(V, drawers, bra, m):
    made = underwear_trim(V, drawers, 0.995, m["lace"])
    made += underwear_trim(V, bra, 1.195, m["lace"])
    made += underwear_trim(V, bra, 1.305, m["lace"])
    return made


# {
#   "責務": {"make_bra_straps": "ブラの肩ひもを作る"},
#   "処理": ["肌の判定を作って左右に作る"],
#   "引数": {"V": "vr_maid モジュール", "body": "体のメッシュ", "m": "材質の辞書"},
#   "戻り値": {"straps": "肩ひもの一覧"}
# }
def make_bra_straps(V, body, m):
    skin = {i for i, mm in enumerate(body.data.materials) if "Body_00_SKIN" in mm.name}
    tree = V.bvh_of(body, pred=lambda c: abs(c.x) < 0.2, mats=skin)
    return bra_straps(V, tree, m["outer"], "bra", 1.29, 0.062, 0.003)


# {
#   "責務": {"make_ribbons": "3枚の下着のリボンを作る"},
#   "処理": ["ブラ・ショーツ・ドロワーズの順に作る"],
#   "引数": {"V": "vr_maid モジュール", "panties": "ショーツ", "drawers": "ドロワーズ", "bra": "ブラ", "m": "材質の辞書"},
#   "戻り値": {"objs": "作ったオブジェクトの一覧"}
# }
def make_ribbons(V, panties, drawers, bra, m):
    made = underwear_ribbon(V, "bra_bow", bra, 1.262, 0.017, m["ribbon"])
    made += underwear_ribbon(V, "panties_bow", panties, 0.938, 0.010, m["ribbon"])
    made += underwear_ribbon(V, "drawers_bow", drawers, 0.985, 0.022, m["ribbon"])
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
    panties, drawers, bra = make_panties(body, m), make_drawers(body, m), make_bra(body, m)
    pieces = [(o, None) for o in [panties, drawers, bra] + make_laces(V, drawers, bra, m)]
    # 肩ひもは体の複製ではないので、追従させる骨を指定する
    pieces += [(o, "J_Bip_C_UpperChest") for o in make_bra_straps(V, body, m)]
    pieces += [(o, None) for o in make_ribbons(V, panties, drawers, bra, m) + drawers_hem(V, drawers, m["frill"], m["lace"])]
    return pieces
