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


# {
#   "責務": { "_Cage": "四角面だけのかごを組み立てる入れ物" },
#   "フィールド": {"v": "頂点の基準座標", "f": "四角面の頂点番号", "tags": "面ごとの部位と位置", "part": "今追加している部位番号", "u": "今追加している面の位置 (None なら高さ)"},
#   "処理": ["頂点と面を追加する", "輪をつなぐ", "輪をふさぐ"]
# }
class _Cage:
    """四角面だけのかごを組み立てる入れ物。頂点は基準座標で持つ。"""
    # {
    #   "責務": { "__init__": "空のかごを用意する" },
    #   "処理": ["頂点と面の一覧を空にする", "部位を胴にする"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def __init__(self):
        self.v, self.f = [], []
        self.tags = []                  # 面ごとの (部位, 位置)。服の切り出しに使う
        self.part, self.u = TORSO, None

    # {
    #   "責務": { "face": "四角面を1枚追加する" },
    #   "処理": ["位置 u を決める", "面と部位の印を記録する"],
    #   "引数": {"idx": "面の頂点番号"},
    #   "戻り値": []
    # }
    def face(self, idx):
        u = self.u if self.u is not None else sum(self.v[i].z for i in idx) / len(idx)
        self.f.append(tuple(idx))
        self.tags.append((self.part, u))

    # {
    #   "責務": { "vert": "頂点を1つ追加する" },
    #   "処理": ["頂点を一覧に足す"],
    #   "引数": {"p": "基準座標"},
    #   "戻り値": {"index": "追加した頂点の番号"}
    # }
    def vert(self, p):
        self.v.append(Vector(p))
        return len(self.v) - 1

    # {
    #   "責務": { "ring": "点の輪を頂点として追加する" },
    #   "処理": ["各点を順に追加する"],
    #   "引数": {"pts": "点の一覧"},
    #   "戻り値": {"indices": "頂点番号の一覧"}
    # }
    def ring(self, pts):
        return [self.vert(p) for p in pts]

    # {
    #   "責務": { "bridge": "2つの輪の間に面を張る" },
    #   "処理": ["隣り合う点どうしを四角面にする"],
    #   "引数": {"a": "手前の輪", "b": "次の輪", "skip": "面を張らない位置"},
    #   "戻り値": []
    # }
    def bridge(self, a, b, skip=()):
        n = len(a)
        for i in range(n):
            if i not in skip:
                j = (i + 1) % n
                self.face((a[i], a[j], b[j], b[i]))

    # {
    #   "責務": { "cap": "輪を四角面のはしごでふさぐ" },
    #   "処理": ["両側の点を順に面にする"],
    #   "引数": {"r": "偶数点の輪"},
    #   "戻り値": []
    # }
    def cap(self, r):
        """偶数点の輪を四角面のはしごでふさぐ。"""
        n = len(r)
        for i in range(n // 2 - 1):
            self.face((r[i], r[i + 1], r[n - 2 - i], r[n - 1 - i]))


# {
#   "責務": { "_fit": "細分化の曲面が設計点を通るようにかごを補正する" },
#   "処理": ["辺と頂点の次数を求める", "曲面上の位置との差を足し戻すのを繰り返す"],
#   "引数": {"verts": "設計点", "faces": "四角面", "iters": "繰り返し回数"},
#   "戻り値": {"V": "補正後の頂点座標"}
# }
def _fit(verts, faces, iters=5):
    """細分化の極限曲面が verts を通るように、かごの頂点を補正する。"""
    T = np.array([tuple(v) for v in verts])
    F = np.array(faces)
    edges = _quad_edges(F)
    # 頂点の次数
    val = np.zeros(len(T))
    np.add.at(val, edges.ravel(), 1)
    V = T.copy()
    for _ in range(iters):
        # 曲面上の位置と設計点の差を足し戻す
        V += 0.85 * (T - _limit_points(V, F, edges, val))
    return V


# {
#   "責務": { "_quad_edges": "四角面の一覧から重複の無い辺を作る" },
#   "処理": ["4辺を集める", "向きを揃えて重複を除く"],
#   "引数": {"F": "四角面の配列"},
#   "戻り値": {"edges": "辺の配列"}
# }
def _quad_edges(F):
    pairs = np.concatenate([F[:, [i, (i + 1) % 4]] for i in range(4)])
    return np.unique(np.sort(pairs, axis=1), axis=0)


# {
#   "責務": { "_limit_points": "各頂点が細分化後に移る位置を計算する" },
#   "処理": ["辺で隣り合う点を足す", "対角の点を足す", "極限位置の式に当てはめる"],
#   "引数": {"V": "かごの頂点", "F": "四角面", "edges": "辺", "val": "頂点の次数"},
#   "戻り値": {"lim": "極限位置"}
# }
def _limit_points(V, F, edges, val):
    E, D = np.zeros_like(V), np.zeros_like(V)
    np.add.at(E, edges[:, 0], V[edges[:, 1]])
    np.add.at(E, edges[:, 1], V[edges[:, 0]])
    for i in range(4):
        np.add.at(D, F[:, i], V[F[:, (i + 2) % 4]])
    return (val[:, None] ** 2 * V + 4 * E + D) / (val * (val + 5))[:, None]


# {
#   "責務": { "_bump": "一部分だけを膨らませる滑らかな山の形" },
#   "処理": ["中心からの距離で 0..1 を返す"],
#   "引数": {"z": "調べる位置", "z0": "山の中心", "half": "山の半幅"},
#   "戻り値": {"weight": "効き具合"}
# }
def _bump(z, z0, half):
    t = (z - z0) / half
    return (1 - t * t) ** 2 if abs(t) < 1 else 0.0


# {
#   "責務": { "HQBody": "mb.Body と同じ使い方の高精細版素体" },
#   "フィールド": {"subdiv": "細分化の回数 (0 はかごのまま)"},
#   "処理": ["かごを組む", "細分化する", "足裏と腰を整える"]
# }
class HQBody(mb.Body):
    """mb.Body と同じ引数・属性・メソッドを持つ高精細版。subdiv=0 でかごのまま返す。"""

    # {
    #   "責務": { "__init__": "細分化回数を控えて素体を作る" },
    #   "処理": ["subdiv を保存する", "親クラスで作る"],
    #   "引数": {"params": "体型", "pose": "ポーズ", "skin": "肌色", "name": "オブジェクト名", "subdiv": "細分化回数", "sizes": "体型の上書き"},
    #   "戻り値": []
    # }
    def __init__(self, params=None, pose=None, skin=(255, 228, 214), name="Body",
                 subdiv=2, **sizes):
        self.subdiv = subdiv
        super().__init__(params, pose, skin, name, **sizes)

    # {
    #   "責務": { "neck": "首を切り分ける位置を返す" },
    #   "処理": ["実寸に直して返す"],
    #   "引数": {},
    #   "戻り値": {"center": "首の中心", "radius": "首の半径"}
    # }
    def neck(self):
        """首を切り分ける位置: (中心(実寸), 半径(m))。別の頭を載せるときに使う。"""
        k = self.k
        return Vector((0, 0.009 * k, NECK_Z * k)), 0.0285 * k

    # ---- 胴 ----
    # {
    #   "責務": { "_torso_target": "胴の輪の1点の目標位置を作る" },
    #   "処理": ["高さに応じた断面を選ぶ", "楕円に近い形に置く", "胸と尻の丸みを足す", "股の輪は前後を下げる"],
    #   "引数": {"r": "輪の番号", "c": "周方向の番号"},
    #   "戻り値": {"point": "基準座標の点"}
    # }
    def _torso_target(self, r, c):
        z = ROWS[r]
        a = TAU * c / SEG
        s, co = math.sin(a), math.cos(a)
        # 首まわりと胴体で断面の決め方が違う
        w, f, b = self._neck_section(z) if z > 1.19 else self._trunk_section(z)
        x = w * math.copysign(abs(s) ** 0.9, s)
        y = -f * abs(co) ** 0.9 if co > 1e-6 else b * abs(co) ** 0.9
        y = self._shape_chest(y, z, a, s, co)
        y = self._shape_hips(y, z, a, co)
        if r == 0:
            z = self._crotch_ring_z(z, s, co)
        return Vector((x, y, z))


    # {
    #   "責務": { "_neck_section": "首の断面の寸法を返す" },
    #   "処理": ["高さごとの表を引く", "首の付け根は肩幅を掛ける"],
    #   "引数": {"z": "基準高さ"},
    #   "戻り値": {"section": "半幅と前と後ろの厚み"}
    # }
    def _neck_section(self, z):
        w, f, b = {1.196: (0.062, 0.028, 0.038), 1.212: (0.034, 0.022, 0.030),
                   1.240: (0.0275, 0.019, 0.037), 1.275: (0.027, 0.021, 0.037),
                   1.305: (0.028, 0.022, 0.038)}[z]
        if z == 1.196:
            w *= self.params.shoulder
        return w, f, b


    # {
    #   "責務": { "_trunk_section": "胴体の断面の寸法を返す" },
    #   "処理": ["体型の断面を取る", "腰は腿へつなぐ", "肩の外側を抑える"],
    #   "引数": {"z": "基準高さ"},
    #   "戻り値": {"section": "半幅と前と後ろの厚み"}
    # }
    def _trunk_section(self, z):
        w, f, b = self.section(z)
        if z < 0.86:
            w = self._join_hips(w, z)
        if 1.10 < z < 1.19:                                  # 肩の外側は腕の輪が作る
            w = min(w, (0.088 if z < 1.17 else 0.082) * self.params.shoulder)
        return w, f, b


    # {
    #   "責務": { "_join_hips": "腰の張り出しを腿の外形につなぐ" },
    #   "処理": ["腿の外端を求める", "高さに応じて幅を寄せる"],
    #   "引数": {"w": "腰の半幅", "z": "基準高さ"},
    #   "戻り値": {"w": "つないだ半幅"}
    # }
    def _join_hips(self, w, z):
        x_leg, _, rx, _ = self._leg_at(0.745)
        edge = x_leg + rx
        return max(w, edge * (0.975 if z < 0.80 else 0.99)) if z < 0.83 else (w + edge) / 2


    # {
    #   "責務": { "_shape_chest": "胸のなだらかな丸みを足す" },
    #   "処理": ["胸の高さと左右の位置だけ前へ出す"],
    #   "引数": {"y": "奥行き", "z": "高さ", "a": "周の角度", "s": "sin", "co": "cos"},
    #   "戻り値": {"y": "丸みを足した奥行き"}
    # }
    def _shape_chest(self, y, z, a, s, co):
        if co > 0.3 and abs(s) > 0.2:
            y -= (0.008 * self.params.bust * _bump(z, 1.083, 0.05)
                  * _bump(abs(a - TAU * (a > math.pi)), 0.6, 0.6))
        return y


    # {
    #   "責務": { "_shape_hips": "おしりの丸みを足す" },
    #   "処理": ["背中側だけ後ろへ出す"],
    #   "引数": {"y": "奥行き", "z": "高さ", "a": "周の角度", "co": "cos"},
    #   "戻り値": {"y": "丸みを足した奥行き"}
    # }
    def _shape_hips(self, y, z, a, co):
        if co < -0.3:
            side = abs(a - math.pi)
            y += 0.008 * self.params.hips * _bump(z, 0.822, 0.075) * (0.35 + _bump(side, 0.65, 0.65))
        return y


    # {
    #   "責務": { "_crotch_ring_z": "股の上の輪の高さを前後で下げる" },
    #   "処理": ["左右は上げ前後は下げる"],
    #   "引数": {"z": "高さ", "s": "sin", "co": "cos"},
    #   "戻り値": {"z": "調整後の高さ"}
    # }
    def _crotch_ring_z(self, z, s, co):
        return z + (0.012 * s * s - 0.010 * max(co, 0) ** 4 - 0.016 * max(-co, 0) ** 4)

    # ---- 脚と足 ----
    # {
    #   "責務": { "_leg_at": "指定の高さの脚の断面を補間する" },
    #   "処理": ["脚の表を高さで補間する"],
    #   "引数": {"z": "基準高さ"},
    #   "戻り値": {"values": "中心xと中心yと半径xと半径y"}
    # }
    def _leg_at(self, z):
        zs = [t[0] for t in self.leg][::-1]
        return [float(np.interp(z, zs, [t[i] for t in self.leg][::-1])) for i in (1, 2, 3, 4)]

    # {
    #   "責務": { "_leg": "片脚と足を組み立てる" },
    #   "処理": ["脚の輪をつなぐ", "足の輪をつなぐ", "つま先をふさぐ"],
    #   "引数": {"g": "かご", "side": "左右 (-1 か 1)", "top": "付け根の輪"},
    #   "戻り値": []
    # }
    def _leg(self, g, side, top):
        ang = [math.radians(-30 + 30 * j) for j in range(12)]   # 0=前, 90=外側
        prev = self._thigh_and_shin(g, side, top, ang)
        prev = self._foot(g, side, prev, ang)
        g.cap(prev[1:] + prev[:1])                              # 左右対称にふさぐ


    # {
    #   "責務": { "_thigh_and_shin": "腿からすねまでの輪をつなぐ" },
    #   "処理": ["高さごとに輪を作ってつなぐ"],
    #   "引数": {"g": "かご", "side": "左右", "prev": "直前の輪", "ang": "周の角度一覧"},
    #   "戻り値": {"prev": "最後の輪"}
    # }
    def _thigh_and_shin(self, g, side, prev, ang):
        for z in LEG_Z:
            r = g.ring([self._leg_point(z, side, th) for th in ang])
            g.bridge(prev, r)
            prev = r
        return prev


    # {
    #   "責務": { "_leg_point": "脚の輪の1点を作る" },
    #   "処理": ["楕円上の点を取る", "前後の起伏を足す", "左右の起伏を足す"],
    #   "引数": {"z": "高さ", "side": "左右", "th": "周の角度"},
    #   "戻り値": {"point": "点の座標"}
    # }
    def _leg_point(self, z, side, th):
        x, y, rx, ry = self._leg_at(z)
        s, c = math.sin(th), math.cos(th)
        px, py = x + rx * s, y - ry * c
        py = self._shape_knee(py, z, c)
        py = self._shape_calf(py, z, c)
        py = self._shape_shin(py, z, c)
        py = self._shape_thigh(py, z, c)
        px = self._shape_calf_sides(px, z, s)
        px = x + (px - x) * (1 - 0.10 * _bump(z, 0.120, 0.085))         # 足首を細く
        pz = z + 0.004 * s if z > 0.7 else z
        return side * max(px, 0.0025), py, pz


    # {
    #   "責務": { "_shape_knee": "ひざ頭とひざ裏の起伏を足す" },
    #   "処理": ["前は出し後ろはくぼませる"],
    #   "引数": {"py": "奥行き", "z": "高さ", "c": "前向きの度合い"},
    #   "戻り値": {"py": "調整後の奥行き"}
    # }
    def _shape_knee(self, py, z, c):
        py -= 0.0035 * _bump(z, 0.450, 0.040) * max(c, 0) ** 4          # ひざ頭
        py -= 0.0025 * _bump(z, 0.440, 0.035) * max(-c, 0) ** 4         # ひざ裏のくぼみ
        return py


    # {
    #   "責務": { "_shape_calf": "ふくらはぎの後ろの膨らみを足す" },
    #   "処理": ["後ろ側だけ出す"],
    #   "引数": {"py": "奥行き", "z": "高さ", "c": "前向きの度合い"},
    #   "戻り値": {"py": "調整後の奥行き"}
    # }
    def _shape_calf(self, py, z, c):
        py += 0.0050 * self.params.shin * _bump(z, 0.335, 0.110) * max(-c, 0) ** 2
        return py


    # {
    #   "責務": { "_shape_shin": "すねを前へ出す" },
    #   "処理": ["反り膝に見えないようにする"],
    #   "引数": {"py": "奥行き", "z": "高さ", "c": "前向きの度合い"},
    #   "戻り値": {"py": "調整後の奥行き"}
    # }
    def _shape_shin(self, py, z, c):
        py -= 0.0070 * _bump(z, 0.310, 0.170) * max(c, 0) ** 2
        return py


    # {
    #   "責務": { "_shape_thigh": "腿の前の丸みを足す" },
    #   "処理": ["前側だけ出す"],
    #   "引数": {"py": "奥行き", "z": "高さ", "c": "前向きの度合い"},
    #   "戻り値": {"py": "調整後の奥行き"}
    # }
    def _shape_thigh(self, py, z, c):
        py -= 0.0035 * _bump(z, 0.600, 0.130) * max(c, 0) ** 2
        return py


    # {
    #   "責務": { "_shape_calf_sides": "ふくらはぎの内外の張り出しを足す" },
    #   "処理": ["外側と内側を別の高さで調整する"],
    #   "引数": {"px": "左右位置", "z": "高さ", "s": "外向きの度合い"},
    #   "戻り値": {"px": "調整後の左右位置"}
    # }
    def _shape_calf_sides(self, px, z, s):
        px += 0.0030 * _bump(z, 0.350, 0.090) * max(s, 0) ** 2          # 外側
        px -= 0.0022 * _bump(z, 0.335, 0.090) * max(-s, 0) ** 2         # 内側
        return px


    # {
    #   "責務": { "_foot": "足首からつま先までの輪をつなぐ" },
    #   "処理": ["足の表の順に輪を作ってつなぐ"],
    #   "引数": {"g": "かご", "side": "左右", "prev": "足首の輪", "ang": "周の角度一覧"},
    #   "戻り値": {"prev": "つま先の輪"}
    # }
    def _foot(self, g, side, prev, ang):
        g.part = FOOT_PART
        F = self.params.foot
        cx, cy = self._leg_at(0.09)[:2]
        for spec in FOOT:
            r = g.ring(self._foot_ring(spec, side, ang, cx, cy, F))
            g.bridge(prev, r)
            prev = r
        return prev


    # {
    #   "責務": { "_foot_ring": "足の輪1本分の点を作る" },
    #   "処理": ["甲側と底側の中点を取る", "その周りに丸く並べる"],
    #   "引数": {"spec": "足の表の1行", "side": "左右", "ang": "周の角度一覧", "cx": "足の中心x", "cy": "足首のy", "F": "足の大きさ"},
    #   "戻り値": {"pts": "点の一覧"}
    # }
    def _foot_ring(self, spec, side, ang, cx, cy, F):
        yf, zf, yb, zb, w = spec
        front = Vector((0, cy + (yf - cy) * F, zf * F))
        back = Vector((0, cy + (yb - cy) * F, zb * F))
        mid, half = (front + back) / 2, (front - back) / 2
        pts = []
        for th in ang:
            s, c = math.sin(th), math.cos(th)
            q = mid + half * math.copysign(abs(c) ** 0.75, c)
            px = cx + w * F * math.copysign(abs(s) ** 0.8, s)
            pts.append((side * max(px, 0.003), q.y, q.z))
        return pts

    # ---- 腕と手 ----
    # {
    #   "責務": { "_frame": "手の座標系を基準単位で返す" },
    #   "処理": ["実寸の手首位置を身長の比で割る"],
    #   "引数": {"side": "左右"},
    #   "戻り値": {"frame": "手首と指先向きと手のひら向きと親指向き"}
    # }
    def _frame(self, side):
        """手の座標系を基準単位で返す: (手首, 指先 d, 手のひら n, 親指側 t)。"""
        wrist, d, n, t = self.hand_frame(side)
        return wrist / self.k, d, n, t

    # {
    #   "責務": { "_arm": "肩から手先までを組み立てる" },
    #   "処理": ["肩の輪を作る", "腕の輪をつなぐ", "手を作る"],
    #   "引数": {"g": "かご", "side": "左右", "hole": "胴に開けた腕の穴の頂点"},
    #   "戻り値": []
    # }
    def _arm(self, g, side, hole):
        _, _, n, t = self._frame(side)
        prev = self._shoulder(g, side, hole, n, t)
        prev = self._arm_tube(g, side, prev, n, t)
        g.part, g.u = HAND, 2.0
        self._hand_cage(g, side, prev)


    # {
    #   "責務": { "_arm_pos": "腕の骨に沿った位置を基準単位で返す" },
    #   "処理": ["腕の位置を身長の比で割る"],
    #   "引数": {"side": "左右", "u": "腕の位置 (0=肩 1=肘 2=手首)"},
    #   "戻り値": {"point": "位置"}
    # }
    def _arm_pos(self, side, u):
        return self.arm_point(side, u)[0] / self.k


    # {
    #   "責務": { "_arm_circle": "腕の断面の輪を作る" },
    #   "処理": ["親指向きと手のひら向きから断面の軸を作る", "10点を楕円に置く"],
    #   "引数": {"center": "中心", "axis": "腕の向き", "r1": "親指方向の半径", "r2": "手のひら方向の半径", "n": "手のひら向き", "t": "親指向き"},
    #   "戻り値": {"pts": "10点"}
    # }
    def _arm_circle(self, center, axis, r1, r2, n, t):
        # 断面の 10 点。0..4 が手の甲 (親指側→小指側)、5..9 が手のひら側 (小指側→親指側)
        phi = [math.radians(-18 - 36 * j) for j in range(10)]
        e1 = (t - axis * t.dot(axis)).normalized()
        e2 = n - axis * n.dot(axis)
        e2 = (e2 - e1 * e2.dot(e1)).normalized()
        return [center + e1 * (r1 * math.cos(p)) + e2 * (r2 * math.sin(p)) for p in phi]


    # {
    #   "責務": { "_shoulder": "肩の丸みの輪を作って胴の穴につなぐ" },
    #   "処理": ["胴と上腕の中間の向きに輪を置く", "穴の頂点と対応させてつなぐ"],
    #   "引数": {"g": "かご", "side": "左右", "hole": "腕の穴", "n": "手のひら向き", "t": "親指向き"},
    #   "戻り値": {"ring": "肩の輪"}
    # }
    def _shoulder(self, g, side, hole, n, t):
        axis0 = self.arm_point(side, 0.05)[1]
        sh = self._arm_circle(self._arm_pos(side, 0.07) + Vector((side * 0.002, 0, 0)),
                              (Vector((side, 0, -0.55)).normalized() + axis0).normalized(),
                              0.030, 0.0285, n, t)
        prev = self._match_hole(g, hole, sh)
        r = g.ring(sh)
        g.part, g.u = ARM, 0.07
        g.bridge(prev, r)
        return r


    # {
    #   "責務": { "_match_hole": "穴の頂点を肩の輪の点の順に並べ替える" },
    #   "処理": ["回転と向きのうち距離が最小の対応を選ぶ"],
    #   "引数": {"g": "かご", "hole": "腕の穴", "sh": "肩の輪の点"},
    #   "戻り値": {"ring": "並べ替えた穴の頂点番号"}
    # }
    def _match_hole(self, g, hole, sh):
        hc = sum((g.v[i] for i in hole), Vector()) / 10
        sc = sum(sh, Vector()) / 10
        best = min((sum(((g.v[hole[(s + q * j) % 10]] - hc) - (sh[j] - sc)).length_squared
                        for j in range(10)), s, q) for s in range(10) for q in (1, -1))
        return [hole[(best[1] + best[2] * j) % 10] for j in range(10)]


    # {
    #   "責務": { "_arm_tube": "上腕から手首までの輪をつなぐ" },
    #   "処理": ["位置ごとに輪を作る", "面の位置を記録してつなぐ"],
    #   "引数": {"g": "かご", "side": "左右", "prev": "肩の輪", "n": "手のひら向き", "t": "親指向き"},
    #   "戻り値": {"prev": "手首の輪"}
    # }
    def _arm_tube(self, g, side, prev, n, t):
        last = 0.07
        for u in ARM_T:
            r = g.ring(self._arm_ring(side, u, n, t))
            g.u, last = (last + u) / 2, u
            g.bridge(prev, r)
            prev = r
        return prev


    # {
    #   "責務": { "_arm_ring": "腕の位置 u の輪の点を作る" },
    #   "処理": ["向きと太さを決める", "手首へ向けて平たくする", "肘は出っ張らせる"],
    #   "引数": {"side": "左右", "u": "腕の位置", "n": "手のひら向き", "t": "親指向き"},
    #   "戻り値": {"pts": "点の一覧"}
    # }
    def _arm_ring(self, side, u, n, t):
        axis = self.arm_point(side, u)[1]
        if u == 1.0:                                             # 肘は前後の向きの中間
            axis = (self.arm_point(side, 0.9)[1] + self.arm_point(side, 1.1)[1]).normalized()
        rr = self.arm_radius(u) / self.k
        flat = float(np.interp(u, [1.4, 2.0], [1.0, 0.0]))       # 手首に向けて平たくする
        pts = self._arm_circle(self._arm_pos(side, u), axis, rr * (flat + (1 - flat) * 1.02),
                               rr * (flat + (1 - flat) * 0.72), n, t)
        if 0.9 < u < 1.1:
            pts = self._shape_elbow(pts, side, u)
        return pts


    # {
    #   "責務": { "_shape_elbow": "肘の出っ張りを足す" },
    #   "処理": ["後ろ向きの点ほど後ろへ出す"],
    #   "引数": {"pts": "輪の点", "side": "左右", "u": "腕の位置"},
    #   "戻り値": {"pts": "調整後の点"}
    # }
    def _shape_elbow(self, pts, side, u):
        center = self._arm_pos(side, u)
        return [p + Vector((0, 0.0028 * _bump(u, 1.0, 0.1) *
                            max((p - center).normalized().y, 0) ** 2, 0)) for p in pts]

    # {
    #   "責務": { "_hand_cage": "手首の輪から先の手を組み立てる" },
    #   "処理": ["手のひらを作る", "4本の指を作る", "親指を作る"],
    #   "引数": {"g": "かご", "side": "左右", "wrist_ring": "手首の輪"},
    #   "戻り値": []
    # }
    def _hand_cage(self, g, side, wrist_ring):
        wrist, d, n, t = self._frame(side)
        curl = self.pose["R" if side < 0 else "L"].get("curl", 0.25)
        frame = (wrist, d, n, t)
        r1, r2, r3 = self._palm(g, wrist_ring, frame)
        self._fingers(g, r3, frame, curl)
        self._thumb(g, [r1[0], r2[0], r2[9], r1[9]], frame, curl)


    # {
    #   "責務": { "_palm_ring": "手のひらの輪を1本追加する" },
    #   "処理": ["甲側5点と手のひら側5点を置く"],
    #   "引数": {"g": "かご", "frame": "手の座標系", "u": "指先方向の距離", "V": "親指方向の位置5つ", "th": "厚み5つ"},
    #   "戻り値": {"ring": "追加した輪"}
    # }
    def _palm_ring(self, g, frame, u, V, th):
        wrist, d, n, t = frame
        pt = lambda u, v, w: wrist + d * u + t * v + n * w
        return g.ring([pt(u, V[j] * 1.04, -th[j] * 1.18) if j < 5
                       else pt(u, V[9 - j] * 1.04, th[9 - j] * 1.18) for j in range(10)])


    # {
    #   "責務": { "_palm": "手のひらを作る" },
    #   "処理": ["4本の輪を置く", "順につなぐ", "親指の付け根の面を開ける"],
    #   "引数": {"g": "かご", "wrist_ring": "手首の輪", "frame": "手の座標系"},
    #   "戻り値": {"rings": "親指と指の付け根に使う輪3本"}
    # }
    def _palm(self, g, wrist_ring, frame):
        r0 = self._palm_ring(g, frame, 0.006, [0.0135, 0.0085, 0.000, -0.0085, -0.0135],
                             [0.007, 0.0095, 0.010, 0.0095, 0.007])
        r1 = self._palm_ring(g, frame, 0.018, [0.0185, 0.0100, 0.000, -0.0095, -0.0170],
                             [0.007, 0.0095, 0.0095, 0.009, 0.007])
        r2 = self._palm_ring(g, frame, 0.034, [0.0215, 0.0112, 0.000, -0.0112, -0.0210],
                             [0.006, 0.0085, 0.0085, 0.008, 0.006])
        r3 = self._palm_ring(g, frame, 0.052, [0.0228, 0.0116, 0.000, -0.0116, -0.0222],
                             [0.0055, 0.0065, 0.0068, 0.0062, 0.005])
        g.bridge(wrist_ring, r0)
        g.bridge(r0, r1)
        g.bridge(r1, r2, skip=(9,))                              # 親指側の面を開ける
        g.bridge(r2, r3)
        return r1, r2, r3


    # {
    #   "責務": { "_fingers": "人差し指から小指までを作る" },
    #   "処理": ["手のひら先の4面を付け根にして1本ずつ作る"],
    #   "引数": {"g": "かご", "r3": "手のひら先の輪", "frame": "手の座標系", "curl": "指の曲げ具合"},
    #   "戻り値": []
    # }
    def _fingers(self, g, r3, frame, curl):
        base_v = [0.0228, 0.0116, 0.0, -0.0116, -0.0222]
        for i, (length, c) in enumerate(((0.041, 0.8), (0.046, 1.0), (0.044, 1.15), (0.035, 1.3))):
            quad = [r3[i], r3[i + 1], r3[8 - i], r3[9 - i]]
            vc = (base_v[i] + base_v[i + 1]) / 2
            self._finger(g, quad, frame, vc, length, curl * c)


    # {
    #   "責務": { "_finger": "指を1本作る" },
    #   "処理": ["関節ごとに曲げながら進む", "断面の4点をつなぐ", "指先をふさぐ"],
    #   "引数": {"g": "かご", "prev": "付け根の面", "frame": "手の座標系", "vc": "親指方向の位置", "length": "指の長さ", "bend_scale": "曲げの強さ"},
    #   "戻り値": []
    # }
    def _finger(self, g, prev, frame, vc, length, bend_scale):
        wrist, d, n, t = frame
        pos, ang, s0 = wrist + d * 0.052 + t * vc + n * 0, 0.0, 0.0
        # (長さ方向の割合, 太さ, その輪の手前で曲げる角度)
        for s, rr, bend in ((0.14, 0.0055, 0.55), (0.34, 0.0052, 0), (0.42, 0.0054, 0.35),
                            (0.50, 0.0052, 0.40), (0.63, 0.0051, 0), (0.70, 0.0052, 0.35),
                            (0.77, 0.0051, 0.40), (0.90, 0.0051, 0), (0.965, 0.0047, 0)):
            ang += bend_scale * bend
            axis = d * math.cos(ang) + n * math.sin(ang)
            pos = pos + axis * (length * (s - s0))
            s0 = s
            center = pos + t * (vc * 0.18 * s)                   # 指はそろえて塊に見せる
            e_v = (t - axis * t.dot(axis)).normalized()
            e_w = (n - axis * n.dot(axis)).normalized()
            h = rr * 0.88
            cur = g.ring([center + e_v * (a * h) + e_w * (b * h)
                          for a, b in ((1, -1), (-1, -1), (-1, 1), (1, 1))])
            g.bridge(prev, cur)
            prev = cur
        g.face(prev)


    # {
    #   "責務": { "_thumb": "親指を作る" },
    #   "処理": ["付け根の面の中心から向きを変えながら進む", "断面の4点をつなぐ", "指先をふさぐ"],
    #   "引数": {"g": "かご", "quad": "付け根の面", "frame": "手の座標系", "curl": "指の曲げ具合"},
    #   "戻り値": []
    # }
    def _thumb(self, g, quad, frame, curl):
        _, d, n, t = frame
        prev, pos, s0 = quad, sum((g.v[i] for i in quad), Vector()) / 4, 0.0
        length = 0.040
        # (割合, 太さ, 指先向き, 親指向き, 手のひら向きの成分)
        for s, rr, a_d, a_t, a_n in ((0.22, 0.0074, 0.62, 0.72, 0.22), (0.45, 0.0059, 0.72, 0.62, 0.28),
                                     (0.55, 0.0062, 0.80, 0.52, 0.30), (0.65, 0.0056, 0.86, 0.40, 0.30),
                                     (0.88, 0.0059, 0.92, 0.28, 0.26), (0.96, 0.0054, 0.92, 0.28, 0.26)):
            axis = (d * a_d + t * a_t + n * (a_n * (0.5 + 2 * curl))).normalized()
            pos = pos + axis * (length * (s - s0))
            s0 = s
            e_d = (d - axis * d.dot(axis)).normalized()
            e_w = n - axis * n.dot(axis)
            e_w = (e_w - e_d * e_w.dot(e_d)).normalized()
            h = rr * 0.86
            cur = g.ring([pos + e_d * (a * h) + e_w * (b * h)
                          for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            g.bridge(prev, cur)
            prev = cur
        g.face(prev)

    # ---- 組み立て ----
    # {
    #   "責務": { "_cage": "全身のかごを組み立てる" },
    #   "処理": ["胴を作る", "股の列を作る", "左右の脚と腕を作る"],
    #   "引数": {},
    #   "戻り値": {"g": "全身のかご"}
    # }
    def _cage(self):
        g = _Cage()
        rings = self._torso_cage(g)
        crotch = self._crotch_cage(g, rings[0])
        for side in (-1, 1):
            self._leg_cage(g, side, rings[0], crotch)
            self._arm(g, side, self._arm_hole(rings, side))
        return g


    # {
    #   "責務": { "_torso_cage": "胴と首の輪を作って面を張る" },
    #   "処理": ["腕の穴を除いて頂点を置く", "輪をつなぐ", "首の上をふさぐ"],
    #   "引数": {"g": "かご"},
    #   "戻り値": {"rings": "胴の輪の一覧"}
    # }
    def _torso_cage(self, g):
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
        return rings


    # {
    #   "責務": { "_crotch_cage": "股の中央の列を作る" },
    #   "処理": ["正面から背面へ3点を置く (左右の脚で共有)"],
    #   "引数": {"g": "かご", "low": "胴の一番下の輪"},
    #   "戻り値": {"crotch": "股の頂点番号"}
    # }
    def _crotch_cage(self, g, low):
        front, back = g.v[low[0]], g.v[low[8]]
        return [g.vert((0, front.y + (back.y - front.y) * u, z))
                for u, z in ((0.25, 0.752), (0.52, 0.744), (0.78, 0.750))]


    # {
    #   "責務": { "_leg_cage": "片脚の付け根の輪を作って脚を組む" },
    #   "処理": ["胴の下端の半分と股の列で輪にする", "脚と足を作る"],
    #   "引数": {"g": "かご", "side": "左右", "low": "胴の下端の輪", "crotch": "股の頂点"},
    #   "戻り値": []
    # }
    def _leg_cage(self, g, side, low, crotch):
        g.part, g.u = LEG, None
        cols = range(9) if side > 0 else [(-i) % SEG for i in range(9)]
        self._leg(g, side, [low[c] for c in cols] + crotch[::-1])


    # {
    #   "責務": { "_arm_hole": "腕の付け根の穴の縁を一周分並べる" },
    #   "処理": ["下辺と右辺と上辺と左辺をたどる"],
    #   "引数": {"rings": "胴の輪", "side": "左右"},
    #   "戻り値": {"hole": "縁の頂点番号10個"}
    # }
    def _arm_hole(self, rings, side):
        a, b = HOLE
        c0 = 4 if side > 0 else 12
        left, right = c0 - 1, c0 + 1
        return ([rings[a][left], rings[a][c0], rings[a][right]]
                + [rings[r][right] for r in range(a + 1, b)]
                + [rings[b][right], rings[b][c0], rings[b][left]]
                + [rings[r][left] for r in range(b - 1, a, -1)])

    # {
    #   "責務": { "_build": "かごから素体のオブジェクトを作る" },
    #   "処理": ["かごを組んで補正する", "部位の印を付ける", "細分化する", "足裏と腰を整える"],
    #   "引数": {},
    #   "戻り値": {"ob": "素体のオブジェクト"}
    # }
    def _build(self):
        g = self._cage()
        V = _fit(g.v, g.f) * self.k
        V[:, 2] = np.maximum(V[:, 2], 0.0)
        ob = mb.new_object(self.name, V.tolist(), g.f, self.skin)
        self._tag_faces(ob, g.tags)
        if self.subdiv:
            self._subdivide(ob)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        self._flatten_soles(bm)
        self._smooth_hips(bm)
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
        ob["line"] = 0.0012 * self.k
        return ob


    # {
    #   "責務": { "_tag_faces": "面に部位と位置の属性を付ける" },
    #   "処理": ["hq_part と hq_u を書き込む"],
    #   "引数": {"ob": "素体", "tags": "面ごとの部位と位置"},
    #   "戻り値": []
    # }
    def _tag_faces(self, ob, tags):
        part, u = zip(*tags)
        ob.data.attributes.new("hq_part", "INT", "FACE").data.foreach_set("value", part)
        ob.data.attributes.new("hq_u", "FLOAT", "FACE").data.foreach_set("value", u)


    # {
    #   "責務": { "_subdivide": "細分化を適用する" },
    #   "処理": ["SUBSURF を追加して適用する"],
    #   "引数": {"ob": "素体"},
    #   "戻り値": []
    # }
    def _subdivide(self, ob):
        m = ob.modifiers.new("Sub", "SUBSURF")
        m.levels = m.render_levels = self.subdiv
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="Sub")


    # {
    #   "責務": { "_flatten_soles": "足裏を平らにして地面に置く" },
    #   "処理": ["最下点を 0 にする", "近い点を 0 に揃える"],
    #   "引数": {"bm": "素体の bmesh"},
    #   "戻り値": []
    # }
    def _flatten_soles(self, bm):
        lo = min(v.co.z for v in bm.verts)
        for v in bm.verts:
            v.co.z -= lo
            if v.co.z < 0.0025 * self.k:
                v.co.z = 0.0


    # {
    #   "責務": { "_smooth_hips": "腰まわりの小さな段差をならす" },
    #   "処理": ["腰の頂点を選んで繰り返し平滑化する"],
    #   "引数": {"bm": "素体の bmesh"},
    #   "戻り値": []
    # }
    def _smooth_hips(self, bm):
        k = self.k
        hip = [v for v in bm.verts if 0.72 * k < v.co.z < 0.86 * k and abs(v.co.x) < 0.2 * k]
        for _ in range(12):
            bmesh.ops.smooth_vert(bm, verts=hip, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)


# {
#   "責務": { "layer": "素体の面を部位ごとに切り出して服にする" },
#   "処理": ["素体を膨らませる", "範囲外の面を消す", "服のオブジェクトにする"],
#   "引数": {"body": "素体", "name": "服の名前", "mat": "材質", "off": "浮き", "torso": "胴の高さ範囲", "leg": "脚の高さ範囲", "arm": "腕の位置範囲", "foot": "足を含めるか", "hand": "手を含めるか"},
#   "戻り値": {"ob": "服のオブジェクト"}
# }
def layer(body, name, mat, off=0.004, torso=None, leg=None, arm=None, foot=False, hand=False):
    """素体の面を部位ごとに切り出して法線方向へ膨らませた服。裾や袖口は面の並びに沿う。

    torso, leg: 基準高さの範囲 (下, 上)。arm: 腕の位置 t の範囲 (0=肩, 1=肘, 2=手首)。
    off: 素体からの浮き (基準単位)。素体の曲面から作るので体型を変えても追従する。
    """
    bm = bmesh.new()
    bm.from_mesh(body.obj.data)
    bm.normal_update()
    spans = {TORSO: torso, LEG: leg, ARM: arm}
    # 法線方向へ浮かせてから要らない面を消す
    for v in bm.verts:
        v.co += v.normal * (off * body.k)
    _cut_faces(bm, spans, foot, hand)
    ob = _layer_object(bm, name, mat)
    ob["line"] = 0.0011 * body.k
    return ob


# {
#   "責務": { "_cut_faces": "服にしない面を削除する" },
#   "処理": ["部位と位置で残す面を決める", "それ以外を消す"],
#   "引数": {"bm": "素体の bmesh", "spans": "部位ごとの範囲", "foot": "足を残すか", "hand": "手を残すか"},
#   "戻り値": []
# }
def _cut_faces(bm, spans, foot, hand):
    part, pos = bm.faces.layers.int["hq_part"], bm.faces.layers.float["hq_u"]

    # {
    #   "責務": { "keep": "面を残すか判定する" },
    #   "処理": ["足と手は指定に従う", "他は範囲内かを見る"],
    #   "引数": {"f": "面"},
    #   "戻り値": {"keep": "残すなら True"}
    # }
    def keep(f):
        if f[part] == FOOT_PART:
            return foot
        if f[part] == HAND:
            return hand
        span = spans[f[part]]
        return span is not None and span[0] <= f[pos] <= span[1]

    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if not keep(f)])


# {
#   "責務": { "_layer_object": "切り出した bmesh をシーンのオブジェクトにする" },
#   "処理": ["メッシュに書き出す", "材質を差し替える", "シーンに置く"],
#   "引数": {"bm": "切り出した bmesh", "name": "名前", "mat": "材質"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def _layer_object(bm, name, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# {
#   "責務": { "basic_outfit": "着せ替えの基本の1組を着せる" },
#   "処理": ["材質を作る", "T シャツを作る", "長ズボンを作る"],
#   "引数": {"body": "素体"},
#   "戻り値": []
# }
def basic_outfit(body):
    """着せ替えの基本の1組: 無地の T シャツと長ズボン (mb.register_outfit / wear で使う)。"""
    shirt = mb.toon("HQShirt", (245, 246, 250), (196, 200, 220))
    pants = mb.toon("HQPants", (86, 110, 158), (58, 74, 118))
    _tee(body, shirt)
    _trousers(body, pants)


# {
#   "責務": { "_tee": "T シャツを作る" },
#   "処理": ["胸と二の腕の面を切り出す"],
#   "引数": {"body": "素体", "mat": "材質"},
#   "戻り値": []
# }
def _tee(body, mat):
    layer(body, "HQTee", mat, off=0.0065, torso=(0.90, 1.20), arm=(0.0, 0.55))


# {
#   "責務": { "_trousers": "長ズボンを作る" },
#   "処理": ["腰と脚の面を切り出す"],
#   "引数": {"body": "素体", "mat": "材質"},
#   "戻り値": []
# }
def _trousers(body, mat):
    layer(body, "HQTrousers", mat, off=0.0042, torso=(0.0, 0.96), leg=(0.11, 1.0))


# {
#   "責務": { "stats": "メッシュの健全さを数える" },
#   "処理": ["非多様体辺と部品数と四角でない面と頂点数を数える"],
#   "引数": {"obj": "調べるオブジェクト"},
#   "戻り値": {"out": "4つの数の組"}
# }
def stats(obj):
    """(非多様体辺, 連結部品数, 四角面でない面, 頂点数) を返す。"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    out = (sum(not e.is_manifold for e in bm.edges), _count_parts(bm),
           sum(len(f.verts) != 4 for f in bm.faces), len(bm.verts))
    bm.free()
    return out


# {
#   "責務": { "_count_parts": "つながっている部品の数を数える" },
#   "処理": ["未訪問の頂点から辺をたどる"],
#   "引数": {"bm": "調べる bmesh"},
#   "戻り値": {"parts": "部品数"}
# }
def _count_parts(bm):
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
    return parts
