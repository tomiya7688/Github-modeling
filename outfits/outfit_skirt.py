# 作った後のスカートの丈・広がり・厚みの変更。
# このファイルにあるもの: has_skirt, get_skirt, _rebuild_keeping, set_skirt, set_length
import json
import garment_adjust as ga
from outfit_context import _coll, _ctx
from outfit_recolor import add_decor, list_decor, set_part
from outfit_build import build_outfit


# {
#   "責務": {"has_skirt": "衣装にスカートがあるか調べる"},
#   "処理": ["skirt か hem の部品を探す"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": {"result": "衣装にスカートがあるか調べる"}
# }
def has_skirt(key):
    # skirt か hem の部品があればスカートとみなす
    c = _coll(key)
    return bool(c) and any(o.get("part") in ("skirt", "hem") for o in c.objects)


# {
#   "責務": {"get_skirt": "指定中のスカートの調整値を返す"},
#   "処理": ["記録を読む"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": {"result": "指定中のスカートの調整値を返した値"}
# }
def get_skirt(key):
    """指定中の {length, flare, thickness} (指定していない項目は無い)。"""
    c = _coll(key)
    # 指定が無ければ空の辞書
    return json.loads(c.get("skirt", "{}")) if c else {}


# {
#   "責務": {"_rebuild_keeping": "衣装を作り直し、後から付けた色柄と飾りを戻す"},
#   "処理": ["記録を控える", "作り直す", "色柄と飾りを付け直す"],
#   "引数": {"coll": "衣装のコレクション", "key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx"},
#   "戻り値": []
# }
def _rebuild_keeping(coll, key, ctx):
    parts, decor = json.loads(coll.get("parts", "{}")), json.loads(coll.get("decor", "{}"))
    # 作り直すと後からの編集が消えるので、控えておいた指定を順に適用する
    build_outfit(key, ctx, rebuild=True)
    for part, spec in parts.items():
        set_part(key, ctx, part, **spec)
    for did, spec in decor.items():                       # 型に無い (後から足した) 飾りを付け直す
        if did not in list_decor(key):
            try:
                add_decor(key, ctx, spec)
            except ValueError:
                pass


# {
#   "責務": {"set_skirt": "スカートの丈・広がり・厚みを調整する"},
#   "処理": ["指定を記録する", "衣装を作り直す"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "length": "丈", "flare": "裾の広がり", "thickness": "厚み (m)", "reset": "指定を元に戻すか"},
#   "戻り値": {"result": "スカートの丈・広がり・厚みを調整した結果"}
# }
def set_skirt(key, ctx, length=None, flare=None, thickness=None, reset=False):
    """スカートを同じデザインのまま調整する。指定しない項目は今のまま。reset=True で元に戻す。
    length: 0 = スカートなし、0 〜 1 で連続 (0 に近いと腰の飾り、約0.27 が太もも中ほど、1 = 床すれすれ)。
    flare: 裾の広がり (m, 0 = タイト 〜 0.35)。長い丈では脚が通る最小値より狭くしない。
    thickness: 布の厚み (m, 0 〜 0.02)。"""
    ctx = _ctx(ctx)
    coll = build_outfit(key, ctx)
    if not has_skirt(key):
        return False
    opts = {} if reset else get_skirt(key)
    if length is not None or reset:                    # 丈を選び直したら実寸の指定は捨てる
        ga.clear(coll, "skirt", "length")
    # 指定できる範囲 (m) に切り詰める
    for n, v, hi in (("length", length, 1.0), ("flare", flare, 0.35), ("thickness", thickness, 0.02)):
        if v is not None:
            # 指定した項目だけを上書きする
            opts[n] = min(max(float(v), 0.0), hi)
    coll["skirt"] = json.dumps(opts)
    _rebuild_keeping(coll, key, ctx)
    return True


# {
#   "責務": {"set_length": "スカート丈だけを変える"},
#   "処理": ["set_skirt を呼ぶ"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "value": "指定する値"},
#   "戻り値": {"result": "スカート丈だけを変える"}
# }
def set_length(key, ctx, value):
    # 丈だけを指定する入口
    return set_skirt(key, ctx, length=value)
