# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   apply: ease → hip_fit → wrinkle → move_edge → 胸元の張り → neckline
#   edge_paths は、縁に部品を置く側 (outfit_parts) が使う
#
# [対象の布を選ぶ]
#   in_group: 部品の分類が縁の分類に入るか調べる
#   is_trim: フリルや縁取りのオブジェクトかを調べる
#   _cloth_objs: 布のオブジェクトを集める
#   _tree: 複数オブジェクトの当たり判定を作る
#
# [襟ぐり]
#   _neck_curve: 前の襟ぐりの線の高さを返す関数を作る
#   _cut_above: 線より上の布を削り、境目の頂点を線にそろえる
#   _piping: 削った襟ぐりに縁の管を通す
#   _neck_top: 今の身頃の前の襟ぐりの高さを返す
#   _remove_collars: 元からある襟を外す (利用者が足した部品は残す)
#   _off_shoulder: 肩を出す波線で身頃と袖の上を削る
#   neckline: 襟ぐりの形・幅・深さを変える
#
# [襟の形]
#   shape_collar: 作った襟の高さ・幅・厚み・開き・重ねを変える
#   _open_front: 首の前を指定の角度だけ開ける
#
# [縁の位置]
#   _axis: 縁の分類ごとの、端へ向かう単位ベクトルを返す
#   _edge_limit: 端を縮めすぎる量を下限で止める
#   _attached: 縁の分類の布と、そこに付いた縁取りを集める
#   move_edge: 布の端を縮める・延ばす
#
# [ゆとり・腰・しわ]
#   ease: 服全体の体からの浮きを増減する
#   hip_fit: スカートの上側を腰に沿わせる、または離す
#   _relaxed: 縁を固定して頂点をならした位置を返す
#   wrinkle: しわの深さを変える
#
# [入口]
#   apply: 形の直しをまとめて適用する
#
# [縁の線の取り出し]
#   _chain: 境目の辺を1本の列にたどる
#   _loops: メッシュの縁をつながった列にする
#   edge_paths: 分類の布の縁のうち、指定の端にある列を返す
# ################################################################
# 衣装の「形の直し」の共通処理。襟ぐり、襟、布の端、ゆとり、腰への沿い方、しわ、胸元の張り、縁の位置を扱う。
# どの衣装にも同じ関数を使う。組み立てのたびに素の形へかけ直すので、何度変えても累積しない。
"""形の直し。設計の "shape" を受けて、組み立てた衣装のメッシュに適用する。

    shape = {"neck": {"style": "v", "width": 10, "depth": 3, "piping": true},
             "edges": {"skirt": -5, "body": 0, "sleeve": 2, "pants": 0, "socks": 0},   # cm (+ で延ばす)
             "ease": 3, "hipfit": 0.5, "wrinkle": 1.5, "bridge": 0.5}
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import garment_adjust as ga
import layers
import outfit_templates as T
from outfit_neck_limit import neck_bottom

NECK_STYLES = {"keep": "そのまま", "round": "丸", "square": "角", "v": "V", "offshoulder": "肩出し (波線)",
               "closed": "塞ぐ (立ち襟)"}
SKIRT_FLOOR = 0.80      # スカートの裾はこれより上げない (基準の体の m)
BODY_FLOOR = 1.10       # 上着の裾はこれより上げない
PANTS_FLOOR = 0.70      # ズボンの裾はこれより上げない
EDGE_GROUPS = {"body": "身頃の下端", "sleeve": "袖口", "skirt": "スカートの裾", "pants": "ズボンの裾", "socks": "靴下の口"}
CLOTH = ("body", "sleeve", "skirt", "hem", "hemline", "hip", "leg", "collar", "cuff", "sash",
         "apron", "trim")


# ================================================================ 対象の布を選ぶ
# {
#   "責務": {"in_group": "部品の分類が縁の分類に入るか調べる"},
#   "処理": ["分類ごとの部品名の先頭を調べる"],
#   "引数": {"o": "オブジェクト", "group": "body / sleeve / skirt / pants / socks / apron / collar"},
#   "戻り値": {"hit": "入れば True"}
# }
def in_group(o, group):
    # 部位名の先頭の語で、調整の部位に当たるかを調べる
    part = o.get("part", "other")
    heads = {"sleeve": ("sleeve", "cuff"), "skirt": ("skirt", "hem"), "pants": ("leg",)}.get(group,
        (group,))
    return part.split("_")[0] in heads


# {
#   "責務": {"is_trim": "フリルや縁取りのオブジェクトかを調べる"},
#   "処理": ["名前の語を見る"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"trim": "縁取りなら True"}
# }
def is_trim(o):
    # 名前からレースや縁取りなどの飾りかを見分ける
    return any(w in o.name for w in ("frill", "lace", "edge", "pipe", "ruffle"))


# {
#   "責務": {"_cloth_objs": "布のオブジェクトを集める"},
#   "処理": ["布の分類で選ぶ (点で置いた部品は除く)"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"objs": "オブジェクトの列"}
# }
def _cloth_objs(f):
    # エディタの点の目印を除いた、布の部位だけを集める
    return [o for o in f.coll.objects
            if o.type == "MESH" and not o.get("oe_point")
                and o.get("part", "other").split("_")[0] in CLOTH]


# {
#   "責務": {"_tree": "複数オブジェクトの当たり判定を作る"},
#   "処理": ["頂点と面をつなぐ"],
#   "引数": {"objs": "オブジェクトの列"},
#   "戻り値": {"tree": "BVH 木。面が無ければ None"}
# }
def _tree(objs):
    verts, polys = [], []
    # 頂点番号をずらしながら 1 つの面の木にする
    for o in objs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys) if polys else None


# ================================================================ 襟ぐり
# ---------------------------------------------------------------- 襟ぐり
# {
#   "責務": {"_neck_curve": "前の襟ぐりの線の高さを返す関数を作る"},
#   "処理": ["形ごとに中央を最も低くする"],
#   "引数": {"style": "round / square / v", "half": "半分の幅 (m)", "bottom": "中央の高さ", "top": "端の高さ"},
#   "戻り値": {"curve": "x を受けて高さを返す関数 (幅の外は None)"}
# }
def _neck_curve(style, half, bottom, top):
    # {
    #   "責務": {"curve": "左右位置の襟ぐりの高さを返す"},
    #   "処理": ["幅の中の割合で形を作る"],
    #   "引数": {"x": "左右位置"},
    #   "戻り値": {"z": "高さ。幅の外は None"}
    # }
    def curve(x):
        t = abs(x) / half
        # 開き幅の外は切らない
        if t >= 1:
            return None
        # 形ごとに、中央 (0) から端 (1) への上がり方を変える
        if style == "v":
            k = t
        elif style == "round":
            k = 1 - math.sqrt(1 - t * t)
        else:
            k = max(t - 0.9, 0) * 10
        return bottom + (top - bottom) * k

    # x に対する切り取りの高さを返す関数を作る
    return curve


# {
#   "責務": {"_cut_above": "線より上の布を削り、境目の頂点を線にそろえる"},
#   "処理": ["全部が上の面を消す", "またぐ面の上の頂点を布の面に沿って線まで下げる"],
#   "引数": {"o": "オブジェクト", "limit": "頂点を受けて上限の高さ (対象外は None) を返す関数", "tree": "削る前の面"},
#   "戻り値": []
# }
def _cut_above(o, limit, tree):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    # 切り取り線より上の頂点を調べ、すべて上にある面を消す
    over = {v for v in bm.verts if limit(v.co) is not None and v.co.z > limit(v.co)}
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if all(v in over for v in x.verts)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    # 残った点は切り取り線の高さへ下ろし、元の面に乗せる
    for v in bm.verts:
        z = limit(v.co)
        if z is not None and v.co.z > z:
            hit = tree.find_nearest(Vector((v.co.x, v.co.y, z)))[0]
            v.co = Vector((hit.x, hit.y, z))
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


# {
#   "責務": {"_piping": "削った襟ぐりに縁の管を通す"},
#   "処理": ["線に沿う点を前または後ろから当てる", "管を作る"],
#   "引数": {"f": "Fit", "tree": "削る前の面", "xs": "左右位置の列", "line": "x を受けて高さを返す関数", "m": "材質", "front": "前側か", "name": "名前"},
#   "戻り値": []
# }
def _piping(f, tree, xs, line, m, front, name):
    s, pts = 1 if front else -1, []
    # 切り口の線に沿って表面の点を拾う
    for x in xs:
        z = line(x)
        if z is None:
            continue
        hit = tree.ray_cast(Vector((x, 0.7 * s, z - 0.001)), Vector((0, -s, 0)))[0]
        if hit is not None:
            pts.append(hit + Vector((0, 0.0012 * s, 0)))
    # 点が足りなければ作らない
    if len(pts) > 3:
        f.tube(name, pts, 0.0024, m, "torso", part="body", line=0.0004)


# {
#   "責務": {"_neck_top": "今の身頃の前の襟ぐりの高さを返す"},
#   "処理": ["中央の前側でいちばん高い点を取る"],
#   "引数": {"f": "Fit", "objs": "身頃のオブジェクト"},
#   "戻り値": {"z": "高さ。身頃が無ければ None"}
# }
def _neck_top(f, objs):
    # 中央の前側にある身頃の、いちばん高い点を襟ぐりの上端とする
    zs = [v.co.z for o in objs for v in o.data.vertices
          if abs(v.co.x) < 0.012 and v.co.y > f.cy + 0.02 and v.co.z < f.z(1.45)]
    return max(zs) if zs else None


# {
#   "責務": {"_remove_collars": "元からある襟を外す (利用者が足した部品は残す)"},
#   "処理": ["分類が襟かフードのオブジェクトを消す"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def _remove_collars(f):
    # エディタで置いた物は残して、型の襟とフードを消す
    for o in [o for o in f.coll.objects if o.get("part") in ("collar", "hood") and "oe_id" not in o]:
        bpy.data.objects.remove(o)


# {
#   "責務": {"_off_shoulder": "肩を出す波線で身頃と袖の上を削る"},
#   "処理": ["胴まわりと袖の付け根の上側を削る", "前後に波の縁を通す"],
#   "引数": {"f": "Fit", "line": "線の高さ", "tree": "削る前の面", "m": "縁の材質", "piping": "縁を付けるか"},
#   "戻り値": []
# }
def _off_shoulder(f, line, tree, m, piping):
    # 波形の線より上を切り落とす
    wave = lambda x: line + 0.006 * abs(math.sin(x * math.pi / 0.03))
    objs = [o for o in f.coll.objects
            if not o.get("oe_point") and o.get("part", "other").split("_")[0] in ("body", "sleeve",
                "strap")]
    for o in objs:
        _cut_above(o, lambda co: wave(co.x), tree)
    # 前後に縁取りを付ける
    if piping:
        xs = [0.13 * (i / 60 - 1) for i in range(121)]
        for front in (True, False):
            _piping(f, tree, xs, wave, m, front, f.prefix + "_offpipe%d" % front)


# {
#   "責務": {"neckline": "襟ぐりの形・幅・深さを変える"},
#   "処理": ["元の襟を外す", "深さは neck_bottom を通し、超えたら警告する", "線より上を削って縁を通す"],
#   "引数": {"f": "Fit", "spec": "{style, width cm, depth cm, piping, color}", "warn": "警告の列"},
#   "戻り値": []
# }
def neckline(f, spec, warn):
    # 知らない形や keep なら何もしない
    style = spec.get("style", "keep")
    if style not in ("round", "square", "v", "offshoulder"):
        return
    bodies = [o for o in f.coll.objects if o.get("part") == "body" and not o.get("oe_point")]
    top = _neck_top(f, bodies)
    if top is None:
        warn.append("身頃が無いので襟ぐりは変えられません")
        return
    # 深さは下限の処理を必ず通す
    bottom, max_cm, over = neck_bottom(f, top, spec.get("depth", 2.0))
    if over:
        warn.append("襟ぐりの深さは %.1f cm までです (胸の谷間が出ない位置)" % max_cm)
    # 元の襟を消してから切る
    _remove_collars(f)
    # width は cm の全幅なので半幅の m にする (最小 2cm)
    half = max(spec.get("width", 10.0) / 200, 0.02)
    tree = _tree(bodies)
    m = f.mat(tuple(spec.get("color") or (250, 250, 255)))
    if style == "offshoulder":
        _off_shoulder(f, bottom, tree, m, spec.get("piping", True))
        return
    # 前側だけを曲線で切る。肩ひもも同じ線で切る
    curve = _neck_curve(style, half, bottom, f.z(1.46))
    for o in bodies + [o for o in f.coll.objects if o.get("part") == "strap"]:
        _cut_above(o, lambda co: curve(co.x) if co.y > f.cy else None, tree)
    if spec.get("piping", True):
        _piping(f, tree, [half * (i / 30 - 1) * 0.995 for i in range(61)], curve, m, True,
                f.prefix + "_neckpipe")


# ================================================================ 襟の形
# ---------------------------------------------------------------- 襟の直し
# {
#   "責務": {"shape_collar": "作った襟の高さ・幅・厚み・開き・重ねを変える"},
#   "処理": ["首の軸のまわりの角度ごとに付け根を測る", "高さと幅を伸縮して外へ浮かせる", "前を開ける"],
#   "引数": {"f": "Fit", "objs": "襟のオブジェクト", "p": "{height 倍, width 倍, thick mm, gap 度, lift mm}"},
#   "戻り値": []
# }
def shape_collar(f, objs, p):
    centre = Vector((0, f.neck_y, 0))
    # 首の軸を中心にした極座標で扱う
    polar = lambda co: (math.atan2(co.x, co.y - centre.y), math.hypot(co.x, co.y - centre.y))
    base = {}                                    # 角度の区切りごとの付け根 (内側の半径, 下端の高さ)
    for o in objs:
        for v in o.data.vertices:
            a, r = polar(v.co)
            k = round(a * 12)
            # 区切りごとに、内側の半径と下端の高さを控える
            r0, z0 = base.get(k, (r, v.co.z))
            base[k] = (min(r, r0), min(v.co.z, z0))
    for o in objs:
        # 付け根を固定して、幅と高さを倍率で変え、厚みと持ち上げ (mm) を足す
        for v in o.data.vertices:
            a, r = polar(v.co)
            r0, z0 = base[round(a * 12)]
            r = r0 + (r - r0) * p.get("width", 1.0) + (p.get("thick", 0.0) + p.get("lift", 0.0)) / 1000
            z = z0 + (v.co.z - z0) * p.get("height", 1.0) + p.get("lift", 0.0) / 2000
            v.co = Vector((math.sin(a) * r, centre.y + math.cos(a) * r, z))
        _open_front(o, centre, math.radians(p.get("gap", 0.0)))


# {
#   "責務": {"_open_front": "首の前を指定の角度だけ開ける"},
#   "処理": ["前の中心に近い面を消す"],
#   "引数": {"o": "オブジェクト", "centre": "首の軸", "gap": "開く角度 (ラジアン)"},
#   "戻り値": []
# }
def _open_front(o, centre, gap):
    if gap <= 0:
        return
    # 前の開きの角度の中にある面を消す
    bm = bmesh.new()
    bm.from_mesh(o.data)
    gone = []
    # 前の中心からの角度で判定する
    for x in bm.faces:
        c = x.calc_center_median()
        # 中心角が開き幅の半分より小さい面を消す
        if abs(math.atan2(c.x, c.y - centre.y)) < gap / 2:
            gone.append(x)
    bmesh.ops.delete(bm, context="FACES", geom=gone)
    bm.to_mesh(o.data)
    bm.free()


# ================================================================ 縁の位置
# ---------------------------------------------------------------- 布の端を削る・延ばす
# {
#   "責務": {"_axis": "縁の分類ごとの、端へ向かう単位ベクトルを返す"},
#   "処理": ["袖は左右の外向き、靴下は上向き、他は下向き"],
#   "引数": {"group": "縁の分類", "side": "左右 (袖のみ)"},
#   "戻り値": {"u": "端へ向かう単位ベクトル"}
# }
def _axis(group, side):
    # 伸ばす向き。袖は左右の外、靴下は上、他は下
    if group == "sleeve":
        return Vector((side, 0, 0))
    return Vector((0, 0, 1 if group == "socks" else -1))


# {
#   "責務": {"_edge_limit": "端を縮めすぎる量を下限で止める"},
#   "処理": ["裾が下限より上がるなら量を直して警告する"],
#   "引数": {"f": "Fit", "group": "縁の分類", "end": "今の端の軸の値 (下向きなので高さの符号反転)", "d": "延ばす量 m", "warn": "警告の列"},
#   "戻り値": {"d": "直した量"}
# }
def _edge_limit(f, group, end, d, warn):
    # 下限の無い部位や、延ばす指定はそのまま
    floor = {"skirt": SKIRT_FLOOR, "body": BODY_FLOOR, "pants": PANTS_FLOOR}.get(group)
    if floor is None or d >= 0:
        return d
    # 縮めすぎて肌が出ないように下限で止める
    low = -max(f.z(floor) + end, 0.0)
    if d < low - 1e-4:
        warn.append("%sは %.1f cm までしか縮められません" % (EDGE_GROUPS[group], -low * 100))
    return max(d, low)


# {
#   "責務": {"_attached": "縁の分類の布と、そこに付いた縁取りを集める"},
#   "処理": ["分類の布を選ぶ", "布の近くにある縁取りを足す"],
#   "引数": {"f": "Fit", "group": "縁の分類"},
#   "戻り値": {"main": "布", "extra": "縁取り"}
# }
def _attached(f, group):
    # 対象の部位の本体と、その近くに付いている飾りを集める
    main = [o for o in f.coll.objects if o.type == "MESH" and not o.get("oe_point")
            and in_group(o, group)]
    tree = _tree(main)
    extra = []
    for o in f.coll.objects:
        if tree is None or o in main or o.type != "MESH" or not is_trim(o):
            continue
        # 飾りの点から本体までの距離の中央値で判定する
        near = sorted((tree.find_nearest(v.co)[3] or 0.0) for v in o.data.vertices)
        if near[len(near) // 2] < 0.035:
            extra.append(o)
    return main, extra


# {
#   "責務": {"move_edge": "布の端を縮める・延ばす"},
#   "処理": ["端の位置を測る", "端の手前の帯だけをなめらかに移動する"],
#   "引数": {"f": "Fit", "group": "縁の分類", "cm": "延ばす量 (負で縮める)", "warn": "警告の列"},
#   "戻り値": []
# }
def move_edge(f, group, cm, warn):
    main, extra = _attached(f, group)
    if not main or not cm:
        return
    # 袖は左右別々に処理する
    for side in ((1, -1) if group == "sleeve" else (0,)):
        u = _axis(group, side)
        mine = lambda co: not side or co.x * side > 0
        ends = [v.co.dot(u) for o in main for v in o.data.vertices if mine(v.co)]
        if not ends:
            continue
        # 軸の向きの端を調べる
        end = max(ends)
        d = _edge_limit(f, group, end, cm / 100, warn)
        span = max(0.12, 2.5 * abs(d))           # 縮める時に折り返らない幅
        # 端に近いほど大きく動かし、なめらかにつなぐ
        for o in main + extra:
            for v in o.data.vertices:
                if mine(v.co):
                    k = T.smooth01((v.co.dot(u) - (end - span)) / span)
                    v.co = v.co + u * (d * k)
            o.data.update()


# ================================================================ ゆとり・腰・しわ
# ---------------------------------------------------------------- ゆとり・腰・しわ
# {
#   "責務": {"ease": "服全体の体からの浮きを増減する"},
#   "処理": ["肌の最寄り点から外向きに動かす", "肌より内側へは入れない"],
#   "引数": {"f": "Fit", "skin": "肌の当たり判定", "mm": "増やす量 (負で体に寄せる)"},
#   "戻り値": []
# }
def ease(f, skin, mm):
    for o in _cloth_objs(f):
        for v in o.data.vertices:
            # 肌から浮いている頂点だけを、浮き量を mm だけ変える。最低 1mm は残す
            gap, loc, _ = ga._gap(skin, v.co)
            if gap is None or gap <= 1e-6:
                continue
            v.co = loc + (v.co - loc).normalized() * max(gap + mm / 1000, 0.001)
        o.data.update()


# {
#   "責務": {"hip_fit": "スカートの上側を腰に沿わせる、または離す"},
#   "処理": ["腰に近いほど強く、肌の 4mm 外へ水平に寄せる"],
#   "引数": {"f": "Fit", "skin": "肌の当たり判定", "amount": "-1 (離す) 〜 1 (沿わせる)"},
#   "戻り値": []
# }
def hip_fit(f, skin, amount):
    # 腰 (1.04) で効かず、下へ行くほど効く重み
    top, low = f.z(1.04), f.z(0.78)
    for o in [o for o in f.coll.objects if in_group(o, "skirt") and not o.get("oe_point")]:
        for v in o.data.vertices:
            w = T.smooth01((v.co.z - low) / (top - low))
            gap, loc, _ = ga._gap(skin, v.co)
            if gap is None or not w:
                continue
            # 水平方向の浮きが 4mm を超える分を amount の割合で詰める
            away = Vector((v.co.x - loc.x, v.co.y - loc.y, 0))
            if away.length > 0.004:
                v.co -= away.normalized() * ((away.length - 0.004) * amount * w)
        o.data.update()


# {
#   "責務": {"_relaxed": "縁を固定して頂点をならした位置を返す"},
#   "処理": ["隣の平均を繰り返し取る"],
#   "引数": {"free": "動かす頂点", "times": "回数"},
#   "戻り値": {"pos": "{頂点: ならした座標}"}
# }
def _relaxed(free, times=6):
    pos = {}
    # 縁を除く頂点を、隣の平均へ何度か寄せた位置を求める
    for _ in range(times):
        new = {v: sum((pos.get(e.other_vert(v), e.other_vert(v).co) for e in v.link_edges), Vector())
               / max(len(v.link_edges), 1) for v in free}
        pos = new
    return pos


# {
#   "責務": {"wrinkle": "しわの深さを変える"},
#   "処理": ["ならした形との差を倍率で掛ける", "肌に埋めない"],
#   "引数": {"f": "Fit", "skin": "肌の当たり判定", "k": "倍率 (0=しわ無し、1=そのまま)"},
#   "戻り値": []
# }
def wrinkle(f, skin, k):
    for o in [o for o in _cloth_objs(f) if o.get("part", "other").split("_")[0] in
              ("body", "sleeve", "skirt", "hem", "hip", "leg") and not is_trim(o)]:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        # ならした形との差を k 倍して、しわを強めたり弱めたりする
        for v, soft in _relaxed([v for v in bm.verts if not v.is_boundary]).items():
            p = soft + (v.co - soft) * k
            # 肌に 1mm より近づいた点は外へ出す
            gap, loc, nor = ga._gap(skin, p)
            v.co = loc + nor * 0.001 if gap is not None and gap < 0.001 else p
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()


# ================================================================ 入口
# {
#   "責務": {"apply": "形の直しをまとめて適用する"},
#   "処理": ["ゆとり、腰、しわ、端、胸元の張り、襟ぐりの順に呼ぶ"],
#   "引数": {"f": "Fit", "shape": "指定の辞書", "warn": "警告の列"},
#   "戻り値": []
# }
def apply(f, shape, warn):
    if not shape:
        return
    # ゆとり、腰の沿わせ、しわ、縁の位置、胸元、襟ぐりの順にかける
    skin = layers.skin_tree(f.arm)
    if shape.get("ease"):
        ease(f, skin, shape["ease"])
    if shape.get("hipfit"):
        hip_fit(f, skin, shape["hipfit"])
    # しわは 1 が元のままなので、違うときだけかける
    if shape.get("wrinkle", 1.0) != 1.0:
        wrinkle(f, skin, shape["wrinkle"])
    for group, cm in shape.get("edges", {}).items():
        # 腰の沿わせ、しわ、縁の順。縁は形が整ってから動かす
        move_edge(f, group, cm, warn)
    a = shape.get("bridge", 0.0)
    if a:                                    # 標準の谷渡しより広い範囲を平らに張る
        T.bridge_chest([o for o in f.coll.objects if o.get("part") == "body"],
                       f.z(1.19 - 0.05 * a), f.z(1.32 + 0.03 * a), f.cy)
    neckline(f, shape.get("neck", {}), warn)


# ================================================================ 縁の線の取り出し
# ---------------------------------------------------------------- 任意の縁の位置
# {
#   "責務": {"_chain": "境目の辺を1本の列にたどる"},
#   "処理": ["端の頂点から次の境目の辺を順に取る"],
#   "引数": {"left": "まだ使っていない境目の辺 (使った分は除く)"},
#   "戻り値": {"chain": "頂点の列", "closed": "一周したか"}
# }
def _chain(left):
    # 縁の辺を 1 本ずつたどってつなぐ。始点に戻れば閉じた輪
    e = left.pop()
    chain = [e.verts[0], e.verts[1]]
    while True:
        nxt = next((x for x in chain[-1].link_edges if x in left), None)
        # 次の辺が無くなれば、開いた線として終わる
        if nxt is None:
            return chain, False
        # 通った辺は二度使わない
        left.remove(nxt)
        v = nxt.other_vert(chain[-1])
        if v == chain[0]:
            return chain, True
        chain.append(v)


# {
#   "責務": {"_loops": "メッシュの縁をつながった列にする"},
#   "処理": ["境目の辺をたどる", "各点に布の続きの向きを付ける"],
#   "引数": {"o": "オブジェクト"},
#   "戻り値": {"loops": "([(点, 布の向き)], 閉じているか) の列"}
# }
def _loops(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    # 片側にしか面の無い辺を縁とする
    left = {e for e in bm.edges if e.is_boundary}
    loops = []
    while left:
        chain, closed = _chain(left)
        pts = []
        # 各点で、内側の点から外へ向かう向きを求める
        for v in chain:
            inner = [x.other_vert(v).co for x in v.link_edges if not x.is_boundary]
            d = v.co - sum(inner, Vector()) / len(inner) if inner else Vector((0, 0, -1))
            pts.append((v.co.copy(), d.normalized()))
        # 短すぎる縁は無視する
        if len(pts) >= 6:
            loops.append((pts, closed))
    bm.free()
    return loops


# {
#   "責務": {"edge_paths": "分類の布の縁のうち、指定の端にある列を返す"},
#   "処理": ["分類の布の縁を集める", "端に最も寄った列を左右ごとに選ぶ"],
#   "引数": {"f": "Fit", "group": "縁の分類", "end": "bottom (裾・袖口) / top (襟ぐり・口)"},
#   "戻り値": {"paths": "(点の列, 布の向きの列, 外向きの列, 閉じているか) の列"}
# }
def edge_paths(f, group, end):
    # 対象の部位の布の縁をすべて集める
    loops = [lp for o in f.coll.objects
             if o.type == "MESH" and not o.get("oe_point") and in_group(o, group) and not is_trim(o)
             for lp in _loops(o)]
    mean = lambda lp, i: sum(p[i] for p, _ in lp[0]) / len(lp[0])
    out = []
    for side in ((1, -1) if group in ("sleeve", "pants", "socks") else (0,)):
        mine = [lp for lp in loops if not side or mean(lp, 0) * side > 0]
        if not mine:
            continue
        # 上端か下端の指定に合う輪を選ぶ
        sign = 1 if end == "bottom" else -1
        if group == "sleeve":
            pts, closed = max(mine, key=lambda lp: mean(lp, 0) * side * sign)
        else:
            pts, closed = max(mine, key=lambda lp: -mean(lp, 2) * sign)
        # 輪の中心から外向きの向きも求めて返す
        c = sum((p for p, _ in pts), Vector()) / len(pts)
        radial = [(p - c - d * (p - c).dot(d)).normalized() for p, d in pts]
        out.append(([p for p, _ in pts], [d for _, d in pts], radial, closed))
    return out
