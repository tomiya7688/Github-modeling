# 下着を着せる側。inner_templates/*.py (NAME と build(f)) を読み込み、選んだ型を着せる。服の outfits.py にあたる。
"""着せる処理がまだ未実装なため実装する必要あり
骨への追従とコレクションへの配置が必要。
"""
import importlib.util
import os

import bmesh
import bpy

import outfit_templates

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inner_templates")
DEFAULT = "basic"


# {
#   "責務": {"load_template": "下着の型を読み込む"},
#   "処理": ["inner_templates の指定の .py を読み込む"],
#   "引数": {"key": "型のキー (ファイル名)"},
#   "戻り値": {"module": "NAME と build(f) を持つモジュール"}
# }
def load_template(key):
    # 服の型とキーが重なっても混ざらないように、モジュール名に inner_ を付ける
    spec = importlib.util.spec_from_file_location("inner_" + key, os.path.join(TEMPLATE_DIR, key + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# {
#   "責務": {"wear": "下着の型を選んで着せる"},
#   "処理": ["underwear コレクションを作る", "型の build(f) を呼ぶ", "衣装で隠す部品を外す"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "body": "体のメッシュ", "key": "型のキー", "hidden": "外す部品名の一部の一覧"},
#   "戻り値": {"coll": "underwear コレクション"}
# }
def wear(V, arm, body, key=DEFAULT, hidden=()):
    # 着脱できるようにコレクション "underwear" にまとめる。体型調整への登録は他の服と同じ仕組みが行う
    coll = bpy.data.collections.new("underwear")
    bpy.context.scene.collection.children.link(coll)
    load_template(key).build(outfit_templates.Fit(V, arm, body, coll, "underwear"))
    for ob in list(coll.objects):
        if any(part in ob.name for part in hidden):
            bpy.data.objects.remove(ob)
    return coll


# {
#   "責務": {"hollow_skin": "下着の下にあたる肌の面をなくす"},
#   "処理": ["型の「肌を作らない範囲」を読む", "胸と腰の範囲にある肌の面を消す"],
#   "引数": {"body": "体のメッシュ", "key": "型のキー"},
#   "戻り値": []
# }
def hollow_skin(body, key=DEFAULT):
    area = load_template(key).CFG["肌を作らない範囲"]
    skin = {i for i, m in enumerate(body.data.materials) if "SKIN" in m.name}
    bm = bmesh.new()
    bm.from_mesh(body.data)

    # {
    #   "責務": {"covered": "面が下着の内側かを判定する"},
    #   "処理": ["面の中心を腰と胸の範囲と比べる"],
    #   "引数": {"f": "面"},
    #   "戻り値": {"inside": "内側なら True"}
    # }
    def covered(f):
        c = f.calc_center_median()
        # 腰は脚ぐりに合わせて、中央から離れるほど下端を上げる
        side = max(abs(c.x) - area["脚ぐりの開始幅"], 0.0)
        low = area["腰の下端"] + area["脚ぐりの傾き"] * side + area["下端の余白"]
        hips = low <= c.z <= area["腰の上端"] and abs(c.x) < area["腰の幅"]
        chest = area["胸の下端"] <= c.z <= area["胸の上端"] and abs(c.x) < area["胸の幅"]
        return hips or chest

    drop = [f for f in bm.faces if f.material_index in skin and covered(f)]
    print("HOLLOW", len(drop), "faces")
    # 頂点は残して面だけ消す。頂点の番号が変わると表情や体型調整がずれる
    bmesh.ops.delete(bm, context="FACES_ONLY", geom=drop)
    bm.to_mesh(body.data)
    bm.free()
