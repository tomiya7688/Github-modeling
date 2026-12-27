"""VRoid CC0 土台 (bases/*.vrm) の体型を数値で調整する。

  import vr_body as vb
  m = vb.load("Sendagaya_Shino")
  vb.apply(m, height=160, bust=1.3, hip=1.1)     # height は cm、他は元=1.0 の倍率
  vb.measure(m)                                  # -> 各部の cm
  vb.fit(m, height=158, bust=84, waist=60)       # cm を指定して合わせる

GUI: blender --python vr_body.py  → 3Dビューのサイドバー「体型」タブ。
毎回読み込み時の形から計算するので、何度変えても崩れが蓄積しない。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import shutil
import tempfile

import bpy
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BASE = "Sendagaya_Shino"
RATIOS = ("head", "shoulder", "underbust", "bust", "waist", "hip",
          "thigh_upper", "thigh_lower", "shin", "foot")
LABELS = {"height": "身長", "head": "頭", "shoulder": "肩幅", "underbust": "アンダー",
          "bust": "トップ", "waist": "腰(ウエスト)", "hip": "おしり回り",
          "thigh_upper": "腿(上)", "thigh_lower": "腿(下)", "shin": "脛", "foot": "足"}
MIN_RATIO = 0.3          # 破綻を防ぐ下限だけ。上限はない
_cache = {}


# ---------------------------------------------------------------- 読み込み
def load(base=DEFAULT_BASE, clear=True):
    """土台を読み込み、調整用の元データを記録して Armature を返す。"""
    if clear:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
    src = base if os.path.isfile(base) else os.path.join(HERE, "bases", base + ".vrm")
    before = set(bpy.data.objects)
    with tempfile.TemporaryDirectory() as tmp:
        glb = os.path.join(tmp, "base.glb")
        shutil.copyfile(src, glb)
        bpy.ops.import_scene.gltf(filepath=glb)
        for img in bpy.data.images:      # 一時フォルダを消しても残るように
            if img.source == "FILE" and not img.packed_file:
                img.pack()
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    _remember(arm)
    return arm


def meshes(arm):
    return [o for o in bpy.data.objects if o.type == "MESH" and
            any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]


def _get(me, name):
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.attributes[name].data.foreach_get("vector", a)
    return a.reshape(-1, 3).astype(np.float64)


def _put(me, name, co):
    at = me.attributes.get(name) or me.attributes.new(name, "FLOAT_VECTOR", "POINT")
    at.data.foreach_set("vector", np.asarray(co, np.float32).ravel())


def _coords(data, n):
    a = np.empty(n * 3, np.float32)
    data.foreach_get("co", a)
    return a.reshape(-1, 3)


def _remember(arm):
    """元の頂点・表情キー・骨の位置を blend 内に保存する (保存して開き直しても使える)。"""
    for o in meshes(arm):
        me = o.data
        n = len(me.vertices)
        _put(me, "vrb_base", _coords(me.vertices, n))
        if me.shape_keys:
            for i, k in enumerate(me.shape_keys.key_blocks):
                _put(me, f"vrb_key{i}", _coords(k.data, n))
    for b in arm.data.bones:
        b["vrb_head"] = list(b.head_local)
    arm["vrb"] = True
    arm["vrb_params"] = default_params(arm)


# ---------------------------------------------------------------- 解析
def _group_of(name, arm):
    """骨を head / arm / leg / foot / torso に分類する。"""
    b = arm.data.bones.get(name)
    while b:
        n = b.name
        if n == "J_Bip_C_Head":
            return "head"
        if "UpperArm" in n:
            return "arm_L" if "_L_" in n else "arm_R"
        if "Foot" in n:
            return "foot"
        if "UpperLeg" in n:
            return "leg"
        b = b.parent
    return "torso"


KINDS = ("torso", "head", "arm_L", "arm_R", "leg", "foot")


def _weights(o, arm):
    """頂点ごとの部位ウェイト (V, len(KINDS))。合計 1。"""
    kind = [KINDS.index(_group_of(g.name, arm)) for g in o.vertex_groups]
    w = np.zeros((len(o.data.vertices), len(KINDS)))
    for i, v in enumerate(o.data.vertices):
        for g in v.groups:
            w[i, kind[g.group]] += g.weight
    s = w.sum(1)
    w[s == 0, 0] = 1
    return w / np.where(s == 0, 1, s)[:, None]


SKIRT = ("Skirt", "Coat")


def _drape(o):
    """頂点ごとの「垂れた服」の度合い。脚の形には沿わせず腰から吊るす。"""
    names = [g.name for g in o.vertex_groups]
    sk = np.array([any(k in n for k in SKIRT) for n in names] or [False])
    d = np.zeros(len(o.data.vertices))
    for i, v in enumerate(o.data.vertices):
        d[i] = sum(g.weight for g in v.groups if sk[g.group])
    if d.max() > 0:          # スカート骨を持つ服の下衣は全体を垂れ物として扱う
        idx = {i for i, s in enumerate(o.material_slots) if s.material and "Bottoms" in s.material.name}
        for f in o.data.polygons:
            if f.material_index in idx:
                d[list(f.vertices)] = 1
    return np.clip(d, 0, 1)


def _skin(o):
    """(肌の三角形 (T,3), 使う頂点番号)。"""
    me = o.data
    idx = {i for i, s in enumerate(o.material_slots) if s.material and "SKIN" in s.material.name}
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles if t.material_index in idx], int).reshape(-1, 3)
    return tri, np.unique(tri)


def _info(arm):
    """元の形から決まる基準値。"""
    key = arm.name_full, arm.data.as_pointer()
    if key in _cache:
        return _cache[key]
    bone = {b.name: np.array(b["vrb_head"]) for b in arm.data.bones}
    objs = meshes(arm)
    inf = {"w": {o.name: _weights(o, arm) for o in objs},
           "drape": {o.name: _drape(o) for o in objs},
           "skin": {o.name: _skin(o) for o in objs}, "bone": bone}
    P, W, T, off = [], [], [], 0
    for o in objs:
        tri, _ = inf["skin"][o.name]
        P.append(_get(o.data, "vrb_base"))
        W.append(inf["w"][o.name])
        T.append(tri + off)
        off += len(P[-1])
    P, W, T = np.vstack(P), np.vstack(W), np.vstack(T)
    S = np.unique(T)
    torso = S[(W[S, 2] + W[S, 3]) < 0.3]
    leg = S[((W[S, 4] + W[S, 5]) > 0.5) & (P[S, 0] > 0)]

    leg_z = bone["J_Bip_L_UpperLeg"][2]
    knee = bone["J_Bip_L_LowerLeg"][2]
    ankle = bone["J_Bip_L_Foot"][2]
    head_z = bone["J_Bip_C_Head"][2]
    sh_z = bone["J_Bip_L_UpperArm"][2]
    bust_bone = bone.get("J_Sec_L_Bust2")
    bust_z = bust_bone[2] if bust_bone is not None else sh_z - 0.095
    lv = {"ankle": ankle + 0.02, "shin": knee - 0.32 * (knee - ankle), "knee": knee,
          "thigh_lower": knee + 0.07, "thigh_upper": leg_z - 0.10, "crotch": leg_z - 0.06,
          "under": bust_z - 0.065, "bust": bust_z, "shoulder": sh_z,
          "neck": bone["J_Bip_C_Neck"][2] + 0.035, "head": head_z,
          "top": P[S, 2].max()}

    def girth_at(z, sel):
        return _girth(P, T, sel, z)

    mask_t = np.zeros(len(P), bool)
    mask_t[torso] = True
    zs = np.linspace(leg_z - 0.07, leg_z + 0.05, 25)
    lv["hip"] = zs[np.argmax([girth_at(z, mask_t) for z in zs])]
    zs = np.linspace(lv["hip"] + 0.08, lv["under"] - 0.02, 25)
    lv["waist"] = zs[np.argmin([girth_at(z, mask_t) for z in zs])]
    zs = np.linspace(bust_z - 0.025, bust_z + 0.025, 11)
    lv["bust"] = zs[np.argmax([girth_at(z, mask_t) for z in zs])]

    def section(sel, z, half=0.02):
        q = P[sel][np.abs(P[sel, 2] - z) < half]
        while len(q) < 4:
            half *= 1.5
            q = P[sel][np.abs(P[sel, 2] - z) < half]
        return q.min(0), q.max(0)

    zs = np.linspace(ankle, lv["hip"], 16)
    sec = [section(leg, z) for z in zs]
    inf["leg_z"] = zs
    inf["leg_cx"] = np.array([(a[0] + b[0]) / 2 for a, b in sec])
    inf["leg_cy"] = np.array([(a[1] + b[1]) / 2 for a, b in sec])
    for n in ("thigh_upper", "thigh_lower", "shin"):
        a, b = section(leg, lv[n])
        inf["r_" + n] = (b[0] - a[0]) / 2
    zs = np.array([lv["thigh_upper"], lv["hip"], lv["waist"], lv["under"], lv["shoulder"], lv["neck"]])
    cy = []
    for z in zs:
        a, b = section(torso, z)
        cy.append((a[1] + b[1]) / 2)
    cy[4] = cy[3]
    inf["torso_z"], inf["torso_cy"] = zs, np.array(cy)
    a, b = section(torso, lv["under"])
    inf["front"] = b[1]
    foot = bone["J_Bip_L_Foot"]
    inf.update(lv=lv, mask_t=mask_t, T=T, foot_pivot=(abs(foot[0]), foot[1]))
    _cache[key] = inf
    return inf


# ---------------------------------------------------------------- 変形
def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def _profile(z, zs, vs):
    """制御点の間を smoothstep でつなぐ (範囲外は端の値)。"""
    zs, vs = np.asarray(zs), np.asarray(vs, float)
    i = np.clip(np.searchsorted(zs, z) - 1, 0, len(zs) - 2)
    t = _smooth((z - zs[i]) / (zs[i + 1] - zs[i]))
    return vs[i] + (vs[i + 1] - vs[i]) * t


def _height_scale(inf, p):
    lv = inf["lv"]
    return (p["height"] / 100 - p["head"] * (lv["top"] - lv["head"])) / lv["head"]


def _deform(inf, p, co, w, drape=None):
    """元座標 co (N,3) と部位ウェイト w (N,6) から新しい座標を返す。"""
    lv, k = inf["lv"], _height_scale(inf, p)
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    sign = np.where(x < 0, -1.0, 1.0)
    legw = w[:, 4] + w[:, 5]
    body_w = w[:, 0] + legw

    # 脚: 脚の中心まわりに太さを変え、腿が太いぶんは左右へ逃がす
    tl, ts = p["thigh_lower"], p["shin"]
    s = _profile(z, [lv["ankle"], lv["shin"], lv["knee"], lv["thigh_lower"], lv["thigh_upper"], lv["hip"]],
                 [1, ts, 1 + 0.35 * (tl - 1 + ts - 1), tl, p["thigh_upper"], 1])
    cx = np.interp(z, inf["leg_z"], inf["leg_cx"]) * sign
    cy = np.interp(z, inf["leg_z"], inf["leg_cy"])
    side = np.maximum(_smooth(np.abs(x) / 0.05), _smooth((lv["crotch"] - z) / 0.03))
    below = _smooth((lv["hip"] + 0.02 - z) / (lv["hip"] + 0.02 - lv["crotch"]))
    m = side * below * body_w * (1 - _smooth((w[:, 0] - 0.5) * 2) * _smooth((z - lv["hip"]) / 0.05))
    spread = 0.9 * max(0.0, *((p[n] - 1) * inf["r_" + n] for n in ("thigh_upper", "thigh_lower", "shin")))
    dx = ((x - cx) * (s - 1) + sign * spread) * m
    dy = (y - cy) * (s - 1) * m
    x1, y1 = x + dx, y + dy

    # 胴: 高さごとの横 (sx)・奥行 (sy) 倍率
    zs = [lv["thigh_upper"], lv["hip"], lv["waist"], lv["under"], lv["shoulder"], lv["neck"]]
    u = p["underbust"]
    sx = _profile(z, zs, [1, p["hip"], p["waist"], u, p["shoulder"], 1])
    sy = _profile(z, zs, [1, p["hip"], p["waist"], u, 1 + 0.5 * (u - 1), 1])
    tcy = np.interp(z, inf["torso_z"], inf["torso_cy"])
    x2 = x1 + x1 * (sx - 1) * body_w
    y2 = y1 + (y1 - tcy) * (sy - 1) * body_w

    # 胸: 前側のふくらみだけを出し入れ (アンダーとは独立)
    ex = (np.abs(x) - 0.06) / 0.085
    ez = (z - (lv["bust"] - 0.01)) / np.where(z < lv["bust"], 0.062, 0.095)
    bump = _smooth(1 - ex * ex - ez * ez)
    front = _smooth((y - tcy) / max(inf["front"] - tcy.min(), 0.03) * 1.5)
    amt = (p["bust"] - 1) * bump * front * w[:, 0]
    y2 = y2 + amt * 0.045
    x2 = x2 + sign * amt * 0.008
    body = np.stack([x2, y2, z * k], 1)

    # 頭: Head 骨を中心に一様拡大
    pv = inf["bone"]["J_Bip_C_Head"]
    head = np.array([pv[0], pv[1], pv[2] * k]) + (co - pv) * p["head"]

    # 足: かかと・つま先の長さと幅 (高さは身長に従う)
    px, py = inf["foot_pivot"]
    f = p["foot"]
    foot = np.stack([sign * (px + spread) + (x - sign * px) * f, py + (y - py) * f, z * k], 1)

    out = body * body_w[:, None] + head * w[:, 1:2]
    out += (foot - np.stack([x, y, z * k], 1)) * w[:, 5:6]
    # 腕: 肩関節の移動に平行移動で追従し、長さは身長に比例
    for col, bn in ((2, "J_Bip_L_UpperArm"), (3, "J_Bip_R_UpperArm")):
        j = inf["bone"][bn]
        nj = np.array([j[0] * p["shoulder"], j[1], j[2] * k])
        d = co - j
        arm = nj + d * np.array([k, 1, 1])
        out += arm * w[:, col:col + 1]
    if drape is not None and drape.any():
        out += (_hang(inf, p, co, k) - out) * drape[:, None]
    return out


def _hang(inf, p, co, k):
    """スカート: 広げるときは腰から裾まで同じ倍率 (脚が突き抜けない大きさ)。"""
    lv = inf["lv"]
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    grow = (p["thigh_upper"] - 1) * inf["r_thigh_upper"] * 1.9 / 0.15
    big = max(p["hip"], 1 + grow)
    hem = big if big > 1 else 1.0
    # 折れ線の倍率をぼかして、腰の所で角が立たないようにする
    g = np.arange(lv["thigh_upper"] - 0.3, lv["under"] + 0.15, 0.005)
    # 腰より上は服 (上着) と同じ倍率。腿だけ太いぶんは腰の下から裾へ広げる
    zs = [lv["thigh_upper"], lv["hip"] - 0.035, lv["waist"], lv["under"]]
    raw = np.interp(g, zs, [hem, p["hip"], p["waist"], p["underbust"]])
    kernel = np.exp(-0.5 * (np.arange(-20, 21) * 0.005 / 0.035) ** 2)
    smooth = np.convolve(np.pad(raw, 20, "edge"), kernel / kernel.sum(), "valid")
    sx = np.interp(z, g, smooth)
    cy = np.interp(z, inf["torso_z"], inf["torso_cy"])
    return np.stack([x * sx, cy + (y - cy) * sx, z * k], 1)


def default_params(arm):
    top = 0.0
    for o in meshes(arm):
        _, used = _skin(o)
        if len(used):
            top = max(top, _get(o.data, "vrb_base")[used, 2].max())
    return {"height": round(float(top) * 100, 3), **{n: 1.0 for n in RATIOS}}


def apply(arm, **changes):
    """体型を変える。指定しなかった項目は直前の値のまま。height=None で元の身長。"""
    bad = set(changes) - set(RATIOS) - {"height"}
    if bad:
        raise TypeError(f"unknown parameter: {sorted(bad)}")
    p = dict(arm["vrb_params"])
    for n, v in changes.items():
        if n == "height":
            p[n] = default_params(arm)[n] if v is None else max(float(v), 30.0)
        else:
            p[n] = max(float(v), MIN_RATIO)
    inf = _info(arm)
    if _height_scale(inf, p) <= 0.1:
        raise ValueError("身長に対して頭が大きすぎます")
    if arm.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    for o in meshes(arm):
        me, w = o.data, inf["w"][o.name]
        d = inf["drape"][o.name]
        new = _deform(inf, p, _get(me, "vrb_base"), w, d).astype(np.float32)
        if me.shape_keys:
            for i, kb in enumerate(me.shape_keys.key_blocks):
                kb.data.foreach_set("co", _deform(inf, p, _get(me, f"vrb_key{i}"), w, d).astype(np.float32).ravel())
        me.vertices.foreach_set("co", new.ravel())
        me.update()
    _move_bones(arm, inf, p)
    arm["vrb_params"] = p
    bpy.context.view_layer.update()
    return p


def _move_bones(arm, inf, p):
    names = [b.name for b in arm.data.bones]
    co = np.array([inf["bone"][n] for n in names])
    w = np.zeros((len(names), len(KINDS)))
    for i, n in enumerate(names):
        w[i, KINDS.index(_group_of(n, arm))] = 1
    d = np.array([float(any(k in n for k in SKIRT)) for n in names])
    new = _deform(inf, p, co, w, d)
    for i, n in enumerate(names):   # 脚・胴の関節は太さの影響を受けない (胴中心の拡大のみ)
        if n == "Root":
            new[i] = co[i]
    vl = bpy.context.view_layer
    prev = vl.objects.active
    hidden = arm.hide_get()
    arm.hide_set(False)
    vl.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for b in eb:
        b.use_connect = False
    for i, n in enumerate(names):
        b = eb[n]
        d = (b.tail - b.head).copy()
        b.head = new[i]
        b.tail = b.head + d
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.hide_set(hidden)
    vl.objects.active = prev


def reset(arm):
    return apply(arm, height=None, **{n: 1.0 for n in RATIOS})


# ---------------------------------------------------------------- 測定
def _hull_length(pts):
    pts = sorted(set(map(tuple, np.round(pts, 6))))
    if len(pts) < 3:
        return 0.0

    def half(seq):
        h = []
        for q in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]

    h = np.array(half(pts) + half(pts[::-1]))
    return float(np.linalg.norm(h - np.roll(h, -1, 0), axis=1).sum())


def _girth(P, T, sel, z):
    """sel の頂点だけからなる肌の三角形を高さ z で切り、巻き尺 (凸包) の長さ m。"""
    t = T[sel[T].all(1)]
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a, b = P[e[:, 0]], P[e[:, 1]]
    hit = (a[:, 2] - z) * (b[:, 2] - z) < 0
    a, b = a[hit], b[hit]
    f = ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    return _hull_length((a + (b - a) * f)[:, :2])


def measure(arm):
    """素肌の寸法 (cm)。服の厚みは含まない。肩幅は肩関節の間隔。"""
    inf = _info(arm)
    lv, p = inf["lv"], dict(arm["vrb_params"])
    k = _height_scale(inf, p)
    objs = meshes(arm)
    P = np.vstack([_coords(o.data.vertices, len(o.data.vertices)) for o in objs]).astype(float)
    W = np.vstack([inf["w"][o.name] for o in objs])
    B = np.vstack([_get(o.data, "vrb_base") for o in objs])
    T, S = inf["T"], np.unique(inf["T"])
    skin = np.zeros(len(P), bool)
    skin[S] = True
    torso = inf["mask_t"]
    leg = skin & ((W[:, 4] + W[:, 5]) > 0.5) & (B[:, 0] > 0)
    out = {"height": P[skin, 2].max()}
    brow = lv["head"] + 0.55 * (lv["top"] - lv["head"])
    out["head"] = _girth(P, T, skin & (W[:, 1] > 0.9), lv["head"] * k + (brow - lv["head"]) * p["head"])
    out["shoulder"] = abs(arm.data.bones["J_Bip_L_UpperArm"].head_local.x
                          - arm.data.bones["J_Bip_R_UpperArm"].head_local.x)
    for n, key in (("underbust", "under"), ("bust", "bust"), ("waist", "waist"), ("hip", "hip")):
        out[n] = _girth(P, T, torso, lv[key] * k)
    for n in ("thigh_upper", "thigh_lower", "shin"):
        out[n] = _girth(P, T, leg, lv[n] * k)
    foot = skin & (W[:, 5] > 0.5) & (B[:, 0] > 0)
    out["foot"] = np.ptp(P[foot, 1])
    return {n: round(float(v) * 100, 2) for n, v in out.items()}


def fit(arm, tol=0.3, rounds=12, **targets):
    """cm で指定した寸法に倍率を合わせる。戻り値 {項目: (実測cm, 目標cm)}。
    形の制約で届かない項目は差が tol より大きいまま返る。"""
    bad = set(targets) - set(RATIOS) - {"height"}
    if bad:
        raise TypeError(f"unknown target: {sorted(bad)}")
    if "height" in targets:
        apply(arm, height=targets["height"])
    goals = {n: float(v) for n, v in targets.items() if n != "height"}
    hist = {}
    m = measure(arm)
    for _ in range(rounds):
        if all(abs(m[n] - g) <= tol for n, g in goals.items()):
            break
        step = {}
        for n, g in goals.items():
            v, cur = arm["vrb_params"][n], m[n]
            if n in hist and abs(cur - hist[n][1]) > 1e-3 and abs(v - hist[n][0]) > 1e-4:
                slope = (cur - hist[n][1]) / (v - hist[n][0])
            else:                       # 初回の見積もり
                slope = 4.0 if n == "bust" else max(cur, 1.0) / v
            if slope <= 0:
                slope = 4.0 if n == "bust" else max(cur, 1.0) / v
            hist[n] = (v, cur)
            step[n] = v + float(np.clip((g - cur) / slope, -0.8, 0.8))
        apply(arm, **step)
        m = measure(arm)
    res = {n: (m[n], g) for n, g in goals.items()}
    if "height" in targets:
        res["height"] = (m["height"], float(targets["height"]))
    return res


# ---------------------------------------------------------------- 素肌
def skin_holes(arm):
    """服の下で肌テクスチャが透明に抜かれている割合 (肌の三角形の面積比)。"""
    out = {}
    for o in meshes(arm):
        me = o.data
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data
        for i, s in enumerate(o.material_slots):
            if not (s.material and "SKIN" in s.material.name and o.name.startswith("Body")):
                continue
            img = _image(s.material)
            a = _pixels(img)[:, :, 3]
            h, w = a.shape
            total = holes = 0.0
            for t in me.loop_triangles:
                if t.material_index != i:
                    continue
                q = np.array([uv[l].uv[:] for l in t.loops])
                c = np.array([q.mean(0), *(q * 0.6 + q.mean(0) * 0.4)])
                px = np.clip((c % 1.0 * (w, h)).astype(int), 0, (w - 1, h - 1))
                total += t.area
                holes += t.area * (a[px[:, 1], px[:, 0]] < 0.5).mean()
            out[s.material.name] = round(holes / total, 3)
    return out


def _image(mat):
    """ベース色のテクスチャ。"""
    nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    for n in nodes:
        if any(l.to_socket.name in ("Base Color", "Color", "A", "B") for l in n.outputs["Color"].links):
            return n.image
    return nodes[0].image


def _pixels(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)


def fill_skin(arm, plain=False):
    """着せ替え用: 体の肌テクスチャの抜けた所を肌色で塗る。
    plain=True は全面を肌色一色にする (描き込まれた靴下や下着の柄も消える)。"""
    for o in meshes(arm):
        if not o.name.startswith("Body"):
            continue
        for s in o.material_slots:
            mat = s.material
            if not (mat and "SKIN" in mat.name):
                continue
            src = bpy.data.images.get(mat.get("vrb_skin_src", "")) or _image(mat)
            px = _pixels(src)
            c = px[px[:, :, 3] > 0.99][:, :3]
            c = c[(c[:, 0] > 0.7) & (c[:, 0] > c[:, 2])]
            color = np.median(c, 0)
            if plain:
                px[:, :, :3] = color
            else:
                al = px[:, :, 3:4]
                px[:, :, :3] = px[:, :, :3] * al + color * (1 - al)
            px[:, :, 3] = 1
            img = bpy.data.images.new(src.name + "_filled", src.size[0], src.size[1], alpha=True)
            img.pixels.foreach_set(px.ravel())
            img.pack()
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith(src.name):
                    n.image = img
            mat["vrb_skin_src"] = src.name
            src.use_fake_user = True


# ---------------------------------------------------------------- UI
def _target_arm(context):
    o = context.object
    if o and o.type == "ARMATURE" and o.get("vrb"):
        return o
    if o and o.parent and o.parent.get("vrb"):
        return o.parent
    return next((o for o in context.scene.objects if o.type == "ARMATURE" and o.get("vrb")), None)


_syncing = False


def _on_change(self, context):
    arm = _target_arm(context)
    if arm and not _syncing:
        apply(arm, **{n: getattr(self, n) for n in ("height",) + RATIOS})


def _sync(context, arm):
    global _syncing
    _syncing = True
    for n, v in dict(arm["vrb_params"]).items():
        setattr(context.scene.vrb, n, v)
    _syncing = False


_BaseProps = {n: bpy.props.FloatProperty(name=LABELS[n], default=1.0, min=MIN_RATIO,
                                          step=2, precision=2, update=_on_change) for n in RATIOS}
_BaseProps["height"] = bpy.props.FloatProperty(name="身長 cm", default=160, min=30,
                                               step=50, precision=1, update=_on_change)
_TargetProps = {"t_" + n: bpy.props.FloatProperty(name=LABELS[n] + " cm", default=0, min=0, precision=1)
                for n in RATIOS}

VRB_Props = type("VRB_Props", (bpy.types.PropertyGroup,), {"__annotations__": {**_BaseProps, **_TargetProps}})


class VRB_OT_load(bpy.types.Operator):
    bl_idname = "vrb.load"
    bl_label = "土台を読み込む"
    base: bpy.props.StringProperty(default=DEFAULT_BASE)

    def execute(self, context):
        _sync(context, load(self.base, clear=False))
        return {"FINISHED"}


class VRB_OT_action(bpy.types.Operator):
    bl_idname = "vrb.action"
    bl_label = "体型操作"
    bl_options = {"UNDO"}
    mode: bpy.props.StringProperty()

    def execute(self, context):
        arm = _target_arm(context)
        if not arm:
            return {"CANCELLED"}
        pr = context.scene.vrb
        if self.mode == "reset":
            reset(arm)
        elif self.mode == "measure":
            for n, v in measure(arm).items():
                if n != "height":
                    setattr(pr, "t_" + n, v)
        elif self.mode == "fit":
            goals = {n: getattr(pr, "t_" + n) for n in RATIOS if getattr(pr, "t_" + n) > 0}
            miss = [f"{LABELS[n]} {a}/{g:.1f}" for n, (a, g) in fit(arm, **goals).items() if abs(a - g) > 0.5]
            if miss:
                self.report({"WARNING"}, "届かない項目: " + ", ".join(miss))
        elif self.mode == "fill":
            fill_skin(arm)
        _sync(context, arm)
        return {"FINISHED"}


class VRB_PT_panel(bpy.types.Panel):
    bl_label = "体型"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "体型"

    def draw(self, context):
        col, pr = self.layout.column(), context.scene.vrb
        if not _target_arm(context):
            col.operator("vrb.load")
            return
        col.prop(pr, "height")
        col.label(text="倍率 (元 = 1.0)")
        for n in RATIOS:
            col.prop(pr, n)
        col.operator("vrb.action", text="元に戻す").mode = "reset"
        col.separator()
        col.label(text="cm 指定 (0 は変えない)")
        col.operator("vrb.action", text="現在の寸法を測る").mode = "measure"
        for n in RATIOS:
            col.prop(pr, "t_" + n)
        col.operator("vrb.action", text="この寸法に合わせる").mode = "fit"
        col.separator()
        col.operator("vrb.action", text="服の下の肌を塗る").mode = "fill"


_CLASSES = (VRB_Props, VRB_OT_load, VRB_OT_action, VRB_PT_panel)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.vrb = bpy.props.PointerProperty(type=VRB_Props)


def unregister():
    del bpy.types.Scene.vrb
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
    if not _target_arm(bpy.context):
        _sync(bpy.context, load())
