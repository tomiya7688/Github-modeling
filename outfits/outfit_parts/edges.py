# 任意の縁 (裾・袖口・襟ぐり・身頃の下端・靴下の口) に沿って付けるフリル、レース、縁取り。
# 部品の名前・分類・色・調整の範囲は、隣の _edges.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  縁の分類        GROUPS      … 調整「縁の場所」の番号の並び
#  縁に付ける処理  edge_trim   … 指定の場所の縁を全部取り出す
#                  edge_piece  … 縁1本に飾りと芯の管を作る
#  部品一覧        BUILDERS (一覧表の「作り」→ 作る処理) と PARTS
# 読む順: edge_trim → edge_piece。縁の列を取り出す処理は outfit_shape.py の edge_paths。
import outfit_shape as S
from _oe_common import *

# ===== 縁の分類 =====
# 並び順が調整の番号になる (_edges.json の「縁の場所」の説明と合わせる)
GROUPS = ("skirt", "body", "sleeve", "socks", "pants", "apron", "collar")


# ===== 縁に付ける処理 =====
# {
#   "責務": {"edge_trim": "指定の縁に沿って飾りを付ける"},
#   "処理": ["衣装本体の縁の列を取る", "縁ごとに飾りを作る"],
#   "引数": {"c": "部品の情報", "kind": "frill / lace / pipe"},
#   "戻り値": [],
#   "エラー": {"ValueError": "指定の場所に縁が無い"}
# }
def edge_trim(c, kind):
    # 番号を分類の名前にする
    group = GROUPS[int(round(c.p["group"]))]
    # 衣装本体から、その分類の布の上端か下端の列を取る
    paths = S.edge_paths(c.base, group, "top" if c.p["end"] >= 0.5 else "bottom")
    # 該当する布が無ければ知らせる
    if not paths:
        raise ValueError("その場所の布がありません: %s" % group)
    # 左右の袖のように複数ある縁は、1本ずつ作る
    for i, path in enumerate(paths):
        edge_piece(c, kind, group, "trim_%s%d" % (kind, i), path)


# {
#   "責務": {"edge_piece": "縁の列1本に飾りと芯の管を作る"},
#   "処理": ["少し外へ浮かせる", "フリルかレースを布の続きの向きに出す", "付け根に管を通す"],
#   "引数": {"c": "部品の情報", "kind": "frill / lace / pipe", "group": "縁の分類", "name": "名前", "path": "(点, 布の向き, 外向き, 閉じているか)"},
#   "戻り値": []
# }
def edge_piece(c, kind, group, name, path):
    # 点・布の続きの向き・外向き・閉じているか
    pts, down, radial, closed = path
    # 布に埋まらないように外へ浮かせる (mm → m)
    pts = [p + r * (c.p["lift"] / 1000) for p, r in zip(pts, radial)]
    # スカートの縁は腰から垂れる服として揺れるウェイト、他は一番近い体の動きに付ける
    hang = group == "skirt"
    weights = c.f.skirt_weights if hang else (lambda p: c.f.weights_at(p, "all"))
    m = c.f.mat(c.color)
    # 縁取り (pipe) は管だけ。フリルとレースはひだを出す
    if kind != "pipe":
        # ひだの数は縁の長さから計算する (調整は 10 cm あたり、最低6)
        length = sum((b - a).length for a, b in zip(pts, pts[1:]))
        c.f.frill(name, pts, [d + r * 0.25 for d, r in zip(down, radial)], radial, c.p["width"] / 100, m, weights,
                  closed=closed, pleats=max(6, int(length * 10 * c.p["pleats"])), hang=hang,
                  lace=c.color if kind == "lace" else None)
    # 付け根の芯の管。閉じた縁は始点を足して輪にする
    c.f.tube(name + "_edge", pts + pts[:1] if closed else pts, c.p["thick"] / 1000, m, weights, part="trim",
             hang=hang, line=0.0003)


# ===== 部品一覧 =====
# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {
    "フリル": ("edge_frill", lambda c: edge_trim(c, "frill")),
    "レース": ("edge_lace", lambda c: edge_trim(c, "lace")),
    "パイピング": ("edge_pipe", lambda c: edge_trim(c, "pipe")),
}
# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {"縁の場所": "group", "端": "end", "縁の太さ": "thick", "浮き": "lift", "幅": "width", "ひだ": "pleats"}

PARTS = parts_from_settings("edges", BUILDERS, PARAM_KEYS)
