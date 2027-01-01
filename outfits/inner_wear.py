# 下着を着せる側。inner_templates/*.py (NAME と build(f)) を読み込み、選んだ型を着せる。服の outfits.py にあたる。
"""着せる処理がまだ未実装なため実装する必要あり
骨への追従とコレクションへの配置が必要。
"""
import contextlib
import importlib.util
import json
import os

import bmesh
import bpy

import outfit_templates

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inner_templates")
DEFAULT = "basic"
# 画面で変えた下着の形を保存する、骨格の属性名
SHAPE_KEY = "du_underwear"
# 肌を抜く前の体のメッシュを控える、体の属性名
FULL_KEY = "du_full_mesh"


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
#   "責務": {"_merge": "辞書の中身を重ねる"},
#   "処理": ["辞書同士は中へ進み、それ以外は上書きする"],
#   "引数": {"base": "重ねられる辞書", "changed": "重ねる辞書"},
#   "戻り値": []
# }
def _merge(base, changed):
    for k, v in changed.items():
        if isinstance(v, dict):
            _merge(base[k], v)
        else:
            base[k] = v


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
    module = load_template(key)
    # 画面で変えた値は骨格に保存してある。型の設定に重ねてから作る
    for name, changed in json.loads(arm.get(SHAPE_KEY, "{}")).items():
        _merge(module.CFG["本体"][name], changed)
    # 下着は肌の複製から作るので、肌を抜いた素体では抜く前の形を使う
    with full_skin(body):
        module.build(outfit_templates.Fit(V, arm, body, coll, "underwear"))
    for ob in list(coll.objects):
        if any(part in ob.name for part in hidden):
            bpy.data.objects.remove(ob)
    return coll


# {
#   "責務": {"full_skin": "体を一時的に、肌を抜く前の形にする"},
#   "処理": ["控えがあればメッシュを差し替える", "終わったら元に戻す"],
#   "引数": {"body": "体のオブジェクト"},
#   "戻り値": []
# }
@contextlib.contextmanager
def full_skin(body):
    current, full = body.data, body.get(FULL_KEY)
    if full:
        body.data = full
    try:
        yield
    finally:
        body.data = current


# {
#   "責務": {"is_hollow": "下着の下の肌がもう抜けているかを返す"},
#   "処理": ["抜く範囲に肌の面が残っているかを見る"],
#   "引数": {"body": "体のオブジェクト", "key": "型のキー"},
#   "戻り値": {"hollow": "抜けていれば True"}
# }
def is_hollow(body, key=DEFAULT):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    found = _covered_faces(body, bm, key)
    bm.free()
    return not found


# {
#   "責務": {"_covered_faces": "下着の下にあたる肌の面を選ぶ"},
#   "処理": ["型の「肌を作らない範囲」を読む", "胸と腰の範囲にある肌の面を集める"],
#   "引数": {"body": "体のオブジェクト", "bm": "体の BMesh", "key": "型のキー"},
#   "戻り値": {"faces": "範囲内の面"}
# }
def _covered_faces(body, bm, key):
    area = load_template(key).CFG["肌を作らない範囲"]
    skin = {i for i, m in enumerate(body.data.materials) if "SKIN" in m.name}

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

    return [f for f in bm.faces if f.material_index in skin and covered(f)]


# {
#   "責務": {"is_hollow": "下着の下の肌がもう抜けているかを返す"},
#   "処理": ["抜く範囲に肌の面が残っているかを見る"],
#   "引数": {"body": "体のオブジェクト", "key": "型のキー"},
#   "戻り値": {"hollow": "抜けていれば True"}
# }
def is_hollow(body, key=DEFAULT):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    found = _covered_faces(body, bm, key)
    bm.free()
    return not found


# {
#   "責務": {"hollow_skin": "下着の下にあたる肌の面をなくす"},
#   "処理": ["抜く前の形を控える", "範囲の面を消す"],
#   "引数": {"body": "体のオブジェクト", "key": "型のキー"},
#   "戻り値": []
# }
def hollow_skin(body, key=DEFAULT):
    # 服や下着を作り直せるように、最初に抜く前の形を控える (体と一緒に保存される)
    if FULL_KEY not in body:
        full = body.data.copy()
        full.name = "Body_full"
        body[FULL_KEY] = full
    bm = bmesh.new()
    bm.from_mesh(body.data)
    drop = _covered_faces(body, bm, key)
    print("HOLLOW", len(drop), "faces")
    # 頂点は残して面だけ消す。頂点の番号が変わると表情や体型調整がずれる
    bmesh.ops.delete(bm, context="FACES_ONLY", geom=drop)
    bm.to_mesh(body.data)
    bm.free()
