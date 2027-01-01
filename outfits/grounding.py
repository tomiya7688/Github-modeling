# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   outfits.build_outfit が、作る前に reset、作った後に apply を呼ぶ。apply は reset → lowest_z → 全体を上下
#   reset: 接地のために動かした分を元に戻す
#   lowest_z: 表示中の靴の一番低い高さを測る (靴が無ければ体)
#   apply: キャラを靴の底が床に着く高さへ動かす
# ################################################################
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
# 靴の底 (裸足なら足の裏) が床 z=0 に着くよう、キャラ全体を上下させる
import bpy

KEY = "ground_dz"                     # 動かした量を物に覚えさせる名前
MOVABLE = {"ARMATURE", "MESH", "EMPTY", "CURVE"}


# {
#   "責務": {"reset": "接地のために動かした分を元に戻す"},
#   "処理": ["覚えた量を持つ物の高さを戻す"],
#   "引数": {},
#   "戻り値": []
# }
def reset():
    # 前に動かした分を元へ戻す
    for o in bpy.data.objects:
        if KEY in o:
            o.location.z -= o[KEY]
            del o[KEY]
    bpy.context.view_layer.update()


# {
#   "責務": {"lowest_z": "表示中の靴の一番低い高さを測る (靴が無ければ体)"},
#   "処理": ["靴の部品を集める", "無ければ体を使う", "世界座標の最小の高さを取る"],
#   "引数": {},
#   "戻り値": {"z": "一番低い高さ。測る物が無ければ None"}
# }
def lowest_z():
    meshes = [o for o in bpy.context.view_layer.objects if o.type == "MESH" and not o.hide_render]
    # 靴があれば靴の底、無ければ体の足裏を基準にする
    targets = [o for o in meshes if "shoe" in o.name] or [o for o in meshes if o.name == "Body"]
    zs = [(o.matrix_world @ v.co).z for o in targets for v in o.data.vertices]
    return min(zs) if zs else None


# {
#   "責務": {"apply": "キャラを靴の底が床に着く高さへ動かす"},
#   "処理": ["前の移動を戻す", "一番低い高さを測る", "親を持たない物をまとめて動かす"],
#   "引数": {},
#   "戻り値": {"dz": "動かした量 (m)"}
# }
def apply():
    # 二重に動かさないように、一度戻してから測る
    reset()
    low = lowest_z()
    if low is None:
        return 0.0
    # 親の無い物だけを動かす (子は親に付いてくる)
    for o in bpy.data.objects:
        if o.parent is None and o.type in MOVABLE:
            o.location.z -= low
            o[KEY] = -low
    bpy.context.view_layer.update()
    return -low
