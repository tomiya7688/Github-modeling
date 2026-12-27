"""高精細版のアニメ髪 (厚みのある房のメッシュ)。mmd_base の素体と頭に生やす。

使い方::

    import mmd_base as mb, hq_hair
    mb.reset()
    b = mb.Body(); head = mb.Head(b, mb.face_texture("F"))
    parts = hq_hair.make_hair(b, head, "twintail", color="blue")
    mb.shoot("a.png", "angle"); mb.export_glb("a.glb")
    hq_hair.add_bones(parts)          # 揺れ物ボーンが要るときだけ (GLB 書き出しの後で)

試験レンダリング::

    blender -b --factory-startup --python-exit-code 1 --python hq_hair.py -- [style ...] [--glb]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mmd_base as mb  # noqa: E402

STYLES = ("straight", "bob", "twintail", "sidetail", "ponytail")

# 名前 -> (基本色, 影色, 毛先色, 天使の輪の色)  sRGB
COLORS = {
    "black": ((66, 58, 76), (42, 36, 54), (96, 78, 112), (170, 165, 205)),
    "brown": ((150, 100, 76), (112, 70, 64), (188, 134, 98), (244, 214, 180)),
    "blonde": ((248, 214, 142), (220, 164, 112), (255, 232, 184), (255, 251, 232)),
    "blue": ((166, 214, 250), (118, 166, 230), (200, 236, 252), (244, 253, 255)),
    "pink": ((250, 178, 196), (222, 126, 164), (255, 208, 214), (255, 242, 244)),
    "white": ((236, 236, 246), (188, 186, 218), (250, 246, 252), (255, 255, 255)),
}

# straight/bob: あごから毛先まで下がる量。結ぶ髪型: 房の長さ。(身長1.50基準の m)
DEFAULT_LENGTH = {"straight": 0.37, "bob": -0.005, "twintail": 0.44,
                  "sidetail": 0.30, "ponytail": 0.42}

# 結び目 (角度[度] 0=正面 +=+X側, 高さ u 0=あご..1=頭頂)
TIES = {"twintail": {"L": (112, 0.79), "R": (-112, 0.79)},
        "sidetail": {"R": (-118, 0.34)},
        "ponytail": {"B": (180, 0.83)}}

PROFILE_LOCK = [0.42, 0.82, 1.0, 1.0, 0.97, 0.92, 0.86, 0.76, 0.54, 0.06]
PROFILE_BANG = [0.55, 0.92, 1.0, 0.93, 0.74, 0.45, 0.04]
PROFILE_WRAP = [0.10, 0.62, 0.95, 0.88, 0.55, 0.22]
PROFILE_TAIL = [0.30, 0.62, 0.92, 1.0, 0.94, 0.74, 0.44, 0.03]


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ====================================================================
# テクスチャ (横 = 頭を回る方向、縦 = 高さ)
# ====================================================================
def _texture(name, color, tip, ring, z_lo, z_hi, z_ring, h, seed):
    W, H = 1024, 1024
    rng = np.random.default_rng(seed)
    z = z_lo + (z_hi - z_lo) * (np.arange(H) + 0.5) / H          # 下の行が先
    Z = z[:, None]
    u = (np.arange(W) + 0.5) / W
    az = u * 2 * math.pi

    def mix(img, rgb, a):
        return img + (np.array(rgb, float) - img) * a[..., None]

    img = np.empty((H, W, 3))
    img[:] = color
    # 階調: 下へ行くほど毛先色、頭頂はわずかに沈める
    t = np.clip((z_ring - 1.1 * h - Z) / (z_ring - 1.1 * h - z_lo + 1e-6), 0, 1)
    img = mix(img, tip, np.broadcast_to(t ** 0.9, (H, W)))
    top = np.clip((Z - (z_ring + 0.07 * h)) / (0.14 * h), 0, 1)
    img = mix(img, [c * 0.86 for c in color], np.broadcast_to(top, (H, W)))

    def noise(n):                        # 周期的な 1 次元ノイズ
        v = rng.random(n)
        return np.interp(u * n, np.arange(n + 1), np.append(v, v[0]))

    # 毛筋
    fine, coarse = noise(230), noise(70)
    dark = np.clip((fine - 0.72) * 4, 0, 1) * np.clip((coarse - 0.3) * 2, 0, 1)
    light = np.clip((0.26 - fine) * 4, 0, 1)
    fade = 0.55 + 0.45 * np.sin((Z - z_lo) / h * 7.0 + noise(40)[None, :] * 6)
    img = mix(img, [c * 0.80 for c in color], dark[None, :] * fade * 0.55)
    img = mix(img, ring, light[None, :] * fade * 0.16)

    # 天使の輪: ぎざぎざの帯 + 下の細い帯
    teeth = np.abs(((u * 41) % 1.0) - 0.5) * 2
    amp = 0.35 + noise(23)
    center = z_ring + h * 0.012 * np.sin(az * 3) + h * 0.020 * (teeth - 0.5) * amp
    half = h * (0.010 + 0.016 * teeth * amp)
    d = Z - center[None, :]
    body = np.clip((half - np.abs(d)) / (h * 0.006) + 0.5, 0, 1)
    gap = np.clip((noise(31) - 0.16) * 6, 0, 1)
    img = mix(img, ring, body * gap[None, :] * 0.92)
    glow = np.exp(-((Z - z_ring) / (h * 0.065)) ** 2)
    img = mix(img, ring, np.broadcast_to(glow * 0.16, (H, W)))
    thin = np.clip((h * 0.0045 - np.abs(d + h * 0.062)) / (h * 0.003) + 0.5, 0, 1)
    img = mix(img, ring, thin * np.clip((noise(57) - 0.45) * 5, 0, 1)[None, :] * 0.7)

    rgba = np.ones((H, W, 4), np.float32)
    rgba[..., :3] = np.clip(img / 255, 0, 1)
    bi = bpy.data.images.new(name, W, H, alpha=True)
    bi.pixels.foreach_set(rgba.ravel())
    bi.pack()
    return bi


# ====================================================================
# 房
# ====================================================================
class _Hair:
    def __init__(self, body, head, seed):
        self.b, self.head = body, head
        self.h, self.hk, self.k = head.h, body.hk, body.k
        self.c = head.center
        self.rng = random.Random(seed)
        self.head_bvh = self._bvh([head.obj] + head.ears)
        self.body_bvh = self._bvh([body.obj])
        self.parts = {}              # 部位名 -> 房のリスト
        self.margin = 1.0

    @staticmethod
    def _bvh(objs):
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys = [], []
        for o in objs:
            hidden = [m for m in o.modifiers if m.name == "Outline" and m.show_viewport]
            for m in hidden:
                m.show_viewport = False
            dg = bpy.context.evaluated_depsgraph_get()
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            n = len(verts)
            verts += [o.matrix_world @ v.co for v in me.vertices]
            polys += [[n + i for i in p.vertices] for p in me.polygons]
            ev.to_mesh_clear()
            for m in hidden:
                m.show_viewport = True
        return BVHTree.FromPolygons(verts, polys)

    def clear(self, p, head_gap, body_gap):
        """p が頭や体から指定の距離より内側なら押し出す。"""
        for bvh, gap in ((self.head_bvh, head_gap), (self.body_bvh, body_gap)):
            loc, n, _, dist = bvh.find_nearest(p, 0.06)
            if loc is None:
                continue
            d = p - loc
            if d.dot(n) < 0:
                p = loc + n * gap
            elif dist < gap:
                p = loc + (d.normalized() if dist > 1e-6 else n) * gap
        return p

    def S(self, u, deg, off=0.016):
        return self.head.surface(u, math.radians(deg), off * self.hk)

    def surf_dir(self, d, off):
        """中心から d 方向の頭の表面。"""
        d = d.normalized()
        hit, n, _, _ = self.head_bvh.ray_cast(self.c + d * (1.4 * self.h), -d, 1.4 * self.h)
        if hit is None:
            hit, n = self.c + d * (0.45 * self.h), d
        return hit + n * off * self.hk, n

    def lock(self, part, ctrl, width, thick=None, profile=PROFILE_LOCK, n=40, segs=12,
             drape=True, outward=None, wave=0.0, phase=0.0, waves=1.3, head_gap=0.0125,
             split=0.0):
        """制御点列から房を 1 本作る。outward: 各点の外向き (省略時は頭の軸から)。"""
        path = mb.catmull([Vector(p) for p in ctrl], n)
        thick = width * 0.46 if thick is None else thick
        prof = mb.catmull(profile, n)
        if wave:
            for i in range(n):
                s = i / (n - 1)
                t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
                lat = t.cross(Vector((0, 1, 0)))
                if lat.length > 1e-5:
                    path[i] = path[i] + lat.normalized() * (
                        wave * _smooth(s * 1.6 - 0.4) * math.sin(math.tau * waves * s + phase))
        if drape:
            hg = head_gap * self.hk * self.margin
            body_gap = [(0.003 + thick * prof[i] * 0.6) for i in range(n)]
            for i in range(1, n):
                new = self.clear(path[i], hg, body_gap[i])
                delta = new - path[i]
                path[i] = new
                if delta.length > 1e-5:                # 押し出した分を毛先側へも伝える
                    for j in range(i + 1, n):
                        path[j] += Vector((delta.x, delta.y, 0)) * 0.9 ** (j - i - 1)
            for _ in range(3):
                path[1:-1] = [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4
                              for i in range(1, n - 1)]
            for i in range(1, n):
                path[i] = self.clear(path[i], hg, body_gap[i])

        rings, prev = [], None
        for i, p in enumerate(path):
            t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
            if outward:
                out = Vector(outward[i])
            else:
                out = p - Vector((self.c.x, self.c.y, min(p.z, self.c.z)))
            out = out - t * out.dot(t)
            if out.length < 1e-5:
                out = prev.copy() if prev else t.orthogonal()
            out.normalize()
            if prev:
                if prev.dot(out) < 0:
                    out = -out
                out = prev.lerp(out, 0.6).normalized()
                out = (out - t * out.dot(t)).normalized()
            prev = out
            side = t.cross(out).normalized()
            w = max(0.00025, width * prof[i])
            th = max(0.0002, thick * prof[i] ** 0.8)
            ring = []
            for k in range(segs):
                a = math.tau * k / segs
                cs, sn = math.cos(a), math.sin(a)
                # 外は稜のある丸み、内は浅め。両端は内へ巻いて厚みを残す
                y = th * sn * ((1.0 + 0.22 * max(0.0, sn) ** 6) if sn > 0 else 0.6)
                ring.append(p + side * (w * cs) + out * (y - th * 0.45 * cs * cs))
            rings.append(ring)
        self.parts.setdefault(part, []).append((rings, path))
        if split:                                      # 毛先の割れ
            j = int(n * 0.55)
            t = (path[-1] - path[j]).normalized()
            lat = t.cross(prev).normalized() * split
            sub = [path[j], path[int(n * 0.72)] + lat * width * 0.6,
                   path[int(n * 0.87)] + lat * width * 1.3, path[-1] + lat * width * 2.0 +
                   Vector((0, 0, width * 0.5))]
            self.lock(part, sub, width * 0.36, thick * 0.55, [0.5, 1.0, 0.7, 0.04], n=16,
                      segs=8, drape=False, outward=[out] * 16)
        return path

    # ---------------- 前髪と顔まわり ----------------
    def bangs(self, extra):
        rng = self.rng
        drop = extra / self.h
        # (毛先の角度, 毛先の高さ u, 半幅/頭, 根元の角度, 浮き)
        main = [(-60, 0.37, 0.088, -38, 0.022), (-41, 0.48, 0.100, -24, 0.025),
                (-23, 0.55, 0.100, -10, 0.022), (-7, 0.50, 0.092, 2, 0.026),
                (8, 0.53, 0.092, 12, 0.022), (24, 0.54, 0.100, 22, 0.025),
                (42, 0.49, 0.098, 30, 0.022), (60, 0.36, 0.088, 40, 0.024)]
        thin = [(-31, 0.50, 0.045, -16, 0.030), (1, 0.47, 0.040, 6, 0.032),
                (33, 0.50, 0.045, 27, 0.030), (-50, 0.40, 0.040, -30, 0.029),
                (52, 0.41, 0.038, 36, 0.030)]
        for i, (deg, u, w, root, lift) in enumerate(main + thin):
            u = max(u - drop + rng.uniform(-0.012, 0.012), 0.10)
            self.lock("bangs_" + ("R" if deg < -20 else "L" if deg > 20 else "C"),
                      [self.S(0.965, root * 0.5, 0.010), self.S(0.905, root, lift),
                       self.S(0.78, (root * 2 + deg) / 3, lift + 0.002),
                       self.S((u + 0.73) / 2, deg * 0.93 + root * 0.07, lift),
                       self.S(u, deg - 3, lift - 0.002)],
                      w * self.h, w * self.h * 0.30, PROFILE_BANG, n=32, drape=False,
                      split=(1.0 if i % 2 else -1.0) if i in (1, 5) else 0.0)

    def face_locks(self, z_end, inner=True):
        """耳の前の触角。"""
        sh = self.b.params.shoulder
        for s, tag in ((-1, "R"), (1, "L")):
            end = self.b.p(s * 0.088 * sh, -0.075, z_end)
            mid = self.S(0.16, s * 66, 0.030)
            self.lock("side_" + tag,
                      [self.S(0.93, s * 40, 0.012), self.S(0.75, s * 60, 0.028),
                       self.S(0.45, s * 66, 0.030), mid, mid.lerp(end, 0.5) +
                       Vector((s * 0.006, -0.004, 0)), end],
                      0.070 * self.h, profile=PROFILE_LOCK, n=48, split=-s)
            if inner:
                self.lock("side_" + tag,
                          [self.S(0.90, s * 56, 0.012), self.S(0.66, s * 70, 0.026),
                           self.S(0.35, s * 74, 0.028), self.S(0.10, s * 72, 0.036),
                           self.b.p(s * 0.092 * sh, -0.045, z_end + 0.05)],
                          0.045 * self.h, n=40)

    # ---------------- 下ろした髪 ----------------
    def straight(self, length):
        rng = self.rng
        h, b = self.h, self.b
        z_end = self.head.z0 / self.k - length           # 基準座標の毛先の高さ
        sh = b.params.shoulder
        # (本数, 角度の範囲, 半幅, 浮き, 毛先の高さの加算)
        layers = [(15, 80, 0.128, 0.016, 0.00), (13, 90, 0.100, 0.024, 0.040),
                  (8, 108, 0.070, 0.031, 0.100)]
        for li, (num, start, w, off, dz) in enumerate(layers):
            for i in range(num):
                f = i / (num - 1)
                deg = start + f * (360 - 2 * start) + rng.uniform(-4, 4)
                sx, cy = math.sin(math.radians(deg)), math.cos(math.radians(deg))
                zend = z_end + dz + rng.uniform(-0.014, 0.014) + 0.05 * max(cy, 0) ** 2
                zend = min(zend, self.head.z0 / self.k - 0.03)
                front = _smooth((cy + 0.25) / 0.8)       # 前寄りの房は肩の前へ
                x = sx * (0.150 + 0.008 * li) * sh
                y = -cy * (0.120 + 0.008 * li) * (1 - front) - 0.070 * front + 0.012
                ctrl = [self.S(0.975, deg * 0.25 + 135 * (1 - abs(deg - 180) / 180), 0.010),
                        self.S(0.89, deg, off), self.S(0.64, deg, off + 0.004),
                        self.S(0.36, deg, off + 0.006),
                        b.p(x * 0.86, y * 0.90 + 0.006, max(1.215, zend + 0.02))]
                if zend < 1.17:
                    ctrl.append(b.p(x, y, (1.215 + zend) / 2))
                ctrl.append(b.p(x * 0.88 + 0.008 * math.sin(i * 2.1), y * 0.88, zend))   # 毛先は少し内へ
                part = "back_%d" % min(int(f * 5), 4)
                self.lock(part, ctrl, w * h * rng.uniform(0.88, 1.12), None, PROFILE_LOCK,
                          n=52, wave=0.006, phase=i * 1.7 + li,
                          split=(rng.choice((-1, 1)) if (i + li) % 5 == 0 and li else 0.0))

    def bob(self, length):
        rng = self.rng
        h, z0 = self.h, self.head.z0
        z_end = z0 - length * self.k
        layers = [(17, 66, 0.115, 0.017, 0.02), (16, 74, 0.088, 0.026, 0.11)]
        for li, (num, start, w, off, lift) in enumerate(layers):
            for i in range(num):
                f = i / (num - 1)
                deg = start + f * (360 - 2 * start) + rng.uniform(-3.5, 3.5)
                sx, cy = math.sin(math.radians(deg)), math.cos(math.radians(deg))
                zend = z_end + (lift + rng.uniform(-0.025, 0.025) + 0.10 * max(-cy, 0)) * h
                base = self.S(0.34, deg, off + 0.012)
                tz = min(zend + 0.03 * h, base.z - 0.10 * h)
                low = Vector((base.x * 1.08, self.c.y + (base.y - self.c.y) * 1.08,
                              tz + (base.z - tz) * 0.45))        # 点が詰まると折れるので中間に置く
                tip = Vector((base.x * 0.93, self.c.y + (base.y - self.c.y) * 0.93,
                              tz))
                ctrl = [self.S(0.975, deg * 0.25 + 135 * (1 - abs(deg - 180) / 180), 0.010),
                        self.S(0.89, deg, off), self.S(0.63, deg, off + 0.008), base, low, tip]
                self.lock("back_%d" % min(int(f * 5), 4), ctrl, w * h * rng.uniform(0.9, 1.1),
                          None, [0.40, 0.82, 1.0, 1.0, 0.95, 0.80, 0.50, 0.05], n=40,
                          head_gap=0.012)

    # ---------------- 結ぶ髪 ----------------
    def gather(self, ties):
        """生え際と頭頂から結び目へ向かう房。ties: {名前: (角度, u)}。"""
        rng = self.rng
        hair_u = lambda a: float(np.interp(a, [0, 45, 75, 100, 130, 180],
                                           [0.80, 0.73, 0.55, 0.42, 0.14, 0.07]))
        roots = []
        for i in range(34):
            deg = -180 + 360 * (i + 0.5) / 34
            roots.append((deg, hair_u(abs(deg)), 0.014))
        for i in range(22):                              # 上の段
            deg = -180 + 360 * (i + 0.2) / 22
            roots.append((deg, min(hair_u(abs(deg)) + 0.19, 0.94), 0.019))
        for deg, u, off in roots:
            if len(ties) == 2:
                key = "L" if deg > 0 else "R"
            else:
                key = next(iter(ties))
            tdeg, tu = ties[key]
            delta = tdeg - deg
            if abs(deg) > 50 and deg * tdeg < 0:         # 反対側の毛は顔側でなく後ろを回す
                delta = (360 - abs(deg) - abs(tdeg)) * math.copysign(1, deg)
            if abs(delta) < 6 and abs(tu - u) < 0.08:
                continue
            n = max(7, int(abs(delta) / 22) + 5)
            off += rng.uniform(-0.0015, 0.0015)
            ridge = rng.choice((-0.004, 0.0, 0.006))          # 房ごとの段差
            wide = rng.uniform(0.075, 0.105)
            ctrl = []
            for j in range(n):
                t = j / (n - 1)
                a = deg + delta * t
                wa = abs((a + 180) % 360 - 180)
                uu = u + (tu - u) * _smooth(t)
                if t < 0.75:                             # 生え際より下 (顔や首) を通らない
                    uu = max(uu, hair_u(wa))
                back = _smooth((wa - 60) / 70)       # 後ろほどふくらませる
                puff = (0.005 + (0.010 + ridge) * back) * math.sin(math.pi * t) ** 0.8
                ctrl.append(self.S(min(uu, 0.97), a, 0.008 if j == 0 else off + puff))
            self.lock("wrap_" + key, ctrl, wide * self.h, 0.030 * self.h, PROFILE_WRAP,
                      n=max(28, n * 4), segs=10, drape=False)

    def nape(self, ties):
        """後ろ中央の分け目にかぶせる房と、毛流れの束と、首を隠すうなじの房。"""
        for key, (tdeg, tu) in ties.items():
            s = 1 if tdeg > 0 else -1
            # 生え際・頭頂から結び目へ流れる細い束 (後頭部が一枚の面に見えないように)
            for deg, u, lift in ((178, 0.20, 0.036), (164, 0.34, 0.044), (172, 0.52, 0.048),
                                 (150, 0.16, 0.038), (158, 0.68, 0.046), (130, 0.30, 0.036)):
                ctrl = []
                for j in range(7):
                    t = j / 6
                    a = s * deg + (tdeg - s * deg) * t
                    ctrl.append(self.S(u + (tu - u) * _smooth(t), a,
                                       0.014 + (lift - 0.022) * math.sin(math.pi * t) ** 0.7))
                self.lock("wrap_" + key, ctrl, 0.046 * self.h, 0.020 * self.h, PROFILE_WRAP,
                          n=32, segs=10, drape=False)
            self.lock("wrap_" + key,
                      [self.S(0.93, s * 178, 0.030), self.S(0.86, s * 166, 0.042),
                       self.S(0.80, s * 145, 0.040), self.S(tu, tdeg * 1.08, 0.026)],
                      0.085 * self.h, 0.030 * self.h, PROFILE_WRAP, n=32, segs=10, drape=False)
        for i, deg in enumerate((126, 146, 164, 180, 196, 214, 234)):
            off = 0.016 + 0.004 * (i % 2)
            side = math.sin(math.radians(deg))
            self.lock("back_nape",
                      [self.S(0.50, deg, off - 0.004), self.S(0.26, deg, off), self.S(0.10, deg, off),
                       self.S(0.02, deg + 7 * side, off) + Vector((0, 0, -0.045 - 0.012 * (i % 3)))],
                      0.085 * self.h, 0.022 * self.h, PROFILE_LOCK, n=28, segs=10, head_gap=0.010)
        self.lock("back_nape",                              # 後ろ中央の下の隙間をふさぐ
                  [self.S(0.62, 180, 0.008), self.S(0.40, 180, 0.015), self.S(0.20, 180, 0.017),
                   self.S(0.04, 180, 0.016)],
                  0.095 * self.h, 0.024 * self.h, PROFILE_LOCK, n=28, segs=10, drape=False)

    def tail(self, key, tie, path_ctrl, length, radius):
        """結び目から先の房の束。path_ctrl: 中心線の制御点。"""
        rng = self.rng
        h = self.h
        n = 48
        core = mb.catmull(path_ctrl, n)
        # 長さを合わせる
        total = sum((core[i + 1] - core[i]).length for i in range(n - 1))
        core = [core[0] + (p - core[0]) * (length / total) for p in core]
        for i in range(1, n):
            new = self.clear(core[i], radius * 1.1, radius * min(1.0, i / 10) + 0.004)
            delta = new - core[i]
            core[i] = new
            if delta.length > 1e-5:
                for j in range(i + 1, n):
                    core[j] += delta * 0.93 ** (j - i - 1)
        for _ in range(8):
            core[1:-1] = [(core[i - 1] + core[i] * 2 + core[i + 1]) / 4 for i in range(1, n - 1)]
        frames = mb._frames(core, (1, 0, 0))

        def env(s):                                       # 束の半径の形
            if s < 0.35:
                return 0.18 + 0.82 * _smooth(s / 0.35)
            return 1.0 - 0.45 * _smooth((s - 0.55) / 0.45)

        # (本数, 半径の割合, 半幅/束半径, 長さの範囲)
        for num, rr, ww, lr in ((5, 0.30, 0.66, (0.80, 0.95)), (9, 0.78, 0.50, (0.76, 1.0)),
                                (6, 1.10, 0.30, (0.55, 0.90))):
            a0 = rng.uniform(0, 6.3)
            for k in range(num):
                th = a0 + math.tau * k / num + rng.uniform(-0.2, 0.2)
                frac = 1.0 if (rr > 0.7 and rr < 1.0 and k == 0) else rng.uniform(*lr)
                twist = rng.uniform(-0.2, 0.7)
                ctrl, outs = [], []
                m = 10
                for j in range(m):
                    s = j / (m - 1) * frac
                    idx = s * (n - 1)
                    i0 = min(int(idx), n - 2)
                    f = idx - i0
                    p = core[i0].lerp(core[i0 + 1], f)
                    _t, a, b_ = frames[i0]
                    ang = th + twist * s * 2.2
                    radial = a * math.cos(ang) + b_ * math.sin(ang)
                    r = radius * rr * env(s)
                    flick = radius * 0.55 * _smooth((s / frac - 0.72) / 0.28) * (rr - 0.3)
                    wav = radius * 0.16 * math.sin(s * 9 + th * 2) * s
                    ctrl.append(p + radial * (r + flick + wav))
                    outs.append(radial)
                N = 42
                outward = mb.catmull(outs, N)
                self.lock("tail_" + key, ctrl, radius * ww * rng.uniform(0.85, 1.15),
                          radius * ww * 0.55, PROFILE_TAIL, n=N, segs=12, drape=False,
                          outward=outward, split=(rng.choice((-1, 1)) if k % 4 == 1 else 0.0))
        return core


# ====================================================================
# 組み立て
# ====================================================================
def _uv(ob, center, z_lo, z_hi):
    """横 = 頭の軸まわりの角度、縦 = 高さ。"""
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        us = []
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            us.append(math.atan2(v.x - center.x, -(v.y - center.y)) / math.tau + 0.5)
        if max(us) - min(us) > 0.5:                      # 継ぎ目をまたぐ面
            us = [u + 1 if u < 0.5 else u for u in us]
        for li, u in zip(poly.loop_indices, us):
            v = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (u, (v.z - z_lo) / (z_hi - z_lo))


def _build_part(name, locks, mat):
    """房をまとめて 1 オブジェクトにする。ボーン用に頂点属性と経路を残す。"""
    verts, faces, along, ids, chains = [], [], [], [], []
    for li, (rings, path) in enumerate(locks):
        n, m = len(rings), len(rings[0])
        base = len(verts)
        for i, r in enumerate(rings):
            verts += r
            along += [i / (n - 1)] * m
            ids += [li] * m
        for i in range(n - 1):
            a, b = base + i * m, base + (i + 1) * m
            for k in range(m):
                j = (k + 1) % m
                faces.append((a + k, a + j, b + j, b + k))
        for ring_i, rev, t in ((0, True, 0.0), (n - 1, False, 1.0)):
            c = len(verts)
            verts.append(sum(rings[ring_i], Vector()) / m)
            along.append(t)
            ids.append(li)
            start = base + ring_i * m
            for k in range(m):
                f = (start + k, start + (k + 1) % m, c)
                faces.append(f[::-1] if rev else f)
        step = [path[round(i * (len(path) - 1) / 8)] for i in range(9)]
        chains.append([[round(v, 5) for v in p] for p in step])
    ob = mb.new_object(name, verts, faces, mat)
    me = ob.data
    me.attributes.new("lock_t", "FLOAT", "POINT").data.foreach_set("value", along)
    me.attributes.new("lock_id", "INT", "POINT").data.foreach_set("value", ids)
    ob["hair_chains"] = json.dumps(chains)
    return ob


def _band(name, center, axis, radius, mat):
    """結び目のリング。"""
    axis = axis.normalized()
    a = axis.orthogonal().normalized()
    b = axis.cross(a)
    pts = [center + (a * math.cos(t) + b * math.sin(t)) * radius
           for t in (math.tau * i / 40 for i in range(40))]
    nu, nv, r = len(pts), 10, radius * 0.24
    verts, faces = [], []
    for i, p in enumerate(pts):
        e = (p - center).normalized()
        for j in range(nv):
            s = math.tau * j / nv
            verts.append(p + e * (r * math.cos(s)) + axis * (r * 1.5 * math.sin(s)))
    for i in range(nu):
        for j in range(nv):
            k, l = (i + 1) % nu, (j + 1) % nv
            faces.append((i * nv + j, k * nv + j, k * nv + l, i * nv + l))
    return mb.new_object(name, verts, faces, mat)


def make_hair(body, head, style="straight", color="brown", length=None, *, bangs=True,
              bang_length=0.0, side_locks=True, seed=1, band_color=(236, 96, 128),
              outline=True, name=None):
    """髪を作ってコレクション name (省略時 HQHair_<style>) に入れ、オブジェクト一覧を返す。

    style: straight / bob / twintail / sidetail / ponytail
    color: COLORS のキーか (基本色, 影色, 毛先色, 輪の色) の sRGB 4 組
    length: straight,bob はあごから毛先まで下がる量、他は房の長さ (身長1.50基準の m)
    bang_length: 前髪を伸ばす量 (m, 負で短く)
    各部位のオブジェクトは cap / bangs / side / back / wrap / tail ごとに分かれ、
    add_bones() で揺れ物ボーンを足せる。
    """
    if style not in STYLES:
        raise ValueError(f"style は {STYLES} のいずれか")
    name = name or "HQHair_" + style
    base, shadow, tip, ring = COLORS[color] if isinstance(color, str) else color
    length = DEFAULT_LENGTH[style] if length is None else length
    H = _Hair(body, head, seed)
    b, h, k = body, head.h, body.k
    z_lo, z_hi = head.z0 - 0.55 * k, head.z0 + h * 1.10
    img = _texture(name + "Tex", base, tip, ring, z_lo, z_hi, head.z0 + 0.835 * h, h, seed)
    mat = mb.toon(name + "Mat", base, shadow, image=img, edge=0.06, soft=0.035)

    ties = TIES.get(style, {})
    rings = []
    with mb.group(name) as col:
        if bangs:
            H.bangs(bang_length)
        if side_locks:
            H.face_locks({"straight": 1.075, "bob": 1.245}.get(style, 1.165),
                         inner=style != "bob")
        if style == "straight":
            H.straight(length)
        elif style == "bob":
            H.bob(length)
        else:
            H.gather(ties)
            if style == "twintail":
                H.nape(ties)
            sh = b.params.shoulder
            for key, (deg, u) in ties.items():
                sx = math.sin(math.radians(deg))
                s = 1 if sx >= 0 else -1
                tie = H.S(u, deg, 0.026)
                L = length * k
                if style == "twintail":
                    ctrl = [tie, tie + Vector((s * 0.055, 0.012, 0.022)),
                            tie + Vector((s * 0.105, 0.024, -0.045)),
                            tie + Vector((s * 0.115, 0.028, -0.17)),
                            tie + Vector((s * 0.105, 0.015, -0.30)),
                            tie + Vector((s * 0.135, 0.000, -0.42))]
                    radius = 0.175 * h
                elif style == "ponytail":
                    ctrl = [tie, tie + Vector((0, 0.065, 0.030)), tie + Vector((0, 0.125, -0.02)),
                            tie + Vector((0.004, 0.135, -0.15)),
                            tie + Vector((-0.006, 0.105, -0.29)),
                            tie + Vector((0.012, 0.115, -0.40))]
                    radius = 0.21 * h
                else:                                    # 肩の前へ垂らす
                    ctrl = [tie, tie + Vector((s * 0.035, -0.008, -0.022)),
                            b.p(s * 0.112 * sh, -0.030, 1.215),
                            b.p(s * 0.100 * sh, -0.095, 1.150),
                            b.p(s * 0.093 * sh, -0.105, 1.040),
                            b.p(s * 0.112 * sh, -0.098, 0.950)]
                    radius = 0.145 * h
                core = H.tail(key, tie, ctrl, L, radius)
                rings.append((key, core[2], core[4] - core[0], radius * 0.40))

        made = []
        for part, locks in H.parts.items():
            made.append(_build_part(f"{name}_{part}", locks, mat))
            made[-1]["hair_part"] = part
        cap = mb.hair_cap(head, mat, off=0.011, front=0.80, side=0.42, back=0.09,
                          name=name + "_cap")
        made.append(cap)
        for ob in made:
            _uv(ob, H.c, z_lo, z_hi)
        line = tuple(int(c * f) for c, f in zip(shadow, (0.58, 0.50, 0.62)))
        for ob in made:
            ob["line"] = 0.00085 * body.hk
            ob["line_color"] = list(line)
        if rings:
            bm_ = mb.toon(name + "Band", band_color)
            for key, c, axis, r in rings:
                o = _band(f"{name}_band_{key}", c, axis, r, bm_)
                o["line"] = 0.0009 * body.hk
                made.append(o)
        if outline:
            for ob in made:
                mb.outline(ob, ob["line"], tuple(int(v) for v in ob.get("line_color", line)))
    return made


def add_bones(parts, segments=4, name="HairRig"):
    """部位 (bangs_* / side_* / back_* / tail_*) ごとに骨の鎖を作り、重みを付ける。

    根元は "head" 骨に固定し、毛先へ行くほど鎖の骨に従う。返り値はアーマチュア。
    PMX 用の剛体やジョイントは含まない。wrap と cap は head 骨に固定する。
    mb.export_glb はメッシュ専用でアーマチュアを書き出せないので、GLB は add_bones の前に書き出す。
    """
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    meshes = [o for o in parts if o.type == "MESH"]
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices if o.name.endswith("_cap")]
    c = sum(pts, Vector()) / len(pts) if pts else Vector((0, 0, 1.38))
    head_b = arm.edit_bones.new("head")
    head_b.head, head_b.tail = c - Vector((0, 0, 0.09)), c + Vector((0, 0, 0.04))
    plan = []
    for ob in meshes:
        part = ob.get("hair_part", "")
        if "hair_chains" not in ob or part.startswith("wrap"):
            plan.append((ob, None, []))
            continue
        chains = json.loads(ob["hair_chains"])
        mean = [sum((Vector(ch[i]) for ch in chains), Vector()) / len(chains) for i in range(9)]
        start = 1 if part.startswith("tail") else 3          # 鎖を始める位置 (0..8)
        idx = [start + (8 - start) * i / segments for i in range(segments + 1)]
        joint = [mean[int(i)].lerp(mean[min(int(i) + 1, 8)], i - int(i)) for i in idx]
        parent, names = head_b, []
        for i in range(segments):
            eb = arm.edit_bones.new(f"hair_{part}_{i}")
            eb.head, eb.tail = joint[i], joint[i + 1]
            eb.parent = parent
            eb.use_connect = i > 0
            parent = eb
            names.append(eb.name)
        plan.append((ob, start / 8, names))
    bpy.ops.object.mode_set(mode="OBJECT")
    for ob, t0, names in plan:
        nv = len(ob.data.vertices)
        groups = [ob.vertex_groups.new(name=n) for n in ["head"] + names]
        if not names:
            groups[0].add(range(nv), 1.0, "REPLACE")
        else:
            t = [0.0] * nv
            ob.data.attributes["lock_t"].data.foreach_get("value", t)
            for i, v in enumerate(t):
                x = (v - t0) / (1 - t0) * len(names)       # 0=鎖の始点
                x = min(max(x + 0.5, 0.0), len(names))
                lo = int(x)
                f = x - lo
                groups[lo].add([i], 1 - f, "REPLACE")
                if f > 0 and lo + 1 < len(groups):
                    groups[lo + 1].add([i], f, "REPLACE")
        mod = ob.modifiers.new("Rig", "ARMATURE")
        mod.object = rig
        while ob.modifiers[0] != mod:                       # 輪郭線より前に
            ob.modifiers.move(ob.modifiers.find(mod.name), 0)
        ob.parent = rig
    return rig


def inside_ratio(parts, body, head, tol=0.0015):
    """房の頂点が頭や体に tol より深く入っている割合。{部位: 割合}。"""
    H = _Hair(body, head, 0)
    out = {}
    for o in parts:
        if o.type != "MESH" or "hair_chains" not in o:
            continue
        bad = 0
        for v in o.data.vertices:
            for bvh in (H.head_bvh, H.body_bvh):
                loc, n, _, dist = bvh.find_nearest(v.co, 0.05)
                if loc is not None and dist > tol and (v.co - loc).dot(n) < 0:
                    bad += 1
                    break
        out[o["hair_part"]] = round(bad / len(o.data.vertices), 4)
    return out


# ====================================================================
# 試験
# ====================================================================
OUT = os.path.join(HERE, "output", "hq", "hair")
TEST_COLOR = {"straight": "black", "bob": "brown", "twintail": "blue",
              "sidetail": "blonde", "ponytail": "pink"}


def test(style, glb=False, color=None, views=("front", "angle", "side", "back")):
    import time
    mb.reset(samples=6, threads=1)
    b = mb.Body()
    head = mb.Head(b, mb.face_texture("Face", iris=(90, 140, 215)))
    inner = mb.skin_layer(b, "Inner", mb.toon("InnerMat", (245, 245, 250)), 0.74, 1.10,
                          x_max=0.09)
    mb.outline_all()
    t0 = time.time()
    parts = make_hair(b, head, style, color or TEST_COLOR[style])
    t1 = time.time()
    bpy.context.view_layer.update()
    print(f"RESULT {style}: {t1 - t0:.1f}s objects {len(parts)} "
          f"verts {sum(len(o.data.vertices) for o in parts)}")
    print("RESULT inside", inside_ratio(parts, b, head))
    print("RESULT nonmanifold", mb.check(parts))
    del inner
    paths = []
    low = style != "bob"
    target = Vector((0, 0.01, head.z0 - (0.085 if low else -0.06)))
    for v in views:
        p = os.path.join(OUT, f"_{style}_{v}.png")
        mb.shoot(p, v, (700 if low else 560, 760), target=target,
                 frame=0.70 if low else 0.46)
        paths.append(p)
    mb.side_by_side(paths, os.path.join(OUT, style + ".png"))
    for p in paths:
        os.remove(p)
    if glb:
        path = os.path.join(OUT, style + ".glb")
        mb.export_glb(path)
        print(f"RESULT glb {os.path.getsize(path) / 1e6:.1f}MB")
        rig = add_bones(parts)
        print(f"RESULT bones {len(rig.data.bones)}")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    os.makedirs(OUT, exist_ok=True)
    for s in [a for a in args if a in STYLES] or STYLES:
        test(s, "--glb" in args)
