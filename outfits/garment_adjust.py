# 衣装の部位ごとの「長さ」と「高さ」を調整する (どの衣装でも使える共通処理)。
# 長さは布の表面に沿った実寸 cm。体型や身長を変えても指定の cm を保つ。
"""部位ごとの長さと高さの調整。

    import garment_adjust as ga
    coll = bpy.data.collections["outfit_maid"]
    ga.groups(coll)                                  # この衣装にある部位
    ga.measure(arm, coll, "sleeve_L")                # 今の布の長さ (cm)
    ga.set_values(arm, coll, "sleeve_L", length=20)  # 布の長さを 20cm に (付け根は固定)
    ga.set_values(arm, coll, "body", height=2)       # 肩から腰までの部位を 2cm 上へ
    ga.clear(coll); ga.fit(arm)                      # 作った時の長さに戻す

長さの指定が無い部位は、衣装を作った時 (素の体型) の実寸を保つ。
調整は体型で変形した形に毎回かけ直す。素の形 (vrb_base) は書き換えないので、何度変えても累積しない。
指定はコレクションの coll["adjust"] に入り、blend に保存され、作り直しても残る。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import kit_config
import outfit_decor as D
import vr_body as vb

CONFIG = kit_config.load(os.path.join(os.path.dirname(ROOT), "kit", "dressup_config.json"), ("ADJUST",))["ADJUST"]
PREFIX = "outfit_"
# 部位ごとの扱い。up: 下から上へ伸びる、root: 伸び縮みの固定位置にする骨、keep: 付け根側の変えない割合
SPECS = {
    "sleeve_L": {"side": -1}, "sleeve_R": {"side": 1},
    "body": {"root": "J_Bip_C_UpperChest"},
    "skirt": {"keep": 0.4}, "apron": {}, "pants": {}, "sash": {},
    "socks": {"up": True, "root": "J_Bip_R_Foot"},
    "collar": {"root": "J_Bip_C_Neck", "both": True},
    "shoes": {"fixed": True}, "hat": {"fixed": True}, "bag": {"fixed": True},
}
WITH_BODY = ("collar", "sleeve_L", "sleeve_R")      # 身頃に縫い付けてあるので身頃の高さにも付いていく
ONLY = {"cuff": ("sleeve_L", "sleeve_R"), "lining": ("skirt", "apron")}
RIGID = 0.35            # 部位の長さに対してこれより短い飾りは、形を保って移動する
THIN = 0.05             # ただし軸方向にこれより長い物 (スカートの段など) は伸び縮みさせる (m)
TOL = 0.0015            # 長さがこの誤差 (m) 以内なら合っているとみなす
TOUCH = 0.015           # 飾りが部位や他の飾りに触れているとみなす距離 (m)
ATTACH = 0.07           # 飾りが部位に付いているとみなす距離の上限 (m)
CLEAR = 0.004           # 元のすき間が分からない布と肌のすき間 (m)
LOOSE = 0.012           # 肌に当たった布で保つ元のゆとりの上限 (m)


# ---------------------------------------------------------------- 部位の分類
# {
#   "責務": {"group_of": "part 属性から調整の部位を決める"},
#   "処理": ["左右の袖、ズボン、靴下などをまとめる"],
#   "引数": {"part": "オブジェクトの part 属性"},
#   "戻り値": {"group": "部位名。親に付いていく飾りなら None"}
# }
def group_of(part):
    if part in ("sleeve_L", "sleeve_R", "body", "skirt", "apron", "sash", "hat", "bag"):
        return part
    if part == "hip" or part.startswith("leg_"):
        return "pants"
    if part in ("collar", "hood"):
        return "collar"
    if part.startswith("socks"):
        return "socks"
    if part.startswith("shoes") or part == "sole":
        return "shoes"
    return None


# {
#   "責務": {"groups": "衣装にある調整できる部位を返す"},
#   "処理": ["メッシュの部位を集め、設定の並び順にする"],
#   "引数": {"coll": "衣装のコレクション"},
#   "戻り値": {"names": "部位名の一覧"}
# }
def groups(coll):
    have = {group_of(o.get("part", "other")) for o in coll.objects if o.type == "MESH"}
    return [g for g in CONFIG["groups"] if g in have]


# ---------------------------------------------------------------- 指定の記録
# {
#   "責務": {"values": "衣装に記録した指定を返す"},
#   "処理": ["coll の記録を読む"],
#   "引数": {"coll": "衣装のコレクション"},
#   "戻り値": {"values": "{部位: {length: cm, height: cm}}"}
# }
def values(coll):
    return json.loads(coll.get("adjust", "{}"))


# {
#   "責務": {"store": "部位の指定を記録する (形はまだ変えない)"},
#   "処理": ["設定の範囲と 0.01cm 刻みに丸めて重ねる"],
#   "引数": {"coll": "衣装のコレクション", "group": "部位名", "length": "布の長さ cm", "height": "上下の移動 cm"},
#   "戻り値": [],
#   "エラー": { "KeyError": "知らない部位名" }
# }
def store(coll, group, length=None, height=None):
    if group not in CONFIG["groups"]:
        raise KeyError("調整できる部位ではありません: %s" % group)
    data = values(coll)
    for name, v in (("length", length), ("height", height)):
        if v is not None:
            lo, hi = CONFIG[name]
            data.setdefault(group, {})[name] = round(min(max(float(v), lo), hi), 2)
    coll["adjust"] = json.dumps(data)


# {
#   "責務": {"clear": "指定を消して作った時の長さと高さに戻す (形は fit で反映)"},
#   "処理": ["部位と項目で絞って消す"],
#   "引数": {"coll": "衣装のコレクション", "group": "部位名。省くと全部", "name": "length か height。省くと両方"},
#   "戻り値": []
# }
def clear(coll, group=None, name=None):
    data = values(coll)
    for g in list(data):
        if group in (None, g):
            for n in ("length", "height"):
                if name in (None, n):
                    data[g].pop(n, None)
    coll["adjust"] = json.dumps({g: v for g, v in data.items() if v})


# {
#   "責務": {"set_values": "部位の長さと高さを指定して形に反映する"},
#   "処理": ["記録する", "形を合わせ直す"],
#   "引数": {"arm": "体の骨", "coll": "衣装のコレクション", "group": "部位名", "length": "布の長さ cm", "height": "上下の移動 cm"},
#   "戻り値": []
# }
def set_values(arm, coll, group, length=None, height=None):
    store(coll, group, length, height)
    fit(arm, [coll])


# ---------------------------------------------------------------- 調整前の形の退避
# {
#   "責務": {"_layers": "頂点と表情キーの座標データを名前つきで返す"},
#   "処理": ["頂点を先頭にしてキーを並べる"],
#   "引数": {"me": "メッシュ"},
#   "戻り値": {"layers": "(属性名の末尾, 座標データ) の一覧"}
# }
def _layers(me):
    keys = me.shape_keys.key_blocks if me.shape_keys else []
    return [("", me.vertices)] + [(str(i), k.data) for i, k in enumerate(keys)]


# {
#   "責務": {"release": "調整した形を調整前に戻す (座標を記録・編集する前に呼ぶ)"},
#   "処理": ["今の形が調整の結果のままなら退避した形を書き戻す", "体型変形で書き直された形はそのままにする"],
#   "引数": {"objs": "オブジェクトの列"},
#   "戻り値": []
# }
def release(objs):
    for o in objs:
        me = o.data if o.type == "MESH" else None
        if not me or "adj_out" not in me.attributes:
            continue
        n = len(me.vertices)
        if np.abs(vb._coords(me.vertices, n) - vb._get(me, "adj_out")).max(initial=0) < 1e-6:
            for tag, data in _layers(me):
                data.foreach_set("co", vb._get(me, "adj_src" + tag).astype(np.float32).ravel())
        for name in [a.name for a in me.attributes if a.name.startswith(("adj_src", "adj_out"))]:
            me.attributes.remove(me.attributes[name])
        me.update()


# {
#   "責務": {"_write": "調整した座標を書き、調整前の形を退避する"},
#   "処理": ["調整前を保存する", "移動量を頂点と表情キーに足す", "結果を控える"],
#   "引数": {"o": "オブジェクト", "delta": "頂点ごとの移動量"},
#   "戻り値": []
# }
def _write(o, delta):
    me = o.data
    for tag, data in _layers(me):
        co = vb._coords(data, len(me.vertices))
        vb._put(me, "adj_src" + tag, co)
        data.foreach_set("co", (co + delta).astype(np.float32).ravel())
    vb._put(me, "adj_out", vb._coords(me.vertices, len(me.vertices)))
    me.update()


# ---------------------------------------------------------------- 長さの測定
# {
#   "責務": {"_co": "調整前の頂点座標を返す"},
#   "処理": ["素の体型を指定されて記録があれば vrb_base、それ以外は今の形"],
#   "引数": {"o": "オブジェクト", "plain": "素の体型の形を使うか"},
#   "戻り値": {"co": "(N,3) の配列"}
# }
def _co(o, plain=False):
    me = o.data
    if plain and "vrb_base" in me.attributes:
        return vb._get(me, "vrb_base").astype(float)
    return vb._coords(me.vertices, len(me.vertices)).astype(float)


# {
#   "責務": {"_axis": "部位が伸びる向きを返す"},
#   "処理": ["袖は腕の外向き、靴下は上向き、他は下向き"],
#   "引数": {"group": "部位名"},
#   "戻り値": {"u": "単位ベクトル"}
# }
def _axis(group):
    spec = SPECS[group]
    if "side" in spec:
        return np.array([spec["side"], 0.0, 0.0])
    return np.array([0.0, 0.0, 1.0 if spec.get("up") else -1.0])


# {
#   "責務": {"_frame": "部位の向き・付け根・全体の長さを求める"},
#   "処理": ["軸方向の範囲を求める", "付け根の骨か変えない割合で固定位置を決める"],
#   "引数": {"arm": "体の骨", "group": "部位名", "coords": "部位のメッシュの座標の一覧", "plain": "素の体型の骨を使うか"},
#   "戻り値": {"u": "向き", "start": "付け根側の端", "root": "伸び縮みさせない境目", "ext": "軸方向の長さ"}
# }
def _frame(arm, group, coords, plain=False):
    u, spec = _axis(group), SPECS[group]
    s = np.concatenate([c @ u for c in coords])
    start, end = float(s.min()), float(s.max())
    root = start + spec.get("keep", 0.0) * (end - start)     # 腰回りは形を変えずに先だけ伸び縮み
    if "root" in spec:
        b = arm.data.bones[spec["root"]]
        head = b["vrb_head"] if plain and "vrb_head" in b else b.head_local
        root = min(max(float(np.dot(np.array(head), u)), start), end - 0.02)
    return u, start, root, max(end - start, 1e-4)


# {
#   "責務": {"_profile_length": "一方向の断面の列から表面に沿う長さを求める"},
#   "処理": ["軸方向に区切って中心を取る", "両端を足して折れ線の長さを測る"],
#   "引数": {"s": "軸方向の位置", "r": "軸からの距離"},
#   "戻り値": {"length": "長さ m"}
# }
def _profile_length(s, r):
    lo, hi = s.min(), s.max()
    bins = np.minimum(((s - lo) / max(hi - lo, 1e-6) * 12).astype(int), 11)
    pts = [(s[bins == i].mean(), r[bins == i].mean()) for i in range(12) if (bins == i).any()]
    pts = np.array([(lo, pts[0][1])] + pts + [(hi, pts[-1][1])])
    return float(np.hypot(*np.diff(pts, axis=0).T).sum())


# {
#   "責務": {"_surface_length": "布の表面に沿った長さを測る"},
#   "処理": ["軸のまわりを8方向に分ける", "方向ごとに測る", "胴は前と後ろの平均、他は中央値を返す"],
#   "引数": {"co": "布の座標", "group": "部位名", "root": "付け根の境目 (靴下はここから測る)"},
#   "戻り値": {"length": "長さ m"}
# }
def _surface_length(co, group, root):
    u = _axis(group)
    if SPECS[group].get("up"):                      # 靴下は足先を含めず足首から測る
        co = co[co @ u >= root - 0.005]
    s = co @ u
    q = co - np.outer(s, u)
    q -= (q.max(0) + q.min(0)) / 2                  # 断面の中心
    a, b = (q[:, 1], q[:, 2]) if "side" in SPECS[group] else (q[:, 0], q[:, 1])
    r = np.hypot(a, b)
    sector = np.round(np.arctan2(b, a) / (np.pi / 4)).astype(int) % 8
    found = {k: _profile_length(s[sector == k], r[sector == k]) for k in range(8) if (sector == k).sum() > 3}
    if not found:
        return _profile_length(s, r)
    if group == "body":                             # 肩から腰まで: 前 (+Y) と後ろを測る
        front = [found[k] for k in (2, 6) if k in found]
        if front:
            return float(np.mean(front))
    return float(np.median(list(found.values())))


# {
#   "責務": {"_cloth": "長さを測る主な布を選ぶ"},
#   "処理": ["部位の長さの半分以上あるメッシュを残す", "ズボンは脚だけを見る"],
#   "引数": {"objs": "部位のオブジェクト", "coords": "それぞれの座標", "group": "部位名"},
#   "戻り値": {"coords": "布の座標の一覧"}
# }
def _cloth(objs, coords, group):
    if group == "pants":
        legs = [c for o, c in zip(objs, coords) if o.get("part", "").startswith("leg_")]
        objs, coords = objs if not legs else [None] * len(legs), legs or coords
    u = _axis(group)
    ext = [np.ptp(c @ u) for c in coords]
    return [c for c, e in zip(coords, ext) if e >= 0.5 * max(ext) and len(c)]


# {
#   "責務": {"_length_of": "部位の布の長さを測る"},
#   "処理": ["主な布ごとに測って平均する (左右の脚や靴下は1枚ずつ)"],
#   "引数": {"clothes": "布の座標の一覧", "group": "部位名", "root": "付け根の境目"},
#   "戻り値": {"length": "長さ m"}
# }
def _length_of(clothes, group, root):
    biggest = max(len(c) for c in clothes)
    return float(np.mean([_surface_length(c, group, root) for c in clothes if len(c) >= 0.5 * biggest]))


# {
#   "責務": {"_members": "衣装の部位ごとのオブジェクトと、付いていく飾りを分ける"},
#   "処理": ["part 属性で分ける"],
#   "引数": {"coll": "衣装のコレクション"},
#   "戻り値": {"main": "{部位: オブジェクトの一覧}", "rest": "飾りの一覧"}
# }
def _members(coll):
    main, rest = {}, []
    for o in coll.objects:
        if o.type != "MESH" or not len(o.data.vertices):
            continue
        g = group_of(o.get("part", "other"))
        if g:
            main.setdefault(g, []).append(o)
        else:
            rest.append(o)
    return main, rest


# {
#   "責務": {"measure": "部位の布の長さ (cm) を返す"},
#   "処理": ["今の形か、素の体型で作った時の形で測る"],
#   "引数": {"arm": "体の骨", "coll": "衣装のコレクション", "group": "部位名", "natural": "素の体型で作った時の長さを返すか"},
#   "戻り値": {"length": "cm。部位が無ければ None"}
# }
def measure(arm, coll, group, natural=False):
    objs = _members(coll)[0].get(group)
    if not objs or SPECS[group].get("fixed"):
        return None
    coords = [_co(o, natural) for o in objs]
    _, _, root, _ = _frame(arm, group, coords, natural)
    return _length_of(_cloth(objs, coords, group), group, root) * 100


# ---------------------------------------------------------------- 肌との当たり
# {
#   "責務": {"_skin_tree": "今の体型の肌の当たり判定を作る"},
#   "処理": ["vr_body が覚えている肌の三角形を今の座標で使う"],
#   "引数": {"arm": "体の骨"},
#   "戻り値": {"tree": "BVH 木。肌が無ければ None"}
# }
def _skin_tree(arm):
    body = bpy.data.objects.get("Body")
    if not body or not arm.get("vrb"):
        return None
    tris = vb._info(arm)["skin"]["Body"][0]
    return BVHTree.FromPolygons(_co(body).tolist(), tris.tolist())


# {
#   "責務": {"_under": "下着が肌からどれだけ浮いているかを点ごとに覚える"},
#   "処理": ["下着の頂点を集める", "肌との距離を添えて KD 木にする"],
#   "引数": {"tree": "肌の当たり判定"},
#   "戻り値": {"kd": "下着の頂点の KD 木。無ければ None", "gaps": "頂点ごとの肌からの距離"}
# }
def _under(tree):
    coll = bpy.data.collections.get("underwear")
    pts = [v.co for o in (coll.objects if coll else []) if o.type == "MESH" for v in o.data.vertices]
    if tree is None or not pts:
        return None, []
    kd, gaps = KDTree(len(pts)), []
    for i, p in enumerate(pts):
        kd.insert(p, i)
        gaps.append(max(_gap(tree, p)[0] or 0.0, 0.0))
    kd.balance()
    return kd, gaps


# {
#   "責務": {"_gap": "点と肌の距離を符号つきで返す"},
#   "処理": ["最寄りの面を探す", "内側なら負にする"],
#   "引数": {"tree": "肌の当たり判定", "p": "点"},
#   "戻り値": {"gap": "距離 (遠ければ None)", "loc": "最寄り点", "nor": "面の法線"}
# }
def _gap(tree, p):
    loc, nor, _, dist = tree.find_nearest(Vector(p), 0.08)
    if loc is None:
        return None, None, None
    return (dist if (Vector(p) - loc).dot(nor) >= 0 else -dist), loc, nor


# {
#   "責務": {"_clear_body": "動かした布が肌に埋まらないようにする"},
#   "処理": ["元は肌の外にあった頂点を調べる", "靴下は元のすき間を保つ", "他は肌と下着に埋まる分だけ外へ出す"],
#   "引数": {"skin": "肌の当たり判定と下着 (tree, kd, gaps)", "old": "元の座標", "new": "動かした座標", "keep": "元のすき間を保つか"},
#   "戻り値": {"new": "直した座標"}
# }
def _clear_body(skin, old, new, keep):
    tree, kd, gaps = skin
    if tree is None:
        return new
    for i in np.nonzero(np.abs(new - old).max(1) > 1e-5)[0]:
        g0 = _gap(tree, old[i])[0]
        if g0 is not None and g0 < 0:
            continue                                # もともと中に入っている折り返しはそのまま
        g1, loc, nor = _gap(tree, new[i])
        if g1 is None:
            continue
        if keep and g0 is not None:
            new[i] = loc + nor * g0
            continue
        want = min(g0 or CLEAR, LOOSE)             # 元のゆとりを上限まで保つ
        if kd:                                      # 下着がある所はその上に出す
            near = [gaps[j] for _, j, _ in kd.find_range(loc, 0.02)]
            if near:
                want = max(want, min(max(near), 0.02) + 0.003)
        if g1 < want:
            new[i] = loc + nor * want
    return new


# ---------------------------------------------------------------- 形の計算
# {
#   "責務": {"_stretch": "軸方向の位置を付け根より先だけ伸び縮みさせる量を返す"},
#   "処理": ["境目からの距離に倍率の差を掛ける", "襟は境目の両側を伸ばす"],
#   "引数": {"s": "軸方向の位置", "root": "境目", "k": "倍率", "both": "両側を伸ばすか"},
#   "戻り値": {"ds": "軸方向の移動量"}
# }
def _stretch(s, root, k, both):
    d = s - root
    return (k - 1) * (d if both else np.maximum(d, 0))


# {
#   "責務": {"_shape": "部位の倍率と高さから移動後の座標を作る"},
#   "処理": ["短い飾りは形を保って移し、長いものは伸び縮みさせる", "高さを足して床より下げない"],
#   "引数": {"co": "元の座標", "plan": "部位の動かし方"},
#   "戻り値": {"new": "移動後の座標"}
# }
def _shape(co, plan):
    u, _, root, ext = plan["frame"]
    s = co @ u
    both = SPECS[plan["group"]].get("both", False)
    if np.ptp(s) < min(RIGID * ext, THIN):
        ds = np.full(len(s), _stretch(s.mean(), root, plan["k"], both))
    else:
        ds = _stretch(s, root, plan["k"], both)
    new = co + np.outer(ds, u)
    new[:, 2] += plan["height"]
    new[:, 2] = np.maximum(new[:, 2], np.minimum(co[:, 2], 0.004))
    return new


# {
#   "責務": {"_solve": "布の長さが目標になる倍率と境目を求める"},
#   "処理": ["倍率を変えて形を作り、長さを測り直して寄せる", "境目より先だけで足りなければ付け根から縮める"],
#   "引数": {"plan": "部位の動かし方 (k と frame を書き換える)", "clothes": "布の座標の一覧", "target": "目標の長さ m", "skin": "肌の当たり判定と下着"},
#   "戻り値": []
# }
def _solve(plan, clothes, target, skin):
    group, keep = plan["group"], plan["group"] == "socks"
    hist = []
    for _ in range(12):
        shaped = [_clear_body(skin, c, _shape(c, plan), keep) for c in clothes]
        # 高さの移動は長さに含めない (靴下の測り始めは境目と一緒に動かす)
        root = plan["frame"][2] + plan["height"] * plan["frame"][0][2]
        got = _length_of(shaped, group, root)
        if abs(got - target) < TOL:
            return
        hist.append((plan["k"], got))
        k = plan["k"]
        if len(hist) > 1 and abs(hist[-1][1] - hist[-2][1]) > 1e-4:
            k += (target - got) * (hist[-1][0] - hist[-2][0]) / (hist[-1][1] - hist[-2][1])
        else:
            k *= target / max(got, 1e-4)
        u, start, root, ext = plan["frame"]
        if k < 0.3 and root > start:                # 境目より先が足りないので付け根から縮める
            plan["frame"], k, hist = (u, start, start, ext), 1.0, []
        plan["k"] = min(max(k, 0.05), 6.0)
    # 収束しなければ最も近かった倍率にする
    if hist:
        plan["k"] = min(hist, key=lambda h: abs(h[1] - target))[0]


# {
#   "責務": {"_plan": "1つの部位の動かし方を決める"},
#   "処理": ["高さを決める (襟と袖は身頃の分も足す)", "目標の長さ (指定か作った時の実寸) と今の長さを比べる", "違えば倍率を解く"],
#   "引数": {"arm": "体の骨", "coll": "衣装のコレクション", "group": "部位名", "objs": "部位のオブジェクト", "skin": "肌の当たり判定と下着"},
#   "戻り値": {"plan": "group、frame、k、height を持つ辞書"}
# }
def _plan(arm, coll, group, objs, skin):
    opts = values(coll).get(group, {})
    coords = [_co(o) for o in objs]
    height = opts.get("height", 0.0)
    if group in WITH_BODY:
        height += values(coll).get("body", {}).get("height", 0.0)
    plan = {"group": group, "frame": _frame(arm, group, coords), "k": 1.0, "height": height / 100}
    if SPECS[group].get("fixed"):
        return plan
    target = opts.get("length") or measure(arm, coll, group, natural=True)
    clothes = _cloth(objs, coords, group)
    if target and clothes and abs(_length_of(clothes, group, plan["frame"][2]) - target / 100) >= TOL:
        _solve(plan, clothes, target / 100, skin)
    return plan


# {
#   "責務": {"_kd": "点の KD 木を作る"},
#   "処理": ["点を入れて釣り合わせる"],
#   "引数": {"pts": "(N,3) の点"},
#   "戻り値": {"tree": "KD 木"}
# }
def _kd(pts):
    tree = KDTree(len(pts))
    for i, p in enumerate(pts):
        tree.insert(p, i)
    tree.balance()
    return tree


# {
#   "責務": {"_nearest_group": "飾りがいちばん近くで接する部位を返す"},
#   "処理": ["飾りの点から部位までの距離の下位 1 割を比べる (カフスは袖、裏地はスカートに限る)"],
#   "引数": {"o": "飾り", "trees": "{部位: KD 木の一覧}"},
#   "戻り値": {"dist": "距離 m。部位が無ければ無限大", "group": "部位名"}
# }
def _nearest_group(o, trees):
    allow = ONLY.get(o.get("part", "other").split("_")[0], ())
    names = [g for g in trees if g in allow] or list(trees)
    sample = _co(o)[::max(len(o.data.vertices) // 80, 1)]
    best = (float("inf"), "")
    for g in names:
        d = np.min([[t.find(p)[2] for p in sample] for t in trees[g]], axis=0)
        best = min(best, (float(np.percentile(d, 10)), g))
    return best


# {
#   "責務": {"_parents": "飾りがどの部位に付いているかを決める"},
#   "処理": ["部位に触れている飾りから順に付ける", "付いた飾りに触れる飾り (段の下のフリルなど) も同じ部位にする", "最後に少し浮いた飾りを付け、離れた物は対象にしない"],
#   "引数": {"main": "{部位: オブジェクトの一覧}", "rest": "飾りの一覧"},
#   "戻り値": {"pairs": "(飾り, 部位名) の一覧"}
# }
def _parents(main, rest):
    trees = {g: [_kd(np.vstack([_co(o) for o in objs]))] for g, objs in main.items()}
    pairs, left = [], list(rest)
    for limit in (TOUCH, ATTACH):
        found = True
        while found and left:
            found = []
            for o in left:
                dist, g = _nearest_group(o, trees)
                if dist < limit:
                    found.append((o, g))
            for o, g in found:                      # 付いた飾りは次の回の付け先にもなる
                trees[g].append(_kd(_co(o)))
                left.remove(o)
            pairs += found
    return pairs


# {
#   "責務": {"_outer_radius": "縦の軸から見て、下の服のいちばん外側までの距離を返す"},
#   "処理": ["軸から点の向きへレイを飛ばし、当たらなくなるまで進む"],
#   "引数": {"tree": "下の服の当たり判定", "p": "点", "cy": "軸の前後位置"},
#   "戻り値": {"r": "距離。当たらなければ None", "d": "軸から点への向き", "dist": "軸から点までの距離"}
# }
def _outer_radius(tree, p, cy):
    start = Vector((0, cy, p[2]))
    v = Vector(p) - start
    d, dist, r, origin = v.normalized(), v.length, None, start
    for _ in range(6):
        hit = tree.ray_cast(origin, d, 0.4)[0]
        if hit is None or (hit - start).length > dist + 0.05:
            break
        r, origin = (hit - start).length, hit + d * 0.0005
    return r, d, dist


# {
#   "責務": {"_over_bottom": "上着を伸ばす・下げた時に、ズボンやスカートが突き抜けないようにする"},
#   "処理": ["作った時に下の服の外側にあった上着だけを調べる", "下の服より内側の頂点を外へ出す"],
#   "引数": {"tree": "下の服の当たり判定", "old": "元の座標", "new": "動かした座標"},
#   "戻り値": {"new": "直した座標"}
# }
def _over_bottom(tree, old, new):
    cy = float(old[:, 1].mean())
    side = []
    for p in old[::max(len(old) // 200, 1)]:
        r, _, dist = _outer_radius(tree, p, cy)
        if r is not None:
            side.append(dist - r)
    if side and np.median(side) <= 0:               # 下の服の内側に入れる上着はそのまま
        return new
    for i, p in enumerate(new):
        r, d, dist = _outer_radius(tree, p, cy)
        if r is not None and dist < r + 0.006:
            new[i] = np.array(Vector((0, cy, p[2])) + d * (r + 0.006))
    return new


# {
#   "責務": {"_bottom_tree": "上着の下になるズボンやスカートの当たり判定を作る"},
#   "処理": ["今の形の面をまとめる"],
#   "引数": {"objs": "下の服のオブジェクト"},
#   "戻り値": {"tree": "BVH 木。面が無ければ None"}
# }
def _bottom_tree(objs):
    verts, polys = [], []
    for o in objs:
        b = len(verts)
        verts += _co(o).tolist()
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys) if polys else None


# {
#   "責務": {"_fit_coll": "1つの衣装を指定の長さと高さに合わせる"},
#   "処理": ["部位ごとの動かし方を決める", "飾りの親を決める", "下の服から順に動かして書く", "上着はズボンやスカートの外へ出す"],
#   "引数": {"arm": "体の骨", "coll": "衣装のコレクション", "skin": "肌の当たり判定と下着"},
#   "戻り値": []
# }
def _fit_coll(arm, coll, skin):
    main, rest = _members(coll)
    plans = {g: _plan(arm, coll, g, objs, skin) for g, objs in main.items()}
    moved = [(o, g) for g, objs in main.items() for o in objs]
    if not any(p["k"] != 1.0 or p["height"] for p in plans.values()):
        return
    moved += _parents(main, rest)
    bottoms = main.get("pants", []) + main.get("skirt", [])
    under = None
    for o, group in sorted(moved, key=lambda m: m[1] == "body"):
        plan = plans[group]
        changed = plan["k"] != 1.0 or plan["height"]
        if not changed:
            continue
        co = _co(o)
        new = _clear_body(skin, co, _shape(co, plan), group == "socks")
        if group == "body" and bottoms:
            under = under or _bottom_tree(bottoms)
            new = _over_bottom(under, co, new) if under else new
        _write(o, new - co)


# {
#   "責務": {"fit": "衣装を今の体型で指定の長さと高さに合わせ直す"},
#   "処理": ["調整前の形に戻す", "衣装ごとに合わせる", "柄を貼り直す"],
#   "引数": {"arm": "体の骨", "colls": "衣装のコレクションの列。省くと全部"},
#   "戻り値": []
# }
def fit(arm, colls=None):
    """体型を変えた後と、指定を変えた後に呼ぶ (outfits.refresh_patterns が呼ぶ)。"""
    if colls is None:
        colls = [c for c in bpy.data.collections if c.name.startswith(PREFIX) and "." not in c.name]
    tree = _skin_tree(arm)
    skin = (tree,) + _under(tree)
    for coll in colls:
        release(coll.objects)
        _fit_coll(arm, coll, skin)
        for o in coll.objects:
            if o.type == "MESH" and "pat" in o and o.parent == arm:
                D.project_uv(arm, o)
