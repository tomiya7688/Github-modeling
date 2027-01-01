# ===== このファイルの地図 =====
# VRM を読んで女性型の寸法を測り、JSON と Markdown に出力する。
# 流れ: main -> measure (1体ずつ) -> summarize (平均と幅) -> write_md
# 読み込み: VRM クラス (acc, xyz, prims, tris, soup, bone, image)
# 図形の計算: slice_segments, ray_radius, fill_nan, weld, boundary_loops, components, painted, column_curve
# measure の順: load_soups -> measure_scale -> head_grid -> face_front -> profile -> eyes_mouth
#               -> colors -> normals -> body -> hair -> expressions -> face_parts
# Markdown の順: md_overview -> body -> head -> face_parts -> eye_structure -> mesh_normals
#                -> shading -> hair_rows -> rig_expressions
#
# VRoid 系の女性型 VRM を解析し、素体生成に使う要約寸法を出すスクリプト。
# 頭・顔・体・手足・髪の寸法を各モデルで測り、平均を JSON、平均と幅を Markdown に書き出す。
"""VRoid 系 VRM を直接解析して、女性型に共通する寸法を平均と幅で出す。

    python3 -I analyze_vrm.py <vroidフォルダ> <出力json> <出力md>

出力するのは要約値 (比率、高さごとの断面半径、曲線) だけで、頂点座標や画像は書き出さない。
座標は (x=左右, f=前, u=上)。長さの単位は身長 (床〜頭皮の頂) を 1 とする。
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みと定数 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# 解析対象のモデル
# 対象にする女性型の素体
FEMALE = [
    "beta/Darkness_Shibu", "beta/HairSample_Female", "beta/Sendagaya_Shibu", "beta/Sendagaya_Shino",
    "beta/Victoria_Rubin", "beta/Vita", "beta/Vivi", "stable/AvatarSample_A", "stable/AvatarSample_B",
]
# 断面を取る位置の定義 (頭の高さ・角度・横位置の割合)
# 測る位置の一覧。T, S は高さや長さの割合、A は角度 (度)
HEAD_T = [0, .02, .045, .07, .10, .13, .17, .21, .25, .29, .32, .35, .38, .41, .45, .50, .56, .63,
          .70, .77, .84, .90, .95, .98]
HEAD_A = [0, 8, 16, 25, 35, 48, 62, 76, 90, 110, 130, 155, 180]
FRONT_S = [0, .12, .25, .4, .55, .68, .8, .9, .96, 1.0]
PROF_T = [round(float(v), 4) for v in np.linspace(0.0, 0.62, 63)]
TORSO_A = list(range(0, 181, 15))
LIMB_A = list(range(0, 360, 30))
# 脚と腕の断面位置 (0=付け根, 1=中間の関節, 2=先の関節)
LEG_S = [0, .08, .18, .3, .45, .6, .72, .85, .94, 1.0, 1.08, 1.18, 1.3, 1.45, 1.6, 1.75, 1.88, 1.96]
ARM_S = [0, .12, .28, .45, .65, .82, .95, 1.05, 1.18, 1.35, 1.55, 1.75, 1.9, 2.0]


# ===== VRM の読み込み =====
# {
#   "責務": {"VRM": "VRM ファイル1体を読み、頂点・骨・画像を取り出せるようにする"},
#   "フィールド": {"j": "glTF の JSON", "bin": "バイナリ部分", "parent": "ノード番号から親ノード番号", "bone_node": "人型の骨名からノード番号"}
# }
class VRM:
    # {
    #   "責務": {"__init__": "VRM を読み込んで索引を作る"},
    #   "処理": ["JSON とバイナリを分ける", "親子関係と人型の骨の対応を作る"],
    #   "引数": {"path": "VRM ファイルのパス"},
    #   "戻り値": []
    # }
    def __init__(self, path):
        raw = Path(path).read_bytes()
        # ヘッダーの次に JSON の長さがあり、その後ろがバイナリ
        n = struct.unpack("<I", raw[12:16])[0]
        self.j = json.loads(raw[20:20 + n])
        self.bin = raw[28 + n:]
        j = self.j
        # 子ノードから親を引ける表と、人型の骨名からノードを引く表
        self.parent = {c: i for i, nd in enumerate(j["nodes"]) for c in nd.get("children", [])}
        self.bone_node = {b["bone"]: b["node"] for b in j["extensions"]["VRM"]["humanoid"]["humanBones"]}

    # {
    #   "責務": {"acc": "アクセサの内容を配列で返す"},
    #   "処理": ["型と位置を調べる", "間隔が詰まっていなければ要素を詰め直す"],
    #   "引数": {"i": "アクセサ番号"},
    #   "戻り値": {"array": "要素数×成分数の配列"}
    # }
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

    # {
    #   "責務": {"xyz": "glTF の座標を (x, 前, 上) に並べ替える"},
    #   "処理": ["軸を入れ替えて前後を反転する"],
    #   "引数": {"v": "glTF 座標の配列"},
    #   "戻り値": {"v": "(x, 前, 上) の配列"}
    # }
    @staticmethod
    def xyz(v):
        """glTF (VRM0 は -Z が正面) → (x, 前, 上)"""
        return np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1).astype(float)

    # {
    #   "責務": {"prims": "名前で絞ったプリミティブを順に返す"},
    #   "処理": ["メッシュ名の接頭辞と材質名の部分一致で絞る"],
    #   "引数": {"mesh_prefix": "メッシュ名の接頭辞", "key": "材質名に含まれる文字列"},
    #   "戻り値": {"generator": "(材質名, プリミティブ) を順に返す"}
    # }
    def prims(self, mesh_prefix, key=""):
        for m in self.j["meshes"]:
            if not m["name"].startswith(mesh_prefix):
                continue
            for p in m["primitives"]:
                name = self.j["materials"][p["material"]]["name"]
                if key in name:
                    yield name, p

    # {
    #   "責務": {"tris": "プリミティブの頂点と三角形を返す"},
    #   "処理": ["位置と添字を読む"],
    #   "引数": {"p": "プリミティブ"},
    #   "戻り値": {"v": "頂点", "f": "三角形の頂点番号"}
    # }
    def tris(self, p):
        v = self.xyz(self.acc(p["attributes"]["POSITION"]))
        f = self.acc(p["indices"]).reshape(-1, 3).astype(int)
        return v, f

    # {
    #   "責務": {"soup": "複数プリミティブを三角形の座標列にまとめる"},
    #   "処理": ["各三角形の頂点座標を連結する"],
    #   "引数": {"plist": "プリミティブの列"},
    #   "戻り値": {"soup": "三角形数×3×3 の配列"}
    # }
    def soup(self, plist):
        out = []
        for p in plist:
            v, f = self.tris(p)
            out.append(v[f])
        return np.concatenate(out)

    # {
    #   "責務": {"bone": "骨のワールド位置を返す"},
    #   "処理": ["親をたどって移動量を足す"],
    #   "引数": {"name": "人型の骨名"},
    #   "戻り値": {"p": "(x, 前, 上)"}
    # }
    def bone(self, name):
        q = self.bone_node[name]
        p = np.zeros(3)
        while q is not None:
            p += self.j["nodes"][q].get("translation", [0, 0, 0])
            q = self.parent.get(q)
        return np.array([p[0], -p[2], p[1]])

    # {
    #   "責務": {"image": "材質の主テクスチャと材質情報を返す"},
    #   "処理": ["材質を名前で探す", "埋め込み画像を読む"],
    #   "引数": {"mat_name": "材質名の一部"},
    #   "戻り値": {"img": "RGBA の配列", "material": "VRM の材質情報"}
    # }
    def image(self, mat_name):
        for m in self.j["extensions"]["VRM"]["materialProperties"]:
            if mat_name in m["name"]:
                s = self.j["textures"][m["textureProperties"]["_MainTex"]]["source"]
                bv = self.j["bufferViews"][self.j["images"][s]["bufferView"]]
                off = bv.get("byteOffset", 0)
                im = Image.open(io.BytesIO(self.bin[off:off + bv["byteLength"]])).convert("RGBA")
                return np.asarray(im).astype(float) / 255, m
        raise KeyError(mat_name)


# ===== 図形の計算 =====
# ---------------------------------------------------------------- 幾何の道具
# {
#   "責務": {"slice_segments": "三角形群を平面で切った線分を求める"},
#   "処理": ["平面をまたぐ三角形を選ぶ", "辺との交点を2つ取る"],
#   "引数": {"soup": "三角形の座標列", "axis": "切る軸の番号", "value": "切る位置"},
#   "戻り値": {"segs": "他の2軸の線分の配列"}
# }
def slice_segments(soup, axis, value):
    """三角形群を axis=value の面で切り、他の2軸の線分を返す"""
    d = soup[:, :, axis] - value
    # 面をまたぐ三角形だけを残す
    hit = (d.min(1) < 0) & (d.max(1) >= 0)
    t, d = soup[hit], d[hit]
    if not len(t):
        return np.zeros((0, 2, 2))
    others = [a for a in range(3) if a != axis]
    # 3辺のうち面と交わる2辺の交点を、線分の両端にする
    pts = np.full((len(t), 3, 2), np.nan)
    for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0))):
        cross = (d[:, a] < 0) != (d[:, b] < 0)
        w = d[cross, a] / (d[cross, a] - d[cross, b])
        pts[cross, k] = (t[cross, a] + w[:, None] * (t[cross, b] - t[cross, a]))[:, others]
    order = np.argsort(np.isnan(pts[:, :, 0]), axis=1, kind="stable")[:, :2]
    return pts[np.arange(len(t))[:, None], order]


# {
#   "責務": {"ray_radius": "中心から各方向の断面の半径を測る"},
#   "処理": ["光線と線分の交点を求める", "上限内で最も遠い距離を取る"],
#   "引数": {"segs": "線分の配列", "center": "中心", "dirs": "方向の列", "rmax": "距離の上限"},
#   "戻り値": {"out": "方向ごとの距離 (当たらなければ nan)"}
# }
def ray_radius(segs, center, dirs, rmax):
    """center から各方向へ伸ばした光線が線分に当たる最も遠い距離 (rmax 以内)。無ければ nan"""
    out = np.full(len(dirs), np.nan)
    if not len(segs):
        return out
    # 光線と各線分の交点を解いて、一番遠いものを取る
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


# {
#   "責務": {"fill_nan": "2次元配列の欠損を補間で埋める"},
#   "処理": ["行方向に補間する", "残りを列方向に補間する"],
#   "引数": {"a": "欠損を含む配列"},
#   "戻り値": {"a": "埋めた配列"}
# }
def fill_nan(a):
    a = np.array(a, float)
    # 先に行方向、残った欠損を列方向に埋める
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


# {
#   "責務": {"weld": "同じ位置の頂点をまとめる"},
#   "処理": ["座標を丸めて重複を除く", "面の添字を付け替える"],
#   "引数": {"v": "頂点", "f": "面"},
#   "戻り値": {"v": "まとめた頂点", "f": "付け替えた面"}
# }
def weld(v, f):
    uq, inv = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    return uq, inv.ravel()[f]


# {
#   "責務": {"boundary_loops": "メッシュの穴の縁を成分ごとに取り出す"},
#   "処理": ["1面しか使わない辺を集める", "つながりごとにまとめる"],
#   "引数": {"v": "頂点", "f": "面"},
#   "戻り値": {"loops": "縁の頂点座標の配列の列"}
# }
def boundary_loops(v, f):
    v, f = weld(v, f)
    # 1つの面にしか属さない辺が穴の縁
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    ue, c = np.unique(e, axis=0, return_counts=True)
    adj = {}
    for a, b in ue[c == 1]:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    # つながっている縁をたどってまとめる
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


# {
#   "責務": {"components": "面でつながった頂点の集まりに番号を付ける"},
#   "処理": ["面内の最小番号を広げて収束させる"],
#   "引数": {"f": "面", "n": "頂点数"},
#   "戻り値": {"lab": "頂点ごとの成分番号"}
# }
def components(f, n):
    lab = np.arange(n)
    # 隣の小さい番号を伝えていき、変化がなくなれば終わる
    while True:
        m = lab[f].min(1)
        new = lab.copy()
        for k in range(3):
            np.minimum.at(new, f[:, k], m)
        new = new[new]
        if (new == lab).all():
            return lab
        lab = new


# {
#   "責務": {"painted": "テクスチャで塗られた部分を3次元の点群にする"},
#   "処理": ["三角形内を細かく標本化する", "UV の画素の不透明な点だけ残す"],
#   "引数": {"vrm": "VRM", "prim": "プリミティブ", "mat": "材質名", "thresh": "アルファの閾値", "res": "未使用", "window": "未使用", "u0": "未使用"},
#   "戻り値": {"points": "座標", "colors": "色"}
# }
def painted(vrm, prim, mat, thresh=0.45, res=1600, window=0.25, u0=0.0):
    """材質の不透明な部分を正面投影した点群 (x, u, 色)。三角形内を細かく標本化する"""
    v = vrm.xyz(vrm.acc(prim["attributes"]["POSITION"]))
    uv = vrm.acc(prim["attributes"]["TEXCOORD_0"]).astype(float)
    f = vrm.acc(prim["indices"]).reshape(-1, 3).astype(int)
    img, _ = vrm.image(mat)
    # 三角形の中の点を重心座標で作り、UV から色を取る
    g = np.linspace(0, 1, 24)
    bc = np.array([(a, b, 1 - a - b) for a in g for b in g if a + b <= 1 + 1e-9])
    p = np.einsum("kc,tcd->tkd", bc, v[f]).reshape(-1, 3)
    q = np.einsum("kc,tcd->tkd", bc, uv[f]).reshape(-1, 2) % 1.0
    h, w = img.shape[:2]
    c = img[np.minimum((q[:, 1] * h).astype(int), h - 1), np.minimum((q[:, 0] * w).astype(int), w - 1)]
    keep = c[:, 3] > thresh
    return p[keep], c[keep]


# {
#   "責務": {"column_curve": "点群を横に区切って列ごとの上端と下端を求める"},
#   "処理": ["列ごとに点を選んで百分位を取る"],
#   "引数": {"pts": "点群", "cx": "中心の x", "halfw": "半幅", "n": "列数"},
#   "戻り値": {"xs": "列の位置 (-1〜1)", "top": "上端", "bot": "下端"}
# }
def column_curve(pts, cx, halfw, n=17):
    """右目 (x>0) 側の点群を幅方向 n 列に分け、列ごとの上端と下端を返す"""
    # 列ごとに、外れ値を避けて上下 2% と 98% の位置を取る
    xs = np.linspace(-1, 1, n)
    top, bot = np.full(n, np.nan), np.full(n, np.nan)
    for i, s in enumerate(xs):
        sel = np.abs(pts[:, 0] - (cx + s * halfw)) < halfw / (n - 1)
        if sel.sum() > 3:
            top[i] = np.percentile(pts[sel, 2], 98)
            bot[i] = np.percentile(pts[sel, 2], 2)
    return xs, top, bot


# ===== 頭と顔の測定 =====
# ---------------------------------------------------------------- 1体の測定
# {
#   "責務": {"measure_head_grid": "高さと角度ごとの頭の半径を測る"},
#   "処理": ["各高さで断面を切って光線で測る"],
#   "引数": {"r": "測定値を書き込む辞書", "head_soup": "頭の三角形群", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def measure_head_grid(r, head_soup, chin, hh, f0):
    dirs = [np.array([np.sin(np.radians(a)), np.cos(np.radians(a))]) for a in HEAD_A]
    grid = []
    for t in HEAD_T:
        u = chin + max(t, 0.008) * hh
        segs = slice_segments(head_soup, 2, u)
        rad = ray_radius(segs, np.array([0.0, f0]), dirs, 0.14)
        grid.append(rad / hh)
    r["head_rad"] = np.array(grid)


# {
#   "責務": {"measure_face_front": "顔の半幅と前面の奥行きを測る"},
#   "処理": ["高さごとに断面の幅を取る", "横位置ごとの最前面を取る", "後頭部の半径を埋める"],
#   "引数": {"r": "測定値を書き込む辞書", "face_soup": "顔の肌の三角形群", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def measure_face_front(r, face_soup, chin, hh, f0):
    halfw, front = [], []
    # 高さごとに顔を切り、幅と、横位置ごとの前面の奥行きを測る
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
    back = fill_nan(np.array(r["head_rad"])[:, HEAD_A.index(90):])
    r["skull_back"] = back


# {
#   "責務": {"measure_profile": "横顔の曲線と鼻の高さを測る"},
#   "処理": ["正中線の前面を高さごとに測る", "最も出た高さを鼻にする"],
#   "引数": {"r": "測定値を書き込む辞書", "face_soup": "顔の肌の三角形群", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)", "H": "身長 (m)"},
#   "戻り値": []
# }
def measure_profile(r, face_soup, chin, hh, f0, H):
    # 高さごとに正面方向の距離を測り、突き出しが最大の所を鼻先にする
    prof = []
    for t in PROF_T:
        u = chin + max(t, 0.004) * hh
        prof.append(ray_radius(slice_segments(face_soup, 2, u), np.array([0.0, f0]), [np.array([0.0, 1.0])],
                               0.2)[0] / hh)
    r["face_profile"] = np.array(prof)
    r["head_axis_f"] = f0 / H
    nose_i = int(np.nanargmax(np.where(np.array(PROF_T) > 0.15, prof, np.nan)))
    r["nose_t"] = PROF_T[nose_i]


# ===== 目と口の測定 =====
# {
#   "責務": {"measure_eye_opening": "目の開口の輪郭を測る"},
#   "処理": ["肌の穴から目の縁を選ぶ", "等角度に再標本化する", "位置と大きさを記録する"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "face_skin": "顔の肌のプリミティブ", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"loops": "穴の縁の列", "eye": "目の縁", "c": "開口の中心"}
# }
def measure_eye_opening(r, m, face_skin, chin, hh, f0):
    # 肌の穴の縁のうち、右側で小さいものを目の開口にする
    skin_v, skin_f = m.tris(face_skin[0])
    loops = boundary_loops(skin_v, skin_f)
    eyes = [l for l in loops if len(l) >= 16 and l[:, 0].mean() > 0.02 and np.ptp(l[:, 0]) < 0.06]
    eye = max(eyes, key=len)
    c = np.array([(eye[:, 0].min() + eye[:, 0].max()) / 2, (eye[:, 2].min() + eye[:, 2].max()) / 2])
    ew, eh = np.ptp(eye[:, 0]) / 2, np.ptp(eye[:, 2]) / 2
    ang = np.arctan2((eye[:, 2] - c[1]) / eh, (eye[:, 0] - c[0]) / ew)
    order = np.argsort(ang)
    # 開口の輪郭を15°刻みに再標本化する
    grid_a = np.radians(np.arange(0, 360, 15))
    ox = np.interp(grid_a, ang[order], eye[order, 0], period=2 * np.pi)
    ou = np.interp(grid_a, ang[order], eye[order, 2], period=2 * np.pi)
    of = np.interp(grid_a, ang[order], eye[order, 1], period=2 * np.pi)
    # 中心・大きさと輪郭を、頭の高さとの比で記録する
    r["eye_cx"] = c[0] / hh
    r["eye_t"] = (c[1] - chin) / hh
    r["eye_w"] = 2 * ew / hh
    r["eye_h"] = 2 * eh / hh
    r["eye_loop"] = np.stack([(ox - c[0]) / hh, (ou - c[1]) / hh], axis=1)
    r["eye_loop_depth"] = (of - f0) / hh
    return loops, eye, c


# {
#   "責務": {"measure_eye_plates": "虹彩・ハイライト・白目の板を測る"},
#   "処理": ["右目側の頂点の大きさと位置と奥行きを取る"],
#   "引数": {"r": "測定値を書き込む辞書", "part": "顔の部品を取り出す関数", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def measure_eye_plates(r, part, chin, hh, f0):
    # 虹彩・ハイライト・白目の順に、右目側の外接範囲を取る
    for key, label in (("EyeIris", "iris"), ("EyeHighlight", "hilite"), ("EyeWhite", "white")):
        _, p, v = part(key)
        s = v[v[:, 0] > 0]
        r[label + "_w"] = np.ptp(s[:, 0]) / hh
        r[label + "_h"] = np.ptp(s[:, 2]) / hh
        r[label + "_cx"] = (s[:, 0].min() + s[:, 0].max()) / 2 / hh
        r[label + "_t"] = ((s[:, 2].min() + s[:, 2].max()) / 2 - chin) / hh
        r[label + "_depth"] = (np.median(s[:, 1]) - f0) / hh
        r[label + "_depth_range"] = np.ptp(s[:, 1]) / hh


# {
#   "責務": {"measure_glint": "ハイライトの塗り位置を測る"},
#   "処理": ["塗られた点の中心と幅を虹彩比で記録する"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "part": "顔の部品を取り出す関数", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)"},
#   "戻り値": []
# }
def measure_glint(r, m, part, chin, hh):
    name, p, _ = part("EyeHighlight")
    # 塗られたハイライトの中心と大きさを、虹彩との比にする
    pts, col = painted(m, p, name, 0.5)
    s = pts[:, 0] > 0
    if s.any():
        r["glint_dx"] = (np.median(pts[s, 0]) - r["iris_cx"] * hh) / (r["iris_w"] * hh / 2)
        r["glint_du"] = (np.median(pts[s, 2]) - chin - r["iris_t"] * hh) / (r["iris_h"] * hh / 2)
        r["glint_w"] = np.ptp(np.percentile(pts[s, 0], [2, 98])) / hh
        r["glint_h"] = np.ptp(np.percentile(pts[s, 2], [2, 98])) / hh


# {
#   "責務": {"measure_iris_ear": "虹彩の塗りの大きさと耳の範囲を測る"},
#   "処理": ["塗られた虹彩の幅と高さを取る", "耳の外接範囲を取る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "face_skin": "顔の肌のプリミティブ", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def measure_iris_ear(r, m, face_skin, chin, hh, f0):
    # 虹彩の実際に塗られた大きさ (板より小さい) と耳の外接範囲
    (name, p), = list(m.prims("Face", "EyeIris"))
    pts, col = painted(m, p, name, 0.5)
    pts = pts[pts[:, 0] > 0]
    r["iris_vis_w"] = np.ptp(pts[:, 0]) / hh
    r["iris_vis_h"] = np.ptp(pts[:, 2]) / hh
    # 耳は顔肌の2番目の部品の頂点から範囲を取る
    ev, ef = m.tris(face_skin[1])
    ev = ev[np.unique(ef)]
    ev = ev[ev[:, 0] > 0]
    r["ear_box"] = np.array([ev[:, 0].max(), ev[:, 1].min() - f0, ev[:, 1].max() - f0,
                             ev[:, 2].min() - chin, ev[:, 2].max() - chin]) / hh


# {
#   "責務": {"measure_eye_lines": "二重線・まつ毛・眉の上下の曲線を測る"},
#   "処理": ["塗られた点を列に分ける", "空なら欠損にする"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "part": "顔の部品を取り出す関数", "c": "目の開口の中心 (x, 上)", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)"},
#   "戻り値": []
# }
def measure_eye_lines(r, m, part, c, chin, hh):
    # 二重線・まつ毛・眉を順に、列ごとの上端と下端にする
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


# {
#   "責務": {"measure_mouth": "口の切れ目の幅と位置を測る"},
#   "処理": ["中央の穴の縁を唇とみなす"],
#   "引数": {"r": "測定値を書き込む辞書", "loops": "穴の縁の列", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"lip": "唇の縁の点群"}
# }
def measure_mouth(r, loops, chin, hh, f0):
    # 中央の小さい穴の縁のうち、一番大きいものを口にする
    mouth = [l for l in loops if abs(l[:, 0].mean()) < 0.005 and np.ptp(l[:, 0]) < 0.06]
    lip = max(mouth, key=len)
    r["mouth_w"] = np.ptp(lip[:, 0]) / hh
    r["mouth_t"] = (lip[:, 2].mean() - chin) / hh
    r["mouth_depth"] = (lip[:, 1].mean() - f0) / hh
    return lip


# ===== 色と法線の測定 =====
# {
#   "責務": {"measure_colors": "肌の色と影と輪郭線の設定を読む"},
#   "処理": ["テクスチャの中央値を取る", "MToon の値を読む"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM"},
#   "戻り値": []
# }
def measure_colors(r, m):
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


# 面の向きから頂点法線を計算し直し、元の法線との角度差を測る
# {
#   "責務": {"measure_normals": "顔の法線の編集量を測る"},
#   "処理": ["面から法線を計算する", "元の法線との角度差を取る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "face_skin": "顔の肌のプリミティブ", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": []
# }
def measure_normals(r, m, face_skin, f0):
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
    # 面から求めた法線の向きを元の法線に合わせる
    geo *= np.sign(np.median((geo * nv).sum(1)[used]))
    front = used & (v[:, 1] > f0 + 0.05)
    ang = np.degrees(np.arccos(np.clip((geo * nv).sum(1)[front], -1, 1)))
    r["face_normal_dev_deg"] = float(np.median(ang))
    r["face_normal_dev_deg_p90"] = float(np.percentile(ang, 90))


# ===== 体の測定 =====
# {
#   "責務": {"measure_bones": "人型の骨の位置を記録する"},
#   "処理": ["主な骨を身長比にする"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "n": "長さを身長比にする関数"},
#   "戻り値": []
# }
def measure_bones(r, m, n):
    for b in ("hips", "spine", "chest", "upperChest", "neck", "head", "leftShoulder", "leftUpperArm",
              "leftLowerArm", "leftHand", "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
              "leftThumbProximal", "leftIndexProximal", "leftMiddleProximal", "leftRingProximal",
              "leftLittleProximal", "leftThumbDistal", "leftIndexDistal", "leftMiddleDistal",
              "leftRingDistal", "leftLittleDistal", "leftEye"):
        p = m.bone(b)
        r["bone_" + b] = n([abs(p[0]), p[1], p[2]])


# {
#   "責務": {"measure_torso": "胴の断面を測る"},
#   "処理": ["股の高さを探す", "高さごとに腕を除いて半径を測る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "body_soup": "体の肌の三角形群", "chin": "あご先の高さ (m)", "H": "身長 (m)"},
#   "戻り値": {"crotch": "股の高さ"}
# }
def measure_torso(r, m, body_soup, chin, H):
    crotch = None
    # 股の高さは中央に隙間がなくなる最初の高さ
    for u in np.arange(0.5 * H, 0.65 * H, 0.002):
        segs = slice_segments(body_soup, 2, u)
        if len(segs) and np.abs(segs[:, :, 0]).min() < 0.003:
            crotch = float(u)
            break
    neck_top = chin + 0.02
    r["crotch_u"] = crotch / H
    torso_dirs = [np.array([np.sin(np.radians(a)), np.cos(np.radians(a))]) for a in TORSO_A]
    shoulder_u = m.bone("leftUpperArm")[2]
    # 高さごとに断面を切り、中心の前後位置と角度ごとの半径を取る
    # 胴の断面。肩の高さ付近は腕を除く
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
    return crotch


# {
#   "責務": {"measure_legs": "脚の断面を測る"},
#   "処理": ["付け根から足首までの位置で切る", "中心と半径を取る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "body_soup": "体の肌の三角形群", "crotch": "股の高さ (m)", "H": "身長 (m)"},
#   "戻り値": {"ankle": "足首の位置", "sign": "左脚の符号", "limb_dirs": "測る向き"}
# }
def measure_legs(r, m, body_soup, crotch, H):
    hip, knee, ankle = (m.bone(b) for b in ("leftUpperLeg", "leftLowerLeg", "leftFoot"))
    sign = np.sign(hip[0])
    limb_dirs = [np.array([np.cos(np.radians(a)), np.sin(np.radians(a))]) for a in LIMB_A]
    crad, ccen = [], []
    start = crotch - 0.01
    # 脚は付け根→膝→足首の割合で高さを決めて断面を測る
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
    return ankle, sign, limb_dirs


# {
#   "責務": {"measure_arms": "腕の断面を測る"},
#   "処理": ["x 一定の面で切る", "中心と半径を取る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "body_soup": "体の肌の三角形群", "limb_dirs": "手足の断面を測る向き", "H": "身長 (m)"},
#   "戻り値": {"sh": "肩の位置", "wr": "手首の位置"}
# }
def measure_arms(r, m, body_soup, limb_dirs, H):
    sh, el, wr = (m.bone(b) for b in ("leftUpperArm", "leftLowerArm", "leftHand"))
    arad, acen = [], []
    # 腕は肩→肘→手首の割合で左右位置を決めて断面を測る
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
    return sh, wr


# {
#   "責務": {"measure_hands_feet": "手と足の大きさを測る"},
#   "処理": ["手首より先と足首より下の点の広がりを取る"],
#   "引数": {"r": "測定値を書き込む辞書", "body_soup": "体の肌の三角形群", "sh": "肩の骨の位置", "wr": "手首の骨の位置", "ankle": "足首の骨の位置", "sign": "左脚の x の符号", "H": "身長 (m)"},
#   "戻り値": []
# }
def measure_hands_feet(r, body_soup, sh, wr, ankle, sign, H):
    # 手は手首より外側、足は足首より下の頂点から大きさを取る
    bv = body_soup.reshape(-1, 3)
    hand = bv[(np.abs(bv[:, 0]) > abs(wr[0])) & (bv[:, 2] > sh[2] - 0.1)]
    r["hand_len"] = (np.abs(hand[:, 0]).max() - abs(wr[0])) / H
    r["hand_width"] = np.ptp(hand[:, 1]) / H
    foot = bv[(bv[:, 2] < ankle[2] - 0.02) & (bv[:, 0] * sign > 0)]
    r["foot_len"] = np.ptp(foot[:, 1]) / H
    r["foot_width"] = np.ptp(foot[:, 0]) / H
    r["foot_back"] = foot[:, 1].min() / H
    r["foot_cx"] = np.median(np.abs(foot[:, 0])) / H


# ===== 髪・表情・部品の測定 =====
# {
#   "責務": {"measure_hair": "髪の房の分割と大きさを測る"},
#   "処理": ["面のつながりで房に分ける", "列数・段数・長さを数える"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "crown": "頭頂の高さ (m)", "hh": "頭の高さ (m)"},
#   "戻り値": []
# }
def measure_hair(r, m, crown, hh):
    strands = []
    # 髪の面を、つながった房ごとに数える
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


# 表情と骨
# {
#   "責務": {"measure_expressions": "表情キーと骨の階層を記録する"},
#   "処理": ["モーフ名と表情グループと骨の一覧を読む"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM"},
#   "戻り値": []
# }
def measure_expressions(r, m):
    face_mesh = next(x for x in m.j["meshes"] if x["name"].startswith("Face"))
    prim = face_mesh["primitives"][0]
    names = prim.get("extras", {}).get("targetNames") or face_mesh.get("extras", {}).get("targetNames") or []
    r["_morphs"] = [x.split("Fcl_")[-1] for x in names]
    r["_blend_groups"] = [g["name"] for g in m.j["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]]
    r["_bones"] = bone_tree(m)


# 顔の部品
# {
#   "責務": {"measure_face_parts": "顔の材質ごとの部品構成を記録する"},
#   "処理": ["頂点数・三角形数・描画順を取る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM"},
#   "戻り値": []
# }
def measure_face_parts(r, m):
    r["_parts"] = [(nm.split("_00_")[-1].replace(" (Instance)", ""),
                    len(np.unique(m.acc(p["indices"]))), m.j["accessors"][p["indices"]]["count"] // 3,
                    m.image(nm)[1]["renderQueue"], m.image(nm)[1]["floatProperties"].get("_BlendMode"))
                   for nm, p in m.prims("Face")]


# ===== 全体の測定 =====
# {
#   "責務": {"load_soups": "肌の三角形群を集める"},
#   "処理": ["体と顔の肌を取り出す", "頭の高さより上の体を顔に足す"],
#   "引数": {"m": "読み込んだ VRM"},
#   "戻り値": {"body_soup": "体", "face_skin": "顔の肌のプリミティブ", "face_soup": "顔", "head_soup": "頭"}
# }
def load_soups(m):
    # 体と顔の肌の三角形を集める
    body = [p for _, p in m.prims("Body", "SKIN")]
    body_soup = m.soup(body)
    face_skin = [p for _, p in m.prims("Face", "Face_00_SKIN")]
    face_soup = m.soup(face_skin[:1])
    head_soup = np.concatenate([face_soup, body_soup[body_soup[:, :, 2].min(1) > m.bone("head")[2] - 0.01]])
    return body_soup, face_skin, face_soup, head_soup


# 身長と頭の大きさ (以降の比の基準)
# {
#   "責務": {"measure_scale": "身長と頭の大きさを測る"},
#   "処理": ["頭頂を身長にする", "顔の中央前面の下端をあご先にする", "頭身を記録する"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "face_soup": "顔の肌の三角形群", "head_soup": "頭の三角形群"},
#   "戻り値": {"crown": "頭頂の高さ", "H": "身長", "n": "身長比にする関数", "chin": "あご先の高さ", "hh": "頭の高さ", "f0": "頭の軸"}
# }
def measure_scale(r, m, face_soup, head_soup):
    # 身長は頭皮の頂の高さ
    crown = max(head_soup[:, :, 2].max(), face_soup[:, :, 2].max())
    H = float(crown)
    n = lambda a: np.asarray(a, float) / H

    # --- 頭
    # あご先は顔の中央前面の最も低い点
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
    return crown, H, n, chin, hh, f0


# ===== 部品ごとの呼び出し =====
# {
#   "責務": {"face_part": "顔の部品を1つ取り出す"},
#   "処理": ["材質名で探して使う頂点だけにする"],
#   "引数": {"m": "読み込んだ VRM", "key": "材質名の一部"},
#   "戻り値": {"name": "材質名", "p": "プリミティブ", "v": "頂点"}
# }
def face_part(m, key):
    (name, p), = list(m.prims("Face", key))
    v, f = m.tris(p)
    v = v[np.unique(f)]
    return name, p, v


# {
#   "責務": {"measure_eyes_mouth": "目と口を測る"},
#   "処理": ["開口を測る", "板とハイライトと耳を測る", "まつ毛と眉を測る", "口を測る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "face_skin": "顔の肌のプリミティブ", "chin": "あご先の高さ (m)", "hh": "頭の高さ (m)", "f0": "頭の軸の前後位置 (m)"},
#   "戻り値": {"lip": "唇の縁の点群", "eye": "目の縁の点群"}
# }
def measure_eyes_mouth(r, m, face_skin, chin, hh, f0):
    loops, eye, c = measure_eye_opening(r, m, face_skin, chin, hh, f0)
    part = lambda key: face_part(m, key)
    measure_eye_plates(r, part, chin, hh, f0)
    measure_glint(r, m, part, chin, hh)
    measure_iris_ear(r, m, face_skin, chin, hh, f0)
    measure_eye_lines(r, m, part, c, chin, hh)
    lip = measure_mouth(r, loops, chin, hh, f0)
    return lip, eye


# {
#   "責務": {"measure_body": "首から下を測る"},
#   "処理": ["骨を記録する", "胴・脚・腕・手足を順に測る"],
#   "引数": {"r": "測定値を書き込む辞書", "m": "読み込んだ VRM", "body_soup": "体の肌の三角形群", "n": "長さを身長比にする関数", "chin": "あご先の高さ (m)", "H": "身長 (m)"},
#   "戻り値": []
# }
def measure_body(r, m, body_soup, n, chin, H):
    measure_bones(r, m, n)
    crotch = measure_torso(r, m, body_soup, chin, H)
    ankle, sign, limb_dirs = measure_legs(r, m, body_soup, crotch, H)
    sh, wr = measure_arms(r, m, body_soup, limb_dirs, H)
    measure_hands_feet(r, body_soup, sh, wr, ankle, sign, H)


# ===== 1体を測る =====
# {
#   "責務": {"measure": "VRM 1体の寸法を測る"},
#   "処理": ["肌を集める", "頭を測る", "目と口を測る", "色と法線を測る", "体を測る", "髪と表情と部品を記録する"],
#   "引数": {"path": "VRM ファイルのパス"},
#   "戻り値": {"r": "測定値の辞書"}
# }
def measure(path):
    m = VRM(path)
    r = {}
    # 体と顔の肌の三角形を集める
    body_soup, face_skin, face_soup, head_soup = load_soups(m)
    crown, H, n, chin, hh, f0 = measure_scale(r, m, face_soup, head_soup)
    measure_head_grid(r, head_soup, chin, hh, f0)
    measure_face_front(r, face_soup, chin, hh, f0)
    measure_profile(r, face_soup, chin, hh, f0, H)
    lip, eye = measure_eyes_mouth(r, m, face_skin, chin, hh, f0)
    measure_colors(r, m)
    measure_normals(r, m, face_skin, f0)
    measure_body(r, m, body_soup, n, chin, H)
    measure_hair(r, m, crown, hh)
    measure_expressions(r, m)
    measure_face_parts(r, m)
    r["mouth_loop_verts"] = len(lip)
    r["eye_loop_verts"] = len(eye)
    return r


# ===== 骨の階層 =====
# {
#   "責務": {"bone_tree": "人型の骨の階層を字下げした文字列にする"},
#   "処理": ["腰から子をたどる", "指と右側は省く"],
#   "引数": {"m": "VRM"},
#   "戻り値": {"lines": "行の列"}
# }
def bone_tree(m):
    human = {n: b for b, n in m.bone_node.items()}
    lines = []

    # {
    #   "責務": {"walk": "ノードを再帰的にたどって行を追加する"},
    #   "処理": ["人型の骨なら行を足して字下げを深くする", "子へ進む"],
    #   "引数": {"i": "ノード番号", "depth": "字下げの深さ"},
    #   "戻り値": []
    # }
    def walk(i, depth):
        if i in human:
            b = human[i]
            if not any(k in b for k in ("Thumb", "Index", "Middle", "Ring",
                                        "Little")) and not b.startswith("right"):
                lines.append("  " * depth + b)
            depth += 1
        for c in m.j["nodes"][i].get("children", []):
            walk(c, depth)

    walk(m.bone_node["hips"], 0)
    return lines


# ===== 複数体のまとめ =====
# ---------------------------------------------------------------- まとめ
# {
#   "責務": {"summarize": "全モデルの測定値を平均と幅にまとめる"},
#   "処理": ["配列に積んで欠損を埋める", "平均を取る", "単一の数値は最小と最大も記録する"],
#   "引数": {"results": "測定値の辞書の列"},
#   "戻り値": {"out": "平均値の辞書", "spread": "(最小, 最大) の辞書"}
# }
def summarize(results):
    out, spread = {}, {}
    # 全モデルの同じ項目を重ね、欠損を埋めてから平均する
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


# ===== Markdown の組み立て =====
# {
#   "責務": {"md_overview": "見出しと頭身の表を作る"},
#   "処理": ["対象モデルと身長・骨の高さを並べる"],
#   "引数": {"s": "全モデルの平均値", "names": "モデル名の列", "row": "表の1行を作る関数"},
#   "戻り値": {"L": "作成した行の列"}
# }
def md_overview(s, names, row):
    L = ["# VRoid 女性型の解析値 (analyze_vrm.py が生成)", "",
         f"対象 {len(names)} 体: " + ", ".join(n.split('/')[-1] for n in names) + "。",
         "fem_vroid は別トポロジー、男性型は対象外。数値は平均と最小〜最大。座標は前=+f、上=+u。", "",
         "## 頭身と長さ", "| 項目 | 平均 | 幅 |", "|---|---|---|",
         row("身長 (床〜頭皮の頂) m", "height_m"), row("頭身", "heads_tall", 1, "{:.2f}"),
         row("頭の高さ / 身長", "head_h"), row("あご先の高さ / 身長", "chin_u"),
         row("股の高さ / 身長", "crotch_u"), row("手の長さ / 身長", "hand_len"),
         row("足の長さ / 身長", "foot_len"), row("足の幅 / 身長", "foot_width"), "",
         "骨の高さ (身長比): " + ", ".join(f"{k[5:]} {s[k][2]:.3f}" for k in s if k.startswith("bone_")
                                     and not any(t in k for t in ("Thumb", "Index", "Middle", "Ring",
                                             "Little"))),
         "", "## 体の周囲 (身長比の断面から計算, m は平均身長換算)", "| 高さ u/H | 幅 m | 奥行き m | 周囲 m |", "|---|---|---|---|"]
    return L


# {
#   "責務": {"md_body": "体の周囲の表を追加する"},
#   "処理": ["断面半径から幅・奥行き・周囲を計算する", "脚と腕の周囲を足す"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値", "H": "身長 (m)"},
#   "戻り値": []
# }
def md_body(L, s, H):
    tr = np.array(s["torso_rad"])
    # 胴の断面の半径は右半分だけなので、左右に写して周囲の長さを出す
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


# {
#   "責務": {"md_head": "頭の輪郭の表を追加する"},
#   "処理": ["高さごとの幅・前・後を並べる"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値"},
#   "戻り値": []
# }
def md_head(L, s):
    L += ["", "## 頭の輪郭 (t=0 あご先, 1 頭頂。幅・前・後は頭の高さ比)", "| t | 幅(全) | 前 | 後 |", "|---|---|---|---|"]
    hr = np.array(s["head_rad"])
    for i, t in enumerate(HEAD_T):
        L.append(f"| {t} | {2 * hr[i][HEAD_A.index(90)]:.3f} | {hr[i][0]:.3f} | {hr[i][-1]:.3f} |")


# {
#   "責務": {"md_face_parts": "顔の部品の表を追加する"},
#   "処理": ["部品ごとの平均と幅を並べる"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値", "row": "表の1行を作る関数"},
#   "戻り値": []
# }
def md_face_parts(L, s, row):
    L += ["", "## 顔の部品 (長さは頭の高さ比、t はあご先からの高さ)", "| 項目 | 平均 | 幅 |", "|---|---|---|"]
    for label, key in (("目の中心 x", "eye_cx"), ("目の中心 t", "eye_t"), ("目の開口 幅", "eye_w"), ("目の開口 高さ", "eye_h"),
                       ("虹彩の板 幅", "iris_w"), ("虹彩の板 高さ", "iris_h"), ("虹彩の塗り 幅", "iris_vis_w"),
                       ("虹彩の塗り 高さ", "iris_vis_h"), ("虹彩の中心 t", "iris_t"),
                       ("ハイライト 横位置 (虹彩半幅比)", "glint_dx"), ("ハイライト 縦位置 (虹彩半高比)", "glint_du"),
                       ("ハイライト 幅", "glint_w"), ("ハイライト 高さ", "glint_h"),
                       ("眉の中心 x", "brow_cx"), ("眉の半幅", "brow_halfw"), ("まつ毛の半幅", "lash_halfw"),
                       ("口の高さ t", "mouth_t"), ("口の幅", "mouth_w"), ("鼻先の高さ t", "nose_t")):
        L.append(row(label, key))


# {
#   "責務": {"md_eye_structure": "眉とまつ毛と目の重ね順の節を追加する"},
#   "処理": ["中央列の高さと部品の奥行きを書く"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値"},
#   "戻り値": []
# }
def md_eye_structure(L, s):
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


# {
#   "責務": {"md_mesh_normals": "顔メッシュの部品分けの節を追加する"},
#   "処理": ["開口の頂点数と材質の表を書く"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値", "results": "モデルごとの測定値"},
#   "戻り値": []
# }
def md_mesh_normals(L, s, results):
    L += ["", "## 顔メッシュの部品分けとエッジの流れ",
          f"開口の境界頂点: 目 {s['eye_loop_verts']:.0f}、口の切れ目 {s['mouth_loop_verts']:.0f}。"
          "目と口は同心状のループで囲み、口は閉じた切れ目の奥に口腔 (歯・舌) の別面。耳と後頭部の肌は別プリミティブ。",
          "| 材質 | 頂点 | 三角形 | renderQueue | BlendMode (0不透明,1切抜,2半透明) |", "|---|---|---|---|---|"]
    for p in results[0]["_parts"]:
        L.append("| " + " | ".join(str(x) for x in p) + " |")


# {
#   "責務": {"md_shading": "法線・テクスチャ・影・髪の見出しを追加する"},
#   "処理": ["法線の角度差と塗りの層と MToon の値を書く"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値"},
#   "戻り値": []
# }
def md_shading(L, s):
    L += ["", "## 法線", f"顔前面の頂点法線は面の形から計算した法線と中央値 {s['face_normal_dev_deg']:.1f}°、90%値 "
          f"{s['face_normal_dev_deg_p90']:.1f}° ずれる (= 影を平らにする法線編集がある)。",
          "", "## テクスチャの配置と塗りの層 (目視)",
          "- 顔肌 1024²: 正面からの平面投影に近い1枚。層は 地色 → 周辺部の濃い肌色 → 頬の薄い赤み → まぶたの影 → 鼻の小さな線 → 唇の細い線。耳は四隅。",
          "- 虹彩 1024×512: 左右を横に並べる。層は 濃い外周 → 上が暗く下が明るい縦グラデ → 中央の瞳孔 → 下部の明るい三日月。ハイライトは別画像。",
          "- まつ毛・二重線・眉: 白〜灰の形に材質色を乗算 (色替えが材質だけで済む)。",
          "- 髪 512×1024: 縦の筋を持つ明度テクスチャ × 材質色。根元と毛先が暗く中ほどが明るい。別にツヤ (加算球・発光) 画像。",
          "- 体 2048²: 肌と下着・靴下を同じ画像に描き込み。",
          "", "## 影と輪郭線 (MToon)",
          f"- 影色の乗数: 顔 {np.round(s['skin_shade_mul'], 2).tolist()}、体 {np.round(s['body_shade_mul'],
                  2).tolist()}。",
          f"- ShadeShift: 顔 {s['shade_shift_face']:.2f} (ほぼ影が出ない)、体 {s['shade_shift_body']:.2f}。",
          f"- 輪郭線の幅: 肌 {s['outline_skin_m'] * 1000:.2f}mm、髪(裏髪) {s['outline_hair_m'] * 1000:.2f}mm。房 (Hair001) は輪郭線なし。",
          f"- 肌テクスチャの中央色 (sRGB): {np.round(np.array(s['skin_rgb']) * 255).astype(int).tolist()}。",
          "", "## 髪", "| モデル | 房の数 | 三角形 | 横の列 (中央値) | 縦の段 (中央値) | 房の長さ中央値 m |", "|---|---|---|---|---|---|"]


# {
#   "責務": {"md_hair_rows": "モデルごとの髪の表の行を追加する"},
#   "処理": ["房の数と分割数を並べる"],
#   "引数": {"L": "Markdown の行の列", "results": "モデルごとの測定値", "names": "モデル名の列"},
#   "戻り値": []
# }
def md_hair_rows(L, results, names):
    for n, x in zip(names, results):
        L.append(f"| {n.split('/')[-1]} | {x['hair_strands']} | {x['hair_tris']:.0f} | {x['hair_cols']:.0f} | {x['hair_rows']:.0f} | {x['hair_len_med_m']:.3f} |")


# {
#   "責務": {"md_rig_expressions": "髪の構造・骨・表情の節を追加する"},
#   "処理": ["説明と一覧を書く"],
#   "引数": {"L": "Markdown の行の列", "s": "全モデルの平均値", "results": "モデルごとの測定値"},
#   "戻り値": []
# }
def md_rig_expressions(L, s, results):
    L += ["", f"房は UV の格子 (横数列 × 縦数段) を曲げた帯で、先端へ細くする。頭頂付近から放射状に出し、前髪・横・後ろで層にする。"
          "奥に頭皮を覆う裏髪の殻 (HairBack, 半透明の毛先) が1枚ある。"
          f"髪は頭皮の頂より頭高の {s['hair_top']:.3f} 倍高く、半幅は {s['hair_halfw']:.3f} 倍。",
          "", "## 骨の階層 (左側と体幹。指は省略)", "```"] + results[0]["_bones"] + ["```",
          "指は各3本の関節。髪と胸には揺れ骨 (springBone) が付く。", "",
          "## 表情キー", f"メッシュのモーフ {len(results[0]['_morphs'])} 個: " + ", ".join(results[0]["_morphs"]) + "。",
          "VRM の表情グループ: " + ", ".join(results[0]["_blend_groups"]) + "。", ""]


# ===== 書き出し =====
# {
#   "責務": {"write_md": "解析結果の説明文書を書き出す"},
#   "処理": ["各節を順に組み立てる", "ファイルに保存する"],
#   "引数": {"path": "出力パス", "s": "平均値", "sp": "最小と最大", "results": "モデルごとの測定値", "names": "モデル名の列"},
#   "戻り値": []
# }
def write_md(path, s, sp, results, names):
    H = s["height_m"]
    hh = s["head_h"] * H

    # {
    #   "責務": {"row": "表の1行を作る"},
    #   "処理": ["平均と幅を書式化する"],
    #   "引数": {"label": "項目名", "key": "測定値のキー", "unit": "掛ける単位", "fmt": "数値の書式"},
    #   "戻り値": {"line": "Markdown の表の行"}
    # }
    def row(label, key, unit=1.0, fmt="{:.3f}"):
        lo, hi = sp[key]
        return f"| {label} | {fmt.format(s[key] * unit)} | {fmt.format(lo * unit)}〜{fmt.format(hi * unit)} |"

    # 節の順に行を足して、最後にファイルに書く
    L = md_overview(s, names, row)
    md_body(L, s, H)
    md_head(L, s)
    md_face_parts(L, s, row)
    md_eye_structure(L, s)
    md_mesh_normals(L, s, results)
    md_shading(L, s)
    md_hair_rows(L, results, names)
    md_rig_expressions(L, s, results)
    Path(path).write_text("\n".join(L), encoding="utf-8")


# ===== 実行 =====
# {
#   "責務": {"main": "全モデルを測って JSON と Markdown を出力する"},
#   "処理": ["引数を読む", "各モデルを測る", "まとめて書き出す"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    root, out_json, out_md = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    # 素体ごとに測り、経過を表示する
    results = []
    for name in FEMALE:
        results.append(measure(root / (name + ".vrm")))
        r = results[-1]
        print(name, f"H={r['height_m']:.3f} heads={r['heads_tall']:.2f} eye=({r['eye_cx']:.3f},{r['eye_t']:.3f},"
              f"{r['eye_w']:.3f}x{r['eye_h']:.3f}) mouth={r['mouth_t']:.3f} strands={r['hair_strands']}",
              flush=True)
    # 平均をまとめて、JSON と Markdown に書く
    s, sp = summarize(results)
    meta = {"HEAD_T": HEAD_T, "HEAD_A": HEAD_A, "FRONT_S": FRONT_S, "PROF_T": PROF_T, "TORSO_A": TORSO_A,
            "LIMB_A": LIMB_A,
            "LEG_S": LEG_S, "ARM_S": ARM_S, "models": len(results)}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({"meta": meta, "mean": s}), encoding="utf-8")
    write_md(out_md, s, sp, results, FEMALE)


if __name__ == "__main__":
    main()
