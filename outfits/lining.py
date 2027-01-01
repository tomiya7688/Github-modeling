# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   set_lining → remove_lining → _make_lining (スカートごと)
#   set_lining: 衣装のスカートに裏地を付ける、または外す
#   remove_lining: 裏地を外す
#   _make_lining: 表地を写して少し内側へ寄せた裏地を作る
# ################################################################
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
# スカートの裏地を付け外しする部品
import bpy
from mathutils import Vector

GAP = 0.0012          # 表地と裏地の間 (m)
SUFFIX = "_lining"


# {
#   "責務": { "set_lining": "衣装のスカートに裏地を付ける、または外す" },
#   "処理": ["今ある裏地を消す", "付ける指定ならスカートと裾の段ごとに裏地を作る"],
#   "引数": { "coll": "衣装のコレクション", "on": "True で付ける、False で外す", "cy": "胴の前後中心" },
#   "戻り値": { "linings": "作った裏地のオブジェクトの列" },
#   "副作用": { "coll": "裏地のオブジェクトが増減する" }
# }
def set_lining(coll, on, cy=0.0):
    # 前の裏地を消してから、指定があればスカートに付け直す
    remove_lining(coll)
    if not on:
        return []
    targets = [o for o in coll.objects if o.type == "MESH" and o.get("part") == "skirt"]
    return [_make_lining(coll, o, cy) for o in targets]


# {
#   "責務": { "remove_lining": "裏地を外す" },
#   "処理": ["裏地の印が付いたオブジェクトとメッシュを消す"],
#   "引数": { "coll": "衣装のコレクション" },
#   "戻り値": [],
#   "副作用": { "coll": "裏地が消える" }
# }
def remove_lining(coll):
    # lining の目印があるオブジェクトと、使われなくなったメッシュを消す
    for o in [o for o in coll.objects if o.get("lining")]:
        mesh = o.data
        bpy.data.objects.remove(o)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)


# {
#   "責務": { "_make_lining": "表地を写して少し内側へ寄せた裏地を作る" },
#   "処理": ["表地を複製する", "形と表情キーを内側へ寄せる", "コレクションへ入れる"],
#   "引数": { "coll": "衣装のコレクション", "outer": "表地のオブジェクト", "cy": "胴の前後中心" },
#   "戻り値": { "inner": "裏地のオブジェクト" }
# }
def _make_lining(coll, outer, cy):
    # 表地を複製して、裏地の目印と部品名を付ける
    inner = outer.copy()
    inner.data = outer.data.copy()
    inner.name = outer.name + SUFFIX
    inner["lining"] = True
    inner["part"] = "lining"
    # シェイプキーの形も同じだけ内側へ寄せる
    keys = inner.data.shape_keys
    layers = [k.data for k in keys.key_blocks] if keys else []
    for points in [inner.data.vertices] + layers:
        for point in points:
            # 高さは変えず、体の中心軸へ向けて GAP だけ寄せる
            away = Vector((point.co.x, point.co.y - cy, 0.0))
            if away.length > GAP:
                point.co = point.co - away.normalized() * GAP
    coll.objects.link(inner)
    return inner
