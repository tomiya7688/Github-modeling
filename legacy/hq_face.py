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
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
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
MOUTH = {"あ": (0.006, 0.046, 0.90, 0.6), "い": (0.007, 0.020, 1.30, 0.45),
         "う": (0.010, 0.020, 0.55, 0.5), "え": (0.008, 0.040, 1.20, 0.5),
         "お": (0.014, 0.050, 0.68, 0.5)}
MOUTH_Z, MOUTH_W = 0.152, 0.040
BROW_Z = 0.548           # これより上は表情で動かさない
LOW_LASH = 0.038         # 下まつ毛の帯の幅
CREASE = 0.032           # 二重の線の帯の幅
CANVAS = 0.9             # テクスチャ 1 辺が表す長さ (mb._Canvas と同じ)


# {
#   "責務": { "FaceStyle": "顔の色と目の配置の設定" },
#   "フィールド": {"iris": "瞳の色", "iris_top": "瞳の上側の色", "brow": "眉の色", "lash": "まつ毛の色", "lip": "唇の色", "eye_scale": "目の大きさ", "eye_dx": "目の左右位置", "eye_z": "目の高さ", "tareme": "たれ目の度合い", "blush": "頬の赤みの濃さ", "size": "テクスチャの大きさ"},
#   "処理": ["顔の描画と形の計算で参照する"]
# }
@dataclass
class FaceStyle:
    """顔の色と目の配置。色は 0-255。eye_scale は目の大きさ、tareme は + でたれ目。"""
    iris: tuple = (55, 160, 225)
    iris_top: tuple = None
    brow: tuple = (140, 100, 100)
    lash: tuple = (66, 38, 52)
    lip: tuple = (232, 120, 128)
    eye_scale: float = 1.15
    eye_dx: float = 0.190
    eye_z: float = 0.368
    tareme: float = 0.002
    blush: float = 0.45
    size: int = 2048


# ---- 目の形 (目の中心からの位置。u: + が目尻側) --------------------------------
# {
#   "責務": { "_dense": "目の輪郭の点列を細かい表にする" },
#   "処理": ["曲線で補間する", "u が単調になるようにする"],
#   "引数": {"pts": "制御点 (u, v)"},
#   "戻り値": {"table": "u と v の配列"}
# }
def _dense(pts):
    p = mb.catmull([Vector((x, y, 0)) for x, y in pts], 200)
    u = np.array([v.x for v in p])
    return np.maximum.accumulate(u), np.array([v.y for v in p])


_UPPER = _dense([(-0.100, 0.000), (-0.074, 0.034), (-0.018, 0.050), (0.052, 0.052),
                 (0.108, 0.040)])
_LOWER = _dense([(-0.100, 0.000), (-0.080, -0.030), (-0.036, -0.052), (0.032, -0.056),
                 (0.084, -0.034), (0.108, 0.040)])
_FLICK = ([0.108, 0.152], [0.040, 0.030])                    # 目尻のはね (下の縁)
_THICK = ([-0.112, -0.100, -0.070, 0.0, 0.065, 0.108, 0.152],
          [0.001, 0.007, 0.016, 0.022, 0.028, 0.024, 0.0004])  # 上まつ毛の太さ
U0, U1, UF = -0.100, 0.108, 0.152


# {
#   "責務": { "_upper": "目の上の輪郭の高さを返す" },
#   "処理": ["目尻より外ははねの下の縁を使う"],
#   "引数": {"u": "目の中心からの横位置"},
#   "戻り値": {"v": "高さ"}
# }
def _upper(u):
    """上まつ毛の下の縁 (= 目の上の輪郭。目尻より外は、はねの下の縁)。"""
    return np.where(u > U1, np.interp(u, *_FLICK), np.interp(u, *_UPPER))


# {
#   "責務": { "_lower": "目の下の輪郭の高さを返す" },
#   "処理": ["目の範囲外は上の輪郭と同じにする"],
#   "引数": {"u": "横位置"},
#   "戻り値": {"v": "高さ"}
# }
def _lower(u):
    return np.where((u > U1) | (u < U0), _upper(u), np.interp(u, *_LOWER))


# {
#   "責務": { "_lash_top": "上まつ毛の上の縁の高さを返す" },
#   "処理": ["上の輪郭に太さを足す"],
#   "引数": {"u": "横位置"},
#   "戻り値": {"v": "高さ"}
# }
def _lash_top(u):
    return _upper(u) + np.interp(u, *_THICK)


# {
#   "責務": { "_smooth": "0..1 を滑らかな曲線にする" },
#   "処理": ["範囲に収めて 3 次で補間する"],
#   "引数": {"t": "値"},
#   "戻り値": {"s": "滑らかにした値"}
# }
def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# {
#   "責務": { "_mouth_line": "閉じた口の線の高さを返す" },
#   "処理": ["端ほど上げる"],
#   "引数": {"x": "横位置"},
#   "戻り値": {"z": "高さ"}
# }
def _mouth_line(x):
    return MOUTH_Z + 0.020 * min(abs(x) / MOUTH_W, 1.0) ** 2


# ---- テクスチャ ---------------------------------------------------------------
# {
#   "責務": { "_paint_iris": "瞳を1つ描く" },
#   "処理": ["描く範囲を作る", "地の色を塗る", "筋と照り返しを描く", "瞳孔と影を描く", "ハイライトを打つ"],
#   "引数": {"c": "画像", "cx": "瞳の中心x", "cz": "瞳の中心z", "k": "目の大きさ", "side": "左右", "eye": "目の輪郭", "st": "顔の設定"},
#   "戻り値": []
# }
def _paint_iris(c, cx, cz, k, side, eye, st):
    area = _IrisArea(c, cx, cz, k, eye)
    top = np.array(st.iris_top or [v * f for v, f in zip(st.iris, (0.28, 0.24, 0.52))], float)
    base = np.array(st.iris, float)
    light = base * 0.35 + np.array((190, 255, 250)) * 0.65
    dark = top * 0.35
    _iris_base(area, base, top, dark)
    _iris_fibers(area, light, dark)
    _iris_glow(area, light)
    _iris_pupil(area, top, dark)
    _iris_highlights(area, base)


# {
#   "責務": { "_IrisArea": "瞳を描く範囲と座標を持つ" },
#   "フィールド": {"c": "画像", "sl": "描く範囲", "clip": "目の内側の被覆率", "dx": "半径で割った横位置", "dz": "半径で割った縦位置", "r": "中心からの距離", "a": "角度", "aa": "縁をなめらかにする係数"},
#   "処理": ["座標を用意する", "縁や層を描く"]
# }
class _IrisArea:
    # {
    #   "責務": { "__init__": "瞳の周りの座標を用意する" },
    #   "処理": ["半径を決める", "範囲と目の切り抜きを作る", "極座標にする"],
    #   "引数": {"c": "画像", "cx": "中心x", "cz": "中心z", "k": "目の大きさ", "eye": "目の輪郭"},
    #   "戻り値": []
    # }
    def __init__(self, c, cx, cz, k, eye):
        rx, rz = 0.070 * k, 0.086 * k
        self.c = c
        self.sl, X, Z = c._box(cx - rx * 1.2, cz - rz * 1.2, cx + rx * 1.2, cz + rz * 1.2)
        self.clip = mb._inside(X, Z, np.array(eye))
        self.dx, self.dz = (X - cx) / rx, (Z - cz) / rz
        self.r, self.a = np.hypot(self.dx, self.dz), np.arctan2(self.dz, self.dx)
        self.aa = c.s * min(rx, rz)

    # {
    #   "責務": { "edge": "指定半径の円の被覆率を返す" },
    #   "処理": ["縁を1画素ぶんぼかす"],
    #   "引数": {"r0": "半径の割合"},
    #   "戻り値": {"cov": "被覆率"}
    # }
    def edge(self, r0):
        return np.clip((r0 - self.r) * self.aa + 0.5, 0, 1)

    # {
    #   "責務": { "layer": "色の層を目の内側だけに重ねる" },
    #   "処理": ["切り抜きを掛けて合成する"],
    #   "引数": {"cov": "被覆率", "color": "色"},
    #   "戻り値": []
    # }
    def layer(self, cov, color):
        self.c.blend(self.sl, cov * self.clip, color)

    # {
    #   "責務": { "spot": "傾いた楕円の光の点を打つ" },
    #   "処理": ["回転した楕円の距離を求めて塗る"],
    #   "引数": {"ox": "中心x", "oz": "中心z", "sx": "横半径", "sz": "縦半径", "color": "色", "alpha": "濃さ", "rot": "傾き"},
    #   "戻り値": []
    # }
    def spot(self, ox, oz, sx, sz, color, alpha=1.0, rot=0.0):
        co, si = math.cos(rot), math.sin(rot)
        px, pz = self.dx - ox, self.dz - oz
        d = np.hypot((px * co + pz * si) / sx, (-px * si + pz * co) / sz)
        self.layer(np.clip((1 - d) * self.aa * min(sx, sz) + 0.5, 0, 1) * alpha, color)


# {
#   "責務": { "_step": "2つの値の間を滑らかに 0 から 1 へ変える" },
#   "処理": ["正規化して 3 次で補間する"],
#   "引数": {"a0": "開始", "a1": "終了", "v": "値"},
#   "戻り値": {"s": "0..1 の値"}
# }
def _step(a0, a1, v):
    t = np.clip((v - a0) / (a1 - a0), 0, 1)
    return t * t * (3 - 2 * t)


# {
#   "責務": { "_iris_base": "瞳の外周の輪と地の色を塗る" },
#   "処理": ["暗い輪を塗る", "上下の階調を重ねる"],
#   "引数": {"area": "瞳の範囲", "base": "基本色", "top": "上側の色", "dark": "暗い色"},
#   "戻り値": []
# }
def _iris_base(area, base, top, dark):
    area.layer(area.edge(1.07), dark)
    t = _step(-0.55, 0.75, area.dz)[..., None]
    area.layer(area.edge(0.93), base * (1 - t) + top * t)


# {
#   "責務": { "_iris_fibers": "瞳の放射状の筋を描く" },
#   "処理": ["固定の乱数で筋を作る", "明るい筋と暗い筋を重ねる"],
#   "引数": {"area": "瞳の範囲", "light": "明るい色", "dark": "暗い色"},
#   "戻り値": []
# }
def _iris_fibers(area, light, dark):
    rng = np.random.default_rng(7)                            # 左右同じ模様にする
    a, r = area.a, area.r
    fib = sum(np.sin(a * f + p + 1.5 * np.sin(a * 3)) / 3
              for f, p in zip((23, 37, 61), rng.uniform(0, mb.TAU, 3)))
    ring = _step(0.36, 0.52, r) * _step(0.92, 0.66, r)
    low = _step(0.35, -0.6, area.dz)
    area.layer(np.clip(fib, 0, 1) * ring * (0.06 + 0.22 * low), light)
    area.layer(np.clip(-fib, 0, 1) * ring * 0.15, dark)


# {
#   "責務": { "_iris_glow": "瞳の下側の照り返しを描く" },
#   "処理": ["下の光を重ねる", "三日月の反射を重ねる"],
#   "引数": {"area": "瞳の範囲", "light": "明るい色"},
#   "戻り値": []
# }
def _iris_glow(area, light):
    dx, dz = area.dx, area.dz
    glow = np.exp(-((dx / 0.72) ** 2 + ((dz + 0.62) / 0.30) ** 2))
    area.layer(glow * area.edge(0.90) * 0.95, light)
    crescent = area.edge(0.80) * (1 - np.clip((0.72 - np.hypot(dx, dz - 0.20)) * area.aa / 3 + 0.5, 0, 1))
    area.layer(crescent * _step(0.0, -0.45, dz) * 0.75, light * 0.5 + 127)


# {
#   "責務": { "_iris_pupil": "瞳孔とまつ毛の影を描く" },
#   "処理": ["瞳孔の周りを暗くする", "瞳孔を塗る", "上側に影を落とす"],
#   "引数": {"area": "瞳の範囲", "top": "上側の色", "dark": "暗い色"},
#   "戻り値": []
# }
def _iris_pupil(area, top, dark):
    rp = np.hypot(area.dx / 0.40, (area.dz - 0.05) / 0.45)
    area.layer(_step(1.55, 1.0, rp) * 0.45, dark)
    area.layer(np.clip((1 - rp) * area.aa * 0.3 + 0.5, 0, 1), top * 0.16)   # 瞳孔
    area.layer(_step(0.10, 0.95, area.dz) * area.edge(1.07) * 0.88, (26, 16, 46))


# {
#   "責務": { "_iris_highlights": "瞳のハイライトを打つ" },
#   "処理": ["淡い映り込みと主ハイライトと小さい点を打つ"],
#   "引数": {"area": "瞳の範囲", "base": "基本色"},
#   "戻り値": []
# }
def _iris_highlights(area, base):
    area.spot(0.30, 0.55, 0.42, 0.14, base * 0.5 + 100, 0.45, -0.45)    # 上の淡い映り込み
    area.spot(-0.36, 0.16, 0.24, 0.20, (255, 255, 255), 1.0, 0.6)       # 主ハイライト
    area.spot(0.40, -0.36, 0.11, 0.09, (255, 255, 255), 0.8)
    
    


# {
#   "責務": { "face_texture": "顔の画像を描く" },
#   "処理": ["影を描く", "左右の目と眉と頬を描く", "鼻と唇を描く"],
#   "引数": {"name": "画像名", "st": "顔の設定", "skin": "肌色"},
#   "戻り値": {"image": "Blender の画像"}
# }
def face_texture(name, st, skin):
    """顔の肌・目・眉・鼻・唇を描いた画像を返す。"""
    c = mb._Canvas(st.size, skin)
    warm = tuple(int(v * 0.55 + w * 0.45) for v, w in zip(st.lash, (190, 96, 90)))
    _paint_shading(c)
    for side in (-1, 1):
        _paint_eye(c, side, st, warm)
        _paint_brow(c, side, st)
        _paint_cheek(c, side, st)
    _paint_nose(c)
    _paint_lips(c)
    return c.image(name)


# {
#   "責務": { "_paint_shading": "生え際と輪郭側の影を描く" },
#   "処理": ["前髪の下の影を塗る", "左右の輪郭の影を塗る"],
#   "引数": {"c": "画像"},
#   "戻り値": []
# }
def _paint_shading(c):
    c.soft(0.0, 0.70, 0.50, 0.20, (236, 150, 150), 0.55)     # 生え際・前髪の影
    for side in (-1, 1):
        c.soft(side * 0.40, 0.27, 0.11, 0.20, (240, 156, 146), 0.35)


# {
#   "責務": { "_paint_eye": "片目を描く" },
#   "処理": ["座標変換を作る", "白目と瞳を描く", "下まぶたを描く", "上まつ毛と二重を描く"],
#   "引数": {"c": "画像", "side": "左右", "st": "顔の設定", "warm": "下の輪郭の色"},
#   "戻り値": []
# }
def _paint_eye(c, side, st, warm):
    cx, cz, k = side * st.eye_dx, st.eye_z, st.eye_scale

    # {
    #   "責務": { "q": "目の中の位置を画像の位置へ直す" },
    #   "処理": ["左右反転とたれ目の補正を掛ける"],
    #   "引数": {"u": "目の横位置", "v": "目の縦位置"},
    #   "戻り値": {"point": "画像上の点"}
    # }
    def q(u, v):
        lift = -st.tareme * max(float(u), 0) / 0.11
        return (cx + side * float(u) * k, cz + (float(v) + lift) * k)

    eye = _paint_eye_white(c, q, k)
    _paint_iris(c, *q(-0.003, -0.002), k, side, eye, st)
    _paint_lower_lid(c, q, st.lash, warm)
    _paint_upper_lash(c, q, st.lash, warm)
    _paint_lash_strands(c, q)
    _paint_eye_crease(c, q)


# {
#   "責務": { "_paint_eye_white": "目元の赤みと白目を描く" },
#   "処理": ["輪郭を作る", "赤みを塗る", "白目と上の影を塗る"],
#   "引数": {"c": "画像", "q": "座標変換", "k": "目の大きさ"},
#   "戻り値": {"eye": "目の輪郭の点"}
# }
def _paint_eye_white(c, q, k):
    us = np.linspace(U0, U1, 48)
    eye = [q(u, _upper(u)) for u in us] + [q(u, _lower(u)) for u in us[::-1][1:-1]]
    c.soft(*q(0.01, 0.135), 0.135 * k, 0.055 * k, (255, 158, 140), 0.30)    # 目元の赤み
    c.poly(eye, (255, 253, 252))
    c.soft(*q(0.0, 0.105), 0.17 * k, 0.085 * k, (160, 150, 196), 0.95, clip=eye)
    return eye


# {
#   "責務": { "_paint_lower_lid": "下の輪郭と下まつ毛を描く" },
#   "処理": ["目頭側と目尻側の線を引く", "目尻の下まつ毛を足す"],
#   "引数": {"c": "画像", "q": "座標変換", "lash": "まつ毛の色", "warm": "輪郭の色"},
#   "戻り値": []
# }
def _paint_lower_lid(c, q, lash, warm):
    c.stroke([q(u, _lower(u)) for u in (-0.066, -0.035, 0.0)], [0.001, 0.0035, 0.001], warm, 0.6)
    c.stroke([q(u, _lower(u)) for u in (0.015, 0.055, 0.084, 0.098)],
             [0.001, 0.006, 0.008, 0.002], warm)
    for u, l in ((0.082, 0.012),):
        v = float(_lower(u))
        c.stroke([q(u - 0.004, v), q(u + 0.006, v - l)], [0.0055, 0.0006], lash, 0.9, n=10)


# {
#   "責務": { "_paint_upper_lash": "上まつ毛を描く" },
#   "処理": ["帯を塗る", "中央の厚みを足す", "目尻のはねを描く"],
#   "引数": {"c": "画像", "q": "座標変換", "lash": "まつ毛の色", "warm": "下側の色"},
#   "戻り値": []
# }
def _paint_upper_lash(c, q, lash, warm):
    ul = np.linspace(-0.112, UF, 64)
    band = ([q(u, _upper(u) - 0.001) for u in ul] + [q(u, _lash_top(u)) for u in ul[::-1]])
    c.poly(band, lash, grad=(warm, lash))
    c.stroke([q(u, _upper(u) + 0.016) for u in (-0.085, -0.02, 0.05, 0.11)],
             [0.001, 0.008, 0.010, 0.001], lash)
    for u, du, dv in ((0.104, 0.030, 0.006),):
        v = float(_lash_top(u)) - 0.010
        c.stroke([q(u - 0.016, v - 0.004), q(u + du * 0.40, v + dv * 0.75),
                  q(u + du, v + dv + 0.006)], [0.014, 0.008, 0.0004], lash, n=24)


# {
#   "責務": { "_paint_lash_strands": "まつ毛の毛束の切れ目を描く" },
#   "処理": ["3か所に短い線を引く"],
#   "引数": {"c": "画像", "q": "座標変換"},
#   "戻り値": []
# }
def _paint_lash_strands(c, q):
    for u in (-0.055, 0.015, 0.070):
        v = float(_upper(u))
        c.stroke([q(u, v + 0.004), q(u + 0.012, v + 0.018)], [0.0028, 0.0006],
                 (146, 90, 100), 0.8, n=10)


# {
#   "責務": { "_paint_eye_crease": "二重の線を描く" },
#   "処理": ["まつ毛の上に細い線を引く"],
#   "引数": {"c": "画像", "q": "座標変換"},
#   "戻り値": []
# }
def _paint_eye_crease(c, q):
    c.stroke([q(u, _lash_top(u) + d) for u, d in
              ((-0.078, 0.020), (-0.03, 0.027), (0.03, 0.027), (0.085, 0.016))],
             [0.0006, 0.0036, 0.0034, 0.0006], (196, 128, 122), 0.7)


# {
#   "責務": { "_paint_brow": "片方の眉を描く" },
#   "処理": ["本体の線を引く", "根元の濃い線を重ねる"],
#   "引数": {"c": "画像", "side": "左右", "st": "顔の設定"},
#   "戻り値": []
# }
def _paint_brow(c, side, st):
    cx = side * st.eye_dx
    brow = [(cx + side * u, 0.582 + v) for u, v in
            ((-0.082, -0.006), (-0.04, 0.008), (0.025, 0.015), (0.098, -0.004))]
    c.stroke(brow, [0.009, 0.016, 0.012, 0.0015], st.brow, 0.95)
    c.stroke(brow[:3], [0.004, 0.006, 0.002], tuple(int(v * 0.8) for v in st.brow), 0.5)


# {
#   "責務": { "_paint_cheek": "片方の頬の赤みを描く" },
#   "処理": ["赤みが有効なら目の下に塗る"],
#   "引数": {"c": "画像", "side": "左右", "st": "顔の設定"},
#   "戻り値": []
# }
def _paint_cheek(c, side, st):
    if st.blush:
        bx, bz = side * (st.eye_dx + 0.028), st.eye_z - 0.168 * st.eye_scale
        c.soft(bx, bz, 0.090, 0.042, (255, 122, 130), 0.42 * st.blush)


# {
#   "責務": { "_paint_nose": "鼻を描く" },
#   "処理": ["淡い影と小さな点を描く"],
#   "引数": {"c": "画像"},
#   "戻り値": []
# }
def _paint_nose(c):
    c.soft(0.008, 0.240, 0.009, 0.014, (232, 150, 138), 0.4)
    c.stroke([(0.001, 0.232), (0.006, 0.225)], [0.002, 0.005], (214, 138, 126), 0.8)


# {
#   "責務": { "_paint_lips": "唇の線を描く" },
#   "処理": ["格子の帯と同じ曲線に線を引く"],
#   "引数": {"c": "画像"},
#   "戻り値": []
# }
def _paint_lips(c):
    xs = np.linspace(-MOUTH_W, MOUTH_W, 21)
    c.stroke([(x, _mouth_line(x)) for x in xs],
             list(np.interp(np.abs(xs) / MOUTH_W, [0, 0.55, 1], [0.0044, 0.0038, 0.0012])),
             (178, 92, 98), n=90)


# {
#   "責務": { "mouth_texture": "口の中の画像を作る" },
#   "処理": ["奥の色で塗る", "舌と歯と唇の縁を描く", "画像にする"],
#   "引数": {"name": "画像名", "size": "大きさ"},
#   "戻り値": {"img": "Blender の画像"}
# }
def mouth_texture(name="HQMouthIn", size=512):
    """口の中。横 = 口の左右 (-1..1)、縦 = 下唇 (0) から上唇 (1)。"""
    s = (np.arange(size) + 0.5) / size
    X, V = np.meshgrid(s * 2 - 1, s)
    a = np.empty((size, size, 3), np.float32)
    a[:] = (138, 44, 62)
    _blend(a, (V - 0.45) * 2.0, (84, 22, 42))                # 奥
    _paint_tongue(a, X, V)
    _paint_teeth(a, X, V)
    _paint_mouth_edge(a, X, V)
    return _pack_image(name, a, size)


# {
#   "責務": { "_blend": "被覆率に応じて色を重ねる" },
#   "処理": ["0..1 に丸めて合成する"],
#   "引数": {"a": "画像の配列", "cov": "被覆率", "color": "色"},
#   "戻り値": []
# }
def _blend(a, cov, color):
    cov = np.clip(cov, 0, 1)[..., None]
    a[:] = a * (1 - cov) + np.array(color, np.float32) * cov


# {
#   "責務": { "_paint_tongue": "舌を描く" },
#   "処理": ["舌の形と照りを塗る"],
#   "引数": {"a": "画像の配列", "X": "横座標", "V": "縦座標"},
#   "戻り値": []
# }
def _paint_tongue(a, X, V):
    _blend(a, (1 - np.hypot(X / 0.78, (V - 0.02) / 0.46)) * 30, (226, 100, 112))
    _blend(a, (1 - np.hypot(X / 0.38, (V - 0.18) / 0.15)) * 2.0, (246, 140, 146))


# {
#   "責務": { "_paint_teeth": "上の歯を描く" },
#   "処理": ["上側を白く塗る"],
#   "引数": {"a": "画像の配列", "X": "横座標", "V": "縦座標"},
#   "戻り値": []
# }
def _paint_teeth(a, X, V):
    _blend(a, (V - 0.83 - 0.05 * X ** 2) * 80, (255, 250, 248))


# {
#   "責務": { "_paint_mouth_edge": "口の中の縁を描く" },
#   "処理": ["上下と左右の端を唇の色にする"],
#   "引数": {"a": "画像の配列", "X": "横座標", "V": "縦座標"},
#   "戻り値": []
# }
def _paint_mouth_edge(a, X, V):
    _blend(a, (np.abs(V - 0.5) - 0.465) * 60, (150, 58, 72))
    _blend(a, (np.abs(X) - 0.93) * 20, (132, 46, 66))


# {
#   "責務": { "_pack_image": "色の配列を画像にする" },
#   "処理": ["不透明の RGBA にして詰める"],
#   "引数": {"name": "画像名", "a": "色の配列", "size": "大きさ"},
#   "戻り値": {"img": "Blender の画像"}
# }
def _pack_image(name, a, size):
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., :3] = a / 255
    img = bpy.data.images.new(name, size, size, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


# ---- 頭の形 -------------------------------------------------------------------
# (u, 半幅, 前の y, 後ろの y)。0.62 より上は楕円の丸い頭頂。
_SHAPE = [
    (0.000, 0.022, -0.326, -0.220), (0.012, 0.064, -0.338, -0.160), (0.030, 0.112, -0.348, -0.095),
    (0.070, 0.196, -0.356, 0.005), (0.130, 0.292, -0.364, 0.125), (0.200, 0.362, -0.370, 0.250),
    (0.270, 0.412, -0.371, 0.338), (0.350, 0.436, -0.368, 0.396), (0.450, 0.438, -0.370, 0.432), (0.530, 0.440, -0.385, 0.455),
    (0.620, 0.438, -0.392, 0.462),
]
_TOP0 = 0.62


# {
#   "責務": { "_spline": "自然3次スプラインを細かい表にする" },
#   "処理": ["2階微分を解く", "801点で評価する"],
#   "引数": {"x": "節の位置", "y": "節の値"},
#   "戻り値": {"table": "x と y の配列"}
# }
def _spline(x, y):
    """自然 3 次スプラインを細かい表にする (角の無い輪郭にする)。"""
    x, y = np.array(x), np.array(y)
    n, h = len(x), np.diff(x)
    m = _spline_moments(y, n, h)
    xs = np.linspace(x[0], x[-1], 801)
    i = np.clip(np.searchsorted(x, xs) - 1, 0, n - 2)
    a, b = x[i + 1] - xs, xs - x[i]
    ys = ((m[i] * a ** 3 + m[i + 1] * b ** 3) / (6 * h[i])
          + (y[i] / h[i] - m[i] * h[i] / 6) * a + (y[i + 1] / h[i] - m[i + 1] * h[i] / 6) * b)
    return xs, ys


# {
#   "責務": { "_spline_moments": "各節の2階微分を解く" },
#   "処理": ["連立方程式を組んで解く"],
#   "引数": {"y": "節の値", "n": "節の数", "h": "節の間隔"},
#   "戻り値": {"m": "2階微分"}
# }
def _spline_moments(y, n, h):
    A = np.eye(n)
    r = np.zeros(n)
    for i in range(1, n - 1):
        A[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
    A[-1, -2] = -1                                  # 上端は傾きを保たず、曲率を揃える
    return np.linalg.solve(A, r)


_TAB = [_spline([t[0] for t in _SHAPE], [t[i] for t in _SHAPE]) for i in (1, 2, 3)]


# {
#   "責務": { "_section": "高さ u の頭の断面を返す" },
#   "処理": ["下は表から引く", "上は楕円の頭頂にする", "指数を決める"],
#   "引数": {"u": "高さ (0=あご 1=頭頂)"},
#   "戻り値": {"section": "半幅と前yと後ろyと指数"}
# }
def _section(u):
    """高さ u の (半幅, 前の y, 後ろの y, 前側の断面の指数)。"""
    if u <= _TOP0:
        w, yf, yb = (float(np.interp(u, *t)) for t in _TAB)
    else:
        w, yf, yb = _crown_section(u)
    n = float(np.interp(u, [0, 0.12, 0.3, 0.6, 1], [2.0, 2.2, 2.45, 2.2, 2.1]))
    return w, yf, yb, n


# {
#   "責務": { "_crown_section": "頭頂の丸い部分の断面を返す" },
#   "処理": ["表の最後の断面を楕円に沿って縮める"],
#   "引数": {"u": "高さ"},
#   "戻り値": {"section": "半幅と前yと後ろy"}
# }
def _crown_section(u):
    k = math.sqrt(max(1 - ((u - _TOP0) / (1 - _TOP0)) ** 2, 0.0))
    w0, f0, b0 = _SHAPE[-1][1:]
    yc = (f0 + b0) / 2
    return w0 * k, yc - (yc - f0) * k, yc + (b0 - yc) * k


# {
#   "責務": { "HQHead": "表情のシェイプキーを持つ高精細版の頭" },
#   "フィールド": {"body": "素体", "style": "顔の設定", "h": "頭の高さ", "z0": "あごの高さ", "center": "頭の中心", "mat": "顔の材質", "mouth_mat": "口の中の材質", "obj": "頭のオブジェクト", "ears": "耳のオブジェクト"},
#   "処理": ["材質を作る", "格子を組む", "耳を付ける", "表情を切り替える"]
# }
class HQHead(mb.Head):
    """高精細版の頭。obj にシェイプキー MORPHS を持つ。ears は耳のオブジェクト。"""
    NT = 168                                                  # 周方向の分割
    SEG = (24, 10, 16, 2, 3, 16, 6, 5, 6, 8, 28)                    # 高さ方向の帯ごとの分割

    # {
    #   "責務": { "__init__": "頭と耳を作る" },
    #   "処理": ["寸法を素体から取る", "材質を作る", "頭と耳を組む"],
    #   "引数": {"body": "素体", "style": "顔の設定", "name": "名前"},
    #   "戻り値": []
    # }
    def __init__(self, body, style=None, name="Head"):
        self.body = body
        self.style = style or FaceStyle()
        self.h = h = body.head_h
        self.z0 = body.chin_z
        self.center = Vector((0, 0.02 * h, self.z0 + 0.55 * h))
        self._make_materials(name)
        self._build(name)
        self.ears = [self._ear(s, name) for s in (-1, 1)]


    # {
    #   "責務": { "_make_materials": "顔と口の中の材質を作る" },
    #   "処理": ["顔の画像を貼った材質を作る", "口の中の材質を作る"],
    #   "引数": {"name": "名前"},
    #   "戻り値": []
    # }
    def _make_materials(self, name):
        col = tuple(self.body.skin_rgb)
        shadow = (int(col[0] * 0.97), int(col[1] * 0.84), int(col[2] * 0.85))
        self.mat = mb.toon(name + "HQFace", col, shadow,
                           image=face_texture(name + "HQTex", self.style, col), edge=-0.42, soft=0.06)
        self.mouth_mat = mb.toon(name + "HQMouth", (150, 50, 66), (150, 50, 66),
                                 image=mouth_texture(name + "HQMouthTex"), edge=-1.5)

    # ---- 曲面 ----
    # {
    #   "責務": { "_raw": "頭の表面の点を返す" },
    #   "処理": ["断面の上の点を取る", "前側は顔の起伏を足す"],
    #   "引数": {"u": "高さ", "theta": "正面からの角度"},
    #   "戻り値": {"point": "世界座標の点"}
    # }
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
            y = self._shape_nose(x, y, u)
            y = self._shape_mouth_area(x, y, u)
            y = self._shape_eye_sockets(x, y, u, c)
        return Vector((x * self.h, y * self.h, self.z0 + u * self.h))


    # {
    #   "責務": { "_gauss": "指定位置を中心にした山の形の重みを返す" },
    #   "処理": ["ガウス関数で求める"],
    #   "引数": {"x": "横位置", "u": "高さ", "x0": "中心x", "u0": "中心の高さ", "sx": "横の広がり", "su": "縦の広がり"},
    #   "戻り値": {"weight": "効き具合"}
    # }
    @staticmethod
    def _gauss(x, u, x0, u0, sx, su):
        return math.exp(-((x - x0) / sx) ** 2 - ((u - u0) / su) ** 2)


    # {
    #   "責務": { "_shape_nose": "鼻の起伏を足す" },
    #   "処理": ["鼻先を出す", "鼻すじを出す"],
    #   "引数": {"x": "横位置", "y": "奥行き", "u": "高さ"},
    #   "戻り値": {"y": "調整後の奥行き"}
    # }
    def _shape_nose(self, x, y, u):
        nose = 0.022 if u > 0.228 else 0.012                     # 下側を切り立てる
        y -= 0.020 * self._gauss(x, u, 0, 0.232, 0.020, nose)    # 鼻先
        y -= 0.010 * self._gauss(x, u, 0, 0.30, 0.022, 0.07)     # 鼻すじ
        return y


    # {
    #   "責務": { "_shape_mouth_area": "口元の膨らみを足す" },
    #   "処理": ["口の周りを前へ出す"],
    #   "引数": {"x": "横位置", "y": "奥行き", "u": "高さ"},
    #   "戻り値": {"y": "調整後の奥行き"}
    # }
    def _shape_mouth_area(self, x, y, u):
        y -= 0.005 * self._gauss(x, u, 0, MOUTH_Z, 0.055, 0.030)
        return y


    # {
    #   "責務": { "_shape_eye_sockets": "目のくぼみを作る" },
    #   "処理": ["左右の目の位置を奥へ引く"],
    #   "引数": {"x": "横位置", "y": "奥行き", "u": "高さ", "c": "前向きの度合い"},
    #   "戻り値": {"y": "調整後の奥行き"}
    # }
    def _shape_eye_sockets(self, x, y, u, c):
        st = getattr(self, "style", None) or FaceStyle()
        for side in (-1, 1):
            y += 0.020 * self._gauss(x, u, side * st.eye_dx, st.eye_z + 0.015, 0.105, 0.105) * c
        return y

    # {
    #   "責務": { "_theta_at": "横位置から周の角度を逆算する" },
    #   "処理": ["断面の式を逆に解く", "端では既定値を返す"],
    #   "引数": {"x": "横位置", "u": "高さ", "default": "既定の角度"},
    #   "戻り値": {"theta": "角度"}
    # }
    def _theta_at(self, x, u, default):
        w, _, _, n = _section(u)
        if w < 1e-4 or abs(default) >= math.pi / 2:
            return default
        return math.copysign(math.asin(min(abs(x) / w, 1.0) ** (n / 2)), x)

    # {
    #   "責務": { "_x_at": "周の角度から横位置を求める" },
    #   "処理": ["断面の式に当てはめる"],
    #   "引数": {"theta": "角度", "u": "高さ"},
    #   "戻り値": {"x": "横位置"}
    # }
    def _x_at(self, theta, u):
        w, _, _, n = _section(u)
        s = math.sin(theta)
        return w * math.copysign(abs(s) ** (2 / (n if math.cos(theta) > 0 else 2.05)), s)

    # ---- 格子 ----
    # {
    #   "責務": { "_breaks": "1列の帯の境目の高さを求める" },
    #   "処理": ["口と目の境目を求める", "閉じ目や開口で並べ直す", "眉の下を決める"],
    #   "引数": {"theta": "列の角度", "morph": "表情名"},
    #   "戻り値": {"breaks": "高さの一覧"}
    # }
    def _breaks(self, theta, morph=None):
        """その列の帯の境目の u。
        [あご, 下唇, 上唇, 伸び代, 下まつ毛の下, 目の下, 目の上, まつ毛の上, 二重の上,
        眉の下, 0.68, 頭頂]。表情で目を閉じるときは、伸び代 (無地の細い帯) が伸びる。"""
        front = math.cos(theta) > 0.05
        mlow, _ = self._mouth_height(theta, front, -0.0004, 0.150)
        mup, xm = self._mouth_height(theta, front, 0.0, 0.195)
        el, xe = self._eye_height(theta, front, _lower, 0.335, -0.0006)
        ll, _ = self._eye_height(theta, front, _upper, 0.432)
        lt, _ = self._eye_height(theta, front, _lash_top, 0.480, 0.006)
        lb = el - LOW_LASH * self.style.eye_scale
        under = lb - 0.004
        cr, _ = self._eye_height(theta, front, _lash_top, 0.515, 0.006 + CREASE)

        if morph in ("まばたき", "笑い") and front:
            lb, el, ll, lt, cr = self._close_eye(morph, xe, (lb, el, ll, lt, cr))
            under = min(under, lb - 0.004)
        if morph in MOUTH and front:
            mlow, mup = self._open_mouth(morph, xm, mlow, mup)

        br = max(BROW_Z, cr + 0.006)
        return [0.0, mlow, mup, under, lb, el, ll, lt, cr, br, 0.68, 0.9995]


    # {
    #   "責務": { "_height_at": "高さで変わる横位置に合わせて境目を収束させる" },
    #   "処理": ["4回くり返して高さを定める"],
    #   "引数": {"theta": "列の角度", "f": "横位置から高さを返す関数", "z": "初期の高さ"},
    #   "戻り値": {"result": "高さと横位置"}
    # }
    def _height_at(self, theta, f, z):
        v = z
        for _ in range(4):
            v = f(self._x_at(theta, v))
        return v, self._x_at(theta, v)


    # {
    #   "責務": { "_lift": "目尻側のたれ下がり量を返す" },
    #   "処理": ["たれ目の度合いを掛ける"],
    #   "引数": {"u": "目の横位置"},
    #   "戻り値": {"dz": "高さの補正"}
    # }
    def _lift(self, u):
        return -self.style.tareme * max(u, 0) / 0.11


    # {
    #   "責務": { "_eye_height": "目の輪郭線に沿う境目の高さを求める" },
    #   "処理": ["輪郭の高さを引く", "目の外では既定値へ戻す"],
    #   "引数": {"theta": "列の角度", "front": "顔の前側か", "fn": "輪郭の関数", "default": "目の外の高さ", "off": "ずらし量"},
    #   "戻り値": {"result": "高さと横位置"}
    # }
    def _eye_height(self, theta, front, fn, default, off=0.0):
        st, k = self.style, self.style.eye_scale

        # {
        #   "責務": { "f": "横位置に対する高さを返す" },
        #   "処理": ["輪郭の範囲に丸める", "外側は既定値へ混ぜる"],
        #   "引数": {"x": "横位置"},
        #   "戻り値": {"v": "高さ"}
        # }
        def f(x):
            u = (abs(x) - st.eye_dx) / k
            uc = min(max(u, -0.112), UF)
            v = st.eye_z + (float(fn(uc)) + self._lift(uc)) * k + off
            t = _smooth(abs(u - uc) * k / 0.09) if front else 1.0
            return v + (default - v) * t
        return self._height_at(theta, f, default)


    # {
    #   "責務": { "_mouth_height": "口の線に沿う境目の高さを求める" },
    #   "処理": ["口の線の高さを引く", "口の外では既定値へ戻す"],
    #   "引数": {"theta": "列の角度", "front": "顔の前側か", "off": "ずらし量", "default": "口の外の高さ"},
    #   "戻り値": {"result": "高さと横位置"}
    # }
    def _mouth_height(self, theta, front, off, default):
        # {
        #   "責務": { "f": "横位置に対する高さを返す" },
        #   "処理": ["口の端より外は既定値へ混ぜる"],
        #   "引数": {"x": "横位置"},
        #   "戻り値": {"v": "高さ"}
        # }
        def f(x):
            t = _smooth((abs(x) - MOUTH_W) / 0.09) if front else 1.0
            v = _mouth_line(x) + off
            return v + (default - v) * t
        return self._height_at(theta, f, default)


    # {
    #   "責務": { "_close_eye": "閉じた目の境目の高さに置き換える" },
    #   "処理": ["閉じ目の曲線を決める", "目の外へ向けて元の値と混ぜる"],
    #   "引数": {"morph": "まばたきか笑い", "xe": "目の下の横位置", "heights": "下まつ毛下と目下と目上とまつ毛上と二重の高さ"},
    #   "戻り値": {"heights": "置き換えた5つの高さ"}
    # }
    def _close_eye(self, morph, xe, heights):
        st, k = self.style, self.style.eye_scale
        lb, el, ll, lt, cr = heights
        u = (abs(xe) - st.eye_dx) / k
        s = min(max((u - (U0 + U1) / 2) / ((U1 - U0) / 2), -1.25), 1.35)
        w = 1.0 - _smooth(max(-0.112 - u, u - UF) * k / 0.05)
        if morph == "まばたき":                                  # 下に沿う U 字
            line = -0.058 + 0.040 * s * s
        else:                                                    # 上に反る笑い目
            line = -0.012 - 0.042 * s * s
        line = st.eye_z + (line + self._lift(min(max(u, -0.112), UF))) * k
        low = line - 0.0006                                      # 目と下まつ毛は幅ゼロに畳む
        top = line + (lt - ll) * 0.72                            # まつ毛は少し細く
        target = (low - 0.0003, low, line, top, top + (cr - lt))
        return tuple(a + (b - a) * w for a, b in zip(heights, target))


    # {
    #   "責務": { "_open_mouth": "口を開いた境目の高さにする" },
    #   "処理": ["中央ほど大きく上下へ開く"],
    #   "引数": {"morph": "母音", "xm": "口の横位置", "mlow": "下唇の高さ", "mup": "上唇の高さ"},
    #   "戻り値": {"heights": "下唇と上唇の高さ"}
    # }
    def _open_mouth(self, morph, xm, mlow, mup):
        up, down, width, power = MOUTH[morph]
        t = min(abs(xm) / (MOUTH_W * 1.02), 1.0)
        p = (1 - t * t) ** power
        mlow -= down * p
        mup += up * p
        return mlow, mup

    # {
    #   "責務": { "_column": "縦1列分の点を作る" },
    #   "処理": ["帯を分割する", "口の幅を調整する", "表面の点にする"],
    #   "引数": {"theta": "列の角度", "morph": "表情名"},
    #   "戻り値": {"out": "点の一覧"}
    # }
    def _column(self, theta, morph=None):
        b = self._breaks(theta, morph)
        width = MOUTH[morph][2] if morph in MOUTH else 1.0
        out = []
        for u in self._subdivide_breaks(b):
            th = theta
            if width != 1.0 and math.cos(theta) > 0.05:
                th = self._widen_theta(theta, u, width)
            out.append(self._raw(u, th))
        return out


    # {
    #   "責務": { "_subdivide_breaks": "帯の境目の間を分割する" },
    #   "処理": ["帯ごとに等分する", "頭頂は角度で等分する"],
    #   "引数": {"b": "境目の高さ"},
    #   "戻り値": {"us": "分割した高さ"}
    # }
    def _subdivide_breaks(self, b):
        us = []
        for i, n in enumerate(self.SEG):
            if i == len(self.SEG) - 1:                           # 頭頂は角度で等分
                p0 = math.asin((b[i] - _TOP0) / (1 - _TOP0))
                p1 = math.asin((b[i + 1] - _TOP0) / (1 - _TOP0))
                us += [_TOP0 + (1 - _TOP0) * math.sin(p0 + (p1 - p0) * j / n) for j in range(n)]
            else:
                us += [b[i] + (b[i + 1] - b[i]) * j / n for j in range(n)]
        us.append(b[-1])
        return us


    # {
    #   "責務": { "_widen_theta": "口の横幅を変えた角度を返す" },
    #   "処理": ["口の近くほど横位置を伸縮する"],
    #   "引数": {"theta": "元の角度", "u": "高さ", "width": "幅の倍率"},
    #   "戻り値": {"theta": "新しい角度"}
    # }
    def _widen_theta(self, theta, u, width):
        x = self._x_at(theta, u)
        fx = 1.0 - _smooth((abs(x) - MOUTH_W) / (MOUTH_W * 1.8))
        fz = math.exp(-((u - MOUTH_Z) / 0.065) ** 4)
        return self._theta_at(x * (1 + (width - 1) * fx * fz), u, theta)

    # {
    #   "責務": { "_thetas": "列の角度の一覧を作る" },
    #   "処理": ["正面側を細かく並べる"],
    #   "引数": {},
    #   "戻り値": {"thetas": "角度の一覧"}
    # }
    def _thetas(self):
        s = np.linspace(-1, 1, self.NT, endpoint=False)
        return [math.pi * (0.55 * v + 0.45 * v ** 3) for v in s]

    # {
    #   "責務": { "_points": "頭の全頂点を作る" },
    #   "処理": ["列ごとに点を作る", "行の順に並べ替える", "底と頭頂の中心を足す"],
    #   "引数": {"morph": "表情名"},
    #   "戻り値": {"result": "頂点の一覧と1列の点数"}
    # }
    def _points(self, morph=None):
        cols = [self._column(t, morph) for t in self._thetas()]
        nu = len(cols[0])
        verts = [cols[k][i] for i in range(nu) for k in range(self.NT)]
        for i in (0, nu - 1):                               # 底と頭頂の中心
            verts.append(sum((c[i] for c in cols), Vector()) / self.NT)
        if morph is None:
            verts[-1].z = self.z0 + self.h
        return verts, nu

    # {
    #   "責務": { "_build": "頭のオブジェクトを組み立てる" },
    #   "処理": ["頂点と面を作る", "UV と材質を割り当てる", "シェイプキーを作る"],
    #   "引数": {"name": "名前"},
    #   "戻り値": []
    # }
    def _build(self, name):
        verts, nu = self._points()
        thetas = self._thetas()
        xm = [self._x_at(t, MOUTH_Z) / MOUTH_W if math.cos(t) > 0 else 9 for t in thetas]
        faces, inside = self._grid_faces(nu, xm, len(verts))
        ob = mb.new_object(name, verts, faces, self.mat, recalc=False)
        ob.data.materials.append(self.mouth_mat)
        self._assign_uv(ob, inside, xm)
        ob["line"] = 0.0010 * self.body.hk
        self.obj = ob
        self._add_shape_keys(ob)


    # {
    #   "責務": { "_grid_faces": "格子の面を作る" },
    #   "処理": ["側面の四角面を作る", "底と頭頂を三角面でふさぐ", "口の中の面に印を付ける"],
    #   "引数": {"nu": "1列の点数", "xm": "列ごとの口の横位置", "nv": "頂点の総数"},
    #   "戻り値": {"result": "面の一覧と口の中の印"}
    # }
    def _grid_faces(self, nu, xm, nv):
        nt = self.NT
        faces, inside = [], []
        m0, m1 = self.SEG[0], self.SEG[0] + self.SEG[1]
        for i in range(nu - 1):
            for k in range(nt):
                k1 = (k + 1) % nt
                faces.append((i * nt + k, i * nt + k1, (i + 1) * nt + k1, (i + 1) * nt + k))
                inside.append(m0 <= i < m1 and abs(xm[k]) <= 1.02 and abs(xm[k1]) <= 1.02)
        for k in range(nt):
            k1 = (k + 1) % nt
            faces.append((k1, k, nv - 2))
            faces.append(((nu - 1) * nt + k, (nu - 1) * nt + k1, nv - 1))
            inside += [False, False]
        return faces, inside


    # {
    #   "責務": { "_assign_uv": "頭の UV と口の材質番号を割り当てる" },
    #   "処理": ["口の中は帯の座標", "前面は正面投影", "後ろは無地の点"],
    #   "引数": {"ob": "頭", "inside": "面ごとの口の中の印", "xm": "列ごとの口の横位置"},
    #   "戻り値": []
    # }
    def _assign_uv(self, ob, inside, xm):
        me = ob.data
        nt, h = self.NT, self.h
        m0, m1 = self.SEG[0], self.SEG[0] + self.SEG[1]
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


    # {
    #   "責務": { "_add_shape_keys": "表情のシェイプキーを追加する" },
    #   "処理": ["基準キーを作る", "表情ごとに頂点を作り直して入れる"],
    #   "引数": {"ob": "頭"},
    #   "戻り値": []
    # }
    def _add_shape_keys(self, ob):
        ob.shape_key_add(name="Basis", from_mix=False)
        for morph in MORPHS:
            key = ob.shape_key_add(name=morph, from_mix=False)
            pts, _ = self._points(morph)
            key.data.foreach_set("co", np.array([tuple(p) for p in pts], np.float32).ravel())
            key.value = 0.0

    # ---- 耳 ----
    # {
    #   "責務": { "_ear": "片方の耳を作る" },
    #   "処理": ["輪郭を作る", "輪を重ねて立体にする", "内側の色を塗る"],
    #   "引数": {"side": "左右", "name": "名前"},
    #   "戻り値": {"ob": "耳のオブジェクト"}
    # }
    def _ear(self, side, name):
        """縁が厚く中がくぼんだ耳。"""
        outline = self._ear_outline()
        ob = mb.loft(name + "Ear", self._ear_rings(side, outline), self.body.skin)
        self._paint_ear_inside(ob, name, len(outline))
        ob["line"] = 0.0008 * self.body.hk
        return ob


    # {
    #   "責務": { "_ear_outline": "耳の輪郭の点列を作る" },
    #   "処理": ["制御点を曲線でつなぐ"],
    #   "引数": {},
    #   "戻り値": {"outline": "輪郭の点"}
    # }
    def _ear_outline(self):
        # x=後ろ向き, y=上向き
        return mb.catmull([Vector((y, z, 0)) for y, z in (
            (-0.040, 0.050), (-0.022, 0.100), (0.028, 0.112), (0.062, 0.078), (0.052, 0.020),
            (0.022, -0.045), (-0.010, -0.072), (-0.032, -0.045), (-0.030, 0.000), (-0.040, 0.050))],
            49)[:-1]


    # {
    #   "責務": { "_ear_rings": "耳の断面の輪を付け根から並べる" },
    #   "処理": ["縮めながら外へ張り出す", "後ろほど開く"],
    #   "引数": {"side": "左右", "outline": "輪郭の点"},
    #   "戻り値": {"rings": "輪の一覧"}
    # }
    def _ear_rings(self, side, outline):
        h = self.h
        base = self.surface(0.37, side * math.radians(96), -0.003)
        rings = []
        # (縮み, 張り出し): 付け根 → 縁 → くぼみ
        for sc, out in ((0.82, -0.020), (1.00, 0.052), (0.96, 0.082), (0.80, 0.078),
                        (0.60, 0.040), (0.30, 0.034)):
            ring = []
            for p in outline:
                y, z = p.x * sc, p.y * sc + (1 - sc) * 0.012
                flare = 0.35 + 0.65 * min(max((y + 0.04) / 0.09, 0), 1)
                ring.append(base + Vector((side * out * flare, y, z)) * h)
            rings.append(ring)
        return rings


    # {
    #   "責務": { "_paint_ear_inside": "耳の内側を濃い色にする" },
    #   "処理": ["内側の材質を足す", "中央の面に割り当てる"],
    #   "引数": {"ob": "耳", "name": "名前", "n": "輪の点数"},
    #   "戻り値": []
    # }
    def _paint_ear_inside(self, ob, name, n):
        col = self.body.skin_rgb
        inner = mb.toon(name + "EarIn", (int(col[0] * 0.98), int(col[1] * 0.88), int(col[2] * 0.88)))
        ob.data.materials.append(inner)
        for i, poly in enumerate(ob.data.polygons):
            if 3 * n <= i < 5 * n or (len(poly.vertices) > 4 and i == len(ob.data.polygons) - 1):
                poly.material_index = 1

    # ---- 表情 ----
    # {
    #   "責務": { "set_expression": "表情の強さを設定する" },
    #   "処理": ["シェイプキーの値を変えて更新する"],
    #   "引数": {"name": "表情名", "value": "強さ 0..1"},
    #   "戻り値": []
    # }
    def set_expression(self, name, value=1.0):
        self.obj.data.shape_keys.key_blocks[name].value = value
        self.obj.data.update()

    # {
    #   "責務": { "reset_expression": "表情を元に戻す" },
    #   "処理": ["全シェイプキーを 0 にする"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def reset_expression(self):
        for n in MORPHS:
            self.set_expression(n, 0.0)


# {
#   "責務": { "export_glb": "シェイプキーを残して GLB に書き出す" },
#   "処理": ["mb の bpy を一時的に差し替える", "書き出して元に戻す"],
#   "引数": {"path": "出力先", "objects": "対象"},
#   "戻り値": []
# }
def export_glb(path, objects=None):
    """シェイプキーを残して GLB に書き出す (mb.export_glb はキーが落ちる)。"""
    old, mb.bpy = mb.bpy, _keep_keys_bpy()
    try:
        mb.export_glb(path, objects)
    finally:
        mb.bpy = old


# {
#   "責務": { "_keep_keys_bpy": "モディファイア適用を切った書き出しをする bpy の代役を作る" },
#   "処理": ["代役のクラスを定義して返す"],
#   "引数": {},
#   "戻り値": {"proxy": "bpy の代役"}
# }
def _keep_keys_bpy():
    real = bpy.ops.export_scene.gltf

    # {
    #   "責務": { "_Ops": "bpy.ops の代役" },
    #   "フィールド": {"export_scene": "差し替えた書き出し口"},
    #   "処理": ["他の属性は本物へ回す"]
    # }
    class _Ops:
        # {
        #   "責務": { "__getattr__": "本物の ops の属性を返す" },
        #   "処理": ["getattr で取り出す"],
        #   "引数": {"n": "属性名"},
        #   "戻り値": {"value": "属性"}
        # }
        def __getattr__(self, n):
            return getattr(bpy.ops, n)

    # {
    #   "責務": { "_Scene": "ops.export_scene の代役" },
    #   "フィールド": {"real": "本物の書き出し関数"},
    #   "処理": ["適用を切って書き出す"]
    # }
    class _Scene:
        # {
        #   "責務": { "gltf": "GLB を書き出す" },
        #   "処理": ["export_apply を切って本物を呼ぶ"],
        #   "引数": {"kw": "書き出しの指定"},
        #   "戻り値": {"result": "本物の戻り値"}
        # }
        def gltf(self, **kw):
            kw["export_apply"] = False          # 輪郭線は非表示、他のモディファイアは無い
            return real(**kw)

    # {
    #   "責務": { "_Bpy": "bpy の代役" },
    #   "フィールド": {"ops": "差し替えた ops"},
    #   "処理": ["他の属性は本物へ回す"]
    # }
    class _Bpy:
        # {
        #   "責務": { "__getattr__": "ops だけ代役を返す" },
        #   "処理": ["ops なら組み立てて返す", "他は本物を返す"],
        #   "引数": {"n": "属性名"},
        #   "戻り値": {"value": "属性"}
        # }
        def __getattr__(self, n):
            if n == "ops":
                o = _Ops()
                o.export_scene = _Scene()
                return o
            return getattr(bpy, n)

    return _Bpy()


# ---- 確認画像 -----------------------------------------------------------------
# {
#   "責務": { "demo": "顔の確認画像と GLB を出す" },
#   "処理": ["頭を作る", "指定された種類の画像を撮る", "GLB を書き出す"],
#   "引数": {"out": "出力先フォルダ"},
#   "戻り値": []
# }
def demo(out):
    mb.reset(samples=12, threads=1)
    body = mb.Body()
    head = HQHead(body)
    mb.outline_all()
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    shot = _demo_camera(out, head)
    _demo_views(shot, only)
    _demo_eye(shot, only, head)
    _demo_morphs(shot, only, head)
    if not only or "glb" in only:
        export_glb(os.path.join(out, "hq_head.glb"))
        print("shape keys:", [k.name for k in head.obj.data.shape_keys.key_blocks])


# {
#   "責務": { "_demo_camera": "顔向けの撮影関数を作る" },
#   "処理": ["既定の注視点と範囲を決める"],
#   "引数": {"out": "出力先", "head": "頭"},
#   "戻り値": {"shot": "撮影関数"}
# }
def _demo_camera(out, head):
    t = head.center - Vector((0, 0, 0.07 * head.h))
    f = head.h * 1.22

    # {
    #   "責務": { "shot": "1枚撮る" },
    #   "処理": ["既定の構図で撮影する"],
    #   "引数": {"n": "ファイル名", "view": "向き", "frame": "写す範囲", "target": "注視点", "size": "画像の大きさ"},
    #   "戻り値": []
    # }
    def shot(n, view="front", frame=f, target=t, size=(800, 800)):
        mb.shoot(os.path.join(out, n + ".png"), view, size, target=target, frame=frame,
                 bg=(236, 236, 244))
    return shot


# {
#   "責務": { "_demo_views": "正面と斜めと横を撮る" },
#   "処理": ["指定があるものだけ撮る"],
#   "引数": {"shot": "撮影関数", "only": "指定の一覧"},
#   "戻り値": []
# }
def _demo_views(shot, only):
    for n, v in (("front", "front"), ("angle", 35), ("side", 90)):
        if not only or n in only:
            shot(n, v)


# {
#   "責務": { "_demo_eye": "目の拡大を撮る" },
#   "処理": ["片目に寄って撮る"],
#   "引数": {"shot": "撮影関数", "only": "指定の一覧", "head": "頭"},
#   "戻り値": []
# }
def _demo_eye(shot, only, head):
    if not only or "eye" in only:
        shot("eye", frame=head.h * 0.45,
             target=Vector((head.style.eye_dx * head.h, 0, head.z0 + 0.41 * head.h)))


# {
#   "責務": { "_demo_morphs": "表情ごとの画像を撮る" },
#   "処理": ["表情を付けて撮る", "一部は斜めも撮る", "元に戻す"],
#   "引数": {"shot": "撮影関数", "only": "指定の一覧", "head": "頭"},
#   "戻り値": []
# }
def _demo_morphs(shot, only, head):
    for i, m in enumerate(MORPHS):
        if not only or "morph" in only:
            head.set_expression(m)
            shot("morph%d" % i, size=(500, 500))
            if m in ("まばたき", "あ"):
                shot("morph%d_angle" % i, 35, size=(500, 500))
            head.reset_expression()


if __name__ == "__main__":
    demo(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "hq", "face"))
