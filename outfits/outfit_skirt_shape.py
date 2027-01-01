# スカートの形の判定と、組み立て時の丈・広がり・厚みの調整。ドロワーズの表示もここ。
# このファイルにあるもの: is_fluffy, hide_drawers, _widen_skirt, _reshape_skirt, _adjust_skirt
import bpy
import outfit_templates as T
import vr_body as vb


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
    # 以前の作りの下着 (underwear の中の drawers) だけが対象。服のドロワーズは隠さない
    under = bpy.data.collections.get("underwear")
    for o in (under.objects if under else []):
        if o.type == "MESH" and o.name.startswith("drawers"):
            o.hide_viewport = o.hide_render = hide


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
