# ===== このファイルの地図 =====
# おかっぱのキャラの定義。組み立ては chara_common.run が行う。
#   style (髪型) / decorate (角と尾)

# 制服 (金の短いおかっぱと角)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_school_bob.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_school_bob.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hairkit as K
import maid_hair as MH


# ===== 髪型 =====
# {
#   "責務": {"style": "毛先が内に入る短いおかっぱの定義を返す"},
#   "処理": ["そろえた前髪・横の房・短い幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.blunt_bangs(0.070, 11), "curtain": K.bob_curtain(-0.035),
            "strands": [K.side_lock("frame", -0.055, x=0.108, w=0.034)]}



# ===== 角と尾 =====
# {
#   "責務": {"decorate": "黒い角と灰色の尾を付ける"},
#   "処理": ["角を頭の横に付ける"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    d.horn(-38, 58, (34, 32, 42))
    d.tail((168, 168, 184), 0.016, side=-1)


# ===== 直接実行 =====
if __name__ == "__main__":
    C.run("school_bob", style, decorate)
