# ===== このファイルの地図 =====
# メイドのキャラの定義。組み立ては chara_common.run が行う。
#   style (髪型) / decorate (何も足さない)

# クラシックメイド (銀の波打つ超ロング)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_maid.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_maid.py [-- --quick]"""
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
#   "責務": {"style": "銀の波打つとても長い髪の定義を返す"},
#   "処理": ["やわらかい前髪・横の房・背中の幕を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    return {"crown": MH.CROWN, "bangs": K.parted_bangs(0.008), "nape": True,
            "strands": [K.side_lock("frame", -0.38, wave=0.020),
                        K.side_lock("side", -0.20, x=0.112, wave=0.014, w=0.022)],
            "sheets": [K.back_sheet(-0.80, spread=1.0, amp=0.046, curl=(-18, -10, 12, 20), n=19)]}



# ===== 髪飾り =====
# {
#   "責務": {"decorate": "髪飾りは服のヘッドドレスを使うので何も足さない"},
#   "処理": ["何もしない"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    return


# ===== 直接実行 =====
if __name__ == "__main__":
    C.run("maid", style, decorate)
