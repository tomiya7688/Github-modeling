# ポーズを付けた後の突き抜け直し: 袖を胴の服と腕の外へ出す形を、シェイプキーとして持たせる。
"""chara_wamaid.py がポーズの後に呼ぶ。部品は _wamaid_cloth.py と同じく衣装の一覧には出ない。"""
#
# 【このファイルの地図】ポーズ後の袖の突き抜け直し。呼び口は fit_sleeves。
#   fit_sleeves が呼ぶ順
#     1. torso_maps (中で posed_mesh、extent_map) … 胴の服の張り出しの表
#     2. arm_tree                                 … 腕と手の当たり判定
#     3. 袖ごとに slide_back → clear_point と spread を繰り返し → smooth_moves
#     4. add_pose_key (中で skin_matrices)        … シェイプキーにする
#     5. nearest_moves                            … ほかの袖の部品へ移動量を写す
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


# ===== ポーズ後の形を調べる =====

# {
#   "責務": {"posed_mesh": "ポーズを反映した頂点と面を返す"},
#   "処理": ["輪郭線の張り出しを一時的に止める", "評価したメッシュから写し取る", "止めた物を戻す"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": ["ワールド座標の頂点の列", "面の頂点番号の列"]
# }
def posed_mesh(ob):
    # 厚み付けは一時的に止めて、元の面だけを取る
    stopped = [m for m in ob.modifiers if m.type == "SOLIDIFY" and m.show_viewport]
    for m in stopped:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    verts = [ev.matrix_world @ v.co for v in me.vertices]
    polys = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    for m in stopped:
        m.show_viewport = True
    return verts, polys


# {
#   "責務": {"arm_tree": "ポーズ後の片腕と手の肌だけの当たり判定を作る"},
#   "処理": ["前腕と手の骨に付く頂点を選ぶ", "その面だけを木にする"],
#   "引数": {"body": "体"},
#   "戻り値": {"tree": "BVH 木"}
# }
def arm_tree(body):
    # 前腕から指までの骨の重みが半分を超える頂点
    names = {g.index: g.name for g in body.vertex_groups}
    keys = ("LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")
    ids = {v.index for v in body.data.vertices
           if sum(g.weight for g in v.groups if any(k in names[g.group] for k in keys)) > 0.5}
    # マスクを一時的に外して全体の形を取る
    mask = [m for m in body.modifiers if m.type == "MASK"]
    for m in mask:
        m.show_viewport = False
    verts, _ = posed_mesh(body)
    for m in mask:
        m.show_viewport = True
    return BVHTree.FromPolygons(verts, [list(p.vertices) for p in body.data.polygons if set(p.vertices) <= ids])


# {
#   "責務": {"extent_map": "胴の服がある方向へどこまで張り出すかの、なだらかな表を作る"},
#   "処理": ["1cm の升目ごとに一番外の値を取る", "周りの升目へ広げてから平均する"],
#   "引数": {"a": "升目の横の座標の配列", "z": "高さの配列", "value": "張り出しの配列"},
#   "戻り値": {"lookup": "(横, 高さ) から張り出しを返す関数。服が無い所は -9"}
# }
def extent_map(a, z, value):
    # 1cm 刻みの表を作り、各マスの最大値を入れる
    lo = np.array((-0.45, 0.55))
    grid = np.full((90, 85), -9.0)
    i = np.clip(((a - lo[0]) / 0.01).astype(int), 0, 89)
    j = np.clip(((z - lo[1]) / 0.01).astype(int), 0, 84)
    np.maximum.at(grid, (i, j), value)
    # 周りへ広げてから、ならす
    for _ in range(3):
        pad = np.pad(grid, 1, mode="edge")
        grid = np.max([pad[1 + di:91 + di, 1 + dj:86 + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1)], axis=0)
    for _ in range(3):
        pad = np.pad(grid, 1, mode="edge")
        soft = np.mean([pad[1 + di:91 + di, 1 + dj:86 + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1)], axis=0)
        grid = np.where(soft < -0.5, grid, soft)

    # {
    #   "責務": {"lookup": "指定位置の張り出しを返す"},
    #   "処理": ["升目を引く"],
    #   "引数": {"u": "横の座標", "h": "高さ"},
    #   "戻り値": {"value": "張り出し"}
    # }
    def lookup(u, h):
        ii, jj = int((u - lo[0]) / 0.01), int((h - lo[1]) / 0.01)
        return grid[ii, jj] if 0 <= ii < 90 and 0 <= jj < 85 else -9.0

    return lookup


# {
#   "責務": {"torso_maps": "胴の服の前と左右の張り出しの表を作る"},
#   "処理": ["ポーズ後の頂点を集める", "前・右・左の表を作る"],
#   "引数": {"obs": "胴の服のオブジェクトの列"},
#   "戻り値": {"maps": "front (x, z) と side[±1] (y, z) の表"}
# }
def torso_maps(obs):
    # 胴の服の頂点から、前の張り出しと左右の張り出しの表を作る
    pts = np.array([tuple(v) for ob in obs for v in posed_mesh(ob)[0]])
    pts = pts[(pts[:, 2] < 1.32) & (pts[:, 2] > 0.55)]
    front = extent_map(pts[:, 0], pts[:, 2], pts[:, 1])
    side = {}
    for s in (1, -1):
        half = pts[pts[:, 0] * s > 0]
        side[s] = extent_map(half[:, 1], half[:, 2], half[:, 0] * s)
    return front, side


# ===== 移動量の計算 =====

# {
#   "責務": {"clear_point": "袖の1点を胴の服と腕の外へ出した位置を返す"},
#   "処理": ["胴の服の張り出しの内側なら、左袖の前側は前へ、ほかは脇か前の近い方へ出す", "腕や手に食い込んでいたら肌の外へ出す"],
#   "引数": {"p": "ポーズ後の点", "side": "袖の左右 (右なら 1)", "maps": "胴の服の張り出しの表 (無ければ胴は避けない)", "arm": "腕と手の木", "gap": "浮かせる距離"},
#   "戻り値": {"point": "直した点"}
# }
def clear_point(p, side, maps, arm, gap):
    # その高さと奥行きでの胴の端を調べる
    edge, face = (maps[1][side](p.y, p.z), maps[0](p.x, p.z)) if maps else (-9.0, -9.0)
    if side * p.x < edge + gap and p.y < face + gap:
        # 胴の内側なら、横か前の近い方へ出す
        out = edge + gap - side * p.x
        ahead = face + gap - p.y
        # 腕を前に曲げた左袖は前へそろえて逃がす (脇と前に分かれると角をまたいで食い込む)
        if p.y > -0.02 and ((side < 0 and p.z < 1.13) or ahead < out):
            p = Vector((p.x, p.y + ahead, p.z))
        else:
            p = Vector((p.x + side * out, p.y, p.z))
    # 胴を避けない手首の周りは、細い指をまたがないように広めに空ける
    room = gap if maps else gap + 0.014
    # 腕や手の面に近すぎる点も、room だけ外へ出す
    loc, normal, _, dist = arm.find_nearest(p, 0.045)
    if loc is not None and ((p - loc).dot(normal) < 0 or dist < room):
        p = loc + normal * room
    return p


# {
#   "責務": {"skin_matrices": "頂点ごとの骨の変形をまとめた行列を返す"},
#   "処理": ["骨の変形行列を重みで足し合わせる"],
#   "引数": {"ob": "対象オブジェクト", "rig": "アーマチュア"},
#   "戻り値": {"mats": "頂点順の行列の列"}
# }
def skin_matrices(ob, rig):
    bones = {}
    # 重みを持つ骨の変形を、ポーズ前からの行列にする
    for g in ob.vertex_groups:
        pb = rig.pose.bones.get(g.name)
        if pb:
            bones[g.index] = rig.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()
    mats = []
    # 頂点ごとに重み付きで混ぜる
    for v in ob.data.vertices:
        total, acc = 0.0, Matrix.Diagonal((0, 0, 0, 0))
        for g in v.groups:
            if g.group in bones:
                acc += bones[g.group] * g.weight
                total += g.weight
        mats.append(acc * (1 / total) if total else Matrix.Identity(4))
    return mats


# {
#   "責務": {"spread": "押し出し量を隣の頂点へなだらかに広げる"},
#   "処理": ["隣の平均と比べて大きい方を残す"],
#   "引数": {"me": "メッシュ", "moves": "頂点ごとの移動量の配列", "times": "繰り返し回数"},
#   "戻り値": {"moves": "広げた移動量"}
# }
def spread(me, moves, times):
    if not times:
        return moves
    # 隣の移動量の平均が大きい頂点だけ、大きくする
    edges = np.array([e.vertices for e in me.edges])
    count = np.bincount(edges.ravel(), minlength=len(moves))[:, None]
    for _ in range(times):
        acc = np.zeros_like(moves)
        np.add.at(acc, edges[:, 0], moves[edges[:, 1]])
        np.add.at(acc, edges[:, 1], moves[edges[:, 0]])
        acc /= np.maximum(count, 1)
        keep = np.linalg.norm(moves, axis=1) >= np.linalg.norm(acc, axis=1)
        moves = np.where(keep[:, None], moves, acc)
    return moves


# {
#   "責務": {"smooth_moves": "移動量のざらつきを隣との平均でならす"},
#   "処理": ["自分と隣の平均に繰り返し置き換える"],
#   "引数": {"me": "メッシュ", "moves": "頂点ごとの移動量の配列", "times": "繰り返し回数"},
#   "戻り値": {"moves": "ならした移動量"}
# }
def smooth_moves(me, moves, times):
    # 自分と隣の平均を繰り返す
    edges = np.array([e.vertices for e in me.edges])
    count = np.bincount(edges.ravel(), minlength=len(moves))[:, None] + 1
    for _ in range(times):
        acc = moves.copy()
        np.add.at(acc, edges[:, 0], moves[edges[:, 1]])
        np.add.at(acc, edges[:, 1], moves[edges[:, 0]])
        moves = acc / count
    return moves


# ===== シェイプキーにする =====

# {
#   "責務": {"add_pose_key": "直した位置を素の形へ戻してシェイプキーにする"},
#   "処理": ["骨の変形を打ち消す", "基準と補正のキーを足す"],
#   "引数": {"ob": "対象オブジェクト", "rig": "アーマチュア", "moves": "ポーズ後の移動量"},
#   "戻り値": []
# }
def add_pose_key(ob, rig, moves):
    mats = skin_matrices(ob, rig)
    ob.shape_key_add(name="Basis", from_mix=False)
    key = ob.shape_key_add(name="wm_pose", from_mix=False)
    # ポーズ後の移動量を骨の変形の逆で素の形に戻して登録する
    for v, m, d in zip(ob.data.vertices, mats, moves):
        key.data[v.index].co = v.co + m.to_3x3().inverted_safe() @ Vector(d)
    key.value = 1.0


# {
#   "責務": {"nearest_moves": "表の袖の移動量を、素の形でいちばん近い点から写す"},
#   "処理": ["表の頂点を検索木にする", "各頂点に最も近い点の移動量を与える"],
#   "引数": {"ob": "内側や縁の部品", "outer": "表の袖", "moves": "表の移動量"},
#   "戻り値": {"moves": "部品の頂点順の移動量"}
# }
def nearest_moves(ob, outer, moves):
    # 表の袖の頂点を検索できる形にして、一番近い点の値を使う
    kd = KDTree(len(outer.data.vertices))
    for v in outer.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    return np.array([moves[kd.find(v.co)[1]] for v in ob.data.vertices])


# ===== 袖口を下げる =====

# {
#   "責務": {"slide_back": "手首を曲げた時に指が袖口を突き抜けないよう、袖口をひじ側へ下げる量を返す"},
#   "処理": ["前腕の向きを取る", "手首より少し手前を越えた頂点を手前へ戻す"],
#   "引数": {"verts": "ポーズ後の頂点", "rig": "アーマチュア", "side": "R か L"},
#   "戻り値": {"moves": "頂点ごとの移動量の配列"}
# }
def slide_back(verts, rig, side):
    # 手首と肘の位置から腕の向きを求める
    head = lambda n: rig.matrix_world @ rig.pose.bones["J_Bip_%s_%s" % (side, n)].head
    wrist, elbow = head("Hand"), head("LowerArm")
    along = (wrist - elbow).normalized()
    # 胸へ曲げた左腕だけ下げる (下ろした右腕は指に当たらない)
    keep = 0.045 if side == "L" else -1.0
    # 手首の近くで keep より先へ出る点を、ひじ側へ戻す
    moves = np.zeros((len(verts), 3))
    for i, p in enumerate(verts):
        over = (p - wrist).dot(along) + keep
        if keep > 0 and over > 0 and (p - wrist).length < 0.14:
            moves[i] = -along * over
    return moves


# ===== 袖全体の直し (呼び口) =====

# {
#   "責務": {"fit_sleeves": "ポーズ後に袖が胴の服や腕へ食い込まないようにする"},
#   "処理": ["胴の服の張り出しと腕の当たり判定を作る", "表の袖を外へ出す量を求めてシェイプキーにする", "袂の面と縁へ同じ量を写す"],
#   "引数": {"rig": "アーマチュア", "body": "体"},
#   "戻り値": []
# }
def fit_sleeves(rig, body):
    # 衣装の部品と、そのうちの袖を集める
    cloth = [o for o in bpy.data.collections["outfit_wamaid_pink"].objects if o.type == "MESH"]
    sleeves = [o for o in cloth if str(o.get("part", "")).startswith(("sleeve", "cuff"))]
    maps = torso_maps([o for o in cloth if o not in sleeves])
    arms = arm_tree(body)
    shoulders = [rig.matrix_world @ rig.pose.bones["J_Bip_%s_UpperArm" % s].head for s in "RL"]
    wrists = [rig.matrix_world @ rig.pose.bones["J_Bip_%s_Hand" % s].head for s in "RL"]
    outers = {str(o.get("part")): o for o in sleeves if o.name.split("_")[-2] == "sleeve"}
    # 表の袖ごとに移動量を求める
    done = {}
    for part, ob in outers.items():
        verts, _ = posed_mesh(ob)
        side = 1 if part.endswith("_R") else -1
        # 肩の付け根は身頃の中へ入るのが正しいので触らない。手首の周りは胴を避ける動きで手に刺さるので腕だけ避ける
        free = [min((p - s).length for s in shoulders) > 0.09 for p in verts]
        near_hand = [min((p - w).length for w in wrists) < 0.075 for p in verts]
        moves = slide_back(verts, rig, "R" if side > 0 else "L")
        # ならし回数を減らしながら、押し出しを繰り返す
        for times in (64, 24, 12, 0):
            for i, p in enumerate(verts):
                if free[i]:
                    q = p + Vector(moves[i])
                    moves[i] = clear_point(q, side, None if near_hand[i] else maps, arms, 0.008) - p
            # 最後の回はならさず、残った沈みを直すだけにする
            moves = spread(ob.data, moves, times)
        moves = smooth_moves(ob.data, moves, 6)
        done[side] = (ob, moves)
        add_pose_key(ob, rig, moves)
    # 袂の面と袖口の線は表と同じだけ動かして、離れないようにする
    for ob in sleeves:
        if ob not in outers.values():
            side = 1 if str(ob.get("part")).endswith("_R") else -1
            add_pose_key(ob, rig, nearest_moves(ob, *done[side]))
