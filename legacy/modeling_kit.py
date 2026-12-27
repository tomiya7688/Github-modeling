"""Modeling Kit: ベースモデル生成とモデリング補助ツール。"""
bl_info = {
    "name": "Modeling Kit",
    "author": "Claude",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "3Dビュー > サイドバー(N) > Kit",
    "category": "Mesh",
}

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector


# ---------- 部品 ----------

def _link(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _ball(bm, center, radii):
    m = Matrix.Translation(center) @ Matrix.Diagonal((*radii, 1.0))
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=m)


def _capsule(bm, a, b, ra, rb):
    """a から b へ、太さ ra→rb の丸い棒。"""
    a, b = Vector(a), Vector(b)
    axis = b - a
    rot = axis.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=ra, radius2=rb,
                          depth=axis.length,
                          matrix=Matrix.Translation((a + b) / 2) @ rot)
    _ball(bm, a, (ra, ra, ra))
    _ball(bm, b, (rb, rb, rb))


def _remesh(ob, voxel, smooth=6):
    """重ねた部品を1つのなめらかなメッシュにまとめる。"""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    ob.data.remesh_voxel_size = voxel
    bpy.ops.object.voxel_remesh()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    ob.data.update()
    return ob


def body_metrics(height=1.2, heads=3.5):
    """素体の基準寸法。服や髪を合わせるときに使う。正面は -Y。"""
    h = height / heads                       # 頭の高さ
    rest = height - h                        # 首から下
    return {
        "head_h": h,
        "head_center": Vector((0, 0, height - h / 2)),
        "neck_z": rest,
        "shoulder_z": rest * 0.88,
        "waist_z": rest * 0.62,
        "hip_z": rest * 0.50,
        "shoulder_x": rest * 0.14,
        "hand_x": rest * 0.36,
        "hand_z": rest * 0.52,
        "leg_x": rest * 0.09,
        "rest": rest,
    }


def make_body(height=1.2, heads=3.5, name="BaseBody"):
    """簡素なマネキン型の全身素体。足裏が Z=0。"""
    m = body_metrics(height, heads)
    r, h = m["rest"], m["head_h"]
    bm = bmesh.new()
    _ball(bm, m["head_center"], (h * 0.46, h * 0.44, h * 0.50))
    _capsule(bm, (0, 0, m["shoulder_z"]), (0, 0, m["neck_z"] + h * 0.15), r * 0.055, r * 0.055)
    _capsule(bm, (0, 0, m["waist_z"]), (0, 0, m["shoulder_z"] - r * 0.04), r * 0.10, r * 0.12)
    _capsule(bm, (0, 0, m["hip_z"]), (0, 0, m["waist_z"]), r * 0.12, r * 0.10)
    for s in (-1, 1):
        shoulder = (s * m["shoulder_x"], 0, m["shoulder_z"] - r * 0.03)
        hand = (s * m["hand_x"], 0, m["hand_z"])
        _capsule(bm, shoulder, hand, r * 0.055, r * 0.038)
        _ball(bm, hand, (r * 0.052, r * 0.040, r * 0.058))
        hip = (s * m["leg_x"], 0, m["hip_z"])
        ankle = (s * m["leg_x"], 0, r * 0.07)
        _capsule(bm, hip, ankle, r * 0.082, r * 0.050)
        _ball(bm, (s * m["leg_x"], -r * 0.04, r * 0.045), (r * 0.060, r * 0.10, r * 0.045))
    return _remesh(_link(name, bm), height / 160, smooth=4)


def make_head(size=0.35, name="BaseHead"):
    """丸顔の頭ベース（あご・鼻・耳つき）。原点は頭の中心。"""
    s = size
    bm = bmesh.new()
    _ball(bm, (0, 0, s * 0.04), (s * 0.45, s * 0.46, s * 0.46))
    _ball(bm, (0, -s * 0.08, -s * 0.14), (s * 0.36, s * 0.34, s * 0.30))
    _ball(bm, (0, -s * 0.44, -s * 0.08), (s * 0.04, s * 0.05, s * 0.035))
    for x in (-1, 1):
        _ball(bm, (x * s * 0.45, s * 0.02, -s * 0.06), (s * 0.05, s * 0.07, s * 0.11))
    return _remesh(_link(name, bm), s / 70, smooth=3)


def make_hand(size=0.2, name="BaseHand"):
    """5本指の手のベース。指は +Z 向き、原点は手首。"""
    s = size
    bm = bmesh.new()
    for x in (-0.13, -0.04, 0.05, 0.13):
        _capsule(bm, (0, 0, s * 0.05), (x * s, 0, s * 0.45), s * 0.11, s * 0.055)
    for x, length in ((-0.15, 0.30), (-0.05, 0.37), (0.06, 0.39), (0.17, 0.33)):
        _capsule(bm, (x * s * 0.9, 0, s * 0.45), (x * s * 1.3, 0, s * (0.45 + length)),
                 s * 0.050, s * 0.040)
    _capsule(bm, (-s * 0.10, 0, s * 0.18), (-s * 0.36, -s * 0.03, s * 0.44), s * 0.075, s * 0.048)
    return _remesh(_link(name, bm), s / 90, smooth=2)


# ---------- ツール ----------

def setup_mirror(ob):
    """X の負側を削除し、ミラーモディファイアで左右対称にする。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(1, 0, 0),
                           clear_inner=True)
    bm.to_mesh(ob.data)
    bm.free()
    mod = next((m for m in ob.modifiers if m.type == "MIRROR"), None)
    if mod is None:
        mod = ob.modifiers.new("Mirror", "MIRROR")
    mod.use_clip = True
    mod.use_mirror_merge = True
    return mod


def clean_transform(ob):
    """回転・拡大を適用し、原点を底面の中心に移す。"""
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    mw = ob.matrix_world.copy()
    children = [(c, c.matrix_world.copy()) for c in ob.children]
    ob.data.transform(mw)
    if mw.determinant() < 0:
        ob.data.flip_normals()
    co = [v.co for v in ob.data.vertices]
    if co:
        base = Vector(((min(v.x for v in co) + max(v.x for v in co)) / 2,
                       (min(v.y for v in co) + max(v.y for v in co)) / 2,
                       min(v.z for v in co)))
        ob.data.transform(Matrix.Translation(-base))
    else:
        base = mw.translation
    ob.parent = None
    ob.matrix_world = Matrix.Translation(base)
    bpy.context.view_layer.update()
    for child, matrix in children:
        child.matrix_world = matrix


def batch_rename(objects, prefix):
    """選んだオブジェクトを prefix_01, prefix_02 ... にする。"""
    objs = sorted(objects, key=lambda o: o.name)
    for i, o in enumerate(objs):
        o.name = f"__tmp_rename_{i}"
    for i, o in enumerate(objs, 1):
        o.name = f"{prefix}_{i:02d}"


def check_mesh(ob):
    """モデリング上の問題になりやすい箇所を数える。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    result = {
        "faces": len(bm.faces),
        "ngons": sum(len(f.verts) > 4 for f in bm.faces),
        "tris": sum(len(f.verts) == 3 for f in bm.faces),
        "non_manifold_edges": sum(not e.is_manifold for e in bm.edges),
        "loose_verts": sum(not v.link_edges for v in bm.verts),
    }
    bm.free()
    return result


def batch_export(objects, folder, formats=("GLB", "FBX", "STL")):
    """オブジェクトごとに書き出す。位置は原点に寄せない。"""
    os.makedirs(folder, exist_ok=True)
    view = bpy.context.view_layer
    selected, active = list(bpy.context.selected_objects), view.objects.active
    written = []
    for ob in objects:
        for o in view.objects:
            o.select_set(False)
        ob.select_set(True)
        view.objects.active = ob
        stem = os.path.join(folder, bpy.path.clean_name(ob.name))
        if "GLB" in formats:
            bpy.ops.export_scene.gltf(filepath=stem + ".glb", export_format="GLB",
                                      use_selection=True, export_apply=True)
            written.append(stem + ".glb")
        if "FBX" in formats:
            bpy.ops.export_scene.fbx(filepath=stem + ".fbx", use_selection=True)
            written.append(stem + ".fbx")
        if "STL" in formats:
            bpy.ops.wm.stl_export(filepath=stem + ".stl", export_selected_objects=True)
            written.append(stem + ".stl")
    for o in view.objects:
        o.select_set(o in selected)
    view.objects.active = active
    return written


def pixel_to_voxel(path, cell=10, size=0.01, depth=6, name="Voxel"):
    """ドット絵 (PNG/BMP) を厚みのあるボクセルモデルにする。

    cell: 元画像の何ピクセルを1マスにするか。外周につながる背景色と透明部分は抜く。
    """
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    if not w or not h:
        bpy.data.images.remove(img)
        raise ValueError(f"画像を読み込めません: {path}")
    px = list(img.pixels)
    bpy.data.images.remove(img)
    nx, ny = w // cell, h // cell

    def sample(i, j):                                   # j=0 が下
        k = ((j * cell + cell // 2) * w + i * cell + cell // 2) * 4
        return tuple(round(v * 255) for v in px[k:k + 4])

    grid = {(i, j): sample(i, j) for i in range(nx) for j in range(ny)}
    bg = grid[0, 0]
    outside = set()
    stack = [(i, j) for i, j in grid if i in (0, nx - 1) or j in (0, ny - 1)]
    while stack:
        p = stack.pop()
        if p in outside or p not in grid or not (grid[p][3] < 128 or grid[p] == bg):
            continue
        outside.add(p)
        i, j = p
        stack += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
    cells = {p: c[:3] for p, c in grid.items() if p not in outside and c[3] >= 128}
    if not cells:
        raise ValueError("描かれたマスがありません")

    mid = (min(i for i, _ in cells) + max(i for i, _ in cells) + 1) / 2
    low = min(j for _, j in cells)
    colors = sorted(set(cells.values()))
    verts, faces, index, mats = [], [], {}, []

    def vert(x, y, z):
        key = (x, y, z)
        if key not in index:
            index[key] = len(verts)
            verts.append(((x - mid) * size, (y - depth / 2) * size, (z - low) * size))
        return index[key]

    for (i, j), c in cells.items():
        quads = [[(i, 0, j), (i + 1, 0, j), (i + 1, 0, j + 1), (i, 0, j + 1)],
                 [(i + 1, depth, j), (i, depth, j), (i, depth, j + 1), (i + 1, depth, j + 1)]]
        if (i - 1, j) not in cells:
            quads.append([(i, depth, j), (i, 0, j), (i, 0, j + 1), (i, depth, j + 1)])
        if (i + 1, j) not in cells:
            quads.append([(i + 1, 0, j), (i + 1, depth, j), (i + 1, depth, j + 1), (i + 1, 0, j + 1)])
        if (i, j - 1) not in cells:
            quads.append([(i, depth, j), (i + 1, depth, j), (i + 1, 0, j), (i, 0, j)])
        if (i, j + 1) not in cells:
            quads.append([(i, 0, j + 1), (i + 1, 0, j + 1), (i + 1, depth, j + 1), (i, depth, j + 1)])
        for q in quads:
            faces.append([vert(*v) for v in q])
            mats.append(colors.index(c))

    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for c in colors:
        hexname = "Pixel_%02X%02X%02X" % c
        m = bpy.data.materials.get(hexname)
        if m is None:
            m = bpy.data.materials.new(hexname)
            if not m.node_tree:
                m.use_nodes = True
            lin = [v / 3294.6 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c]
            m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*lin, 1)
        me.materials.append(m)
    me.polygons.foreach_set("material_index", mats)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


# ---------- 画面 ----------

def _meshes(context):
    return [o for o in context.selected_objects if o.type == "MESH"]


class _Base:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"


class KIT_OT_add(_Base, bpy.types.Operator):
    bl_idname = "kit.add_base"
    bl_label = "ベースを追加"

    kind: bpy.props.EnumProperty(name="種類", items=[
        ("BODY", "全身", ""), ("HEAD", "頭", ""), ("HAND", "手", "")])
    height: bpy.props.FloatProperty(name="身長（全身）", default=1.2, min=0.2, max=3.0, unit="LENGTH")
    heads: bpy.props.FloatProperty(name="頭身（全身）", default=3.5, min=2.0, max=8.0)

    def execute(self, context):
        if self.kind == "BODY":
            ob = make_body(self.height, self.heads)
        else:
            ob = make_head() if self.kind == "HEAD" else make_hand()
        ob.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {"FINISHED"}


class KIT_OT_mirror(_Base, bpy.types.Operator):
    bl_idname = "kit.mirror"
    bl_label = "左右対称にする（-X側を削除）"

    def execute(self, context):
        for ob in _meshes(context):
            setup_mirror(ob)
        return {"FINISHED"}


class KIT_OT_clean(_Base, bpy.types.Operator):
    bl_idname = "kit.clean"
    bl_label = "回転・拡大を適用／原点を足元へ"

    def execute(self, context):
        for ob in _meshes(context):
            clean_transform(ob)
        return {"FINISHED"}


class KIT_OT_rename(_Base, bpy.types.Operator):
    bl_idname = "kit.rename"
    bl_label = "名前を一括変更"
    prefix: bpy.props.StringProperty(name="接頭辞", default="Part")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        batch_rename(context.selected_objects, self.prefix)
        return {"FINISHED"}


class KIT_OT_check(_Base, bpy.types.Operator):
    bl_idname = "kit.check"
    bl_label = "ポリゴンをチェック"

    def execute(self, context):
        for ob in _meshes(context):
            r = check_mesh(ob)
            self.report({"INFO"}, f"{ob.name}: 面{r['faces']} 三角{r['tris']} "
                        f"Nゴン{r['ngons']} 非多様体辺{r['non_manifold_edges']} "
                        f"孤立頂点{r['loose_verts']}")
        return {"FINISHED"}


class KIT_OT_export(_Base, bpy.types.Operator):
    bl_idname = "kit.export"
    bl_label = "一括書き出し (GLB/FBX/STL)"
    directory: bpy.props.StringProperty(subtype="DIR_PATH")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        files = batch_export(_meshes(context), bpy.path.abspath(self.directory))
        self.report({"INFO"}, f"{len(files)} ファイルを書き出しました")
        return {"FINISHED"}


class KIT_OT_voxel(_Base, bpy.types.Operator):
    bl_idname = "kit.voxel"
    bl_label = "ドット絵から立体を作る"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    cell: bpy.props.IntProperty(name="1マスのピクセル数", default=10, min=1)
    depth: bpy.props.IntProperty(name="厚み（マス）", default=6, min=1)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            pixel_to_voxel(bpy.path.abspath(self.filepath), self.cell, depth=self.depth)
        except (RuntimeError, ValueError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class KIT_PT_panel(bpy.types.Panel):
    bl_label = "Modeling Kit"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Kit"

    def draw(self, context):
        col = self.layout.column()
        for kind, label in (("BODY", "全身の素体"), ("HEAD", "頭"), ("HAND", "手")):
            col.operator("kit.add_base", text=label + "を追加").kind = kind
        col.separator()
        for op in ("kit.mirror", "kit.clean", "kit.rename", "kit.check", "kit.export", "kit.voxel"):
            col.operator(op)


CLASSES = (KIT_OT_add, KIT_OT_mirror, KIT_OT_clean, KIT_OT_rename,
           KIT_OT_check, KIT_OT_export,
           KIT_OT_voxel, KIT_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
