"""高精細版のアニメ顔 (MMD でよくある作り込み系)。mmd_base の上に載せる。

使い方::

    import mmd_base as mb, hq_face as hq
    mb.reset(threads=1)
    b = mb.Body()
    head = hq.HQHead(b, hq.FaceStyle(iris=(60, 175, 235)))
    head.set_expression("まばたき", 1.0)     # MORPHS のどれか。値は 0..1
    head.reset_expression()
    hq.export_glb("out/A.glb")               # シェイプキー付きで書き出す

HQHead は mb.Head の派生で、surface(u, theta, off) / center / h / body を持つので
mb.hair_cap などがそのまま使える。

目・眉・口は別部品ではなく、頭の面そのもの (テクスチャ) に描く。頭の格子はまぶたと
唇の線に沿って並んでいて、シェイプキーは格子の高さを並べ直すだけ。そのため閉じた
まぶたや開いた口も面から浮かない。口の中は閉じた状態で幅ゼロの帯 (材質 2 つ目)。
寸法の単位は「頭の高さ = 1」(u: 0=あご .. 1=頭頂)。
"""
import math
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Vector

import mmd_base as mb

MORPHS = ("まばたき", "笑い", "あ", "い", "う", "え", "お")
# 口の形: (上へ, 下へ, 半幅の倍率, 丸み)
MOUTH = {"あ": (0.008, 0.066, 1.00, 0.6), "い": (0.007, 0.020, 1.30, 0.45),
         "う": (0.010, 0.020, 0.55, 0.5), "え": (0.008, 0.040, 1.20, 0.5),
         "お": (0.014, 0.050, 0.68, 0.5)}
MOUTH_Z, MOUTH_W = 0.170, 0.062
BROW_Z = 0.548           # これより上は表情で動かさない
LOW_LASH = 0.038         # 下まつ毛の帯の幅
CREASE = 0.032           # 二重の線の帯の幅
CANVAS = 0.9             # テクスチャ 1 辺が表す長さ (mb._Canvas と同じ)


@dataclass
class FaceStyle:
    """顔の色と目の配置。色は 0-255。eye_scale は目の大きさ、tareme は + でたれ目。"""
    iris: tuple = (55, 160, 225)
    iris_top: tuple = None
    brow: tuple = (140, 100, 100)
    lash: tuple = (66, 38, 52)
    lip: tuple = (232, 120, 128)
    eye_scale: float = 1.0
    eye_dx: float = 0.176
    eye_z: float = 0.386
    tareme: float = 0.004
    blush: float = 0.8
    size: int = 2048


# ---- 目の形 (目の中心からの位置。u: + が目尻側) --------------------------------
def _dense(pts):
    p = mb.catmull([Vector((x, y, 0)) for x, y in pts], 200)
    u = np.array([v.x for v in p])
    return np.maximum.accumulate(u), np.array([v.y for v in p])


_UPPER = _dense([(-0.100, 0.006), (-0.074, 0.058), (-0.018, 0.090), (0.052, 0.086),
                 (0.108, 0.046)])
_LOWER = _dense([(-0.100, 0.006), (-0.080, -0.048), (-0.036, -0.083), (0.032, -0.087),
                 (0.084, -0.052), (0.108, 0.046)])
_FLICK = ([0.108, 0.152], [0.046, 0.026])                    # 目尻のはね (下の縁)
_THICK = ([-0.112, -0.100, -0.070, 0.0, 0.065, 0.108, 0.152],
          [0.001, 0.007, 0.020, 0.028, 0.036, 0.030, 0.0004])  # 上まつ毛の太さ
U0, U1, UF = -0.100, 0.108, 0.152


def _upper(u):
    """上まつ毛の下の縁 (= 目の上の輪郭。目尻より外は、はねの下の縁)。"""
    return np.where(u > U1, np.interp(u, *_FLICK), np.interp(u, *_UPPER))


def _lower(u):
    return np.where((u > U1) | (u < U0), _upper(u), np.interp(u, *_LOWER))


def _lash_top(u):
    return _upper(u) + np.interp(u, *_THICK)


def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _mouth_line(x):
    return MOUTH_Z + 0.014 * min(abs(x) / MOUTH_W, 1.0) ** 2


# ---- テクスチャ ---------------------------------------------------------------
def _paint_iris(c, cx, cz, k, side, eye, st):
    rx, rz = 0.074 * k, 0.100 * k
    top = np.array(st.iris_top or [v * f for v, f in zip(st.iris, (0.28, 0.24, 0.52))], float)
    base = np.array(st.iris, float)
    light = base * 0.35 + np.array((190, 255, 250)) * 0.65
    dark = top * 0.35
    sl, X, Z = c._box(cx - rx * 1.2, cz - rz * 1.2, cx + rx * 1.2, cz + rz * 1.2)
    clip = mb._inside(X, Z, np.array(eye))
    dx, dz = (X - cx) / rx, (Z - cz) / rz
    r, a = np.hypot(dx, dz), np.arctan2(dz, dx)
    aa = c.s * min(rx, rz)                                    # 縁をなめらかにする

    def edge(r0):
        return np.clip((r0 - r) * aa + 0.5, 0, 1)

    def step(a0, a1, v):
        t = np.clip((v - a0) / (a1 - a0), 0, 1)
        return t * t * (3 - 2 * t)

    def layer(cov, color):
        c.blend(sl, cov * clip, color)

    layer(edge(1.07), dark)                                   # 外周の輪
    t = step(-0.55, 0.75, dz)[..., None]
    layer(edge(0.93), base * (1 - t) + top * t)
    rng = np.random.default_rng(7)                            # 放射状の筋 (左右同じ模様)
    fib = sum(np.sin(a * f + p + 1.5 * np.sin(a * 3)) / 3
              for f, p in zip((23, 37, 61), rng.uniform(0, mb.TAU, 3)))
    ring = step(0.36, 0.52, r) * step(0.92, 0.66, r)
    low = step(0.35, -0.6, dz)
    layer(np.clip(fib, 0, 1) * ring * (0.20 + 0.65 * low), light)
    layer(np.clip(-fib, 0, 1) * ring * 0.45, dark)
    glow = np.exp(-((dx / 0.72) ** 2 + ((dz + 0.62) / 0.30) ** 2))
    layer(glow * edge(0.90) * 0.95, light)                    # 下側の照り返し
    crescent = edge(0.80) * (1 - np.clip((0.72 - np.hypot(dx, dz - 0.20)) * aa / 3 + 0.5, 0, 1))
    layer(crescent * step(0.0, -0.45, dz) * 0.75, light * 0.5 + 127)
    rp = np.hypot(dx / 0.40, (dz - 0.05) / 0.45)
    layer(step(1.55, 1.0, rp) * 0.45, dark)
    layer(np.clip((1 - rp) * aa * 0.3 + 0.5, 0, 1), top * 0.16)   # 瞳孔
    layer(step(0.10, 0.95, dz) * edge(1.07) * 0.88, (26, 16, 46))  # まつ毛の影

    def spot(ox, oz, sx, sz, color, alpha=1.0, rot=0.0):
        co, si = math.cos(rot), math.sin(rot)
        px, pz = dx - ox, dz - oz
        d = np.hypot((px * co + pz * si) / sx, (-px * si + pz * co) / sz)
        layer(np.clip((1 - d) * aa * min(sx, sz) + 0.5, 0, 1) * alpha, color)

    spot(0.30, 0.55, 0.42, 0.14, base * 0.5 + 100, 0.45, -0.45)    # 上の淡い映り込み
    spot(-0.40, 0.36, 0.30, 0.27, (255, 255, 255), 1.0, 0.6)       # 主ハイライト
    spot(0.44, -0.44, 0.16, 0.13, (255, 255, 255), 0.95)
    spot(-0.52, -0.22, 0.075, 0.062, (255, 255, 255), 0.9)
    spot(0.20, -0.66, 0.055, 0.045, (230, 255, 255), 0.8)


def face_texture(name, st, skin):
    """顔の肌・目・眉・鼻・唇を描いた画像を返す。"""
    c = mb._Canvas(st.size, skin)
    lash = st.lash
    warm = tuple(int(v * 0.55 + w * 0.45) for v, w in zip(lash, (190, 96, 90)))
    for side in (-1, 1):
        cx, cz, k = side * st.eye_dx, st.eye_z, st.eye_scale

        def q(u, v):
            lift = -st.tareme * max(float(u), 0) / 0.11
            return (cx + side * float(u) * k, cz + (float(v) + lift) * k)

        us = np.linspace(U0, U1, 48)
        eye = [q(u, _upper(u)) for u in us] + [q(u, _lower(u)) for u in us[::-1][1:-1]]
        # 目元の赤み
        c.soft(*q(0.01, 0.135), 0.135 * k, 0.055 * k, (255, 158, 140), 0.30)
        # 白目と上まぶたの影
        c.poly(eye, (255, 253, 252))
        c.soft(*q(0.0, 0.105), 0.17 * k, 0.085 * k, (160, 150, 196), 0.95, clip=eye)
        _paint_iris(c, *q(-0.003, -0.002), k, side, eye, st)
        # 下の輪郭
        c.stroke([q(u, _lower(u)) for u in (-0.066, -0.035, 0.0)], [0.001, 0.0035, 0.001], warm, 0.6)
        c.stroke([q(u, _lower(u)) for u in (0.015, 0.055, 0.084, 0.098)],
                 [0.001, 0.006, 0.008, 0.002], warm)
        for u, l in ((0.050, 0.016), (0.072, 0.020), (0.090, 0.016)):
            v = float(_lower(u))
            c.stroke([q(u - 0.004, v), q(u + 0.006, v - l)], [0.0055, 0.0006], lash, 0.9, n=10)
        # 上まつ毛
        ul = np.linspace(-0.112, UF, 64)
        band = ([q(u, _upper(u) - 0.001) for u in ul] + [q(u, _lash_top(u)) for u in ul[::-1]])
        c.poly(band, lash, grad=(warm, lash))
        c.stroke([q(u, _upper(u) + 0.016) for u in (-0.085, -0.02, 0.05, 0.11)],
                 [0.002, 0.018, 0.020, 0.002], lash)
        for u, du, dv in ((0.035, 0.030, 0.018), (0.072, 0.040, 0.017), (0.104, 0.046, 0.010)):
            v = float(_lash_top(u)) - 0.010
            c.stroke([q(u - 0.016, v - 0.004), q(u + du * 0.40, v + dv * 0.75),
                      q(u + du, v + dv + 0.006)], [0.014, 0.008, 0.0004], lash, n=24)
        for u in (-0.055, 0.015, 0.070):                       # まつ毛の毛束の切れ目
            v = float(_upper(u))
            c.stroke([q(u, v + 0.004), q(u + 0.012, v + 0.018)], [0.0028, 0.0006],
                     (146, 90, 100), 0.8, n=10)
        # 二重の線
        c.stroke([q(u, _lash_top(u) + d) for u, d in
                  ((-0.078, 0.020), (-0.03, 0.027), (0.03, 0.027), (0.085, 0.016))],
                 [0.0008, 0.0062, 0.0058, 0.001], (178, 104, 100), 0.95)
        # 眉
        brow = [(cx + side * u, 0.582 + v) for u, v in
                ((-0.082, -0.006), (-0.04, 0.008), (0.025, 0.015), (0.098, -0.004))]
        c.stroke(brow, [0.008, 0.013, 0.010, 0.0015], st.brow, 0.95)
        c.stroke(brow[:3], [0.004, 0.006, 0.002], tuple(int(v * 0.8) for v in st.brow), 0.5)
        # 頬
        if st.blush:
            bx, bz = side * (st.eye_dx + 0.028), st.eye_z - 0.168 * k
            c.soft(bx, bz, 0.090, 0.042, (255, 122, 130), 0.42 * st.blush)
            for j in (-1, 0, 1):
                x = bx + j * 0.026
                c.stroke([(x - 0.006, bz - 0.014), (x + 0.008, bz + 0.012)], [0.0032, 0.0032],
                         (236, 112, 120), 0.45 * st.blush, n=8)
    # 鼻
    c.stroke([(0.001, 0.276), (0.008, 0.266), (0.004, 0.258)], [0.001, 0.007, 0.001],
             (212, 134, 124))
    c.soft(0.0, 0.250, 0.024, 0.011, (240, 160, 146), 0.45)
    c.soft(-0.006, 0.280, 0.008, 0.012, (255, 248, 240), 0.8)
    # 唇 (閉じた口の線は格子の帯と同じ曲線上)
    xs = np.linspace(-MOUTH_W, MOUTH_W, 21)
    c.soft(0, MOUTH_Z - 0.014, 0.046, 0.022, st.lip, 0.55)
    c.soft(0, MOUTH_Z + 0.010, 0.036, 0.012, st.lip, 0.25)
    c.soft(-0.008, MOUTH_Z - 0.018, 0.015, 0.006, (255, 236, 232), 0.9)
    c.stroke([(x, _mouth_line(x)) for x in xs],
             list(np.interp(np.abs(xs) / MOUTH_W, [0, 0.55, 1], [0.0062, 0.0052, 0.0022])),
             (146, 58, 70), n=90)
    c.stroke([(-0.018, MOUTH_Z - 0.042), (0, MOUTH_Z - 0.045), (0.018, MOUTH_Z - 0.042)],
             [0.001, 0.0045, 0.001], (224, 150, 138), 0.7)
    return c.image(name)


def mouth_texture(name="HQMouthIn", size=512):
    """口の中。横 = 口の左右 (-1..1)、縦 = 下唇 (0) から上唇 (1)。"""
    s = (np.arange(size) + 0.5) / size
    X, V = np.meshgrid(s * 2 - 1, s)
    a = np.empty((size, size, 3), np.float32)
    a[:] = (138, 44, 62)

    def paint(cov, color):
        cov = np.clip(cov, 0, 1)[..., None]
        a[:] = a * (1 - cov) + np.array(color, np.float32) * cov

    paint((V - 0.45) * 2.0, (84, 22, 42))                                      # 奥
    paint((1 - np.hypot(X / 0.78, (V - 0.02) / 0.46)) * 30, (226, 100, 112))   # 舌
    paint((1 - np.hypot(X / 0.38, (V - 0.18) / 0.15)) * 2.0, (246, 140, 146))
    paint((V - 0.83 - 0.05 * X ** 2) * 80, (255, 250, 248))                    # 上の歯
    paint((np.abs(V - 0.5) - 0.465) * 60, (150, 58, 72))                       # 唇の縁
    paint((np.abs(X) - 0.93) * 20, (132, 46, 66))
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., :3] = a / 255
    img = bpy.data.images.new(name, size, size, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


# ---- 頭の形 -------------------------------------------------------------------
# (u, 半幅, 前の y, 後ろの y)。0.62 より上は楕円の丸い頭頂。
_SHAPE = [
    (0.000, 0.022, -0.318, -0.262), (0.030, 0.084, -0.345, -0.165), (0.070, 0.152, -0.352, -0.070),
    (0.130, 0.238, -0.358, 0.055), (0.200, 0.318, -0.366, 0.185), (0.270, 0.368, -0.369, 0.295),
    (0.350, 0.394, -0.364, 0.375), (0.450, 0.405, -0.370, 0.432), (0.530, 0.414, -0.385, 0.455),
    (0.620, 0.420, -0.392, 0.462),
]
_TOP0 = 0.62


def _spline(x, y):
    """自然 3 次スプラインを細かい表にする (角の無い輪郭にする)。"""
    x, y = np.array(x), np.array(y)
    n, h = len(x), np.diff(x)
    A = np.eye(n)
    r = np.zeros(n)
    for i in range(1, n - 1):
        A[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
    A[-1, -2] = -1                                  # 上端は傾きを保たず、曲率を揃える
    m = np.linalg.solve(A, r)
    xs = np.linspace(x[0], x[-1], 801)
    i = np.clip(np.searchsorted(x, xs) - 1, 0, n - 2)
    a, b = x[i + 1] - xs, xs - x[i]
    ys = ((m[i] * a ** 3 + m[i + 1] * b ** 3) / (6 * h[i])
          + (y[i] / h[i] - m[i] * h[i] / 6) * a + (y[i + 1] / h[i] - m[i + 1] * h[i] / 6) * b)
    return xs, ys


_TAB = [_spline([t[0] for t in _SHAPE], [t[i] for t in _SHAPE]) for i in (1, 2, 3)]


def _section(u):
    """高さ u の (半幅, 前の y, 後ろの y, 前側の断面の指数)。"""
    if u <= _TOP0:
        w, yf, yb = (float(np.interp(u, *t)) for t in _TAB)
    else:
        k = math.sqrt(max(1 - ((u - _TOP0) / (1 - _TOP0)) ** 2, 0.0))
        w0, f0, b0 = _SHAPE[-1][1:]
        yc = (f0 + b0) / 2
        w, yf, yb = w0 * k, yc - (yc - f0) * k, yc + (b0 - yc) * k
    n = float(np.interp(u, [0, 0.12, 0.3, 0.6, 1], [1.75, 1.95, 2.3, 2.2, 2.1]))
    return w, yf, yb, n


class HQHead(mb.Head):
    """高精細版の頭。obj にシェイプキー MORPHS を持つ。ears は耳のオブジェクト。"""
    NT = 168                                                  # 周方向の分割
    SEG = (24, 10, 16, 2, 3, 16, 6, 5, 6, 8, 28)                    # 高さ方向の帯ごとの分割

    def __init__(self, body, style=None, name="Head"):
        self.body = body
        self.style = st = style or FaceStyle()
        self.h = h = body.head_h
        self.z0 = body.chin_z
        self.center = Vector((0, 0.02 * h, self.z0 + 0.55 * h))
        col = tuple(body.skin_rgb)
        shadow = (int(col[0] * 0.97), int(col[1] * 0.84), int(col[2] * 0.85))
        self.mat = mb.toon(name + "HQFace", col, shadow,
                           image=face_texture(name + "HQTex", st, col), edge=-0.42, soft=0.06)
        self.mouth_mat = mb.toon(name + "HQMouth", (150, 50, 66), (150, 50, 66),
                                 image=mouth_texture(name + "HQMouthTex"), edge=-1.5)
        self._build(name)
        self.ears = [self._ear(s, name) for s in (-1, 1)]

    # ---- 曲面 ----
    def _raw(self, u, theta):
        """頭の表面の点 (mb.Head.surface もこれを使う)。"""
        u = min(max(float(u), 0.0), 1.0)
        w, yf, yb, n = _section(u)
        yc = yf + (yb - yf) * 0.56
        c, s = math.cos(theta), math.sin(theta)
        n = n if c > 0 else 2.05
        x = w * math.copysign(abs(s) ** (2 / n), s)
        y = yc - (yc - yf) * abs(c) ** (2 / n) if c > 0 else yc + (yb - yc) * abs(c) ** (2 / n)
        if c > 0:
            st = getattr(self, "style", None) or FaceStyle()

            def g(x0, u0, sx, su):
                return math.exp(-((x - x0) / sx) ** 2 - ((u - u0) / su) ** 2)

            nose = 0.030 if u > 0.268 else 0.016               # 下側を切り立てる
            y -= 0.026 * g(0, 0.268, 0.020, nose)              # 鼻先
            y -= 0.006 * g(0, 0.33, 0.022, 0.07)               # 鼻すじ
            y -= 0.005 * g(0, MOUTH_Z, 0.055, 0.030)           # 口元
            for side in (-1, 1):                               # 目のくぼみ
                y += 0.020 * g(side * st.eye_dx, st.eye_z + 0.015, 0.105, 0.105) * c
        return Vector((x * self.h, y * self.h, self.z0 + u * self.h))

    def _theta_at(self, x, u, default):
        w, _, _, n = _section(u)
        if w < 1e-4 or abs(default) >= math.pi / 2:
            return default
        return math.copysign(math.asin(min(abs(x) / w, 1.0) ** (n / 2)), x)

    def _x_at(self, theta, u):
        w, _, _, n = _section(u)
        s = math.sin(theta)
        return w * math.copysign(abs(s) ** (2 / (n if math.cos(theta) > 0 else 2.05)), s)

    # ---- 格子 ----
    def _breaks(self, theta, morph=None):
        """その列の帯の境目の u。
        [あご, 下唇, 上唇, 伸び代, 下まつ毛の下, 目の下, 目の上, まつ毛の上, 二重の上,
        眉の下, 0.68, 頭頂]。表情で目を閉じるときは、伸び代 (無地の細い帯) が伸びる。"""
        st, k = self.style, self.style.eye_scale
        front = math.cos(theta) > 0.05

        def at(f, z):                                  # x は高さで変わるので収束させる
            v = z
            for _ in range(4):
                v = f(self._x_at(theta, v))
            return v, self._x_at(theta, v)

        def lift(u):
            return -st.tareme * max(u, 0) / 0.11

        def eye_value(fn, default, off=0.0):
            def f(x):
                u = (abs(x) - st.eye_dx) / k
                uc = min(max(u, -0.112), UF)
                v = st.eye_z + (float(fn(uc)) + lift(uc)) * k + off
                t = _smooth(abs(u - uc) * k / 0.09) if front else 1.0
                return v + (default - v) * t
            return at(f, default)

        def mouth_value(off, default):
            def f(x):
                t = _smooth((abs(x) - MOUTH_W) / 0.09) if front else 1.0
                v = _mouth_line(x) + off
                return v + (default - v) * t
            return at(f, default)

        mlow, _ = mouth_value(-0.0004, 0.150)
        mup, xm = mouth_value(0.0, 0.195)
        el, xe = eye_value(_lower, 0.335, -0.0006)
        ll, _ = eye_value(_upper, 0.432)
        lt, _ = eye_value(_lash_top, 0.480, 0.006)
        lb = el - LOW_LASH * k
        under = lb - 0.004
        cr, _ = eye_value(_lash_top, 0.515, 0.006 + CREASE)

        if morph in ("まばたき", "笑い") and front:
            u = (abs(xe) - st.eye_dx) / k
            s = min(max((u - (U0 + U1) / 2) / ((U1 - U0) / 2), -1.25), 1.35)
            w = 1.0 - _smooth(max(-0.112 - u, u - UF) * k / 0.05)
            if morph == "まばたき":                      # 下に沿う U 字
                line = -0.058 + 0.040 * s * s
            else:                                        # 上に反る笑い目
                line = -0.012 - 0.042 * s * s
            line = st.eye_z + (line + lift(min(max(u, -0.112), UF))) * k
            low = line - 0.0006                         # 目と下まつ毛は幅ゼロに畳む
            top = line + (lt - ll) * 0.72               # まつ毛は少し細く
            target = (low - 0.0003, low, line, top, top + (cr - lt))
            lb, el, ll, lt, cr = (a + (b - a) * w
                                  for a, b in zip((lb, el, ll, lt, cr), target))
            under = min(under, lb - 0.004)

        if morph in MOUTH and front:
            up, down, width, power = MOUTH[morph]
            t = min(abs(xm) / (MOUTH_W * 1.02), 1.0)
            p = (1 - t * t) ** power
            mlow -= down * p
            mup += up * p

        br = max(BROW_Z, cr + 0.006)
        return [0.0, mlow, mup, under, lb, el, ll, lt, cr, br, 0.68, 0.9995]

    def _column(self, theta, morph=None):
        b = self._breaks(theta, morph)
        width = MOUTH[morph][2] if morph in MOUTH else 1.0
        us = []
        for i, n in enumerate(self.SEG):
            if i == len(self.SEG) - 1:                  # 頭頂は角度で等分
                p0 = math.asin((b[i] - _TOP0) / (1 - _TOP0))
                p1 = math.asin((b[i + 1] - _TOP0) / (1 - _TOP0))
                us += [_TOP0 + (1 - _TOP0) * math.sin(p0 + (p1 - p0) * j / n) for j in range(n)]
            else:
                us += [b[i] + (b[i + 1] - b[i]) * j / n for j in range(n)]
        us.append(b[-1])
        out = []
        for u in us:
            th = theta
            if width != 1.0 and math.cos(theta) > 0.05:       # 口の横幅
                x = self._x_at(theta, u)
                fx = 1.0 - _smooth((abs(x) - MOUTH_W) / (MOUTH_W * 1.8))
                fz = math.exp(-((u - MOUTH_Z) / 0.065) ** 4)
                th = self._theta_at(x * (1 + (width - 1) * fx * fz), u, theta)
            out.append(self._raw(u, th))
        return out

    def _thetas(self):
        s = np.linspace(-1, 1, self.NT, endpoint=False)
        return [math.pi * (0.55 * v + 0.45 * v ** 3) for v in s]

    def _points(self, morph=None):
        cols = [self._column(t, morph) for t in self._thetas()]
        nu = len(cols[0])
        verts = [cols[k][i] for i in range(nu) for k in range(self.NT)]
        for i in (0, nu - 1):                               # 底と頭頂の中心
            verts.append(sum((c[i] for c in cols), Vector()) / self.NT)
        if morph is None:
            verts[-1].z = self.z0 + self.h
        return verts, nu

    def _build(self, name):
        verts, nu = self._points()
        nt, h = self.NT, self.h
        thetas = self._thetas()
        xm = [self._x_at(t, MOUTH_Z) / MOUTH_W if math.cos(t) > 0 else 9 for t in thetas]
        faces, inside = [], []
        m0, m1 = self.SEG[0], self.SEG[0] + self.SEG[1]
        for i in range(nu - 1):
            for k in range(nt):
                k1 = (k + 1) % nt
                faces.append((i * nt + k, i * nt + k1, (i + 1) * nt + k1, (i + 1) * nt + k))
                inside.append(m0 <= i < m1 and abs(xm[k]) <= 1.02 and abs(xm[k1]) <= 1.02)
        for k in range(nt):
            k1 = (k + 1) % nt
            faces.append((k1, k, len(verts) - 2))
            faces.append(((nu - 1) * nt + k, (nu - 1) * nt + k1, len(verts) - 1))
            inside += [False, False]
        ob = mb.new_object(name, verts, faces, self.mat, recalc=False)
        me = ob.data
        me.materials.append(self.mouth_mat)
        uv = me.uv_layers.new(name="UVMap")
        for poly, mouth in zip(me.polygons, inside):
            poly.material_index = 1 if mouth else 0
            front = sum(me.vertices[v].co.y for v in poly.vertices) / len(poly.vertices) \
                < self.center.y + 0.02 * h
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                v = me.vertices[vi].co
                if mouth:
                    row, col = divmod(vi, nt)
                    uv.data[li].uv = (xm[col] * 0.5 + 0.5, (row - m0) / (m1 - m0))
                elif front:
                    uv.data[li].uv = (v.x / (CANVAS * h) + 0.5, (v.z - self.z0) / (CANVAS * h))
                else:
                    uv.data[li].uv = (0.003, 0.003)
        ob["line"] = 0.0010 * self.body.hk
        self.obj = ob
        ob.shape_key_add(name="Basis", from_mix=False)
        for morph in MORPHS:
            key = ob.shape_key_add(name=morph, from_mix=False)
            pts, _ = self._points(morph)
            key.data.foreach_set("co", np.array([tuple(p) for p in pts], np.float32).ravel())
            key.value = 0.0

    # ---- 耳 ----
    def _ear(self, side, name):
        """縁が厚く中がくぼんだ耳。"""
        h = self.h
        # 輪郭 (y 後ろ向き, z 上向き) と、外へ張り出す量
        outline = mb.catmull([Vector((y, z, 0)) for y, z in (
            (-0.040, 0.050), (-0.022, 0.100), (0.028, 0.112), (0.062, 0.078), (0.052, 0.020),
            (0.022, -0.045), (-0.010, -0.072), (-0.032, -0.045), (-0.030, 0.000), (-0.040, 0.050))],
            49)[:-1]
        base = self.surface(0.37, side * math.radians(96), -0.003)
        rings = []
        # (縮み, 張り出し): 付け根 → 縁 → くぼみ
        for sc, out in ((0.82, -0.020), (1.00, 0.052), (0.96, 0.082), (0.80, 0.078),
                        (0.60, 0.040), (0.30, 0.034)):
            ring = []
            for p in outline:
                y, z = p.x * sc, p.y * sc + (1 - sc) * 0.012
                flare = 0.35 + 0.65 * min(max((y + 0.04) / 0.09, 0), 1)   # 後ろほど開く
                ring.append(base + Vector((side * out * flare, y, z)) * h)
            rings.append(ring)
        ob = mb.loft(name + "Ear", rings, self.body.skin)
        col = self.body.skin_rgb
        inner = mb.toon(name + "EarIn", (int(col[0] * 0.98), int(col[1] * 0.88), int(col[2] * 0.88)))
        ob.data.materials.append(inner)
        n = len(outline)
        for i, poly in enumerate(ob.data.polygons):
            if 3 * n <= i < 5 * n or (len(poly.vertices) > 4 and i == len(ob.data.polygons) - 1):
                poly.material_index = 1
        ob["line"] = 0.0008 * self.body.hk
        return ob

    # ---- 表情 ----
    def set_expression(self, name, value=1.0):
        self.obj.data.shape_keys.key_blocks[name].value = value
        self.obj.data.update()

    def reset_expression(self):
        for n in MORPHS:
            self.set_expression(n, 0.0)


def export_glb(path, objects=None):
    """シェイプキーを残して GLB に書き出す (mb.export_glb はキーが落ちる)。"""
    real = bpy.ops.export_scene.gltf

    class _Ops:
        def __getattr__(self, n):
            return getattr(bpy.ops, n)

    class _Scene:
        def gltf(self, **kw):
            kw["export_apply"] = False          # 輪郭線は非表示、他のモディファイアは無い
            return real(**kw)

    class _Bpy:
        def __getattr__(self, n):
            if n == "ops":
                o = _Ops()
                o.export_scene = _Scene()
                return o
            return getattr(bpy, n)

    old, mb.bpy = mb.bpy, _Bpy()
    try:
        mb.export_glb(path, objects)
    finally:
        mb.bpy = old


# ---- 確認画像 -----------------------------------------------------------------
def demo(out):
    mb.reset(samples=12, threads=1)
    body = mb.Body()
    head = HQHead(body)
    mb.outline_all()
    t = head.center - Vector((0, 0, 0.07 * head.h))
    f = head.h * 1.22

    def shot(n, view="front", frame=f, target=t, size=(800, 800)):
        mb.shoot(os.path.join(out, n + ".png"), view, size, target=target, frame=frame,
                 bg=(236, 236, 244))

    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for n, v in (("front", "front"), ("angle", 35), ("side", 90)):
        if not only or n in only:
            shot(n, v)
    if not only or "eye" in only:
        shot("eye", frame=head.h * 0.45,
             target=Vector((head.style.eye_dx * head.h, 0, head.z0 + 0.41 * head.h)))
    for i, m in enumerate(MORPHS):
        if not only or "morph" in only:
            head.set_expression(m)
            shot("morph%d" % i, size=(500, 500))
            if m in ("まばたき", "あ"):
                shot("morph%d_angle" % i, 35, size=(500, 500))
            head.reset_expression()
    if not only or "glb" in only:
        export_glb(os.path.join(out, "hq_head.glb"))
        print("shape keys:", [k.name for k in head.obj.data.shape_keys.key_blocks])


if __name__ == "__main__":
    demo(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "hq", "face"))
