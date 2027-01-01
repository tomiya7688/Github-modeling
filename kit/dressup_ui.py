# 着せ替え・サイズ調整の GUI (Blender アドオン / スクリプト)。
# 素体の準備、衣装・髪・インナー・追加部品の切り替え、体型と色柄の調整を行う。
# 3Dビューのサイドバー「着せ替え」タブに画面を出す。
"""着せ替え・サイズ調整の GUI (3Dビューのサイドバー N →「着せ替え」タブ)。

使い方は docs/dressup_ui.md。maid.blend を開き、Scripting タブでこのファイルを開いて実行するか、
アドオンとしてインストールする。vr_body.py / vr_maid.py / maid_hair.py / outfits.py などは
このファイルか blend の近くの blender-kit フォルダから読み込む。

衣装    = コレクション "outfit_<キー>"  (outfits.py。templates/*.py も自動で並ぶ)。
          上・下・靴下・靴はそれぞれ別の衣装から選んで、チェックで着る。
髪型    = コレクション "hair_<キー>"    (maid_hair.py)
インナー = コレクション "underwear" の「上」「下」の 2 枠。中身は差し替えられるが空にはできない。
部品    = コレクション "parts_<名前>"。自分のメッシュや小物を足して付け外し・色柄を変える (どの素体でも)。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   読み込み: 設定の適用 (_apply_config) → register でパネルと操作を登録
#   準備: 「着せ替えを準備する」→ setup → 体・髪・服の順に初期化
#   操作: 画面の欄やボタン → set_outfit / set_inner / set_size / set_hair など → apply_visibility で表示に反映
# [1] モジュールと設定ファイルの読み込み
#   _search_dirs: キットのモジュールを探すフォルダの候補を集める
#   kit_module: キット内のモジュールを探して読み込む
#   _config_dir: 設定ファイルがあるフォルダを探す
#   _apply_config: 設定ファイルを読み、表をこのモジュールの定数にする
#   vb: vr_body モジュールを取得する
#   hair_module: maid_hair モジュールを取得する
#   maker: vr_maid モジュールを取得する
# [2] アーマチュアとコレクションの共通処理
#   find_arm: シーン内の対象アーマチュアを探す
#   _ready: 準備済みのアーマチュアだけを返す
#   _collection: 名前のコレクションを取得し、無ければ作る
#   _move: オブジェクトを1つのコレクションだけに所属させる
#   _has_arm: オブジェクトがそのアーマチュアで変形するか調べる
#   outfit_root: 衣装キーに対応する中身のあるコレクションを返す
#   _sort_common: 衣装ではない小物を付け外し用コレクションに分ける
#   state: 枠の選択を覚えておく入れ物を返す
#   is_ready: 着せ替えの準備が済んでいるか調べる
# [3] 着せ替えの準備
#   setup: 開いている blend を着せ替えできる形にする
#   _setup_generic: 骨に依存しない機能だけを準備する
#   _classify_accessories: 素体に付いている小物を分類する
#   _setup_body: 体を着せ替えできる状態にする
#   _setup_hair: 髪の初期状態を記録する
#   _setup_wear: 服とインナーの初期状態を記録する
# [4] 部品を体の変形に追従させる
#   _Surface: 部品が追従する肌面を持ち、最寄り点の部位ウェイトを返す
#   _binding: 部品名から追従のさせ方を決める
#   bind_all: ウェイトの無い部品を体の変形に追従できるよう登録する
#   _bind_skin: 肌に沿う部品へ頂点ごとのウェイトを保存する
#   _bind_hand: 手の小物の基準点を保存する
#   _bind_rigid: 形を保つ部品の基準点とウェイトを保存する
#   follow: 登録済みの部品を今の体型に合わせて動かす
#   _follow_hand: 手の小物を手の移動に合わせる
#   _follow_rigid: 形を保つ部品を移動して拡大する
#   _follow_skin: 肌に沿う部品を体型変形する
# [5] 体型の変更
#   _refresh: 体型変更後の見た目を更新する
#   set_size: 体型を指定の値に変える
#   reset_size: 体型を元に戻す
# [6] 部品を作り足すときの記録と体型の退避
#   _remember_obj: オブジェクトの今の形を元の形として記録する
#   _shape_changed: 記録した元の形から頂点が動いたか調べる
#   _lining_center: 裏地を内側へ寄せる中心 (胴の前後位置) を返す
#   _sync_linings: 「裏地」を付けている衣装の裏地を作り直す
#   at_default_size: 部品を作り足す間だけ元の体型にする
# [7] 衣装の一覧と表示の切り替え
#   _built: 作成済みの衣装や髪のキーを列挙する
#   catalog: 選べる衣装や髪型の一覧を作る
#   current: 描画対象になっているキーを返す
#   _set_hidden: コレクションの表示と描画をまとめて切り替える
#   _show_only: 指定キーのコレクションだけを表示する
#   update_cover: 服に隠れる下着と肌の非表示を更新する
#   outfit_ctx: 衣装を作るための文脈を組み立てる
#   ensure_outfit: 衣装がまだ無ければ作る
#   _part_name: 衣装キーの接頭辞を除いた部品名を返す
# [8] 衣装の枠と表示の反映
#   slot_of: 衣装の部品がどの枠かを判定する
#   pick: 枠で選んでいる衣装キーを返す
#   worn: 枠を着ているか返す
#   apply_visibility: 選択状態を表示に反映する
#   _show_outfit: 衣装1つ分の部品の表示を決める
#   _show_inner: インナーの表示を決める
#   set_outfit: 枠の服を指定の衣装にして着る
#   wear: 枠の着脱を切り替える
# [9] インナー枠の中身の管理と着せる処理
#   inner_objects: インナー枠の品を構成するオブジェクトを返す
#   inner_catalog: インナー枠に入れられる品の一覧を作る
#   _add_user_inner: 利用者が入れた品を一覧に足す
#   _add_outfit_inner: 衣装の身頃やズボンを一覧に足す
#   add_inner: 利用者のメッシュをインナー枠に入れる
#   _default_size: 体型が元のままか調べる
#   _check_size: 体型を変えたままの部品追加を拒む
#   _attach: 足した部品を体型変更に追従させる
#   set_inner: インナー枠の品を差し替える
#   _create_inner: インナーの品を元の体型で作る
#   _copy_outfit_inner: 衣装の服をインナーに複製する
#   _build_inner: 型の関数からインナーを作る
# [10] 部品ごとの付け外し
#   group_of: 部品が属する付け外しのまとまりを判定する
#   shown_objects: 今着ている枠の部品を列挙する
#   groups: 今の服にある部品のまとまりを返す
#   toggle_group: 部品のまとまりをまとめて付け外しする
#   reset_parts: 付け外しを元に戻す
# [11] 追加の部品と色柄
#   parts_collections: 追加部品のコレクションを列挙する
#   add_part: メッシュを付け外しできる部品にする
#   toggle_part: 追加部品の表示を切り替える
#   add_accessory: リボンかハートの小物を足す
#   paint_objects: 選んだメッシュに色と柄を付ける
#   _wrap_uv: 縦軸まわりの UV を実寸の繰り返しで作る
#   _replace_material: 輪郭線を外して材質を差し替える
# [12] 衣装の色柄・飾り・丈・裏地
#   edit_key: 服の編集で対象になる衣装キーを返す
#   parts_of: 衣装の編集できる部品一覧を返す
#   set_pattern: 衣装の部品に色と柄を設定する
#   add_decor: 衣装に飾りを足す
#   remove_decor: 衣装の飾りを消す
#   set_skirt: スカートの丈・広がり・厚みを変える
#   set_lining: 衣装のスカートの裏地を付け外しする
# [13] 「服を作る」のコード生成と保存
#   template_code: 「服を作る」の指定から衣装定義のソースを作る
#   _rgb_int: 色の成分を整数の組にする
#   _top_code: 上の服を作る行を返す
#   _bottom_code: 下の服を作る行を返す
#   _socks_code: 靴下を作る行を返す
#   _shoes_code: 靴を作る行を返す
#   make_outfit: 指定の服を保存して作り、着せる
#   _check_outfit_choice: 保存名と服の組み合わせを検査する
#   _save_template: 服の定義ファイルを保存して読み直す
#   _restore_style: 作り直した服に柄と飾りを戻す
# [14] 部位の長さと高さ
#   adjust_targets: 着ている衣装のうち、その部位を持つコレクションを返す
#   get_adjust: 部位の長さか高さの今の指定 (cm) を返す
#   set_adjust: 着ている衣装の部位の長さか高さを変える
#   reset_adjust: 着ている衣装の長さと高さを作った時に戻す
# [15] 頭と髪の切り替え
#   _remove_hair: 作成済みの髪型を削除する
#   head_catalog: 選べる頭の一覧を返す
#   current_head: 今の頭のキーを返す
#   set_head: 頭を付け替える。元の頭のキーなら元に戻す
#   _in_head: 付け替えた頭の部品かを返す
#   set_hair: 髪型・色・長さなどを変えて作り直す
#   _remove_hair_ornaments: 髪飾りを削除する
#   _build_hair: 指定の設定で髪を作る
# [16] 全体の色の微調整
#   _materials: オブジェクトが実際に使う材質を集める
#   color_materials: 色の微調整の対象材質を返す
#   set_color: 髪か服の色あい・鮮やかさ・明るさを変える
#   get_color: 記録した色の微調整値を返す
# [17] 画面の欄を作る共通部品
#   _enum: 動的な項目を持つ列挙プロパティを作る
#   _size_prop: 体型項目のスライダーを作る
#   _hair_prop: 髪の調整スライダーを作る
#   _color_prop: 色の微調整スライダーを作る
#   _part_prop: 部品コレクションの表示チェックを作る
#   _slot_props: 枠の衣装選択と着用チェックを登録する
#   _skirt_prop: 今の下衣のスカート項目スライダーを作る
#   _adjust_prop: 部位の長さか高さの入力欄を作る
#   _adjust_props: 全部位の長さと高さのプロパティを作る
#   _lining_prop: 今の下衣の「裏地」チェックを作る
#   _static_enum: 値を覚えるだけの列挙プロパティを作る
#   _color: sRGB の色プロパティを作る
#   _rgb: 0〜1 の色を 0〜255 の整数にする
#   _edit_parts: 編集対象の枠にある部品一覧を返す
# [18] 画面の欄の定義
#   _props: 画面で使う全プロパティの型を組み立てる
#   _fixed: 固定の辞書を返す関数を作る
#   _outfit_props: 衣装とスカートのプロパティを作る
#   _hair_select_props: 髪型と髪の色の選択を作る
#   _head_props: 頭の選択プロパティを作る
#   _pattern_props: 色と柄の指定プロパティを作る
#   _decor_props: 飾りの指定プロパティを作る
#   _make_top_props: 服作成の上の服のプロパティを作る
#   _make_bottom_props: 服作成の下の服のプロパティを作る
#   _make_socks_props: 服作成の靴下のプロパティを作る
#   _make_shoes_props: 服作成の靴のプロパティを作る
#   _inner_props: インナー枠の選択プロパティを作る
#   _accessory_props: 小物の表示チェックを作る
#   _body_size_props: 体型スライダーを作る
#   _hair_slider_props: 髪の調整スライダーを作る
#   _color_slider_props: 色の微調整スライダーを作る
# [19] ボタン操作の実行
#   make_choice: 画面の「服を作る」の値を指定の辞書にする
#   _check_edit: 編集操作の前提を検査する
#   _edit_paint: 選択メッシュに色柄を塗る
#   _edit_pattern: 衣装の部品に色柄を適用する
#   _edit_add_decor: 画面の指定で飾りを足す
#   _run_edit: 操作の種類に応じた処理を呼ぶ
# [20] ボタン (オペレーター)
#   DU_OT_edit: 部品追加や服の編集など、画面の各操作を実行する
#   DU_OT_setup: 着せ替えの準備を行うボタン
#   DU_OT_reset: 体型・髪・色・付け外しを元に戻すボタン
#   _Panel: サブパネル共通の表示位置と表示条件を持つ
# [21] パネルの描画
#   _draw_wear: 衣装の選択欄を描く
#   _draw_part_toggles: 服の部品の付け外しボタンを描く
#   _draw_skirt: スカートの調整欄を描く
#   _draw_accessories: 小物のチェック欄を描く
#   _draw_inner: インナー枠の欄を描く
#   _draw_custom_parts: 追加部品の欄を描く
#   DU_PT_main: 着せ替えのメインパネル
#   DU_PT_pattern: 部品ごとの色と柄のパネル
#   DU_PT_decor: 飾りのパネル
#   _draw_make_top: 服作成の上の服の欄を描く
#   _draw_make_bottom: 服作成の下の服の欄を描く
#   _draw_make_socks: 服作成の靴下の欄を描く
#   _draw_make_shoes: 服作成の靴の欄を描く
#   DU_PT_make: 服を作るパネル
#   DU_PT_size: サイズ調整のパネル
#   DU_PT_adjust: 部位の長さと高さのパネル
#   DU_PT_hair: 髪型のパネル
#   DU_PT_head: 頭の付け替えのパネル
#   DU_PT_color: 全体の色の微調整パネル
#   DU_Prefs: アドオン設定を持つ
# [22] アドオンの登録と解除
#   register: クラスとシーンのプロパティを登録する
#   unregister: 登録したクラスとプロパティを解除する
bl_info = {
    "name": "着せ替え・サイズ調整",
    "blender": (5, 3, 0),
    "location": "3Dビュー > サイドバー(N) > 着せ替え",
    "category": "Object",
}

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import importlib
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ORIGINAL_HEAD = "original"     # 頭の一覧で「元の頭」を表すキー
# 表示名・上下限などの表は dressup_config.json にあり、_apply_config() が同名の定数として読み込む
CONFIG_FILE = "dressup_config.json"
# 重ね履きの枠で最初に選んでおく衣装
UNDER_DEFAULT = "drawers"
CONFIG_KEYS = ("ADJUST", "INNER", "ROOT_COLL", "GIRTH", "COMMON_PARTS", "GROUPS", "SLOTS",
               "BOTTOM_PARTS", "INNER_SLOTS", "INNER_ITEMS", "HAIR_COLOR_NAMES", "HAIR_LABELS",
               "LIMITS", "DEFAULT_OUTFIT", "CHOICES", "SKIRT_SLIDERS", "NUMBERS", "COLORS",
               "COLOR_SLIDERS")

_kit_dirs = []


# ---------------------------------------------------------------- 外部ファイル
# {
#   "責務": {"_search_dirs": "キットのモジュールを探すフォルダの候補を集める"},
#   "処理": ["アドオン設定の kit_dir を加える", "このファイル・blend 内テキスト・blend の各パスから親を最大4階層たどる", "過去に見つけたフォルダを末尾に足す"],
#   "引数": {},
#   "戻り値": {"out": "候補フォルダの一覧"}
# }
def _search_dirs():
    out = []
    addon = bpy.context.preferences.addons.get(__name__)
    # アドオンとして入れた場合は利用者が指定した場所を最優先にする (__file__ の位置にキットが無いことがある)
    if addon and getattr(addon.preferences, "kit_dir", ""):
        out.append(bpy.path.abspath(addon.preferences.kit_dir))
    # 起点: このファイル、blend 内テキストの保存先、blend 自体
    starts = [globals().get("__file__", "")] + [bpy.path.abspath(t.filepath)
                                          for t in getattr(bpy.data, "texts", []) if t.filepath]
    starts.append(getattr(bpy.data, "filepath", ""))          # アドオン登録中は無いことがある
    for s in starts:
        d = os.path.dirname(os.path.abspath(s)) if s else ""
        # リポジトリの直下にあるとは限らないので、自分の階層を含め 4 階層まで上を候補にする
        for _ in range(4):
            if d:
                out.append(d)
                d = os.path.dirname(d)
    return out + _kit_dirs


# {
#   "責務": {"kit_module": "キット内のモジュールを探して読み込む"},
#   "処理": ["読み込み済みならそれを返す", "候補フォルダから .py を探し sys.path に加えて import する", "必須で見つからなければ RuntimeError"],
#   "引数": {"name": "モジュール名", "required": "見つからないときに例外にするか"},
#   "戻り値": {"module": "読み込んだモジュール。任意で未発見なら None"}
# }
def kit_module(name, required=False):
    if name in sys.modules:
        return sys.modules[name]
    for d in _search_dirs():
        # "" は起点フォルダの直下。残りはリポジトリを分割したときの各フォルダ
        for sub in ("", "kit", "characters", "outfits", "hair"):
            folder = os.path.join(d, sub) if sub else d
            if os.path.isfile(os.path.join(folder, name + ".py")):
                # import できるように追加する。末尾に足して、先にあるモジュールを上書きしない
                if folder not in sys.path:
                    sys.path.append(folder)
                # 一度見つけた起点は、blend を開き直して起点が変わっても探せるように覚えておく
                _kit_dirs.append(d)
                return importlib.import_module(name)
    if required:
        raise RuntimeError(f"{name}.py が見つかりません。アドオン設定で blender-kit フォルダを指定してください")
    return None


# {
#   "責務": {"_config_dir": "設定ファイルがあるフォルダを探す"},
#   "処理": ["_search_dirs の順に CONFIG_FILE を探す"],
#   "引数": {},
#   "戻り値": {"folder": "フォルダ。無ければ None"}
# }
def _config_dir():
    # _search_dirs の候補のうち、設定ファイルが最初に見つかる場所を使う
    return next((d for d in _search_dirs() if os.path.isfile(os.path.join(d, CONFIG_FILE))), None)


# {
#   "責務": {"_apply_config": "設定ファイルを読み、表をこのモジュールの定数にする"},
#   "処理": ["kit_config で読み込んで必須項目を確かめる", "配列をタプルに直して定数に代入する"],
#   "引数": {},
#   "戻り値": []
# }
def _apply_config():
    folder = _config_dir()
    if folder is None:
        raise RuntimeError(f"{CONFIG_FILE} が見つかりません。アドオン設定で blender-kit フォルダを指定してください")
    cfg = kit_module("kit_config", True).load(os.path.join(folder, CONFIG_FILE), CONFIG_KEYS)
    # JSON のキー名をそのままモジュール定数名にする
    globals().update({k: cfg[k] for k in CONFIG_KEYS})
    # 名前の前方一致や固定の並びに使うものはタプルにする
    globals()["BOTTOM_PARTS"] = tuple(cfg["BOTTOM_PARTS"])
    globals()["COMMON_PARTS"] = tuple((k, label, tuple(heads)) for k, label, heads in cfg["COMMON_PARTS"])


# {
#   "責務": {"vb": "vr_body モジュールを取得する"},
#   "処理": ["kit_module で必須として読み込む"],
#   "引数": {},
#   "戻り値": {"module": "vr_body"}
# }
def vb():
    # 体型変形の本体。必要になった時に読み込む
    return kit_module("vr_body", True)


# {
#   "責務": {"hair_module": "maid_hair モジュールを取得する"},
#   "処理": ["kit_module で必須として読み込む"],
#   "引数": {},
#   "戻り値": {"module": "maid_hair"}
# }
def hair_module():
    # 髪型の定義と生成を持つモジュール
    return kit_module("maid_hair", True)


# {
#   "責務": {"maker": "vr_maid モジュールを取得する"},
#   "処理": ["kit_module で必須として読み込む"],
#   "引数": {},
#   "戻り値": {"module": "vr_maid"}
# }
def maker():
    # 材質や形を作る道具を持つモジュール
    return kit_module("vr_maid", True)


# 近くに設定があればすぐ読む (アドオンとして入れた場合は register() で読む)
if _config_dir():
    _apply_config()


# ---------------------------------------------------------------- 準備
# {
#   "責務": {"find_arm": "シーン内の対象アーマチュアを探す"},
#   "処理": ["アーマチュアを列挙する", "準備済みのものを優先し、無ければ先頭を選ぶ"],
#   "引数": {"context": "Blender のコンテキスト。省略時は現在のもの"},
#   "戻り値": {"arm": "アーマチュア。無ければ None"}
# }
def find_arm(context=None):
    scene = (context or bpy.context).scene
    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    # 同じシーンに複数あるときは、準備済みのものを取り違えないようにする
    return next((a for a in arms if a.get("du_ready")), arms[0] if arms else None)


# {
#   "責務": {"_ready": "準備済みのアーマチュアだけを返す"},
#   "処理": ["find_arm の結果に du_ready があるか確かめる"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": {"arm": "準備済みアーマチュア。無ければ None か偽の値"}
# }
def _ready(context=None):
    # 準備前のアーマチュアには状態の記録が無いので、操作の対象にしない
    a = find_arm(context)
    return a if a and a.get("du_ready") else None


# {
#   "責務": {"_collection": "名前のコレクションを取得し、無ければ作る"},
#   "処理": ["既存を探す", "無ければ新規作成して親にぶら下げる"],
#   "引数": {"name": "コレクション名", "parent": "新規作成時の親コレクション"},
#   "戻り値": {"c": "コレクション"}
# }
def _collection(name, parent):
    # 同じ名前があれば作り直さない
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        parent.children.link(c)
    return c


# {
#   "責務": {"_move": "オブジェクトを1つのコレクションだけに所属させる"},
#   "処理": ["今の所属をすべて外す", "指定コレクションに入れる"],
#   "引数": {"obj": "移すオブジェクト", "coll": "移動先コレクション"},
#   "戻り値": []
# }
def _move(obj, coll):
    # 元の所属を残すと、そちらの表示切り替えにも影響されるので全部外す
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


# {
#   "責務": {"_has_arm": "オブジェクトがそのアーマチュアで変形するか調べる"},
#   "処理": ["アーマチュアモディファイアの対象を確かめる"],
#   "引数": {"o": "オブジェクト", "arm": "アーマチュア"},
#   "戻り値": {"result": "対象なら True"}
# }
def _has_arm(o, arm):
    # 他のアーマチュアで変形する物は対象外
    return any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)


# {
#   "責務": {"outfit_root": "衣装キーに対応する中身のあるコレクションを返す"},
#   "処理": ["outfit_<キー> を探し、空でなければ返す"],
#   "引数": {"key": "衣装キー"},
#   "戻り値": {"c": "コレクション。無いか空なら None"}
# }
def outfit_root(key):
    # 中身が空のコレクションは、未作成と同じ扱いにする
    c = bpy.data.collections.get("outfit_" + key)
    return c if c and len(c.objects) else None


# {
#   "責務": {"_sort_common": "衣装ではない小物を付け外し用コレクションに分ける"},
#   "処理": ["名前の先頭を COMMON_PARTS と照合する", "該当品を「着せ替え」配下の du_<キー> へ移す"],
#   "引数": {"objs": "分類するオブジェクトの一覧"},
#   "戻り値": []
# }
def _sort_common(objs):
    """衣装ではない小物を付け外し用のコレクションに分ける。"""
    for o in objs:
        key = next((k for k, _, p in COMMON_PARTS if o.name.startswith(p)), None)
        if key:
            # 配下のコレクションは無ければここで作る
            _move(o, _collection("du_" + key, _collection(ROOT_COLL, bpy.context.scene.collection)))


# {
#   "責務": {"state": "枠の選択を覚えておく入れ物を返す"},
#   "処理": ["準備済みアーマチュアがあればそれ、無ければシーンを返す"],
#   "引数": {},
#   "戻り値": {"holder": "アーマチュアまたはシーン"}
# }
def state():
    """枠の選択を覚えておく場所。"""
    # 骨の無い素体はアーマチュアに記録できないので、シーンに持つ
    return _ready() or bpy.context.scene


# {
#   "責務": {"is_ready": "着せ替えの準備が済んでいるか調べる"},
#   "処理": ["準備済みアーマチュアかシーンの du_ready を確かめる"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": {"ready": "準備済みなら True"}
# }
def is_ready(context=None):
    # 骨のある素体はアーマチュア、無い素体はシーンの印を見る
    return bool(_ready(context) or (context or bpy.context).scene.get("du_ready"))


# ===== 着せ替えの準備 =====

# {
#   "責務": {"setup": "開いている blend を着せ替えできる形にする"},
#   "処理": ["準備済みならそのまま返す", "キットの素体でなければ汎用の準備だけする", "小物の分類、体、髪、服の順に準備する"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": {"arm": "準備したアーマチュア。汎用の素体なら None"}
# }
def setup(context=None):
    """開いている blend を着せ替えできる形にする (何度呼んでもよい)。素体の種類は問わない。
    キットの素体のデータ (骨、肌、衣装) が揃っていれば体型・衣装・髪も使える。無ければ部品の追加と
    色柄、インナー枠だけが使える。"""
    scene = (context or bpy.context).scene
    arm = find_arm(context)
    # 二度目以降は初期化しない (利用者の選択を上書きしないため)
    if arm and arm.get("du_ready"):
        # 前の版で準備して保存した素体は、ここで元の髪を分ける
        if kit_module("hair_original", True).adopt(arm):
            vb()._cache.clear()
        kit_module("mouth").refresh(arm)
        return arm
    # 頭の骨と Body が無ければキットの素体ではないとみなす
    if not (arm and "J_Bip_C_Head" in arm.data.bones and bpy.data.objects.get("Body")):
        _setup_generic(scene)
        return None
    _classify_accessories(scene)
    scene.view_settings.view_transform = "Standard"      # トゥーンの色がそのまま出る表示
    # 体 → 髪 → 服の順。服を着せる前に体の元の形を記録しておく必要がある
    # 元の髪を髪型の1つに分ける。体型調整が元の形を覚える前に行う
    kit_module("hair_original", True).separate()
    _setup_body(arm)
    _setup_hair(arm)
    _setup_wear(arm)
    kit_module("mouth").refresh(arm)
    return arm


# {
#   "責務": {"_setup_generic": "骨に依存しない機能だけを準備する"},
#   "処理": ["インナー枠のコレクションを作る", "シーンに初期状態を記録して表示に反映する"],
#   "引数": {"scene": "対象のシーン"},
#   "戻り値": []
# }
def _setup_generic(scene):
    _collection(INNER, scene.collection)
    # シーンに記録済みなら、選んだインナーを残す
    if not scene.get("du_ready"):
        scene["du_inner"] = {s: "default" for s in INNER_SLOTS}
        scene["du_ready"] = True
    apply_visibility(scene)


# {
#   "責務": {"_classify_accessories": "素体に付いている小物を分類する"},
#   "処理": ["衣装・髪・インナー以外の小物名のメッシュを _sort_common に渡す"],
#   "引数": {"scene": "対象のシーン"},
#   "戻り値": []
# }
def _classify_accessories(scene):
    # 名前が小物の接頭辞でも、衣装・髪・頭・インナーに属する物はそちらの部品なので除く
    _sort_common([o for o in scene.objects if o.type == "MESH" and o.name.startswith(
        tuple(p for _, _, ps in COMMON_PARTS for p in ps))
        and not any(c.name.startswith(("outfit_", "hair_", "head_", INNER)) for c in o.users_collection)])


# {
#   "責務": {"_setup_body": "体を着せ替えできる状態にする"},
#   "処理": ["元の形を記録して肌を塗る", "部品を追従登録して準備済みにする"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _setup_body(arm):
    mod = vb()
    # 胴の太さの基準値。体型変形の側がアーマチュアから読む
    arm["vrb_girth"] = GIRTH
    # 変形の基準にする元の形を、何か変える前に記録する
    mod._remember(arm)
    mod.fill_skin(arm)
    # 肌を描き足して形の情報が変わったので、古い計算結果を捨てる
    mod._cache.clear()
    bind_all(arm)
    arm["du_ready"] = True


# {
#   "責務": {"_setup_hair": "髪の初期状態を記録する"},
#   "処理": ["髪型・色・調整値を記録する", "作成済みの髪型を1つだけ表示する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _setup_hair(arm):
    original = bool(bpy.data.collections.get("hair_original"))
    # 作成済みの髪が表示されていればその型を引き継ぐ。調整値の 1.0 は標準の倍率
    arm["du_hair"] = {"key": "original" if original else current("hair_") or "twintail", "color": "lilac",
                      **{k: 1.0 for k in HAIR_LABELS}}
    keys = _built("hair_")
    if keys:
        # 複数の髪型が重なって表示されないようにする
        _show_only("hair_", "original" if original else
                   current("hair_") or ("twintail" if "twintail" in keys else keys[0]))


# {
#   "責務": {"_setup_wear": "服とインナーの初期状態を記録する"},
#   "処理": ["全枠を既定の衣装にして着せる"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _setup_wear(arm):
    # 全部の枠を既定の衣装にして、着た状態から始める
    arm["du_pick"] = {s: UNDER_DEFAULT if s == "under" else DEFAULT_OUTFIT for s in SLOTS}
    arm["du_on"] = {s: s != "under" for s in SLOTS}
    arm["du_inner"] = {s: "default" for s in INNER_SLOTS}
    set_outfit(arm, DEFAULT_OUTFIT)


# ---------------------------------------------------------------- 体への追従
# 服はウェイトを持つので vr_body がそのまま変形する。ウェイトの無い部品 (しっぽ、手の小物、
# インナーの縁やリボン) はここで追従させる。
# {
#   "責務": {"_Surface": "部品が追従する肌面を持ち、最寄り点の部位ウェイトを返す"},
#   "フィールド": {"T": "頭と腕を除く肌の三角形", "P": "肌の元の頂点座標", "W": "頂点ごとの部位ウェイト", "tree": "最寄り点検索用の BVH 木"},
#   "処理": ["元の形の肌から BVH 木を作る", "指定点の最寄り面でウェイトを補間する"]
# }
class _Surface:
    """部品が追従する肌 (元の形、頭と腕を除く)。最寄りの点の部位ウェイトを返す。"""

    # {
    #   "責務": {"__init__": "Body の肌から追従用の面と検索木を作る"},
    #   "処理": ["vr_body の基準情報を取る", "頭と腕の重みが小さい頂点だけの三角形を残す", "元座標で BVH 木を作る"],
    #   "引数": {"arm": "対象のアーマチュア"},
    #   "戻り値": []
    # }
    def __init__(self, arm):
        mod = vb()
        inf = mod._info(arm)
        o = bpy.data.objects["Body"]
        # w は頂点ごと・部位ごとのウェイト。1〜3 列目が頭と腕
        w = inf["w"][o.name]
        core = w[:, 1] + w[:, 2] + w[:, 3] < 0.5
        tri = inf["skin"][o.name][0]
        # 3 頂点すべてが胴・脚側の三角形だけを残し、腕の近くの部品が腕に引っ張られないようにする
        self.T = tri[core[tri].all(1)]
        self.P, self.W = mod._get(o.data, "vrb_base"), w
        self.tree = BVHTree.FromPolygons(self.P.tolist(), self.T.tolist())

    # {
    #   "責務": {"at": "各座標に最寄りの肌の部位ウェイトを求める"},
    #   "処理": ["最寄り面を探す", "面内の重心座標を最小二乗で解いて 0〜1 に丸める", "3頂点のウェイトを混ぜる"],
    #   "引数": {"co": "調べる座標の配列"},
    #   "戻り値": {"w": "座標ごとの部位ウェイト"}
    # }
    def at(self, co):
        w = np.zeros((len(co), self.W.shape[1]))
        for i, c in enumerate(co):
            # loc は面上の最寄り点、f は面の番号
            loc, _, f, _ = self.tree.find_nearest(Vector(c))
            # 最寄りの面 f の3頂点に対する重心座標を求める
            ids = self.T[f]
            a, b, cc = self.P[ids]
            v0, v1, v2 = b - a, cc - a, np.array(loc) - a
            m = np.array([[v0 @ v0, v0 @ v1], [v0 @ v1, v1 @ v1]])
            # 最小二乗にして、潰れた三角形でも解が出るようにする
            u, v = np.linalg.lstsq(m, np.array([v2 @ v0, v2 @ v1]), rcond=None)[0]
            # 誤差で面の外に少し出るので丸め、合計を 1 に戻してから混ぜる
            bc = np.clip([1 - u - v, u, v], 0, 1)
            w[i] = bc / bc.sum() @ self.W[ids]
        return w


# {
#   "責務": {"_binding": "部品名から追従のさせ方を決める"},
#   "処理": ["手の小物、しっぽ、リボン、その他の肌追従に分ける"],
#   "引数": {"o": "部品オブジェクト"},
#   "戻り値": {"mode": "hand / rigid / skin", "grp": "まとめて扱うグループ名"}
# }
def _binding(o):
    n = o.name
    # 名前の接頭辞で判断する。手に持つ物は体型で変形させず手に付いて行くだけにする
    if n.startswith(("stick", "candy")):
        return "hand", "hand"
    if n.startswith("tail"):
        return "rigid", "tail"
    # リボンは左右などの部品ごとに別々のまとまりにして、形を崩さない
    if "_bow" in n:
        return "rigid", n.split("_bow")[0] + "_bow"
    return "skin", ""


# {
#   "責務": {"bind_all": "ウェイトの無い部品を体の変形に追従できるよう登録する"},
#   "処理": ["未登録のメッシュを集めて元座標を保存する", "肌追従の部品を登録する", "手持ち物と剛体部品をグループごとに登録する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def bind_all(arm):
    mod = vb()
    # アーマチュアで変形せず、未登録のメッシュだけが対象
    rest = [o for o in bpy.context.scene.objects
            if o.type == "MESH" and not _has_arm(o, arm) and len(o.data.vertices)
            and "du_mode" not in o and not _in_head(o)]
    if not rest:
        return
    surf = _Surface(arm)
    # 剛体と手持ちは部品全体で基準点を決めるので、全部集めてから登録する
    groups = {}          # まとめて追従させる部品: {グループ名: [(部品, ワールド座標)]}
    for o in rest:
        # 肌の検索と体型変形はワールド座標で行う
        # 今の形を元の座標として保存し、追従方式を決める
        mw = np.array(o.matrix_world)
        co = mod._coords(o.data.vertices, len(o.data.vertices)).astype(float)
        mod._put(o.data, "du_base", co)
        mode, grp = _binding(o)
        o["du_mode"] = mode
        world = co @ mw[:3, :3].T + mw[:3, 3]
        if mode == "skin":
            _bind_skin(o, surf, world)
        else:
            groups.setdefault(grp, []).append((o, world))
    # 手持ちと剛体の部品は、まとまりごとに基準点を登録する
    for grp, items in groups.items():
        if grp == "hand":
            _bind_hand(arm, items)
        else:
            _bind_rigid(surf, grp, items)


# {
#   "責務": {"_bind_skin": "肌に沿う部品へ頂点ごとのウェイトを保存する"},
#   "処理": ["最寄りの肌のウェイトを求める", "2つの属性に分けて書く"],
#   "引数": {"o": "部品オブジェクト", "surf": "追従用の肌面", "world": "部品のワールド座標"},
#   "戻り値": []
# }
def _bind_skin(o, surf, world):
    mod = vb()
    w = surf.at(world)
    # 属性は3成分までなので、6部位のウェイトを2つに分けて持つ
    mod._put(o.data, "du_wa", w[:, :3])
    mod._put(o.data, "du_wb", w[:, 3:])


# {
#   "責務": {"_bind_hand": "手の小物の基準点を保存する"},
#   "処理": ["右手の骨の位置を記録する"],
#   "引数": {"arm": "対象のアーマチュア", "items": "(部品, ワールド座標) の一覧"},
#   "戻り値": []
# }
def _bind_hand(arm, items):
    for o, _ in items:
        # 登録した時点の手の位置。後で手がどれだけ動いたかの基準になる
        o["du_anchor"] = list(arm.pose.bones["J_Bip_R_Hand"].head)


# {
#   "責務": {"_bind_rigid": "形を保つ部品の基準点とウェイトを保存する"},
#   "処理": ["しっぽは付け根、他は全体の中心を基準にする", "基準点の肌ウェイトを記録する"],
#   "引数": {"surf": "追従用の肌面", "grp": "グループ名", "items": "(部品, ワールド座標) の一覧"},
#   "戻り値": []
# }
def _bind_rigid(surf, grp, items):
    if grp == "tail":                       # 付け根を基準にする
        # しっぽは全体の中心だと体から離れるので、先頭 16 頂点 (付け根) の平均を使う
        a = next((w for o, w in items if o.name == "tail"), items[0][1])[:16].mean(0)
    else:
        a = np.vstack([w for _, w in items]).mean(0)
    w = surf.at(a[None])
    for o, _ in items:
        # まとまりの全部品に同じ基準点とウェイトを持たせ、ばらばらに動かないようにする
        o["du_anchor"], o["du_w"] = a.tolist(), w[0].tolist()


# {
#   "責務": {"follow": "登録済みの部品を今の体型に合わせて動かす"},
#   "処理": ["体型の身長倍率と太さ倍率を求める", "方式 (手・剛体・肌) ごとに新しい座標を計算する", "ローカル座標に戻して書き込む"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def follow(arm):
    mod = vb()
    inf = mod._info(arm)
    p = vb().params(arm)
    # k は身長の倍率、g は太さの倍率
    k, g = mod._height_scale(inf, p), mod._girth_scale(inf, p)
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or "du_mode" not in o:
            continue
        me, mode = o.data, o["du_mode"]
        # 毎回元の座標から計算し直して、誤差が積もらないようにする
        base = mod._get(me, "du_base")
        mw = np.array(o.matrix_world)
        world = base @ mw[:3, :3].T + mw[:3, 3]
        # 追従方式ごとに新しいワールド座標を計算する
        if mode == "hand":
            new = _follow_hand(arm, o, world)
        elif mode == "rigid":
            new = _follow_rigid(inf, p, o, world, k if o.name.startswith("tail") else g)
        else:
            new = _follow_skin(inf, p, o, world)
        new = (new - mw[:3, 3]) @ np.linalg.inv(mw[:3, :3]).T          # ローカル座標に戻す
        me.vertices.foreach_set("co", np.asarray(new, np.float32).ravel())
        me.update()


# {
#   "責務": {"_follow_hand": "手の小物を手の移動に合わせる"},
#   "処理": ["記録時からの手の移動量を足す"],
#   "引数": {"arm": "対象のアーマチュア", "o": "部品", "world": "元のワールド座標"},
#   "戻り値": {"new": "新しいワールド座標"}
# }
def _follow_hand(arm, o, world):
    # 手に持つ物はポーズ後の手の移動に合わせる
    return world + np.array(arm.pose.bones["J_Bip_R_Hand"].head) - np.array(o["du_anchor"])


# {
#   "責務": {"_follow_rigid": "形を保つ部品を移動して拡大する"},
#   "処理": ["基準点を体型変形する", "基準点まわりの形を倍率で広げる"],
#   "引数": {"inf": "体の基準情報", "p": "体型パラメータ", "o": "部品", "world": "元のワールド座標", "scale": "大きさの倍率"},
#   "戻り値": {"new": "新しいワールド座標"}
# }
def _follow_rigid(inf, p, o, world, scale):
    # リボンや飾りは形を保って大きさだけ合わせる (しっぽは長さごと身長に合わせる)
    # 基準点 1 点だけを体型変形し、そこからの相対位置は倍率をかけるだけにする
    a = np.array(o["du_anchor"])[None]
    to = vb()._deform(inf, p, a, np.array(o["du_w"])[None])
    return to + (world - a) * scale


# {
#   "責務": {"_follow_skin": "肌に沿う部品を体型変形する"},
#   "処理": ["保存したウェイトで変形する"],
#   "引数": {"inf": "体の基準情報", "p": "体型パラメータ", "o": "部品", "world": "元のワールド座標"},
#   "戻り値": {"new": "新しいワールド座標"}
# }
def _follow_skin(inf, p, o, world):
    mod = vb()
    # 2 つに分けて保存した部位ウェイトを元の並びに戻す
    w = np.hstack([mod._get(o.data, "du_wa"), mod._get(o.data, "du_wb")])
    return mod._deform(inf, p, world, w)


# ---------------------------------------------------------------- サイズ
# {
#   "責務": {"_refresh": "体型変更後の見た目を更新する"},
#   "処理": ["部品を追従させる", "柄を貼り直して覆いを更新する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _refresh(arm):
    # ポーズや骨の変更を反映してから、手の位置などを読む
    bpy.context.view_layer.update()
    follow(arm)
    outfits = kit_module("outfits", True)
    outfits.refresh_patterns(arm)                            # 柄は伸ばさず貼り直す
    outfits.update_cover()                                   # 外の服に覆われた下着と肌を隠す


# {
#   "責務": {"set_size": "体型を指定の値に変える"},
#   "処理": ["値を LIMITS の範囲に丸める", "vr_body で変形して表示を更新する"],
#   "引数": {"arm": "対象のアーマチュア", "changes": "変える体型項目と値"},
#   "戻り値": {"p": "適用後の体型パラメータ"}
# }
def set_size(arm, **changes):
    # None は「変えない」。画面の上下限を超える値は丸める
    for n, v in changes.items():
        if v is not None:
            changes[n] = float(np.clip(v, *LIMITS[n]))
    # 肌と服の変形が先。部品はその結果に合わせる
    p = vb().apply(arm, **changes)
    _refresh(arm)
    update_cover()
    return p


# {
#   "責務": {"reset_size": "体型を元に戻す"},
#   "処理": ["vr_body の reset を呼んで表示を更新する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def reset_size(arm):
    # 体型を戻した後、部品と柄も合わせ直す
    vb().reset(arm)
    _refresh(arm)
    update_cover()


# ===== 部品を作り足すときの記録と体型の退避 =====

# {
#   "責務": {"_remember_obj": "オブジェクトの今の形を元の形として記録する"},
#   "処理": ["頂点座標と表情キーを属性に保存する"],
#   "引数": {"mod": "vr_body モジュール", "o": "記録するオブジェクト"},
#   "戻り値": []
# }
def _remember_obj(mod, o):
    me = o.data
    # 表情キーも別々に記録しないと、体型変更で表情の形が崩れる
    n = len(me.vertices)
    mod._put(me, "vrb_base", mod._coords(me.vertices, n))
    if me.shape_keys:
        for i, k in enumerate(me.shape_keys.key_blocks):
            mod._put(me, f"vrb_key{i}", mod._coords(k.data, n))


# {
#   "責務": {"_shape_changed": "記録した元の形から頂点が動いたか調べる"},
#   "処理": ["元の形が無ければ変化ありとする", "頂点の最大の差を許容値と比べる"],
#   "引数": {"mod": "vr_body モジュール", "o": "調べるオブジェクト"},
#   "戻り値": {"changed": "動いていれば True"}
# }
def _shape_changed(mod, o):
    me = o.data
    # 記録が無い物は新しく作られた物なので、記録し直す対象にする
    if "vrb_base" not in me.attributes:
        return True
    d = mod._coords(me.vertices, len(me.vertices)) - mod._get(me, "vrb_base")
    # 元の体型に戻した時の丸め誤差 (数マイクロメートル) は変化とみなさない
    return bool(len(d)) and float(np.abs(d).max()) > 1e-5


# {
#   "責務": {"_lining_center": "裏地を内側へ寄せる中心 (胴の前後位置) を返す"},
#   "処理": ["vr_body の基準情報から尻の高さの中心を取る"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"cy": "前後の中心"}
# }
def _lining_center(arm):
    # torso_cy の 2 番目が尻の高さの前後中心
    return float(vb()._info(arm)["torso_cy"][1])


# {
#   "責務": {"_sync_linings": "「裏地」を付けている衣装の裏地を作り直す"},
#   "処理": ["印のある衣装コレクションごとに lining.set_lining を呼ぶ"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _sync_linings(arm):
    for key in _built("outfit_"):
        coll = bpy.data.collections["outfit_" + key]
        # 裏地を付ける指定を持つ衣装だけ作り直す
        if coll.get("du_lining"):
            kit_module("lining", True).set_lining(coll, True, _lining_center(arm))


# {
#   "責務": {"at_default_size": "部品を作り足す間だけ元の体型にする"},
#   "フィールド": {"arm": "対象のアーマチュア", "saved": "退避した体型パラメータ", "before": "作業前にあったオブジェクトの ID"},
#   "処理": ["入るときに体型を退避して元に戻す", "出るときに増えた部品と服を登録して体型を戻す"]
# }
class at_default_size:
    """部品を作り足すときの枠: 元の体型に戻して作らせ、増えた部品を登録してから体型を戻す。"""

    # {
    #   "責務": {"__init__": "対象のアーマチュアを保持する"},
    #   "処理": ["arm を記録する"],
    #   "引数": {"arm": "対象のアーマチュア"},
    #   "戻り値": []
    # }
    def __init__(self, arm):
        # 入る前の状態は __enter__ で控える
        self.arm = arm

    # {
    #   "責務": {"__enter__": "体型を退避して元の体型に戻す"},
    #   "処理": ["体型を保存して reset する", "今あるオブジェクトを控える"],
    #   "引数": {},
    #   "戻り値": {"self": "このコンテキスト"}
    # }
    def __enter__(self):
        self.saved = vb().params(self.arm)
        vb().reset(self.arm)
        bpy.context.view_layer.update()
        # 出るときに増えた物を見分けるため、名前が変わっても同じ値の session_uid を控える
        self.before = {o.session_uid for o in bpy.data.objects}
        return self

    # {
    #   "責務": {"__exit__": "作った部品を登録して体型を戻す"},
    #   "処理": ["衣装の長さと高さの調整を外す", "新規オブジェクトと衣装・インナーの服の形を記録する", "キャッシュを消して退避した体型を適用する"],
    #   "引数": {"exc_type": "例外の型", "exc": "例外の値", "tb": "トレースバック"},
    #   "戻り値": {"suppress": "False (例外は握りつぶさない)"}
    # }
    def __exit__(self, exc_type, exc, tb):
        mod = vb()
        garment = kit_module("garment_adjust", True)    # 長さと高さの調整は外してから形を記録する
        garment.release([o for c in bpy.data.collections if c.name.startswith("outfit_") for o in c.objects])
        _sync_linings(self.arm)          # 衣装を作り直すと裏地が消え、形が変わるので作り直す
        clothes = {o for c in bpy.data.collections
                   if c.name.startswith(("outfit_", INNER)) for o in c.objects}
        for o in bpy.data.objects:          # 作り直された服だけ記録し直す (毎回記録すると誤差が積もる)
            # 対象は、この体で変形する新しいメッシュか、形が変わった服
            if o.type == "MESH" and _has_arm(o, self.arm) and (
                    o.session_uid not in self.before or (o in clothes and _shape_changed(mod, o))):
                _remember_obj(mod, o)
        # 形の記録が変わったので、古い計算結果を捨ててから体型を適用する
        mod._cache.clear()
        set_size(self.arm, **self.saved)
        # False を返して、作成中の例外は呼び出し元に伝える
        return False


# ---------------------------------------------------------------- 衣装
# {
#   "責務": {"_built": "作成済みの衣装や髪のキーを列挙する"},
#   "処理": ["接頭辞が一致し名前に . を含まないコレクションを集める"],
#   "引数": {"kind": "接頭辞 (outfit_ か hair_)"},
#   "戻り値": {"keys": "キーの一覧"}
# }
def _built(kind):
    # "." を含むのは Blender が重複名に付けた .001 などなので除く
    return [c.name[len(kind):] for c in bpy.data.collections if c.name.startswith(kind) and "." not in c.name]


# {
#   "責務": {"catalog": "選べる衣装や髪型の一覧を作る"},
#   "処理": ["定義側の OUTFITS / STYLES を取る", "blend にだけあるキーを足す"],
#   "引数": {"kind": "接頭辞 (outfit_ か hair_)"},
#   "戻り値": {"out": "キーと表示名の辞書"}
# }
def catalog(kind):
    """{キー: 表示名}。blend にあるコレクションと、まだ作っていない定義の両方。"""
    mod = kit_module("outfits" if kind == "outfit_" else "maid_hair")
    # 定義の辞書を書き換えないように写しを作る
    out = dict(getattr(mod, "OUTFITS" if kind == "outfit_" else "STYLES", {}))
    for k in _built(kind):
        # 定義が無く blend にだけある物は、キーをそのまま表示名にする (元の髪は名前を付ける)
        out.setdefault(k, "元の髪" if kind == "hair_" and k == "original" else k)
    return out


# {
#   "責務": {"current": "描画対象になっているキーを返す"},
#   "処理": ["作成済みのうち非表示でない最初のものを探す"],
#   "引数": {"kind": "接頭辞 (outfit_ か hair_)"},
#   "戻り値": {"key": "キー。無ければ空文字"}
# }
def current(kind):
    # 表示状態そのものを、今の選択の記録として使う
    return next((k for k in _built(kind) if not bpy.data.collections[kind + k].hide_render), "")


# {
#   "責務": {"_set_hidden": "コレクションの表示と描画をまとめて切り替える"},
#   "処理": ["hide_viewport と hide_render を設定する"],
#   "引数": {"coll": "対象コレクション", "hidden": "隠すなら True"},
#   "戻り値": []
# }
def _set_hidden(coll, hidden):
    # 画面表示とレンダーが食い違わないように、両方そろえる
    coll.hide_viewport = coll.hide_render = hidden


# {
#   "責務": {"_show_only": "指定キーのコレクションだけを表示する"},
#   "処理": ["同じ接頭辞の他のコレクションを隠す"],
#   "引数": {"kind": "接頭辞", "key": "表示するキー"},
#   "戻り値": []
# }
def _show_only(kind, key):
    # 指定以外を全部隠す
    for k in _built(kind):
        _set_hidden(bpy.data.collections[kind + k], k != key)


# {
#   "責務": {"update_cover": "服に隠れる下着と肌の非表示を更新する"},
#   "処理": ["outfits の update_cover を呼ぶ"],
#   "引数": {},
#   "戻り値": []
# }
def update_cover():
    """服の下に完全に隠れる下着と肌だけを消す (服の表示が変わるたびに呼ぶ)。"""
    # 覆いの判定は outfits 側が持つ
    kit_module("outfits", True).update_cover()


# {
#   "責務": {"outfit_ctx": "衣装を作るための文脈を組み立てる"},
#   "処理": ["vr_maid、アーマチュア、Body から Ctx を作る"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"ctx": "outfits.Ctx"}
# }
def outfit_ctx(arm):
    # 衣装の生成に要る道具・骨・肌をまとめて渡す
    return kit_module("outfits", True).Ctx(maker(), arm, bpy.data.objects["Body"])


# {
#   "責務": {"ensure_outfit": "衣装がまだ無ければ作る"},
#   "処理": ["作成済みで作り直し指定が無ければ何もしない", "元の体型に戻した状態で作る"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "rebuild": "作り直すか"},
#   "戻り値": []
# }
def ensure_outfit(arm, key, rebuild=False):
    """衣装 key を (まだ無ければ) 作る。"""
    # 作成は時間がかかるので、あるものは使い回す
    if outfit_root(key) and not rebuild:
        return
    with at_default_size(arm):
        kit_module("outfits", True).build_outfit(key, outfit_ctx(arm), rebuild=rebuild)


# {
#   "責務": {"_part_name": "衣装キーの接頭辞を除いた部品名を返す"},
#   "処理": ["所属する衣装コレクションのキーが名前の先頭にあれば取り除く"],
#   "引数": {"o": "衣装の部品オブジェクト"},
#   "戻り値": {"name": "部品名"}
# }
def _part_name(o):
    for c in o.users_collection:
        # c.name[7:] は "outfit_" を除いた衣装キー
        if c.name.startswith("outfit_") and o.name.startswith(c.name[7:] + "_"):
            return o.name[len(c.name[7:]) + 1:]
    return o.name


# ===== 衣装の枠と表示の反映 =====

# {
#   "責務": {"slot_of": "衣装の部品がどの枠かを判定する"},
#   "処理": ["名前と part で靴下・靴を判定する", "飾りは平均の高さで上下を分ける", "下衣の部品名なら下、それ以外は上"],
#   "引数": {"o": "衣装の部品オブジェクト"},
#   "戻り値": {"slot": "top / bottom / socks / shoes"}
# }
def slot_of(o):
    """衣装の部品がどの枠 (上・下・靴下・靴) か。"""
    # 衣装キー (blouse_skirt、tshirt_pants など) の中の語で枠を取り違えないようにする
    n, part = _part_name(o), o.get("part", "other")
    # 靴下と靴は上下より先に判定する
    if "socks" in n or part.startswith("socks"):
        return "socks"
    if "shoes" in n or "geta" in n or part.startswith("shoes") or part == "sole":
        return "shoes"
    # 飾りは部品名で分けられないので、頂点の平均の高さ 1.0 を境に上下へ振り分ける
    if "decor_id" in o:
        z = sum(v.co.z for v in o.data.vertices) / max(len(o.data.vertices), 1)
        return "bottom" if z < 1.0 else "top"
    if part in BOTTOM_PARTS or any(k in n for k in ("skirt", "pants", "apron", "petti")):
        return "bottom"
    return "top"


# {
#   "責務": {"pick": "枠で選んでいる衣装キーを返す"},
#   "処理": ["du_pick を読む"],
#   "引数": {"arm": "状態を持つアーマチュア", "slot": "枠名"},
#   "戻り値": {"key": "衣装キー"}
# }
def pick(arm, slot):
    # 状態はアーマチュアのカスタムプロパティに保存される
    # 重ね履きの枠が無い頃に保存した blend は、ドロワーズを選んだ状態として扱う
    return dict(arm["du_pick"]).get(slot, UNDER_DEFAULT)


# {
#   "責務": {"worn": "枠を着ているか返す"},
#   "処理": ["du_on を読む"],
#   "引数": {"arm": "状態を持つアーマチュア", "slot": "枠名"},
#   "戻り値": {"on": "着ていれば True"}
# }
def worn(arm, slot):
    # 選んでいる衣装とは別に、着ているかどうかを持つ
    return bool(dict(arm["du_on"]).get(slot, False))


# {
#   "責務": {"apply_visibility": "選択状態を表示に反映する"},
#   "処理": ["衣装ごとに表示を切り替える", "インナーを表示する", "覆いを更新する"],
#   "引数": {"arm": "アーマチュア。骨の無い素体ではシーン"},
#   "戻り値": []
# }
def apply_visibility(arm):
    """選んだ枠だけを表示し、インナーは 2 枠とも必ず表示する。arm は state() (骨の無い素体ではシーン)。"""
    outfits = kit_module("outfits")
    # 骨の無い素体では state() がシーンを返すので、衣装の処理を飛ばす
    full = hasattr(arm, "type") and arm.type == "ARMATURE"
    for key in _built("outfit_") if full else ():
        _show_outfit(arm, outfits, key)
    # インナーは骨の有無に関係なく表示を決める
    inner = bpy.data.collections.get(INNER)
    if not inner:
        return
    _show_inner(arm, inner)
    if outfits and full:
        outfits.update_cover()
    if full:
        # 靴の有無や種類で底の高さが変わるので、最後に合わせる
        kit_module("grounding").apply()      # 選んだ靴の底を床に着ける


# {
#   "責務": {"_show_outfit": "衣装1つ分の部品の表示を決める"},
#   "処理": ["着ている枠で使うかを調べる", "部品ごとに枠の選択・付け外し・丈 0 を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "outfits": "outfits モジュール", "key": "衣装キー"},
#   "戻り値": []
# }
def _show_outfit(arm, outfits, key):
    coll = bpy.data.collections["outfit_" + key]
    # どの枠にも使われない衣装は、コレクションごと隠す
    used = any(worn(arm, s) and pick(arm, s) == key for s in SLOTS)
    _set_hidden(coll, not used)
    no_skirt = outfits.get_skirt(key).get("length") == 0          # 丈 0 はスカートなし
    for o in coll.objects:
        slot = slot_of(o)
        # コレクションが表示中でも、部品ごとに選んだ枠と付け外しを確かめる
        show = worn(arm, slot) and pick(arm, slot) == key
        # 重ね履きは、選んだ衣装の下の部分を「下」の服とは別に足して見せる
        show |= slot == "bottom" and worn(arm, "under") and pick(arm, "under") == key
        hide = not show or bool(o.get("du_off"))
        hide |= no_skirt and o.get("part") in ("skirt", "hem", "hemline", "lining")
        o.hide_viewport = o.hide_render = hide


# {
#   "責務": {"_show_inner": "インナーの表示を決める"},
#   "処理": ["枠ごとの品を集め、消えていれば default に戻す", "選ばれた品だけを表示する"],
#   "引数": {"arm": "対象のアーマチュアかシーン", "inner": "インナーのコレクション"},
#   "戻り値": []
# }
def _show_inner(arm, inner):
    _set_hidden(inner, False)
    chosen = set()
    # 2 枠は必ず何かを表示し、未着用にはしない
    for slot in INNER_SLOTS:
        objs = inner_objects(slot, arm["du_inner"][slot])
        if not objs:                                   # 中身が消えていたら今の下着に戻す
            arm["du_inner"] = {**dict(arm["du_inner"]), slot: "default"}
            objs = inner_objects(slot, "default")
        # 上下で選ばれた品をまとめて、それ以外を隠す
        chosen |= set(objs)
    for o in inner.objects:
        o.hide_viewport = o.hide_render = o not in chosen
    # 以前の作りで保存した素体は下着にドロワーズがある。今は服の側で作るので隠す
    for o in inner.objects:
        if o.name.startswith("drawers"):
            o.hide_viewport = o.hide_render = True

# {
#   "責務": {"set_outfit": "枠の服を指定の衣装にして着る"},
#   "処理": ["衣装を必要なら作る", "選択と着用を記録する", "表示と服の色を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "slot": "枠名。省くと全枠"},
#   "戻り値": []
# }
def set_outfit(arm, key, slot=None):
    """slot の服を衣装 key のものにして着る。slot を省くと全部の枠を key にする。"""
    # 衣装を作ってから、枠の選択と着用をまとめて書き換える
    ensure_outfit(arm, key)
    # まとめて着替える時は重ね履きを変えない (付け外しは本人が選ぶ)
    slots = [slot] if slot else [s for s in SLOTS if s != "under"]
    arm["du_pick"] = {**dict(arm["du_pick"]), **{s: key for s in slots}}
    arm["du_on"] = {**dict(arm["du_on"]), **{s: True for s in slots}}
    apply_visibility(arm)
    set_color("outfit", *get_color("outfit"))


# {
#   "責務": {"wear": "枠の着脱を切り替える"},
#   "処理": ["du_on を更新して表示に反映する"],
#   "引数": {"arm": "対象のアーマチュア", "slot": "枠名", "on": "着るなら True"},
#   "戻り値": []
# }
def wear(arm, slot, on):
    # カスタムプロパティは辞書ごと入れ直して更新する
    # まだ作っていない衣装を重ねる時は、先に作る
    if on and slot == "under":
        ensure_outfit(arm, pick(arm, slot))
    arm["du_on"] = {**dict(arm["du_on"]), slot: bool(on)}
    apply_visibility(arm)


# ---------------------------------------------------------------- インナー枠
# {
#   "責務": {"inner_objects": "インナー枠の品を構成するオブジェクトを返す"},
#   "処理": ["default は元の下着の名前、他は inner_<枠>_<品>_ の名前で絞る"],
#   "引数": {"slot": "枠名 (upper / lower)", "item": "品のキー"},
#   "戻り値": {"objects": "該当メッシュの一覧"}
# }
def inner_objects(slot, item):
    inner = bpy.data.collections.get(INNER)
    if not inner:
        return []
    if item == "default":
        # default は素体に元からある下着。上はブラ、下はショーツ
        heads = ("bra",) if slot == "upper" else ("panties",)
    else:
        # 差し替え品は add_inner や _create_inner が付けた接頭辞で見分ける
        heads = (f"inner_{slot}_{item}_",)
    return [o for o in inner.objects if o.type == "MESH" and o.name.startswith(heads)]


# {
#   "責務": {"inner_catalog": "インナー枠に入れられる品の一覧を作る"},
#   "処理": ["型の定義と利用者が入れた品を集める", "未準備なら実物がある品だけにする", "準備済みなら衣装の身頃やズボンも加える"],
#   "引数": {"slot": "枠名 (upper / lower)"},
#   "戻り値": {"out": "品のキーと表示名の辞書"}
# }
def inner_catalog(slot):
    """枠に入れられる品。覆う形の型と、作成済みの衣装の上 (身頃) / ズボン。スカートは覆う形でないので除く。"""
    out = {k: v[0] for k, v in INNER_ITEMS[slot].items()}
    # 利用者が足した品は定義に無いので、名前から拾う
    _add_user_inner(slot, out)
    if not _ready():                                       # 型は素体の骨が要るので、今ある物だけ
        # 準備前は作れないので、実物がある品だけを出す
        return {k: v for k, v in out.items() if inner_objects(slot, k)} or {"default": "未設定"}
    _add_outfit_inner(slot, out)
    return out


# {
#   "責務": {"_add_user_inner": "利用者が入れた品を一覧に足す"},
#   "処理": ["inner_<枠>_u- で始まる名前から品を取り出す"],
#   "引数": {"slot": "枠名", "out": "一覧の辞書 (書き足す)"},
#   "戻り値": []
# }
def _add_user_inner(slot, out):
    inner = bpy.data.collections.get(INNER)
    for o in inner.objects if inner else ():               # 利用者が入れた品
        if o.name.startswith(f"inner_{slot}_u-"):
            # 名前は inner_<枠>_u-<元の名前>_<番号>。表示名では "u-" を外す
            item = o.name.split("_")[2]
            out[item] = item[2:]


# {
#   "責務": {"_add_outfit_inner": "衣装の身頃やズボンを一覧に足す"},
#   "処理": ["該当部品を持つ衣装を加える"],
#   "引数": {"slot": "枠名", "out": "一覧の辞書 (書き足す)"},
#   "戻り値": []
# }
def _add_outfit_inner(slot, out):
    names = catalog("outfit_")
    for key in _built("outfit_"):
        c = bpy.data.collections["outfit_" + key]
        parts = {o.get("part") for o in c.objects}
        # 上の枠には身頃、下の枠には左右の脚 (ズボン) を持つ衣装だけを出す
        if parts & ({"body"} if slot == "upper" else {"leg_R", "leg_L"}):
            out["o-" + key] = names.get(key, key) + (" の上" if slot == "upper" else " のズボン")


# {
#   "責務": {"add_inner": "利用者のメッシュをインナー枠に入れる"},
#   "処理": ["名前を付け替えてインナーコレクションへ移す", "体型に追従するよう登録する", "その品を選んで表示する"],
#   "引数": {"slot": "枠名", "objs": "入れるメッシュの一覧"},
#   "戻り値": []
# }
def add_inner(slot, objs):
    """利用者のメッシュ (覆う形の服) をインナー枠に入れる。"""
    coll = _collection(INNER, bpy.context.scene.collection)
    # "_" は名前の区切りに使うので、元の名前の "_" は "-" に置き換える
    name = objs[0].name.replace("_", "-")
    for i, o in enumerate(objs):
        o.name = f"inner_{slot}_u-{name}_{i}"
        _move(o, coll)
    arm = state()
    _attach(objs)
    # 追加した品をすぐ着せる
    arm["du_inner"] = {**dict(arm["du_inner"]), slot: f"u-{name}"}
    apply_visibility(arm)


# {
#   "責務": {"_default_size": "体型が元のままか調べる"},
#   "処理": ["今の体型と既定値を比べる"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"same": "元の体型なら True"}
# }
def _default_size(arm):
    # 浮動小数の誤差を許して、全項目が既定値かを見る
    d = vb().default_params(arm)
    return all(abs(vb().params(arm)[k] - d[k]) < 1e-4 for k in d)


# {
#   "責務": {"_check_size": "体型を変えたままの部品追加を拒む"},
#   "処理": ["準備済みで体型が元と違えば ValueError"],
#   "引数": {},
#   "戻り値": []
# }
def _check_size():
    """体型を変えたまま部品を足すと追従先がずれるので、元の体型のときだけ受け付ける。"""
    # 準備前の素体はずれる追従先が無いので通す
    if _ready() and not _default_size(_ready()):
        raise ValueError("先に「サイズ調整」を元に戻してから追加してください")


# {
#   "責務": {"_attach": "足した部品を体型変更に追従させる"},
#   "処理": ["骨で変形する部品は元の形を記録する", "残りは bind_all で登録する"],
#   "引数": {"objs": "足したオブジェクトの一覧"},
#   "戻り値": []
# }
def _attach(objs):
    """足した部品を、体型を変えても付いてくるようにする (骨の無い素体では何もしない)。"""
    arm = _ready()
    if not arm:
        return
    for o in objs:
        if _has_arm(o, arm):
            # アーマチュアで変形する服は元の形を記録し、そうでない部品は bind_all が追従登録する
            _remember_obj(vb(), o)
    vb()._cache.clear()
    bind_all(arm)


# {
#   "責務": {"set_inner": "インナー枠の品を差し替える"},
#   "処理": ["入らない品は拒む", "未作成なら作る", "選択を記録して表示する"],
#   "引数": {"arm": "対象のアーマチュア (汎用の素体ではシーン)", "slot": "枠名", "item": "品のキー"},
#   "戻り値": []
# }
def set_inner(arm, slot, item):
    if item not in inner_catalog(slot):
        raise ValueError("その品はインナー枠に入りません")
    # まだ作っていない品はここで作る
    if not inner_objects(slot, item):
        if not _ready():
            raise ValueError("この素体では、選んだメッシュを「インナーに入れる」で追加してください")
        _create_inner(arm, slot, item)
        if not inner_objects(slot, item):
            raise ValueError("その品は作れませんでした")
    arm["du_inner"] = {**dict(arm["du_inner"]), slot: item}
    apply_visibility(arm)


# {
#   "責務": {"_create_inner": "インナーの品を元の体型で作る"},
#   "処理": ["衣装の品は複製し、型の品は型から作る"],
#   "引数": {"arm": "対象のアーマチュア", "slot": "枠名", "item": "品のキー"},
#   "戻り値": []
# }
def _create_inner(arm, slot, item):
    coll = bpy.data.collections[INNER]
    prefix = f"inner_{slot}_{item}"          # 作り足す品の名前の接頭辞
    with at_default_size(arm):
        if item.startswith("o-"):
            _copy_outfit_inner(slot, item[2:], coll, prefix)
        else:
            _build_inner(arm, slot, item, coll, prefix)


# {
#   "責務": {"_copy_outfit_inner": "衣装の服をインナーに複製する"},
#   "処理": ["該当枠の服を選んで複製する", "覆い用のマスクを外す"],
#   "引数": {"slot": "枠名", "key": "衣装キー", "coll": "入れ先コレクション", "prefix": "名前の接頭辞"},
#   "戻り値": []
# }
def _copy_outfit_inner(slot, key, coll, prefix):
    src = outfit_root(key)
    i = 0
    for o in list(src.objects):
        # 素体のインナーが服の体型合わせを受けられるよう、元の体型にして作る
        # 飾りと垂れ物を除いた、該当する枠の服だけを複製する
        if o.type != "MESH" or slot_of(o) != ("top" if slot == "upper" else "bottom") \
                or "decor_id" in o or o.vertex_groups.get("outfit_Skirt_hang"):
            continue
        # 元の衣装に影響しないようにメッシュごと複製し、隠し用のマスクは外す
        new = o.copy()
        new.data = o.data.copy()
        new.name = f"{prefix}_{i}"
        mask = new.modifiers.get("cover_mask")
        if mask:
            new.modifiers.remove(mask)
        coll.objects.link(new)
        i += 1


# {
#   "責務": {"_build_inner": "型の関数からインナーを作る"},
#   "処理": ["型の引数で服を作る", "名前を接頭辞にそろえる"],
#   "引数": {"arm": "対象のアーマチュア", "slot": "枠名", "item": "品のキー", "coll": "入れ先コレクション", "prefix": "名前の接頭辞"},
#   "戻り値": []
# }
def _build_inner(arm, slot, item, coll, prefix):
    outfits = kit_module("outfits", True)
    T = kit_module("outfit_templates", True)
    _, func, kw = INNER_ITEMS[slot][item]
    # Fit は品の接頭辞を付けた部品をインナーのコレクションに作る
    f = T.Fit(maker(), arm, bpy.data.objects["Body"], coll, prefix)
    # インナーには襟や前立てを付けず、下は肌に近いゆとりにする
    extra = {"collar": "none", "placket": False} if func == "top" else {"loose": 0.004}
    before = set(coll.objects)
    # 色は白系。ease は肌からの浮き (5mm)
    getattr(T, func)(f, color=(250, 248, 253), ease=0.005, **kw, **extra)
    # inner_objects が見つけられる名前にそろえる
    for i, o in enumerate([o for o in coll.objects if o not in before]):
        if not o.name.startswith(prefix + "_"):
            o.name = f"{prefix}_{i}"


# ---------------------------------------------------------------- 部品の付け外し
# {
#   "責務": {"group_of": "部品が属する付け外しのまとまりを判定する"},
#   "処理": ["飾りは対象外", "髪飾りとリボンは名前で判定する", "靴下と靴は対象外、他は part の先頭で判定する"],
#   "引数": {"o": "衣装の部品オブジェクト"},
#   "戻り値": {"group": "GROUPS のキー。枠で外すものは None"}
# }
def group_of(o):
    """衣装の部品がどの付け外しのまとまりか。身頃・スカート・靴などは枠のチェックで外すので None。"""
    n = o.name
    # 飾りは付け外しのまとまりに含めない
    if "decor_id" in o:
        return None
    if n.startswith(("headdress", "headband")):
        return "headdress"
    if n.startswith(("neck_bow", "back_bow")):
        return "ribbon"
    if slot_of(o) in ("socks", "shoes"):
        return None
    # "skirt_front" のような部品名は、最初の語をまとまり名にする
    base = o.get("part", "other").split("_")[0]
    return base if base in GROUPS else None


# {
#   "責務": {"shown_objects": "今着ている枠の部品を列挙する"},
#   "処理": ["着ている枠ごとに選んだ衣装の該当部品を集める"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"out": "部品の一覧 (付け外しで隠した物も含む)"}
# }
def shown_objects(arm):
    """今選んでいる枠の部品 (付け外しで隠した物も含む)。"""
    out = []
    for slot in SLOTS:
        c = outfit_root(pick(arm, slot))
        # 別の枠の部品は、その枠で別の衣装を選んでいるかもしれないので除く
        if c and worn(arm, slot):
            out += [o for o in c.objects if slot_of(o) == slot]
    return out


# {
#   "責務": {"groups": "今の服にある部品のまとまりを返す"},
#   "処理": ["部品のまとまりを集めて GROUPS の順に並べる"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"groups": "まとまりキーの一覧"}
# }
def groups(arm):
    # 表示順は設定の GROUPS に合わせる
    found = {group_of(o) for o in shown_objects(arm)}
    return [g for g in GROUPS if g in found]


# {
#   "責務": {"toggle_group": "部品のまとまりをまとめて付け外しする"},
#   "処理": ["全部外れていれば着け、それ以外は外す", "表示に反映する"],
#   "引数": {"arm": "対象のアーマチュア", "group": "まとまりキー"},
#   "戻り値": []
# }
def toggle_group(arm, group):
    objs = [o for o in shown_objects(arm) if group_of(o) == group]
    # 全部が外れていれば付け、1 つでも付いていれば全部外す
    off = not all(o.get("du_off") for o in objs)
    for o in objs:
        o["du_off"] = off
    apply_visibility(arm)


# {
#   "責務": {"reset_parts": "付け外しを元に戻す"},
#   "処理": ["小物コレクションを表示し、衣装の du_off を消す", "準備済みなら表示に反映する"],
#   "引数": {},
#   "戻り値": []
# }
def reset_parts():
    for c in bpy.data.collections:
        if c.name.startswith("du_"):
            # "du_" で始まるのは小物のコレクション
            _set_hidden(c, False)
        if c.name.startswith("outfit_"):
            for o in c.objects:
                o.pop("du_off", None)
    if _ready():
        apply_visibility(_ready())


# ---------------------------------------------------------------- 追加の部品 (素体の種類を問わない)
# {
#   "責務": {"parts_collections": "追加部品のコレクションを列挙する"},
#   "処理": ["parts_ で始まるものを集める"],
#   "引数": {},
#   "戻り値": {"collections": "コレクションの一覧"}
# }
def parts_collections():
    # 名前の接頭辞で、利用者が足した部品を見分ける
    return [c for c in bpy.data.collections if c.name.startswith("parts_")]


# {
#   "責務": {"add_part": "メッシュを付け外しできる部品にする"},
#   "処理": ["先頭の名前で parts_ コレクションを作り移す", "体型に追従するよう登録する"],
#   "引数": {"objs": "部品にするメッシュの一覧"},
#   "戻り値": []
# }
def add_part(objs):
    """選んだメッシュを付け外しできる部品にする。"""
    # 1 番目に選んだ物の名前を部品名にする
    c = _collection("parts_" + objs[0].name, bpy.context.scene.collection)
    for o in objs:
        _move(o, c)
    _attach(objs)


# {
#   "責務": {"toggle_part": "追加部品の表示を切り替える"},
#   "処理": ["今の非表示状態を反転する"],
#   "引数": {"name": "コレクション名"},
#   "戻り値": []
# }
def toggle_part(name):
    # 今の表示状態を反転する
    c = bpy.data.collections[name]
    _set_hidden(c, not c.hide_render)


# {
#   "責務": {"add_accessory": "リボンかハートの小物を足す"},
#   "処理": ["材質を作る", "3D カーソルの位置に形を作る", "増えたオブジェクトを部品にする"],
#   "引数": {"kind": "heart ならハート、他はリボン", "size": "大きさ m", "rgb": "色 (0〜255)"},
#   "戻り値": []
# }
def add_accessory(kind, size, rgb):
    """リボンかハートを 3D カーソルの位置に足す。"""
    V = maker()
    V.MATS.clear()
    # 消えた材質を使い回さないよう、キャッシュを空にする
    m = V.toon(f"parts_{kind}", color=V.lin(rgb), shadow=(0.68, 0.58, 0.84))
    before = set(bpy.data.objects)
    # 第 3 引数は飾りの面の法線。視点に関係なくワールドの Y 軸に沿って置く
    at = Vector(bpy.context.scene.cursor.location)
    if kind == "heart":
        V.heart("acc_heart", at, Vector((0, 1, 0)), size, m)
    else:
        V.bow("acc_bow", at, Vector((0, 1, 0)), size, m)
    # 増えたオブジェクトを名前順にして部品として登録する
    add_part(sorted(set(bpy.data.objects) - before, key=lambda o: o.name))


# {
#   "責務": {"paint_objects": "選んだメッシュに色と柄を付ける"},
#   "処理": ["柄の画像と材質を作る", "メッシュごとに UV を作り材質を差し替える"],
#   "引数": {"objs": "塗るメッシュの一覧", "spec": "色・柄・大きさ cm・画像の指定"},
#   "戻り値": []
# }
def paint_objects(objs, **spec):
    """選んだメッシュに色と柄を付ける (柄は縦軸まわりに貼る。大きさは実寸 cm)。"""
    V, D = maker(), kit_module("outfit_decor", True)
    # 画面は cm、内部は m
    scale = spec["scale"] / 100
    img = D._tile(spec["pattern"], spec["color"], spec["color2"], spec.get("image"))
    m = V.toon("parts_" + img.name, img, shadow=(0.68, 0.58, 0.84))
    for o in objs:
        _wrap_uv(o, scale)
        _replace_material(o, m)


# {
#   "責務": {"_wrap_uv": "縦軸まわりの UV を実寸の繰り返しで作る"},
#   "処理": ["頂点の角度を求める", "一周の繰り返し回数を決める", "面ごとに UV を書く"],
#   "引数": {"o": "対象オブジェクト", "scale": "柄の一辺の長さ m"},
#   "戻り値": []
# }
def _wrap_uv(o, scale):
    me = o.data
    # co: 頂点座標、c: 中心、a: 縦軸まわりの角度
    co = vb()._coords(me.vertices, len(me.vertices)).astype(float)
    c = co.mean(0)
    a = np.arctan2(co[:, 0] - c[0], co[:, 1] - c[1])
    # 一周で柄を繰り返す回数 (継ぎ目が合うよう整数にする)
    turns = max(1, round(2 * np.pi * float(np.median(np.hypot(*(co - c)[:, :2].T))) / scale))
    uv = me.uv_layers.get("outfit_uv") or me.uv_layers.new(name="outfit_uv")
    me.uv_layers.active = uv
    uv.active_render = True
    for p in me.polygons:
        ids = [me.loops[i].vertex_index for i in p.loop_indices]
        us = [a[i] / (2 * np.pi) * turns for i in ids]
        if max(us) - min(us) > turns / 2:          # 継ぎ目をまたぐ面は U をずらして潰れを防ぐ
            us = [u + turns if u < 0 else u for u in us]
        for li, i, u in zip(p.loop_indices, ids, us):
            uv.data[li].uv = (u, co[i, 2] / scale)


# {
#   "責務": {"_replace_material": "輪郭線を外して材質を差し替える"},
#   "処理": ["outline モディファイアを消す", "全面を新しい材質にする"],
#   "引数": {"o": "対象オブジェクト", "m": "新しい材質"},
#   "戻り値": []
# }
def _replace_material(o, m):
    me = o.data
    mod = o.modifiers.get("outline")
    # 輪郭線は元の材質に合わせた物なので、外してから貼り替える
    if mod:
        o.modifiers.remove(mod)
    me.materials.clear()
    me.materials.append(m)
    for p in me.polygons:
        p.material_index = 0


# ---------------------------------------------------------------- 服を作る (色・柄・飾り・丈)
# {
#   "責務": {"edit_key": "服の編集で対象になる衣装キーを返す"},
#   "処理": ["枠で選んでいるキーを返す"],
#   "引数": {"arm": "対象のアーマチュア", "slot": "枠名"},
#   "戻り値": {"key": "衣装キー"}
# }
def edit_key(arm, slot):
    # 編集の対象は、指定した枠で選んでいる衣装
    return pick(arm, slot)


# {
#   "責務": {"parts_of": "衣装の編集できる部品一覧を返す"},
#   "処理": ["outfits から一覧を取る", "枠指定があれば、その枠にある部品だけに絞る"],
#   "引数": {"key": "衣装キー", "slot": "枠名。省略可"},
#   "戻り値": {"parts": "部品の辞書"}
# }
def parts_of(key, slot=None):
    parts = kit_module("outfits", True).list_parts(key)
    if slot:
        # 選んだ枠に実物がある部品だけに絞る
        have = {o.get("part") for o in outfit_root(key).objects if o.type == "MESH" and slot_of(o) == slot}
        parts = {k: v for k, v in parts.items() if k in have}
    return parts


# {
#   "責務": {"set_pattern": "衣装の部品に色と柄を設定する"},
#   "処理": ["元の体型で set_part する", "表示と色を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "part": "部品キー", "spec": "色と柄の指定"},
#   "戻り値": []
# }
def set_pattern(arm, key, part, **spec):
    # 布を作り直すので元の体型で行い、色の微調整は新しい材質に掛け直す
    with at_default_size(arm):
        kit_module("outfits", True).set_part(key, outfit_ctx(arm), part, **spec)
    apply_visibility(arm)
    set_color("outfit", *get_color("outfit"))


# {
#   "責務": {"add_decor": "衣装に飾りを足す"},
#   "処理": ["元の体型で飾りを作る", "表示に反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "spec": "飾りの指定"},
#   "戻り値": {"did": "飾りの ID"}
# }
def add_decor(arm, key, spec):
    # 飾りは元の体型で置き、追従は後から掛ける
    with at_default_size(arm):
        did = kit_module("outfits", True).add_decor(key, outfit_ctx(arm), spec)
    apply_visibility(arm)
    return did


# {
#   "責務": {"remove_decor": "衣装の飾りを消す"},
#   "処理": ["元の体型で削除して表示に反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "did": "飾りの ID"},
#   "戻り値": {"r": "outfits.remove_decor の戻り値"}
# }
def remove_decor(arm, key, did):
    # 飾りを消したあと、選択どおりの表示に戻す
    r = kit_module("outfits", True).remove_decor(key, outfit_ctx(arm), did)
    apply_visibility(arm)
    return r


# {
#   "責務": {"set_skirt": "スカートの丈・広がり・厚みを変える"},
#   "処理": ["元の体型で作り直す", "表示と色を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "values": "変える項目と値"},
#   "戻り値": {"ok": "outfits.set_skirt の戻り値"}
# }
def set_skirt(arm, key, **values):
    """スカートの丈 (0=なし 〜 1=床)・裾の広がり・厚み。指定しない項目はそのまま。"""
    # スカートを作り直すので元の体型で行い、色の微調整を掛け直す
    with at_default_size(arm):
        ok = kit_module("outfits", True).set_skirt(key, outfit_ctx(arm), **values)
    apply_visibility(arm)
    set_color("outfit", *get_color("outfit"))
    return ok


# {
#   "責務": {"set_lining": "衣装のスカートの裏地を付け外しする"},
#   "処理": ["状態をコレクションに記録する", "外すときは消し、付けるときは元の体型で作る", "表示と色を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "on": "付けるなら True"},
#   "戻り値": []
# }
def set_lining(arm, key, on):
    coll = outfit_root(key)
    coll["du_lining"] = bool(on)
    with at_default_size(arm):          # 付ける場合は出るときの _sync_linings が作る
        # 外すときはここで消す
        if not on:
            kit_module("lining", True).remove_lining(coll)
    apply_visibility(arm)
    set_color("outfit", *get_color("outfit"))


# ===== 「服を作る」のコード生成と保存 =====

# {
#   "責務": {"template_code": "「服を作る」の指定から衣装定義のソースを作る"},
#   "処理": ["見出しを書く", "上・下・靴下・靴の呼び出し行を足す"],
#   "引数": {"c": "服の指定の辞書"},
#   "戻り値": {"code": "templates の .py の中身"}
# }
def template_code(c):
    """「服を作る」の指定 (dict) から templates/*.py の中身を作る。"""
    L = ['"""GUI の「服を作る」で保存した服。数値と色は自由に直してよい。"""',
         # 生成するのは build(f) を持つ Python ファイル。SPEC を残して、GUI で作った服と分かるようにする
         "import outfit_templates as T", "",
         f"NAME = {c['name']!r}", f"SPEC = {c!r}", "", "",
         "def build(f):"]
    L += _top_code(c) + _bottom_code(c) + _socks_code(c) + _shoes_code(c)
    return "\n".join(L) + "\n"


# {
#   "責務": {"_rgb_int": "色の成分を整数の組にする"},
#   "処理": ["各成分を int にする"],
#   "引数": {"v": "色の並び"},
#   "戻り値": {"rgb": "整数の組"}
# }
def _rgb_int(v):
    # JSON や画面の値を、整数の組にそろえる
    return tuple(int(x) for x in v)


# {
#   "責務": {"_top_code": "上の服を作る行を返す"},
#   "処理": ["シャツかワンピースかで型の呼び出しを選ぶ"],
#   "引数": {"c": "服の指定の辞書"},
#   "戻り値": {"lines": "行の一覧"}
# }
def _top_code(c):
    if c["top"] == "shirt":
        # 色は整数の組にして、生成するファイルに読みやすく書く
        return [f"    T.top(f, color={_rgb_int(c['color'])}, hem_z={c['top_hem']:.3f}, sleeve={c['sleeve']:.2f}, "
                f"collar={c['collar']!r}, frill={c['frill']})"]
    if c["top"] == "dress" and c["length"] == 0:          # 丈 0 のワンピースは上だけ
        return [f"    T.top(f, color={_rgb_int(c['color'])}, sleeve={c['sleeve']:.2f}, collar={c['collar']!r})"]
    if c["top"] == "dress":
        return [f"    T.dress(f, color={_rgb_int(c['color'])}, length={c['length']:.3f}, sleeve={c['sleeve']:.2f}, "
                f"flare={c['flare']:.3f}, pleats={c['pleats']}, collar={c['collar']!r}, frill={c['frill']})"]
    return []


# {
#   "責務": {"_bottom_code": "下の服を作る行を返す"},
#   "処理": ["ワンピース以外でスカートかズボンの呼び出しを選ぶ"],
#   "引数": {"c": "服の指定の辞書"},
#   "戻り値": {"lines": "行の一覧"}
# }
def _bottom_code(c):
    # ワンピースは下を持たない。丈 0 はスカートなし
    if c["top"] != "dress" and c["bottom"] == "skirt" and c["length"] > 0:
        return [f"    T.skirt(f, color={_rgb_int(c['color2'])}, length={c['length']:.3f}, flare={c['flare']:.3f}, "
                f"pleats={c['pleats']})"]
    if c["top"] != "dress" and c["bottom"] == "pants":
        return [f"    T.pants(f, color={_rgb_int(c['color2'])}, ankle_z={c['ankle']:.3f})"]
    return []


# {
#   "責務": {"_socks_code": "靴下を作る行を返す"},
#   "処理": ["靴下ありなら呼び出し行を作る"],
#   "引数": {"c": "服の指定の辞書"},
#   "戻り値": {"lines": "行の一覧"}
# }
def _socks_code(c):
    # 靴下なしなら、呼び出しの行を出さない
    if c["socks"]:
        return [f"    T.socks(f, color={_rgb_int(c['socks_color'])}, top_z={c['socks_top']:.3f})"]
    return []


# {
#   "責務": {"_shoes_code": "靴を作る行を返す"},
#   "処理": ["靴ありなら呼び出し行を作る"],
#   "引数": {"c": "服の指定の辞書"},
#   "戻り値": {"lines": "行の一覧"}
# }
def _shoes_code(c):
    # "none" は靴なし
    if c["shoes"] != "none":
        return [f"    T.shoes(f, color={_rgb_int(c['shoes_color'])}, style={c['shoes']!r})"]
    return []


# {
#   "責務": {"make_outfit": "指定の服を保存して作り、着せる"},
#   "処理": ["指定を検査して保存する", "作り直して着る", "以前の柄と飾りを付け直す"],
#   "引数": {"arm": "対象のアーマチュア", "key": "保存名", "choice": "服の指定の辞書"},
#   "戻り値": []
# }
def make_outfit(arm, key, choice):
    """服の指定を templates/<key>.py に保存して作る。同じキーは作り直し、付けた柄と飾りは引き継ぐ。"""
    _check_outfit_choice(key, choice)
    _save_template(key, choice)
    # 作り直し前の柄と飾りを控える
    old = bpy.data.collections.get("outfit_" + key)
    parts = json.loads(old.get("parts", "{}")) if old else {}
    decor = json.loads(old.get("decor", "{}")) if old else {}
    # 同じキーは定義が変わっているので、必ず作り直す
    ensure_outfit(arm, key, rebuild=True)
    set_outfit(arm, key)
    _restore_style(arm, key, parts, decor)


# {
#   "責務": {"_check_outfit_choice": "保存名と服の組み合わせを検査する"},
#   "処理": ["不正なら ValueError"],
#   "引数": {"key": "保存名", "choice": "服の指定の辞書"},
#   "戻り値": []
# }
def _check_outfit_choice(key, choice):
    if not key.isidentifier() or not key.isascii():
        raise ValueError("保存名は半角英数字と _ にしてください")
    # GUI で保存した服 (SPEC を持つ) は作り直せるが、手で書いた衣装は上書きしない
    path = os.path.join(kit_module("outfits", True).ROOT, "templates", key + ".py")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            if "\nSPEC = " not in f.read():
                raise ValueError("手で書いた衣装と同じ名前は使えません")
    # ワンピース以外は、上下がそろわないと服にならない
    if choice["top"] != "dress" and (choice["top"] == "none" or choice["bottom"] == "none"):
        raise ValueError("上下の両方 (またはワンピース) を選んでください")


# {
#   "責務": {"_save_template": "服の定義ファイルを保存して読み直す"},
#   "処理": ["templates/<key>.py を書く", "outfits を更新する"],
#   "引数": {"key": "保存名", "choice": "服の指定の辞書"},
#   "戻り値": []
# }
def _save_template(key, choice):
    outfits = kit_module("outfits", True)
    d = os.path.join(outfits.ROOT, "templates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, key + ".py"), "w", encoding="utf-8") as f:
        # 保存しただけでは一覧に出ないので、定義を読み直す
        f.write(template_code(choice))
    outfits.refresh()


# {
#   "責務": {"_restore_style": "作り直した服に柄と飾りを戻す"},
#   "処理": ["部品ごとの柄を設定する", "飾りを足す (置けないものは捨てる)"],
#   "引数": {"arm": "対象のアーマチュア", "key": "衣装キー", "parts": "部品ごとの柄", "decor": "飾りの指定"},
#   "戻り値": []
# }
def _restore_style(arm, key, parts, decor):
    for part, spec in parts.items():
        # 作り直しで消えた柄と飾りを付け直す
        set_pattern(arm, key, part, **spec)
    for spec in decor.values():
        try:
            add_decor(arm, key, spec)
        except ValueError:
            pass                        # 丈を変えて置く場所が無くなった飾りは捨てる


# ---------------------------------------------------------------- 部位の長さと高さ
# {
#   "責務": {"adjust_targets": "着ている衣装のうち、その部位を持つコレクションを返す"},
#   "処理": ["枠ごとに選んだ衣装を見て、その枠に部位があるものを集める"],
#   "引数": {"arm": "対象のアーマチュア", "group": "部位名"},
#   "戻り値": {"colls": "衣装コレクションの一覧"}
# }
def adjust_targets(arm, group):
    ga = kit_module("garment_adjust", True)
    out = []
    for slot in SLOTS:
        coll = outfit_root(pick(arm, slot)) if worn(arm, slot) else None
        # 同じ衣装を複数の枠で選んでいても 1 回だけ入れる
        if coll and coll not in out and any(
                ga.group_of(o.get("part", "other")) == group and slot_of(o) == slot
                for o in coll.objects if o.type == "MESH"):
            out.append(coll)
    return out


# {
#   "責務": {"get_adjust": "部位の長さか高さの今の指定 (cm) を返す"},
#   "処理": ["指定があれば返す", "無ければ長さは作った時の実寸、高さは 0"],
#   "引数": {"arm": "対象のアーマチュア", "group": "部位名", "name": "length か height"},
#   "戻り値": {"value": "cm"}
# }
def get_adjust(arm, group, name):
    ga = kit_module("garment_adjust", True)
    for coll in adjust_targets(arm, group):
        v = ga.values(coll).get(group, {}).get(name)
        # 未設定の長さは今の実寸を、高さはずれ 0 を表示する
        if v is None:
            v = ga.measure(arm, coll, group, natural=True) if name == "length" else 0.0
        return float(v or 0.0)
    return 0.0


# {
#   "責務": {"set_adjust": "着ている衣装の部位の長さか高さを変える"},
#   "処理": ["指定を記録して形を合わせ直す", "覆いを更新する"],
#   "引数": {"arm": "対象のアーマチュア", "group": "部位名", "length": "布の長さ cm", "height": "上下の移動 cm"},
#   "戻り値": []
# }
def set_adjust(arm, group, length=None, height=None):
    # 複数の衣装に同じ部位があれば全部に掛け、覆いを更新する
    ga = kit_module("garment_adjust", True)
    for coll in adjust_targets(arm, group):
        ga.set_values(arm, coll, group, length, height)
    update_cover()


# {
#   "責務": {"reset_adjust": "着ている衣装の長さと高さを作った時に戻す"},
#   "処理": ["指定を消して合わせ直す", "覆いを更新する"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def reset_adjust(arm):
    ga = kit_module("garment_adjust", True)
    colls = [c for c in (outfit_root(pick(arm, s)) for s in SLOTS) if c]
    for coll in colls:
        # 調整を消してから当て直して、元の形に戻す
        ga.clear(coll)
    ga.fit(arm, colls)
    update_cover()


# ---------------------------------------------------------------- 髪型
# {
#   "責務": {"_remove_hair": "作成済みの髪型を削除する"},
#   "処理": ["オブジェクトと、使われなくなったメッシュと材質を消す"],
#   "引数": {"mh": "maid_hair モジュール (未使用)", "key": "髪型キー"},
#   "戻り値": []
# }
def _remove_hair(mh, key):
    c = bpy.data.collections.get("hair_" + key)
    for o in list(c.objects) if c else []:
        me = o.data
        # 材質を先に控えてからオブジェクトを消し、使われなくなったデータも消して溜まらないようにする
        mats = [m for m in me.materials if m]
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
        for m in mats:
            if m.users == 0:
                bpy.data.materials.remove(m)


# {
#   "責務": {"head_catalog": "選べる頭の一覧を返す"},
#   "処理": ["元の頭に head_swap の一覧を足す"],
#   "引数": {},
#   "戻り値": {"heads": "キーと表示名の辞書"}
# }
def head_catalog():
    # 先頭に「元の頭」を足して、付け替えられる頭を並べる
    return {ORIGINAL_HEAD: "元の頭", **kit_module("head_swap", True).catalog()}


# {
#   "責務": {"current_head": "今の頭のキーを返す"},
#   "処理": ["記録を読む。無ければ元の頭"],
#   "引数": {"arm": "状態を持つアーマチュア"},
#   "戻り値": {"key": "頭のキー"}
# }
def current_head(arm):
    # 一度も付け替えていなければ元の頭
    return arm.get("du_head", ORIGINAL_HEAD)


# {
#   "責務": {"set_head": "頭を付け替える。元の頭のキーなら元に戻す"},
#   "処理": ["元の体型にして head_swap の swap か restore を呼ぶ", "選択を記録し、衣装の表示と覆いを合わせ直す"],
#   "引数": {"arm": "対象のアーマチュア", "key": "頭のキー"},
#   "戻り値": []
# }
def set_head(arm, key):
    hs = kit_module("head_swap", True)
    # 頭の大きさや位置を合わせるため、元の体型で付け替える
    with at_default_size(arm):
        if key == ORIGINAL_HEAD:
            hs.restore(arm)
        else:
            hs.swap(arm, key)
    arm["du_head"] = key
    # 頭の切り替えは衣装の髪飾りの表示も変えるので、選択どおりに戻す
    # 付け替えた顔にも、同じ口の大きさを反映する
    kit_module("mouth").refresh(arm)
    apply_visibility(arm)


# {
#   "責務": {"_in_head": "付け替えた頭の部品かを返す"},
#   "処理": ["所属コレクション名が head_ で始まるか調べる"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"result": "頭の部品なら True"}
# }
def _in_head(o):
    # 頭の付け替えで作った部品は、コレクション名で見分ける
    return any(c.name.startswith("head_") for c in o.users_collection)


# {
#   "責務": {"set_hair": "髪型・色・長さなどを変えて作り直す"},
#   "処理": ["キャラの髪型に関する分は chara_ui に任せる", "今の設定に変更を重ねて範囲に丸める", "元の体型で古い髪と髪飾りを消して作る", "設定を記録して色の微調整を反映する"],
#   "引数": {"arm": "対象のアーマチュア", "changes": "変える項目と値"},
#   "戻り値": []
# }
def set_hair(arm, **changes):
    """髪型 (key)・色 (color)・長さなどを変える。指定しない項目はそのまま。髪は作り直す。"""
    chara = kit_module("chara_ui")
    if chara and chara.handle_hair(arm, changes):      # キャラの髪型はキャラ側で作る
        return
    mh = hair_module()
    h = dict(arm["du_hair"])
    h.update(changes)
    if h["key"] == "original":
        # 元の髪は作り直せない。前髪か横髪を選んだ時は、形が近いツインテールに切り替える
        if changes.keys() & {"front", "side"}:
            h["key"] = "twintail"
        else:
            with at_default_size(arm):
                _remove_hair_ornaments()
            _show_only("hair_", "original")
            arm["du_hair"] = h
            return
    # 別の髪型を出す時は、元の髪を隠す
    if "original" in _built("hair_"):
        _set_hidden(bpy.data.collections["hair_original"], True)
    # 画面の外から呼ばれても、範囲内の値にする
    for n in HAIR_LABELS:
        h[n] = mh.clamp(n, h[n])
    with at_default_size(arm):
        _remove_hair(mh, h["key"])
        _remove_hair_ornaments()
        _build_hair(arm, h)
        # 作り直した髪飾りを小物のコレクションへ戻す
        _sort_common([o for o in bpy.data.objects if o.name.startswith(("pin_heart", "pin_x"))])
    arm["du_hair"] = h
    set_color("hair", *get_color("hair"))
    if current_head(arm) != ORIGINAL_HEAD:          # 作り直した元の髪をもう一度隠す
        set_head(arm, current_head(arm))


# {
#   "責務": {"_remove_hair_ornaments": "髪飾りを削除する"},
#   "処理": ["pin_heart と pin_x のオブジェクトを消す"],
#   "引数": {},
#   "戻り値": []
# }
def _remove_hair_ornaments():
    for o in list(bpy.data.objects):                    # 髪飾りは作り直されるので先に消す
        if o.name.startswith(("pin_heart", "pin_x")) and not _in_head(o):
            bpy.data.objects.remove(o)


# {
#   "責務": {"_build_hair": "指定の設定で髪を作る"},
#   "処理": ["材質の記録を消す", "maid_hair の set_style を呼ぶ"],
#   "引数": {"arm": "対象のアーマチュア", "h": "髪の設定の辞書"},
#   "戻り値": []
# }
def _build_hair(arm, h):
    mh, V = hair_module(), maker()
    color = None if h["color"] == "lilac" else h["color"]          # 藤色は元の色
    V.MATS.clear()                       # 消えた材質を使い回さない
    mh.set_style(V, arm, h["key"], h["length"], h["volume"], h["spread"], h["bang_length"], color,
                 h.get("front"), h.get("side"))


# ---------------------------------------------------------------- 色と靴下
# {
#   "責務": {"_materials": "オブジェクトが実際に使う材質を集める"},
#   "処理": ["面の材質番号を集め、厚み付けの分も足す", "重複を除いて返す"],
#   "引数": {"objs": "オブジェクトの一覧"},
#   "戻り値": {"materials": "材質の一覧"}
# }
def _materials(objs):
    out = []
    for o in objs:
        if o.type != "MESH":
            continue
        # 面が使っている材質の番号だけを集める
        used = {p.material_index for p in o.data.polygons}
        for m in o.modifiers:
            if m.type == "SOLIDIFY":
                # SOLIDIFY の裏面は、番号をずらした材質を使う
                used |= {i + m.material_offset for i in set(used)}
        out += [s.material for i, s in enumerate(o.material_slots) if i in used and s.material]
    # 順番を保ったまま重複を除く
    return list(dict.fromkeys(out))


# {
#   "責務": {"color_materials": "色の微調整の対象材質を返す"},
#   "処理": ["髪か服のコレクションの材質を集める", "髪では耳の内側とピンクを除く"],
#   "引数": {"target": "hair か outfit"},
#   "戻り値": {"mats": "材質の一覧"}
# }
def color_materials(target):
    objs = []
    for c in bpy.data.collections:
        # 耳は髪と同じ色にするので、髪の対象に含める
        if (c.name.startswith("hair_" if target == "hair" else "outfit_")
                or (target == "hair" and c.name == "du_ears")):
            objs += c.all_objects
    mats = _materials(objs)
    if target == "hair":
        # 耳の内側とピンク色は、髪の色を変えても残す
        mats = [m for m in mats if not m.name.startswith(("ear_in", "pink"))]
    return mats


# {
#   "責務": {"set_color": "髪か服の色あい・鮮やかさ・明るさを変える"},
#   "処理": ["値をシーンに記録する", "材質に HSV ノードを必要なら挿して値を設定する"],
#   "引数": {"target": "hair か outfit", "hue": "色あいのずれ", "sat": "鮮やかさの倍率", "val": "明るさの倍率"},
#   "戻り値": []
# }
def set_color(target, hue=0.0, sat=1.0, val=1.0):
    bpy.context.scene["du_" + target + "_color"] = [hue, sat, val]
    # (0, 1, 1) は色相・彩度・明るさを変えない値
    plain = (hue, sat, val) == (0.0, 1.0, 1.0)
    for m in color_materials(target):
        nt = m.node_tree
        node = nt.nodes.get("du_hsv")
        if not node:
            # 発光シェーダーの色の入力の直前に、色相調整ノードを一度だけ挟む
            em = next((n for n in nt.nodes if n.type == "EMISSION"), None)
            if plain or not em or not em.inputs["Color"].links:
                continue
            src = em.inputs["Color"].links[0].from_socket
            node = nt.nodes.new("ShaderNodeHueSaturation")
            node.name = "du_hsv"
            nt.links.new(src, node.inputs["Color"])
            nt.links.new(node.outputs["Color"], em.inputs["Color"])
        # このノードは色相 0.5 が「変化なし」
        node.inputs["Hue"].default_value = 0.5 + hue
        node.inputs["Saturation"].default_value = sat
        node.inputs["Value"].default_value = val


# {
#   "責務": {"get_color": "記録した色の微調整値を返す"},
#   "処理": ["シーンから読み、無ければ既定値を返す"],
#   "引数": {"target": "hair か outfit"},
#   "戻り値": {"values": "色あい・鮮やかさ・明るさ"}
# }
def get_color(target):
    # 未設定は (0, 1, 1) の「変化なし」
    return list(bpy.context.scene.get("du_" + target + "_color", (0.0, 1.0, 1.0)))


# ---------------------------------------------------------------- UI
_enum_cache = {}                 # Blender は列挙の文字列を保持しないので、こちらで持つ


# {
#   "責務": {"_enum": "動的な項目を持つ列挙プロパティを作る"},
#   "処理": ["項目・取得・設定の関数を定義して EnumProperty にする"],
#   "引数": {"label": "表示名", "ident": "項目キャッシュの識別子", "items_fn": "キーと表示名の辞書を返す関数", "current_fn": "現在のキーを返す関数", "apply_fn": "選択を適用する関数", "holder": "適用先を返す関数。省略時は準備済みアーマチュア"},
#   "戻り値": {"prop": "EnumProperty"}
# }
def _enum(label, ident, items_fn, current_fn, apply_fn, holder=None):
    # {
    #   "責務": {"items": "列挙の項目一覧を作る"},
    #   "処理": ["項目を作ってキャッシュに保持する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"items": "列挙項目の一覧"}
    # }
    def items(self, context):
        # Blender の列挙は (識別子, 名前, 説明, 番号) の組。空だと作れないので "-" を置く
        _enum_cache[ident] = ([(k, v, "", i) for i, (k, v) in enumerate(items_fn().items())]
                              or [("-", "-", "", 0)])
        return _enum_cache[ident]

    # {
    #   "責務": {"get": "現在値の番号を返す"},
    #   "処理": ["現在のキーの位置を探す"],
    #   "引数": {},
    #   "戻り値": {"index": "番号。見つからなければ 0"}
    # }
    def get(self):
        # 欄に表示する番号は、今のキーが一覧の何番目か
        keys, cur = list(items_fn()), current_fn()
        return keys.index(cur) if cur in keys else 0

    # {
    #   "責務": {"set_": "選ばれた項目を適用する"},
    #   "処理": ["番号が範囲内で適用先があれば apply_fn を呼ぶ"],
    #   "引数": {"index": "選んだ番号"},
    #   "戻り値": []
    # }
    def set_(self, index):
        keys = list(items_fn())
        target = holder() if holder else _ready()
        # 一覧が変わって番号が範囲外になることがある
        if index < len(keys) and target:
            apply_fn(target, keys[index])

    # 項目・取得・設定の 3 つの関数を束ねて、列挙の欄にする
    return bpy.props.EnumProperty(name=label, items=items, get=get, set=set_)


# {
#   "責務": {"_size_prop": "体型項目のスライダーを作る"},
#   "処理": ["範囲と取得・設定の関数を持つ FloatProperty を作る"],
#   "引数": {"name": "体型項目名", "label": "表示名"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _size_prop(name, label):
    lo, hi = LIMITS[name]

    # {
    #   "責務": {"get": "体型の現在値を返す"},
    #   "処理": ["準備済みなら値を、無ければ下限を返す"],
    #   "引数": {},
    #   "戻り値": {"value": "現在値"}
    # }
    def get(self):
        a = _ready()
        # 未準備のときは下限を表示しておく
        return float(a["vrb_params"].get(name, 1.0)) if a else lo

    # {
    #   "責務": {"set_": "体型の値を適用する"},
    #   "処理": ["set_size を呼ぶ"],
    #   "引数": {"v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # スライダーを動かすたびに、体型を作り直す
        set_size(_ready(), **{name: v})

    # step は 1/100 単位。身長は cm、他は倍率なので刻みを変える
    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=50 if name == "height" else 1,
                                   precision=1 if name == "height" else 2, get=get, set=set_)


# {
#   "責務": {"_part_names": "前髪か横髪の型の一覧を作る"},
#   "処理": ["おまかせ と parts.json の型の名前を並べる"],
#   "引数": {"kind": "前髪 か 横髪"},
#   "戻り値": {"names": "キー → 表示名"}
# }
def _part_names(kind):
    parts = kit_module("hair_parts", True)
    return {n: n for n in (parts.AUTO, *parts.CFG[kind])}


# {
#   "責務": {"_hair_prop": "髪の調整スライダーを作る"},
#   "処理": ["maid_hair の範囲を使う FloatProperty を作る"],
#   "引数": {"name": "髪の項目名"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _hair_prop(name):
    # 髪の長さなどは、髪を作り直して反映する
    # 髪の上下限は maid_hair の定義に合わせる
    mh = hair_module()
    lo, hi = mh.LIMITS[name]

    # {
    #   "責務": {"get": "髪の現在値を返す"},
    #   "処理": ["準備済みなら値を、無ければ 1.0 を返す"],
    #   "引数": {},
    #   "戻り値": {"value": "現在値"}
    # }
    def get(self):
        # 髪の値はアーマチュアの du_hair に保存されている
        a = _ready()
        return float(a["du_hair"][name]) if a else 1.0

    # {
    #   "責務": {"set_": "髪の値を適用する"},
    #   "処理": ["set_hair を呼ぶ"],
    #   "引数": {"v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # 値を変えると髪を作り直す
        set_hair(_ready(), **{name: v})

    return bpy.props.FloatProperty(name=HAIR_LABELS[name], min=lo, max=hi, step=5, get=get, set=set_)


# {
#   "責務": {"_color_prop": "色の微調整スライダーを作る"},
#   "処理": ["取得・設定の関数を持つ FloatProperty を作る"],
#   "引数": {"target": "hair か outfit", "i": "値の番号 (0=色あい,1=鮮やかさ,2=明るさ)", "label": "表示名", "lo": "下限", "hi": "上限"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _color_prop(target, i, label, lo, hi):
    # {
    #   "責務": {"get": "微調整の現在値を返す"},
    #   "処理": ["記録値の該当番号を読む"],
    #   "引数": {},
    #   "戻り値": {"value": "現在値"}
    # }
    def get(self):
        # 3 つの値のうち自分の番号だけ読む
        return get_color(target)[i]

    # {
    #   "責務": {"set_": "微調整の値を適用する"},
    #   "処理": ["該当番号を書き換えて set_color する"],
    #   "引数": {"v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # 残り 2 つを保ったまま、1 つだけ書き換える
        c = get_color(target)
        c[i] = v
        set_color(target, *c)

    # 3 つの値 (色相・彩度・明るさ) のうち i 番目だけを扱う欄
    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=1, get=get, set=set_)


# {
#   "責務": {"_part_prop": "部品コレクションの表示チェックを作る"},
#   "処理": ["取得・設定の関数を持つ BoolProperty を作る"],
#   "引数": {"coll_name": "コレクション名", "label": "表示名"},
#   "戻り値": {"prop": "BoolProperty"}
# }
def _part_prop(coll_name, label):
    # {
    #   "責務": {"get": "部品が表示中か返す"},
    #   "処理": ["コレクションの有無と非表示状態を見る"],
    #   "引数": {},
    #   "戻り値": {"on": "表示中なら True"}
    # }
    def get(self):
        # 非表示でなければ、付いているとみなす
        c = bpy.data.collections.get(coll_name)
        return bool(c) and not c.hide_render

    # {
    #   "責務": {"set_": "部品の表示を設定する"},
    #   "処理": ["コレクションがあれば表示を切り替える"],
    #   "引数": {"v": "表示するなら True"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # コレクションが消えていたら何もしない
        c = bpy.data.collections.get(coll_name)
        if c:
            _set_hidden(c, not v)

    # チェックの状態はコレクションの表示そのものを使う
    return bpy.props.BoolProperty(name=label, get=get, set=set_)


# {
#   "責務": {"_slot_props": "枠の衣装選択と着用チェックを登録する"},
#   "処理": ["s_<枠> の列挙と w_<枠> のチェックを辞書に入れる"],
#   "引数": {"a": "プロパティ定義の辞書", "slot": "枠名", "label": "表示名"},
#   "戻り値": []
# }
def _slot_props(a, slot, label):
    # {
    #   "責務": {"items_fn": "衣装の一覧を返す"},
    #   "処理": ["catalog を呼ぶ"],
    #   "引数": {},
    #   "戻り値": {"items": "キーと表示名の辞書"}
    # }
    def items_fn():
        # 選択肢は衣装の一覧
        return catalog("outfit_")

    # {
    #   "責務": {"current_fn": "枠の現在の衣装キーを返す"},
    #   "処理": ["準備済みなら選択値、無ければ既定の衣装"],
    #   "引数": {},
    #   "戻り値": {"key": "衣装キー"}
    # }
    def current_fn():
        # 未準備でも欄を描けるように、既定の衣装を返す
        return pick(_ready(), slot) if _ready() else DEFAULT_OUTFIT

    # s_ は衣装の選択、w_ は着るかどうかの欄
    a["s_" + slot] = _enum(label, "s_" + slot, items_fn, current_fn, lambda arm, k: set_outfit(arm, k, slot))
    a["w_" + slot] = bpy.props.BoolProperty(name=label, get=lambda s: bool(_ready()) and worn(_ready(), slot),
                                            set=lambda s, v: wear(_ready(), slot, v))


# {
#   "責務": {"_skirt_prop": "今の下衣のスカート項目スライダーを作る"},
#   "処理": ["取得・設定の関数を持つ FloatProperty を作る"],
#   "引数": {"name": "項目名", "label": "表示名", "lo": "下限", "hi": "上限", "default": "未準備や未指定時の値"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _skirt_prop(name, label, lo, hi, default):
    # {
    #   "責務": {"get": "スカートの現在値を返す"},
    #   "処理": ["下の枠の衣装の設定を読む"],
    #   "引数": {},
    #   "戻り値": {"value": "現在値か既定値"}
    # }
    def get(self):
        # 未準備のときは設定の既定値を表示する
        a = _ready()
        if not a:
            return default
        return float(kit_module("outfits", True).get_skirt(pick(a, "bottom")).get(name, default))

    # {
    #   "責務": {"set_": "スカートの値を適用する"},
    #   "処理": ["下の枠の衣装に set_skirt する"],
    #   "引数": {"v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # 値を変えるとスカートを作り直す
        set_skirt(_ready(), pick(_ready(), "bottom"), **{name: v})

    # 値は衣装ごとに持つので、画面側では保持しない
    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=1, precision=3, get=get, set=set_)


# {
#   "責務": {"_adjust_prop": "部位の長さか高さの入力欄を作る"},
#   "処理": ["取得・設定の関数を持つ FloatProperty を作る"],
#   "引数": {"group": "部位名", "name": "length か height", "label": "表示名"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _adjust_prop(group, name, label):
    # {
    #   "責務": {"get": "部位の今の値を返す"},
    #   "処理": ["get_adjust を呼ぶ"],
    #   "引数": {},
    #   "戻り値": {"value": "cm"}
    # }
    def get(self):
        # 戻り値は cm
        a = _ready()
        return get_adjust(a, group, name) if a else 0.0

    # {
    #   "責務": {"set_": "部位の値を適用する"},
    #   "処理": ["set_adjust を呼ぶ"],
    #   "引数": {"v": "新しい値 (cm)"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # この欄の部位だけに反映する
        set_adjust(_ready(), group, **{name: v})

    lo, hi = ADJUST[name]
    # 上下限は設定の ADJUST から取る
    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=50, precision=1, get=get, set=set_)


# {
#   "責務": {"_adjust_props": "全部位の長さと高さのプロパティを作る"},
#   "処理": ["部位ごとに2つ定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _adjust_props():
    # 部位ごとに、長さ (al_) と高さ (ah_) の 2 欄を作る
    out = {}
    for group, label in ADJUST["groups"].items():
        out["al_" + group] = _adjust_prop(group, "length", label + "の長さ cm")
        out["ah_" + group] = _adjust_prop(group, "height", label + "の高さ cm")
    return out


# {
#   "責務": {"_lining_prop": "今の下衣の「裏地」チェックを作る"},
#   "処理": ["取得・設定の関数を持つ BoolProperty を作る"],
#   "引数": {},
#   "戻り値": {"prop": "BoolProperty"}
# }
def _lining_prop():
    # {
    #   "責務": {"get": "裏地が付いているか返す"},
    #   "処理": ["下の枠の衣装の記録を読む"],
    #   "引数": {},
    #   "戻り値": {"on": "付いていれば True"}
    # }
    def get(self):
        # 下の衣装の記録を表示する
        a = _ready()
        coll = outfit_root(pick(a, "bottom")) if a else None
        return bool(coll and coll.get("du_lining"))

    # {
    #   "責務": {"set_": "裏地の付け外しを反映する"},
    #   "処理": ["下の枠の衣装に set_lining する"],
    #   "引数": {"v": "付けるなら True"},
    #   "戻り値": []
    # }
    def set_(self, v):
        # チェックで裏地を作るか消す
        set_lining(_ready(), pick(_ready(), "bottom"), v)

    # 裏地はスカート側 (下の枠) の衣装に付ける
    return bpy.props.BoolProperty(name="裏地", get=get, set=set_)


# {
#   "責務": {"_static_enum": "値を覚えるだけの列挙プロパティを作る"},
#   "処理": ["項目関数を定義して EnumProperty にする"],
#   "引数": {"label": "表示名", "ident": "項目キャッシュの識別子", "items_fn": "キーと表示名の辞書を返す関数", "kw": "EnumProperty への追加引数"},
#   "戻り値": {"prop": "EnumProperty"}
# }
def _static_enum(label, ident, items_fn, **kw):
    """値を覚えるだけの列挙 (項目は他のファイルの定義から作る)。"""
    # 値を読むだけの欄なので、get と set は付けない
    # 項目は他のモジュールの定義なので、開くたびに作り直す
    # {
    #   "責務": {"items": "列挙の項目一覧を作る"},
    #   "処理": ["項目を作ってキャッシュに保持する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"items": "列挙項目の一覧"}
    # }
    def items(self, context):
        # Blender に渡す文字列は、キャッシュに残して参照を保つ
        _enum_cache[ident] = [(k, v, "") for k, v in items_fn().items()] or [("-", "-", "")]
        return _enum_cache[ident]

    return bpy.props.EnumProperty(name=label, items=items, **kw)


# {
#   "責務": {"_color": "sRGB の色プロパティを作る"},
#   "処理": ["0〜255 の既定値を 0〜1 にして作る"],
#   "引数": {"name": "表示名", "rgb": "既定の色 (0〜255)"},
#   "戻り値": {"prop": "FloatVectorProperty"}
# }
def _color(name, rgb):
    """画面の色 (sRGB) をそのまま持つ。"""
    # 0-255 の色を、画面の欄の 0〜1 に直す
    return bpy.props.FloatVectorProperty(name=name, subtype="COLOR_GAMMA", size=3, min=0, max=1,
                                         default=tuple(v / 255 for v in rgb))


# {
#   "責務": {"_rgb": "0〜1 の色を 0〜255 の整数にする"},
#   "処理": ["各成分を 255 倍して丸める"],
#   "引数": {"v": "0〜1 の色"},
#   "戻り値": {"rgb": "整数の組"}
# }
def _rgb(v):
    # 画面の 0〜1 の色を 0-255 に直す
    return tuple(int(round(x * 255)) for x in v)


# {
#   "責務": {"_edit_parts": "編集対象の枠にある部品一覧を返す"},
#   "処理": ["未準備なら空", "画面の edit_slot の衣装から取る"],
#   "引数": {},
#   "戻り値": {"parts": "部品の辞書"}
# }
def _edit_parts():
    # 編集対象の枠にある部品だけを選べるようにする
    a = _ready()
    if not a:
        return {}
    slot = bpy.context.scene.dressup.edit_slot
    return parts_of(pick(a, slot), slot)


# ===== 画面の欄の定義 =====

# {
#   "責務": {"_props": "画面で使う全プロパティの型を組み立てる"},
#   "処理": ["分野ごとのプロパティ定義を順に集める", "PropertyGroup の型を作る"],
#   "引数": {},
#   "戻り値": {"DU_Props": "PropertyGroup の派生クラス"}
# }
def _props():
    a = {}
    # 欄の定義は分類ごとの辞書にして、1 つにまとめる
    # 衣装・部位の調整・髪・頭の欄
    a.update(_outfit_props())
    a.update(_adjust_props())
    a.update(_hair_select_props())
    a.update(_head_props())
    # 色柄と飾りの欄
    a.update(_pattern_props())
    a.update(_decor_props())
    # 「服を作る」の欄
    a.update(_make_top_props())
    a.update(_make_bottom_props())
    a.update(_make_socks_props())
    a.update(_make_shoes_props())
    # 枠ごとの衣装の選択と着用
    for slot, label in SLOTS.items():
        _slot_props(a, slot, label)
    # インナー・小物・体型・髪・色のスライダー
    a.update(_inner_props())
    a.update(_accessory_props())
    a.update(_body_size_props())
    a.update(_hair_slider_props())
    a.update(_color_slider_props())
    # 登録用のプロパティ群を、この辞書から動的に作る
    return type("DU_Props", (bpy.types.PropertyGroup,), {"__annotations__": a})


# {
#   "責務": {"_fixed": "固定の辞書を返す関数を作る"},
#   "処理": ["辞書を閉じ込めた関数を返す"],
#   "引数": {"d": "返したい辞書"},
#   "戻り値": {"fn": "辞書を返す関数"}
# }
def _fixed(d):
    # 固定の辞書を、項目を返す関数の形にする
    return lambda: d


# {
#   "責務": {"_outfit_props": "衣装とスカートのプロパティを作る"},
#   "処理": ["まとめ着・丈・広がり・厚み・編集対象を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _outfit_props():
    # まとめて着る欄と、スカートの欄
    return {
        "outfit": _enum("まとめて着る", "outfit", lambda: catalog("outfit_"),
                        lambda: pick(_ready(), "top") if _ready() else DEFAULT_OUTFIT, set_outfit),
        "sk_length": _skirt_prop("length", *SKIRT_SLIDERS["length"]),
        "sk_flare": _skirt_prop("flare", *SKIRT_SLIDERS["flare"]),
        "sk_thickness": _skirt_prop("thickness", *SKIRT_SLIDERS["thickness"]),
        "sk_lining": _lining_prop(),
        "edit_slot": _static_enum("対象", "edit_slot", _fixed(SLOTS)),
    }


# {
#   "責務": {"_hair_select_props": "髪型と髪の色の選択を作る"},
#   "処理": ["2つの列挙を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _hair_select_props():
    # 髪の色の選択肢は maid_hair の定義から作る
    mh = hair_module()
    return {
        "hair": _enum("髪型", "hair", lambda: catalog("hair_"), lambda: current("hair_"),
                      lambda arm, k: set_hair(arm, key=k)),
        "h_front": _enum("前髪", "h_front", lambda: _part_names("前髪"),
                         lambda: _ready()["du_hair"].get("front", "おまかせ") if _ready() else "おまかせ",
                         lambda arm, k: set_hair(arm, front=k)),
        "h_side": _enum("横髪", "h_side", lambda: _part_names("横髪"),
                        lambda: _ready()["du_hair"].get("side", "おまかせ") if _ready() else "おまかせ",
                        lambda arm, k: set_hair(arm, side=k)),
        "hair_color": _enum("髪の色", "hair_color", lambda: {k: HAIR_COLOR_NAMES.get(k, k) for k in mh.COLORS},
                            lambda: _ready()["du_hair"]["color"] if _ready() else "lilac",
                            lambda arm, k: set_hair(arm, color=k)),
    }


# {
#   "責務": {"_head_props": "頭の選択プロパティを作る"},
#   "処理": ["一覧から選ぶとすぐ付け替える列挙を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _head_props():
    # 顔 (頭) の付け替えの欄
    return {"head_swap": _enum("顔 (頭)", "head_swap", head_catalog,
                               lambda: current_head(_ready()) if _ready() else ORIGINAL_HEAD, set_head)}


# {
#   "責務": {"_pattern_props": "色と柄の指定プロパティを作る"},
#   "処理": ["部品・柄・色・大きさ・角度・画像を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _pattern_props():
    # 柄の種類は outfit_decor の定義を使い、数値の範囲は設定の NUMBERS から取る
    D = kit_module("outfit_decor", True)
    P = bpy.props
    return {
        "part": _static_enum("部品", "part", lambda: _edit_parts()),
        "pattern": _static_enum("柄", "pattern", _fixed(D.PATTERNS)),
        "color": _color(*COLORS["color"]), "color2": _color(*COLORS["color2"]),
        "scale": P.FloatProperty(**NUMBERS["scale"]),
        "angle": P.FloatProperty(**NUMBERS["angle"]),
        "image": P.StringProperty(name="画像", subtype="FILE_PATH"),
    }


# {
#   "責務": {"_decor_props": "飾りの指定プロパティを作る"},
#   "処理": ["種類・位置・左右・個数・大きさ・色を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _decor_props():
    # 飾りの種類と位置の一覧も outfit_decor の定義を使う
    D = kit_module("outfit_decor", True)
    P = bpy.props
    return {
        "d_type": _static_enum("飾り", "d_type", _fixed(D.TYPES)),
        "d_at": _static_enum("位置", "d_at", _fixed(D.AT)),
        "d_side": _static_enum("左右", "d_side", _fixed(CHOICES["d_side"])),
        "d_count": P.IntProperty(**NUMBERS["d_count"]),
        "d_size": P.FloatProperty(**NUMBERS["d_size"]),
        "d_color": _color(*COLORS["d_color"]),
    }


# {
#   "責務": {"_make_top_props": "服作成の上の服のプロパティを作る"},
#   "処理": ["保存名・形・襟・色・裾・袖・フリルを定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _make_top_props():
    # m_ で始まる欄は「服を作る」用。ここは上の分
    P = bpy.props
    return {
        "m_key": P.StringProperty(name="保存名 (半角)", default="my_outfit"),
        "m_top": _static_enum("上", "m_top", _fixed(CHOICES["m_top"])),
        "m_collar": _static_enum("襟", "m_collar", _fixed(CHOICES["m_collar"])),
        "m_color": _color(*COLORS["m_color"]),
        "m_top_hem": P.FloatProperty(**NUMBERS["m_top_hem"]),
        "m_sleeve": P.FloatProperty(**NUMBERS["m_sleeve"]),
        "m_frill": P.BoolProperty(name="フリル", default=False),
    }


# {
#   "責務": {"_make_bottom_props": "服作成の下の服のプロパティを作る"},
#   "処理": ["形・色・丈・広がり・ひだ・ズボン裾を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _make_bottom_props():
    # 下 (スカート・ズボン) の分
    P = bpy.props
    return {
        "m_bottom": _static_enum("下", "m_bottom", _fixed(CHOICES["m_bottom"])),
        "m_color2": _color(*COLORS["m_color2"]),
        "m_length": P.FloatProperty(**NUMBERS["m_length"]),
        "m_flare": P.FloatProperty(**NUMBERS["m_flare"]),
        "m_pleats": P.IntProperty(**NUMBERS["m_pleats"]),
        "m_ankle": P.FloatProperty(**NUMBERS["m_ankle"]),
    }


# {
#   "責務": {"_make_socks_props": "服作成の靴下のプロパティを作る"},
#   "処理": ["有無・高さ・色を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _make_socks_props():
    # 靴下の分
    P = bpy.props
    return {
        "m_socks": P.BoolProperty(name="靴下あり", default=True),
        "m_socks_top": P.FloatProperty(**NUMBERS["m_socks_top"]),
        "m_socks_color": _color(*COLORS["m_socks_color"]),
    }


# {
#   "責務": {"_make_shoes_props": "服作成の靴のプロパティを作る"},
#   "処理": ["形と色を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _make_shoes_props():
    # 靴の分
    return {
        "m_shoes": _static_enum("靴", "m_shoes", _fixed(CHOICES["m_shoes"])),
        "m_shoes_color": _color(*COLORS["m_shoes_color"]),
    }


# {
#   "責務": {"_inner_props": "インナー枠の選択プロパティを作る"},
#   "処理": ["枠ごとの列挙を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _inner_props():
    a = {}
    for slot, label in INNER_SLOTS.items():
        # s=slot は、ループの後で参照しても各枠の値になるようにするための束縛
        a["i_" + slot] = _enum(label, "i_" + slot, lambda s=slot: inner_catalog(s),
                               lambda s=slot: state()["du_inner"][s] if is_ready() else "default",
                               lambda arm, k, s=slot: set_inner(arm, s, k), holder=state)
    return a


# {
#   "責務": {"_accessory_props": "小物の表示チェックを作る"},
#   "処理": ["COMMON_PARTS ごとにチェックを定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _accessory_props():
    # 小物の種類ごとに、表示のチェックを作る
    return {"c_" + key: _part_prop("du_" + key, label) for key, label, _ in COMMON_PARTS}


# {
#   "責務": {"_body_size_props": "体型スライダーを作る"},
#   "処理": ["身長と各倍率を定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _body_size_props():
    # 身長と各部の倍率のスライダー
    mod = vb()
    return {n: _size_prop(n, "身長 cm" if n == "height" else mod.LABELS[n]) for n in ("height",) + mod.RATIOS}


# {
#   "責務": {"_hair_slider_props": "髪の調整スライダーを作る"},
#   "処理": ["髪の項目ごとに定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _hair_slider_props():
    # 髪の長さやふくらみのスライダー
    return {"h_" + n: _hair_prop(n) for n in HAIR_LABELS}


# {
#   "責務": {"_color_slider_props": "色の微調整スライダーを作る"},
#   "処理": ["髪と服の色あい・鮮やかさ・明るさを定義する"],
#   "引数": {},
#   "戻り値": {"props": "定義の辞書"}
# }
def _color_slider_props():
    # 髪と服のそれぞれに、同じ 3 本のスライダーを作る
    a = {}
    for t in ("hair", "outfit"):
        for i, (name, label, lo, hi) in enumerate(COLOR_SLIDERS):
            a[f"{t}_{name}"] = _color_prop(t, i, label, lo, hi)
    return a


# ===== ボタン操作の実行 =====

# {
#   "責務": {"make_choice": "画面の「服を作る」の値を指定の辞書にする"},
#   "処理": ["各プロパティを辞書に詰め、色は整数にする"],
#   "引数": {"p": "DU_Props の値"},
#   "戻り値": {"choice": "服の指定の辞書"}
# }
def make_choice(p):
    # キー名は template_code が読む指定と同じにする
    return {"name": p.m_key, "top": p.m_top, "bottom": p.m_bottom, "collar": p.m_collar,
            "color": _rgb(p.m_color), "color2": _rgb(p.m_color2),
            "length": p.m_length, "top_hem": p.m_top_hem, "sleeve": p.m_sleeve,
            "flare": p.m_flare, "pleats": p.m_pleats, "ankle": p.m_ankle, "frill": p.m_frill,
            "socks": p.m_socks, "socks_top": p.m_socks_top, "socks_color": _rgb(p.m_socks_color),
            "shoes": p.m_shoes, "shoes_color": _rgb(p.m_shoes_color)}


# {
#   "責務": {"_check_edit": "編集操作の前提を検査する"},
#   "処理": ["骨の無い素体で使えない操作を拒む", "対象未選択と体型変更中を拒む"],
#   "引数": {"what": "操作の種類", "arm": "アーマチュア。無ければ None", "sel": "選択中のメッシュ"},
#   "戻り値": []
# }
def _check_edit(what, arm, sel):
    # 下の generic 以外の操作は、キットの骨と衣装が要る
    generic = ("add_part", "part_toggle", "accessory", "paint", "inner_add")          # 骨の無い素体でも使える操作
    if not arm and what not in generic:
        raise ValueError("この素体にはキットの骨と衣装が無いので使えません")
    if what in ("add_part", "paint", "inner_add") and not sel:
        raise ValueError("先に対象のメッシュを選んでください")
    # 部品を足す操作は、元の体型でないと追従先がずれる
    if what in ("add_part", "accessory", "inner_add"):
        _check_size()


# {
#   "責務": {"_edit_paint": "選択メッシュに色柄を塗る"},
#   "処理": ["画面の値で paint_objects を呼ぶ"],
#   "引数": {"p": "画面の値", "sel": "選択中のメッシュ"},
#   "戻り値": []
# }
def _edit_paint(p, sel):
    # 画像のパスは、柄が画像のときだけ渡す
    paint_objects(sel, color=_rgb(p.color), color2=_rgb(p.color2), pattern=p.pattern, scale=p.scale,
                  image=bpy.path.abspath(p.image) if p.pattern == "image" else None)


# {
#   "責務": {"_edit_pattern": "衣装の部品に色柄を適用する"},
#   "処理": ["指定を作り、画像柄はファイルを確かめる", "set_pattern を呼ぶ"],
#   "引数": {"p": "画面の値", "arm": "対象のアーマチュア", "key": "衣装キー"},
#   "戻り値": []
# }
def _edit_pattern(p, arm, key):
    # 画面の値を、部品に付ける柄の指定にまとめる
    spec = {"color": _rgb(p.color), "color2": _rgb(p.color2), "pattern": p.pattern,
            "scale": p.scale, "angle": p.angle}
    if p.pattern == "image":
        spec["image"] = bpy.path.abspath(p.image)
        if not os.path.isfile(spec["image"]):
            raise ValueError("画像ファイルを選んでください")
    set_pattern(arm, key, p.part, **spec)


# {
#   "責務": {"_edit_add_decor": "画面の指定で飾りを足す"},
#   "処理": ["指定の辞書を作って add_decor を呼ぶ"],
#   "引数": {"p": "画面の値", "arm": "対象のアーマチュア", "key": "衣装キー"},
#   "戻り値": []
# }
def _edit_add_decor(p, arm, key):
    spec = {"type": p.d_type, "at": p.d_at, "side": p.d_side, "count": p.d_count,
            "color": _rgb(p.d_color)}
    # cm を m に直す
    if p.d_size:          # 0 は標準の大きさ
        spec["size"] = p.d_size / 100
    add_decor(arm, key, spec)


# {
#   "責務": {"_run_edit": "操作の種類に応じた処理を呼ぶ"},
#   "処理": ["what で分岐する", "該当が無ければ衣装一覧を読み直す"],
#   "引数": {"what": "操作の種類", "arg": "操作の対象", "p": "画面の値", "arm": "対象のアーマチュア", "sel": "選択中のメッシュ", "key": "衣装キー"},
#   "戻り値": []
# }
def _run_edit(what, arg, p, arm, sel, key):
    if what == "add_part":
        add_part(sel)
    elif what == "part_toggle":
        toggle_part(arg)
    elif what == "accessory":
        # what は押されたボタンの種類。前半は部品の追加と切り替え
        # 大きさが 0 のときは 5cm にする
        add_accessory(arg, (p.d_size or 5.0) / 100, _rgb(p.d_color))
    elif what == "inner_add":
        add_inner(arg, sel)
    elif what == "paint":
        _edit_paint(p, sel)
    # 後半はキットの衣装の編集
    elif what == "toggle":
        toggle_group(arm, arg)
    elif what == "pattern":
        _edit_pattern(p, arm, key)
    elif what == "add":
        _edit_add_decor(p, arm, key)
    elif what == "remove":
        remove_decor(arm, key, arg)
    elif what == "make":
        make_outfit(arm, p.m_key, make_choice(p))
    else:
        kit_module("outfits", True).refresh()


# ===== ボタン (オペレーター) =====

# {
#   "責務": {"DU_OT_edit": "部品追加や服の編集など、画面の各操作を実行する"},
#   "フィールド": {"what": "操作の種類", "arg": "操作の対象"},
#   "処理": ["前提を検査する", "what に応じた処理を呼ぶ", "失敗はエラー表示にする"]
# }
class DU_OT_edit(bpy.types.Operator):
    bl_idname = "dressup.edit"
    bl_label = "服を編集"
    bl_options = {"UNDO"}
    what: bpy.props.StringProperty()
    arg: bpy.props.StringProperty()

    # {
    #   "責務": {"execute": "指定された編集操作を実行する"},
    #   "処理": ["対象を集めて検査と実行を呼ぶ", "例外を画面に報告する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED か CANCELLED"}
    # }
    def execute(self, context):
        if not is_ready(context):
            return {"CANCELLED"}
        arm, p = _ready(context), context.scene.dressup
        # 素体の体と顔は、部品や衣装の材料にしないので除く
        sel = [o for o in context.selected_objects if o.type == "MESH" and o.name not in ("Body", "Face")]
        key = pick(arm, p.edit_slot) if arm else ""
        try:
            _check_edit(self.what, arm, sel)
            _run_edit(self.what, self.arg, p, arm, sel, key)
        except (ValueError, KeyError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


# {
#   "責務": {"DU_OT_setup": "着せ替えの準備を行うボタン"},
#   "フィールド": {},
#   "処理": ["準備して 3D ビューを材質表示にする"]
# }
class DU_OT_setup(bpy.types.Operator):
    bl_idname = "dressup.setup"
    bl_label = "着せ替えを準備する"
    bl_options = {"UNDO"}

    # {
    #   "責務": {"execute": "setup を実行して表示を整える"},
    #   "処理": ["setup を呼び失敗は報告する", "3D ビューをマテリアル表示にする"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED か CANCELLED"}
    # }
    def execute(self, context):
        try:
            setup(context)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        # 画面の無い実行 (バックグラウンド) では何もしない
        for area in (context.screen.areas if context.screen else []):
            if area.type == "VIEW_3D":
                area.spaces.active.shading.type = "MATERIAL"    # 色が見える表示にする
        return {"FINISHED"}


# {
#   "責務": {"DU_OT_reset": "体型・髪・色・付け外しを元に戻すボタン"},
#   "フィールド": {"what": "戻す対象 (size / head / hair / color / parts / adjust)"},
#   "処理": ["対象ごとに初期状態へ戻す"]
# }
class DU_OT_reset(bpy.types.Operator):
    bl_idname = "dressup.reset"
    bl_label = "元に戻す"
    bl_options = {"UNDO"}
    what: bpy.props.EnumProperty(
        items=[(k, k, "") for k in ("size", "head", "hair", "color", "parts", "adjust")])

    # {
    #   "責務": {"execute": "指定の対象を元に戻す"},
    #   "処理": ["what で分岐して戻す"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED か CANCELLED"}
    # }
    def execute(self, context):
        arm = _ready(context)
        if not arm:
            return {"CANCELLED"}
        # what で戻す対象を分ける
        if self.what == "size":
            reset_size(arm)
        elif self.what == "adjust":
            reset_adjust(arm)
        elif self.what == "head":
            set_head(arm, ORIGINAL_HEAD)
        elif self.what == "hair":
            # "lilac" と 1.0 が作成直後の値
            set_hair(arm, color="lilac", **{k: 1.0 for k in HAIR_LABELS})
        elif self.what == "color":
            set_color("hair")
            set_color("outfit")
        else:
            reset_parts()
        return {"FINISHED"}


# {
#   "責務": {"_Panel": "サブパネル共通の表示位置と表示条件を持つ"},
#   "フィールド": {"bl_space_type": "3Dビュー", "bl_region_type": "サイドバー", "bl_category": "タブ名"},
#   "処理": ["準備済みのときだけ表示する"]
# }
class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "着せ替え"

    # {
    #   "責務": {"poll": "パネルを出すか判定する"},
    #   "処理": ["is_ready を確かめる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"visible": "出すなら True"}
    # }
    @classmethod
    def poll(cls, context):
        # 準備が済むまで、個別のパネルは出さない
        return is_ready(context)


# ===== パネルの描画 =====

# {
#   "責務": {"_draw_wear": "衣装の選択欄を描く"},
#   "処理": ["まとめ着と読み直しを置く", "枠ごとのチェックと選択を並べる"],
#   "引数": {"body": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_wear(body, p):
    # まとめて着る欄の下に、枠ごとの「着る」チェックと衣装の選択を並べる
    body.prop(p, "outfit")
    body.operator("dressup.edit", text="衣装の一覧を読み直す").what = "refresh"
    for slot in SLOTS:
        row = body.row(align=True)
        row.prop(p, "w_" + slot, text="")
        row.prop(p, "s_" + slot)


# {
#   "責務": {"_draw_part_toggles": "服の部品の付け外しボタンを描く"},
#   "処理": ["まとまりごとのボタンを2列に並べる"],
#   "引数": {"body": "描画先レイアウト", "arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _draw_part_toggles(body, arm):
    # 1 つでも付いているまとまりは、押された表示にする
    body.label(text="部品 (押して付け外し)")
    grid = body.grid_flow(columns=2, align=True)
    for g in groups(arm):
        objs = [o for o in shown_objects(arm) if group_of(o) == g]
        op = grid.operator("dressup.edit", text=GROUPS[g], depress=not all(o.get("du_off") for o in objs))
        op.what, op.arg = "toggle", g


# {
#   "責務": {"_draw_skirt": "スカートの調整欄を描く"},
#   "処理": ["下衣にスカートがあればスライダーを出す"],
#   "引数": {"body": "描画先レイアウト", "p": "画面の値", "arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _draw_skirt(body, p, arm):
    # 下の衣装にスカートがある時だけ出す
    if kit_module("outfits", True).has_skirt(pick(arm, "bottom")):
        box = body.box().column(align=True)
        box.label(text="スカート")
        for n in ("sk_length", "sk_flare", "sk_thickness"):
            box.prop(p, n, slider=True)
        box.prop(p, "sk_lining")


# {
#   "責務": {"_draw_accessories": "小物のチェック欄を描く"},
#   "処理": ["ある小物のチェックと戻すボタンを置く"],
#   "引数": {"body": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_accessories(body, p):
    # シーンにある小物の分だけチェックを出す
    body.label(text="小物")
    box = body.box().column(align=True)
    for k, _, _ in COMMON_PARTS:
        if bpy.data.collections.get("du_" + k):
            box.prop(p, "c_" + k)
    body.operator("dressup.reset", text="付け外しを元に戻す").what = "parts"


# {
#   "責務": {"_draw_inner": "インナー枠の欄を描く"},
#   "処理": ["枠ごとの選択と追加ボタンを置く"],
#   "引数": {"col": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_inner(col, p):
    # インナーは外せないので、選択と差し替えだけを置く
    col.label(text="インナー (差し替えのみ)")
    for slot, label in INNER_SLOTS.items():
        col.prop(p, "i_" + slot)
        op = col.operator("dressup.edit", text=f"選んだメッシュを{label}に入れる")
        op.what, op.arg = "inner_add", slot


# {
#   "責務": {"_draw_custom_parts": "追加部品の欄を描く"},
#   "処理": ["部品の切り替えと追加・塗りのボタンを置く"],
#   "引数": {"col": "描画先レイアウト"},
#   "戻り値": []
# }
def _draw_custom_parts(col):
    # 足した部品ごとの表示切り替えと、追加の操作を並べる
    col.label(text="追加の部品")
    for c in parts_collections():
        op = col.operator("dressup.edit", text=c.name[6:], depress=not c.hide_render)
        op.what, op.arg = "part_toggle", c.name
    # 部品の追加ボタン
    col.operator("dressup.edit", text="選んだメッシュを部品にする").what = "add_part"
    row = col.row(align=True)
    for kind, label in (("ribbon", "リボンを足す"), ("heart", "ハートを足す")):
        op = row.operator("dressup.edit", text=label)
        op.what, op.arg = "accessory", kind
    col.label(text="(3D カーソルの位置。色と大きさは「飾り」欄)")
    col.operator("dressup.edit", text="選んだメッシュに色と柄を付ける").what = "paint"


# {
#   "責務": {"DU_PT_main": "着せ替えのメインパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["準備ボタン、衣装、部品、小物、インナー、追加部品を描く"]
# }
class DU_PT_main(bpy.types.Panel):
    bl_idname = "DU_PT_main"
    bl_label = "着せ替え"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "着せ替え"

    # {
    #   "責務": {"draw": "メインパネルを描く"},
    #   "処理": ["未準備なら準備ボタンだけ出す", "各欄の描画を順に呼ぶ"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        col = self.layout.column()
        if not is_ready(context):
            col.operator("dressup.setup")
            return
        p, arm = context.scene.dressup, _ready(context)
        body = col.column()
        body.enabled = bool(arm)                # キットの衣装は骨のある素体だけで押せる
        _draw_wear(body, p)
        if arm:
            _draw_part_toggles(body, arm)
            _draw_skirt(body, p, arm)
            _draw_accessories(body, p)
        _draw_inner(col, p)
        _draw_custom_parts(col)


# {
#   "責務": {"DU_PT_pattern": "部品ごとの色と柄のパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["色と柄の指定と適用ボタンを描く"]
# }
class DU_PT_pattern(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_pattern"
    bl_label = "色と柄 (部品ごと)"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "色と柄のパネルを描く"},
    #   "処理": ["柄に応じて入力欄を出し分ける", "適用ボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        col, p = self.layout.column(), context.scene.dressup
        for n in (("edit_slot", "part") if _ready(context) else ()) + ("color", "pattern"):
            # 部品の指定は、衣装がある素体だけで出す
            col.prop(p, n)
        # 無地では 2 色目と柄の大きさ・向きが要らない
        if p.pattern != "plain":
            for n in ("color2", "scale", "angle"):
                col.prop(p, n)
        if p.pattern == "image":
            col.prop(p, "image")
        if _ready(context):
            col.operator("dressup.edit", text="この部品に適用").what = "pattern"
        col.operator("dressup.edit", text="選んだメッシュに適用").what = "paint"


# {
#   "責務": {"DU_PT_decor": "飾りのパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["飾りの指定と一覧を描く"]
# }
class DU_PT_decor(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_decor"
    bl_label = "飾り"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "飾りのパネルを描く"},
    #   "処理": ["指定欄と追加ボタンを置く", "付いている飾りと削除ボタンを並べる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        col, p = self.layout.column(), context.scene.dressup
        for n in ("edit_slot", "d_type", "d_at", "d_side", "d_count", "d_size", "d_color"):
            col.prop(p, n)
        col.operator("dressup.edit", text="飾りを追加").what = "add"
        if not _ready(context):
            return
        outfits, D = kit_module("outfits", True), kit_module("outfit_decor", True)
        for did, spec in outfits.list_decor(pick(_ready(context), p.edit_slot)).items():
            # 飾りごとに種類と位置を出し、削除は飾りの id を渡す
            row = col.row()
            row.label(text=f"{D.TYPES.get(spec['type'], spec['type'])} / {D.AT.get(spec.get('at'), spec.get('at', ''))}")
            op = row.operator("dressup.edit", text="", icon="X")
            op.what, op.arg = "remove", did


# {
#   "責務": {"_draw_make_top": "服作成の上の服の欄を描く"},
#   "処理": ["保存名と上の服の指定を置く"],
#   "引数": {"col": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_make_top(col, p):
    # 上の服の指定欄
    col.prop(p, "m_key")
    col.prop(p, "m_top")
    col.prop(p, "m_color")
    col.prop(p, "m_sleeve", slider=True)
    col.prop(p, "m_collar")
    col.prop(p, "m_frill")


# {
#   "責務": {"_draw_make_bottom": "服作成の下の服の欄を描く"},
#   "処理": ["上の形に応じてスカートかズボンの欄を出す"],
#   "引数": {"col": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_make_bottom(col, p):
    # 上がシャツのときだけ、下の種類と上の裾を選べる
    if p.m_top == "shirt":
        col.prop(p, "m_top_hem", slider=True)
        col.prop(p, "m_bottom")
        col.prop(p, "m_color2")
    # ズボンは足首の高さ、スカートとワンピースは丈と広がりを指定する
    if p.m_top == "shirt" and p.m_bottom == "pants":
        col.prop(p, "m_ankle", slider=True)
    else:
        col.prop(p, "m_length", slider=True)
        col.prop(p, "m_flare", slider=True)
        col.prop(p, "m_pleats")


# {
#   "責務": {"_draw_make_socks": "服作成の靴下の欄を描く"},
#   "処理": ["有りなら高さと色を出す"],
#   "引数": {"col": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_make_socks(col, p):
    # 靴下ありの時だけ、丈と色を出す
    col.prop(p, "m_socks")
    if p.m_socks:
        col.prop(p, "m_socks_top", slider=True)
        col.prop(p, "m_socks_color")


# {
#   "責務": {"_draw_make_shoes": "服作成の靴の欄を描く"},
#   "処理": ["有りなら色を出す"],
#   "引数": {"col": "描画先レイアウト", "p": "画面の値"},
#   "戻り値": []
# }
def _draw_make_shoes(col, p):
    # 靴ありの時だけ、色を出す
    col.prop(p, "m_shoes")
    if p.m_shoes != "none":
        col.prop(p, "m_shoes_color")


# {
#   "責務": {"DU_PT_make": "服を作るパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["服の指定欄と作成ボタンを描く"]
# }
class DU_PT_make(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_make"
    bl_label = "服を作る"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "服を作るパネルを描く"},
    #   "処理": ["上・下・靴下・靴の欄を順に描く", "作成ボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 上の欄から順に、下・靴下・靴を並べる
        col, p = self.layout.column(), context.scene.dressup
        col.enabled = bool(_ready(context))
        _draw_make_top(col, p)
        _draw_make_bottom(col, p)
        _draw_make_socks(col, p)
        _draw_make_shoes(col, p)
        col.operator("dressup.edit", text="この内容で作る / 作り直す").what = "make"


# {
#   "責務": {"DU_PT_size": "サイズ調整のパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["体型スライダーと戻すボタンを描く"]
# }
class DU_PT_size(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_size"
    bl_label = "サイズ調整"

    # {
    #   "責務": {"draw": "サイズ調整を描く"},
    #   "処理": ["体型項目を並べて戻すボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 体型を変えられるのはキットの素体だけなので、他は欄を無効にする
        col, p = self.layout.column(align=True), context.scene.dressup
        col.enabled = bool(_ready(context))
        for n in ("height",) + vb().RATIOS:
            col.prop(p, n, slider=True)
        col.operator("dressup.reset", text="元に戻す").what = "size"


# {
#   "責務": {"DU_PT_adjust": "部位の長さと高さのパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["着ている衣装にある部位の長さと高さと戻すボタンを描く"]
# }
class DU_PT_adjust(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_adjust"
    bl_label = "長さと高さ (部位ごと)"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "長さと高さの欄を描く"},
    #   "処理": ["着ている衣装にある部位だけ並べる", "戻すボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 着ている衣装に無い部位は出さない
        col, p, arm = self.layout.column(align=True), context.scene.dressup, _ready(context)
        if not arm:
            return
        col.label(text="長さは布の実寸。体型を変えても変わりません")
        # 部位ごとに、長さと高さの 2 欄を箱にまとめる
        for group in ADJUST["groups"]:
            if adjust_targets(arm, group):
                box = col.box().column(align=True)
                box.prop(p, "al_" + group)
                box.prop(p, "ah_" + group)
        col.operator("dressup.reset", text="長さと高さを元に戻す").what = "adjust"


# {
#   "責務": {"DU_PT_hair": "髪型のパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["髪型・色・調整と戻すボタンを描く"]
# }
class DU_PT_hair(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_hair"
    bl_label = "髪型"

    # {
    #   "責務": {"draw": "髪型のパネルを描く"},
    #   "処理": ["髪の項目を並べて戻すボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 髪もキットの素体だけで変えられる
        col, p = self.layout.column(align=True), context.scene.dressup
        col.enabled = bool(_ready(context))
        col.prop(p, "hair")
        col.label(text="下の2つは「髪型」(後ろ髪) と自由に組み合わせられます")
        col.prop(p, "h_front")
        col.prop(p, "h_side")
        col.prop(p, "hair_color")
        for n in HAIR_LABELS:
            col.prop(p, "h_" + n, slider=True)
        col.operator("dressup.reset", text="髪を元に戻す").what = "hair"


# {
#   "責務": {"DU_PT_head": "頭の付け替えのパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["頭の一覧と戻すボタンを描く"]
# }
class DU_PT_head(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_head"
    bl_label = "顔 (頭の付け替え)"

    # {
    #   "責務": {"draw": "頭のパネルを描く"},
    #   "処理": ["一覧と「元に戻す」を置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 頭の付け替えもキットの素体だけで使える
        col = self.layout.column()
        col.enabled = bool(_ready(context))
        col.prop(context.scene.dressup, "head_swap")
        col.operator("dressup.reset", text="元に戻す").what = "head"


# {
#   "責務": {"DU_PT_color": "全体の色の微調整パネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["髪と服の HSV と戻すボタンを描く"]
# }
class DU_PT_color(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_color"
    bl_label = "色の微調整 (全体)"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "色の微調整を描く"},
    #   "処理": ["髪と服のスライダーと戻すボタンを置く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 色は髪と服に分けて並べる
        col, p = self.layout.column(align=True), context.scene.dressup
        for t, label in (("hair", "髪"), ("outfit", "服")):
            col.label(text=label)
            for s in ("hue", "sat", "val"):
                col.prop(p, f"{t}_{s}", slider=True)
        col.operator("dressup.reset", text="色を元に戻す").what = "color"


# {
#   "責務": {"DU_Prefs": "アドオン設定を持つ"},
#   "フィールド": {"kit_dir": "blender-kit フォルダの場所"},
#   "処理": ["設定欄を描く"]
# }
class DU_Prefs(bpy.types.AddonPreferences):
    bl_idname = __name__
    kit_dir: bpy.props.StringProperty(name="blender-kit フォルダ", subtype="DIR_PATH")

    # {
    #   "責務": {"draw": "設定欄を描く"},
    #   "処理": ["kit_dir の入力欄を出す"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 入れる場所を指定できるように、フォルダ選択の欄を出す
        self.layout.prop(self, "kit_dir")


_PANELS = (DU_PT_main, DU_PT_size, DU_PT_adjust, DU_PT_head, DU_PT_hair,
           DU_PT_pattern, DU_PT_decor, DU_PT_make, DU_PT_color)


# ===== アドオンの登録と解除 =====

# {
#   "責務": {"register": "クラスとシーンのプロパティを登録する"},
#   "処理": ["一度解除する", "アドオンなら設定を登録する", "型と操作とパネルを登録して記録する"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    # 前の定義が残ったまま登録すると、クラスの重複でエラーになる
    unregister()                      # スクリプトを 2 回実行しても登録し直せるようにする
    # 直接実行では AddonPreferences の登録先が無いので、アドオンのときだけ登録する
    if __name__ != "__main__":
        bpy.utils.register_class(DU_Prefs)
    _apply_config()                   # kit_dir の指定を使えるよう、設定の登録後に読む
    # プロパティの定義は設定ファイルと各モジュールを参照するので、読み込んだ後に作る
    props = _props()
    for c in (props, DU_OT_setup, DU_OT_reset, DU_OT_edit) + _PANELS:
        bpy.utils.register_class(c)
    bpy.types.Scene.dressup = bpy.props.PointerProperty(type=props)
    # 開き直した後でも登録解除できるように、クラスを覚えておく
    bpy.app.driver_namespace["dressup_classes"] = [props, DU_OT_setup, DU_OT_reset, DU_OT_edit, *_PANELS]
    for name in ("outfit_editor_ui", "chara_ui", "underwear_shape_ui", "mouth_ui", "export_model"):     # 衣装エディタとキャラのパネル
        extra = kit_module(name)
        if extra:
            extra.register()


# {
#   "責務": {"unregister": "登録したクラスとプロパティを解除する"},
#   "処理": ["シーンのプロパティを消す", "記録したクラスと設定を解除する"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    # register と同じ追加モジュールを先に外す
    for name in ("outfit_editor_ui", "chara_ui", "underwear_shape_ui", "mouth_ui", "export_model"):
        extra = sys.modules.get(name)
        if extra:
            extra.unregister()
    if hasattr(bpy.types.Scene, "dressup"):
        del bpy.types.Scene.dressup
    # ファイルを開き直すと記録が消えるので、その場合はこのモジュールのクラスを対象にする
    classes = (bpy.app.driver_namespace.pop("dressup_classes", [])
               or [DU_OT_setup, DU_OT_reset, DU_OT_edit, *_PANELS])
    for c in reversed(classes):
        # 登録していないクラスを解除するとエラーになる
        if c.is_registered:
            bpy.utils.unregister_class(c)
    if DU_Prefs.is_registered:
        bpy.utils.unregister_class(DU_Prefs)


if __name__ == "__main__":
    register()
    if find_arm():
        bpy.ops.dressup.setup()
