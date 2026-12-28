"""和風メイドの頭専用の髪。幅があって先だけ細い房を、案内線ごとに少数ずつ置いて作る。

wamaid_purple.py が使う部品 (ファイル名が _ で始まるので頭の一覧には出ない)。
座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。共通の hair_style.py は変えずに部品だけ使う。
"""
import math
import random

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


# {
#   "責務": { "cut": "点の列を根元から指定の割合の長さで切る" },
#   "処理": ["同じ点数のまま、区間の中を線形に取り直す"],
#   "引数": { "pts": "点の列", "keep": "残す長さの割合 (0〜1)" },
#   "戻り値": { "pts": "切った点の列" }
# }
def cut(pts, keep):
    n = len(pts) - 1
    out = []
    for j in range(n + 1):
        t = j / n * keep * n
        k = min(int(t), n - 1)
        out.append(pts[k].lerp(pts[k + 1], t - k))
    return out


# {
#   "責務": { "strand": "束の中の1本の通る点を作る" },
#   "処理": ["中ほどで案内線から膨らませ、毛先はまとめる", "束の横ずれ (shift)、束でそろったうねりと外はねを足す", "長さを切る"],
#   "引数": { "guide": "案内線の点", "rnd": "乱数", "g": "束の設定", "rank": "束の中の位置 (-1〜1)", "phase": "束で共通のうねりの位相" },
#   "戻り値": { "pts": "通る点" }
# }
def strand(guide, rnd, g, rank, phase):
    sx, sy, sz = g["spread"]
    side = math.copysign(1.0, guide[-1].x)
    off = Vector((side * g.get("shift", 0.0) + sx * (rank + rnd.uniform(-0.1, 0.1)), sy * rnd.uniform(-0.5, 0.5), sz * rnd.uniform(-0.5, 0.5)))
    own = phase + rnd.uniform(-0.15, 0.15)
    flick = g.get("flick", 0.0) * rnd.uniform(0.3, 1.0)
    pts = []
    for j, p in enumerate(guide):
        t = j / (len(guide) - 1)
        wave = g.get("wave", 0.0) * math.sin(own + t * 6.0) * min(1.0, t * 2.0)
        # 根元もわずかに離して面の重なりを防ぎ、毛先は少し寄せて房のまとまりを出す
        open_ = 0.12 + 0.88 * math.sin(min(t, 0.75) / 0.75 * math.pi / 2) - 0.3 * max(0.0, t - 0.75) / 0.25
        pts.append(p + off * open_ + Vector((wave + side * flick * t ** 3, 0, 0.6 * flick * t ** 4)))
    return cut(pts, 1.0 - rnd.uniform(0, g.get("ragged", 0.18)) * (0.4 + 0.6 * abs(rank)))


# {
#   "責務": { "tuft": "案内線のまわりに幅のある房を少数まとめて置く" },
#   "処理": ["うねりの位相を決める (指定が無ければ乱数)", "中央を太く外側を細くして、1本ずつ通る点を作る", "先だけ細くなる房として足す"],
#   "引数": { "locks": "hair_style.Locks", "name": "束の名前", "guide": "案内線の点 (世界座標)", "g": "束の設定", "out": "房の表の向きを返す関数" },
#   "戻り値": []
# }
def tuft(locks, name, guide, g, out):
    import hair_style as HS
    rnd = random.Random(name)
    n = g["count"]
    phase = g.get("phase", rnd.uniform(0, 6.3))
    for i in range(n):
        rank = i / (n - 1) * 2 - 1 if n > 1 else 0.0
        width = g["w"] * (1.0 - 0.35 * abs(rank)) * rnd.uniform(0.85, 1.12)
        locks.add("%s_%d" % (name, i), strand(guide, rnd, g, rank, phase), width, g["th"], out,
                  HS.prof(0.45, 0.32, g.get("tip", 3.2)), 9, cup=g.get("cup", 0.16))


# {
#   "責務": { "add_bangs": "前髪を、太めの房と寄り添う細い毛の組で作る" },
#   "処理": ["額の前を通る点を作る", "幅のある房を足し、数本にだけ毛先が少し離れる細い毛を添える"],
#   "引数": { "b": "hair_style.Builder", "locks": "hair_style.Locks", "bangs": "(名前, 根元 x, 点, 幅, 浮き) の列" },
#   "戻り値": []
# }
def add_bangs(b, locks, bangs):
    import hair_style as HS
    for i, (name, rx, pts, w, lift) in enumerate(bangs):
        root = b.front(rx, 0.188, -0.008)
        ctrl = [root] + [b.front(x, z, lift) for x, z in pts]
        locks.add(name, ctrl, w, 0.0050, b.facing, HS.prof(0.4, 0.45, 2.2), cup=0.2)
        if i % 3 != 1:
            continue
        # 細い毛は左右交互にずらし、毛先だけ房から離す
        side = 0.008 if i % 2 else -0.008
        thin = [root] + [b.front(x + side * (j + 1) / len(pts), z - 0.004, lift + 0.0016)
                         for j, (x, z) in enumerate(pts)]
        locks.add(name + "_thin", thin, w * 0.24, 0.0022, b.facing, HS.prof(0.4, 0.4, 1.2))


# {
#   "責務": { "add_cross": "額の上で交差する細い毛を作る" },
#   "処理": ["根元を生え際に置いて、斜めに横切る細い房を足す"],
#   "引数": { "b": "hair_style.Builder", "locks": "hair_style.Locks", "cross": "(名前, 根元 x, 点, 幅, 浮き) の列" },
#   "戻り値": []
# }
def add_cross(b, locks, cross):
    import hair_style as HS
    for name, rx, pts, w, lift in cross:
        ctrl = [b.front(rx, 0.182, -0.004)] + [b.front(x, z, lift) for x, z in pts]
        locks.add(name, ctrl, w, 0.0028, b.facing, HS.prof(0.3, 0.45, 1.5), cup=0.15)


# {
#   "責務": { "add_face_locks": "顔の横から胸へ垂れる細い房の束を作る" },
#   "処理": ["案内線を頭からの位置にする", "胸の前の点は体より手前に出す", "束を足す"],
#   "引数": { "b": "hair_style.Builder", "locks": "hair_style.Locks", "groups": "束の設定の列" },
#   "戻り値": []
# }
def add_face_locks(b, locks, groups):
    for g in groups:
        for s in g["sides"]:
            guide = [b.clear_front(s * x, y, z, g.get("gap", 0.03)) if z < -0.05 else b.P(s * x, y, z)
                     for x, y, z in g["guide"]]
            tuft(locks, "%s%+d" % (g["name"], s), guide, g,
                 lambda p, t, s=s: Vector((s * 0.55, 1, 0.1)))


# {
#   "責務": { "add_back": "背中へ流れる髪を、下敷きの平たい房と細い房の束で作る" },
#   "処理": ["案内線ごとに頭の後ろの根元を足す", "左右へ写し、隣どうしでうねりがそろうように位相を決めて束を足す"],
#   "引数": { "b": "hair_style.Builder", "spec": "layers (束の設定) と guides を持つ設定" },
#   "戻り値": []
# }
def add_back(b, spec):
    for i, pts in enumerate(spec["guides"]):
        for s in (1, -1):
            x0 = s * pts[0][0]
            guide = [b.P(x0 * 0.4, b.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                     b.P(x0, b.dome_y(x0, 0.085, -1, 0.008), 0.085)]
            # 左右を少しずらして鏡写しに見えないようにする
            guide += [b.P(s * x, y, z + (0.02 if s < 0 else 0)) for x, y, z in pts]
            for k, layer in enumerate(spec["layers"]):
                lifted = guide[:2] + [p + Vector((0, -layer["back"], 0)) for p in guide[2:]]
                wavy = dict(layer, phase=layer.get("phase", 0.0) + i * 0.6 + (s < 0) * 0.8)
                tuft(b.B, "back%d%d%+d" % (i, k, s), lifted, wavy, lambda p, t: Vector((p.x * 2, -1, 0.15)))


# {
#   "責務": { "add_tails": "お団子の下から外へ流れる細い毛束を作る" },
#   "処理": ["案内線をお団子の位置からの相対で左右に写す", "束を足す"],
#   "引数": { "b": "hair_style.Builder", "spec": "束の設定の列", "origin": "右側のお団子の中心" },
#   "戻り値": []
# }
def add_tails(b, spec, origin):
    for i, g in enumerate(spec):
        for s in (1, -1):
            guide = [Vector((s * (origin.x + x), origin.y + y, origin.z + z)) for x, y, z in g["guide"]]
            tuft(b.B, "tail%d%+d" % (i, s), guide, g, lambda p, t, s=s: Vector((s * 0.3, 1, 0.2)))


# {
#   "責務": { "bun_core": "お団子の芯になる球を髪のメッシュに足す" },
#   "処理": ["緯度経度で頂点を並べる", "面を張って房の入れ物に足す"],
#   "引数": { "locks": "hair_style.Locks", "center": "中心", "r": "半径", "name": "名前" },
#   "戻り値": []
# }
def bun_core(locks, center, r, name):
    nu, nv, base = 20, 12, len(locks.verts)
    for j in range(nv + 1):
        el = math.pi * (j / nv - 0.5)
        for i in range(nu):
            az = 2 * math.pi * i / nu
            p = center + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * r
            locks.verts.append(p)
            locks.uvs.append(locks.uv_at(p, 1, 0.8 * math.sin(az * 3 + el * 4)))
    for j in range(nv):
        for i in range(nu):
            a, c = base + j * nu + i, base + j * nu + (i + 1) % nu
            locks.faces.append((a, c, c + nu, a + nu))
    locks.groups.append((name, base, len(locks.verts)))


# {
#   "責務": { "bun_coils": "お団子に渦を巻く細い房を足す" },
#   "処理": ["外向きの軸を少しずつ変えながら、高さを変えて回る点を作る", "球の表面に沿う房を追加する"],
#   "引数": { "locks": "hair_style.Locks", "center": "中心", "axis": "渦の軸", "spec": "お団子の設定", "name": "名前" },
#   "戻り値": []
# }
def bun_coils(locks, center, axis, spec, name):
    import hair_style as HS
    rnd = random.Random(name)
    n = spec["coils"]
    for i in range(n):
        # 房ごとに軸を揺らす
        tilted = (axis + Vector((rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3)))).normalized()
        u = tilted.orthogonal().normalized()
        v = tilted.cross(u)
        lat = -0.7 + 2.0 * i / n
        start = i * 2.4
        ctrl = []
        for k in range(9):
            a = start + k * 0.62
            # 一周の間に緯度を少し上げて、らせんに見せる
            e = lat + 0.035 * k
            ctrl.append(center + (tilted * math.sin(e) + (u * math.cos(a) + v * math.sin(a)) * math.cos(e))
                        * spec["radius"] * (1.0 + 0.02 * (i % 3)))
        locks.add("%s_coil%d" % (name, i), ctrl, spec["coil_w"], spec["coil_th"],
                  lambda p, t: (p - center).normalized(), HS.prof(0.2, 0.45, 1.6), 6, cup=0.25)


# {
#   "責務": { "add_buns": "左右のお団子と、はみ出る短い毛先を作る" },
#   "処理": ["芯と渦を作る", "根元から跳ねる短い毛を足す"],
#   "引数": { "locks": "hair_style.Locks", "right": "右側の中心", "spec": "お団子の設定" },
#   "戻り値": []
# }
def add_buns(locks, right, spec):
    for s in (1, -1):
        center = Vector((s * right.x, right.y, right.z))
        bun_core(locks, center, spec["radius"] * 0.93, "bun%+d" % s)
        bun_coils(locks, center, Vector((s * 0.6, 0.55, 0.5)).normalized(), spec, "bun%+d" % s)
        for i, g in enumerate(spec["wisps"]):
            guide = [center + Vector((s * x, y, z)) for x, y, z in g["guide"]]
            tuft(locks, "wisp%d%+d" % (i, s), guide, g, lambda p, t, s=s: Vector((s * 0.3, 1, 0.2)))


# {
#   "責務": { "cloth_tree": "ポーズ後の服の面の当たり判定を作る" },
#   "処理": ["part 属性を持つメッシュの評価後の頂点と面を集める"],
#   "引数": {},
#   "戻り値": { "tree": "BVH 木" }
# }
def cloth_tree():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    verts, faces = [], []
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or "part" not in o:
            continue
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        base = len(verts)
        verts += [ev.matrix_world @ v.co for v in me.vertices]
        faces += [[base + i for i in p.vertices] for p in me.polygons]
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, faces)


# {
#   "責務": { "needed_push": "断面の輪が服より手前に出るのに足りない奥行きを返す" },
#   "処理": ["各頂点の正面から服へ光線を当てる", "不足の最大を取る"],
#   "引数": { "tree": "服の当たり判定", "points": "輪の頂点 (世界座標)", "gap": "浮かせる距離" },
#   "戻り値": { "push": "前へ出す量" }
# }
def needed_push(tree, points, gap):
    push = 0.0
    for p in points:
        hit = tree.ray_cast(Vector((p.x, 0.8, p.z)), Vector((0, -1, 0)))[0]
        # 背中側の面は対象にしない
        if hit is not None and hit.y > 0.0:
            push = max(push, hit.y + gap - p.y)
    return push


# {
#   "責務": { "lay_on_clothes": "胸に垂れる房が服へ沈んで切れ端にならないように前へ出す" },
#   "処理": ["房の輪ごとに不足の奥行きを測る", "房の中でならす", "頭の骨の姿勢を打ち消した座標で動かす"],
#   "引数": { "arm": "Armature", "ob": "顔の横の髪", "ring": "房の断面の頂点数" },
#   "戻り値": []
# }
def lay_on_clothes(arm, ob, ring):
    bone = arm.data.bones["J_Bip_C_Head"]
    mw = arm.matrix_world
    # 基本姿勢の座標から、ポーズ後の世界座標への変換
    pose = mw @ arm.pose.bones[bone.name].matrix @ bone.matrix_local.inverted() @ mw.inverted()
    back = pose.inverted()
    tree = cloth_tree()
    verts = ob.data.vertices
    for group in ob.vertex_groups:
        ids = [v.index for v in verts if any(g.group == group.index for g in v.groups)
               and group.name.startswith("lock_")]
        rings = [ids[i:i + ring] for i in range(0, len(ids), ring)]
        world = [[pose @ verts[i].co for i in r] for r in rings]
        push = [needed_push(tree, w, 0.006) for w in world]
        for _ in range(6):
            soft = [(push[max(i - 1, 0)] + push[i] + push[min(i + 1, len(push) - 1)]) / 3 for i in range(len(push))]
            push = [max(a, b) for a, b in zip(push, soft)]
        for r, w, d in zip(rings, world, push):
            for i, p in zip(r, w):
                verts[i].co = back @ (p + Vector((0, d, 0)))
    ob.data.update()
