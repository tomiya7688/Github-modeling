# ===== このファイルの地図 =====
# ダッフルのキャラの髪と飾りの定義。組み立ては chara_common.run が行う。
#   style (髪型。streaks を前髪に重ねる) / decorate (三つ編みとひまわり)

# ダッフルコート (虎色の三つ編み)の子を組み立てる。髪型と髪飾りを定義する。色・表情・服は chara_duffle.json。
# 読み込み・着付け・描画の流れは chara_common.py。
# ===== 読み込みの準備 =====
"""実行: blender -b -t 2 --factory-startup --python-exit-code 1 --python chara_duffle.py [-- --quick]"""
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
#   "責務": {"style": "毛先の巻いた肩下の髪・片側の三つ編み・こげ茶の筋の定義を返す"},
#   "処理": ["前髪・横の房・背中の幕・三つ編み・筋を指定する"],
#   "引数": {},
#   "戻り値": {"style": "区分名 → 定義の辞書"}
# }
def style():
    base = {"crown": MH.CROWN, "bangs": K.parted_bangs(0.002),
            "strands": [K.side_lock("frame", -0.20, wave=0.020, curl=0.02),
                        K.side_lock("side", -0.12, x=0.112, wave=0.014)],
            "sheets": [K.back_sheet(-0.17, spread=0.7, amp=0.030, curl=(-40, 30, -30, 40), n=15)]}
    return dict(base, overlay={"bangs": streaks()})



# ===== 前髪に重ねる濃い色の筋 =====
# {
#   "責務": {"streaks": "前髪に重ねるこげ茶の細い房を返す"},
#   "処理": ["3 本の房を本体の前髪より少し浮かせて並べる"],
#   "引数": {},
#   "戻り値": {"bangs": "前髪の定義"}
# }
def streaks():
    return [("s_l", -0.020, [(-0.030, 0.166), (-0.040, 0.128), (-0.040, 0.104), (-0.031, 0.082)], 0.011,
             0.0100),
            ("s_m", 0.010, [(0.016, 0.168), (0.016, 0.132), (0.010, 0.104), (0.000, 0.078)], 0.009, 0.0118),
            ("s_r", 0.046, [(0.064, 0.160), (0.080, 0.124), (0.083, 0.086), (0.076, 0.044)], 0.011, 0.0098)]


# ===== 三つ編みとひまわり =====
# {
#   "責務": {"decorate": "右の横に三つ編みとひまわりを足す"},
#   "処理": ["頭の髪の表面に三つ編みを置く", "ひまわりの髪飾りを重ねる"],
#   "引数": {"d": "K.Deco"},
#   "戻り値": []
# }
def decorate(d):
    from mathutils import Vector
    B = d.hair.B
    # 三つ編みが通る点 (方位角, 仰角, 浮かせ量)
    way = [(-28, 52, 0.018), (-55, 45, 0.024), (-84, 36, 0.026), (-112, 20, 0.028), (-122, -4, 0.028)]
    # 本体の髪とは別の入れ物に編んでから、元に戻す
    extra = K.HS.Locks(B.V, B.z_top, B.z_bot, 3)
    keep, B.A = B.A, extra
    K.braid(B, [B.on_dome(az, el, pad) for az, el, pad in way], "duffle", 1.1)
    B.A = keep
    # 別のメッシュにして、頭の骨に付けて輪郭線を付ける
    o = extra.mesh("Hair_braid", d.hair.objs[0].data.materials[0])
    K.MH.attach(d.arm, o)
    d.V.add_outline(o, 0.0007)
    # 三つ編みの近くにひまわりを置く
    p, n = d.spot(-0.082, 0.098, 0.022)
    d.flower(p, n, 0.024, (252, 206, 70), (120, 78, 40), 10)

# ===== 直接実行 =====

if __name__ == "__main__":
    C.run("duffle", style, decorate)
