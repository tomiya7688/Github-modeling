# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   register で部品一覧を読み、クラスを登録する。画面の操作 → OE_OT_*.run → outfit_editor の関数
#
# [共通の補助]
#   _ctx: 今の体を組み立て情報にする
#   _keep: 動的な選択肢を控えて返す
#   _part_items: 部品の選択肢を分類順で返す
#   _category_items: 部品の分類の選択肢を返す
#   _outfit_items: 衣装の選択肢を返す
#   _item_items: 作成中の衣装の部品の選択肢を返す
#   _element_items: 衣装の要素 (元の衣装の部位) の選択肢を返す
#
# [画面の値 (プロパティ)]
#   OE_Param: 部品ごとの数値1つ
#   OE_Settings: エディタの画面の入力欄
#
# [画面と設計の値の変換]
#   _rgb: 画面の色を 0-255 の列にする
#   _fill_part: 部品の既定値を入力欄へ入れる
#   _read_item: 入力欄の内容を部品の指定にする
#   _load_item: 置いてある部品の指定を入力欄へ読む
#   _note: パネルに出す文を入れ替える
#
# [操作 (ボタン)]
#   _Op: エディタの操作の共通部分 (失敗を画面に出す)
#     .execute: 操作を実行する
#   OE_OT_new: 元の衣装を選んで作り始める
#     .run: 作り始める
#   OE_OT_add: 部品を足す (既定の場所か3Dカーソル)
#     .run: 部品を足す
#   OE_OT_defaults: 選んだ部品の既定値を入力欄に入れる
#     .run: 既定値を入れる
#   OE_OT_item: 選んだ部品を読む・反映する・複製する・消す
#     .run: 部品を操作する
#   OE_OT_place: 選んだ部品を置き直す (カーソルまたはクリック)
#     .run: 3Dカーソルの点へ置く
#     .invoke: クリックの時は待ち受けを始める
#     .modal: クリックした面に置く
#     ._finish: 待ち受けを終える
#   OE_OT_shape: 服の形の指定を反映する
#     .run: 形を反映する
#   _read_skirt: スカートの入力欄を指定にする (0 の欄は指定しない)
#   _read_shape: 形の入力欄を指定にする (前に決めた縁の長さは残す)
#   OE_OT_adjust: 部位の布の長さと高さを指定する (garment_adjust)
#     .run: 長さと高さを反映する
#   OE_OT_element: 元の衣装の要素を変える・戻す
#     .run: 要素を変える
#   OE_OT_file: 保存・読み込み・部品一覧の更新・重ね順の検査
#     .run: ファイルと検査の操作をする
#
# [パネル (表示)]
#   _Panel: エディタのパネルの共通設定
#   OE_PT_main: 衣装エディタの入口 (作る・読む・保存)
#     .draw: 入口を描く
#   OE_PT_parts: 部品を足して置く・変えるパネル
#     .draw: 部品の欄を描く
#   _draw_item: 選択中の部品の欄を描く
#   OE_PT_shape: 襟ぐり・縁・ゆとり・丈のパネル
#     .draw: 形の欄を描く
#   OE_PT_element: 元の衣装の要素を変えるパネル
#     .draw: 要素の欄を描く
#
# [登録]
#   register: エディタの画面を登録する
#   unregister: エディタの画面を外す
# ################################################################
# 衣装エディタの画面 (3D ビューの N パネル「着せ替え」に追加する)。組み立ては outfit_editor が行う。
"""衣装エディタの画面。register() / unregister() で足し外しする。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import sys

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy_extras import view3d_utils

import garment_adjust as ga
import layers
import outfit_decor as D
import outfit_editor as E
import outfits as O
import vr_maid

_KEEP = {}          # 動的な選択肢の文字列を Blender が参照し続けるための控え
_REPORT = []        # パネルに出す警告と検査結果
NECK_ITEMS = [("keep", "元のまま", ""), ("round", "丸", ""), ("square", "角", ""), ("v", "V", ""),
              ("offshoulder", "肩出し (波線)", ""), ("closed", "立ち襟で塞ぐ", "")]
ADJUST_ITEMS = [(k, v, "") for k, v in ga.CONFIG["groups"].items()]


# ================================================================ 共通の補助
# {
#   "責務": {"_ctx": "今の体を組み立て情報にする"},
#   "処理": ["着せ替え画面が選ぶ体 (無ければ最初の骨) と Body を使う"],
#   "引数": {},
#   "戻り値": {"ctx": "outfits.Ctx"},
#   "エラー": {"ValueError": "体が無い"}
# }
def _ctx():
    du = sys.modules.get("dressup_ui")
    # GUI があればその選択中の骨、無ければ最初の Armature を使う
    arm = du.find_arm(bpy.context) if du else next((o for o in bpy.context.scene.objects
                                                    if o.type == "ARMATURE"), None)
    body = bpy.data.objects.get("Body")
    if not arm or not body:
        raise ValueError("素体がありません")
    return O.Ctx(vr_maid, arm, body)


# {
#   "責務": {"_keep": "動的な選択肢を控えて返す"},
#   "処理": ["名前ごとに持ち続ける"],
#   "引数": {"name": "控えの名前", "items": "選択肢"},
#   "戻り値": {"items": "選択肢"}
# }
def _keep(name, items):
    # 空の一覧は Blender が扱えないので、仮の項目を入れる
    _KEEP[name] = items or [("none", "(なし)", "")]
    return _KEEP[name]


# {
#   "責務": {"_part_items": "部品の選択肢を分類順で返す"},
#   "処理": ["部品一覧を並べる (分類で絞る)"],
#   "引数": {"self": "設定", "context": "context"},
#   "戻り値": {"items": "選択肢"}
# }
def _part_items(self, context):
    # 一覧が未読なら読み込む
    if not E.PARTS:
        E.refresh_parts()
    parts = sorted(E.PARTS.values(), key=lambda p: (p["category"], p["name"]))
    return _keep("part", [(p["key"], "%s: %s" % (p["category"], p["name"]), "") for p in parts
                          if self.category in ("all", p["category"])])


# {
#   "責務": {"_category_items": "部品の分類の選択肢を返す"},
#   "処理": ["部品一覧から重複なく集める"],
#   "引数": {"self": "設定", "context": "context"},
#   "戻り値": {"items": "選択肢"}
# }
def _category_items(self, context):
    # 分類の名前を集めて、先頭に「すべて」を置く
    if not E.PARTS:
        E.refresh_parts()
    names = sorted({p["category"] for p in E.PARTS.values()})
    return _keep("category", [("all", "すべて", "")] + [(n, n, "") for n in names])


# {
#   "責務": {"_outfit_items": "衣装の選択肢を返す"},
#   "処理": ["作成中を除く衣装を並べる"],
#   "引数": {"self": "設定", "context": "context"},
#   "戻り値": {"items": "選択肢"}
# }
def _outfit_items(self, context):
    # 作成中の衣装は元にできないので除く
    return _keep("outfit",
                 [("none", "(空から)", "")] + [(k, v, "") for k,
                                            v in O.OUTFITS.items() if k != E.DRAFT])


# {
#   "責務": {"_item_items": "作成中の衣装の部品の選択肢を返す"},
#   "処理": ["設計の部品を並べる"],
#   "引数": {"self": "設定", "context": "context"},
#   "戻り値": {"items": "選択肢"}
# }
def _item_items(self, context):
    out = []
    for it in E.design().get("items", []):
        # 名前が無い部品 (借りた部品) は、元の衣装と要素名を表示する
        name = E.PARTS.get(it["part"], {}).get("name") or "%s の %s" % (it.get("source", ""),
            it.get("group", it["part"]))
        out.append((it["id"], "%s %s" % (it["id"], name), ""))
    return _keep("item", out)


# {
#   "責務": {"_element_items": "衣装の要素 (元の衣装の部位) の選択肢を返す"},
#   "処理": ["作成中の衣装から部品以外の名前を集める"],
#   "引数": {"self": "設定", "context": "context"},
#   "戻り値": {"items": "選択肢"}
# }
def _element_items(self, context):
    coll = bpy.data.collections.get(O.PREFIX + E.DRAFT)
    names = set()
    if coll:
        # 部品 ID の無い物 (土台の衣装の要素) を一覧にする
        names = {E.element_name(o, E.DRAFT) for o in coll.objects if o.type == "MESH"
                 and not o.get("oe_id")}
    names |= set(E.design().get("elements", {}))
    return _keep("element", [(n, n, "") for n in sorted(names)])


# ================================================================ 画面の値 (プロパティ)
# {
#   "責務": {"OE_Param": "部品ごとの数値1つ"},
#   "フィールド": {"key": "指定名", "label": "表示名", "value": "値", "lo": "最小", "hi": "最大"}
# }
class OE_Param(bpy.types.PropertyGroup):
    key: StringProperty()
    label: StringProperty()
    value: FloatProperty(precision=3)
    lo: FloatProperty()
    hi: FloatProperty()


# {
#   "責務": {"OE_Settings": "エディタの画面の入力欄"},
#   "フィールド": {"base": "元にする衣装", "part": "足す部品", "item": "選んでいる部品", "params": "部品の数値", "neck": "襟ぐりの形", "element": "元の衣装の要素"}
# }
class OE_Settings(bpy.types.PropertyGroup):
    base: EnumProperty(name="元の衣装", items=_outfit_items)
    name: StringProperty(name="保存名", default="")
    category: EnumProperty(name="分類", items=_category_items)
    part: EnumProperty(name="部品", items=_part_items)
    item: EnumProperty(name="選択中", items=_item_items)
    params: CollectionProperty(type=OE_Param)
    color: FloatVectorProperty(name="色", subtype="COLOR_GAMMA", min=0, max=1, default=(1, 1, 1))
    color2: FloatVectorProperty(name="差し色", subtype="COLOR_GAMMA", min=0, max=1, default=(1, 1, 1))
    pattern: EnumProperty(name="柄",
                          items=[(k, D.PATTERNS[k] if isinstance(D.PATTERNS, dict) else k, "")
                                 for k in D.PATTERNS])
    image: StringProperty(name="画像", subtype="FILE_PATH")
    move: FloatVectorProperty(name="移動 cm (横・縦・浮き)")
    rot: FloatProperty(name="回転 度")
    tilt: FloatProperty(name="傾き 度")
    scale: FloatProperty(name="大きさ (倍)", default=1.0, min=0.05, max=20)
    width: FloatProperty(name="横 (倍)", default=1.0, min=0.05, max=20)
    height: FloatProperty(name="縦 (倍)", default=1.0, min=0.05, max=20)
    mirror: BoolProperty(name="左右対称")
    layer: IntProperty(name="重ね順の上げ下げ", min=-20, max=20)
    neck: EnumProperty(name="襟ぐり", items=NECK_ITEMS)
    neck_width: FloatProperty(name="幅 cm", default=12, min=8, max=40)
    neck_depth: FloatProperty(name="深さ cm", default=4, min=0, max=30)
    neck_piping: BoolProperty(name="縁取り", default=True)
    ease: FloatProperty(name="ゆとり mm", min=0, max=30)
    hipfit: FloatProperty(name="腰への沿い方", min=0, max=1)
    wrinkle: FloatProperty(name="しわの深さ (1=元)", default=1, min=0, max=2)
    bridge: FloatProperty(name="胸元の張り (0-1)", default=1, min=0, max=1)
    edge: EnumProperty(name="縁",
                       items=[("skirt", "スカート裾", ""), ("body", "身頃の下端", ""), ("sleeve", "袖口", ""),
                                        ("pants", "ズボン裾", ""), ("socks", "靴下の口", "")])
    edge_cm: FloatProperty(name="延ばす(+) 削る(-) cm", min=-60, max=60)
    lining: BoolProperty(name="裏地")
    thickness: FloatProperty(name="厚み mm (0=1枚)", min=0, max=2)
    skirt_length: FloatProperty(name="丈 (0=元のまま 0.5=膝 1=床)", default=0, min=0, max=1)
    skirt_flare: FloatProperty(name="裾の広がり cm (0=元のまま 9=標準)", default=0, min=0, max=40)
    skirt_thick: FloatProperty(name="スカートの張り出し mm", default=0, min=0, max=30)
    adjust: EnumProperty(name="部位", items=ADJUST_ITEMS)
    adjust_length: FloatProperty(name="布の長さ cm (0=元)", min=0, max=200)
    adjust_height: FloatProperty(name="上下 cm", min=-15, max=15)
    element: EnumProperty(name="要素", items=_element_items)
    el_hide: BoolProperty(name="消す")
    el_move: FloatVectorProperty(name="移動 cm (x・y・z)")
    el_scale: FloatProperty(name="拡大 (倍)", default=1, min=0.1, max=5)
    el_paint: BoolProperty(name="色を変える")
    el_color: FloatVectorProperty(name="色", subtype="COLOR_GAMMA", min=0, max=1, default=(1, 1, 1))


# ================================================================ 画面と設計の値の変換
# {
#   "責務": {"_rgb": "画面の色を 0-255 の列にする"},
#   "処理": ["丸める"],
#   "引数": {"c": "色"},
#   "戻り値": {"rgb": "3値"}
# }
def _rgb(c):
    # 0-1 の色を 0-255 の整数にする
    return [int(round(v * 255)) for v in c]


# {
#   "責務": {"_fill_part": "部品の既定値を入力欄へ入れる"},
#   "処理": ["数値の欄を作り直す", "色を入れる"],
#   "引数": {"s": "入力欄", "key": "部品", "item": "置いてある部品 (省くと既定値)"},
#   "戻り値": []
# }
def _fill_part(s, key, item=None):
    part, item = E.PARTS.get(key, {}), item or {}
    # 前の部品の欄を消してから、この部品の調整項目を並べる
    s.params.clear()
    for name, (label, default, lo, hi) in part.get("params", {}).items():
        p = s.params.add()
        p.key, p.label, p.lo, p.hi = name, label, lo, hi
        p.value = item.get("params", {}).get(name, default)
    for attr in ("color", "color2"):
        # 色は画面では 0-1、設計では 0-255
        setattr(s, attr, [v / 255 for v in item.get(attr) or part.get(attr) or (255, 255, 255)])


# {
#   "責務": {"_read_item": "入力欄の内容を部品の指定にする"},
#   "処理": ["値を集める"],
#   "引数": {"s": "入力欄"},
#   "戻り値": {"spec": "指定"}
# }
def _read_item(s):
    # 画面の値を範囲内に切り詰めて、部品の指定にする
    values = {p.key: round(min(max(p.value, p.lo), p.hi), 4) for p in s.params}
    return dict(params=values, color=_rgb(s.color), color2=_rgb(s.color2), pattern=s.pattern,
                image=s.image,
                move=[round(v, 3) for v in s.move], rot=s.rot, tilt=s.tilt, scale=s.scale, width=s.width,
                height=s.height, mirror=s.mirror, layer=s.layer)


# {
#   "責務": {"_load_item": "置いてある部品の指定を入力欄へ読む"},
#   "処理": ["部品の数値と位置の指定を入れる"],
#   "引数": {"s": "入力欄", "item": "部品"},
#   "戻り値": []
# }
def _load_item(s, item):
    _fill_part(s, item["part"], item)
    # 部品の値を画面へ反映する
    s.move = item.get("move", (0, 0, 0))
    for name, default in (("rot", 0), ("tilt", 0), ("scale", 1), ("width", 1), ("height", 1),
                          ("mirror", False),
                          ("layer", 0), ("pattern", "plain"), ("image", "")):
        setattr(s, name, item.get(name) or default)


# {
#   "責務": {"_note": "パネルに出す文を入れ替える"},
#   "処理": ["警告を控えて、操作にも知らせる"],
#   "引数": {"op": "操作", "lines": "文の列"},
#   "戻り値": []
# }
def _note(op, lines):
    # パネル表示用に控えて、画面の警告も出す
    _REPORT[:] = lines
    for line in lines:
        op.report({"WARNING"}, line)


# ================================================================ 操作 (ボタン)
# {
#   "責務": {"_Op": "エディタの操作の共通部分 (失敗を画面に出す)"},
#   "フィールド": {},
#   "処理": ["run を呼び、指定の誤りは取り消して知らせる"]
# }
class _Op:
    bl_options = {"REGISTER", "UNDO"}

    # {
    #   "責務": {"execute": "操作を実行する"},
    #   "処理": ["run を呼ぶ", "組み立ての警告を出す"],
    #   "引数": {"context": "context"},
    #   "戻り値": {"result": "FINISHED / CANCELLED"}
    # }
    def execute(self, context):
        # 入力の間違いは例外にせず、警告を出して中止する
        try:
            self.run(context, context.scene.outfit_editor)
        except (ValueError, KeyError, RuntimeError) as error:
            _note(self, [str(error)])
            return {"CANCELLED"}
        return {"FINISHED"}


# {
#   "責務": {"OE_OT_new": "元の衣装を選んで作り始める"},
#   "処理": ["new_design を呼ぶ"],
#   "フィールド": {}
# }
class OE_OT_new(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.new", "新しく作る"

    # {
    #   "責務": {"run": "作り始める"},
    #   "処理": ["元を渡す"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 元の衣装が none なら空から作る
        E.new_design(_ctx(), None if s.base == "none" else s.base)
        _note(self, E.warnings())


# {
#   "責務": {"OE_OT_add": "部品を足す (既定の場所か3Dカーソル)"},
#   "処理": ["add_item を呼んで選択する"],
#   "フィールド": {"where": "default / cursor"}
# }
class OE_OT_add(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.add", "部品を足す"
    where: EnumProperty(items=[("default", "既定の場所", ""), ("cursor", "3Dカーソル", "")])

    # {
    #   "責務": {"run": "部品を足す"},
    #   "処理": ["入力欄の色と数値で足す", "足した部品を選ぶ"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 3D カーソル指定なら、その位置に置く
        point = context.scene.cursor.location.copy() if self.where == "cursor" else None
        iid = E.add_item(_ctx(), s.part, point, params={p.key: p.value for p in s.params},
                         color=_rgb(s.color),
                         color2=_rgb(s.color2), image=s.image)
        s.item = iid
        _load_item(s, next(i for i in E.design()["items"] if i["id"] == iid))
        _note(self, E.warnings())


# {
#   "責務": {"OE_OT_defaults": "選んだ部品の既定値を入力欄に入れる"},
#   "処理": ["_fill_part を呼ぶ"],
#   "フィールド": {}
# }
class OE_OT_defaults(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.defaults", "この部品の設定を出す"

    # {
    #   "責務": {"run": "既定値を入れる"},
    #   "処理": ["部品の欄を作る"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 選んだ部品の既定値を欄に出す
        _fill_part(s, s.part)


# {
#   "責務": {"OE_OT_item": "選んだ部品を読む・反映する・複製する・消す"},
#   "処理": ["action ごとに呼び分ける"],
#   "フィールド": {"action": "load / apply / dup / delete / up / down"}
# }
class OE_OT_item(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.item", "部品の操作"
    action: EnumProperty(items=[(k, k, "") for k in ("load", "apply", "dup", "delete", "up", "down")])

    # {
    #   "責務": {"run": "部品を操作する"},
    #   "処理": ["指定の操作をして入力欄を合わせる"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        iid = s.item
        if iid == "none":
            raise ValueError("部品がありません")
        # 選んだ操作を実行し、消した以外は画面の値を読み直す
        if self.action == "apply":
            E.update_item(_ctx(), iid, **_read_item(s))
        elif self.action in ("up", "down"):
            # 上下は今の値から 1 ずらす
            old = next(i for i in E.design()["items"] if i["id"] == iid).get("layer", 0)
            E.update_item(_ctx(), iid, layer=old + (1 if self.action == "up" else -1))
        # 複製と削除
        elif self.action == "dup":
            s.item = E.duplicate_item(_ctx(), iid)
        elif self.action == "delete":
            E.remove_item(_ctx(), iid)
        if self.action != "delete":
            _load_item(s, next(i for i in E.design()["items"] if i["id"] == s.item))
        _note(self, E.warnings())


# {
#   "責務": {"OE_OT_place": "選んだ部品を置き直す (カーソルまたはクリック)"},
#   "処理": ["3Dカーソルの点を使うか、クリックを待って光線で当てる"],
#   "フィールド": {"mode": "cursor / click", "end": "紐などの終点を置くか"}
# }
class OE_OT_place(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.place", "ここに置く"
    mode: EnumProperty(items=[("cursor", "3Dカーソル", ""), ("click", "クリック", "")])
    end: BoolProperty()

    # {
    #   "責務": {"run": "3Dカーソルの点へ置く"},
    #   "処理": ["始点か終点を置き直す"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # クリックでない場合は、3D カーソルの位置に置く
        point = context.scene.cursor.location.copy()
        E.update_item(_ctx(), s.item, **({"point2": point} if self.end else {"point": point}))
        _note(self, E.warnings())

    # {
    #   "責務": {"invoke": "クリックの時は待ち受けを始める"},
    #   "処理": ["体を基本姿勢にする", "待ち受けに入る"],
    #   "引数": {"context": "context", "event": "イベント"},
    #   "戻り値": {"result": "状態"}
    # }
    def invoke(self, context, event):
        if self.mode != "click":
            return self.execute(context)
        # クリック位置は基準の姿勢で拾うので、一時的にポーズを戻す
        arm = _ctx().arm
        self._pose = arm.data.pose_position
        arm.data.pose_position = "REST"
        context.window_manager.modal_handler_add(self)
        context.workspace.status_text_set("置きたい所を左クリック (右クリック・Esc で中止)")
        return {"RUNNING_MODAL"}

    # {
    #   "責務": {"modal": "クリックした面に置く"},
    #   "処理": ["視点の操作は通す", "左クリックで光線を作って置く", "右クリックで中止"],
    #   "引数": {"context": "context", "event": "イベント"},
    #   "戻り値": {"result": "状態"}
    # }
    def modal(self, context, event):
        if event.type in ("ESC", "RIGHTMOUSE"):
            return self._finish(context, {"CANCELLED"})
        if event.type != "LEFTMOUSE" or event.value != "PRESS":
            return {"PASS_THROUGH"}
        # クリックがビューの外なら通常の操作に渡す
        region = next((r for r in context.area.regions if r.type == "WINDOW"), None)
        xy = (event.mouse_x - region.x, event.mouse_y - region.y)
        if not (0 <= xy[0] <= region.width and 0 <= xy[1] <= region.height):
            return {"PASS_THROUGH"}
        # マウス位置から 3D の光線を作る
        rv3d = context.space_data.region_3d
        ray = (view3d_utils.region_2d_to_origin_3d(region, rv3d, xy),
               view3d_utils.region_2d_to_vector_3d(region, rv3d, xy))
        try:
            s = context.scene.outfit_editor
            hit = E.surface_hit(None, ray)
            if hit is None:
                raise ValueError("面のある所をクリックしてください")
            # 紐の終点は点で、始点は光線で指定する
            E.update_item(_ctx(), s.item, **({"point2": hit[0]} if self.end else {"ray": ray}))
        except (ValueError, KeyError) as error:
            _note(self, [str(error)])
        return self._finish(context, {"FINISHED"})

    # {
    #   "責務": {"_finish": "待ち受けを終える"},
    #   "処理": ["姿勢と状態表示を戻す"],
    #   "引数": {"context": "context", "result": "返す状態"},
    #   "戻り値": {"result": "状態"}
    # }
    def _finish(self, context, result):
        # 控えたポーズに戻し、案内表示を消す
        _ctx().arm.data.pose_position = self._pose
        context.workspace.status_text_set(None)
        return result


# {
#   "責務": {"OE_OT_shape": "服の形の指定を反映する"},
#   "処理": ["入力欄を設計の指定にして作り直す"],
#   "フィールド": {"reset": "形の指定を全部戻すか"}
# }
class OE_OT_shape(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.shape", "形を反映"
    reset: BoolProperty()

    # {
    #   "責務": {"run": "形を反映する"},
    #   "処理": ["戻す指定なら空にする", "他は形・丈・裏地・厚みを渡す"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # reset は形に関する指定をすべて消す
        if self.reset:
            warn = E.set_design(_ctx(), shape={}, skirt={}, lining=False, adjust={}, thickness_mm=0.0)
        else:
            warn = E.set_design(_ctx(), shape=_read_shape(s), lining=s.lining, thickness_mm=s.thickness,
                                skirt=_read_skirt(s))
        _note(self, warn)


# {
#   "責務": {"_read_skirt": "スカートの入力欄を指定にする (0 の欄は指定しない)"},
#   "処理": ["outfits の単位 (丈は 0-1、広がりと張り出しは m) に直す"],
#   "引数": {"s": "入力欄"},
#   "戻り値": {"skirt": "指定"}
# }
def _read_skirt(s):
    # 画面の単位 (cm, mm) を m に直し、0 は指定なしにする
    values = {"length": s.skirt_length, "flare": s.skirt_flare / 100, "thickness": s.skirt_thick / 1000}
    return {k: v for k, v in values.items() if v > 0}


# {
#   "責務": {"_read_shape": "形の入力欄を指定にする (前に決めた縁の長さは残す)"},
#   "処理": ["前の指定に重ねる"],
#   "引数": {"s": "入力欄"},
#   "戻り値": {"shape": "形の指定"}
# }
def _read_shape(s):
    # 前の形の指定に、画面の値を上書きする
    shape = dict(E.design().get("shape", {}))
    edges = dict(shape.get("edges", {}))
    edges[s.edge] = s.edge_cm
    shape.update(ease=s.ease, hipfit=s.hipfit, wrinkle=s.wrinkle, bridge=s.bridge, edges=edges,
                 neck={"style": s.neck, "width": s.neck_width, "depth": s.neck_depth,
                       "piping": s.neck_piping})
    return shape


# {
#   "責務": {"OE_OT_adjust": "部位の布の長さと高さを指定する (garment_adjust)"},
#   "処理": ["設計の adjust に入れて作り直す"],
#   "フィールド": {}
# }
class OE_OT_adjust(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.adjust", "長さと高さを反映"

    # {
    #   "責務": {"run": "長さと高さを反映する"},
    #   "処理": ["0 は元のままにする"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 0 の項目は指定しない (元の長さのまま)
        data = dict(E.design().get("adjust", {}))
        values = {}
        if s.adjust_length > 0:
            values["length"] = s.adjust_length
        if s.adjust_height:
            values["height"] = s.adjust_height
        data[s.adjust] = values
        _note(self, E.set_design(_ctx(), adjust=data))


# {
#   "責務": {"OE_OT_element": "元の衣装の要素を変える・戻す"},
#   "処理": ["set_element を呼ぶ"],
#   "フィールド": {"reset": "元に戻すか"}
# }
class OE_OT_element(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.element", "要素を反映"
    reset: BoolProperty()

    # {
    #   "責務": {"run": "要素を変える"},
    #   "処理": ["消す・移動・拡大・色を渡す"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 要素が選ばれていなければ中止する。reset は None を渡して指定を消す
        if s.element == "none":
            raise ValueError("要素がありません")
        spec = None
        if not self.reset:
            spec = {"hide": s.el_hide, "move": list(s.el_move), "scale": s.el_scale}
            if s.el_paint:
                spec["color"] = _rgb(s.el_color)
        _note(self, E.set_element(_ctx(), s.element, spec))


# {
#   "責務": {"OE_OT_file": "保存・読み込み・部品一覧の更新・重ね順の検査"},
#   "処理": ["action ごとに呼び分ける"],
#   "フィールド": {"action": "save / load / refresh / check"}
# }
class OE_OT_file(_Op, bpy.types.Operator):
    bl_idname, bl_label = "outfit_editor.file", "衣装の保存と読み込み"
    action: EnumProperty(items=[(k, k, "") for k in ("save", "load", "refresh", "check")])

    # {
    #   "責務": {"run": "ファイルと検査の操作をする"},
    #   "処理": ["指定の操作をして結果を出す"],
    #   "引数": {"context": "context", "s": "入力欄"},
    #   "戻り値": []
    # }
    def run(self, context, s):
        # 保存、読み込み、一覧の更新、重ね順の検査を 1 つの操作にまとめる
        if self.action == "save":
            key = E.save(s.name)
            _note(self, ["保存しました: templates/%s.json" % key])
        # 読み込んだ後は、保存名の欄も合わせる
        elif self.action == "load":
            data = E.load(_ctx(), s.base)
            s.name = data.get("name", "") if data.get("name") != E.DRAFT_NAME else ""
            _note(self, E.warnings())
        # 一覧の更新は部品と衣装の両方
        elif self.action == "refresh":
            E.refresh_parts()
            O.refresh()
        # 残りの選択肢は check (重ね順の検査)
        else:
            moved, bad, thick = E.fix_layers(_ctx().arm)
            _note(self, ["直した頂点 %d" % moved] + ["%s: 突き抜け %d / %d" % (k, a, b) for k,
                                                (a, b) in bad.items()]
                  + ["二重面 %(double_faces)d / 厚み付き %(solidify)d / 閉じた立体 %(closed)d" % thick])


# ================================================================ パネル (表示)
# {
#   "責務": {"_Panel": "エディタのパネルの共通設定"},
#   "フィールド": {}
# }
class _Panel:
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "着せ替え"
    bl_options = {"DEFAULT_CLOSED"}


# {
#   "責務": {"OE_PT_main": "衣装エディタの入口 (作る・読む・保存)"},
#   "処理": ["元の衣装と保存名の欄を出す"],
#   "フィールド": {}
# }
class OE_PT_main(_Panel, bpy.types.Panel):
    bl_idname, bl_label, bl_order = "OE_PT_main", "衣装エディタ", 100

    # {
    #   "責務": {"draw": "入口を描く"},
    #   "処理": ["欄とボタンと警告を並べる"],
    #   "引数": {"context": "context"},
    #   "戻り値": []
    # }
    def draw(self, context):
        s, col = context.scene.outfit_editor, self.layout.column()
        # 元の衣装の選択と、新規・読み込み・保存
        col.prop(s, "base")
        row = col.row()
        row.operator("outfit_editor.new")
        row.operator("outfit_editor.file", text="読み込む").action = "load"
        col.prop(s, "name")
        col.operator("outfit_editor.file", text="名前を付けて保存").action = "save"
        # 部品一覧の更新と検査、その下に警告
        row = col.row()
        row.operator("outfit_editor.file", text="部品一覧を更新").action = "refresh"
        row.operator("outfit_editor.file", text="重ね順を検査").action = "check"
        for line in _REPORT:
            col.label(text=line, icon="INFO")


# {
#   "責務": {"OE_PT_parts": "部品を足して置く・変えるパネル"},
#   "処理": ["足す欄と選択中の欄を出す"],
#   "フィールド": {}
# }
class OE_PT_parts(_Panel, bpy.types.Panel):
    bl_idname, bl_label, bl_parent_id = "OE_PT_parts", "部品を置く", "OE_PT_main"

    # {
    #   "責務": {"draw": "部品の欄を描く"},
    #   "処理": ["足す部分と選択中の部分を描く"],
    #   "引数": {"context": "context"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # 分類と部品を選んで足す
        s, col = context.scene.outfit_editor, self.layout.column()
        col.prop(s, "category")
        col.prop(s, "part")
        col.operator("outfit_editor.defaults")
        row = col.row()
        row.operator("outfit_editor.add", text="足す").where = "default"
        row.operator("outfit_editor.add", text="カーソルに足す").where = "cursor"
        col.separator()
        # 置いた部品の選択と編集欄
        col.prop(s, "item")
        col.operator("outfit_editor.item", text="この部品の値を読む").action = "load"
        _draw_item(col, s)


# {
#   "責務": {"_draw_item": "選択中の部品の欄を描く"},
#   "処理": ["置き直し、数値、色、位置、重ね順の順に並べる"],
#   "引数": {"col": "列", "s": "入力欄"},
#   "戻り値": []
# }
def _draw_item(col, s):
    # 場所と紐の終点の指定ボタン
    for end, label in ((False, "場所"), (True, "紐の終点")):
        row = col.row()
        for mode, text in (("click", "%sをクリック" % label), ("cursor", "%s=カーソル" % label)):
            op = row.operator("outfit_editor.place", text=text)
            op.mode, op.end = mode, end
    # 部品ごとの調整項目と、共通の項目
    for p in s.params:
        col.prop(p, "value", text="%s [%g〜%g]" % (p.label, p.lo, p.hi))
    for name in ("color", "color2", "pattern", "image", "move", "rot", "tilt", "scale", "width",
                 "height", "mirror", "layer"):
        col.prop(s, name)
    col.operator("outfit_editor.item", text="変更を反映").action = "apply"
    # 重ね順・複製・削除
    row = col.row()
    for action, text in (("up", "重ね順を上へ"), ("down", "下へ"), ("dup", "複製"), ("delete", "削除")):
        row.operator("outfit_editor.item", text=text).action = action


# {
#   "責務": {"OE_PT_shape": "襟ぐり・縁・ゆとり・丈のパネル"},
#   "処理": ["形の欄を出す"],
#   "フィールド": {}
# }
class OE_PT_shape(_Panel, bpy.types.Panel):
    bl_idname, bl_label, bl_parent_id = "OE_PT_shape", "形を整える", "OE_PT_main"

    # {
    #   "責務": {"draw": "形の欄を描く"},
    #   "処理": ["襟ぐり、縁、布、長さと高さの順に並べる"],
    #   "引数": {"context": "context"},
    #   "戻り値": []
    # }
    def draw(self, context):
        s, col = context.scene.outfit_editor, self.layout.column()
        # 襟ぐりの指定。変える場合だけ寸法を出す
        col.prop(s, "neck")
        if s.neck not in ("keep", "closed"):
            col.prop(s, "neck_width")
            col.prop(s, "neck_depth")
            col.prop(s, "neck_piping")
            col.label(text="深さは胸の谷間が出ない位置までです")
        # 縁、ゆとり、スカート、裏地の指定
        for name in ("edge", "edge_cm", "ease", "hipfit", "wrinkle", "bridge", "skirt_length",
                     "skirt_flare",
                     "skirt_thick", "lining", "thickness"):
            col.prop(s, name)
        col.operator("outfit_editor.shape").reset = False
        col.operator("outfit_editor.shape", text="形の指定を元に戻す").reset = True
        # 部位ごとの長さと高さ
        col.separator()
        for name in ("adjust", "adjust_length", "adjust_height"):
            col.prop(s, name)
        col.operator("outfit_editor.adjust")


# {
#   "責務": {"OE_PT_element": "元の衣装の要素を変えるパネル"},
#   "処理": ["要素の欄を出す"],
#   "フィールド": {}
# }
class OE_PT_element(_Panel, bpy.types.Panel):
    bl_idname, bl_label, bl_parent_id = "OE_PT_element", "元の衣装の要素", "OE_PT_main"

    # {
    #   "責務": {"draw": "要素の欄を描く"},
    #   "処理": ["欄とボタンを並べる"],
    #   "引数": {"context": "context"},
    #   "戻り値": []
    # }
    def draw(self, context):
        s, col = context.scene.outfit_editor, self.layout.column()
        # 土台の衣装の要素の表示・移動・色
        for name in ("element", "el_hide", "el_move", "el_scale", "el_paint", "el_color"):
            col.prop(s, name)
        col.operator("outfit_editor.element").reset = False
        col.operator("outfit_editor.element", text="この要素を元に戻す").reset = True


CLASSES = (OE_Param, OE_Settings, OE_OT_new, OE_OT_add, OE_OT_defaults, OE_OT_item, OE_OT_place,
           OE_OT_shape,
           OE_OT_adjust, OE_OT_element, OE_OT_file, OE_PT_main, OE_PT_parts, OE_PT_shape, OE_PT_element)


# ================================================================ 登録
# {
#   "責務": {"register": "エディタの画面を登録する"},
#   "処理": ["前の登録を外す", "部品を読み、クラスと入力欄を登録する"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    unregister()
    E.refresh_parts()
    # 再読み込みで二重登録にならないよう、先に外す
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.outfit_editor = PointerProperty(type=OE_Settings)


# {
#   "責務": {"unregister": "エディタの画面を外す"},
#   "処理": ["登録済みの同名クラスを逆順に外す"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    if hasattr(bpy.types.Scene, "outfit_editor"):
        del bpy.types.Scene.outfit_editor
    # 登録と逆の順に外す
    for c in reversed(CLASSES):
        if c.is_registered:
            bpy.utils.unregister_class(c)
