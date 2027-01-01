# キャメル色のブレザー制服。赤チェックのプリーツ、大きなリボンタイ、胸の星章。
#
# 【このファイルの地図】キャメル色のブレザー制服を作る
#   build が全体の順番。呼ぶ順は次のとおり。
#     1. blouse  … 中の白シャツ
#     2. jacket  … 上着 (最後に v_bottom で V の下端をふさぐ)
#     3. emblem  … 胸の星章
#     4. スカート、腰帯、靴下、靴 (build の中で直接作る)
#   C は共通部品 _cute_parts.py、T は outfit_templates。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C

NAME = "キャメルブレザーと赤チェック"
ORDER = 203
CAMEL, BROWN, WINE, GOLD, WHITE = (196, 148, 100), (122, 82, 60), (166, 48, 68), (236, 204, 118), (250, 249, 250)


# ===== 中のシャツ =====

# {
#   "責務": {"blouse": "中に着る白いシャツを作る"},
#   "処理": ["襟付きの袖なしシャツを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"shirt": "シャツの身頃"}
# }
def blouse(f):
    # 袖は上着が受け持つので sleeve=0.0 の袖なし。
    return T.top(f, WHITE, hem_z=1.04, sleeve=0.0, ease=0.007, collar="shirt", drape=0.9, name="shirt",
                 placket=False)


# ===== 上着と胸の飾り =====

# {
#   "責務": {"v_bottom": "上着の V の下端を前立ての布でふさぐ"},
#   "処理": ["上着の面の高さに沿う帯を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "shirt": "中のシャツ"},
#   "戻り値": []
# }
def v_bottom(f, shirt):
    # シャツより外側の面の高さを測る関数を用意する
    lay = T.layer(f, [shirt])
    # 高さ 1.105 → 1.178 を 8 段、横 5 点の格子にする。上の段ほど横幅を 3 割まで狭める
    rows = [[lay(Vector((x * (1 - 0.3 * j / 8), 0.3, f.z(1.105) + (f.z(1.178) - f.z(1.105)) * j / 8)), 0.0145)
             for x in (-0.020, -0.010, 0.0, 0.010, 0.020)] for j in range(9)]
    # その格子に布を張る。縦線 1 本を入れて前立てに見せる
    f.grid("front_panel", rows, f.cloth(CAMEL, (("vline", 0.62, 0.01, BROWN, False),), size=(128, 256)), "torso",
           0.0006, loop=False, part="body")


# {
#   "責務": {"jacket": "前を開けた上着を作る"},
#   "処理": ["長袖の上着を作る", "前を V に開けて折り襟を付ける", "ポケットのふたを重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "shirt": "中のシャツ"},
#   "戻り値": {"body": "上着の身頃"}
# }
def jacket(f, shirt):
    # 上着を作る前の部品を覚えておく (jacket_open に渡して、増えた分を見分けるため)
    before = set(f.coll.objects)
    # まず前の閉じた長袖の上着を作る
    T.top(f, CAMEL, hem_z=0.95, sleeve=1.0, ease=0.019, collar="none", neck=0.048, drape=0.5, sleeve_loose=0.008,
          cuff_color=BROWN, placket=False, name="jacket", stitch=(150, 108, 72))
    # 前を開けて折り襟を付ける
    body = T.jacket_open(f, before, 1.17, 0.062, lapel=(212, 168, 118), edge=BROWN)
    # 左右の腰にふた付きのポケット
    for x in (-0.072, 0.072):
        C.pocket(f, body, "flap", x, 1.110, 0.052, 0.024, BROWN, GOLD)
    # 開けた V の下端を布でふさぐ
    v_bottom(f, shirt)
    return body


# {
#   "責務": {"emblem": "胸に星の校章風ワッペンを付ける"},
#   "処理": ["盾形の縁取りを置く", "中に星を置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "上着の身頃"},
#   "戻り値": []
# }
def emblem(f, body):
    # 盾の形の 5 点 (中心からの横と縦の比率)
    shape = ((-1, 1), (1, 1), (1, -0.1), (0, -1.1), (-1, -0.1))
    # 身頃の表面に少し浮かせて 5 点を置く
    pts = [f.surface(body, -0.068 + 0.016 * x, f.z(1.215) + 0.016 * z, gap=0.006) for x, z in shape]
    # 表面が見つからない点が 1 つでもあれば、校章ごと付けない
    if all(pts):
        f.tube("emblem", pts, 0.0026, f.mat(GOLD, gloss=0.8), "torso", closed=True, part="other")
        # 盾の中央に丸い芯を付ける (冒頭コメントの「星章」の中心部分)
        mid = f.surface(body, -0.068, f.z(1.215), gap=0.006)
        f.button("emblem_core", mid, Vector((0, 1, 0)), 0.0085, f.mat(WINE, gloss=0.6))


# ===== 組み立て =====

# {
#   "責務": {"build": "ブレザー制服を組み立てる"},
#   "処理": ["シャツとリボン", "上着と校章", "チェックのスカート", "靴下と靴とかばん"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # シャツと大きなリボンタイ
    shirt = blouse(f)
    C.bow_on(f, shirt, "ribbon_tie", 0.0, 1.305, 0.066, WINE, gap=0.036, tail=1.3, knot=GOLD)
    # 上着と校章
    body = jacket(f, shirt)
    emblem(f, body)
    # 赤チェックのプリーツスカートと、その上端の腰帯
    T.skirt(f, WINE, length=0.43, waist_z=1.05, flare=0.095, pleats=16, band_color=BROWN, plaid=(92, 40, 62))
    C.band(f, "waist", C.pick(f, "body", "skirt", "sash"), 1.025, 1.070, BROWN, edge=GOLD, gap=0.006)
    # 靴下とローファー
    T.socks(f, (58, 46, 66), top_z=0.55, band=WINE)
    T.shoes(f, color=(112, 66, 46), sole_color=(70, 40, 30), style="loafer", accent=BROWN, sole_h=0.022)
