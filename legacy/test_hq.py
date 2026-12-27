"""hq_body の検査。blender -b --factory-startup --python-exit-code 1 --python test_hq.py"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mmd_base as mb
import hq_body as hq


def girth(b, z, x_lo, x_hi):
    """高さ z(実寸) の水平断面のうち、x_lo < x < x_hi にある輪の (周長, 幅, 前端Y, 後端Y)。"""
    bm = bmesh.new()
    bm.from_mesh(b.obj.data)
    cut = bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                                 plane_co=(0, 0, z), plane_no=(0, 0, 1))["geom_cut"]
    edges = [e for e in cut if isinstance(e, bmesh.types.BMEdge)
             and all(x_lo < v.co.x < x_hi for v in e.verts)]
    pts = [v.co.copy() for e in edges for v in e.verts]
    out = (sum(e.calc_length() for e in edges), max(p.x for p in pts) - min(p.x for p in pts),
           min(p.y for p in pts), max(p.y for p in pts))
    bm.free()
    return out


def measure(**kw):
    mb.reset(threads=1)
    b = hq.HQBody(pose=mb.A_POSE, **kw)
    bad, parts, ngon, n = hq.stats(b.obj)
    assert (bad, parts, ngon) == (0, 1, 0), (kw, bad, parts, ngon)
    k = b.k
    cos = [v.co for v in b.obj.data.vertices]
    lo, hi = mb.bounds([b.obj])
    assert abs(lo.z) < 1e-6, lo.z
    torso = lambda z: girth(b, z * k, -0.135 * k * max(1, b.params.hips), 0.135 * k * max(1, b.params.hips))
    leg = lambda z: girth(b, z * k, 0.0, 0.2 * k)[0]
    under, bust = torso(1.045), torso(1.083)
    foot = [c.y for c in cos if c.z < 0.06 * k and c.x > 0]
    return {
        "height": b.chin_z + b.head_h,
        "neck_top": hi.z,
        "head": b.head_h,
        "shoulder": max(c.x for c in cos if 1.13 * k < c.z < 1.19 * k),
        "underbust": under[0],
        "bust": bust[0],
        "bust_front": -bust[2],
        "waist": torso(0.96)[0],
        "hips": torso(0.825)[0],
        "thigh_upper": leg(0.68),
        "thigh_lower": leg(0.53),
        "shin": leg(0.34),
        "foot": max(foot) - min(foot),
    }, b


base, b = measure()
# 服: 突き抜けと追従
mb.register_outfit("Basic", hq.basic_outfit)
for sizes in ({}, {"bust": 1.3, "hips": 1.2, "thigh_upper": 1.2, "shin": 1.2}):
    _, b = measure(**sizes)
    with mb.group("Outfit_Basic") as col:
        hq.basic_outfit(b)
    r = mb.penetration(b, list(col.objects))
    print("PENETRATION", sizes, r)
    assert r["poke"] == 0, r

# 各項目が実寸に効くこと (倍率 1.25)
checks = {"height": "height", "head": "head", "shoulder": "shoulder", "underbust": "underbust",
          "bust": "bust", "waist": "waist", "hips": "hips", "thigh_upper": "thigh_upper",
          "thigh_lower": "thigh_lower", "shin": "shin", "foot": "foot"}
for name, key in checks.items():
    val = 1.50 * 1.1 if name == "height" else 1.25
    m, _ = measure(**{name: val})
    print(f"PARAM {name:12s} {key}: {base[key]:.4f} -> {m[key]:.4f}  x{m[key] / base[key]:.3f}")
    assert m[key] > base[key] * 1.03, (name, base[key], m[key])

# 極端な値でもメッシュが閉じていること
names = list(checks)
for label, kw in (("min", {n: 0.0 for n in names}),
                  ("large", {n: (2.0 if n != "height" else 2.2) for n in names}),
                  ("top_only", {"bust": 1.6}), ("thigh_diff", {"thigh_upper": 1.6, "thigh_lower": 0.7})):
    measure(**kw)
    print("EXTREME ok", label)

# 頭(mb.Head)と首の切れ目
_, b = measure()
head = mb.Head(b, mb.face_texture("T", size=256))
assert abs(max(v.co.z for v in head.obj.data.vertices) - b.height) < 0.01
c, r = b.neck()
assert abs(girth(b, c.z, -0.05, 0.05)[1] / 2 - r) < 0.006
print("BASE", {k: round(v, 4) for k, v in base.items()})
print("STATS", hq.stats(b.obj))
print("ALL OK")
