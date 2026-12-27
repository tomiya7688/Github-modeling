# 参考画像プリセット: 白Tシャツ、桃色のジャージ上着、紺の膝丈プリーツ、白ルーズソックス。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _outing_parts as P

NAME = "桃色ジャージと紺プリーツ"
ORDER = 303
WHITE, PINK, ROSE, NAVY = (247, 248, 252), (246, 166, 188), (224, 126, 154), (54, 64, 92)


# {
#   "責務": {"tshirt": "腰まで丈のある白Tシャツを作る"},
#   "処理": ["丸首の半袖を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "身頃"}
# }
def tshirt(f):
    return T.top(f, WHITE, hem_z=1.035, sleeve=0.30, ease=0.008, collar="none", neck=0.042, drape=0.55,
                 name="shirt", placket=False)


# {
#   "責務": {"jersey": "前を開けたジャージの上着を作る"},
#   "処理": ["ゆったりした長袖と裾リブ・袖リブを作る", "前をまっすぐ開ける", "前端のファスナーを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"body": "上着の身頃"}
# }
def jersey(f):
    before = set(f.coll.objects)
    T.top(f, PINK, hem_z=0.945, sleeve=1.0, ease=0.028, collar="none", neck=0.052, drape=0.25, sleeve_loose=0.018,
          cuff_color=ROSE, hem_band=ROSE, name="jacket", placket=False, stitch=(232, 140, 166))
    obs = [o for o in f.coll.objects if o not in before]
    body = next(o for o in obs if o.name.endswith("jacket_body"))
    # 胴と襟と裾リブだけを開ける (袖は切らない)
    cut = [o for o in obs if o.get("part") in ("body", "collar", "hem")]
    edges = P.open_front(f, cut, 0.040)
    zipper(f, edges)
    return body


# {
#   "責務": {"zipper": "開いた前端にファスナーの帯を付ける"},
#   "処理": ["左右の縁に沿う濃い桃色の帯と、内側の白い歯の帯を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "edges": "左右の向きごとの縁の点列"},
#   "戻り値": []
# }
def zipper(f, edges):
    for s, pts in edges.items():
        if len(pts) < 4:
            continue
        shift = lambda dx: [p + Vector((s * dx, 0.0006, 0)) for p in pts]
        P.strip(f, "zip_tape", shift(0.0), shift(0.007), f.mat(ROSE))
        P.strip(f, "zip_teeth", shift(-0.0025), shift(0.0), f.mat((236, 236, 244), gloss=0.7), part="other")


# {
#   "責務": {"collar_edge": "折り返した襟の縁から内側への距離を返す"},
#   "処理": ["首の軸からの距離で外周を決め、前は開き口に合わせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "p": "点"},
#   "戻り値": {"distance": "内側が正の距離 (m)"}
# }
def collar_edge(f, p):
    front = max(p.y - f.neck_y, 0.0)
    outer = 0.078 - math.hypot(p.x, (p.y - f.neck_y) * (0.62 if front else 1.55))
    gap = abs(p.x) - 0.040 if p.y > f.neck_y else 1.0
    return min(outer, p.z - f.z(1.31), gap)


# {
#   "責務": {"lapel": "ジャージの折り返した襟を付ける"},
#   "処理": ["上着の面を写して襟の形に切り抜き、縁を濃い桃色の面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "上着の身頃"},
#   "戻り値": []
# }
def lapel(f, body):
    inside = lambda p: collar_edge(f, p)
    bands = ((0.0, 0.005, f.mat(ROSE)), (0.005, 1.0, f.mat(PINK)))
    P.shell_patch(f, "jcollar", [body], inside, 0.0012, bands)


# {
#   "責務": {"pleats": "膝丈の紺プリーツスカートを作る"},
#   "処理": ["ひだの深いスカートを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def pleats(f):
    T.skirt(f, NAVY, length=0.49, waist_z=1.05, flare=0.075, pleats=20)
    P.cover_under(f)
    P.tuck_in(f, "shirt")


# {
#   "責務": {"build": "桃色ジャージの組を組み立てる"},
#   "処理": ["Tシャツ", "上着と襟", "スカート", "靴下と靴"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    tshirt(f)
    lapel(f, jersey(f))
    pleats(f)
    P.loose_socks(f, color=(246, 247, 252), top_z=0.34)
    T.shoes(f, color=(250, 248, 250), sole_color=(232, 214, 222), style="sneaker", accent=PINK, sole_h=0.026)
    P.thin_lines(f)
