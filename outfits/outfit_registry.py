# templates/ の衣装を読み込んで一覧に登録する。
# このファイルにあるもの: refresh
import os
import sys
import importlib.util
import traceback
from outfit_state import OUTFITS, ROOT, _BUILDERS


# {
#   "責務": {"refresh": "templates を読み直して衣装の一覧を作る"},
#   "処理": ["py を読み込む", "並び順に登録する"],
#   "引数": {},
#   "戻り値": {"OUTFITS": "{キー: 表示名}"}
# }
def refresh():
    """templates/*.py を読み直して OUTFITS を作り直す。衣装はすべて同じ仕組み (NAME と build) で登録する。"""
    OUTFITS.clear()
    _BUILDERS.clear()
    d = os.path.join(ROOT, "templates")
    found = []                                          # (並び順, キー, 表示名, 組み立て関数)
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        key, ext = os.path.splitext(fn)
        # _ で始まるファイルは一覧に出さない
        if ext != ".py" or key.startswith("_"):
            continue
        old = sys.dont_write_bytecode
        try:
            # templates に __pycache__ を作らないようにする
            sys.dont_write_bytecode = True
            spec = importlib.util.spec_from_file_location("outfit_user_" + key, os.path.join(d, fn))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            found.append((getattr(mod, "ORDER", 100), key, str(getattr(mod, "NAME", key)), mod.build))
        except Exception:                               # 1 つ壊れていても他は使えるように
            print("OUTFIT TEMPLATE ERROR", fn)
            traceback.print_exc()
        finally:
            sys.dont_write_bytecode = old
    # ORDER の小さい順、同じならキー順に並べる
    for _, key, name, build in sorted(found, key=lambda x: x[:2]):
        OUTFITS[key], _BUILDERS[key] = name, build
    return OUTFITS
