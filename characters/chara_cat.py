# 猫耳パーカー (氷色の超ロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_cat.json。
# 読み込み・着付け・描画の流れは chara_common.py。
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_cat.py [-- --quick]"""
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
#   "責務": {"style": "氷色のとても長いまっすぐ気味の髪の定義を返す"},
#   "処理": ["やわらかい前髪・長い横の房・背中の幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.006), "nape": True,
            "strands": [K.side_lock("frame", -0.34, wave=0.008), K.side_lock("side", -0.16, x=0.108, wave=0.006, w=0.024)],
            "sheets": [K.back_sheet(-0.82, spread=1.2, amp=0.028, n=19)]}



# {
#   "責務": {"decorate": "魚の骨と肉球の髪留めと尾を付ける"},
#   "処理": ["魚の骨の留め具"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    d.bar_pin(0.052, 0.078, [(96, 130, 206), (244, 170, 196), (240, 214, 140)])
    for dx in (-0.010, 0.0, 0.010):
        d.line([d.spot(0.052 + dx, 0.086, 0.009)[0], d.spot(0.052 + dx, 0.070, 0.009)[0]], 0.0016, (96, 130, 206))
    p, n = d.spot(-0.048, 0.128, 0.010)
    d.disc(p, n, [0.015] * 16, (252, 250, 255))
    d.disc(p + n * 0.005, n, [0.0075] * 10, (242, 160, 184))
    for k in (-1, 0, 1):
        d.disc(p + n * 0.005 + __import__("mathutils").Vector((0.008 * k, 0, 0.010 - 0.002 * abs(k))), n, [0.0032] * 8,
               (242, 160, 184))
    d.tail((214, 228, 244), 0.022)


if __name__ == "__main__":
    C.run("cat", style, decorate)
