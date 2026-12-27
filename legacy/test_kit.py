"""blender -b --factory-startup --python-exit-code 1 --python test_kit.py"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modeling_kit as kit

bpy.ops.wm.read_factory_settings(use_empty=True)
kit.register()


def top_bottom(ob):
    z = [(ob.matrix_world @ v.co).z for v in ob.data.vertices]
    return max(z), min(z)


for heads in (2.5, 3.5, 6.0):
    body = kit.make_body(1.2, heads)
    top, bottom = top_bottom(body)
    assert abs(top - 1.2) < 0.05 and abs(bottom) < 0.03, (heads, top, bottom)
    r = kit.check_mesh(body)
    assert r["non_manifold_edges"] == 0 and r["loose_verts"] == 0, (heads, r)

for ob in (kit.make_head(), kit.make_hand()):
    assert kit.check_mesh(ob)["non_manifold_edges"] == 0, ob.name

head = kit.make_head(name="M")
mod = kit.setup_mirror(head)
kit.setup_mirror(head)
assert min(v.co.x for v in head.data.vertices) > -1e-4
assert len([m for m in head.modifiers if m.type == "MIRROR"]) == 1 and mod.use_clip

hand = kit.make_hand(name="C")
hand.location, hand.scale, hand.rotation_euler = (1, 2, 3), (-2, 1, 1), (0.3, 0, 0)
bpy.context.view_layer.update()
before = top_bottom(hand)
kit.clean_transform(hand)
assert tuple(hand.scale) == (1, 1, 1)
assert all(abs(a - b) < 1e-4 for a, b in zip(before, top_bottom(hand)))
assert abs(min(v.co.z for v in hand.data.vertices)) < 1e-4

kit.batch_rename([hand, head], "Part")
assert {hand.name, head.name} == {"Part_01", "Part_02"}

assert bpy.ops.kit.add_base(kind="HEAD") == {"FINISHED"}
assert bpy.ops.kit.check() == {"FINISHED"}

with tempfile.TemporaryDirectory() as d:
    files = kit.batch_export([hand], d)
    assert len(files) == 3 and all(os.path.getsize(f) > 100 for f in files), files

# ドット絵: 外周の黒は抜き、内側の黒(目)は残す
with tempfile.TemporaryDirectory() as d:
    img = bpy.data.images.new("dot", 5, 5, alpha=True)
    px = []
    for j in range(5):
        for i in range(5):
            ring = 1 <= i <= 3 and 1 <= j <= 3
            c = 1.0 if ring and (i, j) != (2, 2) else 0.0
            px += [c, c, c, 1.0]
    img.pixels = px
    img.filepath_raw, img.file_format = os.path.join(d, "dot.png"), "PNG"
    img.save()
    vox = kit.pixel_to_voxel(img.filepath_raw, cell=1, size=1.0, depth=2)
    assert tuple(round(v) for v in vox.dimensions) == (3, 2, 3), vox.dimensions[:]
    assert len(vox.data.materials) == 2
    assert kit.check_mesh(vox)["non_manifold_edges"] == 0

print("ALL TESTS PASSED")
