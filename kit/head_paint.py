"""頭の素体のテクスチャを塗り替える (髪色・瞳の色と模様・まつ毛と眉の色・頬の赤み)。

形は変えず、画像と材質の掛け色だけを差し替える。色は sRGB 0-255。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   head_style から paint_hair / paint_iris / paint_line / paint_blush が呼ばれる
# [1] 共通: 色と画像の差し替え
#   rgb01: 0-255 の色を 0-1 の配列にする
#   set_image: 材質の画像を差し替えて掛け色を白にする
#   tone_ramp: 明るさの分布を 暗・基本・明 の3色に割り当てる
# [2] 髪
#   paint_hair: 髪の材質を指定の配色にする
# [3] 瞳
#   heart_mask: ハート形の内側を返す
#   star_mask: 五芒星の内側を返す
#   sparkle_mask: 4方向に尖った光の内側を返す
#   paint_pattern: 左右それぞれの瞳の下側に模様を描く
#   paint_iris: 瞳を指定の色と模様にする
# [4] まつ毛・眉・頬
#   paint_line: まつ毛・目の線・眉を指定の色にする
#   cheek_uvs: 左右の頬の位置の UV を返す
#   paint_blush: 顔の肌の頬に赤みを足す
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import numpy as np
from mathutils import Vector

import vr_maid as V


# ===== 共通: 色と画像の差し替え =====

# {
#   "責務": { "rgb01": "0-255 の色を 0-1 の配列にする" },
#   "処理": ["255 で割る"],
#   "引数": { "color": "sRGB (0-255) の色" },
#   "戻り値": { "rgb": "0-1 の配列" }
# }
def rgb01(color):
    # 設定の 0-255 の色を 0〜1 にする
    return np.array(color, np.float32) / 255


# {
#   "責務": { "set_image": "材質の画像を差し替えて掛け色を白にする" },
#   "処理": ["画像ノードに新しい画像を入れる", "画像に掛ける乗算の色を白にする"],
#   "引数": { "material": "材質", "pixels": "新しい画素", "tag": "画像名の接尾辞" },
#   "戻り値": []
# }
def set_image(material, pixels, tag):
    # 画像を新しく作り、材質の全画像ノードを差し替える
    image = V.new_img(material.name[:40] + tag, pixels)
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            node.image = image
    # 最初の乗算ノードが素体の掛け色 (焼き込んだ色が二重に掛からないようにする)
    for node in material.node_tree.nodes:
        if node.type == "MIX" and node.blend_type == "MULTIPLY":
            color = next((i for i in node.inputs if i.type == "RGBA" and i.enabled and not i.is_linked), None)
            if color:
                color.default_value = (1, 1, 1, 1)
                return


# {
#   "責務": { "tone_ramp": "明るさの分布を 暗・基本・明 の3色に割り当てる" },
#   "処理": ["不透明部分の明るさの分位点を取る", "分位点の間を色で補間する"],
#   "引数": { "px": "画素配列", "colors": "暗・基本・明の色の一覧" },
#   "戻り値": { "rgb": "塗り直した色の配列" }
# }
def tone_ramp(px, colors):
    # 明度の分布の下端・中央・上端を、指定の 3 色に対応させる
    lum = V.luma(px)
    # 透明な画素は分布の計算に入れない
    solid = lum[px[..., 3] > 0.5]
    # 値が重なると補間できないので、わずかにずらす
    marks = np.percentile(solid, (4, 50, 99)) + np.array((0.0, 1e-4, 2e-4))
    channels = [np.interp(lum, marks, [rgb01(c)[i] for c in colors]) for i in range(3)]
    return np.stack(channels, axis=-1).astype(np.float32)


# ===== 髪 =====

# {
#   "責務": { "paint_hair": "髪の材質を指定の配色にする" },
#   "処理": ["明るさを3色に割り当てる", "毛先の色があれば下側へ混ぜる"],
#   "引数": { "material": "髪の材質", "hair": "colors (暗・基本・明) と任意の tip を持つ設定" },
#   "戻り値": []
# }
def paint_hair(material, hair):
    # 明暗の付き方は残して、色だけを置き換える
    px = V.get_px(V.tex_of(material))
    px[..., :3] = tone_ramp(px, hair["colors"])
    if "tip" in hair:
        # 画像の下側が毛先
        # 画像の 45% の位置から下へ、毛先の色を徐々に混ぜる
        t = np.clip((np.linspace(0, 1, px.shape[0]) - 0.45) / 0.45, 0, 1).astype(np.float32)
        t = (t * t * (3 - 2 * t))[:, None, None]
        px[..., :3] = px[..., :3] * (1 - t) + rgb01(hair["tip"]) * t
    set_image(material, px, "_hair")


# ===== 瞳 =====

# {
#   "責務": { "heart_mask": "ハート形の内側を返す" },
#   "処理": ["ハート曲線の式を評価する"],
#   "引数": { "x": "中心からの横の位置 (半径=1)", "y": "中心からの上向きの位置 (半径=1)" },
#   "戻り値": { "inside": "内側の真偽の配列" }
# }
def heart_mask(x, y):
    # ハート形の曲線の内側
    x, y = x * 1.2, y * 1.2 + 0.1
    return (x * x + y * y - 1) ** 3 - x * x * y ** 3 < 0


# {
#   "責務": { "star_mask": "五芒星の内側を返す" },
#   "処理": ["角度ごとの半径を直線の辺で求めて比べる"],
#   "引数": { "x": "中心からの横の位置 (半径=1)", "y": "中心からの上向きの位置 (半径=1)" },
#   "戻り値": { "inside": "内側の真偽の配列" }
# }
def star_mask(x, y):
    step = np.pi / 5
    # 角度を 1 つの尖り分に折りたたんで、5 角の星にする
    angle = np.abs((np.arctan2(x, y) + step) % (2 * step) - step)
    inner = 0.5
    edge = inner * np.sin(step) / (np.sin(angle) * (1 - inner * np.cos(step)) + np.cos(angle) * inner * np.sin(step))
    return np.hypot(x, y) < edge * 1.15


# {
#   "責務": { "sparkle_mask": "4方向に尖った光の内側を返す" },
#   "処理": ["星芒形の式を評価する"],
#   "引数": { "x": "中心からの横の位置 (半径=1)", "y": "中心からの上向きの位置 (半径=1)" },
#   "戻り値": { "inside": "内側の真偽の配列" }
# }
def sparkle_mask(x, y):
    # 指数が 1 未満だと、辺がくぼんだきらめき形になる
    return np.abs(x) ** 0.6 + np.abs(y) ** 0.6 < 1.15


MASKS = {"heart": heart_mask, "star": star_mask, "sparkle": sparkle_mask}


# {
#   "責務": { "paint_pattern": "左右それぞれの瞳の下側に模様を描く" },
#   "処理": ["瞳の範囲を左右の半分ごとに求める", "模様の内側を混ぜる"],
#   "引数": { "px": "瞳の画素配列 (書き換える)", "iris": "pattern と pattern_color を持つ設定" },
#   "戻り値": []
# }
def paint_pattern(px, iris):
    height, width = px.shape[:2]
    # 画像の左半分と右半分が、それぞれ片目
    for start in (0, width // 2):
        # 瞳の楕円は画像の上寄りにある (下の余白の描き込みは除く)
        ys, xs = np.nonzero(px[: int(height * 0.85), start:start + width // 2, 3] > 0.5)
        cx, cy = start + (xs.min() + xs.max()) / 2, ys.min() + (ys.max() - ys.min()) * 0.69
        radius = (xs.max() - xs.min()) * 0.25
        gy, gx = np.mgrid[0:height, 0:width]
        # 瞳の内側の不透明な画素にだけ、模様の色を 92% 混ぜる
        inside = MASKS[iris["pattern"]]((gx - cx) / radius, (cy - gy) / radius) & (px[..., 3] > 0.5)
        px[inside, :3] = px[inside, :3] * 0.08 + rgb01(iris["pattern_color"]) * 0.92


# {
#   "責務": { "paint_iris": "瞳を指定の色と模様にする" },
#   "処理": ["明るさを3色に割り当てる", "模様があれば描く"],
#   "引数": { "material": "瞳の材質", "iris": "colors と任意の pattern を持つ設定" },
#   "戻り値": []
# }
def paint_iris(material, iris):
    px = V.get_px(V.tex_of(material))
    # 瞳の色を置き換えてから、模様を描く
    px[..., :3] = tone_ramp(px, iris["colors"])
    if "pattern" in iris:
        paint_pattern(px, iris)
    set_image(material, px, "_iris")


# ===== まつ毛・眉・頬 =====

# {
#   "責務": { "paint_line": "まつ毛・目の線・眉を指定の色にする" },
#   "処理": ["素の濃淡を弱く残して色を塗る"],
#   "引数": { "material": "線の材質", "color": "色" },
#   "戻り値": []
# }
def paint_line(material, color):
    px = V.get_px(V.tex_of(material))
    # 元の明暗を少し残して、指定色で塗る
    shade = 0.75 + 0.45 * V.luma(px)[..., None]
    px[..., :3] = np.clip(rgb01(color) * shade, 0, 1)
    set_image(material, px, "_line_color")


# {
#   "責務": { "cheek_uvs": "左右の頬の位置の UV を返す" },
#   "処理": ["瞳の中心を左右ごとに求める", "その下の手前の肌の頂点を選ぶ", "UV を読む"],
#   "引数": { "face": "顔のメッシュ" },
#   "戻り値": { "uvs": "左右の UV の一覧" }
# }
def cheek_uvs(face):
    me = face.data
    # 顔の肌と瞳の材質番号を調べる
    index = lambda key: next(i for i, m in enumerate(me.materials) if key in m.name)
    skin, iris = index("Face_00_SKIN"), index("EyeIris")
    eyes = {v for p in me.polygons if p.material_index == iris for v in p.vertices}
    loops = [(me.vertices[v].co, loop) for p in me.polygons if p.material_index == skin
             for loop, v in zip(p.loop_indices, p.vertices)]
    uvs = []
    # 左右それぞれの目の位置から、頬の位置を決める
    for side in (1, -1):
        points = [me.vertices[i].co for i in eyes if me.vertices[i].co.x * side > 0]
        eye = sum(points, Vector()) / len(points)
        # 目より少し外側で 3cm 下を頬とする
        target = Vector((eye.x * 1.3, eye.z - 0.030))
        # 頬の位置に一番近く、手前にある頂点を選ぶ
        near = min(loops, key=lambda t: (Vector((t[0].x, t[0].z)) - target).length - t[0].y * 0.3)
        uvs.append(me.uv_layers.active.data[near[1]].uv.copy())
    return uvs


# {
#   "責務": { "paint_blush": "顔の肌の頬に赤みを足す" },
#   "処理": ["頬の UV を求める", "ぼかした楕円を混ぜる"],
#   "引数": { "face": "顔のメッシュ", "blush": "color と strength を持つ設定" },
#   "戻り値": []
# }
def paint_blush(face, blush):
    material = next(m for m in face.data.materials if "Face_00_SKIN" in m.name)
    px = V.get_px(V.tex_of(material))
    height, width = px.shape[:2]
    # 頬の UV を中心にした、楕円のぼかしで赤みを混ぜる
    gy, gx = np.mgrid[0:height, 0:width]
    for uv in cheek_uvs(face):
        # 横 0.052、縦 0.030 は UV 上の赤みの半径。画像は上下が逆
        d = ((gx / width - uv.x) / 0.052) ** 2 + ((gy / height - (1 - uv.y)) / 0.030) ** 2
        weight = (np.exp(-d * d * 0.7 - d * 0.5) * blush["strength"]).astype(np.float32)[..., None]
        px[..., :3] = px[..., :3] * (1 - weight) + rgb01(blush["color"]) * weight
    image = V.new_img(material.name[:40] + "_blush", px)
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            node.image = image
