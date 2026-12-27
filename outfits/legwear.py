# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
# 靴下・タイツ・ストッキングの布を作る。肌の面を切り出して約0.1mm浮かせた1枚の面にする。
# 履き物は footwear.py。部品の登録は outfit_parts/legwear_parts.py。
import hashlib
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import outfit_templates as T
import _preset_parts as PP

SKIN_GAP = 0.0001           # 肌からの浮き (m)
WAIST_TOP = 0.99            # これより上まで覆うときは左右一体 (タイツ)。基準の体の高さ (m)


# {
#   "責務": {"is_skin": "材質が素体の肌かを調べる"},
#   "処理": ["名前で判定する (輪郭線用は除く)"],
#   "引数": {"m": "材質"},
#   "戻り値": {"hit": "肌なら True"}
# }
def is_skin(m):
    return "SKIN" in m.name and "Body" in m.name and m.name[-5:] != "_line"


# {
#   "責務": {"copy_skin": "体を複製して肌の面だけの新しいオブジェクトにする"},
#   "処理": ["ウェイトごと複製する", "肌以外の面と反対側の脚を消す", "分かれた継ぎ目の点をまとめる"],
#   "引数": {"f": "体型情報 Fit", "name": "部品名", "s": "左右 (1 右, -1 左, 0 両方)"},
#   "戻り値": {"ob": "複製したオブジェクト", "bm": "編集中の BMesh"}
# }
def copy_skin(f, name, s):
    ob = f.body.copy()
    ob.data = f.body.data.copy()
    ob.name = "%s_%s" % (f.prefix, name)
    f.coll.objects.link(ob)
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    if ob.data.shape_keys:
        ob.shape_key_clear()
    skin = {i for i, m in enumerate(ob.data.materials) if is_skin(m)}
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin
                                                  or x.calc_center_median().x * s < 0])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    return ob, bm


# {
#   "責務": {"cut_levels": "水平の切れ目を入れ、上端より上を消す"},
#   "処理": ["高さごとに面を分割する", "上端より上の面と、浮いた点を消す"],
#   "引数": {"bm": "BMesh", "levels": "切れ目の高さの列", "top": "上端の高さ"},
#   "戻り値": []
# }
def cut_levels(bm, levels, top):
    for z in sorted(set(levels) | {top}):
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.calc_center_median().z > top])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])


# {
#   "責務": {"leg_axis": "高さごとの脚の中心を返す関数を作る"},
#   "処理": ["高さの帯ごとに肌の点の外形の中心を求める", "腰より上は体の中心線へ寄せる"],
#   "引数": {"f": "体型情報 Fit", "s": "左右 (1 か -1)"},
#   "戻り値": {"axis": "高さ → (x, y) の関数"}
# }
def leg_axis(f, s):
    pts = np.array([co for co, _ in f.wv if co.x * s > 0 and co.z < f.z(1.0)])
    zs, xs, ys = [], [], []
    for z in np.arange(pts[:, 2].min() + 0.02, f.z(0.86), 0.04):
        band = pts[np.abs(pts[:, 2] - z) < 0.03]
        if len(band) > 3:
            zs.append(z)
            xs.append((band[:, 0].min() + band[:, 0].max()) / 2)
            ys.append((band[:, 1].min() + band[:, 1].max()) / 2)

    # {
    #   "責務": {"axis": "高さ z の脚の中心を返す"},
    #   "処理": ["測った値を補間する", "股より上は左右の中央へ移す"],
    #   "引数": {"z": "高さ"},
    #   "戻り値": {"xy": "(x, y)"}
    # }
    def axis(z):
        t = T.smooth01((z - f.z(0.82)) / (f.z(0.98) - f.z(0.82)))
        return float(np.interp(z, zs, xs)) * (1 - t), float(np.interp(z, zs, ys))

    return axis


# {
#   "責務": {"write_uv": "脚を一周する向きと長さの UV を書く"},
#   "処理": ["中心まわりの角度を u、高さ (足先は前後も) を v にする", "継ぎ目をまたぐ面は u を足す"],
#   "引数": {"ob": "布", "f": "体型情報 Fit", "axes": "{左右: 中心の関数}"},
#   "戻り値": []
# }
def write_uv(ob, f, axes):
    me = ob.data
    layer = me.uv_layers.get("outfit_uv") or me.uv_layers.new(name="outfit_uv")
    me.uv_layers.active = layer
    layer.active_render = True
    ankle = f.zs[1]
    for p in me.polygons:
        axis = axes[1 if p.center.x >= 0 else -1] if len(axes) > 1 else next(iter(axes.values()))
        uvs = []
        for vi in p.vertices:
            co = me.vertices[vi].co
            cx, cy = axis(co.z)
            low = T.smooth01((ankle - co.z) / 0.04)
            uvs.append([math.atan2(co.x - cx, co.y - cy) / (2 * math.pi) % 1.0, co.z - max(0.0, co.y - cy) * low])
        if max(u for u, _ in uvs) - min(u for u, _ in uvs) > 0.5:
            uvs = [[u + 1 if u < 0.5 else u, v] for u, v in uvs]
        for li, (u, v) in zip(p.loop_indices, uvs):
            layer.data[li].uv = (u, v / 0.12)


# ---------------------------------------------------------------- 柄と材質
# {
#   "責務": {"pattern_mask": "柄 1 マス分の塗る場所を返す"},
#   "処理": ["種類ごとの式で判定する"],
#   "引数": {"kind": "1 横しま / 2 縦しま / 3 水玉 / 4 アーガイル / 5 ハート", "u": "横 (0〜1 で一周)", "v": "縦 (1 で 12cm)"},
#   "戻り値": {"mask": "True の所が 2 色目"}
# }
def pattern_mask(kind, u, v):
    if kind == 1:
        return (v * 6) % 1 < 0.45
    if kind == 2:
        return (u * 14) % 1 < 0.35
    row = np.floor(v * 4)
    x, y = (u * 8 + 0.5 * (row % 2)) % 1 - 0.5, (v * 4) % 1 - 0.5
    if kind == 3:
        return x * x + y * y < 0.05
    if kind == 4:
        a, b = (u * 4) % 1 - 0.5, (v * 2) % 1 - 0.5
        return (np.abs(a) + np.abs(b) < 0.5) | (np.abs(np.abs(a) - np.abs(b)) < 0.03)
    x, y = x * 3.2, y * 3.2
    return (x * x + y * y - 0.55) ** 3 - x * x * y ** 3 < 0


# {
#   "責務": {"pattern_image": "地の色に柄を描いた画像を作る"},
#   "処理": ["同じ指定があれば返す", "画素ごとに 2 色を選ぶ"],
#   "引数": {"rgb": "地の色", "rgb2": "柄の色", "kind": "柄の番号"},
#   "戻り値": {"img": "画像"}
# }
def pattern_image(rgb, rgb2, kind):
    name = "lw_" + hashlib.md5(repr((tuple(rgb), tuple(rgb2), kind)).encode()).hexdigest()[:10]
    img = bpy.data.images.get(name)
    if img:
        return img
    v, u = (np.mgrid[0:512, 0:512] + 0.5) / 512
    px = np.ones((512, 512, 4), np.float32)
    px[..., :3] = np.where(pattern_mask(kind, u, v)[..., None], np.array(rgb2), np.array(rgb)) / 255
    img = bpy.data.images.new(name, 512, 512, alpha=True)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


# {
#   "責務": {"net_mask": "網目の糸の所だけ 1 になるノードを組む"},
#   "処理": ["斜め 2 方向の周期を作る", "線の近くを 1 にする"],
#   "引数": {"nt": "ノードツリー", "cells": "一周の網目の数"},
#   "戻り値": {"socket": "0/1 の出力"}
# }
def net_mask(nt, cells):
    # {
    #   "責務": {"math_node": "演算ノードを 1 個足す"},
    #   "処理": ["入力をつなぐか値を入れる"],
    #   "引数": {"op": "演算の種類", "a": "入力 1", "b": "入力 2"},
    #   "戻り値": {"socket": "出力"}
    # }
    def math_node(op, a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, val in enumerate((a, b)):
            if isinstance(val, (int, float)):
                n.inputs[i].default_value = val
            else:
                nt.links.new(val, n.inputs[i])
        return n.outputs[0]

    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "outfit_uv"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs[0], sep.inputs[0])
    a = math_node("MULTIPLY", sep.outputs[0], cells)
    b = math_node("MULTIPLY", sep.outputs[1], cells * 0.36)        # 脚の一周 0.33m に合わせて菱形にする
    lines = [math_node("LESS_THAN", math_node("FRACT", math_node(op, a, b), 0.0), 0.16) for op in ("ADD", "SUBTRACT")]
    return math_node("MAXIMUM", lines[0], lines[1])


# {
#   "責務": {"make_sheer": "材質を透ける布にする"},
#   "処理": ["正面は指定の濃さ、斜めほど濃くする", "網なら糸の所だけ残す", "透明と混ぜる"],
#   "引数": {"m": "材質", "density": "正面の濃さ (0〜1)", "net": "一周の網目の数 (0 で網なし)"},
#   "戻り値": []
# }
def make_sheer(m, density, net):
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    src = out.inputs["Surface"].links[0].from_socket
    facing = nt.nodes.new("ShaderNodeLayerWeight")
    facing.inputs["Blend"].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.2, 0.95
    ramp.inputs["To Min"].default_value = density
    ramp.inputs["To Max"].default_value = min(1.0, density + 0.55)
    nt.links.new(facing.outputs["Facing"], ramp.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    if net:
        nt.links.new(net_mask(nt, net), mix.inputs[0])
    else:
        nt.links.new(ramp.outputs["Result"], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(src, mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


# {
#   "責務": {"cloth_material": "色・柄・透け具合を指定した材質を返す"},
#   "処理": ["同名があれば返す", "トゥーン材質を作る", "透ける指定を足す"],
#   "引数": {"f": "体型情報 Fit", "rgb": "地の色", "rgb2": "柄の色", "pattern": "柄の番号 (0 無地)", "density": "濃さ (1 で不透明)", "net": "網目の数"},
#   "戻り値": {"m": "材質"}
# }
def cloth_material(f, rgb, rgb2, pattern, density, net):
    key = repr((tuple(rgb), tuple(rgb2), pattern, round(density, 3), net))
    name = "%s_lw_%s" % (f.prefix, hashlib.md5(key.encode()).hexdigest()[:8])
    m = bpy.data.materials.get(name)
    if m:
        return m
    img = pattern_image(rgb, rgb2, pattern) if pattern else None
    m = f.V.toon(name, img, color=None if img else f.V.lin(tuple(rgb)), shadow=(0.74, 0.66, 0.86))
    if density < 0.999 or net:
        make_sheer(m, density, net)
    return m


# ---------------------------------------------------------------- 布の本体
# {
#   "責務": {"slouch": "ルーズソックスのたるみを付ける"},
#   "処理": ["すねの範囲だけ外へ波打たせる", "ひだを少し斜めにする"],
#   "引数": {"bm": "BMesh", "axis": "脚の中心の関数", "lo": "下端", "hi": "上端", "amp": "ふくらみ (m)"},
#   "戻り値": []
# }
def slouch(bm, axis, lo, hi, amp):
    for v in bm.verts:
        t = (v.co.z - lo) / (hi - lo)
        if not 0 < t < 1:
            continue
        cx, cy = axis(v.co.z)
        d = Vector((v.co.x - cx, v.co.y - cy, 0)).normalized()
        a = math.atan2(d.x, d.y)
        wave = 0.5 - 0.5 * math.cos(2 * math.pi * (v.co.z / 0.026 + 0.22 * math.sin(a * 2 + v.co.z * 40)))
        v.co += d * amp * min(1.0, 3 * t, 6 * (1 - t)) * (0.45 + 0.55 * wave)


# {
#   "責務": {"cuff_levels": "口ゴムの形ごとの色分けの帯を返す"},
#   "処理": ["上端からの距離の範囲を並べる"],
#   "引数": {"cuff": "0 なし / 1 帯 / 2 折り返し / 3 二本線 / 4 幅広の帯"},
#   "戻り値": {"bands": "(上端からの下がり開始, 終了) の列"}
# }
def cuff_levels(cuff):
    return {0: [], 1: [(0.0, 0.014)], 2: [(0.0, 0.032)], 3: [(0.008, 0.015), (0.022, 0.029)], 4: [(0.0, 0.05)]}[cuff]


# {
#   "責務": {"shape_faces": "布の形を整えて材質の番号を分ける"},
#   "処理": ["肌から浮かせる", "たるみを付ける", "折り返しは段差を付ける", "帯の面に 2 番目の材質を割り当てる"],
#   "引数": {"bm": "BMesh", "top": "上端", "cuff": "口ゴムの形", "loose": "(中心の関数, 下端, ふくらみ) か None"},
#   "戻り値": []
# }
def shape_faces(bm, top, cuff, loose):
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        folded = cuff == 2 and v.co.z > top - 0.032 - 1e-4
        v.co += n * (SKIN_GAP + (0.0016 if folded else 0.0))
    if loose:
        slouch(bm, loose[0], loose[1], top - 0.012, loose[2])
    for x in bm.faces:
        depth = top - x.calc_center_median().z
        x.material_index = int(any(a <= depth < b for a, b in cuff_levels(cuff)))
        x.smooth = True


# {
#   "責務": {"underwear_tree": "布の形の下着の当たり判定を作る"},
#   "処理": ["underwear コレクションのリボンとフリル以外の面を集める"],
#   "引数": {},
#   "戻り値": {"tree": "BVH 木。下着が無ければ None"}
# }
def underwear_tree():
    coll = bpy.data.collections.get("underwear")
    verts, polys = [], []
    for o in (coll.objects if coll else []):
        if o.type != "MESH" or "bow" in o.name or "frill" in o.name or "strap" in o.name:
            continue
        b = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys) if polys else None


# {
#   "責務": {"over_underwear": "下着のある所だけ布を下着の外へ出す (肌→下着→服の順)"},
#   "処理": ["頂点の外向きに下着を探して越える量を求める", "周りの頂点へなだらかに広げて動かす"],
#   "引数": {"bm": "BMesh", "gap": "下着からの浮き (m)", "reach": "下着を探す距離 (m)"},
#   "戻り値": []
# }
def over_underwear(bm, gap=0.0011, reach=0.02):
    tree = underwear_tree()
    if not tree:
        return
    bm.normal_update()
    bm.verts.index_update()
    push = [0.0] * len(bm.verts)
    normals = [v.normal.copy() for v in bm.verts]
    for v, n in zip(bm.verts, normals):
        start, far = v.co - n * 0.001, None
        while True:                                  # 重なった下着はいちばん外を取る
            h = tree.ray_cast(start, n, reach - (far or 0.0))
            if h[0] is None:
                break
            far = (h[0] - v.co).dot(n)
            start = h[0] + n * 0.0002
        if far is not None:
            push[v.index] = max(0.0, far + gap)
    for _ in range(3):
        push = [max(push[v.index], 0.85 * max((push[e.other_vert(v).index] for e in v.link_edges), default=0.0))
                for v in bm.verts]
    for v, n in zip(bm.verts, normals):
        v.co += n * push[v.index]


# {
#   "責務": {"leg_cloth": "靴下やタイツの布を 1 枚作る"},
#   "処理": ["肌を切り出す", "切れ目を入れて形を整える", "UV と材質を付ける"],
#   "引数": {"f": "体型情報 Fit", "name": "部品名", "s": "左右 (0 は両脚一体)", "top": "上端の高さ", "spec": "color, color2, cuff, pattern, density, net, loose"},
#   "戻り値": {"ob": "オブジェクト。布が無ければ None"}
# }
def leg_cloth(f, name, s, top, spec):
    # 透ける布は名前に lace を入れる (outfits.update_cover が透ける布とみなし、下の肌と下着を隠さない)
    if spec["density"] < 0.999 or spec["net"]:
        name += "_sheerlace"
    ob, bm = copy_skin(f, name, s)
    axes = {k: leg_axis(f, k) for k in ((s,) if s else (1, -1))}
    levels = [top - d for band in cuff_levels(spec["cuff"]) for d in band]
    loose = None
    if spec["loose"] and s:
        lo = f.z(0.12)
        levels += list(np.arange(lo, top, 0.0055))
        loose = (axes[s], lo, spec["loose"])
    cut_levels(bm, levels, top)
    if not bm.faces:
        bm.free()
        bpy.data.objects.remove(ob)
        return None
    shape_faces(bm, top, spec["cuff"], loose)
    over_underwear(bm)
    bm.to_mesh(ob.data)
    bm.free()
    dress_cloth(f, ob, axes, spec)
    ob["part"] = "socks_" + ("R" if s > 0 else "L") if s else "socks"
    return ob


# {
#   "責務": {"dress_cloth": "布に UV・材質・輪郭線を付ける"},
#   "処理": ["UV を書く", "地と口ゴムの材質を入れる", "不透明なら輪郭線を付ける"],
#   "引数": {"f": "体型情報 Fit", "ob": "布", "axes": "{左右: 中心の関数}", "spec": "色などの指定"},
#   "戻り値": []
# }
def dress_cloth(f, ob, axes, spec):
    write_uv(ob, f, axes)
    idx = [p.material_index for p in ob.data.polygons]
    ob.data.materials.clear()
    opaque = spec["density"] >= 0.999 and not spec["net"]
    ob.data.materials.append(cloth_material(f, spec["color"], spec["color2"], spec["pattern"], spec["density"], spec["net"]))
    band_color = spec["color2"] if spec["cuff"] != 2 else spec["color"]
    ob.data.materials.append(cloth_material(f, band_color, band_color, 0, max(spec["density"], 0.9 if spec["cuff"] else 0), 0))
    ob.data.polygons.foreach_set("material_index", idx)
    if opaque and not spec["pattern"]:
        f.V.add_outline(ob, 0.0005)


# ---------------------------------------------------------------- 口の飾り
# {
#   "責務": {"ring_at": "布の表面を一周する点列を返す"},
#   "処理": ["脚の中心へ向けて光線を当てる"],
#   "引数": {"ob": "布", "axis": "脚の中心の関数", "z": "高さ", "gap": "浮き (m)", "n": "点数"},
#   "戻り値": {"pts": "点の列", "outs": "外向きの列"}
# }
def ring_at(ob, axis, z, gap=0.001, n=36):
    tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    cx, cy = axis(z)
    pts, outs = [], []
    for i in range(n):
        d = Vector((math.sin(2 * math.pi * i / n), math.cos(2 * math.pi * i / n), 0))
        h = tree.ray_cast(Vector((cx, cy, z)) + d * 0.14, -d, 0.14)
        if h[0] is not None:
            pts.append(h[0] + d * gap)
            outs.append(d)
    return pts, outs


# {
#   "責務": {"top_frill": "履き口にフリルを付ける"},
#   "処理": ["口を一周する路を取る", "下向きのフリルと押さえのひもを作る"],
#   "引数": {"f": "体型情報 Fit", "ob": "布", "axis": "中心の関数", "top": "上端", "rgb": "色", "s": "左右"},
#   "戻り値": []
# }
def top_frill(f, ob, axis, top, rgb, s):
    side = "R" if s > 0 else "L"
    pts, outs = ring_at(ob, axis, top - 0.004, 0.0012)
    if len(pts) < 8:
        return
    f.frill("lw_frill_" + side, pts, [o * 0.55 + Vector((0, 0, -1)) for o in outs], outs, 0.022,
            f.mat(rgb), side, pleats=18, part="trim")
    f.tube("lw_frilltie_" + side, pts, 0.0018, f.mat(T.shade_of(rgb, 0.7)), side, closed=True, part="trim")


# {
#   "責務": {"top_ribbon": "履き口の外側に蝶結びを付ける"},
#   "処理": ["外側の点を求める", "左右の輪と垂れと結び目を作る"],
#   "引数": {"f": "体型情報 Fit", "ob": "布", "axis": "中心の関数", "top": "上端", "rgb": "色", "s": "左右"},
#   "戻り値": []
# }
def top_ribbon(f, ob, axis, top, rgb, s):
    side = "R" if s > 0 else "L"
    tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
    cx, cy = axis(top - 0.012)
    n = Vector((s * 0.75, 0.66, 0)).normalized()
    h = tree.ray_cast(Vector((cx, cy, top - 0.012)) + n * 0.14, -n, 0.14)
    if h[0] is None:
        return
    right = n.cross(Vector((0, 0, 1))).normalized()
    m = f.mat(rgb)

    # {
    #   "責務": {"put": "蝶結びの局所座標を世界座標にする"},
    #   "処理": ["右・上・浮きの向きに足す"],
    #   "引数": {"x": "右", "y": "上", "z": "浮き"},
    #   "戻り値": {"p": "点"}
    # }
    def put(x, y, z):
        return h[0] - right * x + Vector((0, 0, y)) + n * (z + 0.0035)

    for k in (1, -1):
        PP.bow_loop(f, "lw_bow_%s%d" % (side, k), put, k, 0.026, m, side, "trim", False)
        f.tube("lw_bowtail_%s%d" % (side, k), [put(0, 0, 0), put(k * 0.008, -0.016, 0.001), put(k * 0.014, -0.034, 0.0)],
               0.0022, m, side, part="trim")
    PP.bow_knot(f, "lw_bowknot_" + side, put, 0.026, m, side, "trim", False)


# ---------------------------------------------------------------- 部品の入口
# {
#   "責務": {"socks": "丈と飾りを指定して靴下を作る (左右別)。腰まで届く丈なら左右一体"},
#   "処理": ["丈を読む", "布を作る", "フリルとリボンを足す"],
#   "引数": {"f": "体型情報 Fit", "top_ref": "基準の体での履き口の高さ (m)", "spec": "leg_cloth の指定と frill, ribbon"},
#   "戻り値": []
# }
def socks(f, top_ref, spec):
    if top_ref >= WAIST_TOP:
        leg_cloth(f, "lw_tights", 0, f.z(top_ref), dict(spec, loose=0))
        return
    if top_ref <= 0.02:
        return
    top = f.z(top_ref)
    for s, side in ((1, "R"), (-1, "L")):
        ob = leg_cloth(f, "lw_sock_" + side, s, top, spec)
        if ob is None:
            continue
        axis = leg_axis(f, s)
        if spec.get("frill"):
            top_frill(f, ob, axis, top, spec["color2"], s)
        if spec.get("ribbon"):
            top_ribbon(f, ob, axis, top, spec["color2"], s)
