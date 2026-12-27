"""高精細版の MMD 風素体 (mmd_base.Body の差し替え)。

    import mmd_base as mb, hq_body as hq
    mb.reset(threads=1)
    b = hq.HQBody(height=1.50, pose=mb.A_POSE)      # 引数は mb.Body と同じ
    head = mb.Head(b, mb.face_texture("F"))         # 顔・髪・衣装の API はそのまま使える

全面が四角面の「かご(cage)」を組み、Catmull-Clark 細分化する。かごは
「細分化後の曲面が設計点を通る」ように自動補正するので、寸法は設計表どおりになる。
穴なし・非多様体辺 0。肌色一色で細部は持たない。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import mmd_base as mb

TAU = math.tau
TORSO, LEG, FOOT_PART, ARM, HAND = range(5)          # 面の部位番号 (属性 hq_part)
SEG = 16                       # 胴の周方向の分割 (0=正面, 4=+X, 8=背面, 12=-X)
# 胴の輪の基準高さ。先頭は股の上、末尾は首の上端 (頭の中に隠れる)
ROWS = [0.782, 0.815, 0.855, 0.900, 0.945, 0.990, 1.030, 1.060, 1.085,
        1.108, 1.135, 1.160, 1.180, 1.196, 1.212, 1.240, 1.275, 1.305]
HOLE = (9, 12)                 # 腕の付け根の穴 (ROWS の添字の範囲)
NECK_Z = 1.240                 # 首を切り分けるときの基準高さ
# 脚の輪の高さ。0.48/0.445/0.41 が膝
LEG_Z = [0.725, 0.690, 0.640, 0.580, 0.520, 0.475, 0.445, 0.415, 0.375, 0.325, 0.260,
         0.190, 0.125, 0.090]
# 足の輪: (甲側の y, z, かかと・底側の y, z, 半幅)。足首→つま先
FOOT = [(-0.012, 0.060, 0.046, 0.052, 0.019),
        (-0.022, 0.048, 0.056, 0.016, 0.022),
        (-0.034, 0.042, 0.034, 0.000, 0.024),
        (-0.058, 0.033, -0.030, 0.000, 0.027),
        (-0.082, 0.027, -0.068, 0.000, 0.027),
        (-0.100, 0.021, -0.096, 0.001, 0.022),
        (-0.108, 0.014, -0.105, 0.004, 0.015)]
# 腕の輪の位置 t (0=肩, 1=肘, 2=手首)
ARM_T = [0.24, 0.40, 0.62, 0.84, 0.93, 1.00, 1.07, 1.20, 1.42, 1.66, 1.86, 1.97]


class _Cage:
    """四角面だけのかごを組み立てる入れ物。頂点は基準座標で持つ。"""
    def __init__(self):
        self.v, self.f = [], []
        self.tags = []                  # 面ごとの (部位, 位置)。服の切り出しに使う
        self.part, self.u = TORSO, None

    def face(self, idx):
        u = self.u if self.u is not None else sum(self.v[i].z for i in idx) / len(idx)
        self.f.append(tuple(idx))
        self.tags.append((self.part, u))

    def vert(self, p):
        self.v.append(Vector(p))
        return len(self.v) - 1

    def ring(self, pts):
        return [self.vert(p) for p in pts]

    def bridge(self, a, b, skip=()):
        n = len(a)
        for i in range(n):
            if i not in skip:
                j = (i + 1) % n
                self.face((a[i], a[j], b[j], b[i]))

    def cap(self, r):
        """偶数点の輪を四角面のはしごでふさぐ。"""
        n = len(r)
        for i in range(n // 2 - 1):
            self.face((r[i], r[i + 1], r[n - 2 - i], r[n - 1 - i]))


def _fit(verts, faces, iters=5):
    """細分化の極限曲面が verts を通るように、かごの頂点を補正する。"""
    T = np.array([tuple(v) for v in verts])
    F = np.array(faces)
    n = len(T)
    edges = np.unique(np.sort(np.concatenate([F[:, [i, (i + 1) % 4]] for i in range(4)]), axis=1),
                      axis=0)
    val = np.zeros(n)
    np.add.at(val, edges.ravel(), 1)
    V = T.copy()
    for _ in range(iters):
        E, D = np.zeros_like(V), np.zeros_like(V)
        np.add.at(E, edges[:, 0], V[edges[:, 1]])
        np.add.at(E, edges[:, 1], V[edges[:, 0]])
        for i in range(4):
            np.add.at(D, F[:, i], V[F[:, (i + 2) % 4]])
        lim = (val[:, None] ** 2 * V + 4 * E + D) / (val * (val + 5))[:, None]
        V += 0.85 * (T - lim)
    return V


def _bump(z, z0, half):
    t = (z - z0) / half
    return (1 - t * t) ** 2 if abs(t) < 1 else 0.0


class HQBody(mb.Body):
    """mb.Body と同じ引数・属性・メソッドを持つ高精細版。subdiv=0 でかごのまま返す。"""

    def __init__(self, params=None, pose=None, skin=(255, 228, 214), name="Body",
                 subdiv=2, **sizes):
        self.subdiv = subdiv
        super().__init__(params, pose, skin, name, **sizes)

    def neck(self):
        """首を切り分ける位置: (中心(実寸), 半径(m))。別の頭を載せるときに使う。"""
        k = self.k
        return Vector((0, 0.009 * k, NECK_Z * k)), 0.0285 * k

    # ---- 胴 ----
    def _torso_target(self, r, c):
        P = self.params
        z = ROWS[r]
        a = TAU * c / SEG
        s, co = math.sin(a), math.cos(a)
        if z > 1.19:                                     # 首まわり
            w, f, b = {1.196: (0.062, 0.028, 0.038), 1.212: (0.034, 0.022, 0.030),
                       1.240: (0.0275, 0.019, 0.037), 1.275: (0.027, 0.021, 0.037),
                       1.305: (0.028, 0.022, 0.038)}[z]
            if z == 1.196:
                w *= P.shoulder
        else:
            w, f, b = self.section(z)
            if z < 0.86:                                 # 腰の張り出しを腿の外形につなぐ
                x_leg, _, rx, _ = self._leg_at(0.745)
                edge = x_leg + rx
                w = max(w, edge * (0.975 if z < 0.80 else 0.99)) if z < 0.83 else (w + edge) / 2
            if 1.10 < z < 1.19:                          # 肩の外側は腕の輪が作る
                w = min(w, (0.088 if z < 1.17 else 0.082) * P.shoulder)
        x = w * math.copysign(abs(s) ** 0.9, s)
        y = -f * abs(co) ** 0.9 if co > 1e-6 else b * abs(co) ** 0.9
        if co > 0.3 and abs(s) > 0.2:                    # 胸のなだらかな丸み
            y -= 0.008 * P.bust * _bump(z, 1.083, 0.05) * _bump(abs(a - TAU * (a > math.pi)), 0.6, 0.6)
        if co < -0.3:                                    # おしりの丸み
            side = abs(a - math.pi)
            y += 0.008 * P.hips * _bump(z, 0.822, 0.075) * (0.35 + _bump(side, 0.65, 0.65))
        if r == 0:                                       # 股の上の輪は前後で下げる
            z += 0.012 * s * s - 0.010 * max(co, 0) ** 4 - 0.016 * max(-co, 0) ** 4
        return Vector((x, y, z))

    # ---- 脚と足 ----
    def _leg_at(self, z):
        zs = [t[0] for t in self.leg][::-1]
        return [float(np.interp(z, zs, [t[i] for t in self.leg][::-1])) for i in (1, 2, 3, 4)]

    def _leg(self, g, side, top):
        P = self.params
        ang = [math.radians(-30 + 30 * j) for j in range(12)]   # 0=前, 90=外側
        prev = top
        for z in LEG_Z:
            x, y, rx, ry = self._leg_at(z)
            pts = []
            for th in ang:
                s, c = math.sin(th), math.cos(th)
                px, py = x + rx * s, y - ry * c
                py -= 0.0035 * _bump(z, 0.450, 0.040) * max(c, 0) ** 4         # ひざ頭
                py -= 0.0025 * _bump(z, 0.440, 0.035) * max(-c, 0) ** 4        # ひざ裏のくぼみ
                py += 0.0050 * P.shin * _bump(z, 0.335, 0.110) * max(-c, 0) ** 2  # ふくらはぎ
                py -= 0.0070 * _bump(z, 0.310, 0.170) * max(c, 0) ** 2          # すねを前へ (反り膝に見せない)
                py -= 0.0035 * _bump(z, 0.600, 0.130) * max(c, 0) ** 2          # ももの前の丸み
                px += 0.0030 * _bump(z, 0.350, 0.090) * max(s, 0) ** 2          # ふくらはぎの外側
                px -= 0.0022 * _bump(z, 0.335, 0.090) * max(-s, 0) ** 2          # ふくらはぎの内側
                px = x + (px - x) * (1 - 0.10 * _bump(z, 0.120, 0.085))         # 足首を細く
                pz = z + 0.004 * s if z > 0.7 else z
                pts.append((side * max(px, 0.0025), py, pz))
            r = g.ring(pts)
            g.bridge(prev, r)
            prev = r
        g.part = FOOT_PART
        F = P.foot
        cx, cy = self._leg_at(0.09)[:2]
        for yf, zf, yb, zb, w in FOOT:
            front = Vector((0, cy + (yf - cy) * F, zf * F))
            back = Vector((0, cy + (yb - cy) * F, zb * F))
            mid, half = (front + back) / 2, (front - back) / 2
            pts = []
            for th in ang:
                s, c = math.sin(th), math.cos(th)
                q = mid + half * math.copysign(abs(c) ** 0.75, c)
                px = cx + w * F * math.copysign(abs(s) ** 0.8, s)
                pts.append((side * max(px, 0.003), q.y, q.z))
            r = g.ring(pts)
            g.bridge(prev, r)
            prev = r
        g.cap(prev[1:] + prev[:1])                      # 左右対称にふさぐ

    # ---- 腕と手 ----
    def _frame(self, side):
        """手の座標系を基準単位で返す: (手首, 指先 d, 手のひら n, 親指側 t)。"""
        wrist, d, n, t = self.hand_frame(side)
        return wrist / self.k, d, n, t

    def _arm(self, g, side, hole):
        wrist, d, n, t = self._frame(side)
        ap = lambda u: self.arm_point(side, u)[0] / self.k
        rad = lambda u: self.arm_radius(u) / self.k
        # 断面の 10 点。0..4 が手の甲 (親指側→小指側)、5..9 が手のひら側 (小指側→親指側)
        phi = [math.radians(-18 - 36 * j) for j in range(10)]

        def frame(axis):
            e1 = (t - axis * t.dot(axis)).normalized()
            e2 = n - axis * n.dot(axis)
            e2 = (e2 - e1 * e2.dot(e1)).normalized()
            return e1, e2

        def circle(center, axis, r1, r2):
            e1, e2 = frame(axis)
            return [center + e1 * (r1 * math.cos(p)) + e2 * (r2 * math.sin(p)) for p in phi]

        # 肩の丸み: 胴の穴と上腕の中間の向きに輪を1本置く
        axis0 = self.arm_point(side, 0.05)[1]
        sh = circle(ap(0.07) + Vector((side * 0.002, 0, 0)),
                    (Vector((side, 0, -0.55)).normalized() + axis0).normalized(), 0.030, 0.0285)
        # 穴の頂点と輪の点の対応 (向きと回転のうち距離が最小のもの)
        hc = sum((g.v[i] for i in hole), Vector()) / 10
        sc = sum(sh, Vector()) / 10
        best = min((sum(((g.v[hole[(s + q * j) % 10]] - hc) - (sh[j] - sc)).length_squared
                        for j in range(10)), s, q) for s in range(10) for q in (1, -1))
        prev = [hole[(best[1] + best[2] * j) % 10] for j in range(10)]
        r = g.ring(sh)
        g.part, g.u = ARM, 0.07
        g.bridge(prev, r)
        prev, last = r, 0.07
        for u in ARM_T:
            axis = self.arm_point(side, u)[1]
            if u == 1.0:
                axis = (self.arm_point(side, 0.9)[1] + self.arm_point(side, 1.1)[1]).normalized()
            rr = rad(u)
            flat = float(np.interp(u, [1.4, 2.0], [1.0, 0.0]))       # 手首に向けて平たくする
            pts = circle(ap(u), axis, rr * (flat + (1 - flat) * 1.02),
                         rr * (flat + (1 - flat) * 0.72))
            if 0.9 < u < 1.1:                                        # ひじの出っ張り
                pts = [p + Vector((0, 0.0028 * _bump(u, 1.0, 0.1) *
                                   max((p - ap(u)).normalized().y, 0) ** 2, 0)) for p in pts]
            r = g.ring(pts)
            g.u, last = (last + u) / 2, u
            g.bridge(prev, r)
            prev = r
        g.part, g.u = HAND, 2.0
        self._hand_cage(g, side, prev)

    def _hand_cage(self, g, side, wrist_ring):
        wrist, d, n, t = self._frame(side)
        curl = self.pose["R" if side < 0 else "L"].get("curl", 0.25)
        pt = lambda u, v, w: wrist + d * u + t * v + n * w

        def palm(u, V, th):
            return g.ring([pt(u, V[j], -th[j]) if j < 5 else pt(u, V[9 - j], th[9 - j])
                           for j in range(10)])

        r0 = palm(0.006, [0.0135, 0.0085, 0.000, -0.0085, -0.0135], [0.007, 0.0095, 0.010, 0.0095, 0.007])
        r1 = palm(0.018, [0.0185, 0.0100, 0.000, -0.0095, -0.0170], [0.007, 0.0095, 0.0095, 0.009, 0.007])
        r2 = palm(0.034, [0.0215, 0.0112, 0.000, -0.0112, -0.0210], [0.006, 0.0085, 0.0085, 0.008, 0.006])
        r3 = palm(0.052, [0.0228, 0.0116, 0.000, -0.0116, -0.0222], [0.0055, 0.0065, 0.0068, 0.0062, 0.005])
        g.bridge(wrist_ring, r0)
        g.bridge(r0, r1)
        g.bridge(r1, r2, skip=(9,))                      # 親指側の面を開ける
        g.bridge(r2, r3)

        # 人差し指〜小指: 付け根は手のひらの先の4面
        base_v = [0.0228, 0.0116, 0.0, -0.0116, -0.0222]
        for i, (length, c) in enumerate(((0.041, 0.8), (0.046, 1.0), (0.044, 1.15), (0.035, 1.3))):
            quad = [r3[i], r3[i + 1], r3[8 - i], r3[9 - i]]
            vc = (base_v[i] + base_v[i + 1]) / 2
            prev, pos, ang, s0 = quad, pt(0.052, vc, 0), 0.0, 0.0
            # (長さ方向の割合, 太さ, その輪の手前で曲げる角度)
            for s, rr, bend in ((0.14, 0.0055, 0.55), (0.34, 0.0052, 0), (0.42, 0.0054, 0.35),
                                (0.50, 0.0052, 0.40), (0.63, 0.0051, 0), (0.70, 0.0052, 0.35),
                                (0.77, 0.0051, 0.40), (0.90, 0.0051, 0), (0.965, 0.0047, 0)):
                ang += curl * c * bend
                axis = d * math.cos(ang) + n * math.sin(ang)
                pos = pos + axis * (length * (s - s0))
                s0 = s
                center = pos + t * (vc * 0.18 * s)      # 指はそろえて塊に見せる
                e_v = (t - axis * t.dot(axis)).normalized()
                e_w = (n - axis * n.dot(axis)).normalized()
                h = rr * 0.78
                prev2 = g.ring([center + e_v * (a * h) + e_w * (b * h)
                                for a, b in ((1, -1), (-1, -1), (-1, 1), (1, 1))])
                g.bridge(prev, prev2)
                prev = prev2
            g.face(prev)

        # 親指
        quad = [r1[0], r2[0], r2[9], r1[9]]
        base = sum((g.v[i] for i in quad), Vector()) / 4
        prev, pos, s0 = quad, base, 0.0
        length = 0.040
        for s, rr, a_d, a_t, a_n in ((0.22, 0.0074, 0.62, 0.72, 0.22), (0.45, 0.0059, 0.72, 0.62, 0.28),
                                     (0.55, 0.0062, 0.80, 0.52, 0.30), (0.65, 0.0056, 0.86, 0.40, 0.30),
                                     (0.88, 0.0059, 0.92, 0.28, 0.26), (0.96, 0.0054, 0.92, 0.28, 0.26)):
            axis = (d * a_d + t * a_t + n * (a_n * (0.5 + 2 * curl))).normalized()
            pos = pos + axis * (length * (s - s0))
            s0 = s
            e_d = (d - axis * d.dot(axis)).normalized()
            e_w = n - axis * n.dot(axis)
            e_w = (e_w - e_d * e_w.dot(e_d)).normalized()
            h = rr * 0.78
            cur = g.ring([pos + e_d * (a * h) + e_w * (b * h)
                          for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            g.bridge(prev, cur)
            prev = cur
        g.face(prev)

    # ---- 組み立て ----
    def _cage(self):
        g = _Cage()
        a, b = HOLE
        gone = {(r, c) for r in range(a + 1, b) for c in (4, 12)}
        rings = [[None if (r, c) in gone else g.vert(self._torso_target(r, c)) for c in range(SEG)]
                 for r in range(len(ROWS))]
        for r in range(len(ROWS) - 1):
            for c in range(SEG):
                if a <= r < b and c in (3, 4, 11, 12):
                    continue
                j = (c + 1) % SEG
                g.face((rings[r][c], rings[r][j], rings[r + 1][j], rings[r + 1][c]))
        g.cap(rings[-1])
        # 股: 正面(0)から背面(8)へ中央の列を通し、左右の脚の輪で共有する
        low = rings[0]
        front, back = g.v[low[0]], g.v[low[8]]
        crotch = [g.vert((0, front.y + (back.y - front.y) * u, z))
                  for u, z in ((0.25, 0.752), (0.52, 0.744), (0.78, 0.750))]
        for side in (-1, 1):
            g.part, g.u = LEG, None
            cols = range(9) if side > 0 else [(-i) % SEG for i in range(9)]
            self._leg(g, side, [low[c] for c in cols] + crotch[::-1])
            c0 = 4 if side > 0 else 12
            left, right = c0 - 1, c0 + 1
            hole = ([rings[a][left], rings[a][c0], rings[a][right]]
                    + [rings[r][right] for r in range(a + 1, b)]
                    + [rings[b][right], rings[b][c0], rings[b][left]]
                    + [rings[r][left] for r in range(b - 1, a, -1)])
            self._arm(g, side, hole)
        return g

    def _build(self):
        g = self._cage()
        V = _fit(g.v, g.f) * self.k
        V[:, 2] = np.maximum(V[:, 2], 0.0)
        ob = mb.new_object(self.name, V.tolist(), g.f, self.skin)
        part, u = zip(*g.tags)
        ob.data.attributes.new("hq_part", "INT", "FACE").data.foreach_set("value", part)
        ob.data.attributes.new("hq_u", "FLOAT", "FACE").data.foreach_set("value", u)
        if self.subdiv:
            m = ob.modifiers.new("Sub", "SUBSURF")
            m.levels = m.render_levels = self.subdiv
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.modifier_apply(modifier="Sub")
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        lo = min(v.co.z for v in bm.verts)
        for v in bm.verts:                               # 足裏を平らにして Z=0 に置く
            v.co.z -= lo
            if v.co.z < 0.0025 * self.k:
                v.co.z = 0.0
        k = self.k                                       # 腰まわりの小さな段差をならす
        hip = [v for v in bm.verts if 0.72 * k < v.co.z < 0.86 * k and abs(v.co.x) < 0.2 * k]
        for _ in range(12):
            bmesh.ops.smooth_vert(bm, verts=hip, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
        ob["line"] = 0.0012 * self.k
        return ob


def layer(body, name, mat, off=0.004, torso=None, leg=None, arm=None, foot=False, hand=False):
    """素体の面を部位ごとに切り出して法線方向へ膨らませた服。裾や袖口は面の並びに沿う。

    torso, leg: 基準高さの範囲 (下, 上)。arm: 腕の位置 t の範囲 (0=肩, 1=肘, 2=手首)。
    off: 素体からの浮き (基準単位)。素体の曲面から作るので体型を変えても追従する。
    """
    bm = bmesh.new()
    bm.from_mesh(body.obj.data)
    bm.normal_update()
    part, pos = bm.faces.layers.int["hq_part"], bm.faces.layers.float["hq_u"]
    spans = {TORSO: torso, LEG: leg, ARM: arm}

    def keep(f):
        if f[part] == FOOT_PART:
            return foot
        if f[part] == HAND:
            return hand
        span = spans[f[part]]
        return span is not None and span[0] <= f[pos] <= span[1]

    for v in bm.verts:
        v.co += v.normal * (off * body.k)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if not keep(f)])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob["line"] = 0.0011 * body.k
    return ob


def basic_outfit(body):
    """着せ替えの基本の1組: 無地の T シャツと長ズボン (mb.register_outfit / wear で使う)。"""
    shirt = mb.toon("HQShirt", (245, 246, 250), (196, 200, 220))
    pants = mb.toon("HQPants", (86, 110, 158), (58, 74, 118))
    layer(body, "HQTee", shirt, off=0.0065, torso=(0.90, 1.20), arm=(0.0, 0.55))
    layer(body, "HQTrousers", pants, off=0.0042, torso=(0.0, 0.96), leg=(0.11, 1.0))


def stats(obj):
    """(非多様体辺, 連結部品数, 四角面でない面, 頂点数) を返す。"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    seen, parts = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        parts += 1
        stack = [v]
        seen.add(v.index)
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
    out = (sum(not e.is_manifold for e in bm.edges), parts,
           sum(len(f.verts) != 4 for f in bm.faces), len(bm.verts))
    bm.free()
    return out
