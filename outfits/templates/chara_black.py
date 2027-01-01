# 黒のフリルドレス一式 (タイツ・身頃・襟・胸飾り・コルセット・スカート・袖) を作る衣装テンプレート。
# 寸法は基準の素体 (Victoria_Rubin) の座標で書き、着る体の採寸値に合わせて移す。体のメッシュは変えない。
"""黒のフリルドレスとコルセット。"""
#
# 【このファイルの地図】黒のフリルドレスとコルセット
#   呼び口は一番下の build。呼ぶ順は次のとおり。
#     1. _warp_maker (中で _girth) … 基準の素体の座標と、着る体の座標を移し合う関数
#     2. mats                      … 材質
#     3. _design_body              … 基準の座標に直した作業用の体
#     4. dress                     … タイツ tights → 身頃 bodice → 胸元 chest_details → 襟 collar
#                                    → ブローチ brooch → コルセット corset → スカート skirts
#     5. sleeves                   … 袖 (片腕は add_sleeve)
#     6. _collect                  … 着る体の形へ移して衣装に入れる
#   部品は、材質と布地 → メッシュの道具 → タイツ → 身頃と胸元 → 襟 → 腰 (コルセット) → スカート → 袖
#   → 体への合わせ込み、の順に並ぶ。
import math
import bpy
import bmesh
import numpy as np
import outfit_templates as T
from mathutils import Vector

V = None                                          # build で f.V (vr_maid) を入れる
NAME = "黒のフリルドレスとコルセット"
ORDER = 7                                        # 一覧に並べる順

# 形を決めた基準の素体 (Victoria_Rubin) の採寸値。各部の寸法はこの体の座標で書いてあり、
# build で着る体の採寸値との差だけ伸び縮みさせる
REF_ZS = (0.000000, 0.143664, 0.584672, 0.970424, 1.062655,
          1.176643, 1.306086, 1.378482, 1.420701, 1.720701)           # 足元・足首・膝・股・腰・胸・上胸・肩・首・頭頂の高さ
REF_ARM_X = (0.000000, 0.109158, 0.328166, 0.541740, 0.641740)        # 中心・肩・肘・手首・指先の左右位置
REF_ARM_Y = (-0.003847, -0.003847, -0.002010, 0.015620, 0.015620)        # 同じ点の腕の軸の前後位置
REF_ARM_Z = (1.378482, 1.378482, 1.368283, 1.367818, 1.367818)        # 同じ点の腕の軸の高さ
REF_CY = 0.012462                                    # 胴の前後の中心
REF_GIRTH_Z = (0.97, 1.063, 1.177, 1.306, 1.40)  # 胴の太さを測る高さ (股・腰・胸下・胸・首)
REF_WIDTH = (0.316189, 0.232253, 0.164400, 0.222547, 0.301906)          # 上の高さごとの胴の左右幅
REF_DEPTH = (0.175658, 0.160694, 0.130236, 0.163068, 0.081290)          # 上の高さごとの胴の前後幅
REF_ARM_R = 0.027827                                  # 腕の平均の半径
# 部品名の先頭と衣装の部位。スカート調整・部位の色替え・覆いの判定に使う (長い名前を先に置く)
PARTS = (("skirt_gem", "decor"), ("skirt_bow", "decor"), ("back_bow", "decor"), ("chain", "decor"),
         ("skirt_ruffle", "hem"), ("skirt", "skirt"), ("peplum_lace", "hem"), ("peplum_piping", "hem"),
         ("peplum_btn", "hem"), ("peplum", "skirt"), ("ruffle", "hem"), ("hem_lace", "hem"), ("mid_", "hem"),
         ("front_lace", "hem"), ("bodice", "body"), ("corset", "hip"), ("sleeve", "sleeve"), ("tights", "socks"))
HEM = 0.40                       # スカートの裾 (膝 0.585 より下)
UP = Vector((0, 0, 1))


# ===== 材質とレースの柄 =====

# ---------------------------------------------------------------- 材質と布地
# {
#   "責務": {"cloth": "布向けの既定値で材質を作る"},
#   "処理": ["影色などの既定値を補って材質関数を呼ぶ"],
#   "引数": {"key": "材質名", "rgb": "色", "kw": "材質関数への追加指定"},
#   "戻り値": {"material": "材質"}
# }
def cloth(key, rgb, **kw):
    # 影の色、明暗の範囲、縁の光の既定値。呼ぶ側の指定があればそちらを使う
    kw.setdefault("shadow", (0.46, 0.40, 0.58))
    kw.setdefault("lit_range", (-0.35, 0.85))
    kw.setdefault("rim", 0.10)
    return V.mat(key, rgb, **kw)


# {
#   "責務": {"mats": "衣装で使う材質一式を作る"},
#   "処理": ["布・金属・宝石の材質を作る"],
#   "引数": {},
#   "戻り値": {"materials": "名前から材質への辞書"}
# }
def mats():
    return dict(
        dress=cloth("k_dress", (50, 42, 60), lit_range=(-0.15, 0.65)),
        skirt2=cloth("k_skirt2", (60, 50, 74), lit_range=(-0.15, 0.65)),
        satin=cloth("k_satin", (36, 30, 46), gloss=0.22, rim=0.25),
        velvet=cloth("k_velvet", (30, 25, 38), rim=0.22),
        piping=cloth("k_piping", (104, 92, 122), gloss=0.3),
        ribbon=cloth("k_ribbon", (34, 28, 42), gloss=0.25, rim=0.3),
        silver=V.mat("k_silver", (196, 196, 214), shadow=(0.45, 0.45, 0.62), lit_range=(0.0, 0.5), gloss=1.0, rim=0.6),
        gem=V.mat("k_gem", (112, 52, 190), shadow=(0.35, 0.25, 0.60), lit_range=(0.1, 0.6), gloss=1.0, rim=0.7),
        gem_hi=V.mat("k_gem_hi", (222, 190, 255), shadow=(0.8, 0.7, 0.9), gloss=1.0),
        stripe=cloth("k_stripe", (150, 140, 170)),
    )


# {
#   "責務": {"lace_edge_mask": "波形の縁を持つレースの模様を作る"},
#   "処理": ["網目と帯と花を重ねる", "波形で切り抜き縁の輪を足す"],
#   "引数": {"net": "網目のマスク", "ring": "輪のマスクか点列を返す関数", "flower": "花のマスクを返す関数", "u": "画素の u", "v": "画素の v"},
#   "戻り値": {"a": "模様のマスク"}
# }
def lace_edge_mask(net, ring, flower, u, v):
    # 下の帯は網目と横線
    a = net & (v < 0.72)
    a |= (v < 0.10) | (np.abs(v - 0.17) < 0.018)
    # 花を 2 段に置く
    a |= flower(0.25, 0.46, 30) | flower(0.75, 0.46, 30)
    a |= flower(0.0, 0.62, 17) | flower(0.5, 0.62, 17)
    # 波形の縁より下は抜き、縁の線と小さい輪を足す
    scal = 0.74 + 0.22 * np.abs(np.sin(u * math.pi * 4)) ** 0.6
    a &= v < scal
    a |= (np.abs(v - scal + 0.03) < 0.035)
    for k in range(4):
        a |= ring((k + 0.5) / 4, 0.77, 9, 2.6)
    return a


# {
#   "責務": {"lace_field_mask": "総レースの地の模様を作る"},
#   "処理": ["花を格子状に重ねる"],
#   "引数": {"a": "模様のマスク", "flower": "花のマスクを返す関数"},
#   "戻り値": {"a": "模様のマスク"}
# }
def lace_field_mask(a, flower):
    # 繰り返しの位置に大きい花を置く
    for cx, cy in ((0.0, 0.0), (0.5, 0.0), (0.0, 1.0), (0.5, 1.0), (0.25, 0.5), (0.75, 0.5)):
        a |= flower(cx, cy, 30)
    return a


# {
#   "責務": {"lace_texture": "透過のあるレース柄の画像を描く"},
#   "処理": ["網目を作る", "縁ありか総レースの模様を作る", "色とアルファを合わせる"],
#   "引数": {"name": "画像名", "rgb": "色 (0〜255)", "edge": "波形の縁を持つか"},
#   "戻り値": {"img": "画像"}
# }
def lace_texture(name, rgb, edge=True):
    """レースの柄。横は繰り返し。v: 上 = 縫い付け側, 下 = 波形の縁 (edge=False は総レース地)。"""
    W, H = 256, 160
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = xx / W, yy / H
# 横 u と縦 v を 0〜1 の表にする

    # {
    #   "責務": {"ring": "輪の模様のマスクを作る"},
    #   "処理": ["横を繰り返しとして中心からの距離を測る"],
    #   "引数": {"cx": "中心の u", "cy": "中心の v", "r": "半径 (画素)", "w": "線の半幅 (画素)"},
    #   "戻り値": {"mask": "真偽の配列"}
    # }
    def ring(cx, cy, r, w):
        # 横は繰り返すので、端をまたいだ近い方の距離を使う
        dx = np.minimum(np.abs(u - cx), 1 - np.abs(u - cx))
        d = np.hypot(dx * W, (v - cy) * H)
        return np.abs(d - r) < w

    # {
    #   "責務": {"flower": "花の模様のマスクを作る"},
    #   "処理": ["中央の輪と周りの花弁の輪を重ねる"],
    #   "引数": {"cx": "中心の u", "cy": "中心の v", "r": "半径 (画素)", "n": "花弁の数"},
    #   "戻り値": {"mask": "真偽の配列"}
    # }
    def flower(cx, cy, r, n=6):
        # 中心の輪と、周りの n 個の輪で花にする
        m = ring(cx, cy, r * 0.28, 2.6)
        for k in range(n):
            a = 2 * math.pi * k / n
            m |= ring((cx + math.cos(a) * r * 0.66 / W) % 1.0, cy + math.sin(a) * r * 0.66 / H, r * 0.34, 2.4)
        return m

    # 斜め格子の網目
    net = (np.abs(((xx + yy) % 20) - 10) < 1.4) | (np.abs(((xx - yy) % 20) - 10) < 1.4)
    # 縁のあるレースか、総レース地かを選ぶ
    if edge:
        a = lace_edge_mask(net, ring, flower, u, v)
    else:
        a = net
        a = lace_field_mask(a, flower)
    # 色は一色、模様は透明度で表す
    img = np.zeros((H, W, 4), np.float32)
    img[..., :3] = np.array(rgb, np.float32) / 255
    img[..., 3] = a
    return V.new_img(name, img)


# ===== メッシュを作る道具 =====

# {
#   "責務": {"uv_mesh": "UV・骨の重み・輪郭線を指定できるメッシュを作る"},
#   "処理": ["メッシュを作る", "UV を割り当てる", "重みと輪郭線を付ける"],
#   "引数": {"name": "名前", "verts": "頂点", "faces": "面", "uvs": "頂点ごとの UV", "m": "材質", "arm": "アーマチュア", "weights": "頂点ごとの重み", "line": "輪郭線の太さ"},
#   "戻り値": {"o": "作成したオブジェクト"}
# }
def uv_mesh(name, verts, faces, uvs, m, arm=None, weights=None, line=0.0):
    # メッシュを作り、指定があれば UV、重み、輪郭線を付ける
    o = V.mesh_obj(name, verts, faces, m, line=0)
    me = o.data
    if uvs is not None:
        lay = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            for li in p.loop_indices:
                lay.data[li].uv = uvs[me.loops[li].vertex_index]
    if weights:
        bind(o, arm, weights)
    if line:
        V.add_outline(o, line)
    return o


# {
#   "責務": {"bind": "頂点の重みを設定してアーマチュアに結ぶ"},
#   "処理": ["頂点グループに重みを入れる", "モディファイアを先頭に置く"],
#   "引数": {"o": "対象オブジェクト", "arm": "アーマチュア", "weights": "頂点ごとの {骨名: 重み}"},
#   "戻り値": []
# }
def bind(o, arm, weights):
    """weights: 頂点ごとの {骨名: 重み}。"""
    # 骨ごとの頂点グループに重みを入れる
    for i, w in enumerate(weights):
        for b, x in w.items():
            if x > 1e-4:
                g = o.vertex_groups.get(b) or o.vertex_groups.new(name=b)
                g.add([i], x, "REPLACE")
    # アーマチュアを親にして、変形の一番先にする
    o.parent = arm
    o.modifiers.new("arm", "ARMATURE").object = arm
    o.modifiers.move(len(o.modifiers) - 1, 0)


# {
#   "責務": {"lace": "経路に沿って垂れるレース飾りを作る"},
#   "処理": ["経路と向きを再標本化する", "ひだを付けた帯を張る", "骨に結ぶ"],
#   "引数": {"name": "名前", "path": "付け根の経路", "outdirs": "垂れる向きの列", "normals": "ひだを振る向きの列", "width": "幅", "m": "材質", "arm": "アーマチュア", "group": "全頂点を追従させる骨", "loop": "経路を輪にするか", "gather": "ひだの深さ", "repeat": "ひだ1周期の長さ", "step": "分割の間隔", "weights": "頂点座標から重みを返す関数"},
#   "戻り値": {"o": "作成したオブジェクト"}
# }
def lace(name, path, outdirs, normals, width, m, arm=None, group=None, loop=False, gather=0.006, repeat=0.045,
         step=0.0035, weights=None):
    """path から outdirs へ垂れるレース飾り。gather: ひだの深さ。"""
    # 経路の長さから、柄の繰り返し回数と分割数を決める
    total = sum((b - a).length for a, b in zip(path, path[1:] + ([path[0]] if loop else [])))
    reps = max(1, round(total / repeat))
    n = max(int(total / step), reps * 8) + (0 if loop else 1)
    # 経路と向きを同じ点数にそろえる
    P = V.resample(path, n, loop)
    O, N = V.resample(outdirs, n, loop), V.resample(normals, n, loop)
    nv = 5
    cols = n + (1 if loop else 0)
    verts, uvs, wt = [], [], []
    # 列ごとに、付け根から先へ 5 点。先ほどひだの波が大きい
    for i in range(cols):
        s = i / (cols - 1)
        k = i % n
        ph = s * reps * 2 * math.pi
        o, nn = O[k].normalized(), N[k].normalized()
        for j in range(nv):
            t = j / (nv - 1)
            verts.append(P[k] + o * (width * t) + nn * (math.sin(ph) * gather * t + 0.0008))
            uvs.append((s * reps, 1 - t * 0.998 - 0.001))
    # 面を張り、group か weights で骨に結ぶ
    faces = V.grid_faces(cols, nv)
    o = uv_mesh(name, verts, faces, uvs, m)
    if group:
        bind(o, arm, [{group: 1.0}] * len(verts))
    elif weights:
        bind(o, arm, [weights(p) for p in verts])
    return o


# {
#   "責務": {"ball": "球または平たい球を作る"},
#   "処理": ["法線を軸にした緯度経度で頂点を置く"],
#   "引数": {"name": "名前", "c": "中心", "r": "半径", "m": "材質", "sq": "厚みの比", "normal": "軸の向き", "group": "追従させる骨", "arm": "アーマチュア", "line": "輪郭線の太さ"},
#   "戻り値": {"o": "作成したオブジェクト"}
# }
def ball(name, c, r, m, sq=1.0, normal=Vector((0, 1, 0)), group=None, arm=None, line=0.0005):
    # 面の向きに合わせた軸
    rx, up, n = V.frame_of(normal)
    nu, nv = 12, 7
    verts = []
    # 緯度 7 段、経度 12 分割の点
    for j in range(nv):
        a = -math.pi / 2 + math.pi * j / (nv - 1)
        for i in range(nu):
            b = 2 * math.pi * i / nu
            verts.append(c + rx * (r * math.cos(a) * math.cos(b)) + up * (r * math.cos(a) * math.sin(b))
                         + n * (r * sq * math.sin(a)))
    faces = [(j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i)
             for j in range(nv - 1) for i in range(nu)]
    return V.mesh_obj(name, verts, faces, m, line=line, group=group, arm=arm)


# {
#   "責務": {"gem": "台座付きの楕円の宝石を作る"},
#   "処理": ["面取りした宝石を作る", "銀の枠と粒と光点を足す"],
#   "引数": {"name": "名前", "c": "中心", "normal": "正面の向き", "w": "横の大きさ", "h": "縦の大きさ", "M": "材質の辞書", "group": "追従させる骨", "arm": "アーマチュア"},
#   "戻り値": []
# }
def gem(name, c, normal, w, h, M, group=None, arm=None):
    """銀の台座にはめた楕円の面取り宝石と周りの粒。"""
    rx, up, n = V.frame_of(normal)

    # {
    #   "責務": {"at": "宝石の面内の点を返す"},
    #   "処理": ["角度と半径比と高さから座標を作る"],
    #   "引数": {"a": "角度", "k": "半径の比", "d": "面からの高さ"},
    #   "戻り値": {"point": "座標"}
    # }
    def at(a, k, d):
        return c + rx * (math.cos(a) * w * k) + up * (math.sin(a) * h * k) + n * d

    # 外周、内側の段、中央の頂点
    N = 10
    verts = [at(2 * math.pi * i / N, 1.0, 0.001) for i in range(N)]
    verts += [at(2 * math.pi * (i + 0.5) / N, 0.58, 0.0075) for i in range(N)]
    verts.append(c + n * 0.009)
    faces = []
    for i in range(N):
        j = (i + 1) % N
        faces += [(i, j, N + i), (j, N + j, N + i), (N + i, N + j, 2 * N)]
    # 宝石の面、銀の縁、周りの 8 粒、光の点
    V.mesh_obj(name, verts, faces, M["gem"], smooth=False, line=0, group=group, arm=arm)
    V.tube(name + "_bezel", [at(2 * math.pi * i / 32, 1.12, 0.002) for i in range(33)], 0.0024, M["silver"],
           seg=8, group=group, arm=arm, line=0.0005, cap=False)
    for i in range(8):
        a = 2 * math.pi * (i + 0.5) / 8
        ball(name + "_bead", at(a, 1.42, 0.002), 0.0028, M["silver"], group=group, arm=arm)
    ball(name + "_spark", at(2.2, 0.42, 0.0095), 0.0022, M["gem_hi"], group=group, arm=arm, line=0)


# ===== タイツ =====

# {
#   "責務": {"skin_index": "体の肌の材質番号を返す"},
#   "処理": ["材質名から探す"],
#   "引数": {"body": "体のオブジェクト"},
#   "戻り値": {"index": "材質番号"}
# }
def skin_index(body):
    return next(i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name)


# {
#   "責務": {"tights": "脚の肌を少し浮かせた黒タイツを作る"},
#   "処理": ["体を複製して脚の肌だけ残す", "法線方向に膨らませて材質と輪郭線を付ける"],
#   "引数": {"arm": "アーマチュア", "body": "体", "m": "タイツの材質"},
#   "戻り値": []
# }
def tights(arm, body, m):
    """薄い黒タイツ: 脚の肌を少し浮かせた面。"""
    # 体を複製して、肌の面のうち高さ 0.80 以下だけ残す
    o = body.copy()
    o.data = body.data.copy()
    o.name = "tights"
    bpy.context.scene.collection.objects.link(o)
    si = skin_index(body)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index != si
                                                or f.calc_center_median().z > 0.80])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.normal_update()
    # 少し膨らませる
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * 0.0009
    bm.to_mesh(o.data)
    bm.free()
    # 材質をタイツに替える
    o.data.materials.clear()
    o.data.materials.append(m)
    for p in o.data.polygons:
        p.material_index = 0
    V.add_outline(o, 0.0006)


# ===== 身頃 =====

# ---------------------------------------------------------------- 身頃
# {
#   "責務": {"cut_bodice_region": "肌の面を身頃の範囲に切り抜く"},
#   "処理": ["境目の平面で面を割る", "範囲外の面と頂点を消す"],
#   "引数": {"bm": "身頃の bmesh"},
#   "戻り値": []
# }
def cut_bodice_region(bm):
    # {
    #   "責務": {"cut": "平面で面を分割する"},
    #   "処理": ["bisect を実行する"],
    #   "引数": {"co": "平面上の点", "no": "平面の法線"},
    #   "戻り値": []
    # }
    def cut(co, no):
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)

    # 高さと左右の境目に切れ目を入れる
    cut((0, 0, 1.04), (0, 0, 1))
    cut((0, 0, 1.432), (0, 0, 1))
    cut((0.128, 0, 0), (1, 0, 0))
    cut((-0.128, 0, 0), (1, 0, 0))

    # {
    #   "責務": {"outside": "面が身頃の範囲外か調べる"},
    #   "処理": ["高さ・横幅・首まわりを判定する"],
    #   "引数": {"f": "bmesh の面"},
    #   "戻り値": {"outside": "範囲外なら真"}
    # }
    def outside(f):
        c = f.calc_center_median()
        neck = math.hypot(c.x, c.y + 0.012) < 0.040 and c.z > 1.372
        return not 1.04 < c.z < 1.432 or abs(c.x) > 0.128 or neck

    # 首の周りと範囲外の面を消し、離れた頂点をまとめる
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if outside(f)])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)


# {
#   "責務": {"smooth_bodice": "身頃を肌から浮かせながらならす"},
#   "処理": ["縁以外を平滑化する", "肌に近づきすぎた点を押し出す"],
#   "引数": {"bm": "身頃の bmesh", "skin": "肌の探索木"},
#   "戻り値": []
# }
def smooth_bodice(bm, skin):
    bm.normal_update()
    # いったん 10mm 浮かせる
    for v in bm.verts:
        v.co += v.normal * 0.010
    inner = [v for v in bm.verts if not v.is_boundary]
    # ならすと沈むので、そのたびに肌から離し直す
    for it in range(14):
        bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        for v in inner:   # 肌から 10mm 以内には入れない
            p, n, _, _ = skin.find_nearest(v.co)
            if p is not None:
                d = (v.co - p).dot(n)
                if d < 0.010:
                    v.co += n * (0.010 - d)
    bm.normal_update()


# {
#   "責務": {"wrinkle_bodice": "身頃に布のしわを入れる"},
#   "処理": ["胸下・脇・胸の波を法線方向に足す"],
#   "引数": {"bm": "身頃の bmesh"},
#   "戻り値": []
# }
def wrinkle_bodice(bm):
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        # 高さ z と胴の回りの角度 th で、しわの波を足す
        x, y, z = v.co
        th = math.atan2(x, y)
        g = lambda m, w: math.exp(-((z - m) / w) ** 2)
        fold = 0.0022 * math.sin(th * 17 + z * 40) * g(1.175, 0.035)            # 胸下の寄せひだ
        fold += 0.0016 * math.sin(z * 260 + th * 3) * g(1.19, 0.02) * min(1, abs(th))  # 脇の横じわ
        fold += 0.0014 * math.sin((z + abs(x) * 0.8) * 190) * g(1.33, 0.03) * min(1, abs(x) / 0.06)
        v.co += n * max(fold, -0.002)


# {
#   "責務": {"bodice": "胴の肌を元に身頃を作る"},
#   "処理": ["肌を複製して切り抜く", "浮かせてならす", "しわを入れる", "材質と輪郭線を付ける"],
#   "引数": {"arm": "アーマチュア", "body": "体", "M": "材質の辞書"},
#   "戻り値": {"o": "身頃"}
# }
def bodice(arm, body, M):
    """胴の肌を写し、ならして浮かせた身頃。ウエストと胸下に布のしわを入れる。"""
    si = skin_index(body)
    # 体の肌の当たり判定と、体の複製
    skin = V.bvh_of(body, pred=lambda c: abs(c.x) < 0.3 and c.z > 0.9, mats={si})
    o = body.copy()
    o.data = body.data.copy()
    o.name = "bodice"
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    # 肌以外の面を消してから、範囲の切り抜き → 細分化 → ならし → しわ
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index != si])

    cut_bodice_region(bm)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
    smooth_bodice(bm, skin)
    wrinkle_bodice(bm)
    bm.to_mesh(o.data)
    bm.free()
    # 服の材質に替えて輪郭線を付ける
    o.data.materials.clear()
    o.data.materials.append(M["dress"])
    for p in o.data.polygons:
        p.material_index = 0
        p.use_smooth = True
    V.add_outline(o, 0.001)
    return o


# ===== 身頃の表面を測る道具 =====

# {
#   "責務": {"Torso": "身頃の表面上の点を求める"},
#   "フィールド": {"bvh": "身頃の探索木"},
#   "処理": ["前面や周方向から光線を当てる"]
# }
class Torso:
    # {
    #   "責務": {"__init__": "身頃の探索木を作る"},
    #   "処理": ["共通関数で BVH を作る"],
    #   "引数": {"obj": "身頃のオブジェクト"},
    #   "戻り値": []
    # }
    def __init__(self, obj):
        self.bvh = V.bvh_of(obj)

    # {
    #   "責務": {"front": "前面上の点を返す"},
    #   "処理": ["前から光線を当てる", "外れたら最も近い点を使う"],
    #   "引数": {"x": "左右の座標", "z": "高さ", "off": "前へ浮かせる量"},
    #   "戻り値": {"point": "座標"}
    # }
    def front(self, x, z, off=0.003):
        # 前から光線を当て、外れたら一番近い面を使う
        h = self.bvh.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
        if h[0] is None:
            h = self.bvh.find_nearest(Vector((x, 0.12, z)))
        return h[0] + Vector((0, off, 0))

    # {
    #   "責務": {"radial": "指定の向きの表面の点を返す"},
    #   "処理": ["外側から中心へ光線を当てる", "外れたら既定の半径にする"],
    #   "引数": {"z": "高さ", "th": "向きの角度 (0=前)", "off": "浮かせる量"},
    #   "戻り値": {"point": "座標"}
    # }
    def radial(self, z, th, off=0.0):
        # 角度 th の外から胴の軸へ当てる
        d = Vector((math.sin(th), math.cos(th), 0))
        h = self.bvh.ray_cast(Vector((0, 0, z)) + d * 0.5, -d)
        if h[0] is None:
            return Vector((0, 0, z)) + d * 0.11
        return h[0] + d * off


# {
#   "責務": {"torso_weight": "胴の高さから骨の重みを求める"},
#   "処理": ["隣り合う2本の骨の間で線形に配分する"],
#   "引数": {"p": "頂点座標"},
#   "戻り値": {"weights": "{骨名: 重み}"}
# }
def torso_weight(p):
    z = p.z
    # 骨ごとの担当の高さ。間の高さは上下の 2 本で分ける
    keys = [("J_Bip_C_Hips", 1.03), ("J_Bip_C_Spine", 1.10), ("J_Bip_C_Chest", 1.22), ("J_Bip_C_UpperChest", 1.33)]
    if z <= keys[0][1]:
        return {keys[0][0]: 1}
    for (a, za), (b, zb) in zip(keys, keys[1:]):
        if z <= zb:
            t = (z - za) / (zb - za)
            return {a: 1 - t, b: t}
    return {keys[-1][0]: 1}


# ===== 胸元の飾り =====

# {
#   "責務": {"add_yoke": "胸元の総レースの地を張る"},
#   "処理": ["身頃の表面に格子を写して骨に結ぶ"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "low": "ヨークの下縁を返す関数", "lace_field": "総レースの材質"},
#   "戻り値": []
# }
def add_yoke(arm, T, low, lace_field):
    nu, nv = 61, 30
    verts, uvs = [], []
    # 横 61 列。下の縁 low(x) から首の下まで
    for i in range(nu):
        x = -0.094 + 0.188 * i / (nu - 1)
        z0, z1 = low(x), 1.366
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            verts.append(T.front(x, z, 0.0022))
            uvs.append((x / 0.04, z / 0.025))
    o = uv_mesh("yoke", verts, V.grid_faces(nu, nv), uvs, lace_field)
    bind(o, arm, [torso_weight(p) for p in verts])


# {
#   "責務": {"add_yoke_trim": "ヨークの下縁の飾りを作る"},
#   "処理": ["上下二段のレースと細紐を付ける"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書", "low": "ヨークの下縁を返す関数", "lace_edge": "縁レースの材質", "UC": "上胸の骨の名前"},
#   "戻り値": []
# }
def add_yoke_trim(arm, T, M, low, lace_edge, UC):
    # 下の縁に沿う道と、下向き・前向き
    xs = [-0.108 + 0.216 * i / 60 for i in range(61)]
    path = [T.front(x, low(x), 0.004) for x in xs]
    down = [Vector((0, 0.25, -1))] * len(path)
    fwd = [Vector((0, 1, 0))] * len(path)
    # 下向きの大きいレース、上向きの小さいレース、細紐
    lace("yoke_lace", path, down, fwd, 0.030, lace_edge, arm=arm, gather=0.0035, weights=torso_weight)
    lace("yoke_lace_up", path, [Vector((0, 0.15, 1))] * len(path), fwd, 0.012, lace_edge, arm=arm, gather=0.0015,
         repeat=0.022, weights=torso_weight)
    V.tube("yoke_piping", [T.front(x, low(x), 0.006) for x in xs], 0.0017, M["piping"], seg=6, line=0,
           group=UC, arm=arm)


# {
#   "責務": {"add_shoulder_lace": "肩から胸のレースの縁取りを作る"},
#   "処理": ["左右の曲線に沿ってレースを付ける"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "lace_edge": "縁レースの材質"},
#   "戻り値": []
# }
def add_shoulder_lace(arm, T, lace_edge):
    # 左右の肩から胸への曲線にレースを垂らす
    for s in (1, -1):
        pts = [T.front(s * x, z, 0.004) for x, z in ((0.052, 1.376), (0.074, 1.360), (0.092, 1.338), (0.102, 1.305),
                                                      (0.100, 1.272))]
        pts = V.bez(pts, 8)
        lace("shoulder_lace", pts, [Vector((s, 0.3, 0.1))] * len(pts), [Vector((0, 1, 0))] * len(pts), 0.024,
             lace_edge, arm=arm, gather=0.005, repeat=0.03, weights=torso_weight)


# {
#   "責務": {"add_placket": "前立てとボタンを作る"},
#   "処理": ["中央の帯と縁の紐とボタンを置く"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書", "UC": "上胸の骨の名前"},
#   "戻り値": []
# }
def add_placket(arm, T, M, UC):
    # 幅 3 点の帯を縦に張る
    zs = [1.168 + (1.368 - 1.168) * i / 40 for i in range(41)]
    verts = [T.front(x, z, 0.0048 if x else 0.0058) for z in zs for x in (-0.0105, 0, 0.0105)]
    o = uv_mesh("placket", verts, V.grid_faces(len(zs), 3), None, M["satin"])
    bind(o, arm, [torso_weight(p) for p in verts])
    # 両端の細紐とボタン 6 個
    for x in (-0.0115, 0.0115):
        V.tube("placket_edge", [T.front(x, z, 0.0055) for z in zs], 0.0012, M["piping"], seg=6, line=0,
               group=UC, arm=arm)
    for z in (1.183, 1.212, 1.241, 1.270, 1.299, 1.328):
        ball("button", T.front(0, z, 0.0085), 0.0052, M["silver"], sq=0.6, group=UC, arm=arm)


# {
#   "責務": {"add_pintucks": "胸のピンタックを作る"},
#   "処理": ["左右3本ずつの細い管を置く"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書", "low": "ヨークの下縁を返す関数"},
#   "戻り値": []
# }
def add_pintucks(arm, T, M, low):
    # 左右 3 本ずつの細い畝
    for x in (0.024, 0.036, 0.048):
        for s in (1, -1):
            V.tube("pintuck", [T.front(s * (x * (1 + 0.18 * t / 12)), 1.163 + (low(x) - 0.03 - 1.163) * t / 12, 0.0015)
                               for t in range(13)], 0.0016, M["dress"], seg=6, line=0.0004, group="J_Bip_C_Chest",
                   arm=arm)


# {
#   "責務": {"chest_details": "胸元の飾り一式を作る"},
#   "処理": ["レース材質を作る", "ヨークと縁を作る", "肩のレースと前立てとピンタックを足す"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書"},
#   "戻り値": []
# }
def chest_details(arm, T, M):
    # 縁レースと総レースの材質を作る
    lace_edge = V.toon("k_lace_edge", lace_texture("lace_edge", (112, 98, 134)), shadow=(0.55, 0.5, 0.7))
    lace_field = V.toon("k_lace_field", lace_texture("lace_field", (104, 91, 124), edge=False), shadow=(0.55, 0.5, 0.7))
    UC = "J_Bip_C_UpperChest"

    # {
    #   "責務": {"low": "ヨークの下の縁の高さを返す"},
    #   "処理": ["中央から横へ行くほど高くする"],
    #   "引数": {"x": "左右の座標"},
    #   "戻り値": {"z": "高さ"}
    # }
    def low(x):                                     # 胸元レース (ヨーク) の下の縁
        return 1.243 + 0.092 * min(abs(x) / 0.105, 1.1) ** 1.8

    # ヨーク: 総レースの地
    add_yoke(arm, T, low, lace_field)
    # ヨークの縁: 二段のレースと銀灰の細紐
    add_yoke_trim(arm, T, M, low, lace_edge, UC)
    # 肩から胸へのレースの縁取り
    add_shoulder_lace(arm, T, lace_edge)
    # 前立てとボタン
    add_placket(arm, T, M, UC)
    # ピンタック
    add_pintucks(arm, T, M, low)


# ===== 襟 =====

# {
#   "責務": {"collar_surface": "首に沿う詰め襟の点を作る"},
#   "処理": ["首の太さを測って高さごとに輪を作る"],
#   "引数": {"tree": "首の肌の探索木", "cy": "首の中心の前後位置", "top": "襟の上端の高さ", "nu": "周方向の分割数", "nv": "高さ方向の分割数"},
#   "戻り値": {"rows": "列ごとの点", "verts": "全頂点"}
# }
def collar_surface(tree, cy, top, nu, nv):
    verts = []

    # {
    #   "責務": {"neck_r": "指定の高さと向きの首の半径を測る"},
    #   "処理": ["中心から光線を当てる", "上限で丸める"],
    #   "引数": {"z": "高さ", "th": "向きの角度"},
    #   "戻り値": {"r": "半径"}
    # }
    def neck_r(z, th):
        # 首の軸から外へ光線を当てて半径を測る (上限 0.046)
        d = Vector((math.sin(th), math.cos(th), 0))
        o = Vector((0, cy, min(z, 1.435)))
        h = tree.ray_cast(o, d, 0.09)
        return min((h[0] - o).length if h[0] is not None else 0.034, 0.046)

    rows = []
    # 首を一周しながら縦の列を作る。前は下げ、下の端ほど広げる
    for i in range(nu):
        th = 2 * math.pi * i / nu
        front = max(0.0, math.cos(th))
        z0, z1 = 1.366 - 0.006 * front ** 4, top - 0.006 * front ** 8
        col = []
        for j in range(nv):
            t = j / (nv - 1)
            z = z0 + (z1 - z0) * t
            r = neck_r(z, th) + 0.0065 + 0.017 * (1 - t) ** 2
            col.append(Vector((math.sin(th) * r, cy + math.cos(th) * r, z)))
        rows.append(col)
        verts += col
    return rows, verts


# {
#   "責務": {"add_collar_trim": "襟のフリルと縁の管を作る"},
#   "処理": ["上下のレースを付ける", "上下の細紐を付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "rows": "襟の列ごとの点", "nu": "周方向の分割数"},
#   "戻り値": []
# }
def add_collar_trim(arm, M, rows, nu):
    # レースの材質と、外向きの向き
    lace_edge = V.MATS.get("k_lace_tip") or V.toon("k_lace_tip", lace_texture("lace_tip", (98, 85, 118)),
                                                   shadow=(0.55, 0.5, 0.7))
    out = [Vector((math.sin(2 * math.pi * i / nu), math.cos(2 * math.pi * i / nu), 0)) for i in range(nu)]
    # 上のフリルと下のフリル
    lace("collar_frill", [c[-1] - out[i] * 0.001 for i, c in enumerate(rows)], [d * 0.55 + UP for d in out], out,
         0.021, lace_edge, arm=arm, group="J_Bip_C_Neck", loop=True, gather=0.0048, repeat=0.019, step=0.0016)
    lace("collar_frill_low", [c[-2] + out[i] * 0.002 for i, c in enumerate(rows)], [d + UP * 0.2 for d in out], out,
         0.013, lace_edge, arm=arm, group="J_Bip_C_Neck", loop=True, gather=0.0035, repeat=0.017, step=0.0016)
    # 上下の縁の管
    V.tube("collar_piping", [c[-1] for c in rows] + [rows[0][-1]], 0.0017, M["piping"], seg=6, line=0,
           group="J_Bip_C_Neck", arm=arm, cap=False)
    V.tube("collar_piping2", [c[1] + out[i] * 0.001 for i, c in enumerate(rows)] + [rows[0][1] + out[0] * 0.001],
           0.0019, M["satin"], seg=6, line=0, group="J_Bip_C_UpperChest", arm=arm, cap=False)


# {
#   "責務": {"collar": "詰め襟とレースのフリルを作る"},
#   "処理": ["襟の面を作って結ぶ", "飾りを付ける"],
#   "引数": {"arm": "アーマチュア", "body": "体", "chin": "基準の素体の座標でのあご先の高さ", "M": "材質の辞書"},
#   "戻り値": []
# }
def collar(arm, body, chin, M):
    """詰め襟と上下のレース、黒リボン、宝石ブローチ。"""
    # 首の当たり判定を作り、襟の上端の高さを決める
    si = skin_index(body)
    tree = V.bvh_of(body, pred=lambda c: abs(c.x) < 0.09 and 1.33 < c.z < 1.50, mats={si})
    cy = -0.012
    top = min(chin - 0.008, 1.452)
    nu, nv = 72, 8
    # 点を作って張り、高さで首と胸の骨に分ける
    rows, verts = collar_surface(tree, cy, top, nu, nv)
    o = uv_mesh("collar", verts, V.grid_faces(nu, nv, loop=True), None, M["dress"])
    bind(o, arm, [{"J_Bip_C_Neck": min(1, max(0, (p.z - 1.37) / 0.05)),
                   "J_Bip_C_UpperChest": 1 - min(1, max(0, (p.z - 1.37) / 0.05))} for p in verts])
    V.add_outline(o, 0.0008)
    # フリルと縁を足す
    add_collar_trim(arm, M, rows, nu)


# {
#   "責務": {"brooch": "襟元の黒リボンと宝石ブローチを作る"},
#   "処理": ["リボン・宝石・鎖・垂れ飾りを置く"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書"},
#   "戻り値": []
# }
def brooch(arm, T, M):
    UC = "J_Bip_C_UpperChest"
    # 喉元の位置と向き
    p = T.front(0, 1.362, 0.014)
    n = Vector((0, 1, 0.32)).normalized()
    # リボン、宝石、鎖、下がる玉
    V.bow("neck_ribbon", p + Vector((0, -0.002, -0.002)), n, 0.052, M["ribbon"], tail=1.5, group=UC, arm=arm,
          knot=False)
    gem("brooch", p + n * 0.012, n, 0.0105, 0.0150, M, group=UC, arm=arm)
    V.tube("brooch_chain", [p + n * 0.01 + Vector((0, 0, -0.022)), p + Vector((0, 0.009, -0.034))], 0.0012,
           M["silver"], seg=6, group=UC, arm=arm, line=0)
    ball("brooch_drop", p + Vector((0, 0.011, -0.039)), 0.0042, M["gem"], group=UC, arm=arm)


# ===== 腰 (コルセットと鎖) =====

# ---------------------------------------------------------------- 腰
# {
#   "責務": {"corset_body": "コルセットの面を作る"},
#   "処理": ["上下の縁の形で胴を囲む", "骨の重みと輪郭線を付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pt": "表面の点を返す関数", "zlim": "下端と上端を返す関数", "nu": "周方向の分割数", "nv": "高さ方向の分割数"},
#   "戻り値": []
# }
def corset_body(arm, M, pt, zlim, nu, nv):
    verts = []
    # 一周 nu 列。下端と上端は向きごとに変わる
    for i in range(nu):
        th = 2 * math.pi * i / nu
        z0, z1 = zlim(th)
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            verts.append(pt(th, z, 0.0075 + 0.001 * (i % 12 == 6)))
    o = uv_mesh("corset", verts, V.grid_faces(nu, nv, loop=True), None, M["velvet"])
    bind(o, arm, [torso_weight(p) for p in verts])
    V.add_outline(o, 0.001)


# {
#   "責務": {"add_corset_edges": "コルセットの縁と骨を作る"},
#   "処理": ["上下の縁の管を付ける", "縦の切り替え線を8本置く"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pt": "表面の点を返す関数", "zlim": "下端と上端を返す関数", "nu": "周方向の分割数", "SP": "背骨の骨の名前"},
#   "戻り値": []
# }
def add_corset_edges(arm, M, pt, zlim, nu, SP):
    # 下端と上端の縁
    for k in (0, 1):
        pts = [pt(2 * math.pi * i / nu, zlim(2 * math.pi * i / nu)[k], 0.009) for i in range(nu + 1)]
        V.tube("corset_edge", pts, 0.0024, M["piping"], seg=8, cap=False, line=0, group=SP, arm=arm)
    for i in range(8):                                   # 骨 (縦の切り替え線)
        th = 2 * math.pi * (i + 0.5) / 8
        z0, z1 = zlim(th)
        V.tube("corset_bone", [pt(th, z0 + (z1 - z0) * t / 10, 0.0085) for t in range(11)], 0.0015, M["satin"],
               seg=6, line=0, group=SP, arm=arm)


# {
#   "責務": {"add_lacing": "中央の編み上げを作る"},
#   "処理": ["交差する紐を張る", "紐の穴を置く"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書", "SP": "背骨の骨の名前"},
#   "戻り値": []
# }
def add_lacing(arm, T, M, SP):
    zs = [1.052, 1.077, 1.102, 1.127, 1.152]
    # 隣り合う高さの間で、左右から交差するひも
    for a, b in zip(zs, zs[1:]):
        for s in (1, -1):
            V.tube("lacing", [T.front(s * 0.022 * (1 - 2 * t / 8), max(1.062, a + (b - a) * t / 8), 0.012)
                              + Vector((0, 0, min(0, a + (b - a) * t / 8 - 1.062))) for t in range(9)],
                   0.0019, M["piping"], seg=6, line=0.0003, group=SP, arm=arm)
    # ひもを通すはと目
    for z in zs:
        for s in (1, -1):
            ball("eyelet", T.front(s * 0.023, max(1.062, z), 0.011) + Vector((0, 0, min(0, z - 1.062))), 0.0035,
                 M["silver"], sq=0.5, group=SP, arm=arm)


# {
#   "責務": {"add_corset_buttons": "コルセットの飾りボタンを作る"},
#   "処理": ["左右2個ずつボタンと輪を置く"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書", "SP": "背骨の骨の名前"},
#   "戻り値": []
# }
def add_corset_buttons(arm, T, M, SP):
    # 左右 2 個ずつ、輪の付いたボタン
    for x in (-0.050, 0.050):
        for z in (1.133, 1.088):
            p = T.front(x, z, 0.011)
            nrm = Vector((x * 6, 1, 0))
            ball("corset_btn", p, 0.0085, M["silver"], sq=0.55, normal=nrm, group=SP, arm=arm)
            V.tube("corset_btn_ring", [p + nrm.normalized() * 0.003 + Vector((math.cos(a) * 0.0055, 0,
                                       math.sin(a) * 0.0055)) for a in [i * math.pi / 8 for i in range(17)]],
                   0.001, M["piping"], seg=6, line=0, group=SP, arm=arm, cap=False)


# {
#   "責務": {"add_waist_chains": "腰の鎖を作る"},
#   "処理": ["左右に2本ずつ垂らす"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書"},
#   "戻り値": []
# }
def add_waist_chains(arm, T, M):
    # 左右それぞれに、たるみの違う 2 本
    for s in (1, -1):
        for drop, z in ((0.030, 1.050), (0.050, 1.046)):
            pts = []
            for i in range(17):
                t = i / 16
                th = s * (0.25 + 0.85 * t)
                p = T.radial(1.062, th, 0.028 + 0.02 * math.sin(math.pi * t))
                p.z = z - drop * math.sin(math.pi * t)
                pts.append(p)
            V.tube("chain", pts, 0.0013, M["silver"], seg=6, line=0, group="J_Bip_C_Hips", arm=arm)


# {
#   "責務": {"corset": "コルセットと飾りを作る"},
#   "処理": ["面を作る", "縁と編み上げとボタンと鎖を足す"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書"},
#   "戻り値": []
# }
def corset(arm, T, M):
    nu, nv = 96, 12

    # {
    #   "責務": {"zlim": "向きごとのコルセットの下端と上端を返す"},
    #   "処理": ["前は下を尖らせ上を波打たせる"],
    #   "引数": {"th": "向きの角度"},
    #   "戻り値": {"z0": "下端", "z1": "上端"}
    # }
    def zlim(th):
        # 前は下へ尖らせ、上は波形にする
        c = max(0.0, math.cos(th))
        return 1.052 - 0.030 * c ** 10, 1.160 + 0.012 * c ** 6 * abs(math.sin(th * 7)) - 0.004 * c ** 20

    # {
    #   "責務": {"pt": "コルセット表面の点を返す"},
    #   "処理": ["身頃の表面から浮かせる", "低い位置は下端の断面を使う"],
    #   "引数": {"th": "向きの角度", "z": "高さ", "off": "浮かせる量"},
    #   "戻り値": {"p": "座標"}
    # }
    def pt(th, z, off=0.0075):
        # 身頃が無い下の高さは 1.062 の輪郭を使う
        zz = max(z, 1.062)
        p = T.radial(zz, th, off)
        p.z = z
        return p

    # 面 → 縁と骨 → 編み上げ → ボタン → 鎖
    corset_body(arm, M, pt, zlim, nu, nv)
    SP = "J_Bip_C_Spine"
    add_corset_edges(arm, M, pt, zlim, nu, SP)
    # 中央の編み上げ
    add_lacing(arm, T, M, SP)
    add_corset_buttons(arm, T, M, SP)
    # 腰の鎖
    add_waist_chains(arm, T, M)


# ===== スカート =====

# ---------------------------------------------------------------- スカート
# {
#   "責務": {"sstep": "0〜1 を滑らかな S 字にする"},
#   "処理": ["範囲内に丸めて3次式を適用する"],
#   "引数": {"t": "入力値"},
#   "戻り値": {"value": "0〜1"}
# }
def sstep(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# {
#   "責務": {"Skirt": "腰の輪郭から裾へ広がるスカート面の形を計算する"},
#   "フィールド": {"T": "身頃の表面", "top": "向きごとの腰の半径の控え"},
#   "処理": ["腰の半径から裾の楕円へ広げてひだを足す"]
# }
class Skirt:
    """腰の輪郭から裾へ広がる面。th: 0 = 前。"""

    # {
    #   "責務": {"__init__": "身頃を受け取って控えを用意する"},
    #   "処理": ["参照を保持する"],
    #   "引数": {"T": "身頃の表面"},
    #   "戻り値": []
    # }
    def __init__(self, T):
        self.T = T
        self.top = {}

    # {
    #   "責務": {"waist": "向きごとの腰の半径を返す"},
    #   "処理": ["初回だけ測って控える"],
    #   "引数": {"th": "向きの角度"},
    #   "戻り値": {"r": "半径"}
    # }
    def waist(self, th):
        # 同じ向きは一度だけ測る
        k = round(th, 4)
        if k not in self.top:
            self.top[k] = math.hypot(*self.T.radial(1.066, th).xy)
        return self.top[k]

    # {
    #   "責務": {"point": "スカート面上の点を求める"},
    #   "処理": ["腰から裾の楕円まで広げる", "腰骨の外を通す", "ひだの波を足す"],
    #   "引数": {"th": "向きの角度", "z": "高さ", "rx": "裾の横半径", "ry": "裾の前後半径", "pleats": "ひだの数", "amp": "ひだの深さ", "phase": "ひだの位相", "grow": "外への追加量", "z0": "腰の高さ", "zh": "裾の高さ"},
    #   "戻り値": {"point": "座標"}
    # }
    def point(self, th, z, rx, ry, pleats, amp, phase, grow=0.0, z0=1.075, zh=HEM):
        # t は腰で 0、裾で 1
        t = min(max((z0 - z) / (z0 - zh), 0.0), 1.0)
        w = self.waist(th) + 0.004 + grow
        s, c = math.sin(th), math.cos(th)
        # 裾は楕円。腰からそこへ広げる
        end = 1.0 / math.hypot(s / rx, c / ry) + grow
        r = w + (end - w) * (0.62 * math.sin(t * math.pi / 2) ** 1.0 + 0.38 * t)
        r = max(r, 0.155 * sstep(t * 5) + w * (1 - sstep(t * 5)))          # 腰骨の外を通す
        # ひだの波。裾へ行くほど深い
        a = pleats * th + phase + 0.9 * math.sin(th * 3 + phase)
        wave = math.asin(0.92 * math.sin(a)) / 1.17 + 0.28 * math.sin(2.3 * a + 1.7 + t * 3)
        r += amp * wave * min(1.0, t * 1.5) ** 0.9 + 0.002 * math.sin(z * 75 + th * 9) * t
        return Vector((s * r, c * r, z))


# {
#   "責務": {"hips_weight": "腰の骨だけの重みを返す"},
#   "処理": ["固定の辞書を返す"],
#   "引数": {"p": "頂点座標"},
#   "戻り値": {"weights": "{骨名: 重み}"}
# }
def hips_weight(p):
    return {"J_Bip_C_Hips": 1.0}


# {
#   "責務": {"sheet": "関数で形を与える布の面を作る"},
#   "処理": ["格子の頂点を作る", "腰の骨に結んで輪郭線を付ける"],
#   "引数": {"arm": "アーマチュア", "name": "名前", "fn": "列番号と割合から座標を返す関数", "nu": "横の列数", "nv": "縦の段数", "m": "材質", "loop": "輪にするか", "line": "輪郭線の太さ"},
#   "戻り値": {"o": "作成したオブジェクト"}
# }
def sheet(arm, name, fn, nu, nv, m, loop=True, line=0.0012):
    # fn(列, 高さの割合) で点を作って張る
    verts = [fn(i, j / (nv - 1)) for i in range(nu) for j in range(nv)]
    o = uv_mesh(name, verts, V.grid_faces(nu, nv, loop=loop), None, m)
    bind(o, arm, [hips_weight(p) for p in verts])
    V.add_outline(o, line)
    return o


# {
#   "責務": {"add_underskirt": "下段のスカートと裾のフリルを作る"},
#   "処理": ["下段の面を張る", "フリルと縫い目とレースを付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "base": "下段の点を返す関数", "ths": "周方向の角度の列", "out": "角度ごとの外向きの向き", "down": "角度ごとの下向きの向き", "nu": "周方向の分割数", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前"},
#   "戻り値": []
# }
def add_underskirt(arm, M, base, ths, out, down, nu, lace_hem, hips):
    # 土台の布
    sheet(arm, "skirt_base", lambda i, t: base(i, 1.068 + (0.455 - 1.068) * t), nu, 30, M["dress"])

    # {
    #   "責務": {"ruffle": "裾フリルの点を返す"},
    #   "処理": ["下段の外側へ波打たせて広げる"],
    #   "引数": {"i": "列番号", "t": "上から下の割合"},
    #   "戻り値": {"p": "座標"}
    # }
    def ruffle(i, t):
        # 裾の高さに山形を付け、外向きの波を足す
        z = 0.485 + (HEM + 0.008 - 0.022 * abs(math.sin(ths[i] * 8)) + 0.012 - 0.485) * t
        p = base(i, z) + out[i] * (0.004 + 0.024 * t + 0.017 * t * math.sin(ths[i] * 52 + 2 * math.sin(ths[i] * 7)))
        return p

    # フリル、付け根の帯と細紐、裾のレース
    sheet(arm, "skirt_ruffle", ruffle, nu, 10, M["skirt2"])
    V.tube("ruffle_seam", [ruffle(i, 0.0) + out[i] * 0.002 for i in range(nu)] + [ruffle(0, 0.0) + out[0] * 0.002],
           0.0032, M["satin"], seg=6, line=0.0004, group=hips, arm=arm, cap=False)
    V.tube("ruffle_piping", [ruffle(i, 0.12) + out[i] * 0.002 for i in range(nu)] + [ruffle(0, 0.12) + out[0] * 0.002],
           0.0015, M["piping"], seg=6, line=0, group=hips, arm=arm, cap=False)
    lace("hem_lace", [ruffle(i, 0.90) + out[i] * 0.004 for i in range(nu)], down, out, 0.042, lace_hem, arm=arm,
         group=hips, loop=True, gather=0.008, repeat=0.055)


# {
#   "責務": {"add_middle_skirt": "中段のスカートを作る"},
#   "処理": ["波打つ裾の面を張る", "レースと紐を付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "S": "スカートの形", "ths": "周方向の角度の列", "out": "角度ごとの外向きの向き", "down": "角度ごとの下向きの向き", "nu": "周方向の分割数", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前"},
#   "戻り値": {"mid": "中段の点を返す関数"}
# }
def add_middle_skirt(arm, M, S, ths, out, down, nu, lace_hem, hips):
    # {
    #   "責務": {"mid_z": "中段の裾の高さを返す"},
    #   "処理": ["波打たせて前を上げ後ろを下げる"],
    #   "引数": {"th": "向きの角度"},
    #   "戻り値": {"z": "高さ"}
    # }
    def mid_z(th):
        # 裾の高さ。前は上げ、後ろは下げる
        return 0.645 - 0.035 * abs(math.sin(th * 4)) + 0.055 * max(0.0, math.cos(th)) ** 3 - 0.06 * max(0, -math.cos(th))

    # {
    #   "責務": {"mid": "中段スカートの点を返す"},
    #   "処理": ["裾の高さまでの面を Skirt.point で求める"],
    #   "引数": {"i": "列番号", "t": "上から下の割合"},
    #   "戻り値": {"point": "座標"}
    # }
    def mid(i, t):
        th = ths[i]
        z = 1.070 + (mid_z(th) - 1.070) * t
        return S.point(th, z, 0.305, 0.285, 13, 0.027, 2.1, grow=0.018 * min(1, t * 3))

    # 中段の布、裾のレースと細紐。mid は後でリボンの位置にも使う
    sheet(arm, "skirt_mid", mid, nu, 24, M["skirt2"])
    lace("mid_lace", [mid(i, 0.965) + out[i] * 0.003 for i in range(nu)], down, out, 0.052, lace_hem, arm=arm,
         group=hips, loop=True, gather=0.007, repeat=0.06)
    V.tube("mid_piping", [mid(i, 0.93) + out[i] * 0.004 for i in range(nu)] + [mid(0, 0.93) + out[0] * 0.004],
           0.0022, M["piping"], seg=6, line=0, group=hips, arm=arm, cap=False)
    return mid


# {
#   "責務": {"peplum_hem_z": "上段の飾り布の裾の高さを返す"},
#   "処理": ["横と後ろで尖らせる"],
#   "引数": {"th": "向きの角度"},
#   "戻り値": {"z": "高さ"}
# }
def peplum_hem_z(th):
    # 脇と後ろで下へ尖る
    return 0.985 - 0.165 * max(0.0, math.sin(abs(th) * 1.25 - 0.20)) ** 3 - 0.175 * sstep((abs(th) - 2.5) / 0.6)


# {
#   "責務": {"peplum_hem_trim": "上段の飾り布の裾にレースと細紐を付ける"},
#   "処理": ["裾の点を取る", "レースを垂らす", "細紐を通す"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pep": "飾り布の点を返す関数", "o3": "列ごとの外向きの向き", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前"},
#   "戻り値": []
# }
def peplum_hem_trim(arm, M, pep, o3, lace_hem, hips):
    n3 = len(o3)
    # 裾にレースと細紐
    edge = [pep(i, 0.96) for i in range(n3)]
    lace("peplum_lace", [p + d * 0.003 for p, d in zip(edge, o3)], [d * 0.3 - UP for d in o3], o3, 0.040,
         lace_hem, arm=arm, group=hips, gather=0.005, repeat=0.048)
    V.tube("peplum_piping", [pep(i, 0.93) + o3[i] * 0.004 for i in range(n3)], 0.0022, M["piping"], seg=6,
           line=0, group=hips, arm=arm)


# {
#   "責務": {"peplum_front_trim": "飾り布の前端のレースとボタンを付ける"},
#   "処理": ["前端にレースを垂らす", "ボタンを2個置く"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pep": "飾り布の点を返す関数", "o3": "列ごとの外向きの向き", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前", "s": "左右 (1 か -1)"},
#   "戻り値": []
# }
def peplum_front_trim(arm, M, pep, o3, lace_hem, hips, s):
    # 前の端にレースと 2 個のボタン
    side = [pep(0, t / 20) + o3[0] * 0.003 for t in range(21)]
    lace("front_lace", side, [Vector((-s, 0.15, -0.15))] * 21, [o3[0]] * 21, 0.028, lace_hem, arm=arm,
         group=hips, gather=0.004, repeat=0.04)
    for t in (0.35, 0.62):
        ball("peplum_btn", pep(5, t) + o3[5] * 0.008, 0.0065, M["silver"], sq=0.55, normal=o3[5], group=hips,
             arm=arm)


# {
#   "責務": {"add_peplum_side": "片側の上段の飾り布を作る"},
#   "処理": ["点の関数を用意する", "布を張る", "裾を飾る", "前端を飾る"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "S": "スカートの形", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前", "s": "左右 (1 か -1)"},
#   "戻り値": []
# }
def add_peplum_side(arm, M, S, lace_hem, hips, s):
    n3 = 100

    # {
    #   "責務": {"th_of": "布の列番号から向きを返す"},
    #   "処理": ["前を開けて後ろ中央まで割り振る"],
    #   "引数": {"i": "列番号"},
    #   "戻り値": {"th": "向きの角度"}
    # }
    def th_of(i):
        # 前を 0.36 空けて、後ろの中心まで
        return s * (0.36 + (math.pi - 0.36) * i / (n3 - 1))

    # {
    #   "責務": {"pep": "飾り布の点を返す"},
    #   "処理": ["裾の高さまでの面を Skirt.point で求める"],
    #   "引数": {"i": "列番号", "t": "上から下の割合"},
    #   "戻り値": {"point": "座標"}
    # }
    def pep(i, t):
        th = th_of(i)
        z = 1.066 + (peplum_hem_z(th) - 1.066) * t
        return S.point(th, z, 0.305, 0.285, 9, 0.010, 0.9, grow=0.034 * min(1, t * 2.2) + 0.006)

    # 布を張り、裾と前端の飾りを付ける
    sheet(arm, "peplum", pep, n3, 16, M["dress"], loop=False)
    o3 = [Vector((math.sin(th_of(i)), math.cos(th_of(i)), 0)) for i in range(n3)]
    peplum_hem_trim(arm, M, pep, o3, lace_hem, hips)
    peplum_front_trim(arm, M, pep, o3, lace_hem, hips, s)


# {
#   "責務": {"add_peplum": "上段の腰の飾り布を左右に作る"},
#   "処理": ["片側ずつ作る"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "S": "スカートの形", "lace_hem": "裾レースの材質", "hips": "腰の骨の名前"},
#   "戻り値": []
# }
def add_peplum(arm, M, S, lace_hem, hips):
    for s in (1, -1):
        add_peplum_side(arm, M, S, lace_hem, hips, s)


# {
#   "責務": {"add_skirt_bows": "スカートのリボンと宝石を作る"},
#   "処理": ["後ろに大きなリボンを置く", "前の左右に小リボンと宝石を置く"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "S": "スカートの形", "mid": "中段の点を返す関数", "nu": "周方向の分割数", "TAU": "1周の角度", "hips": "腰の骨の名前"},
#   "戻り値": []
# }
def add_skirt_bows(arm, M, S, mid, nu, TAU, hips):
    # 後ろの大きいリボン
    p = S.point(math.pi, 1.045, 0.305, 0.285, 9, 0.0, 0, grow=0.06)
    V.bow("back_bow", p, Vector((0, -1, 0.1)), 0.11, M["ribbon"], tail=2.1, group=hips, arm=arm)
    # 左右の小さいリボンと宝石
    for s in (1, -1):
        th = s * 0.80
        p = mid(int(round((th % TAU) / TAU * nu)) % nu, 0.74) + Vector((math.sin(th), math.cos(th), 0)) * 0.028
        V.bow("skirt_bow", p, Vector((math.sin(th), math.cos(th), 0.15)), 0.040, M["ribbon"], tail=2.0, group=hips,
              arm=arm)
        gem("skirt_gem", p + Vector((math.sin(th), math.cos(th), 0)) * 0.012, Vector((math.sin(th), math.cos(th), 0.1)),
            0.006, 0.008, M, group=hips, arm=arm)


# {
#   "責務": {"skirts": "3段重ねのスカートと飾りを作る"},
#   "処理": ["形と材質を用意する", "下段を作る", "中段を作る", "上段を作る", "リボンを付ける"],
#   "引数": {"arm": "アーマチュア", "T": "身頃の表面", "M": "材質の辞書"},
#   "戻り値": []
# }
def skirts(arm, T, M):
    # 腰の輪郭から広がる形の計算と、裾レースの材質
    S = Skirt(T)
    lace_hem = V.toon("k_lace_hem", lace_texture("lace_hem", (108, 95, 130)), shadow=(0.55, 0.5, 0.7))
    # 一周の向き、外向き、下向き
    TAU = 2 * math.pi
    nu = 288
    ths = [TAU * i / nu for i in range(nu)]
    out = [Vector((math.sin(t), math.cos(t), 0)) for t in ths]
    down = [Vector((d.x * 0.25, d.y * 0.25, -1)) for d in out]
    hips = "J_Bip_C_Hips"

    # {
    #   "責務": {"base": "下段スカートの点を返す"},
    #   "処理": ["Skirt.point に下段の寸法を渡す"],
    #   "引数": {"i": "列番号", "z": "高さ"},
    #   "戻り値": {"point": "座標"}
    # }
    def base(i, z):
        return S.point(ths[i], z, 0.305, 0.285, 20, 0.030, 0.4)

    # 1) 下のスカートと裾のフリル・レース
    add_underskirt(arm, M, base, ths, out, down, nu, lace_hem, hips)

    # 2) 中段: 前を少し開け、裾を波打たせた重ね
    mid = add_middle_skirt(arm, M, S, ths, out, down, nu, lace_hem, hips)

    # 3) 上段: 腰の飾り布 (左右と後ろの尖り。前は開く)
    add_peplum(arm, M, S, lace_hem, hips)
    # 腰の後ろのリボンと前の小リボン
    add_skirt_bows(arm, M, S, mid, nu, TAU, hips)


# ===== 袖 =====

# ---------------------------------------------------------------- 袖
# {
#   "責務": {"sleeve_surface": "袖の表面の点を返す関数を作る"},
#   "処理": ["分割数を決めて点の関数を定義する"],
#   "引数": {"skin": "肌の探索木", "axis": "袖の中心軸を返す関数", "prof_x": "太さ表の横距離", "prof_r": "太さ表の半径"},
#   "戻り値": {"n": "周方向の分割数", "nu": "長さ方向の分割数", "pt": "表面の点を返す関数"}
# }
def sleeve_surface(skin, axis, prof_x, prof_r):
    n, nu = 64, 150

    # {
    #   "責務": {"pt": "袖の表面の点を返す"},
    #   "処理": ["太さの表を補間する", "ふくらみとしわを足す", "腕の肌より外にする", "肘下のたるみを付ける"],
    #   "引数": {"x": "肩からの横距離", "i": "周方向の番号", "extra": "追加の浮き量"},
    #   "戻り値": {"point": "座標"}
    # }
    def pt(x, i, extra=0.0):
        # 袖の軸と、その位置の太さ
        ang = 2 * math.pi * i / n
        d = Vector((0, math.cos(ang), math.sin(ang)))
        o = axis(x)
        r = float(np.interp(x, prof_x, prof_r))
        g = lambda m, w: math.exp(-((x - m) / w) ** 2)
        # 二の腕の外側をふくらませる
        puff = sstep((x - 0.10) / 0.05) * (1 - sstep((x - 0.20) / 0.05))
        r *= 1 + 0.20 * max(0.0, math.sin(ang)) * puff
        # 袖山と絞り口のギャザー、ひじのしわ、前腕のねじれじわ
        r += 0.0042 * math.sin(ang * 15 + math.sin(ang * 4) * 2) * (g(0.238, 0.022) + 0.6 * g(0.115, 0.02))
        r += 0.0020 * math.sin(ang * 6 + x * 40) * g(0.175, 0.045)
        r += 0.0036 * math.sin(x * 300 + 2.2 * math.sin(ang)) * g(0.335, 0.032) * (0.6 + 0.4 * math.cos(ang))
        r += 0.0017 * math.sin(x * 150 - ang * 2) * g(0.40, 0.05)
        r += 0.005 * math.sin(ang * 9) * sstep((x - 0.480) / 0.04)
        # 肘のあたりは腕の面より内側にしない
        if 0.15 < x < 0.49:                     # 腕の肌が出ないように布を外へ逃がす
            h = skin.ray_cast(o, d, 0.08)
            if h[0] is not None:
                r = max(r, (h[0] - o).length + 0.0055)
        # 肘の下を少したるませる
        sag = -0.004 * g(0.40, 0.07) * max(0.0, -math.sin(ang))
        return o + d * (r + extra) + Vector((0, 0, sag))
    return n, nu, pt


# {
#   "責務": {"sleeve_cloth": "袖の布の面を作る"},
#   "処理": ["点を並べて面を張り骨に結ぶ"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pt": "表面の点を返す関数", "weight": "座標から重みを返す関数", "n": "袖の周方向の分割数", "nu": "周方向の分割数"},
#   "戻り値": []
# }
def sleeve_cloth(arm, M, pt, weight, n, nu):
    # 肩から手首の先まで一周の面
    verts = [pt(0.086 + (0.524 - 0.086) * j / (nu - 1), i) for i in range(n) for j in range(nu)]
    o = uv_mesh("sleeve", verts, V.grid_faces(n, nu, loop=True), None, M["dress"])
    bind(o, arm, [weight(p) for p in verts])
    V.add_outline(o, 0.001)


# {
#   "責務": {"puff_trim": "ふくらみの絞り口の帯とレースを作る"},
#   "処理": ["帯を巻く", "レースを垂らす"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "ring": "輪のマスクか点列を返す関数", "band": "帯を作る関数", "lace_cuff": "袖のレース材質", "dirs": "周方向の向きの列", "fwd": "手首向きのベクトル", "side": "左右の記号"},
#   "戻り値": []
# }
def puff_trim(arm, M, ring, band, lace_cuff, dirs, fwd, side):
    # 絞り口の帯とレース
    band("puff_band", 0.240, 0.256, 0.003, M["satin"])
    lace("puff_lace", ring(0.254, 0.002), [(d * 0.45 + fwd) for d in dirs], dirs, 0.030, lace_cuff, arm=arm,
         group=f"J_Bip_{side}_UpperArm", loop=True, gather=0.005, repeat=0.04)


# {
#   "責務": {"cuff_trim": "手首のカフスを作る"},
#   "処理": ["帯とボタンを付ける", "二段のレースを付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pt": "表面の点を返す関数", "ring": "輪のマスクか点列を返す関数", "band": "帯を作る関数", "lace_cuff": "袖のレース材質", "dirs": "周方向の向きの列", "fwd": "手首向きのベクトル", "side": "左右の記号"},
#   "戻り値": []
# }
def cuff_trim(arm, M, pt, ring, band, lace_cuff, dirs, fwd, side):
    # 太い帯と前側のボタン 3 個
    band("cuff_band", 0.440, 0.488, 0.0035, M["velvet"])
    for x in (0.450, 0.464, 0.478):
        p = pt(x, 0, 0.0075)        # i = 0 は手首の前側
        ball("cuff_btn", p, 0.0048, M["silver"], sq=0.55, normal=Vector((0, 1, 0)),
             group=f"J_Bip_{side}_LowerArm", arm=arm)
    # 手首に 2 段のレース
    lace("cuff_lace_a", ring(0.480, 0.004), [(d * 0.60 + fwd) for d in dirs], dirs, 0.046, lace_cuff, arm=arm,
         group=f"J_Bip_{side}_LowerArm", loop=True, gather=0.008, repeat=0.038, step=0.002)
    lace("cuff_lace_b", ring(0.505, 0.002), [(d * 0.80 + fwd) for d in dirs], dirs, 0.030, lace_cuff, arm=arm,
         group=f"J_Bip_{side}_LowerArm", loop=True, gather=0.007, repeat=0.032, step=0.002)


# {
#   "責務": {"sleeve_trim": "袖の飾りを作る"},
#   "処理": ["帯と輪の関数を用意する", "絞り口を飾る", "カフスを作る"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "pt": "表面の点を返す関数", "weight": "座標から重みを返す関数", "lace_cuff": "袖のレース材質", "n": "袖の周方向の分割数", "s": "左右 (1 か -1)", "side": "左右の記号"},
#   "戻り値": []
# }
def sleeve_trim(arm, M, pt, weight, lace_cuff, n, s, side):
    # {
    #   "責務": {"ring": "袖を1周する点列を返す"},
    #   "処理": ["全周の pt を並べる"],
    #   "引数": {"x": "肩からの横距離", "extra": "浮き量"},
    #   "戻り値": {"points": "点の列"}
    # }
    def ring(x, extra):
        return [pt(x, i, extra) for i in range(n)]

    # {
    #   "責務": {"band": "袖を巻く帯と両縁の管を作る"},
    #   "処理": ["指定区間の筒を作って骨に結ぶ", "両端に縁を付ける"],
    #   "引数": {"name": "名前", "x0": "始まりの横距離", "x1": "終わりの横距離", "extra": "浮き量", "m": "材質"},
    #   "戻り値": []
    # }
    def band(name, x0, x1, extra, m):
        # 指定の区間に帯を巻き、両端に管
        vs = [pt(x0 + (x1 - x0) * j / 6, i, extra) for i in range(n) for j in range(7)]
        o = uv_mesh(name, vs, V.grid_faces(n, 7, loop=True), None, m)
        bind(o, arm, [weight(p) for p in vs])
        V.add_outline(o, 0.0008)
        for x in (x0, x1):
            r = ring(x, extra + 0.0008)
            tube_w(arm, name + "_edge", r + [r[0]], 0.0017, M["piping"], weight)

    # 向きの一覧を作って、ふくらみの飾りとカフスを付ける
    dirs = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
    fwd = Vector((s, 0, 0))
    puff_trim(arm, M, ring, band, lace_cuff, dirs, fwd, side)
    cuff_trim(arm, M, pt, ring, band, lace_cuff, dirs, fwd, side)


# {
#   "責務": {"sleeve_axis": "袖の中心軸の点を返す"},
#   "処理": ["上腕か前腕の骨の上で補間する"],
#   "引数": {"x": "肩からの横距離", "a": "肩の骨位置", "b": "肘の骨位置", "c": "手首の骨位置", "s": "左右 (1 か -1)"},
#   "戻り値": {"point": "座標"}
# }
def sleeve_axis(x, a, b, c, s):
    # 上腕か前腕かを選び、その 2 点の間を補間する
    p, q = (a, b) if x < abs(b.x) else (b, c)
    t = (x - abs(p.x)) / (abs(q.x) - abs(p.x))
    return Vector((s * x, p.y + (q.y - p.y) * t, p.z + (q.z - p.z) * t - 0.001))


# {
#   "責務": {"sleeve_weight": "袖の頂点の骨の重みを求める"},
#   "処理": ["肘で上腕と前腕を切り替える", "肩口は肩の骨を混ぜる"],
#   "引数": {"p": "頂点座標", "side": "左右の記号"},
#   "戻り値": {"weights": "{骨名: 重み}"}
# }
def sleeve_weight(p, side):
    # 肘の前後で上腕と前腕を切り替え、肩の近くは肩の骨も混ぜる
    x = abs(p.x)
    k = sstep((x - 0.295) / 0.07)
    sh = 0.55 * (1 - sstep((x - 0.09) / 0.055))
    return {f"J_Bip_{side}_UpperArm": (1 - k) * (1 - sh), f"J_Bip_{side}_LowerArm": k,
            f"J_Bip_{side}_Shoulder": sh}


# {
#   "責務": {"add_sleeve": "片腕の袖を作る"},
#   "処理": ["中心軸と重みの関数を用意する", "面を作る", "飾りを付ける"],
#   "引数": {"arm": "アーマチュア", "M": "材質の辞書", "skin": "腕の肌の探索木", "lace_cuff": "袖のレース材質", "s": "左右 (1 か -1)", "side": "左右の記号"},
#   "戻り値": []
# }
def add_sleeve(arm, M, skin, lace_cuff, s, side):
    # 袖の太さの表 (肩からの横距離と半径)
    prof_x = [0.086, 0.110, 0.135, 0.175, 0.215, 0.243, 0.262, 0.30, 0.34, 0.40, 0.455, 0.478, 0.495, 0.510, 0.524]
    prof_r = [0.030, 0.050, 0.064, 0.068, 0.058, 0.040, 0.037, 0.040, 0.038, 0.034, 0.031, 0.030, 0.035, 0.040, 0.044]
    # 肩・肘・手首の位置と、軸・重みの関数
    a, b, c = (Vector((s * REF_ARM_X[i], REF_ARM_Y[i], REF_ARM_Z[i])) for i in (1, 2, 3))
    axis = lambda x: sleeve_axis(x, a, b, c, s)
    weight = lambda p: sleeve_weight(p, side)
    # 面を作る関数 → 布 → 飾り
    n, nu, pt = sleeve_surface(skin, axis, prof_x, prof_r)
    sleeve_cloth(arm, M, pt, weight, n, nu)
    sleeve_trim(arm, M, pt, weight, lace_cuff, n, s, side)


# {
#   "責務": {"sleeves": "左右の袖を作る"},
#   "処理": ["腕の肌の探索木とレース材質を用意する", "片腕ずつ作る", "袖に隠れる肌を消す"],
#   "引数": {"arm": "アーマチュア", "body": "体", "M": "材質の辞書"},
#   "戻り値": []
# }
def sleeves(arm, body, M):
    si = skin_index(body)
    # 腕の肌の当たり判定と、袖口のレースの材質
    skin = V.bvh_of(body, pred=lambda c: 0.09 < abs(c.x) < 0.56 and c.z > 1.25, mats={si})
    lace_cuff = V.toon("k_lace_cuff", lace_texture("lace_cuff", (104, 90, 126)), shadow=(0.55, 0.5, 0.7))
    for s, side in ((1, "R"), (-1, "L")):
        add_sleeve(arm, M, skin, lace_cuff, s, side)


# {
#   "責務": {"tube_w": "位置ごとの重みで骨に結んだ管を作る"},
#   "処理": ["管を作る", "頂点ごとに重みを付ける"],
#   "引数": {"arm": "アーマチュア", "name": "名前", "pts": "通る点", "rad": "太さ", "m": "材質", "weight": "座標から重みを返す関数"},
#   "戻り値": {"o": "管"}
# }
def tube_w(arm, name, pts, rad, m, weight):
    o = V.tube(name, pts, rad, m, seg=6, line=0, cap=False)
    bind(o, arm, [weight(v.co) for v in o.data.vertices])
    return o


# ===== 服を順に着せる =====

# {
#   "責務": {"dress": "下着と服を着せる"},
#   "処理": ["下着とタイツを作る", "身頃・胸飾り・襟・ブローチ・コルセット・スカートを作る"],
#   "引数": {"arm": "アーマチュア", "chin": "基準の素体の座標でのあご先の高さ", "body": "体のオブジェクト", "M": "材質の辞書"},
#   "戻り値": {"T": "身頃の表面"}
# }
def dress(arm, chin, body, M):
    tights(arm, body, cloth("k_tights", (58, 46, 62), shadow=(0.62, 0.52, 0.66), gloss=0.12))
    top = bodice(arm, body, M)
    # 身頃の表面を測る道具を作り、以後の飾りはそれに沿わせる
    T = Torso(top)
    chest_details(arm, T, M)
    collar(arm, body, chin, M)
    brooch(arm, T, M)
    corset(arm, T, M)
    skirts(arm, T, M)
    return T


# ===== 着る体の採寸に合わせる =====

# {
#   "責務": { "_girth": "胴の各高さの左右幅と前後幅、腕の半径を測る" },
#   "処理": ["高さごとに体の中心から四方へ測る", "上腕と前腕の中ほどで腕の太さを測る"],
#   "引数": { "f": "素体を採寸した outfit_templates.Fit" },
#   "戻り値": { "width": "左右幅の列", "depth": "前後幅の列", "arm_r": "腕の平均の半径 (測れなければ None)" }
# }
def _girth(f):
    width, depth = [], []
    # 胴の左右幅と前後幅を、高さごとに両側へ光線を飛ばして測る
    for ref in REF_GIRTH_Z:
        c = Vector((0, f.cy, T.interp(ref, REF_ZS, f.zs)))
        for out, axis in ((width, Vector((1, 0, 0))), (depth, Vector((0, 1, 0)))):
            r = [f._ray(f.torso, c, axis * side, 0.3) for side in (1, -1)]
            out.append(sum(r) if all(x and x > 0.01 for x in r) else None)     # 開いた所は測れない
    radii = []
    # 左右の腕の 2 か所で 4 方向の半径を測り、平均する
    for s, side in ((1, "L"), (-1, "R")):
        pts = [f.arm.data.bones["J_Bip_%s_%s" % (side, n)].head_local for n in ("UpperArm", "LowerArm", "Hand")]
        tree = f.arms[1 if pts[0].x > 0 else -1]
        for a, b in zip(pts, pts[1:]):
            c = (a + b) / 2
            for d in (Vector((0, 1, 0)), Vector((0, -1, 0)), Vector((0, 0, 1)), Vector((0, 0, -1))):
                r = f._ray(tree, c, d, 0.12)
                if r and r > 0.008:
                    radii.append(r)
    return width, depth, sum(radii) / len(radii) if radii else None


# {
#   "責務": { "_warp_maker": "基準の素体の座標を着る体の座標へ移す関数と、その逆の関数を作る" },
#   "処理": ["採寸値の比を出す", "胴は高さと太さ、腕は軸に沿って移す関数を作る", "逆向きは繰り返し計算で求める"],
#   "引数": { "f": "素体を採寸した outfit_templates.Fit" },
#   "戻り値": { "warp": "基準→着る体", "unwarp": "着る体→基準" }
# }
def _warp_maker(f):
    width, depth, arm_r = _girth(f)
    # 基準との比を 0.7〜1.5 に抑える
    ratio = lambda got, ref: [min(max(a / b, 0.7), 1.5) if a else 1.0 for a, b in zip(got, ref)]
    sx, sy = ratio(width, REF_WIDTH), ratio(depth, REF_DEPTH)
    g = min(max(arm_r / REF_ARM_R, 0.7), 1.5) if arm_r else 1.0
    # 着る体の腕の軸の位置
    head = lambda n: f.arm.data.bones["J_Bip_R_" + n].head_local
    bones = [head(n) for n in ("UpperArm", "LowerArm", "Hand")]
    ay = [bones[0].y] + [b.y for b in bones] + [bones[-1].y]
    az = [bones[0].z] + [b.z for b in bones] + [bones[-1].z]

    # {
    #   "責務": { "warp": "基準の素体の座標の 1 点を着る体の座標へ移す" },
    #   "処理": ["胴としての位置を求める", "腕の範囲なら腕の軸に沿った位置と混ぜる"],
    #   "引数": { "p": "基準の素体の座標の点" },
    #   "戻り値": { "q": "着る体の座標の点" }
    # }
    def warp(p):
        # 高さは区間ごとに移し、横と前後は胴の比で伸び縮み
        z = T.interp(p.z, REF_ZS, f.zs)
        q = Vector((p.x * float(np.interp(p.z, REF_GIRTH_Z, sx)),
                    f.cy + (p.y - REF_CY) * float(np.interp(p.z, REF_GIRTH_Z, sy)), z))
        # 腕の部分は腕の軸を基準に移す
        k = sstep((abs(p.x) - 0.09) / 0.085) * sstep((p.z - 1.20) / 0.08)        # 腕である度合い
        if k > 0:
            a = abs(p.x)
            arm = Vector((math.copysign(T.interp(a, REF_ARM_X, f.arm_x), p.x),
                          T.interp(a, REF_ARM_X, ay) + (p.y - T.interp(a, REF_ARM_X, REF_ARM_Y)) * g,
                          T.interp(a, REF_ARM_X, az) + (p.z - T.interp(a, REF_ARM_X, REF_ARM_Z)) * g))
            q = q.lerp(arm, k)
        return q

    # {
    #   "責務": { "unwarp": "着る体の座標の 1 点を基準の素体の座標へ戻す" },
    #   "処理": ["移した結果とのずれを引く計算を繰り返す"],
    #   "引数": { "q": "着る体の座標の点" },
    #   "戻り値": { "p": "基準の素体の座標の点" }
    # }
    def unwarp(q):
        p = q.copy()
        # 逆の式は無いので、ずれを足し戻すのを繰り返して求める
        for _ in range(12):
            p += q - warp(p)
        return p

    return warp, unwarp


# {
#   "責務": { "_design_body": "着る体を基準の素体の座標へ移した、作業用の複製を作る" },
#   "処理": ["体を複製して骨以外の変形を外す", "全頂点を基準の座標へ戻す"],
#   "引数": { "body": "着る体 (こちらは変更しない)", "unwarp": "着る体→基準の関数" },
#   "戻り値": { "proxy": "服を作る間だけ使う複製 (使い終わったら消す)" }
# }
def _design_body(body, unwarp):
    # 体を複製し、各頂点を基準の座標へ戻す
    proxy = body.copy()
    proxy.data = body.data.copy()
    bpy.context.scene.collection.objects.link(proxy)
    for m in list(proxy.modifiers):
        if m.type != "ARMATURE":                        # 覆いのマスクや輪郭線は服に写さない
            proxy.modifiers.remove(m)
    if proxy.data.shape_keys:
        proxy.shape_key_clear()
    for v in proxy.data.vertices:
        v.co = unwarp(v.co)
    proxy.data.update()
    return proxy


# {
#   "責務": { "_chin": "あご先の高さを基準の素体の座標で返す" },
#   "処理": ["顔を探す", "あご先の高さを基準の座標へ戻す"],
#   "引数": { "f": "衣装作成の文脈", "unwarp": "着る体→基準の関数" },
#   "戻り値": { "z": "あご先の高さ (顔が無ければ基準の素体の値)" }
# }
def _chin(f, unwarp):
    # 顔のメッシュを探し、無ければ 1.46 を使う
    face = next((o for o in f.arm.children if o.type == "MESH"
                 and any(m and "Face_00" in m.name for m in o.data.materials)), None)
    if face is None:
        return 1.46
    return unwarp(Vector((0, f.cy, V.chin_z(face)))).z


# {
#   "責務": { "_collect": "作った物を着る体に合わせて移し、部位名を付けて衣装に入れる" },
#   "処理": ["頂点を着る体の座標へ移す", "名前から部位を付ける", "衣装のコレクションへ移す"],
#   "引数": { "f": "衣装作成の文脈 (outfits.Ctx)", "objs": "作ったオブジェクト", "warp": "基準→着る体の関数" },
#   "戻り値": {}
# }
def _collect(f, objs, warp):
    # 頂点を移し、名前の先頭から部位を決めて、衣装の集まりへ入れ替える
    for o in sorted(objs, key=lambda o: o.name):
        for v in o.data.vertices:
            v.co = warp(v.co)
        o.data.update()
        o["part"] = next((part for head, part in PARTS if o.name.startswith(head)), "other")
        for c in list(o.users_collection):
            c.objects.unlink(o)
        f.coll.objects.link(o)


# {
#   "責務": { "build": "黒ドレス (身頃・襟・コルセット・スカート・袖) を着る体の採寸に合わせて組み立てる" },
#   "処理": ["体を採寸して移し方を決める", "基準の座標に直した体の複製の上に服を作る", "着る体に合わせて移して衣装に入れる", "複製を消す"],
#   "引数": { "f": "衣装作成の文脈 (outfits.Ctx)" },
#   "戻り値": {}
# }
def build(f):
    global V
    V = f.V                                             # 材質や部品を作る補助モジュール
    # 採寸、材質、作業用の体
    warp, unwarp = _warp_maker(f)
    M = mats()
    proxy = _design_body(f.body, unwarp)
    # 作る前の一覧を覚えて服を作り、増えた分だけを衣装に入れる
    before = set(bpy.data.objects)
    dress(f.arm, _chin(f, unwarp), proxy, M)
    sleeves(f.arm, proxy, M)
    _collect(f, set(bpy.data.objects) - before, warp)
    bpy.data.meshes.remove(proxy.data)                  # オブジェクトも一緒に消える
