# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
# 履き物を作る。足の肌の点から断面の凸包を測り、その外側に甲・底を作るので足が突き抜けない。
# 部品の登録は outfit_parts/legwear_parts.py。地面は z = 0。
import math

import numpy as np
from mathutils import Vector

import outfit_templates as T
from legwear import is_skin

K = 46                      # 前後の断面の数
N = 14                      # 断面の片側の点数
CLEAR = 0.0042              # 足と甲の間のすき間 (靴下が入る)


# {
#   "責務": {"skin_points": "脚の肌の面を細かい点にする"},
#   "処理": ["肌の三角形を選ぶ", "重心座標で点を打つ"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": {"pts": "(N, 3) の点"}
# }
def skin_points(f):
    me = f.body.data
    skin = {i for i, m in enumerate(me.materials) if is_skin(m)}
    me.calc_loop_triangles()
    co = np.array([v.co for v in me.vertices])
    tri = np.array([t.vertices[:] for t in me.loop_triangles if t.material_index in skin])
    tri = tri[co[tri][:, :, 2].min(1) < f.z(0.65)]
    w = np.array([(i, j, 6 - i - j) for i in range(7) for j in range(7 - i)]) / 6
    return np.einsum("kc,tcd->tkd", w, co[tri]).reshape(-1, 3)


# {
#   "責務": {"hull": "2D の点の凸包を返す"},
#   "処理": ["座標順に並べて上下を作る"],
#   "引数": {"p": "(N, 2) の点"},
#   "戻り値": {"h": "凸包の点 (反時計回り)"}
# }
def hull(p):
    pts = sorted(set(map(tuple, np.round(p, 5))))

    # {
    #   "責務": {"half": "片側の列を作る"},
    #   "処理": ["へこむ点を除きながら積む"],
    #   "引数": {"seq": "並んだ点"},
    #   "戻り値": {"h": "片側の点"}
    # }
    def half(seq):
        h = []
        for q in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]

    return np.array(half(pts) + half(pts[::-1]))


# {
#   "責務": {"reach": "中心から向き d に凸包の縁まで測る"},
#   "処理": ["各辺との交点の最も遠いものを取る"],
#   "引数": {"h": "凸包", "c": "中心 (2D)", "d": "向き (2D)"},
#   "戻り値": {"r": "距離"}
# }
def reach(h, c, d):
    a = h - c
    e = np.roll(h, -1, 0) - h
    den = d[0] * e[:, 1] - d[1] * e[:, 0]
    ok = np.abs(den) > 1e-12
    t = (a[ok, 0] * e[ok, 1] - a[ok, 1] * e[ok, 0]) / den[ok]
    u = (a[ok, 0] * d[1] - a[ok, 1] * d[0]) / den[ok]
    t = t[(u >= -1e-6) & (u <= 1 + 1e-6)]
    return float(t.max()) if len(t) else 0.0


# {
#   "責務": {"Last": "片足の形 (靴型)。前後の位置ごとの断面を持つ"},
#   "フィールド": {"s": "左右", "pts": "片足の肌の点", "y0": "足のかかとの端", "y1": "つま先の端", "cx": "左右の中心", "bottom": "地面の高さ", "size": "大きさの倍率", "f": "体型情報 Fit"},
#   "処理": ["足の範囲を測る", "断面を返す"]
# }
class Last:
    # {
    #   "責務": {"__init__": "片足の点と端を測る"},
    #   "処理": ["片側の足の点を取る", "前後の端と中心と地面を決める"],
    #   "引数": {"self": "このインスタンス", "f": "体型情報 Fit", "pts": "脚の肌の点", "s": "左右", "sole": "底の厚さ (m)", "size": "大きさの倍率"},
    #   "戻り値": []
    # }
    def __init__(self, f, pts, s, sole, size):
        self.f, self.s, self.size = f, s, size
        self.pts = pts[pts[:, 0] * s > 0]
        foot = self.pts[self.pts[:, 2] < f.z(0.10)]
        self.y0, self.y1 = float(foot[:, 1].min()), float(foot[:, 1].max())
        self.cx = float((foot[:, 0].min() + foot[:, 0].max()) / 2)
        self.sole = sole
        self.bottom = min(0.0, float(foot[:, 2].min()) - 0.004 - sole)
        self.thick = sole

    # {
    #   "責務": {"at": "前後の割合を y にする"},
    #   "処理": ["かかと 0 からつま先 1 で補間する"],
    #   "引数": {"self": "このインスタンス", "t": "割合"},
    #   "戻り値": {"y": "前後の位置"}
    # }
    def at(self, t):
        return self.y0 + (self.y1 - self.y0) * t

    # {
    #   "責務": {"section": "位置 y の足の断面を返す"},
    #   "処理": ["前後の帯の点を集める", "高さと幅と凸包を求める"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"sec": "(下端, 上端, 中心x, 半幅, 凸包)"}
    # }
    def section(self, y):
        y = min(max(y, self.y0 + 0.004), self.y1 - 0.005)
        q = self.pts[(np.abs(self.pts[:, 1] - y) < 0.007) & (self.pts[:, 2] < self.f.z(0.15))]
        zb, zt = float(q[:, 2].min()), float(q[:, 2].max())
        xa, xb = float(q[:, 0].min()), float(q[:, 0].max())
        return zb, zt, (xa + xb) / 2, (xb - xa) / 2, hull(q[:, [0, 2]])

    # {
    #   "責務": {"top": "位置 y の底の上面 (甲の付け根) の高さを返す"},
    #   "処理": ["かかとは足裏の下 (かかと台)、前は地面から底の厚さ", "間はなめらかに移す"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"z": "高さ"}
    # }
    def top(self, y):
        foot = self.under(y) - 0.004
        front = min(foot, self.bottom + self.thick)
        return foot + (front - foot) * T.smooth01((y - self.at(0.28)) / (self.at(0.50) - self.at(0.28)))

    # {
    #   "責務": {"under": "位置 y の足裏の高さを返す"},
    #   "処理": ["断面の下端を取る"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"z": "足裏の高さ"}
    # }
    def under(self, y):
        return self.section(y)[0]


# {
#   "責務": {"profile": "断面の片側の輪郭 (底の縁から甲の中央まで) を返す"},
#   "処理": ["底の縁を置く", "凸包の外側を角度ごとに辿る"],
#   "引数": {"last": "靴型", "y": "前後の位置", "side": "1 は +x 側、-1 は -x 側", "extra": "追加の浮き (m)"},
#   "戻り値": {"pts": "(x, z) の列 (下から上)"}
# }
def profile(last, y, side, extra=0.0):
    zb, zt, cx, hw, h = last.section(y)
    c = np.array([cx, zb + (zt - zb) * 0.35])
    gap = CLEAR + extra
    w = (hw + gap) * last.size
    base = last.top(y)
    out = [(cx + side * w, base), (cx + side * w, base + (c[1] - base) * 0.5)]
    for a in np.linspace(0.0, math.pi / 2, 30):
        d = np.array([side * math.cos(a), math.sin(a)])
        r = reach(h, c, d) + gap * (1 + 0.25 * math.cos(a))
        out.append((c[0] + d[0] * r * (1 + (last.size - 1) * math.cos(a)), c[1] + d[1] * r * (1 + (last.size - 1) * 0.5)))
    return out


# {
#   "責務": {"cut_profile": "輪郭を履き口の高さで切って等間隔の点にする"},
#   "処理": ["高さを超える手前で補間して切る", "長さで割り直す"],
#   "引数": {"prof": "(x, z) の列", "zmax": "履き口の高さ", "y": "前後の位置"},
#   "戻り値": {"pts": "Vector の列 (N 点)", "open": "切れたら True"}
# }
def cut_profile(prof, zmax, y):
    kept, opened = [prof[0]], False
    for a, b in zip(prof, prof[1:]):
        if b[1] > zmax:
            t = max(0.0, min(1.0, (zmax - a[1]) / (b[1] - a[1]))) if b[1] != a[1] else 0.0
            kept.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            opened = True
            break
        kept.append(b)
    p = np.array(kept)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    s = np.linspace(0, d[-1], N)
    return [Vector((float(x), y, float(z))) for x, z in zip(np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1]))], opened


# {
#   "責務": {"stations": "前後の断面の位置と端の絞り込みを返す"},
#   "処理": ["足の外は丸く細める"],
#   "引数": {"last": "靴型", "toe": "つま先の余り (m)"},
#   "戻り値": {"list": "(y, 絞り) の列"}
# }
def stations(last, toe):
    heel, front = last.y0 - 0.011, last.y1 + toe
    out = []
    for y in np.linspace(heel, front, K):
        lo, hi = last.y0 + 0.002, last.y1 - 0.012
        d, span = (lo - y, lo - heel) if y < lo else (y - hi, front - hi) if y > hi else (0.0, 1.0)
        shrink = math.sqrt(max(0.0, 1 - (d / span) ** 2))
        if y <= last.y0 + 1e-4 or y >= last.y1 - 1e-4:      # 足の外は端まで丸める
            out.append((float(y), max(0.6 if y < lo else 0.12, shrink)))
        else:
            out.append((float(y), max(0.95 if y < lo else 0.9, shrink)))
    return out


# {
#   "責務": {"squeeze": "端の断面を中心へ細める"},
#   "処理": ["中心の x と下端を基準に縮める"],
#   "引数": {"pts": "点の列", "cx": "中心", "z": "基準の高さ", "k": "倍率"},
#   "戻り値": {"pts": "点の列"}
# }
def squeeze(pts, cx, z, k):
    return [Vector((cx + (p.x - cx) * k, p.y, z + (p.z - z) * (0.45 + 0.55 * k))) for p in pts]


# {
#   "責務": {"upper": "甲の面を作る"},
#   "処理": ["位置ごとに左右の輪郭を履き口で切る", "面につなぐ", "履き口に縁を付ける"],
#   "引数": {"last": "靴型", "name": "部品名", "zline": "(y) → 履き口の高さ", "m": "材質", "rim": "縁の材質", "toe": "つま先の余り", "start": "甲が始まる前後の割合"},
#   "戻り値": []
# }
def upper(last, name, zline, m, rim, toe, start=-1.0):
    f, side = last.f, "R" if last.s > 0 else "L"
    halves, edges = {1: [], -1: []}, {1: [], -1: []}
    for y, k in stations(last, toe):
        if y < last.at(start):
            continue
        zb, zt, cx, _, _ = last.section(y)
        for sx in (1, -1):
            pts, opened = cut_profile(profile(last, y, sx), zline(y), y)
            pts = squeeze(pts, cx, zb, k)
            halves[sx].append(pts)
            if opened:
                edges[sx].append(pts[-1])
    for sx, rows in halves.items():
        tip = [Vector((rows[-1][0].x * 0.5 + halves[-sx][-1][0].x * 0.5, rows[-1][0].y + 0.001, rows[-1][-1].z * 0.5 + rows[-1][0].z * 0.5))] * N
        f.grid("%s_%s%d" % (name, side, sx > 0), rows + [tip], m, side, 0.0007, loop=False, part="shoes_" + side)
    heel = [halves[sx][0] for sx in (1, -1)]
    f.grid("%s_heel_%s" % (name, side), [heel[0], heel[1]], m, side, 0.0007, loop=False, part="shoes_" + side)
    path = edges[1][::-1] + edges[-1]
    if len(path) > 2:
        f.tube("%s_rim_%s" % (name, side), path, 0.0022, rim, side, part="shoes_" + side)


# {
#   "責務": {"sole_slab": "足裏に沿う底の板を作る"},
#   "処理": ["位置ごとに上面と下面の輪を作る", "両端をふさぐ"],
#   "引数": {"last": "靴型", "name": "部品名", "bottom": "(y) → 下面の高さ", "m": "材質", "toe": "つま先の余り", "top": "(y) → 上面の高さ", "margin": "甲より張り出す幅"},
#   "戻り値": {"rows": "断面の輪の列"}
# }
def sole_slab(last, name, bottom, m, toe, top=None, margin=0.0028):
    f, side = last.f, "R" if last.s > 0 else "L"
    top = top or last.top
    rows = []
    for y, k in stations(last, toe):
        _, _, cx, hw, _ = last.section(y)
        w = (hw + CLEAR) * last.size * k + margin
        zt = top(y)
        zb = min(bottom(y), zt - 0.004)
        zm = zb + (zt - zb) * 0.3
        rows.append([Vector((cx + x * w, y, z)) for x, z in
                     ((1, zt), (1.02, zm), (0.93, zb), (-0.93, zb), (-1.02, zm), (-1, zt))])
    ends = [[sum(r, Vector()) / 6] * 6 for r in (rows[0], rows[-1])]
    ob = f.grid("%s_%s" % (name, side), [ends[0]] + rows + [ends[1]], m, side, 0.0007, part="sole")
    for p in ob.data.polygons:
        p.use_smooth = False
    return rows


# {
#   "責務": {"flat_bottom": "地面に着く底の下面 (つま先は少し反る)"},
#   "処理": ["つま先だけ持ち上げる"],
#   "引数": {"last": "靴型"},
#   "戻り値": {"fn": "(y) → 高さ"}
# }
def flat_bottom(last):
    return lambda y: last.bottom + 0.009 * T.smooth01((y - last.y1 + 0.02) / 0.035)


# {
#   "責務": {"collar_line": "履き口の高さの曲線を作る"},
#   "処理": ["かかとから甲の中ほどへ下げる", "甲の前は閉じる"],
#   "引数": {"last": "靴型", "heel": "かかとでの深さ (足裏から)", "mid": "中ほどの深さ", "vamp": "甲が閉じ始める前後の割合"},
#   "戻り値": {"fn": "(y) → 高さ"}
# }
def collar_line(last, heel, mid, vamp):
    # {
    #   "責務": {"line": "位置 y の履き口の高さ"},
    #   "処理": ["足裏の高さに深さを足し、前は大きく上げる"],
    #   "引数": {"y": "前後の位置"},
    #   "戻り値": {"z": "高さ"}
    # }
    def line(y):
        t = (y - last.y0) / (last.y1 - last.y0)
        depth = heel + (mid - heel) * T.smooth01(t / 0.45)
        close = min(1.0, max(0.0, (t - vamp + 0.16) / 0.16))
        return last.under(y) + depth + 0.09 * close ** 2.2

    return line


# {
#   "責務": {"over_band": "甲を横切る帯を作る"},
#   "処理": ["断面の左右の輪郭を少し外へ出してつなぐ"],
#   "引数": {"last": "靴型", "name": "部品名", "t": "前後の割合", "r": "太さ", "m": "材質", "low": "帯の端の足裏からの高さ"},
#   "戻り値": {"top": "帯の頂点の位置"}
# }
def over_band(last, name, t, r, m, low=0.012):
    f, side = last.f, "R" if last.s > 0 else "L"
    y = last.at(t)
    zmin = last.under(y) + low
    a = [Vector((x, y, z)) for x, z in profile(last, y, 1, 0.0012) if z > zmin]
    b = [Vector((x, y, z)) for x, z in profile(last, y, -1, 0.0012) if z > zmin]
    for dy in (-r * 0.8, r * 0.8):
        f.tube("%s_%s" % (name, side), [p + Vector((0, dy, 0)) for p in a + b[::-1]], r, m, side, part="shoes_" + side)
    return a[-1]


# ---------------------------------------------------------------- 靴の種類ごと
# {
#   "責務": {"loafer": "ローファー"},
#   "処理": ["甲と底を作る", "甲のベルトを付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書 (main, sole, trim)"},
#   "戻り値": []
# }
def loafer(last, col):
    upper(last, "ft_loafer", collar_line(last, 0.042, 0.03, 0.62), col["main"], col["trim"], 0.014)
    sole_slab(last, "ft_sole", flat_bottom(last), col["sole"], 0.014)
    over_band(last, "ft_saddle", 0.64, 0.004, col["trim"], 0.02)


# {
#   "責務": {"strap": "ストラップシューズ"},
#   "処理": ["浅い甲と底を作る", "甲のベルトとボタンを付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def strap(last, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    upper(last, "ft_strap", collar_line(last, 0.042, 0.016, 0.72), col["main"], col["trim"], 0.012)
    sole_slab(last, "ft_sole", flat_bottom(last), col["sole"], 0.012)
    over_band(last, "ft_band", 0.60, 0.0036, col["main"], 0.012)
    y = last.at(0.60)
    x, z = max(profile(last, y, last.s, 0.004)[2:], key=lambda p: p[1] - abs(p[0] - last.cx) * 1.2)
    f.button("ft_button_" + side, Vector((x + last.s * 0.012, y, z - 0.008)), Vector((last.s, 0, 0.8)), 0.0055,
             f.mat((236, 218, 156), gloss=0.9), side, part="shoes_" + side)


# {
#   "責務": {"sneaker_laces": "甲に交差するひもを付ける"},
#   "処理": ["位置をずらしながら左右を結ぶ"],
#   "引数": {"last": "靴型", "m": "材質"},
#   "戻り値": []
# }
def sneaker_laces(last, m):
    f, side = last.f, "R" if last.s > 0 else "L"

    # {
    #   "責務": {"on": "甲の上の点を返す"},
    #   "処理": ["断面の上の方の点を取る"],
    #   "引数": {"t": "前後の割合", "sx": "左右の側"},
    #   "戻り値": {"p": "点"}
    # }
    def on(t, sx):
        x, z = profile(last, last.at(t), sx, 0.0022)[-9]
        return Vector((x, last.at(t), z))

    for i in range(4):
        a, b = 0.50 + 0.065 * i, 0.50 + 0.065 * (i + 1)
        for sx in (1, -1):
            x0, z0 = profile(last, last.at((a + b) / 2), sx, 0.003)[-1]
            f.tube("ft_lace_%s" % side, [on(a, sx), Vector((x0, last.at((a + b) / 2), z0)), on(b, -sx)], 0.0018, m,
                   side, part="shoes_" + side, line=0)


# {
#   "責務": {"sneaker": "スニーカー"},
#   "処理": ["深めの甲と厚めの底を作る", "ひもとつま先の切り替えと底の線を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def sneaker(last, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    upper(last, "ft_sneaker", collar_line(last, 0.058, 0.05, 0.56), col["main"], col["trim"], 0.014)
    rows = sole_slab(last, "ft_sole", flat_bottom(last), col["sole"], 0.014, margin=0.004)
    ring = [r[1] + Vector((0.0008, 0, 0.004)) for r in rows] + [r[4] + Vector((-0.0008, 0, 0.004)) for r in rows[::-1]]
    f.tube("ft_stripe_" + side, ring, 0.0016, col["trim"], side, closed=True, part="sole", line=0)
    sneaker_laces(last, col["trim"])
    over_band(last, "ft_toecap", 0.88, 0.0016, col["trim"], 0.0)


# {
#   "責務": {"pump_heel": "パンプスの細いかかと"},
#   "処理": ["底の後ろから地面へ細くなる柱を作る"],
#   "引数": {"last": "靴型", "m": "材質"},
#   "戻り値": []
# }
def pump_heel(last, m):
    f, side = last.f, "R" if last.s > 0 else "L"
    y = last.y0 + 0.016
    _, _, cx, _, _ = last.section(y)
    top = last.top(y) - 0.004
    rows = []
    for t, r in ((0.0, 0.0), (0.0, 0.019), (0.35, 0.011), (0.85, 0.0065), (1.0, 0.0078), (1.0, 0.0)):
        z = top + (last.bottom - top) * t
        rows.append([Vector((cx + r * math.sin(a), y - 0.004 * t + r * math.cos(a), z))
                     for a in (2 * math.pi * i / 14 for i in range(14))])
    f.grid("ft_heel_" + side, rows, m, side, 0.0006, part="sole")


# {
#   "責務": {"pumps": "パンプス"},
#   "処理": ["浅い甲を作る", "薄い底と前の底、細いかかとを作る"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def pumps(last, col):
    upper(last, "ft_pumps", collar_line(last, 0.036, 0.008, 0.80), col["main"], col["main"], 0.022)
    toe = flat_bottom(last)
    mid = lambda y: last.top(y) - 0.006
    sole_slab(last, "ft_sole", lambda y: mid(y) + (toe(y) - mid(y)) * T.smooth01((y - last.at(0.55)) / 0.035),
              col["sole"], 0.022, margin=0.0012)
    pump_heel(last, col["sole"])


# {
#   "責務": {"leg_ring": "高さ z の脚の断面の外側の輪を返す"},
#   "処理": ["帯の点の凸包を測る", "すき間を足して一周する"],
#   "引数": {"last": "靴型", "z": "高さ", "gap": "すき間 (m)"},
#   "戻り値": {"ring": "点の列"}
# }
def leg_ring(last, z, gap):
    q = last.pts[np.abs(last.pts[:, 2] - z) < 0.008]
    h = hull(q[:, [0, 1]])
    c = (h.min(0) + h.max(0)) / 2
    ring = []
    for i in range(32):
        d = np.array([math.sin(2 * math.pi * i / 32), math.cos(2 * math.pi * i / 32)])
        r = (reach(h, c, d) + gap) * last.size
        ring.append(Vector((c[0] + d[0] * r, c[1] + d[1] * r, z)))
    return ring


# {
#   "責務": {"boot_shaft": "ブーツの筒を作る"},
#   "処理": ["足首から上端まで断面の輪を積む", "上の口に縁を付ける"],
#   "引数": {"last": "靴型", "top": "上端の高さ", "col": "材質の辞書"},
#   "戻り値": {"rows": "輪の列"}
# }
def boot_shaft(last, top, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    z0 = last.f.z(0.112)
    rows = [leg_ring(last, float(z), CLEAR + 0.001 + 0.0015 * T.smooth01((z - z0) / 0.08))
            for z in np.linspace(z0, max(top, z0 + 0.03), 24)]
    f.grid("ft_shaft_" + side, rows, col["main"], side, 0.0008, part="shoes_" + side)
    f.tube("ft_shaftrim_" + side, rows[-1], 0.0032, col["trim"], side, closed=True, part="shoes_" + side)
    return rows


# {
#   "責務": {"boot": "ブーツの足の部分と筒"},
#   "処理": ["閉じた甲と底を作る", "筒を足す"],
#   "引数": {"last": "靴型", "col": "材質の辞書", "top": "基準の体での上端の高さ"},
#   "戻り値": {"rows": "筒の輪の列"}
# }
def boot(last, col, top):
    upper(last, "ft_boot", lambda y: last.f.z(0.135), col["main"], col["main"], 0.013)
    sole_slab(last, "ft_sole", flat_bottom(last), col["sole"], 0.013, margin=0.0038)
    return boot_shaft(last, last.f.z(top), col)


# {
#   "責務": {"lacing_boot": "編み上げブーツ"},
#   "処理": ["ブーツを作る", "筒の前に交差するひもを掛ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書", "top": "上端の高さ"},
#   "戻り値": []
# }
def lacing_boot(last, col, top):
    f, side = last.f, "R" if last.s > 0 else "L"
    rows = boot(last, col, top)
    picks = rows[1::3]
    for a, b in zip(picks, picks[1:]):
        for i in (3, -3):
            path = [a[i], (a[0] + b[0]) / 2 + Vector((0, 0.0035, 0)), b[-i]]
            out = [p + Vector((0, 0.0028, 0)) for p in path]
            f.tube("ft_bootlace_" + side, out, 0.0019, col["trim"], side, part="shoes_" + side, line=0)
    for a in picks:
        for i in (3, -3):
            f.button("ft_eyelet_%s" % side, a[i], Vector((math.sin(i * math.pi / 16), math.cos(i * math.pi / 16), 0)),
                     0.0034, f.mat((236, 218, 156), gloss=0.9), side, part="shoes_" + side)


# {
#   "責務": {"slipper": "かかとの開いたスリッパ"},
#   "処理": ["前半分だけの甲と柔らかい底を作る", "口に太い縁を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def slipper(last, col):
    upper(last, "ft_slipper", lambda y: last.under(y) + 0.09, col["main"], col["trim"], 0.014, start=0.58)
    board = lambda y: last.under(y) - 0.0015
    sole_slab(last, "ft_sole", flat_bottom(last), col["sole"], 0.014, margin=0.005,
              top=lambda y: board(y) + (last.top(y) - board(y)) * T.smooth01((y - last.at(0.66)) / 0.02))
    over_band(last, "ft_cuff", 0.60, 0.0045, col["trim"], -0.002)


# {
#   "責務": {"skin_top": "真上から見た足の表面の高さを返す"},
#   "処理": ["近い肌の点の最大の高さを取る"],
#   "引数": {"last": "靴型", "x": "左右", "y": "前後"},
#   "戻り値": {"z": "高さ"}
# }
def skin_top(last, x, y):
    q = last.pts[(np.abs(last.pts[:, 0] - x) < 0.006) & (np.abs(last.pts[:, 1] - y) < 0.006)
                 & (last.pts[:, 2] < last.f.z(0.15))]
    return float(q[:, 2].max()) if len(q) else last.under(y)


# {
#   "責務": {"thong": "鼻緒を付ける"},
#   "処理": ["指の付け根の前の一点から甲の上を通り左右の台へ渡す"],
#   "引数": {"last": "靴型", "col": "材質の辞書", "board": "(y) → 台の上面"},
#   "戻り値": []
# }
def thong(last, col, board):
    f, side = last.f, "R" if last.s > 0 else "L"
    py, px = last.y1 - 0.028, last.cx - last.s * 0.010
    post = Vector((px, py, skin_top(last, px, py) + 0.0045))
    for e in (1, -1):
        path = [post]
        for t in (0.3, 0.6, 0.85):
            y = py + (last.at(0.45) - py) * t
            zb, _, cx, hw, _ = last.section(y)
            x = px + (cx + e * hw - px) * t ** 0.8
            path.append(Vector((x, y, skin_top(last, x, y) + 0.0045)))
        y = last.at(0.45)
        _, _, cx, hw, _ = last.section(y)
        path.append(Vector((cx + e * (hw + 0.004), y, board(y) + 0.001)))
        f.tube("ft_thong_" + side, path, 0.0042, col["main"], side, part="shoes_" + side)
    f.tube("ft_post_" + side, [post, Vector((px, py + 0.004, board(py)))], 0.0028, col["main"], side,
           part="shoes_" + side)


# {
#   "責務": {"board_line": "足裏の起伏になだらかに沿う台の上面を作る"},
#   "処理": ["足裏の高さを測って平均でならす", "足裏より上に出ないように下げる"],
#   "引数": {"last": "靴型"},
#   "戻り値": {"fn": "(y) → 高さ"}
# }
def board_line(last):
    ys = np.linspace(last.y0 - 0.015, last.y1 + 0.015, 40)
    raw = np.array([last.under(float(y)) for y in ys])
    soft = np.convolve(np.pad(raw, 4, mode="edge"), np.ones(9) / 9, mode="valid")
    soft = np.minimum(soft, raw) - 0.0012
    return lambda y: float(np.interp(y, ys, soft))


# {
#   "責務": {"zori": "草履"},
#   "処理": ["地面まで届く重ね台を作る", "側面の線と鼻緒を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def zori(last, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    board = board_line(last)
    rows = sole_slab(last, "ft_zori", lambda y: last.bottom, col["sole"], 0.004, top=board, margin=0.0015)
    for k in (0.55, 0.82):
        ring = [r[0].lerp(r[2], 1 - k) + Vector((0.002, 0, 0)) for r in rows]
        ring += [r[5].lerp(r[3], 1 - k) - Vector((0.002, 0, 0)) for r in rows[::-1]]
        f.tube("ft_zoriline_" + side, ring, 0.0013, col["trim"], side, closed=True, part="sole", line=0)
    thong(last, col, board)


# {
#   "責務": {"geta": "下駄"},
#   "処理": ["木の台と 2 本の歯を作る", "鼻緒を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def geta(last, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    board = board_line(last)
    sole_slab(last, "ft_geta", lambda y: board(y) - 0.012, col["sole"], 0.006, top=board, margin=0.002)
    for i, t in enumerate((0.25, 0.70)):
        y = last.at(t)
        _, _, cx, hw, _ = last.section(y)
        w, z = (hw + 0.004) * last.size, board(y) - 0.01
        rows = [[Vector((cx + w * x, y + dy, zz)) for x, zz in ((-1, z), (1, z), (1, last.bottom), (-1, last.bottom))]
                for dy in (-0.009, 0.009)]
        mid = [[sum(r, Vector()) / 4] * 4 for r in rows]
        ob = f.grid("ft_tooth%d_%s" % (i, side), [mid[0], rows[0], rows[1], mid[1]], col["sole"], side, 0.0007,
                    part="sole")
        for p in ob.data.polygons:
            p.use_smooth = False
    thong(last, col, board)


STYLES = {"loafer": loafer, "strap": strap, "sneaker": sneaker, "pumps": pumps, "slipper": slipper, "zori": zori,
          "geta": geta}
BOOTS = {"boot": boot, "lacing_boot": lacing_boot}


# {
#   "責務": {"footwear": "左右の履き物を作る"},
#   "処理": ["足の点を測る", "片足ずつ種類の関数を呼ぶ"],
#   "引数": {"f": "体型情報 Fit", "style": "種類", "color": "甲の色", "color2": "底の色", "trim": "縁やひもの色", "sole": "底の厚さ (m)", "size": "大きさの倍率", "top": "ブーツの上端 (基準の体 m)"},
#   "戻り値": []
# }
def footwear(f, style, color, color2, trim, sole, size, top=0.3):
    pts = skin_points(f)
    col = {"main": f.mat(color, gloss=0.45), "sole": f.mat(color2), "trim": f.mat(trim)}
    for s in (1, -1):
        last = Last(f, pts, s, sole, size)
        if style in BOOTS:
            BOOTS[style](last, col, top)
        else:
            STYLES[style](last, col)
