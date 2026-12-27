"""メイド (girl_maid.py) の VRChat 向け軽量版を書き出す。Blender 版のファイルは一切変えない。

blender -b -t 1 --factory-startup --python-exit-code 1 --python export_vrc.py -- [--compare] [--cull-body]

  (既定)        output/vrc/maid_vrc.glb, .fbx, maid_vrc_atlas.png, maid_vrc_shade.png
  --cull-body   肌に密着する服 (ブラウス・帯・靴下) の下の素体面を消す。着せ替え不可になるので
                別ファイル (maid_vrc_cull.*)。付けなければ素体は全身の面を残す。
  --compare     元と軽量版を同じカメラで撮り output/vrc/cmp_*.png に並べる (左=元, 右=軽量)

作り方: 部品はすべて mb.loft の格子なので、ポリゴン削減ではなく格子の間引きで作り直す。
素体と頭だけ Decimate。厚み (Solidify) は胸元と襟のフリル以外で外す (Unity 側は両面表示にする)。輪郭線はシェーダーで出すので
面に含めない。メッシュ 1 個・材質 1 個 (色は 1 枚のアトラス)。骨は入っていない。

面数の上限は VRChat の性能ランク (PC Good/Medium/Poor = 三角形 70,000):
https://creators.vrchat.com/avatars/avatar-performance-ranking-system/
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import girl_maid as gm
import mmd_base as mb

OUT = os.path.join(HERE, "output", "vrc")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
LIMIT = 70000                     # PC の三角形上限
BODY_RATIO, HEAD_RATIO = 0.14, 0.23
TIGHT = ("Blouse", "Waist", "Sock")

LOW = False
GRID = {}                         # 名前 -> (断面の列, 周方向に閉じるか)
_loft, _body_build = mb.loft, mb.Body._build


def _record_loft(name, rings, mat=None, cap=True, closed=True, **kw):
    ob = _loft(name, rings, mat, cap, closed, **kw)
    GRID[ob.name] = ([[Vector(v) for v in r] for r in rings], closed, cap)
    return ob


def _decimate(ob, ratio):
    """モディファイアを使わず先に適用できるよう、bmesh ではなく演算子で間引く。"""
    mod = ob.modifiers.new("Low", "DECIMATE")
    mod.ratio = ratio
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)


def _low_body_build(self):
    # 服を着せる前に素体を間引く (靴下は素体から切り出すので、面がずれず食い込まない)
    ob = _body_build(self)
    if LOW:
        _decimate(ob, BODY_RATIO)
    return ob


mb.loft = _record_loft
mb.Body._build = _low_body_build


def pick(n, m, closed):
    """0..n-1 から m 個を等間隔に選ぶ。"""
    if m >= n:
        return list(range(n))
    if closed:
        return [round(i * n / m) % n for i in range(m)]
    return [round(i * (n - 1) / (m - 1)) for i in range(m)]


def plan(base, R, n, closed):
    """部品ごとの (残す断面の番号, 残す周方向の番号)。"""
    r = lambda m: pick(R, m, False)
    c = lambda m: pick(n, m, closed)
    half = lambda lo: r(max(lo, round(R * 0.5)))
    around = c(max(6, n // 2))
    if base == "Strand":
        return r(max(9, round(R * 0.40))), c(8)
    if base == "Frill":                                   # 波 1 つを 10 -> 5 分割、幅方向 5 -> 2
        return r(R // 2 + 1), [0, 2, 5]
    if base in ("Skirt", "Petticoat"):
        return r(10), c(96)
    if base == "Apron":
        return r(33), c(7)
    if base == "Blouse":
        return r(13), c(40)
    if base == "Waist":
        return r(4), c(40)
    if base.startswith("Candy"):                          # 大きくて顔の横に来るので少し細かく
        return r(5), c(28)
    if base == "Heart":
        return r(5), c(20)
    if base == "HairCap":
        return r(12), c(40)
    if base == "Puff":                                    # 14 本のしわを 1 本 3 点で残す
        return r(10), c(42)
    if base == "Bow" and n == 24:                         # しわの影の面 (1,10,13,22) は残す
        return ([0, 2, 3, 5, 7, 8, 10, 13, 15],
                [0, 1, 2, 4, 6, 8, 10, 11, 12, 13, 14, 16, 18, 20, 22, 23])
    if base == "Ribbon":
        return half(8), [0, 3, 6]
    return half(4), around


def on_white(ob, b):
    """胸元と襟のフリル。白地に白なので、厚みを外すと輪郭線が出ず見えなくなる。厚みを残す。"""
    vs = [v.co / b.k for v in ob.data.vertices]
    return (ob.name.startswith("Frill") and max(abs(v.x) for v in vs) < 0.07
            and all(0.97 < v.z < 1.25 for v in vs))


def outer_surface(ob, half):
    """外す厚みの半分だけ外へ出し、胴の服の重なり順を元と同じに保つ。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    moved = {v: v.co + v.normal * (half if v.normal.xy.dot(v.co.xy) >= 0 else -half) for v in bm.verts}
    for v, co in moved.items():
        v.co = co
    bm.to_mesh(ob.data)
    bm.free()


def rebuild(ob):
    """記録した格子を間引いてメッシュを作り直す (面の材質は元の面から引き継ぐ)。"""
    rings, closed, cap = GRID[ob.name]
    base = ob.name.split(".")[0]
    R, n = len(rings), len(rings[0])
    I, K = plan(base, R, n, closed)
    mats = list(ob.data.materials)
    old = [p.material_index for p in ob.data.polygons]
    nk = n if closed else n - 1
    verts = [rings[i][k] for i in I for k in K]
    m = len(K)
    faces, fm = [], []
    for a in range(len(I) - 1):
        for b in range(m if closed else m - 1):
            c = (b + 1) % m
            faces.append((a * m + b, a * m + c, (a + 1) * m + c, (a + 1) * m + b))
            i0 = (I[a] + I[a + 1]) // 2
            k1 = K[c] if K[c] > K[b] else K[c] + n
            k0 = ((K[b] + k1 - 1) // 2) % n
            fm.append(old[min(i0 * nk + min(k0, nk - 1), len(old) - 1)])
    ends = []
    if cap and closed:
        ends = [(0, sum(rings[0], Vector()) / n, True), ((len(I) - 1) * m, sum(rings[-1], Vector()) / n, False)]
    elif base == "HairCap":
        ends = [((len(I) - 1) * m, sum(rings[-1], Vector()) / n + Vector((0, 0, 0.001)), False)]
    for start, center, rev in ends:
        j = len(verts)
        verts.append(center)
        for b in range(m):
            f = (start + b, start + (b + 1) % m, j)
            faces.append(f[::-1] if rev else f)
            fm.append(0)
    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    for f, mi in zip(faces, fm):
        if len({bv[i] for i in f}) == len(f) and bm.faces.get([bv[i] for i in f]) is None:
            face = bm.faces.new([bv[i] for i in f])
            face.material_index, face.smooth = mi, True
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(ob.name + "_low")
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    ob.data = me


def meshes():
    return [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]


def count_tris(objs):
    """輪郭線を除き、モディファイア適用後の三角形数。"""
    mods = [o.modifiers["Outline"] for o in objs if "Outline" in o.modifiers]
    for m in mods:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    total = 0
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        total += len(me.loop_triangles)
        ev.to_mesh_clear()
    for m in mods:
        m.show_viewport = True
    return total


def make(low, cull=False):
    global LOW
    LOW = low
    GRID.clear()
    b, head = gm.make_maid()
    sc = bpy.context.scene
    sc.render.threads_mode, sc.render.threads = "FIXED", 1
    if not low:
        return b, head
    for ob in meshes():
        if ob.name.split(".")[0] == "SkirtLine":          # 全面がスカートの内側で見えない
            bpy.data.objects.remove(ob)
            continue
        thick = 0.0
        if "Thick" in ob.modifiers and not on_white(ob, b):
            thick = ob.modifiers["Thick"].thickness
            ob.modifiers.remove(ob.modifiers["Thick"])
        if ob == head.obj:
            outline = ob.modifiers.get("Outline")
            if outline:
                ob.modifiers.remove(outline)
                ob.data.materials.pop()
            _decimate(ob, HEAD_RATIO)
            mb.outline(ob, ob["line"])
        elif ob != b.obj and ob.name in GRID:
            rebuild(ob)
            if ob.name.split(".")[0] in ("Blouse", "Waist", "Skirt", "Petticoat", "Apron"):
                outer_surface(ob, thick / 2)
    if cull:
        cull_body(b)
    return b, head


def cull_body(b):
    """密着した服の下の素体面を消す。境目に穴が見えないよう、縁の1周分は残す。"""
    verts, polys = [], []
    for o in meshes():
        if o.name.split(".")[0] in TIGHT:
            n = len(verts)
            verts += [v.co.copy() for v in o.data.vertices]
            polys += [[n + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(verts, polys)
    bm = bmesh.new()
    bm.from_mesh(b.obj.data)
    bm.normal_update()
    under = {v for v in bm.verts if tree.ray_cast(v.co, v.normal, 0.025 * b.k)[0] is not None}
    covered = {f for f in bm.faces if all(v in under for v in f.verts)}
    doomed = [f for f in covered if all(g in covered for v in f.verts for g in v.link_faces)]
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bm.to_mesh(b.obj.data)
    bm.free()


# ====================================================================
# 1 メッシュ・1 材質にまとめる
# ====================================================================
def merge_atlas(tag):
    """顔テクスチャ (左上 1024) と単色の色見本 (右半分) を 1 枚にし、全部品を結合する。"""
    size, cell = 2048, 128
    atlas = np.ones((size, size, 4), np.float32)
    shade = np.ones((size, size, 4), np.float32)
    objs = meshes()
    swatch = {}

    def color_uv(mat):
        if mat.name not in swatch:
            i = len(swatch)
            cx, cy = 1024 + (i % 8) * cell, (i // 8) * cell
            assert i < 8 * 16, "色が多すぎる"
            atlas[cy:cy + cell, cx:cx + cell, :3] = np.array(mat["base_rgb"], np.float32) / 255
            shade[cy:cy + cell, cx:cx + cell, :3] = np.array(mat["shadow_rgb"], np.float32) / 255
            swatch[mat.name] = ((cx + cell / 2) / size, (cy + cell / 2) / size)
        return swatch[mat.name]

    for o in objs:
        for mod in list(o.modifiers):
            if mod.name == "Outline":                     # 線はシェーダーで出すので書き出さない
                o.modifiers.remove(mod)
                o.data.materials.pop()
            else:
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.modifier_apply(modifier=mod.name)
        me = o.data
        mats = list(me.materials)
        src = me.uv_layers.active
        old = [tuple(d.uv) for d in src.data] if src else None
        while me.uv_layers:
            me.uv_layers.remove(me.uv_layers[0])
        uv = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            mat = mats[p.material_index]
            tex = next((x for x in mat.node_tree.nodes if x.type == "TEX_IMAGE"), None)
            if tex:
                w, h = tex.image.size
                assert (w, h) == (1024, 1024)
                a = np.empty(w * h * 4, np.float32)
                tex.image.pixels.foreach_get(a)
                face = a.reshape(h, w, 4)[..., :3]
                atlas[1024:, :1024, :3] = face
                ratio = np.array(mat["shadow_rgb"], np.float32) / np.array(mat["base_rgb"], np.float32)
                shade[1024:, :1024, :3] = face * ratio
                for li in p.loop_indices:
                    u, v = (min(max(c, 0.002), 0.998) for c in old[li])
                    uv.data[li].uv = (u * 0.5, v * 0.5 + 0.5)
            else:
                xy = color_uv(mat)
                for li in p.loop_indices:
                    uv.data[li].uv = xy

    images = []
    for name, data in (("maid_vrc_atlas", atlas), ("maid_vrc_shade", shade)):
        img = bpy.data.images.new(name + tag, size, size, alpha=True)
        img.pixels.foreach_set(data.ravel())
        img.filepath_raw = os.path.join(OUT, name + tag + ".png")
        img.file_format = "PNG"
        img.save()
        images.append(img)

    mat = bpy.data.materials.new("MaidVRC")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = images[0]
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(mat)
        for p in o.data.polygons:
            p.material_index = 0
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "MaidVRC"
    return ob


def export(tag):
    ob = merge_atlas(tag)
    path = os.path.join(OUT, "maid_vrc" + tag)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format="GLB", use_selection=True)
    bpy.ops.export_scene.fbx(filepath=path + ".fbx", use_selection=True, path_mode="COPY",
                             embed_textures=True, apply_scale_options="FBX_SCALE_ALL",
                             mesh_smooth_type="FACE", add_leaf_bones=False)
    ob.data.calc_loop_triangles()
    n = len(ob.data.loop_triangles)
    print(f"VRC {path}.glb: 三角形 {n}, メッシュ 1, 材質 {len(ob.data.materials)}")
    assert n <= LIMIT, f"上限超え {n} > {LIMIT}"


# ====================================================================
# 見比べ
# ====================================================================
def shots(prefix, frames):
    bpy.context.scene.cycles.samples = 12
    for name, (view, size, target, frame) in frames.items():
        mb.shoot(os.path.join(OUT, f"{prefix}_{name}.png"), view, size, target=target, frame=frame)


def main():
    os.makedirs(OUT, exist_ok=True)
    cull = "--cull-body" in ARGS
    tag = "_cull" if cull else ""
    frames = {}
    if "--compare" in ARGS:
        b, head = make(False)
        lo, hi = mb.bounds()
        mid = Vector(((lo.x + hi.x) / 2, 0, (lo.z + hi.z) / 2))
        for name, view in (("front", "front"), ("angle", 32), ("side", "side"), ("back", "back")):
            frames[name] = (view, (600, 900), mid, (hi.z - lo.z) * 1.08)
        frames["face"] = (8, (700, 700), head.center + Vector((0, 0, -0.012)), 0.45 * b.hk)
        frames["waist"] = (20, (700, 700), Vector((0, 0, 0.82 * b.k)), 0.55)
        print("ORIGINAL 三角形", count_tris(meshes()))
        shots("orig", frames)
    b, head = make(True, cull)
    print("LOW 三角形", count_tris(meshes()))
    groups = {}
    for o in meshes():
        key = o.users_collection[0].name + "/" + o.name.split(".")[0]
        groups[key] = groups.get(key, 0) + count_tris([o])
    for key, v in sorted(groups.items(), key=lambda kv: -kv[1]):
        print("LOWPART", key, v)
    if frames:
        shots("low" + tag, frames)
        for name in frames:
            mb.side_by_side([os.path.join(OUT, f"orig_{name}.png"), os.path.join(OUT, f"low{tag}_{name}.png")],
                            os.path.join(OUT, f"cmp{tag}_{name}.png"))
    export(tag)


if __name__ == "__main__":
    main()
