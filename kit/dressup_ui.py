"""着せ替え・サイズ調整の GUI (3Dビューのサイドバー N →「着せ替え」タブ)。

使い方は docs/dressup_ui.md。maid.blend を開き、Scripting タブでこのファイルを開いて実行するか、
アドオンとしてインストールする。vr_body.py / vr_maid.py / maid_hair.py / outfits.py などは
このファイルか blend の近くの blender-kit フォルダから読み込む。

衣装    = コレクション "outfit_<キー>"  (outfits.py。templates/*.py も自動で並ぶ)
髪型    = コレクション "hair_<キー>"    (maid_hair.py)
インナー = コレクション "underwear"。衣装の下に常に着たまま。
"""
bl_info = {
    "name": "着せ替え・サイズ調整",
    "blender": (5, 3, 0),
    "location": "3Dビュー > サイドバー(N) > 着せ替え",
    "category": "Object",
}

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import importlib
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

INNER = "underwear"
ROOT_COLL = "着せ替え"
GIRTH = 0.5          # 身長を変えたとき、体の太さが付いていく度合い (頭は変えない)

# 衣装と別に付け外しできる小物 (キー, 表示名, オブジェクト名の先頭)
COMMON_PARTS = (
    ("pins", "ヘアピン", ("pin_",)),
    ("hairribbon", "髪のリボン", ("tie_bow",)),
    ("ears", "猫耳", ("Hair",)),
    ("tail", "しっぽ", ("tail",)),
    ("hand", "手の小物", ("stick", "candy")),
)
# 衣装の中で外せる部品のまとまり。身頃・スカート・ズボンは衣装の切替で替える (外すとインナーだけになるため)
GROUPS = {"apron": "エプロン", "sash": "腰帯・コルセット", "strap": "肩ひも", "sleeve": "袖", "cuff": "カフス",
          "collar": "襟", "trim": "フリル", "headdress": "髪飾り", "ribbon": "胸と背中のリボン",
          "socks": "靴下", "shoes": "靴", "other": "その他"}
HAIR_COLOR_NAMES = {"lilac": "藤色", "pink": "ピンク", "blonde": "金", "brown": "茶", "black": "黒",
                    "silver": "銀", "blue": "水色"}
HAIR_LABELS = {"length": "長さ", "volume": "ボリューム", "spread": "広がり", "bang_length": "前髪の長さ"}

# (最小, 最大)。これより外は破綻しやすいので止める
LIMITS = {"height": (130.0, 210.0), "head": (0.85, 1.15), "shoulder": (0.85, 1.15), "underbust": (0.85, 1.2),
          "bust": (0.7, 1.35), "waist": (0.85, 1.25), "hip": (0.85, 1.25), "thigh_upper": (0.85, 1.2),
          "thigh_lower": (0.85, 1.2), "shin": (0.85, 1.2), "foot": (0.85, 1.2)}

_kit_dirs = []


# ---------------------------------------------------------------- 外部ファイル
def _search_dirs():
    out = []
    addon = bpy.context.preferences.addons.get(__name__)
    if addon and getattr(addon.preferences, "kit_dir", ""):
        out.append(bpy.path.abspath(addon.preferences.kit_dir))
    starts = [globals().get("__file__", "")] + [bpy.path.abspath(t.filepath) for t in bpy.data.texts if t.filepath]
    starts.append(bpy.data.filepath)
    for s in starts:
        d = os.path.dirname(os.path.abspath(s)) if s else ""
        for _ in range(4):
            if d:
                out.append(d)
                d = os.path.dirname(d)
    return out + _kit_dirs


def kit_module(name, required=False):
    if name in sys.modules:
        return sys.modules[name]
    for d in _search_dirs():
        for sub in ("", "kit", "characters", "outfits", "hair"):
            folder = os.path.join(d, sub) if sub else d
            if os.path.isfile(os.path.join(folder, name + ".py")):
                if folder not in sys.path:
                    sys.path.append(folder)
                _kit_dirs.append(d)
                return importlib.import_module(name)
    if required:
        raise RuntimeError(f"{name}.py が見つかりません。アドオン設定で blender-kit フォルダを指定してください")
    return None


def vb():
    return kit_module("vr_body", True)


def hair_module():
    return kit_module("maid_hair", True)


def maker():
    return kit_module("vr_maid", True)


# ---------------------------------------------------------------- 準備
def find_arm(context=None):
    scene = (context or bpy.context).scene
    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    return next((a for a in arms if a.get("du_ready")), arms[0] if arms else None)


def _ready(context=None):
    a = find_arm(context)
    return a if a and a.get("du_ready") else None


def _collection(name, parent):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        parent.children.link(c)
    return c


def _move(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def _has_arm(o, arm):
    return any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)


def outfit_root(key):
    c = bpy.data.collections.get("outfit_" + key)
    return c if c and len(c.objects) else None


def _sort_common(objs):
    """衣装ではない小物を付け外し用のコレクションに分ける。"""
    for o in objs:
        key = next((k for k, _, p in COMMON_PARTS if o.name.startswith(p)), None)
        if key:
            _move(o, _collection("du_" + key, _collection(ROOT_COLL, bpy.context.scene.collection)))


def setup(context=None):
    """開いている maid.blend を着せ替えできる形にする (何度呼んでもよい)。"""
    arm = find_arm(context)
    if not arm or not bpy.data.objects.get("Body"):
        raise RuntimeError("キャラクターがありません。maid.blend を開いてください")
    if arm.get("du_ready"):
        return arm
    if not outfit_root("maid") or not _built("hair_"):
        raise RuntimeError("古い形式の blend です。今の vr_maid.py で maid.blend を作り直してください")
    mod = vb()
    scene = (context or bpy.context).scene
    _sort_common([o for o in scene.objects if o.type == "MESH" and o.name.startswith(
        tuple(p for _, _, ps in COMMON_PARTS for p in ps))
        and not any(c.name.startswith(("outfit_", "hair_", INNER)) for c in o.users_collection)])
    scene.view_settings.view_transform = "Standard"      # トゥーンの色がそのまま出る表示
    arm["vrb_girth"] = GIRTH
    mod._remember(arm)
    mod.fill_skin(arm)
    mod._cache.clear()
    bind_all(arm)
    arm["du_ready"] = True
    arm["du_hair"] = {"key": current("hair_") or "twintail", "color": "lilac", **{k: 1.0 for k in HAIR_LABELS}}
    for kind, first in (("outfit_", "maid"), ("hair_", "twintail")):     # 衣装と髪型は 1 つだけ表示
        keys = _built(kind)
        _show_only(kind, current(kind) or (first if first in keys else keys[0]))
    return arm


# ---------------------------------------------------------------- 体への追従
# 服はウェイトを持つので vr_body がそのまま変形する。ウェイトの無い部品 (しっぽ、手の小物、
# インナーの縁やリボン) はここで追従させる。
class _Surface:
    """部品が追従する肌 (元の形、頭と腕を除く)。最寄りの点の部位ウェイトを返す。"""

    def __init__(self, arm):
        mod = vb()
        inf = mod._info(arm)
        o = bpy.data.objects["Body"]
        w = inf["w"][o.name]
        core = w[:, 1] + w[:, 2] + w[:, 3] < 0.5
        tri = inf["skin"][o.name][0]
        self.T = tri[core[tri].all(1)]
        self.P, self.W = mod._get(o.data, "vrb_base"), w
        self.tree = BVHTree.FromPolygons(self.P.tolist(), self.T.tolist())

    def at(self, co):
        w = np.zeros((len(co), self.W.shape[1]))
        for i, c in enumerate(co):
            loc, _, f, _ = self.tree.find_nearest(Vector(c))
            ids = self.T[f]
            a, b, cc = self.P[ids]
            v0, v1, v2 = b - a, cc - a, np.array(loc) - a
            m = np.array([[v0 @ v0, v0 @ v1], [v0 @ v1, v1 @ v1]])
            u, v = np.linalg.lstsq(m, np.array([v2 @ v0, v2 @ v1]), rcond=None)[0]
            bc = np.clip([1 - u - v, u, v], 0, 1)
            w[i] = bc / bc.sum() @ self.W[ids]
        return w


def _binding(o):
    n = o.name
    if n.startswith(("stick", "candy")):
        return "hand", "hand"
    if n.startswith("tail"):
        return "rigid", "tail"
    if "_bow" in n:
        return "rigid", n.split("_bow")[0] + "_bow"
    return "skin", ""


def bind_all(arm):
    mod = vb()
    rest = [o for o in bpy.context.scene.objects
            if o.type == "MESH" and not _has_arm(o, arm) and len(o.data.vertices) and "du_mode" not in o]
    if not rest:
        return
    surf = _Surface(arm)
    groups = {}
    for o in rest:
        mw = np.array(o.matrix_world)
        co = mod._coords(o.data.vertices, len(o.data.vertices)).astype(float)
        mod._put(o.data, "du_base", co)
        mode, grp = _binding(o)
        o["du_mode"] = mode
        world = co @ mw[:3, :3].T + mw[:3, 3]
        if mode == "skin":
            w = surf.at(world)
            mod._put(o.data, "du_wa", w[:, :3])
            mod._put(o.data, "du_wb", w[:, 3:])
        else:
            groups.setdefault(grp, []).append((o, world))
    for grp, items in groups.items():
        if grp == "hand":
            for o, _ in items:
                o["du_anchor"] = list(arm.pose.bones["J_Bip_R_Hand"].head)
            continue
        if grp == "tail":                       # 付け根を基準にする
            a = next((w for o, w in items if o.name == "tail"), items[0][1])[:16].mean(0)
        else:
            a = np.vstack([w for _, w in items]).mean(0)
        w = surf.at(a[None])
        for o, _ in items:
            o["du_anchor"], o["du_w"] = a.tolist(), w[0].tolist()


def follow(arm):
    mod = vb()
    inf = mod._info(arm)
    p = dict(arm["vrb_params"])
    k, g = mod._height_scale(inf, p), mod._girth_scale(inf, p)
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or "du_mode" not in o:
            continue
        me, mode = o.data, o["du_mode"]
        base = mod._get(me, "du_base")
        mw = np.array(o.matrix_world)
        world = base @ mw[:3, :3].T + mw[:3, 3]
        if mode == "hand":                       # 手に持つ物はポーズ後の手の移動に合わせる
            new = world + np.array(arm.pose.bones["J_Bip_R_Hand"].head) - np.array(o["du_anchor"])
        elif mode == "rigid":                    # リボンや飾りは形を保って大きさだけ合わせる
            a = np.array(o["du_anchor"])[None]
            to = mod._deform(inf, p, a, np.array(o["du_w"])[None])
            new = to + (world - a) * (k if o.name.startswith("tail") else g)     # しっぽは長さごと身長に合わせる
        else:
            w = np.hstack([mod._get(me, "du_wa"), mod._get(me, "du_wb")])
            new = mod._deform(inf, p, world, w)
        new = (new - mw[:3, 3]) @ np.linalg.inv(mw[:3, :3]).T
        me.vertices.foreach_set("co", np.asarray(new, np.float32).ravel())
        me.update()


# ---------------------------------------------------------------- サイズ
def _refresh(arm):
    bpy.context.view_layer.update()
    follow(arm)
    kit_module("outfits", True).refresh_patterns(arm)       # 柄は伸ばさず貼り直す
    tuck_inner()


def tuck_inner():
    """体型を大きくしたとき、インナーが衣装の表に出た頂点は布の内側へ戻す。
    形は毎回もとの座標から計算し直すので、ずれは積み重ならない。"""
    inner = bpy.data.collections.get(INNER)
    cloth = outfit_root(current("outfit_"))
    if not inner or not cloth:
        return
    V, P = [], []
    for o in cloth.objects:
        if o.type == "MESH" and "decor_id" not in o:
            b = len(V)
            V += [v.co.copy() for v in o.data.vertices]
            P += [[b + i for i in f.vertices] for f in o.data.polygons]
    tree = BVHTree.FromPolygons(V, P)
    for o in inner.objects:
        if o.type != "MESH":
            continue
        for v, n in zip(o.data.vertices, [x.vector.copy() for x in o.data.vertex_normals]):
            out = Vector((v.co.x, v.co.y + 0.01, 0))       # 胴の軸から外向き (縁取りやリボンは面の向きが当てにならない)
            out = n if o.name in ("bra", "panties", "drawers") else out.normalized()
            if tree.ray_cast(v.co + out * 1e-4, out, 0.08)[0] is None:
                hit = tree.ray_cast(v.co, -out, 0.025)[0]
                if hit is not None:
                    v.co = hit - out * 0.002
        o.data.update()


def set_size(arm, **changes):
    for n, v in changes.items():
        if v is not None:
            changes[n] = float(np.clip(v, *LIMITS[n]))
    p = vb().apply(arm, **changes)
    _refresh(arm)
    return p


def reset_size(arm):
    vb().reset(arm)
    _refresh(arm)


def _remember_obj(mod, o):
    me = o.data
    n = len(me.vertices)
    mod._put(me, "vrb_base", mod._coords(me.vertices, n))
    if me.shape_keys:
        for i, k in enumerate(me.shape_keys.key_blocks):
            mod._put(me, f"vrb_key{i}", mod._coords(k.data, n))


class at_default_size:
    """部品を作り足すときの枠: 元の体型に戻して作らせ、増えた部品を登録してから体型を戻す。"""

    def __init__(self, arm):
        self.arm = arm

    def __enter__(self):
        self.saved = dict(self.arm["vrb_params"])
        vb().reset(self.arm)
        bpy.context.view_layer.update()
        self.before = {o.session_uid for o in bpy.data.objects}
        return self

    def __exit__(self, exc_type, exc, tb):
        mod = vb()
        for o in bpy.data.objects:
            if o.type == "MESH" and o.session_uid not in self.before and _has_arm(o, self.arm):
                _remember_obj(mod, o)
        mod._cache.clear()
        set_size(self.arm, **self.saved)
        return False


# ---------------------------------------------------------------- 衣装
def _built(kind):
    return [c.name[len(kind):] for c in bpy.data.collections if c.name.startswith(kind) and "." not in c.name]


def catalog(kind):
    """{キー: 表示名}。blend にあるコレクションと、まだ作っていない定義の両方。"""
    mod = kit_module("outfits" if kind == "outfit_" else "maid_hair")
    out = dict(getattr(mod, "OUTFITS" if kind == "outfit_" else "STYLES", {}))
    for k in _built(kind):
        out.setdefault(k, k)
    return out


def current(kind):
    return next((k for k in _built(kind) if not bpy.data.collections[kind + k].hide_render), "")


def _set_hidden(coll, hidden):
    coll.hide_viewport = coll.hide_render = hidden


def _show_only(kind, key):
    for k in _built(kind):
        _set_hidden(bpy.data.collections[kind + k], k != key)


def outfit_ctx(arm):
    return kit_module("outfits", True).Ctx(maker(), arm, bpy.data.objects["Body"])


def set_outfit(arm, key, rebuild=False):
    outfits = kit_module("outfits", True)
    outfits.build_outfit(key, outfit_ctx(arm), rebuild=rebuild)
    _show_only("outfit_", key)
    set_size(arm)                       # インナーを今の衣装に合わせ直す
    set_color("outfit", *get_color("outfit"))


def group_of(o):
    """衣装の部品がどの付け外しのまとまりか。外せないものは None。"""
    n = o.name
    if "decor_id" in o:
        return None
    if n.startswith(("headdress", "headband")):
        return "headdress"
    if n.startswith(("neck_bow", "back_bow")):
        return "ribbon"
    part = o.get("part", "other")
    for g in ("socks", "shoes"):
        if g in n or part.startswith(g) or (g == "shoes" and part == "sole"):
            return g
    base = part.split("_")[0]
    return base if base in GROUPS else None


def groups(key):
    c = outfit_root(key)
    found = {group_of(o) for o in c.objects} if c else set()
    return [g for g in GROUPS if g in found]


def toggle_group(key, group):
    objs = [o for o in outfit_root(key).objects if group_of(o) == group]
    hide = not all(o.hide_render for o in objs)
    for o in objs:
        o.hide_viewport = o.hide_render = hide


def reset_parts():
    for c in bpy.data.collections:
        if c.name.startswith("du_"):
            _set_hidden(c, False)
        if c.name.startswith("outfit_"):
            for o in c.objects:
                o.hide_viewport = o.hide_render = False


# ---------------------------------------------------------------- 服を作る (色・柄・飾り・丈)
def parts_of(key):
    return kit_module("outfits", True).list_parts(key)


def set_pattern(arm, key, part, **spec):
    kit_module("outfits", True).set_part(key, outfit_ctx(arm), part, **spec)
    set_color("outfit", *get_color("outfit"))


def add_decor(arm, key, spec):
    did = kit_module("outfits", True).add_decor(key, outfit_ctx(arm), spec)
    set_size(arm)
    return did


def remove_decor(arm, key, did):
    return kit_module("outfits", True).remove_decor(key, outfit_ctx(arm), did)


def template_code(c):
    """「服を作る」の指定 (dict) から templates/*.py の中身を作る。"""
    rgb = lambda v: tuple(int(x) for x in v)
    L = ['"""GUI の「服を作る」で保存した服。数値と色は自由に直してよい。"""',
         "import outfit_templates as T", "", f"NAME = {c['name']!r}", f"SPEC = {c!r}", "", "", "def build(f):"]
    if c["top"] == "shirt":
        L.append(f"    T.top(f, color={rgb(c['color'])}, hem_z={c['top_hem']:.3f}, sleeve={c['sleeve']:.2f}, "
                 f"collar={c['collar']!r}, frill={c['frill']})")
    elif c["top"] == "dress":
        L.append(f"    T.dress(f, color={rgb(c['color'])}, length={c['length']:.3f}, sleeve={c['sleeve']:.2f}, "
                 f"flare={c['flare']:.3f}, pleats={c['pleats']}, collar={c['collar']!r}, frill={c['frill']})")
    if c["top"] != "dress" and c["bottom"] == "skirt":
        L.append(f"    T.skirt(f, color={rgb(c['color2'])}, length={c['length']:.3f}, flare={c['flare']:.3f}, "
                 f"pleats={c['pleats']})")
    elif c["top"] != "dress" and c["bottom"] == "pants":
        L.append(f"    T.pants(f, color={rgb(c['color2'])}, ankle_z={c['ankle']:.3f})")
    if c["socks"]:
        L.append(f"    T.socks(f, color={rgb(c['socks_color'])}, top_z={c['socks_top']:.3f})")
    if c["shoes"] != "none":
        L.append(f"    T.shoes(f, color={rgb(c['shoes_color'])}, style={c['shoes']!r})")
    return "\n".join(L) + "\n"


def make_outfit(arm, key, choice):
    """服の指定を templates/<key>.py に保存して作る。同じキーは作り直し、付けた柄と飾りは引き継ぐ。"""
    if not key.isidentifier() or not key.isascii() or key in ("maid", "blouse_skirt", "black_dress", "casual"):
        raise ValueError("保存名は半角英数字と _ で、組み込みの服と違う名前にしてください")
    if choice["top"] != "dress" and (choice["top"] == "none" or choice["bottom"] == "none"):
        raise ValueError("上下の両方 (またはワンピース) を選んでください")
    outfits = kit_module("outfits", True)
    d = os.path.join(outfits.ROOT, "templates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, key + ".py"), "w", encoding="utf-8") as f:
        f.write(template_code(choice))
    outfits.refresh()
    old = bpy.data.collections.get("outfit_" + key)
    parts = json.loads(old.get("parts", "{}")) if old else {}
    decor = json.loads(old.get("decor", "{}")) if old else {}
    set_outfit(arm, key, rebuild=True)
    for part, spec in parts.items():
        set_pattern(arm, key, part, **spec)
    for spec in decor.values():
        try:
            add_decor(arm, key, spec)
        except ValueError:
            pass                        # 丈を変えて置く場所が無くなった飾りは捨てる


# ---------------------------------------------------------------- 髪型
def _remove_hair(mh, key):
    c = bpy.data.collections.get("hair_" + key)
    for o in list(c.objects) if c else []:
        me = o.data
        mats = [m for m in me.materials if m]
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
        for m in mats:
            if m.users == 0:
                bpy.data.materials.remove(m)


def set_hair(arm, **changes):
    """髪型 (key)・色 (color)・長さなどを変える。指定しない項目はそのまま。髪は作り直す。"""
    mh, V = hair_module(), maker()
    h = dict(arm["du_hair"])
    h.update(changes)
    for n in HAIR_LABELS:
        h[n] = mh.clamp(n, h[n])
    color = None if h["color"] == "lilac" else h["color"]
    with at_default_size(arm):
        _remove_hair(mh, h["key"])
        for o in list(bpy.data.objects):                    # 髪飾りは作り直されるので先に消す
            if o.name.startswith(("pin_heart", "pin_x")):
                bpy.data.objects.remove(o)
        V.MATS.clear()                       # 消えた材質を使い回さない
        mh.set_style(V, arm, h["key"], h["length"], h["volume"], h["spread"], h["bang_length"], color)
        _sort_common([o for o in bpy.data.objects if o.name.startswith(("pin_heart", "pin_x"))])
    arm["du_hair"] = h
    set_color("hair", *get_color("hair"))


# ---------------------------------------------------------------- 色と靴下
def _materials(objs):
    out = []
    for o in objs:
        if o.type != "MESH":
            continue
        used = {p.material_index for p in o.data.polygons}
        for m in o.modifiers:
            if m.type == "SOLIDIFY":
                used |= {i + m.material_offset for i in set(used)}
        out += [s.material for i, s in enumerate(o.material_slots) if i in used and s.material]
    return list(dict.fromkeys(out))


def color_materials(target):
    objs = []
    for c in bpy.data.collections:
        if c.name.startswith("hair_" if target == "hair" else "outfit_") or (target == "hair" and c.name == "du_ears"):
            objs += c.all_objects
    mats = _materials(objs)
    if target == "hair":
        mats = [m for m in mats if not m.name.startswith(("ear_in", "pink"))]
    return mats


def set_color(target, hue=0.0, sat=1.0, val=1.0):
    bpy.context.scene["du_" + target + "_color"] = [hue, sat, val]
    plain = (hue, sat, val) == (0.0, 1.0, 1.0)
    for m in color_materials(target):
        nt = m.node_tree
        node = nt.nodes.get("du_hsv")
        if not node:
            em = next((n for n in nt.nodes if n.type == "EMISSION"), None)
            if plain or not em or not em.inputs["Color"].links:
                continue
            src = em.inputs["Color"].links[0].from_socket
            node = nt.nodes.new("ShaderNodeHueSaturation")
            node.name = "du_hsv"
            nt.links.new(src, node.inputs["Color"])
            nt.links.new(node.outputs["Color"], em.inputs["Color"])
        node.inputs["Hue"].default_value = 0.5 + hue
        node.inputs["Saturation"].default_value = sat
        node.inputs["Value"].default_value = val


def get_color(target):
    return list(bpy.context.scene.get("du_" + target + "_color", (0.0, 1.0, 1.0)))


# ---------------------------------------------------------------- UI
_enum_cache = {}                 # Blender は列挙の文字列を保持しないので、こちらで持つ


def _enum(label, ident, items_fn, current_fn, apply_fn):
    def items(self, context):
        _enum_cache[ident] = [(k, v, "", i) for i, (k, v) in enumerate(items_fn().items())] or [("-", "-", "", 0)]
        return _enum_cache[ident]

    def get(self):
        keys, cur = list(items_fn()), current_fn()
        return keys.index(cur) if cur in keys else 0

    def set_(self, index):
        keys = list(items_fn())
        if index < len(keys) and _ready():
            apply_fn(_ready(), keys[index])

    return bpy.props.EnumProperty(name=label, items=items, get=get, set=set_)


def _size_prop(name, label):
    lo, hi = LIMITS[name]

    def get(self):
        a = _ready()
        return float(a["vrb_params"][name]) if a else lo

    def set_(self, v):
        set_size(_ready(), **{name: v})

    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=50 if name == "height" else 1,
                                   precision=1 if name == "height" else 2, get=get, set=set_)


def _hair_prop(name):
    mh = hair_module()
    lo, hi = mh.LIMITS[name]

    def get(self):
        a = _ready()
        return float(a["du_hair"][name]) if a else 1.0

    def set_(self, v):
        set_hair(_ready(), **{name: v})

    return bpy.props.FloatProperty(name=HAIR_LABELS[name], min=lo, max=hi, step=5, get=get, set=set_)


def _color_prop(target, i, label, lo, hi):
    def get(self):
        return get_color(target)[i]

    def set_(self, v):
        c = get_color(target)
        c[i] = v
        set_color(target, *c)

    return bpy.props.FloatProperty(name=label, min=lo, max=hi, step=1, get=get, set=set_)


def _part_prop(coll_name, label):
    def get(self):
        c = bpy.data.collections.get(coll_name)
        return bool(c) and not c.hide_render

    def set_(self, v):
        c = bpy.data.collections.get(coll_name)
        if c:
            _set_hidden(c, not v)

    return bpy.props.BoolProperty(name=label, get=get, set=set_)


def _static_enum(label, ident, items_fn, **kw):
    """値を覚えるだけの列挙 (項目は他のファイルの定義から作る)。"""
    def items(self, context):
        _enum_cache[ident] = [(k, v, "") for k, v in items_fn().items()] or [("-", "-", "")]
        return _enum_cache[ident]

    return bpy.props.EnumProperty(name=label, items=items, **kw)


def _color(name, rgb):
    """画面の色 (sRGB) をそのまま持つ。"""
    return bpy.props.FloatVectorProperty(name=name, subtype="COLOR_GAMMA", size=3, min=0, max=1,
                                         default=tuple(v / 255 for v in rgb))


def _rgb(v):
    return tuple(int(round(x * 255)) for x in v)


def _props():
    mod, mh = vb(), hair_module()
    D = kit_module("outfit_decor", True)
    P = bpy.props
    fixed = lambda d: (lambda: d)
    a = {
        "outfit": _enum("衣装", "outfit", lambda: catalog("outfit_"), lambda: current("outfit_"), set_outfit),
        "hair": _enum("髪型", "hair", lambda: catalog("hair_"), lambda: current("hair_"),
                      lambda arm, k: set_hair(arm, key=k)),
        "hair_color": _enum("髪の色", "hair_color", lambda: {k: HAIR_COLOR_NAMES.get(k, k) for k in mh.COLORS},
                            lambda: _ready()["du_hair"]["color"] if _ready() else "lilac",
                            lambda arm, k: set_hair(arm, color=k)),
        # 柄
        "part": _static_enum("部品", "part", lambda: parts_of(current("outfit_"))),
        "pattern": _static_enum("柄", "pattern", fixed(D.PATTERNS)),
        "color": _color("色", (250, 248, 252)), "color2": _color("柄の色", (180, 160, 230)),
        "scale": P.FloatProperty(name="柄の大きさ cm", default=3.5, min=0.5, max=30),
        "angle": P.FloatProperty(name="柄の角度", default=0, min=-90, max=90),
        "image": P.StringProperty(name="画像", subtype="FILE_PATH"),
        # 飾り
        "d_type": _static_enum("飾り", "d_type", fixed(D.TYPES)),
        "d_at": _static_enum("位置", "d_at", fixed(D.AT)),
        "d_side": _static_enum("左右", "d_side", fixed({"center": "中央", "right": "右", "left": "左", "both": "両方"})),
        "d_count": P.IntProperty(name="個数", default=1, min=1, max=12),
        "d_size": P.FloatProperty(name="大きさ cm (0=標準)", default=0, min=0, max=20),
        "d_color": _color("飾りの色", (238, 132, 172)),
        # 服を作る
        "m_key": P.StringProperty(name="保存名 (半角)", default="my_outfit"),
        "m_top": _static_enum("上", "m_top", fixed({"dress": "ワンピース", "shirt": "シャツ"})),
        "m_bottom": _static_enum("下", "m_bottom", fixed({"skirt": "スカート", "pants": "ズボン"})),
        "m_collar": _static_enum("襟", "m_collar", fixed({"peter": "丸襟", "shirt": "尖り襟", "stand": "詰め襟",
                                                        "hood": "フード", "none": "なし"})),
        "m_color": _color("上の色", (188, 222, 246)), "m_color2": _color("下の色", (72, 84, 132)),
        "m_length": P.FloatProperty(name="スカート丈 m", default=0.5, min=0.3, max=0.85),
        "m_top_hem": P.FloatProperty(name="シャツの裾の高さ m", default=1.0, min=0.9, max=1.08),
        "m_sleeve": P.FloatProperty(name="袖丈 (0=なし 1=手首)", default=0.35, min=0, max=1),
        "m_flare": P.FloatProperty(name="裾の広がり", default=0.09, min=0, max=0.16),
        "m_pleats": P.IntProperty(name="ひだの数", default=0, min=0, max=30),
        "m_ankle": P.FloatProperty(name="ズボン裾の高さ m", default=0.11, min=0.08, max=0.7),
        "m_frill": P.BoolProperty(name="フリル", default=False),
        "m_socks": P.BoolProperty(name="靴下あり", default=True),
        "m_socks_top": P.FloatProperty(name="靴下の高さ m", default=0.3, min=0.18, max=0.71),
        "m_socks_color": _color("靴下の色", (255, 252, 255)),
        "m_shoes": _static_enum("靴", "m_shoes", fixed({"loafer": "ローファー", "strap": "ベルト付き",
                                                       "sneaker": "スニーカー", "none": "なし"})),
        "m_shoes_color": _color("靴の色", (104, 66, 70)),
    }
    for key, label, _ in COMMON_PARTS:
        a["c_" + key] = _part_prop("du_" + key, label)
    for n in ("height",) + mod.RATIOS:
        a[n] = _size_prop(n, "身長 cm" if n == "height" else mod.LABELS[n])
    for n in HAIR_LABELS:
        a["h_" + n] = _hair_prop(n)
    for t in ("hair", "outfit"):
        a[t + "_hue"] = _color_prop(t, 0, "色あい", -0.5, 0.5)
        a[t + "_sat"] = _color_prop(t, 1, "鮮やかさ", 0.0, 2.0)
        a[t + "_val"] = _color_prop(t, 2, "明るさ", 0.4, 1.5)
    return type("DU_Props", (bpy.types.PropertyGroup,), {"__annotations__": a})


def make_choice(p):
    return {"name": p.m_key, "top": p.m_top, "bottom": p.m_bottom, "collar": p.m_collar,
            "color": _rgb(p.m_color), "color2": _rgb(p.m_color2), "length": p.m_length, "top_hem": p.m_top_hem,
            "sleeve": p.m_sleeve, "flare": p.m_flare, "pleats": p.m_pleats, "ankle": p.m_ankle, "frill": p.m_frill,
            "socks": p.m_socks, "socks_top": p.m_socks_top, "socks_color": _rgb(p.m_socks_color),
            "shoes": p.m_shoes, "shoes_color": _rgb(p.m_shoes_color)}


class DU_OT_edit(bpy.types.Operator):
    bl_idname = "dressup.edit"
    bl_label = "服を編集"
    bl_options = {"UNDO"}
    what: bpy.props.StringProperty()
    arg: bpy.props.StringProperty()

    def execute(self, context):
        arm = _ready(context)
        if not arm:
            return {"CANCELLED"}
        p, key = context.scene.dressup, current("outfit_")
        try:
            if self.what == "toggle":
                toggle_group(key, self.arg)
            elif self.what == "pattern":
                spec = {"color": _rgb(p.color), "color2": _rgb(p.color2), "pattern": p.pattern,
                        "scale": p.scale, "angle": p.angle}
                if p.pattern == "image":
                    spec["image"] = bpy.path.abspath(p.image)
                    if not os.path.isfile(spec["image"]):
                        raise ValueError("画像ファイルを選んでください")
                set_pattern(arm, key, p.part, **spec)
            elif self.what == "add":
                spec = {"type": p.d_type, "at": p.d_at, "side": p.d_side, "count": p.d_count,
                        "color": _rgb(p.d_color)}
                if p.d_size:
                    spec["size"] = p.d_size / 100
                add_decor(arm, key, spec)
            elif self.what == "remove":
                remove_decor(arm, key, self.arg)
            elif self.what == "make":
                make_outfit(arm, p.m_key, make_choice(p))
            else:
                kit_module("outfits", True).refresh()
        except (ValueError, KeyError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class DU_OT_setup(bpy.types.Operator):
    bl_idname = "dressup.setup"
    bl_label = "着せ替えを準備する"
    bl_options = {"UNDO"}

    def execute(self, context):
        try:
            setup(context)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for area in (context.screen.areas if context.screen else []):
            if area.type == "VIEW_3D":
                area.spaces.active.shading.type = "MATERIAL"    # 色が見える表示にする
        return {"FINISHED"}


class DU_OT_reset(bpy.types.Operator):
    bl_idname = "dressup.reset"
    bl_label = "元に戻す"
    bl_options = {"UNDO"}
    what: bpy.props.EnumProperty(items=[(k, k, "") for k in ("size", "hair", "color", "parts")])

    def execute(self, context):
        arm = _ready(context)
        if not arm:
            return {"CANCELLED"}
        if self.what == "size":
            reset_size(arm)
        elif self.what == "hair":
            set_hair(arm, color="lilac", **{k: 1.0 for k in HAIR_LABELS})
        elif self.what == "color":
            set_color("hair")
            set_color("outfit")
        else:
            reset_parts()
        return {"FINISHED"}


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "着せ替え"

    @classmethod
    def poll(cls, context):
        return bool(_ready(context))


class DU_PT_main(bpy.types.Panel):
    bl_idname = "DU_PT_main"
    bl_label = "着せ替え"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "着せ替え"

    def draw(self, context):
        col = self.layout.column()
        if not _ready(context):
            col.operator("dressup.setup")
            return
        p, key = context.scene.dressup, current("outfit_")
        col.prop(p, "outfit")
        col.operator("dressup.edit", text="衣装の一覧を読み直す").what = "refresh"
        col.label(text="衣装の部品 (押して付け外し)")
        grid = col.grid_flow(columns=2, align=True)
        for g in groups(key):
            objs = [o for o in outfit_root(key).objects if group_of(o) == g]
            op = grid.operator("dressup.edit", text=GROUPS[g], depress=not all(o.hide_render for o in objs))
            op.what, op.arg = "toggle", g
        col.label(text="小物")
        box = col.box().column(align=True)
        for k, _, _ in COMMON_PARTS:
            if bpy.data.collections.get("du_" + k):
                box.prop(p, "c_" + k)
        col.operator("dressup.reset", text="付け外しを元に戻す").what = "parts"


class DU_PT_pattern(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_pattern"
    bl_label = "色と柄 (部品ごと)"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col, p = self.layout.column(), context.scene.dressup
        for n in ("part", "color", "pattern"):
            col.prop(p, n)
        if p.pattern != "plain":
            for n in ("color2", "scale", "angle"):
                col.prop(p, n)
        if p.pattern == "image":
            col.prop(p, "image")
        col.operator("dressup.edit", text="この部品に適用").what = "pattern"


class DU_PT_decor(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_decor"
    bl_label = "飾り"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col, p = self.layout.column(), context.scene.dressup
        for n in ("d_type", "d_at", "d_side", "d_count", "d_size", "d_color"):
            col.prop(p, n)
        col.operator("dressup.edit", text="飾りを追加").what = "add"
        outfits, D = kit_module("outfits", True), kit_module("outfit_decor", True)
        for did, spec in outfits.list_decor(current("outfit_")).items():
            row = col.row()
            row.label(text=f"{D.TYPES.get(spec['type'], spec['type'])} / {D.AT.get(spec.get('at'), spec.get('at', ''))}")
            op = row.operator("dressup.edit", text="", icon="X")
            op.what, op.arg = "remove", did


class DU_PT_make(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_make"
    bl_label = "服を作る"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col, p = self.layout.column(), context.scene.dressup
        col.prop(p, "m_key")
        col.prop(p, "m_top")
        col.prop(p, "m_color")
        col.prop(p, "m_sleeve", slider=True)
        col.prop(p, "m_collar")
        col.prop(p, "m_frill")
        if p.m_top == "shirt":
            col.prop(p, "m_top_hem", slider=True)
            col.prop(p, "m_bottom")
            col.prop(p, "m_color2")
        if p.m_top == "shirt" and p.m_bottom == "pants":
            col.prop(p, "m_ankle", slider=True)
        else:
            col.prop(p, "m_length", slider=True)
            col.prop(p, "m_flare", slider=True)
            col.prop(p, "m_pleats")
        col.prop(p, "m_socks")
        if p.m_socks:
            col.prop(p, "m_socks_top", slider=True)
            col.prop(p, "m_socks_color")
        col.prop(p, "m_shoes")
        if p.m_shoes != "none":
            col.prop(p, "m_shoes_color")
        col.operator("dressup.edit", text="この内容で作る / 作り直す").what = "make"


class DU_PT_size(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_size"
    bl_label = "サイズ調整"

    def draw(self, context):
        col, p = self.layout.column(align=True), context.scene.dressup
        for n in ("height",) + vb().RATIOS:
            col.prop(p, n, slider=True)
        col.operator("dressup.reset", text="元に戻す").what = "size"


class DU_PT_hair(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_hair"
    bl_label = "髪型"

    def draw(self, context):
        col, p = self.layout.column(align=True), context.scene.dressup
        col.prop(p, "hair")
        col.prop(p, "hair_color")
        for n in HAIR_LABELS:
            col.prop(p, "h_" + n, slider=True)
        col.operator("dressup.reset", text="髪を元に戻す").what = "hair"


class DU_PT_color(_Panel, bpy.types.Panel):
    bl_idname = "DU_PT_color"
    bl_label = "色の微調整 (全体)"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col, p = self.layout.column(align=True), context.scene.dressup
        for t, label in (("hair", "髪"), ("outfit", "服")):
            col.label(text=label)
            for s in ("hue", "sat", "val"):
                col.prop(p, f"{t}_{s}", slider=True)
        col.operator("dressup.reset", text="色を元に戻す").what = "color"


class DU_Prefs(bpy.types.AddonPreferences):
    bl_idname = __name__
    kit_dir: bpy.props.StringProperty(name="blender-kit フォルダ", subtype="DIR_PATH")

    def draw(self, context):
        self.layout.prop(self, "kit_dir")


_PANELS = (DU_PT_main, DU_PT_size, DU_PT_hair, DU_PT_pattern, DU_PT_decor, DU_PT_make, DU_PT_color)


def register():
    unregister()                      # スクリプトを 2 回実行しても登録し直せるようにする
    if __name__ != "__main__":
        bpy.utils.register_class(DU_Prefs)
    props = _props()
    for c in (props, DU_OT_setup, DU_OT_reset, DU_OT_edit) + _PANELS:
        bpy.utils.register_class(c)
    bpy.types.Scene.dressup = bpy.props.PointerProperty(type=props)
    bpy.app.driver_namespace["dressup_classes"] = [props, DU_OT_setup, DU_OT_reset, DU_OT_edit, *_PANELS]


def unregister():
    if hasattr(bpy.types.Scene, "dressup"):
        del bpy.types.Scene.dressup
    for c in reversed(bpy.app.driver_namespace.pop("dressup_classes", [])):
        if c.is_registered:
            bpy.utils.unregister_class(c)
    if DU_Prefs.is_registered:
        bpy.utils.unregister_class(DU_Prefs)


if __name__ == "__main__":
    register()
    if find_arm():
        bpy.ops.dressup.setup()
