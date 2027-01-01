# ===== このファイルの地図 =====
# 作る物: セーラー服 (長袖、後ろが四角い襟、紺のプリーツ)、肩かけかばん、赤いスカーフ、靴下、靴
# 呼ばれる順:
#   build
#     (身頃) → skirt → tuck_under
#     → collar → collar_outer / collar_opening
#     → bag_and_scarf → (靴下と靴)
# 関数の役割:
#   collar_outer   … 襟の外周の形 (内側が正の距離)
#   collar_opening … 前の V の開きの形
#   collar         … 襟と白い二本線
#   skirt          … 紺のプリーツ
#   tuck_under     … スカートの上端を上着の内側へ入れる
#   bag_and_scarf  … かばん、肩ひも、スカーフ
#   build          … 全体を順に組み立てる

# 衣装の型: セーラー服とかばん。outfits.py が読み込んで build(f) を呼ぶ。
"""セーラー服 (長袖・ひざ丈プリーツ) と肩かけかばん。"""
import os
import sys

import outfit_templates as T
from mathutils import Vector

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _outing_parts as P
import _taut_strap as S

NAME = "セーラー服"
NAVY, WHITE, RED = (44, 56, 100), (250, 250, 253), (204, 60, 82)
LEATHER, GOLD = (98, 66, 60), (214, 176, 100)


# ===== 襟の形を決める式 =====
# {
#   "責務": {"collar_outer": "セーラー襟の外周から内側への距離を返す"},
#   "処理": ["前は V の先へ斜めに、後ろは四角く下げる", "肩幅で打ち切る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def collar_outer(f, p):
    # low は襟の下の線。前は中心から外へ離れるほど高くして V にし、後ろは一定の高さで四角にする
    x = abs(p.x)
    low = f.z(1.214) + 1.15 * x if p.y > f.neck_y else f.z(1.205)
    # 下の線からの距離と、左右の端 (中心から 0.106m) までの距離の、小さい方を返す
    return min(p.z - low, 0.106 - x)


# {
#   "責務": {"collar_opening": "セーラー襟の前の V の開きから外側への距離を返す"},
#   "処理": ["前だけ、上へ行くほど広くなる開きを測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "襟の側が正の距離 (m)"}
# }
def collar_opening(f, p):
    # 後ろ側は開きが無いので、いつも内側とする
    if p.y <= f.neck_y:
        return 1.0
    return abs(p.x) - 0.30 * max(0.0, p.z - f.z(1.238))


# ===== 襟を作る =====
# {
#   "責務": {"collar": "前が V で後ろが四角い一枚の襟と、外周の白い二本線を作る"},
#   "処理": ["胸の谷を渡す", "身頃の面を写して襟の形に切り抜く", "外周から一定の距離の線を管にして重ねる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def collar(f, body):
    # 胸の谷を先に渡してから、身頃の面を襟の形 (2 つの式の両方が正の所) に切り抜いて紺の襟にする
    T.bridge_chest([body], f.z(1.19), f.z(1.32), f.cy)
    base = lambda p: min(collar_outer(f, p), collar_opening(f, p))
    tris, lift = P.shell_patch(f, "sailor_collar", [body], base, 0.0036, ((0.0, 1.0, f.mat(NAVY)),))
    # 外周から 8mm と 15mm の所に、白い線を 2 本重ねる
    outer = lambda p: collar_outer(f, p)
    for level in (0.0080, 0.0150):
        for line in P.contour(tris, lift, outer, level, extra=0.0008):
            f.tube("sailor_line", line, 0.0015, f.mat(WHITE), "torso", seg=6, part="collar", line=0)


# ===== スカート =====
# {
#   "責務": {"skirt": "上着の裾の中へ上端をしまった紺のプリーツを作る"},
#   "処理": ["プリーツを作る", "腰帯を消す", "裾より上を短く切って上着の内側へ入れる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃"},
#   "戻り値": []
# }
def skirt(f, body):
    # プリーツを作り、一緒にできる腰帯 (sash) は消す
    T.skirt(f, NAVY, length=0.50, flare=0.095, pleats=22, band_color=NAVY)
    for o in [o for o in f.coll.objects if o.get("part") == "sash"]:
        T.bpy.data.objects.remove(o)
    # 裾より上の高さの面を切り落としてから、残りを上着の内側へ入れる
    for o in [o for o in f.coll.objects if o.get("part") == "skirt"]:
        P.drop_above(o, f.z(1.040))
        tuck_under(f, o, body)


# {
#   "責務": {"tuck_under": "上着の裾の高さより上にあるスカートの点を上着の内側へ入れる"},
#   "処理": ["胴の軸から光線を出して上着の位置を測る", "上着の 4mm 内側より外にある点を戻す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "スカート", "body": "身頃"},
#   "戻り値": []
# }
def tuck_under(f, ob, body):
    # 上着の当たり判定と、上着のいちばん低い高さ (裾) を用意する
    tree = T.BVHTree.FromPolygons([v.co for v in body.data.vertices], [list(p.vertices)
        for p in body.data.polygons])
    low = min(v.co.z for v in body.data.vertices)
    # 裾より下の点と、胴の軸の真上にある点はそのまま
    for v in ob.data.vertices:
        out = Vector((v.co.x, v.co.y - f.cy, 0))
        if v.co.z < low - 0.004 or out.length < 1e-4:
            continue
        # 軸から点の向きへ光線を飛ばし、上着に当たったら、その 4mm 内側より外へ出ないように縮める
        axis = Vector((0, f.cy, max(v.co.z, low + 0.004)))
        hit = tree.ray_cast(axis, out.normalized(), 0.4)[0]
        if hit:
            r = min(out.length, (hit - axis).length - 0.004)
            v.co.x, v.co.y = out.x * r / out.length, f.cy + out.y * r / out.length


# ===== かばんとスカーフ =====
# {
#   "責務": {"bag_and_scarf": "かばんを下げ、肩ひもの上に赤いスカーフを結ぶ"},
#   "処理": ["かばんを斜め前へ向けて張った肩ひもを付ける", "ひもの上にリボンを結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def bag_and_scarf(f):
    # かばんを下げ、正面を向けてから、張った革の肩ひもを付ける
    T.bag(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar", "sash")], color=LEATHER)
    strap = S.taut_strap(f, S.face_front(f), LEATHER, GOLD)
    # 結ぶ位置を測る間だけ、ひもを襟の一部として扱う
    strap["part"] = "collar"
    # 襟と身頃の表面にリボン (スカーフ) を結び、ひもの部品の種類を bag に戻す
    lay = T.layer(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar")])
    T.bow(f, "scarf", lay(Vector((0, 0.3, f.z(1.230))), 0.012), 0.060, RED, tail=1.5)
    strap["part"] = "bag"


# ===== 組み立て =====
# {
#   "責務": {"build": "セーラー服とかばんを作る"},
#   "処理": ["上下の服と襟を作る", "かばんとスカーフを付ける", "靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 身頃 (襟なし、紺の袖口)
    body = T.top(f, WHITE, hem_z=1.0, sleeve=1.0, ease=0.014, collar="none", neck=0.040, drape=0.35,
                 sleeve_loose=0.012,
                 cuff_color=NAVY, placket=False)
    # スカート → 襟 → かばんとスカーフ
    skirt(f, body)
    collar(f, body)
    bag_and_scarf(f)
    # 靴下とローファー
    T.socks(f, (40, 44, 66), top_z=0.50, band=(62, 70, 100))
    T.shoes(f, color=(92, 56, 50), sole_color=(58, 38, 38), style="loafer", accent=(70, 42, 40), sole_h=0.022)
