# ===== このファイルの地図 =====
# 耳・尻尾・髪飾りの部品。
# 土台   : Deco (spot: 髪の表面の点, mat: 材質), loft, ball, disc
# 耳     : ears -> ear_shell, ear_tuft
# 尻尾   : tail -> paint_tail -> rosettes
# 髪飾り : clip, cross_clip, ribbon, tie, paw, heart_clip, streamers, halo, ahoge, charm, tongue

# 参考画像プリセットの5人に共通する「耳・尻尾・髪飾り」の Blender コード。
# 位置は髪の表面を向きで指定して取る。耳の材質名は ear_out / ear_in で始め、衣装側が耳を二重に作らないようにする。
# ===== 読み込みと定数 =====
"""耳・尻尾・髪飾りの部品。向きは az: 0=正面、90=+x (正面画像の左側)、el: 仰角。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math
import random

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HEAD = "J_Bip_C_Head"
HIPS = "J_Bip_C_Hips"


# ===== 飾りを作る道具 =====
# {
#   "責務": {"Deco": "飾りを作るのに使う物をまとめ、髪の表面の位置を返す"},
#   "フィールド": {"V": "vr_maid モジュール", "arm": "アーマチュア", "cfg": "キャラの設定", "center": "頭の中心", "tree": "髪と顔の当たり判定"},
#   "処理": ["髪と顔の面を判定木にする", "向きから表面の点を返す"]
# }
class Deco:
    # {
    #   "責務": {"__init__": "髪と顔から判定木を作る"},
    #   "処理": ["面を1つにまとめる"],
    #   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "parts": "髪と顔のオブジェクト", "head": "頭の位置", "cfg": "キャラの設定"},
    #   "戻り値": []
    # }
    def __init__(self, V, arm, parts, head, cfg):
        # 髪と顔の面を1つにまとめて、表面を探せるようにする
        vs, fs = [], []
        for o in parts:
            base = len(vs)
            vs += [v.co.copy() for v in o.data.vertices]
            fs += [[base + i for i in p.vertices] for p in o.data.polygons]
        self.V, self.arm, self.cfg = V, arm, cfg
        # 頭の中心と当たり判定を作る
        self.center = head + Vector((0, 0, 0.085))
        self.tree = BVHTree.FromPolygons(vs, fs)

    # {
    #   "責務": {"spot": "指定した向きの髪の表面の点と外向きを返す"},
    #   "処理": ["外側から中心へ光線を当てて浮かせる"],
    #   "引数": {"az": "方位角 (度)", "el": "仰角 (度)", "lift": "浮き"},
    #   "戻り値": ["点", "外向きの単位ベクトル"]
    # }
    def spot(self, az, el, lift=0.004):
        a, e = math.radians(az), math.radians(el)
        out = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
        # 外側から中心へレイを飛ばし、当たらなければ半径 0.12 とする
        hit = self.tree.ray_cast(self.center + out * 0.4, -out)[0]
        r = (hit - self.center).length if hit else 0.12
        return self.center + out * (r + lift), out

    # {
    #   "責務": {"mat": "色ごとの飾りの材質を返す"},
    #   "処理": ["色を名前にして使い回す"],
    #   "引数": {"rgb": "sRGB の色", "prefix": "材質名の頭"},
    #   "戻り値": {"material": "材質"}
    # }
    def mat(self, rgb, prefix="deco"):
        return self.V.mat("%s_%d_%d_%d" % ((prefix,) + tuple(rgb)), tuple(rgb))


# ===== 輪の列を閉じた立体に =====
# {
#   "責務": {"loft": "輪の列を面で閉じた立体にする"},
#   "処理": ["輪をつなぐ", "両端を閉じる"],
#   "引数": {"d": "Deco", "name": "名前", "rows": "同じ点数の輪の列", "m": "材質", "bone": "追従する骨", "line": "輪郭線の太さ"},
#   "戻り値": {"o": "オブジェクト"}
# }
def loft(d, name, rows, m, bone=HEAD, line=0.0008):
    # 隣り合う輪を四角の面でつなぎ、両端をふさぐ
    n = len(rows[0])
    verts = [p for row in rows for p in row]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
             for j in range(len(rows) - 1) for i in range(n)]
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple(range((len(rows) - 1) * n, len(rows) * n)))
    return d.V.mesh_obj(name, verts, faces, m, group=bone, arm=d.arm, line=line)


# ===== 耳の立体 =====
# {
#   "責務": {"ear_shell": "耳の外形を1枚分の立体にする"},
#   "処理": ["高さごとに幅と厚みを決めた楕円の輪を積む"],
#   "引数": {"d": "Deco", "name": "名前", "base": "付け根", "axes": "(上, 横, 前)", "size": "(半幅, 高さ, 厚み)", "m": "材質", "round_": "丸い耳かどうか", "push": "前への出し"},
#   "戻り値": {"o": "オブジェクト"}
# }
def ear_shell(d, name, base, axes, size, m, round_=False, push=0.0):
    up, side, front = axes
    half, high, deep = size
    rows = []
    # 根元から先へ11段の輪を作る。丸耳と三角耳で幅の変化を変える
    for j in range(11):
        t = j / 10
        if round_:
            w = half * math.sqrt(max(0.02, 1 - (max(0.0, t - 0.3) / 0.72) ** 2))
        else:
            w = half * (1 - t ** 1.35) + 0.0012
        # 先へ行くほど薄くする
        th = deep * (1 - t) + 0.0015
        mid = base + up * (high * t) + front * push
        rows.append([mid + side * (w * math.cos(a)) + front * (th * math.sin(a) - 0.35 * th * math.cos(a) ** 2)
                     for a in (2 * math.pi * i / 24 for i in range(24))])
    return loft(d, name, rows, m)


# ===== 耳の毛 =====
# {
#   "責務": {"ear_tuft": "耳の内側の白い毛を作る"},
#   "処理": ["付け根から扇状に細い円すいを立てる"],
#   "引数": {"d": "Deco", "base": "付け根", "axes": "(上, 横, 前)", "rgb": "色", "high": "耳の高さ"},
#   "戻り値": []
# }
def ear_tuft(d, base, axes, rgb, high):
    # 5束の毛を扇状に、先細りの筒で作る
    up, side, front = axes
    for k in range(5):
        u = k / 4 - 0.5
        a = base + up * (high * 0.17) + side * (u * 0.020) + front * 0.013
        mid = a + up * (high * 0.07) + side * (u * 0.016) + front * 0.006
        tip = mid + up * (high * (0.07 - 0.08 * abs(u))) + side * (u * 0.014) - front * 0.001
        path = d.V.bez([a, mid, tip], 5)
        radii = [0.0058 * max(0.08, 1 - (i / (len(path) - 1)) ** 2) for i in range(len(path))]
        d.V.tube("eartuft", path, radii, d.mat(rgb), seg=8, group=HEAD, arm=d.arm, line=0.00025)


# ===== 左右の耳 =====
# {
#   "責務": {"ears": "左右の獣耳を作る"},
#   "処理": ["付け根の向きを決める", "外側・内側・毛を作る"],
#   "引数": {"d": "Deco", "spec": "{outer, inner, tuft, outer_other, inner_other, round} の設定"},
#   "戻り値": []
# }
def ears(d, spec):
    for s, tag in ((1, ""), (-1, "_other")):
        # 頭の斜め上の点を根元にして、耳の上・横・前の向きを作る
        base, out = d.spot(s * 55, 52, -0.014)
        up = (out * 0.55 + Vector((s * 0.12, 0, 0.85))).normalized()
        side = up.cross(Vector((0, 1, 0))).normalized()
        front = side.cross(up).normalized()
        front = front if front.y > 0 else -front
        axes = (up, side, front)
        # 丸耳か三角耳かで大きさを変える。左右で色を変える指定に対応する
        round_ = spec.get("round", False)
        half, high = (0.040, 0.058) if round_ else (0.046, 0.090)
        outer = spec.get("outer" + tag, spec["outer"])
        inner = spec.get("inner" + tag, spec["inner"])
        # 外側、少し手前に内側、その上に白い毛
        ear_shell(d, "ear", base, axes, (half, high, 0.017), d.mat(outer, "ear_out"), round_)
        ear_shell(d, "ear_in", base + up * 0.006, axes, (half * 0.62, high * 0.70, 0.006),
                  d.mat(inner, "ear_in"),
                  round_, push=0.0135)
        ear_tuft(d, base, axes, spec.get("tuft", (255, 250, 250)), high)


# ===== 尻尾 =====
# {
#   "責務": {"tail": "腰の後ろから伸びる尻尾を作る"},
#   "処理": ["曲線に沿う管を作る", "毛先や斑点の色を塗り分ける", "腰の骨に付ける"],
#   "引数": {"d": "Deco", "spec": "{path, radius, color, tip, spot} の設定 (path は腰の位置からの相対)"},
#   "戻り値": {"o": "尻尾のオブジェクト"}
# }
def tail(d, spec):
    hips = d.arm.matrix_world @ d.arm.data.bones[HIPS].head_local
    # 腰の骨を起点に曲線を作る
    # 斑点のある尻尾は模様が出るように細かく分ける
    fine = "spot" in spec
    path = d.V.bez([hips + Vector(p) for p in spec["path"]], 48 if fine else 14)
    n, seg = len(path), 64 if fine else 20
    # 根元は細め、先端は丸くすぼめる
    radii = []
    for i in range(n):
        t = i / (n - 1)
        r = spec["radius"] * (0.55 + 0.45 * min(1.0, t * 3))
        radii.append(r * max(0.12, math.sqrt(max(0.0, 1 - max(0.0, (t - 0.86) / 0.14) ** 2))))
    o = d.V.tube("tail", path, radii, d.mat(spec["color"]), seg=seg, group=HIPS, arm=d.arm, line=0)
    # 色を塗り分けてから輪郭線を付ける
    paint_tail(d, o, spec, path, radii, seg)
    d.V.add_outline(o, 0.0011)
    return o


# ===== 斑点の位置 =====
# {
#   "責務": {"rosettes": "尻尾の表面に置く輪の模様の中心を決める"},
#   "処理": ["長さ方向と周方向の格子に、少しずらして中心を置く"],
#   "引数": {"length": "尻尾の長さ", "around": "一周の長さ"},
#   "戻り値": {"spots": "(長さ方向, 周方向, 半径) の一覧"}
# }
def rosettes(length, around):
    rnd = random.Random(7)
    spots = []
    # 尻尾の表面を格子に区切り、乱数でずらして大きさを決める
    cols = max(3, round(around / 0.075))
    for i in range(int(length / 0.055) + 1):
        for j in range(cols):
            spots.append((0.055 * i + rnd.uniform(-0.012, 0.012),
                          around * (j + 0.5 * (i % 2)) / cols + rnd.uniform(-0.012, 0.012),
                          rnd.uniform(0.013, 0.020)))
    return spots


# ===== 尻尾の塗り分け =====
# {
#   "責務": {"paint_tail": "尻尾の毛先と斑点を塗り分ける"},
#   "処理": ["材質を足して面の位置で選ぶ"],
#   "引数": {"d": "Deco", "o": "尻尾", "spec": "尻尾の設定", "path": "芯の点列", "radii": "輪ごとの半径", "seg": "輪の点数"},
#   "戻り値": []
# }
def paint_tail(d, o, spec, path, radii, seg):
    n = len(path)
    # 長さ方向の距離と、周の長さを求める
    lens = [0.0]
    for a, b in zip(path, path[1:]):
        lens.append(lens[-1] + (b - a).length)
    around = 2 * math.pi * spec["radius"]
    spots = rosettes(lens[-1], around)
    # tip と spot の指定がある物だけ材質を足す
    for key in ("tip", "spot"):
        if key not in spec:
            continue
        o.data.materials.append(d.mat(spec[key], "tail_" + key))
        k = len(o.data.materials) - 1
        for i, p in enumerate(o.data.polygons[:(n - 1) * seg]):
            row, col = i // seg, i % seg
            # 毛先は長さの 72% より先を塗る
            if key == "tip" and row > (n - 1) * 0.72:
                p.material_index = k
            if key != "spot":
                continue
            u, v = lens[row], around * (col + 0.5) / seg
            for su, sv, r in spots:
                dv = (v - sv + around / 2) % around - around / 2
                q = math.hypot(u - su, dv) / r
                # 輪の形の中にある面を塗る
                # 輪の一部を欠けさせて雪豹の模様にする
                if 0.55 < q < 1.0 and math.atan2(dv, u - su) < 2.2:
                    p.material_index = k


# ===== 球 =====
# {
#   "責務": {"ball": "球を1つ作る"},
#   "処理": ["緯度の輪を積む"],
#   "引数": {"d": "Deco", "name": "名前", "c": "中心", "r": "半径", "rgb": "色", "bone": "追従する骨"},
#   "戻り値": []
# }
def ball(d, name, c, r, rgb, bone=HEAD):
    rows = []
    # 緯度9段、経度16分割の輪を作る
    for j in range(9):
        a = -math.pi / 2 + math.pi * (0.04 + 0.92 * j / 8)
        rows.append([c + Vector((math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a))) * r
                     for b in (2 * math.pi * i / 16 for i in range(16))])
    loft(d, name, rows, d.mat(rgb), bone, 0.0006)


# ===== 棒状のピン =====
# {
#   "責務": {"clip": "髪に沿う棒状のヘアピンを作る"},
#   "処理": ["表面の接線方向に管を置く"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "色", "roll": "傾き (度)", "length": "長さ", "r": "太さ"},
#   "戻り値": []
# }
def clip(d, az, el, rgb, roll=0.0, length=0.040, r=0.0032):
    p, n = d.spot(az, el, r + 0.002)
    # 表面の向きの中で roll 度傾けた方向に、少し弓なりの棒を置く
    right, up, _ = d.V.frame_of(n)
    a = right * math.cos(math.radians(roll)) + up * math.sin(math.radians(roll))
    pts = [p + a * (length * (k / 4 - 0.5)) - n * (0.004 * (k / 2 - 1) ** 2) for k in range(5)]
    d.V.tube("clip", pts, r, d.mat(rgb), seg=8, group=HEAD, arm=d.arm)


# ===== ×のピン =====
# {
#   "責務": {"cross_clip": "×の形のヘアピンを作る"},
#   "処理": ["傾きの違う2本の棒を重ねる"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "色", "size": "長さ"},
#   "戻り値": []
# }
def cross_clip(d, az, el, rgb, size=0.030):
    clip(d, az, el, rgb, 45, size, 0.0028)
    clip(d, az, el, rgb, -45, size, 0.0028)


# ===== 蝶結び =====
# {
#   "責務": {"ribbon": "髪の表面に蝶結びを付ける"},
#   "処理": ["向きの位置を取って蝶結びを置く"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "色", "w": "大きさ", "tail_len": "垂れの長さ"},
#   "戻り値": []
# }
def ribbon(d, az, el, rgb, w=0.024, tail_len=1.0):
    p, n = d.spot(az, el, 0.008)
    n = (n + Vector((0, 0.5, 0))).normalized()
    d.V.bow("chara_bow", p, n, w, d.mat(rgb), tail=tail_len, group=HEAD, arm=d.arm)


# ===== 結び目 =====
# {
#   "責務": {"tie": "束ね髪の結び目に髪ゴムと蝶結びを付ける"},
#   "処理": ["左右の結び目の位置に球と蝶結びを置く"],
#   "引数": {"d": "Deco", "pos": "頭の骨からの相対位置 (右側)", "rgb": "色", "w": "蝶結びの大きさ", "head": "頭の位置", "tail_len": "垂れの長さ"},
#   "戻り値": []
# }
def tie(d, pos, rgb, w, head, tail_len=1.2):
    # 左右の結び目に玉を置き、幅の指定があればリボンも付ける
    for s in (1, -1):
        p = Vector((s * pos[0], head.y + pos[1], head.z + pos[2]))
        ball(d, "hairtie", p, 0.012, rgb)
        n = Vector((s * 0.6, 0.75, 0.2)).normalized()
        if w > 0:
            d.V.bow("tie_ribbon", p + n * 0.022, n, w, d.mat(rgb), tail=tail_len, group=HEAD, arm=d.arm)


# ===== 薄い板 =====
# {
#   "責務": {"disc": "楕円の薄い板状の飾りを作る"},
#   "処理": ["中心へ向かって盛り上がる輪を重ねる"],
#   "引数": {"d": "Deco", "c": "中心", "n": "正面の向き", "rx": "横の半径", "ry": "縦の半径", "rgb": "色", "lift": "手前への出し", "offset": "(右, 上) のずれ"},
#   "戻り値": []
# }
def disc(d, c, n, rx, ry, rgb, lift=0.0, offset=(0.0, 0.0)):
    # 中心を面の向きでずらし、3段の輪で少し膨らませる
    right, up, front = d.V.frame_of(n)
    mid = c + right * offset[0] + up * offset[1] + front * lift
    rows = [[mid + right * (math.cos(a) * rx * k) + up * (math.sin(a) * ry * k) + front * h
             for a in (2 * math.pi * i / 20 for i in range(20))]
            for k, h in ((1.0, 0.0), (0.9, 0.0028), (0.45, 0.0042))]
    loft(d, "disc", rows, d.mat(rgb), HEAD, 0.0005)


# ===== 肉球 =====
# {
#   "責務": {"paw": "肉球の形の髪留めを作る"},
#   "処理": ["白い土台を置く", "大きい肉球と4つの指を重ねる"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "肉球の色", "size": "半径"},
#   "戻り値": []
# }
def paw(d, az, el, rgb, size=0.018):
    p, n = d.spot(az, el, 0.008)
    n = (n + Vector((0, 0.6, 0))).normalized()
    white = (250, 250, 255)
    # 白い土台、大きい肉球、指の丸4つ
    disc(d, p, n, size, size * 0.9, white)
    disc(d, p, n, size * 0.62, size * 0.50, rgb, 0.003, (0.0, -size * 0.20))
    for x, y in ((-0.72, 0.45), (-0.27, 0.82), (0.27, 0.82), (0.72, 0.45)):
        disc(d, p, n, size * 0.27, size * 0.30, white, 0.0, (x * size, y * size))
        disc(d, p, n, size * 0.17, size * 0.20, rgb, 0.003, (x * size, y * size))


# ===== ハート =====
# {
#   "責務": {"heart_clip": "ハート形の髪飾りを作る"},
#   "処理": ["表面の位置にハートを置く"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "色", "size": "大きさ"},
#   "戻り値": []
# }
def heart_clip(d, az, el, rgb, size=0.020):
    p, n = d.spot(az, el, 0.010)
    n = (n + Vector((0, 0.6, 0))).normalized()
    d.V.heart("chara_heart", p, n, size, d.mat(rgb), group=HEAD, arm=d.arm)


# ===== 垂れる細リボン =====
# {
#   "責務": {"streamers": "頭の横から垂れる細いリボンを作る"},
#   "処理": ["表面の位置から下へ2本の帯を垂らす"],
#   "引数": {"d": "Deco", "az": "方位角 (右側)", "el": "仰角", "rgb": "色", "length": "長さ"},
#   "戻り値": []
# }
def streamers(d, az, el, rgb, length=0.15):
    # 左右に、小さい蝶結びと長さの違うひも2本
    for s in (1, -1):
        p, n = d.spot(s * az, el, 0.012)
        d.V.bow("streamer_bow", p + n * 0.006, (n + Vector((0, 0.8, 0))).normalized(), 0.022, d.mat(rgb),
                tail=0.0,
                group=HEAD, arm=d.arm)
        for k, (dx, ln) in enumerate(((0.012, 1.0), (0.026, 0.72))):
            pts = [p, p + n * 0.02 + Vector((s * dx, 0.012, -0.02)),
                   p + Vector((s * (dx + 0.022), 0.022 - 0.006 * k, -length * ln * 0.6)),
                   p + Vector((s * (dx + 0.014), 0.026, -length * ln))]
            d.V.tube("streamer", d.V.bez(pts, 8), 0.0022, d.mat(rgb), seg=8, group=HEAD, arm=d.arm)


# ===== 光の輪 =====
# {
#   "責務": {"halo": "頭の上に浮く光の輪を作る"},
#   "処理": ["傾けた円の管を作る"],
#   "引数": {"d": "Deco", "rgb": "色", "radius": "半径", "height": "頭の中心からの高さ"},
#   "戻り値": []
# }
def halo(d, rgb, radius=0.095, height=0.215):
    c = d.center + Vector((0, 0.0, height))
    pts = [c + Vector((math.cos(a) * radius, math.sin(a) * radius * 0.8, math.sin(a) * radius * 0.16))
           for a in (2 * math.pi * i / 40 for i in range(41))]
    d.V.tube("halo", pts, 0.0048, d.V.mat("halo_glow", tuple(rgb), shadow=(1, 1, 1)), seg=10, group=HEAD,
             arm=d.arm, line=0.0004, cap=False)


# ===== アホ毛 =====
# {
#   "責務": {"ahoge": "頭頂から跳ねる毛を作る"},
#   "処理": ["弧を描く先細りの管を作る"],
#   "引数": {"d": "Deco", "rgb": "色"},
#   "戻り値": []
# }
def ahoge(d, rgb):
    # 頭頂から上へ曲がる、先細りの筒
    p, _ = d.spot(0, 82, -0.004)
    pts = [p + Vector(v) for v in ((0, 0, 0), (0.006, 0.004, 0.035), (0.030, 0.006, 0.050),
                                   (0.050, 0.004, 0.030))]
    path = d.V.bez(pts, 8)
    radii = [0.0038 * (1 - 0.9 * i / (len(path) - 1)) for i in range(len(path))]
    d.V.tube("ahoge", path, radii, d.mat(rgb), seg=8, group=HEAD, arm=d.arm, line=0.0004)


# ===== うさぎの飾り =====
# {
#   "責務": {"charm": "うさぎの顔の髪飾りを作る"},
#   "処理": ["丸い顔と長い耳2本と目を置く"],
#   "引数": {"d": "Deco", "az": "方位角", "el": "仰角", "rgb": "色"},
#   "戻り値": []
# }
def charm(d, az, el, rgb):
    p, n = d.spot(az, el, 0.016)
    n = (n + Vector((0, 0.7, 0))).normalized()
    right, up, front = d.V.frame_of(n)
    # 顔の円、左右の耳 (外と内)、目
    disc(d, p, n, 0.021, 0.018, rgb, 0.004)
    for s in (1, -1):
        disc(d, p, n, 0.0062, 0.017, rgb, 0.002, (s * 0.010, 0.026))
        disc(d, p, n, 0.0028, 0.010, (250, 170, 190), 0.006, (s * 0.010, 0.027))
        disc(d, p, n, 0.0022, 0.0028, (90, 60, 80), 0.008, (s * 0.007, 0.0))


# ===== 舌 =====
# {
#   "責務": {"tongue": "口の下側に小さく出した舌を作る"},
#   "処理": ["口の材質の頂点から口の位置を測る", "平たい舌を置く"],
#   "引数": {"d": "Deco", "face": "顔", "x": "左右のずれ"},
#   "戻り値": []
# }
def tongue(d, face, x=0.004):
    import expressions as E
    # 表情を反映した口の頂点から、前端と下端を探して置く
    co = E.mixed_coords(face)
    names = [m.name for m in face.data.materials]
    mouth = [co[v] for p in face.data.polygons if "Mouth" in names[p.material_index] for v in p.vertices]
    front = max(v.y for v in mouth)
    low = min(v.z for v in mouth if v.y > front - 0.006)
    disc(d, Vector((x, front + 0.0004, low + 0.0016)), Vector((0, 1, 0)), 0.0048, 0.0042, (240, 120, 130))
