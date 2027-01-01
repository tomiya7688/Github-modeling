# VRoid CC0 素体 (bases/*.vrm) の体型を数値で調整するモジュール。
# 読み込み、部位ごとの変形、寸法の測定と合わせ込み、肌の塗り直し、調整用 UI を持つ。
"""VRoid CC0 土台 (bases/*.vrm) の体型を数値で調整する。

  import vr_body as vb
  m = vb.load("Sendagaya_Shino")
  vb.apply(m, height=160, bust=1.3, hip=1.1)     # height は cm、他は元=1.0 の倍率
  vb.measure(m)                                  # -> 各部の cm
  vb.fit(m, height=158, bust=84, waist=60)       # cm を指定して合わせる

GUI: blender --python vr_body.py  → 3Dビューのサイドバー「体型」タブ。
毎回読み込み時の形から計算するので、何度変えても崩れが蓄積しない。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   読み込み: load → _remember (元の形を記録)
#   変形: apply → _info (解析) → _deform_mesh → _move_bones
#   寸法合わせ: fit → measure と apply を繰り返す
# [1] 素体の読み込みと元の形の記録
#   load: 素体を読み込み、調整用の元データを記録する
#   meshes: そのアーマチュアで変形するメッシュを列挙する
#   _get: 保存した頂点ベクトル属性を読む
#   _put: 頂点ベクトル属性を書く
#   _coords: 頂点やキーの座標を配列で取り出す
#   _remember: 元の頂点・表情キー・骨の位置を blend 内に保存する
# [2] 解析: 頂点の分類
#   _group_of: 骨を体の部位に分類する
#   _weights: 頂点ごとの部位ウェイトを作る
#   _side: 頂点ごとの脚の左右を判定する
#   _drape: 頂点ごとの垂れた服の度合いを求める
#   _skin: 肌の三角形と使う頂点番号を返す
# [3] 解析: 体の基準情報と高さ
#   _info: 元の形から決まる基準値を求めてキャッシュする
#   _object_info: メッシュごとの基準情報を集める
#   _merged_skin: 全メッシュの頂点と肌を1つにまとめる
#   _bone_levels: 骨の位置から体の各部の高さを決める
#   _girths: 高さごとの周囲長を並べて返す
#   _hip_level: 尻の高さを実測で決める
#   _waist_level: 腰 (ウエスト) の高さを実測で決める
#   _bust_level: トップの高さを実測で決める
#   _section: 指定の高さ付近の断面の範囲を返す
#   _leg_axis: 脚の中心線と太さを求める
#   _torso_axis: 胴の前後中心と胸の前端を求める
# [4] 変形: 補間と倍率
#   _smooth: 0〜1 の smoothstep を計算する
#   _profile: 制御点の間を smoothstep でつなぐ
#   _height_scale: 身長に合わせる高さの倍率を求める
#   _girth_scale: 身長を変えたときの横方向の倍率を求める
# [5] 変形: 全体の組み立て
#   _deform: 元座標と部位ウェイトから新しい座標を作る
#   _side_sign: 頂点の左右の符号を決める
# [6] 変形: 高さ・頭・各部の倍率
#   _zmap: 首・胴・腰・脚の長さの倍率を高さに反映する
#   _adjust_height: 身長の調整を高さに反映する
#   _adjust_head: 頭の大きさを調整する
#   _adjust_shoulder: 肩の高さの胴の倍率を返す
#   _follow_arm: 肩幅の変化に腕を追従させる
#   _adjust_underbust: アンダーの胴の倍率を返す
#   _adjust_bust: トップ (胸のふくらみ) を調整する
#   _adjust_waist: 腰 (ウエスト) の胴の倍率を返す
#   _adjust_hip: おしり回りの胴の倍率を返す
#   _adjust_thigh_upper: 腿の上側の太さを返す
#   _adjust_thigh_lower: 腿の下側の太さを返す
#   _adjust_shin: 脛の太さを返す
#   _adjust_foot: 足の大きさを調整する
#   _leg_spread: 左右の脚を離す量を決める
#   _leg_profile: 高さごとの脚の太さ倍率を作る
# [7] 変形: 脚・胴・垂れ物
#   _deform_legs: 脚の太さと左右の間隔を変える
#   _deform_torso: 胴の高さごとの太さを変える
#   _hang: スカートを腰から裾へ吊るした形にする
# [8] 体型の適用と骨の移動
#   default_params: 元の体型のパラメータを返す
#   apply: 体型を変えてメッシュと骨に反映する
#   params: 保存されている体型の指定を、後から増えた項目も含めて返す
#   _updated_params: 変更を重ねた体型パラメータを作る
#   _deform_mesh: 1つのメッシュを変形する
#   _move_bones: 骨を体型に合わせて移動する
#   _bone_targets: 骨の頭の移動先を計算する
#   _write_bone_heads: 骨の頭の位置を書き換える
#   reset: 体型を元に戻す
# [9] 寸法の測定と自動合わせ
#   _hull_length: 点群の凸包の周長を求める
#   _girth: 指定の高さの周囲長を測る
#   measure: 素肌の寸法を cm で測る
#   _measure_head: 頭回りを測る
#   _measure_shoulder: 肩幅を測る
#   _measure_foot: 足の長さを測る
#   fit: cm で指定した寸法に倍率を合わせる
#   _next_ratio: 次に試す倍率を見積もる
# [10] 素肌の穴の検査と塗りつぶし
#   skin_holes: 肌テクスチャが透明に抜かれている割合を調べる
#   _image: 材質のベース色テクスチャを返す
#   _pixels: 画像の画素を配列で取り出す
#   fill_skin: 体の肌テクスチャの抜けた所を肌色で塗る
#   _fill_material: 肌材質1つを塗り直す
#   _skin_color: 画像から肌色を推定する
#   _paint_skin: 画素を肌色で塗る
#   _swap_image: 塗った画像を作って材質に差し替える
# [11] 画面 (体型タブ)
#   _target_arm: UI の操作対象のアーマチュアを探す
#   _on_change: スライダーの変更を体型に反映する
#   _sync: 体型の値を画面のプロパティへ写す
#   VRB_OT_load: 素体を読み込むボタン
#   VRB_OT_action: 体型の操作ボタン
#   VRB_PT_panel: 体型調整のパネル
#   register: UI のクラスとプロパティを登録する
#   unregister: UI の登録を解除する
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import os
import shutil
import sys
import tempfile

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# 体型の項目 (変形の関数と対応するのでコードで持つ)
RATIOS = ("head", "shoulder", "underbust", "bust", "waist", "hip",
          "thigh_upper", "thigh_lower", "shin", "foot",
          "head_len", "neck_len", "torso_len", "hip_len", "leg_len")
# 表示名・上下限・既定の素体は dressup_config.json の "body" にある
# 同じフォルダの kit_config を、どこから起動しても読めるようにする
if HERE not in sys.path:
    sys.path.append(HERE)
import kit_config  # noqa: E402

_CONFIG = kit_config.load(os.path.join(HERE, "dressup_config.json"), ("body",))["body"]
DEFAULT_BASE = _CONFIG["DEFAULT_BASE"]
LABELS = _CONFIG["LABELS"]
MIN_RATIO = _CONFIG["MIN_RATIO"]          # 破綻を防ぐ下限だけ。上限はない
HEIGHT_RANGE = tuple(_CONFIG["HEIGHT_RANGE"])   # GUI で指定できる身長 cm
_cache = {}


# ---------------------------------------------------------------- 読み込み
# {
#   "責務": {"load": "素体を読み込み、調整用の元データを記録する"},
#   "処理": ["必要なら既存オブジェクトを消す", "VRM を glb として一時フォルダ経由で読み込み画像を同梱する", "元の形を記録する"],
#   "引数": {"base": "素体名か VRM のパス", "clear": "読み込み前にシーンを空にするか"},
#   "戻り値": {"arm": "読み込んだアーマチュア"}
# }
def load(base=DEFAULT_BASE, clear=True):
    """土台を読み込み、調整用の元データを記録して Armature を返す。"""
    # 前の体型のオブジェクトが残ると名前が重複するので、シーンを空にする
    if clear:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
    # ファイルパスでなければ、bases フォルダの土台の名前とみなす
    src = base if os.path.isfile(base) else os.path.join(os.path.dirname(HERE), "bases", base + ".vrm")
    before = set(bpy.data.objects)
    with tempfile.TemporaryDirectory() as tmp:
        # glTF の読み込みは拡張子で判断するので、.vrm を .glb として一時コピーする
        glb = os.path.join(tmp, "base.glb")
        shutil.copyfile(src, glb)
        bpy.ops.import_scene.gltf(filepath=glb)
        for img in bpy.data.images:      # 一時フォルダを消しても残るように
            if img.source == "FILE" and not img.packed_file:
                img.pack()
    # 読み込みで増えたオブジェクトから、アーマチュアを特定する
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    _remember(arm)
    return arm


# {
#   "責務": {"meshes": "そのアーマチュアで変形するメッシュを列挙する"},
#   "処理": ["頂点を持ち対象のアーマチュアモディファイアがあるものを集める"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"objects": "メッシュの一覧"}
# }
def meshes(arm):
    # アーマチュアで変形するメッシュだけが体型変形の対象
    return [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) and
            any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]


# {
#   "責務": {"_get": "保存した頂点ベクトル属性を読む"},
#   "処理": ["属性を配列に取り出す"],
#   "引数": {"me": "メッシュ", "name": "属性名"},
#   "戻り値": {"co": "(N,3) の配列"}
# }
def _get(me, name):
    # 属性の値は、頂点数×3 の一次元配列でまとめて読む
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.attributes[name].data.foreach_get("vector", a)
    return a.reshape(-1, 3).astype(np.float64)


# {
#   "責務": {"_put": "頂点ベクトル属性を書く"},
#   "処理": ["属性が無ければ作る", "値を書き込む"],
#   "引数": {"me": "メッシュ", "name": "属性名", "co": "(N,3) の値"},
#   "戻り値": []
# }
def _put(me, name, co):
    # 同名の属性があれば上書きする
    at = me.attributes.get(name) or me.attributes.new(name, "FLOAT_VECTOR", "POINT")
    at.data.foreach_set("vector", np.asarray(co, np.float32).ravel())


# {
#   "責務": {"_coords": "頂点やキーの座標を配列で取り出す"},
#   "処理": ["co を一括取得する"],
#   "引数": {"data": "頂点かキーのデータ", "n": "頂点数"},
#   "戻り値": {"co": "(N,3) の配列"}
# }
def _coords(data, n):
    # 1 点ずつ読むより速い foreach_get で、座標をまとめて取る
    a = np.empty(n * 3, np.float32)
    data.foreach_get("co", a)
    return a.reshape(-1, 3)


# {
#   "責務": {"_remember": "元の頂点・表情キー・骨の位置を blend 内に保存する"},
#   "処理": ["メッシュの座標とキーを属性に保存する", "骨の頭の位置を保存する", "既定の体型を記録する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _remember(arm):
    """元の頂点・表情キー・骨の位置を blend 内に保存する (保存して開き直しても使える)。"""
    # 変形のたびに参照する元の形を、属性として blend 内に保存する (表情キーも同様)
    for o in meshes(arm):
        me = o.data
        n = len(me.vertices)
        _put(me, "vrb_base", _coords(me.vertices, n))
        if me.shape_keys:
            for i, k in enumerate(me.shape_keys.key_blocks):
                _put(me, f"vrb_key{i}", _coords(k.data, n))
    # 骨の付け根の元の位置も控える
    for b in arm.data.bones:
        b["vrb_head"] = list(b.head_local)
    arm["vrb"] = True
    arm["vrb_params"] = default_params(arm)


# ---------------------------------------------------------------- 解析
# {
#   "責務": {"_group_of": "骨を体の部位に分類する"},
#   "処理": ["親をたどって最初に当てはまる部位を返す"],
#   "引数": {"name": "骨の名前", "arm": "対象のアーマチュア"},
#   "戻り値": {"kind": "head / arm_L / arm_R / leg / foot / torso"}
# }
def _group_of(name, arm):
    """骨を head / arm / leg / foot / torso に分類する。"""
    # 親をたどり、最初に見つかった部位の骨で分類する (指や揺れ骨は親の部位になる)
    b = arm.data.bones.get(name)
    while b:
        n = b.name
        if n == "J_Bip_C_Head":
            return "head"
        if "UpperArm" in n:
            return "arm_L" if "_L_" in n else "arm_R"
        if "Foot" in n:
            return "foot"
        if "UpperLeg" in n:
            return "leg"
        b = b.parent
    return "torso"


KINDS = ("torso", "head", "arm_L", "arm_R", "leg", "foot")


# {
#   "責務": {"_weights": "頂点ごとの部位ウェイトを作る"},
#   "処理": ["骨の頂点グループを部位に対応させる", "部位ごとに足して合計 1 にする"],
#   "引数": {"o": "メッシュオブジェクト", "arm": "対象のアーマチュア"},
#   "戻り値": {"w": "(頂点数, 部位数) の配列"}
# }
def _weights(o, arm):
    """頂点ごとの部位ウェイト (V, len(KINDS))。合計 1。"""
    # 骨ではない頂点グループ (輪郭線の太さ line_w、髪の房 lock_、垂れ物の目印) は数えない
    kind = [KINDS.index(_group_of(g.name, arm)) if g.name in arm.data.bones else -1 for g in o.vertex_groups]
    # 部位ごとに頂点ウェイトを合計する
    w = np.zeros((len(o.data.vertices), len(KINDS)))
    for i, v in enumerate(o.data.vertices):
        for g in v.groups:
            if kind[g.group] >= 0:
                w[i, kind[g.group]] += g.weight
    s = w.sum(1)
    # どの部位にも属さない頂点は胴にする
    w[s == 0, 0] = 1
    return w / np.where(s == 0, 1, s)[:, None]


# {
#   "責務": {"_side": "頂点ごとの脚の左右を判定する"},
#   "処理": ["膝下の骨のウェイトに左右の符号を付けて足す", "偏りが大きい頂点だけ符号を付ける"],
#   "引数": {"o": "メッシュオブジェクト"},
#   "戻り値": {"d": "+1 / -1 / 0 の配列"}
# }
def _side(o):
    """頂点ごとの脚の左右 (+1 / -1、脚以外は 0)。靴や裾が中央をまたいでも左右を取り違えないように使う。"""
    # 足側の頂点グループだけ左右の符号を持たせる。中央付近で x の正負が左右と食い違う場合に使う
    sg = [(1 if "_R_" in n else -1) if any(k in n for k in ("LowerLeg", "Foot", "Toe")) else 0
          for n in (g.name for g in o.vertex_groups)]
    d = np.zeros(len(o.data.vertices))
    for i, v in enumerate(o.data.vertices):
        t = sum(g.weight * sg[g.group] for g in v.groups)
        # 左右がはっきりしない頂点は 0 にして、x の正負に任せる
        if abs(t) > 0.5:
            d[i] = np.sign(t)
    return d


SKIRT = ("Skirt", "Coat")


# {
#   "責務": {"_drape": "頂点ごとの垂れた服の度合いを求める"},
#   "処理": ["スカートやコートの骨のウェイトを足す", "該当する服は下衣の面全体を垂れ物にする"],
#   "引数": {"o": "メッシュオブジェクト"},
#   "戻り値": {"d": "0〜1 の配列"}
# }
def _drape(o):
    """頂点ごとの「垂れた服」の度合い。脚の形には沿わせず腰から吊るす。"""
    names = [g.name for g in o.vertex_groups]
    sk = np.array([any(k in n for k in SKIRT) for n in names] or [False])
    d = np.zeros(len(o.data.vertices))
    for i, v in enumerate(o.data.vertices):
        d[i] = sum(g.weight for g in v.groups if sk[g.group])
    if d.size and d.max() > 0:          # スカート骨を持つ服の下衣は全体を垂れ物として扱う
        # スカートと同じ下衣の材質の面は、ウェイトが無くても垂れ物にそろえる
        idx = {i for i, s in enumerate(o.material_slots) if s.material and "Bottoms" in s.material.name}
        for f in o.data.polygons:
            if f.material_index in idx:
                d[list(f.vertices)] = 1
    return np.clip(d, 0, 1)


# {
#   "責務": {"_skin": "肌の三角形と使う頂点番号を返す"},
#   "処理": ["SKIN 材質の三角形を集める"],
#   "引数": {"o": "メッシュオブジェクト"},
#   "戻り値": {"tri": "(T,3) の頂点番号", "used": "使う頂点番号"}
# }
def _skin(o):
    """(肌の三角形 (T,3), 使う頂点番号)。"""
    me = o.data
    # 肌の材質が付いた三角形と、その頂点番号を返す
    idx = {i for i, s in enumerate(o.material_slots) if s.material and "SKIN" in s.material.name}
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles if t.material_index in idx], int).reshape(-1, 3)
    return tri, np.unique(tri)


# ===== 解析: 体の基準情報と高さ =====

# {
#   "責務": {"_info": "元の形から決まる基準値を求めてキャッシュする"},
#   "処理": ["メッシュごとの情報と肌を集める", "体の高さの基準を決める", "脚と胴の中心を求める"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"inf": "基準値の辞書"}
# }
def _info(arm):
    """元の形から決まる基準値。"""
    # メッシュの解析は重いので、アーマチュアごとに結果を使い回す
    key = arm.name_full, arm.data.as_pointer()
    if key in _cache:
        return _cache[key]
    bone = {b.name: np.array(b["vrb_head"]) for b in arm.data.bones}
    objs = meshes(arm)
    inf = _object_info(arm, objs, bone)
    # 全メッシュの肌をまとめ、胴と左脚の頂点番号を取り出す
    P, W, T = _merged_skin(objs, inf)
    S = np.unique(T)
    # 2・3 列目は腕、4・5 列目は脚と足。脚は左右対称とみなして x が正の側だけを使う
    torso = S[(W[S, 2] + W[S, 3]) < 0.3]
    leg = S[((W[S, 4] + W[S, 5]) > 0.5) & (P[S, 0] > 0)]
    mask_t = np.zeros(len(P), bool)
    mask_t[torso] = True
    # 高さの基準 (尻 → 腰 → トップ の順に実測で決める)
    lv = _bone_levels(bone, P[S, 2].max())
    lv["hip"] = _hip_level(P, T, mask_t, bone)
    lv["waist"] = _waist_level(P, T, mask_t, lv)
    lv["bust"] = _bust_level(P, T, mask_t, lv)
    inf.update(_leg_axis(P, leg, lv, bone))
    # 脚と胴の中心線は、体型変形の軸になる
    inf.update(_torso_axis(P, torso, lv))
    foot = bone["J_Bip_L_Foot"]
    inf.update(lv=lv, mask_t=mask_t, T=T, foot_pivot=(abs(foot[0]), foot[1]))
    inf["girth"] = float(arm.get("vrb_girth", 0.0))     # 身長に太さが付いていく度合い (_girth_scale)
    _cache[key] = inf
    # 以後の計算は、この辞書を参照する
    return inf


# {
#   "責務": {"_object_info": "メッシュごとの基準情報を集める"},
#   "処理": ["部位ウェイト・垂れ度・肌・左右を求める"],
#   "引数": {"arm": "対象のアーマチュア", "objs": "メッシュの一覧", "bone": "骨の名前と元の頭の位置"},
#   "戻り値": {"inf": "基準値の辞書"}
# }
def _object_info(arm, objs, bone):
    # w は部位ウェイト、drape は垂れ物の度合い、skin は肌の三角形、side は左右の符号
    return {"w": {o.name: _weights(o, arm) for o in objs},
            "drape": {o.name: _drape(o) for o in objs},
            "skin": {o.name: _skin(o) for o in objs},
            "side": {o.name: _side(o) for o in objs},
            "bone": bone}


# {
#   "責務": {"_merged_skin": "全メッシュの頂点と肌を1つにまとめる"},
#   "処理": ["元座標とウェイトを連結し、三角形の番号をずらす"],
#   "引数": {"objs": "メッシュの一覧", "inf": "_info が返す基準値"},
#   "戻り値": {"P": "頂点座標", "W": "部位ウェイト", "T": "三角形"}
# }
def _merged_skin(objs, inf):
    P, W, T, off = [], [], [], 0
    for o in objs:
        tri, _ = inf["skin"][o.name]
        P.append(_get(o.data, "vrb_base"))
        W.append(inf["w"][o.name])
        T.append(tri + off)          # 連結後の頂点番号にずらす
        off += len(P[-1])
    return np.vstack(P), np.vstack(W), np.vstack(T)


# {
#   "責務": {"_bone_levels": "骨の位置から体の各部の高さを決める"},
#   "処理": ["脚・胸・肩・首・頭の高さを計算する"],
#   "引数": {"bone": "骨の名前と元の頭の位置", "top": "肌の最高点の高さ"},
#   "戻り値": {"lv": "部位名と高さの辞書"}
# }
def _bone_levels(bone, top):
    # 単位は m。骨の位置を基準に、各部を測る高さと変形の区切りの高さを決める
    leg_z = bone["J_Bip_L_UpperLeg"][2]
    knee = bone["J_Bip_L_LowerLeg"][2]
    ankle = bone["J_Bip_L_Foot"][2]
    head_z = bone["J_Bip_C_Head"][2]
    sh_z = bone["J_Bip_L_UpperArm"][2]
    # 胸の骨が無い土台は肩の高さから推定する
    bust_bone = bone.get("J_Sec_L_Bust2")
    # bust は乳房の揺れ骨の高さ
    bust_z = bust_bone[2] if bust_bone is not None else sh_z - 0.095
    return {"ankle": ankle + 0.02, "shin": knee - 0.32 * (knee - ankle), "knee": knee,
            "thigh_lower": knee + 0.07, "thigh_upper": leg_z - 0.10, "crotch": leg_z - 0.06,
            "under": bust_z - 0.065, "bust": bust_z, "shoulder": sh_z,
            "neck": bone["J_Bip_C_Neck"][2] + 0.035, "head": head_z,
            "top": top}


# {
#   "責務": {"_girths": "高さごとの周囲長を並べて返す"},
#   "処理": ["各高さで _girth を呼ぶ"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "mask": "対象頂点のマスク", "zs": "高さの並び"},
#   "戻り値": {"lengths": "周囲長の一覧"}
# }
def _girths(P, T, mask, zs):
    # 複数の高さの周長をまとめて測る
    return [_girth(P, T, mask, z) for z in zs]


# {
#   "責務": {"_hip_level": "尻の高さを実測で決める"},
#   "処理": ["股の骨の付近で周囲長が最大の高さを探す"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "mask": "胴のマスク", "bone": "骨の位置"},
#   "戻り値": {"z": "高さ"}
# }
def _hip_level(P, T, mask, bone):
    leg_z = bone["J_Bip_L_UpperLeg"][2]
    # 股関節の少し下から上の範囲で、一番太い高さを尻とする
    zs = np.linspace(leg_z - 0.07, leg_z + 0.05, 25)
    return zs[np.argmax(_girths(P, T, mask, zs))]


# {
#   "責務": {"_waist_level": "腰 (ウエスト) の高さを実測で決める"},
#   "処理": ["尻とアンダーの間で周囲長が最小の高さを探す"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "mask": "胴のマスク", "lv": "各部の高さ"},
#   "戻り値": {"z": "高さ"}
# }
def _waist_level(P, T, mask, lv):
    # 尻とアンダーの間で、一番細い高さをウエストとする
    zs = np.linspace(lv["hip"] + 0.08, lv["under"] - 0.02, 25)
    return zs[np.argmin(_girths(P, T, mask, zs))]


# {
#   "責務": {"_bust_level": "トップの高さを実測で決める"},
#   "処理": ["胸の高さ付近で周囲長が最大の高さを探す"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "mask": "胴のマスク", "lv": "各部の高さ"},
#   "戻り値": {"z": "高さ"}
# }
def _bust_level(P, T, mask, lv):
    bust_z = lv["bust"]
    # 胸の骨の前後 2.5cm で、一番太い高さを胸とする
    zs = np.linspace(bust_z - 0.025, bust_z + 0.025, 11)
    return zs[np.argmax(_girths(P, T, mask, zs))]


# {
#   "責務": {"_section": "指定の高さ付近の断面の範囲を返す"},
#   "処理": ["幅内の頂点を取る", "少なければ幅を広げる", "最小と最大を返す"],
#   "引数": {"P": "頂点座標の配列", "sel": "対象の頂点番号", "z": "高さ", "half": "高さの半幅"},
#   "戻り値": {"lo": "最小座標", "hi": "最大座標"}
# }
def _section(P, sel, z, half=0.02):
    # 高さ z の上下 half m にある点の、最小と最大を返す
    q = P[sel][np.abs(P[sel, 2] - z) < half]
    while len(q) < 4:          # 点が少なすぎるときは幅を広げる
        half *= 1.5
        q = P[sel][np.abs(P[sel, 2] - z) < half]
    return q.min(0), q.max(0)


# {
#   "責務": {"_leg_axis": "脚の中心線と太さを求める"},
#   "処理": ["高さごとの断面中心を求める", "腿上・腿下・脛の半径を求める"],
#   "引数": {"P": "頂点座標の配列", "leg": "左脚の頂点番号", "lv": "各部の高さ", "bone": "骨の位置"},
#   "戻り値": {"axis": "leg_z, leg_cx, leg_cy, r_* の辞書"}
# }
def _leg_axis(P, leg, lv, bone):
    # 脚は高さで中心がずれるので、足首から尻まで 16 段に分けて中心を取る
    zs = np.linspace(bone["J_Bip_L_Foot"][2], lv["hip"], 16)
    sec = [_section(P, leg, z) for z in zs]
    out = {"leg_z": zs,
           "leg_cx": np.array([(a[0] + b[0]) / 2 for a, b in sec]),
           "leg_cy": np.array([(a[1] + b[1]) / 2 for a, b in sec])}
    # 腿上・腿下・脛の半径 (脚を左右へ逃がす量の計算用)
    # 半径は横幅の半分
    for n in ("thigh_upper", "thigh_lower", "shin"):
        a, b = _section(P, leg, lv[n])
        out["r_" + n] = (b[0] - a[0]) / 2
    return out


# {
#   "責務": {"_torso_axis": "胴の前後中心と胸の前端を求める"},
#   "処理": ["高さごとの断面の奥行中心を求める"],
#   "引数": {"P": "頂点座標の配列", "torso": "胴の頂点番号", "lv": "各部の高さ"},
#   "戻り値": {"axis": "torso_z, torso_cy, front の辞書"}
# }
def _torso_axis(P, torso, lv):
    # 胴の前後の中心を、区切りの高さごとに取る
    zs = np.array([lv["thigh_upper"], lv["hip"], lv["waist"], lv["under"], lv["shoulder"], lv["neck"]])
    cy = []
    for z in zs:
        a, b = _section(P, torso, z)
        cy.append((a[1] + b[1]) / 2)
    cy[4] = cy[3]          # 肩の高さは腕が混ざるのでアンダーの中心を使う
    a, b = _section(P, torso, lv["under"])
    return {"torso_z": zs, "torso_cy": np.array(cy), "front": b[1]}


# ---------------------------------------------------------------- 変形
# {
#   "責務": {"_smooth": "0〜1 の smoothstep を計算する"},
#   "処理": ["範囲に丸めて3次曲線にする"],
#   "引数": {"t": "入力値"},
#   "戻り値": {"y": "滑らかにした値"}
# }
def _smooth(t):
    t = np.clip(t, 0, 1)
    # 0〜1 を、両端の傾きが 0 になる曲線にする (区切りで角が出ないように)
    return t * t * (3 - 2 * t)


# {
#   "責務": {"_profile": "制御点の間を smoothstep でつなぐ"},
#   "処理": ["区間を探して補間する"],
#   "引数": {"z": "求める高さ", "zs": "制御点の高さ", "vs": "制御点の値"},
#   "戻り値": {"v": "補間値"}
# }
def _profile(z, zs, vs):
    """制御点の間を smoothstep でつなぐ (範囲外は端の値)。"""
    zs, vs = np.asarray(zs), np.asarray(vs, float)
    # z が挟まる区間を探し、区間の両端の値を滑らかにつなぐ
    i = np.clip(np.searchsorted(zs, z) - 1, 0, len(zs) - 2)
    t = _smooth((z - zs[i]) / (zs[i + 1] - zs[i]))
    return vs[i] + (vs[i + 1] - vs[i]) * t


# {
#   "責務": {"_height_scale": "身長に合わせる高さの倍率を求める"},
#   "処理": ["頭の分を引いた体の高さを元の頭の骨の高さで割る"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"k": "倍率"}
# }
def _height_scale(inf, p):
    lv = inf["lv"]
    # 頭の倍率を先に確保し、残りの身長を首から下の伸縮に割り当てる
    return (p["height"] / 100 - p["head"] * (lv["top"] - lv["head"])) / lv["head"]


# {
#   "責務": {"_girth_scale": "身長を変えたときの横方向の倍率を求める"},
#   "処理": ["高さの倍率を追従の度合いで累乗する"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"g": "倍率"}
# }
def _girth_scale(inf, p):
    """身長を変えたときの横方向の倍率 (頭は変えない)。inf["girth"] は追従の度合い:
    0 (既定) は太さそのまま、0.5 なら身長の伸び縮みの半分ほど太さも付いていく。"""
    # 倍率が 0 以下にならないよう下限を置いてから累乗する
    return max(_height_scale(inf, p), 0.1) ** inf.get("girth", 0.0)


# ===== 変形: 全体の組み立て =====

# {
#   "責務": {"_deform": "元座標と部位ウェイトから新しい座標を作る"},
#   "処理": ["脚・胴・トップを順に変形して身長を掛ける", "頭・足・腕を求めてウェイトで合成する", "垂れた服は腰から吊るす形にする"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "w": "部位ウェイト (N,6)", "drape": "垂れ物の度合い。省略可", "side_of": "脚の左右。省略可"},
#   "戻り値": {"out": "新しい座標 (N,3)"}
# }
def _deform(inf, p, co, w, drape=None, side_of=None):
    """元座標 co (N,3) と部位ウェイト w (N,6) から新しい座標を返す。"""
    k = _height_scale(inf, p)
    g = _girth_scale(inf, p)
    # 太さは横と前後にだけ掛ける
    wide = np.array([g, g, 1.0])
    # 左右の判定と、脚を外へ逃がす量
    sign = _side_sign(co, side_of)
    spread = _leg_spread(inf, p)
    # 脚の変形を掛けるのは、胴と脚・足のウェイトを持つ分
    body_w = w[:, 0] + (w[:, 4] + w[:, 5])
    # 脚 → 胴 → トップ の順に横と奥行を決め、身長を掛ける
    x1, y1 = _deform_legs(inf, p, co, w, sign, spread, body_w)
    x2, y2 = _deform_torso(inf, p, co, x1, y1, body_w)
    x2, y2 = _adjust_bust(inf, p, co, w, x2, y2)
    body = np.stack([x2, y2, _adjust_height(inf, p, co, k)], 1)
    head = _adjust_head(inf, p, co, k)
    foot = _adjust_foot(inf, p, co, k, sign, spread)

    # 部位ウェイトで合成する
    out = body * body_w[:, None]
    # 足は、胴の計算結果との差だけを足のウェイトで上書きする
    out += (foot - np.stack([co[:, 0], co[:, 1], _adjust_height(inf, p, co, k)], 1)) * w[:, 5:6]
    # 腕は肩関節を基準にした剛体的な追従にする
    for col, bn in ((2, "J_Bip_L_UpperArm"), (3, "J_Bip_R_UpperArm")):
        out += _follow_arm(inf, p, co, bn, k, g) * w[:, col:col + 1]
    # 全体に太さを掛けた後で、頭だけは太さを掛けずに加える
    out = out * wide + head * w[:, 1:2]
    if drape is not None and drape.any():
        # 垂れ物は脚の形に沿わせず、別に計算した筒形へ寄せる
        out += (_hang(inf, p, co, k) * wide - out) * drape[:, None]
    return out


# {
#   "責務": {"_side_sign": "頂点の左右の符号を決める"},
#   "処理": ["x の符号を使い、指定がある頂点は置き換える"],
#   "引数": {"co": "元の頂点座標 (N,3)", "side_of": "脚の左右。None 可"},
#   "戻り値": {"sign": "+1 / -1 の配列"}
# }
def _side_sign(co, side_of):
    # 足の骨の重みを持たない頂点は、x の正負で左右を決める
    sign = np.where(co[:, 0] < 0, -1.0, 1.0)
    if side_of is not None:
        sign = np.where(side_of != 0, side_of, sign)
    return sign


# ===== 変形: 高さ・頭・各部の倍率 =====

# {
#   "責務": {"_zmap": "首・胴・腰・脚の長さの倍率を高さに反映する"},
#   "処理": ["区間の境目の高さを集める", "区間ごとに長さを掛けて積み上げる", "境目の間を直線でつなぐ"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "z": "元の高さ (数値か配列)"},
#   "戻り値": {"z": "長さを変えた後の高さ (身長の倍率を掛ける前)"}
# }
def _zmap(inf, p, z):
    lv, bone = inf["lv"], inf["bone"]
    # 区間 (脚・尻・胴・首) の長さに倍率を掛けた折れ線で、高さを置き換える
    ankle, hip = bone["J_Bip_L_Foot"][2], bone["J_Bip_L_UpperLeg"][2]
    neck = bone["J_Bip_C_Neck"][2]
    # 足首より下は変えない。頭の骨より上は頭の調整が受け持つ
    # 両端の -1.0 と 5.0 は、体の範囲の外まで補間するための番兵
    knots = [-1.0, ankle, hip, lv["waist"], neck, lv["head"], 5.0]
    ratios = [1.0, p.get("leg_len", 1.0), p.get("hip_len", 1.0), p.get("torso_len", 1.0),
              p.get("neck_len", 1.0), 1.0]
    out = [knots[0]]
    for i, r in enumerate(ratios):
        out.append(out[-1] + (knots[i + 1] - knots[i]) * r)
    return np.interp(z, knots, out)


# {
#   "責務": {"_adjust_height": "身長の調整を高さに反映する"},
#   "処理": ["長さの調整をしてから倍率を掛ける"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "k": "身長の倍率"},
#   "戻り値": {"z": "新しい高さ"}
# }
def _adjust_height(inf, p, co, k):
    # 区間の伸縮を掛けた高さに、身長の倍率を掛ける
    return _zmap(inf, p, co[:, 2]) * k


# {
#   "責務": {"_adjust_head": "頭の大きさを調整する"},
#   "処理": ["Head 骨を中心に一様拡大する"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "k": "身長の倍率"},
#   "戻り値": {"head": "頭として変形した座標"}
# }
def _adjust_head(inf, p, co, k):
    # Head 骨を中心に一様拡大
    # 基準の Head 骨の高さだけは、胴の伸縮に合わせて移動する
    pv = inf["bone"]["J_Bip_C_Head"]
    stretch = np.array([1.0, 1.0, p.get("head_len", 1.0)])
    return np.array([pv[0], pv[1], _zmap(inf, p, pv[2]) * k]) + (co - pv) * p["head"] * stretch


# {
#   "責務": {"_adjust_shoulder": "肩の高さの胴の倍率を返す"},
#   "処理": ["横は肩幅、奥行はアンダーの変化の半分にする"],
#   "引数": {"p": "体型パラメータ"},
#   "戻り値": {"scale": "(横, 奥行) の倍率"}
# }
def _adjust_shoulder(p):
    # (横, 奥行) の倍率。奥行はアンダーの変化の半分だけ付いていく
    return p["shoulder"], 1 + 0.5 * (p["underbust"] - 1)


# {
#   "責務": {"_follow_arm": "肩幅の変化に腕を追従させる"},
#   "処理": ["肩関節を移して腕を平行移動する", "長さを身長に比例させる"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "bone_name": "上腕の骨の名前", "k": "身長の倍率", "g": "横の倍率"},
#   "戻り値": {"co": "腕として変形した座標"}
# }
def _follow_arm(inf, p, co, bone_name, k, g):
    # 肩関節の移動に平行移動で追従し、長さは身長に比例
    j = inf["bone"][bone_name]
    # 肩の位置は肩幅と高さの変化に合わせて動かす
    nj = np.array([j[0] * p["shoulder"], j[1], _zmap(inf, p, j[2]) * k])
    d = co - j
    return nj + d * np.array([k / g, 1, 1])     # 後で g 倍されて長さは k 倍になる


# {
#   "責務": {"_adjust_underbust": "アンダーの胴の倍率を返す"},
#   "処理": ["横と奥行に同じ倍率を使う"],
#   "引数": {"p": "体型パラメータ"},
#   "戻り値": {"scale": "(横, 奥行) の倍率"}
# }
def _adjust_underbust(p):
    # アンダーは横と奥行を同じ倍率にする
    return p["underbust"], p["underbust"]


# {
#   "責務": {"_adjust_bust": "トップ (胸のふくらみ) を調整する"},
#   "処理": ["胸の範囲と前側の度合いを求める", "前へ出し、横へ少し広げる"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "w": "部位ウェイト", "x2": "変形中の x", "y2": "変形中の y"},
#   "戻り値": {"x2": "新しい x", "y2": "新しい y"}
# }
def _adjust_bust(inf, p, co, w, x2, y2):
    # 前側のふくらみだけを出し入れ (アンダーとは独立)
    lv = inf["lv"]
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    # tcy はその高さの胴の前後中心
    tcy = np.interp(z, inf["torso_z"], inf["torso_cy"])
    # 胸の左右の中心は x=±6cm。そこから離れるほど、また上下に離れるほど効果を弱める
    ex = (np.abs(x) - 0.06) / 0.085
    ez = (z - (lv["bust"] - 0.01)) / np.where(z < lv["bust"], 0.062, 0.095)
    bump = _smooth(1 - ex * ex - ez * ez)
    # 背中側は動かさない
    front = _smooth((y - tcy) / max(inf["front"] - tcy.min(), 0.03) * 1.5)
    # 倍率 1 からの差分だけを足す (m 単位で前に 4.5cm、外に 0.8cm)
    amt = (p["bust"] - 1) * bump * front * w[:, 0]
    y2 = y2 + amt * 0.045
    x2 = x2 + np.clip(x / 0.02, -1, 1) * amt * 0.008      # 中央で裂けないよう連続に
    return x2, y2


# {
#   "責務": {"_adjust_waist": "腰 (ウエスト) の胴の倍率を返す"},
#   "処理": ["横と奥行に同じ倍率を使う"],
#   "引数": {"p": "体型パラメータ"},
#   "戻り値": {"scale": "(横, 奥行) の倍率"}
# }
def _adjust_waist(p):
    # ウエストも横と奥行は同じ倍率
    return p["waist"], p["waist"]


# {
#   "責務": {"_adjust_hip": "おしり回りの胴の倍率を返す"},
#   "処理": ["横と奥行に同じ倍率を使う"],
#   "引数": {"p": "体型パラメータ"},
#   "戻り値": {"scale": "(横, 奥行) の倍率"}
# }
def _adjust_hip(p):
    # 尻も横と奥行は同じ倍率
    return p["hip"], p["hip"]


# {
#   "責務": {"_adjust_thigh_upper": "腿の上側の太さを返す"},
#   "処理": ["倍率と左右へ逃がす量を求める"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"scale": "太さの倍率", "spread": "逃がす量"}
# }
def _adjust_thigh_upper(inf, p):
    # (太さの倍率, 左右へ逃がしたい量 m)
    return p["thigh_upper"], (p["thigh_upper"] - 1) * inf["r_thigh_upper"]


# {
#   "責務": {"_adjust_thigh_lower": "腿の下側の太さを返す"},
#   "処理": ["倍率と左右へ逃がす量を求める"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"scale": "太さの倍率", "spread": "逃がす量"}
# }
def _adjust_thigh_lower(inf, p):
    # 返すのは (太さの倍率, 半径の増分 m)
    return p["thigh_lower"], (p["thigh_lower"] - 1) * inf["r_thigh_lower"]


# {
#   "責務": {"_adjust_shin": "脛の太さを返す"},
#   "処理": ["倍率と左右へ逃がす量を求める"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"scale": "太さの倍率", "spread": "逃がす量"}
# }
def _adjust_shin(inf, p):
    # 脛も腿と同じ形で返す
    return p["shin"], (p["shin"] - 1) * inf["r_shin"]


# {
#   "責務": {"_adjust_foot": "足の大きさを調整する"},
#   "処理": ["足の付け根を中心に長さと幅を変える", "高さは身長に従う"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "k": "身長の倍率", "sign": "左右の符号", "spread": "脚を離す量"},
#   "戻り値": {"foot": "足として変形した座標"}
# }
def _adjust_foot(inf, p, co, k, sign, spread):
    # かかと・つま先の長さと幅 (高さは身長に従う)
    # 足首を軸に足を拡大し、脚を離した分だけ左右へずらす
    x, y = co[:, 0], co[:, 1]
    px, py = inf["foot_pivot"]
    f = p["foot"]
    return np.stack([sign * (px + spread) + (x - sign * px) * f,
                     py + (y - py) * f,
                     _adjust_height(inf, p, co, k)], 1)


# {
#   "責務": {"_leg_spread": "左右の脚を離す量を決める"},
#   "処理": ["腿上・腿下・脛の逃がす量の最大を使う"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": {"spread": "距離 m"}
# }
def _leg_spread(inf, p):
    # 腿や脛が太いぶん、左右の脚を離す量
    # 一番張り出す部分の値を使い、左右が重ならないように 0.9 倍ずつ離す
    return 0.9 * max(0.0, _adjust_thigh_upper(inf, p)[1],
                     _adjust_thigh_lower(inf, p)[1],
                     _adjust_shin(inf, p)[1])


# {
#   "責務": {"_leg_profile": "高さごとの脚の太さ倍率を作る"},
#   "処理": ["足首から尻までの制御点をつなぐ"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "z": "高さの配列"},
#   "戻り値": {"s": "倍率の配列"}
# }
def _leg_profile(inf, p, z):
    lv = inf["lv"]
    # tu は腿の上側、tl は下側、ts は脛の倍率
    tu, tl, ts = _adjust_thigh_upper(inf, p)[0], _adjust_thigh_lower(inf, p)[0], _adjust_shin(inf, p)[0]
    knee = 1 + 0.35 * (tl - 1 + ts - 1)          # 膝は上下の変化を少しだけ受ける
    return _profile(z, [lv["ankle"], lv["shin"], lv["knee"], lv["thigh_lower"], lv["thigh_upper"], lv["hip"]],
                    [1, ts, knee, tl, tu, 1])


# ===== 変形: 脚・胴・垂れ物 =====

# {
#   "責務": {"_deform_legs": "脚の太さと左右の間隔を変える"},
#   "処理": ["脚の中心まわりに拡大する", "効かせる度合いを掛けて足す"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "w": "部位ウェイト", "sign": "左右の符号", "spread": "脚を離す量", "body_w": "胴と脚のウェイト"},
#   "戻り値": {"x": "新しい x", "y": "新しい y"}
# }
def _deform_legs(inf, p, co, w, sign, spread, body_w):
    # 脚の中心まわりに太さを変え、腿が太いぶんは左右へ逃がす
    lv = inf["lv"]
    # 脚の中心は左右対称なので、x の符号を合わせる
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    s = _leg_profile(inf, p, z)
    cx = np.interp(z, inf["leg_z"], inf["leg_cx"]) * sign
    cy = np.interp(z, inf["leg_z"], inf["leg_cy"])
    # m: 脚の変形を効かせる度合い
    # 正中線と股の近くでは効果を弱め、左右の脚がつながる所を裂かない
    side = np.maximum(_smooth(np.abs(x) / 0.05), _smooth((lv["crotch"] - z) / 0.03))
    below = _smooth((lv["hip"] + 0.02 - z) / (lv["hip"] + 0.02 - lv["crotch"]))
    m = side * below * body_w * (1 - _smooth((w[:, 0] - 0.5) * 2) * _smooth((z - lv["hip"]) / 0.05))
    dx = ((x - cx) * (s - 1) + sign * spread) * m
    dy = (y - cy) * (s - 1) * m
    return x + dx, y + dy


# {
#   "責務": {"_deform_torso": "胴の高さごとの太さを変える"},
#   "処理": ["尻・腰・アンダー・肩の倍率をつなぐ", "胴の中心まわりに拡大する"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "x1": "変形中の x", "y1": "変形中の y", "body_w": "胴と脚のウェイト"},
#   "戻り値": {"x2": "新しい x", "y2": "新しい y"}
# }
def _deform_torso(inf, p, co, x1, y1, body_w):
    # 胴は高さごとの横 (sx)・奥行 (sy) 倍率をつなぐ
    lv = inf["lv"]
    z = co[:, 2]
    # 区切りの高さごとの (横, 奥行) 倍率。両端は変えない
    # 区切りの高さと、そこでの倍率を並べる
    zs = [lv["thigh_upper"], lv["hip"], lv["waist"], lv["under"], lv["shoulder"], lv["neck"]]
    scales = [(1, 1), _adjust_hip(p), _adjust_waist(p),
              _adjust_underbust(p), _adjust_shoulder(p), (1, 1)]
    sx = _profile(z, zs, [s[0] for s in scales])
    sy = _profile(z, zs, [s[1] for s in scales])
    tcy = np.interp(z, inf["torso_z"], inf["torso_cy"])
    # 横は中心 x=0、奥行は胴の前後中心を軸に広げる
    x2 = x1 + x1 * (sx - 1) * body_w
    y2 = y1 + (y1 - tcy) * (sy - 1) * body_w
    return x2, y2


# {
#   "責務": {"_hang": "スカートを腰から裾へ吊るした形にする"},
#   "処理": ["広げる倍率を決める", "高さごとの倍率をぼかして適用する"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "co": "元の頂点座標 (N,3)", "k": "身長の倍率"},
#   "戻り値": {"co": "新しい座標"}
# }
def _hang(inf, p, co, k):
    """スカート: 広げるときは腰から裾まで同じ倍率 (脚が突き抜けない大きさ)。"""
    lv = inf["lv"]
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    # 腿の太りを裾の広がりに換算する (0.15 は基準にする脚まわりの半径 m)
    grow = (p["thigh_upper"] - 1) * inf["r_thigh_upper"] * 1.9 / 0.15
    big = max(p["hip"], 1 + grow)
    # 細くする場合は裾を絞らない
    hem = big if big > 1 else 1.0
    # 折れ線の倍率をぼかして、腰の所で角が立たないようにする
    # 5mm 刻みの高さごとに倍率を作ってから、ぼかす
    g = np.arange(lv["thigh_upper"] - 0.3, lv["under"] + 0.15, 0.005)
    # 腰より上は服 (上着) と同じ倍率。腿だけ太いぶんは腰の下から裾へ広げる
    zs = [lv["thigh_upper"], lv["hip"] - 0.035, lv["waist"], lv["under"]]
    raw = np.interp(g, zs, [hem, p["hip"], p["waist"], p["underbust"]])
    # σ=3.5cm のガウス窓
    kernel = np.exp(-0.5 * (np.arange(-20, 21) * 0.005 / 0.035) ** 2)
    smooth = np.convolve(np.pad(raw, 20, "edge"), kernel / kernel.sum(), "valid")
    sx = np.interp(z, g, smooth)
    cy = np.interp(z, inf["torso_z"], inf["torso_cy"])
    return np.stack([x * sx, cy + (y - cy) * sx, _zmap(inf, p, z) * k], 1)


# ===== 体型の適用と骨の移動 =====

# {
#   "責務": {"default_params": "元の体型のパラメータを返す"},
#   "処理": ["肌の最高点から身長を求め、他は 1.0 にする"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"params": "体型の辞書"}
# }
def default_params(arm):
    # 肌の一番高い点を身長とする (髪は含めない)
    top = 0.0
    for o in meshes(arm):
        _, used = _skin(o)
        if len(used):
            top = max(top, _get(o.data, "vrb_base")[used, 2].max())
    # 身長は cm、他は倍率
    return {"height": round(float(top) * 100, 3), **{n: 1.0 for n in RATIOS}}


# {
#   "責務": {"apply": "体型を変えてメッシュと骨に反映する"},
#   "処理": ["パラメータを更新して検査する", "メッシュと骨を変形する"],
#   "引数": {"arm": "対象のアーマチュア", "changes": "変える項目と値。height=None は元の身長"},
#   "戻り値": {"p": "適用後の体型パラメータ"}
# }
def apply(arm, **changes):
    """体型を変える。指定しなかった項目は直前の値のまま。height=None で元の身長。"""
    # 指定の無い項目は、今の値を保つ
    p = _updated_params(arm, changes)
    inf = _info(arm)
    # 首から下がほぼ無くなる指定は、形が壊れるので断る
    if _height_scale(inf, p) <= 0.1:
        raise ValueError("身長に対して頭が大きすぎます")
    # 編集モードでは頂点を書き換えられない
    if arm.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    for o in meshes(arm):
        _deform_mesh(inf, p, o)
    # メッシュを変形した後、骨も同じ計算で動かす
    _move_bones(arm, inf, p)
    arm["vrb_params"] = p
    bpy.context.view_layer.update()
    return p


# {
#   "責務": {"params": "保存されている体型の指定を、後から増えた項目も含めて返す"},
#   "処理": ["元の倍率で埋めた辞書に、保存されている値を重ねる"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"p": "体型パラメータ"}
# }
def params(arm):
    # 後から増えた項目は 1.0 で補う
    return {**{n: 1.0 for n in RATIOS}, **dict(arm["vrb_params"])}


# {
#   "責務": {"_updated_params": "変更を重ねた体型パラメータを作る"},
#   "処理": ["未知の項目を拒む", "下限に丸めて重ねる"],
#   "引数": {"arm": "対象のアーマチュア", "changes": "変える項目と値の辞書"},
#   "戻り値": {"p": "体型パラメータ"}
# }
def _updated_params(arm, changes):
    # 綴り違いを黙って無視しない
    bad = set(changes) - set(RATIOS) - {"height"}
    if bad:
        raise TypeError(f"unknown parameter: {sorted(bad)}")
    p = params(arm)
    for n, v in changes.items():
        if n == "height":
            # None は元の身長に戻す。30cm 未満は受け付けない
            p[n] = default_params(arm)[n] if v is None else max(float(v), 30.0)
        else:
            p[n] = max(float(v), MIN_RATIO)
    return p


# {
#   "責務": {"_deform_mesh": "1つのメッシュを変形する"},
#   "処理": ["元の形から頂点と表情キーを計算して書く"],
#   "引数": {"inf": "_info が返す基準値", "p": "体型パラメータ", "o": "対象オブジェクト"},
#   "戻り値": []
# }
def _deform_mesh(inf, p, o):
    me, w = o.data, inf["w"][o.name]
    d, sd = inf["drape"][o.name], inf["side"][o.name]
    # 常に元の形から計算するので、何度変えても崩れが蓄積しない
    new = _deform(inf, p, _get(me, "vrb_base"), w, d, sd).astype(np.float32)
    # 表情キーも元の形から同じ変形をする
    if me.shape_keys:
        for i, kb in enumerate(me.shape_keys.key_blocks):
            kb.data.foreach_set(
                "co", _deform(inf, p, _get(me, f"vrb_key{i}"), w, d, sd).astype(np.float32).ravel())
    me.vertices.foreach_set("co", new.ravel())
    me.update()


# {
#   "責務": {"_move_bones": "骨を体型に合わせて移動する"},
#   "処理": ["移動先を計算して書き込む"],
#   "引数": {"arm": "対象のアーマチュア", "inf": "_info が返す基準値", "p": "体型パラメータ"},
#   "戻り値": []
# }
def _move_bones(arm, inf, p):
    names = [b.name for b in arm.data.bones]
    # 移動先を計算してから、編集モードで書き込む
    _write_bone_heads(arm, names, _bone_targets(arm, inf, p, names))


# {
#   "責務": {"_bone_targets": "骨の頭の移動先を計算する"},
#   "処理": ["部位ウェイトを作って変形する", "Root は動かさない"],
#   "引数": {"arm": "対象のアーマチュア", "inf": "_info が返す基準値", "p": "体型パラメータ", "names": "骨の名前の一覧"},
#   "戻り値": {"new": "移動先座標"}
# }
def _bone_targets(arm, inf, p, names):
    co = np.array([inf["bone"][n] for n in names])
    w = np.zeros((len(names), len(KINDS)))
    for i, n in enumerate(names):
        # 骨は自分の部位だけに属するものとして、重み 1 にする
        w[i, KINDS.index(_group_of(n, arm))] = 1
    d = np.array([float(any(k in n for k in SKIRT)) for n in names])
    new = _deform(inf, p, co, w, d)
    for i, n in enumerate(names):   # 脚・胴の関節は太さの影響を受けない (胴中心の拡大のみ)
        if n == "Root":
            new[i] = co[i]
    return new


# {
#   "責務": {"_write_bone_heads": "骨の頭の位置を書き換える"},
#   "処理": ["編集モードで向きと長さを保って移す", "元の表示状態に戻す"],
#   "引数": {"arm": "対象のアーマチュア", "names": "骨の名前の一覧", "new": "移動先座標"},
#   "戻り値": []
# }
def _write_bone_heads(arm, names, new):
    # 編集モードに入るため一時的に表示してアクティブにする
    # 元の状態を控えて、後で戻す
    vl = bpy.context.view_layer
    prev = vl.objects.active
    hidden = arm.hide_get()
    arm.hide_set(False)
    vl.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for b in eb:
        # 接続されたままだと、親の先端に引っ張られて付け根を動かせない
        b.use_connect = False
    for i, n in enumerate(names):
        b = eb[n]
        d = (b.tail - b.head).copy()          # 向きと長さは保って付け根だけ動かす
        b.head = new[i]
        b.tail = b.head + d
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.hide_set(hidden)
    vl.objects.active = prev


# {
#   "責務": {"reset": "体型を元に戻す"},
#   "処理": ["全項目を初期値にして apply する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"p": "適用後の体型パラメータ"}
# }
def reset(arm):
    # 身長は None で元の値、倍率は全部 1.0
    return apply(arm, height=None, **{n: 1.0 for n in RATIOS})


# ---------------------------------------------------------------- 測定
# {
#   "責務": {"_hull_length": "点群の凸包の周長を求める"},
#   "処理": ["上下の凸包を作って辺の長さを足す"],
#   "引数": {"pts": "2次元の点の配列"},
#   "戻り値": {"length": "周長 m"}
# }
def _hull_length(pts):
    # 丸めてから重複を除く。3 点未満は周長 0
    pts = sorted(set(map(tuple, np.round(pts, 6))))
    if len(pts) < 3:
        return 0.0

    # {
    #   "責務": {"half": "凸包の片側の点列を作る"},
    #   "処理": ["内側に曲がる点を取り除きながら積む"],
    #   "引数": {"seq": "並べ替えた点列"},
    #   "戻り値": {"hull": "終点を除く片側の点"}
    # }
    def half(seq):
        # 外積が 0 以下の点は、凸包の内側か一直線上なので取り除く
        h = []
        for q in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]

    # 下側と上側をつないで一周にし、辺の長さを足す
    h = np.array(half(pts) + half(pts[::-1]))
    return float(np.linalg.norm(h - np.roll(h, -1, 0), axis=1).sum())


# {
#   "責務": {"_girth": "指定の高さの周囲長を測る"},
#   "処理": ["対象の三角形の辺と水平面の交点を取る", "凸包の周長を返す"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "sel": "対象頂点のマスク", "z": "高さ"},
#   "戻り値": {"length": "周囲長 m"}
# }
def _girth(P, T, sel, z):
    """sel の頂点だけからなる肌の三角形を高さ z で切り、巻き尺 (凸包) の長さ m。"""
    # 断面の周長は、高さ z の平面と三角形の辺の交点の凸包で測る
    t = T[sel[T].all(1)]
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a, b = P[e[:, 0]], P[e[:, 1]]
    # 平面をまたぐ辺だけが対象
    hit = (a[:, 2] - z) * (b[:, 2] - z) < 0
    a, b = a[hit], b[hit]
    # 辺の上の交点を線形補間で求める
    f = ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    return _hull_length((a + (b - a) * f)[:, :2])


# {
#   "責務": {"measure": "素肌の寸法を cm で測る"},
#   "処理": ["今の頂点と部位の範囲を用意する", "部位ごとに測る"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"out": "項目ごとの寸法 cm"}
# }
def measure(arm):
    """素肌の寸法 (cm)。服の厚みは含まない。肩幅は肩関節の間隔。"""
    inf = _info(arm)
    lv, p = inf["lv"], params(arm)
    k = _height_scale(inf, p)
    objs = meshes(arm)
    # P は今の形、B は元の形。左右の判定は元の形で行う
    P = np.vstack([_coords(o.data.vertices, len(o.data.vertices)) for o in objs]).astype(float)
    W = np.vstack([inf["w"][o.name] for o in objs])
    B = np.vstack([_get(o.data, "vrb_base") for o in objs])
    T, S = inf["T"], np.unique(inf["T"])
    skin = np.zeros(len(P), bool)
    skin[S] = True
    torso = inf["mask_t"]
    # 左脚だけを測る
    leg = skin & ((W[:, 4] + W[:, 5]) > 0.5) & (B[:, 0] > 0)
    out = {"height": P[skin, 2].max()}
    # 頭は元の形の高さを変形後の高さに直してから測る
    out["head"] = _measure_head(
        P, T, skin & (W[:, 1] > 0.9), {**lv, "head": float(_zmap(inf, p, lv["head"]))}, p, k)
    out["shoulder"] = _measure_shoulder(arm)
    for n, key in (("underbust", "under"), ("bust", "bust"), ("waist", "waist"), ("hip", "hip")):
        # 各部の高さも、変形後の高さに直して周長を測る
        out[n] = _girth(P, T, torso, _zmap(inf, p, lv[key]) * k)
    for n in ("thigh_upper", "thigh_lower", "shin"):
        out[n] = _girth(P, T, leg, _zmap(inf, p, lv[n]) * k)
    out["foot"] = _measure_foot(P, skin & (W[:, 5] > 0.5) & (B[:, 0] > 0))
    # m から cm に直す
    return {n: round(float(v) * 100, 2) for n, v in out.items()}


# {
#   "責務": {"_measure_head": "頭回りを測る"},
#   "処理": ["眉の高さを今の倍率に直して周囲長を測る"],
#   "引数": {"P": "頂点座標の配列", "T": "肌の三角形の頂点番号", "sel": "頭のマスク", "lv": "各部の高さ", "p": "体型パラメータ", "k": "身長の倍率"},
#   "戻り値": {"length": "頭回り m"}
# }
def _measure_head(P, T, sel, lv, p, k):
    brow = lv["head"] + 0.55 * (lv["top"] - lv["head"])          # 眉の高さ (元の形)
    # 眉の位置は、頭の拡大に合わせて上下する
    return _girth(P, T, sel, lv["head"] * k + (brow - lv["head"]) * p["head"])


# {
#   "責務": {"_measure_shoulder": "肩幅を測る"},
#   "処理": ["左右の肩関節の間隔を取る"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"width": "肩幅 m"}
# }
def _measure_shoulder(arm):
    # 左右の肩関節の間隔を肩幅とする
    return abs(arm.data.bones["J_Bip_L_UpperArm"].head_local.x
               - arm.data.bones["J_Bip_R_UpperArm"].head_local.x)


# {
#   "責務": {"_measure_foot": "足の長さを測る"},
#   "処理": ["左足の前後の幅を取る"],
#   "引数": {"P": "頂点座標の配列", "sel": "左足のマスク"},
#   "戻り値": {"length": "長さ m"}
# }
def _measure_foot(P, sel):
    # 足の前後の長さ
    return np.ptp(P[sel, 1])


# {
#   "責務": {"fit": "cm で指定した寸法に倍率を合わせる"},
#   "処理": ["身長を先に適用する", "測定と倍率の更新を繰り返す", "実測と目標を返す"],
#   "引数": {"arm": "対象のアーマチュア", "tol": "許容する差 cm", "rounds": "繰り返しの上限", "targets": "合わせる項目と目標 cm"},
#   "戻り値": {"res": "{項目: (実測cm, 目標cm)}"}
# }
def fit(arm, tol=0.3, rounds=12, **targets):
    """cm で指定した寸法に倍率を合わせる。戻り値 {項目: (実測cm, 目標cm)}。
    形の制約で届かない項目は差が tol より大きいまま返る。"""
    bad = set(targets) - set(RATIOS) - {"height"}
    if bad:
        raise TypeError(f"unknown target: {sorted(bad)}")
    # 身長は直接指定できるので、先に適用する
    if "height" in targets:
        apply(arm, height=targets["height"])
    goals = {n: float(v) for n, v in targets.items() if n != "height"}
    hist = {}          # 項目ごとの前回の (倍率, 実測cm)
    m = measure(arm)
    # 各部は互いに影響するので、測り直しながら繰り返し寄せる
    for _ in range(rounds):
        if all(abs(m[n] - g) <= tol for n, g in goals.items()):
            break
        # 全項目の次の倍率を決めてから、まとめて適用する
        step = {n: _next_ratio(n, params(arm)[n], m[n], g, hist) for n, g in goals.items()}
        apply(arm, **step)
        m = measure(arm)
    # 目標との比較ができるように、(実測, 目標) の組で返す
    res = {n: (m[n], g) for n, g in goals.items()}
    if "height" in targets:
        res["height"] = (m["height"], float(targets["height"]))
    return res


# {
#   "責務": {"_next_ratio": "次に試す倍率を見積もる"},
#   "処理": ["前回との差から傾きを求める", "傾きが使えなければ初期値を使う", "変化量を制限して返す"],
#   "引数": {"n": "項目名", "v": "今の倍率", "cur": "今の実測 cm", "goal": "目標 cm", "hist": "前回の記録 (更新する)"},
#   "戻り値": {"v": "次の倍率"}
# }
def _next_ratio(n, v, cur, goal, hist):
    # 前回との差が十分あれば、実測の傾きから次の値を決める (割線法)
    if n in hist and abs(cur - hist[n][1]) > 1e-3 and abs(v - hist[n][0]) > 1e-4:
        slope = (cur - hist[n][1]) / (v - hist[n][0])
    else:                       # 初回の見積もり
        slope = 4.0 if n == "bust" else max(cur, 1.0) / v
    # 傾きが負や 0 だと発散するので、初期の見積もりに戻す
    if slope <= 0:
        slope = 4.0 if n == "bust" else max(cur, 1.0) / v
    hist[n] = (v, cur)
    # 1 回の変更は ±0.8 倍までにして、行き過ぎを防ぐ
    return v + float(np.clip((goal - cur) / slope, -0.8, 0.8))


# ---------------------------------------------------------------- 素肌
# {
#   "責務": {"skin_holes": "肌テクスチャが透明に抜かれている割合を調べる"},
#   "処理": ["体の肌の三角形ごとに内部の画素を調べる", "面積比にする"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"out": "材質名と割合の辞書"}
# }
def skin_holes(arm):
    """服の下で肌テクスチャが透明に抜かれている割合 (肌の三角形の面積比)。"""
    out = {}
    for o in meshes(arm):
        me = o.data
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data
        for i, s in enumerate(o.material_slots):
            if not (s.material and "SKIN" in s.material.name and o.name.startswith("Body")):
                continue
            # 肌の材質の画像の透明度を使って、面ごとに穴を調べる
            img = _image(s.material)
            a = _pixels(img)[:, :, 3]
            h, w = a.shape
            total = holes = 0.0
            for t in me.loop_triangles:
                if t.material_index != i:
                    continue
                q = np.array([uv[l].uv[:] for l in t.loops])
                # 三角形の中心と、各頂点寄りの 3 点の透明度を調べる
                c = np.array([q.mean(0), *(q * 0.6 + q.mean(0) * 0.4)])
                # UV は繰り返すので、1 で割った余りを画素の位置にする
                px = np.clip((c % 1.0 * (w, h)).astype(int), 0, (w - 1, h - 1))
                total += t.area
                # 面積で重み付けした、透けている割合
                holes += t.area * (a[px[:, 1], px[:, 0]] < 0.5).mean()
            out[s.material.name] = round(holes / total, 3)
    return out


# {
#   "責務": {"_image": "材質のベース色テクスチャを返す"},
#   "処理": ["色の入力につながる画像ノードを優先する"],
#   "引数": {"mat": "材質"},
#   "戻り値": {"image": "画像"}
# }
def _image(mat):
    """ベース色のテクスチャ。"""
    nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    for n in nodes:
        # 色の入力につながる画像を優先する (法線などの画像を避ける)
        if any(l.to_socket.name in ("Base Color", "Color", "A", "B") for l in n.outputs["Color"].links):
            return n.image
    return nodes[0].image


# {
#   "責務": {"_pixels": "画像の画素を配列で取り出す"},
#   "処理": ["RGBA を一括取得する"],
#   "引数": {"img": "画像"},
#   "戻り値": {"a": "(高さ, 幅, 4) の配列"}
# }
def _pixels(img):
    # 画素を (高さ, 幅, RGBA) の配列にする
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)


# {
#   "責務": {"fill_skin": "体の肌テクスチャの抜けた所を肌色で塗る"},
#   "処理": ["体の肌材質ごとに塗り直す"],
#   "引数": {"arm": "対象のアーマチュア", "plain": "全面を肌色一色にするか"},
#   "戻り値": []
# }
def fill_skin(arm, plain=False):
    """着せ替え用: 体の肌テクスチャの抜けた所を肌色で塗る。
    plain=True は全面を肌色一色にする (描き込まれた靴下や下着の柄も消える)。"""
    for o in meshes(arm):
        # 肌の塗り直しは Body だけが対象
        if not o.name.startswith("Body"):
            continue
        for s in o.material_slots:
            mat = s.material
            if mat and "SKIN" in mat.name:
                _fill_material(mat, plain)


# {
#   "責務": {"_fill_material": "肌材質1つを塗り直す"},
#   "処理": ["元画像を読み、肌色で塗って差し替える"],
#   "引数": {"mat": "肌の材質", "plain": "全面を肌色一色にするか"},
#   "戻り値": []
# }
def _fill_material(mat, plain):
    # 塗り直しのときも、元の画像から作る
    # 塗る前の元画像の名前を控えていれば、そこから作り直す (重ね塗りを防ぐ)
    src = bpy.data.images.get(mat.get("vrb_skin_src", "")) or _image(mat)
    px = _pixels(src)
    _paint_skin(px, _skin_color(px), plain)
    _swap_image(mat, src, px)


# {
#   "責務": {"_skin_color": "画像から肌色を推定する"},
#   "処理": ["不透明で明るく赤みのある画素の中央値を取る"],
#   "引数": {"px": "画素の配列"},
#   "戻り値": {"color": "RGB"}
# }
def _skin_color(px):
    c = px[px[:, :, 3] > 0.99][:, :3]
    # 透明な所や服の色を除いて、中央値を取る
    c = c[(c[:, 0] > 0.7) & (c[:, 0] > c[:, 2])]          # 明るく赤みのある画素だけを肌とみなす
    return np.median(c, 0)


# {
#   "責務": {"_paint_skin": "画素を肌色で塗る"},
#   "処理": ["一色塗りか、透明部分への合成をする", "不透明にする"],
#   "引数": {"px": "画素の配列 (書き換える)", "color": "肌色", "plain": "全面を一色にするか"},
#   "戻り値": []
# }
def _paint_skin(px, color, plain):
    if plain:
        px[:, :, :3] = color
    else:
        # 今の画像を、肌色の下地の上に重ねる
        al = px[:, :, 3:4]
        px[:, :, :3] = px[:, :, :3] * al + color * (1 - al)
    px[:, :, 3] = 1


# {
#   "責務": {"_swap_image": "塗った画像を作って材質に差し替える"},
#   "処理": ["画像を作って同梱する", "元画像を使うノードを置き換える", "元画像名を記録する"],
#   "引数": {"mat": "肌の材質", "src": "元の画像", "px": "塗った画素"},
#   "戻り値": []
# }
def _swap_image(mat, src, px):
    img = bpy.data.images.new(src.name + "_filled", src.size[0], src.size[1], alpha=True)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    for n in mat.node_tree.nodes:
        # 同じ画像を使うノードを、全部差し替える
        if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith(src.name):
            n.image = img
    mat["vrb_skin_src"] = src.name
    # 元画像は使われなくなっても残す (塗り直しに使う)
    src.use_fake_user = True


# ---------------------------------------------------------------- UI
# {
#   "責務": {"_target_arm": "UI の操作対象のアーマチュアを探す"},
#   "処理": ["選択、その親、シーン内の順に探す"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": {"arm": "アーマチュア。無ければ None"}
# }
def _target_arm(context):
    o = context.object
    # 選択中のもの、その親、シーン内の順に素体を探す
    if o and o.type == "ARMATURE" and o.get("vrb"):
        return o
    if o and o.parent and o.parent.get("vrb"):
        return o.parent
    return next((o for o in context.scene.objects if o.type == "ARMATURE" and o.get("vrb")), None)


_syncing = False


# {
#   "責務": {"_on_change": "スライダーの変更を体型に反映する"},
#   "処理": ["同期中でなければ apply する"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": []
# }
def _on_change(self, context):
    arm = _target_arm(context)
    # _sync が値を書き戻す間は、再計算しない
    if arm and not _syncing:
        apply(arm, **{n: getattr(self, n) for n in ("height",) + RATIOS})


# {
#   "責務": {"_sync": "体型の値を画面のプロパティへ写す"},
#   "処理": ["反映を止めて値を書く"],
#   "引数": {"context": "Blender のコンテキスト", "arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _sync(context, arm):
    global _syncing
    # setattr でも update が呼ばれるので、適用が繰り返されないようにする
    _syncing = True
    for n, v in params(arm).items():
        setattr(context.scene.vrb, n, v)
    _syncing = False


_BaseProps = {n: bpy.props.FloatProperty(name=LABELS[n], default=1.0, min=MIN_RATIO,
                                          step=2, precision=2, update=_on_change) for n in RATIOS}
_BaseProps["height"] = bpy.props.FloatProperty(name="身長 cm", default=160, min=HEIGHT_RANGE[0], max=HEIGHT_RANGE[1],
                                               step=50, precision=1, update=_on_change)
_TargetProps = {"t_" + n: bpy.props.FloatProperty(name=LABELS[n] + " cm", default=0, min=0, precision=1)
                for n in RATIOS}

VRB_Props = type("VRB_Props", (bpy.types.PropertyGroup,), {"__annotations__": {**_BaseProps, **_TargetProps}})


# {
#   "責務": {"VRB_OT_load": "素体を読み込むボタン"},
#   "フィールド": {"base": "読み込む素体名"},
#   "処理": ["読み込んで画面の値をそろえる"]
# }
class VRB_OT_load(bpy.types.Operator):
    bl_idname = "vrb.load"
    bl_label = "土台を読み込む"
    base: bpy.props.StringProperty(default=DEFAULT_BASE)

    # {
    #   "責務": {"execute": "素体を読み込む"},
    #   "処理": ["load して _sync する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED"}
    # }
    def execute(self, context):
        # clear=False にして、画面から読み込むときは今のシーンを消さない
        _sync(context, load(self.base, clear=False))
        return {"FINISHED"}


# {
#   "責務": {"VRB_OT_action": "体型の操作ボタン"},
#   "フィールド": {"mode": "操作の種類 (reset / measure / fit / fill)"},
#   "処理": ["mode に応じて実行して画面を同期する"]
# }
class VRB_OT_action(bpy.types.Operator):
    bl_idname = "vrb.action"
    bl_label = "体型操作"
    bl_options = {"UNDO"}
    mode: bpy.props.StringProperty()

    # {
    #   "責務": {"execute": "指定の体型操作を実行する"},
    #   "処理": ["対象が無ければ中止", "mode で分岐する", "画面の値を同期する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED か CANCELLED"}
    # }
    def execute(self, context):
        arm = _target_arm(context)
        if not arm:
            return {"CANCELLED"}
        pr = context.scene.vrb
        # mode ごとに処理を分ける。最後に画面の値を実際の体型に合わせる
        if self.mode == "reset":
            reset(arm)
        elif self.mode == "measure":
            for n, v in measure(arm).items():
                if n != "height":
                    setattr(pr, "t_" + n, v)
        elif self.mode == "fit":
            goals = {n: getattr(pr, "t_" + n) for n in RATIOS if getattr(pr, "t_" + n) > 0}
            # 0.5cm を超える差が残った項目だけを知らせる
            miss = [f"{LABELS[n]} {a}/{g:.1f}" for n, (a, g) in fit(arm, **goals).items() if abs(a - g) > 0.5]
            if miss:
                self.report({"WARNING"}, "届かない項目: " + ", ".join(miss))
        elif self.mode == "fill":
            fill_skin(arm)
        _sync(context, arm)
        return {"FINISHED"}


# {
#   "責務": {"VRB_PT_panel": "体型調整のパネル"},
#   "フィールド": {"bl_label": "見出し", "bl_category": "タブ名"},
#   "処理": ["倍率・cm 指定・肌塗りの欄を描く"]
# }
class VRB_PT_panel(bpy.types.Panel):
    bl_label = "体型"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "体型"

    # {
    #   "責務": {"draw": "体型パネルを描く"},
    #   "処理": ["素体が無ければ読み込みボタンだけ出す", "スライダーとボタンを並べる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 上から 倍率の指定、cm の指定、肌塗り の順に並べる
        col, pr = self.layout.column(), context.scene.vrb
        if not _target_arm(context):
            col.operator("vrb.load")
            return
        # 身長と倍率の指定
        col.prop(pr, "height")
        col.label(text="倍率 (元 = 1.0)")
        for n in RATIOS:
            col.prop(pr, n)
        col.operator("vrb.action", text="元に戻す").mode = "reset"
        col.separator()
        # 寸法 (cm) を指定して合わせる欄
        col.label(text="cm 指定 (0 は変えない)")
        col.operator("vrb.action", text="現在の寸法を測る").mode = "measure"
        for n in RATIOS:
            col.prop(pr, "t_" + n)
        col.operator("vrb.action", text="この寸法に合わせる").mode = "fit"
        col.separator()
        # 肌の塗りつぶし
        col.operator("vrb.action", text="服の下の肌を塗る").mode = "fill"


_CLASSES = (VRB_Props, VRB_OT_load, VRB_OT_action, VRB_PT_panel)


# {
#   "責務": {"register": "UI のクラスとプロパティを登録する"},
#   "処理": ["クラスを登録して Scene.vrb を作る"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    # プロパティ群を先に登録してから、シーンに付ける
    for c in _CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.vrb = bpy.props.PointerProperty(type=VRB_Props)


# {
#   "責務": {"unregister": "UI の登録を解除する"},
#   "処理": ["プロパティを消してクラスを解除する"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    # 参照している側を先に消し、登録と逆順に解除する
    del bpy.types.Scene.vrb
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
    # 素体が無いシーンで直接実行したら、読み込む
    if not _target_arm(bpy.context):
        _sync(bpy.context, load())
