# ===== このファイルの地図 =====
# ゴシックのキャラの定義。組み立ては chara_common.run が行う。
#   style (髪型) / decorate (髪留めと星)

# 黒茶ゴシック (こげ茶の肩丈)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_gothic.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_gothic.py [-- --quick]"""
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
#   "責務": {"style": "こげ茶の肩までの髪の定義を返す"},
#   "処理": ["そろえた前髪・横の房・短い幕と肩の房を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.blunt_bangs(0.062, 11, 0.003),
            "curtain": K.bob_curtain(-0.095, 0.054),
            "strands": [K.side_lock("frame", -0.13, x=0.106, curl=0.012, w=0.034)],
            "sheets": [K.back_sheet(-0.095, spread=0.3, amp=0.006, curl=(14, 8, -8, -14), n=13)]}



# ===== 髪留め =====
# {
#   "責務": {"decorate": "前髪に交差の髪留めと星を付ける"},
#   "処理": ["留め具を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    d.cross_pin(0.046, 0.108, (50, 36, 44), 0.013)
    p, n = d.spot(0.070, 0.090, 0.010)
    d.star(p, n, 0.010, (232, 226, 240))


# ===== 直接実行 =====
if __name__ == "__main__":
    C.run("gothic", style, decorate)
