# 任意の縁 (裾・袖口・襟ぐり・身頃の下端・靴下の口) に沿って付けるフリル、レース、縁取り。
import outfit_shape as S
from _oe_common import *

GROUPS = ("skirt", "body", "sleeve", "socks", "pants", "apron", "collar")
GROUP_LABEL = "縁の場所 (0=スカート 1=身頃 2=袖 3=靴下 4=ズボン 5=エプロン 6=襟)"


# {
#   "責務": {"edge_trim": "指定の縁に沿って飾りを付ける"},
#   "処理": ["衣装本体の縁の列を取る", "縁ごとに飾りを作る"],
#   "引数": {"c": "部品の情報", "kind": "frill / lace / pipe"},
#   "戻り値": [],
#   "エラー": {"ValueError": "指定の場所に縁が無い"}
# }
def edge_trim(c, kind):
    group = GROUPS[int(round(c.p["group"]))]
    paths = S.edge_paths(c.base, group, "top" if c.p["end"] >= 0.5 else "bottom")
    if not paths:
        raise ValueError("その場所の布がありません: %s" % group)
    for i, path in enumerate(paths):
        edge_piece(c, kind, group, "trim_%s%d" % (kind, i), path)


# {
#   "責務": {"edge_piece": "縁の列1本に飾りと芯の管を作る"},
#   "処理": ["少し外へ浮かせる", "フリルかレースを布の続きの向きに出す", "付け根に管を通す"],
#   "引数": {"c": "部品の情報", "kind": "frill / lace / pipe", "group": "縁の分類", "name": "名前", "path": "(点, 布の向き, 外向き, 閉じているか)"},
#   "戻り値": []
# }
def edge_piece(c, kind, group, name, path):
    pts, down, radial, closed = path
    pts = [p + r * (c.p["lift"] / 1000) for p, r in zip(pts, radial)]
    hang = group == "skirt"
    weights = c.f.skirt_weights if hang else (lambda p: c.f.weights_at(p, "all"))
    m = c.f.mat(c.color)
    if kind != "pipe":
        length = sum((b - a).length for a, b in zip(pts, pts[1:]))
        c.f.frill(name, pts, [d + r * 0.25 for d, r in zip(down, radial)], radial, c.p["width"] / 100, m, weights,
                  closed=closed, pleats=max(6, int(length * 10 * c.p["pleats"])), hang=hang,
                  lace=c.color if kind == "lace" else None)
    c.f.tube(name + "_edge", pts + pts[:1] if closed else pts, c.p["thick"] / 1000, m, weights, part="trim",
             hang=hang, line=0.0003)


BASE = {"group": (GROUP_LABEL, 0, 0, 6), "end": ("端 (0=下・手首側 1=上)", 0, 0, 1), "thick": ("縁の太さ mm", 0.6, 0.1, 8.0),
        "lift": ("浮き mm", 1.0, 0.0, 10.0)}
FRILL = dict(BASE, width=("幅 cm", 2.4, 0.5, 8.0), pleats=("ひだ /10cm", 6.0, 2.0, 14.0))

PARTS = [
    part("edge_frill", "縁のフリル", "フリル・レース", lambda c: edge_trim(c, "frill"), "edge", FRILL, color=(250, 248, 253)),
    part("edge_lace", "縁のレース", "フリル・レース", lambda c: edge_trim(c, "lace"), "edge", FRILL, color=(250, 248, 253)),
    part("edge_pipe", "縁取り (パイピング)", "フリル・レース", lambda c: edge_trim(c, "pipe"), "edge", BASE, color=(52, 46, 60)),
]
