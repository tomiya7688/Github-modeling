# 書き出す写しの材質を、1枚の画像と2つの材質 (不透明・透過) にまとめる。
#
# ===== このファイルの地図 =====
# build: 全体の流れ (使っている範囲を切り出す → 詰める → UV を書き換える → 材質を付け替える)
#   base_color: トゥーン材質の元の色を取り出す
#   cut: 材質が使っている画像の範囲を切り出して色を付ける
#   pack: 切り出した四角を1枚に並べる
import colorsys

import bpy
import numpy as np

# 書き換えた後の UV の名前
UV_NAME = "UVMap"


# ===== 元の色を取り出す =====
# {
#   "責務": {"_source": "入力につながる元のソケットを返す"},
#   "処理": ["リンクの出力側を返す"],
#   "引数": {"socket": "入力"},
#   "戻り値": {"out": "出力ソケットか None"}
# }
def _source(socket):
    return socket.links[0].from_socket if socket.links else None


# {
#   "責務": {"_first": "ノードをさかのぼって最初の画像か色を探す"},
#   "処理": ["自分が画像か色ならそれを返す", "違えば入力を順にたどる"],
#   "引数": {"socket": "出力ソケット"},
#   "戻り値": {"found": "(画像か None, 線形の色) か None"}
# }
def _first(socket):
    node = socket.node
    if node.type == "TEX_IMAGE" and node.image:
        return node.image, (1.0, 1.0, 1.0)
    if node.type == "RGB":
        return None, tuple(socket.default_value)[:3]
    for i in node.inputs:
        found = _source(i) and _first(_source(i))
        if found:
            return found
    return None


# {
#   "責務": {"base_color": "材質の元の色を取り出す"},
#   "処理": ["影の混ぜ合わせの明るい側を取る", "トゥーンでなければ Principled の色を取る"],
#   "引数": {"mat": "材質"},
#   "戻り値": {"found": "(画像か None, 線形の色)"}
# }
def base_color(mat):
    nodes = mat.node_tree.nodes if mat.use_nodes else []
    for n in nodes:
        if n.type != "MIX" or n.data_type != "RGBA" or n.blend_type != "MIX":
            continue
        # 影の混ぜ合わせは「A = 元の色 × 影の色」「B = 元の色」の形になっている
        a, b = _source(n.inputs[6]), _source(n.inputs[7])
        if not a or not b or a.node.type != "MIX" or a.node.blend_type != "MULTIPLY" or _source(a.node.inputs[6]) != b:
            continue
        # 色を掛けてある画像は、掛ける色も取る
        if b.node.type == "MIX" and b.node.blend_type == "MULTIPLY" and _source(b.node.inputs[6]):
            inner = _first(_source(b.node.inputs[6]))
            if inner and inner[0]:
                return inner[0], tuple(b.node.inputs[7].default_value)[:3]
        # 模様を計算で描く材質は、地の色になる
        found = _first(b)
        if found:
            return found
    # 自分で読み込んだメッシュなどの、普通の材質
    for n in nodes:
        if n.type == "BSDF_PRINCIPLED":
            src = _source(n.inputs["Base Color"])
            return (src and _first(src)) or (None, tuple(n.inputs["Base Color"].default_value)[:3])
    return None, tuple(mat.diffuse_color)[:3]


# ===== 色を付ける =====
# {
#   "責務": {"_recolor": "画面で付けた色相・彩度・明るさを反映する"},
#   "処理": ["du_hsv ノードがあれば、同じ計算を色の種類ごとに行う"],
#   "引数": {"mat": "材質", "rgb": "(N, 3) の線形の色"},
#   "戻り値": {"rgb": "変えた色"}
# }
def _recolor(mat, rgb):
    node = mat.node_tree.nodes.get("du_hsv") if mat.use_nodes else None
    if not node:
        return rgb
    hue = node.inputs["Hue"].default_value - 0.5
    sat, val = node.inputs["Saturation"].default_value, node.inputs["Value"].default_value
    colors, inverse = np.unique(np.round(rgb, 3), axis=0, return_inverse=True)
    out = []
    for c in colors:
        h, s, v = colorsys.rgb_to_hsv(*c)
        out.append(colorsys.hsv_to_rgb((h + hue) % 1.0, min(max(s * sat, 0.0), 1.0), v * val))
    return np.array(out)[inverse.ravel()]


# {
#   "責務": {"_to_srgb": "線形の色を画像の色にする"}, "処理": ["sRGB の式"],
#   "引数": {"c": "線形の値"}, "戻り値": {"c": "sRGB の値"}
# }
def _to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


# ===== 切り出す =====
# {
#   "責務": {"cut": "1つの材質の分の四角い画像を作る"},
#   "処理": ["単色は小さな四角", "画像は使っている範囲を繰り返しも含めて切り出し、色を掛ける"],
#   "引数": {"mat": "材質", "box": "使っている UV の範囲 (u0, v0, u1, v1)", "cfg": "設定", "scale": "縮める割合", "cache": "画像の画素の控え"},
#   "戻り値": {"piece": "(高さ, 幅, 4) の配列 (余白込み)"}
# }
def cut(mat, box, cfg, scale, cache):
    image, color = base_color(mat)
    pad = cfg["余白"]
    if image is None:
        side = cfg["単色の大きさ"] + pad * 2
        rgb = _to_srgb(_recolor(mat, np.array([color])))[0]
        return np.tile(np.append(rgb, 1.0), (side, side, 1))
    w, h = image.size
    if image.name not in cache:
        px = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(px)
        cache[image.name] = px.reshape(h, w, 4)
    u0, v0, u1, v1 = box
    limit = cfg["模様の最大の大きさ"]
    pw = max(int(round(min((u1 - u0) * w, limit) * scale)), 2)
    ph = max(int(round(min((v1 - v0) * h, limit) * scale)), 2)
    # 余白の分も元の画像から取る。範囲の外は繰り返しになる
    u = u0 + (np.arange(-pad, pw + pad) + 0.5) / pw * (u1 - u0)
    v = v0 + (np.arange(-pad, ph + pad) + 0.5) / ph * (v1 - v0)
    xs = np.floor(u * w).astype(int) % w
    ys = np.floor(v * h).astype(int) % h
    piece = cache[image.name][np.ix_(ys, xs)].copy()
    # 色を掛ける必要がある時だけ、線形の色に直して計算する
    if any(abs(t - 1.0) > 1e-4 for t in color) or (mat.use_nodes and mat.node_tree.nodes.get("du_hsv")):
        c = piece[:, :, :3].reshape(-1, 3)
        linear = np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))
        piece[:, :, :3] = _to_srgb(_recolor(mat, linear * np.array(color))).reshape(piece.shape[0], piece.shape[1], 3)
    return piece


# ===== 並べる =====
# {
#   "責務": {"pack": "四角を1枚に並べる"},
#   "処理": ["高い順に左から右へ置き、入らなければ次の段へ"],
#   "引数": {"sizes": "(幅, 高さ) の一覧", "side": "画像の1辺"},
#   "戻り値": {"spots": "左下の位置の一覧。入らなければ None"}
# }
def pack(sizes, side):
    spots = [None] * len(sizes)
    x = y = row = 0
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][1]):
        w, h = sizes[i]
        if x + w > side:
            x, y, row = 0, y + row, 0
        if w > side or y + h > side:
            return None
        spots[i] = (x, y)
        x, row = x + w, max(row, h)
    return spots


# ===== 全体の流れ =====
# {
#   "責務": {"build": "写しの材質を1枚の画像と2つの材質にまとめる"},
#   "処理": ["材質ごとの UV の範囲を調べる", "切り出して並ぶまで縮める", "UV と材質番号を書き換える", "画像と材質を作る"],
#   "引数": {"copies": "写したオブジェクトの一覧", "cfg": "設定", "path": "画像の保存先"},
#   "戻り値": {"made": "作った材質と画像の一覧、面が使う材質の数"}
# }
def build(copies, cfg, path):
    # 各メッシュの描画に使う UV と、面ごとの材質を読む
    reads, boxes = [], {}
    for ob in copies:
        me = ob.data
        layer = next((u for u in me.uv_layers if u.active_render), None)
        uv = np.zeros(len(me.loops) * 2, dtype=np.float32)
        if layer:
            layer.uv.foreach_get("vector", uv)
        uv = uv.reshape(-1, 2)
        faces = {}
        for p in me.polygons:
            mat = me.materials[p.material_index]
            faces.setdefault(mat, []).append((p.index, p.loop_start, p.loop_total))
        for mat, rows in faces.items():
            used = uv[np.concatenate([np.arange(s, s + n) for _, s, n in rows])]
            lo, hi = used.min(axis=0), used.max(axis=0)
            old = boxes.get(mat)
            if old is not None:
                lo, hi = np.minimum(lo, old[0]), np.maximum(hi, old[1])
            boxes[mat] = (lo, hi)
        reads.append((ob, uv, faces))
    mats = list(boxes)
    # 範囲の幅が 0 だと割れないので、少し広げる
    rects = [(boxes[m][0][0], boxes[m][0][1],
              max(boxes[m][1][0], boxes[m][0][0] + 1e-3), max(boxes[m][1][1], boxes[m][0][1] + 1e-3))
             for m in mats]
    side, scale, cache = cfg["画像の大きさ"], 1.0, {}
    while True:
        pieces = [cut(m, r, cfg, scale, cache) for m, r in zip(mats, rects)]
        spots = pack([(p.shape[1], p.shape[0]) for p in pieces], side)
        if spots:
            break
        scale *= 0.9
    sheet = np.zeros((side, side, 4), dtype=np.float32)
    for piece, (x, y) in zip(pieces, spots):
        sheet[y:y + piece.shape[0], x:x + piece.shape[1]] = piece
    image = bpy.data.images.new("atlas", side, side, alpha=True)
    image.pixels.foreach_set(sheet.ravel())
    image.filepath_raw, image.file_format = path, "PNG"
    image.save()
    # 半透明を含む材質は、行き先で透過の設定が要るので分ける
    clear = [p[:, :, 3].min() < cfg["透過とみなす不透明度"] for p in pieces]
    made = [_material("atlas_opaque", image, False), _material("atlas_alpha", image, True)]
    pad = cfg["余白"]
    for ob, uv, faces in reads:
        me = ob.data
        new = uv.copy()
        index = np.zeros(len(me.polygons), dtype=np.int32)
        for mat, rows in faces.items():
            i = mats.index(mat)
            u0, v0, u1, v1 = rects[i]
            h, w = pieces[i].shape[:2]
            x, y = spots[i]
            loops = np.concatenate([np.arange(s, s + n) for _, s, n in rows])
            new[loops, 0] = (x + pad + (uv[loops, 0] - u0) / (u1 - u0) * (w - pad * 2)) / side
            new[loops, 1] = (y + pad + (uv[loops, 1] - v0) / (v1 - v0) * (h - pad * 2)) / side
            index[[f for f, _, _ in rows]] = int(clear[i])
        # UV は1つだけにする。名前がそろっていないと、結合した時に画像の位置がずれる
        while me.uv_layers:
            me.uv_layers.remove(me.uv_layers[0])
        me.uv_layers.new(name=UV_NAME).uv.foreach_set("vector", new.ravel())
        # そのメッシュで使う材質だけを持たせる
        used = sorted(set(index.tolist()))
        me.materials.clear()
        for k in used:
            me.materials.append(made[k])
        me.polygons.foreach_set("material_index", np.array([used.index(k) for k in index], dtype=np.int32))
        me.update()
    return made, [image], len({int(c) for c in clear})


# {
#   "責務": {"_material": "画像をつないだ材質を作る"},
#   "処理": ["Principled BSDF に色と (透過なら) 不透明度をつなぐ"],
#   "引数": {"name": "材質名", "image": "画像", "alpha": "透過か"},
#   "戻り値": {"mat": "材質"}
# }
def _material(name, image, alpha):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 1.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    return mat
