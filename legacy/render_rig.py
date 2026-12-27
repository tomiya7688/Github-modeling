"""骨を入れた素体とメイド服のポーズ確認画像を output/rig/ に出す。

blender -b --factory-startup --python-exit-code 1 --python render_rig.py
    [-- --only pop_body,pop_maid,hq_body,hq_maid --poses t,a,arms,sit,walk,twist --out DIR --blend DIR]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb
import rig

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


OUT = opt("--out", os.path.join(HERE, "output", "rig"))
V = Vector
DOWN, UP, FWD, BACK = (0, 0, -1), (0, 0, 1), (0, -1, 0), (0, 1, 0)


def pose_arms(a):
    for s, x in rig.SIDES:
        rig.bend(a, f"shoulder.{s}", UP, 12)
        rig.bend(a, f"upper_arm.{s}", UP, 95 if s == "L" else 130)
    rig.bend(a, "forearm.L", UP, 45)


def pose_sit(a):
    for s, x in rig.SIDES:
        rig.bend(a, f"thigh.{s}", FWD, 88)
        rig.bend(a, f"shin.{s}", DOWN, 90)
        rig.bend(a, f"upper_arm.{s}", FWD, 18)
        rig.bend(a, f"forearm.{s}", FWD, 45)


def pose_walk(a):
    rig.bend(a, "thigh.L", FWD, 32)
    rig.bend(a, "shin.L", BACK, 14)
    rig.bend(a, "thigh.R", BACK, 22)
    rig.bend(a, "shin.R", BACK, 40)
    rig.bend(a, "toe.R", UP, 25)
    rig.bend(a, "upper_arm.L", BACK, 28)
    rig.bend(a, "upper_arm.R", FWD, 34)
    rig.bend(a, "forearm.L", FWD, 20)
    rig.bend(a, "forearm.R", FWD, 45)


def pose_twist(a):
    rig.twist(a, "spine", 22)
    rig.twist(a, "chest", 22)
    rig.twist(a, "neck", -18)
    rig.twist(a, "head", -20)
    rig.bend(a, "upper_arm.L", FWD, 40)
    rig.bend(a, "forearm.L", UP, 100)
    rig.twist(a, "forearm.L", 60)
    rig.bend(a, "upper_arm.R", BACK, 25)
    for f in rig.FINGERS[1:]:
        for i in (1, 2, 3):
            rig.bend(a, f"{f}.0{i}.L", FWD, 30)


def pose_t(a):
    rig.set_arm_pose(a, "T")


POSES = {"t": pose_t, "a": None, "arms": pose_arms, "sit": pose_sit, "walk": pose_walk, "twist": pose_twist}
VIEWS = {"t": ("front", 40), "a": ("front", 40), "arms": ("front", 145), "sit": (35, 90), "walk": (35, 90),
         "twist": ("front", 35)}


def build(kind):
    """(素体, アーマチュア) を作る。kind: pop_body / pop_maid / hq_body / hq_maid。"""
    if kind.endswith("body"):
        mb.reset()
        if kind == "hq_body":
            import hq_body
            b = hq_body.HQBody(pose=mb.A_POSE)
        else:
            b = mb.Body(pose=mb.A_POSE)
        mb.Head(b, mb.face_texture("F", highlight=None, mouth="smile", hair_shadow=False, blush=0))
        mb.outline_all()
    elif kind == "pop_maid":
        import girl_maid
        b, _ = girl_maid.make_maid(pose=mb.A_POSE)
    else:
        import hq_girl
        hq_girl.POSE = mb.A_POSE
        b = hq_girl.build()[0]
    for ob in list(bpy.context.scene.collection.all_objects):     # A ポーズではキャンディを持たない
        if ob.name.startswith(("Stick", "Candy")):
            bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.cycles.samples = 8
    sc.render.threads_mode, sc.render.threads = "FIXED", 1
    return b, rig.add_rig(b)


def posed_bounds():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in bpy.context.scene.collection.all_objects:
        if o.type == "MESH" and not o.hide_render and not all(c.hide_render for c in o.users_collection):
            ev = o.evaluated_get(dg)
            pts += [ev.matrix_world @ V(c) for c in ev.bound_box]
    return (V([min(p[i] for p in pts) for i in range(3)]),
            V([max(p[i] for p in pts) for i in range(3)]))


def main():
    os.makedirs(OUT, exist_ok=True)
    names = opt("--poses", ",".join(POSES)).split(",")
    for kind in opt("--only", "pop_body,pop_maid,hq_body,hq_maid").split(","):
        b, a = build(kind)
        for name in names:
            rig.reset_pose(a)
            if POSES[name]:
                POSES[name](a)
            lo, hi = posed_bounds()
            target = (lo + hi) / 2
            frame = max(hi.z - lo.z, max(hi.x - lo.x, hi.y - lo.y) * 1.5) * 1.04
            paths = []
            for i, view in enumerate(VIEWS[name]):
                paths.append(os.path.join(OUT, f"_{kind}_{i}.png"))
                mb.shoot(paths[-1], view, (500, 750), target=target, frame=frame, elev=6)
            mb.side_by_side(paths, os.path.join(OUT, f"{kind}_{name}.png"))
            for p in paths:
                os.remove(p)
        if opt("--blend", None):
            rig.reset_pose(a)
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(opt("--blend", None), kind + ".blend"))


if __name__ == "__main__":
    main()
