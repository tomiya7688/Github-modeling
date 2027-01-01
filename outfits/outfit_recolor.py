# 部位ごとの色柄と、飾りの追加・削除。
# このファイルにあるもの: list_parts, _edit, set_part, list_decor, add_decor, remove_decor
import bpy
import json
import outfit_templates as T
import outfit_decor as D
import garment_adjust as ga
import vr_body as vb
from outfit_context import _coll, _ctx, _plain, _restore, _track
from outfit_build import build_outfit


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
