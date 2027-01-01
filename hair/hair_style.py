# ===== このファイルの地図 =====
# 髪型の定義から房を作る共通部分。
# 流れ: Builder(...) -> build() -> materials() -> Locks.mesh()
#   build の順: crown (つむじ) -> pull (結び目へ) -> curtain (ボブの幕) -> bangs (前髪)
#               -> strands (横) -> bundles (束。bundle -> bundle_point) -> sheets (背中) -> cap (地肌の殻)
#   房1本  : Locks.add (_ring, _vert, uv_at, _faces)
#   位置計算: P, stretch, dome_y, front, on_dome, radial, facing, clear_front
#   テクスチャ: paint (paint_streaks, stripe, paint_halo)
#   形の関数: smooth, prof, curled
#
# 区分ごとの定義から髪の房のメッシュを組み立てる共通コード (髪型の生成エンジン)。
# テクスチャの塗り、房の形状、地肌・前髪・横髪・束・背中の幕の配置を担当する。
"""髪型の定義 (区分ごとの塊) から髪を作る共通部分。作り方の考え方は docs/hair_guide.md。

区分: crown (つむじから放射) / pull (結び目へ引き上げる) / curtain (頭をぐるりと下る短い幕)
/ bangs (前髪) / strands (もみあげ・横) / bundles (束: 芯の線 + 太さ = シルエット) / sheets (背中の幕)。
束の中は 大束 (to: 毛先が寄る先、curl: まとめて曲げる) → 房 → 遊び毛 (ごく少なく)。
座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。左右対称の区分は右側を書いて写す。
調整値: length (長さ) / volume (ボリューム) / spread (広がり) / bang (前髪の長さ)。1.0 が定義どおり。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
# ===== 読み込みと定数 =====
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, Matrix

HEAD_BONE = "J_Bip_C_Head"
# 頭の髪の外形 (楕円体): 中心の高さと半径 (幅 / 前 / 後ろ / 上)
# 頭の楕円体の中心の高さと半径 (横, 前, 後ろ, 上下)
CZ, RX, RYF, RYB, RZ = 0.085, 0.112, 0.108, 0.118, 0.132
BANG_FLOOR = 0.052          # 前髪の下限 (目の間まで。これより下げると鼻と口にかかる)
RING = 10                   # 房の断面の頂点数


# ===== テクスチャ =====
# {
#   "責務": {"smooth": "0〜1 の値を滑らかな S 字に変換する"},
#   "処理": ["0〜1 に切って3次式を掛ける"],
#   "引数": {"t": "入力値"},
#   "戻り値": {"value": "補間の割合"}
# }
def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- 塗り
# {
#   "責務": {"stripe": "揺らぐ縦の筋を1本描き重ねる"},
#   "処理": ["揺れる中心線を作る", "上下をぼかして色を混ぜる"],
#   "引数": {"img": "描き込む画像配列", "v": "縦位置の配列", "u": "横位置の配列", "rnd": "乱数", "c": "中心の横位置", "width": "太さ", "col": "色", "amount": "強さ", "lo": "始まる高さ", "hi": "終わる高さ"},
#   "戻り値": []
# }
def stripe(img, v, u, rnd, c, width, col, amount, lo, hi):
    wob = c + 0.06 * np.sin(v * rnd.uniform(5, 11) + rnd.uniform(0, 6))
    # 筋を少し揺らし、上下の端はぼかして重ねる
    m = np.clip(1 - np.abs(u[None, :] - wob[:, None]) / width, 0, 1)
    fade = np.clip((v - lo) / 0.08, 0, 1) * np.clip((hi - v) / 0.12, 0, 1)
    m = (m * fade[:, None] * amount)[..., None]
    img[:] = img * (1 - m) + col * m


# {
#   "責務": {"paint_streaks": "濃い筋と明るい筋を描く"},
#   "処理": ["2本ずつ筋を描く"],
#   "引数": {"img": "描き込む画像配列", "v": "縦位置の配列", "u": "横位置の配列", "rnd": "乱数", "pal": "配色"},
#   "戻り値": []
# }
def paint_streaks(img, v, u, rnd, pal):
    # 濃い筋2本と明るい筋2本を、位置を乱数でずらして描く
    dark = np.array(pal["dark"], np.float32) / 255
    light = np.array(pal["light"], np.float32) / 255
    stripe(img, v, u, rnd, rnd.uniform(-0.6, -0.3), 0.10, dark, 0.75, rnd.uniform(0, 0.2),
           rnd.uniform(0.6, 1.1))
    stripe(img, v, u, rnd, rnd.uniform(0.35, 0.65), 0.07, dark, 0.60, rnd.uniform(0.2, 0.5), 1.1)
    stripe(img, v, u, rnd, rnd.uniform(-0.15, 0.25), 0.22, light, 0.55, rnd.uniform(0.0, 0.3),
           rnd.uniform(0.5, 0.9))
    stripe(img, v, u, rnd, rnd.uniform(0.1, 0.4), 0.05, light, 0.85, rnd.uniform(0.3, 0.6), 1.05)


# {
#   "責務": {"paint_halo": "天使の輪の光を重ねる"},
#   "処理": ["ぎざぎざした一定の高さの帯を混ぜる"],
#   "引数": {"img": "描き込む画像配列", "v": "縦位置の配列", "u": "横位置の配列", "rnd": "乱数", "n": "パターン番号", "ring_v": "輪の縦位置", "pal": "配色"},
#   "戻り値": {"img": "重ねた画像配列"}
# }
def paint_halo(img, v, u, rnd, n, ring_v, pal):
    # 天使の輪: 高さ一定の、縦にぎざぎざした光 (画像の行 = 高さ)
    rows = v[:, None]
    # ぎざぎざの高さと、横で変わる太さを持つ帯にする
    zig = 0.009 * np.sin(u * 7 + n * 1.7) + 0.006 * np.sin(u * 17 + n)
    half = 0.016 * np.clip(1 - np.abs(u + rnd.uniform(-0.2, 0.2)) * 0.85, 0.15, 1)
    m = np.clip(1.4 - np.abs(rows - ring_v - zig[None, :]) / half[None, :], 0, 1)[..., None]
    return img * (1 - m) + np.array(pal["ring"], np.float32) / 255 * m


# {
#   "責務": {"paint": "房の髪テクスチャを作る"},
#   "処理": ["縦のグラデーションを作る", "パターンごとに筋と輪を描く"],
#   "引数": {"V": "vr_maid モジュール", "name": "画像名", "seed": "乱数の種", "ring_v": "輪の縦位置 (0 が上)", "pal": "配色"},
#   "戻り値": {"image": "画像"}
# }
def paint(V, name, seed, ring_v, pal):
    """縦 = 高さ (上が画像の上)、横 = 房の幅。4 種類の筋を横に並べる。"""
    rnd = random.Random(seed)
    # 画像の高さ、1パターンの幅、パターン数
    # 根元から毛先への階調を土台にして、4パターンを横に並べる
    h, w, nvar = 512, 96, 4
    v = np.linspace(0, 1, h)          # 0 = 上
    cols = np.array(pal["grad"], np.float32) / 255
    base = np.stack([np.interp(v, pal["stops"], cols[:, k]) for k in range(3)], 1)
    a = np.ones((h, w * nvar, 4), np.float32)
    u = np.linspace(-1, 1, w)
    for n in range(nvar):
        img = np.repeat(base[:, None, :], w, 1)
        paint_streaks(img, v, u, rnd, pal)
        a[:, n * w:(n + 1) * w, :3] = paint_halo(img, v, u, rnd, n, ring_v, pal)
    return V.new_img(name, a)


# ===== 房の入れ物 =====
# ---------------------------------------------------------------- 房
# {
#   "責務": {"Locks": "房を1つのメッシュにためる"},
#   "フィールド": {"V": "vr_maid モジュール", "z_top": "UV 上端の高さ", "z_bot": "UV 下端の高さ", "rnd": "筋を選ぶ乱数", "verts": "頂点", "faces": "面", "uvs": "頂点ごとの UV", "groups": "房の名前と頂点範囲"},
#   "処理": ["房を追加する", "メッシュにする"]
# }
class Locks:
    """房を 1 つのメッシュにためる。"""

    # {
    #   "責務": {"__init__": "空の入れ物を初期化する"},
    #   "処理": ["高さと乱数を保持して一覧を空にする"],
    #   "引数": {"V": "vr_maid モジュール", "z_top": "UV 上端の高さ", "z_bot": "UV 下端の高さ", "seed": "乱数の種"},
    #   "戻り値": []
    # }
    def __init__(self, V, z_top, z_bot, seed):
        self.V, self.z_top, self.z_bot = V, z_top, z_bot
        self.rnd = random.Random(seed)
        self.verts, self.faces, self.uvs, self.groups = [], [], [], []

    # {
    #   "責務": {"uv_at": "頂点の UV を返す"},
    #   "処理": ["横は筋パターンと断面位置、縦は高さから求める"],
    #   "引数": {"p": "頂点座標", "var": "パターン番号", "u": "断面の横位置"},
    #   "戻り値": {"uv": "(u, v)"}
    # }
    def uv_at(self, p, var, u):
        vv = 1 - (self.z_top - p.z) / (self.z_top - self.z_bot)
        return ((var + 0.5 + 0.48 * u) / 4, min(max(vv, 0.003), 0.997))

    # {
    #   "責務": {"_vert": "頂点と UV を追加する"},
    #   "処理": ["座標と UV を足す"],
    #   "引数": {"p": "座標", "var": "パターン番号", "u": "断面の横位置"},
    #   "戻り値": []
    # }
    def _vert(self, p, var, u):
        self.verts.append(p)
        self.uvs.append(self.uv_at(p, var, u))

    # {
    #   "責務": {"_ring": "房の断面の輪を1つ置く"},
    #   "処理": ["稜線と丸みのある断面の頂点を並べる"],
    #   "引数": {"center": "中心", "S": "幅方向", "N": "表の向き", "w": "半分の幅", "th": "半分の厚み", "cup": "両端の回り込み量", "var": "パターン番号"},
    #   "戻り値": []
    # }
    def _ring(self, center, S, N, w, th, cup, var):
        for j in range(RING):
            a = 2 * math.pi * j / RING
            c, s = math.cos(a), math.sin(a)
            lift = s * th * (1.0 if s > 0 else 0.45)
            # 中央の稜線と、頭側へ回り込む両端
            lift += th * 0.35 * max(0, s) * (1 - abs(c)) - cup * w * c * c
            self._vert(center + S * (c * w) + N * lift, var, c)

    # {
    #   "責務": {"_faces": "房の面を張る"},
    #   "処理": ["隣り合う輪と両端の点を面でつなぐ"],
    #   "引数": {"base": "最初の輪の頂点番号", "r0": "根元の点", "r1": "先端の点", "m": "輪の数"},
    #   "戻り値": []
    # }
    def _faces(self, base, r0, r1, m):
        for i in range(m - 1):
            for j in range(RING):
                a = base + i * RING + j
                b = base + i * RING + (j + 1) % RING
                self.faces.append((a, b, b + RING, a + RING))
        for j in range(RING):
            self.faces.append((r0, base + (j + 1) % RING, base + j))
            last = base + (m - 1) * RING
            self.faces.append((r1, last + j, last + (j + 1) % RING))

    # {
    #   "責務": {"add": "通る点に沿った房を1本追加する"},
    #   "処理": ["曲線と長さを求める", "位置ごとの向きと太さで輪を置く", "両端を閉じて名前を記録する"],
    #   "引数": {"name": "房の名前", "ctrl": "通る点", "width": "最大の幅", "thick": "最大の厚み", "out": "表の向きを返す関数", "profile": "幅の割合を返す関数", "samples": "区間ごとの分割数", "cup": "両端の回り込み量"},
    #   "戻り値": []
    # }
    def add(self, name, ctrl, width, thick, out, profile, samples=10, cup=0.18):
        """ctrl: 通る点 (世界座標)。width/thick: 最大の幅と厚み。out(p, t): 房の表の向き。
        profile(t): 0..1 の幅の割合。両端は 1 点に閉じる。"""
        # path: 房の芯の曲線、lens: 根元からの累積長
        path = self.V.bez(ctrl, samples)
        n = len(path)
        lens = [0.0]
        for i in range(1, n):
            lens.append(lens[-1] + (path[i] - path[i - 1]).length)
        base = len(self.verts)
        var = self.rnd.randrange(4)
        prev_s = None
        # 根元と先端を除く各点に、向きと太さに合わせた断面の輪を置く
        for i in range(1, n - 1):
            t = lens[i] / lens[-1]
            # T: 進行方向、N: 表の向き、S: 幅方向
            T = (path[i + 1] - path[i - 1]).normalized()
            N = out(path[i], t)
            N = (N - T * N.dot(T)).normalized()
            S = T.cross(N).normalized()
            if prev_s is not None and S.dot(prev_s) < 0:    # ねじれないよう向きをそろえる
                S, N = -S, -N
            prev_s = S
            k = max(profile(t), 0.03)
            w, th = width * k / 2, thick * (0.35 + 0.65 * k) / 2 * min(1, k * 2.5)
            self._ring(path[i], S, N, w, th, cup, var)
        # 両端を1点で閉じて、房の名前と頂点範囲を覚える
        r0 = len(self.verts)
        self._vert(path[0], var, 0)
        r1 = len(self.verts)
        self._vert(path[-1], var, 0)
        self._faces(base, r0, r1, n - 2)
        self.groups.append((name, base, len(self.verts)))

    # {
    #   "責務": {"mesh": "ためた房をメッシュオブジェクトにする"},
    #   "処理": ["メッシュと UV を作る", "法線をそろえる", "房ごとの頂点グループを付ける"],
    #   "引数": {"name": "名前", "material": "材質"},
    #   "戻り値": {"o": "オブジェクト"}
    # }
    def mesh(self, name, material):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        me.update()
        uv = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            p.use_smooth = True
            for li in p.loop_indices:
                # UV を設定してから法線をそろえる
                uv.data[li].uv = self.uvs[me.loops[li].vertex_index]
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material)
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        # 房ごとの頂点グループを付ける
        for gname, a, b in self.groups:
            o.vertex_groups.new(name="lock_" + gname).add(range(a, b), 1.0, "REPLACE")
        return o


# ===== 形の関数 =====
# {
#   "責務": {"prof": "房の幅の変化を表す関数を作る"},
#   "処理": ["根元・最大位置・先細りを持つ関数を返す"],
#   "引数": {"root": "根元の幅", "peak": "最大になる位置", "tip": "先細りの指数"},
#   "戻り値": {"f": "幅の関数"}
# }
def prof(root=0.45, peak=0.35, tip=1.4):
    """根元 root → peak で最大 → 先へ細る幅。"""
    # {
    #   "責務": {"f": "位置に対する幅の割合を返す"},
    #   "処理": ["peak まで正弦で広げ以降は指数で細める"],
    #   "引数": {"t": "根元からの割合"},
    #   "戻り値": {"width": "幅の割合"}
    # }
    def f(t):
        if t < peak:
            return root + (1 - root) * math.sin(t / peak * math.pi / 2)
        return max(0.0, 1 - ((t - peak) / (1 - peak)) ** tip)
    return f


# {
#   "責務": {"curled": "毛先を正面から見た面内で曲げる"},
#   "処理": ["start より先の区間を徐々に回して積み直す"],
#   "引数": {"ctrl": "通る点", "start": "曲げ始める位置", "angle": "曲げる角度 (度)"},
#   "戻り値": {"new": "曲げた点"}
# }
def curled(ctrl, start, angle):
    """毛先 (start より先) を正面から見た面内でゆるく曲げる。angle > 0 は +x の下向きを外上へ。"""
    n = len(ctrl)
    new = [ctrl[0]]
    # start より先の区間を、先ほど大きく回して積み直す
    for i in range(1, n):
        f = max(0.0, (i / (n - 1) - start) / (1 - start))
        R = Matrix.Rotation(math.radians(-angle) * f ** 1.3, 3, "Y")
        new.append(new[-1] + R @ (ctrl[i] - ctrl[i - 1]))
    return new


# ===== 組み立て役 =====
# ---------------------------------------------------------------- 組み立て
# {
#   "責務": {"Builder": "髪型の定義から頭の髪と長い髪を組み立てる"},
#   "フィールド": {"V": "vr_maid モジュール", "style": "髪型の定義", "len": "長さの倍率", "vol": "ボリュームの倍率", "spr": "広がりの倍率", "bang": "前髪の長さの倍率", "wk": "房の太さの倍率", "head": "頭の骨の位置", "H": "座標の原点", "center": "頭の中心", "face_bvh": "顔の肌の判定", "body_bvh": "体の判定", "z_top": "テクスチャ上端", "z_bot": "テクスチャ下端", "A": "頭に付く房", "B": "長く垂れる房"},
#   "処理": ["区分ごとに房を追加する", "頭皮の殻を足す", "材質を作る"]
# }
class Builder:
    # {
    #   "責務": {"__init__": "設定と当たり判定を準備する"},
    #   "処理": ["倍率を保持する", "判定木を作る", "房の入れ物を2つ作る"],
    #   "引数": {"V": "vr_maid モジュール", "head": "頭の骨の位置", "face": "顔", "body": "体", "style": "定義", "length": "長さの倍率", "volume": "ボリュームの倍率", "spread": "広がりの倍率", "bang": "前髪の倍率"},
    #   "戻り値": []
    # }
    def __init__(self, V, head, face, body, style, length=1.0, volume=1.0, spread=1.0, bang=1.0):
        # 倍率と頭の位置を保持し、顔と体の当たり判定を作る
        self.V, self.style = V, style
        self.len, self.vol, self.spr, self.bang = length, volume, spread, bang
        self.wk = math.sqrt(volume)              # 房の幅と厚みの倍率
        self.head = head
        self.H = Vector((0, head.y, head.z))
        self.center = self.P(0, 0, CZ)
        skin = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
        self.face_bvh = V.bvh_of(face, mats=skin)
        self.body_bvh = V.bvh_of(body)
        self.z_top, self.z_bot = head.z + 0.23, head.z - 0.68
        self.A = Locks(V, self.z_top, self.z_bot, 5)     # 頭に付く髪
        self.B = Locks(V, self.z_top, self.z_bot, 9)     # 長く垂れる髪 (別オブジェクト)

    # ===== 位置と向きの計算 =====
    # {
    #   "責務": {"P": "頭からの相対座標を世界座標にする"},
    #   "処理": ["原点に足す"],
    #   "引数": {"x": "左右の位置", "y": "前後の位置", "z": "高さ"},
    #   "戻り値": {"point": "座標"}
    # }
    def P(self, x, y, z):
        return self.H + Vector((x, y, z))

    # {
    #   "責務": {"stretch": "基準より下の高さを length 倍する"},
    #   "処理": ["z0 より下の差を伸ばす"],
    #   "引数": {"z": "高さ", "z0": "伸ばし始める高さ"},
    #   "戻り値": {"z": "調整後の高さ"}
    # }
    def stretch(self, z, z0):
        """z0 より下を length 倍する。"""
        return z0 + (z - z0) * self.len if z < z0 else z

    # ---- 頭の形
    # {
    #   "責務": {"dome_y": "頭の外形の前後位置を返す"},
    #   "処理": ["楕円体の式から求める"],
    #   "引数": {"x": "左右の位置", "z": "高さ", "side": "1 で前、-1 で後ろ", "pad": "浮き"},
    #   "戻り値": {"y": "前後の位置"}
    # }
    def dome_y(self, x, z, side=1, pad=0.0):
        q = 1 - (x / (RX + pad)) ** 2 - ((z - CZ) / (RZ + pad)) ** 2
        return side * ((RYF if side > 0 else RYB) + pad) * math.sqrt(max(q, 0.0))

    # ===== 顔や体を避ける点 =====
    # {
    #   "責務": {"front": "額の前を通る点を返す"},
    #   "処理": ["外形に浮きを足し、顔の面がより前なら合わせる"],
    #   "引数": {"x": "左右の位置", "z": "高さ", "lift": "浮き"},
    #   "戻り値": {"point": "座標"}
    # }
    def front(self, x, z, lift):
        """額の前: 顔の面と髪の外形の手前側を通る。"""
        y = self.dome_y(x, z, 1, 0.002) + lift
        hit = self.face_bvh.ray_cast(self.P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - self.head.y + 0.005 + lift)
        return self.P(x, y, z)

    # {
    #   "責務": {"on_dome": "方位角と仰角で頭の外形上の点を返す"},
    #   "処理": ["楕円体上の点を求め、額側は顔より前に出す"],
    #   "引数": {"az": "方位角 (度)。0 が前", "el": "仰角 (度)。90 が頭頂", "pad": "浮き"},
    #   "戻り値": {"p": "世界座標"}
    # }
    def on_dome(self, az, el, pad):
        """az: 0 = 前, 90 = +x, 180 = 後ろ。el: 90 = 頭頂。"""
        a, e = math.radians(az), math.radians(el)
        ry = RYF if math.cos(a) > 0 else RYB
        p = self.P((RX + pad) * math.cos(e) * math.sin(a), (ry + pad) * math.cos(e) * math.cos(a),
                   CZ + (RZ + pad) * math.sin(e))
        if math.cos(a) > 0:                                # 額の上は顔の面が外形より前に出る
            hit = self.face_bvh.ray_cast(Vector((p.x, self.head.y + 1, p.z)), Vector((0, -1, 0)))
            if hit[0] is not None:
                p.y = max(p.y, hit[0].y + 0.0035 + pad)
        return p

    # {
    #   "責務": {"radial": "頭の外向きの向きを返す"},
    #   "処理": ["中心からの差を半径の2乗で割って正規化する"],
    #   "引数": {"p": "髪の上の点", "t": "根元からの割合 (未使用)"},
    #   "戻り値": {"direction": "単位ベクトル"}
    # }
    def radial(self, p, t):
        d = p - self.center
        return Vector((d.x / RX ** 2, d.y / RYF ** 2, d.z / RZ ** 2)).normalized()

    # {
    #   "責務": {"facing": "外向きに正面を加えた向きを返す"},
    #   "処理": ["法線に前向きを足して正規化する"],
    #   "引数": {"p": "髪の上の点", "t": "根元からの割合 (未使用)"},
    #   "戻り値": {"direction": "単位ベクトル"}
    # }
    def facing(self, p, t):
        return (self.radial(p, t) + Vector((0, 0.8, 0))).normalized()

    # {
    #   "責務": {"clear_front": "胸や肩より手前に出した点を返す"},
    #   "処理": ["体に光線を当てて表面より手前にする"],
    #   "引数": {"x": "左右の位置", "y": "前後の位置", "z": "高さ", "gap": "隙間"},
    #   "戻り値": {"point": "座標"}
    # }
    def clear_front(self, x, y, z, gap=0.012):
        """胸や肩より手前へ出した点。"""
        hit = self.body_bvh.ray_cast(self.P(x, 1, z), Vector((0, -1, 0)))
        if hit[0] is not None:
            y = max(y, hit[0].y - self.head.y + gap)
        return self.P(x, y, z)

    # ===== 地肌の房 =====
    # ---- 地肌の流れ (1): つむじから放射
    # {
    #   "責務": {"crown": "つむじから放射する地肌の房を作る"},
    #   "処理": ["周囲の房と前頭部の房を追加する"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def crown(self):
        c = self.style.get("crown")
        if not c:
            return
        od = self.on_dome
        # 周囲の房。方位ごとに頭頂から生え際まで、少しねじりながら置く
        for i, (az, end) in enumerate(c["radial"]):
            tw = c["twist"] if az < 180 else -c["twist"]
            pad = 0.003 + 0.0025 * (i % 2)
            pts = [od(az - tw, 84, pad * 0.3), od(az - tw * 0.3, 58, pad), od(az + tw * 0.3, 30, pad + 0.001),
                   od(az + tw, (30 + end) / 2, pad), od(az + tw * 1.4, end, pad - 0.004)]
            self.A.add("crown%02d" % i, pts, c["w"], 0.008, self.radial, prof(0.3, 0.55, 2.2), 8, cup=0.25)
        for i, az in enumerate(c["top"]):                  # 前頭部 (前髪の根元を覆う)
            pts = [od(az * 0.3 + 6, 87, 0.002), od(az * 0.8, 66, 0.006), od(az, 46, 0.006),
                   od(az * 1.12, 31, 0.004)]
            self.A.add("top%d" % i, pts, c["w"] - 0.003, 0.007, self.radial, prof(0.35, 0.5, 2.4), 8,
                       cup=0.25)

    # ===== 結び目へ引き上げる房 =====
    # ---- 地肌の流れ (2): 生え際から結び目へ引き上げる
    # {
    #   "責務": {"pull": "生え際から結び目へ引き上げる房を作る"},
    #   "処理": ["生え際の各点から結び目へ球面をたどって房を追加する"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def pull(self):
        c = self.style.get("pull")
        if not c:
            return

        # {
        #   "責務": {"unit": "方位角と仰角を単位ベクトルにする"},
        #   "処理": ["角度から成分を計算する"],
        #   "引数": {"az": "方位角 (度)。0 が前", "el": "仰角 (度)。90 が頭頂"},
        #   "戻り値": {"direction": "単位ベクトル"}
        # }
        def unit(az, el):
            a, e = math.radians(az), math.radians(el)
            return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))

        tie = unit(180, c["tie"])
        # 生え際の点から結び目まで、球面をたどって5点を取る
        for i, (az, el) in enumerate(c["from"]):
            pts = []
            for k in range(5):
                d = unit(az, el).slerp(tie, k / 4)
                pts.append(self.on_dome(math.degrees(math.atan2(d.x, d.y)), math.degrees(math.asin(d.z)),
                                        0.003 + 0.0025 * (i % 2) + (0.002 if 0 < k < 4 else 0)))
            self.A.add("pull%02d" % i, pts, c["w"], 0.008, self.radial, prof(0.4, 0.45, 2.4), 8, cup=0.25)

    # ===== ボブの幕 =====
    # ---- 短い幕: 頭をぐるりと下り、毛先は内へ (ボブ)
    # {
    #   "責務": {"curtain": "毛先が内へ向かう短い幕を作る"},
    #   "処理": ["方位ごとに点を並べて房を追加する"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def curtain(self):
        c = self.style.get("curtain")
        if not c:
            return
        end = self.stretch(c["end"], 0.03)
        # 方位ごとに頭に沿って下り、毛先を内側へ入れる
        for i, az in enumerate(c["az"]):
            a = math.radians(az)
            pad = (0.006 + 0.004 * (i % 2)) * self.vol
            z1 = end + (i % 3) * 0.006
            r = lambda k, z: self.P(RX * k * math.sin(a), (RYF if math.cos(a) > 0 else RYB) * k * math.cos(a),
                                    z)
            k = 1 + 0.12 * (self.spr - 1) + 0.05 * (self.vol - 1)
            pts = [self.on_dome(az, 70, pad * 0.3), self.on_dome(az, 38, pad),
                   self.on_dome(az, 6, pad + 0.004),
                   r(1.14 * k, 0.085 + (z1 - 0.085) * 0.62), r(1.06 * k, 0.085 + (z1 - 0.085) * 0.90),
                   r(0.82 * k, z1)]
            self.A.add("curtain%02d" % i, pts, c["w"] * self.wk, 0.011 * self.wk, self.radial,
                       prof(0.35, 0.55, 2.6), 8, cup=0.3)

    # ===== 前髪と横の房 =====
    # ---- 前髪 (名前, 根元 x, [(x, z) ...], 幅, 浮き)
    # {
    #   "責務": {"bangs": "前髪の房を作る"},
    #   "処理": ["長さを調整し下限で止めて額の前に房を追加する"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def bangs(self):
        for name, rx, pts, w, lift in self.style.get("bangs", []):
            zs = [max(BANG_FLOOR, 0.188 - (0.188 - z) * self.bang) for _, z in pts]
            ctrl = [self.front(rx, 0.188, -0.008)]
            ctrl += [self.front(x, z, lift) for (x, _), z in zip(pts, zs)]
            self.A.add(name, ctrl, w * 1.22 if w > 0.01 else w, 0.008 if w > 0.01 else 0.003,
                       self.facing, prof(0.35, 0.5, 1.8))

    # ---- もみあげ・横 (通る点で直接決める房。右側を書いて左右に写す)
    # {
    #   "責務": {"strands": "もみあげと横の房を作る"},
    #   "処理": ["右側の定義を左右に写す", "clear の点は体の手前に出す"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def strands(self):
        # 右側の定義を左右に写して作る
        for st in self.style.get("strands", []):
            z0 = st.get("z0", -0.05)
            for s, k in ((1, "r"), (-1, "l")):
                ctrl = []
                for p in st["pts"]:
                    if p[0] == "clear":
                        ctrl.append(self.clear_front(s * p[1], p[2], self.stretch(p[3], z0),
                                                     st.get("gap", 0.012)))
                    else:
                        ctrl.append(self.P(s * p[0], p[1], self.stretch(p[2], z0)))
                if st.get("face") == "head":
                    out = self.facing
                else:
                    out = lambda p, t, s=s: Vector((s * 0.35, 1, 0.1))
                self.A.add(st["name"] + "_" + k, ctrl, st["w"] * self.wk, st["th"] * self.wk, out,
                           prof(*st["prof"]), 12)

    # ===== 束 =====
    # ---- 束 (芯の線のまわりに房を置く塊: ツインテール・ポニーテール)
    # {
    #   "責務": {"bundles": "束の定義ごとに房の塊を作る"},
    #   "処理": ["左右か中央に bundle を呼ぶ"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def bundles(self):
        for bd in self.style.get("bundles", []):
            for s, sk in (((1, "r"), (-1, "l")) if bd.get("mirror", True) else ((1, "c"),)):
                self.bundle(bd, s, sk)

    # 束の中の1点: 芯の位置に、太さ・寄せ・波・外はねを足す
    # {
    #   "責務": {"bundle_point": "束の房が通る1点を求める"},
    #   "処理": ["芯の位置と断面の向きを求める", "寄せ・波・外はねを足す"],
    #   "引数": {"bd": "束の定義", "lk": "房の設定", "s": "左右の符号", "path": "芯の曲線", "ts": "太さの位置", "rs": "太さ", "t": "根元からの割合"},
    #   "戻り値": {"point": "座標"}
    # }
    def bundle_point(self, bd, lk, s, path, ts, rs, t):
        ang, rad, length = lk["ang"], lk["rad"], lk["len"]
        tg = lk.get("to")                      # 毛先が寄る先 (角度, 半径): まとまった大束にする
        np_ = len(path) - 1
        k = min(int(t * np_), np_ - 1)
        c = path[k].lerp(path[k + 1], t * np_ - k)
        T = (path[k + 1] - path[k]).normalized()
        e1 = T.cross(Vector((0, 1, 0))).normalized()     # ほぼ横
        e2 = T.cross(e1).normalized()                    # ほぼ前後
        R = float(np.interp(t, ts, rs)) * self.vol
        u, v = math.cos(ang) * rad, math.sin(ang) * rad
        if tg:
            f = smooth((t / length - 0.45) / 0.5) * bd.get("gather", 0.7)
            u += (math.cos(tg[0]) * tg[1] - u) * f
            v += (math.sin(tg[0]) * tg[1] - v) * f
        wave = math.sin(t * 2 * math.pi * bd.get("cycles", 1.6) + lk["ph"]) * lk["amp"] * min(1.0, t * 2.2)
        end = max(0.0, (t - (length - 0.2)) / 0.2)
        p = c + e1 * (u * R + wave) + e2 * (v * R * 0.6 + wave * 0.35)
        p.x += s * lk.get("flare", 0.0) * end ** 2                       # 毛先の外はね
        p.z += abs(lk.get("flare", 0.0)) * 0.55 * end ** 2
        return p

    # ===== 束を作る =====
    # {
    #   "責務": {"bundle": "束を1つ作る"},
    #   "処理": ["芯の曲線を作る", "房ごとに点を求め必要なら曲げて追加する"],
    #   "引数": {"bd": "束の定義", "s": "左右の符号", "sk": "左右の文字"},
    #   "戻り値": []
    # }
    def bundle(self, bd, s, sk):
        x0, _, z0 = bd["spine"][0]
        spine = [self.P(s * (x0 + (x - x0) * self.spr), y, self.stretch(z, z0)) for x, y, z in bd["spine"]]
        # path: 芯の曲線、ts/rs: 位置ごとの太さ
        path = self.V.bez(spine, 24)
        ts, rs = zip(*bd["radius"])
        N = bd.get("points", 13)
        # 房ごとに点を求め、指定があれば毛先を曲げて追加する
        for lk in bd["locks"](s, sk):
            ang, length = lk["ang"], lk["len"]
            ctrl = [self.bundle_point(bd, lk, s, path, ts, rs, length * i / (N - 1)) for i in range(N)]
            if lk.get("curl"):
                ctrl = curled(ctrl, bd.get("curl_from", 0.72), lk["curl"] * s)

            # {
            #   "責務": {"out": "束の房の表の向きを返す"},
            #   "処理": ["束の中の角度から決める"],
            #   "引数": {"p": "点 (未使用)", "t": "割合 (未使用)", "ang": "束の中の角度", "s": "左右の符号"},
            #   "戻り値": {"direction": "向き"}
            # }
            def out(p, t, ang=ang, s=s):
                return Vector((s * math.cos(ang) * 0.5 + s * bd.get("side", 0.15), bd.get("front", 0.8),
                               0.15))

            w = lk["w"] * self.wk
            self.B.add(lk["name"], ctrl, w, max(0.0035, w * 0.28), out, prof(0.22, 0.42, bd.get("tip", 1.5)),
                       lk.get("samples", 5), cup=0.28)

    # ===== 背中の幕 =====
    # ---- 背中を流れる幕
    # {
    #   "責務": {"sheets": "背中を流れる幕の房を作る"},
    #   "処理": ["横に房を並べる", "服の外を通る点を作る", "毛先をはねさせ大束ごとに曲げる"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def sheets(self):
        zs = [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45]        # 服とスカートの外を通す奥行き
        ys = [-0.27, -0.29, -0.25, -0.16, -0.13, -0.125, -0.085]
        head = self.head
        for sh in self.style.get("sheets", []):
            rnd = random.Random(sh["seed"])
            n = sh["n"]
            for i in range(n):
                # u: 横位置 (-1〜1)、g: 3つの組
                u = i / (n - 1) * 2 - 1
                g = i % 3
                x0 = u * sh["half"]
                zend = sh["end"] - 0.07 * (g == 0) + 0.06 * (g == 2) + rnd.uniform(-0.03,
                        0.03) * sh.get("ragged", 1.0)
                zend = self.stretch(zend, 0.02)
                ph = g * 0.8 + u * 1.3
                ctrl = [self.P(x0 * 0.4, self.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
                        self.P(x0, self.dome_y(x0, 0.085, -1, 0.006), 0.085)]
                # 下へ行くほど広げて波打たせ、服の外を通る奥行きにする
                for k in range(1, 9):
                    t = k / 8
                    z = 0.02 + (zend - 0.02) * t
                    x = x0 * (1 + sh["spread"] * self.spr * t) \
                        + sh["amp"] * math.sin(t * 2 * math.pi * 1.7 + ph) * min(1, t * 1.8)
                    wz = head.z + z
                    y = float(np.interp(wz, zs, ys)) if wz < 1.45 else -0.11
                    y += -0.012 * g * self.vol + 0.012 * math.sin(t * 9 + ph) * t * sh.get("ripple", 1.0) \
                        + 0.035 * u * u * t
                    ctrl.append(Vector((x, min(y, head.y - 0.075), wz)))
                ctrl[-1].x += math.copysign(0.03 + 0.02 * (g == 1),
                                            u if u else 1) * (1 if g != 2 else -0.6) * sh["flick"]
                ctrl[-1].z += 0.02 * (g == 1) * min(1.0, sh["flick"])
                if sh.get("curl"):                                # 大束 (隣り合う房) ごとに同じ向きへ
                    big = min(int((u + 1) / 2 * len(sh["curl"])), len(sh["curl"]) - 1)
                    ctrl = curled(ctrl, sh.get("curl_from", 0.72), sh["curl"][big])
                w = rnd.uniform(*sh["w"]) * (sh["thin"] if g == 2 else 1) * self.wk
                self.B.add("%s%02d" % (sh["name"], i), ctrl, w, 0.011 * self.wk,
                           lambda p, t: Vector((p.x * 2, -1, 0.15)), prof(*sh.get("prof", (0.5, 0.45, 1.6))),
                           6, cup=0.3)

    # ===== 地肌の殻 =====
    # ---- 頭皮の殻 (房の隙間を埋める)
    # {
    #   "責務": {"cap": "房の隙間を埋める頭皮の殻を作る"},
    #   "処理": ["格子点を頭の外形に置く", "面を張って足す"],
    #   "引数": {},
    #   "戻り値": []
    # }
    def cap(self):
        A = self.A
        # nu: 周方向、nv: 縦方向の分割数
        nu, nv = 48, 24
        cv, cf, cu = [], [], []
        # 周方向と縦方向の格子点を頭の少し内側に置く
        for j in range(nv + 1):
            for i in range(nu):
                az = 360 * i / nu
                fr = max(0.0, math.cos(math.radians(az)))
                low = -30 + 62 * min(1.0, fr * 1.7) ** 0.8          # 前は生え際、後ろはうなじまで
                el = 89 - (89 - low) * j / nv
                p = self.on_dome(az, el, -0.001)
                cv.append(p)
                cu.append(A.uv_at(p, 2, 0.83 * math.sin(math.radians(az) * 9)))
        # 隣り合う点を四角の面でつなぎ、最後に房の入れ物へ足す
        for j in range(nv):
            for i in range(nu):
                a, b = j * nu + i, j * nu + (i + 1) % nu
                cf.append((a, a + nu, b + nu, b))
        cf.append(tuple(range(nu)))
        base = len(A.verts)
        A.verts += cv
        A.uvs += cu
        A.faces += [tuple(base + i for i in f) for f in cf]
        A.groups.append(("cap", base, len(A.verts)))

    # ===== 全体を作る順番 =====
    # {
    #   "責務": {"build": "全区分の房を作る"},
    #   "処理": ["地肌・幕・前髪・横・束・背中・殻の順に作る"],
    #   "引数": {},
    #   "戻り値": {"A": "頭に付く房", "B": "長く垂れる房"}
    # }
    def build(self):
        self.crown()
        self.pull()
        self.curtain()
        self.bangs()
        self.strands()
        self.bundles()
        self.sheets()
        self.cap()
        return self.A, self.B

    # ===== 材質 =====
    # {
    #   "責務": {"materials": "頭の髪と長い髪の材質を作る"},
    #   "処理": ["テクスチャを塗り影の違う2材質を作る"],
    #   "引数": {"prefix": "名前の接頭辞", "seed": "乱数の種"},
    #   "戻り値": {"head": "頭の髪の材質", "back": "長い髪の材質"}
    # }
    def materials(self, prefix="", seed=4):
        """頭の髪と長い髪の材質。"""
        pal = self.style["palette"]
        ring_v = (self.z_top - (self.head.z + 0.153)) / (self.z_top - self.z_bot)
        img = paint(self.V, prefix + "hair_tex", seed, ring_v, pal)
        head = self.V.toon(prefix + "hair", img, shadow=pal["shadow"], rim=0.22, lit_range=(-0.1, 0.35))
        back = self.V.toon(prefix + "back_hair", img, shadow=pal["shadow_back"], rim=0.3,
                           lit_range=(0.0, 0.45))
        return head, back
