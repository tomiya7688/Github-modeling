# 服の形の部品: 身頃、上着、襟、袖 (付け袖・別袖)、肩ひも、肩フリル、ケープ、スカート、エプロン、腰帯、ズボン。
import math

from mathutils import Vector

import outfit_templates as T
import outfit_shape as S
import _preset_parts as PP
import maid
from _oe_common import *

WHITE, NAVY, BLACK = (250, 248, 253), (72, 84, 132), (52, 46, 60)


# {
#   "責務": {"bodice": "首元の詰まった袖なしの身頃を作る"},
#   "処理": ["型の上着を袖と襟と前立てなしで呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def bodice(c):
    T.top(c.f, c.color, hem_z=c.p["hem"], sleeve=0, ease=c.p["ease"] / 1000, collar="none", placket=False)


# {
#   "責務": {"shirt": "襟と袖の付いた上着を作る"},
#   "処理": ["型の上着を呼ぶ"],
#   "引数": {"c": "部品の情報", "kind": "襟の種類"},
#   "戻り値": []
# }
def shirt(c, kind):
    T.top(c.f, c.color, hem_z=c.p["hem"], sleeve=c.p["sleeve"], ease=c.p["ease"] / 1000, collar=kind,
          puff=c.p["puff"] / 100)


# {
#   "責務": {"collar": "型の襟だけを作る"},
#   "処理": ["上着を作る (身頃は後で捨てる)"],
#   "引数": {"c": "部品の情報", "kind": "peter / shirt / stand / hood"},
#   "戻り値": []
# }
def collar(c, kind):
    T.top(c.f, c.color, sleeve=0, collar=kind, placket=False)


# {
#   "責務": {"sailor": "セーラー襟を作る"},
#   "処理": ["下の身頃に沿わせる"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sailor(c):
    T.sailor_collar(c.f, cloth_of(c, ("body",))[0], c.color, c.color2)


# {
#   "責務": {"necktie": "ネクタイを作る"},
#   "処理": ["型のネクタイを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def necktie(c):
    T.necktie(c.f, cloth_of(c, ("body",))[0], c.f.z(1.33), c.p["length"] / 100, c.color)


# {
#   "責務": {"sleeves": "身頃に付く袖を作る"},
#   "処理": ["型の袖を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sleeves(c):
    T._sleeves(c.f, c.color, T.shade_of(c.color, 1.3), None, c.p["length"], c.p["ease"] / 1000,
               c.p["loose"] / 1000, c.p["puff"] / 100, "top", None, c.p["frill"] >= 0.5, c.color2, None)


# {
#   "責務": {"detached_sleeve": "二の腕の途中から始まる別袖を片腕分作る"},
#   "処理": ["型の袖の断面を指定の範囲で測る", "面にする", "上下の口にゴム帯とフリルを付ける"],
#   "引数": {"c": "部品の情報", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def detached_sleeve(c, s):
    f, side = c.f, "R" if s > 0 else "L"
    x0, x1 = f.x(c.p["top"]), f.x(max(c.p["end"], c.p["top"] + 0.08))
    loose = c.p["loose"] / 1000
    k, n, base, srows = T._sleeve_sections(f, x0, x1, f.x(0.33), f.x(0.52), s, 0.003, loose)
    rows = T._sleeve_surface(srows, base, k, n, f.x(0.33), 1.0, x1, loose, x0, 0.0)
    f.grid("dsleeve_" + side, rows, f.cloth(c.color, (("grad", 0.4, 0.0, T.shade_of(c.color), 0.4),)), "arm",
           part="sleeve_" + side)
    for name, ring, axis, out in (("dsleeve_top_", rows[0], srows[0][0], -s), ("dsleeve_cuff_", rows[-1], srows[-1][0], s)):
        radial = [(p - axis).normalized() for p in ring]
        f.tube(name + side + "_edge", ring, 0.004, f.mat(c.color2), "arm", closed=True, part="sleeve_" + side)
        if c.p["frill"] > 0:
            f.frill(name + side + "_frill", ring, [d * 0.5 + Vector((out, 0, 0)) for d in radial], radial,
                    c.p["frill"] / 100, f.mat(c.color2), "arm", part="sleeve_" + side)


# {
#   "責務": {"detached_sleeves": "指定の側の別袖を作る"},
#   "処理": ["右・左・両方を選んで作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def detached_sleeves(c):
    for s in {1: (1,), 2: (-1,)}.get(int(round(c.p["side"])), (1, -1)):
        detached_sleeve(c, s)


# {
#   "責務": {"strap_path": "胸の上から肩を越えて背中へ回る肩ひもの中心線を返す"},
#   "処理": ["前・肩の上・後ろの順に下の服の外へ載せる"],
#   "引数": {"c": "部品の情報", "s": "左右", "dx": "中心からの横ずれ"},
#   "戻り値": {"pts": "点の列"}
# }
def strap_path(c, s, dx):
    f = c.f
    lay = T.layer(f, list(dict.fromkeys(cloth_of(c, ("body",)) + [c.base.body])))
    x0, low = c.p["x"] / 100, f.z(c.p["low"])
    high = f.z(1.35)
    pts = [lay(Vector((s * (x0 + 0.01 * t) + dx, 0.3, low + (high - low) * t)), 0.006) for t in (i / 10 for i in range(11))]
    pts += [lay(Vector((s * (x0 + 0.012) + dx, y, f.z(1.40))), 0.007) for y in (f.neck_y + 0.03, f.neck_y, f.neck_y - 0.03)]
    pts += [lay(Vector((s * (x0 + 0.01) + dx, -0.3, high - (high - low) * i / 10)), 0.006) for i in range(11)]
    return pts


# {
#   "責務": {"shoulder_straps": "左右の肩ひもを作る"},
#   "処理": ["幅を持たせた帯にする"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def shoulder_straps(c):
    half = c.p["width"] / 200
    for s in (1, -1):
        lines = [strap_path(c, s, dx) for dx in (-half, 0.0, half)]
        c.f.grid("strap%d" % s, [list(r) for r in zip(*lines)], c.f.mat(c.color), "torso", 0.0007, loop=False,
                 part="strap")


# {
#   "責務": {"shoulder_frill": "肩の上に立つフリルを左右に作る"},
#   "処理": ["肩ひもの線の上の区間を付け根にする", "外へ広がるフリルを作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def shoulder_frill(c):
    for s in (1, -1):
        line = strap_path(c, s, 0.0)
        cut = int(round((1 - c.p["length"]) * 9))
        path = line[3 + cut:len(line) - 3 - cut]
        c.f.frill("shfrill%d" % s, path, [Vector((s, 0.0, 0.45))] * len(path), [Vector((0, 1, 0))] * len(path),
                  c.p["width"] / 100, None, "torso", closed=False, part="strap", lace=c.color)


# {
#   "責務": {"cape": "肩に掛けるケープを作る"},
#   "処理": ["型のケープの形を下の服から測る", "面と裾の縁を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": [],
#   "エラー": {"ValueError": "下に身頃が無い"}
# }
def cape(c):
    if not any(o.name.endswith("_body") for o in c.base.coll.objects if o.get("part") == "body"):
        raise ValueError("ケープは身頃を足してから使います")
    g = c.p["gape"]
    rows = PP.cape_rows(c.base, (0.196 * c.p["size"], 0.130 * c.p["size"]), (c.p["front"] / 100, c.p["back"] / 100),
                        (g, g + 0.28), wave=(13, 0.05))
    c.f.grid("cape", rows, c.f.cloth(c.color, (("grad", 0.6, 0.0, T.shade_of(c.color), 0.5),)), "torso", 0.0009,
             loop=False, part="other")
    c.f.tube("cape_edge", rows[-1], 0.004, c.f.mat(c.color2), "torso", part="other")


# {
#   "責務": {"skirt": "スカートを作る"},
#   "処理": ["型のスカートを呼ぶ"],
#   "引数": {"c": "部品の情報", "tier": "段フリルにするか"},
#   "戻り値": []
# }
def skirt(c, tier):
    pleats = int(round(c.p["pleats"]))
    T.skirt(c.f, c.color, length=c.p["length"] / 100, flare=c.p["flare"] / 100, pleats=pleats, tier=tier,
            frill=tier, frill_color=c.color2, band_color=T.shade_of(c.color, 0.7),
            style="pleats" if pleats else "flare")


# {
#   "責務": {"over_folds": "下のひだの山より前の点を返す"},
#   "処理": ["左右に少しずらした位置も調べて一番前を取る"],
#   "引数": {"lay": "下の服へ載せる関数", "x": "横の位置", "z": "高さ"},
#   "戻り値": {"p": "点"}
# }
def over_folds(lay, x, z):
    hits = [lay(Vector((x + dx, 0.3, z + dz)), 0.008) for dx in (-0.012, -0.006, 0.0, 0.006, 0.012) for dz in (-0.008, 0.008)]
    return Vector((x, max(h.y for h in hits), z))


# {
#   "責務": {"apron": "下の服の前に沿うエプロンを作る"},
#   "処理": ["腰から下の面を下の服の外へ載せる", "両脇と裾にフリルを付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def apron(c):
    f = c.f
    lay = T.layer(f, cloth_of(c))
    top, length, half = f.z(1.045), c.p["length"] / 100, c.p["width"] / 200
    rows = []
    for j in range(31):
        t = j / 30
        w = half * (0.8 + 0.35 * t) * (1 - 0.3 * max(0, t - 0.75) ** 2 * 6)
        rows.append([over_folds(lay, w * (i / 24 - 1), top - length * t) for i in range(49)])
    f.grid("apron", rows, f.cloth(c.color, (("hline", 0.9, 0.01, c.color2, 0),)), "torso", 0.0008, loop=False,
           part="apron")
    edge = [r[0] for r in rows] + rows[-1][1:] + [r[-1] for r in rows[::-1][1:]]
    mid = sum(edge, Vector()) / len(edge)
    outs = [Vector((p.x - mid.x, 0.15, p.z - mid.z)).normalized() for p in edge]
    f.frill("apron_frill", edge, outs, [Vector((0, 1, 0))] * len(edge), c.p["frill"] / 100, f.mat(c.color), "torso",
            closed=False, part="apron")


# {
#   "責務": {"sash": "腰の帯とコルセットを作る"},
#   "処理": ["高さごとに胴の断面を測って輪を積む", "縁を通す", "指定があればボタンを並べる"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sash(c):
    f = c.f
    mid, half = f.z(c.p["z"]), c.p["height"] / 200
    rows = []
    for t in (-1, -0.6, 0.6, 1):
        z = mid + half * t
        radius = f.section([f.torso], z, f.cy)
        rows.append([f.around(z, f.cy, 2 * math.pi * i / T.N, radius[i] + c.p["gap"] / 1000) for i in range(T.N)])
    f.grid("sash", rows, f.mat(c.color), "torso", 0.0008, part="sash")
    for name, row in (("low", rows[0]), ("top", rows[-1])):
        f.tube("sash_%s_edge" % name, row, 0.0022, f.mat(c.color2), "torso", closed=True, part="sash")
    if c.p["buttons"] >= 0.5:
        sash_buttons(c, rows)


# {
#   "責務": {"sash_buttons": "腰帯の前にボタンを2列並べる"},
#   "処理": ["前の左右の列の上下に置く"],
#   "引数": {"c": "部品の情報", "rows": "帯の輪"},
#   "戻り値": []
# }
def sash_buttons(c, rows):
    f = c.f
    for i in (3, T.N - 3):
        for row in (rows[1], rows[2]):
            n = Vector((row[i].x, row[i].y - f.cy, 0)).normalized()
            f.button("sash_btn", row[i] + n * 0.001, n, 0.006, f.mat((210, 214, 224), gloss=0.9), part="sash")


# {
#   "責務": {"pants": "ズボンを作る"},
#   "処理": ["型のズボンを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def pants(c):
    T.pants(c.f, c.color, ankle_z=c.p["ankle"])


TOP = {"hem": ("裾の高さ m", 1.0, 0.9, 1.08), "ease": ("ゆとり mm", 10.0, 6.0, 40.0)}
SHIRT = dict(TOP, sleeve=("袖丈 (0=なし 1=手首)", 1.0, 0.0, 1.0), puff=("肩のふくらみ cm", 0.0, 0.0, 4.0))
COLLAR = {"height": ("高さ (倍)", 1.0, 0.3, 3.0), "width": ("幅 (倍)", 1.0, 0.4, 2.5), "thick": ("厚み mm", 0.0, 0.0, 10.0),
          "gap": ("前の開き 度", 0.0, 0.0, 120.0), "lift": ("重ねて浮かせる mm", 0.0, 0.0, 20.0)}
SKIRT_P = {"length": ("丈 (50=膝 100=床)", 50.0, 30.0, 100.0), "flare": ("広がり", 9.0, 0.0, 30.0), "pleats": ("ひだの数", 20, 0, 36)}
KEEP_COLLAR = ("collar", "hood", "neckband", "neckrib", "neckedge", "nfrill")

PARTS = [
    part("bodice", "身頃 (袖なし)", "身頃", bodice, params=TOP, color=WHITE),
    part("blouse", "ブラウス (丸襟)", "身頃", lambda c: shirt(c, "peter"), params=SHIRT, color=WHITE),
    part("shirt", "シャツ (尖り襟)", "身頃", lambda c: shirt(c, "shirt"), params=SHIRT, color=(188, 222, 246)),
    part("hoodie", "パーカー (フード付き)", "身頃", lambda c: shirt(c, "hood"), params=SHIRT, color=(196, 180, 236)),
] + [
    part("collar_" + kind, name, "襟", lambda c, kind=kind: collar(c, kind), params=COLLAR, color=WHITE, keep=KEEP_COLLAR,
         after=lambda c, objs: S.shape_collar(c.f, objs, c.p))
    for kind, name in (("peter", "丸襟 (付け襟)"), ("shirt", "尖り襟 (付け襟)"), ("stand", "立ち襟"), ("hood", "フード (背中)"))
] + [
    part("sailor_collar", "セーラー襟", "襟", sailor, color=NAVY, color2=WHITE),
    part("necktie", "ネクタイ", "襟", necktie, params={"length": ("長さ cm", 18.0, 8.0, 30.0)}, color=(150, 46, 66)),
    part("sleeves", "袖 (身頃に付く)", "袖", sleeves,
         params={"length": ("袖丈 (0.35=半袖 1=手首)", 1.0, 0.15, 1.0), "ease": ("ゆとり mm", 3.0, 2.0, 12.0),
                 "loose": ("ふくらみ mm", 0.0, 0.0, 40.0), "puff": ("肩のふくらみ cm", 0.0, 0.0, 4.0),
                 "frill": ("袖口のフリル (0/1)", 0, 0, 1)}, color=WHITE, color2=WHITE),
    part("detached_sleeve", "別袖 (腕だけ)", "袖", detached_sleeves,
         params={"top": ("始まり (肩から m)", 0.21, 0.14, 0.40), "end": ("終わり (手首=0.52)", 0.515, 0.25, 0.54),
                 "loose": ("ふくらみ mm", 22.0, 0.0, 50.0), "frill": ("口のフリル cm", 2.0, 0.0, 6.0),
                 "side": ("左右 (0=両方 1=右 2=左)", 0, 0, 2)}, color=BLACK, color2=WHITE),
    part("shoulder_strap", "肩ひも", "肩", shoulder_straps,
         params={"width": ("幅 cm", 1.6, 0.5, 5.0), "x": ("中心からの位置 cm", 6.0, 4.0, 11.0),
                 "low": ("下端の高さ m", 1.17, 1.05, 1.28)}, color=BLACK),
    part("shoulder_frill", "肩フリル", "肩", shoulder_frill,
         params={"width": ("幅 cm", 4.0, 1.0, 9.0), "length": ("長さ (倍)", 0.7, 0.2, 1.0),
                 "x": ("中心からの位置 cm", 7.0, 4.0, 11.0), "low": ("下端の高さ m", 1.17, 1.05, 1.28)}, color=WHITE),
    part("cape", "ケープ", "ケープ・フード", cape,
         params={"size": ("大きさ (倍)", 1.0, 0.7, 1.5), "front": ("横の丈 cm", 10.5, 6.0, 40.0),
                 "back": ("前後の丈 cm", 17.8, 8.0, 55.0), "gape": ("前の開き", 0.06, 0.02, 0.8)}, color=BLACK, color2=WHITE),
    part("skirt", "スカート", "スカート", lambda c: skirt(c, False), params=SKIRT_P, color=NAVY),
    part("skirt_tier", "スカート (裾の段フリル)", "スカート", lambda c: skirt(c, True), params=SKIRT_P, color=BLACK, color2=WHITE),
    part("apron", "エプロン (前掛け)", "エプロン", apron,
         params={"width": ("幅 cm", 24.0, 12.0, 40.0), "length": ("丈 cm", 26.0, 10.0, 55.0),
                 "frill": ("フリル幅 cm", 3.0, 0.5, 8.0)}, color=WHITE, color2=(150, 160, 220)),
    part("sash", "腰帯・コルセット", "腰帯", sash,
         params={"z": ("高さ m", 1.08, 0.98, 1.18), "height": ("幅 cm", 6.0, 1.5, 16.0), "gap": ("浮き mm", 16.0, 5.0, 40.0),
                 "buttons": ("前のボタン (0/1)", 1, 0, 1)}, color=BLACK, color2=WHITE),
    part("pants", "ズボン", "ズボン", pants, params={"ankle": ("裾の高さ m", 0.11, 0.08, 0.7)}, color=(92, 104, 140)),
    part("maid_corset", "編み上げコルセット (メイド服)", "腰帯", lambda c: maid._maid_corset(c.f, c.color, c.color2),
         color=(158, 217, 242), color2=WHITE),
]
