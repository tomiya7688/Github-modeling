"""Modeling Kit: ベースモデル生成とモデリング補助ツール。"""
bl_info = {
    "name": "Modeling Kit",
    "author": "Claude",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "3Dビュー > サイドバー(N) > Kit",
    "category": "Mesh",
}

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector


# ---------- 部品 ----------

# {
#   "責務": { "_link": "bmesh を新しいオブジェクトにしてシーンへ置く" },
#   "処理": ["メッシュへ書き出して bmesh を解放する", "オブジェクトを作り現在のコレクションへ入れる"],
#   "引数": {"name": "オブジェクト名", "bm": "形状を持つ bmesh"},
#   "戻り値": {"ob": "作ったオブジェクト"}
# }
def _link(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


# {
#   "責務": { "_ball": "楕円球を bmesh に足す" },
#   "処理": ["位置と半径の行列を作る", "ico 球を追加する"],
#   "引数": {"bm": "追加先", "center": "中心", "radii": "XYZ の半径"},
#   "戻り値": []
# }
def _ball(bm, center, radii):
    m = Matrix.Translation(center) @ Matrix.Diagonal((*radii, 1.0))
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=m)


# {
#   "責務": { "_capsule": "両端が丸い棒を bmesh に足す" },
#   "処理": ["a から b への向きを求める", "円錐台を追加する", "両端に球を付ける"],
#   "引数": {"bm": "追加先", "a": "始点", "b": "終点", "ra": "始点側の半径", "rb": "終点側の半径"},
#   "戻り値": []
# }
def _capsule(bm, a, b, ra, rb):
    """a から b へ、太さ ra→rb の丸い棒。"""
    a, b = Vector(a), Vector(b)
    axis = b - a
    rot = axis.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=ra, radius2=rb,
                          depth=axis.length,
                          matrix=Matrix.Translation((a + b) / 2) @ rot)
    _ball(bm, a, (ra, ra, ra))
    _ball(bm, b, (rb, rb, rb))


# {
#   "責務": { "_select_only": "指定した1つだけを選択してアクティブにする" },
#   "処理": ["選択中のものを解除する", "対象をアクティブにして選択する"],
#   "引数": {"ob": "選ぶオブジェクト"},
#   "戻り値": []
# }
def _select_only(ob):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)


# {
#   "責務": { "_smooth_verts": "メッシュの頂点を繰り返しならす" },
#   "処理": ["bmesh に読み込む", "指定回数ならす", "メッシュへ書き戻す"],
#   "引数": {"ob": "対象オブジェクト", "times": "ならす回数"},
#   "戻り値": []
# }
def _smooth_verts(ob, times):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(times):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": { "_remesh": "重ねた部品を1つのなめらかなメッシュにする" },
#   "処理": ["対象だけを選択する", "ボクセルリメッシュする", "頂点をならす", "スムーズシェードにする"],
#   "引数": {"ob": "対象オブジェクト", "voxel": "ボクセルの大きさ", "smooth": "ならす回数"},
#   "戻り値": {"ob": "加工した対象"}
# }
def _remesh(ob, voxel, smooth=6):
    """重ねた部品を1つのなめらかなメッシュにまとめる。"""
    # ボクセルリメッシュは演算子なので対象だけを選択して実行する
    _select_only(ob)
    ob.data.remesh_voxel_size = voxel
    bpy.ops.object.voxel_remesh()
    _smooth_verts(ob, smooth)
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    ob.data.update()
    return ob


# {
#   "責務": { "body_metrics": "素体の基準寸法を返す" },
#   "処理": ["頭の高さと首から下の長さを出す", "各部の高さと幅を比率で決める"],
#   "引数": {"height": "身長", "heads": "頭身"},
#   "戻り値": {"metrics": "部位名をキーにした寸法の辞書"}
# }
def body_metrics(height=1.2, heads=3.5):
    """素体の基準寸法。服や髪を合わせるときに使う。正面は -Y。"""
    h = height / heads                       # 頭の高さ
    rest = height - h                        # 首から下
    return {
        "head_h": h,
        "head_center": Vector((0, 0, height - h / 2)),
        "neck_z": rest,
        "shoulder_z": rest * 0.88,
        "waist_z": rest * 0.62,
        "hip_z": rest * 0.50,
        "shoulder_x": rest * 0.14,
        "hand_x": rest * 0.36,
        "hand_z": rest * 0.52,
        "leg_x": rest * 0.09,
        "rest": rest,
    }


# {
#   "責務": { "_body_head": "素体の頭を作る" },
#   "処理": ["頭の位置に楕円球を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法"},
#   "戻り値": []
# }
def _body_head(bm, m):
    h = m["head_h"]
    _ball(bm, m["head_center"], (h * 0.46, h * 0.44, h * 0.50))


# {
#   "責務": { "_body_neck": "素体の首を作る" },
#   "処理": ["肩から頭の下まで棒を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法"},
#   "戻り値": []
# }
def _body_neck(bm, m):
    r, h = m["rest"], m["head_h"]
    _capsule(bm, (0, 0, m["shoulder_z"]), (0, 0, m["neck_z"] + h * 0.15), r * 0.055, r * 0.055)


# {
#   "責務": { "_body_chest": "素体の胸を作る" },
#   "処理": ["腰の上端から肩の下まで棒を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法"},
#   "戻り値": []
# }
def _body_chest(bm, m):
    r = m["rest"]
    _capsule(bm, (0, 0, m["waist_z"]), (0, 0, m["shoulder_z"] - r * 0.04), r * 0.10, r * 0.12)


# {
#   "責務": { "_body_hips": "素体の腰を作る" },
#   "処理": ["股からくびれまで棒を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法"},
#   "戻り値": []
# }
def _body_hips(bm, m):
    r = m["rest"]
    _capsule(bm, (0, 0, m["hip_z"]), (0, 0, m["waist_z"]), r * 0.12, r * 0.10)


# {
#   "責務": { "_hand_point": "片側の手の位置を返す" },
#   "処理": ["左右の符号を掛けて座標にする"],
#   "引数": {"m": "基準寸法", "s": "左右 (-1 か 1)"},
#   "戻り値": {"point": "手の座標"}
# }
def _hand_point(m, s):
    return (s * m["hand_x"], 0, m["hand_z"])


# {
#   "責務": { "_body_arm": "素体の片腕を作る" },
#   "処理": ["肩から手へ先細りの棒を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法", "s": "左右 (-1 か 1)"},
#   "戻り値": []
# }
def _body_arm(bm, m, s):
    r = m["rest"]
    shoulder = (s * m["shoulder_x"], 0, m["shoulder_z"] - r * 0.03)
    _capsule(bm, shoulder, _hand_point(m, s), r * 0.055, r * 0.038)


# {
#   "責務": { "_body_hand": "素体の片手を作る" },
#   "処理": ["手の位置に楕円球を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法", "s": "左右 (-1 か 1)"},
#   "戻り値": []
# }
def _body_hand(bm, m, s):
    r = m["rest"]
    _ball(bm, _hand_point(m, s), (r * 0.052, r * 0.040, r * 0.058))


# {
#   "責務": { "_body_leg": "素体の片脚を作る" },
#   "処理": ["股から足首へ先細りの棒を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法", "s": "左右 (-1 か 1)"},
#   "戻り値": []
# }
def _body_leg(bm, m, s):
    r = m["rest"]
    hip = (s * m["leg_x"], 0, m["hip_z"])
    ankle = (s * m["leg_x"], 0, r * 0.07)
    _capsule(bm, hip, ankle, r * 0.082, r * 0.050)


# {
#   "責務": { "_body_foot": "素体の片足を作る" },
#   "処理": ["足首の下に前へ長い楕円球を足す"],
#   "引数": {"bm": "追加先", "m": "基準寸法", "s": "左右 (-1 か 1)"},
#   "戻り値": []
# }
def _body_foot(bm, m, s):
    r = m["rest"]
    _ball(bm, (s * m["leg_x"], -r * 0.04, r * 0.045), (r * 0.060, r * 0.10, r * 0.045))


# {
#   "責務": { "make_body": "簡素なマネキン型の全身素体を作る" },
#   "処理": ["寸法を求める", "頭・首・胸・腰を足す", "左右の腕・手・脚・足を足す", "1つのメッシュにまとめる"],
#   "引数": {"height": "身長", "heads": "頭身", "name": "オブジェクト名"},
#   "戻り値": {"ob": "素体"}
# }
def make_body(height=1.2, heads=3.5, name="BaseBody"):
    """簡素なマネキン型の全身素体。足裏が Z=0。"""
    m = body_metrics(height, heads)
    bm = bmesh.new()
    _body_head(bm, m)
    _body_neck(bm, m)
    _body_chest(bm, m)
    _body_hips(bm, m)
    for s in (-1, 1):
        _body_arm(bm, m, s)
        _body_hand(bm, m, s)
        _body_leg(bm, m, s)
        _body_foot(bm, m, s)
    return _remesh(_link(name, bm), height / 160, smooth=4)


# {
#   "責務": { "_head_skull": "頭ベースの頭がい骨を作る" },
#   "処理": ["大きな楕円球を足す"],
#   "引数": {"bm": "追加先", "s": "頭の大きさ"},
#   "戻り値": []
# }
def _head_skull(bm, s):
    _ball(bm, (0, 0, s * 0.04), (s * 0.45, s * 0.46, s * 0.46))


# {
#   "責務": { "_head_jaw": "頭ベースのあごを作る" },
#   "処理": ["前下に楕円球を足す"],
#   "引数": {"bm": "追加先", "s": "頭の大きさ"},
#   "戻り値": []
# }
def _head_jaw(bm, s):
    _ball(bm, (0, -s * 0.08, -s * 0.14), (s * 0.36, s * 0.34, s * 0.30))


# {
#   "責務": { "_head_nose": "頭ベースの鼻を作る" },
#   "処理": ["正面に小さな楕円球を足す"],
#   "引数": {"bm": "追加先", "s": "頭の大きさ"},
#   "戻り値": []
# }
def _head_nose(bm, s):
    _ball(bm, (0, -s * 0.44, -s * 0.08), (s * 0.04, s * 0.05, s * 0.035))


# {
#   "責務": { "_head_ear": "頭ベースの片耳を作る" },
#   "処理": ["横に縦長の楕円球を足す"],
#   "引数": {"bm": "追加先", "s": "頭の大きさ", "x": "左右 (-1 か 1)"},
#   "戻り値": []
# }
def _head_ear(bm, s, x):
    _ball(bm, (x * s * 0.45, s * 0.02, -s * 0.06), (s * 0.05, s * 0.07, s * 0.11))


# {
#   "責務": { "make_head": "丸顔の頭ベースを作る" },
#   "処理": ["頭がい骨・あご・鼻・両耳を足す", "1つのメッシュにまとめる"],
#   "引数": {"size": "頭の大きさ", "name": "オブジェクト名"},
#   "戻り値": {"ob": "頭ベース"}
# }
def make_head(size=0.35, name="BaseHead"):
    """丸顔の頭ベース（あご・鼻・耳つき）。原点は頭の中心。"""
    bm = bmesh.new()
    _head_skull(bm, size)
    _head_jaw(bm, size)
    _head_nose(bm, size)
    for x in (-1, 1):
        _head_ear(bm, size, x)
    return _remesh(_link(name, bm), size / 70, smooth=3)


# {
#   "責務": { "_hand_palm": "手ベースの手のひらを作る" },
#   "処理": ["手首から指の付け根へ4本の棒を足す"],
#   "引数": {"bm": "追加先", "s": "手の大きさ"},
#   "戻り値": []
# }
def _hand_palm(bm, s):
    for x in (-0.13, -0.04, 0.05, 0.13):
        _capsule(bm, (0, 0, s * 0.05), (x * s, 0, s * 0.45), s * 0.11, s * 0.055)


# {
#   "責務": { "_hand_fingers": "手ベースの4本の指を作る" },
#   "処理": ["長さを変えた棒を4本足す"],
#   "引数": {"bm": "追加先", "s": "手の大きさ"},
#   "戻り値": []
# }
def _hand_fingers(bm, s):
    for x, length in ((-0.15, 0.30), (-0.05, 0.37), (0.06, 0.39), (0.17, 0.33)):
        _capsule(bm, (x * s * 0.9, 0, s * 0.45), (x * s * 1.3, 0, s * (0.45 + length)),
                 s * 0.050, s * 0.040)


# {
#   "責務": { "_hand_thumb": "手ベースの親指を作る" },
#   "処理": ["横へ開いた棒を足す"],
#   "引数": {"bm": "追加先", "s": "手の大きさ"},
#   "戻り値": []
# }
def _hand_thumb(bm, s):
    _capsule(bm, (-s * 0.10, 0, s * 0.18), (-s * 0.36, -s * 0.03, s * 0.44), s * 0.075, s * 0.048)


# {
#   "責務": { "make_hand": "5本指の手のベースを作る" },
#   "処理": ["手のひら・指・親指を足す", "1つのメッシュにまとめる"],
#   "引数": {"size": "手の大きさ", "name": "オブジェクト名"},
#   "戻り値": {"ob": "手ベース"}
# }
def make_hand(size=0.2, name="BaseHand"):
    """5本指の手のベース。指は +Z 向き、原点は手首。"""
    bm = bmesh.new()
    _hand_palm(bm, size)
    _hand_fingers(bm, size)
    _hand_thumb(bm, size)
    return _remesh(_link(name, bm), size / 90, smooth=2)


# ---------- ツール ----------

# {
#   "責務": { "setup_mirror": "-X 側を消してミラーで左右対称にする" },
#   "処理": ["-X 側を切り落とす", "ミラーモディファイアを用意する", "クリップと結合を有効にする"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": {"mod": "ミラーモディファイア"}
# }
def setup_mirror(ob):
    """X の負側を削除し、ミラーモディファイアで左右対称にする。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(1, 0, 0),
                           clear_inner=True)
    bm.to_mesh(ob.data)
    bm.free()
    mod = next((m for m in ob.modifiers if m.type == "MIRROR"), None)
    if mod is None:
        mod = ob.modifiers.new("Mirror", "MIRROR")
    mod.use_clip = True
    mod.use_mirror_merge = True
    return mod


# {
#   "責務": { "_bottom_center": "頂点群の底面の中心を返す" },
#   "処理": ["XY は範囲の中央、Z は最小値を取る"],
#   "引数": {"co": "頂点座標の一覧"},
#   "戻り値": {"base": "底面の中心"}
# }
def _bottom_center(co):
    return Vector(((min(v.x for v in co) + max(v.x for v in co)) / 2,
                   (min(v.y for v in co) + max(v.y for v in co)) / 2,
                   min(v.z for v in co)))


# {
#   "責務": { "_bake_world": "ワールド変換をメッシュに焼き込む" },
#   "処理": ["共有メッシュは複製する", "行列を頂点に適用する", "反転していれば面の向きを直す"],
#   "引数": {"ob": "対象オブジェクト", "mw": "ワールド行列"},
#   "戻り値": []
# }
def _bake_world(ob, mw):
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    ob.data.transform(mw)
    if mw.determinant() < 0:
        ob.data.flip_normals()


# {
#   "責務": { "clean_transform": "回転・拡大を適用し原点を底面の中心に移す" },
#   "処理": ["子の位置を覚える", "変換を焼き込む", "原点を底面の中心へ移す", "親を外して子の位置を戻す"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": []
# }
def clean_transform(ob):
    """回転・拡大を適用し、原点を底面の中心に移す。"""
    mw = ob.matrix_world.copy()
    children = [(c, c.matrix_world.copy()) for c in ob.children]
    _bake_world(ob, mw)
    co = [v.co for v in ob.data.vertices]
    if co:
        base = _bottom_center(co)
        ob.data.transform(Matrix.Translation(-base))
    else:
        base = mw.translation
    ob.parent = None
    ob.matrix_world = Matrix.Translation(base)
    bpy.context.view_layer.update()
    for child, matrix in children:
        child.matrix_world = matrix


# {
#   "責務": { "batch_rename": "選んだオブジェクトを連番の名前にする" },
#   "処理": ["名前順に並べる", "衝突を避けて仮の名前にする", "連番を付ける"],
#   "引数": {"objects": "対象の一覧", "prefix": "接頭辞"},
#   "戻り値": []
# }
def batch_rename(objects, prefix):
    """選んだオブジェクトを prefix_01, prefix_02 ... にする。"""
    objs = sorted(objects, key=lambda o: o.name)
    for i, o in enumerate(objs):
        o.name = f"__tmp_rename_{i}"
    for i, o in enumerate(objs, 1):
        o.name = f"{prefix}_{i:02d}"


# {
#   "責務": { "check_mesh": "モデリングで問題になりやすい箇所を数える" },
#   "処理": ["bmesh に読み込む", "面・Nゴン・三角・非多様体辺・孤立頂点を数える"],
#   "引数": {"ob": "対象オブジェクト"},
#   "戻り値": {"result": "項目名と数の辞書"}
# }
def check_mesh(ob):
    """モデリング上の問題になりやすい箇所を数える。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    result = {
        "faces": len(bm.faces),
        "ngons": sum(len(f.verts) > 4 for f in bm.faces),
        "tris": sum(len(f.verts) == 3 for f in bm.faces),
        "non_manifold_edges": sum(not e.is_manifold for e in bm.edges),
        "loose_verts": sum(not v.link_edges for v in bm.verts),
    }
    bm.free()
    return result


# {
#   "責務": { "_export_one": "選択中の1オブジェクトを指定形式で書き出す" },
#   "処理": ["GLB・FBX・STL のうち指定されたものを書き出す"],
#   "引数": {"stem": "拡張子を除くパス", "formats": "形式の一覧"},
#   "戻り値": {"written": "書き出したパスの一覧"}
# }
def _export_one(stem, formats):
    written = []
    if "GLB" in formats:
        bpy.ops.export_scene.gltf(filepath=stem + ".glb", export_format="GLB",
                                  use_selection=True, export_apply=True)
        written.append(stem + ".glb")
    if "FBX" in formats:
        bpy.ops.export_scene.fbx(filepath=stem + ".fbx", use_selection=True)
        written.append(stem + ".fbx")
    if "STL" in formats:
        bpy.ops.wm.stl_export(filepath=stem + ".stl", export_selected_objects=True)
        written.append(stem + ".stl")
    return written


# {
#   "責務": { "batch_export": "オブジェクトごとにファイルへ書き出す" },
#   "処理": ["今の選択を覚える", "1つずつ選択して書き出す", "選択を元に戻す"],
#   "引数": {"objects": "対象の一覧", "folder": "出力先", "formats": "形式の一覧"},
#   "戻り値": {"written": "書き出したパスの一覧"}
# }
def batch_export(objects, folder, formats=("GLB", "FBX", "STL")):
    """オブジェクトごとに書き出す。位置は原点に寄せない。"""
    os.makedirs(folder, exist_ok=True)
    view = bpy.context.view_layer
    selected, active = list(bpy.context.selected_objects), view.objects.active
    written = []
    for ob in objects:
        for o in view.objects:
            o.select_set(False)
        ob.select_set(True)
        view.objects.active = ob
        written += _export_one(os.path.join(folder, bpy.path.clean_name(ob.name)), formats)
    for o in view.objects:
        o.select_set(o in selected)
    view.objects.active = active
    return written


# {
#   "責務": { "_read_pixels": "画像の大きさと画素を読み込む" },
#   "処理": ["画像を読み込む", "大きさを確かめる", "画素を取り出して画像を破棄する"],
#   "引数": {"path": "画像ファイル"},
#   "戻り値": ["幅", "高さ", "画素値の一覧"]
# }
def _read_pixels(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    if not w or not h:
        bpy.data.images.remove(img)
        raise ValueError(f"画像を読み込めません: {path}")
    px = list(img.pixels)
    bpy.data.images.remove(img)
    return w, h, px


# {
#   "責務": { "_sample_grid": "画像をマス目に区切って各マスの中央の色を取る" },
#   "処理": ["各マスの中央画素を 0-255 の RGBA にする"],
#   "引数": {"w": "画像の幅", "px": "画素値の一覧", "cell": "1マスのピクセル数", "nx": "横のマス数", "ny": "縦のマス数"},
#   "戻り値": {"grid": "(i, j) から色への辞書。j=0 が下"}
# }
def _sample_grid(w, px, cell, nx, ny):
    grid = {}
    for i in range(nx):
        for j in range(ny):
            k = ((j * cell + cell // 2) * w + i * cell + cell // 2) * 4
            grid[i, j] = tuple(round(v * 255) for v in px[k:k + 4])
    return grid


# {
#   "責務": { "_outside_cells": "外周につながる背景と透明のマスを探す" },
#   "処理": ["外周のマスから塗りつぶし探索する"],
#   "引数": {"grid": "マスの色", "nx": "横のマス数", "ny": "縦のマス数"},
#   "戻り値": {"outside": "抜くマスの集合"}
# }
def _outside_cells(grid, nx, ny):
    bg = grid[0, 0]
    outside = set()
    stack = [(i, j) for i, j in grid if i in (0, nx - 1) or j in (0, ny - 1)]
    while stack:
        p = stack.pop()
        if p in outside or p not in grid or not (grid[p][3] < 128 or grid[p] == bg):
            continue
        outside.add(p)
        i, j = p
        stack += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
    return outside


# {
#   "責務": { "_cell_quads": "1マス分の立方体のうち外に出る面を返す" },
#   "処理": ["前後の面を作る", "隣が空いている側面を足す"],
#   "引数": {"cells": "描かれたマス", "i": "横位置", "j": "縦位置", "depth": "厚み"},
#   "戻り値": {"quads": "マス座標の四角形の一覧"}
# }
def _cell_quads(cells, i, j, depth):
    quads = [[(i, 0, j), (i + 1, 0, j), (i + 1, 0, j + 1), (i, 0, j + 1)],
             [(i + 1, depth, j), (i, depth, j), (i, depth, j + 1), (i + 1, depth, j + 1)]]
    if (i - 1, j) not in cells:
        quads.append([(i, depth, j), (i, 0, j), (i, 0, j + 1), (i, depth, j + 1)])
    if (i + 1, j) not in cells:
        quads.append([(i + 1, 0, j), (i + 1, depth, j), (i + 1, depth, j + 1), (i + 1, 0, j + 1)])
    if (i, j - 1) not in cells:
        quads.append([(i, depth, j), (i + 1, depth, j), (i + 1, 0, j), (i, 0, j)])
    if (i, j + 1) not in cells:
        quads.append([(i, 0, j + 1), (i + 1, 0, j + 1), (i + 1, depth, j + 1), (i, depth, j + 1)])
    return quads


# {
#   "責務": { "_voxel_geometry": "マスの集まりから頂点・面・色番号を作る" },
#   "処理": ["中央と下端を原点にする", "各マスの面を作り頂点を共有する"],
#   "引数": {"cells": "マスから RGB への辞書", "colors": "使う色の一覧", "size": "1マスの長さ", "depth": "厚み"},
#   "戻り値": ["頂点の一覧", "面の一覧", "面ごとの色番号"]
# }
def _voxel_geometry(cells, colors, size, depth):
    mid = (min(i for i, _ in cells) + max(i for i, _ in cells) + 1) / 2
    low = min(j for _, j in cells)
    verts, faces, index, mats = [], [], {}, []
    for (i, j), c in cells.items():
        for quad in _cell_quads(cells, i, j, depth):
            face = []
            for key in quad:
                if key not in index:
                    x, y, z = key
                    index[key] = len(verts)
                    verts.append(((x - mid) * size, (y - depth / 2) * size, (z - low) * size))
                face.append(index[key])
            faces.append(face)
            mats.append(colors.index(c))
    return verts, faces, mats


# {
#   "責務": { "_pixel_material": "色に対応する材質を用意する" },
#   "処理": ["同じ色の材質があれば使う", "無ければリニア色で作る"],
#   "引数": {"c": "sRGB の RGB"},
#   "戻り値": {"m": "材質"}
# }
def _pixel_material(c):
    hexname = "Pixel_%02X%02X%02X" % c
    m = bpy.data.materials.get(hexname)
    if m is None:
        m = bpy.data.materials.new(hexname)
        if not m.node_tree:
            m.use_nodes = True
        lin = [v / 3294.6 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c]
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*lin, 1)
    return m


# {
#   "責務": { "pixel_to_voxel": "ドット絵を厚みのあるボクセルモデルにする" },
#   "処理": ["画像を読む", "背景を抜いて描かれたマスを選ぶ", "形状を作る", "色ごとの材質を割り当てる"],
#   "引数": {"path": "画像ファイル", "cell": "1マスのピクセル数", "size": "1マスの長さ", "depth": "厚みのマス数", "name": "オブジェクト名"},
#   "戻り値": {"ob": "ボクセルモデル"}
# }
def pixel_to_voxel(path, cell=10, size=0.01, depth=6, name="Voxel"):
    """ドット絵 (PNG/BMP) を厚みのあるボクセルモデルにする。

    cell: 元画像の何ピクセルを1マスにするか。外周につながる背景色と透明部分は抜く。
    """
    w, h, px = _read_pixels(path)
    nx, ny = w // cell, h // cell
    grid = _sample_grid(w, px, cell, nx, ny)
    outside = _outside_cells(grid, nx, ny)
    cells = {p: c[:3] for p, c in grid.items() if p not in outside and c[3] >= 128}
    if not cells:
        raise ValueError("描かれたマスがありません")
    colors = sorted(set(cells.values()))
    verts, faces, mats = _voxel_geometry(cells, colors, size, depth)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for c in colors:
        me.materials.append(_pixel_material(c))
    me.polygons.foreach_set("material_index", mats)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


# ---------- 画面 ----------

# {
#   "責務": { "_meshes": "選択中のメッシュを返す" },
#   "処理": ["選択中から種類が MESH のものを集める"],
#   "引数": {"context": "Blender のコンテキスト"},
#   "戻り値": {"meshes": "メッシュの一覧"}
# }
def _meshes(context):
    return [o for o in context.selected_objects if o.type == "MESH"]


# {
#   "責務": { "_Base": "操作の共通設定" },
#   "フィールド": {"bl_options": "元に戻すに対応する設定"},
#   "処理": ["オブジェクトモードでだけ使えるようにする"]
# }
class _Base:
    bl_options = {"REGISTER", "UNDO"}

    # {
    #   "責務": { "poll": "使える状態か判定する" },
    #   "処理": ["オブジェクトモードか調べる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"ok": "使えるか"}
    # }
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"


# {
#   "責務": { "KIT_OT_add": "ベースを追加する操作" },
#   "フィールド": {"kind": "種類", "height": "身長", "heads": "頭身"},
#   "処理": ["種類に応じて作り、カーソル位置へ置いて選択する"]
# }
class KIT_OT_add(_Base, bpy.types.Operator):
    bl_idname = "kit.add_base"
    bl_label = "ベースを追加"

    kind: bpy.props.EnumProperty(name="種類", items=[
        ("BODY", "全身", ""), ("HEAD", "頭", ""), ("HAND", "手", "")])
    height: bpy.props.FloatProperty(name="身長（全身）", default=1.2, min=0.2, max=3.0, unit="LENGTH")
    heads: bpy.props.FloatProperty(name="頭身（全身）", default=3.5, min=2.0, max=8.0)

    # {
    #   "責務": { "execute": "ベースを作って置く" },
    #   "処理": ["種類に応じて作る", "カーソル位置に置く", "それだけを選択する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        if self.kind == "BODY":
            ob = make_body(self.height, self.heads)
        else:
            ob = make_head() if self.kind == "HEAD" else make_hand()
        ob.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_mirror": "左右対称にする操作" },
#   "フィールド": {"bl_idname": "操作の識別名"},
#   "処理": ["選択中のメッシュにミラーを設定する"]
# }
class KIT_OT_mirror(_Base, bpy.types.Operator):
    bl_idname = "kit.mirror"
    bl_label = "左右対称にする（-X側を削除）"

    # {
    #   "責務": { "execute": "選択メッシュを左右対称にする" },
    #   "処理": ["各メッシュにミラーを設定する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        for ob in _meshes(context):
            setup_mirror(ob)
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_clean": "変換を適用する操作" },
#   "フィールド": {"bl_idname": "操作の識別名"},
#   "処理": ["選択中のメッシュの原点を足元にする"]
# }
class KIT_OT_clean(_Base, bpy.types.Operator):
    bl_idname = "kit.clean"
    bl_label = "回転・拡大を適用／原点を足元へ"

    # {
    #   "責務": { "execute": "選択メッシュの変換を適用する" },
    #   "処理": ["各メッシュを整える"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        for ob in _meshes(context):
            clean_transform(ob)
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_rename": "名前を一括変更する操作" },
#   "フィールド": {"prefix": "接頭辞"},
#   "処理": ["接頭辞を聞いて連番にする"]
# }
class KIT_OT_rename(_Base, bpy.types.Operator):
    bl_idname = "kit.rename"
    bl_label = "名前を一括変更"
    prefix: bpy.props.StringProperty(name="接頭辞", default="Part")

    # {
    #   "責務": { "invoke": "接頭辞の入力欄を出す" },
    #   "処理": ["ダイアログを開く"],
    #   "引数": {"context": "Blender のコンテキスト", "event": "呼び出しイベント"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    # {
    #   "責務": { "execute": "連番の名前にする" },
    #   "処理": ["選択中のものを改名する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        batch_rename(context.selected_objects, self.prefix)
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_check": "ポリゴンを調べる操作" },
#   "フィールド": {"bl_idname": "操作の識別名"},
#   "処理": ["選択中のメッシュの集計を表示する"]
# }
class KIT_OT_check(_Base, bpy.types.Operator):
    bl_idname = "kit.check"
    bl_label = "ポリゴンをチェック"

    # {
    #   "責務": { "execute": "メッシュの集計を表示する" },
    #   "処理": ["各メッシュを調べて報告する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        for ob in _meshes(context):
            r = check_mesh(ob)
            self.report({"INFO"}, f"{ob.name}: 面{r['faces']} 三角{r['tris']} "
                        f"Nゴン{r['ngons']} 非多様体辺{r['non_manifold_edges']} "
                        f"孤立頂点{r['loose_verts']}")
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_export": "一括書き出しの操作" },
#   "フィールド": {"directory": "出力先"},
#   "処理": ["フォルダを選ばせて書き出す"]
# }
class KIT_OT_export(_Base, bpy.types.Operator):
    bl_idname = "kit.export"
    bl_label = "一括書き出し (GLB/FBX/STL)"
    directory: bpy.props.StringProperty(subtype="DIR_PATH")

    # {
    #   "責務": { "invoke": "出力先の選択画面を出す" },
    #   "処理": ["ファイル選択を開く"],
    #   "引数": {"context": "Blender のコンテキスト", "event": "呼び出しイベント"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    # {
    #   "責務": { "execute": "選択メッシュを書き出す" },
    #   "処理": ["書き出して件数を報告する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        files = batch_export(_meshes(context), bpy.path.abspath(self.directory))
        self.report({"INFO"}, f"{len(files)} ファイルを書き出しました")
        return {"FINISHED"}


# {
#   "責務": { "KIT_OT_voxel": "ドット絵から立体を作る操作" },
#   "フィールド": {"filepath": "画像", "cell": "1マスのピクセル数", "depth": "厚み"},
#   "処理": ["画像を選ばせてボクセル化する"]
# }
class KIT_OT_voxel(_Base, bpy.types.Operator):
    bl_idname = "kit.voxel"
    bl_label = "ドット絵から立体を作る"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    cell: bpy.props.IntProperty(name="1マスのピクセル数", default=10, min=1)
    depth: bpy.props.IntProperty(name="厚み（マス）", default=6, min=1)

    # {
    #   "責務": { "invoke": "画像の選択画面を出す" },
    #   "処理": ["ファイル選択を開く"],
    #   "引数": {"context": "Blender のコンテキスト", "event": "呼び出しイベント"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    # {
    #   "責務": { "execute": "画像をボクセル化する" },
    #   "処理": ["変換し、失敗したら理由を報告する"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": {"status": "操作結果の集合"}
    # }
    def execute(self, context):
        try:
            pixel_to_voxel(bpy.path.abspath(self.filepath), self.cell, depth=self.depth)
        except (RuntimeError, ValueError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


# {
#   "責務": { "KIT_PT_panel": "サイドバーのパネル" },
#   "フィールド": {"bl_category": "タブ名"},
#   "処理": ["各操作のボタンを並べる"]
# }
class KIT_PT_panel(bpy.types.Panel):
    bl_label = "Modeling Kit"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Kit"

    # {
    #   "責務": { "draw": "パネルを描く" },
    #   "処理": ["追加ボタンを並べる", "各ツールのボタンを並べる"],
    #   "引数": {"context": "Blender のコンテキスト"},
    #   "戻り値": []
    # }
    def draw(self, context):
        col = self.layout.column()
        for kind, label in (("BODY", "全身の素体"), ("HEAD", "頭"), ("HAND", "手")):
            col.operator("kit.add_base", text=label + "を追加").kind = kind
        col.separator()
        for op in ("kit.mirror", "kit.clean", "kit.rename", "kit.check", "kit.export", "kit.voxel"):
            col.operator(op)


CLASSES = (KIT_OT_add, KIT_OT_mirror, KIT_OT_clean, KIT_OT_rename,
           KIT_OT_check, KIT_OT_export,
           KIT_OT_voxel, KIT_PT_panel)


# {
#   "責務": { "register": "クラスを登録する" },
#   "処理": ["順に登録する"],
#   "引数": {},
#   "戻り値": []
# }
def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


# {
#   "責務": { "unregister": "クラスの登録を解除する" },
#   "処理": ["逆順に解除する"],
#   "引数": {},
#   "戻り値": []
# }
def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
