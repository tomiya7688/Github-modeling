"""高精細版素体の確認画像を output/hq/body/ に出す。blender -b ... --python render_hq.py"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mmd_base as mb
import hq_body as hq

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output", "hq", "body")
BG = (150, 155, 165)


def sheet(name, shots, size, **common):
    paths = []
    for i, kw in enumerate(shots):
        paths.append(os.path.join(OUT, f"_{i}.png"))
        mb.shoot(paths[-1], size=size, **{**common, **kw})
    mb.side_by_side(paths, os.path.join(OUT, name))
    for p in paths:
        os.remove(p)


def body_views():
    return [{"view": v} for v in ("front", "angle", "side", "back")]


def clay():
    mb.reset(samples=12, threads=1)
    b = hq.HQBody(pose=mb.A_POSE)
    m = bpy.data.materials.new("Clay")
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.32, 0.32, 0.33, 1)
    p.inputs["Roughness"].default_value = 0.6
    b.obj.data.materials[0] = m
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    bpy.context.scene.collection.objects.link(sun)
    sun.data.energy = 2.6
    sun.rotation_euler = (math.radians(45), 0, math.radians(-30))
    sheet("clay.png", body_views(), (500, 950), bg=BG)
    w, d, _, _ = b.hand_frame(1)
    k = b.k
    sheet("clay_parts.png", [
        {"view": 25, "target": w + d * 0.05, "frame": 0.15},
        {"view": 90, "target": w + d * 0.05, "frame": 0.15},
        {"view": 30, "target": Vector((0.07, 0, 1.1 * k)), "frame": 0.34},
        {"view": 55, "target": Vector((0.04, 0, 0.07)), "frame": 0.3, "elev": 18},
        {"view": 160, "target": Vector((0, 0, 0.76 * k)), "frame": 0.4}], (600, 600), bg=BG)
    cage = hq.HQBody(subdiv=0, name="Cage", pose=mb.A_POSE)     # 四角面のかごの線
    b.obj.hide_render = True
    cage.obj.data.materials[0] = m
    line = bpy.data.materials.new("Wire")
    line.use_nodes = True
    line.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    cage.obj.data.materials.append(line)
    wire = cage.obj.modifiers.new("Wire", "WIREFRAME")
    wire.thickness, wire.use_replace, wire.material_offset = 0.0009, False, 1
    sheet("cage.png", [{"view": "front"}, {"view": "angle"}, {"view": "back"}], (600, 1100), bg=BG)


def variants():
    """体型を変えたときの着衣を並べる (追従と突き抜けの目視用)。"""
    paths = []
    for i, sizes in enumerate(({}, {"bust": 1.35, "hips": 1.25, "thigh_upper": 1.25},
                               {"shoulder": 1.25, "waist": 1.3, "shin": 1.3, "foot": 1.25},
                               {"height": 1.65, "head": 0.9, "underbust": 0.85, "thigh_lower": 0.8})):
        mb.reset(samples=12, threads=1)
        b = hq.HQBody(pose=mb.A_POSE, **sizes)
        mb.Head(b, mb.face_texture("HQCheckFace", mouth="smile", hair_shadow=False, size=512))
        mb.outline_all()
        mb.register_outfit("Basic", hq.basic_outfit)
        mb.wear(b, "Basic")
        paths.append(os.path.join(OUT, f"_v{i}.png"))
        mb.shoot(paths[-1], "angle", (500, 950), target=Vector((0, 0, 0.84)), frame=1.75)
    mb.side_by_side(paths, os.path.join(OUT, "variants.png"))
    for p in paths:
        os.remove(p)


def finished():
    mb.reset(samples=12, threads=1)
    b = hq.HQBody(pose=mb.A_POSE)
    head = mb.Head(b, mb.face_texture("HQCheckFace", mouth="smile", hair_shadow=False))
    hair = mb.toon("HQCheckHair", (96, 70, 66), (68, 48, 52))
    mb.hair_cap(head, hair, front=0.80, side=0.30, back=0.10)
    mb.outline_all()
    sheet("skin.png", body_views(), (500, 950))
    mb.register_outfit("Basic", hq.basic_outfit)
    mb.wear(b, "Basic")
    sheet("dressed.png", body_views(), (500, 950))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    clay()
    finished()
    variants()
