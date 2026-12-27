# 衣装の型: タイトのミニスカートと T シャツ。outfits.py が読み込んで build(f) を呼ぶ。
"""ミニスカート (タイト) と Tシャツ。上下の別の組み合わせは outfits.combine。"""
import outfit_templates as T

NAME = "ミニスカート (タイト) とTシャツ"


# {
#   "責務": {"build": "タイトのミニスカートと T シャツを作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    T.plain_top(f)
    T.mini(f, "tight", color=(56, 50, 68))
    T.socks(f, top_z=0.30)
    T.shoes(f, color=(92, 60, 66), style="loafer")
