# ===== このファイルの地図 =====
# 反映前の短い確認。main が step で順に実行する:
#   登録 -> 準備 -> 衣装 -> 髪型 -> キャラ適用 -> 描画 (出力先の指定があるとき)

# 公開しているモデルで着せ替えが一通り動くかを短時間で確かめる。
# 使い方: blender -b models/base_v2.blend --python-exit-code 1 --python tests/smoke.py -- 画像.png
# ===== 読み込みと準備 =====
import math
import os
import sys
import traceback

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, d) for d in ("kit", "outfits", "hair", "characters")]
import dressup_ui as ui

FAILED = []


# ===== 確認の道具 =====
# {
#   "責務": {"step": "1項目を実行して合否を記録する"},
#   "処理": ["実行する", "例外なら内容を表示して失敗に数える"],
#   "引数": {"name": "項目名", "run": "実行する関数"},
#   "戻り値": []
# }
def step(name, run):
    try:
        run()
        print("OK", name, flush=True)
    except Exception as error:      # どの失敗も次の項目へ進んで数える
        FAILED.append(name)
        print("NG", name, type(error).__name__, error)
        traceback.print_exc()


# {
#   "責務": {"armature": "現在のアーマチュアを返す"},
#   "処理": ["最初のアーマチュアを選ぶ"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュア"}
# }
def armature():
    return next(o for o in bpy.data.objects if o.type == "ARMATURE")


# ===== 描画 =====
# {
#   "責務": {"render_front": "正面の全身を1枚描く"},
#   "処理": ["カメラを用意する", "正面に置いて描画する"],
#   "引数": {"path": "出力先"},
#   "戻り値": []
# }
def render_front(path):
    scene = bpy.context.scene
    if not scene.camera:
        scene.camera = bpy.data.objects.new("smoke_cam", bpy.data.cameras.new("smoke_cam"))
        scene.collection.objects.link(scene.camera)
    # カメラが無ければ作る
    cam = scene.camera
    # GPU が無い環境でも描けるように Cycles (CPU) で少ないサンプルにする
    scene.render.engine, scene.cycles.samples = "CYCLES", 8
    cam.data.type, cam.data.ortho_scale = "ORTHO", 1.9
    cam.location, cam.rotation_euler = (0, 5, 0.88), (math.pi / 2, 0, math.pi)
    scene.render.resolution_x, scene.render.resolution_y = 500, 960
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ===== 確認する項目 =====
# {
#   "責務": {"main": "準備から描画までを順に確かめる"},
#   "処理": ["登録と準備", "衣装・髪・キャラの切り替え", "描画", "失敗があれば終了コード1"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    # 順に実行し、失敗があっても最後まで進む
    step("register", ui.register)
    step("setup", ui.setup)
    step("outfit", lambda: ui.set_outfit(armature(), "preset_school"))
    step("hair", lambda: ui.set_hair(armature(), key="bob"))
    import chara_apply
    step("chara", lambda: chara_apply.apply(armature(), "snow_lounge"))
    if "--" in sys.argv:
        step("render", lambda: render_front(os.path.abspath(sys.argv[-1])))
    print("SMOKE", "NG " + ",".join(FAILED) if FAILED else "OK")
    if FAILED:
        sys.exit(1)


main()
