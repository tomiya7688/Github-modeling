# ===== このファイルの地図 =====
# 作る物: 灰色の長袖ロングドレス、白い付け襟・立ち襟・襟先・ボタン、裾の白いひだ飾り、腰帯と後ろのひも、靴下、靴
# 呼ばれる順:
#   build
#     bodice → long_skirt → skirt_folds → hem_frill → waist_seam
#     → detached_collar (→ collar_rows → collar_lines / clear_front / back_point)
#     → collar_step → stand_collar (→ stand_rows) → collar_tips → front_buttons → back_closure
#     → (下着隠し、靴下、靴)
# 関数の役割:
#   bodice〜waist_seam … ドレス本体
#   collar_lines〜detached_collar, collar_step … 付け襟
#   stand_rows / stand_collar / collar_tips … 立ち襟と襟先
#   front_buttons / back_closure … ボタンと後ろ
# C は _cute_parts、P は _presetA_parts、M は _mark_fix (同じフォルダの共通部品)

# 灰色の長袖ロングドレス。白い詰め襟の付け襟、白い袖口、裾の白いフリル。
import math, os, sys
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _presetA_parts as P
import _mark_fix as M

NAME = "付け襟のグレーロングドレス"
ORDER = 303
GRAY, WHITE, LINE = (146, 141, 160), (250, 249, 253), (196, 192, 214)


# ===== 身頃とスカート =====
# {
#   "責務": {"bodice": "ゆったりした長袖と白い詰め襟・袖口の身頃を作る"},
#   "処理": ["長袖の上着を詰め襟で作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"top": "身頃"}
# }
def bodice(f):
    return T.top(f, GRAY, hem_z=1.034, sleeve=1.0, ease=0.010, collar="stand", neck=0.035, collar_color=WHITE,
                 cuff_color=WHITE, sleeve_loose=0.016, drape=0.75, placket=False,
                 parts={"body": {"color": GRAY}, "sleeve": {"color": GRAY}})


# {
#   "責務": {"long_skirt": "すねまでの長いスカートを作る"},
#   "処理": ["ゆるく広がるギャザースカートを作る"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def long_skirt(f):
    T.skirt(f, GRAY, length=0.80, waist_z=1.045, flare=0.13, ease=0.018)


# {
#   "責務": {"skirt_folds": "長いスカートに縦の深いひだを形で付ける"},
#   "処理": ["腰まわりは下着が出ないよう少し広げる", "切り替えに細かいギャザーを寄せる", "下ほど大きく外へ波打たせる", "UV の縦を腰からの高さにそろえる", "ギャザーの影の布に替える"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def skirt_folds(f):
    # z0〜z1 はひだを深くしていく範囲、top は UV の上の基準
    z0, z1, top = f.z(0.98), f.z(0.25), f.z(1.040)
    for ob in C.pick(f, "skirt", "hem"):
        for v in ob.data.vertices:
            # t は下へ行くほど 1 に近づく強さ。d は胴の軸から外向き、u は一周の中の位置 (0〜1)
            t = T.smooth01((z0 - v.co.z) / (z0 - z1))
            d = Vector((v.co.x, v.co.y - f.cy, 0)).normalized()
            u = math.atan2(d.x, d.y) / (2 * math.pi) % 1.0
            # 腰まわりは下着が出ないように少し広げ、切り替えの所には細かいギャザー (一周 39 山) を付ける
            waist = 0.013 * T.smooth01((v.co.z - f.z(0.84)) / 0.08)
            gather = 0.0022 * math.sin(2 * math.pi * u * 39) * T.smooth01((v.co.z - f.z(0.97)) / 0.05)
            # 下ほど大きい 13 本のひだと合わせて、外へ動かす
            v.co += d * (waist + gather + 0.015 * t * (P.fold_wave(u, 13) + 0.8))     # 内へは入れすぎない
        ob.data.update()
        # 裾の段が別の部品でも影がつながるように、UV の縦を高さで振り直す
        layer = ob.data.uv_layers["outfit_uv"]
        for loop in ob.data.loops:
            z = ob.data.vertices[loop.vertex_index].co.z
            layer.data[loop.index].uv.y = min(max((top - z) / (top - z1), 0.0), 1.0)
        # 塗りのしわが入った布は、腰のギャザーから裾へ太くなる影の布に替える
        if len(ob.data.polygons) >= 200:
            ob.data.materials[0] = M.gather_cloth(f, GRAY, 13)


# ===== 裾飾りと腰の切り替え =====
# {
#   "責務": {"hem_frill": "裾に白いひだ飾りを付ける"},
#   "処理": ["裾の上の輪を取る", "短いひだ布を垂らす"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def hem_frill(f):
    # 裾の少し上を一周する点を取り、そこから短いひだ布を垂らす
    pts, outs = C.ring_on(f, C.pick(f, "skirt", "hem"), f.z(0.292), 0.003, n=144)
    under = P.tree_of(C.pick(f, "skirt", "hem"))
    rows = P.flounce_rows(f, pts, outs, 0.062, 0.34, 0.010, 30, under)
    P.flounce(f, "hemfrill", rows, WHITE, C.skirt_w(f), 30, edge=LINE, seam=WHITE)


# {
#   "責務": {"waist_seam": "ウエストの切り替えに細い帯を巻く"},
#   "処理": ["同じ灰色の帯を一周させる", "帯を単色にする"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def waist_seam(f):
    C.band(f, "sash", C.pick(f, "body", "skirt"), 1.028, 1.052, T.shade_of(GRAY, 0.8),
           edge=T.shade_of(GRAY, 0.55), gap=0.0075)
    # 帯の塗りのむらは段に見えるので、単色にする
    for ob in f.coll.objects:
        if ob.name == f.prefix + "_sash":
            ob.data.materials[0] = f.mat(T.shade_of(GRAY, 0.8))


# ===== 付け襟 =====
# {
#   "責務": {"collar_lines": "付け襟の内周と波形の外周の線を作る"},
#   "処理": ["首の周りの内周を置く", "前は胸、横は肩、後ろは背中へ下がる外周を置く"],
#   "引数": {"f": "Fit", "n": "分割数"},
#   "戻り値": {"inner": "内周の点列", "outer": "外周の点列"}
# }
def collar_lines(f, n):
    inner, outer = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        # 首のまわりの内周。後ろ側 (c <= 0) は少し高くする
        s, c = math.sin(a), math.cos(a)
        inner.append(Vector((0.046 * s, f.neck_y + 0.048 * c, f.z(1.400 if c > 0 else 1.400 - 0.018 * c))))
        # 外周は波形 (scallop)。下がる量は前が大きく、後ろはやや小さく、横は肩の高さに残す
        scallop = 1 + 0.07 * abs(math.sin(a * 11))
        drop = (0.165 if c > 0 else 0.125) * abs(c) ** 1.3
        outer.append(Vector((0.112 * s * scallop, f.neck_y + 0.075 * c * scallop, f.z(1.425 - drop * scallop))))
    return inner, outer


# {
#   "責務": {"clear_front": "胸の谷の橋渡しに埋まらない位置まで襟の点を前へ出す"},
#   "処理": ["前側で胸の高さの点は胸の前面より前にする"],
#   "引数": {"f": "Fit", "body": "身頃", "p": "襟の点"},
#   "戻り値": {"p": "直した点"}
# }
def clear_front(f, body, p):
    # 前側で胸の高さにある点だけ調べ、胸の前面より後ろにあれば前へ出す
    if p.y > f.neck_y and f.z(1.17) < p.z < f.z(1.385):
        q = P.front_y(f, body, p.x, p.z, gap=0.012)
        if q and q.y > p.y:
            return Vector((p.x, q.y, p.z))
    return p


# {
#   "責務": {"back_point": "付け襟の後ろ側の点を背中の面に沿わせる"},
#   "処理": ["身頃と立ち襟の背面を調べる", "無い所は元の前後位置を使う"],
#   "引数": {"f": "Fit", "obs": "下の布の列", "p": "内周と外周の間の点", "gap": "浮き"},
#   "戻り値": {"p": "背中に沿わせた点"}
# }
def back_point(f, obs, p, gap):
    # 背面の位置が取れて首より後ろなら、その前後位置を使う
    q = P.face_point(f, obs, p.x, p.z, False, gap)
    y = q.y if q and q.y < f.neck_y else p.y
    return Vector((p.x, y, p.z))


# {
#   "責務": {"collar_rows": "付け襟の面を服の上に浮かせた格子にする"},
#   "処理": ["内周と外周の間を埋める", "肩は上から、胸と背中は前後から布に沿わせる"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"rows": "内から外への輪の列"}
# }
def collar_rows(f):
    # 布に沿わせる関数と、内周・外周の 132 点を用意する
    put = C.drape(f, C.pick(f, "body", "collar"))
    inner, outer = collar_lines(f, 132)
    # 後ろの点を沿わせる相手は、身頃と立ち襟
    body = [o for o in C.pick(f, "body") if o.name.endswith("_body")][0]
    behind = [body] + [o for o in C.pick(f, "collar") if o.name.endswith("_collar")]
    rows = []
    # 内周から外周へ 13 段。後ろ側は back_point、それ以外は布に沿わせてから胸の前へ出す
    for j in range(13):
        t = j / 12
        mixed = [(a.lerp(b, t), 0.0115 + 0.003 * t) for a, b in zip(inner, outer)]
        rows.append([back_point(f, behind, p, g) if p.y < f.neck_y - 0.022 else clear_front(f, body, put(p, g))
                     for p, g in mixed])
    return rows


# {
#   "責務": {"detached_collar": "縁にフリルの付いた白い付け襟を作る"},
#   "処理": ["面", "縁取り", "内側の飾り線", "外周の小さなフリル"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def detached_collar(f):
    # 格子に白い面を張る
    rows = collar_rows(f)
    f.grid("capecollar", rows, f.cloth(WHITE, (("grad", 0.5, 0.0, T.shade_of(WHITE), 0.3),), size=(256, 256)),
           "torso", 0.0009, part="collar")
    # 外周の中心から外向きを作り、縁の管、内側の飾り線 (10 段目)、小さなフリルを付ける
    edge = rows[-1]
    mid = sum(edge, Vector()) / len(edge)
    outs = [(p - mid).normalized() for p in edge]
    f.tube("capecollar_edge", edge, 0.0024, f.mat(LINE), "torso", closed=True, part="collar", line=0.0003)
    f.tube("capecollar_line", [p + Vector((0, 0, 0.002)) for p in rows[9]], 0.0012, f.mat(LINE), "torso",
           closed=True, part="collar", line=0)
    f.frill("capecollar_frill", edge, [(o + Vector((0, 0, -0.9))).normalized() for o in outs], outs, 0.013,
            f.mat(WHITE), "torso", pleats=66, part="collar")


# ===== 立ち襟と襟先 =====
# {
#   "責務": {"stand_rows": "前で左右に分かれる立ち襟の片側の格子点を作る"},
#   "処理": ["首のまわりに立ち上げる", "前の中央は低くして V 字の切れ込みにする", "上ほど少し開く"],
#   "引数": {"f": "Fit", "s": "左右"},
#   "戻り値": {"rows": "下から上への点列の列"}
# }
def stand_rows(f, s):
    # 首の輪を取る。立ち襟は 6 段 x 30 点
    low, _ = P.neck_ring(f, 1.412, 0.0, 72)
    rows = []
    for j in range(6):
        t = j / 5
        row = []
        for k in range(30):
            u = k / 29
            # a は前の中央の少し横から後ろの中央までの角度
            a = s * (0.07 + (math.pi - 0.07) * u)
            base = low[int(round(a / (2 * math.pi) * 72)) % 72]
            out = Vector((math.sin(a), math.cos(a), 0))
            # 半径は首より少し外で、上の段ほど開く
            r = max(math.hypot(base.x, base.y - f.neck_y), 0.036) + 0.009 + 0.007 * t ** 2
            h = 0.022 + 0.020 * T.smooth01(u / 0.28)                  # 前は低く、横で高くなる
            drop = 0.008 * (1 - T.smooth01(u / 0.35))                 # 前の襟先は下へ
            row.append(Vector((0, f.neck_y, f.z(1.408) - drop + h * t)) + out * r)
        rows.append(row)
    return rows


# {
#   "責務": {"stand_collar": "厚みのある白い立ち襟と上端のひだフリルを作る"},
#   "処理": ["1 枚の面を張る (裏打ちはしない)", "上下と前端を太い縁でつなぐ", "上端にフリル、下に影の線を付ける"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def stand_collar(f):
    white = f.cloth(WHITE, (("grad", 0.55, 0.0, T.shade_of(WHITE), 0.45),), size=(128, 128))
    # 左右それぞれに面を張る
    for s in (1, -1):
        rows = stand_rows(f, s)
        f.grid("standcollar", rows, white, "torso", 0.0010, loop=False, part="collar")
        # 前端と上端を太い縁でつなぎ、上端にひだフリルを付ける
        rim = [r[0] for r in rows] + rows[-1][1:]
        f.tube("standcollar_rim", rim, 0.0030, f.mat(WHITE), "torso", part="collar", line=0.0008)
        outs = [Vector((p.x, p.y - f.neck_y, 0)).normalized() for p in rows[-1]]
        f.frill("standcollar_frill", rows[-1], [o * 0.8 + Vector((0, 0, 1)) for o in outs], outs, 0.014,
                f.mat(WHITE), "torso", closed=False, pleats=17, part="collar")
        # 下の段に沿う影の線
        low = [p + Vector((p.x, p.y - f.neck_y, 0)).normalized() * 0.008 + Vector((0, 0, -0.002))
               for p in rows[0] if p.y > f.neck_y]                     # 影は前側だけ
        f.tube("standcollar_shadow", low, 0.0030, f.mat((108, 100, 136)), "torso", part="collar", line=0)


# {
#   "責務": {"collar_tips": "立ち襟の前の左右に下へ折れた尖った襟先を付ける"},
#   "処理": ["襟の前の下端から付け襟の上へ三角の面を張る", "縁と下の影を付ける"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def collar_tips(f):
    put = C.drape(f, [o for o in C.pick(f, "body", "collar") if o.name.endswith(("_body", "capecollar"))])
    white = f.cloth(WHITE, (("grad", 0.0, 1.0, T.shade_of(WHITE), 0.3),), size=(64, 64))
    for s in (1, -1):
        # root は襟の下端の 3 点、tip は下へ折れる先の点
        root = [Vector((s * x, 0.3, f.z(z))) for x, z in ((0.004, 1.401), (0.022, 1.406), (0.040, 1.412))]
        tip = Vector((s * 0.026, 0.3, f.z(1.372)))
        rows = []
        # 根元から先へ 7 段。下の段ほど少し浮かせる
        for j in range(7):
            t = j / 6
            line = [a.lerp(tip, t * 0.96) for a in root]
            rows.append([put(p, 0.010 + 0.004 * t) for p in f.V.resample(line, 9, False)])
        f.grid("collartip", rows, white, "torso", 0.0009, loop=False, part="collar")
        # 外周に縁を通し、少し下に影の線を置く
        edge = [r[0] for r in rows] + [r[-1] for r in rows[::-1]]
        f.tube("collartip_edge", edge, 0.0018, f.mat(LINE), "torso", part="collar", line=0.0006)
        f.tube("collartip_shadow", [p + Vector((0, -0.003, -0.0040)) for p in edge], 0.0024,
               f.mat((108, 100, 136)), "torso", part="collar", line=0)


# {
#   "責務": {"collar_step": "付け襟の外周の下に影の段を付けて厚みを出す"},
#   "処理": ["外周を少し下げた影色の管を置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def collar_step(f):
    # 外周の縁の管を取り出す。無ければ何もしない
    edge = [o for o in C.pick(f, "collar") if o.name.endswith("capecollar_edge")]
    if not edge:
        return
    n = 132
    # 管は 1 か所につき 8 頂点なので、平均して中心線の点に戻し、少し下げて影の管にする
    pts = [sum((v.co for v in edge[0].data.vertices[i * 8:i * 8 + 8]), Vector()) / 8 for i in range(n)]
    f.tube("capecollar_shadow", [p + Vector((0, 0.001, -0.0050)) for p in pts], 0.0030, f.mat((108, 100, 136)),
           "torso", closed=True, part="collar", line=0)


# ===== 後ろとボタン =====
# {
#   "責務": {"back_closure": "切り替え線、後ろ中心のボタン開き、腰のひも結びを作る"},
#   "処理": ["前後の切り替え線", "後ろのボタン開き", "腰の後ろでひもを結ぶ"],
#   "引数": {"f": "Fit", "top": "身頃"},
#   "戻り値": []
# }
def back_closure(f, top):
    # 濃い灰色の切り替え線と、後ろ中心のボタン 8 個
    line = T.shade_of(GRAY, 0.55)
    P.princess_seams(f, [top], 1.30, line)
    obs = [top] + [o for o in C.pick(f, "collar") if o.name.endswith("capecollar")]
    P.back_buttons(f, obs, 1.075, 1.385, 8, WHITE, line)
    # 腰帯の後ろの点が取れたら、ひもを結ぶ
    p = P.face_point(f, C.pick(f, "sash"), 0.0, f.z(1.040), False, 0.006)
    if p:
        T.bow(f, "waist_tie", p, 0.038, T.shade_of(GRAY, 0.8), normal=(0, -1, 0.1), tail=3.0)


# {
#   "責務": {"front_buttons": "付け襟の前に小さな包みボタンを並べる"},
#   "処理": ["襟の前面にボタンを置く"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def front_buttons(f):
    collar = [o for o in C.pick(f, "collar") if o.name.endswith("capecollar")]
    if collar:
        C.buttons(f, collar[0], 0.0, (1.352, 1.320, 1.288), 0.0050, LINE, gap=0.004)


# ===== 組み立て =====
# {
#   "責務": {"build": "付け襟のロングドレス一式を組み立てる"},
#   "処理": ["身頃", "スカート", "ひだ", "裾飾り", "腰の切り替え", "付け襟", "立ち襟", "後ろの閉じ", "靴下と靴"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def build(f):
    # ドレス本体
    top = bodice(f)
    long_skirt(f)
    skirt_folds(f)
    hem_frill(f)
    waist_seam(f)
    # 襟まわりと後ろ
    detached_collar(f)
    collar_step(f)
    stand_collar(f)
    collar_tips(f)
    front_buttons(f)
    back_closure(f, top)
    # 下着を隠す処理のあと、靴下と靴
    P.hide_bra(f, top)
    T.socks(f, WHITE, top_z=0.50)
    T.shoes(f, color=(96, 78, 86), sole_color=(62, 48, 56), style="strap", accent=(70, 56, 66), gloss=0.7)
