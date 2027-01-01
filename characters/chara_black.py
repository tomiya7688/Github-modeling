# ===== このファイルの地図 =====
# 黒いゴシックドレスのキャラを組み立てる。他のキャラもここの頬塗りや表面集めを借りている。
# 呼ばれる順: build
#   -> load (strip_body, paint_textures, apply_materials)
#   -> 下着・服 (outfits)
#   -> finish_look -> hair (build_locks, wave_side_locks, braid, keep_back_outside, head_accessories) -> pose
# その後 V.render が撮影する (背景は background)。

# 銀の長い髪・紫の瞳・黒いゴシックドレスの女の子を組み立てる Blender スクリプト。
# 体と顔の読み込み、髪の生成、ポーズと描画を行う。服 (身頃・襟・コルセット・スカート・袖) は templates/chara_black.py。
"""銀の長い髪・紫の瞳・黒いゴシックドレスの女の子。
土台: bases/Victoria_Rubin.vrm (体・靴) + bases/Sendagaya_Shino.vrm (顔4。形は変えず色だけ)。どちらも CC0。
実行: blender -b --factory-startup --python-exit-code 1 --python chara_black.py -- [--quick] [--views=front,face]
"""
# ===== 読み込みの準備と定数 =====
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# 読み込み前に顔の番号と出力先を環境変数で指定する
# 顔は4番、出力は output/black にして vr_maid を読み込む
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["MAID_FACE"] = "4"
os.environ["MAID_OUT"] = os.path.join(ROOT, "output", "black")
sys.path.insert(0, ROOT)
import vr_maid as V
import maid_hair as MH
import hair_style as HS
import outfits
# 服を作る部分は templates/chara_black.py にある。髪や小物でも使う色と部品だけをそこから読む
import templates.chara_black as outfit_parts
from templates.chara_black import mats, gem, sstep
outfit_parts.V = V                                # 読み込んだ部品が使う補助モジュールを渡す

# 乱数を固定して毎回同じ髪にする
random.seed(5)
# 顔の提供元、口の縮小率、裾の高さ
FACE_OWNER = "Sendagaya_Shino"
MOUTH_SHRINK = V.MOUTH_SHRINK






















# ===== 顔と靴の絵を塗る =====
# ---------------------------------------------------------------- 体と顔
# {
#   "責務": {"paint_iris": "虹彩の絵を紫に塗り替える"},
#   "処理": ["明度を紫の階調にする", "左右に白い光点を描く"],
#   "引数": {"a": "虹彩の画素配列"},
#   "戻り値": {"a": "塗り替えた画素配列"}
# }
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    # 明るさを紫の濃淡に置き換える
    c = V.ramp(V.luma(a), [(0.12, (52, 10, 84)), (0.3, (104, 26, 150)), (0.5, (168, 52, 204)),
                           (0.68, (222, 104, 232)), (0.85, (255, 206, 250))])
    a[..., :3] = c
    s = w / 1024
    # 左右の瞳に大小の光の点を描く
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 32, 226, 22, 27), (cx + 30, 296, 10, 10)):
            d = (((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1) & (a[..., 3] > 0.5)
            a[..., :3][d] = (1.0, 0.97, 1.0)
    return a


# {
#   "責務": {"paint_blush": "肌の絵に頬の赤みを足す"},
#   "処理": ["左右の頬に楕円の赤みを重ねる"],
#   "引数": {"a": "肌の画素配列"},
#   "戻り値": {"a": "塗った画素配列"}
# }
def paint_blush(a):
    a = a.copy()
    h, w = a.shape[:2]
    # 左右の頬の位置に、中心が濃い楕円の赤みを重ねる
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (322, 702):
        r = ((xx - cx) / 62.0) ** 2 + ((yy - 668) / 24.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.5 * 0.38)[..., None]
        a[..., :3] = a[..., :3] * (1 - k) + np.array([1.0, 0.64, 0.70], np.float32) * k
    return a


# {
#   "責務": {"paint_shoes": "靴の絵を暗い紫にする"},
#   "処理": ["明度から階調を割り当てる"],
#   "引数": {"a": "靴の画素配列"},
#   "戻り値": {"a": "塗り替えた画素配列"}
# }
def paint_shoes(a):
    a = a.copy()
    # 明るさを保ったまま暗い紫にする
    lum = V.luma(a)
    a[..., :3] = V.ramp(lum, [(0.0, (20, 16, 26)), (0.6, (38, 30, 48)), (1.0, (72, 60, 90))])
    return a


# ===== 素体の準備 =====
# {
#   "責務": {"strip_body": "素体の上衣と後ろ髪の面を消す"},
#   "処理": ["該当材質の面を削除する", "元の高さを属性に保存する"],
#   "引数": {"body": "体のオブジェクト"},
#   "戻り値": []
# }
def strip_body(body):
    # 材質名が Tops か HairBack の面を消す
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = [f for f in bm.faces if "Tops" in names[f.material_index] or "HairBack" in names[f.material_index]]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()
    # 元の高さを rest_z として頂点に覚えておく
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])


# ===== 材質 =====
# {
#   "責務": {"paint_textures": "虹彩・頬・靴の絵を作り直す"},
#   "処理": ["元の画像を読んで塗り替える"],
#   "引数": {"face": "顔", "body": "体のオブジェクト"},
#   "戻り値": {"iris": "虹彩の画像", "fimg": "顔の画像", "shoe": "靴の画像"}
# }
def paint_textures(face, body):
    # {
    #   "責務": {"img_of": "材質名の一部に合う材質の画像を返す"},
    #   "処理": ["材質を探してテクスチャを取る"],
    #   "引数": {"o": "オブジェクト", "key": "材質名の一部"},
    #   "戻り値": {"img": "画像"}
    # }
    def img_of(o, key):
        return next(V.tex_of(m) for m in o.data.materials if key in m.name)

    iris = V.new_img("iris_violet", paint_iris(V.get_px(img_of(face, "EyeIris"))))
    fimg = V.new_img("face_k", paint_blush(V.get_px(img_of(face, "Face_00_SKIN"))))
    shoe = V.new_img("shoes_k", paint_shoes(V.get_px(img_of(body, "Shoes"))))
    return iris, fimg, shoe


# ===== 材質の置き換え =====
# {
#   "責務": {"apply_materials": "体と顔の材質を描画用に置き換える"},
#   "処理": ["材質名ごとに色と影を設定する"],
#   "引数": {"face": "顔", "body": "体のオブジェクト", "iris": "虹彩の画像", "fimg": "顔の画像", "shoe": "靴の画像"},
#   "戻り値": []
# }
def apply_materials(face, body, iris, fimg, shoe):
    # 材質名ごとに塗り方を選ぶ。消した部位の材質は飛ばす
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n = m.name
            img = V.tex_of(m)
            if "Tops" in n or "HairBack" in n:
                continue
            # 体の肌はあごの高さを渡して首の影を付ける
            elif "Body_00_SKIN" in n:
                nm = V.toon(n, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Shoes" in n:
                nm = V.toon(n, shoe, gloss=0.6, rim=0.3)
            elif "Face_00_SKIN" in n:
                nm = V.toon(n, fimg, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            # 瞳は塗り直した絵を半透明で重ねる
            elif "EyeIris" in n:
                nm = V.toon(n, iris, shadow=(0.82, 0.76, 0.9), alpha="BLEND")
            # 眉・まつ毛は色を掛ける
            elif "Brow" in n:
                nm = V.toon(n, img, tint=V.lin((178, 164, 190)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n or "Eyeline" in n:
                nm = V.toon(n, img, tint=V.lin((104, 56, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = V.toon(n, img, shadow=(1, 1, 1), cull=True)
            # 作った材質で置き換える
            o.data.materials[i] = nm


# ===== 読み込み =====
# {
#   "責務": {"load": "体と顔の VRM を読み込んで整える"},
#   "処理": ["体を読み込み顔を入れ替える", "不要な面を消す", "絵と材質を作り直す"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア", "face": "顔", "body": "体"}
# }
def load():
    # 体を読み、元の髪と不要な球を消して、顔を差し替える
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    face = V.swap_face(arm, face, FACE_OWNER)

    # 面を消してから、絵を塗り直して材質を当てる
    strip_body(body)

    iris, fimg, shoe = paint_textures(face, body)
    apply_materials(face, body, iris, fimg, shoe)
    return arm, face, body



# ===== 髪の色 =====































































































# ---------------------------------------------------------------- 髪
# 髪の色指定
PALETTE = {
    "stops": [0.0, 0.16, 0.42, 0.72, 1.0],
    "grad": [(214, 212, 228), (232, 232, 244), (220, 220, 240), (210, 206, 242), (222, 196, 238)],
    "dark": (150, 142, 188), "light": (255, 254, 255), "ring": (255, 255, 255),
    "shadow": (0.70, 0.68, 0.86), "shadow_back": (0.68, 0.64, 0.85),
}
# ===== 前髪の房。(名前, 手前への出し量, 通る点, 幅, 厚み) =====

# 前髪の房
BANGS = [
    ("b_mid", 0.018, [(0.008, 0.165), (0.000, 0.122), (-0.005, 0.086), (-0.012, 0.052)], 0.019, 0.0085),
    ("b_mid2", 0.020, [(0.015, 0.164), (0.012, 0.126), (0.009, 0.098), (0.003, 0.070)], 0.012, 0.0050),
    ("b_r1", 0.022, [(0.033, 0.168), (0.046, 0.132), (0.052, 0.104), (0.053, 0.080)], 0.028, 0.0055),
    ("b_r2", 0.030, [(0.052, 0.162), (0.067, 0.124), (0.073, 0.092), (0.074, 0.056)], 0.028, 0.0040),
    ("b_r3", 0.040, [(0.068, 0.152), (0.083, 0.108), (0.087, 0.060), (0.084, 0.010)], 0.022, 0.0065),
    ("b_rw", 0.024, [(0.034, 0.150), (0.038, 0.116), (0.033, 0.092), (0.024, 0.074)], 0.006, 0.0100),
    ("b_l1", 0.016, [(-0.006, 0.170), (-0.026, 0.136), (-0.033, 0.104), (-0.031, 0.070)], 0.026, 0.0060),
    ("b_l2", 0.012, [(-0.022, 0.170), (-0.047, 0.134), (-0.057, 0.102), (-0.058, 0.070)], 0.028, 0.0045),
    ("b_l3", 0.000, [(-0.046, 0.164), (-0.070, 0.125), (-0.080, 0.085), (-0.079, 0.040)], 0.026, 0.0060),
    ("b_lw", 0.014, [(-0.012, 0.158), (-0.024, 0.116), (-0.018, 0.088), (-0.006, 0.064)], 0.006, 0.0110),
    ("b_u1", 0.020, [(0.030, 0.165), (0.032, 0.130), (0.028, 0.108), (0.017, 0.092)], 0.022, 0.0015),
    ("b_u2", -0.020, [(-0.018, 0.165), (-0.022, 0.130), (-0.018, 0.108), (-0.010, 0.090)], 0.022, 0.0015),
    ("b_u3", 0.048, [(0.062, 0.152), (0.075, 0.114), (0.077, 0.092), (0.068, 0.076)], 0.022, 0.0012),
    ("b_u4", -0.044, [(-0.060, 0.152), (-0.072, 0.114), (-0.072, 0.092), (-0.065, 0.076)], 0.022, 0.0012),
]
# ===== 顔まわりと横の房。w は幅、th は厚み、pts は通る点 =====

# 顔まわりと横の房
STRANDS = [
    {"name": "frame", "w": 0.028, "th": 0.009, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.040, 0.066, 0.200), (0.084, 0.076, 0.140), (0.100, 0.064, 0.060), (0.100, 0.064, -0.020),
             (0.092, 0.070, -0.085), ("clear", 0.082, 0.070, -0.165), ("clear", 0.092, 0.060, -0.250)]},
    {"name": "frame2", "w": 0.036, "th": 0.009, "face": "head", "prof": (0.55, 0.45, 1.6), "gap": 0.022,
     "pts": [(0.060, 0.050, 0.195), (0.100, 0.050, 0.125), (0.112, 0.054, 0.030), (0.108, 0.056, -0.060),
             ("clear", 0.102, 0.060, -0.150), ("clear", 0.110, 0.060, -0.260),
             ("clear", 0.098, 0.050, -0.360),
             ("clear", 0.122, 0.050, -0.450)]},
    {"name": "side", "w": 0.030, "th": 0.008, "prof": (0.6, 0.35, 1.4), "gap": 0.016,
     "pts": [(0.076, 0.030, 0.175), (0.110, 0.030, 0.070), (0.116, 0.032, -0.030), (0.124, 0.040, -0.110),
             ("clear", 0.132, 0.040, -0.200), (0.152, 0.075, -0.310), (0.170, 0.070, -0.430),
             (0.156, 0.060, -0.540)]},
]
# ===== 後ろ髪の房の束。n は本数、end は毛先の高さ =====

# 後ろ髪の2層
BACK = [
    {"name": "back", "seed": 13, "n": 19, "half": 0.100, "end": -0.80, "spread": 1.50, "amp": 0.048,
     "flick": 0.15,
     "ripple": 2.0, "w": (0.056, 0.074), "thin": 0.75, "curl": (-12, -8, 6, 10, 14), "curl_from": 0.80,
     "prof": (0.5, 0.5, 3.0)},
    {"name": "inner", "seed": 29, "n": 13, "half": 0.106, "end": -0.62, "spread": 1.15, "amp": 0.036,
     "flick": 0.2,
     "ripple": 1.2, "w": (0.052, 0.068), "thin": 0.85, "curl": (-12, -6, 6, 12), "curl_from": 0.78,
     "prof": (0.6, 0.5, 3.0)},
]


# ===== 頭の細かい房 =====
# {
#   "責務": {"nape": "耳の後ろとうなじを覆う房を足す"},
#   "処理": ["後ろ側の角度ごとに房を作る"],
#   "引数": {"B": "髪の組み立て役"},
#   "戻り値": []
# }
def nape(B):
    """耳の後ろとうなじを覆う内側の房。"""
    # 耳の後ろから反対の耳の後ろまで、12度刻みで房を置く
    for i, az in enumerate(range(96, 265, 12)):
        a = math.radians(az)
        x, y = math.sin(a), math.cos(a)
        # 頭の丸みに沿った3点と、首の下へ垂れる3点をつなぐ。毛先の高さは3本ごとに変える
        pts = [B.on_dome(az, 30, 0.001), B.on_dome(az, 2, 0.004), B.on_dome(az, -24, 0.002),
               B.P(0.092 * x, 0.094 * y - 0.012, -0.040), B.P(0.098 * x, 0.085 * y - 0.040, -0.120),
               B.P(0.100 * x, 0.060 * y - 0.075, -0.215 - 0.02 * (i % 3))]
        B.A.add("nape%02d" % i, pts, 0.040, 0.008, B.radial, HS.prof(0.6, 0.45, 2.4), 8, cup=0.3)


# ===== 三つ編み =====
# {
#   "責務": {"braid": "こめかみから後頭部へ渡る三つ編みを作る"},
#   "処理": ["通り道の曲線を作る", "3本の束を位相をずらして絡める"],
#   "引数": {"B": "髪の組み立て役", "s": "左右 (1 か -1)"},
#   "戻り値": []
# }
def braid(B, s):
    """こめかみから後頭部の中央へ渡る三つ編み。"""
    # 頭の表面の少し外を通る道筋を作る
    way = [(52, 44), (72, 28), (92, 16), (116, 9), (146, 7), (174, 8)]
    pts = [B.on_dome(s * az, el, 0.019) for az, el in way]
    path = V.bez(pts, 40)
    # 道筋に沿った長さを積算する
    d = [0.0]
    for a, b in zip(path, path[1:]):
        d.append(d[-1] + (b - a).length)
    # 3本の束を、位相を 1/3 ずつずらして作る
    for k in range(3):
        ctrl = []
        n = 70
        j = 0
        for i in range(n):
            # 長さ u の位置にある点を道筋から求める
            u = d[-1] * i / (n - 1)
            while j < len(d) - 2 and d[j + 1] < u:
                j += 1
            p = path[j].lerp(path[j + 1], (u - d[j]) / max(d[j + 1] - d[j], 1e-9))
            # 進行方向 T、外向き N、横方向 S を作る
            T = (path[j + 1] - path[j]).normalized()
            N = B.radial(p, 0)
            N = (N - T * N.dot(T)).normalized()
            S = T.cross(N).normalized()
            # 横は1周期、奥行きは2倍の周期で振ると編み目になる
            ph = u / 0.052 * 2 * math.pi + k * 2 * math.pi / 3
            ctrl.append(p + S * (0.0115 * math.sin(ph)) + N * (0.0055 * math.sin(2 * ph)))
        # 端は細くする
        B.A.add("braid%d_%d" % (k, s), ctrl, 0.0175, 0.0125, B.radial,
                lambda t: 0.55 + 0.45 * sstep(t * 8) - 0.35 * sstep((t - 0.9) / 0.1), samples=2, cup=0.05)


# ===== 髪が避ける表面 =====
# {
#   "責務": {"collect_surfaces": "房が避ける表面を集める"},
#   "処理": ["服の面と体の頂点を連結する"],
#   "引数": {"body": "体のオブジェクト", "dress": "服のオブジェクトの列"},
#   "戻り値": {"vs": "頂点", "fs": "面"}
# }
def collect_surfaces(body, dress):
    vs, fs = [], []
    # 服の部品の頂点と面を、番号をずらしながらつなげる
    for o in dress:
        base = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        fs += [[base + i for i in p.vertices] for p in o.data.polygons]
    # 体は頂点だけを足す
    for v in body.data.vertices:
        vs.append(v.co.copy())
    return vs, fs


# ===== 房をまとめて作る =====
# {
#   "責務": {"build_locks": "頭の房を一通り作る"},
#   "処理": ["頭頂・前髪・房・後ろ髪・蓋を順に作る"],
#   "引数": {"B": "髪の組み立て役"},
#   "戻り値": []
# }
def build_locks(B):
    B.crown()
    B.bangs()
    B.strands()
    B.sheets()
    B.cap()
    nape(B)


# ===== 横髪の波 =====
# {
#   "責務": {"wave_side_locks": "胸より下の横髪を波打たせる"},
#   "処理": ["下の頂点ほど大きく揺らす"],
#   "引数": {"B": "髪の組み立て役", "head": "頭の位置"},
#   "戻り値": []
# }
def wave_side_locks(B, head):
    for g, a, b in B.A.groups:                      # 胸より下の横髪をゆるく波打たせる
        # frame と side_ で始まる房だけを動かす
        if g.startswith(("frame", "side_")):
            s = 1 if g.endswith("_r") else -1
            # 頭より 10cm 下から少しずつ波を強くする。左右で向きを逆にする
            for p in B.A.verts[a:b]:
                t = sstep((head.z - 0.10 - p.z) / 0.14)
                ph = (p.z - head.z) * 21 + (1.7 if g.startswith("side") else 0.0)
                p.x += s * 0.018 * t * math.sin(ph)
                p.y += 0.006 * t * math.cos(ph)


# ===== 後ろ髪と服の干渉 =====
# {
#   "責務": {"keep_back_outside": "後ろ髪をドレスの外へ出す"},
#   "処理": ["後ろから光線を当てて押し出す"],
#   "引数": {"L": "後ろ髪のオブジェクト", "head": "頭の位置", "vs": "避ける表面の頂点", "fs": "避ける表面の面"},
#   "戻り値": []
# }
def keep_back_outside(L, head, vs, fs):
    tree = BVHTree.FromPolygons(vs, fs)
    z0 = head.z - 0.07
    # 首より下の頂点だけを調べる
    for v in L.data.vertices:
        co = v.co
        if co.z > z0:
            continue
        # 後ろから前へ向かってレイを飛ばし、その高さの服の背面を探す
        ys = []
        for dz in (-0.02, 0.0, 0.02):
            h = tree.ray_cast(Vector((co.x, -1.0, co.z + dz)), Vector((0, 1, 0)))
            if h[0] is not None and h[0].y < 0.05:
                ys.append(h[0].y)
        # 服の背面より内側にある頂点は外へ押し出す。下へ行くほど完全に押し出す
        if ys:
            limit = min(ys) - 0.016 + 0.18 * (co.y + 0.14)
            if co.y > limit:
                co.y += (limit - co.y) * sstep((z0 - co.z) / 0.06)


# ===== 髪一式 =====
# {
#   "責務": {"hair": "髪一式を作る"},
#   "処理": ["房を作る", "横髪を波打たせる", "三つ編みを足す", "後ろ髪を服の外へ出す", "骨に付けて飾りを足す"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体", "head": "頭の位置", "dress": "服のオブジェクトの列", "M": "材質の辞書"},
#   "戻り値": {"A": "頭の髪", "L": "後ろ髪"}
# }
def hair(arm, face, body, head, dress, M):
    # 髪型の定義と、避ける表面を用意する
    style = {"crown": MH.CROWN, "bangs": BANGS, "strands": STRANDS, "sheets": BACK, "palette": PALETTE}
    B = HS.Builder(V, head, face, body, style)
    vs, fs = collect_surfaces(body, dress)
    B.body_bvh = BVHTree.FromPolygons(vs, fs)
    # 房を作り、横髪を波打たせて、左右の三つ編みを足す
    build_locks(B)
    wave_side_locks(B, head)
    braid(B, 1)
    braid(B, -1)
    # 頭の髪と後ろ髪の2つのメッシュにする
    head_m, back_m = B.materials("k_")
    A, L = B.A.mesh("k_headhair", head_m), B.B.mesh("k_back_hair", back_m)

    # 後ろ髪はドレスの外を通す (首より下だけ)
    keep_back_outside(L, head, vs, fs)
    # 骨に付けて輪郭線を付ける
    for o in (A, L):
        MH.attach(arm, o)
        V.add_outline(o, 0.0008)
    head_accessories(arm, head, B, A, M)
    return A, L


# ===== 髪飾り =====
# {
#   "責務": {"add_back_ribbons": "後ろと編み込みのリボンを作る"},
#   "処理": ["結び目の宝石付きリボンを置く", "左右の小リボンを置く"],
#   "引数": {"arm": "アーマチュア", "B": "髪の組み立て役", "M": "材質の辞書", "hg": "頭の骨の名前"},
#   "戻り値": []
# }
def add_back_ribbons(arm, B, M, hg):
    # 後ろ中央の大きいリボンと宝石
    p = B.on_dome(180, 8, 0.030)
    V.bow("hair_bow", p, Vector((0, -1, 0.15)), 0.085, M["ribbon"], tail=2.6, group=hg, arm=arm)
    gem("hair_bow_gem", p + Vector((0, -0.020, 0)), Vector((0, -1, 0.1)), 0.008, 0.011, M, group=hg, arm=arm)
    # 後ろから正面にも見えるリボンの羽
    for s in (1, -1):
        # 左右の編み込みの位置に小さいリボン
        p = B.on_dome(s * 108, 17, 0.028)
        V.bow("braid_bow", p, Vector((s, -0.15, 0.25)).normalized(), 0.040, M["ribbon"], tail=2.2, group=hg,
              arm=arm)


# ===== こめかみの花飾り =====
# {
#   "責務": {"add_side_flower": "左こめかみの宝石の花飾りを作る"},
#   "処理": ["リボンと花弁と宝石を置く"],
#   "引数": {"arm": "アーマチュア", "B": "髪の組み立て役", "M": "材質の辞書", "hg": "頭の骨の名前"},
#   "戻り値": {"p": "飾りの位置", "n": "向き", "rx": "横軸", "up": "縦軸", "nn": "法線"}
# }
def add_side_flower(arm, B, M, hg):
    # 取り付ける位置と向きを決める
    p = B.on_dome(-58, 36, 0.024)
    n = (p - B.center).normalized() * 0.6 + Vector((0, 0.8, 0))
    n.normalize()
    # 土台のリボン (垂れは別に作るので tail=0)
    V.bow("side_bow", p - n * 0.006, n, 0.046, M["ribbon"], tail=0, roll=-0.55, group=hg, arm=arm, knot=False)
    # 向きに合わせた面の上に、6枚の花びらを円に並べて宝石を置く
    rx, up, nn = V.frame_of(n)
    for i in range(6):
        a = 2 * math.pi * i / 6 + 0.3
        d = rx * math.cos(a) + up * math.sin(a)
        V.tube("petal", [p + d * 0.010 + nn * 0.006, p + d * 0.020 + nn * 0.008, p + d * 0.031 + nn * 0.003],
               [0.0025, 0.0048, 0.0004], M["silver"], seg=8, group=hg, arm=arm, line=0.0004)
    gem("side_gem", p + nn * 0.008, nn, 0.0085, 0.0100, M, group=hg, arm=arm)
    return p, n, rx, up, nn


# ===== 花飾りから垂れるリボン =====
# {
#   "責務": {"add_side_tails": "花飾りから垂れる縞リボンを作る"},
#   "処理": ["曲線に沿う帯と細い縞を張る"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "hg": "頭の骨の名前", "p": "飾りの位置", "rx": "飾り面の横軸", "up": "飾り面の縦軸", "nn": "飾り面の法線"},
#   "戻り値": []
# }
def add_side_tails(arm, M, hg, p, rx, up, nn):
    # 長さと幅の違う2本を作る
    for k, (dx, ln, w) in enumerate(((-0.004, 0.19, 0.013), (-0.022, 0.14, 0.011))):
        path = V.bez([p + nn * 0.004, p + Vector((dx - 0.012, 0.012, -0.05)),
                      p + Vector((dx - 0.026, 0.004, -ln * 0.65)),
                      p + Vector((dx - 0.018, 0.016, -ln))], 8)
        # 下地の帯と、少し浮かせた細い縞を重ねる
        for off, wid, m in ((0.0, w, M["ribbon"]), (0.0012, w * 0.22, M["stripe"])):
            verts = []
            # 道筋の各点に左・中・右の3頂点を置き、幅をねじりのように変える。先端の中央は切り込みにする
            for i, q in enumerate(path):
                t = i / (len(path) - 1)
                tw = 0.35 + 0.65 * abs(math.cos(t * 3.4 + k))
                for u in (-1, 0, 1):
                    notch = 0.012 * (1 - abs(u)) if i == len(path) - 1 else 0
                    verts.append(q + rx * (u * wid / 2 * tw) + nn * (off + (0.002 if u == 0 else 0)) + up * notch)
            V.mesh_obj("side_tail", verts, V.grid_faces(len(path), 3), m, line=0.0005 if not off else 0,
                       group=hg, arm=arm)


# ===== 髪飾りのまとめ =====
# {
#   "責務": {"head_accessories": "頭の髪飾りを作る"},
#   "処理": ["後ろのリボンを作る", "花飾りを作る", "垂れリボンを作る"],
#   "引数": {"arm": "アーマチュア", "head": "頭の位置", "B": "髪の組み立て役", "A": "頭の髪", "M": "材質の辞書"},
#   "戻り値": []
# }
def head_accessories(arm, head, B, A, M):
    hg = "J_Bip_C_Head"
    # 後ろ: 編み込みの合わせ目の黒リボン
    add_back_ribbons(arm, B, M, hg)
    # 左のこめかみ (正面画像の右側) の髪飾り: 宝石の花と垂れる縞リボン
    p, n, rx, up, nn = add_side_flower(arm, B, M, hg)
    add_side_tails(arm, M, hg, p, rx, up, nn)


# ===== ポーズ =====
# ---------------------------------------------------------------- ポーズと撮影
# {
#   "責務": {"pose": "両手を前で合わせるポーズを付ける"},
#   "処理": ["腕と手の向きと指を設定する", "首と脚を少し傾ける"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose(arm):
    bpy.context.view_layer.update()
    # 両手を体の前に置き、手の向きと指の曲げを付ける
    V.ik(arm, "R", Vector((0.050, 0.150, 1.035)), Vector((1.0, -0.45, -0.1)), 0)
    V.ik(arm, "L", Vector((-0.046, 0.168, 1.028)), Vector((-1.0, -0.45, -0.1)), 0)
    V.aim_hand(arm, "R", (-0.88, 0.22, -0.30), (-0.05, -1.0, 0.0))
    V.aim_hand(arm, "L", (0.86, 0.20, -0.36), (0.05, -1.0, 0.0))
    V.curl_fingers(arm, "R", {"Index": (14, 18, 12), "Middle": (18, 22, 14), "Ring": (22, 26, 16),
                              "Little": (26, 30, 18)})
    V.curl_fingers(arm, "L", {"Index": (10, 16, 10), "Middle": (16, 22, 14), "Ring": (20, 26, 16),
                              "Little": (24, 30, 18)})
    # 頭を少し傾け、脚を少し開く
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), -3))
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, f"J_Bip_{side}_UpperLeg", V.Q((0, 1, 0), s * 1.0))


# ===== 背景 =====
# {
#   "責務": {"background": "描画画像にグラデーションの背景を敷く"},
#   "処理": ["画像を読む", "背景と合成して上書き保存する"],
#   "引数": {"path": "画像のパス"},
#   "戻り値": []
# }
def background(path):
    # 描画した画像を読み込む
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    # 縦のグラデーションを作り、透明な部分に敷いて上書き保存する
    bg = V.ramp(np.linspace(0, 1, h)[:, None] * np.ones((1, w)),
                [(0, (236, 240, 252)), (0.5, (246, 236, 250)), (1, (222, 226, 244))]).astype(np.float32)
    out = np.ones((h, w, 4), np.float32)
    al = a[..., 3:4]
    out[..., :3] = a[..., :3] * al + bg * (1 - al)
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)




# ===== 仕上げ =====
# {
#   "責務": {"finish_look": "袖・表情・髪・ポーズを仕上げる"},
#   "処理": ["袖を作る", "表情を整える", "髪を作る", "ポーズを付けて髪を整える"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体のオブジェクト", "head": "頭の位置", "M": "材質の辞書"},
#   "戻り値": []
# }
def finish_look(arm, face, body, head, M):
    # 髪が避ける相手になる服の部品を名前で集める
    dress = [o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0] in
             ("bodice", "yoke", "corset", "skirt_base", "skirt_mid", "skirt_ruffle", "peplum", "collar",
              "yoke_lace", "placket")]
    V.add_outline(body, 0.00105)
    face.data.shape_keys.key_blocks["target_25"].value = 0.22   # 表情: 閉じ口の微笑み
    V.shape_mouth(face, shrink=MOUTH_SHRINK, lift=0.0)
    # 髪を作り、ポーズを付けてから髪をなじませる
    A, L = hair(arm, face, body, head, dress, M)
    pose(arm)
    MH.settle(V, arm, [A, L])
    # なじませた後で髪の輪郭線を細くする
    A.modifiers["outline"].thickness = 0.00065
    L.modifiers["outline"].thickness = 0.00065


# ===== 全体の組み立て =====
# {
#   "責務": {"build": "キャラクター全体を組み立てる"},
#   "処理": ["素体を読み込む", "服を着せる", "仕上げる"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア"}
# }
def build():
    # 素体と骨の位置、材質を用意する
    arm, face, body = load()
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    M = mats()
    # 下着、服の順に着せて仕上げる
    V.add_underwear(arm, body)                       # 下着は共通の 1 組をそのまま使う
    outfits.build_outfit("chara_black", outfits.Ctx(V, arm, body, head))   # 服は templates/chara_black.py
    outfits.update_cover()                           # 服に覆われた肌はマスクで隠すだけ (削らないので戻せる)
    finish_look(arm, face, body, head, M)
    return arm
# ===== 直接実行 =====


# 共通の描画処理の背景をこのキャラクター用に差し替える
# 撮影の後で背景を敷く関数を差し替える
V.background = background

if __name__ == "__main__":
    arm = build()
    # 撮影し、quick でなければ blend を保存する
    V.render(arm)
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(V.OUT, "black.blend"), compress=True)
    print("DONE")
