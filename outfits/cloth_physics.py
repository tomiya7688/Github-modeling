# 服を物理計算で体に引っかけるための試作。
# 体に衝突 (Collision)、服の引っかかる所に固定の頂点グループ、服に布 (Cloth) を設定する。
"""服を物理計算で体に引っかける (試作)。数値は隣の cloth_physics.json。

    import cloth_physics as cp
    coll = bpy.data.collections["outfit_mini_pleats"]
    cp.setup_outfit(arm, bpy.data.objects["Body"], coll)   # レスト姿勢で 1 回だけ呼ぶ
    # このあとフレーム 1 から順に進めると布が計算される

- スカート: 本体と裾の段から粗い筒 (計算用の代理メッシュ) を作り、筒だけを布にする。
  見えている部品は Surface Deform で筒に追従する。ウエストを固定する。
- 上着: 身頃の写し (代理メッシュ) を布にし、見えている身頃は追従させる。肩・襟・袖付けを固定する。
  袖と襟は骨の追従のまま。
- 下着や靴下など体に密着する服には何もしない (骨の追従のまま)。
- 順番はアーマチュアが先、布が後。固定した頂点だけが骨に付いて動く。
- 体型調整 (vr_body) の後に呼ぶこと。呼んだ後の体型変更には追従しない。
"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

# 体型調整用の目印の頂点グループ (骨ではないので重みの写しから外す)
HANG = "outfit_Skirt_hang"
# 固定する頂点グループの名前
PIN = "cloth_pin"
# 衝突専用に作る体の写しの名前
COLLIDER = "cloth_collider"


# {
#   "責務": {"load_config": "物理計算の数値を読み込む"},
#   "処理": ["隣の cloth_physics.json を読む"],
#   "引数": {},
#   "戻り値": {"config": "日本語キーの設定の辞書"}
# }
def load_config():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloth_physics.json")
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


# ---------------------------------------------------------------- 体の衝突
# {
#   "責務": {"add_body_collision": "体の写しを作って衝突物にする"},
#   "処理": ["作成済みなら返す", "体を複製してアーマチュア以外の加工を外す", "描画から隠して Collision を付ける"],
#   "引数": {"body": "体のメッシュ", "config": "設定の辞書"},
#   "戻り値": {"collider": "衝突専用のオブジェクト"},
#   "補足": ["本体の体は変えない。本体には素肌を隠す Mask と輪郭線の Solidify があり、衝突の形に使えないため"]
# }
def add_body_collision(body, config):
    collider = bpy.data.objects.get(COLLIDER)
    if collider:
        return collider
    # 形と重みは本体と共有し、モディファイアだけを別に持つ
    collider = body.copy()
    collider.name = COLLIDER
    bpy.context.scene.collection.objects.link(collider)
    # 隠した肌にも布が当たるように、骨の追従以外は全部外す
    for mod in list(collider.modifiers):
        if mod.type != "ARMATURE":
            collider.modifiers.remove(mod)
    collider.modifiers.new("collision", "COLLISION")
    # 描画には出さない (素肌の写しなので必ず隠す)
    collider.hide_render = True
    collider.display_type = "WIRE"
    # 衝突の距離と摩擦
    values = config["体の衝突"]
    collider.collision.thickness_outer = values["衝突距離_体"]
    collider.collision.thickness_inner = values["内側の衝突距離"]
    collider.collision.cloth_friction = values["摩擦"]
    collider.collision.damping = values["ダンピング"]
    return collider


# {
#   "責務": {"_body_tree": "体の表面との距離を測る木を作る"},
#   "処理": ["体の頂点と面をワールド座標で集める"],
#   "引数": {"collider": "衝突専用のオブジェクト"},
#   "戻り値": {"tree": "BVH の木"}
# }
def _body_tree(collider):
    mat = collider.matrix_world
    verts = [mat @ v.co for v in collider.data.vertices]
    return BVHTree.FromPolygons(verts, [list(p.vertices) for p in collider.data.polygons])


# 体に近い点を外へ出す時に肌を探す範囲 (m)。これより遠い点は内外の判定を信用せず動かさない
SEARCH = 0.008


# {
#   "責務": {"_keep_gap": "衝突距離より体に近い点を外へ出す"},
#   "処理": ["一番近い肌を探す", "内側か近すぎる点を最小すき間の位置へ動かす"],
#   "引数": {"tree": "体の BVH の木", "point": "ワールド座標の点", "gap": "最小すき間 (m)"},
#   "戻り値": {"point": "すき間を確保した点"},
#   "補足": ["最初から衝突距離の内側にあると、布が弾かれて暴れるため", "体は穴の開いた面なので、遠い点を内側と誤判定して大きく飛ばさないように探す範囲を絞る"]
# }
def _keep_gap(tree, point, gap):
    loc, normal, _, dist = tree.find_nearest(point, SEARCH)
    if loc is None:
        return point
    inside = (point - loc).dot(normal) < 0
    if not inside and dist >= gap:
        return point
    # 内側の点は肌の法線の向きへ、外側の点は今の向きのまま離す
    out = normal if inside or dist < 1e-6 else (point - loc).normalized()
    return loc + out * gap


# ---------------------------------------------------------------- 共通の部品
# {
#   "責務": {"_add_pin": "固定の頂点グループを作る"},
#   "処理": ["頂点ごとの重みを書き込む"],
#   "引数": {"obj": "布にするメッシュ", "weight": "頂点番号から 0〜1 を返す関数"},
#   "戻り値": []
# }
def _add_pin(obj, weight):
    old = obj.vertex_groups.get(PIN)
    if old:
        obj.vertex_groups.remove(old)
    group = obj.vertex_groups.new(name=PIN)
    for v in obj.data.vertices:
        w = weight(v.index)
        if w > 0.001:
            group.add([v.index], min(w, 1.0), "REPLACE")


# {
#   "責務": {"_add_cloth": "布の物理計算を付ける"},
#   "処理": ["アーマチュアの直後に Cloth を置く", "硬さと固定を設定する", "衝突を設定する"],
#   "引数": {"obj": "布にするメッシュ", "part": "部位ごとの設定", "common": "共通の設定"},
#   "戻り値": {"mod": "Cloth モディファイア"}
# }
def _add_cloth(obj, part, common):
    mod = obj.modifiers.new("cloth", "CLOTH")
    # 骨の追従を先、布を後にする (輪郭線の Solidify は布の後)
    index = next((i for i, m in enumerate(obj.modifiers) if m.type == "ARMATURE"), -1)
    obj.modifiers.move(obj.modifiers.find(mod.name), index + 1)
    s = mod.settings
    s.quality, s.mass, s.air_damping = common["シミュレーション品質"], part["質量"], common["空気抵抗"]
    # 布の硬さ
    s.tension_stiffness, s.compression_stiffness = part["引っ張り剛性"], part["圧縮剛性"]
    s.shear_stiffness, s.bending_stiffness = part["せん断剛性"], part["曲げ剛性"]
    # 引っかかる所は固定して、骨の動きに付いて行かせる
    s.vertex_group_mass, s.pin_stiffness = PIN, part["固定の強さ"]
    c = mod.collision_settings
    c.use_collision, c.distance_min = True, common["衝突距離_布"]
    c.collision_quality = common["衝突の品質"]
    c.use_self_collision = part["自己衝突"]
    return mod


# {
#   "責務": {"_follow": "見えている部品を布の動きに追従させる"},
#   "処理": ["骨の追従を外す", "Surface Deform を先頭に置く", "今の形で結び付ける"],
#   "引数": {"obj": "追従させる部品", "target": "布を計算するメッシュ"},
#   "戻り値": {"bound": "結び付けに成功したら True"},
#   "補足": ["失敗した部品は骨の追従に戻す"]
# }
def _follow(obj, target):
    arms = [m for m in obj.modifiers if m.type == "ARMATURE"]
    armature = arms[0].object if arms else None
    for m in arms:
        obj.modifiers.remove(m)
    mod = obj.modifiers.new("cloth_follow", "SURFACE_DEFORM")
    obj.modifiers.move(obj.modifiers.find(mod.name), 0)
    mod.target = target
    # 結び付けは操作 (operator) でしか行えない
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.surfacedeform_bind(modifier=mod.name)
    if mod.is_bound:
        return True
    obj.modifiers.remove(mod)
    if armature:
        back = obj.modifiers.new("arm", "ARMATURE")
        back.object = armature
        obj.modifiers.move(obj.modifiers.find(back.name), 0)
    return False


# ---------------------------------------------------------------- スカート
# {
#   "責務": {"_skirt_profile": "スカートの高さと角度ごとの半径を測る"},
#   "処理": ["前後の中心を決める", "中心軸から外へ光線を飛ばす", "当たらない所は同じ段の近くの値で埋める"],
#   "引数": {"sources": "形を写し取るスカートの部品", "part": "スカートの設定"},
#   "戻り値": {"rings": "段ごとの点 (ワールド座標) の列", "axis_y": "中心軸の前後位置"}
# }
def _skirt_profile(sources, part):
    verts, polys = [], []
    for obj in sources:
        base = len(verts)
        verts += [obj.matrix_world @ v.co for v in obj.data.vertices]
        polys += [[base + i for i in p.vertices] for p in obj.data.polygons]
    tree = BVHTree.FromPolygons(verts, polys)
    top, bottom = max(v.z for v in verts), min(v.z for v in verts)
    axis_y = (max(v.y for v in verts) + min(v.y for v in verts)) / 2
    rows = max(8, round((top - bottom) / part["段の間隔"])) + 1
    segments = part["周の分割数"]
    rings = []
    for j in range(rows):
        z = top + (bottom - top) * j / (rows - 1)
        # 端の段はひだの凹凸で光線が外れるので、測る高さだけ少し内側へ寄せる
        probe = min(max(z, bottom + 0.012), top - 0.003)
        radii = []
        for i in range(segments):
            th = 2 * math.pi * i / segments
            direction = Vector((math.cos(th), math.sin(th), 0))
            hit = tree.ray_cast(Vector((0, axis_y, probe)), direction)
            radii.append(hit[3] if hit[0] is not None else None)
        # 当たらなかった角度は、いちばん近い角度の値を使う
        for i in range(segments):
            if radii[i] is None:
                radii[i] = next((radii[(i + s * k) % segments] for k in range(1, segments)
                                 for s in (1, -1) if radii[(i + s * k) % segments] is not None), 0.12)
        radii = _smooth_ring(radii, part["ひだの奥に合わせる幅"])
        rings.append([Vector((r * math.cos(2 * math.pi * i / segments),
                              axis_y + r * math.sin(2 * math.pi * i / segments), z))
                      for i, r in enumerate(radii)])
    return rings, axis_y


# {
#   "責務": {"_smooth_ring": "ひだの段差をならして 1 周分の半径を滑らかにする"},
#   "処理": ["指定の幅だけ近くの角度の最小値を取ってひだの奥へ寄せる", "平均して角を丸める"],
#   "引数": {"radii": "角度順の半径の列", "reach": "最小値を取る左右の角度の数 (0 なら平均だけ)"},
#   "戻り値": {"smoothed": "ならした半径の列"},
#   "補足": ["幅を広げるほど体への食い込みは減るが、見えている面が筒から遠くなって波打ちが乱れる"]
# }
def _smooth_ring(radii, reach):
    n = len(radii)
    low = [min(radii[(i + k) % n] for k in range(-reach, reach + 1)) for i in range(n)]
    return [sum(low[(i + k) % n] for k in range(-2, 3)) / 5 for i in range(n)]


# {
#   "責務": {"_skirt_cage": "スカートの計算用の筒を作る"},
#   "処理": ["段の点を体から最小すき間だけ離す", "輪をつないで三角形の面にする", "描画から隠す"],
#   "引数": {"name": "元のスカートの名前", "rings": "段ごとの点の列", "tree": "体の BVH の木", "gap": "最小すき間 (m)"},
#   "戻り値": {"cage": "筒のオブジェクト"}
# }
def _skirt_cage(name, rings, tree, gap):
    n = len(rings[0])
    verts = [_keep_gap(tree, p, gap) for ring in rings for p in ring]
    # 四角形は段の差で凹むことがあるので、三角形 2 枚に分ける
    faces = []
    for r in range(len(rings) - 1):
        for i in range(n):
            a, b = r * n + i, r * n + (i + 1) % n
            faces += [(a, a + n, b + n), (a, b + n, b)]
    mesh = bpy.data.meshes.new(name + "_cage")
    mesh.from_pydata(verts, [], faces)
    cage = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(cage)
    cage.hide_render, cage.display_type = True, "WIRE"
    return cage


# {
#   "責務": {"_copy_weights": "元の服の骨の重みを筒へ写して骨に付ける"},
#   "処理": ["筒の頂点ごとに一番近い元の頂点を探す", "骨の重みを写す", "アーマチュアを付ける"],
#   "引数": {"cage": "筒のオブジェクト", "source": "元のスカート", "arm": "体の骨 (アーマチュア)"},
#   "戻り値": []
# }
def _copy_weights(cage, source, arm):
    kd = KDTree(len(source.data.vertices))
    for v in source.data.vertices:
        kd.insert(source.matrix_world @ v.co, v.index)
    kd.balance()
    names = [g.name for g in source.vertex_groups]
    groups = {}
    for v in cage.data.vertices:
        nearest = source.data.vertices[kd.find(v.co)[1]]
        for g in nearest.groups:
            # 骨の名前の頂点グループだけを写す
            name = names[g.group]
            if name == HANG or name not in arm.data.bones:
                continue
            if name not in groups:
                groups[name] = cage.vertex_groups.new(name=name)
            groups[name].add([v.index], g.weight, "REPLACE")
    cage.modifiers.new("arm", "ARMATURE").object = arm


# {
#   "責務": {"_pin_waist": "ウエストを固定する"},
#   "処理": ["上端から決めた深さまで全固定にする", "その下は少しずつ固定を弱める"],
#   "引数": {"cage": "筒のオブジェクト", "part": "スカートの設定"},
#   "戻り値": []
# }
def _pin_waist(cage, part):
    top = max(v.co.z for v in cage.data.vertices)
    full, fade = part["全固定の深さ"], part["固定がなくなるまでの幅"]
    _add_pin(cage, lambda i: 1.0 - max(top - cage.data.vertices[i].co.z - full, 0.0) / fade)


# {
#   "責務": {"setup_skirt": "スカート 1 枚を物理計算で腰に引っかける"},
#   "処理": ["形を測って筒を作る", "骨に付ける", "ウエストを固定して布にする", "見えている部品を追従させる"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "skirt": "スカート本体 (部品 skirt)", "objects": "衣装の全オブジェクト", "collider": "衝突専用の体", "config": "設定の辞書"},
#   "戻り値": {"cage": "計算する筒", "followers": "追従する部品", "failed": "追従できなかった部品の名前"}
# }
def setup_skirt(arm, skirt, objects, collider, config):
    part, common = config["スカート"], config["共通"]
    # 本体の名前で始まる物 (帯、レースなど) と、裾の段・裾の線がこのスカートの部品
    parts = [skirt] + [o for o in objects if o != skirt and (o.name.startswith(skirt.name + "_")
             or o.get("part") in ("hem", "hemline"))]
    sources = [o for o in parts if o == skirt or o.name == skirt.name + "_tier"]
    rings, _ = _skirt_profile(sources, part)
    cage = _skirt_cage(skirt.name, rings, _body_tree(collider), common["服と体の最小すき間"])
    _copy_weights(cage, skirt, arm)
    _pin_waist(cage, part)
    _add_cloth(cage, part, common)
    # 結び付けは布が動く前 (今の形) で行う
    bpy.context.view_layer.update()
    failed = [o.name for o in parts if not _follow(o, cage)]
    _push_cage(cage, _body_tree(collider), common["服と体の最小すき間"])
    return cage, [o for o in parts if o.name not in failed], failed


# ---------------------------------------------------------------- 上着
# {
#   "責務": {"_pin_shoulders": "上着の肩・襟・袖付けを固定する"},
#   "処理": ["肩の骨の高さより上を固定する", "その下は少しずつ弱める", "袖と接する縁を固定する"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "top": "身頃", "sleeves": "袖のオブジェクト", "part": "上着の設定"},
#   "戻り値": []
# }
def _pin_shoulders(arm, top, sleeves, part):
    shoulder = (arm.matrix_world @ arm.data.bones["J_Bip_L_UpperArm"].head_local).z
    full, fade = part["肩の固定の深さ"], part["固定がなくなるまでの幅"]
    points = [o.matrix_world @ v.co for o in sleeves for v in o.data.vertices]
    kd = KDTree(max(len(points), 1))
    for i, p in enumerate(points):
        kd.insert(p, i)
    kd.balance()

    # {
    #   "責務": {"weight": "身頃の 1 頂点の固定の強さを返す"},
    #   "処理": ["袖に接していれば 1", "それ以外は高さで決める"],
    #   "引数": {"i": "頂点番号"},
    #   "戻り値": {"weight": "0〜1 (それより小さい値は固定なし)"}
    # }
    def weight(i):
        co = top.matrix_world @ top.data.vertices[i].co
        if points and kd.find(co)[2] < part["袖付けの固定距離"]:
            return 1.0
        return 1.0 - max(shoulder - full - co.z, 0.0) / fade

    _add_pin(top, weight)


# {
#   "責務": {"_triangulate": "計算用のメッシュの面を三角形に分ける"},
#   "処理": ["全部の面を三角形にする"],
#   "引数": {"mesh": "計算用のメッシュデータ"},
#   "戻り値": [],
#   "補足": ["凹んだ四角形があると Surface Deform が結び付けられないため"]
# }
def _triangulate(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()


# {
#   "責務": {"_top_cage": "身頃の写しを計算用のメッシュにする"},
#   "処理": ["身頃の形と重みを複製する", "三角形に分けて描画から隠す"],
#   "引数": {"top": "身頃"},
#   "戻り値": {"cage": "身頃の写し"},
#   "補足": ["見えている身頃の形は変えない。輪郭線の Solidify は付けない (追従の結び付け先の頂点数を保つため)"]
# }
def _top_cage(top):
    cage = top.copy()
    cage.data = top.data.copy()
    cage.name = top.name + "_cage"
    bpy.context.scene.collection.objects.link(cage)
    for mod in list(cage.modifiers):
        if mod.type != "ARMATURE":
            cage.modifiers.remove(mod)
    # 座る補正などの形のキーは布の計算と両立しないので外す
    if cage.data.shape_keys:
        cage.shape_key_clear()
    _triangulate(cage.data)
    cage.hide_render, cage.display_type = True, "WIRE"
    return cage


# {
#   "責務": {"_push_cage": "身頃の写しの体に近すぎる点を外へ出す"},
#   "処理": ["全頂点を最小すき間まで離す"],
#   "引数": {"cage": "身頃の写し", "tree": "体の BVH の木", "gap": "最小すき間 (m)"},
#   "戻り値": [],
#   "補足": ["部品を結び付けた後に呼ぶ。見えている身頃も一緒に外へ出るので、布が落ち着いても肌の内側に入らない"]
# }
def _push_cage(cage, tree, gap):
    for v in cage.data.vertices:
        v.co = _keep_gap(tree, v.co.copy(), gap)
    cage.data.update()


# {
#   "責務": {"_near_surface": "部品が身頃の表面に乗っているか調べる"},
#   "処理": ["全頂点の身頃までの距離を測る"],
#   "引数": {"obj": "調べる部品", "tree": "身頃の BVH の木 (ローカル座標)", "limit": "乗っているとみなす距離 (m)"},
#   "戻り値": {"near": "全頂点が距離内なら True"}
# }
def _near_surface(obj, tree, limit=0.025):
    return all(tree.find_nearest(v.co, limit)[0] is not None for v in obj.data.vertices)


# {
#   "責務": {"setup_top": "上着の身頃を物理計算で肩に引っかける"},
#   "処理": ["身頃の写しを作る", "肩と襟を固定して布にする", "身頃と前立てと裾の縁を追従させる", "写しを体の外へ出す"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "top": "身頃", "objects": "衣装の全オブジェクト", "collider": "衝突専用の体", "config": "設定の辞書"},
#   "戻り値": {"cage": "計算するメッシュ", "followers": "追従する部品", "failed": "追従できなかった部品の名前"}
# }
def setup_top(arm, top, objects, collider, config):
    part, common = config["上着"], config["共通"]
    cage = _top_cage(top)
    sleeves = [o for o in objects if o.get("part", "").startswith("sleeve")]
    _pin_shoulders(arm, cage, sleeves, part)
    _add_cloth(cage, part, common)
    bpy.context.view_layer.update()
    # 身頃の上に乗っている小物も追従させる (襟と袖は骨の追従のまま)
    surface = BVHTree.FromPolygons([v.co.copy() for v in top.data.vertices],
                                   [list(p.vertices) for p in top.data.polygons])
    riders = [o for o in objects if o != top and (o.name.endswith(("_placket", "_hem_edge"))
              or "button" in o.name) and _near_surface(o, surface)]
    parts = [top] + riders
    failed = [o.name for o in parts if not _follow(o, cage)]
    _push_cage(cage, _body_tree(collider), common["服と体の最小すき間"])
    return cage, [o for o in parts if o.name not in failed], failed


# ---------------------------------------------------------------- 衣装まとめて
# {
#   "責務": {"setup_outfit": "衣装のスカートと上着に物理計算を設定する"},
#   "処理": ["体に衝突を付ける", "スカートを腰に引っかける", "上着を肩に引っかける"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "body": "体のメッシュ", "collection": "衣装のコレクション", "skirt": "スカートを設定するか", "top": "上着を設定するか"},
#   "戻り値": {"results": "{部位: (計算するメッシュ, 追従する部品, 追従できなかった名前)}"},
#   "補足": ["レスト姿勢で 1 回だけ呼ぶ", "下着・靴下・靴・ズボンは骨の追従のまま"]
# }
def setup_outfit(arm, body, collection, skirt=True, top=True):
    config = load_config()
    collider = add_body_collision(body, config)
    objects = [o for o in collection.objects if o.type == "MESH"]
    results = {}
    if skirt:
        for o in [o for o in objects if o.get("part") == "skirt" and o.name.endswith("skirt")]:
            results["スカート"] = setup_skirt(arm, o, objects, collider, config)
    if top:
        for o in [o for o in objects if o.get("part") == "body" and o.name.endswith("top_body")]:
            results["上着"] = setup_top(arm, o, objects, collider, config)
    return results
