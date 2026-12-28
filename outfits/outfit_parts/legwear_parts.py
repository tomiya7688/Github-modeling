# 部品一覧への登録: 靴下・タイツ/ストッキング (legwear.py) と履き物 (footwear.py)。
import footwear
import legwear
from _oe_common import *

WHITE, BLACK, PINK = (250, 248, 253), (48, 42, 54), (238, 132, 172)

CUFF = ("口ゴム (0なし 1帯 2折返し 3二本線 4幅広)", 1, 0, 4)
PATTERN = ("柄 (0無地 1横しま 2縦しま 3水玉 4アーガイル 5ハート)", 0, 0, 5)


# {
#   "責務": {"sock_params": "靴下の調整値の定義を作る"},
#   "処理": ["丈と飾りの既定値を入れる"],
#   "引数": {"top": "丈の既定", "cuff": "口ゴムの既定", "frill": "フリルの既定", "ribbon": "リボンの既定", "loose": "たるみの既定 mm"},
#   "戻り値": {"params": "調整値の定義"}
# }
def sock_params(top, cuff=1, frill=0, ribbon=0, loose=0):
    return {"top": ("丈 (はき口の高さ m, 0.99以上は腰まで)", top, 0.0, 1.04),
            "cuff": (CUFF[0], cuff, 0, 4), "pattern": PATTERN,
            "density": ("濃さ %", 100, 10, 100), "loose": ("たるみ mm", loose, 0, 16),
            "frill": ("フリル (0/1)", frill, 0, 1), "ribbon": ("リボン (0/1)", ribbon, 0, 1)}


# {
#   "責務": {"build_sock": "調整値を読んで靴下やタイツを作る"},
#   "処理": ["指定をまとめて legwear.socks を呼ぶ"],
#   "引数": {"c": "部品の情報", "net": "一周の網目の数 (0 で網なし)"},
#   "戻り値": []
# }
def build_sock(c, net=0):
    spec = {"color": c.color, "color2": c.color2, "cuff": int(round(c.p["cuff"])),
            "pattern": int(round(c.p["pattern"])), "density": c.p["density"] / 100, "net": net,
            "loose": c.p["loose"] / 1000, "frill": c.p["frill"] >= 0.5, "ribbon": c.p["ribbon"] >= 0.5}
    legwear.socks(c.f, c.p["top"], spec)


# {
#   "責務": {"sock_part": "靴下の部品の定義を作る"},
#   "処理": ["part にまとめる"],
#   "引数": {"key": "キー", "name": "表示名", "category": "分類", "params": "調整値", "color": "色", "color2": "口や柄の色", "net": "網目の数"},
#   "戻り値": {"part": "定義"}
# }
def sock_part(key, name, category, params, color=WHITE, color2=PINK, net=0):
    return part(key, name, category, lambda c: build_sock(c, net), params=params, color=color, color2=color2)


# {
#   "責務": {"shoe_part": "履き物の部品の定義を作る"},
#   "処理": ["底の厚さ・大きさ・筒の高さの調整値を付ける"],
#   "引数": {"key": "キー", "name": "表示名", "style": "footwear の種類", "color": "甲の色", "color2": "底の色", "sole": "底の厚さ cm", "top": "筒の高さ m (ブーツ)"},
#   "戻り値": {"part": "定義"}
# }
def shoe_part(key, name, style, color, color2, sole=1.5, top=None):
    params = {"sole": ("底の厚さ cm", sole, 0.3, 12.0), "size": ("大きさ %", 100, 100, 140)}
    if top:
        params["top"] = ("筒の高さ m", top, 0.16, 0.56)

    # {
    #   "責務": {"build": "調整値を読んで履き物を作る"},
    #   "処理": ["縁の色を決めて footwear を呼ぶ"],
    #   "引数": {"c": "部品の情報"},
    #   "戻り値": []
    # }
    def build(c):
        trim = legwear.T.shade_of(c.color, 0.8) if sum(c.color) > 300 else legwear.T.light_of(c.color, 0.6)
        if style in ("sneaker", "slipper", "zori", "lacing_boot"):
            trim = c.color2
        footwear.footwear(c.f, style, c.color, c.color2, trim, c.p["sole"] / 100, c.p["size"] / 100, c.p.get("top", 0.3))

    return part(key, name, "靴", build, params=params, color=color, color2=color2)


PARTS = [
    sock_part("lw_ankle", "靴下: くるぶし丈", "靴下", sock_params(0.19)),
    sock_part("lw_crew", "靴下: クルー", "靴下", sock_params(0.30, cuff=3)),
    sock_part("lw_high", "靴下: ハイソックス", "靴下", sock_params(0.50, cuff=2), color=(60, 66, 100)),
    sock_part("lw_knee", "靴下: ニーソ", "靴下", sock_params(0.70), color=BLACK, color2=(92, 80, 104)),
    sock_part("lw_loose", "靴下: ルーズソックス", "靴下", sock_params(0.42, cuff=0, loose=9)),
    sock_part("lw_frill", "靴下: フリル付き", "靴下", sock_params(0.27, cuff=0, frill=1), color2=WHITE),
    sock_part("lw_ribbon", "靴下: リボン付き", "靴下", sock_params(0.68, cuff=1, ribbon=1)),
    sock_part("lw_tights", "タイツ: 無地", "タイツ・ストッキング", dict(sock_params(1.03, cuff=0), density=("濃さ %", 92, 10, 100)),
              color=(52, 46, 62)),
    sock_part("lw_tights_sheer", "タイツ: 薄手 (透ける)", "タイツ・ストッキング",
              dict(sock_params(1.03, cuff=0), density=("濃さ %", 40, 10, 100)), color=(96, 62, 58)),
    sock_part("lw_tights_thick", "タイツ: 厚手", "タイツ・ストッキング", sock_params(1.03, cuff=0), color=(70, 62, 74)),
    sock_part("lw_tights_pattern", "タイツ: 柄", "タイツ・ストッキング",
              dict(sock_params(1.03, cuff=0), pattern=(PATTERN[0], 3, 0, 5)), color=(56, 48, 68), color2=(232, 224, 240)),
    sock_part("lw_tights_net", "タイツ: 網", "タイツ・ストッキング", sock_params(1.03, cuff=0), color=(40, 34, 46), net=22),
    sock_part("lw_stockings", "ストッキング (太もも丈)", "タイツ・ストッキング",
              dict(sock_params(0.76, cuff=4), density=("濃さ %", 35, 10, 100)), color=(100, 66, 62), color2=(60, 44, 52)),
    shoe_part("ft_loafer", "ローファー", "loafer", (104, 62, 62), (62, 42, 44)),
    shoe_part("ft_strap", "ストラップシューズ", "strap", (62, 46, 60), (44, 34, 44)),
    shoe_part("ft_platform", "厚底ストラップシューズ", "strap", (244, 168, 198), (250, 246, 250), sole=4.0),
    shoe_part("ft_boot_short", "ブーツ: 短", "boot", (108, 68, 62), (58, 40, 42), top=0.24),
    shoe_part("ft_boot_long", "ブーツ: 長", "boot", (54, 46, 58), (36, 30, 38), top=0.52),
    shoe_part("ft_boot_lace", "ブーツ: 編み上げ", "lacing_boot", (112, 72, 66), (236, 220, 188), top=0.36),
    shoe_part("ft_sneaker", "スニーカー (厚み指定)", "sneaker", (246, 244, 250), (236, 140, 172), sole=2.0),
    shoe_part("ft_pumps", "パンプス", "pumps", (172, 44, 72), (90, 28, 46), sole=0.6),
    shoe_part("ft_zori", "草履", "zori", (206, 70, 96), (222, 200, 160)),
    shoe_part("ft_geta", "下駄 (台と歯)", "geta", (206, 70, 96), (190, 142, 96)),
    shoe_part("ft_slipper", "スリッパ", "slipper", (168, 200, 236), (250, 246, 240)),
]
