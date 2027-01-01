# ===== このファイルの地図 =====
# 桃色の髪のキャラを、組み立てから撮影と比較画像まで行う。
# 呼ばれる順: build
#   -> load_base -> strip_body -> materials (paint_iris, paint_face)
#   -> dress_up (下着, lift_bra_straps, 服)
#   -> make_hair (hair_definition, side_locks)
#   -> pose (pose_arms, pose_head, pose_legs)
# その後 V.render と compare。

# 桃色の長い髪の女の子キャラクターを作る Blender 用コード。
# 顔の色、髪、ポーズ、比較画像を担当する。服は templates/pink_jirai.py を呼ぶ。
"""桃色の長い髪の女の子 (薄桃ブラウス + 黒のハイウエストサスペンダースカート + 黒の長い靴下)。
土台: bases/Victoria_Rubin.vrm (素顔 1 と素体。形は変えず、色で特徴を出す。口だけ少し小さく)。
実行: blender -b --factory-startup -t 2 --python-exit-code 1 --python chara_pink.py -- [--quick] [--views=front,face]
出力: output/pink/ (compare.png, pink.blend)

服は outfits の仕組みに "pink_jirai" として登録する (部品ごとの色・柄、飾り、体型調整がそのまま使える)。
髪型 (docs/hair_guide.md の順で決めたもの): ツーサイドアップ + 腰下までのゆるい波。
  分け目はつむじ放射 / 束ね位置は頭の左右上 (黒リボン) / 前髪は目の上の束感 / もみあげは胸まで / 毛先はゆるく外へ。
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備と定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math, os, random, sys

# 出力先と参考画像。顔は1番を使う
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "pink")
REF = os.environ.get("PINK_REF",
                     "/root/.claude/uploads/22df2a8b-3cc9-57bf-bd5d-3f7f4b6326ef/0ef85abf-image.webp")
os.environ["MAID_FACE"] = "1"
os.environ["MAID_OUT"] = OUT
sys.path.insert(0, ROOT)

import bpy, bmesh
import numpy as np
from mathutils import Vector

import vr_maid as V
import maid_hair as mh
import hair_style
import outfits
# 服を作る部分は templates/pink_jirai.py にある。髪や小物でも使う色と部品だけをそこから読む
import templates.pink_jirai as outfit_parts
from templates.pink_jirai import BLACK
outfit_parts.V = V                                # 読み込んだ部品が使う補助モジュールを渡す

# 服を登録するときの名前と、髪の配色
KEY = "pink_jirai"
# 根元から毛先まで桃色 (毛先は少し淡く明るい)
HAIR_PAL = {"stops": mh.PALETTE["stops"], "grad": [(226, 166, 206), (242, 188, 224), (240, 184, 222), (246,
        200, 232),
                                                   (252, 222, 242)],
            "dark": (208, 134, 186), "light": (255, 238, 250), "ring": (255, 240, 250),
            "shadow": (0.86, 0.66, 0.82), "shadow_back": (0.83, 0.63, 0.82)}


# ===== 瞳と頬の絵 =====
# ================================================================ 顔の色
# {
#   "責務": {"paint_iris": "瞳を紫にして光を描く"},
#   "処理": ["明るさで紫の階調にする", "明かりと白い点を描く"],
#   "引数": {"a": "瞳の画素配列"},
#   "戻り値": {"a": "塗り直した配列"}
# }
def paint_iris(a):
    a = a.copy()
    a[..., :3] = V.ramp(V.luma(a), [(0.10, (48, 8, 78)), (0.28, (102, 24, 148)), (0.48, (168, 52, 206)),
                                    (0.68, (224, 112, 240)), (0.88, (252, 208, 255))])
    # s: 1024 幅を基準にした倍率
    s = a.shape[1] / 1024
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]] / s
    # 左右の瞳の下側に明るい色を重ね、光の点を3つ描く
    on = a[..., 3] > 0.5
    for cx in (256, 768):
        low = np.clip(1 - (((xx - cx) / 70) ** 2 + ((yy - 318) / 36) ** 2), 0, 1) * on
        V.blend(a, low * 0.8, np.array((1.0, 0.72, 1.0), np.float32))
        for hx, hy, rx, ry in ((cx - 30, 226, 24, 28), (cx + 30, 290, 11, 11), (cx + 14, 312, 6, 6)):
            a[..., :3][((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1 & on] = 1.0
    return a


# ===== 頬 =====
# {
#   "責務": {"paint_face": "頬の赤みを足す"},
#   "処理": ["両頬にぼかした色を混ぜる"],
#   "引数": {"a": "顔の画素配列"},
#   "戻り値": {"a": "塗り直した配列"}
# }
def paint_face(a):
    """頬の赤みを足すだけ (形や描き込みはそのまま)。"""
    a = a.copy()
    s = a.shape[1] / 1024
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]] / s
    # 左右の頬に赤みを重ねる
    for cx in (322, 702):
        k = np.clip(1 - (((xx - cx) / 70) ** 2 + ((yy - 668) / 30) ** 2), 0, 1) ** 1.3
        V.blend(a, k * 0.45, np.array((1.0, 0.60, 0.68), np.float32))
    return a


# ===== 材質 =====
# {
#   "責務": {"materials": "体と顔の材質を作り直す"},
#   "処理": ["テクスチャを作り材質名ごとに差し替える"],
#   "引数": {"body": "体", "face": "顔"},
#   "戻り値": []
# }
def materials(body, face):
    lin, toon = V.lin, V.toon

    # {
    #   "責務": {"tex": "指定の材質の画像を返す"},
    #   "処理": ["材質名の一致する物の画像を取る"],
    #   "引数": {"o": "オブジェクト", "key": "材質名の一部"},
    #   "戻り値": {"image": "画像"}
    # }
    def tex(o, key):
        return V.tex_of(next(m for m in o.data.materials if key in m.name))

    # 肌・瞳・顔の絵を塗り直す
    skin = V.new_img("body_pink", V.paint_body_tex(V.get_px(tex(body, "Body_00_SKIN"))))
    iris = V.new_img("iris_violet", paint_iris(V.get_px(tex(face, "EyeIris"))))
    cheek = V.new_img("face_pink", paint_face(V.get_px(tex(face, "Face_00_SKIN"))))
    # 材質名ごとに塗り方を選んで置き換える
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n, img = m.name, V.tex_of(m)
            if "Body_00_SKIN" in n:
                nm = toon(n, skin, shadow=(0.86, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
            elif "Face_00_SKIN" in n:
                nm = toon(n, cheek, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
            elif "EyeIris" in n:
                nm = toon(n, iris, shadow=(0.85, 0.8, 0.9), alpha="BLEND")
            elif "Brow" in n:
                nm = toon(n, img, tint=lin((190, 120, 164)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Eyelash" in n or "Eyeline" in n:
                nm = toon(n, img, tint=lin((104, 44, 84)), alpha="BLEND", shadow=(1, 1, 1))
            elif "Highlight" in n or "Extra" in n:
                nm = toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
            else:
                nm = toon(n, img, shadow=(1, 1, 1), cull=True)
            o.data.materials[i] = nm


# ===== 髪型の定義 =====
# ================================================================ 髪
# {
#   "責務": {"side_locks": "ツーサイドアップ片側の房の一覧を作る"},
#   "処理": ["3つの大束に分けて10本作る"],
#   "引数": {"s": "左右の符号", "sk": "左右の文字"},
#   "戻り値": {"out": "房の設定"}
# }
def side_locks(s, sk):
    """ツーサイドアップの細めの束: 大束 3 つで毛先をそろえる。"""
    rnd = random.Random(51 if s > 0 else 63)
    out = []
    # 10本の房を、長さと反りの3組に分ける
    for i in range(10):
        g = i % 3
        out.append({"name": "up_%s%02d" % (sk, i), "ang": 2 * math.pi * i / 10 + rnd.uniform(-0.15, 0.15),
                    "rad": rnd.uniform(0.5, 1.0), "len": [1.0, 0.9, 0.8][g] + rnd.uniform(-0.04, 0.0),
                    "ph": g * 0.8 + (0.4 if s > 0 else 1.3), "amp": 0.030, "w": rnd.uniform(0.032, 0.048),
                    "flare": [0.02, -0.015, 0.01][g], "curl": (35.0, -30.0, 22.0)[g],
                    "to": (2 * math.pi * g / 3 + 0.3, 0.7)})
    return out


# ===== 髪型全体 =====
# {
#   "責務": {"hair_definition": "このキャラクターの髪型定義を作る"},
#   "処理": ["メイドの定義を元に幕と束と配色を指定する"],
#   "引数": {},
#   "戻り値": {"definition": "Builder に渡す定義"}
# }
def hair_definition():
    # 横の房は体から少し離れ気味にする
    strands = [dict(st, gap=st.get("gap", 0.012) + 0.012) for st in mh.FRAME + mh.SIDES]
    return {"crown": mh.CROWN, "bangs": mh.BANGS, "strands": strands,
            "sheets": [dict(mh.BACK, n=19, half=0.108, end=-0.64, spread=0.9, amp=0.030, flick=0.35,
                            w=(0.058, 0.076), thin=0.9, prof=(0.5, 0.45, 1.7))],
            "bundles": [{"spine": [(0.102, -0.012, 0.165), (0.160, -0.030, 0.158), (0.200, -0.040, 0.075),
                                   (0.192, -0.040, -0.040), (0.222, -0.050, -0.165), (0.262, -0.055, -0.270),
                                   (0.258, -0.060, -0.380)],
                         "radius": [(0, 0.005), (0.12, 0.022), (0.4, 0.040), (0.65, 0.038), (1.0, 0.024)],
                         "locks": side_locks, "points": 18, "gather": 0.75, "curl_from": 0.78, "tip": 2.0}],
            "palette": HAIR_PAL}


# ===== 髪と結び目 =====
# {
#   "責務": {"make_hair": "髪と結び目の黒リボンを作る"},
#   "処理": ["房を組んで付ける", "コレクションへ移す", "リボンを付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "face": "顔", "body": "体", "head": "頭の骨の位置"},
#   "戻り値": {"objs": "髪2つ"}
# }
def make_hair(arm, face, body, head):
    # 髪を作って骨に付け、専用のコレクションに入れる
    b = hair_style.Builder(V, head, face, body, hair_definition())
    A, B = b.build()
    head_m, back_m = b.materials("pink_")
    objs = [A.mesh("pink_headhair", head_m), B.mesh("pink_backhair", back_m)]
    for o in objs:
        mh.attach(arm, o)
        V.add_outline(o, 0.0009)
    coll = mh.collection("pink_two_side_up")
    for o in objs:
        mh.move_to(o, coll)
    # 左右の結び目に黒リボンを付け、同じコレクションに入れる
    ribbon = V.mat("hair_ribbon", BLACK, shadow=(0.6, 0.52, 0.72), rim=0.2)
    before = set(bpy.data.objects)
    for s in (1, -1):
        c = head + Vector((s * 0.128, 0.030, 0.170))
        V.bow("tie_bow_%s" % ("R" if s > 0 else "L"), c, Vector((s * 0.45, 1, 0.25)).normalized(), 0.070,
              ribbon,
              tail=2.3, roll=-s * 0.22, group=hair_style.HEAD_BONE, arm=arm)
    for o in set(bpy.data.objects) - before:
        mh.move_to(o, coll)
    return objs


































































# ===== 肩ひもの直し =====
# ================================================================ 本体
# {
#   "責務": {"lift_bra_straps": "落ちた下着の肩ひもの点を肩の上へ戻す"},
#   "処理": ["低い頂点を肩の高さへ移す"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def lift_bra_straps(body):
    """vr_maid の肩ひもは、肩の上を測る光線が体の内側から出ると点が脚まで落ちる (黒い靴下から白く出る)。
    落ちた点だけ肩の上へ戻す。下着の形と色は変えない。"""
    # 体の肌を目印にして、1.1m より下に落ちた点だけを肩の上へ戻す
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    tree = V.bvh_of(body, mats=skin)
    for o in bpy.data.objects:
        if o.name.startswith("bra_strap"):
            for v in o.data.vertices:
                if v.co.z < 1.1:
                    h = tree.ray_cast(Vector((v.co.x, v.co.y, 1.46)), Vector((0, 0, -1)))
                    v.co.z = (h[0].z if h[0] else 1.40) + 0.003


# ===== ポーズ =====
# {
#   "責務": {"pose_arms": "両腕と手と指を置く"},
#   "処理": ["手首の位置・手の向き・指の曲げを決める"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_arms(arm):
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * 0.262, 0.035, 0.975)), Vector((s * 0.7, -0.7, 0)), 0)
        V.aim_hand(arm, side, (s * 0.28, 0.10, -1), (-s, 0.12, -0.2))
        V.curl_fingers(arm, side, {"Index": (8, 14, 10), "Middle": (16, 22, 16), "Ring": (22, 28, 20),
                                   "Little": (24, 30, 22)})


# {
#   "責務": {"pose_head": "頭を少し傾ける"},
#   "処理": ["頭の骨を回す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_head(arm):
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), 4))


# {
#   "責務": {"pose_legs": "脚を少し開く"},
#   "処理": ["腿の骨を回す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_legs(arm):
    for side, s in (("R", 1), ("L", -1)):
        V.rot_world(arm, "J_Bip_%s_UpperLeg" % side, V.Q((0, 1, 0), s * 1.0))


# ===== ポーズ全体 =====
# {
#   "責務": {"pose": "立ちポーズを付ける"},
#   "処理": ["腕・頭・脚の順に付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose(arm):
    bpy.context.view_layer.update()
    pose_arms(arm)
    pose_head(arm)
    pose_legs(arm)


# ===== 素体の読み込み =====
# {
#   "責務": {"load_base": "土台を読み込む"},
#   "処理": ["不要な髪と目印を削除する"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュアオブジェクト", "face": "顔", "body": "体"}
# }
def load_base():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    imp = V.import_vrm("Victoria_Rubin")
    arm, face, body = imp["Armature"], imp["Face"], imp["Body"]
    bpy.data.objects.remove(imp["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return arm, face, body


# ===== 元の服を外す =====
# {
#   "責務": {"strip_body": "元の服を外して素体にする"},
#   "処理": ["肌以外の面を消し rest_z を残す"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def strip_body(body):
    # 元の服・靴・後ろ髪を外して素体にする
    bm = bmesh.new()
    bm.from_mesh(body.data)
    skin = {i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name}
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.to_mesh(body.data)
    bm.free()
    # 基本姿勢の高さを頂点属性に残す
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])


# ===== 下着と服 =====
# {
#   "責務": {"dress_up": "下着と服を着せる"},
#   "処理": ["下着を作る", "templates の衣装を呼んで作る", "下着を追従させる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "body": "体", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def dress_up(arm, body, head):
    V.add_underwear(arm, body)
    lift_bra_straps(body)
    ctx = outfits.Ctx(V, arm, body, head)
    outfits.build_outfit(KEY, ctx)
    outfits.follow_underwear(ctx)


# ===== 全体の組み立て =====
# {
#   "責務": {"build": "キャラクター全体を組み立てる"},
#   "処理": ["素体を作る", "材質と服を整える", "髪を作る", "ポーズを付けて髪を垂らす"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュアオブジェクト"}
# }
def build():
    # 素体、材質、服の順に整える
    arm, face, body = load_base()
    strip_body(body)
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    materials(body, face)
    dress_up(arm, body, head)
    V.add_outline(body, 0.00105)
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    # 髪を作り、ポーズを付けてからなじませる
    hair = make_hair(arm, face, body, head)
    pose(arm)
    mh.settle(V, arm, hair)
    return arm


# ===== 比較画像 =====
# {
#   "責務": {"compare": "参考画像と出力を並べた画像を保存する"},
#   "処理": ["ある画像を高さをそろえて連結し保存する"],
#   "引数": {},
#   "戻り値": []
# }
def compare():
    """参考画像 | 正面 | 斜め | 後ろ | 顔 を 1 枚に並べる。"""
    H = 1200
    tiles = []
    # 参考画像と4枚を、高さをそろえて読む (顔だけ 3/4 の高さ)
    for path in (REF, *(os.path.join(OUT, n + ".png") for n in ("front", "angle", "back", "face"))):
        if not os.path.isfile(path):
            continue
        img = bpy.data.images.load(path)
        w, h = img.size
        hh = H if not path.endswith("face.png") else H * 3 // 4
        img.scale(w * hh // h, hh)
        a = V.get_px(img)
        bpy.data.images.remove(img)
        # 上下中央に置いた不透明な板にする
        t = np.ones((H, a.shape[1], 4), np.float32)
        t[(H - hh) // 2:(H - hh) // 2 + hh] = a
        t[..., 3] = 1
        tiles.append(t)
    # 横につないで保存する
    a = np.concatenate(tiles, 1)
    img = V.new_img("compare", a)
    img.filepath_raw = os.path.join(OUT, "compare.png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


# ===== 直接実行 =====
if __name__ == "__main__":
    arm = build()
    V.render(arm)
    compare()
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "pink.blend"), compress=True)
    print("DONE")
