# ===== このファイルの地図 =====
# 作る物: 透ける袖の白ブラウス、立ちフリル襟と黒リボン、黒ジャンパースカート、腰のフリル、背中の大リボン、レースのニーソ、靴、髪のリボン
# 呼ばれる順:
#   build
#     upper_wear → blouse → collar_frill → sheer_sleeve (左右)
#     → jumper_skirt → waist_frill → jumper_straps → neck_ribbon → front_ties → back_bow
#     → lace_socks → (靴、髪のリボン)
# 関数の役割:
#   upper_wear 系 … ブラウス、襟、袖
#   jumper_skirt〜jumper_straps … スカート、腰帯、肩ひも
#   neck_ribbon〜back_bow … リボンとひも
#   lace_socks … レース付きの靴下
# P=_preset_parts, A=_presetA_parts, O=_outing_parts, F=_five_parts, N=_new3_parts

# 参考画像プリセット: 透ける袖の白ブラウス、立ちフリル襟と黒リボン、黒いジャンパースカート、腰のフリル、背中の大リボン、レースのニーソ。
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _presetA_parts as A
import _outing_parts as O
import _five_parts as F
import _new3_parts as N

NAME = "黒ジャンパースカートと透け袖"
ORDER = 332
WHITE, WSHADE, BLACK = (250, 250, 254), (186, 192, 214), (50, 48, 66)
BEDGE, DEEP, BOWC, CORD = (92, 90, 116), (28, 26, 38), (62, 64, 90), (34, 62, 74)
WLOOK = ("cotton", WHITE, WSHADE)

# ===== ブラウスと襟 =====

# {
#   "責務": {"blouse": "立ち襟で袖なしの白いブラウスを作る"},
#   "処理": ["型の上着を作る", "裾の縁を外す", "胸の谷を布で渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def blouse(f):
    top = T.top(f, WHITE, hem_z=1.070, sleeve=0.0, ease=0.009, collar="stand", neck=0.038, drape=0.8,
                placket=False,
                stitch=WSHADE, name="blouse")
    # 裾はスカートの中へ入れるので、外へ出る裾の縁は外す
    F.drop(f, "blouse_top_hem")
    F.drop(f, "blouse_hem")
    return P.bridge_top(f, top)


# {
#   "責務": {"collar_frill": "立ち襟の上に小さな立ちフリルを一周させる"},
#   "処理": ["首の輪を測る", "上へ開くフリルを立てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def collar_frill(f):
    # 首の高さの輪と外向きを取り、そこから上へ開くフリルを立てる
    ring, outs = A.neck_ring(f, 1.412, 0.0034, n=48)
    P.ruffle(f, "collarfrill", ring, [o * 0.55 + Vector((0, 0, 1)) for o in outs], outs, 0.016, 26, WLOOK, "torso",
             depth=0.20, closed=True, part="collar", lobe=0.10)

# ===== 襟元のリボン =====

# {
#   "責務": {"neck_ribbon": "襟元の黒い蝶結びと、細く長い垂れを作る"},
#   "処理": ["小さな蝶結びを置く", "左右に開く細いひもを胸へ垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def neck_ribbon(f):
    lay = T.layer(f, P.objs(f, "body", "collar"))
    p = lay(Vector((0.0, 0.3, f.z(1.368))), 0.008)
    # 襟元に小さな蝶結びを置く
    P.big_bow(f, "neckbow", p, (0, 1, 0.15), 0.038, P.cloth(f, "satin", DEEP), "torso", part="collar")
    # 左右に 2 本ずつ、長さの違う細いひもを胸へ垂らす
    for s in (1, -1):
        for x, low in ((0.030, 1.268), (0.014, 1.248)):
            path = [p + Vector((s * 0.003, 0.002, -0.003))]
            # 結び目から先まで、服の表面に少し浮かせた点を順に取る
            for t in (0.15, 0.3, 0.42, 0.55, 0.67, 0.78, 0.9, 1.0):
                path.append(lay(Vector((s * x * t, 0.3, f.z(1.368 + (low - 1.368) * t))),
                                0.0090 + 0.0007 * (s > 0)))
            P.trim(f, "neckbow_tail", P.W.smooth_points(f.V.resample(path, 32), 6), 0.0027, DEEP, "torso",
                   part="collar")

# ===== 透ける袖 =====

# {
#   "責務": {"sheer_sleeve": "肩からひじ上まで広がる、縦じまの透ける短い袖を作る"},
#   "処理": ["手先へ向かって広がる筒を作る", "濃い筋と薄い地を塗り分ける", "袖口に波形の透けるフリルと白い縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def sheer_sleeve(f, s):
    side = "R" if s > 0 else "L"
    # 肩からひじ上までの 17 か所。flare は手先ほど大きく広がり、波打つ量
    xs = [0.126 + (0.262 - 0.126) * k / 16 for k in range(17)]
    flare = lambda t, a: 0.004 + 0.021 * t ** 1.2 + 0.004 * t * math.sin(9 * a)
    rows, radial = N.arm_rows(f, s, xs, flare, n=72)
    # 透ける布で袖を作り、2 つ目の濃い材質を足して、6 面ごとに 1 面を縦じまにする
    ob = f.grid("sheer_" + side, rows, N.sheer_mat(f, "sheer", (246, 244, 252), 0.34), "arm", 0,
                part="sleeve_" + side)
    ob.data.materials.append(N.sheer_mat(f, "sheer_line", (255, 255, 255), 0.66))
    for poly in ob.data.polygons:
        poly.material_index = 1 if (poly.index % 72) % 6 == 0 else 0
    # 袖口の外に波形の縁を作って透けるフリルを張り、縁に白い線を通す
    end = rows[-1]
    edge = [p + d * (0.008 + 0.002 * math.cos(2 * math.pi * 14 * i / len(end))) + Vector((s * 0.012, 0, 0))
            for i, (p, d) in enumerate(zip(end, radial))]
    f.grid("sheerfrill_" + side, [end, edge], N.sheer_mat(f, "sheer_end", (250, 248, 255), 0.52), "arm", 0,
           part="cuff_" + side)
    P.trim(f, "sheeredge_" + side, edge, 0.0016, WHITE, "arm", True, "cuff_" + side)

# ===== ジャンパースカート =====

# {
#   "責務": {"jumper_skirt": "黒いハイウエストのスカートと、裾の2段の白いフリルを作る"},
#   "処理": ["胸の下から太ももまでの段を張る", "裾にフリルを2段重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数"}
# }
def jumper_skirt(f):
    # 裾の形を決めて、黒い段を 1 段張る
    bell = P.skirt_bell(f, 1.085, 0.712, 0.225, 0.190, power=0.82)
    rows = P.skirt_tier(f, "jsk_skirt", bell, (0.0, 1.0), P.cloth(f, "cotton", BLACK), BEDGE, wave=(16, 0.010))
    # 白いフリルを 2 段: 上は裾の少し上 (0.90)、下は一番下の輪
    ring, outs = bell(0.90)
    P.ring_frill(f, "jsk_frill_up", ring, outs, 0.034, WLOOK, 34, spread=0.50, lift=0.0130)
    P.ring_frill(f, "jsk_frill_low", [p + Vector((0, 0, 0.004)) for p in rows[-1]], bell(1.0)[1], 0.036, WLOOK, 32,
                 spread=0.45, lift=0.0018)
    # 上のフリルの付け根に深緑のひも
    P.trim(f, "jsk_frill_cord", [p + o * 0.0135 for p, o in zip(ring, outs)], 0.0022, CORD, f.skirt_weights, True,
           "hemline", True)
    return bell

# ===== 腰のフリル =====

# {
#   "責務": {"waist_frill": "胸の下の黒い帯に、上下へ開く白いフリルと深緑のひもを重ねる"},
#   "処理": ["帯を張る", "帯の上の端から上下にフリルを出す", "中央にひもを通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def waist_frill(f):
    # 黒い帯を張り、その 10 番目の輪を基準にする
    rows = F.high_waist(f, "jsk_band", 1.075, 1.150, BLACK, BEDGE)
    ring = rows[9]
    outs = [Vector((p.x, p.y - f.cy, 0)).normalized() for p in ring]
    # 同じ輪から、上向き (up=1) と下向き (up=-1) にフリルを出す
    for name, up, width, waves in (("waistfrill_up", 1, 0.022, 34), ("waistfrill_down", -1, 0.024, 30)):
        path = [p + o * 0.0030 for p, o in zip(ring, outs)]
        P.ruffle(f, name, path, [o * 0.22 + Vector((0, 0, up)) for o in outs], outs, width, waves, WLOOK, "torso",
                 depth=0.13, closed=True, part="sash", lobe=0.10)
    # 中央に深緑のひも
    P.trim(f, "waistcord", [p + o * 0.0075 for p, o in zip(ring, outs)], 0.0030, CORD, "torso", True, "sash")


# ===== 肩ひもと腰のひも =====
# {
#   "責務": {"jumper_straps": "ジャンパースカートの肩ひもを、腰帯から肩越しに背中へ渡す"},
#   "処理": ["左右の肩ひもを通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def jumper_straps(f):
    # 身頃と腰帯の上を通るように、左右の肩ひもを作る
    over = [o for o in P.objs(f, "body", "sash") if o.name.endswith(("_body", "_jsk_band"))]
    for s in (1, -1):
        N.cover_strap(f, "jsk_strap_%d" % (s + 1), s, 0.019, BLACK, z0=1.150, over=over)


# {
#   "責務": {"front_ties": "腰帯の両脇から前へ垂らす黒いひもと小さな結び目を作る"},
#   "処理": ["結び目を置く", "長さの違う2本を垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def front_ties(f):
    # 服の表面の当たり判定と、表面へ点を載せる関数を用意する
    obs = P.objs(f, "body", "skirt", "hem", "sash")
    lay = T.layer(f, obs)
    tree = P.W.surface_tree(obs)
    # 左右の脇に小さな蝶結びを置く
    for s in (1, -1):
        top = lay(Vector((s * 0.075, 0.3, f.z(1.090))), 0.012)
        P.big_bow(f, "tiebow", top, (s * 0.4, 1, 0.1), 0.020, P.cloth(f, "satin", DEEP), "torso", part="sash")
        # 長さの違うひもを 2 本ずつ、服の外に出しながら垂らす
        for x1, low in ((0.088, 0.860), (0.110, 0.905)):
            pts = [P.W.outside(f, tree, lay(Vector((s * (0.075 + (x1 - 0.075) * t), 0.3,
                                                     f.z(1.085 + (low - 1.085) * t))), 0.012), 0.012)
                   for t in (i / 20 for i in range(21))]
            P.trim(f, "tietail", P.W.smooth_points(pts, 3), 0.0030, DEEP, f.skirt_weights, part="sash", hang=True)

# ===== 背中のリボン =====

# {
#   "責務": {"back_bow": "背中の大きなリボンと、その下の重ね布を作る"},
#   "処理": ["腰の後ろに短いひだ布を重ねる", "大きなリボンと垂れを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def back_bow(f, bell):
    # 裾の形の上の方の輪のうち、背中側 (32%〜68%) にだけ短いひだ布を重ねる
    ring, outs = bell(0.34)
    n = len(ring)
    sector = range(int(n * 0.32), int(n * 0.68) + 1)
    P.ring_frill(f, "backpeplum", ring, outs, 0.090, ("satin", BOWC, BEDGE), 11, spread=0.55, lift=0.012,
                 sector=sector)
    # その上に大きなリボンを結ぶ
    F.back_tie(f, "backbow", 1.095, 0.150, 0.26, BOWC)


# ===== 靴下 =====
# {
#   "責務": {"lace_socks": "はき口にレースをあしらった白いニーソックスを作る"},
#   "処理": ["型の靴下を作る", "はき口の下に透かし模様の帯を重ね、上の縁を波形にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def lace_socks(f):
    # 靴下を作り、継ぎ目の裂け目を閉じる
    T.socks(f, WHITE, top_z=0.665, ease=0.0014)
    P.weld_socks(f)
    lace = f.cloth(WHITE, (("lace", 18, 0.0, (196, 192, 220)),), size=(512, 256))
    # はき口の下に 7 段の輪を取り、いちばん上の段を波形に持ち上げて、透かし模様の帯にする
    for s, side in ((1, "R"), (-1, "L")):
        rows = [O.leg_ring(f, s, f.z(0.625 + 0.052 * j / 6), lambda a, j=j: 0.0024) for j in range(7)]
        rows[-1] = [p + Vector((0, 0, 0.004 * abs(math.sin(math.pi * 16 * i / len(rows[-1])))))
                    for i, p in enumerate(rows[-1])]
        f.grid("socklace_" + side, rows, lace, side, 0, part="socks_" + side)
        P.trim(f, "socklace_line_" + side, rows[0], 0.0012, WSHADE, side, True, "socks_" + side)


# ===== 組み立て =====
# {
#   "責務": {"upper_wear": "ブラウスと襟と袖を作る"},
#   "処理": ["ブラウス", "襟のフリル", "左右の透ける袖"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    blouse(f)
    collar_frill(f)
    for s in (1, -1):
        sheer_sleeve(f, s)


# {
#   "責務": {"build": "黒ジャンパースカートと透け袖の服を組み立てる"},
#   "処理": ["ブラウス", "スカートと腰まわり", "肩ひもとリボン", "靴下と靴と髪のリボン", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 上半身 → スカートと腰まわり → 肩ひもとリボン
    upper_wear(f)
    bell = jumper_skirt(f)
    waist_frill(f)
    jumper_straps(f)
    neck_ribbon(f)
    front_ties(f)
    back_bow(f, bell)
    # 靴下、靴、髪のリボン。最後に陰を焼き込む
    lace_socks(f)
    T.shoes(f, color=(48, 44, 60), sole_color=(28, 24, 36), style="strap", accent=(96, 92, 120), sole_h=0.026,
            gloss=0.45)
    F.hair_bows(f, DEEP, size=0.034, tail=0.14)
    P.finish(f)
