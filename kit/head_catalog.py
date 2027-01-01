"""head_style.json の頭を正面から撮って output/head_swap/catalog.png に番号と名前付きで並べる。

  blender -b -t 2 --python head_catalog.py [-- key ...]
画像の並べ直しは Blender の Python に PIL が無いので、システムの python3 で行う。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   main → setup_scene → render_heads → (外の python3 で) montage
# [1] 撮影
#   setup_scene: 撮影する体とカメラを用意する
#   render_heads: 各頭に付け替えて撮る
# [2] 一覧画像の作成
#   montage: 撮った画像を番号と名前付きで並べる
#   main: 一覧画像を作る
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import math
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
BODY = "Victoria_Rubin"
FONT = "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"
TILE, COLUMNS, BACK = 500, 5, (170, 188, 210)


# ===== 撮影 =====

# {
#   "責務": { "setup_scene": "撮影する体とカメラを用意する" },
#   "処理": ["体を読み込む", "もとの頭を隠す", "描画設定と正面カメラを作る"],
#   "引数": {},
#   "戻り値": ["体の Armature"]
# }
def setup_scene():
    import bpy
    import head_swap
    import vr_maid as V
    # 空のシーンに、体の素体を読み込む
    bpy.ops.wm.read_factory_settings(use_empty=True)
    donor = V.import_vrm(BODY)
    arm = donor["Armature"]
    # 素体に付いてくる不要な球を消す
    for o in donor["_all"]:
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    # 体の元の頭は写さないように隠す
    head_swap.hide_original_head(arm, head_swap.find_body(arm))
    # 撮影用の照明・描画設定とカメラを用意する
    V.setup_render()
    bpy.context.scene.cycles.samples = 12
    cam, co = V.add_camera()
    z = head_swap.bone_world(arm, head_swap.CFG["head_bone"]).z
    # 頭の高さを正面から撮る
    co.location = (0, 4, z + 0.07)
    co.rotation_euler = (math.radians(90), 0, math.pi)
    cam.ortho_scale = 0.48
    bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = TILE
    return arm


# {
#   "責務": { "render_heads": "各頭に付け替えて撮る" },
#   "処理": ["付け替える", "画像を書き出す"],
#   "引数": { "arm": "体の Armature", "keys": "頭のキー", "folder": "出力先" },
#   "戻り値": []
# }
def render_heads(arm, keys, folder):
    import bpy
    import head_swap
    # 頭を切り替えながら 1 枚ずつ撮る
    for key in keys:
        head_swap.swap(arm, key)
        bpy.context.scene.render.filepath = os.path.join(folder, key + ".png")
        bpy.ops.render.render(write_still=True)


# ===== 一覧画像の作成 =====

# {
#   "責務": { "montage": "撮った画像を番号と名前付きで並べる" },
#   "処理": ["背景を敷いて貼る", "番号と名前を書く", "保存する"],
#   "引数": { "folder": "画像のある場所", "out": "出力する画像", "items": "key=名前 の一覧" },
#   "戻り値": []
# }
def montage(folder, out, items):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(FONT, 30)
    # 行数は切り上げ。1 マスに画像と番号付きの名前を置く
    rows = (len(items) + COLUMNS - 1) // COLUMNS
    sheet = Image.new("RGB", (TILE * COLUMNS, TILE * rows), BACK)
    draw = ImageDraw.Draw(sheet)
    # items は "キー=表示名" の形。左上から順に並べる
    for i, item in enumerate(items):
        key, name = item.split("=", 1)
        x, y = i % COLUMNS * TILE, i // COLUMNS * TILE
        image = Image.open(os.path.join(folder, key + ".png")).convert("RGBA")
        sheet.paste(image, (x, y), image)
        draw.text((x + 12, y + 10), f"{i + 1}. {name}", font=font, fill=(40, 30, 60),
                  stroke_width=3, stroke_fill=(255, 255, 255))
    sheet.save(out)


# {
#   "責務": { "main": "一覧画像を作る" },
#   "処理": ["対象の頭を決める", "撮影する", "システムの python3 で並べる"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    import head_style
    import head_swap
    # キーの指定が無ければ、head_style.json の全部の頭を撮る
    keys = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(head_style.config()["heads"])
    names = head_swap.catalog()
    folder = os.environ.get("CATALOG_TILES") or tempfile.mkdtemp()
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "output", "head_swap", "catalog.png")
    # 先に 1 枚ずつ撮ってから、一覧にまとめる
    render_heads(setup_scene(), keys, folder)
    items = [f"{k}={names[k]}" for k in keys]
    # PIL は Blender の外の python3 で動かす
    subprocess.run(["python3", os.path.abspath(__file__), "--montage", folder, out, *items], check=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--montage"]:
        # --montage 付きは合成だけを行う
        montage(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        main()
