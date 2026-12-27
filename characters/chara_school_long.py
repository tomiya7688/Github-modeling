# 制服 (金の編み込みロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_school_long.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_school_long.py [-- --quick]"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chara_common as C
import chara_hairkit as K
import maid_hair as MH


# {
#   "責務": {"style": "金の波打つ長い髪と編み込みの定義を返す"},
#   "処理": ["前髪・横の房・背中の幕・左右の三つ編みを指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    way = [(50, 42, 0.014), (74, 30, 0.020), (100, 20, 0.022), (128, 12, 0.022), (178, 10, 0.022)]
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.002), "braids": [("braid", way, 1.0)],
            "strands": [K.side_lock("frame", -0.30, wave=0.016), K.side_lock("side", -0.16, x=0.110, wave=0.012, w=0.022)],
            "sheets": [K.back_sheet(-0.68, spread=0.9, amp=0.042, curl=(-20, -10, 14, 22), n=19)]}



# {
#   "責務": {"decorate": "左のこめかみに青い花の髪留めを付ける"},
#   "処理": ["花を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    p, n = d.spot(-0.066, 0.135, 0.014)
    d.flower(p, n, 0.020, (150, 160, 226), (236, 232, 250))


if __name__ == "__main__":
    C.run("school_long", style, decorate)
