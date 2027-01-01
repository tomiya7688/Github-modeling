# ===== このファイルの地図 =====
# 作る物: 肩を出した黒紺のフリルドレス、3 段スカートとリボン、腰帯、手首のフリル、首のひも、靴、ヘッドドレス、閉じた傘
# 呼ばれる順:
#   build
#     upper_wear → bodice → pintucks → chest_flounce → straps → off_sleeve / wrist_frill (左右) → choker
#     → skirt_tiers → skirt_bows → waist → (靴)
#     → headdress → umbrella_canopy → umbrella_handle (傘の 2 つは umbrella_frame を使う)
# 関数の役割:
#   upper_wear の中身 … 身頃と肩・腕・首
#   skirt_tiers / skirt_bows / waist … 下半身と腰
#   headdress … 頭
#   umbrella_* … 傘
# P は _preset_parts、A は _presetA_parts、F は _five_parts、N は _new3_parts (同じフォルダの共通部品)

# 参考画像プリセット: 肩を出した黒紺のフリルドレス、3段スカートとリボン、手首のフリル、ヘッドドレス、首のひも、閉じた傘。
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _presetA_parts as A
import _five_parts as F
import _new3_parts as N

NAME = "雨の日の黒紺フリルドレス"
ORDER = 331
NAVY, EDGE, DEEP = (58, 64, 92), (100, 110, 146), (30, 32, 50)
BLUE, LACE, SILVER = (84, 108, 166), (62, 60, 80), (208, 218, 236)
LOOK = ("cotton", NAVY, EDGE)
SHEER = ("cotton", (70, 76, 108), DEEP)


# ===== 身頃 =====
# {
#   "責務": {"bodice": "胸元を高い位置で閉じた、肩の出る身頃を作る"},
#   "処理": ["袖なしの身頃を水平に切る", "胸の谷を布で渡す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"edge": "胸元の縁の点列"}
# }
def bodice(f):
    edge = F.camisole_bodice(f, NAVY, "dress", hem_z=1.040)
    F.settle_chest(f)
    return edge


# {
#   "責務": {"pintucks": "身頃の前に細い縦のつまみ縫いを並べる"},
#   "処理": ["左右3本ずつ表面に線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def pintucks(f):
    # 身頃の前に、(x, 高さ) の 3 点を通る細い線を左右 3 本ずつ
    obs = [o for o in P.objs(f, "body") if o.name.endswith("_body")]
    for x in (-0.042, -0.026, -0.010, 0.010, 0.026, 0.042):
        N.surface_line(f, obs, "pintuck", [(x, 1.272), (x * 0.9, 1.200), (x * 0.72, 1.120)], 0.0011, EDGE, 0.0012,
                       part="trim")


# {
#   "責務": {"chest_flounce": "胸元の縁に沿って、前と後ろに下向きのフリルを重ねる"},
#   "処理": ["脇を除いた前後の範囲を取る", "レースと布の2枚を重ねる", "縁に小さな立ちフリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "edge": "胸元の縁の点列"},
#   "戻り値": []
# }
def chest_flounce(f, edge):
    # 胸元の縁の小さな立ちフリル
    F.neckline_frill(f, "necktop", edge, LOOK, width=0.011)
    for name, front in (("front", 1), ("back", -1)):
        # 前 (front=1) と後ろ (-1) ごとに、脇を除いた縁の点を左から右へ並べる
        part = [p for p in edge if (p.y - f.cy) * front > 0 and abs(p.x) < 0.108]
        part.sort(key=lambda p: p.x)
        outs = [Vector((p.x * 2.0, p.y - f.cy, 0)).normalized() for p in part]
        # 透ける長いレースと、短い布の 2 枚を重ねて垂らす
        for k, (width, lift, look) in enumerate(((0.050, 0.0030, SHEER), (0.036, 0.0046, LOOK))):
            path = [p + o * lift + Vector((0, 0, -0.001)) for p, o in zip(part, outs)]
            P.W.ruffle(f, "flounce_%s%d" % (name, k), path, [o * 0.30 + Vector((0, 0, -1)) for o in outs], outs,
                       width, 13, look, "torso", depth=0.12, part="trim", lobe=0.10)


# ===== 肩ひもと袖 =====
# {
#   "責務": {"straps": "胸元から肩を越える、縁にフリルのある細い肩ひもを作る"},
#   "処理": ["左右の肩ひもを通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def straps(f):
    for s in (1, -1):
        N.cover_strap(f, "strap_%d" % (s + 1), s, 0.019, DEEP, LOOK, 0.012)


# {
#   "責務": {"off_sleeve": "肩を出して二の腕に掛かる、2段のフリル袖と青いリボンを作る"},
#   "処理": ["二の腕に帯を巻く", "長さの違うフリルを2枚重ねる", "レースをのぞかせ、縁と外側にリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def off_sleeve(f, s):
    side = "R" if s > 0 else "L"
    # 二の腕に帯を巻く
    rows, radial = N.arm_rows(f, s, (0.150, 0.170, 0.190), lambda t, a: 0.0042)
    f.grid("offband_" + side, rows, P.cloth(f, "cotton", NAVY), "arm", 0.0006, part="sleeve_" + side)
    # レース → 下のフリル → 上のフリル → 上向きのフリル。後の物ほど少し外へ浮かせる
    N.arm_frill(f, "offlace", s, rows[1], radial, 0.070, ("cotton", LACE, DEEP), flare=0.46, part="sleeve_" + side)
    lifted = [p + d * 0.0016 for p, d in zip(rows[1], radial)]
    N.arm_frill(f, "offlow", s, lifted, radial, 0.058, LOOK, flare=0.56, part="sleeve_" + side)
    lifted = [p + d * 0.0034 for p, d in zip(rows[0], radial)]
    N.arm_frill(f, "offup", s, lifted, radial, 0.038, LOOK, flare=0.70, part="sleeve_" + side)
    N.arm_frill(f, "offtop", s, rows[0], radial, 0.016, LOOK, flare=0.55, back=True, part="sleeve_" + side)
    # 帯の縁に青い線、外側の一番目立つ点に青いリボン
    P.trim(f, "offband_line_" + side, [p + d * 0.0030 for p, d in zip(rows[0], radial)], 0.0030, BLUE, "arm", True,
           "cuff_" + side)
    top = max(rows[1], key=lambda p: p.z + p.y * 0.6)
    N.arm_bow(f, "offbow", s, top + Vector((0, 0.006, 0.012)), 0.030, P.cloth(f, "satin", BLUE), tail=0.060)


# ===== 首のひも =====
# {
#   "責務": {"choker": "首のひもと、前の結び目から垂れる細い2本のひもを作る"},
#   "処理": ["首に一周させる", "小さな蝶結びを作る", "胸元へ長いひもを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def choker(f):
    # 首を一周させて、前に蝶結び
    ring, _ = A.neck_ring(f, 1.428, 0.0016)
    P.trim(f, "choker", ring, 0.0042, DEEP, "torso", True, "collar")
    p = max(ring, key=lambda q: q.y) + Vector((0, 0.003, 0))
    P.big_bow(f, "chokerbow", p, (0, 1, 0.1), 0.021, P.cloth(f, "satin", DEEP), "torso", part="collar")
    lay = T.layer(f, P.objs(f, "body", "trim"))
    # 結び目から左右に細いひもを胸へ垂らす
    for s in (1, -1):
        path = [p + Vector((s * 0.003, 0.001, -0.004))]
        for k, (x, z) in enumerate(((0.006, 1.385), (0.010, 1.365), (0.013, 1.345), (0.016, 1.328),
                                    (0.019, 1.318))):
            path.append(lay(Vector((s * x, 0.3, f.z(z))), 0.0048 + 0.0008 * (s > 0)))
        P.trim(f, "chokertail", P.W.smooth_points(f.V.resample(path, 30), 3), 0.0022, DEEP, "torso", part="collar")


# ===== 3 段スカート =====
# {
#   "責務": {"skirt_tiers": "裾に黒いレースがのぞく3段のフリルスカートを作る"},
#   "処理": ["下の段とレース", "中の段", "上の段", "各段の裾にフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"bell": "輪を返す関数", "hems": "下の段と中の段の裾の輪"}
# }
def skirt_tiers(f):
    bell = P.skirt_bell(f, 1.055, 0.710, 0.262, 0.222, power=0.66)
    hems = []
    # (裾の形の範囲, 浮き, 波) を下の段から順に指定して張る。上の段ほど外に浮かせる
    for k, (span, lift, wave) in enumerate((((0.56, 0.94), 0.000, (22, 0.010)), ((0.28, 0.70), 0.014, (19, 0.011)),
                                            ((0.0, 0.42), 0.027, (17, 0.010)))):
        rows = P.skirt_tier(f, "skirt_tier%d" % k, bell, span, P.cloth(f, "cotton", NAVY),
                            EDGE, lift=lift, wave=wave, part="hem" if k == 0 else "skirt")
        ring, outs = rows[-1], bell(span[1])[1]
        # 一番下の段だけ黒いレースをのぞかせる
        if k == 0:
            P.lace_ring(f, "skirt_lace", [p + Vector((0, 0, -0.012)) for p in ring], outs, 0.040, LACE, spread=0.3)
        # 各段の裾にフリル。下と中の段の裾の輪は、リボンの位置に使うので返す
        P.ring_frill(f, "tierfrill%d" % k, [p + Vector((0, 0, 0.004)) for p in ring], outs, 0.032, LOOK, 34,
                     spread=0.45, lift=0.0016)
        hems.append(ring)
    return bell, hems[:2]


# ===== リボンと腰帯 =====
# {
#   "責務": {"skirt_bows": "段の裾に、垂れのある黒いリボンを散らす"},
#   "処理": ["中の段と下の段の前後の位置にリボンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hems": "下の段と中の段の裾の輪"},
#   "戻り値": []
# }
def skirt_bows(f, hems):
    low, mid = hems
    n = len(low)
    # 段ごとに、一周の中の割合 (shares) の位置へリボンを置く
    for ring, shares in ((mid, (0.085, 0.915, 0.36, 0.64)), (low, (0.21, 0.79, 0.5))):
        for share in shares:
            p = ring[int(n * share) % n]
            out = Vector((p.x, p.y - f.cy, 0)).normalized()
            P.big_bow(f, "skirtbow", p + out * 0.013 + Vector((0, 0, 0.014)), out + Vector((0, 0, 0.2)), 0.034,
                      P.cloth(f, "satin", DEEP), f.skirt_weights, tail=0.062, part="hem", hang=True)


# {
#   "責務": {"waist": "腰帯と、後ろの大きなリボンと長い垂れ、前の小さなリボンを作る"},
#   "処理": ["帯を張る", "背中にリボンを結ぶ", "脇に青いひもを垂らす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "bell": "輪を返す関数"},
#   "戻り値": []
# }
def waist(f, bell):
    # 腰帯を張り、背中の中央に大きなリボン
    P.waist_belt(f, "waistband", bell, 1.105, P.cloth(f, "cotton", DEEP), EDGE)
    obs = P.objs(f, "body", "skirt", "hem", "sash")
    tree = P.W.surface_tree(obs)
    lay = T.layer(f, obs)
    c = lay(Vector((0.0, -0.3, f.z(1.085))), 0.012)
    P.big_bow(f, "backbow", c, (0, -1, 0.1), 0.115, P.cloth(f, "satin", NAVY), f.skirt_weights, tail=0.27,
              tree=tree, part="sash", hang=True)
    # 左右の後ろ寄りに、青いひもを長く垂らす
    for s in (1, -1):
        pts = [P.W.outside(f, tree, lay(Vector((s * (0.070 + 0.05 * t), 0.3, f.z(1.070 - 0.27 * t))),
                                        0.014), 0.014)
               for t in (i / 24 for i in range(25))]
        P.trim(f, "waistribbon", P.W.smooth_points(pts, 4), 0.0055, BLUE, f.skirt_weights, part="sash", hang=True)


# ===== 手首 =====
# {
#   "責務": {"wrist_frill": "手首に巻く、レースと2重フリルの付け袖と青いリボンを作る"},
#   "処理": ["手首に帯を巻く", "手側と腕側へフリルを開く", "レースを重ねる", "外側にリボンを留める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def wrist_frill(f, s):
    side = "R" if s > 0 else "L"
    # 手首に帯を巻き、手の側へレースと 2 枚、腕の側 (back) へ 1 枚のフリルを開く
    rows, radial = N.arm_rows(f, s, (0.466, 0.484, 0.500), lambda t, a: 0.0030)
    f.grid("wristband_" + side, rows, P.cloth(f, "cotton", NAVY), "arm", 0.0005, part="cuff_" + side)
    N.arm_frill(f, "wristlace", s, rows[2], radial, 0.033, ("cotton", LACE, DEEP), flare=0.75)
    N.arm_frill(f, "wristlow", s, [p + d * 0.0012 for p, d in zip(rows[2], radial)], radial, 0.022, LOOK,
                flare=0.95)
    N.arm_frill(f, "wristup", s, rows[0], radial, 0.026, LOOK, flare=0.80, back=True)
    # 外側に青いリボン
    top = max(rows[1], key=lambda p: p.z + p.y * 0.6)
    N.arm_bow(f, "wristbow", s, top + Vector((0, 0.004, 0.007)), 0.022, P.cloth(f, "satin", BLUE), tail=0.040)


# ===== 頭飾り =====
# {
#   "責務": {"headdress": "レースを重ねた幅のあるヘッドドレスと青いリボンを作る"},
#   "処理": ["フリル2列と帯と両脇のリボンを作る", "後ろに黒いレースを足す", "右のリボンに銀の飾りを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def headdress(f):
    # 共通のヘッドドレスの後ろに黒いレースを足し、右のリボンに銀の飾りを下げる
    ends = P.headdress(f, LOOK, DEEP, BLUE)
    pts, dirs = P.head_arc(f, tilt=0.10, span=66, gap=0.004)
    P.ruffle(f, "hd_lace", pts, [d + Vector((0, -0.75, 0)) for d in dirs], [Vector((0, 1, 0))] * len(pts),
             0.046, 21,
             ("cotton", LACE, DEEP), lambda p: T.HEADW, depth=0.16, part="trim", lobe=0.14)
    f.button("hd_jewel", ends[1] + Vector((0.008, 0.040, -0.022)), Vector((0.4, 1, 0)), 0.0060,
             f.mat(SILVER, gloss=1.0), lambda p: T.HEADW)


# ===== 傘 =====
# {
#   "責務": {"umbrella_frame": "右手に持つ傘の握り位置と軸の向きを返す"},
#   "処理": ["手の骨の少し先を握りにする", "腕の外への開きを打ち消して下を向く軸にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": ["握りの位置", "軸の向き", "直交軸1", "直交軸2"]
# }
def umbrella_frame(f):
    # 握りの位置 grip は右手の骨の少し先、axis は傘の軸の向き。u, v は軸に直角な 2 方向
    grip = f.arm.data.bones["J_Bip_R_Hand"].head_local + Vector((0.050, 0.012, -0.020))
    axis = Vector((1.0, 0.30, -0.17)).normalized()
    u = axis.orthogonal().normalized()
    return grip, axis, u, axis.cross(u)


# {
#   "責務": {"umbrella_canopy": "たたんだ傘の布を、縦ひだと黒いレース縁と留め帯で作る"},
#   "処理": ["軸に沿う紡錘形にひだを付ける", "手元側の縁にレースを垂らす", "帯を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def umbrella_canopy(f):
    grip, axis, u, v = umbrella_frame(f)
    # 傘は右手の骨だけで動かす
    hand = lambda p: {"J_Bip_R_Hand": 1.0}
    rows = []
    # (握りからの距離, 太さ, ひだの深さ) の 6 か所で、8 山のひだがある輪を作る
    for dist, r, fold in ((0.120, 0.031, 0.30), (0.17, 0.042, 0.34), (0.28, 0.038, 0.30), (0.42, 0.028, 0.26),
                          (0.50, 0.015, 0.16), (0.56, 0.005, 0.04)):
        rows.append([grip + axis * dist + (u * math.cos(a) + v * math.sin(a)) * r * (1 + fold * math.sin(8 * a))
                     for a in (2 * math.pi * i / 64 for i in range(64))])
    f.grid("umbrella", rows, P.cloth(f, "satin", NAVY), hand, 0.0009, part="other")
    # 手元側の縁にレースを垂らし、途中に留め帯を巻く
    outs = [(p - (grip + axis * 0.120)).normalized() for p in rows[0]]
    f.frill("umbrella_lace", rows[0], [o * 0.45 - axis for o in outs], outs, 0.030, None, hand, pleats=16,
            lace=EDGE)
    f.tube("umbrella_tie", [grip + axis * 0.36 + (u * math.cos(a) + v * math.sin(a)) * 0.040
                            for a in (2 * math.pi * i / 32 for i in range(32))], 0.0030, f.mat(DEEP), hand,
                            closed=True)


# {
#   "責務": {"umbrella_handle": "傘の軸と曲がった持ち手と石突きを作る"},
#   "処理": ["握りの手前を曲げた管にする", "軸を通す", "先端を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def umbrella_handle(f):
    grip, axis, _, _ = umbrella_frame(f)
    hand = lambda p: {"J_Bip_R_Hand": 1.0}
    down = Vector((0, 1, 0))
    # 持ち手の曲がり (U 字) の点を作る
    hook = [grip - axis * (0.040 + 0.024 * math.sin(a)) + down * 0.024 * (1 - math.cos(a))
            for a in (math.pi * 1.1 * i / 14 for i in range(15))]
    # 持ち手 → 軸 → 先端の順に管を置く
    f.tube("umbrella_hook", hook[::-1] + [grip], 0.0064, f.mat(DEEP, gloss=0.6), hand)
    f.tube("umbrella_shaft", [grip - axis * 0.01, grip + axis * 0.58], 0.0038, f.mat(SILVER, gloss=0.8), hand)
    f.tube("umbrella_tip", [grip + axis * 0.56, grip + axis * 0.62], 0.0050, f.mat(DEEP, gloss=0.6), hand)


# ===== 組み立て =====
# {
#   "責務": {"upper_wear": "身頃と肩まわりと首を作る"},
#   "処理": ["身頃", "つまみ縫い", "胸元のフリル", "肩ひも", "左右の袖と手首", "首のひも"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def upper_wear(f):
    # 身頃まわり → 左右の袖と手首 → 首
    edge = bodice(f)
    pintucks(f)
    chest_flounce(f, edge)
    straps(f)
    for s in (1, -1):
        off_sleeve(f, s)
        wrist_frill(f, s)
    choker(f)


# {
#   "責務": {"build": "雨の日の黒紺フリルドレスを組み立てる"},
#   "処理": ["上半身", "スカート", "腰まわり", "靴", "頭飾り", "傘", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    upper_wear(f)
    # スカートとリボンと腰帯
    bell, hems = skirt_tiers(f)
    skirt_bows(f, hems)
    waist(f, bell)
    # 靴、ヘッドドレス、傘。最後に陰を焼き込む
    T.shoes(f, color=(44, 44, 64), sole_color=(24, 24, 36), style="strap", accent=BLUE, sole_h=0.032, gloss=0.5)
    headdress(f)
    umbrella_canopy(f)
    umbrella_handle(f)
    P.finish(f)
