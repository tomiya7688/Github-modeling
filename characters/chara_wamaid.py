# ===== このファイルの地図 =====
# 和風メイドを組み立てて描画する。設定は chara_wamaid.json。
# 呼ばれる順: main
#   -> build (load_body, dress_skin, mask_base_clothes, wear_inner, 頭の交換, 衣装)
#   -> pose -> lay_hair -> render
#   -> 別プロセスで compare

# 和風メイドの女の子を組み立てる Blender スクリプト。
# 頭は heads/wamaid_purple.py、服は templates/wamaid_pink.py。ここは読み込み・組み合わせ・ポーズ・描画だけ。
"""和風メイド。実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_wamaid.py -- [--views=like_ref,face]
比較画像は Blender の Python に PIL が無いので、システムの python3 で作る。
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みと設定 =====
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
with open(os.path.join(ROOT, "characters", "chara_wamaid.json"), encoding="utf-8") as _f:
    CFG = json.load(_f)
OUT = os.path.join(ROOT, CFG["output"])


# ===== 素体 =====
# {
#   "責務": {"load_body": "土台の体を読み込む"},
#   "処理": ["空の状態にする", "素体を読み込む", "不要な補助オブジェクトを消す"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア", "body": "体"}
# }
def load_body():
    import bpy
    import vr_maid as V
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # 設定の土台を読み込み、不要な球を消す
    donor = V.import_vrm(CFG["base"])
    for o in donor["_all"]:
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    return donor["Armature"], donor["Body"]


# ===== 肌 =====
# {
#   "責務": {"dress_skin": "体の肌を描画用の材質にして輪郭線を付ける"},
#   "処理": ["肌の材質をトゥーンにする", "輪郭線を付ける"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def dress_skin(body):
    import vr_maid as V
    skin = CFG["skin"]
    # 肌の材質だけを置き換えて、輪郭線を付ける
    for i, m in enumerate(body.data.materials):
        if "Body_00_SKIN" in m.name:
            body.data.materials[i] = V.toon(m.name, V.tex_of(m), shadow=tuple(skin["shadow"]),
                                            lit_range=tuple(skin["lit_range"]))
    V.add_outline(body, 0.0008)


# ===== 素体の服を隠す =====
# {
#   "責務": {"mask_base_clothes": "素体の服と靴を隠す (メッシュは削除しない)"},
#   "処理": ["隠さない面の頂点を集める", "Mask モディファイアを付ける"],
#   "引数": {"body": "体"},
#   "戻り値": []
# }
def mask_base_clothes(body):
    names = [m.name for m in body.data.materials]
    # 隠す材質の面を除いた頂点だけを、マスクで表示する
    keep = {i for p in body.data.polygons if not any(k in names[p.material_index] for k in CFG["hidden_materials"])
            for i in p.vertices}
    body.vertex_groups.new(name="wm_keep").add(list(keep), 1.0, "REPLACE")
    body.modifiers.new("wm_mask", "MASK").vertex_group = "wm_keep"


# ===== 下着 =====
# {
#   "責務": {"wear_inner": "服から出ない下着だけを着せる"},
#   "処理": ["下着一式を作る", "裾や衿から出る物を除く", "残りを着せる"],
#   "引数": {"arm": "アーマチュア", "body": "体"},
#   "戻り値": []
# }
def wear_inner(arm, body):
    import inner_wear
    import vr_maid as V
    inner_wear.wear(V, arm, body, hidden=CFG["hidden_underwear"])


# ===== ポーズ =====
# {
#   "責務": {"pose": "参考に近い立ちポーズを付ける"},
#   "処理": ["片手を胸に、もう片手を横に下ろす", "指を軽く曲げる", "首を傾ける", "袖をポーズに合わせて外へ出す"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def pose(arm):
    import bpy
    import vr_maid as V
    from mathutils import Vector
    spec = CFG["pose"]
    bpy.context.view_layer.update()
    # 左右の腕・手・指を設定の値で置く
    for side, a in spec["arms"].items():
        V.ik(arm, side, Vector(a["wrist"]), Vector(a["pole"]), 0)
        V.aim_hand(arm, side, tuple(a["aim"]), tuple(a["palm"]))
        V.curl_fingers(arm, side, {k: tuple(v) for k, v in spec["fingers"].items()})
    V.rot_world(arm, "J_Bip_C_Head", V.Q((0, 1, 0), spec["head_tilt"]))
    # この衣装は袖の形を腕に合わせる
    if CFG["outfit"] == "wamaid_pink":
        sys.path.insert(0, os.path.join(ROOT, "outfits", "templates"))
        import _wamaid_pose
        bpy.context.view_layer.update()
        _wamaid_pose.fit_sleeves(arm, bpy.data.objects["Body"])


# ===== 組み立て =====
# {
#   "責務": {"build": "体に頭と衣装を組み合わせる"},
#   "処理": ["体を用意する", "下着を着せる", "頭を付け替える", "衣装を着せる"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア"}
# }
def build():
    import head_swap
    import outfits
    import vr_maid as V
    # 素体と下着を整え、頭を付け替えてから衣装を作る
    arm, body = load_body()
    dress_skin(body)
    mask_base_clothes(body)
    wear_inner(arm, body)
    head_swap.swap(arm, CFG["head"])
    ctx = outfits.Ctx(V, arm, body)
    outfits.build_outfit(CFG["outfit"], ctx)
    outfits.follow_underwear(ctx)
    return arm


# ===== 髪 =====
# {
#   "責務": {"lay_hair": "胸に垂れる髪を服の外へ出す"},
#   "処理": ["顔の横の髪の部品を探して、ポーズ後の服より手前にする"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def lay_hair(arm):
    import bpy
    import hair_style
    sys.path.insert(0, os.path.join(ROOT, "kit", "heads"))
    import _wamaid_hair
    bpy.context.view_layer.update()
    # 顔まわりの髪があれば、服の上に沿わせる
    name = "head_%s_facehair" % CFG["head"]
    if name in bpy.data.objects:
        _wamaid_hair.lay_on_clothes(arm, bpy.data.objects[name], hair_style.RING)


# ===== 描画 =====
# {
#   "責務": {"render": "視点ごとに描画する"},
#   "処理": ["カメラを置いて描く", "背景を敷く"],
#   "引数": {"names": "視点名の一覧"},
#   "戻り値": []
# }
def render(names):
    import bpy
    import vr_maid as V
    from mathutils import Vector
    V.setup_render()
    scene = bpy.context.scene
    scene.cycles.samples = 16
    cam, co = V.add_camera()
    # 設定の視点ごとに、カメラを回して置いて撮る
    for name in names:
        yaw, size, target, res = CFG["views"][name]
        y = math.radians(yaw)
        co.location = Vector(target) + Vector((math.sin(y), math.cos(y), 0)) * 4
        co.rotation_euler = (math.radians(90), 0, math.pi - y)
        cam.ortho_scale = size
        scene.render.resolution_x, scene.render.resolution_y = res
        scene.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)
        V.background(scene.render.filepath)


# ===== 比較画像 =====
# {
#   "責務": {"compare": "参考画像と描画を横に並べる"},
#   "処理": ["高さをそろえて順に貼る", "compare.png に保存する"],
#   "引数": {},
#   "戻り値": []
# }
def compare():
    from PIL import Image
    paths = [os.path.join(ROOT, CFG["reference"])] + [os.path.join(OUT, n + ".png") for n in CFG["views"]]
    images = [Image.open(p).convert("RGB") for p in paths if os.path.exists(p)]
    images = [i.resize((round(i.width * 1280 / i.height), 1280)) for i in images]
    sheet = Image.new("RGB", (sum(i.width for i in images), 1280), (255, 255, 255))
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width
    sheet.save(os.path.join(OUT, "compare.png"))


# ===== 全体の実行 =====
# {
#   "責務": {"main": "組み立てて保存し、比較画像を作る"},
#   "処理": ["組み立てる", "ポーズを付ける", "描画する", "blend を保存する", "比較画像を作る"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    import bpy
    os.makedirs(OUT, exist_ok=True)
    arm = build()
    pose(arm)
    lay_hair(arm)
    # --views= が無ければ設定の全視点
    views = next((a.split("=")[1].split(",") for a in sys.argv if a.startswith("--views=")),
                 list(CFG["views"]))
    render(views)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "wamaid.blend"), compress=True)
    # PIL を使う比較画像作りは別のプロセスで行う
    subprocess.run(["python3", os.path.abspath(__file__), "--compare"], check=True)
    print("DONE")


if __name__ == "__main__":
    if sys.argv[1:] == ["--compare"]:
        compare()
    else:
        main()
