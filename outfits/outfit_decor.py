# 服の柄 (部品ごとの色と模様) と飾りを付ける処理。
"""服の柄と飾り。どちらも体の寸法と服の表面から位置を求めるので、別の体型・別のキャラにも同じ指定が使える。

柄 (部品ごと): {"body": {"color": (250,248,252), "pattern": "stripe", "color2": (180,160,230), "scale": 3.0, "angle": 0}}
  scale は 1 マスの大きさ (実寸 cm)。
飾り: {"type": "ribbon", "at": "chest", "side": "center", "count": 1, "size": 0.04, "color": (238,132,172)}
詳しくは docs/outfit_template.md。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os, math, hashlib
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

PATTERNS = {"plain": "無地", "stripe": "ストライプ", "check": "チェック", "dot": "水玉", "heart": "ハート",
            "flower": "花", "line": "無地+ライン", "image": "画像ファイル"}
PART_LABELS = {"body": "身頃", "sleeve_R": "右袖", "sleeve_L": "左袖", "collar": "襟", "cuff_R": "右カフス",
               "cuff_L": "左カフス", "sash": "腰帯", "skirt": "スカート本体", "hem": "裾の段", "hemline": "裾のライン",
               "apron": "エプロン", "hip": "ズボンの腰", "leg_R": "右脚", "leg_L": "左脚", "socks_R": "右の靴下",
               "socks_L": "左の靴下", "shoes": "靴", "shoes_R": "右の靴", "shoes_L": "左の靴", "sole": "靴底",
               "strap": "靴や肩のベルト", "hood": "フード", "hat": "帽子", "bag": "かばん", "trim": "フリル", "other": "その他の小物"}
TYPES = {"ribbon": "リボン", "frill": "フリル", "lace": "レース縁", "button": "ボタン", "heart": "ハート", "star": "星",
         "pocket": "ポケット", "tag": "名札", "belt": "ベルト", "paw": "肉球",
         "legband": "足用チョーカー"}
AT = {"chest": "胸", "collar": "襟", "waist": "腰", "hip": "腰の横", "back": "背中", "shoulder": "肩", "hem": "裾",
      "cuff": "袖口", "sock": "靴下の口", "shoe": "靴の甲"}
RINGS = ("frill", "lace", "belt")          # 一周させる飾り


# {
#   "責務": {"part_matches": "部品名が指定に当たるか判定する"},
#   "処理": ["日本語名をキーに直す", "前方一致を調べる"],
#   "引数": {"part": "部品名 (色・柄の指定に使う分類)", "key": "衣装のキー"},
#   "戻り値": {"result": "部品名が指定に当たるか判定した結果"}
# }
def part_matches(part, key):
    """"sleeve" は sleeve_R と sleeve_L の両方に当たる。日本語名でも指定できる。"""
    key = next((k for k, v in PART_LABELS.items() if v == key), key)
    return part == key or part.startswith(key + "_")


# ================================================================ 柄
# {
#   "責務": {"_tile": "柄の 1 マス分の画像を作る"},
#   "処理": ["同じ画像があれば返す", "マスクを描いて 2 色で塗る"],
#   "引数": {"pattern": "柄の種類", "c1": "地の色", "c2": "柄の色、または 2 色目の材質", "path": "通る点の列"},
#   "戻り値": {"img": "画像"}
# }
def _tile(pattern, c1, c2, path=None):
    name = "pat_" + hashlib.md5(repr((pattern, c1, c2, path)).encode()).hexdigest()[:10]
    img = bpy.data.images.get(name)
    if img:
        return img
    if pattern == "image":
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("柄の画像がありません: %s" % path)
        img = bpy.data.images.load(os.path.abspath(path))
        img.name = name
        img.pack()
        return img
    n = 256
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n          # 0..1 の 1 マス
    a = np.zeros((n, n))
    if pattern == "stripe":
        a = (x < 0.45).astype(float)
    elif pattern == "check":
        a = ((x < 0.5).astype(float) + (y < 0.5)) / 2
        a[(np.abs(x - 0.75) < 0.02) | (np.abs(y - 0.75) < 0.02)] = 1
    elif pattern == "line":
        a = ((np.abs(y - 0.5) < 0.06) | (np.abs(y - 0.68) < 0.025)).astype(float)
    elif pattern in ("dot", "heart", "flower"):
        for ox, oy in ((0.25, 0.25), (0.75, 0.75), (1.25, 0.25), (-0.25, 0.75), (0.25, 1.25), (0.75, -0.25)):
            u, v = (x - ox) / 0.17, (y - oy) / 0.17
            if pattern == "dot":
                m = u * u + v * v < 0.8
            elif pattern == "heart":
                u2, v2 = u * 1.15, v * 1.15 + 0.15
                m = (u2 * u2 + v2 * v2 - 1) ** 3 - u2 * u2 * v2 ** 3 < 0
            else:
                r, t = np.hypot(u, v), np.arctan2(v, u)
                m = (r < 0.55 + 0.55 * np.abs(np.cos(t * 2.5))) & (r > 0.28)
            a[m] = 1
    elif pattern != "plain":
        raise ValueError("柄の種類は %s" % ", ".join(PATTERNS))
    rgba = np.ones((n, n, 4), np.float32)
    rgba[..., :3] = (np.array(c1) / 255)[None, None] * (1 - a[..., None]) + (np.array(c2) / 255)[None, None] * a[..., None]
    img = bpy.data.images.new(name, n, n, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


# {
#   "責務": {"_cylinder_coords": "部品の軸まわりの角度・半径・高さを求める"},
#   "処理": ["腕は x 軸、靴は y 軸、その他は縦の軸で測る"],
#   "引数": {"part": "部品名 (色・柄の指定に使う分類)", "co": "頂点座標の配列", "side": "左右などの側の指定", "bone": "骨の位置を返す関数"},
#   "戻り値": {"a": "角度", "r": "半径や距離", "h": "高さや当たった結果"}
# }
def _cylinder_coords(part, co, side, bone):
    if part.startswith(("sleeve", "cuff")):           # 腕の向き (x) が軸
        c = co.mean(0)
        a = np.arctan2(co[:, 1] - c[1], co[:, 2] - c[2])
        r = np.hypot(co[:, 1] - c[1], co[:, 2] - c[2])
        h = co[:, 0] * side
    elif part.startswith(("shoes", "sole", "strap")):  # 足の向き (y) が軸
        a = np.arctan2(co[:, 0] - co[:, 0].mean(), co[:, 2] - 0.05)
        r = np.full(len(co), 0.05)
        h = co[:, 1]
    else:
        leg = part.startswith(("leg", "socks"))
        cx = side * abs(bone("R_LowerLeg").x) if leg else 0.0
        cy = -0.01 if leg else bone("C_Chest").y - 0.02
        a = np.arctan2(co[:, 0] - cx, co[:, 1] - cy)
        r = np.hypot(co[:, 0] - cx, co[:, 1] - cy)
        h = co[:, 2]
    return a, r, h


# {
#   "責務": {"project_uv": "部品の軸まわりの筒状 UV を作り直す"},
#   "処理": ["軸まわりの座標を求める", "繰り返し数を決める", "UV を書く"],
#   "引数": {"arm": "体の骨 (アーマチュア)", "ob": "対象オブジェクト"},
#   "戻り値": []
# }
def project_uv(arm, ob):
    """部品の軸まわりの筒状 UV を今の形から作り直す。1 マス = 実寸 ob["pat"][0] m。
    体型を変えたあとに呼ぶと、柄が伸びずに同じ大きさのまま並ぶ。"""
    scale, angle = ob["pat"]
    part = ob.get("part", "other")
    me = ob.data
    co = np.array([v.co for v in me.vertices])
    bone = lambda n: arm.data.bones["J_Bip_" + n].head_local
    side = -1.0 if part.endswith("_L") else 1.0
    a, r, h = _cylinder_coords(part, co, side, bone)
    turns = max(1, round(2 * math.pi * float(np.median(r)) / scale))
    uv = me.uv_layers.get("outfit_uv") or me.uv_layers.new(name="outfit_uv")
    me.uv_layers.active = uv
    uv.active_render = True
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    for p in me.polygons:
        ids = [me.loops[i].vertex_index for i in p.loop_indices]
        us = [a[i] / (2 * math.pi) * turns for i in ids]
        if max(us) - min(us) > turns / 2:            # 裏側の継ぎ目をまたぐ面
            us = [u + turns if u < 0 else u for u in us]
        for li, i, u in zip(p.loop_indices, ids, us):
            v = h[i] / scale
            uv.data[li].uv = (u * ca - v * sa, u * sa + v * ca) if angle else (u, v)


# {
#   "責務": {"apply_part": "部品の色と柄を差し替える"},
#   "処理": ["材質を用意する", "UV を作り直す", "輪郭線を付け直す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "対象オブジェクト", "spec": "指定の辞書"},
#   "戻り値": []
# }
def apply_part(f, ob, spec):
    """部品 ob の色と柄を差し替える (輪郭線は作り直す)。"""
    me = ob.data
    color = tuple(spec.get("color") or (250, 248, 252))
    img = _tile(spec.get("pattern", "plain"), color, tuple(spec.get("color2") or (255, 255, 255)), spec.get("image"))
    name = "%s_%s" % (f.prefix, img.name)
    m = bpy.data.materials.get(name) or f.V.toon(name, img, shadow=(0.68, 0.58, 0.84), gloss=float(spec.get("gloss", 0)))
    ob["pat"] = [float(spec.get("scale", 3.5)) / 100, float(spec.get("angle", 0))]
    project_uv(f.arm, ob)
    mod = ob.modifiers.get("outline")
    thick = mod.thickness if mod else 0
    if mod:
        ob.modifiers.remove(mod)
    me.materials.clear()
    me.materials.append(m)
    for p in me.polygons:
        p.material_index = 0
    if thick:
        f.V.add_outline(ob, thick)


# ================================================================ 飾り
# {
#   "責務": {"_Cloth": "飾りを置く衣装の表面を扱う"},
#   "フィールド": {"kd": "部位ごとの近傍検索", "objs": "飾り以外の衣装のメッシュ", "tree": "面の当たり判定", "w": "頂点ごとの重み"},
#   "処理": ["表面の点を調べる", "下の布と同じウェイトを付ける"]
# }
class _Cloth:
    """今の衣装の表面。飾りはここに置き、真下の布と同じウェイトを持たせる。"""

    # {
    #   "責務": {"__init__": "衣装の面と重みを集める"},
    #   "処理": ["頂点と面を集める", "当たり判定と近傍検索を作る"],
    #   "引数": {"self": "このインスタンス", "coll": "衣装のコレクション"},
    #   "戻り値": []
    # }
    def __init__(self, coll):
        self.objs = [o for o in coll.objects if o.type == "MESH" and "decor_id" not in o]
        verts, polys, self.w = [], [], []
        for o in self.objs:
            b = len(verts)
            names = [g.name for g in o.vertex_groups]
            for v in o.data.vertices:
                verts.append(v.co.copy())
                self.w.append({names[g.group]: g.weight for g in v.groups if names[g.group] != "line_w"})
            polys += [[b + i for i in p.vertices] for p in o.data.polygons]
        if not self.objs:
            return
        self.tree = BVHTree.FromPolygons(verts, polys)
        self.kd = KDTree(len(verts))
        for i, v in enumerate(verts):
            self.kd.insert(v, i)
        self.kd.balance()

    # {
    #   "責務": {"bind": "飾りに真下の布と同じ重みを付ける"},
    #   "処理": ["最も近い頂点の重みを写す"],
    #   "引数": {"self": "このインスタンス", "ob": "対象オブジェクト"},
    #   "戻り値": []
    # }
    def bind(self, ob):
        ob.vertex_groups.clear()
        groups = {}
        for v in ob.data.vertices:
            _, i, _ = self.kd.find(v.co)
            for n, w in self.w[i].items():
                if n not in groups:
                    groups[n] = ob.vertex_groups.new(name=n)
                groups[n].add([v.index], w, "REPLACE")

    # {
    #   "責務": {"part_verts": "指定部品の頂点座標を集める"},
    #   "処理": ["該当オブジェクトの頂点を並べる"],
    #   "引数": {"self": "このインスタンス", "prefix": "部品名"},
    #   "戻り値": {"result": "指定部品の頂点座標を集める"}
    # }
    def part_verts(self, prefix):
        return [v.co for o in self.objs if part_matches(o.get("part", "other"), prefix) for v in o.data.vertices]

    # {
    #   "責務": {"front": "前面か背面の点と法線を求める"},
    #   "処理": ["光線を飛ばす", "法線を外へ寄せる"],
    #   "引数": {"self": "このインスタンス", "x": "左右方向の位置", "z": "高さ", "back": "背面かどうか、または背中の点", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "前面か背面の点と法線を求めた値"}
    # }
    def front(self, x, z, back=False, gap=0.004):
        """(x, z) の前面 (back=True なら背面) の点と法線。なければ None。"""
        s = -1 if back else 1
        h = self.tree.ray_cast(Vector((x, 0.8 * s, z)), Vector((0, -s, 0)))
        if h[0] is None:
            return None
        n = h[1] if h[1].y * s > 0 else -h[1]
        n = (n + Vector((0, s * 1.5, 0))).normalized()
        return h[0] + Vector((0, gap * s, 0)), n

    # {
    #   "責務": {"ring": "中心を一周する布の点列と外向きを返す"},
    #   "処理": ["角度ごとに光線を飛ばす"],
    #   "引数": {"self": "このインスタンス", "centre": "中心の点", "axis": "回転や腕の軸", "n": "法線、または分割数", "gap": "面から浮かせる距離 (m)", "reach": "光線を出す距離"},
    #   "戻り値": {"pts": "点の列", "outs": "外向きの列"}
    # }
    def ring(self, centre, axis, n=56, gap=0.004, reach=0.45):
        """centre のまわりを一周する、いちばん外側の布の点列と外向き。"""
        u = Vector((1, 0, 0)) if axis == "z" else Vector((0, 1, 0))
        v = Vector((0, 1, 0)) if axis == "z" else Vector((0, 0, 1))
        pts, outs = [], []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = u * math.sin(a) + v * math.cos(a)
            h = self.tree.ray_cast(centre + d * reach, -d, reach)
            if h[0] is not None:
                pts.append(h[0] + d * gap)
                outs.append(d)
        return pts, outs


# {
#   "責務": {"_cuff_rings": "袖口を一周する位置を求める"},
#   "処理": ["左右の袖の先の輪を取る"],
#   "引数": {"sides": "付ける側の列", "c": "中心点、色、または表面の情報"},
#   "戻り値": {"out": "外向きの列、または点の列"}
# }
def _cuff_rings(sides, c):
    out = []
    for s in sides:
        vs = c.part_verts("sleeve_R" if s > 0 else "sleeve_L")
        if not vs:
            continue
        x = max(v.x * s for v in vs) - 0.006
        end = [v for v in vs if v.x * s > x - 0.015]
        cen = sum(end, Vector()) / len(end)
        pts, outs = c.ring(Vector((s * x, cen.y, cen.z)), "x", gap=0.006, reach=0.09)
        out.append((pts, outs, Vector((s, 0, 0))))
    return out


# {
#   "責務": {"_sock_rings": "靴下の口を一周する位置を求める"},
#   "処理": ["左右の靴下の上端の輪を取る"],
#   "引数": {"sides": "付ける側の列", "c": "中心点、色、または表面の情報"},
#   "戻り値": {"out": "外向きの列、または点の列"}
# }
def _sock_rings(sides, c):
    out = []
    for s in sides:
        vs = c.part_verts("socks_R" if s > 0 else "socks_L")
        if vs:
            z = max(v.z for v in vs) - 0.006
            top = [v for v in vs if v.z > z - 0.02]
            cen = sum(top, Vector()) / len(top)
            pts, outs = c.ring(Vector((cen.x, cen.y, z)), "z", gap=0.003, reach=0.085)
            out.append((pts, outs, Vector((0, 0, -1))))
    return out


# {
#   "責務": {"_leg_hem_rings": "ズボンの裾を左右別に一周する位置を求める"},
#   "処理": ["脚の下端の輪を取る"],
#   "引数": {"sides": "付ける側の列", "c": "中心点、色、または表面の情報"},
#   "戻り値": {"out": "外向きの列、または点の列"}
# }
def _leg_hem_rings(sides, c):
    out = []
    for s in sides:
        vs = c.part_verts("leg_R" if s > 0 else "leg_L")
        z = min(v.z for v in vs) + 0.012
        low = [v for v in vs if v.z < z + 0.01]
        cen = sum(low, Vector()) / len(low)
        pts, outs = c.ring(Vector((cen.x, cen.y, z)), "z", reach=0.09)
        out.append((pts, outs, Vector((0, 0, -1))))
    return out


# {
#   "責務": {"_anchor_rings": "一周する飾りの位置を求める"},
#   "処理": ["場所ごとに部品と高さを決める", "点列を取る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "at": "付ける場所、または点を返す関数", "side": "左右などの側の指定"},
#   "戻り値": {"result": "一周する飾りの位置を求めた値"}
# }
def _anchor_rings(f, c, at, side):
    """一周する飾りの位置: [(点列, 外向き, 垂れる向き)]"""
    sides = {"right": (1,), "left": (-1,)}.get(side, (1, -1))
    if at == "cuff":
        return _cuff_rings(sides, c)
    if at == "sock":
        return _sock_rings(sides, c)
    if at == "hem":
        if c.part_verts("leg") and not c.part_verts("skirt"):       # ズボンの裾は左右別
            return _leg_hem_rings(sides, c)
        vs = c.part_verts("hem") or c.part_verts("skirt") or c.part_verts("body")
        if not vs:
            return []
        z = min(v.z for v in vs) + 0.012
    elif at == "collar":
        vs = c.part_verts("collar") or c.part_verts("body")
        if not vs:
            return []
        z = max(v.z for v in vs) - 0.008
        pts, outs = c.ring(Vector((0, f.neck_y, z)), "z", gap=0.003, reach=0.07)
        return [(pts, outs, Vector((0, 0, -1)))]
    else:
        z = f.z({"waist": 1.055, "hip": 0.94, "chest": 1.22, "back": 1.2, "shoulder": 1.33}.get(at, 1.055))
    pts, outs = c.ring(Vector((0, f.cy, z)), "z", reach=0.45 if z < f.z(1.2) else 0.16)
    return [(pts, outs, Vector((0, 0, -1)))]


# {
#   "責務": {"_anchor_points": "点で付ける飾りの位置を求める"},
#   "処理": ["場所ごとに点と法線を調べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "at": "付ける場所、または点を返す関数", "side": "左右などの側の指定", "count": "個数", "spacing": "縦の間隔"},
#   "戻り値": {"out": "外向きの列、または点の列"}
# }
def _anchor_points(f, c, at, side, count, spacing):
    """点で付ける飾りの位置: [(点, 法線)]"""
    sides = {"right": (1,), "left": (-1,), "both": (1, -1)}.get(side, (0,))
    out = []
    if at in ("hem", "cuff", "sock"):
        for pts, outs, _ in _anchor_rings(f, c, at, side):
            if not pts:
                continue
            front = max(range(len(pts)), key=lambda i: outs[i].y if at != "cuff" else outs[i].y + outs[i].z * 0.3)
            for k in range(count):
                i = (front + round(k * len(pts) / count)) % len(pts)
                out.append((pts[i], outs[i]))
        return out
    if at == "shoe":
        for s in sides if sides != (0,) else (1, -1):
            h = c.tree.ray_cast(Vector((s * (f.leg_x[2] + 0.001), 0.05, f.z(0.14))), Vector((0, 0, -1)))
            if h[0] is not None:
                out.append((h[0] + Vector((0, 0, 0.006)), Vector((0, 0.45, 1)).normalized()))
        return out
    z = f.z({"chest": 1.265, "collar": 1.34, "waist": 1.055, "hip": 0.93, "back": 1.22, "shoulder": 1.345}[at])
    x = {"chest": 0.062, "collar": 0.028, "waist": 0.075, "hip": 0.085, "back": 0.06, "shoulder": 0.088}[at] * \
        f.arm_x[1] / 0.109
    for s in sides:
        for k in range(count):
            h = c.front(s * x, z - k * spacing, back=at == "back")
            if h:
                out.append(h)
    return out


# {
#   "責務": {"_star": "星形の飾りを作る"},
#   "処理": ["面に沿う 2 軸で星を盛り上げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "p": "対象の位置", "n": "法線、または分割数", "r": "半径や距離", "m": "使う材質 (まとめて渡すときは材質の辞書)"},
#   "戻り値": {"result": "星形の飾りを作ったもの"}
# }
def _star(f, name, p, n, r, m):
    u = Vector((0, 0, 1)) - n * n.z
    u.normalize()
    w = n.cross(u)
    ring = [p + (u * math.cos(a) + w * math.sin(a)) * (r if i % 2 == 0 else r * 0.45)
            for i, a in enumerate(math.pi * i / 5 for i in range(10))]
    return f.grid(name, [[x - n * 0.001 for x in ring], [x + n * r * 0.22 for x in ring], [p + n * r * 0.32] * 10], m,
                  "torso", 0.0006)


# {
#   "責務": {"_disc": "丸いボタン形の飾りを作る"},
#   "処理": ["円を重ねて盛り上げる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "p": "対象の位置", "n": "法線、または分割数", "r": "半径や距離", "m": "使う材質 (まとめて渡すときは材質の辞書)"},
#   "戻り値": {"result": "丸いボタン形の飾りを作ったもの"}
# }
def _disc(f, name, p, n, r, m):
    u = n.orthogonal().normalized()
    w = n.cross(u)
    ring = [u * math.cos(a) + w * math.sin(a) for a in (2 * math.pi * k / 14 for k in range(14))]
    return f.grid(name, [[p + d * r - n * 0.001 for d in ring], [p + d * r * 0.65 + n * r * 0.45 for d in ring],
                         [p + n * r * 0.55] * 14], m, "torso", 0.0004)


# {
#   "責務": {"_patch": "布に貼る四角い当て布を作る"},
#   "処理": ["点を布へ投影する", "面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "name": "作る部品の名前の接頭辞", "x0": "始まりの左右位置", "z0": "下端の高さ", "w": "幅、または重みを返す関数", "h": "高さや当たった結果", "m": "使う材質 (まとめて渡すときは材質の辞書)", "back": "背面かどうか、または背中の点", "gap": "面から浮かせる距離 (m)", "round_bottom": "下の角を丸める量"},
#   "戻り値": {"rows": "輪 (点の列) の並び"}
# }
def _patch(f, c, name, x0, z0, w, h, m, back, gap, round_bottom=0.0):
    rows = []
    for j in range(7):
        t = j / 6
        half = w / 2 * (1 - round_bottom * max(0, t - 0.6) ** 2 * 2.5)
        row = []
        for i in range(9):
            hit = c.front(x0 + half * (i / 4 - 1), z0 - h * t, back=back, gap=gap)
            if hit is None:
                return None
            row.append(hit[0])
        rows.append(row)
    f.grid(name, rows, m, "torso", 0.0007, loop=False)
    return rows


# {
#   "責務": {"_add_rings": "一周する飾り (ベルト・フリル・レース) を作る"},
#   "処理": ["位置の輪を取る", "ベルトはバックル付きの帯にする", "他はフリルにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "at": "付ける場所、または点を返す関数", "side": "左右などの側の指定", "kind": "飾りの種類", "name": "作る部品の名前の接頭辞", "size": "大きさ", "m": "使う材質 (まとめて渡すときは材質の辞書)", "spec": "指定の辞書"},
#   "戻り値": []
# }
def _add_rings(f, c, at, side, kind, name, size, m, spec):
    for pts, outs, down in _anchor_rings(f, c, at, side):
        if len(pts) < 8:
            continue
        closed = pts + [pts[0]]
        if kind == "belt":
            f.grid(name, [[p + o * 0.002 + Vector((0, 0, dz)) for p, o in zip(pts, outs)]
                          for dz in (size / 2, -size / 2)], m, "torso", 0.0007)
            i = max(range(len(pts)), key=lambda i: outs[i].y)
            p = pts[i] + outs[i] * 0.006
            u, r = Vector((0, 0, size * 0.62)), Vector((size * 0.7, 0, 0))
            f.tube(name + "_buckle", [p + u + r, p + u - r, p - u - r, p - u + r], size * 0.11,
                   f.mat(tuple(spec.get("color2", (232, 214, 150))), gloss=0.9), "torso", closed=True)
            continue
        flare = [down + o * 0.35 for o in outs]
        pleats = (13 if kind == "frill" else 20) if at == "cuff" else \
            max(10, int(len(pts) * (0.55 if kind == "frill" else 0.9)))
        f.frill(name, pts, flare, outs, size, m, "torso", pleats=pleats)
        f.tube(name + "_edge", closed, 0.0016 if kind == "lace" else 0.0022, m, "torso")


# {
#   "責務": {"_add_pockets": "ポケットを貼る"},
#   "処理": ["左右の位置を決める", "当て布と縁を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "side": "左右などの側の指定", "at": "付ける場所、または点を返す関数", "c": "中心点、色、または表面の情報", "name": "作る部品の名前の接頭辞", "size": "大きさ", "m": "使う材質 (まとめて渡すときは材質の辞書)", "spec": "指定の辞書"},
#   "戻り値": []
# }
def _add_pockets(f, side, at, c, name, size, m, spec):
    sides = {"right": (1,), "left": (-1,), "both": (1, -1)}.get(side, (0,))
    z0 = f.z({"chest": 1.265, "hip": 0.93, "waist": 1.02, "back": 0.95}.get(at, 1.02))
    x = {"chest": 0.06, "back": 0.055}.get(at, 0.078)
    for s in sides:
        rows = _patch(f, c, name, s * x, z0, size, size * 1.05, m, at == "back", 0.006, 0.35)
        if rows:
            f.tube(name + "_edge", rows[0], 0.0024, f.mat(tuple(spec.get("color2", (255, 255, 255)))), "torso")


# {
#   "責務": {"_add_tag": "名札を作る"},
#   "処理": ["当て布を貼る", "枠と文字の線を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "spec": "指定の辞書", "c": "中心点、色、または表面の情報", "at": "付ける場所、または点を返す関数", "side": "左右などの側の指定", "name": "作る部品の名前の接頭辞", "size": "大きさ", "m": "使う材質 (まとめて渡すときは材質の辞書)"},
#   "戻り値": []
# }
def _add_tag(f, spec, c, at, side, name, size, m):
    c2 = f.mat(tuple(spec.get("color2", (120, 96, 160))))
    for p, n in _anchor_points(f, c, at, side if side != "center" else "right", 1, 0):
        rows = _patch(f, c, name, p.x, p.z + size * 0.22, size, size * 0.44, m, at == "back", 0.007)
        if rows:
            edge = rows[0] + [r[-1] for r in rows[1:]] + rows[-1][::-1][1:] + [r[0] for r in rows[::-1][1:]]
            f.tube(name + "_edge", edge, 0.0018, c2, "torso")
            f.tube(name + "_text", [q + Vector((0, 0.0025, 0)) for q in rows[3][2:7]], 0.0022, c2, "torso")


# {
#   "責務": {"_add_charm": "リボンかハートを置く"},
#   "処理": ["補助モジュールで作る", "衣装に移して骨に付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "kind": "飾りの種類", "name": "作る部品の名前の接頭辞", "p": "対象の位置", "n": "法線、または分割数", "size": "大きさ", "m": "使う材質 (まとめて渡すときは材質の辞書)", "spec": "指定の辞書"},
#   "戻り値": []
# }
def _add_charm(f, kind, name, p, n, size, m, spec):
    old = set(bpy.data.objects)
    if kind == "ribbon":
        f.V.bow(name, p + n * (size * 0.12), n, size, m, tail=float(spec.get("tail", 1.1)))
    else:
        f.V.heart(name, p + n * (size * 0.35), n, size, m)
    for o in set(bpy.data.objects) - old:
        f.adopt(o)
        o.parent = f.arm
        o.modifiers.new("arm", "ARMATURE").object = f.arm
        o.modifiers.move(len(o.modifiers) - 1, 0)


# {
#   "責務": {"_free_points": "x と z を指定した飾りの位置を求める"},
#   "処理": ["基準の体の値をこの体の値へ直す", "前面か背面の点と法線を調べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "衣装の表面", "spec": "指定の辞書 (x, z, side, at)", "count": "個数", "spacing": "縦の間隔"},
#   "戻り値": {"out": "(点, 法線) の列"}
# }
def _free_points(f, c, spec, count, spacing):
    x = float(spec.get("x", 0.0)) * f.arm_x[1] / 0.109
    z = f.z(float(spec.get("z", 1.2)))
    xs = (x, -x) if spec.get("side") == "both" else (x,)
    back = spec.get("at") in ("back", AT["back"])
    hits = [c.front(px, z - k * spacing, back=back) for px in xs for k in range(count)]
    return [h for h in hits if h]


# {
#   "責務": {"_paw": "布の表面に沿う肉球の模様を 1 つ作る"},
#   "処理": ["大きい肉球と指の丸の配置を回転する", "各点を布へ投影する", "薄い面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "衣装の表面", "name": "部品名の接頭辞", "p": "中心", "n": "法線", "r": "全体の半径", "m": "材質", "angle": "回転 (度)"},
#   "戻り値": []
# }
def _paw(f, c, name, p, n, r, m, angle):
    back = n.y < 0
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    pads = ((0.0, -0.34, 0.58, 0.46), (-0.72, 0.18, 0.21, 0.26), (-0.27, 0.62, 0.23, 0.29),
            (0.27, 0.62, 0.23, 0.29), (0.72, 0.18, 0.21, 0.26))
    for k, (dx, dz, rx, rz) in enumerate(pads):
        rows = []
        for t in (1.0, 0.75, 0.5, 0.25, 0.02):
            row = []
            for i in range(20):
                a = 2 * math.pi * i / 20
                u, v = dx + rx * t * math.cos(a), dz + rz * t * math.sin(a)
                x, z = p.x + r * (u * ca - v * sa), p.z + r * (u * sa + v * ca)
                hit = c.front(x, z, back=back, gap=0.0011)
                row.append(hit[0] if hit else Vector((x, p.y, z)))
            rows.append(row)
        f.grid("%s_%d" % (name, k), rows, m, "torso", 0)


# {
#   "責務": {"_leg_points": "脚の表面を一周する点列と外向きを返す"},
#   "処理": ["脚の中心を測り直す", "周りから脚へ光線を当てる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右)", "z": "この体の高さ", "gap": "肌からの浮き"},
#   "戻り値": {"pts": "点の列", "outs": "外向きの列"}
# }
def _leg_points(f, s, z, gap):
    c = Vector((s * f.leg_x[0] * 0.95, 0.0, z))
    outs = [Vector((math.sin(a), math.cos(a), 0)) for a in (2 * math.pi * i / 48 for i in range(48))]
    for _ in range(3):
        hits = [c + d * (f._ray(f.legs[s], c, d, 0.13) or 0.05) for d in outs]
        c = sum(hits, Vector()) / len(hits)
        c.z = z
    return [c + d * ((f._ray(f.legs[s], c, d, 0.13) or 0.05) + gap) for d in outs], outs


# {
#   "責務": {"_legband_lacing": "脚の帯の下にもう1本の帯を足し、2本の間を前側の X の紐で結ぶ"},
#   "処理": ["下の帯を作る", "脚の表面に沿って斜めの紐を2本作る"],
#   "引数": {"f": "Fit", "spec": "飾りの指定 (drop は2本の帯の間隔)", "name": "部品名", "s": "左右", "z": "上の帯の高さ", "size": "帯の幅", "m": "材質"},
#   "戻り値": []
# }
def _legband_lacing(f, spec, name, s, z, size, m):
    limb = "R" if s > 0 else "L"
    z2 = z - float(spec.get("drop", 0.045))
    low, outs = _leg_points(f, s, z2 - size / 2, 0.0026)
    high = _leg_points(f, s, z2 + size / 2, 0.0026)[0]
    f.grid(name + "_under", [low, high], m, limb, 0.0006)
    n = len(outs)
    front = max(range(n), key=lambda i: outs[i].y)
    span = max(2, n // 8)
    for k, d in enumerate((1, -1)):
        pts = []
        for t in (j / 10 for j in range(11)):
            ring = _leg_points(f, s, z2 + (z - z2) * t, 0.0030)[0]
            x = front + d * span * (2 * t - 1)
            a = int(x // 1)
            pts.append(ring[a % n].lerp(ring[(a + 1) % n], x - a))
        f.tube("%s_cross%d" % (name, k), pts, size * 0.22, m, limb)


# {
#   "責務": {"_add_legband": "太ももに巻く飾りの帯 (足用チョーカー) を作る"},
#   "処理": ["脚の輪を上下 2 段で測って帯にする", "指定があれば上下にフリルを付ける", "前に丸い留め具を付ける", "脚の骨へ追従させる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "spec": "指定の辞書 (z, side, frill, color2)", "name": "部品名の接頭辞", "size": "帯の幅 (m)", "m": "材質"},
#   "戻り値": []
# }
def _add_legband(f, spec, name, size, m):
    side = spec.get("side", "left")
    z = f.z(float(spec.get("z", 0.71)))
    for s in {"right": (1,), "left": (-1,)}.get(side, (1, -1)):
        limb = "R" if s > 0 else "L"
        low, outs = _leg_points(f, s, z - size / 2, 0.0026)
        high = _leg_points(f, s, z + size / 2, 0.0026)[0]
        f.grid(name + "_" + limb, [low, high], m, limb, 0.0006)
        if spec.get("frill"):
            fm = f.mat(tuple(spec.get("color2", (250, 249, 252))))
            for edge, up in ((high, 1.0), (low, -1.0)):
                f.frill("%s_frill_%s" % (name, limb), edge, [Vector((0, 0, up)) + o * 0.3 for o in outs], outs,
                        size * 1.1, fm, limb, pleats=22)
        if spec.get("cross"):
            _legband_lacing(f, spec, name + "_" + limb, s, z, size, m)
            continue
        front = max(range(len(low)), key=lambda i: outs[i].y)
        p = (low[front] + high[front]) / 2 + outs[front] * 0.002
        f.button(name + "_clasp_" + limb, p, outs[front], size * 0.55,
                 f.mat((226, 228, 238), gloss=0.9), limb)


# {
#   "責務": {"_add_points": "点で付ける飾りを並べる"},
#   "処理": ["位置を求める", "種類ごとに作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "spec": "指定の辞書", "size": "大きさ", "kind": "飾りの種類", "c": "中心点、色、または表面の情報", "at": "付ける場所、または点を返す関数", "side": "左右などの側の指定", "count": "個数", "name": "作る部品の名前の接頭辞", "m": "使う材質 (まとめて渡すときは材質の辞書)"},
#   "戻り値": []
# }
def _add_points(f, spec, size, kind, c, at, side, count, name, m):
    spacing = float(spec.get("spacing", size * 4.5 if kind == "button" else size * 2.4))
    free = "x" in spec or "z" in spec
    points = _free_points(f, c, spec, count, spacing) if free else _anchor_points(f, c, at, side, count, spacing)
    for p, n in points:
        if kind == "paw":
            _paw(f, c, name, p, n, size, m, float(spec.get("angle", 0.0)))
        elif kind == "button":
            _disc(f, name, p, n, size, m)
        elif kind == "star":
            _star(f, name, p, n, size, m)
        else:
            _add_charm(f, kind, name, p, n, size, m, spec)


# {
#   "責務": {"add": "飾りを 1 件作る"},
#   "処理": ["指定を読む", "種類ごとに作る", "ID とウェイトを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "spec": "指定の辞書", "did": "飾りの ID"},
#   "戻り値": {"result": "飾りを 1 件作ったもの"}
# }
def add(f, spec, did):
    """飾り 1 件を作る。作ったオブジェクトには decor_id が付く。"""
    kind = next((k for k, v in TYPES.items() if v == spec.get("type")), spec.get("type"))
    at = next((k for k, v in AT.items() if v == spec.get("at")), spec.get("at", "chest"))
    if kind not in TYPES or at not in AT:
        raise ValueError("type は %s、at は %s" % (", ".join(TYPES), ", ".join(AT)))
    c = _Cloth(f.coll)
    if not c.objs:
        return []
    before = set(f.coll.objects)
    side = spec.get("side", "center")
    count = max(1, int(spec.get("count", 1)))
    size = float(spec.get("size", {"ribbon": 0.035, "frill": 0.024, "lace": 0.012, "button": 0.006, "heart": 0.016,
                                   "star": 0.016, "pocket": 0.065, "tag": 0.05, "belt": 0.026,
                                   "paw": 0.022, "legband": 0.012}[kind]))
    color = tuple(spec.get("color", (238, 132, 172)))
    m = f.mat(color, gloss=float(spec.get("gloss", 0.6 if kind in ("button", "heart", "star") else 0.0)))
    name = "decor_%s_%s" % (kind, did)
    if kind == "legband":
        _add_legband(f, spec, name, size, m)
    elif kind in RINGS:
        _add_rings(f, c, at, side, kind, name, size, m, spec)
    elif kind == "pocket":
        _add_pockets(f, side, at, c, name, size, m, spec)
    elif kind == "tag":
        _add_tag(f, spec, c, at, side, name, size, m)
    else:
        _add_points(f, spec, size, kind, c, at, side, count, name, m)
    new = [o for o in f.coll.objects if o not in before]
    for o in new:
        o["decor_id"] = did
        o["part"] = "decor"
        if kind != "legband":
            c.bind(o)      # 真下の布と同じ動き・同じ体型変化 (足の帯は脚の骨のまま)
    return new
