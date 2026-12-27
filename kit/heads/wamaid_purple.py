"""和風メイドの頭 (紫の超長髪・左右のお団子・交差する前髪・カチューシャ・片目ウインク)。

顔は土台の形のまま、色と表情キーで作る。設定値は wamaid_purple.json。
"""
import json
import math
import os
import random

import bpy
from mathutils import Vector

NAME = "和風メイド (紫)"


# {
#   "責務": { "config": "この頭の設定を読む" },
#   "処理": ["同じ名前の json を読み込む"],
#   "引数": {},
#   "戻り値": { "config": "設定の辞書" }
# }
def config():
    with open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", encoding="utf-8") as fh:
        return json.load(fh)


# {
#   "責務": { "style": "hair_style.Builder に渡す髪型の定義を作る" },
#   "処理": ["地肌・前髪・横髪・背中の下地と配色をまとめる", "細い遊び毛は外し、毛先を丸くする"],
#   "引数": { "cfg": "この頭の設定" },
#   "戻り値": { "style": "髪型の定義" }
# }
def style(cfg):
    import maid_hair as MH
    palette = {k: v if k == "stops" else [tuple(c) for c in v] if k == "grad" else tuple(v)
               for k, v in cfg["palette"].items()}
    bangs = [(n, x, [tuple(p) for p in pts], w, lift) for n, x, pts, w, lift in cfg["bangs"]]
    strands = [dict(st, prof=st["prof"][:2] + (cfg["tip"],)) for st in MH.FRAME + MH.SIDES if st["w"] > 0.01]
    return {"crown": MH.CROWN, "bangs": bangs, "strands": strands,
            "sheets": [dict(MH.BACK, **cfg["back_sheet"])], "palette": palette}


# {
#   "責務": { "round_prof": "毛先が丸く終わる房の太さの割合を作る" },
#   "処理": ["根元から peak まで広げる", "毛先の太さまで緩く細める", "末端だけ丸く閉じる"],
#   "引数": { "root": "根元の割合", "peak": "最も太い位置" },
#   "戻り値": { "profile": "根元からの割合を受けて幅の割合を返す関数" }
# }
def round_prof(root, peak):
    spec = config()["round_end"]

    # {
    #   "責務": { "profile": "位置に対する幅の割合を返す" },
    #   "処理": ["peak の前後で式を分ける", "末端は円弧で閉じる"],
    #   "引数": { "t": "根元からの割合" },
    #   "戻り値": { "width": "幅の割合" }
    # }
    def profile(t):
        if t < peak:
            return root + (1 - root) * math.sin(t / peak * math.pi / 2)
        width = 1 - (1 - spec["end"]) * ((t - peak) / (1 - peak)) ** 2
        rest = min(max((1 - t) / spec["cap"], 0.0), 1.0)
        return width * math.sqrt(rest * (2 - rest))

    return profile


# {
#   "責務": { "add_front_tress": "片側の肩から胸の前へ垂れる長い房を足す" },
#   "処理": ["通る点を頭からの位置にする", "長く垂れる房へ追加する"],
#   "引数": { "b": "hair_style.Builder", "spec": "房の設定" },
#   "戻り値": []
# }
def add_front_tress(b, spec):
    import hair_style as HS
    ctrl = [b.P(*p) for p in spec["pts"]]
    b.B.add(spec["name"], ctrl, spec["w"], spec["th"], lambda p, t: Vector((0.3, 1, 0.1)),
            round_prof(0.5, 0.35), 14)


# {
#   "責務": { "add_clumps": "背中を波打って流れ落ちる太い房を左右に作る" },
#   "処理": ["頭の後ろから始まる点を作る", "左側は少しずらして写す", "太い房と寄り添う房を1組で追加する"],
#   "引数": { "b": "hair_style.Builder", "spec": "w・side_w・wave・locks を持つ設定" },
#   "戻り値": []
# }
def add_clumps(b, spec):
    import hair_style as HS
    for i, pts in enumerate(spec["locks"]):
        for s, side, phase in ((1, "r", 0.0), (-1, "l", 1.7)):
            x0 = s * pts[0][0]
            root = [b.P(x0 * 0.4, b.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                    b.P(x0, b.dome_y(x0, 0.085, -1, 0.008), 0.085)]
            for k, (w, off) in enumerate(((spec["w"], 0.0), (spec["side_w"], 0.038))):
                ctrl = list(root)
                for j, (x, y, z) in enumerate(pts):
                    t = (j + 1) / len(pts)
                    # 左右で波をずらし、寄り添う房は毛先へ向かって少し離す
                    wave = spec["wave"] * math.sin(phase + t * 7 + i)
                    ctrl.append(b.P(s * (x + off * t + wave), y - 0.006 * k, z + 0.06 * k * t + (0.015 if s < 0 else 0)))
                b.B.add("clump%d%d%s" % (i, k, side), ctrl, w, w * 0.2, lambda p, t: Vector((p.x * 2, -1, 0.15)),
                        round_prof(0.45, 0.42), 14, cup=0.3)


# {
#   "責務": { "add_tails": "お団子の下から波打って下へ流れる房を左右に作る" },
#   "処理": ["点をお団子の位置からの相対で左右に写す", "太い房と寄り添う房を追加する"],
#   "引数": { "b": "hair_style.Builder", "spec": "w・fan と locks を持つ設定", "origin": "右側のお団子の中心" },
#   "戻り値": []
# }
def add_tails(b, spec, origin):
    import hair_style as HS
    for i, pts in enumerate(spec["locks"]):
        for k in range(spec["fan"]):
            w = spec["w"] * (1.0 - 0.35 * k)
            for s, side in ((1, "r"), (-1, "l")):
                ctrl = []
                for j, (x, y, z) in enumerate(pts):
                    t = j / (len(pts) - 1)
                    q = Vector((x + 0.030 * k * t, y - 0.008 * k, z + 0.055 * k * t))
                    q.x *= s
                    ctrl.append(Vector((s * origin.x, origin.y, origin.z)) + q)
                b.B.add("buntail%d_%d%s" % (i, k, side), ctrl, w, w * 0.22,
                        lambda p, t, s=s: Vector((s * 0.3, 1, 0.2)), round_prof(0.35, 0.4), 14, cup=0.28)


# {
#   "責務": { "add_bun_core": "お団子の芯になる球を髪のメッシュに足す" },
#   "処理": ["緯度経度で頂点を並べる", "面を張って房の入れ物に足す"],
#   "引数": { "locks": "hair_style.Locks", "center": "中心", "r": "半径", "name": "名前" },
#   "戻り値": []
# }
def add_bun_core(locks, center, r, name):
    nu, nv, base = 20, 12, len(locks.verts)
    for j in range(nv + 1):
        el = math.pi * (j / nv - 0.5)
        for i in range(nu):
            az = 2 * math.pi * i / nu
            p = center + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * r
            locks.verts.append(p)
            locks.uvs.append(locks.uv_at(p, 1, 0.8 * math.sin(az * 3 + el * 4)))
    for j in range(nv):
        for i in range(nu):
            a, c = base + j * nu + i, base + j * nu + (i + 1) % nu
            locks.faces.append((a, c, c + nu, a + nu))
    locks.groups.append((name, base, len(locks.verts)))


# {
#   "責務": { "add_bun_coils": "お団子に巻き付く房を足す" },
#   "処理": ["房ごとに違う軸の周りを回る点を作る", "球の表面に沿う房を追加する"],
#   "引数": { "locks": "hair_style.Locks", "center": "中心", "spec": "お団子の設定", "name": "名前", "seed": "乱数の種" },
#   "戻り値": []
# }
def add_bun_coils(locks, center, spec, name, seed):
    import hair_style as HS
    rnd = random.Random(seed)
    for i in range(spec["coils"]):
        axis = Vector((rnd.uniform(-0.6, 0.6), rnd.uniform(0.2, 1.0), rnd.uniform(-0.3, 0.8))).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        lat, start = rnd.uniform(-0.55, 0.7), rnd.uniform(0, 6.3)
        ring = spec["radius"] * math.cos(lat) * 1.03
        ctrl = [center + axis * (spec["radius"] * math.sin(lat + 0.07 * k - 0.2))
                + (u * math.cos(start + k * 0.8) + v * math.sin(start + k * 0.8)) * ring for k in range(7)]
        locks.add("%s_coil%d" % (name, i), ctrl, spec["coil_w"], spec["coil_th"],
                  lambda p, t: (p - center).normalized(), HS.prof(0.25, 0.45, 2.0), 6, cup=0.3)


# {
#   "責務": { "add_buns": "左右のお団子と、そこから流れる毛束を作る" },
#   "処理": ["頭の外形上に中心を決める", "芯と巻き髪を作る", "毛束を足す"],
#   "引数": { "b": "hair_style.Builder", "cfg": "この頭の設定" },
#   "戻り値": []
# }
def add_buns(b, cfg):
    spec = cfg["bun"]
    right = b.on_dome(spec["az"], spec["el"], spec["pad"])
    for s, side, seed in ((1, "r", 3), (-1, "l", 8)):
        center = Vector((s * right.x, right.y, right.z))
        add_bun_core(b.A, center, spec["radius"] * 0.94, "bun_" + side)
        add_bun_coils(b.A, center, spec, "bun_" + side, seed)
    add_tails(b, cfg["bun_tails"], right)


# {
#   "責務": { "add_cross_bangs": "額の上で交差する前髪を明るめの別部品にする" },
#   "処理": ["交差する房だけを別の入れ物に作る", "髪の画像を明るくした材質を付ける"],
#   "引数": { "f": "head_swap.HeadBuilder", "b": "hair_style.Builder", "spec": "tint と locks を持つ設定", "base": "髪の材質" },
#   "戻り値": []
# }
def add_cross_bangs(f, b, spec, base):
    import hair_style as HS
    import vr_maid as V
    locks = HS.Locks(V, b.z_top, b.z_bot, 11)
    for name, rx, pts, w, lift in spec["locks"]:
        ctrl = [b.front(rx, 0.188, -0.008)] + [b.front(x, z, lift) for x, z in pts]
        locks.add(name, ctrl, w, 0.008, b.facing, HS.prof(0.4, 0.45, 2.4))
    pal = b.style["palette"]
    m = V.toon(f.key + "_cross", V.tex_of(base), tint=tuple(spec["tint"]), shadow=pal["shadow"], rim=0.22,
               lit_range=(-0.1, 0.35))
    add_hair_object(f, locks, m, "crossbang")


# {
#   "責務": { "add_hair_object": "房の入れ物を輪郭線付きの部品にして頭に入れる" },
#   "処理": ["メッシュにする", "頭の1組に入れる", "輪郭線を付ける"],
#   "引数": { "f": "head_swap.HeadBuilder", "locks": "hair_style.Locks", "m": "材質", "name": "部品名" },
#   "戻り値": []
# }
def add_hair_object(f, locks, m, name):
    import vr_maid as V
    ob = locks.mesh(f"{f.key}_{name}", m)
    f.adopt(ob)
    V.add_outline(ob, config()["hair_line"])


# {
#   "責務": { "make_hair": "髪の房を組んで頭の1組に入れる" },
#   "処理": ["地肌・前髪・横髪・背中の下地を作る", "胸の前の房・背中の太い房・お団子を足す", "交差する前髪を足す"],
#   "引数": { "f": "head_swap.HeadBuilder", "cfg": "この頭の設定" },
#   "戻り値": []
# }
def make_hair(f, cfg):
    import hair_style as HS
    import head_style
    import head_swap
    import vr_maid as V
    head = head_swap.bone_world(f.arm, head_swap.CFG["head_bone"])
    b = HS.Builder(V, head, head_style.part(f, "face"), f.body, style(cfg))
    b.build()
    add_front_tress(b, cfg["front_tress"])
    add_clumps(b, cfg["clumps"])
    add_buns(b, cfg)
    materials = b.materials(f.key + "_")
    for locks, m, name in zip((b.A, b.B), materials, ("headhair", "longhair")):
        add_hair_object(f, locks, m, name)
    add_cross_bangs(f, b, cfg["cross"], materials[0])


# {
#   "責務": { "band_arc": "カチューシャが通る髪の表面の点列を返す" },
#   "処理": ["前へ傾けた弧の向きを作る", "表面の点を取る"],
#   "引数": { "surface": "head_ornaments.Surface", "spec": "カチューシャの設定", "n": "点の数" },
#   "戻り値": ["点の一覧", "外向きの一覧"]
# }
def band_arc(surface, spec, n):
    tilt = math.radians(spec["tilt"])
    points, outs = [], []
    for i in range(n):
        t = math.radians(spec["span"] * (2 * i / (n - 1) - 1))
        out = Vector((math.sin(t), math.cos(t) * math.cos(tilt), math.cos(t) * math.sin(tilt)))
        p, o = surface.point(math.degrees(math.atan2(out.x, out.y)), math.degrees(math.asin(out.z)), spec["lift"])
        points.append(p)
        outs.append(o)
    # 房の段差で波打たないようにならす
    for _ in range(3):
        points = [points[0]] + [(points[i - 1] + points[i] * 2 + points[i + 1]) / 4 for i in range(1, n - 1)] \
            + [points[-1]]
    return points, outs


# {
#   "責務": { "ruffle": "帯の片側に波打つ白いフリルを張る" },
#   "処理": ["帯の縁から外へ波形の点を並べる", "面にして返す"],
#   "引数": { "points": "帯の中心の点", "outs": "外向き", "spec": "カチューシャの設定", "s": "前なら 1、後ろなら -1", "m": "材質" },
#   "戻り値": { "ob": "フリルのオブジェクト" }
# }
def ruffle(points, outs, spec, s, m):
    import vr_maid as V
    n = len(points)
    verts = []
    for i, (p, o) in enumerate(zip(points, outs)):
        d = (points[min(i + 1, n - 1)] - points[max(i - 1, 0)]).normalized()
        across = o.cross(d).normalized()
        if across.y * s < 0:
            across = -across
        wave = 2 * abs(math.sin(math.pi * spec["waves"] * i / (n - 1))) ** 0.5 - 1
        inner = p + across * (spec["ribbon_w"] * 0.45) + o * 0.001
        outer = inner + across * spec["frill_w"] * (1 + 0.22 * wave) + o * (0.006 + 0.0045 * wave)
        verts += [inner, outer]
    faces = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n - 1)]
    return V.mesh_obj("frill_%d" % (s + 1), verts, faces, m, smooth=False, line=0)


# {
#   "責務": { "make_headband": "黒いリボンと白いフリルのカチューシャを付ける" },
#   "処理": ["髪の表面に弧を取る", "黒い帯を張る", "前後にフリルを張る", "輪郭線を付けて頭に入れる"],
#   "引数": { "f": "head_swap.HeadBuilder", "spec": "カチューシャの設定" },
#   "戻り値": []
# }
def make_headband(f, spec):
    import head_ornaments
    import head_swap
    import vr_maid as V
    head = head_swap.bone_world(f.arm, head_swap.CFG["head_bone"])
    points, outs = band_arc(head_ornaments.Surface(list(f.coll.objects), head), spec, 241)
    black = head_ornaments.material(tuple(spec["black"]))
    white = head_ornaments.material(tuple(spec["white"]))
    verts = []
    for i, (p, o) in enumerate(zip(points, outs)):
        d = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        across = o.cross(d).normalized() * (spec["ribbon_w"] / 2)
        verts += [p - across + o * 0.002, p + across + o * 0.002]
    faces = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(points) - 1)]
    parts = [V.mesh_obj("band_ribbon", verts, faces, black, line=0)]
    parts += [ruffle(points, outs, spec, s, white) for s in (1, -1)]
    for ob in parts:
        f.adopt(ob)
        V.add_outline(ob, 0.0006)


# {
#   "責務": { "make_face": "素体の頭を取り出して色と表情を付ける" },
#   "処理": ["素体の頭を作る", "素体の髪と後ろ髪を消す", "瞳・まつ毛・眉・頬を塗る", "ウインクと開いた笑顔を表情キーで付ける"],
#   "引数": { "f": "head_swap.HeadBuilder", "cfg": "この頭の設定" },
#   "戻り値": []
# }
def make_face(f, cfg):
    import head_style
    f.use_base(cfg["base"])
    bpy.data.objects.remove(head_style.part(f, "hair"))
    head_style.keep_back_hair(head_style.part(f, "skull"), False)
    face = head_style.part(f, "face")
    head_style.color_face(face, cfg)
    head_style.set_face(face, cfg, cfg["shape_keys"])


# {
#   "責務": { "build": "和風メイドの顔・髪・カチューシャを1組の頭にする" },
#   "処理": ["顔を作る", "髪を作る", "カチューシャを付ける"],
#   "引数": { "f": "head_swap.HeadBuilder" },
#   "戻り値": []
# }
def build(f):
    cfg = config()
    make_face(f, cfg)
    make_hair(f, cfg)
    make_headband(f, cfg["headband"])
