"""dressup_ui.py の確認。
実行: blender -b output/vr_maid_1/maid.blend -t 2 --python-exit-code 1 --python test_dressup.py -- [--render=出力フォルダ]
登録・オペレータ・衣装×髪型の全組合せ・体型の最小/最大・身長 130/158/180/210・服の編集を通し、
表示の重複や残りオブジェクトが無いことと、肌や下着が服を突き抜ける割合を調べる。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import dressup_ui as du

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = next((a.split("=", 1)[1] for a in ARGS if a.startswith("--render=")), "")
KEY = "zz_dressup_test"
FAILS = []
REPORT = []


def check(ok, msg):
    if not ok:
        FAILS.append(msg)
        print("NG", msg, flush=True)


def coords(o):
    return du.vb()._coords(o.data.vertices, len(o.data.vertices)).astype(float)


def visible_meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render
            and not any(c.hide_render for c in o.users_collection)]


# ---------------------------------------------------------------- 突き抜け
def tree_of(objs):
    V, P = [], []
    for o in objs:
        b = len(V)
        V += [v.co.copy() for v in o.data.vertices]
        P += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(V, P) if P else None


def body_samples():
    """(名前, 頂点座標, 法線): 腕と頭を除く肌と、インナーの面。"""
    arm = du.find_arm()
    inf = du.vb()._info(arm)
    out = []
    body = bpy.data.objects["Body"]
    w = inf["w"]["Body"]
    ids = inf["skin"]["Body"][1]
    ids = ids[(w[ids, 1] + w[ids, 2] + w[ids, 3]) < 0.3]
    nor = np.array([v.vector[:] for v in body.data.vertex_normals])
    out.append(("skin", coords(body)[ids], nor[ids]))
    for n in ("bra", "panties", "drawers"):
        o = bpy.data.objects.get(n)
        if o:
            out.append(("inner", coords(o), np.array([v.vector[:] for v in o.data.vertex_normals])))
    return out


def outfit_tree():
    c = du.outfit_root(du.current("outfit_"))
    return tree_of([o for o in c.objects if o.type == "MESH" and "decor_id" not in o and len(o.data.polygons)])


def covered(tree, P, N):
    return np.array([tree.ray_cast(Vector(p + n * 1e-4), Vector(n), 0.08)[0] is not None for p, n in zip(P, N)])


def poke(tree, P, N, mask):
    """素の体型で服に覆われていた点のうち、今は服の外へ出ている割合。"""
    bad = 0
    for p, n, m in zip(P, N, mask):
        if m and tree.ray_cast(Vector(p + n * 1e-4), Vector(n), 0.08)[0] is None \
                and tree.ray_cast(Vector(p), Vector(-n), 0.03)[0] is not None:
            bad += 1
    return bad / max(int(mask.sum()), 1)


def stretch(before):
    """服の辺の伸び縮み (99% 点 / 中央値)。大きいほど一部だけ伸びて崩れている。"""
    out = 1.0
    for o, (e, l0) in before.items():
        co = coords(o)
        r = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1) / l0
        out = max(out, float(np.percentile(r, 99) / np.median(r)))
    return out


def edge_data(key):
    out = {}
    for o in du.outfit_root(key).objects:
        if o.type != "MESH" or "decor_id" in o or not len(o.data.edges):
            continue
        e = np.array([x.vertices[:] for x in o.data.edges])
        co = coords(o)
        l0 = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
        out[o] = (e[l0 > 1e-4], l0[l0 > 1e-4])
    return out


def sizes():
    for h in (130.0, 158.0, 180.0, 210.0):
        yield f"h{h:.0f}", {"height": h}
    lim = {k: v for k, v in du.LIMITS.items() if k != "height"}
    yield "min", {"height": 130.0, **{k: v[0] for k, v in lim.items()}}
    yield "max", {"height": 210.0, **{k: v[1] for k, v in lim.items()}}


# ---------------------------------------------------------------- 表示の検査
def check_state(tag):
    for kind in ("outfit_", "hair_"):
        shown = [k for k in du._built(kind) if not bpy.data.collections[kind + k].hide_render]
        check(len(shown) == 1, f"{tag}: 表示中の {kind} が {shown}")
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            check(len(o.users_collection) == 1, f"{tag}: {o.name} が {len(o.users_collection)} 個のコレクションにある")
    loose = [o.name for o in bpy.context.scene.collection.objects
             if o.type == "MESH" and o.name not in ("Body", "Face", "Jawline", "Lashes")]
    check(not loose, f"{tag}: コレクション外に残った部品 {loose[:8]}")
    inner = bpy.data.collections.get("underwear")
    check(bool(inner) and not inner.hide_render and not any(o.hide_render for o in inner.objects),
          f"{tag}: インナーが隠れている")
    for o in visible_meshes():
        check(len(o.data.vertices) == 0 or np.isfinite(coords(o)).all(), f"{tag}: {o.name} の座標が壊れている")


def check_head(tag, arm):
    """髪と髪飾り (頭の骨だけに付く物) が、頭の骨との位置関係を保っていること。"""
    head = arm.data.bones["J_Bip_C_Head"]
    now, was = np.array(head.head_local), np.array(head["vrb_head"])
    scale = arm["vrb_params"]["head"]
    for o in visible_meshes():
        if "headhair" in o.name or o.name.startswith(("Hair", "pin_")):
            want = now + (du.vb()._get(o.data, "vrb_base") - was) * scale
            d = np.abs(coords(o) - want).max()
            check(d < 2e-3, f"{tag}: {o.name} が頭から {d * 100:.1f}cm ずれる")


def shot(path, height, yaw=12, res=(380, 760)):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 48
    sc.render.threads_mode, sc.render.threads = "FIXED", 2
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = False
    sc.world = sc.world or bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.75, 0.68, 0.72, 1)
    co = bpy.data.objects.get("du_cam")
    if not co:
        cam = bpy.data.cameras.new("du_cam")
        cam.type = "ORTHO"
        co = bpy.data.objects.new("du_cam", cam)
        sc.collection.objects.link(co)
    sc.camera = co
    y = math.radians(yaw)
    tgt = Vector((0, 0, height / 2 + 0.02))
    co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
    co.rotation_euler = (math.radians(90), 0, math.pi - y)
    co.data.ortho_scale = height + 0.14
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def sheet(paths, out):
    imgs = [bpy.data.images.load(p) for p in paths]
    arr = []
    for im in imgs:
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
        im.pixels.foreach_get(a)
        arr.append(a.reshape(im.size[1], im.size[0], 4))
        bpy.data.images.remove(im)
    a = np.hstack(arr)
    im = bpy.data.images.new("sheet", a.shape[1], a.shape[0], alpha=True)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw, im.file_format = out, "PNG"
    im.save()
    bpy.data.images.remove(im)
    for p in paths:
        os.remove(p)


def main():
    du.register()
    du.register()                                   # 2 回実行しても登録し直せる
    check(bpy.ops.dressup.setup() == {"FINISHED"}, "setup")
    check(bpy.ops.dressup.setup() == {"FINISHED"}, "setup 2 回目")
    arm = du.find_arm()
    p = bpy.context.scene.dressup
    check_state("準備後")
    outfits = [k for k in du.catalog("outfit_") if k != KEY]
    hairs = list(du.catalog("hair_"))
    base = {o.name: coords(o) for o in visible_meshes()}

    # 一度すべて作ってから、切り替えを繰り返してもオブジェクトが増えないこと
    for k in outfits:
        p.outfit = k
        check(du.current("outfit_") == k, f"衣装 {k} に切り替わらない")
        check_state(k)
    for h in hairs:
        p.hair = h
        check(du.current("hair_") == h, f"髪型 {h} に切り替わらない")
        check_state(h)
    count = len(bpy.data.objects)
    for k in outfits:
        p.outfit = k
        for h in hairs:
            p.hair = h
            check_state(f"{k}+{h}")
    for k in outfits:
        p.outfit = k
    check(len(bpy.data.objects) == count, f"切り替えでオブジェクトが増えた {count} -> {len(bpy.data.objects)}")
    print("COMBOS", len(outfits), "x", len(hairs), "objects", count, flush=True)

    # 体型
    p.hair = hairs[0]
    for k in outfits:
        p.outfit = k
        bpy.ops.dressup.reset(what="size")
        tree = outfit_tree()
        cov = [covered(tree, P, N) for _, P, N in body_samples()]
        edges = edge_data(k)
        p0 = {n: poke(tree, P, N, m) for (n, P, N), m in zip(body_samples(), cov)}
        for tag, size in sizes():
            du.set_size(arm, **{**{n: 1.0 for n in du.vb().RATIOS}, **size})
            check_state(f"{k} {tag}")
            tree, worst = outfit_tree(), {}
            for (n, P, N), m in zip(body_samples(), cov):
                worst[n] = max(worst.get(n, 0), poke(tree, P, N, m))
            REPORT.append((k, tag, worst["skin"], worst.get("inner", 0), stretch(edges)))
            print("SIZE %-18s %-5s skin %.3f inner %.3f stretch %.2f" % REPORT[-1], flush=True)
            floor = min(coords(o)[:, 2].min() for o in visible_meshes()
                        if "shoes" in o.name or o.name == "Body")
            check(-0.03 < floor < 0.04, f"{k} {tag}: 足元が床からずれた {floor:.3f}")
            check_head(f"{k} {tag}", arm)
    bpy.ops.dressup.reset(what="size")
    for o in visible_meshes():
        if o.name in base and len(base[o.name]) == len(o.data.vertices):
            d = np.abs(coords(o) - base[o.name]).max()
            check(d < 1e-4, f"元に戻すで {o.name} が {d:.5f} ずれる")

    # 髪の調整と色
    p.outfit = "maid"
    p.height = 180
    for n, v in (("h_length", 1.3), ("h_volume", 1.4), ("h_spread", 0.6), ("h_bang_length", 0.7)):
        setattr(p, n, v)
        check_state(n)
    p.hair_color = "blonde"
    p.hair_hue = 0.2
    p.outfit_hue = -0.2
    bpy.ops.dressup.reset(what="hair")
    bpy.ops.dressup.reset(what="color")
    bpy.ops.dressup.reset(what="size")

    # 付け外し (インナーは外せない)
    for k in outfits:
        p.outfit = k
        for g in du.groups(k):
            bpy.ops.dressup.edit(what="toggle", arg=g)
        check_state(k + " 部品を外した")
        left = [o.get("part") for o in du.outfit_root(k).objects if not o.hide_render]
        check(any(x in ("body", "skirt", "leg_R") for x in left), f"{k}: 服の本体まで外れた")
        bpy.ops.dressup.reset(what="parts")
    for name, _, _ in du.COMMON_PARTS:
        if bpy.data.collections.get("du_" + name):
            setattr(p, "c_" + name, False)
    bpy.ops.dressup.reset(what="parts")

    # 服の編集: 柄・飾り・服を作る
    p.height = 180
    for k in outfits:
        p.outfit = k
        for part in du.parts_of(k):
            p.part, p.pattern = part, "check"
            check(bpy.ops.dressup.edit(what="pattern") == {"FINISHED"}, f"{k} {part} 柄")
        check_state(k + " 柄")
        n = len(bpy.data.objects)
        for t, at in (("ribbon", "waist"), ("frill", "hem"), ("star", "chest")):
            p.d_type, p.d_at = t, at
            check(bpy.ops.dressup.edit(what="add") == {"FINISHED"}, f"{k} 飾り {t}")
        added = list(du.kit_module("outfits").list_decor(k))[-3:]
        check_state(k + " 飾り")
        for size in (130, 210, 180):
            p.height = size
            check_state(f"{k} 飾り {size}")
        for did in added:
            bpy.ops.dressup.edit(what="remove", arg=did)
        check(len(bpy.data.objects) == n, f"{k}: 飾りを消しても残る {n} -> {len(bpy.data.objects)}")
    p.m_key = KEY
    for top, bottom in (("dress", "skirt"), ("shirt", "skirt"), ("shirt", "pants")):
        p.m_top, p.m_bottom = top, bottom
        check(bpy.ops.dressup.edit(what="make") == {"FINISHED"}, f"服を作る {top} {bottom}")
        check_state(f"make {top} {bottom}")
    n = len(bpy.data.objects)
    p.m_length = 0.7
    bpy.ops.dressup.edit(what="make")
    check(len(bpy.data.objects) == n, f"作り直しでオブジェクトが残る {n} -> {len(bpy.data.objects)}")
    bpy.ops.dressup.reset(what="size")

    if RENDER:
        os.makedirs(RENDER, exist_ok=True)
        bpy.ops.wm.open_mainfile(filepath=BLEND)    # 編集前の状態で撮る
        bpy.ops.dressup.setup()
        arm, p = du.find_arm(), bpy.context.scene.dressup
        combos = (("maid", "twintail"), ("blouse_skirt", "long"), ("black_dress", "bob"), ("casual", "ponytail"))
        paths = []
        for i, (k, h) in enumerate(combos):
            p.outfit, p.hair = k, h
            paths.append(os.path.join(RENDER, f"_c{i}.png"))
            shot(paths[-1], 1.75)
        sheet(paths, os.path.join(RENDER, "combos.png"))
        for k, h in combos:
            p.outfit, p.hair = k, h
            paths = []
            for height in (130, 158, 180, 210):
                du.set_size(arm, height=height)
                paths.append(os.path.join(RENDER, f"_h{height}.png"))
                shot(paths[-1], 2.2)
            sheet(paths, os.path.join(RENDER, f"height_{k}.png"))

    print("FAILS", len(FAILS))
    for f in FAILS[:40]:
        print("  ", f)


BLEND = bpy.data.filepath
try:
    main()
finally:
    path = os.path.join(HERE, "outfits", "templates", KEY + ".py")
    if os.path.isfile(path):
        os.remove(path)
if FAILS:
    sys.exit(1)
print("TEST OK")
