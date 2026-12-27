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

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "hq", "body")
BG = (150, 155, 165)


# {
#   "責務": { "sheet": "複数の構図を撮って1枚に並べる" },
#   "処理": ["1枚ずつ撮る", "横に並べる", "途中の画像を消す"],
#   "引数": { "name": "出力ファイル名", "shots": "構図ごとの指定", "size": "画像の大きさ", "common": "共通の撮影指定" },
#   "戻り値": []
# }
def sheet(name, shots, size, **common):
    paths = []
    for i, kw in enumerate(shots):
        paths.append(os.path.join(OUT, f"_{i}.png"))
        mb.shoot(paths[-1], size=size, **{**common, **kw})
    _join_and_remove(paths, name)


# {
#   "責務": { "_join_and_remove": "画像を横に並べて元を消す" },
#   "処理": ["並べた画像を作る", "元の画像を削除する"],
#   "引数": { "paths": "元画像の一覧", "name": "出力ファイル名" },
#   "戻り値": []
# }
def _join_and_remove(paths, name):
    mb.side_by_side(paths, os.path.join(OUT, name))
    for p in paths:
        os.remove(p)


# {
#   "責務": { "body_views": "全身を4方向から撮る指定を返す" },
#   "処理": ["正面・斜め・横・後ろを並べる"],
#   "引数": {},
#   "戻り値": { "views": "撮影指定の一覧" }
# }
def body_views():
    return [{"view": v} for v in ("front", "angle", "side", "back")]


# {
#   "責務": { "_clay_material": "形を見るための灰色材質を作る" },
#   "処理": ["灰色でつやを抑えた材質にする"],
#   "引数": {},
#   "戻り値": { "m": "材質" }
# }
def _clay_material():
    m = bpy.data.materials.new("Clay")
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.32, 0.32, 0.33, 1)
    p.inputs["Roughness"].default_value = 0.6
    return m


# {
#   "責務": { "_add_sun": "陰影を出す太陽光を足す" },
#   "処理": ["太陽光を作って斜めに向ける"],
#   "引数": {},
#   "戻り値": []
# }
def _add_sun():
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    bpy.context.scene.collection.objects.link(sun)
    sun.data.energy = 2.6
    sun.rotation_euler = (math.radians(45), 0, math.radians(-30))


# {
#   "責務": { "_shoot_clay_parts": "手・胸・足・腰の寄りを撮る" },
#   "処理": ["各部位を狙った構図を並べる"],
#   "引数": { "b": "素体" },
#   "戻り値": []
# }
def _shoot_clay_parts(b):
    w, d, _, _ = b.hand_frame(1)
    k = b.k
    sheet("clay_parts.png", [
        {"view": 25, "target": w + d * 0.05, "frame": 0.15},
        {"view": 90, "target": w + d * 0.05, "frame": 0.15},
        {"view": 30, "target": Vector((0.07, 0, 1.1 * k)), "frame": 0.34},
        {"view": 55, "target": Vector((0.04, 0, 0.07)), "frame": 0.3, "elev": 18},
        {"view": 160, "target": Vector((0, 0, 0.76 * k)), "frame": 0.4}], (600, 600), bg=BG)


# {
#   "責務": { "_wire_material": "かごの線の黒い材質を作る" },
#   "処理": ["黒い材質を作る"],
#   "引数": {},
#   "戻り値": { "line": "材質" }
# }
def _wire_material():
    line = bpy.data.materials.new("Wire")
    line.use_nodes = True
    line.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    return line


# {
#   "責務": { "_shoot_cage": "細分前の四角面のかごを線付きで撮る" },
#   "処理": ["素体を隠す", "かごを作りワイヤーを付ける", "撮る"],
#   "引数": { "b": "表示中の素体", "clay_mat": "灰色材質" },
#   "戻り値": []
# }
def _shoot_cage(b, clay_mat):
    cage = hq.HQBody(subdiv=0, name="Cage", pose=mb.A_POSE)     # 四角面のかごの線
    b.obj.hide_render = True
    cage.obj.data.materials[0] = clay_mat
    cage.obj.data.materials.append(_wire_material())
    wire = cage.obj.modifiers.new("Wire", "WIREFRAME")
    wire.thickness, wire.use_replace, wire.material_offset = 0.0009, False, 1
    sheet("cage.png", [{"view": "front"}, {"view": "angle"}, {"view": "back"}], (600, 1100), bg=BG)


# {
#   "責務": { "clay": "灰色の素体で形の確認画像を出す" },
#   "処理": ["素体と光を用意する", "全身・部位・かごを撮る"],
#   "引数": {},
#   "戻り値": []
# }
def clay():
    mb.reset(samples=12, threads=1)
    b = hq.HQBody(pose=mb.A_POSE)
    m = _clay_material()
    b.obj.data.materials[0] = m
    _add_sun()
    sheet("clay.png", body_views(), (500, 950), bg=BG)
    _shoot_clay_parts(b)
    _shoot_cage(b, m)


# {
#   "責務": { "_shoot_variant": "指定体型で着衣の1枚を撮る" },
#   "処理": ["素体と頭を作る", "服を着せる", "撮る"],
#   "引数": { "i": "番号", "sizes": "体型の指定" },
#   "戻り値": { "path": "画像パス" }
# }
def _shoot_variant(i, sizes):
    mb.reset(samples=12, threads=1)
    b = hq.HQBody(pose=mb.A_POSE, **sizes)
    mb.Head(b, mb.face_texture("HQCheckFace", mouth="smile", hair_shadow=False, size=512))
    mb.outline_all()
    mb.register_outfit("Basic", hq.basic_outfit)
    mb.wear(b, "Basic")
    path = os.path.join(OUT, f"_v{i}.png")
    mb.shoot(path, "angle", (500, 950), target=Vector((0, 0, 0.84)), frame=1.75)
    return path


# {
#   "責務": { "variants": "体型を変えた着衣を並べて撮る" },
#   "処理": ["体型ごとに撮る", "横に並べる"],
#   "引数": {},
#   "戻り値": []
# }
def variants():
    """体型を変えたときの着衣を並べる (追従と突き抜けの目視用)。"""
    paths = []
    for i, sizes in enumerate(({}, {"bust": 1.35, "hips": 1.25, "thigh_upper": 1.25},
                               {"shoulder": 1.25, "waist": 1.3, "shin": 1.3, "foot": 1.25},
                               {"height": 1.65, "head": 0.9, "underbust": 0.85, "thigh_lower": 0.8})):
        paths.append(_shoot_variant(i, sizes))
    _join_and_remove(paths, "variants.png")


# {
#   "責務": { "_add_check_head": "確認用の頭と短い髪を付ける" },
#   "処理": ["顔を付ける", "髪の下地を付ける", "輪郭線を付ける"],
#   "引数": { "b": "素体" },
#   "戻り値": []
# }
def _add_check_head(b):
    head = mb.Head(b, mb.face_texture("HQCheckFace", mouth="smile", hair_shadow=False))
    hair = mb.toon("HQCheckHair", (96, 70, 66), (68, 48, 52))
    mb.hair_cap(head, hair, front=0.80, side=0.30, back=0.10)
    mb.outline_all()


# {
#   "責務": { "finished": "完成状態の素肌と着衣を撮る" },
#   "処理": ["素体と頭を作る", "素肌を撮る", "服を着せて撮る"],
#   "引数": {},
#   "戻り値": []
# }
def finished():
    mb.reset(samples=12, threads=1)
    b = hq.HQBody(pose=mb.A_POSE)
    _add_check_head(b)
    sheet("skin.png", body_views(), (500, 950))
    mb.register_outfit("Basic", hq.basic_outfit)
    mb.wear(b, "Basic")
    sheet("dressed.png", body_views(), (500, 950))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    clay()
    finished()
    variants()
