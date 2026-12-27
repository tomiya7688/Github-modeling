# アニメ調の女性型素体をゼロから組み立てる生成スクリプト。
# output/gen/measure.json の要約値から頭・胴・手足・顔・髪・骨を作り、テクスチャもここで描く。
# face_presets.json を使った目標の素顔の再現と、確認用の描画も行う。
"""解析の要約値 (output/gen/measure.json) から、アニメ調の女性型素体をゼロから作る。

    blender -b --factory-startup --python-exit-code 1 --python gen_base.py -- \
        [--height 1.59] [--girth 1.0] [--head 1.0] [--blend out.blend] [--render output/gen]

VRM の頂点も画像も読み込まない。形は断面の要約値から組み立て、テクスチャはここで描く。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

# 入出力の基準フォルダと、解析済みの要約値 (M: 平均, META: 標本位置)
ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "output" / "gen" / "measure.json").read_text(encoding="utf-8"))
M, META = DATA["mean"], DATA["meta"]

# 基本色 (sRGB 0〜1)
SKIN = np.array([0.985, 0.855, 0.775])
SKIN_SHADE = (0.97, 0.82, 0.83)
HAIR = np.array([0.40, 0.25, 0.22])
IRIS = np.array([0.20, 0.45, 0.55])
LINE = (0.30, 0.13, 0.12)


# {
#   "責務": {"P": "素体の身長・太さ・部位倍率の調整値を保持する"},
#   "フィールド": {"height": "身長 (m)", "girth": "全体の太さの倍率", "head": "頭の大きさの倍率", "PARTS": "部位別倍率の名前一覧", "shoulder": "肩の倍率", "under": "胸下の倍率", "top": "胸の倍率", "waist": "くびれの倍率", "pelvis": "骨盤の倍率", "hip": "尻の倍率", "thigh_top": "腿の付け根の倍率", "thigh_knee": "膝上の倍率", "shin": "脛の倍率", "foot": "足の倍率"}
# }
class P:
    height = 1.59
    girth = 1.0
    head = 1.0
    # 部位ごとの太さ・大きさの倍率
    PARTS = ("shoulder", "under", "top", "waist", "pelvis", "hip", "thigh_top", "thigh_knee", "shin", "foot")
    shoulder = under = top = waist = pelvis = hip = thigh_top = thigh_knee = shin = foot = 1.0

    # {
    #   "責務": {"H": "現在の身長を返す"},
    #   "処理": ["クラス変数の身長を読む"],
    #   "引数": {},
    #   "戻り値": {"height": "身長 (m)"}
    # }
    @classmethod
    def H(cls):
        return cls.height

    # {
    #   "責務": {"hh": "現在の頭の高さを返す"},
    #   "処理": ["要約値の頭身比に身長と頭の倍率を掛ける"],
    #   "引数": {},
    #   "戻り値": {"hh": "頭の高さ (m)"}
    # }
    @classmethod
    def hh(cls):
        return M["head_h"] * cls.height * cls.head


# {
#   "責務": {"chin_u": "あご先の高さを求める"},
#   "処理": ["身長から頭の高さを引く"],
#   "引数": {},
#   "戻り値": {"u": "あご先の高さ (m)"}
# }
def chin_u():
    return P.H() - P.hh()


# 胴の部位倍率の重みを定義する高さ (身長比)
TORSO_U = [0.49, 0.52, 0.555, 0.595, 0.635, 0.672, 0.712, 0.743, 0.775, 0.805, 0.83]


# {
#   "責務": {"torso_scale": "指定した高さでの胴の太さ倍率を求める"},
#   "処理": ["部位ごとの重み曲線を補間する", "部位倍率を重みで合成する", "横・前・後の倍率にまとめる"],
#   "引数": {"u": "高さ (身長比)"},
#   "戻り値": {"side": "横の倍率", "front": "前の倍率", "back": "後ろの倍率"}
# }
def torso_scale(u):
    """高さ u (身長比) での胴の倍率 (横, 前, 後)"""
    # {
    #   "責務": {"at": "胴の高さ方向の重み表を高さ u で補間する"},
    #   "処理": ["TORSO_U に対して線形補間する"],
    #   "引数": {"vals": "TORSO_U の各高さに対応する重み"},
    #   "戻り値": {"w": "補間した重み"}
    # }
    def at(vals):
        return float(np.interp(u, TORSO_U, vals))

    # {
    #   "責務": {"w": "指定した段を頂点にした山形の重み表を作る"},
    #   "処理": ["中心の段だけ 1、それ以外は 0 の列を作る"],
    #   "引数": {"centre": "山の中心になる段の番号"},
    #   "戻り値": {"weights": "TORSO_U と同じ長さの重みの列"}
    # }
    def w(centre):
        return [max(0.0, 1 - abs(i - centre) / 1.0) for i in range(len(TORSO_U))]

    # 部位ごとの増分 (倍率-1) に高さ方向の重みを掛ける
    pelvis = at([0, .5, 1, 1, .4, 0, 0, 0, 0, 0, 0]) * (P.pelvis - 1)
    hip = at([0, .35, .75, .85, .35, 0, 0, 0, 0, 0, 0]) * (P.hip - 1)
    waist = at(w(5)) * (P.waist - 1)
    under = at(w(6)) * (P.under - 1)
    top = at(w(7)) * (P.top - 1)
    sh = at([0, 0, 0, 0, 0, 0, 0, 0, .6, 1, .2]) * (P.shoulder - 1)
    thigh = at([.6, .55, .3, .05, 0, 0, 0, 0, 0, 0, 0]) * (P.thigh_top - 1)
    # 横・前・後それぞれに効かせる割合で合成する
    side = 1 + thigh + pelvis + hip * 0.35 + waist + under + top * 0.35 + sh
    front = 1 + pelvis * 0.3 + waist + under + top * 1.6
    back = 1 + pelvis * 0.3 + hip * 1.6 + waist + under + top * 0.1
    return side, front, back


# {
#   "責務": {"shoulder_dx": "肩幅の調整で腕全体が左右にずれる量を求める"},
#   "処理": ["肩倍率の増分に上腕の骨の x を掛ける"],
#   "引数": {},
#   "戻り値": {"dx": "ずれ量 (身長比)"}
# }
def shoulder_dx():
    """肩幅の調整で腕全体が左右に動く量 (身長比)"""
    return (P.shoulder - 1) * M["bone_leftUpperArm"][0]


# {
#   "責務": {"W": "(左右, 前, 上) の座標を Blender 座標に変換する"},
#   "処理": ["前方向の符号を反転する"],
#   "引数": {"x": "左右", "f": "前", "u": "上"},
#   "戻り値": {"co": "Blender 座標 (正面は -Y)"}
# }
def W(x, f, u):
    """(左右, 前, 上) → Blender 座標 (正面は -Y)"""
    return (x, -f, u)


# {
#   "責務": {"smooth_interp": "Catmull-Rom で滑らかに補間する"},
#   "処理": ["x を範囲内に丸める", "区間を探して傾きを求める", "3次エルミート式で値を計算する"],
#   "引数": {"x": "補間したい位置", "xs": "節点の位置", "ys": "節点の値"},
#   "戻り値": {"y": "補間値"}
# }
def smooth_interp(x, xs, ys):
    """Catmull-Rom 補間 (範囲外は端の値)"""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    x = np.clip(np.asarray(x, float), xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, x, side="right") - 1, 0, len(xs) - 2)
    # 各節点の傾き
    m = np.gradient(ys, xs)
    h = xs[i + 1] - xs[i]
    s = (x - xs[i]) / h
    return ((2 * s ** 3 - 3 * s ** 2 + 1) * ys[i] + (s ** 3 - 2 * s ** 2 + s) * h * m[i]
            + (-2 * s ** 3 + 3 * s ** 2) * ys[i + 1] + (s ** 3 - s ** 2) * h * m[i + 1])


# ---------------------------------------------------------------- メッシュと材質の道具
# {
#   "責務": {"new_obj": "頂点と面からメッシュオブジェクトを作ってシーンに置く"},
#   "処理": ["メッシュを作る", "UV があれば頂点ごとに割り当てる", "滑らか表示と材質を設定する", "シーンにリンクする"],
#   "引数": {"name": "オブジェクト名", "verts": "頂点座標の列", "faces": "面の頂点番号の列", "mat": "割り当てる材質", "uvs": "頂点ごとの UV", "smooth": "滑らか表示にするか"},
#   "戻り値": {"ob": "作成したオブジェクト"}
# }
def new_obj(name, verts, faces, mat=None, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    me.update()
    if uvs is not None:
        layer = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                layer.data[li].uv = uvs[me.loops[li].vertex_index]
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


# {
#   "責務": {"image": "RGBA 配列から Blender の画像を作る"},
#   "処理": ["画像を確保する", "画素を書き込んでパックする"],
#   "引数": {"name": "画像名", "rgba": "高さ×幅×4 の画素配列"},
#   "戻り値": {"img": "作成した画像"}
# }
def image(name, rgba):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.pack()
    return img


# {
#   "責務": {"toon_light_ramp": "面の向きから明暗の境目を作るノードを組む"},
#   "処理": ["法線をカメラ空間にする", "固定の光の向きとの内積を取る", "境目の範囲へ変換する"],
#   "引数": {"N": "ノードを作る関数", "L": "ノードをつなぐ関数", "shift": "影の境目の位置"},
#   "戻り値": {"ramp": "明暗の値を出すノード"}
# }
def toon_light_ramp(N, L, shift):
    geo = N("ShaderNodeNewGeometry")
    vt = N("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    L(geo.outputs["Normal"], vt.inputs[0])
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    L(vt.outputs[0], dot.inputs[0])
    dot.inputs[1].default_value = Vector((-0.35, 0.45, -0.82)).normalized()
    ramp = N("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = shift - 0.06
    ramp.inputs["From Max"].default_value = shift + 0.06
    L(dot.outputs["Value"], ramp.inputs["Value"])
    return ramp


# {
#   "責務": {"toon_shade_mix": "影色と白を切り替えて色に掛ける段を組む"},
#   "処理": ["明暗で影色と白を混ぜる", "乗算ノードへつなぐ"],
#   "引数": {"N": "ノードを作る関数", "L": "ノードをつなぐ関数", "ramp": "明暗の出力ノード", "lin": "sRGB を線形色にする関数", "shade": "影側に掛ける色"},
#   "戻り値": {"mul": "地の色を受ける乗算ノード"}
# }
def toon_shade_mix(N, L, ramp, lin, shade):
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    L(ramp.outputs[0], mix.inputs["Factor"])
    mix.inputs["A"].default_value = lin(shade)
    mix.inputs["B"].default_value = (1, 1, 1, 1)
    mul = N("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    L(mix.outputs["Result"], mul.inputs["A"])
    return mul


# {
#   "責務": {"toon_flat_color": "単色または頂点色の地を影の段へ掛ける"},
#   "処理": ["地の色を設定する", "属性名があれば頂点色と掛け合わせる"],
#   "引数": {"N": "ノードを作る関数", "L": "ノードをつなぐ関数", "mul": "色を掛けるノード", "lin": "sRGB を線形色にする関数", "color": "地の色", "attr": "頂点色の属性名"},
#   "戻り値": []
# }
def toon_flat_color(N, L, mul, lin, color, attr):
    mul.inputs["B"].default_value = lin(color)
    if attr:  # 頂点色を塗り分けの層として掛ける
        at = N("ShaderNodeAttribute")
        at.attribute_name = attr
        tint = N("ShaderNodeMix")
        tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
        tint.inputs["Factor"].default_value = 1.0
        tint.inputs["A"].default_value = lin(color)
        L(at.outputs["Color"], tint.inputs["B"])
        L(tint.outputs["Result"], mul.inputs["B"])


# {
#   "責務": {"toon_image_surface": "画像の地を影の段へ掛けて出力につなぐ"},
#   "処理": ["画像ノードを作る", "抜きなら透明と混ぜる", "出力へつなぐ"],
#   "引数": {"N": "ノードを作る関数", "L": "ノードをつなぐ関数", "mul": "色を掛けるノード", "em": "発光ノード", "out": "出力ノード", "img": "貼る画像", "alpha": "画像のアルファで抜くか"},
#   "戻り値": []
# }
def toon_image_surface(N, L, mul, em, out, img, alpha):
    tex = N("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "EXTEND"
    L(tex.outputs["Color"], mul.inputs["B"])
    if alpha:
        tr = N("ShaderNodeBsdfTransparent")
        ms = N("ShaderNodeMixShader")
        L(tex.outputs["Alpha"], ms.inputs["Fac"])
        L(tr.outputs[0], ms.inputs[1])
        L(em.outputs[0], ms.inputs[2])
        L(ms.outputs[0], out.inputs["Surface"])
    else:
        L(em.outputs[0], out.inputs["Surface"])


# {
#   "責務": {"toon": "照明なしで2階調になる発光材質を作る"},
#   "処理": ["明暗の段を組む", "画像がなければ単色か頂点色を掛ける", "画像があれば貼って出力する"],
#   "引数": {"name": "材質名", "color": "地の色 (sRGB)", "shade": "影側に掛ける色", "shift": "影の境目の位置", "img": "貼る画像", "alpha": "画像のアルファで抜くか", "attr": "塗り分けに使う頂点色の属性名"},
#   "戻り値": {"mat": "作成した材質"}
# }
def toon(name, color=(1, 1, 1), shade=SKIN_SHADE, shift=-0.1, img=None, alpha=False, attr=None):
    """カメラ空間の法線と光の向きで2階調にする発光材質 (照明不要)。色は sRGB で指定"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    lin = lambda c: tuple(float(v) ** 2.2 for v in c) + (1.0,)
    ramp = toon_light_ramp(N, L, shift)
    mul = toon_shade_mix(N, L, ramp, lin, shade)
    em = N("ShaderNodeEmission")
    L(mul.outputs["Result"], em.inputs["Color"])
    if img is None:
        toon_flat_color(N, L, mul, lin, color, attr)
        L(em.outputs[0], out.inputs["Surface"])
        return mat
    toon_image_surface(N, L, mul, em, out, img, alpha)
    return mat


# {
#   "責務": {"outline": "反転ハル方式の輪郭線をオブジェクトに付ける"},
#   "処理": ["裏面が透明な線の材質を作る", "線を出さない面は透明の欄に割り当てる", "Solidify モディファイアを足す"],
#   "引数": {"ob": "対象オブジェクト", "width": "線の太さ (m)", "color": "線の色", "skip": "頂点座標を受けて線を出さないなら真を返す関数"},
#   "戻り値": []
# }
def outline(ob, width, color=(0.42, 0.22, 0.2), skip=None):
    """反転ハル。裏面は透明にする。skip(co) が真の頂点には線を出さない"""
    mat = bpy.data.materials.new("outline")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out, ms, geo = N("ShaderNodeOutputMaterial"), N("ShaderNodeMixShader"), N("ShaderNodeNewGeometry")
    em, tr = N("ShaderNodeEmission"), N("ShaderNodeBsdfTransparent")
    em.inputs["Color"].default_value = tuple(v ** 2.2 for v in color) + (1,)
    L(geo.outputs["Backfacing"], ms.inputs["Fac"])
    L(em.outputs[0], ms.inputs[1])
    L(tr.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs["Surface"])
    slots = ob.data.materials
    if skip:  # 線を出さない面は、反転ハル側が透明の材質になる欄へ割り当てる
        clear = bpy.data.materials.new("outline")
        clear.use_nodes = True
        ct = clear.node_tree
        ct.nodes.clear()
        cout, ctr = ct.nodes.new("ShaderNodeOutputMaterial"), ct.nodes.new("ShaderNodeBsdfTransparent")
        ct.links.new(ctr.outputs[0], cout.inputs["Surface"])
        slots.append(slots[0])
        slots.append(mat)
        slots.append(clear)
        for poly in ob.data.polygons:
            if all(skip(ob.data.vertices[i].co) for i in poly.vertices):
                poly.material_index = 1
    else:
        slots.append(mat)
    mod = ob.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = width
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = 2 if skip else len(slots) - 1
    mod.use_rim = False


# {
#   "責務": {"recalc": "メッシュの面の法線を外向きに揃える"},
#   "処理": ["bmesh で法線を再計算して書き戻す"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": []
# }
def recalc(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"loft": "同じ点数の閉じた輪を順につないで筒を作る"},
#   "処理": ["隣り合う輪を四角面でつなぐ", "指定した端は中心点で扇状に塞ぐ"],
#   "引数": {"rings": "輪 (座標の列) の列", "cap_start": "始端を塞ぐか", "cap_end": "終端を塞ぐか"},
#   "戻り値": {"verts": "頂点の列", "faces": "面の列"}
# }
def loft(rings, cap_start=True, cap_end=True):
    """同じ点数の閉じた輪を順に繋ぐ"""
    n = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    for flag, start in ((cap_start, 0), (cap_end, (len(rings) - 1) * n)):
        if flag:
            c = len(verts)
            verts.append(tuple(np.mean(verts[start:start + n], axis=0)))
            for k in range(n):
                faces.append((start + k, start + (k + 1) % n, c))
    return verts, faces


# ---------------------------------------------------------------- 頭の形
# 頭の断面を取った高さと、前面を取った横位置の割合
HT = META["HEAD_T"]
FS = META["FRONT_S"]
NOSE_T = M["nose_t"]


# {
#   "責務": {"head_section": "高さ t の頭の断面の寸法を求める"},
#   "処理": ["頬の幅と頭蓋の幅を混ぜる", "前面の奥行きを求め頭頂は丸屋根に寄せる", "後頭部の半径を求める", "あご先と頭頂をすぼめる"],
#   "引数": {"t": "高さ (0=あご先, 1=頭頂)"},
#   "戻り値": {"w": "半幅", "fr": "横位置ごとの前面の奥行き", "back": "後ろ側の半径の列"}
# }
def head_section(t):
    """高さ t (0=あご, 1=頭頂) の断面の要約値 (頭の高さ比)"""
    ha = META["HEAD_A"]
    hr = np.array(M["head_rad"])
    w_face = smooth_interp(t, HT, M["face_halfw"])
    w_skull = smooth_interp(t, HT, hr[:, ha.index(90)])
    # 上へ行くほど頬の幅から頭蓋の幅へ切り替える割合
    k = np.clip((t - 0.72) / 0.14, 0, 1)
    w = float(w_face * (1 - k) + w_skull * k)
    # 前面の奥行きを求め、頭頂側は丸屋根の形に寄せる
    front = np.array(M["face_front"])
    fr = [float(smooth_interp(t, HT, front[:, i])) for i in range(len(FS))]
    top_front = float(smooth_interp(t, HT, hr[:, 0]))
    dome = [top_front * max(0.0, 1 - s * s) ** 0.3 for s in FS]
    fr = [a * (1 - k) + b * k for a, b in zip(fr, dome)]
    if t < 0.06 and not PRESET:  # あご先は小さく丸める
        w = min(w, 0.46 * math.sqrt(max(t, 0.0) + 0.0001))
    # 後頭部の半径
    sk = np.array(M["skull_back"])
    back = [float(smooth_interp(t, HT, sk[:, i])) for i in range(sk.shape[1])]
    if PRESET and t < 0.006:
        w *= 0.3
    if t > 0.98:
        q = max(0.0, (1 - t) / 0.02) ** 0.55
        w, fr, back = w * q, [v * q for v in fr], [v * q for v in back]
    return w, fr, back


# {
#   "責務": {"front_f": "顔の前面の奥行きを求める"},
#   "処理": ["断面の前面曲線を補間する", "鼻の狭い山を足す"],
#   "引数": {"t": "高さ", "x": "左右の位置 (頭の高さ比)", "sec": "計算済みの断面 (省略時は求める)"},
#   "戻り値": {"f": "頭の軸からの奥行き (頭の高さ比)"}
# }
def front_f(t, x, sec=None):
    """前面の奥行き (頭の軸から)。x, 戻り値とも頭の高さ比"""
    w, fr, _ = sec or head_section(t)
    s = min(abs(x) / max(w, 1e-6), 1.0)
    base = list(fr)
    base[0] = fr[1] + 0.004  # 鼻は別の狭い山にする
    f = float(np.interp(s, FS, base))
    nose = max(0.0, fr[0] - base[0]) * math.exp(-(x / 0.022) ** 2)
    return f + nose


# {
#   "責務": {"under_floor": "頭の下面の高さを前後位置から求める"},
#   "処理": ["折れ線の表を補間する"],
#   "引数": {"f": "前後位置"},
#   "戻り値": {"t": "下面の高さ"}
# }
def under_floor(f):
    """頭の下面の高さ (t)。あご先は 0、首の付け根へ少し上がり、後頭部はうなじの高さで終わる"""
    return float(np.interp(f, [-0.45, -0.3, -0.18, -0.05, 0.13, 0.19, 0.25, 0.31], [0.17, 0.12, 0.075, 0.055, 0.045, 0.028, 0.012, 0.0]))


# {
#   "責務": {"lifted": "下面の形に合わせて下部の頂点の高さを持ち上げる"},
#   "処理": ["下面の高さを t が 0.3 に近いほど弱めて足す"],
#   "引数": {"t": "元の高さ", "f": "前後位置"},
#   "戻り値": {"t": "持ち上げた高さ"}
# }
def lifted(t, f):
    return t + under_floor(f) * max(0.0, 1 - t / 0.3)


# 輪の前半分の分割数と、後ろ側の点を置く角度
FRONT_N = 30
BACK_DEG = list(range(100, 181, 10))


# {
#   "責務": {"head_ring": "高さ t の頭の水平な輪郭を1周分作る"},
#   "処理": ["前面は中央を密にした横位置で点を取る", "後ろは角度ごとの半径で点を取る", "左側を鏡映する"],
#   "引数": {"t": "高さ"},
#   "戻り値": {"pts": "(x, f) の列"}
# }
def head_ring(t):
    """右耳側→正面→左→後ろ と一周する輪 (頭の高さ比の x, f)"""
    sec = head_section(t)
    w, fr, back = sec
    ss = np.sin(np.linspace(-math.pi / 2, math.pi / 2, FRONT_N * 2 + 1))
    ss = np.sign(ss) * np.abs(ss) ** 1.25
    pts = [(s * w, front_f(t, s * w, sec)) for s in ss]
    side_f = pts[-1][1]
    angs = [90, 110, 130, 155, 180]
    # 後ろ側は角度ごとの半径から点を作り、側面の前後位置へつなげる
    tail = []
    for a in BACK_DEG[:-1]:
        r = float(np.interp(a, angs, back))
        x = w * r / max(back[0], 1e-6) * math.sin(math.radians(a))
        f = r * math.cos(math.radians(a)) + side_f * (1 - (a - 90) / 90) ** 1.6
        tail.append((x, f))
    pts += tail + [(0.0, -back[-1])] + [(-x, f) for x, f in tail[::-1]]
    return pts


# {
#   "責務": {"head_point": "顔の前面上の点を Blender 座標で返す"},
#   "処理": ["前面の奥行きを求めて座標に直す"],
#   "引数": {"x": "左右の位置", "t": "高さ", "offset": "前へ浮かせる量 (m)"},
#   "戻り値": {"co": "Blender 座標"}
# }
def head_point(x, t, offset=0.0):
    """前面の点を Blender 座標で返す (offset は m、前向き)"""
    hh = P.hh()
    f = front_f(t, x)
    return W(x * hh, M["head_axis_f"] * P.H() + f * hh + offset, chin_u() + t * hh)


# {
#   "責務": {"eye_outline": "目の開口の輪郭点を作る"},
#   "処理": ["要約した輪郭を角度で再標本化する", "拡大率と左右を反映する"],
#   "引数": {"n": "点の数", "scale": "拡大率", "side": "左右 (1 か -1)"},
#   "戻り値": {"pts": "(x, t, f) の配列"}
# }
def eye_outline(n=48, scale=1.0, side=1):
    """開口の輪郭: (x, t, f) の配列。角度0が目尻、90°が上"""
    loop = np.array(M["eye_loop"])
    dep = np.array(M["eye_loop_depth"])
    a0 = np.arange(len(loop)) * 2 * math.pi / len(loop)
    a = np.arange(n) * 2 * math.pi / n
    dx = np.interp(a, a0, loop[:, 0], period=2 * math.pi)
    dt = np.interp(a, a0, loop[:, 1], period=2 * math.pi)
    f = np.interp(a, a0, dep, period=2 * math.pi)
    return np.stack([side * (M["eye_cx"] + dx * scale), M["eye_t"] + dt * scale, f], axis=1)


# {
#   "責務": {"eye_depth": "白目の皿の奥行きを求める"},
#   "処理": ["中心からの角度と距離の割合を求める", "縁の奥行きと中央のくぼみを補間する"],
#   "引数": {"x": "左右の位置", "t": "高さ", "side": "左右 (1 か -1)"},
#   "戻り値": {"f": "奥行き (頭の高さ比)"}
# }
def eye_depth(x, t, side):
    """白目の皿の奥行き。縁は開口の奥行き、中央は引っ込む"""
    loop = np.array(M["eye_loop"])
    cx, ct = side * M["eye_cx"], M["eye_t"]
    dx, dt = (x - cx) * side, t - ct
    a = math.atan2(dt / (M["eye_h"] / 2), dx / (M["eye_w"] / 2))
    a0 = np.arange(len(loop)) * 2 * math.pi / len(loop)
    ex = np.interp(a, a0, loop[:, 0], period=2 * math.pi)
    et = np.interp(a, a0, loop[:, 1], period=2 * math.pi)
    rho = min(1.0, math.hypot(dx, dt) / max(math.hypot(ex, et), 1e-6))
    edge = np.interp(a, a0, M["eye_loop_depth"], period=2 * math.pi)
    centre = np.mean(M["eye_loop_depth"]) - (PRESET["dish"] if PRESET else 0.03)
    return float(centre + (edge - centre) * rho ** 2.2)


# {
#   "責務": {"eye_point": "白目の面上の点を Blender 座標で返す"},
#   "処理": ["奥行きを求めて座標に直す"],
#   "引数": {"x": "左右の位置", "t": "高さ", "side": "左右 (1 か -1)", "offset": "前へ浮かせる量 (m)"},
#   "戻り値": {"co": "Blender 座標"}
# }
def eye_point(x, t, side, offset=0.0):
    hh = P.hh()
    return W(x * hh, M["head_axis_f"] * P.H() + eye_depth(x, t, side) * hh + offset, chin_u() + t * hh)


# ---------------------------------------------------------------- 顔の絵
# 顔テクスチャ関連
TEX_W = 0.9  # 正面投影テクスチャが覆う幅 (頭の高さ比)


# {
#   "責務": {"face_uv": "正面投影の顔テクスチャの UV を返す"},
#   "処理": ["x を画像幅に対する比に直す"],
#   "引数": {"x": "左右の位置", "t": "高さ"},
#   "戻り値": {"uv": "(u, v)"}
# }
def face_uv(x, t):
    return (x / TEX_W + 0.5, t)


# {
#   "責務": {"grid_xy": "テクスチャ描画用の座標格子を作る"},
#   "処理": ["2軸を等分して格子にする"],
#   "引数": {"res": "一辺の画素数", "xr": "横の範囲", "tr": "縦の範囲"},
#   "戻り値": {"X": "横座標の格子", "T": "縦座標の格子"}
# }
def grid_xy(res, xr, tr):
    x = np.linspace(xr[0], xr[1], res)
    t = np.linspace(tr[0], tr[1], res)
    return np.meshgrid(x, t)


# {
#   "責務": {"blend": "マスクの濃さで色を画像に重ねる"},
#   "処理": ["濃さを 0〜1 に丸める", "RGB を線形に混ぜる"],
#   "引数": {"img": "書き換える画像", "mask": "混ぜる割合の配列", "color": "重ねる色", "amount": "濃さの倍率"},
#   "戻り値": []
# }
def blend(img, mask, color, amount=1.0):
    a = np.clip(mask * amount, 0, 1)[..., None]
    img[..., :3] = img[..., :3] * (1 - a) + np.array(color) * a


# {
#   "責務": {"soft_ellipse": "縁をぼかした楕円のマスクを作る"},
#   "処理": ["楕円の距離を求めて縁を線形に落とす"],
#   "引数": {"X": "横座標の格子", "T": "縦座標の格子", "cx": "中心の横", "ct": "中心の縦", "rx": "横半径", "rt": "縦半径", "soft": "ぼかしの幅"},
#   "戻り値": {"mask": "0〜1 の配列"}
# }
def soft_ellipse(X, T, cx, ct, rx, rt, soft=1.0):
    d = np.sqrt(((X - cx) / rx) ** 2 + ((T - ct) / rt) ** 2)
    return np.clip((1 - d) / soft + 0.5, 0, 1)


# あご裏の影色を塗っておくテクスチャ隅の UV
UNDER_UV = (0.985, 0.02)


# {
#   "責務": {"face_texture": "顔の肌テクスチャを描く"},
#   "処理": ["地色と明るい中央を塗る", "頬とまぶたの色と二重線を描く", "鼻と口を描く", "あご下と影色の隅を塗る"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "顔の画像"}
# }
def face_texture(res=1024):
    X, T = grid_xy(res, (-TEX_W / 2, TEX_W / 2), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = SKIN
    blend(img, soft_ellipse(X, T, 0, 0.34, 0.30, 0.34, 1.6), (1.0, 0.915, 0.86), 0.75)
    # 目の中心と口の高さ・半幅
    ecx, et = M["eye_cx"], M["eye_t"]
    mt = M["mouth_t"]
    mw = 0.060
    # 左右の頬・目まわりの色
    for s in (-1, 1):
        blend(img, soft_ellipse(X, T, s * 0.205, 0.27, 0.10, 0.055, 1.6) * np.clip((0.30 - np.abs(X)) / 0.07, 0, 1),
              (0.98, 0.66, 0.62), 0.28)
        blend(img, soft_ellipse(X, T, s * ecx, et + 0.045, 0.095, 0.05, 1.4), (0.96, 0.72, 0.68), 0.25)
        u2 = (X - s * ecx) / 0.085
        blend(img, np.clip(1 - np.abs(T - (et + 0.070 - 0.020 * u2 * u2)) / 0.028, 0, 1) * np.clip(1.3 - np.abs(u2), 0, 1),
              (0.90, 0.62, 0.58), 0.25)
        # 二重の線
        u = (X - s * ecx) * s / 0.075
        line = np.clip(1 - np.abs(T - (et + 0.096 - 0.022 * u * u)) / 0.0035, 0, 1) * (np.abs(u - 0.1) < 0.75)
        blend(img, line, (0.70, 0.40, 0.34), 0.7)
    # 鼻: 小さな影の線
    blend(img, soft_ellipse(X, T, 0.008, NOSE_T - 0.016, 0.004, 0.015, 0.9), (0.80, 0.50, 0.43), 0.6)
    # 口
    # 口の線と唇の色
    u = X / mw
    curve = mt + 0.006 * u * u - 0.003
    line = np.clip(1.6 - np.abs(T - curve) / 0.0028, 0, 1) * np.clip((1 - np.abs(u)) * 4, 0, 1)
    blend(img, soft_ellipse(X, T, 0, mt - 0.017, 0.038, 0.015, 1.5), (0.95, 0.62, 0.60), 0.4)
    blend(img, line, (0.62, 0.27, 0.25), 0.95)
    blend(img, soft_ellipse(X, T, 0, mt - 0.012, 0.012, 0.005, 1.0), (1.0, 0.93, 0.9), 0.55)
    blend(img, np.clip((0.04 - T) / 0.05, 0, 1), (0.93, 0.72, 0.66), 0.35)
    img[(X > 0.40) & (T < 0.06), :3] = SKIN * (0.975, 0.89, 0.885)  # あご裏の影色 (UNDER_UV)
    return image("tex_face", img)


# {
#   "責務": {"eye_white_texture": "白目のテクスチャを描く"},
#   "処理": ["地色を塗る", "上まぶた沿いと左右の端に影を重ねる"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "白目の画像"}
# }
def eye_white_texture(res=256):
    X, T = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = (0.97, 0.955, 0.955)
    arch = 0.42 - 0.35 * X * X  # 上まぶたに沿う影
    blend(img, np.clip((T - arch + 0.42) / 0.5, 0, 1), (0.72, 0.62, 0.70), 0.85)
    blend(img, np.clip((T - arch - 0.02) / 0.3, 0, 1), (0.52, 0.40, 0.50), 0.8)
    blend(img, np.clip((np.abs(X) - 0.6) / 0.4, 0, 1), (0.93, 0.80, 0.80), 0.5)
    return image("tex_eyewhite", img)


# {
#   "責務": {"iris_texture": "虹彩のテクスチャを描く"},
#   "処理": ["縦グラデーションの地を塗る", "放射状の筋と輪を描く", "瞳孔・三日月・影・外周を重ねて円形に抜く"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "虹彩の画像"}
# }
def iris_texture(res=768):
    """層: 地の縦グラデ → 放射の筋 → 内側の明るい輪 → 瞳孔 → 下の三日月 → 上まぶたの影 → 外周"""
    rng = np.random.default_rng(5)
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    R = np.sqrt(X * X + Y * Y)
    ang = np.arctan2(Y, X)
    img = np.zeros((res, res, 4))
    k = np.clip((0.6 - Y) / 1.5, 0, 1)[..., None]
    img[..., :3] = IRIS * 0.35 * (1 - k) + np.clip(IRIS * 1.6, 0, 1) * k
    light = np.clip(IRIS * 1.7 + 0.25, 0, 1)
    warm = np.clip(IRIS * 0.9 + (0.30, 0.22, 0.02), 0, 1)
    for n, colour, r0, r1, amp in ((70, IRIS * 0.35, 0.36, 0.92, 0.55), (55, light, 0.34, 0.75, 0.45), (26, warm, 0.30, 0.55, 0.5)):
        for _ in range(n):
            a0, width = rng.uniform(-math.pi, math.pi), rng.uniform(0.012, 0.04)
            a, b = r0 + rng.uniform(0, 0.12), r1 - rng.uniform(0, 0.2)
            d = np.abs(np.angle(np.exp(1j * (ang - a0))))
            m = np.clip(1 - d / width, 0, 1) * np.clip((R - a) * 12, 0, 1) * np.clip((b - R) * 12, 0, 1)
            blend(img, m, colour, amp)
    ragged = 0.47 + 0.035 * np.sin(ang * 17) + 0.02 * np.sin(ang * 29 + 2)
    blend(img, np.clip(1 - np.abs(R - ragged) / 0.07, 0, 1), light, 0.45)
    blend(img, soft_ellipse(X, Y, 0, 0.03, 0.30, 0.37, 0.18), IRIS * 0.10, 1.0)
    outer = soft_ellipse(X, Y, 0, -0.50, 0.70, 0.40, 0.45) * (1 - soft_ellipse(X, Y, 0, -0.24, 0.60, 0.33, 0.4))
    blend(img, outer, light, 0.9)
    blend(img, soft_ellipse(X, Y, 0, -0.68, 0.38, 0.11, 0.9), (0.90, 1.0, 0.95), 0.75)
    lid = np.clip((Y - (0.34 - 0.3 * X * X)) / 0.34, 0, 1)
    blend(img, lid, IRIS * 0.10, 0.92)
    blend(img, soft_ellipse(X, Y, 0, 0.36, 0.55, 0.10, 1.2), IRIS * 0.9, 0.35)
    blend(img, np.clip((R - 0.80) / 0.10, 0, 1), IRIS * 0.13, 0.95)
    blend(img, np.clip(1 - np.abs(R - 0.79) / 0.035, 0, 1) * (Y < 0.1), IRIS * 1.1, 0.4)
    img[..., 3] = np.clip((1.0 - R) / 0.015, 0, 1)
    return image("tex_iris", img)


# {
#   "責務": {"hilite_texture": "瞳のハイライトのテクスチャを描く"},
#   "処理": ["4つの楕円をアルファにした白画像を作る"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "ハイライトの画像"}
# }
def hilite_texture(res=256):
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    a = soft_ellipse(X, Y, 0.34, 0.34, 0.20, 0.16, 0.3)
    b = soft_ellipse(X, Y, -0.36, -0.40, 0.09, 0.07, 0.4) * 0.85
    c = soft_ellipse(X, Y, 0.52, 0.10, 0.07, 0.06, 0.5) * 0.9
    d = soft_ellipse(X, Y, -0.18, -0.55, 0.035, 0.03, 0.6) * 0.8
    img[..., 3] = np.maximum.reduce([a, b, c, d])
    return image("tex_hilite", img)


# ---------------------------------------------------------------- 頭
# {
#   "責務": {"jaw_profile": "正面から見た下あごの輪郭線を作る"},
#   "処理": ["口の高さとあご先で折れる折れ線を作る", "区間を外へふくらませる", "角を移動平均で丸める"],
#   "引数": {},
#   "戻り値": {"t": "高さの配列", "w": "半幅の配列"}
# }
def jaw_profile():
    """正面の輪郭 (高さ t, 半幅)。折れは口の高さとあご先の 2 回で、間の区間は外へ軽くふくらむ"""
    t = np.linspace(0.0, 0.37, 371)
    w = np.interp(t, [0.0, 0.010, 0.135, 0.37], [0.006, 0.036, 0.272, 0.338])
    for lo, hi, bulge in ((0.010, 0.135, 0.014), (0.135, 0.37, 0.016)):
        u = np.clip((t - lo) / (hi - lo), 0, 1)
        w += bulge * 4 * u * (1 - u)
    # 角は少しだけ丸める (両端はそのまま)
    soft = np.convolve(np.pad(w, 9, mode="reflect", reflect_type="odd"), np.ones(19) / 19, mode="valid")
    return t, soft


# 正面のあご輪郭 (一度だけ計算する)
JAW_T, JAW_W = jaw_profile()


# {
#   "責務": {"shape_jaw": "頭の下半分を目標のあごの輪郭に合わせて変形する"},
#   "処理": ["今の輪郭の半幅を辺の交点から測る", "目標との比で外側の頂点を横へ寄せる", "頬を前へ出す"],
#   "引数": {"bm": "頭の bmesh", "hh": "頭の高さ (m)"},
#   "戻り値": []
# }
def shape_jaw(bm, hh):
    """下半分の外側を横に寄せ、正面の投影が JAW の折れ線になるようにする"""
    # {
    #   "責務": {"rel": "頂点の位置を頭の高さ比の (x, t) にする"},
    #   "処理": ["あご先を基準に割る"],
    #   "引数": {"v": "bmesh の頂点"},
    #   "戻り値": {"x": "左右の位置", "t": "高さ"}
    # }
    def rel(v):
        return v.co.x / hh, (v.co.z - chin_u()) / hh

    # 今の輪郭の半幅は、辺と水平面の交点から取る (頂点の区間最大だと段になる)
    # 辺の両端の (x, t)
    e = np.array([[*rel(a), *rel(b)] for a, b in (ed.verts for ed in bm.edges)])
    x0, t0, x1, t1 = e.T
    # 高さごとの現在の半幅を now に集める
    zs = np.arange(0.0, 0.4601, 0.0025)
    now = []
    for z in zs:
        m = (t0 - z) * (t1 - z) <= 0
        q = np.clip((z - t0[m]) / np.where(t1[m] == t0[m], 1, t1[m] - t0[m]), 0, 1)
        now.append(np.abs(x0[m] + (x1[m] - x0[m]) * q).max(initial=0.012))
    # 上端は現在の幅につなげる
    top = float(np.interp(0.45, zs, now))
    want = np.interp(zs, np.append(JAW_T, 0.45), np.append(JAW_W, top))
    for v in bm.verts:
        x, t = rel(v)
        if not -0.01 < t < 0.45:
            continue
        w = float(np.interp(t, zs, now))
        k = min(max((abs(x) / w - 0.20) / 0.75, 0.0), 1.0)
        v.co.x *= 1 + (float(np.interp(t, zs, want)) / w - 1) * k * k * (3 - 2 * k)
    # 頬の肉: 斜めから見て前にも張るように、口の少し上の外寄りを前へ出す
    for v in bm.verts:
        x, t = rel(v)
        if -v.co.y > M["head_axis_f"] * P.H() + 0.1 * hh:
            v.co.y -= 0.018 * hh * math.exp(-((abs(x) - 0.19) / 0.07) ** 2 - ((t - 0.20) / 0.085) ** 2)


# {
#   "責務": {"punch_boundary_loop": "楕円内の前面を消して残った境界を1周の順に並べる"},
#   "処理": ["範囲内の前側の頂点を削除する", "境界の辺を集める", "隣をたどって輪にする"],
#   "引数": {"bm": "頭の bmesh", "rho": "楕円中心からの距離の割合を返す関数", "front": "頂点が前側か調べる関数", "cut": "抜く範囲の楕円半径比"},
#   "戻り値": {"loop": "境界頂点の列"}
# }
def punch_boundary_loop(bm, rho, front, cut):
    dead = [v for v in bm.verts if front(v) and rho(v) < cut]
    bmesh.ops.delete(bm, geom=dead, context="VERTS")
    edges = [e for e in bm.edges if e.is_boundary and all(rho(v) < cut + 1.2 and front(v) for v in e.verts)]
    adj = {}
    for e in edges:
        a, b = e.verts
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    start = next(iter(adj))
    loop, prev = [start], None
    while True:
        cur = loop[-1]
        nxt = next(v for v in adj[cur] if v is not prev)
        if nxt is start:
            break
        prev = cur
        loop.append(nxt)
    return loop


# {
#   "責務": {"align_loop": "境界の輪の回る向きと開始点をそろえる"},
#   "処理": ["回転方向が逆なら反転する", "角度が最小の頂点を先頭にする"],
#   "引数": {"loop": "開口の境界頂点の列", "ang": "開口中心まわりの角度を返す関数"},
#   "戻り値": {"loop": "並べ直した頂点の列"}
# }
def align_loop(loop, ang):
    turns = sum(((ang(loop[(i + 1) % len(loop)]) - ang(loop[i]) + math.pi) % (2 * math.pi) - math.pi)
                for i in range(len(loop)))
    if turns < 0:
        loop.reverse()
    k0 = min(range(len(loop)), key=lambda i: ang(loop[i]))
    loop = loop[k0:] + loop[:k0]
    return loop


# {
#   "責務": {"stitch_opening": "境界と開口の縁の間を中間の輪を挟んで面で張る"},
#   "処理": ["中間と縁の頂点を作る", "2つの輪を四角面でつなぐ", "境界とは角度順に三角形でつなぐ"],
#   "引数": {"bm": "頭の bmesh", "loop": "開口の境界頂点の列", "ang": "開口中心まわりの角度を返す関数", "mid_co": "中間の輪の座標", "rim_co": "開口の縁の座標", "N": "周方向の分割数"},
#   "戻り値": []
# }
def stitch_opening(bm, loop, ang, mid_co, rim_co, N):
    mid = [bm.verts.new(c) for c in mid_co]
    rim = [bm.verts.new(c) for c in rim_co]
    for i in range(N):
        j = (i + 1) % N
        bm.faces.new((mid[i], mid[j], rim[j], rim[i]))
    oa = [ang(v) for v in loop]
    for i in range(1, len(oa)):
        oa[i] = max(oa[i], oa[i - 1] + 1e-5)
    ia = [2 * math.pi * i / N for i in range(N)]
    i = j = 0
    L, K = len(loop), N
    while i < L or j < K:
        na = oa[i + 1] if i + 1 < L else oa[0] + 2 * math.pi
        nb = ia[j + 1] if j + 1 < K else 2 * math.pi
        if i < L and (na <= nb or j >= K):
            tri = (loop[i % L], loop[(i + 1) % L], mid[j % K])
            i += 1
        else:
            tri = (loop[i % L], mid[(j + 1) % K], mid[j % K])
            j += 1
        if len(set(tri)) == 3 and bm.faces.get(tri) is None:
            bm.faces.new(tri)


# {
#   "責務": {"head_shell_mesh": "高さごとの輪を積んで頭の殻を作る"},
#   "処理": ["開口まわりを密にした高さに輪を置く", "筒にして頭頂を塞ぐ", "あご裏を1点に閉じる"],
#   "引数": {"hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"verts": "頂点の列", "faces": "面の列"}
# }
def head_shell_mesh(hh, f0):
    ts = np.unique(np.concatenate([
        [0.0008, 0.004, 0.009], np.linspace(0.017, 0.12, 11), np.linspace(0.12, 0.34, 34), np.linspace(0.34, 0.56, 24),
        np.linspace(0.56, 0.96, 30), [0.975, 0.988, 0.996]]))
    rings = [[W(x * hh, f0 + f * hh, chin_u() + lifted(t, f) * hh) for x, f in head_ring(t)] for t in ts]
    verts, faces = loft(rings, cap_start=False, cap_end=True)
    # あごの裏は首の中へ閉じる
    n = len(rings[0])
    c = len(verts)
    verts.append(W(0, f0 + 0.06 * hh, chin_u() + 0.12 * hh))
    faces += [((k + 1) % n, k, c) for k in range(n)]
    return verts, faces


# {
#   "責務": {"head_bmesh": "頂点と面から bmesh を作る"},
#   "処理": ["頂点を追加する", "面を追加する"],
#   "引数": {"verts": "頂点の列", "faces": "面の列"},
#   "戻り値": {"bm": "作成した bmesh"}
# }
def head_bmesh(verts, faces):
    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    for f in faces:
        bm.faces.new([bv[i] for i in f])
    bm.verts.ensure_lookup_table()
    return bm


# {
#   "責務": {"punch_eyes": "左右の目の開口を抜く"},
#   "処理": ["中間の輪と縁の座標を作る", "左右それぞれ開口する"],
#   "引数": {"punch": "開口を抜く関数", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)", "N": "周方向の分割数"},
#   "戻り値": []
# }
def punch_eyes(punch, hh, f0, N):
    for side in (1, -1):
        mid_pts, edge_pts = eye_outline(N, 1.2, side), eye_outline(N, 1.0, side)
        punch(side * M["eye_cx"], M["eye_t"], M["eye_w"] / 2, M["eye_h"] / 2, side,
              [head_point(p[0], p[1]) for p in mid_pts],
              [W(p[0] * hh, f0 + p[2] * hh, chin_u() + p[1] * hh) for p in edge_pts], 1.42)


# {
#   "責務": {"punch_mouth": "口の閉じた切れ目を抜く"},
#   "処理": ["縁と中間の輪の座標を作る", "開口する"],
#   "引数": {"punch": "開口を抜く関数", "N": "周方向の分割数"},
#   "戻り値": []
# }
def punch_mouth(punch, N):
    mid_co, rim_co = [], []
    for i in range(N):
        a = 2 * math.pi * i / N
        x = MOUTH_HW * math.cos(a)
        rim_co.append(head_point(x, mouth_curve(x) + (0.00005 if PRESET else 0.0007) * math.sin(a)))
        x2 = 0.068 * math.cos(a)
        mid_co.append(head_point(x2, M["mouth_t"] + 0.028 * math.sin(a)))
    punch(0.0, M["mouth_t"], 0.068, 0.028, 1, mid_co, rim_co, 1.3)


# {
#   "責務": {"bm_head_xt": "頂点の位置を頭の高さ比の (x, t) にする"},
#   "処理": ["あご先を基準に割る"],
#   "引数": {"v": "bmesh の頂点", "hh": "頭の高さ (m)"},
#   "戻り値": {"x": "左右の位置", "t": "高さ"}
# }
def bm_head_xt(v, hh):
    return v.co.x / hh, (v.co.z - chin_u()) / hh


# {
#   "責務": {"punch_opening": "楕円の範囲を抜いて開口の縁まで面を張り直す"},
#   "処理": ["境界の輪を取り出す", "向きと開始点をそろえる", "縁まで面を張る"],
#   "引数": {"bm": "頭の bmesh", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)", "cx": "中心の x", "ct": "中心の高さ", "ea": "横半径", "eb": "縦半径", "side": "角度0を向ける左右 (1 か -1)", "mid_co": "中間の輪の座標", "rim_co": "開口の縁の座標", "cut": "抜く範囲の楕円半径比"},
#   "戻り値": []
# }
def punch_opening(bm, hh, f0, cx, ct, ea, eb, side, mid_co, rim_co, cut):
    """楕円の範囲を抜き、外周 → 中間の輪 → 開口の縁 と三角形で繋ぐ (角度0は side の向き)"""
    N = len(rim_co)

    # {
    #   "責務": {"rho": "楕円中心からの距離の割合を求める"},
    #   "処理": ["半径で割った距離を計算する"],
    #   "引数": {"v": "bmesh の頂点"},
    #   "戻り値": {"r": "1 で楕円の縁"}
    # }
    def rho(v):
        x, t = bm_head_xt(v, hh)
        return math.hypot((x - cx) / ea, (t - ct) / eb)

    # {
    #   "責務": {"front": "頂点が頭の前側にあるか調べる"},
    #   "処理": ["奥行きを閾値と比べる"],
    #   "引数": {"v": "bmesh の頂点"},
    #   "戻り値": {"is_front": "前側なら真"}
    # }
    def front(v):
        return -v.co.y > f0 + 0.1 * hh

    loop = punch_boundary_loop(bm, rho, front, cut)

    # {
    #   "責務": {"ang": "開口の中心まわりの角度を求める"},
    #   "処理": ["楕円を円に直して角度を取る"],
    #   "引数": {"v": "bmesh の頂点"},
    #   "戻り値": {"angle": "0〜2π の角度"}
    # }
    def ang(v):
        x, t = bm_head_xt(v, hh)
        return math.atan2((t - ct) / eb, (x - cx) * side / ea) % (2 * math.pi)

    loop = align_loop(loop, ang)
    stitch_opening(bm, loop, ang, mid_co, rim_co, N)


# {
#   "責務": {"punch_openings": "頭に目と口の開口を作る"},
#   "処理": ["開口用の関数を用意する", "目を抜く", "口を抜く"],
#   "引数": {"bm": "頭の bmesh", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def punch_openings(bm, hh, f0):
    punch = lambda *a: punch_opening(bm, hh, f0, *a)
    N = 48
    punch_eyes(punch, hh, f0, N)
    punch_mouth(punch, N)


# {
#   "責務": {"refine_head_shape": "あご下をならし輪郭と法線を整える"},
#   "処理": ["下面の頂点を繰り返し平滑化する", "通常はあごの形を整える", "法線を再計算する"],
#   "引数": {"bm": "頭の bmesh", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def refine_head_shape(bm, hh, f0):
    under = [v for v in bm.verts
             if (v.co.z - chin_u()) / hh < 0.24 and not v.is_boundary
             and (-v.co.y < f0 + 0.27 * hh or (abs(v.co.x) > 0.09 * hh and v.co.z > chin_u() + 0.03 * hh))]
    for _ in range(3 if PRESET else 18):
        bmesh.ops.smooth_vert(bm, verts=under, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    if not PRESET:  # 素顔の再現では断面をそのまま使い、輪郭を削り直さない
        shape_jaw(bm, hh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


# {
#   "責務": {"assign_head_uv": "頭の面に正面投影の UV を付ける"},
#   "処理": ["前面は顔の座標を使う", "後頭部は肌色の一点にする"],
#   "引数": {"bm": "頭の bmesh", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def assign_head_uv(bm, hh, f0):
    uv = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        back = -face.calc_center_median().y < f0 + 0.03 * hh
        for lp in face.loops:
            x, t = lp.vert.co.x / hh, (lp.vert.co.z - chin_u()) / hh
            lp[uv].uv = (0.02, 0.5) if back else face_uv(x, t)


# {
#   "責務": {"head_object": "bmesh を頭のオブジェクトにする"},
#   "処理": ["メッシュに変換する", "滑らか表示と顔の材質を設定してリンクする"],
#   "引数": {"bm": "頭の bmesh", "mats": "材質の辞書"},
#   "戻り値": {"ob": "頭のオブジェクト", "me": "頭のメッシュ"}
# }
def head_object(bm, mats):
    me = bpy.data.meshes.new("head")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("head", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mats["face"])
    return ob, me


# {
#   "責務": {"flatten_face_normals": "顔の影が平らになるように法線を編集する"},
#   "処理": ["軸から放射する法線を作る", "前面ほど強く混ぜて設定する"],
#   "引数": {"me": "頭のメッシュ", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def flatten_face_normals(me, hh, f0):
    normals = []
    for v in me.vertices:
        g = Vector(v.normal)
        t = (v.co.z - chin_u()) / hh
        centre = Vector((0, -f0, chin_u() + min(max(t, 0.35), 0.62) * hh))
        s = (v.co - centre)
        s.z *= 0.6
        front = min(max((-v.co.y - f0) / (0.25 * hh), 0), 1)
        normals.append(g.lerp(s.normalized(), 0.75 * front).normalized())
    me.normals_split_custom_set_from_vertices(normals)


# {
#   "責務": {"add_vowel_keys": "母音の表情キーを追加する"},
#   "処理": ["基準キーを作る", "母音ごとに口の変位を書く"],
#   "引数": {"ob": "対象のオブジェクト", "me": "頭のメッシュ"},
#   "戻り値": []
# }
def add_vowel_keys(ob, me):
    ob.shape_key_add(name="Basis")
    for name in VOWELS:
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, v in enumerate(me.vertices):
            key.data[i].co = v.co + mouth_offset(v.co, name)


# {
#   "責務": {"add_blink_keys": "まばたきの表情キーを追加する"},
#   "処理": ["両目・左・右のキーにまばたきの変位を書く"],
#   "引数": {"ob": "対象のオブジェクト", "me": "頭のメッシュ"},
#   "戻り値": []
# }
def add_blink_keys(ob, me):
    for name, sides in (("Blink", (1, -1)), ("Blink_L", (1,)), ("Blink_R", (-1,))):
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, v in enumerate(me.vertices):
            key.data[i].co = v.co + blink_offset(v.co, sides)


# {
#   "責務": {"add_joy_key": "笑顔で口角が上がる表情キーを追加する"},
#   "処理": ["口の周囲の前面の頂点を口角ほど持ち上げる"],
#   "引数": {"ob": "対象のオブジェクト", "me": "頭のメッシュ", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def add_joy_key(ob, me, hh, f0):
    key = ob.shape_key_add(name="Joy_mouth", from_mix=False)
    key.value = 0.0
    for i, v in enumerate(me.vertices):
        x, t = v.co.x / hh, (v.co.z - chin_u()) / hh
        u = abs(x) / 0.065
        w = (min(u * u, 1.0) - 0.25) * math.exp(-max(0.0, u - 1) ** 2 * 4 - ((t - M["mouth_t"]) / 0.05) ** 2)
        if -v.co.y > f0 + 0.2 * hh:
            key.data[i].co = v.co + Vector((0, 0, 0.020 * hh * w))


# {
#   "責務": {"build_head": "目と口の開口と表情キーを持つ頭を作る"},
#   "処理": ["殻を作る", "目と口を抜く", "形と UV と法線を整える", "表情キーを足す"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"ob": "頭のオブジェクト"}
# }
def build_head(mats):
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    verts, faces = head_shell_mesh(hh, f0)

    bm = head_bmesh(verts, faces)

    punch_openings(bm, hh, f0)

    refine_head_shape(bm, hh, f0)
    assign_head_uv(bm, hh, f0)
    ob, me = head_object(bm, mats)

    # 影を平らにする法線編集: 面の法線と、軸から放射する滑らかな法線を混ぜる
    flatten_face_normals(me, hh, f0)

    # 表情キー
    add_vowel_keys(ob, me)
    add_blink_keys(ob, me)
    add_joy_key(ob, me, hh, f0)
    return ob


# 口の切れ目の半幅 (頭の高さ比)
MOUTH_HW = 0.044
# 母音ごとの (半幅の倍率, 上へ開く量, 下へ開く量, 前へ出す量, 歯を下げる量)  長さは頭の高さ比
VOWELS = {
    "A": (0.92, 0.009, 0.040, 0.000, 0.004),
    "I": (1.18, 0.007, 0.011, 0.000, 0.012),
    "U": (0.48, 0.008, 0.012, 0.016, 0.000),
    "E": (1.04, 0.008, 0.023, 0.000, 0.008),
    "O": (0.62, 0.013, 0.031, 0.010, 0.000),
}


# {
#   "責務": {"mouth_curve": "口の切れ目の高さを横位置から求める"},
#   "処理": ["プリセットがあれば点列を補間する", "なければ放物線で求める"],
#   "引数": {"x": "左右の位置"},
#   "戻り値": {"t": "口の線の高さ"}
# }
def mouth_curve(x):
    if PRESET:
        pts = PRESET["mouth_xt"]
        return float(np.interp(x, [a for a, _ in pts], [b for _, b in pts]))
    u = x / 0.060
    return M["mouth_t"] + 0.006 * u * u - 0.003


# {
#   "責務": {"mouth_offset": "母音の表情による頂点の移動量を求める"},
#   "処理": ["口の周辺以外は動かさない", "口の線からの上下と距離で影響を弱める", "開閉・横幅・前出しを合成する"],
#   "引数": {"co": "頂点の元の座標", "name": "母音名"},
#   "戻り値": {"offset": "移動ベクトル"}
# }
def mouth_offset(co, name):
    hh = P.hh()
    x, t = co.x / hh, (co.z - chin_u()) / hh
    if -co.y < M["head_axis_f"] * P.H() + 0.2 * hh or abs(x) > 0.14 or abs(t - M["mouth_t"]) > 0.11:
        return Vector((0, 0, 0))
    # 母音の係数と、口の線からの上下距離 d
    wk, up, down, fwd, _ = VOWELS[name]
    d = t - mouth_curve(max(-0.060, min(0.060, x)))
    u = min(abs(x) / MOUTH_HW, 1.0)
    shape = math.sqrt(max(0.0, 1 - u * u))
    near = max(0.0, 1 - max(0.0, abs(d) - 0.0015) / (0.05 if d > 0 else 0.085)) ** 1.5
    side = max(0.0, 1 - max(0.0, abs(x) - MOUTH_HW) / 0.06)
    dt = (up if d > 0 else -down) * shape * near * side
    dx = x * (wk - 1) * near * side
    return Vector((dx * hh, -fwd * hh * near * side * (0.4 + 0.6 * shape), dt * hh))


# {
#   "責務": {"mouth_patch": "顔の前面より奥に曲面の帯を1枚作る"},
#   "処理": ["横と縦に格子点を置く", "奥行き関数だけ引っ込めて面を張る"],
#   "引数": {"name": "オブジェクト名", "mat": "材質", "xr": "横の半幅", "tr": "横位置から (下端, 上端) を返す関数", "depth": "横と縦の割合から引っ込み量を返す関数", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)", "nx": "横の点数", "nt": "縦の点数"},
#   "戻り値": {"ob": "作成したオブジェクト"}
# }
def mouth_patch(name, mat, xr, tr, depth, hh, f0, nx=16, nt=10):
    verts, faces = [], []
    for j in range(nt):
        q = j / (nt - 1)
        for i in range(nx):
            p = i / (nx - 1) * 2 - 1
            x = p * xr
            lo, hi = tr(p)
            t = lo + (hi - lo) * q
            verts.append(W(x * hh, f0 + (front_f(t, x) - depth(p, q)) * hh, chin_u() + t * hh))
    for j in range(nt - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    return new_obj(name, verts, faces, mat)


# {
#   "責務": {"add_teeth_keys": "上の歯に母音の表情キーを付ける"},
#   "処理": ["基準キーを作る", "母音ごとに歯を下げる"],
#   "引数": {"teeth": "歯のオブジェクト", "hh": "頭の高さ (m)"},
#   "戻り値": []
# }
def add_teeth_keys(teeth, hh):
    teeth.shape_key_add(name="Basis")
    for name, v in VOWELS.items():
        key = teeth.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, vert in enumerate(teeth.data.vertices):
            key.data[i].co = vert.co + Vector((0, 0, -v[4] * hh))


# {
#   "責務": {"mouth_parts": "口の中の口腔・上の歯・舌を作る"},
#   "処理": ["口腔を作る", "歯を作る", "舌を作る", "歯に表情キーを付ける"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"parts": "[口腔, 歯, 舌]"}
# }
def mouth_parts(mats):
    """切れ目の奥の口腔、上の歯、舌。開いたときだけ見える"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    mt = M["mouth_t"]
    # 口腔・上の歯・舌
    cave = mouth_patch("mouth_cavity", mats["mouth"], 0.085, lambda p: (mt - 0.065, mt + 0.028),
                       lambda p, q: 0.012 + 0.05 * (1 - p * p) * math.sin(math.pi * q), hh, f0)
    teeth = mouth_patch("teeth", mats["teeth"], 0.042,
                        lambda p: (mouth_curve(p * 0.042) + 0.004, mouth_curve(p * 0.042) + 0.018),
                        lambda p, q: 0.009 + 0.012 * p * p, hh, f0)
    tongue = mouth_patch("tongue", mats["tongue"], 0.040,
                         lambda p: (mt - 0.052, mt - 0.052 + 0.024 * math.sqrt(max(0, 1 - p * p))),
                         lambda p, q: 0.040 - 0.022 * q, hh, f0)
    add_teeth_keys(teeth, hh)
    return [cave, teeth, tongue]


# {
#   "責務": {"lid_curves": "指定した横位置の開口の上縁と下縁の高さを求める"},
#   "処理": ["輪郭点を上下に分ける", "それぞれを横位置で補間する"],
#   "引数": {"x": "左右の位置", "side": "左右 (1 か -1)"},
#   "戻り値": {"heights": "[上縁の t, 下縁の t]"}
# }
def lid_curves(x, side):
    """開口の上縁と下縁の高さ t"""
    rim = eye_outline(96, 1.0, side)
    ct = M["eye_t"]
    out = []
    for sel in (rim[rim[:, 1] >= ct - 0.002], rim[rim[:, 1] <= ct + 0.002]):
        sel = sel[np.argsort(sel[:, 0])]
        out.append(float(np.interp(x, sel[:, 0], sel[:, 1])))
    return out


# {
#   "責務": {"blink_offset": "まばたきで目を閉じる頂点の移動量を求める"},
#   "処理": ["目の範囲外は動かさない", "閉じる線を決める", "上下のまぶたやまつ毛を寄せる", "前へ少し出す"],
#   "引数": {"co": "頂点の元の座標", "sides": "閉じる側の列 (1 と -1)", "lash": "まつ毛用の動きにするか", "flip": "毛先の回り方を逆にするか"},
#   "戻り値": {"offset": "移動ベクトル"}
# }
def blink_offset(co, sides, lash=False, flip=False):
    """上まぶたを下ろし、下まぶたを少し上げて閉じる変位"""
    hh = P.hh()
    x, t = co.x / hh, (co.z - chin_u()) / hh
    out = Vector((0, 0, 0))
    if -co.y < M["head_axis_f"] * P.H() + 0.15 * hh:
        return out
    ew = M["eye_w"] / 2
    for side in sides:
        dx = (x - side * M["eye_cx"]) * side / ew
        limit = 1.7 if lash else 1.45
        if abs(dx) > limit:
            continue
        # 閉じる線は下縁から少し上
        top, bot = lid_curves(x, side)
        closed = bot + (top - bot) * 0.22
        side_fall = 1.0 if abs(dx) <= 1 else max(0.0, 1 - (abs(dx) - 1) / (limit - 1))
        if lash:  # まつ毛は下りながら細くなる
            tn = closed + (t - top) * (-0.35 if flip else 0.4)
            dz = (tn - t) * side_fall
        elif t >= (top + bot) / 2:
            dz = (closed - top) * max(0.0, 1 - max(0.0, t - top) / 0.09) * side_fall
        elif t >= bot - 0.05:
            dz = (closed - bot) * max(0.0, 1 - max(0.0, bot - t) / 0.05) * side_fall
        else:
            continue
        forward = 0.045 * hh * max(0.0, 1 - min(abs(dx), 1.0) ** 2 * 0.6) * min(abs(dz) / 0.02, 1.0)
        out += Vector((0, -forward, dz * hh))
    return out


# {
#   "責務": {"disc_faces": "中心へ縮む同心の輪を面でつなぐ"},
#   "処理": ["輪どうしを四角面でつなぐ", "最内の輪を中心点へ閉じる"],
#   "引数": {"N": "周方向の分割数", "K": "中心へ向かう輪の数"},
#   "戻り値": {"faces": "面の列"}
# }
def disc_faces(N, K):
    faces = []
    for k in range(K - 1):
        for i in range(N):
            j = (i + 1) % N
            faces.append((k * N + i, k * N + j, (k + 1) * N + j, (k + 1) * N + i))
    for i in range(N):
        faces.append(((K - 1) * N + i, (K - 1) * N + (i + 1) % N, K * N))
    return faces


# {
#   "責務": {"eye_white_part": "片目の白目の皿を作る"},
#   "処理": ["開口の縁から中心へ輪を並べる", "UV を付けて面にする"],
#   "引数": {"mats": "材質の辞書", "side": "左右 (1 か -1)", "tag": "左右や部位の名前", "N": "周方向の分割数", "K": "中心へ向かう輪の数"},
#   "戻り値": {"ob": "白目のオブジェクト"}
# }
def eye_white_part(mats, side, tag, N, K):
    rim = eye_outline(N, 1.0, side)
    verts, uvs = [], []
    cx, ct = side * M["eye_cx"], M["eye_t"]
    for k in range(K, 0, -1):
        q = k / K
        for i in range(N):
            x = cx + (rim[i, 0] - cx) * q * (1.0 if k < K else 1.0)
            t = ct + (rim[i, 1] - ct) * q
            verts.append(eye_point(x, t, side))
            uvs.append((0.5 + (x - cx) * side / M["eye_w"], 0.5 + (t - ct) / M["eye_h"]))
    verts.append(eye_point(cx, ct, side))
    uvs.append((0.5, 0.5))
    faces = disc_faces(N, K)
    return new_obj("eyewhite_" + tag, verts, faces, mats["white"], uvs)


# {
#   "責務": {"iris_disc": "開口内に切った虹彩の円盤の頂点と UV を作る"},
#   "処理": ["虹彩の半径で輪を並べて縁の内側へ丸める", "面をつなぐ"],
#   "引数": {"clamp": "開口の外の点を縁へ戻す関数", "side": "左右 (1 か -1)", "off": "面から浮かせる量 (m)", "N": "周方向の分割数", "K": "中心へ向かう輪の数", "icx": "虹彩の中心 x", "ict": "虹彩の中心の高さ", "rx": "虹彩の横半径", "rt": "虹彩の縦半径"},
#   "戻り値": {"verts": "頂点", "uvs": "UV", "faces": "面"}
# }
def iris_disc(clamp, side, off, N, K, icx, ict, rx, rt):
    verts, uvs = [], []
    for k in range(K, 0, -1):
        q = k / K
        for i in range(N):
            a = 2 * math.pi * i / N
            x, t = clamp(icx + rx * q * math.cos(a), ict + rt * q * math.sin(a))
            verts.append(eye_point(x, t, side, off))
            # ハイライトは左右とも同じ向きに入る
            uvs.append((0.5 + (x - icx) / (2 * rx), 0.5 + (t - ict) / (2 * rt)))
    x, t = clamp(icx, ict)
    verts.append(eye_point(x, t, side, off))
    uvs.append((0.5 + (x - icx) / (2 * rx), 0.5 + (t - ict) / (2 * rt)))
    faces = disc_faces(N, K)
    return verts, uvs, faces


# {
#   "責務": {"iris_parts": "片目の虹彩とハイライトを重ねる"},
#   "処理": ["開口の縁を角度順にする", "少し手前へずらした2枚の円盤を作る"],
#   "引数": {"mats": "材質の辞書", "side": "左右 (1 か -1)", "tag": "左右や部位の名前", "N": "周方向の分割数", "K": "中心へ向かう輪の数"},
#   "戻り値": {"objs": "作成したオブジェクトの列"}
# }
def iris_parts(mats, side, tag, N, K):
    objs = []
    cx, ct = side * M["eye_cx"], M["eye_t"]
    # 虹彩とハイライト: 白目の手前の別の面。開口の外は切る
    icx, ict = side * M["iris_cx"], M["iris_t"]
    rx, rt = M["iris_vis_w"] / 2 * 1.02, M["iris_vis_h"] / 2
    loop = eye_outline(96, 0.995, side)
    ang_l = np.arctan2((loop[:, 1] - ct) / M["eye_h"], (loop[:, 0] - cx) / M["eye_w"])
    order = np.argsort(ang_l)

    # {
    #   "責務": {"clamp": "開口の外にはみ出す点を縁へ戻す"},
    #   "処理": ["中心からの角度で縁の点を求める", "縁より遠ければ縮める"],
    #   "引数": {"x": "左右の位置", "t": "高さ"},
    #   "戻り値": {"point": "丸めた (x, t)"}
    # }
    def clamp(x, t):
        a = math.atan2((t - ct) / M["eye_h"], (x - cx) / M["eye_w"])
        lx = np.interp(a, ang_l[order], loop[order, 0], period=2 * math.pi)
        lt = np.interp(a, ang_l[order], loop[order, 1], period=2 * math.pi)
        d, lim = math.hypot(x - cx, t - ct), math.hypot(lx - cx, lt - ct)
        return (cx + (x - cx) * lim / d, ct + (t - ct) * lim / d) if d > lim else (x, t)

    for name, mat, off in (("iris", mats["iris"], 0.0006), ("hilite", mats["hilite"], 0.0011)):
        verts, uvs, faces = iris_disc(clamp, side, off, N, K, icx, ict, rx, rt)
        objs.append(new_obj(f"{name}_{tag}", verts, faces, mat, uvs))
    return objs


# {
#   "責務": {"eye_parts": "左右の目の部品を作る"},
#   "処理": ["白目を作る", "虹彩とハイライトを作る"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"objs": "作成したオブジェクトの列"}
# }
def eye_parts(mats):
    hh = P.hh()
    objs = []
    for side, tag in ((1, "L"), (-1, "R")):
        # 白目: 開口と同じ縁を持つ皿 (頭の穴を塞ぐ)
        N, K = 48, 8
        objs.append(eye_white_part(mats, side, tag, N, K))

        objs += iris_parts(mats, side, tag, N, K)
    return objs


# {
#   "責務": {"ribbon": "顔の表面に沿う帯 (眉やまつ毛) を作る"},
#   "処理": ["各点の上下を3分割して面を張る"],
#   "引数": {"name": "名前の接頭辞", "pts": "(x, t下, t上) の列", "mat": "材質", "lift": "面から浮かせる量 (m)", "sides": "作る側の列"},
#   "戻り値": {"out": "左右の帯オブジェクト"}
# }
def ribbon(name, pts, mat, lift=0.0012, sides=(1, -1)):
    """pts: (x, t下, t上) の列。顔の表面に沿う帯"""
    out = []
    for side in sides:
        verts, faces = [], []
        for x, tb, tt in pts:
            for k in range(3):
                t = tb + (tt - tb) * k / 2
                verts.append(head_point(side * x, t, lift))
        for i in range(len(pts) - 1):
            for k in range(2):
                a = i * 3 + k
                faces.append((a, a + 3, a + 4, a + 1))
        out.append(new_obj(f"{name}_{'L' if side > 0 else 'R'}", verts, faces, mat))
    return out


# {
#   "責務": {"jaw_line": "あごの下の輪郭線を管で作る"},
#   "処理": ["下縁の奥行きを測って左右平均でならす", "あごの折れ線に沿って管を作る", "線より奥のあご裏を影色の UV にする"],
#   "引数": {"head": "頭のオブジェクト", "mats": "材質の辞書"},
#   "戻り値": {"ob": "あご線のオブジェクト"}
# }
def jaw_line(head, mats):
    """あごの下縁 (正面で見える下の輪郭) に沿う線。反転ハルは下面の折り重なりで途切れるので別に引く"""
    hh, f0 = P.hh(), M["head_axis_f"] * P.H()
    co = [v.co for v in head.data.vertices]
    e = np.array([[*co[a], *co[b]] for a, b in (ed.vertices for ed in head.data.edges)])
    a, b = e[:, :3], e[:, 3:]
    front = (-a[:, 1] > f0) & (-b[:, 1] > f0)
    # 線を引く横位置
    xs = np.linspace(-0.279, 0.279, 121)
    depth = []  # 下の縁の奥行き。頂点そのままだと前後に暴れるので、左右を合わせて強く均す
    for x in xs * hh:
        m = front & ((a[:, 0] - x) * (b[:, 0] - x) <= 0) & (a[:, 0] != b[:, 0])
        q = (x - a[m, 0]) / (b[m, 0] - a[m, 0])
        hit = a[m] + (b[m] - a[m]) * q[:, None]
        low = hit[hit[:, 2] < chin_u() + 0.3 * hh]
        depth.append(low[np.argmin(low[:, 2]), 1])
    depth = (np.array(depth) + np.array(depth)[::-1]) / 2
    depth = np.convolve(np.pad(depth, 7, mode="edge"), np.ones(15) / 15, mode="valid")
    # 線の太さ
    r = 0.00042 * P.H() / 1.6
    # 高さは shape_jaw の折れ線そのもの。線が面に埋もれないよう半径ぶん下と前へ出す
    pts = np.stack([xs * hh, depth - 0.7 * r, chin_u() + np.interp(np.abs(xs), JAW_W, JAW_T) * hh - 0.5 * r], axis=1)
    radii = r * np.clip((1.04 - np.abs(np.linspace(-1, 1, len(pts)))) / 0.16, 0.2, 1.0)
    verts, faces = tube(pts, radii, 8)
    # 線より後ろのあご裏は首と同じ影の色にする (顔テクスチャの隅の影色へ UV を寄せる)
    uv = head.data.uv_layers.active.data
    for p in head.data.polygons:
        x, t = p.center.x / hh, (p.center.z - chin_u()) / hh
        if t < np.interp(abs(x), JAW_W, JAW_T) + 0.035 and abs(x) < 0.26 and p.normal.z < -0.25 and -p.center.y < -np.interp(x * hh, xs * hh, depth) - 0.004 * hh:
            for i in p.loop_indices:
                uv[i].uv = UNDER_UV
    ob = new_obj("jaw_line", verts, faces, mats["jawline"])
    recalc(ob)
    return ob


# {
#   "責務": {"upper_lash": "上まつ毛の帯を作る"},
#   "処理": ["上縁に沿う点を取り位置で太さを変える", "左右の帯にする"],
#   "引数": {"mats": "材質の辞書", "upper": "上まぶたの輪郭点", "lo": "上まぶたの内側の端の x", "hi": "上まぶたの外側の端の x"},
#   "戻り値": {"objs": "帯オブジェクトの列"}
# }
def upper_lash(mats, upper, lo, hi):
    line_x = M["line_cx"] + np.linspace(-1, 1, len(M["line_top"])) * M["line_halfw"]
    lash = []
    for x in np.linspace(lo - 0.014, hi + 0.040, 40):
        if x < lo:
            edge = float(upper[0, 1]) - (lo - x) * 0.3
        elif x <= hi:
            edge = float(np.interp(x, upper[:, 0], upper[:, 1]))
        else:  # 目尻の外は少し下がって消える
            edge = float(upper[-1, 1]) - 0.002 + (x - hi) * 0.5
        s = (x - lo) / (hi + 0.040 - lo)
        thick = float(np.interp(s, [-0.06, 0.12, 0.45, 0.75, 0.88, 1.0], [0.002, 0.016, 0.027, 0.031, 0.023, 0.002]))
        lash.append((x, edge - 0.001, edge + thick))
    objs = ribbon("lash", lash, mats["lash"], 0.0018)
    return objs


# {
#   "責務": {"lash_flicks": "目尻の毛束を左右に作る"},
#   "処理": ["上縁上の根元から先細りの曲がった面を作る"],
#   "引数": {"mats": "材質の辞書", "upper": "上まぶたの輪郭点", "lo": "上まぶたの内側の端の x", "hi": "上まぶたの外側の端の x"},
#   "戻り値": {"objs": "毛束オブジェクトの列"}
# }
def lash_flicks(mats, upper, lo, hi):
    objs = []
    for side in (1, -1):
        verts, faces = [], []
        for s0, length, width, lean in ((0.45, 0.012, 0.012, 0.15), (0.68, 0.018, 0.018, 0.6), (0.86, 0.026, 0.022, 1.05),
                                        (1.0, 0.028, 0.020, 1.5)):
            bx = lo + (hi - lo) * s0
            edge = float(np.interp(bx, upper[:, 0], upper[:, 1]))
            s1 = (bx - lo) / (hi + 0.040 - lo)
            top = edge + float(np.interp(s1, [-0.06, 0.12, 0.45, 0.75, 0.88, 1.0], [0.002, 0.016, 0.027, 0.031, 0.023, 0.002]))
            dx, dt = math.sin(lean * 0.8), math.cos(lean * 0.8)
            a = len(verts)
            mx, mt_ = bx + dx * length * 0.55, top + dt * length * 0.55
            tx, tt = bx + dx * length * 1.25, top + dt * length * 0.72
            verts += [head_point(side * (bx - width / 2), top - 0.008, 0.0021), head_point(side * (bx + width / 2), top - 0.008, 0.0021),
                      head_point(side * (mx + width * 0.22), mt_ - 0.004, 0.0028), head_point(side * (mx - width * 0.18), mt_, 0.0028),
                      head_point(side * tx, tt, 0.0032)]
            faces += [(a, a + 1, a + 2, a + 3), (a + 3, a + 2, a + 4)]
        objs.append(new_obj(f"flick_{side}", verts, faces, mats["lash"]))
    return objs


# {
#   "責務": {"lower_lash": "下まつ毛の帯を作る"},
#   "処理": ["下縁の目尻側に沿う細い帯を作る"],
#   "引数": {"mats": "材質の辞書", "rim": "開口の輪郭点", "ecx": "目の中心 x", "et": "目の中心の高さ", "ew": "目の半幅"},
#   "戻り値": {"objs": "帯オブジェクトの列"}
# }
def lower_lash(mats, rim, ecx, et, ew):
    lower = rim[rim[:, 1] < et]
    lower = lower[np.argsort(lower[:, 0])]
    low = []
    for x in np.linspace(ecx - 0.2 * ew, ecx + 0.92 * ew, 16):
        edge = float(np.interp(x, lower[:, 0], lower[:, 1]))
        s = (x - ecx + 0.2 * ew) / (1.12 * ew)
        thick = 0.0065 * math.sin(math.pi * min(max(s, 0.03), 0.97)) ** 0.6
        low.append((x, edge - thick, edge + 0.001))
    return ribbon("lowlash", low, mats["lowlash"], 0.0012)


# {
#   "責務": {"brow_ribbons": "眉の帯を作る"},
#   "処理": ["要約値の上下から中心と太さを決める"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"objs": "帯オブジェクトの列"}
# }
def brow_ribbons(mats):
    brow_x = M["brow_cx"] + np.linspace(-1, 1, len(M["brow_top"])) * M["brow_halfw"]
    brow = []
    for x, b, t in zip(brow_x, M["brow_bot"], M["brow_top"]):
        mid, half = (b + t) / 2, max((t - b) / 2 * 1.1, 0.0015)
        brow.append((x, mid - half, mid + half))
    return ribbon("brow", brow, mats["brow"], 0.0015)


# {
#   "責務": {"add_lash_blink_keys": "まつ毛にまばたきの表情キーを付ける"},
#   "処理": ["まつ毛系の部品だけ選ぶ", "閉じ目の変位を書く"],
#   "引数": {"objs": "オブジェクトの列"},
#   "戻り値": []
# }
def add_lash_blink_keys(objs):
    for ob in objs:
        if ob.name.startswith(("lash", "flick", "lowlash")):
            ob.shape_key_add(name="Basis")
            for name, sides in (("Blink", (1, -1)), ("Blink_L", (1,)), ("Blink_R", (-1,))):
                key = ob.shape_key_add(name=name, from_mix=False)
                key.value = 0.0
                for i, v in enumerate(ob.data.vertices):
                    upper = not ob.name.startswith("lowlash")
                    key.data[i].co = v.co + blink_offset(v.co, sides, lash=upper,
                                                         flip=ob.name.startswith("flick")) + Vector((0, -0.0015, 0))


# {
#   "責務": {"face_lines": "まつ毛と眉を形状で作る"},
#   "処理": ["上まつ毛を作る", "毛束を足す", "下まつ毛を作る", "眉を作る", "まばたきキーを付ける"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"objs": "作成したオブジェクトの列"}
# }
def face_lines(mats):
    ecx, et, ew = M["eye_cx"], M["eye_t"], M["eye_w"] / 2
    rim = eye_outline(96)
    upper = rim[(rim[:, 1] >= et - 0.004)]
    upper = upper[np.argsort(upper[:, 0])]
    lo, hi = upper[0, 0], upper[-1, 0]
    objs = upper_lash(mats, upper, lo, hi)
    # 毛束: 上まぶたに沿う先細りの曲がった束 (目尻ほど長い)
    objs += lash_flicks(mats, upper, lo, hi)
    objs += lower_lash(mats, rim, ecx, et, ew)
    objs += brow_ribbons(mats)
    add_lash_blink_keys(objs)
    return objs


# {
#   "責務": {"ear_rings": "耳の同心の輪の座標と影の濃さを作る"},
#   "処理": ["割合ごとに耳の形の輪を作る", "後ろの縁を外へ開く"],
#   "引数": {"side": "左右 (1 か -1)", "profile": "耳の (中心からの割合, 外への出, 影の濃さ) の列", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)", "xmax": "耳の外への最大の張り出し", "root": "耳の付け根の横位置", "tc": "耳の中心の高さ", "half_t": "耳の縦の半分", "fc": "耳の中心の前後位置", "half_f": "耳の前後の半分", "N": "周方向の分割数"},
#   "戻り値": {"rings": "輪の列", "shade": "頂点ごとの影の濃さ"}
# }
def ear_rings(side, profile, hh, f0, xmax, root, tc, half_t, fc, half_f, N):
    rings, shade = [], []
    for q, depth, dark in profile:
        ring = []
        for i in range(N):
            a = 2 * math.pi * i / N  # 0=前, 90°=上
            c, sn = math.cos(a), math.sin(a)
            wide = half_f * (1 + 0.15 * sn) * (1 - 0.25 * max(0.0, -sn) ** 2)
            back = max(0.0, -c)
            front = max(0.0, c)
            d = depth
            if q >= 0.9:  # 前の付け根側は耳輪を寝かせ、耳珠は少し立てる
                d = depth * (1 - 0.75 * front ** 2)
            if 0.5 <= q <= 0.8:
                d += 0.016 * front ** 6 * max(0.0, 1 - abs(sn + 0.15) * 1.8)
            # 後ろの縁が一番外へ開く
            flare = (xmax - root - 0.012) * q * (0.30 + 0.70 * min(1.0, back + 0.35 * max(0.0, sn))) * (0.68 + 0.32 * sn)
            f = fc + q * wide * c - 0.030 * q * sn
            t = tc + q * half_t * sn * (1.0 if sn > 0 else (PRESET["ear_low"] if PRESET else 0.92))
            ring.append(W(side * (root + d + flare) * hh, f0 + f * hh, chin_u() + t * hh))
            shade.append(dark)
        rings.append(ring)
    return rings, shade


# {
#   "責務": {"fit_ear_rings": "耳の張り出しを目標の曲線に合わせる"},
#   "処理": ["高さごとの今の張り出しを測る", "目標との比を掛ける"],
#   "引数": {"rings": "輪の列", "hh": "頭の高さ (m)", "root": "耳の付け根の横位置"},
#   "戻り値": {"rings": "補正した輪の列"}
# }
def fit_ear_rings(rings, hh, root):
    flat = np.array([v for r in rings for v in r])
    et, ex = (flat[:, 2] - chin_u()) / hh, np.abs(flat[:, 0]) / hh
    grid = np.linspace(et.min(), et.max(), 14)
    step = grid[1] - grid[0]
    have = np.array([ex[np.abs(et - g) < step].max(initial=root) for g in grid])
    want = np.interp(grid, [a for a, _ in PRESET["ear"]], [b for _, b in PRESET["ear"]])
    gain = np.clip((want - root) / np.maximum(have - root, 0.01), 0.6, 1.8)

    # {
    #   "責務": {"fit": "耳の点の張り出しを1点補正する"},
    #   "処理": ["根元より外側だけ伸縮する"],
    #   "引数": {"v": "座標 (x, y, z)"},
    #   "戻り値": {"v": "補正した座標"}
    # }
    def fit(v):
        x, t = abs(v[0]) / hh, (v[2] - chin_u()) / hh
        if x <= root:
            return v
        return (math.copysign((root + (x - root) * float(np.interp(t, grid, gain))) * hh, v[0]), v[1], v[2])

    rings = [[fit(v) for v in r] for r in rings]
    return rings


# {
#   "責務": {"ear_object": "輪から耳のオブジェクトを作って色を塗る"},
#   "処理": ["筒にして法線を整える", "くぼみの影を頂点色にする"],
#   "引数": {"rings": "輪の列", "shade": "影側に掛ける色", "profile": "耳の (中心からの割合, 外への出, 影の濃さ) の列", "side": "左右 (1 か -1)", "mats": "材質の辞書"},
#   "戻り値": {"ob": "耳のオブジェクト"}
# }
def ear_object(rings, shade, profile, side, mats):
    verts, faces = loft(rings, cap_start=True, cap_end=True)
    shade += [profile[0][2], 0.0]
    ob = new_obj(f"ear_{side}", verts, faces, mats["bodyskin"])
    recalc(ob)
    layer = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
    for i, k in enumerate(shade):
        if PRESET:
            k = min(k * 1.35, 1.0)
        layer.data[i].color = (1 - 0.14 * k, 1 - 0.38 * k, 1 - 0.40 * k, 1.0)
    return ob


# {
#   "責務": {"ears": "左右の耳を作る"},
#   "処理": ["耳の範囲を読む", "輪を作る", "必要なら目標に合わせる", "オブジェクトにする"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"out": "耳オブジェクトの列"}
# }
def ears(mats):
    """耳: 中央から外周への同心の輪。くぼみ(耳甲介)、対耳輪の高まり、外へ巻く耳輪を持つ"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    out = []
    xmax, fmin, fmax, tmin, tmax = M["ear_box"]
    tc, half_t = (tmin + tmax) / 2, (tmax - tmin) / 2
    fc, half_f = (fmin + fmax) / 2, (fmax - fmin) / 2
    # 耳の付け根の横位置
    root = float(head_section(tc)[0]) - 0.035
    N = 40
    # (中心からの割合, 外への出, 内側の影の濃さ)
    profile = [(0.18, 0.000, 1.0), (0.36, -0.004, 0.9), (0.52, 0.016, 0.3), (0.66, 0.002, 0.75), (0.80, 0.006, 0.8),
               (0.90, 0.028, 0.0), (1.00, 0.018, 0.0), (0.97, -0.006, 0.0), (0.60, -0.035, 0.0)]
    for side in (1, -1):
        rings, shade = ear_rings(side, profile, hh, f0, xmax, root, tc, half_t, fc, half_f, N)
        if PRESET:
            rings = fit_ear_rings(rings, hh, root)
        ob = ear_object(rings, shade, profile, side, mats)
        out.append(ob)
    return out


# {
#   "責務": {"torso_piece": "胴と首の筒を作る"},
#   "処理": ["高さごとの断面に部位倍率を掛けて左右対称の輪を作る", "股の下を丸く閉じる"],
#   "引数": {"H": "身長 (m)", "g": "全体の太さの倍率"},
#   "戻り値": {"piece": "(頂点, 面)"}
# }
def torso_piece(H, g):
    # 胴の断面の要約値
    ta = META["TORSO_A"]
    us = np.array(M["torso_u"])
    rad = np.array(M["torso_rad"])
    fc = np.array(M["torso_fc"])
    top = (chin_u() + 0.16 * P.hh()) / H
    base_u = np.linspace(us[0], us[-1], 60)
    # 首は頭の大きさに合わせて縦に伸縮する
    shift = lambda u: np.interp(u, [0, 0.80, us[-1], 2], [0, 0.80, top, 2 + top - us[-1]])
    rings = []
    # 高さごとに左右対称の輪を作る
    for u in base_u:
        r = [float(smooth_interp(u, us, rad[:, i])) for i in range(len(ta))]
        c = float(smooth_interp(u, us, fc))
        low = float(np.interp(u, [us[0], us[0] + 0.012, us[0] + 0.035], [0.90, 0.97, 1.0]))
        ks, kf, kb = torso_scale(u)
        half = []
        for i, a in enumerate(ta):
            sn, cs = math.sin(math.radians(a)), math.cos(math.radians(a))
            kd = kf if cs >= 0 else kb
            half.append((r[i] * sn * g * low * ks, r[i] * cs * g * low * (ks + (kd - ks) * abs(cs))))
        ring = half + [(-x, f) for x, f in half[-2:0:-1]]
        rings.append([W(x * H, (c + f) * H, float(shift(u)) * H) for x, f in ring])
    # 股の下を丸く閉じる
    low = rings[0]
    cy = sum(v[1] for v in low) / len(low)
    for dz, k in ((0.008, 0.78), (0.015, 0.45)):
        rings.insert(0, [(x * k, cy + (y - cy) * k, z - dz * H) for x, y, z in low])
    return loft(rings)


# {
#   "責務": {"neck_slope_pieces": "首から肩への斜面の管を作る"},
#   "処理": ["左右それぞれ3点を通る管を作る"],
#   "引数": {"H": "身長 (m)", "g": "全体の太さの倍率"},
#   "戻り値": {"pieces": "(頂点, 面) の列"}
# }
def neck_slope_pieces(H, g):
    pieces = []
    for side in (1, -1):  # 首から肩への斜面
        pieces.append(tube([W(side * x * H, f * H, u * H) for x, f, u in
                            ((0.012, 0.0, 0.822), (0.042 * P.shoulder, -0.001, 0.808),
                             (0.068 * P.shoulder, 0.0, 0.801))],
                           [0.015 * H * g, 0.0175 * H * g, 0.019 * H * g]))
    return pieces


# {
#   "責務": {"leg_piece": "片脚の筒を作る"},
#   "処理": ["部位倍率を断面に反映する", "付け根を胴に埋め込む", "断面を補間して足首まで積む"],
#   "引数": {"side": "左右 (1 か -1)", "dirs": "断面の点を取る向きの列", "H": "身長 (m)", "g": "全体の太さの倍率"},
#   "戻り値": {"piece": "(頂点, 面)", "ankle_x": "足首の中心の x"}
# }
def leg_piece(side, dirs, H, g):
    # 脚の断面の要約値
    cen, lr = np.array(M["leg_cen"]), np.array(M["leg_rad"])
    sv = np.array(META["LEG_S"])
    ks = np.interp(sv, [0.0, 0.3, 0.72, 0.94, 1.0, 1.15, 1.75, 1.96],
                   [P.thigh_top, P.thigh_top, P.thigh_knee, P.thigh_knee,
                    (P.thigh_knee + P.shin) / 2, P.shin, P.shin, (P.shin + 1) / 2])
    # 太くした分だけ中心を外へ逃がし、骨盤の幅にも追従させる
    cen[:, 0] *= np.interp(sv, [0, 1, 1.96], [g * P.pelvis, 1 + (g * P.pelvis - 1) * 0.5, 1.0])
    # 腰・尻を変えたら脚の付け根も合わせて、胴との段をなくす
    ks = ks * (1 + ((P.hip - 1) * 0.5 + (P.pelvis - 1) * 0.6) * np.interp(sv, [0.0, 0.15, 0.6], [1.0, 0.8, 0.0]))
    cen[:, 0] += np.maximum(0, ks - 1) * lr.mean(axis=1) * 0.3
    lr = lr * ks[:, None]
    rings = []
    # 付け根より上は胴に埋め込む
    for dz, dx, sc in ((0.065, -0.006, 0.62), (0.038, -0.001, 0.88)):
        c = cen[0]
        rings.append([W(side * (c[0] + dx + lr[0][k] * d[0] * sc * g) * H, (c[1] + lr[0][k] * d[1] * sc * 0.9 * g) * H,
                        (c[2] + dz) * H) for k, d in enumerate(dirs)])
    for i in range(len(cen) - 1):
        for q in np.linspace(0, 1, 4, endpoint=False):
            c = cen[i] * (1 - q) + cen[i + 1] * q
            r = lr[i] * (1 - q) + lr[i + 1] * q
            rings.append([W(side * (c[0] + r[k] * d[0] * g) * H, (c[1] + r[k] * d[1] * g) * H, c[2] * H)
                          for k, d in enumerate(dirs)])
    ankle = M["bone_leftFoot"]
    rings.append([W(side * (cen[-1][0] + lr[-1][k] * d[0] * g * 0.95) * H, (cen[-1][1] + lr[-1][k] * d[1] * g) * H,
                    ankle[2] * 0.62 * H) for k, d in enumerate(dirs)])
    return loft(rings), cen[-1][0]


# {
#   "責務": {"foot_piece": "片足の形を作る"},
#   "処理": ["かかとからつま先への断面を並べて閉じる"],
#   "引数": {"side": "左右 (1 か -1)", "ankle_x": "足首の中心の x (身長比)", "H": "身長 (m)"},
#   "戻り値": {"piece": "(頂点, 面)"}
# }
def foot_piece(side, ankle_x, H):
    fl, fw, back, cx = M["foot_len"] * P.foot, M["foot_width"] * P.foot, M["foot_back"], ankle_x - 0.001
    rings = []
    for s, wk, hgt in ((0.0, 0.30, 0.030), (0.06, 0.55, 0.052), (0.2, 0.66, 0.072), (0.38, 0.68, 0.062),
                       (0.55, 0.82, 0.044), (0.7, 1.0, 0.030), (0.85, 0.90, 0.022), (0.95, 0.65, 0.017), (1.0, 0.30, 0.011)):
        f = back + fl * s
        toe = cx + 0.004 * s
        ring = []
        for i in range(14):
            a = 2 * math.pi * i / 14
            z = hgt / 2 + hgt / 2 * math.copysign(abs(math.sin(a)) ** 0.8, math.sin(a))
            ring.append(W(side * (toe + math.cos(a) * fw * wk / 2) * H, f * H, z * H))
        rings.append(ring)
    return loft(rings)


# {
#   "責務": {"arm_piece": "片腕の筒を作る"},
#   "処理": ["肩幅のずれを反映する", "断面を補間して手首まで積む"],
#   "引数": {"side": "左右 (1 か -1)", "dirs": "断面の点を取る向きの列", "H": "身長 (m)", "g": "全体の太さの倍率"},
#   "戻り値": {"piece": "(頂点, 面)"}
# }
def arm_piece(side, dirs, H, g):
    cen, ar = np.array(M["arm_cen"]), np.array(M["arm_rad"])
    ar[0] = ar[1] * 1.05  # 肩の断面は胴を含むので上腕の太さを使う
    rings = []
    cen[:, 0] += shoulder_dx()
    first = cen[0].copy()
    first[0] -= 0.018
    rings.append([W(side * first[0] * H, (first[1] + ar[0][k] * d[0] * 0.68 * g) * H,
                    (first[2] - 0.008 + ar[0][k] * d[1] * 0.6 * g) * H) for k, d in enumerate(dirs)])
    for i in range(len(cen) - 1):
        for q in np.linspace(0, 1, 4, endpoint=False):
            c = cen[i] * (1 - q) + cen[i + 1] * q
            r = ar[i] * (1 - q) + ar[i + 1] * q
            rings.append([W(side * c[0] * H, (c[1] + r[k] * d[0] * g) * H, (c[2] + r[k] * d[1] * g) * H)
                          for k, d in enumerate(dirs)])
    return loft(rings)


# {
#   "責務": {"merge_body_pieces": "体の部品を1つのオブジェクトにまとめる"},
#   "処理": ["面の番号をずらして連結する", "法線を整える"],
#   "引数": {"pieces": "部品の (頂点, 面) の列", "mats": "材質の辞書"},
#   "戻り値": {"ob": "体のオブジェクト"}
# }
def merge_body_pieces(pieces, mats):
    verts, faces = [], []
    for v, f in pieces:
        n = len(verts)
        verts += v
        faces += [tuple(i + n for i in face) for face in f]
    ob = new_obj("body", verts, faces, mats["bodyskin"])
    recalc(ob)
    return ob


# {
#   "責務": {"remesh_body": "体を一体化して表面を整える"},
#   "処理": ["ボクセル再メッシュする", "継ぎ目をならす", "平滑化して面数を減らす"],
#   "引数": {"ob": "対象のオブジェクト", "H": "身長 (m)"},
#   "戻り値": []
# }
def remesh_body(ob, H):
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    ob.data.remesh_voxel_size = 0.0022 * H / 1.6
    bpy.ops.object.voxel_remesh()
    blend_seams(ob)
    sm = ob.modifiers.new("smooth", "LAPLACIANSMOOTH")
    sm.iterations, sm.lambda_factor, sm.use_volume_preserve = 2, 0.35, True
    bpy.ops.object.modifier_apply(modifier=sm.name)
    dec = ob.modifiers.new("dec", "DECIMATE")
    dec.ratio = min(1.0, 36000 / max(1, len(ob.data.polygons)))
    bpy.ops.object.modifier_apply(modifier=dec.name)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.select_set(False)


# {
#   "責務": {"build_body": "首から下の素体メッシュを作る"},
#   "処理": ["胴を作る", "首の斜面を足す", "脚と足と腕と手を足す", "まとめて一体化し肌を塗る"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"ob": "体のオブジェクト"}
# }
def build_body(mats):
    H, g = P.H(), P.girth
    pieces = [torso_piece(H, g)]
    pieces += neck_slope_pieces(H, g)

    # 脚・腕の断面を取る向き
    la = META["LIMB_A"]
    dirs = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in la]
    for side in (1, -1):
        leg, ankle_x = leg_piece(side, dirs, H, g)
        pieces.append(leg)

        # 足: かかと→つま先の断面
        pieces.append(foot_piece(side, ankle_x, H))

        # 腕
        pieces.append(arm_piece(side, dirs, H, g))
        pieces += hand(side)

    ob = merge_body_pieces(pieces, mats)
    remesh_body(ob, H)
    paint(ob)
    return ob


# {
#   "責務": {"blend_seams": "肩と腰まわりの部品の継ぎ目をならす"},
#   "処理": ["肩と股・尻の頂点を選ぶ", "繰り返し平滑化する"],
#   "引数": {"ob": "体のオブジェクト"},
#   "戻り値": []
# }
def blend_seams(ob):
    """部品の継ぎ目 (肩・首の付け根・股・尻) をならす"""
    H = P.H()
    crotch = M["crotch_u"] * H
    bm = bmesh.new()
    bm.from_mesh(ob.data)

    # {
    #   "責務": {"band": "高さが身長比の範囲内か調べる"},
    #   "処理": ["下限と上限に身長を掛けて比べる"],
    #   "引数": {"u": "高さ (m)", "lo": "下限 (身長比)", "hi": "上限 (身長比)"},
    #   "戻り値": {"inside": "範囲内なら真"}
    # }
    def band(u, lo, hi):
        return lo * H < u < hi * H

    shoulder, hips = [], []
    for v in bm.verts:
        x, u = abs(v.co.x), v.co.z
        if x < (0.115 + shoulder_dx()) * H and band(u, 0.755, 0.852):
            shoulder.append(v)
        elif -0.062 * H < u - crotch < 0.095 * H and x < 0.25 * H:
            hips.append(v)
    for verts, count in ((shoulder, 45), (hips, 70)):
        for _ in range(count):
            bmesh.ops.smooth_vert(bm, verts=verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": {"paint": "肌の頂点色であご下の影を塗る"},
#   "処理": ["プリセットなら首と胸の色を混ぜる", "通常はあご下を赤みの影にする"],
#   "引数": {"ob": "体のオブジェクト"},
#   "戻り値": []
# }
def paint(ob):
    """肌の塗り層: あご下の影 (色は線形)"""
    if PRESET:  # 首は目標の首の色、胸へ向けて明るくする
        layer = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
        hh = P.hh()
        base = np.array(PRESET["chest"])
        for i, v in enumerate(ob.data.vertices):
            k = min(max((v.co.z - chin_u()) / hh + 0.42, 0.0) / 0.4, 1.0) * max(0.0, 1.0 - (v.co.x / (0.4 * hh)) ** 2)
            side = min(abs(v.co.x) / (0.14 * hh), 1.0) ** 2
            neck = np.array(PRESET["neck"]) * (1 - side * (1 - np.array((0.965, 0.90, 0.89))))
            c = base * (1 - k) + neck * k
            layer.data[i].color = (*((c / base) ** 2.2), 1.0)
        return
    layer = ob.data.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
    hh = P.hh()
    for i, v in enumerate(ob.data.vertices):
        t = (v.co.z - chin_u()) / hh
        front = min(max((-v.co.y + 0.01) / 0.03, 0.0), 1.0)
        near = max(0.0, 1.0 - (v.co.x / (0.3 * hh)) ** 2)
        k = min(max((t + 0.20) / 0.17, 0.0), 1.0) * front * near
        layer.data[i].color = (1 - 0.10 * k, 1 - 0.26 * k, 1 - 0.27 * k, 1.0)


# {
#   "責務": {"tube": "折れ線に沿う両端の丸い管を作る"},
#   "処理": ["両端に細くなる点を足す", "各点に円の輪を置く", "輪をつなぐ"],
#   "引数": {"points": "通る点の列", "radii": "各点の半径", "n": "輪の分割数"},
#   "戻り値": {"mesh": "(頂点の列, 面の列)"}
# }
def tube(points, radii, n=12):
    """折れ線に沿う丸い管 (両端は丸める)"""
    pts = [Vector(p) for p in points]
    rings = []
    d0, d1 = (pts[1] - pts[0]).normalized(), (pts[-1] - pts[-2]).normalized()
    # 両端を丸めるための点を足した (位置, 半径, 向き) の列
    path = [(pts[0] - d0 * radii[0] * 0.6, radii[0] * 0.6, d0)]
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        path.append((p, radii[i], d))
    path += [(pts[-1] + d1 * radii[-1] * 0.6, radii[-1] * 0.75, d1), (pts[-1] + d1 * radii[-1], radii[-1] * 0.3, d1)]
    for p, r, d in path:
        a = d.orthogonal().normalized()
        up = Vector((0, 0, 1))
        a = (up - d * up.dot(d)).normalized()
        b = d.cross(a)
        rings.append([tuple(p + (a * math.cos(2 * math.pi * k / n) + b * math.sin(2 * math.pi * k / n)) * r)
                      for k in range(n)])
    return loft(rings)


# {
#   "責務": {"hand": "片手の指と掌の管を作る"},
#   "処理": ["4本の指と親指を骨の位置に沿って作る", "手首から指の付け根へ掌を作る"],
#   "引数": {"side": "左右 (1 か -1)"},
#   "戻り値": {"out": "(頂点, 面) の列"}
# }
def hand(side):
    H, g = P.H(), P.girth
    wr = M["bone_leftHand"]
    out = []

    # {
    #   "責務": {"pt": "手の骨の座標を Blender 座標にする"},
    #   "処理": ["左右反転と肩幅のずれと身長を反映する"],
    #   "引数": {"x": "左右 (身長比)", "f": "前 (身長比)", "u": "上 (身長比)"},
    #   "戻り値": {"co": "Blender 座標"}
    # }
    def pt(x, f, u):
        return W(side * (x + shoulder_dx()) * H, f * H, u * H)

    # 指 (roots は指の付け根)
    roots = []
    for name, r in (("Index", 0.0047), ("Middle", 0.0049), ("Ring", 0.0046), ("Little", 0.0040)):
        a, b = M[f"bone_left{name}Proximal"], M[f"bone_left{name}Distal"]
        mid = [(a[i] + b[i]) / 2 for i in range(3)]
        tip = [b[i] + (b[i] - a[i]) * 0.55 for i in range(3)]
        out.append(tube([pt(*a), pt(*mid), pt(*b), pt(*tip)], [r * H * g, r * 0.92 * H * g, r * 0.84 * H * g, r * 0.7 * H * g]))
        roots.append(a)
    a, b = M["bone_leftThumbProximal"], M["bone_leftThumbDistal"]
    tip = [b[i] + (b[i] - a[i]) * 0.5 for i in range(3)]
    out.append(tube([pt(*a), pt(*b), pt(*tip)], [0.0070 * H * g, 0.0052 * H * g, 0.0042 * H * g]))
    # 掌
    for root in roots:
        start = [wr[0] - 0.004, wr[1] + (root[1] - wr[1]) * 0.45, wr[2]]
        out.append(tube([pt(*start), pt(*root)], [0.0085 * H * g, 0.0055 * H * g]))
    return out


# ---------------------------------------------------------------- 髪
# 髪テクスチャに並べる房の種類数
HAIR_VARIANTS = 4


# {
#   "責務": {"hair_texture": "房4種を横に並べた髪テクスチャを描く"},
#   "処理": ["根元と毛先の濃淡を塗る", "細い筋を重ねる", "房の縁を濃くする", "ツヤの帯を足す"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "髪の画像"}
# }
def hair_texture(res=1024):
    """横に4種類の房を並べた絵。各房は縁が少し濃く、筋とやわらかいツヤを持つ (V=0 毛先, 1 根元)"""
    rng = np.random.default_rng(3)
    X, V = grid_xy(res, (0, 1), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = HAIR
    blend(img, np.clip((V - 0.72) / 0.28, 0, 1), HAIR * 0.74, 0.8)
    blend(img, np.clip((0.40 - V) / 0.40, 0, 1), np.clip(HAIR * 1.32, 0, 1), 0.7)
    for n, col, amp in ((90, HAIR * 0.62, 0.45), (110, np.clip(HAIR * 1.45, 0, 1), 0.28)):
        for _ in range(n):
            x, v0, v1, w = rng.random(), rng.random() * 0.6, 0.4 + rng.random() * 0.6, 0.001 + rng.random() * 0.004
            m = np.clip(1 - np.abs(X - x) / w, 0, 1) * np.clip((V - v0) * 5, 0, 1) * np.clip((v1 - V) * 5, 0, 1)
            blend(img, m, col, amp)
    local = (X * HAIR_VARIANTS) % 1.0
    edge = np.clip((np.abs(local - 0.5) - 0.27) / 0.23, 0, 1)
    blend(img, edge * np.clip((V - 0.05) * 3, 0, 1), HAIR * 0.66, 0.42)
    # ツヤ: 房ごとに高さが少し違うぼけた帯。縦の筋で途切れる
    cell = np.minimum((X * HAIR_VARIANTS).astype(int), HAIR_VARIANTS - 1)
    centre = np.array([0.725, 0.700, 0.740, 0.712])[cell] + 0.035 * (local - 0.5) ** 2
    noise = np.interp(X, np.linspace(0, 1, 160), rng.uniform(0.35, 1.0, 160))
    glow = np.exp(-((V - centre) / 0.055) ** 2) * np.clip(1 - (np.abs(local - 0.5) * 2) ** 3, 0, 1)
    blend(img, glow * noise, np.clip(HAIR * 1.35 + 0.16, 0, 1), 0.55)
    return image("tex_hair", img)


# 髪の頂点の高さと、ドームと垂れの境目の高さ
HAIR_TOP, HAIR_MID = 1.085, 0.60


# {
#   "責務": {"hair_shell": "髪の外形上の水平位置を求める"},
#   "処理": ["中ほどの断面を基準に前後左右の半径を決める", "上はドーム、下は毛先へ少し絞る"],
#   "引数": {"theta": "頭まわりの角度", "t": "高さ", "grow": "頭からの膨らみ倍率"},
#   "戻り値": {"x": "左右の位置", "f": "前後の位置"}
# }
def hair_shell(theta, t, grow=1.085):
    """髪の外形: 上は楕円のドーム、下は垂直に垂れる (頭の高さ比の x, f)"""
    s, c = math.sin(theta), math.cos(theta)
    w, fr, back = head_section(HAIR_MID)
    rx, r_f, r_b = w * grow, fr[0] * grow, max(back[-1], 0.44) * grow
    if t > HAIR_MID:
        k = math.sqrt(max(0.0, 1 - ((t - HAIR_MID) / (HAIR_TOP + (grow - 1.085) * 0.5 - HAIR_MID)) ** 2))
        k = k ** 0.9
    else:
        k = 1.0
        if t < 0.3:
            k = 1 - 0.12 * min((0.3 - t) / 0.4, 1.0) * max(c, 0)
    x = rx * math.copysign(abs(s) ** 0.95, s)
    f = (r_f if c > 0 else r_b) * math.copysign(abs(c) ** 0.95, c)
    return x * k, f * k


# {
#   "責務": {"strand_centre": "房の中心線の点を作る"},
#   "処理": ["根元から毛先へ外形をたどる", "横流れとうねりを足す", "毛先を巻く"],
#   "引数": {"theta": "房の向きの角度 (rad)", "t_end": "下端の高さ", "grow": "頭からの膨らみ倍率", "t_top": "髪の根元の高さ", "rows": "房の縦の段数", "curl": "毛先の内巻き量", "sway": "毛先の横流れ (rad)", "wave": "途中のうねり", "flick": "毛先の跳ね"},
#   "戻り値": {"centre": "(x, f, t) の点の列"}
# }
def strand_centre(theta, t_end, grow, t_top, rows, curl, sway, wave, flick):
    centre = []
    for i in range(rows):
        s = i / (rows - 1)
        a = s ** 1.35
        t = t_top + (t_end - t_top) * a
        th = theta + sway * s * s + wave * math.sin(math.pi * 2.2 * s) * s + flick * max(0.0, s - 0.6) ** 2 * 6
        x, f = hair_shell(th, t, grow)
        if t < 0.3:  # 毛先の内巻き / 外はね
            k = min((0.3 - t) / 0.5, 1.0) ** 1.5
            x, f = x * (1 + curl * k), f * (1 + curl * k)
        centre.append(Vector((x, f, t)))
    return centre


# {
#   "責務": {"strand": "つむじから毛先までの房を1本作る"},
#   "処理": ["中心線を作る", "幅5列の反った帯にする", "房の種類に応じた UV を付ける"],
#   "引数": {"theta": "向きの角度 (rad)", "t_end": "毛先の高さ", "width": "房の幅", "layer": "重なりの浮き量", "curl": "毛先の内巻き量", "mat": "材質", "name": "オブジェクト名", "sway": "毛先の横流れ (rad)", "taper": "先細りの強さ", "variant": "テクスチャの房の番号", "wave": "途中のうねり", "flick": "毛先の跳ね", "thick": "反りの深さ"},
#   "戻り値": {"ob": "房のオブジェクト"}
# }
def strand(theta, t_end, width, layer, curl, mat, name, sway=0.0, taper=1.0, variant=0, wave=0.0, flick=0.0,
           thick=0.22):
    """つむじから毛先まで、5列の反った帯を1本作る。wave は途中のうねり、flick は毛先の横への流れ (rad)"""
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    rows, cols = 22, 5
    grow = 1.085 + layer
    t_top = HAIR_TOP + (grow - 1.085) * 0.5 - 0.004
    centre = strand_centre(theta, t_end, grow, t_top, rows, curl, sway, wave, flick)
    verts, uvs, faces = [], [], []
    v_lo = min(t_end, 0.2)
    for i, p in enumerate(centre):
        s = i / (rows - 1)
        d = (centre[min(i + 1, rows - 1)] - centre[max(i - 1, 0)]).normalized()
        out = Vector((p.x, p.y, max(0.0, p.z - HAIR_MID) * 0.7)).normalized()
        across = d.cross(out).normalized()
        wd = width * min(1.0, 0.25 + s * 2.5) * max(0.0, 1 - max(0.0, s - 0.45 * taper) / (1 - 0.45 * taper)) ** 0.7
        for k in range(cols):
            u = k / (cols - 1) * 2 - 1
            q = p + across * (u * wd / 2) + out * ((1 - u * u) * wd * thick - abs(u) * 0.004)
            verts.append(W(q.x * hh, f0 + q.y * hh, chin_u() + q.z * hh))
            v = 1 - (t_top - p.z) / (t_top - v_lo)
            uvs.append(((variant % HAIR_VARIANTS + 0.02 + 0.96 * k / (cols - 1)) / HAIR_VARIANTS, min(max(v, 0.0), 1.0)))
    for i in range(rows - 1):
        for k in range(cols - 1):
            a = i * cols + k
            faces.append((a, a + 1, a + cols + 1, a + cols))
    return new_obj(name, verts, faces, mat, uvs)


# {
#   "責務": {"build_hair_shell": "頭皮を覆う裏髪の殻を作る"},
#   "処理": ["前を開けた輪を高さごとに並べる", "頭頂を塞ぐ"],
#   "引数": {"mats": "材質の辞書", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"ob": "殻のオブジェクト"}
# }
def build_hair_shell(mats, hh, f0):
    ts = np.linspace(0.16, HAIR_TOP - 0.012, 30)
    n = 48
    rings, uvs, faces = [], [], []
    for j, tt in enumerate(ts):
        for i in range(n + 1):
            lim = float(np.interp(tt, [0.1, 0.7, 0.82, 0.9, 1.1], [86, 66, 35, 0, 0]))
            th = math.radians(lim + (360 - 2 * lim) * i / n)
            x, f = hair_shell(th, tt, 1.04)
            rings.append(W(x * hh, f0 + f * hh, chin_u() + tt * hh))
            uvs.append(((i / n * 9) % 1.0 / HAIR_VARIANTS, j / (len(ts) - 1)))
    for j in range(len(ts) - 1):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    top = len(rings)
    rings.append(W(0, f0, chin_u() + (HAIR_TOP - 0.008) * hh))
    uvs.append((0.12, 0.97))
    a = (len(ts) - 1) * (n + 1)
    faces += [(a + i, a + i + 1, top) for i in range(n)]
    return new_obj("hair_shell", rings, faces, mats["hairback"], uvs)


# {
#   "責務": {"build_back_hair": "後ろと横の房を作る"},
#   "処理": ["2層の太い房を散らして並べる", "一部に細い毛先の束を足す"],
#   "引数": {"add": "房や骨を追加する関数", "rng": "乱数生成器"},
#   "戻り値": []
# }
def build_back_hair(add, rng):
    for layer, count, base, t_end, spread in ((0.0, 15, 0.25, -0.80, 118), (0.03, 13, 0.19, -0.58, 112)):
        for i in range(count):
            th = 180 + (i / (count - 1) * 2 - 1) * spread + rng.uniform(-5, 5)
            width = base * rng.uniform(0.7, 1.3)
            end = t_end + rng.uniform(-0.17, 0.14)
            add(th, end, width, layer + rng.uniform(0, 0.022), rng.uniform(-0.16, 0.07), sway=rng.uniform(-0.09, 0.09),
                wave=rng.uniform(-0.035, 0.035), flick=rng.uniform(-0.12, 0.12), taper=rng.uniform(0.85, 1.25))
            if rng.random() < 0.6:  # 毛先の遊び: 細い束が少し離れて出る
                add(th + rng.uniform(-7, 7), end + rng.uniform(-0.10, 0.16), width * 0.28, layer + 0.028,
                    rng.uniform(-0.18, 0.14), sway=rng.uniform(-0.16, 0.16), wave=rng.uniform(-0.05, 0.05),
                    flick=rng.uniform(-0.22, 0.22), taper=1.2)


# {
#   "責務": {"build_side_hair": "顔まわりの段の房を左右に作る"},
#   "処理": ["長さの違う房を順に足す"],
#   "引数": {"add": "房や骨を追加する関数", "rng": "乱数生成器"},
#   "戻り値": []
# }
def build_side_hair(add, rng):
    for side in (1, -1):
        for th, t_end, width, layer, curl, sway in (
                (55, 0.22, 0.075, 0.078, -0.10, 0.07), (63, -0.08, 0.11, 0.062, -0.08, 0.05),
                (60, -0.42, 0.055, 0.070, -0.05, -0.02), (73, -0.38, 0.13, 0.046, -0.07, 0.02),
                (86, -0.66, 0.17, 0.034, -0.05, 0.0), (100, -0.78, 0.19, 0.022, -0.08, -0.02)):
            add(side * th, t_end + rng.uniform(-0.04, 0.04), width, layer, curl, "side", sway=side * sway,
                wave=side * rng.uniform(0.0, 0.03), taper=1.15)


# {
#   "責務": {"build_bangs": "前髪を作る"},
#   "処理": ["不揃いな太い房を並べる", "細い毛を重ねる"],
#   "引数": {"add": "房や骨を追加する関数"},
#   "戻り値": []
# }
def build_bangs(add):
    for th, t_end, width, sway, layer in (
            (-47, 0.27, 0.11, -0.10, 0.050), (-38, 0.40, 0.17, -0.07, 0.042), (-27, 0.47, 0.11, -0.01, 0.060),
            (-18, 0.41, 0.19, 0.05, 0.046), (-8, 0.45, 0.10, -0.03, 0.064), (1, 0.38, 0.14, -0.06, 0.052),
            (10, 0.47, 0.09, 0.01, 0.066), (19, 0.42, 0.18, -0.03, 0.044), (30, 0.45, 0.12, 0.06, 0.060),
            (39, 0.37, 0.16, 0.05, 0.048), (49, 0.25, 0.09, 0.09, 0.058)):
        add(th, t_end, width, layer, 0.0, "bang", sway=sway, taper=1.35, thick=0.14)
    for th, t_end, sway in ((-33, 0.36, 0.08), (-12, 0.38, 0.10), (5, 0.44, 0.07), (25, 0.36, -0.08), (43, 0.31, -0.03)):
        add(th, t_end, 0.035, 0.074, 0.0, "bang", sway=sway, taper=1.3)


# {
#   "責務": {"build_top_hair": "つむじから放射状の上の房を作る"},
#   "処理": ["正面を除いて一周に房を足す"],
#   "引数": {"add": "房や骨を追加する関数", "rng": "乱数生成器"},
#   "戻り値": []
# }
def build_top_hair(add, rng):
    for i in range(20):
        th = 360 * i / 20 + 6 + rng.uniform(-5, 5)
        if abs(math.atan2(math.sin(math.radians(th)), math.cos(math.radians(th)))) < 1.0:
            continue
        add(th, 0.42 + rng.uniform(-0.16, 0.10), rng.uniform(0.12, 0.24), 0.046 + rng.uniform(0, 0.014), 0.0, "top",
            sway=rng.uniform(-0.14, 0.14), taper=1.1, thick=0.12)


# {
#   "責務": {"build_hair": "髪一式 (裏の殻と房) を作る"},
#   "処理": ["裏の殻を作る", "後ろと横の房を作る", "顔まわりの段を作る", "前髪を作る", "上の房を作る"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"objs": "髪オブジェクトの列"}
# }
def build_hair(mats):
    rng = np.random.default_rng(11)
    mat = mats["hair"]
    hh = P.hh()
    f0 = M["head_axis_f"] * P.H()
    objs = []
    # 裏髪の殻: 頭皮を覆う
    objs.append(build_hair_shell(mats, hh, f0))

    # {
    #   "責務": {"add": "房を1本作って一覧に加える"},
    #   "処理": ["房の種類を乱数で選ぶ", "strand を呼ぶ"],
    #   "引数": {"theta_deg": "向きの角度 (度)", "t_end": "毛先の高さ", "width": "房の幅", "layer": "浮き量", "curl": "内巻き量", "label": "名前に入れる区分", "kw": "strand へ渡すその他の指定"},
    #   "戻り値": []
    # }
    def add(theta_deg, t_end, width, layer, curl=-0.06, label="back", **kw):
        kw.setdefault("variant", int(rng.integers(HAIR_VARIANTS)))
        objs.append(strand(math.radians(theta_deg), t_end, width, layer, curl, mat, f"hair_{label}{len(objs)}", **kw))

    # 後ろと横: 太い房の間に細い房を挟み、長さ・重なり・毛先の向きを散らす
    build_back_hair(add, rng)
    # 顔まわりの段: 頬の高さ、あご下、胸元の3段
    build_side_hair(add, rng)
    # 前髪: 太さと長さを不揃いにし、細い毛を重ねる
    build_bangs(add)
    # つむじから放射状の上の房
    build_top_hair(add, rng)
    return objs


# ---------------------------------------------------------------- 目標ごとのプリセット (素顔の再現)
# 形の数値は face_presets.json (make_preset.py が作る断面と曲線の要約値)。
# 描き込みと髪は、同じカメラの正面 600px の描画から読んだ座標で持つ。
#   eye: 画面左の目の拡大枠の座標 (px600 = (160 + u/6, 250 + v/6))
#   face: 600px の (列, 行)。hair: 600px の 2 倍の (列, 行)
# 目標の素顔の描き込み指定
# {
#   "責務": {"_c": "0〜255 の色を 0〜1 にする"},
#   "処理": ["各成分を 255 で割る"],
#   "引数": {"r": "赤", "g": "緑", "b": "青"},
#   "戻り値": {"rgb": "0〜1 の色"}
# }
def _c(r, g, b):
    return (r / 255, g / 255, b / 255)


PRESETS = {
    "face1": {
        "skin": [(0.0, _c(255, 243, 229)), (0.2, _c(255, 243, 231)), (0.45, _c(255, 240, 226)), (1.0, _c(255, 232, 214))],
        "edge": _c(253, 224, 208), "neck": _c(250, 205, 186), "chest": _c(253, 219, 205),
        "blush": [(201, 361, 45, 34, _c(255, 196, 198), 1.0)],
        "nose": ([(299, 367), (303, 372), (301, 374)], 1.3, _c(236, 190, 172)),
        "mouth": [(266, 408), (270, 410.4), (278, 410.8), (300, 410.5), (322, 410.8), (329, 410), (333, 408)],
        "mouth_col": _c(205, 120, 100), "lipdot": (299, 419, 5.0, 3.2), "lipshade": _c(252, 214, 200),
        "white": [(-1.0, _c(245, 243, 245)), (0.1, _c(236, 231, 238)), (0.55, _c(214, 202, 216)), (1.0, _c(190, 172, 192))],
        "dish": 0.016, "ear_low": 1.04, "ear": [(0.17, 0.27), (0.20, 0.33), (0.25, 0.39), (0.30, 0.442), (0.42, 0.443), (0.46, 0.41), (0.49, 0.36)],
        "iris_px": (420, 389, 141, 196),
        "iris_grad": [(240, _c(36, 46, 100)), (320, _c(40, 64, 112)), (400, _c(58, 98, 140)), (460, _c(82, 150, 180)),
                      (545, _c(110, 195, 212))],
        "iris_rim": (_c(45, 55, 105), 0.10),
        # (中心u, 中心v, 半径u, 半径v, 回転°, 色, 濃さ, ぼけ)
        "iris_shapes": [(425, 478, 108, 112, 0, _c(88, 165, 195), 0.75, 0.03), (420, 522, 56, 46, 0, _c(142, 216, 225), 0.95, 0.04),
                        (428, 394, 56, 88, 0, _c(36, 60, 104), 0.92, 0.04), (432, 463, 32, 16, 0, _c(92, 138, 145), 0.9, 0.1)],
        "hilite": [(322, 328, 42, 58, 14, _c(150, 245, 205), 1.0, 0.08), (322, 328, 34, 50, 14, (1, 1, 1), 1.0, 0.08),
                   (485, 472, 17, 38, -32, _c(160, 244, 252), 1.0, 0.1)],
        "eye_polys": [  # (点列, 色, 不透明度, ぼけpx)
            ([(150, 335), (162, 292), (195, 252), (255, 204), (325, 175), (400, 163), (462, 174), (522, 206), (558, 245),
              (578, 325), (552, 300), (515, 268), (445, 240), (370, 240), (305, 265), (250, 298), (212, 345), (196, 392),
              (206, 425)], _c(66, 42, 30), 1.0, 1.2),
            ([(175, 305), (215, 262), (290, 225), (375, 208), (450, 215), (505, 240), (540, 275), (480, 245), (400, 232),
              (320, 250), (255, 285), (215, 330), (196, 385), (170, 380)], _c(42, 18, 16), 0.9, 4),
            ([(122, 380), (168, 345), (160, 338), (196, 318), (222, 345), (195, 398)], _c(72, 20, 22), 1.0, 1),
            ([(205, 262), (255, 250), (300, 268), (262, 272)], _c(92, 22, 32), 1.0, 1),
            ([(232, 222), (285, 238), (330, 258), (280, 255)], _c(92, 22, 32), 1.0, 1),
            ([(325, 200), (345, 205), (372, 245), (355, 240)], _c(98, 26, 34), 0.9, 1),
            ([(510, 215), (548, 232), (570, 250), (540, 245)], _c(66, 42, 30), 1.0, 1),
        ],
        "eye_lines": [  # (折れ線, 太さpx, 色, 不透明度)
            ([(192, 418), (240, 488), (300, 535), (345, 548)], 7, _c(196, 128, 112), 0.6),
            ([(345, 549), (430, 532), (515, 500)], 5, _c(226, 160, 148), 0.5),
        ],
        "fold": [([(375, 124), (452, 121), (520, 140), (588, 172), (622, 203)], 11, _c(226, 170, 156), 0.55)],
        "brow": ([(170, -55), (215, -82), (290, -100), (370, -102), (430, -88), (500, -55), (525, -35), (470, -55),
                  (380, -74), (290, -76), (215, -66)], _c(194, 186, 148), 0.8),
        "lash_col": _c(66, 42, 30),
        "tufts": [(235, 260, -55, -18, 12), (200, 300, -58, -2, 13), (190, 345, -62, 24, 12), (290, 222, -34, -12, 9),
                  (505, 225, 40, -8, 9), (540, 260, 36, 12, 8)],
        "soft": [(425, 140, 200, 55, _c(246, 196, 182), 0.35), (330, 575, 150, 30, _c(255, 205, 195), 0.3)],
        "hair": {
            "grad": [(1.2, _c(240, 239, 206)), (0.5, _c(238, 236, 200)), (0.4, _c(236, 223, 199)), (0.15, _c(241, 199, 189)),
                     (-0.2, _c(238, 186, 190)), (-0.7, _c(236, 184, 190))],
            "bang_tint": _c(216, 221, 188), "streak": (_c(214, 206, 170), _c(252, 252, 226)),
            "top": 31, "halfw": [(80, 466), (96, 446), (120, 396), (150, 338), (200, 288), (280, 244), (400, 218), (520, 214),
                      (640, 224), (760, 238), (880, 248), (1000, 246), (1100, 262)],
            "back_end": 1120,
            # 前髪: 房の下端 (左端, 右端) と上の付け根の列
            "bangs": [((333, 592), (378, 560), 340), ((376, 566), (422, 546), 385), ((418, 549), (474, 534), 430),
                      ((470, 537), (530, 525), 480), ((524, 527), (634, 515), 560), ((628, 516), (700, 521), 660),
                      ((716, 524), (802, 546), 760), ((796, 546), (852, 578), 830)],
            # 房: 左の縁と右の縁 (上から下)
            "locks": [
                ([(225, 380), (217, 520), (225, 700), (250, 900), (295, 1100), (335, 1165)],
                 [(352, 380), (336, 560), (338, 700), (345, 860), (338, 1000), (345, 1110)], 0.035),
                ([(820, 380), (856, 560), (862, 700), (850, 860), (852, 1000), (850, 1110)],
                 [(965, 380), (968, 520), (960, 700), (945, 900), (910, 1100), (870, 1160)], 0.02),
                ([(262, 500), (262, 700), (285, 900), (305, 1060)], [(300, 500), (300, 700), (330, 900), (322, 1060)], 0.055),
            ],
            # 毛先の外はね (点列, 太さ)
            "strays": [([(262, 940), (228, 1045), (135, 1092)], 18), ([(935, 940), (975, 1055), (1085, 1090)], 18)],
            "pony": [(42, 920, 945), (55, 875, 1020), (80, 858, 1074), (110, 880, 1116), (160, 928, 1150), (220, 965, 1180),
                     (300, 985, 1215), (400, 995, 1235), (480, 998, 1240), (600, 985, 1215), (720, 962, 1180), (850, 932, 1118),
                     (950, 920, 1076), (1045, 940, 1048)],
            "ribbon": [[(748, 88), (820, 130), (880, 250), (918, 300), (915, 600), (922, 990)],
                       [(792, 62), (880, 120), (920, 215), (940, 330), (958, 600), (975, 990)]],
            "ribbon_col": _c(102, 192, 160),
        },
    },
    "face4": {
        "skin": [(0.0, _c(247, 223, 206)), (0.2, _c(247, 227, 213)), (0.45, _c(247, 222, 206)), (1.0, _c(244, 208, 188))],
        "edge": _c(243, 204, 186), "neck": _c(236, 180, 157), "chest": _c(237, 192, 173),
        "blush": [(205, 365, 34, 26, _c(247, 208, 196), 0.6)],
        "nose": ([(298, 366), (300, 376), (301, 384)], 1.6, _c(214, 152, 132)),
        "shade": [(306, 372, 9, 16, _c(237, 196, 178), 0.55)],
        "mouth": [(277, 421), (281, 422.6), (290, 422.4), (300, 422.6), (310, 422.4), (319, 422), (323, 421)],
        "mouth_col": _c(196, 108, 88), "lipdot": (299, 431, 4.2, 3.6), "lipshade": _c(240, 196, 178),
        "white": [(-1.0, _c(254, 253, 253)), (0.2, _c(248, 244, 243)), (0.6, _c(232, 224, 224)), (1.0, _c(198, 180, 184))],
        "dish": 0.016, "ear_low": 0.92, "ear": [(0.17, 0.27), (0.20, 0.30), (0.25, 0.40), (0.30, 0.452), (0.42, 0.453), (0.46, 0.42), (0.49, 0.37)],
        "iris_px": (412, 394, 127, 165),
        "iris_grad": [(250, _c(40, 36, 62)), (330, _c(58, 58, 84)), (420, _c(56, 54, 78)), (480, _c(70, 40, 44)),
                      (560, _c(120, 36, 20))],
        "iris_rim": (_c(30, 14, 16), 0.09),
        "iris_shapes": [(410, 462, 98, 52, 0, _c(92, 136, 158), 0.8, 0.5), (410, 515, 82, 72, 0, _c(228, 62, 32), 0.9, 0.25),
                        (410, 505, 52, 76, 0, _c(255, 188, 70), 1.0, 0.3), (412, 530, 46, 30, 0, _c(255, 130, 36), 0.8, 0.4),
                        (406, 488, 34, 38, 0, _c(255, 226, 120), 0.9, 0.5), (415, 388, 31, 46, 0, _c(32, 22, 22), 1.0, 0.1),
                        (322, 318, 44, 12, -48, _c(52, 22, 210), 1.0, 0.25), (356, 286, 34, 9, -24, _c(52, 22, 210), 0.9, 0.3)],
        "hilite": [(314, 364, 46, 27, -35, _c(190, 200, 60), 1.0, 0.1), (322, 358, 43, 23, -35, (1, 1, 1), 1.0, 0.08)],
        "eye_polys": [
            ([(82, 362), (128, 302), (188, 251), (262, 214), (340, 204), (424, 221), (500, 250), (562, 291), (604, 336),
              (582, 340), (598, 355), (545, 345), (500, 318), (440, 292), (370, 282), (300, 290), (245, 305), (200, 345),
              (186, 390), (180, 418), (140, 428), (100, 434), (140, 405), (98, 408), (138, 388), (68, 372), (135, 350)],
             _c(80, 18, 18), 1.0, 1.2),
            ([(140, 345), (200, 290), (280, 262), (370, 255), (450, 272), (520, 305), (440, 285), (350, 275), (270, 285),
              (205, 320), (180, 370), (130, 395)], _c(46, 6, 8), 0.95, 3),
            ([(120, 312), (175, 285), (150, 320)], _c(80, 18, 18), 1.0, 1),
        ],
        "eye_lines": [
            ([(186, 420), (230, 500), (290, 545), (345, 558)], 7, _c(188, 112, 98), 0.7),
            ([(345, 558), (440, 536), (510, 502), (540, 470)], 5, _c(214, 150, 134), 0.5),
        ],
        "fold": [([(430, 172), (500, 186), (560, 214), (602, 250)], 12, _c(206, 134, 118), 0.55)],
        "brow": ([(96, 52), (180, 22), (280, 10), (380, 20), (465, 42), (540, 70), (590, 104), (545, 82), (470, 64),
                  (380, 46), (280, 36), (180, 37)], _c(26, 36, 92), 1.0),
        "lash_col": _c(80, 18, 18),
        "tufts": [(200, 290, -60, -30, 15), (178, 335, -90, 12, 16), (182, 380, -80, 28, 13), (170, 415, -70, 14, 10),
                  (270, 232, -34, -14, 9), (520, 280, 48, -6, 10), (560, 310, 46, 14, 9)],
        "soft": [(400, 165, 230, 70, _c(233, 172, 156), 0.45), (330, 590, 170, 35, _c(240, 180, 164), 0.35)],
        "hair": {
            "grad": [(1.2, _c(16, 26, 44)), (0.62, _c(20, 31, 52)), (0.42, _c(5, 9, 20)), (0.3, _c(16, 25, 44)),
                     (-0.6, _c(20, 32, 52))],
            "bang_tint": None, "streak": (_c(8, 14, 28), _c(30, 46, 72)),
            "top": 27, "halfw": [(80, 438), (96, 412), (120, 382), (150, 350), (200, 310), (280, 264), (400, 226), (520, 212),
                      (640, 194), (760, 166), (880, 122), (1000, 118), (1100, 102), (1360, 74)],
            "back_end": 1330,
            "bangs": [((424, 556), (493, 550), 420), ((535, 551), (631, 537), 560), ((653, 548), (674, 545), 645),
                      ((689, 553), (721, 547), 690), ((724, 560), (838, 550), 760), ((831, 664), (892, 662), 830)],
            "locks": [
                ([(232, 380), (215, 540), (205, 700), (232, 900), (262, 1100), (300, 1220)],
                 [(400, 345), (352, 480), (346, 700), (352, 790), (362, 980), (368, 1200)], 0.03),
                ([(880, 400), (884, 560), (852, 700), (846, 840), (826, 1000), (818, 1190)],
                 [(940, 400), (945, 540), (930, 700), (905, 900), (870, 1060), (835, 1210)], 0.045),
            ],
            "strays": [([(178, 800), (140, 890), (25, 978)], 9), ([(978, 452), (1030, 620), (1072, 760), (1062, 862)], 10)],
            "clip": ((250, 655), _c(38, 186, 232)),
        },
    },
}
PRESET = None  # 適用中のプリセット (dict)


# {
#   "責務": {"apply_preset": "目標の素顔の要約値と描き込み指定を適用する"},
#   "処理": ["face_presets.json の値で平均値を置き換える", "身長を目標に合わせる", "口の形を設定する"],
#   "引数": {"name": "目標名"},
#   "戻り値": []
# }
def apply_preset(name):
    """目標の要約値で平均値を置き換える。以後の build() はその素顔を作る"""
    global PRESET, HT, FS, MOUTH_HW
    data = json.loads((ROOT / "face_presets.json").read_text(encoding="utf-8"))
    d = data["targets"][name]
    M.update({k: v for k, v in d.items() if k not in ("height_m", "chin_u")})
    HT, FS = data["HEAD_T"], data["FRONT_S"]
    META["HEAD_T"], META["FRONT_S"] = HT, FS
    PRESET = dict(PRESETS[name], name=name)
    P.height = d["height_m"]
    pts = [px2xt(c, r) for c, r in PRESET["mouth"]]
    pts = [(x * 0.76, t) for x, t in pts]          # 依頼者指定: 口はお手本より小さめ
    MOUTH_HW = max(x for x, _ in pts) * 0.86
    PRESET["mouth_xt"] = pts


# {
#   "責務": {"px2xt": "正面描画の画素座標を顔の座標に変換する"},
#   "処理": ["画素の大きさを求めて頭の高さ比に直す"],
#   "引数": {"col": "列 (600px 基準)", "row": "行 (600px 基準)"},
#   "戻り値": {"x": "左右の位置", "t": "高さ"}
# }
def px2xt(col, row):
    """正面 600px の描画の座標 → (x, t) (頭の高さ比)"""
    H, hh = P.height, M["head_h"] * P.height
    px = VIEWS["face_front"][2] * H / 600
    z = VIEWS["face_front"][1] * H + (300 - row) * px
    return (col - 300) * px / hh, (z - (H - hh)) / hh


# {
#   "責務": {"ramp": "値に応じて色を線形補間する"},
#   "処理": ["区切り順に並べて成分ごとに補間する"],
#   "引数": {"T": "値の配列", "stops": "(値, 色) の列"},
#   "戻り値": {"rgb": "色の配列"}
# }
def ramp(T, stops):
    """T の値ごとに色を線形補間する (stops は (値, 色) の列)"""
    s = sorted(stops)
    return np.stack([np.interp(T, [a for a, _ in s], [c[i] for _, c in s]) for i in range(3)], axis=-1)


# {
#   "責務": {"poly_mask": "多角形の内側を塗るマスクを作る"},
#   "処理": ["交差回数で内外を判定する", "辺からの距離で縁をぼかす"],
#   "引数": {"X": "横座標の格子", "Y": "縦座標の格子", "pts": "頂点の列", "feather": "ぼかし幅"},
#   "戻り値": {"mask": "0〜1 の配列"}
# }
def poly_mask(X, Y, pts, feather=1.0):
    """多角形の内側を 1 にするマスク (feather は縁のぼけ幅、座標の単位)"""
    pts = np.array(pts, float)
    # inside: 内外判定, dist: 辺までの最短距離
    inside = np.zeros(X.shape, bool)
    dist = np.full(X.shape, 1e9)
    for (x0, y0), (x1, y1) in zip(pts, np.roll(pts, -1, axis=0)):
        if y0 != y1:
            cross = ((y0 > Y) != (y1 > Y)) & (X < (x1 - x0) * (Y - y0) / (y1 - y0) + x0)
            inside ^= cross
        dist = np.minimum(dist, seg_dist(X, Y, x0, y0, x1, y1))
    return np.clip(0.5 + np.where(inside, dist, -dist) / max(feather, 1e-9), 0, 1)


# {
#   "責務": {"seg_dist": "格子の各点から線分までの距離を求める"},
#   "処理": ["線分上の最近点を求めて距離を取る"],
#   "引数": {"X": "横座標の格子", "Y": "縦座標の格子", "x0": "始点 x", "y0": "始点 y", "x1": "終点 x", "y1": "終点 y"},
#   "戻り値": {"d": "距離の配列"}
# }
def seg_dist(X, Y, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    k = np.clip(((X - x0) * dx + (Y - y0) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
    return np.hypot(X - x0 - k * dx, Y - y0 - k * dy)


# {
#   "責務": {"line_mask": "折れ線を太さのある線のマスクにする"},
#   "処理": ["各線分との最短距離を取る", "両端は細くする"],
#   "引数": {"X": "横座標の格子", "Y": "縦座標の格子", "pts": "折れ線の点列", "width": "太さ", "taper": "端を細くするか"},
#   "戻り値": {"mask": "0〜1 の配列"}
# }
def line_mask(X, Y, pts, width, taper=True):
    d = np.full(X.shape, 1e9)
    n = len(pts) - 1
    for i, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
        w = 0.65 if taper and n > 2 and i in (0, n - 1) else 1.0
        d = np.minimum(d, seg_dist(X, Y, x0, y0, x1, y1) / w)
    return np.clip(1 - (d - width * 0.3) / (width * 0.5), 0, 1)


# {
#   "責務": {"rot_ellipse": "回転した楕円のマスクを作る"},
#   "処理": ["座標を回転して楕円距離を求める", "縁をぼかす"],
#   "引数": {"U": "横座標の格子", "V": "縦座標の格子", "cu": "中心 u", "cv": "中心 v", "ru": "横半径", "rv": "縦半径", "deg": "回転角 (度)", "soft": "ぼかし"},
#   "戻り値": {"mask": "0〜1 の配列"}
# }
def rot_ellipse(U, V, cu, cv, ru, rv, deg, soft):
    a = math.radians(deg)
    x = (U - cu) * math.cos(a) + (V - cv) * math.sin(a)
    y = -(U - cu) * math.sin(a) + (V - cv) * math.cos(a)
    d = np.sqrt((x / ru) ** 2 + (y / rv) ** 2)
    return np.clip((1 - d) / max(soft, 0.02) + 0.5, 0, 1)


# {
#   "責務": {"paint_preset_shading": "顔の輪郭側の色・頬・まぶた・影を塗る"},
#   "処理": ["縁の色を重ねる", "頬の赤みを左右に塗る", "まぶたと影を塗る"],
#   "引数": {"img": "描き込む画像または貼る画像", "S": "目標プリセットの描き込み指定", "X": "横座標の格子", "T": "高さの格子", "C": "600px 基準の列の格子", "R": "600px 基準の行の格子"},
#   "戻り値": []
# }
def paint_preset_shading(img, S, X, T, C, R):
    hw = np.interp(T, HT, M["face_halfw"])
    blend(img, np.clip((np.abs(X) / np.maximum(hw, 0.05) - 0.62) / 0.38, 0, 1) * np.clip((T - 0.05) / 0.1, 0, 1),
          S["edge"], 0.6)
    for c, r, rc, rr, col, amt in S["blush"]:
        for cc in (c, 600 - c):
            d = np.sqrt(((C - cc) / rc) ** 2 + ((R - r) / rr) ** 2)
            blend(img, np.clip(1.35 - d, 0, 1) ** 1.3, col, amt)
    for u, v, ru, rv, col, amt in S["soft"]:  # まぶた (目の拡大枠の座標)
        for flip in (False, True):
            c, r = 160 + u / 6, 250 + v / 6
            d = np.sqrt(((C - (600 - c if flip else c)) / (ru / 6)) ** 2 + ((R - r) / (rv / 6)) ** 2)
            blend(img, np.clip(1.2 - d, 0, 1), col, amt)
    for c, r, rc, rr, col, amt in S.get("shade", []):
        blend(img, np.clip(1.2 - np.sqrt(((C - c) / rc) ** 2 + ((R - r) / rr) ** 2), 0, 1), col, amt)


# {
#   "責務": {"paint_preset_nose_mouth": "鼻と口を描く"},
#   "処理": ["鼻の線を引く", "唇の影と線と口角を描く", "唇の光点を置く"],
#   "引数": {"img": "描き込む画像または貼る画像", "S": "目標プリセットの描き込み指定", "C": "600px 基準の列の格子", "R": "600px 基準の行の格子"},
#   "戻り値": []
# }
def paint_preset_nose_mouth(img, S, C, R):
    pts, w, col = S["nose"]
    blend(img, line_mask(C, R, pts, w * 1.6), col, 0.55)
    mouth = S["mouth"]
    low = [(c, r + 9) for c, r in mouth]
    blend(img, line_mask(C, R, low[2:-2], 9), S["lipshade"], 0.22)
    blend(img, line_mask(C, R, mouth, 5.0), S["mouth_col"], 0.22)
    blend(img, line_mask(C, R, mouth, 1.25), S["mouth_col"], 0.85)
    for end in (mouth[0], mouth[-1]):
        blend(img, np.clip(1 - np.hypot(C - end[0], R - end[1]) / 4.5, 0, 1), S["mouth_col"], 0.45)
    c, r, rc, rr = S["lipdot"]
    blend(img, rot_ellipse(C, R, c, r, rc, rr, 0, 0.35), (1.0, 0.99, 0.97), 0.95)


# {
#   "責務": {"paint_preset_folds": "二重の線を左右に描く"},
#   "処理": ["拡大枠の座標を画素へ直す", "鏡映して両目に引く"],
#   "引数": {"img": "描き込む画像または貼る画像", "S": "目標プリセットの描き込み指定", "C": "600px 基準の列の格子", "R": "600px 基準の行の格子"},
#   "戻り値": []
# }
def paint_preset_folds(img, S, C, R):
    for pts, w, col, amt in S["fold"]:
        pc = [(160 + u / 6, 250 + v / 6) for u, v in pts]
        for line in (pc, [(600 - c, r) for c, r in pc]):
            blend(img, line_mask(C, R, line, w / 6), col, amt)


# {
#   "責務": {"preset_face_texture": "目標に合わせた顔の肌テクスチャを描く"},
#   "処理": ["地色を塗る", "陰影を足す", "鼻と口を描く", "二重線を描く"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "顔の画像"}
# }
def preset_face_texture(res=1536):
    S = PRESET
    X, T = grid_xy(res, (-TEX_W / 2, TEX_W / 2), (0, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = ramp(T, S["skin"])
    # 600px の列・行で描く
    px = (px2xt(301, 300)[0] - px2xt(300, 300)[0])
    C = 300 + X / px
    R = 300 - (T - px2xt(300, 300)[1]) / px
    paint_preset_shading(img, S, X, T, C, R)
    paint_preset_nose_mouth(img, S, C, R)
    # 二重の線 (目の拡大枠の座標)。左右とも画面左の目を鏡に写す
    paint_preset_folds(img, S, C, R)
    return image("tex_face", img)


# プリセット用のテクスチャと部品
# {
#   "責務": {"preset_eye_white": "目標に合わせた白目テクスチャを描く"},
#   "処理": ["上まぶたに沿う弧でグラデーションを塗る"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "白目の画像"}
# }
def preset_eye_white(res=256):
    X, T = grid_xy(res, (-1, 1), (-1, 1))
    img = np.ones((res, res, 4))
    img[..., :3] = ramp(T + 0.3 * X * X, PRESET["white"])
    return image("tex_eyewhite", img)


# {
#   "責務": {"preset_iris": "目標に合わせた虹彩テクスチャを描く"},
#   "処理": ["縦グラデーションに楕円の模様を重ねる", "外周を締めて円形に抜く"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "虹彩の画像"}
# }
def preset_iris(res=768):
    S = PRESET
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    cu, cv, ru, rv = S["iris_px"]
    U, V = cu + X * ru, cv - Y * rv
    img = np.zeros((res, res, 4))
    img[..., :3] = ramp(V, S["iris_grad"])
    for su, sv, a, b, deg, col, amt, soft in S["iris_shapes"]:
        blend(img, rot_ellipse(U, V, su, sv, a, b, deg, soft), col, amt)
    R = np.sqrt(X * X + Y * Y)
    col, w = S["iris_rim"]
    blend(img, np.clip((R - (1 - w * 1.6)) / w, 0, 1), col, 0.9)
    img[..., 3] = np.clip((1.0 - R) / 0.012, 0, 1)
    return image("tex_iris", img)


# {
#   "責務": {"preset_hilite": "目標に合わせた瞳のハイライトを描く"},
#   "処理": ["指定の楕円を透明な下地に重ねる"],
#   "引数": {"res": "解像度"},
#   "戻り値": {"img": "ハイライトの画像"}
# }
def preset_hilite(res=768):
    S = PRESET
    X, Y = grid_xy(res, (-1, 1), (-1, 1))
    cu, cv, ru, rv = S["iris_px"]
    U, V = cu + X * ru, cv - Y * rv
    img = np.zeros((res, res, 4))
    for su, sv, a, b, deg, col, amt, soft in S["hilite"]:
        m = rot_ellipse(U, V, su, sv, a, b, deg, soft) * amt
        blend(img, m, col)
        img[..., 3] = np.maximum(img[..., 3], m)
    return image("tex_hilite", img)


# {
#   "責務": {"rgba_over": "透明な下地に色を重ね塗りする"},
#   "処理": ["アルファを合成する", "色を重みで混ぜる"],
#   "引数": {"img": "書き換える RGBA 画像", "mask": "塗る範囲の配列", "color": "色", "amount": "濃さの倍率"},
#   "戻り値": []
# }
def rgba_over(img, mask, color, amount=1.0):
    """透明な下地に色を重ねる"""
    a = np.clip(mask * amount, 0, 1)
    out = a + img[..., 3] * (1 - a)
    k = (a / np.maximum(out, 1e-6))[..., None]
    img[..., :3] = img[..., :3] * (1 - k) + np.array(color) * k
    img[..., 3] = out


# {
#   "責務": {"paint_lash_decal": "まつ毛の透過画像を描く"},
#   "処理": ["下の細い線を引く", "太い面を塗る", "毛束を足す"],
#   "引数": {"img": "描き込む画像または貼る画像", "S": "目標プリセットの描き込み指定", "U": "拡大枠の横座標の格子", "V": "拡大枠の縦座標の格子"},
#   "戻り値": []
# }
def paint_lash_decal(img, S, U, V):
    img[..., :3] = S["lash_col"]
    for pts, w, col, amt in S["eye_lines"]:
        rgba_over(img, line_mask(U, V, pts, w), col, amt)
    for pts, col, amt, soft in S["eye_polys"]:
        rgba_over(img, poly_mask(U, V, pts, soft * 2), col, amt)
    dark = tuple(c * 0.55 for c in S["lash_col"])
    for u, v, du, dv, w in S["tufts"]:  # 根元が太く先が細い毛
        mid = (u + du * 0.55, v + dv * 0.45)
        rgba_over(img, line_mask(U, V, [(u, v), mid], w, False), dark, 0.9)
        rgba_over(img, line_mask(U, V, [mid, (u + du, v + dv)], w * 0.45, False), dark, 0.9)


# {
#   "責務": {"paint_brow_decal": "眉の透過画像を描く"},
#   "処理": ["眉の上下の線を拡大枠の座標にする", "多角形として塗る"],
#   "引数": {"img": "描き込む画像または貼る画像", "S": "目標プリセットの描き込み指定", "U": "拡大枠の横座標の格子", "V": "拡大枠の縦座標の格子"},
#   "戻り値": []
# }
def paint_brow_decal(img, S, U, V):
    _, col, amt = S["brow"]
    xs = M["brow_cx"] + np.linspace(-1, 1, len(M["brow_top"])) * M["brow_halfw"]
    col0, row0 = 300, 300 + px2xt(300, 300)[1] / (px2xt(301, 300)[0])

    # {
    #   "責務": {"uvp": "顔の座標を目の拡大枠の座標にする"},
    #   "処理": ["600px の列・行を経て枠内の座標へ直す"],
    #   "引数": {"x": "左右の位置", "t": "高さ"},
    #   "戻り値": {"point": "(u, v)"}
    # }
    def uvp(x, t):
        c, r = col0 - x / px2xt(301, 300)[0], row0 - t / px2xt(301, 300)[0]
        return ((c - 160) * 6, (r - 250) * 6)

    mid, half = (np.array(M["brow_top"]) + M["brow_bot"]) / 2, (np.array(M["brow_top"]) - M["brow_bot"]) / 2 * 0.9
    pts = [uvp(x, t) for x, t in zip(xs, mid + half)] + [uvp(x, t) for x, t in zip(xs, mid - half)][::-1]
    img[..., :3] = col
    rgba_over(img, poly_mask(U, V, pts, 4), col, amt)


# {
#   "責務": {"decal_patch": "顔の表面に沿う貼り面を片側1枚作る"},
#   "処理": ["画像の範囲を格子にする", "顔の前面へ写して UV を付ける"],
#   "引数": {"tag": "左右や部位の名前", "box": "描く範囲 (u0, v0, u1, v1)", "lift": "面から浮かせる量 (m)", "side": "左右 (1 か -1)", "mat": "材質", "nx": "横の格子点数", "ny": "縦の格子点数"},
#   "戻り値": {"ob": "貼り面のオブジェクト"}
# }
def decal_patch(tag, box, lift, side, mat, nx, ny):
    u0, v0, u1, v1 = box
    verts, uvs, faces = [], [], []
    for j in range(ny):
        v = v1 + (v0 - v1) * j / (ny - 1)
        for i in range(nx):
            u = u0 + (u1 - u0) * i / (nx - 1)
            x, t = px2xt(160 + u / 6, 250 + v / 6)
            verts.append(head_point(x if side < 0 else -x, t, lift))
            uvs.append((i / (nx - 1), j / (ny - 1)))
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            f = (a, a + 1, a + nx + 1, a + nx)
            faces.append(f if side < 0 else f[::-1])
    ob = new_obj(f"{tag}_{'R' if side < 0 else 'L'}", verts, faces, mat, uvs)
    return ob


# {
#   "責務": {"add_decal_blink_keys": "まつ毛の貼り面にまばたきキーを付ける"},
#   "処理": ["両目・左・右のキーに変位を書く"],
#   "引数": {"ob": "対象のオブジェクト"},
#   "戻り値": []
# }
def add_decal_blink_keys(ob):
    ob.shape_key_add(name="Basis")
    for name, sides in (("Blink", (1, -1)), ("Blink_L", (1,)), ("Blink_R", (-1,))):
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, vert in enumerate(ob.data.vertices):
            key.data[i].co = vert.co + blink_offset(vert.co, sides, lash=True) + Vector((0, -0.0015, 0))


# {
#   "責務": {"preset_eye_decals": "まつ毛・二重線・眉を透過画像の貼り面として作る"},
#   "処理": ["画像を描く", "左右の貼り面を作る", "まつ毛にまばたきキーを付ける"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"out": "貼り面オブジェクトの列"}
# }
def preset_eye_decals(mats):
    """まつ毛・二重線・眉を、透過つきの絵を顔の表面に沿う面に貼って作る"""
    S = PRESET
    out = []
    for tag, box, lift in (("lash", (90, 80, 660, 580), 0.0019), ("brow", (60, -130, 620, 130), 0.0016)):
        u0, v0, u1, v1 = box
        res = (900, int(900 * (v1 - v0) / (u1 - u0)))
        U, V = np.meshgrid(np.linspace(u0, u1, res[0]), np.linspace(v1, v0, res[1]))
        img = np.zeros((res[1], res[0], 4))
        if tag == "lash":
            paint_lash_decal(img, S, U, V)
        else:
            paint_brow_decal(img, S, U, V)
        mat = toon(tag + "_decal", shift=-1.0, img=image("tex_" + tag, img), alpha=True)
        nx, ny = 33, 25
        for side in (-1, 1):
            ob = decal_patch(tag, box, lift, side, mat, nx, ny)
            if tag == "lash":
                add_decal_blink_keys(ob)
            out.append(ob)
    return out


HAIR_T0, HAIR_T1 = -1.2, 1.2  # 髪の絵の縦が表す高さ t の範囲


# {
#   "責務": {"preset_hair_texture": "目標に合わせた髪テクスチャを描く"},
#   "処理": ["高さで色を決める", "太い束と細い筋を重ねる", "房用は縁と中央の流れを足す"],
#   "引数": {"bang": "前髪用にするか", "lock": "顔まわりの房用にするか", "res": "解像度"},
#   "戻り値": {"img": "髪の画像"}
# }
def preset_hair_texture(bang=False, lock=False, res=1024):
    """色は高さで決まる。細い筋を重ねる"""
    h = PRESET["hair"]
    rng = np.random.default_rng(3)
    X, V = grid_xy(res, (0, 1), (0, 1))
    T = HAIR_T0 + V * (HAIR_T1 - HAIR_T0)
    img = np.ones((res, res, 4))
    img[..., :3] = ramp(T, h["grad"])
    if bang and h["bang_tint"]:
        blend(img, np.clip((0.75 - T) / 0.25, 0, 1), h["bang_tint"], 0.85)
    for n, col, amp in ((70, h["streak"][0], 0.3), (50, h["streak"][1], 0.3)):  # 太めの束の濃淡
        for _ in range(n):
            x, w = rng.random(), 0.006 + rng.random() * 0.016
            blend(img, np.clip(1 - np.abs(X - x) / w, 0, 1) * np.clip((V - rng.random() * 0.5) * 3, 0, 1), col, amp)
    for n, col, amp in ((170, h["streak"][0], 0.55), (140, h["streak"][1], 0.5)):
        for _ in range(n):
            x, v0, v1, w = rng.random(), rng.random() * 0.8, 0.3 + rng.random() * 0.7, 0.0008 + rng.random() * 0.0022
            m = np.clip(1 - np.abs(X - x) / w, 0, 1) * np.clip((V - v0) * 8, 0, 1) * np.clip((v1 - V) * 8, 0, 1)
            blend(img, m, col, amp)
    if bang or lock:  # 房の縁を少し濃く、中央に毛の流れ
        local = (X * 4) % 1.0
        blend(img, np.clip((np.abs(local - 0.5) - 0.34) / 0.16, 0, 1), h["streak"][0], 0.55)
        blend(img, np.clip(1 - np.abs(local - 0.42) / 0.012, 0, 1) * np.clip((0.9 - V) * 4, 0, 1), h["streak"][0], 0.5)
    return image("tex_hair_bang" if bang else "tex_hair_lock" if lock else "tex_hair", img)


# {
#   "責務": {"preset_hair_surface": "髪の外形を返す関数の組を作る"},
#   "処理": ["半幅・丸み・表面の奥行きの関数を定義する"],
#   "引数": {"widths": "高さと半幅の組の列", "mid": "ドームと垂れの境目の高さ"},
#   "戻り値": {"halfw": "半幅の関数", "dome": "丸みの関数", "surf_f": "表面の奥行きの関数"}
# }
def preset_hair_surface(widths, mid):
    # {
    #   "責務": {"halfw": "高さに対する髪の半幅を返す"},
    #   "処理": ["輪郭の表を滑らかに補間する"],
    #   "引数": {"t": "高さ"},
    #   "戻り値": {"w": "半幅"}
    # }
    def halfw(t):
        return float(smooth_interp(t, [a for a, _ in widths], [b for _, b in widths]))

    # {
    #   "責務": {"dome": "頭頂へ向けて幅が狭まる割合を返す"},
    #   "処理": ["中ほどより上は半幅の比を取る"],
    #   "引数": {"t": "高さ"},
    #   "戻り値": {"k": "0〜1 の割合"}
    # }
    def dome(t):
        return min(1.0, halfw(t) / halfw(mid)) if t > mid else 1.0

    # {
    #   "責務": {"surf_f": "髪の表面の前向きの奥行きを求める"},
    #   "処理": ["丸屋根の奥行きを計算する", "顔の面より前に出るようにする"],
    #   "引数": {"x": "左右の位置", "t": "高さ", "grow": "追加で浮かせる量"},
    #   "戻り値": {"f": "奥行き"}
    # }
    def surf_f(x, t, grow=0.0):
        """髪の表面の前向きの奥行き。顔の面より必ず外にする"""
        rx = max(halfw(t), 1e-4)
        q = min(abs(x) / rx, 1.0)
        f = (0.43 * dome(t) + grow) * math.sqrt(max(0.0, 1 - q ** 2.4))
        if 0.02 < t < 0.95:
            w = head_section(t)[0]
            if abs(x) < w:
                f = max(f, front_f(t, x) + 0.022 + grow)
        return f
    return halfw, dome, surf_f


# {
#   "責務": {"preset_hair_coords": "髪の座標と UV の関数の組を作る"},
#   "処理": ["座標変換・区画選び・UV の関数を定義する"],
#   "引数": {"hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"P3": "座標変換の関数", "hash_u": "区画選びの関数", "uv": "UV の関数"}
# }
def preset_hair_coords(hh, f0):
    # {
    #   "責務": {"P3": "髪の座標を Blender 座標にする"},
    #   "処理": ["頭の高さと軸の位置を反映する"],
    #   "引数": {"x": "左右の位置", "f": "前後の位置", "t": "高さ"},
    #   "戻り値": {"co": "Blender 座標"}
    # }
    def P3(x, f, t):
        return W(x * hh, f0 + f * hh, chin_u() + t * hh)

    # {
    #   "責務": {"hash_u": "房の名前から使うテクスチャ区画を決める"},
    #   "処理": ["文字コードの和を4で割った余りを取る"],
    #   "引数": {"name": "房の名前"},
    #   "戻り値": {"index": "0〜3"}
    # }
    def hash_u(name):
        return sum(map(ord, name)) % 4

    # {
    #   "責務": {"uv": "髪テクスチャの UV を返す"},
    #   "処理": ["横は繰り返し、縦は高さの範囲で正規化する"],
    #   "引数": {"x": "左右の位置", "t": "高さ", "k": "横の繰り返し倍率"},
    #   "戻り値": {"uv": "(u, v)"}
    # }
    def uv(x, t, k=1.7):
        return ((x * k) % 1.0, (t - HAIR_T0) / (HAIR_T1 - HAIR_T0))
    return P3, hash_u, uv


# {
#   "責務": {"preset_back_shell": "後ろ髪の殻を作る"},
#   "処理": ["上は全周のドームにする", "下は顔の前を開ける", "毛先を尖らせる"],
#   "引数": {"mats": "材質の辞書", "h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "t_top": "髪の根元の高さ", "mid": "ドームと垂れの境目の高さ", "halfw": "高さから半幅を返す関数", "dome": "頭頂へ狭まる割合を返す関数", "P3": "髪の座標を Blender 座標にする関数"},
#   "戻り値": {"ob": "後ろ髪のオブジェクト"}
# }
def preset_back_shell(mats, h, xt, t_top, mid, halfw, dome, P3):
    # 後ろの殻の下端の高さと段の並び
    t_end = xt((600, h["back_end"]))[1]
    ts = np.concatenate([np.linspace(t_end, mid, 30), np.linspace(mid, t_top, 16)[1:]])
    n = 72
    verts, uvs, faces = [], [], []
    for j, t in enumerate(ts):
        lim = float(np.interp(t, [0.40, mid, 0.74, 0.86, 0.96], [90, 56, 36, 16, 0]))
        for i in range(n + 1):
            th = math.radians(lim + (360 - 2 * lim) * i / n)
            c = math.cos(th)
            # 毛先: 細い束ごとに先を尖らせて長さを変える
            tip = (0.08 * abs(math.sin(i * 0.8 + 0.7 * math.sin(i * 0.31))) ** 0.6 + 0.02 * (i % 3)) * max(0.0, 1 - j / 14)
            tt = t + tip
            taper = 1 - 0.10 * max(0.0, 1 - j / 9) ** 2
            x = halfw(tt) * taper * math.copysign(abs(math.sin(th)) ** 0.85, math.sin(th))
            f = (0.43 if c > 0 else 0.50) * math.copysign(abs(c) ** 0.85, c) * dome(tt) - 0.02
            if c > 0 and 0.02 < tt < 0.95 and abs(x) < head_section(tt)[0]:
                f = max(f, front_f(tt, x) + 0.012)
            verts.append(P3(x, f, tt))
            uvs.append(((i / n * 3) % 1.0, (tt - HAIR_T0) / (HAIR_T1 - HAIR_T0)))
    for j in range(len(ts) - 1):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    return new_obj("hair_back", verts, faces, mats["hairback"], uvs)


# {
#   "責務": {"preset_sheet_edge": "指定の高さでの縁の横位置を求める"},
#   "処理": ["縁の点を高さ順にする", "上端より上はつむじへ絞る", "範囲内は補間する"],
#   "引数": {"pts": "縁の (x, t) の列", "t": "高さ", "dome": "頭頂へ狭まる割合を返す関数", "flat_f": "固定の奥行き (無ければ None)"},
#   "戻り値": {"x": "左右の位置"}
# }
def preset_sheet_edge(pts, t, dome, flat_f):
    ps = sorted((b, a) for a, b in pts)
    if t > ps[-1][0]:
        return pts[0][0] * (dome(t) / max(dome(ps[-1][0]), 1e-4) if flat_f is None else 1.0)
    if len(ps) > 3:
        return float(smooth_interp(t, [a for a, _ in ps], [b for _, b in ps]))
    return float(np.interp(t, [a for a, _ in ps], [b for _, b in ps]))


# {
#   "責務": {"preset_sheet_points": "左右の縁に挟まれた髪の面の格子を作る"},
#   "処理": ["高さごとに左右の縁を求める", "表面の奥行きとふくらみを与える"],
#   "引数": {"left": "左の縁の (x, t) の列", "right": "右の縁の (x, t) の列", "grow": "浮かせる量", "cols": "横の列数", "flat_f": "固定の奥行き (無ければ None)", "belly": "中央のふくらみ", "t_top": "髪の根元の高さ", "dome": "頭頂へ狭まる割合を返す関数", "surf_f": "髪の表面の奥行きを返す関数"},
#   "戻り値": {"points": "格子点ごとの (u, x, f, t)"}
# }
def preset_sheet_points(left, right, grow, cols, flat_f, belly, t_top, dome, surf_f):
    hi = max(left[0][1], right[0][1]) if flat_f is not None else t_top - 0.004
    lo_l, lo_r = left[-1][1], right[-1][1]
    rows = 34
    points = []
    for j in range(rows):
        s = j / (rows - 1)
        for i in range(cols):
            u = i / (cols - 1)
            lo = lo_l + (lo_r - lo_l) * u
            t = hi + (lo - hi) * s
            a, b = preset_sheet_edge(left, t, dome, flat_f), preset_sheet_edge(right, t, dome, flat_f)
            x = a + (b - a) * u
            f = surf_f(x, t, grow) if flat_f is None else flat_f
            f += belly * 4 * u * (1 - u) * min(1.0, 4 * (1 - s))
            points.append((u, x, f, t))
    return points


# {
#   "責務": {"preset_sheet_maker": "髪の面を追加する関数を作る"},
#   "処理": ["面を作る関数を定義して返す"],
#   "引数": {"mats": "材質の辞書", "objs": "髪オブジェクトの列", "t_top": "髪の根元の高さ", "dome": "頭頂へ狭まる割合を返す関数", "surf_f": "表面の奥行きを返す関数", "P3": "髪の座標を Blender 座標にする関数", "hash_u": "房名からテクスチャ区画を返す関数", "uv": "髪の UV を返す関数"},
#   "戻り値": {"sheet": "面を追加する関数"}
# }
def preset_sheet_maker(mats, objs, t_top, dome, surf_f, P3, hash_u, uv):
    # {
    #   "責務": {"sheet": "左右の縁の曲線に挟まれた髪の面を作る"},
    #   "処理": ["格子点を作る", "UV を決める", "面を張って追加する"],
    #   "引数": {"name": "名前", "left": "左の縁の (x, t) の列", "right": "右の縁の (x, t) の列", "grow": "浮かせる量", "material": "材質", "cols": "横の列数", "flat_f": "固定の奥行き (指定しなければ表面に沿う)", "belly": "中央のふくらみ"},
    #   "戻り値": {"ob": "作成したオブジェクト"}
    # }
    def sheet(name, left, right, grow, material, cols=7, flat_f=None, belly=0.012):
        """left/right: (x, t) の列 (上から下)。上端より上はつむじへ自動で絞る"""
        verts, uvs = [], []
        for u, x, f, t in preset_sheet_points(left, right, grow, cols, flat_f, belly, t_top, dome, surf_f):
            verts.append(P3(x, f, t))
            if material in (mats["bang"], mats["lock"]):  # 絵の 1 区画を房 1 本に使う
                uvs.append(((hash_u(name) + u * 0.999) / 4, (t - HAIR_T0) / (HAIR_T1 - HAIR_T0)))
            else:
                uvs.append(uv(x, t))
        faces = []
        for a in range(len(verts) - cols):
            if a % cols < cols - 1:
                faces.append((a, a + 1, a + cols + 1, a + cols))
        ob = new_obj(name, verts, faces, material, uvs)
        objs.append(ob)
        return ob
    return sheet


# {
#   "責務": {"preset_bangs": "目標の前髪の房を作る"},
#   "処理": ["房の下端と付け根から左右の縁を作る"],
#   "引数": {"mats": "材質の辞書", "h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_bangs(mats, h, xt, sheet):
    for k, (l, r, root) in enumerate(h["bangs"]):
        lx, rx = xt(l), xt(r)
        cx = px2xt(root / 2, 300)[0]
        half = (rx[0] - lx[0]) / 2
        left = [(cx - half * 1.05, 0.72), ((cx - half + lx[0]) / 2 - 0.004, 0.56), lx]
        right = [(cx + half * 1.05, 0.72), ((cx + half + rx[0]) / 2 + 0.004, 0.56), rx]
        sheet(f"hair_bang{k}", left, right, 0.024 + 0.004 * (k % 3), mats["bang"])


# {
#   "責務": {"preset_locks": "顔まわりの房を作る"},
#   "処理": ["指定の左右の縁で面を作る"],
#   "引数": {"mats": "材質の辞書", "h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_locks(mats, h, xt, sheet):
    for k, (l, r, grow) in enumerate(h["locks"]):
        sheet(f"hair_lock{k}", [xt(p) for p in l], [xt(p) for p in r], grow, mats["lock"])


# {
#   "責務": {"preset_top_hair": "前髪の上を覆う頭頂の房を作る"},
#   "処理": ["横に9本並べる"],
#   "引数": {"mat": "材質", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_top_hair(mat, sheet):
    for k in range(9):
        a, b = -0.40 + 0.089 * k, -0.40 + 0.089 * (k + 1) + 0.012
        sheet(f"hair_top{k}", [(a, 0.74), (a * 1.02, 0.66)], [(b, 0.74), (b * 1.02, 0.66)],
              0.012 + 0.003 * (k % 2), mat, cols=5)


# {
#   "責務": {"preset_strays": "毛先の外はねを作る"},
#   "処理": ["折れ線に太さを与えて細い面にする"],
#   "引数": {"mat": "材質", "h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_strays(mat, h, xt, sheet):
    for k, (pts, wd) in enumerate(h.get("strays", [])):
        line = [xt(p) for p in pts]
        half = wd * 0.0012
        sheet(f"hair_stray{k}", [(x - half, t) for x, t in line],
              [(x + half * (0.2 if i == len(line) - 1 else 1), t) for i, (x, t) in enumerate(line)], 0, mat,
              cols=3, flat_f=0.04 if pts[0][1] > 850 else -0.05, belly=0)


# {
#   "責務": {"preset_ponytail": "後ろで束ねた髪とリボンを作る"},
#   "処理": ["前後2枚の束を作る", "リボンの帯を足す"],
#   "引数": {"mat": "材質", "h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_ponytail(mat, h, xt, sheet):
    l = [xt((a, row)) for row, a, _ in h["pony"]]
    r = [xt((b, row)) for row, _, b in h["pony"]]
    sheet("hair_pony", l, r, 0, mat, cols=15, flat_f=-0.16, belly=0.10)
    sheet("hair_pony2", l, r, 0, mat, cols=15, flat_f=-0.16, belly=-0.10)
    rl, rr = [[xt(p) for p in side] for side in h["ribbon"]]
    sheet("hair_ribbon", rl, rr, 0, toon("ribbon", h["ribbon_col"], (0.85, 0.85, 0.9), -0.2), cols=3,
          flat_f=0.33, belly=0)


# {
#   "責務": {"preset_clip": "髪留めを作る"},
#   "処理": ["表面の奥行きを求める", "傾けた2本の短い帯を置く"],
#   "引数": {"h": "プリセットの髪の指定", "xt": "画像座標を (x, t) にする関数", "surf_f": "髪の表面の奥行きを返す関数", "sheet": "髪の面を追加する関数"},
#   "戻り値": []
# }
def preset_clip(h, xt, surf_f, sheet):
    (c, r), col = h["clip"]
    cm = toon("clip", col, (0.7, 0.75, 0.85), -0.2)
    cf = surf_f(*xt((c, r)), 0.11) + 0.04
    for k, (dc, dr) in enumerate(((36, 40), (-20, 58))):
        a, b = xt((c - dc, r - dr)), xt((c + dc, r + dr))
        n_ = np.array([-(b[1] - a[1]), b[0] - a[0]])
        n_ = n_ / np.linalg.norm(n_) * 0.022
        sheet(f"hair_clip{k}", [(a[0] - n_[0], a[1] - n_[1]), (b[0] - n_[0], b[1] - n_[1])],
              [(a[0] + n_[0], a[1] + n_[1]), (b[0] + n_[0], b[1] + n_[1])], 0, cm, cols=3, flat_f=cf + 0.004 * k, belly=0)


# {
#   "責務": {"preset_hair": "目標の輪郭線の座標から髪を作る"},
#   "処理": ["形の関数を用意する", "後ろの殻を作る", "前髪・顔まわり・頭頂の房を作る", "外はね・束・髪留めを足す"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": {"objs": "髪オブジェクトの列"}
# }
def preset_hair(mats):
    """目標の輪郭線から髪を作る: 後ろの殻、前髪の房、顔まわりの房、付属品"""
    h = PRESET["hair"]
    hh, f0 = P.hh(), M["head_axis_f"] * P.H()
    xt = lambda p: px2xt(p[0] / 2, p[1] / 2)
    t_top = px2xt(300, h["top"])[1]
    widths = sorted([(xt((c, r))[1], abs(xt((c, r))[0])) for r, c in h["halfw"]] + [(t_top, 0.02)])
    mid = 0.62

    halfw, dome, surf_f = preset_hair_surface(widths, mid)

    P3, hash_u, uv = preset_hair_coords(hh, f0)

    objs = []
    mat = mats["hair"]
    # 後ろの殻: 上は全周のドーム、下は顔の前を開ける
    objs.append(preset_back_shell(mats, h, xt, t_top, mid, halfw, dome, P3))

    sheet = preset_sheet_maker(mats, objs, t_top, dome, surf_f, P3, hash_u, uv)

    preset_bangs(mats, h, xt, sheet)
    preset_locks(mats, h, xt, sheet)
    # 前髪の上を覆う頭頂の房 (前へ流れる)
    preset_top_hair(mat, sheet)
    preset_strays(mat, h, xt, sheet)
    if "pony" in h:
        preset_ponytail(mat, h, xt, sheet)
    if "clip" in h:
        preset_clip(h, xt, surf_f, sheet)
    return objs


# {
#   "責務": {"spine_bones": "体幹から頭までの骨を作る"},
#   "処理": ["腰から順に親子でつなぐ"],
#   "引数": {"pos": "骨の位置を返す関数", "add": "房や骨を追加する関数", "H": "身長 (m)"},
#   "戻り値": []
# }
def spine_bones(pos, add, H):
    chain = ["hips", "spine", "chest", "upperChest", "neck", "head"]
    for i, n in enumerate(chain):
        tail = pos(chain[i + 1]) if i + 1 < len(chain) else Vector((0, pos("head").y, H))
        head = pos(n)
        head.x = tail.x = 0
        add(n, head, tail, chain[i - 1] if i else None)


# {
#   "責務": {"limb_bones": "腕・脚・指の骨を作る"},
#   "処理": ["左右ごとに付け根から順につなぐ", "指は3節にする"],
#   "引数": {"pos": "骨の位置を返す関数", "add": "房や骨を追加する関数", "H": "身長 (m)"},
#   "戻り値": []
# }
def limb_bones(pos, add, H):
    for side, S in ((1, "left"), (-1, "right")):
        for names, root in ((["Shoulder", "UpperArm", "LowerArm", "Hand"], "upperChest"),
                            (["UpperLeg", "LowerLeg", "Foot", "Toes"], "hips")):
            par = root
            for i, n in enumerate(names):
                head = pos("left" + n, side)
                if i + 1 < len(names):
                    tail = pos("left" + names[i + 1], side)
                else:
                    tail = head + (Vector((side * 0.04 * H, 0, 0)) if n == "Hand" else Vector((0, -0.03 * H, 0)))
                add(S + n, head, tail, par)
                par = S + n
        for f in ("Thumb", "Index", "Middle", "Ring", "Little"):
            a, b = pos(f"left{f}Proximal", side), pos(f"left{f}Distal", side)
            add(f"{S}{f}Proximal", a, (a + b) / 2, S + "Hand")
            add(f"{S}{f}Intermediate", (a + b) / 2, b, f"{S}{f}Proximal")
            add(f"{S}{f}Distal", b, b + (b - a) * 0.5, f"{S}{f}Intermediate")


# {
#   "責務": {"bind_rig": "体と頭の部品を骨に結び付ける"},
#   "処理": ["体は自動ウェイトで結ぶ", "頭の部品は head の骨に親付けする"],
#   "引数": {"rig": "アーマチュア", "body": "体のオブジェクト", "head_parts": "頭に付くオブジェクトの列"},
#   "戻り値": []
# }
def bind_rig(rig, body, head_parts):
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bpy.context.view_layer.update()
    for ob in head_parts:
        mw = ob.matrix_world.copy()
        ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", "head"
        ob.matrix_world = mw
    rig.hide_render = True


# {
#   "責務": {"build_rig": "人型の骨を作り体と部品を結ぶ"},
#   "処理": ["アーマチュアを作る", "体幹と手足の骨を作る", "結び付ける"],
#   "引数": {"body": "体のオブジェクト", "head_parts": "頭に付くオブジェクトの列"},
#   "戻り値": {"rig": "アーマチュア"}
# }
def build_rig(body, head_parts):
    H = P.H()
    arm = bpy.data.armatures.new("Armature")
    rig = bpy.data.objects.new("Armature", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    # {
    #   "責務": {"pos": "要約値の骨の位置を Blender 座標にする"},
    #   "処理": ["腕の骨は肩幅のずれを足す", "左右と身長を反映する"],
    #   "引数": {"name": "骨の名前", "side": "左右 (1 か -1)"},
    #   "戻り値": {"co": "骨の位置"}
    # }
    def pos(name, side=1):
        p = M["bone_" + name]
        x = p[0]
        if any(k in name for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")):
            x += shoulder_dx()
        return Vector(W(side * x * H, p[1] * H, p[2] * H))

    # {
    #   "責務": {"add": "編集モードで骨を1本追加する"},
    #   "処理": ["始点と終点と親を設定する"],
    #   "引数": {"name": "骨の名前", "head": "始点", "tail": "終点", "parent": "親の骨の名前"},
    #   "戻り値": []
    # }
    def add(name, head, tail, parent=None):
        b = arm.edit_bones.new(name)
        b.head, b.tail = head, tail
        if parent:
            b.parent = arm.edit_bones[parent]

    spine_bones(pos, add, H)
    limb_bones(pos, add, H)
    bpy.ops.object.mode_set(mode="OBJECT")
    bind_rig(rig, body, head_parts)
    return rig


# {
#   "責務": {"base_materials": "通常の素体の材質一式を作る"},
#   "処理": ["部位ごとにトゥーン材質と画像を作る"],
#   "引数": {"hair_img": "髪のテクスチャ画像"},
#   "戻り値": {"mats": "材質の辞書"}
# }
def base_materials(hair_img):
    mats = {
        "skin": toon("skin", SKIN, SKIN_SHADE, -0.15),
        "bodyskin": toon("bodyskin", SKIN, SKIN_SHADE, -0.15, attr="paint"),
        "face": toon("face", shade=(0.98, 0.87, 0.89), shift=-0.55, img=face_texture()),
        "white": toon("eyewhite", shift=-1.0, img=eye_white_texture()),
        "iris": toon("iris", shift=-1.0, img=iris_texture(), alpha=True),
        "hilite": toon("hilite", shift=-1.0, img=hilite_texture(), alpha=True),
        "mouth": toon("mouth", (0.42, 0.12, 0.13), shift=-1.0),
        "teeth": toon("teeth", (0.97, 0.94, 0.92), shift=-1.0),
        "tongue": toon("tongue", (0.86, 0.42, 0.42), shift=-1.0),
        "jawline": toon("jawline", (0.55, 0.32, 0.29), shift=-1.0),
        "lash": toon("lash", (0.27, 0.12, 0.11), shift=-1.0),
        "lowlash": toon("lowlash", (0.50, 0.27, 0.24), shift=-1.0),
        "brow": toon("brow", tuple(HAIR * 0.85), shift=-1.0),
        "hair": toon("hair", shade=(0.72, 0.60, 0.68), shift=0.1, img=hair_img),
        "hairback": toon("hairback", shade=(0.72, 0.60, 0.68), shift=0.2, img=hair_img),
    }
    return mats


# {
#   "責務": {"preset_materials": "目標プリセット用の材質に差し替える"},
#   "処理": ["影を薄くした材質と目標の画像で上書きする"],
#   "引数": {"mats": "材質の辞書"},
#   "戻り値": []
# }
def preset_materials(mats):
    soft = (0.985, 0.94, 0.945)
    back = preset_hair_texture()
    mats.update({
        "bodyskin": toon("bodyskin", PRESET["chest"], soft, -0.5, attr="paint"),
        "skin": toon("skin", PRESET["chest"], soft, -0.5),
        "face": toon("face", shade=soft, shift=-0.6, img=preset_face_texture()),
        "white": toon("eyewhite", shift=-1.0, img=preset_eye_white()),
        "iris": toon("iris", shift=-1.0, img=preset_iris(), alpha=True),
        "hilite": toon("hilite", shift=-1.0, img=preset_hilite(), alpha=True),
        "hair": toon("hair", shade=(0.94, 0.93, 0.95), shift=-0.2, img=back),
        "hairback": toon("hairback", shade=(0.9, 0.88, 0.92), shift=0.0, img=back),
        "bang": toon("hairbang", shade=(0.94, 0.93, 0.95), shift=-0.2, img=preset_hair_texture(bang=True)),
        "lock": toon("hairlock", shade=(0.94, 0.93, 0.95), shift=-0.2, img=preset_hair_texture(lock=True)),
    })


# {
#   "責務": {"add_outlines": "体・頭・耳・裏髪に輪郭線を付ける"},
#   "処理": ["プリセットでは付けない", "線を出さない部分を指定する"],
#   "引数": {"body": "体のオブジェクト", "head": "頭のオブジェクト", "parts": "顔と耳の部品の列"},
#   "戻り値": []
# }
def add_outlines(body, head, parts):
    k = P.H() / 1.6
    hh, f0 = P.hh(), M["head_axis_f"] * P.H()
    if not PRESET:
        outline(body, 0.0008 * k, skip=lambda co: co.z > chin_u() - 0.06 * hh and abs(co.x) < 0.3 * hh)
    # 下向きの面 (あご裏) と口まわりは線を出さない。あごの下縁は jaw_line が引く
    under = {tuple(v.co) for v in head.data.vertices if v.normal.z < -0.6 and v.co.z < chin_u() + 0.13 * hh}
    if not PRESET:  # 目標の素顔に輪郭線はない
        outline(head, 0.0007 * k, skip=lambda co: tuple(co) in under or (
            abs(co.x) < 0.09 * hh and chin_u() + 0.08 * hh < co.z < chin_u() + 0.2 * hh))
    for ob in parts:
        if ob.name.startswith("ear") and not PRESET:
            outline(ob, 0.00055 * k)
    if not PRESET:
        outline(bpy.data.objects["hair_shell"], 0.0011 * k, (0.16, 0.08, 0.09))


# {
#   "責務": {"build": "素体一式を組み立てる"},
#   "処理": ["材質を用意する", "体・頭・顔の部品・髪を作る", "骨を付ける", "輪郭線を付ける"],
#   "引数": {},
#   "戻り値": {"body": "体", "head": "頭", "parts": "顔と耳の部品", "hair": "髪", "rig": "アーマチュア"}
# }
def build():
    hair_img = hair_texture()
    mats = base_materials(hair_img)
    if PRESET:  # 目標は影のない描画なので、影はごく薄くする
        preset_materials(mats)
    body = build_body(mats)
    head = build_head(mats)
    lines = preset_eye_decals(mats) if PRESET else face_lines(mats)
    parts = [head] + eye_parts(mats) + mouth_parts(mats) + lines + ears(mats)
    if PRESET:
        hair = preset_hair(mats)
    else:
        parts.append(jaw_line(head, mats))
        hair = build_hair(mats)
    rig = build_rig(body, parts + hair)
    add_outlines(body, head, parts)
    return body, head, parts, hair, rig


# ---------------------------------------------------------------- 確認用の描画
# 確認用の視点の定義
VIEWS = {  # 名前: (方位角°, 中心の高さ(身長比), 画面の縦(身長比), 解像度)
    "face_front": (0, 0.915, 0.215, (600, 600)),
    "face_34": (35, 0.915, 0.215, (600, 600)),
    "face_side": (90, 0.915, 0.215, (600, 600)),
    "body_front": (0, 0.5, 1.08, (600, 900)),
    "body_side": (90, 0.5, 1.08, (360, 900)),
    "body_back": (180, 0.5, 1.08, (600, 900)),
}


# {
#   "責務": {"render": "指定の視点を正投影で描画して PNG に保存する"},
#   "処理": ["Cycles と背景とカメラを設定する", "視点ごとにカメラを置いて描く"],
#   "引数": {"out_dir": "出力フォルダ", "prefix": "ファイル名の接頭辞", "height": "身長 (m)", "front_sign": "正面の向き (-1 は -Y)", "views": "視点名と (方位角, 中心高, 縦幅, 解像度) の辞書", "samples": "サンプル数"},
#   "戻り値": []
# }
def render(out_dir, prefix, height, front_sign=-1, views=VIEWS, samples=12):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 96
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    world = sc.world or bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.33, 0.36, 0.40, 1)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for name, (az, zc, span, res) in views.items():
        a = math.radians(az)
        d = Vector((math.sin(a) * -front_sign, math.cos(a) * front_sign, 0))
        cam.location = Vector((0, 0, zc * height)) + d * 4
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cam_data.ortho_scale = span * height * (1 if res[1] >= res[0] else res[0] / res[1])
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = str(Path(out_dir) / f"{prefix}_{name}.png")
        bpy.ops.render.render(write_still=True)


# {
#   "責務": {"check": "体のメッシュが閉じていることを確かめる"},
#   "処理": ["非多様体の辺を数える", "0 でなければ失敗させる"],
#   "引数": {"body": "体のオブジェクト"},
#   "戻り値": []
# }
def check(body):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    print(f"body: faces={len(body.data.polygons)} non_manifold_edges={bad}")
    assert bad == 0, "素体が閉じていない"


# {
#   "責務": {"parse_args": "コマンドライン引数を解析する"},
#   "処理": ["-- 以降を argparse で読む"],
#   "引数": {},
#   "戻り値": {"a": "解析結果"}
# }
def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", choices=sorted(PRESETS), help="目標の素顔の再現 (face_presets.json)")
    ap.add_argument("--height", type=float)
    ap.add_argument("--girth", type=float, default=1.0)
    ap.add_argument("--head", type=float, default=1.0)
    for part in P.PARTS:
        ap.add_argument("--" + part.replace("_", "-"), type=float, default=1.0)
    ap.add_argument("--blend")
    ap.add_argument("--render")
    ap.add_argument("--views", help="描画する視点名 (カンマ区切り)")
    ap.add_argument("--prefix", default="gen")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    return a


# {
#   "責務": {"main": "引数を読んで素体の生成・保存・描画を行う"},
#   "処理": ["引数を解析する", "調整値とプリセットを設定する", "生成して検査する", "指定があれば保存と描画をする"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    a = parse_args()
    P.height, P.girth, P.head = round(M["height_m"], 3), max(a.girth, 0.3), max(a.head, 0.3)
    if a.preset:
        apply_preset(a.preset)
    P.height = a.height or P.height
    for part in P.PARTS:  # 上限は付けない。破綻を防ぐ最小値だけ
        setattr(P, part, max(getattr(a, part), 0.5))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body, *_ = build()
    check(body)
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(a.blend).resolve()))
    if a.render:
        views = {k: VIEWS[k] for k in a.views.split(",")} if a.views else VIEWS
        render(a.render, a.prefix, P.height, views=views)


if __name__ == "__main__":
    main()
