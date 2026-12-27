"""参照 VRM と生成した素体を同じ視点・同じ調子で描き、上下に並べた比較画像を作る。

    blender -b -t 2 --factory-startup --python-exit-code 1 \
        --python .claude/skills/anime-model/compare.py -- <参照.vrm> <出力フォルダ>

出力: compare_face.png / compare_body.png (上=参照, 下=生成), expressions.png (開き・閉じ目・笑い・あいうえお)
      detail.png (髪を外した横と斜めの耳・あご)
"""
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path[:0] = [str(Path(str(Path(__file__).resolve().parents[3])) / d) for d in ("tools", "legacy", "kit", "characters", "hair")]
import gen_base as gb  # noqa: E402


def unlit(mat):
    """Principled を同じ色と透過の発光材質に置き換える (VRM0 は最初から発光材質で読まれ、そのまま使う)"""
    nt = mat.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if p is None:
        return
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    em = nt.nodes.new("ShaderNodeEmission")
    if p.inputs["Base Color"].is_linked:
        nt.links.new(p.inputs["Base Color"].links[0].from_socket, em.inputs["Color"])
    else:
        em.inputs["Color"].default_value = p.inputs["Base Color"].default_value
    shader = em.outputs[0]
    if p.inputs["Alpha"].is_linked:
        tr, ms = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(p.inputs["Alpha"].links[0].from_socket, ms.inputs["Fac"])
        nt.links.new(tr.outputs[0], ms.inputs[1])
        nt.links.new(shader, ms.inputs[2])
        shader = ms.outputs[0]
    nt.links.new(shader, out.inputs["Surface"])


def render_reference(vrm, tmp, height):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    glb = Path(tmp) / "ref.glb"
    shutil.copy(vrm, glb)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    for ob in bpy.context.scene.objects:
        if ob.type == "ARMATURE" or ob.name.startswith("Icosphere"):
            ob.hide_render = True
        elif ob.type == "MESH":
            for mat in ob.data.materials:
                unlit(mat)
    gb.render(tmp, "ref", height, front_sign=1)  # VRM0 は Blender では +Y が正面


def stack(rows, path):
    """rows: 画像パスの二次元配列。numpy で貼り合わせる (PIL 不要)"""
    def load(p):
        im = bpy.data.images.load(str(p))
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        bpy.data.images.remove(im)
        return a.reshape(h, w, 4)[::-1]

    sheet = np.concatenate([np.concatenate([load(p) for p in r], axis=1) for r in rows], axis=0)[::-1]
    out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
    out.pixels.foreach_set(np.ascontiguousarray(sheet).ravel())
    out.filepath_raw, out.file_format = str(path), "PNG"
    out.save()


def main():
    vrm, out = sys.argv[sys.argv.index("--") + 1:]
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    height = 1.625  # 参照 (Sendagaya_Shino) の身長に合わせる。別の参照なら変える
    with tempfile.TemporaryDirectory() as tmp:
        render_reference(vrm, tmp, height)
        gb.P.height = height
        bpy.ops.wm.read_factory_settings(use_empty=True)
        body, *_ = gb.build()
        gb.check(body)
        gb.render(tmp, "gen", height)
        for name, views in (("compare_face", ("face_front", "face_34", "face_side")),
                            ("compare_body", ("body_front", "body_side", "body_back"))):
            stack([[Path(tmp) / f"{k}_{v}.png" for v in views] for k in ("ref", "gen")], out / f"{name}.png")

        for ob in bpy.context.scene.objects:
            if ob.name.startswith("hair"):
                ob.hide_render = True
        side = {"face_side": gb.VIEWS["face_side"], "face_34": gb.VIEWS["face_34"], "face_front": gb.VIEWS["face_front"]}
        gb.render(tmp, "detail", height, views=side)
        stack([[Path(tmp) / f"detail_{v}.png" for v in side]], out / "detail.png")
        faces = {k: gb.VIEWS[k] for k in ("face_front", "face_34")}
        states = (("open", []), ("blink", ["Blink"]), ("joy", ["Blink_L", "Joy_mouth"]),
                  *((v, [v]) for v in gb.VOWELS))
        for name, keys in states:
            for ob in bpy.context.scene.objects:
                sk = ob.data.shape_keys if ob.type == "MESH" else None
                for key in (sk.key_blocks[1:] if sk else []):
                    key.value = 1.0 if key.name in keys else 0.0
            gb.render(tmp, name, height, views=faces, samples=8)
        stack([[Path(tmp) / f"{n}_{v}.png" for n, _ in states] for v in faces], out / "expressions.png")


if __name__ == "__main__":
    main()
