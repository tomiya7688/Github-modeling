# ===== このファイルの地図 =====
# 作る物: 白シャツ、灰色プリーツ (黒い二本線)、黒い胸のリボン、ルーズソックス、ローファー、肩かけかばん
# 呼ばれる順:
#   build → shirt → pleats → (リボン、靴下、靴、かばん)
# 関数の役割:
#   shirt  … 長袖の白シャツ、袖口、前のボタン
#   pleats … 灰色のプリーツと二本線
#   build  … 全体を順に組み立てる
# C は _cute_parts、P は _outing_parts (同じフォルダの共通部品)

# 参考画像プリセット: 白シャツ、黒いリボン、灰色プリーツ (黒い二本線)、ルーズソックス、ローファー、肩かけかばん。
import os, sys
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _outing_parts as P

NAME = "制服 (白シャツと灰プリーツ)"
ORDER = 301
WHITE, GREY, BLACK, BROWN = (246, 247, 252), (166, 170, 192), (40, 40, 52), (140, 74, 58)


# ===== 部品: 白シャツ =====
# {
#   "責務": {"shirt": "長袖の白シャツと袖口の帯を作る"},
#   "処理": ["襟付きの身頃と袖を作る", "袖口にカフスを巻く", "前立てにボタンを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def shirt(f):
    body = T.top(f, WHITE, hem_z=1.035, sleeve=1.0, ease=0.014, collar="shirt", drape=0.55, sleeve_loose=0.012,
                 stitch=(198, 202, 220))
    # 袖口の帯と、前の 3 つのボタン (数字はそれぞれの高さ)
    C.sleeve_band(f, None, WHITE)
    C.buttons(f, body, 0.0, (1.165, 1.115, 1.075), 0.0048, (206, 208, 224), gap=0.006)
    return body


# ===== 部品: プリーツスカート =====
# {
#   "責務": {"pleats": "灰色のプリーツスカートに黒い二本線を入れる"},
#   "処理": ["ひざ上丈のプリーツを作る", "裾に沿う線を重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def pleats(f):
    rows = T.skirt(f, GREY, length=0.43, waist_z=1.05, flare=0.085, pleats=20, band_color=(146, 150, 174))
    # 裾に黒い線を 2 本。(裾からの距離, 太さ) の組で指定する
    P.skirt_lines(f, len(rows[0]), ((0.026, 0.011), (0.045, 0.004)), BLACK)
    # 下の肌や下着が出ないように広げ、シャツの裾をウエストの中へしまう
    P.cover_under(f)
    P.tuck_in(f, "top")


# ===== 組み立て =====
# {
#   "責務": {"build": "制服を組み立てる"},
#   "処理": ["シャツ", "スカート", "胸のリボン", "靴下と靴", "かばん"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # --- 服 ---
    body = shirt(f)
    pleats(f)
    # --- リボンと足元 ---
    P.ribbon(f, 1.292, 0.046, BLACK)
    P.loose_socks(f, top_z=0.40)
    T.shoes(f, color=(52, 44, 52), sole_color=(30, 26, 32), style="loafer", accent=(30, 26, 32), sole_h=0.024)
    # --- かばん ---
    # かばんを左に下げて平たいひもを付け、最後に全体の輪郭線を細くする
    T.bag(f, [body], color=BROWN, side=-1)
    P.flat_strap(f, BROWN)
    P.thin_lines(f)
