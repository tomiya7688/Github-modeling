"""服の型 (テンプレート)。上着・スカート・ズボン・ワンピース・靴下・靴を、体型と骨に合わせて作る。
使い方は docs/outfit_template.md、見本は templates/my_outfit_example.py。下着の型はありません。

数値の高さ (hem_z など) は「基準の体 (床0 / ひざ0.585 / 脚の付け根0.97 / 肩1.378)」での m。
ほかの体型では骨の位置に合わせて読み替えるので、丈は身長に対する比になる。
色は sRGB (0-255) の 3 つ組。第 1 引数 f は Fit (outfits.build_outfit が作って渡す)。
どの型にも parts={部品名: {色, 柄}} と decor=[飾り, ...] を付けられる (outfit_decor.py)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import functools
import bpy, bmesh, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

N = 72                      # 胴まわりの分割数
HANG = "outfit_Skirt_hang"  # 骨ではない目印: 体型調整で「腰から垂れる服」として扱う (vr_body._drape)
REF_Z = (0.0, 0.144, 0.585, 0.97, 1.063, 1.177, 1.306, 1.378, 1.421, 1.721)
REF_ARM_X = (0.0, 0.109, 0.328, 0.542, 0.642)


def smooth01(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def interp(x, xs, ys):
    i = 0
    while i < len(xs) - 2 and x > xs[i + 1]:
        i += 1
    return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])


def extras(fn):
    """型に parts= / decor= を足す。実際に付けるのは全部の型を作り終えたあと。"""
    @functools.wraps(fn)
    def wrap(f, *a, parts=None, decor=None, **kw):
        for k, v in (parts or {}).items():
            f.parts.setdefault(k, {}).update(v)
        f.decor.extend(dict(d) for d in (decor or []))
        return fn(f, *a, **kw)
    return wrap


class Fit:
    """素体 (肌 + 今着ている下着) の形とウェイトをまとめたもの。服はこの外側に作る。"""

    def __init__(self, V, arm, body, coll, prefix):
        self.V, self.arm, self.body, self.coll, self.prefix = V, arm, body, coll, prefix
        self.parts, self.decor, self.mats = {}, [], {}
        head = lambda n: arm.data.bones["J_Bip_" + n].head_local
        h = [0.0, head("R_Foot").z, head("R_LowerLeg").z, head("R_UpperLeg").z, head("C_Spine").z, head("C_Chest").z,
             head("C_UpperChest").z, head("R_UpperArm").z, head("C_Neck").z]
        self.zs = h + [h[-1] + 0.30]
        ax = [abs(head("R_" + n).x) for n in ("UpperArm", "LowerArm", "Hand")]
        self.arm_x = [0.0] + ax + [ax[-1] + 0.10]
        self.leg_x = [abs(head("R_" + n).x) for n in ("UpperLeg", "LowerLeg", "Foot")]
        self.cy = head("C_Chest").y - 0.020
        self.neck_y = head("C_Neck").y
        self.arm_y = head("R_UpperArm").y

        me = body.data
        skin = {i for i, m in enumerate(me.materials) if "SKIN" in m.name and "Body" in m.name and m.name[-5:] != "_line"}
        verts = [v.co.copy() for v in me.vertices]
        polys = [list(p.vertices) for p in me.polygons if p.material_index in skin]
        used = sorted({i for p in polys for i in p})
        names = [g.name for g in body.vertex_groups]
        self.wv = [(verts[i], {names[g.group]: g.weight for g in me.vertices[i].groups
                               if g.weight > 1e-4 and names[g.group] != "line_w"}) for i in used]
        # 下着も避ける対象に入れる (服の下から出ないように)
        under = bpy.data.collections.get("underwear")
        n_skin = len(verts)
        for o in (under.objects if under else []):
            if o.type != "MESH":
                continue
            b = len(verts)
            verts += [o.matrix_world @ v.co for v in o.data.vertices]
            polys += [[b + i for i in p.vertices] for p in o.data.polygons]

        self.under = verts[n_skin:]           # 細いひもも取りこぼさないように点でも持つ

        def tree(pred):
            ps = [p for p in polys if all(pred(verts[i]) for i in p)]
            return BVHTree.FromPolygons(verts, ps)

        xa, xt, za, zl = self.x(0.09), self.x(0.175), self.z(1.2), self.z(1.0)
        zn = self.z(1.47)                     # 頭は入れない
        self.torso = tree(lambda c: abs(c.x) < xt and c.z < zn)
        self.arms = {s: tree(lambda c: c.x * s > xa and c.z > za) for s in (1, -1)}
        self.legs = {s: tree(lambda c: c.x * s > -0.004 and c.z < zl) for s in (1, -1)}
        self.kd = {}
        xs = self.x(0.135)
        for key, pred in (("all", lambda c: True),
                          ("torso", lambda c: not (abs(c.x) > xs and c.z > za)),
                          ("arm", lambda c: abs(c.x) > xa and c.z > za),
                          ("R", lambda c: c.x > 0.0), ("L", lambda c: c.x < 0.0)):
            idx = [i for i, (co, _) in enumerate(self.wv) if pred(co)]
            t = KDTree(len(idx))
            for i in idx:
                t.insert(self.wv[i][0], i)
            t.balance()
            self.kd[key] = t

    # ---- 基準の体の寸法 → この体の寸法
    def z(self, ref):
        return interp(ref, REF_Z, self.zs)

    def x(self, ref):
        """肩・腕に沿う左右位置"""
        return interp(ref, REF_ARM_X, self.arm_x)

    # ---- 材質・メッシュ・ウェイト
    def mat(self, rgb, gloss=0.0, shadow=(0.68, 0.58, 0.84)):
        key = (tuple(rgb), gloss, shadow)
        if key not in self.mats:
            self.mats[key] = self.V.toon("%s_%02x%02x%02x" % (self.prefix, *rgb), color=self.V.lin(rgb),
                                         shadow=shadow, gloss=gloss)
        return self.mats[key]

    def weights_at(self, p, part="all"):
        acc = {}
        for _, i, d in self.kd[part].find_n(p, 4):
            k = 1.0 / (d * d + 1e-5)
            for n, w in self.wv[i][1].items():
                acc[n] = acc.get(n, 0.0) + w * k
        total = sum(acc.values()) or 1.0
        return {n: w / total for n, w in acc.items()}

    def skirt_weights(self, p, top=0.99, span=0.17):
        """スカート用: 上は腰、下へ行くほど太ももに追従。左右は中央でなめらかに混ぜる (座っても裂けない)。"""
        zt = self.z(top)
        if p.z > self.z(1.04):
            return self.weights_at(p, "torso")
        s = smooth01((zt - p.z) / span)
        r = smooth01((p.x + 0.07) / 0.14)
        return {"J_Bip_C_Hips": 1 - s, "J_Bip_R_UpperLeg": s * r, "J_Bip_L_UpperLeg": s * (1 - r)}

    def bind(self, ob, weights="all", hang=False):
        """weights: "all" / "torso" / "arm" / "R" / "L" (近い肌から) または 座標→{骨名: 重み} の関数"""
        fn = weights if callable(weights) else (lambda p: self.weights_at(p, weights))
        ob.vertex_groups.clear()
        groups = {}
        for v in ob.data.vertices:
            w = fn(v.co)
            total = sum(w.values()) or 1.0
            for n, x in w.items():
                if x / total < 0.005:
                    continue
                if n not in groups:
                    groups[n] = ob.vertex_groups.new(name=n)
                groups[n].add([v.index], x / total, "REPLACE")
        if hang:
            g = ob.vertex_groups.new(name=HANG)
            zt = self.z(1.02)
            for v in ob.data.vertices:
                g.add([v.index], smooth01((zt - v.co.z) / 0.06), "REPLACE")
        mod = ob.modifiers.get("arm") or ob.modifiers.new("arm", "ARMATURE")
        mod.object = self.arm
        ob.parent = self.arm
        return ob

    def adopt(self, ob):
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        self.coll.objects.link(ob)

    def mesh(self, name, verts, faces, m, weights="all", line=0.0009, smooth=True, part="other", hang=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], faces)
        me.update()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("%s_%s" % (self.prefix, name), me)
        self.coll.objects.link(ob)
        ob["part"] = part
        me.materials.append(m)
        for p in me.polygons:
            p.use_smooth = smooth
        self.bind(ob, weights, hang)
        if line:
            self.V.add_outline(ob, line)
        return ob

    def grid(self, name, rows, m, weights="all", line=0.0009, loop=True, part="other", hang=False):
        """rows: 輪 (点の列) を並べたもの。となり同士を面でつなぐ。"""
        n, k = len(rows[0]), len(rows)
        faces = []
        for r in range(k - 1):
            for i in range(n if loop else n - 1):
                j = (i + 1) % n
                faces.append((r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i))
        return self.mesh(name, [p for row in rows for p in row], faces, m, weights, line, part=part, hang=hang)

    def tube(self, name, pts, r, m, weights="all", closed=False, seg=8, line=0.0006, part="other", hang=False):
        pts = list(pts) + ([pts[0], pts[1]] if closed else [])
        rows, prev = [], None
        for i, p in enumerate(pts[:-1] if closed else pts):
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            u = d.orthogonal() if prev is None else prev - d * prev.dot(d)
            u.normalize()
            prev = u
            w = d.cross(u)
            rows.append([p + (u * math.cos(a) + w * math.sin(a)) * r for a in (2 * math.pi * k / seg for k in range(seg))])
        return self.grid(name, rows, m, weights, line, part=part, hang=hang)

    def frill(self, name, path, outs, normals, width, m, weights="all", closed=True, pleats=None, part="trim",
              hang=False):
        """path に沿ったフリル。outs: 広がる向き、normals: ひだが前後する向き"""
        length = sum((b - a).length for a, b in zip(path, path[1:] + ([path[0]] if closed else [])))
        pleats = pleats or max(8, int(length / 0.024))
        per, nv = 8, 4
        n = pleats * per
        R = self.V.resample
        P, O, Nn = R(path, n, closed), R(outs, n, closed), R(normals, n, closed)
        rows = []
        for i in range(n):
            ph = 2 * math.pi * i / per
            row = []
            for j in range(nv):
                t = j / (nv - 1)
                s = 1 - 0.14 * (1 - abs(math.sin(ph / 2))) if j == nv - 1 else 1
                row.append(P[i] + O[i].normalized() * (width * t * s) + Nn[i].normalized() * (math.sin(ph) * width * 0.2 * t))
            rows.append(row)
        if closed:
            rows.append(rows[0])
        return self.grid(name, rows, m, weights, 0.0005, loop=False, part=part, hang=hang)

    # ---- 体のまわりの測定
    @staticmethod
    def _ray(tree, c, d, reach=0.45):
        """c から d 方向で、いちばん外側の面までの距離"""
        h = tree.ray_cast(c + d * reach, -d, reach)
        return None if h[0] is None else (h[0] - c).dot(d)

    def section(self, trees, z, cy, n=N, default=0.02):
        """高さ z の断面の凸包を、中心 (0, cy) からの角度ごとの半径で返す (布は谷間に沈まない)。"""
        c = Vector((0, cy, z))
        pts = []
        for i in range(n):
            th = 2 * math.pi * i / n
            d = Vector((math.sin(th), math.cos(th), 0))
            r = max((self._ray(t, c, d) or 0.0) for t in trees) or default
            pts.append((d.x * r, d.y * r))
        step = 2 * math.pi / n
        for v in self.under:
            if abs(v.z - z) < 0.012:
                a = math.atan2(v.x, v.y - cy) % (2 * math.pi)
                r = math.hypot(v.x, v.y - cy) + 0.003
                for i in (int(a / step) % n, (int(a / step) + 1) % n):
                    if r > math.hypot(*pts[i]):
                        pts[i] = (math.sin(i * step) * r, math.cos(i * step) * r)
        P = sorted(set(pts))

        def half(seq):
            h = []
            for p in seq:
                while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                    h.pop()
                h.append(p)
            return h[:-1]

        hull = half(P) + half(P[::-1])
        out = []
        for i in range(n):
            th = 2 * math.pi * i / n
            dx, dy = math.sin(th), math.cos(th)
            best = math.hypot(*pts[i])
            for a, b in zip(hull, hull[1:] + hull[:1]):
                ex, ey = b[0] - a[0], b[1] - a[1]
                den = dx * ey - dy * ex
                if abs(den) < 1e-12:
                    continue
                t = (a[0] * ey - a[1] * ex) / den
                u = (a[0] * dy - a[1] * dx) / den
                if t > 0 and -1e-6 <= u <= 1 + 1e-6:
                    best = max(best, t)
            out.append(best)
        return out

    @staticmethod
    def around(z, cy, th, r):
        return Vector((math.sin(th) * r, cy + math.cos(th) * r, z))

    def surface(self, ob, x, z, front=True, gap=0.003):
        """服 ob の前面 (front=False なら背面) の点。"""
        t = BVHTree.FromPolygons([v.co for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])
        s = 1 if front else -1
        h = t.ray_cast(Vector((x, 0.7 * s, z)), Vector((0, -s, 0)))
        return None if h[0] is None else h[0] + Vector((0, gap * s, 0))


# ---------------------------------------------------------------- 下着が透けないように
def clear_under(f, objs):
    """下着のひもや縁が出てくる所だけ、布を少し外へふくらませる。"""
    for ob in objs:
        if ob.get("part") not in ("body", "hip"):
            continue
        me = ob.data
        co = [v.co.copy() for v in me.vertices]
        tree = BVHTree.FromPolygons(co, [list(p.vertices) for p in me.polygons])
        kd = KDTree(len(co))
        for i, p in enumerate(co):
            kd.insert(p, i)
        kd.balance()
        push = {}
        for u in f.under:
            loc, nor, _, dist = tree.find_nearest(u, 0.012)
            if loc is None:
                continue
            if nor.x * loc.x + nor.y * (loc.y - f.cy) < 0:
                nor = -nor
            depth = (u - loc).dot(nor) + 0.003
            if depth <= 0:
                continue
            for p, i, d in kd.find_range(loc, 0.016):
                k = depth * min(1.0, (0.016 - d) / 0.008)
                if k > push.get(i, (0, None))[0]:
                    push[i] = (k, nor.copy())
        for i, (k, nor) in push.items():
            me.vertices[i].co += nor * k
        me.update()


# ---------------------------------------------------------------- 座ったときの補正
def sit_keys(f, objs):
    """腰から垂れる部分に、脚を曲げたら裾が太ももに沿って閉じる表情キー (左右) を付ける。"""
    zs = [f.zs[2] + (f.zs[3] - f.zs[2]) * i / 8 for i in range(9)]
    rad = []
    for z in zs:
        c = Vector((f.leg_x[0] * 0.75, -0.004, z))
        rad.append([f._ray(f.legs[1], c, Vector((0, s, 0)), 0.16) or 0.06 for s in (1, -1)])
    for ob in objs:
        g = ob.vertex_groups.get(HANG)
        if not g or ob.data.shape_keys:
            continue
        low = [v for v in ob.data.vertices if v.co.z < f.zs[3] - 0.01]
        if not low:
            continue
        ob.shape_key_add(name="Basis", from_mix=False)
        for side in ("R", "L"):
            key = ob.shape_key_add(name="sit_" + side, from_mix=False)
            for v in low:
                co = v.co
                i = min(max(int(round((co.z - zs[0]) / (zs[1] - zs[0]))), 0), 8)
                front, back = rad[i][0] + 0.022, rad[i][1] + 0.016
                y = -0.004 + min(max(co.y + 0.004, -back), front)
                r = smooth01((co.x + 0.07) / 0.14)
                w = smooth01((f.zs[3] - co.z) / 0.22) * (r if side == "R" else 1 - r)
                key.data[v.index].co = co + Vector((0, (y - co.y) * w, 0))
            d = key.driver_add("value").driver
            var = d.variables.new()
            var.name, var.type = "a", "ROTATION_DIFF"
            for t, bone in zip(var.targets, ("J_Bip_%s_UpperLeg" % side, "J_Bip_C_Hips")):
                t.id, t.bone_target = f.arm, bone
            rest = f.arm.data.bones["J_Bip_%s_UpperLeg" % side].matrix_local.to_quaternion().rotation_difference(
                f.arm.data.bones["J_Bip_C_Hips"].matrix_local.to_quaternion()).angle
            d.expression = "min(max((abs(a-%.4f)-0.35)/1.0, 0), 1)" % rest


# ================================================================ 上着
@extras
def top(f, color=(250, 248, 252), hem_z=0.98, sleeve=1.0, ease=0.010, collar="peter", neck=0.040,
        collar_color=None, frill=False, frill_color=(255, 255, 255), cuff_color=None, hem_band=None,
        drape=0.45, sleeve_loose=0.0, name="top"):
    """シャツ・ブラウス・ジャケット・パーカー。
    hem_z: 裾の高さ。sleeve: 袖丈 (0=なし, 0.35=半袖, 1=手首まで)。ease: ゆとり。neck: 襟ぐりの半径。
    collar: "none" / "stand" (詰め襟) / "peter" (丸襟) / "shirt" (尖った襟) / "hood"。
    drape: 胸の下で布が体に寄る強さ (小さいほどゆったり)。frill: 襟ぐりと袖口にフリル。
    hem_band: 裾と袖口のリブの色。
    """
    m = f.mat(color)
    hem_z, zy, cy = f.z(hem_z), f.z(1.29), f.cy
    low = f.z(0.9)
    # ---- 胴 (裾 → 脇の下)
    zs = [hem_z + (zy - hem_z) * j / 16 for j in range(17)]
    trees = lambda z: [f.torso] if z > low else [f.torso, f.legs[1], f.legs[-1]]
    R = [[r + ease for r in f.section(trees(z), z, cy)] for z in zs]
    for j in range(len(zs) - 2, -1, -1):                # 上の張り出しから布が下がる
        dz = zs[j + 1] - zs[j]
        R[j] = [max(a, b - drape * dz) for a, b in zip(R[j], R[j + 1])]
    for _ in range(3):
        R = [[max(R[j][i] - 0.002, (R[max(j - 1, 0)][i] + 2 * R[j][i] + R[min(j + 1, len(zs) - 1)][i]) / 4)
              for i in range(N)] for j in range(len(zs))]
    rows = [[f.around(z, cy, 2 * math.pi * i / N, R[j][i]) for i in range(N)] for j, z in enumerate(zs)]
    # ---- 肩 (脇の下 → 襟ぐり): 胸の中の一点から見た外形に沿わせる
    c = Vector((0, cy, zy))
    # 襟ぐりは首の太さから決める (neck は首が半径 0.028 m のときの値)。高さも首の付け根で止める
    zk = f.z(1.415)
    axis = Vector((0, f.neck_y, zk + 0.012))
    around = [f._ray(f.torso, axis, Vector((math.sin(a), math.cos(a), 0)), 0.09) for a in (i * math.pi / 8 for i in range(16))]
    around = sorted(r for r in around if r)
    neck = neck + max(0.0, (around[len(around) // 2] if around else 0.028) - 0.028)
    cols = []
    near = [((v - c).length + 0.004, (v - c).normalized()) for v in f.under if v.z > zy - 0.03]
    for i in range(N):
        th = 2 * math.pi * i / N
        dh = Vector((math.sin(th), math.cos(th), 0))
        prev = [R[-1][i]]

        def at(phi):
            d = dh * math.cos(phi) + Vector((0, 0, math.sin(phi)))
            r = f._ray(f.torso, c, d)
            u = max((r_ for r_, d_ in near if d_.dot(d) > 0.995), default=0.0)
            r = prev[0] if r is None else max(r, u) + ease + 0.0015 * math.sin(max(phi, 0.0))
            return c + d * r, r

        zn = f.z(1.398 - 0.006 * math.cos(th))      # 襟ぐりの高さ (前を少し低く)
        lo, hi = 0.0, math.radians(89.5)
        for _ in range(22):
            mid = (lo + hi) / 2
            p, _r = at(mid)
            if p.z < zn - 0.008 or (p.z < zn + 0.048 * math.sin(th) ** 2 and math.hypot(p.x, p.y - f.neck_y) > neck):
                lo = mid
            else:
                hi = mid
        raw = []
        for k in range(1, 15):
            p, prev[0] = at(lo * k / 14)
            raw.append(p)
        col = raw
        for _ in range(2):
            col = [col[0]] + [(col[k - 1] + col[k] * 2 + col[k + 1]) / 4 for k in range(1, 13)] + [col[13]]
        col = [a if (a - c).length >= (b - c).length - 0.0012 else b for a, b in zip(col, raw)]
        cols.append(col)
    rows += [[cols[i][k] for i in range(N)] for k in range(14)]
    body_ob = f.grid(name + "_body", rows, m, "torso", part="body")
    neckline = rows[-1]
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in rows[0]]
    if hem_band:
        f.grid(name + "_hemrib", [[p + o * 0.0015 for p, o in zip(rows[0], out)],
                                  [p + o * 0.0035 for p, o in zip(rows[2], out)]], f.mat(hem_band), "torso", 0.0006,
               part="hem")

    # ---- 袖
    if sleeve > 0:
        for s in (1, -1):
            side = "R" if s > 0 else "L"
            x0, x1 = f.x(0.112), f.x(0.130 + 0.390 * min(sleeve, 1.0))
            elbow, wrist = f.x(0.33), f.x(0.52)
            n, k = 40, 26
            srows, base = [], []
            for j in range(k):
                x = x0 + (x1 - x0) * j / (k - 1)
                t = min(max((x - elbow) / (wrist - elbow), 0), 1)
                axis = Vector((s * x, f.arm_y + 0.001 + 0.016 * t, f.z(1.378) - 0.006 - 0.004 * t))
                t2 = smooth01((x - x0) / 0.10)
                ring = []
                for i in range(n):
                    a = 2 * math.pi * i / n
                    d = Vector((0, math.cos(a), math.sin(a)))
                    ring.append(f._ray(f.arms[s], axis, d, 0.075) or (base[-1][i] if base else 0.035))
                ring = [max(ring[i], (ring[i - 1] + ring[(i + 1) % n]) / 2) for i in range(n)]
                base.append(ring)
                extra = ease * 0.9 + sleeve_loose * t2 * (0.5 + 0.5 * smooth01((x - f.x(0.25)) / 0.22))
                if j >= k - 3 and sleeve_loose:      # 袖口は絞る
                    extra = ease * 0.9 + sleeve_loose * 0.25
                srows.append((axis, ring, extra))
            prow = []
            for j, (axis, ring, extra) in enumerate(srows):
                smoothed = [(base[max(j - 1, 0)][i] + 2 * base[j][i] + base[min(j + 1, k - 1)][i]) / 4 for i in range(n)]
                prow.append([axis + Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)))
                             * (max(smoothed[i], ring[i]) + extra) for i in range(n)])
            f.grid(name + "_sleeve", prow, m, "arm", part="sleeve_" + side)
            end = prow[-1]
            ax = srows[-1][0]
            radial = [(p - ax).normalized() for p in end]
            cc = hem_band or cuff_color
            if cc and sleeve > 0.6:
                f.grid(name + "_cuff", [[p + d * 0.0025 for p, d in zip(prow[-4], radial)],
                                        [p + d * 0.0025 + Vector((s * 0.004, 0, 0)) for p, d in zip(end, radial)]],
                       f.mat(cc), "arm", 0.0006, part="cuff_" + side)
            if frill:
                f.frill(name + "_cfrill", [p.copy() for p in end], [d * 0.45 + Vector((s, 0, 0)) for d in radial],
                        radial, 0.022, f.mat(frill_color), "arm")

    # ---- 襟
    cm = f.mat(collar_color or color)
    ncen = sum(neckline, Vector()) / N
    outd = [Vector((p.x, p.y - ncen.y, 0)).normalized() for p in neckline]
    tree = BVHTree.FromPolygons([v.co for v in body_ob.data.vertices], [list(p.vertices) for p in body_ob.data.polygons])
    inner = Vector((0, f.neck_y, f.z(1.28)))

    def on_cloth(p, gap):
        loc, nor, _, _ = tree.find_nearest(p)
        if nor.dot(loc - inner) < 0:
            nor = -nor
        return loc + nor * gap if (p - loc).dot(nor) < gap else p

    if collar == "stand":
        up = []                                    # 首に沿って立ち上げる
        for p in neckline:
            d = Vector((p.x, p.y - f.neck_y, 0))
            r = min(d.length, neck * 0.92)
            up.append(Vector((0, f.neck_y, p.z + 0.024)) + d.normalized() * r)
        mid = [a.lerp(b, 0.45) + Vector((0, 0, -0.002)) for a, b in zip(neckline, up)]
        f.grid(name + "_collar", [neckline, mid, up], cm, "torso", 0.0007, part="collar")
        f.tube(name + "_collar_edge", up, 0.0018, f.mat(frill_color), "torso", closed=True)
        if frill:
            f.frill(name + "_nfrill", [p.copy() for p in up], [o * 0.5 + Vector((0, 0, 1)) for o in outd], outd,
                    0.009, f.mat(frill_color), "torso", pleats=26)
    elif collar in ("peter", "shirt"):
        for s in (1, -1):
            idx = [(s * k) % N for k in range(0, N // 2 + 1)]
            flap = []
            for t in (0.0, 0.34, 0.67, 1.0):
                row = []
                for a, i in enumerate(idx):
                    u = a / (len(idx) - 1)           # 0 = 前の中心, 1 = 後ろの中心
                    w = 0.040
                    if collar == "peter":
                        w *= 0.45 + 0.55 * smooth01(u / 0.14)
                    else:
                        w *= 0.55 + 0.9 * math.exp(-((u - 0.09) / 0.07) ** 2)
                    p = neckline[i]
                    q = p + (outd[i] + Vector((0, 0, -0.55))).normalized() * (w * t)
                    row.append(on_cloth(q, 0.004 + 0.003 * t) if t else p + Vector((0, 0, 0.004)))
                flap.append(row)
            f.grid(name + "_collar", flap, cm, "torso", 0.0008, loop=False, part="collar")
        f.tube(name + "_neckband", [p + Vector((0, 0, 0.004)) for p in neckline], 0.003, cm, "torso", closed=True,
               part="collar")
    else:
        f.tube(name + "_neckrib", neckline, 0.005, f.mat(hem_band or color), "torso", closed=True, part="collar")
    if collar == "hood":
        back = [i for i in range(N) if math.cos(2 * math.pi * i / N) < 0.35]
        hrows = []
        for t in [k / 10 for k in range(11)]:
            row = []
            for a, i in enumerate(back):
                u = a / (len(back) - 1) * 2 - 1
                p = neckline[i]
                drop = 0.165 * (1 - abs(u) ** 1.8)
                q = Vector((p.x * (1 + 1.5 * math.sin(t * math.pi * 0.7)), p.y - 0.02 * t, p.z - drop * t))
                gap = 0.006 + 0.017 * math.sin(math.pi * t) * (1 - u * u)
                loc = tree.ray_cast(Vector((q.x, -0.7, q.z)), Vector((0, 1, 0)))
                if loc[0] is not None and t > 0.15:
                    q.y = min(q.y, loc[0].y - gap)
                row.append(q)
            hrows.append(row)
        f.grid(name + "_hood", hrows, m, "torso", 0.0009, loop=False, part="hood")
        f.tube(name + "_hood_edge", [hrows[0][0]] + [r[0] for r in hrows] + [r[-1] for r in hrows[::-1]], 0.004, cm,
               "torso", part="hood")

    if frill and collar in ("peter", "shirt"):
        zt = neckline[0].z - 0.045
        for s in (1, -1):                             # 前立ての両脇のフリル
            path = [f.surface(body_ob, s * 0.016, zt - (zt - f.z(1.13)) * k / 10) for k in range(11)]
            path = [p for p in path if p is not None]
            f.frill(name + "_placket_frill", path, [Vector((s, 0.15, 0))] * len(path),
                    [Vector((0, 1, 0))] * len(path), 0.016, f.mat(frill_color), "torso", closed=False)
    return body_ob


# ================================================================ スカート
@extras
def skirt(f, color=(56, 48, 66), length=0.50, waist_z=1.05, ease=0.014, flare=0.09, pleats=0, frill=False,
          frill_color=(255, 255, 255), band_color=None, hem_line=None, name="skirt"):
    """length: ウエストから裾まで (0.50 でひざ丈)。flare: 裾の広がり。pleats: ひだの数 (0=なし)。
    band_color: ウエストの帯。hem_line: 裾の少し上のラインの色。下 1/4 は別の部品 "hem" (裾の段)。
    """
    top_z, bottom = f.z(waist_z), f.z(waist_z - length)
    cy = f.cy
    k = 34
    zs = [top_z + (bottom - top_z) * j / (k - 1) for j in range(k)]
    R = []
    for z in zs:
        trees = [f.torso, f.legs[1], f.legs[-1]] if z < f.z(1.0) else [f.torso]
        r = [x + ease for x in f.section(trees, z, cy, default=0.05)]
        if R:
            r = [max(a, b) for a, b in zip(r, R[-1])]
        R.append(r)
    top_r = R[0]
    rows = []
    for j, z in enumerate(zs):
        t = j / (k - 1)
        row = []
        for i in range(N):
            th = 2 * math.pi * i / N
            avg = sum(R[j]) / N
            k2 = smooth01(t * 2.2) * 0.45            # 下ほど円に近づける
            r = R[j][i] + (max(avg, R[j][i]) - R[j][i]) * k2 + flare * t ** 1.3
            if pleats:
                r += (0.003 + 0.011 * t) * abs(math.sin(th * pleats / 2)) * smooth01(t * 5)
            row.append(f.around(z, cy, th, max(r, top_r[i])))
        rows.append(row)
    w = lambda p: f.skirt_weights(p)
    cut = 25
    m = f.mat(color)
    f.grid(name, rows[:cut + 1], m, w, part="skirt", hang=True)
    f.grid(name + "_tier", rows[cut:], m, w, part="hem", hang=True)
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in rows[-1]]
    if band_color:
        f.grid(name + "_band", [[f.around(z, cy, 2 * math.pi * i / N, top_r[i] + 0.004) for i in range(N)]
                                for z in (top_z + 0.020, top_z - 0.014)], f.mat(band_color), "torso", 0.0007, part="sash")
    if hem_line:
        f.grid(name + "_line", [[p + o * 0.0018 for p, o in zip(rows[j], out)] for j in (k - 4, k - 3)],
               f.mat(hem_line), w, 0, part="hemline", hang=True)
    if frill:
        f.frill(name + "_frill", [p + o * 0.001 for p, o in zip(rows[-1], out)],
                [o * 0.3 + Vector((0, 0, -1)) for o in out], out, 0.028, f.mat(frill_color), w, hang=True)


# ================================================================ ズボン
@extras
def pants(f, color=(92, 104, 140), ankle_z=0.11, waist_z=1.04, ease=0.012, loose=0.010, cuff_color=None,
          band_color=None, name="pants"):
    """ankle_z: 裾の高さ (0.11=足首, 0.6=ハーフ)。ease: 腰まわりのゆとり。loose: 脚の太さのゆとり。"""
    cy = f.cy - 0.004
    m = f.mat(color)
    top_z, crotch = f.z(waist_z), f.z(0.845)
    zs = [top_z - (top_z - crotch) * j / 14 for j in range(15)]
    R = []
    for z in zs:
        r = [x + ease for x in f.section([f.torso, f.legs[1], f.legs[-1]], z, cy, default=0.05)]
        R.append([max(a, b - 0.004) for a, b in zip(r, R[-1])] if R else r)
    rows = [[f.around(z, cy, 2 * math.pi * i / N, R[j][i]) for i in range(N)] for j, z in enumerate(zs)]
    rows.append([Vector((p.x * 0.8, cy + (p.y - cy) * 0.62, crotch - 0.035)) for p in rows[-1]])
    w = lambda p: f.skirt_weights(p, 0.99, 0.15)
    f.grid(name + "_hip", rows, m, w, part="hip")
    if band_color:
        f.grid(name + "_band", [[f.around(z, cy, 2 * math.pi * i / N, R[0][i] + 0.003) for i in range(N)]
                                for z in (top_z + 0.008, top_z - 0.022)], f.mat(band_color), "torso", 0.0007, part="sash")
    for s in (1, -1):
        n, k = 40, 40
        side = "R" if s > 0 else "L"
        hi, lo = f.z(0.93), f.z(ankle_z)
        knee, ankle = f.zs[2], f.zs[1]
        legrows = []
        for j in range(k):
            z = hi + (lo - hi) * j / (k - 1)
            u = min(max((f.zs[3] - z) / (f.zs[3] - knee), 0), 1)
            u2 = min(max((knee - z) / (knee - ankle), 0), 1)
            lx = interp(z, f.zs[1:4], f.leg_x[::-1])
            c = Vector((s * lx, 0.001 - 0.008 * u - 0.024 * u2, z))
            ring = []
            for i in range(n):
                a = 2 * math.pi * i / n
                d = Vector((math.sin(a), math.cos(a), 0))
                ring.append(f._ray(f.legs[s], c, d, 0.16) or 0.03)
            legrows.append((c, ring))
        out, running = [], None
        for j, (c, ring) in enumerate(legrows):
            z = c.z
            ring = [max(legrows[q][1][i] for q in range(max(j - 1, 0), min(j + 2, k))) for i in range(n)]
            mean = sum(ring) / n
            t = smooth01((f.z(0.80) - z) / 0.30)
            r = [max(x, x + (mean - x) * 0.7) + 0.007 + loose * t for x in ring]
            if z < f.z(0.50):                        # ひざ下はすとんと落とす
                running = max(running or 0.0, sum(r) / n - 0.004)
                floor = min(running, 0.052 + loose)
                r = [max(x, floor) for x in r]
            row = []
            for i in range(n):
                a = 2 * math.pi * i / n
                p = c + Vector((math.sin(a), math.cos(a), 0)) * r[i]
                if p.x * s < 0.0015 and z > f.z(0.5):     # 内またが反対の脚へ入らない
                    p.x = s * 0.0015
                if p.x * s < 0.02:                        # 股の下は少し重ねて、脚を細くしても隙間が開かないように
                    p.x -= s * 0.02 * smooth01((z - f.z(0.72)) / 0.08) * min(1.0, (0.02 - p.x * s) / 0.018)
                row.append(p)
            out.append(row)
        zc = f.z(0.86)
        leg_w = (lambda side: lambda p: f.skirt_weights(p, 0.99, 0.15) if p.z > zc else f.weights_at(p, side))(side)
        f.grid(name + "_leg", out, m, leg_w, part="leg_" + side)
        if cuff_color:
            end, c = out[-1], legrows[-1][0]
            f.grid(name + "_hem", [[p + (p - c).normalized() * 0.003 for p in row] for row in (out[-3], end)],
                   f.mat(cuff_color), leg_w, 0.0007, part="hem")


# ================================================================ ワンピース
@extras
def dress(f, color=(42, 36, 52), length=0.51, sleeve=1.0, ease=0.009, flare=0.11, pleats=0, collar="stand",
          collar_color=None, neck=0.036, frill=False, frill_color=(255, 255, 255), cuff_color=None,
          sash_color=None, sleeve_loose=0.0, name="dress"):
    """上着 + スカートをウエストで切り替えたワンピース。引数の意味は top / skirt と同じ。"""
    t = top(f, color, hem_z=1.02, sleeve=sleeve, ease=ease, collar=collar, neck=neck, collar_color=collar_color,
            frill=frill, frill_color=frill_color, cuff_color=cuff_color, drape=0.9, sleeve_loose=sleeve_loose,
            name=name)
    skirt(f, color, length, ease=ease + 0.008, flare=flare, pleats=pleats, frill=frill, frill_color=frill_color,
          band_color=sash_color or color, name=name + "_skirt")
    return t


# ================================================================ 靴下
@extras
def socks(f, color=(255, 252, 255), top_z=0.30, band=None, ease=0.0012, name="socks"):
    """肌に沿った靴下・タイツ。top_z: はき口の高さ (0.20=短い, 0.50=ひざ下, 0.71=ひざ上)。band: はき口の色。"""
    top_z, xmax = f.z(top_z), 3.2 * f.leg_x[0]
    for s, side in ((1, "R"), (-1, "L")):
        ob = f.body.copy()
        ob.data = f.body.data.copy()
        ob.name = "%s_%s_%s" % (f.prefix, name, side)
        f.coll.objects.link(ob)
        for m in list(ob.modifiers):
            if m.type != "ARMATURE":
                ob.modifiers.remove(m)
        skin = {i for i, m in enumerate(ob.data.materials) if "SKIN" in m.name and "Body" in m.name and m.name[-5:] != "_line"}
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin
                                                      or x.calc_center_median().x * s < 0])
        for z in (top_z, top_z - 0.012):
            geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
        bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.calc_center_median().z > top_z
                                                      or abs(x.calc_center_median().x) > xmax])
        bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
        bm.normal_update()
        for v, n in [(v, v.normal.copy()) for v in bm.verts]:
            v.co += n * ease
        for x in bm.faces:
            x.material_index = 1 if x.calc_center_median().z > top_z - 0.012 else 0
        bm.to_mesh(ob.data)
        bm.free()
        idx = [p.material_index for p in ob.data.polygons]
        ob.data.materials.clear()
        ob.data.materials.append(f.mat(color))
        ob.data.materials.append(f.mat(band or color))
        ob.data.polygons.foreach_set("material_index", idx)
        ob["part"] = "socks_" + side
        f.V.add_outline(ob, 0.0007)


# ================================================================ 靴
@extras
def shoes(f, color=(120, 80, 70), sole_color=(70, 48, 48), style="loafer", accent=None, sole_h=0.018,
          gloss=0.5, name="shoes"):
    """style: "loafer" (甲が浅い) / "strap" (甲にベルト) / "sneaker" (ひも靴, 足首まで)。
    sole_h: 底の厚み。accent: ベルトやひもの色。
    """
    feet = [co for co, _ in f.wv if co.z < f.z(0.20)]
    for s in (1, -1):
        side = "R" if s > 0 else "L"
        pts = [p for p in feet if p.x * s > 0]
        low = [p for p in pts if p.z < f.z(0.10)]
        y0, y1 = min(p.y for p in low) - 0.008, max(p.y for p in low) + 0.016
        k, n = 24, 28
        sec = []
        for j in range(k):
            y = y0 + (y1 - y0) * j / (k - 1)
            zcap = f.z({"loafer": 0.092, "strap": 0.082, "sneaker": 0.125}[style])
            near = [p for p in pts if abs(p.y - y) < 0.014 and p.z < zcap + 0.01]
            if not near:
                near = sorted(pts, key=lambda p: abs(p.y - y))[:4]
            xa, xb = min(p.x for p in near), max(p.x for p in near)
            sec.append([xa, xb, min(max(p.z for p in near), zcap), min(p.z for p in near)])
        for _ in range(2):
            sec = [sec[0]] + [[min(sec[j][0], (sec[j - 1][0] + sec[j + 1][0]) / 2), max(sec[j][1], (sec[j - 1][1] + sec[j + 1][1]) / 2),
                               max(sec[j][2], (sec[j - 1][2] + sec[j + 1][2]) / 2), sec[j][3]] for j in range(1, k - 1)] + [sec[-1]]
        upper, sole = [], []
        for j, (xa, xb, zt, zb) in enumerate(sec):
            y = y0 + (y1 - y0) * j / (k - 1)
            e = min(j, k - 1 - j) / 3.0
            round_ = math.sqrt(max(0.0, 1 - (1 - min(e, 1.0)) ** 2)) * 0.45 + 0.55   # 前後の端を丸める
            cx = (xa + xb) / 2
            hw = max((xb - xa) / 2 + 0.0065, 0.022) * round_
            floor = max(sole_h, zb - 0.010)            # かかとは素体の足裏に合わせて底を厚く
            h = max(zt + 0.008 - floor, 0.016)
            ring = []
            for i in range(n):
                a = 2 * math.pi * i / n
                ca, sa = math.cos(a), math.sin(a)
                x = cx + hw * math.copysign(abs(ca) ** 0.6, ca)
                z = floor + (h * abs(sa) ** 0.75 if sa >= 0 else -0.004 * abs(sa))
                ring.append(Vector((x, y, z)))
            upper.append(ring)
            sw = hw + 0.0035
            base = floor - 0.001
            sole.append([Vector((cx + sw, y, base)), Vector((cx + sw, y, base * 0.4)), Vector((cx + sw * 0.94, y, 0.0)),
                         Vector((cx - sw * 0.94, y, 0.0)), Vector((cx - sw, y, base * 0.4)), Vector((cx - sw, y, base))])
        for nm, rows, col, g, part in ((name, upper, color, gloss, "shoes_" + side),
                                       (name + "_sole", sole, sole_color, 0.0, "sole")):
            a = sum(rows[0], Vector()) / len(rows[0])
            b = sum(rows[-1], Vector()) / len(rows[-1])
            f.grid(nm, [[a] * len(rows[0])] + rows + [[b] * len(rows[-1])], f.mat(col, gloss=g), side, part=part)
        ac = f.mat(accent or sole_color, gloss=gloss)
        tree = BVHTree.FromPolygons([p for r in upper for p in r],
                                    [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
                                     for j in range(k - 1) for i in range(n)])

        def over(x, y):
            h = tree.ray_cast(Vector((x, y, 0.4)), Vector((0, 0, -1)))
            return None if h[0] is None else h[0] + Vector((0, 0, 0.0025))

        cx = s * (f.leg_x[2] + 0.001)
        for y in {"strap": [0.030], "sneaker": [0.008, 0.028, 0.048], "loafer": [0.040]}[style]:
            path = [over(cx + dx * 0.004, y) for dx in range(-8, 9)]
            path = [p for p in path if p is not None]
            f.tube(name + "_strap", path, 0.0022 if style == "sneaker" else 0.004, ac, side, part="strap")
