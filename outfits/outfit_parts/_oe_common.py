# 部品ファイルが共通で使う小さな道具。
# 部品の定義の作り方、下の服の参照、面に沿う平たい形と管。
#
# ===== このファイルの目次 (上から順) =====
#  1. 既定の置き場所      CHEST / WAIST / SKIRT / HAIR
#  2. 一覧表の読み込み    load_settings       … "_<ファイル名>.json" を開く
#                         read_place          … 置き場所の書き方を読む
#                         part_params         … 1項目の調整値を組み立てる
#                         parts_from_settings … 一覧表から部品の一覧を作る
#  3. 部品の定義          part                … 部品1つ分の辞書
#  4. 下の服の参照        cloth_of
#  5. 形を作る道具        sheet / flat        … 面
#                         ellipse / heart_outline / star_outline … 輪郭
#                         tube_uv             … 管 (紐)
# 読む順: 部品の足し方を知りたい時は 2 → 3。形の作り方は 5。
import json
import math
import os

from mathutils import Vector

import outfit_templates as T

# ===== 1. 既定の置き場所 =====
# 点で置く部品の既定の置き場所 (基準の体の寸法。outfit_place の記録と同じ形)
CHEST = {"target": "body", "ref": [0.05, 0.14, 1.22], "normal": [0.0, 1.0, 0.1]}
WAIST = {"target": "body", "ref": [0.0, 0.14, 1.05], "normal": [0.0, 1.0, 0.0]}
SKIRT = {"target": "body", "ref": [0.05, 0.16, 0.88], "normal": [0.0, 1.0, 0.0]}
HAIR = {"target": "head", "ref": [-0.07, 0.09, 0.14], "normal": [-0.55, 0.75, 0.35]}

# 一覧表 (json) の日本語の書き方 → プログラムで使う値
PLACES = {"胸": CHEST, "腰": WAIST, "スカート": SKIRT, "髪": HAIR}
TARGETS = {"体": "body", "頭": "head"}
KINDS = {"体": "body", "点": "point", "縁": "edge"}


# ===== 2. 一覧表の読み込み =====
# {
#   "責務": {"load_settings": "このフォルダの一覧表 _<名前>.json を読む"},
#   "処理": ["ファイルの場所を決める", "json を読む"],
#   "引数": {"file_name": "部品の .py の名前 (拡張子なし)"},
#   "戻り値": {"settings": "{表示名: 設定}"}
# }
def load_settings(file_name):
    # このファイルと同じフォルダから探す ("_" で始まる名前は部品の別設定として読まれない)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_%s.json" % file_name)
    # 日本語のキーがあるので utf-8 で開く
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# {
#   "責務": {"read_place": "一覧表の置き場所を置き場所の記録にする"},
#   "処理": ["名前なら既定の置き場所を返す", "直接の指定ならキーを置き換える"],
#   "引数": {"value": "胸 などの名前、または {対象, 位置, 向き}"},
#   "戻り値": {"anchor": "{target, ref, normal}"}
# }
def read_place(value):
    # よく使う場所は名前で書ける
    if isinstance(value, str):
        return PLACES[value]
    # それ以外は体か頭の上の点を直接書く
    return {"target": TARGETS[value["対象"]], "ref": value["位置"], "normal": value["向き"]}


# {
#   "責務": {"part_params": "一覧表の1項目から調整値の定義を作る"},
#   "処理": ["共通の組を先に入れる", "項目ごとの調整を足す", "初めの値を差し替える"],
#   "引数": {"item": "1項目の設定", "sets": "共通の調整の組", "param_keys": "日本語名 → c.p のキー", "borrow": "他の部品から借りる定義"},
#   "戻り値": {"params": "{キー: (表示名, 既定, 最小, 最大)}"}
# }
def part_params(item, sets, param_keys, borrow):
    params = {}
    # 共通の組の後に項目だけの調整を並べる (この順が画面の並びになる)
    for table in (sets.get(item.get("調整の組"), {}), item.get("調整", {})):
        for label, values in table.items():
            key = param_keys[label]
            # 文字列は「他の部品と同じ」という指定なので、借りる定義を使う
            params[key] = borrow[key] if isinstance(values, str) else tuple(values)
    # 共通の組と初めの値だけが違う所を直す (表示名と範囲はそのまま)
    for label, value in item.get("初めの値", {}).items():
        shown, _, low, high = params[param_keys[label]]
        params[param_keys[label]] = (shown, value, low, high)
    return params


# {
#   "責務": {"parts_from_settings": "一覧表から部品の一覧を作る"},
#   "処理": ["一覧表を読む", "項目ごとに作る処理を選ぶ", "調整・色・置き場所を付けて部品にする"],
#   "引数": {"file_name": "部品の .py の名前", "builders": "{作り: (キー, 作る処理[, 追加の指定])}",
#            "param_keys": "日本語名 → c.p のキー", "borrow": "他の部品から借りる調整の定義"},
#   "戻り値": {"parts": "部品の一覧 (一覧表に書いた順)"}
# }
def parts_from_settings(file_name, builders, param_keys, borrow=None):
    settings = load_settings(file_name)
    sets = settings.get("_共通の調整", {})
    parts = []
    for name, item in settings.items():
        # "_" で始まる項目は説明と共通の組なので部品にしない
        if name.startswith("_"):
            continue
        # 作る処理と、コードでしか書けない追加の指定を取り出す
        key, build, *rest = builders[item["作り"]]
        extra = dict(rest[0]) if rest else {}
        # 色の指定がない部品は、型が持つ色のままにする
        for label, arg in (("色", "color"), ("色2", "color2")):
            if label in item:
                extra[arg] = tuple(item[label])
        # 点で置く部品の既定の場所と、紐や鎖の終点
        for label, arg in (("置き場所", "anchor"), ("終点", "anchor2")):
            if label in item:
                extra[arg] = read_place(item[label])
        if "面に沿わせる" in item:
            extra["conform"] = item["面に沿わせる"]
        # 置き方を書かなければ体に合わせる服
        kind = KINDS[item.get("置き方", "体")]
        params = part_params(item, sets, param_keys, borrow or {})
        parts.append(part(key, name, item["分類"], build, kind, params, **extra))
    return parts


# ===== 3. 部品の定義 =====

# {
#   "責務": {"part": "部品の定義の辞書を作る"},
#   "処理": ["指定をまとめる"],
#   "引数": {"key": "キー", "name": "表示名", "category": "分類", "build": "作る関数", "kind": "body / point / edge", "params": "{名前: (表示名, 既定, 最小, 最大)}", "extra": "color, anchor, keep, conform, after など"},
#   "戻り値": {"part": "定義"}
# }
def part(key, name, category, build, kind="body", params=None, **extra):
    return dict(key=key, name=name, category=category, build=build, kind=kind, params=params or {}, **extra)


# ===== 4. 下の服の参照 =====
# {
#   "責務": {"cloth_of": "下にある服のオブジェクトを返す (無ければ体)"},
#   "処理": ["衣装本体のコレクションから分類で選ぶ"],
#   "引数": {"c": "部品の情報", "parts": "分類の列"},
#   "戻り値": {"objs": "オブジェクトの列"}
# }
def cloth_of(c, parts=("body", "skirt", "hem", "apron", "sash")):
    # 指定の分類のメッシュだけを集める (点で置いた飾りは服ではないので除く)
    objs = [o for o in c.base.coll.objects if o.type == "MESH" and o.get("part") in parts and not o.get("oe_point")]
    # 服が無ければ素の体に沿わせる
    return objs or [c.base.body]


# ===== 5. 形を作る道具 =====
# {
#   "責務": {"sheet": "点の格子を単色の布にする"},
#   "処理": ["格子を面にする"],
#   "引数": {"c": "部品の情報", "name": "名前", "rows": "点の格子", "rgb": "色", "part": "分類", "loop": "輪を閉じるか", "gloss": "つや", "line": "輪郭線", "weights": "ウェイト"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def sheet(c, name, rows, rgb, part="other", loop=False, gloss=0.0, line=0.0006, weights="torso"):
    # 色ごとの材質を作って、格子をそのまま1枚の面にする (厚みは付けない)
    return c.f.grid(name, rows, c.f.mat(rgb, gloss=gloss), weights, line, loop=loop, part=part)


# {
#   "責務": {"flat": "輪郭の形を面に沿う平たい (または盛り上がった) 部品にする"},
#   "処理": ["輪郭を中心へ縮めた輪を重ねる", "置き場所の局所座標で作る"],
#   "引数": {"c": "部品の情報", "name": "名前", "outline": "(x, y) の輪郭 (m)", "rgb": "色", "lift": "浮き (m)", "dome": "中央の盛り上がり (m)", "centre": "形の中心 (x, y)", "line": "輪郭線", "gloss": "つや"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def flat(c, name, outline, rgb, lift=0.0008, dome=0.0, centre=(0.0, 0.0), line=0.0005, gloss=0.0):
    cx, cy = centre
    # 輪郭を中心へ縮めた輪を外から内へ6段作る。内側ほど dome の分だけ盛り上げる
    rows = [[(cx + (x - cx) * t, cy + (y - cy) * t, lift + dome * (1 - t * t)) for x, y in outline]
            for t in (1.0, 0.82, 0.6, 0.38, 0.18, 0.02)]
    # 局所座標を置き場所の面に沿わせてから面にする
    return sheet(c, name, c.place.rows(rows), rgb, loop=True, gloss=gloss, line=line)


# {
#   "責務": {"ellipse": "楕円の輪郭を返す"},
#   "処理": ["角度を等分する"],
#   "引数": {"cx": "中心 x", "cy": "中心 y", "rx": "横半径", "ry": "縦半径", "n": "点数"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def ellipse(cx, cy, rx, ry, n=28):
    # 一周を n 等分した点を並べる
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in (2 * math.pi * i / n for i in range(n))]


# {
#   "責務": {"heart_outline": "ハートの輪郭を返す"},
#   "処理": ["媒介変数の式で描く"],
#   "引数": {"r": "半分の幅 (m)"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def heart_outline(r):
    out = []
    # ハート曲線を40点で描き、半分の幅が r になるように縮める
    for i in range(40):
        t = 2 * math.pi * i / 40
        y = (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2.5) / 17
        out.append((r * 16 * math.sin(t) ** 3 / 17, r * y))
    return out


# {
#   "責務": {"star_outline": "星の輪郭を返す"},
#   "処理": ["尖りと谷を交互に並べる (辺の間に点を足す)"],
#   "引数": {"r": "半径 (m)", "inner": "谷の割合"},
#   "戻り値": {"pts": "(x, y) の列"}
# }
def star_outline(r, inner=0.46):
    # 外の尖り (偶数番) と内の谷 (奇数番) を交互に10点
    tips = [(r * (1 if i % 2 == 0 else inner) * math.sin(math.pi * i / 5),
             r * (1 if i % 2 == 0 else inner) * math.cos(math.pi * i / 5)) for i in range(10)]
    # 辺を3等分して点を足す (面に沿わせた時に辺が浮かないように)
    return [(a[0] + (b[0] - a[0]) * k / 3, a[1] + (b[1] - a[1]) * k / 3)
            for a, b in zip(tips, tips[1:] + tips[:1]) for k in range(3)]


# {
#   "責務": {"tube_uv": "局所座標の点列に沿った管を作る"},
#   "処理": ["点を細かくして面に沿わせる"],
#   "引数": {"c": "部品の情報", "name": "名前", "pts": "(u, v, w) の列", "r": "太さ", "rgb": "色", "n": "区間の分割数"},
#   "戻り値": {"ob": "オブジェクト"}
# }
def tube_uv(c, name, pts, r, rgb, n=10):
    path = []
    # 点と点の間を n 分割して、1点ずつ面に沿った世界座標にする
    for a, b in zip(pts, pts[1:]):
        path += [c.place.put(*(a[k] + (b[k] - a[k]) * i / n for k in range(3))) for i in range(n)]
    # 分割は区間の始点側だけなので、最後の点を足す
    path.append(c.place.put(*pts[-1]))
    # 紐は胴のウェイトで体に付いて動く
    return c.f.tube(name, path, r, c.f.mat(rgb), "torso", line=0.0003)
