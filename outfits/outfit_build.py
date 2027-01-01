# 衣装を組み立てる。
# このファイルにあるもの: _forget_dead_materials, _apply_parts_decor, build_outfit, combine
import bpy
import json
import outfit_templates as T
import outfit_decor as D
import grounding
from outfit_state import OUTFITS, _BUILDERS
from outfit_skirt_shape import _adjust_skirt, hide_drawers, is_fluffy
from outfit_context import _coll, _ctx, _plain, _restore, _track


# {
#   "責務": {"_forget_dead_materials": "開き直した blend の古い材質を忘れる"},
#   "処理": ["参照が切れた材質を記録から消す"],
#   "引数": {"V": "材質や部品を作る補助モジュール"},
#   "戻り値": []
# }
def _forget_dead_materials(V):
    """開き直した blend の古い材質は忘れる。"""
    for k, m in list(getattr(V, "MATS", {}).items()):
        try:
            # 消された材質を参照すると例外になるので、辞書から外す
            m.name
        except ReferenceError:
            del V.MATS[k]


# {
#   "責務": {"_apply_parts_decor": "型が指定した部品の色柄と飾りを付ける"},
#   "処理": ["色柄を適用して記録する", "飾りを作って記録する"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "coll": "衣装のコレクション"},
#   "戻り値": []
# }
def _apply_parts_decor(f, coll):
    # 色柄は、部品名が合うすべてのオブジェクトに適用する
    for part, spec in f.parts.items():
        for o in coll.objects:
            if D.part_matches(o.get("part", "other"), part):
                D.apply_part(f, o, spec)
    # 作り直しの後で復元できるように、指定をコレクションに控える
    coll["parts"] = json.dumps(f.parts, ensure_ascii=False)
    entries = {}
    for i, spec in enumerate(f.decor):
        # 型が指定した飾りの ID は d0 からの連番
        D.add(f, spec, "d%d" % i)
        entries["d%d" % i] = spec
    coll["decor"] = json.dumps(entries, ensure_ascii=False)


# {
#   "責務": {"build_outfit": "衣装を作ってそのコレクションを返す"},
#   "処理": ["作成済みなら返す", "素の体型で作る", "調整と部品指定を適用する"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "rebuild": "作り直すか"},
#   "戻り値": {"coll": "衣装のコレクション"}
# }
def build_outfit(key, ctx, rebuild=False):
    """衣装 key を作ってコレクション outfit_<key> を返す。作成済みならそのまま返す。"""
    coll = _coll(key)
    # 中身があれば作り直さない
    if coll and len(coll.objects) and not rebuild:
        return coll
    if key not in _BUILDERS:
        raise KeyError("衣装 %r はありません: %s" % (key, ", ".join(OUTFITS)))
    coll = _coll(key, create=True)
    for o in list(coll.objects):
        bpy.data.objects.remove(o)
    ctx = _ctx(ctx)
    grounding.reset()                 # 服は元の高さで作る
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        opts = json.loads(coll.get("skirt", "{}"))
        # GUI で指定した丈・広がり・厚みは Fit に渡し、型の skirt に反映させる
        f.length, f.flare, f.thickness = (opts.get(n) for n in ("length", "flare", "thickness"))
        _forget_dead_materials(f.V)
        _BUILDERS[key](f)
        # 型の関数を使わないスカートは、作った後で形を直す
        if opts:
            _adjust_skirt(f, opts)
        # ふんわりしたスカートの衣装には、服としてドロワーズを重ねる (下着ではない)
        if key != "drawers" and is_fluffy(coll):
            _BUILDERS["drawers"](f)
        # 体に密着させる服は、外へ押し出すと形が変わるので後処理をしない
        if not getattr(_BUILDERS[key], "skin_tight", False):
            T.clear_under(f, list(coll.objects))
            T.tuck_under_outer(list(coll.objects), f.cy)
            T.bridge_chest([o for o in coll.objects if o.get("part") == "body"], f.z(1.19),
                           f.z(1.32), f.cy)
            T.sit_keys(f, list(coll.objects))
        _apply_parts_decor(f, coll)
        # 以前の作りで保存した素体は下着にドロワーズがあるので、二重にならないよう隠す
        hide_drawers(True)
        _track(ctx.arm, coll.objects)
    finally:
        _restore(ctx.arm, saved)
    grounding.apply()                 # 靴の底を床に着ける
    return coll


# ================================================================ 衣装一覧の登録と組み立て
# ---------------------------------------------------------------- 衣装の登録と組み立て
# {
#   "責務": {"combine": "上と下を選んで 1 着の衣装にして作る"},
#   "処理": ["組み立て関数を登録する", "作り直す"],
#   "引数": {"ctx": "体・骨・頭などをまとめた Ctx", "key": "衣装のキー", "top": "上着の胴のオブジェクト", "bottom": "裾の高さ", "top_color": "上の色", "bottom_color": "下の色", "shoes": "靴の形 (空なら靴なし)", "socks": "靴下を付けるか", "name": "作る部品の名前の接頭辞"},
#   "戻り値": {"result": "上と下を選んで 1 着の衣装にして作ったもの"}
# }
def combine(ctx, key, top="plain", bottom="mini_pleats", top_color=None, bottom_color=None,
            shoes="loafer",
            socks=True, name=None):
    """上と下を別々に選んで 1 着にする (T.TOPS / T.BOTTOMS)。"""
    # {
    #   "責務": {"build": "選んだ上下と靴下と靴を作る"},
    #   "処理": ["順に型を呼ぶ"],
    #   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
    #   "戻り値": []
    # }
    def build(f):
        T.TOPS[top][1](f, **({"color": top_color} if top_color else {}))
        # 色の指定が無いときは型の既定の色を使う
        T.BOTTOMS[bottom][1](f, **({"color": bottom_color} if bottom_color else {}))
        if socks:
            T.socks(f, top_z=0.30)
        if shoes:
            T.shoes(f, color=(92, 60, 66), style=shoes)
    # 一覧に登録してから、同じキーがあっても作り直す
    OUTFITS[key], _BUILDERS[key] = name or "%s + %s" % (T.TOPS[top][0], T.BOTTOMS[bottom][0]), build
    return build_outfit(key, ctx, rebuild=True)
