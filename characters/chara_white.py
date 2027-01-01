# ===== このファイルの地図 =====
# 銀髪の制服の子を、組み立てから撮影と比較画像まで行う。
# 呼ばれる順: build
#   -> strip_body -> materials (paint_iris, paint_blush)
#   -> dress_body (下着と制服)
#   -> add_hair -> make_hair (Hair クラス, keep_outside) と hair_accessories
#   -> pose -> group_hair
# その後 render (setup_render, flatten_background) と compare。

# 銀髪・赤い瞳の制服の子を VRM の素体から組み立てる Blender スクリプト。
# 顔の色、髪、髪飾りを作り、服は templates/white.py を呼んで着せ、ポーズを付けて描画と参考画像との比較を出力する。
"""銀髪・赤い瞳の制服の子 (白の半袖ブラウス + 紺の細タイ + 青灰色の膝丈スカート)。
土台: bases/Victoria_Rubin.vrm の素の顔 (顔1) と素体。顔の形は変えず、色だけで特徴を出す (口は少し小さく)。
髪型 (先に決めたもの): 長いストレート + 右後ろのハーフアップ (紺リボンと花飾り)。前髪は斜めに流れる束、
胸の前に長いもみあげ、後ろは腰まで毛先がゆるく広がる。
実行: blender -b --factory-startup --python-exit-code 1 -t 2 --python chara_white.py -- [--quick] [--views=front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備と定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector

# 読み込み前に使う顔の番号を環境変数で指定する
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MAID_FACE"] = "1"
import vr_maid as V, maid_hair as mh, hair_style as hs, outfits
# 服を作る部分は templates/white.py にある。髪や小物でも使う色と部品だけをそこから読む
import templates.white as outfit_parts
from templates.white import HEAD, NAVY, strip, bvh
outfit_parts.V = V                                # 読み込んだ部品が使う補助モジュールを渡す

# 出力先と参考画像のパス
# 出力先と参考画像、飾りの色
OUT = os.path.join(ROOT, "output", "white")
REF = os.environ.get("WHITE_REF",
                     "/root/.claude/uploads/22df2a8b-3cc9-57bf-bd5d-3f7f4b6326ef/6543cda2-image.webp")

WHITE_LINE = (168, 174, 200)
GOLD = (226, 200, 136)


# ===== 瞳の絵 =====
# ---------------------------------------------------------------- 顔の色
# {
#   "責務": {"paint_iris": "虹彩の絵を赤に塗り替える"},
#   "処理": ["明度から赤の階調に置き換える", "左右の瞳に反射光を描く"],
#   "引数": {"a": "虹彩の画素配列"},
#   "戻り値": {"a": "塗り替えた画素配列"}
# }
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    # 明るさを赤の濃淡に置き換える
    a[..., :3] = V.ramp(V.luma(a), [(0.10, (62, 6, 30)), (0.28, (138, 10, 44)), (0.45, (208, 24, 62)),
                                    (0.66, (246, 66, 100)), (0.85, (255, 184, 196))])
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    solid = a[..., 3] > 0.5
    # 左右の瞳に、楕円の反射と光を重ねる
    for cx in (256, 768):
        # 下側の青い反射と上の白い光
        for hx, hy, rx, ry, col, k in ((cx, 318, 62, 30, (0.55, 0.66, 1.0), 0.65),
                                       (cx - 36, 214, 24, 30, (1, 1, 1), 1.0),
                                       (cx + 38, 290, 11, 11, (1, 1, 1), 1.0)):
            r = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2
            m = (np.clip((1.15 - r) / 0.3, 0, 1) * k * solid)[..., None]
            a[..., :3] = a[..., :3] * (1 - m) + np.array(col, np.float32) * m
    return a


# ===== 頬 =====
# {
#   "責務": {"paint_blush": "肌の絵に頬の赤みと斜線を足す"},
#   "処理": ["左右の頬に楕円の赤みを重ねる", "斜めの短い線を引く"],
#   "引数": {"a": "肌の画素配列"},
#   "戻り値": {"a": "塗った画素配列"}
# }
def paint_blush(a):
    """肌の絵はそのまま、頬の赤みと斜めの線だけ足す。"""
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 左右の頬に赤みを重ねる
    for cx in (322, 702):
        r = ((xx - cx) / 82.0) ** 2 + ((yy - 662) / 34.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.2 * 0.40)[..., None]
        a[..., :3] = a[..., :3] * (1 - k) + np.array([1.0, 0.54, 0.58], np.float32) * k
        # 赤みの上に斜めの線を3本引く
        for dx in (-32, -6, 20):
            d = np.abs((xx - cx - dx) + (yy - 662) * 0.7)
            m = (np.clip(1 - d / 3.2, 0, 1) * (np.abs(yy - 662) < 15) * 0.3)[..., None]
            a[..., :3] = a[..., :3] * (1 - m) + np.array([0.93, 0.40, 0.48], np.float32) * m
    return a


# ===== 材質 =====
# {
#   "責務": {"materials": "顔と体の材質を描画用の材質に置き換える"},
#   "処理": ["虹彩と顔の絵を作り直す", "材質名ごとに色と影を設定する"],
#   "引数": {"face": "顔のオブジェクト", "body": "体のオブジェクト"},
#   "戻り値": []
# }
def materials(face, body):
    # {
    #   "責務": {"img_of": "材質名の一部に合う材質の画像を返す"},
    #   "処理": ["材質を探してテクスチャを取る"],
    #   "引数": {"o": "オブジェクト", "key": "材質名の一部"},
    #   "戻り値": {"img": "画像"}
    # }
    def img_of(o, key):
        return next(V.tex_of(m) for m in o.data.materials if key in m.name)

    # 瞳と頬を塗ってから、材質名ごとに置き換える
    iris = V.new_img("iris_red", paint_iris(V.get_px(img_of(face, "EyeIris"))))
    skin_face = V.new_img("face_blush", paint_blush(V.get_px(img_of(face, "Face_00_SKIN"))))
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n, img = m.name, V.tex_of(m)
            if "Body_00_SKIN" in n:
                nm = V.toon(n, img, tint=(1.0, 0.955, 0.93), shadow=(0.90, 0.72, 0.74),
                            lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Face_00_SKIN" in n:
                nm = V.toon(n, skin_face, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = V.toon(n, iris, shadow=(0.9, 0.85, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = V.toon(n, img, tint=V.lin((188, 180, 200)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n:
                nm = V.toon(n, img, tint=V.lin((112, 76, 92)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyeline" in n:
                nm = V.toon(n, img, tint=V.lin((104, 68, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            elif img is not None:
                nm = V.toon(n, img, shadow=(1, 1, 1), cull=True)
            # 画像を持つ他の材質は影なしにする。画像が無ければ変えない
            else:
                continue
            o.data.materials[i] = nm


# ===== 髪の配色と前髪 =====
# ---------------------------------------------------------------- 髪
# 髪の色指定
PAL = {"stops": [0.0, 0.2, 0.5, 0.78, 1.0],
       "grad": [(206, 202, 218), (222, 220, 232), (228, 226, 238), (230, 222, 238), (240, 220, 234)],
       "dark": (176, 168, 198), "light": (250, 250, 255), "ring": (255, 255, 255),
       "shadow": (0.82, 0.78, 0.89), "shadow_back": (0.80, 0.75, 0.88)}

# 前髪: (名前, 根元 x, [(x, z) ...], 幅, 浮き)。+x 側へ斜めに流れ、眉の下で束になる
# 前髪の房の定義
BANGS = [
    ("b_mid", -0.016, [(-0.012, 0.165), (-0.002, 0.122), (0.008, 0.088), (0.010, 0.056)], 0.020, 0.0085),
    ("b_mid2", 0.000, [(0.010, 0.162), (0.022, 0.126), (0.027, 0.098), (0.026, 0.076)], 0.018, 0.0060),
    ("b_cross", 0.020, [(0.006, 0.166), (-0.006, 0.128), (-0.014, 0.100), (-0.020, 0.080)], 0.012, 0.0110),
    ("b_r1", -0.004, [(0.026, 0.170), (0.044, 0.134), (0.052, 0.104), (0.054, 0.074)], 0.028, 0.0050),
    ("b_r2", 0.012, [(0.046, 0.166), (0.064, 0.128), (0.072, 0.096), (0.076, 0.062)], 0.028, 0.0038),
    ("b_r3", 0.030, [(0.068, 0.152), (0.083, 0.112), (0.089, 0.076), (0.090, 0.038)], 0.024, 0.0060),
    ("b_rw", 0.000, [(0.028, 0.158), (0.042, 0.114), (0.040, 0.090), (0.032, 0.066)], 0.005, 0.0100),
    ("b_u1", -0.010, [(0.000, 0.166), (0.006, 0.130), (0.010, 0.106), (0.012, 0.086)], 0.022, 0.0015),
    ("b_u2", 0.030, [(0.040, 0.160), (0.050, 0.122), (0.050, 0.100), (0.044, 0.084)], 0.020, 0.0015),
    ("b_u3", -0.030, [(-0.030, 0.165), (-0.030, 0.128), (-0.026, 0.106), (-0.018, 0.088)], 0.022, 0.0015),
    ("b_l1", -0.020, [(-0.036, 0.166), (-0.042, 0.128), (-0.040, 0.100), (-0.033, 0.074)], 0.026, 0.0050),
    ("b_l2", -0.036, [(-0.056, 0.162), (-0.064, 0.124), (-0.064, 0.096), (-0.058, 0.068)], 0.026, 0.0035),
    ("b_l3", -0.048, [(-0.072, 0.150), (-0.084, 0.110), (-0.086, 0.074), (-0.082, 0.036)], 0.026, 0.0060),
    ("b_lw", -0.012, [(-0.024, 0.160), (-0.048, 0.118), (-0.056, 0.092), (-0.052, 0.062)], 0.005, 0.0105),
]
# 顔まわりの房
# ===== 顔まわりの房 =====
FRAME = [
    {"name": "frame", "w": 0.026, "th": 0.008, "gap": 0.018, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.042, 0.064, 0.200), (0.085, 0.076, 0.138), (0.102, 0.064, 0.062), (0.100, 0.060, -0.010),
             ("clear", 0.092, 0.058, -0.080), ("clear", 0.082, 0.05, -0.150)]},
    {"name": "frame2", "w": 0.036, "th": 0.009, "gap": 0.020, "face": "head", "prof": (0.55, 0.45, 1.6),
     "pts": [(0.060, 0.048, 0.195), (0.100, 0.050, 0.120), (0.110, 0.052, 0.040), (0.106, 0.050, -0.045),
             ("clear", 0.108, 0.05, -0.130), ("clear", 0.096, 0.05, -0.230), ("clear", 0.114, 0.04, -0.320)]},
    {"name": "framew", "w": 0.012, "th": 0.0045, "gap": 0.020, "prof": (0.6, 0.3, 1.5),
     "pts": [(0.080, 0.052, 0.160), (0.118, 0.050, 0.040), (0.102, 0.052, -0.060),
             ("clear", 0.132, 0.050, -0.150),
             ("clear", 0.124, 0.04, -0.260), ("clear", 0.148, 0.03, -0.360)]},
]
# 横髪の房
# ===== 横の房 =====
SIDES = [
    {"name": "side", "w": 0.044, "th": 0.009, "gap": 0.020, "prof": (0.6, 0.45, 2.2),
     "pts": [(0.070, 0.025, 0.190), (0.111, 0.025, 0.085), (0.113, 0.028, -0.025),
             ("clear", 0.124, 0.02, -0.110),
             ("clear", 0.138, 0.018, -0.220), ("clear", 0.134, 0.015, -0.330),
             ("clear", 0.155, 0.0, -0.420)]},
    {"name": "side2", "w": 0.050, "th": 0.009, "prof": (0.6, 0.45, 2.2),
     "pts": [(0.070, -0.010, 0.195), (0.114, -0.012, 0.085), (0.116, -0.018, -0.040), (0.132, -0.035, -0.150),
             (0.150, -0.050, -0.270), (0.146, -0.065, -0.380), (0.176, -0.075, -0.480)]},
]
# ===== 髪の組み立て役 =====
KNOT_AZ, KNOT_EL = 118, 36          # ハーフアップの結び目 (右後ろ)


# {
#   "責務": {"Hair": "この子の髪型を作る髪の組み立て役"},
#   "フィールド": {"knot": "ハーフアップの結び目の位置", "body_bvh": "胸の前の房が避ける表面", "skirt_bvh": "服の表面"},
#   "処理": ["頭頂・前髪・横髪・ハーフアップ・後ろ髪の順に作る"]
# }
class Hair(hs.Builder):
    # ===== 背面へ逃がす =====
    # {
    #   "責務": {"behind": "指定の点を体と服の後ろへ出す"},
    #   "処理": ["後ろ側から光線を当てる", "当たった面より奥へ下げる"],
    #   "引数": {"x": "左右の座標", "y": "前後の座標", "z": "高さ", "gap": "面との隙間"},
    #   "戻り値": {"point": "補正した点"}
    # }
    def behind(self, x, y, z, gap=0.022):
        """体と服の後ろへ出した点。"""
        # 2つの判定木で後ろからレイを飛ばし、面より奥へ下げる
        for t in (self.body_bvh, self.skirt_bvh):
            for dx in (-0.02, 0.0, 0.02):
                hit = t.ray_cast(Vector((x + dx, -1.0, z)), Vector((0, 1, 0)))
                if hit[0] is not None:
                    y = min(y, hit[0].y - gap)
        return Vector((x, y, z))

    # ===== ハーフアップ =====
    # {
    #   "責務": {"half_up": "右後ろのハーフアップを作る"},
    #   "処理": ["左右の髪を結び目へ集める房を作る", "結び目から垂れる束を作る"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def half_up(self):
        # 結び目の位置を決める
        knot = self.on_dome(KNOT_AZ, KNOT_EL, 0.012)
        self.knot = knot
        # 左右の生え際から結び目へ房を集める
        for i, (az, el) in enumerate(((44, 40), (58, 32), (70, 24), (84, 20), (300, 36), (285, 28),
                                      (270, 22))):
            a1 = az if az < 180 else az - 360
            pts = [self.on_dome(a1, el + 8, 0.006)]
            for k in (0.33, 0.66):
                if az < 180:
                    q, e = a1 + (KNOT_AZ - a1) * k, el + (KNOT_EL - el) * k
                else:                                   # 反対側は後ろ頭を回って結び目へ
                    q, e = a1 + (KNOT_AZ - 360 - a1) * k, el + (KNOT_EL - el) * k
                pts.append(self.on_dome(q, e, 0.011))
            pts.append(knot)
            self.A.add("half%d" % i, pts, 0.026, 0.007, self.radial, hs.prof(0.45, 0.4, 2.6), 8, cup=0.25)
        # 結び目から垂れる束を7本作る
        rnd = random.Random(5)
        for i in range(7):                              # 結び目から流れ出る束
            dx = 0.026 + 0.009 * i + rnd.uniform(-0.008, 0.008)
            end = -0.20 - 0.043 * ((i * 4) % 7)
            pts = [knot, knot + Vector((0.020 + dx * 0.2, -0.015, -0.045)),
                   self.P(0.095 + dx * 0.7, -0.085 - 0.004 * i, 0.030),
                   self.P(0.095 + dx * 0.6, -0.11 - 0.005 * i, -0.070),
                   self.P(0.110 + dx * 1.2, -0.13 - 0.004 * i, end * 0.75),
                   self.P(0.105 + dx * 1.7, -0.14 - 0.004 * i, end - 0.07),
                   self.P(0.125 + dx * 2.0, -0.135, end - 0.13)]
            w = 0.040 if i % 3 else 0.022
            self.B.add("tail%d" % i, pts, w, w * 0.25, lambda p, t: Vector((0.55, -0.55, 0.2)),
                       hs.prof(0.25, 0.45, 2.2), 6, cup=0.3)

    # ===== 背中の長い髪 =====
    # {
    #   "責務": {"back": "背中の長い髪を3層で作る"},
    #   "処理": ["層と房ごとに制御点を作る", "体の後ろへ逃がす", "毛先に流れと巻きを付けて追加する"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def back(self):
        """背中の長い髪: 3 層。下へ行くほど広がり、毛先はゆるい S 字。"""
        rnd = random.Random(17)
        # (本数, 半幅, 広がり, 毛先の高さ, 幅, 前後のずれ) の3層
        for layer, (n, half, spread, end, w, dy) in enumerate(((13, 0.092, 0.90, -0.60, 0.072, 0.0),
                                                                (12, 0.100, 1.15, -0.54, 0.054, -0.014),
                                                                (6, 0.090, 1.30, -0.44, 0.024, -0.026))):
            for i in range(n):
                u = i / (n - 1) * 2 - 1
                g = (i + layer) % 3
                x0 = u * half
                # 房ごとに毛先の高さと波の位相を変える
                zend = end - 0.030 * (g == 0) + 0.025 * (g == 2) + rnd.uniform(-0.012, 0.012)
                ph = g * 0.9 + u * 1.6 + layer
                # 頭の丸みに沿う2点から始める
                ctrl = [self.P(x0 * 0.4, self.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                        self.P(x0, self.dome_y(x0, 0.085, -1, 0.007 - dy * 0.3), 0.085)]
                # 下へ行くほど広げて波打たせ、体と服の後ろへ逃がす
                for k in range(1, 10):
                    t = k / 9
                    z = self.head.z + 0.02 + (zend - 0.02) * t
                    x = x0 * (1 + spread * t ** 1.4) + 0.026 * math.sin(t * 2 * math.pi * 1.35 + ph) * min(1,
                            t * 1.6)
                    y = self.head.y - float(np.interp(t, [0, .25, .5, 1], [0.105, 0.115, 0.14, 0.17])) + dy \
                        + 0.016 * math.sin(t * 8 + ph) * t
                    ctrl.append(self.behind(x, y, z, 0.018 - dy * 0.5))
                # 毛先を外へはねさせて、大束ごとに巻きの向きを変える
                ctrl[-1].x += math.copysign(0.022 + 0.014 * (g == 1), u if u else 1) * (1 if g != 2 else -0.5)
                ctrl[-1].z += 0.015 * (g == 1)
                ctrl = hs.curled(ctrl, 0.72, (38, -26, 22)[min(int((u + 1) * 1.5), 2)])    # 大束ごとの毛先の流れ
                self.B.add("back%d_%02d" % (layer, i), ctrl, w * rnd.uniform(0.85, 1.1), 0.010,
                           lambda p, t: Vector((p.x * 2, -1, 0.15)), hs.prof(0.5, 0.45, 1.9), 6, cup=0.3)

    # ===== 作る順番 =====
    # {
    #   "責務": {"build": "髪全体を作る"},
    #   "処理": ["各部の房を順に作る"],
    #   "引数": {},
    #   "戻り値": {"A": "頭の髪", "B": "長い髪"}
    # }
    def build(self):
        self.crown()
        self.bangs()
        self.strands()
        self.half_up()
        self.back()
        self.cap()
        return self.A, self.B


# ===== 胸の前の房 =====
# {
#   "責務": {"keep_outside": "胸の前の房が服に潜らないように手前へ出す"},
#   "処理": ["輪ごとに必要な移動量を測る", "前後でならす", "頂点を動かす"],
#   "引数": {"locks": "房の集まり", "tree": "服の表面の探索木", "head": "頭の位置", "gap": "服との隙間"},
#   "戻り値": []
# }
def keep_outside(locks, tree, head, gap=0.007):
    """胸の前へ下りる房が服に潜らないよう、輪 (10 点) ごとに手前へ出す。前後の輪でならして折れを防ぐ。"""
    # 頭の地肌 (cap) 以外の房を、10頂点の輪ごとに調べる
    for name, base, end in locks.groups:
        if name == "cap":
            continue
        starts = list(range(base, end - 2, 10))
        need = []
        # 首より下で前側にある頂点が服に潜る分を求める
        for r in starts:
            d = 0.0
            for v in locks.verts[r:r + 10]:
                if v.z < head.z - 0.04 and v.y > head.y - 0.02:
                    hit = tree.ray_cast(Vector((v.x, 1.0, v.z)), Vector((0, -1, 0)))
                    if hit[0] is not None:
                        d = max(d, hit[0].y + gap - v.y)
            need.append(d)
        # 手前へ出す量を前後の輪とならしてから、輪ごと動かす
        for _ in range(4):
            need = [max(d, (need[max(i - 1, 0)] + need[min(i + 1, len(need) - 1)]) / 2) for i,
                    d in enumerate(need)]
        for r, d in zip(starts, need):
            for i in range(r, r + 10):
                locks.verts[i] = locks.verts[i] + Vector((0, d, 0))


# ===== 髪のメッシュ =====
# {
#   "責務": {"make_hair": "髪のメッシュを作って骨に付ける"},
#   "処理": ["髪型を指定して組み立てる", "服に潜らないようにする", "メッシュ化して輪郭線を付ける"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体", "head": "頭の位置", "skirt_bvh": "服の表面の探索木"},
#   "戻り値": {"hair": "髪オブジェクトの列", "knot": "結び目の位置"}
# }
def make_hair(arm, face, body, head, skirt_bvh):
    # この子の房の定義を渡して組み立てる
    style = {"palette": PAL, "crown": mh.CROWN, "bangs": BANGS, "strands": FRAME + SIDES}
    b = Hair(V, head, face, body, style)
    b.skirt_bvh = skirt_bvh
    b.body_bvh = skirt_bvh                          # 胸の前の房は肌ではなく服の表面より外を通す
    # 作った後で胸の前の房を服の外へ出し、2つのメッシュにする
    A, B = b.build()
    keep_outside(A, skirt_bvh, head)
    ma, mb = b.materials("white_")
    hair = [A.mesh("white_headhair", ma), B.mesh("white_longhair", mb)]
    for o in hair:
        mh.attach(arm, o)
        V.add_outline(o, 0.0009)
    return hair, b.knot


# ===== 飾りの材質 =====
# ---------------------------------------------------------------- 髪飾り
# {
#   "責務": {"mat": "この子専用の名前で材質を作る"},
#   "処理": ["接頭辞を付けて共通の材質関数を呼ぶ"],
#   "引数": {"key": "材質のキー", "rgb": "色", "kw": "材質関数への追加指定"},
#   "戻り値": {"material": "材質"}
# }
def mat(key, rgb, **kw):
    return V.mat("w_" + key, rgb, **kw)




# ===== 大きいリボン =====
# {
#   "責務": {"add_big_ribbon": "結び目の大きなリボンを作る"},
#   "処理": ["紺の大リボンに青の小リボンを重ねる"],
#   "引数": {"c": "飾りを置く中心", "nrm": "飾りの正面の向き", "u": "飾り面の縦軸", "navy": "紺の材質", "blue": "青の材質", "arm": "アーマチュア"},
#   "戻り値": []
# }
def add_big_ribbon(c, nrm, u, navy, blue, arm):
    V.bow("white_bigbow", c, nrm, 0.084, navy, tail=0.0, roll=-0.25, group=HEAD, arm=arm)
    V.bow("white_bigbow2", c - nrm * 0.008 - u * 0.012, nrm, 0.068, blue, tail=0.0, roll=0.55, group=HEAD,
          arm=arm, knot=False)


# ===== 垂れるリボン =====
# {
#   "責務": {"add_ribbon_tails": "結び目から垂れるリボンを作る"},
#   "処理": ["3本の帯を曲線で垂らす"],
#   "引数": {"c": "飾りを置く中心", "navy": "紺の材質", "blue": "青の材質", "arm": "アーマチュア"},
#   "戻り値": []
# }
def add_ribbon_tails(c, navy, blue, arm):
    # 向きと長さを変えた3本を作る
    for i, (dx, dy, dz, ex, ln, m) in enumerate(((0.020, -0.030, -0.01, 0.075, 0.33, navy),
                                               (-0.012, -0.050, -0.01, 0.030, 0.38, navy),
                                               (0.030, -0.005, -0.02, 0.100, 0.24, blue))):
        p0 = c + Vector((0, 0, -0.005))
        pts = [p0, p0 + Vector((dx + 0.01, dy * 0.6, -0.05)), p0 + Vector((ex * 0.5, dy - 0.03, -ln * 0.4)),
               p0 + Vector((ex * 0.55 + dx, dy - 0.06, -ln * 0.7)), p0 + Vector((ex, dy - 0.05, -ln))]
        strip("white_tail%d" % i, pts, [0.012, 0.020, 0.024, 0.022], m, (0.6, 0.6, 0.2), arm)


# ===== 花飾り =====
# {
#   "責務": {"add_flower": "リボンの中央の花飾りを作る"},
#   "処理": ["外側の花びらを6枚置く", "内側を3枚置く", "中心にハートを置く"],
#   "引数": {"c": "飾りを置く中心", "r": "飾り面の横軸", "u": "飾り面の縦軸", "n": "飾り面の法線", "petal": "花びらの材質", "gem": "中心の宝石色の材質", "gold": "金の材質", "arm": "アーマチュア"},
#   "戻り値": []
# }
def add_flower(c, r, u, n, petal, gem, gold, arm):
    # ===== 花びら1枚 =====
    # {
    #   "責務": {"petal_shape": "花びら1枚と金の縁取りを作る"},
    #   "処理": ["角度に沿うしずく形の輪を作る", "中央へ面を張る", "縁を管で囲む"],
    #   "引数": {"name": "名前", "centre": "花の中心", "ang": "向きの角度", "length": "長さ", "width": "幅", "m": "材質", "lift": "先の反り上がり"},
    #   "戻り値": []
    # }
    def petal_shape(name, centre, ang, length, width, m, lift):
        d = r * math.cos(ang) + u * math.sin(ang)
        s = n.cross(d)
        ring = []
        for k in range(20):
            a = 2 * math.pi * k / 20
            x = 0.5 - 0.5 * math.cos(a)
            y = math.sin(a) * width / 2 * (0.35 + 0.65 * x)
            ring.append(centre + d * (x * length) + s * y + n * (lift * x))
        mid = centre + d * (length * 0.55) + n * (lift * 0.5 + 0.003)
        faces = [(k, (k + 1) % 20, 20) for k in range(20)]
        V.mesh_obj(name, ring + [mid], faces, m, group=HEAD, arm=arm, line=0.0004)
        V.tube(name + "_rim", ring + [ring[0]], 0.0013, gold, seg=6, group=HEAD, arm=arm, line=0.0004,
               cap=False)

    # 花びらを外側6枚、内側3枚重ねて、中心を置く
    fc = c + n * 0.024 + u * 0.006 + r * 0.004
    for k in range(6):
        petal_shape("white_petal%d" % k, fc, math.pi / 2 + k * math.pi / 3, 0.033, 0.022, petal, 0.006)
    for k in range(3):
        petal_shape("white_petal_in%d" % k, fc + n * 0.006, math.pi / 6 + k * 2 * math.pi / 3, 0.017, 0.010,
                    gem, 0.004)
    V.heart("white_flower_core", fc + n * 0.011, n, 0.006, gold, group=HEAD, arm=arm)


# ===== 髪留め =====
# {
#   "責務": {"add_hair_clips": "左の前髪の髪留めを作る"},
#   "処理": ["髪の表面に沿う3本の棒を置く"],
#   "引数": {"head": "頭の位置または頭", "hair": "髪のオブジェクト", "navy": "紺の材質", "blue": "青の材質", "arm": "アーマチュア"},
#   "戻り値": {"surf": "表面の点を返す関数", "cx": "髪留めの中心 x", "cz": "中心の高さ"}
# }
def add_hair_clips(head, hair, navy, blue, arm):
    bvh = V.bvh_of(hair)

    # {
    #   "責務": {"surf": "前髪の表面上の点を返す"},
    #   "処理": ["前から光線を当てて少し浮かせる"],
    #   "引数": {"x": "左右の座標", "z": "高さ"},
    #   "戻り値": {"point": "表面の点"}
    # }
    def surf(x, z):
        hit = bvh.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
        return Vector((x, (hit[0].y if hit[0] else head.y + 0.08) + 0.006, z))

    # 3本の棒を少しずつ違う角度で置く
    cx, cz = -0.066, head.z + 0.146
    for i, (ang, ln, m) in enumerate(((0.95, 0.052, blue), (-0.12, 0.040, navy), (0.95, 0.036, navy))):
        off = Vector((0.008, 0, -0.004)) * (i == 2)
        d = Vector((math.cos(ang), 0, math.sin(ang)))
        pts = [surf(cx + off.x + d.x * ln * (t - 0.5), cz + off.z + d.z * ln * (t - 0.5)) + Vector((0,
                0.0015 * i, 0))
               for t in (0, 0.25, 0.5, 0.75, 1)]
        # 前後位置をそろえ気味にして、髪に沈まないようにする
        y = max(p.y for p in pts)
        pts = [Vector((p.x, (p.y + y) / 2, p.z)) for p in pts]
        V.tube("white_clip%d" % i, pts, 0.0033, m, seg=8, group=HEAD, arm=arm)
    return surf, cx, cz


# ===== 金の蝶 =====
# {
#   "責務": {"add_gold_butterfly": "髪留めの上の金の蝶を作る"},
#   "処理": ["左右に大小の羽の輪を置く"],
#   "引数": {"surf": "前髪の表面の点を返す関数", "cx": "髪留めの中心 x", "cz": "髪留めの中心の高さ", "gold": "金の材質", "arm": "アーマチュア"},
#   "戻り値": []
# }
def add_gold_butterfly(surf, cx, cz, gold, arm):
    b0 = surf(cx + 0.010, cz + 0.024) + Vector((0, 0.004, 0))
    # 左右に大小2枚ずつの羽を輪郭線で作る
    for s in (1, -1):
        for j, (ang, ln) in enumerate(((0.7, 0.019), (-0.5, 0.012))):
            d = Vector((s * math.cos(ang), 0, math.sin(ang)))
            w = Vector((-d.z, 0, d.x)) * ln * 0.32
            V.tube("white_fly%d%d" % (s + 1, j), [b0, b0 + d * ln * 0.6 + w, b0 + d * ln,
                                                  b0 + d * ln * 0.55 - w, b0],
                   0.0013, gold, seg=6, group=HEAD, arm=arm, cap=False)


# ===== 髪飾り全体 =====
# {
#   "責務": {"hair_accessories": "髪飾りを作る"},
#   "処理": ["材質を用意する", "大リボンと垂れを作る", "花飾りを作る", "髪留めと蝶を作る"],
#   "引数": {"arm": "アーマチュア", "head": "頭の位置", "knot": "結び目の位置", "hair": "頭の髪のオブジェクト"},
#   "戻り値": []
# }
def hair_accessories(arm, head, knot, hair):
    # 色ごとの材質を用意する
    navy = mat("navy", NAVY, gloss=0.35, shadow=(0.55, 0.55, 0.75))
    blue = mat("blue", (84, 126, 176), gloss=0.5)
    gold = mat("gold", GOLD, gloss=0.9, shadow=(0.72, 0.6, 0.5))
    petal = mat("petal", (176, 186, 232), gloss=0.7)
    gem = mat("gem", (70, 86, 160), gloss=1.0)
    # 飾りの向きを決め、結び目の少し外を中心にする
    nrm = Vector((0.82, 0.45, 0.35)).normalized()           # 斜め前からも見える向き
    r, u, n = V.frame_of(nrm)
    c = knot + nrm * 0.020
    # リボン、垂れ、花の順に作る
    add_big_ribbon(c, nrm, u, navy, blue, arm)
    hx, hy = head.x, head.y
    add_ribbon_tails(c, navy, blue, arm)

    add_flower(c, r, u, n, petal, gem, gold, arm)

    # 左の前髪の髪留め: 紺と水色の 2 本 + 金の小さな蝶
    surf, cx, cz = add_hair_clips(head, hair, navy, blue, arm)
    add_gold_butterfly(surf, cx, cz, gold, arm)














































# ===== ポーズ =====
# ---------------------------------------------------------------- 本体
# {
#   "責務": {"pose": "立ちポーズを付ける"},
#   "処理": ["腕を下ろして手の向きと指を曲げる", "首を少し傾ける"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose(arm):
    bpy.context.view_layer.update()
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * 0.215, 0.012, 0.915)), Vector((s * 0.35, -1, 0)), 0)
        V.aim_hand(arm, side, (s * 0.06, 0.10, -1), (-s, 0.05, -0.06))
        V.curl_fingers(arm, side, {"Index": (8, 12, 8), "Middle": (14, 18, 10), "Ring": (18, 24, 14),
                                   "Little": (20, 26, 16)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), 4))


# ===== 素体の不要物 =====
# {
#   "責務": {"strip_body": "素体から不要な部品を消す"},
#   "処理": ["髪などのオブジェクトを消す", "元の服と靴の面を消す"],
#   "引数": {"body": "体または身頃のオブジェクト"},
#   "戻り値": []
# }
def strip_body(body):
    # 球と元の髪を消し、上着・靴・後ろ髪の面を削除する
    for o in list(bpy.data.objects):
        if o.name.startswith(("Icosphere", "Hair")):
            bpy.data.objects.remove(o)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    gone = {i for i, m in enumerate(body.data.materials) if any(k in m.name for k in ("Tops", "Shoes",
            "HairBack"))}
    bmesh.ops.delete(bm, geom=[x for x in bm.faces if x.material_index in gone], context="FACES")
    bm.to_mesh(body.data)
    bm.free()


# ===== 下着と服 =====
# {
#   "責務": {"dress_body": "下着と制服を着せる"},
#   "処理": ["下着を足す", "templates の衣装を呼んで組み立てる", "輪郭線と口を整える"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体または身頃のオブジェクト", "head": "頭の位置または頭"},
#   "戻り値": {"coll": "服のコレクション"}
# }
def dress_body(arm, face, body, head):
    V.add_underwear(arm, body)                      # 既存の下着をそのまま
    ctx = outfits.Ctx(V, arm, body, head)
    coll = outfits.build_outfit("white", ctx)
    outfits.follow_underwear(ctx)
    V.add_outline(body, 0.0008)
    V.shape_mouth(face, shrink=0.40, lift=0.0)      # 口だけ少し小さく (顔の他の形は素のまま)
    return coll


# ===== 髪と髪飾り =====
# {
#   "責務": {"add_hair": "髪と髪飾りを作る"},
#   "処理": ["服の表面を避けて髪を作る", "髪飾りを足す"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体または身頃のオブジェクト", "head": "頭の位置または頭", "coll": "服のコレクション"},
#   "戻り値": {"hair": "髪オブジェクト", "acc": "髪飾り"}
# }
def add_hair(arm, face, body, head, coll):
    # 服の表面を、胸の前の房が避ける相手にする
    skirt_bvh = bvh([o for o in coll.objects if o.get("part") in ("skirt", "hem", "sash", "body", "collar")])
    hair, knot = make_hair(arm, face, body, head, skirt_bvh)
    # 飾りで増えたオブジェクトを覚える
    before = set(bpy.data.objects)
    hair_accessories(arm, head, knot, hair[0])
    acc = list(set(bpy.data.objects) - before)
    return hair, acc


# ===== コレクション =====
# {
#   "責務": {"group_hair": "髪をコレクションにまとめる"},
#   "処理": ["新しいコレクションへ移す"],
#   "引数": {"hair": "髪のオブジェクト", "acc": "髪飾りのオブジェクトの列"},
#   "戻り値": []
# }
def group_hair(hair, acc):
    for name, objs in (("hair_white", hair + acc),):
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
        for o in objs:
            mh.move_to(o, c)


# ===== 全体の組み立て =====
# {
#   "責務": {"build": "キャラクター全体を組み立てる"},
#   "処理": ["素体を読んで整える", "材質と服を付ける", "髪を作る", "ポーズを付けて髪を整える"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア"}
# }
def build():
    # 素体を読み込み、不要物を消して色を付ける
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    strip_body(body)
    head = arm.matrix_world @ arm.data.bones[HEAD].head_local
    materials(face, body)
    # 服、髪、ポーズの順に仕上げる
    coll = dress_body(arm, face, body, head)
    hair, acc = add_hair(arm, face, body, head, coll)
    pose(arm)
    mh.settle(V, arm, hair)
    group_hair(hair, acc)
    return arm


# ===== 描画設定 =====
# {
#   "責務": {"setup_render": "描画設定と正投影カメラを用意する"},
#   "処理": ["Cycles を設定する", "カメラを作る"],
#   "引数": {},
#   "戻り値": {"sc": "シーン", "cam": "カメラデータ", "co": "カメラオブジェクト"}
# }
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8 if V.QUICK else 24
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 48
    sc.cycles.filter_width = 1.3
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = True
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    return sc, cam, co


# ===== 背景 =====
# {
#   "責務": {"flatten_background": "描画画像に単色の背景を敷く"},
#   "処理": ["アルファで合成して上書き保存する"],
#   "引数": {"path": "画像のパス"},
#   "戻り値": []
# }
def flatten_background(path):
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    # 透明な部分を単色で埋めて上書きする
    al = a[..., 3:4]
    a[..., :3] = a[..., :3] * al + np.array([0.965, 0.962, 0.975], np.float32) * (1 - al)
    a[..., 3] = 1
    im = bpy.data.images.new("bg", a.shape[1], a.shape[0], alpha=True)
    im.pixels.foreach_set(a[::-1].ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


# ===== 撮影 =====
# {
#   "責務": {"render": "各視点を描画する"},
#   "処理": ["視点ごとにカメラを置いて描く", "背景を敷く"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def render(arm):
    sc, cam, co = setup_render()
    head = V.pbhead(arm, HEAD)
    full = (1.80, (0, 0, 0.855), (800, 1450))
    # 視点ごとの (向き, 写る大きさ, 注視点, 解像度)
    views = {"front": (0,) + full, "angle": (35,) + full, "side": (90,) + full, "back": (180,) + full,
             "face": (0, 0.46, (0, 0, head.z + 0.05), (900, 900)),
             "face34": (32, 0.50, (0, 0, head.z + 0.04), (900, 900)),
             "chest": (20, 0.62, (0, 0, 1.17), (900, 900))}
    only = [a.split("=")[1].split(",") for a in V.ARGS if a.startswith("--views=")]
    only = only[0] if only else ["front", "angle", "side", "back", "face", "face34"]
    scale = 0.6 if V.QUICK else 1.0
    # カメラを回して置き、撮影して背景を敷く
    for name in only:
        yaw, size, tgt, res = views[name]
        y = math.radians(yaw)
        co.location = Vector(tgt) + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        sc.render.resolution_x, sc.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
        path = os.path.join(OUT, name + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        flatten_background(path)


# ===== 比較画像 =====
# {
#   "責務": {"compare": "参考画像と描画を横に並べた画像を作る"},
#   "処理": ["画像がそろっていなければ何もしない", "高さを揃えて連結して保存する"],
#   "引数": {},
#   "戻り値": []
# }
def compare():
    """参考と描画を横に並べる。"""
    # 画像がそろっていなければ作らない
    paths = [REF] + [os.path.join(OUT, n + ".png") for n in ("front", "angle", "back", "face")]
    if not all(os.path.isfile(p) for p in paths):
        return
    H = 1280
    # 顔は幅 900、他は高さ 1280 にそろえ、白い仕切りを挟んで並べる
    cols = []
    for p in paths:
        img = bpy.data.images.load(p)
        w, h = img.size
        nw = int(w * H / h) if "face" not in os.path.basename(p) else 900
        nh = H if "face" not in os.path.basename(p) else int(h * 900 / w)
        img.scale(nw, nh)
        a = V.get_px(img)
        bpy.data.images.remove(img)
        col = np.ones((H, nw, 4), np.float32)
        col[(H - nh) // 2:(H - nh) // 2 + nh] = a
        cols += [col, np.ones((H, 12, 4), np.float32)]
    out = np.concatenate(cols[:-1], 1)
    out[..., 3] = 1
    im = bpy.data.images.new("cmp", out.shape[1], H, alpha=True)
    im.pixels.foreach_set(out[::-1].astype(np.float32).ravel())
    im.filepath_raw, im.file_format = os.path.join(OUT, "compare.png"), "PNG"
    im.save()


# ===== 直接実行 =====
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    arm = build()
    render(arm)
    compare()
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "white.blend"), compress=True)
    print("DONE")
