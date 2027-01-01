# 体型を変えた時の追従と、服の合わせ直し。
# このファイルにあるもの: follow_underwear, set_size, _push_outside, fit_to_body
import bpy
import outfit_templates as T
import garment_adjust as ga
import vr_body as vb
from outfit_state import HEIGHT_RANGE, OUTFITS
from outfit_context import _coll, _ctx, _plain, _restore, _track, refresh_patterns


# ================================================================ 下着の追従と体型の変更
# {
#   "責務": {"follow_underwear": "下着の付属品にウェイトを付けて体に追従させる"},
#   "処理": ["骨に付いていない下着を集める", "胴のウェイトを付ける"],
#   "引数": {"ctx": "体・骨・頭などをまとめた Ctx"},
#   "戻り値": []
# }
def follow_underwear(ctx):
    """下着の縁取りやリボンは骨に付いていないので、体型調整とポーズで取り残されないようウェイトだけ付ける
    """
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
