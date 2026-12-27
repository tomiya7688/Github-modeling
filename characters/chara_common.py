# 参考画像プリセットの子を組み立てる共通の流れ。
# 素体と顔の読み込み、色の塗り替え、髪の生成、服の着付け、立ちポーズ、描画、保存を担当する。
"""chara_<名前>.py から run() を呼ぶ。設定は chara_<名前>.json、出力は output/<名前>/。
実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_<名前>.py [-- --quick]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


# {
#   "責務": {"load_config": "キャラの設定 JSON を読む"},
#   "処理": ["chara_<名前>.json を開いて読む"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": {"cfg": "設定の辞書"}
# }
def load_config(name):
    with open(os.path.join(ROOT, "characters", "chara_%s.json" % name), encoding="utf-8") as f:
        return json.load(f)


# {
#   "責務": {"paint_iris": "虹彩の絵を指定の色に塗り替える"},
#   "処理": ["明度を 5 段の色にする", "左右の目に光点を描く"],
#   "引数": {"V": "vr_maid モジュール", "a": "虹彩の画素配列", "colors": "暗い順の 5 色"},
#   "戻り値": {"a": "塗り替えた画素配列"}
# }
def paint_iris(V, a, colors):
    import numpy as np
    a = a.copy()
    h, w = a.shape[:2]
    a[..., :3] = V.ramp(V.luma(a), list(zip((0.12, 0.3, 0.5, 0.68, 0.85), [tuple(c) for c in colors])))
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 32, 226, 22, 27), (cx + 30, 296, 10, 10)):
            dot = (((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1) & (a[..., 3] > 0.5)
            a[..., :3][dot] = (1.0, 0.98, 1.0)
    return a


# {
#   "責務": {"load_body": "体の VRM を読み込み顔を素顔の 4 番にする"},
#   "処理": ["空にして体を読み込む", "髪と補助球を消す", "顔を差し替える"],
#   "引数": {"V": "vr_maid モジュール"},
#   "戻り値": {"arm": "アーマチュア", "face": "顔", "body": "体"}
# }
def load_body(V):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return arm, V.swap_face(arm, face, "Sendagaya_Shino"), body


# {
#   "責務": {"strip_body": "素体の上着・靴・後ろ髪の面を消す"},
#   "処理": ["該当する材質の面を削除する"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def strip_body(body):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = [f for f in bm.faces if any(k in names[f.material_index] for k in ("Tops", "HairBack", "Shoes"))]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()


# {
#   "責務": {"face_material": "顔と体の材質 1 つを描画用に作る"},
#   "処理": ["材質名の種類ごとに色と影を決める"],
#   "引数": {"V": "vr_maid モジュール", "m": "元の材質", "cfg": "設定", "iris": "虹彩の画像", "fimg": "顔の画像", "chin": "あごの高さ"},
#   "戻り値": {"material": "新しい材質"}
# }
def face_material(V, m, cfg, iris, fimg, chin):
    n, img = m.name, V.tex_of(m)
    if "Body_00_SKIN" in n:
        return V.toon(n, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=chin)
    if "Face_00_SKIN" in n:
        return V.toon(n, fimg, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    if "EyeIris" in n:
        return V.toon(n, iris, shadow=(0.82, 0.76, 0.9), alpha="BLEND")
    if "Brow" in n:
        return V.toon(n, img, tint=V.lin(tuple(cfg["brow"])), alpha="BLEND", shadow=(1, 1, 1))
    if "Eyelash" in n or "Eyeline" in n:
        return V.toon(n, img, tint=V.lin(tuple(cfg["lash"])), alpha="BLEND", shadow=(1, 1, 1))
    if "Highlight" in n or "Extra" in n:
        return V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
    return V.toon(n, img, shadow=(1, 1, 1), cull=True)


# {
#   "責務": {"color_face": "瞳・眉・まつ毛の色を変えて材質を置き換える"},
#   "処理": ["虹彩と頬の絵を作る", "体と顔の材質を入れ替える"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "body": "体", "cfg": "設定"},
#   "戻り値": []
# }
def color_face(V, face, body, cfg):
    import chara_black as CB

    # {
    #   "責務": {"img_of": "材質名の一部に合う材質の画像を返す"},
    #   "処理": ["材質を探して画像を取る"],
    #   "引数": {"key": "材質名の一部"},
    #   "戻り値": {"img": "画像"}
    # }
    def img_of(key):
        return next(V.tex_of(m) for m in face.data.materials if key in m.name)

    iris = V.new_img("iris_c", paint_iris(V, V.get_px(img_of("EyeIris")), cfg["iris"]))
    fimg = V.new_img("face_c", CB.paint_blush(V.get_px(img_of("Face_00_SKIN"))))
    chin = V.chin_z(face)
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            if not any(k in m.name for k in ("Tops", "HairBack", "Shoes")):
                o.data.materials[i] = face_material(V, m, cfg, iris, fimg, chin)


# {
#   "責務": {"set_expression": "表情キーで表情を付ける (顔の基本形は変えない)"},
#   "処理": ["口を素体の指定どおり小さくする", "名前を target_番号 にしてキーの値を入れる"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "keys": "表情名 → 強さ"},
#   "戻り値": []
# }
def set_expression(V, face, keys):
    with open(os.path.join(ROOT, "kit", "expressions.json"), encoding="utf-8") as f:
        targets = json.load(f)["targets"]
    V.shape_mouth(face, shrink=V.MOUTH_SHRINK, lift=0.0)
    for name, value in keys.items():
        face.data.shape_keys.key_blocks["target_%d" % targets.index(name)].value = value


# {
#   "責務": {"wear_underwear": "服の下の下着を着せる"},
#   "処理": ["inner_wear に BVHTree の読み込みが無い版では補う", "下着を作って着せる"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "body": "体"},
#   "戻り値": []
# }
def wear_underwear(V, arm, body):
    import inner_wear
    from mathutils.bvhtree import BVHTree
    if not hasattr(inner_wear, "BVHTree"):
        inner_wear.BVHTree = BVHTree
    V.add_underwear(arm, body)


# {
#   "責務": {"wear": "プリセットの服を着せて不要な小物を外す"},
#   "処理": ["衣装を作る", "隠れる肌をマスクする", "指定の名前の部品と、服からはみ出る下着を消す"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "body": "体", "head": "頭の位置", "cfg": "設定"},
#   "戻り値": {"objs": "衣装のオブジェクトの列"}
# }
def wear(V, arm, body, head, cfg):
    import bpy
    import outfits
    ctx = outfits.Ctx(V, arm, body, head)
    coll = outfits.build_outfit(cfg["outfit"], ctx)
    for o in list(coll.objects):
        if any(k in o.name for k in cfg.get("remove", [])):
            bpy.data.objects.remove(o)
    under = bpy.data.collections.get("underwear")
    for o in list(under.objects) if under else []:
        if any(k in o.name for k in cfg.get("hide_underwear", [])):
            bpy.data.objects.remove(o)
    outfits.update_cover()
    outfits.follow_underwear(ctx)
    return [o for o in coll.objects if o.type == "MESH"]


# {
#   "責務": {"pose": "腕を下ろした普通の立ち姿にする"},
#   "処理": ["手首の位置と手の向きを左右そろえる", "指を軽く曲げる", "首を少し傾ける"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "cfg": "設定"},
#   "戻り値": []
# }
def pose(V, arm, cfg):
    import bpy
    from mathutils import Vector
    bpy.context.view_layer.update()
    wx = cfg.get("wrist_x", 0.29)
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * wx, 0.02, 0.93)), Vector((s * 0.5, -1, 0)), 0)
        V.aim_hand(arm, side, (s * 0.22, 0.08, -1), (-s, 0.1, -0.15))
        V.curl_fingers(arm, side, {"Index": (6, 8, 6), "Middle": (8, 10, 8), "Ring": (12, 14, 10),
                                   "Little": (14, 18, 12)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), cfg.get("tilt", 3)))


# {
#   "責務": {"background": "描画画像に淡い縦のグラデーションを敷く"},
#   "処理": ["画像を読む", "背景と合成して上書きする"],
#   "引数": {"V": "vr_maid モジュール", "path": "画像のパス"},
#   "戻り値": []
# }
def background(V, path):
    import bpy
    import numpy as np
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    bg = V.ramp(np.linspace(0, 1, h)[:, None] * np.ones((1, w)),
                [(0, (214, 220, 232)), (1, (188, 192, 210))]).astype(np.float32)
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = a[..., :3] * a[..., 3:4] + bg * (1 - a[..., 3:4])
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


# {
#   "責務": {"render": "正面・斜め・後ろ・顔を描画する"},
#   "処理": ["描画の設定とカメラを用意する", "視点ごとに撮って背景を敷く"],
#   "引数": {"V": "vr_maid モジュール", "head": "頭の位置", "out": "出力フォルダ", "quick": "小さく粗く描くか", "face_size": "顔の画角"},
#   "戻り値": []
# }
def render(V, head, out, quick, face_size):
    import bpy
    from mathutils import Vector
    V.setup_render()
    scene = bpy.context.scene
    scene.cycles.samples = 6 if quick else 16
    cam, co = V.add_camera()
    views = {"front": (0, 1.92, (0, 0, 0.91), (620, 1040)), "angle": (32, 1.92, (0, 0, 0.91), (620, 1040)),
             "back": (180, 1.92, (0, 0, 0.91), (620, 1040)),
             "face": (0, face_size, (0, 0, head.z + 0.04), (800, 800))}
    for name, (yaw, size, target, res) in views.items():
        y = math.radians(yaw)
        co.location = Vector(target) + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        k = 0.6 if quick else 1.0
        scene.render.resolution_x, scene.render.resolution_y = int(res[0] * k), int(res[1] * k)
        scene.render.filepath = os.path.join(out, name + ".png")
        bpy.ops.render.render(write_still=True)
        background(V, scene.render.filepath)


# {
#   "責務": {"compare": "参考画像と描画を横に並べた非公開の比較画像を作る"},
#   "処理": ["高さをそろえて順に貼る", "compare.png に保存する"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": []
# }
def compare(name):
    from PIL import Image
    cfg = load_config(name)
    out = os.path.join(ROOT, "output", name)
    paths = [os.path.join(ROOT, cfg["reference"])]
    paths += [os.path.join(out, n + ".png") for n in ("front", "angle", "back", "face")]
    # 参考画像は公開していないので、無ければ描画した画像だけを並べる
    images = [Image.open(p).convert("RGB") for p in paths if os.path.exists(p)]
    images = [i.resize((round(i.width * 1040 / i.height), 1040)) for i in images]
    sheet = Image.new("RGB", (sum(i.width for i in images), 1040), (255, 255, 255))
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width
    sheet.save(os.path.join(out, "compare.png"))


# {
#   "責務": {"save": "テクスチャを含めて blend を保存し比較画像を作る"},
#   "処理": ["画像を詰める", "保存する", "システムの python3 で比較画像を作る"],
#   "引数": {"name": "キャラの名前", "out": "出力フォルダ"},
#   "戻り値": []
# }
def save(name, out):
    import bpy
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"), compress=True)
    subprocess.run(["python3", os.path.abspath(__file__), name], check=True)


# {
#   "責務": {"run": "1 人分を組み立てて描画し保存する"},
#   "処理": ["素体と顔を整える", "髪を作る", "服を着せる", "髪を服の外へ出して飾りを付ける", "立たせて描画し保存する"],
#   "引数": {"name": "キャラの名前", "style": "髪型の定義を返す関数", "decorate": "髪飾りや尾を付ける関数"},
#   "戻り値": []
# }
def run(name, style, decorate):
    cfg = load_config(name)
    out = os.path.join(ROOT, "output", name)
    os.makedirs(out, exist_ok=True)
    os.environ["MAID_FACE"], os.environ["MAID_OUT"] = "4", out
    import vr_maid as V
    import maid_hair as MH
    import chara_hairkit as K
    arm, face, body = load_body(V)
    strip_body(body)
    color_face(V, face, body, cfg)
    set_expression(V, face, cfg.get("expression", {"MTH_Fun": 0.3}))
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    wear_underwear(V, arm, body)
    hair = K.build_hair(V, arm, face, body, head, style(), cfg)
    dress = wear(V, arm, body, head, cfg)
    K.clear_outfit(hair, head, body, dress)
    decorate(K.Deco(V, arm, head, hair, cfg))
    K.outline(V, hair)
    V.add_outline(body, 0.00105)
    pose(V, arm, cfg)
    MH.settle(V, arm, hair.objs)
    render(V, head, out, "--quick" in sys.argv, cfg.get("face_view", 0.5))
    save(name, out)
    print("DONE", name)


if __name__ == "__main__":
    compare(sys.argv[1])
