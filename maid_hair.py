"""メイドの髪。曲線に沿った厚みと先細りのある房を自分で作る。
vr_maid.py から build() (服の前) と finish() (ポーズの後) を呼ぶ。V は vr_maid モジュール。

座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。
房は 1 本ずつ別の島で、頂点グループ lock_<名前> を持つ (揺れ骨はここに付ける)。
"""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector

HEAD_BONE = "J_Bip_C_Head"
# 頭の髪の外形 (楕円体): 中心の高さと半径 (幅 / 前 / 後ろ / 上)
CZ, RX, RYF, RYB, RZ = 0.085, 0.112, 0.108, 0.118, 0.132


# ---------------------------------------------------------------- 塗り
def paint(V, name, seed, ring_v):
    """縦 = 高さ (上が画像の上)、横 = 房の幅。4 種類の筋を横に並べる。"""
    rnd = random.Random(seed)
    h, w, nvar = 512, 96, 4
    v = np.linspace(0, 1, h)          # 0 = 上
    # 高さの色: 根元 → 桃寄りの薄紫 → 毛先は青紫
    stops = [0.0, 0.16, 0.42, 0.72, 1.0]
    cols = np.array([(224, 188, 244), (238, 202, 248), (232, 200, 250), (212, 198, 252), (192, 204, 252)], np.float32) / 255
    base = np.stack([np.interp(v, stops, cols[:, k]) for k in range(3)], 1)
    a = np.ones((h, w * nvar, 4), np.float32)
    u = np.linspace(-1, 1, w)
    dark = np.array((182, 142, 224), np.float32) / 255
    light = np.array((253, 240, 255), np.float32) / 255
    for n in range(nvar):
        img = np.repeat(base[:, None, :], w, 1)

        def stripe(c, width, col, amount, lo, hi):
            wob = c + 0.06 * np.sin(v * rnd.uniform(5, 11) + rnd.uniform(0, 6))
            m = np.clip(1 - np.abs(u[None, :] - wob[:, None]) / width, 0, 1)
            fade = np.clip((v - lo) / 0.08, 0, 1) * np.clip((hi - v) / 0.12, 0, 1)
            m = (m * fade[:, None] * amount)[..., None]
            img[:] = img * (1 - m) + col * m

        stripe(rnd.uniform(-0.6, -0.3), 0.10, dark, 0.75, rnd.uniform(0, 0.2), rnd.uniform(0.6, 1.1))
        stripe(rnd.uniform(0.35, 0.65), 0.07, dark, 0.60, rnd.uniform(0.2, 0.5), 1.1)
        stripe(rnd.uniform(-0.15, 0.25), 0.22, light, 0.55, rnd.uniform(0.0, 0.3), rnd.uniform(0.5, 0.9))
        stripe(rnd.uniform(0.1, 0.4), 0.05, light, 0.85, rnd.uniform(0.3, 0.6), 1.05)
        # 天使の輪: 高さ一定の、縦にぎざぎざした光 (画像の行 = 高さ)
        rows = v[:, None]
        zig = 0.009 * np.sin(u * 7 + n * 1.7) + 0.006 * np.sin(u * 17 + n)
        half = 0.016 * np.clip(1 - np.abs(u + rnd.uniform(-0.2, 0.2)) * 0.85, 0.15, 1)
        m = np.clip(1.4 - np.abs(rows - ring_v - zig[None, :]) / half[None, :], 0, 1)[..., None]
        img = img * (1 - m) + np.array((1.0, 0.95, 1.0), np.float32) * m
        a[:, n * w:(n + 1) * w, :3] = img
    return V.new_img(name, a)


# ---------------------------------------------------------------- 房
class Locks:
    """房を 1 つのメッシュにためる。"""

    def __init__(self, V, z_top, z_bot, seed):
        self.V, self.z_top, self.z_bot = V, z_top, z_bot
        self.rnd = random.Random(seed)
        self.verts, self.faces, self.uvs, self.groups = [], [], [], []

    def add(self, name, ctrl, width, thick, out, profile, samples=10, cup=0.18):
        """ctrl: 通る点 (世界座標)。width/thick: 最大の幅と厚み。out(p, t): 房の表の向き。
        profile(t): 0..1 の幅の割合。両端は 1 点に閉じる。"""
        path = self.V.bez(ctrl, samples)
        n = len(path)
        lens = [0.0]
        for i in range(1, n):
            lens.append(lens[-1] + (path[i] - path[i - 1]).length)
        ring = 10
        base = len(self.verts)
        var = self.rnd.randrange(4)
        prev_s = None

        def vert(p, u):
            self.verts.append(p)
            vv = 1 - (self.z_top - p.z) / (self.z_top - self.z_bot)
            self.uvs.append(((var + 0.5 + 0.48 * u) / 4, min(max(vv, 0.003), 0.997)))

        for i in range(1, n - 1):
            t = lens[i] / lens[-1]
            T = (path[i + 1] - path[i - 1]).normalized()
            N = out(path[i], t)
            N = (N - T * N.dot(T)).normalized()
            S = T.cross(N).normalized()
            if prev_s is not None and S.dot(prev_s) < 0:
                S, N = -S, -N
            prev_s = S
            k = max(profile(t), 0.03)
            w, th = width * k / 2, thick * (0.35 + 0.65 * k) / 2 * min(1, k * 2.5)
            for j in range(ring):
                a = 2 * math.pi * j / ring
                c, s = math.cos(a), math.sin(a)
                lift = s * th * (1.0 if s > 0 else 0.45)
                # 中央の稜線と、頭側へ回り込む両端
                lift += th * 0.35 * max(0, s) * (1 - abs(c)) - cup * w * c * c
                vert(path[i] + S * (c * w) + N * lift, c)
        m = n - 2
        r0 = len(self.verts)
        vert(path[0], 0)
        r1 = len(self.verts)
        vert(path[-1], 0)
        for i in range(m - 1):
            for j in range(ring):
                a = base + i * ring + j
                b = base + i * ring + (j + 1) % ring
                self.faces.append((a, b, b + ring, a + ring))
        for j in range(ring):
            self.faces.append((r0, base + (j + 1) % ring, base + j))
            last = base + (m - 1) * ring
            self.faces.append((r1, last + j, last + (j + 1) % ring))
        self.groups.append((name, base, len(self.verts)))

    def mesh(self, name, material):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        me.update()
        uv = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            p.use_smooth = True
            for li in p.loop_indices:
                uv.data[li].uv = self.uvs[me.loops[li].vertex_index]
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material)
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        for gname, a, b in self.groups:
            o.vertex_groups.new(name="lock_" + gname).add(range(a, b), 1.0, "REPLACE")
        return o


def prof(root=0.45, peak=0.35, tip=1.4):
    """根元 root → peak で最大 → 先へ細る幅。"""
    def f(t):
        if t < peak:
            return root + (1 - root) * math.sin(t / peak * math.pi / 2)
        return max(0.0, 1 - ((t - peak) / (1 - peak)) ** tip)
    return f


# ---------------------------------------------------------------- 本体
def build(V, arm, hair, face, body, head):
    """hair (猫耳を持つ元の髪) の髪の面を捨てて頭の房を入れ、ツインテールと後ろ髪を返す。"""
    H = Vector((0, head.y, head.z))
    P = lambda x, y, z: H + Vector((x, y, z))
    center = P(0, 0, CZ)
    skin = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
    face_bvh = V.bvh_of(face, mats=skin)
    body_bvh = V.bvh_of(body)

    def dome(x, z, side=1, pad=0.0):
        """楕円体の表面の前後位置。side=1 で前、-1 で後ろ。"""
        q = 1 - (x / (RX + pad)) ** 2 - ((z - CZ) / (RZ + pad)) ** 2
        return side * ((RYF if side > 0 else RYB) + pad) * math.sqrt(max(q, 0.0))

    def front(x, z, lift):
        """額の前: 顔の面と髪の外形の手前側を通る。"""
        y = dome(x, z, 1, 0.002) + lift
        hit = face_bvh.ray_cast(P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - head.y + 0.005 + lift)
        return P(x, y, z)

    def radial(p, t):
        d = p - center
        return Vector((d.x / RX ** 2, d.y / RYF ** 2, d.z / RZ ** 2)).normalized()

    def facing(p, t):
        return (radial(p, t) + Vector((0, 0.8, 0))).normalized()

    z_top, z_bot = head.z + 0.23, head.z - 0.68
    A = Locks(V, z_top, z_bot, 5)     # 頭の髪 (前髪・横・つむじ)

    # ---- 前髪: (根元 x, [(x, z) ...], 幅, 浮き)  中央は交差させ、目の上は隙間を空ける
    bangs = [
        # 中央: 眉間へ落ちる束と、それを斜めに横切る束
        ("b_mid", 0.022, [(0.012, 0.165), (0.004, 0.122), (-0.004, 0.084), (-0.009, 0.050)], 0.022, 0.0075),
        ("b_cross", -0.020, [(-0.014, 0.168), (-0.004, 0.130), (0.009, 0.102), (0.019, 0.078)], 0.020, 0.0100),
        ("b_mid2", -0.004, [(-0.012, 0.160), (-0.018, 0.122), (-0.017, 0.094), (-0.011, 0.074)], 0.016, 0.0045),
        # +x 側: 外へ流れる束
        ("b_r1", 0.012, [(0.026, 0.166), (0.034, 0.128), (0.033, 0.104), (0.023, 0.083)], 0.028, 0.0050),
        ("b_r2", 0.028, [(0.047, 0.164), (0.058, 0.128), (0.058, 0.106), (0.049, 0.087)], 0.026, 0.0035),
        ("b_rw", 0.018, [(0.030, 0.155), (0.038, 0.118), (0.045, 0.098), (0.040, 0.083)], 0.006, 0.0095),
        ("b_r3", 0.044, [(0.068, 0.152), (0.079, 0.114), (0.080, 0.082), (0.070, 0.048)], 0.024, 0.0060),
        # 下に敷く束 (すき間を少しだけ埋める)
        ("b_u1", 0.022, [(0.024, 0.165), (0.027, 0.130), (0.024, 0.106), (0.012, 0.086)], 0.022, 0.0015),
        ("b_u2", -0.026, [(-0.026, 0.165), (-0.030, 0.130), (-0.026, 0.108), (-0.015, 0.090)], 0.022, 0.0015),
        ("b_u3", 0.040, [(0.055, 0.155), (0.069, 0.118), (0.068, 0.095), (0.060, 0.080)], 0.022, 0.0012),
        ("b_u4", -0.044, [(-0.058, 0.155), (-0.070, 0.116), (-0.070, 0.095), (-0.063, 0.078)], 0.022, 0.0012),
        # -x 側
        ("b_l1", -0.016, [(-0.030, 0.166), (-0.038, 0.128), (-0.037, 0.103), (-0.027, 0.084)], 0.029, 0.0050),
        ("b_l2", -0.034, [(-0.050, 0.163), (-0.061, 0.127), (-0.060, 0.102), (-0.053, 0.086)], 0.025, 0.0035),
        ("b_lw", -0.010, [(-0.026, 0.152), (-0.041, 0.116), (-0.048, 0.098), (-0.058, 0.078)], 0.006, 0.0095),
        ("b_l3", -0.048, [(-0.070, 0.150), (-0.080, 0.110), (-0.079, 0.078), (-0.069, 0.050)], 0.024, 0.0060),
    ]
    for name, rx, pts, w, lift in bangs:
        ctrl = [front(rx, 0.188, -0.008)]
        ctrl += [front(x, z, lift) for x, z in pts]
        A.add(name, ctrl, w * 1.22 if w > 0.01 else w, 0.008 if w > 0.01 else 0.003, facing, prof(0.35, 0.5, 1.8))

    # ---- 顔の横の長い房 (あごの下で内へ巻く) と、胸へ下ろすおくれ毛
    def clear(x, y, z, gap=0.012):
        hit = body_bvh.ray_cast(P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - head.y + gap)
        return P(x, y, z)

    for s, k in ((1, "r"), (-1, "l")):
        d = 0.004 if s < 0 else 0.0
        A.add("frame_" + k, [P(s * 0.040, 0.066, 0.200), P(s * 0.083, 0.078, 0.140), P(s * 0.101, 0.066, 0.065),
                             P(s * (0.101 + d), 0.062, -0.002), P(s * 0.091, 0.068, -0.052 - d),
                             P(s * 0.068, 0.078, -0.082 - d)], 0.028, 0.009, facing, prof(0.55, 0.4, 1.7), 12)
        A.add("frame2_" + k, [P(s * 0.060, 0.050, 0.195), P(s * 0.100, 0.052, 0.125), P(s * 0.110, 0.055, 0.045),
                              P(s * 0.108, 0.056, -0.040), P(s * 0.122, 0.058, -0.100), P(s * 0.118, 0.062, -0.140)],
              0.034, 0.009, facing, prof(0.55, 0.45, 1.5), 12)
        fwd = lambda p, t: Vector((s * 0.35, 1, 0.1))
        A.add("side_" + k, [P(s * 0.075, 0.035, 0.175), P(s * 0.109, 0.040, 0.070), P(s * 0.112, 0.048, -0.020),
                            clear(s * 0.106, 0.050, -0.095), clear(s * 0.130, 0.050, -0.170),
                            clear(s * 0.122, 0.050, -0.240 - d), clear(s * 0.140, 0.045, -0.290 - d)],
              0.024, 0.008, fwd, prof(0.6, 0.35, 1.3), 12)
        A.add("sidew_" + k, [P(s * 0.085, 0.030, 0.150), P(s * 0.116, 0.035, 0.040), P(s * 0.106, 0.045, -0.060),
                             clear(s * 0.140, 0.040, -0.125, 0.008), clear(s * 0.160, 0.035, -0.200, 0.008),
                             clear(s * 0.150, 0.030, -0.265, 0.008)], 0.007, 0.0035, fwd, prof(0.6, 0.3, 1.5), 12)

    # ---- つむじから放射する房 (頭頂〜後頭部の束感)。az: 0 = 前, 180 = 後ろ
    def on_dome(az, el, pad):
        a, e = math.radians(az), math.radians(el)
        ry = RYF if math.cos(a) > 0 else RYB
        p = P((RX + pad) * math.cos(e) * math.sin(a), (ry + pad) * math.cos(e) * math.cos(a),
              CZ + (RZ + pad) * math.sin(e))
        if math.cos(a) > 0:                                # 額の上は顔の面が外形より前に出る
            hit = face_bvh.ray_cast(Vector((p.x, head.y + 1, p.z)), Vector((0, -1, 0)))
            if hit[0] is not None:
                p.y = max(p.y, hit[0].y + 0.0035 + pad)
        return p

    for i, az in enumerate(range(48, 313, 15)):
        side = abs(az - 180)
        end = -32 if side < 70 else -12 if side < 100 else 8     # 横は耳の上で止める
        tw = 7 if az < 180 else -7
        pad = 0.003 + 0.0025 * (i % 2)
        pts = [on_dome(az - tw, 84, pad * 0.3), on_dome(az - tw * 0.3, 58, pad), on_dome(az + tw * 0.3, 30, pad + 0.001),
               on_dome(az + tw, (30 + end) / 2, pad), on_dome(az + tw * 1.4, end, pad - 0.004)]
        A.add("crown%02d" % i, pts, 0.047, 0.008, radial, prof(0.3, 0.55, 2.2), 8, cup=0.25)
    # 前頭部 (前髪の根元を覆う)
    for i, az in enumerate((-36, -13, 11, 35)):
        pts = [on_dome(az * 0.3 + 6, 87, 0.002), on_dome(az * 0.8, 66, 0.006), on_dome(az, 46, 0.006),
               on_dome(az * 1.12, 31, 0.004)]
        A.add("top%d" % i, pts, 0.044, 0.007, radial, prof(0.35, 0.5, 2.4), 8, cup=0.25)

    # ---- 頭皮の殻 (房の隙間を埋める)
    nu, nv = 48, 24
    cv, cf, cu = [], [], []
    for j in range(nv + 1):
        for i in range(nu):
            az = 360 * i / nu
            fr = max(0.0, math.cos(math.radians(az)))
            low = -30 + 62 * min(1.0, fr * 1.7) ** 0.8          # 前は生え際、後ろはうなじまで
            el = 89 - (89 - low) * j / nv
            p = on_dome(az, el, -0.001)
            cv.append(p)
            vv = 1 - (z_top - p.z) / (z_top - z_bot)
            cu.append(((2 + 0.5 + 0.4 * math.sin(math.radians(az) * 9)) / 4, min(max(vv, 0.003), 0.997)))
    for j in range(nv):
        for i in range(nu):
            a, b = j * nu + i, j * nu + (i + 1) % nu
            cf.append((a, a + nu, b + nu, b))
    cf.append(tuple(range(nu)))
    base = len(A.verts)
    A.verts += cv
    A.uvs += cu
    A.faces += [tuple(base + i for i in f) for f in cf]
    A.groups.append(("cap", base, len(A.verts)))

    # ---- ツインテール: 大きくゆるい波の房を束ね、毛先は数房ずつまとめる
    B = Locks(V, z_top, z_bot, 9)
    spine = [(0.116, -0.008, 0.176), (0.180, -0.032, 0.155), (0.222, -0.050, 0.050), (0.205, -0.055, -0.090),
             (0.250, -0.068, -0.230), (0.312, -0.078, -0.360), (0.292, -0.085, -0.480), (0.335, -0.075, -0.590)]
    for s, sk in ((1, "r"), (-1, "l")):
        rnd = random.Random(21 if s > 0 else 37)
        path = V.bez([P(s * x, y, z) for x, y, z in spine], 24)
        np_ = len(path) - 1

        def tail(name, ang, rad, length, ph, amp, w, flare, start=0.0, samples=5):
            ctrl = []
            n = 13
            for i in range(n):
                t = start + (length - start) * i / (n - 1)
                k = min(int(t * np_), np_ - 1)
                c = path[k].lerp(path[k + 1], t * np_ - k)
                T = (path[k + 1] - path[k]).normalized()
                e1 = T.cross(Vector((0, 1, 0))).normalized()     # ほぼ横
                e2 = T.cross(e1).normalized()                    # ほぼ前後
                # 束の太さ: 結び目で絞り、下で広がり、先でまとまる
                R = float(np.interp(t, [0, 0.1, 0.35, 0.6, 0.82, 1.0], [0.006, 0.030, 0.052, 0.064, 0.050, 0.042]))
                wave = math.sin(t * 2 * math.pi * 1.6 + ph) * amp * min(1.0, t * 2.2)
                end = max(0.0, (t - (length - 0.2)) / 0.2)
                p = c + e1 * (math.cos(ang) * R * rad + wave) + e2 * (math.sin(ang) * R * rad * 0.6 + wave * 0.35)
                p.x += s * flare * end ** 2                       # 毛先の外はね
                p.z += abs(flare) * 0.55 * end ** 2
                ctrl.append(p)

            def out(p, t, ang=ang):
                return Vector((s * math.cos(ang) * 0.5 + s * 0.15, 0.8, 0.15))

            B.add(name, ctrl, w, max(0.0035, w * 0.28), out, prof(0.22, 0.42, 1.5), samples, cup=0.28)

        # 主な房 (3 群に分けて波の位相をそろえる)
        for i in range(12):
            g = i % 3
            ang = 2 * math.pi * i / 12 + rnd.uniform(-0.2, 0.2)
            tail("tail_%s%02d" % (sk, i), ang, rnd.uniform(0.55, 1.05), [0.99, 0.90, 0.81][g] + rnd.uniform(-0.04, 0.02),
                 g * 0.75 + rnd.uniform(-0.25, 0.25) + (0.5 if s > 0 else 1.1), 0.036 + 0.004 * g,
                 rnd.uniform(0.048, 0.072), [0.07, -0.035, 0.045][g] + rnd.uniform(-0.015, 0.015))
        for i in range(3):                                       # 芯
            tail("core_%s%d" % (sk, i), 2.1 * i, 0.2, 0.84 - 0.07 * i, 0.5 * i, 0.020, 0.062, 0.02)
        for i in range(4):                                       # 細い遊び毛 (根元と先は束につながる)
            ang = rnd.uniform(0, 6.3)
            tail("fly_%s%d" % (sk, i), ang, rnd.uniform(1.15, 1.45), rnd.uniform(0.72, 1.0), rnd.uniform(0, 2.4),
                 0.042, rnd.uniform(0.007, 0.011), rnd.uniform(-0.05, 0.09), samples=5)

    # ---- 後ろ髪: 背中を流れる波。服とスカートの外を通す
    ylim_z = [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45]
    ylim_y = [-0.27, -0.29, -0.25, -0.16, -0.13, -0.125, -0.085]
    rnd = random.Random(13)
    for i in range(15):
        u = i / 14 * 2 - 1
        g = i % 3
        x0 = u * 0.092
        zend = -0.56 - 0.07 * (g == 0) + 0.06 * (g == 2) + rnd.uniform(-0.03, 0.03)
        ph = g * 0.8 + u * 1.3
        ctrl = [P(x0 * 0.4, dome(x0 * 0.4, 0.19, -1, 0.004), 0.19), P(x0, dome(x0, 0.085, -1, 0.006), 0.085)]
        for k in range(1, 9):
            t = k / 8
            z = 0.02 + (zend - 0.02) * t
            x = x0 * (1 + 0.95 * t) + 0.027 * math.sin(t * 2 * math.pi * 1.7 + ph) * min(1, t * 1.8)
            wz = head.z + z
            y = float(np.interp(wz, ylim_z, ylim_y)) if wz < 1.45 else -0.11
            y += -0.012 * g + 0.012 * math.sin(t * 9 + ph) * t + 0.035 * u * u * t
            ctrl.append(Vector((x, min(y, head.y - 0.075), wz)))
        ctrl[-1].x += math.copysign(0.03 + 0.02 * (g == 1), u if u else 1) * (1 if g != 2 else -0.6)
        ctrl[-1].z += 0.02 * (g == 1)
        B.add("back%02d" % i, ctrl, rnd.uniform(0.050, 0.068) * (0.55 if g == 2 else 1), 0.011,
              lambda p, t: Vector((p.x * 2, -1, 0.15)), prof(0.5, 0.45, 1.6), 6, cup=0.3)

    # ---- メッシュと材質
    ring_v = (z_top - (head.z + 0.153)) / (z_top - z_bot)      # 画像の上からの位置
    img = paint(V, "maid_hair_tex", 4, ring_v)
    ring_m = V.toon("hair", img, shadow=(0.80, 0.66, 0.88), rim=0.22, 
                    lit_range=(-0.1, 0.35))
    tail_m = V.toon("back_hair", img, shadow=(0.77, 0.64, 0.88), rim=0.3, lit_range=(0.0, 0.45))

    heads = A.mesh("maid_headhair", ring_m)
    tails = B.mesh("back_hair", tail_m)

    # 元の髪は猫耳だけ残して、頭の房を合流させる (服の飾りの位置決めが hair の材質 0 を使う)
    bm = bmesh.new()
    bm.from_mesh(hair.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == 0], context="FACES")
    bm.to_mesh(hair.data)
    bm.free()
    hair.data.materials[0] = ring_m
    if hair.data.uv_layers:
        hair.data.uv_layers[0].name = "UVMap"
    for o in bpy.context.selected_objects:
        o.select_set(False)
    heads.select_set(True)
    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()

    for o in (hair, tails):
        keep = [g for g in o.vertex_groups if g.name.startswith("lock_")]
        for g in list(o.vertex_groups):
            if g not in keep:
                o.vertex_groups.remove(g)
        o.vertex_groups.new(name=HEAD_BONE).add(range(len(o.data.vertices)), 1.0, "REPLACE")
    tails.parent = arm
    tails.modifiers.new("arm", "ARMATURE").object = arm
    return tails


def finish(V, arm):
    """ポーズ後: 首より下の長い髪は頭の傾きを打ち消して垂らし、髪飾りを前髪の上に付け直す。"""
    b = arm.data.bones[HEAD_BONE]
    mw = arm.matrix_world
    D = mw @ arm.pose.bones[HEAD_BONE].matrix @ b.matrix_local.inverted() @ mw.inverted()
    Di = D.inverted()
    z0 = (mw @ b.head_local).z
    objs = [o for o in bpy.data.objects if o.type == "MESH" and any(g.name.startswith("lock_") for g in o.vertex_groups)]
    for o in objs:
        for v in o.data.vertices:
            t = min(max((z0 - 0.02 - v.co.z) / 0.22, 0.0), 1.0)
            if t > 0:
                v.co = v.co.lerp(Di @ v.co, t * t * (3 - 2 * t))

    for o in objs:
        mod = o.modifiers.get("outline")
        if mod:
            mod.thickness = 0.00065          # 髪の輪郭線は細め
    for o in list(bpy.data.objects):
        if o.name.startswith(("pin_heart", "pin_x")):
            bpy.data.objects.remove(o)
    hair = next(o for o in objs if o.name != "back_hair")
    bvh = V.bvh_of(hair)
    head = mw @ b.head_local

    def surf(x, z):
        hit = bvh.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
        return hit[0].y if hit[0] else head.y + 0.09

    lilac, hot = V.mat("lilac", (214, 180, 246), gloss=0.9), V.MATS["hotpink"]
    bar_a = V.mat("pin", (246, 130, 184), gloss=0.9)
    bar_b = V.mat("pin_w", (255, 252, 255), shadow=(0.75, 0.66, 0.9), gloss=0.9)
    for x, z, sz, m_, bar, roll in ((0.069, 0.154, 0.021, lilac, bar_a, 0.3), (-0.073, 0.136, 0.022, hot, bar_b, -0.25)):
        z += head.z
        ymax = max(surf(x + dx, z + dz) for dx in (-0.012, 0, 0.012) for dz in (-0.012, 0, 0.012))
        p = Vector((x, ymax + 0.008, z))
        V.heart("pin_heart", p, Vector((x * 4, 1, 0.25)), sz, m_, roll=roll, group=HEAD_BONE, arm=arm)
        q = Vector((x * 1.04, 0, z - 0.029))
        for i, ang in enumerate((0.5, -0.5)):
            d = Vector((math.cos(ang), 0, math.sin(ang))) * 0.023
            pts = [q + d * t for t in (-1, -0.5, 0, 0.5, 1)]
            ys = [surf(pt.x, pt.z) for pt in pts]
            # 房の段差に沈まないよう、直線のまま全体を手前へ出す
            slope = (ys[-1] - ys[0]) / 4
            mid = max(y - slope * (j - 2) for j, y in enumerate(ys)) + 0.0055 + 0.002 * i
            pts = [Vector((pt.x, mid + slope * (j - 2), pt.z)) for j, pt in enumerate(pts)]
            V.tube("pin_x", pts, 0.0032, bar, seg=8, group=HEAD_BONE, arm=arm)
