# ===== このファイルの地図 =====
# 作る物: フレアのミニスカート + T シャツ + 靴下 + ローファー
# 呼ばれ方: outfits.py がこのファイルを読み込んで build(f) を呼ぶ
# 関数: build(f) の 1 つだけ。上の服 → スカート → 靴下 → 靴の順に作る

# 衣装の型: フレアのミニスカートと T シャツ。outfits.py が読み込んで build(f) を呼ぶ。
"""ミニスカート (フレア) と Tシャツ。上下の別の組み合わせは outfits.combine。"""
import outfit_templates as T

NAME = "ミニスカート (フレア) とTシャツ"


# ===== 衣装を組み立てる =====
# {
#   "責務": {"build": "フレアのミニスカートと T シャツを作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 上の服は outfit_templates の plain_top にまかせる (ここでは色を指定しない)
    T.plain_top(f)
    # 下は mini の "flare" (フレア) を選ぶ。color はスカートの色 (赤, 緑, 青)
    T.mini(f, "flare", color=(236, 140, 172))
    # 足元: 靴下 (top_z は上端の高さ) とローファー
    T.socks(f, top_z=0.30)
    T.shoes(f, color=(92, 60, 66), style="loafer")
