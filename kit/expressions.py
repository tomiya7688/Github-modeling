"""表情の切り替え。表情キー・瞳のハイライト・貼り物 (頬の赤み・涙・汗など) を expressions.json から付ける。

  import expressions
  expressions.catalog()            # -> {key: 表示名}
  expressions.apply(arm, "smile")  # 今表示している頭に表情を付ける
  expressions.reset(arm)           # 全部の頭を付ける前の顔に戻す

頭を付け替えた (head_swap.swap) 後や体型を変えた後は apply を呼び直す。
単体で実行すると一覧画像を作る (既定は ichigo の頭で output/expressions/catalog.png):
  blender -b -t 2 --factory-startup --python expressions.py [-- 頭のキー 出力画像]
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   apply → find_face → remove_extras → set_keys / set_highlight → add_extras
#   一覧画像: main → setup_scene → apply と描画 → montage
# [1] 一覧と対象の顔
#   catalog: 選べる表情の一覧を返す
#   bound_meshes: Armature に付いているメッシュを返す (貼り物は除く)
#   is_shown: オブジェクトが表示される状態かを返す
#   find_face: 今表示している顔のメッシュを返す
# [2] 表情キーとハイライト
#   face_keys: VRoid の顔の表情キーを定義名で引ける辞書にする
#   set_keys: 1つのメッシュの表情キーを指定の値にする
#   clear_material: 何も描かない透明の材質を返す
#   set_highlight: 顔の瞳のハイライトを出す・消す
# [3] 貼り物の絵を描く共通処理
#   soft_edge: 符号付き距離を、縁をなめらかにした不透明度にする
#   segment_distance: 各画素から線分までの距離を返す
#   layer: 下の色の上に色を不透明度で重ねる
# [4] 貼り物の絵の種類
#   draw_blush: 頬の赤みと斜め線を描く
#   draw_shyblush: 顔を赤くする濃いめの赤みを描く
#   drop_distance: しずく形 (上がとがり下が丸い) の符号付き距離を返す
#   draw_tear: 頬を流れる涙の筋と下の粒を描く
#   draw_sweat: 汗 (涙の粒) のしずくを描く
#   draw_anger: 怒りマーク (4つの曲がった線) を描く
#   draw_zzz: 大きさの違う Z を3つ描く
#   sparkle_distance: 4方向に尖った光の形の距離を返す
#   draw_star: 顔の横に散る金色のきらめきを描く
#   draw_glint: 瞳に足す大きめの白い光を描く
#   draw_eyestar: 瞳の中の星の光を描く
#   draw_shade: 瞳の色を沈ませる暗い楕円を描く
#   draw_gloom: 額にかかる青紫の縦線 (どんより) を描く
#   draw_flower: のんびりした雰囲気の小花を描く
#   draw_ray: 上から差す希望の光 (淡い後光と白金の輝き) を描く
# [5] 材質と貼る位置
#   decal_material: 貼り物の絵を陰影なしで透過表示する材質を返す
#   mixed_coords: 表情キーを反映した頂点のワールド座標を返す (骨の姿勢は含まない)
#   surface_tree: メッシュ群の指定材質の面からレイ判定用の木を作る
#   eye_centers: 左右の瞳の中心を返す
#   patch_points: 貼り物の格子点を顔の上か頭の手前に置いた座標を返す
#   patch_mesh: 格子点から UV 付きのメッシュを作る
# [6] 貼り物の付け外し
#   add_decal: 貼り物を1つ作って頭の骨に付ける
#   add_extras: 表情の貼り物をまとめて付ける
#   remove_extras: この Armature の貼り物を消す
# [7] 表情の適用と解除
#   apply: 今表示している頭に表情を付ける
#   reset: すべての頭を表情を付ける前の顔に戻す
# [8] 一覧画像の作成
#   setup_scene: 撮影する体とカメラを用意する
#   montage: 撮った画像を番号と名前付きで並べる
#   main: 表情の一覧画像を作る
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import json
import math
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# 元の表情値・元の材質を覚えるプロパティ、貼り物の目印、今の表情を覚えるプロパティ
ORIGINAL, HIGHLIGHT, DECAL, CURRENT = "expr_original", "expr_highlight", "expr_decal", "expression"
BODY = "Victoria_Rubin"
FONT = "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"
TILE, COLUMNS, BACK = 500, 5, (170, 188, 210)

with open(os.path.join(ROOT, "expressions.json"), encoding="utf-8") as _f:
    CFG = json.load(_f)


# ===== 一覧と対象の顔 =====

# {
#   "責務": { "catalog": "選べる表情の一覧を返す" },
#   "処理": ["設定の順にキーと表示名を並べる"],
#   "引数": {},
#   "戻り値": { "expressions": "キーから表示名への辞書" }
# }
def catalog():
    # 画面などで使う、キーと表示名の対応
    return {key: spec["name"] for key, spec in CFG["expressions"].items()}


# ---------------------------------------------------------------- 対象の顔
# {
#   "責務": { "bound_meshes": "Armature に付いているメッシュを返す (貼り物は除く)" },
#   "処理": ["親とアーマチュアモディファイアを調べる"],
#   "引数": { "arm": "Armature" },
#   "戻り値": { "meshes": "オブジェクトの一覧" }
# }
def bound_meshes(arm):
    import bpy
    import head_swap
    # 貼り物 (頬の赤みなど) は表情で作り直すので、顔の部品に含めない
    return [o for o in bpy.data.objects if o.type == "MESH" and not o.get(DECAL) and head_swap.is_bound(o, arm)]


# {
#   "責務": { "is_shown": "オブジェクトが表示される状態かを返す" },
#   "処理": ["本体と所属コレクションの非表示を調べる"],
#   "引数": { "o": "オブジェクト" },
#   "戻り値": { "shown": "表示されるなら True" }
# }
def is_shown(o):
    # オブジェクト自体と所属コレクションの両方が描画対象かを見る
    return not o.hide_render and not any(c.hide_render for c in o.users_collection)


# {
#   "責務": { "find_face": "今表示している顔のメッシュを返す" },
#   "処理": ["表示中のメッシュから表情キーと顔の肌と瞳を持つものを選ぶ"],
#   "引数": { "arm": "Armature" },
#   "戻り値": { "face": "顔のオブジェクト" },
#   "エラー": { "ValueError": "表情のある顔が無い" }
# }
def find_face(arm):
    for o in bound_meshes(arm):
        names = [m.name for m in o.data.materials if m]
        # 顔の肌と瞳の材質があり、表情キーを持つ表示中のメッシュを顔とする
        parts = ("Face_00_SKIN", "EyeIris")
        if is_shown(o) and o.data.shape_keys and all(any(p in n for n in names) for p in parts):
            return o
    raise ValueError("表情を付けられる顔が見つかりません")


# ---------------------------------------------------------------- 表情キーとハイライト
# {
#   "責務": { "face_keys": "VRoid の顔の表情キーを定義名で引ける辞書にする" },
#   "処理": ["target_番号 または元の名前で探す"],
#   "引数": { "ob": "メッシュ" },
#   "戻り値": { "keys": "定義名から表情キーへの辞書。顔の表情が無ければ空" }
# }
def face_keys(ob):
    if not ob.data.shape_keys:
        return {}
    blocks = ob.data.shape_keys.key_blocks
    found = {}
    # 素体によってキー名が target_<番号> の場合と設定の名前の場合がある
    for index, name in enumerate(CFG["targets"]):
        key = blocks.get(f"target_{index}") or blocks.get(name)
        if key:
            found[name] = key
    return found


# {
#   "責務": { "set_keys": "1つのメッシュの表情キーを指定の値にする" },
#   "処理": ["初回は元の値を覚える", "指定が無ければ元の値、あれば指定値 (ほかは0) にする"],
#   "引数": { "ob": "メッシュ", "values": "定義名から値への辞書。None は元の顔" },
#   "戻り値": [],
#   "副作用": { "ob": "表情キーの値と元の値の記録を変える" }
# }
def set_keys(ob, values):
    keys = face_keys(ob)
    if not keys:
        return
    # 最初に変える前の値を控えて、戻せるようにする
    if ORIGINAL not in ob:
        ob[ORIGINAL] = {name: key.value for name, key in keys.items()}
    # values が None なら元の値に戻し、指定に無いキーは 0 にする
    for name, key in keys.items():
        key.value = ob[ORIGINAL].get(name, 0.0) if values is None else values.get(name, 0.0)


# {
#   "責務": { "clear_material": "何も描かない透明の材質を返す" },
#   "処理": ["無ければ透明だけの材質を作る"],
#   "引数": {},
#   "戻り値": { "material": "透明の材質" }
# }
def clear_material():
    import bpy
    material = bpy.data.materials.get("expr_clear")
    if material:
        # 一度作った透明材質を使い回す
        return material
    material = bpy.data.materials.new("expr_clear")
    material.use_nodes = True
    # 透明として描くための描画方式
    material.surface_render_method = "BLENDED"
    nodes = material.node_tree.nodes
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(nodes.new("ShaderNodeBsdfTransparent").outputs[0], out.inputs["Surface"])
    return material


# {
#   "責務": { "set_highlight": "顔の瞳のハイライトを出す・消す" },
#   "処理": ["消すときは材質を覚えて透明に差し替える", "出すときは覚えた材質に戻す"],
#   "引数": { "ob": "メッシュ", "visible": "True なら出す" },
#   "戻り値": [],
#   "副作用": { "ob": "ハイライトの材質スロットを差し替える" }
# }
def set_highlight(ob, visible):
    import bpy
    materials = ob.data.materials
    if visible and HIGHLIGHT in ob:
        # 控えておいた元の材質に差し戻す
        for index, name in ob[HIGHLIGHT].to_dict().items():
            materials[int(index)] = bpy.data.materials[name]
        del ob[HIGHLIGHT]
    # ハイライトを消すときは、元の材質名を控えてから透明に差し替える
    elif not visible and HIGHLIGHT not in ob:
        saved = {str(i): m.name for i, m in enumerate(materials) if m and "EyeHighlight" in m.name}
        if saved:
            ob[HIGHLIGHT] = saved
            for index in saved:
                materials[int(index)] = clear_material()


# ---------------------------------------------------------------- 貼り物の絵
# {
#   "責務": { "soft_edge": "符号付き距離を、縁をなめらかにした不透明度にする" },
#   "処理": ["内側を1、外側を0にして境目をぼかす"],
#   "引数": { "d": "内側が負の距離の配列", "width": "ぼかす幅" },
#   "戻り値": { "alpha": "0-1 の配列" }
# }
def soft_edge(d, width=0.06):
    import numpy as np
    # 距離 d が負 (内側) なら不透明で、境目は width の幅でぼかす
    return np.clip(0.5 - d / width, 0, 1)


# {
#   "責務": { "segment_distance": "各画素から線分までの距離を返す" },
#   "処理": ["線分上の一番近い点を求めて距離を測る"],
#   "引数": { "x": "横位置の配列", "y": "縦位置の配列", "a": "始点", "b": "終点" },
#   "戻り値": { "distance": "距離の配列" }
# }
def segment_distance(x, y, a, b):
    import numpy as np
    dx, dy = b[0] - a[0], b[1] - a[1]
    # t を 0〜1 に丸めて、線分の端より外は端点との距離にする
    t = np.clip(((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


# {
#   "責務": { "layer": "下の色の上に色を不透明度で重ねる" },
#   "処理": ["色を混ぜて不透明度を足す"],
#   "引数": { "px": "RGBA の配列 (書き換える)", "color": "sRGB 0-255", "alpha": "不透明度の配列" },
#   "戻り値": []
# }
def layer(px, color, alpha):
    import numpy as np
    rgb = np.array(color, np.float32) / 255
    # 手前の色 (alpha) を、下の絵の上に重ねる合成
    under = px[..., 3] * (1 - alpha)
    total = alpha + under
    px[..., :3] = (rgb * alpha[..., None] + px[..., :3] * under[..., None]) / np.maximum(total, 1e-6)[..., None]
    px[..., 3] = total


# ===== 貼り物の絵の種類 =====

# {
#   "責務": { "draw_blush": "頬の赤みと斜め線を描く" },
#   "処理": ["ぼかした楕円を塗る", "斜め線を重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)", "strength": "赤みの濃さ", "lines": "線の横位置の一覧" },
#   "戻り値": []
# }
def draw_blush(px, x, y, strength=0.6, lines=(-0.3, 0.2)):
    import numpy as np
    # 丸いぼかしの赤みを敷いてから、斜めの線を入れる
    layer(px, (255, 105, 130), np.clip(1 - (x * x + y * y), 0, 1) ** 1.2 * strength)
    for cx in lines:
        d = segment_distance(x, y, (cx - 0.09, -0.3), (cx + 0.09, 0.3)) - 0.04
        layer(px, (228, 74, 108), soft_edge(d) * 0.85)


# {
#   "責務": { "draw_shyblush": "顔を赤くする濃いめの赤みを描く" },
#   "処理": ["濃い赤みと4本の線を描く"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_shyblush(px, x, y):
    # 照れは、赤みを濃くして斜線を 4 本にする
    draw_blush(px, x, y, 0.95, (-0.48, -0.16, 0.16, 0.48))


# {
#   "責務": { "drop_distance": "しずく形 (上がとがり下が丸い) の符号付き距離を返す" },
#   "処理": ["下の円と、上の頂点へ細くなる部分を合わせる"],
#   "引数": { "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)", "radius": "丸い部分の半径", "bottom": "円の中心の高さ" },
#   "戻り値": { "distance": "内側が負の配列" }
# }
def drop_distance(x, y, radius, bottom):
    import numpy as np
    # 上に行くほど細くなる涙形。下は半径 radius の円
    t = np.clip((y - bottom) / (0.95 - bottom), 0, 1)
    width = radius * (1 - t ** 1.3)
    upper = np.where(y <= 0.95, np.abs(x) - width, 1.0)
    return np.where(y < bottom, np.hypot(x, y - bottom) - radius, upper)


# {
#   "責務": { "draw_tear": "頬を流れる涙の筋と下の粒を描く" },
#   "処理": ["細い筋を塗る", "下に縁付きの粒を塗る", "光を入れる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_tear(px, x, y):
    import numpy as np
    # 流れた跡を先に描き、その上に粒と照りを重ねる
    stream = segment_distance(x, y, (0, -0.5), (0, 0.95)) - 0.36
    layer(px, (110, 188, 245), soft_edge(stream, 0.3) * 0.85)
    # 絵は縦長なので、粒の縦の座標を伸ばして丸くする
    drop = drop_distance(x, (y + 0.62) * 3.0, 0.82, -0.2)
    layer(px, (70, 148, 228), soft_edge(drop, 0.12))
    layer(px, (182, 228, 255), soft_edge(drop + 0.2, 0.12))
    layer(px, (255, 255, 255), soft_edge(np.hypot(x + 0.28, (y + 0.67) * 3.0) - 0.22, 0.12))


# {
#   "責務": { "draw_sweat": "汗 (涙の粒) のしずくを描く" },
#   "処理": ["縁を塗る", "中を塗る", "光を入れる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_sweat(px, x, y):
    d = drop_distance(x, y, 0.7, -0.25)
    # 縁の色、中の色、照りの順に重ねる
    layer(px, (70, 140, 215), soft_edge(d, 0.08))
    layer(px, (175, 224, 255), soft_edge(d + 0.14, 0.08))
    layer(px, (255, 255, 255), soft_edge(segment_distance(x, y, (-0.36, -0.3), (-0.28, -0.05)) - 0.1, 0.08))


# {
#   "責務": { "draw_anger": "怒りマーク (4つの曲がった線) を描く" },
#   "処理": ["四隅の円弧の距離を求める", "白い縁と赤を重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_anger(px, x, y):
    import numpy as np
    ax, ay = np.abs(x), np.abs(y)
    # 4 回対称の弧で、怒りの印を作る
    arc = np.abs(np.hypot(ax - 0.85, ay - 0.85) - 0.62)
    d = np.where((ax < 0.88) & (ay < 0.88), arc, 1.0)
    layer(px, (255, 255, 255), soft_edge(d - 0.22, 0.08))
    layer(px, (232, 52, 80), soft_edge(d - 0.13, 0.08))


# {
#   "責務": { "draw_zzz": "大きさの違う Z を3つ描く" },
#   "処理": ["Z の3本の線の距離を求める", "白い縁と紫を重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_zzz(px, x, y):
    import numpy as np
    d = np.full(x.shape, 9.0)
    # 大きさの違う Z を 3 つ。各文字は 3 本の線分
    for cx, cy, s in ((-0.55, -0.5, 0.2), (-0.05, 0.0, 0.27), (0.52, 0.55, 0.33)):
        points = [(cx - s, cy + s), (cx + s, cy + s), (cx - s, cy - s), (cx + s, cy - s)]
        for a, b in zip(points, points[1:]):
            d = np.minimum(d, segment_distance(x, y, a, b))
    layer(px, (255, 255, 255), soft_edge(d - 0.14))
    layer(px, (132, 108, 214), soft_edge(d - 0.07))


# {
#   "責務": { "sparkle_distance": "4方向に尖った光の形の距離を返す" },
#   "処理": ["星芒形の式を評価する"],
#   "引数": { "x": "横位置の配列", "y": "縦位置の配列", "size": "半分の大きさ" },
#   "戻り値": { "distance": "内側が負の配列" }
# }
def sparkle_distance(x, y, size):
    import numpy as np
    # 指数を 1 未満にすると、辺がくぼんだきらめきの形になる
    return ((np.abs(x / size) ** 0.55 + np.abs(y / size) ** 0.55) - 1) * size * 0.4


# {
#   "責務": { "draw_star": "顔の横に散る金色のきらめきを描く" },
#   "処理": ["大小の光を縁付きで重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_star(px, x, y):
    # 大小 2 つの星を描く
    for cx, cy, size in ((-0.2, -0.1, 0.8), (0.6, 0.6, 0.4)):
        d = sparkle_distance(x - cx, y - cy, size)
        layer(px, (238, 150, 40), soft_edge(d - 0.07))
        layer(px, (255, 232, 100), soft_edge(d))


# {
#   "責務": { "draw_glint": "瞳に足す大きめの白い光を描く" },
#   "処理": ["右上の丸い光", "左下の小さい丸", "下側の明るい弧"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_glint(px, x, y):
    import numpy as np
    layer(px, (255, 255, 255), soft_edge(np.hypot(x - 0.3, y - 0.38) - 0.36))
    layer(px, (255, 255, 255), soft_edge(np.hypot(x + 0.45, y + 0.3) - 0.17))
    # 下側の弧の照り
    arc = np.maximum(np.abs(np.hypot(x, y) - 0.72) - 0.08, y + 0.45)
    layer(px, (225, 250, 255), soft_edge(arc) * 0.9)


# {
#   "責務": { "draw_eyestar": "瞳の中の星の光を描く" },
#   "処理": ["大きい光と小さい丸を重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_eyestar(px, x, y):
    # 瞳に重ねる、大きいきらめきと照り
    import numpy as np
    d = sparkle_distance(x, y, 0.98)
    layer(px, (255, 196, 60), soft_edge(d - 0.08))
    layer(px, (255, 255, 235), soft_edge(d))
    layer(px, (255, 255, 255), soft_edge(np.hypot(x - 0.52, y - 0.52) - 0.16))


# {
#   "責務": { "draw_shade": "瞳の色を沈ませる暗い楕円を描く" },
#   "処理": ["上ほど濃い楕円を塗る"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_shade(px, x, y):
    import numpy as np
    inside = soft_edge(np.hypot(x, y) - 0.8, 0.4)
    # 上ほど濃くする
    layer(px, (48, 36, 72), inside * np.clip(0.55 + 0.35 * y, 0, 1))


# {
#   "責務": { "draw_gloom": "額にかかる青紫の縦線 (どんより) を描く" },
#   "処理": ["長さの違う線を上ほど濃く描く"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_gloom(px, x, y):
    import numpy as np
    # 縦線ごとに長さを変え、下へ行くほど薄くする
    for cx, bottom in ((-0.75, -0.2), (-0.45, -0.8), (-0.15, -0.4), (0.15, -0.9), (0.45, -0.35), (0.75, -0.6)):
        d = segment_distance(x, y, (cx, bottom), (cx, 0.95)) - 0.035
        layer(px, (92, 90, 168), soft_edge(d) * np.clip((y - bottom) * 0.9, 0, 0.85))


# {
#   "責務": { "draw_flower": "のんびりした雰囲気の小花を描く" },
#   "処理": ["5枚の花びらを縁付きで描く", "中心を塗る"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_flower(px, x, y):
    import numpy as np
    # 5 枚の花びらの円を合わせた形
    angles = [2 * math.pi * i / 5 + math.pi / 2 for i in range(5)]
    d = np.minimum.reduce([np.hypot(x - 0.5 * math.cos(a), y - 0.5 * math.sin(a)) - 0.34 for a in angles])
    layer(px, (236, 120, 160), soft_edge(d - 0.08))
    layer(px, (255, 200, 222), soft_edge(d))
    layer(px, (255, 214, 80), soft_edge(np.hypot(x, y) - 0.26))


# {
#   "責務": { "draw_ray": "上から差す希望の光 (淡い後光と白金の輝き) を描く" },
#   "処理": ["淡い円を塗る", "大きい光を縁付きで重ねる"],
#   "引数": { "px": "RGBA の配列", "x": "横位置 (-1..1)", "y": "上向き位置 (-1..1)" },
#   "戻り値": []
# }
def draw_ray(px, x, y):
    # 中心が明るい光の上に、きらめきの形を重ねる
    import numpy as np
    layer(px, (255, 244, 170), np.clip(1 - np.hypot(x, y), 0, 1) * 0.9)
    d = sparkle_distance(x, y, 0.98)
    layer(px, (246, 186, 60), soft_edge(d - 0.06))
    layer(px, (255, 253, 225), soft_edge(d))


PAINTERS = {"ray": draw_ray, "blush": draw_blush, "shyblush": draw_shyblush, "tear": draw_tear, "sweat": draw_sweat,
            "anger": draw_anger, "zzz": draw_zzz, "star": draw_star, "glint": draw_glint,
            "eyestar": draw_eyestar, "shade": draw_shade, "gloom": draw_gloom, "flower": draw_flower}


# ===== 材質と貼る位置 =====

# {
#   "責務": { "decal_material": "貼り物の絵を陰影なしで透過表示する材質を返す" },
#   "処理": ["同名があれば使う", "絵を描いて画像にする", "発光と透明を不透明度で混ぜる"],
#   "引数": { "kind": "PAINTERS のキー" },
#   "戻り値": { "material": "材質" }
# }
def decal_material(kind):
    import bpy
    import numpy as np
    import vr_maid as V
    name = "expr_" + kind
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    # 絵は 128 画素角。x, y は -1〜1 で、上が +y
    # 絵を配列に描く
    y, x = np.mgrid[1:-1:128j, -1:1:128j]
    px = np.zeros((128, 128, 4), np.float32)
    PAINTERS[kind](px, x, y)
    # 透明を扱える材質を作り、ノードを組み直す
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.surface_render_method = "BLENDED"
    nodes, link = material.node_tree.nodes, material.node_tree.links.new
    nodes.clear()
    tex, emit = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeEmission")
    clear, mix = nodes.new("ShaderNodeBsdfTransparent"), nodes.new("ShaderNodeMixShader")
    tex.image, tex.extension = V.new_img(name, px), "EXTEND"
    # 画像の透明度で、透明と発光を混ぜる (光の影響を受けない)
    for source, target in ((tex.outputs["Color"], emit.inputs["Color"]), (tex.outputs["Alpha"], mix.inputs[0]),
                           (clear.outputs[0], mix.inputs[1]), (emit.outputs[0], mix.inputs[2]),
                           (mix.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])):
        link(source, target)
    return material


# ---------------------------------------------------------------- 貼る位置
# {
#   "責務": { "mixed_coords": "表情キーを反映した頂点のワールド座標を返す (骨の姿勢は含まない)" },
#   "処理": ["基本形に各キーの差分を値の分だけ足す", "ワールド座標にする"],
#   "引数": { "ob": "メッシュ" },
#   "戻り値": { "coords": "座標の一覧" }
# }
def mixed_coords(ob):
    keys = ob.data.shape_keys
    coords = [v.co.copy() for v in ob.data.vertices]
    if keys:
        # 表情キーの値を反映した頂点位置を、自分で合成する
        base = keys.key_blocks[0].data
        coords = [p.co.copy() for p in base]
        for key in keys.key_blocks[1:]:
            if key.value:
                coords = [c + (k.co - b.co) * key.value for c, k, b in zip(coords, key.data, base)]
    return [ob.matrix_world @ c for c in coords]


# {
#   "責務": { "surface_tree": "メッシュ群の指定材質の面からレイ判定用の木を作る" },
#   "処理": ["表情込みの座標を集める", "材質の一致する面を足す"],
#   "引数": { "objects": "メッシュの一覧", "material": "材質名の一部。空なら全面" },
#   "戻り値": { "tree": "BVHTree" }
# }
def surface_tree(objects, material):
    from mathutils.bvhtree import BVHTree
    points, faces = [], []
    for ob in objects:
        start = len(points)
        points += mixed_coords(ob)
        # material を名前に含む面だけを当たり判定にする ("" なら全部)
        names = [m.name if m else "" for m in ob.data.materials] or [""]
        faces += [[start + i for i in p.vertices] for p in ob.data.polygons if material in names[p.material_index]]
    return BVHTree.FromPolygons(points, faces)


# {
#   "責務": { "eye_centers": "左右の瞳の中心を返す" },
#   "処理": ["瞳の材質の頂点を基本形で左右に分けて平均する"],
#   "引数": { "face": "顔のオブジェクト" },
#   "戻り値": { "eyes": "eye_l (キャラの左 = +X) と eye_r の座標" }
# }
def eye_centers(face):
    from mathutils import Vector
    me = face.data
    names = [m.name if m else "" for m in me.materials]
    iris = {i for p in me.polygons if "EyeIris" in names[p.material_index] for i in p.vertices}
    # 左右の目を x の符号で分け、瞳の頂点の平均を中心にする
    base = me.shape_keys.key_blocks[0].data
    centers = {}
    for name, side in (("eye_l", 1), ("eye_r", -1)):
        points = [face.matrix_world @ base[i].co for i in iris if base[i].co.x * side > 0]
        centers[name] = sum(points, Vector()) / len(points)
    return centers


# {
#   "責務": { "patch_points": "貼り物の格子点を顔の上か頭の手前に置いた座標を返す" },
#   "処理": ["格子の各点から正面方向にレイを当てる", "skin と eye は面に沿わせる", "front は一番手前の面の前に平らに置く"],
#   "引数": { "tree": "BVHTree", "center": "中心座標", "spec": "size と on を持つ設定", "count": "1辺の分割数" },
#   "戻り値": { "points": "下の行から順の座標" }
# }
def patch_points(tree, center, spec, count):
    from mathutils import Vector
    width, height = spec["size"]
    points = []
    for row in range(count + 1):
        for col in range(count + 1):
            x = center.x + (col / count - 0.5) * width
            z = center.z + (row / count - 0.5) * height
            # 前方 1m から -Y 向きに当てて、表面の奥行きを取る
            hit = tree.ray_cast(Vector((x, center.y + 1.0, z)), Vector((0, -1, 0)))[0]
            points.append(Vector((x, hit.y if hit else center.y, z)))
    if spec["on"] == "front":
        # "front" は髪などより手前の平面にそろえる (6mm 浮かせる)
        front = max(p.y for p in points) + 0.006
        return [Vector((p.x, front, p.z)) for p in points]
    # それ以外は表面に沿わせて 1.2mm だけ浮かせる
    return [p + Vector((0, 0.0012, 0)) for p in points]


# {
#   "責務": { "patch_mesh": "格子点から UV 付きのメッシュを作る" },
#   "処理": ["四角面を張る", "UV を 0-1 に割り当てる"],
#   "引数": { "name": "名前", "points": "座標", "count": "1辺の分割数" },
#   "戻り値": { "mesh": "メッシュ" }
# }
def patch_mesh(name, points, count):
    import bpy
    row = count + 1
    # 格子の点を四角面でつないでメッシュにする
    quads = [(r * row + c, r * row + c + 1, (r + 1) * row + c + 1, (r + 1) * row + c)
             for r in range(count) for c in range(count)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], quads)
    # 格子の位置をそのまま UV にする
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        r, c = divmod(loop.vertex_index, row)
        # 正面から見て絵が裏返らないように、横は +X 側を左にする
        uv.data[loop.index].uv = (1 - c / count, r / count)
    return mesh


# ===== 貼り物の付け外し =====

# {
#   "責務": { "add_decal": "貼り物を1つ作って頭の骨に付ける" },
#   "処理": ["置く位置を求める", "メッシュと材質を作る", "顔と同じコレクションに入れて追従させる"],
#   "引数": { "arm": "Armature", "face": "顔", "name": "設定の extras のキー", "trees": "on の値からレイ判定の木への辞書" },
#   "戻り値": []
# }
def add_decal(arm, face, name, trees):
    import bpy
    import head_swap
    from mathutils import Vector
    spec = CFG["extras"][name]
    # 目の位置からのずれで、貼る中心を決める
    center = eye_centers(face)[spec["anchor"]] + Vector((spec["offset"][0], 0, spec["offset"][1]))
    count = 10
    points = patch_points(trees[spec["on"]], center, spec, count)
    # 判定はワールド座標、メッシュはアーマチュアのローカル座標で作る
    inverse = arm.matrix_world.inverted()
    mesh = patch_mesh("expr_" + name, [inverse @ p for p in points], count)
    mesh.materials.append(decal_material(spec["image"]))
    ob = bpy.data.objects.new("expr_" + name, mesh)
    ob[DECAL] = True
    for c in face.users_collection:
        c.objects.link(ob)
    # 頭の骨に追従させる
    ob.vertex_groups.new(name=head_swap.CFG["head_bone"]).add(range(len(mesh.vertices)), 1.0, "REPLACE")
    head_swap.attach(ob, arm)
    ob.visible_shadow = False


# {
#   "責務": { "add_extras": "表情の貼り物をまとめて付ける" },
#   "処理": ["肌・目・頭全体のレイ判定の木を作る", "貼り物を順に作る"],
#   "引数": { "arm": "Armature", "face": "顔", "names": "extras のキーの一覧" },
#   "戻り値": []
# }
def add_extras(arm, face, names):
    import bpy
    import head_swap
    if not names:
        return
    # 直前に変えた表情を反映してから、表面を調べる
    bpy.context.view_layer.update()
    bones = head_swap.head_bones(arm)
    head = [o for o in bound_meshes(arm) if is_shown(o) and head_swap.is_head_part(o, bones)]
    # 貼る先ごとの当たり判定を用意する (肌、顔全体、髪を含む頭)
    trees = {"skin": surface_tree([face], "Face_00_SKIN"), "eye": surface_tree([face], ""),
             "front": surface_tree(head, "")}
    for name in names:
        add_decal(arm, face, name, trees)


# {
#   "責務": { "remove_extras": "この Armature の貼り物を消す" },
#   "処理": ["目印の付いたオブジェクトとメッシュを削除する"],
#   "引数": { "arm": "Armature" },
#   "戻り値": []
# }
def remove_extras(arm):
    import bpy
    # このアーマチュアに付けた貼り物だけを、メッシュごと消す
    for o in [o for o in bpy.data.objects if o.get(DECAL) and o.parent == arm]:
        mesh = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(mesh)


# ---------------------------------------------------------------- 付け外し
# {
#   "責務": { "apply": "今表示している頭に表情を付ける" },
#   "処理": ["顔を探す", "前の貼り物を消す", "表情キーとハイライトを合わせる", "貼り物を付ける"],
#   "引数": { "arm": "体の Armature", "key": "catalog() のキー" },
#   "戻り値": [],
#   "エラー": { "KeyError": "表情のキーが無い", "ValueError": "表情のある顔が無い" }
# }
def apply(arm, key):
    spec = CFG["expressions"][key]
    face = find_face(arm)
    # 前の表情の貼り物を消してから付ける
    remove_extras(arm)
    # 表示中の頭だけに、表情キーと瞳のハイライトを反映する
    for o in bound_meshes(arm):
        if is_shown(o):
            set_keys(o, spec["keys"])
            set_highlight(o, spec.get("highlight", True))
    add_extras(arm, face, spec.get("extras", []))
    arm[CURRENT] = key


# {
#   "責務": { "reset": "すべての頭を表情を付ける前の顔に戻す" },
#   "処理": ["貼り物を消す", "表情キーとハイライトを元に戻す"],
#   "引数": { "arm": "体の Armature" },
#   "戻り値": []
# }
def reset(arm):
    remove_extras(arm)
    # 隠れている頭も含めて戻す
    for o in bound_meshes(arm):
        if ORIGINAL in o:
            set_keys(o, None)
        set_highlight(o, True)
    arm[CURRENT] = "normal"


# ---------------------------------------------------------------- 一覧画像
# {
#   "責務": { "setup_scene": "撮影する体とカメラを用意する" },
#   "処理": ["体を読み込む", "指定の頭に付け替える", "正面カメラを顔に向ける"],
#   "引数": { "head": "head_swap の頭のキー。original は体のもとの頭" },
#   "戻り値": ["体の Armature"]
# }
def setup_scene(head):
    import bpy
    import head_swap
    import vr_maid as V
    bpy.ops.wm.read_factory_settings(use_empty=True)
    donor = V.import_vrm(BODY)
    arm = donor["Armature"]
    # 素体に付いてくる不要な球を消す
    for o in donor["_all"]:
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    if head != "original":
        head_swap.swap(arm, head)
    V.setup_render()
    bpy.context.scene.cycles.samples = 12
    cam, co = V.add_camera()
    # 頭の骨より少し上を、正面 (+Y) から平行投影で撮る
    z = head_swap.bone_world(arm, head_swap.CFG["head_bone"]).z
    co.location = (0, 4, z + 0.07)
    co.rotation_euler = (math.radians(90), 0, math.pi)
    cam.ortho_scale = 0.29
    bpy.context.scene.render.resolution_x = bpy.context.scene.render.resolution_y = TILE
    return arm


# {
#   "責務": { "montage": "撮った画像を番号と名前付きで並べる" },
#   "処理": ["背景を敷いて貼る", "番号と名前を書く", "保存する"],
#   "引数": { "folder": "画像のある場所", "out": "出力する画像", "items": "key=名前 の一覧" },
#   "戻り値": []
# }
def montage(folder, out, items):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(FONT, 34)
    # 必要な行数は切り上げで求める
    rows = (len(items) + COLUMNS - 1) // COLUMNS
    sheet = Image.new("RGB", (TILE * COLUMNS, TILE * rows), BACK)
    draw = ImageDraw.Draw(sheet)
    for i, item in enumerate(items):
        # items は "キー=表示名" の形
        key, name = item.split("=", 1)
        x, y = i % COLUMNS * TILE, i // COLUMNS * TILE
        image = Image.open(os.path.join(folder, key + ".png")).convert("RGBA")
        sheet.paste(image, (x, y), image)
        draw.text((x + 12, y + 10), f"{i + 1}. {name}", font=font, fill=(40, 30, 60),
                  stroke_width=3, stroke_fill=(255, 255, 255))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out)


# {
#   "責務": { "main": "表情の一覧画像を作る" },
#   "処理": ["引数を読む", "表情ごとに撮影する", "システムの python3 で並べる"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    import bpy
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    # 引数が無ければ既定の頭で、リポジトリの output に書き出す
    head = args[0] if args else "ichigo"
    out = args[1] if len(args) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output", "expressions", "catalog.png")
    # 見直し用: 環境変数があれば1枚ずつの画像を残し、指定の表情だけ撮る
    folder = os.environ.get("EXPR_TILES") or tempfile.mkdtemp()
    keys = os.environ.get("EXPR_KEYS", "").split() or list(catalog())
    arm = setup_scene(head)
    for key in keys:
        apply(arm, key)
        bpy.context.scene.render.filepath = os.path.join(folder, key + ".png")
        bpy.ops.render.render(write_still=True)
    items = [f"{key}={catalog()[key]}" for key in keys]
    # 一覧画像は PIL を使うので、Blender の外の python3 で組み立てる
    subprocess.run(["python3", os.path.abspath(__file__), "--montage", folder, out, *items], check=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--montage"]:
        # --montage 付きは、main から呼び出された合成用の実行
        montage(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        main()
