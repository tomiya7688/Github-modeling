"""頭の髪飾り (リボン・ハート・星・花・クロスピン・カチューシャ)。

位置は頭の中心から見た向き (az: 0=正面、+は画面の左側。el: 仰角) で指定し、髪の表面に置く。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   build_ornaments → Surface を作る → 指定の種類ごとに add_*
# [1] 置く場所と共通の形
#   Surface: 頭の外形に向きを指定して点を取る
#   material: 色ごとの飾り用の材質を返す
#   plate: 輪郭の点列から厚みのある板を作る
# [2] 飾りの種類ごとの作成
#   add_bow: リボンを付ける
#   add_heart: ハートの飾りを付ける
#   add_star: 星の飾りを付ける
#   add_flower: 5弁の花の飾りを付ける
#   add_cross: ×の形のピンを付ける
#   add_band: 頭の上を渡るカチューシャを付ける
# [3] まとめて作る
#   build_ornaments: 設定の髪飾りを順に作って返す
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import math

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import vr_maid as V

HEAD_BONE = "J_Bip_C_Head"
CENTER_UP = 0.075  # 頭の骨から頭の中心までの高さ


# ===== 置く場所と共通の形 =====

# {
#   "責務": { "Surface": "頭の外形に向きを指定して点を取る" },
#   "フィールド": { "center": "頭の中心", "tree": "頭の部品の当たり判定" },
#   "処理": ["部品の面を1つの判定木にまとめる", "外側から中心へ光線を当てる"]
# }
class Surface:
    # {
    #   "責務": { "__init__": "判定木を作る" },
    #   "処理": ["全部品の頂点と面を集める"],
    #   "引数": { "parts": "頭の部品", "head": "頭の骨の位置" },
    #   "戻り値": []
    # }
    def __init__(self, parts, head):
        # 頭の全部品を 1 つの当たり判定にまとめる (頂点番号はずらして連結する)
        verts, faces = [], []
        for ob in parts:
            base = len(verts)
            verts += [ob.matrix_world @ v.co for v in ob.data.vertices]
            faces += [[base + i for i in p.vertices] for p in ob.data.polygons]
        # 飾りの向きの基準になる頭の中心
        self.center = head + Vector((0, 0, CENTER_UP))
        self.tree = BVHTree.FromPolygons(verts, faces)

    # {
    #   "責務": { "point": "指定した向きの表面の点と外向きを返す" },
    #   "処理": ["向きを作る", "外側から当てて浮かせる"],
    #   "引数": { "az": "方位角 (度)", "el": "仰角 (度)", "lift": "浮かせる量" },
    #   "戻り値": ["点", "外向きの単位ベクトル"]
    # }
    def point(self, az, el, lift=0.006):
        a, e = math.radians(az), math.radians(el)
        # az と el から、頭の中心から外へ向かう単位ベクトルを作る
        out = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
        # 外から中心へ向けて当て、最初に当たる髪の表面を探す
        hit = self.tree.ray_cast(self.center + out * 0.5, -out)[0]
        # 当たらない向きは、半径 11cm とみなす
        radius = (hit - self.center).length if hit else 0.11
        return self.center + out * (radius + lift), out


# {
#   "責務": { "material": "色ごとの飾り用の材質を返す" },
#   "処理": ["色をキーにして作り回す"],
#   "引数": { "color": "sRGB (0-255) の色" },
#   "戻り値": { "material": "材質" }
# }
def material(color):
    key = "orn_%d_%d_%d" % tuple(color)
    if key not in bpy.data.materials:
        # 同じ名前の材質が消えていたら、控えを捨てて作り直す
        V.MATS.pop(key, None)
    return V.MATS.get(key) or V.MATS.setdefault(key, V.mat(key, tuple(color), shadow=(0.82, 0.68, 0.86), gloss=0.5))


# {
#   "責務": { "plate": "輪郭の点列から厚みのある板を作る" },
#   "処理": ["向きに合わせた座標軸を作る", "表と裏と側面の面を張る"],
#   "引数": { "name": "名前", "outline": "板の面内の (x, y) の一覧", "at": "中心", "normal": "表の向き", "m": "材質" },
#   "戻り値": []
# }
def plate(name, outline, at, normal, m):
    # side と up は、法線に直交する飾りの面内の軸
    side = normal.cross(Vector((0, 0, 1))).normalized()
    up = side.cross(normal).normalized()
    ring = [at + side * x + up * y for x, y in outline]
    n = len(ring)
    # 輪郭を法線方向の前後に ±2.5mm ずらして厚みを持たせる
    verts = [p + normal * 0.0025 for p in ring] + [p - normal * 0.0025 for p in ring]
    # 前後の面の中心点。前を少し高くして膨らみを出す
    verts += [at + normal * 0.0055, at - normal * 0.0035]
    faces = []
    # 前の面、後ろの面、側面の順に面を張る
    for i in range(n):
        j = (i + 1) % n
        faces += [(2 * n, i, j), (2 * n + 1, n + j, n + i), (i, n + i, n + j, j)]
    V.mesh_obj(name, verts, faces, m, smooth=False, group=HEAD_BONE)


# ===== 飾りの種類ごとの作成 =====

# {
#   "責務": { "add_bow": "リボンを付ける" },
#   "処理": ["表面の点を取る", "蝶結びを作る"],
#   "引数": { "surface": "Surface", "spec": "az・el・size・color を持つ設定" },
#   "戻り値": []
# }
def add_bow(surface, spec):
    # 表面から 1cm 浮かせ、正面からも見えるように +Y へ傾ける
    at, out = surface.point(spec["az"], spec["el"], 0.010)
    face = (out + Vector((0, 0.8, 0))).normalized()
    V.bow("bow", at, face, spec["size"], material(spec["color"]), tail=spec.get("tail", 0.6),
          roll=spec.get("roll", 0.0), group=HEAD_BONE)


# {
#   "責務": { "add_heart": "ハートの飾りを付ける" },
#   "処理": ["表面の点を取る", "立体のハートを作る"],
#   "引数": { "surface": "Surface", "spec": "az・el・size・color を持つ設定" },
#   "戻り値": []
# }
def add_heart(surface, spec):
    # 表面から 8mm 浮かせて、正面寄りに傾ける
    at, out = surface.point(spec["az"], spec["el"], 0.008)
    V.heart("heart", at, (out + Vector((0, 0.7, 0))).normalized(), spec["size"], material(spec["color"]),
            roll=spec.get("roll", 0.0), group=HEAD_BONE)


# {
#   "責務": { "add_star": "星の飾りを付ける" },
#   "処理": ["表面の点を取る", "星の輪郭の板を作る"],
#   "引数": { "surface": "Surface", "spec": "az・el・size・color を持つ設定" },
#   "戻り値": []
# }
def add_star(surface, spec):
    at, out = surface.point(spec["az"], spec["el"], 0.008)
    # 半径 r と内側の半径 (半分) を交互に取り、10 点の星にする
    r, roll = spec["size"] / 2, spec.get("roll", 0.0)
    outline = [(math.sin(roll + i * math.pi / 5) * r * (1 if i % 2 == 0 else 0.5),
                math.cos(roll + i * math.pi / 5) * r * (1 if i % 2 == 0 else 0.5)) for i in range(10)]
    plate("star", outline, at, (out + Vector((0, 0.7, 0))).normalized(), material(spec["color"]))


# {
#   "責務": { "add_flower": "5弁の花の飾りを付ける" },
#   "処理": ["表面の点を取る", "花びらの輪郭の板を作る", "中心の丸を重ねる"],
#   "引数": { "surface": "Surface", "spec": "az・el・size・color・center を持つ設定" },
#   "戻り値": []
# }
def add_flower(surface, spec):
    at, out = surface.point(spec["az"], spec["el"], 0.007)
    # 花びらの板の上に、中心の丸い板を重ねる
    normal = (out + Vector((0, 0.7, 0))).normalized()
    r = spec["size"] / 2
    angles = [i * math.tau / 60 for i in range(60)]
    # sin の絶対値で 5 枚の花びらの凹凸を作る
    petals = [r * (0.45 + 0.55 * abs(math.sin(a * 2.5)) ** 0.5) for a in angles]
    plate("petal", [(math.sin(a) * d, math.cos(a) * d) for a, d in zip(angles, petals)], at, normal,
          material(spec["color"]))
    disc = [(math.sin(a) * r * 0.3, math.cos(a) * r * 0.3) for a in angles[::4]]
    plate("pollen", disc, at + normal * 0.006, normal, material(spec["center"]))


# {
#   "責務": { "add_cross": "×の形のピンを付ける" },
#   "処理": ["表面の点を取る", "棒を2本作る"],
#   "引数": { "surface": "Surface", "spec": "az・el・size・color を持つ設定" },
#   "戻り値": []
# }
def add_cross(surface, spec):
    at, out = surface.point(spec["az"], spec["el"], 0.010)
    # 飾りの面内の軸を作る
    side = out.cross(Vector((0, 0, 1))).normalized()
    up = side.cross(out).normalized()
    # 2 本の棒を ±0.7 ラジアンで交差させ、2 本目は少し手前にずらす
    for i, angle in enumerate((0.7, -0.7)):
        d = (side * math.cos(angle) + up * math.sin(angle)) * spec["size"] / 2
        points = [at + d * t + out * 0.0015 * i for t in (-1, -0.5, 0, 0.5, 1)]
        V.tube("cross", points, 0.0035, material(spec["color"]), seg=8, group=HEAD_BONE)


# {
#   "責務": { "add_band": "頭の上を渡るカチューシャを付ける" },
#   "処理": ["左右に渡る弧の表面の点を取る", "管でつなぐ"],
#   "引数": { "surface": "Surface", "spec": "el (前後の傾き)・color を持つ設定" },
#   "戻り値": []
# }
def add_band(surface, spec):
    # 頭を左右に横切る帯を、±72 度まで 8 度刻みの点で作る
    tilt = math.radians(spec["el"])
    points = []
    for step in range(-9, 10):
        t = math.radians(step * 8)
        # el の角度だけ傾けた円周上の向き
        out = Vector((math.sin(t), math.cos(t) * math.cos(tilt), math.cos(t) * math.sin(tilt)))
        az = math.degrees(math.atan2(out.x, out.y))
        el = math.degrees(math.asin(out.z))
        points.append(surface.point(az, el, 0.004)[0])
    V.tube("band", points, spec.get("radius", 0.0055), material(spec["color"]), seg=10, group=HEAD_BONE)


ADDERS = {"bow": add_bow, "heart": add_heart, "star": add_star, "flower": add_flower, "cross": add_cross,
          "band": add_band}


# ===== まとめて作る =====

# {
#   "責務": { "build_ornaments": "設定の髪飾りを順に作って返す" },
#   "処理": ["種類ごとの関数を呼ぶ", "増えたオブジェクトを集める"],
#   "引数": { "parts": "髪飾りを置く頭の部品", "head": "頭の骨の位置", "specs": "髪飾りの設定の一覧" },
#   "戻り値": { "objects": "作ったオブジェクト" }
# }
def build_ornaments(parts, head, specs):
    surface = Surface(parts, head)
    # 作った飾りを見分けるため、作る前のオブジェクトを控える
    before = set(bpy.data.objects)
    for spec in specs:
        ADDERS[spec["type"]](surface, spec)
    return [o for o in bpy.data.objects if o not in before]
