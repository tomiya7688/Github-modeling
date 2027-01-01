# 素体が最初から持っている髪を、切り替えられる髪型「元の髪」にする。猫耳は残す。
#
# ===== このファイルの地図 =====
# separate: 元の髪を "hair_original" に移し、耳の面を別の物にする
# adopt: 準備済みで保存した素体にも、後から同じ分け方をする
import bmesh
import bpy

# 髪型のキーと表示名
KEY, LABEL = "original", "元の髪"
# VRoid の髪の材質名に含まれる文字と、その中で耳にあたる材質の文字
HAIR_WORD, EAR_WORD = "_Hair_", "HAIR_02"
EAR_NAME = "original_hair_ears"


# {
#   "責務": {"_delete_faces": "材質が条件に合う面を消す"},
#   "処理": ["面の材質名を調べて消し、残った孤立した頂点も消える"],
#   "引数": {"ob": "オブジェクト", "ears": "True なら耳の面を消し、False なら耳以外を消す"},
#   "戻り値": []
# }
def _delete_faces(ob, ears):
    me = ob.data
    ear = {i for i, m in enumerate(me.materials) if m and EAR_WORD in m.name}
    bm = bmesh.new()
    bm.from_mesh(me)
    drop = [f for f in bm.faces if (f.material_index in ear) == ears]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(me)
    bm.free()


# {
#   "責務": {"_is_original": "元の髪のメッシュかを調べる"},
#   "処理": ["髪型や頭の一覧に入っていない", "耳でない髪の面がある"],
#   "引数": {"ob": "オブジェクト"},
#   "戻り値": {"found": "元の髪なら True"}
# }
def _is_original(ob):
    if ob.type != "MESH" or any(c.name.startswith(("hair_", "head_")) for c in ob.users_collection):
        return False
    mats = ob.data.materials
    used = {p.material_index for p in ob.data.polygons}
    return any(mats[i] and HAIR_WORD in mats[i].name and EAR_WORD not in mats[i].name for i in used if i < len(mats))


# {
#   "責務": {"separate": "元の髪を髪型の1つにする"},
#   "処理": ["元の髪を探す", "耳の面を別の物に写す", "髪は hair_original に移す"],
#   "引数": {},
#   "戻り値": {"found": "hair_original があれば True"}
# }
def separate():
    if bpy.data.collections.get("hair_" + KEY):
        return True
    found = [o for o in bpy.context.scene.collection.all_objects if _is_original(o)]
    if not found:
        return False
    coll = bpy.data.collections.new("hair_" + KEY)
    bpy.context.scene.collection.children.link(coll)
    for ob in found:
        if any(m and EAR_WORD in m.name for m in ob.data.materials):
            # 耳は髪型を切り替えても残すので、同じ場所に別の物として置く
            ears = ob.copy()
            ears.data = ob.data.copy()
            ears.name = EAR_NAME
            for c in ob.users_collection:
                c.objects.link(ears)
            _delete_faces(ears, ears=False)
            _delete_faces(ob, ears=True)
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
    return True


# {
#   "責務": {"adopt": "準備済みの素体の元の髪を分ける"},
#   "処理": ["まだ分けていなければ分ける", "別の髪型を選んでいれば元の髪を隠し、無ければ元の髪を選んだことにする"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"changed": "今回分けたら True"}
# }
def adopt(arm):
    if bpy.data.collections.get("hair_" + KEY) or not separate():
        return False
    coll = bpy.data.collections["hair_" + KEY]
    hair = dict(arm.get("du_hair", {}))
    # 選んでいる髪型が作ってあるなら、元の髪は重なるので隠す
    if hair.get("key") != KEY and bpy.data.collections.get("hair_" + hair.get("key", "")):
        coll.hide_viewport = coll.hide_render = True
    elif hair:
        hair["key"] = KEY
        arm["du_hair"] = hair
    return True
