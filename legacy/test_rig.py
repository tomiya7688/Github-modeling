"""rig.py の検査。blender -b --factory-startup --python-exit-code 1 --python test_rig.py"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mmd_base as mb
import hq_body as hq
import rig


# {
#   "責務": { "build": "素体と頭を作る" },
#   "処理": ["初期化して作る"],
#   "引数": { "cls": "素体のクラス", "sizes": "体型の指定" },
#   "戻り値": { "b": "素体", "head": "頭" }
# }
def build(cls, **sizes):
    mb.reset(threads=1)
    b = cls(pose=mb.A_POSE, **sizes)
    head = mb.Head(b, mb.face_texture("F", size=128))
    return b, head


# {
#   "責務": { "weights": "頂点ごとのウェイト表と骨名を返す" },
#   "処理": ["頂点グループを行列にする"],
#   "引数": { "ob": "対象" },
#   "戻り値": { "W": "頂点数x骨数の表", "names": "骨名" }
# }
def weights(ob):
    """(頂点数 x 骨) のウェイトと骨名。"""
    names = [g.name for g in ob.vertex_groups]
    W = np.zeros((len(ob.data.vertices), len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    return W, names


# {
#   "責務": { "check_weights": "ウェイトが正しいことを調べる" },
#   "処理": ["全頂点の合計が1で4本以内か確かめる"],
#   "引数": { "arm": "アーマチュア", "objects": "対象の一覧" },
#   "戻り値": []
# }
def check_weights(arm, objects):
    for ob in objects:
        W, names = weights(ob)
        assert len(names), ob.name
        total = W.sum(1)
        assert total.min() > 0, (ob.name, "ウェイトの無い頂点", int((total == 0).sum()))
        assert np.abs(total - 1).max() < 1e-3, (ob.name, total.min(), total.max())
        assert (W > 0).sum(1).max() <= 4, ob.name
        assert all(n in arm.data.bones for n in names), (ob.name, names)
        assert any(m.type == "ARMATURE" and m.object == arm for m in ob.modifiers), ob.name


# {
#   "責務": { "posed": "ポーズ適用後の頂点座標を返す" },
#   "処理": ["輪郭線を隠す", "評価後の形を読む"],
#   "引数": { "ob": "対象" },
#   "戻り値": { "co": "頂点座標の配列" }
# }
def posed(ob):
    mod = ob.modifiers.get("Outline")
    if mod:
        mod.show_viewport = False
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(-1, 3)


# {
#   "責務": { "inside": "点がメッシュの中か判定する" },
#   "処理": ["3方向の交差回数の多数決を取る"],
#   "引数": { "bvh": "当たり判定の木", "p": "点" },
#   "戻り値": { "hit": "中なら真" }
# }
def inside(bvh, p):
    """点がメッシュの中か (3方向の交差回数の多数決)。"""
    votes = 0
    for d in (Vector((1, 0.013, 0.007)), Vector((0.011, 1, 0.017)), Vector((0.019, 0.005, 1))):
        d.normalize()
        origin, n = Vector(p), 0
        while True:
            hit = bvh.ray_cast(origin, d)[0]
            if hit is None:
                break
            n += 1
            origin = hit + d * 1e-6
        votes += n % 2
    return votes >= 2


# {
#   "責務": { "check_joints": "関節が素体の中にあることを調べる" },
#   "処理": ["各関節の始点を内外判定する"],
#   "引数": { "b": "素体" },
#   "戻り値": []
# }
def check_joints(b):
    bvh = BVHTree.FromObject(b.obj, bpy.context.evaluated_depsgraph_get())
    J = rig.joints(b)
    out = [n for n, (head, _, _) in J.items()
           if n not in ("root", "center") and not inside(bvh, head)]
    assert not out, ("素体の外にある関節", b.params, out)


# {
#   "責務": { "check_bend": "関節を曲げた時の動きを調べる" },
#   "処理": ["レストで形が同じか確かめる", "1本ずつ曲げて動く範囲を確かめる"],
#   "引数": { "b": "素体", "arm": "アーマチュア" },
#   "戻り値": []
# }
def check_bend(b, arm):
    """各関節を曲げると、その骨より先の頂点が動き、離れた頂点は動かない。"""
    rest = posed(b.obj)
    assert np.abs(rest - rig._coords(b.obj, b.obj.matrix_world.inverted())).max() < 2e-3 * b.k, \
        "レストで形が変わる"
    J = rig.joints(b)
    for name in rig.DEFORM:
        rig.reset_pose(arm)
        head, tail, _ = J[name]
        axis = (tail - head).orthogonal().normalized()
        rig.rotate(arm, name, axis, 40)
        move = np.linalg.norm(posed(b.obj) - rest, axis=1)
        need = 5 if name.startswith(("thumb", "f_", "toe")) else 100
        assert (move > 0.002 * b.k).sum() >= need, (name, int((move > 0.002 * b.k).sum()))
        side = name[-1]
        if name.startswith(("forearm", "hand", "thumb", "f_", "shin", "foot", "toe")):
            other = rest[:, 0] * (1 if side == "L" else -1) < -0.02 * b.k
            assert move[other].max() < 0.004 * b.k, (name, "反対側が動く", move[other].max())
            assert move[rest[:, 2] > 1.21 * b.k].max() < 0.004 * b.k, (name, "首が動く")
    rig.reset_pose(arm)


# {
#   "責務": { "stretch": "ポーズでの辺の伸びを測る" },
#   "処理": ["曲げる前後の辺長の比を取る"],
#   "引数": { "b": "素体", "arm": "アーマチュア", "fn": "ポーズを付ける処理" },
#   "戻り値": { "ratio": "99.5 パーセンタイルの伸び" }
# }
def stretch(b, arm, fn):
    """ポーズを付けたときの辺の伸び (99.5 パーセンタイル)。裂けの目安。"""
    e = np.empty(len(b.obj.data.edges) * 2, int)
    b.obj.data.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    length = lambda co: np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
    rig.reset_pose(arm)
    a = length(posed(b.obj))
    fn()
    r = length(posed(b.obj)) / np.maximum(a, 1e-6)
    rig.reset_pose(arm)
    return float(np.percentile(r, 99.5))


# {
#   "責務": { "_check_stretch": "大きく曲げても辺が伸びすぎないことを調べる" },
#   "処理": ["膝・肘・股・肩を曲げて伸びを測る"],
#   "引数": { "cls": "素体のクラス", "sizes": "体型の指定", "b": "素体", "arm": "アーマチュア" },
#   "戻り値": []
# }
def _check_stretch(cls, sizes, b, arm):
    for label, fn in (("knee", lambda: rig.bend(arm, "shin.L", (0, 1, 0), 100)),
                      ("elbow", lambda: rig.bend(arm, "forearm.L", (0, -1, 0), 100)),
                      ("hip", lambda: rig.bend(arm, "thigh.L", (0, -1, 0), 90)),
                      ("shoulder", lambda: rig.bend(arm, "upper_arm.L", (0, 0, 1), 110))):
        r = stretch(b, arm, fn)
        print(f"STRETCH {cls.__name__} {label} {sizes}: {r:.2f}")
        assert r < 2.6, (label, r)


# {
#   "責務": { "check_sizes": "体型を変えても骨とウェイトが成立することを調べる" },
#   "処理": ["関節", "ウェイト", "曲げ", "伸び", "頭の骨の位置"],
#   "引数": {},
#   "戻り値": []
# }
def check_sizes():
    cases = [{}, {"height": 1.30, "head": 1.15}, {"height": 1.70, "shoulder": 1.3, "hips": 1.3},
             {"thigh_upper": 1.4, "thigh_lower": 0.8, "shin": 1.3, "foot": 1.3},
             {"bust": 1.5, "waist": 0.8, "shoulder": 0.8}]
    for cls in (mb.Body, hq.HQBody):
        for sizes in cases:
            b, head = build(cls, **sizes)
            check_joints(b)
            arm = rig.add_rig(b)
            meshes = [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]
            check_weights(arm, meshes)
            check_bend(b, arm)
            _check_stretch(cls, sizes, b, arm)
            J = rig.joints(b)
            assert abs(J["head"][1].z - (b.chin_z + b.head_h * 0.92)) < 1e-5
            print("OK", cls.__name__, sizes)


# {
#   "責務": { "_check_ik": "足の IK を調べる" },
#   "処理": ["レストで一致し動かすと追従して膝が前へ曲がることを確かめる"],
#   "引数": { "arm": "mmd 名のアーマチュア" },
#   "戻り値": []
# }
def _check_ik(arm):
    ankle = arm.pose.bones["左足首"].head.copy()
    ik = arm.pose.bones["左足ＩＫ"]
    assert (ankle - ik.head).length < 2e-3, ("レストで IK がずれる", (ankle - ik.head).length)
    rig.rotate(arm, "center", (1, 0, 0), 0)
    ik.matrix = ik.matrix.Translation((0, -0.08, 0.20)) @ ik.matrix
    bpy.context.view_layer.update()
    assert (arm.pose.bones["左足首"].head - ik.head).length < 0.01, (arm.pose.bones["左足首"].head, ik.head)
    knee = arm.pose.bones["左ひざ"].head
    assert knee.y < -0.04, ("ひざは前へ曲がる", knee)
    rig.reset_pose(arm)


# {
#   "責務": { "_check_rename": "骨名の体系を切り替えてもウェイトが変わらないことを調べる" },
#   "処理": ["3体系に切り替えて比べる"],
#   "引数": { "b": "素体", "head": "頭", "arm": "アーマチュア" },
#   "戻り値": []
# }
def _check_rename(b, head, arm):
    before, _ = weights(b.obj)
    for scheme, expect in (("vrchat", ("Hips", "Spine", "Chest", "LeftUpperArm", "RightLittleDistal")),
                           ("blender", ("hips", "upper_arm.L", "f_pinky.03.R")),
                           ("mmd", ("下半身", "右ひじ"))):
        rig.set_scheme(arm, scheme)
        assert all(n in arm.data.bones for n in expect), (scheme, [x.name for x in arm.data.bones])
        check_weights(arm, [b.obj, head.obj])
        after, _ = weights(b.obj)
        assert np.allclose(before, after), scheme
        if scheme == "vrchat":
            assert arm.data.bones["Hips"].parent is None and "Root" not in arm.data.bones


# {
#   "責務": { "check_scheme_ik": "ボーン名の切り替えと IK を調べる" },
#   "処理": ["mmd 名で作る", "骨と親子を確かめる", "IK", "改名"],
#   "引数": {},
#   "戻り値": []
# }
def check_scheme_ik():
    b, head = build(mb.Body)
    arm = rig.add_rig(b, scheme="mmd", ik=True)
    for n in ("全ての親", "センター", "上半身", "上半身2", "下半身", "首", "頭", "左肩", "左腕", "左ひじ",
              "左手首", "右親指０", "右人指１", "左小指３", "左足", "左ひざ", "左足首", "左つま先", "左足ＩＫ"):
        assert n in arm.data.bones, n
    assert arm.data.bones["上半身"].parent.name == "センター"
    check_weights(arm, [b.obj, head.obj])
    _check_ik(arm)
    _check_rename(b, head, arm)
    print("OK scheme / IK")


# {
#   "責務": { "_check_t_arm": "T ポーズの片腕を調べる" },
#   "処理": ["腕が水平で手のひらが下かを確かめる"],
#   "引数": { "b": "素体", "arm": "アーマチュア", "s": "左右の名前", "x": "左右の符号" },
#   "戻り値": []
# }
def _check_t_arm(b, arm, s, x):
    for stem in ("upper_arm", "forearm"):
        pb = rig.bone(arm, f"{stem}.{s}")
        d = (pb.tail - pb.head).normalized()
        assert d.x * x > 0.999, (stem, s, d)
    pb = rig.bone(arm, f"hand.{s}")
    assert (pb.tail - pb.head).normalized().x * x > 0.97, ("手は水平", s)
    pb = rig.bone(arm, f"hand.{s}")
    n = (pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()) @ b.hand_frame(x)[2]
    assert n.z < -0.98, ("手のひらは下", s, n)


# {
#   "責務": { "check_t_a_pose": "T と A のポーズ切り替えを調べる" },
#   "処理": ["T にして両腕を確かめる", "A に戻すと元の形になる"],
#   "引数": {},
#   "戻り値": []
# }
def check_t_a_pose():
    for cls in (mb.Body, hq.HQBody):
        b, head = build(cls)
        arm = rig.add_rig(b)
        rest = posed(b.obj)
        rig.set_arm_pose(arm, "T")
        for s, x in rig.SIDES:
            _check_t_arm(b, arm, s, x)
        rig.set_arm_pose(arm, "A")
        assert np.abs(posed(b.obj) - rest).max() < 2e-3, "A ポーズはレストと同じ"
        print("OK T/A", cls.__name__)


# {
#   "責務": { "_check_skirt": "スカートが腿に従い腕では動かないことを調べる" },
#   "処理": ["腿と腕を曲げて頂点の移動を測る"],
#   "引数": { "b": "素体", "arm": "アーマチュア" },
#   "戻り値": []
# }
def _check_skirt(b, arm):
    skirt = bpy.data.objects["Skirt"]
    rest = posed(skirt)
    rig.bend(arm, "thigh.L", (0, -1, 0), 80)
    move = np.linalg.norm(posed(skirt) - rest, axis=1)
    assert move.max() > 0.03 and move[rest[:, 2] > 0.90 * b.k].max() < 0.01, "スカートが腿に従う"
    rig.reset_pose(arm)
    rig.bend(arm, "upper_arm.L", (0, 0, 1), 90)
    assert np.linalg.norm(posed(skirt) - rest, axis=1).max() < 1e-3, "腕でスカートが動く"


# {
#   "責務": { "check_outfits": "着せ替えた服にもウェイトが付くことを調べる" },
#   "処理": ["基本の服とメイド服を着せる", "スカートを確かめる"],
#   "引数": {},
#   "戻り値": []
# }
def check_outfits():
    import girl_maid

    for cls in (mb.Body, hq.HQBody):
        b, head = build(cls)
        arm = rig.add_rig(b)
        mb.register_outfit("basic", hq.basic_outfit if cls is hq.HQBody else (
            lambda body: mb.skin_layer(body, "Inner", mb.toon("In", (240, 240, 250)), 0.3, 1.1)))
        col = rig.wear(arm, b, "basic")
        check_weights(arm, list(col.objects))
        col = rig.wear(arm, b, "maid")
        check_weights(arm, list(col.objects))
        _check_skirt(b, arm)
        print("OK outfit", cls.__name__)


# {
#   "責務": { "check_ui": "画面の操作を調べる" },
#   "処理": ["登録して骨の追加と腕ポーズを呼ぶ"],
#   "引数": {},
#   "戻り値": []
# }
def check_ui():
    b, head = build(hq.HQBody)
    rig.register()
    bpy.context.view_layer.objects.active = b.obj
    assert bpy.ops.mmd.add_rig(scheme="vrchat", ik=True) == {"FINISHED"}
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    assert rig.body_of(b.obj).__class__ is hq.HQBody
    check_weights(arm, [b.obj, head.obj])
    assert bpy.ops.mmd.arm_pose(style="T") == {"FINISHED"}
    rig.unregister()


# {
#   "責務": { "main": "rig.py の検査を順に行う" },
#   "処理": ["体型", "改名と IK", "T と A", "着せ替え", "画面"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    check_sizes()
    check_scheme_ik()
    check_t_a_pose()
    check_outfits()
    check_ui()
    print("ALL OK")


main()
