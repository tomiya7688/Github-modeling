# ===== このファイルの地図 =====
# 作る物: 水色ブラウス、紺スカート、靴下、靴 (自分の服を作る時の見本)
# 呼ばれ方: outfits.py がこのファイルを読み込んで build(f) を呼ぶ
# 関数: build(f) の 1 つだけ。上の服 → スカート → 靴下 → 靴の順
# 書き換える所:
#   color = 色、parts = 部品ごとの色と柄、decor = 飾り (種類, 付ける場所)

# 衣装の型: 見本のブラウスと紺スカート。outfits.py が読み込んで build(f) を呼ぶ。
"""自分の服の見本。このファイルを templates/ の中でコピーして (例: templates/my_dress.py)、数値と色を変える。
ファイル名が衣装のキー、NAME が GUI に出る名前。詳しくは docs/outfit_template.md。
"""
import outfit_templates as T

NAME = "見本: 水色ブラウスと紺スカート"
BLUE, NAVY, WHITE, PINK = (188, 222, 246), (72, 84, 132), (255, 255, 255), (238, 132, 172)


# ===== 衣装を組み立てる =====
# {
#   "責務": {"build": "見本のブラウスと紺スカートを作る"},
#   "処理": ["上下の服を作る", "小物と靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # --- 上の服 (ブラウス) ---
    # parts で胴・そで・襟の色柄を分け、decor でボタン・タグ・リボンを付ける
    T.top(f,
          color=BLUE,                # 色 (赤, 緑, 青) 0〜255
          hem_z=1.0,                 # 裾の高さ (基準の体での m)
          sleeve=0.35,               # 袖丈: 0=なし 0.35=半袖 1=手首
          ease=0.009,                # ゆとり
          collar="shirt",            # none / stand / peter / shirt / hood
          drape=0.6,
          parts={"body": {"color": BLUE, "pattern": "stripe", "color2": WHITE, "scale": 2.4},   # scale は cm
                 "sleeve": {"color": WHITE, "pattern": "dot", "color2": BLUE, "scale": 3},
                 "collar": {"color": WHITE}},
          decor=[{"type": "button", "at": "chest", "count": 4, "color": NAVY, "spacing": 0.035},
                 {"type": "tag", "at": "chest", "side": "right", "color": WHITE},
                 {"type": "ribbon", "at": "collar", "color": PINK, "size": 0.03}])
    # --- 下の服 (スカート) ---
    # parts で本体と裾の柄を分け、decor で裾のレースと腰の星を付ける
    T.skirt(f, color=NAVY, length=0.50, flare=0.10, pleats=18, band_color=(58, 68, 108),
            parts={"skirt": {"color": NAVY, "pattern": "check", "color2": (150, 164, 214), "scale": 7},
                   "hem": {"color": (58, 68, 108), "pattern": "line", "color2": WHITE, "scale": 11}},
            decor=[{"type": "lace", "at": "hem", "color": WHITE},
                   {"type": "star", "at": "hip", "side": "left", "color": (250, 224, 120)}])
    # --- 靴下と靴 ---
    # 靴下の両側にリボン、靴にハート
    T.socks(f, color=WHITE, top_z=0.30, band=BLUE,
            decor=[{"type": "ribbon", "at": "sock", "side": "both", "size": 0.018, "color": PINK}])
    T.shoes(f, color=(72, 56, 70), sole_color=(48, 38, 48), style="strap",
            decor=[{"type": "heart", "at": "shoe", "size": 0.009, "color": PINK}])
