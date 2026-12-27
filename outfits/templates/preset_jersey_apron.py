# 参考画像プリセット: 水色のジャージ上着、白いフリルエプロン、水色と白の段スカート、青いリボン、猫耳付きヘッドドレス。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F

NAME = "水色ジャージのエプロン"
ORDER = 322
WHITE, SKY, DEEP, BLUE = (251, 251, 254), (174, 212, 246), (138, 182, 232), (110, 128, 206)
PINK, DARK = (240, 120, 160), (58, 54, 68)
WHITE_LOOK = ("cotton", WHITE, (204, 208, 232))


# {
#   "責務": {"jersey": "立ち襟でリブ袖の水色ジャージ上着と前のファスナーを作る"},
#   "処理": ["立ち襟の上着を作る", "袖口に白い二本線を入れる", "中央にファスナーとハートの引き手を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def jersey(f):
    T.top(f, SKY, hem_z=1.025, sleeve=1.0, ease=0.020, collar="stand", neck=0.040, drape=0.5, sleeve_loose=0.018,
          cuff_color=DEEP, collar_color=DEEP, name="jersey", placket=False, stitch=(150, 188, 232))
    for s in (1, -1):
        ring, out = P.sleeve_end(f, s)
        for back in (0.010, 0.019):
            pts = [p + d * 0.0022 - Vector((s * back, 0, 0)) for p, d in zip(ring, out)]
            f.tube("cuffline", pts, 0.0018, f.mat(WHITE), "arm", closed=True, part="cuff_" + ("R" if s > 0 else "L"))
    body = P.objs(f, "body")
    lay = T.layer(f, body)
    zipper = [lay(Vector((0.0, 0.3, f.z(1.385 - 0.34 * k / 40))), 0.0016) for k in range(41)]
    P.trim(f, "zipper", zipper, 0.0022, WHITE, "torso", part="trim", gloss=0.6)
    F.heart(f, "zipheart", zipper[2] + Vector((0, 0.006, -0.008)), (0, 1, 0.1), 0.010, (226, 232, 248), "torso")


# {
#   "責務": {"skirt": "水色に白い二本線の段スカートと2重の白フリルを作る"},
#   "処理": ["内側の白い段を垂らす", "水色の段とフリルを張る", "裾の線を入れる", "両脇に編み上げと青いリボンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def skirt(f):
    bell = P.skirt_bell(f, 1.050, 0.752, 0.230, 0.188, power=0.75)
    ring, outs = bell(0.93)
    P.ring_frill(f, "underfrill", ring, outs, 0.034, WHITE_LOOK, 34, spread=0.45)
    rows = F.tiered_skirt(f, bell, SKY, DEEP, WHITE_LOOK, split=0.62, width=0.026)
    F.skirt_stripes(f, rows, WHITE)
    for s in (1, -1):
        F.surface_lacing(f, P.objs(f, "skirt", "hem"), s * 0.168, (1.000, 0.968, 0.936, 0.904), 0.014, BLUE,
                         f.skirt_weights)
        F.ribbon_decor(f, s * 0.168, 0.892, 0.036, BLUE, tail=1.5)


# {
#   "責務": {"apron": "白い腰帯、フリルのエプロン、肩のフリル付きひも、背中の結びを作る"},
#   "処理": ["腰帯と青い編み上げ", "前のエプロン", "肩ひもを背中の帯までつなぐ", "胸元の青いリボンと名札", "背中の大きな蝶結び"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def apron(f):
    F.high_waist(f, "apron_band", 1.030, 1.095, WHITE, WHITE_LOOK[2])
    F.surface_lacing(f, P.objs(f, "sash"), 0.0, (1.090, 1.064, 1.038), 0.022, BLUE, gap=0.0028)
    F.front_apron(f, "apron_front", 1.040, 0.850, (54, 46), WHITE_LOOK, width=0.030)
    F.shoulder_straps(f, WHITE, width=0.022, look=WHITE_LOOK, frill=0.040, z0=1.090)
    F.ribbon_decor(f, 0.072, 1.270, 0.024, BLUE, side="both", tail=1.2)
    f.decor.append({"type": "heart", "x": 0.052, "z": 1.215, "size": 0.015, "color": PINK})
    F.back_tie(f, "apron_backbow", 1.062, 0.070, 0.20, WHITE)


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
#   "処理": ["上着", "スカート", "エプロン", "脚と頭", "陰の焼き込み"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    jersey(f)
    skirt(f)
    apron(f)
    legwear_head(f)
    P.finish(f)
