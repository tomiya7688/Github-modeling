# 下着を着せる側。inner_templates/*.py (NAME と build(f)) を読み込み、選んだ型を着せる。服の outfits.py にあたる。
"""着せる処理がまだ未実装なため実装する必要あり
骨への追従とコレクションへの配置が必要。
"""
import importlib.util
import os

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
