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


# {
#   "責務": { "girth": "指定の高さの水平断面の寸法を測る" },
#   "処理": ["断面を切る", "範囲内の辺だけ集める", "周長と幅と前後端を返す"],
#   "引数": { "b": "素体", "z": "高さ(実寸)", "x_lo": "X の下限", "x_hi": "X の上限" },
#   "戻り値": { "size": "(周長, 幅, 前端Y, 後端Y)" }
# }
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


# {
#   "責務": { "_torso": "胴の高さ z の断面を測る" },
#   "処理": ["腰幅に応じた範囲で断面を測る"],
#   "引数": { "b": "素体", "z": "基準の高さ" },
#   "戻り値": { "size": "断面の寸法" }
# }
def _torso(b, z):
    half = 0.135 * b.k * max(1, b.params.hips)
    return girth(b, z * b.k, -half, half)


# {
#   "責務": { "_leg": "脚の高さ z の周長を測る" },
#   "処理": ["片脚側の断面を測る"],
#   "引数": { "b": "素体", "z": "基準の高さ" },
#   "戻り値": { "length": "周長" }
# }
def _leg(b, z):
    return girth(b, z * b.k, 0.0, 0.2 * b.k)[0]


# {
#   "責務": { "_dimensions": "素体の各部の寸法を集める" },
#   "処理": ["高さと肩と足を頂点から測る", "胴と脚を断面で測る"],
#   "引数": { "b": "素体" },
#   "戻り値": { "dims": "項目名から寸法への辞書" }
# }
def _dimensions(b):
    k = b.k
    cos = [v.co for v in b.obj.data.vertices]
    lo, hi = mb.bounds([b.obj])
    assert abs(lo.z) < 1e-6, lo.z
    under, bust = _torso(b, 1.045), _torso(b, 1.083)
    foot = [c.y for c in cos if c.z < 0.06 * k and c.x > 0]
    return {
        "height": b.chin_z + b.head_h,
        "neck_top": hi.z,
        "head": b.head_h,
        "shoulder": max(c.x for c in cos if 1.13 * k < c.z < 1.19 * k),
        "underbust": under[0],
        "bust": bust[0],
        "bust_front": -bust[2],
        "waist": _torso(b, 0.96)[0],
        "hips": _torso(b, 0.825)[0],
        "thigh_upper": _leg(b, 0.68),
        "thigh_lower": _leg(b, 0.53),
        "shin": _leg(b, 0.34),
        "foot": max(foot) - min(foot),
    }


# {
#   "責務": { "measure": "素体を作りメッシュの健全さと寸法を調べる" },
#   "処理": ["作る", "閉じた1部品か確かめる", "寸法を測る"],
#   "引数": { "kw": "体型の指定" },
#   "戻り値": { "dims": "寸法の辞書", "b": "素体" }
# }
def measure(**kw):
    mb.reset(threads=1)
    b = hq.HQBody(pose=mb.A_POSE, **kw)
    bad, parts, ngon, n = hq.stats(b.obj)
    assert (bad, parts, ngon) == (0, 1, 0), (kw, bad, parts, ngon)
    return _dimensions(b), b


# {
#   "責務": { "check_penetration": "服が素体を突き抜けないことを調べる" },
#   "処理": ["体型ごとに服を作る", "貫通を数える"],
#   "引数": {},
#   "戻り値": []
# }
def check_penetration():
    mb.register_outfit("Basic", hq.basic_outfit)
    for sizes in ({}, {"bust": 1.3, "hips": 1.2, "thigh_upper": 1.2, "shin": 1.2}):
        _, b = measure(**sizes)
        with mb.group("Outfit_Basic") as col:
            hq.basic_outfit(b)
        r = mb.penetration(b, list(col.objects))
        print("PENETRATION", sizes, r)
        assert r["poke"] == 0, r


# {
#   "責務": { "check_params": "各項目が実寸に効くことを調べる" },
#   "処理": ["1項目ずつ大きくして寸法を比べる"],
#   "引数": { "base": "既定体型の寸法", "names": "項目名の一覧" },
#   "戻り値": []
# }
def check_params(base, names):
    for name in names:
        val = 1.50 * 1.1 if name == "height" else 1.25
        m, _ = measure(**{name: val})
        print(f"PARAM {name:12s} {name}: {base[name]:.4f} -> {m[name]:.4f}  x{m[name] / base[name]:.3f}")
        assert m[name] > base[name] * 1.03, (name, base[name], m[name])


# {
#   "責務": { "check_extremes": "極端な値でもメッシュが閉じることを調べる" },
#   "処理": ["下限と大きい値などで作って確かめる"],
#   "引数": { "names": "項目名の一覧" },
#   "戻り値": []
# }
def check_extremes(names):
    for label, kw in (("min", {n: 0.0 for n in names}),
                      ("large", {n: (2.0 if n != "height" else 2.2) for n in names}),
                      ("top_only", {"bust": 1.6}), ("thigh_diff", {"thigh_upper": 1.6, "thigh_lower": 0.7})):
        measure(**kw)
        print("EXTREME ok", label)


# {
#   "責務": { "check_head_neck": "頭と首に切れ目が無いことを調べる" },
#   "処理": ["頭を付ける", "頭頂の高さと首の太さを比べる"],
#   "引数": {},
#   "戻り値": { "b": "素体" }
# }
def check_head_neck():
    _, b = measure()
    head = mb.Head(b, mb.face_texture("T", size=256))
    assert abs(max(v.co.z for v in head.obj.data.vertices) - b.height) < 0.01
    c, r = b.neck()
    assert abs(girth(b, c.z, -0.05, 0.05)[1] / 2 - r) < 0.006
    return b


# {
#   "責務": { "main": "高精細素体の検査を順に行う" },
#   "処理": ["基準寸法", "貫通", "項目", "極端値", "頭と首"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    base, _ = measure()
    check_penetration()
    names = ["height", "head", "shoulder", "underbust", "bust", "waist", "hips", "thigh_upper",
             "thigh_lower", "shin", "foot"]
    check_params(base, names)
    check_extremes(names)
    b = check_head_neck()
    print("BASE", {k: round(v, 4) for k, v in base.items()})
    print("STATS", hq.stats(b.obj))
    print("ALL OK")


main()
