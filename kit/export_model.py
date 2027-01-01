# 今の見た目を Unity / VRChat 向けの FBX に書き出す。元のシーンは変えず、写しを整えて出す。
#
# 使い方 (画面): 着せ替えパネルの「書き出し」で保存先を選んでボタンを押す
# 使い方 (コマンド): blender -b model.blend --python kit/export_model.py -- out/model.fbx
#
# ===== このファイルの地図 =====
# export_fbx: 全体の流れ (対象を選ぶ → 写す → 整える → 書き出す → 片付ける)
#   targets → prepare_mesh (隠れた肌と輪郭線を除く) → export_atlas (画像を1枚に) → export_shapes (表情の名前)
# DU_OT_export / DU_PT_export: 画面のボタンと欄
import importlib
import json
import os
import sys

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import export_atlas
import export_shapes

# 画像を置くフォルダ (FBX の隣に作る)
TEXTURE_DIR = "textures"
# 元の名前を一時的に空けるための目印
HIDDEN_NAME = "_du_src"


# ===== 対象を選ぶ =====
# {
#   "責務": {"targets": "書き出すメッシュを選ぶ"},
#   "処理": ["表示中で、骨に付いているメッシュを集める"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"objs": "メッシュの一覧"}
# }
def targets(arm):
    # 隠している衣装は出さない。骨に付かない物 (照明の目印など) も出さない
    return [o for o in bpy.context.view_layer.objects
            if o.type == "MESH" and o.visible_get() and not o.hide_render and
            (o.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers))]


# ===== 形を整える =====
# {
#   "責務": {"prepare_mesh": "写したメッシュから、書き出しに要らない物を除く"},
#   "処理": ["Mask で隠れている頂点を消す", "輪郭線などのモディファイアを外す", "使っていない材質の枠を詰める"],
#   "引数": {"ob": "写したオブジェクト"},
#   "戻り値": []
# }
def prepare_mesh(ob):
    # 服に隠れる肌は画面でも Mask で消しているので、同じように消す (表情キーは残る)
    for m in ob.modifiers:
        if m.type != "MASK" or not m.show_render or m.vertex_group not in ob.vertex_groups:
            continue
        group = ob.vertex_groups[m.vertex_group].index
        inside = {v.index for v in ob.data.vertices if any(g.group == group and g.weight > 0 for g in v.groups)}
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        drop = [v for v in bm.verts if (v.index in inside) == m.invert_vertex_group]
        bmesh.ops.delete(bm, geom=drop, context="VERTS")
        bm.to_mesh(ob.data)
        bm.free()
    # 骨の追従だけを残す。輪郭線は行き先のシェーダーで付ける
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    # 面が使っている材質だけを残して番号を振り直す
    me = ob.data
    index = [0] * len(me.polygons)
    me.polygons.foreach_get("material_index", index)
    used = sorted(set(index))
    mats = [me.materials[i] for i in used if i < len(me.materials)]
    me.materials.clear()
    for m in mats:
        me.materials.append(m)
    remap = {old: new for new, old in enumerate(used)}
    me.polygons.foreach_set("material_index", [remap[i] for i in index])
    me.update()


# {
#   "責務": {"join_meshes": "顔以外のメッシュを1つにまとめる"},
#   "処理": ["表情キーがいちばん多いメッシュ (顔) を除いて結合する"],
#   "引数": {"copies": "写したオブジェクトの一覧"},
#   "戻り値": {"objs": "結合後の一覧"}
# }
def join_meshes(copies):
    # 顔は表情を付けるので分けておく。ほかは分かれていると行き先で描画の回数が増える
    face = max(copies, key=lambda o: len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0)
    rest = [o for o in copies if o != face]
    if len(rest) < 2:
        return copies
    bpy.ops.object.select_all(action="DESELECT")
    for o in rest:
        o.select_set(True)
    # 体を受け側にする (名前の無い時は先頭)
    base = next((o for o in rest if o.name == "Body"), rest[0])
    bpy.context.view_layer.objects.active = base
    bpy.ops.object.join()
    return [face, base]


# ===== 全体の流れ =====
# {
#   "責務": {"export_fbx": "今の見た目を FBX にする"},
#   "処理": ["対象を写す", "写しの形と材質を整える", "骨と写しだけを書き出す", "写しを消して名前を戻す"],
#   "引数": {"path": "保存先の .fbx"},
#   "戻り値": {"report": "メッシュ数・材質数・面数の辞書"}
# }
def export_fbx(path):
    path = os.path.abspath(path)
    folder = os.path.join(os.path.dirname(path), TEXTURE_DIR)
    os.makedirs(folder, exist_ok=True)
    arm = next(o for o in bpy.context.view_layer.objects if o.type == "ARMATURE")
    sources = targets(arm)
    # 開いたままの Blender でも、直した内容が使われるように読み直す
    importlib.reload(export_atlas)
    importlib.reload(export_shapes)
    with open(os.path.join(HERE, "export_model.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    coll = bpy.data.collections.new("du_export")
    bpy.context.scene.collection.children.link(coll)
    copies, materials, images, renamed = [], [], [], []
    before = set(bpy.data.meshes)
    try:
        for src in sources:
            # 書き出し先で同じ名前になるように、元の名前を一時的に空ける
            name = src.name
            src.name = name + HIDDEN_NAME
            renamed.append((src, name))
            ob = src.copy()
            ob.data = src.data.copy()
            ob.name = name
            coll.objects.link(ob)
            copies.append(ob)
            prepare_mesh(ob)
        # 画像は結合の前にまとめる (UV の名前がメッシュごとに違うため)
        materials, images, count = export_atlas.build(copies, cfg, os.path.join(folder, "atlas.png"))
        copies = join_meshes(copies)
        # 表情キーを持つ顔に名前を付けて、表情と口の形を足す
        shapes = 0
        for o in copies:
            if o.data.shape_keys and any(k.name.startswith("target_") for k in o.data.shape_keys.key_blocks):
                export_shapes.name_keys(o)
                shapes += export_shapes.add_mixed(o, {**cfg["表情の名前"], **cfg["口の形"]})
        bpy.ops.object.select_all(action="DESELECT")
        for o in copies + [arm]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        # モディファイアを適用すると表情キーが消えるので、適用しない。末端の余分な骨は足さない
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                                 use_mesh_modifiers=False, add_leaf_bones=False, bake_anim=False,
                                 mesh_smooth_type="FACE", apply_scale_options="FBX_SCALE_ALL",
                                 path_mode="RELATIVE")
        report = {"meshes": len(copies), "materials": count, "shapes": shapes,
                  "faces": sum(len(o.data.polygons) for o in copies)}
    finally:
        # 途中で失敗しても、元のシーンに戻す
        for o in list(coll.objects):
            bpy.data.objects.remove(o)
        for mesh in [m for m in bpy.data.meshes if m not in before]:
            bpy.data.meshes.remove(mesh)
        for m in materials:
            bpy.data.materials.remove(m)
        for i in images:
            bpy.data.images.remove(i)
        bpy.data.collections.remove(coll)
        for src, name in renamed:
            src.name = name
    return report


# ===== 画面 =====
# {
#   "責務": {"DU_OT_export": "書き出しボタン"},
#   "フィールド": {},
#   "処理": ["保存先に書き出して結果を知らせる"]
# }
class DU_OT_export(bpy.types.Operator):
    bl_idname = "dressup.export_fbx"
    bl_label = "FBX を書き出す"

    # {
    #   "責務": {"execute": "書き出しを実行する"},
    #   "処理": ["保存先を確かめる", "export_fbx を呼ぶ"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "実行結果"}
    # }
    def execute(self, context):
        path = bpy.path.abspath(context.scene.du_export_path)
        # "//" は保存済みの blend の場所を指すので、未保存だと決まらない
        if context.scene.du_export_path.startswith("//") and not bpy.data.filepath:
            self.report({"ERROR"}, "先に blend を保存するか、保存先を選んでください")
            return {"CANCELLED"}
        r = export_fbx(path)
        self.report({"INFO"}, "書き出しました: メッシュ %d / 材質 %d / 面 %d" % (r["meshes"], r["materials"], r["faces"]))
        return {"FINISHED"}


# {
#   "責務": {"DU_PT_export": "書き出しのパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し"},
#   "処理": ["保存先の欄とボタンを描く"]
# }
class DU_PT_export(bpy.types.Panel):
    bl_idname = "DU_PT_export"
    bl_label = "書き出し (Unity / VRChat)"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "着せ替え"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "欄を描く"}, "処理": ["保存先とボタン"],
    #   "引数": {"context": "Blender のコンテキスト"}, "戻り値": []
    # }
    def draw(self, context):
        col = self.layout.column()
        col.prop(context.scene, "du_export_path", text="保存先")
        col.operator("dressup.export_fbx")


CLASSES = (DU_OT_export, DU_PT_export)


# {
#   "責務": {"register": "欄を登録する"}, "処理": ["前の登録を外してから登録する"],
#   "引数": {}, "戻り値": []
# }
def register():
    unregister()
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.du_export_path = bpy.props.StringProperty(default="//export/model.fbx", subtype="FILE_PATH")
    bpy.app.driver_namespace["dressup_export_classes"] = list(CLASSES)


# {
#   "責務": {"unregister": "登録を外す"}, "処理": ["控えておいたクラスを外す"],
#   "引数": {}, "戻り値": []
# }
def unregister():
    for c in reversed(bpy.app.driver_namespace.pop("dressup_export_classes", [])):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass


# コマンドから実行した時は、開いている blend をそのまま書き出す
if __name__ == "__main__" and "--" in sys.argv:
    print("EXPORT", export_fbx(sys.argv[sys.argv.index("--") + 1]))
