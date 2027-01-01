# ===== このファイルの地図 =====
# プリセット形式のキャラの「素体と顔」。
#   load -> strip_faces
#   color_face -> paint_iris, paint_blush, face_material, other_eye
#   color_body -> paint_bare_legs
#   set_expression

# 参考画像プリセットの5人に共通する「素体と顔」の Blender コード。
# 素体の読み込み、瞳・眉・まつ毛・頬の色、表情キーを扱う。素顔の形は変えない (色と表情キーだけ)。
"""素体の読み込みと顔の色付け。V は vr_maid モジュール (呼ぶ側が MAID_FACE などを設定してから読み込む)。"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みと定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh
import numpy as np

import expressions as E

# 素顔の提供元 (素顔4)
FACE_OWNER = "Sendagaya_Shino"


# ===== 素体 =====
# {
#   "責務": {"load": "体と素顔を読み込み、後ろ髪の面を消す"},
#   "処理": ["体を読み込んで顔を差し替える", "不要な物を消す", "元の高さを属性に残す"],
#   "引数": {"V": "vr_maid モジュール"},
#   "戻り値": {"arm": "アーマチュア", "face": "顔", "body": "体"}
# }
def load(V):
    # 体を読み、元の髪と不要な球を消して、顔を差し替える
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    face = V.swap_face(arm, face, FACE_OWNER)
    # 後ろ髪の面を消し、元の高さを rest_z として覚える
    strip_faces(body, "HairBack")
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])
    return arm, face, body


# ===== 面の削除 =====
# {
#   "責務": {"strip_faces": "指定した材質の面を体から消す"},
#   "処理": ["材質名の一致する面を削除する"],
#   "引数": {"body": "体のオブジェクト", "key": "材質名の一部"},
#   "戻り値": []
# }
def strip_faces(body, key):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = [f for f in bm.faces if key in names[f.material_index]]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()


# ===== 瞳の色 =====
# {
#   "責務": {"paint_iris": "虹彩を上が濃く下が明るい指定の色にして光点を描く"},
#   "処理": ["高さで色を混ぜる", "元の暗い部分を残す", "左右の目に白い光点を足す"],
#   "引数": {"V": "vr_maid モジュール", "a": "虹彩の画素配列", "colors": "[上, 中, 下] の sRGB"},
#   "戻り値": {"a": "塗り替えた画素配列"}
# }
def paint_iris(V, a, colors):
    a = a.copy()
    h, w = a.shape[:2]
    # 絵の幅 1024 を基準にした座標
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 瞳の上端から下端までの割合
    t = np.clip((yy - 200) / 150.0, 0, 1)
    # 明るさと高さから色を決める
    lum = V.luma(a)
    c = V.ramp(t, [(0.05, tuple(colors[0])), (0.5, tuple(colors[1])), (0.95, tuple(colors[2]))])
    shade = np.clip(0.55 + lum * 0.9, 0.55, 1.12)[..., None]
    a[..., :3] = np.clip(c * shade, 0, 1)
    # 左右の瞳に光の点を描く
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 32, 226, 22, 26), (cx + 30, 300, 10, 10)):
            d = (((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1) & (a[..., 3] > 0.5)
            a[..., :3][d] = (1.0, 0.99, 1.0)
    return a


# ===== 頬 =====
# {
#   "責務": {"paint_blush": "顔の肌の絵に頬の赤みを足す"},
#   "処理": ["左右の頬に楕円の赤みを重ねる"],
#   "引数": {"a": "肌の画素配列", "amount": "赤みの強さ"},
#   "戻り値": {"a": "塗った画素配列"}
# }
def paint_blush(a, amount):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 左右の頬に楕円の赤みを重ねる
    for cx in (322, 702):
        r = ((xx - cx) / 66.0) ** 2 + ((yy - 668) / 25.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.5 * amount)[..., None]
        a[..., :3] = a[..., :3] * (1 - k) + np.array([1.0, 0.60, 0.66], np.float32) * k
    return a


# ===== 顔の材質 =====
# {
#   "責務": {"face_material": "顔の材質1つを描画用の材質にする"},
#   "処理": ["材質名の種類ごとに色と影を選ぶ"],
#   "引数": {"V": "vr_maid モジュール", "name": "材質名", "img": "元の画像", "painted": "塗り替えた画像 (iris, skin)", "cfg": "キャラの設定"},
#   "戻り値": {"material": "新しい材質"}
# }
def face_material(V, name, img, painted, cfg):
    # 材質名ごとに塗り方を選ぶ。肌と瞳は塗り直した絵を使う
    if "Face_00_SKIN" in name:
        return V.toon(name, painted["skin"], shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    if "EyeIris" in name:
        return V.toon(name, painted["iris"], shadow=(0.86, 0.82, 0.92), alpha="BLEND")
    if "Brow" in name:
        return V.toon(name, img, tint=V.lin(cfg["brow"]), alpha="BLEND", shadow=(1, 1, 1))
    if "Eyelash" in name or "Eyeline" in name:
        return V.toon(name, img, tint=V.lin(cfg["lash"]), alpha="BLEND", shadow=(1, 1, 1))
    if "Highlight" in name or "Extra" in name:
        return V.toon(name, img, alpha="BLEND", shadow=(1, 1, 1))
    return V.toon(name, img, shadow=(1, 1, 1), cull=True)


# ===== 顔全体の色 =====
# {
#   "責務": {"color_face": "顔の材質を一式置き換える"},
#   "処理": ["虹彩と頬を塗る", "全材質を置き換える", "左右で違う瞳なら片側に別の材質を付ける"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "cfg": "キャラの設定"},
#   "戻り値": []
# }
def color_face(V, face, cfg):
    # {
    #   "責務": {"img_of": "材質名の一部に合う材質の画像を返す"},
    #   "処理": ["材質を探してテクスチャを取る"],
    #   "引数": {"key": "材質名の一部"},
    #   "戻り値": {"img": "画像"}
    # }
    def img_of(key):
        return next(V.tex_of(m) for m in face.data.materials if key in m.name)

    # 瞳と頬を塗ってから、全材質を置き換える
    iris_src = V.get_px(img_of("EyeIris"))
    painted = {"iris": V.new_img("iris_a", paint_iris(V, iris_src, cfg["iris"])),
               "skin": V.new_img("face_c", paint_blush(V.get_px(img_of("Face_00_SKIN")), cfg["blush"]))}
    for i, m in enumerate(face.data.materials):
        face.data.materials[i] = face_material(V, m.name, V.tex_of(m), painted, cfg)
    # 左右で瞳の色が違う指定があれば、片目を追加で塗る
    if "iris_other" in cfg:
        other_eye(V, face, iris_src, cfg["iris_other"])


# ===== 左右で違う瞳 =====
# {
#   "責務": {"other_eye": "正面画像の右側の目だけ別の瞳の色にする"},
#   "処理": ["別の色の虹彩の材質を足す", "x が負の虹彩の面に割り当てる"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "iris_src": "元の虹彩の画素", "colors": "[上, 中, 下] の sRGB"},
#   "戻り値": []
# }
def other_eye(V, face, iris_src, colors):
    # 別の色の瞳の材質を足して、x が負の側の面だけに割り当てる
    img = V.new_img("iris_b", paint_iris(V, iris_src, colors))
    face.data.materials.append(V.toon("EyeIris_other", img, shadow=(0.86, 0.82, 0.92), alpha="BLEND"))
    new = len(face.data.materials) - 1
    names = [m.name for m in face.data.materials]
    for p in face.data.polygons:
        if p.material_index != new and "EyeIris" in names[p.material_index] and p.center.x < 0:
            p.material_index = new


# ===== 脚の描き込み =====
# {
#   "責務": {"paint_bare_legs": "体の絵に描かれた長い靴下を肌の色に塗り戻す"},
#   "処理": ["脚の区画ごとに、靴下のすぐ上の肌の色を下へ伸ばす"],
#   "引数": {"a": "体の画素配列"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_bare_legs(a):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 1932
    # 靴下が描かれた範囲を、そのすぐ上の1行の肌色で埋める
    top, ref = int(1225 * s), int(1205 * s)
    for x0, x1 in ((0, 461), (1472, 1932)):
        cols = slice(int(x0 * s), min(w, int(x1 * s)))
        a[top:, cols, :3] = a[ref:ref + 1, cols, :3]
    return a


# ===== 体の材質 =====
# {
#   "責務": {"color_body": "体の肌と靴と素体の服の材質を置き換える"},
#   "処理": ["肌の絵の靴下を塗り戻す", "材質名ごとに色と影を設定する"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "body": "体"},
#   "戻り値": []
# }
def color_body(V, face, body):
    for i, m in enumerate(body.data.materials):
        n, img = m.name, V.tex_of(m)
        # 肌は靴下を消した絵を使う。服の材質は縁の光だけ付け、他は変えない
        if "Body_00_SKIN" in n:
            img = V.new_img("body_bare", paint_bare_legs(V.get_px(img)))
            nm = V.toon(n, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=V.chin_z(face))
        elif "CLOTH" in n:
            nm = V.toon(n, img, rim=0.2)
        else:
            continue
        body.data.materials[i] = nm


# ===== 表情 =====
# {
#   "責務": {"set_expression": "表情キーを設定し口を小さくする"},
#   "処理": ["口を詰める", "設定の表情キーを掛ける"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "keys": "表情定義名から値への辞書"},
#   "戻り値": []
# }
def set_expression(V, face, keys):
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    E.set_keys(face, keys)
