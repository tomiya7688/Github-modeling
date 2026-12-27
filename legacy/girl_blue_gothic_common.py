"""girl_blue.py / girl_gothic.py で共有する部品と実行処理 (mmd_base は変更しない)。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb

V = Vector
TAU = math.tau
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# {
#   "責務": {"opt": "「--」以降の引数からオプションの値を取る"},
#   "処理": ["名前があれば次の値を返す"],
#   "引数": {"name": "オプション名", "default": "無いときの値"},
#   "戻り値": {"value": "オプションの値"}
# }
def opt(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


ONLY = opt("--only").split(",") if opt("--only") else None
SCALE = float(opt("--scale", 1.0))          # 下見用: 画像の縮小率
SAMPLES = int(opt("--samples", 24))
THREADS = int(opt("--threads", 2))


# {
#   "責務": {"reset": "シーンを初期化する"},
#   "処理": ["コマンド引数のサンプル数とスレッド数で mb.reset する"],
#   "引数": {},
#   "戻り値": []
# }
def reset():
    mb.reset(samples=SAMPLES, threads=THREADS)


# ---- 表面・筒 ----------------------------------------------------------
# {
#   "責務": {"bvh": "オブジェクト群の面の探索木を作る"},
#   "処理": ["頂点と面を集めて BVH にする"],
#   "引数": {"objects": "対象オブジェクトの一覧"},
#   "戻り値": {"tree": "BVHTree"}
# }
def bvh(objects):
    return BVHTree.FromPolygons(*mb._mesh_data(objects))


# {
#   "責務": {"on_surface": "点に最も近い面の点を外へ浮かせて返す"},
#   "処理": ["最近点と法線を探す", "法線方向へずらす"],
#   "引数": {"tree": "面の探索木", "p": "基準にする位置", "off": "肌や服の面からの浮き"},
#   "戻り値": {"q": "浮かせた点"}
# }
def on_surface(tree, p, off):
    loc, nr, _, _ = tree.find_nearest(V(p))
    return loc + nr * off


# {
#   "責務": {"outer_distance": "軸から見ていちばん外側の面までの距離を返す"},
#   "処理": ["軸からの光線を当たらなくなるまで進める"],
#   "引数": {"tree": "面の探索木", "axis": "光線の始点 (体の中心軸上)", "d": "外向きの単位ベクトル"},
#   "戻り値": {"far": "距離 (面が無ければ 0)"}
# }
def outer_distance(tree, axis, d):
    origin, far = axis, 0.0
    for _ in range(10):
        hit = tree.ray_cast(origin, d, 0.8)
        if hit[0] is None:
            break
        far = (hit[0] - axis).length
        origin = hit[0] + d * 1e-5
    return far


# {
#   "責務": {"push_out": "髪などの頂点が胴まわりの服より内側にあれば外側へ押し出す"},
#   "処理": ["服の探索木を作る", "頂点ごとに服の外側の距離を調べて押し出す"],
#   "引数": {"objects": "押し出す対象", "garments": "服のオブジェクト", "margin": "服から離す距離", "z_max": "この高さより上は触らない"},
#   "戻り値": []
# }
def push_out(objects, garments, margin=0.008, z_max=None):
    tree = bvh(garments)
    for ob in objects:
        for v in ob.data.vertices:
            p = v.co
            if z_max is not None and p.z > z_max:
                continue
            axis = V((0, 0, p.z))
            d = p - axis
            r = d.length
            if r < 1e-5:
                continue
            d /= r
            far = outer_distance(tree, axis, d)
            if far and r < far + margin:
                v.co = axis + d * (far + margin + 0.08 * max(r - far + 0.02, 0))
        ob.data.update()


# {
#   "責務": {"arm_ring": "腕の軸まわりの輪を作る"},
#   "処理": ["腕の位置と向きを得る", "軸に垂直な円を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "side": "左右 (-1: キャラの右, 1: 左)", "t": "腕の位置 (0: 肩)", "rad": "半径", "segs": "周方向の分割数"},
#   "戻り値": {"ring": "頂点の輪", "p": "中心", "d": "腕の向き"}
# }
def arm_ring(b, side, t, rad, segs=64):
    p, d = b.arm_point(side, t)
    a = d.orthogonal().normalized()
    c = d.cross(a)
    return [p + (a * math.cos(TAU * k / segs) + c * math.sin(TAU * k / segs)) * rad
            for k in range(segs)], p, d


# {
#   "責務": {"sleeve": "素体の腕と同じ曲線に沿う袖を作る"},
#   "処理": ["腕の曲線上に筒を通し厚みを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "name": "オブジェクト名", "side": "左右 (-1: キャラの右, 1: 左)", "ts": "腕の位置の一覧", "offs": "肌からの浮き (m) の一覧", "mat": "使うマテリアル", "thick": "布の厚み"},
#   "戻り値": {"ob": "袖のオブジェクト"}
# }
def sleeve(b, name, side, ts, offs, mat, thick=0.0018):
    pts = [b.arm_point(side, t)[0] for t in ts]
    ob = mb.tube(name, pts, [b.arm_radius(t) + o for t, o in zip(ts, offs)], mat,
                 segs=32, n=60, cap=False)
    return mb.apply_solidify(ob, thick)


# {
#   "責務": {"puff": "ふくらんだパフスリーブを作る"},
#   "処理": ["腕の輪をふくらみとギャザーで広げる", "面を張って厚みを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "name": "オブジェクト名", "side": "左右 (-1: キャラの右, 1: 左)", "t0": "始点の腕の位置", "t1": "終点の腕の位置", "mat": "使うマテリアル", "swell": "ふくらみ", "base": "肌からの浮き", "pleat": "ギャザーの深さ"},
#   "戻り値": {"ob": "袖のオブジェクト"}
# }
def puff(b, name, side, t0, t1, mat, swell, base=0.006, pleat=0.05):
    rings = []
    for i in range(24):
        f = i / 23
        t = t0 + (t1 - t0) * f
        ring, p, d = arm_ring(b, side, t, 1.0, 72)
        rad = b.arm_radius(t) + base + swell * math.sin(math.pi * (0.07 + 0.88 * f)) ** 0.8
        rings.append([p + (v - p) * (rad * (1 + pleat * math.sin(math.pi * f)
                                            * math.sin(12 * TAU * k / 72)))
                      for k, v in enumerate(ring)])
    return mb.apply_solidify(mb.loft(name, rings, mat, cap=False), 0.0018)


# {
#   "責務": {"cuff_frill": "袖口のフリルを作る"},
#   "処理": ["腕まわりの輪を作る", "輪から腕の向きへ垂らす"],
#   "引数": {"b": "素体 (mmd_base.Body)", "side": "左右 (-1: キャラの右, 1: 左)", "t": "腕の位置", "off": "腕からの浮き", "sign": "垂らす向き", "mat": "使うマテリアル", "length": "長さ", "waves": "波の数"},
#   "戻り値": {"frill": "フリルのオブジェクト"}
# }
def cuff_frill(b, side, t, off, sign, mat, length, waves):
    ring, p, d = arm_ring(b, side, t, b.arm_radius(t) + off, 48)
    down = [((v - p).normalized() * 0.55 + d * sign).normalized() for v in ring]
    return mb.frill(ring, down, mat, length=length, waves=waves, amp=0.004, closed=True,
                    normal=[(v - p).normalized() for v in ring])


# {
#   "責務": {"drop_front": "指定より前にある面を消す"},
#   "処理": ["skin_layer が胸の前の手まで切り出すのでその面を取り除く"],
#   "引数": {"ob": "対象オブジェクト", "y_min": "この値より前 (y が小さい) の面を消す"},
#   "戻り値": {"ob": "同じオブジェクト"}
# }
def drop_front(ob, y_min):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES",
                     geom=[f for f in bm.faces if f.calc_center_median().y < y_min])
    bm.to_mesh(ob.data)
    bm.free()
    return ob


# ---- スカート ----------------------------------------------------------
# {
#   "責務": {"skirt_ring": "スカートの1段ぶんの輪を作る"},
#   "処理": ["周上の各点にひだの凹凸を掛ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "rx": "横半径", "ry": "前後の半径 [前, 後ろ]", "z": "段の高さ", "t": "段の位置 (0: 腰, 1: 裾)", "segs": "周方向の分割数", "pleat": "ひだの深さ", "folds": "ひだの数"},
#   "戻り値": {"ring": "頂点の輪"}
# }
def skirt_ring(b, rx, ry, z, t, segs, pleat, folds):
    ring = []
    for k in range(segs):
        a = TAU * k / segs
        s, c = math.sin(a), math.cos(a)
        d = ry[0] if c > 0 else ry[1]
        fold = 1 + pleat * t ** 1.1 * max(math.sin(folds * a)
                                          + 0.35 * math.sin(2 * folds * a + 1.3), -0.3)
        ring.append(b.p(rx * s * fold, -d * c * fold, z))
    return ring


# {
#   "責務": {"skirt_rings": "腰から広がる裾の輪を段ごとに作る (胴と脚の外側になるように広げる)"},
#   "処理": ["腰の断面と裾の半径を求める", "段ごとに体の輪郭がはみ出すぶんだけ広げる", "skirt_ring で輪を作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "z0": "上端の高さ", "z1": "下端の高さ", "r_end": "裾の半径", "off": "肌や服の面からの浮き", "pleat": "ひだの深さ", "folds": "ひだの数", "segs": "周方向の分割数", "rows": "段数", "power": "広がり方の指数"},
#   "戻り値": {"rings": "上から下への輪の一覧"}
# }
def skirt_rings(b, z0, z1, r_end, off, pleat, folds=16, segs=192, rows=30, power=0.85):
    w, f, bk = b.section(z0)
    r_end = r_end * (0.4 + 0.6 * max(b.params.hips, b.params.waist))
    rings, need = [], 1.0
    for i in range(rows):
        t = i / (rows - 1)
        g = t ** power
        z = z0 + (z1 - z0) * t
        rx = (w + off) + (r_end - w - off) * g
        ry = [d + off + (r_end * 0.86 - d - off) * g for d in (f, bk)]
        # 体の輪郭が楕円からはみ出すぶんを広げる (段が下がっても急には狭めない)
        out = max([math.hypot(x / rx, y / ry[y > 0]) for x, y in b.body_ring(z, off)] or [0])
        need = max(need * 0.98 ** (23 / (rows - 1)), out)
        rx, ry = rx * need, [v * need for v in ry]
        rings.append(skirt_ring(b, rx, ry, z, t, segs, pleat, folds))
    return rings


# {
#   "責務": {"skirt_shade": "ひだの谷を影色に塗る"},
#   "処理": ["影色のマテリアルを追加する", "面ごとに谷かどうかで番号を決める"],
#   "引数": {"ob": "rings から作った loft", "rings": "裾の段ごとの頂点の輪", "mat": "影色のマテリアル", "folds": "ひだの数", "start": "塗り始める段の割合"},
#   "戻り値": []
# }
def skirt_shade(ob, rings, mat, folds, start=0.2):
    ob.data.materials.append(mat)
    n = len(rings[0])
    for i, poly in enumerate(ob.data.polygons):
        row, k = divmod(i, n)
        a = TAU * (k + 0.5) / n
        t = row / len(rings)
        poly.material_index = int(t > start and math.sin(folds * a) < -1.02 + 0.5 * t)


# {
#   "責務": {"hem": "裾の下端にフリルを付ける"},
#   "処理": ["下端の下向きと外向きを求める", "フリルを作る"],
#   "引数": {"rings": "裾の段ごとの頂点の輪", "length": "長さ", "amp": "波の振れ幅", "waves": "波の数", "mat": "使うマテリアル", "thick": "フリルの厚み"},
#   "戻り値": {"frill": "フリルのオブジェクト"}
# }
def hem(rings, length, amp, waves, mat, thick=0.002):
    edge = rings[-1]
    down = [(edge[i] - rings[-3][i]).normalized() for i in range(len(edge))]
    rad = [V((p.x, p.y, 0)).normalized() for p in edge]
    return mb.frill(edge, down, mat, length=length, waves=waves, amp=amp, closed=True,
                    normal=rad, thick=thick)


# ---- 形 ----------------------------------------------------------------
# {
#   "責務": {"ellipsoid": "楕円体を作る"},
#   "処理": ["緯度ごとの輪を作って面を張る"],
#   "引数": {"name": "オブジェクト名", "center": "中心", "radii": "(x, y, z) の半径", "mat": "使うマテリアル", "segs": "経度の分割数", "rows": "緯度の分割数"},
#   "戻り値": {"ob": "楕円体のオブジェクト"}
# }
def ellipsoid(name, center, radii, mat, segs=32, rows=20):
    c = V(center)
    rings = []
    for i in range(rows):
        ph = -math.pi / 2 + math.pi * (i + 0.5) / rows
        ring = []
        for k in range(segs):
            th = TAU * k / segs
            ring.append(c + V((radii[0] * math.cos(ph) * math.sin(th),
                               -radii[1] * math.cos(ph) * math.cos(th),
                               radii[2] * math.sin(ph))))
        rings.append(ring)
    return mb.loft(name, rings, mat)


# {
#   "責務": {"shoe_upper": "靴の甲 (本体) を作る"},
#   "処理": ["かかとから爪先へ丸い筒を通す"],
#   "引数": {"P": "(dx, y, z) を足の位置に変換する関数", "k": "靴の拡大率", "shoe": "靴のマテリアル"},
#   "戻り値": []
# }
def shoe_upper(P, k, shoe):
    pts = [P(0, y, z) for y, z in ((0.048, 0.034), (0.018, 0.040), (-0.035, 0.034),
                                   (-0.085, 0.026), (-0.108, 0.022))]
    mb.tube("Shoe", pts, [v * k for v in (0.023, 0.033, 0.035, 0.034, 0.014)], shoe,
            rb=[v * k for v in (0.023, 0.030, 0.029, 0.024, 0.012)], segs=28, n=30,
            round_ends=True)


# {
#   "責務": {"shoe_sole": "靴底を作る"},
#   "処理": ["足裏に沿って平たい筒を通す"],
#   "引数": {"P": "(dx, y, z) を足の位置に変換する関数", "k": "靴の拡大率", "sole": "靴底のマテリアル"},
#   "戻り値": []
# }
def shoe_sole(P, k, sole):
    spts = [P(0, y, 0.010) for y in (0.052, 0.018, -0.035, -0.085, -0.110)]
    mb.tube("Sole", spts, [v * k for v in (0.023, 0.035, 0.037, 0.035, 0.015)], sole,
            rb=0.010 * k, segs=24, n=30)


# {
#   "責務": {"shoe_strap": "靴の甲ベルトを作る"},
#   "処理": ["甲の上を渡る半円の帯を作る"],
#   "引数": {"P": "(dx, y, z) を足の位置に変換する関数", "F": "足の大きさの倍率", "shoe": "靴のマテリアル"},
#   "戻り値": []
# }
def shoe_strap(P, F, shoe):
    st = [P(0.030 * math.cos(a), -0.008, 0.043 + 0.032 * math.sin(a))
          for a in (math.pi * i / 10 for i in range(11))]
    mb.tube("ShoeStrap", st, 0.0075 * F, shoe, rb=0.0026, up=(0, 1, 0), segs=10, n=24)


# {
#   "責務": {"shoes": "左右の靴を作る"},
#   "処理": ["片足ずつ甲・靴底・ベルトを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "shoe": "靴のマテリアル", "sole": "靴底のマテリアル", "strap": "甲ベルトを付けるか"},
#   "戻り値": []
# }
def shoes(b, shoe, sole, strap=True):
    F = b.params.foot
    k = b.k * F
    for side in (-1, 1):
        x = side * b.leg_x
        P = lambda dx, y, z: b.p(x + dx * F, 0.012 + (y - 0.012) * F, z * F)
        shoe_upper(P, k, shoe)
        shoe_sole(P, k, sole)
        if strap:
            shoe_strap(P, F, shoe)


# {
#   "責務": {"set_line": "コレクション内の全オブジェクトに輪郭線の色と太さを設定する"},
#   "処理": ["各オブジェクトの属性に書き込む"],
#   "引数": {"col": "対象コレクション", "color": "線の色", "width": "線の太さ (None なら変えない)"},
#   "戻り値": []
# }
def set_line(col, color, width=None):
    for ob in col.objects:
        ob["line_color"] = color
        if width is not None:
            ob["line"] = width


# ---- 検査 --------------------------------------------------------------
# {
#   "責務": {"near_arm": "頂点が腕か手の近くにあるかを返す"},
#   "処理": ["手の中心からの距離を調べる", "腕の線分からの距離を調べる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "v": "頂点の座標", "hand": "手の中心の一覧", "bones": "腕の線分の一覧"},
#   "戻り値": {"near": "腕か手なら True"}
# }
def near_arm(b, v, hand, bones):
    if any((v - h).length < 0.085 * b.k for h in hand):
        return True
    for a, c in bones:
        d = c - a
        t = max(0, min(1, (v - a).dot(d) / d.length_squared))
        if (v - a - d * t).length < 0.034 * b.k:
            return True
    return False


# {
#   "責務": {"body_without_arms": "腕と手を除いた素体の仮オブジェクトを作る"},
#   "処理": ["腕の線分と手の位置を求める", "腕以外の頂点と面でメッシュを作りシーンに置く"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": {"ob": "仮オブジェクト"}
# }
def body_without_arms(b):
    verts, polys = mb._mesh_data([b.obj])
    bones = [(b.arm_point(s, t)[0], b.arm_point(s, t + 0.1)[0]) for s in (-1, 1)
             for t in (i / 10 for i in range(1, 20))]
    hand = [b.hand_frame(s)[0] + b.hand_frame(s)[1] * 0.05 * b.k for s in (-1, 1)]
    tmp = bpy.data.meshes.new("_noarm")
    idx, keep = {}, []
    for i, v in enumerate(verts):
        if not near_arm(b, v, hand, bones):
            idx[i] = len(keep)
            keep.append(tuple(v))
    tmp.from_pydata(keep, [], [[idx[i] for i in p] for p in polys if all(i in idx for i in p)])
    ob = bpy.data.objects.new("_noarm", tmp)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# {
#   "責務": {"poke_without_arms": "腕を除いて服の突き抜けを数え直す (胴の前の腕や手を数えないため)"},
#   "処理": ["腕なしの仮素体を作る", "突き抜けを調べる", "仮素体を消す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "garments": "調べる服", "tol": "許容する距離"},
#   "戻り値": {"result": "poke と covered の数"}
# }
def poke_without_arms(b, garments, tol=0.0015):
    ob = body_without_arms(b)
    proxy = type("B", (), {"obj": ob, "k": b.k, "leg": b.leg, "params": b.params,
                           "section": b.section})()
    r = mb.penetration(proxy, garments, tol)
    bpy.data.objects.remove(ob)
    return {"poke": r["poke"], "covered": r["covered"]}


# ---- 実行 --------------------------------------------------------------
# {
#   "責務": {"scaled": "縮小率を掛けた画像サイズを返す"},
#   "処理": ["幅と高さに SCALE を掛ける"],
#   "引数": {"w": "幅", "h": "高さ"},
#   "戻り値": {"size": "(幅, 高さ)"}
# }
def scaled(w, h):
    return (int(w * SCALE), int(h * SCALE))


# {
#   "責務": {"run_shots": "全身と顔の画像を撮影する"},
#   "処理": ["指定された視点だけ撮る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "out": "出力フォルダ", "bg": "背景色", "face_view": "顔の撮影角度", "face_z": "顔の注視点の高さのずれ"},
#   "戻り値": []
# }
def run_shots(b, head, out, bg, face_view, face_z):
    want = lambda n: ONLY is None or n in ONLY
    for name, view in (("front", "front"), ("angle", 32), ("side", "side"), ("back", "back")):
        if (ONLY is None and name != "side") or (ONLY and name in ONLY):
            mb.shoot(os.path.join(out, name + ".png"), view, scaled(900, 1350), bg=bg)
    if want("face"):
        mb.shoot(os.path.join(out, "face.png"), face_view, scaled(1000, 1000),
                 target=head.center + V((0, 0, face_z)), frame=0.45 * b.hk, bg=bg)


# {
#   "責務": {"run_checks": "穴と突き抜けを検査して表示する"},
#   "処理": ["服を集める", "検査結果を出力する"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "prefix": "表示の先頭文字", "garment_names": "調べる服の名前", "outfit": "衣装名"},
#   "戻り値": []
# }
def run_checks(b, head, prefix, garment_names, outfit):
    col = bpy.data.collections["Outfit_" + outfit]
    g = [o for o in col.objects if o.name.split(".")[0] in garment_names]
    print(prefix, "non-manifold body/head:", mb.check([b.obj, head.obj]))
    print(prefix, "non-manifold all:", mb.check())
    print(prefix, "penetration:", mb.penetration(b, g))
    print(prefix, "poke (arms excluded):", poke_without_arms(b, g))


# {
#   "責務": {"run_export": "GLB と blend を書き出す"},
#   "処理": ["GLB を出力する", "線の表示を止めて画像を同梱し blend を保存する"],
#   "引数": {"out": "出力フォルダ", "prefix": "ファイル名"},
#   "戻り値": []
# }
def run_export(out, prefix):
    mb.export_glb(os.path.join(out, prefix + ".glb"))
    for ob in bpy.context.scene.collection.all_objects:
        if "Outline" in ob.modifiers:
            ob.modifiers["Outline"].show_viewport = False
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, prefix + ".blend"), compress=True)


# {
#   "責務": {"run": "撮影・検査・書き出しをまとめて実行する"},
#   "処理": ["make で組み立てる", "撮影する", "検査する", "書き出す", "指定があれば着脱を確認する"],
#   "引数": {"prefix": "ファイル名", "out": "出力フォルダ", "make": "(body, head) を返す関数", "garment_names": "調べる服の名前", "outfit": "衣装名", "bg": "背景色", "face_view": "顔の撮影角度", "face_z": "顔の注視点の高さのずれ"},
#   "戻り値": []
# }
def run(prefix, out, make, garment_names, outfit, bg, face_view=6, face_z=-0.012):
    os.makedirs(out, exist_ok=True)
    b, head = make()
    run_shots(b, head, out, bg, face_view, face_z)
    if ONLY is None or "check" in ONLY:
        run_checks(b, head, prefix, garment_names, outfit)
    if ONLY is None or "export" in ONLY:
        run_export(out, prefix)
    if ONLY and "undress" in ONLY:                  # 着脱の確認 (下見用)
        mb.undress()
        mb.shoot(os.path.join(out, "_undress.png"), "front", scaled(600, 900), bg=bg)
        mb.wear(b, outfit)
