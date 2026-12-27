"""銀髪・赤い瞳・白ブラウスと青灰色ロングスカートの女の子。
blender -b --factory-startup --python-exit-code 1 --python girl_white.py [-- --only front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import girl_common as gc
import mmd_base as mb

V, TAU = gc.V, gc.TAU
OUT = os.path.join(gc.HERE, "output", "mmd", "white")

# 体型は服を着た参考画像の輪郭に合わせる
SIZES = mb.BodyParams(height=1.50, underbust=0.97, bust=1.10, waist=0.97, hips=1.04,
                      thigh_upper=1.04)

POSE = {
    "R": {"arm": [(-0.112, 0.008, 1.158), (-0.196, 0.016, 0.966), (-0.245, -0.035, 0.800)],
          "hand_dir": (-0.45, -0.25, -0.86), "palm": (0.85, -0.15, -0.45), "curl": 0.30},
    "L": {"arm": [(0.112, 0.008, 1.158), (0.196, 0.016, 0.966), (0.245, -0.035, 0.800)],
          "hand_dir": (0.45, -0.25, -0.86), "palm": (-0.85, -0.15, -0.45), "curl": 0.30},
}


# {
#   "責務": {"materials": "白の衣装で使うマテリアルを作る"},
#   "処理": ["色ごとにトゥーンマテリアルを作る"],
#   "引数": {},
#   "戻り値": {"m": "名前→マテリアルの辞書"}
# }
def materials():
    T = mb.toon
    return dict(white=T("WhiteBlouse", (250, 250, 253), (205, 211, 230), edge=0.08),
                trim=T("WhiteTrim", (253, 253, 255), (214, 218, 236), edge=0.0),
                skirt=T("BlueGray", (118, 148, 166), (88, 114, 138), edge=0.15),
                fold=T("BlueGrayFold", (96, 123, 146), (74, 97, 122), edge=0.15),
                belt=T("Belt", (98, 122, 144), (70, 90, 114), edge=0.15),
                navy=T("Navy", (52, 62, 108), (34, 40, 78), edge=0.15),
                sky=T("SkyRibbon", (104, 152, 198), (72, 110, 162), edge=0.1),
                button=T("ShellButton", (214, 222, 236), (170, 180, 206)),
                sock=T("WhiteSock", (246, 246, 250), (204, 208, 228)),
                shoe=T("NavyShoe", (58, 64, 98), (38, 42, 70), edge=0.2),
                sole=T("NavySole", (34, 34, 52), (24, 24, 40)))


# {
#   "責務": {"outfit": "衣装だけを作る (素体は変えない)"},
#   "処理": ["ブラウス・スカート・靴下・靴の順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)"},
#   "戻り値": []
# }
def outfit(b):
    m = materials()
    blouse(b, m)
    skirt(b, m)
    socks(b, m)
    gc.shoes(b, m["shoe"], m["sole"])


mb.register_outfit("white", outfit)


# ====================================================================
# ブラウス
# ====================================================================
# {
#   "責務": {"collar_curve": "折り襟の縁になる曲線の1点を返す"},
#   "処理": ["制御点を滑らかにつないで i 番目を取る"],
#   "引数": {"ctrl": "(高さ, 角度) の制御点", "i": "0〜12 の番号"},
#   "戻り値": {"v": "(高さ, 角度, 0)"}
# }
def collar_curve(ctrl, i):
    return gc.V((*mb.catmull([V((z, a, 0)) for z, a in ctrl], 13)[i][:2], 0))


# {
#   "責務": {"collar": "胴の表面に沿う折り襟と縁の線を片側作る"},
#   "処理": ["内側と外側の曲線の間を面で張る", "縁に細い線を回す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "s": "左右の符号"},
#   "戻り値": []
# }
def collar(b, m, s):
    inner = [(1.214, 0.22), (1.188, 0.055), (1.158, 0.0)]
    outer = [(1.200, 1.75), (1.163, 0.95), (1.140, 0.40)]
    cols = []
    for i in range(13):
        a, o = collar_curve(inner, i), collar_curve(outer, i)
        col = []
        for j in range(9):
            z, ang = a.x + (o.x - a.x) * j / 8, a.y + (o.y - a.y) * j / 8
            col.append(b.torso_point(z, s * ang, 0.0125))
        cols.append(col)
    ob = mb.loft("CollarFlap", cols, m["trim"], cap=False, closed=False)
    mb.apply_solidify(ob, 0.0025)
    edge = [c[-1] for c in cols] + cols[-1][::-1][1:]                  # 縁の細い線
    out = [p + V((p.x, p.y - 0.01 * b.k, 0)).normalized() * 0.0022 for p in edge]
    mb.tube("CollarPiping", out, 0.0016, m["sky"], segs=8, n=64, up=(0, 0, 1))


# {
#   "責務": {"blouse_body": "ブラウスの身頃を作る"},
#   "処理": ["素体の表面から胴の範囲を切り出す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def blouse_body(b, m):
    mb.skin_layer(b, "Blouse", m["white"], 0.93, 1.224, off=0.0062, x_max=0.146 * b.params.shoulder)


# {
#   "責務": {"neck_band": "首まわりの立ち襟の縁を作る"},
#   "処理": ["首の輪に沿って筒を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def neck_band(b, m):
    angs = [TAU * i / 48 for i in range(48)]
    neck = [b.p(0.0318 * math.sin(a), -0.0318 * math.cos(a) + 0.009, 1.226) for a in angs]
    mb.tube("Collar", neck + neck[:1], 0.0055, m["trim"], rb=0.005, up=(0, 0, 1), segs=12, n=64)


# {
#   "責務": {"placket": "前立ての帯を作る"},
#   "処理": ["胸の中心線に帯を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def placket(b, m):
    zs = (1.140, 1.105, 1.07, 1.04, 1.02)
    mb.ribbon([b.torso_point(z, 0.0, 0.0100) for z in zs], 0.010, m["trim"], notch=False,
              name="Placket")


# {
#   "責務": {"buttons": "前ボタンを作る"},
#   "処理": ["高さごとに短い円柱を置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def buttons(b, m):
    for z in (1.110, 1.074, 1.038):
        p = b.torso_point(z, 0, 0.0125)
        mb.tube("Button", [p, p + V((0, -0.0035, 0))], 0.0042, m["button"], segs=12, n=8)


# {
#   "責務": {"chest_ribbon": "胸元の細いリボンを作る"},
#   "処理": ["結び目を置く", "紺と水色の垂れを2本ずつ下げる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def chest_ribbon(b, m):
    p = b.torso_point(1.153, 0, 0.022)
    mb.bow(p, 0.040, m["navy"], tails=False)
    for s, mat, ln in ((-1, m["navy"], 1.0), (1, m["navy"], 0.9), (-1, m["sky"], 0.75),
                       (1, m["sky"], 1.15)):
        k = 1.0 if mat == m["navy"] else 1.9
        mb.ribbon([p + V((0, -0.004, 0)), p + V((s * 0.015 * k, -0.012, -0.045 * ln)),
                   p + V((s * 0.028 * k, -0.010, -0.110 * ln))], [0.0045, 0.0055, 0.0065], mat)


# {
#   "責務": {"short_sleeve": "片腕の半袖と袖口の縁を作る"},
#   "処理": ["腕に沿う袖を作る", "袖口に細い輪を回す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書", "side": "左右 (-1: キャラの右, 1: 左)"},
#   "戻り値": []
# }
def short_sleeve(b, m, side):
    gc.sleeve(b, side, [(0.06, 0.007), (0.28, 0.012), (0.55, 0.016), (0.80, 0.018)],
              m["white"], ripple=0.07)
    r, p, d = gc.arm_ring(b, side, 0.775, b.arm_radius(0.775) + 0.0185 * b.k)
    mb.tube("SleeveHem", r + r[:1], 0.0030, m["trim"], segs=8, n=64, up=d)


# {
#   "責務": {"blouse": "ブラウス一式を作る"},
#   "処理": ["身頃・襟・前立て・ボタン・胸リボン・袖の順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def blouse(b, m):
    blouse_body(b, m)
    for s in (-1, 1):
        collar(b, m, s)
    neck_band(b, m)
    placket(b, m)
    buttons(b, m)
    chest_ribbon(b, m)
    for side in (-1, 1):
        short_sleeve(b, m, side)


# ====================================================================
# スカートと靴下
# ====================================================================
# {
#   "責務": {"long_skirt": "ロングスカート本体と裾の縁を作る"},
#   "処理": ["裾の輪を作る", "本体を張って影を塗る", "裾に線を回す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def long_skirt(b, m):
    rings = gc.skirt_rings(b, 0.945, 0.215, 0.255, 0.014, 0.100, rows=44, power=0.62, folds=11,
                           sway=(-0.040, 0.020))
    ob = mb.loft("Skirt", rings, m["skirt"], cap=False)
    gc.paint_folds(ob, rings, m["fold"], 11)
    mb.apply_solidify(ob, 0.003)
    edge = rings[-1]
    mb.tube("SkirtHem", edge + edge[:1], 0.0028, m["skirt"], segs=8, n=384, up=(0, 0, 1))


# {
#   "責務": {"waist": "腰帯と上下の縁を作る"},
#   "処理": ["帯を巻く", "縁に細い筒を回す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def waist(b, m):
    gc.band_loft(b, "Waist", 0.925, 0.985, 0.0155, m["belt"])
    for z in (0.927, 0.983):
        ring = b.torso_ring(z, 0.0170, 64)
        mb.tube("WaistTrim", ring + ring[:1], 0.0024, m["belt"], segs=8, n=96, up=(0, 0, 1))


# {
#   "責務": {"belt_loops": "ベルト通しを作る"},
#   "処理": ["腰帯をまたぐ短い帯を6か所に置く"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def belt_loops(b, m):
    for a in (-0.9, -0.35, 0.35, 0.9, math.pi - 0.6, math.pi + 0.6):
        mb.ribbon([b.torso_point(z, a, 0.0195) for z in (0.990, 0.955, 0.920)], 0.0065, m["belt"],
                  normal=(math.sin(a), -math.cos(a), 0), notch=False, name="Loop")


# {
#   "責務": {"skirt": "腰から下の一式を作る"},
#   "処理": ["スカート・腰帯・ベルト通しの順に作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def skirt(b, m):
    long_skirt(b, m)
    waist(b, m)
    belt_loops(b, m)


# {
#   "責務": {"socks": "靴下を作る"},
#   "処理": ["脚の表面から切り出す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def socks(b, m):
    mb.skin_layer(b, "Sock", m["sock"], 0.0, 0.40)


# ====================================================================
# 髪
# ====================================================================
# {
#   "責務": {"front_hair": "白髪の前髪を作る"},
#   "処理": ["房の表を gc.bangs に渡す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル"},
#   "戻り値": []
# }
def front_hair(b, head, hair):
    gc.bangs(b, head, hair, [
        (-57, 0.22, 0.018, -32), (-42, 0.44, 0.022, -18), (-27, 0.565, 0.021, -8),
        (-12, 0.54, 0.017, 6), (3, 0.45, 0.014, 16), (-4, 0.39, 0.009, 18),
        (16, 0.575, 0.020, 20), (31, 0.55, 0.021, 28), (45, 0.42, 0.021, 30),
        (58, 0.26, 0.019, 38)])


# {
#   "責務": {"half_up": "横の髪を後ろで留めるハーフアップの房を作る"},
#   "処理": ["左右に2本ずつ横から後ろへ通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair2": "長い髪のマテリアル"},
#   "戻り値": []
# }
def half_up(b, head, hair2):
    S = lambda u, deg, off=0.016: gc.surf(b, head, u, deg, off)
    for s in (-1, 1):
        for j, u in enumerate((0.74, 0.68)):
            mb.strand([S(0.93, s * 34, 0.014), S(u + 0.05, s * 62, 0.026), S(u - 0.04, s * 90, 0.026),
                       S(u - 0.10, s * 130, 0.028), S(u - 0.16 - 0.02 * j, s * 172, 0.022)],
                      (0.011 - 0.002 * j) * b.hk, hair2, center=head.center, thick=0.0045,
                      profile=[0.4, 0.9, 1.0, 0.7, 0.02], name="HalfUp")


# {
#   "責務": {"wind_locks": "風になびく房を作る"},
#   "処理": ["表の1行ごとに頭から流れる先へ房を通す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair2": "長い髪のマテリアル", "tip": "毛先のマテリアル"},
#   "戻り値": []
# }
def wind_locks(b, head, hair2, tip):
    S = lambda u, deg, off=0.016: gc.surf(b, head, u, deg, off)
    for i, (ex, ez, w) in enumerate(((0.37, 0.94, 0.040), (0.34, 0.80, 0.046), (0.28, 0.68, 0.042),
                                     (0.40, 1.08, 0.024))):
        deg = -112 - 8 * i
        pts = [S(0.88, deg, 0.008), S(0.50, deg, 0.018), S(0.18, deg - 10, 0.018),
               b.p(-0.135 - 0.008 * i, 0.095, 1.150), b.p(-0.22 - 0.008 * i, 0.125, 1.01),
               b.p(-(0.22 + ex) / 2, 0.14, (1.01 + ez) / 2), b.p(-ex, 0.12, ez)]
        mb.strand(pts, w * b.hk, tip if i % 3 == 2 else hair2, center=head.center, thick=w * 0.34,
                  n=56, profile=[0.35, 0.8, 1.0, 0.95, 0.8, 0.52, 0.02], wave=0.022, waves=1.6,
                  phase=i * 1.3, depth_wave=0.012, name="Wind")


# {
#   "責務": {"hairdo": "髪全体を作る"},
#   "処理": ["地肌を覆う", "前髪・頭頂・横・後ろの順に作る", "ハーフアップとなびく房を足す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "hair": "基本の髪マテリアル", "hair2": "長い髪のマテリアル", "tip": "毛先のマテリアル"},
#   "戻り値": []
# }
def hairdo(b, head, hair, hair2, tip):
    mb.hair_cap(head, hair, off=0.011, front=0.80, side=0.44, back=0.14)
    front_hair(b, head, hair)
    gc.crown(b, head, hair)
    gc.side_locks(b, head, hair, ends=(1.02, 1.01), thin=hair2)
    gc.back_hair(b, head, [hair, hair2, hair, tip], zend=0.68, drift=-0.14, spread=1.08, seed=11,
                 wave=0.036, puff=0.026)
    half_up(b, head, hair2)
    wind_locks(b, head, hair2, tip)


# ====================================================================
# 髪飾り
# ====================================================================
# {
#   "責務": {"petal": "花びら1枚と金の縁を作る"},
#   "処理": ["面内の向きから輪郭点を作る", "花びらの面と縁の線を作る"],
#   "引数": {"pos": "付け根", "nr": "面の向き", "rt": "面内の右向き", "up": "面内の上向き", "ang": "花びらの向き (ラジアン)", "length": "長さ", "width": "幅", "fill": "面のマテリアル", "rim": "縁のマテリアル"},
#   "戻り値": []
# }
def petal(pos, nr, rt, up, ang, length, width, fill, rim):
    d = rt * math.cos(ang) + up * math.sin(ang)
    s = d.cross(nr).normalized()
    pts = [pos + d * (length * (0.5 - 0.5 * math.cos(t)))
           + s * (width * math.sin(t) * (0.55 + 0.45 * (0.5 - 0.5 * math.cos(t))))
           for t in (TAU * i / 32 for i in range(32))]
    ob = mb.loft("Petal", [[p + nr * o for p in pts] for o in (0.0, 0.003)], fill)
    ob["line"] = 0
    mb.tube("PetalRim", [p + nr * 0.0035 for p in pts + pts[:1]], 0.0016, rim, segs=8, n=64,
            up=nr)


# {
#   "責務": {"side_ribbon": "右側の紺と水色のリボンと垂れを作る"},
#   "処理": ["蝶結びを2段重ねる", "垂れを3本下げる"],
#   "引数": {"m": "名前→マテリアルの辞書", "p": "付け根", "nr": "面の向き", "up": "面内の上向き", "hk": "頭の大きさの倍率"},
#   "戻り値": []
# }
def side_ribbon(m, p, nr, up, hk):
    mb.bow(p, 0.066 * hk, m["navy"], normal=nr, up=(0, 0.15, 1), tails=False)
    mb.bow(p - nr * 0.006 - up * 0.012 * hk, 0.056 * hk, m["sky"], normal=nr,
           up=(0, 0.75, 0.75), tails=False)
    for mat, pts, w in (
            (m["navy"], ((-0.01, 0.015, -0.07), (-0.065, 0.045, -0.13), (-0.135, 0.060, -0.165)), 0.012),
            (m["navy"], ((0.00, -0.005, -0.08), (-0.020, 0.010, -0.17), (-0.050, 0.020, -0.25)), 0.012),
            (m["sky"], ((0.00, 0.040, -0.05), (-0.050, 0.090, -0.075), (-0.150, 0.110, -0.070)), 0.009)):
        mb.ribbon([p] + [p + V(q) * hk for q in pts], [w * 0.6, w * 0.9, w, w * 1.1], mat,
                  normal=nr)


# {
#   "責務": {"flower": "右側の花の髪飾りを作る"},
#   "処理": ["花びら6枚を放射状に置く", "中心の芯を作る"],
#   "引数": {"f": "花の中心", "nr": "面の向き", "rt": "面内の右向き", "up": "面内の上向き", "hk": "頭の大きさの倍率", "glass": "花びら色1", "glass2": "花びら色2", "gold": "縁と芯の金"},
#   "戻り値": []
# }
def flower(f, nr, rt, up, hk, glass, glass2, gold):
    for i in range(6):
        a = math.radians(90 + 60 * i)
        petal(f, nr, rt, up, a, 0.046 * hk, 0.013 * hk, glass if i % 2 == 0 else glass2, gold)
    mb.tube("FlowerCore", [f + nr * 0.002, f + nr * 0.011], 0.0075 * hk, gold, segs=16, n=6,
            round_ends=True)


# {
#   "責務": {"hair_clip": "左側の水色のリボン型ヘアピンを作る"},
#   "処理": ["花びら3枚を付ける", "2本のピンを渡す"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "m": "名前→マテリアルの辞書", "glass2": "花びらの色", "gold": "縁の金"},
#   "戻り値": []
# }
def hair_clip(b, head, m, glass2, gold):
    hk, c = b.hk, head.center
    q = gc.surf(b, head, 0.815, 42, 0.033)
    n2 = (q - c).normalized()
    u2 = V((0, 0, 1))
    u2 = (u2 - n2 * u2.dot(n2)).normalized()
    r2 = u2.cross(n2).normalized()
    for a, ln in ((60, 0.030), (140, 0.026), (15, 0.018)):
        petal(q, n2, r2, u2, math.radians(a), ln * hk, 0.008 * hk, glass2, gold)
    for d0, d1, mat in (((-0.6, 0.5), (0.9, -0.9), m["sky"]), ((-0.2, 0.7), (0.3, -1.4), m["navy"])):
        a = q + (r2 * d0[0] + u2 * d0[1]) * 0.022 * hk
        e = q + (r2 * d1[0] + u2 * d1[1]) * 0.028 * hk
        mb.tube("Clip", [a, q + n2 * 0.006, e], 0.0052 * hk, mat, rb=0.0022, up=n2, segs=10, n=10)


# {
#   "責務": {"ornaments": "髪飾り一式を作る"},
#   "処理": ["右のリボンと花を作る", "左のヘアピンを作る"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)", "m": "名前→マテリアルの辞書"},
#   "戻り値": []
# }
def ornaments(b, head, m):
    hk = b.hk
    gold = mb.toon("Gold", (232, 204, 130), (176, 140, 84), edge=0.2)
    glass = mb.toon("PetalGlass", (170, 176, 232), (122, 126, 190), edge=0.1)
    glass2 = mb.toon("PetalGlass2", (222, 226, 250), (170, 176, 218))
    # 右側の飾りの位置と向き
    p = gc.surf(b, head, 0.60, -88, 0.042)
    nr = V((-0.80, -0.58, 0.14)).normalized()
    up = V((0, 0, 1))
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    side_ribbon(m, p, nr, up, hk)
    f = p + nr * 0.022 + up * 0.014 * hk + rt * 0.004
    flower(f, nr, rt, up, hk, glass, glass2, gold)
    hair_clip(b, head, m, glass2, gold)


# ====================================================================
# 組み立て
# ====================================================================
# {
#   "責務": {"face_spots": "目の下と頬の色点を顔テクスチャ用に作る"},
#   "処理": ["左右に水色と桃色の点を並べる"],
#   "引数": {},
#   "戻り値": {"spots": "(X, Z, rx, rz, 色, 濃さ) の一覧"}
# }
def face_spots():
    spots = []
    for s in (-1, 1):
        spots.append((s * 0.172, 0.322, 0.050, 0.032, (120, 176, 250), 0.85))
        spots.append((s * 0.222, 0.245, 0.095, 0.045, (255, 130, 140), 0.25))
    return spots


# {
#   "責務": {"make_body": "白の素体と顔を作る"},
#   "処理": ["Body グループに素体と頭を作る"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def make_body():
    skin = (255, 233, 225)
    with mb.group("Body"):
        b = mb.Body(SIZES, pose=POSE, name="White", skin=skin)
        img = mb.face_texture("WhiteFace", iris=(246, 62, 112), iris_top=(130, 4, 44), skin=skin,
                              brow=(150, 130, 160), lash=(92, 30, 56), mouth="small",
                              highlight=None, blush=1.0, tareme=0.006)
        head = mb.Head(b, gc.paint_face(img, face_spots()))
    return b, head


# {
#   "責務": {"make_hair": "髪を作って輪郭線の色を設定する"},
#   "処理": ["髪のマテリアルを作る", "髪を作る", "線の色と太さを入れる"],
#   "引数": {"b": "素体 (mmd_base.Body)", "head": "頭部 (mmd_base.Head)"},
#   "戻り値": {"col": "髪のコレクション"}
# }
def make_hair(b, head):
    h = b.head_h
    hair = mb.toon("Hair", (233, 231, 240), (190, 188, 214), edge=0.06,
                   band=(b.chin_z + 0.862 * h, 0.0034, (255, 255, 255)))
    hair2 = mb.toon("HairLong", (230, 228, 239), (186, 184, 212), edge=0.06)
    tip = mb.toon("HairTip", (242, 228, 238), (208, 184, 210), edge=0.06)
    with mb.group("Hair") as col:
        hairdo(b, head, hair, hair2, tip)
    for ob in col.objects:
        ob["line_color"], ob["line"] = (124, 114, 156), 0.0009
    return col


# {
#   "責務": {"build": "白の女の子を組み立てる"},
#   "処理": ["シーン初期化", "素体・髪・髪飾り・衣装を作る", "干渉を直して輪郭線を付ける"],
#   "引数": {},
#   "戻り値": {"b": "素体", "head": "頭部"}
# }
def build():
    mb.reset(threads=2)
    b, head = make_body()
    col = make_hair(b, head)
    with mb.group("Acc"):
        ornaments(b, head, materials())
    mb.wear(b, "white")
    gc.clear_skirt(b, col, "white")
    mb.outline_all()
    return b, head


if __name__ == "__main__":
    b, head = build()
    gc.finish(b, head, OUT, "white", (208, 220, 240), -32,
              ("Blouse", "Waist", "Skirt", "Sock"))
