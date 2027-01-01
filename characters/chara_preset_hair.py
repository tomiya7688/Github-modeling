# ===== このファイルの地図 =====
# プリセット形式のキャラの髪。
# 呼ばれる順: make_hair
#   -> build_locks (基本の房, extra, nape, drills -> ringlet)
#   -> accent_hair (差し色)
# その後: split_color, attach_hair, clothes_tree -> keep_outside
# 定義用: palette, tail_locks

# 参考画像プリセットの5人に共通する「髪」の Blender コード。
# 房の組み立て (hair_style.py を使う)、束ねた房、縦ロール、色の差し替え、服の外へ出す処理を扱う。
# 髪型そのものの定義は各 chara_<名前>.py が持つ。
# ===== 読み込み =====
"""髪の共通部品。座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math, random

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import hair_style as HS
import maid_hair as MH


# ===== 配色 =====
# {
#   "責務": {"palette": "根元から毛先までの色の並びから髪の配色を作る"},
#   "処理": ["高さの位置と色を組にする", "影と筋の色を添える"],
#   "引数": {"spec": "{grad: 5色, dark, light, ring, shadow} の設定"},
#   "戻り値": {"palette": "hair_style が使う配色"}
# }
def palette(spec):
    shadow = tuple(spec["shadow"])
    return {"stops": spec.get("stops", [0.0, 0.2, 0.45, 0.7, 1.0]), "grad": [tuple(c) for c in spec["grad"]],
            "dark": tuple(spec["dark"]), "light": tuple(spec["light"]), "ring": tuple(spec["ring"]),
            "shadow": shadow, "shadow_back": tuple(c * 0.97 for c in shadow)}


# ===== 束ね髪の房の設定 =====
# {
#   "責務": {"tail_locks": "束ね髪1つ分の房の設定を作る"},
#   "処理": ["3つの大束に分けて長さと向きをずらす", "芯の房を足す"],
#   "引数": {"name": "房の名前の接頭辞", "n": "房の数", "width": "房の幅", "curls": "大束ごとの曲げ角", "seed": "乱数の種"},
#   "戻り値": {"f": "(s, sk) を受けて房の一覧を返す関数"}
# }
def tail_locks(name, n=12, width=0.026, curls=(30.0, -20.0, 35.0), seed=21):
    # {
    #   "責務": {"make": "片側の房の一覧を返す"},
    #   "処理": ["主な房を並べる", "芯を足す"],
    #   "引数": {"s": "左右の符号", "sk": "左右の文字"},
    #   "戻り値": {"out": "房の設定の一覧"}
    # }
    def make(s, sk):
        rnd = random.Random(seed if s > 0 else seed + 16)
        out = []
        # n 本の房を長さ3段階で並べ、中に太めの芯を4本足す
        for i in range(n):
            g = i % 3
            out.append({"name": "%s%02d_%s" % (name, i, sk),
                        "ang": 2 * math.pi * i / n + rnd.uniform(-0.2, 0.2),
                        "rad": rnd.uniform(0.5, 1.0), "len": [0.99, 0.91, 0.84][g] + rnd.uniform(-0.03, 0.01),
                        "amp": 0.006, "ph": g * 0.7, "w": width * rnd.uniform(0.85, 1.1), "curl": curls[g],
                        "to": (g * 2.1, 0.55)})
        for i in range(4):
            out.append({"name": "%score%d_%s" % (name, i, sk), "ang": i * 1.6, "rad": 0.2, "len": 0.86,
                        "amp": 0.004, "ph": i, "w": width * 1.3})
        return out

    return make


# ===== 縦ロールの点列 =====
# {
#   "責務": {"ringlet": "渦を巻く房を1本分の通る点にする"},
#   "処理": ["芯の曲線のまわりをらせん状に回る点を作る", "先へ行くほど巻きを細くする"],
#   "引数": {"spine": "芯の曲線の点列", "radius": "巻きの半径", "turns": "巻き数", "phase": "開始角", "s": "左右の符号"},
#   "戻り値": {"ctrl": "通る点"}
# }
def ringlet(spine, radius, turns, phase, s):
    n = len(spine)
    ctrl = []
    # 通り道の周りを回る点を作る。根元は小さく、先は少し細くする
    for i, p in enumerate(spine):
        t = i / (n - 1)
        a = phase + s * turns * 2 * math.pi * t
        r = radius * min(1.0, 0.25 + t * 3.0) * (1.0 - 0.45 * t)
        ctrl.append(p + Vector((math.cos(a) * r, math.sin(a) * r, 0)))
    return ctrl


# ===== 縦ロール =====
# {
#   "責務": {"drills": "左右の縦ロールを作る"},
#   "処理": ["芯の曲線を作る", "位相の近い房を3本巻く"],
#   "引数": {"B": "髪の組み立て役", "spec": "{spine, radius, turns, w} の設定"},
#   "戻り値": []
# }
def drills(B, spec):
    for s, sk in ((1, "r"), (-1, "l")):
        ctrl = [B.P(s * x, y, z) for x, y, z in spec["spine"]]
        spine = B.V.bez(ctrl, 14)
        # 左右それぞれ、向きと太さを変えた3本を重ねる
        for k, (dp, dr, w) in enumerate(((0.0, 1.0, 1.0), (0.55, 0.86, 0.75), (-0.5, 1.08, 0.6))):
            pts = ringlet(spine, spec["radius"] * dr, spec["turns"], dp, s)
            axis = lambda p, t, spine=spine: p - min(spine, key=lambda q: abs(q.z - p.z))
            B.B.add("drill%d_%s" % (k, sk), pts, spec["w"] * w, spec["w"] * w * 0.3, axis,
                    HS.prof(0.35, 0.4, 2.2), 2, cup=0.25)


# ===== うなじ =====
# {
#   "責務": {"nape": "耳の後ろとうなじを覆う房を足す"},
#   "処理": ["後ろ側の角度ごとに房を作る"],
#   "引数": {"B": "髪の組み立て役", "end": "毛先の高さ"},
#   "戻り値": []
# }
def nape(B, end):
    # 耳の後ろから反対側まで、毛先の高さを3段階にして房を置く
    for i, az in enumerate(range(92, 269, 11)):
        a = math.radians(az)
        x, y = math.sin(a), math.cos(a)
        low = end - 0.014 * (i % 3)
        pts = [B.on_dome(az, 30, 0.001), B.on_dome(az, 2, 0.005), B.on_dome(az, -24, 0.004),
               B.P(0.100 * x, 0.100 * y - 0.012, -0.030),
               B.P(0.098 * x, 0.092 * y - 0.022, (low - 0.030) / 2),
               B.P(0.086 * x, 0.080 * y - 0.026, low)]
        B.A.add("nape%02d" % i, pts, 0.042, 0.008, B.radial, HS.prof(0.6, 0.45, 2.2), 8, cup=0.3)


# ===== 房をまとめて作る =====
# {
#   "責務": {"build_locks": "髪型の定義から房を一通り作る"},
#   "処理": ["地肌・前髪・横・束・背中・殻を作る", "うなじと縦ロールを足す", "キャラ独自の房 (extra) を足す"],
#   "引数": {"B": "髪の組み立て役", "style": "髪型の定義"},
#   "戻り値": []
# }
def build_locks(B, style):
    B.build()
    for part in style.get("extra", ()):
        part(B)
    if "nape" in style:
        nape(B, style["nape"])
    if "drills" in style:
        drills(B, style["drills"])


# ===== 髪を作る =====
# {
#   "責務": {"make_hair": "キャラの髪を作ってオブジェクトにする"},
#   "処理": ["主な色の房を作る", "差し色の房を別に作る"],
#   "引数": {"V": "vr_maid モジュール", "head": "頭の位置", "face": "顔", "body": "体", "style": "髪型の定義", "cfg": "キャラの設定"},
#   "戻り値": {"objs": "髪のオブジェクトの一覧"}
# }
def make_hair(V, head, face, body, style, cfg):
    # 配色を当てて房を作り、頭側と後ろ側の2つのメッシュにする
    B = HS.Builder(V, head, face, body, dict(style, palette=palette(cfg["hair"])))
    build_locks(B, style)
    head_m, back_m = B.materials("h_")
    objs = [B.A.mesh("chara_headhair", head_m), B.B.mesh("chara_back_hair", back_m)]
    # 内側の差し色があれば足す
    if "accent" in style:
        objs += accent_hair(V, head, face, body, style["accent"], cfg["hair_accent"])
    return objs


# ===== 差し色 =====
# {
#   "責務": {"accent_hair": "内側などの差し色の房だけを作る"},
#   "処理": ["前髪・横・背中の区分だけを作る"],
#   "引数": {"V": "vr_maid モジュール", "head": "頭の位置", "face": "顔", "body": "体", "style": "差し色の区分の定義", "colors": "配色の設定"},
#   "戻り値": {"objs": "空でない髪のオブジェクト"}
# }
def accent_hair(V, head, face, body, style, colors):
    B = HS.Builder(V, head, face, body, dict(style, palette=palette(colors)))
    # 通常の作り方のうち、前髪・横の房・後ろ髪だけを作る
    B.bangs()
    B.strands()
    B.sheets()
    head_m, back_m = B.materials("ha_", seed=9)
    out = []
    # 房があるものだけメッシュにする
    for locks, name, m in ((B.A, "chara_accent", head_m), (B.B, "chara_accent_back", back_m)):
        if locks.verts:
            out.append(locks.mesh(name, m))
    return out


# ===== 左右の塗り分け =====
# {
#   "責務": {"split_color": "正面画像の右半分 (x が負) の髪を別の色にする"},
#   "処理": ["別の配色の材質を足す", "x が負の面に割り当てる"],
#   "引数": {"V": "vr_maid モジュール", "objs": "髪のオブジェクトの一覧", "head": "頭の位置", "colors": "右半分の配色の設定"},
#   "戻り値": []
# }
def split_color(V, objs, head, colors):
    pal = palette(colors)
    # 2色目の髪の絵と材質を作り、x が負の面に割り当てる
    z_top, z_bot = head.z + 0.23, head.z - 0.68
    img = HS.paint(V, "hs_tex", 6, (z_top - (head.z + 0.153)) / (z_top - z_bot), pal)
    m = V.toon("hs_hair", img, shadow=pal["shadow"], rim=0.22, lit_range=(-0.1, 0.35))
    for o in objs:
        o.data.materials.append(m)
        for p in o.data.polygons:
            if p.center.x < 0:
                p.material_index = 1


# ===== 骨に付ける =====
# {
#   "責務": {"attach_hair": "髪を頭の骨に付け、輪郭線を足して髪型のコレクションへ移す"},
#   "処理": ["骨と輪郭線を付ける", "コレクション hair_<名前> に入れる"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "objs": "髪のオブジェクトの一覧", "name": "キャラの名前"},
#   "戻り値": []
# }
def attach_hair(V, arm, objs, name):
    c = MH.collection(name)
    for o in objs:
        MH.attach(arm, o)
        V.add_outline(o, 0.0008)
        MH.move_to(o, c)


# ===== 当たり判定 =====
# {
#   "責務": {"clothes_tree": "髪が避ける体と服の当たり判定を作る"},
#   "処理": ["体と衣装のメッシュの面を1つにまとめる"],
#   "引数": {"body": "体"},
#   "戻り値": {"tree": "BVHTree"}
# }
def clothes_tree(body):
    # 体と、帽子と鞄以外の衣装の面をまとめる
    obs = [body] + [o for c in bpy.data.collections if c.name.startswith("outfit_") for o in c.objects
                    if o.type == "MESH" and o.get("part") not in ("hat", "bag")]
    vs, fs = [], []
    for o in obs:
        base = len(vs)
        vs += [v.co.copy() for v in o.data.vertices]
        fs += [[base + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(vs, fs)


# ===== 髪を外へ出す =====
# {
#   "責務": {"keep_outside": "首より下の髪を体と服の外へ出す"},
#   "処理": ["前側の頂点は前から、後ろ側の頂点は後ろから光線を当てて押し出す"],
#   "引数": {"objs": "髪のオブジェクトの一覧", "head": "頭の位置", "tree": "体と服の当たり判定", "reach": "これより左右に外れた頂点は動かさない (T ポーズの腕に押されないため)。None なら全部"},
#   "戻り値": []
# }
def keep_outside(objs, head, tree, reach=None):
    # 首より下の頂点だけを調べる。reach より外は触らない
    z0 = head.z - 0.07
    for o in objs:
        for v in o.data.vertices:
            co = v.co
            if co.z > z0 or (reach and abs(co.x) > reach):
                continue
            # 頭より前の髪は前から、後ろの髪は後ろからレイを飛ばす
            front = co.y > head.y - 0.015
            d = 1.0 if front else -1.0
            ys = []
            for dz in (-0.02, 0.0, 0.02):
                h = tree.ray_cast(Vector((co.x, d, co.z + dz)), Vector((0, -d, 0)))
                if h[0] is not None:
                    ys.append(h[0].y)
            if not ys:
                continue
            # 表面より内側なら外へ出す。下へ行くほど完全に出す
            fade = min(1.0, (z0 - co.z) / 0.05)
            limit = max(ys) + 0.018 if front else min(ys) - 0.016
            if (front and co.y < limit) or (not front and co.y > limit):
                co.y += (limit - co.y) * fade
