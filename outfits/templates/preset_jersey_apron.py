# 参考画像プリセット: 水色のジャージ上着、白いフリルエプロン、水色と白の段スカート、青いリボン、猫耳付きヘッドドレス。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F
import _jersey_parts as J

NAME = "水色ジャージのエプロン"
ORDER = 322
WHITE, SKY, DEEP, BLUE = (251, 251, 254), (174, 212, 246), (138, 182, 232), (110, 128, 206)
PINK, DARK = (240, 120, 160), (58, 54, 68)
PANEL = (124, 166, 228)
WHITE_LOOK = ("cotton", WHITE, (204, 208, 232))


# {
#   "責務": {"jersey": "立ち襟でリブ袖の水色ジャージ上着を作る"},
#   "処理": ["立ち襟の上着を作る", "胸の谷を先に渡す", "袖口に白い二本線を入れる", "前のファスナーを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def jersey(f):
    T.top(f, SKY, hem_z=1.035, sleeve=1.0, ease=0.020, collar="stand", neck=0.040, drape=0.5, sleeve_loose=0.018,
          cuff_color=DEEP, collar_color=DEEP, name="jersey", placket=False, stitch=(150, 188, 232))
    # 上に重ねる紐が後の胸渡しで沈まないように、先に身頃を張っておく
    F.settle_chest(f)
    J.cuff_lines(f, WHITE)
    zipper(f)


# {
#   "責務": {"zipper": "中央のファスナーとハート形の引き手を作る"},
#   "処理": ["身頃の表面に細い帯を通す", "襟元にハートの輪を下げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def zipper(f):
    lay = T.layer(f, P.objs(f, "body"))
    line = [lay(Vector((0.0, 0.3, f.z(1.385 - 0.34 * k / 40))), 0.0018) for k in range(41)]
    P.trim(f, "zipper", line, 0.0022, WHITE, "torso", part="trim", gloss=0.6)
    put = P.place(line[1] + Vector((0, 0.008, -0.012)), (0, 1, 0.1))
    ring = []
    for i in range(32):
        a = 2 * math.pi * i / 32
        y = (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) / 16
        ring.append(put(0.015 * math.sin(a) ** 3, 0.015 * y, 0))
    f.tube("zipheart", ring, 0.0026, f.mat((238, 242, 252), gloss=0.9), "torso", closed=True)


# {
#   "責務": {"skirt": "水色に白い二本線の段スカートと2重の白フリルを作る"},
#   "処理": ["内側の白い段を垂らす", "水色の段とフリルを張る", "裾の線を入れる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    # 上端は腰帯の下端のすぐ内側に置く (高いと腰帯の下で広がって帯が箱形に浮く)
    bell = P.skirt_bell(f, 1.036, 0.752, 0.230, 0.188, power=0.75)
    ring, outs = bell(0.93)
    P.ring_frill(f, "underfrill", ring, outs, 0.034, WHITE_LOOK, 34, spread=0.45)
    rows = F.tiered_skirt(f, bell, SKY, DEEP, WHITE_LOOK, split=0.62, width=0.026)
    F.skirt_stripes(f, rows, WHITE)


# {
#   "責務": {"skirt_sides": "スカートの両脇に当て布、編み上げ、大きな青いリボンを付ける"},
#   "処理": ["左右ごとに当て布を敷く", "編み上げを通す", "下端にリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt_sides(f):
    tree = P.W.surface_tree(P.objs(f, "skirt", "hem"))
    for s in (1, -1):
        J.side_panel(f, tree, s, 66, 1.025, 0.895, PANEL, WHITE)
        J.side_lacing(f, tree, s, 66, (1.012, 0.980, 0.948, 0.916), BLUE)
        J.side_ribbon(f, tree, s, 68, 0.900, 0.042, BLUE)


# {
#   "責務": {"apron": "白い腰帯、フリルのエプロン、肩ひも、背中の結びを作る"},
#   "処理": ["腰帯と編み上げ", "前のエプロン", "肩ひもと胸の飾り", "背中の大きな蝶結び", "紐で下げる飾り"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron(f):
    F.high_waist(f, "apron_band", 1.030, 1.095, WHITE, WHITE_LOOK[2])
    J.waist_lacing(f, BLUE, WHITE_LOOK[2])
    F.front_apron(f, "apron_front", 1.032, 0.850, (54, 46), WHITE_LOOK, width=0.036)
    # スカートのひだがエプロンから突き出ないように内側へ収める
    F.press_under(f, P.objs(f, "skirt", "hem"), [f.coll.objects[f.prefix + "_apron_front"]])
    chest(f)
    F.back_tie(f, "apron_backbow", 1.062, 0.070, 0.20, WHITE)
    J.pet_toy(f, -0.066, 1.092, 1.030)


# {
#   "責務": {"chest": "前後につながるフリル付き肩ひもと、胸のリボンと名札を作る"},
#   "処理": ["左右の肩ひもとフリル", "ひもの上に青いリボン", "左胸 (着る人の側) に名札"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def chest(f):
    for s in (1, -1):
        rows = J.apron_strap(f, s, 0.024, 1.086, WHITE_LOOK)
        J.apron_strap_frill(f, s, rows, 0.036, WHITE_LOOK)
        J.strap_ribbon(f, rows, 1.282, 0.026, BLUE)
        if s < 0:
            J.name_badge(f, rows, 1.228, 0.018, PINK)


# {
#   "責務": {"legwear_head": "白い靴下と青い靴、太ももの飾り帯、猫耳付きヘッドドレスを作る"},
#   "処理": ["靴下と靴", "付け外しできる帯", "ヘッドドレスと耳"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def legwear_head(f):
    T.socks(f, WHITE, top_z=0.50, band=(214, 222, 246))
    P.weld_socks(f)
    T.shoes(f, color=DEEP, sole_color=(96, 118, 180), style="strap", accent=WHITE, gloss=0.5)
    F.legband_decor(f, DARK, z=0.700, size=0.014, side="left")
    F.cat_ears(f, (240, 244, 252), (246, 186, 204))
    P.headdress(f, WHITE_LOOK, WHITE, BLUE)


# {
#   "責務": {"build": "水色ジャージのエプロン服を組み立てる"},
#   "処理": ["上着", "スカート", "エプロン", "スカートの脇飾り", "脚と頭", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    jersey(f)
    skirt(f)
    apron(f)
    skirt_sides(f)
    legwear_head(f)
    P.finish(f)
