# このファイルが何のコードか: MMD風アニメ素体・服・髪・顔テクスチャなどを Blender 上で作る部品 API
# 体型は BodyParams、材質は toon / outline、撮影は shoot / export_glb が中心
# Blender のアドオンとしても登録される (register / unregister)
"""MMD 風アニメ素体と部品の API (Blender 5.3 / Cycles CPU)。

最小の使い方::

    import mmd_base as mb
    mb.reset()                                   # 空のシーン
    b = mb.Body(height=1.50, pose=mb.A_POSE)    # 素体 (約6頭身)
    face = mb.face_texture("MyFace", iris=(40, 170, 230), mouth="open")
    head = mb.Head(b, face)                      # 顔テクスチャ付きの頭
    hair = mb.toon("Hair", (200, 170, 240), shadow=(160, 130, 215))
    mb.hair_cap(head, hair)                      # 頭を覆う下地の髪
    mb.strand([p0, p1, p2], 0.03, hair, center=head.center)   # 房を1本
    mb.shoot("out/front.png", "front")           # 撮影
    mb.export_glb("out/A.glb")

部品一覧 (詳しい引数は各 docstring)::

    reset(samples=24)                         toon(name, color, shadow, image, edge, band)
    face_texture(name, iris, mouth, ...)      Body(...) / BodyParams / Head(body, face)
    loft(name, rings, mat) / tube(name, points, radii, mat, rb, round_ends)
    hair_cap(head, mat, front, side, back)    strand(points, width, mat, center, wave, ...)
    frill(path, down, mat, length, waves)     ribbon(points, width, mat)
    bow(pos, size, mat) / heart(pos, size, mat)
    skin_layer(body, name, mat, z_bottom, z_top)   # 靴下・タイツ・水着・インナー
    outline(ob, width, color) / outline_all()
    group(name) / register_outfit / wear / undress / penetration / check
    shoot(path, view, size, target, frame) / side_by_side(paths, out) / export_glb(path)

    ob["line"] = 線の太さ(0で無し), ob["line_color"] = (r,g,b) で線を個別指定。

座標系: 単位 m。足裏が Z=0、正面は -Y、キャラ自身の右手側が -X (画面左)。
色はすべて 0-255 の sRGB タプル。メッシュはすべて原点置きのワールド座標。
体型は BodyParams (身長m + 各部の倍率) で指定する::

    b = mb.Body(height=1.42, head=1.05, hips=0.95, shin=0.9)
    b = mb.Body(mb.BodyParams(height=1.55, shoulder=1.08), pose=...)

服や髪の寸法は「基準座標」(身長1.50 / 頭0.245 / 倍率1.0) で書き、b.p(x,y,z) で
実寸へ変換する。胴や脚に沿う服は b.section / b.torso_point / b.torso_ring /
b.leg_tube / b.arm_point を使うと体型の変更に自動で追従する。
胴から離れた固定座標 (スカートの裾など) には b.params の倍率を掛ける。

素体は肌色一色のなめらかなマネキンで、服の下まで一体 (穴なし)。乳首などの
細部は作らない。服は別オブジェクトにし、衣装ごとのコレクション Outfit_<名前>
に入れて着せ替える。素体の形と色は衣装で変わらない。

    def build(body):            # body を受け取り、服のオブジェクトを作る関数
        ...
    mb.register_outfit("maid", build)
    mb.wear(body, "maid")       # 着る (他の衣装は非表示になる)
    mb.undress()                # 脱ぐ (非表示)。delete=True で削除

髪やアクセサリは mb.group("Hair") のように別コレクションへまとめる。
penetration(body, 服) で素体が服を突き抜けていないか数えられる。

単体で Blender のアドオンとして入れると、3Dビュー > サイドバー(N) > MMD から
体型を指定して素体を追加できる (追加後、左下のパネルで各項目を変更できる)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import contextlib
import json
import math
import os
from dataclasses import asdict, dataclass, fields

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

bl_info = {
    "name": "MMD Base",
    "author": "Claude",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "3Dビュー > サイドバー(N) > MMD",
    "category": "Mesh",
}

# 体型の各項目の (表示名, 既定, 下限)。下限はメッシュが壊れないためだけのもので上限はない。
PARAM_SPEC = {
    "height": ("身長 (m)", 1.50, 0.50),
    "head": ("頭の大きさ", 1.0, 0.30),
    "shoulder": ("肩幅", 1.0, 0.30),
    "underbust": ("胸 (アンダー)", 1.0, 0.30),
    "bust": ("胸 (トップ)", 1.0, 0.30),
    "waist": ("腰 (ウエスト)", 1.0, 0.30),
    "hips": ("おしり回り", 1.0, 0.30),
    "thigh_upper": ("腿 (付け根側)", 1.0, 0.30),
    "thigh_lower": ("腿 (膝側)", 1.0, 0.30),
    "shin": ("脛 (ふくらはぎ)", 1.0, 0.30),
    "foot": ("足のサイズ", 1.0, 0.30),
}
HEAD_MAX = 4.0      # これより大きいと頭が身長を超え、体が作れない


# {
# "責務": { "BodyParams": "素体の体型 (身長と各部の倍率) を保持する" },
# "フィールド": { "height": "身長 (m)", "head": "頭の大きさの倍率", "shoulder": "肩幅の倍率", "underbust": "胸 (アンダー) の倍率", "bust": "胸 (トップ) の倍率", "waist": "腰 (ウエスト) の倍率", "hips": "おしり回りの倍率", "thigh_upper": "腿 (付け根側) の倍率", "thigh_lower": "腿 (膝側) の倍率", "shin": "脛 (ふくらはぎ) の倍率", "foot": "足のサイズの倍率" }
# }
@dataclass
class BodyParams:
    """体型。height は m、他は基準を 1.0 とする倍率。

    underbust と bust は別々に指定でき、差を付けられる。腿は付け根側と膝側が別。
    上限はない (head だけは体が作れなくなるので HEAD_MAX まで)。下限は PARAM_SPEC。
    """
    height: float = 1.50
    head: float = 1.0
    shoulder: float = 1.0
    underbust: float = 1.0
    bust: float = 1.0
    waist: float = 1.0
    hips: float = 1.0
    thigh_upper: float = 1.0
    thigh_lower: float = 1.0
    shin: float = 1.0
    foot: float = 1.0

    # {
    # "責務": { "__post_init__": "生成直後に各値を下限以上に丸め、head は HEAD_MAX 以下に抑える" },
    # "処理": ["全フィールドを PARAM_SPEC の下限と比べて下限未満なら下限にする", "head を HEAD_MAX 以下にする"],
    # "引数": {},
    # "戻り値": []
    # }
    def __post_init__(self):
        for f in fields(self):
            setattr(self, f.name, float(max(getattr(self, f.name), PARAM_SPEC[f.name][2])))
        self.head = min(self.head, HEAD_MAX)

    # {
    # "責務": { "head_h": "頭の高さ (m) を身長と head 倍率から求める" },
    # "処理": ["基準の頭の高さに身長比と head 倍率を掛ける"],
    # "引数": {},
    # "戻り値": { "head_h": "頭の高さ (m)" }
    # }
    @property
    def head_h(self):
        """頭の高さ(m)。身長に比例し、head 倍率を掛ける。"""
        return REF_HEAD * self.height / REF_H * self.head


REF_H, REF_HEAD = 1.50, 0.245
REF_CHIN = REF_H - REF_HEAD          # 基準のあごの高さ (1.255)
TAU = math.tau


# ====================================================================
# 基本
# ====================================================================
# {
# "責務": { "reset": "空のシーンを作り、Cycles (CPU) と Standard 表示に設定する" },
# "処理": ["既定設定を読み直して空のシーンにする", "Cycles のデバイス・サンプル数・バウンス数などを設定する", "表示変換を Standard にする", "threads 指定があればスレッド数を固定する"],
# "引数": { "samples": "レンダリングのサンプル数", "threads": "使うスレッド数 (0 なら Blender の既定)" },
# "戻り値": []
# }
def reset(samples=24, threads=0):
    """空のシーンを作り、Cycles(CPU)・Standard 表示に設定する。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_denoising = False
    c.use_adaptive_sampling = True
    c.max_bounces = 2
    c.transparent_max_bounces = 96       # 輪郭線の透明面を何枚も抜けるため
    c.filter_width = 1.3
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    if threads:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = threads


# {
# "責務": { "lin": "sRGB 色 (0-255) をリニア色 (0-1) に変換する" },
# "処理": ["各成分を 255 で割って 0-1 にする", "sRGB のガンマ補正式でリニア値にする"],
# "引数": { "rgb": "sRGB の色タプル (0-255)" },
# "戻り値": { "rgb": "リニア色のタプル (0-1)" }
# }
def lin(rgb):
    """sRGB(0-255) -> リニア(0-1)。"""
    return tuple((v / 255 / 12.92) if v <= 10 else (((v / 255) + 0.055) / 1.055) ** 2.4 for v in rgb)


# {
# "責務": { "catmull": "制御点列を Catmull-Rom スプラインで n 点に補間する" },
# "処理": ["制御点の配列を作り、両端を外挿して延長する", "各区間の媒介変数 t を求めて補間式で点を計算する", "入力が数値なら float のリスト、ベクトルなら Vector のリストで返す"],
# "引数": { "pts": "制御点列 (数値または座標)", "n": "出力する点の数" },
# "戻り値": { "points": "補間後の点列" }
# }
def catmull(pts, n):
    """制御点列を Catmull-Rom で n 点に補間する。pts は数値でもベクトルでもよい。"""
    P = np.array([tuple(p) if hasattr(p, "__len__") else (p,) for p in pts], float)
    m = len(P)
    ext = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(n):
        t = i / (n - 1) * (m - 1)
        k = min(int(t), m - 2)
        f = t - k
        p0, p1, p2, p3 = ext[k:k + 4]
        out.append(0.5 * (2 * p1 + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3))
    out = np.array(out)
    if not hasattr(pts[0], "__len__"):
        return [float(v) for v in out[:, 0]]
    return [Vector(v) for v in out]


# {
# "責務": { "new_object": "頂点と面からメッシュオブジェクトを作り、現在のシーンに置く" },
# "処理": ["メッシュデータを作って頂点と面を流し込む", "recalc が真なら bmesh で面の法線を揃える", "smooth が真なら全面をスムーズシェードにする", "mat があればメッシュに材質を追加する", "オブジェクトを作ってシーンに link する"],
# "引数": { "name": "オブジェクト名", "verts": "頂点座標の列", "faces": "面 (頂点番号の列) の列", "mat": "付ける材質 (省略可)", "smooth": "スムーズシェードにするか", "recalc": "法線を揃えるか" },
# "戻り値": { "ob": "作成したオブジェクト" },
# "副作用": { "bpy.data": "メッシュとオブジェクトを新規作成する", "シーン": "オブジェクトをシーン直下に追加する" }
# }
def new_object(name, verts, faces, mat=None, smooth=True, recalc=True):
    """頂点と面からオブジェクトを作り、シーンに置く。"""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if recalc:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# {
# "責務": { "loft": "同じ点数の断面リングをつないで面を張り、オブジェクトにする" },
# "処理": ["各リングを連結して頂点列を作る", "隣り合うリングの間を四角形で張る", "cap が真なら両端に中心点を置いて扇形に閉じる", "new_object でオブジェクトにする"],
# "引数": { "name": "オブジェクト名", "rings": "断面の点列の配列 (各リングは同じ点数)", "mat": "材質 (省略可)", "cap": "両端を閉じるか", "closed": "リングを環状に閉じるか", "kw": "new_object へ渡す追加引数" },
# "戻り値": { "ob": "作成したオブジェクト" }
# }
def loft(name, rings, mat=None, cap=True, closed=True, **kw):
    """同じ点数の断面(リング)をつないで面を張る。cap=True で両端を閉じる。"""
    n = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        a, b = i * n, (i + 1) * n
        for k in range(n if closed else n - 1):
            j = (k + 1) % n
            faces.append((a + k, a + j, b + j, b + k))
    if cap and closed:
        for ring, start, rev in ((rings[0], 0, True), (rings[-1], (len(rings) - 1) * n, False)):
            c = len(verts)
            verts.append(sum((Vector(v) for v in ring), Vector()) / n)
            for k in range(n):
                j = (k + 1) % n
                f = (start + k, start + j, c)
                faces.append(f[::-1] if rev else f)
    return new_object(name, verts, faces, mat, **kw)


# {
# "責務": { "_frames": "経路の各点で接線と直交する2軸の基底を求める" },
# "処理": ["各点で前後の点から接線を求める", "前の軸を接線に直交させ、up に近い向きを保つ", "接線と軸Aの外積から軸Bを作る"],
# "引数": { "path": "経路上の点列", "up": "軸Aの基準にする上方向" },
# "戻り値": { "frames": "各点の (接線, 軸A, 軸B) のリスト" }
# }
def _frames(path, up):
    """path の各点の (接線, 軸A, 軸B)。軸A は up に近い向きを保つ。"""
    out, prev = [], Vector(up)
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        a = prev - t * prev.dot(t)
        if a.length < 1e-6:
            a = t.orthogonal()
        a.normalize()
        prev = a
        out.append((t, a, t.cross(a).normalized()))
    return out


# {
# "責務": { "tube": "制御点に沿ったなめらかな管のオブジェクトを作る" },
# "処理": ["制御点を Catmull-Rom で細かく補間して経路にする", "経路ごとの基底を求め、半径に応じた円形リングを並べる", "round_ends が真なら両端に半球状のリングを足す", "loft で面を張ってオブジェクトにする"],
# "引数": { "name": "オブジェクト名", "points": "制御点", "ra": "up 方向の半径 (数値か制御点ごとの列)", "mat": "材質 (省略可)", "rb": "直交方向の半径 (省略時は ra と同じ)", "segs": "断面の分割数", "n": "経路の点数 (省略時は制御点数から決める)", "up": "断面の基準方向", "cap": "両端を閉じるか", "round_ends": "両端を半球状にするか" },
# "戻り値": { "ob": "作成したオブジェクト" }
# }
def tube(name, points, ra, mat=None, rb=None, segs=20, n=None, up=(1, 0, 0), cap=True,
         round_ends=False):
    """なめらかな管。points: 制御点, ra/rb: 半径(数値か制御点ごとの列)。

    ra は断面の up 方向、rb はそれに直交する方向の半径 (省略時 ra と同じ)。
    """
    n = n or max(8, len(points) * 8)
    path = catmull([Vector(p) for p in points], n)
    rad = lambda r: catmull(list(r), n) if hasattr(r, "__len__") else [r] * n
    A, B = rad(ra), rad(ra if rb is None else rb)
    rings = []
    for p, (t, a, b), x, y in zip(path, _frames(path, up), A, B):
        rings.append([p + a * (max(x, 0) * math.cos(TAU * k / segs))
                      + b * (max(y, 0) * math.sin(TAU * k / segs)) for k in range(segs)])
    if round_ends:                                   # 両端を半球状にする
        for end, step in ((0, -1), (-1, 1)):
            p, ring = path[end], rings[end]
            t = (path[-1] - path[-2] if end else path[1] - path[0]).normalized() * step
            r = min(A[end], B[end])
            extra = [[p + (v - p) * math.cos(a) + t * (r * math.sin(a)) for v in ring]
                     for a in (0.45, 0.9, 1.3)]
            rings = rings + extra if end else extra[::-1] + rings
    return loft(name, rings, mat, cap)


# {
# "責務": { "apply_solidify": "薄い面に Solidify モディファイアで厚みを付ける" },
# "処理": ["Solidify モディファイアを追加する", "厚みとオフセットを設定する"],
# "引数": { "ob": "対象オブジェクト", "thickness": "厚み", "offset": "オフセット" },
# "戻り値": { "ob": "同じオブジェクト" }
# }
def apply_solidify(ob, thickness, offset=0.0):
    """薄い面に厚みを付ける (モディファイアのまま)。"""
    m = ob.modifiers.new("Thick", "SOLIDIFY")
    m.thickness = thickness
    m.offset = offset
    return ob


# ====================================================================
# 材質 (トゥーン / 輪郭線)
# ====================================================================
LIGHT = Vector((-0.45, 0.55, 0.70)).normalized()   # カメラ空間の光 (左上手前)


# {
# "責務": { "_math_node": "材質ノードに Math ノードを足して出力ソケットを返す" },
# "処理": ["指定した演算の Math ノードを作る", "数値の入力は既定値にし、ソケットの入力は接続する"],
# "引数": { "nt": "ノードツリー", "op": "演算名", "a": "1番目の入力 (数値またはソケット)", "b": "2番目の入力 (省略可)" },
# "戻り値": { "output": "出力ソケット" }
# }
def _math_node(nt, op, a, b=None):
    nd = nt.nodes.new("ShaderNodeMath")
    nd.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        # 数値は直接入れ、ソケットは線で繋ぐ
        if isinstance(v, (int, float)):
            nd.inputs[i].default_value = v
        else:
            nt.links.new(v, nd.inputs[i])
    return nd.outputs[0]


# {
# "責務": { "_mix_node": "材質ノードに色の Mix ノードを足してカラー出力を返す" },
# "処理": ["RGBA 型の Mix ノードを作る", "係数と2色を数値・色・ソケットに応じて設定または接続する"],
# "引数": { "nt": "ノードツリー", "fac": "混合係数", "a": "1つ目の色", "b": "2つ目の色", "mode": "ブレンドモード名" },
# "戻り値": { "output": "カラー出力ソケット" }
# }
def _mix_node(nt, fac, a, b, mode="MIX"):
    nd = nt.nodes.new("ShaderNodeMix")
    nd.data_type = "RGBA"
    nd.blend_type = mode
    # 入力 0 が係数、6 と 7 が色の A/B
    for sock, v in ((nd.inputs[0], fac), (nd.inputs[6], a), (nd.inputs[7], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = (*v, 1)
        else:
            nt.links.new(v, sock)
    return nd.outputs[2]


# {
# "責務": { "_new_node_material": "ノードが空の新しい材質を作る" },
# "処理": ["材質を作る", "ノードを有効にして既定のノードを消す"],
# "引数": { "name": "材質名" },
# "戻り値": { "m": "作った材質" }
# }
def _new_node_material(name):
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


# {
# "責務": { "_light_factor": "面の向きから明部(1)か影(0)かを決めるノードを作る" },
# "処理": ["法線をカメラ空間へ変換する", "光の方向との内積を取る", "境目の前後を SmoothStep で 0..1 にする"],
# "引数": { "nt": "ノードツリー", "edge": "影の境目の位置", "soft": "境目のぼかし幅" },
# "戻り値": ["ジオメトリノード", "明部の割合を出す Map Range ノード"]
# }
def _light_factor(nt, edge, soft):
    N, L = nt.nodes.new, nt.links.new
    geo = N("ShaderNodeNewGeometry")
    vt = N("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    L(geo.outputs["Normal"], vt.inputs[0])
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    L(vt.outputs[0], dot.inputs[0])
    # シェーダのカメラ空間は +Z が画面奥
    dot.inputs[1].default_value = (LIGHT.x, LIGHT.y, -LIGHT.z)
    mr = N("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    L(dot.outputs["Value"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value = edge - soft
    mr.inputs["From Max"].default_value = edge + soft
    return geo, mr


# {
# "責務": { "_tone_colors": "明部と影部の色 (固定色またはテクスチャ由来) を用意する" },
# "処理": ["画像があればテクスチャを明部にし、影色との比率を掛けて影部を作る", "画像が無ければ2色をリニア色にする"],
# "引数": { "nt": "ノードツリー", "color": "明部の色", "shadow": "影の色", "image": "テクスチャ画像 (省略可)" },
# "戻り値": ["明部の色またはソケット", "影部の色またはソケット"]
# }
def _tone_colors(nt, color, shadow, image):
    if not image:
        return lin(color), lin(shadow)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.extension = "EXTEND"
    lit = tex.outputs["Color"]
    # 影はテクスチャ色に「影色 / 明部色」を掛けて作る
    ratio = tuple(a / max(b, 1e-4) for a, b in zip(lin(shadow), lin(color)))
    return lit, _mix_node(nt, 1.0, lit, ratio, "MULTIPLY")


# {
# "責務": { "_angel_ring": "髪の天使の輪 (ぎざぎざの明るい帯) を色に重ねる" },
# "処理": ["X 座標の正弦で帯の中心を波打たせる", "帯の内側かつ明部の所へ輪の色を混ぜる"],
# "引数": { "nt": "ノードツリー", "geo": "ジオメトリノード", "col": "下地の色ソケット", "lit_fac": "明部の割合ソケット", "band": "(Z高さ, 半幅, 色)" },
# "戻り値": { "col": "帯を重ねた色ソケット" }
# }
def _angel_ring(nt, geo, col, lit_fac, band):
    z0, half, hcol = band
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    wave = _math_node(nt, "SINE", _math_node(nt, "MULTIPLY", sep.outputs["X"], 230))
    zig = _math_node(nt, "MULTIPLY", wave, half * 0.9)
    offset = _math_node(nt, "SUBTRACT", _math_node(nt, "SUBTRACT", sep.outputs["Z"], z0), zig)
    inside = _math_node(nt, "LESS_THAN", _math_node(nt, "ABSOLUTE", offset), half)
    return _mix_node(nt, _math_node(nt, "MULTIPLY", inside, lit_fac), col, lin(hcol))


# {
# "責務": { "_emit_output": "色を発光シェーダにして材質の出力へ繋ぐ" },
# "処理": ["Emission ノードを作る", "出力ノードへ接続する"],
# "引数": { "nt": "ノードツリー", "col": "最終的な色ソケット" },
# "戻り値": []
# }
def _emit_output(nt, col):
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col, em.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs["Surface"])


# {
# "責務": { "toon": "2階調のトゥーン材質を作る (発光シェーダなので照明は不要)" },
# "処理": ["同名の材質があれば再利用する", "影色が無ければ明部色から作る", "明暗の割合を作る", "明部と影部の色を混ぜる", "指定があれば天使の輪を重ねる", "出力へ繋ぎ、基準色を材質に記録する"],
# "引数": { "name": "材質名", "color": "明部の色", "shadow": "影の色 (省略時は自動)", "image": "テクスチャ画像 (省略可)", "edge": "影の境目の位置 (小さいほど影が少ない)", "soft": "影の境目のぼかし幅", "band": "天使の輪 (Z高さ, 半幅, 色) (省略可)" },
# "戻り値": { "m": "作成または既存のトゥーン材質" }
# }
def toon(name, color=(255, 255, 255), shadow=None, image=None, edge=0.12, soft=0.05,
         band=None):
    """2階調のトゥーン材質 (発光シェーダなので照明不要・ノイズなし)。

    color/shadow: 明部と影の色。shadow 省略時は自動。image: テクスチャを使う場合。
    edge: 影の境目 (小さいほど影が少ない。顔は -0.35 程度)。
    band: 髪の天使の輪。(Z高さ, 半幅, 色)。
    """
    old = bpy.data.materials.get(name)
    if old and old.get("base_rgb"):
        return old
    if shadow is None:
        shadow = (int(color[0] * 0.84), int(color[1] * 0.76), int(color[2] * 0.86))
    m = _new_node_material(name)
    nt = m.node_tree
    geo, mr = _light_factor(nt, edge, soft)
    lit, dark = _tone_colors(nt, color, shadow, image)
    col = _mix_node(nt, mr.outputs[0], dark, lit)
    if band:
        col = _angel_ring(nt, geo, col, mr.outputs[0], band)
    _emit_output(nt, col)
    # 後から影色違いの材質や GLB 用の材質を作れるように色を残す
    m["base_rgb"] = list(color)
    m["shadow_rgb"] = list(shadow)
    m.diffuse_color = (*lin(color), 1)
    return m


# {
# "責務": { "_shade": "既存のトゥーン材質の影色を明部へ寄せた新しい材質を作る" },
# "処理": ["元材質の明部色と影色を取り出す", "depth の割合で影色へ寄せる", "接尾語付きの材質を作る"],
# "引数": { "mat": "元のトゥーン材質", "suffix": "材質名に付ける接尾語", "depth": "影色へ寄せる割合" },
# "戻り値": { "m": "作成した材質" }
# }
def _shade(mat, suffix, depth=1.0):
    """mat の影色を明部にした材質 (しわや毛の筋の描き込み用)。depth: 影色へ寄せる割合。"""
    base = tuple(mat.get("base_rgb", (200, 200, 200)))
    dark = tuple(mat.get("shadow_rgb", base))
    col = tuple(int(a + (b - a) * depth) for a, b in zip(base, dark))
    return toon(mat.name + suffix, col, tuple(int(v * 0.88) for v in dark))


# {
# "責務": { "outline_material": "輪郭線用の材質を作る。裏面だけ線色が出て表面は透明になる" },
# "処理": ["色から名前を決め、既存ならそれを返す", "裏面判定で線色と透明を混ぜるノードを組む", "裏面カリングを有効にする"],
# "引数": { "color": "線の色" },
# "戻り値": { "m": "輪郭線用の材質" }
# }
def outline_material(color=(92, 58, 92)):
    """裏返しハル用の線の材質。手前側(裏面)は透明になる。"""
    name = "Line_%02X%02X%02X" % tuple(color)
    if bpy.data.materials.get(name):
        return bpy.data.materials[name]
    m = _new_node_material(name)
    nt = m.node_tree
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*lin(color), 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    # Backfacing が 0 なら線色、1 なら透明
    nt.links.new(geo.outputs["Backfacing"], mx.inputs[0])
    nt.links.new(em.outputs[0], mx.inputs[1])
    nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    m.use_backface_culling = True
    return m


# {
# "責務": { "outline": "裏返しハルの Solidify で輪郭線をオブジェクトに付ける" },
# "処理": ["輪郭線の材質を材質スロットに追加する", "法線を反転した Solidify を付ける", "材質オフセットを合わせる"],
# "引数": { "ob": "対象オブジェクト", "width": "線の太さ", "color": "線の色" },
# "戻り値": { "ob": "同じオブジェクト" }
# }
def outline(ob, width=0.0014, color=(92, 58, 92)):
    """輪郭線(裏返しハル)を付ける。toon 材質を付けた後で呼ぶ。"""
    mat = outline_material(color)
    n = len(ob.data.materials)
    ob.data.materials.append(mat)
    m = ob.modifiers.new("Outline", "SOLIDIFY")
    m.thickness = width
    m.offset = 1.0
    m.use_flip_normals = True
    m.use_even_offset = False
    m.use_rim = False
    # 殻の面には末尾に足した線の材質を使う
    m.material_offset = n
    m.material_offset_rim = n
    return ob


# {
# "責務": { "outline_all": "輪郭線がまだ無いメッシュ全てに輪郭線を付ける" },
# "処理": ["メッシュ以外と輪郭線があるものを飛ばす", "ob['line'] と ob['line_color'] の個別指定を反映して線を付ける"],
# "引数": { "width": "既定の線の太さ", "color": "既定の線の色" },
# "戻り値": []
# }
def outline_all(width=0.0014, color=(92, 58, 92)):
    """まだ輪郭線の無い全メッシュに線を付ける。ob["line"]=幅 で個別指定(0で無し)。"""
    for ob in bpy.context.scene.collection.all_objects:
        if ob.type != "MESH" or "Outline" in ob.modifiers:
            continue
        w = ob.get("line", width)
        if w > 0:
            col = tuple(ob["line_color"]) if "line_color" in ob else color
            outline(ob, w, col)


# ====================================================================
# 顔テクスチャ
# ====================================================================
# {
# "責務": { "_Canvas": "顔テクスチャを頭の単位の座標で塗るキャンバス" },
# "フィールド": { "n": "内部の画素数 (出力の2倍)", "s": "頭の単位あたりの画素数", "a": "RGB の画素配列" }
# }
class _Canvas:
    """頭の単位(頭の高さ=1)で描くキャンバス。X:-0.45..0.45, Z:0..0.9。"""
    # {
    # "責務": { "__init__": "背景色で塗ったキャンバスを作る" },
    # "処理": ["出力の2倍の解像度の配列を確保する", "背景色で埋める"],
    # "引数": { "size": "出力画像の1辺の画素数", "bg": "背景色" },
    # "戻り値": []
    # }
    def __init__(self, size, bg):
        self.n = size * 2
        self.s = self.n / 0.9
        self.a = np.empty((self.n, self.n, 3), np.float32)
        self.a[:] = np.array(bg, np.float32) / 255

    # {
    # "責務": { "_box": "指定の矩形を覆う画素範囲と各画素の座標を返す" },
    # "処理": ["矩形を画素の添字に変換して少し広げる", "画素中心の座標格子を作る"],
    # "引数": { "x0": "左端", "z0": "下端", "x1": "右端", "z1": "上端" },
    # "戻り値": ["配列のスライス", "X 座標の格子", "Z 座標の格子"]
    # }
    def _box(self, x0, z0, x1, z1):
        s, n = self.s, self.n
        i0 = max(int((x0 + 0.45) * s) - 2, 0)
        i1 = min(int((x1 + 0.45) * s) + 3, n)
        j0 = max(int(z0 * s) - 2, 0)
        j1 = min(int(z1 * s) + 3, n)
        X = (np.arange(i0, i1) + 0.5) / s - 0.45
        Z = (np.arange(j0, j1) + 0.5) / s
        X, Z = np.meshgrid(X, Z)
        return (slice(j0, j1), slice(i0, i1)), X, Z

    # {
    # "責務": { "blend": "被覆率に応じて色を重ねる" },
    # "処理": ["被覆率を 0..1 にする", "下地と色を線形に混ぜる"],
    # "引数": { "sl": "対象範囲のスライス", "cov": "画素ごとの被覆率", "color": "色" },
    # "戻り値": []
    # }
    def blend(self, sl, cov, color):
        col = np.asarray(color, np.float32) / 255
        cov = np.clip(cov, 0, 1).astype(np.float32)[..., None]
        self.a[sl] = self.a[sl] * (1 - cov) + col * cov

    # {
    # "責務": { "poly": "多角形を塗る" },
    # "処理": ["内側の画素を求める", "clip があれば共通部分にする", "grad があれば縦のグラデーションにする", "色を重ねる"],
    # "引数": { "pts": "頂点列", "color": "色", "alpha": "不透明度", "clip": "切り抜き用の多角形", "grad": "(下の色, 上の色)" },
    # "戻り値": []
    # }
    def poly(self, pts, color, alpha=1.0, clip=None, grad=None):
        """多角形を塗る。grad=(下の色, 上の色)。clip=別の多角形の内側だけ。"""
        P = np.array(pts, float)
        sl, X, Z = self._box(*P.min(0), *P.max(0))
        m = _inside(X, Z, P)
        if clip is not None:
            m &= _inside(X, Z, np.array(clip, float))
        if grad:
            t = np.clip((Z - P[:, 1].min()) / max(np.ptp(P[:, 1]), 1e-6), 0, 1)[..., None]
            color = np.array(grad[0]) * (1 - t) + np.array(grad[1]) * t
        self.blend(sl, m * alpha, color)

    # {
    # "責務": { "soft": "ふちがぼけた楕円を塗る" },
    # "処理": ["中心からの正規化距離で濃さを決める", "clip があれば切り抜いて色を重ねる"],
    # "引数": { "cx": "中心 X", "cz": "中心 Z", "rx": "横半径", "rz": "縦半径", "color": "色", "alpha": "中心の濃さ", "clip": "切り抜き用の多角形" },
    # "戻り値": []
    # }
    def soft(self, cx, cz, rx, rz, color, alpha, clip=None):
        sl, X, Z = self._box(cx - rx, cz - rz, cx + rx, cz + rz)
        d = np.sqrt(((X - cx) / rx) ** 2 + ((Z - cz) / rz) ** 2)
        cov = np.clip(1 - d, 0, 1) ** 0.7 * alpha
        if clip is not None:
            cov = cov * _inside(X, Z, np.array(clip, float))
        self.blend(sl, cov, color)

    # {
    # "責務": { "stroke": "太さが変化する筆の線を引く" },
    # "処理": ["制御点と太さを曲線で補間する", "各区間からの距離で内側を求める", "色を重ねる"],
    # "引数": { "pts": "制御点", "widths": "太さ (一定値または制御点ごと)", "color": "色", "alpha": "不透明度", "n": "分割数" },
    # "戻り値": []
    # }
    def stroke(self, pts, widths, color, alpha=1.0, n=40):
        """太さが変化する線。widths は制御点ごと(両端を細くすると筆の線)。"""
        P = np.array([tuple(v) for v in catmull([Vector((x, z, 0)) for x, z in pts], n)])[:, :2]
        W = np.array(catmull(list(widths), n)) if hasattr(widths, "__len__") else np.full(n, widths)
        pad = W.max()
        sl, X, Z = self._box(*(P.min(0) - pad), *(P.max(0) + pad))
        best = np.full(X.shape, -1.0)
        # 区間ごとに「線の半幅 - 距離」の最大値を取る
        for k in range(n - 1):
            a, b = P[k], P[k + 1]
            d = b - a
            t = np.clip(((X - a[0]) * d[0] + (Z - a[1]) * d[1]) / max(d @ d, 1e-12), 0, 1)
            dist = np.hypot(X - a[0] - t * d[0], Z - a[1] - t * d[1])
            best = np.maximum(best, (W[k] * (1 - t) + W[k + 1] * t) / 2 - dist)
        self.blend(sl, (best > 0) * alpha, color)

    # {
    # "責務": { "image": "キャンバスを縮小して Blender の画像にする" },
    # "処理": ["2x2 を平均して半分にする", "画像を作って画素を入れ、パックする"],
    # "引数": { "name": "画像名" },
    # "戻り値": { "img": "作った画像" }
    # }
    def image(self, name):
        a = (self.a[0::2, 0::2] + self.a[1::2, 0::2] + self.a[0::2, 1::2] + self.a[1::2, 1::2]) / 4
        n = self.n // 2
        rgba = np.ones((n, n, 4), np.float32)
        rgba[..., :3] = a
        img = bpy.data.images.new(name, n, n, alpha=True)
        img.pixels.foreach_set(rgba.ravel())
        img.pack()
        return img


# {
# "責務": { "_inside": "格子の各点が多角形の内側かを判定する" },
# "処理": ["各辺と水平線の交差回数の偶奇を数える"],
# "引数": { "X": "X 座標の格子", "Z": "Z 座標の格子", "P": "多角形の頂点配列" },
# "戻り値": { "m": "内側が True の配列" }
# }
def _inside(X, Z, P):
    m = np.zeros(X.shape, bool)
    for (x0, z0), (x1, z1) in zip(P, np.roll(P, -1, axis=0)):
        if z0 == z1:
            continue
        m ^= ((z0 > Z) != (z1 > Z)) & (X < (x1 - x0) * (Z - z0) / (z1 - z0) + x0)
    return m


# {
# "責務": { "_ell": "楕円の頂点列を作る" },
# "処理": ["角度を等分して点を並べる"],
# "引数": { "cx": "中心 X", "cz": "中心 Z", "rx": "横半径", "rz": "縦半径", "n": "点数" },
# "戻り値": { "pts": "頂点列" }
# }
def _ell(cx, cz, rx, rz, n=60):
    return [(cx + rx * math.cos(TAU * k / n), cz + rz * math.sin(TAU * k / n)) for k in range(n)]


# {
# "責務": { "_heart2d": "ハート形の頂点列を作る" },
# "処理": ["ハート曲線の式で点を並べて半幅 r に縮める"],
# "引数": { "cx": "中心 X", "cz": "中心 Z", "r": "半幅", "n": "点数" },
# "戻り値": { "out": "頂点列" }
# }
def _heart2d(cx, cz, r, n=40):
    out = []
    for k in range(n):
        t = TAU * k / n
        x = 16 * math.sin(t) ** 3
        z = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        out.append((cx + x / 16 * r, cz + z / 16 * r))
    return out


# {
# "責務": { "_curve": "2次元の制御点をなめらかな曲線にする" },
# "処理": ["catmull で補間して (x, z) にする"],
# "引数": { "pts": "制御点", "n": "分割数" },
# "戻り値": { "pts": "曲線上の点列" }
# }
def _curve(pts, n=30):
    return [(v.x, v.y) for v in catmull([Vector((x, z, 0)) for x, z in pts], n)]


# {
# "責務": { "_paint_bang_shadow": "前髪が額に落とす影を描く" },
# "処理": ["ぎざぎざの下端を持つ多角形を塗る"],
# "引数": { "c": "キャンバス", "shade": "影の色" },
# "戻り値": []
# }
def _paint_bang_shadow(c, shade):
    c.poly([(-0.45, 0.9), (-0.45, 0.50), (-0.30, 0.60), (-0.2, 0.555), (-0.12, 0.61), (-0.02, 0.535),
            (0.07, 0.61), (0.17, 0.56), (0.28, 0.61), (0.45, 0.50), (0.45, 0.9)], shade, 0.75)


# {
# "責務": { "_eye_mapper": "片目の局所座標を顔の座標へ変換する関数を作る" },
# "処理": ["目の中心と倍率、たれ目の傾きを閉じ込めた関数を返す"],
# "引数": { "side": "左右 (-1 か 1)", "cx": "目の中心 X", "cz": "目の中心 Z", "k": "目の倍率", "tareme": "目尻の下げ量" },
# "戻り値": { "q": "(u, v) を顔の座標にする関数" }
# }
def _eye_mapper(side, cx, cz, k, tareme):
    # {
    # "責務": { "q": "片目の局所座標を顔の座標にする" },
    # "処理": ["目尻側ほど高さをずらす", "左右を反転して倍率を掛ける"],
    # "引数": { "u": "外側(目尻)が正の横位置", "v": "縦位置" },
    # "戻り値": { "point": "(x, z)" }
    # }
    def q(u, v):
        lift = -tareme * max(u, 0) / 0.11
        return (cx + side * u * k, cz + (v + lift) * k)

    return q


# {
# "責務": { "_paint_eye_white": "白目と上まぶたの影を描く" },
# "処理": ["上下の曲線から目の輪郭を作る", "白目を塗る", "上側に影を入れる"],
# "引数": { "c": "キャンバス", "q": "目の座標変換", "k": "目の倍率" },
# "戻り値": { "eye": "目の輪郭の頂点列" }
# }
def _paint_eye_white(c, q, k):
    up = _curve([q(-0.098, 0.022), q(-0.070, 0.078), q(-0.010, 0.106), q(0.060, 0.094),
                 q(0.108, 0.048)])
    low = _curve([q(0.108, 0.048), q(0.090, -0.040), q(0.040, -0.092), q(-0.030, -0.095),
                  q(-0.075, -0.060), q(-0.098, 0.022)])
    eye = up + low
    c.poly(eye, (255, 253, 252))
    c.soft(*q(0.0, 0.10), 0.16 * k, 0.07 * k, (170, 160, 205), 0.9, clip=eye)
    return eye


# {
# "責務": { "_paint_iris": "瞳 (ふち・虹彩・反射光・瞳孔・上の影) を描く" },
# "処理": ["まつ毛色のふちを塗る", "虹彩をグラデーションで塗る", "下側の明るみと瞳孔と上の影を重ねる"],
# "引数": { "c": "キャンバス", "eye": "目の輪郭", "center": "瞳の中心", "k": "目の倍率", "iris": "下側の色", "iris_top": "上側の色", "lash": "まつ毛の色" },
# "戻り値": []
# }
def _paint_iris(c, eye, center, k, iris, iris_top, lash):
    ix, iz = center
    rx, rz = 0.076 * k, 0.103 * k
    c.poly(_ell(ix, iz, rx * 1.08, rz * 1.05), lash, clip=eye)
    c.poly(_ell(ix, iz, rx * 0.93, rz * 0.94), iris, clip=eye,
           grad=(iris, iris_top))
    c.soft(ix, iz - rz * 0.55, rx * 0.9, rz * 0.45,
           tuple(min(255, int(v * 0.5 + 135)) for v in iris), 0.95, clip=eye)
    c.poly(_ell(ix, iz + 0.004, rx * 0.40, rz * 0.45), tuple(v // 3 for v in iris_top),
           clip=eye)
    c.soft(ix, iz + rz * 0.75, rx * 1.3, rz * 0.6, (28, 24, 70), 0.85, clip=eye)


# {
# "責務": { "_paint_highlight": "瞳のハイライトを描く" },
# "処理": ["大小の白い点を打つ", "指定があればハートを描く", "小さい青白い点を打つ"],
# "引数": { "c": "キャンバス", "eye": "目の輪郭", "center": "瞳の中心", "k": "目の倍率", "highlight": "\"heart\" か None" },
# "戻り値": []
# }
def _paint_highlight(c, eye, center, k, highlight):
    ix, iz = center
    # ハイライト (左右とも同じ向き)
    c.poly(_ell(ix - 0.030 * k, iz + 0.042 * k, 0.025 * k, 0.029 * k), (255, 255, 255))
    c.poly(_ell(ix + 0.032 * k, iz - 0.046 * k, 0.012 * k, 0.012 * k), (255, 255, 255))
    if highlight == "heart":
        c.poly(_heart2d(ix + 0.016 * k, iz + 0.018 * k, 0.019 * k), (255, 130, 185), clip=eye)
    c.poly(_ell(ix - 0.038 * k, iz - 0.035 * k, 0.006 * k, 0.006 * k), (225, 250, 255))


# {
# "責務": { "_paint_lashes": "上まつ毛・目尻のはね・下まつ毛・二重の線を描く" },
# "処理": ["太さの変わる線を順に引く"],
# "引数": { "c": "キャンバス", "q": "目の座標変換", "lash": "まつ毛の色" },
# "戻り値": []
# }
def _paint_lashes(c, q, lash):
    c.stroke([q(-0.102, 0.018), q(-0.070, 0.082), q(-0.010, 0.110), q(0.062, 0.098),
              q(0.112, 0.050)], [0.008, 0.022, 0.030, 0.031, 0.020], lash)
    c.stroke([q(0.075, 0.090), q(0.115, 0.062), q(0.138, 0.028)], [0.024, 0.016, 0.001], lash)
    c.stroke([q(0.095, 0.082), q(0.132, 0.078), q(0.148, 0.072)], [0.012, 0.007, 0.001], lash)
    c.stroke([q(0.025, -0.099), q(0.070, -0.078), q(0.093, -0.040)], [0.001, 0.009, 0.002], lash)
    # 二重まぶたの線
    c.stroke([q(-0.055, 0.135), q(0.000, 0.147), q(0.060, 0.134)], [0.001, 0.007, 0.001],
             (176, 112, 112))


# {
# "責務": { "_paint_brow": "眉を描く" },
# "処理": ["目の上に太さの変わる線を引く"],
# "引数": { "c": "キャンバス", "q": "目の座標変換", "brow": "眉の色" },
# "戻り値": []
# }
def _paint_brow(c, q, brow):
    c.stroke([q(-0.070, 0.180), q(0.005, 0.198), q(0.090, 0.178)], [0.005, 0.012, 0.003], brow)


# {
# "責務": { "_paint_blush": "片側の頬の赤みと斜線を描く" },
# "処理": ["ぼかした楕円を塗る", "短い斜線を3本引く"],
# "引数": { "c": "キャンバス", "bx": "頬の中心 X", "bz": "頬の中心 Z", "blush": "濃さ" },
# "戻り値": []
# }
def _paint_blush(c, bx, bz, blush):
    c.soft(bx, bz, 0.105, 0.052, (255, 128, 140), 0.55 * blush)
    for j in (-1, 0, 1):
        x = bx + j * 0.030
        c.stroke([(x - 0.008, bz - 0.020), (x + 0.010, bz + 0.018)],
                 [0.0045, 0.0045], (240, 112, 130), 0.75 * blush, n=8)


# {
# "責務": { "_paint_nose": "鼻を点のような影で描く" },
# "処理": ["短い線を引く"],
# "引数": { "c": "キャンバス" },
# "戻り値": []
# }
def _paint_nose(c):
    c.stroke([(0.000, 0.272), (0.007, 0.262), (0.004, 0.253)], [0.001, 0.008, 0.001],
             (214, 140, 130))


# {
# "責務": { "_paint_mouth_open": "開いた口を描く" },
# "処理": ["上下の曲線で口の形を作って塗る", "舌を塗る", "輪郭を引く"],
# "引数": { "c": "キャンバス", "m": "口の高さ", "line": "輪郭の色" },
# "戻り値": []
# }
def _paint_mouth_open(c, m, line):
    top = _curve([(-0.066, m + 0.022), (-0.03, m + 0.012), (0, m + 0.010), (0.03, m + 0.012),
                  (0.066, m + 0.022)])
    bot = _curve([(0.066, m + 0.022), (0.043, m - 0.028), (0, m - 0.052), (-0.043, m - 0.028),
                  (-0.066, m + 0.022)])
    shape = top + bot
    c.poly(shape, (186, 66, 90))
    c.poly(_ell(0, m - 0.052, 0.048, 0.033), (250, 134, 142), clip=shape)
    c.stroke(shape + [shape[0]], 0.0062, line, n=90)


# {
# "責務": { "_paint_mouth_cat": "猫口を描く" },
# "処理": ["左右2本の曲線を引く"],
# "引数": { "c": "キャンバス", "m": "口の高さ", "line": "線の色" },
# "戻り値": []
# }
def _paint_mouth_cat(c, m, line):
    c.stroke([(-0.055, m + 0.015), (-0.028, m - 0.005), (0, m + 0.012)], [0.002, 0.008, 0.005], line)
    c.stroke([(0, m + 0.012), (0.028, m - 0.005), (0.055, m + 0.015)], [0.005, 0.008, 0.002], line)


# {
# "責務": { "_paint_mouth_small": "小さく開けた丸い口を描く" },
# "処理": ["楕円を塗る", "輪郭を引く"],
# "引数": { "c": "キャンバス", "m": "口の高さ", "line": "輪郭の色" },
# "戻り値": []
# }
def _paint_mouth_small(c, m, line):
    c.poly(_ell(0, m, 0.020, 0.024), (186, 66, 90))
    c.stroke(_ell(0, m, 0.020, 0.024) + [(0.02, m)], 0.005, line, n=60)


# {
# "責務": { "_paint_mouth_smile": "閉じたほほえみの口を描く" },
# "処理": ["下に膨らむ曲線を引く"],
# "引数": { "c": "キャンバス", "m": "口の高さ", "line": "線の色" },
# "戻り値": []
# }
def _paint_mouth_smile(c, m, line):
    c.stroke([(-0.050, m + 0.014), (0, m - 0.008), (0.050, m + 0.014)], [0.002, 0.009, 0.002], line)


# {
# "責務": { "_paint_mouth": "指定の種類の口を描く" },
# "処理": ["種類に対応する描画関数を呼ぶ (未知の種類はほほえみ)"],
# "引数": { "c": "キャンバス", "mouth": "口の種類" },
# "戻り値": []
# }
def _paint_mouth(c, mouth):
    painters = {"open": _paint_mouth_open, "cat": _paint_mouth_cat, "small": _paint_mouth_small}
    painters.get(mouth, _paint_mouth_smile)(c, 0.172, (150, 62, 82))


# {
# "責務": { "face_texture": "アニメ顔のテクスチャを描いて画像を返す" },
# "処理": ["肌色のキャンバスを作る", "前髪の影を描く", "左右の目・眉・頬を描く", "鼻と口を描く"],
# "引数": { "name": "画像名", "iris": "瞳の下側の色", "iris_top": "瞳の上側の色", "skin": "肌色", "lash": "まつ毛の色", "brow": "眉の色", "mouth": "口の種類", "blush": "頬の濃さ", "highlight": "ハイライトの種類", "eye_scale": "目の大きさ", "eye_dx": "目の間隔の半分", "eye_z": "目の高さ", "tareme": "たれ目の量", "size": "画像の1辺", "hair_shadow": "前髪の影を描くか" },
# "戻り値": { "image": "顔テクスチャの画像" }
# }
def face_texture(name="Face", iris=(45, 175, 235), iris_top=None, skin=(255, 228, 214),
                 lash=(74, 42, 70), brow=(150, 104, 170), mouth="open", blush=1.0,
                 highlight="heart", eye_scale=1.0, eye_dx=0.178, eye_z=0.385, tareme=0.0,
                 size=1024, hair_shadow=True):
    """アニメ顔のテクスチャ(目・眉・鼻・口・頬)を描いて bpy の画像を返す。

    iris: 瞳の下側の明るい色, iris_top: 上側の濃い色(省略時自動), skin: 肌色,
    brow: 眉色(髪に合わせる), mouth: "open" | "smile" | "cat" | "small",
    blush: 頬の濃さ 0..1, highlight: "heart"(瞳にハート) か None,
    eye_scale: 目の大きさ, eye_dx: 目の左右間隔の半分, eye_z: 目の高さ(頭=1),
    tareme: たれ目(+)/つり目(-) 目尻の高さを -0.02..0.02 で調整。
    hair_shadow: 前髪が額に落とす影を描くか (髪なしの素体では False)。
    """
    iris_top = iris_top or tuple(int(v * f) for v, f in zip(iris, (0.35, 0.3, 0.6)))
    c = _Canvas(size, skin)
    shade = (int(skin[0] * 0.98), int(skin[1] * 0.83), int(skin[2] * 0.83))
    if hair_shadow:
        _paint_bang_shadow(c, shade)
    for side in (-1, 1):
        q = _eye_mapper(side, side * eye_dx, eye_z, eye_scale, tareme)
        eye = _paint_eye_white(c, q, eye_scale)
        center = q(-0.002, -0.004)
        _paint_iris(c, eye, center, eye_scale, iris, iris_top, lash)
        _paint_highlight(c, eye, center, eye_scale, highlight)
        _paint_lashes(c, q, lash)
        _paint_brow(c, q, brow)
        if blush:
            _paint_blush(c, side * (eye_dx + 0.045), eye_z - 0.145, blush)
    _paint_nose(c)
    _paint_mouth(c, mouth)
    return c.image(name)


# ====================================================================
# 素体
# ====================================================================
# 基準座標の腕: (肩, 肘, 手首)。hand_dir は指先の向き、palm は手のひらの向き。
A_POSE = {
    s: {"arm": [(x * 0.112, 0.008, 1.158), (x * 0.205, 0.016, 0.962), (x * 0.285, -0.004, 0.778)],
        "hand_dir": (x * 0.36, -0.08, -0.93), "palm": (-x * 0.93, -0.05, -0.36), "curl": 0.25}
    for s, x in (("R", -1), ("L", 1))
}

# 胴の断面: (Z, 半幅, 前の奥行き, 後ろの奥行き)。基準は控えめな凹凸。
TORSO = [
    (0.738, 0.040, 0.034, 0.040),
    (0.765, 0.084, 0.050, 0.064),
    (0.815, 0.108, 0.058, 0.076),
    (0.865, 0.098, 0.056, 0.064),
    (0.945, 0.070, 0.050, 0.044),
    (1.005, 0.076, 0.055, 0.049),
    (1.042, 0.082, 0.058, 0.052),
    (1.075, 0.090, 0.064, 0.056),
    (1.130, 0.102, 0.056, 0.056),
    (1.170, 0.104, 0.043, 0.048),
    (1.197, 0.066, 0.030, 0.038),
    (1.215, 0.030, 0.022, 0.026),
]
# 脚: (Z, X中心, Y中心, 半幅, 半奥行き)
LEG = [
    (0.815, 0.054, 0.006, 0.052, 0.062),
    (0.745, 0.058, 0.004, 0.055, 0.060),
    (0.640, 0.058, 0.002, 0.045, 0.048),
    (0.520, 0.057, 0.001, 0.033, 0.035),
    (0.445, 0.056, -0.002, 0.030, 0.032),
    (0.385, 0.056, 0.008, 0.033, 0.036),
    (0.310, 0.056, 0.012, 0.033, 0.036),
    (0.180, 0.056, 0.010, 0.024, 0.026),
    (0.078, 0.056, 0.012, 0.018, 0.020),
    (0.040, 0.056, 0.012, 0.022, 0.026),
]


# {
# "責務": { "_blend": "高さごとの倍率を表から補間する" },
# "処理": ["(高さ, 倍率) の表を線形補間する"],
# "引数": { "z": "基準の高さ", "table": "(高さ, 倍率) の列" },
# "戻り値": { "m": "倍率" }
# }
def _blend(z, table):
    return float(np.interp(z, *zip(*table)))


# {
# "責務": { "_torso_section": "胴の断面1枚に体型の倍率を掛ける" },
# "処理": ["肩・アンダー・トップ・ウエスト・おしりの倍率を高さごとに求める", "半幅と前後の奥行きに掛ける"],
# "引数": { "P": "体型", "z": "高さ", "w": "半幅", "f": "前の奥行き", "bk": "後ろの奥行き" },
# "戻り値": { "row": "(z, 半幅, 前, 後)" }
# }
def _torso_section(P, z, w, f, bk):
    sh = _blend(z, [(1.08, 1), (1.14, P.shoulder), (1.185, P.shoulder), (1.215, 1)])
    ub = _blend(z, [(0.99, 1), (1.035, P.underbust), (1.045, P.underbust), (1.075, 1)])
    bu = _blend(z, [(1.045, 1), (1.072, P.bust), (1.085, P.bust), (1.165, 1)])
    wa = _blend(z, [(0.87, 1), (0.93, P.waist), (0.97, P.waist), (1.04, 1)])
    hp = _blend(z, [(0.73, 1), (0.77, P.hips), (0.86, P.hips), (0.92, 1)])
    # トップは主に前の奥行き、アンダーは胴回り全体に効く
    return (z, w * sh * ub * wa * hp * (1 + 0.45 * (bu - 1)),
            f * ub * wa * hp * bu, bk * ub * wa * hp * (1 + 0.15 * (bu - 1)))


# {
# "責務": { "_leg_section": "脚の断面1枚に体型の倍率を掛ける" },
# "処理": ["高さに応じた脛・腿の倍率を求める", "足首より下は足の倍率にする", "中心 X と太さに反映する"],
# "引数": { "P": "体型", "leg_x": "足の中心の X", "z": "高さ", "x": "中心 X", "y": "中心 Y", "w": "半幅", "d": "半奥行き" },
# "戻り値": { "row": "(z, x, y, 半幅, 半奥行き)" }
# }
def _leg_section(P, leg_x, z, x, y, w, d):
    m = _blend(z, [(0.04, 1), (0.10, 1), (0.20, P.shin), (0.39, P.shin), (0.46, 1),
                   (0.52, P.thigh_lower), (0.57, P.thigh_lower), (0.69, P.thigh_upper),
                   (0.76, P.thigh_upper), (0.815, (P.thigh_upper + P.hips) / 2)])
    if z < 0.09:
        m = P.foot ** 0.5
    return (z, x * leg_x / 0.056, y, w * m, d * m)


# {
# "責務": { "Body": "約6頭身の素体 (首から下と手足) の形と寸法を持つ" },
# "フィールド": { "obj": "素体メッシュ", "params": "体型", "pose": "腕と手のポーズ", "torso": "体型を反映した胴の断面表", "leg": "体型を反映した脚の断面表", "leg_x": "足の中心の X", "k": "首から下の倍率", "hk": "頭の倍率", "head_h": "頭の高さ", "chin_z": "あごの高さ", "skin": "肌の材質", "skin_rgb": "肌色", "name": "名前の接頭辞" },
# "処理": ["寸法と断面表を用意する", "部位ごとの形を作って1つのメッシュにまとめる", "復元用の情報をオブジェクトに記録する"]
# }
class Body:
    """約6頭身の素体 (首から下 + 手足)。肌色一色の一体メッシュで、服の下も省略しない。
    乳首などの解剖学的な細部は持たない。

    params: BodyParams。省略して height=, head=, shoulder=, waist=,
    hips=, thigh_upper=, thigh_lower=, shin=, foot= (underbust=, bust=) を
    キーワードで直接渡してもよい。
    pose: {"R": {...}, "L": {...}} 形式 (A_POSE 参照)。片側だけ上書きしてよい。
    skin: 肌色。name: 材質名の接頭辞。

    属性: obj(素体メッシュ), params, skin(肌の材質), chin_z,
    k(首から下の倍率), hk(頭の倍率), head_h, torso / leg(体型を反映した断面表),
    leg_x(足の中心の X, 基準単位)。
    メソッド: p(x,y,z) 基準座標→実寸, section(z), torso_point, torso_ring,
    leg_points(side), leg_tube(...), arm_point(side, t), arm_radius(t), hand_frame(side)。
    """
    # {
    # "責務": { "__init__": "素体を作る" },
    # "処理": ["寸法を用意する", "メッシュを作る", "復元用の情報を記録する"],
    # "引数": { "params": "体型 (省略可)", "pose": "腕のポーズの上書き", "skin": "肌色", "name": "名前", "sizes": "体型の個別指定" },
    # "戻り値": []
    # }
    def __init__(self, params=None, pose=None, skin=(255, 228, 214), name="Body", **sizes):
        self._setup(params, pose, skin, name, sizes)
        self.obj = self._build()
        self.obj["mmd_body"] = json.dumps({
            "params": asdict(self.params), "pose": self.pose, "skin": list(skin), "name": name})

    # {
    # "責務": { "from_object": "作成済みの素体オブジェクトから Body を復元する (形は作り直さない)" },
    # "処理": ["記録した情報を読む", "寸法だけを用意してオブジェクトを結び付ける"],
    # "引数": { "obj": "素体オブジェクト" },
    # "戻り値": { "b": "復元した Body" }
    # }
    @classmethod
    def from_object(cls, obj):
        """作成済みの素体オブジェクトから Body を復元する (形は作り直さない)。"""
        d = json.loads(obj["mmd_body"])
        b = cls.__new__(cls)
        b._setup(BodyParams(**d["params"]), d["pose"], tuple(d["skin"]), d["name"], {})
        b.obj = obj
        return b

    # {
    # "責務": { "_setup": "メッシュを作る前に必要な寸法・表・材質を用意する" },
    # "処理": ["全体の寸法", "腕のポーズ", "胴の断面表", "脚の断面表", "肌の材質を順に用意する"],
    # "引数": { "params": "体型", "pose": "ポーズの上書き", "skin": "肌色", "name": "名前", "sizes": "体型の個別指定" },
    # "戻り値": []
    # }
    def _setup(self, params, pose, skin, name, sizes):
        self._setup_dimensions(params, sizes)
        self._setup_pose(pose)
        self._setup_torso()
        self._setup_legs()
        self._setup_skin(skin, name)

    # {
    # "責務": { "_setup_dimensions": "体型を確定して身長・頭・倍率を求める" },
    # "処理": ["個別指定を重ねて BodyParams を作る", "あごの高さと体と頭の倍率を求める"],
    # "引数": { "params": "体型", "sizes": "個別指定" },
    # "戻り値": []
    # }
    def _setup_dimensions(self, params, sizes):
        P = BodyParams(**{**(asdict(params) if params else {}), **sizes})
        self.params = P
        self.height, self.head_h = P.height, P.head_h
        self.chin_z = P.height - P.head_h
        self.k = self.chin_z / REF_CHIN
        self.hk = P.head_h / REF_HEAD

    # {
    # "責務": { "_setup_pose": "腕と手のポーズを肩幅に合わせて決める" },
    # "処理": ["A ポーズに上書きを重ねる", "肩幅の差だけ腕を左右にずらす"],
    # "引数": { "pose": "ポーズの上書き" },
    # "戻り値": []
    # }
    def _setup_pose(self, pose):
        self.pose = {s: dict(A_POSE[s], **((pose or {}).get(s, {}))) for s in "RL"}
        for s, sign in (("R", -1), ("L", 1)):
            dx = sign * 0.112 * (self.params.shoulder - 1)
            self.pose[s]["arm"] = [(x + dx, y, z) for x, y, z in self.pose[s]["arm"]]

    # {
    # "責務": { "_setup_torso": "体型を反映した胴の断面表を作る" },
    # "処理": ["基準の断面それぞれに倍率を掛ける"],
    # "引数": {},
    # "戻り値": []
    # }
    def _setup_torso(self):
        self.torso = [_torso_section(self.params, *row) for row in TORSO]

    # {
    # "責務": { "_setup_legs": "体型を反映した脚の断面表を作る" },
    # "処理": ["おしりと腿の太さから足の間隔を決める", "基準の断面それぞれに倍率を掛ける"],
    # "引数": {},
    # "戻り値": []
    # }
    def _setup_legs(self):
        P = self.params
        self.leg_x = 0.056 * (1 + 0.6 * (P.hips - 1) + 0.25 * max(P.thigh_upper - 1, 0))
        self.leg = [_leg_section(P, self.leg_x, *row) for row in LEG]

    # {
    # "責務": { "_setup_skin": "肌の材質を作る" },
    # "処理": ["肌色から影色を作ってトゥーン材質にする", "色と名前を保持する"],
    # "引数": { "skin": "肌色", "name": "名前" },
    # "戻り値": []
    # }
    def _setup_skin(self, skin, name):
        self.skin = toon(name + "Skin", skin,
                         (int(skin[0] * 0.97), int(skin[1] * 0.84), int(skin[2] * 0.85)), edge=-0.05)
        self.skin_rgb = skin
        self.name = name

    # ---- 寸法 ----
    # {
    # "責務": { "p": "基準座標を実寸へ変換する" },
    # "処理": ["各成分に倍率 k を掛ける"],
    # "引数": { "x": "基準 X", "y": "基準 Y", "z": "基準 Z" },
    # "戻り値": { "v": "実寸の座標" }
    # }
    def p(self, x, y, z):
        """基準座標を実寸へ。"""
        return Vector((x * self.k, y * self.k, z * self.k))

    # {
    # "責務": { "section": "指定の高さの胴の断面寸法を返す" },
    # "処理": ["胴の断面表を補間する"],
    # "引数": { "z_ref": "基準の高さ" },
    # "戻り値": ["半幅", "前の奥行き", "後ろの奥行き"]
    # }
    def section(self, z_ref):
        """基準の高さ z の胴の (半幅, 前奥行き, 後奥行き) を基準単位で返す。"""
        zs = [t[0] for t in self.torso]
        return tuple(float(np.interp(z_ref, zs, [t[i] for t in self.torso])) for i in (1, 2, 3))

    # {
    # "責務": { "body_ring": "指定の高さで服が覆うべき素体の輪郭点を返す" },
    # "処理": ["胴の高さなら胴の輪郭を足す", "脚の高さなら両脚の輪郭を足す"],
    # "引数": { "z_ref": "基準の高さ", "off": "表面からの浮き" },
    # "戻り値": { "pts": "(x, y) の列" }
    # }
    def body_ring(self, z_ref, off=0.0):
        """高さ z で服が覆うべき素体の輪郭点 (胴と両脚, 基準単位の (x, y))。"""
        pts = []
        angs = [TAU * i / 48 for i in range(48)]
        if z_ref >= self.torso[0][0]:
            pts += self._torso_outline(z_ref, angs, off)
        if z_ref <= self.leg[0][0] + 0.01:
            pts += self._leg_outline(z_ref, angs, off)
        return pts

    # {
    # "責務": { "_torso_outline": "胴の輪郭点を作る" },
    # "処理": ["前後で奥行きを切り替えた楕円を並べる"],
    # "引数": { "z_ref": "基準の高さ", "angs": "角度の列", "off": "浮き" },
    # "戻り値": { "pts": "(x, y) の列" }
    # }
    def _torso_outline(self, z_ref, angs, off):
        w, f, b = self.section(z_ref)
        pts = []
        for a in angs:
            c, s = math.cos(a), math.sin(a)
            pts.append(((w + off) * s, -(f + off) * c if c > 0 else -(b + off) * c))
        return pts

    # {
    # "責務": { "_leg_outline": "両脚の輪郭点を作る" },
    # "処理": ["脚の断面表を補間する", "左右の楕円を並べる"],
    # "引数": { "z_ref": "基準の高さ", "angs": "角度の列", "off": "浮き" },
    # "戻り値": { "pts": "(x, y) の列" }
    # }
    def _leg_outline(self, z_ref, angs, off):
        zs = [t[0] for t in self.leg][::-1]
        x, y, rx, ry = (float(np.interp(z_ref, zs, [t[i] for t in self.leg][::-1]))
                        for i in (1, 2, 3, 4))
        pts = []
        for side in (-1, 1):
            pts += [(side * x + (rx + off) * math.cos(a), y + (ry + off) * math.sin(a))
                    for a in angs]
        return pts

    # {
    # "責務": { "torso_point": "胴の表面の点を返す" },
    # "処理": ["断面寸法を求める", "角度に応じた超楕円上の点を実寸にする"],
    # "引数": { "z_ref": "基準の高さ", "ang": "角度 (0 が正面)", "off": "浮き" },
    # "戻り値": { "v": "実寸の座標" }
    # }
    def torso_point(self, z_ref, ang, off=0.0):
        """胴の表面の点。ang: 0=正面, +=+X側。off: 表面からの浮き(基準単位)。"""
        w, f, b = self.section(z_ref)
        c, s = math.cos(ang), math.sin(ang)
        x = (w + off) * math.copysign(abs(s) ** 0.9, s)
        y = -(f + off) * abs(c) ** 0.9 if c > 0 else (b + off) * abs(c) ** 0.9
        return self.p(x, y, z_ref)

    # {
    # "責務": { "torso_ring": "胴を回る点の列を返す" },
    # "処理": ["全周なら等分し、弧なら正面中心に並べる"],
    # "引数": { "z_ref": "基準の高さ", "off": "浮き", "segs": "点数", "arc": "弧の角度" },
    # "戻り値": { "pts": "実寸の座標の列" }
    # }
    def torso_ring(self, z_ref, off=0.0, segs=64, arc=TAU):
        closed = arc >= TAU - 1e-6
        return [self.torso_point(z_ref, TAU * k / segs if closed else arc * (k / (segs - 1) - 0.5), off)
                for k in range(segs)]

    # {
    # "責務": { "leg_points": "脚の中心線と半径を返す" },
    # "処理": ["脚の断面表を実寸にする"],
    # "引数": { "side": "左右 (-1 か 1)" },
    # "戻り値": ["中心点の列", "半幅の列", "半奥行きの列"]
    # }
    def leg_points(self, side):
        """脚の中心線と半径。side: -1 (キャラの右) / +1。上から下の順。"""
        return ([self.p(side * x, y, z) for z, x, y, _, _ in self.leg],
                [t[3] * self.k for t in self.leg], [t[4] * self.k for t in self.leg])

    # {
    # "責務": { "leg_tube": "脚に沿う筒を作る" },
    # "処理": ["高さを40段に分けて断面の輪を作る", "輪をつないで面にする"],
    # "引数": { "name": "名前", "side": "左右", "z_top": "上端", "z_bottom": "下端", "off": "浮き", "mat": "材質" },
    # "戻り値": { "ob": "筒のオブジェクト" }
    # }
    def leg_tube(self, name, side, z_top, z_bottom, off, mat):
        """脚に沿う筒 (ソックスや靴下用)。z は基準高さ。"""
        zs = [t[0] for t in self.leg][::-1]
        cols = [[t[i] for t in self.leg][::-1] for i in (1, 2, 3, 4)]
        rings = []
        for i in range(40):
            z = z_top + (z_bottom - z_top) * i / 39
            x, y, a, b = (float(np.interp(z, zs, c)) for c in cols)
            rings.append([self.p(side * x + (a + off) * math.cos(TAU * j / 28),
                                 y + (b + off) * math.sin(TAU * j / 28), z) for j in range(28)])
        return loft(name, rings, mat)

    # {
    # "責務": { "arm_point": "腕の中心線上の点と向きを返す" },
    # "処理": ["上腕か前腕の区間を選ぶ", "区間内を補間する"],
    # "引数": { "side": "左右", "t": "0=肩, 1=肘, 2=手首" },
    # "戻り値": ["点", "進行方向の単位ベクトル"]
    # }
    def arm_point(self, side, t):
        """腕の中心線。t: 0=肩, 1=肘, 2=手首。(点, 進行方向) を返す。"""
        s, e, w = (self.p(*v) for v in self.pose["R" if side < 0 else "L"]["arm"])
        a, b, f = (s, e, t) if t <= 1 else (e, w, t - 1)
        return a.lerp(b, f), (b - a).normalized()

    ARM_R = [(0.0, 0.026), (0.3, 0.0272), (0.75, 0.023), (1.0, 0.0205), (1.25, 0.0235),
             (1.6, 0.019), (2.0, 0.0145)]

    # {
    # "責務": { "arm_radius": "腕の太さ (半径) を返す" },
    # "処理": ["半径表を補間して実寸にする"],
    # "引数": { "t": "腕の位置 0..2" },
    # "戻り値": { "r": "半径" }
    # }
    def arm_radius(self, t):
        return float(np.interp(t, *zip(*self.ARM_R))) * self.k

    # ---- 形状 ----
    # {
    # "責務": { "_build": "部位ごとの形を作って1つの素体メッシュにする" },
    # "処理": ["胴と首を作る", "左右の脚・足・腕・肩・手を作る", "結合してなめらかにする", "材質と名前を付ける"],
    # "引数": {},
    # "戻り値": { "ob": "素体オブジェクト" }
    # }
    def _build(self):
        parts = [self._make_torso(), self._make_neck()]
        for side in (-1, 1):
            parts.append(self._make_leg(side))
            parts.append(self._make_foot(side))
            parts.append(self._make_arm(side))
            parts.append(self._make_shoulder_joint(side))
            parts += self._hand(side)
        ob = self._merge(parts, 0.0022 * self.k)
        return self._finish_skin(ob)

    # {
    # "責務": { "_make_torso": "胴 (胸・腰を含む) の形を作る" },
    # "処理": ["断面の高さを補間する", "胴の輪を積んで両端を塞ぐ"],
    # "引数": {},
    # "戻り値": { "ob": "胴の部品" }
    # }
    def _make_torso(self):
        zs = catmull([t[0] for t in self.torso], 70)
        return loft("t", [self.torso_ring(z) for z in zs], cap=True)

    # {
    # "責務": { "_make_neck": "首の形を作る" },
    # "処理": ["4点を通る管を作る"],
    # "引数": {},
    # "戻り値": { "ob": "首の部品" }
    # }
    def _make_neck(self):
        k = self.k
        return tube("n", [self.p(0, 0.012, 1.15), self.p(0, 0.010, 1.215),
                          self.p(0, 0.008, 1.265), self.p(0, 0.006, 1.305)],
                    [0.042 * k, 0.0285 * k, 0.027 * k, 0.029 * k], segs=28)

    # {
    # "責務": { "_make_leg": "片脚の形を作る" },
    # "処理": ["脚の中心線と半径に沿う管を作る"],
    # "引数": { "side": "左右" },
    # "戻り値": { "ob": "脚の部品" }
    # }
    def _make_leg(self, side):
        pts, ra, rb = self.leg_points(side)
        return tube("l", pts, ra, rb=rb, segs=28, n=70)

    # {
    # "責務": { "_make_foot": "片足の形を作る" },
    # "処理": ["かかとからつま先への点を足の倍率で伸ばす", "端の丸い管を作る"],
    # "引数": { "side": "左右" },
    # "戻り値": { "ob": "足の部品" }
    # }
    def _make_foot(self, side):
        k, F = self.k, self.params.foot
        foot = [self.p(side * self.leg_x, 0.012 + (y - 0.012) * F, z) for y, z in
                ((0.040, 0.030), (0.010, 0.034), (-0.035, 0.028), (-0.080, 0.018), (-0.098, 0.015))]
        return tube("f", foot, [v * k * F for v in (0.018, 0.027, 0.028, 0.026, 0.010)],
                    rb=[v * k * F for v in (0.022, 0.033, 0.025, 0.015, 0.008)], segs=24,
                    round_ends=True)

    # {
    # "責務": { "_make_arm": "片腕の形を作る" },
    # "処理": ["腕の中心線上の点を取る", "太さを変えた管を作る"],
    # "引数": { "side": "左右" },
    # "戻り値": { "ob": "腕の部品" }
    # }
    def _make_arm(self, side):
        ts = [0.14, 0.25, 0.45, 0.75, 1.0, 1.25, 1.6, 1.85, 2.0]
        apts = [self.arm_point(side, t)[0] for t in ts]
        return tube("a", apts, [self.arm_radius(t) for t in ts], segs=24, n=60,
                    round_ends=True)

    # {
    # "責務": { "_make_shoulder_joint": "首の付け根から二の腕へつなぐ肩を作る" },
    # "処理": ["なだらかに下がる管を作る"],
    # "引数": { "side": "左右" },
    # "戻り値": { "ob": "肩の部品" }
    # }
    def _make_shoulder_joint(self, side):
        k = self.k
        sw = side * self.params.shoulder
        return tube("s", [self.p(sw * 0.030, 0.010, 1.176), self.p(sw * 0.074, 0.009, 1.163),
                          self.arm_point(side, 0.10)[0], self.arm_point(side, 0.32)[0]],
                    [v * k for v in (0.022, 0.0255, 0.0265, 0.0255)], segs=20,
                    round_ends=True)

    # {
    # "責務": { "_finish_skin": "結合した素体に肌の材質・名前・線幅を付ける" },
    # "処理": ["材質を肌だけにする", "名前と線幅を設定する"],
    # "引数": { "ob": "結合後のオブジェクト" },
    # "戻り値": { "ob": "同じオブジェクト" }
    # }
    def _finish_skin(self, ob):
        ob.data.materials.clear()
        ob.data.materials.append(self.skin)
        ob.name = ob.data.name = self.name
        ob["line"] = 0.0012 * self.k
        return ob

    # {
    # "責務": { "hand_frame": "手の基準となる位置と3方向を返す" },
    # "処理": ["手首の位置と指先の向きを求める", "手のひら法線を直交化する", "親指側の向きを求める"],
    # "引数": { "side": "左右" },
    # "戻り値": ["手首位置", "指先方向", "手のひら法線", "親指側方向"]
    # }
    def hand_frame(self, side):
        """(手首位置, 指先方向, 手のひら法線, 親指側方向)。"""
        h = self.pose["R" if side < 0 else "L"]
        wrist = self.arm_point(side, 2)[0]
        d = Vector(h["hand_dir"]).normalized()
        n = Vector(h["palm"])
        n = (n - d * n.dot(d)).normalized()
        t = d.cross(n).normalized() * (1 if side < 0 else -1)
        # A ポーズで親指が前(-Y)を向くようにする
        return wrist, d, n, t

    # {
    # "責務": { "_hand": "片手 (手のひら・4指・親指) の部品を作る" },
    # "処理": ["手のひら", "4本の指", "親指の順に作る"],
    # "引数": { "side": "左右" },
    # "戻り値": { "parts": "手の部品の一覧" }
    # }
    def _hand(self, side):
        frame = self.hand_frame(side)
        curl = self.pose["R" if side < 0 else "L"].get("curl", 0.25)
        parts = [self._make_palm(frame)]
        # (親指側の位置, 長さ, 曲がりの倍率): 人差し指から小指
        for v, length, c in ((0.0165, 0.050, 0.8), (0.0055, 0.057, 1.0), (-0.0057, 0.054, 1.15),
                             (-0.0165, 0.043, 1.3)):
            parts.append(self._make_finger(frame, curl, v, length, c))
        parts.append(self._make_thumb(frame, curl))
        return parts

    # {
    # "責務": { "_hand_point": "手の局所座標を実寸の点にする" },
    # "処理": ["手首から3方向へ移動する"],
    # "引数": { "frame": "hand_frame の結果", "u": "指先方向", "v": "親指側", "w": "手のひら側" },
    # "戻り値": { "point": "点" }
    # }
    def _hand_point(self, frame, u, v, w=0.0):
        wrist, d, n, t = frame
        return wrist + (d * u + t * v + n * w) * self.k

    # {
    # "責務": { "_make_palm": "手のひらを作る" },
    # "処理": ["手首から指の付け根へ扁平な管を作る"],
    # "引数": { "frame": "手の基準" },
    # "戻り値": { "ob": "手のひらの部品" }
    # }
    def _make_palm(self, frame):
        k, t = self.k, frame[3]
        pts = [self._hand_point(frame, u, v) for u, v in
               ((-0.012, 0), (0.010, 0.001), (0.033, 0.001), (0.052, 0.000))]
        return tube("p", pts, [v * k for v in (0.0135, 0.0215, 0.0245, 0.0205)],
                    rb=[v * k for v in (0.012, 0.0115, 0.0100, 0.0072)], up=t, segs=20)

    # {
    # "責務": { "_make_finger": "指を1本作る" },
    # "処理": ["3関節を順に曲げながら点を進める", "先細りの管を作る"],
    # "引数": { "frame": "手の基準", "curl": "曲げ量", "v": "親指側の位置", "length": "指の長さ", "c": "曲がりの倍率" },
    # "戻り値": { "ob": "指の部品" }
    # }
    def _make_finger(self, frame, curl, v, length, c):
        k = self.k
        _, d, n, t = frame
        a, pos, ang = [self._hand_point(frame, 0.038, v * 0.85)], self._hand_point(frame, 0.050, v), 0.0
        a.append(pos)
        for j, seg in enumerate((0.45, 0.32, 0.23)):
            ang += curl * c * (0.55 if j == 0 else 0.75)
            pos = pos + (d * math.cos(ang) + n * math.sin(ang) + t * (v * 3.0)) * (length * seg * k)
            a.append(pos)
        return tube("g", a, [r * k for r in (0.0070, 0.0064, 0.0059, 0.0055, 0.0047)],
                    up=t, segs=14, n=24)

    # {
    # "責務": { "_make_thumb": "親指を作る" },
    # "処理": ["親指側へ張り出す4点の管を作る"],
    # "引数": { "frame": "手の基準", "curl": "曲げ量" },
    # "戻り値": { "ob": "親指の部品" }
    # }
    def _make_thumb(self, frame, curl):
        pt = self._hand_point
        th = [pt(frame, 0.008, 0.012), pt(frame, 0.026, 0.028, 0.004),
              pt(frame, 0.045, 0.036, 0.008 + curl * 0.01),
              pt(frame, 0.060, 0.038, 0.012 + curl * 0.022)]
        return tube("th", th, [r * self.k for r in (0.0105, 0.0082, 0.0065, 0.0052)], up=frame[1],
                    segs=14, n=24)

    # {
    # "責務": { "_merge": "部品を一体のなめらかなメッシュにする" },
    # "処理": ["結合する", "ボクセルで作り直す", "表面と脚の付け根をならす", "面数を減らす"],
    # "引数": { "parts": "部品の一覧", "voxel": "ボクセルの大きさ" },
    # "戻り値": { "ob": "一体化したオブジェクト" }
    # }
    def _merge(self, parts, voxel):
        ob = self._join_and_remesh(parts, voxel)
        self._smooth_surface(ob)
        self._reduce_faces(ob)
        return ob

    # {
    # "責務": { "_join_and_remesh": "部品を結合してボクセルリメッシュする" },
    # "処理": ["部品だけを選択して結合する", "ボクセルリメッシュを掛ける"],
    # "引数": { "parts": "部品の一覧", "voxel": "ボクセルの大きさ" },
    # "戻り値": { "ob": "結合したオブジェクト" }
    # }
    def _join_and_remesh(self, parts, voxel):
        for o in bpy.context.scene.collection.all_objects:
            o.select_set(False)
        for o in parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        ob = parts[0]
        ob.data.remesh_voxel_size = voxel
        ob.data.remesh_voxel_adaptivity = 0.0
        bpy.ops.object.voxel_remesh()
        return ob

    # {
    # "責務": { "_smooth_surface": "表面全体と脚の付け根の段差をならす" },
    # "処理": ["全頂点を軽くならす", "腰まわりを重点的にならす"],
    # "引数": { "ob": "対象オブジェクト" },
    # "戻り値": []
    # }
    def _smooth_surface(self, ob):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for _ in range(5):
            bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)
        k = self.k
        joint = [v for v in bm.verts if 0.68 * k < v.co.z < 0.90 * k and abs(v.co.x) < 0.2 * k]
        for _ in range(40):                              # 脚の付け根と股の段差をならす
            bmesh.ops.smooth_vert(bm, verts=joint, factor=0.5, use_axis_x=True,
                                  use_axis_y=True, use_axis_z=True)
        bm.to_mesh(ob.data)
        bm.free()

    # {
    # "責務": { "_reduce_faces": "面数を減らしてなめらか表示にする" },
    # "処理": ["Decimate を適用する", "全面をスムーズにする"],
    # "引数": { "ob": "対象オブジェクト" },
    # "戻り値": []
    # }
    def _reduce_faces(self, ob):
        mod = ob.modifiers.new("Dec", "DECIMATE")
        mod.ratio = 0.22
        bpy.ops.object.modifier_apply(modifier="Dec")
        ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
        ob.data.update()

# ====================================================================
# 頭
# ====================================================================
# (高さ u(あご0..頭頂1), 半幅, 前Y, 後Y)  単位は頭の高さ
HEAD = [
    (0.000, 0.030, -0.305, -0.265), (0.035, 0.112, -0.338, -0.150), (0.090, 0.200, -0.352, -0.030),
    (0.160, 0.292, -0.362, 0.110), (0.240, 0.352, -0.370, 0.250), (0.330, 0.394, -0.370, 0.350),
    (0.430, 0.405, -0.368, 0.415), (0.550, 0.416, -0.385, 0.455), (0.680, 0.420, -0.392, 0.460),
    (0.800, 0.392, -0.360, 0.420), (0.900, 0.312, -0.280, 0.330), (0.965, 0.195, -0.170, 0.205),
    (1.000, 0.012, -0.010, 0.020),
]


# {
# "責務": { "Head": "アニメ顔の頭と耳を作り、表面の位置を返す" },
# "フィールド": { "obj": "頭のメッシュ", "ears": "耳のオブジェクト", "body": "素体", "h": "頭の高さ", "z0": "あごの高さ", "center": "房の向きの計算に使う中心", "mat": "顔の材質", "_tab": "高さごとの半幅と前後 Y の表", "_fine": "表の高さの刻み" },
# "処理": ["寸法と断面表を用意する", "顔の材質を作る", "頭の面を作って顔の UV を貼る", "耳を作る"]
# }
class Head:
    """アニメ顔の頭 (小さいあご・ほぼ鼻なし) と耳。face は face_texture() の画像。

    属性: obj, center(房の向き計算に使う中心), h(頭の高さ)。
    surface(u, theta, off): 頭の表面の点。u: 0=あご..1=頭頂, theta: 0=正面,
    +=+X 側, π=後ろ。off: 表面からの浮き(m)。髪や髪飾りの位置決めに使う。
    """
    # {
    # "責務": { "__init__": "頭と耳を作る" },
    # "処理": ["寸法", "断面表", "材質", "頭の面", "UV", "耳の順に作る"],
    # "引数": { "body": "素体", "face": "顔テクスチャの画像", "name": "名前" },
    # "戻り値": []
    # }
    def __init__(self, body, face, name="Head"):
        self.body = body
        self.h = body.head_h
        self.z0 = body.chin_z
        self._init_profile()
        self.center = Vector((0, 0.02 * self.h, self.z0 + 0.55 * self.h))
        self._init_face_material(face, name)
        self._make_skull(name)
        self._map_face_uv()
        self.obj["line"] = 0.0011 * body.hk
        self._make_ears()

    # {
    # "責務": { "_init_profile": "高さごとの頭の断面をなめらかな表にする" },
    # "処理": ["HEAD を曲線で補間する", "高さの等間隔の表に直す"],
    # "引数": {},
    # "戻り値": []
    # }
    def _init_profile(self):
        us = [t[0] for t in HEAD]
        fine = np.linspace(0, 1, 201)
        ctrl = catmull([Vector((t[1], t[2], t[3])) for t in HEAD], 12 * (len(HEAD) - 1) + 1)
        uu = np.interp(np.arange(len(ctrl)) / 12, np.arange(len(us)), us)
        self._tab = [np.interp(fine, uu, [v[i] for v in ctrl]) for i in range(3)]
        self._fine = fine

    # {
    # "責務": { "_init_face_material": "顔テクスチャを貼る肌の材質を作る" },
    # "処理": ["肌色と影色から影の少ないトゥーン材質を作る"],
    # "引数": { "face": "顔テクスチャ", "name": "名前" },
    # "戻り値": []
    # }
    def _init_face_material(self, face, name):
        col = tuple(self.body.skin_rgb)
        shadow = (int(col[0] * 0.97), int(col[1] * 0.84), int(col[2] * 0.85))
        self.mat = toon(name + "Face", col, shadow, image=face, edge=-0.42, soft=0.06)

    # {
    # "責務": { "_make_skull": "あごから頭頂までの頭の面を作る" },
    # "処理": ["両端を細かくした高さの刻みで輪を作る", "輪をつないで面にする"],
    # "引数": { "name": "名前" },
    # "戻り値": []
    # }
    def _make_skull(self, name):
        nu, nt = 90, 96
        rings = []
        for i in range(nu):
            u = 0.5 - 0.5 * math.cos(math.pi * i / (nu - 1))
            u = 0.6 * u + 0.4 * i / (nu - 1)
            rings.append([self._raw(u, TAU * k / nt) for k in range(nt)])
        self.obj = loft(name, rings, self.mat)

    # {
    # "責務": { "_map_face_uv": "顔テクスチャを正面から投影する UV を作る" },
    # "処理": ["前側の面は X と Z から UV を決める", "後ろ側の面は肌色の1点にする"],
    # "引数": {},
    # "戻り値": []
    # }
    def _map_face_uv(self):
        h = self.h
        me = self.obj.data
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            front = poly.center.y < self.center.y + 0.02 * h
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                if front:
                    uv.data[li].uv = (v.x / (0.9 * h) + 0.5, (v.z - self.z0) / (0.9 * h))
                else:
                    uv.data[li].uv = (0.003, 0.003)

    # {
    # "責務": { "_make_ears": "左右の耳を作る" },
    # "処理": ["頭の側面に沿う4点の管を作る"],
    # "引数": {},
    # "戻り値": []
    # }
    def _make_ears(self):
        h = self.h
        self.ears = []
        for s in (-1, 1):
            pts = [self.surface(u, s * math.radians(96), off) for u, off in
                   ((0.27, -0.004), (0.33, 0.004), (0.42, 0.008), (0.47, -0.002))]
            e = tube("Ear", pts, [v * h for v in (0.02, 0.035, 0.05, 0.02)], self.body.skin,
                     rb=[v * h for v in (0.015, 0.022, 0.025, 0.012)], up=(0, 1, 0), segs=14)
            self.ears.append(e)

    # {
    # "責務": { "_raw": "浮きなしの頭の表面の点を返す" },
    # "処理": ["高さの断面寸法を補間する", "超楕円上の点を求める", "前面に小さな鼻を足す"],
    # "引数": { "u": "高さ 0..1", "theta": "角度" },
    # "戻り値": { "v": "点" }
    # }
    def _raw(self, u, theta):
        h = self.h
        w, yf, yb = (float(np.interp(u, self._fine, t)) for t in self._tab)
        yc = yf + (yb - yf) * 0.56
        c, s = math.cos(theta), math.sin(theta)
        n = 2.25 if c > 0 else 2.05
        x = w * math.copysign(abs(s) ** (2 / n), s)
        y = yc - (yc - yf) * abs(c) ** (2 / n) if c > 0 else yc + (yb - yc) * abs(c) ** (2 / n)
        if c > 0:      # ごく小さな鼻
            y -= 0.016 * math.exp(-(x / 0.022) ** 2 - ((u - 0.275) / 0.028) ** 2)
        return Vector((x * h, y * h, self.z0 + u * h))

    # {
    # "責務": { "surface": "頭の表面から off だけ浮いた点を返す" },
    # "処理": ["表面の点を求める", "近くの2方向から法線を作る", "法線方向へ浮かせる (頭頂では真上へ寄せる)"],
    # "引数": { "u": "高さ 0..1", "theta": "角度", "off": "浮き" },
    # "戻り値": { "p": "点" }
    # }
    def surface(self, u, theta, off=0.0):
        p = self._raw(u, theta)
        if off:
            uu = min(max(u, 0.01), 0.985)
            du = self._raw(min(uu + 0.008, 1), theta) - self._raw(uu - 0.008, theta)
            dt = self._raw(uu, theta + 0.02) - self._raw(uu, theta - 0.02)
            n = dt.cross(du).normalized()
            if n.dot(p - self.center) < 0:
                n = -n
            if u > 0.97:
                n = n.lerp(Vector((0, 0, 1)), (u - 0.97) / 0.03).normalized()
            p = p + n * off
        return p


# ====================================================================
# 髪
# ====================================================================
# {
# "責務": { "_cap_rings": "下地の髪の輪の列を作る" },
# "処理": ["角度ごとの生え際の高さを決める", "生え際から頭頂まで点を並べる"],
# "引数": { "head": "頭", "off": "浮き", "front": "前の生え際", "side": "横の生え際", "back": "後ろの生え際", "nt": "周の点数", "nu": "段数" },
# "戻り値": { "rings": "輪の列" }
# }
def _cap_rings(head, off, front, side, back, nt, nu):
    rings = []
    for i in range(nu):
        ring = []
        for k in range(nt):
            th = TAU * k / nt
            a = abs(math.atan2(math.sin(th), math.cos(th)))
            low = float(np.interp(a, [0, 0.75, 1.25, 1.75, 2.3, math.pi],
                                  [front, front - 0.08, side + 0.12, side, back + 0.05, back]))
            u = low + (1 - low) * math.sin(i / (nu - 1) * math.pi / 2)
            ring.append(head.surface(min(u, 0.999), th, off * head.body.hk))
        rings.append(ring)
    return rings


# {
# "責務": { "_close_top": "下地の髪の頭頂の穴を扇状の面で塞ぐ" },
# "処理": ["中心の頂点を足す", "最上段の輪と三角形で結ぶ", "法線を揃える"],
# "引数": { "ob": "対象", "rings": "輪の列", "nt": "周の点数", "nu": "段数" },
# "戻り値": []
# }
def _close_top(ob, rings, nt, nu):
    top = sum(rings[-1], Vector()) / nt + Vector((0, 0, 0.001))
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    c = bm.verts.new(top)
    last = bm.verts[(nu - 1) * nt:nu * nt]
    for k in range(nt):
        bm.faces.new((last[k], last[(k + 1) % nt], c)).smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()


# {
# "責務": { "hair_cap": "頭を覆う下地の髪を作る" },
# "処理": ["生え際から頭頂までの面を作る", "頭頂を塞ぐ", "内側へ厚みを付ける"],
# "引数": { "head": "頭", "mat": "材質", "off": "浮き", "front": "前の生え際の高さ", "side": "横の生え際の高さ", "back": "後ろの生え際の高さ", "name": "名前" },
# "戻り値": { "ob": "下地の髪" }
# }
def hair_cap(head, mat, off=0.012, front=0.80, side=0.42, back=0.16, name="HairCap"):
    """頭を覆う下地の髪。front/side/back は各方向の生え際の高さ u。"""
    nt, nu = 96, 36
    rings = _cap_rings(head, off, front, side, back, nt, nu)
    ob = loft(name, rings, mat, cap=False)
    _close_top(ob, rings, nt, nu)
    apply_solidify(ob, 0.004, -1.0)
    return ob


# {
# "責務": { "_wave_path": "房の中心線にうねりを加える" },
# "処理": ["毛先へ向けて強くなる左右と前後の波を足す"],
# "引数": { "path": "中心線 (書き換える)", "wave": "左右の幅", "waves": "回数", "phase": "位相", "depth_wave": "前後の幅" },
# "戻り値": []
# }
def _wave_path(path, wave, waves, phase, depth_wave):
    n = len(path)
    src = [p.copy() for p in path]
    for i, p in enumerate(src):
        u = i / (n - 1)
        t = (src[min(i + 1, n - 1)] - src[max(i - 1, 0)]).normalized()
        front = Vector((0, 1, 0))
        lat = t.cross(front).normalized()
        env = max(0.0, u - 0.2) / 0.8
        a = TAU * waves * u + phase
        path[i] = p + lat * (wave * env * math.sin(a)) + front * (depth_wave * env * math.cos(a))


# {
# "責務": { "_strand_sizes": "房の長さ方向の半幅と半厚を作る" },
# "処理": ["幅の割合の列を補間して半幅と半厚にする"],
# "引数": { "width": "最大の半幅", "thick": "半厚 (省略可)", "profile": "幅の割合 (省略可)", "n": "分割数" },
# "戻り値": ["半幅の列", "半厚の列"]
# }
def _strand_sizes(width, thick, profile, n):
    profile = profile or [0.45, 0.85, 1.0, 0.92, 0.70, 0.38, 0.02]
    W = [max(0.0003, v) * width for v in catmull(profile, n)]
    T = thick if thick is not None else width * 0.46
    Th = [max(0.00025, v) * T for v in catmull(profile, n)]
    return W, Th


# {
# "責務": { "_strand_ring": "房の断面の輪を1つ作る" },
# "処理": ["外側を丸く内側を浅くした点を並べる"],
# "引数": { "p": "中心", "side": "横方向", "nrm": "外方向", "w": "半幅", "th": "半厚", "segs": "点数" },
# "戻り値": { "ring": "点の列" }
# }
def _strand_ring(p, side, nrm, w, th, segs):
    ring = []
    for k in range(segs):
        c, s = math.cos(TAU * k / segs), math.sin(TAU * k / segs)
        ring.append(p + side * (w * c) + nrm * (th * s * (1.0 if s > 0 else 0.75)
                                                - th * 0.55 * c * c))
    return ring


# {
# "責務": { "_strand_rings": "中心線に沿った断面の向きを決めて輪の列を作る" },
# "処理": ["center から外向きの方向を求め、前の輪と向きを揃える", "ねじれと回転を加える", "断面の輪を作る"],
# "引数": { "path": "中心線", "W": "半幅の列", "Th": "半厚の列", "center": "外向きの基準", "segs": "断面の点数", "twist": "ねじれ", "roll": "回転" },
# "戻り値": { "rings": "輪の列" }
# }
def _strand_rings(path, W, Th, center, segs, twist, roll):
    n = len(path)
    rings, prev = [], None
    for i, p in enumerate(path):
        t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        out = p - Vector((center.x, center.y, min(p.z, center.z)))
        out = out - t * out.dot(t)
        if out.length < 1e-5:
            out = prev or t.orthogonal()
        out.normalize()
        if prev and prev.dot(out) < 0.0:
            out = -out
        prev = out
        side = t.cross(out).normalized()
        u = i / (n - 1)
        a = twist * u + roll * min(u / 0.35, 1.0)          # 根元は頭に沿わせる
        side, nrm = side * math.cos(a) + out * math.sin(a), out * math.cos(a) - side * math.sin(a)
        rings.append(_strand_ring(p, side, nrm, W[i], Th[i], segs))
    return rings


# {
# "責務": { "_add_streak": "房の表面に毛の流れの影線を描く" },
# "処理": ["影色の材質を追加する", "外側の片寄った1列の面に割り当てる"],
# "引数": { "ob": "房", "mat": "房の材質", "n": "長さ方向の分割数", "segs": "断面の点数" },
# "戻り値": []
# }
def _add_streak(ob, mat, n, segs):
    ob.data.materials.append(_shade(mat, "Streak", 0.6))
    for i, poly in enumerate(ob.data.polygons[:(n - 1) * segs]):
        row, k = divmod(i, segs)
        u = row / (n - 1)
        # 外側の面の片寄った位置に1本。中ほどから始めて毛先の手前で消す
        if k == segs // 8 * 2 - 1 - segs // 16 and 0.32 < u < 0.90:
            poly.material_index = 1


# {
# "責務": { "strand": "先細りの髪の房を作る" },
# "処理": ["中心線を作り、指定があればうねらせる", "半幅と半厚を決める", "断面の輪を作って面にする", "太い房には影線を入れる"],
# "引数": { "points": "根元から毛先の制御点", "width": "最大の半幅", "mat": "材質", "center": "外向きの基準", "thick": "半厚", "profile": "幅の割合", "n": "長さ方向の分割", "segs": "断面の点数", "name": "名前", "twist": "毛先のねじれ", "wave": "左右のうねり", "waves": "うねりの回数", "phase": "位相", "depth_wave": "前後のうねり", "roll": "断面の回転", "streak": "影線の有無" },
# "戻り値": { "ob": "房のオブジェクト" }
# }
def strand(points, width, mat, center=None, thick=None, profile=None, n=36, segs=16,
           name="Strand", twist=0.0, wave=0.0, waves=1.5, phase=0.0, depth_wave=0.0,
           roll=0.0, streak=True):
    """先細りの髪の房。断面は平たいレンズ形で、平らな面が center の外を向く。

    points: 根元→毛先の制御点, width: 最大の半幅(m), thick: 半厚(省略時 width*0.46),
    profile: 長さ方向の幅の割合の列, twist: 毛先側のねじれ(rad)。
    wave: 毛先へ向けて大きくなる左右のうねりの幅(m), waves: うねりの回数,
    phase: うねりの位相, depth_wave: 前後方向のうねりの幅(m)。
    roll: 根元より先の断面を全体に回す角度(rad)。隣の房と向きを変えると板に見えにくい。
    streak: 太めの房の表面に毛の流れの影線を描く。
    """
    path = catmull([Vector(p) for p in points], n)
    if wave or depth_wave:
        _wave_path(path, wave, waves, phase, depth_wave)
    W, Th = _strand_sizes(width, thick, profile, n)
    center = Vector(center) if center is not None else path[0] - Vector((0, 0.1, 0))
    ob = loft(name, _strand_rings(path, W, Th, center, segs, twist, roll), mat)
    if streak and width >= 0.012 and "base_rgb" in mat:
        _add_streak(ob, mat, n, segs)
    return ob


# ====================================================================
# 衣装の部品
# ====================================================================
# {
# "責務": { "_inflate_and_slice": "素体の複製を膨らませ、指定の高さと幅で面を割る" },
# "処理": ["法線方向に膨らませる", "上下の範囲外を切り落とす", "左右の切り口の線を入れる"],
# "引数": { "bm": "素体の bmesh", "k": "倍率", "off": "膨らみ", "z_bottom": "下端", "z_top": "上端", "x_max": "左右の限界" },
# "戻り値": []
# }
def _inflate_and_slice(bm, k, off, z_bottom, z_top, x_max):
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * (off * k)
    for z, no in ((z_bottom, -1), (z_top, 1)):
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z * k), plane_no=(0, 0, no),
                               clear_outer=True)
    for sx in (-1, 1):                       # 切り口がまっすぐになるよう先に面を割る
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx * x_max * k, 0, 0), plane_no=(1, 0, 0))


# {
# "責務": { "_drop_arm_faces": "左右の限界より外の面と前腕・手の面を消す" },
# "処理": ["対象の面を選ぶ", "削除する"],
# "引数": { "bm": "bmesh", "body": "素体", "off": "膨らみ", "x_max": "左右の限界" },
# "戻り値": []
# }
def _drop_arm_faces(bm, body, off, x_max):
    k = body.k
    arm = _forearm_test(body, (off + 0.005) * k)
    doomed = [f for f in bm.faces
              if abs(f.calc_center_median().x) > x_max * k or arm(f.calc_center_median())]
    bmesh.ops.delete(bm, context="FACES", geom=doomed)


# {
# "責務": { "_object_from_bmesh": "bmesh から材質1つのオブジェクトを作る" },
# "処理": ["メッシュに書き出す", "材質とスムーズ表示を設定する", "シーンに置く"],
# "引数": { "bm": "bmesh (解放される)", "name": "名前", "mat": "材質" },
# "戻り値": { "ob": "作ったオブジェクト" }
# }
def _object_from_bmesh(bm, name, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat)
    for poly in me.polygons:
        poly.material_index = 0
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# {
# "責務": { "skin_layer": "素体の表面を少し膨らませた服の層を作る" },
# "処理": ["左右の限界を決める", "素体の複製を膨らませて切る", "腕と手の面を消す", "オブジェクトにする"],
# "引数": { "body": "素体", "name": "名前", "mat": "材質", "z_bottom": "下端", "z_top": "上端", "off": "膨らみ", "x_max": "左右の限界" },
# "戻り値": { "ob": "服のオブジェクト" }
# }
def skin_layer(body, name, mat, z_bottom, z_top, off=0.0022, x_max=None):
    """素体の表面そのものを少し外へ膨らませた服 (靴下・タイツ・水着・インナー用)。

    z_bottom〜z_top (基準高さ) の範囲を切り出す。体型がどう変わっても食い込まない。
    x_max: この |x| (基準単位) より外 (腕や手) を除く。省略時は脚の外側まで。
    前腕と手は、体の近くに置いたポーズでも切り出さない。
    """
    if x_max is None:
        x_max = max(t[1] + t[3] for t in body.leg) + 0.012
    bm = bmesh.new()
    bm.from_mesh(body.obj.data)
    _inflate_and_slice(bm, body.k, off, z_bottom, z_top, x_max)
    _drop_arm_faces(bm, body, off, x_max)
    return _object_from_bmesh(bm, name, mat)


# {
# "責務": { "_forearm_capsules": "前腕と手を覆うカプセルの一覧を作る" },
# "処理": ["前腕を4区間に分ける", "手の区間を足す"],
# "引数": { "body": "素体" },
# "戻り値": { "capsules": "(始点, 終点, 半径) の一覧" }
# }
def _forearm_capsules(body):
    k = body.k
    capsules = []
    for side in (-1, 1):
        ts = (1.0, 1.25, 1.5, 1.75, 2.0)
        for t0, t1 in zip(ts, ts[1:]):
            r = max(body.arm_radius(t0), body.arm_radius(t1))
            capsules.append((body.arm_point(side, t0)[0], body.arm_point(side, t1)[0], r))
        wrist, d, _, _ = body.hand_frame(side)
        capsules.append((wrist, wrist + d * (0.095 * k), 0.040 * k))
    return capsules


# {
# "責務": { "_forearm_test": "点が前腕か手の近くかを判定する関数を作る" },
# "処理": ["カプセルを用意して判定関数を返す"],
# "引数": { "body": "素体", "margin": "余裕" },
# "戻り値": { "test": "点を受けて真偽を返す関数" }
# }
def _forearm_test(body, margin):
    """点が前腕か手の表面 (余裕 margin) にあるかを返す関数。"""
    capsules = _forearm_capsules(body)

    # {
    # "責務": { "test": "点がいずれかのカプセル内にあるか調べる" },
    # "処理": ["各線分への距離を半径と余裕の和と比べる"],
    # "引数": { "p": "調べる点" },
    # "戻り値": { "hit": "内側なら True" }
    # }
    def test(p):
        for a, b, r in capsules:
            ab = b - a
            t = min(max((p - a).dot(ab) / ab.length_squared, 0.0), 1.0)
            if (p - a - ab * t).length < r + margin:
                return True
        return False

    return test


# {
# "責務": { "_frill_guides": "フリルの根元の点・伸びる向き・波の向きを揃える" },
# "処理": ["向きを点ごとの列にする", "輪の場合は始点を末尾に足す"],
# "引数": { "path": "根元の点列", "down": "伸びる向き", "normal": "波の向き", "closed": "輪か" },
# "戻り値": ["点列", "向きの列", "波の向きの列または None"]
# }
def _frill_guides(path, down, normal, closed):
    m = len(path)
    pts = [Vector(p) for p in path]
    downs = [Vector(d) for d in down] if isinstance(down, list) else [Vector(down)] * m
    norms = ([Vector(v) for v in normal] if isinstance(normal, list)
             else [Vector(normal)] * m if normal is not None else None)
    if closed:
        pts, downs = pts + pts[:1], downs + downs[:1]
        norms = norms + norms[:1] if norms else None
    return pts, downs, norms


# {
# "責務": { "_along": "道のりの位置 s の値を補間する" },
# "処理": ["区間を探して線形補間する"],
# "引数": { "arr": "点ごとの値", "cum": "累積距離", "s": "道のり" },
# "戻り値": { "v": "補間した値" }
# }
def _along(arr, cum, s):
    i = max(0, min(int(np.searchsorted(cum, s)) - 1, len(arr) - 2))
    f = (s - cum[i]) / max(cum[i + 1] - cum[i], 1e-9)
    return arr[i].lerp(arr[i + 1], f)


# {
# "責務": { "_frill_column": "フリルの根元から先までの1列を作る" },
# "処理": ["長さ方向に波とすその丸みを付けて点を並べる"],
# "引数": { "p": "根元", "d": "伸びる向き", "nr": "波の向き", "ph": "波の位相", "length": "長さ", "amp": "波の高さ", "scallop": "すその丸み" },
# "戻り値": { "col": "点の列" }
# }
def _frill_column(p, d, nr, ph, length, amp, scallop):
    col, rows = [], 6
    for j in range(rows):
        v = j / (rows - 1)
        ext = length * v * (1 + scallop * (abs(math.sin(ph / 2)) - 0.5) * 2 * v)
        col.append(p + d * ext + nr * (amp * math.sin(ph) * v ** 0.8))
    return col


# {
# "責務": { "_frill_columns": "フリル全体の列を道に沿って作る" },
# "処理": ["累積距離を求める", "等間隔の位置で向きを決めて列を作る"],
# "引数": { "pts": "点列", "downs": "向きの列", "norms": "波の向きの列", "closed": "輪か", "length": "長さ", "waves": "波の数", "amp": "波の高さ", "scallop": "すその丸み" },
# "戻り値": { "cols": "列の一覧" }
# }
def _frill_columns(pts, downs, norms, closed, length, waves, amp, scallop):
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + (b - a).length)
    n = max(int(waves * 10), 24)
    cols = []
    for k in range(n if closed else n + 1):
        s = cum[-1] * k / n
        p, d = _along(pts, cum, s), _along(downs, cum, s).normalized()
        if norms:
            nr = _along(norms, cum, s).normalized()
        else:
            # 波の向きの指定が無ければ進行方向と伸びる向きの外積
            tg = (_along(pts, cum, min(s + cum[-1] / n, cum[-1]))
                  - _along(pts, cum, max(s - cum[-1] / n, 0)))
            nr = tg.cross(d).normalized()
        cols.append(_frill_column(p, d, nr, TAU * waves * k / n, length, amp, scallop))
    return cols


# {
# "責務": { "_weld_seam": "輪にしたメッシュの継ぎ目を溶接する" },
# "処理": ["重なる頂点を結合して法線を揃える"],
# "引数": { "ob": "対象" },
# "戻り値": []
# }
def _weld_seam(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


# {
# "責務": { "frill": "道に沿ったフリル (波打つ帯) を作る" },
# "処理": ["根元の点と向きを揃える", "波打つ列を作って面にする", "輪なら継ぎ目を溶接する", "厚みと線幅を付ける"],
# "引数": { "path": "根元の点列", "down": "伸びる向き", "mat": "材質", "length": "長さ", "waves": "波の数", "amp": "波の高さ", "normal": "波の向き", "closed": "輪か", "thick": "厚み", "scallop": "すその丸み", "name": "名前" },
# "戻り値": { "ob": "フリル" }
# }
def frill(path, down, mat, length=0.03, waves=20, amp=0.008, normal=None, closed=False,
          thick=0.0022, scallop=0.14, name="Frill"):
    """path に沿ったフリル(波打つ帯)。

    down: 帯が伸びる向き。ベクトル1つ、または path の点ごとの列。
    normal: 波の向き(省略時は down と進行方向の外積)。closed: 輪にする。
    """
    pts, downs, norms = _frill_guides(path, down, normal, closed)
    cols = _frill_columns(pts, downs, norms, closed, length, waves, amp, scallop)
    ob = loft(name, cols + (cols[:1] if closed else []), mat, cap=False, closed=False)
    if closed:
        _weld_seam(ob)
    apply_solidify(ob, thick)
    ob["line"] = 0.0008
    return ob


# {
# "責務": { "ribbon": "平たいリボンの垂れを作る" },
# "処理": ["中心線と半幅を補間する", "横方向に点を並べる (先は V 字に切る)", "厚みと線幅を付ける"],
# "引数": { "points": "制御点", "width": "半幅", "mat": "材質", "normal": "面の向き", "thick": "厚み", "notch": "先の切れ込み", "n": "分割数", "name": "名前" },
# "戻り値": { "ob": "リボン" }
# }
def ribbon(points, width, mat, normal=(0, -1, 0), thick=0.0012, notch=True, n=20, name="Ribbon"):
    """平たいリボン(垂れ)。normal は面の向き。notch で先をV字に切る。"""
    path = catmull([Vector(p) for p in points], n)
    W = catmull(list(width), n) if hasattr(width, "__len__") else [width] * n
    nr = Vector(normal).normalized()
    cols = []
    for i, p in enumerate(path):
        t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        side = t.cross(nr).normalized()
        row = []
        for j in range(7):
            v = j / 6 * 2 - 1
            q = p + side * (v * W[i])
            if notch and i == n - 1:
                q -= t * ((1 - abs(v)) * W[i] * 0.9)
            row.append(q)
        cols.append(row)
    ob = loft(name, cols, mat, cap=False, closed=False)
    apply_solidify(ob, thick)
    ob["line"] = 0.0008
    return ob


# {
# "責務": { "_bow_ring": "蝶結びの輪の断面を1つ作る" },
# "処理": ["位置に応じた高さと厚みを決める", "しわの溝をへこませながら点を並べる"],
# "引数": { "u": "結び目からの割合", "s": "左右", "pos": "結び目", "size": "輪の長さ", "rt": "右方向", "up": "上方向", "nr": "正面方向" },
# "戻り値": { "ring": "点の列" }
# }
def _bow_ring(u, s, pos, size, rt, up, nr):
    x = size * u
    hh = size * (0.10 + 0.40 * math.sin(min(u, 0.999) * math.pi * 0.70) ** 0.9)
    tt = size * (0.07 + 0.10 * math.sin(math.pi * u))
    if u > 0.86:                       # 先を丸める
        f = math.sqrt(max(0.02, 1 - ((u - 0.86) / 0.14) ** 2))
        hh *= f
        tt *= f
    c = pos + rt * (s * x) + up * (size * 0.10 * u)
    ring = []
    for k in range(24):
        a = TAU * k / 24
        # しわの影の面が先細りになるように、隣の頂点を溝へ寄せる
        near = {1: 2, 23: 22, 11: 10, 13: 14}.get(k)
        if near is not None:
            a += TAU * (near - k) / 24 * min(1.0, u / 0.66)
        # 結び目から扇状に伸びる2本のしわ (30度と-30度の位置をへこませる)
        groove = math.exp(-((abs(math.sin(a)) - 0.5) / 0.16) ** 2)
        pinch = 1 - 0.7 * groove * max(0.0, 1 - u / 0.75)
        ring.append(c + up * (hh * math.sin(a)) + nr * (tt * math.cos(a) * pinch))
    return ring


# {
# "責務": { "_bow_loop": "蝶結びの片側の輪を作る" },
# "処理": ["断面を並べて面にする", "正面と背面の溝に影色を塗る"],
# "引数": { "s": "左右", "pos": "結び目", "size": "輪の長さ", "mat": "材質", "fold": "しわの材質", "rt": "右方向", "up": "上方向", "nr": "正面方向", "name": "名前" },
# "戻り値": { "ob": "輪" }
# }
def _bow_loop(s, pos, size, mat, fold, rt, up, nr, name):
    rings = [_bow_ring(i / 15, s, pos, size, rt, up, nr) for i in range(16)]
    ob = loft(name, rings, mat)
    ob.data.materials.append(fold)
    for i, poly in enumerate(ob.data.polygons[:15 * 24]):
        row, k = divmod(i, 24)
        # 正面と背面の溝に影色。先へ行くほど細くなって消える
        if k in (1, 10, 13, 22) and row < 10:
            poly.material_index = 1
    return ob


# {
# "責務": { "_bow_tail": "蝶結びの片側の垂れを作る" },
# "処理": ["結び目の後ろから斜め下へリボンを作る"],
# "引数": { "s": "左右", "pos": "結び目", "size": "大きさ", "mat": "材質", "rt": "右方向", "up": "上方向", "nr": "正面方向", "tail_len": "長さの倍率" },
# "戻り値": { "ob": "垂れ" }
# }
def _bow_tail(s, pos, size, mat, rt, up, nr, tail_len):
    return ribbon([pos - nr * size * 0.02,
                   pos + rt * (s * size * 0.30) - up * (size * 0.55 * tail_len) + nr * size * 0.06,
                   pos + rt * (s * size * 0.55) - up * (size * 1.25 * tail_len) + nr * size * 0.04],
                  [size * 0.12, size * 0.20, size * 0.25], mat, normal=nr)


# {
# "責務": { "_bow_knot": "蝶結びの結び目を作る" },
# "処理": ["上下に短い管を作る"],
# "引数": { "pos": "位置", "size": "大きさ", "mat": "材質", "rt": "右方向", "up": "上方向", "name": "名前" },
# "戻り値": { "ob": "結び目" }
# }
def _bow_knot(pos, size, mat, rt, up, name):
    return tube(name + "Knot", [pos - up * size * 0.19, pos + up * size * 0.19],
                size * 0.17, mat, rb=size * 0.20, up=rt, segs=16)


# {
# "責務": { "bow": "蝶結びリボンを作る" },
# "処理": ["向きを直交化する", "左右の輪", "指定があれば垂れ", "結び目の順に作る"],
# "引数": { "pos": "位置", "size": "片側の輪の長さ", "mat": "材質", "normal": "正面の向き", "up": "上の向き", "tails": "垂れの有無", "tail_len": "垂れの倍率", "knot": "結び目の材質", "name": "名前" },
# "戻り値": { "out": "作ったオブジェクトの一覧" }
# }
def bow(pos, size, mat, normal=(0, -1, 0), up=(0, 0, 1), tails=True, tail_len=1.0, knot=None,
        name="Bow"):
    """蝶結びリボン。size は片側の輪の長さ(m)、knot は結び目の材質。"""
    pos = Vector(pos)
    nr = Vector(normal).normalized()
    up = Vector(up)
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    fold = _shade(mat, "Crease")
    out = [_bow_loop(s, pos, size, mat, fold, rt, up, nr, name) for s in (-1, 1)]
    if tails:
        out += [_bow_tail(s, pos, size, mat, rt, up, nr, tail_len) for s in (-1, 1)]
    out.append(_bow_knot(pos, size, knot or mat, rt, up, name))
    return out


# {
# "責務": { "heart": "ふくらんだハートを作る" },
# "処理": ["向きを直交化する", "ハート形の輪を奥行き方向に縮めながら積む"],
# "引数": { "pos": "位置", "size": "半幅", "mat": "材質", "normal": "正面の向き", "up": "上の向き", "depth": "厚みの割合", "name": "名前" },
# "戻り値": { "ob": "ハート" }
# }
def heart(pos, size, mat, normal=(0, -1, 0), up=(0, 0, 1), depth=0.35, name="Heart"):
    """ふくらんだハート。size は半幅(m)。"""
    pos, nr = Vector(pos), Vector(normal).normalized()
    up = Vector(up)
    up = (up - nr * up.dot(nr)).normalized()
    rt = up.cross(nr).normalized()
    base = _heart2d(0, 0.12, 1.0, 48)
    rings = []
    for a in np.linspace(-math.pi / 2 * 0.93, math.pi / 2 * 0.93, 9):
        s, d = math.cos(a) ** 0.6, math.sin(a) * depth
        rings.append([pos + (rt * (x * s) + up * (z * s) + nr * d) * size for x, z in base])
    ob = loft(name, rings, mat)
    ob["line"] = 0.0007
    return ob


# ====================================================================
# 撮影 / 出力
# ====================================================================
VIEWS = {"front": 0, "angle": 35, "side": 90, "back": 180}


# {
# "責務": { "bounds": "表示中のメッシュ全体の範囲を返す" },
# "処理": ["対象を集める", "ワールド座標の最小と最大を求める"],
# "引数": { "objects": "対象 (省略時は表示中の全メッシュ)" },
# "戻り値": ["最小の座標", "最大の座標"]
# }
def bounds(objects=None):
    objs = objects or [o for o in bpy.context.scene.collection.all_objects
                       if o.type == "MESH" and not o.hide_render
                       and not all(c.hide_render for c in o.users_collection)]
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


# {
# "責務": { "_framing": "注視点と画面に収める長さを決める" },
# "処理": ["全体の範囲を求める", "省略された値を全身が入るように補う"],
# "引数": { "size": "画像サイズ", "target": "注視点 (省略可)", "frame": "縦の長さ (省略可)" },
# "戻り値": ["注視点", "縦の長さ"]
# }
def _framing(size, target, frame):
    lo, hi = bounds()
    if target is None:
        target = Vector(((lo.x + hi.x) / 2, 0, (lo.z + hi.z) / 2))
    if frame is None:
        asp = size[1] / size[0]
        width = max(abs(lo.x - target.x), abs(hi.x - target.x),
                    abs(lo.y - target.y), abs(hi.y - target.y)) * 2
        frame = max(hi.z - lo.z, width * asp) * 1.06
    return target, frame


# {
# "責務": { "_place_camera": "撮影用カメラを用意して向きと位置を決める" },
# "処理": ["カメラが無ければ作る", "レンズを設定する", "方位角と仰角から位置と向きを決める"],
# "引数": { "sc": "シーン", "view": "向き", "target": "注視点", "frame": "縦の長さ", "elev": "仰角", "lens": "焦点距離" },
# "戻り値": []
# }
def _place_camera(sc, view, target, frame, elev, lens):
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam.data.lens = lens
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36
    dist = frame * lens / 36
    az = math.radians(VIEWS.get(view, view) if isinstance(view, str) else view)
    el = math.radians(elev)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()


# {
# "責務": { "_set_background": "背景色を設定する" },
# "処理": ["World を用意して Background ノードに色を入れる"],
# "引数": { "sc": "シーン", "bg": "背景色" },
# "戻り値": []
# }
def _set_background(sc, bg):
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    if not w.node_tree:
        w.use_nodes = True
    node = w.node_tree.nodes["Background"]
    node.inputs["Color"].default_value = (*lin(bg), 1)
    node.inputs["Strength"].default_value = 1.0


# {
# "責務": { "shoot": "シーンを PNG に撮影する" },
# "処理": ["構図を決める", "カメラを置く", "背景を設定する", "レンダリングして保存する"],
# "引数": { "path": "保存先", "view": "向き", "size": "画像サイズ", "target": "注視点", "frame": "縦の長さ", "bg": "背景色", "elev": "仰角", "lens": "焦点距離" },
# "戻り値": []
# }
def shoot(path, view="front", size=(900, 1350), target=None, frame=None, bg=(252, 232, 239),
          elev=3.0, lens=110):
    """輪郭線を付けた状態で撮影する。

    view: "front" | "angle" | "side" | "back" または角度(度, +はキャラの左側へ回る)。
    target: 注視点, frame: 画面の縦に収める長さ(m)。省略時は全身を収める。
    顔の寄り: shoot(p, "front", (1000,1000), target=head.center, frame=0.34)
    """
    sc = bpy.context.scene
    target, frame = _framing(size, target, frame)
    _place_camera(sc, view, target, frame, elev, lens)
    _set_background(sc, bg)
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)


# {
# "責務": { "_pbr_material": "トゥーン材質の代わりの PBR 材質を作る (同じ元材質は使い回す)" },
# "処理": ["無ければ Principled の材質を作る", "基準色とテクスチャを写す"],
# "引数": { "m": "元の材質", "cache": "作成済みの対応表" },
# "戻り値": { "p": "PBR 材質" }
# }
def _pbr_material(m, cache):
    if m.name not in cache:
        p = bpy.data.materials.new(m.name + "_glb")
        if not p.node_tree:
            p.use_nodes = True
        b = p.node_tree.nodes["Principled BSDF"]
        b.inputs["Roughness"].default_value = 0.95
        b.inputs["Specular IOR Level"].default_value = 0.0
        b.inputs["Base Color"].default_value = (*lin(m.get("base_rgb", (200, 200, 200))), 1)
        tex = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        if tex:
            t = p.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = tex.image
            p.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
        cache[m.name] = p
    return cache[m.name]


# {
# "責務": { "_swap_for_export": "書き出し用に輪郭線を止めて材質を差し替える" },
# "処理": ["輪郭線モディファイアを非表示にする", "元の材質を控えて PBR にする"],
# "引数": { "objs": "対象", "cache": "PBR の対応表", "saved": "元の材質の控え", "hidden": "止めたモディファイアの控え" },
# "戻り値": []
# }
def _swap_for_export(objs, cache, saved, hidden):
    for o in objs:
        if "Outline" in o.modifiers:
            mod = o.modifiers["Outline"]
            hidden.append((mod, mod.show_viewport, mod.show_render))
            mod.show_viewport = mod.show_render = False
        mats = list(o.data.materials)
        saved.append((o, mats))
        for i, m in enumerate(mats):
            if not m.name.startswith("Line_"):
                o.data.materials[i] = _pbr_material(m, cache)


# {
# "責務": { "_restore_after_export": "差し替えた材質と輪郭線を元に戻す" },
# "処理": ["材質を戻す", "モディファイアの表示を戻す", "仮の材質を消す"],
# "引数": { "cache": "PBR の対応表", "saved": "元の材質の控え", "hidden": "モディファイアの控え" },
# "戻り値": []
# }
def _restore_after_export(cache, saved, hidden):
    for o, mats in saved:
        for i, m in enumerate(mats):
            o.data.materials[i] = m
    for mod, v, r in hidden:
        mod.show_viewport, mod.show_render = v, r
    for p in cache.values():
        bpy.data.materials.remove(p)


# {
# "責務": { "export_glb": "モデルを GLB に書き出す" },
# "処理": ["対象を集めて選択する", "書き出し用の材質に差し替える", "書き出す", "元に戻す"],
# "引数": { "path": "保存先", "objects": "対象 (省略時は表示中の全メッシュ)" },
# "戻り値": []
# }
def export_glb(path, objects=None):
    """GLB に書き出す。トゥーン材質は色/テクスチャだけの PBR に置き換え、輪郭線は外す。"""
    objs = objects or [o for o in bpy.context.scene.collection.all_objects
                       if o.type == "MESH" and not all(c.hide_render for c in o.users_collection)]
    cache, saved, hidden = {}, [], []
    for o in bpy.context.scene.collection.all_objects:
        o.select_set(o in objs)
    _swap_for_export(objs, cache, saved, hidden)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(path), export_format="GLB",
                              use_selection=True, export_apply=True)
    _restore_after_export(cache, saved, hidden)


# {
# "責務": { "_bad_edges": "1オブジェクトの非多様体辺を輪郭線抜きで数える" },
# "処理": ["輪郭線を一時的に止める", "適用後のメッシュの辺を調べる", "表示を戻す"],
# "引数": { "o": "対象", "dg": "現在の depsgraph" },
# "戻り値": ["非多様体辺の数", "最新の depsgraph"]
# }
def _bad_edges(o, dg):
    mod = o.modifiers.get("Outline")
    shown = mod.show_viewport if mod else False
    if shown:
        mod.show_viewport = False
        dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bad = sum(not e.is_manifold for e in bm.edges)
    bm.free()
    ev.to_mesh_clear()
    if shown:
        mod.show_viewport = True
    return bad, dg


# {
# "責務": { "check": "穴や壊れた辺のあるメッシュを調べる" },
# "処理": ["各メッシュの非多様体辺を数える", "0 でないものだけ返す"],
# "引数": { "objects": "対象 (省略時は全メッシュ)" },
# "戻り値": { "out": "{名前: 数}" }
# }
def check(objects=None):
    """非多様体辺の数を返す (モディファイア適用後・輪郭線を除く)。{名前: 数}。"""
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for o in objects or [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]:
        bad, dg = _bad_edges(o, dg)
        if bad:
            out[o.name] = bad
    return out


# ====================================================================
# グループ / 着せ替え / 貫通検査
# ====================================================================
OUTFITS = {}        # 名前 -> build(body)


# {
# "責務": { "group": "with 内で作ったオブジェクトをコレクションにまとめる" },
# "処理": ["コレクションを用意する", "前後の差分のオブジェクトを移す"],
# "引数": { "name": "コレクション名" },
# "戻り値": { "col": "コレクション" }
# }
@contextlib.contextmanager
def group(name):
    """この with 内で作ったオブジェクトをコレクション name にまとめる。"""
    root = bpy.context.scene.collection
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in root.children:
        root.children.link(col)
    before = set(root.objects)
    yield col
    for ob in [o for o in root.objects if o not in before]:
        col.objects.link(ob)
        root.objects.unlink(ob)


# {
# "責務": { "show_group": "コレクションの表示を切り替える" },
# "処理": ["存在すればレンダーと画面の表示を設定する"],
# "引数": { "name": "コレクション名", "visible": "表示するか" },
# "戻り値": []
# }
def show_group(name, visible=True):
    col = bpy.data.collections.get(name)
    if col:
        col.hide_render = col.hide_viewport = not visible


# {
# "責務": { "register_outfit": "衣装を名前で登録する" },
# "処理": ["登録表に入れる"],
# "引数": { "name": "衣装名", "build": "素体を受けて服を作る関数" },
# "戻り値": []
# }
def register_outfit(name, build):
    """衣装を登録する。build(body) は服のオブジェクトを作る関数。"""
    OUTFITS[name] = build


# {
# "責務": { "wear": "衣装を着せる" },
# "処理": ["他の衣装を隠す", "未作成なら作って輪郭線を付ける", "着せる衣装を表示する"],
# "引数": { "body": "素体", "name": "衣装名" },
# "戻り値": { "col": "衣装のコレクション" }
# }
def wear(body, name):
    """衣装 name を着せる。未作成なら作る (輪郭線も付ける)。他の衣装は非表示にする。"""
    for other in [c.name for c in bpy.data.collections if c.name.startswith("Outfit_")]:
        show_group(other, False)
    cname = "Outfit_" + name
    if not bpy.data.collections.get(cname):
        with group(cname) as col:
            OUTFITS[name](body)
        for ob in col.objects:
            _outline_default(ob)
    show_group(cname, True)
    return bpy.data.collections[cname]


# {
# "責務": { "undress": "衣装を脱がせる" },
# "処理": ["対象の衣装を決める", "消すか隠す"],
# "引数": { "name": "衣装名 (省略で全部)", "delete": "オブジェクトごと消すか" },
# "戻り値": []
# }
def undress(name=None, delete=False):
    """衣装を脱ぐ (name 省略で全部)。delete=True ならオブジェクトごと消す。"""
    names = ["Outfit_" + name] if name else [c.name for c in bpy.data.collections
                                             if c.name.startswith("Outfit_")]
    for cname in names:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        if delete:
            for ob in list(col.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.collections.remove(col)
        else:
            show_group(cname, False)


# {
# "責務": { "_outline_default": "服のオブジェクトに材質色から決めた輪郭線を付ける" },
# "処理": ["対象外を除く", "線の色と太さを決めて付ける"],
# "引数": { "ob": "対象" },
# "戻り値": []
# }
def _outline_default(ob):
    if ob.type != "MESH" or "Outline" in ob.modifiers or not ob.data.materials:
        return
    col = ob.get("line_color")
    if col is None:
        rgb = ob.data.materials[0].get("base_rgb", (200, 200, 200))
        col = (rgb[0] * 0.45, rgb[1] * 0.34, rgb[2] * 0.48)
    w = ob.get("line", 0.0012)
    if w > 0:
        outline(ob, w, tuple(int(v) for v in col))


# {
# "責務": { "_mesh_data": "輪郭線抜き・モディファイア適用後の頂点と面を集める" },
# "処理": ["輪郭線を止める", "全オブジェクトの頂点と面を連結する", "表示を戻す"],
# "引数": { "objects": "対象の一覧" },
# "戻り値": ["頂点座標の列", "面の頂点番号の列"]
# }
def _mesh_data(objects):
    """モディファイア適用後(輪郭線を除く)の頂点と面。"""
    mods = [o.modifiers["Outline"] for o in objects if "Outline" in o.modifiers]
    state = [m.show_viewport for m in mods]
    for m in mods:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objects:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        n = len(verts)
        verts += [v.co.copy() for v in me.vertices]
        polys += [[n + i for i in p.vertices] for p in me.polygons]
        ev.to_mesh_clear()
    for m, v in zip(mods, state):
        m.show_viewport = v
    return verts, polys


# {
# "責務": { "_count_inside": "素体の内側へ潜った服の頂点を数える" },
# "処理": ["服の各頂点の最寄りの素体面を調べる", "袖ぐりを除いて内側の点を数える"],
# "引数": { "body": "素体", "gverts": "服の頂点", "B": "素体の BVH", "tol": "許容差" },
# "戻り値": { "inside": "潜った頂点数" }
# }
def _count_inside(body, gverts, B, tol):
    inside = 0
    for v in gverts:
        loc, nr, _, dist = B.find_nearest(v)
        if loc.z > 1.09 * body.k and abs(loc.x) > 0.070 * body.params.shoulder * body.k \
                and loc.z < 1.22 * body.k:
            continue                                 # 袖ぐり
        if tol < dist < 0.05 and (v - loc).dot(nr) < 0:
            inside += 1
    return inside


# {
# "責務": { "_axis_point": "素体の頂点に対応する胴か脚の軸上の点を返す" },
# "処理": ["胴の高さなら中心軸", "脚の高さなら脚の軸", "それ以外は対象外にする"],
# "引数": { "body": "素体", "v": "素体の頂点" },
# "戻り値": { "axis": "軸上の点。対象外なら None" }
# }
def _axis_point(body, v):
    k = body.k
    z = v.z / k
    if 0.90 <= z <= 1.12:                        # 胴
        if abs(v.x / k) > body.section(z)[0] - 0.008:
            return None
        return Vector((0, 0, v.z))
    if 0.10 <= z <= 0.66:                        # 脚
        zs = [t[0] for t in body.leg][::-1]
        x = float(np.interp(z, zs, [t[1] for t in body.leg][::-1])) * k
        y = float(np.interp(z, zs, [t[2] for t in body.leg][::-1])) * k
        return Vector((math.copysign(x, v.x), y, v.z))
    return None


# {
# "責務": { "_outer_garment": "軸から外向きに見ていちばん外側の服までの距離を返す" },
# "処理": ["当たった面の先へ光線を進めて繰り返す"],
# "引数": { "G": "服の BVH", "axis": "軸上の点", "dn": "外向き" },
# "戻り値": { "far": "距離。服が無ければ負" }
# }
def _outer_garment(G, axis, dn):
    origin, far = axis, -1.0
    for _ in range(12):
        hit = G.ray_cast(origin, dn, 0.5)
        if hit[0] is None:
            break
        far = (hit[0] - axis).length
        origin = hit[0] + dn * 1e-5
    return far


# {
# "責務": { "_count_poke": "服の外へ突き出た素体の頂点を数える" },
# "処理": ["胴と脚の頂点ごとに軸からの向きを求める", "服の距離と比べる"],
# "引数": { "body": "素体", "bverts": "素体の頂点", "G": "服の BVH", "tol": "許容差" },
# "戻り値": ["突き出た数", "調べた数"]
# }
def _count_poke(body, bverts, G, tol):
    poke = covered = 0
    for v in bverts:
        axis = _axis_point(body, v)
        if axis is None:
            continue
        d = v - axis
        d.z = 0
        if d.length < 1e-5:
            continue
        far = _outer_garment(G, axis, d.normalized())
        if far < 0:
            continue                                 # 服が無い所は対象外
        covered += 1
        if far < d.length - tol:
            poke += 1
    return poke, covered


# {
# "責務": { "penetration": "素体が服を突き抜けている量を数える" },
# "処理": ["素体と服の BVH を作る", "潜った服の頂点を数える", "突き出た素体の頂点を数える"],
# "引数": { "body": "素体", "garments": "服の一覧", "tol": "許容差" },
# "戻り値": { "result": "{inside, poke, covered}" }
# }
def penetration(body, garments, tol=0.0015):
    """素体が服を突き抜けている量を数える。{"inside": 服の頂点で素体に潜った数,
    "poke": 胴と脚で服の外に出た素体の頂点数, "covered": 調べた素体の頂点数}。

    poke は、胴や脚の軸から外向きに見て、素体の頂点より内側にしか服が無い点。
    inside は肩の袖ぐり (腕が服を通り抜ける所) を数えない。
    """
    bverts, bpolys = _mesh_data([body.obj])
    gverts, gpolys = _mesh_data(garments)
    B = BVHTree.FromPolygons(bverts, bpolys)
    G = BVHTree.FromPolygons(gverts, gpolys)
    inside = _count_inside(body, gverts, B, tol)
    poke, covered = _count_poke(body, bverts, G, tol)
    return {"inside": inside, "poke": poke, "covered": covered}


# {
# "責務": { "side_by_side": "画像を横に並べて保存する" },
# "処理": ["各画像の画素を読む", "横に連結して PNG で保存する"],
# "引数": { "paths": "画像のパス一覧", "out": "保存先" },
# "戻り値": []
# }
def side_by_side(paths, out):
    """同じ高さの画像を横に並べて保存する。"""
    arrs = []
    for p in paths:
        im = bpy.data.images.load(os.path.abspath(p))
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        arrs.append(a.reshape(h, w, 4))
        bpy.data.images.remove(im)
    a = np.concatenate(arrs, axis=1)
    im = bpy.data.images.new("sbs", a.shape[1], a.shape[0], alpha=True)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw = os.path.abspath(out)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


# ====================================================================
# Blender の画面 (アドオンとして入れた場合)
# ====================================================================
# {
# "責務": { "_unused_body_name": "まだ使われていない素体の名前を返す" },
# "処理": ["Body, Body2, … の順に空きを探す"],
# "引数": {},
# "戻り値": { "name": "名前" }
# }
def _unused_body_name():
    name, i = "Body", 1
    while bpy.data.objects.get(name):
        i += 1
        name = f"Body{i}"
    return name


# {
# "責務": { "_attach_new_parts": "追加した素体と頭に輪郭線を付けて素体の子にする" },
# "処理": ["レンダー時だけの輪郭線を付ける", "素体以外を子にする"],
# "引数": { "body": "素体", "new": "追加されたオブジェクト" },
# "戻り値": []
# }
def _attach_new_parts(body, new):
    for o in new:
        outline(o, o.get("line", 0.0012))
        o.modifiers["Outline"].show_viewport = False    # レンダー時だけ線を出す
        if o is not body.obj:
            o.parent = body.obj


# {
# "責務": { "MMD_OT_add_body": "体型を指定して素体 (頭つき) を追加する操作" },
# "フィールド": { "bl_idname": "操作の識別子", "bl_label": "表示名", "bl_options": "操作の性質", "__annotations__": "体型の各項目のプロパティ" }
# }
class MMD_OT_add_body(bpy.types.Operator):
    """体型を指定して素体(頭つき)を追加する"""
    bl_idname = "mmd.add_body"
    bl_label = "MMD 素体を追加"
    bl_options = {"REGISTER", "UNDO"}

    # soft_min/soft_max はドラッグの範囲。数値を打てばその外も指定できる。
    __annotations__ = {k: bpy.props.FloatProperty(
        name=label, default=d, min=lo, soft_min=d * 0.7, soft_max=d * 1.4,
        **({"max": HEAD_MAX} if k == "head" else {}))
        for k, (label, d, lo) in PARAM_SPEC.items()}

    # {
    # "責務": { "poll": "オブジェクトモードでだけ使えるようにする" },
    # "処理": ["モードを確かめる"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "ok": "使えるなら True" }
    # }
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    # {
    # "責務": { "execute": "素体と頭を作って選択状態にする" },
    # "処理": ["素体と頭を作る", "輪郭線と親子を設定する", "素体を選んでカーソル位置へ置く"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "result": "完了状態" }
    # }
    def execute(self, context):
        name = _unused_body_name()
        col = context.scene.collection
        before = set(col.all_objects)
        context.view_layer.active_layer_collection = context.view_layer.layer_collection
        body = Body(BodyParams(**{k: getattr(self, k) for k in PARAM_SPEC}), name=name)
        face = face_texture(name + "FaceTex", mouth="smile", highlight=None)
        Head(body, face, name=name + "Head")
        _attach_new_parts(body, [o for o in col.all_objects if o not in before])
        for o in context.selected_objects:
            o.select_set(False)
        body.obj.select_set(True)
        context.view_layer.objects.active = body.obj
        body.obj.location = context.scene.cursor.location
        return {"FINISHED"}


# {
# "責務": { "MMD_OT_load_outfits": "衣装を登録するスクリプトを読み込む操作" },
# "フィールド": { "bl_idname": "操作の識別子", "bl_label": "表示名", "filepath": "読み込むファイル" }
# }
class MMD_OT_load_outfits(bpy.types.Operator):
    """register_outfit() を呼ぶ衣装スクリプト(.py)を読み込む"""
    bl_idname = "mmd.load_outfits"
    bl_label = "衣装ファイルを読み込む"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")

    # {
    # "責務": { "invoke": "ファイル選択画面を開く" },
    # "処理": ["ファイル選択を登録する"],
    # "引数": { "context": "Blender の文脈", "event": "起動イベント" },
    # "戻り値": { "result": "入力待ち状態" }
    # }
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    # {
    # "責務": { "execute": "選んだ衣装スクリプトを実行する" },
    # "処理": ["このモジュールを mmd_base として登録する", "ファイルを読み込んで実行する"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "result": "完了状態" }
    # }
    def execute(self, context):
        import importlib.util
        import sys
        sys.modules.setdefault("mmd_base", sys.modules[__name__])
        path = bpy.path.abspath(self.filepath)
        spec = importlib.util.spec_from_file_location(
            os.path.splitext(os.path.basename(path))[0], path)
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        return {"FINISHED"}


# {
# "責務": { "_outfit_items": "衣装の選択肢を作る" },
# "処理": ["登録名を選択肢にする (無ければ「衣装なし」)", "参照が消えないように保持する"],
# "引数": { "self": "操作", "context": "Blender の文脈" },
# "戻り値": { "items": "選択肢の一覧" }
# }
def _outfit_items(self, context):
    _outfit_items.cache = [(n, n, "") for n in OUTFITS] or [("NONE", "(衣装なし)", "")]
    return _outfit_items.cache


# {
# "責務": { "_active_body": "操作対象の素体を探す" },
# "処理": ["選択中のオブジェクトから親をたどる", "無ければシーン内の素体を使う"],
# "引数": { "context": "Blender の文脈" },
# "戻り値": { "ob": "素体オブジェクト。無ければ None" }
# }
def _active_body(context):
    ob = context.active_object
    while ob and "mmd_body" not in ob:
        ob = ob.parent
    return ob or next((o for o in context.scene.objects if "mmd_body" in o), None)


# {
# "責務": { "MMD_OT_wear": "選んだ素体に衣装を着せる操作" },
# "フィールド": { "bl_idname": "操作の識別子", "bl_label": "表示名", "bl_options": "操作の性質", "outfit": "着せる衣装" }
# }
class MMD_OT_wear(bpy.types.Operator):
    """選んだ素体に衣装を着せる"""
    bl_idname = "mmd.wear"
    bl_label = "衣装を着せる"
    bl_options = {"REGISTER", "UNDO"}
    outfit: bpy.props.EnumProperty(name="衣装", items=_outfit_items)

    # {
    # "責務": { "poll": "素体があるときだけ使えるようにする" },
    # "処理": ["モードと素体の有無を確かめる"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "ok": "使えるなら True" }
    # }
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_body(context) is not None

    # {
    # "責務": { "execute": "衣装を着せる" },
    # "処理": ["未読み込みなら中止する", "素体を復元して着せる"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "result": "完了か中止の状態" }
    # }
    def execute(self, context):
        if self.outfit not in OUTFITS:
            self.report({"ERROR"}, "衣装が読み込まれていません")
            return {"CANCELLED"}
        wear(Body.from_object(_active_body(context)), self.outfit)
        return {"FINISHED"}


# {
# "責務": { "MMD_OT_undress": "衣装を外す操作" },
# "フィールド": { "bl_idname": "操作の識別子", "bl_label": "表示名", "bl_options": "操作の性質", "delete": "消すかどうか" }
# }
class MMD_OT_undress(bpy.types.Operator):
    """衣装を外す (非表示。「削除」を入れると消す)"""
    bl_idname = "mmd.undress"
    bl_label = "衣装を外す"
    bl_options = {"REGISTER", "UNDO"}
    delete: bpy.props.BoolProperty(name="削除", default=False)

    # {
    # "責務": { "execute": "全衣装を外す" },
    # "処理": ["undress を呼ぶ"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": { "result": "完了状態" }
    # }
    def execute(self, context):
        undress(delete=self.delete)
        return {"FINISHED"}


# {
# "責務": { "_draw_group_toggles": "衣装・髪・小物の表示切り替えボタンを並べる" },
# "処理": ["対象のコレクションを集める", "ボタンを置く"],
# "引数": { "col": "配置先のレイアウト" },
# "戻り値": []
# }
def _draw_group_toggles(col):
    cols = [c for c in bpy.data.collections if c.name.startswith(("Outfit_", "Hair", "Acc"))]
    if cols:
        col.separator()
    for c in cols:
        col.prop(c, "hide_viewport", text=c.name, invert_checkbox=True, toggle=True)


# {
# "責務": { "MMD_PT_panel": "サイドバーの「MMD 素体」パネル" },
# "フィールド": { "bl_label": "見出し", "bl_space_type": "表示する画面", "bl_region_type": "表示する領域", "bl_category": "タブ名" }
# }
class MMD_PT_panel(bpy.types.Panel):
    bl_label = "MMD 素体"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD"

    # {
    # "責務": { "draw": "パネルの中身を描く" },
    # "処理": ["素体と衣装の操作ボタンを置く", "表示切り替えを置く"],
    # "引数": { "context": "Blender の文脈" },
    # "戻り値": []
    # }
    def draw(self, context):
        col = self.layout.column()
        col.operator("mmd.add_body")
        col.separator()
        col.operator("mmd.load_outfits")
        col.operator_menu_enum("mmd.wear", "outfit", text="衣装を着せる")
        col.operator("mmd.undress")
        _draw_group_toggles(col)


_CLASSES = (MMD_OT_add_body, MMD_OT_load_outfits, MMD_OT_wear, MMD_OT_undress, MMD_PT_panel)


# {
# "責務": { "register": "アドオンのクラスを登録する" },
# "処理": ["順に登録する"],
# "引数": {},
# "戻り値": []
# }
def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


# {
# "責務": { "unregister": "アドオンのクラスの登録を外す" },
# "処理": ["逆順に外す"],
# "引数": {},
# "戻り値": []
# }
def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)
