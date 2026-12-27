"""高精細版の部品 (hq_body / hq_face / hq_hair) を 1 体に組み上げる。衣装はメイド服。

blender -b --factory-startup --python-exit-code 1 --python hq_girl.py [-- --only front,face]
出力: output/hq/girl/ (front, angle, side, back, face の png と girl.blend, girl.glb)
--check DIR を付けると、首・表情などの確認用画像を DIR に出す。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb
import hq_body
import hq_face
import hq_hair
import girl_maid as maid

OUT = os.path.join(HERE, "output", "hq", "girl")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None
CHECK = ARGS[ARGS.index("--check") + 1] if "--check" in ARGS else None
V = Vector
TAU = math.tau

# 髪の色 (基本, 影, 毛先, 天使の輪)
LAVENDER = ((198, 169, 242), (154, 122, 212), (194, 190, 248), (244, 236, 255))
# キャラの右手は指を体の中心へ向けて親指を上にし、縦の柄を握る (高精細版の手に合わせる)
POSE = {"R": dict(maid.POSE["R"], hand_dir=(0.90, -0.22, 0.38), palm=(0.20, 1.0, 0.0),
                  curl=1.05),
        # 左手は手の甲を前へ向けて力を抜く (横向きの薄い面だと尖って見える)
    "L": dict(maid.POSE["L"], palm=(-0.35, 0.93, -0.10), curl=0.32)}


# 約6.5頭身。腰はくびれ、腿から足首へなだらかに細くする
SIZES = mb.BodyParams(height=1.50, head=0.95, underbust=0.97, bust=1.12, waist=0.95, hips=1.07,
                      thigh_upper=1.22, thigh_lower=1.08, shin=1.02)
# {
#   "責務": { "build": "1体ぶんの場面を組み立てる" },
#   "処理": ["素体と頭を作る", "髪を作る", "服を着せる", "飾りを付ける", "影と輪郭線を整える"],
#   "引数": {},
#   "戻り値": {"result": "素体と頭と髪の一覧"}
# }
def build():
    """シーンを作り直し、(body, head, 髪の一覧) を返す。"""
    mb.reset(samples=16, threads=1)
    b, head = _build_body_head()
    hair = hq_hair.make_hair(b, head, "twintail", color=LAVENDER, length=0.60,
                             band_color=(250, 150, 188), outline=False, name="HQGirlHair")
    _dress(b)
    _add_accessories(b, head, hair)
    soften()
    mb.outline_all()
    return b, head, hair


# {
#   "責務": { "_build_body_head": "素体と頭を作る" },
#   "処理": ["素体を作る", "顔の色を指定して頭を作る"],
#   "引数": {},
#   "戻り値": {"result": "素体と頭"}
# }
def _build_body_head():
    with mb.group("Body"):
        b = hq_body.HQBody(SIZES, pose=POSE, name="HQGirl")
        head = hq_face.HQHead(b, hq_face.FaceStyle(
            iris=(68, 200, 238), iris_top=(30, 56, 156), brow=(150, 108, 172),
            lash=(68, 40, 70)), name="HQGirlHead")
    return b, head


# {
#   "責務": { "_dress": "メイド服を着せて素体に合わせる" },
#   "処理": ["服を着せる", "胸元をふさぐ", "靴とエプロンとカフスとリボンを直す"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def _dress(b):
    mb.wear(b, "maid")
    yoke(b)
    with mb.group("Outfit_maid"):
        shoes(b)
        tuck_apron(b)
        fit_cuffs(b)
        lift_ribbon(b)


# {
#   "責務": { "_add_accessories": "飾りを付ける" },
#   "処理": ["頭の飾りを付ける", "しっぽを付ける", "キャンディを持たせる"],
#   "引数": {"b": "素体", "head": "頭", "hair": "髪の一覧"},
#   "戻り値": []
# }
def _add_accessories(b, head, hair):
    with mb.group("Acc"):
        head_acc(b, head, hair)
        tail(b)
        candy(b)


# {
#   "責務": { "soften": "影の境目を広げて柔らかくする" },
#   "処理": ["口以外の材質の階調ノードを調整する"],
#   "引数": {"width": "最小の半幅"},
#   "戻り値": []
# }
def soften(width=0.34):
    """肌と服の影の境目を広げて、柔らかいグラデーションにする (口の中は除く)。"""
    for m in bpy.data.materials:
        if not m.node_tree or "Mouth" in m.name:
            continue
        for n in m.node_tree.nodes:
            if n.type == "MAP_RANGE":
                _widen_ramp(n, width)


# {
#   "責務": { "_widen_ramp": "階調ノード1つの範囲を広げる" },
#   "処理": ["中心を保って入力範囲を広げる"],
#   "引数": {"n": "ノード", "width": "最小の半幅"},
#   "戻り値": []
# }
def _widen_ramp(n, width):
    lo, hi = n.inputs["From Min"].default_value, n.inputs["From Max"].default_value
    mid, half = (lo + hi) / 2, max((hi - lo) / 2, width)
    n.inputs["From Min"].default_value = mid - half
    n.inputs["From Max"].default_value = mid + half


# {
#   "責務": { "yoke": "胸元の身ごろと立ち襟を作る" },
#   "処理": ["素体の胸から上腕を切り出す", "輪郭線を付ける"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def yoke(b):
    """ブラウスの胸元から立ち襟までをふさぐ身ごろ。素体の面から切り出すので浮かない。"""
    white = maid.materials()["white"]
    with mb.group("Outfit_maid"):
        hq_body.layer(b, "Yoke", white, off=0.0048, torso=(1.165, 1.222), arm=(0.0, 0.36))
        mb.outline(bpy.data.objects["Yoke"], 0.0010, (112, 92, 128))


# {
#   "責務": { "shoes": "靴を作る" },
#   "処理": ["元の靴を消す", "靴の本体を作る", "左右のストラップと飾りを付ける"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def shoes(b):
    """足の面から切り出す丸い靴。maid の管の靴は足に合わないので置き換える。"""
    _remove_maid_shoes()
    pink = mb.toon("HQShoe", (240, 112, 162), (196, 76, 132))
    sole = mb.toon("HQSole", (255, 244, 248), (214, 196, 220))
    down = _surface_finder(_shoe_body(b, pink, sole))
    for side in (-1, 1):
        _shoe_strap(b, down, side, pink)
        _shoe_bow(b, down, side)


# {
#   "責務": { "_remove_maid_shoes": "メイド服の靴と足元の飾りを消す" },
#   "処理": ["靴と靴底と低い位置のリボンを削除する"],
#   "引数": {},
#   "戻り値": []
# }
def _remove_maid_shoes():
    for o in [o for o in bpy.context.scene.collection.all_objects
              if o.name.startswith(("Shoe", "Sole"))
              or (o.name.startswith(("Bow", "Ribbon")) and o.type == "MESH"
                  and max(v.co.z for v in o.data.vertices) < 0.12)]:
        bpy.data.objects.remove(o)


# {
#   "責務": { "_shoe_body": "靴の本体を作る" },
#   "処理": ["足の面を切り出す", "形を整える", "靴底を色分けする"],
#   "引数": {"b": "素体", "pink": "靴の材質", "sole": "底の材質"},
#   "戻り値": {"ob": "靴"}
# }
def _shoe_body(b, pink, sole):
    ob = hq_body.layer(b, "HQShoes", pink, off=0.0062, foot=True)
    ob.data.materials.append(sole)
    _shape_shoe(b, ob.data)
    _paint_sole(b, ob.data)
    ob["line"] = 0.0010 * b.k
    return ob


# {
#   "責務": { "_shape_shoe": "靴の形を整える" },
#   "処理": ["履き口を水平にする", "底を平らにする", "底を少し広げる"],
#   "引数": {"b": "素体", "me": "靴のメッシュ"},
#   "戻り値": []
# }
def _shape_shoe(b, me):
    k = b.k
    top = 0.052 * b.params.foot * k
    for v in me.vertices:
        v.co.z = max(min(v.co.z, top), 0.0)
        if v.co.z < 0.010 * k:
            cx = math.copysign(b.leg_x * k, v.co.x)
            v.co.x = cx + (v.co.x - cx) * 1.07


# {
#   "責務": { "_paint_sole": "靴底の色を分ける" },
#   "処理": ["境目の高さで面を切る", "下側を底の材質にする"],
#   "引数": {"b": "素体", "me": "靴のメッシュ"},
#   "戻り値": []
# }
def _paint_sole(b, me):
    k = b.k
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                           plane_co=(0, 0, 0.011 * k), plane_no=(0, 0, 1))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        if p.center.z < 0.011 * k:
            p.material_index = 1


# {
#   "責務": { "_surface_finder": "靴の上面の点を探す関数を作る" },
#   "処理": ["当たり判定を作る", "真下へ光線を飛ばす関数を返す"],
#   "引数": {"ob": "靴"},
#   "戻り値": {"down": "探索関数"}
# }
def _surface_finder(ob):
    me = ob.data
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons])

    # {
    #   "責務": { "down": "指定位置の靴の表面の少し上の点を返す" },
    #   "処理": ["上から光線を飛ばす"],
    #   "引数": {"x": "左右位置", "y": "前後位置"},
    #   "戻り値": {"point": "点。当たらなければ None"}
    # }
    def down(x, y):
        hit = bvh.ray_cast(V((x, y, 0.3)), V((0, 0, -1)))[0]
        return None if hit is None else hit + V((0, 0, 0.0015))
    return down


# {
#   "責務": { "_shoe_strap": "靴のストラップを1本作る" },
#   "処理": ["靴の表面に沿う点を並べて管にする"],
#   "引数": {"b": "素体", "down": "表面の探索関数", "side": "左右", "mat": "材質"},
#   "戻り値": []
# }
def _shoe_strap(b, down, side, mat):
    k, F = b.k, b.params.foot
    x = side * b.leg_x * k
    y = (0.012 - 0.050 * F) * k
    strap = [down(x + 0.030 * F * k * i / 6, y) for i in range(-6, 7)]
    mb.tube("ShoeStrap", [p for p in strap if p], 0.0052 * F, mat, rb=0.0028, up=(0, 1, 0),
            segs=10, n=24, round_ends=True)


# {
#   "責務": { "_shoe_bow": "靴のつま先のリボンを作る" },
#   "処理": ["つま先の表面にリボンを置く"],
#   "引数": {"b": "素体", "down": "表面の探索関数", "side": "左右"},
#   "戻り値": []
# }
def _shoe_bow(b, down, side):
    k, F = b.k, b.params.foot
    toe = down(side * b.leg_x * k, (0.012 - 0.092 * F) * k)
    mb.bow(toe + V((0, -0.002, 0.004)), 0.019 * F, mb.toon("HQShoeBow", (255, 178, 206)),
           normal=(0, -0.55, 0.85), up=(0, 1, 0.5), tails=False)


# {
#   "責務": { "tuck_apron": "エプロンと背中のリボンを体に寄せる" },
#   "処理": ["エプロンの当たり判定を作る", "前側を寄せる", "背中のリボンを寄せる"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def tuck_apron(b):
    """浮いて見えるエプロン (縁のフリルと飾りも一緒) と背中のリボンを体に寄せる。"""
    objs = [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]
    _tuck_front(objs)
    _tuck_back_ribbon(b, objs)


# {
#   "責務": { "_tuck_front": "エプロンと縁の飾りを内側へ寄せる" },
#   "処理": ["エプロンに近い飾りを選ぶ", "中心軸へ向けて動かす"],
#   "引数": {"objs": "メッシュ一覧"},
#   "戻り値": []
# }
def _tuck_front(objs):
    apron = next(o for o in objs if o.name.split(".")[0] == "Apron")
    bvh = BVHTree.FromPolygons([v.co.copy() for v in apron.data.vertices],
                               [list(p.vertices) for p in apron.data.polygons])
    front = [apron] + [o for o in objs
                       if o.name.startswith(("Frill", "Heart")) and _is_near(bvh, o, 0.045)]
    for o in front:
        for v in o.data.vertices:
            v.co -= V((v.co.x, v.co.y, 0)).normalized() * 0.0075


# {
#   "責務": { "_is_near": "オブジェクトが面の近くにあるか判定する" },
#   "処理": ["頂点の8割以上が距離内かを見る"],
#   "引数": {"bvh": "当たり判定", "o": "対象", "tol": "距離"},
#   "戻り値": {"near": "近ければ True"}
# }
def _is_near(bvh, o, tol):
    d = [bvh.find_nearest(v.co)[3] for v in o.data.vertices]
    return sum(x < tol for x in d) > 0.8 * len(d)


# {
#   "責務": { "_tuck_back_ribbon": "背中の大きなリボンを体へ寄せる" },
#   "処理": ["腰の後ろにあるリボンを選んで前へ動かす"],
#   "引数": {"b": "素体", "objs": "メッシュ一覧"},
#   "戻り値": []
# }
def _tuck_back_ribbon(b, objs):
    waist_y = b.torso_point(0.962, math.pi, 0.0).y
    for o in objs:
        if o.name.startswith(("Ribbon", "Bow", "Knot")):
            c = _center(o)
            if c.y > waist_y and 0.80 * b.k < c.z < 1.02 * b.k:
                for v in o.data.vertices:
                    v.co.y -= 0.012


# {
#   "責務": { "_center": "頂点の平均位置を返す" },
#   "処理": ["全頂点を平均する"],
#   "引数": {"o": "対象"},
#   "戻り値": {"center": "中心"}
# }
def _center(o):
    return sum((v.co for v in o.data.vertices), V()) / len(o.data.vertices)


# {
#   "責務": { "fit_cuffs": "手首のカフスを腕に沿わせる" },
#   "処理": ["手首の近くの部品を選ぶ", "腕の軸へ向けて絞る"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def fit_cuffs(b):
    """手首のカフスを腕に沿うまで絞る (すき間があると手が浮いて見える)。"""
    for side in (-1, 1):
        p, d = b.arm_point(side, 1.85)
        for o in bpy.context.scene.collection.all_objects:
            if o.type != "MESH" or not o.name.startswith(("Cuff", "Frill", "Heart")):
                continue
            if max((v.co - p).length for v in o.data.vertices) > 0.085 * b.k:
                continue
            _squeeze(o, p, d)


# {
#   "責務": { "_squeeze": "部品を軸に向けて絞る" },
#   "処理": ["軸方向は保ち半径方向を8割にする"],
#   "引数": {"o": "部品", "p": "軸上の点", "d": "軸の向き"},
#   "戻り値": []
# }
def _squeeze(o, p, d):
    for v in o.data.vertices:
        along = d * (v.co - p).dot(d)
        v.co = p + along + (v.co - p - along) * 0.80


# {
#   "責務": { "lift_ribbon": "胸元のリボンを手前に出す" },
#   "処理": ["胸の高さの中央の部品を選んで前へ動かす"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def lift_ribbon(b):
    """胸元のリボンを前立てのフリルより手前に出す (重なると白い断片が散って見える)。"""
    for o in bpy.context.scene.collection.all_objects:
        if o.type != "MESH" or not o.name.startswith(("Bow", "Ribbon", "Heart")):
            continue
        zs = [v.co.z for v in o.data.vertices]
        c = _center(o)
        if min(zs) > 1.06 * b.k and max(zs) < 1.20 * b.k and c.y < 0 and abs(c.x) < 0.08:
            for v in o.data.vertices:
                v.co.y -= 0.012


# {
#   "責務": { "tail": "しっぽと飾りのリボンを作る" },
#   "処理": ["材質を作る", "しっぽ本体を作る", "リボンを付ける"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def tail(b):
    """スカートの裾の下から出る猫のしっぽ。付け根は服の中に隠れる。"""
    black = mb.toon("Black", (78, 62, 84), (50, 40, 62))
    pink = mb.toon("Pink", (255, 178, 206))
    _tail_body(b, black)
    _tail_ribbons(b, pink)


# {
#   "責務": { "_tail_body": "しっぽ本体を作る" },
#   "処理": ["腰の後ろから曲線の管を伸ばす"],
#   "引数": {"b": "素体", "mat": "材質"},
#   "戻り値": []
# }
def _tail_body(b, mat):
    pts = [b.torso_point(0.815, math.pi, -0.015)]
    pts += [b.p(*v) for v in ((0.012, 0.100, 0.725), (0.050, 0.150, 0.610), (0.150, 0.195, 0.515),
                              (0.290, 0.165, 0.505), (0.385, 0.115, 0.600), (0.400, 0.095, 0.745),
                              (0.355, 0.100, 0.830))]
    mb.tube("Tail", pts, [0.011, 0.015, 0.0165, 0.017, 0.0165, 0.0155, 0.0135, 0.009], mat,
            segs=18, n=64, round_ends=True)


# {
#   "責務": { "_tail_ribbons": "しっぽのリボンを2つ付ける" },
#   "処理": ["先端寄りと中ほどに置く"],
#   "引数": {"b": "素体", "mat": "材質"},
#   "戻り値": []
# }
def _tail_ribbons(b, mat):
    mb.bow(b.p(0.402, 0.078, 0.710), 0.042, mat, tail_len=1.3)
    mb.bow(b.p(0.215, 0.160, 0.505), 0.034, mat, tail_len=1.2)


# {
#   "責務": { "candy": "キャンディを持たせる" },
#   "処理": ["握る位置と向きを決める", "柄を作る", "飴を作る"],
#   "引数": {"b": "素体"},
#   "戻り値": []
# }
def candy(b):
    """握りこぶしの中を通る柄のキャンディ。"""
    m = maid.materials()
    wrist, d, n, t = b.hand_frame(-1)
    grip = wrist + (d * 0.059 + n * 0.019) * b.k
    axis = (t + V((-0.22, -0.10, 0.10))).normalized()
    _candy_stick(grip, axis, m["white"])
    _candy_heart(grip + axis * 0.134, axis, m["pink"])


# {
#   "責務": { "_candy_stick": "キャンディの柄を作る" },
#   "処理": ["握る位置を通る管を作る"],
#   "引数": {"grip": "握る位置", "axis": "柄の向き", "mat": "材質"},
#   "戻り値": []
# }
def _candy_stick(grip, axis, mat):
    mb.tube("Stick", [grip - axis * 0.038, grip + axis * 0.030, grip + axis * 0.098], 0.0036,
            mat, segs=10, n=12, round_ends=True)


# {
#   "責務": { "_candy_heart": "ハート形の飴を作る" },
#   "処理": ["外側のハートを作る", "内側の模様を重ねる"],
#   "引数": {"c": "中心", "axis": "上の向き", "mat": "材質"},
#   "戻り値": []
# }
def _candy_heart(c, axis, mat):
    mb.heart(c, 0.042, mat, up=axis, depth=0.26, name="Candy")
    mb.heart(c + V((0, -0.0124, 0)), 0.024, mb.toon("CandyIn", (255, 146, 184), (224, 108, 160)),
             up=axis, depth=0.14, name="CandyIn")


# {
#   "責務": { "head_acc": "頭の飾りを付ける" },
#   "処理": ["頭と髪の当たり判定を作る", "ホワイトブリムを作る", "猫耳を作る", "結びリボンを作る", "ヘアピンを作る"],
#   "引数": {"b": "素体", "head": "頭", "hair": "髪の一覧"},
#   "戻り値": []
# }
def head_acc(b, head, hair):
    """ホワイトブリム・猫耳・リボン・ヘアピン。髪の表面に沿わせて置く。"""
    m = maid.materials()
    h, hk, c = b.head_h, b.hk, head.center
    on_hair = _hair_surface(head, hair, c, h)
    _white_brim(on_hair, c, hk, m)
    for s in (-1, 1):
        _cat_ear(on_hair, s, h, m)
    for ob in [o for o in hair if "_band_" in o.name]:
        _knot_ribbon(ob, hk, m["pink"])
    for s, d in ((-1, (-0.56, -0.66, 0.50)), (1, (0.60, -0.68, 0.42))):
        _hair_pin(on_hair, c, hk, s, d, m)


# {
#   "責務": { "_hair_surface": "髪の表面の点を探す関数を作る" },
#   "処理": ["頭と髪の面を集めて当たり判定にする", "探索関数を返す"],
#   "引数": {"head": "頭", "hair": "髪の一覧", "c": "頭の中心", "h": "頭の高さ"},
#   "戻り値": {"on_hair": "探索関数"}
# }
def _hair_surface(head, hair, c, h):
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for ob in [head.obj] + [o for o in hair if "_band_" not in o.name]:
        me = ob.data
        n = len(verts)
        verts += [v.co.copy() for v in me.vertices]
        polys += [[n + i for i in p.vertices] for p in me.polygons]
    bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
    del dg

    # {
    #   "責務": { "on_hair": "中心から指定方向の髪の表面の点を返す" },
    #   "処理": ["外から中心へ光線を飛ばす"],
    #   "引数": {"d": "方向", "gap": "浮き"},
    #   "戻り値": {"point": "点"}
    # }
    def on_hair(d, gap=0.0):
        d = V(d).normalized()
        hit = bvh.ray_cast(c + d * (1.5 * h), -d, 1.5 * h)[0]
        return (hit if hit is not None else c + d * (0.55 * h)) + d * gap
    return on_hair


# {
#   "責務": { "_white_brim": "ホワイトブリムを作る" },
#   "処理": ["帯の位置を決める", "帯を作る", "フリルを付ける"],
#   "引数": {"on_hair": "髪の表面の探索", "c": "頭の中心", "hk": "頭の拡大率", "m": "材質の表"},
#   "戻り値": []
# }
def _white_brim(on_hair, c, hk, m):
    band = _brim_points(on_hair, c, hk)
    mb.tube("BrimBand", band, 0.0055 * hk, m["blue"], rb=0.010 * hk, up=(0, 1, 0), segs=14, n=64,
            round_ends=True)
    _brim_frills(band, c, hk, m["white"])


# {
#   "責務": { "_brim_points": "ブリムの帯が通る点を求める" },
#   "処理": ["髪の表面までの半径を測る", "段差を拾わないようにならす"],
#   "引数": {"on_hair": "髪の表面の探索", "c": "頭の中心", "hk": "頭の拡大率"},
#   "戻り値": {"band": "帯の点"}
# }
def _brim_points(on_hair, c, hk):
    dirs = [V((math.sin(a), -0.16, math.cos(a))).normalized()
            for a in (math.radians(-68 + 136 * i / 32) for i in range(33))]
    rad = [(on_hair(d) - c).length for d in dirs]
    env = [max(rad[max(i - 1, 0):i + 2]) for i in range(33)]
    for _ in range(6):
        env = [env[0]] + [(env[i - 1] + 2 * env[i] + env[i + 1]) / 4 for i in range(1, 32)] + [env[-1]]
    return [c + d * (r - 0.001 * hk) for d, r in zip(dirs, env)]


# {
#   "責務": { "_brim_frills": "ブリムのフリルを2段付ける" },
#   "処理": ["帯の外向きに波打つ布を作る"],
#   "引数": {"band": "帯の点", "c": "頭の中心", "hk": "頭の拡大率", "mat": "材質"},
#   "戻り値": []
# }
def _brim_frills(band, c, hk, mat):
    up = [(p - c).normalized() for p in band]
    # (前後のずれ, 傾き, 長さ, 波の数)
    for dy, lean, length, waves in ((-0.004, -0.14, 0.034, 15), (0.012, 0.40, 0.022, 14)):
        mb.frill([p + u * 0.003 + V((0, dy, 0)) for p, u in zip(band[2:-2], up[2:-2])],
                 [(u + V((0, lean, 0))).normalized() for u in up[2:-2]], mat,
                 length=length * hk, waves=waves, amp=0.006, normal=(0, 1, 0))


# {
#   "責務": { "_cat_ear": "片方の猫耳を作る" },
#   "処理": ["根元と先端を決める", "外側と内側の耳を作る"],
#   "引数": {"on_hair": "髪の表面の探索", "s": "左右", "h": "頭の高さ", "m": "材質の表"},
#   "戻り値": []
# }
def _cat_ear(on_hair, s, h, m):
    root = on_hair((s * 0.76, 0.08, 0.65), -0.022)
    tip = root + V((s * 0.330 * h, 0.060 * h, 0.390 * h))
    side = (tip - root).normalized().cross(V((0, 1, 0))).normalized()
    for name, mat, sc, dy in (("CatEar", m["black"], 1.0, 0.0),
                              ("CatEarIn", m["pink"], 0.60, -0.016)):
        mb.loft(name, _cat_ear_rings((root, tip, side), h, sc, dy), mat)


# {
#   "責務": { "_cat_ear_rings": "猫耳の断面の輪を並べる" },
#   "処理": ["根元から先端へ細くする"],
#   "引数": {"frame": "根元と先端と横向き", "h": "頭の高さ", "sc": "大きさ", "dy": "前後のずれ"},
#   "戻り値": {"rings": "輪の一覧"}
# }
def _cat_ear_rings(frame, h, sc, dy):
    root, tip, side = frame
    rings = []
    for i in range(16):
        t = i / 15
        base = root.lerp(root.lerp(tip, 0.20), 1 - sc)
        p = base.lerp(base.lerp(tip, sc), t) + V((0, dy * 1.9 * (1 - t * 0.6), 0))
        w = 0.225 * h * sc * (1 - t ** 1.7) ** 0.75 + 0.0012
        d = 0.110 * h * sc * (1 - t ** 2) ** 0.6 + 0.0010
        rings.append([p + side * (w * math.cos(TAU * k / 24))
                      + V((0, d * math.sin(TAU * k / 24), 0)) for k in range(24)])
    return rings


# {
#   "責務": { "_knot_ribbon": "髪の結び目にリボンを付ける" },
#   "処理": ["結びのリングの位置を求めて手前に置く"],
#   "引数": {"ob": "結びのリング", "hk": "頭の拡大率", "mat": "材質"},
#   "戻り値": []
# }
def _knot_ribbon(ob, hk, mat):
    pts = [v.co for v in ob.data.vertices]
    mid = sum(pts, V()) / len(pts)
    s = 1 if mid.x > 0 else -1
    r = max((p - mid).length for p in pts)
    mb.bow(mid + V((s * 0.024, -r - 0.016, -0.008)), 0.052 * hk, mat,
           normal=(s * 0.45, -0.9, 0.10), up=(s * 0.25, 0, 1), tail_len=1.25)


# {
#   "責務": { "_hair_pin": "片側のヘアピンを付ける" },
#   "処理": ["ハートを置く", "下に交差する2本のピンを置く"],
#   "引数": {"on_hair": "髪の表面の探索", "c": "頭の中心", "hk": "頭の拡大率", "s": "左右", "d": "置く方向", "m": "材質の表"},
#   "戻り値": []
# }
def _hair_pin(on_hair, c, hk, s, d, m):
    p = on_hair(d, 0.004)
    nr = (p - c).normalized()
    mb.heart(p, 0.016 * hk, m["hpink"], normal=nr)
    q = on_hair((d[0] * 1.03, d[1], d[2] - 0.22), 0.004)
    nq = (q - c).normalized()
    rt = V((0, 0, 1)).cross(nq).normalized()
    upv = nq.cross(rt).normalized()
    for a in (-1, 1):
        e = (rt + upv * 0.55 * a) * 0.015 * hk
        mb.tube("Pin", [q - e, q + nq * 0.002, q + e], 0.0024,
                m["white"] if s < 0 else m["blue"], segs=10, n=10, up=nq)


# {
#   "責務": { "shots": "完成画像を撮る" },
#   "処理": ["全身の4方向と顔の拡大を撮る"],
#   "引数": {"b": "素体", "head": "頭"},
#   "戻り値": []
# }
def shots(b, head):
    os.makedirs(OUT, exist_ok=True)
    for name in ("front", "angle", "side", "back"):
        if ONLY is None or name in ONLY:
            mb.shoot(os.path.join(OUT, name + ".png"), name, (900, 1350))
    if ONLY is None or "face" in ONLY:
        mb.shoot(os.path.join(OUT, "face.png"), 8, (1000, 1000),
                 target=head.center + V((0, 0, -0.012)), frame=0.45 * b.hk)


# {
#   "責務": { "check_shots": "確認用の画像を撮る" },
#   "処理": ["首のつなぎ目を撮る", "手と頭の部位を撮る", "表情を撮る"],
#   "引数": {"b": "素体", "head": "頭", "path": "出力先"},
#   "戻り値": []
# }
def check_shots(b, head, path):
    """首のつなぎ目と表情の確認画像。"""
    os.makedirs(path, exist_ok=True)
    face = dict(target=head.center + V((0, 0, -0.04)), frame=0.26 * b.hk)
    _neck_sheets(b, head, path)
    _parts_sheet(b, head, path)
    _sheet(head, path, "morph.png", [dict(view=15, expr=m, **face) for m in hq_face.MORPHS], (420, 420))


# {
#   "責務": { "_sheet": "複数の構図を撮って1枚に並べる" },
#   "処理": ["表情を付けて撮る", "並べる", "途中の画像を消す"],
#   "引数": {"head": "頭", "path": "出力先", "name": "ファイル名", "shots_": "構図の一覧", "size": "大きさ"},
#   "戻り値": []
# }
def _sheet(head, path, name, shots_, size):
    paths = []
    for i, kw in enumerate(shots_):
        paths.append(os.path.join(path, f"_{i}.png"))
        expr = kw.pop("expr", None)
        if expr:
            head.set_expression(expr)
        mb.shoot(paths[-1], size=size, **kw)
        head.reset_expression()
    mb.side_by_side(paths, os.path.join(path, name))
    for p in paths:
        os.remove(p)


# {
#   "責務": { "_neck_sheets": "首のつなぎ目を撮る" },
#   "処理": ["通常の状態で撮る", "髪と襟を隠して撮る", "表示を戻す"],
#   "引数": {"b": "素体", "head": "頭", "path": "出力先"},
#   "戻り値": []
# }
def _neck_sheets(b, head, path):
    neck = dict(target=V((0, 0, 1.235 * b.k)), frame=0.20)
    hidden = [o for o in bpy.context.scene.collection.all_objects
              if o.name.startswith(("HQGirlHair", "Collar", "Frill"))]
    _sheet(head, path, "neck.png", [dict(view=v, **neck) for v in (0, 40, 90, 180)], (600, 600))
    for o in hidden:
        o.hide_render = True
    _sheet(head, path, "neck_bare.png", [dict(view=v, **neck) for v in (0, 40, 90, 180)], (600, 600))
    for o in hidden:
        o.hide_render = False


# {
#   "責務": { "_parts_sheet": "手と頭の部位の拡大を撮る" },
#   "処理": ["右手を3方向から撮る", "頭を2方向から撮る"],
#   "引数": {"b": "素体", "head": "頭", "path": "出力先"},
#   "戻り値": []
# }
def _parts_sheet(b, head, path):
    w = b.hand_frame(-1)[0]
    _sheet(head, path, "parts.png",
           [dict(view=0, target=w + V((0.02, 0, 0.07)), frame=0.24),
            dict(view=-60, target=w + V((0.02, 0, 0.07)), frame=0.24),
            dict(view=180, target=w + V((0.02, 0, 0.03)), frame=0.20),
            dict(view=180, target=head.center, frame=0.36),
            dict(view=90, target=head.center + V((0, 0, -0.03)), frame=0.36)], (600, 600))


# {
#   "責務": { "save": "blend と GLB を保存する" },
#   "処理": ["モディファイアを適用する", "GLB を書き出す", "線を隠して blend を保存する"],
#   "引数": {"b": "素体", "head": "頭"},
#   "戻り値": []
# }
def save(b, head):
    """表情のシェイプキーを残して blend と GLB を保存する。"""
    _apply_modifiers()
    hq_face.export_glb(os.path.join(OUT, "girl.glb"))
    _save_blend()


# {
#   "責務": { "_apply_modifiers": "輪郭線以外のモディファイアを適用する" },
#   "処理": ["GLB に厚みが残るように順に適用する"],
#   "引数": {},
#   "戻り値": []
# }
def _apply_modifiers():
    for ob in [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]:
        for mod in list(ob.modifiers):
            if mod.name != "Outline":
                bpy.context.view_layer.objects.active = ob
                while ob.modifiers[0] != mod:
                    ob.modifiers.move(ob.modifiers.find(mod.name), 0)
                bpy.ops.object.modifier_apply(modifier=mod.name)


# {
#   "責務": { "_save_blend": "blend ファイルを保存する" },
#   "処理": ["画面表示の輪郭線を切る", "画像を同梱して保存する"],
#   "引数": {},
#   "戻り値": []
# }
def _save_blend():
    for ob in bpy.context.scene.collection.all_objects:
        if "Outline" in ob.modifiers:                  # 線はレンダー時だけ
            ob.modifiers["Outline"].show_viewport = False
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "girl.blend"), compress=True)


# {
#   "責務": { "main": "組み立てから画像と保存まで実行する" },
#   "処理": ["組み立てる", "画像を撮る", "指定があれば確認画像を撮る", "全出力なら検査して保存する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    b, head, hair = build()
    shots(b, head)
    if CHECK:
        check_shots(b, head, CHECK)
    if ONLY is None:
        _report_and_save(b, head, hair)


# {
#   "責務": { "_report_and_save": "品質の数値を出して保存する" },
#   "処理": ["めり込みと髪の食い込みと非多様体を表示する", "保存する", "表情キーを表示する"],
#   "引数": {"b": "素体", "head": "頭", "hair": "髪の一覧"},
#   "戻り値": []
# }
def _report_and_save(b, head, hair):
    col = bpy.data.collections["Outfit_maid"].objects
    cloth = [o for o in col if o.name.split(".")[0]
             in ("Blouse", "Waist", "Skirt", "Petticoat", "Apron", "Sock")]
    print("RESULT penetration", mb.penetration(b, cloth))
    print("RESULT hair inside", hq_hair.inside_ratio(hair, b, head))
    print("RESULT nonmanifold", mb.check([b.obj, head.obj] + hair))
    save(b, head)
    print("RESULT keys", [k.name for k in head.obj.data.shape_keys.key_blocks])


if __name__ == "__main__":
    main()
