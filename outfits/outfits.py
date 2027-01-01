# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   読み込み時: refresh() が templates/*.py を一覧 OUTFITS に登録する
#   build_outfit: _plain (基準の体型へ戻す) → T.Fit → 型の build(f) → 下着よけの直し → _apply_parts_decor → _restore → 靴を床に合わせる
#   set_size: follow_underwear → vb.apply → refresh_patterns
#
# [共通の入れ物と体型の出し入れ]
#   Ctx: 衣装作りに必要な体側の参照をまとめる
#     .__init__: Ctx を初期化する
#   _ctx: 渡された ctx を補助モジュールを持つ Ctx にそろえる
#   _coll: 衣装のコレクションを取得し、必要なら作る
#   _track: 後から作った服を体型調整の対象に入れる
#   _plain: 変えてある体型を素に戻す
#   _restore: 控えた体型を適用し直す
#   refresh_patterns: 柄を今の形に貼り直す
#
# [下着の追従と体型の変更]
#   follow_underwear: 下着の付属品にウェイトを付けて体に追従させる
#   set_size: 体型を変えて服・柄・飾りも追従させる
#
# [衣装一覧の登録と組み立て]
#   combine: 上と下を選んで 1 着の衣装にして作る
#   refresh: templates を読み直して衣装の一覧を作る
#   _forget_dead_materials: 開き直した blend の古い材質を忘れる
#   _apply_parts_decor: 型が指定した部品の色柄と飾りを付ける
#   build_outfit: 衣装を作ってそのコレクションを返す
#
# [スカートの判定と丈の調整]
#   is_fluffy: 衣装のスカートがふわっと広がる形か調べる
#   hide_drawers: ドロワーズの表示を切り替える (ショーツは変えない)
#   has_skirt: 衣装にスカートがあるか調べる
#   get_skirt: 指定中のスカートの調整値を返す
#   _rebuild_keeping: 衣装を作り直し、後から付けた色柄と飾りを戻す
#   set_skirt: スカートの丈・広がり・厚みを調整する
#   set_length: スカート丈だけを変える
#   _widen_skirt: スカートの裾の広がりと厚みを座標に反映する
#   _reshape_skirt: 垂れる服の頂点を新しい丈と広がりへ動かす
#   _adjust_skirt: 作り終えた衣装のスカートを指定に合わせる
#
# [服の下に隠れる肌と下着を消す]
#   _cover_tree: 下の体を隠せる服の当たり判定を作る
#   update_cover: 服に覆われた体と下着を隠す
#
# [表示の切り替えと色柄・飾りの編集]
#   show: 指定の衣装だけを表示する
#   list_parts: 衣装の部品の一覧を返す
#   _edit: 作成済みの衣装を素の体型で編集する
#   set_part: 部品の色と柄を変える
#   list_decor: 衣装の飾りの一覧を返す
#   add_decor: 飾りを 1 件足す
#   remove_decor: 指定 ID の飾りを消す
#
# [手作りメッシュを衣装にする]
#   _push_outside: 肌にめり込む頂点を外へ出す
#   fit_to_body: 手作りのメッシュを体に沿わせて衣装に入れる
#   wear_base_set: 素体に下着を着せてから、指定の服を着せる
# ################################################################
# 着せ替えの衣装を管理する。
# templates の登録、組み立て、体型と丈の調整、色柄と飾りの編集を行う。
"""着せ替えの衣装セット。部品はコレクション "outfit_<キー>" にまとまり、体の骨に追従する。

    ctx = outfits.Ctx(vr_maid, arm, body, head)
    outfits.build_outfit("casual", ctx)                      # 作る (作成済みならそのまま返す)
    outfits.show("casual")                                   # ほかの衣装を隠す
    outfits.set_size(ctx, height=150, bust=1.2)              # vr_body の体型調整。服・柄・飾りも追従
    outfits.set_part("casual", ctx, "leg_L", pattern="check", color=(90,100,150))
    did = outfits.add_decor("casual", ctx, {"type": "star", "at": "chest", "side": "left"})

衣装はすべて templates/<キー>.py。置いた .py は自動で OUTFITS に加わる (docs/outfit_template.md)。
手作りのメッシュは outfits.fit_to_body(obj, ctx) で体に沿わせてウェイトを付ける。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, json, os, sys, importlib.util, traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from mathutils.bvhtree import BVHTree
import outfit_templates as T
import grounding
import outfit_decor as D
import garment_adjust as ga
import vr_body as vb

PREFIX = "outfit_"
HEIGHT_RANGE = (130.0, 210.0)       # cm
OUTFITS = {}
_BUILDERS = {}


# ================================================================ 共通の入れ物と体型の出し入れ
# {
#   "責務": {"Ctx": "衣装作りに必要な体側の参照をまとめる"},
#   "フィールド": {"V": "材質などを作る補助モジュール", "arm": "体の骨", "body": "体のメッシュ", "hair": "髪", "head": "頭", "off": "髪の移植のずれ"},
#   "処理": ["参照を保持する"]
# }
class Ctx:
    # {
    #   "責務": {"__init__": "Ctx を初期化する"},
    #   "処理": ["引数を保持する"],
    #   "引数": {"self": "このインスタンス", "V": "材質や部品を作る補助モジュール", "arm": "体の骨 (アーマチュア)", "body": "体か身頃のメッシュオブジェクト", "head": "頭の位置", "hair": "髪", "off": "位置のずれ"},
    #   "戻り値": []
    # }
    def __init__(self, V, arm, body, head=None, hair=None, off=None):
        # 道具モジュール、骨格、体、頭、髪などを持つだけの入れ物
        self.V, self.arm, self.body, self.head, self.hair, self.off = V, arm, body, head, hair, off


# {
#   "責務": {"_ctx": "渡された ctx を補助モジュールを持つ Ctx にそろえる"},
#   "処理": ["V を探す", "新しい Ctx を返す"],
#   "引数": {"ctx": "体・骨・頭などをまとめた Ctx"},
#   "戻り値": {"result": "渡された ctx を補助モジュールを持つ Ctx にそろえる"}
# }
def _ctx(ctx):
    V = getattr(ctx, "V", None)
    # ctx に道具モジュール V が無ければ、読み込み済みの vr_maid か __main__ から探す。最後の手段で import する
    if not V:
        V = next((sys.modules[n] for n in ("vr_maid", "__main__") if hasattr(sys.modules.get(n),
            "toon")), None)
    if not V:
        import vr_maid as V
    return Ctx(V, ctx.arm, ctx.body, getattr(ctx, "head", None), getattr(ctx, "hair", None),
               getattr(ctx, "off", None))


# {
#   "責務": {"_coll": "衣装のコレクションを取得し、必要なら作る"},
#   "処理": ["名前で探す", "無ければ作る"],
#   "引数": {"key": "衣装のキー", "create": "無ければ作るか"},
#   "戻り値": {"c": "中心点、色、または表面の情報"}
# }
def _coll(key, create=False):
    c = bpy.data.collections.get(PREFIX + key)
    # 無ければ作ってシーンに繋ぐ
    if not c and create:
        c = bpy.data.collections.new(PREFIX + key)
        bpy.context.scene.collection.children.link(c)
    return c


# ---------------------------------------------------------------- 体型 (vr_body)
# {
#   "責務": {"_track": "後から作った服を体型調整の対象に入れる"},
#   "処理": ["長さと高さの調整を外す", "座標を保存する", "キャッシュを消す"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "objs": "対象オブジェクトの列"},
#   "戻り値": []
# }
def _track(arm, objs):
    """後から作った服を vr_body の調整対象に入れる (素の体型のときの座標を覚える)。"""
    if not arm.get("vrb"):
        return
    # 調整用の固定を一度外し、今の形を基準として控え直す
    ga.release(objs)
    for o in objs:
        me = o.data
        # vrb_base は基準の頂点座標、vrb_keyN は N 番目のシェイプキー
        vb._put(me, "vrb_base", vb._coords(me.vertices, len(me.vertices)))
        for i, k in enumerate(me.shape_keys.key_blocks if me.shape_keys else []):
            vb._put(me, "vrb_key%d" % i, vb._coords(k.data, len(me.vertices)))
    vb._cache.clear()


# {
#   "責務": {"_plain": "変えてある体型を素に戻す"},
#   "処理": ["指定を控えて戻す"],
#   "引数": {"arm": "体の骨 (アーマチュア)"},
#   "戻り値": {"saved": "戻すための体型の指定"}
# }
def _plain(arm):
    """体型が変えてあれば一旦素に戻し、戻すための値を返す (服は素の体で作ってから一緒に変形する)。"""
    if not arm.get("vrb"):
        return None
    saved = vb.params(arm)
    base = vb.default_params(arm)
    # 基準の体型のままなら戻す必要が無いので None
    if all(abs(saved[k] - base[k]) < 1e-6 for k in base):
        return None
    vb.reset(arm)
    return saved


# {
#   "責務": {"_restore": "控えた体型を適用し直す"},
#   "処理": ["体型を適用する", "衣装の長さと高さを合わせて柄を貼り直す"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "saved": "戻すための体型の指定"},
#   "戻り値": []
# }
def _restore(arm, saved):
    if saved:
        # 控えておいた体型へ戻す。None なら戻さず、柄の貼り直しだけする
        vb.apply(arm, **saved)
    refresh_patterns(arm)


# {
#   "責務": {"refresh_patterns": "柄を今の形に貼り直す"},
#   "処理": ["衣装の長さと高さを合わせ直す", "柄のある服の UV を作り直す"],
#   "引数": {"arm": "体の骨 (アーマチュア)"},
#   "戻り値": []
# }
def refresh_patterns(arm):
    """柄を今の形に貼り直す (実寸のまま)。vr_body.apply を直接呼んだあとに使う。衣装の長さも指定の実寸に合わせる。"""
    ga.fit(arm)
    # 柄を付けた服は、形が変わるので UV を作り直す
    for o in bpy.data.objects:
        if o.type == "MESH" and "pat" in o and o.parent == arm:
            D.project_uv(arm, o)


# ================================================================ 下着の追従と体型の変更
# {
#   "責務": {"follow_underwear": "下着の付属品にウェイトを付けて体に追従させる"},
#   "処理": ["骨に付いていない下着を集める", "胴のウェイトを付ける"],
#   "引数": {"ctx": "体・骨・頭などをまとめた Ctx"},
#   "戻り値": []
# }
def follow_underwear(ctx):
    """下着の縁取りやリボンは骨に付いていないので、体型調整とポーズで取り残されないようウェイトだけ付ける
    (形と色は変えない)。"""
    under = bpy.data.collections.get("underwear")
    # まだ骨に追従していない下着だけを対象にする
    loose = [o for o in (under.objects if under else [])
             if o.type == "MESH" and "du_mode" not in o                # GUI が追従させている分は触らない
             and not any(m.type == "ARMATURE" for m in o.modifiers)]
    if not loose:
        return
    ctx = _ctx(ctx)
    # 基準の体型に戻してから重みを付け、終わったら元の体型へ戻す
    saved = _plain(ctx.arm)
    try:
        # Fit は作業用のコレクションを要るので一時的に作り、使い終わったら消す
        f = T.Fit(ctx.V, ctx.arm, ctx.body, _coll("tmp", create=True), "tmp")
        for o in loose:
            f.bind(o, "torso")
            o.modifiers.move(o.modifiers.find("arm"), 0)
        bpy.data.collections.remove(f.coll)
        _track(ctx.arm, loose)
    finally:
        _restore(ctx.arm, saved)


# {
#   "責務": {"set_size": "体型を変えて服・柄・飾りも追従させる"},
#   "処理": ["下着を追従させる", "体型を適用する", "柄を貼り直す"],
#   "引数": {"ctx": "体・骨・頭などをまとめた Ctx", "params": "体型の指定"},
#   "戻り値": {"p": "対象の位置"}
# }
def set_size(ctx, **params):
    """vr_body.apply と同じ指定 (height cm: 130〜210。head, shoulder, underbust, bust, waist, hip,
    thigh_upper, thigh_lower, shin, foot は倍率)。服・柄・飾りも一緒に変わる。"""
    arm = ctx.arm
    follow_underwear(ctx)
    # 初回の調整の前に、今の形を基準として覚える
    if not arm.get("vrb"):
        ga.release(bpy.data.objects)
        vb._remember(arm)
    if params.get("height") is not None:
        params["height"] = min(max(float(params["height"]), HEIGHT_RANGE[0]), HEIGHT_RANGE[1])
    vb._cache.clear()
    p = vb.apply(arm, **params)
    refresh_patterns(arm)
    return p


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
        # 体に密着させる服は、外へ押し出すと形が変わるので後処理をしない
        if not getattr(_BUILDERS[key], "skin_tight", False):
            T.clear_under(f, list(coll.objects))
            T.tuck_under_outer(list(coll.objects), f.cy)
            T.bridge_chest([o for o in coll.objects if o.get("part") == "body"], f.z(1.19),
                           f.z(1.32), f.cy)
            T.sit_keys(f, list(coll.objects))
        _apply_parts_decor(f, coll)
        # ふんわりしたスカートでなければドロワーズは隠す
        hide_drawers(not is_fluffy(coll))
        _track(ctx.arm, coll.objects)
    finally:
        _restore(ctx.arm, saved)
    grounding.apply()                 # 靴の底を床に着ける
    return coll


# ================================================================ スカートの判定と丈の調整
# ---------------------------------------------------------------- スカートの丈・広がり・厚み
# {
#   "責務": {"is_fluffy": "衣装のスカートがふわっと広がる形か調べる"},
#   "処理": ["スカートと裾の部品の、体の軸からの広がりを測る"],
#   "引数": {"coll": "衣装のコレクション", "limit": "広がりとみなす半径 (m)"},
#   "戻り値": {"result": "ドロワーズを合わせる形なら True"}
# }
def is_fluffy(coll, limit=0.19):
    if not coll:
        return False
    # ズボンやショートパンツがある衣装は、上着の裾が広くてもスカート扱いにしない
    if any("shorts" in o.name or "pants" in o.name for o in coll.objects if o):
        return False
    return any((v.co.x ** 2 + v.co.y ** 2) ** 0.5 > limit
               # 高さの軸から 19cm (limit) より外に広がる頂点があればふんわりとみなす
               for o in coll.objects if o and o.type == "MESH" and o.get("part") in ("skirt", "hem")
               for v in o.data.vertices)


# {
#   "責務": {"hide_drawers": "ドロワーズの表示を切り替える (ショーツは変えない)"},
#   "処理": ["ドロワーズの部品の表示を設定する"],
#   "引数": {"hide": "隠すなら True"},
#   "戻り値": []
# }
def hide_drawers(hide):
    # 名前が drawers で始まる下着が対象
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("drawers"):
            o.hide_viewport = o.hide_render = hide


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


# {
#   "責務": {"_widen_skirt": "スカートの裾の広がりと厚みを座標に反映する"},
#   "処理": ["高さの割合を求める", "軸からの距離を変える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "zw": "ウエストの高さ", "co": "頂点座標の配列", "goal": "目標の裾の高さ", "flare": "裾の広がり", "thick": "布の厚み", "length": "丈"},
#   "戻り値": []
# }
def _widen_skirt(f, zw, co, goal, flare, thick, length):
    # t は腰の線 (zw) で 0、裾で 1
    t = ((zw - co[:, 2]) / max(zw - goal, 0.05)).clip(0, 1)
    x, y = co[:, 0].copy(), co[:, 1] - f.cy
    r = (x * x + y * y) ** 0.5
    # 元の広がり 0.09 との差を裾ほど強く足し、厚みは腰より下に足す
    want = r + (0 if flare is None else (flare - 0.09) * t ** 1.3) + (thick or 0) * (t > 0)
    short = 1.0 if f.skirt_used or not length else min(length / 0.27, 1.0)
    if short < 1:                                 # 極端に短い丈は広がりを畳んで腰の飾りにする
        want = want.clip(None, 0.15 + (want - 0.15).clip(0, None) * short)
    # 腰より少し下からは、脚が通る最小の半径を保つ
    scale = want.clip((0.105 + 0.03 * t) * (t > 0.15), None) / r.clip(1e-4, None)
    co[:, 0], co[:, 1] = x * scale, f.cy + y * scale


# {
#   "責務": {"_reshape_skirt": "垂れる服の頂点を新しい丈と広がりへ動かす"},
#   "処理": ["高さを伸び縮みさせる", "広がりを反映する", "表情キーを消して重みを直す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hang": "腰から垂れる服の目印を付けるか", "base": "ならす前の断面の半径の列", "zw": "ウエストの高さ", "cur": "今の裾の高さ", "keep": "形を保つ裾の高さの幅", "k": "番号や係数", "goal": "目標の裾の高さ", "flare": "裾の広がり", "thick": "布の厚み", "length": "丈"},
#   "戻り値": []
# }
def _reshape_skirt(f, hang, base, zw, cur, keep, k, goal, flare, thick, length):
    for o in hang:
        co = base(o).copy()
        z = co[:, 2].copy()
        # upper は腰と裾飾りの間 (伸び縮みさせる)、low は裾飾り (平行移動する)
        upper = (z < zw) & (z >= cur + keep)
        low = z < cur + keep
        co[upper, 2] = zw - (zw - z[upper]) * k
        co[low, 2] = z[low] + (goal - cur)
        # 床より下に出さない
        co[:, 2] = co[:, 2].clip(min(float(z.min()), 0.004))
        if flare is not None or thick or (length and length < 0.27):   # 裾ほど広げる / 厚みぶん外へ
            _widen_skirt(f, zw, co, goal, flare, thick, length)
        if o.name.startswith("apron_heart") or "_apron_heart" in o.name:    # 小物は形を保って帯の近くに残す
            co = base(o).copy()
        if o.data.shape_keys:                             # 座る補正は作り直す
            o.shape_key_clear()
        o.data.vertices.foreach_set("co", co.astype("float32").ravel())
        o.data.update()
        # 型を使わないスカートは、大きく伸ばした時だけ脚に追従する重みに替える
        if o.get("part") in ("skirt", "hem", "hemline") and (o.vertex_groups.get(T.HANG)
            or goal < cur - 0.08):
            f.bind(o, f.skirt_weights, hang=True)


# {
#   "責務": {"_adjust_skirt": "作り終えた衣装のスカートを指定に合わせる"},
#   "処理": ["対象を選ぶ", "新しい丈を決める", "頂点を動かす", "座り補正を作り直す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "opts": "スカートの指定 (length、flare、thickness)"},
#   "戻り値": []
# }
def _adjust_skirt(f, opts):
    """作り終えた服のスカートを指定に合わせる。型 (T.skirt) で作った物は丈・広がり・厚みが反映済みなので、
    前掛けと、型を使わないスカート (手作りなど) だけ形を読み替える。丈 0 はスカートを隠す。"""
    length, flare, thick = (opts.get(n) for n in ("length", "flare", "thickness"))
    # hang は腰から垂れる物すべて、cloth はそのうちスカートの布と裾
    objs = [o for o in f.coll.objects if o.type == "MESH"]
    hang = [o for o in objs if o.vertex_groups.get(T.HANG) or o.get("part") in ("skirt", "hem")]
    cloth = [o for o in objs if o.get("part") in ("skirt", "hem")]
    if not cloth:
        return
    for o in hang + cloth:
        # 丈 0 は消さずに隠すだけにする
        o.hide_viewport = o.hide_render = length == 0

    # {
    #   "責務": {"base": "変形前の頂点座標を返す"},
    #   "処理": ["初回に保存する", "保存した座標を読む"],
    #   "引数": {"o": "対象オブジェクト"},
    #   "戻り値": {"result": "変形前の頂点座標を返した値"}
    # }
    def base(o):
        # 何度調整しても誤差が積み重ならないように、最初の座標を len_base に控える
        me = o.data
        if "len_base" not in me:
            vb._put(me, "len_base", vb._coords(me.vertices, len(me.vertices)))
        return vb._get(me, "len_base")

    # 型が丈や広がりを反映済みなら、残るエプロンだけを直す
    if f.skirt_used:
        hang = [o for o in hang if o.get("part") == "apron"]
        flare = thick = None
    zw = f.z(1.05)
    # cur は今の裾の高さ、goal は目標の裾の高さ
    cur = max(min(float(base(o)[:, 2].min()) for o in cloth), 0.02)
    goal = f.z(T.hem_ref(length)) + 0.01 if length else cur
    goal = min(goal, zw - 0.02)
    keep = max(min(0.08, (zw - cur) * 0.4, (zw - goal) * 0.4), 0.0)     # 裾の飾りは形を保って移動
    # k は腰と裾飾りの間の伸び縮みの倍率
    k = (zw - goal - keep) / (zw - cur - keep)
    _reshape_skirt(f, hang, base, zw, cur, keep, k, goal, flare, thick, length)
    T.sit_keys(f, hang)


# ---------------------------------------------------------------- 服の下に隠れる下着と肌を消す
COVER = "vrb_cover"


# ================================================================ 服の下に隠れる肌と下着を消す
# {
#   "責務": {"_cover_tree": "下の体を隠せる服の当たり判定を作る"},
#   "処理": ["透けず垂れない布を集める"],
#   "引数": {},
#   "戻り値": {"result": "下の体を隠せる服の当たり判定を作ったもの"}
# }
def _cover_tree():
    """表示中の服のうち、体に沿っていて中が覗けない布。垂れる布 (スカート、前掛け) と透けるレースは数えない。"""
    verts, polys = [], []
    for c in bpy.data.collections:
        # 隠している衣装は数えない
        if not c.name.startswith(PREFIX) or c.hide_render:
            continue
        for o in c.objects:
            # 垂れる服や透けるレース類は、下を隠す根拠にしない
            if (o.type != "MESH" or o.hide_render or o.vertex_groups.get(T.HANG)
                    or o.get("part") in ("trim", "skirt", "hem", "hemline", "apron", "decor")
                    or "frill" in o.name or "lace" in o.name or "tamoto" in o.name):
                continue
            b = len(verts)
            verts += [v.co.copy() for v in o.data.vertices]
            polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys) if polys else None


# {
#   "責務": {"update_cover": "服に覆われた体と下着を隠す"},
#   "処理": ["覆いを判定する", "縁を残す", "Mask を設定する"],
#   "引数": {"margin": "覆いの縁から残す頂点の段数"},
#   "戻り値": []
# }
def update_cover(margin=2):
    """体と下着のうち、外の服に完全に覆われた所だけを Mask で隠す。服の表示・丈・体型を変えたら呼ぶ。
    覆いの無い所は必ず表示される。margin: 覆いの縁から内側へ残す頂点の段数 (襟ぐりや裾から覗いても穴が見えない)。"""
    tree = _cover_tree()
    under = bpy.data.collections.get("underwear")
    # 下着と体の両方を対象にする
    targets = [o for o in (under.objects if under else []) if o.type == "MESH"]
    body = bpy.data.objects.get("Body")
    for o in targets + ([body] if body else []):
        me = o.data
        n = len(me.vertices)
        hit = [False] * n
        # 体と下着の頂点ごとに、服に隠れるかを調べる
        if tree:
            normals = [v.normal.copy() for v in me.vertices]
            for i, v in enumerate(me.vertices):
                # 頂点の法線と、その周り 4 方向のすべてが服に当たれば隠れていると判定する
                d = normals[i]
                u = d.orthogonal().normalized()
                w = d.cross(u)
                start = v.co - d * 0.006                  # 少し突き抜けていても拾う
                hit[i] = all(tree.ray_cast(start, r.normalized(), 0.075)[0] is not None
                             for r in (d, d + u * 0.8, d - u * 0.8, d + w * 0.8, d - w * 0.8))
            # 隣り合う頂点の一覧
            near = [set() for _ in range(n)]
            for e in me.edges:
                a, b = e.vertices
                near[a].add(b)
                near[b].add(a)
            # 隠す範囲を margin 段だけ内側へ縮め、服の端で肌が欠けて見えないようにする
            for _ in range(margin):
                hit = [h and all(hit[j] for j in near[i]) for i, h in enumerate(hit)]
        g = o.vertex_groups.get(COVER)
        if g:
            o.vertex_groups.remove(g)
        g = o.vertex_groups.new(name=COVER)
        g.add([i for i, h in enumerate(hit) if h], 1.0, "REPLACE")
        # マスクは他の modifier より前にかける
        mod = o.modifiers.get("cover_mask") or o.modifiers.new("cover_mask", "MASK")
        mod.vertex_group, mod.invert_vertex_group = COVER, True
        o.modifiers.move(o.modifiers.find("cover_mask"), 0)


# ================================================================ 表示の切り替えと色柄・飾りの編集
# {
#   "責務": {"show": "指定の衣装だけを表示する"},
#   "処理": ["他を隠す", "覆いを更新する"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": []
# }
def show(key):
    """衣装 key だけを表示する。"""
    for c in bpy.data.collections:
        if c.name.startswith(PREFIX):
            # 指定した衣装以外を隠す
            c.hide_viewport = c.hide_render = c.name != PREFIX + key
    update_cover()


# ---------------------------------------------------------------- 部品の色・柄
# {
#   "責務": {"list_parts": "衣装の部品の一覧を返す"},
#   "処理": ["部品名に日本語名を付ける"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": {"result": "衣装の部品の一覧を返した値"}
# }
def list_parts(key):
    """作成済みの衣装の部品一覧 {部品名: 日本語名}。"""
    c = _coll(key)
    # 飾りは部品の一覧に出さない
    names = sorted({o.get("part", "other") for o in c.objects
                    if o.type == "MESH"} - {"decor"}) if c else []
    return {n: D.PART_LABELS.get(n, n) for n in names}


# {
#   "責務": {"_edit": "作成済みの衣装を素の体型で編集する"},
#   "処理": ["素の体型にする", "fn を実行する", "戻す"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "fn": "処理する関数"},
#   "戻り値": {"r": "半径や距離"}
# }
def _edit(key, ctx, fn):
    ctx = _ctx(ctx)
    coll = build_outfit(key, ctx)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        # 調整用の固定を外してから編集し、編集後の形を基準として控え直す
        ga.release(coll.objects)
        r = fn(f, coll)
        T.sit_keys(f, [o for o in coll.objects if "decor_id" in o])
        _track(ctx.arm, coll.objects)
        return r
    finally:
        _restore(ctx.arm, saved)


# {
#   "責務": {"set_part": "部品の色と柄を変える"},
#   "処理": ["編集関数を作って実行する"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "part": "部品名 (色・柄の指定に使う分類)", "spec": "指定の辞書"},
#   "戻り値": {"result": "部品の色と柄を変える"}
# }
def set_part(key, ctx, part, **spec):
    """部品 part (list_parts の名前。"sleeve" は左右両方) の色・柄を変える。
    spec: color, pattern (D.PATTERNS), color2, scale (1 マスの cm), angle (度), image (pattern="image"), gloss"""
    # {
    #   "責務": {"fn": "指定を記録して該当部品に適用する"},
    #   "処理": ["記録に重ねる", "色柄を差し替える"],
    #   "引数": {"f": "衣装を作る対象の体型情報 Fit", "coll": "衣装のコレクション"},
    #   "戻り値": {"result": "指定を記録して該当部品に適用した結果"}
    # }
    def fn(f, coll):
        parts = json.loads(coll.get("parts", "{}"))
        # 部品の指定は項目ごとに重ねて控える
        parts.setdefault(part, {}).update(spec)
        coll["parts"] = json.dumps(parts, ensure_ascii=False)
        hit = [o for o in coll.objects if D.part_matches(o.get("part", "other"), part)]
        for o in hit:
            D.apply_part(f, o, parts[part])
        return len(hit)
    return _edit(key, ctx, fn)


# ---------------------------------------------------------------- 飾り
# {
#   "責務": {"list_decor": "衣装の飾りの一覧を返す"},
#   "処理": ["記録を読む"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": {"result": "衣装の飾りの一覧を返した値"}
# }
def list_decor(key):
    # 飾りの指定はコレクションに JSON で控えてある
    c = _coll(key)
    return json.loads(c.get("decor", "{}")) if c else {}


# {
#   "責務": {"add_decor": "飾りを 1 件足す"},
#   "処理": ["編集関数を作って実行する"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "spec": "指定の辞書"},
#   "戻り値": {"result": "飾りを 1 件足す"}
# }
def add_decor(key, ctx, spec):
    """飾りを 1 件足して ID を返す。spec は outfit_decor.py の先頭を参照。"""
    # {
    #   "責務": {"fn": "空いている ID で飾りを作って記録する"},
    #   "処理": ["ID を探す", "飾りを作る", "記録する"],
    #   "引数": {"f": "衣装を作る対象の体型情報 Fit", "coll": "衣装のコレクション"},
    #   "戻り値": {"did": "飾りの ID"}
    # }
    def fn(f, coll):
        entries = json.loads(coll.get("decor", "{}"))
        n = 0
        # 空いている番号を ID にする
        while "d%d" % n in entries:
            n += 1
        did = "d%d" % n
        if not D.add(f, dict(spec), did):
            raise ValueError("その位置には置ける布がありません: %s" % spec)
        entries[did] = dict(spec)
        coll["decor"] = json.dumps(entries, ensure_ascii=False)
        return did
    return _edit(key, ctx, fn)


# {
#   "責務": {"remove_decor": "指定 ID の飾りを消す"},
#   "処理": ["オブジェクトと記録を消す"],
#   "引数": {"key": "衣装のキー", "ctx": "体・骨・頭などをまとめた Ctx", "did": "飾りの ID"},
#   "戻り値": {"result": "指定 ID の飾りを消す"}
# }
def remove_decor(key, ctx, did):
    c = _coll(key)
    entries = list_decor(key)
    if did not in entries:
        return False
    for o in [o for o in c.objects if o.get("decor_id") == did]:
        # その ID の飾りのオブジェクトを消す
        bpy.data.objects.remove(o)
    del entries[did]
    c["decor"] = json.dumps(entries, ensure_ascii=False)
    vb._cache.clear()
    return True


# ================================================================ 手作りメッシュを衣装にする
# {
#   "責務": {"_push_outside": "肌にめり込む頂点を外へ出す"},
#   "処理": ["胴・腕・脚の近い面を探す", "ゆとりの距離まで押し出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obj": "対象のメッシュ", "ease": "体からのゆとり (m)"},
#   "戻り値": []
# }
def _push_outside(f, obj, ease):
    trees = [f.torso, f.arms[1], f.arms[-1], f.legs[1], f.legs[-1]]
    for v in obj.data.vertices:
        # 胴・腕・脚のうち一番近い面を使う
        hits = [h for h in (t.find_nearest(v.co, 0.08) for t in trees) if h[0] is not None]
        if not hits:
            continue
        loc, nor, _, dist = min(hits, key=lambda h: h[3])
        # 体の内側にあるか、ゆとり ease より近い頂点を押し出す
        inside = (v.co - loc).dot(nor) < 0
        if inside or dist < ease:
            # 内側の点は面の法線へ、外側の点は今の向きへ押し出す
            d = nor if (inside or dist < 1e-6) else (v.co - loc).normalized()
            v.co = loc + d * ease


# ---------------------------------------------------------------- 手作りのメッシュ
# {
#   "責務": {"fit_to_body": "手作りのメッシュを体に沿わせて衣装に入れる"},
#   "処理": ["変換を焼き込む", "肌から押し出す", "ウェイトと輪郭線を付ける"],
#   "引数": {"obj": "対象のメッシュ", "ctx": "体・骨・頭などをまとめた Ctx", "key": "衣装のキー", "ease": "体からのゆとり (m)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "outline": "輪郭線の太さ", "part": "部品名 (色・柄の指定に使う分類)"},
#   "戻り値": {"obj": "対象のメッシュ"}
# }
def fit_to_body(obj, ctx, key="custom", ease=0.006, weights="all", outline=0.0009, part="other"):
    """手で作ったメッシュを体の外へ押し出し、体のウェイトを移して骨と体型調整に追従させる。

    obj: レスト姿勢 (腕を水平にした T ポーズ) の体に合わせて作ったメッシュ (体型は素の状態の形)。
    ease: 肌から最低これだけ離す (m)。weights: "all" / "torso" / "arm" / "R" / "L" / "skirt"。
    outline: 輪郭線の太さ (0 で付けない)。材質はそのまま。コレクション outfit_<key> に入る。
    """
    if obj.type != "MESH":
        raise TypeError("メッシュを指定してください: " + obj.name)
    ctx = _ctx(ctx)
    coll = _coll(key, create=True)
    OUTFITS.setdefault(key, key)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        # 他のオブジェクトと共有しているメッシュは複製してから変える
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        # 位置や回転を頂点へ焼き込み、原点に戻す
        mw = obj.matrix_world.copy()
        obj.parent = None
        # 移動や回転を消してから、体の外へ押し出す
        obj.data.transform(mw)
        obj.matrix_world.identity()
        _push_outside(f, obj, ease)
        f.adopt(obj)
        # 服の体型調整と同じ基準になるように、今の形を控える
        obj["part"] = part
        skirt = weights == "skirt"
        f.bind(obj, f.skirt_weights if skirt else weights, hang=skirt)
        obj.modifiers.move(obj.modifiers.find("arm"), 0)
        m = obj.data.materials
        # 輪郭線は、色を持つ材質がそろっている場合だけ付ける
        if outline and not obj.modifiers.get("outline") and len(m) and all(
                x and x.use_nodes
                    and any(n.type in ("RGB", "TEX_IMAGE") for n in x.node_tree.nodes) for x in m):
            f.V.add_outline(obj, outline)
        _track(ctx.arm, [obj])
    finally:
        _restore(ctx.arm, saved)
    return obj


# {
#   "責務": {"wear_base_set": "素体に下着を着せてから、指定の服を着せる"},
#   "処理": ["下着を着せて体型調整に登録する", "服を着せる", "下着の下の肌を抜く"],
#   "引数": {"ctx": "素体の情報 (Ctx)", "key": "服のキー"},
#   "戻り値": {"coll": "服のコレクション"}
# }
def wear_base_set(ctx, key="base_wear"):
    import inner_wear
    # ドロワーズと肩ひもは、密着した服を突き抜けるので外す
    underwear = inner_wear.wear(ctx.V, ctx.arm, ctx.body, hidden=("drawers", "strap"))
    _track(ctx.arm, list(underwear.objects))
    coll = build_outfit(key, ctx)
    # 肌は服を作った後で抜く。体の面を写して作る服があるので、先に抜くと服にも穴が開く
    inner_wear.hollow_skin(ctx.body)
    return coll


# 読み込んだ時点で templates を登録する
refresh()
