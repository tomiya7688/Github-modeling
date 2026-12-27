"""VRoid 系 VRM を直接解析して、女性型に共通する寸法を平均と幅で出す。

    python3 -I analyze_vrm.py <vroidフォルダ> <出力json> <出力md>

出力するのは要約値 (比率、高さごとの断面半径、曲線) だけで、頂点座標や画像は書き出さない。
座標は (x=左右, f=前, u=上)。長さの単位は身長 (床〜頭皮の頂) を 1 とする。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

FEMALE = [
    "beta/Darkness_Shibu", "beta/HairSample_Female", "beta/Sendagaya_Shibu", "beta/Sendagaya_Shino",
    "beta/Victoria_Rubin", "beta/Vita", "beta/Vivi", "stable/AvatarSample_A", "stable/AvatarSample_B",
]
HEAD_T = [0, .02, .045, .07, .10, .13, .17, .21, .25, .29, .32, .35, .38, .41, .45, .50, .56, .63,
          .70, .77, .84, .90, .95, .98]
HEAD_A = [0, 8, 16, 25, 35, 48, 62, 76, 90, 110, 130, 155, 180]
FRONT_S = [0, .12, .25, .4, .55, .68, .8, .9, .96, 1.0]
PROF_T = [round(float(v), 4) for v in np.linspace(0.0, 0.62, 63)]
TORSO_A = list(range(0, 181, 15))
LIMB_A = list(range(0, 360, 30))
LEG_S = [0, .08, .18, .3, .45, .6, .72, .85, .94, 1.0, 1.08, 1.18, 1.3, 1.45, 1.6, 1.75, 1.88, 1.96]
ARM_S = [0, .12, .28, .45, .65, .82, .95, 1.05, 1.18, 1.35, 1.55, 1.75, 1.9, 2.0]


class VRM:
    def __init__(self, path):
        raw = Path(path).read_bytes()
        n = struct.unpack("<I", raw[12:16])[0]
        self.j = json.loads(raw[20:20 + n])
        self.bin = raw[28 + n:]
        j = self.j
        self.parent = {c: i for i, nd in enumerate(j["nodes"]) for c in nd.get("children", [])}
        self.bone_node = {b["bone"]: b["node"] for b in j["extensions"]["VRM"]["humanoid"]["humanBones"]}

    def acc(self, i):
        a = self.j["accessors"][i]
        bv = self.j["bufferViews"][a["bufferView"]]
        dt = np.dtype({5126: "f4", 5125: "u4", 5123: "u2", 5121: "u1"}[a["componentType"]])
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        size = dt.itemsize * k
        stride = bv.get("byteStride", size)
        buf = np.frombuffer(self.bin, "u1", count=stride * (a["count"] - 1) + size, offset=off)
        if stride != size:
            buf = np.stack([buf[q * stride:q * stride + size] for q in range(a["count"])])
        return buf.reshape(-1).view(dt).reshape(a["count"], k)

    @staticmethod
    def xyz(v):
        """glTF (VRM0 は -Z が正面) → (x, 前, 上)"""
        return np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1).astype(float)

    def prims(self, mesh_prefix, key=""):
        for m in self.j["meshes"]:
            if not m["name"].startswith(mesh_prefix):
                continue
            for p in m["primitives"]:
                name = self.j["materials"][p["material"]]["name"]
                if key in name:
                    yield name, p

    def tris(self, p):
        v = self.xyz(self.acc(p["attributes"]["POSITION"]))
        f = self.acc(p["indices"]).reshape(-1, 3).astype(int)
        return v, f

    def soup(self, plist):
        out = []
        for p in plist:
            v, f = self.tris(p)
            out.append(v[f])
        return np.concatenate(out)

    def bone(self, name):
        q = self.bone_node[name]
        p = np.zeros(3)
        while q is not None:
            p += self.j["nodes"][q].get("translation", [0, 0, 0])
            q = self.parent.get(q)
        return np.array([p[0], -p[2], p[1]])

    def image(self, mat_name):
        for m in self.j["extensions"]["VRM"]["materialProperties"]:
            if mat_name in m["name"]:
                s = self.j["textures"][m["textureProperties"]["_MainTex"]]["source"]
                bv = self.j["bufferViews"][self.j["images"][s]["bufferView"]]
                off = bv.get("byteOffset", 0)
                im = Image.open(io.BytesIO(self.bin[off:off + bv["byteLength"]])).convert("RGBA")
                return np.asarray(im).astype(float) / 255, m
        raise KeyError(mat_name)


# ---------------------------------------------------------------- 幾何の道具
def slice_segments(soup, axis, value):
    """三角形群を axis=value の面で切り、他の2軸の線分を返す"""
    d = soup[:, :, axis] - value
    hit = (d.min(1) < 0) & (d.max(1) >= 0)
    t, d = soup[hit], d[hit]
    if not len(t):
        return np.zeros((0, 2, 2))
    others = [a for a in range(3) if a != axis]
    pts = np.full((len(t), 3, 2), np.nan)
    for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0))):
        cross = (d[:, a] < 0) != (d[:, b] < 0)
        w = d[cross, a] / (d[cross, a] - d[cross, b])
        pts[cross, k] = (t[cross, a] + w[:, None] * (t[cross, b] - t[cross, a]))[:, others]
    order = np.argsort(np.isnan(pts[:, :, 0]), axis=1, kind="stable")[:, :2]
    return pts[np.arange(len(t))[:, None], order]


def ray_radius(segs, center, dirs, rmax):
    """center から各方向へ伸ばした光線が線分に当たる最も遠い距離 (rmax 以内)。無ければ nan"""
    out = np.full(len(dirs), np.nan)
    if not len(segs):
        return out
    p = segs[:, 0] - center
    e = segs[:, 1] - segs[:, 0]
    for i, d in enumerate(dirs):
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        ok = np.abs(den) > 1e-12
        t = (p[ok, 0] * e[ok, 1] - p[ok, 1] * e[ok, 0]) / den[ok]
        s = (p[ok, 0] * d[1] - p[ok, 1] * d[0]) / den[ok]
        good = (s >= -1e-6) & (s <= 1 + 1e-6) & (t > 0) & (t < rmax)
        if good.any():
            out[i] = t[good].max()
    return out


def fill_nan(a):
    a = np.array(a, float)
    for row in a:
        bad = np.isnan(row)
        if bad.all():
            continue
        idx = np.arange(len(row))
        row[bad] = np.interp(idx[bad], idx[~bad], row[~bad])
    for col in a.T:
        bad = np.isnan(col)
        idx = np.arange(len(col))
        if bad.any() and not bad.all():
            col[bad] = np.interp(idx[bad], idx[~bad], col[~bad])
    return a


def weld(v, f):
    uq, inv = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    return uq, inv.ravel()[f]


def boundary_loops(v, f):
    v, f = weld(v, f)
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    ue, c = np.unique(e, axis=0, return_counts=True)
    adj = {}
    for a, b in ue[c == 1]:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    seen, out = set(), []
    for s in adj:
        if s in seen:
            continue
        seen.add(s)
        stack, comp = [s], []
        while stack:
            q = stack.pop()
            comp.append(q)
            for r in adj[q]:
                if r not in seen:
                    seen.add(r)
                    stack.append(r)
        out.append(v[comp])
    return out


def components(f, n):
    lab = np.arange(n)
    while True:
        m = lab[f].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, f[:, k], m)
        new = new[new]
        if (new == lab).all():
            return lab
        lab = new


def painted(vrm, prim, mat, thresh=0.45, res=1600, window=0.25, u0=0.0):
    """材質の不透明な部分を正面投影した点群 (x, u, 色)。三角形内を細かく標本化する"""
    v = vrm.xyz(vrm.acc(prim["attributes"]["POSITION"]))
    uv = vrm.acc(prim["attributes"]["TEXCOORD_0"]).astype(float)
    f = vrm.acc(prim["indices"]).reshape(-1, 3).astype(int)
    img, _ = vrm.image(mat)
    g = np.linspace(0, 1, 24)
    bc = np.array([(a, b, 1 - a - b) for a in g for b in g if a + b <= 1 + 1e-9])
    p = np.einsum("kc,tcd->tkd", bc, v[f]).reshape(-1, 3)
    q = np.einsum("kc,tcd->tkd", bc, uv[f]).reshape(-1, 2) % 1.0
    h, w = img.shape[:2]
    c = img[np.minimum((q[:, 1] * h).astype(int), h - 1), np.minimum((q[:, 0] * w).astype(int), w - 1)]
    keep = c[:, 3] > thresh
    return p[keep], c[keep]


def column_curve(pts, cx, halfw, n=17):
    """右目 (x>0) 側の点群を幅方向 n 列に分け、列ごとの上端と下端を返す"""
    xs = np.linspace(-1, 1, n)
    top, bot = np.full(n, np.nan), np.full(n, np.nan)
    for i, s in enumerate(xs):
        sel = np.abs(pts[:, 0] - (cx + s * halfw)) < halfw / (n - 1)
        if sel.sum() > 3:
            top[i] = np.percentile(pts[sel, 2], 98)
            bot[i] = np.percentile(pts[sel, 2], 2)
    return xs, top, bot


# ---------------------------------------------------------------- 1体の測定
def measure(path):
    m = VRM(path)
    r = {}
    body = [p for _, p in m.prims("Body", "SKIN")]
    body_soup = m.soup(body)
    face_skin = [p for _, p in m.prims("Face", "Face_00_SKIN")]
    face_soup = m.soup(face_skin[:1])
    head_soup = np.concatenate([face_soup, body_soup[body_soup[:, :, 2].min(1) > m.bone("head")[2] - 0.01]])

    crown = max(head_soup[:, :, 2].max(), face_soup[:, :, 2].max())
    H = float(crown)
    n = lambda a: np.asarray(a, float) / H

    # --- 頭
    hb = m.bone("head")
    fv = face_soup.reshape(-1, 3)
    mid = fv[(np.abs(fv[:, 0]) < 0.004) & (fv[:, 1] > hb[1] + 0.045)]
    chin = float(mid[:, 2].min())
    hh = crown - chin
    f0 = float(hb[1])
    r["height_m"] = H
    r["head_h"] = hh / H
    r["heads_tall"] = H / hh
    r["chin_u"] = chin / H
    dirs = [np.array([np.sin(np.radians(a)), np.cos(np.radians(a))]) for a in HEAD_A]
    grid = []
    for t in HEAD_T:
        u = chin + max(t, 0.008) * hh
        segs = slice_segments(head_soup, 2, u)
        rad = ray_radius(segs, np.array([0.0, f0]), dirs, 0.14)
        grid.append(rad / hh)
    r["head_rad"] = np.array(grid)
    halfw, front = [], []
    for t in HEAD_T:
        segs = slice_segments(face_soup, 2, chin + max(t, 0.008) * hh)
        w = float(np.abs(segs[:, :, 0]).max()) if len(segs) else np.nan
        halfw.append(w / hh)
        row = []
        for k in FRONT_S:
            x = min(k * w, w - 1e-5)
            a_, b_ = segs[:, 0], segs[:, 1]
            span = b_[:, 0] - a_[:, 0]
            hit = ((a_[:, 0] - x) * (b_[:, 0] - x) <= 0) & (np.abs(span) > 1e-12)
            y = a_[hit, 1] + (x - a_[hit, 0]) / span[hit] * (b_[hit, 1] - a_[hit, 1])
            y = y[y > f0]
            row.append((y.max() - f0) / hh if len(y) else np.nan)
        front.append(row)
    r["face_halfw"] = np.array(halfw)
    r["face_front"] = np.array(front)
    back = fill_nan(np.array(grid)[:, HEAD_A.index(90):])
    r["skull_back"] = back
    prof = []
    for t in PROF_T:
        u = chin + max(t, 0.004) * hh
        prof.append(ray_radius(slice_segments(face_soup, 2, u), np.array([0.0, f0]), [np.array([0.0, 1.0])], 0.2)[0] / hh)
    r["face_profile"] = np.array(prof)
    r["head_axis_f"] = f0 / H
    nose_i = int(np.nanargmax(np.where(np.array(PROF_T) > 0.15, prof, np.nan)))
    r["nose_t"] = PROF_T[nose_i]

    # --- 目 (開口の輪郭: 肌の境界ループ)
    skin_v, skin_f = m.tris(face_skin[0])
    loops = boundary_loops(skin_v, skin_f)
    eyes = [l for l in loops if len(l) >= 16 and l[:, 0].mean() > 0.02 and np.ptp(l[:, 0]) < 0.06]
    eye = max(eyes, key=len)
    c = np.array([(eye[:, 0].min() + eye[:, 0].max()) / 2, (eye[:, 2].min() + eye[:, 2].max()) / 2])
    ew, eh = np.ptp(eye[:, 0]) / 2, np.ptp(eye[:, 2]) / 2
    ang = np.arctan2((eye[:, 2] - c[1]) / eh, (eye[:, 0] - c[0]) / ew)
    order = np.argsort(ang)
    grid_a = np.radians(np.arange(0, 360, 15))
    ox = np.interp(grid_a, ang[order], eye[order, 0], period=2 * np.pi)
    ou = np.interp(grid_a, ang[order], eye[order, 2], period=2 * np.pi)
    of = np.interp(grid_a, ang[order], eye[order, 1], period=2 * np.pi)
    r["eye_cx"] = c[0] / hh
    r["eye_t"] = (c[1] - chin) / hh
    r["eye_w"] = 2 * ew / hh
    r["eye_h"] = 2 * eh / hh
    r["eye_loop"] = np.stack([(ox - c[0]) / hh, (ou - c[1]) / hh], axis=1)
    r["eye_loop_depth"] = (of - f0) / hh

    def part(key):
        (name, p), = list(m.prims("Face", key))
        v, f = m.tris(p)
        v = v[np.unique(f)]
        return name, p, v

    for key, label in (("EyeIris", "iris"), ("EyeHighlight", "hilite"), ("EyeWhite", "white")):
        _, p, v = part(key)
        s = v[v[:, 0] > 0]
        r[label + "_w"] = np.ptp(s[:, 0]) / hh
        r[label + "_h"] = np.ptp(s[:, 2]) / hh
        r[label + "_cx"] = (s[:, 0].min() + s[:, 0].max()) / 2 / hh
        r[label + "_t"] = ((s[:, 2].min() + s[:, 2].max()) / 2 - chin) / hh
        r[label + "_depth"] = (np.median(s[:, 1]) - f0) / hh
        r[label + "_depth_range"] = np.ptp(s[:, 1]) / hh
    name, p, _ = part("EyeHighlight")
    pts, col = painted(m, p, name, 0.5)
    s = pts[:, 0] > 0
    if s.any():
        r["glint_dx"] = (np.median(pts[s, 0]) - r["iris_cx"] * hh) / (r["iris_w"] * hh / 2)
        r["glint_du"] = (np.median(pts[s, 2]) - chin - r["iris_t"] * hh) / (r["iris_h"] * hh / 2)
        r["glint_w"] = np.ptp(np.percentile(pts[s, 0], [2, 98])) / hh
        r["glint_h"] = np.ptp(np.percentile(pts[s, 2], [2, 98])) / hh

    # 虹彩の実際に塗られた大きさ (板より小さい) と耳の外接範囲
    (name, p), = list(m.prims("Face", "EyeIris"))
    pts, col = painted(m, p, name, 0.5)
    pts = pts[pts[:, 0] > 0]
    r["iris_vis_w"] = np.ptp(pts[:, 0]) / hh
    r["iris_vis_h"] = np.ptp(pts[:, 2]) / hh
    ev, ef = m.tris(face_skin[1])
    ev = ev[np.unique(ef)]
    ev = ev[ev[:, 0] > 0]
    r["ear_box"] = np.array([ev[:, 0].max(), ev[:, 1].min() - f0, ev[:, 1].max() - f0,
                             ev[:, 2].min() - chin, ev[:, 2].max() - chin]) / hh

    # まつ毛・二重線・眉: 塗られた部分の列ごとの上下
    for key, label in (("Eyeline", "line"), ("Eyelash", "lash"), ("Brow", "brow")):
        name, p, _ = part(key)
        pts, col = painted(m, p, name, 0.5)
        if label == "line":
            pts, col = pts[pts[:, 2] > c[1]], col[pts[:, 2] > c[1]]
        sel = pts[:, 0] > 0.008
        if not sel.any():  # 空のテクスチャ (まつ毛を使わないモデル)
            r[label + "_cx"] = r[label + "_halfw"] = np.nan
            r[label + "_top"] = r[label + "_bot"] = np.full(17, np.nan)
            continue
        lo, hi = np.percentile(pts[sel, 0], [0.5, 99.5])
        cx, hw = (lo + hi) / 2, (hi - lo) / 2
        _, top, bot = column_curve(pts[sel], cx, hw)
        r[label + "_cx"] = cx / hh
        r[label + "_halfw"] = hw / hh
        r[label + "_top"] = (top - chin) / hh
        r[label + "_bot"] = (bot - chin) / hh

    # --- 口 (唇の切れ目ループ)、鼻
    mouth = [l for l in loops if abs(l[:, 0].mean()) < 0.005 and np.ptp(l[:, 0]) < 0.06]
    lip = max(mouth, key=len)
    r["mouth_w"] = np.ptp(lip[:, 0]) / hh
    r["mouth_t"] = (lip[:, 2].mean() - chin) / hh
    r["mouth_depth"] = (lip[:, 1].mean() - f0) / hh

    # --- 色 (肌テクスチャの要約色)
    img, mp = m.image("Face_00_SKIN")
    a = img[img[:, :, 3] > 0.9][:, :3]
    r["skin_rgb"] = np.median(a, axis=0)
    r["skin_shade_mul"] = np.array(mp["vectorProperties"]["_ShadeColor"][:3])
    bimg, bmp = m.image("Body_00_SKIN")
    r["body_shade_mul"] = np.array(bmp["vectorProperties"]["_ShadeColor"][:3])
    r["outline_skin_m"] = mp["floatProperties"]["_OutlineWidth"] / 100
    r["outline_hair_m"] = max(
        x["floatProperties"].get("_OutlineWidth", 0) for x in m.j["extensions"]["VRM"]["materialProperties"]
        if "HAIR" in x["name"]) / 100
    r["shade_shift_face"] = mp["floatProperties"]["_ShadeShift"]
    r["shade_shift_body"] = bmp["floatProperties"]["_ShadeShift"]

    # --- 法線の編集量: 顔前面の頂点法線と面から計算した法線の角度差
    v = m.xyz(m.acc(face_skin[0]["attributes"]["POSITION"]))
    nv = m.xyz(m.acc(face_skin[0]["attributes"]["NORMAL"]))
    f = m.acc(face_skin[0]["indices"]).reshape(-1, 3).astype(int)
    wv, wf = weld(v, f)
    fn = np.cross(wv[wf[:, 1]] - wv[wf[:, 0]], wv[wf[:, 2]] - wv[wf[:, 0]])
    acc_n = np.zeros_like(wv)
    for k in range(3):
        np.add.at(acc_n, wf[:, k], fn)
    _, inv = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    geo = acc_n[inv.ravel()]
    geo /= np.linalg.norm(geo, axis=1)[:, None] + 1e-12
    used = np.linalg.norm(geo, axis=1) > 0.5
    geo *= np.sign(np.median((geo * nv).sum(1)[used]))
    front = used & (v[:, 1] > f0 + 0.05)
    ang = np.degrees(np.arccos(np.clip((geo * nv).sum(1)[front], -1, 1)))
    r["face_normal_dev_deg"] = float(np.median(ang))
    r["face_normal_dev_deg_p90"] = float(np.percentile(ang, 90))

    # --- 体: 骨の位置
    for b in ("hips", "spine", "chest", "upperChest", "neck", "head", "leftShoulder", "leftUpperArm",
              "leftLowerArm", "leftHand", "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
              "leftThumbProximal", "leftIndexProximal", "leftMiddleProximal", "leftRingProximal",
              "leftLittleProximal", "leftThumbDistal", "leftIndexDistal", "leftMiddleDistal",
              "leftRingDistal", "leftLittleDistal", "leftEye"):
        p = m.bone(b)
        r["bone_" + b] = n([abs(p[0]), p[1], p[2]])

    # --- 胴の断面 (股〜首)
    crotch = None
    for u in np.arange(0.5 * H, 0.65 * H, 0.002):
        segs = slice_segments(body_soup, 2, u)
        if len(segs) and np.abs(segs[:, :, 0]).min() < 0.003:
            crotch = float(u)
            break
    neck_top = chin + 0.02
    r["crotch_u"] = crotch / H
    torso_dirs = [np.array([np.sin(np.radians(a)), np.cos(np.radians(a))]) for a in TORSO_A]
    shoulder_u = m.bone("leftUpperArm")[2]
    levels = np.linspace(crotch + 0.012, neck_top, 34)
    rad, cen = [], []
    for u in levels:
        segs = slice_segments(body_soup, 2, u)
        xlim = 0.2
        if u > shoulder_u - 0.09:
            xlim = np.interp(u, [shoulder_u - 0.09, shoulder_u - 0.04, shoulder_u + 0.03, shoulder_u + 0.06],
                             [0.11, 0.10, 0.10, 0.05])
        keep = np.abs(segs[:, :, 0]).max(1) < xlim + 0.004
        segs = segs[keep]
        mids = segs.mean(1)
        fc = (mids[:, 1].max() + mids[:, 1].min()) / 2
        rad.append(ray_radius(segs, np.array([0.0, fc]), torso_dirs, 0.22) / H)
        cen.append(fc / H)
    r["torso_u"] = levels / H
    r["torso_fc"] = np.array(cen)
    r["torso_rad"] = np.array(rad)

    # --- 脚の断面 (付け根0 → 膝1 → 足首2)
    hip, knee, ankle = (m.bone(b) for b in ("leftUpperLeg", "leftLowerLeg", "leftFoot"))
    sign = np.sign(hip[0])
    limb_dirs = [np.array([np.cos(np.radians(a)), np.sin(np.radians(a))]) for a in LIMB_A]
    crad, ccen = [], []
    start = crotch - 0.01
    for s in LEG_S:
        u = start + (knee[2] - start) * s if s <= 1 else knee[2] + (ankle[2] - knee[2]) * (s - 1)
        segs = slice_segments(body_soup, 2, u)
        mids = segs.mean(1)
        segs = segs[(mids[:, 0] * sign > 0.0) & (np.abs(mids[:, 0]) < 0.19)]
        pts = segs.reshape(-1, 2)
        pts = pts * [sign, 1]
        cx, cf = (pts.max(0) + pts.min(0)) / 2
        segs = segs * [sign, 1]
        crad.append(ray_radius(segs, np.array([cx, cf]), limb_dirs, 0.13) / H)
        ccen.append([cx / H, cf / H, u / H])
    r["leg_rad"] = np.array(crad)
    r["leg_cen"] = np.array(ccen)

    # --- 腕の断面 (肩0 → 肘1 → 手首2)、T ポーズなので x 一定の面
    sh, el, wr = (m.bone(b) for b in ("leftUpperArm", "leftLowerArm", "leftHand"))
    arad, acen = [], []
    for s in ARM_S:
        x = sh[0] + (el[0] - sh[0]) * s if s <= 1 else el[0] + (wr[0] - el[0]) * (s - 1)
        segs = slice_segments(body_soup, 0, x)  # (f, u)
        mids = segs.mean(1)
        segs = segs[(np.abs(mids[:, 1] - sh[2]) < 0.075)]
        pts = segs.reshape(-1, 2)
        cf, cu = (pts.max(0) + pts.min(0)) / 2
        arad.append(ray_radius(segs, np.array([cf, cu]), limb_dirs, 0.07) / H)
        acen.append([abs(x) / H, cf / H, cu / H])
    r["arm_rad"] = np.array(arad)
    r["arm_cen"] = np.array(acen)

    # --- 手と足
    bv = body_soup.reshape(-1, 3)
    hand = bv[(np.abs(bv[:, 0]) > abs(wr[0])) & (bv[:, 2] > sh[2] - 0.1)]
    r["hand_len"] = (np.abs(hand[:, 0]).max() - abs(wr[0])) / H
    r["hand_width"] = np.ptp(hand[:, 1]) / H
    foot = bv[(bv[:, 2] < ankle[2] - 0.02) & (bv[:, 0] * sign > 0)]
    r["foot_len"] = np.ptp(foot[:, 1]) / H
    r["foot_width"] = np.ptp(foot[:, 0]) / H
    r["foot_back"] = foot[:, 1].min() / H
    r["foot_cx"] = np.median(np.abs(foot[:, 0])) / H

    # --- 髪: 房ごとの分割
    strands = []
    for _, p in m.prims("Hair"):
        v, f = m.tris(p)
        uv = m.acc(p["attributes"]["TEXCOORD_0"])
        used = np.unique(f)
        lab = components(f, len(v))
        for c_ in np.unique(lab[used]):
            idx = used[lab[used] == c_]
            tri = int((lab[f[:, 0]] == c_).sum())
            cols = len(np.unique(np.round(uv[idx, 0], 3)))
            rows = len(np.unique(np.round(uv[idx, 1], 3)))
            pts = v[idx]
            strands.append((tri, cols, rows, np.ptp(pts, axis=0).max()))
    s = np.array(strands, float)
    r["hair_strands"] = len(s)
    r["hair_tris"] = float(s[:, 0].sum())
    r["hair_cols"] = float(np.median(s[:, 1]))
    r["hair_rows"] = float(np.median(s[:, 2]))
    r["hair_len_med_m"] = float(np.median(s[:, 3]))
    hv = np.concatenate([m.tris(p)[0][np.unique(m.tris(p)[1])] for _, p in m.prims("Hair")])
    r["hair_top"] = (hv[:, 2].max() - crown) / hh
    r["hair_halfw"] = np.abs(hv[:, 0]).max() / hh

    # --- 表情キー
    face_mesh = next(x for x in m.j["meshes"] if x["name"].startswith("Face"))
    prim = face_mesh["primitives"][0]
    names = prim.get("extras", {}).get("targetNames") or face_mesh.get("extras", {}).get("targetNames") or []
    r["_morphs"] = [x.split("Fcl_")[-1] for x in names]
    r["_blend_groups"] = [g["name"] for g in m.j["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]]
    r["_bones"] = bone_tree(m)

    # --- 顔の部品分け
    r["_parts"] = [(nm.split("_00_")[-1].replace(" (Instance)", ""),
                    len(np.unique(m.acc(p["indices"]))), m.j["accessors"][p["indices"]]["count"] // 3,
                    m.image(nm)[1]["renderQueue"], m.image(nm)[1]["floatProperties"].get("_BlendMode"))
                   for nm, p in m.prims("Face")]
    r["mouth_loop_verts"] = len(lip)
    r["eye_loop_verts"] = len(eye)
    return r


def bone_tree(m):
    human = {n: b for b, n in m.bone_node.items()}
    lines = []

    def walk(i, depth):
        if i in human:
            b = human[i]
            if not any(k in b for k in ("Thumb", "Index", "Middle", "Ring", "Little")) and not b.startswith("right"):
                lines.append("  " * depth + b)
            depth += 1
        for c in m.j["nodes"][i].get("children", []):
            walk(c, depth)

    walk(m.bone_node["hips"], 0)
    return lines


# ---------------------------------------------------------------- まとめ
def summarize(results):
    out, spread = {}, {}
    for k in results[0]:
        if k.startswith("_"):
            continue
        a = np.array([x[k] for x in results], float)
        if a.ndim >= 3 or k in ("head_rad", "face_front", "skull_back", "torso_rad", "leg_rad", "arm_rad"):
            a = np.stack([fill_nan(x) for x in a])
        with np.errstate(invalid="ignore"):
            mean = np.nanmean(a, axis=0)
        if mean.ndim == 1 and np.isnan(mean).any():
            idx = np.arange(len(mean))
            bad = np.isnan(mean)
            mean[bad] = np.interp(idx[bad], idx[~bad], mean[~bad])
        out[k] = np.round(mean, 5).tolist()
        if a.ndim == 1:
            spread[k] = (float(np.nanmin(a)), float(np.nanmax(a)))
    return out, spread


def write_md(path, s, sp, results, names):
    H = s["height_m"]
    hh = s["head_h"] * H

    def row(label, key, unit=1.0, fmt="{:.3f}"):
        lo, hi = sp[key]
        return f"| {label} | {fmt.format(s[key] * unit)} | {fmt.format(lo * unit)}〜{fmt.format(hi * unit)} |"

    L = ["# VRoid 女性型の解析値 (analyze_vrm.py が生成)", "",
         f"対象 {len(names)} 体: " + ", ".join(n.split('/')[-1] for n in names) + "。",
         "fem_vroid は別トポロジー、男性型は対象外。数値は平均と最小〜最大。座標は前=+f、上=+u。", "",
         "## 頭身と長さ", "| 項目 | 平均 | 幅 |", "|---|---|---|",
         row("身長 (床〜頭皮の頂) m", "height_m"), row("頭身", "heads_tall", 1, "{:.2f}"),
         row("頭の高さ / 身長", "head_h"), row("あご先の高さ / 身長", "chin_u"),
         row("股の高さ / 身長", "crotch_u"), row("手の長さ / 身長", "hand_len"),
         row("足の長さ / 身長", "foot_len"), row("足の幅 / 身長", "foot_width"), "",
         "骨の高さ (身長比): " + ", ".join(f"{k[5:]} {s[k][2]:.3f}" for k in s if k.startswith("bone_")
                                     and not any(t in k for t in ("Thumb", "Index", "Middle", "Ring", "Little"))),
         "", "## 体の周囲 (身長比の断面から計算, m は平均身長換算)", "| 高さ u/H | 幅 m | 奥行き m | 周囲 m |", "|---|---|---|---|"]
    tr = np.array(s["torso_rad"])
    for i in range(0, len(s["torso_u"]), 3):
        rr = tr[i] * H
        a = np.radians(TORSO_A)
        pts = np.stack([rr * np.sin(a), rr * np.cos(a)], 1)
        pts = np.concatenate([pts, (pts * [-1, 1])[::-1][1:]])
        per = np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
        L.append(f"| {s['torso_u'][i]:.3f} | {2 * rr[len(rr) // 2]:.3f} | {rr[0] + rr[-1]:.3f} | {per:.3f} |")
    for key, label, ss in (("leg_rad", "脚 (0=付け根,1=膝,2=足首)", LEG_S), ("arm_rad", "腕 (0=肩,1=肘,2=手首)", ARM_S)):
        L += ["", f"{label}: " + ", ".join(
            f"{t}:{2 * np.pi * np.mean(np.array(s[key])[i]) * H:.3f}m" for i, t in enumerate(ss))]
    L += ["", "## 頭の輪郭 (t=0 あご先, 1 頭頂。幅・前・後は頭の高さ比)", "| t | 幅(全) | 前 | 後 |", "|---|---|---|---|"]
    hr = np.array(s["head_rad"])
    for i, t in enumerate(HEAD_T):
        L.append(f"| {t} | {2 * hr[i][HEAD_A.index(90)]:.3f} | {hr[i][0]:.3f} | {hr[i][-1]:.3f} |")
    L += ["", "## 顔の部品 (長さは頭の高さ比、t はあご先からの高さ)", "| 項目 | 平均 | 幅 |", "|---|---|---|"]
    for label, key in (("目の中心 x", "eye_cx"), ("目の中心 t", "eye_t"), ("目の開口 幅", "eye_w"), ("目の開口 高さ", "eye_h"),
                       ("虹彩の板 幅", "iris_w"), ("虹彩の板 高さ", "iris_h"), ("虹彩の塗り 幅", "iris_vis_w"), ("虹彩の塗り 高さ", "iris_vis_h"), ("虹彩の中心 t", "iris_t"),
                       ("ハイライト 横位置 (虹彩半幅比)", "glint_dx"), ("ハイライト 縦位置 (虹彩半高比)", "glint_du"),
                       ("ハイライト 幅", "glint_w"), ("ハイライト 高さ", "glint_h"),
                       ("眉の中心 x", "brow_cx"), ("眉の半幅", "brow_halfw"), ("まつ毛の半幅", "lash_halfw"),
                       ("口の高さ t", "mouth_t"), ("口の幅", "mouth_w"), ("鼻先の高さ t", "nose_t")):
        L.append(row(label, key))
    mid = len(s["brow_top"]) // 2
    L += ["", f"眉 (中央列): t {s['brow_bot'][mid]:.3f}〜{s['brow_top'][mid]:.3f}。"
          f"上まつ毛 (中央列): t {s['lash_bot'][mid]:.3f}〜{s['lash_top'][mid]:.3f}。",
          "", "## 目の構造と重ね順",
          "奥から: EyeExtra(隠し表情用) → EyeWhite(凹んだ皿、肌の開口と同じ境界) → EyeIris(別の板、BLEND=切り抜き) → "
          "EyeHighlight(虹彩とほぼ同じ位置の別の板、半透明) → 肌(開口) → Eyeline → Eyelash (renderQueue 4500 で最後)。",
          "| 部品 | 前後位置の中央 (頭の軸から, 頭高比) | 奥行きの幅 |", "|---|---|---|"]
    for k in ("white", "iris", "hilite"):
        L.append(f"| {k} | {s[k + '_depth']:.3f} | {s[k + '_depth_range']:.3f} |")
    L.append(f"| 開口の縁 | {min(s['eye_loop_depth']):.3f}〜{max(s['eye_loop_depth']):.3f} | |")
    L += ["", "## 顔メッシュの部品分けとエッジの流れ", f"開口の境界頂点: 目 {s['eye_loop_verts']:.0f}、口の切れ目 {s['mouth_loop_verts']:.0f}。"
          "目と口は同心状のループで囲み、口は閉じた切れ目の奥に口腔 (歯・舌) の別面。耳と後頭部の肌は別プリミティブ。",
          "| 材質 | 頂点 | 三角形 | renderQueue | BlendMode (0不透明,1切抜,2半透明) |", "|---|---|---|---|---|"]
    for p in results[0]["_parts"]:
        L.append("| " + " | ".join(str(x) for x in p) + " |")
    L += ["", "## 法線", f"顔前面の頂点法線は面の形から計算した法線と中央値 {s['face_normal_dev_deg']:.1f}°、90%値 "
          f"{s['face_normal_dev_deg_p90']:.1f}° ずれる (= 影を平らにする法線編集がある)。",
          "", "## テクスチャの配置と塗りの層 (目視)",
          "- 顔肌 1024²: 正面からの平面投影に近い1枚。層は 地色 → 周辺部の濃い肌色 → 頬の薄い赤み → まぶたの影 → 鼻の小さな線 → 唇の細い線。耳は四隅。",
          "- 虹彩 1024×512: 左右を横に並べる。層は 濃い外周 → 上が暗く下が明るい縦グラデ → 中央の瞳孔 → 下部の明るい三日月。ハイライトは別画像。",
          "- まつ毛・二重線・眉: 白〜灰の形に材質色を乗算 (色替えが材質だけで済む)。",
          "- 髪 512×1024: 縦の筋を持つ明度テクスチャ × 材質色。根元と毛先が暗く中ほどが明るい。別にツヤ (加算球・発光) 画像。",
          "- 体 2048²: 肌と下着・靴下を同じ画像に描き込み。",
          "", "## 影と輪郭線 (MToon)",
          f"- 影色の乗数: 顔 {np.round(s['skin_shade_mul'], 2).tolist()}、体 {np.round(s['body_shade_mul'], 2).tolist()}。",
          f"- ShadeShift: 顔 {s['shade_shift_face']:.2f} (ほぼ影が出ない)、体 {s['shade_shift_body']:.2f}。",
          f"- 輪郭線の幅: 肌 {s['outline_skin_m'] * 1000:.2f}mm、髪(裏髪) {s['outline_hair_m'] * 1000:.2f}mm。房 (Hair001) は輪郭線なし。",
          f"- 肌テクスチャの中央色 (sRGB): {np.round(np.array(s['skin_rgb']) * 255).astype(int).tolist()}。",
          "", "## 髪", "| モデル | 房の数 | 三角形 | 横の列 (中央値) | 縦の段 (中央値) | 房の長さ中央値 m |", "|---|---|---|---|---|---|"]
    for n, x in zip(names, results):
        L.append(f"| {n.split('/')[-1]} | {x['hair_strands']} | {x['hair_tris']:.0f} | {x['hair_cols']:.0f} | {x['hair_rows']:.0f} | {x['hair_len_med_m']:.3f} |")
    L += ["", f"房は UV の格子 (横数列 × 縦数段) を曲げた帯で、先端へ細くする。頭頂付近から放射状に出し、前髪・横・後ろで層にする。"
          "奥に頭皮を覆う裏髪の殻 (HairBack, 半透明の毛先) が1枚ある。"
          f"髪は頭皮の頂より頭高の {s['hair_top']:.3f} 倍高く、半幅は {s['hair_halfw']:.3f} 倍。",
          "", "## 骨の階層 (左側と体幹。指は省略)", "```"] + results[0]["_bones"] + ["```",
          "指は各3本の関節。髪と胸には揺れ骨 (springBone) が付く。", "",
          "## 表情キー", f"メッシュのモーフ {len(results[0]['_morphs'])} 個: " + ", ".join(results[0]["_morphs"]) + "。",
          "VRM の表情グループ: " + ", ".join(results[0]["_blend_groups"]) + "。", ""]
    Path(path).write_text("\n".join(L), encoding="utf-8")


def main():
    root, out_json, out_md = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    results = []
    for name in FEMALE:
        results.append(measure(root / (name + ".vrm")))
        r = results[-1]
        print(name, f"H={r['height_m']:.3f} heads={r['heads_tall']:.2f} eye=({r['eye_cx']:.3f},{r['eye_t']:.3f},"
              f"{r['eye_w']:.3f}x{r['eye_h']:.3f}) mouth={r['mouth_t']:.3f} strands={r['hair_strands']}", flush=True)
    s, sp = summarize(results)
    meta = {"HEAD_T": HEAD_T, "HEAD_A": HEAD_A, "FRONT_S": FRONT_S, "PROF_T": PROF_T, "TORSO_A": TORSO_A, "LIMB_A": LIMB_A,
            "LEG_S": LEG_S, "ARM_S": ARM_S, "models": len(results)}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({"meta": meta, "mean": s}), encoding="utf-8")
    write_md(out_md, s, sp, results, FEMALE)


if __name__ == "__main__":
    main()
