"""和風メイドの頭 (紫の超長髪・左右のお団子・交差する前髪・カチューシャ・片目ウインク)。

顔は土台の形のまま、色と表情キーで作る。設定値は wamaid_purple.json。
"""
import json
import math
import os
import sys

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
#   "責務": { "style": "地肌 (つむじの房と殻) を作る hair_style.Builder 用の定義を作る" },
#   "処理": ["地肌と配色だけをまとめる (ほかの房は _wamaid_hair で作る)"],
#   "引数": { "cfg": "この頭の設定" },
#   "戻り値": { "style": "髪型の定義" }
# }
def style(cfg):
    import maid_hair as MH
    palette = {k: v if k == "stops" else [tuple(c) for c in v] if k == "grad" else tuple(v)
               for k, v in cfg["palette"].items()}
    return {"crown": MH.CROWN, "palette": palette}


# {
#   "責務": { "parts_module": "この頭専用の髪の部品を読み込む" },
#   "処理": ["heads フォルダを検索パスに足して読み込む"],
#   "引数": {},
#   "戻り値": { "module": "_wamaid_hair" }
# }
def parts_module():
    folder = os.path.dirname(os.path.abspath(__file__))
    if folder not in sys.path:
        sys.path.append(folder)
    import _wamaid_hair
    return _wamaid_hair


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
    parts_module().add_cross(b, locks, spec["locks"])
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
#   "責務": { "make_hair": "お団子以外の髪の房を組んで頭の1組に入れる" },
#   "処理": ["地肌を作る", "前髪・顔の横の髪・背中の髪を足す", "部品にして、交差する前髪を足す"],
#   "引数": { "f": "head_swap.HeadBuilder", "cfg": "この頭の設定" },
#   "戻り値": ["髪を組んだ hair_style.Builder", "髪の材質"]
# }
def make_hair(f, cfg):
    import hair_style as HS
    import head_style
    import head_swap
    import vr_maid as V
    parts = parts_module()
    head = head_swap.bone_world(f.arm, head_swap.CFG["head_bone"])
    b = HS.Builder(V, head, head_style.part(f, "face"), f.body, style(cfg))
    b.build()
    parts.add_bangs(b, b.A, cfg["bangs"])
    face = HS.Locks(V, b.z_top, b.z_bot, 13)
    parts.add_face_locks(b, face, cfg["face_locks"])
    parts.add_back(b, cfg["back"])
    parts.add_tails(b, cfg["tails"], b.on_dome(cfg["bun"]["az"], cfg["bun"]["el"], cfg["bun"]["pad"]))
    materials = b.materials(f.key + "_")
    for locks, m, name in zip((b.A, b.B, face), materials + materials[:1], ("headhair", "longhair", "facehair")):
        add_hair_object(f, locks, m, name)
    add_cross_bangs(f, b, cfg["cross"], materials[0])
    return b, materials


# {
#   "責務": { "make_buns": "左右のお団子を別部品で付ける" },
#   "処理": ["頭の外形上に中心を決める", "お団子を作って部品にする"],
#   "引数": { "f": "head_swap.HeadBuilder", "b": "hair_style.Builder", "cfg": "この頭の設定", "m": "髪の材質" },
#   "戻り値": []
# }
def make_buns(f, b, cfg, m):
    import hair_style as HS
    import vr_maid as V
    spec = cfg["bun"]
    locks = HS.Locks(V, b.z_top, b.z_bot, 17)
    parts_module().add_buns(locks, b.on_dome(spec["az"], spec["el"], spec["pad"]), spec)
    add_hair_object(f, locks, m, "bunhair")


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
        # 両端は細くして、帯の端が角張らないようにする
        end = min(1.0, 0.2 + min(i, n - 1 - i) / (0.14 * n))
        outer = inner + (across * spec["frill_w"] * (1 + 0.22 * wave) + o * (0.006 + 0.0045 * wave)) * end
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
#   "処理": ["顔を作る", "髪を作る", "カチューシャを付ける", "お団子を付ける (帯がお団子に乗り上げないよう後にする)"],
#   "引数": { "f": "head_swap.HeadBuilder" },
#   "戻り値": []
# }
def build(f):
    cfg = config()
    make_face(f, cfg)
    b, materials = make_hair(f, cfg)
    make_headband(f, cfg["headband"])
    make_buns(f, b, cfg, materials[0])
