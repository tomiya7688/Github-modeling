# 部品一覧への登録: 靴下・タイツ/ストッキング (legwear.py) と履き物 (footwear.py)。
# 部品の名前・分類・色・調整の範囲は、隣の _legwear_parts.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  靴下とタイツ    build_sock  … 調整値をまとめて legwear.socks を呼ぶ
#  履き物          build_shoe  … 縁の色を決めて footwear.footwear を呼ぶ
#  部品一覧        SOCKS / SHOES (一覧表の「作り」の対応) → BUILDERS と PARTS
# 読む順: この上から。形そのものは legwear.py と footwear.py にある。
import footwear
import legwear
from _oe_common import *


# ===== 靴下とタイツ =====
# {
#   "責務": {"build_sock": "調整値を読んで靴下やタイツを作る"},
#   "処理": ["指定をまとめて legwear.socks を呼ぶ"],
#   "引数": {"c": "部品の情報", "net": "一周の網目の数 (0 で網なし)"},
#   "戻り値": []
# }
def build_sock(c, net=0):
    # 調整の値を legwear の指定の形にする (濃さは % → 割合、たるみは mm → m、0/1 は真偽)
    spec = {"color": c.color, "color2": c.color2, "cuff": int(round(c.p["cuff"])),
            "pattern": int(round(c.p["pattern"])), "density": c.p["density"] / 100, "net": net,
            "loose": c.p["loose"] / 1000, "frill": c.p["frill"] >= 0.5, "ribbon": c.p["ribbon"] >= 0.5}
    # 丈 (はき口の高さ) を渡して左右を作る
    legwear.socks(c.f, c.p["top"], spec)


# ===== 履き物 =====
# {
#   "責務": {"build_shoe": "調整値を読んで履き物を作る"},
#   "処理": ["縁の色を決めて footwear を呼ぶ"],
#   "引数": {"c": "部品の情報", "style": "footwear の種類"},
#   "戻り値": []
# }
def build_shoe(c, style):
    # 縁の色: 明るい甲 (RGB の合計が 300 超) は暗く、暗い甲は明るくして見えるようにする
    trim = legwear.T.shade_of(c.color, 0.8) if sum(c.color) > 300 else legwear.T.light_of(c.color, 0.6)
    # これらの種類は、縁やひもにも色2を使う
    if style in ("sneaker", "slipper", "zori", "lacing_boot"):
        trim = c.color2
    # 底の厚さは cm → m、大きさは % → 倍率。筒の高さはブーツ以外は調整が無いので 0.3
    footwear.footwear(c.f, style, c.color, c.color2, trim, c.p["sole"] / 100, c.p["size"] / 100, c.p.get("top", 0.3))


# ===== 部品一覧 =====
# 靴下とタイツ: 一覧表の「作り」→ (部品を区別するキー, 網目の数)。網目 0 は網なし
SOCKS = {
    "くるぶし丈": ("lw_ankle", 0),
    "クルー": ("lw_crew", 0),
    "ハイソックス": ("lw_high", 0),
    "ニーソ": ("lw_knee", 0),
    "ルーズソックス": ("lw_loose", 0),
    "フリル付き靴下": ("lw_frill", 0),
    "リボン付き靴下": ("lw_ribbon", 0),
    "無地タイツ": ("lw_tights", 0),
    "薄手タイツ": ("lw_tights_sheer", 0),
    "厚手タイツ": ("lw_tights_thick", 0),
    "柄タイツ": ("lw_tights_pattern", 0),
    "網タイツ": ("lw_tights_net", 22),
    "ストッキング": ("lw_stockings", 0),
}
# 履き物: 一覧表の「作り」→ (部品を区別するキー, footwear の種類)
SHOES = {
    "ローファー": ("ft_loafer", "loafer"),
    "ストラップシューズ": ("ft_strap", "strap"),
    "厚底ストラップ": ("ft_platform", "strap"),
    "短いブーツ": ("ft_boot_short", "boot"),
    "長いブーツ": ("ft_boot_long", "boot"),
    "編み上げブーツ": ("ft_boot_lace", "lacing_boot"),
    "スニーカー": ("ft_sneaker", "sneaker"),
    "パンプス": ("ft_pumps", "pumps"),
    "草履": ("ft_zori", "zori"),
    "下駄": ("ft_geta", "geta"),
    "スリッパ": ("ft_slipper", "slipper"),
}
# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {}
for kind, (key, net) in SOCKS.items():
    # net=net は、繰り返しの中のその回の値を関数に固定するため
    BUILDERS[kind] = (key, lambda c, net=net: build_sock(c, net))
for kind, (key, style) in SHOES.items():
    BUILDERS[kind] = (key, lambda c, style=style: build_shoe(c, style))

# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {
    # 靴下とタイツ
    "丈": "top", "口ゴム": "cuff", "柄": "pattern", "濃さ": "density", "たるみ": "loose", "フリル": "frill",
    "リボン": "ribbon",
    # 履き物
    "底の厚さ": "sole", "大きさ": "size", "筒の高さ": "top",
}

PARTS = parts_from_settings("legwear_parts", BUILDERS, PARAM_KEYS)
