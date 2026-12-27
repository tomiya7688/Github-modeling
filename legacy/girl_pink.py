"""薄ピンクの長髪・黒ハイウエストスカートの女の子。
blender -b --factory-startup --python-exit-code 1 --python girl_pink.py [-- --only front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os

import bpy

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_common as gc
import mmd_base as mb

V, TAU = gc.V, gc.TAU
OUT = os.path.join(gc.HERE, "output", "mmd", "pink")

# 体型は服を着た参考画像の輪郭に合わせる
SIZES = mb.BodyParams(height=1.52, underbust=0.96, bust=1.16, waist=0.95, hips=1.04, thigh_upper=1.08)

POSE = {
    # キャラの右手 (画面左): 体の横で軽く開く
    "R": {"arm": [(-0.112, 0.008, 1.158), (-0.205, 0.014, 0.975), (-0.268, -0.030, 0.815)],
          "hand_dir": (-0.62, -0.20, -0.76), "palm": (0.70, -0.20, -0.62), "curl": 0.28},
    # キャラの左手 (画面右): 顔の横でスマホを持つ
    "L": {"arm": [(0.112, 0.008, 1.158), (0.212, -0.040, 1.040), (0.190, -0.125, 1.180)],
          "hand_dir": (-0.62, -0.05, 0.78), "palm": (0.05, 1.0, 0.10), "curl": 0.45},
}


# {
#   "責務": {"materials": "ピンクの衣装で使うマテリアルを作る"},
#   "処理": ["色ごとにトゥーンマテリアルを作る"],
#   "引数": {},
#   "戻り値": {"m": "名前→マテリアルの辞書"}
# }
def materials():
    T = mb.toon
    return dict(blouse=T("PinkBlouse", (246, 204, 222), (214, 160, 192), edge=0.05),
                trim=T("PinkTrim", (253, 224, 236), (222, 175, 204), edge=0.05),
                black=T("BlackCloth", (58, 50, 68), (36, 30, 46), edge=0.15),
                frill=T("BlackFrill", (80, 68, 90), (50, 42, 62), edge=0.10),
                ribbon=T("BlackRibbon", (44, 34, 50), (26, 20, 34), edge=0.2),
                lace=T("Lace", (22, 16, 28), (14, 10, 20)),
                sock=T("BlackSock", (54, 46, 62), (34, 28, 44), edge=0.05),
                gem=T("Gem", (232, 60, 170), (170, 30, 130), edge=0.2),
                silver=T("Silver", (236, 232, 240), (180, 174, 196)),
                shoe=T("PinkShoeBlack", (50, 40, 56), (30, 24, 38), edge=0.2))


# {
#   "責務": {"outfit": "衣装だけを作る (素体は変えない)"},
#   "処理": ["ブラウス・スカート・袖・靴下・靴の順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": []
# }
def outfit(b):
    m = materials()
    blouse(b, m)
    skirt(b, m)
    sleeves(b, m)
    socks(b, m)
    gc.shoes(b, m["shoe"], m["lace"])


mb.register_outfit("pink", outfit)


# ====================================================================
# ブラウス
# ====================================================================
# {
#   "責務": {"blouse_body": "ブラウスの身頃を作る"},
#   "処理": ["素体の表面から胴の範囲を切り出す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def blouse_body(b, m):
    mb.skin_layer(b, "Blouse", m["blouse"], 0.93, 1.222, off=0.0060, x_max=0.146 * b.params.shoulder)


# {
#   "責務": {"collar": "襟と首まわりのフリルを作る"},
#   "処理": ["平たい襟を切り出す", "首の輪の筒を作る", "下向きのフリルを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def collar(b, m):
    mb.skin_layer(b, "CollarFlat", m["trim"], 1.183, 1.224, off=0.0100, x_max=0.072)
    angs = [TAU * i / 48 for i in range(48)]
    neck = [b.p(0.0315 * math.sin(a), -0.0315 * math.cos(a) + 0.009, 1.226) for a in angs]
    mb.tube("Collar", neck + neck[:1], 0.0058, m["trim"], rb=0.005, up=(0, 0, 1), segs=12, n=64)
    mb.frill(neck, [V((math.sin(a) * 0.9, -math.cos(a) * 0.9, -0.62)) for a in angs], m["trim"],
             length=0.022, waves=18, amp=0.003, closed=True, normal=(0, 0, 1))


# {
#   "責務": {"placket": "前立てと左右のフリルを作る"},
#   "処理": ["胸の中心線に帯を置く", "両脇にフリルを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def placket(b, m):
    zs = (1.145, 1.11, 1.075, 1.045, 1.02)
    front = [b.torso_point(z, 0.0, 0.0100) for z in zs]
    mb.ribbon(front, 0.011, m["trim"], notch=False, name="Placket")
    for s in (-1, 1):
        mb.frill([p + V((s * 0.012, 0.000, 0)) for p in front], (s, -0.25, 0), m["trim"],
                 length=0.018, waves=11, amp=0.004, normal=(0, -1, 0))


# {
#   "責務": {"buttons": "前ボタンを作る"},
#   "処理": ["高さごとに短い円柱を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def buttons(b, m):
    for z in (1.115, 1.083, 1.051):
        p = b.torso_point(z, 0, 0.014)
        mb.tube("Button", [p, p + V((0, -0.004, 0))], 0.0048, m["lace"], segs=12, n=8)


# {
#   "責務": {"chest_gem": "胸元の宝石と台座を作る"},
#   "処理": ["台座と石を同じ形の輪で作る"],
#   "引数": {"m": "名前→マテリアルの辞書", "g": "宝石の中心"},
#   "戻り値": []
# }
def chest_gem(m, g):
    angs = [TAU * i / 48 for i in range(48)]
    for name, mat, r, d in (("GemRim", m["silver"], 0.015, 0.0), ("Gem", m["gem"], 0.011, -0.004)):
        rings = [[g + V((r * s * math.cos(a), d - 0.006 * (1 - s), r * 1.3 * s * math.sin(a)))
                  for a in angs] for s in (1.0, 0.75, 0.3)]
        mb.loft(name, rings, mat)


# {
#   "責務": {"chest_ribbon": "胸元の黒リボンと宝石を作る"},
#   "処理": ["蝶結びを置く", "中央に宝石を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def chest_ribbon(b, m):
    p = b.torso_point(1.162, 0, 0.022)
    mb.bow(p, 0.052, m["ribbon"], tail_len=1.0)
    chest_gem(m, p + V((0, -0.016, 0.002)))


# {
#   "責務": {"blouse": "ブラウス一式を作る"},
#   "処理": ["身頃・襟・前立て・ボタン・胸リボンの順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def blouse(b, m):
    blouse_body(b, m)
    collar(b, m)
    placket(b, m)
    buttons(b, m)
    chest_ribbon(b, m)


# ====================================================================
# スカート
# ====================================================================
# {
#   "責務": {"waist": "ハイウエストのコルセット部分と縁を作る"},
#   "処理": ["帯を巻く", "上下の縁に細い筒を回す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def waist(b, m):
    gc.band_loft(b, "Waist", 0.925, 1.028, 0.0135, m["black"])
    for z in (0.927, 1.026):
        ring = b.torso_ring(z, 0.0150, 64)
        mb.tube("WaistTrim", ring + ring[:1], 0.0030, m["frill"], segs=8, n=96, up=(0, 0, 1))


# {
#   "責務": {"lacing": "コルセット正面の編み上げ (X 字とはと目) を作る"},
#   "処理": ["左右それぞれ斜めのひもを渡す", "はと目を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def lacing(b, m):
    zs = [1.018, 0.996, 0.974, 0.952]
    for s in (-1, 1):
        for z0, z1 in zip(zs, zs[1:]):
            mb.tube("LaceX", [b.torso_point(z0, -0.34 * s, 0.0175), b.torso_point((z0 + z1) / 2, 0, 0.0185),
                              b.torso_point(z1, 0.34 * s, 0.0175)], 0.0021, m["lace"], segs=8, n=12)
        for z in zs:
            p = b.torso_point(z, 0.34 * s, 0.0165)
            mb.tube("Eyelet", [p, p + V((0, -0.004, 0))], 0.0038, m["silver"], segs=10, n=6)


# {
#   "責務": {"lacing_bow": "編み上げの下の蝶結びと垂れひもを作る"},
#   "処理": ["結び目を置く", "左右に垂れひもを下げる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def lacing_bow(b, m):
    p = b.torso_point(0.955, 0, 0.022)
    mb.bow(p, 0.027, m["lace"], tails=False)
    for s in (-1, 1):
        mb.ribbon([p, p + V((s * 0.018, -0.022, -0.045)), p + V((s * 0.040, -0.040, -0.115))],
                  [0.0032, 0.0036, 0.0045], m["lace"])


# {
#   "責務": {"shoulder_strap": "片側の肩ひもと外側の黒いフリルを作る"},
#   "処理": ["前から肩を越えて背中までの点を取る", "ひもとフリルを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "s": "左右の符号"},
#   "戻り値": []
# }
def shoulder_strap(b, m, s):
        # {
        #   "責務": {"at": "この肩ひも側の胴の表面の点を返す"},
        #   "処理": ["角度を左右に反転して胴の点を取る"],
        #   "引数": {"z": "高さ", "ang": "正面からの角度", "off": "肌や服の面からの浮き"},
        #   "戻り値": {"p": "表面の点"}
        # }
    def at(z, ang, off):
        return b.torso_point(z, s * ang, off)
    pts = [at(1.020, 0.62, 0.0150), at(1.085, 0.66, 0.0150), at(1.135, 0.72, 0.0150),
           at(1.175, 0.85, 0.0155), b.p(s * 0.076 * b.params.shoulder, 0.006, 1.212),
           at(1.175, math.pi - 0.75, 0.0150), at(1.10, math.pi - 0.62, 0.0140),
           at(1.020, math.pi - 0.62, 0.0140)]
    mb.tube("Strap", pts, 0.0095, m["black"], rb=0.0030, up=(1, 0, 0), segs=12, n=60)
    path = [p + V((s * 0.008, 0, 0)) for p in pts[1:7]]
    dirs = [V((s, -0.45, -0.1)), V((s, -0.4, 0.05)), V((s * 0.9, -0.3, 0.5)),
            V((s * 0.8, 0, 0.75)), V((s * 0.9, 0.3, 0.5)), V((s, 0.45, -0.05))]
    mb.frill(path, dirs, m["black"], length=0.038, waves=12, amp=0.008, normal=(0, -1, 0))


# {
#   "責務": {"flare_skirt": "フレアスカートと裾フリルを作る"},
#   "処理": ["裾の輪を作る", "本体を張って影を塗る", "裾にフリルを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": {"rings": "スカートの輪"}
# }
def flare_skirt(b, m):
    rings = gc.skirt_rings(b, 0.935, 0.690, 0.295, 0.014, 0.100, power=0.70, folds=12,
                           sway=(0.040, 0.0))
    ob = mb.loft("Skirt", rings, m["black"], cap=False)
    gc.paint_folds(ob, rings, mb.toon("BlackFold", (38, 30, 48), (26, 20, 34)), 12)
    mb.apply_solidify(ob, 0.003)
    gc.hem_frill(rings, 0.040, 0.011, 34, m["frill"])
    return rings


# {
#   "責務": {"petticoat": "スカートの下のペチコートを作る"},
#   "処理": ["少し内側の輪を張る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def petticoat(b, m):
    under = gc.skirt_rings(b, 0.930, 0.672, 0.265, 0.008, 0.06, folds=12, sway=(0.022, 0.0))
    mb.apply_solidify(mb.loft("Petticoat", under, m["ribbon"], cap=False), 0.002)


# {
#   "責務": {"skirt": "腰から下の一式を作る"},
#   "処理": ["腰帯・編み上げ・蝶結び・肩ひも・スカート・ペチコートの順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def skirt(b, m):
    waist(b, m)
    lacing(b, m)
    lacing_bow(b, m)
    for s in (-1, 1):
        shoulder_strap(b, m, s)
    flare_skirt(b, m)
    petticoat(b, m)


# ====================================================================
# 袖と靴下
# ====================================================================
# {
#   "責務": {"long_sleeve": "片腕の長袖を作る"},
#   "処理": ["腕に沿う袖を作り袖口側にしわを付ける"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "side": "左右 (-1: キャラの右, 1: 左)"},
#   "戻り値": []
# }
def long_sleeve(b, m, side):
    gc.sleeve(b, side, [(0.06, 0.007), (0.35, 0.009), (0.75, 0.007), (1.0, 0.010),
                        (1.30, 0.012), (1.58, 0.021), (1.76, 0.017), (1.86, 0.004)],
              m["blouse"], ripple=0.05)


# {
#   "責務": {"cuff_ribbon": "片腕の袖口の黒いひもリボンを作る"},
#   "処理": ["手首にひもを回す", "外側に蝶結びを置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "side": "左右 (-1: キャラの右, 1: 左)"},
#   "戻り値": []
# }
def cuff_ribbon(b, m, side):
    r, p, d = gc.arm_ring(b, side, 1.82, b.arm_radius(1.82) + 0.010 * b.k)
    mb.tube("CuffBand", r + r[:1], 0.0028, m["lace"], segs=8, n=64, up=d)
    out = V((side * 0.55, -1, 0.1))
    out = (out - d * out.dot(d)).normalized()
    q = p + out * (b.arm_radius(1.82) + 0.016 * b.k)
    mb.bow(q, 0.022, m["lace"], normal=out, up=-d, tail_len=1.9)


# {
#   "責務": {"sleeves": "左右の袖一式を作る"},
#   "処理": ["袖・袖口フリル・ひもリボンの順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def sleeves(b, m):
    for side in (-1, 1):
        long_sleeve(b, m, side)
        gc.cuff_frill(b, side, 1.855, 0.004, m["trim"], length=0.030, waves=11)
        cuff_ribbon(b, m, side)


# {
#   "責務": {"socks": "靴下を作る"},
#   "処理": ["脚の表面から切り出す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def socks(b, m):
    mb.skin_layer(b, "Sock", m["sock"], 0.0, 0.668)     # 上端はスカートの内側


# ====================================================================
# 髪
# ====================================================================
# {
#   "責務": {"front_hair": "ピンクの前髪を作る"},
#   "処理": ["房の表を gc.bangs に渡す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル"},
#   "戻り値": []
# }
def front_hair(b, head, hair):
    gc.bangs(b, head, hair, [
        (-58, 0.20, 0.018, -34), (-44, 0.40, 0.022, -20), (-28, 0.55, 0.022, -6),
        (-14, 0.545, 0.018, 8), (-1, 0.43, 0.015, 14), (-9, 0.50, 0.010, 16),
        (12, 0.57, 0.019, 18), (27, 0.585, 0.021, 24), (41, 0.47, 0.022, 28),
        (55, 0.30, 0.019, 36)])


# {
#   "責務": {"wind_locks": "風になびく房 (キャラの右へ広がる) を作る"},
#   "処理": ["表の1行ごとに頭から流れる先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair2": "長い髪のマテリアル", "hair3": "毛先のマテリアル"},
#   "戻り値": []
# }
def wind_locks(b, head, hair2, hair3):
    for i, (ex, ez, w) in enumerate(((0.40, 0.90, 0.030), (0.36, 0.76, 0.034), (0.31, 0.66, 0.030),
                                     (0.45, 1.02, 0.018), (0.27, 0.60, 0.026))):
        S = lambda u, deg, off: gc.surf(b, head, u, deg, off)
        deg = -115 - 9 * i
        pts = [S(0.88, deg, 0.008), S(0.50, deg, 0.018), S(0.18, deg - 10, 0.018),
               b.p(-0.135 - 0.01 * i, 0.095, 1.150), b.p(-0.22 - 0.01 * i, 0.125, 1.01),
               b.p(-(0.22 + ex) / 2, 0.14, (1.01 + ez) / 2), b.p(-ex, 0.12, ez)]
        mb.strand(pts, w * b.hk, hair2 if i % 2 else hair3, center=head.center, thick=w * 0.34,
                  n=56, profile=[0.3, 0.75, 1.0, 0.9, 0.7, 0.4, 0.02], wave=0.038, waves=1.7,
                  phase=i * 1.3, depth_wave=0.022, name="Wind")


# {
#   "責務": {"side_tail": "片側 (キャラの右) の結んだ髪を作る"},
#   "処理": ["表の1行ごとに結び目から毛先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル", "tie": "結び目の位置"},
#   "戻り値": []
# }
def side_tail(b, hair, hair2, tie):
    core = V((-0.14, 0.05, 1.2))
    locks = [  # (中間x, 中間z, 毛先x, 毛先y, 毛先z, 半幅, 位相)
        (0.200, 1.215, 0.300, 0.020, 0.860, 0.030, 0.0),
        (0.215, 1.180, 0.350, 0.060, 0.930, 0.024, 1.4),
        (0.180, 1.170, 0.245, -0.010, 0.920, 0.024, 2.6),
        (0.225, 1.240, 0.395, 0.030, 1.050, 0.017, 3.7),
        (0.185, 1.140, 0.280, 0.080, 0.790, 0.028, 4.9)]
    for j, (mx, mz, ex, ey, ez, w, ph) in enumerate(locks):
        pts = [tie + V((0.012, 0, 0.004)),
               tie + V((-0.040, 0.004 * j, 0.020 - 0.004 * j)),
               tie + V((-0.078, 0.006 * j - 0.01, -0.030)),
               b.p(-mx, 0.035, mz),
               b.p(-(mx + ex) / 2 - 0.01, (0.035 + ey) / 2, (mz + ez) / 2),
               b.p(-ex, ey, ez)]
        mb.strand(pts, w * b.hk, hair if j % 2 == 0 else hair2, center=core, thick=w * 0.36,
                  n=56, profile=[0.25, 0.75, 1.0, 0.95, 0.75, 0.45, 0.02], wave=-0.022,
                  waves=1.8, phase=ph, depth_wave=0.018, name="Tail")


# {
#   "責務": {"ahoge": "アホ毛を作る"},
#   "処理": ["頭頂から短い房を立てる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル"},
#   "戻り値": []
# }
def ahoge(b, head, hair):
    S = lambda *a: gc.surf(b, head, *a)
    mb.strand([S(0.975, 0, 0.012), S(1.0, -10, 0.040), S(0.93, -45, 0.052)], 0.004, hair,
              center=head.center, profile=[0.8, 1.0, 0.6, 0.02], n=16)


# {
#   "責務": {"hair_ribbon": "結び目の黒いリボンを作る"},
#   "処理": ["蝶結びを置く", "2本の垂れを下げる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "tie": "結び目の位置"},
#   "戻り値": []
# }
def hair_ribbon(b, tie):
    rib = mb.toon("HairRibbon", (50, 38, 56), (28, 20, 36), edge=0.2)
    p = tie + V((-0.020, -0.032, 0.008))
    n = V((-0.42, -0.9, 0.08)).normalized()
    with mb.group("Acc"):
        mb.bow(p, 0.064 * b.hk, rib, normal=n, up=(-0.22, 0, 1), tails=False)
        for dx, ex, ez, w in ((-0.015, -0.040, -0.200, 0.011), (0.012, 0.022, -0.165, 0.010)):
            mb.ribbon([p + n * 0.004, p + V((dx - 0.012, -0.010, -0.070)),
                       p + V((ex, -0.004, ez))], [w * 0.6, w, w * 1.1], rib, normal=n)


# {
#   "責務": {"hairdo": "髪全体を作る"},
#   "処理": ["地肌を覆う", "前髪・頭頂・横・後ろ・なびく房を作る", "結んだ髪・アホ毛・リボンを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル", "hair3": "毛先のマテリアル"},
#   "戻り値": []
# }
def hairdo(b, head, hair, hair2, hair3):
    h = b.head_h
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.45, back=0.14)
    front_hair(b, head, hair)
    gc.crown(b, head, hair)
    gc.side_locks(b, head, hair, ends=(1.03, 1.04), thin=hair2)
    gc.back_hair(b, head, [hair2, hair2, hair3], zend=0.66, drift=-0.15, spread=1.08, seed=3,
                 wave=0.040, puff=0.028)
    wind_locks(b, head, hair2, hair3)
    tie = V((-0.455 * h, 0.02 * h, b.chin_z + 0.780 * h))
    side_tail(b, hair, hair2, tie)
    ahoge(b, head, hair)
    hair_ribbon(b, tie)


# ====================================================================
# スマホ
# ====================================================================
# {
#   "責務": {"rrect": "角丸長方形の輪を作る"},
#   "処理": ["4つの角を円弧でつなぐ"],
#   "引数": {"c": "中心", "rt": "右向き", "up": "上向き", "face": "画面の向き", "w": "半分の幅", "hh": "半分の高さ", "r": "角の半径", "off": "厚み方向のずれ"},
#   "戻り値": {"ring": "頂点の輪"}
# }
def rrect(c, rt, up, face, w, hh, r, off):
    ring = []
    for cx, cz, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(9):
            a = math.radians(a0 + i * 90 / 8)
            ring.append(c + rt * (cx * (w - r) + r * math.cos(a))
                        + up * (cz * (hh - r) + r * math.sin(a)) + face * off)
    return ring


# {
#   "責務": {"camera_plate": "背面のカメラ台を作る"},
#   "処理": ["角の丸い正方形の板を作る"],
#   "引数": {"base": "台の中心", "rt": "右向き", "up": "上向き", "face": "面の向き", "body": "本体のマテリアル"},
#   "戻り値": []
# }
def camera_plate(base, rt, up, face, body):
    mb.loft("PhoneCam", [[base + face * o + rt * (0.017 * math.copysign(abs(math.cos(a)) ** 0.5, math.cos(a)))
                          + up * (0.017 * math.copysign(abs(math.sin(a)) ** 0.5, math.sin(a)))
                          for a in (TAU * i / 40 for i in range(40))] for o in (0.0040, 0.0062)], body)


# {
#   "責務": {"camera_lenses": "カメラのレンズ3個を作る"},
#   "処理": ["枠とガラスを重ねて置く"],
#   "引数": {"base": "カメラ台の中心", "rt": "右向き", "up": "上向き", "face": "面の向き", "dark": "枠のマテリアル", "lens": "ガラスのマテリアル"},
#   "戻り値": []
# }
def camera_lenses(base, rt, up, face, dark, lens):
    for dx, dz in ((0.008, 0.008), (0.008, -0.008), (-0.007, 0.0)):
        p = base + rt * dx + up * dz
        mb.tube("PhoneLensRim", [p + face * 0.005, p + face * 0.0085], 0.0068, dark, segs=20, n=6)
        mb.tube("PhoneLensGlass", [p + face * 0.008, p + face * 0.0095], 0.0036, lens, segs=16, n=6)


# {
#   "責務": {"phone": "左手に持つスマホを作る"},
#   "処理": ["手の位置から向きを決める", "本体・カメラ・レンズ・ハート飾りを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": []
# }
def phone(b):
    body = mb.toon("PhoneBody", (222, 204, 220), (184, 164, 190), edge=0.1)
    dark = mb.toon("PhoneDark", (48, 40, 58), (30, 24, 40))
    lens = mb.toon("PhoneLens", (90, 90, 130), (50, 46, 80), edge=0.3)
    heart = mb.toon("PhoneHeart", (190, 180, 250), (150, 130, 220))
    wrist, d, n, t = b.hand_frame(1)
    c = wrist + (d * 0.052 + n * 0.022) * b.k + V((-0.008, 0, 0.044 * b.k))
    up = V((-0.20, 0.0, 1.0)).normalized()
    face = V((0.05, -1.0, 0.0))
    face = (face - up * face.dot(up)).normalized()
    rt = up.cross(face).normalized()
    ob = mb.loft("Phone", [rrect(c, rt, up, face, 0.0345, 0.0715, 0.011, o) for o in (-0.0042, 0.0042)], body)
    ob["line"] = 0.0010
    base = c + up * 0.045 + rt * 0.011
    camera_plate(base, rt, up, face, body)
    camera_lenses(base, rt, up, face, dark, lens)
    mb.heart(c - up * 0.008 + face * 0.0055, 0.015, heart, normal=face, up=up, depth=0.18)


# ====================================================================
# 組み立て
# ====================================================================
# {
#   "責務": {"make_body": "ピンクの素体と顔を作る"},
#   "処理": ["Body グループに素体と頭を作る"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def make_body():
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="Pink", skin=(255, 232, 222))
        face = mb.face_texture("PinkFace", iris=(214, 92, 238), iris_top=(70, 16, 130),
                               skin=(255, 232, 222), brow=(178, 112, 150), lash=(96, 36, 70),
                               mouth="small", highlight=None, blush=0.75, tareme=0.004)
        head = mb.Head(b, face)
    return b, head


# {
#   "責務": {"make_hair": "髪を作って輪郭線の色を設定する"},
#   "処理": ["髪のマテリアルを作る", "髪を作る", "線の色と太さを入れる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)"},
#   "戻り値": {"col": "髪のコレクション"}
# }
def make_hair(b, head):
    h = b.head_h
    hair = mb.toon("Hair", (242, 196, 232), (204, 150, 208), edge=0.06,
                   band=(b.chin_z + 0.862 * h, 0.0034, (255, 232, 250)))
    hair2 = mb.toon("HairLong", (240, 194, 232), (200, 148, 208), edge=0.06)
    hair3 = mb.toon("HairTip", (250, 214, 240), (214, 164, 220), edge=0.06)
    with mb.group("Hair") as col:
        hairdo(b, head, hair, hair2, hair3)
    for ob in col.objects:
        ob["line_color"], ob["line"] = (150, 84, 140), 0.0009
    return col


# {
#   "責務": {"build": "ピンクの女の子を組み立てる"},
#   "処理": ["シーン初期化", "素体・髪・スマホ・衣装を作る", "髪とスカートの干渉を直して輪郭線を付ける"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def build():
    mb.reset(threads=2)
    b, head = make_body()
    col = make_hair(b, head)
    with mb.group("Acc"):
        phone(b)
    mb.wear(b, "pink")
    gc.clear_skirt(b, col, "pink")
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    b, head = build()
    gc.finish(b, head, OUT, "pink", (236, 226, 244), 26,
              ("Blouse", "Waist", "Skirt", "Petticoat", "Sock"))
