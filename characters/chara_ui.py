# ===== このファイルの地図 =====
# 着せ替え画面の「キャラ」欄。実際の処理は chara_apply (A) が行う。
# 登録   : register -> _props_class (_show_prop, _adjust_prop) / DU_OT_chara / DU_PT_chara
# 描画   : DU_PT_chara.draw -> _draw_group -> _draw_colors, _draw_clusters
# 値の操作: _choose, handle_hair, _get_color, _set_color
# 解除   : unregister

# 「着せ替え」タブのキャラ欄。キャラの切り替えと、耳・尻尾・髪飾りの付け外し・大きさ・位置・色を扱う。
# 切り替えの中身は chara_apply.py が持つ。
"""dressup_ui.register() が register() を呼ぶ。"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みと定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy

import chara_apply as A

AXES = ("大きさ", "左右 cm", "前後 cm", "上下 cm")


# ===== 画面から呼ばれる値の操作 =====
# {
#   "責務": {"handle_hair": "dressup_ui.set_hair からキャラの髪の処理を受ける"},
#   "処理": ["chara_apply.handle_hair に渡す"],
#   "引数": {"arm": "アーマチュア", "changes": "変える項目と値"},
#   "戻り値": {"handled": "引き受けたら True"}
# }
def handle_hair(arm, changes):
    return A.handle_hair(arm, changes)


# {
#   "責務": {"_chara_items": "一覧の項目を作る (先頭は未選択)"},
#   "処理": ["未選択の項目にキャラの一覧を足す"],
#   "引数": {},
#   "戻り値": {"items": "名前と表示名の辞書"}
# }
def _chara_items():
    return {"": "(選んでください)", **A.catalog()}


# {
#   "責務": {"_current": "今のキャラの名前を返す"},
#   "処理": ["アーマチュアの記録を読む"],
#   "引数": {},
#   "戻り値": {"name": "名前。無ければ空"}
# }
def _current():
    arm = A.du()._ready()
    return arm.get("du_chara", "") if arm else ""


# {
#   "責務": {"_choose": "一覧で選ばれたキャラを適用する"},
#   "処理": ["未選択なら何もしない"],
#   "引数": {"arm": "アーマチュア", "name": "キャラの名前"},
#   "戻り値": []
# }
def _choose(arm, name):
    if name:
        A.apply(arm, name)


# ===== 入力欄を作る =====
# {
#   "責務": {"_adjust_prop": "仲間の大きさか位置の入力欄を作る"},
#   "処理": ["取得・設定の関数を持つ FloatProperty を作る"],
#   "引数": {"group": "ears / tail / deco", "i": "値の番号 (0 は大きさ、1〜3 は位置)"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _adjust_prop(group, i):
    # {
    #   "責務": {"get": "今の値を返す"},
    #   "処理": ["記録を読む"],
    #   "引数": {"self": "設定"},
    #   "戻り値": {"value": "値"}
    # }
    def get(self):
        arm = A.du()._ready()
        return A.get_adjust(arm, group)[i] if arm else (1.0 if i == 0 else 0.0)

    # {
    #   "責務": {"set_": "値を適用する"},
    #   "処理": ["該当の値を書き換えて形を作り直す"],
    #   "引数": {"self": "設定", "v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        arm = A.du()._ready()
        values = A.get_adjust(arm, group)
        values[i] = v
        A.set_adjust(arm, group, values)

    # 大きさは倍率、位置は cm なので、範囲と刻みを変える
    lo, hi = (0.3, 2.5) if i == 0 else (-20.0, 20.0)
    return bpy.props.FloatProperty(name=AXES[i], min=lo, max=hi, step=5 if i == 0 else 20, precision=2,
                                   get=get, set=set_)


# {
#   "責務": {"_show_prop": "仲間の表示チェックを作る"},
#   "処理": ["コレクションの表示を読み書きする"],
#   "引数": {"group": "ears / tail / deco"},
#   "戻り値": {"prop": "BoolProperty"}
# }
def _show_prop(group):
    # {
    #   "責務": {"get": "表示中か返す"},
    #   "処理": ["chara_apply.is_shown を呼ぶ"],
    #   "引数": {"self": "設定"},
    #   "戻り値": {"on": "表示中なら True"}
    # }
    def get(self):
        return A.is_shown(group)

    # {
    #   "責務": {"set_": "表示を切り替える"},
    #   "処理": ["chara_apply.set_shown を呼ぶ"],
    #   "引数": {"self": "設定", "v": "表示するなら True"},
    #   "戻り値": []
    # }
    def set_(self, v):
        A.set_shown(A.du()._ready(), group, v)

    return bpy.props.BoolProperty(name=A.GROUPS[group], get=get, set=set_)


# ===== 材質の色 =====
# {
#   "責務": {"_rgb_node": "単色の材質の色ノードを返す"},
#   "処理": ["RGB ノードを探す"],
#   "引数": {"m": "材質"},
#   "戻り値": {"node": "ノード。画像の材質なら None"}
# }
def _rgb_node(m):
    return next((n for n in m.node_tree.nodes if n.type == "RGB"), None)


# {
#   "責務": {"_get_color": "材質の色を画面の色 (sRGB) で返す"},
#   "処理": ["線形の色を sRGB にする"],
#   "引数": {"m": "材質"},
#   "戻り値": {"rgb": "0〜1 の色"}
# }
def _get_color(m):
    node = _rgb_node(m)
    # ノードの値は線形色なので sRGB に直して返す
    lin = node.outputs[0].default_value[:3] if node else (0.0, 0.0, 0.0)
    return [v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in lin]


# {
#   "責務": {"_set_color": "材質と輪郭線の材質の色を変える"},
#   "処理": ["sRGB を線形にして両方の色ノードに入れる"],
#   "引数": {"m": "材質", "rgb": "0〜1 の色"},
#   "戻り値": []
# }
def _set_color(m, rgb):
    # sRGB を線形色に直して、本体と輪郭線の材質の両方に入れる
    lin = A.du().maker().lin([v * 255 for v in rgb])
    for target in (m, m.get("chara_line")):
        node = _rgb_node(target) if target else None
        if node:
            node.outputs[0].default_value = (*lin, 1)


# ===== 欄の値の型 =====
# {
#   "責務": {"_props_class": "キャラ欄の値 (キャラの選択、仲間の表示・大きさ・位置) の型を作る"},
#   "処理": ["プロパティ定義を集めて PropertyGroup の型にする"],
#   "引数": {},
#   "戻り値": {"DU_CharaProps": "PropertyGroup の派生クラス"}
# }
def _props_class():
    d = A.du()
    # キャラの選択と、仲間ごとの表示1つ・調整4つの項目を作る
    a = {"chara": d._enum("キャラ", "chara", _chara_items, _current, _choose)}
    for group in A.GROUPS:
        a["show_" + group] = _show_prop(group)
        for i in range(4):
            a["adj_%s_%d" % (group, i)] = _adjust_prop(group, i)
    return type("DU_CharaProps", (bpy.types.PropertyGroup,), {"__annotations__": a})


# ===== ボタン =====
# {
#   "責務": {"DU_OT_chara": "キャラ欄のボタン操作"},
#   "フィールド": {"bl_idname": "操作 ID", "bl_label": "名前", "what": "clear か cluster", "index": "飾りの番号"},
#   "処理": ["キャラを外すか、飾り 1 個の付け外しをする"]
# }
class DU_OT_chara(bpy.types.Operator):
    bl_idname = "dressup.chara"
    bl_label = "キャラの操作"
    bl_options = {"UNDO"}
    what: bpy.props.StringProperty()
    index: bpy.props.IntProperty()

    # {
    #   "責務": {"execute": "ボタンの操作を実行する"},
    #   "処理": ["clear なら素体に戻す", "cluster なら飾り 1 個の表示を切り替える"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "FINISHED"}
    # }
    def execute(self, context):
        # clear はキャラを外す
        if self.what == "clear":
            A.clear(A.du()._ready(context))
            return {"FINISHED"}
        # cluster は髪飾り1個の表示を反転する
        for o in A.clusters("deco").get(self.index, []):
            o.hide_viewport = o.hide_render = not o.hide_render
        return {"FINISHED"}


# ===== パネルの部品 =====
# {
#   "責務": {"_draw_clusters": "髪飾りを 1 個ずつ付け外すボタンを描く"},
#   "処理": ["まとまりごとに押し込み状態のボタンを並べる"],
#   "引数": {"col": "描画先"},
#   "戻り値": []
# }
def _draw_clusters(col):
    grid = col.grid_flow(columns=2, align=True)
    for i, objs in A.clusters("deco").items():
        # まとまりごとに、代表の名前を付けたボタンを2列で置く
        stem = min(o.name for o in objs).split(".")[0]
        op = grid.operator("dressup.chara", text="%d: %s" % (i + 1, stem), depress=not objs[0].hide_render)
        op.what, op.index = "cluster", i


# {
#   "責務": {"_draw_colors": "仲間の色の欄を描く"},
#   "処理": ["仲間の単色の材質を 1 つずつ色欄にする"],
#   "引数": {"col": "描画先", "group": "仲間"},
#   "戻り値": []
# }
def _draw_colors(col, group):
    # この仲間の材質のうち、輪郭線でなく色を変えられる物を集める
    mats = {m.name: m for objs in A.clusters(group).values() for o in objs for m in o.data.materials
            if m.get("chara_group") == group and "_line" not in m.name and _rgb_node(m)}
    row = col.grid_flow(columns=4, align=True)
    for name in sorted(mats):
        row.prop(mats[name], "chara_color", text="")


# {
#   "責務": {"_draw_group": "仲間 1 つ分の欄を描く"},
#   "処理": ["表示チェック、大きさと位置、色、髪飾りは個別ボタン"],
#   "引数": {"layout": "描画先", "p": "画面の値", "group": "仲間"},
#   "戻り値": []
# }
def _draw_group(layout, p, group):
    box = layout.box()
    # 仲間が無ければ「なし」とだけ出す
    if not A.clusters(group):
        box.label(text=A.GROUPS[group] + ": なし")
        return
    # 表示のチェック、大きさと位置、色の順。髪飾りは個別のボタンも出す
    box.prop(p, "show_" + group)
    col = box.column(align=True)
    for i in range(4):
        col.prop(p, "adj_%s_%d" % (group, i))
    _draw_colors(col, group)
    if group == "deco":
        _draw_clusters(col)


# ===== パネル本体 =====
# {
#   "責務": {"DU_PT_chara": "キャラの切り替えと飾りの調整のパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["一覧、外すボタン、仲間ごとの欄を描く"]
# }
class DU_PT_chara(bpy.types.Panel):
    bl_idname = "DU_PT_chara"
    bl_label = "キャラ"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "着せ替え"

    # {
    #   "責務": {"poll": "準備済みの素体でだけ出す"},
    #   "処理": ["_ready を確かめる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"visible": "出すなら True"}
    # }
    @classmethod
    def poll(cls, context):
        return bool(A.du()._ready(context))

    # {
    #   "責務": {"draw": "パネルを描く"},
    #   "処理": ["一覧と知らせを置く", "耳・尻尾・髪飾りの欄を描く"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        # キャラの一覧、知らせ、外すボタン、仲間ごとの欄
        col, p = self.layout.column(), context.scene.dressup_chara
        col.prop(p, "chara")
        note = A.du()._ready(context).get("du_chara_note", "")
        if note:
            col.label(text=note, icon="ERROR")
        col.operator("dressup.chara", text="キャラを外す").what = "clear"
        for group in A.GROUPS:
            _draw_group(col, p, group)


# ===== 登録と解除 =====
# {
#   "責務": {"register": "キャラ欄を登録する"},
#   "処理": ["一度解除する", "型と操作とパネルと材質の色欄を登録する"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    # 二重登録を避けるため、先に解除してから登録する
    unregister()
    props = _props_class()
    for c in (props, DU_OT_chara, DU_PT_chara):
        bpy.utils.register_class(c)
    # シーンと材質に値を生やし、登録したクラスを覚えておく
    bpy.types.Scene.dressup_chara = bpy.props.PointerProperty(type=props)
    bpy.types.Material.chara_color = bpy.props.FloatVectorProperty(
        name="色", subtype="COLOR_GAMMA", size=3, min=0, max=1, get=_get_color, set=_set_color)
    bpy.app.driver_namespace["dressup_chara_classes"] = [props, DU_OT_chara, DU_PT_chara]


# {
#   "責務": {"unregister": "キャラ欄の登録を解除する"},
#   "処理": ["追加したプロパティを消す", "記録したクラスを解除する。記録が無ければこのモジュールのクラスを解除する"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    # 生やした値を消してから、クラスを逆順に解除する
    for owner, name in ((bpy.types.Scene, "dressup_chara"), (bpy.types.Material, "chara_color")):
        if hasattr(owner, name):
            delattr(owner, name)
    # ファイルを開き直すと記録が消えるので、その場合はこのモジュールのクラスを対象にする
    classes = bpy.app.driver_namespace.pop("dressup_chara_classes", []) or [DU_OT_chara, DU_PT_chara]
    for c in reversed(classes):
        if c.is_registered:
            bpy.utils.unregister_class(c)
