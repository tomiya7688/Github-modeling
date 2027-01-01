# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   footwear → 靴は shoe_parts.make_shoe、草履と下駄は Last → zori / geta、ブーツは Last → boot / lacing_boot
#
# [足の形の測定]
#   hull: 2D の点の凸包を返す
#   reach: 中心から向き d に凸包の縁まで測る
#   Last: 片足の形 (靴型)。前後の位置ごとの断面を持つ
#     .__init__: 片足の点と端を測る
#     .at: 前後の割合を y にする
#     .section: 位置 y の足の断面を返す
#     .top: 位置 y の底の上面 (甲の付け根) の高さを返す
#     .under: 位置 y の足裏の高さを返す
#
# [底とブーツの筒]
#   stations: 前後の断面の位置と端の絞り込みを返す
#   sole_slab: 足裏に沿う底の板を作る
#   leg_ring: 高さ z の脚の断面の外側の輪を返す
#   boot_shaft: ブーツの筒を作る
#   boot: ブーツの足の部分と筒
#   lacing_boot: 編み上げブーツ
#
# [草履と下駄]
#   skin_top: 真上から見た足の表面の高さを返す
#   thong: 鼻緒を付ける
#   board_line: 足裏の起伏になだらかに沿う台の上面を作る
#   zori: 草履
#   geta: 下駄
#
# [入口]
#   footwear: 左右の履き物を作る
# ################################################################
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
# 履き物を作る。靴 (ローファー・ストラップ・スニーカー・パンプス・スリッパ) は shoe_parts.py で作る。
# ここは草履・下駄・ブーツの筒と、部品一覧から呼ぶ入口。
# 部品の登録は outfit_parts/legwear_parts.py。地面は z = 0。
import math

import numpy as np
from mathutils import Vector

import outfit_templates as T
import shoe_parts

K = 46                      # 前後の断面の数
CLEAR = 0.0042              # 足と甲の間のすき間 (靴下が入る)


# ================================================================ 足の形の測定
# {
#   "責務": {"hull": "2D の点の凸包を返す"},
#   "処理": ["座標順に並べて上下を作る"],
#   "引数": {"p": "(N, 2) の点"},
#   "戻り値": {"h": "凸包の点 (反時計回り)"}
# }
def hull(p):
    # 丸めて重複を除き、x 順に並べる (凸包を作る下準備)
    pts = sorted(set(map(tuple, np.round(p, 5))))

    # {
    #   "責務": {"half": "片側の列を作る"},
    #   "処理": ["へこむ点を除きながら積む"],
    #   "引数": {"seq": "並んだ点"},
    #   "戻り値": {"h": "片側の点"}
    # }
    def half(seq):
        # 凸包の片側 (単調チェーン法)。へこむ向きに曲がる点は取り除く
        h = []
        for q in seq:
            while len(h) > 1 and (
                                  (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (
                h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]

    # 下側と上側の半分をつないで凸包にする
    return np.array(half(pts) + half(pts[::-1]))


# {
#   "責務": {"reach": "中心から向き d に凸包の縁まで測る"},
#   "処理": ["各辺との交点の最も遠いものを取る"],
#   "引数": {"h": "凸包", "c": "中心 (2D)", "d": "向き (2D)"},
#   "戻り値": {"r": "距離"}
# }
def reach(h, c, d):
    # c から向き d の半直線と、凸包の各辺との交点を求める
    a = h - c
    e = np.roll(h, -1, 0) - h
    den = d[0] * e[:, 1] - d[1] * e[:, 0]
    ok = np.abs(den) > 1e-12
    t = (a[ok, 0] * e[ok, 1] - a[ok, 1] * e[ok, 0]) / den[ok]
    u = (a[ok, 0] * d[1] - a[ok, 1] * d[0]) / den[ok]
    # 辺の範囲内で当たったもののうち、いちばん遠い交点までの距離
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
        # s は左右 (+1 が右足)
        self.f, self.s, self.size = f, s, size
        # 片足の点だけを使う
        self.pts = pts[pts[:, 0] * s > 0]
        # 足首より下の点で、つま先、かかと、中心を決める
        foot = self.pts[self.pts[:, 2] < f.z(0.10)]
        self.y0, self.y1 = float(foot[:, 1].min()), float(foot[:, 1].max())
        self.cx = float((foot[:, 0].min() + foot[:, 0].max()) / 2)
        self.sole = sole
        # 底面は床 (z=0) より上げず、足裏より底の厚さと 4mm ぶん下にする
        self.bottom = min(0.0, float(foot[:, 2].min()) - 0.004 - sole)
        self.thick = sole

    # {
    #   "責務": {"at": "前後の割合を y にする"},
    #   "処理": ["かかと 0 からつま先 1 で補間する"],
    #   "引数": {"self": "このインスタンス", "t": "割合"},
    #   "戻り値": {"y": "前後の位置"}
    # }
    def at(self, t):
        # 足の長さに対する割合を前後位置に直す
        return self.y0 + (self.y1 - self.y0) * t

    # {
    #   "責務": {"section": "位置 y の足の断面を返す"},
    #   "処理": ["前後の帯の点を集める", "高さと幅と凸包を求める"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"sec": "(下端, 上端, 中心x, 半幅, 凸包)"}
    # }
    def section(self, y):
        # 足の端は点が少ないので、少し内側の断面を使う
        y = min(max(y, self.y0 + 0.004), self.y1 - 0.005)
        q = self.pts[(np.abs(self.pts[:, 1] - y) < 0.007) & (self.pts[:, 2] < self.f.z(0.15))]
        # 下端、上端、中心の x、半幅、正面から見た凸包を返す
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
        # かかと側の上面は足裏の 4mm 下
        foot = self.under(y) - 0.004
        # 前側は底の厚さまで低くする
        front = min(foot, self.bottom + self.thick)
        # 足の長さの 28〜50% の間でなめらかに切り替える
        return foot + (front - foot) * T.smooth01((y - self.at(0.28)) / (self.at(0.50) - self.at(0.28)))

    # {
    #   "責務": {"under": "位置 y の足裏の高さを返す"},
    #   "処理": ["断面の下端を取る"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"z": "足裏の高さ"}
    # }
    def under(self, y):
        # 足裏の高さ (断面の下端)
        return self.section(y)[0]


# ================================================================ 底とブーツの筒
# {
#   "責務": {"stations": "前後の断面の位置と端の絞り込みを返す"},
#   "処理": ["足の外は丸く細める"],
#   "引数": {"last": "靴型", "toe": "つま先の余り (m)"},
#   "戻り値": {"list": "(y, 絞り) の列"}
# }
def stations(last, toe):
    # 足の後ろに 11mm、前に toe の分の余裕を取る
    heel, front = last.y0 - 0.011, last.y1 + toe
    out = []
    for y in np.linspace(heel, front, K):
        # かかととつま先の丸みを始める位置からのはみ出し量を出す
        lo, hi = last.y0 + 0.002, last.y1 - 0.012
        d, span = (lo - y, lo - heel) if y < lo else (y - hi, front - hi) if y > hi else (0.0, 1.0)
        shrink = math.sqrt(max(0.0, 1 - (d / span) ** 2))
        if y <= last.y0 + 1e-4 or y >= last.y1 - 1e-4:      # 足の外は端まで丸める
            # 足のある範囲では幅を絞りすぎない
            out.append((float(y), max(0.6 if y < lo else 0.12, shrink)))
        else:
            out.append((float(y), max(0.95 if y < lo else 0.9, shrink)))
    return out


# {
#   "責務": {"sole_slab": "足裏に沿う底の板を作る"},
#   "処理": ["位置ごとに上面と下面の輪を作る", "両端をふさぐ"],
#   "引数": {"last": "靴型", "name": "部品名", "bottom": "(y) → 下面の高さ", "m": "材質", "toe": "つま先の余り", "top": "(y) → 上面の高さ", "margin": "甲より張り出す幅"},
#   "戻り値": {"rows": "断面の輪の列"}
# }
def sole_slab(last, name, bottom, m, toe, top=None, margin=0.0028):
    # 上面は指定が無ければ足に合わせた高さにする
    f, side = last.f, "R" if last.s > 0 else "L"
    top = top or last.top
    rows = []
    # 断面ごとに 6 点 (上、側面の膨らみ、下) の輪を作る
    for y, k in stations(last, toe):
        _, _, cx, hw, _ = last.section(y)
        w = (hw + CLEAR) * last.size * k + margin
        zt = top(y)
        zb = min(bottom(y), zt - 0.004)
        zm = zb + (zt - zb) * 0.3
        rows.append([Vector((cx + x * w, y, z)) for x, z in
                     ((1, zt), (1.02, zm), (0.93, zb), (-0.93, zb), (-1.02, zm), (-1, zt))])
    # 前後の端は輪を重心へ集めて塞ぐ
    ends = [[sum(r, Vector()) / 6] * 6 for r in (rows[0], rows[-1])]
    ob = f.grid("%s_%s" % (name, side), [ends[0]] + rows + [ends[1]], m, side, 0.0007, part="sole")
    ob.data.set_sharp_from_angle(angle=math.radians(40))     # 角だけ立てて側面の筋を出さない
    return rows


# {
#   "責務": {"leg_ring": "高さ z の脚の断面の外側の輪を返す"},
#   "処理": ["帯の点の凸包を測る", "すき間を足して一周する", "甲の口がある時は下ほどその外形に合わせる"],
#   "引数": {"last": "靴型", "z": "高さ", "gap": "すき間 (m)", "mouth": "甲の口の点の凸包 (無ければ None)", "blend": "甲の口の外形を使う割合"},
#   "戻り値": {"ring": "点の列"}
# }
def leg_ring(last, z, gap, mouth=None, blend=0.0):
    # 指定の高さ ±8mm の足の点を上から見た凸包にする
    q = last.pts[np.abs(last.pts[:, 2] - z) < 0.008]
    h = hull(q[:, [0, 1]])
    c = (h.min(0) + h.max(0)) / 2
    ring = []
    # 32 方向の半径に、すき間を足して size を掛ける
    for i in range(32):
        d = np.array([math.sin(2 * math.pi * i / 32), math.cos(2 * math.pi * i / 32)])
        r = (reach(h, c, d) + gap) * last.size
        if mouth is not None:                               # 甲との境目に段が出ないようにする
            r += max(0.0, reach(mouth, c, d) + 0.0004 - r) * blend
        ring.append(Vector((c[0] + d[0] * r, c[1] + d[1] * r, z)))
    return ring
# 上から見た足首まわりの輪


# {
#   "責務": {"boot_shaft": "ブーツの筒を作る"},
#   "処理": ["甲の口の高さから上端まで断面の輪を積む", "上の口に縁を付ける"],
#   "引数": {"last": "靴型", "top": "上端の高さ", "col": "材質の辞書", "edges": "甲の口の点の列"},
#   "戻り値": {"rows": "輪の列"}
# }
def boot_shaft(last, top, col, edges):
    f, side = last.f, "R" if last.s > 0 else "L"
    # 切り替えの高さから筒を始め、2mm 重ねる
    cut = last.f.z(shoe_parts.STYLES["boot"]["cut"])
    z0 = cut - 0.002
    # 甲の履き口の形に合わせて、筒の下端を広げる
    mouth = hull(np.array([(p.x, p.y) for p in edges[1] + edges[-1]]))
    # 上へ行くほどすき間を少し広げた 24 段
    rows = [leg_ring(last, float(z), CLEAR + 0.001 + 0.0015 * T.smooth01((z - z0) / 0.08), mouth,
                     1 - T.smooth01((z - cut) / 0.035))
            for z in np.linspace(z0, max(top, z0 + 0.03), 24)]
    # 筒の面と、上端の縁の管
    f.grid("ft_shaft_" + side, rows, col["main"], side, 0.0008, part="shoes_" + side)
    f.tube("ft_shaftrim_" + side, rows[-1], 0.0032, col["trim"], side, closed=True, part="shoes_" + side)
    return rows


# {
#   "責務": {"boot": "ブーツの足の部分と筒"},
#   "処理": ["shoe_parts で甲と底を作る", "筒を足す"],
#   "引数": {"last": "靴型", "col": "材質の辞書", "top": "基準の体での上端の高さ"},
#   "戻り値": {"rows": "筒の輪の列"}
# }
def boot(last, col, top):
    # 足の甲の部分は shoe_parts のブーツで作り、その上に筒を足す
    mats = shoe_parts.materials(last.f, col["rgb"], col["rgb2"], col["rgbt"], col["rgbt"], 0.45)
    shoe = shoe_parts.make_shoe(last.f, last.pts, last.s, "boot", mats, "ft_boot", last.sole, last.size)
    return boot_shaft(last, last.f.z(top), col, shoe.edges)


# {
#   "責務": {"lacing_boot": "編み上げブーツ"},
#   "処理": ["ブーツを作る", "筒の前に交差するひもを掛ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書", "top": "上端の高さ"},
#   "戻り値": []
# }
def lacing_boot(last, col, top):
    f, side = last.f, "R" if last.s > 0 else "L"
    # 普通のブーツを作ってから、前にひもを足す
    rows = boot(last, col, top)
    picks = rows[4::3]                              # 下の方は甲に隠れるので飛ばす
    for a, b in zip(picks, picks[1:]):
        # 段ごとに左右から斜めにひもを渡す
        for i in (3, -3):
            path = [a[i], (a[0] + b[0]) / 2 + Vector((0, 0.0035, 0)), b[-i]]
            out = [p + Vector((0, 0.0028, 0)) for p in path]
            f.tube("ft_bootlace_" + side, out, 0.0019, col["trim"], side, part="shoes_" + side, line=0)
    # ひも穴の金具
    for a in picks:
        for i in (3, -3):
            f.button("ft_eyelet_%s" % side, a[i],
                     Vector((math.sin(i * math.pi / 16), math.cos(i * math.pi / 16), 0)),
                     0.0034, f.mat((236, 218, 156), gloss=0.9), side, part="shoes_" + side)


# ================================================================ 草履と下駄
# {
#   "責務": {"skin_top": "真上から見た足の表面の高さを返す"},
#   "処理": ["近い肌の点の最大の高さを取る"],
#   "引数": {"last": "靴型", "x": "左右", "y": "前後"},
#   "戻り値": {"z": "高さ"}
# }
def skin_top(last, x, y):
    # x, y の周り 6mm にある足の点の上端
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
    # 前坪 (指の間の鼻緒の根元) の位置。親指側へ 1cm 寄せる
    py, px = last.y1 - 0.028, last.cx - last.s * 0.010
    post = Vector((px, py, skin_top(last, px, py) + 0.0045))
    # 左右の鼻緒を、甲の上を通して台の横へ下ろす
    for e in (1, -1):
        path = [post]
        for t in (0.3, 0.6, 0.85):
            y = py + (last.at(0.45) - py) * t
            zb, _, cx, hw, _ = last.section(y)
            x = px + (cx + e * hw - px) * t ** 0.8
            path.append(Vector((x, y, skin_top(last, x, y) + 0.0045)))
        # 足の長さの 45% の位置で台に固定する
        y = last.at(0.45)
        _, _, cx, hw, _ = last.section(y)
        path.append(Vector((cx + e * (hw + 0.004), y, board(y) + 0.001)))
        f.tube("ft_thong_" + side, path, 0.0042, col["main"], side, part="shoes_" + side)
    # 前坪を台へ下ろす柱
    f.tube("ft_post_" + side, [post, Vector((px, py + 0.004, board(py)))], 0.0028, col["main"], side,
           part="shoes_" + side)


# {
#   "責務": {"board_line": "足裏の起伏になだらかに沿う台の上面を作る"},
#   "処理": ["足裏の高さを測って平均でならす", "足裏より上に出ないように下げる"],
#   "引数": {"last": "靴型"},
#   "戻り値": {"fn": "(y) → 高さ"}
# }
def board_line(last):
    # 足裏の高さを前後に 40 点取る
    ys = np.linspace(last.y0 - 0.015, last.y1 + 0.015, 40)
    raw = np.array([last.under(float(y)) for y in ys])
    # 移動平均でならし、足裏より上に出ないようにして 1.2mm 下げる
    soft = np.convolve(np.pad(raw, 4, mode="edge"), np.ones(9) / 9, mode="valid")
    soft = np.minimum(soft, raw) - 0.0012
    return lambda y: float(np.interp(y, ys, soft))


# {
#   "責務": {"zori": "草履"},
#   "処理": ["shoe_parts で足形の台を作る", "側面の線と鼻緒を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def zori(last, col):
    # 底を shoe_parts で作り、側面の線と鼻緒を足す
    mats = shoe_parts.materials(last.f, col["rgb2"], col["rgb2"], col["rgbt"], col["rgbt"], 0.0)
    shoe = shoe_parts.make_base(last.f, last.pts, last.s, mats, "ft_zori", last.sole)
    loop, _, _ = shoe_parts.sole_outline(shoe, 0.0022)
    for k in (0.3, 0.55):
        shoe.cord("line", [shoe_parts.sole_point(shoe, p, k, 0.0006) for p in loop], 0.0012,
                  "trim", "sole", True, 0.0)
    thong(last, col, lambda y: shoe.last.val(shoe.last.board, y))


# {
#   "責務": {"geta": "下駄"},
#   "処理": ["木の台と 2 本の歯を作る", "鼻緒を付ける"],
#   "引数": {"last": "靴型", "col": "材質の辞書"},
#   "戻り値": []
# }
def geta(last, col):
    f, side = last.f, "R" if last.s > 0 else "L"
    # 台の上面は足裏に沿わせる
    board = board_line(last)
    # 台を作る
    sole_slab(last, "ft_geta", lambda y: board(y) - 0.012, col["sole"], 0.006, top=board, margin=0.002)
    # 歯を 2 枚。台の下面から底面まで伸ばす
    for i, t in enumerate((0.25, 0.70)):
        y = last.at(t)
        _, _, cx, hw, _ = last.section(y)
        w, z = (hw + 0.004) * last.size, board(y) - 0.01
        rows = [[Vector((cx + w * x, y + dy, zz)) for x,
                 zz in ((-1, z), (1, z), (1, last.bottom), (-1, last.bottom))]
                for dy in (-0.009, 0.009)]
        # 上下を重心へ集めて塞ぎ、角は丸めない
        mid = [[sum(r, Vector()) / 4] * 4 for r in rows]
        ob = f.grid("ft_tooth%d_%s" % (i, side), [mid[0], rows[0], rows[1], mid[1]], col["sole"],
                    side, 0.0007,
                    part="sole")
        for p in ob.data.polygons:
            p.use_smooth = False
    thong(last, col, board)


STYLES = {"zori": zori, "geta": geta}
SHOES = ("loafer", "strap", "sneaker", "pumps", "slipper")     # shoe_parts.py で作る形
BOOTS = {"boot": boot, "lacing_boot": lacing_boot}


# ================================================================ 入口
# {
#   "責務": {"footwear": "左右の履き物を作る"},
#   "処理": ["足の点を測る", "靴は shoe_parts、草履・下駄・ブーツは片足ずつ種類の関数を呼ぶ"],
#   "引数": {"f": "体型情報 Fit", "style": "種類", "color": "甲の色", "color2": "底の色", "trim": "縁やひもの色", "sole": "底の厚さ (m)", "size": "大きさの倍率", "top": "ブーツの上端 (基準の体 m)"},
#   "戻り値": []
# }
def footwear(f, style, color, color2, trim, sole, size, top=0.3):
    # 足の肌の点と、色をまとめて用意する
    pts = shoe_parts.skin_points(f)
    col = {"main": f.mat(color, gloss=0.45), "sole": f.mat(color2), "trim": f.mat(trim),
           "rgb": color, "rgb2": color2, "rgbt": trim}
    # 右足、左足の順に作る
    for s in (1, -1):
        # 靴の形は shoe_parts だけで作る
        if style in SHOES:
            mats = shoe_parts.materials(f, color, color2, trim, trim, 0.45)
            shoe_parts.make_shoe(f, pts, s, style, mats, "ft_" + style, sole, size)
            continue
        # それ以外は、この中の Last で足の形を測ってから作る
        last = Last(f, pts, s, sole, size)
        if style in BOOTS:
            BOOTS[style](last, col, top)
        else:
            STYLES[style](last, col)
