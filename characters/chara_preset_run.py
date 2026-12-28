# 参考画像プリセットの5人に共通する「組み立て・着せ替え・姿勢・描画・保存」の Blender コード。
# 各 chara_<名前>.py は髪型の定義と飾りの関数を渡して run() を呼ぶ。
"""共通の実行手順。
実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_<名前>.py -- [--quick] [--views=front,face]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json, os, random, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# 素顔を使う指定 (vr_maid の読み込み前に決める)
os.environ["MAID_FACE"] = "4"


# {
#   "責務": {"load_config": "キャラの設定 JSON を読む"},
#   "処理": ["chara_<名前>.json を読み込む"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": {"cfg": "設定の辞書"}
# }
def load_config(name):
    with open(os.path.join(ROOT, "characters", "chara_%s.json" % name), encoding="utf-8") as f:
        return dict(json.load(f), name=name)


# {
#   "責務": {"move_legbands": "衣装の太ももの帯を参考どおりの脚と高さに付け直す"},
#   "処理": ["飾りの一覧から足用チョーカーを探す", "指定を差し替えて作り直す (GUI の飾りとして残る)"],
#   "引数": {"outfits": "outfits モジュール", "key": "衣装のキー", "ctx": "outfits.Ctx", "change": "差し替える指定 (side, z など)"},
#   "戻り値": []
# }
def move_legbands(outfits, key, ctx, change):
    for did, spec in list(outfits.list_decor(key).items()):
        if spec.get("type") == "legband" and change:
            outfits.remove_decor(key, ctx, did)
            outfits.add_decor(key, ctx, dict(spec, **change))


# {
#   "責務": {"wear_outfit": "衣装を作る。追加の部品があれば衣装エディタの設計にして足す"},
#   "処理": ["部品の指定が無ければ衣装をそのまま作る", "あれば衣装を元にした設計を作り部品を1件ずつ足す"],
#   "引数": {"outfits": "outfits モジュール", "key": "衣装のキー", "ctx": "outfits.Ctx", "items": "足す部品の指定の一覧"},
#   "戻り値": {"key": "着ている衣装のキー", "coll": "衣装のコレクション"}
# }
def wear_outfit(outfits, key, ctx, items):
    if not items:
        return key, outfits.build_outfit(key, ctx)
    import outfit_editor
    outfit_editor.new_design(ctx, base=key)
    for item in items:
        outfit_editor.add_item(ctx, item["part"], **{k: v for k, v in item.items() if k != "part"})
    for text in outfit_editor.warnings():
        print("NOTICE:", text)
    return outfit_editor.DRAFT, outfits.build_outfit(outfit_editor.DRAFT, ctx)


# {
#   "責務": {"drop_parts": "キャラ側の飾りと重なる衣装の部品を消す"},
#   "処理": ["名前に指定の文字を含む衣装の部品を削除する"],
#   "引数": {"coll": "衣装のコレクション", "names": "部品名の一部の一覧"},
#   "戻り値": []
# }
def drop_parts(coll, names):
    import bpy
    for o in [o for o in coll.objects if any(n in o.name for n in names)]:
        bpy.data.objects.remove(o)


# {
#   "責務": {"dress": "指定の衣装を着せ、肌の隠し方を整える"},
#   "処理": ["衣装のファイルが無ければ素体の服のままにする", "素体の服を消して下着と衣装を着せる", "衣装に靴があれば素体の靴を消す", "太ももの帯を指定の脚へ付け直す"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "body": "体", "head": "頭の位置", "cfg": "キャラの設定"},
#   "戻り値": {"dressed": "衣装を着せたかどうか"}
# }
def dress(V, arm, body, head, cfg):
    import chara_preset_base as base
    key = cfg["outfit"]
    if not os.path.exists(os.path.join(ROOT, "outfits", "templates", key + ".py")):
        print("NOTICE: 衣装 %s がまだ無いので素体の服のままにする" % key)
        return False
    import outfits
    base.strip_faces(body, "Tops")
    V.add_underwear(arm, body)
    ctx = outfits.Ctx(V, arm, body, head)
    key, coll = wear_outfit(outfits, key, ctx, cfg.get("outfit_items", []))
    if any(str(o.get("part", "")).startswith("shoe") or "shoe" in o.name for o in coll.objects) \
            or any(i["part"].startswith("ft_") for i in cfg.get("outfit_items", [])):
        base.strip_faces(body, "Shoes")
    move_legbands(outfits, key, ctx, cfg.get("legband"))
    drop_parts(coll, cfg.get("drop_outfit_parts", ()))
    outfits.follow_underwear(ctx)
    outfits.update_cover()
    return True


# {
#   "責務": {"stand": "腕を下ろしたふつうの立ち姿にする"},
#   "処理": ["手首を体の横に置き手のひらを内へ向ける", "指を軽く曲げる", "首を少し傾ける"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "cfg": "キャラの設定"},
#   "戻り値": []
# }
def stand(V, arm, cfg):
    import bpy
    from mathutils import Vector
    bpy.context.view_layer.update()
    x, y, z = cfg.get("wrist", (0.255, 0.015, 0.850))
    for side, s in (("R", 1), ("L", -1)):
        V.ik(arm, side, Vector((s * x, y, z)), Vector((s * 0.7, -0.7, 0.0)), 0)
        V.aim_hand(arm, side, (s * 0.10, 0.10, -1.0), (-s * 1.0, 0.0, 0.0))
        V.curl_fingers(arm, side, {"Index": (8, 12, 8), "Middle": (12, 16, 10), "Ring": (16, 20, 12),
                                   "Little": (20, 24, 14)})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), cfg.get("tilt", 0)))


# {
#   "責務": {"backdrop": "描画画像に淡い色の背景を敷く"},
#   "処理": ["画像を読み背景と合成して上書きする"],
#   "引数": {"V": "vr_maid モジュール", "path": "画像のパス", "colors": "[上, 下] の sRGB"},
#   "戻り値": []
# }
def backdrop(V, path, colors):
    import bpy
    import numpy as np
    img = bpy.data.images.load(path)
    a = V.get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    bg = V.ramp(np.linspace(0, 1, h)[:, None] * np.ones((1, w)),
                [(0, tuple(colors[0])), (1, tuple(colors[1]))]).astype(np.float32)
    out = np.ones((h, w, 4), np.float32)
    al = a[..., 3:4]
    out[..., :3] = a[..., :3] * al + bg * (1 - al)
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


# {
#   "責務": {"compare": "参考画像と描画を横に並べた compare.png を作る"},
#   "処理": ["高さをそろえて順に貼る"],
#   "引数": {"name": "キャラの名前"},
#   "戻り値": []
# }
def compare(name):
    from PIL import Image
    out = os.path.join(ROOT, "output", name)
    cfg = load_config(name)
    paths = [os.path.join(ROOT, cfg["reference"])] + [os.path.join(out, n + ".png")
                                                       for n in ("front", "angle", "back", "face")]
    images = [Image.open(p).convert("RGB") for p in paths if os.path.exists(p)]
    images = [i.resize((round(i.width * 1200 / i.height), 1200)) for i in images]
    sheet = Image.new("RGB", (sum(i.width for i in images), 1200), (255, 255, 255))
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width
    sheet.save(os.path.join(out, "compare.png"))


# {
#   "責務": {"build": "素体・顔・髪・飾り・衣装を組み立てて立たせる"},
#   "処理": ["素体と顔", "髪", "耳と尻尾と飾り", "衣装", "髪を服の外へ", "姿勢"],
#   "引数": {"V": "vr_maid モジュール", "cfg": "キャラの設定", "style": "髪型の定義", "deco": "飾りを作る関数"},
#   "戻り値": {"arm": "アーマチュア"}
# }
def build(V, cfg, style, deco):
    import chara_preset_base as base
    import chara_preset_hair as H
    import chara_preset_deco as D
    import maid_hair as MH
    random.seed(5)
    arm, face, body = base.load(V)
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    base.color_face(V, face, cfg)
    base.color_body(V, face, body)
    base.set_expression(V, face, cfg["expression"])
    hair = H.make_hair(V, head, face, body, style, cfg)
    if "hair_other" in cfg:
        H.split_color(V, hair, head, cfg["hair_other"])
    H.attach_hair(V, arm, hair, cfg["name"])
    d = D.Deco(V, arm, hair + [face], head, cfg)
    if "ears" in cfg:
        D.ears(d, cfg["ears"])
    if "tail" in cfg:
        D.tail(d, cfg["tail"])
    deco(d, head, face)
    dress(V, arm, body, head, cfg)
    H.keep_outside(hair, head, H.clothes_tree(body), cfg.get("hair_reach"))
    V.add_outline(body, 0.00105)
    stand(V, arm, cfg)
    MH.settle(V, arm, hair)
    return arm


# {
#   "責務": {"run": "キャラを作って描画し、モデルと比較画像を保存する"},
#   "処理": ["出力先を決めて組み立てる", "描画する", "blend を保存する", "比較画像を作る"],
#   "引数": {"name": "キャラの名前", "style": "髪型の定義", "deco": "飾りを作る関数"},
#   "戻り値": []
# }
def run(name, style, deco):
    out = os.path.join(ROOT, "output", name)
    os.environ["MAID_OUT"] = out
    import bpy
    import vr_maid as V
    cfg = load_config(name)
    V.background = lambda path: backdrop(V, path, cfg["background"])
    arm = build(V, cfg, style, deco)
    V.render(arm) if any(a.startswith("--views=") for a in V.ARGS) else render_all(V, arm)
    if not V.QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"), compress=True)
    subprocess.run(["python3", os.path.abspath(__file__), "--compare", name], check=True)
    print("DONE", name)


# {
#   "責務": {"render_all": "正面・斜め・後ろ・顔の4視点を描画する"},
#   "処理": ["設定とカメラを用意して順に撮る"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア"},
#   "戻り値": []
# }
def render_all(V, arm):
    os.makedirs(V.OUT, exist_ok=True)
    V.setup_render()
    import bpy
    bpy.context.scene.cycles.samples = 8 if V.QUICK else 16
    cam, co = V.add_camera()
    views = V.camera_views(V.pbhead(arm, "J_Bip_C_Head"))
    head = V.pbhead(arm, "J_Bip_C_Head")
    views["face"] = (0, 0.52, (head.x * 0.5, 0, head.z + 0.05), (900, 900))
    for n in ("front", "angle", "back", "face"):
        V.render_view(cam, co, n, views[n])


if __name__ == "__main__" and sys.argv[1:2] == ["--compare"]:
    compare(sys.argv[2])
