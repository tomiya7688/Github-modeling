# 素体の情報と、衣装を作る前後の下ごしらえ (姿勢を素に戻す、体型調整への登録)。
# このファイルにあるもの: Ctx, _ctx, _coll, _track, _plain, _restore, refresh_patterns
import bpy
import sys
import outfit_decor as D
import garment_adjust as ga
import vr_body as vb
from outfit_state import PREFIX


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
