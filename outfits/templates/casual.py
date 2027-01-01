# ===== このファイルの地図 =====
# 作る物: パーカー、長ズボン、フードのひも、前ポケット、胸のハートのワッペン、靴下、スニーカー
# 呼ばれる順:
#   build
#     (パーカーとズボン) → _hood_strings → _front_pocket → _patch_emblem → (靴下と靴)
# 関数の役割:
#   _hood_strings … 左右のひも、はと目、先の金具
#   _front_pocket … お腹の前ポケット
#   _patch_emblem … 胸のワッペン
#   build         … 全体を順に組み立てる

# 衣装の型: パーカーと長ズボン。outfits.py が読み込んで build(f) を呼ぶ。
"""パーカーと長ズボン。"""
import math
import bpy
import outfit_templates as T
from mathutils import Vector
NAME = "パーカーと長ズボン"
ORDER = 3                                        # 一覧に並べる順


# ===== 部品: フードのひも =====
# {
#   "責務": {"_hood_strings": "フードのひもを付ける"},
#   "処理": ["胸の面に沿う点を取る", "はと目と先の金具を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト"},
#   "戻り値": []
# }
def _hood_strings(f, top):
    # zn: 正面中央のいちばん高い頂点の高さ。ここからひもを垂らす
    zn = max(v.co.z for v in top.data.vertices if v.co.y > f.cy and abs(v.co.x) < 0.01)
    metal = f.mat((232, 214, 150), gloss=0.9)
    for s in (1, -1):                                  # フードのひも (はと目と先の金具)
        # 服の表面に沿う 11 点を下へ取る。sin で少し左右に揺らして、ひもらしくする
        path = [f.surface(top, s * (0.018 + 0.008 * t / 10 + 0.003 * math.sin(t * 0.9)),
                          zn - 0.012 - 0.135 * t / 10,
                          gap=0.008) for t in range(11)]
        # 取れなかった点は除く
        path = [p for p in path if p is not None]
        # 上の端にはと目、点をつないでひも、下の端に金具
        f.button("eyelet", path[0] - Vector((0, 0.003, -0.004)), Vector((0, 1, 0.3)), 0.006, metal)
        f.tube("string", path, 0.0030, f.mat((252, 250, 255)), "torso")
        f.tube("string_tip", [path[-1], path[-1] + Vector((0, 0.001, -0.012)),
                              path[-1] + Vector((0, 0.001, -0.026))],
               0.0048, f.mat((240, 138, 178)), "torso")


# ===== 部品: 前ポケット =====
# {
#   "責務": {"_front_pocket": "前ポケットを作る"},
#   "処理": ["服の表面に面を作る", "口の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト", "hoodie": "パーカーの色", "rib": "リブの色"},
#   "戻り値": []
# }
def _front_pocket(f, top, hoodie, rib):
    rows = []                                          # 前ポケット
    # 上から下へ 9 段。下へ行くほど幅 (half) が広がる
    for j in range(9):
        t = j / 8
        half = 0.062 + 0.034 * T.smooth01(t * 1.6)
        # 1 段は 17 点。中央ほど、下の段ほど、服から浮かせてふくらみを出す
        rows.append([f.surface(top, half * (i / 8 - 1), f.z(1.095) - 0.112 * t,
                               gap=0.006 + 0.006 * math.sin(math.pi * i / 16) * t) for i in range(17)])
    # ポケットの布: 左右と下の縫い目、下ほど濃くなる影、2 本の折り影
    pm = f.cloth((188, 170, 232), (("vline", 0.04, 0.005, (132, 112, 188), False),
                                   ("vline", 0.96, 0.005, (132, 112, 188), False),
                                   ("hline", 0.05, 0.008, (132, 112, 188), 60),
                                   ("grad", 0.3, 1.0, T.shade_of(hoodie), 0.6),
                                   ("fold", 0.30, 0.9, 0.1, 0.03, 0.08, 0.8),
                                   ("fold", 0.72, 0.9, 0.1, 0.03, -0.08, 0.8)), size=(512, 256))
    # 面を張り、両わきの口に縁を付ける
    f.grid("pocket", rows, pm, "torso", 0.0009, loop=False, part="other")
    for col in (0, -1):
        f.tube("pocket_edge", [r[col] for r in rows], 0.0032, f.mat(rib), "torso")


# ===== 部品: 胸のワッペン =====
# {
#   "責務": {"_patch_emblem": "胸のハートのワッペンを付ける"},
#   "処理": ["ハートを作る", "衣装に移してウェイトを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "top": "上着の胴のオブジェクト"},
#   "戻り値": []
# }
def _patch_emblem(f, top):
    p = f.surface(top, -0.052, f.z(1.262), gap=0.006)   # 胸のワッペン
    if p:
        # heart は衣装の外にオブジェクトを作るので、前後の差で増えた物を見つける
        before = set(bpy.data.objects)
        f.V.heart("patch", p, Vector((0, 1, 0.1)), 0.022, f.mat((246, 150, 190)), depth=0.2)
        # 増えた物を衣装に移し、胴の骨に付ける。アーマチュアはモディファイアの先頭へ
        for o in set(bpy.data.objects) - before:
            f.adopt(o)
            o["part"] = "other"
            f.bind(o, "torso")
            o.modifiers.move(o.modifiers.find("arm"), 0)


# ===== 組み立て =====
# {
#   "責務": {"build": "パーカーと長ズボンを作る"},
#   "処理": ["上下を作る", "ひも・ポケット・ワッペンを付ける", "靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 使う色: パーカー、リブ (そで口や裾)、デニム
    hoodie, rib, denim = (196, 180, 236), (166, 146, 216), (92, 108, 156)
    # --- パーカーと長ズボン ---
    top = T.top(f, hoodie, hem_z=0.93, sleeve=1.0, ease=0.026, collar="hood", neck=0.047, drape=0.12,
                sleeve_loose=0.024, hem_band=rib, collar_color=rib, stitch=(132, 112, 188))
    T.pants(f, denim, ankle_z=0.11, loose=0.012, cuff_color=(132, 148, 196))
    # --- 上に付ける部品 ---
    _hood_strings(f, top)
    _front_pocket(f, top, hoodie, rib)
    _patch_emblem(f, top)
    # --- 靴下とスニーカー ---
    T.socks(f, (252, 250, 255), top_z=0.24, band=(214, 198, 240))
    T.shoes(f, color=(248, 246, 252), sole_color=(232, 140, 176), style="sneaker", accent=(178, 152, 224),
            sole_h=0.028, gloss=0.2)
