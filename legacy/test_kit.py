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

# {
#   "責務": { "top_bottom": "ワールド座標の最高点と最低点を返す" },
#   "処理": ["全頂点の Z を調べる"],
#   "引数": { "ob": "対象" },
#   "戻り値": { "range": "(最高, 最低)" }
# }
def top_bottom(ob):
    z = [(ob.matrix_world @ v.co).z for v in ob.data.vertices]
    return max(z), min(z)


# {
#   "責務": { "check_bases": "素体・頭・手が正しい大きさで閉じていることを調べる" },
#   "処理": ["頭身ごとに全身を調べる", "頭と手を調べる"],
#   "引数": {},
#   "戻り値": []
# }
def check_bases():
    for heads in (2.5, 3.5, 6.0):
        body = kit.make_body(1.2, heads)
        top, bottom = top_bottom(body)
        assert abs(top - 1.2) < 0.05 and abs(bottom) < 0.03, (heads, top, bottom)
        r = kit.check_mesh(body)
        assert r["non_manifold_edges"] == 0 and r["loose_verts"] == 0, (heads, r)
    for ob in (kit.make_head(), kit.make_hand()):
        assert kit.check_mesh(ob)["non_manifold_edges"] == 0, ob.name


# {
#   "責務": { "check_mirror": "左右対称化を調べる" },
#   "処理": ["2回掛けても1つのミラーになることを確かめる"],
#   "引数": {},
#   "戻り値": { "head": "調べた頭" }
# }
def check_mirror():
    head = kit.make_head(name="M")
    mod = kit.setup_mirror(head)
    kit.setup_mirror(head)
    assert min(v.co.x for v in head.data.vertices) > -1e-4
    assert len([m for m in head.modifiers if m.type == "MIRROR"]) == 1 and mod.use_clip
    return head


# {
#   "責務": { "check_clean": "変換の適用を調べる" },
#   "処理": ["動かした手を整える", "形が保たれ原点が足元か確かめる"],
#   "引数": {},
#   "戻り値": { "hand": "調べた手" }
# }
def check_clean():
    hand = kit.make_hand(name="C")
    hand.location, hand.scale, hand.rotation_euler = (1, 2, 3), (-2, 1, 1), (0.3, 0, 0)
    bpy.context.view_layer.update()
    before = top_bottom(hand)
    kit.clean_transform(hand)
    assert tuple(hand.scale) == (1, 1, 1)
    assert all(abs(a - b) < 1e-4 for a, b in zip(before, top_bottom(hand)))
    assert abs(min(v.co.z for v in hand.data.vertices)) < 1e-4
    return hand


# {
#   "責務": { "check_tools": "改名・操作・書き出しを調べる" },
#   "処理": ["改名する", "操作を呼ぶ", "3形式で書き出す"],
#   "引数": { "hand": "手", "head": "頭" },
#   "戻り値": []
# }
def check_tools(hand, head):
    kit.batch_rename([hand, head], "Part")
    assert {hand.name, head.name} == {"Part_01", "Part_02"}
    assert bpy.ops.kit.add_base(kind="HEAD") == {"FINISHED"}
    assert bpy.ops.kit.check() == {"FINISHED"}
    with tempfile.TemporaryDirectory() as d:
        files = kit.batch_export([hand], d)
        assert len(files) == 3 and all(os.path.getsize(f) > 100 for f in files), files


# {
#   "責務": { "_make_dot_image": "外周が黒く中央に黒い目がある試験画像を作る" },
#   "処理": ["5x5 の画素を作る", "PNG で保存する"],
#   "引数": { "folder": "保存先" },
#   "戻り値": { "path": "画像のパス" }
# }
def _make_dot_image(folder):
    img = bpy.data.images.new("dot", 5, 5, alpha=True)
    px = []
    for j in range(5):
        for i in range(5):
            ring = 1 <= i <= 3 and 1 <= j <= 3
            c = 1.0 if ring and (i, j) != (2, 2) else 0.0
            px += [c, c, c, 1.0]
    img.pixels = px
    img.filepath_raw, img.file_format = os.path.join(folder, "dot.png"), "PNG"
    img.save()
    return img.filepath_raw


# {
#   "責務": { "check_voxel": "ドット絵の立体化を調べる" },
#   "処理": ["外周の黒は抜き内側の黒は残ることを確かめる"],
#   "引数": {},
#   "戻り値": []
# }
def check_voxel():
    with tempfile.TemporaryDirectory() as d:
        vox = kit.pixel_to_voxel(_make_dot_image(d), cell=1, size=1.0, depth=2)
        assert tuple(round(v) for v in vox.dimensions) == (3, 2, 3), vox.dimensions[:]
        assert len(vox.data.materials) == 2
        assert kit.check_mesh(vox)["non_manifold_edges"] == 0


# {
#   "責務": { "main": "Modeling Kit の検査を順に行う" },
#   "処理": ["空のシーンで登録する", "素体・ミラー・適用・ツール・ドット絵を調べる"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    kit.register()
    check_bases()
    head = check_mirror()
    hand = check_clean()
    check_tools(hand, head)
    check_voxel()
    print("ALL TESTS PASSED")


main()
