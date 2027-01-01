# 服の形の部品: 身頃、上着、襟、袖 (付け袖・別袖)、肩ひも、肩フリル、ケープ、スカート、エプロン、腰帯、ズボン。
# 部品の名前・分類・色・調整の範囲は、隣の _clothes.json で変える。ここには作る処理だけを書く。
#
# ===== このファイルの目次 (上から順) =====
#  身頃と上着      bodice (袖なし) / shirt (襟と袖つき)
#  襟              collar (付け襟) / sailor (セーラー) / necktie (ネクタイ)
#  袖              sleeves (身頃に付く) / detached_sleeves → detached_sleeve (腕だけ)
#  肩              shoulder_straps / shoulder_frill (どちらも strap_path の線を使う)
#  ケープ          cape
#  下半身と前掛け  skirt / apron (over_folds でひだを避ける)
#  腰まわり        sash (帯) → sash_buttons
#  ズボンと胴      pants / maid_corset
#  部品一覧        BUILDERS (一覧表の「作り」→ 作る処理) と PARTS
# 読む順: 下の BUILDERS で部品に対応する関数を探し、その関数を読む。
# 服の面そのものを作る型は outfit_templates.py (T.～) にある。
import math

from mathutils import Vector

import outfit_templates as T
import outfit_shape as S
import _preset_parts as PP
import maid
from _oe_common import *

SASH_BUTTON = (210, 214, 224)                  # 腰帯のボタンの色 (銀)
# 付け襟を作る時に残すオブジェクトの名前 (一緒に作られる身頃などは捨てる)
KEEP_COLLAR = ("collar", "hood", "neckband", "neckrib", "neckedge", "nfrill")


# ===== 身頃と上着 =====
# {
#   "責務": {"bodice": "首元の詰まった袖なしの身頃を作る"},
#   "処理": ["型の上着を袖と襟と前立てなしで呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def bodice(c):
    # 袖 0・襟なし・前立てなしにすると胴の布だけになる。ゆとりは mm → m
    T.top(c.f, c.color, hem_z=c.p["hem"], sleeve=0, ease=c.p["ease"] / 1000, collar="none", placket=False)


# {
#   "責務": {"shirt": "襟と袖の付いた上着を作る"},
#   "処理": ["型の上着を呼ぶ"],
#   "引数": {"c": "部品の情報", "kind": "襟の種類"},
#   "戻り値": []
# }
def shirt(c, kind):
    # 襟の種類だけを変えて同じ型で作る。ゆとりは mm → m、ふくらみは cm → m
    T.top(c.f, c.color, hem_z=c.p["hem"], sleeve=c.p["sleeve"], ease=c.p["ease"] / 1000, collar=kind,
          puff=c.p["puff"] / 100)


# ===== 襟 =====
# {
#   "責務": {"collar": "型の襟だけを作る"},
#   "処理": ["上着を作る (身頃は後で捨てる)"],
#   "引数": {"c": "部品の情報", "kind": "peter / shirt / stand / hood"},
#   "戻り値": []
# }
def collar(c, kind):
    # 型は襟だけを作れないので上着ごと作る。襟以外は keep の指定で後から消える
    T.top(c.f, c.color, sleeve=0, collar=kind, placket=False)


# {
#   "責務": {"sailor": "セーラー襟を作る"},
#   "処理": ["下の身頃に沿わせる"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sailor(c):
    # 下の身頃の形に沿って垂らす。color2 は線の色
    T.sailor_collar(c.f, cloth_of(c, ("body",))[0], c.color, c.color2)


# {
#   "責務": {"necktie": "ネクタイを作る"},
#   "処理": ["型のネクタイを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def necktie(c):
    # 首元の高さ (基準 1.33 m) から下へ。長さは cm → m
    T.necktie(c.f, cloth_of(c, ("body",))[0], c.f.z(1.33), c.p["length"] / 100, c.color)


# ===== 袖 =====
# {
#   "責務": {"sleeves": "身頃に付く袖を作る"},
#   "処理": ["型の袖を呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sleeves(c):
    # 引数の順: 色, ステッチの色, 地模様なし, 袖丈, ゆとり, ふくらみ, 肩のふくらみ,
    #           名前, カフスの色なし, フリルの有無, フリルの色, 袖口のリブなし
    T._sleeves(c.f, c.color, T.shade_of(c.color, 1.3), None, c.p["length"], c.p["ease"] / 1000,
               c.p["loose"] / 1000, c.p["puff"] / 100, "top", None, c.p["frill"] >= 0.5, c.color2, None)


# {
#   "責務": {"detached_sleeve": "二の腕の途中から始まる別袖を片腕分作る"},
#   "処理": ["型の袖の断面を指定の範囲で測る", "面にする", "上下の口にゴム帯とフリルを付ける"],
#   "引数": {"c": "部品の情報", "s": "左右 (1 は右)"},
#   "戻り値": []
# }
def detached_sleeve(c, s):
    # 左右の名前を決める (ウェイトや分類の名前に使う)
    f, side = c.f, "R" if s > 0 else "L"
    # 始まりと終わりの横位置。短すぎて潰れないように最低 8 cm の長さを残す
    x0, x1 = f.x(c.p["top"]), f.x(max(c.p["end"], c.p["top"] + 0.08))
    loose = c.p["loose"] / 1000
    # 腕の断面を測る (0.33 はひじ、0.52 は手首の横位置、0.003 は肌からのゆとり)
    k, n, base, srows = T._sleeve_sections(f, x0, x1, f.x(0.33), f.x(0.52), s, 0.003, loose)
    # 断面からふくらみを足した面の点を作り、裾へ濃くなるぼかし色を付けて面にする
    rows = T._sleeve_surface(srows, base, k, n, f.x(0.33), 1.0, x1, loose, x0, 0.0)
    f.grid("dsleeve_" + side, rows, f.cloth(c.color, (("grad", 0.4, 0.0, T.shade_of(c.color), 0.4),)), "arm",
           part="sleeve_" + side)
    # 上の口と下の口。out はフリルが広がる向き (上は肩側、下は手側)
    for name, ring, axis, out in (("dsleeve_top_", rows[0], srows[0][0], -s),
                                  ("dsleeve_cuff_", rows[-1], srows[-1][0], s)):
        # 腕の軸から外への向き
        radial = [(p - axis).normalized() for p in ring]
        # 口にゴム帯の管を通す
        f.tube(name + side + "_edge", ring, 0.004, f.mat(c.color2), "arm", closed=True, part="sleeve_" + side)
        # フリル幅が 0 なら付けない (幅は cm → m)
        if c.p["frill"] > 0:
            f.frill(name + side + "_frill", ring, [d * 0.5 + Vector((out, 0, 0)) for d in radial], radial,
                    c.p["frill"] / 100, f.mat(c.color2), "arm", part="sleeve_" + side)


# {
#   "責務": {"detached_sleeves": "指定の側の別袖を作る"},
#   "処理": ["右・左・両方を選んで作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def detached_sleeves(c):
    # 調整の番号 1 は右だけ、2 は左だけ、それ以外は両方
    for s in {1: (1,), 2: (-1,)}.get(int(round(c.p["side"])), (1, -1)):
        detached_sleeve(c, s)


# ===== 肩 =====
# {
#   "責務": {"strap_path": "胸の上から肩を越えて背中へ回る肩ひもの中心線を返す"},
#   "処理": ["前・肩の上・後ろの順に下の服の外へ載せる"],
#   "引数": {"c": "部品の情報", "s": "左右", "dx": "中心からの横ずれ"},
#   "戻り値": {"pts": "点の列"}
# }
def strap_path(c, s, dx):
    f = c.f
    # lay は「点を服と体の外側へ載せる」関数 (dict.fromkeys は同じ物の重複を除く)
    lay = T.layer(f, list(dict.fromkeys(cloth_of(c, ("body",)) + [c.base.body])))
    # 中心からの横位置 (cm → m) と下端の高さ、肩の手前の高さ
    x0, low = c.p["x"] / 100, f.z(c.p["low"])
    high = f.z(1.35)
    # 前側: 下端から肩へ上がりながら、少しずつ外へ寄せる (11点)
    pts = [lay(Vector((s * (x0 + 0.01 * t) + dx, 0.3, low + (high - low) * t)), 0.006) for t in (i / 10 for i in range(11))]
    # 肩の上: 首の前後をまたぐ3点
    pts += [lay(Vector((s * (x0 + 0.012) + dx, y, f.z(1.40))), 0.007) for y in (f.neck_y + 0.03, f.neck_y, f.neck_y - 0.03)]
    # 後ろ側: 背中を下端の高さまで下りる (11点)
    pts += [lay(Vector((s * (x0 + 0.01) + dx, -0.3, high - (high - low) * i / 10)), 0.006) for i in range(11)]
    return pts


# {
#   "責務": {"shoulder_straps": "左右の肩ひもを作る"},
#   "処理": ["幅を持たせた帯にする"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def shoulder_straps(c):
    # 幅は cm → m にして半分
    half = c.p["width"] / 200
    for s in (1, -1):
        # 内側・中央・外側の3本の線を取り、横に並べて帯の面にする
        lines = [strap_path(c, s, dx) for dx in (-half, 0.0, half)]
        c.f.grid("strap%d" % s, [list(r) for r in zip(*lines)], c.f.mat(c.color), "torso", 0.0007, loop=False,
                 part="strap")


# {
#   "責務": {"shoulder_frill": "肩の上に立つフリルを左右に作る"},
#   "処理": ["肩ひもの線の上の区間を付け根にする", "外へ広がるフリルを作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def shoulder_frill(c):
    for s in (1, -1):
        # 付け根は肩ひもの中心線
        line = strap_path(c, s, 0.0)
        # 長さ (倍) が短いほど前後の両端を削って、肩の上の区間だけを残す
        cut = int(round((1 - c.p["length"]) * 9))
        path = line[3 + cut:len(line) - 3 - cut]
        # 外へ少し上向きに立つレースのフリル
        c.f.frill("shfrill%d" % s, path, [Vector((s, 0.0, 0.45))] * len(path), [Vector((0, 1, 0))] * len(path),
                  c.p["width"] / 100, None, "torso", closed=False, part="strap", lace=c.color)


# ===== ケープ =====
# {
#   "責務": {"cape": "肩に掛けるケープを作る"},
#   "処理": ["型のケープの形を下の服から測る", "面と裾の縁を作る"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": [],
#   "エラー": {"ValueError": "下に身頃が無い"}
# }
def cape(c):
    # ケープは身頃の表面から形を測るので、身頃が無ければ作れない
    if not any(o.name.endswith("_body") for o in c.base.coll.objects if o.get("part") == "body"):
        raise ValueError("ケープは身頃を足してから使います")
    g = c.p["gape"]
    # 引数: (首まわりの大きさ), (横の丈, 前後の丈), (前の開き: 上, 下), 裾の波 (数, 深さ)
    rows = PP.cape_rows(c.base, (0.196 * c.p["size"], 0.130 * c.p["size"]), (c.p["front"] / 100, c.p["back"] / 100),
                        (g, g + 0.28), wave=(13, 0.05))
    # 裾へ濃くなる色の面にする
    c.f.grid("cape", rows, c.f.cloth(c.color, (("grad", 0.6, 0.0, T.shade_of(c.color), 0.5),)), "torso", 0.0009,
             loop=False, part="other")
    # 裾に color2 の縁を通す
    c.f.tube("cape_edge", rows[-1], 0.004, c.f.mat(c.color2), "torso", part="other")


# ===== 下半身と前掛け =====
# {
#   "責務": {"skirt": "スカートを作る"},
#   "処理": ["型のスカートを呼ぶ"],
#   "引数": {"c": "部品の情報", "tier": "段フリルにするか"},
#   "戻り値": []
# }
def skirt(c, tier):
    # ひだの数が 0 ならフレア、1 以上ならプリーツになる
    pleats = int(round(c.p["pleats"]))
    # 段フリルの指定では裾のフリルも付ける。帯はスカートより少し暗い色
    T.skirt(c.f, c.color, length=c.p["length"] / 100, flare=c.p["flare"] / 100, pleats=pleats, tier=tier,
            frill=tier, frill_color=c.color2, band_color=T.shade_of(c.color, 0.7),
            style="pleats" if pleats else "flare")


# {
#   "責務": {"over_folds": "下のひだの山より前の点を返す"},
#   "処理": ["左右に少しずらした位置も調べて一番前を取る"],
#   "引数": {"lay": "下の服へ載せる関数", "x": "横の位置", "z": "高さ"},
#   "戻り値": {"p": "点"}
# }
def over_folds(lay, x, z):
    # 周りの10点を前から下の服へ載せてみる
    hits = [lay(Vector((x + dx, 0.3, z + dz)), 0.008)
            for dx in (-0.012, -0.006, 0.0, 0.006, 0.012) for dz in (-0.008, 0.008)]
    # 一番前の奥行きを使う (ひだの谷に布が落ち込まない)
    return Vector((x, max(h.y for h in hits), z))


# {
#   "責務": {"apron": "下の服の前に沿うエプロンを作る"},
#   "処理": ["腰から下の面を下の服の外へ載せる", "両脇と裾にフリルを付ける"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def apron(c):
    f = c.f
    # 下の服の外へ点を載せる関数
    lay = T.layer(f, cloth_of(c))
    # 上端は腰の高さ。丈と幅は cm → m (幅は半分)
    top, length, half = f.z(1.045), c.p["length"] / 100, c.p["width"] / 200
    rows = []
    # 上から下へ31段。下ほど広げ、一番下の角は丸める
    for j in range(31):
        t = j / 30
        w = half * (0.8 + 0.35 * t) * (1 - 0.3 * max(0, t - 0.75) ** 2 * 6)
        rows.append([over_folds(lay, w * (i / 24 - 1), top - length * t) for i in range(49)])
    # 裾寄りに color2 の横線を入れた面にする
    f.grid("apron", rows, f.cloth(c.color, (("hline", 0.9, 0.01, c.color2, 0),)), "torso", 0.0008, loop=False,
           part="apron")
    # 左脇 → 裾 → 右脇の順に縁の点をつなぐ
    edge = [r[0] for r in rows] + rows[-1][1:] + [r[-1] for r in rows[::-1][1:]]
    # 縁の中心から外へ向かう向きにフリルを広げる
    mid = sum(edge, Vector()) / len(edge)
    outs = [Vector((p.x - mid.x, 0.15, p.z - mid.z)).normalized() for p in edge]
    f.frill("apron_frill", edge, outs, [Vector((0, 1, 0))] * len(edge), c.p["frill"] / 100, f.mat(c.color), "torso",
            closed=False, part="apron")


# ===== 腰まわり =====
# {
#   "責務": {"sash": "腰の帯とコルセットを作る"},
#   "処理": ["高さごとに胴の断面を測って輪を積む", "縁を通す", "指定があればボタンを並べる"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def sash(c):
    f = c.f
    # 帯の中心の高さと、幅の半分 (cm → m)
    mid, half = f.z(c.p["z"]), c.p["height"] / 200
    rows = []
    # 下から上へ4段の輪を作る
    for t in (-1, -0.6, 0.6, 1):
        z = mid + half * t
        # その高さの胴の太さを一周ぶん測り、浮き (mm → m) を足した輪にする
        radius = f.section([f.torso], z, f.cy)
        rows.append([f.around(z, f.cy, 2 * math.pi * i / T.N, radius[i] + c.p["gap"] / 1000) for i in range(T.N)])
    # 4段の輪を面にする
    f.grid("sash", rows, f.mat(c.color), "torso", 0.0008, part="sash")
    # 上下の端に color2 の縁を通す
    for name, row in (("low", rows[0]), ("top", rows[-1])):
        f.tube("sash_%s_edge" % name, row, 0.0022, f.mat(c.color2), "torso", closed=True, part="sash")
    # 指定があれば前にボタン
    if c.p["buttons"] >= 0.5:
        sash_buttons(c, rows)


# {
#   "責務": {"sash_buttons": "腰帯の前にボタンを2列並べる"},
#   "処理": ["前の左右の列の上下に置く"],
#   "引数": {"c": "部品の情報", "rows": "帯の輪"},
#   "戻り値": []
# }
def sash_buttons(c, rows):
    f = c.f
    # 正面から左右に3列ずつ離れた位置
    for i in (3, T.N - 3):
        # 帯の中の2段に1個ずつ
        for row in (rows[1], rows[2]):
            # 胴の中心から外への向きに少し浮かせて付ける
            n = Vector((row[i].x, row[i].y - f.cy, 0)).normalized()
            f.button("sash_btn", row[i] + n * 0.001, n, 0.006, f.mat(SASH_BUTTON, gloss=0.9), part="sash")


# ===== ズボンと胴 =====
# {
#   "責務": {"pants": "ズボンを作る"},
#   "処理": ["型のズボンを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def pants(c):
    # 裾の高さを指定して型のズボンを作る
    T.pants(c.f, c.color, ankle_z=c.p["ankle"])


# {
#   "責務": {"maid_corset": "メイド服の編み上げコルセットを作る"},
#   "処理": ["メイド服の型のコルセットを呼ぶ"],
#   "引数": {"c": "部品の情報"},
#   "戻り値": []
# }
def maid_corset(c):
    # color は布、color2 は紐の色
    maid._maid_corset(c.f, c.color, c.color2)


# ===== 部品一覧 =====
# {
#   "責務": {"collar_builder": "付け襟1種類分の登録内容を作る"},
#   "処理": ["襟の種類を固定した作る処理を用意する", "残す物と、後で襟の形を直す処理を付ける"],
#   "引数": {"kind": "peter / shirt / stand / hood"},
#   "戻り値": {"entry": "(キー, 作る処理, 追加の指定)"}
# }
def collar_builder(kind):
    # after は作った後に呼ばれ、高さや幅の調整を襟の形へ反映する
    extra = dict(keep=KEEP_COLLAR, after=lambda c, objs: S.shape_collar(c.f, objs, c.p))
    return "collar_" + kind, lambda c: collar(c, kind), extra


# 一覧表の「作り」→ (部品を区別するキー, 作る処理)。キーは保存した衣装が参照するので変えない
BUILDERS = {
    "身頃": ("bodice", bodice),
    "丸襟の上着": ("blouse", lambda c: shirt(c, "peter")),
    "尖り襟の上着": ("shirt", lambda c: shirt(c, "shirt")),
    "フードの上着": ("hoodie", lambda c: shirt(c, "hood")),
    "丸襟": collar_builder("peter"),
    "尖り襟": collar_builder("shirt"),
    "立ち襟": collar_builder("stand"),
    "背中のフード": collar_builder("hood"),
    "セーラー襟": ("sailor_collar", sailor),
    "ネクタイ": ("necktie", necktie),
    "袖": ("sleeves", sleeves),
    "別袖": ("detached_sleeve", detached_sleeves),
    "肩ひも": ("shoulder_strap", shoulder_straps),
    "肩フリル": ("shoulder_frill", shoulder_frill),
    "ケープ": ("cape", cape),
    "スカート": ("skirt", lambda c: skirt(c, False)),
    "段フリルのスカート": ("skirt_tier", lambda c: skirt(c, True)),
    "エプロン": ("apron", apron),
    "腰帯": ("sash", sash),
    "ズボン": ("pants", pants),
    "メイドのコルセット": ("maid_corset", maid_corset),
}
# 一覧表の調整の名前 → 作る処理が c.p で読む名前
PARAM_KEYS = {
    # 身頃と上着
    "裾の高さ": "hem", "ゆとり": "ease", "袖丈": "sleeve", "肩のふくらみ": "puff",
    # 襟
    "高さ": "height", "幅": "width", "厚み": "thick", "前の開き": "gap", "重ねて浮かせる": "lift",
    # ネクタイ・スカート・エプロン・肩フリルの長さ
    "長さ": "length", "丈": "length", "広がり": "flare", "ひだの数": "pleats",
    # 袖と別袖
    "袖の丈": "length", "ふくらみ": "loose", "袖口のフリル": "frill", "口のフリル": "frill",
    "始まり": "top", "終わり": "end", "左右": "side",
    # 肩ひも
    "中心からの位置": "x", "下端の高さ": "low",
    # ケープ
    "大きさ": "size", "横の丈": "front", "前後の丈": "back", "ケープの開き": "gape",
    # エプロン・腰帯・ズボン
    "フリル幅": "frill", "帯の高さ": "z", "帯の幅": "height", "帯の浮き": "gap", "前のボタン": "buttons",
    "ズボンの裾の高さ": "ankle",
}

PARTS = parts_from_settings("clothes", BUILDERS, PARAM_KEYS)
