# 着せ替え画面の「下着の形」の欄。上端と下端の高さ、位置の左右距離、幅を画面で変えて作り直す。
# 数値の制限は持たない。変えた値は骨格に保存し、型の json は書き換えない。
#
# ===== このファイルの地図 =====
# template_item → value / store: 今の値を読む (変えていなければ型の json の値)、変えた値を控える
# rebuild: 下着だけを作り直す
# DU_ShapeProps / DU_OT_shape / DU_PT_shape: 画面の欄とボタン
import json

import bpy

import dressup_ui as ui

# 画面で選ぶ品と面
ITEMS = [("ショーツ", "ショーツ", ""), ("ブラ", "ブラ", "")]
SIDES = [("前", "前", ""), ("後ろ", "後ろ", "")]
# 左右の位置 (型の json の項目名)
POINTS = ("中央", "内側", "外側", "脇")


# ===== 値の読み書き =====
# {
#   "責務": {"template_item": "型の json の1品の設定を返す"},
#   "処理": ["型を読み込んで本体の品を取る"],
#   "引数": {"name": "品の名前"},
#   "戻り値": {"item": "設定の辞書"}
# }
def template_item(name):
    wear = ui.kit_module("inner_wear", True)
    return wear.load_template(wear.DEFAULT).CFG["本体"][name]


# {
#   "責務": {"stored": "画面で変えた値を返す"},
#   "処理": ["骨格の属性の文字列を読む"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"changed": "{品: {項目: 値}} の辞書"}
# }
def stored(arm):
    return json.loads(arm.get(ui.kit_module("inner_wear", True).SHAPE_KEY, "{}"))


# {
#   "責務": {"value": "今の値を返す"},
#   "処理": ["変えた値があればそれ、無ければ型の値"],
#   "引数": {"arm": "アーマチュア", "name": "品の名前", "path": "項目名の並び"},
#   "戻り値": {"v": "数値"}
# }
def value(arm, name, path):
    for source in (stored(arm).get(name, {}), template_item(name)):
        node = source
        for key in path:
            node = node.get(key) if isinstance(node, dict) else None
        if node is not None:
            return float(node)
    return 0.0


# {
#   "責務": {"store": "変えた値を控える"},
#   "処理": ["途中の辞書を作りながら値を入れて保存する"],
#   "引数": {"arm": "アーマチュア", "name": "品の名前", "path": "項目名の並び", "v": "数値"},
#   "戻り値": []
# }
def store(arm, name, path, v):
    changed = stored(arm)
    node = changed.setdefault(name, {})
    for key in path[:-1]:
        node = node.setdefault(key, {})
    node[path[-1]] = round(float(v), 4)
    arm[ui.kit_module("inner_wear", True).SHAPE_KEY] = json.dumps(changed, ensure_ascii=False)


# ===== 作り直し =====
# {
#   "責務": {"rebuild": "今の値で下着を作り直す"},
#   "処理": ["素の体型に戻す", "古いショーツとブラを消す", "作って元のコレクションへ移す", "下の肌を抜く", "体型を戻して表示を直す"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": []
# }
def rebuild(arm):
    wear = ui.kit_module("inner_wear", True)
    context = ui.kit_module("outfit_context", True)
    body = bpy.data.objects["Body"]
    # 控えが無いまま肌が抜けている素体は、下着の元になる形が無い
    if wear.FULL_KEY not in body and wear.is_hollow(body):  # 昔の素体
        raise RuntimeError("この素体は古い作りです。base_model.py で作り直してください")
    saved = context._plain(arm)
    try:
        inner = bpy.data.collections[ui.INNER]
        # 型が作った部品だけを消す。自分で足したインナー (inner_ で始まる名前) は残す
        old = [o for o in inner.objects if o.name.startswith(("panties", "bra"))]
        straps = any("strap" in o.name for o in old)
        for o in old:
            mesh = o.data
            bpy.data.objects.remove(o)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
        # いったん別のコレクションに作られるので、中身を元の所へ移して空の入れ物を消す
        made = wear.wear(ui.maker(), arm, body, hidden=() if straps else ("strap",))
        objs = list(made.objects)
        for o in objs:
            inner.objects.link(o)
            made.objects.unlink(o)
        bpy.data.collections.remove(made)
        context._track(arm, objs)
        # 素体と同じように、下着の下の肌は持たない (範囲は型の json)
        wear.hollow_skin(body)
    finally:
        context._restore(arm, saved)
    ui.apply_visibility(arm)


# ===== 画面の欄 =====
# {
#   "責務": {"_number": "選んでいる品の1つの数値の欄を作る"},
#   "処理": ["読む関数と書く関数を持つ数値の欄を作る"],
#   "引数": {"label": "表示名", "path_of": "画面の値から項目名の並びを作る関数"},
#   "戻り値": {"prop": "FloatProperty"}
# }
def _number(label, path_of):
    # 未準備の時は 0 を見せる
    # {
    #   "責務": {"get": "今の値を返す"},
    #   "処理": ["素体があれば値を読む"],
    #   "引数": {},
    #   "戻り値": {"v": "数値"}
    # }
    def get(self):
        arm = ui._ready()
        return value(arm, self.item, path_of(self)) if arm else 0.0

    # {
    #   "責務": {"set_": "変えた値を控える"},
    #   "処理": ["素体があれば保存する"],
    #   "引数": {"v": "新しい値"},
    #   "戻り値": []
    # }
    def set_(self, v):
        arm = ui._ready()
        if arm:
            store(arm, self.item, path_of(self), v)

    return bpy.props.FloatProperty(name=label, step=0.5, precision=3, get=get, set=set_)


# {
#   "責務": {"_annotations": "欄の一覧を作る"},
#   "処理": ["品と面の選択を作る", "上端・下端・位置を4点ぶん作る", "幅を作る"],
#   "引数": {},
#   "戻り値": {"props": "名前 → 欄"}
# }
def _annotations():
    props = {"item": bpy.props.EnumProperty(name="下着", items=ITEMS),
             "side": bpy.props.EnumProperty(name="面", items=SIDES),
             "width": _number("幅", lambda self: ("幅",))}
    for i, point in enumerate(POINTS):
        for edge, key in (("上端", "top"), ("下端", "bottom")):
            props["%s%d" % (key, i)] = _number(point, lambda self, e=edge, p=point: (e, self.side, p))
        props["pos%d" % i] = _number(point, lambda self, p=point: ("位置", p))
    return props


DU_ShapeProps = type("DU_ShapeProps", (bpy.types.PropertyGroup,), {"__annotations__": _annotations()})


# {
#   "責務": {"DU_OT_shape": "下着の作り直しと、型の値に戻すボタン"},
#   "フィールド": {"what": "apply か reset"},
#   "処理": ["execute で作り直す"]
# }
class DU_OT_shape(bpy.types.Operator):
    bl_idname = "dressup.underwear_shape"
    bl_label = "下着の形"
    bl_options = {"UNDO"}
    what: bpy.props.StringProperty()

    # {
    #   "責務": {"execute": "作り直すか、型の値に戻す"},
    #   "処理": ["戻す時は控えを消す", "下着を作り直す"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "実行結果"}
    # }
    def execute(self, context):
        arm = ui._ready(context)
        if not arm or not bpy.data.collections.get(ui.INNER):
            self.report({"ERROR"}, "下着のある素体で使ってください")
            return {"CANCELLED"}
        if self.what == "reset":
            key = ui.kit_module("inner_wear", True).SHAPE_KEY
            if key in arm:
                del arm[key]
        try:
            rebuild(arm)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


# {
#   "責務": {"DU_PT_shape": "下着の形のパネル"},
#   "フィールド": {"bl_idname": "パネル ID", "bl_label": "見出し", "bl_options": "初期は閉じる"},
#   "処理": ["draw で欄を描く"]
# }
class DU_PT_shape(ui._Panel, bpy.types.Panel):
    bl_idname = "DU_PT_underwear_shape"
    bl_label = "下着の形"
    bl_options = {"DEFAULT_CLOSED"}

    # {
    #   "責務": {"draw": "下着の形の欄を描く"},
    #   "処理": ["品と面を選ぶ欄", "上端・下端・位置・幅", "ボタンと注意書き"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        col, p = self.layout.column(), context.scene.du_shape
        if not ui._ready(context):
            col.label(text="骨のある素体を準備してください")
            return
        col.prop(p, "item")
        col.prop(p, "side", expand=True)
        # 高さは上端と下端を横に並べて、同じ位置が同じ行になるようにする
        row = col.row()
        for title, key in (("上端の高さ", "top"), ("下端の高さ", "bottom")):
            box = row.column(align=True)
            box.label(text=title)
            for i in range(len(POINTS)):
                box.prop(p, "%s%d" % (key, i))
        box = col.column(align=True)
        box.label(text="中央からの左右距離 (前後共通)")
        for i in range(len(POINTS)):
            box.prop(p, "pos%d" % i)
        col.prop(p, "width")
        col.operator("dressup.underwear_shape", text="この形で作り直す").what = "apply"
        col.operator("dressup.underwear_shape", text="型の値に戻す").what = "reset"
        col.label(text="小さくした所は肌が無いので穴に見えます")


CLASSES = (DU_ShapeProps, DU_OT_shape, DU_PT_shape)


# {
#   "責務": {"register": "欄を登録する"},
#   "処理": ["前の登録を外してから登録する"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    unregister()
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.du_shape = bpy.props.PointerProperty(type=DU_ShapeProps)
    bpy.app.driver_namespace["dressup_shape_classes"] = list(CLASSES)


# {
#   "責務": {"unregister": "登録を外す"},
#   "処理": ["控えておいたクラスを外す"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    for c in reversed(bpy.app.driver_namespace.pop("dressup_shape_classes", [])):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
