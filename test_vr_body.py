"""vr_body の検査と比較画像。
  blender -b -t 2 --factory-startup --python-exit-code 1 --python test_vr_body.py -- [--render] [--all-bases]
"""
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vr_body as vb  # noqa: E402

OUT = os.path.join(HERE, "output", "vr_body")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def snapshot(arm):
    d = {}
    for o in vb.meshes(arm):
        n = len(o.data.vertices)
        d[o.name] = vb._coords(o.data.vertices, n).copy()
        if o.data.shape_keys:
            for i, k in enumerate(o.data.shape_keys.key_blocks):
                d[f"{o.name}/{i}"] = vb._coords(k.data, n).copy()
    d["bones"] = np.array([b.head_local[:] for b in arm.data.bones])
    return d


def max_diff(a, b):
    return max(float(np.abs(a[k] - b[k]).max()) for k in a)


def test(base):
    arm = vb.load(base)
    s0, m0 = snapshot(arm), vb.measure(arm)
    print("BASE", base, m0)
    print("HOLES", base, vb.skin_holes(arm))
    vb.apply(arm)
    assert max_diff(s0, snapshot(arm)) < 2e-5, ("identity", max_diff(s0, snapshot(arm)))

    for name in vb.RATIOS:
        for v in (0.8, 1.25, 2.5):
            vb.reset(arm)
            vb.apply(arm, **{name: v})
            s = snapshot(arm)
            assert all(np.isfinite(a).all() for a in s.values()), name
            m = vb.measure(arm)
            key = name
            assert (m[key] > m0[key]) == (v > 1), (name, v, m0[key], m[key])
    vb.reset(arm)
    for h in (100, 140, 180, 250):
        vb.apply(arm, height=h)
        m = vb.measure(arm)
        assert abs(m["height"] - h) < 0.3, (h, m["height"])
        for n in ("bust", "waist", "hip"):      # 身長は周囲長を変えない
            assert abs(m[n] - m0[n]) < 1.5, (h, n, m[n], m0[n])
        zmin = min(vb._coords(o.data.vertices, len(o.data.vertices))[:, 2].min() for o in vb.meshes(arm))
        assert abs(zmin) < 0.005, zmin

    # 表情キー: 個数そのまま、差分は頭の倍率どおり
    vb.reset(arm)
    face = next(o for o in vb.meshes(arm) if o.data.shape_keys)
    keys = len(face.data.shape_keys.key_blocks)
    vb.apply(arm, head=1.5)
    s = snapshot(arm)
    n = face.name
    d0 = max(np.abs(s0[f"{n}/{i}"] - s0[f"{n}/0"]).max() for i in range(keys))
    d1 = max(np.abs(s[f"{n}/{i}"] - s[f"{n}/0"]).max() for i in range(keys))
    assert keys >= 42 and abs(d1 / d0 - 1.5) < 0.02, (keys, d1 / d0)
    vb.reset(arm)
    assert max_diff(s0, snapshot(arm)) < 2e-5, "reset"

    goals = dict(height=158, underbust=m0["underbust"] + 3, bust=m0["bust"] + 8, waist=m0["waist"] - 3,
                 hip=m0["hip"] + 5, thigh_upper=m0["thigh_upper"] + 3, thigh_lower=m0["thigh_lower"] + 2,
                 shin=m0["shin"] + 1, head=m0["head"] - 1, shoulder=m0["shoulder"] + 1, foot=m0["foot"] + 1)
    res = vb.fit(arm, **goals)
    print("FIT", res)
    assert all(abs(a - g) <= 0.5 for a, g in res.values()), res

    vb.reset(arm)
    vb.fill_skin(arm)
    assert max(vb.skin_holes(arm).values()) == 0, vb.skin_holes(arm)


def test_ui():
    vb.register()
    arm = vb.load()
    pr = bpy.context.scene.vrb
    pr.hip = 1.3
    assert abs(arm["vrb_params"]["hip"] - 1.3) < 1e-6
    bpy.ops.vrb.action(mode="measure")
    pr.t_waist += 4
    bpy.ops.vrb.action(mode="fit")
    assert abs(vb.measure(arm)["waist"] - pr.t_waist) < 0.6
    bpy.ops.vrb.action(mode="reset")
    assert pr.hip == 1.0
    vb.unregister()


# ---------------------------------------------------------------- 比較画像
def setup_scene():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.transparent_max_bounces = 32
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.6, 1)
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("c", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    for o in sc.objects:          # 骨表示用の球は撮らない
        if o.name.startswith("Icosphere"):
            o.hide_render = True


def shot(path, view="front", height=1.9, res=(360, 700)):
    sc = bpy.context.scene
    ang = {"front": 180, "side": -90, "back": 0, "angle": 145}[view]
    a = math.radians(ang)
    co = sc.camera
    co.location = (5 * math.sin(a), -5 * math.cos(a), height / 2 - 0.05)
    co.rotation_euler = (math.radians(90), 0, a)
    co.data.ortho_scale = height
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def grid(out, files, cols):
    ims = []
    for f in files:
        i = bpy.data.images.load(f)
        w, h = i.size
        ims.append(np.array(i.pixels[:], np.float32).reshape(h, w, 4))
        bpy.data.images.remove(i)
    h, w = ims[0].shape[:2]
    rows = (len(ims) + cols - 1) // cols
    g = np.ones((rows * h, cols * w, 4), np.float32)
    for k, im in enumerate(ims):
        r, c = divmod(k, cols)
        g[(rows - 1 - r) * h:(rows - r) * h, c * w:(c + 1) * w] = im
    o = bpy.data.images.new("g", cols * w, rows * h, alpha=True)
    o.pixels.foreach_set(g.ravel())
    o.filepath_raw = out
    o.file_format = "PNG"
    o.save()


def render():
    import tempfile
    os.makedirs(OUT, exist_ok=True)
    arm = vb.load()
    setup_scene()
    with tempfile.TemporaryDirectory() as tmp:
        def one(tag, view="front", **kw):
            vb.reset(arm)
            vb.apply(arm, **kw)
            f = os.path.join(tmp, f"{tag}_{view}.png")
            shot(f, view)
            return f

        cases = {"height": (140, 180), "head": (0.85, 1.2), "shoulder": (0.8, 1.3), "underbust": (0.85, 1.2),
                 "bust": (0.3, 2.0), "waist": (0.8, 1.3), "hip": (0.85, 1.25), "thigh_upper": (0.8, 1.3),
                 "thigh_lower": (0.8, 1.3), "shin": (0.75, 1.35), "foot": (0.8, 1.35)}
        side = {"underbust", "bust", "hip", "foot"}
        std = {v: one("std", v) for v in ("front", "side")}
        names = list(cases)
        for page in range(2):
            files = []
            for n in names[page * 6:page * 6 + 6]:
                view = "side" if n in side else "front"
                files += [one(n + "_s", view, **{n: cases[n][0]}), std[view],
                          one(n + "_l", view, **{n: cases[n][1]})]
            # 1行 = 2項目 (小 / 標準 / 大)
            grid(os.path.join(OUT, f"compare{page + 1}.png"), files, 6)
        mix = dict(height=170, head=0.95, shoulder=1.1, underbust=1.1, bust=1.6, waist=0.95,
                   hip=1.15, thigh_upper=1.15, thigh_lower=1.1, shin=1.05, foot=1.1)
        files = [one(t, v, **kw) for t, kw in (("std", {}), ("mix", mix)) for v in ("front", "angle", "side", "back")]
        grid(os.path.join(OUT, "views.png"), files, 4)
        vb.reset(arm)
        vb.fill_skin(arm, plain=True)    # 素体確認 (肌色一色、服はそのまま)
        files = [one(t, v, **kw) for t, kw in (("p", {}), ("pm", mix)) for v in ("front", "back")]
        grid(os.path.join(OUT, "filled.png"), files, 4)


for b in (["Sendagaya_Shino", "Vita", "Vivi", "Victoria_Rubin", "HairSample_Female",
           "Darkness_Shibu", "Sendagaya_Shibu"] if "--all-bases" in ARGS else ["Sendagaya_Shino"]):
    test(b)
test_ui()
print("TEST OK")
if "--render" in ARGS:
    render()
    print("RENDER OK")
