"""首から上を丸ごと付け替える。頭 = 顔・髪・耳・髪飾りの1組でコレクション "head_<key>"。

  import head_swap
  head_swap.catalog()            # -> {key: 表示名}  (heads/*.py を置くと増える)
  head_swap.swap(arm, "shino")   # 付け替え (arm は体の Armature)
  head_swap.restore(arm)         # 体のもとの頭に戻す

heads/<key>.py は NAME と build(f) を持つ。f.use_base("素体名") で bases/*.vrm の頭を使い、
追加の髪飾りは f.adopt(obj) で頭に付ける。設定値は head_swap.json。
体の服・下着には触らない (もとの頭の肌は Mask モディファイアで隠すだけ)。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   swap → find_body → hide_original_head → build_head (初回だけ) → show_only
#   build_head → rest_body → heads/<key>.py の build (use_base / adopt) → restore_body
#   restore → show_only("") → show_original_head
# [1] 共通の道具と頭の一覧
#   maker: 材質作成と読み込みに使う vr_maid モジュールを返す
#   load_head_module: heads/<key>.py を読み込む
#   catalog: 選べる頭の一覧を返す
#   bone_world: 骨の付け根のワールド座標を返す
# [2] 体の解析
#   find_body: この Armature の肌を持つ体のメッシュを返す
#   is_bound: メッシュが Armature に付いているかを返す
#   in_head_collection: 付け替え用の頭のコレクションに入っているかを返す
#   split_faces: 体の面を、頭の肌・後ろ髪・それ以外に分ける
#   neck_ring: 首の切れ目の頂点番号を返す
#   ring_points: 首の切れ目のワールド座標を返す
#   mask_body_head: 体のメッシュの頭の部分を隠す (削除しない)
# [3] 元の頭を隠す・戻す
#   head_bones: 頭の骨とその子孫の名前を返す
#   is_head_part: 頭にだけ付いている部品 (顔・髪・耳・髪飾り) かを返す
#   hide_original_head: 体にもともと付いている頭を隠す
#   show_original_head: 隠したもとの頭を表示に戻す
# [4] 頭を組み立てる窓口
#   HeadBuilder: heads/*.py の build(f) に渡し、頭の1組を作って体に付ける
# [5] 素体から頭を取り出して合わせる
#   take_parts: 素体から顔・髪・頭の肌 (耳と後ろ髪を含む) を取り出す
#   keep_faces: 指定した面だけを残してほかを削除する
#   fit_matrix: 素体の頭を体の頭の位置と首の太さに合わせる変換を返す
#   attach: 部品を体の Armature の子にして追従させる
#   place: 部品の形と表情キーを体の座標に移して付ける
#   seam_offset: 1点を首の切れ目に寄せる移動量を返す
#   match_seam: 頭の下端を体の首の切れ目にぴったり合わせる
# [6] 髪の骨を移す
#   used_groups: 部品がウェイトを持つ頂点グループ名を返す
#   copy_bone: 素体の骨1本を体の Armature に作る
#   add_bones: 体の Armature を編集モードにして骨を足す
#   move_hair_bones: 髪の揺れ骨を体に移し、髪の追従を保つ
# [7] 肌色と材質をそろえる
#   material_named: 名前に指定文字列を含む材質を返す
#   seam_uvs: 顔と頭の肌が接する縁の頂点について、両側の UV を返す
#   skin_uvs: 指定の材質の面が使う頂点番号と UV を返す
#   color_at: 材質のテクスチャを UV の位置で読んだ色の中央値を返す
#   skin_tone: 素体の顔の色と、揃える先の体の色を返す
#   recolor: 画素の肌色を素体の色から体の色へ寄せる
#   matched_material: 体の肌と同じ陰影で、色を合わせた顔の肌テクスチャを使う材質を作る
#   is_toon: 体の材質が vr_maid のトゥーン材質かを返す
#   color_factor: 読み込んだ VRM 材質が画像に掛けている色を返す
#   toon_material: 素体の材質を同じ画像のトゥーン材質にする
#   toon_face_skin: 顔の肌を明るめの陰影のトゥーン材質にする
#   add_toon_outline: 体に輪郭線があるとき頭にも付ける
#   dress_materials: 頭の材質を体の見た目と肌色に合わせる
# [8] 後片付けと体型の退避
#   remove_donor: 読み込んだ素体のうち使わない物を消す
#   rest_body: 体型調整をいったん元に戻す (頭を元の形の体に合わせるため)
#   restore_body: 足した頭を体型調整の対象に登録して調整値を戻す
#   build_head: 頭のコレクションを作る
# [9] 付け替え
#   show_only: 指定した頭のコレクションだけを表示する
#   swap: 体の頭を指定の頭に付け替える
#   restore: 体のもとの頭に戻す
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import importlib.util
import json
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
HEADS_DIR = os.path.join(ROOT, "heads")
PREFIX = "head_"
MASK = "hs_mask"
BODY_GROUP = "hs_body"
HIDDEN = "hs_hidden"

with open(os.path.join(ROOT, "head_swap.json"), encoding="utf-8") as _f:
    # vr_maid.toon は色の組をタプルで受け取るので、配列はタプルにする
    CFG = json.load(_f, object_hook=lambda d: {k: tuple(v) if isinstance(v, list) else v
                                              for k, v in d.items()})


# ===== 共通の道具と頭の一覧 =====

# {
#   "責務": { "maker": "材質作成と読み込みに使う vr_maid モジュールを返す" },
#   "処理": ["検索パスにキットを足す", "vr_maid を読み込む"],
#   "引数": {},
#   "戻り値": { "V": "vr_maid モジュール" }
# }
def maker():
    # vr_maid は重いので、使う時に読み込む
    if ROOT not in sys.path:
        sys.path.append(ROOT)
    import vr_maid
    return vr_maid


# {
#   "責務": { "load_head_module": "heads/<key>.py を読み込む" },
#   "処理": ["ファイルからモジュールを作る", "実行する"],
#   "引数": { "key": "頭のキー" },
#   "戻り値": { "module": "NAME と build(f) を持つモジュール" },
#   "エラー": { "FileNotFoundError": "定義ファイルが無い" }
# }
def load_head_module(key):
    # heads/<key>.py はパッケージではないので、ファイルパスから直接読み込む
    spec = importlib.util.spec_from_file_location("kit_head_" + key, os.path.join(HEADS_DIR, key + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# {
#   "責務": { "catalog": "選べる頭の一覧を返す" },
#   "処理": ["heads フォルダの .py を列挙する", "それぞれの NAME を読む"],
#   "引数": {},
#   "戻り値": { "heads": "キーから表示名への辞書" }
# }
def catalog():
    # "_" で始まるファイルは一覧に出さない
    keys = sorted(n[:-3] for n in os.listdir(HEADS_DIR) if n.endswith(".py") and not n.startswith("_"))
    return {k: load_head_module(k).NAME for k in keys}


# ---------------------------------------------------------------- 体の解析
# {
#   "責務": { "bone_world": "骨の付け根のワールド座標を返す" },
#   "処理": ["Armature の行列を掛ける"],
#   "引数": { "arm": "Armature", "name": "骨の名前" },
#   "戻り値": { "co": "ワールド座標" }
# }
def bone_world(arm, name):
    # 骨の付け根をワールド座標にする
    return arm.matrix_world @ arm.data.bones[name].head_local


# ===== 体の解析 =====

# {
#   "責務": { "find_body": "この Armature の肌を持つ体のメッシュを返す" },
#   "処理": ["Armature に追従するメッシュから肌の材質を持つものを探す"],
#   "引数": { "arm": "Armature" },
#   "戻り値": { "body": "体のオブジェクト" },
#   "エラー": { "ValueError": "肌のメッシュが無い" }
# }
def find_body(arm):
    for o in bpy.data.objects:
        # シーン内から、体に追従していて付け替え部品でないメッシュを順に調べる
        if o.type != "MESH" or not is_bound(o, arm) or in_head_collection(o):
            continue
        names = [m.name for m in o.data.materials if m]
        # 肌の材質名を調べるために、材質名を集める
        # 下着などは体の複製なので、肌の材質を持つのは体だけ
        if any(CFG["skin_material"] in n for n in names):
            return o
    raise ValueError("体の肌が見つかりません")


# {
#   "責務": { "is_bound": "メッシュが Armature に付いているかを返す" },
#   "処理": ["親とアーマチュアモディファイアを調べる"],
#   "引数": { "o": "オブジェクト", "arm": "Armature" },
#   "戻り値": { "bound": "付いていれば True" }
# }
def is_bound(o, arm):
    # 親子付けか Armature モディファイアのどちらかで追従していればよい
    return o.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)


# {
#   "責務": { "in_head_collection": "付け替え用の頭のコレクションに入っているかを返す" },
#   "処理": ["所属コレクション名を調べる"],
#   "引数": { "o": "オブジェクト" },
#   "戻り値": { "inside": "head_ コレクション内なら True" }
# }
def in_head_collection(o):
    # 付け替えた頭のコレクションに属するかで見分ける
    return any(c.name.startswith(PREFIX) for c in o.users_collection)


# {
#   "責務": { "split_faces": "体の面を、頭の肌・後ろ髪・それ以外に分ける" },
#   "処理": ["頭の骨のウェイトを読む", "全頂点が閾値以上の肌の面を頭とする", "後ろ髪の材質の面を分ける"],
#   "引数": { "body": "体のオブジェクト" },
#   "戻り値": ["頭の肌の面番号の集合", "首から下の肌の面番号の集合", "後ろ髪の面番号の集合"]
# }
def split_faces(body):
    me = body.data
    # gi は頭の骨の頂点グループ番号。weight は頂点ごとの頭の重み
    gi = body.vertex_groups[CFG["head_bone"]].index
    weight = [next((g.weight for g in v.groups if g.group == gi), 0.0) for v in me.vertices]
    names = [m.name if m else "" for m in me.materials]
    # 面を 頭の肌・首側の肌・後ろ髪 の 3 つに分ける
    head, neck, back = set(), set(), set()
    for p in me.polygons:
        name = names[p.material_index]
        if CFG["back_hair_material"] in name:
            back.add(p.index)
        elif CFG["skin_material"] in name:
            # 全頂点が頭の重みの閾値以上の面だけを頭とし、それ以外の肌は首側に残す
            full = all(weight[i] >= CFG["head_weight_min"] for i in p.vertices)
            (head if full else neck).add(p.index)
    return head, neck, back


# {
#   "責務": { "neck_ring": "首の切れ目の頂点番号を返す" },
#   "処理": ["首から下の肌の頂点位置を集める", "同じ位置にある頭側の頂点を選ぶ"],
#   "引数": { "me": "体のメッシュ", "head": "頭の肌の面番号", "neck": "首から下の肌の面番号" },
#   "戻り値": { "ring": "位置が重複しない頭側の頂点番号の一覧" }
# }
def neck_ring(me, head, neck):
    # 継ぎ目は頂点が分かれていても位置が同じなので、丸めた座標で突き合わせる
    key = lambda i: tuple(round(x, 5) for x in me.vertices[i].co)
    lower = {key(i) for f in neck for i in me.polygons[f].vertices}
    ring = {key(i): i for f in head for i in me.polygons[f].vertices if key(i) in lower}
    return list(ring.values())


# {
#   "責務": { "ring_points": "首の切れ目のワールド座標を返す" },
#   "処理": ["面を分けて切れ目の頂点を求める", "ワールド座標にする"],
#   "引数": { "body": "体のオブジェクト" },
#   "戻り値": { "points": "ワールド座標の一覧" }
# }
def ring_points(body):
    # 首側の面と頭側の面の境目を、ワールド座標の点の輪として取り出す
    head, neck, _ = split_faces(body)
    return [body.matrix_world @ body.data.vertices[i].co for i in neck_ring(body.data, head, neck)]


# ---------------------------------------------------------------- もとの頭を隠す
# {
#   "責務": { "mask_body_head": "体のメッシュの頭の部分を隠す (削除しない)" },
#   "処理": ["首から下で使う頂点を頂点グループにする", "Mask モディファイアを付けて有効にする"],
#   "引数": { "body": "体のオブジェクト" },
#   "戻り値": []
# }
def mask_body_head(body):
    # 元の肌は削除せず、頭と後ろ髪を除いた頂点グループを作ってマスクする
    if BODY_GROUP not in body.vertex_groups:
        head, _, back = split_faces(body)
        keep = {i for p in body.data.polygons if p.index not in head | back for i in p.vertices}
        body.vertex_groups.new(name=BODY_GROUP).add(list(keep), 1.0, "REPLACE")
    # 作成済みならそのマスクを使い、表示と描画の両方で効かせる
    mod = body.modifiers.get(MASK) or body.modifiers.new(MASK, "MASK")
    mod.vertex_group = BODY_GROUP
    mod.show_viewport = mod.show_render = True


# ===== 元の頭を隠す・戻す =====

# {
#   "責務": { "head_bones": "頭の骨とその子孫の名前を返す" },
#   "処理": ["頭の骨の子孫を集める"],
#   "引数": { "arm": "Armature" },
#   "戻り値": { "names": "骨の名前の集合" }
# }
def head_bones(arm):
    bone = arm.data.bones[CFG["head_bone"]]
    # 頭の骨とその子 (髪の揺れ骨など) を返す
    return {bone.name} | {b.name for b in bone.children_recursive}


# {
#   "責務": { "is_head_part": "頭にだけ付いている部品 (顔・髪・耳・髪飾り) かを返す" },
#   "処理": ["頂点ごとに一番重い骨を調べる", "頭の骨系の割合を閾値と比べる"],
#   "引数": { "o": "メッシュオブジェクト", "bones": "頭の骨系の名前" },
#   "戻り値": { "head": "頭の部品なら True" }
# }
def is_head_part(o, bones):
    # 骨に直接親子付けした物は、親の骨で判定する
    if o.parent_type == "BONE":
        return o.parent_bone in bones
    names = [g.name for g in o.vertex_groups]
    # 髪の形を整えるための区分け (lock_ など) は骨ではないので数えない
    arm = o.find_armature()
    real = {i for i, n in enumerate(names) if arm is None or n in arm.data.bones}
    # weighted: 頂点ごとの骨の重み。top: 各頂点で一番重いグループ
    weighted = ([g for g in v.groups if g.group in real] for v in o.data.vertices)
    top = [max(gs, key=lambda g: g.weight) for gs in weighted if gs]
    hit = sum(1 for g in top if names[g.group] in bones)
    # 一番重い骨が頭側である頂点の割合が、閾値以上なら頭の部品とみなす
    return bool(top) and hit >= CFG["attached_ratio_min"] * len(top)


# {
#   "責務": { "hide_original_head": "体にもともと付いている頭を隠す" },
#   "処理": ["体の頭の部分を隠す", "頭にだけ付いた部品を非表示にして印を付ける"],
#   "引数": { "arm": "Armature", "body": "体のオブジェクト" },
#   "戻り値": []
# }
def hide_original_head(arm, body):
    bones = head_bones(arm)
    for o in list(bpy.data.objects):
        # もともと非表示の物には印を付けない (戻すときに表示してしまわないように)
        if o.type != "MESH" or o == body or in_head_collection(o) or not is_bound(o, arm):
            continue
        if not o.hide_render and is_head_part(o, bones):
            o[HIDDEN] = True
            o.hide_render = o.hide_viewport = True
    # 体の肌は部品ではないので、マスクで頭だけ隠す
    mask_body_head(body)


# {
#   "責務": { "show_original_head": "隠したもとの頭を表示に戻す" },
#   "処理": ["印の付いた部品を表示する", "体の Mask を無効にする"],
#   "引数": { "body": "体のオブジェクト" },
#   "戻り値": []
# }
def show_original_head(body):
    for o in bpy.data.objects:
        # 自分で隠した物だけを表示に戻す
        if o.get(HIDDEN):
            del o[HIDDEN]
            o.hide_render = o.hide_viewport = False
    # 体の頭を隠していたマスクも無効にする
    mod = body.modifiers.get(MASK)
    if mod:
        mod.show_viewport = mod.show_render = False


# ---------------------------------------------------------------- 提供元の頭
# {
#   "責務": { "HeadBuilder": "heads/*.py の build(f) に渡し、頭の1組を作って体に付ける" },
#   "フィールド": { "arm": "体の Armature", "body": "体のオブジェクト", "key": "頭のキー", "coll": "頭のコレクション" },
#   "処理": ["素体から頭を取り出す", "位置と大きさを合わせる", "骨・首の継ぎ目・肌色を合わせる"]
# }
class HeadBuilder:
    # {
    #   "責務": { "__init__": "付ける先と入れ物を覚える" },
    #   "処理": ["引数を保持する"],
    #   "引数": { "arm": "体の Armature", "body": "体のオブジェクト", "key": "頭のキー", "coll": "頭のコレクション" },
    #   "戻り値": []
    # }
    def __init__(self, arm, body, key, coll):
        # このあと use_base と adopt が、ここで覚えた付け先を使う
        self.arm, self.body, self.key, self.coll = arm, body, key, coll

    # {
    #   "責務": { "use_base": "素体の頭 (顔・髪・耳) を取り出して体に付ける" },
    #   "処理": ["素体を読み込む", "部品を分ける", "位置と大きさを合わせる", "首の継ぎ目を合わせる", "髪の骨を移す", "肌色と材質を合わせる", "素体の残りを消す"],
    #   "引数": { "base": "bases/ の素体名" },
    #   "戻り値": []
    # }
    def use_base(self, base):
        donor = maker().import_vrm(base)
        arm, body = donor["Armature"], donor["Body"]
        # 首の輪郭と肌色は、位置を動かす前の素体から取る
        points = ring_points(body)
        tone = skin_tone(donor["Face"], body, self.body)
        # 素体から 顔・髪・頭の肌 を取り出す
        parts = take_parts(donor)
        target = ring_points(self.body)
        # 首の輪の大きさと頭の骨の位置から、配置の変換を決めて各部品に適用する
        move = fit_matrix(arm, points, self.arm, target)
        for ob in parts.values():
            place(ob, move, self.arm)
        # 移動後の首の輪を体側の輪に合わせて、段差をなくす
        match_seam([parts["skull"], parts["face"]], [move @ p for p in points], target, self.arm)
        # 髪の揺れ骨を体の Armature へ写す
        move_hair_bones(arm, self.arm, move, parts.values(), self.key)
        # 肌色と材質を体に合わせる
        dress_materials(parts, self.body, tone)
        # コレクションへ移して名前を付けた後で、使わない素体を消す
        for name, ob in parts.items():
            self._link(ob, name)
        remove_donor(donor, parts.values())

    # {
    #   "責務": { "adopt": "追加の髪飾りを頭に付けて1組に入れる" },
    #   "処理": ["全頂点を頭の骨に割り当てる", "Armature に付ける", "頭のコレクションに移す"],
    #   "引数": { "ob": "体の頭の位置に作ったメッシュ" },
    #   "戻り値": []
    # }
    def adopt(self, ob):
        # 髪飾りは揺らさず、頭の骨だけに追従させる
        ob.vertex_groups.clear()
        ob.vertex_groups.new(name=CFG["head_bone"]).add(range(len(ob.data.vertices)), 1.0, "REPLACE")
        attach(ob, self.arm)
        self._link(ob, ob.name)

    # {
    #   "責務": { "_link": "部品を頭のコレクションへ移して名前を付ける" },
    #   "処理": ["元の所属を外す", "コレクションに入れる"],
    #   "引数": { "ob": "部品", "part": "部品名" },
    #   "戻り値": []
    # }
    def _link(self, ob, part):
        # show_only でまとめて切り替えられるように、頭のコレクションだけに所属させる
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        self.coll.objects.link(ob)
        ob.name = f"{PREFIX}{self.key}_{part}"


# ===== 素体から頭を取り出して合わせる =====

# {
#   "責務": { "take_parts": "素体から顔・髪・頭の肌 (耳と後ろ髪を含む) を取り出す" },
#   "処理": ["体を複製して頭の肌と後ろ髪だけ残す", "顔と髪を選ぶ"],
#   "引数": { "donor": "import_vrm の戻り値" },
#   "戻り値": { "parts": "face / hair / skull のオブジェクト" }
# }
def take_parts(donor):
    body = donor["Body"]
    skull = body.copy()
    # 素体の体メッシュを複製して、頭の肌と後ろ髪の面だけを残したものを skull にする
    skull.data = body.data.copy()
    head, _, back = split_faces(body)
    keep_faces(skull.data, head | back)
    return {"face": donor["Face"], "hair": donor["Hair001"], "skull": skull}


# {
#   "責務": { "keep_faces": "指定した面だけを残してほかを削除する" },
#   "処理": ["残さない面を消す", "孤立した頂点を消す"],
#   "引数": { "me": "メッシュ", "keep": "残す面番号の集合" },
#   "戻り値": []
# }
def keep_faces(me, keep):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    # 指定した面以外を消してから、どの面にも属さなくなった頂点を消す
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()


# {
#   "責務": { "fit_matrix": "素体の頭を体の頭の位置と首の太さに合わせる変換を返す" },
#   "処理": ["首の切れ目の平均半径の比を倍率にする", "頭の骨どうしを重ねる"],
#   "引数": { "src_arm": "素体の Armature", "src_ring": "素体の切れ目座標", "arm": "体の Armature", "ring": "体の切れ目座標" },
#   "戻り値": { "matrix": "ワールド座標の変換行列" }
# }
def fit_matrix(src_arm, src_ring, arm, ring):
    # 輪の中心からの平均距離を、首の太さとして使う
    radius = lambda pts: sum((p - sum(pts, Vector()) / len(pts)).length for p in pts) / len(pts)
    scale = radius(ring) / radius(src_ring)
    bone = CFG["head_bone"]
    # 素体の頭の骨を原点に移して拡大し、体の頭の骨の位置へ運ぶ
    return (Matrix.Translation(bone_world(arm, bone)) @ Matrix.Scale(scale, 4)
            @ Matrix.Translation(-bone_world(src_arm, bone)))


# {
#   "責務": { "attach": "部品を体の Armature の子にして追従させる" },
#   "処理": ["古いモディファイアを外す", "親と Armature モディファイアを設定する"],
#   "引数": { "ob": "部品", "arm": "体の Armature" },
#   "戻り値": []
# }
def attach(ob, arm):
    ob.modifiers.clear()
    ob.parent = arm
    # 親子付けのずれが乗らないように、行列をすべて初期化する
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    ob.modifiers.new("arm", "ARMATURE").object = arm


# {
#   "責務": { "place": "部品の形と表情キーを体の座標に移して付ける" },
#   "処理": ["素体の行列と合わせ込み変換を頂点に適用する", "体の Armature に付ける"],
#   "引数": { "ob": "部品", "move": "合わせ込み行列", "arm": "体の Armature" },
#   "戻り値": []
# }
def place(ob, move, arm):
    # 変換をメッシュの頂点に焼き込み、オブジェクトの行列は単位行列にする
    matrix = arm.matrix_world.inverted() @ move @ ob.matrix_world
    ob.parent = None
    ob.data.transform(matrix, shape_keys=bool(ob.data.shape_keys))
    attach(ob, arm)


# {
#   "責務": { "seam_offset": "1点を首の切れ目に寄せる移動量を返す" },
#   "処理": ["切れ目の各点との距離を測る", "近い点ほど重くして移動量を混ぜる", "離れるほど弱める"],
#   "引数": { "co": "頂点座標", "ring": "寄せる前の切れ目座標の配列", "delta": "切れ目の移動量の配列" },
#   "戻り値": { "offset": "移動量。範囲外は None" }
# }
def seam_offset(co, ring, delta):
    dist = np.linalg.norm(ring - np.array(co), axis=1)
    near = dist.min()
    # 輪から seam_falloff 以上離れた頂点は動かさない
    if near >= CFG["seam_falloff"]:
        return None
    # t は輪の上で 1、離れるほど 0 に近づく効き具合
    t = 1.0 - near / CFG["seam_falloff"]
    # 近い点ほど強く効くように、距離の 4 乗の逆数で各点のずれを混ぜる
    weight = 1.0 / np.maximum(dist, 1e-6) ** 4
    mixed = (weight[:, None] * delta).sum(0) / weight.sum()
    return Vector(mixed * (t * t * (3 - 2 * t)))


# {
#   "責務": { "match_seam": "頭の下端を体の首の切れ目にぴったり合わせる" },
#   "処理": ["素体の切れ目の各点に対応する体の点を選ぶ", "切れ目の近くを表情キーごと寄せる"],
#   "引数": { "objects": "顔と頭の肌", "src": "移した素体の切れ目座標", "dst": "体の切れ目座標", "arm": "体の Armature" },
#   "戻り値": []
# }
def match_seam(objects, src, dst, arm):
    inverse = arm.matrix_world.inverted()
    # 輪の点をアーマチュアのローカル座標にそろえる
    src = [inverse @ p for p in src]
    dst = [inverse @ p for p in dst]
    ring = np.array(src)
    # 素体の輪の各点から、体の輪の一番近い点への差
    delta = np.array([min(dst, key=lambda q: (q - p).length) - p for p in src])
    for ob in objects:
        keys = ob.data.shape_keys
        targets = [k.data for k in keys.key_blocks] if keys else []
        # 表情キーがあれば基準形で量を計算し、全キーに同じ量を足して表情の動きを保つ
        base = targets[0] if targets else ob.data.vertices
        offsets = [seam_offset(v.co, ring, delta) for v in base]
        # 基準形以外のキーと頂点本体の両方を書き換える
        for data in targets + [ob.data.vertices]:
            for i, off in enumerate(offsets):
                if off is not None:
                    data[i].co += off


# ===== 髪の骨を移す =====

# {
#   "責務": { "used_groups": "部品がウェイトを持つ頂点グループ名を返す" },
#   "処理": ["全頂点のウェイトを調べる"],
#   "引数": { "ob": "部品" },
#   "戻り値": { "names": "名前の集合" }
# }
def used_groups(ob):
    # 重みが 0 より大きい頂点がある頂点グループの名前だけを集める
    names = [g.name for g in ob.vertex_groups]
    return {names[g.group] for v in ob.data.vertices for g in v.groups if g.weight > 0}


# {
#   "責務": { "copy_bone": "素体の骨1本を体の Armature に作る" },
#   "処理": ["位置を変換して作る", "親をつなぐ"],
#   "引数": { "edit": "体の編集中の骨一覧", "bone": "素体の骨", "matrix": "素体の骨座標から体の骨座標への行列", "names": "素体の骨名から新しい名前への辞書" },
#   "戻り値": []
# }
def copy_bone(edit, bone, matrix, names):
    new = edit.new(names[bone.name])
    # 素体の骨を体の座標へ変換して写す。親が写す対象に無ければ頭の骨に付ける
    new.head = matrix @ bone.head_local
    new.tail = matrix @ bone.tail_local
    # ロールをそろえないと、骨の回転軸がずれる
    new.align_roll(matrix.to_3x3() @ bone.matrix_local.col[2].to_3d())
    new.parent = edit[names.get(bone.parent.name, CFG["head_bone"])]


# {
#   "責務": { "add_bones": "体の Armature を編集モードにして骨を足す" },
#   "処理": ["編集モードに入る", "親から順に骨を作る", "元の状態に戻す"],
#   "引数": { "arm": "体の Armature", "bones": "素体の骨の一覧 (親が先)", "matrix": "骨座標の変換行列", "names": "名前の対応" },
#   "戻り値": []
# }
def add_bones(arm, bones, matrix, names):
    layer = bpy.context.view_layer
    # 編集モードに入るために一時的に表示して、後で元に戻す
    previous, hidden = layer.objects.active, arm.hide_get()
    arm.hide_set(False)
    layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    # 編集モードで骨を写してから、元の状態に戻す
    for bone in bones:
        copy_bone(arm.data.edit_bones, bone, matrix, names)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.hide_set(hidden)
    layer.objects.active = previous


# {
#   "責務": { "move_hair_bones": "髪の揺れ骨を体に移し、髪の追従を保つ" },
#   "処理": ["ウェイトのある骨と親を集める", "体に無い骨を作る", "頂点グループ名を付け替える", "空のグループを消す"],
#   "引数": { "src": "素体の Armature", "arm": "体の Armature", "move": "合わせ込み行列", "parts": "頭の部品", "key": "頭のキー" },
#   "戻り値": []
# }
def move_hair_bones(src, arm, move, parts, key):
    head = src.data.bones[CFG["head_bone"]]
    used = set().union(*(used_groups(o) for o in parts))
    # 実際に使われている骨と、頭の骨までの途中の親を集める
    needed = {b.name for n in used if n in src.data.bones
              for b in [src.data.bones[n], *src.data.bones[n].parent_recursive] if head in b.parent_recursive}
    # 親が先に作られるように、頭の子の並び順で取り出す
    bones = [b for b in head.children_recursive if b.name in needed]
    # 体や他の頭の骨と名前が衝突しないように、キーを先頭に付ける
    names = {b.name: f"{key[:12]}_{b.name}" for b in bones}
    matrix = arm.matrix_world.inverted() @ move @ src.matrix_world
    # 同じ頭を作り直すと骨は残っているので、無い骨だけを足す
    add_bones(arm, [b for b in bones if names[b.name] not in arm.data.bones], matrix, names)
    for ob in parts:
        for g in list(ob.vertex_groups):
            # 使っていない頂点グループは消し、残りは新しい骨の名前に合わせる
            if g.name not in used:
                ob.vertex_groups.remove(g)
            elif g.name in names:
                g.name = names[g.name]


# ---------------------------------------------------------------- 肌色と材質
# {
#   "責務": { "material_named": "名前に指定文字列を含む材質を返す" },
#   "処理": ["材質を順に調べる (輪郭線用は除く)"],
#   "引数": { "ob": "オブジェクト", "key": "材質名の一部" },
#   "戻り値": { "material": "材質。無ければ None" }
# }
def material_named(ob, key):
    # 輪郭線用の材質は除く
    return next((m for m in ob.data.materials if m and key in m.name and "_line" not in m.name), None)


# {
#   "責務": { "seam_uvs": "顔と頭の肌が接する縁の頂点について、両側の UV を返す" },
#   "処理": ["頭の肌の頂点を位置で引けるようにする", "同じ位置にある顔の肌の頂点を集める"],
#   "引数": { "face": "素体の顔", "skull": "素体の体 (頭の肌を含む)" },
#   "戻り値": ["顔側の UV の一覧", "頭の肌側の UV の一覧"]
# }
def seam_uvs(face, skull):
    # 顔と頭の肌が同じ位置で接する頂点の UV を、組にして返す
    key = lambda o, i: tuple(round(x, 4) for x in o.matrix_world @ o.data.vertices[i].co)
    other = {key(skull, i): uv for i, uv in skin_uvs(skull, CFG["skin_material"])}
    pairs = [(uv, other[key(face, i)])
             for i, uv in skin_uvs(face, CFG["face_skin_material"]) if key(face, i) in other]
    return [p[0] for p in pairs], [p[1] for p in pairs]


# {
#   "責務": { "skin_uvs": "指定の材質の面が使う頂点番号と UV を返す" },
#   "処理": ["材質の一致する面の角を順に読む"],
#   "引数": { "ob": "オブジェクト", "key": "材質名の一部" },
#   "戻り値": { "pairs": "(頂点番号, UV) の一覧" }
# }
def skin_uvs(ob, key):
    me = ob.data
    # 指定の材質を使う面だけから、(頂点番号, UV) を集める
    index = me.materials.find(material_named(ob, key).name)
    layer = me.uv_layers.active.data
    return [(vertex, layer[loop].uv.copy()) for p in me.polygons if p.material_index == index
            for loop, vertex in zip(p.loop_indices, p.vertices)]


# {
#   "責務": { "color_at": "材質のテクスチャを UV の位置で読んだ色の中央値を返す" },
#   "処理": ["画素を読む", "中央値を取る"],
#   "引数": { "material": "材質", "uvs": "UV の一覧" },
#   "戻り値": { "rgb": "色の配列" }
# }
def color_at(material, uvs):
    V = maker()
    # UV は左下が原点なので、縦は反転して画素の行にする
    px = V.get_px(V.tex_of(material))
    h, w = px.shape[:2]
    return np.median(np.array(
        [px[int((1 - v % 1) * (h - 1)), int(u % 1 * (w - 1)), :3] for u, v in uvs]), axis=0)


# {
#   "責務": { "skin_tone": "素体の顔の色と、揃える先の体の色を返す" },
#   "処理": ["顔の縁の色を素体の顔テクスチャから読む", "同じ縁の色を体のテクスチャから読む (VRoid は UV の並びが共通)"],
#   "引数": { "face": "素体の顔", "skull": "素体の体", "body": "付ける先の体" },
#   "戻り値": ["素体の色", "体の色"]
# }
def skin_tone(face, skull, body):
    # 継ぎ目の同じ場所の色どうしを比べて、顔と体の肌色の差を測る
    face_uv, skull_uv = seam_uvs(face, skull)
    source = color_at(material_named(face, CFG["face_skin_material"]), face_uv)
    return source, color_at(material_named(body, CFG["skin_material"]), skull_uv)


# {
#   "責務": { "recolor": "画素の肌色を素体の色から体の色へ寄せる" },
#   "処理": ["暗くするチャンネルは掛け算", "明るくするチャンネルは指数 (白飛びしない)。指数は下限で止める"],
#   "引数": { "rgb": "画素の配列", "source": "素体の色", "target": "体の色" },
#   "戻り値": { "rgb": "色を合わせた配列" }
# }
def recolor(rgb, source, target):
    # 0 や 1 では対数や割り算が発散するので、少し内側に丸める
    source = np.clip(source, 0.004, 0.996)
    target = np.clip(target, 0.004, 0.996)
    # 暗くする分は倍率で、明るくする分はガンマで合わせる (白飛びさせないように)
    gain = np.minimum(target / source, 1.0)
    gamma = np.clip(np.log(target) / np.log(source), CFG["brighten_gamma_min"], 1.0)
    return (np.clip(rgb, 0, 1) ** gamma.astype(np.float32)) * gain.astype(np.float32)


# {
#   "責務": { "matched_material": "体の肌と同じ陰影で、色を合わせた顔の肌テクスチャを使う材質を作る" },
#   "処理": ["テクスチャの色を体に合わせる", "体の肌の材質を複製して画像を差し替える"],
#   "引数": { "donor": "素体の顔の肌の材質", "template": "体の肌の材質", "tone": "skin_tone の戻り値" },
#   "戻り値": { "material": "新しい材質" }
# }
def matched_material(donor, template, tone):
    V = maker()
    # 素体の画像の色を補正して、別の画像にする
    source = V.tex_of(donor)
    px = V.get_px(source)
    px[..., :3] = recolor(px[..., :3], *tone)
    image = V.new_img(source.name + "_match", px)
    # 体の材質を複製して画像だけ差し替え、体と同じ陰影にする
    material = template.copy()
    material.name = donor.name + "_match"
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            node.image = image
    return material


# {
#   "責務": { "is_toon": "体の材質が vr_maid のトゥーン材質かを返す" },
#   "処理": ["光の向きとの内積ノードを探す"],
#   "引数": { "material": "体の肌の材質" },
#   "戻り値": { "toon": "トゥーンなら True" }
# }
def is_toon(material):
    # 内積ノードを持つ材質はトゥーンとみなす
    return any(n.type == "VECT_MATH" and n.operation == "DOT_PRODUCT" for n in material.node_tree.nodes)


# {
#   "責務": { "color_factor": "読み込んだ VRM 材質が画像に掛けている色を返す" },
#   "処理": ["画像に繋がる乗算ノードの色を探す"],
#   "引数": { "material": "素体の材質" },
#   "戻り値": { "rgb": "掛ける色 (linear)。無ければ白" }
# }
def color_factor(material):
    for n in material.node_tree.nodes:
        # 乗算ノードの、つながっていない色入力が元の色味
        if n.type == "MIX" and n.blend_type == "MULTIPLY":
            value = next((i for i in n.inputs if i.type == "RGBA" and i.enabled and not i.is_linked), None)
            if value:
                return tuple(value.default_value)[:3]
    return (1, 1, 1)


# {
#   "責務": { "toon_material": "素体の材質を同じ画像のトゥーン材質にする" },
#   "処理": ["部位ごとの設定を選ぶ", "vr_maid.toon で作る"],
#   "引数": { "material": "素体の材質", "part": "face / hair / skull" },
#   "戻り値": { "material": "トゥーン材質" }
# }
def toon_material(material, part):
    V = maker()
    name = material.name
    # 髪は専用の設定、半透明の部位はブレンド、他は裏面を描かない
    if part == "hair" or CFG["back_hair_material"] in name:
        options = CFG["toon_hair"]
    elif any(k in name for k in CFG["toon_blend_parts"]):
        options = dict(CFG["toon_flat"], alpha="BLEND")
    else:
        options = dict(CFG["toon_flat"], cull=True)
    return V.toon(name + "_toon", img=V.tex_of(material), tint=color_factor(material), **options)


# {
#   "責務": { "toon_face_skin": "顔の肌を明るめの陰影のトゥーン材質にする" },
#   "処理": ["色合わせ済みの画像で vr_maid.toon を作る"],
#   "引数": { "matched": "色合わせ済みの材質" },
#   "戻り値": { "material": "トゥーン材質" }
# }
def toon_face_skin(matched):
    # 顔の肌は、専用のトゥーン設定にする
    V = maker()
    return V.toon(matched.name + "_toon", img=V.tex_of(matched), **CFG["toon_skin_face"])


# {
#   "責務": { "add_toon_outline": "体に輪郭線があるとき頭にも付ける" },
#   "処理": ["体の輪郭線の太さを読む", "vr_maid.add_outline を呼ぶ"],
#   "引数": { "parts": "頭の部品", "body": "体" },
#   "戻り値": []
# }
def add_toon_outline(parts, body):
    # 体に輪郭線があるときだけ、同じ太さで付ける
    mod = next((m for m in body.modifiers if m.type == "SOLIDIFY"), None)
    if mod:
        for name in ("skull", "hair"):
            maker().add_outline(parts[name], mod.thickness)


# {
#   "責務": { "dress_materials": "頭の材質を体の見た目と肌色に合わせる" },
#   "処理": ["頭の肌は体の肌の材質をそのまま使う (首の継ぎ目が一致する)", "顔の肌は色を合わせる", "体がトゥーンならほかの材質と輪郭線も合わせる"],
#   "引数": { "parts": "頭の部品", "body": "体", "tone": "skin_tone の戻り値" },
#   "戻り値": []
# }
def dress_materials(parts, body, tone):
    # 体の肌の材質を基準にし、体がトゥーンなら部品もトゥーンにする
    template = material_named(body, CFG["skin_material"])
    toon = is_toon(template)
    for part, ob in parts.items():
        for i, m in enumerate(ob.data.materials):
            # 顔の肌は色を合わせた画像にし、他の肌は体の材質をそのまま使う
            # 素体の材質を、顔の肌・その他の肌・それ以外で置き換える
            if CFG["face_skin_material"] in m.name:
                new = matched_material(m, template, tone)
                ob.data.materials[i] = toon_face_skin(new) if toon else new
            elif CFG["skin_material"] in m.name:
                ob.data.materials[i] = template
            elif toon:
                ob.data.materials[i] = toon_material(m, part)
    if toon:
        add_toon_outline(parts, body)


# ===== 後片付けと体型の退避 =====

# {
#   "責務": { "remove_donor": "読み込んだ素体のうち使わない物を消す" },
#   "処理": ["部品以外のオブジェクトを削除する"],
#   "引数": { "donor": "import_vrm の戻り値", "keep": "残す部品" },
#   "戻り値": []
# }
def remove_donor(donor, keep):
    # 素体から読み込んだ物のうち、使わない物を消す
    keep = set(keep)
    for o in donor["_all"]:
        if o not in keep:
            bpy.data.objects.remove(o)


# ---------------------------------------------------------------- 付け替え
# {
#   "責務": { "rest_body": "体型調整をいったん元に戻す (頭を元の形の体に合わせるため)" },
#   "処理": ["調整値を覚える", "vr_body で既定値にする"],
#   "引数": { "arm": "体の Armature" },
#   "戻り値": { "saved": "戻す調整値。未調整の blend は None" }
# }
def rest_body(arm):
    # 体型調整できる体でなければ、何もしない
    if not arm.get("vrb"):
        return None
    import vr_body
    saved = vr_body.params(arm)
    # 頭は元の体型に合わせて作るので、一度戻して値を返す
    vr_body._cache.clear()
    vr_body.apply(arm, height=None, **{n: 1.0 for n in vr_body.RATIOS})
    return saved


# {
#   "責務": { "restore_body": "足した頭を体型調整の対象に登録して調整値を戻す" },
#   "処理": ["元の形を記録し直す", "覚えた調整値を適用する"],
#   "引数": { "arm": "体の Armature", "saved": "rest_body の戻り値" },
#   "戻り値": []
# }
def restore_body(arm, saved):
    if saved is None:
        return
    import vr_body
    # 新しく作った頭も体型変形の対象になるように、元の形を記録し直す
    vr_body._remember(arm)
    vr_body._cache.clear()
    vr_body.apply(arm, **saved)


# {
#   "責務": { "build_head": "頭のコレクションを作る" },
#   "処理": ["コレクションを作る", "heads/<key>.py の build を呼ぶ"],
#   "引数": { "arm": "体の Armature", "body": "体", "key": "頭のキー" },
#   "戻り値": { "coll": "作ったコレクション" }
# }
def build_head(arm, body, key):
    module = load_head_module(key)
    # 元の体型に戻してから作り、終わったら体型を戻す
    saved = rest_body(arm)
    coll = bpy.data.collections.new(PREFIX + key)
    bpy.context.scene.collection.children.link(coll)
    # 頭の作り方は heads/<key>.py が決める
    module.build(HeadBuilder(arm, body, key, coll))
    restore_body(arm, saved)
    return coll


# ===== 付け替え =====

# {
#   "責務": { "show_only": "指定した頭のコレクションだけを表示する" },
#   "処理": ["head_ コレクションの表示を切り替える"],
#   "引数": { "name": "表示するコレクション名。空なら全部隠す" },
#   "戻り値": []
# }
def show_only(name):
    for c in bpy.data.collections:
        if c.name.startswith(PREFIX):
            # 指定の名前以外の頭を隠す。"" なら全部隠す
            c.hide_render = c.hide_viewport = c.name != name


# {
#   "責務": { "swap": "体の頭を指定の頭に付け替える" },
#   "処理": ["もとの頭を隠す", "まだ無ければ頭を作る", "その頭だけ表示する"],
#   "引数": { "arm": "体の Armature", "key": "頭のキー" },
#   "戻り値": { "coll": "表示した頭のコレクション" }
# }
def swap(arm, key):
    body = find_body(arm)
    # 先に元の頭を隠し、一度作った頭は作り直さず表示を切り替える
    hide_original_head(arm, body)
    coll = bpy.data.collections.get(PREFIX + key) or build_head(arm, body, key)
    show_only(coll.name)
    return coll


# {
#   "責務": { "restore": "体のもとの頭に戻す" },
#   "処理": ["付け替えた頭を隠す", "もとの頭を表示する"],
#   "引数": { "arm": "体の Armature" },
#   "戻り値": []
# }
def restore(arm):
    # 元の頭に戻すときは、どの付け替えた頭も表示しない
    show_only("")
    show_original_head(find_body(arm))
