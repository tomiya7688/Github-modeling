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
PROFILE_BANG = [0.55, 0.92, 1.0, 0.90, 0.66, 0.32, 0.012]
PROFILE_WRAP = [0.10, 0.62, 0.95, 0.88, 0.55, 0.22]
PROFILE_TAIL = [0.30, 0.62, 0.92, 1.0, 0.94, 0.74, 0.44, 0.03]


# {
#   "責務": { "_smooth": "0..1 を滑らかな曲線にする" },
#   "処理": ["範囲に収めて 3 次で補間する"],
#   "引数": {"x": "値"},
#   "戻り値": {"s": "滑らかにした値"}
# }
def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ====================================================================
# テクスチャ (横 = 頭を回る方向、縦 = 高さ)
# ====================================================================
# {
#   "責務": { "_texture": "頭全体で使う髪の画像を作る" },
#   "処理": ["毛先色への階調を塗る", "房の濃淡を足す", "天使の輪を描く", "画像にする"],
#   "引数": {"name": "画像名", "color": "基本色", "tip": "毛先色", "ring": "輪の色", "z_lo": "下端の高さ", "z_hi": "上端の高さ", "z_ring": "輪の高さ", "h": "頭の高さ", "seed": "乱数の種"},
#   "戻り値": {"bi": "Blender の画像"}
# }
def _texture(name, color, tip, ring, z_lo, z_hi, z_ring, h, seed):
    W, H = 1024, 1024
    rng = np.random.default_rng(seed)
    z = z_lo + (z_hi - z_lo) * (np.arange(H) + 0.5) / H          # 下の行が先
    Z = z[:, None]
    u = (np.arange(W) + 0.5) / W
    img = _shade_gradient(Z, (H, W), color, tip, z_lo, z_ring, h)
    img = _broad_clumps(img, rng, u, color, H)
    img = _angel_ring(img, rng, u, Z, ring, z_ring, h)
    return _save_image(name, img, W, H)


# {
#   "責務": { "_mix": "色を被覆率で混ぜる" },
#   "処理": ["画像と色を線形に混ぜる"],
#   "引数": {"img": "画像の配列", "rgb": "色", "a": "被覆率"},
#   "戻り値": {"img": "混ぜた配列"}
# }
def _mix(img, rgb, a):
    return img + (np.array(rgb, float) - img) * a[..., None]


# {
#   "責務": { "_noise": "横方向に周期的な1次元ノイズを作る" },
#   "処理": ["乱数を端でつないで補間する"],
#   "引数": {"rng": "乱数", "u": "横座標", "n": "山の数"},
#   "戻り値": {"values": "ノイズ"}
# }
def _noise(rng, u, n):
    v = rng.random(n)
    return np.interp(u * n, np.arange(n + 1), np.append(v, v[0]))


# {
#   "責務": { "_shade_gradient": "毛先色と頭頂の陰りの階調を作る" },
#   "処理": ["下へ行くほど毛先色にする", "頭頂を少し沈める"],
#   "引数": {"Z": "行の高さ", "shape": "画像の大きさ", "color": "基本色", "tip": "毛先色", "z_lo": "下端", "z_ring": "輪の高さ", "h": "頭の高さ"},
#   "戻り値": {"img": "画像の配列"}
# }
def _shade_gradient(Z, shape, color, tip, z_lo, z_ring, h):
    img = np.empty(shape + (3,))
    img[:] = color
    t = np.clip((z_ring - 1.1 * h - Z) / (z_ring - 1.1 * h - z_lo + 1e-6), 0, 1)
    img = _mix(img, tip, np.broadcast_to(t ** 0.9, shape))
    top = np.clip((Z - (z_ring + 0.07 * h)) / (0.14 * h), 0, 1)
    return _mix(img, [c * 0.86 for c in color], np.broadcast_to(top, shape))


# {
#   "責務": { "_broad_clumps": "太い房の淡い濃淡を足す" },
#   "処理": ["ノイズの高い所を暗くする"],
#   "引数": {"img": "画像", "rng": "乱数", "u": "横座標", "color": "基本色", "H": "画像の高さ"},
#   "戻り値": {"img": "画像"}
# }
def _broad_clumps(img, rng, u, color, H):
    broad = _noise(rng, u, 36)
    shape = (H, len(u))
    return _mix(img, [c * 0.88 for c in color],
                np.broadcast_to(np.clip((broad - 0.62) * 2, 0, 1), shape) * 0.35)


# {
#   "責務": { "_angel_ring": "頭の丸みに沿う天使の輪を描く" },
#   "処理": ["中心の高さを波打たせる", "太さと強さを変えて重ねる"],
#   "引数": {"img": "画像", "rng": "乱数", "u": "横座標", "Z": "行の高さ", "ring": "輪の色", "z_ring": "輪の高さ", "h": "頭の高さ"},
#   "戻り値": {"img": "画像"}
# }
def _angel_ring(img, rng, u, Z, ring, z_ring, h):
    az = u * 2 * math.pi
    center = z_ring + h * 0.014 * np.sin(az * 2) + h * 0.018 * (_noise(rng, u, 17) - 0.5)
    d = (Z - center[None, :]) / (h * (0.030 + 0.014 * _noise(rng, u, 29))[None, :])
    strength = 0.35 + 0.45 * np.clip((_noise(rng, u, 13) - 0.25) * 2, 0, 1)
    return _mix(img, ring, np.exp(-d ** 2) * strength[None, :])


# {
#   "責務": { "_save_image": "色の配列を Blender の画像にする" },
#   "処理": ["不透明の RGBA にして詰める"],
#   "引数": {"name": "画像名", "img": "0-255 の色配列", "W": "幅", "H": "高さ"},
#   "戻り値": {"bi": "Blender の画像"}
# }
def _save_image(name, img, W, H):
    rgba = np.ones((H, W, 4), np.float32)
    rgba[..., :3] = np.clip(img / 255, 0, 1)
    bi = bpy.data.images.new(name, W, H, alpha=True)
    bi.pixels.foreach_set(rgba.ravel())
    bi.pack()
    return bi


# {
#   "責務": { "_lock_texture": "房に貼る画像を作る" },
#   "処理": ["根元から毛先の階調を塗る", "毛筋を描く", "ツヤを描く", "画像にする"],
#   "引数": {"name": "画像名", "color": "基本色", "tip": "毛先色", "ring": "ツヤの色", "gloss": "ツヤの高さ (None で無し)", "seed": "乱数の種"},
#   "戻り値": {"bi": "Blender の画像"}
# }
def _lock_texture(name, color, tip, ring, gloss, seed):
    """房ごとに貼る画像 (横 = 房の断面の一周、縦 = 根元 0 → 毛先 1)。

    根元が濃く毛先が明るい色の変化と、束に沿う毛筋・ツヤ。gloss はツヤの高さ (None で無し)。
    """
    W, H = 256, 512
    rng = np.random.default_rng(seed)
    u = (np.arange(W) + 0.5) / W
    t = ((np.arange(H) + 0.5) / H)[:, None]                     # 下の行が根元 (v=0)
    root = np.array([c * f for c, f in zip(color, (0.80, 0.74, 0.90))], float)
    img = _lock_gradient(t, (H, W), root, color, tip, ring, gloss)
    fine, soft = _noise(rng, u, 12), _noise(rng, u, 8)
    _lock_strands(img, fine, root, ring, H)
    if gloss is not None:
        _lock_gloss(img, rng, u, t, ring, gloss, soft)
    return _save_image(name, img, W, H)


# {
#   "責務": { "_lock_gradient": "房の根元から毛先の階調を作る" },
#   "処理": ["根元と中間と毛先の色をつなぐ"],
#   "引数": {"t": "縦位置", "shape": "画像の大きさ", "root": "根元の色", "color": "基本色", "tip": "毛先色", "ring": "ツヤの色", "gloss": "ツヤの高さ"},
#   "戻り値": {"img": "画像の配列"}
# }
def _lock_gradient(t, shape, root, color, tip, ring, gloss):
    # ツヤ無しの房は毛先が集まる所が白くならない色にする
    end = (np.array(tip, float) * 0.55 + np.array(ring, float) * 0.45 if gloss is not None
           else np.array(color, float))
    mid = np.array(color, float)
    a = np.clip(t / 0.45, 0, 1)[..., None]
    b = np.clip((t - 0.55) / 0.45, 0, 1)[..., None]
    img = root + (mid - root) * (a * a * (3 - 2 * a)) + (end - mid) * b * b
    return np.broadcast_to(img, shape + (3,)).copy()


# {
#   "責務": { "_paint": "画像に色を上書きで混ぜる" },
#   "処理": ["0..1 に丸めて合成する"],
#   "引数": {"img": "画像", "rgb": "色", "cov": "被覆率"},
#   "戻り値": []
# }
def _paint(img, rgb, cov):
    img[:] = img + (np.array(rgb, float) - img) * np.clip(cov, 0, 1)[..., None]


# {
#   "責務": { "_lock_strands": "束に沿う毛筋を描く" },
#   "処理": ["濃い筋と明るい筋を重ねる"],
#   "引数": {"img": "画像", "fine": "細かいノイズ", "root": "根元の色", "ring": "ツヤの色", "H": "画像の高さ"},
#   "戻り値": []
# }
def _lock_strands(img, fine, root, ring, H):
    _paint(img, root, np.clip((fine - 0.70) * 3, 0, 1)[None, :] * 0.45 * np.ones((H, 1)))
    _paint(img, ring, np.clip((0.30 - fine) * 3, 0, 1)[None, :] * 0.22 * np.ones((H, 1)))


# {
#   "責務": { "_lock_gloss": "束に沿う縦長のツヤを描く" },
#   "処理": ["揺らぎを付けた帯を重ねる"],
#   "引数": {"img": "画像", "rng": "乱数", "u": "横座標", "t": "縦位置", "ring": "ツヤの色", "gloss": "ツヤの高さ", "soft": "太さのノイズ"},
#   "戻り値": []
# }
def _lock_gloss(img, rng, u, t, ring, gloss, soft):
    for center, width, power in ((0.25, 0.16, 0.45),):
        shift = 0.05 * (_noise(rng, u, 9)[None, :] - 0.5) + 0.035 * (_noise(rng, u, 60)[None, :] - 0.5)
        across = np.exp(-((u[None, :] - center) / width) ** 2)
        along = np.exp(-(np.abs(t - gloss - shift) / (0.085 + 0.05 * soft[None, :])) ** 2)
        _paint(img, ring, across * along * power)


# ====================================================================
# 房
# ====================================================================
# {
#   "責務": { "_Hair": "房を組み立てる道具と作った房の入れ物" },
#   "フィールド": {"b": "素体", "head": "頭", "h": "頭の高さ", "hk": "頭の拡大率", "k": "身長の比", "c": "頭の中心", "rng": "乱数", "head_bvh": "頭の当たり判定", "body_bvh": "体の当たり判定", "parts": "部位名ごとの房", "margin": "頭からの余白の倍率"},
#   "処理": ["房を作る", "前髪と横髪と後ろ髪と結び髪を作る"]
# }
class _Hair:
    # {
    #   "責務": { "__init__": "房づくりの準備をする" },
    #   "処理": ["寸法を控える", "当たり判定を作る"],
    #   "引数": {"body": "素体", "head": "頭", "seed": "乱数の種"},
    #   "戻り値": []
    # }
    def __init__(self, body, head, seed):
        self.b, self.head = body, head
        self.h, self.hk, self.k = head.h, body.hk, body.k
        self.c = head.center
        self.rng = random.Random(seed)
        self.head_bvh = self._bvh([head.obj] + head.ears)
        self.body_bvh = self._bvh([body.obj])
        self.parts = {}              # 部位名 -> 房のリスト
        self.margin = 1.0

    # {
    #   "責務": { "_bvh": "複数オブジェクトの当たり判定を作る" },
    #   "処理": ["各メッシュを集める", "木にする"],
    #   "引数": {"objs": "対象"},
    #   "戻り値": {"tree": "BVHTree"}
    # }
    @staticmethod
    def _bvh(objs):
        verts, polys = [], []
        for o in objs:
            _Hair._collect_mesh(o, verts, polys)
        return BVHTree.FromPolygons(verts, polys)


    # {
    #   "責務": { "_collect_mesh": "1つのオブジェクトの面を一覧に足す" },
    #   "処理": ["輪郭線を一時的に隠す", "評価後の形を取り出す", "戻す"],
    #   "引数": {"o": "対象", "verts": "頂点の一覧", "polys": "面の一覧"},
    #   "戻り値": []
    # }
    @staticmethod
    def _collect_mesh(o, verts, polys):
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

    # {
    #   "責務": { "clear": "点を頭と体の外へ押し出す" },
    #   "処理": ["頭と体それぞれで最も近い面から離す"],
    #   "引数": {"p": "点", "head_gap": "頭との距離", "body_gap": "体との距離"},
    #   "戻り値": {"p": "押し出した点"}
    # }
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

    # {
    #   "責務": { "S": "頭の表面の少し外の点を返す" },
    #   "処理": ["高さと角度で指定する"],
    #   "引数": {"u": "高さ", "deg": "角度 (度)", "off": "浮き"},
    #   "戻り値": {"point": "座標"}
    # }
    def S(self, u, deg, off=0.016):
        return self.head.surface(u, math.radians(deg), off * self.hk)

    # {
    #   "責務": { "surf_dir": "中心から指定方向の頭の表面を返す" },
    #   "処理": ["外から中心へ光線を飛ばす"],
    #   "引数": {"d": "方向", "off": "浮き"},
    #   "戻り値": {"result": "点と法線"}
    # }
    def surf_dir(self, d, off):
        """中心から d 方向の頭の表面。"""
        d = d.normalized()
        hit, n, _, _ = self.head_bvh.ray_cast(self.c + d * (1.4 * self.h), -d, 1.4 * self.h)
        if hit is None:
            hit, n = self.c + d * (0.45 * self.h), d
        return hit + n * off * self.hk, n

    # {
    #   "責務": { "lock": "制御点列から房を1本作る" },
    #   "処理": ["芯の曲線を作る", "波打たせる", "頭と体に沿わせる", "断面の輪を並べる", "毛先を割る"],
    #   "引数": {"part": "部位名", "ctrl": "制御点", "width": "半幅", "thick": "厚み", "profile": "太さの変化", "n": "分割数", "segs": "断面の点数", "drape": "沿わせるか", "outward": "各点の外向き", "wave": "波の振幅", "phase": "波の位相", "waves": "波の数", "head_gap": "頭との距離", "split": "毛先の割れ (0 で無し)"},
    #   "戻り値": {"path": "芯の点の一覧"}
    # }
    def lock(self, part, ctrl, width, thick=None, profile=PROFILE_LOCK, n=40, segs=12,
             drape=True, outward=None, wave=0.0, phase=0.0, waves=1.3, head_gap=0.0125,
             split=0.0):
        """制御点列から房を 1 本作る。outward: 各点の外向き (省略時は頭の軸から)。"""
        path = mb.catmull([Vector(p) for p in ctrl], n)
        thick = width * 0.46 if thick is None else thick
        prof = mb.catmull(profile, n)
        if wave:
            self._wave_path(path, n, wave, phase, waves)
        if drape:
            self._drape_path(path, n, prof, thick, head_gap)
        rings, out = self._lock_rings(path, n, prof, width, thick, segs, outward)
        self.parts.setdefault(part, []).append((rings, path))
        if split:
            self._split_tip(part, path, n, width, thick, split, out)
        return path


    # {
    #   "責務": { "_wave_path": "房の芯を左右に波打たせる" },
    #   "処理": ["毛先側ほど横へ揺らす"],
    #   "引数": {"path": "芯の点 (書き換える)", "n": "点数", "wave": "振幅", "phase": "位相", "waves": "波の数"},
    #   "戻り値": []
    # }
    def _wave_path(self, path, n, wave, phase, waves):
        for i in range(n):
            s = i / (n - 1)
            t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
            lat = t.cross(Vector((0, 1, 0)))
            if lat.length > 1e-5:
                path[i] = path[i] + lat.normalized() * (
                    wave * _smooth(s * 1.6 - 0.4) * math.sin(math.tau * waves * s + phase))


    # {
    #   "責務": { "_drape_path": "房の芯を頭と体の外側へ沿わせる" },
    #   "処理": ["押し出して毛先側へ伝える", "なめらかにする", "もう一度押し出す"],
    #   "引数": {"path": "芯の点 (書き換える)", "n": "点数", "prof": "太さの変化", "thick": "厚み", "head_gap": "頭との距離"},
    #   "戻り値": []
    # }
    def _drape_path(self, path, n, prof, thick, head_gap):
        hg = head_gap * self.hk * self.margin
        body_gap = [(0.003 + thick * prof[i] * 0.6) for i in range(n)]
        for i in range(1, n):
            new = self.clear(path[i], hg, body_gap[i])
            delta = new - path[i]
            path[i] = new
            if delta.length > 1e-5:                              # 押し出した分を毛先側へも伝える
                for j in range(i + 1, n):
                    path[j] += Vector((delta.x, delta.y, 0)) * 0.9 ** (j - i - 1)
        for _ in range(3):
            path[1:-1] = [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, n - 1)]
        for i in range(1, n):
            path[i] = self.clear(path[i], hg, body_gap[i])


    # {
    #   "責務": { "_lock_rings": "房の断面の輪を芯に沿って並べる" },
    #   "処理": ["各点の外向きを決めてねじれを抑える", "断面を作る"],
    #   "引数": {"path": "芯の点", "n": "点数", "prof": "太さの変化", "width": "半幅", "thick": "厚み", "segs": "断面の点数", "outward": "外向きの指定"},
    #   "戻り値": {"result": "輪の一覧と毛先の外向き"}
    # }
    def _lock_rings(self, path, n, prof, width, thick, segs, outward):
        rings, prev = [], None
        for i, p in enumerate(path):
            t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
            prev = self._outward_at(p, t, prev, outward[i] if outward else None)
            side = t.cross(prev).normalized()
            w = max(0.00025, width * prof[i])
            th = max(0.0002, thick * prof[i] ** 0.8)
            rings.append(self._lock_section(p, side, prev, w, th, segs))
        return rings, prev


    # {
    #   "責務": { "_outward_at": "1点の房の外向きを決める" },
    #   "処理": ["進行方向に直交させる", "直前の向きと滑らかにつなぐ"],
    #   "引数": {"p": "点", "t": "進行方向", "prev": "直前の外向き", "given": "指定の外向き"},
    #   "戻り値": {"out": "外向き"}
    # }
    def _outward_at(self, p, t, prev, given):
        if given is not None:
            out = Vector(given)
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
        return out


    # {
    #   "責務": { "_lock_section": "房の断面の輪を1つ作る" },
    #   "処理": ["外は稜のある丸み、内は浅くして両端を内へ巻く"],
    #   "引数": {"p": "中心", "side": "横向き", "out": "外向き", "w": "半幅", "th": "厚み", "segs": "点数"},
    #   "戻り値": {"ring": "点の一覧"}
    # }
    def _lock_section(self, p, side, out, w, th, segs):
        ring = []
        for k in range(segs):
            a = math.tau * k / segs
            cs, sn = math.cos(a), math.sin(a)
            y = th * sn * ((1.0 + 0.22 * max(0.0, sn) ** 6) if sn > 0 else 0.6)
            ring.append(p + side * (w * cs) + out * (y - th * 0.45 * cs * cs))
        return ring


    # {
    #   "責務": { "_split_tip": "毛先を割る細い房を足す" },
    #   "処理": ["芯の途中から横へ開く制御点を作る", "細い房にする"],
    #   "引数": {"part": "部位名", "path": "親の芯", "n": "点数", "width": "親の半幅", "thick": "親の厚み", "split": "開く向き", "out": "毛先の外向き"},
    #   "戻り値": []
    # }
    def _split_tip(self, part, path, n, width, thick, split, out):
        j = int(n * 0.55)
        t = (path[-1] - path[j]).normalized()
        lat = t.cross(out).normalized() * split
        sub = [path[j], path[int(n * 0.72)] + lat * width * 0.6,
               path[int(n * 0.87)] + lat * width * 1.3, path[-1] + lat * width * 2.0 +
               Vector((0, 0, width * 0.5))]
        self.lock(part, sub, width * 0.36, thick * 0.55, [0.5, 1.0, 0.7, 0.04], n=16,
                  segs=8, drape=False, outward=[out] * 16)

    # ---------------- 前髪と顔まわり ----------------
    # {
    #   "責務": { "bangs": "前髪を作る" },
    #   "処理": ["太い房と細い房を順に作る"],
    #   "引数": {"extra": "前髪を伸ばす量"},
    #   "戻り値": []
    # }
    def bangs(self, extra):
        drop = extra / self.h
        # (毛先の角度, 毛先の高さ u, 半幅/頭, 根元の角度, 浮き)
        main = [(-60, 0.37, 0.088, -38, 0.022), (-41, 0.48, 0.100, -24, 0.025),
                (-23, 0.55, 0.100, -10, 0.022), (-7, 0.50, 0.092, 2, 0.026),
                (8, 0.53, 0.092, 12, 0.022), (24, 0.54, 0.100, 22, 0.025),
                (42, 0.49, 0.098, 30, 0.022), (60, 0.36, 0.088, 40, 0.024)]
        thin = [(-31, 0.50, 0.045, -16, 0.030), (1, 0.47, 0.040, 6, 0.032),
                (33, 0.50, 0.045, 27, 0.030), (-50, 0.40, 0.040, -30, 0.029),
                (-13, 0.45, 0.020, -4, 0.034), (5, 0.43, 0.017, 4, 0.036),
                (19, 0.46, 0.018, 14, 0.033), (-35, 0.44, 0.019, -20, 0.033),
                (52, 0.41, 0.038, 36, 0.030)]
        for i, spec in enumerate(main + thin):
            self._bang_lock(i, spec, drop)


    # {
    #   "責務": { "_bang_lock": "前髪の房を1本作る" },
    #   "処理": ["毛先の高さを決める", "根元から毛先へ房を作る"],
    #   "引数": {"i": "房の番号", "spec": "毛先角度と高さと半幅と根元角度と浮き", "drop": "下げる量"},
    #   "戻り値": []
    # }
    def _bang_lock(self, i, spec, drop):
        deg, u, w, root, lift = spec
        u = max(u - drop + self.rng.uniform(-0.012, 0.012), 0.10)
        self.lock(self._bang_part(deg),
                  [self.S(0.965, root * 0.5, 0.010), self.S(0.905, root, lift),
                   self.S(0.78, (root * 2 + deg) / 3, lift + 0.002),
                   self.S((u + 0.73) / 2, deg * 0.93 + root * 0.07, lift),
                   self.S(u, deg - 3, lift - 0.002)],
                  w * self.h, w * self.h * 0.30, PROFILE_BANG, n=32, drape=False,
                  split=(1.0 if i % 2 else -1.0) if i in (1, 5) else 0.0)


    # {
    #   "責務": { "_bang_part": "前髪の房の部位名を返す" },
    #   "処理": ["角度で右と中央と左に分ける"],
    #   "引数": {"deg": "毛先の角度"},
    #   "戻り値": {"name": "部位名"}
    # }
    def _bang_part(self, deg):
        return "bangs_" + ("R" if deg < -20 else "L" if deg > 20 else "C")

    # {
    #   "責務": { "face_locks": "耳の前の触角を左右に作る" },
    #   "処理": ["外側の房を作る", "内側の房を作る"],
    #   "引数": {"z_end": "毛先の高さ", "inner": "内側の房を作るか", "split": "毛先を割るか"},
    #   "戻り値": []
    # }
    def face_locks(self, z_end, inner=True, split=True):
        """耳の前の触角。"""
        for s, tag in ((-1, "R"), (1, "L")):
            self._side_lock_outer(s, tag, z_end, split)
            if inner:
                self._side_lock_inner(s, tag, z_end)


    # {
    #   "責務": { "_side_lock_outer": "耳の前の長い房を作る" },
    #   "処理": ["こめかみから胸元へ下ろす"],
    #   "引数": {"s": "左右の符号", "tag": "R か L", "z_end": "毛先の高さ", "split": "毛先を割るか"},
    #   "戻り値": []
    # }
    def _side_lock_outer(self, s, tag, z_end, split):
        sh = self.b.params.shoulder
        end = self.b.p(s * 0.088 * sh, -0.075, z_end)
        mid = self.S(0.16, s * 66, 0.030)
        self.lock("side_" + tag,
                  [self.S(0.93, s * 40, 0.012), self.S(0.75, s * 60, 0.028),
                   self.S(0.45, s * 66, 0.030), mid, mid.lerp(end, 0.5) +
                   Vector((s * 0.006, -0.004, 0)), end],
                  0.070 * self.h, profile=PROFILE_LOCK, n=48, split=-s if split else 0.0)


    # {
    #   "責務": { "_side_lock_inner": "耳の後ろ寄りの短い房を作る" },
    #   "処理": ["横から肩の手前へ下ろす"],
    #   "引数": {"s": "左右の符号", "tag": "R か L", "z_end": "外側の房の毛先の高さ"},
    #   "戻り値": []
    # }
    def _side_lock_inner(self, s, tag, z_end):
        sh = self.b.params.shoulder
        self.lock("side_" + tag,
                  [self.S(0.90, s * 56, 0.012), self.S(0.66, s * 70, 0.026),
                   self.S(0.35, s * 74, 0.028), self.S(0.10, s * 72, 0.036),
                   self.b.p(s * 0.092 * sh, -0.045, z_end + 0.05)],
                  0.045 * self.h, n=40)

    # ---------------- 下ろした髪 ----------------
    # {
    #   "責務": { "straight": "下ろした長い後ろ髪を作る" },
    #   "処理": ["3層ぶんの房を順に作る"],
    #   "引数": {"length": "あごから毛先まで下がる量"},
    #   "戻り値": []
    # }
    def straight(self, length):
        z_end = self.head.z0 / self.k - length           # 基準座標の毛先の高さ
        # (本数, 角度の範囲, 半幅, 浮き, 毛先の高さの加算)
        layers = [(15, 80, 0.128, 0.016, 0.00), (13, 90, 0.100, 0.024, 0.040),
                  (8, 108, 0.070, 0.031, 0.100)]
        for li, layer in enumerate(layers):
            for i in range(layer[0]):
                self._straight_lock(li, i, layer, z_end)


    # {
    #   "責務": { "_straight_lock": "長い後ろ髪の房を1本作る" },
    #   "処理": ["角度と毛先の高さを決める", "制御点を作る", "房にする"],
    #   "引数": {"li": "層の番号", "i": "層内の番号", "layer": "本数と角度と半幅と浮きと高さ加算", "z_end": "毛先の基準高さ"},
    #   "戻り値": []
    # }
    def _straight_lock(self, li, i, layer, z_end):
        rng = self.rng
        num, start, w, off, dz = layer
        f = i / (num - 1)
        deg = start + f * (360 - 2 * start) + rng.uniform(-4, 4)
        cy = math.cos(math.radians(deg))
        zend = z_end + dz + rng.uniform(-0.014, 0.014) + 0.05 * max(cy, 0) ** 2
        zend = min(zend, self.head.z0 / self.k - 0.03)
        ctrl = self._straight_ctrl(li, i, deg, off, zend)
        self.lock(self._back_part(f), ctrl, w * self.h * rng.uniform(0.88, 1.12), None, PROFILE_LOCK,
                  n=52, wave=0.006, phase=i * 1.7 + li,
                  split=(rng.choice((-1, 1)) if (i + li) % 5 == 0 and li else 0.0))


    # {
    #   "責務": { "_back_part": "後ろ髪の房の部位名を返す" },
    #   "処理": ["左右の位置で5束に分ける"],
    #   "引数": {"f": "層内の位置 0..1"},
    #   "戻り値": {"name": "部位名"}
    # }
    def _back_part(self, f):
        return "back_%d" % min(int(f * 5), 4)


    # {
    #   "責務": { "_straight_ctrl": "長い後ろ髪の制御点を作る" },
    #   "処理": ["頭に沿わせる", "肩の位置を決める", "毛先を内へ入れる"],
    #   "引数": {"li": "層の番号", "i": "層内の番号", "deg": "角度", "off": "浮き", "zend": "毛先の高さ"},
    #   "戻り値": {"ctrl": "制御点"}
    # }
    def _straight_ctrl(self, li, i, deg, off, zend):
        b = self.b
        sh = b.params.shoulder
        sx, cy = math.sin(math.radians(deg)), math.cos(math.radians(deg))
        front = _smooth((cy + 0.25) / 0.8)               # 前寄りの房は肩の前へ
        x = sx * (0.150 + 0.008 * li) * sh
        y = -cy * (0.120 + 0.008 * li) * (1 - front) - 0.070 * front + 0.012
        ctrl = [self.S(0.975, deg * 0.25 + 135 * (1 - abs(deg - 180) / 180), 0.010),
                self.S(0.89, deg, off), self.S(0.64, deg, off + 0.004),
                self.S(0.36, deg, off + 0.006),
                b.p(x * 0.86, y * 0.90 + 0.006, max(1.215, zend + 0.02))]
        if zend < 1.17:
            ctrl.append(b.p(x, y, (1.215 + zend) / 2))
        ctrl.append(b.p(x * 0.88 + 0.008 * math.sin(i * 2.1), y * 0.88, zend))   # 毛先は少し内へ
        return ctrl

    # {
    #   "責務": { "bob": "ボブの後ろ髪を作る" },
    #   "処理": ["2層ぶんの房を順に作る"],
    #   "引数": {"length": "あごから毛先まで下がる量"},
    #   "戻り値": []
    # }
    def bob(self, length):
        z_end = self.head.z0 - length * self.k
        # (本数, 角度の範囲, 半幅, 浮き, 毛先の持ち上げ)
        layers = [(17, 66, 0.115, 0.017, 0.02), (16, 74, 0.088, 0.026, 0.11)]
        for layer in layers:
            for i in range(layer[0]):
                self._bob_lock(i, layer, z_end)


    # {
    #   "責務": { "_bob_lock": "ボブの房を1本作る" },
    #   "処理": ["角度と毛先の高さを決める", "内へ巻く制御点を作る"],
    #   "引数": {"i": "層内の番号", "layer": "本数と角度と半幅と浮きと持ち上げ", "z_end": "毛先の基準高さ"},
    #   "戻り値": []
    # }
    def _bob_lock(self, i, layer, z_end):
        rng = self.rng
        h = self.h
        num, start, w, off, lift = layer
        f = i / (num - 1)
        deg = start + f * (360 - 2 * start) + rng.uniform(-3.5, 3.5)
        cy = math.cos(math.radians(deg))
        zend = z_end + (lift + rng.uniform(-0.025, 0.025) + 0.10 * max(-cy, 0)) * h
        base = self.S(0.34, deg, off + 0.012)
        tz = min(zend + 0.03 * h, base.z - 0.10 * h)
        low = Vector((base.x * 1.08, self.c.y + (base.y - self.c.y) * 1.08,
                      tz + (base.z - tz) * 0.45))        # 点が詰まると折れるので中間に置く
        tip = Vector((base.x * 0.93, self.c.y + (base.y - self.c.y) * 0.93, tz))
        ctrl = [self.S(0.975, deg * 0.25 + 135 * (1 - abs(deg - 180) / 180), 0.010),
                self.S(0.89, deg, off), self.S(0.63, deg, off + 0.008), base, low, tip]
        self.lock(self._back_part(f), ctrl, w * h * rng.uniform(0.9, 1.1),
                  None, [0.40, 0.82, 1.0, 1.0, 0.95, 0.80, 0.50, 0.05], n=40,
                  head_gap=0.012)

    # ---------------- 結ぶ髪 ----------------
    # {
    #   "責務": { "gather": "生え際と頭頂から結び目へ向かう房を作る" },
    #   "処理": ["根元の位置を並べる", "それぞれ結び目へ房を流す"],
    #   "引数": {"ties": "名前ごとの (角度, 高さ)"},
    #   "戻り値": []
    # }
    def gather(self, ties):
        """生え際と頭頂から結び目へ向かう房。ties: {名前: (角度, u)}。"""
        for deg, u, off in self._gather_roots():
            self._gather_lock(ties, deg, u, off)


    # {
    #   "責務": { "_hairline": "生え際の高さを角度から返す" },
    #   "処理": ["表を補間する"],
    #   "引数": {"a": "角度の絶対値"},
    #   "戻り値": {"u": "高さ"}
    # }
    def _hairline(self, a):
        return float(np.interp(a, [0, 45, 75, 100, 130, 180], [0.80, 0.73, 0.55, 0.42, 0.14, 0.07]))


    # {
    #   "責務": { "_gather_roots": "房の根元の位置を並べる" },
    #   "処理": ["生え際の段を作る", "上の段を作る"],
    #   "引数": {},
    #   "戻り値": {"roots": "角度と高さと浮き"}
    # }
    def _gather_roots(self):
        roots = []
        for i in range(34):
            deg = -180 + 360 * (i + 0.5) / 34
            roots.append((deg, self._hairline(abs(deg)), 0.014))
        for i in range(22):                              # 上の段
            deg = -180 + 360 * (i + 0.2) / 22
            roots.append((deg, min(self._hairline(abs(deg)) + 0.19, 0.94), 0.019))
        return roots


    # {
    #   "責務": { "_gather_lock": "根元1か所から結び目への房を1本作る" },
    #   "処理": ["向かう結び目を選ぶ", "回り込む向きを決める", "房にする"],
    #   "引数": {"ties": "結び目", "deg": "根元の角度", "u": "根元の高さ", "off": "浮き"},
    #   "戻り値": []
    # }
    def _gather_lock(self, ties, deg, u, off):
        rng = self.rng
        if len(ties) == 2:
            key = "L" if deg > 0 else "R"
        else:
            key = next(iter(ties))
        tdeg, tu = ties[key]
        delta = tdeg - deg
        if abs(deg) > 50 and deg * tdeg < 0:             # 反対側の毛は顔側でなく後ろを回す
            delta = (360 - abs(deg) - abs(tdeg)) * math.copysign(1, deg)
        if abs(delta) < 6 and abs(tu - u) < 0.08:
            return
        n = max(7, int(abs(delta) / 22) + 5)
        off += rng.uniform(-0.0015, 0.0015)
        ridge = rng.choice((-0.004, 0.0, 0.006))          # 房ごとの段差
        wide = rng.uniform(0.075, 0.105)
        ctrl = self._gather_ctrl(n, (deg, u), (delta, tu), off, ridge)
        self.lock("wrap_" + key, ctrl, wide * self.h, 0.030 * self.h, PROFILE_WRAP,
                  n=max(28, n * 4), segs=10, drape=False)


    # {
    #   "責務": { "_gather_ctrl": "結び目へ向かう房の制御点を作る" },
    #   "処理": ["角度と高さを進める", "生え際より下を避ける", "後ろほど膨らませる"],
    #   "引数": {"n": "点数", "root": "根元の角度と高さ", "goal": "回る角度と結び目の高さ", "off": "浮き", "ridge": "段差"},
    #   "戻り値": {"ctrl": "制御点"}
    # }
    def _gather_ctrl(self, n, root, goal, off, ridge):
        (deg, u), (delta, tu) = root, goal
        ctrl = []
        for j in range(n):
            t = j / (n - 1)
            a = deg + delta * t
            wa = abs((a + 180) % 360 - 180)
            uu = u + (tu - u) * _smooth(t)
            if t < 0.75:                                 # 生え際より下 (顔や首) を通らない
                uu = max(uu, self._hairline(wa))
            back = _smooth((wa - 60) / 70)
            puff = (0.005 + (0.010 + ridge) * back) * math.sin(math.pi * t) ** 0.8
            ctrl.append(self.S(min(uu, 0.97), a, 0.008 if j == 0 else off + puff))
        return ctrl

    # ---------------- 整理した房 (ツインテール用) ----------------
    # {
    #   "責務": { "clean_bangs": "交差しない太い房の前髪を作る" },
    #   "処理": ["左から右の順に房を作る"],
    #   "引数": {"extra": "前髪を伸ばす量"},
    #   "戻り値": []
    # }
    def clean_bangs(self, extra):
        """太い房を左から右へ順に重ねる。交差しないよう角度の順を保つ。"""
        drop = extra / self.h
        # (毛先の角度, 毛先の高さ u, 半幅/頭, 根元の角度, 浮き)
        for spec in ((-56, 0.36, 0.105, -36, 0.024), (-34, 0.50, 0.125, -20, 0.028),
                     (-12, 0.52, 0.115, -7, 0.032), (9, 0.50, 0.115, 6, 0.029),
                     (31, 0.52, 0.125, 19, 0.033), (55, 0.37, 0.105, 35, 0.025),
                     (-3, 0.46, 0.030, -1, 0.037), (21, 0.47, 0.028, 13, 0.038)):
            self._clean_bang_lock(spec, drop)


    # {
    #   "責務": { "_clean_bang_lock": "整理した前髪の房を1本作る" },
    #   "処理": ["根元から毛先へ房を作る"],
    #   "引数": {"spec": "毛先角度と高さと半幅と根元角度と浮き", "drop": "下げる量"},
    #   "戻り値": []
    # }
    def _clean_bang_lock(self, spec, drop):
        deg, u, w, root, lift = spec
        u = max(u - drop, 0.10)
        self.lock(self._bang_part(deg),
                  [self.S(0.965, root * 0.5, 0.016), self.S(0.905, root, lift),
                   self.S(0.78, (root * 2 + deg) / 3, lift + 0.002),
                   self.S((u + 0.73) / 2, deg * 0.93 + root * 0.07, lift),
                   self.S(u, deg - 3, lift - 0.004)],
                  w * self.h, w * self.h * 0.24, PROFILE_BANG, n=36, drape=False)

    # {
    #   "責務": { "clean_back": "背中の長い髪を作る" },
    #   "処理": ["太い房を横に並べる"],
    #   "引数": {"z_end": "毛先の高さ"},
    #   "戻り値": []
    # }
    def clean_back(self, z_end=0.88):
        """背中の長い髪。太い房を同じ流れで並べる。"""
        num = 7
        for i in range(num):
            self._clean_back_lock(i, num, z_end)


    # {
    #   "責務": { "_clean_back_lock": "背中の太い房を1本作る" },
    #   "処理": ["位置と重ね順を決める", "背中に沿う房にする"],
    #   "引数": {"i": "房の番号", "num": "本数", "z_end": "毛先の高さ"},
    #   "戻り値": []
    # }
    def _clean_back_lock(self, i, num, z_end):
        b, h = self.b, self.h
        x = i / (num - 1) * 2 - 1
        deg = 180 - 56 * x
        z = z_end + 0.06 * x * x + (0.025 if i % 2 else 0.0)
        dy = 0.010 if i % 2 == 0 else 0.0                # 隣と重ね順をそろえる
        ctrl = [self.S(0.50, deg, 0.006), self.S(0.24, deg, 0.026 + dy),
                b.p(x * 0.070, 0.100 + dy, 1.215), b.p(x * 0.100, 0.130 + dy, 1.110),
                b.p(x * 0.125, 0.152 + dy, 1.000), b.p(x * 0.150, 0.170 + dy, (1.0 + z) / 2),
                b.p(x * 0.140, 0.150 + dy, z)]
        self.lock("back_long", ctrl, 0.135 * h, 0.040 * h,
                  [0.55, 0.88, 1.0, 1.0, 0.95, 0.86, 0.72, 0.52, 0.28, 0.015],
                  n=56, wave=0.004, phase=0.4, head_gap=0.010)

    # {
    #   "責務": { "clean_tail": "同じねじりで房を並べた交差しない束を作る" },
    #   "処理": ["芯を作る", "内側と外側の房を並べる"],
    #   "引数": {"key": "結び目の名前", "path_ctrl": "芯の制御点", "length": "長さ", "radius": "束の半径"},
    #   "戻り値": {"core": "芯の点の一覧"}
    # }
    def clean_tail(self, key, path_ctrl, length, radius):
        """結び目から先。芯のまわりに太い房を同じねじりで並べるので交差しない。"""
        core, frames = self._tail_core(path_ctrl, length, radius)
        # (本数, 半径の割合, 半幅/束半径, 長さ, 最初の角度)
        for num, rr, ww, frac, a0 in ((4, 0.25, 0.80, 0.90, 0.0), (7, 0.72, 0.62, 1.0, 0.45)):
            for k in range(num):
                th = a0 + math.tau * k / num
                end = frac - (0.10 if k % 2 else 0.0)
                self._clean_tail_lock(key, core, frames, radius, (rr, ww, th, end))
        return core


    # {
    #   "責務": { "_tail_core": "束の芯の曲線と断面の向きを作る" },
    #   "処理": ["長さを合わせる", "体の外へ押し出す", "なめらかにする"],
    #   "引数": {"path_ctrl": "制御点", "length": "長さ", "radius": "束の半径"},
    #   "戻り値": {"result": "芯の点と各点の向き"}
    # }
    def _tail_core(self, path_ctrl, length, radius):
        n = 48
        core = mb.catmull(path_ctrl, n)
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
        return core, mb._frames(core, (1, 0, 0))


    # {
    #   "責務": { "_core_at": "芯の途中の点と放射方向を返す" },
    #   "処理": ["芯を補間する", "角度から外向きを作る"],
    #   "引数": {"core": "芯の点", "frames": "各点の向き", "s": "芯上の位置 0..1", "ang": "角度"},
    #   "戻り値": {"result": "点と外向き"}
    # }
    def _core_at(self, core, frames, s, ang):
        n = len(core)
        idx = s * (n - 1)
        i0 = min(int(idx), n - 2)
        p = core[i0].lerp(core[i0 + 1], idx - i0)
        _t, a, b_ = frames[i0]
        return p, a * math.cos(ang) + b_ * math.sin(ang)


    # {
    #   "責務": { "_clean_tail_lock": "交差しない束の房を1本作る" },
    #   "処理": ["芯のまわりをねじりながら制御点を置く", "房にする"],
    #   "引数": {"key": "結び目の名前", "core": "芯", "frames": "向き", "radius": "束の半径", "spec": "半径割合と幅と角度と長さ"},
    #   "戻り値": []
    # }
    def _clean_tail_lock(self, key, core, frames, radius, spec):
        rr, ww, th, end = spec

        # {
        #   "責務": { "env": "束の半径の形を返す" },
        #   "処理": ["根元を絞り毛先へ細める"],
        #   "引数": {"s": "位置 0..1"},
        #   "戻り値": {"r": "割合"}
        # }
        def env(s):
            if s < 0.35:
                return 0.20 + 0.80 * _smooth(s / 0.35)
            return 1.0 - 0.55 * _smooth((s - 0.50) / 0.50)

        ctrl, outs = [], []
        for j in range(10):
            q = j / 9 * end
            p, radial = self._core_at(core, frames, q, th + 0.55 * q)
            flick = radius * 0.22 * _smooth((q / end - 0.75) / 0.25) * rr
            ctrl.append(p + radial * (radius * rr * env(q) + flick))
            outs.append(radial)
        self.lock("tail_" + key, ctrl, radius * ww, radius * ww * 0.42, PROFILE_TAIL,
                  n=48, segs=12, drape=False, outward=mb.catmull(outs, 48))

    # {
    #   "責務": { "shell": "頭を覆う一枚のなめらかな髪を作る" },
    #   "処理": ["髪の土台を作る", "結び目へ集まる溝と膨らみを付ける"],
    #   "引数": {"mat": "材質", "ties": "結び目", "name": "名前"},
    #   "戻り値": {"ob": "オブジェクト"}
    # }
    def shell(self, mat, ties, name):
        """頭を覆う一枚のなめらかな髪。結び目へ集まるゆるい溝で毛の流れを出す。"""
        ob = mb.hair_cap(self.head, mat, off=0.017, front=0.80, side=0.42, back=0.08, name=name)
        dirs = {1 if t[0] > 0 else -1: (self.S(t[1], t[0], 0.0) - self.c).normalized()
                for t in ties.values()}
        for v in ob.data.vertices:
            self._groove_vertex(v, dirs)
        return ob


    # {
    #   "責務": { "_groove_vertex": "土台の頂点1つに溝と膨らみを付ける" },
    #   "処理": ["結び目まわりの角度を求める", "溝と膨らみの量を足す"],
    #   "引数": {"v": "頂点", "dirs": "左右の結び目の方向"},
    #   "戻り値": []
    # }
    def _groove_vertex(self, v, dirs):
        d = (v.co - self.c).normalized()
        td = dirs[1 if v.co.x >= self.c.x else -1]
        a = td.orthogonal().normalized()
        phi = math.atan2(d.dot(td.cross(a)), d.dot(a))
        away = d.angle(td)
        back = _smooth((d.y + 0.35) / 0.8)              # 前髪の下は平らなまま
        fade = _smooth((away - 0.15) / 0.5) * _smooth(abs(v.co.x - self.c.x) / (0.12 * self.h))
        ridge = math.cos(phi * 11) * 0.0022 + math.cos(phi * 5 + 1.3) * 0.0016
        puff = 0.010 * back * math.sin(min(away, math.pi * 0.8) / 0.8)
        v.co += d * ((ridge * fade * (0.4 + 0.6 * back) + puff) * self.hk)

    # {
    #   "責務": { "tail": "結び目から先のふわっとした房の束を作る" },
    #   "処理": ["芯を作る", "3層の房を乱数でばらして並べる"],
    #   "引数": {"key": "結び目の名前", "tie": "結び目の位置", "path_ctrl": "芯の制御点", "length": "長さ", "radius": "束の半径"},
    #   "戻り値": {"core": "芯の点の一覧"}
    # }
    def tail(self, key, tie, path_ctrl, length, radius):
        """結び目から先の房の束。path_ctrl: 中心線の制御点。"""
        core, frames = self._tail_core(path_ctrl, length, radius)
        # (本数, 半径の割合, 半幅/束半径, 長さの範囲)
        for num, rr, ww, lr in ((5, 0.30, 0.66, (0.80, 0.95)), (9, 0.78, 0.50, (0.76, 1.0)),
                                (6, 1.10, 0.30, (0.55, 0.90))):
            a0 = self.rng.uniform(0, 6.3)
            for k in range(num):
                self._tail_lock(key, core, frames, radius, (num, rr, ww, lr, a0), k)
        return core


    # {
    #   "責務": { "_tail_lock": "束の房を1本作る" },
    #   "処理": ["角度と長さとねじりを乱数で決める", "制御点を置く", "房にする"],
    #   "引数": {"key": "結び目の名前", "core": "芯", "frames": "向き", "radius": "束の半径", "layer": "本数と半径割合と幅と長さ範囲と開始角", "k": "層内の番号"},
    #   "戻り値": []
    # }
    def _tail_lock(self, key, core, frames, radius, layer, k):
        rng = self.rng
        num, rr, ww, lr, a0 = layer
        th = a0 + math.tau * k / num + rng.uniform(-0.2, 0.2)
        frac = 1.0 if (rr > 0.7 and rr < 1.0 and k == 0) else rng.uniform(*lr)
        twist = rng.uniform(-0.2, 0.7)
        ctrl, outs = self._tail_ctrl(core, frames, radius, (rr, th, frac, twist))
        N = 42
        outward = mb.catmull(outs, N)
        self.lock("tail_" + key, ctrl, radius * ww * rng.uniform(0.85, 1.15),
                  radius * ww * 0.55, PROFILE_TAIL, n=N, segs=12, drape=False,
                  outward=outward, split=(rng.choice((-1, 1)) if k % 4 == 1 else 0.0))


    # {
    #   "責務": { "_tail_ctrl": "束の房の制御点と外向きを作る" },
    #   "処理": ["芯のまわりにねじる", "毛先をはねさせて揺らす"],
    #   "引数": {"core": "芯", "frames": "向き", "radius": "束の半径", "spec": "半径割合と角度と長さとねじり"},
    #   "戻り値": {"result": "制御点と外向き"}
    # }
    def _tail_ctrl(self, core, frames, radius, spec):
        rr, th, frac, twist = spec

        # {
        #   "責務": { "env": "束の半径の形を返す" },
        #   "処理": ["根元を絞り毛先へ細める"],
        #   "引数": {"s": "位置 0..1"},
        #   "戻り値": {"r": "割合"}
        # }
        def env(s):
            if s < 0.35:
                return 0.18 + 0.82 * _smooth(s / 0.35)
            return 1.0 - 0.45 * _smooth((s - 0.55) / 0.45)

        ctrl, outs = [], []
        m = 10
        for j in range(m):
            s = j / (m - 1) * frac
            p, radial = self._core_at(core, frames, s, th + twist * s * 2.2)
            r = radius * rr * env(s)
            flick = radius * 0.55 * _smooth((s / frac - 0.72) / 0.28) * (rr - 0.3)
            wav = radius * 0.16 * math.sin(s * 9 + th * 2) * s
            ctrl.append(p + radial * (r + flick + wav))
            outs.append(radial)
        return ctrl, outs


# ====================================================================
# 組み立て
# ====================================================================
# {
#   "責務": { "_uv": "頭の軸まわりの UV を付ける" },
#   "処理": ["面ごとに角度を求める", "高さと合わせて書き込む"],
#   "引数": {"ob": "対象", "center": "頭の中心", "z_lo": "下端", "z_hi": "上端"},
#   "戻り値": []
# }
def _uv(ob, center, z_lo, z_hi):
    """横 = 頭の軸まわりの角度、縦 = 高さ。"""
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        us = _face_angles(me, poly, center)
        for li, u in zip(poly.loop_indices, us):
            v = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (u, (v.z - z_lo) / (z_hi - z_lo))


# {
#   "責務": { "_face_angles": "面の各角の横 UV を求める" },
#   "処理": ["角度を 0..1 にする", "継ぎ目をまたぐ面は揃える"],
#   "引数": {"me": "メッシュ", "poly": "面", "center": "頭の中心"},
#   "戻り値": {"us": "横 UV の一覧"}
# }
def _face_angles(me, poly, center):
    us = []
    for li in poly.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co
        us.append(math.atan2(v.x - center.x, -(v.y - center.y)) / math.tau + 0.5)
    if max(us) - min(us) > 0.5:
        us = [u + 1 if u < 0.5 else u for u in us]
    return us


# {
#   "責務": { "_build_part": "房をまとめて1オブジェクトにする" },
#   "処理": ["面を組む", "材質を分ける", "頂点属性と UV を付ける", "骨用の経路を残す"],
#   "引数": {"name": "名前", "locks": "房の一覧", "mat": "材質", "dark": "暗い材質"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def _build_part(name, locks, mat, dark=None):
    """房をまとめて 1 オブジェクトにする。ボーン用に頂点属性と経路を残す。"""
    verts, faces, along, ids, chains = [], [], [], [], []
    for li, (rings, path) in enumerate(locks):
        _add_lock_mesh(verts, faces, along, ids, li, rings)
        chains.append(_lock_chain(path))
    ob = mb.new_object(name, verts, faces, mat)
    me = ob.data
    if dark:
        _set_dark_locks(me, dark, ids)
    me.attributes.new("lock_t", "FLOAT", "POINT").data.foreach_set("value", along)
    me.attributes.new("lock_id", "INT", "POINT").data.foreach_set("value", ids)
    _set_lock_uv(me, locks, ids, along)
    ob["hair_chains"] = json.dumps(chains)
    return ob


# {
#   "責務": { "_add_lock_mesh": "房1本の頂点と面を足す" },
#   "処理": ["輪を並べる", "側面を張る", "両端をふさぐ"],
#   "引数": {"verts": "頂点", "faces": "面", "along": "根元からの割合", "ids": "房番号", "li": "この房の番号", "rings": "断面の輪"},
#   "戻り値": []
# }
def _add_lock_mesh(verts, faces, along, ids, li, rings):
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
        _cap_lock_end(verts, faces, base + ring_i * m, rings[ring_i], rev)
        along.append(t)
        ids.append(li)


# {
#   "責務": { "_cap_lock_end": "房の端を中心点でふさぐ" },
#   "処理": ["中心の頂点を足して三角面を張る"],
#   "引数": {"verts": "頂点", "faces": "面", "start": "端の輪の先頭番号", "ring": "端の輪", "rev": "面の向きを反転するか"},
#   "戻り値": []
# }
def _cap_lock_end(verts, faces, start, ring, rev):
    m = len(ring)
    c = len(verts)
    verts.append(sum(ring, Vector()) / m)
    for k in range(m):
        f = (start + k, start + (k + 1) % m, c)
        faces.append(f[::-1] if rev else f)


# {
#   "責務": { "_lock_chain": "骨を作るための経路を9点にする" },
#   "処理": ["芯から等間隔に拾って丸める"],
#   "引数": {"path": "房の芯"},
#   "戻り値": {"chain": "9点の座標"}
# }
def _lock_chain(path):
    step = [path[round(i * (len(path) - 1) / 8)] for i in range(9)]
    return [[round(v, 5) for v in p] for p in step]


# {
#   "責務": { "_set_dark_locks": "房の一部を暗い材質にする" },
#   "処理": ["3本に1本を暗くする"],
#   "引数": {"me": "メッシュ", "dark": "暗い材質", "ids": "頂点の房番号"},
#   "戻り値": []
# }
def _set_dark_locks(me, dark, ids):
    me.materials.append(dark)
    for p in me.polygons:
        p.material_index = int(ids[p.vertices[0]] % 3 == 1)


# {
#   "責務": { "_set_lock_uv": "房ごとの UV を付ける" },
#   "処理": ["断面の位置を横、根元からの割合を縦にする"],
#   "引数": {"me": "メッシュ", "locks": "房の一覧", "ids": "頂点の房番号", "along": "根元からの割合"},
#   "戻り値": []
# }
def _set_lock_uv(me, locks, ids, along):
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        vi = [me.loops[li].vertex_index for li in poly.loop_indices]
        offs = [_ring_offset(locks, ids, v) for v in vi]     # (房内の番号, 段)
        ks = [k for k, _ in offs if k is not None]
        seam = ks and max(ks) - min(ks) > offs[0][1] // 2
        for li, v, (k, m) in zip(poly.loop_indices, vi, offs):
            x = 0.25 if k is None else (k + m if seam and k < m // 2 else k) / m
            uvl.data[li].uv = (x, along[v])


# {
#   "責務": { "_ring_offset": "頂点が断面の何番目かを返す" },
#   "処理": ["房の先頭番号との差を取る", "端の中心点は None にする"],
#   "引数": {"locks": "房の一覧", "ids": "頂点の房番号", "v": "頂点番号"},
#   "戻り値": {"result": "断面内の番号と点数"}
# }
def _ring_offset(locks, ids, v):
    rings, _ = locks[ids[v]]
    m = len(rings[0])
    first = sum(len(r[0]) * len(r[0][0]) + 2 for r in locks[:ids[v]])
    o = v - first
    return (o % m, m) if o < len(rings) * m else (None, m)


# {
#   "責務": { "_band": "結び目のリングを作る" },
#   "処理": ["中心の円を作る", "断面の楕円を回して面を張る"],
#   "引数": {"name": "名前", "center": "中心", "axis": "軸", "radius": "半径", "mat": "材質"},
#   "戻り値": {"ob": "オブジェクト"}
# }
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


# {
#   "責務": { "make_hair": "髪型を作る" },
#   "処理": ["指定を解決する", "材質を作る", "前側と後ろ側の房を作る", "オブジェクトにする", "線と結び目を付ける"],
#   "引数": {"body": "素体", "head": "頭", "style": "髪型", "color": "色", "length": "長さ", "bangs": "前髪を作るか", "bang_length": "前髪を伸ばす量", "side_locks": "触角を作るか", "seed": "乱数の種", "band_color": "結び目の色", "outline": "輪郭線を付けるか", "name": "コレクション名"},
#   "戻り値": {"made": "オブジェクト一覧"}
# }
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
    k = body.k
    z_lo, z_hi = head.z0 - 0.55 * k, head.z0 + head.h * 1.10
    mat, looks = _hair_materials(name, (base, shadow, tip, ring), head, z_lo, z_hi, seed)
    ties = TIES.get(style, {})
    clean = style == "twintail"
    with mb.group(name):
        if bangs:
            (H.clean_bangs if clean else H.bangs)(bang_length)
        if side_locks:
            _add_side_hair(H, style)
        rings = _add_back_hair(H, style, length, ties)
        made = _build_parts(H, name, mat, looks, z_lo, z_hi)
        made.append(_build_cap(H, name, mat, ties, clean, z_lo, z_hi))
        line = _set_line_props(made, shadow, body)
        _add_bands(made, name, rings, band_color, body)
        if outline:
            _add_outlines(made, line)
    return made


# {
#   "責務": { "_hair_materials": "土台用と房用の材質を作る" },
#   "処理": ["全体の画像の材質を作る", "房の種類ごとの材質を作る"],
#   "引数": {"name": "名前", "colors": "基本と影と毛先と輪の色", "head": "頭", "z_lo": "下端", "z_hi": "上端", "seed": "乱数の種"},
#   "戻り値": {"result": "土台の材質と房の材質の表"}
# }
def _hair_materials(name, colors, head, z_lo, z_hi, seed):
    base, shadow, tip, ring = colors
    img = _texture(name + "Tex", base, tip, ring, z_lo, z_hi, head.z0 + 0.835 * head.h, head.h, seed)
    mat = mb.toon(name + "Mat", base, shadow, image=img, edge=0.06, soft=0.035)
    looks = {}                   # 部位の種類 -> (明るい房の材質, 暗い房の材質)
    for kind, gloss in (("front", 0.36), ("tail", 0.24), ("flat", None)):
        looks[kind] = _lock_materials(name, kind, gloss, colors, seed)
    return mat, looks


# {
#   "責務": { "_lock_materials": "1種類の房の材質を明暗2つ作る" },
#   "処理": ["色を暗くした画像を作る", "材質にする"],
#   "引数": {"name": "名前", "kind": "部位の種類", "gloss": "ツヤの高さ", "colors": "4色", "seed": "乱数の種"},
#   "戻り値": {"pair": "明るい材質と暗い材質"}
# }
def _lock_materials(name, kind, gloss, colors, seed):
    base, shadow, tip, ring = colors
    dim = lambda c, f: tuple(int(v * f) for v in c)
    pair = []
    for i, f in enumerate((1.0, 0.92)):
        tex = _lock_texture(f"{name}Lock_{kind}{i}", dim(base, f), dim(tip, f), ring, gloss,
                            seed + 11 * i)
        pair.append(mb.toon(f"{name}Lock_{kind}{i}", dim(base, f), dim(shadow, f), image=tex,
                            edge=0.06, soft=0.30))
    return tuple(pair)


# {
#   "責務": { "_add_side_hair": "髪型に合わせた触角を作る" },
#   "処理": ["毛先の高さと房の有無を決めて作る"],
#   "引数": {"H": "房の入れ物", "style": "髪型"},
#   "戻り値": []
# }
def _add_side_hair(H, style):
    clean = style == "twintail"
    H.face_locks({"straight": 1.075, "bob": 1.245}.get(style, 1.165),
                 inner=style != "bob" and not clean, split=not clean)


# {
#   "責務": { "_add_back_hair": "髪型に合わせた後ろ髪を作る" },
#   "処理": ["下ろす髪型は房を作る", "結ぶ髪型は結び髪を作る"],
#   "引数": {"H": "房の入れ物", "style": "髪型", "length": "長さ", "ties": "結び目"},
#   "戻り値": {"rings": "結び目のリングの情報"}
# }
def _add_back_hair(H, style, length, ties):
    if style == "straight":
        H.straight(length)
    elif style == "bob":
        H.bob(length)
    else:
        return _add_tied_hair(H, style, length, ties)
    return []


# {
#   "責務": { "_add_tied_hair": "結ぶ髪型の後ろ髪と房の束を作る" },
#   "処理": ["背中か結び目への房を作る", "結び目ごとの束を作る"],
#   "引数": {"H": "房の入れ物", "style": "髪型", "length": "長さ", "ties": "結び目"},
#   "戻り値": {"rings": "結び目のリングの情報"}
# }
def _add_tied_hair(H, style, length, ties):
    clean = style == "twintail"
    if clean:
        H.clean_back()
    else:
        H.gather(ties)
    return [_add_tail(H, style, length, key, deg, u) for key, (deg, u) in ties.items()]


# {
#   "責務": { "_add_tail": "結び目1か所の房の束を作る" },
#   "処理": ["結び目を置く", "束の形を決めて作る"],
#   "引数": {"H": "房の入れ物", "style": "髪型", "length": "長さ", "key": "結び目の名前", "deg": "角度", "u": "高さ"},
#   "戻り値": {"ring": "名前と位置と軸と半径"}
# }
def _add_tail(H, style, length, key, deg, u):
    s = 1 if math.sin(math.radians(deg)) >= 0 else -1
    tie = H.S(u, deg, 0.026)
    L = length * H.b.k
    ctrl, radius = _tail_path(H, style, tie, s)
    core = (H.clean_tail(key, ctrl, L, radius) if style == "twintail"
            else H.tail(key, tie, ctrl, L, radius))
    return key, core[2], core[4] - core[0], radius * 0.40


# {
#   "責務": { "_tail_path": "束の芯の制御点と半径を髪型ごとに返す" },
#   "処理": ["髪型で形を選ぶ"],
#   "引数": {"H": "房の入れ物", "style": "髪型", "tie": "結び目の位置", "s": "左右の符号"},
#   "戻り値": {"result": "制御点と半径"}
# }
def _tail_path(H, style, tie, s):
    if style == "twintail":
        return _twintail_path(tie, s), 0.175 * H.h
    if style == "ponytail":
        return _ponytail_path(tie), 0.21 * H.h
    return _sidetail_path(H.b, tie, s), 0.145 * H.h


# {
#   "責務": { "_twintail_path": "ツインテールの芯の制御点を作る" },
#   "処理": ["外へ出してから下へ垂らす"],
#   "引数": {"tie": "結び目の位置", "s": "左右の符号"},
#   "戻り値": {"ctrl": "制御点"}
# }
def _twintail_path(tie, s):
    return [tie, tie + Vector((s * 0.055, 0.012, 0.022)),
            tie + Vector((s * 0.105, 0.024, -0.045)),
            tie + Vector((s * 0.115, 0.028, -0.17)),
            tie + Vector((s * 0.105, 0.015, -0.30)),
            tie + Vector((s * 0.135, 0.000, -0.42))]


# {
#   "責務": { "_ponytail_path": "ポニーテールの芯の制御点を作る" },
#   "処理": ["後ろへ出してから下へ垂らす"],
#   "引数": {"tie": "結び目の位置"},
#   "戻り値": {"ctrl": "制御点"}
# }
def _ponytail_path(tie):
    return [tie, tie + Vector((0, 0.065, 0.030)), tie + Vector((0, 0.125, -0.02)),
            tie + Vector((0.004, 0.135, -0.15)),
            tie + Vector((-0.006, 0.105, -0.29)),
            tie + Vector((0.012, 0.115, -0.40))]


# {
#   "責務": { "_sidetail_path": "サイドテールの芯の制御点を作る" },
#   "処理": ["肩の前へ垂らす"],
#   "引数": {"b": "素体", "tie": "結び目の位置", "s": "左右の符号"},
#   "戻り値": {"ctrl": "制御点"}
# }
def _sidetail_path(b, tie, s):
    sh = b.params.shoulder
    return [tie, tie + Vector((s * 0.035, -0.008, -0.022)),
            b.p(s * 0.112 * sh, -0.030, 1.215),
            b.p(s * 0.100 * sh, -0.095, 1.150),
            b.p(s * 0.093 * sh, -0.105, 1.040),
            b.p(s * 0.112 * sh, -0.098, 0.950)]


# {
#   "責務": { "_build_parts": "部位ごとの房をオブジェクトにする" },
#   "処理": ["前髪と横髪は頭の UV に貼り替える", "他は房の材質を使う", "部位名を記録する"],
#   "引数": {"H": "房の入れ物", "name": "名前", "mat": "土台の材質", "looks": "房の材質", "z_lo": "下端", "z_hi": "上端"},
#   "戻り値": {"made": "オブジェクト一覧"}
# }
def _build_parts(H, name, mat, looks, z_lo, z_hi):
    made = []
    for part, locks in H.parts.items():
        if part.startswith(("bangs", "side")):
            ob = _build_part(f"{name}_{part}", locks, mat)
            ob.data.uv_layers.remove(ob.data.uv_layers["UVMap"])
            _uv(ob, H.c, z_lo, z_hi)
        else:
            ob = _build_part(f"{name}_{part}", locks,
                             looks["tail" if part.startswith(("tail", "back_long")) else "flat"][0])
        made.append(ob)
        ob["hair_part"] = part
    return made


# {
#   "責務": { "_build_cap": "頭を覆う土台の髪を作る" },
#   "処理": ["整理した髪型は溝付き、他は素の土台にする", "UV を付ける"],
#   "引数": {"H": "房の入れ物", "name": "名前", "mat": "材質", "ties": "結び目", "clean": "整理した髪型か", "z_lo": "下端", "z_hi": "上端"},
#   "戻り値": {"cap": "オブジェクト"}
# }
def _build_cap(H, name, mat, ties, clean, z_lo, z_hi):
    cap = (H.shell(mat, ties, name + "_cap") if clean else
           mb.hair_cap(H.head, mat, off=0.011, front=0.80, side=0.42, back=0.09,
                       name=name + "_cap"))
    _uv(cap, H.c, z_lo, z_hi)
    return cap


# {
#   "責務": { "_set_line_props": "輪郭線の太さと色を記録する" },
#   "処理": ["影色から線の色を作る", "各オブジェクトに持たせる"],
#   "引数": {"made": "オブジェクト一覧", "shadow": "影色", "body": "素体"},
#   "戻り値": {"line": "線の色"}
# }
def _set_line_props(made, shadow, body):
    line = tuple(int(c * f) for c, f in zip(shadow, (0.58, 0.50, 0.62)))
    for ob in made:
        ob["line"] = 0.00085 * body.hk
        ob["line_color"] = list(line)
    return line


# {
#   "責務": { "_add_bands": "結び目のリングを付ける" },
#   "処理": ["材質を作って結び目ごとに置く"],
#   "引数": {"made": "オブジェクト一覧 (追加する)", "name": "名前", "rings": "結び目の情報", "band_color": "色", "body": "素体"},
#   "戻り値": []
# }
def _add_bands(made, name, rings, band_color, body):
    if not rings:
        return
    bm_ = mb.toon(name + "Band", band_color)
    for key, c, axis, r in rings:
        o = _band(f"{name}_band_{key}", c, axis, r, bm_)
        o["line"] = 0.0009 * body.hk
        made.append(o)


# {
#   "責務": { "_add_outlines": "髪の輪郭線を付ける" },
#   "処理": ["記録した太さと色で付ける"],
#   "引数": {"made": "オブジェクト一覧", "line": "既定の線の色"},
#   "戻り値": []
# }
def _add_outlines(made, line):
    for ob in made:
        mb.outline(ob, ob["line"], tuple(int(v) for v in ob.get("line_color", line)))


# {
#   "責務": { "add_bones": "髪の揺れ物ボーンを作って重みを付ける" },
#   "処理": ["アーマチュアを作る", "頭の骨を置く", "部位ごとの骨の鎖を作る", "重みを付ける"],
#   "引数": {"parts": "髪のオブジェクト", "segments": "鎖の分割数", "name": "アーマチュア名"},
#   "戻り値": {"rig": "アーマチュア"}
# }
def add_bones(parts, segments=4, name="HairRig"):
    """部位 (bangs_* / side_* / back_* / tail_*) ごとに骨の鎖を作り、重みを付ける。

    根元は "head" 骨に固定し、毛先へ行くほど鎖の骨に従う。返り値はアーマチュア。
    PMX 用の剛体やジョイントは含まない。wrap と cap は head 骨に固定する。
    mb.export_glb はメッシュ専用でアーマチュアを書き出せないので、GLB は add_bones の前に書き出す。
    """
    rig = _new_rig(name)
    arm = rig.data
    meshes = [o for o in parts if o.type == "MESH"]
    head_b = _add_head_bone(arm, meshes)
    plan = [_add_chain_bones(arm, ob, head_b, segments) for ob in meshes]
    bpy.ops.object.mode_set(mode="OBJECT")
    for ob, t0, names in plan:
        _bind_part(ob, t0, names, rig)
    return rig


# {
#   "責務": { "_new_rig": "空のアーマチュアを作って編集状態にする" },
#   "処理": ["オブジェクトを作る", "編集モードに入る"],
#   "引数": {"name": "名前"},
#   "戻り値": {"rig": "アーマチュア"}
# }
def _new_rig(name):
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    return rig


# {
#   "責務": { "_add_head_bone": "頭の骨を置く" },
#   "処理": ["土台の髪の中心に縦の骨を作る"],
#   "引数": {"arm": "アーマチュアのデータ", "meshes": "髪のメッシュ"},
#   "戻り値": {"head_b": "頭の骨"}
# }
def _add_head_bone(arm, meshes):
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices if o.name.endswith("_cap")]
    c = sum(pts, Vector()) / len(pts) if pts else Vector((0, 0, 1.38))
    head_b = arm.edit_bones.new("head")
    head_b.head, head_b.tail = c - Vector((0, 0, 0.09)), c + Vector((0, 0, 0.04))
    return head_b


# {
#   "責務": { "_add_chain_bones": "1部位の骨の鎖を作る" },
#   "処理": ["房の経路を平均する", "関節の位置を決める", "骨を順につなぐ"],
#   "引数": {"arm": "アーマチュアのデータ", "ob": "部位", "head_b": "頭の骨", "segments": "分割数"},
#   "戻り値": {"plan": "部位と鎖の始点と骨名"}
# }
def _add_chain_bones(arm, ob, head_b, segments):
    part = ob.get("hair_part", "")
    if "hair_chains" not in ob or part.startswith("wrap"):
        return ob, None, []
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
    return ob, start / 8, names


# {
#   "責務": { "_bind_part": "部位に重みとアーマチュアを付ける" },
#   "処理": ["頂点グループを作る", "重みを塗る", "モディファイアを先頭に置く", "親にする"],
#   "引数": {"ob": "部位", "t0": "鎖の始点の割合", "names": "骨名", "rig": "アーマチュア"},
#   "戻り値": []
# }
def _bind_part(ob, t0, names, rig):
    nv = len(ob.data.vertices)
    groups = [ob.vertex_groups.new(name=n) for n in ["head"] + names]
    if not names:
        groups[0].add(range(nv), 1.0, "REPLACE")
    else:
        _paint_chain_weights(ob, t0, len(names), groups)
    mod = ob.modifiers.new("Rig", "ARMATURE")
    mod.object = rig
    while ob.modifiers[0] != mod:                       # 輪郭線より前に
        ob.modifiers.move(ob.modifiers.find(mod.name), 0)
    ob.parent = rig


# {
#   "責務": { "_paint_chain_weights": "根元からの割合に応じて鎖の重みを塗る" },
#   "処理": ["隣り合う2本の骨で分ける"],
#   "引数": {"ob": "部位", "t0": "鎖の始点の割合", "count": "鎖の骨数", "groups": "頂点グループ"},
#   "戻り値": []
# }
def _paint_chain_weights(ob, t0, count, groups):
    t = [0.0] * len(ob.data.vertices)
    ob.data.attributes["lock_t"].data.foreach_get("value", t)
    for i, v in enumerate(t):
        x = (v - t0) / (1 - t0) * count                  # 0=鎖の始点
        x = min(max(x + 0.5, 0.0), count)
        lo = int(x)
        f = x - lo
        groups[lo].add([i], 1 - f, "REPLACE")
        if f > 0 and lo + 1 < len(groups):
            groups[lo + 1].add([i], f, "REPLACE")


# {
#   "責務": { "inside_ratio": "房の頂点が頭や体に食い込んだ割合を調べる" },
#   "処理": ["当たり判定を作る", "部位ごとに数える"],
#   "引数": {"parts": "髪のオブジェクト", "body": "素体", "head": "頭", "tol": "許容する深さ"},
#   "戻り値": {"out": "部位ごとの割合"}
# }
def inside_ratio(parts, body, head, tol=0.0015):
    """房の頂点が頭や体に tol より深く入っている割合。{部位: 割合}。"""
    H = _Hair(body, head, 0)
    out = {}
    for o in parts:
        if o.type != "MESH" or "hair_chains" not in o:
            continue
        bad = sum(_is_inside(H, v.co, tol) for v in o.data.vertices)
        out[o["hair_part"]] = round(bad / len(o.data.vertices), 4)
    return out


# {
#   "責務": { "_is_inside": "点が頭か体の内側に深く入っているか判定する" },
#   "処理": ["最も近い面の裏側かを見る"],
#   "引数": {"H": "当たり判定を持つ入れ物", "p": "点", "tol": "許容する深さ"},
#   "戻り値": {"inside": "入っていれば True"}
# }
def _is_inside(H, p, tol):
    for bvh in (H.head_bvh, H.body_bvh):
        loc, n, _, dist = bvh.find_nearest(p, 0.05)
        if loc is not None and dist > tol and (p - loc).dot(n) < 0:
            return True
    return False


# ====================================================================
# 試験
# ====================================================================
OUT = os.path.join(HERE, "output", "hq", "hair")
TEST_COLOR = {"straight": "black", "bob": "brown", "twintail": "blue",
              "sidetail": "blonde", "ponytail": "pink"}


# {
#   "責務": { "test": "髪型1つを試験する" },
#   "処理": ["場面を作る", "髪を作って調べる", "画像を撮る", "必要なら GLB と骨を出す"],
#   "引数": {"style": "髪型", "glb": "GLB を出すか", "color": "色", "views": "撮る向き"},
#   "戻り値": []
# }
def test(style, glb=False, color=None, views=("front", "angle", "side", "back")):
    import time
    b, head, inner = _test_scene()
    t0 = time.time()
    parts = make_hair(b, head, style, color or TEST_COLOR[style])
    t1 = time.time()
    bpy.context.view_layer.update()
    print(f"RESULT {style}: {t1 - t0:.1f}s objects {len(parts)} "
          f"verts {sum(len(o.data.vertices) for o in parts)}")
    print("RESULT inside", inside_ratio(parts, b, head))
    print("RESULT nonmanifold", mb.check(parts))
    del inner
    _test_shots(style, head, views)
    if glb:
        _test_export(style, parts)


# {
#   "責務": { "_test_scene": "試験用の素体と頭を作る" },
#   "処理": ["場面を初期化する", "素体と頭と下着を作る"],
#   "引数": {},
#   "戻り値": {"result": "素体と頭と下着"}
# }
def _test_scene():
    mb.reset(samples=6, threads=1)
    b = mb.Body()
    head = mb.Head(b, mb.face_texture("Face", iris=(90, 140, 215)))
    inner = mb.skin_layer(b, "Inner", mb.toon("InnerMat", (245, 245, 250)), 0.74, 1.10,
                          x_max=0.09)
    mb.outline_all()
    return b, head, inner


# {
#   "責務": { "_test_shots": "試験画像を撮って1枚に並べる" },
#   "処理": ["向きごとに撮る", "横に並べる", "途中の画像を消す"],
#   "引数": {"style": "髪型", "head": "頭", "views": "向き"},
#   "戻り値": []
# }
def _test_shots(style, head, views):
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


# {
#   "責務": { "_test_export": "試験の GLB と骨を出す" },
#   "処理": ["GLB を書き出す", "骨を作る"],
#   "引数": {"style": "髪型", "parts": "髪"},
#   "戻り値": []
# }
def _test_export(style, parts):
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
