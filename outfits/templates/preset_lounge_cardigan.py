# 参考画像プリセット (服の形と色だけ): 灰色のフード付きカーディガン、胸元を閉じた白いフリルワンピース、濃色の短パン、ルーズソックス。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _outing_parts as O
import _five_parts as F

NAME = "灰色カーディガンの部屋着"
ORDER = 321
WHITE, GRAY, RIB, DARK = (251, 249, 253), (182, 176, 200), (164, 156, 184), (66, 56, 74)
PINK, CHARCOAL = (246, 160, 192), (84, 72, 92)
WHITE_LOOK = ("cotton", WHITE, (212, 198, 224))
FRILL_LOOK = ("cotton", WHITE, (176, 160, 204))        # 白地でも形が読める濃いめの縁


# {
#   "責務": {"underbust_frill": "胸の下の切り替えに、ぐるりとフリルを付ける"},
#   "処理": ["胴の表面を1周測る", "少し外側にフリルを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z": "高さ"},
#   "戻り値": []
# }
def underbust_frill(f, z=1.180):
    ring, outs = [], []
    center = Vector((0.0, f.cy, f.z(z)))
    # 胸の下は布が体から離れて張るので、体ではなく服の表面を基準にする
    cloth = P.W.surface_tree([o for o in f.coll.objects
                              if o.name.startswith(f.prefix + "_dress") and o.get("part") == "body"])
    for i in range(72):
        a = 2 * math.pi * i / 72
        d = Vector((math.sin(a), math.cos(a), 0.0))
        hits = [t.ray_cast(center + d * 0.4, -d, 0.4)[0] for t in (cloth, f.torso)]
        radius = max([(h - center).length for h in hits if h] or [0.10])
        ring.append(center + d * (radius + 0.0030))
        outs.append(d)
    P.ring_frill(f, "dress_underfrill", ring, outs, 0.030, FRILL_LOOK, 30, spread=0.30)
    P.trim(f, "dress_underband", ring, 0.0030, FRILL_LOOK[2], "torso", True, "trim")


# {
#   "責務": {"onepiece": "肩ひも付きで胸元を閉じた白いフリルのワンピースを作る"},
#   "処理": ["胸元を閉じた身頃と縁のフリル", "肩ひも", "短パンが裾から見える丈のスカート"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def onepiece(f):
    edge = F.camisole_bodice(f, WHITE, "dress", hem_z=1.08)
    F.neckline_frill(f, "dressfrill", edge, FRILL_LOOK, width=0.022)
    underbust_frill(f)
    F.shoulder_straps(f, WHITE, width=0.011, look=WHITE_LOOK, frill=0.016)
    bell = P.skirt_bell(f, 1.11, 0.825, 0.185, 0.160, power=0.9)
    rows = P.skirt_tier(f, "dress_skirt", bell, (0.0, 1.0), P.cloth(f, "cotton", WHITE), WHITE_LOOK[2],
                        wave=(18, 0.009))
    P.ring_frill(f, "dress_hemfrill", [p + Vector((0, 0, 0.005)) for p in rows[-1]], bell(1.0)[1], 0.030, WHITE_LOOK, 28)
    F.high_waist(f, "dress_seam", 1.085, 1.100, WHITE, WHITE_LOOK[2])


# {
#   "責務": {"layer_order": "ワンピースと肩ひもを、カーディガンの内側へ納める"},
#   "処理": ["下の部品を集めてカーディガンの内側へ押し込む"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def layer_order(f):
    under = [o for o in f.coll.objects
             if o.name.startswith((f.prefix + "_dress", f.prefix + "_strap")) and o.get("part") != "other"]
    outer = [o for o in f.coll.objects if o.name.startswith(f.prefix + "_cardigan") and o.get("part") == "body"]
    F.press_under(f, under, outer)


# {
#   "責務": {"cardigan": "前を開けた大きめのフード付きカーディガンを羽織る"},
#   "処理": ["リブの裾と袖口の長袖を作る", "前をまっすぐ開ける", "前端にリブの帯を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def cardigan(f):
    before = set(f.coll.objects)
    T.top(f, GRAY, hem_z=0.87, sleeve=1.0, ease=0.030, collar="hood", neck=0.056, drape=0.15, sleeve_loose=0.022,
          cuff_color=RIB, hem_band=RIB, name="cardigan", placket=False)
    cut = [o for o in f.coll.objects if o not in before and o.get("part") in ("body", "collar", "hem")]
    edges = O.open_front(f, cut, 0.056)
    for s, pts in edges.items():
        if len(pts) > 3:
            P.trim(f, "cardigan_front_%d" % (s + 1), pts, 0.0038, RIB, "torso", part="collar")


# {
#   "責務": {"sleeve_crosses": "袖の前側に交差するリボンと手首寄りの蝶結びを付ける"},
#   "処理": ["袖の表面に沿う斜めの帯を2本ずつ置く", "先に蝶結びを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def sleeve_crosses(f):
    for s, side in ((1, "R"), (-1, "L")):
        sleeve = next(o for o in P.objs(f, "sleeve_" + side) if o.name.startswith(f.prefix + "_cardigan_sleeve"))
        zc = f.z(1.368)
        for cx in (f.x(0.29), f.x(0.37)):
            for d in (1, -1):
                pts = [f.surface(sleeve, s * (cx + 0.022 * (t / 4 - 1)), zc + d * 0.016 * (t / 4 - 1), gap=0.0028)
                       for t in range(9)]
                F.ribbon_strap(f, "sleevecross_" + side, P.W.smooth_points([p for p in pts if p], 3), 0.0095, DARK, part="sleeve_" + side)
        p = f.surface(sleeve, s * f.x(0.445), zc, gap=0.006)
        if p:
            P.big_bow(f, "sleevebow_" + side, p, (0, 1, 0.15), 0.026, P.cloth(f, "satin", DARK), "arm", tail=0.055,
                      part="cuff_" + side)


# {
#   "責務": {"legwear": "短パンとルーズソックスと足首の蝶結びを作る"},
#   "処理": ["両脚が分かれた短パン", "ルーズソックス", "はき口の蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    F.split_shorts(f, CHARCOAL, hem_z=0.775)
    O.loose_socks(f, color=(250, 248, 252), top_z=0.36)
    for s, side in ((1, "R"), (-1, "L")):
        ring = O.leg_ring(f, s, f.z(0.338), lambda a: 0.016)
        p = max(ring, key=lambda q: q.y)
        P.big_bow(f, "sockbow", p, (0, 1, 0), 0.022, P.cloth(f, "satin", DARK), side, tail=0.040,
                  part="socks_" + side)


# {
#   "責務": {"build": "灰色カーディガンの部屋着を組み立てる"},
#   "処理": ["ワンピース", "胸のリボン", "短パンと靴下", "カーディガン", "袖の飾り", "重なりの順を整える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    onepiece(f)
    F.ribbon_decor(f, 0.0, 1.265, 0.030, PINK, tail=1.4)
    legwear(f)
    cardigan(f)
    sleeve_crosses(f)
    layer_order(f)
    P.finish(f)
