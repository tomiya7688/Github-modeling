# 素体 (vr_body) にポーズを付けて服の突き抜けを確認・軽減する Blender 用コード。
# スカート骨の組み直し、ポーズとアニメーション、素肌の非表示、突き抜けの測定を行う。
"""vr_body の体にダンス相当のポーズを付け、服の突き抜けを測って軽く抑える。

  import vr_body as vb, vr_pose as vp
  arm = vb.load()
  vp.setup_skirt(arm)        # スカート骨を腰の子にし、粗い物は 2 段に分けて塗り直す
  vp.mask_body(arm)          # 服の下の素肌を隠す (unmask_body で戻る)
  vp.pose(arm, "sit")        # POSES の名前。スカートは脚を避ける
  vp.penetration(arm)        # -> {"count": 頂点数, "max_mm": 深さ, "by": 服ごと}
  vp.animate(arm)            # 全ポーズをつないだアニメーションを焼き付ける

スカート骨の動きは毎フレーム計算して回転キーにする (PhysBone / MMD 物理の代わり)。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   準備: setup_skirt → mask_body
#   ポーズ: pose / animate → _set → solve_skirt
#   確認: penetration で突き抜けを測る
# [1] ポーズの定義
#   _p: 腕を下ろした基本姿勢に回転を足した定義を作る
# [2] スカート骨の作り直し
#   _chains: スカート骨を根から先端への列で返す
#   _cloth_points: 服の垂れる部分の頂点を集める
#   _plan_chains: 列ごとの根・中間・先端の位置を決める
#   _add_mid_bones: 列を腰の子にして中間骨を足す
#   setup_skirt: 1段だけのスカート骨を2段に組み直す
#   _take_weights: 頂点のウェイトを外して残す分を返す
#   _column_blend: 方位を挟む2列と割合を求める
#   _weight_vertex: 1頂点を腰と2段のスカート骨に塗り直す
#   _reweight: 垂れる部分のウェイトを塗り直す
# [3] スカートを脚の外へ開く
#   _leg_points: 両脚を球の列で近似する
#   _contact_angle: 脚をよける開き角を求める
#   _aim_direction: 骨を向ける方向を求める
#   _outward: 列の開く向きを返す
#   _solve_chain: 1列のスカート骨の向きを解く
#   solve_skirt: スカート骨を脚の外側まで開く
# [4] ポーズとアニメーション
#   clear_pose: 全ての骨を基本姿勢に戻す
#   _rotations: 世界軸の回転を骨のローカル回転にする
#   _set: 回転を当てて足を床に合わせる
#   pose: 名前を指定してポーズを付ける
#   animate: ポーズをつないで全フレームにキーを打つ
# [5] 服の下の素肌を隠す
#   mask_body: 密着する服の下の素肌を隠す
#   unmask_body: 素肌のマスクを外す
# [6] 突き抜けの測定
#   _split_cloth_skin: 面を服と肌に分けて判定木を作る
#   _probe: 頂点の突き抜けを調べる
#   _exposed_skin: 1つの体の突き抜けを集める
#   penetration: 今のポーズの突き抜けを数える
# [7] 確認画像用の処理
#   cover_hips: 確認画像用に腰まわりの素肌を濃色にする
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

import vr_body as vb

X, Y, Z = "X", "Y", "Z"
_ARMS_DOWN = {"L_UpperArm": [(Y, -68)], "R_UpperArm": [(Y, 68)]}


# ===== ポーズの定義 =====

# {
#   "責務": {"_p": "腕を下ろした基本姿勢に回転を足した定義を作る"},
#   "処理": ["辞書を結合する"],
#   "引数": {"bones": "骨名ごとの [(世界軸, 度)]"},
#   "戻り値": {"pose": "ポーズ定義"}
# }
def _p(**bones):
    # 全ポーズは腕を下ろした姿勢が土台。同じ骨を指定したら上書きする
    return {**_ARMS_DOWN, **bones}


# 骨名 (J_Bip_ の後ろ) -> [(世界軸, 度)]。+Y が正面、左脚・左腕は -X 側。
POSES = {
    "stand": _p(),
    "leg_front": _p(L_UpperLeg=[(X, 90)], L_LowerLeg=[(X, -15)]),
    "leg_side": _p(L_UpperLeg=[(Y, 60)]),
    "legs_open": _p(L_UpperLeg=[(Y, 32)], R_UpperLeg=[(Y, -32)], L_Foot=[(Y, -20)], R_Foot=[(Y, 20)]),
    "sit": _p(L_UpperLeg=[(X, 90)], R_UpperLeg=[(X, 90)], L_LowerLeg=[(X, -90)], R_LowerLeg=[(X, -90)]),
    "squat": _p(L_UpperLeg=[(X, 105), (Y, 12)], R_UpperLeg=[(X, 105), (Y, -12)],
                L_LowerLeg=[(X, -130)], R_LowerLeg=[(X, -130)], L_Foot=[(X, 25)], R_Foot=[(X, 25)],
                C_Spine=[(X, -20)], C_Chest=[(X, -10)]),
    "twist": _p(C_Spine=[(Z, 22)], C_Chest=[(Z, 18)], C_UpperChest=[(Z, 10)]),
    "bend": _p(C_Spine=[(X, -35)], C_Chest=[(X, -25)], C_UpperChest=[(X, -10)]),
    "arms_up": {"L_Shoulder": [(Y, 15)], "R_Shoulder": [(Y, -15)],
                "L_UpperArm": [(Y, 70)], "R_UpperArm": [(Y, -70)]},
}
CHAIN_PARTS = ("Front", "Side", "Back")


# ---------------------------------------------------------------- スカート骨
# {
#   "責務": {"_chains": "スカート骨を根から先端への列で返す"},
#   "処理": ["根を見つけて子をたどる"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": {"chains": "骨名の列"}
# }
def _chains(arm):
    """スカート骨の列 [[根, ..., 先端], ...]。"""
    sk = [b for b in arm.data.bones if any(k in b.name for k in vb.SKIRT)]
    out = []
    for b in sk:
        # 親もスカート骨なら列の途中なので、根だけから辿る
        if b.parent in sk:
            continue
        # 根から子を順に辿って 1 列にする
        chain = [b]
        while True:
            nxt = [c for c in chain[-1].children if c in sk]
            if not nxt:
                break
            chain.append(nxt[0])
        out.append([c.name for c in chain])
    return out


# {
#   "責務": {"_cloth_points": "服の垂れる部分の頂点を集める"},
#   "処理": ["完全に垂れる頂点の座標を取る"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": {"inf": "体の解析結果", "co": "頂点座標の配列"}
# }
def _cloth_points(arm):
    """服の垂れる部分の頂点座標を集める。"""
    inf = vb._info(arm)
    cloth = []
    for o in vb.meshes(arm):
        d = inf["drape"][o.name]
        # 垂れ物の度合いがほぼ 1 の頂点だけを、スカートの形とみなす
        cloth += [o.data.vertices[i].co.copy() for i in np.nonzero(d > 0.99)[0]]
    return inf, np.array(cloth)


# {
#   "責務": {"_plan_chains": "列ごとの根・中間・先端の位置を決める"},
#   "処理": ["裾と上端を求める", "方位ごとの外周の点を取る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "chains": "骨名の列", "inf": "解析結果", "co": "服の頂点"},
#   "戻り値": {"info": "(列, 方位角, 3点) の一覧", "top": "上端の高さ"}
# }
def _plan_chains(arm, chains, inf, co):
    """列ごとに (骨の列, 方位角, 根・中間・先端の点) を決める。戻り値は (一覧, 上端の高さ)。"""
    # hem は裾の高さ。top は尻より 13cm 上と、服の上端の低い方
    hem = co[:, 2].min()
    top = min(inf["lv"]["hip"] + 0.13, co[:, 2].max())
    cy = float((co[:, 1].max() + co[:, 1].min()) / 2)
    # 胴の前後中心 (cy) まわりの方位角と半径に直す
    ang = np.arctan2(co[:, 0], co[:, 1] - cy)
    rad = np.hypot(co[:, 0], co[:, 1] - cy)

    # {
    #   "責務": {"point": "方位と高さの服の外周の点を返す"},
    #   "処理": ["近い頂点の最大半径を使う"],
    #   "引数": {"a": "方位角", "z": "高さ"},
    #   "戻り値": {"point": "座標"}
    # }
    def point(a, z):
        # 角度差は -π〜π に直してから比べる (±0.3 rad、高さ ±4cm)
        near = (np.abs(np.angle(np.exp(1j * (ang - a)))) < 0.3) & (np.abs(co[:, 2] - z) < 0.04)
        r = rad[near].max() if near.any() else rad.max()
        return Vector((r * math.sin(a), cy + r * math.cos(a), z))

    info = []                                  # (根, 中間, 先端, 方位角)
    for c in chains:
        h = arm.data.bones[c[0]].head_local
        a = math.atan2(h.x, h.y - cy)
        root = top - 0.04
        info.append((c, a, point(a, root), point(a, (root + hem) / 2), point(a, hem)))
    return info, top


# {
#   "責務": {"_add_mid_bones": "列を腰の子にして中間骨を足す"},
#   "処理": ["編集モードで付け替える", "基本の頭位置を記録する"],
#   "引数": {"arm": "アーマチュアオブジェクト", "chains": "骨名の列", "info": "位置の一覧"},
#   "戻り値": []
# }
def _add_mid_bones(arm, chains, info):
    """列を腰の子にして中間の骨を足し、基本の頭位置を記録する。"""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for c in chains:
        # 根を腰の子にして、脚や胴の骨とは独立に動かす
        eb[c[0]].use_connect = False
        eb[c[0]].parent = eb["J_Bip_C_Hips"]
    new = []
    # 根・中間・先端の 3 点に骨を並べ直す
    for c, a, p0, p1, p2 in info:
        r, end = eb[c[0]], eb[c[1]]
        mid = eb.new(c[0] + "2")
        r.head, r.tail = p0, p1
        mid.head, mid.tail, mid.parent = p1, p2, r
        end.parent = mid
        # 先端の骨は下向き 3cm の目印にする
        end.head, end.tail = p2, p2 + Vector((0, 0, -0.03))
        new.append((c[0], mid.name, c[1], p0, p1, p2))
    bpy.ops.object.mode_set(mode="OBJECT")
    # 骨の元の位置を控える処理に合わせ、新しい位置を vrb_head に入れ直す
    for c0, mid, end, p0, p1, p2 in new:
        for n, p in ((c0, p0), (mid, p1), (end, p2)):
            arm.data.bones[n]["vrb_head"] = list(p)


# {
#   "責務": {"setup_skirt": "1段だけのスカート骨を2段に組み直す"},
#   "処理": ["対象か確かめる", "体型を戻して位置を決める", "骨を足してウェイトを塗り直す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": {"chains": "スカート骨の列"}
# }
def setup_skirt(arm):
    """スカート骨が 1 段だけの土台 (Sendagaya) を、腰 (Hips) の子の 2 段にしてウェイトを塗り直す。
    3 段ある土台は元の骨組みの方が突き抜けが少ないので変えない。"""
    # 二度実行すると骨が増え続けるので、済んでいれば列を返すだけにする
    if arm.get("vrb_skirt"):
        return _chains(arm)
    # 2 本の骨 (根と先端) の列だけが塗り直しの対象
    if any(len(c) != 2 for c in _chains(arm)):
        return _chains(arm)
    params = vb.params(arm)            # 体型調整は一度戻して最後に掛け直す
    clear_pose(arm)
    vb.reset(arm)
    chains = _chains(arm)
    if not chains:
        return []
    # 服の形を調べて列の位置を決め、骨を足してウェイトを塗る
    inf, co = _cloth_points(arm)
    info, top = _plan_chains(arm, chains, inf, co)
    _add_mid_bones(arm, chains, info)
    _reweight(arm, inf, info, top)
    # 骨を作り直したので、古い解析結果を捨てて体型を掛け直す
    arm["vrb_skirt"] = True
    vb._cache.clear()
    vb.apply(arm, height=params.pop("height"), **params)
    return _chains(arm)


# {
#   "責務": {"_take_weights": "頂点のウェイトを外して残す分を返す"},
#   "処理": ["脚とスカート以外を控えて全グループから外す"],
#   "引数": {"o": "服", "i": "頂点番号"},
#   "戻り値": {"keep": "骨名 → 重み"}
# }
def _take_weights(o, i):
    """頂点を全グループから外し、脚とスカート以外の元ウェイトを返す。"""
    v = o.data.vertices[i]
    keep = {}
    for e in v.groups:
        n = o.vertex_groups[e.group].name
        # 脚とスカート骨の重みは塗り直すので残さない
        if "UpperLeg" not in n and not any(k in n for k in vb.SKIRT):
            keep[n] = e.weight
    for e in [e.group for e in v.groups]:
        o.vertex_groups[e].remove([i])
    return keep


# {
#   "責務": {"_column_blend": "方位を挟む2列と割合を求める"},
#   "処理": ["隣り合う列の間で補間する", "前と横の間は前を優先する"],
#   "引数": {"order": "方位順の列", "a": "頂点の方位角"},
#   "戻り値": {"k": "次の列の番号", "f": "寄せる割合"}
# }
def _column_blend(order, a):
    """方位 a を挟む列の番号と、次の列へ寄せる割合を返す。"""
    angles = [t[1] for t in order]
    # k は a より大きい最初の列。無ければ 0 に戻り、k-1 と一周分でつながる
    k = next((j for j, x in enumerate(angles) if x > a), 0)
    a0, a1 = angles[k - 1], angles[k]
    f = ((a - a0) % math.tau) / ((a1 - a0) % math.tau)
    # 前と横の間は腿の外側まで前の列に従わせる (腿が横から抜けないように)
    pair = order[k - 1][0][0] + order[k][0][0]
    if "Front" in pair and "Side" in pair:
        front_first = "Front" in order[k - 1][0][0]
        g_ = f if front_first else 1 - f               # 0=前の列, 1=横の列
        g_ = float(vb._smooth((g_ - 0.5) / 0.45))
        f = g_ if front_first else 1 - g_
    return k, f


# {
#   "責務": {"_weight_vertex": "1頂点を腰と2段のスカート骨に塗り直す"},
#   "処理": ["高さで腰と上下段、方位で2列に配分する"],
#   "引数": {"o": "服", "g": "スカート骨の頂点グループ", "i": "頂点番号", "order": "方位順の列", "top": "上端", "mid_z": "中間の高さ", "cy": "中心の前後位置"},
#   "戻り値": []
# }
def _weight_vertex(o, g, i, order, top, mid_z, cy):
    v = o.data.vertices[i]
    keep = _take_weights(o, i)
    # t は腰の上端から 4.5cm で 0→1、s は中間の高さを境に上下の段へ振り分ける
    t = float(vb._smooth((top - v.co.z) / 0.045))          # 腰からスカート骨へ移る割合
    s = float(vb._smooth((v.co.z - mid_z) / 0.09 + 0.5))   # 1 = 上の段
    k, f = _column_blend(order, math.atan2(v.co.x, v.co.y - cy))
    total = sum(keep.values())
    if total <= 0:
        # 残す重みが無い頂点は、腰に割り当てる
        keep, total = {"J_Bip_C_Hips": 1.0}, 1.0
    for n, w in keep.items():
        if (1 - t) * w > 0:
            o.vertex_groups[n].add([i], (1 - t) * w / total, "ADD")
    # 挟んでいる 2 列に、方位の近さで振り分ける
    for chain, share in ((order[k - 1], 1 - f), (order[k], f)):
        for n, w in ((chain[0][0], t * share * s), (chain[0][0] + "2", t * share * (1 - s))):
            if w > 0:
                g[n].add([i], w, "ADD")


# {
#   "責務": {"_reweight": "垂れる部分のウェイトを塗り直す"},
#   "処理": ["列を方位順にする", "服ごとに対象頂点を塗る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "inf": "解析結果", "info": "列の情報", "top": "上端の高さ"},
#   "戻り値": []
# }
def _reweight(arm, inf, info, top):
    order = sorted(info, key=lambda t: t[1])          # 方位角の順
    # 中間の高さは最初の列の中間点を使う
    mid_z = order[0][3].z
    cy = sum(t[2].y for t in order) / len(order)
    for o in vb.meshes(arm):
        d = inf["drape"][o.name]
        ids = np.nonzero(d > 0.99)[0]
        if not len(ids):
            continue
        # 塗る骨のグループを用意してから、頂点ごとに重みを付ける
        g = {n: o.vertex_groups.get(n) or o.vertex_groups.new(name=n)
             for t in order for n in (t[0][0], t[0][0] + "2")}
        g["J_Bip_C_Hips"] = o.vertex_groups["J_Bip_C_Hips"]
        for i in ids:
            # 塗る骨のグループは、メッシュに無ければ先に作る
            _weight_vertex(o, g, int(i), order, top, mid_z, cy)


# ===== スカートを脚の外へ開く =====

# {
#   "責務": {"_leg_points": "両脚を球の列で近似する"},
#   "処理": ["計測値から半径を求め腿と脛に並べる"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": {"pts": "(位置, 半径) の一覧"}
# }
def _leg_points(arm):
    """脚を球の列で近似 [(位置, 半径)]。"""
    m = vb.measure(arm)
    # 周長 cm から半径 m を出す
    r = {n: m[n] / 100 / math.tau for n in ("thigh_upper", "thigh_lower", "shin")}
    pts = []
    for s in "LR":
        hip, knee, ankle = (arm.pose.bones[f"J_Bip_{s}_{n}"].head.copy()
                            for n in ("UpperLeg", "LowerLeg", "Foot"))
        # 腿は 14 個、脛は両端を除いて 8 個の球で埋める
        for t in np.linspace(0, 1, 14):
            pts.append((hip.lerp(knee, t), r["thigh_upper"] * (1 - t) + r["thigh_lower"] * t))
        for t in np.linspace(0.1, 0.9, 8):
            pts.append((knee.lerp(ankle, t), r["shin"] * (1 - 0.4 * t)))
    return pts


# {
#   "責務": {"_contact_angle": "脚をよける開き角を求める"},
#   "処理": ["球に接する角度の最大を取る"],
#   "引数": {"legs": "脚の球", "head": "骨の根元", "theta": "基本の角度", "rh": "腰の回転", "down": "垂れる向き", "n_": "開く方向", "tan": "開く面の法線", "reach": "残りの長さ", "margin": "余白", "part": "Front/Side/Back"},
#   "戻り値": {"theta": "開き角"}
# }
def _contact_angle(legs, head, theta, rh, down, n_, tan, reach, margin, part):
    """脚の球をよけるのに必要な開き角を返す (theta 以上)。"""
    for p, r in legs:
        # p を腰の回転の分だけ戻して、骨の向きの基準座標で比べる
        q = rh.inverted() @ (p - head)
        h, v = q.dot(n_), q.dot(down)
        # h は開く方向、v は下方向の距離。横の列は余裕を 2 倍取る
        dist, rr = math.hypot(h, v), r + margin * (2.0 if part == "Side" else 1.0)
        # 開く面から離れた球と、届かない球は無視する
        if abs(q.dot(tan)) < r + 0.05 and r * 0.8 < dist < reach + r:
            # 球に外側から接する角度
            a_ = math.atan2(h, v) + math.asin(min(rr / dist, 1.0))
            if a_ < 2.6:
                theta = max(theta, a_)
    return min(theta, 2.4)


# {
#   "責務": {"_aim_direction": "骨を向ける方向を求める"},
#   "処理": ["開き角で向きを作り隣の列の持ち上がりで傾ける"],
#   "引数": {"down": "垂れる向き", "n_": "開く方向", "tan": "法線", "theta": "開き角", "lateral": "横ずれの割合", "phi": "傾き角", "part": "Front/Side/Back", "h0": "根の位置"},
#   "戻り値": {"aim": "向き"}
# }
def _aim_direction(down, n_, tan, theta, lateral, phi, part, h0):
    """開き角 theta と隣の列の持ち上がり phi から骨を向ける方向を返す。"""
    aim = down * math.cos(theta) + n_ * math.sin(theta) + tan * lateral * max(0.0, math.cos(theta))
    # 横は前に、前と後ろは横につられて傾く (列の間から脚が抜けないように)
    if phi > 0:
        way = Vector((0, 1, 0)) if part == "Side" else Vector((math.copysign(1, h0.x), 0, 0))
        way = (way - down * way.dot(down)).normalized()
        aim = (down * math.cos(phi) + way * math.sin(phi)) * math.cos(theta) + n_ * math.sin(theta)
    return aim


# {
#   "責務": {"_outward": "列の開く向きを返す"},
#   "処理": ["前・後・横に固定する"],
#   "引数": {"name": "骨名", "h0": "根の位置"},
#   "戻り値": {"out": "向き"}
# }
def _outward(name, h0):
    # 開く向きは前・後・横に固定 (斜めに開くと裾が腿から左右へ逃げる)
    # 前は +Y、後ろは -Y、横は骨がある側の ±X
    if "Front" in name:
        return Vector((0, 1, 0))
    if "Back" in name:
        return Vector((0, -1, 0))
    return Vector((math.copysign(1, h0.x), 0, 0))


# {
#   "責務": {"_solve_chain": "1列のスカート骨の向きを解く"},
#   "処理": ["根から順に開き角を求めて骨を回す"],
#   "引数": {"arm": "アーマチュアオブジェクト", "c": "骨名の列", "legs": "脚の球", "margin": "余白", "rh": "腰の回転", "down": "垂れる向き", "lift": "列ごとの持ち上がり角"},
#   "戻り値": []
# }
def _solve_chain(arm, c, legs, margin, rh, down, lift):
    side = "_L_" if "_L_" in c[0] else "_R_"
    part = "Front" if "Front" in c[0] else "Side" if "Side" in c[0] else "Back"
    bones = [arm.data.bones[n] for n in c]
    total = sum((b.head_local - a.head_local).length for a, b in zip(bones, bones[1:]))
    h0 = bones[0].head_local
    out = _outward(c[0], h0)
    # down に直交する成分だけを開く方向にする
    n_ = (out - down * out.dot(down)).normalized()           # 開く方向
    tan = down.cross(n_)                                     # 開く面の法線
    used = 0.0
    for a, b in zip(bones, bones[1:]):
        # 脚に当たらない開き角を求める
        pb = arm.pose.bones[a.name]
        seg = b.head_local - a.head_local
        rest = math.atan2(seg.dot(out), -seg.z)
        if seg.length < 1e-5:
            continue
        lateral = seg.dot(tan) / seg.length
        head = pb.head.copy()
        theta = _contact_angle(legs, head, rest, rh, down, n_, tan, total - used, margin, part)
        # 前と横の列の根で開いた角度を控え、隣の列の持ち上げに使う
        if a.name == c[0] and part != "Back":
            lift[side, part] = max(0.0, theta - rest)
        phi = 0.6 * lift.get((side, "Front" if part == "Side" else "Side"), 0.0)
        target = rh @ _aim_direction(down, n_, tan, theta, lateral, phi, part, h0).normalized()
        # 元の骨の向きから目標の向きへの回転を、骨の姿勢に重ねる
        base = rh @ a.matrix_local.to_quaternion()
        q = (rh @ seg.normalized()).rotation_difference(target)
        pb.matrix = Matrix.LocRotScale(head, q @ base, None)
        # 次の骨の付け根の位置は更新後でないと分からない
        bpy.context.view_layer.update()
        used += seg.length


# {
#   "責務": {"solve_skirt": "スカート骨を脚の外側まで開く"},
#   "処理": ["回転を戻す", "重力の向きを求める", "列ごとに2巡解く"],
#   "引数": {"arm": "アーマチュアオブジェクト", "legs": "脚の球。None なら作る", "margin": "余白 (m)"},
#   "戻り値": []
# }
def solve_skirt(arm, legs=None, margin=0.025):
    """setup_skirt 済みのスカート骨を、脚の外側を通るところまで外へ開く。"""
    chains = _chains(arm)
    if not chains or not arm.get("vrb_skirt"):
        return
    # 前の解の影響が残らないように、素の状態に戻してから解く
    for c in chains:
        for n in c:
            arm.pose.bones[n].matrix_basis = Matrix()
    bpy.context.view_layer.update()
    legs = legs or _leg_points(arm)
    hips = arm.pose.bones["J_Bip_C_Hips"]
    # スカートは腰の向きと重力の両方に引かれるように、下向きを混ぜる
    rh = (hips.matrix @ hips.bone.matrix_local.inverted()).to_quaternion()   # 腰の回転
    gravity = rh.inverted() @ Vector((0, 0, -1))
    down = (Vector((0, 0, -1)) * 0.6 + gravity * 0.4).normalized()
    lift = {}                                  # (左右, 前/横) の持ち上がり角。隣の列がつられる
    for c in chains * 2:                       # 2 巡目で隣の列の角度を反映する
        _solve_chain(arm, c, legs, margin, rh, down, lift)


# ---------------------------------------------------------------- ポーズ
# {
#   "責務": {"clear_pose": "全ての骨を基本姿勢に戻す"},
#   "処理": ["変形を単位行列にする"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def clear_pose(arm):
    # 全部の骨の回転と移動を、素の状態に戻す
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()


# {
#   "責務": {"_rotations": "世界軸の回転を骨のローカル回転にする"},
#   "処理": ["回転を合成して基本姿勢の向きで変換する"],
#   "引数": {"arm": "アーマチュアオブジェクト", "name": "ポーズ名"},
#   "戻り値": {"out": "骨名 → クォータニオン"}
# }
def _rotations(arm, name):
    out = {}
    for bone, turns in POSES[name].items():
        n = "J_Bip_" + bone
        q = Quaternion()
        # 指定はワールドの軸まわりの角度。骨のローカルの回転に変換して使う
        for axis, deg in turns:
            v = Vector((axis == X, axis == Y, axis == Z))
            q = Quaternion(v, math.radians(deg)) @ q
        rest = arm.data.bones[n].matrix_local.to_quaternion()
        out[n] = rest.inverted() @ q @ rest
    return out


# {
#   "責務": {"_set": "回転を当てて足を床に合わせる"},
#   "処理": ["回転を当てる", "腰を上下する", "必要ならスカートを解く"],
#   "引数": {"arm": "アーマチュアオブジェクト", "rots": "骨名 → 回転", "skirt": "スカートを解くか"},
#   "戻り値": []
# }
def _set(arm, rots, skirt):
    """回転を当て、足が床に付くよう腰を上下し、スカートを解く。"""
    clear_pose(arm)
    for n, q in rots.items():
        pb = arm.pose.bones[n]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = q
    bpy.context.view_layer.update()
    # 足が床から離れた分 (drop) だけ、腰を下げる
    feet = [arm.pose.bones[f"J_Bip_{s}_Foot"] for s in "LR"]
    drop = min(f.head.z for f in feet) - min(f.bone.head_local.z for f in feet)
    hips = arm.pose.bones["J_Bip_C_Hips"]
    hips.location = hips.bone.matrix_local.to_quaternion().inverted() @ Vector((0, 0, -drop))
    bpy.context.view_layer.update()
    if skirt:
        solve_skirt(arm)


# {
#   "責務": {"pose": "名前を指定してポーズを付ける"},
#   "処理": ["回転を求めて適用する"],
#   "引数": {"arm": "アーマチュアオブジェクト", "name": "ポーズ名", "skirt": "スカートを解くか"},
#   "戻り値": []
# }
def pose(arm, name="stand", skirt=True):
    # 1 つのポーズを今のフレームに当てる (キーは打たない)
    _set(arm, _rotations(arm, name), skirt)


# {
#   "責務": {"animate": "ポーズをつないで全フレームにキーを打つ"},
#   "処理": ["区間ごとに補間して姿勢を当てる", "回転と腰の位置にキーを打つ", "フレーム範囲を合わせる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "names": "ポーズ名の一覧", "step": "1区間のフレーム数", "skirt": "スカートを解くか"},
#   "戻り値": {"last_frame": "最終フレーム"}
# }
def animate(arm, names=None, step=12, skirt=True):
    """ポーズを順につないで全フレームにキーを打つ。戻り値は最終フレーム。"""
    # 最後は立ちポーズに戻る
    names = names or list(POSES) + ["stand"]
    keys = [_rotations(arm, n) for n in names]
    # used: 回す骨、baked: キーを打つ骨
    used = sorted({b for k in keys for b in k})
    baked = used + ["J_Bip_C_Hips"] + [n for c in _chains(arm) for n in c[:-1]]
    arm.animation_data_clear()
    frame = 1
    for i in range(len(keys) - 1):
        for f in range(step + (i == len(keys) - 2)):
            # 最後の区間だけ、終点のフレームを 1 つ足す
            t = float(vb._smooth(f / step))
            rots = {b: keys[i].get(b, Quaternion()).slerp(keys[i + 1].get(b, Quaternion()), t)
                    for b in used}
            _set(arm, rots, skirt)
            # _set が付けた回転を読み取ってから、キーとして打ち直す
            local = {n: arm.pose.bones[n].matrix_basis.to_quaternion() for n in baked}
            loc = arm.pose.bones["J_Bip_C_Hips"].location.copy()
            # 読み取った回転と腰の位置を、このフレームのキーにする
            for n, q in local.items():
                pb = arm.pose.bones[n]
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=frame)
            hips = arm.pose.bones["J_Bip_C_Hips"]
            hips.location = loc
            hips.keyframe_insert("location", frame=frame)
            frame += 1
    # 再生範囲を、キーを打ったフレームに合わせる
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frame - 1
    return frame - 1


# ---------------------------------------------------------------- 素体を隠す
# {
#   "責務": {"mask_body": "密着する服の下の素肌を隠す"},
#   "処理": ["覆われた頂点を法線方向で調べる", "縁を残して MASK を付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "rings": "縁に残す段数"},
#   "戻り値": {"hidden": "隠した頂点数"}
# }
def mask_body(arm, rings=2):
    """体に密着する服 (スカート以外) の下の素肌を隠す。縁から rings 頂点ぶんは残す。"""
    unmask_body(arm)
    clear_pose(arm)
    inf = vb._info(arm)
    # 隠すのは肌の材質の頂点のうち、服の材質の面に覆われた所
    hidden = 0
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        me = o.data
        tri, skin = inf["skin"][o.name]
        drape = inf["drape"][o.name]
        # 垂れ物 (スカート) の下は動くと見えるので、隠す判定に使わない
        cloth = {i for i, s in enumerate(o.material_slots) if s.material and "CLOTH" in s.material.name}
        me.calc_loop_triangles()
        faces = [t.vertices[:] for t in me.loop_triangles
                 if t.material_index in cloth and drape[list(t.vertices)].max() < 0.5]
        if not faces:
            continue
        tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], faces)
        # 法線のすぐ外に服の面がある頂点を覆われているとする
        cover = np.zeros(len(me.vertices), bool)
        normals = me.vertex_normals
        for i in skin:
            v, n = me.vertices[int(i)].co, normals[int(i)].vector
            # 0.2mm 外から法線方向へ 3cm 以内に服があれば覆われている
            cover[i] = tree.ray_cast(v + n * 0.0002, n, 0.03)[0] is not None
        # 隠れていない頂点を含む三角形の頂点は、隠さない側にする
        for _ in range(rings):      # 開いている側へ広げて縁を残す
            bad = tri[(~cover[tri]).any(1)]
            cover[np.unique(bad)] = False
        # 残った頂点を Mask モディファイアで隠す
        ids = [int(i) for i in np.nonzero(cover)[0]]
        if ids:
            o.vertex_groups.new(name="vrb_hide").add(ids, 1.0, "REPLACE")
            m = o.modifiers.new("vrb_mask", "MASK")
            m.vertex_group, m.invert_vertex_group = "vrb_hide", True
            hidden += len(ids)
    vb._cache.clear()
    return hidden


# {
#   "責務": {"unmask_body": "素肌のマスクを外す"},
#   "処理": ["モディファイアと頂点グループを消す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def unmask_body(arm):
    # mask_body が足したモディファイアと頂点グループを消す
    for o in vb.meshes(arm):
        if "vrb_mask" in o.modifiers:
            o.modifiers.remove(o.modifiers["vrb_mask"])
        g = o.vertex_groups.get("vrb_hide")
        if g:
            o.vertex_groups.remove(g)
    vb._cache.clear()


# ---------------------------------------------------------------- 突き抜け
# {
#   "責務": {"_split_cloth_skin": "面を服と肌に分けて判定木を作る"},
#   "処理": ["材質名で分類する"],
#   "引数": {"o": "体", "me": "変形後のメッシュ"},
#   "戻り値": {"co": "頂点", "cloth": "服の判定", "skin": "肌の判定", "cm": "服の面の種類"}
# }
def _split_cloth_skin(o, me):
    """面を服と肌に分けて (座標, 服の当たり判定, 肌の当たり判定, 服の面の種類名) を返す。"""
    co = [v.co.copy() for v in me.vertices]
    me.calc_loop_triangles()
    mats = [s.material.name if s.material else "" for s in o.material_slots]
    # cf は服の面、sf は肌の面、cm は服の面ごとの種類名
    cf, cm, sf = [], [], []
    for t in me.loop_triangles:
        name = mats[t.material_index]
        if "CLOTH" in name:
            cf.append(t.vertices[:])
            # 区切りが多い材質名は、後ろから 3 番目の語を服の種類とする
            cm.append(name.split("_")[-3] if name.count("_") > 3 else name)
        elif "SKIN" in name:
            sf.append(t.vertices[:])
    return co, BVHTree.FromPolygons(co, cf), BVHTree.FromPolygons(co, sf), cm


# {
#   "責務": {"_probe": "頂点の突き抜けを調べる"},
#   "処理": ["内向きと外向きに光線を飛ばして判定する"],
#   "引数": {"p": "位置", "n": "法線", "cloth": "服の判定", "skin": "肌の判定", "cm": "服の種類", "min_depth": "余裕", "max_depth": "最大距離"},
#   "戻り値": {"result": "(深さ, 服の種類) か None"}
# }
def _probe(p, n, cloth, skin, cm, min_depth, max_depth):
    """頂点が服の外に抜けていれば (深さ, 服の種類) を返す。"""
    # 少し内側から内向きに飛ばし、服の面があるかを見る
    hit = cloth.ray_cast(p - n * min_depth, -n, max_depth)
    # 服の面が肌と同じ向き = 服の内側から外へ抜けている (股下や襟の誤検出を除く)
    if hit[0] is not None and cm[hit[2]] != "Bottoms" and hit[3] > 0.015:
        return None                        # 深く抜けるのは脚とスカートだけ。他は別の面の誤検出
    if hit[0] is None or hit[1].dot(n) < 0.3 or cloth.ray_cast(p + n * 0.0002, n, max_depth)[0] is not None:
        return None
    # 自分の体の面の方が手前なら、体の向こう側の服なので数えない
    own = skin.ray_cast(p - n * 0.001, -n, max_depth)
    depth = hit[3] + min_depth
    if own[0] is not None and own[3] + 0.001 < depth:
        return None
    return depth, cm[hit[2]]


# {
#   "責務": {"_exposed_skin": "1つの体の突き抜けを集める"},
#   "処理": ["変形後の形で肌の頂点を調べる"],
#   "引数": {"o": "体", "dg": "依存グラフ", "inf": "解析結果", "masks": "マスクの一覧", "min_depth": "余裕", "max_depth": "最大距離"},
#   "戻り値": {"found": "(深さ, 種類) の一覧"}
# }
def _exposed_skin(o, dg, inf, masks, min_depth, max_depth):
    """1つの体メッシュの突き抜けを (深さ, 服の種類) の一覧にする。"""
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    normals = [v.vector.copy() for v in me.vertex_normals]
    co, cloth, skin, cm = _split_cloth_skin(o, me)
    # 隠した頂点は masks がある時だけ除く
    g = o.vertex_groups.get("vrb_hide") if masks else None
    head = inf["w"][o.name][:, 1]
    found = []
    for i in inf["skin"][o.name][1]:
        i = int(i)
        # 頭の重みが半分を超える頂点は数えない
        if head[i] > 0.5 or (g and any(e.group == g.index for e in o.data.vertices[i].groups)):
            continue
        r = _probe(co[i], normals[i], cloth, skin, cm, min_depth, max_depth)
        if r:
            found.append(r)
    ev.to_mesh_clear()
    return found


# {
#   "責務": {"penetration": "今のポーズの突き抜けを数える"},
#   "処理": ["マスク表示を切る", "体ごとに集計する", "表示を戻す"],
#   "引数": {"arm": "アーマチュアオブジェクト", "min_depth": "余裕 (m)", "max_depth": "最大距離 (m)"},
#   "戻り値": {"result": "count, max_mm, by"}
# }
def penetration(arm, min_depth=0.002, max_depth=0.12):
    """今のポーズで服より外に出ている素肌 (隠した頂点と頭は除く)。
    素肌の頂点から内向きに自分の体より先に服があり、外側には服が無いものを数える。"""
    inf = vb._info(arm)
    # マスクで消した頂点は評価後のメッシュに残らないので、一時的に表示を切る
    masks = [m for o in vb.meshes(arm) for m in o.modifiers if m.name == "vrb_mask" and m.show_viewport]
    for m in masks:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    total, deepest, by = 0, 0.0, {}
    # Body の素肌だけを数える
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        for depth, kind in _exposed_skin(o, dg, inf, masks, min_depth, max_depth):
            total += 1
            deepest = max(deepest, depth)
            by[kind] = by.get(kind, 0) + 1
    # 切ったマスクを元に戻す
    for m in masks:
        m.show_viewport = True
    return {"count": total, "max_mm": round(deepest * 1000, 1), "by": by}


# ---------------------------------------------------------------- 確認画像
# {
#   "責務": {"cover_hips": "確認画像用に腰まわりの素肌を濃色にする"},
#   "処理": ["濃色の材質を用意して腰の面に割り当てる"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def cover_hips(arm):
    """確認画像用: 腰まわりの素肌を濃色のインナーにする (下着の描き込みを写さない)。"""
    inf = vb._info(arm)
    lv = inf["lv"]
    mat = bpy.data.materials.get("vrb_inner")
    if not mat:
        mat = bpy.data.materials.new("vrb_inner")
        mat.use_nodes = True
        nt = mat.node_tree
        # 光の影響を受けない発光シェーダーにする
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (0.012, 0.014, 0.022, 1)
        nt.links.new(em.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").inputs[0])
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        me = o.data
        # 材質を 1 つ足して、末尾の番号を面に割り当てる
        me.materials.append(mat)
        z = vb._get(me, "vrb_base")[:, 2]
        skin = {i for i, s in enumerate(o.material_slots) if s.material and "SKIN" in s.material.name}
        for f in me.polygons:
            # 股の 9cm 下から腰までに収まる面だけ
            if f.material_index in skin and all(lv["crotch"] - 0.09 < z[i] < lv["waist"] for i in f.vertices):
                f.material_index = len(me.materials) - 1
