"""メイドの髪型の定義と、髪型の生成・切り替え。
作る仕組みは hair_style.py、考え方と GUI 向けの関数は docs/hair_guide.md。

- vr_maid.py は build() (服の前) と finish() (ポーズの後) を呼ぶ。V は vr_maid モジュール。
- GUI などは set_style(V, arm, key, ...) / make(V, arm, key, ...) を呼ぶ。髪型はコレクション "hair_<key>" に入る。
座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。
房は 1 本ずつ別の島で、頂点グループ lock_<名前> を持つ (揺れ骨はここに付ける)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, colorsys, math, os, random, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hair_style
from hair_style import HEAD_BONE

STYLES = {"twintail": "ツインテール", "long": "ロングストレート", "bob": "ボブ", "ponytail": "ポニーテール"}
DEFAULT_STYLE = "twintail"
# 色の名前 → 基準色 (sRGB)。color には名前か (r, g, b) を渡す。None は今のメイドの藤色
COLORS = {"lilac": None, "pink": (248, 190, 214), "blonde": (246, 220, 160), "brown": (150, 108, 92),
          "black": (84, 76, 100), "silver": (222, 222, 232), "blue": (168, 200, 246)}
LIMITS = {"length": (0.5, 1.3), "volume": (0.7, 1.4), "spread": (0.6, 1.4), "bang_length": (0.7, 1.15)}

PALETTE = {
    # 根元 → 桃寄りの薄紫 → 毛先は青紫
    "stops": [0.0, 0.16, 0.42, 0.72, 1.0],
    "grad": [(224, 188, 244), (238, 202, 248), (232, 200, 250), (212, 198, 252), (192, 204, 252)],
    "dark": (182, 142, 224), "light": (253, 240, 255), "ring": (255, 242, 255),
    "shadow": (0.80, 0.66, 0.88), "shadow_back": (0.77, 0.64, 0.88),
}


def palette(color):
    """基準色に合わせて、明暗の関係を保ったまま色を移す。"""
    color = COLORS.get(color, color) if isinstance(color, str) else color
    if color is None:
        return PALETTE
    base = colorsys.rgb_to_hsv(*[c / 255 for c in (232, 200, 250)])
    target = colorsys.rgb_to_hsv(*[c / 255 for c in color])

    def move(c):
        h, s, v = colorsys.rgb_to_hsv(*[x / 255 for x in c])
        h = (target[0] + h - base[0]) % 1.0
        s = min(1.0, s * target[1] / base[1])
        v = min(1.0, v * target[2] / base[2])
        return tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))

    top = max(color)
    shadow = tuple(0.56 + 0.30 * c / top for c in color)
    return {"stops": PALETTE["stops"], "grad": [move(c) for c in PALETTE["grad"]], "dark": move(PALETTE["dark"]),
            "light": move(PALETTE["light"]), "ring": move(PALETTE["ring"]), "shadow": shadow,
            "shadow_back": tuple(c * 0.97 for c in shadow)}


# ---------------------------------------------------------------- 髪型の定義
# 地肌の流れ: つむじから放射する束 (az: 0 = 前, 180 = 後ろ, 毛先の高さ)。横は耳の上で止める
CROWN = {"radial": [(az, -32 if abs(az - 180) < 70 else -12 if abs(az - 180) < 100 else 8)
                    for az in range(48, 313, 15)],
         "twist": 7, "w": 0.047, "top": (-36, -13, 11, 35)}

# 前髪: (名前, 根元 x, [(x, z) ...], 幅, 浮き)。中央は交差させ、目の上は隙間を空ける
BANGS = [
        # 中央: 眉間へ落ちる束と、それを斜めに横切る束
        ("b_mid", 0.022, [(0.012, 0.165), (0.004, 0.122), (-0.004, 0.084), (-0.009, 0.050)], 0.022, 0.0075),
        ("b_cross", -0.020, [(-0.014, 0.168), (-0.004, 0.130), (0.009, 0.102), (0.019, 0.078)], 0.020, 0.0100),
        ("b_mid2", -0.004, [(-0.012, 0.160), (-0.018, 0.122), (-0.017, 0.094), (-0.011, 0.074)], 0.016, 0.0045),
        # +x 側: 外へ流れる束
        ("b_r1", 0.012, [(0.026, 0.166), (0.034, 0.128), (0.033, 0.104), (0.023, 0.083)], 0.028, 0.0050),
        ("b_r2", 0.028, [(0.047, 0.164), (0.058, 0.128), (0.058, 0.106), (0.049, 0.087)], 0.026, 0.0035),
        ("b_rw", 0.018, [(0.030, 0.155), (0.038, 0.118), (0.045, 0.098), (0.040, 0.083)], 0.006, 0.0095),
        ("b_r3", 0.044, [(0.068, 0.152), (0.079, 0.114), (0.080, 0.082), (0.070, 0.048)], 0.024, 0.0060),
        # 下に敷く束 (すき間を少しだけ埋める)
        ("b_u1", 0.022, [(0.024, 0.165), (0.027, 0.130), (0.024, 0.106), (0.012, 0.086)], 0.022, 0.0015),
        ("b_u2", -0.026, [(-0.026, 0.165), (-0.030, 0.130), (-0.026, 0.108), (-0.015, 0.090)], 0.022, 0.0015),
        ("b_u3", 0.040, [(0.055, 0.155), (0.069, 0.118), (0.068, 0.095), (0.060, 0.080)], 0.022, 0.0012),
        ("b_u4", -0.044, [(-0.058, 0.155), (-0.070, 0.116), (-0.070, 0.095), (-0.063, 0.078)], 0.022, 0.0012),
        # -x 側
        ("b_l1", -0.016, [(-0.030, 0.166), (-0.038, 0.128), (-0.037, 0.103), (-0.027, 0.084)], 0.029, 0.0050),
        ("b_l2", -0.034, [(-0.050, 0.163), (-0.061, 0.127), (-0.060, 0.102), (-0.053, 0.086)], 0.025, 0.0035),
        ("b_lw", -0.010, [(-0.026, 0.152), (-0.041, 0.116), (-0.048, 0.098), (-0.058, 0.078)], 0.006, 0.0095),
        ("b_l3", -0.048, [(-0.070, 0.150), (-0.080, 0.110), (-0.079, 0.078), (-0.069, 0.050)], 0.024, 0.0060),
]

# もみあげと横 (右側を書いて左右に写す)。("clear", x, y, z) は胸より手前へ
FRAME = [
    {"name": "frame", "w": 0.028, "th": 0.009, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.040, 0.066, 0.200), (0.083, 0.078, 0.140), (0.101, 0.066, 0.065), (0.101, 0.062, -0.002),
             (0.091, 0.068, -0.052), (0.068, 0.078, -0.082)]},
    {"name": "frame2", "w": 0.034, "th": 0.009, "face": "head", "prof": (0.55, 0.45, 1.5),
     "pts": [(0.060, 0.050, 0.195), (0.100, 0.052, 0.125), (0.110, 0.055, 0.045), (0.108, 0.056, -0.040),
             (0.122, 0.058, -0.100), (0.118, 0.062, -0.140)]},
]
SIDES = [
    {"name": "side", "w": 0.024, "th": 0.008, "prof": (0.6, 0.35, 1.3),
     "pts": [(0.075, 0.035, 0.175), (0.109, 0.040, 0.070), (0.112, 0.048, -0.020), ("clear", 0.106, 0.050, -0.095),
             ("clear", 0.130, 0.050, -0.170), ("clear", 0.122, 0.050, -0.240), ("clear", 0.140, 0.045, -0.290)]},
    {"name": "sidew", "w": 0.007, "th": 0.0035, "gap": 0.008, "prof": (0.6, 0.3, 1.5),
     "pts": [(0.085, 0.030, 0.150), (0.116, 0.035, 0.040), (0.106, 0.045, -0.060), ("clear", 0.140, 0.040, -0.125),
             ("clear", 0.160, 0.035, -0.200), ("clear", 0.150, 0.030, -0.265)]},
]

# ツインテールの毛先の大束 3 つ: (カール角。+ で外へ)
TAIL_CURL = (70.0, -50.0, 80.0)
TAIL_GATHER = True
FLY = (2, 1.0, 1.15)         # 遊び毛の本数と、束からの離れ (最小, 最大)


def tail_locks(s, sk):
    """ツインテールの房: 3 つの大束 (波と毛先をそろえる) + 芯 + 少しの遊び毛。"""
    rnd = random.Random(21 if s > 0 else 37)
    out = []
    for i in range(12):                                     # 主な房
        g = i % 3
        ang = 2 * math.pi * i / 12 + rnd.uniform(-0.2, 0.2)
        rad = rnd.uniform(0.55, 1.05)
        length = [0.99, 0.90, 0.81][g] + rnd.uniform(-0.04, 0.02)
        ph = g * 0.75 + rnd.uniform(-0.25, 0.25) + (0.5 if s > 0 else 1.1)
        w = rnd.uniform(0.048, 0.072)
        flare = [0.07, -0.035, 0.045][g] + rnd.uniform(-0.015, 0.015)
        lk = {"name": "tail_%s%02d" % (sk, i), "ang": ang, "rad": rad, "len": length, "ph": ph,
              "amp": 0.036 + 0.004 * g, "w": w, "flare": flare, "curl": TAIL_CURL[g]}
        if TAIL_GATHER:
            lk["to"] = (2 * math.pi * g / 3 + 0.3, 0.75)
        out.append(lk)
    for i in range(3):                                      # 芯
        out.append({"name": "core_%s%d" % (sk, i), "ang": 2.1 * i, "rad": 0.2, "len": 0.84 - 0.07 * i,
                    "ph": 0.5 * i, "amp": 0.020, "w": 0.062, "flare": 0.02})
    for i in range(FLY[0]):                                 # 細い遊び毛 (根元と先は束につながる)
        ang = rnd.uniform(0, 6.3)
        out.append({"name": "fly_%s%d" % (sk, i), "ang": ang, "rad": rnd.uniform(FLY[1], FLY[2]),
                    "len": rnd.uniform(0.72, 1.0), "ph": rnd.uniform(0, 2.4), "amp": 0.042,
                    "w": rnd.uniform(0.007, 0.011), "flare": rnd.uniform(-0.05, 0.09)})
    return out


def pony_locks(s, sk):
    rnd = random.Random(31)
    out = []
    for i in range(18):
        g = i % 3
        out.append({"name": "pony_%02d" % i, "ang": 2 * math.pi * i / 18 + rnd.uniform(-0.15, 0.15),
                    "rad": rnd.uniform(0.45, 1.0), "len": [1.0, 0.93, 0.86][g] + rnd.uniform(-0.03, 0.0),
                    "ph": g * 0.7 + rnd.uniform(-0.15, 0.15), "amp": 0.016, "w": rnd.uniform(0.046, 0.064),
                    "flare": [0.03, -0.02, 0.01][g], "to": (2 * math.pi * g / 3 + 0.3, 0.6)})
    return out


BACK = {"name": "back", "seed": 13, "n": 15, "half": 0.092, "end": -0.56, "spread": 0.95, "amp": 0.027,
        "flick": 0.6, "w": (0.050, 0.068), "thin": 0.55,
        "curl": (-25, -15, 12, 15, 25), "curl_from": 0.82, "prof": (0.5, 0.45, 2.1)}


def definition(key):
    """髪型 key の区分ごとの定義。"""
    if key == "twintail":
        return {"crown": CROWN, "bangs": BANGS, "strands": FRAME + SIDES, "sheets": [BACK], "bundles": [
            # 結び目で絞り、下で広がり、先でまとまる
            {"spine": [(0.116, -0.008, 0.176), (0.180, -0.032, 0.155), (0.222, -0.050, 0.050),
                       (0.205, -0.055, -0.090), (0.250, -0.068, -0.230), (0.312, -0.078, -0.360),
                       (0.292, -0.085, -0.480), (0.335, -0.075, -0.590)],
             "radius": [(0, 0.006), (0.1, 0.030), (0.35, 0.052), (0.6, 0.064), (0.82, 0.050), (1.0, 0.042)],
             "locks": tail_locks, "points": 22, "gather": 0.8, "curl_from": 0.80, "tip": 2.1}]}
    if key == "long":
        return {"crown": CROWN, "bangs": BANGS, "strands": FRAME + SIDES, "sheets": [
            dict(BACK, n=19, half=0.108, end=-0.60, spread=0.75, amp=0.004, flick=0.15, ripple=0.2, ragged=0.5,
                 w=(0.052, 0.064), thin=0.75)]}
    if key == "bob":
        return {"crown": CROWN, "bangs": BANGS, "strands": FRAME[:1],
                "curtain": {"az": list(range(62, 299, 13)), "end": -0.058, "w": 0.050}}
    if key == "ponytail":
        return {"bangs": BANGS, "strands": FRAME,
                "pull": {"tie": 48, "w": 0.048,
                         "from": [(az, 36 if az < 50 or az > 310 else 14 if az < 100 or az > 260 else -24)
                                  for az in range(0, 360, 14)]},
                "bundles": [{"mirror": False, "points": 15, "cycles": 1.2, "front": 0.1, "side": 0.0,
                             "spine": [(0.0, -0.092, 0.180), (0.0, -0.175, 0.200), (0.004, -0.220, 0.110),
                                       (0.020, -0.200, -0.030), (0.030, -0.215, -0.170), (0.050, -0.250, -0.300),
                                       (0.085, -0.265, -0.400)],
                             "radius": [(0, 0.010), (0.1, 0.048), (0.35, 0.078), (0.65, 0.070), (1.0, 0.036)],
                             "locks": pony_locks}]}
    raise KeyError(key)


def style_of(key, color=None):
    return dict(definition(key), palette=palette(color))


# ---------------------------------------------------------------- 生成
def clamp(name, v):
    lo, hi = LIMITS[name]
    return min(max(float(v), lo), hi)


def meshes(V, arm, face, body, head, key, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None,
           prefix=""):
    """(頭の髪, 長い髪) のオブジェクトを作る (基本姿勢の座標)。長い髪が無い髪型は空のメッシュ。"""
    b = hair_style.Builder(V, head, face, body, style_of(key, color), clamp("length", length),
                           clamp("volume", volume), clamp("spread", spread), clamp("bang_length", bang_length))
    A, B = b.build()
    head_m, back_m = b.materials(prefix)
    return A.mesh(prefix + "maid_headhair", head_m), B.mesh(prefix + "back_hair", back_m)


def attach(arm, o):
    """lock_ 以外の頂点グループを外し、頭の骨に付ける。"""
    for g in list(o.vertex_groups):
        if not g.name.startswith("lock_"):
            o.vertex_groups.remove(g)
    o.vertex_groups.new(name=HEAD_BONE).add(range(len(o.data.vertices)), 1.0, "REPLACE")
    o.parent = arm
    o.modifiers.new("arm", "ARMATURE").object = arm


def build(V, arm, hair, face, body, head):
    """hair (猫耳を持つ元の髪) の髪の面を捨てて既定の髪型の頭の房を入れ、ツインテールと後ろ髪を返す。"""
    heads, tails = meshes(V, arm, face, body, head, DEFAULT_STYLE)
    head_m = heads.data.materials[0]

    # 元の髪は猫耳だけ残して、頭の房を合流させる (服の飾りの位置決めが hair の材質 0 を使う)
    bm = bmesh.new()
    bm.from_mesh(hair.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == 0], context="FACES")
    bm.to_mesh(hair.data)
    bm.free()
    hair.data.materials[0] = head_m
    if hair.data.uv_layers:
        hair.data.uv_layers[0].name = "UVMap"
    for o in bpy.context.selected_objects:
        o.select_set(False)
    heads.select_set(True)
    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()

    for g in list(hair.vertex_groups):
        if not g.name.startswith("lock_"):
            hair.vertex_groups.remove(g)
    hair.vertex_groups.new(name=HEAD_BONE).add(range(len(hair.data.vertices)), 1.0, "REPLACE")
    attach(arm, tails)
    return tails


def settle(V, arm, objs):
    """首より下の長い髪は頭の傾きを打ち消して垂らし、輪郭線を細くする。"""
    b = arm.data.bones[HEAD_BONE]
    mw = arm.matrix_world
    D = mw @ arm.pose.bones[HEAD_BONE].matrix @ b.matrix_local.inverted() @ mw.inverted()
    Di = D.inverted()
    z0 = (mw @ b.head_local).z
    for o in objs:
        for v in o.data.vertices:
            t = min(max((z0 - 0.02 - v.co.z) / 0.22, 0.0), 1.0)
            if t > 0:
                v.co = v.co.lerp(Di @ v.co, t * t * (3 - 2 * t))

    for o in objs:
        mod = o.modifiers.get("outline")
        if mod:
            mod.thickness = 0.00065          # 髪の輪郭線は細め


def place_pins(V, arm, hair):
    """ハートと×の髪飾りを、前髪の表面に置き直す。"""
    mw = arm.matrix_world
    head = mw @ arm.data.bones[HEAD_BONE].head_local
    for o in list(bpy.data.objects):
        if o.name.startswith(("pin_heart", "pin_x")):
            bpy.data.objects.remove(o)
    bvh = V.bvh_of(hair)

    def surf(x, z):
        hit = bvh.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
        return hit[0].y if hit[0] else head.y + 0.09

    V.MATS.setdefault("hotpink", V.mat("hotpink", (246, 110, 158), gloss=0.9))
    lilac, hot = V.mat("lilac", (214, 180, 246), gloss=0.9), V.MATS["hotpink"]
    bar_a = V.mat("pin", (246, 130, 184), gloss=0.9)
    bar_b = V.mat("pin_w", (255, 252, 255), shadow=(0.75, 0.66, 0.9), gloss=0.9)
    for x, z, sz, m_, bar, roll in ((0.069, 0.154, 0.021, lilac, bar_a, 0.3), (-0.073, 0.136, 0.022, hot, bar_b, -0.25)):
        z += head.z
        ymax = max(surf(x + dx, z + dz) for dx in (-0.012, 0, 0.012) for dz in (-0.012, 0, 0.012))
        p = Vector((x, ymax + 0.008, z))
        V.heart("pin_heart", p, Vector((x * 4, 1, 0.25)), sz, m_, roll=roll, group=HEAD_BONE, arm=arm)
        q = Vector((x * 1.04, 0, z - 0.029))
        for i, ang in enumerate((0.5, -0.5)):
            d = Vector((math.cos(ang), 0, math.sin(ang))) * 0.023
            pts = [q + d * t for t in (-1, -0.5, 0, 0.5, 1)]
            ys = [surf(pt.x, pt.z) for pt in pts]
            # 房の段差に沈まないよう、直線のまま全体を手前へ出す
            slope = (ys[-1] - ys[0]) / 4
            mid = max(y - slope * (j - 2) for j, y in enumerate(ys)) + 0.0055 + 0.002 * i
            pts = [Vector((pt.x, mid + slope * (j - 2), pt.z)) for j, pt in enumerate(pts)]
            V.tube("pin_x", pts, 0.0032, bar, seg=8, group=HEAD_BONE, arm=arm)


def split_head_hair(V, hair):
    """join した頭の房を猫耳から分けて、切り替えられるオブジェクトにする。"""
    lock = {g.index for g in hair.vertex_groups if g.name.startswith("lock_")}
    head = hair.copy()
    head.data = hair.data.copy()
    head.name = "maid_headhair"
    for c in hair.users_collection:
        c.objects.link(head)
    for o, drop_locks in ((hair, True), (head, False)):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        dl = bm.verts.layers.deform.verify()
        gone = [v for v in bm.verts if any(g in lock for g in v[dl].keys()) == drop_locks]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
    return head


def collection(key):
    name = "hair_" + key
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def move_to(o, c):
    for old_c in list(o.users_collection):
        old_c.objects.unlink(o)
    c.objects.link(o)


def finish(V, arm):
    """ポーズ後の仕上げ。既定の髪型をコレクション "hair_twintail" にまとめる。"""
    objs = [o for o in bpy.data.objects
            if o.type == "MESH" and any(g.name.startswith("lock_") for g in o.vertex_groups)]
    settle(V, arm, objs)
    hair = next(o for o in objs if o.name != "back_hair")
    head = split_head_hair(V, hair)
    c = collection(DEFAULT_STYLE)
    for o in (head, bpy.data.objects["back_hair"]):
        move_to(o, c)
    place_pins(V, arm, head)


# ---------------------------------------------------------------- 切り替え (GUI 用)
def find_mesh(material_key):
    return next(o for o in bpy.data.objects
                if o.type == "MESH" and any(m and material_key in m.name for m in o.data.materials))


def make(V, arm, key=DEFAULT_STYLE, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None):
    """髪型 key を作り直してコレクション "hair_<key>" に入れ、そのコレクションを返す。表示の切り替えはしない。"""
    if key not in STYLES:
        raise KeyError(key)
    c = collection(key)
    for o in list(c.objects):
        me = o.data
        bpy.data.objects.remove(o)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)
    head = arm.matrix_world @ arm.data.bones[HEAD_BONE].head_local
    objs = list(meshes(V, arm, find_mesh("Face_00_SKIN"), find_mesh("Body_00_SKIN"), head, key,
                       length, volume, spread, bang_length, color, prefix=key + "_"))
    for o in objs:
        attach(arm, o)
        V.add_outline(o, 0.0009)
    settle(V, arm, objs)
    for o in objs:
        move_to(o, c)
    if key == "ponytail":                                   # 結び目のリボン
        pink = V.MATS.setdefault("pink", V.mat("pink", (250, 134, 174)))
        before = set(bpy.data.objects)
        V.bow("pony_bow", head + Vector((0.0, -0.125, 0.190)), Vector((0, -1, 0.7)).normalized(), 0.085, pink,
              tail=1.3, group=HEAD_BONE, arm=arm)
        for o in set(bpy.data.objects) - before:
            move_to(o, c)
    return c


def set_style(V, arm, key=DEFAULT_STYLE, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None):
    """髪型を作り直して表示し、他の髪型を隠す。髪飾りと結び目のリボンも合わせる。"""
    c = make(V, arm, key, length, volume, spread, bang_length, color)
    for other in STYLES:
        col = bpy.data.collections.get("hair_" + other)
        if col:
            col.hide_viewport = col.hide_render = other != key
    for o in bpy.data.objects:
        if o.name.startswith("tie_bow"):                    # ツインテールの付け根のリボン
            o.hide_viewport = o.hide_render = key != "twintail"
    place_pins(V, arm, next(o for o in c.objects if o.name.startswith(key + "_maid_headhair")))
    return c
