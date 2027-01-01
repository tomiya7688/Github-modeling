# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   outfit_templates.shoes → build_pair → make_shoe (左右) : Last (木型) → Shoe → build_upper → build_sole → DECOR の飾り
#
# [足の点と木型]
#   skin_points: 脚の肌の面を細かい点にする
#   smooth_over: 下限を割らないように列をならす
#   round_end: 端を丸く閉じる倍率を返す
#   Last: 片足の木型。平面の輪郭・甲の高さ・足裏の線を持つ
#     .__init__: 片足の点から木型を作る
#     ._near: 位置 y の帯にある足の点を返す
#     ._board_line: 足裏のすぐ下を通るなめらかな線を作る
#     ._outline: 真上から見た片側の輪郭 (中心からの半幅) を作る
#     ._height_line: 足裏の線から甲の上面までの高さを作る
#     .at: 前後の割合を y にする
#     .val: 断面の列の値を位置 y で補間する
#     .surface: 甲の上面の点を返す
#     .skin_top: 真上から見た足の表面の高さを返す
#
# [靴の組み立ての入れ物]
#   Shoe: 片足の靴を組み立てる時の共通の情報
#     .__init__: 底の厚さと境目の線を決める
#     .bottom: 位置 y の底の下面の高さを返す
#     .add: 面を登録する
#     .cord: 管を登録する
#
# [アッパー (甲)]
#   opening_half: 履き口の半幅の制限を返す (ひも靴は前へ行くほど細い口にする)
#   collar_height: 履き口の高さを返す
#   half_ring: 断面の片側 (底の縁から甲の中央か履き口まで) を返す
#   slant_mouth: スリッパの口を上ほど前へ傾ける
#   build_upper: 甲の面と履き口の縁を作る
#
# [ソール (底とかかと)]
#   shallow_waist: 輪郭のくびれを浅くする
#   sole_outline: 底の平面の輪郭を、前の端から一周の点にする
#   sole_point: 輪郭上の点を、底の上面から下面の間の高さに置く
#   sole_walls: 底の側面を、中底と薄い接地層に分けて作る
#   sole_caps: 底の上面 (中敷き) と下面をふさぐ
#   block_heel: 土踏まずの後ろに別部品のかかと台を作る
#   pin_heel: パンプスの細いかかとを作る
#   build_sole: 底とかかとを作る
#
# [飾り]
#   vamp_band: 閉じた甲を横切る平たい帯を作る
#   toe_stitch: つま先の甲に U 字の縫い目を付ける
#   instep_strap: 履き口の左右を結ぶ甲のベルトとボタンを付ける
#   ribbon: 甲の閉じ目に小さなリボンを付ける
#   tongue: 口の下から足の甲に沿って立ち上がるタンを作る
#   laces: タンの上で左右の履き口を交互に結ぶ靴ひもと蝶結びを付ける
#   decorate_loafer: ローファーの甲の帯と縫い目 (紐なし)
#   decorate_strap: ストラップ靴の甲のベルト
#   side_stripes: スニーカーの両側面に斜めの線を付ける
#   decorate_sneaker: スニーカーのタン・ひも・つま先の切り替え・底の線
#   decorate_slipper: スリッパの口の太い縁
#
# [入口]
#   materials: 靴で使う材質をまとめて作る
#   make_shoe: 片足の靴を組み立てる
#   make_base: 甲の無い履き物 (草履) の台だけを作る
#   build_pair: 衣装用の左右の靴を作る (outfit_templates.shoes の本体)
# ################################################################
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
# 靴の部品。足の肌の点から木型を作り、アッパー (甲) とソール (底・こば・かかと) を分けて組み立てる。
# outfit_templates.shoes と footwear.py から使う。
# 素体の足はかかとが高い姿勢 (母指球の下が床から約 3.6cm) なので、靴の接地面は床ではなく「前底の厚さ」から決める。
import math
import json
import os

import numpy as np
from mathutils import Vector

from legwear import is_skin
from outfit_templates import smooth01

GAP = 0.0045            # 足と甲の間のすき間 (靴下が入る)
STATIONS = 64           # 前後の断面の数
ARC = 90                # 断面の片側を細かく測る点数
POINTS = 16             # 断面の片側の出力点数
POWER = 2.5             # 断面の角の丸さ (2 で楕円、大きいほど角ばる)
PLATFORM = 0.030        # これ以上の底の指定は厚底にする
BRASS = (236, 218, 156)

# 形ごとの寸法。heel/side は履き口の深さ (足裏から)、start/end は U 字の口が閉じ始める/閉じる前後の割合
# 靴の形の数値は shoe_parts.json にある。ここでは日本語の名前を内部の名前に読み替える
STYLE_NAMES = {"ローファー": "loafer", "ストラップ靴": "strap", "スニーカー": "sneaker", "パンプス": "pumps", "スリッパ": "slipper", "ブーツ": "boot", "草履": "zori"}
FIELD_NAMES = {"かかと側の深さ": "heel", "脇の深さ": "side", "甲の開き始め": "start", "甲の開き終わり": "end", "底の厚み": "sole", "つま先の反り": "spring", "底の形": "bottom", "甲の開きの幅": "throat", "覆いの始まり": "front", "はき口の高さ": "cut"}
BOTTOM_NAMES = {"かかと": "heel", "一枚底": "wedge", "ピン": "pin"}


# {
#   "責務": {"load_styles": "靴の形の表を読み込む"},
#   "処理": ["shoe_parts.json を読む", "靴の名前と項目名を内部の名前にする"],
#   "引数": {},
#   "戻り値": {"styles": "靴の名前 → 形の数値"}
# }
def load_styles():
    path = os.path.splitext(os.path.abspath(__file__))[0] + ".json"
    with open(path, encoding="utf-8") as fh:
        table = json.load(fh)
    styles = {}
    for name, spec in table.items():
        # "_" で始まる項目は説明
        if name.startswith("_"):
            continue
        style = {FIELD_NAMES[label]: value for label, value in spec.items()}
        style["bottom"] = BOTTOM_NAMES[style["bottom"]]
        styles[STYLE_NAMES[name]] = style
    return styles


STYLES = load_styles()


# ================================================================ 足の点と木型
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
    # 0.65 より下の肌の三角形だけを使う
    tri = tri[co[tri][:, :, 2].min(1) < f.z(0.65)]
    # 頂点だけでは点がまばらなので、三角形の中も重心座標で 6 分割して点を取る
    w = np.array([(i, j, 6 - i - j) for i in range(7) for j in range(7 - i)]) / 6
    return np.einsum("kc,tcd->tkd", w, co[tri]).reshape(-1, 3)


# {
#   "責務": {"smooth_over": "下限を割らないように列をならす"},
#   "処理": ["隣との平均と下限の大きい方を繰り返し取る"],
#   "引数": {"v": "値の列", "floor": "下限の列", "times": "繰り返し回数"},
#   "戻り値": {"v": "ならした列"}
# }
def smooth_over(v, floor, times=40):
    v = np.maximum(v, floor)
    # 隣とならすたびに floor より下がらないようにする
    for _ in range(times):
        p = np.pad(v, 1, mode="edge")
        v = np.maximum((p[:-2] + 2 * p[1:-1] + p[2:]) / 4, floor)
    return v


# {
#   "責務": {"round_end": "端を丸く閉じる倍率を返す"},
#   "処理": ["丸め始めから端までを超楕円で 0 へ落とす"],
#   "引数": {"d": "丸め始めを 0、端を 1 とした位置の列", "n": "指数"},
#   "戻り値": {"k": "倍率の列"}
# }
def round_end(d, n):
    # 超楕円の丸い端。端からの距離 d が 1 で 0 になる
    return (1 - np.clip(d, 0, 1) ** n) ** (1 / n)


# {
#   "責務": {"Last": "片足の木型。平面の輪郭・甲の高さ・足裏の線を持つ"},
#   "フィールド": {"f": "体型情報 Fit", "s": "左右", "side": "R か L", "pts": "足の肌の点", "y0": "足のかかと端", "y1": "つま先端", "cx": "左右の中心", "ys": "断面の前後位置", "w": "側ごとの半幅の列", "board": "足裏の下の面の高さの列", "high": "甲の高さの列"},
#   "処理": ["足の範囲を測る", "足裏の線・輪郭・高さの順に作る"]
# }
class Last:
    # {
    #   "責務": {"__init__": "片足の点から木型を作る"},
    #   "処理": ["片側の足の点を取る", "前後の端と中心を決める", "足裏・輪郭・高さを作る"],
    #   "引数": {"self": "このインスタンス", "f": "体型情報 Fit", "pts": "脚の肌の点", "s": "左右 (1 は右、-1 は左)", "size": "大きさの倍率"},
    #   "戻り値": []
    # }
    def __init__(self, f, pts, s, size=1.0):
        # s は左右 (+1 が右足)
        self.f, self.s, self.side, self.size = f, s, "R" if s > 0 else "L", size
        self.pts = pts[(pts[:, 0] * s > 0) & (pts[:, 2] < f.z(0.20))]
        foot = self.pts[self.pts[:, 2] < f.z(0.10)]
        self.y0, self.y1 = float(foot[:, 1].min()), float(foot[:, 1].max())
        self.cx = float((foot[:, 0].min() + foot[:, 0].max()) / 2)
        # 足より後ろに 8mm、前に 12mm の余裕を取る
        self.yb, self.yf = self.y0 - 0.008, self.y1 + 0.012
        k = (1 - np.cos(np.linspace(0, math.pi, STATIONS))) / 2       # 両端は断面を細かくする
        self.ys = self.yb + (self.yf - self.yb) * (k * 0.5 + np.linspace(0, 1, STATIONS) * 0.5)
        self.board = self._board_line()
        self.w = {e: self._outline(e) for e in (1, -1)}
        self.high = self._height_line()

    # {
    #   "責務": {"_near": "位置 y の帯にある足の点を返す"},
    #   "処理": ["足裏の線から測る高さで絞る"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置", "up": "足裏の線からの上限", "half": "帯の半分の幅"},
    #   "戻り値": {"q": "点の列"}
    # }
    def _near(self, y, up=0.076, half=0.006):
        # 前後位置が近い肌の点を集める
        q = self.pts[np.abs(self.pts[:, 1] - y) < half]
        if hasattr(self, "board"):
            q = q[q[:, 2] < np.interp(y, self.ys, self.board) + up]
        return q

    # {
    #   "責務": {"_board_line": "足裏のすぐ下を通るなめらかな線を作る"},
    #   "処理": ["位置ごとの足裏の最下点を取る", "ならして足裏より下に保つ"],
    #   "引数": {"self": "このインスタンス"},
    #   "戻り値": {"z": "高さの列"}
    # }
    def _board_line(self):
        raw = []
        for y in self.ys:
            # 足の端では点が無いので、内側の位置の値を使う
            q = self._near(min(max(y, self.y0 + 0.005), self.y1 - 0.006))
            raw.append(float(q[:, 2].min()) - 0.0022)
        # 符号を反転して smooth_over を使うと、下の面を足の裏より上げずにならせる
        return -smooth_over(-np.array(raw), -np.array(raw), 24)

    # {
    #   "責務": {"_outline": "真上から見た片側の輪郭 (中心からの半幅) を作る"},
    #   "処理": ["足を包む幅を測る", "つま先とかかとを丸く閉じる", "足より内に入らないようにならす"],
    #   "引数": {"self": "このインスタンス", "e": "中心から見た向き (+x は 1)"},
    #   "戻り値": {"w": "半幅の列"}
    # }
    def _outline(self, e):
        need = np.zeros(STATIONS)
        for i, y in enumerate(self.ys):
            q = self._near(y)
            if len(q):
                # その位置の足の幅に、すき間と 1mm を足した分が必要な半幅
                need[i] = max(0.0, float(((q[:, 0] - self.cx) * e).max()) + GAP + 0.001)
        # つま先とかかとの丸みが始まる位置
        front, back = self.yf - 0.050, self.yb + 0.034
        wide = need.copy()
        wide[self.ys > front] = np.interp(front, self.ys, need)        # つま先は一つの丸い塊
        wide[self.ys < back] = np.interp(back, self.ys, need)
        # 両端へ向けて丸く閉じる。指数が大きいほど角ばる
        cap = wide * round_end((self.ys - front) / (self.yf - front), 2.3) \
            * round_end((back - self.ys) / (back - self.yb), 2.1)
        w = smooth_over(cap, need, 6)
        w[0] = w[-1] = 0.0
        return w * self.size

    # {
    #   "責務": {"_height_line": "足裏の線から甲の上面までの高さを作る"},
    #   "処理": ["断面の角丸に足が入る高さを求める", "ならす", "つま先の端は低くする"],
    #   "引数": {"self": "このインスタンス"},
    #   "戻り値": {"h": "高さの列"}
    # }
    def _height_line(self):
        # 足の無い断面でも高さ 14mm は確保する
        need = np.full(STATIONS, 0.014)
        for i, y in enumerate(self.ys):
            q = self._near(y)
            if not len(q):
                continue
            dx = q[:, 0] - self.cx
            w = np.where(dx > 0, np.interp(y, self.ys, self.w[1]), np.interp(y, self.ys, self.w[-1]))
            # 横の端ほど甲の曲面が下がるので、その分を見込んで中央の必要な高さを逆算する
            u = np.minimum((np.abs(dx) + GAP * 0.5) / np.maximum(w, 1e-4), 0.90)
            v = q[:, 2] + GAP - self.board[i]
            need[i] = max(need[i], float((v / (1 - u ** POWER) ** (1 / POWER)).max()))
        h = smooth_over(need, need, 30)
        front = self.yf - 0.022
        # つま先は高さを低くする。size の分は高さには半分だけ効かせる
        return h * (0.45 + 0.55 * round_end((self.ys - front) / (self.yf - front),
                                            2.0)) * (1 + (self.size - 1) * 0.5)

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
    #   "責務": {"val": "断面の列の値を位置 y で補間する"},
    #   "処理": ["線形に補間する"],
    #   "引数": {"self": "このインスタンス", "arr": "断面ごとの値の列", "y": "前後の位置"},
    #   "戻り値": {"v": "値"}
    # }
    def val(self, arr, y):
        # 前後位置の表から値を補間する
        return float(np.interp(y, self.ys, arr))

    # {
    #   "責務": {"surface": "甲の上面の点を返す"},
    #   "処理": ["断面の角丸の式から高さを求める"],
    #   "引数": {"self": "このインスタンス", "x": "左右の位置", "y": "前後の位置", "lift": "面から浮かせる距離"},
    #   "戻り値": {"p": "点"}
    # }
    def surface(self, x, y, lift=0.0014):
        # 甲の断面 (超楕円) の式で、x, y の真上の高さを出す
        w = self.val(self.w[1 if x > self.cx else -1], y)
        u = min(abs(x - self.cx) / max(w, 1e-4), 0.97)
        z = self.val(self.board, y) + self.val(self.high, y) * (1 - u ** POWER) ** (1 / POWER)
        return Vector((x, y, z + lift))

    # {
    #   "責務": {"skin_top": "真上から見た足の表面の高さを返す"},
    #   "処理": ["近い肌の点の最大の高さを取る"],
    #   "引数": {"self": "このインスタンス", "x": "左右", "y": "前後"},
    #   "戻り値": {"z": "高さ"}
    # }
    def skin_top(self, x, y):
        # 足の肌のいちばん高い点。点が無ければ中底の高さ
        q = self._near(y, 0.09)
        q = q[np.abs(q[:, 0] - x) < 0.006]
        return float(q[:, 2].max()) if len(q) else self.val(self.board, y)


# ================================================================ 靴の組み立ての入れ物
# {
#   "責務": {"Shoe": "片足の靴を組み立てる時の共通の情報"},
#   "フィールド": {"last": "木型", "spec": "形ごとの寸法", "mats": "材質の辞書", "name": "部品名の接頭辞", "thick": "前底の厚さ", "ground": "接地面の高さ", "platform": "厚底か", "feather": "甲と底の境目の高さの列"},
#   "処理": ["底の厚さから接地面と境目の線を決める"]
# }
class Shoe:
    # {
    #   "責務": {"__init__": "底の厚さと境目の線を決める"},
    #   "処理": ["厚底かを判定する", "母指球の下を基準に接地面を置く", "厚くなりすぎる後ろは甲を下げる"],
    #   "引数": {"self": "このインスタンス", "last": "木型", "style": "形の名前", "mats": "材質の辞書", "name": "部品名の接頭辞", "sole": "底の厚さの指定 (m)"},
    #   "戻り値": []
    # }
    def __init__(self, last, style, mats, name, sole):
        self.last, self.spec, self.mats, self.name, self.style = last, STYLES[style], mats, name, style
        # 厚底かどうかで、底の厚さと接地面の決め方を変える
        self.platform = sole >= PLATFORM
        # 普通の底は形ごとの厚さを基準に、指定との差を少しだけ反映する (単位 m)
        thin = self.spec["sole"] + max(-0.002, min(0.005, (sole - 0.018) * 0.5))
        self.thick = min(sole, 0.045) if self.platform else thin
        # 接地面は前寄り (0.75) の足裏から底の厚さだけ下げた高さ
        self.ground = last.val(last.board, last.at(0.75)) - self.thick
        # feather はアッパーと底の境目の線
        self.feather = last.board.copy()
        if style == "sneaker" and not self.platform:                # スニーカーは底を一定の厚さ以下にする
            self.feather = np.minimum(last.board, self.ground + self.thick + 0.010)

    # {
    #   "責務": {"bottom": "位置 y の底の下面の高さを返す"},
    #   "処理": ["前は接地させる", "ヒール型は土踏まずから後ろを浮かせる", "つま先を反らせる"],
    #   "引数": {"self": "このインスタンス", "y": "前後の位置"},
    #   "戻り値": {"z": "高さ"}
    # }
    def bottom(self, y):
        last = self.last
        t = (y - last.y0) / (last.y1 - last.y0)
        # つま先は spring の分だけ反り上げる
        z = self.ground + self.spec["spring"] * smooth01((t - 0.70) / 0.36) ** 1.5
        if self.spec["bottom"] != "wedge" and not self.platform:
            # かかとのある底は、後ろ側を足裏に沿って持ち上げて土踏まずの下を空ける
            raised = max(z, last.val(last.board, y) - 0.0075)
            z = raised + (z - raised) * smooth01((t - 0.42) / 0.20)
        # 境目より最低 4mm は下にする
        return min(z, last.val(self.feather, y) - 0.004)

    # {
    #   "責務": {"add": "面を登録する"},
    #   "処理": ["名前に部品名と左右を付けて grid を呼ぶ"],
    #   "引数": {"self": "このインスタンス", "what": "部品名", "rows": "輪の列", "m": "材質の名前", "part": "分類 (None は靴)", "loop": "輪を閉じるか", "line": "輪郭線の太さ"},
    #   "戻り値": {"ob": "オブジェクト"}
    # }
    def add(self, what, rows, m, part=None, loop=False, line=0.0007):
        side = self.last.side
        # 名前に左右を付けて面を作り、足の骨に追従させる
        return self.last.f.grid("%s_%s_%s" % (self.name, what, side), rows, self.mats[m], side,
                                line, loop=loop,
                                part=part or "shoes_" + side)

    # {
    #   "責務": {"cord": "管を登録する"},
    #   "処理": ["名前に部品名と左右を付けて tube を呼ぶ"],
    #   "引数": {"self": "このインスタンス", "what": "部品名", "pts": "点の列", "r": "太さ", "m": "材質の名前", "part": "分類 (None は靴)", "closed": "一周させるか", "line": "輪郭線の太さ"},
    #   "戻り値": []
    # }
    def cord(self, what, pts, r, m, part=None, closed=False, line=0.0005):
        # 名前に左右を付けて管 (ひもや縫い目) を作る
        side = self.last.side
        self.last.f.tube("%s_%s_%s" % (self.name, what, side), pts, r, self.mats[m], side, closed=closed,
                         part=part or "shoes_" + side, line=line)


# ================================================================ アッパー (甲)
# ---------------------------------------------------------------- アッパー (甲)
# {
#   "責務": {"opening_half": "履き口の半幅の制限を返す (ひも靴は前へ行くほど細い口にする)"},
#   "処理": ["ひも靴以外は制限しない", "甲の幅から細い口へなめらかに移し、閉じ目で丸く 0 にする"],
#   "引数": {"shoe": "靴", "t": "前後の割合", "w": "その位置の甲の半幅"},
#   "戻り値": {"o": "半幅 (0 で閉じる)"}
# }
def opening_half(shoe, t, w):
    a, b = shoe.spec["start"], shoe.spec["end"]
    # 口が閉じる位置より先は開けない
    if t >= b:
        return 0.0
    if "throat" not in shoe.spec or t < a:
        return 1.0
    # throat のある靴は、開きを少しずつ狭めて、閉じる直前で丸くすぼめる
    o = w + (shoe.spec["throat"] - w) * smooth01((t - a) / 0.12)
    return o * math.sqrt(max(0.0, min(1.0, (b - t) / 0.05)))


# {
#   "責務": {"collar_height": "履き口の高さを返す"},
#   "処理": ["かかとから側面の深さへ下げる", "ひも靴以外は閉じ目へ向けて甲の上面まで丸く上げる"],
#   "引数": {"shoe": "靴", "y": "前後の位置"},
#   "戻り値": {"z": "高さ"}
# }
def collar_height(shoe, y):
    last, spec = shoe.last, shoe.spec
    # ブーツは一定の高さで切る
    if "cut" in spec:
        return last.f.z(spec["cut"])
    t = (y - last.y0) / (last.y1 - last.y0)
    # かかと側の深さから横の深さへ、なめらかに移る
    depth = spec["heel"] + (spec["side"] - spec["heel"]) * smooth01((t - 0.04) / 0.34)
    z = last.val(last.board, y) + depth
    # 口が閉じる範囲では、履き口を甲の一番上まで持ち上げる
    if "throat" not in spec and spec["end"] > spec["start"] and t > spec["start"]:
        s = min(1.0, (t - spec["start"]) / (spec["end"] - spec["start"]))
        top = last.val(last.board, y) + last.val(last.high, y)
        z += max(0.0, top - z) * s ** 2.4
    return z


# {
#   "責務": {"half_ring": "断面の片側 (底の縁から甲の中央か履き口まで) を返す"},
#   "処理": ["角丸の輪郭を細かく作る", "履き口に入る所で切る", "等間隔の点にする"],
#   "引数": {"shoe": "靴", "y": "前後の位置", "e": "向き"},
#   "戻り値": {"pts": "点の列", "open": "履き口で切れたら True"}
# }
def half_ring(shoe, y, e):
    last = shoe.last
    w, h = last.val(last.w[e], y), last.val(last.high, y)
    # low は境目の線の高さ、base は中底の高さ
    base, low = last.val(last.board, y), last.val(shoe.feather, y)
    zc = collar_height(shoe, y)
    o = opening_half(shoe, (y - last.y0) / (last.y1 - last.y0), w)
    # 下の境目から中底の高さまでの立ち上がりを先に入れる
    xz, opened = [(w, low), (w, (low + base) / 2)], False
    for a in np.linspace(0, math.pi / 2, ARC):
        # 超楕円の断面を下から上へたどり、口の開きに入ったら打ち切る
        x, z = w * math.cos(a) ** (2 / POWER), base + h * math.sin(a) ** (2 / POWER)
        if o > 0 and z > zc and x <= o:
            px, pz = xz[-1]                                    # 線が波打たないように切る高さを補間する
            if pz < zc < z:
                k = (zc - pz) / (z - pz)
                xz.append((px + (x - px) * k, zc))
            opened = True
            break
        xz.append((x, z))
    p = np.array(xz)
    # 長さに沿って等間隔の POINTS 点に取り直し、どの断面も点数をそろえる
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    s = np.linspace(0, d[-1], POINTS)
    return [Vector((last.cx + e * float(x), float(y), float(z)))
            for x, z in zip(np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1]))], opened


# {
#   "責務": {"slant_mouth": "スリッパの口を上ほど前へ傾ける"},
#   "処理": ["足裏からの高さに応じて前へずらし、口から離れるほど弱める"],
#   "引数": {"shoe": "靴", "pts": "断面の点の列", "y": "断面の前後位置"},
#   "戻り値": {"pts": "ずらした点の列"}
# }
def slant_mouth(shoe, pts, y):
    last = shoe.last
    base = last.val(last.board, y)
    # 履き口を上の方ほど前へ傾ける。口の位置から 5cm で効果を消す
    fade = 1 - smooth01((y - last.at(shoe.spec["front"])) / 0.05)
    return [p + Vector((0, max(0.0, p.z - base) * 0.22 * fade, 0)) for p in pts]


# {
#   "責務": {"build_upper": "甲の面と履き口の縁を作る"},
#   "処理": ["左右の半分を前後に並べる", "面にする", "切れた端を一続きの縁にする"],
#   "引数": {"shoe": "靴"},
#   "戻り値": {"edges": "側ごとの履き口の点の列 (後ろから前)"}
# }
def build_upper(shoe):
    last = shoe.last
    front = last.at(shoe.spec["front"]) if "front" in shoe.spec else last.yb
    # front のある靴 (スリッパ) は、その位置より前だけを作る
    ys = [front] + [float(y) for y in last.ys if y > front + 0.001]
    edges = {}
    # 左右それぞれの半断面を並べて面にし、口の端の点を控える
    for e in (1, -1):
        rows, edges[e] = [], []
        for y in ys:
            pts, opened = half_ring(shoe, y, e)
            # 前が開く靴は、口の線を斜めにする
            if "front" in shoe.spec:
                pts = slant_mouth(shoe, pts, y)
            rows.append(pts)
            if opened:
                edges[e].append(pts[-1])
        shoe.add("upper%d" % (e > 0), rows, "main")
    # 左右の口の端をつないで履き口の縁にする
    if edges[1] and edges[-1] and "cut" not in shoe.spec:
        shoe.cord("collar", edges[1][::-1] + edges[-1], 0.0021, "trim")
    return edges


# ================================================================ ソール (底とかかと)
# ---------------------------------------------------------------- ソール (底)
# {
#   "責務": {"shallow_waist": "輪郭のくびれを浅くする"},
#   "処理": ["両端を固定して、へこみだけを隣の平均まで持ち上げる"],
#   "引数": {"w": "半幅の列"},
#   "戻り値": {"w": "くびれを浅くした列"}
# }
def shallow_waist(w):
    v = w.copy()
    # くびれを浅くするため、隣の平均より細い所を持ち上げる
    for _ in range(120):
        v[1:-1] = np.maximum(v[1:-1], (v[:-2] + v[2:]) / 2)
    return v


# {
#   "責務": {"sole_outline": "底の平面の輪郭を、前の端から一周の点にする"},
#   "処理": ["甲の半幅に張り出しを足す", "右を前から後ろへ、左を後ろから前へ並べる"],
#   "引数": {"shoe": "靴", "margin": "張り出し"},
#   "戻り値": {"loop": "(x, y) の列", "right": "右の縁", "left": "左の縁"}
# }
def sole_outline(shoe, margin):
    last = shoe.last
    # 厚底はくびれを浅くする
    wide = {e: shallow_waist(last.w[e]) if shoe.platform else last.w[e] for e in (1, -1)}
    ys = last.ys.copy()
    # 前後の端は margin だけ延ばして、幅 0 で閉じる
    ys[0] -= margin
    ys[-1] += margin
    k = np.ones(len(ys))
    k[0] = k[-1] = 0.0
    # 右側と左側の輪郭をつないで 1 周の点列にする
    right = [(last.cx + (wide[1][i] + margin) * k[i], float(y)) for i, y in enumerate(ys)]
    left = [(last.cx - (wide[-1][i] + margin) * k[i], float(y)) for i, y in enumerate(ys)]
    return right[::-1] + left[1:-1], right, left


# {
#   "責務": {"sole_point": "輪郭上の点を、底の上面から下面の間の高さに置く"},
#   "処理": ["上面と下面を補間する", "下へ行くほど内へ少し入れる"],
#   "引数": {"shoe": "靴", "xy": "輪郭の点", "k": "上面 0 から下面 1 の位置", "out": "中心線から外へ出す量"},
#   "戻り値": {"p": "点"}
# }
def sole_point(shoe, xy, k, out=0.0):
    x, y = xy
    # k は境目 (0) から接地側 (1) への割合
    zt, zb = shoe.last.val(shoe.feather, y) + 0.001, shoe.bottom(y)
    dx = x - shoe.last.cx
    # 横へ out だけずらす。中心線上の点は dx の大きさ以上に動かさない
    x = shoe.last.cx + dx + math.copysign(min(abs(dx), 1.0) and out, dx)
    return Vector((x, y, zt + (zb - zt) * k))


# {
#   "責務": {"sole_walls": "底の側面を、中底と薄い接地層に分けて作る"},
#   "処理": ["輪郭を一周する帯を高さごとに作る", "こばの細い線を付ける"],
#   "引数": {"shoe": "靴", "margin": "張り出し"},
#   "戻り値": []
# }
def sole_walls(shoe, margin):
    loop, _, _ = sole_outline(shoe, margin)
    split = max(0.45, 1 - 0.0045 / max(shoe.thick, 0.006))             # 接地層は約 4.5mm
    # 上の層 (midsole) と接地面の層 (outsole) を別の帯にする
    shoe.add("midsole", [[sole_point(shoe, p, k, out) for p in loop]
                         for k, out in ((0.0, -0.001), (0.12, 0.0), (split, 0.0))], "sole", "sole",
                             loop=True)
    shoe.add("outsole", [[sole_point(shoe, p, k, out) for p in loop]
                         for k, out in ((split, 0.0006), (0.9, 0.0004), (1.0, -0.0014))], "tread",
                             "sole", loop=True)
    # 底の境目の盛り上がりを管で作る
    shoe.cord("welt", [sole_point(shoe, p, 0.05, 0.0004) for p in loop], 0.0014, "welt", "sole", True)


# {
#   "責務": {"sole_caps": "底の上面 (中敷き) と下面をふさぐ"},
#   "処理": ["左右の縁を前後の位置ごとにつなぐ"],
#   "引数": {"shoe": "靴", "margin": "張り出し"},
#   "戻り値": []
# }
def sole_caps(shoe, margin):
    _, right, left = sole_outline(shoe, margin)
    # 中底と接地面を、左右の輪郭を結んで塞ぐ
    for what, k, m, out in (("insole", 0.0, "inner", -0.001), ("tread", 1.0, "tread", -0.0014)):
        rows = []
        for r, l in zip(right, left):
            a, b = sole_point(shoe, r, k, out), sole_point(shoe, l, k, out)
            rows.append([a.lerp(b, j / 6) for j in range(7)])
        shoe.add(what, rows, m, "sole", line=0.0)


# {
#   "責務": {"block_heel": "土踏まずの後ろに別部品のかかと台を作る"},
#   "処理": ["かかと側の輪郭を取り前面を平らに切る", "上は底の下面、下は少し絞って接地させる", "下面をふさぐ"],
#   "引数": {"shoe": "靴", "margin": "張り出し"},
#   "戻り値": []
# }
def block_heel(shoe, margin):
    last = shoe.last
    _, right, left = sole_outline(shoe, margin - 0.0008)
    # 足の長さの後ろ 29% をかかとにする
    face = last.at(0.29)
    r = [p for p in right if p[1] < face] + [(last.cx + last.val(last.w[1], face), face)]
    l = [p for p in left if p[1] < face] + [(last.cx - last.val(last.w[-1], face), face)]
    # かかとの前の面をまっすぐにつなぐ
    across = [(r[-1][0] + (l[-1][0] - r[-1][0]) * j / 8, face) for j in range(1, 8)]
    loop = r + across + l[::-1][:-1]
    mid = Vector((last.cx, (loop[0][1] + face) / 2, 0))
    rows = []
    # 上から接地面へ 4 段の輪を作る
    for k in (0.0, 0.5, 0.86, 1.0):
        row = []
        for x, y in loop:
            # 下へ行くほど 9% まですぼめる
            top, shrink = shoe.bottom(y) + 0.001, 1 - 0.09 * k
            z = top + (shoe.ground - top) * k
            row.append(Vector((mid.x + (x - mid.x) * shrink, mid.y + (y - mid.y) * shrink, z)))
        rows.append(row)
    shoe.add("heel", rows[:3], "heel", "sole", loop=True)
    shoe.add("heeltip", rows[2:], "tread", "sole", loop=True)
    centre = sum(rows[-1], Vector()) / len(rows[-1])
    # 最後の輪を中心へ集めて底を塞ぐ
    shoe.add("heelbase", [rows[-1], [centre] * len(loop)], "tread", "sole", loop=True, line=0.0)


# {
#   "責務": {"pin_heel": "パンプスの細いかかとを作る"},
#   "処理": ["底の後ろから接地面へ細くなる柱を作る"],
#   "引数": {"shoe": "靴"},
#   "戻り値": []
# }
def pin_heel(shoe):
    last = shoe.last
    # かかと寄り (0.09) にヒールを立てる
    y = last.at(0.09)
    top = shoe.bottom(y) + 0.002
    rows = []
    # (高さの割合, 半径)。上が太く、中ほどが細いピンヒール
    for t, r in ((0.0, 0.0), (0.0, 0.019), (0.3, 0.0105), (0.85, 0.0058), (1.0, 0.0072), (1.0, 0.0)):
        z = top + (shoe.ground - top) * t
        rows.append([Vector((last.cx + r * math.sin(a), y - 0.005 * t + r * math.cos(a), z))
                     for a in (2 * math.pi * i / 16 for i in range(16))])
    shoe.add("heel", rows, "heel", "sole", loop=True)


# {
#   "責務": {"build_sole": "底とかかとを作る"},
#   "処理": ["側面と上下面を作る", "形に合うかかとを足す"],
#   "引数": {"shoe": "靴"},
#   "戻り値": []
# }
def build_sole(shoe):
    # まず底の側面と上下の面を作る
    margin = 0.0030 if shoe.platform else 0.0022
    sole_walls(shoe, margin)
    sole_caps(shoe, margin)
    if shoe.platform:
        return
    # 厚底でなければ、型に応じたかかとを足す
    if shoe.spec["bottom"] == "heel":
        block_heel(shoe, margin)
    elif shoe.spec["bottom"] == "pin":
        pin_heel(shoe)


# ================================================================ 飾り
# ---------------------------------------------------------------- 飾り
# {
#   "責務": {"vamp_band": "閉じた甲を横切る平たい帯を作る"},
#   "処理": ["前後 2 本の甲の上の線を面でつなぐ"],
#   "引数": {"shoe": "靴", "y": "中心の前後位置", "half": "帯の半分の幅", "part": "分類"},
#   "戻り値": []
# }
def vamp_band(shoe, y, half, part):
    last = shoe.last
    rows = []
    for dy, lift in ((-half, 0.0006), (-half * 0.8, 0.0024), (half * 0.8, 0.0024), (half, 0.0006)):
        # 左右の端の少し内側 (10%〜90%) に帯を渡す
        xl, xr = last.cx - last.val(last.w[-1], y), last.cx + last.val(last.w[1], y)
        rows.append([last.surface(xl + (xr - xl) * (0.10 + 0.80 * j / 16), y + dy, lift)
                     for j in range(17)])
    shoe.add("band", rows, "trim", part)


# {
#   "責務": {"toe_stitch": "つま先の甲に U 字の縫い目を付ける"},
#   "処理": ["甲の上に U 字の点を並べて管にする"],
#   "引数": {"shoe": "靴", "back": "U の始まりの割合", "tip": "U の先の割合"},
#   "戻り値": []
# }
def toe_stitch(shoe, back, tip):
    last = shoe.last
    y0, y1 = last.at(back), last.at(tip)
    pts = []
    for i in range(25):
        # back から tip へ回る U 字の線
        a = math.pi * (i / 24 - 0.5)
        pts.append(last.surface(last.cx + 0.022 * math.sin(a), y0 + (y1 - y0) * math.cos(a) ** 0.6,
                                0.0006))
    shoe.cord("stitch", pts, 0.0010, "stitch", line=0.0)


# {
#   "責務": {"instep_strap": "履き口の左右を結ぶ甲のベルトとボタンを付ける"},
#   "処理": ["履き口の点を端にして足の上を渡す", "外側にボタンを付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "t": "前後の割合", "part": "分類"},
#   "戻り値": []
# }
def instep_strap(shoe, edges, t, part):
    last = shoe.last
    y = last.at(t)
    # 指定の前後位置に一番近い、左右の口の端を結ぶ
    a = min(edges[1], key=lambda p: abs(p.y - y))
    b = min(edges[-1], key=lambda p: abs(p.y - y))
    rows = []
    for dy, lift in ((-0.0055, 0.0), (-0.0045, 0.0016), (0.0045, 0.0016), (0.0055, 0.0)):
        row = []
        for j in range(17):
            x = a.x + (b.x - a.x) * j / 16
            # 足の甲より下がらないように、弧の高さを肌に合わせる
            arc = max(last.skin_top(x, y + dy) + GAP * 0.7, a.z + (b.z - a.z) * j / 16)
            row.append(Vector((x, y + dy, (a.z if j == 0 else b.z if j == 16 else arc) + lift)))
        rows.append(row)
    for row in rows:                                        # 中ほどの段差をならす
        for _ in range(3):
            row[1:-1] = [(p + q * 2 + r) / 4 for p, q, r in zip(row, row[1:], row[2:])]
    shoe.add("strap", rows, "accent", part)
    j = 2 if last.s > 0 else -3                              # 列の先頭は +x 側。ボタンは体の外側に付ける
    last.f.button("%s_button_%s" % (shoe.name, last.side), rows[1][j].lerp(rows[2][j], 0.5),
                  Vector((last.s * 0.7, 0, 0.7)), 0.0048, shoe.mats["metal"], last.side, part=part)


# {
#   "責務": {"ribbon": "甲の閉じ目に小さなリボンを付ける"},
#   "処理": ["左右の輪と垂れを管で作る", "結び目を足す"],
#   "引数": {"shoe": "靴", "part": "分類"},
#   "戻り値": []
# }
def ribbon(shoe, part):
    last = shoe.last
    c = last.surface(last.cx, last.at(shoe.spec["end"] + 0.035), 0.0022)
    for sx in (1, -1):
        loop = [c + Vector(d) for d in ((0, 0, 0), (sx * 0.012, -0.006, 0.004), (sx * 0.020, 0, 0.001),
                                        # 中心から左右へ輪を描く
                                        (sx * 0.012, 0.006, 0.0), (0, 0, 0))]
        shoe.cord("bow", loop, 0.0024, "accent", part)
        # 輪の根元から垂れる先と、結び目
        shoe.cord("bowtail",
                  [c, c + Vector((sx * 0.007, 0.010, -0.001)),
                   c + Vector((sx * 0.012, 0.018, -0.005))],
                  0.0020, "accent", part)
    last.f.button("%s_knot_%s" % (shoe.name, last.side), c, Vector((0, 0.3, 1)), 0.0040,
                  shoe.mats["accent"],
                  last.side, part=part)


# {
#   "責務": {"tongue": "口の下から足の甲に沿って立ち上がるタンを作る"},
#   "処理": ["足の甲の高さを左右に測ってならし、面にする", "上端に縁を付ける"],
#   "引数": {"shoe": "靴"},
#   "戻り値": {"top": "位置 y のタン中央の高さを返す関数"}
# }
def tongue(shoe):
    last = shoe.last
    ys = np.linspace(last.at(0.30), last.at(shoe.spec["end"] + 0.02), 18)
    # 舌の高さは、中央付近の足の甲に合わせてならす
    mid = np.array([max(last.skin_top(last.cx + dx, y) for dx in (-0.012, 0.0, 0.012)) + GAP
                    for y in ys])
    mid = smooth_over(mid, mid, 6)
    rows = []
    for i, y in enumerate(ys):
        # 先へ行くほど少し狭くする
        half = 0.019 - 0.003 * i / 17
        rows.append([Vector((last.cx + half * (j / 4 - 1), y, mid[i] - 0.004 * (j / 4 - 1) ** 2))
                     for j in range(9)])
    shoe.add("tongue", rows, "tongue")
    shoe.cord("tonguerim", rows[0], 0.0022, "trim")
    # ひもが舌にめり込まないように、舌の高さを引ける関数を返す
    return lambda y: float(np.interp(y, ys, mid))


# {
#   "責務": {"laces": "タンの上で左右の履き口を交互に結ぶ靴ひもと蝶結びを付ける"},
#   "処理": ["履き口の点を前後に選ぶ", "交差するひもを掛ける", "上端に蝶結びを付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "top": "タンの高さの関数", "part": "分類"},
#   "戻り値": []
# }
def laces(shoe, edges, top, part):
    last = shoe.last
    ys = np.linspace(last.at(0.41), last.at(shoe.spec["end"] - 0.04), 5)
    # ひも穴の位置は、口の端の点から前後位置が近いものを選ぶ
    pick = {e: [min(edges[e], key=lambda p: abs(p.y - y)) for y in ys] for e in (1, -1)}
    for i in range(len(ys) - 1):
        for e in (1, -1):
            a, b = pick[e][i], pick[-e][i + 1]
            m = (a + b) / 2
            # 左右を交互に上にして交差させ、舌にめり込まないようにする
            m.z = max(m.z, top(m.y) + 0.0022 + 0.0008 * (e > 0))
            shoe.cord("lace", [a + Vector((0, 0, 0.0015)), m, b + Vector((0, 0, 0.0015))], 0.0017,
                      "lace", part,
                      line=0.0002)
    y = float(ys[0]) - 0.004
    # 一番手前の位置で蝶結びにする
    knot = Vector((last.cx, y, top(y) + 0.004))
    for sx in (1, -1):
        shoe.cord("lacebow", [knot + Vector(d) for d in ((0, 0, 0), (sx * 0.012, -0.004, 0.006),
                  (sx * 0.022, 0.003, 0.001), (sx * 0.010, 0.005, 0.0), (0, 0, 0),
                      (sx * 0.008, 0.014, -0.002),
                  (sx * 0.016, 0.022, -0.009))], 0.0017, "lace", part, line=0.0002)


# ---------------------------------------------------------------- 靴の種類ごと
# {
#   "責務": {"decorate_loafer": "ローファーの甲の帯と縫い目 (紐なし)"},
#   "処理": ["帯を渡す", "つま先に U 字の縫い目を付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "part": "分類"},
#   "戻り値": []
# }
def decorate_loafer(shoe, edges, part):
    # 甲の帯と、つま先の U 字の縫い目
    vamp_band(shoe, shoe.last.at(0.72), 0.007, part)
    toe_stitch(shoe, 0.78, 0.96)


# {
#   "責務": {"decorate_strap": "ストラップ靴の甲のベルト"},
#   "処理": ["甲にベルトを渡す", "衣装用はリボンも付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "part": "分類"},
#   "戻り値": []
# }
def decorate_strap(shoe, edges, part):
    # 甲を渡るベルト。部品が strap のときだけリボンを足す
    instep_strap(shoe, edges, 0.57, part)
    if part == "strap":
        ribbon(shoe, part)


# {
#   "責務": {"side_stripes": "スニーカーの両側面に斜めの線を付ける"},
#   "処理": ["土踏まずの下からひもの下へ、甲の側面に沿う線を 2 本引く"],
#   "引数": {"shoe": "靴"},
#   "戻り値": []
# }
def side_stripes(shoe):
    last = shoe.last
    for e in (1, -1):
        for off in (0.0, 0.085):
            pts = []
            for i in range(9):
                # 前寄りへ斜めに上がる 2 本の線
                y = last.at(0.22 + off + 0.26 * i / 8)
                base = last.val(last.board, y)
                z = base + 0.002 + min(0.027, last.val(last.high, y) * 0.55) * i / 8
                # 高さから超楕円の式で逆算して、甲の面の上の x を求める
                u = min(0.999, max(0.0, z - base) / last.val(last.high, y))
                x = last.val(last.w[e], y) * (1 - u ** POWER) ** (1 / POWER) + 0.0006
                pts.append(Vector((last.cx + e * x, y, z)))
            shoe.cord("side", pts, 0.0021, "trim", line=0.0)


# {
#   "責務": {"decorate_sneaker": "スニーカーのタン・ひも・つま先の切り替え・底の線"},
#   "処理": ["タンとひもを作る", "つま先の縫い目と底の線を付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "part": "分類"},
#   "戻り値": []
# }
def decorate_sneaker(shoe, edges, part):
    # 舌と靴ひも、側面の線
    laces(shoe, edges, tongue(shoe), part)
    side_stripes(shoe)
    last = shoe.last
    y = last.at(0.84)
    # つま先の切り替え線と、底の帯
    w = min(last.val(last.w[1], y), last.val(last.w[-1], y))
    shoe.cord("toecap",
              [last.surface(last.cx + w * 0.93 * (i / 12 - 1), y - 0.012 * (i / 12 - 1) ** 2,
                            0.0008)
                         for i in range(25)], 0.0014, "trim")
    loop, _, _ = sole_outline(shoe, 0.0030 if shoe.platform else 0.0022)
    shoe.cord("stripe", [sole_point(shoe, p, 0.42, 0.0006) for p in loop], 0.0014, "trim", "sole",
              True, 0.0)


# {
#   "責務": {"decorate_slipper": "スリッパの口の太い縁"},
#   "処理": ["甲の後ろ端に沿って太い管を付ける"],
#   "引数": {"shoe": "靴", "edges": "履き口の点の列", "part": "分類"},
#   "戻り値": []
# }
def decorate_slipper(shoe, edges, part):
    front = shoe.last.at(shoe.spec["front"])
    # slant_mouth と同じ傾きの端に縁を付ける
    a = slant_mouth(shoe, half_ring(shoe, front, 1)[0], front)
    b = slant_mouth(shoe, half_ring(shoe, front, -1)[0], front)
    shoe.cord("cuff", a + b[::-1][1:], 0.0046, "trim", line=0.0006)


DECOR = {"loafer": decorate_loafer, "strap": decorate_strap, "sneaker": decorate_sneaker,
         "slipper": decorate_slipper}


# ================================================================ 入口
# {
#   "責務": {"materials": "靴で使う材質をまとめて作る"},
#   "処理": ["甲・底・縁などの色を決める"],
#   "引数": {"f": "体型情報 Fit", "color": "甲の色", "sole": "底の色", "trim": "縁の色", "accent": "ベルトの色", "gloss": "つや"},
#   "戻り値": {"mats": "材質の辞書"}
# }
def materials(f, color, sole, trim, accent, gloss):
    k = lambda c, v: tuple(x * v for x in c)
    # 明るい色の靴は糸を暗く、暗い色の靴は糸を明るくする
    light = sum(color) > 600
    return {"main": f.mat(color, gloss=gloss), "sole": f.mat(sole), "trim": f.mat(trim, gloss=0.2),
            "tread": f.mat(k(sole, 0.72)),
                "welt": f.mat(k(sole, 0.82) if sum(sole) > 500 else k(sole, 1.5)),
            "heel": f.mat(k(sole, 0.9)), "inner": f.mat(k(color, 0.78)), "tongue": f.mat(k(color, 0.95)),
            "accent": f.mat(accent, gloss=gloss), "lace": f.mat(accent),
                "metal": f.mat(BRASS, gloss=0.9),
            "stitch": f.mat(k(color, 0.82) if light else tuple(min(255, x * 1.45 + 12) for x in color))}


# {
#   "責務": {"make_shoe": "片足の靴を組み立てる"},
#   "処理": ["木型を作る", "甲・底・飾りの順に作る"],
#   "引数": {"f": "体型情報 Fit", "pts": "脚の肌の点", "s": "左右", "style": "形の名前", "mats": "材質の辞書", "name": "部品名の接頭辞", "sole": "底の厚さの指定", "size": "大きさの倍率", "part": "ベルトやひもの分類 (None は靴)"},
#   "戻り値": {"shoe": "組み立てた靴"}
# }
def make_shoe(f, pts, s, style, mats, name, sole=0.018, size=1.0, part=None):
    # 木型、靴の順に作り、アッパー、底、飾りを組み立てる
    shoe = Shoe(Last(f, pts, s, size), style, mats, name, sole)
    edges = shoe.edges = build_upper(shoe)
    build_sole(shoe)
    if style in DECOR:
        DECOR[style](shoe, edges, part or "shoes_" + shoe.last.side)
    return shoe


# {
#   "責務": {"make_base": "甲の無い履き物 (草履) の台だけを作る"},
#   "処理": ["木型を作る", "底を作る"],
#   "引数": {"f": "体型情報 Fit", "pts": "脚の肌の点", "s": "左右", "mats": "材質の辞書", "name": "部品名の接頭辞", "sole": "底の厚さの指定"},
#   "戻り値": {"shoe": "組み立てた台"}
# }
def make_base(f, pts, s, mats, name, sole=0.018):
    # ぞうり形の底だけを作る (鼻緒などは呼び出し側で足す)
    shoe = Shoe(Last(f, pts, s), "zori", mats, name, sole)
    build_sole(shoe)
    return shoe


# {
#   "責務": {"build_pair": "衣装用の左右の靴を作る (outfit_templates.shoes の本体)"},
#   "処理": ["足の点を測る", "材質を作る", "左右を作る"],
#   "引数": {"f": "体型情報 Fit", "color": "甲の色", "sole_color": "底の色", "style": "loafer / strap / sneaker", "accent": "ベルトやひもの色", "sole_h": "底の厚さの指定", "gloss": "つや", "name": "部品名の接頭辞"},
#   "戻り値": []
# }
def build_pair(f, color, sole_color, style, accent, sole_h, gloss, name):
    # 肌の点と材質は左右で共通なので一度だけ用意する
    pts = skin_points(f)
    trim = accent or sole_color
    mats = materials(f, color, sole_color, trim, trim, gloss)
    # 右足、左足の順に作る
    for s in (1, -1):
        make_shoe(f, pts, s, style, mats, name, sole_h, part="strap")
