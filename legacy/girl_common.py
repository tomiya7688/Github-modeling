"""girl_pink.py / girl_white.py の共通部品 (素体 mmd_base は変更しない)。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb
from girl_blue_gothic_common import bvh, push_out

V = Vector
TAU = math.tau
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None


# ====================================================================
# 服の部品
# ====================================================================
# {
#   "責務": {"skirt_ring": "スカートの1段ぶんの輪を作る"},
#   "処理": ["周上の各点でひだの凹凸を掛ける", "なびきのずれと裾の上下の波を足す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "rx": "横半径", "ry": "前後の半径 [前, 後ろ]", "z": "段の高さ", "t": "段の位置 (0: 腰, 1: 裾)", "segs": "周方向の分割数", "pleat": "ひだの深さ", "folds": "ひだの数", "sway": "裾をなびかせるずれ (x, y)"},
#   "戻り値": {"ring": "頂点の輪"}
# }
def skirt_ring(b, rx, ry, z, t, segs, pleat, folds, sway):
    ring = []
    for k in range(segs):
        a = TAU * k / segs
        s, c = math.sin(a), math.cos(a)
        d = ry[0] if c > 0 else ry[1]
        fold = 1 + pleat * t ** 0.9 * max(math.sin(folds * a)
                                          + 0.35 * math.sin(folds * 2 * a + 1.3), -0.4)
        ring.append(b.p(rx * s * fold + sway[0] * t * t, -d * c * fold + sway[1] * t * t,
                        z + 0.006 * t ** 2 * math.sin(folds * a + 1.6)))
    return ring


# {
#   "責務": {"skirt_rings": "腰から広がる裾の輪を段ごとに作る (胴と脚の外側になるように広げる)"},
#   "処理": ["腰の断面と裾の半径を求める", "段ごとに体の輪郭がはみ出すぶんだけ広げる", "skirt_ring で輪を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "z0": "上端の高さ", "z1": "下端の高さ", "r_end": "裾の半径", "off": "肌や服の面からの浮き", "pleat": "ひだの深さ", "segs": "周方向の分割数", "rows": "段数", "power": "広がり方の指数", "folds": "ひだの数", "sway": "裾をなびかせるずれ (基準単位の x, y)"},
#   "戻り値": {"rings": "上から下への輪の一覧"}
# }
def skirt_rings(b, z0, z1, r_end, off, pleat, segs=192, rows=28, power=0.8, folds=16,
                sway=(0.0, 0.0)):
    w, f, bk = b.section(z0)
    r_end = r_end * (0.4 + 0.6 * max(b.params.hips, b.params.waist))
    rings, need = [], 1.0
    for i in range(rows):
        t = i / (rows - 1)
        g = t ** power
        z = z0 + (z1 - z0) * t
        rx = (w + off) + (r_end - w - off) * g
        ry = [d + off + (r_end * 0.84 - d - off) * g for d in (f, bk)]
        # 体の輪郭が楕円からはみ出すぶんを広げる (段が下がっても急には狭めない)
        out = max(math.hypot(x / rx, y / ry[y > 0]) for x, y in b.body_ring(z, off))
        need = max(need * 0.98 ** (23 / (rows - 1)), out)
        rx, ry = rx * need, [v * need for v in ry]
        rings.append(skirt_ring(b, rx, ry, z, t, segs, pleat, folds, sway))
    return rings


# {
#   "責務": {"hem_frill": "裾の下端にフリルを付ける"},
#   "処理": ["下端の下向きと外向きを求める", "フリルを作る"],
#   "引数": {"rings": "裾の段ごとの頂点の輪", "length": "長さ", "amp": "波の振れ幅", "waves": "波の数", "mat": "フリルのマテリアル", "name": "オブジェクト名"},
#   "戻り値": {"frill": "フリルのオブジェクト"}
# }
def hem_frill(rings, length, amp, waves, mat, name="HemFrill"):
    edge = rings[-1]
    down = [(edge[i] - rings[-3][i]).normalized() for i in range(len(edge))]
    rad = [V((p.x, p.y, 0)).normalized() for p in edge]
    return mb.frill(edge, down, mat, length=length, waves=waves, amp=amp, closed=True,
                    normal=rad, name=name)


# {
#   "責務": {"paint_folds": "ひだの谷に影色を塗る"},
#   "処理": ["影色のマテリアルを追加する", "谷にあたる面の番号を差し替える"],
#   "引数": {"ob": "rings から作った loft", "rings": "裾の段ごとの頂点の輪", "mat": "影色のマテリアル", "folds": "ひだの数", "th": "谷と判定するしきい値"},
#   "戻り値": []
# }
def paint_folds(ob, rings, mat, folds, th=-0.72):
    ob.data.materials.append(mat)
    idx = len(ob.data.materials) - 1
    n, rows = len(rings[0]), len(rings)
    for i, poly in enumerate(ob.data.polygons[:(rows - 1) * n]):
        row, k = divmod(i, n)
        a = TAU * (k + 0.5) / n
        # 上の方には塗らず、下へ行くほど影を細くする
        if row >= rows * 0.18 and math.sin(folds * a) < th + 0.4 * row / rows - 0.25:
            poly.material_index = idx


# {
#   "責務": {"band_loft": "胴に沿う帯状の布を作る"},
#   "処理": ["高さを等分する", "胴の輪をつないで厚みを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "name": "オブジェクト名", "z0": "下端の高さ", "z1": "上端の高さ", "off": "肌や服の面からの浮き", "mat": "使うマテリアル", "thick": "布の厚み", "rows": "段数", "segs": "周方向の分割数"},
#   "戻り値": {"ob": "帯のオブジェクト"}
# }
def band_loft(b, name, z0, z1, off, mat, thick=0.0025, rows=12, segs=96):
    zs = [z0 + (z1 - z0) * i / (rows - 1) for i in range(rows)]
    ob = mb.loft(name, [b.torso_ring(z, off, segs) for z in zs], mat, cap=False)
    mb.apply_solidify(ob, thick)
    return ob


# {
#   "責務": {"arm_ring": "腕の軸まわりの輪を作る"},
#   "処理": ["腕の位置と向きを得る", "軸に垂直な円を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "side": "左右 (-1: キャラの右, 1: 左)", "t": "腕の位置 (0: 肩)", "rad": "半径", "segs": "周方向の分割数"},
#   "戻り値": {"ring": "頂点の輪", "p": "中心", "d": "腕の向き"}
# }
def arm_ring(b, side, t, rad, segs=48):
    p, d = b.arm_point(side, t)
    a = d.orthogonal().normalized()
    c = d.cross(a)
    return [p + (a * math.cos(TAU * k / segs) + c * math.sin(TAU * k / segs)) * rad
            for k in range(segs)], p, d


# {
#   "責務": {"ripple_sleeve": "袖口側に縦じわを付ける"},
#   "処理": ["袖の輪ごとに中心を求める", "袖口に近いほど半径を波打たせる"],
#   "引数": {"ob": "袖のオブジェクト", "ripple": "しわの深さ"},
#   "戻り値": []
# }
def ripple_sleeve(ob, ripple):
    me = ob.data
    n = 36
    for i in range(64):
        ring = [me.vertices[i * n + k] for k in range(n)]
        c = sum((v.co for v in ring), V()) / n
        f = i / 63
        for k, v in enumerate(ring):
            v.co = c + (v.co - c) * (1 + ripple * max(f - 0.4, 0) * math.sin(9 * TAU * k / n))


# {
#   "責務": {"sleeve": "腕に沿う両端の開いた袖を作る"},
#   "処理": ["腕の曲線上の点と半径を求める", "筒を作る", "必要ならしわを付けて厚みを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "side": "左右 (-1: キャラの右, 1: 左)", "spec": "(腕の位置, 素の腕からの余り) の一覧", "mat": "使うマテリアル", "name": "オブジェクト名", "ripple": "袖口側のしわの深さ"},
#   "戻り値": {"ob": "袖のオブジェクト"}
# }
def sleeve(b, side, spec, mat, name="Sleeve", ripple=0.0):
    pts = [b.arm_point(side, t)[0] for t, _ in spec]
    rad = [b.arm_radius(t) + e * b.k for t, e in spec]
    ob = mb.tube(name, pts, rad, mat, segs=36, n=64, cap=False)
    if ripple:
        ripple_sleeve(ob, ripple)
    mb.apply_solidify(ob, 0.002)
    return ob


# {
#   "責務": {"cuff_frill": "袖口のフリルを作る"},
#   "処理": ["腕まわりの輪を作る", "輪から腕の向きへ垂らす"],
#   "引数": {"b": "素体 (mmd_base.Body)", "side": "左右 (-1: キャラの右, 1: 左)", "t": "腕の位置", "extra": "腕からの余り", "mat": "使うマテリアル", "length": "長さ", "waves": "波の数", "direction": "垂らす向き (1: 手先, -1: 肩)"},
#   "戻り値": {"frill": "フリルのオブジェクト"}
# }
def cuff_frill(b, side, t, extra, mat, length=0.026, waves=13, direction=1.0):
    r, p, d = arm_ring(b, side, t, b.arm_radius(t) + extra * b.k)
    down = [((v - p).normalized() * 0.45 + d * direction).normalized() for v in r]
    return mb.frill(r, down, mat, length=length, waves=waves, amp=0.0055, closed=True,
                    normal=[(v - p).normalized() for v in r], name="CuffFrill")


# {
#   "責務": {"shoe_upper": "靴の甲 (本体) を作る"},
#   "処理": ["かかとから爪先へ丸い筒を通す"],
#   "引数": {"P": "(y, z) を足の位置に変換する関数", "k": "靴の拡大率", "mat": "靴のマテリアル"},
#   "戻り値": []
# }
def shoe_upper(P, k, mat):
    # かかとは素体の足 (後端 y≈0.06) を包むように後ろまで伸ばして丸める
    mb.tube("Shoe", [P(y, z) for y, z in ((0.058, 0.034), (0.022, 0.040), (-0.035, 0.033),
                                          (-0.085, 0.025), (-0.108, 0.022))],
            [v * k for v in (0.024, 0.033, 0.035, 0.033, 0.014)], mat,
            rb=[v * k for v in (0.027, 0.031, 0.029, 0.023, 0.012)], segs=28, n=30,
            round_ends=True)


# {
#   "責務": {"shoe_sole": "靴底を作る"},
#   "処理": ["足裏に沿って平たい筒を通す"],
#   "引数": {"P": "(y, z) を足の位置に変換する関数", "k": "靴の拡大率", "sole": "靴底のマテリアル"},
#   "戻り値": []
# }
def shoe_sole(P, k, sole):
    mb.tube("Sole", [P(y, 0.010) for y in (0.064, 0.022, -0.035, -0.085, -0.108)],
            [v * k for v in (0.022, 0.035, 0.037, 0.035, 0.014)], sole, rb=0.010 * k,
            segs=24, n=30)


# {
#   "責務": {"shoe_strap": "靴の甲ベルトを作る"},
#   "処理": ["甲の上を渡る半円の帯を作る"],
#   "引数": {"P": "(y, z) を足の位置に変換する関数", "k": "靴の拡大率", "F": "足の大きさの倍率", "mat": "靴のマテリアル"},
#   "戻り値": []
# }
def shoe_strap(P, k, F, mat):
    strap = [P(-0.006 + 0.0 * a, 0.043) + V((0.029 * k * math.cos(a), 0, 0.031 * k * math.sin(a)))
             for a in (math.pi * i / 10 for i in range(11))]
    mb.tube("ShoeStrap", strap, 0.0065 * F, mat, rb=0.0025, up=(0, 1, 0), segs=10, n=24)


# {
#   "責務": {"shoes": "左右の靴を作る"},
#   "処理": ["片足ずつ甲・靴底・ベルトを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "mat": "靴のマテリアル", "sole": "靴底のマテリアル"},
#   "戻り値": []
# }
def shoes(b, mat, sole):
    F = b.params.foot
    k = b.k * F
    for side in (-1, 1):
        x = side * b.leg_x
        P = lambda y, z: b.p(x, 0.012 + (y - 0.012) * F, z * F)
        shoe_upper(P, k, mat)
        shoe_sole(P, k, sole)
        shoe_strap(P, k, F, mat)


# ====================================================================
# 髪
# ====================================================================
LOCK = [0.45, 0.85, 1.0, 0.96, 0.82, 0.55, 0.02]


# {
#   "責務": {"surf": "頭の表面の点を角度 (度) で指定して得る"},
#   "処理": ["頭の大きさに合わせて浮かせる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "u": "高さ (0: 顎, 1: 頭頂)", "deg": "正面からの角度", "off": "肌や服の面からの浮き"},
#   "戻り値": {"p": "頭の表面の点"}
# }
def surf(b, head, u, deg, off=0.016):
    return head.surface(u, math.radians(deg), off * b.hk)


# {
#   "責務": {"bangs": "前髪を作る"},
#   "処理": ["表の1行ごとに根元から毛先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mat": "使うマテリアル", "table": "(毛先の角度, 毛先の高さ, 半幅, 根元の角度) の一覧", "thick": "房の厚み"},
#   "戻り値": []
# }
def bangs(b, head, mat, table, thick=0.0055):
    S = lambda *a: surf(b, head, *a)
    for i, (deg, u, w, root) in enumerate(table):
        # 房ごとに浮きを3段に変えて重なりを出す
        lift = 0.019 + 0.0035 * (i % 3)
        mb.strand([S(0.965, root * 0.5, 0.012), S(0.87, root, lift + 0.002),
                   S(0.73, (root * 1.2 + deg) / 2.2, lift), S((u + 0.70) / 2, deg * 0.95, lift - 0.002),
                   S(u, deg + (deg - root) * 0.12, lift)],
                  w * b.hk, mat, center=head.center, thick=thick,
                  profile=[0.5, 0.9, 1.0, 0.75, 0.02], name="Bang")


# {
#   "責務": {"crown": "頭頂から後ろ・横へ流れる房を作る"},
#   "処理": ["角度ごとに頭の表面に沿う房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mat": "使うマテリアル", "width": "房の半幅"},
#   "戻り値": []
# }
def crown(b, head, mat, width=0.030):
    S = lambda *a: surf(b, head, *a)
    for i, deg in enumerate((-165, -135, -105, -75, -45, 45, 75, 105, 135, 165, 180)):
        mb.strand([S(0.975, deg * 0.2, 0.012), S(0.93, deg * 0.8, 0.017 + 0.002 * (i % 2)),
                   S(0.78, deg, 0.016), S(0.58, deg * 1.03, 0.010)], width * b.hk, mat,
                  center=head.center, thick=0.006, profile=[0.3, 0.9, 1.0, 0.02], n=18,
                  name="Crown")


# {
#   "責務": {"back_lock": "後ろ髪の房を1本作る"},
#   "処理": ["毛先の高さと前後のずれを乱数で決める", "頭から毛先まで波打つ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mats": "房に順番に使うマテリアル", "i": "層内の番号", "n": "層内の本数", "layer": "層 (0: 外, 1: 内)", "span": "広がる角度", "yoff": "層の前後ずれ", "w": "房の半幅", "ze": "毛先の基準高さ", "rng": "乱数生成器", "drift": "毛先が流れる x", "spread": "横の広がり", "wave": "波の大きさ", "puff": "ふくらみ"},
#   "戻り値": []
# }
def back_lock(b, head, mats, i, n, layer, span, yoff, w, ze, rng, drift, spread, wave, puff):
    c = head.center
    S = lambda *a: surf(b, head, *a)
    f = i / (n - 1) * 2 - 1
    deg = 180 + f * span
    sx = math.sin(math.radians(deg)) * spread
    back = 0.050 * abs(f) ** 1.5
    z_e = ze + 0.09 * abs(f) + rng.uniform(-0.07, 0.06)
    # 房を1つおきに前後へずらし、断面の向きも変えて、横から板に見えないようにする
    stagger = (-1) ** i * 0.014
    y3 = 0.108 + yoff - back + rng.uniform(-0.008, 0.008)
    pts = [S(0.94 - 0.03 * layer, deg, 0.010), S(0.66, deg, 0.022 - 0.008 * layer),
           S(0.30, deg, 0.024 - 0.008 * layer),
           b.p(sx * 0.135, y3, 1.160),
           b.p(sx * (0.160 + puff * 0.5) + drift * 0.15, y3 + 0.022 + puff + stagger, 1.020),
           b.p(sx * (0.200 + puff) + drift * 0.50, y3 + 0.030 + puff - stagger, 0.860),
           b.p(sx * 0.235 + drift + rng.uniform(-0.03, 0.03), y3 + 0.015 + 2 * stagger, z_e)]
    mb.strand(pts, (w + rng.uniform(-0.006, 0.006)) * b.hk, mats[(i + layer) % len(mats)],
              center=c, thick=0.011, profile=LOCK, n=56, wave=wave, waves=1.9,
              phase=i * 0.55 + layer, depth_wave=wave * 0.7,
              roll=0.55 * math.sin(i * 2.4 + layer), name="Back")


# {
#   "責務": {"back_hair": "腰より長い後ろ髪を外側と内側の2層で作る"},
#   "処理": ["層ごとに本数と広がりを決める", "back_lock で1本ずつ作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mats": "房に順番に使うマテリアル", "zend": "毛先の基準高さ", "drift": "毛先が流れる x (基準単位)", "spread": "横の広がり", "seed": "乱数の種", "wave": "波の大きさ", "puff": "ふくらみ"},
#   "戻り値": []
# }
def back_hair(b, head, mats, zend=0.70, drift=0.0, spread=1.0, seed=0, wave=0.022, puff=0.0):
    rng = np.random.default_rng(seed)
    for layer, (n, span, yoff, w, ze) in enumerate(((19, 108, 0.0, 0.034, zend),
                                                    (13, 85, -0.028, 0.040, zend + 0.05))):
        for i in range(n):
            back_lock(b, head, mats, i, n, layer, span, yoff, w, ze, rng, drift, spread, wave, puff)


# {
#   "責務": {"tuck_hair_tips": "裾より下まで伸びる毛先を裾の後ろ側より奥へ寄せる"},
#   "処理": ["裾の高さを求める", "裾より下の頂点を後ろへ押し出す"],
#   "引数": {"strands": "後ろ髪のオブジェクト", "skirt": "スカートのオブジェクト"},
#   "戻り値": []
# }
def tuck_hair_tips(strands, skirt):
    tree = bvh(skirt)
    hem = min((o.matrix_world @ v.co).z for o in skirt for v in o.data.vertices) + 0.012
    for ob in strands:
        for v in ob.data.vertices:
            if v.co.z < hem:
                hit = tree.ray_cast(V((v.co.x, 1.0, hem)), V((0, -1, 0)))[0]
                if hit is not None and v.co.y < hit.y + 0.008:
                    v.co.y = hit.y + 0.008
        ob.data.update()


# {
#   "責務": {"clear_skirt": "後ろ髪がスカートを突き抜けないようにする (服を着せた後に呼ぶ)"},
#   "処理": ["スカートと後ろ髪を集める", "外へ押し出す", "裾より下の毛先を奥へ寄せる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "hair": "髪のコレクション", "outfit": "衣装名"},
#   "戻り値": []
# }
def clear_skirt(b, hair, outfit):
    skirt = [o for o in bpy.data.collections["Outfit_" + outfit].objects
             if o.name.split(".")[0] == "Skirt"]
    strands = [o for o in hair.objects if o.name.split(".")[0] in ("Back", "Wind")]
    push_out(strands, skirt, margin=0.008, z_max=0.93 * b.k)
    # 脚の間から毛先が覗かないようにする
    tuck_hair_tips(strands, skirt)


# {
#   "責務": {"side_lock_front": "顔の横の手前の房を作る"},
#   "処理": ["こめかみから胸の前へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mat": "使うマテリアル", "s": "左右の符号", "ze": "毛先の高さ"},
#   "戻り値": []
# }
def side_lock_front(b, head, mat, s, ze):
    S = lambda *a: surf(b, head, *a)
    c, hk, sh = head.center, b.hk, b.params.shoulder
    front = lambda z, o: -(b.section(z)[1] + o)
    mb.strand([S(0.93, s * 40), S(0.72, s * 60, 0.024), S(0.45, s * 68, 0.024),
               S(0.18, s * 68, 0.026), b.p(s * 0.098, -0.072, 1.190),
               b.p(s * 0.112 * sh, front(1.11, 0.038), 1.110),
               b.p(s * 0.108 * sh, front(1.07, 0.040), ze)],
              0.019 * hk, mat, center=c, thick=0.006, profile=LOCK, n=48,
              wave=s * 0.008, waves=1.4, name="Side")


# {
#   "責務": {"side_lock_back": "顔の横の奥側の房を作る"},
#   "処理": ["こめかみから肩へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mat": "使うマテリアル", "s": "左右の符号", "ze": "毛先の高さ"},
#   "戻り値": []
# }
def side_lock_back(b, head, mat, s, ze):
    S = lambda *a: surf(b, head, *a)
    c, hk, sh = head.center, b.hk, b.params.shoulder
    mb.strand([S(0.90, s * 56), S(0.62, s * 76, 0.022), S(0.32, s * 76, 0.022),
               b.p(s * 0.112, -0.038, 1.215), b.p(s * 0.142 * sh, -0.040, 1.140),
               b.p(s * 0.150 * sh, -0.035, ze + 0.02)], 0.014 * hk, mat, center=c,
              thick=0.005, profile=LOCK, wave=s * 0.012, waves=1.3, name="Side")


# {
#   "責務": {"side_locks": "顔の横から胸へ下りる長い房を左右に作る"},
#   "処理": ["左右それぞれ手前と奥の房を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "mat": "使うマテリアル", "ends": "(右, 左) の毛先の高さ", "thin": "奥の房のマテリアル (無ければ mat)"},
#   "戻り値": []
# }
def side_locks(b, head, mat, ends=(1.02, 1.02), thin=None):
    for s, ze in zip((-1, 1), ends):
        side_lock_front(b, head, mat, s, ze)
        side_lock_back(b, head, thin or mat, s, ze)


# ====================================================================
# 仕上げ
# ====================================================================
# {
#   "責務": {"finish_shots": "全身と顔の画像を撮影する"},
#   "処理": ["指定された視点だけ撮る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部", "outdir": "出力フォルダ", "bg": "背景色", "angle": "斜め視点の角度", "face_view": "顔の撮影角度"},
#   "戻り値": []
# }
def finish_shots(b, head, outdir, bg, angle, face_view):
    want = lambda n: ONLY is None or n in ONLY
    for name, view in (("front", "front"), ("angle", angle), ("back", "back")):
        if want(name):
            mb.shoot(os.path.join(outdir, name + ".png"), view, (900, 1350), bg=bg)
    if want("side"):
        mb.shoot(os.path.join(outdir, "side.png"), "side", (900, 1350), bg=bg)
    if want("face"):
        mb.shoot(os.path.join(outdir, "face.png"), face_view, (1000, 1000),
                 target=head.center + V((0, 0, -0.018)), frame=0.47 * b.hk, bg=bg)


# {
#   "責務": {"finish_checks": "穴・突き抜け・大きさを検査して表示する"},
#   "処理": ["服を集める", "検査結果を出力する"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "outfit": "衣装名", "check_names": "突き抜けを調べる服の名前"},
#   "戻り値": []
# }
def finish_checks(b, head, outfit, check_names):
    col = bpy.data.collections["Outfit_" + outfit]
    garments = [o for o in col.objects if o.name.split(".")[0] in check_names]
    print("CHECK non-manifold body/head:", mb.check([b.obj, head.obj]))
    print("CHECK penetration:", mb.penetration(b, garments))
    lo, hi = mb.bounds()
    print("CHECK bounds:", tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))


# {
#   "責務": {"finish_export": "GLB と blend を書き出す"},
#   "処理": ["GLB を出力する", "線の表示を止めて画像を同梱し blend を保存する"],
#   "引数": {"outdir": "出力フォルダ", "outfit": "衣装名 (ファイル名に使う)"},
#   "戻り値": []
# }
def finish_export(outdir, outfit):
    mb.export_glb(os.path.join(outdir, outfit + ".glb"))
    for ob in bpy.context.scene.collection.all_objects:
        if "Outline" in ob.modifiers:
            ob.modifiers["Outline"].show_viewport = False
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, outfit + ".blend"), compress=True)


# {
#   "責務": {"finish": "撮影・検査・書き出しをまとめて行う"},
#   "処理": ["撮影する", "--only が無ければ検査と書き出しをする"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "outdir": "出力フォルダ", "outfit": "衣装名", "bg": "背景色", "angle": "斜め視点の角度", "check_names": "突き抜けを調べる服の名前", "face_view": "顔の撮影角度"},
#   "戻り値": []
# }
def finish(b, head, outdir, outfit, bg, angle, check_names, face_view=6):
    os.makedirs(outdir, exist_ok=True)
    finish_shots(b, head, outdir, bg, angle, face_view)
    if ONLY is not None:
        return
    finish_checks(b, head, outfit, check_names)
    finish_export(outdir, outfit)


# {
#   "責務": {"paint_face": "顔テクスチャに柔らかい色の点を足す"},
#   "処理": ["画素を読み出す", "点ごとに楕円の濃度で色を混ぜて書き戻す"],
#   "引数": {"img": "顔テクスチャ画像", "spots": "(X, Z, rx, rz, color, alpha) の一覧 (頭の単位)"},
#   "戻り値": {"img": "色を足した画像"}
# }
def paint_face(img, spots):
    n = img.size[0]
    a = np.empty(n * n * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(n, n, 4)
    X = (np.arange(n) + 0.5) / n * 0.9 - 0.45
    Z = (np.arange(n) + 0.5) / n * 0.9
    X, Z = np.meshgrid(X, Z)
    for cx, cz, rx, rz, color, alpha in spots:
        d = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2)
        cov = (np.clip(1 - d, 0, 1) ** 0.6 * alpha)[..., None]
        a[..., :3] = a[..., :3] * (1 - cov) + np.array(color, np.float32) / 255 * cov
    img.pixels.foreach_set(a.ravel())
    img.pack()
    return img
