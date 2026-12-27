"""体型の各項目を小さく/大きくして、寸法が変わり穴が出ないことを確認する。
blender -b --factory-startup --python-exit-code 1 --python test_mmd.py
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

import mmd_base as mb


def integrity(ob):
    """(つながった部品の数, 隣り合わない面どうしの交差数)。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.index_update()
    bm.faces.ensure_lookup_table()
    seen, parts = set(), 0
    for v in bm.verts:
        if v in seen:
            continue
        parts += 1
        stack = [v]
        seen.add(v)
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                o = e.other_vert(x)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
    tree = BVHTree.FromBMesh(bm)
    sets = [{v.index for v in f.verts} for f in bm.faces]
    hits = sum(i < j and not sets[i] & sets[j] for i, j in tree.overlap(tree))
    bm.free()
    return parts, hits


def measure(sizes):
    mb.reset()
    b = mb.Body(**sizes)
    head = mb.Head(b, mb.face_texture("F", size=128))
    bad = mb.check([b.obj, head.obj])
    assert not bad, f"{sizes}: 非多様体辺 {bad}"
    k = b.k
    vs = [v.co / k for v in b.obj.data.vertices]          # 基準単位

    def extent(axis, z, cond, half=0.006):
        a = [v[axis] for v in vs if abs(v.z - z) < half and cond(v)]
        return max(a) - min(a)

    mid = lambda v: abs(v.x) < 0.03
    leg = lambda v: 0 < v.x < 0.16
    hv = [v.co for v in head.obj.data.vertices]
    return {
        "height": max(v.z for v in hv),
        "head": max(v.z for v in hv) - min(v.z for v in hv),
        "shoulder": max(abs(v.x) for v in vs),
        "underbust": extent(1, 1.040, mid),
        "bust": extent(1, 1.078, mid),
        "waist": extent(1, 0.950, mid),
        "hips": extent(1, 0.815, mid),
        "thigh_upper": extent(1, 0.720, leg),
        "thigh_lower": extent(1, 0.540, leg),
        "shin": extent(1, 0.340, leg),
        "foot": extent(1, 0.025, leg, 0.02),
    }


base = measure({})
for key, (_, default, lo) in mb.PARAM_SPEC.items():
    a, b = (1.2, 1.9) if key == "height" else (0.7, 1.5)
    small, large = measure({key: a})[key], measure({key: b})[key]
    print(f"{key:12s} {a} -> {small:.4f}  既定 {base[key]:.4f}  {b} -> {large:.4f}")
    assert small < base[key] - 1e-4 and large > base[key] + 1e-4, key

# アンダーとトップの差、腿の上下の差が付けられる
flat, full = measure({"bust": 0.9}), measure({"bust": 1.4})
assert abs(full["underbust"] - flat["underbust"]) < 0.006, "トップがアンダーに響きすぎる"
assert full["bust"] - flat["bust"] > 0.02
up = measure({"thigh_upper": 1.4, "thigh_lower": 0.8})
assert up["thigh_upper"] > base["thigh_upper"] * 1.25 and up["thigh_lower"] < base["thigh_lower"] * 0.9

p = mb.BodyParams(bust=3.0, hips=-1, waist=0)
assert p.bust == 3.0 and p.hips == 0.3 and p.waist == 0.3, "上限なし・下限ありになっていない"

# 全項目をまとめて下限・大きめにした場合
measure({k: v[2] for k, v in mb.PARAM_SPEC.items()})
measure({k: v[1] * 1.6 for k, v in mb.PARAM_SPEC.items()})

# 服: 体型を変えても素体が突き抜けず、素体は一体のまま。着せ替えできる
import girl_maid as gm

KEYS = [k for k in mb.PARAM_SPEC if k not in ("height", "head", "foot")]
FIT = {
    "既定": gm.SIZES,
    "小さめ": mb.BodyParams(height=1.3, foot=0.7, **{k: 0.7 for k in KEYS}),
    "大きめ": mb.BodyParams(height=1.7, foot=1.4, **{k: 1.4 for k in KEYS}),
    "腿とおしり": mb.BodyParams(hips=1.5, thigh_upper=1.5),
    "胸の差": mb.BodyParams(bust=1.6, underbust=0.9),
}
for label, sizes in FIT.items():
    b, head = gm.make_maid(sizes)
    assert not mb.check([b.obj, head.obj]), label
    parts, hits = integrity(b.obj)
    pen = mb.penetration(b, gm.garments())
    print(f"着用 {label}: 部品 {parts}, 自己交差 {hits}, 貫通 {pen}")
    assert parts == 1 and hits == 0, label
    assert pen["poke"] == 0 and pen["inside"] <= 20, label

n = len(b.obj.data.vertices)
mb.undress()
assert bpy.data.collections["Outfit_maid"].hide_render
mb.wear(b, "maid")
assert not bpy.data.collections["Outfit_maid"].hide_render
mb.undress(delete=True)
assert "Outfit_maid" not in bpy.data.collections and len(b.obj.data.vertices) == n
mb.wear(mb.Body.from_object(b.obj), "maid")
assert len(bpy.data.collections["Outfit_maid"].objects) > 20

# UI の追加オペレーター
mb.reset()
mb.register()
assert bpy.ops.mmd.add_body(height=1.4, hips=0.9) == {"FINISHED"}
assert bpy.ops.mmd.add_body() == {"FINISHED"}
assert bpy.ops.mmd.load_outfits(filepath=gm.__file__) == {"FINISHED"}
assert bpy.ops.mmd.wear(outfit="maid") == {"FINISHED"}
assert bpy.ops.mmd.undress(delete=True) == {"FINISHED"}
mb.unregister()
print("OK")
