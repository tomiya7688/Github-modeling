"""参照 VRM の顔と生成した顔を同じカメラで重ね、輪郭と部品の位置を mm で比べる。

    blender -b -t 2 --factory-startup --python-exit-code 1 \
        --python .claude/skills/anime-model/overlay.py -- <参照.vrm> <出力フォルダ>

髪と服を外し、正面・斜め35°・横で描く。overlay.png の段は 上から 参照 / 生成 / 半透明合成 / 輪郭線 (赤=参照, 緑=生成)。
続けて、部品ごとの色分け描画から外形と目・眉の位置の差を表にする。
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path[:0] = [str(Path(str(HERE.parents[2])) / d) for d in ("tools", "legacy", "kit", "characters", "hair")]
import gen_base as gb  # noqa: E402

spec = importlib.util.spec_from_file_location("cmp", HERE / "compare.py")
cmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cmp)

HEIGHT = 1.625
VIEWS = ("face_front", "face_34", "face_side")
CLASSES = {"skin": (1, 0, 0), "white": (0, 1, 0), "iris": (0, 0, 1), "lash": (1, 1, 0), "brow": (0, 1, 1),
           "mouth": (1, 0, 1)}


def classify(name):
    n = name.lower()
    if any(k in n for k in ("hair", "cloth", "extra", "outline")):
        return None
    if "white" in n:
        return "white"
    if "iris" in n or "hilite" in n or "highlight" in n:
        return "iris"
    if "brow" in n:
        return "brow"
    if "lash" in n or "eyeline" in n:
        return "lash"
    if any(k in n for k in ("mouth", "teeth", "tongue")):
        return "mouth"
    return "skin"


def flat(mat, cls):
    """部品を単色にする (抜きはそのまま)。cls が None なら透明"""
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    alpha = None
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED" and n.inputs["Alpha"].is_linked:
            alpha = n.inputs["Alpha"].links[0].from_socket
        if n.type == "TEX_IMAGE" and alpha is None and mat.name not in ("face", "eyewhite"):
            alpha = n.outputs["Alpha"]
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    if cls is None:
        nt.links.new(tr.outputs[0], out.inputs["Surface"])
        return
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*CLASSES[cls], 1)
    shader = em.outputs[0]
    if alpha is not None:
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.5
        nt.links.new(alpha, gt.inputs[0])
        ms = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(gt.outputs[0], ms.inputs["Fac"])
        nt.links.new(tr.outputs[0], ms.inputs[1])
        nt.links.new(shader, ms.inputs[2])
        shader = ms.outputs[0]
    nt.links.new(shader, out.inputs["Surface"])


def strip(mine):
    """髪と服を隠す"""
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        if ob.name.startswith(("hair", "Hair")):
            ob.hide_render = True
        if not mine:
            for mat in ob.data.materials:
                if any(k in mat.name for k in ("HAIR", "CLOTH")):
                    flat(mat, None)


def class_pass(tmp, prefix, front_sign):
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH":
            for mod in ob.modifiers:
                if mod.name == "outline":
                    mod.show_render = False
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.users and mat.name != "outline":
            flat(mat, classify(mat.name))
    bpy.context.scene.render.film_transparent = True  # 背景は黒・透明になる
    views = {v: gb.VIEWS[v] for v in VIEWS}
    bpy.context.scene.render.filter_size = 0.01
    gb.render(tmp, prefix, HEIGHT, front_sign=front_sign, views=views, samples=1)


def load(path):
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1].copy()


def save(arr, path):
    out = bpy.data.images.new("sheet", arr.shape[1], arr.shape[0], alpha=True)
    out.pixels.foreach_set(np.ascontiguousarray(arr[::-1], np.float32).ravel())
    out.filepath_raw, out.file_format = str(path), "PNG"
    out.save()


def masks(img):
    on = (img[..., :3] > 0.5) & (img[..., 3:] > 0.5)
    code = on[..., 0] * 1 + on[..., 1] * 2 + on[..., 2] * 4
    keys = {"skin": 1, "white": 2, "iris": 4, "lash": 3, "brow": 6, "mouth": 5}
    return {k: code == v for k, v in keys.items()}, code > 0


def edges(img):
    """部品の境目と外形の線"""
    _, any_ = masks(img)
    code = ((img[..., :3] > 0.5) & (img[..., 3:] > 0.5)) @ np.array([1, 2, 4])
    e = np.zeros(any_.shape, bool)
    e[:-1] |= code[:-1] != code[1:]
    e[:, :-1] |= code[:, :-1] != code[:, 1:]
    return e


def measure(ref, gen):
    hh = gb.M["head_h"] * HEIGHT
    chin = HEIGHT - hh
    px = gb.VIEWS["face_front"][2] * HEIGHT / 600
    zc = gb.VIEWS["face_front"][1] * HEIGHT

    def row(t):
        return int(round(300 - (chin + t * hh - zc) / px))

    print("外形の差 (mm)。正面=左右の半幅の平均, 斜め/横=顔の向いた側の端。正の値は生成が外側")
    print("  t     正面   斜め左  斜め右   横顔(前)")
    totals = []
    for t in (0.02, 0.06, 0.1, 0.16, 0.2, 0.24, 0.28, 0.33, 0.38, 0.44, 0.5, 0.6, 0.7, 0.85):
        y = row(t)
        vals = []
        for view in VIEWS:
            a, b = (np.flatnonzero(masks(d[view])[1][y]) for d in (ref, gen))
            if not len(a) or not len(b):
                vals.append((np.nan, np.nan))
                continue
            vals.append(((a[0] - b[0]) * px * 1000, (b[-1] - a[-1]) * px * 1000))
        front = (vals[0][0] + vals[0][1]) / 2
        line = [front, vals[1][0], vals[1][1], vals[2][0]]
        totals.append(np.abs(line))
        print(f"  {t:4.2f} " + " ".join(f"{v:7.1f}" for v in line))
    print("  平均の絶対差 " + " ".join(f"{v:7.1f}" for v in np.nanmean(totals, axis=0)))
    print("部品の外接矩形 (mm): 中心の差 (右+, 上+) と 幅・高さ (参照 → 生成)")
    for view in ("face_front", "face_34"):
        for cls in ("iris", "white", "lash", "brow", "mouth"):
            for half, sl in (("画面左", slice(0, 300)), ("画面右", slice(300, 600))):
                box = []
                for d in (ref, gen):
                    m = masks(d[view])[0][cls].copy()
                    if view == "face_front":
                        keep = np.zeros_like(m)
                        keep[:, sl] = m[:, sl]
                        m = keep
                    ys, xs = np.nonzero(m)
                    box.append(None if not len(xs) else (xs.min(), xs.max(), ys.min(), ys.max(), len(xs)))
                if view == "face_34":  # 中央で分けられないので大きい順の片側だけ
                    if half == "画面右":
                        continue
                    half = "両方"
                if box[0] is None or box[1] is None:
                    continue
                (a0, a1, b0, b1, na), (c0, c1, d0, d1, nb) = box
                print(f"  {view[5:]:5s} {cls:5s} {half}: dx {((c0 + c1) - (a0 + a1)) / 2 * px * 1000:5.1f} "
                      f"dy {((b0 + b1) - (d0 + d1)) / 2 * px * 1000:5.1f}  w {(a1 - a0) * px * 1000:5.1f}→{(c1 - c0) * px * 1000:5.1f}  "
                      f"h {(b1 - b0) * px * 1000:5.1f}→{(d1 - d0) * px * 1000:5.1f}  面積比 {nb / na:4.2f}")


def main():
    vrm, out = sys.argv[sys.argv.index("--") + 1:]
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    views = {v: gb.VIEWS[v] for v in VIEWS}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        real_render = gb.render

        def ref_render(d, prefix, height, front_sign=-1, **kw):
            strip(False)
            real_render(d, prefix, height, front_sign=front_sign, views=views)

        gb.render = ref_render
        cmp.render_reference(vrm, tmp, HEIGHT)
        gb.render = real_render
        class_pass(tmp, "cref", 1)
        gb.P.height = HEIGHT
        bpy.ops.wm.read_factory_settings(use_empty=True)
        body, *_ = gb.build()
        gb.check(body)
        strip(True)
        gb.render(tmp, "gen", HEIGHT, views=views)
        class_pass(tmp, "cgen", -1)

        col = {k: {v: load(tmp / f"{k}_{v}.png") for v in VIEWS} for k in ("ref", "gen", "cref", "cgen")}
        rows = [[col["ref"][v] for v in VIEWS], [col["gen"][v] for v in VIEWS]]
        rows.append([(col["ref"][v] + col["gen"][v]) / 2 for v in VIEWS])
        lines = []
        for v in VIEWS:
            img = np.ones_like(col["ref"][v])
            er, eg = edges(col["cref"][v]), edges(col["cgen"][v])
            img[er] = (0.9, 0.1, 0.1, 1)
            img[eg] = (0.0, 0.55, 0.2, 1)
            img[er & eg] = (0, 0, 0, 1)
            lines.append(img)
        rows.append(lines)
        save(np.concatenate([np.concatenate(r, axis=1) for r in rows], axis=0), out / "overlay.png")
        measure(col["cref"], col["cgen"])


main()
