# ===== このファイルの地図 =====
# 紺の短髪のキャラの定義。組み立ては chara_common.run が行う。
#   style (髪型) / decorate (三日月と星)

# 黒と金の服用の別の子 (紺の短髪と翠の目)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_nocturne.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_nocturne.py [-- --quick]"""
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
#   "責務": {"style": "紺から青緑へ変わる短髪の定義を返す (元の絵の子とは別の髪型)"},
#   "処理": ["斜めに流す前髪・横の房・短い幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    import chara_black as CB
    return {"crown": MH.CROWN, "bangs": CB.BANGS, "curtain": K.bob_curtain(-0.035, 0.052), 
            "strands": [K.side_lock("frame", -0.11, x=0.108, curl=0.022, w=0.030)]}



# ===== 髪飾り =====
# {
#   "責務": {"decorate": "銀の三日月と星の髪飾りを付ける"},
#   "処理": ["月と星を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    # 髪の表面の2か所に、月と星を置く
    p, n = d.spot(-0.074, 0.128, 0.018)
    d.moon(p, n, 0.022, (214, 220, 240))
    p, n = d.spot(-0.054, 0.152, 0.016)
    d.star(p, n, 0.010, (214, 220, 240))


# ===== 直接実行 =====
if __name__ == "__main__":
    C.run("nocturne", style, decorate)
