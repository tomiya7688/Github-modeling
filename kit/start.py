# ===== このファイルの地図 =====
# 呼ばれる順:
#   main → register → prepare (setup → show_panel)
# [1] 起動処理
#   show_panel: 3D ビューの右側パネルを開いてマテリアル表示にする
#   prepare: 着せ替えの準備をしてパネルを開く
#   main: パネルを登録して準備を始める

# 着せ替えアプリの起動処理。モデルを開いた直後にパネルを出して準備まで済ませる。
# 使い方: blender models/base_v2.blend --python kit/start.py  (Windows は start.bat)
import os
import sys

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, d) for d in ("kit", "outfits", "hair", "characters")]
import dressup_ui as ui


# ===== 起動処理 =====

# {
#   "責務": {"show_panel": "3D ビューの右側パネルを開いてマテリアル表示にする"},
#   "処理": ["全画面の 3D ビューを探す", "サイドバーと表示方式を設定する"],
#   "引数": {},
#   "戻り値": []
# }
def show_panel():
    # 開いている全画面の 3D ビューで、サイドバーと材質の色を表示する
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.show_region_ui = True
                area.spaces.active.shading.type = "MATERIAL"


# {
#   "責務": {"prepare": "着せ替えの準備をしてパネルを開く"},
#   "処理": ["準備する", "画面がある場合はパネルを開く"],
#   "引数": {},
#   "戻り値": {"interval": "None (タイマーを1回で終える)"}
# }
def prepare():
    # 着せ替えの準備をしてから、画面があれば表示を整える
    ui.setup()
    if not bpy.app.background:
        show_panel()
    # None を返すと、タイマーが繰り返さない
    return None


# {
#   "責務": {"main": "パネルを登録して準備を始める"},
#   "処理": ["登録する", "画面がある場合は画面が出た後に準備する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    # パネルを登録してから準備する
    ui.register()
    if bpy.app.background:
        prepare()
    else:
        # 起動直後は画面が出来ていないので、少し待ってから準備する
        bpy.app.timers.register(prepare, first_interval=0.5)


main()
