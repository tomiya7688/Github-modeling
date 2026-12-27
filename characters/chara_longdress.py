# 付け襟ドレス (黒茶の乱れ髪ロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_longdress.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_longdress.py [-- --quick]"""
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
#   "責務": {"style": "黒茶の長い髪の定義を返す"},
#   "処理": ["束の空く前髪・横の房・うねる背中の幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.010), "nape": True,
            "strands": [K.side_lock("frame", -0.36, wave=0.014), K.side_lock("side", -0.22, x=0.112, wave=0.018, w=0.018)],
            "sheets": [K.back_sheet(-0.72, spread=1.3, amp=0.040, curl=(-30, -14, 18, 34), n=19)]}



# {
#   "責務": {"decorate": "右のこめかみに赤い細リボンを付ける"},
#   "処理": ["リボンを置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    p, n = d.spot(-0.082, 0.105, 0.014)
    d.bow(p, n, 0.042, (170, 48, 66), 2.6, roll=-0.4)


if __name__ == "__main__":
    C.run("longdress", style, decorate)
