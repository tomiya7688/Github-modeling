# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   tag_item で重ね順の目印を付ける → enforce: _walk (下の層から) → _depth で測って外へ出す
#   violations と thickness_report は検査、thicken は服の厚み付け
#
# [層の順位]
#   rank: オブジェクトの (層, 層内の順) を返す
#   tag_item: 編集で足した部品に層を記録する
#
# [内側かどうかの判定]
#   skin_tree: 肌の当たり判定を作る
#   _under_wear: 下着のオブジェクトを返す
#   _add: 当たり判定の材料にオブジェクトの面を足す
#   _outward: 面の点の外向きを肌を基準に返す
#   _depth: 下の面に対する頂点の高さを返す
#   _walk: 下の層から順に、各オブジェクトと下の面の組を返す
#
# [直しと検査]
#   movable: 重ね順で動かしてよいオブジェクトか調べる
#   enforce: 上の層を下の層より外側に出す
#   violations: 下の層より内側にある頂点を層ごとに数える
#   thickness_report: 二重面と厚み付けのある部品を数える
#   thicken: 服の層に指定の厚みを付ける (初期は付けない)
# ################################################################
# 重ね順 (身体 → 下着 → 服 → 飾り → アクセサリー) の共通処理。
# 層の表は layers.json。上の層が下の層より外側になるように直し、突き抜けと厚みを数える。
"""重ね順。

    layers.enforce(arm, coll.objects)            # 上の層を下の層の外へ出す
    layers.violations(arm, coll.objects)         # 下の層より内側にある頂点の数
    layers.thickness_report(coll.objects)        # 二重面・厚み付けの数

"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import json
import os

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import garment_adjust as ga

ROOT = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ROOT, "layers.json"), encoding="utf-8") as _fh:
    CONFIG = json.load(_fh)
NEAR = 0.015            # この距離より離れた面とは重なりを調べない (m)
SIDE = 0.006            # 面の真上・真下とみなす横ずれ (m)


# ================================================================ 層の順位
# {
#   "責務": {"rank": "オブジェクトの (層, 層内の順) を返す"},
#   "処理": ["部品の指定があればそれを使う", "飾りの印、部品の分類の順に表を引く"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"rank": "(層の番号, 順)"}
# }
def rank(o):
    # エディタで指定した重ね順があれば優先する
    if "oe_tier" in o:
        return int(o["oe_tier"]), float(o["oe_order"])
    # 飾りは服より上の層にする
    if "decor_id" in o:
        return 3, 1.0
    # 部品名の先頭の語で層の表を引く (leg_R は leg)
    t, n = CONFIG["parts"].get(o.get("part", "other").split("_")[0], CONFIG["parts"]["other"])
    return t, float(n)


# {
#   "責務": {"tag_item": "編集で足した部品に層を記録する"},
#   "処理": ["部品の種類の表か分類から決め、順の上げ下げを足す"],
#   "引数": {"objs": "部品のオブジェクト", "key": "部品のキー (帯の別設定は band)", "offset": "順の上げ下げ"},
#   "戻り値": []
# }
def tag_item(objs, key, offset):
    # 表に指定があればそれを、無ければ部品名から決め、offset で同じ層の中の順をずらす
    for o in objs:
        t, n = CONFIG["items"].get(key) or rank(o)
        o["oe_tier"], o["oe_order"] = t, float(n) + offset


# ================================================================ 内側かどうかの判定
# {
#   "責務": {"skin_tree": "肌の当たり判定を作る"},
#   "処理": ["体型を調整済みなら garment_adjust の肌を使う", "未調整なら Body の面を使う"],
#   "引数": {"arm": "体の骨"},
#   "戻り値": {"tree": "BVH 木"}
# }
def skin_tree(arm):
    # 体型調整済みならその時の肌を使い、無ければ Body 全体から面の木を作る
    tree = ga._skin_tree(arm)
    if tree is None:
        me = bpy.data.objects["Body"].data
        tree = BVHTree.FromPolygons([v.co for v in me.vertices], [list(p.vertices) for p in me.polygons])
    return tree


# {
#   "責務": {"_under_wear": "下着のオブジェクトを返す"},
#   "処理": ["underwear コレクションのメッシュを集める"],
#   "引数": {},
#   "戻り値": {"objs": "下着"}
# }
def _under_wear():
    # underwear コレクションのメッシュを下着とみなす
    coll = bpy.data.collections.get("underwear")
    return [o for o in (coll.objects if coll else []) if o.type == "MESH"]


# {
#   "責務": {"_add": "当たり判定の材料にオブジェクトの面を足す"},
#   "処理": ["頂点と面をつなぐ"],
#   "引数": {"verts": "頂点の列", "polys": "面の列", "objs": "オブジェクトの列"},
#   "戻り値": []
# }
def _add(verts, polys, objs):
    # 頂点番号をずらしながら、面の一覧に足す
    for o in objs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]


# {
#   "責務": {"_outward": "面の点の外向きを肌を基準に返す"},
#   "処理": ["頭は頭の中心から、他は肌の最寄り点から面の点への向き"],
#   "引数": {"arm": "体の骨", "skin": "肌の当たり判定", "p": "下の面の点"},
#   "戻り値": {"n": "外向き"}
# }
def _outward(arm, skin, p):
    # 頭より上は、頭の中心から外へ向かう向きを外側にする
    head = arm.data.bones["J_Bip_C_Head"].head_local
    if p.z > head.z:
        return (p - head - Vector((0, 0, 0.085))).normalized()
    # それ以外は肌の法線。肌より外にある点は、肌から点への向きを使う
    loc, nor, _, _ = skin.find_nearest(p)
    d = p - loc
    return d.normalized() if d.length > 0.0004 and d.dot(nor) > 0 else nor


# {
#   "責務": {"_depth": "下の面に対する頂点の高さを返す"},
#   "処理": ["近くの面の真上か真下にある時だけ測る"],
#   "引数": {"arm": "体の骨", "skin": "肌の当たり判定", "under": "下の層の当たり判定", "p": "頂点"},
#   "戻り値": {"hit": "(高さ, 面の点, 外向き)。関係なければ None"}
# }
def _depth(arm, skin, under, p):
    # 近くに下の層が無ければ判定しない
    loc = under.find_nearest(p, NEAR)[0]
    if loc is None:
        return None
    n = _outward(arm, skin, loc)
    d = p - loc
    # 横へ SIDE より大きくずれる点は、面の真上・真下ではないので判定しない
    s = d.dot(n)
    return None if (d - n * s).length > SIDE else (s, loc, n)


# {
#   "責務": {"_walk": "下の層から順に、各オブジェクトと下の面の組を返す"},
#   "処理": ["下着を最初の下の面にする", "順位の低いまとまりから返し、下の面に足していく"],
#   "引数": {"objs": "衣装のオブジェクト"},
#   "戻り値": {"pairs": "(オブジェクト, 下の当たり判定) を順に返す"}
# }
def _walk(objs):
    # 裏地は表地の内側にあるのが正しいので対象外
    meshes = [o for o in objs if o.type == "MESH" and not o.get("lining")]
    verts, polys = [], []
    # 下着を最初の下の層にする
    _add(verts, polys, _under_wear())
    # 下の層から順に調べ、調べ終わった層は次の層の下に加える
    for level in sorted({rank(o) for o in meshes}):
        group = [o for o in meshes if rank(o) == level]
        tree = BVHTree.FromPolygons(verts, polys) if polys else None
        for o in group:
            if tree:
                yield o, tree
        _add(verts, polys, group)


# ================================================================ 直しと検査
# {
#   "責務": {"movable": "重ね順で動かしてよいオブジェクトか調べる"},
#   "処理": ["編集で足した部品か、飾り以上の層なら動かす (元の衣装の服どうしの重ねは変えない)"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"ok": "動かすなら True"}
# }
def movable(o):
    # エディタで置いた物と、飾り以上の層だけを動かしてよい
    return "oe_id" in o or rank(o)[0] >= 3


# {
#   "責務": {"enforce": "上の層を下の層より外側に出す"},
#   "処理": ["下から順に、下の面より内側の頂点をすき間の分だけ外へ出す"],
#   "引数": {"arm": "体の骨", "objs": "衣装のオブジェクト"},
#   "戻り値": {"moved": "動かした頂点の数"}
# }
def enforce(arm, objs):
    # gap は層の間に空ける距離 (m)
    skin, gap, moved = skin_tree(arm), CONFIG["gap_mm"] / 1000, 0
    for o, under in _walk(list(objs)):
        if not movable(o):
            continue
        # 下の層との隙間が足りない頂点を外へ出す。0.1mm は誤差として許す
        for v in o.data.vertices:
            hit = _depth(arm, skin, under, v.co)
            if hit and hit[0] < gap - 0.0001:
                v.co = hit[1] + hit[2] * gap
                moved += 1
        o.data.update()
    return moved


# {
#   "責務": {"violations": "下の層より内側にある頂点を層ごとに数える"},
#   "処理": ["下の面より 0.3mm を超えて内側の頂点を数える"],
#   "引数": {"arm": "体の骨", "objs": "衣装のオブジェクト"},
#   "戻り値": {"count": "{層の名前: (突き抜けた数, 調べた数)}"}
# }
def violations(arm, objs):
    skin, out = skin_tree(arm), {}
    for o, under in _walk(list(objs)):
        # 層ごとに (内側に入った頂点数, 全頂点数) を数える。0.3mm までは誤差とする
        name = CONFIG["labels"][rank(o)[0]]
        bad, total = out.get(name, (0, 0))
        for v in o.data.vertices:
            hit = _depth(arm, skin, under, v.co)
            bad += bool(hit and hit[0] < -0.0003)
        out[name] = (bad, total + len(o.data.vertices))
    return out


# {
#   "責務": {"thickness_report": "二重面と厚み付けのある部品を数える"},
#   "処理": ["同じ位置に重なる面を数える", "輪郭線以外の厚み付けと、閉じた立体を数える"],
#   "引数": {"objs": "衣装のオブジェクト"},
#   "戻り値": {"report": "{double_faces, solidify (0.15mm超), closed (閉じた立体の部品数), objects}"}
# }
def thickness_report(objs):
    report = {"double_faces": 0, "solidify": 0, "closed": 0, "objects": 0}
    for o in [o for o in objs if o.type == "MESH"]:
        report["objects"] += 1
        # 面の中心を 0.2mm 単位に丸め、同じ位置に重なる面を数える
        seen = [tuple(round(c * 5000) for c in p.center) for p in o.data.polygons]
        report["double_faces"] += len(seen) - len(set(seen))
        # 輪郭線用と、ごく薄いものを除く厚み付けを数える
        report["solidify"] += any(m.type == "SOLIDIFY" and m.name != "outline"
                                  and abs(m.thickness) > 0.00015
                                  for m in o.modifiers)
        # 縁の辺が無いメッシュは閉じた立体とみなす
        bm = bmesh.new()
        bm.from_mesh(o.data)
        report["closed"] += bool(bm.faces) and not any(e.is_boundary for e in bm.edges)
        bm.free()
    return report


# {
#   "責務": {"thicken": "服の層に指定の厚みを付ける (初期は付けない)"},
#   "処理": ["前の厚みを外す", "指定があれば厚み付けを足す"],
#   "引数": {"objs": "衣装のオブジェクト", "mm": "厚み (0 で1枚の面)"},
#   "戻り値": []
# }
def thicken(objs, mm):
    # 服の層 (2) だけが対象
    for o in [o for o in objs if o.type == "MESH" and rank(o)[0] == 2]:
        # 前の厚み付けを外してから付け直す
        mod = o.modifiers.get("cloth")
        if mod:
            o.modifiers.remove(mod)
        if mm > 0:
            mod = o.modifiers.new("cloth", "SOLIDIFY")
            mod.thickness, mod.offset = mm / 1000, 1
