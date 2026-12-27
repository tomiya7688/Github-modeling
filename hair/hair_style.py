"""髪型の定義 (区分ごとの塊) から髪を作る共通部分。作り方の考え方は docs/hair_guide.md。

区分: crown (つむじから放射) / pull (結び目へ引き上げる) / curtain (頭をぐるりと下る短い幕)
/ bangs (前髪) / strands (もみあげ・横) / bundles (束: 芯の線 + 太さ = シルエット) / sheets (背中の幕)。
束の中は 大束 (to: 毛先が寄る先、curl: まとめて曲げる) → 房 → 遊び毛 (ごく少なく)。
座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。左右対称の区分は右側を書いて写す。
調整値: length (長さ) / volume (ボリューム) / spread (広がり) / bang (前髪の長さ)。1.0 が定義どおり。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, Matrix

HEAD_BONE = "J_Bip_C_Head"
# 頭の髪の外形 (楕円体): 中心の高さと半径 (幅 / 前 / 後ろ / 上)
CZ, RX, RYF, RYB, RZ = 0.085, 0.112, 0.108, 0.118, 0.132
BANG_FLOOR = 0.052          # 前髪の下限 (目の間まで。これより下げると鼻と口にかかる)


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- 塗り
def paint(V, name, seed, ring_v, pal):
    """縦 = 高さ (上が画像の上)、横 = 房の幅。4 種類の筋を横に並べる。"""
    rnd = random.Random(seed)
    h, w, nvar = 512, 96, 4
    v = np.linspace(0, 1, h)          # 0 = 上
    cols = np.array(pal["grad"], np.float32) / 255
    base = np.stack([np.interp(v, pal["stops"], cols[:, k]) for k in range(3)], 1)
    a = np.ones((h, w * nvar, 4), np.float32)
    u = np.linspace(-1, 1, w)
    dark = np.array(pal["dark"], np.float32) / 255
    light = np.array(pal["light"], np.float32) / 255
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
        img = img * (1 - m) + np.array(pal["ring"], np.float32) / 255 * m
        a[:, n * w:(n + 1) * w, :3] = img
    return V.new_img(name, a)


# ---------------------------------------------------------------- 房
class Locks:
    """房を 1 つのメッシュにためる。"""

    def __init__(self, V, z_top, z_bot, seed):
        self.V, self.z_top, self.z_bot = V, z_top, z_bot
        self.rnd = random.Random(seed)
        self.verts, self.faces, self.uvs, self.groups = [], [], [], []

    def uv_at(self, p, var, u):
        vv = 1 - (self.z_top - p.z) / (self.z_top - self.z_bot)
        return ((var + 0.5 + 0.48 * u) / 4, min(max(vv, 0.003), 0.997))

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
            self.uvs.append(self.uv_at(p, var, u))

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


def curled(ctrl, start, angle):
    """毛先 (start より先) を正面から見た面内でゆるく曲げる。angle > 0 は +x の下向きを外上へ。"""
    n = len(ctrl)
    new = [ctrl[0]]
    for i in range(1, n):
        f = max(0.0, (i / (n - 1) - start) / (1 - start))
        R = Matrix.Rotation(math.radians(-angle) * f ** 1.3, 3, "Y")
        new.append(new[-1] + R @ (ctrl[i] - ctrl[i - 1]))
    return new


# ---------------------------------------------------------------- 組み立て
class Builder:
    def __init__(self, V, head, face, body, style, length=1.0, volume=1.0, spread=1.0, bang=1.0):
        self.V, self.style = V, style
        self.len, self.vol, self.spr, self.bang = length, volume, spread, bang
        self.wk = math.sqrt(volume)              # 房の幅と厚みの倍率
        self.head = head
        self.H = Vector((0, head.y, head.z))
        self.center = self.P(0, 0, CZ)
        skin = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
        self.face_bvh = V.bvh_of(face, mats=skin)
        self.body_bvh = V.bvh_of(body)
        self.z_top, self.z_bot = head.z + 0.23, head.z - 0.68
        self.A = Locks(V, self.z_top, self.z_bot, 5)     # 頭に付く髪
        self.B = Locks(V, self.z_top, self.z_bot, 9)     # 長く垂れる髪 (別オブジェクト)

    def P(self, x, y, z):
        return self.H + Vector((x, y, z))

    def stretch(self, z, z0):
        """z0 より下を length 倍する。"""
        return z0 + (z - z0) * self.len if z < z0 else z

    # ---- 頭の形
    def dome_y(self, x, z, side=1, pad=0.0):
        q = 1 - (x / (RX + pad)) ** 2 - ((z - CZ) / (RZ + pad)) ** 2
        return side * ((RYF if side > 0 else RYB) + pad) * math.sqrt(max(q, 0.0))

    def front(self, x, z, lift):
        """額の前: 顔の面と髪の外形の手前側を通る。"""
        y = self.dome_y(x, z, 1, 0.002) + lift
        hit = self.face_bvh.ray_cast(self.P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - self.head.y + 0.005 + lift)
        return self.P(x, y, z)

    def on_dome(self, az, el, pad):
        """az: 0 = 前, 90 = +x, 180 = 後ろ。el: 90 = 頭頂。"""
        a, e = math.radians(az), math.radians(el)
        ry = RYF if math.cos(a) > 0 else RYB
        p = self.P((RX + pad) * math.cos(e) * math.sin(a), (ry + pad) * math.cos(e) * math.cos(a),
                   CZ + (RZ + pad) * math.sin(e))
        if math.cos(a) > 0:                                # 額の上は顔の面が外形より前に出る
            hit = self.face_bvh.ray_cast(Vector((p.x, self.head.y + 1, p.z)), Vector((0, -1, 0)))
            if hit[0] is not None:
                p.y = max(p.y, hit[0].y + 0.0035 + pad)
        return p

    def radial(self, p, t):
        d = p - self.center
        return Vector((d.x / RX ** 2, d.y / RYF ** 2, d.z / RZ ** 2)).normalized()

    def facing(self, p, t):
        return (self.radial(p, t) + Vector((0, 0.8, 0))).normalized()

    def clear_front(self, x, y, z, gap=0.012):
        """胸や肩より手前へ出した点。"""
        hit = self.body_bvh.ray_cast(self.P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - self.head.y + gap)
        return self.P(x, y, z)

    # ---- 地肌の流れ (1): つむじから放射
    def crown(self):
        c = self.style.get("crown")
        if not c:
            return
        od = self.on_dome
        for i, (az, end) in enumerate(c["radial"]):
            tw = c["twist"] if az < 180 else -c["twist"]
            pad = 0.003 + 0.0025 * (i % 2)
            pts = [od(az - tw, 84, pad * 0.3), od(az - tw * 0.3, 58, pad), od(az + tw * 0.3, 30, pad + 0.001),
                   od(az + tw, (30 + end) / 2, pad), od(az + tw * 1.4, end, pad - 0.004)]
            self.A.add("crown%02d" % i, pts, c["w"], 0.008, self.radial, prof(0.3, 0.55, 2.2), 8, cup=0.25)
        for i, az in enumerate(c["top"]):                  # 前頭部 (前髪の根元を覆う)
            pts = [od(az * 0.3 + 6, 87, 0.002), od(az * 0.8, 66, 0.006), od(az, 46, 0.006), od(az * 1.12, 31, 0.004)]
            self.A.add("top%d" % i, pts, c["w"] - 0.003, 0.007, self.radial, prof(0.35, 0.5, 2.4), 8, cup=0.25)

    # ---- 地肌の流れ (2): 生え際から結び目へ引き上げる
    def pull(self):
        c = self.style.get("pull")
        if not c:
            return

        def unit(az, el):
            a, e = math.radians(az), math.radians(el)
            return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))

        tie = unit(180, c["tie"])
        for i, (az, el) in enumerate(c["from"]):
            pts = []
            for k in range(5):
                d = unit(az, el).slerp(tie, k / 4)
                pts.append(self.on_dome(math.degrees(math.atan2(d.x, d.y)), math.degrees(math.asin(d.z)),
                                        0.003 + 0.0025 * (i % 2) + (0.002 if 0 < k < 4 else 0)))
            self.A.add("pull%02d" % i, pts, c["w"], 0.008, self.radial, prof(0.4, 0.45, 2.4), 8, cup=0.25)

    # ---- 短い幕: 頭をぐるりと下り、毛先は内へ (ボブ)
    def curtain(self):
        c = self.style.get("curtain")
        if not c:
            return
        end = self.stretch(c["end"], 0.03)
        for i, az in enumerate(c["az"]):
            a = math.radians(az)
            pad = (0.006 + 0.004 * (i % 2)) * self.vol
            z1 = end + (i % 3) * 0.006
            r = lambda k, z: self.P(RX * k * math.sin(a), (RYF if math.cos(a) > 0 else RYB) * k * math.cos(a), z)
            k = 1 + 0.12 * (self.spr - 1) + 0.05 * (self.vol - 1)
            pts = [self.on_dome(az, 70, pad * 0.3), self.on_dome(az, 38, pad), self.on_dome(az, 6, pad + 0.004),
                   r(1.14 * k, 0.085 + (z1 - 0.085) * 0.62), r(1.06 * k, 0.085 + (z1 - 0.085) * 0.90),
                   r(0.82 * k, z1)]
            self.A.add("curtain%02d" % i, pts, c["w"] * self.wk, 0.011 * self.wk, self.radial,
                       prof(0.35, 0.55, 2.6), 8, cup=0.3)

    # ---- 前髪 (名前, 根元 x, [(x, z) ...], 幅, 浮き)
    def bangs(self):
        for name, rx, pts, w, lift in self.style.get("bangs", []):
            zs = [max(BANG_FLOOR, 0.188 - (0.188 - z) * self.bang) for _, z in pts]
            ctrl = [self.front(rx, 0.188, -0.008)]
            ctrl += [self.front(x, z, lift) for (x, _), z in zip(pts, zs)]
            self.A.add(name, ctrl, w * 1.22 if w > 0.01 else w, 0.008 if w > 0.01 else 0.003,
                       self.facing, prof(0.35, 0.5, 1.8))

    # ---- もみあげ・横 (通る点で直接決める房。右側を書いて左右に写す)
    def strands(self):
        for st in self.style.get("strands", []):
            z0 = st.get("z0", -0.05)
            for s, k in ((1, "r"), (-1, "l")):
                ctrl = []
                for p in st["pts"]:
                    if p[0] == "clear":
                        ctrl.append(self.clear_front(s * p[1], p[2], self.stretch(p[3], z0), st.get("gap", 0.012)))
                    else:
                        ctrl.append(self.P(s * p[0], p[1], self.stretch(p[2], z0)))
                if st.get("face") == "head":
                    out = self.facing
                else:
                    out = lambda p, t, s=s: Vector((s * 0.35, 1, 0.1))
                self.A.add(st["name"] + "_" + k, ctrl, st["w"] * self.wk, st["th"] * self.wk, out,
                           prof(*st["prof"]), 12)

    # ---- 束 (芯の線のまわりに房を置く塊: ツインテール・ポニーテール)
    def bundles(self):
        for bd in self.style.get("bundles", []):
            for s, sk in (((1, "r"), (-1, "l")) if bd.get("mirror", True) else ((1, "c"),)):
                self.bundle(bd, s, sk)

    def bundle(self, bd, s, sk):
        x0, _, z0 = bd["spine"][0]
        spine = [self.P(s * (x0 + (x - x0) * self.spr), y, self.stretch(z, z0)) for x, y, z in bd["spine"]]
        path = self.V.bez(spine, 24)
        np_ = len(path) - 1
        ts, rs = zip(*bd["radius"])
        N = bd.get("points", 13)
        for lk in bd["locks"](s, sk):
            ang, rad, length = lk["ang"], lk["rad"], lk["len"]
            tg = lk.get("to")                      # 毛先が寄る先 (角度, 半径): まとまった大束にする
            ctrl = []
            for i in range(N):
                t = length * i / (N - 1)
                k = min(int(t * np_), np_ - 1)
                c = path[k].lerp(path[k + 1], t * np_ - k)
                T = (path[k + 1] - path[k]).normalized()
                e1 = T.cross(Vector((0, 1, 0))).normalized()     # ほぼ横
                e2 = T.cross(e1).normalized()                    # ほぼ前後
                R = float(np.interp(t, ts, rs)) * self.vol
                u, v = math.cos(ang) * rad, math.sin(ang) * rad
                if tg:
                    f = smooth((t / length - 0.45) / 0.5) * bd.get("gather", 0.7)
                    u += (math.cos(tg[0]) * tg[1] - u) * f
                    v += (math.sin(tg[0]) * tg[1] - v) * f
                wave = math.sin(t * 2 * math.pi * bd.get("cycles", 1.6) + lk["ph"]) * lk["amp"] * min(1.0, t * 2.2)
                end = max(0.0, (t - (length - 0.2)) / 0.2)
                p = c + e1 * (u * R + wave) + e2 * (v * R * 0.6 + wave * 0.35)
                p.x += s * lk.get("flare", 0.0) * end ** 2                       # 毛先の外はね
                p.z += abs(lk.get("flare", 0.0)) * 0.55 * end ** 2
                ctrl.append(p)
            if lk.get("curl"):
                ctrl = curled(ctrl, bd.get("curl_from", 0.72), lk["curl"] * s)

            def out(p, t, ang=ang, s=s):
                return Vector((s * math.cos(ang) * 0.5 + s * bd.get("side", 0.15), bd.get("front", 0.8), 0.15))

            w = lk["w"] * self.wk
            self.B.add(lk["name"], ctrl, w, max(0.0035, w * 0.28), out, prof(0.22, 0.42, bd.get("tip", 1.5)),
                       lk.get("samples", 5), cup=0.28)

    # ---- 背中を流れる幕
    def sheets(self):
        zs = [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45]        # 服とスカートの外を通す奥行き
        ys = [-0.27, -0.29, -0.25, -0.16, -0.13, -0.125, -0.085]
        head = self.head
        for sh in self.style.get("sheets", []):
            rnd = random.Random(sh["seed"])
            n = sh["n"]
            for i in range(n):
                u = i / (n - 1) * 2 - 1
                g = i % 3
                x0 = u * sh["half"]
                zend = sh["end"] - 0.07 * (g == 0) + 0.06 * (g == 2) + rnd.uniform(-0.03, 0.03) * sh.get("ragged", 1.0)
                zend = self.stretch(zend, 0.02)
                ph = g * 0.8 + u * 1.3
                ctrl = [self.P(x0 * 0.4, self.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                        self.P(x0, self.dome_y(x0, 0.085, -1, 0.006), 0.085)]
                for k in range(1, 9):
                    t = k / 8
                    z = 0.02 + (zend - 0.02) * t
                    x = x0 * (1 + sh["spread"] * self.spr * t) \
                        + sh["amp"] * math.sin(t * 2 * math.pi * 1.7 + ph) * min(1, t * 1.8)
                    wz = head.z + z
                    y = float(np.interp(wz, zs, ys)) if wz < 1.45 else -0.11
                    y += -0.012 * g * self.vol + 0.012 * math.sin(t * 9 + ph) * t * sh.get("ripple", 1.0) \
                        + 0.035 * u * u * t
                    ctrl.append(Vector((x, min(y, head.y - 0.075), wz)))
                ctrl[-1].x += math.copysign(0.03 + 0.02 * (g == 1), u if u else 1) * (1 if g != 2 else -0.6) * sh["flick"]
                ctrl[-1].z += 0.02 * (g == 1) * min(1.0, sh["flick"])
                if sh.get("curl"):                                # 大束 (隣り合う房) ごとに同じ向きへ
                    big = min(int((u + 1) / 2 * len(sh["curl"])), len(sh["curl"]) - 1)
                    ctrl = curled(ctrl, sh.get("curl_from", 0.72), sh["curl"][big])
                w = rnd.uniform(*sh["w"]) * (sh["thin"] if g == 2 else 1) * self.wk
                self.B.add("%s%02d" % (sh["name"], i), ctrl, w, 0.011 * self.wk,
                           lambda p, t: Vector((p.x * 2, -1, 0.15)), prof(*sh.get("prof", (0.5, 0.45, 1.6))), 6, cup=0.3)

    # ---- 頭皮の殻 (房の隙間を埋める)
    def cap(self):
        A = self.A
        nu, nv = 48, 24
        cv, cf, cu = [], [], []
        for j in range(nv + 1):
            for i in range(nu):
                az = 360 * i / nu
                fr = max(0.0, math.cos(math.radians(az)))
                low = -30 + 62 * min(1.0, fr * 1.7) ** 0.8          # 前は生え際、後ろはうなじまで
                el = 89 - (89 - low) * j / nv
                p = self.on_dome(az, el, -0.001)
                cv.append(p)
                cu.append(A.uv_at(p, 2, 0.83 * math.sin(math.radians(az) * 9)))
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

    def build(self):
        self.crown()
        self.pull()
        self.curtain()
        self.bangs()
        self.strands()
        self.bundles()
        self.sheets()
        self.cap()
        return self.A, self.B

    def materials(self, prefix="", seed=4):
        """頭の髪と長い髪の材質。"""
        pal = self.style["palette"]
        ring_v = (self.z_top - (self.head.z + 0.153)) / (self.z_top - self.z_bot)
        img = paint(self.V, prefix + "hair_tex", seed, ring_v, pal)
        head = self.V.toon(prefix + "hair", img, shadow=pal["shadow"], rim=0.22, lit_range=(-0.1, 0.35))
        back = self.V.toon(prefix + "back_hair", img, shadow=pal["shadow_back"], rim=0.3, lit_range=(0.0, 0.45))
        return head, back
