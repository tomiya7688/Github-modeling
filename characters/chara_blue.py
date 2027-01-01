# ===== このファイルの地図 =====
# 水色の長い髪と黒いウサ耳のキャラを、組み立てから撮影まで行う。
# 呼ばれる順: build
#   -> load (import_base, strip_clothes, materials, 下着, point_ears)
#   -> 服 (outfits) -> make_hair -> cover_ears
#   -> head_items (head_band, bunny_ear, side_bows, flower, hair_pins)
#   -> pose -> plush (ぬいぐるみ)
# その後 render (setup_camera, view_table, compare)。

"""水色の長いストレート髪に黒いウサ耳の子 (立ち姿・膝丈の黒いワンピース)。
素体と顔: bases/Victoria_Rubin.vrm (CC0, 顔の形は変えず色だけ。耳の先だけ少し尖らせる)
実行: blender -b --factory-startup --python-exit-code 1 --python chara_blue.py -- [--quick] [--views=front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備と定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
# sys.dont_write_bytecode: 読み込んだモジュールの .pyc を作らない
import os, sys, math, random
sys.dont_write_bytecode = True
os.environ["MAID_FACE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
import vr_maid as V
import maid_hair
import hair_style
import outfits
# 服を作る部分は templates/chara_blue.py にある。髪や小物でも使う色と部品だけをそこから読む
import templates.chara_blue as outfit_parts
from templates.chara_blue import cloth, mats
outfit_parts.V = V                                # 読み込んだ部品が使う補助モジュールを渡す

OUT = os.path.join(ROOT, "output", "blue")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS
HEAD = "J_Bip_C_Head"
HAIR_COLOR = (172, 220, 246)







# ===== 瞳と肌の絵 =====
# ---------------------------------------------------------------- 顔と体 (色だけ)
# {
#   "責務": {"paint_iris": "瞳のテクスチャを水色に塗り直す"},
#   "処理": ["明るさに応じて色の階調を当てる", "白いハイライトの点を打つ"],
#   "引数": {"a": "瞳の RGBA 配列"},
#   "戻り値": {"a": "塗り直した配列"}
# }
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    # 明るさを水色の濃淡に置き換え、左右の瞳に光の点を描く
    a[..., :3] = V.ramp(V.luma(a), [(0.12, (30, 28, 84)), (0.3, (60, 66, 148)), (0.5, (92, 116, 208)),
                                    (0.68, (150, 164, 240)), (0.85, (236, 214, 255))])
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 30, 232, 20, 24), (cx + 30, 300, 9, 9)):
            dot = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1
            a[..., :3][dot & (a[..., 3] > 0.5)] = 1.0
    return a


# {
#   "責務": {"recolored_images": "素体と顔の元テクスチャから塗り直し画像を作る"},
#   "処理": ["肌と瞳の元画像を探す", "塗り直した画像を登録する"],
#   "引数": {"body": "体のオブジェクト", "face": "顔のオブジェクト"},
#   "戻り値": {"skin": "肌の画像", "iris": "瞳の画像"}
# }
def recolored_images(body, face):
    # 体の肌の絵と、顔の虹彩の絵を探して塗り直す
    iris = None
    skin_img = None
    for m in body.data.materials:
        if "Body_00_SKIN" in m.name:
            skin_img = V.tex_of(m)
    for m in face.data.materials:
        if "EyeIris" in m.name:
            iris = V.new_img("iris_blue", paint_iris(V.get_px(V.tex_of(m))))
    skin = V.new_img("body_blue", V.paint_body_tex(V.get_px(skin_img)))
    return skin, iris


# ===== 材質 =====
# {
#   "責務": {"toon_for": "元マテリアルの部位に応じたトゥーンマテリアルを作る"},
#   "処理": ["名前で肌・顔・瞳・眉・まつ毛などに分ける"],
#   "引数": {"m": "元のマテリアル", "skin": "肌の画像", "iris": "瞳の画像", "face": "顔のオブジェクト"},
#   "戻り値": {"nm": "新しいマテリアル"}
# }
def toon_for(m, skin, iris, face):
    n, img = m.name, V.tex_of(m)
    # 材質名ごとに塗り方を選ぶ
    if "Body_00_SKIN" in n:
        return V.toon(n, skin, shadow=(0.84, 0.60, 0.60), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
    if "Face_00_SKIN" in n:
        return V.toon(n, img, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    if "EyeIris" in n:
        return V.toon(n, iris, shadow=(0.85, 0.8, 0.9), alpha="BLEND")
    if "Brow" in n:
        return V.toon(n, img, tint=V.lin((118, 164, 212)), alpha="BLEND", shadow=(1, 1, 1))
    if "Eyelash" in n or "Eyeline" in n:
        return V.toon(n, img, tint=V.lin((70, 64, 104)), alpha="BLEND", shadow=(1, 1, 1))
    if "Highlight" in n or "Extra" in n:
        return V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
    return V.toon(n, img, shadow=(1, 1, 1), cull=True)


# ===== 材質の差し替え =====
# {
#   "責務": {"materials": "体と顔の全マテリアルを塗り直し版に差し替える"},
#   "処理": ["塗り直し画像を作る", "スロットごとに差し替える"],
#   "引数": {"body": "体のオブジェクト", "face": "顔のオブジェクト"},
#   "戻り値": []
# }
def materials(body, face):
    skin, iris = recolored_images(body, face)
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            o.data.materials[i] = toon_for(m, skin, iris, face)


# ===== 耳の先を尖らせる =====
# {
#   "責務": {"point_ears": "耳の上のふちだけを外上へ引いて尖らせる (顔の輪郭は変えない)"},
#   "処理": ["左右の耳の頂点を選ぶ", "先端に近いほど大きく全シェイプキーを動かす"],
#   "引数": {"face": "顔のオブジェクト", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def point_ears(face, head):
    me = face.data
    keys = me.shape_keys.key_blocks
    # 顔の肌の頂点と、元の形を控える
    skin = {v for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    base = [k.co.copy() for k in keys[0].data]
    # 左右それぞれ、耳の辺りの頂点を集める
    for s in (1, -1):
        ear = [i for i in skin if base[i].x * s > 0.068 and base[i].y < head.y + 0.025
               and head.z + 0.0 < base[i].z < head.z + 0.12]
        if not ear:
            continue
        # 高くて外側にある頂点を耳の先とする
        tip = max(ear, key=lambda i: base[i].z + 0.6 * abs(base[i].x))
        tp = base[tip].copy()
        # 先に近いほど大きく外上へ引く。表情キーすべてに同じ量を足す
        for i in ear:
            w = max(0.0, 1 - (base[i] - tp).length / 0.036) ** 1.8
            if w <= 0:
                continue
            d = Vector((s * 0.050, -0.010, 0.020)) * w
            for k in keys:
                k.data[i].co += d
        print("EAR", s, len(ear), tuple(round(c, 3) for c in tp))
    # 基本の形をメッシュの頂点にも反映する
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


# ===== 素体の読み込み =====
# {
#   "責務": {"import_base": "VRM を読み込み髪と飾りの不要物を消す"},
#   "処理": ["空のシーンに読み込む", "髪と球のオブジェクトを消す"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア", "face": "顔", "body": "体"}
# }
def import_base():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return arm, face, body


# ===== 元の服を外す =====
# {
#   "責務": {"strip_clothes": "体のメッシュから元の服・靴・後ろ髪の面を消す"},
#   "処理": ["対象の材質の面と孤立点を消す", "材質スロットを消す", "元の高さを属性に残す"],
#   "引数": {"body": "体のオブジェクト"},
#   "戻り値": []
# }
def strip_clothes(body):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    # 上着・靴・後ろ髪の面と、残った孤立した頂点を消す
    names = [m.name for m in body.data.materials]
    gone = {i for i, n in enumerate(names) if "Tops" in n or "Shoes" in n or "HairBack" in n}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gone], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(body.data)
    bm.free()
    # 使わなくなった材質枠を後ろから抜く
    for i in sorted(gone, reverse=True):
        body.data.materials.pop(index=i)
    # 元の高さを rest_z として覚える
    body.data.attributes.new("rest_z", "FLOAT", "POINT").data.foreach_set(
        "value", [v.co.z for v in body.data.vertices])


# ===== 素体の用意 =====
# {
#   "責務": {"load": "素体を用意する"},
#   "処理": ["読み込む", "服を消す", "色を差し替え下着を足す", "耳と口の形を直す"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア", "body": "体", "face": "顔", "head": "頭の骨の位置"}
# }
def load():
    arm, face, body = import_base()
    strip_clothes(body)
    materials(body, face)
    V.add_underwear(arm, body)
    head = arm.matrix_world @ arm.data.bones[HEAD].head_local
    # 下着を着せ、耳を尖らせ、口の大きさを整える
    point_ears(face, head)
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    return arm, body, face, head






































































# ===== 髪の色と髪 =====
# ---------------------------------------------------------------- 髪と頭の飾り
# 根元から毛先まで水色で通す (毛先はわずかに青みを足す)
HAIR_PAL = {"stops": [0.0, 0.16, 0.45, 0.75, 1.0],
            "grad": [(160, 208, 244), (184, 228, 250), (170, 218, 248), (156, 204, 246), (164, 196, 246)],
            "dark": (112, 164, 224), "light": (232, 248, 255), "ring": (242, 252, 255),
            "shadow": (0.66, 0.74, 0.90), "shadow_back": (0.64, 0.72, 0.90)}


# {
#   "責務": {"make_hair": "長い髪を作る"},
#   "処理": ["髪型定義から前側と後ろ側のメッシュを作る", "骨に付けて輪郭線を足す"],
#   "引数": {"arm": "アーマチュア", "face": "顔", "body": "体", "head": "頭の骨の位置"},
#   "戻り値": {"hm": "前側の髪", "back": "後ろ側の髪"}
# }
def make_hair(arm, face, body, head):
    # 長い髪の定義に水色の配色を当てて作る
    style = dict(maid_hair.definition("long"), palette=HAIR_PAL)
    b = hair_style.Builder(V, head, face, body, style, length=0.76, volume=0.95)
    A, B = b.build()
    head_m, back_m = b.materials("blue_")
    hm, back = A.mesh("blue_headhair", head_m), B.mesh("blue_back_hair", back_m)
    # 骨に付けて輪郭線を付ける
    for o in (hm, back):
        maid_hair.attach(arm, o)
        V.add_outline(o, 0.0009)
    return hm, back


# ===== 断面が平たい筒 =====
# {
#   "責務": {"loft": "平たい断面の筒を作る (ウサ耳・ぬいぐるみの耳)"},
#   "処理": ["中心線に沿って幅を変えた楕円を並べる", "両端を閉じる"],
#   "引数": {"name": "名前", "spine": "中心線の制御点", "widths": "(位置, 幅) の一覧", "thick": "厚み", "mat_": "マテリアル", "arm": "アーマチュア", "front": "平面の表の向き", "seg": "周の分割数", "line": "輪郭線の太さ"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def loft(name, spine, widths, thick, mat_, arm, front=Vector((0, 1, 0)), seg=20, line=0.001):
    # 中心の曲線に沿って、断面の輪を並べる
    path = V.bez(spine, 8)
    n = len(path)
    rows = []
    for i, p in enumerate(path):
        t = i / (n - 1)
        # 幅は位置ごとに補間し、細い所は厚みも薄くする
        d = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = d.cross(front).normalized()
        nr = side.cross(d).normalized()
        w = float(np.interp(t, [k for k, _ in widths], [v for _, v in widths]))
        rows.append([p + side * (math.cos(a) * w / 2) + nr * (math.sin(a) * thick * min(1, w / 0.02))
                     for a in (2 * math.pi * k / seg for k in range(seg))])
    # 輪どうしを四角の面でつなぎ、両端をふさぐ
    faces = [(r * seg + k, r * seg + (k + 1) % seg, (r + 1) * seg + (k + 1) % seg, (r + 1) * seg + k)
             for r in range(n - 1) for k in range(seg)]
    faces += [tuple(range(seg))[::-1], tuple(range((n - 1) * seg, n * seg))]
    return V.mesh_obj(name, [p for r in rows for p in r], faces, mat_, line=line,
                      group=HEAD if arm else None, arm=arm)


# ===== 耳の根元の髪 =====
# {
#   "責務": {"cover_ears": "耳の根元に刺さる髪を外へ逃がす (尖った先だけを髪の間から出す)"},
#   "処理": ["耳の高さの髪頂点を顔の外側へ押し出す"],
#   "引数": {"face": "顔", "head": "頭の骨の位置", "hairs": "髪のオブジェクト"},
#   "戻り値": []
# }
def cover_ears(face, head, hairs):
    skin = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
    t = V.bvh_of(face, mats=skin)
    for o in hairs:
        # 耳の辺りの高さと幅にある髪の頂点だけを調べる
        for v in o.data.vertices:
            c = v.co
            if not (head.z - 0.01 < c.z < head.z + 0.085 and head.y - 0.04 < c.y < head.y + 0.035 and abs(c.x) > 0.05):
                continue
            s = 1 if c.x > 0 else -1
            # 横から顔へレイを飛ばして表面を探し、内側に入った髪を 5mm 外へ出す
            h = t.ray_cast(Vector((s * 0.5, c.y, c.z)), Vector((-s, 0, 0)))
            if h[0] is not None and abs(h[0].x) + 0.005 > abs(c.x) and abs(h[0].x) < 0.110:
                c.x = s * (abs(h[0].x) + 0.005)


# ===== 髪の表面の点を探す =====
# {
#   "責務": {"on_head": "髪の上面の点を返す"},
#   "処理": ["頭の中心へ向けて光線を当てて外へ浮かせる"],
#   "引数": {"bvh": "髪の探索木", "center": "頭の中心", "th": "左右の角度", "yoff": "前後の傾き", "out": "浮き"},
#   "戻り値": {"p": "点"}
# }
def on_head(bvh, center, th, yoff, out):
    # 中心から外へ向かう方向の表面を、外側からのレイで探す
    d = Vector((math.sin(th), yoff, math.cos(th))).normalized()
    hit = bvh.ray_cast(center + d * 0.5, -d)
    return (hit[0] if hit[0] else center + d * 0.13) + d * out


# {
#   "責務": {"on_hair": "髪の前面の点を返す"},
#   "処理": ["周囲9点に光線を当てて一番手前を取る"],
#   "引数": {"bvh": "髪の探索木", "head": "頭の骨の位置", "x": "横位置", "z": "頭の骨からの高さ", "lift": "浮き"},
#   "戻り値": {"p": "点"}
# }
def on_hair(bvh, head, x, z, lift):
    hit = bvh.ray_cast(Vector((x, 0.6, head.z + z)), Vector((0, -1, 0)))
    # 周り 3x3 の中で一番手前の値を使う (房の隙間に飾りが沈まないように)
    y = max(bvh.ray_cast(Vector((x + dx, 0.6, head.z + z + dz)), Vector((0, -1, 0)))[0].y
            for dx in (-0.008, 0, 0.008) for dz in (-0.008, 0, 0.008)
            if bvh.ray_cast(Vector((x + dx, 0.6, head.z + z + dz)),
                            Vector((0, -1, 0)))[0]) if hit[0] else head.y + 0.06
    return Vector((x, y + lift, head.z + z))


# ===== 頭の飾り =====
# {
#   "責務": {"head_band": "カチューシャの帯を作る"},
#   "処理": ["頭の上を渡る点列をならして筒を通す"],
#   "引数": {"arm": "アーマチュア", "m": "名前→マテリアルの辞書", "bvh": "髪の探索木", "center": "頭の中心"},
#   "戻り値": []
# }
def head_band(arm, m, bvh, center):
    # 頭の上を横切る点列を作り、何度もならして滑らかにする
    pts = [on_head(bvh, center, math.radians(-72 + 144 * i / 36), -0.02, 0.005) for i in range(37)]
    for _ in range(8):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1,
                len(pts) - 1)] + [pts[-1]]
    V.tube("band", pts, 0.0065, m["ear"], group=HEAD, arm=arm)


# {
#   "責務": {"bunny_ear": "片方のウサ耳を作る (右は立て、左は先を少し折る)"},
#   "処理": ["付け根から中心線を作る", "外側と内側を作る"],
#   "引数": {"arm": "アーマチュア", "m": "名前→マテリアルの辞書", "bvh": "髪の探索木", "center": "頭の中心", "s": "左右の符号"},
#   "戻り値": []
# }
def bunny_ear(arm, m, bvh, center, s):
    widths = [(0, 0.022), (0.15, 0.034), (0.55, 0.054), (0.82, 0.044), (1.0, 0.006)]
    # 左右で曲げ方を変えた点列を作る
    b = on_head(bvh, center, math.radians(s * 27), -0.02, -0.004)
    if s > 0:
        rel = [(0, 0, 0), (0.014, -0.006, 0.052), (0.030, -0.014, 0.112), (0.046, -0.022, 0.170),
               (0.056, -0.028, 0.208)]
    else:
        rel = [(0, 0, 0), (0.014, -0.006, 0.055), (0.030, -0.010, 0.110), (0.058, -0.002, 0.148),
               (0.100, 0.020, 0.140)]
    sp = [b + Vector((s * x, y, z)) for x, y, z in rel]
    # 耳本体と、少し手前の内側の色
    loft("ear", sp, widths, 0.0085, m["ear"], arm)
    inner = [p + Vector((0, 0.0085, 0)) for p in sp]
    inner[0] = inner[0].lerp(inner[1], 0.45)
    inner[-1] = inner[-1].lerp(inner[-2], 0.3)
    loft("ear_in", inner, [(0, 0.008), (0.5, 0.028), (0.85, 0.018), (1.0, 0.003)], 0.0022, m["earin"], arm,
         line=0)


# {
#   "責務": {"side_bows": "左右の横髪の黒いリボンと桃色の飾りを作る"},
#   "処理": ["髪の上に蝶結びを置く", "ハートを重ねる"],
#   "引数": {"arm": "アーマチュア", "m": "名前→マテリアルの辞書", "bvh": "髪の探索木", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def side_bows(arm, m, bvh, head):
    black = cloth("blue_ribbon_black", (34, 30, 44), shadow=(0.6, 0.55, 0.7), rim=0.3)
    # 左右の横髪にリボンとハート
    for s in (1, -1):
        p = on_hair(bvh, head, s * 0.084, 0.152, 0.014)
        V.bow("hair_bow", p, Vector((s * 0.55, 1, 0.15)), 0.046, black, tail=2.1, roll=-s * 0.3, group=HEAD,
              arm=arm)
        V.heart("hair_bow_gem", p + Vector((s * 0.006, 0.014, 0)), Vector((s * 0.5, 1, 0.1)), 0.010,
                m["pink2"],
                group=HEAD, arm=arm)


# {
#   "責務": {"flower": "ハート形の花びら5枚の花飾りを作る"},
#   "処理": ["花びらを放射状に置く", "中心を置く"],
#   "引数": {"arm": "アーマチュア", "m": "名前→マテリアルの辞書", "c": "中心", "n": "面の向き", "r": "半径"},
#   "戻り値": []
# }
def flower(arm, m, c, n, r):
    a, u, n = V.frame_of(n)
    # 花びらを円に5枚並べて、中央にハート
    for k in range(5):
        t = 2 * math.pi * k / 5 + 0.3
        d = a * math.cos(t) + u * math.sin(t)
        V.heart("flower_petal", c + d * r * 0.72, n, r * 0.62, m["pink"], depth=0.3,
                roll=t - math.pi / 2, group=HEAD, arm=arm)
    V.heart("flower_core", c + n * r * 0.35, n, r * 0.34, m["white"], group=HEAD, arm=arm)


# {
#   "責務": {"hair_pins": "2本のヘアピンを作る"},
#   "処理": ["髪の上の2点を少し膨らませて結ぶ"],
#   "引数": {"arm": "アーマチュア", "m": "名前→マテリアルの辞書", "bvh": "髪の探索木", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def hair_pins(arm, m, bvh, head):
    # 2本を上下にずらして留める
    for k, dz in enumerate((0.0, -0.017)):
        a = on_hair(bvh, head, -0.064, 0.140 + dz, 0.007)
        b = on_hair(bvh, head, -0.036, 0.150 + dz, 0.007)
        V.tube("hair_pin", [a, (a + b) / 2 + Vector((0, 0.004, 0)), b], 0.0036,
               m["pink" if k == 0 else "pink2"],
               group=HEAD, arm=arm)


# {
#   "責務": {"head_items": "頭の飾り一式を作る"},
#   "処理": ["帯・ウサ耳・横のリボン・花2個・ヘアピンの順に作る"],
#   "引数": {"arm": "アーマチュア", "head": "頭の骨の位置", "hairs": "髪のオブジェクト"},
#   "戻り値": []
# }
def head_items(arm, head, hairs):
    # 髪の表面を基準に、帯・耳・リボン・花・ピンを置く
    m = mats()
    bvh = V.bvh_of(hairs[0])
    center = Vector((0, head.y + 0.002, head.z + 0.085))
    head_band(arm, m, bvh, center)
    for s in (1, -1):
        bunny_ear(arm, m, bvh, center, s)
    side_bows(arm, m, bvh, head)
    flower(arm, m, on_hair(bvh, head, 0.052, 0.170, 0.009), Vector((0.45, 1, 0.3)), 0.020)
    flower(arm, m, on_hair(bvh, head, 0.072, 0.192, 0.008), Vector((0.6, 1, 0.5)), 0.012)
    hair_pins(arm, m, bvh, head)


# ===== ポーズ =====
# ---------------------------------------------------------------- ポーズとぬいぐるみ
# {
#   "責務": {"pose_right_arm": "右腕をぬいぐるみを胸の下で支える形にする"},
#   "処理": ["腕の IK・手の向き・指の曲げを設定する"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose_right_arm(arm):
    V.ik(arm, "R", Vector((0.130, 0.200, 1.050)), Vector((0.8, -0.35, -0.7)), 0)
    V.aim_hand(arm, "R", (-0.85, 0.45, 0.15), (-0.15, -0.15, 0.95))
    V.curl_fingers(arm, "R", {"Index": (18, 26, 18), "Middle": (24, 32, 22), "Ring": (30, 38, 24),
                              "Little": (34, 40, 26)})


# {
#   "責務": {"pose_left_arm": "左腕を体の横へ自然に下ろす"},
#   "処理": ["腕の IK・手の向き・指の曲げを設定する"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose_left_arm(arm):
    V.ik(arm, "L", Vector((-0.270, 0.040, 0.880)), Vector((-0.6, -0.8, 0.1)), 0)
    V.aim_hand(arm, "L", (-0.30, 0.10, -0.95), (0.95, 0.15, -0.30))
    V.curl_fingers(arm, "L", {"Index": (8, 14, 10), "Middle": (14, 22, 14), "Ring": (20, 28, 18),
                              "Little": (22, 28, 18)})


# {
#   "責務": {"pose": "立ち姿のポーズを付ける"},
#   "処理": ["右腕・左腕を設定する", "首と頭を傾ける", "脚を少し開く"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose(arm):
    bpy.context.view_layer.update()
    # 左右の腕を別々に決めてから、首・頭・脚を少し傾ける
    pose_right_arm(arm)
    pose_left_arm(arm)
    V.rot_world(arm, "J_Bip_C_Neck", V.Q((0, 1, 0), -2))
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), -5))
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, "J_Bip_%s_UpperLeg" % side, V.Q((0, 1, 0), s * 1.0))


# ===== ぬいぐるみの形の部品 =====
# {
#   "責務": {"ellipsoid": "楕円体を作る"},
#   "処理": ["ico 球を半径で伸ばして回転する"],
#   "引数": {"name": "名前", "c": "中心", "r": "(x, y, z) の半径", "mat_": "マテリアル", "rot": "回転行列", "line": "輪郭線の太さ"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def ellipsoid(name, c, r, mat_, rot=None, line=0.001):
    bm = bmesh.new()
    # 球を作って3方向に伸ばし、回転して置く
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    bm.verts.ensure_lookup_table()
    R = rot or Matrix.Identity(3)
    verts = [c + R @ Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2])) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return V.mesh_obj(name, verts, faces, mat_, line=line)


# ===== ぬいぐるみ =====
# {
#   "責務": {"plush_at": "ぬいぐるみの胴の座標を世界座標にする"},
#   "処理": ["回転して胴の中心に足す"],
#   "引数": {"o": "胴の中心", "R": "傾き", "x": "横", "y": "前", "z": "上"},
#   "戻り値": {"p": "世界座標"}
# }
def plush_at(o, R, x, y, z):
    return o + R @ Vector((x, y, z))


# {
#   "責務": {"plush_limbs": "ぬいぐるみの片側の脚と腕を作る"},
#   "処理": ["脚と腕の楕円体を置く"],
#   "引数": {"m": "名前→マテリアルの辞書", "o": "胴の中心", "R": "傾き", "s": "左右の符号"},
#   "戻り値": []
# }
def plush_limbs(m, o, R, s):
    # 脚と腕
    ellipsoid("plush_leg", plush_at(o, R, s * 0.028, 0.026, -0.034), (0.018, 0.028, 0.017), m["plush"], R)
    ellipsoid("plush_arm", plush_at(o, R, s * 0.040, 0.020, 0.008), (0.014, 0.018, 0.028), m["plush"],
              Matrix.Rotation(math.radians(s * 28), 3, "Y") @ R)


# {
#   "責務": {"plush_eye": "ぬいぐるみの片側の目・光・頬を作る"},
#   "処理": ["顔の前面に楕円体を置く"],
#   "引数": {"m": "名前→マテリアルの辞書", "o": "胴の中心", "R": "傾き", "s": "左右の符号"},
#   "戻り値": []
# }
def plush_eye(m, o, R, s):
    # 目・光の点・頬
    ellipsoid("plush_eye", plush_at(o, R, s * 0.019, 0.048, 0.082), (0.0062, 0.004, 0.0078), m["eye"], R,
              line=0)
    ellipsoid("plush_glint", plush_at(o, R, s * 0.019 + 0.002, 0.0523, 0.085), (0.0022, 0.0012, 0.0022),
              m["white"], R, line=0)
    ellipsoid("plush_cheek", plush_at(o, R, s * 0.031, 0.042, 0.066), (0.0085, 0.003, 0.0055), m["pink2"], R,
              line=0)


# {
#   "責務": {"plush_ear": "ぬいぐるみの片耳を作る (右は立て、左は倒し気味)"},
#   "処理": ["中心線を作る", "外側と内側を作る"],
#   "引数": {"m": "名前→マテリアルの辞書", "o": "胴の中心", "R": "傾き", "s": "左右の符号"},
#   "戻り値": []
# }
def plush_ear(m, o, R, s):
    # 耳の外側と内側
    tip = (s * 0.052, -0.008, 0.190) if s > 0 else (s * 0.085, 0.006, 0.150)
    sp = [plush_at(o, R, s * 0.020, 0, 0.108), plush_at(o, R, s * 0.032, -0.004, 0.150), plush_at(o, R, *tip)]
    loft("plush_ear", sp, [(0, 0.020), (0.55, 0.031), (1.0, 0.012)], 0.0075, m["plush"], None)
    loft("plush_earin", [p + Vector((0, 0.0076, 0)) for p in sp],
         [(0, 0.006), (0.55, 0.016), (1.0, 0.004)], 0.0016, m["pink2"], None, line=0)


# {
#   "責務": {"plush_muzzle": "ぬいぐるみの鼻先と首のリボンを作る"},
#   "処理": ["口元・鼻・蝶結びを置く"],
#   "引数": {"m": "名前→マテリアルの辞書", "o": "胴の中心", "R": "傾き"},
#   "戻り値": []
# }
def plush_muzzle(m, o, R):
    # 鼻先・鼻・首のリボン
    ellipsoid("plush_muzzle", plush_at(o, R, 0, 0.044, 0.064), (0.017, 0.010, 0.012), m["white"], R,
              line=0.0005)
    ellipsoid("plush_nose", plush_at(o, R, 0, 0.0545, 0.069), (0.0052, 0.003, 0.0038), m["pink"], R, line=0)
    V.bow("plush_bow", plush_at(o, R, 0, 0.043, 0.036), Vector((0, 1, 0)), 0.030, m["pink"], tail=1.0)


# {
#   "責務": {"attach_to_hand": "ぬいぐるみの部品を右手の骨に付ける"},
#   "処理": ["専用コレクションへ移す", "位置を保ったまま骨の子にする"],
#   "引数": {"arm": "アーマチュア", "before": "作る前のオブジェクト集合"},
#   "戻り値": []
# }
def attach_to_hand(arm, before):
    # 専用のコレクションに移し、見た目の位置を保ったまま右手の骨を親にする
    coll = bpy.data.collections.new("plush")
    bpy.context.scene.collection.children.link(coll)
    bpy.context.view_layer.update()
    for ob in set(bpy.data.objects) - before:
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        mw = ob.matrix_world.copy()
        ob.parent, ob.parent_type, ob.parent_bone = arm, "BONE", "J_Bip_R_Hand"
        bpy.context.view_layer.update()
        ob.matrix_world = mw


# {
#   "責務": {"plush": "右手に抱えるぬいぐるみを作る"},
#   "処理": ["胴の位置を手から決める", "胴・頭・手足・顔・耳・鼻先を作る", "手の骨に付ける"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def plush(arm):
    m = mats()
    # 右手の指の付け根寄りに胴を置く
    hand = V.pbhead(arm, "J_Bip_R_Middle1").lerp(V.pbhead(arm, "J_Bip_R_Hand"), 0.3)
    o = hand + Vector((-0.012, 0.028, 0.050))          # 胴の中心
    before = set(bpy.data.objects)
    # 胴、頭、左右の手足と顔、鼻の順に作って手に付ける
    R = Matrix.Rotation(math.radians(9), 3, "Y")
    ellipsoid("plush_body", o, (0.043, 0.036, 0.047), m["plush"], R)
    head = plush_at(o, R, 0, 0.006, 0.076)
    ellipsoid("plush_head", head, (0.052, 0.045, 0.044), m["plush"], R)
    for s in (1, -1):
        plush_limbs(m, o, R, s)
        plush_eye(m, o, R, s)
        plush_ear(m, o, R, s)
    plush_muzzle(m, o, R)
    attach_to_hand(arm, before)


# ===== 撮影 =====
# ---------------------------------------------------------------- 撮影
# {
#   "責務": {"setup_camera": "レンダー設定とカメラを用意する"},
#   "処理": ["Cycles と透明背景を設定する", "正投影カメラを作る"],
#   "引数": {},
#   "戻り値": {"co": "カメラのオブジェクト", "cam": "カメラ"}
# }
def setup_camera():
    sc = bpy.context.scene
    # Cycles の設定と、背景が透明な平行投影カメラ
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8 if QUICK else 32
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
    return co, cam


# {
#   "責務": {"view_table": "撮影する視点の表を作る"},
#   "処理": ["頭の高さに合わせて顔と耳の注視点を決める"],
#   "引数": {"head": "頭の骨の位置"},
#   "戻り値": {"views": "名前→(角度, 写す大きさ, 注視点, 解像度)"}
# }
def view_table(head):
    # 視点ごとの (向き, 写る大きさ, 注視点, 解像度)
    full = (2.08, (0, 0, 0.955), (900, 1500))
    return {"front": (0,) + full, "angle": (35,) + full, "back": (180,) + full,
            "face": (0, 0.64, (0, 0, head.z + 0.095), (1200, 1200)),
            "chest": (20, 0.62, (0, 0, 1.17), (1000, 1000)), "hip": (140, 0.7, (0, 0, 0.95), (900, 900)),
            "feet": (25, 0.5, (0, 0, 0.17), (900, 900)),
            "ear": (65, 0.2, (0.05, 0, head.z + 0.06), (700, 700))}


# {
#   "責務": {"render": "指定視点の画像を撮影する"},
#   "処理": ["視点を選ぶ", "カメラを回して撮り背景を付ける", "主要4視点がそろえば比較画像を作る"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def render(arm):
    # --views= が無ければ基本の4枚
    os.makedirs(OUT, exist_ok=True)
    sc = bpy.context.scene
    co, cam = setup_camera()
    views = view_table(V.pbhead(arm, HEAD))
    only = [a.split("=")[1].split(",") for a in ARGS if a.startswith("--views=")]
    only = only[0] if only else ["front", "angle", "back", "face"]
    scale = 0.6 if QUICK else 1.0
    # カメラを回して置き、撮影して背景を敷く
    for name in only:
        yaw, size, tgt, res = views[name]
        y = math.radians(yaw)
        tgt = Vector(tgt)
        co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        sc.render.resolution_x, sc.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
        sc.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)
        V.background(sc.render.filepath)
    # 基本の4枚がそろったときだけ比較画像を作る
    if {"front", "angle", "back", "face"} <= set(only):
        compare()


# {
#   "責務": {"compare": "正面・斜め・後ろ・顔を横に並べた比較画像を作る"},
#   "処理": ["4枚を読み込む", "高さをそろえて連結し保存する"],
#   "引数": {},
#   "戻り値": []
# }
def compare():
    # 4枚を読み、高さの違いは白の余白で埋めて横につなぐ
    ims = []
    for n in ("front", "angle", "back", "face"):
        im = bpy.data.images.load(os.path.join(OUT, n + ".png"))
        ims.append(V.get_px(im))
        bpy.data.images.remove(im)
    H = max(a.shape[0] for a in ims)
    ims = [np.pad(a, (((H - a.shape[0]) // 2, H - a.shape[0] - (H - a.shape[0]) // 2), (0, 0), (0, 0)),
                  constant_values=1) for a in ims]
    a = np.concatenate(ims, 1)
    out = bpy.data.images.new("cmp", a.shape[1], H, alpha=True)
    out.pixels.foreach_set(np.ascontiguousarray(a[::-1], np.float32).ravel())
    out.filepath_raw, out.file_format = os.path.join(OUT, "compare.png"), "PNG"
    out.save()
    bpy.data.images.remove(out)


# ===== 組み立て =====
# {
#   "責務": {"build": "キャラ全体を組み立てる"},
#   "処理": ["素体を用意する", "templates の衣装を呼んで着せる", "髪・頭の飾り・ポーズ・ぬいぐるみを足す"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア"}
# }
def build():
    # 素体と服
    arm, body, face, head = load()
    ctx = outfits.Ctx(V, arm, body, head)
    outfits.build_outfit("chara_blue", ctx)
    outfits.follow_underwear(ctx)
    V.add_outline(body, 0.00105)
    # 髪と飾りを作り、ポーズを付けてから髪をなじませる
    hairs = make_hair(arm, face, body, head)
    cover_ears(face, head, hairs)
    head_items(arm, head, hairs)
    pose(arm)
    maid_hair.settle(V, arm, hairs)
    # ぬいぐるみはポーズの後で手の位置に合わせて作る
    plush(arm)
    return arm


# ===== 直接実行 =====
if __name__ == "__main__":
    arm = build()
    render(arm)
    if not QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "blue.blend"), compress=True)
    print("DONE")
