# プリセット衣装の手直しで使う共通の部品 (段の重なりの整え、ギャザー布、素足の肌)。
# ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】プリセット衣装の手直し部品
#   段の重なりを整える … tuck_tiers (中で tuck_inside)、named (対象の部品を集める)
#   ギャザー布         … gather_cloth
#   素足にする         … bare_legs → bare_leg (片脚ずつ)、材質は bare_skin_material
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import outfit_templates as T
import _presetA_parts as P


# ===== 段の重なりを整える =====

# {
#   "責務": {"tuck_inside": "下の段の布が上の段の外へ出る所を内側へ入れる"},
#   "処理": ["上の段の当たり判定を作る", "胴の軸から見て外へ出ている頂点を内へ寄せる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lower": "下の段のオブジェクトの列", "upper": "上の段のオブジェクトの列", "gap": "上の段との間隔 (m)"},
#   "戻り値": []
# }
def tuck_inside(f, lower, upper, gap=0.0022):
    # 上の段の当たり判定を作る
    tree = P.tree_of(upper)
    for ob in lower:
        for v in ob.data.vertices:
            # 頂点を 1 つずつ、体の中心軸から外向きに調べる
            c = Vector((0, f.cy, v.co.z))
            d = v.co - c
            if d.length < 1e-6:
                continue
            # 上の段より外へ出ていたら、gap だけ内側へ戻す
            r = f._ray(tree, c, d.normalized(), 0.6)
            if r and d.length > r - gap:
                v.co = c + d.normalized() * (r - gap)
        ob.data.update()


# {
#   "責務": {"tuck_tiers": "重ねた段を上から順に内外の順にそろえる"},
#   "処理": ["上の段までの布をまとめる", "次の段をその内側へ入れる"],
#   "引数": {"f": "Fit", "layers": "外側から内側へ並べた段ごとのオブジェクトの列"},
#   "戻り値": []
# }
def tuck_tiers(f, layers):
    # layers は上の段から順。整え終えた段を outer に足し、次の段はそれ全部の内側に入れる
    outer = list(layers[0])
    for objs in layers[1:]:
        tuck_inside(f, objs, outer)
        outer += objs


# {
#   "責務": {"named": "名前の先頭が一致する衣装の部品を集める"},
#   "処理": ["接頭辞を除いた名前を調べる"],
#   "引数": {"f": "Fit", "names": "部品名の先頭の列"},
#   "戻り値": {"objs": "オブジェクトの列"}
# }
def named(f, *names):
    # 衣装名の接頭辞を付けて、名前の先頭を比べる
    heads = tuple("%s_%s" % (f.prefix, n) for n in names)
    return [o for o in f.coll.objects if o.name.startswith(heads)]


# ===== ギャザー布 =====

# {
#   "責務": {"gather_cloth": "腰のギャザーから裾へ太くなる影を描いた布を作る"},
#   "処理": ["ひだの波形から谷の位置を求める", "腰では細く下ほど太い影を画像にする", "トゥーン材質にする"],
#   "引数": {"f": "Fit", "rgb": "布の色", "waves": "ひだの数"},
#   "戻り値": {"m": "材質"}
# }
def gather_cloth(f, rgb, waves):
    # 同じ色と波数の材質がもうあれば使い回す
    name = "%s_gather_%02x%02x%02x_%d" % (f.prefix, *rgb, waves)
    m = bpy.data.materials.get(name)
    if m:
        return m
    # 横方向の座標と、大きいひだ・細かいしわの波を作る
    W, H = 1024, 256
    u = (np.arange(W) + 0.5) / W
    wave = np.array([P.fold_wave(x, waves) for x in u])
    small = np.sin(2 * math.pi * u * waves * 3)
    # 縦方向の座標
    t = ((np.arange(H) + 0.5) / H)[:, None]                 # 0 が腰、1 が裾
    # 濃い影は下へ行くほど広がり、細いしわは下へ行くと消える
    deep = np.clip((-1.25 + 0.75 * np.clip(t * 1.6, 0, 1) - wave[None, :]) / 0.08 + 0.5, 0, 1)
    fine = np.clip((-0.20 - small[None, :] - 11.0 * t) / 0.10 + 0.5, 0, 1)    # 先が尖って消える
    # 地の色と影の色を混ぜて画像にする
    dark = 0.7 * np.maximum(deep, fine)[..., None]
    a = np.ones((H, W, 4), np.float32)
    a[..., :3] = np.array(rgb, np.float32) / 255 * (1 - dark) + np.array(T.shade_of(rgb), np.float32) / 255 * dark
    img = f.V.new_img(name, a[::-1])          # 画像は上の行が裾 (UV の上端) になる
    m = f.V.toon(name, img, shadow=(0.76, 0.69, 0.86), lit_range=(-0.02, 0.22))
    T.soft_steps(m)
    return m


# ===== 素足の肌 =====

# {
#   "責務": {"bare_skin_material": "長い靴下の絵を消した肌の材質を作る"},
#   "処理": ["体の肌の絵を読む", "靴下を肌の色に塗り戻す", "トゥーン材質にする"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"m": "材質 (肌が無ければ None)"}
# }
def bare_skin_material(f):
    # この中で import する (ファイル読み込み時には使わないため)
    import chara_preset_base as base
    # 体の材質から、体の肌 (輪郭線用は除く) を探す。無ければ None
    skin = [m for m in f.body.data.materials if "Body" in m.name and "SKIN" in m.name and m.name[-5:] != "_line"]
    if not skin:
        return None
    # 元の肌の画像を bare 用に塗り直して、新しい材質にする
    name = f.prefix + "_bare_skin"
    img = f.V.new_img(name, base.paint_bare_legs(f.V.get_px(f.V.tex_of(skin[0]))))
    return f.V.toon(name, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4))


# {
#   "責務": {"bare_leg": "片脚の肌を複製して素足の肌を重ねる"},
#   "処理": ["体を複製して片脚の肌だけ残す", "上端より上を消す", "わずかに膨らませる"],
#   "引数": {"f": "Fit", "s": "左右 (1 は右)", "top": "上端の高さ (この体の m)", "m": "肌の材質"},
#   "戻り値": []
# }
def bare_leg(f, s, top, m):
    # 体を丸ごと複製して、衣装の集まりに入れる
    side = "R" if s > 0 else "L"
    ob = f.body.copy()
    ob.data = f.body.data.copy()
    ob.name = "%s_bareleg_%s" % (f.prefix, side)
    f.coll.objects.link(ob)
    # 骨で動くための設定だけ残し、他の加工は外す
    for mod in list(ob.modifiers):
        if mod.type != "ARMATURE":
            ob.modifiers.remove(mod)
    # 肌の材質の番号を控える
    skin = {i for i, x in enumerate(ob.data.materials) if "SKIN" in x.name and "Body" in x.name
            and x.name[-5:] != "_line"}
    # 肌でない面、反対の脚、top より上、脚から外れた面 (腕など) を消す
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin
                                                or x.calc_center_median().x * s < 0
                                                or x.calc_center_median().z > top
                                                or abs(x.calc_center_median().x) > 3.2 * f.leg_x[0]])
    # どの面にも使われない頂点も消す
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    # 元の体と重ならないように、少しだけ外へ膨らませる
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * 0.0005
    # 材質を 1 つにまとめて書き戻す
    for x in bm.faces:
        x.material_index = 0
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.materials.clear()
    ob.data.materials.append(m)
    # 靴下の部品として扱えるようにする
    ob["part"] = "socks_" + side


# {
#   "責務": {"bare_legs": "両脚を素足にする"},
#   "処理": ["肌の材質を作る", "左右の脚に重ねる"],
#   "引数": {"f": "Fit", "top_z": "上端の高さ (基準の体の m)"},
#   "戻り値": []
# }
def bare_legs(f, top_z):
    # 材質が作れたときだけ、右と左の脚を作る
    m = bare_skin_material(f)
    if m:
        for s in (1, -1):
            bare_leg(f, s, f.z(top_z), m)
