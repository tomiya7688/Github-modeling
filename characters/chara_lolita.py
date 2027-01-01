# ===== このファイルの地図 =====
# ロリータのキャラの定義。組み立ては chara_common.run が行う。
#   style (髪型) / decorate (金の留め具)

# クラシカルロリータ (亜麻色のボブ)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_lolita.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_lolita.py [-- --quick]"""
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
#   "責務": {"style": "毛先を巻いた亜麻色のボブの定義を返す"},
#   "処理": ["やわらかい前髪・巻いた横の房・短い幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.004), "curtain": K.bob_curtain(-0.075, 0.052),
            "strands": [K.side_lock("frame", -0.095, x=0.108, curl=0.024, w=0.032)]}



# ===== 髪飾り =====
# {
#   "責務": {"decorate": "髪飾りは服 (ヘッドドレス) にあるので金の留め具だけ足す"},
#   "処理": ["細い留め具を置く"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    d.bar_pin(0.052, 0.092, [(224, 184, 96)])


# ===== 直接実行 =====
if __name__ == "__main__":
    C.run("lolita", style, decorate)
