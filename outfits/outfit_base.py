# 素体に下着と服を着せる。
# このファイルにあるもの: wear_base_inner, wear_base_outfit, hollow_under_inner, wear_base_set
from outfit_context import _track
from outfit_build import build_outfit


# {
#   "責務": {"wear_base_inner": "素体に下着を着せる"},
#   "処理": ["下着を着せる", "体型調整に登録する"],
#   "引数": {"ctx": "素体の情報 (Ctx)"},
#   "戻り値": {"coll": "下着のコレクション"}
# }
def wear_base_inner(ctx):
    import inner_wear
    # 肩ひもは、密着した服を突き抜けるので外す
    underwear = inner_wear.wear(ctx.V, ctx.arm, ctx.body, hidden=("strap",))
    _track(ctx.arm, list(underwear.objects))
    return underwear


# {
#   "責務": {"wear_base_outfit": "素体に指定の服を着せる"},
#   "処理": ["衣装を組み立てる"],
#   "引数": {"ctx": "素体の情報 (Ctx)", "key": "服のキー"},
#   "戻り値": {"coll": "服のコレクション"}
# }
def wear_base_outfit(ctx, key):
    return build_outfit(key, ctx)


# {
#   "責務": {"hollow_under_inner": "下着の下の肌を抜く"},
#   "処理": ["着せる側の処理を呼ぶ"],
#   "引数": {"ctx": "素体の情報 (Ctx)"},
#   "戻り値": []
# }
def hollow_under_inner(ctx):
    import inner_wear
    inner_wear.hollow_skin(ctx.body)


# {
#   "責務": {"wear_base_set": "素体を着た状態にする順番を決める"},
#   "処理": ["下着を着せる", "服を着せる", "下着の下の肌を抜く"],
#   "引数": {"ctx": "素体の情報 (Ctx)", "key": "服のキー"},
#   "戻り値": {"coll": "服のコレクション"}
# }
def wear_base_set(ctx, key="base_wear"):
    wear_base_inner(ctx)
    coll = wear_base_outfit(ctx, key)
    # 肌は服を作った後で抜く。体の面を写して作る服があるので、先に抜くと服にも穴が開く
    hollow_under_inner(ctx)
    return coll
