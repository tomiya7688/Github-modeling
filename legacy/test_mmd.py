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


# {
#   "責務": { "_count_parts": "つながった部品の数を数える" },
#   "処理": ["辺をたどって塗り分ける"],
#   "引数": { "bm": "調べる bmesh" },
#   "戻り値": { "parts": "部品数" }
# }
def _count_parts(bm):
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
    return parts


# {
#   "責務": { "integrity": "部品数と自己交差数を返す" },
#   "処理": ["部品を数える", "頂点を共有しない面の重なりを数える"],
#   "引数": { "ob": "対象" },
#   "戻り値": { "result": "(部品数, 交差数)" }
# }
def integrity(ob):
    """(つながった部品の数, 隣り合わない面どうしの交差数)。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.index_update()
    bm.faces.ensure_lookup_table()
    parts = _count_parts(bm)
    tree = BVHTree.FromBMesh(bm)
    sets = [{v.index for v in f.verts} for f in bm.faces]
    hits = sum(i < j and not sets[i] & sets[j] for i, j in tree.overlap(tree))
    bm.free()
    return parts, hits


# {
#   "責務": { "_extent": "指定の高さの帯で軸方向の幅を測る" },
#   "処理": ["条件に合う頂点の範囲を取る"],
#   "引数": { "vs": "頂点座標(基準単位)", "axis": "軸番号", "z": "高さ", "cond": "頂点の条件", "half": "帯の半分の幅" },
#   "戻り値": { "width": "幅" }
# }
def _extent(vs, axis, z, cond, half=0.006):
    a = [v[axis] for v in vs if abs(v.z - z) < half and cond(v)]
    return max(a) - min(a)


# {
#   "責務": { "_dimensions": "素体と頭の各部の寸法を集める" },
#   "処理": ["胴と脚の帯で幅を測る"],
#   "引数": { "b": "素体", "head": "頭" },
#   "戻り値": { "dims": "項目名から寸法への辞書" }
# }
def _dimensions(b, head):
    k = b.k
    vs = [v.co / k for v in b.obj.data.vertices]          # 基準単位
    mid = lambda v: abs(v.x) < 0.03
    leg = lambda v: 0 < v.x < 0.16
    hv = [v.co for v in head.obj.data.vertices]
    return {
        "height": max(v.z for v in hv),
        "head": max(v.z for v in hv) - min(v.z for v in hv),
        "shoulder": max(abs(v.x) for v in vs),
        "underbust": _extent(vs, 1, 1.040, mid),
        "bust": _extent(vs, 1, 1.078, mid),
        "waist": _extent(vs, 1, 0.950, mid),
        "hips": _extent(vs, 1, 0.815, mid),
        "thigh_upper": _extent(vs, 1, 0.720, leg),
        "thigh_lower": _extent(vs, 1, 0.540, leg),
        "shin": _extent(vs, 1, 0.340, leg),
        "foot": _extent(vs, 1, 0.025, leg, 0.02),
    }


# {
#   "責務": { "measure": "体型を指定して作り寸法を返す" },
#   "処理": ["素体と頭を作る", "穴が無いか確かめる", "寸法を測る"],
#   "引数": { "sizes": "体型の指定" },
#   "戻り値": { "dims": "寸法の辞書" }
# }
def measure(sizes):
    mb.reset()
    b = mb.Body(**sizes)
    head = mb.Head(b, mb.face_texture("F", size=128))
    bad = mb.check([b.obj, head.obj])
    assert not bad, f"{sizes}: 非多様体辺 {bad}"
    return _dimensions(b, head)


# {
#   "責務": { "check_params": "各項目を小さく大きくして寸法が変わることを調べる" },
#   "処理": ["項目ごとに2回測って既定と比べる"],
#   "引数": { "base": "既定体型の寸法" },
#   "戻り値": []
# }
def check_params(base):
    for key, (_, default, lo) in mb.PARAM_SPEC.items():
        a, b = (1.2, 1.9) if key == "height" else (0.7, 1.5)
        small, large = measure({key: a})[key], measure({key: b})[key]
        print(f"{key:12s} {a} -> {small:.4f}  既定 {base[key]:.4f}  {b} -> {large:.4f}")
        assert small < base[key] - 1e-4 and large > base[key] + 1e-4, key


# {
#   "責務": { "check_differences": "上下の差が付けられることを調べる" },
#   "処理": ["胸のトップとアンダーを比べる", "腿の上下を比べる"],
#   "引数": { "base": "既定体型の寸法" },
#   "戻り値": []
# }
def check_differences(base):
    flat, full = measure({"bust": 0.9}), measure({"bust": 1.4})
    assert abs(full["underbust"] - flat["underbust"]) < 0.006, "トップがアンダーに響きすぎる"
    assert full["bust"] - flat["bust"] > 0.02
    up = measure({"thigh_upper": 1.4, "thigh_lower": 0.8})
    assert up["thigh_upper"] > base["thigh_upper"] * 1.25 and up["thigh_lower"] < base["thigh_lower"] * 0.9


# {
#   "責務": { "check_limits": "値の制限と全項目同時の指定を調べる" },
#   "処理": ["下限だけ効くことを確かめる", "全項目をまとめて変える"],
#   "引数": {},
#   "戻り値": []
# }
def check_limits():
    p = mb.BodyParams(bust=3.0, hips=-1, waist=0)
    assert p.bust == 3.0 and p.hips == 0.3 and p.waist == 0.3, "上限なし・下限ありになっていない"
    measure({k: v[2] for k, v in mb.PARAM_SPEC.items()})
    measure({k: v[1] * 1.6 for k, v in mb.PARAM_SPEC.items()})


# {
#   "責務": { "_fit_cases": "着せて調べる体型の組を返す" },
#   "処理": ["代表的な体型を並べる"],
#   "引数": { "gm": "メイドのモジュール" },
#   "戻り値": { "cases": "名前から体型への辞書" }
# }
def _fit_cases(gm):
    keys = [k for k in mb.PARAM_SPEC if k not in ("height", "head", "foot")]
    return {
        "既定": gm.SIZES,
        "小さめ": mb.BodyParams(height=1.3, foot=0.7, **{k: 0.7 for k in keys}),
        "大きめ": mb.BodyParams(height=1.7, foot=1.4, **{k: 1.4 for k in keys}),
        "腿とおしり": mb.BodyParams(hips=1.5, thigh_upper=1.5),
        "胸の差": mb.BodyParams(bust=1.6, underbust=0.9),
    }


# {
#   "責務": { "check_fit": "服を着た素体が突き抜けず一体のままか調べる" },
#   "処理": ["体型ごとに着せる", "部品数と交差と貫通を確かめる"],
#   "引数": { "gm": "メイドのモジュール" },
#   "戻り値": { "b": "最後の素体" }
# }
def check_fit(gm):
    for label, sizes in _fit_cases(gm).items():
        b, head = gm.make_maid(sizes)
        assert not mb.check([b.obj, head.obj]), label
        parts, hits = integrity(b.obj)
        pen = mb.penetration(b, gm.garments())
        print(f"着用 {label}: 部品 {parts}, 自己交差 {hits}, 貫通 {pen}")
        assert parts == 1 and hits == 0, label
        assert pen["poke"] == 0 and pen["inside"] <= 20, label
    return b


# {
#   "責務": { "check_dressup": "着せ替えの操作を調べる" },
#   "処理": ["脱がせて着せ直す", "削除して別の素体参照で着せる"],
#   "引数": { "b": "素体" },
#   "戻り値": []
# }
def check_dressup(b):
    n = len(b.obj.data.vertices)
    mb.undress()
    assert bpy.data.collections["Outfit_maid"].hide_render
    mb.wear(b, "maid")
    assert not bpy.data.collections["Outfit_maid"].hide_render
    mb.undress(delete=True)
    assert "Outfit_maid" not in bpy.data.collections and len(b.obj.data.vertices) == n
    mb.wear(mb.Body.from_object(b.obj), "maid")
    assert len(bpy.data.collections["Outfit_maid"].objects) > 20


# {
#   "責務": { "check_operators": "画面の追加操作を調べる" },
#   "処理": ["登録して各操作を呼ぶ"],
#   "引数": { "gm": "メイドのモジュール" },
#   "戻り値": []
# }
def check_operators(gm):
    mb.reset()
    mb.register()
    assert bpy.ops.mmd.add_body(height=1.4, hips=0.9) == {"FINISHED"}
    assert bpy.ops.mmd.add_body() == {"FINISHED"}
    assert bpy.ops.mmd.load_outfits(filepath=gm.__file__) == {"FINISHED"}
    assert bpy.ops.mmd.wear(outfit="maid") == {"FINISHED"}
    assert bpy.ops.mmd.undress(delete=True) == {"FINISHED"}
    mb.unregister()


# {
#   "責務": { "main": "体型の検査を順に行う" },
#   "処理": ["寸法", "差", "制限", "着用", "着せ替え", "操作"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    base = measure({})
    check_params(base)
    check_differences(base)
    check_limits()
    # 服: 体型を変えても素体が突き抜けず、素体は一体のまま。着せ替えできる
    import girl_maid as gm
    b = check_fit(gm)
    check_dressup(b)
    check_operators(gm)
    print("OK")


main()
