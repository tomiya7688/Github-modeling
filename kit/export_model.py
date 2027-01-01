# 今の見た目を Unity / VRChat 向けの FBX に書き出す。元のシーンは変えず、写しを整えて出す。
#
# 使い方 (画面): 着せ替えパネルの「書き出し」で保存先を選んでボタンを押す
# 使い方 (コマンド): blender -b model.blend --python kit/export_model.py -- out/model.fbx
#
# ===== このファイルの地図 =====
# export_fbx: 全体の流れ (対象を選ぶ → 写す → 整える → 書き出す → 片付ける)
#   targets → prepare_mesh (隠れた肌と輪郭線を除く) → convert_material (画像の材質にする)
# DU_OT_export / DU_PT_export: 画面のボタンと欄
import colorsys
import os
import sys

import bmesh
import bpy
import numpy as np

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


# ===== 材質を画像の材質にする =====
# {
#   "責務": {"base_color": "トゥーン材質の元の色を取り出す"},
#   "処理": ["影の混ぜ合わせを探し、明るい側につながる色を取る"],
#   "引数": {"mat": "材質"},
#   "戻り値": {"found": "(画像か None, 線形の色)。トゥーン材質でなければ None"}
# }
def base_color(mat):
    if not mat.use_nodes:
        return None

    # {
    #   "責務": {"source": "入力につながる元のソケットを返す"},
    #   "処理": ["リンクの出力側を返す"],
    #   "引数": {"socket": "入力"},
    #   "戻り値": {"out": "出力ソケットか None"}
    # }
    def source(socket):
        return socket.links[0].from_socket if socket.links else None

    for n in mat.node_tree.nodes:
        if n.type != "MIX" or n.data_type != "RGBA" or n.blend_type != "MIX":
            continue
        # 影の混ぜ合わせは「A = 元の色 × 影の色」「B = 元の色」の形になっている
        a, b = source(n.inputs[6]), source(n.inputs[7])
        if not a or not b or a.node.type != "MIX" or a.node.blend_type != "MULTIPLY" or source(a.node.inputs[6]) != b:
            continue
        tint = (1.0, 1.0, 1.0)
        # 色を掛けてある画像は、掛ける色も取る
        if b.node.type == "MIX" and b.node.blend_type == "MULTIPLY":
            tint = tuple(b.node.inputs[7].default_value)[:3]
            b = source(b.node.inputs[6])
        if b.node.type == "TEX_IMAGE":
            return b.node.image, tint
        if b.node.type == "RGB":
            return None, tuple(b.default_value)[:3]
    return None


# {
#   "責務": {"recolor": "画面で付けた色相・彩度・明るさを色に反映する"},
#   "処理": ["du_hsv ノードがあれば、同じ計算をする"],
#   "引数": {"mat": "材質", "rgb": "(N, 3) の線形の色"},
#   "戻り値": {"rgb": "変えた色"}
# }
def recolor(mat, rgb):
    node = mat.node_tree.nodes.get("du_hsv")
    if not node:
        return rgb
    hue = node.inputs["Hue"].default_value - 0.5
    sat, val = node.inputs["Saturation"].default_value, node.inputs["Value"].default_value
    # 同じ色が多いので、色の種類ごとに一度だけ計算する
    colors, inverse = np.unique(np.round(rgb, 3), axis=0, return_inverse=True)
    out = []
    for c in colors:
        h, s, v = colorsys.rgb_to_hsv(*c)
        out.append(colorsys.hsv_to_rgb((h + hue) % 1.0, min(max(s * sat, 0.0), 1.0), v * val))
    return np.array(out)[inverse.ravel()]


# {
#   "責務": {"to_srgb": "線形の色を画像の色にする"}, "処理": ["sRGB の式"],
#   "引数": {"c": "線形の値"}, "戻り値": {"c": "sRGB の値"}
# }
def to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


# {
#   "責務": {"save_image": "色を掛けた画像を PNG にする"},
#   "処理": ["画素を読んで色を掛ける", "保存して読み込み直せる画像を返す"],
#   "引数": {"mat": "材質", "image": "元の画像", "tint": "掛ける色", "path": "保存先"},
#   "戻り値": {"out": "新しい画像"}
# }
def save_image(mat, image, tint, path):
    w, h = image.size
    pixels = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(-1, 4)
    # 色を掛ける必要がある時だけ、線形の色に直して計算する
    if tuple(round(t, 4) for t in tint) != (1.0, 1.0, 1.0) or mat.node_tree.nodes.get("du_hsv"):
        c = pixels[:, :3]
        linear = np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))
        pixels[:, :3] = to_srgb(recolor(mat, linear * np.array(tint)))
    out = bpy.data.images.new(os.path.basename(path), w, h, alpha=True)
    out.pixels.foreach_set(pixels.astype(np.float32).ravel())
    out.filepath_raw, out.file_format = path, "PNG"
    out.save()
    return out


# {
#   "責務": {"convert_material": "FBX に色が入る材質を作る"},
#   "処理": ["元の色を取り出す", "Principled BSDF の材質にして色か画像をつなぐ"],
#   "引数": {"mat": "元の材質", "name": "新しい材質名", "folder": "画像の保存先"},
#   "戻り値": {"new": "材質と、作った画像 (無ければ None)"}
# }
def convert_material(mat, name, folder):
    found = base_color(mat)
    new = bpy.data.materials.new(name)
    new.use_nodes = True
    nt = new.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 1.0
    if not found:
        # トゥーンでない材質は、表示色だけ引き継ぐ
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        return new, None
    image, color = found
    if image is None:
        rgb = recolor(mat, np.array([color]))[0]
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
        new.diffuse_color = (*rgb, 1.0)
        return new, None
    out = save_image(mat, image, color, os.path.join(folder, name + ".png"))
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = out
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    return new, out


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
    coll = bpy.data.collections.new("du_export")
    bpy.context.scene.collection.children.link(coll)
    copies, materials, images, renamed = [], {}, [], []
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
            # 同じ材質は1回だけ変換する
            for i, mat in enumerate(ob.data.materials):
                if mat not in materials:
                    new, image = convert_material(mat, "mat_%02d" % len(materials), folder)
                    materials[mat] = new
                    images += [image] if image else []
                ob.data.materials[i] = materials[mat]
        # 結合すると写しの数が減るので、片付けの対象も入れ替える
        copies = join_meshes(copies)
        bpy.ops.object.select_all(action="DESELECT")
        for o in copies + [arm]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        # モディファイアを適用すると表情キーが消えるので、適用しない。末端の余分な骨は足さない
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                                 use_mesh_modifiers=False, add_leaf_bones=False, bake_anim=False,
                                 mesh_smooth_type="FACE", apply_scale_options="FBX_SCALE_ALL",
                                 path_mode="RELATIVE")
        report = {"meshes": len(copies), "materials": len(materials),
                  "faces": sum(len(o.data.polygons) for o in copies)}
    finally:
        # 途中で失敗しても、元のシーンに戻す
        for o in list(coll.objects):
            bpy.data.objects.remove(o)
        for mesh in [m for m in bpy.data.meshes if m not in before]:
            bpy.data.meshes.remove(mesh)
        for m in materials.values():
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
