# ===== このファイルの地図 =====
# chara_<名前>.py が run() を呼んで、1人分を組み立てて描画・保存する共通処理。
# 呼ばれる順: run
#   -> load_config (設定)
#   -> load_body / strip_body (素体を読んで上着などを外す)
#   -> color_face (paint_iris, face_material) / set_expression (顔)
#   -> wear_underwear -> 髪を作る -> wear (服) -> 飾り -> 輪郭線
#   -> pose -> render (background) -> save (compare)
# このファイルを直接実行すると compare だけを行う。

# 参考画像プリセットの子を組み立てる共通の流れ。
# 素体と顔の読み込み、色の塗り替え、髪の生成、服の着付け、立ちポーズ、描画、保存を担当する。
"""chara_<名前>.py から run() を呼ぶ。設定は chara_<名前>.json、出力は output/<名前>/。
実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_<名前>.py [-- --quick]
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# ===== 設定と瞳の絵 =====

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
    # 絵の明るさを指定の5色の濃淡に置き換える
    h, w = a.shape[:2]
    a[..., :3] = V.ramp(V.luma(a), list(zip((0.12, 0.3, 0.5, 0.68, 0.85), [tuple(c) for c in colors])))
    # 絵の幅 1024 を基準にした座標を作る
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 左右の瞳それぞれに、大小2つの光の点を描く (透明な部分には描かない)
    for cx in (256, 768):
        for hx, hy, rx, ry in ((cx - 32, 226, 22, 27), (cx + 30, 296, 10, 10)):
            dot = (((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1) & (a[..., 3] > 0.5)
            a[..., :3][dot] = (1.0, 0.98, 1.0)
    return a

# ===== 素体 =====

# {
#   "責務": {"load_body": "体の VRM を読み込み顔を素顔の 4 番にする"},
#   "処理": ["空にして体を読み込む", "髪と補助球を消す", "顔を差し替える"],
#   "引数": {"V": "vr_maid モジュール"},
#   "戻り値": {"arm": "アーマチュア", "face": "顔", "body": "体"}
# }
def load_body(V):
    import bpy
    # 空の場面にモデルを読み込む
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = V.import_vrm("Victoria_Rubin")
    arm, face, body = S["Armature"], S["Face"], S["Body"]
    # 元の髪と、不要な Icosphere を消す
    bpy.data.objects.remove(S["Hair001"])
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return arm, V.swap_face(arm, face, "Sendagaya_Shino"), body

# ===== 素体の不要な面を消す =====

# {
#   "責務": {"strip_body": "素体の上着・靴・後ろ髪の面を消す"},
#   "処理": ["該当する材質の面を削除する"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def strip_body(body):
    import bmesh
    # 材質名で上着・後ろ髪・靴の面を選んで削除する
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    gone = [f for f in bm.faces if any(k in names[f.material_index] for k in ("Tops", "HairBack", "Shoes"))]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data)
    bm.free()

# ===== 顔と体の色 =====

# {
#   "責務": {"face_material": "顔と体の材質 1 つを描画用に作る"},
#   "処理": ["材質名の種類ごとに色と影を決める"],
#   "引数": {"V": "vr_maid モジュール", "m": "元の材質", "cfg": "設定", "iris": "虹彩の画像", "fimg": "顔の画像", "chin": "あごの高さ"},
#   "戻り値": {"material": "新しい材質"}
# }
def face_material(V, m, cfg, iris, fimg, chin):
    n, img = m.name, V.tex_of(m)
    # 材質名ごとに塗り方を変える。体の肌はあごの高さを渡して首の影を付ける
    if "Body_00_SKIN" in n:
        return V.toon(n, img, shadow=(0.84, 0.62, 0.64), lit_range=(-0.05, 0.4), neck=chin)
    # 顔の肌は頬を塗った画像を使う
    if "Face_00_SKIN" in n:
        return V.toon(n, fimg, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    # 瞳は半透明で重ねる
    if "EyeIris" in n:
        return V.toon(n, iris, shadow=(0.82, 0.76, 0.9), alpha="BLEND")
    # 眉・まつ毛は設定の色を掛ける
    if "Brow" in n:
        return V.toon(n, img, tint=V.lin(tuple(cfg["brow"])), alpha="BLEND", shadow=(1, 1, 1))
    if "Eyelash" in n or "Eyeline" in n:
        return V.toon(n, img, tint=V.lin(tuple(cfg["lash"])), alpha="BLEND", shadow=(1, 1, 1))
    if "Highlight" in n or "Extra" in n:
        return V.toon(n, img, alpha="BLEND", shadow=(1, 1, 1))
    # その他は影なし
    return V.toon(n, img, shadow=(1, 1, 1), cull=True)

# ===== 顔の色を変える =====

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

    # 瞳と頬を塗った新しい画像を作ってから、材質を置き換える
    iris = V.new_img("iris_c", paint_iris(V, V.get_px(img_of("EyeIris")), cfg["iris"]))
    fimg = V.new_img("face_c", CB.paint_blush(V.get_px(img_of("Face_00_SKIN"))))
    chin = V.chin_z(face)
    # これから消す面 (上着・後ろ髪・靴) の材質は触らない
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            if not any(k in m.name for k in ("Tops", "HairBack", "Shoes")):
                o.data.materials[i] = face_material(V, m, cfg, iris, fimg, chin)

# ===== 表情・下着・服 =====

# {
#   "責務": {"set_expression": "表情キーで表情を付ける (顔の基本形は変えない)"},
#   "処理": ["口を素体の指定どおり小さくする", "名前を target_番号 にしてキーの値を入れる"],
#   "引数": {"V": "vr_maid モジュール", "face": "顔", "keys": "表情名 → 強さ"},
#   "戻り値": []
# }
def set_expression(V, face, keys):
    # 表情キーは名前の一覧の順番で "target_番号" になっている
    with open(os.path.join(ROOT, "kit", "expressions.json"), encoding="utf-8") as f:
        targets = json.load(f)["targets"]
    # 口を土台の大きさに整えてから指定の表情を足す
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
    V.add_underwear(arm, body)

# ===== 服を着せる =====

# {
#   "責務": {"wear": "プリセットの服を着せて不要な小物を外す"},
#   "処理": ["衣装を作る", "隠れる肌をマスクする", "指定の名前の部品と、服からはみ出る下着を消す"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "body": "体", "head": "頭の位置", "cfg": "設定"},
#   "戻り値": {"objs": "衣装のオブジェクトの列"}
# }
def wear(V, arm, body, head, cfg):
    import bpy
    import outfits
    # 設定の衣装を組み立てる
    ctx = outfits.Ctx(V, arm, body, head)
    coll = outfits.build_outfit(cfg["outfit"], ctx)
    # 設定の remove に名前が当たる小物を外す
    for o in list(coll.objects):
        if any(k in o.name for k in cfg.get("remove", [])):
            bpy.data.objects.remove(o)
    # 下着は hide_underwear に当たるものを外す
    under = bpy.data.collections.get("underwear")
    for o in list(under.objects) if under else []:
        if any(k in o.name for k in cfg.get("hide_underwear", [])):
            bpy.data.objects.remove(o)
    # 残った物に合わせて、隠れる面と下着の追従を更新する
    outfits.update_cover()
    outfits.follow_underwear(ctx)
    return [o for o in coll.objects if o.type == "MESH"]

# ===== ポーズ =====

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
    # 左右の手首を腰の横に置き、手の向きと指の曲がりを付ける
    wx = cfg.get("wrist_x", 0.29)
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * wx, 0.02, 0.93)), Vector((s * 0.5, -1, 0)), 0)
        V.aim_hand(arm, side, (s * 0.22, 0.08, -1), (-s, 0.1, -0.15))
        V.curl_fingers(arm, side, {"Index": (6, 8, 6), "Middle": (8, 10, 8), "Ring": (12, 14, 10),
                                   "Little": (14, 18, 12)})
    # 頭を少し傾ける
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), cfg.get("tilt", 3)))

# ===== 描画 =====

# {
#   "責務": {"background": "描画画像に淡い縦のグラデーションを敷く"},
#   "処理": ["画像を読む", "背景と合成して上書きする"],
#   "引数": {"V": "vr_maid モジュール", "path": "画像のパス"},
#   "戻り値": []
# }
def background(V, path):
    import bpy
    import numpy as np
    # 描画した画像を読み込む
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    # 縦方向のグラデーションを作り、透明な部分に敷く
    bg = V.ramp(np.linspace(0, 1, h)[:, None] * np.ones((1, w)),
                [(0, (214, 220, 232)), (1, (188, 192, 210))]).astype(np.float32)
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = a[..., :3] * a[..., 3:4] + bg * (1 - a[..., 3:4])
    # 同じパスに上書き保存する
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)

# ===== 正面・斜め・後ろ・顔を撮る =====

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
    # quick のときはサンプル数と解像度を落とす
    scene.cycles.samples = 6 if quick else 16
    cam, co = V.add_camera()
    # 視点ごとの (向きの角度, 写る大きさ, 注視点, 解像度)
    views = {"front": (0, 1.92, (0, 0, 0.91), (620, 1040)), "angle": (32, 1.92, (0, 0, 0.91), (620, 1040)),
             "back": (180, 1.92, (0, 0, 0.91), (620, 1040)),
             "face": (0, face_size, (0, 0, head.z + 0.04), (800, 800))}
    # カメラを注視点の周りに回して置き、描いて背景を敷く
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

# ===== 比較画像と保存 =====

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
    # 高さ 1040 にそろえて
    images = [Image.open(p).convert("RGB") for p in paths if os.path.exists(p)]
    images = [i.resize((round(i.width * 1040 / i.height), 1040)) for i in images]
    # 左から順に貼る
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
    # テクスチャを blend に埋め込んで保存する
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"), compress=True)
    # PIL を使う比較画像作りは、このファイルを python3 で別に起動して行う
    subprocess.run(["python3", os.path.abspath(__file__), name], check=True)

# ===== 1人分を通して作る =====

# {
#   "責務": {"run": "1 人分を組み立てて描画し保存する"},
#   "処理": ["素体と顔を整える", "髪を作る", "服を着せる", "髪を服の外へ出して飾りを付ける", "立たせて描画し保存する"],
#   "引数": {"name": "キャラの名前", "style": "髪型の定義を返す関数", "decorate": "髪飾りや尾を付ける関数"},
#   "戻り値": []
# }
def run(name, style, decorate):
    cfg = load_config(name)
    # 出力先を用意し、vr_maid が読む環境変数を設定してから import する
    out = os.path.join(ROOT, "output", name)
    os.makedirs(out, exist_ok=True)
    os.environ["MAID_FACE"], os.environ["MAID_OUT"] = "4", out
    import vr_maid as V
    import maid_hair as MH
    import chara_hairkit as K
    # 素体と顔
    arm, face, body = load_body(V)
    strip_body(body)
    color_face(V, face, body, cfg)
    set_expression(V, face, cfg.get("expression", {"MTH_Fun": 0.3}))
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    # 下着・髪・服を順に作る
    wear_underwear(V, arm, body)
    hair = K.build_hair(V, arm, face, body, head, style(), cfg)
    dress = wear(V, arm, body, head, cfg)
    # 髪が服にめり込まないように外へ出してから、飾りと輪郭線を付ける
    K.clear_outfit(hair, head, body, dress)
    decorate(K.Deco(V, arm, head, hair, cfg))
    K.outline(V, hair)
    V.add_outline(body, 0.00105)
    # ポーズを付け、髪をなじませてから描画して保存する
    pose(V, arm, cfg)
    MH.settle(V, arm, hair.objs)
    render(V, head, out, "--quick" in sys.argv, cfg.get("face_view", 0.5))
    save(name, out)
    print("DONE", name)


if __name__ == "__main__":
    compare(sys.argv[1])
