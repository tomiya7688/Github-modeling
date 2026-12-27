"""素体 (mmd_base.Body / hq_body.HQBody) に骨を入れる (Blender 5.3)。

    import mmd_base as mb, rig
    b = mb.Body(height=1.45, pose=mb.A_POSE)          # hq_body.HQBody でも同じ
    head = mb.Head(b, mb.face_texture("F"))           # 髪や服もここまでに作る
    arm = rig.add_rig(b, scheme="mmd", ik=True)       # 骨 + 素体と全メッシュのウェイト
    rig.wear(arm, b, "maid")                          # 着替え (作って着せてウェイトを付ける)
    rig.bend(arm, "forearm.L", (0, -1, 0), 90)        # 論理名で曲げる (命名方式に依らない)

主な関数::

    add_rig(body, scheme="blender"|"mmd"|"vrchat", ik=False, objects=None,
            preserve_volume=False, hints=None)        # hints: {名前の接頭辞: 論理ボーン名}
    bind(arm, body, objects, hints=None)             # 後から足した服・髪・小物
    wear(arm, body, outfit)                          # mb.wear + bind
    set_scheme(arm, scheme)                          # 名前と腰まわりの親子を切り替える
    add_leg_ik(arm) / remove_leg_ik(arm)
    bone(arm, 論理名) / bend(arm, 論理名, 向き, 度) / twist(arm, 論理名, 度) / reset_pose(arm)
    set_arm_pose(arm, "T" | "A")                     # 腕を T ポーズ / A ポーズに
    joints(body) / body_weights(body)

論理名は scheme="blender" の名前 (hips, spine, chest, neck, head, shoulder.L, upper_arm.L,
forearm.L, hand.L, thumb.01.L, f_index.01.L, thigh.L, shin.L, foot.L, toe.L …)。
L はキャラ自身の左 (+X)。服のウェイトは素体からの転写で、体型・ポーズに追従する。
アドオンとして入れると 3Dビュー > サイドバー(N) > MMD に「骨を入れる」が出る。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.append(HERE)
import mmd_base as mb

bl_info = {"name": "MMD Rig", "author": "Claude", "version": (1, 0, 0), "blender": (5, 0, 0),
           "location": "3Dビュー > サイドバー(N) > MMD", "category": "Rigging"}

SCHEMES = ("blender", "mmd", "vrchat")
SIDES = (("L", 1), ("R", -1))
FINGERS = ("thumb", "f_index", "f_middle", "f_ring", "f_pinky")

# 論理名 -> (MMD, VRChat/Unity Humanoid)。"{s}" を含まない中央の骨
_CENTER = {"root": ("全ての親", "Root"), "center": ("センター", "Center"),
           "hips": ("下半身", "Hips"), "spine": ("上半身", "Spine"), "chest": ("上半身2", "Chest"),
           "neck": ("首", "Neck"), "head": ("頭", "Head")}
# 左右のある骨: 論理名の幹 -> (MMD の 左/右 に続く名前, Unity の Left/Right に続く名前)
_SIDE = {"shoulder": ("肩", "Shoulder"), "upper_arm": ("腕", "UpperArm"),
         "forearm": ("ひじ", "LowerArm"), "hand": ("手首", "Hand"), "thigh": ("足", "UpperLeg"),
         "shin": ("ひざ", "LowerLeg"), "foot": ("足首", "Foot"), "toe": ("つま先", "Toes"),
         "foot_ik": ("足ＩＫ", "FootIK")}
for _f, _jp, _en in zip(FINGERS, ("親指", "人指", "中指", "薬指", "小指"),
                        ("Thumb", "Index", "Middle", "Ring", "Little")):
    for _i, _seg in enumerate(("Proximal", "Intermediate", "Distal")):
        _num = "０１２３"[_i if _f == "thumb" else _i + 1]
        _SIDE[f"{_f}.0{_i + 1}"] = (_jp + _num, _en + _seg)


def bone_name(logical, scheme="blender"):
    """論理名を各命名方式の名前にする。"""
    if scheme == "blender":
        return logical
    i = SCHEMES.index(scheme) - 1
    if logical in _CENTER:
        return _CENTER[logical][i]
    stem, s = logical.rsplit(".", 1)
    return (("左" if s == "L" else "右") if i == 0 else ("Left" if s == "L" else "Right")) + _SIDE[stem][i]


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _step(x, width):
    """x=0 を中心に幅 width でなだらかに 0 -> 1。"""
    return _smooth(x / width + 0.5)


def _is_hq(body):
    return "hq_part" in body.obj.data.attributes


def body_of(obj):
    """素体オブジェクトから Body / HQBody を復元する。"""
    if "hq_part" in obj.data.attributes:
        import hq_body
        return hq_body.HQBody.from_object(obj)
    return mb.Body.from_object(obj)


# ====================================================================
# 関節の位置 (素体の寸法から計算)
# ====================================================================
def _finger_points(body, side):
    """指ごとの 4 点 (付け根, 第2関節, 第1関節, 指先)。素体の手の作り方と同じ式を使う。"""
    k = body.k
    wrist, d, n, t = body.hand_frame(side)
    curl = body.pose["R" if side < 0 else "L"].get("curl", 0.25)
    pt = lambda u, v, w=0.0: wrist + (d * u + t * v + n * w) * k
    out = {}
    if _is_hq(body):
        base_v = [0.0228, 0.0116, 0.0, -0.0116, -0.0222]
        for i, (length, c) in enumerate(((0.041, 0.8), (0.046, 1.0), (0.044, 1.15), (0.035, 1.3))):
            vc = (base_v[i] + base_v[i + 1]) / 2
            pos, ang, s0 = pt(0.052, vc), 0.0, 0.0
            path = [(0.0, pos)]
            for s, bend_ in ((0.14, 0.55), (0.34, 0), (0.42, 0.35), (0.50, 0.40), (0.63, 0),
                             (0.70, 0.35), (0.77, 0.40), (0.90, 0), (0.965, 0)):
                ang += curl * c * bend_
                pos = pos + (d * math.cos(ang) + n * math.sin(ang)) * (length * (s - s0) * k)
                s0 = s
                path.append((s, pos + t * (vc * 0.18 * s * k)))
            at = lambda s: Vector([float(np.interp(s, [p[0] for p in path],
                                                   [p[1][j] for p in path])) for j in range(3)])
            out[FINGERS[i + 1]] = [path[0][1], at(0.44), at(0.72), path[-1][1]]
        pos, s0 = pt(0.026, 0.020), 0.0
        path = [pos]
        for s, a_d, a_t, a_n in ((0.22, 0.62, 0.72, 0.22), (0.45, 0.72, 0.62, 0.28),
                                 (0.55, 0.80, 0.52, 0.30), (0.65, 0.86, 0.40, 0.30),
                                 (0.88, 0.92, 0.28, 0.26), (0.96, 0.92, 0.28, 0.26)):
            axis = (d * a_d + t * a_t + n * (a_n * (0.5 + 2 * curl))).normalized()
            pos = pos + axis * (0.040 * (s - s0) * k)
            s0 = s
            path.append(pos)
        out["thumb"] = [path[0], path[2], path[4], path[6]]
        return out
    for name, v, length, c in (("f_index", 0.0165, 0.050, 0.8), ("f_middle", 0.0055, 0.057, 1.0),
                               ("f_ring", -0.0057, 0.054, 1.15), ("f_pinky", -0.0165, 0.043, 1.3)):
        pos, ang = pt(0.050, v), 0.0
        pts = [pos]
        for j, seg in enumerate((0.45, 0.32, 0.23)):
            ang += curl * c * (0.55 if j == 0 else 0.75)
            pos = pos + (d * math.cos(ang) + n * math.sin(ang) + t * (v * 3.0)) * (length * seg * k)
            pts.append(pos)
        out[name] = pts
    out["thumb"] = [pt(0.008, 0.012), pt(0.026, 0.028, 0.004),
                    pt(0.045, 0.036, 0.008 + curl * 0.01), pt(0.060, 0.038, 0.012 + curl * 0.022)]
    return out


def joints(body):
    """関節の位置。{論理名: (根元, 先, 親の論理名)} を親が先の順で返す (素体ローカル座標)。"""
    p, k, F = body.p, body.k, body.params.foot
    zs = [t[0] for t in body.leg][::-1]
    lx = lambda z: float(np.interp(z, zs, [t[1] for t in body.leg][::-1]))
    ly = lambda z: float(np.interp(z, zs, [t[2] for t in body.leg][::-1]))
    waist, chest, neck, head = p(0, 0.008, 0.915), p(0, 0.008, 1.030), p(0, 0.010, 1.188), p(0, 0.008, 1.262)
    top = Vector((0, head.y, body.chin_z + body.head_h * 0.92))
    out = {"root": (Vector((0, 0, 0)), Vector((0, 0, 0.12 * k)), None),
           "center": (p(0, 0.008, 0.62), p(0, 0.008, 0.74), "root"),
           "hips": (p(0, 0.008, 0.835), waist, "center"),
           "spine": (waist, chest, "hips"),
           "chest": (chest, neck, "spine"),
           "neck": (neck, head, "chest"),
           "head": (head, top, "neck")}
    for s, side in SIDES:
        S, E, W = (body.arm_point(side, t)[0] for t in (0, 1, 2))
        fingers = _finger_points(body, side)
        out[f"shoulder.{s}"] = (p(side * 0.020, 0.008, 1.168), S, "chest")
        out[f"upper_arm.{s}"] = (S, E, f"shoulder.{s}")
        out[f"forearm.{s}"] = (E, W, f"upper_arm.{s}")
        out[f"hand.{s}"] = (W, fingers["f_middle"][0], f"forearm.{s}")
        for f in FINGERS:
            parent = f"hand.{s}"
            for i in range(3):
                name = f"{f}.0{i + 1}.{s}"
                out[name] = (fingers[f][i], fingers[f][i + 1], parent)
                parent = name
        hip = p(side * lx(0.795), ly(0.795), 0.795)
        knee = p(side * lx(0.445), ly(0.445) - 0.004, 0.445)     # わずかに前 (IK の曲がる向き)
        ankle = p(side * body.leg_x, ly(0.085), 0.078)
        fy = lambda y: 0.012 + (y - 0.012) * F
        ball = p(side * body.leg_x, fy(-0.062), 0.016 * F)
        tip = p(side * body.leg_x, fy(-0.104), 0.014 * F)
        out[f"thigh.{s}"] = (hip, knee, "hips")
        out[f"shin.{s}"] = (knee, ankle, f"thigh.{s}")
        out[f"foot.{s}"] = (ankle, ball, f"shin.{s}")
        out[f"toe.{s}"] = (ball, tip, f"foot.{s}")
    return out


DEFORM = [n for n in (["hips", "spine", "chest", "neck", "head"] + [
    f"{stem}.{s}" for s, _ in SIDES for stem in _SIDE if stem != "foot_ik"])]
IDX = {n: i for i, n in enumerate(DEFORM)}


# ====================================================================
# 素体のウェイト
# ====================================================================
def _coords(obj, to_local):
    n = len(obj.data.vertices)
    co = np.empty(n * 3)
    obj.data.vertices.foreach_get("co", co)
    M = np.array(to_local @ obj.matrix_world)
    return co.reshape(n, 3) @ M[:3, :3].T + M[:3, 3]


def _seg_dist(P, a, b):
    """点群 P と線分 ab の (距離, 線分上の割合)。"""
    a, b = np.array(a), np.array(b)
    ab = b - a
    t = np.clip((P - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * ab, axis=1), t


def _unit(v):
    return np.array(v.normalized())


def body_weights(body):
    """素体の頂点ごとのウェイト (頂点数 x len(DEFORM))。合計 1、影響は最大 4 本。"""
    obj, k = body.obj, body.k
    P = _coords(obj, obj.matrix_world.inverted())
    Q = P / k                                   # 基準単位
    x, y, z = Q.T
    n = len(P)
    W = np.zeros((n, len(DEFORM)))
    J = joints(body)
    zt = [t[0] for t in body.torso]
    half, front, back = (np.interp(z, zt, [t[i] for t in body.torso]) for i in (1, 2, 3))

    # 胴と脚の表面からの距離 (外が正)
    depth = np.where(y < 0, front, back)
    d_torso = (np.hypot(x / half, y / depth) - 1) * np.minimum(half, depth)
    d_torso = np.hypot(np.maximum(d_torso, 0), np.maximum(np.maximum(zt[0] - z, z - 1.215), 0)) \
        + np.minimum(d_torso, 0) * ((z > zt[0]) & (z < 1.215))
    lz = [t[0] for t in body.leg][::-1]
    zc = np.clip(z, lz[0], lz[-1])
    lx, ly, rx = (np.interp(zc, lz, [t[i] for t in body.leg][::-1]) for i in (1, 2, 3))
    d_leg = np.hypot(np.hypot(np.abs(x) - lx, y - ly) - rx, np.maximum(z - lz[-1], 0))

    arm = {}
    for s, side in SIDES:
        S, E, Wr = (J[f"{b}.{s}"][0] for b in ("upper_arm", "forearm", "hand"))
        hand_d = body.hand_frame(side)[1]
        d_arm = np.full(n, 9.0)
        for t0, t1 in ((0.10, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0)):
            a, b = body.arm_point(side, t0)[0], body.arm_point(side, t1)[0]
            d, t = _seg_dist(P, a, b)
            r0, r1 = body.arm_radius(t0), body.arm_radius(t1)
            d_arm = np.minimum(d_arm, (d - r0 - (r1 - r0) * t) / k)
        d, _ = _seg_dist(P, Wr, Wr + hand_d * (0.10 * k))
        d_arm = np.minimum(d_arm, d / k - 0.036)
        up = _unit(E - S)
        u = (P - np.array(S)) @ up / k
        member = _step(np.minimum(d_torso, d_leg) - d_arm, 0.016)
        a_w = member * _step(u - 0.004, 0.070)
        a_w *= (x * side > 0)
        elbow = _unit((E - S).normalized() + (Wr - E).normalized())
        fe = _step((P - np.array(E)) @ elbow / k, 2.2 * body.arm_radius(1.0) / k)
        fw = _step((P - np.array(Wr)) @ _unit((Wr - E).normalized() + hand_d) / k, 0.022)
        arm[s] = a_w
        W[:, IDX[f"upper_arm.{s}"]] = a_w * (1 - fe)
        W[:, IDX[f"forearm.{s}"]] = a_w * fe * (1 - fw)
        hand_w = a_w * fe * fw

        # 指: いちばん近い指の鎖に沿って配る
        chains = _finger_points(body, side)
        dist = np.full((n, 5), 9.0)
        along = np.zeros((n, 5))
        cum = np.zeros((5, 3))
        for fi, f in enumerate(FINGERS):
            pts = chains[f]
            total = 0.0
            for i in range(3):
                a, b = np.array(pts[i]), np.array(pts[i + 1])
                L = np.linalg.norm(b - a)
                ax = (b - a) / L
                t = (P - a) @ ax
                lo = -9.0 if i == 0 else 0.0
                hi = 9.0 if i == 2 else L
                tc = np.clip(t, 0 if i else -0.0, L)
                d = np.linalg.norm(P - a - tc[:, None] * ax, axis=1) / k
                better = d < dist[:, fi]
                dist[better, fi] = d[better]
                along[better, fi] = (total + np.clip(t, lo, hi)[better]) / k
                total += L
                cum[fi, i] = total / k
        best = np.argmin(dist, axis=1)
        for fi, f in enumerate(FINGERS):
            sel = (best == fi) & (dist[:, fi] < 0.017)
            s_ = along[:, fi]
            g0 = _step(s_ - 0.001, 0.010) * sel
            g1 = _step(s_ - cum[fi, 0], 0.009)
            g2 = _step(s_ - cum[fi, 1], 0.008)
            share = hand_w * g0
            W[:, IDX[f"{f}.01.{s}"]] += share * (1 - g1)
            W[:, IDX[f"{f}.02.{s}"]] += share * g1 * (1 - g2)
            W[:, IDX[f"{f}.03.{s}"]] += share * g1 * g2
            hand_w = hand_w - share
        W[:, IDX[f"hand.{s}"]] = hand_w

    rest = 1 - np.clip(arm["L"] + arm["R"], 0, 1)

    # 脚の付け根: 股から腰骨の外側へ斜めに切る。おしり側は腰に残す
    ax_ = np.abs(x)
    line = 0.762 + 0.45 * np.minimum(ax_, 0.12) - 0.018 * _step(y - 0.02, 0.05)
    leg = _step(line - z, 0.125)
    leg *= 1 - (1 - _smooth(ax_ / 0.040)) * _step(z - 0.715, 0.06)
    leg *= rest
    left = _step(x, 0.022)
    knee_w = 2.4 * float(np.interp(0.445, lz, [t[3] for t in body.leg][::-1]))
    fk = _step(0.445 - z, knee_w)
    fa = _step(0.088 - z, 0.034)
    ball_y = J["toe.L"][0].y / k
    ft = _step(ball_y - y, 0.022) * (z < 0.07)
    for s, _ in SIDES:
        lw = leg * (left if s == "L" else 1 - left)
        W[:, IDX[f"thigh.{s}"]] = lw * (1 - fk)
        W[:, IDX[f"shin.{s}"]] = lw * fk * (1 - fa)
        W[:, IDX[f"foot.{s}"]] = lw * fk * fa * (1 - ft)
        W[:, IDX[f"toe.{s}"]] = lw * fk * fa * ft

    # 胴・首・頭
    t = np.clip(rest - leg, 0, 1)
    s1 = _step(z - 0.918, 0.085)
    s2 = _step(z - 1.035, 0.085)
    s3 = _step(z - 1.200, 0.032) * (1 - _step(ax_ - 0.042, 0.022))
    s4 = _step(z - 1.262, 0.028) * (ax_ < 0.06)
    W[:, IDX["hips"]] = t * (1 - s1)
    W[:, IDX["spine"]] = t * s1 * (1 - s2)
    up_ = t * s1 * s2
    W[:, IDX["neck"]] = up_ * s3 * (1 - s4)
    W[:, IDX["head"]] = up_ * s3 * s4
    upper = up_ * (1 - s3)
    clav = _smooth((ax_ - 0.035) / 0.055) * _step(z - 1.140, 0.065) * 0.85
    for s, side in SIDES:
        W[:, IDX[f"shoulder.{s}"]] = upper * clav * (x * side > 0)
    W[:, IDX["chest"]] = upper * (1 - clav)

    W = _relax(obj, W, z, ax_)
    return _limit(W)


def _relax(obj, W, z, ax_):
    """面のつながりに沿ってウェイトをならす (指はならさない)。付け根まわりは多めに。"""
    edges = np.empty(len(obj.data.edges) * 2, int)
    obj.data.edges.foreach_get("vertices", edges)
    a, b = edges.reshape(-1, 2).T
    n = len(W)
    val = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
    hand = [i for name, i in IDX.items() if name.startswith(("hand", "thumb", "f_"))]
    lam = 0.5 * (1 - _smooth(W[:, hand].sum(1) * 2))
    root = ((z > 0.70) & (z < 0.90) & (ax_ < 0.16)) | ((z > 1.06) & (z < 1.22) & (ax_ > 0.06)
                                                        & (ax_ < 0.19))
    for it in range(60):
        acc = np.zeros_like(W)
        np.add.at(acc, a, W[b])
        np.add.at(acc, b, W[a])
        step = lam * (1.0 if it < 8 else root)
        W = W + step[:, None] * (acc / np.maximum(val, 1)[:, None] - W)
    return W


def _limit(W, count=4):
    """影響する骨を count 本までにして合計を 1 にする。"""
    W = np.where(W < 0.004, 0.0, W)
    if W.shape[1] > count:
        cut = -np.sort(-W, axis=1)[:, count - 1:count]
        W = np.where(W < cut, 0.0, W)
    total = W.sum(1, keepdims=True)
    empty = total[:, 0] <= 0
    W[empty, IDX["hips"]] = 1.0
    total[empty] = 1.0
    return W / total


# ====================================================================
# 服・髪・小物
# ====================================================================
class _Source:
    """素体の面とウェイト。一番近い面の点から重心座標で転写する。"""
    def __init__(self, body, W):
        self.W = W
        P = _coords(body.obj, body.obj.matrix_world.inverted())
        self.verts = [Vector(v) for v in P]
        self.polys = [list(p.vertices) for p in body.obj.data.polygons]
        self.all = (BVHTree.FromPolygons(self.verts, self.polys), self.polys)
        self._arm = {}

    def arm(self, s):
        if s not in self._arm:
            cols = [i for n, i in IDX.items() if n.endswith("." + s) and not n.startswith(
                ("thigh", "shin", "foot", "toe", "shoulder"))]
            strong = self.W[:, cols].sum(1) > 0.5
            polys = [p for p in self.polys if all(strong[i] for i in p)]
            self._arm[s] = (BVHTree.FromPolygons(self.verts, polys), polys)
        return self._arm[s]

    def at(self, points, tree=None):
        bvh, polys = tree or self.all
        out, dist = np.zeros((len(points), self.W.shape[1])), np.zeros(len(points))
        for j, p in enumerate(points):
            loc, _, f, d = bvh.find_nearest(Vector(p))
            ids = polys[f]
            w = poly_3d_calc([self.verts[i] for i in ids], loc)
            out[j] = np.array(w) @ self.W[ids]
            dist[j] = d
        return out, dist


def _components(obj):
    """連結部品ごとの頂点番号。"""
    parent = list(range(len(obj.data.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in obj.data.edges:
        a, b = (find(i) for i in e.vertices)
        if a != b:
            parent[a] = b
    out = {}
    for i in range(len(parent)):
        out.setdefault(find(i), []).append(i)
    return [np.array(v) for v in out.values()]


def _torso_by_height(z):
    W = np.zeros((len(z), len(DEFORM)))
    s1, s2 = _step(z - 0.918, 0.085), _step(z - 1.035, 0.085)
    W[:, IDX["hips"]] = 1 - s1
    W[:, IDX["spine"]] = s1 * (1 - s2)
    W[:, IDX["chest"]] = s1 * s2
    return W


def _skirt(Q):
    """広がる裾: 腰と両腿を左右になだらかに配り、脚の間で裂けないようにする。

    裾は腿より外にあるので、腿にそのまま従わせると座ったときにめくれ上がる。
    腰と腿を半々ほどにすると腿の上に掛かる形になる。
    """
    x, y, z = Q.T
    rear = _step(y - 0.01, 0.14)
    share = _smooth((0.895 - z) / 0.14) * (0.53 - 0.18 * rear)
    left = _step(x, 0.10)
    W = _torso_by_height(z) * (1 - share)[:, None]
    W[:, IDX["thigh.L"]] += share * left
    W[:, IDX["thigh.R"]] += share * (1 - left)
    return W


def _hair(Q):
    """髪: あごより上は頭、下へ垂れる分は胴へ移す (腕や脚には付けない)。"""
    z = Q[:, 2]
    head = _smooth((z - 1.02) / 0.23)[:, None]
    W = _torso_by_height(z) * (1 - head)
    W[:, IDX["head"]] += head[:, 0]
    return W


def _kind_weights(obj, body, src, hint, comps, W, pool):
    """obj の部品 comps のウェイトを W に書き込む。pool は固定済みの (点, ウェイト)。"""
    k = body.k
    to_local = body.obj.matrix_world.inverted()
    P = _coords(obj, to_local)
    Q = P / k
    if hint:
        for comp in comps:
            W[comp] = 0.0
            W[comp, IDX[hint]] = 1.0
            pool.append((P[comp], W[comp]))
        return
    hairy = any("Hair" in c.name for c in obj.users_collection) or "Hair" in obj.name
    for comp in comps:
        p, q = P[comp], Q[comp]
        c = p.mean(0)
        size = np.linalg.norm(q.max(0) - q.min(0))
        high = c[2] > body.chin_z + 0.04 * k and abs(c[0]) < 0.25 * k and not hairy and size < 0.2
        if p[:, 2].min() > body.chin_z - 0.035 * k or high:
            W[comp] = 0.0
            W[comp, IDX["head"]] = 1.0
            pool.append((p, W[comp]))
            continue
        if hairy:
            W[comp] = _hair(q)
            pool.append((p, W[comp]))
            continue
        side_of = None
        for s, side in SIDES:
            pts = [body.arm_point(side, t)[0] for t in (0.25, 1.0, 2.0)]
            if min(_seg_dist(c[None], a, b)[0][0] for a, b in zip(pts, pts[1:])) < 0.022 * k:
                side_of = s
        tree = src.arm(side_of) if side_of else None
        step = max(1, len(comp) // 300)
        dist = src.at(p[::step], tree)[1] / k
        cq = c / k
        near_other = None
        if size < 0.2 and dist.min() > 0.028 and pool:     # 体から離れた飾り: 付いている物に従う
            PP = np.concatenate([a for a, _ in pool])
            d2 = ((p[::step][:, None] - PP[None, ::3]) ** 2).sum(2)
            i, j = np.unravel_index(np.argmin(d2), d2.shape)
            if math.sqrt(d2[i, j]) / k < dist.min():
                near_other = np.concatenate([w for _, w in pool])[::3][j]
        if near_other is not None:
            W[comp] = near_other
        elif (not side_of and abs(cq[0]) < 0.07 and 0.55 < cq[2] < 0.95 and np.ptp(q[:, 0]) > 0.22
                and dist.max() > 0.035):
            W[comp] = _skirt(q)
        elif size < 0.14:                                  # 小物は1点の値で固める
            W[comp] = src.at(c[None], tree)[0][0]
        elif dist.mean() > 0.045:                          # 大きく離れた物は付け根の値で固める
            near = p[::step][np.argmin(dist)]
            W[comp] = src.at(near[None], tree)[0][0]
        else:
            W[comp] = src.at(p, tree)[0]
        pool.append((p, W[comp]))


def _weigh(arm, body, src, objects, hints, preserve):
    """objects をまとめて処理する。大きい部品から決め、小さい飾りは近くの部品に合わせる。"""
    objs = [o for o in objects if o.type == "MESH" and o != body.obj and o.data.vertices]
    to_local = body.obj.matrix_world.inverted()
    jobs, out, pool = [], [], []
    for n, ob in enumerate(objs):
        P = _coords(ob, to_local)
        out.append(np.zeros((len(P), len(DEFORM))))
        for comp in _components(ob):
            jobs.append((-float(np.linalg.norm(np.ptp(P[comp], axis=0))), n, len(jobs), comp))
    for _, n, _, comp in sorted(jobs, key=lambda j: j[:3]):
        _kind_weights(objs[n], body, src, _hint_for(objs[n], hints), [comp], out[n], pool)
    for ob, W in zip(objs, out):
        _apply(arm, ob, _limit(W), preserve)



def _apply(arm, obj, W, preserve):
    scheme = arm["scheme"]
    obj.vertex_groups.clear()
    for i, name in enumerate(DEFORM):
        col = np.round(W[:, i], 5)
        used = np.nonzero(col)[0]
        if not len(used):
            continue
        g = obj.vertex_groups.new(name=bone_name(name, scheme))
        for v in np.unique(col[used]):
            g.add(np.nonzero(col == v)[0].tolist(), float(v), "REPLACE")
    mod = next((m for m in obj.modifiers if m.type == "ARMATURE"), None)
    mod = mod or obj.modifiers.new("Rig", "ARMATURE")
    mod.object = arm
    mod.use_deform_preserve_volume = preserve
    line = obj.modifiers.find("Outline")
    if line >= 0 and obj.modifiers.find(mod.name) > line:     # 輪郭線は変形の後
        obj.modifiers.move(obj.modifiers.find(mod.name), line)
    if obj.parent != arm:
        M = obj.matrix_world.copy()
        obj.parent = arm
        obj.matrix_parent_inverse = arm.matrix_world.inverted()
        obj.matrix_world = M


def _hint_for(obj, hints):
    if "rig_bone" in obj:
        return obj["rig_bone"]
    base = obj.name.split(".")[0]
    return (hints or {}).get(base)


def bind(arm, body, objects, hints=None, preserve_volume=None):
    """服・髪・小物にウェイトを付ける (素体からの転写と規則)。

    hints: {オブジェクト名 (.001 を除く): 論理ボーン名} で1本の骨に固定する。
    ob["rig_bone"] = "hand.R" でも指定できる。
    """
    preserve = bool(arm.get("preserve", 0)) if preserve_volume is None else preserve_volume
    bpy.context.view_layer.update()
    _weigh(arm, body, _Source(body, body_weights(body)), objects, hints, preserve)


# ====================================================================
# 骨を作る
# ====================================================================
def _edit(arm, fn):
    view = bpy.context.view_layer
    old = view.objects.active
    if old and old.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    view.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn(arm.data.edit_bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view.objects.active = old or arm


def add_rig(body, scheme="blender", ik=False, objects=None, preserve_volume=False, hints=None,
            corrective=True, name="Rig"):
    """素体に骨を入れ、素体と objects (省略時はシーンの全メッシュ) にウェイトを付ける。

    preserve_volume: デュアルクォータニオン変形 (Blender 専用)。腕上げで肩がふくらむので既定は切。
    """
    if scheme not in SCHEMES:
        raise ValueError(f"scheme は {SCHEMES} のいずれか")
    J = joints(body)
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.update()
    arm.matrix_world = body.obj.matrix_world.copy()
    arm["scheme"], arm["preserve"] = "blender", int(preserve_volume)
    arm["mmd_rig_body"] = body.obj.name

    def make(eb):
        for bname, (head, tail, parent) in J.items():
            b = eb.new(bname)
            b.head, b.tail = head, tail
            b.align_roll(Vector((0, 0, 1)) if bname.startswith(("foot", "toe")) else Vector((0, -1, 0)))
            if parent:
                b.parent = eb[parent]
                b.use_connect = (b.head - eb[parent].tail).length < 1e-6 and not bname.startswith(
                    ("thumb", "f_"))
            b.use_deform = bname not in ("root", "center")

    _edit(arm, make)
    data.display_type = "OCTAHEDRAL"
    arm.show_in_front = True
    bpy.context.view_layer.update()
    W = body_weights(body)
    _apply(arm, body.obj, W, preserve_volume)
    if corrective:
        _corrective(body.obj)
    if objects is None:
        objects = [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]
    _weigh(arm, body, _Source(body, W), objects, hints, preserve_volume)
    set_scheme(arm, scheme)
    if ik:
        add_leg_ik(arm)
    return arm


def _corrective(obj):
    """曲げた所 (脚の付け根・ひじ) のしわをならす。Blender 専用で、書き出しには入らない。"""
    m = obj.modifiers.new("RigSmooth", "CORRECTIVE_SMOOTH")
    m.factor, m.iterations, m.scale = 0.6, 16, 1.0
    m.smooth_type = "LENGTH_WEIGHTED"
    m.use_pin_boundary = False
    line = obj.modifiers.find("Outline")
    if line >= 0:
        obj.modifiers.move(obj.modifiers.find(m.name), line)


def set_scheme(arm, scheme):
    """命名方式を切り替える。頂点グループ名と腰まわりの親子も合わせる。

    mmd: 全ての親→センター→下半身(下向き)/上半身、 vrchat: Hips が根元 (Root/Center なし)、
    blender: root→center→hips→spine。ポーズは消してから呼ぶ。
    """
    if scheme not in SCHEMES:
        raise ValueError(f"scheme は {SCHEMES} のいずれか")
    had_ik = any(c.type == "IK" for pb in arm.pose.bones for c in pb.constraints)
    remove_leg_ik(arm)
    reset_pose(arm)
    old = arm["scheme"]
    body = body_of(bpy.data.objects[arm["mmd_rig_body"]])
    J = joints(body)
    logical = [n for n in J if bone_name(n, old) in arm.data.bones]
    ren = {bone_name(n, old): bone_name(n, scheme) for n in logical}
    meshes = [o for o in bpy.data.objects
              if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]
    groups = [(g, ren.get(g.name, g.name)) for o in meshes for g in o.vertex_groups]
    for old_name, new_name in ren.items():
        arm.data.bones[old_name].name = new_name
    for g, new_name in groups:
        if g.name != new_name:
            g.name = new_name
    arm["scheme"] = scheme
    N = lambda n: bone_name(n, scheme)

    def fix(eb):
        def get(n):
            if N(n) not in eb:
                b = eb.new(N(n))
                b.head, b.tail = J[n][0], J[n][1]
                b.align_roll(Vector((0, -1, 0)))
                b.use_deform = False
            return eb[N(n)]

        hips, spine = eb[N("hips")], eb[N("spine")]
        spine.use_connect = False
        waist, low = J["spine"][0], J["hips"][0]
        if scheme == "vrchat":
            hips.parent = None
            for n in ("center", "root"):
                if N(n) in eb:
                    eb.remove(eb[N(n)])
        else:
            get("center").parent = get("root")
            hips.parent = get("center")
        if scheme == "mmd":                      # 下半身は腰から下向き
            hips.head, hips.tail = waist, low
            spine.parent = get("center")
        else:
            hips.head, hips.tail = low, waist
            spine.parent = hips
            spine.use_connect = True
        hips.align_roll(Vector((0, -1, 0)))

    _edit(arm, fix)
    if had_ik:
        add_leg_ik(arm)


def add_leg_ik(arm):
    """足の IK (ひざ-足の2本)。足首の向きは IK の骨に従う。"""
    scheme = arm["scheme"]
    N = lambda n: bone_name(n, scheme)

    def make(eb):
        for s, _ in SIDES:
            foot = eb[N(f"foot.{s}")]
            b = eb.get(N(f"foot_ik.{s}")) or eb.new(N(f"foot_ik.{s}"))
            b.head, b.tail, b.roll = foot.head, foot.tail, foot.roll
            b.parent = eb.get(N("root"))
            b.use_deform = False

    _edit(arm, make)
    for s, _ in SIDES:
        shin, foot = arm.pose.bones[N(f"shin.{s}")], arm.pose.bones[N(f"foot.{s}")]
        c = shin.constraints.new("IK")
        c.target, c.subtarget, c.chain_count = arm, N(f"foot_ik.{s}"), 2
        r = foot.constraints.new("COPY_ROTATION")
        r.target, r.subtarget = arm, N(f"foot_ik.{s}")


def remove_leg_ik(arm):
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            if c.type in ("IK", "COPY_ROTATION"):
                pb.constraints.remove(c)
    names = [bone_name(f"foot_ik.{s}", arm["scheme"]) for s, _ in SIDES]
    if any(n in arm.data.bones for n in names):
        _edit(arm, lambda eb: [eb.remove(eb[n]) for n in names if n in eb])


def wear(arm, body, outfit):
    """mb.wear で着せて、服にウェイトを付ける。何度呼んでもよい。"""
    col = mb.wear(body, outfit)
    bind(arm, body, list(col.objects))
    return col


# ====================================================================
# ポーズ
# ====================================================================
def bone(arm, logical):
    return arm.pose.bones[bone_name(logical, arm["scheme"])]


def rotate(arm, logical, axis, degrees):
    """骨の根元を中心に、アーマチュア座標の axis まわりに回す。親から順に呼ぶ。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    h = pb.head.copy()
    R = Matrix.Rotation(math.radians(degrees), 4, Vector(axis).normalized())
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()


def bend(arm, logical, toward, degrees):
    """骨の先を toward の向きへ degrees 度曲げる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    d = (pb.tail - pb.head).normalized()
    axis = d.cross(Vector(toward).normalized())
    if axis.length > 1e-5:
        rotate(arm, logical, axis, degrees)


def twist(arm, logical, degrees):
    """骨の軸まわりにひねる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    rotate(arm, logical, pb.tail - pb.head, degrees)


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def _aim(arm, logical, direction, start=None, goal=None):
    """骨を direction へ向ける。start/goal (レスト時と目標の手のひらの向き) があればひねりも合わせる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    d = Vector(direction).normalized()
    q = (pb.tail - pb.head).normalized().rotation_difference(d)
    if q.angle > 1e-5:
        rotate(arm, logical, q.axis, math.degrees(q.angle))
    if start is None:
        return
    delta = pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()
    now = delta @ Vector(start)
    now, want = (v - d * v.dot(d) for v in (now, Vector(goal)))
    if now.length > 1e-5 and want.length > 1e-5:
        angle = math.atan2(now.cross(want).dot(d), now.dot(want))
        if abs(angle) > 1e-4:
            rotate(arm, logical, d, math.degrees(angle))


def set_arm_pose(arm, style="T"):
    """腕を T ポーズ (水平・手のひら下) か A ポーズ (mb.A_POSE) にする。腕以外は変えない。

    ポーズとして付けるので、レストポーズと頂点は素体を作ったときのまま。
    """
    if style not in ("T", "A"):
        raise ValueError('style は "T" か "A"')
    body = body_of(bpy.data.objects[arm["mmd_rig_body"]])
    for s, _ in SIDES:
        for stem in ("shoulder", "upper_arm", "forearm", "hand"):
            bone(arm, f"{stem}.{s}").matrix_basis = Matrix.Identity(4)
    for s, side in SIDES:
        _, hand_dir, palm, _ = body.hand_frame(side)
        rest = arm.data.bones[bone_name(f"hand.{s}", arm["scheme"])]
        offset = (rest.tail_local - rest.head_local).normalized()   # 手の骨と指の向きのずれ
        if style == "T":
            out = Vector((side, 0, 0))
            _aim(arm, f"upper_arm.{s}", out)
            _aim(arm, f"forearm.{s}", out)
            _aim(arm, f"hand.{s}", hand_dir.rotation_difference(out) @ offset, palm, (0, 0, -1))
        else:
            h = mb.A_POSE["L" if side > 0 else "R"]
            sh, el, wr = (Vector(v) for v in h["arm"])
            _aim(arm, f"upper_arm.{s}", el - sh)
            _aim(arm, f"forearm.{s}", wr - el)
            want = Vector(h["hand_dir"]).normalized()
            _aim(arm, f"hand.{s}", hand_dir.rotation_difference(want) @ offset, palm, h["palm"])
    bpy.context.view_layer.update()


# ====================================================================
# Blender の画面
# ====================================================================
class MMD_OT_add_rig(bpy.types.Operator):
    """選んだ素体に骨を入れ、服や髪にもウェイトを付ける"""
    bl_idname = "mmd.add_rig"
    bl_label = "骨を入れる"
    bl_options = {"REGISTER", "UNDO"}
    scheme: bpy.props.EnumProperty(name="ボーン名", items=[
        ("blender", "Blender (.L/.R)", ""), ("mmd", "MMD (日本語)", ""),
        ("vrchat", "VRChat / Unity", "")])
    ik: bpy.props.BoolProperty(name="足の IK", default=False)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and mb._active_body(context) is not None

    def execute(self, context):
        ob = mb._active_body(context)
        if any(m.type == "ARMATURE" for m in ob.modifiers):
            self.report({"ERROR"}, "この素体には骨が入っています")
            return {"CANCELLED"}
        meshes = [o for o in context.scene.objects if o.type == "MESH"
                  and (o == ob or not any(m.type == "ARMATURE" for m in o.modifiers))
                  and (o == ob or "mmd_body" not in o)]
        add_rig(body_of(ob), self.scheme, self.ik, objects=meshes)
        return {"FINISHED"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


class MMD_OT_arm_pose(bpy.types.Operator):
    """腕を T ポーズ / A ポーズにする"""
    bl_idname = "mmd.arm_pose"
    bl_label = "腕のポーズ"
    bl_options = {"REGISTER", "UNDO"}
    style: bpy.props.EnumProperty(name="ポーズ", items=[("T", "T ポーズ", ""), ("A", "A ポーズ", "")])

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_rig(context) is not None

    def execute(self, context):
        set_arm_pose(_active_rig(context), self.style)
        return {"FINISHED"}


def _active_rig(context):
    ob = context.active_object
    while ob and "mmd_rig_body" not in ob:
        ob = ob.parent
    return ob or next((o for o in context.scene.objects if "mmd_rig_body" in o), None)


class MMD_PT_rig(bpy.types.Panel):
    bl_label = "MMD 骨"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD"

    def draw(self, context):
        self.layout.operator("mmd.add_rig")
        row = self.layout.row()
        row.operator("mmd.arm_pose", text="T ポーズ").style = "T"
        row.operator("mmd.arm_pose", text="A ポーズ").style = "A"


_CLASSES = (MMD_OT_add_rig, MMD_OT_arm_pose, MMD_PT_rig)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
