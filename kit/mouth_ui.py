# 着せ替え画面の「口の大きさ」の欄。計算は mouth.py、初期値は mouth.json。
#
# ===== このファイルの地図 =====
# DU_OT_mouth: 入れた値を反映するボタン / DU_OT_mouth_read: 今の値を欄に読み込む
# DU_PT_mouth: 欄
import importlib
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mouth


# {
#   "責務": {"_arm": "アーマチュアを探す"}, "処理": ["最初の1つを返す"],
#   "引数": {}, "戻り値": {"arm": "アーマチュアか None"}
# }
def _arm():
    return next((o for o in bpy.context.view_layer.objects if o.type == "ARMATURE"), None)


# {
#   "責務": {"DU_OT_mouth": "口の大きさを反映するボタン"},
#   "フィールド": {},
#   "処理": ["欄の値で顔を作り直す"]
# }
class DU_OT_mouth(bpy.types.Operator):
    bl_idname = "dressup.mouth_apply"
    bl_label = "この大きさにする"
    bl_options = {"UNDO"}

    # {
    #   "責務": {"execute": "反映する"}, "処理": ["mouth.refresh を呼ぶ"],
    #   "引数": {"context": "Blender のコンテキスト"}, "戻り値": {"status": "実行結果"}
    # }
    def execute(self, context):
        importlib.reload(mouth)
        s = context.scene
        if not mouth.refresh(_arm(), 横幅=s.du_mouth_width, 縦幅=s.du_mouth_height):
            self.report({"WARNING"}, "口のある顔が見つかりません")
        return {"FINISHED"}


# {
#   "責務": {"DU_OT_mouth_read": "今の値を欄に読み込むボタン"},
#   "フィールド": {},
#   "処理": ["保存した値か初期値を欄に入れる"]
# }
class DU_OT_mouth_read(bpy.types.Operator):
    bl_idname = "dressup.mouth_read"
    bl_label = "今の値を読み込む"

    # {
    #   "責務": {"execute": "欄を今の値にする"}, "処理": ["mouth.get の値を入れる"],
    #   "引数": {"context": "Blender のコンテキスト"}, "戻り値": {"status": "実行結果"}
    # }
    def execute(self, context):
        size = mouth.get(_arm())
        context.scene.du_mouth_width, context.scene.du_mouth_height = size["横幅"], size["縦幅"]
        return {"FINISHED"}


# {
#   "責務": {"DU_PT_mouth": "口の大きさの欄"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["横幅と縦幅の欄とボタンを描く"]
# }
class DU_PT_mouth(bpy.types.Panel):
    bl_idname = "DU_PT_mouth"
    bl_label = "口の大きさ"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "着せ替え"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "欄を描く"}, "処理": ["今の値の表示、入力欄、ボタン"],
    #   "引数": {"context": "Blender のコンテキスト"}, "戻り値": []
    # }
    def draw(self, context):
        col = self.layout.column()
        arm = _arm()
        if not arm:
            return
        size = mouth.get(arm)
        col.label(text="今: 横幅 %.2f / 縦幅 %.2f (1.0 が素体のまま)" % (size["横幅"], size["縦幅"]))
        col.operator("dressup.mouth_read")
        col.prop(context.scene, "du_mouth_width", text="横幅")
        col.prop(context.scene, "du_mouth_height", text="縦幅")
        col.operator("dressup.mouth_apply")


CLASSES = (DU_OT_mouth, DU_OT_mouth_read, DU_PT_mouth)


# {
#   "責務": {"register": "欄を登録する"}, "処理": ["前の登録を外してから登録し、欄の値を初期値にする"],
#   "引数": {}, "戻り値": []
# }
def register():
    unregister()
    for c in CLASSES:
        bpy.utils.register_class(c)
    first = mouth.config()["初期値"]
    bpy.types.Scene.du_mouth_width = bpy.props.FloatProperty(default=first["横幅"], step=1, precision=2)
    bpy.types.Scene.du_mouth_height = bpy.props.FloatProperty(default=first["縦幅"], step=1, precision=2)
    bpy.app.driver_namespace["dressup_mouth_classes"] = list(CLASSES)


# {
#   "責務": {"unregister": "登録を外す"}, "処理": ["控えておいたクラスを外す"],
#   "引数": {}, "戻り値": []
# }
def unregister():
    for c in reversed(bpy.app.driver_namespace.pop("dressup_mouth_classes", [])):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
