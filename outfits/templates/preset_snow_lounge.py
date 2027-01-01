# ===== このファイルの地図 =====
# 作る物: フリルの上衣、紺灰色の短パン、ルーズソックス、室内靴、白いパーカーとぽんぽん、帽子、雪豹の耳
# 呼ばれる順:
#   build
#     camisole → shorts → legwear → parka → pom_cord → nightcap → (耳、重なりの調整)
# 関数の役割:
#   camisole … 肩ひもの上衣
#   parka    … 前開きのパーカー
#   pom_cord … パーカーの前端から下がるぽんぽん
#   shorts   … 短パン
#   nightcap … 垂れる帽子
#   legwear  … 靴下、靴、飾り帯
# P は _preset_parts、O は _outing_parts、F は _five_parts (同じフォルダの共通部品)

# 参考画像プリセット: 白い大きめのパーカーとポンポン、胸元を閉じたフリルの上衣、紺灰色の短パン、雪豹の耳と帽子。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _outing_parts as O
import _five_parts as F

NAME = "雪豹パーカーの部屋着"
ORDER = 323
WHITE, CREAM, RIB, NAVY = (250, 251, 255), (222, 224, 238), (206, 210, 230), (108, 112, 126)
SPOT, POM, DARK = (128, 136, 168), (130, 136, 170), (52, 50, 66)
INNER_LOOK = ("cotton", CREAM, (192, 194, 218))
NAVY_LOOK = ("cotton", NAVY, (78, 82, 116))


# ===== 中の上衣 =====
# {
#   "責務": {"camisole": "胸元を閉じた肩ひも付きの上衣と裾のフリルを作る"},
#   "処理": ["胸元を閉じた身頃と縁のフリル", "肩ひも", "ウエストから広がる裾とフリル"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def camisole(f):
    # 身頃、胸元のフリル、肩ひも
    edge = F.camisole_bodice(f, CREAM, "cami", hem_z=1.040)
    F.neckline_frill(f, "camifrill", edge, INNER_LOOK)
    F.shoulder_straps(f, CREAM, width=0.011)
    # ウエストから広がる短い裾と、そのフリル
    bell = P.skirt_bell(f, 1.060, 0.915, 0.168, 0.145, power=0.8)
    rows = P.skirt_tier(f, "cami_peplum", bell, (0.0, 1.0), P.cloth(f, "cotton", CREAM), INNER_LOOK[2],
                        wave=(20, 0.007))
    P.ring_frill(f, "cami_hemfrill", [p + Vector((0, 0, 0.004)) for p in rows[-1]], bell(1.0)[1], 0.022,
                 INNER_LOOK, 30)


# ===== パーカーとぽんぽん =====
# {
#   "責務": {"parka": "前を開けた大きめの白いパーカーを作る"},
#   "処理": ["ゆったりした身頃と袖とフードを作る", "前を開けて縁を通す", "裾の左右からぽんぽんを下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def parka(f):
    # 作る前の一覧を控え、増えた部品のうち胴・襟・裾だけを前開きにする
    before = set(f.coll.objects)
    T.top(f, WHITE, hem_z=0.820, sleeve=1.0, ease=0.042, collar="hood", neck=0.060, drape=0.1, sleeve_loose=0.030,
          cuff_color=RIB, hem_band=RIB, name="parka", placket=False, stitch=(206, 208, 230))
    cut = [o for o in f.coll.objects if o not in before and o.get("part") in ("body", "collar", "hem")]
    edges = O.open_front(f, cut, 0.066)
    # 開いた前端にリブの帯を通し、そこからぽんぽんを下げる
    for s, pts in edges.items():
        if len(pts) > 3:
            P.trim(f, "parka_front_%d" % (s + 1), pts, 0.0042, RIB, "torso", part="collar")
            pom_cord(f, s, pts)


# {
#   "責務": {"pom_cord": "パーカーの前端から下がるひもとぽんぽんを作る"},
#   "処理": ["前端の下寄りからひもを垂らす", "先に毛玉を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き", "pts": "前端の点列 (下から上)"},
#   "戻り値": []
# }
def pom_cord(f, s, pts):
    # 前端の下から 4 分の 1 の点を付け根にする
    start = pts[len(pts) // 4]
    # 少し外と前へ流れながら下がるひもと、先の毛玉。どちらもスカートの重みで動かす
    cord = [start + Vector((s * 0.004 * t, 0.006 + 0.006 * t, -0.085 * t)) for t in (i / 8 for i in range(9))]
    f.tube("pomcord", cord, 0.0022, f.mat(RIB), f.skirt_weights, part="other", hang=True)
    P.C.pom(f, "hempom", cord[-1] + Vector((0, 0, -0.022)), 0.026, (232, 234, 248), f.skirt_weights)


# ===== 短パン =====
# {
#   "責務": {"shorts": "裾にフリルのある紺灰色の短パンを作る"},
#   "処理": ["両脚が分かれた短パンを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def shorts(f):
    F.split_shorts(f, NAVY, hem_z=0.775, frill=NAVY_LOOK)


# ===== 帽子 =====
# {
#   "責務": {"nightcap": "後ろ頭にかぶる、先が垂れてぽんぽんの付いた帽子を作る"},
#   "処理": ["頭の後ろ上に輪を置く", "先を横へ垂らす", "かぶり口の縁とぽんぽんを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def nightcap(f):
    # 頭の中心を取る
    c = T.head_frame(f)[0]
    # path は帽子の中心線 (後ろ上から横へ垂れる)、radii は各位置の太さ
    path = [Vector(v) for v in ((0.0, -0.030, 0.062), (0.0, -0.052, 0.104), (0.040, -0.085, 0.122),
                                (0.105, -0.105, 0.098), (0.160, -0.100, 0.030), (0.188, -0.085, -0.055))]
    radii = (0.108, 0.098, 0.072, 0.048, 0.028, 0.010)
    rows = []
    # 各位置で、中心線の向き d に直角な 2 軸 u, v を作って円を置く。u は前の段の向きを引き継ぎ、ねじれを防ぐ
    for k, (p, r) in enumerate(zip(path, radii)):
        d = (path[min(k + 1, 5)] - path[max(k - 1, 0)]).normalized()
        u = d.orthogonal().normalized() if k == 0 else (u - d * u.dot(d)).normalized()
        v = d.cross(u)
        rows.append([c + p + (u * math.cos(a) + v * math.sin(a)) * r for a in (2 * math.pi * i / 36
            for i in range(36))])
    # 輪をつないで布にし、かぶり口の縁と先のぽんぽんを付ける。全部頭の骨に付ける
    f.grid("nightcap", rows, P.cloth(f, "cotton", WHITE), lambda p: T.HEADW, 0.0007, part="hat")
    f.tube("nightcap_brim", rows[0], 0.008, f.mat(RIB), lambda p: T.HEADW, closed=True, part="hat")
    P.C.pom(f, "nightcap_pom", c + path[-1] + Vector((0.004, 0, -0.022)), 0.028, POM, lambda p: T.HEADW)


# ===== 脚まわり =====
# {
#   "責務": {"legwear": "白いルーズソックスと室内靴、太ももの飾り帯を作る"},
#   "処理": ["靴下", "靴", "付け外しできる帯"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear(f):
    # 靴下 → 靴 → 太ももの飾り帯
    O.loose_socks(f, color=(250, 250, 255), top_z=0.30)
    T.shoes(f, color=WHITE, sole_color=(196, 200, 224), style="loafer", accent=NAVY, sole_h=0.018)
    F.legband_decor(f, DARK, z=0.722, size=0.009, side="left", cross=True)


# ===== 組み立て =====
# {
#   "責務": {"build": "雪豹パーカーの部屋着を組み立てる"},
#   "処理": ["上衣", "短パン", "脚まわり", "パーカー", "帽子と耳", "重なりの順を整える"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 中の服と脚 → パーカー → 帽子と耳
    camisole(f)
    shorts(f)
    legwear(f)
    parka(f)
    nightcap(f)
    F.ear_cover(f, WHITE, (214, 216, 232), SPOT)
    # 上衣と肩ひもをパーカーの内側へ押し込み、最後に陰を焼き込む
    under = [o for o in f.coll.objects if o.name.startswith((f.prefix + "_cami", f.prefix + "_strap"))]
    F.press_under(f, under, [o for o in P.objs(f, "body") if o.name.startswith(f.prefix + "_parka")])
    P.finish(f)
