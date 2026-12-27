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
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

import vr_body as vb

X, Y, Z = "X", "Y", "Z"
_ARMS_DOWN = {"L_UpperArm": [(Y, -68)], "R_UpperArm": [(Y, 68)]}


def _p(**bones):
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
def _chains(arm):
    """スカート骨の列 [[根, ..., 先端], ...]。"""
    sk = [b for b in arm.data.bones if any(k in b.name for k in vb.SKIRT)]
    out = []
    for b in sk:
        if b.parent in sk:
            continue
        chain = [b]
        while True:
            nxt = [c for c in chain[-1].children if c in sk]
            if not nxt:
                break
            chain.append(nxt[0])
        out.append([c.name for c in chain])
    return out


def setup_skirt(arm):
    """スカート骨が 1 段だけの土台 (Sendagaya) を、腰 (Hips) の子の 2 段にしてウェイトを塗り直す。
    3 段ある土台は元の骨組みの方が突き抜けが少ないので変えない。"""
    if arm.get("vrb_skirt"):
        return _chains(arm)
    if any(len(c) != 2 for c in _chains(arm)):
        return _chains(arm)
    params = dict(arm["vrb_params"])
    clear_pose(arm)
    vb.reset(arm)
    chains = _chains(arm)
    if not chains:
        return []
    inf = vb._info(arm)
    info = []                                  # (根, 中間, 先端, 方位角)
    cloth = []
    for o in vb.meshes(arm):
        d = inf["drape"][o.name]
        cloth += [o.data.vertices[i].co.copy() for i in np.nonzero(d > 0.99)[0]]
    co = np.array(cloth)
    hem = co[:, 2].min()
    top = min(inf["lv"]["hip"] + 0.13, co[:, 2].max())
    cy = float((co[:, 1].max() + co[:, 1].min()) / 2)
    ang = np.arctan2(co[:, 0], co[:, 1] - cy)
    rad = np.hypot(co[:, 0], co[:, 1] - cy)

    def point(a, z):
        near = (np.abs(np.angle(np.exp(1j * (ang - a)))) < 0.3) & (np.abs(co[:, 2] - z) < 0.04)
        r = rad[near].max() if near.any() else rad.max()
        return Vector((r * math.sin(a), cy + r * math.cos(a), z))

    for c in chains:
        h = arm.data.bones[c[0]].head_local
        a = math.atan2(h.x, h.y - cy)
        root = top - 0.04
        info.append((c, a, point(a, root), point(a, (root + hem) / 2), point(a, hem)))

    vl = bpy.context.view_layer
    vl.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for c in chains:
        eb[c[0]].use_connect = False
        eb[c[0]].parent = eb["J_Bip_C_Hips"]
    new = []
    for c, a, p0, p1, p2 in info:
        r, end = eb[c[0]], eb[c[1]]
        mid = eb.new(c[0] + "2")
        r.head, r.tail = p0, p1
        mid.head, mid.tail, mid.parent = p1, p2, r
        end.parent = mid
        end.head, end.tail = p2, p2 + Vector((0, 0, -0.03))
        new.append((c[0], mid.name, c[1], p0, p1, p2))
    bpy.ops.object.mode_set(mode="OBJECT")

    for c0, mid, end, p0, p1, p2 in new:
        for n, p in ((c0, p0), (mid, p1), (end, p2)):
            arm.data.bones[n]["vrb_head"] = list(p)
    _reweight(arm, inf, info, top)
    arm["vrb_skirt"] = True
    vb._cache.clear()
    vb.apply(arm, height=params.pop("height"), **params)
    return _chains(arm)


def _reweight(arm, inf, info, top):
    order = sorted(info, key=lambda t: t[1])
    angles = [t[1] for t in order]
    mid_z = order[0][3].z
    cy = sum(t[2].y for t in order) / len(order)
    for o in vb.meshes(arm):
        d = inf["drape"][o.name]
        ids = np.nonzero(d > 0.99)[0]
        if not len(ids):
            continue
        g = {n: o.vertex_groups.get(n) or o.vertex_groups.new(name=n)
             for t in order for n in (t[0][0], t[0][0] + "2")}
        g["J_Bip_C_Hips"] = o.vertex_groups["J_Bip_C_Hips"]
        for i in ids:
            v = o.data.vertices[int(i)]
            keep = {}
            for e in v.groups:
                n = o.vertex_groups[e.group].name
                if "UpperLeg" not in n and not any(k in n for k in vb.SKIRT):
                    keep[n] = e.weight
            for e in [e.group for e in v.groups]:
                o.vertex_groups[e].remove([int(i)])
            t = float(vb._smooth((top - v.co.z) / 0.045))
            s = float(vb._smooth((v.co.z - mid_z) / 0.09 + 0.5))   # 1 = 上の段
            a = math.atan2(v.co.x, v.co.y - cy)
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
            total = sum(keep.values())
            if total <= 0:
                keep, total = {"J_Bip_C_Hips": 1.0}, 1.0
            for n, w in keep.items():
                if (1 - t) * w > 0:
                    o.vertex_groups[n].add([int(i)], (1 - t) * w / total, "ADD")
            for chain, share in ((order[k - 1], 1 - f), (order[k], f)):
                for n, w in ((chain[0][0], t * share * s), (chain[0][0] + "2", t * share * (1 - s))):
                    if w > 0:
                        g[n].add([int(i)], w, "ADD")


def _leg_points(arm):
    """脚を球の列で近似 [(位置, 半径)]。"""
    m = vb.measure(arm)
    r = {n: m[n] / 100 / math.tau for n in ("thigh_upper", "thigh_lower", "shin")}
    pts = []
    for s in "LR":
        hip, knee, ankle = (arm.pose.bones[f"J_Bip_{s}_{n}"].head.copy()
                            for n in ("UpperLeg", "LowerLeg", "Foot"))
        for t in np.linspace(0, 1, 14):
            pts.append((hip.lerp(knee, t), r["thigh_upper"] * (1 - t) + r["thigh_lower"] * t))
        for t in np.linspace(0.1, 0.9, 8):
            pts.append((knee.lerp(ankle, t), r["shin"] * (1 - 0.4 * t)))
    return pts


def solve_skirt(arm, legs=None, margin=0.025):
    """setup_skirt 済みのスカート骨を、脚の外側を通るところまで外へ開く。"""
    chains = _chains(arm)
    if not chains or not arm.get("vrb_skirt"):
        return
    vl = bpy.context.view_layer
    for c in chains:
        for n in c:
            arm.pose.bones[n].matrix_basis = Matrix()
    vl.update()
    legs = legs or _leg_points(arm)
    hips = arm.pose.bones["J_Bip_C_Hips"]
    rh = (hips.matrix @ hips.bone.matrix_local.inverted()).to_quaternion()
    gravity = rh.inverted() @ Vector((0, 0, -1))
    down = (Vector((0, 0, -1)) * 0.6 + gravity * 0.4).normalized()
    axis_y = hips.bone.head_local.y
    lift = {}                                  # (左右, 前/横) の持ち上がり角。隣の列がつられる
    for c in chains * 2:                       # 2 巡目で隣の列の角度を反映する
        side = "_L_" if "_L_" in c[0] else "_R_"
        part = "Front" if "Front" in c[0] else "Side" if "Side" in c[0] else "Back"
        bones = [arm.data.bones[n] for n in c]
        total = sum((b.head_local - a.head_local).length for a, b in zip(bones, bones[1:]))
        h0 = bones[0].head_local
        # 開く向きは前・後・横に固定 (斜めに開くと裾が腿から左右へ逃げる)
        if "Front" in c[0]:
            out = Vector((0, 1, 0))
        elif "Back" in c[0]:
            out = Vector((0, -1, 0))
        else:
            out = Vector((math.copysign(1, h0.x), 0, 0))
        n_ = (out - down * out.dot(down)).normalized()
        tan = down.cross(n_)
        used = 0.0
        for a, b in zip(bones, bones[1:]):
            pb = arm.pose.bones[a.name]
            seg = b.head_local - a.head_local
            rest = math.atan2(seg.dot(out), -seg.z)
            if seg.length < 1e-5:
                continue
            lateral = seg.dot(tan) / seg.length
            head = pb.head.copy()
            theta = rest
            reach = total - used
            for p, r in legs:
                q = rh.inverted() @ (p - head)
                h, v = q.dot(n_), q.dot(down)
                dist, rr = math.hypot(h, v), r + margin * (2.0 if part == "Side" else 1.0)
                if abs(q.dot(tan)) < r + 0.05 and r * 0.8 < dist < reach + r:
                    # 球に外側から接する角度
                    a_ = math.atan2(h, v) + math.asin(min(rr / dist, 1.0))
                    if a_ < 2.6:
                        theta = max(theta, a_)
            theta = min(theta, 2.4)
            if a.name == c[0] and part != "Back":
                lift[side, part] = max(0.0, theta - rest)
            aim = down * math.cos(theta) + n_ * math.sin(theta) + tan * lateral * max(0.0, math.cos(theta))
            # 横は前に、前と後ろは横につられて傾く (列の間から脚が抜けないように)
            phi = 0.6 * lift.get((side, "Front" if part == "Side" else "Side"), 0.0)
            if phi > 0:
                way = Vector((0, 1, 0)) if part == "Side" else Vector((math.copysign(1, h0.x), 0, 0))
                way = (way - down * way.dot(down)).normalized()
                aim = (down * math.cos(phi) + way * math.sin(phi)) * math.cos(theta) + n_ * math.sin(theta)
            target = rh @ aim.normalized()
            base = rh @ a.matrix_local.to_quaternion()
            q = (rh @ seg.normalized()).rotation_difference(target)
            pb.matrix = Matrix.LocRotScale(head, q @ base, None)
            vl.update()
            used += seg.length


# ---------------------------------------------------------------- ポーズ
def clear_pose(arm):
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()


def _rotations(arm, name):
    out = {}
    for bone, turns in POSES[name].items():
        n = "J_Bip_" + bone
        q = Quaternion()
        for axis, deg in turns:
            v = Vector((axis == X, axis == Y, axis == Z))
            q = Quaternion(v, math.radians(deg)) @ q
        rest = arm.data.bones[n].matrix_local.to_quaternion()
        out[n] = rest.inverted() @ q @ rest
    return out


def _set(arm, rots, skirt):
    """回転を当て、足が床に付くよう腰を上下し、スカートを解く。"""
    clear_pose(arm)
    for n, q in rots.items():
        pb = arm.pose.bones[n]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = q
    bpy.context.view_layer.update()
    feet = [arm.pose.bones[f"J_Bip_{s}_Foot"] for s in "LR"]
    drop = min(f.head.z for f in feet) - min(f.bone.head_local.z for f in feet)
    hips = arm.pose.bones["J_Bip_C_Hips"]
    hips.location = hips.bone.matrix_local.to_quaternion().inverted() @ Vector((0, 0, -drop))
    bpy.context.view_layer.update()
    if skirt:
        solve_skirt(arm)


def pose(arm, name="stand", skirt=True):
    _set(arm, _rotations(arm, name), skirt)


def animate(arm, names=None, step=12, skirt=True):
    """ポーズを順につないで全フレームにキーを打つ。戻り値は最終フレーム。"""
    names = names or list(POSES) + ["stand"]
    keys = [_rotations(arm, n) for n in names]
    used = sorted({b for k in keys for b in k})
    baked = used + ["J_Bip_C_Hips"] + [n for c in _chains(arm) for n in c[:-1]]
    arm.animation_data_clear()
    frame = 1
    for i in range(len(keys) - 1):
        for f in range(step + (i == len(keys) - 2)):
            t = float(vb._smooth(f / step))
            rots = {b: keys[i].get(b, Quaternion()).slerp(keys[i + 1].get(b, Quaternion()), t) for b in used}
            _set(arm, rots, skirt)
            local = {n: arm.pose.bones[n].matrix_basis.to_quaternion() for n in baked}
            loc = arm.pose.bones["J_Bip_C_Hips"].location.copy()
            for n, q in local.items():
                pb = arm.pose.bones[n]
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=frame)
            hips = arm.pose.bones["J_Bip_C_Hips"]
            hips.location = loc
            hips.keyframe_insert("location", frame=frame)
            frame += 1
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frame - 1
    return frame - 1


# ---------------------------------------------------------------- 素体を隠す
def mask_body(arm, rings=2):
    """体に密着する服 (スカート以外) の下の素肌を隠す。縁から rings 頂点ぶんは残す。"""
    unmask_body(arm)
    clear_pose(arm)
    inf = vb._info(arm)
    hidden = 0
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        me = o.data
        tri, skin = inf["skin"][o.name]
        drape = inf["drape"][o.name]
        cloth = {i for i, s in enumerate(o.material_slots) if s.material and "CLOTH" in s.material.name}
        me.calc_loop_triangles()
        faces = [t.vertices[:] for t in me.loop_triangles
                 if t.material_index in cloth and drape[list(t.vertices)].max() < 0.5]
        if not faces:
            continue
        tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], faces)
        cover = np.zeros(len(me.vertices), bool)
        normals = me.vertex_normals
        for i in skin:
            v, n = me.vertices[int(i)].co, normals[int(i)].vector
            cover[i] = tree.ray_cast(v + n * 0.0002, n, 0.03)[0] is not None
        for _ in range(rings):      # 開いている側へ広げて縁を残す
            bad = tri[(~cover[tri]).any(1)]
            cover[np.unique(bad)] = False
        ids = [int(i) for i in np.nonzero(cover)[0]]
        if ids:
            o.vertex_groups.new(name="vrb_hide").add(ids, 1.0, "REPLACE")
            m = o.modifiers.new("vrb_mask", "MASK")
            m.vertex_group, m.invert_vertex_group = "vrb_hide", True
            hidden += len(ids)
    vb._cache.clear()
    return hidden


def unmask_body(arm):
    for o in vb.meshes(arm):
        if "vrb_mask" in o.modifiers:
            o.modifiers.remove(o.modifiers["vrb_mask"])
        g = o.vertex_groups.get("vrb_hide")
        if g:
            o.vertex_groups.remove(g)
    vb._cache.clear()


# ---------------------------------------------------------------- 突き抜け
def penetration(arm, min_depth=0.002, max_depth=0.12):
    """今のポーズで服より外に出ている素肌 (隠した頂点と頭は除く)。
    素肌の頂点から内向きに自分の体より先に服があり、外側には服が無いものを数える。"""
    inf = vb._info(arm)
    masks = [m for o in vb.meshes(arm) for m in o.modifiers if m.name == "vrb_mask" and m.show_viewport]
    for m in masks:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    total, deepest, by = 0, 0.0, {}
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        co = [v.co.copy() for v in me.vertices]
        normals = [v.vector.copy() for v in me.vertex_normals]
        me.calc_loop_triangles()
        mats = [s.material.name if s.material else "" for s in o.material_slots]
        cf, cm, sf = [], [], []
        for t in me.loop_triangles:
            name = mats[t.material_index]
            if "CLOTH" in name:
                cf.append(t.vertices[:])
                cm.append(name.split("_")[-3] if name.count("_") > 3 else name)
            elif "SKIN" in name:
                sf.append(t.vertices[:])
        cloth = BVHTree.FromPolygons(co, cf)
        skin = BVHTree.FromPolygons(co, sf)
        g = o.vertex_groups.get("vrb_hide") if masks else None
        head = inf["w"][o.name][:, 1]
        for i in inf["skin"][o.name][1]:
            i = int(i)
            if head[i] > 0.5 or (g and any(e.group == g.index for e in o.data.vertices[i].groups)):
                continue
            p, n = co[i], normals[i]
            hit = cloth.ray_cast(p - n * min_depth, -n, max_depth)
            # 服の面が肌と同じ向き = 服の内側から外へ抜けている (股下や襟の誤検出を除く)
            if hit[0] is not None and cm[hit[2]] != "Bottoms" and hit[3] > 0.015:
                continue                   # 深く抜けるのは脚とスカートだけ。他は別の面の誤検出
            if hit[0] is None or hit[1].dot(n) < 0.3 or cloth.ray_cast(p + n * 0.0002, n, max_depth)[0] is not None:
                continue
            own = skin.ray_cast(p - n * 0.001, -n, max_depth)
            depth = hit[3] + min_depth
            if own[0] is not None and own[3] + 0.001 < depth:
                continue
            total += 1
            deepest = max(deepest, depth)
            by[cm[hit[2]]] = by.get(cm[hit[2]], 0) + 1
        ev.to_mesh_clear()
    for m in masks:
        m.show_viewport = True
    return {"count": total, "max_mm": round(deepest * 1000, 1), "by": by}


# ---------------------------------------------------------------- 確認画像
def cover_hips(arm):
    """確認画像用: 腰まわりの素肌を濃色のインナーにする (下着の描き込みを写さない)。"""
    inf = vb._info(arm)
    lv = inf["lv"]
    mat = bpy.data.materials.get("vrb_inner")
    if not mat:
        mat = bpy.data.materials.new("vrb_inner")
        mat.use_nodes = True
        nt = mat.node_tree
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (0.012, 0.014, 0.022, 1)
        nt.links.new(em.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").inputs[0])
    for o in vb.meshes(arm):
        if not o.name.startswith("Body"):
            continue
        me = o.data
        me.materials.append(mat)
        z = vb._get(me, "vrb_base")[:, 2]
        skin = {i for i, s in enumerate(o.material_slots) if s.material and "SKIN" in s.material.name}
        for f in me.polygons:
            if f.material_index in skin and all(lv["crotch"] - 0.09 < z[i] < lv["waist"] for i in f.vertices):
                f.material_index = len(me.materials) - 1
