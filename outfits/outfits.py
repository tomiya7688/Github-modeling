"""着せ替えの衣装セット。部品はコレクション "outfit_<キー>" にまとまり、体の骨に追従する。

    ctx = outfits.Ctx(vr_maid, arm, body, head, hair, off)   # hair, off は maid を作るときだけ必要
    outfits.build_outfit("casual", ctx)                      # 作る (作成済みならそのまま返す)
    outfits.show("casual")                                   # ほかの衣装を隠す
    outfits.set_size(ctx, height=150, bust=1.2)              # vr_body の体型調整。服・柄・飾りも追従
    outfits.set_part("casual", ctx, "leg_L", pattern="check", color=(90,100,150))
    did = outfits.add_decor("casual", ctx, {"type": "star", "at": "chest", "side": "left"})

templates/ に置いた .py は自動で OUTFITS に加わる (docs/outfit_template.md)。
手作りのメッシュは outfits.fit_to_body(obj, ctx) で体に沿わせてウェイトを付ける。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, json, os, sys, importlib.util, traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from mathutils import Vector
from mathutils.kdtree import KDTree
import outfit_templates as T
import outfit_decor as D
import vr_body as vb

PREFIX = "outfit_"
HEIGHT_RANGE = (130.0, 210.0)       # cm
OUTFITS = {}
_BUILDERS = {}


class Ctx:
    def __init__(self, V, arm, body, head=None, hair=None, off=None):
        self.V, self.arm, self.body, self.head, self.hair, self.off = V, arm, body, head, hair, off


def _ctx(ctx):
    V = getattr(ctx, "V", None)
    if not V:
        V = next((sys.modules[n] for n in ("vr_maid", "__main__") if hasattr(sys.modules.get(n), "toon")), None)
    if not V:
        import vr_maid as V
    return Ctx(V, ctx.arm, ctx.body, getattr(ctx, "head", None), getattr(ctx, "hair", None), getattr(ctx, "off", None))


def _coll(key, create=False):
    c = bpy.data.collections.get(PREFIX + key)
    if not c and create:
        c = bpy.data.collections.new(PREFIX + key)
        bpy.context.scene.collection.children.link(c)
    return c


# ---------------------------------------------------------------- 体型 (vr_body)
def _track(arm, objs):
    """後から作った服を vr_body の調整対象に入れる (素の体型のときの座標を覚える)。"""
    if not arm.get("vrb"):
        return
    for o in objs:
        me = o.data
        vb._put(me, "vrb_base", vb._coords(me.vertices, len(me.vertices)))
        for i, k in enumerate(me.shape_keys.key_blocks if me.shape_keys else []):
            vb._put(me, "vrb_key%d" % i, vb._coords(k.data, len(me.vertices)))
    vb._cache.clear()


def _plain(arm):
    """体型が変えてあれば一旦素に戻し、戻すための値を返す (服は素の体で作ってから一緒に変形する)。"""
    if not arm.get("vrb"):
        return None
    saved = dict(arm["vrb_params"])
    base = vb.default_params(arm)
    if all(abs(saved[k] - base[k]) < 1e-6 for k in base):
        return None
    vb.reset(arm)
    return saved


def _restore(arm, saved):
    if saved:
        vb.apply(arm, **saved)
        refresh_patterns(arm)


def refresh_patterns(arm):
    """柄を今の形に貼り直す (実寸のまま)。vr_body.apply を直接呼んだあとに使う。"""
    for o in bpy.data.objects:
        if o.type == "MESH" and "pat" in o and o.parent == arm:
            D.project_uv(arm, o)


def follow_underwear(ctx):
    """下着の縁取りやリボンは骨に付いていないので、体型調整とポーズで取り残されないようウェイトだけ付ける
    (形と色は変えない)。"""
    under = bpy.data.collections.get("underwear")
    loose = [o for o in (under.objects if under else [])
             if o.type == "MESH" and "du_mode" not in o                # GUI が追従させている分は触らない
             and not any(m.type == "ARMATURE" for m in o.modifiers)]
    if not loose:
        return
    ctx = _ctx(ctx)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, _coll("tmp", create=True), "tmp")
        for o in loose:
            f.bind(o, "torso")
            o.modifiers.move(o.modifiers.find("arm"), 0)
        bpy.data.collections.remove(f.coll)
        _track(ctx.arm, loose)
    finally:
        _restore(ctx.arm, saved)


def set_size(ctx, **params):
    """vr_body.apply と同じ指定 (height cm: 130〜210。head, shoulder, underbust, bust, waist, hip,
    thigh_upper, thigh_lower, shin, foot は倍率)。服・柄・飾りも一緒に変わる。"""
    arm = ctx.arm
    follow_underwear(ctx)
    if not arm.get("vrb"):
        vb._remember(arm)
    if params.get("height") is not None:
        params["height"] = min(max(float(params["height"]), HEIGHT_RANGE[0]), HEIGHT_RANGE[1])
    vb._cache.clear()
    p = vb.apply(arm, **params)
    refresh_patterns(arm)
    return p


# ---------------------------------------------------------------- メイド (vr_maid.py の服)
def _split(body, pred, name, coll, arm, part):
    """body のうち pred(面) の面を別オブジェクトにする。"""
    ob = body.copy()
    ob.data = body.data.copy()
    ob.name = name
    coll.objects.link(ob)
    for o, keep in ((ob, True), (body, False)):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if bool(pred(f)) != keep])
        bm.to_mesh(o.data)
        bm.free()
    ob.parent = arm
    ob["part"] = part
    return ob


_MAID_PARTS = (("apron", "apron"), ("corset", "sash"), ("strap", "strap"), ("petti", "hem"), ("puff_frill", "trim"),
               ("puff", "sleeve"), ("cuff_frill", "trim"), ("cuff_heart", "other"), ("cuff", "cuff"),
               ("headdress", "trim"), ("headband", "other"), ("back_bow", "other"), ("neck_bow", "other"),
               ("button", "other"))


def _maid(f, ctx):
    V, arm, body = ctx.V, ctx.arm, ctx.body
    if not any("Tops" in m.name for m in body.data.materials) or ctx.hair is None:
        raise ValueError("メイド服は vr_maid.py の素体 (ctx.hair, ctx.off が必要) 専用です")
    before = set(bpy.data.objects)
    V.dress(arm, body, ctx.hair, ctx.off, ctx.head)
    low_parts = []
    for o in sorted(set(bpy.data.objects) - before, key=lambda o: o.name):
        if o.name.startswith(("pin_", "tie_bow")):      # 髪飾りは衣装ではなく本人側
            continue
        f.adopt(o)
        part = next((p for k, p in _MAID_PARTS if o.name.startswith(k)), "other")
        if part in ("sleeve", "cuff"):
            part += "_R" if sum(v.co.x for v in o.data.vertices) > 0 else "_L"
        o["part"] = part
        if not o.modifiers.get("arm"):                   # 胴まわりの部品も骨と体型に追従させる
            if o.name.startswith(("apron", "petti", "back_bow")):
                low_parts.append(o)
            else:
                f.bind(o, "torso")
                o.modifiers.move(o.modifiers.find("arm"), 0)
    names = [m.name for m in body.data.materials]
    tops = {i for i, n in enumerate(names) if "Tops" in n}
    waist = f.z(1.05)
    for name, part, pred in (
            ("maid_skirt", "skirt", lambda x: x.material_index in tops and x.calc_center_median().z < waist
             and abs(x.calc_center_median().x) < 0.45),
            ("maid_bodice", "body", lambda x: x.material_index in tops),
            ("maid_shoes", "shoes", lambda x: "Shoes" in names[x.material_index])):
        V.add_outline(_split(body, pred, name, f.coll, arm, part), 0.00105)
    skirt = bpy.data.objects["maid_skirt"]               # 腰から下の飾りはスカート本体と同じ動きにする
    names = [g.name for g in skirt.vertex_groups]
    kd = KDTree(len(skirt.data.vertices))
    for v in skirt.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    near = lambda p: {names[g.group]: g.weight for g in skirt.data.vertices[kd.find(p)[1]].groups
                      if names[g.group] != "line_w"}
    for o in low_parts:
        f.bind(o, near, hang=True)
        o.modifiers.move(o.modifiers.find("arm"), 0)
    T.socks(f, color=(255, 251, 253), band=(198, 180, 224), top_z=0.712)


# ---------------------------------------------------------------- 普段着 3 種
def _blouse_skirt(f):
    black, white, pink = (52, 46, 62), (250, 248, 253), (238, 132, 172)
    T.top(f, white, hem_z=1.0, sleeve=1.0, ease=0.008, collar="peter", collar_color=(214, 198, 240), frill=True, sleeve_loose=0.010,
          cuff_color=(226, 214, 244), drape=0.7,
          decor=[{"type": "button", "at": "chest", "count": 5, "size": 0.006, "spacing": 0.033, "color": pink},
                 {"type": "ribbon", "at": "collar", "size": 0.038, "color": pink, "tail": 1.3}])
    T.skirt(f, black, length=0.50, flare=0.085, pleats=20, band_color=(38, 32, 46), hem_line=(196, 172, 232))
    T.socks(f, white, top_z=0.34, band=(214, 198, 240))
    T.shoes(f, color=(104, 66, 70), sole_color=(64, 42, 50), style="loafer", accent=(72, 44, 54))


def _black_dress(f):
    black, white, lav = (46, 40, 58), (248, 244, 252), (178, 150, 222)
    T.dress(f, black, length=0.51, sleeve=1.0, collar="stand", frill=True, frill_color=white, sash_color=lav,
            flare=0.10, sleeve_loose=0.006,
            decor=[{"type": "button", "at": "chest", "count": 4, "size": 0.0055, "spacing": 0.036, "color": (196, 170, 232)},
                   {"type": "ribbon", "at": "collar", "size": 0.028, "color": lav}])
    T.socks(f, (40, 34, 50), top_z=0.52, band=(70, 60, 86))
    T.shoes(f, color=(38, 32, 46), sole_color=(30, 26, 36), style="strap", accent=(58, 48, 70), gloss=0.8)


def _casual(f):
    hoodie, rib, denim = (196, 180, 236), (172, 152, 220), (92, 104, 148)
    top = T.top(f, hoodie, hem_z=0.93, sleeve=1.0, ease=0.026, collar="hood", neck=0.047, drape=0.12,
                sleeve_loose=0.022, hem_band=rib, collar_color=rib)
    T.pants(f, denim, ankle_z=0.11, loose=0.012, cuff_color=(122, 136, 182))
    zn = max(v.co.z for v in top.data.vertices if v.co.y > f.cy and abs(v.co.x) < 0.01)
    for s in (1, -1):                                  # フードのひも
        path = [f.surface(top, s * (0.018 + 0.006 * t / 8), zn - 0.012 - 0.125 * t / 8, gap=0.006) for t in range(9)]
        path = [p for p in path if p is not None]
        f.tube("string", path, 0.0028, f.mat((252, 250, 255)), "torso")
        f.tube("string_tip", [path[-1], path[-1] + Vector((0, 0.001, -0.022))], 0.0045, f.mat((240, 138, 178)), "torso")
    rows = []                                          # 前ポケット
    for j in range(7):
        t = j / 6
        half = 0.062 + 0.030 * T.smooth01(t * 1.6)
        rows.append([f.surface(top, half * (i / 6 - 1), f.z(1.085) - 0.105 * t, gap=0.005) for i in range(13)])
    f.grid("pocket", rows, f.mat((184, 166, 228)), "torso", 0.0008, loop=False, part="other")
    T.socks(f, (252, 250, 255), top_z=0.24, band=(214, 198, 240))
    T.shoes(f, color=(248, 246, 252), sole_color=(232, 140, 176), style="sneaker", accent=(178, 152, 224),
            sole_h=0.026, gloss=0.2)


_BUILTIN = {"maid": ("メイド服", None), "blouse_skirt": ("白ブラウスと黒スカート", _blouse_skirt),
            "black_dress": ("黒の長袖ワンピース", _black_dress), "casual": ("パーカーと長ズボン", _casual)}


def refresh():
    """組み込みの衣装と templates/*.py を読み直して OUTFITS を作り直す。"""
    OUTFITS.clear()
    _BUILDERS.clear()
    for k, (name, fn) in _BUILTIN.items():
        OUTFITS[k], _BUILDERS[k] = name, fn
    d = os.path.join(ROOT, "templates")
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        key, ext = os.path.splitext(fn)
        if ext != ".py" or key.startswith("_") or key in _BUILTIN:
            continue
        old = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            spec = importlib.util.spec_from_file_location("outfit_user_" + key, os.path.join(d, fn))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            OUTFITS[key], _BUILDERS[key] = str(getattr(mod, "NAME", key)), mod.build
        except Exception:                               # 1 つ壊れていても他は使えるように
            print("OUTFIT TEMPLATE ERROR", fn)
            traceback.print_exc()
        finally:
            sys.dont_write_bytecode = old
    return OUTFITS


def build_outfit(key, ctx, rebuild=False):
    """衣装 key を作ってコレクション outfit_<key> を返す。作成済みならそのまま返す。"""
    coll = _coll(key)
    if coll and len(coll.objects) and (not rebuild or key == "maid"):   # maid は素体から切り出すので作り直さない
        return coll
    if key not in _BUILDERS:
        raise KeyError("衣装 %r はありません: %s" % (key, ", ".join(OUTFITS)))
    coll = _coll(key, create=True)
    for o in list(coll.objects):
        bpy.data.objects.remove(o)
    ctx = _ctx(ctx)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        if key == "maid":
            _maid(f, ctx)
        else:
            _BUILDERS[key](f)
            # 体に密着させる服は、外へ押し出すと形が変わるので後処理をしない
            if not getattr(_BUILDERS[key], "skin_tight", False):
                T.clear_under(f, list(coll.objects))
                T.sit_keys(f, list(coll.objects))
        for part, spec in f.parts.items():
            for o in coll.objects:
                if D.part_matches(o.get("part", "other"), part):
                    D.apply_part(f, o, spec)
        coll["parts"] = json.dumps(f.parts, ensure_ascii=False)
        entries = {}
        for i, spec in enumerate(f.decor):
            D.add(f, spec, "d%d" % i)
            entries["d%d" % i] = spec
        coll["decor"] = json.dumps(entries, ensure_ascii=False)
        _track(ctx.arm, coll.objects)
    finally:
        _restore(ctx.arm, saved)
    return coll


def show(key):
    """衣装 key だけを表示する。"""
    for c in bpy.data.collections:
        if c.name.startswith(PREFIX):
            c.hide_viewport = c.hide_render = c.name != PREFIX + key


# ---------------------------------------------------------------- 部品の色・柄
def list_parts(key):
    """作成済みの衣装の部品一覧 {部品名: 日本語名}。"""
    c = _coll(key)
    names = sorted({o.get("part", "other") for o in c.objects if o.type == "MESH"} - {"decor"}) if c else []
    return {n: D.PART_LABELS.get(n, n) for n in names}


def _edit(key, ctx, fn):
    ctx = _ctx(ctx)
    coll = build_outfit(key, ctx)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        r = fn(f, coll)
        if key != "maid":
            T.sit_keys(f, [o for o in coll.objects if "decor_id" in o])
        _track(ctx.arm, coll.objects)
        return r
    finally:
        _restore(ctx.arm, saved)


def set_part(key, ctx, part, **spec):
    """部品 part (list_parts の名前。"sleeve" は左右両方) の色・柄を変える。
    spec: color, pattern (D.PATTERNS), color2, scale (1 マスの cm), angle (度), image (pattern="image"), gloss"""
    def fn(f, coll):
        parts = json.loads(coll.get("parts", "{}"))
        parts.setdefault(part, {}).update(spec)
        coll["parts"] = json.dumps(parts, ensure_ascii=False)
        hit = [o for o in coll.objects if D.part_matches(o.get("part", "other"), part)]
        for o in hit:
            D.apply_part(f, o, parts[part])
        return len(hit)
    return _edit(key, ctx, fn)


# ---------------------------------------------------------------- 飾り
def list_decor(key):
    c = _coll(key)
    return json.loads(c.get("decor", "{}")) if c else {}


def add_decor(key, ctx, spec):
    """飾りを 1 件足して ID を返す。spec は outfit_decor.py の先頭を参照。"""
    def fn(f, coll):
        entries = json.loads(coll.get("decor", "{}"))
        n = 0
        while "d%d" % n in entries:
            n += 1
        did = "d%d" % n
        if not D.add(f, dict(spec), did):
            raise ValueError("その位置には置ける布がありません: %s" % spec)
        entries[did] = dict(spec)
        coll["decor"] = json.dumps(entries, ensure_ascii=False)
        return did
    return _edit(key, ctx, fn)


def remove_decor(key, ctx, did):
    c = _coll(key)
    entries = list_decor(key)
    if did not in entries:
        return False
    for o in [o for o in c.objects if o.get("decor_id") == did]:
        bpy.data.objects.remove(o)
    del entries[did]
    c["decor"] = json.dumps(entries, ensure_ascii=False)
    vb._cache.clear()
    return True


# ---------------------------------------------------------------- 手作りのメッシュ
def fit_to_body(obj, ctx, key="custom", ease=0.006, weights="all", outline=0.0009, part="other"):
    """手で作ったメッシュを体の外へ押し出し、体のウェイトを移して骨と体型調整に追従させる。

    obj: レスト姿勢 (腕を水平にした T ポーズ) の体に合わせて作ったメッシュ (体型は素の状態の形)。
    ease: 肌から最低これだけ離す (m)。weights: "all" / "torso" / "arm" / "R" / "L" / "skirt"。
    outline: 輪郭線の太さ (0 で付けない)。材質はそのまま。コレクション outfit_<key> に入る。
    """
    if obj.type != "MESH":
        raise TypeError("メッシュを指定してください: " + obj.name)
    ctx = _ctx(ctx)
    coll = _coll(key, create=True)
    OUTFITS.setdefault(key, key)
    saved = _plain(ctx.arm)
    try:
        f = T.Fit(ctx.V, ctx.arm, ctx.body, coll, key)
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        mw = obj.matrix_world.copy()
        obj.parent = None
        obj.data.transform(mw)
        obj.matrix_world.identity()
        trees = [f.torso, f.arms[1], f.arms[-1], f.legs[1], f.legs[-1]]
        for v in obj.data.vertices:
            hits = [h for h in (t.find_nearest(v.co, 0.08) for t in trees) if h[0] is not None]
            if not hits:
                continue
            loc, nor, _, dist = min(hits, key=lambda h: h[3])
            inside = (v.co - loc).dot(nor) < 0
            if inside or dist < ease:
                d = nor if (inside or dist < 1e-6) else (v.co - loc).normalized()
                v.co = loc + d * ease
        f.adopt(obj)
        obj["part"] = part
        skirt = weights == "skirt"
        f.bind(obj, f.skirt_weights if skirt else weights, hang=skirt)
        obj.modifiers.move(obj.modifiers.find("arm"), 0)
        m = obj.data.materials
        if outline and not obj.modifiers.get("outline") and len(m) and all(
                x and x.use_nodes and any(n.type in ("RGB", "TEX_IMAGE") for n in x.node_tree.nodes) for x in m):
            f.V.add_outline(obj, outline)
        _track(ctx.arm, [obj])
    finally:
        _restore(ctx.arm, saved)
    return obj


refresh()
