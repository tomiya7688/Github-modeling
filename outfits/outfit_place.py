# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   Surface (対象の面) → anchor_point (記録を今の体型の点へ) → Place (局所座標) → Place.put
#   新しく置くときは anchor_from_base で位置を記録する
#   is_skin: 材質の番号が肌かを調べる
#
# [置く先の面]
#   Surface: 部品を置ける面 (肌と服と髪) をまとめて調べる
#     .__init__: 指定のメッシュから面を集める
#     ._add: メッシュ1つ分の面と重みを足す
#     .outer: 点の外側から法線の逆向きに見て最初の面を返す
#     .weights: 点に近い面の骨の重みを返す
#
# [位置の記録と復元]
#   anchor_from_base: 素の体型での点と法線を、置き場所の記録に直す
#   anchor_point: 置き場所の記録をこの体の座標に直す
#
# [局所座標]
#   frame: 法線から面に沿う右と上の軸を作る
#   Place: 部品1個分の局所座標を世界座標にする
#     .__init__: 軸と拡大と移動を用意する
#     .put: 局所座標の点を世界座標にする
#     .rows: 局所座標の輪の列を世界座標にする
# ################################################################
# 衣装エディタの「置く位置」を扱う。
# 体や服の表面の点を体型に左右されない座標で記録し、部品の局所座標を表面に沿わせる。
"""置く位置の記録と、部品の局所座標 (右 u, 上 v, 外 w) から表面上の点への変換。

記録 (anchor): {"target": "body" か "head", "ref": [x, y, z], "normal": [x, y, z]}
  body: 基準の体の寸法に読み替えた座標。head: 頭の骨からのずれ。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
from mathutils.kdtree import KDTree

import outfit_templates as T

HEAD_BONE = "J_Bip_C_Head"
REACH = 0.06        # 記録した点の外側、この距離から面を探す (m)


# {
#   "責務": {"is_skin": "材質の番号が肌かを調べる"},
#   "処理": ["体の肌の材質名かを調べる"],
#   "引数": {"ob": "体のオブジェクト", "index": "材質の番号"},
#   "戻り値": {"skin": "肌なら True"}
# }
def is_skin(ob, index):
    mats = ob.data.materials
    # 材質の番号が範囲外なら肌ではない
    m = mats[index] if index < len(mats) else None
    return bool(m) and "SKIN" in m.name and "Body" in m.name and not m.name.endswith("_line")


# ================================================================ 置く先の面
# {
#   "責務": {"Surface": "部品を置ける面 (肌と服と髪) をまとめて調べる"},
#   "フィールド": {"co": "頂点座標", "tris": "面の頂点番号", "w": "頂点ごとの骨の重み", "src": "面ごとの (オブジェクト, 頂点番号)", "tree": "面の当たり判定", "kd": "頂点の近傍検索"},
#   "処理": ["メッシュを集める", "光線と近傍で面を調べる"]
# }
class Surface:
    # {
    #   "責務": {"__init__": "指定のメッシュから面を集める"},
    #   "処理": ["体は肌の面だけにする", "当たり判定と近傍検索を作る"],
    #   "引数": {"objs": "対象のメッシュの列", "body": "体のオブジェクト"},
    #   "戻り値": []
    # }
    def __init__(self, objs, body):
        self.co, self.tris, self.w, self.src = [], [], [], []
        # すべての対象の点と面を 1 つにまとめる。体は肌の面だけ
        for o in objs:
            self._add(o, o == body)
        self.tree = BVHTree.FromPolygons(self.co, self.tris) if self.tris else None
        # 面に使われている点だけで、重みを引くための KD 木を作る
        used = sorted({i for t in self.tris for i in t})
        self.kd = KDTree(len(used))
        for i in used:
            self.kd.insert(self.co[i], i)
        self.kd.balance()

    # {
    #   "責務": {"_add": "メッシュ1つ分の面と重みを足す"},
    #   "処理": ["座標と重みを控える", "面を三角形にして足す"],
    #   "引数": {"o": "メッシュ", "skin_only": "肌の面だけにするか"},
    #   "戻り値": []
    # }
    def _add(self, o, skin_only):
        # 世界座標にそろえ、頂点ごとの骨の重みも控える
        me, base = o.data, len(self.co)
        names = [g.name for g in o.vertex_groups]
        self.co += [o.matrix_world @ v.co for v in me.vertices]
        self.w += [{names[g.group]: g.weight for g in v.groups if names[g.group] not in ("line_w",
            "vrb_cover")}
                   for v in me.vertices]
        # 三角形に分けて登録し、元の頂点番号も覚える
        me.calc_loop_triangles()
        for t in me.loop_triangles:
            if not skin_only or is_skin(o, t.material_index):
                self.tris.append([base + i for i in t.vertices])
                self.src.append((o, tuple(t.vertices)))

    # {
    #   "責務": {"outer": "点の外側から法線の逆向きに見て最初の面を返す"},
    #   "処理": ["外へ離れた所から光線を飛ばす"],
    #   "引数": {"p": "点", "n": "外向き", "reach": "離す距離"},
    #   "戻り値": {"hit": "面の点。当たらなければ None"}
    # }
    def outer(self, p, n, reach=REACH):
        if self.tree is None:
            return None
        # 法線方向の外側から内へ向けて撃ち、いちばん外の面を取る
        return self.tree.ray_cast(p + n * reach, -n, reach * 2)[0]

    # {
    #   "責務": {"weights": "点に近い面の骨の重みを返す"},
    #   "処理": ["近い4点を距離で混ぜる"],
    #   "引数": {"p": "点"},
    #   "戻り値": {"w": "{骨名: 重み}"}
    # }
    def weights(self, p):
        acc = {}
        # 近い 4 点の重みを距離の 2 乗の逆数で混ぜる
        for _, i, d in self.kd.find_n(p, 4):
            k = 1.0 / (d * d + 1e-5)
            for n, w in self.w[i].items():
                acc[n] = acc.get(n, 0.0) + w * k
        total = sum(acc.values()) or 1.0
        return {n: w / total for n, w in acc.items()}


# ================================================================ 位置の記録と復元
# {
#   "責務": {"anchor_from_base": "素の体型での点と法線を、置き場所の記録に直す"},
#   "処理": ["頭なら頭の骨からのずれ、他は基準の体の寸法にする"],
#   "引数": {"f": "体型情報 Fit (素の体型)", "p": "点", "n": "法線", "target": "body か head"},
#   "戻り値": {"anchor": "記録の辞書"}
# }
def anchor_from_base(f, p, n, target):
    if target == "head":
        # 頭の上の点は、頭の骨からのずれで記録する
        ref = p - f.arm.data.bones[HEAD_BONE].head_local
    else:
        # 体の点は、基準の体の寸法へ読み替えて記録する
        x = math.copysign(T.interp(abs(p.x), f.arm_x, T.REF_ARM_X), p.x)
        ref = Vector((x, p.y - f.cy, T.interp(p.z, f.zs, T.REF_Z)))
    return {"target": target, "ref": [round(v, 5) for v in ref], "normal": [round(v, 5) for v in n]}


# {
#   "責務": {"anchor_point": "置き場所の記録をこの体の座標に直す"},
#   "処理": ["記録の逆の読み替えをする"],
#   "引数": {"f": "体型情報 Fit", "anchor": "記録の辞書", "flip": "左右を反転するか"},
#   "戻り値": {"p": "点", "n": "法線"}
# }
def anchor_point(f, anchor, flip=False):
    # 左右反転の指定なら x を裏返す
    r, n = Vector(anchor["ref"]), Vector(anchor["normal"]).normalized()
    if flip:
        r.x, n.x = -r.x, -n.x
    if anchor["target"] == "head":
        return f.arm.data.bones[HEAD_BONE].head_local + r, n
    # 記録した基準の体の座標を、今の体型の寸法へ戻す
    return Vector((math.copysign(f.x(abs(r.x)), r.x), f.cy + r.y, f.z(r.z))), n


# ================================================================ 局所座標
# {
#   "責務": {"frame": "法線から面に沿う右と上の軸を作る"},
#   "処理": ["上向きとの外積を取る", "法線がほぼ真上なら後ろを上にする"],
#   "引数": {"n": "法線"},
#   "戻り値": ["右の軸", "上の軸"]
# }
def frame(n):
    # 面の向きから、右 (u) と上 (v) の軸を作る。ほぼ水平の面は上の代わりに前後の軸を使う
    up = Vector((0, 0, 1)) if abs(n.z) < 0.93 else Vector((0, -1 if n.z > 0 else 1, 0))
    u = up.cross(n).normalized()
    # 正面を向く面で右の軸が画面の右 (キャラの左) になるようそろえる
    return u, n.cross(u).normalized()


# {
#   "責務": {"Place": "部品1個分の局所座標を世界座標にする"},
#   "フィールド": {"origin": "置いた点", "n": "外向き", "u": "右の軸", "v": "上の軸", "surf": "面", "conform": "面に沿わせるか", "scale": "拡大率 (右, 上, 外)", "shift": "ずらす量 (右, 上, 外)"},
#   "処理": ["拡大と回転と移動を掛ける", "面に沿わせる"]
# }
class Place:
    # {
    #   "責務": {"__init__": "軸と拡大と移動を用意する"},
    #   "処理": ["法線まわりの回転と前後の傾きを掛けた軸を作る"],
    #   "引数": {"surf": "面", "p": "置く点", "n": "法線", "item": "部品の指定", "conform": "面に沿わせるか", "flip": "左右対称の側か"},
    #   "戻り値": []
    # }
    def __init__(self, surf, p, n, item, conform, flip=False):
        self.surf, self.conform, self.flip = surf, conform, flip
        u, v = frame(n)
        # rot は面の中での回転。左右反転のときは逆に回す
        a = math.radians(item.get("rot", 0.0)) * (-1 if flip else 1)
        u, v = u * math.cos(a) + v * math.sin(a), v * math.cos(a) - u * math.sin(a)
        # tilt は上端を面から起こす傾き
        t = math.radians(item.get("tilt", 0.0))
        v, n = v * math.cos(t) + n * math.sin(t), n * math.cos(t) - v * math.sin(t)
        self.u, self.v, self.n = u, v, n
        # 大きさは全体の倍率に、幅と高さの倍率を掛ける
        s = item.get("scale", 1.0)
        self.scale = (s * item.get("width", 1.0), s * item.get("height", 1.0), s)
        # move は cm で指定するので m に直す
        mu, mv, mw = (x / 100 for x in item.get("move", (0, 0, 0)))
        self.shift = (-mu if flip else mu, mv, mw)
        self.origin = p

    # {
    #   "責務": {"put": "局所座標の点を世界座標にする"},
    #   "処理": ["拡大してずらす", "面に沿わせる指定なら外側の面を基準にする"],
    #   "引数": {"u": "右", "v": "上", "w": "外"},
    #   "戻り値": {"p": "世界座標の点"}
    # }
    def put(self, u, v, w):
        su, sv, sw = self.scale
        du, dv, dw = self.shift
        # 局所座標に大きさと移動を掛けて、面の上の点を作る
        q = self.origin + self.u * (u * su + du) + self.v * (v * sv + dv)
        lift = w * sw + dw
        # 沿わせる指定なら、近くの面へ下ろしてから浮かせる
        if self.conform:
            hit = self.surf.outer(q, self.n, 0.035)
            if hit is not None:
                q = hit
        return q + self.n * lift

    # {
    #   "責務": {"rows": "局所座標の輪の列を世界座標にする"},
    #   "処理": ["全点を put する"],
    #   "引数": {"rows": "(u, v, w) の列の列"},
    #   "戻り値": {"rows": "点の列の列"}
    # }
    def rows(self, rows):
        # 局所座標の表を、まとめて面の上の点にする
        return [[self.put(*q) for q in row] for row in rows]
