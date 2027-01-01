# ===== このファイルの地図 =====
# 着せ替え画面 (chara_ui.py) で「キャラを選んで着せる」ときの中身。
# 大きな流れ:
#   顔   : apply_face -> reset_face / color_face (painted_images) / 表情
#   髪   : build_hair -> preset_hair か common_hair / push_hair_outside
#          handle_hair -> rebuild_hair (倍率や色の変更)
#   飾り : make_head_items -> make_preset_accessories か make_common_accessories
#          -> sort_accessories (耳・尻尾・髪飾りに分ける) / set_adjust・set_shown
#   服   : wear_outfit -> build_own_outfit (register_outfit)
#   掃除 : remove_accessories / drop_unused
#   脚   : bare_legs (肌に描かれた靴下と靴を消す) / restore_legs

# 着せ替え画面でキャラ (chara_*.json) をまとめて切り替える処理。
# 顔の色と表情、頭、髪、耳・尻尾・髪飾り、衣装を順に入れ替える。下着には手を付けない。
"""chara_ui.py が使う。キャラの定義は chara_<名前>.json と chara_<名前>.py を読むだけで変更しない。

chara_<名前>.py から使うもの: style() (髪型)、decorate(d) か deco(d, head, face) (髪飾り)。
無いものは飛ばす。json に "head" があれば heads/ の頭に付け替える。
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備と定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import contextlib
import glob
import importlib
import json
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "chara-"                  # キャラの髪型と衣装のキーの頭 (コレクション名に "." は使えない)
GROUPS = {"ears": "耳", "tail": "尻尾", "deco": "髪飾り"}
FACTORS = ("length", "volume", "spread", "bang_length")
HEAD_BONE, HIPS_BONE = "J_Bip_C_Head", "J_Bip_C_Hips"
LEG_TOP = 0.76                      # これより下の肌を脚として塗り直す (rest_z, m)。下着の描き込みより下
SKIN_BAND = (0.74, 0.85)            # 脚の肌色を取る高さ (rest_z, m)

# ===== 共通の参照先と一覧 =====

# {
#   "責務": {"du": "着せ替え画面のモジュールを返す"},
#   "処理": ["読み込み済みの dressup_ui を探す (スクリプト実行なら __main__)"],
#   "引数": {},
#   "戻り値": {"module": "dressup_ui"}
# }
def du():
    # 着せ替え画面を直接実行した場合は __main__ が本体なので、それを返す
    main = sys.modules.get("__main__")
    if hasattr(main, "at_default_size"):
        return main
    return sys.modules.get("dressup_ui") or importlib.import_module("dressup_ui")


# ---------------------------------------------------------------- 定義の読み込み
# {
#   "責務": {"catalog": "キャラの一覧を作る"},
#   "処理": ["chara_*.json を名前順に集める", "label があれば表示名にする"],
#   "引数": {},
#   "戻り値": {"out": "名前と表示名の辞書"}
# }
def catalog():
    # キャラの定義ファイルを順に読み、表示名を集める
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "characters", "chara_*.json"))):
        name = os.path.basename(path)[len("chara_"):-len(".json")]
        try:
            out[name] = load_config(name).get("label", name)
        except (OSError, ValueError) as error:          # 書きかけの定義は一覧に出さない
            print("chara_%s.json を読めません: %s" % (name, error))
    return out

# ===== 顔・設定・定義ファイル =====

# {
#   "責務": {"face_object": "顔のメッシュを返す"},
#   "処理": ["Face を探す", "無ければ Face.001 のような連番の付いた名前を探す"],
#   "引数": {},
#   "戻り値": {"face": "顔のオブジェクト。無ければ None"}
# }
def face_object():
    return bpy.data.objects.get("Face") or next(
        (o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Face.")), None)


# {
#   "責務": {"load_config": "キャラの設定を読む"},
#   "処理": ["chara_<名前>.json を読む"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": {"cfg": "設定の辞書"}
# }
def load_config(name):
    with open(os.path.join(ROOT, "characters", "chara_%s.json" % name), encoding="utf-8") as fh:
        return json.load(fh)


# {
#   "責務": {"load_module": "キャラの Python ファイルを読み込む"},
#   "処理": ["素顔の指定が他へ影響しないよう vr_maid を先に読む", "ファイルがあれば import する"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": {"module": "モジュール。ファイルが無ければ None"}
# }
def load_module(name):
    # maker() を先に呼んでから characters フォルダのモジュールを読み込む
    du().maker()
    folder = os.path.join(ROOT, "characters")
    if not os.path.isfile(os.path.join(folder, "chara_%s.py" % name)):
        return None
    # import できるように、まだ無ければ探索先に足す
    if folder not in sys.path:
        sys.path.append(folder)
    return importlib.import_module("chara_" + name)


# {
#   "責務": {"is_preset": "髪と飾りがプリセット形式 (chara_preset_*) か調べる"},
#   "処理": ["髪の色が辞書ならプリセット形式"],
#   "引数": {"cfg": "設定"},
#   "戻り値": {"preset": "プリセット形式なら True"}
# }
def is_preset(cfg):
    return isinstance(cfg.get("hair"), dict)

# ===== 顔を元に戻す =====

# ---------------------------------------------------------------- 顔
# {
#   "責務": {"original_materials": "顔の元の材質を覚えて返す"},
#   "処理": ["初回は材質名を顔に記録して消えないようにする"],
#   "引数": {"face": "顔"},
#   "戻り値": {"materials": "元の材質の一覧"}
# }
def original_materials(face):
    # 初回だけ元の材質名を覚える。消されないように fake user も付ける
    if "chara_mats" not in face:
        for m in face.data.materials:
            m.use_fake_user = True
        face["chara_mats"] = [m.name for m in face.data.materials]
    return [bpy.data.materials[n] for n in face["chara_mats"]]


# {
#   "責務": {"reset_face": "顔の色と表情を元に戻す"},
#   "処理": ["左右違いの瞳の面を戻して足した材質を消す", "元の材質に戻す", "表情キーを元の値にする"],
#   "引数": {"face": "顔"},
#   "戻り値": []
# }
def reset_face(face):
    # 増やした材質を使っている面は、瞳の材質へ戻す
    originals = original_materials(face)
    iris = next(i for i, m in enumerate(originals) if "EyeIris" in m.name)
    for p in face.data.polygons:
        if p.material_index >= len(originals):
            p.material_index = iris
    # 増えた分の材質枠を削り、元の材質を同じ順に戻す
    while len(face.data.materials) > len(originals):
        face.data.materials.pop()
    for i, m in enumerate(originals):
        face.data.materials[i] = m
    # 表情も解除する
    du().kit_module("expressions", True).set_keys(face, None)

# ===== 顔の色と表情 =====

# {
#   "責務": {"painted_images": "虹彩と頬を塗った画像を作る"},
#   "処理": ["色の数で塗り方を選ぶ (5 色は明るさ順、3 色は上下の順)", "頬の赤みを足す"],
#   "引数": {"V": "vr_maid モジュール", "originals": "元の材質", "cfg": "設定"},
#   "戻り値": {"painted": "iris と skin の画像"}
# }
def painted_images(V, originals, cfg):
    d = du()
    # 元の絵の画素を取り出す
    base, common = d.kit_module("chara_preset_base", True), d.kit_module("chara_common", True)
    src = {key: V.get_px(next(V.tex_of(m) for m in originals if key in m.name))
           for key in ("EyeIris", "Face_00_SKIN")}
    # 虹彩が5色指定なら chara_common、それ以外はプリセット側の塗り方を使う
    paint = common.paint_iris if len(cfg["iris"]) == 5 else base.paint_iris
    # 頬もキャラの形式に合わせて塗る
    if is_preset(cfg):
        skin = base.paint_blush(src["Face_00_SKIN"], cfg["blush"])
    else:
        skin = d.kit_module("chara_black", True).paint_blush(src["Face_00_SKIN"])
    return {"iris": V.new_img("chara_iris", paint(V, src["EyeIris"], cfg["iris"])),
            "skin": V.new_img("chara_skin", skin)}


# {
#   "責務": {"color_face": "瞳・眉・まつ毛・頬をキャラの色にする"},
#   "処理": ["元の材質から作り直して置き換える", "左右で違う瞳は片側に足す"],
#   "引数": {"face": "元に戻した状態の顔", "cfg": "設定"},
#   "戻り値": []
# }
def color_face(face, cfg):
    # 瞳の指定が無いキャラは顔の色を変えない
    if "iris" not in cfg:
        return
    V, base = du().maker(), du().kit_module("chara_preset_base", True)
    # 塗った画像で全材質を作り直す
    originals = original_materials(face)
    painted = painted_images(V, originals, cfg)
    for i, m in enumerate(originals):
        face.data.materials[i] = base.face_material(V, m.name, V.tex_of(m), painted, cfg)
    # 左右で瞳の色が違うキャラは、片目を追加で塗る
    if "iris_other" in cfg:
        source = V.get_px(next(V.tex_of(m) for m in originals if "EyeIris" in m.name))
        base.other_eye(V, face, source, cfg["iris_other"])


# {
#   "責務": {"apply_face": "顔の色と表情を切り替える"},
#   "処理": ["元に戻してから色を塗る", "表情キーを設定する"],
#   "引数": {"face": "顔", "cfg": "設定"},
#   "戻り値": []
# }
def apply_face(face, cfg):
    # 一度元に戻してから重ねるので、前のキャラの色や表情は残らない
    reset_face(face)
    color_face(face, cfg)
    if "expression" in cfg:
        du().kit_module("expressions", True).set_keys(face, cfg["expression"])

# ===== 髪を作る =====

# ---------------------------------------------------------------- 髪
# {
#   "責務": {"builder_factors": "髪を作る間だけ長さなどの倍率と色の指定を効かせる"},
#   "処理": ["hair_style.Builder の初期化を差し替える", "終わったら戻す"],
#   "引数": {"h": "髪の設定 (du_hair と同じ形)"},
#   "戻り値": {"context": "with で使う枠"}
# }
@contextlib.contextmanager
def builder_factors(h):
    d = du()
    # 組み立て役の初期化を一時的に差し替える
    HS, MH = d.kit_module("hair_style", True), d.hair_module()
    init = HS.Builder.__init__

    # {
    #   "責務": {"patched": "倍率と色を加えて髪の組み立て役を初期化する"},
    #   "処理": ["藤色以外が選ばれていれば配色を差し替える", "倍率を渡して元の初期化を呼ぶ"],
    #   "引数": {"self": "組み立て役", "V": "vr_maid モジュール", "head": "頭の位置", "face": "顔", "body": "体", "style": "髪型の定義"},
    #   "戻り値": []
    # }
    def patched(self, V, head, face, body, style):
        if h["color"] != "lilac":
            style = dict(style, palette=MH.palette(h["color"]))
        init(self, V, head, face, body, style, h["length"], h["volume"], h["spread"], h["bang_length"])

    # yield の間だけ差し替え、終わったら必ず元に戻す
    HS.Builder.__init__ = patched
    try:
        yield
    finally:
        HS.Builder.__init__ = init
# ===== 形式ごとの髪の作り方 =====


# {
#   "責務": {"preset_hair": "プリセット形式の髪を作る"},
#   "処理": ["房を作る", "左右の色を分ける", "頭の骨に付けてコレクションに入れる"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定", "mod": "キャラのモジュール", "head": "頭の位置"},
#   "戻り値": {"objs": "髪のオブジェクトの一覧"}
# }
def preset_hair(arm, name, cfg, mod, head):
    d = du()
    V, H = d.maker(), d.kit_module("chara_preset_hair", True)
    face, body = face_object(), bpy.data.objects["Body"]
    objs = H.make_hair(V, head, face, body, mod.style(), cfg)
    # 左右で色が違う指定があれば塗り分ける
    if "hair_other" in cfg:
        H.split_color(V, objs, head, cfg["hair_other"])
    # 骨に付けて、キャラ用のコレクションに入れる
    H.attach_hair(V, arm, objs, PREFIX + name)
    return objs


# {
#   "責務": {"common_hair": "共通形式の髪を作る"},
#   "処理": ["房を作る", "輪郭線を付けてコレクションに入れる"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定", "mod": "キャラのモジュール", "head": "頭の位置"},
#   "戻り値": {"hair": "chara_hairkit.Hair"}
# }
def common_hair(arm, name, cfg, mod, head):
    d = du()
    V, K, MH = d.maker(), d.kit_module("chara_hairkit", True), d.hair_module()
    face, body = face_object(), bpy.data.objects["Body"]
    # 髪を作って輪郭線を付け、キャラ用のコレクションへ移す
    hair = K.build_hair(V, arm, face, body, head, mod.style(), cfg)
    K.outline(V, hair)
    for o in hair.objs:
        MH.move_to(o, MH.collection(PREFIX + name))
    return hair

# ===== 体の位置の扱い =====

# {
#   "責務": {"at_origin": "髪や飾りを作る間だけ体を原点に置く"},
#   "処理": ["体の位置を退避して 0 にする", "終わったら戻す"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"context": "with で使う枠"},
#   "補足": ["衣装によって体の位置が下がる。髪の生成はワールド座標と体の座標が同じ前提なのでそろえる"]
# }
@contextlib.contextmanager
def at_origin(arm):
    # 体を原点へ動かし、終わったら元の位置に戻す
    saved = arm.location.copy()
    arm.location = (0, 0, 0)
    bpy.context.view_layer.update()
    try:
        yield
    finally:
        arm.location = saved
        bpy.context.view_layer.update()

# ===== 髪の作り直し =====

# {
#   "責務": {"head_position": "頭の骨の位置を返す"},
#   "処理": ["基本姿勢の頭の骨の位置をワールド座標にする"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"head": "位置"}
# }
def head_position(arm):
    return arm.matrix_world @ arm.data.bones[HEAD_BONE].head_local


# {
#   "責務": {"build_hair": "キャラの髪を元の体型で作り直す"},
#   "処理": ["古い髪を消す", "形式に合わせて作る"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定", "mod": "キャラのモジュール", "h": "髪の設定"},
#   "戻り値": {"hair": "Hair かオブジェクトの一覧"}
# }
def build_hair(arm, name, cfg, mod, h):
    d = du()
    # 前の髪と材質の記録を消し、乱数を固定して毎回同じ形にする
    d._remove_hair(d.hair_module(), PREFIX + name)
    d.maker().MATS.clear()
    random.seed(5)
    # 形式に合う作り方を選び、倍率を効かせた状態で作る
    make = preset_hair if is_preset(cfg) else common_hair
    with builder_factors(h):
        return make(arm, name, cfg, mod, head_position(arm))

# ===== 髪を服の外へ出す =====

# {
#   "責務": {"push_hair_outside": "首より下の髪を今着ている服の外へ出す"},
#   "処理": ["表示中の衣装と体で当たりを作る", "形式に合わせて押し出す", "長い髪を垂らす"],
#   "引数": {"arm": "アーマチュア", "cfg": "設定", "hair": "build_hair の戻り値"},
#   "戻り値": []
# }
def push_hair_outside(arm, cfg, hair):
    d = du()
    V, head = d.maker(), head_position(arm)
    body = bpy.data.objects["Body"]
    # 表示中の衣装から、帽子と鞄を除いた部品を集める
    worn = [o for c in bpy.data.collections if c.name.startswith("outfit_") and not c.hide_render
            for o in c.objects if o.type == "MESH" and not o.hide_render and o.get("part") not in ("hat",
                    "bag")]
    # プリセット形式は服と体の表面を調べて、内側に入った髪を外へ出す
    if is_preset(cfg):
        black = d.kit_module("chara_black", True)
        tree = d.BVHTree.FromPolygons(*black.collect_surfaces(body, worn))
        d.kit_module("chara_preset_hair", True).keep_outside(hair, head, tree)
        objs = hair
    # 共通形式は clear_outfit に任せる
    else:
        d.kit_module("chara_hairkit", True).clear_outfit(hair, head, body, worn)
        objs = hair.objs
    # 動かした後で髪をなじませる
    d.hair_module().settle(V, arm, objs)

# ===== 表示の切り替え =====

# {
#   "責務": {"show_hair": "指定の髪型だけを表示する"},
#   "処理": ["他の髪型を隠す", "ツインテールの付け根のリボンを合わせる"],
#   "引数": {"key": "髪型のキー"},
#   "戻り値": []
# }
def show_hair(key):
    d = du()
    # 指定の髪型以外の hair_ を隠す
    d._show_only("hair_", key)
    # 尻尾髪の結び目のリボンは twintail のときだけ表示する
    for o in bpy.data.objects:
        if o.name.startswith("tie_bow"):
            o.hide_viewport = o.hide_render = key != "twintail"

# ===== キャラの髪型を隠す =====

# {
#   "責務": {"hide_chara_hair": "キャラの髪型を全部隠す"},
#   "処理": ["hair_chara- のコレクションを隠す"],
#   "引数": {},
#   "戻り値": []
# }
def hide_chara_hair():
    for c in bpy.data.collections:
        if c.name.startswith("hair_" + PREFIX):
            du()._set_hidden(c, True)

# ===== 髪型の変更を受け取る =====

# {
#   "責務": {"rebuild_hair": "倍率や色を変えたキャラの髪を作り直す"},
#   "処理": ["元の体型で作る", "服の外へ出す"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "h": "髪の設定"},
#   "戻り値": []
# }
def rebuild_hair(arm, name, h):
    cfg, mod = load_config(name), load_module(name)
    with du().at_default_size(arm), at_origin(arm):
        push_hair_outside(arm, cfg, build_hair(arm, name, cfg, mod, h))


# {
#   "責務": {"handle_hair": "髪型の変更のうちキャラの髪に関する分を引き受ける"},
#   "処理": ["キャラの髪でなければキャラの髪を隠して通常の処理に任せる (体が下がっていれば原点に置いて呼び直す)", "倍率か色が変わったら作り直す", "表示と記録を合わせる"],
#   "引数": {"arm": "アーマチュア", "changes": "変える項目と値"},
#   "戻り値": {"handled": "引き受けたら True"}
# }
def handle_hair(arm, changes):
    d = du()
    # 今の指定に変更を重ねる
    old = dict(arm["du_hair"])
    h = dict(old, **changes)
    # 素体の髪型が選ばれた場合: キャラの髪を隠す。体が原点なら呼び出し元に任せて False
    if not h["key"].startswith(PREFIX):
        hide_chara_hair()
        if arm.location.length < 1e-6:
            return False
        with at_origin(arm):                 # 素体の髪型も体が原点にある前提で作られる
            d.set_hair(arm, **changes)
        return True
    # 倍率を許される範囲に収める
    for n in FACTORS:
        h[n] = d.hair_module().clamp(n, h[n])
    # まだ作っていないか、倍率か色が変わったときだけ作り直す
    missing = not bpy.data.collections.get("hair_" + h["key"])
    if missing or any(h[n] != old[n] for n in FACTORS + ("color",)):
        rebuild_hair(arm, h["key"][len(PREFIX):], h)
    # 表示して指定を保存し、髪の色をかけ直す
    show_hair(h["key"])
    arm["du_hair"] = h
    d.set_color("hair", *d.get_color("hair"))
    return True

# ===== 耳・尻尾・髪飾りの入れ物と掃除 =====

# ---------------------------------------------------------------- 耳・尻尾・髪飾り
# {
#   "責務": {"group_collection": "耳・尻尾・髪飾りのコレクションを返す"},
#   "処理": ["無ければ着せ替えの親の下に作る"],
#   "引数": {"group": "ears / tail / deco"},
#   "戻り値": {"c": "コレクション"}
# }
def group_collection(group):
    d = du()
    # 着せ替えの親コレクションの下に仲間ごとのコレクションを作る
    root = d._collection(d.ROOT_COLL, bpy.context.scene.collection)
    return d._collection("du_chara_" + group, root)


# {
#   "責務": {"remove_accessories": "前のキャラの耳・尻尾・髪飾りを消す"},
#   "処理": ["オブジェクトと使われなくなったメッシュと材質を消す"],
#   "引数": {},
#   "戻り値": []
# }
def remove_accessories():
    for group in GROUPS:
        # オブジェクトを消し、使われなくなったメッシュと材質も消す
        c = bpy.data.collections.get("du_chara_" + group)
        for o in list(c.objects) if c else []:
            me = o.data
            mats = [m for m in me.materials if m]
            bpy.data.objects.remove(o)
            if me.users == 0:
                bpy.data.meshes.remove(me)
            for m in mats:
                if m.users == 0:
                    bpy.data.materials.remove(m)

# ===== 飾りを作る =====

# {
#   "責務": {"make_preset_accessories": "プリセット形式の耳・尻尾・髪飾りを作る"},
#   "処理": ["設定にある耳と尻尾を作る", "キャラの飾りを作る"],
#   "引数": {"arm": "アーマチュア", "cfg": "設定", "mod": "キャラのモジュール", "hair": "髪のオブジェクトの一覧"},
#   "戻り値": []
# }
def make_preset_accessories(arm, cfg, mod, hair):
    d = du()
    V, D = d.maker(), d.kit_module("chara_preset_deco", True)
    head, face = head_position(arm), face_object()
    # 耳と尻尾は設定で指定があるときだけ作り、キャラ固有の飾りは deco() に任せる
    tool = D.Deco(V, arm, hair + [face], head, cfg)
    if "ears" in cfg:
        D.ears(tool, cfg["ears"])
    if "tail" in cfg:
        D.tail(tool, cfg["tail"])
    if hasattr(mod, "deco"):
        mod.deco(tool, head, face)


# {
#   "責務": {"make_common_accessories": "共通形式の尻尾と髪飾りを作る"},
#   "処理": ["decorate があれば呼ぶ"],
#   "引数": {"arm": "アーマチュア", "cfg": "設定", "mod": "キャラのモジュール", "hair": "chara_hairkit.Hair"},
#   "戻り値": []
# }
def make_common_accessories(arm, cfg, mod, hair):
    d = du()
    K = d.kit_module("chara_hairkit", True)
    # decorate() を持たないキャラには何も付けない
    if hasattr(mod, "decorate"):
        mod.decorate(K.Deco(d.maker(), arm, head_position(arm), hair, cfg))

# ===== 作った飾りを仲間に分ける =====

# {
#   "責務": {"group_of": "作られた飾りがどの仲間かを判定する"},
#   "処理": ["房は髪、ear で始まる名前は耳、腰の骨に付くものは尻尾、他は髪飾り"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"group": "hair / ears / tail / deco"}
# }
def group_of(o):
    # lock_ の頂点グループがあれば髪
    groups = [g.name for g in o.vertex_groups]
    if any(n.startswith("lock_") for n in groups):
        return "hair"
    # 名前が ear で始まれば耳、腰の骨に付いていれば尻尾、残りは髪飾り
    if o.name.startswith("ear"):
        return "ears"
    return "tail" if HIPS_BONE in groups else "deco"


# {
#   "責務": {"sort_accessories": "新しく作られた飾りを仲間ごとのコレクションに分ける"},
#   "処理": ["三つ編みなどの房は髪へ移す", "他は耳・尻尾・髪飾りへ移して体の子にする", "仲間ごとに材質を分けてまとまりの番号を付ける"],
#   "引数": {"arm": "アーマチュア", "objs": "新しいオブジェクト", "name": "キャラの名前"},
#   "戻り値": []
# }
def sort_accessories(arm, objs, name):
    MH = du().hair_module()
    # 名前順に処理して、髪はキャラの髪へ、他は仲間のコレクションへ移す
    found = {g: [] for g in GROUPS}
    for o in sorted((o for o in objs if o.type == "MESH"), key=lambda o: o.name):
        group = group_of(o)
        if group == "hair":
            MH.move_to(o, MH.collection(PREFIX + name))
        else:
            MH.move_to(o, group_collection(group))
            o.parent = arm                  # 体の位置が変わっても付いてくる
            found[group].append(o)
    # 仲間ごとに色と大きさを変えられる準備をして、作った時の形を覚える
    for group, items in found.items():
        own_materials(group, items)
        number_clusters(group, items)
        for o in items:
            du().vb()._put(o.data, "chara_base", vertex_array(o))

# ===== 材質と頂点 =====

# {
#   "責務": {"own_materials": "仲間ごとに材質を写して、色を別々に変えられるようにする"},
#   "処理": ["使う材質を 1 度だけ複製して差し替える", "本体の材質に輪郭線の材質を覚えさせる"],
#   "引数": {"group": "仲間", "objs": "その仲間のオブジェクト"},
#   "戻り値": []
# }
def own_materials(group, objs):
    copies = {}
    # 同じ材質は仲間内で1つの複製を共有する
    for o in objs:
        mats = o.data.materials
        for i, m in enumerate(mats):
            if m.name not in copies:
                copies[m.name] = m.copy()
                copies[m.name]["chara_group"] = group
            mats[i] = copies[m.name]
        # 輪郭線の材質は後ろ半分にあるので、本体の材質から引けるように対応を覚える
        outline = o.modifiers.get("outline")
        offset = outline.material_offset if outline else 0
        for i in range(offset):
            mats[i]["chara_line"] = mats[i + offset]

# ===== まとまりに分ける =====

# {
#   "責務": {"vertex_array": "頂点座標を配列で取り出す"},
#   "処理": ["vr_body の _coords で取り出す"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"co": "(N,3) の配列"}
# }
def vertex_array(o):
    return du().vb()._coords(o.data.vertices, len(o.data.vertices)).astype(float)


# {
#   "責務": {"boxes_touch": "2 つの外接箱が近いか調べる"},
#   "処理": ["すき間を許して重なりを調べる"],
#   "引数": {"a": "(最小, 最大)", "b": "(最小, 最大)", "gap": "許すすき間 m"},
#   "戻り値": {"touch": "近ければ True"}
# }
def boxes_touch(a, b, gap=0.004):
    return bool((a[0] - gap <= b[1]).all() and (b[0] - gap <= a[1]).all())


# {
#   "責務": {"cluster_by_distance": "近いオブジェクトを 1 つのまとまりにする"},
#   "処理": ["外接箱が近い組を同じ番号にまとめる"],
#   "引数": {"objs": "オブジェクトの一覧"},
#   "戻り値": {"ids": "オブジェクトごとのまとまり番号"}
# }
def cluster_by_distance(objs):
    # 各オブジェクトの外接箱を作り、最初は全部別の番号にする
    boxes = [(co.min(0), co.max(0)) for co in map(vertex_array, objs)]
    ids = list(range(len(objs)))
    # 箱が近い同士は同じ番号にまとめる
    for i in range(len(objs)):
        for j in range(i):
            if ids[i] != ids[j] and boxes_touch(boxes[i], boxes[j]):
                old = ids[i]
                ids = [ids[j] if k == old else k for k in ids]
    # 番号を 0 から詰め直す
    order = list(dict.fromkeys(ids))
    return [order.index(k) for k in ids]

# ===== まとまりの番号と中心 =====

# {
#   "責務": {"number_clusters": "大きさを変えるときの単位の番号を付ける"},
#   "処理": ["耳は左右、尻尾は全体、髪飾りは近いもの同士でまとめる"],
#   "引数": {"group": "仲間", "objs": "その仲間のオブジェクト"},
#   "戻り値": []
# }
def number_clusters(group, objs):
    # 耳は左右で分ける。尻尾は全部で1つ。髪飾りは近い物ごと
    if group == "ears":
        ids = [0 if vertex_array(o)[:, 0].mean() >= 0 else 1 for o in objs]
    elif group == "tail":
        ids = [0] * len(objs)
    else:
        ids = cluster_by_distance(objs)
    for o, i in zip(objs, ids):
        o["chara_cluster"] = i


# {
#   "責務": {"cluster_pivot": "まとまりの大きさを変える中心を返す"},
#   "処理": ["耳は下端、尻尾は付け根 (いちばん前)、髪飾りは中心を使う"],
#   "引数": {"group": "仲間", "co": "まとまり全体の元の座標"},
#   "戻り値": {"pivot": "中心"}
# }
def cluster_pivot(group, co):
    # 耳は根元 (下端) を、尻尾は付け根 (y が大きい側) を中心にする
    if group == "ears":
        return co[co[:, 2] <= co[:, 2].min() + 0.012].mean(0)
    if group == "tail":
        return co[co[:, 1] >= co[:, 1].max() - 0.01].mean(0)
    return co.mean(0)


# ===== 衣装に含まれる耳 =====
# {
#   "責務": {"outfit_members": "衣装の一部として作られた同じ仲間 (耳) を返す"},
#   "処理": ["印の付いた衣装の部品を集める"],
#   "引数": {"group": "仲間"},
#   "戻り値": {"objects": "部品の一覧"}
# }
def outfit_members(group):
    return [o for c in bpy.data.collections if c.name.startswith("outfit_") for o in c.objects
            if o.get("chara_group") == group]


# {
#   "責務": {"tag_outfit_ears": "衣装が作った耳を耳の欄で直せるようにする"},
#   "処理": ["ear で始まる部品 (耳飾りは除く) に印と左右の番号を付ける", "材質を分けて元の形を覚える"],
#   "引数": {"name": "着ている衣装のキー"},
#   "戻り値": []
# }
def tag_outfit_ears(name):
    d = du()
    # 衣装の中で名前が ear で始まる物 (earring は除く) を探す
    coll = d.outfit_root(name)
    found = [o for o in (coll.objects if coll else []) if o.type == "MESH" and len(o.data.vertices) and "chara_group" not in o
             and d._part_name(o).startswith("ear") and not d._part_name(o).startswith("earring")]
    # 耳の欄で扱えるように印を付け、色と大きさを変える準備をする
    for o in found:
        o["chara_group"] = "ears"
    own_materials("ears", found)
    number_clusters("ears", found)
    for o in found:
        d.vb()._put(o.data, "chara_base", vertex_array(o))

# ===== 大きさと位置の調整 =====

# {
#   "責務": {"clusters": "仲間のオブジェクトをまとまりごとに分けて返す"},
#   "処理": ["専用のコレクションと、表示中の衣装に付く同じ仲間を番号でまとめる"],
#   "引数": {"group": "仲間"},
#   "戻り値": {"out": "番号とオブジェクトの一覧の辞書"}
# }
def clusters(group):
    # 飾りのコレクションと、表示中の衣装の耳をまとめて番号順に返す
    c = bpy.data.collections.get("du_chara_" + group)
    worn = [o for o in outfit_members(group) if not o.users_collection[0].hide_render]
    out = {}
    for o in list(c.objects if c else []) + worn:
        out.setdefault(o["chara_cluster"], []).append(o)
    return dict(sorted(out.items()))


# {
#   "責務": {"get_adjust": "仲間の大きさと位置の指定を返す"},
#   "処理": ["アーマチュアの記録を読む。無ければ等倍でずれ 0"],
#   "引数": {"arm": "アーマチュア", "group": "仲間"},
#   "戻り値": {"values": "[大きさ, 左右, 前後, 上下]"}
# }
def get_adjust(arm, group):
    return list(arm.get("du_chara_adj_" + group, (1.0, 0.0, 0.0, 0.0)))


# {
#   "責務": {"reshape_cluster": "まとまり 1 つを作った形から拡大して移動する"},
#   "処理": ["中心まわりに拡大して位置をずらす", "耳の左右は外向きにする", "体型変更の元の形として覚える"],
#   "引数": {"group": "仲間", "objs": "まとまりのオブジェクト", "values": "[大きさ, 左右, 前後, 上下] (位置は cm)"},
#   "戻り値": []
# }
def reshape_cluster(group, objs, values):
    d = du()
    mod = d.vb()
    # 作った時の形を元にするので、何度調整しても誤差が重ならない
    base = [mod._get(o.data, "chara_base").astype(float) for o in objs]
    pivot = cluster_pivot(group, d.np.vstack(base))
    # 移動量は cm 指定なので m に直す。左耳は左右の向きを反転する
    shift = d.np.array(values[1:]) / 100
    if group == "ears" and pivot[0] < 0:
        shift[0] = -shift[0]
    # 中心から拡大してから移動する
    for o, co in zip(objs, base):
        new = pivot + (co - pivot) * values[0] + shift
        o.data.vertices.foreach_set("co", d.np.asarray(new, d.np.float32).ravel())
        o.data.update()
        d._remember_obj(mod, o)

# ===== 形を戻す・調整・表示 =====

# {
#   "責務": {"restore_shape": "部品を作った時の形に戻す"},
#   "処理": ["覚えた座標を書き戻し、体型変更の元の形にする"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": []
# }
def restore_shape(o):
    d = du()
    co = d.vb()._get(o.data, "chara_base")
    o.data.vertices.foreach_set("co", d.np.asarray(co, d.np.float32).ravel())
    o.data.update()
    d._remember_obj(d.vb(), o)


# {
#   "責務": {"set_adjust": "仲間の大きさと位置を変える"},
#   "処理": ["指定を記録する", "元の体型にしてまとまりごとに形を作り直す"],
#   "引数": {"arm": "アーマチュア", "group": "仲間", "values": "[大きさ, 左右, 前後, 上下]"},
#   "戻り値": []
# }
def set_adjust(arm, group, values):
    # 指定を保存して、元の体型に戻した状態で反映する
    arm["du_chara_adj_" + group] = [float(v) for v in values]
    with du().at_default_size(arm):
        for objs in clusters(group).values():
            reshape_cluster(group, objs, values)


# {
#   "責務": {"set_shown": "仲間の付け外しをする"},
#   "処理": ["専用のコレクションを切り替える", "衣装の部品は付け外しの印で切り替える"],
#   "引数": {"arm": "アーマチュア", "group": "仲間", "on": "付けるなら True"},
#   "戻り値": []
# }
def set_shown(arm, group, on):
    # コレクションの表示と、衣装側の耳の表示の両方を切り替える
    du()._set_hidden(group_collection(group), not on)
    for o in outfit_members(group):
        o["du_off"] = not on
    du().apply_visibility(arm)


# {
#   "責務": {"is_shown": "仲間が付いているか返す"},
#   "処理": ["まとまりのどれかが表示中か調べる"],
#   "引数": {"group": "仲間"},
#   "戻り値": {"on": "表示中なら True"}
# }
def is_shown(group):
    c = bpy.data.collections.get("du_chara_" + group)
    return any(not o.hide_render and not (o.users_collection[0] == c and c.hide_render)
               for objs in clusters(group).values() for o in objs)

# ===== 調整の初期化 =====

# {
#   "責務": {"reset_adjust": "大きさと位置の指定と表示を初期状態にする"},
#   "処理": ["衣装の耳を作った形に戻して付ける", "記録を消す", "仲間のコレクションを表示する"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def reset_adjust(arm):
    # 衣装の耳は形も作った時に戻す
    for group in GROUPS:
        if "du_chara_adj_" + group in arm and outfit_members(group):
            with du().at_default_size(arm):
                for o in outfit_members(group):
                    restore_shape(o)
        # 表示と保存していた指定を初期状態にする
        for o in outfit_members(group):
            o["du_off"] = False
        arm.pop("du_chara_adj_" + group, None)
        du()._set_hidden(group_collection(group), False)

# ===== キャラ専用の衣装 =====

# ---------------------------------------------------------------- 衣装
# {
#   "責務": {"needs_own_outfit": "キャラ専用に衣装を作る必要があるか調べる"},
#   "処理": ["部品の追加・削除・帯の付け替えの指定を探す"],
#   "引数": {"cfg": "設定"},
#   "戻り値": {"own": "必要なら True"}
# }
def needs_own_outfit(cfg):
    # 部品の追加・削除や脚の帯の指定があるときは、共通の衣装をそのまま使えない
    return any(cfg.get(k) for k in ("outfit_items", "remove", "drop_outfit_parts", "legband"))


# {
#   "責務": {"register_outfit": "部品を足した衣装をキャラ専用のキーで登録する"},
#   "処理": ["元の衣装と部品の指定から組み立てる関数を作る", "outfits の表に足す (作成中の衣装は使わない)"],
#   "引数": {"name": "キャラの名前", "cfg": "設定"},
#   "戻り値": {"key": "衣装キー"}
# }
def register_outfit(name, cfg):
    d = du()
    # 元の衣装に追加部品を足した設計を、キャラ専用のキーとして登録する
    outfits, editor = d.kit_module("outfits", True), d.kit_module("outfit_editor", True)
    key = PREFIX + name
    items = [dict(item, id="c%d" % i) for i, item in enumerate(cfg.get("outfit_items", []))]
    design = {"base": cfg["outfit"], "items": items}
    outfits.OUTFITS[key] = name + " の衣装"
    outfits._BUILDERS[key] = lambda f: editor.build_design(f, design)
    return key


# {
#   "責務": {"build_own_outfit": "キャラ専用の衣装を作って指定の調整をする"},
#   "処理": ["作成済みなら何もしない", "作って帯を付け直し、重なる部品を消す"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定"},
#   "戻り値": {"key": "衣装キー"}
# }
def build_own_outfit(arm, name, cfg):
    d = du()
    # 登録して、まだ作っていなければ作る
    outfits, run = d.kit_module("outfits", True), d.kit_module("chara_preset_run", True)
    key = register_outfit(name, cfg)
    if d.outfit_root(key):
        return key
    # 作った後で、脚の帯の移動と不要な部品の削除を元の体型で行う
    d.ensure_outfit(arm, key)
    words = list(cfg.get("remove", [])) + list(cfg.get("drop_outfit_parts", []))
    with d.at_default_size(arm):
        run.move_legbands(outfits, key, d.outfit_ctx(arm), cfg.get("legband"))
        run.drop_parts(bpy.data.collections["outfit_" + key], words)
    return key

# ===== 衣装を着せる =====

# {
#   "責務": {"wear_outfit": "キャラの衣装を全部の枠に着せる"},
#   "処理": ["衣装の型が無ければ知らせて今の服のままにする", "必要なら専用の衣装を作る", "着せる"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定"},
#   "戻り値": {"note": "知らせる文。問題が無ければ空"}
# }
def wear_outfit(arm, name, cfg):
    d = du()
    # 衣装が一覧に無ければ読み直し、それでも無ければ服は変えずに理由を返す
    key = cfg.get("outfit")
    if key not in d.catalog("outfit_"):
        d.kit_module("outfits", True).refresh()
    if key not in d.catalog("outfit_"):
        return "衣装 %s が無いので服はそのままです" % key
    # 今回新しく作るかどうかを先に覚えておく
    fresh = not d.outfit_root(PREFIX + name if needs_own_outfit(cfg) else key)
    if needs_own_outfit(cfg):
        key = build_own_outfit(arm, name, cfg)
    d.set_outfit(arm, key)
    if fresh:
        coll = d.outfit_root(key)                      # 作った直後の指定を覚え、手直しの有無を後で見分ける
        coll["chara_cache"] = edit_state(coll)
    return ""

# ===== 使わないものを消す =====

# ---------------------------------------------------------------- 使わなくなった物の片付け
# 作った衣装と髪を残すと体型の合わせ直しが遅くなっていくので、次のキャラに使わない分は消す。
# {
#   "責務": {"remove_collection": "コレクションを中身ごと消す"},
#   "処理": ["オブジェクトと使われなくなったメッシュを消す", "コレクションを消す"],
#   "引数": {"c": "コレクション"},
#   "戻り値": []
# }
def remove_collection(c):
    du().hair_module().remove_objects(c)
    bpy.data.collections.remove(c)


# {
#   "責務": {"edit_state": "衣装の色柄・飾り・長さの指定を 1 つの文字列にする"},
#   "処理": ["記録している指定を並べる"],
#   "引数": {"c": "衣装のコレクション"},
#   "戻り値": {"state": "指定の文字列"}
# }
def edit_state(c):
    # 衣装の手直しに関わる指定だけを集めて比べられる形にする
    return json.dumps([str(c.get(k, "")) for k in ("parts", "decor", "adjust", "skirt", "du_lining")])


# {
#   "責務": {"release_bra": "消す衣装が下の下着に足した表示の指定を外して元に戻す"},
#   "処理": ["衣装の名前が付いた Mask とドライバーを消す"],
#   "引数": {"key": "衣装キー"},
#   "戻り値": []
# }
def release_bra(key):
    # 下着の strapless_ モディファイアを、ドライバごと外す
    under = bpy.data.collections.get("underwear")
    for o in under.objects if under else []:
        mod = o.modifiers.get("strapless_" + key)
        if mod:
            mod.driver_remove("show_viewport")
            mod.driver_remove("show_render")
            o.modifiers.remove(mod)


# {
#   "責務": {"drop_unused": "今のキャラで使わない衣装と髪を消す"},
#   "処理": ["前の切り替えで作り、着ておらず手も加えていない衣装を消す", "選んでいないキャラの髪を消す"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def drop_unused(arm):
    # 今どこかの枠で着ている衣装を調べる
    d = du()
    worn = {d.pick(arm, s) for s in d.SLOTS}
    # 着ていない衣装のうち、作った時のままの物だけ消す
    for key in d._built("outfit_"):
        c = bpy.data.collections["outfit_" + key]
        if key not in worn and c.get("chara_cache") == edit_state(c):     # 手直しした衣装は残す
            release_bra(key)
            remove_collection(c)
    # 今の髪型以外のキャラの髪も消す
    for key in d._built("hair_"):
        if key.startswith(PREFIX) and key != arm["du_hair"]["key"]:
            remove_collection(bpy.data.collections["hair_" + key])
    d.vb()._cache.clear()


# ===== 脚の描き込みを消すための下準備 =====
# ---------------------------------------------------------------- 脚の肌
# 素体の肌画像には元の衣装の靴下と靴が描き込まれていることがある。キャラの衣装は靴下を部品で持つので、
# 切り替えている間は脚の描き込みを肌色にする。脚より上の画素には触れない。
# {
#   "責務": {"uv_mask": "三角形の UV が覆う画素の印を作る"},
#   "処理": ["三角形ごとに外接する範囲の画素を重心座標で判定する"],
#   "引数": {"tris": "画素座標の三角形 (n, 3, 2)", "size": "画像の幅と高さ"},
#   "戻り値": {"mask": "覆う画素が True の配列"}
# }
def uv_mask(tris, size):
    # 三角形ごとに外接する範囲の画素を調べる
    w, h = size
    mask = np.zeros((h, w), bool)
    for a, b, c in tris:
        # 画像の外にはみ出さないようにする
        lo = np.clip(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0, (w - 1, h - 1))
        hi = np.clip(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int), 0, (w - 1, h - 1))
        # 面積がほぼ 0 の三角形は飛ばす
        (bx, by), (cx, cy) = b - a, c - a
        area = bx * cy - by * cx
        if abs(area) < 1e-9:
            continue
        # 画素の中心が三角形の中にあるかを重心座標で判定する (少し外側まで含める)
        y, x = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
        px, py = x + 0.5 - a[0], y + 0.5 - a[1]
        u, v = (px * cy - py * cx) / area, (bx * py - by * px) / area
        mask[y, x] |= (u >= -0.02) & (v >= -0.02) & (u + v <= 1.02)
    return mask


# {
#   "責務": {"grow": "印を周りへ広げる"},
#   "処理": ["上下左右へ 1 画素ずつ、許された画素にだけ広げる"],
#   "引数": {"mask": "印", "allowed": "広げてよい画素", "steps": "広げる画素数"},
#   "戻り値": {"mask": "広げた印"}
# }
def grow(mask, allowed, steps=4):
    # 上下左右に1画素ずつ、許された範囲だけ広げる
    for _ in range(steps):
        near = np.zeros_like(mask)
        near[1:] |= mask[:-1]
        near[:-1] |= mask[1:]
        near[:, 1:] |= mask[:, :-1]
        near[:, :-1] |= mask[:, 1:]
        mask = mask | (near & allowed)
    return mask

# ===== 脚の面を選ぶ =====

# {
#   "責務": {"leg_triangles": "体の肌の三角形を脚とそれ以外に分け、脚の肌色を取る頂点の UV を返す"},
#   "処理": ["元の高さ (rest_z) で分ける", "腕は左右の位置で除く"],
#   "引数": {"body": "体", "index": "肌の材質番号"},
#   "戻り値": {"legs": "脚の UV の三角形", "others": "他の UV の三角形", "sample": "肌色を取る UV"}
# }
def leg_triangles(body, index):
    # 三角形に分け、元の高さ (rest_z) と UV を取る
    me = body.data
    me.calc_loop_triangles()
    rest = me.attributes["rest_z"].data
    uv = me.uv_layers.active.data
    legs, others, sample = [], [], []
    # 肌の材質の面を、脚とそれ以外に分ける
    for t in me.loop_triangles:
        if t.material_index != index:
            continue
        zs = [rest[v].value for v in t.vertices]
        corners = [tuple(uv[i].uv) for i in t.loops]
        # 中心から 0.2m より外は腕や手なので脚に含めない
        side = max(abs(me.vertices[v].co.x) for v in t.vertices) < 0.2
        (legs if side and max(zs) < LEG_TOP else others).append(corners)
        # 肌色の見本は SKIN_BAND の高さから取る
        if side and SKIN_BAND[0] < min(zs) and max(zs) < SKIN_BAND[1]:
            sample.extend(corners)
    return np.array(legs), np.array(others), np.array(sample)

# ===== 肌色で塗り直す =====

# {
#   "責務": {"bare_image": "脚の描き込みを肌色にした画像を作る"},
#   "処理": ["脚の画素の色が肌色と違うかを調べる", "違えば脚の画素と縁の余白を肌色で塗る"],
#   "引数": {"src": "今の肌画像", "legs": "脚の UV の三角形", "others": "他の UV の三角形", "sample": "肌色を取る UV"},
#   "戻り値": {"img": "塗った画像。描き込みが無ければ None"}
# }
def bare_image(src, legs, others, sample):
    # 画像の画素を取り出す
    w, h = src.size
    px = np.empty(w * h * 4, np.float32)
    src.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    # 見本の位置の中央値を肌色にする
    size = np.array((w, h))
    at = (sample % 1.0 * size).astype(int)
    skin = np.median(px[at[:, 1], at[:, 0], :3], 0)
    # 脚の範囲に肌色と大きく違う画素が少なければ、塗り直さない
    mask = uv_mask(legs * size, (w, h))
    if (np.abs(px[mask][:, :3] - skin).max(1) > 0.08).mean() < 0.3:      # 陰影だけの肌はそのまま使う
        return None
    # 境目に線が残らないように、他の部位に重ならない範囲で広げて塗る
    mask = grow(mask, ~uv_mask(others * size, (w, h)))
    px[mask, :3] = skin
    # 元の画像は残し、"_bare" の付いた新しい画像を作る
    img = bpy.data.images.new(src.name + "_bare", w, h, alpha=True)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img

# ===== 肌の画像を差し替える・戻す =====

# {
#   "責務": {"bare_legs": "肌の画像に描かれた脚の靴下と靴を消す"},
#   "処理": ["肌の材質ごとに塗った画像へ差し替える", "元の画像名を材質に記録する"],
#   "引数": {},
#   "戻り値": [],
#   "補足": ["rest_z を持たない体は対象にしない"]
# }
def bare_legs():
    body = bpy.data.objects.get("Body")
    # rest_z が無い体は処理できない
    if not body or "rest_z" not in body.data.attributes:
        return
    base = {m.name: i for i, m in enumerate(body.data.materials) if m and "SKIN" in m.name}
    done = {}
    # 肌の材質の画像ノードを順に見る
    for name, index in base.items():
        mat = bpy.data.materials[name]
        line = name.endswith("_line")
        index = base.get(name[:-len("_line")], index) if line else index       # 輪郭線の材質には面が無い
        for node in mat.node_tree.nodes:
            src = node.image if node.type == "TEX_IMAGE" else None
            if not src or src.name.endswith("_bare"):
                continue
            # 同じ画像は1回だけ作る
            if src.name not in done:
                legs, others, sample = leg_triangles(body, index)
                done[src.name] = bare_image(src, legs, others, sample) if len(legs) and len(sample) else None
            # 元の画像を消さずに名前を覚えて、差し替える
            if done[src.name]:
                src.use_fake_user = True
                mat["chara_painted"] = src.name
                node.image = done[src.name]


# {
#   "責務": {"restore_legs": "脚の描き込みがある元の肌画像へ戻す"},
#   "処理": ["記録した画像へ差し替える"],
#   "引数": {},
#   "戻り値": []
# }
def restore_legs():
    for mat in bpy.data.materials:
        # 覚えた元の画像があれば戻す
        src = bpy.data.images.get(mat.get("chara_painted", ""))
        if not src:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image and node.image.name.endswith("_bare"):
                node.image = src

# ===== 素体の小物と頭 =====

# ---------------------------------------------------------------- まとめて切り替え
# {
#   "責務": {"hide_base_accessories": "素体に付いている小物の表示を切り替える"},
#   "処理": ["猫耳・尻尾・ピンなどのコレクションをまとめて隠すか戻す"],
#   "引数": {"hidden": "隠すなら True"},
#   "戻り値": []
# }
def hide_base_accessories(hidden):
    d = du()
    # 素体の小物のコレクションをまとめて隠すか出す
    for key, _, _ in d.COMMON_PARTS:
        c = bpy.data.collections.get("du_" + key)
        if c:
            d._set_hidden(c, hidden)


# {
#   "責務": {"apply_head": "キャラの頭にする"},
#   "処理": ["設定の head が無ければ元の頭に戻す"],
#   "引数": {"arm": "アーマチュア", "cfg": "設定"},
#   "戻り値": []
# }
def apply_head(arm, cfg):
    d = du()
    # 指定の頭と違うときだけ付け替える
    head = cfg.get("head", d.ORIGINAL_HEAD)
    if d.current_head(arm) != head:
        d.set_head(arm, head)

# ===== 髪と飾りをまとめて作る =====

# {
#   "責務": {"make_head_items": "元の体型で髪と耳・尻尾・髪飾りを作る"},
#   "処理": ["髪を作って選択を記録する", "形式に合わせて飾りを作る", "仲間ごとに分ける"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定", "mod": "キャラのモジュール"},
#   "戻り値": {"hair": "build_hair の戻り値"}
# }
def make_head_items(arm, name, cfg, mod):
    # 倍率 1、藤色の指定で髪を作って表示する
    h = {"key": PREFIX + name, "color": "lilac", **{n: 1.0 for n in FACTORS}}
    hair = build_hair(arm, name, cfg, mod, h)
    arm["du_hair"] = h
    show_hair(h["key"])
    # この後で新しく増えたオブジェクトを飾りとして扱う
    before = set(bpy.data.objects)
    random.seed(5)
    make = make_preset_accessories if is_preset(cfg) else make_common_accessories
    # 作り終えた飾りを仲間ごとに分ける
    make(arm, cfg, mod, hair)
    sort_accessories(arm, set(bpy.data.objects) - before, name)
    return hair


# ===== キャラを着せる・外す =====
# {
#   "責務": {"fit_hair": "衣装を着せた後、元の体型で髪を服の外へ出して覚える"},
#   "処理": ["押し出す", "動かした形を体型変更の元の形にする"],
#   "引数": {"arm": "アーマチュア", "cfg": "設定", "hair": "build_hair の戻り値"},
#   "戻り値": []
# }
def fit_hair(arm, cfg, hair):
    d = du()
    push_hair_outside(arm, cfg, hair)
    for o in hair if is_preset(cfg) else hair.objs:
        d._remember_obj(d.vb(), o)


# {
#   "責務": {"dress_up": "髪・耳・尻尾・髪飾り・衣装を作って着せる"},
#   "処理": ["耳と飾りを先に作る (衣装が耳を二重に作らないように)", "衣装を着せる", "髪を服の外へ出す"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前", "cfg": "設定", "mod": "キャラのモジュール"},
#   "戻り値": {"note": "知らせる文"},
#   "補足": ["at_default_size は入れ子にできないので段ごとに分ける"]
# }
def dress_up(arm, name, cfg, mod):
    d = du()
    # 髪型の定義があるキャラだけ髪と飾りを作る
    styled = hasattr(mod, "style") and "hair" in cfg
    if styled:
        with d.at_default_size(arm), at_origin(arm):
            hair = make_head_items(arm, name, cfg, mod)
    # 衣装を着せてから、耳の印付けと髪の外出しをする
    note = wear_outfit(arm, name, cfg)
    with d.at_default_size(arm), at_origin(arm):
        tag_outfit_ears(d.pick(arm, "top"))
        if styled:
            fit_hair(arm, cfg, hair)
    return note


# {
#   "責務": {"restore_hair": "髪型を持たないキャラでは素体の髪型に戻す"},
#   "処理": ["キャラの髪が選ばれていれば既定の髪型にする"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def restore_hair(arm):
    hide_chara_hair()
    if arm["du_hair"]["key"].startswith(PREFIX):
        du().set_hair(arm, key="twintail")


# {
#   "責務": {"apply": "一覧で選んだキャラに切り替える"},
#   "処理": ["前のキャラの飾りを外す", "頭と顔を合わせる", "髪と飾りと衣装を着せる", "脚の肌の描き込みを消す", "色の微調整を戻して記録する"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前"},
#   "戻り値": []
# }
def apply(arm, name):
    d = du()
    cfg, mod = load_config(name), load_module(name)
    # 前のキャラの飾りと調整を片付ける
    remove_accessories()
    reset_adjust(arm)
    hide_base_accessories(True)
    # 頭と顔を切り替え、髪型を持たないキャラは素体の髪型に戻す
    apply_head(arm, cfg)
    apply_face(face_object(), cfg)
    if not (hasattr(mod, "style") and "hair" in cfg):
        restore_hair(arm)
    # 作り直しの間は髪と服の色替えを一旦外す
    for target in ("hair", "outfit"):
        d.set_color(target)
    # 着せて、使わなくなった衣装と髪を消す
    note = dress_up(arm, name, cfg, mod)
    drop_unused(arm)
    if not note:                        # 衣装が替わらなかったときは脚もそのままにする
        bare_legs()
    # 表示を反映してから色をかけ直す
    d.apply_visibility(arm)
    for target in ("hair", "outfit"):
        d.set_color(target)
    arm["du_chara"], arm["du_chara_note"] = name, note


# {
#   "責務": {"clear": "キャラを外して素体の見た目に戻す"},
#   "処理": ["飾りと顔と頭を戻す", "素体の小物・髪型・衣装・脚の肌に戻す"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def clear(arm):
    d = du()
    # 飾り・頭・顔・小物・髪・服・脚の順に素体の状態へ戻す
    remove_accessories()
    reset_adjust(arm)
    apply_head(arm, {})
    reset_face(face_object())
    hide_base_accessories(False)
    restore_hair(arm)
    d.set_outfit(arm, d.DEFAULT_OUTFIT)
    restore_legs()
    drop_unused(arm)
    arm["du_chara"], arm["du_chara_note"] = "", ""
