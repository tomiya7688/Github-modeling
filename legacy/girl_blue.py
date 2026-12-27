"""水色サイドテールの黒ウサ耳の女の子 (mmd_base の素体を利用)。
blender -b --factory-startup --python-exit-code 1 --python girl_blue.py
  [-- --only front,face --scale 0.5 --samples 8]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_blue_gothic_common as gc
import mmd_base as mb

V, TAU = Vector, math.tau
OUT = os.path.join(gc.HERE, "output", "mmd", "blue")

SIZES = mb.BodyParams(height=1.50, underbust=0.98, bust=1.0)

# 直立。両腕でおなかの前のぬいぐるみを抱える。
POSE = {
    s: {"arm": [(x * 0.112, 0.008, 1.158), (x * 0.178, 0.006, 0.952), (x * 0.098, -0.132, 0.940)],
        "hand_dir": (-x * 0.76, -0.64, 0.06), "palm": (-x * 0.60, 0.78, 0.0), "curl": 0.55}
    for s, x in (("R", -1), ("L", 1))
}


# {
#   "責務": {"materials": "水色の子の衣装で使うマテリアルを作る"},
#   "処理": ["色ごとにトゥーンマテリアルを作る"],
#   "引数": {},
#   "戻り値": {"m": "名前→マテリアルの辞書"}
# }
def materials():
    T = mb.toon
    return dict(black=T("Dress", (66, 58, 80), (40, 34, 54), edge=0.25),
                dark=T("DressFold", (46, 40, 60), (32, 28, 46)),
                white=T("White", (252, 251, 255), (206, 204, 232), edge=0.0),
                blue=T("RibbonBlue", (56, 170, 214), (36, 122, 178)),
                shoe=T("Shoe", (58, 50, 68), (32, 28, 42), edge=0.35),
                sole=T("Sole", (92, 78, 96), (62, 52, 70)),
                sw=T("SockWhite", (248, 247, 252), (204, 202, 228), edge=0.05),
                sk=T("SockBlack", (74, 70, 86), (48, 44, 62), edge=0.05))


# ====================================================================
# 衣装: 黒の膝上ワンピース + ボーダーのニーソックス + 黒い靴
# ====================================================================
# {
#   "責務": {"striped_socks": "横じまのニーソックスを作る"},
#   "処理": ["脚の表面から切り出す", "縞の境目で面を割る", "交互に黒を割り当てて厚みを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "white": "白のマテリアル", "black": "黒のマテリアル", "top": "靴下の上端の高さ"},
#   "戻り値": []
# }
def striped_socks(b, white, black, top=0.50):
    ob = mb.skin_layer(b, "Sock", white, 0.0, top)
    ob.data.materials.append(black)
    step = 0.040
    edges = [top - 0.028 - step * i for i in range(12) if top - 0.028 - step * i > 0.06]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for z in edges:                       # 縞の境目で面を割って、まっすぐな線にする
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z * b.k), plane_no=(0, 0, 1))
    for f in bm.faces:
        z = f.calc_center_median().z / b.k
        n = sum(1 for e in edges if z < e)
        f.material_index = n % 2
        f.smooth = True
    bm.to_mesh(ob.data)
    bm.free()
    mb.apply_solidify(ob, 0.001, 1.0)


# {
#   "責務": {"bodice": "身頃を作る"},
#   "処理": ["肩・胸元・背中は素体の表面から作る", "胴はなだらかな筒を重ねる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": {"yoke": "肩まわりのオブジェクト"}
# }
def bodice(b, m):
    black = m["black"]
    yoke = mb.skin_layer(b, "Yoke", black, 1.10, 1.212, off=0.0045,
                         x_max=0.152 * b.params.shoulder)
    zs = [0.925 + (1.140 - 0.925) * i / 22 for i in range(23)]
    mb.apply_solidify(mb.loft("Bodice", [b.torso_ring(z, 0.0085, 96) for z in zs], black,
                              cap=False), 0.002)
    return yoke


# {
#   "責務": {"sleeves": "左右の短いパフスリーブと白い袖口を作る"},
#   "処理": ["ふくらみを作る", "袖口の白い帯を巻く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def sleeves(b, m):
    for side in (-1, 1):
        gc.puff(b, "Sleeve", side, 0.06, 0.52, m["black"], swell=0.015, base=0.007)
        gc.sleeve(b, "SleeveBand", side, [0.50, 0.55, 0.62], [0.007, 0.006, 0.006], m["white"])


# {
#   "責務": {"neck_band": "首まわりの白い立ち上がりを作る"},
#   "処理": ["首の輪を3段張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def neck_band(b, m):
    neck = []
    for z, r in ((1.200, 0.036), (1.212, 0.0325), (1.226, 0.031)):
        neck.append([b.p(r * math.sin(a), 0.0095 - r * math.cos(a), z)
                     for a in (TAU * i / 48 for i in range(48))])
    mb.apply_solidify(mb.loft("NeckBand", neck, m["white"], cap=False), 0.0025)


# {
#   "責務": {"round_collar": "片側の白い丸襟を作る (前で分かれ後ろでつながる)"},
#   "処理": ["首元から外縁へ向けて服の面に沿う列を作る", "面を張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "s": "左右の符号", "tree": "肩まわりの面の探索木"},
#   "戻り値": []
# }
def round_collar(b, m, s, tree):
    cols = []
    for i in range(37):
        f = i / 36
        a = s * (0.02 + (math.pi - 0.02) * f)
        width = 1.0 if 0.13 < f else 0.45 + 0.55 * math.sin(f / 0.13 * math.pi / 2)
        inner = b.p(0.031 * math.sin(a), 0.0095 - 0.031 * math.cos(a), 1.214)
        out = b.p(0.079 * math.sin(a), 0.006 - (0.075 if math.cos(a) > 0 else 0.060)
                  * math.cos(a), 1.176)
        col = [inner]
        for j in range(1, 7):
            v = j / 6 * width
            col.append(gc.on_surface(tree, inner.lerp(out, v), 0.0058 * b.k))
        cols.append(col)
    mb.apply_solidify(mb.loft("Collar", cols, m["white"], cap=False, closed=False), 0.002)


# {
#   "責務": {"chest_ornaments": "胸元の青いリボンと前ボタンを作る"},
#   "処理": ["蝶結びを置く", "ボタンを3個付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def chest_ornaments(b, m):
    mb.bow(b.torso_point(1.150, 0, 0.022), 0.040 * b.k, m["blue"], tail_len=1.25)
    for z in (1.075, 1.035, 0.995):
        gc.ellipsoid("Button", b.torso_point(z, 0, 0.0115), (0.0055, 0.003, 0.0055), m["white"],
                     segs=16, rows=8)


# {
#   "責務": {"belt": "ウエストの帯を作る"},
#   "処理": ["胴の輪を6段張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def belt(b, m):
    zs = [0.925 + 0.042 * i / 5 for i in range(6)]
    mb.apply_solidify(mb.loft("Belt", [b.torso_ring(z, 0.0125, 96) for z in zs], m["dark"],
                              cap=False), 0.0025)


# {
#   "責務": {"mini_skirt": "膝上のスカートと白線と裏地を作る"},
#   "処理": ["本体を張って影を塗る", "裾近くに白線を入れる", "内側に裏地を張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def mini_skirt(b, m):
    rings = gc.skirt_rings(b, 0.945, 0.545, 0.215, 0.011, 0.055, folds=14, power=0.75)
    skirt = mb.loft("Skirt", rings, m["black"], cap=False)
    gc.skirt_shade(skirt, rings, m["dark"], 14)
    mb.apply_solidify(skirt, 0.003)
    line = gc.skirt_rings(b, 0.945, 0.545, 0.215, 0.0135, 0.055, folds=14, power=0.75)
    mb.apply_solidify(mb.loft("SkirtLine", line[25:27], m["white"], cap=False), 0.0015)
    under = gc.skirt_rings(b, 0.940, 0.538, 0.205, 0.007, 0.050, folds=14, power=0.75)
    mb.apply_solidify(mb.loft("Lining", under, m["dark"], cap=False), 0.002)


# {
#   "責務": {"dress_outfit": "黒いワンピース一式を作る"},
#   "処理": ["身頃・袖・襟・飾り・帯・スカート・靴下・靴の順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": []
# }
def dress_outfit(b):
    m = materials()
    yoke = bodice(b, m)
    sleeves(b, m)
    neck_band(b, m)
    tree = gc.bvh([yoke])
    for s in (-1, 1):
        round_collar(b, m, s, tree)
    mb.apply_solidify(yoke, 0.001, 1.0)
    chest_ornaments(b, m)
    belt(b, m)
    mini_skirt(b, m)
    striped_socks(b, m["sw"], m["sk"])
    gc.shoes(b, m["shoe"], m["sole"])


mb.register_outfit("blue_dress", dress_outfit)


# ====================================================================
# 髪
# ====================================================================
# {
#   "責務": {"surf": "頭の表面の点を角度 (度) で指定して得る"},
#   "処理": ["頭の大きさに合わせて浮かせる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "u": "高さ (0: 顎, 1: 頭頂)", "deg": "正面からの角度", "off": "肌や服の面からの浮き"},
#   "戻り値": {"p": "頭の表面の点"}
# }
def surf(b, head, u, deg, off=0.016):
    return head.surface(u, math.radians(deg), off * b.hk)


# {
#   "責務": {"front_hair": "片目にかかりぎみに右へ流す前髪を作る"},
#   "処理": ["表の1行ごとに根元から毛先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル"},
#   "戻り値": []
# }
def front_hair(b, head, hair):
    c, hk = head.center, b.hk
    S = lambda *a: surf(b, head, *a)
    # (毛先の角度, 毛先の高さ, 半幅, 根元の角度)
    bangs = [(-55, 0.34, 0.022, -34), (-40, 0.47, 0.025, -20), (-25, 0.54, 0.024, -4),
             (-11, 0.46, 0.022, 10), (3, 0.50, 0.020, 18), (16, 0.55, 0.022, 24),
             (30, 0.52, 0.022, 30), (43, 0.47, 0.022, 36), (58, 0.33, 0.022, 45)]
    for i, (deg, u, w, root) in enumerate(bangs):
        lift = 0.020 + 0.003 * (i % 2)
        mb.strand([S(0.965, root * 0.5 + 8, 0.012), S(0.87, root, lift + 0.002),
                   S(0.73, (root + deg) / 2, lift), S((u + 0.70) / 2, deg * 0.95, lift - 0.001),
                   S(u, deg - 4, lift)],
                  w * hk, hair, center=c, thick=0.0058, profile=[0.5, 0.9, 1.0, 0.8, 0.02])


# {
#   "責務": {"front_locks": "顔の横から肩の前へ下りる長い房を作る"},
#   "処理": ["左右に手前と奥の房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル"},
#   "戻り値": []
# }
def front_locks(b, head, hair, hair2):
    c, hk, sh = head.center, b.hk, b.params.shoulder
    S = lambda *a: surf(b, head, *a)
    for s in (-1, 1):
        mb.strand([S(0.93, s * 45), S(0.72, s * 64, 0.024), S(0.42, s * 68, 0.025),
                   S(0.15, s * 68, 0.030), b.p(s * 0.092 * sh, -0.076, 1.185),
                   b.p(s * 0.100 * sh, -0.092, 1.090), b.p(s * 0.125 * sh, -0.090, 1.010)],
                  0.019 * hk, hair, center=c, thick=0.0065,
                  profile=[0.45, 0.85, 1.0, 0.85, 0.65, 0.4, 0.02], n=48,
                  wave=s * 0.010, waves=1.4)
        mb.strand([S(0.90, s * 62), S(0.60, s * 80, 0.022), S(0.30, s * 80, 0.024),
                   b.p(s * 0.118, -0.030, 1.215), b.p(s * 0.165 * sh, -0.012, 1.120),
                   b.p(s * 0.175 * sh, -0.030, 1.030)],
                  0.016 * hk, hair2, center=c, thick=0.0055)


# {
#   "責務": {"back_hair": "太ももまでの後ろ髪を作る"},
#   "処理": ["左右に広がる13本の房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル", "hair3": "毛先のマテリアル"},
#   "戻り値": []
# }
def back_hair(b, head, hair, hair2, hair3):
    c, hk = head.center, b.hk
    S = lambda *a: surf(b, head, *a)
    n = 13
    for i in range(n):
        f = i / (n - 1) * 2 - 1
        deg = 180 + f * 98
        sx = math.sin(math.radians(deg))
        zend = 0.66 + 0.12 * abs(f) + 0.06 * math.sin(i * 1.7)
        mb.strand([S(0.94, deg, 0.010), S(0.66, deg, 0.022), S(0.30, deg, 0.024),
                   b.p(sx * 0.135, 0.105 - 0.045 * abs(f), 1.150),
                   b.p(sx * 0.155, 0.125 - 0.055 * abs(f), 1.00),
                   b.p(sx * 0.180, 0.140 - 0.05 * abs(f), 0.83),
                   b.p(sx * 0.215 + 0.02 * math.sin(i * 2.3), 0.135 - 0.05 * abs(f), zend)],
                  (0.034 + 0.012 * (i % 2)) * hk, (hair2, hair3, hair2, hair)[i % 4], center=c,
                  thick=0.014, profile=[0.45, 0.85, 1.0, 0.95, 0.82, 0.55, 0.02], n=60,
                  wave=0.020, waves=1.8, phase=i * 0.9, depth_wave=0.012,
                  roll=0.45 * math.sin(i * 2.4))


# {
#   "責務": {"side_tail": "キャラの右側のサイドテールを作る (結び目から上へはね外へ流れて落ちる)"},
#   "処理": ["表の1行ごとに結び目から毛先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "hair2": "長い髪のマテリアル", "hair3": "毛先のマテリアル"},
#   "戻り値": []
# }
def side_tail(b, hair2, hair3):
    h, hk = b.head_h, b.hk
    s = -1
    tie = V((s * 0.43 * h, 0.14 * h, b.chin_z + 0.80 * h))
    core = V((s * 0.19, 0.06, 1.0))
    # (dx, dy, 張り出し, 毛先x, 毛先y, 毛先z, 半幅, 位相)
    locks = [(0.000, 0.000, 0.230, 0.300, 0.040, 0.56, 0.042, 0.0),
             (0.006, -0.034, 0.210, 0.245, -0.055, 0.73, 0.030, 1.2),
             (0.004, 0.036, 0.215, 0.255, 0.150, 0.50, 0.039, 2.3),
             (0.014, -0.012, 0.270, 0.390, -0.005, 0.74, 0.025, 3.4),
             (-0.004, 0.028, 0.175, 0.200, 0.170, 0.62, 0.033, 4.2),
             (0.010, -0.024, 0.255, 0.360, -0.040, 0.91, 0.022, 5.1),
             (-0.006, -0.038, 0.180, 0.195, -0.050, 0.87, 0.022, 0.7)]
    for j, (dx, dy, bulge, ex, ey, ez, w, ph) in enumerate(locks):
        d = V((s * dx, dy, 0))
        zm = min(1.215, ez + 0.42)
        pts = [tie + d * 0.3,
               tie + V((s * 0.060, 0.006, 0.050)) + d * 1.5,
               tie + V((s * 0.122, 0.012, 0.010)) + d * 2.4,
               b.p(s * bulge, 0.055 + dy * 2, zm),
               b.p(s * (bulge + ex) * 0.49, (0.055 + ey) / 2 + dy * 2, (zm + ez) / 2),
               b.p(s * ex * 0.93, ey, ez + 0.065),
               b.p(s * ex * 1.03, ey - 0.012, ez + (0.040 if j % 2 == 0 else -0.01))]
        mb.strand(pts, w * 0.92 * hk, hair2 if j % 3 != 2 else hair3, center=core,
                  thick=w * 0.50, n=64, twist=s * (0.5 if j % 2 else -0.35),
                  roll=s * (0.0, 0.9, -0.8, -0.5, 0.7, 1.1, -1.0)[j],
                  profile=[0.30, 0.70, 0.95, 1.0, 0.90, 0.55, 0.02],
                  wave=s * 0.022, waves=1.8, phase=ph, depth_wave=0.030)


# {
#   "責務": {"crown_hair": "頭頂の房とはね毛を作る"},
#   "処理": ["角度ごとに短い房を通す", "左上にはね毛を足す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル"},
#   "戻り値": []
# }
def crown_hair(b, head, hair):
    c, hk = head.center, b.hk
    S = lambda *a: surf(b, head, *a)
    for deg in (-150, -110, -75, -35, 8, 45, 85, 125, 165):
        mb.strand([S(0.975, deg * 0.2, 0.012), S(0.93, deg * 0.8, 0.017), S(0.80, deg, 0.015),
                   S(0.66, deg * 1.04, 0.008)], 0.030 * hk, hair, center=c, thick=0.006,
                  profile=[0.3, 0.9, 1.0, 0.02], n=18)
    mb.strand([S(0.93, 55, 0.012), S(0.80, 85, 0.045), S(0.62, 96, 0.070), S(0.55, 92, 0.085)],
              0.006 * hk, hair, center=c, profile=[0.8, 1.0, 0.6, 0.02], n=20)


# {
#   "責務": {"hairdo": "髪全体を作る"},
#   "処理": ["地肌を覆う", "前髪・横・後ろ・サイドテール・頭頂の順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル", "hair3": "毛先のマテリアル"},
#   "戻り値": []
# }
def hairdo(b, head, hair, hair2, hair3):
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.45, back=0.14)
    front_hair(b, head, hair)
    front_locks(b, head, hair, hair2)
    back_hair(b, head, hair, hair2, hair3)
    side_tail(b, hair2, hair3)
    crown_hair(b, head, hair)


# ====================================================================
# ウサ耳とリボン
# ====================================================================
# {
#   "責務": {"ear_band": "ウサ耳のカチューシャの帯を作る"},
#   "処理": ["頭の上を渡る点列を作り後ろへ寄せる", "筒を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "black": "帯のマテリアル"},
#   "戻り値": []
# }
def ear_band(b, head, black):
    h, hk = b.head_h, b.hk
    band = [head.surface(0.99 - 0.34 * abs(a) ** 2.2,
                         math.radians(math.copysign(88, a) * min(1, abs(a) * 1.7)), 0.027 * hk)
            for a in (i / 16 - 1 for i in range(33))]
    for i, p in enumerate(band):
        a = i / 16 - 1
        p.y = p.y * min(1, abs(a) * 1.3) + 0.04 * h
        p.z = max(p.z, b.chin_z + (0.99 - 0.34 * abs(a) ** 2.2) * h + 0.026 * hk * (1 - abs(a)))
    mb.tube("Band", band, 0.0085 * hk, black, rb=0.004 * hk, up=(0, 1, 0), segs=14, n=60)


# {
#   "責務": {"ear_rings": "ウサ耳の片面の断面の輪を作る"},
#   "処理": ["中心線に沿って幅と厚みを変えた楕円を並べる"],
#   "引数": {"path": "耳の中心線", "h": "頭の高さ", "sc": "内側の耳の縮小率", "dy": "前への出し量"},
#   "戻り値": {"rings": "輪の一覧"}
# }
def ear_rings(path, h, sc, dy):
    rings = []
    for i in range(22):
        t = i / 21
        j = int(round(t * 21 * sc + 21 * (1 - sc) * 0.4))
        p = path[j]
        tg = (path[min(j + 1, 21)] - path[max(j - 1, 0)]).normalized()
        ax = V((tg.z, 0, -tg.x)).normalized()
        w = h * sc * (0.062 + 0.098 * math.sin(math.pi * min(t * 0.92, 1)) ** 0.8)
        d = h * sc * 0.040
        # 先端は丸くすぼめる
        if t > 0.8:
            f = math.sqrt(max(0.01, 1 - ((t - 0.8) / 0.2) ** 2))
            w, d = w * f, d * f
        rings.append([p + ax * (w * math.cos(TAU * k / 24))
                      + V((0, d * math.sin(TAU * k / 24) + dy * h * (1 - 0.3 * t), 0))
                      for k in range(24)])
    return rings


# {
#   "責務": {"bunny_ear": "片耳を作る"},
#   "処理": ["中心線を作る", "外側と内側の面を張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "s": "左右の符号", "black": "外側のマテリアル", "inner": "内側のマテリアル"},
#   "戻り値": []
# }
def bunny_ear(b, s, black, inner):
    h = b.head_h
    root = V((s * 0.23 * h, 0.065 * h, b.chin_z + 1.0 * h))
    mid = root + V((s * 0.20 * h, 0.03 * h, 0.40 * h))
    tip = root + V((s * (0.66 if s < 0 else 0.44) * h, 0.07 * h, (0.82 if s < 0 else 0.86) * h))
    path = mb.catmull([root, mid, tip], 22)
    for name, mat, sc, dy in (("Ear_", black, 1.0, 0.0), ("EarIn", inner, 0.55, -0.026)):
        mb.loft(name, ear_rings(path, h, sc, dy), mat)


# {
#   "責務": {"bunny_ears": "黒ウサ耳一式を作る"},
#   "処理": ["カチューシャの帯と左右の耳を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "black": "外側のマテリアル", "inner": "内側のマテリアル"},
#   "戻り値": []
# }
def bunny_ears(b, head, black, inner):
    ear_band(b, head, black)
    for s in (-1, 1):
        bunny_ear(b, s, black, inner)


# {
#   "責務": {"tail_ribbons": "サイドテールの結び目のリボンを作る"},
#   "処理": ["桃色の蝶結びと長い垂れの黒い蝶結びを重ねる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "pink": "桃色のマテリアル", "black": "黒のマテリアル"},
#   "戻り値": []
# }
def tail_ribbons(b, pink, black):
    h, hk = b.head_h, b.hk
    tie = V((-0.47 * h, 0.08 * h, b.chin_z + 0.80 * h))
    mb.bow(tie + V((-0.014, -0.030, 0.026)), 0.070 * hk, pink,
           normal=(-0.45, -0.88, 0.1), up=(-0.30, 0, 1), tails=False)
    mb.bow(tie + V((-0.038, -0.026, -0.022)), 0.064 * hk, black,
           normal=(-0.55, -0.82, 0.0), up=(0.1, 0, 1), tail_len=2.0)


# ====================================================================
# ぬいぐるみ (茶色のうさ耳の子) としっぽ
# ====================================================================
# {
#   "責務": {"plush_face_material": "ぬいぐるみの顔を描いたマテリアルを作る"},
#   "処理": ["目・頬・口を描く", "画像を貼ったトゥーンにする"],
#   "引数": {},
#   "戻り値": {"face_mat": "顔のマテリアル"}
# }
def plush_face_material():
    T = mb.toon
    skin = (255, 222, 200)
    cv = mb._Canvas(512, skin)
    for s in (-1, 1):
        cv.poly(mb._ell(s * 0.165, 0.40, 0.050, 0.062), (62, 40, 46))
        cv.poly(mb._ell(s * 0.165 - 0.016, 0.424, 0.015, 0.017), (255, 255, 255))
        cv.soft(s * 0.235, 0.295, 0.075, 0.045, (255, 130, 140), 0.55)
    cv.stroke([(-0.060, 0.295), (-0.030, 0.265), (0.000, 0.298)], 0.014, (120, 62, 66))
    cv.stroke([(0.000, 0.298), (0.030, 0.265), (0.060, 0.295)], 0.014, (120, 62, 66))
    img = cv.image("PlushFace")
    return T("PlushFaceMat", skin, (238, 190, 182), image=img, edge=-0.4)


# {
#   "責務": {"plush_head": "ぬいぐるみの頭を作り顔の UV を付ける"},
#   "処理": ["楕円体を作る", "前面に顔画像を投影する"],
#   "引数": {"hc": "頭の中心", "radii": "(rx, ry, rz)", "face_mat": "顔のマテリアル"},
#   "戻り値": []
# }
def plush_head(hc, radii, face_mat):
    rx, ry, rz = radii
    head = gc.ellipsoid("PlushHead", hc, (rx, ry, rz), face_mat, segs=48, rows=32)
    uv = head.data.uv_layers.new(name="UVMap")
    for poly in head.data.polygons:
        front = poly.center.y < hc.y
        for li in poly.loop_indices:
            p = head.data.vertices[head.data.loops[li].vertex_index].co
            uv.data[li].uv = ((p.x - hc.x) / (2.3 * rx) + 0.5,
                              (p.z - hc.z + rz) / (2 * rz)) if front else (0.002, 0.002)


# {
#   "責務": {"plush_hair": "ぬいぐるみのぱっつん髪を作る"},
#   "処理": ["前だけ裾を上げた半球の輪を張る"],
#   "引数": {"hc": "頭の中心", "radii": "(rx, ry, rz)", "brown": "髪のマテリアル"},
#   "戻り値": []
# }
def plush_hair(hc, radii, brown):
    rx, ry, rz = radii
    rings = []
    for i in range(16):
        ring = []
        for j in range(64):
            a = TAU * j / 64
            front = max(math.cos(a), 0)
            low = -0.55 + (0.95 + 0.07 * abs(math.sin(a * 9))) * min(1, front * 1.9)
            z = max(-0.55, low) + (0.995 - max(-0.55, low)) * math.sin(i / 15 * math.pi / 2)
            q = math.sqrt(max(0, 1 - z * z))
            ring.append(hc + V((rx * 1.09 * q * math.sin(a), -ry * 1.09 * q * math.cos(a),
                                rz * 1.09 * z)))
        rings.append(ring)
    mb.loft("PlushHair", rings, brown)


# {
#   "責務": {"plush_ears": "ぬいぐるみのうさ耳を左右に作る"},
#   "処理": ["外側と内側の筒を重ねる"],
#   "引数": {"hc": "頭の中心", "rz": "頭の縦半径", "brown": "耳のマテリアル", "pink": "桃色のマテリアル"},
#   "戻り値": []
# }
def plush_ears(hc, rz, brown, pink):
    for s in (-1, 1):
        root = hc + V((s * 0.028, 0.004, rz * 0.85))
        pts = [root, root + V((s * 0.022, 0.004, 0.038)), root + V((s * 0.048, 0.006, 0.070))]
        mb.tube("PlushEar", pts, [0.014, 0.024, 0.013], brown, rb=[0.010, 0.012, 0.008],
                up=(1, 0, -0.5), segs=20, n=20, round_ends=True)
        inner = [p + V((0, -0.0095, 0)) for p in pts]
        mb.tube("PlushEarIn", inner, [0.006, 0.014, 0.006], pink, rb=0.004, up=(1, 0, -0.5),
                segs=16, n=20, round_ends=True)


# {
#   "責務": {"plush_torso": "ぬいぐるみの胴を作る"},
#   "処理": ["縦の太い筒を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "cloth": "服のマテリアル"},
#   "戻り値": []
# }
def plush_torso(b, cloth):
    k = b.k
    mb.tube("PlushBody", [b.p(0, -0.130, 1.000), b.p(0, -0.132, 0.955), b.p(0, -0.130, 0.905)],
            [0.028 * k, 0.046 * k, 0.042 * k], cloth, rb=[0.024 * k, 0.038 * k, 0.034 * k],
            segs=28, round_ends=True)


# {
#   "責務": {"plush_limbs": "ぬいぐるみの片側の腕と手先と脚を作る"},
#   "処理": ["腕・手先・脚の順に置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "s": "左右の符号", "cloth": "服のマテリアル", "brown": "脚のマテリアル", "teal": "手先のマテリアル"},
#   "戻り値": []
# }
def plush_limbs(b, s, cloth, brown, teal):
    k = b.k
    mb.tube("PlushArm", [b.p(s * 0.025, -0.140, 0.985), b.p(s * 0.072, -0.165, 0.975),
                         b.p(s * 0.098, -0.195, 0.980)],
            [0.018 * k, 0.017 * k, 0.019 * k], cloth, segs=20, round_ends=True)
    gc.ellipsoid("PlushPaw", b.p(s * 0.103, -0.205, 0.981), (0.016, 0.009, 0.016), teal,
                 segs=20, rows=10)
    mb.tube("PlushLeg", [b.p(s * 0.022, -0.135, 0.915), b.p(s * 0.040, -0.155, 0.865),
                         b.p(s * 0.046, -0.175, 0.850)],
            [0.022 * k, 0.020 * k, 0.022 * k], brown, segs=20, round_ends=True)


# {
#   "責務": {"plush": "抱えるぬいぐるみを作る (顔は立体を使わずテクスチャで描く)"},
#   "処理": ["マテリアルを作る", "頭・髪・耳・胴・手足・リボンの順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": []
# }
def plush(b):
    T = mb.toon
    brown = T("PlushBrown", (128, 92, 82), (96, 66, 66))
    cloth = T("PlushCloth", (68, 54, 64), (44, 34, 46), edge=0.2)
    pink = T("PlushPink", (240, 138, 170), (204, 102, 142))
    teal = T("PlushTeal", (46, 160, 184), (30, 118, 148))
    face_mat = plush_face_material()
    k = b.k
    hc = b.p(0.0, -0.138, 1.040)
    radii = (0.060 * k, 0.050 * k, 0.056 * k)
    plush_head(hc, radii, face_mat)
    plush_hair(hc, radii, brown)
    plush_ears(hc, radii[2], brown, pink)
    plush_torso(b, cloth)
    for s in (-1, 1):
        plush_limbs(b, s, cloth, brown, teal)
    mb.bow(b.p(0, -0.186, 0.983), 0.030 * k, teal, tail_len=0.8)


# {
#   "責務": {"pompom": "お尻の丸いしっぽを作る"},
#   "処理": ["服の後ろ面を光線で探す", "凹凸を付けた球を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "garments": "位置を合わせる服", "white": "しっぽのマテリアル"},
#   "戻り値": []
# }
def pompom(b, garments, white):
    tree = gc.bvh(garments)
    hit = tree.ray_cast(V((0, 1.0, 0.845 * b.k)), V((0, -1, 0)))[0]
    c = V((0, hit.y + 0.030, hit.z))
    rnd = random.Random(3)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=0.050 * b.k)
    for v in bm.verts:
        v.co = v.co * (1 + rnd.uniform(-0.055, 0.075)) + c
    me = bpy.data.meshes.new("Pompom")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(white)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("Pompom", me)
    bpy.context.scene.collection.objects.link(ob)


# ====================================================================
# 組み立て
# ====================================================================
# {
#   "責務": {"make_body": "水色の子の素体と顔を作る"},
#   "処理": ["Body グループに素体と頭を作る"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def make_body():
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="Blue")
        face = mb.face_texture("BlueFace", iris=(80, 180, 232), iris_top=(28, 56, 140),
                               brow=(104, 150, 196), mouth="smile", highlight=None,
                               blush=0.75, eye_scale=0.98)
        head = mb.Head(b, face)
    return b, head


# {
#   "責務": {"make_hair": "水色の髪を作り輪郭線を設定して服の外へ出す"},
#   "処理": ["髪のマテリアルと髪を作る", "線の色を入れる", "服に埋まる頂点を押し出す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "clothes": "髪がよける服"},
#   "戻り値": []
# }
def make_hair(b, head, clothes):
    h = b.head_h
    hair = mb.toon("Hair", (170, 218, 250), (122, 172, 232), edge=0.08,
                   band=(b.chin_z + 0.862 * h, 0.0028, (220, 243, 255)))
    hair2 = mb.toon("HairLong", (170, 218, 250), (122, 172, 232), edge=0.08)
    hair3 = mb.toon("HairTip", (196, 232, 252), (146, 196, 240), edge=0.08)
    with mb.group("Hair") as hc:
        hairdo(b, head, hair, hair2, hair3)
    gc.set_line(hc, (70, 108, 170), 0.0010)
    gc.push_out([o for o in hc.objects if o.name.startswith("Strand")], clothes,
                margin=0.010, z_max=1.19 * b.k)


# {
#   "責務": {"make_accessories": "ウサ耳・リボン・ぬいぐるみ・しっぽを作る"},
#   "処理": ["それぞれのグループに順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "m": "名前→マテリアルの辞書", "clothes": "しっぽの位置を合わせる服"},
#   "戻り値": []
# }
def make_accessories(b, head, m, clothes):
    black = mb.toon("AccBlack", (58, 50, 70), (34, 28, 46), edge=0.3)
    with mb.group("Ears"):
        bunny_ears(b, head, black, mb.toon("EarInner", (104, 80, 112), (80, 60, 92)))
    with mb.group("Ribbons"):
        tail_ribbons(b, mb.toon("Pink", (255, 120, 170), (222, 82, 138)), black)
    with mb.group("Plush"):
        plush(b)
    with mb.group("Pompom"):
        pompom(b, clothes, m["white"])


# {
#   "責務": {"make": "水色の女の子を組み立てる"},
#   "処理": ["シーン初期化", "素体と衣装を作る", "髪と小物を作る", "輪郭線を付ける"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def make():
    gc.reset()
    m = materials()
    b, head = make_body()
    col = mb.wear(b, "blue_dress")
    body_clothes = [o for o in col.objects
                    if o.name.split(".")[0] in ("Bodice", "Yoke", "Belt", "Skirt", "Collar")]
    make_hair(b, head, body_clothes)
    make_accessories(b, head, m, body_clothes)
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    gc.run("girl_blue", OUT, make,
           ("Bodice", "Yoke", "Skirt", "Sock", "Sleeve", "Belt", "Lining"), "blue_dress",
           bg=(226, 240, 250))
