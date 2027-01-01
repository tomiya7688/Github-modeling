# ===== このファイルの地図 =====
# 猫耳メイドを作る本体。画像・材質・形の部品・撮影は他のキャラからも V.◯◯ で使う。
# 全体の順番は build:
#   load_bases -> reshape_base_clothes -> shape_legs -> maid_textures -> apply_body_face_materials
#   -> build_head_hair -> enlarge_eyes, shape_brows, set_expression, enlarge_bust
#   -> dress_body (下着と服) -> finish_face -> pose -> props
#
# ファイル内の並び (上から):
#   色と画像 / 服・脚・靴・顔・目・髪の絵の塗り替え
#   トゥーン材質 (toon と toon_◯◯)
#   顔の輪郭・横髪・あごの線・口・まつ毛・輪郭線
#   形の部品 (mesh_obj, frill, tube, heart, bow)
#   別の土台の部品の移植・下着
#   元の服の加工・テクスチャ・目や眉の調整・build
#   脚と胸の形・後ろ髪・ツインテールと猫耳
#   メイド服の部品 (dress_◯◯。dress がまとめて呼ぶ)
#   ポーズ・小物・撮影
#
# CC0 の VRoid 素体から猫耳メイドのキャラクターを作る Blender 用コード。
# 素体の読み込み、テクスチャ加工、トゥーン材質、顔と体の造形、服の部品、ポーズ、撮影を担当する。
"""CC0 VRoid 素体を改造して猫耳メイドの女の子を作る。
素体: bases/Victoria_Rubin.vrm (顔・体・服) + bases/HairSample_Female.vrm (ツインテール・猫耳)
      + bases/Sendagaya_Shino.vrm (後ろの長い髪)
実行: blender -b --factory-startup --python-exit-code 1 --python vr_maid.py -- [--quick]
"""
# ===== 読み込みの準備と定数 =====
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, math, os, sys, shutil, tempfile, random
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

# 出力先は環境変数 MAID_OUT があればそこにする
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("MAID_OUT") or os.path.join(ROOT, "output", "vr_maid")
# 目の形: a=つり目寄り (従来) / b=丸いたれ目 / c=b に大きい瞳と光
EYE = os.environ.get("MAID_EYE", "a")
# 素顔モード: "1" = Victoria_Rubin / "4" = Sendagaya_Shino の顔を形を変えずに使う (変えるのは色だけ)。空なら従来の改造顔
# 顔の指定 (MAID_FACE)。"1" と "4" は指定の素体の顔をそのまま使う
RAW = os.environ.get("MAID_FACE", "")
RAW_OWNER = {"1": "Victoria_Rubin", "4": "Sendagaya_Shino"}.get(RAW)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
# --quick で軽い描画にする。乱数は固定する
QUICK = "--quick" in ARGS
random.seed(7)

# 光の向き、靴下の上端の高さ
LIGHT = Vector((0.55, 0.62, 0.55)).normalized()
SOCK_Z = 0.712

# ===== 色・読み込み・画像 =====

# {
#   "責務": {"lin": "sRGB の色を線形の色に変換する"},
#   "処理": ["各成分を 255 で割って逆ガンマを掛ける"],
#   "引数": {"c": "sRGB (0-255) の色"},
#   "戻り値": {"rgb": "線形の色"}
# }
def lin(c):
    """sRGB (0-255) -> linear"""
    r = []
    # sRGB の逆ガンマで線形に直す
    for v in c:
        v /= 255
        r.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return tuple(r)


# ---------------------------------------------------------------- 読み込み
# {
#   "責務": {"import_vrm": "bases の VRM を読み込む"},
#   "処理": ["一時フォルダに .glb として複製して読み込む", "新しいオブジェクトを名前で引けるようにする"],
#   "引数": {"name": "土台のファイル名 (拡張子なし)"},
#   "戻り値": {"r": "名前 → オブジェクトの辞書。_all は全部"}
# }
def import_vrm(name):
    # 拡張子を .glb に変えた一時コピーを作って読み込む
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".glb")
    shutil.copy(os.path.join(ROOT, "bases", name + ".vrm"), p)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=p)
    shutil.rmtree(d, ignore_errors=True)
    # 今回増えたオブジェクトを、名前 (番号を除く) で引けるようにする
    new = [o for o in bpy.data.objects if o not in before]
    r = {o.name.split(".")[0]: o for o in new}
    r["_all"] = new
    return r


# {
#   "責務": {"tex_of": "材質の画像を返す"},
#   "処理": ["最初の画像テクスチャノードを探す"],
#   "引数": {"mat": "材質"},
#   "戻り値": {"image": "画像。無ければ None"}
# }
def tex_of(mat):
    # 最初に見つかった画像ノードの画像を返す
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            return n.image
    return None


# {
#   "責務": {"get_px": "画像の画素を配列で取り出す"},
#   "処理": ["画素を読んで見た目の上下の順にする"],
#   "引数": {"img": "画像"},
#   "戻り値": {"a": "(高さ, 幅, 4) の配列"}
# }
def get_px(img):
    # Blender の画素は下の行からなので、上下を反転して返す
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)[::-1].copy()


# {
#   "責務": {"new_img": "配列から画像を作る"},
#   "処理": ["画像を作って画素を書き込み、ファイルに埋め込む"],
#   "引数": {"name": "画像名", "a": "画素配列"},
#   "戻り値": {"img": "作った画像"}
# }
def new_img(name, a):
    # 上下を戻して書き込み、ファイルに埋め込む
    h, w = a.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(np.clip(a, 0, 1)[::-1], np.float32).ravel())
    img.pack()
    return img


# ---------------------------------------------------------------- 色加工
# {
#   "責務": {"luma": "画素の明るさを返す"},
#   "処理": ["RGB の重み付き和を取る"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"lum": "明るさの配列"}
# }
def luma(a):
    return a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11


# {
#   "責務": {"ramp": "値を色の階調に置き換える"},
#   "処理": ["区切り点の間を色ごとに線形補間する"],
#   "引数": {"t": "値の配列", "stops": "(位置, sRGB 色) の一覧"},
#   "戻り値": {"out": "色の配列"}
# }
def ramp(t, stops):
    xs = [s[0] for s in stops]
    # 各色成分を階調の点の間で補間する
    out = np.empty(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, xs, [s[1][c] / 255 for s in stops])
    return out


# {
#   "責務": {"hue_sat": "画素の色相と彩度を求める"},
#   "処理": ["最大値と最小値の差から計算する"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"h": "色相 (度)", "s": "彩度"}
# }
def hue_sat(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    # 最大と最小の差から、色相 (度) と彩度を求める
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    dd = np.where(d == 0, 1, d)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60
    return h, d / np.where(mx == 0, 1, mx)


# {
#   "責務": {"blend": "マスクの強さで色を混ぜる"},
#   "処理": ["a の RGB を直接書き換える"],
#   "引数": {"a": "画素配列", "mask": "混ぜる強さ (0..1)", "rgb": "混ぜる色"},
#   "戻り値": []
# }
def blend(a, mask, rgb):
    # マスクの値を混ぜる割合にする
    m = mask[..., None]
    a[..., :3] = a[..., :3] * (1 - m) + rgb * m


# ===== 服の絵の塗り替え =====
# {
#   "責務": {"paint_chest_ornaments": "胸元の金の飾り・紐・アスコットを塗り替える"},
#   "処理": ["金色を水色にする", "アスコットを白にする"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "xx": "各画素の横座標 (基準解像度)", "yy": "各画素の縦座標 (基準解像度)", "hue": "各画素の色相", "sat": "各画素の彩度", "lum": "各画素の明るさ", "top": "上半身の範囲のマスク"},
#   "戻り値": {"gold": "アスコット以外の金の飾りのマスク"}
# }
def paint_chest_ornaments(a, xx, yy, hue, sat, lum, top):
    # 金の飾りと紐 -> 水色
    # 上半身の、金色の色相を持つ画素を選んで水色にする
    gold = top & (hue > 18) & (hue < 55) & (sat > 0.42)
    blend(a, gold.astype(np.float32), ramp(lum, [(0.3, (110, 170, 205)), (0.8, (185, 232, 244)), (1, (240,
            252, 255))]))
    # 胸元のアスコットは範囲と彩度で選んで、別の色にする
    asc = top & (xx > 930) & (xx < 1118) & (yy > 585) & (yy < 915) & (sat > 0.13)
    blend(a, asc.astype(np.float32), ramp(lum, [(0.4, (222, 208, 232)), (0.75, (250, 244, 250)), (1, (255,
            255, 255))]))
    # アスコットに含まれる分は金の扱いから外す
    gold &= ~asc
    return gold


# {
#   "責務": {"paint_underbust": "胸下の生成り色を水色にする"},
#   "処理": ["生成り色の範囲を選んで塗る"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "xx": "各画素の横座標 (基準解像度)", "yy": "各画素の縦座標 (基準解像度)", "hue": "各画素の色相", "sat": "各画素の彩度", "lum": "各画素の明るさ", "top": "上半身の範囲のマスク", "gold": "金の飾りのマスク"},
#   "戻り値": []
# }
def paint_underbust(a, xx, yy, hue, sat, lum, top, gold):
    # 胸下の生成り色 -> 水色
    cream = top & (yy > 930) & (xx > 530) & (xx < 1520) & (hue > 15) & (hue < 50) & (sat > 0.08) & ~gold
    blend(a, cream.astype(np.float32), ramp(lum, [(0.65, (150, 200, 226)), (0.92, (196, 232, 244))]))

# ===== 胸下と袖口 =====

# {
#   "責務": {"paint_cuffs": "袖口の桃色レースを水色にする"},
#   "処理": ["袖口の彩度のある画素を塗る"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "xx": "各画素の横座標 (基準解像度)", "yy": "各画素の縦座標 (基準解像度)", "sat": "各画素の彩度", "lum": "各画素の明るさ", "top": "上半身の範囲のマスク"},
#   "戻り値": []
# }
def paint_cuffs(a, xx, yy, sat, lum, top):
    # 袖口の桃色レース -> 水色
    cuff = top & ((xx < 535) | (xx > 1515)) & (yy > 780)
    pink = cuff & (sat > 0.10)
    blend(a, pink.astype(np.float32), ramp(lum, [(0.5, (140, 195, 225)), (0.85, (198, 234, 246)), (1, (255,
            255, 255))]))


# ===== 身頃の白 =====
# {
#   "責務": {"paint_bodice_white": "身頃の下側と白い部分を明るくする"},
#   "処理": ["身頃の下側を白の階調にする", "白は紫の影を弱める"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "xx": "各画素の横座標 (基準解像度)", "yy": "各画素の縦座標 (基準解像度)", "sat": "各画素の彩度", "lum": "各画素の明るさ", "top": "上半身の範囲のマスク"},
#   "戻り値": []
# }
def paint_bodice_white(a, xx, yy, sat, lum, top):
    # 下側は薄い藤色がかった白にする
    low = top & (xx > 535) & (xx < 1515) & (yy > 880)
    blend(a, low.astype(np.float32), ramp(lum, [(0.6, (232, 224, 242)), (0.95, (255, 253, 255))]))
    # 上半身の白は少し明るくして紫の影を弱める
    wh = top & (sat < 0.12)
    a[..., :3][wh] = a[..., :3][wh] * 0.7 + 0.3 * np.array([1.0, 0.985, 0.99], np.float32)


# ===== スカート =====
# {
#   "責務": {"paint_skirt": "スカートを桃色のひだと白線にする"},
#   "処理": ["ひだの陰影と階調を作る", "白線を引いて裾より上に塗る"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "xx": "各画素の横座標 (基準解像度)", "yy": "各画素の縦座標 (基準解像度)", "sk": "スカートの範囲のマスク", "edge": "裾の波の境界の縦座標"},
#   "戻り値": []
# }
def paint_skirt(a, xx, yy, sk, edge):
    # スカート: 上側を桃色に塗り替え (ひだの陰影と白線つき)
    # 横位置から、ひだの陰影を波で作る
    u = xx / 2048
    pleat = 0.5 + 0.5 * np.sin(u * 2 * math.pi * 22 + np.sin(u * 2 * math.pi * 5) * 1.2)
    # 上から下への桃色の階調にひだの影を掛ける
    grad = ramp(yy, [(1068, (214, 104, 150)), (1180, (244, 132, 174)), (1500, (255, 158, 194)),
                     (1750, (255, 188, 212))])
    shade = (1 - 0.3 * np.clip((0.45 - pleat) * 3, 0, 1) * np.clip((yy - 1100) / 300, 0, 1))[..., None]
    col = grad * shade + (1 - shade) * np.array([0.55, 0.3, 0.55], np.float32)
    # 裾の近くに白い線を2本入れる
    stripe = (np.abs(yy - 1668) < 11) | (np.abs(yy - 1704) < 4)
    col[stripe] = (1.0, 0.97, 0.98)
    # 波線より上を塗り、不透明にする
    body = sk & (yy < edge)
    a[..., :3][body] = col[body]
    a[..., 3][body] = np.where(yy[body] < 1900, 1.0, a[..., 3][body])


# ===== 裾のフリル =====
# {
#   "責務": {"paint_hem_frill": "裾の下を白フリルにする"},
#   "処理": ["明るさで白の階調にする", "金飾りを白くし下端は透明にする", "境目に線を引く"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)", "yy": "各画素の縦座標 (基準解像度)", "hue": "各画素の色相", "sat": "各画素の彩度", "lum": "各画素の明るさ", "sk": "スカートの範囲のマスク", "edge": "裾の波の境界の縦座標"},
#   "戻り値": []
# }
def paint_hem_frill(a, yy, hue, sat, lum, sk, edge):
    # 裾の下は白フリル
    # 波線より下を、明るさに応じた白にする
    fr = sk & (yy >= edge)
    g = np.clip((lum - 0.6) / 0.4, 0, 1)
    fcol = ramp(g, [(0, (214, 196, 226)), (0.6, (244, 236, 248)), (1, (255, 254, 255))])
    a[..., :3][fr] = fcol[fr]
    # 金飾りは白くし、いちばん下の部分は透明にする
    deco = fr & (hue > 18) & (hue < 55) & (sat > 0.3)  # 裾の金飾り
    a[..., :3][deco] = (0.97, 0.94, 0.98)
    a[..., 3][deco & (yy > 1850)] = 0.0
    # 境目に桃色の線を引く
    line = sk & (yy >= edge) & (yy < edge + 9)
    a[..., :3][line] = (0.86, 0.62, 0.76)


# ===== 服全体の塗り替え =====
# {
#   "責務": {"paint_onepiece": "服のテクスチャをメイド服の配色に塗り替える"},
#   "処理": ["色相と明るさを求める", "上半身の飾りと白を塗る", "スカートと裾を塗る"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_onepiece(a):
    a = a.copy()
    # 絵の幅 2048 を基準にした座標を作る
    h, w = a.shape[:2]
    s = w / 2048
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 以降の塗り分けは塗り替え前の色で判定する
    hue, sat = hue_sat(a)
    lum = luma(a)
    # 上半身を先に塗り、次にスカートと裾を塗る
    top = yy < 1068                                      # 上半身の範囲
    gold = paint_chest_ornaments(a, xx, yy, hue, sat, lum, top)
    paint_underbust(a, xx, yy, hue, sat, lum, top, gold)
    paint_cuffs(a, xx, yy, sat, lum, top)
    paint_bodice_white(a, xx, yy, sat, lum, top)
    sk = ~top
    edge = 1745 + 14 * np.abs(np.sin(xx / 2048 * math.pi * 30))  # 裾の波
    paint_skirt(a, xx, yy, sk, edge)
    paint_hem_frill(a, yy, hue, sat, lum, sk, edge)
    return a


# ===== 脚・靴の絵 =====
# {
#   "責務": {"paint_body_tex": "脚の金色の飾りを白にする"},
#   "処理": ["脚の範囲の金色を白に混ぜる"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_body_tex(a):
    a = a.copy()
    h, w = a.shape[:2]
    s = w / 2048
    yy, xx = np.mgrid[0:h, 0:w] / s
    hue, sat = hue_sat(a)
    legs = ((xx < 500) | (xx > 1548)) & (yy > 1300)
    gold = legs & (sat > 0.1) & (yy > 1290) & (yy < 1420) & (hue > 20) & (hue < 65)
    blend(a, gold.astype(np.float32), np.array([0.985, 0.96, 0.975], np.float32))
    return a


# ===== 靴 =====
# {
#   "責務": {"paint_shoes": "靴の金色を水色にする"},
#   "処理": ["金色の画素を水色の階調にする"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_shoes(a):
    a = a.copy()
    hue, sat = hue_sat(a)
    gold = (hue > 18) & (hue < 55) & (sat > 0.3)
    blend(a, gold.astype(np.float32), ramp(luma(a), [(0.3, (110, 170, 205)), (0.8, (185, 232, 244)), (1, (240,
            252, 255))]))
    return a


# ===== 顔の絵 =====
# {
#   "責務": {"paint_face": "目のまわりの影を肌色で埋めて頬紅を描き直す"},
#   "処理": ["目のくぼみを肌色にして周囲の色を拡散する", "縁の暗さを持ち上げる", "淡い頬紅を描く"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_face(a):
    """目のくぼみの描き込みと目の下の赤茶色を周囲の肌色で埋め、頬紅は下に淡く描き直す"""
    a = a.copy()
    # 絵の幅 1024 を基準にした座標
    h, w = a.shape[:2]
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 左右の目の下側の楕円を、塗り直す範囲にする
    mask = np.zeros((h, w), bool)
    for cx in (355, 669):
        mask |= (((xx - cx) / 118.0) ** 2 + ((yy - 585) / 92.0) ** 2 < 1) & (yy > 548)
    # 頬の肌色の中央値で埋める
    skin = np.median(a[int(690 * s):int(720 * s), int(480 * s):int(545 * s), :3].reshape(-1, 3), axis=0)
    rgb = a[..., :3].copy()
    rgb[mask] = skin
    for _ in range(1500):  # 周囲の色を内側へ拡散
        avg = (np.roll(rgb, 1, 0) + np.roll(rgb, -1, 0) + np.roll(rgb, 1, 1) + np.roll(rgb, -1, 1)) / 4
        rgb[mask] = avg[mask]
    # 縁に残る暗さは肌色を下限にして持ち上げる
    near = np.zeros((h, w), np.float32)
    for cx in (355, 669):
        r = np.sqrt(((xx - cx) / 150.0) ** 2 + ((yy - 600) / 110.0) ** 2)
        near = np.maximum(near, np.clip((1.15 - r) / 0.35, 0, 1) * np.clip((yy - 545) / 25, 0, 1))
    rgb = rgb + (np.maximum(rgb, skin) - rgb) * near[..., None]
    # 左右の下の位置に頬紅を重ねる
    for cx in (325, 699):
        r = ((xx - cx) / 62.0) ** 2 + ((yy - 668) / 26.0) ** 2
        k = (np.clip(1 - r, 0, 1) ** 1.5 * 0.55)[..., None]
        rgb = rgb * (1 - k) + np.array([1.0, 0.70, 0.73], np.float32) * k
    a[..., :3] = rgb
    return a


# ===== 目の線 =====
# {
#   "責務": {"paint_eyeline": "目の線の下まぶた側の帯を消す"},
#   "処理": ["下側の透明度を 0 にする"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_eyeline(a):
    """下まぶた側の帯を消す (目の下の影に見えるため)"""
    a = a.copy()
    h = a.shape[0]
    a[int(h * 119 / 256):, :, 3] = 0
    return a


# ===== 瞳 =====
# {
#   "責務": {"paint_iris": "瞳を水色にして桃色のハートを描く"},
#   "処理": ["明るさで水色の階調にする", "下側にハートを描く", "EYE が c なら白い光を足す"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_iris(a):
    a = a.copy()
    h, w = a.shape[:2]
    # 明るさを水色の濃淡に置き換える
    lum = luma(a)
    c = ramp(lum, [(0.12, (20, 40, 110)), (0.3, (30, 80, 170)), (0.5, (38, 150, 214)),
                   (0.68, (80, 205, 238)), (0.85, (180, 244, 250))])
    a[..., :3] = c
    s = w / 1024
    yy, xx = np.mgrid[0:h, 0:w] / s
    # 左右の瞳それぞれに描く
    for cx in (256, 768):
        # 下側に桃色のハート
        x = (xx - cx) / 30.0
        y = -(yy - 312) / 30.0
        heart = ((x * x + y * y - 1) ** 3 - x * x * y ** 3) < 0
        heart &= a[..., 3] > 0.5
        a[..., :3][heart] = (1.0, 0.55, 0.78)
        # EYE が "c" のときは光の点を3つ足す
        if EYE == "c":
            for hx, hy, rx, ry in ((cx - 34, 222, 30, 36), (cx + 34, 286, 12, 12), (cx + 20, 305, 6, 6)):
                dot = ((xx - hx) / rx) ** 2 + ((yy - hy) / ry) ** 2 < 1
                a[..., :3][dot & (a[..., 3] > 0.5)] = (1.0, 1.0, 1.0)
    return a


# ===== 髪の色 =====
# {
#   "責務": {"paint_hair": "髪を根元から毛先へ色が変わる藤色にする"},
#   "処理": ["明るさを正規化する", "根元・中間・毛先の階調を高さで混ぜる"],
#   "引数": {"a": "画像の画素配列 (行, 列, RGBA)"},
#   "戻り値": {"a": "塗り直した画素配列"}
# }
def paint_hair(a):
    a = a.copy()
    h, w = a.shape[:2]
    lum = luma(a)
    # 明るさの幅を 0..1 に広げる
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 99.5)
    t = np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1)
    v = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    # 根元・中間・毛先の3つの配色を作る
    root = ramp(t, [(0, (180, 134, 216)), (0.35, (214, 168, 238)), (0.7, (238, 204, 250)),
                    (1, (254, 240, 255))])
    mid = ramp(t, [(0, (192, 146, 224)), (0.35, (224, 182, 244)), (0.7, (244, 214, 252)),
                   (1, (255, 246, 255))])
    tip = ramp(t, [(0, (158, 156, 228)), (0.35, (188, 188, 244)), (0.7, (218, 218, 252)),
                   (1, (244, 245, 255))])
    # 縦の位置で3色をつなぐ
    k1 = np.clip((v - 0.15) / 0.3, 0, 1)[..., None]
    k2 = np.clip((v - 0.6) / 0.35, 0, 1)[..., None]
    a[..., :3] = (root * (1 - k1) + mid * k1) * (1 - k2) + tip * k2
    return a


# ===== 材質ノードの部品 =====
# ---------------------------------------------------------------- マテリアル
# {
#   "責務": {"node_math": "数式ノードを追加する"},
#   "処理": ["演算を設定し、数値は直接入れ出力は接続する"],
#   "引数": {"nt": "ノードツリー", "op": "演算の種類", "a": "1つ目の入力", "b": "2つ目の入力", "clamp": "0..1 に切るかどうか"},
#   "戻り値": {"output": "作ったノードの出力"}
# }
def node_math(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate([a, b]):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]

# 数値は直接入れ、出力ソケットはつなぐ

# {
#   "責務": {"node_mix": "色の混合ノードを追加する"},
#   "処理": ["数値と色は直接入れ出力は接続する"],
#   "引数": {"nt": "ノードツリー", "f": "混ぜる割合", "a": "色A", "b": "色B", "kind": "混合方法"},
#   "戻り値": {"output": "作ったノードの出力"}
# }
def node_mix(nt, f, a, b, kind="MIX"):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = kind
    # 入力の番号は 0=割合、6=色A、7=色B
    for idx, v in ((0, f), (6, a), (7, b)):
        if isinstance(v, (int, float)):
            n.inputs[idx].default_value = v
        elif isinstance(v, tuple):
            n.inputs[idx].default_value = (*v, 1)
        else:
            nt.links.new(v, n.inputs[idx])
    return n.outputs[2]


# {
#   "責務": {"node_smooth": "値を範囲内で滑らかに 0..1 にするノードを追加する"},
#   "処理": ["SMOOTHSTEP の Map Range を作る"],
#   "引数": {"nt": "ノードツリー", "v": "入力の出力ソケット", "lo": "下限", "hi": "上限"},
#   "戻り値": {"output": "作ったノードの出力"}
# }
def node_smooth(nt, v, lo, hi):
    n = nt.nodes.new("ShaderNodeMapRange")
    n.interpolation_type = "SMOOTHSTEP"
    n.inputs["From Min"].default_value = lo
    n.inputs["From Max"].default_value = hi
    nt.links.new(v, n.inputs["Value"])
    return n.outputs["Result"]


# ===== 材質の各段 =====
# {
#   "責務": {"node_rest_z": "rest_z 属性を読むノードを追加する"},
#   "処理": ["Attribute ノードを作る"],
#   "引数": {"nt": "材質のノードツリー"},
#   "戻り値": {"output": "作ったノードの出力"}
# }
def node_rest_z(nt):
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "rest_z"
    return at.outputs["Fac"]


# {
#   "責務": {"toon_base": "影を付ける前の元の色を作る"},
#   "処理": ["画像があれば画像 (必要なら色を掛ける)、無ければ単色にする"],
#   "引数": {"nt": "ノードツリー", "img": "画像", "color": "線形の単色", "tint": "画像に掛ける色"},
#   "戻り値": {"tex": "画像ノード。単色なら None", "base": "色の出力"}
# }
def toon_base(nt, img, color, tint):
    # 画像があれば画像を元の色にして、指定の色を掛ける
    if img:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        base = tex.outputs["Color"]
        if tint != (1, 1, 1):
            base = node_mix(nt, 1.0, base, tint, "MULTIPLY")
        return tex, base
    # 画像が無ければ単色
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = (*color, 1)
    return None, rgb.outputs[0]


# {
#   "責務": {"toon_shade": "光の向きで明部と影を分ける"},
#   "処理": ["法線と光の内積を滑らかに切る", "ao があれば遮蔽も反映する", "影色と元の色を混ぜる"],
#   "引数": {"nt": "ノードツリー", "geo": "Geometry ノード", "base": "元の色", "shadow": "影の乗算色", "ao": "環境遮蔽の距離 (0 で無し)", "lit_range": "影から明部へ移る内積の範囲"},
#   "戻り値": {"lit": "明部の割合", "col": "影を付けた色"}
# }
def toon_shade(nt, geo, base, shadow, ao, lit_range):
    # 面の向きと光の向きの内積で明部と影を分ける
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    dot.inputs[1].default_value = LIGHT
    lit = node_smooth(nt, dot.outputs["Value"], *lit_range)
    # 距離の指定があれば、くぼみの暗さ (AO) も影にする
    if ao:
        an = nt.nodes.new("ShaderNodeAmbientOcclusion")
        an.inputs["Distance"].default_value = ao
        an.samples = 8
        lit = node_math(nt, "MINIMUM", lit, node_smooth(nt, an.outputs["AO"], 0.3, 0.75))
    return lit, node_mix(nt, lit, node_mix(nt, 1.0, base, shadow, "MULTIPLY"), base)


# ===== 靴下の塗り分け =====
# {
#   "責務": {"toon_sock": "脚の下側を靴下の色にする"},
#   "処理": ["rest_z が sock より下を白くする", "口ゴムの帯を重ねる"],
#   "引数": {"nt": "ノードツリー", "col": "ここまでの色", "lit": "明部の割合", "sock": "靴下の上端の高さ"},
#   "戻り値": {"col": "色の出力"}
# }
def toon_sock(nt, col, lit, sock):
    # 脚の素の高さ (rest_z) より下を靴下にする。UV に依らないので縁がまっすぐになる
    z = node_rest_z(nt)
    # 靴下の白と影色を作って、下側だけ差し替える
    white_ = lin((255, 251, 253))
    sc_ = node_mix(nt, lit, node_mix(nt, 1.0, white_, lin((212, 196, 232)), "MULTIPLY"), white_)
    col = node_mix(nt, node_math(nt, "LESS_THAN", z, sock), col, sc_)
    # 口ゴムの細い帯
    band = node_math(nt, "MULTIPLY", node_math(nt, "LESS_THAN", z, sock),
                     node_math(nt, "GREATER_THAN", z, sock - 0.011))
    return node_mix(nt, band, col, node_mix(nt, lit, lin((182, 160, 212)), lin((232, 214, 244))))


# ===== 天使の輪 =====
# {
#   "責務": {"toon_hair_halo": "髪に天使の輪の光を重ねる"},
#   "処理": ["方位で波打つ一定の高さの帯を作って混ぜる"],
#   "引数": {"nt": "ノードツリー", "geo": "Geometry ノード", "sep": "座標を分けるノード", "col": "ここまでの色", "hair_z": "輪の高さ"},
#   "戻り値": {"col": "色の出力"}
# }
def toon_hair_halo(nt, geo, sep, col, hair_z):
    # 天使の輪: 頭部の一定の高さに細い毛束状の光
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    # 周の角度で高さを波打たせて、毛束のように見せる
    ang = node_math(nt, "ARCTAN2", sep.outputs["X"], sep.outputs["Y"])
    wave = node_math(nt, "ADD",
                     node_math(nt, "MULTIPLY", node_math(nt, "SINE", node_math(nt, "MULTIPLY", ang, 30)),
                               0.004),
                     node_math(nt, "MULTIPLY", node_math(nt, "SINE", node_math(nt, "MULTIPLY", ang, 13)),
                               0.005))
    # 指定の高さに近いほど明るくする
    d = node_math(nt, "ABSOLUTE",
                  node_math(nt, "SUBTRACT", node_math(nt, "ADD", sep.outputs["Z"], wave), hair_z))
    band = node_math(nt, "SUBTRACT", 1.0, node_smooth(nt, d, 0.002, 0.014), True)
    return node_mix(nt, node_math(nt, "MULTIPLY", band, 0.4), col, (1.0, 0.93, 1.0))


# ===== 縁の光 =====
# {
#   "責務": {"toon_rim": "縁の光を重ねる"},
#   "処理": ["見る角度が浅いほど明るい色を混ぜる"],
#   "引数": {"nt": "ノードツリー", "col": "ここまでの色", "rim": "光の強さ"},
#   "戻り値": {"col": "色の出力"}
# }
def toon_rim(nt, col, rim):
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    edge = node_smooth(nt, lw.outputs["Facing"], 0.55, 0.95)
    return node_mix(nt, node_math(nt, "MULTIPLY", edge, rim), col, (1.0, 0.9, 1.0))


# ===== 光沢 =====
# {
#   "責務": {"toon_gloss": "光沢を重ねる"},
#   "処理": ["光と正面の中間の向きの面を白くする"],
#   "引数": {"nt": "ノードツリー", "geo": "Geometry ノード", "col": "ここまでの色", "gloss": "光沢の強さ"},
#   "戻り値": {"col": "色の出力"}
# }
def toon_gloss(nt, geo, col, gloss):
    # 光と正面の中間の向きを向く面を光らせる
    h = (LIGHT + Vector((0, 1, 0))).normalized()
    d2 = nt.nodes.new("ShaderNodeVectorMath")
    d2.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], d2.inputs[0])
    d2.inputs[1].default_value = h
    spot = node_smooth(nt, d2.outputs["Value"], 0.93, 0.97)
    return node_mix(nt, node_math(nt, "MULTIPLY", spot, gloss), col, (1.0, 1.0, 1.0))


# ===== あご下の影 =====
# {
#   "責務": {"toon_chin_shadow": "あご下の影を付ける"},
#   "処理": ["rest_z があご先より少し下の範囲を暗くする"],
#   "引数": {"nt": "ノードツリー", "col": "ここまでの色", "neck": "あご先の高さ"},
#   "戻り値": {"col": "色の出力"}
# }
def toon_chin_shadow(nt, col, neck):
    # あご下の影: 顔と首の境目を出す
    f = node_smooth(nt, node_rest_z(nt), neck - 0.034, neck - 0.012)
    return node_mix(nt, f, col, node_mix(nt, 1.0, col, lin((236, 188, 190)), "MULTIPLY"))


# ===== 材質の出力 =====
# {
#   "責務": {"toon_output": "透明の扱いを決めて材質の出力を作る"},
#   "処理": ["画像の透明度を使う", "輪郭線と cull は裏表で描き分ける", "透明と発光を混ぜて出力する"],
#   "引数": {"nt": "ノードツリー", "geo": "Geometry ノード", "tex": "画像ノード", "col": "最終の色", "alpha": "透明の扱い", "outline": "輪郭線用かどうか", "cull": "裏面を描かないかどうか"},
#   "戻り値": []
# }
def toon_output(nt, geo, tex, col, alpha, outline, cull):
    # 発光と透明を透明度で混ぜて出力する
    # 色は発光で出し、透明度で透明と混ぜる
    N, L = nt.nodes.new, nt.links.new
    em = N("ShaderNodeEmission")
    L(col, em.inputs["Color"])
    tr = N("ShaderNodeBsdfTransparent")
    ms = N("ShaderNodeMixShader")
    a = None
    if tex and alpha:
        a = tex.outputs["Alpha"]
        if alpha == "CLIP":
            a = node_math(nt, "GREATER_THAN", a, 0.5)
    if outline:
        # 輪郭線は裏面を消し、カメラから見た時だけ描く
        front = node_math(nt, "SUBTRACT", 1.0, geo.outputs["Backfacing"])
        lp = N("ShaderNodeLightPath")
        front = node_math(nt, "MULTIPLY", front, lp.outputs["Is Camera Ray"])
        a = front if a is None else node_math(nt, "MULTIPLY", a, front)
    if cull:
        front = node_math(nt, "SUBTRACT", 1.0, geo.outputs["Backfacing"])
        a = front if a is None else node_math(nt, "MULTIPLY", a, front)
    if a is None:
        ms.inputs[0].default_value = 1.0
    else:
        L(a, ms.inputs[0])
    L(tr.outputs[0], ms.inputs[1])
    L(em.outputs[0], ms.inputs[2])
    o = N("ShaderNodeOutputMaterial")
    L(ms.outputs[0], o.inputs["Surface"])


# ===== トゥーン材質の組み立て =====
# {
#   "責務": {"toon": "発光ノードで組むトゥーン材質を作る"},
#   "処理": ["元の色を用意する", "輪郭線は暗くし、それ以外は影と各効果を重ねる", "出力を作る"],
#   "引数": {"name": "材質名", "img": "画像 (None なら color)", "color": "線形の単色", "tint": "画像に掛ける色", "alpha": "透明の扱い。CLIP は 0.5 で切る", "shadow": "影の乗算色", "ao": "環境遮蔽の距離 (0 で無し)", "rim": "縁の光の強さ", "hair_z": "天使の輪の高さ (None で無し)", "outline": "輪郭線用かどうか", "gloss": "光沢の強さ", "cull": "裏面を描かないかどうか", "lit_range": "影から明部へ移る内積の範囲", "sock": "靴下の上端の高さ (None で無し)", "neck": "あご先の高さ。下に影を付ける"},
#   "戻り値": {"m": "材質"}
# }
def toon(name, img=None, color=None, tint=(1, 1, 1), alpha="CLIP", shadow=(0.70, 0.56, 0.74),
         ao=0.0, rim=0.0, hair_z=None, outline=False, gloss=0.0, cull=False,
         lit_range=(0.0, 0.45), sock=None, neck=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    # 元の色を作る
    tex, base = toon_base(nt, img, color, tint)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    # 輪郭線は元の色を暗くするだけ。本体は影を付けて効果を順に重ねる
    if outline:
        col = node_mix(nt, 1.0, base, (0.22, 0.11, 0.22), "MULTIPLY")
    else:
        lit, col = toon_shade(nt, geo, base, shadow, ao, lit_range)
        if sock is not None:
            col = toon_sock(nt, col, lit, sock)
        if hair_z is not None:
            col = toon_hair_halo(nt, geo, sep, col, hair_z)
        if rim:
            col = toon_rim(nt, col, rim)
        if gloss:
            col = toon_gloss(nt, geo, col, gloss)
    # あご下の影と、靴下部分の輪郭線の色
    if neck is not None and not outline:
        col = toon_chin_shadow(nt, col, neck)
    if outline and sock is not None:
        col = node_mix(nt, node_math(nt, "LESS_THAN", node_rest_z(nt), sock), col, lin((132, 104, 148)))
    # 透明の扱いを決めて出力する
    toon_output(nt, geo, tex, col, alpha, outline, cull)
    return m


# ===== 顔の輪郭を測る =====
# {
#   "責務": {"chin_z": "あご先の高さを返す"},
#   "処理": ["顔の肌の中央付近の頂点の最小の高さを取る"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": {"z": "高さ"}
# }
def chin_z(face):
    """顔の肌のいちばん下 (あご先) の高さ。"""
    idx = {i for i, m in enumerate(face.data.materials) if "Face_00" in m.name or "Face_00_SKIN" in m.name}
    return min(face.data.vertices[v].co.z for p in face.data.polygons if p.material_index in idx
               for v in p.vertices if abs(face.data.vertices[v].co.x) < 0.012)


# {
#   "責務": {"jaw_half_width": "指定の高さでの顔の半幅を測る"},
#   "処理": ["肌の辺と高さの交点の最大の左右位置を取る"],
#   "引数": {"base": "基本形の頂点座標", "edges": "肌の辺", "z": "高さ"},
#   "戻り値": {"best": "半幅"}
# }
def jaw_half_width(base, edges, z):
    best = 0.012
    # 高さ z の水平面と交わる辺の中で、いちばん外側の x を取る
    for a, b in edges:
        p, q = base[a], base[b]
        if (p.z - z) * (q.z - z) <= 0 and p.z != q.z:
            u = (z - p.z) / (q.z - p.z)
            best = max(best, abs(p.x + (q.x - p.x) * u))
    return best


# ===== 輪郭の幅を直す =====
# {
#   "責務": {"reshape_jaw_outline": "顔の輪郭の幅を目標の曲線に合わせる"},
#   "処理": ["今の半幅を測る", "目標の曲線をならして作る", "全シェイプキーの左右位置を変える"],
#   "引数": {"keys": "シェイプキー", "base": "基本形の頂点座標", "edges": "肌の辺", "z0": "あご先の高さ"},
#   "戻り値": []
# }
def reshape_jaw_outline(keys, base, edges, z0):
    # 今の輪郭の半幅は、肌の辺を高さで切った交点から測る (頂点を区切って測ると段ができる)
    zs = np.arange(0.0, 0.1011, 0.002)
    now = [jaw_half_width(base, edges, z0 + max(z, 0.001)) for z in zs]
    # (あご先からの高さ, 半幅)。折れ目はこの点の並び
    # 角で折らない。あご先は丸く幅を持たせ、頬の下がふくらんだまま口の高さへ曲がっていく
    want_z = [-0.004, 0.0, 0.003, 0.008, 0.016, 0.026, 0.038, 0.052, 0.070, 0.092, 0.101]
    want_w = [0.005, 0.009, 0.017, 0.029, 0.048, 0.064, 0.078, 0.090, 0.101,
              float(np.interp(0.092, zs, now)), float(now[-1])]
    # 目標の折れ線を 1mm 刻みにして、ならす
    fine = np.arange(-0.012, 0.112, 0.001)
    k_ = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2)            # ならし用のガウス核
    curve = np.convolve(np.pad(np.interp(fine, want_z, want_w), 6, mode="edge"), k_ / k_.sum(), mode="valid")
    # あごの範囲の頂点を、目標の幅との比だけ横へ動かす
    for i in range(len(base)):
        co = base[i]
        h = co.z - z0
        if not -0.004 < h < 0.092:
            continue
        w = float(np.interp(h, zs, now))
        t = min(max((abs(co.x) / w - 0.22) / 0.70, 0.0), 1.0)   # 中央は動かさない
        t = t * t * (3 - 2 * t)
        ratio = float(np.interp(h, fine, curve)) / w
        dx = co.x * (ratio - 1) * t
        # 表情キーすべてに同じ移動を足す
        for k in keys:
            k.data[i].co.x += dx


# ===== 頬をならす =====
# {
#   "責務": {"smooth_cheeks": "頬からあごの面をならす"},
#   "処理": ["Taubin 法で対象の頂点を平滑化する", "移動量を全シェイプキーに足す"],
#   "引数": {"keys": "シェイプキー", "base": "基本形の頂点座標", "edges": "肌の辺", "skin": "肌の頂点番号", "z0": "あご先の高さ"},
#   "戻り値": []
# }
def smooth_cheeks(keys, base, edges, skin, z0):
    # 頬からあごの面をならす (段や凹みを消す)。全シェイプキーに同じ移動量を足す
    # 頂点の隣り合いを調べる
    nb = {i: set() for i in skin}
    for a, b in edges:
        nb[a].add(b)
        nb[b].add(a)
    # 正面中央を除いた、頬からあごの頂点を対象にする
    region = [i for i in skin if -0.004 < base[i].z - z0 < 0.085 and abs(base[i].x) > 0.022 and nb[i]]
    before = {i: keys[0].data[i].co.copy() for i in skin}
    cur = {i: c.copy() for i, c in before.items()}
    # 縮ませる回と戻す回を交互に繰り返す
    for it in range(24):
        f = 0.55 if it % 2 == 0 else -0.57      # Taubin: 縮ませずにならす
        new = {i: cur[i] + (sum((cur[j] for j in nb[i]), Vector()) / len(nb[i]) - cur[i]) * f for i in region}
        cur.update(new)
    # ならした分の移動量を、全表情キーに足す
    for i in region:
        d = cur[i] - before[i]
        for k in keys:
            k.data[i].co += d


# ===== 顔の輪郭の整形 =====
# {
#   "責務": {"shape_jaw": "顔の輪郭を丸い形に整える"},
#   "処理": ["肌の頂点と辺を集める", "輪郭の幅を合わせる", "頬をならして頂点へ反映する"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": []
# }
def shape_jaw(face):
    """顔の輪郭を片側 2 回折れにする: こめかみ→(口の高さで折れ)→あご先へ直線→あご先。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    base = [k.co.copy() for k in keys[0].data]
    # 肌の面の頂点と辺を集める
    skin = {v for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    z0 = chin_z(face)
    edges = [(a, b) for p in me.polygons if "Face_00_SKIN" in me.materials[p.material_index].name
             for a, b in p.edge_keys]
    # 幅を合わせてから、面をならす
    reshape_jaw_outline(keys, base, edges, z0)
    smooth_cheeks(keys, base, edges, skin, z0)
    # 基本の形をメッシュの頂点にも反映する
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


# ===== 横髪を開く =====
# {
#   "責務": {"open_side_hair": "目より下の横髪を外へ逃がす"},
#   "処理": ["前側の横髪を下ほど外へ動かす"],
#   "引数": {"hair": "髪のメッシュ", "face": "顔のメッシュ"},
#   "戻り値": []
# }
def open_side_hair(hair, face):
    """目より下の横髪を外へ逃がし、頬の丸みが隠れないようにする。"""
    z0 = chin_z(face)
    for v in hair.data.vertices:
        co = v.co
        # 顔の前側にある、目より下の横髪の頂点だけを動かす
        if co.y <= 0.0 or not 0.035 < abs(co.x) < 0.13 or co.z > z0 + 0.085:
            continue
        t = min((z0 + 0.085 - co.z) / 0.045, 1.0)
        co.x += math.copysign(0.022 * t * t * (3 - 2 * t), co.x)


# ===== あごの輪郭線 =====
# {
#   "責務": {"add_jawline": "あごと頬の輪郭線を別オブジェクトで作る"},
#   "処理": ["顔を複製して下側の肌だけ残す", "法線方向へ押し出して面を裏返す", "輪郭線の材質を付ける"],
#   "引数": {"face": "顔のメッシュ", "thickness": "線の太さ", "arm": "未使用"},
#   "戻り値": {"ob": "輪郭線のオブジェクト"}
# }
def add_jawline(face, thickness, arm=None):
    """口より下のあごと頬の輪郭線。顔の複製から下側の肌だけ残して外へ押し出し、裏面だけ描く。
    顔本体に Solidify を掛けると厚み 0 の面が重なって目の周りが壊れるので、別オブジェクトにする。"""
    z0 = chin_z(face)
    idx = {i for i, m in enumerate(face.data.materials) if "Face_00_SKIN" in m.name}
    # 顔を複製して、あごの周りの肌の面だけを残す
    ob = face.copy()
    ob.data = face.data.copy()
    ob.name = "Jawline"
    bpy.context.scene.collection.objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index not in idx
                                               or f.calc_center_median().z > z0 + 0.072])
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.to_mesh(ob.data)
    bm.free()
    me = ob.data
    # 法線の方向へ押し出して、面を裏返す
    push = [v.normal * thickness for v in me.vertices]
    for k in me.shape_keys.key_blocks:
        for i, d in enumerate(push):
            k.data[i].co += d
    me.flip_normals()
    # 輪郭線の材質だけにする
    line = toon("jawline", color=lin((168, 104, 104)), outline=True)
    me.materials.clear()
    me.materials.append(line)
    for p in me.polygons:
        p.material_index = 0
    return ob


# 口を小さくする割合の既定値
MOUTH_SHRINK = 0.24


# ===== 口を小さくする =====
# {
#   "責務": {"shape_mouth": "口を小さくして口からあご先を詰める"},
#   "処理": ["口の高さと前面の位置を測る", "全シェイプキーに幅の縮小と高さの詰めを掛ける"],
#   "引数": {"face": "顔のメッシュ", "shrink": "口の幅の縮小率", "lift": "あご側を持ち上げる率"},
#   "戻り値": []
# }
def shape_mouth(face, shrink=0.30, lift=0.14):
    """口を小さくし、口からあご先までを詰める (全シェイプキーに同じ変形)。"""
    me = face.data
    keys = me.shape_keys.key_blocks
    base = [k.co.copy() for k in keys[0].data]
    # 口の面の高さと、いちばん前の位置を調べる
    mouth = {v for p in me.polygons if "Mouth" in me.materials[p.material_index].name for v in p.vertices}
    mz = float(np.median([base[i].z for i in mouth]))
    front = max(base[i].y for i in range(len(base)) if abs(base[i].x) < 0.01 and abs(base[i].z - mz) < 0.006)
    z0 = chin_z(face)
    # 口の周りは横に縮め、口より下は上へ詰める
    for i, co in enumerate(base):
        r2 = (co.x / 0.030) ** 2 + ((co.z - mz) / 0.018) ** 2
        near = math.exp(-r2 * r2) * min(max((co.y - front + 0.045) / 0.02, 0.0), 1.0)
        dx = -co.x * shrink * near
        t = min(max((mz - co.z) / (mz - z0), 0.0), 1.0) if z0 - 0.004 < co.z < mz else 0.0
        dz = (mz - co.z) * lift * t
        for k in keys:
            k.data[i].co.x += dx
            k.data[i].co.z += dz
    for i, v in enumerate(me.vertices):
        v.co = keys[0].data[i].co


# まつ毛の絵。面の材質番号 → 画像
LASH_TEX = {}


# ===== まつ毛の根元の点 =====
# {
#   "責務": {"lash_surface_points": "まつ毛の絵が描かれた面上の点を集める"},
#   "処理": ["三角形を格子状に調べ、不透明な位置と近い頂点を記録する"],
#   "引数": {"me": "顔のメッシュデータ", "base": "基本形の頂点座標"},
#   "戻り値": {"pts": "(位置, 頂点番号) の一覧"}
# }
def lash_surface_points(me, base):
    # まつ毛と目の線の「絵が描かれている場所」を面上で拾う (頂点だけだと二重の線に根元が付く)
    uv = me.uv_layers.active.data
    pts = []   # (位置, 近い頂点)
    # 三角形の中を細かく区切った位置を調べる
    grid = [(i / 8, j / 8) for i in range(9) for j in range(9 - i)]
    me.calc_loop_triangles()
    cache = {}
    for tri in me.loop_triangles:
        img = LASH_TEX.get(tri.material_index)
        if img is None:
            continue
        if tri.material_index not in cache:
            cache[tri.material_index] = get_px(img)[..., 3]
        # 画像の不透明な場所だけを拾う
        al = cache[tri.material_index]
        h, w = al.shape
        for u_, v_ in grid:
            bc = (1 - u_ - v_, u_, v_)
            tc = [sum(uv[l].uv[k] * c for l, c in zip(tri.loops, bc)) for k in (0, 1)]
            if al[int((1 - tc[1] % 1) * (h - 1)), int(tc[0] % 1 * (w - 1))] < 0.6:
                continue
            p = sum((base[i] * c for i, c in zip(tri.vertices, bc)), Vector())
            pts.append((p, tri.vertices[max(range(3), key=lambda n: bc[n])]))
    return pts


# ===== まぶたの位置 =====
# {
#   "責務": {"lash_lid_point": "まぶたの指定位置でのまつ毛の線の上端を返す"},
#   "処理": ["左右位置の近い点を高さでまとめる", "一番点の多いまとまりの上端を返す"],
#   "引数": {"q": "片目側の点", "x0": "目頭の左右位置", "x1": "目尻の左右位置", "t": "まぶた上の位置 (0..1)"},
#   "戻り値": {"point": "(位置, 頂点番号)。無ければ None"}
# }
def lash_lid_point(q, x0, x1, t):
    x = x0 + (x1 - x0) * t
    # 指定の x に近い点を低い順に並べる
    near = sorted((e for e in q if abs(abs(e[0].x) - x) < 0.0018), key=lambda e: e[0].z)
    if not near:
        return None
    # 高さが離れた所で、別の線として分ける
    groups = [[near[0]]]
    for e in near[1:]:
        if e[0].z - groups[-1][-1][0].z > 0.0012:
            groups.append([])
        groups[-1].append(e)
    return max(groups, key=len)[-1]   # いちばん太い線 (まつ毛) の上端


# ===== 房1本の形 =====
# {
#   "責務": {"lash_tuft": "まつ毛の房1本の頂点と面を作る"},
#   "処理": ["向きと幅を決めて先の細い5点を置く"],
#   "引数": {"p": "根元の位置", "s_": "左右の符号", "t": "まぶた上の位置", "ln": "長さ", "wd": "根元の幅", "n0": "頂点番号の開始値"},
#   "戻り値": {"verts": "頂点", "faces": "面"}
# }
def lash_tuft(p, s_, t, ln, wd, n0):
    p = p + Vector((0, 0.0012, -0.0008))
    # 目尻に近いほど外へ倒す
    tip_dir = Vector((s_ * (0.25 + 0.85 * t), 0.30, 1.0 - 0.35 * t)).normalized()
    side = Vector((s_ * 1.0, 0, -0.15)).normalized() * wd * 0.5
    mid = p + tip_dir * ln * 0.55
    if EYE != "a":
        ln *= 0.6
        mid = p + tip_dir * ln * 0.55
    tip = p + tip_dir * ln + Vector((s_ * ln * 0.30, 0, -ln * 0.05))
    # 根元の2点、中間の2点、先端の5頂点にする
    verts = [p - side, p + side, mid + side * 0.45, mid - side * 0.45, tip]
    return verts, [(n0, n0 + 1, n0 + 2, n0 + 3), (n0 + 3, n0 + 2, n0 + 4)]


# ===== 両目の房 =====
# {
#   "責務": {"lash_geometry": "両目のまつ毛の房の形を作る"},
#   "処理": ["瞳の範囲を求める", "位置ごとに線の上端を探して房を置く"],
#   "引数": {"me": "顔のメッシュデータ", "base": "基本形の頂点座標", "pts": "絵のある点"},
#   "戻り値": {"verts": "頂点", "faces": "面", "roots": "根元の顔の頂点番号"}
# }
def lash_geometry(me, base, pts):
    # 瞳の外端より少し内側までを対象にする
    iris = {v for p in me.polygons if "EyeIris" in me.materials[p.material_index].name for v in p.vertices}
    xmax = max(abs(base[i].x) for i in iris) + 0.006   # これより外の線は髪の下なので房を付けない
    verts, faces, roots = [], [], []
    for s_ in (1, -1):
        zc = sum(base[i].z for i in iris) / len(iris)
        q = [(p, r) for p, r in pts if p.x * s_ > 0 and abs(p.x) < xmax and p.z > zc]
        x0, x1 = min(abs(p.x) for p, _ in q), max(abs(p.x) for p, _ in q)
        # まぶたの位置ごとに長さと幅を変えて房を置く
        # (まぶた上の位置 0=目頭 1=目尻, 長さ, 根元の幅)
        for t, ln, wd in ((0.42, 0.0045, 0.0022), (0.55, 0.0060, 0.0028), (0.67, 0.0075, 0.0034),
                          (0.78, 0.0092, 0.0040), (0.88, 0.0105, 0.0046), (0.96, 0.0100, 0.0042)):
            r = lash_lid_point(q, x0, x1, t)
            if r is None:
                continue
            p, r = r
            vs, fs = lash_tuft(p, s_, t, ln, wd, len(verts))
            verts += vs
            faces += fs
            roots += [r] * 5
    return verts, faces, roots


# ===== 表情への追従 =====
# {
#   "責務": {"copy_lash_shapes": "表情キーをまつ毛に写す"},
#   "処理": ["根元の頂点の移動量を各キーに足す"],
#   "引数": {"face": "顔のメッシュ", "ob": "まつ毛", "verts": "まつ毛の基本座標", "roots": "根元の頂点番号", "base": "顔の基本座標"},
#   "戻り値": []
# }
def copy_lash_shapes(face, ob, verts, roots, base):
    # 表情キーは根元の頂点の移動量を写す
    for n, k in enumerate(face.data.shape_keys.key_blocks):
        sk = ob.shape_key_add(name=k.name, from_mix=False)
        if n:
            for i, r in enumerate(roots):
                sk.data[i].co = verts[i] + (k.data[r].co - base[r])
            sk.value = k.value


# ===== ウェイトと変形 =====
# {
#   "責務": {"copy_lash_weights": "まつ毛に顔のウェイトと変形を写す"},
#   "処理": ["根元の頂点のウェイトを写す", "親とアーマチュアを合わせる"],
#   "引数": {"face": "顔のメッシュ", "ob": "まつ毛", "roots": "根元の頂点番号"},
#   "戻り値": []
# }
def copy_lash_weights(face, ob, roots):
    for g in face.vertex_groups:
        nv = ob.vertex_groups.new(name=g.name)
        # 同じ名前の頂点グループを作り、根元の頂点の重みを写す
        for i, r in enumerate(roots):
            for ge in face.data.vertices[r].groups:
                if ge.group == g.index:
                    nv.add([i], ge.weight, "REPLACE")
    # 顔と同じ親とアーマチュアを使う
    ob.parent = face.parent
    for m in face.modifiers:
        if m.type == "ARMATURE":
            ob.modifiers.new("arm", "ARMATURE").object = m.object


# {
#   "責務": {"add_lashes": "上まぶたの縁にまつ毛の房を作る"},
#   "処理": ["描かれた位置を拾う", "房の形を作る", "オブジェクトにして表情キーとウェイトを写す"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": {"ob": "まつ毛のオブジェクト"}
# }
def add_lashes(face):
    """上まぶたの縁に沿って、先の細いまつ毛の房を立てる。表情キーは根元の頂点の動きを写す。"""
    me = face.data
    base = [k.co.copy() for k in me.shape_keys.key_blocks[0].data]
    pts = lash_surface_points(me, base)
    verts, faces, roots = lash_geometry(me, base, pts)
    # メッシュにして表情キーとウェイトを写す
    lm = bpy.data.meshes.new("Lashes")
    lm.from_pydata([tuple(v) for v in verts], [], faces)
    # 顔と同じ位置に置き、濃い紫の材質にする
    ob = bpy.data.objects.new("Lashes", lm)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = face.matrix_world.copy()
    lm.materials.append(toon("lashes", color=lin((74, 38, 82)), shadow=(1, 1, 1)))
    copy_lash_shapes(face, ob, verts, roots, base)
    copy_lash_weights(face, ob, roots)
    return ob


# ===== 輪郭線と、形を作る基本部品 =====
# {
#   "責務": {"add_outline": "反転ハルの輪郭線を付ける"},
#   "処理": ["材質ごとに輪郭線用の材質を足す", "SOLIDIFY を付ける", "only があればその面の頂点だけに厚みを持たせる"],
#   "引数": {"obj": "対象オブジェクト", "thickness": "線の太さ", "only": "輪郭を付ける元材質番号の集合"},
#   "戻り値": []
# }
def add_outline(obj, thickness, only=None):
    """反転ハルの輪郭線。only: 輪郭を付ける元材質番号の集合"""
    me = obj.data
    n = len(me.materials)
    # 材質ごとに輪郭線用の材質を末尾へ足す。画像が無い材質は色を引き継ぐ
    for i in range(n):
        src = me.materials[i]
        img = tex_of(src)
        col = None if img else tuple(next(nd for nd in src.node_tree.nodes if nd.type == "RGB").outputs[0].default_value)[:3]
        sock = None                             # 靴下は outfits の別オブジェクト
        me.materials.append(toon(src.name + "_line", img=img, color=col, outline=True, sock=sock))
    # 厚み付けを裏返して使い、材質番号を n だけずらす
    mod = obj.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = n
    mod.use_rim = False
    # only の指定があれば、その面の頂点にだけ太さを効かせる
    if only is not None:
        vg = obj.vertex_groups.new(name="line_w")
        vs = {v for p in me.polygons if p.material_index in only for v in p.vertices}
        vg.add(list(vs), 1.0, "REPLACE")
        mod.vertex_group = vg.name
        mod.thickness_vertex_group = 0.0


# ---------------------------------------------------------------- 形の部品
# 作った材質の置き場。同じ key は使い回す
MATS = {}


# {
#   "責務": {"mat": "単色のトゥーン材質を使い回して返す"},
#   "処理": ["未登録なら作って MATS に入れる"],
#   "引数": {"key": "材質の登録名", "rgb": "sRGB の色", "kw": "toon に渡す追加設定"},
#   "戻り値": {"material": "材質"}
# }
def mat(key, rgb=None, **kw):
    if key not in MATS:
        MATS[key] = toon(key, color=lin(rgb), **kw)
    return MATS[key]


# {
#   "責務": {"mesh_obj": "頂点と面からオブジェクトを作る"},
#   "処理": ["メッシュを作ってリンクし材質を付ける", "必要なら骨への追従と輪郭線を足す"],
#   "引数": {"name": "名前", "verts": "頂点", "faces": "面", "m": "材質", "smooth": "滑らか表示", "line": "輪郭線の太さの元値 (0 で無し)", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア"},
#   "戻り値": {"o": "作ったオブジェクト"}
# }
def mesh_obj(name, verts, faces, m, smooth=True, line=0.0007, group=None, arm=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    me.materials.append(m)
    # 面の滑らかさを指定し、group があれば骨に追従させる
    for p in me.polygons:
        p.use_smooth = smooth
    if group:
        vg = o.vertex_groups.new(name=group)
        vg.add(range(len(verts)), 1.0, "REPLACE")
        mod = o.modifiers.new("arm", "ARMATURE")
        mod.object = arm
    if line:
        add_outline(o, line * 1.35)
    return o


# ===== 格子と経路 =====
# {
#   "責務": {"grid_faces": "格子状の頂点の面を作る"},
#   "処理": ["隣り合う列と行を四角面にする"],
#   "引数": {"nu": "列数", "nv": "行数", "base": "頂点番号の開始値", "loop": "列方向を閉じるかどうか"},
#   "戻り値": {"f": "面の一覧"}
# }
def grid_faces(nu, nv, base=0, loop=False):
    f = []
    for i in range(nu if loop else nu - 1):
        j2 = (i + 1) % nu
        for j in range(nv - 1):
            f.append((base + i * nv + j, base + j2 * nv + j, base + j2 * nv + j + 1, base + i * nv + j + 1))
    return f


# {
#   "責務": {"resample": "折れ線を長さで等間隔の点に取り直す"},
#   "処理": ["累積長を求める", "等しい距離ごとに線形補間する"],
#   "引数": {"pts": "点の一覧", "n": "取り直す点数", "loop": "閉じた線かどうか"},
#   "戻り値": {"out": "点の一覧"}
# }
def resample(pts, n, loop=False):
    p = list(pts) + ([pts[0]] if loop else [])
    # 折れ線の長さを積算する
    d = [0.0]
    for a, b in zip(p, p[1:]):
        d.append(d[-1] + (b - a).length)
    out = []
    k = 0
    # 等間隔の位置ごとに、含まれる区間を見つけて補間する
    for i in range(n):
        s = d[-1] * i / (n if loop else n - 1)
        while k < len(d) - 2 and d[k + 1] < s:
            k += 1
        t = (s - d[k]) / max(d[k + 1] - d[k], 1e-9)
        out.append(p[k].lerp(p[k + 1], t))
    return out


# ===== ひだ飾り =====
# {
#   "責務": {"frill": "経路に沿ったひだ飾りを作る"},
#   "処理": ["経路と向きを取り直す", "波打ちと裾の扇形を付けた格子を作る"],
#   "引数": {"name": "名前", "path": "付け根の経路", "outdirs": "広がる向き", "normals": "ひだが前後する向き", "width": "幅", "pleats": "ひだの数", "amp": "波の深さ", "m": "材質", "loop": "閉じるかどうか", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア", "per": "ひだ1つの分割数", "edge_m": "未使用"},
#   "戻り値": {"obj": "作ったオブジェクト"}
# }
def frill(name, path, outdirs, normals, width, pleats, amp, m, loop=False, group=None, arm=None, per=10,
          edge_m=None):
    """path に沿ったひだ飾り。outdirs: 広がる向き, normals: ひだが前後する向き"""
    n = pleats * per
    # 経路・広がる向き・前後の向きを同じ数に取り直す
    P = resample(path, n, loop)
    O = resample(outdirs, n, loop)
    Nn = resample(normals, n, loop)
    verts = []
    nv = 5
    total = n + (1 if loop else 0)
    for i in range(n):
        # 先端は波形に縁を丸め、外へ行くほど大きく前後に揺らす
        ph = 2 * math.pi * i / per
        o, nn = O[i].normalized(), Nn[i].normalized()
        for j in range(nv):
            t = j / (nv - 1)
            scallop = 1 - 0.16 * (1 - abs(math.sin(ph / 2))) if j == nv - 1 else 1
            verts.append(P[i] + o * (width * t * scallop) + nn * (math.sin(ph) * amp * t ** 0.8 + 0.3 * amp * math.sin(2 * ph) * t * t))
    obj = mesh_obj(name, verts, grid_faces(n, nv, loop=loop), m, group=group, arm=arm, line=0.0006)
    return obj


# ===== 幅の変わるひだ飾り =====
# {
#   "責務": {"frill_taper": "場所で幅が変わるひだ飾りを作る"},
#   "処理": ["経路と向きを取り直す", "outdirs の長さを幅の比にして格子を作る", "surf があれば表面より手前に出す"],
#   "引数": {"name": "名前", "path": "付け根の経路", "outdirs": "広がる向き (長さが幅の比)", "normals": "ひだが前後する向き", "width": "幅", "pleats": "ひだの数", "amp": "波の深さ", "m": "材質", "per": "ひだ1つの分割数", "surf": "服の当たり判定"},
#   "戻り値": {"obj": "作ったオブジェクト"}
# }
def frill_taper(name, path, outdirs, normals, width, pleats, amp, m, per=8, surf=None):
    """outdirs の長さで幅を変えられるフリル"""
    n = pleats * per
    P, O, Nn = resample(path, n), resample(outdirs, n), resample(normals, n)
    verts, nv = [], 4
    for i in range(n):
        ph = 2 * math.pi * i / per
        for j in range(nv):
            t = j / (nv - 1)
            q = P[i] + O[i] * (width * t) + Nn[i] * (math.sin(ph) * amp * t * O[i].length)
            # 根元以外は、服の表面より奥にならないようにする
            if surf and j:  # 服の表面より手前に出す
                hit = surf.ray_cast(Vector((q.x, 0.8, q.z)), Vector((0, -1, 0)))
                if hit[0] is not None and q.y > -0.02:
                    q.y = max(q.y, hit[0].y + 0.004 + 0.004 * t + math.sin(ph) * amp * t * 0.5)
            verts.append(q)
    return mesh_obj(name, verts, grid_faces(n, nv), m, line=0.0006)


# ===== 管 =====
# {
#   "責務": {"tube": "経路に沿った管を作る"},
#   "処理": ["各点で向きを引き継いだ断面の輪を作る", "側面と両端の面を張る"],
#   "引数": {"name": "名前", "pts": "経路の点", "radii": "半径 (数値か点ごとの一覧)", "m": "材質", "seg": "断面の分割数", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア", "line": "輪郭線の太さの元値", "cap": "両端をふさぐかどうか"},
#   "戻り値": {"obj": "作ったオブジェクト"}
# }
def tube(name, pts, radii, m, seg=12, group=None, arm=None, line=0.0007, cap=True):
    verts = []
    prev = None
    for i, p in enumerate(pts):
        # 進行方向に直交する2軸を、前の点からねじれないように引き継ぐ
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev is None:
            ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
            u = d.cross(ref).normalized()
        else:
            u = (prev - d * prev.dot(d)).normalized()
        prev = u
        v = d.cross(u)
        r = radii[i] if isinstance(radii, list) else radii
        # 断面の円を並べる
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(p + (u * math.cos(a) + v * math.sin(a)) * r)
    n = len(pts)
    faces = []
    # 輪どうしを四角の面でつなぎ、cap なら両端をふさぐ
    for i in range(n - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            faces.append((a, b, b + seg, a + seg))
    if cap:
        faces.append(tuple(range(seg))[::-1])
        faces.append(tuple(range((n - 1) * seg, n * seg)))
    return mesh_obj(name, verts, faces, m, group=group, arm=arm, line=line)


# ===== 向きの軸 =====
# {
#   "責務": {"frame_of": "法線から右・上・正面の直交軸を作る"},
#   "処理": ["上方向との外積で右を求め上を決める"],
#   "引数": {"normal": "正面の向き", "up": "上の参考方向"},
#   "戻り値": {"r": "右", "u": "上", "n": "正面"}
# }
def frame_of(normal, up=Vector((0, 0, 1))):
    n = normal.normalized()
    r = up.cross(n)
    if r.length < 1e-4:
        r = Vector((1, 0, 0))
    r.normalize()
    u = n.cross(r)
    return r, u, n


# ===== ハート =====
# {
#   "責務": {"heart": "ふくらみのあるハート形を作る"},
#   "処理": ["ハート曲線の輪郭を作る", "表裏に輪を重ねて面を張る", "重複頂点をまとめて法線をそろえる"],
#   "引数": {"name": "名前", "center": "中心", "normal": "正面の向き", "size": "大きさ", "m": "材質", "depth": "厚みの比", "roll": "傾き", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア"},
#   "戻り値": {"o": "作ったオブジェクト"}
# }
def heart(name, center, normal, size, m, depth=0.45, roll=0.0, group=None, arm=None):
    r, u, n = frame_of(normal)
    # roll の分だけ右と上の軸を回す
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)
    N = 40
    # ハート曲線で外形の点を作る
    outline = []
    for i in range(N):
        t = 2 * math.pi * i / N
        x = 16 * math.sin(t) ** 3 / 17
        y = (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2.5) / 17
        outline.append((x, y))
    # (外形に対する縮尺, 厚み方向の位置) の輪を重ねて膨らみを作る
    rings = [(1.0, 0.0), (0.93, 0.55), (0.75, 0.85), (0.45, 1.0)]
    verts, faces = [], []
    for side in (1, -1):
        base = len(verts)
        for s, z in rings:
            for x, y in outline:
                verts.append(center + (r * x * s + u * (y * s)) * size + n * (side * z * depth * size))
        verts.append(center + n * (side * depth * size * 1.05) + u * (0.05 * size))
        for k in range(len(rings) - 1):
            for i in range(N):
                a = base + k * N + i
                b = base + k * N + (i + 1) % N
                q = (a, b, b + N, a + N)
                faces.append(q if side < 0 else q[::-1])
        # 中央の点と内側の輪を三角の面でふさぐ
        c = len(verts) - 1
        last = base + (len(rings) - 1) * N
        for i in range(N):
            t = (last + i, last + (i + 1) % N, c)
            faces.append(t if side < 0 else t[::-1])
    o = mesh_obj(name, verts, faces, m, group=group, arm=arm, line=0.0008)
    # 表と裏の重なった縁を結合して、法線をそろえる
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


# ===== リボンの部品 =====
# {
#   "責務": {"bow_loop": "リボンの輪を1つ作る"},
#   "処理": ["輪の形の格子を作る"],
#   "引数": {"name": "名前", "P": "局所座標を世界座標にする関数", "s": "左右の符号", "m": "材質", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア"},
#   "戻り値": []
# }
def bow_loop(name, P, s, m, group, arm):
    nu, nv = 14, 9
    verts = []
    # 根元から外へ向かって幅を変えながら、中央に溝としわを付ける
    for i in range(nu):
        t = i / (nu - 1)
        x = 0.05 + 0.95 * math.sin(t * math.pi / 2) ** 0.9
        hh = 0.07 + 0.36 * math.sin(min(t * 1.08, 1) * math.pi * 0.62) * (1 - 0.55 * max(0, t - 0.78) / 0.22)
        for j in range(nv):
            q = j / (nv - 1) * 2 - 1
            z = 0.13 * math.sin(t * math.pi) + 0.055 * math.cos(q * math.pi * 2.2) * math.sin(t * math.pi * 0.9)
            verts.append(P(s * x * (1 - 0.08 * (1 - abs(q)) * (t > 0.9)), q * hh + 0.06 * t, z))
    mesh_obj(name + "_loop", verts, grid_faces(nu, nv), m, group=group, arm=arm)


# ===== リボンの垂れ =====
# {
#   "責務": {"bow_tail": "リボンの垂れを1本作る"},
#   "処理": ["先に切れ込みのある帯を作る"],
#   "引数": {"name": "名前", "P": "局所座標を世界座標にする関数", "s": "左右の符号", "tail": "垂れの長さ", "m": "材質", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア"},
#   "戻り値": []
# }
def bow_tail(name, P, s, tail, m, group, arm):
    nu, nv = 10, 5
    verts = []
    for i in range(nu):
        t = i / (nu - 1)
        for j in range(nv):
            q = j / (nv - 1) * 2 - 1
            # 下へ伸びながら外へ広げ、先端に切れ込みを入れる
            notch = 0.14 * (1 - abs(q)) if i == nu - 1 else 0      # 先端の切れ込み
            x = s * (0.08 + 0.48 * t + q * (0.07 + 0.1 * t))
            y = -0.08 - tail * 0.95 * t + notch * tail
            z = 0.06 * math.sin(t * math.pi * 1.5) + 0.03 * math.cos(q * math.pi) - 0.03
            verts.append(P(x, y, z))
    mesh_obj(name + "_tail", verts, grid_faces(nu, nv), m, group=group, arm=arm)


# ===== 蝶結び =====
# {
#   "責務": {"bow": "蝶結びのリボンを作る"},
#   "処理": ["左右の輪と垂れを作る", "結び目 (ハートか管) を作る"],
#   "引数": {"name": "名前", "center": "中心", "normal": "正面の向き", "w": "大きさ", "m": "材質", "tail": "垂れの長さ (0 で無し)", "roll": "傾き", "group": "全頂点を付ける骨名 (None で無し)", "arm": "追従先のアーマチュア", "knot": "結び目を作るかどうか", "heart_m": "結び目をハートにする材質"},
#   "戻り値": []
# }
def bow(name, center, normal, w, m, tail=1.0, roll=0.0, group=None, arm=None, knot=True, heart_m=None):
    r, u, n = frame_of(normal)
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)

    # {
    #   "責務": {"P": "リボンの局所座標を世界座標にする"},
    #   "処理": ["3軸に大きさを掛けて中心へ足す"],
    #   "引数": {"x": "右方向", "y": "上方向", "z": "正面方向"},
    #   "戻り値": {"point": "座標"}
    # }
    def P(x, y, z):
        return center + r * (x * w) + u * (y * w) + n * (z * w)

    # 左右の輪と垂れ
    for s in (1, -1):
        bow_loop(name, P, s, m, group, arm)
        if tail:
            bow_tail(name, P, s, tail, m, group, arm)
    # 結び目 (ハートか管)
    if knot:
        if heart_m:
            heart(name + "_knot", P(0, 0, 0.16), n, w * 0.3, heart_m, roll=roll, group=group, arm=arm)
        else:
            tube(name + "_knot", [P(0, 0.17, 0.08), P(0, 0.06, 0.15), P(0, -0.06, 0.15), P(0, -0.17, 0.08)],
                 [w * 0.09, w * 0.15, w * 0.15, w * 0.09], m, group=group, arm=arm)


# ===== 部品の移植 =====
# ---------------------------------------------------------------- 本体
# {
#   "責務": {"owner_part": "別の土台の部品を頭の位置を合わせて持ってくる"},
#   "処理": ["土台を読み込む", "部品に移動を焼き込む", "他を消してリンクする"],
#   "引数": {"arm": "アーマチュアオブジェクト", "owner": "持ち主の土台名", "part": "部品名"},
#   "戻り値": {"ob": "持ってきたオブジェクト"}
# }
def owner_part(arm, owner, part):
    """別の土台の部品を、頭の位置を合わせて持ってくる。"""
    S = import_vrm(owner)
    sarm, ob = S["Armature"], S[part]
    # 頭の骨の位置の差を求める
    d = (arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
         - sarm.matrix_world @ sarm.data.bones["J_Bip_C_Head"].head_local)
    # 親とモディファイアを外し、差の分だけ形そのものを移動する
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.modifiers.clear()
    ob.matrix_world = Matrix.Identity(4)
    for_keys = ob.data.shape_keys.key_blocks if ob.data.shape_keys else []
    ob.data.transform(Matrix.Translation(d) @ mw, shape_keys=bool(for_keys))
    # 読み込んだ残りのオブジェクトは消す
    for o in S["_all"]:
        try:
            if o != ob:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    if ob.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(ob)
    return ob


# ===== 顔と前髪の差し替え =====
# {
#   "責務": {"swap_face": "顔を別の土台の顔に差し替える"},
#   "処理": ["顔を持ってきて古い顔を消し骨に追従させる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "old": "今の顔", "owner": "持ち主の土台名"},
#   "戻り値": {"new": "新しい顔"}
# }
def swap_face(arm, old, owner):
    new = owner_part(arm, owner, "Face")
    bpy.data.objects.remove(old)
    new.parent = arm
    new.modifiers.new("arm", "ARMATURE").object = arm
    return new


# {
#   "責務": {"front_bang_verts": "前髪に当たる塊の頂点番号を集める"},
#   "処理": ["つながった塊のうち前側で中央の高い物を選ぶ"],
#   "引数": {"me": "髪のメッシュ", "head": "頭の骨の位置"},
#   "戻り値": {"verts": "頂点番号の集合"}
# }
def front_bang_verts(me, head):
    out = []
    # 頭より前で、中央寄りの、高い位置まである塊を前髪とみなす
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        cy = sum(p.y for p in co) / len(co) - head.y
        cx = sum(p.x for p in co) / len(co)
        if cy > 0.035 and abs(cx) < 0.085 and max(p.z for p in co) - head.z > 0.07:
            out.append(set(c))
    return set().union(*out) if out else set()


# ===== 頂点の削除 =====
# {
#   "責務": {"delete_verts_by_set": "集合の内か外の頂点を削除する"},
#   "処理": ["invert に応じて頂点を消す"],
#   "引数": {"ob": "オブジェクト", "verts": "頂点番号の集合", "invert": "True なら集合内、False なら集合外を消す"},
#   "戻り値": []
# }
def delete_verts_by_set(ob, verts, invert):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    dele = [v for v in bm.verts if (v.index in verts) == invert]
    bmesh.ops.delete(bm, geom=dele, context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()


# ===== 前髪の取り付け =====
# {
#   "責務": {"attach_bangs": "前髪の材質・追従・輪郭線を設定する"},
#   "処理": ["材質を差し替える", "頭の骨だけに追従させる", "輪郭線を付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "bangs": "前髪", "material": "前髪の材質"},
#   "戻り値": []
# }
def attach_bangs(arm, bangs, material):
    # 材質を1つにする
    bangs.data.materials.clear()
    bangs.data.materials.append(material)
    for p in bangs.data.polygons:
        p.material_index = 0
    bangs.name = "Bangs"
    bangs.parent = arm
    # 頂点グループは頭の骨だけにする
    vg = bangs.vertex_groups.get("J_Bip_C_Head") or bangs.vertex_groups.new(name="J_Bip_C_Head")
    for g in list(bangs.vertex_groups):
        if g.name != "J_Bip_C_Head":
            bangs.vertex_groups.remove(g)
    vg = bangs.vertex_groups["J_Bip_C_Head"]
    vg.add(range(len(bangs.data.vertices)), 1.0, "REPLACE")
    bangs.modifiers.new("arm", "ARMATURE").object = arm
    add_outline(bangs, 0.0009)


# ===== 前髪の差し替え =====
# {
#   "責務": {"swap_bangs": "前髪を素顔の持ち主の前髪に差し替える"},
#   "処理": ["今の髪から前髪を消す", "持ち主の髪から前髪だけ残す", "材質と追従を設定する"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "メイドの髪", "head": "頭の骨の位置", "material": "前髪の材質"},
#   "戻り値": []
# }
def swap_bangs(arm, hair, head, material):
    """メイドの髪の前髪を消し、素顔の持ち主の前髪に差し替える。"""
    delete_verts_by_set(hair, front_bang_verts(hair.data, head), True)
    bangs = owner_part(arm, RAW_OWNER, "Hair001")
    delete_verts_by_set(bangs, front_bang_verts(bangs.data, head), False)
    attach_bangs(arm, bangs, material)


# ===== 下着 =====
# {
#   "責務": {"add_underwear": "服の下の下着を着せる"},
#   "処理": ["着せる側 (inner_wear) を呼ぶ"],
#   "引数": {"arm": "アーマチュアオブジェクト", "body": "体のメッシュ"},
#   "戻り値": {"coll": "underwear コレクション"}
# }
def add_underwear(arm, body):
    """服の下の下着を着せる。型は outfits/inner_templates/ にある。"""
    import inner_wear
    return inner_wear.wear(sys.modules[__name__], arm, body)


# ===== 土台の読み込み =====
# {
#   "責務": {"load_bases": "土台を読み込んで髪を移植する"},
#   "処理": ["体と髪の土台を読む", "素顔モードは顔を差し替える", "髪を移植する"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュアオブジェクト", "face": "顔", "body": "体", "hair": "髪", "off": "髪の土台との頭の位置の差"}
# }
def load_bases():
    """土台を読み込む。戻り値の off は髪の土台との頭の位置の差。"""
    V = import_vrm("Victoria_Rubin")
    H = import_vrm("HairSample_Female")
    arm, face, body = V["Armature"], V["Face"], V["Body"]
    # 顔の指定が別の土台なら差し替える
    if RAW_OWNER and RAW_OWNER != "Victoria_Rubin":
        face = swap_face(arm, face, RAW_OWNER)
    # 髪の土台との頭の位置の差を求めて、髪を移す
    harm, hair = H["Armature"], H["Hair001"]
    bone = lambda a, n: a.matrix_world @ a.data.bones[n].head_local
    off = bone(arm, "J_Bip_C_Head") - bone(harm, "J_Bip_C_Head")
    transplant_hair(V, H, hair, off)
    return arm, face, body, hair, off


# ===== 髪の移植 =====
# {
#   "責務": {"transplant_hair": "髪の土台の髪をメイドの頭へ移す"},
#   "処理": ["移動を焼き込む", "不要なオブジェクトを消してリンクする"],
#   "引数": {"V": "体の土台のオブジェクト辞書", "H": "髪の土台のオブジェクト辞書", "hair": "移植する髪", "off": "頭の位置の差"},
#   "戻り値": []
# }
def transplant_hair(V, H, hair, off):
    # 髪の形を世界座標にしてから、頭の差だけずらす
    mw = hair.matrix_world.copy()
    hair.parent = None
    hair.modifiers.clear()
    hair.matrix_world = Matrix.Identity(4)
    hair.data.transform(mw)
    hair.data.transform(Matrix.Translation(off))
    # 元の髪と、髪の土台の残りと、不要な球を消す
    bpy.data.objects.remove(V["Hair001"])
    for o in H["_all"]:
        try:
            if o != hair:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    for o in list(bpy.data.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    if hair.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(hair)


# ===== 元の服の加工 =====
# {
#   "責務": {"cut_arm_openings": "後ろ髪の面と袖ぐりから先の袖を削除する"},
#   "処理": ["袖ぐりを平面で切る", "外側の面と後ろ髪を消す"],
#   "引数": {"bm": "体の BMesh", "hb": "後ろ髪の材質番号", "tops": "服の材質番号"},
#   "戻り値": []
# }
def cut_arm_openings(bm, hb, tops):
    # 後ろ髪と長袖の中間を削除する
    cut = 0.112 + 0.22 * 1.34  # 袖ぐりの面: |x| + 0.22 z = cut
    # 袖ぐりの斜めの平面で面を分割する
    for sx_ in (1, -1):  # 平面で切ってまっすぐな縁にする
        fs = [f for f in bm.faces if f.material_index == tops and f.calc_center_median().z > 1.24
              and f.calc_center_median().x * sx_ > 0.05]
        geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx_ * 0.112, 0, 1.34), plane_no=(sx_, 0, 0.22))
    # 後ろ髪の面と、袖ぐりより先の袖を消す
    dele = [f for f in bm.faces if f.material_index == hb or
            (f.material_index == tops and f.calc_center_median().z > 1.24
             and abs(f.calc_center_median().x) + 0.22 * f.calc_center_median().z > cut)]
    bmesh.ops.delete(bm, geom=dele, context="FACES")


# {
#   "責務": {"puff_torso": "身頃をわずかに外へ膨らませる"},
#   "処理": ["胴の服の頂点を法線方向へ動かす"],
#   "引数": {"bm": "体の BMesh", "tops": "服の材質番号"},
#   "戻り値": []
# }
def puff_torso(bm, tops):
    # 脇で肌が服を抜けないように身頃をわずかに外へ
    bm.normal_update()
    # 先に法線を控えてから、胸より上の服の頂点を押し出す
    moves = [(v, v.normal.copy()) for v in bm.verts
             if v.co.z > 1.15 and any(f.material_index == tops for f in v.link_faces)]
    for v, n_ in moves:
        v.co += n_ * 0.0022


# {
#   "責務": {"flare_skirt": "スカートをふんわり広げる"},
#   "処理": ["下ほど外へ広げて少し持ち上げる"],
#   "引数": {"bm": "体の BMesh", "tops": "服の材質番号"},
#   "戻り値": []
# }
def flare_skirt(bm, tops):
    # スカートをふんわり広げる
    for v in bm.verts:
        if not any(f.material_index == tops for f in v.link_faces):
            continue
        # 裾寄りの頂点ほど外へ広げ、少し持ち上げる
        if v.co.z < 1.03 and abs(v.co.x) < 0.45:
            t = min(1.0, (1.03 - v.co.z) / 0.3)
            k = 1 + 0.24 * t ** 0.8
            v.co.x *= k
            v.co.y *= k
            v.co.z += 0.03 * t * t


# {
#   "責務": {"reshape_base_clothes": "元の服の形を加工する"},
#   "処理": ["袖を切る", "胴を膨らませる", "スカートを広げる"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def reshape_base_clothes(body):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    names = [m.name for m in body.data.materials]
    hb = next(i for i, n in enumerate(names) if "HairBack" in n)
    tops = next(i for i, n in enumerate(names) if "Tops" in n)
    # 袖を切り、身頃を膨らませ、スカートを広げる
    cut_arm_openings(bm, hb, tops)
    puff_torso(bm, tops)
    flare_skirt(bm, tops)
    bm.to_mesh(body.data)
    bm.free()


# {
#   "責務": {"subdivide_leg_skin": "脚の肌を細分化する"},
#   "処理": ["脚の肌の辺を分割して滑らかにする"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def subdivide_leg_skin(body):
    # 脚の輪郭が角ばらないよう肌の脚だけ細分化
    bm = bmesh.new()
    bm.from_mesh(body.data)
    # 膝下から上の肌の辺だけを分割する
    sk_i = next(i for i, m in enumerate(body.data.materials) if "Body_00_SKIN" in m.name)
    le = [e for e in bm.edges if all(0.1 < v.co.z < 0.93 for v in e.verts)
          and all(f.material_index == sk_i for f in e.link_faces)]
    bmesh.ops.subdivide_edges(bm, edges=le, cuts=1, use_grid_fill=True, smooth=0.8)
    bm.to_mesh(body.data)
    bm.free()


# ===== 脚 =====
# {
#   "責務": {"shape_legs": "脚の形を整える"},
#   "処理": ["細分化する", "加工前の高さを rest_z に残す", "肉付きを付ける"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def shape_legs(body):
    subdivide_leg_skin(body)
    # 加工前の高さを頂点属性に残す (靴下やあご下の影の境目に使う)
    at = body.data.attributes.new("rest_z", "FLOAT", "POINT")
    at.data.foreach_set("value", [v.co.z for v in body.data.vertices])
    sculpt_legs(body)


# ===== テクスチャ一式 =====
# {
#   "責務": {"img_named": "指定の名前の材質が使う画像を返す"},
#   "処理": ["材質名に一致する材質の画像を取り出す"],
#   "引数": {"o": "オブジェクト", "key": "材質名の一部"},
#   "戻り値": {"image": "画像。無ければ None"}
# }
def img_named(o, key):
    for m in o.data.materials:
        if key in m.name:
            return tex_of(m)


# {
#   "責務": {"ear_textures": "猫耳の内側と外側の画像を作る"},
#   "処理": ["髪の画像を明るさの階調で塗り替える"],
#   "引数": {"hair": "髪のオブジェクト"},
#   "戻り値": {"ear_in": "内側の画像", "ear_out": "外側の画像"}
# }
def ear_textures(hair):
    # 髪の絵を元に、桃色と濃い紫の階調にする
    ear_in = get_px(img_named(hair, "HAIR_02"))
    ear_in[..., :3] = ramp(luma(ear_in), [(0.75, (232, 148, 180)), (0.97, (255, 210, 226))])
    ear_in = new_img("ear_inner", ear_in)
    ear_out = get_px(img_named(hair, "HAIR_01"))
    ear_out[..., :3] = ramp(luma(ear_out), [(0.05, (62, 46, 76)), (0.35, (102, 80, 120))])
    ear_out = new_img("ear_outer", ear_out)
    return ear_in, ear_out


# {
#   "責務": {"maid_textures": "メイド用のテクスチャを一式作る"},
#   "処理": ["服・肌・靴・瞳・髪・顔・目の線・猫耳の順に塗る"],
#   "引数": {"body": "体のメッシュ", "face": "顔のメッシュ", "hair": "髪のオブジェクト"},
#   "戻り値": {"tex": "用途名 → 画像"}
# }
def maid_textures(body, face, hair):
    tex = {}
    # 部品ごとに塗り直した画像を作る
    tex["one"] = new_img("onepiece_maid", paint_onepiece(get_px(img_named(body, "Tops"))))
    tex["skin"] = new_img("body_maid", paint_body_tex(get_px(img_named(body, "Body_00_SKIN"))))
    tex["shoe"] = new_img("shoes_maid", paint_shoes(get_px(img_named(body, "Shoes"))))
    tex["iris"] = new_img("iris_aqua", paint_iris(get_px(img_named(face, "EyeIris"))))
    tex["hair"] = new_img("hair_lav", paint_hair(get_px(img_named(hair, "HAIR_01"))))
    tex["face"] = new_img("face_clear", paint_face(get_px(img_named(face, "Face_00_SKIN"))))
    tex["liner"] = new_img("eyeline_upper", paint_eyeline(get_px(img_named(face, "Eyeline"))))
    tex["ear_in"], tex["ear_out"] = ear_textures(hair)
    return tex


# ===== 材質の割り当て =====
# {
#   "責務": {"face_part_material": "顔と頭の部品の材質を名前で選んで作る"},
#   "処理": ["肌・瞳・眉・まつ毛などに応じた設定で toon を呼ぶ"],
#   "引数": {"n": "材質名", "img": "元の画像", "tex": "塗った画像の一覧"},
#   "戻り値": {"material": "材質"}
# }
def face_part_material(n, img, tex):
    """顔の部品 (肌・瞳・眉・まつ毛など) の材質を名前で選んで作る。"""
    if "Face_00_SKIN" in n:
        return toon(n, img if RAW else tex["face"], shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    if "EyeIris" in n:
        return toon(n, tex["iris"], shadow=(0.85, 0.8, 0.9), ao=0, alpha="BLEND")
    if "Brow" in n:
        return toon(n, img, tint=lin((184, 148, 222)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
    if "Eyelash" in n:
        return toon(n, img, tint=lin((96, 54, 112)), ao=0, alpha="BLEND", shadow=(1, 1, 1))
    if "Eyeline" in n:
        return toon(n, img if RAW else tex["liner"], tint=lin((100, 58, 110)), ao=0, alpha="BLEND",
                    shadow=(1, 1, 1))
    if "Highlight" in n or "Extra" in n:
        return toon(n, img, ao=0, alpha="BLEND", shadow=(1, 1, 1))
    return toon(n, img, ao=0, shadow=(1, 1, 1), cull=True)


# {
#   "責務": {"apply_body_face_materials": "体と顔の材質を差し替える"},
#   "処理": ["服・肌・靴を作る", "残りは顔の部品として作る"],
#   "引数": {"body": "体", "face": "顔", "tex": "塗った画像の一覧"},
#   "戻り値": []
# }
def apply_body_face_materials(body, face, tex):
    for o in (body, face):
        for i, m in enumerate(o.data.materials):
            n = m.name
            img = tex_of(m)
            # 服・体の肌・靴はここで作り、残りは顔の部品として名前で選ぶ
            if "Tops" in n:
                nm = toon(n, tex["one"], shadow=(0.66, 0.52, 0.76), rim=0.1)
            elif "Body_00_SKIN" in n:
                nm = toon(n, tex["skin"], shadow=(0.82, 0.55, 0.55), lit_range=(-0.05, 0.4),
                          neck=chin_z(face))
            elif "Shoes" in n:
                nm = toon(n, tex["shoe"], gloss=0.5)
            elif "HairBack" in n:
                continue
            else:
                nm = face_part_material(n, img, tex)
            o.data.materials[i] = nm


# {
#   "責務": {"apply_hair_materials": "髪と猫耳の材質を設定する"},
#   "処理": ["髪・耳の内側・耳の外側を作る"],
#   "引数": {"hair": "髪", "head": "頭の骨の位置", "tex": "塗った画像の一覧"},
#   "戻り値": []
# }
def apply_hair_materials(hair, head, tex):
    # 髪は天使の輪を付け、猫耳の内側と外側は別の材質にする
    main = toon("hair", tex["hair"], shadow=(0.72, 0.58, 0.84), rim=0.3, hair_z=head.z + 0.175)
    hair.data.materials[0] = main
    hair.data.materials[1] = toon("ear_in", tex["ear_in"])
    hair.data.materials.append(toon("ear_out", tex["ear_out"], rim=0.4))


# ===== 髪の追従 =====
# {
#   "責務": {"attach_head_hair": "髪を頭の骨に追従させる"},
#   "処理": ["頂点グループを頭だけにしてアーマチュアを付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "髪のオブジェクト"},
#   "戻り値": []
# }
def attach_head_hair(arm, hair):
    # 髪は頭の骨に追従
    hair.parent = arm
    vg = hair.vertex_groups.get("J_Bip_C_Head") or hair.vertex_groups.new(name="J_Bip_C_Head")
    # 頂点グループは頭の骨だけにする
    for g in list(hair.vertex_groups):
        if g != vg:
            hair.vertex_groups.remove(g)
    vg = hair.vertex_groups["J_Bip_C_Head"]
    vg.add(range(len(hair.data.vertices)), 1.0, "REPLACE")
    hair.modifiers.new("arm", "ARMATURE").object = arm


# ===== 目を大きく =====
# {
#   "責務": {"enlarge_eye_area": "片目とその周りの肌を大きくする"},
#   "処理": ["中心からの距離で弱めながら全シェイプキーを拡大する"],
#   "引数": {"face": "顔", "s_": "左右の符号", "c": "瞳の中心", "skipv": "動かさない頂点"},
#   "戻り値": []
# }
def enlarge_eye_area(face, s_, c, skipv):
    keys = face.data.shape_keys.key_blocks
    for k in keys:
        for i in range(len(face.data.vertices)):
            b = keys[0].data[i].co
            # 眉と口、反対側、顔の後ろは動かさない
            if i in skipv or b.x * s_ <= 0 or b.y < 0.03:
                continue
            r = math.hypot((b.x - c.x) / 1.2, b.z - c.z)
            t = max(0.0, min(1.0, (r - 0.024) / 0.022))
            w = 1 - t * t * (3 - 2 * t)                          # 瞳の中心から離れるほど弱める
            if w <= 0:
                continue
            # 瞳の中心から外へ広げる
            co = k.data[i].co
            co.x += (co.x - c.x) * 0.13 * w
            co.z += (co.z - c.z) * 0.16 * w
            if EYE != "a":
                co.z += (co.z - c.z) * 0.14 * w                  # 縦に大きく
                co.z -= (co.x - c.x) * s_ * 0.13 * w             # 目尻を下げる
                co.z -= 0.0025 * w                               # 少し下げて幼い配置に


# ===== 瞳の拡大 =====
# {
#   "責務": {"enlarge_iris": "片目の瞳をさらに大きくする"},
#   "処理": ["中心から拡大する"],
#   "引数": {"face": "顔", "s_": "左右の符号", "c": "瞳の中心", "iv": "瞳の頂点"},
#   "戻り値": []
# }
def enlarge_iris(face, s_, c, iv):
    keys = face.data.shape_keys.key_blocks
    for k in keys:
        for i in iv:
            if keys[0].data[i].co.x * s_ > 0:
                co = k.data[i].co
                co.x = c.x + (co.x - c.x) * 1.10
                co.z = c.z - 0.0025 + (co.z - c.z + 0.0025) * 1.10


# ===== 両目 =====
# {
#   "責務": {"enlarge_eyes": "目を一回り大きくする"},
#   "処理": ["瞳と動かさない頂点を集める", "左右ごとに拡大する"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": []
# }
def enlarge_eyes(face):
    # 目を一回り大きく (周りの肌ごと、全シェイプキーに同じ変形)
    # ii: 瞳の材質番号、skipv: 眉と口の頂点 (動かさない)
    ii = next(i for i, m in enumerate(face.data.materials) if "EyeIris" in m.name)
    skip = {i for i, m in enumerate(face.data.materials) if "Brow" in m.name or "Mouth" in m.name}
    skipv = {v for p in face.data.polygons if p.material_index in skip for v in p.vertices}
    iv = {v for p in face.data.polygons if p.material_index == ii for v in p.vertices}
    keys = face.data.shape_keys.key_blocks
    # 素の顔 (RAW) を使うときは変えない
    for s_ in (() if RAW else (1, -1)):
        q = [keys[0].data[i].co for i in iv if keys[0].data[i].co.x * s_ > 0]
        c = sum(q, Vector()) / len(q)
        enlarge_eye_area(face, s_, c, skipv)
        if EYE == "c":
            enlarge_iris(face, s_, c, iv)


# ===== 眉 =====
# {
#   "責務": {"shape_brows": "眉を細く短くする"},
#   "処理": ["左右ごとに中心へ縮める"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": []
# }
def shape_brows(face):
    # 眉は細く短く (全シェイプキーに同じ変形)
    bi = next(i for i, m in enumerate(face.data.materials) if "Brow" in m.name)
    bv = sorted({v for p in face.data.polygons if p.material_index == bi for v in p.vertices})
    keys = face.data.shape_keys.key_blocks
    for s_ in (() if RAW else (1, -1)):
        # 片側ずつ、中心に向けて縮める
        side = [i for i in bv if keys[0].data[i].co.x * s_ > 0]
        c = sum((keys[0].data[i].co for i in side), Vector()) / len(side)
        for k in keys:
            for i in side:
                co = k.data[i].co
                co.z = c.z + (co.z - c.z) * 0.6 - 0.001
                co.x = c.x + (co.x - c.x) * 0.9


# ===== 表情 =====
# {
#   "責務": {"set_expression": "口角を少し上げた表情にする"},
#   "処理": ["表情キーの値を設定する"],
#   "引数": {"face": "顔のメッシュ"},
#   "戻り値": []
# }
def set_expression(face):
    # 表情: 口は閉じたまま、口角だけ少し上げる (キー番号は targetNames の順)
    keys = face.data.shape_keys.key_blocks
    keys["target_25"].value = 0.0 if RAW else 0.35  # Fcl_MTH_Fun
    keys["target_7"].value = 0.0 if RAW else 0.2    # Fcl_BRW_Joy


# ===== 元の服を外す =====
# {
#   "責務": {"remove_base_clothes": "素体に元から入っている服と靴の面を取り除く (衣装は outfits が寸法から作る)"},
#   "処理": ["服と靴の材質の面を選ぶ", "面を削除する"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def remove_base_clothes(body):
    worn = {i for i, m in enumerate(body.data.materials) if "Tops" in m.name or "Shoes" in m.name}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(bm, context="FACES", geom=[f for f in bm.faces if f.material_index in worn])
    bm.to_mesh(body.data)
    bm.free()


# ===== 服を着せる =====
# {
#   "責務": {"dress_body": "下着と服を着せる"},
#   "処理": ["下着を着せる", "素体の服を取り除く", "メイド服を outfits で作る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "body": "体", "head": "頭の骨の位置", "hair": "髪", "off": "髪の移植量"},
#   "戻り値": []
# }
def dress_body(arm, body, head, hair, off):
    add_underwear(arm, body)
    remove_base_clothes(body)
    import outfits                                                      # 服はコレクション outfit_maid にまとめる
    outfits.build_outfit("maid", outfits.Ctx(sys.modules[__name__], arm, body, head, hair, off))


# ===== 顔の仕上げ =====
# {
#   "責務": {"finish_face": "顔の形を仕上げる"},
#   "処理": ["素顔は口だけ小さくする", "改造顔は口・輪郭・横髪・輪郭線・まつ毛を整える"],
#   "引数": {"face": "顔", "hair": "髪"},
#   "戻り値": []
# }
def finish_face(face, hair):
    if RAW:
        shape_mouth(face, shrink=MOUTH_SHRINK, lift=0.0)     # 依頼者指定: 口は少し小さく (顔の他の形は素のまま)
        return
    # 口、輪郭、横髪、あごの線、まつ毛の順に整える
    shape_mouth(face)
    shape_jaw(face)
    open_side_hair(hair, face)
    add_jawline(face, 0.0009)
    LASH_TEX.update({i: tex_of(m) for i, m in enumerate(face.data.materials)
                     if "Eyeline" in m.name or "Eyelash" in m.name})
    add_lashes(face)


# ===== 頭の髪 =====
# {
#   "責務": {"build_head_hair": "頭の髪を作る"},
#   "処理": ["材質を付ける", "ツインテールの形にする", "頭に付けて maid_hair の房に差し替える"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "移植した髪", "face": "顔", "body": "体", "head": "頭の骨の位置", "off": "髪の移植量", "tex": "塗った画像の一覧"},
#   "戻り値": {"tails": "長い髪のオブジェクト"}
# }
def build_head_hair(arm, hair, face, body, head, off, tex):
    apply_hair_materials(hair, head, tex)
    shape_hair(hair, off)
    attach_head_hair(arm, hair)
    sys.path.insert(0, ROOT)
    import maid_hair                                                    # 髪は maid_hair.py の房に差し替える
    return maid_hair.build(sys.modules[__name__], arm, hair, face, body, head)


# ===== 全体の組み立て =====
# {
#   "責務": {"build": "メイドのキャラクター全体を組み立てる"},
#   "処理": ["土台を読み服と脚を加工する", "材質と髪を作る", "目・眉・表情・胸を整える", "服を着せて顔を仕上げる", "ポーズと髪と小物を仕上げる"],
#   "引数": {},
#   "戻り値": {"arm": "アーマチュアオブジェクト"}
# }
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm, face, body, hair, off = load_bases()
    # 元の服と脚の形を直す
    reshape_base_clothes(body)
    shape_legs(body)
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    # 絵を塗り直して材質を差し替え、髪を作る
    tex = maid_textures(body, face, hair)
    apply_body_face_materials(body, face, tex)
    back_hair = build_head_hair(arm, hair, face, body, head, off, tex)
    # 目・眉・表情・胸を整えてから服を着せる
    enlarge_eyes(face)
    shape_brows(face)
    set_expression(face)
    enlarge_bust(body)
    dress_body(arm, body, head, hair, off)
    # 輪郭線、顔の仕上げ、ポーズ、小物の順
    add_outline(body, 0.00105)
    finish_face(face, hair)
    add_outline(hair, 0.0009)
    add_outline(back_hair, 0.0009)
    pose(arm)
    import maid_hair
    maid_hair.finish(sys.modules[__name__], arm)
    props(arm)
    return arm


# ===== 塊に分ける =====
# {
#   "責務": {"components": "メッシュをつながった塊に分ける"},
#   "処理": ["同じ位置の頂点と辺でつながる頂点をまとめる"],
#   "引数": {"me": "メッシュ"},
#   "戻り値": {"components": "頂点番号の一覧の一覧"}
# }
def components(me):
    par = list(range(len(me.vertices)))

    # {
    #   "責務": {"fd": "頂点が属する塊の代表番号を返す"},
    #   "処理": ["親をたどりながら経路を縮める"],
    #   "引数": {"i": "頂点番号"},
    #   "戻り値": {"i": "代表番号"}
    # }
    def fd(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    # 同じ位置の頂点は同じ塊にする
    seen = {}
    for v in me.vertices:
        k = tuple(round(c, 5) for c in v.co)
        if k in seen:
            par[fd(v.index)] = fd(seen[k])
        else:
            seen[k] = v.index
    # 辺でつながる頂点もまとめる
    for e in me.edges:
        par[fd(e.vertices[0])] = fd(e.vertices[1])
    comp = {}
    for v in me.vertices:
        comp.setdefault(fd(v.index), []).append(v.index)
    return list(comp.values())


# ===== 脚の形 =====
# {
#   "責務": {"leg_centers": "高さごとの脚の断面の中心を測る"},
#   "処理": ["左右ごとに範囲の中央を取る"],
#   "引数": {"legs": "脚の頂点", "zs": "測る高さ"},
#   "戻り値": {"centers": "符号 → (x の一覧, y の一覧)"}
# }
def leg_centers(legs, zs):
    centers = {}
    for s_ in (1, -1):
        cx, cy = [], []
        for z in zs:
            q = [v.co for v in legs if v.co.x * s_ > 0 and abs(v.co.z - z) < 0.025]
            cx.append((min(c.x for c in q) + max(c.x for c in q)) / 2)
            cy.append((min(c.y for c in q) + max(c.y for c in q)) / 2)
        centers[s_] = (cx, cy)
    return centers


# {
#   "責務": {"sculpt_legs": "太ももから足首の肉付きを整える"},
#   "処理": ["脚の中心を測る", "断面の倍率を掛け膝と脛の凹凸を足す"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def sculpt_legs(body):
    """太ももの肉付き、膝のくびれ、ふくらはぎのふくらみを高さごとの断面で付ける"""
    me = body.data
    skin = {v for p in me.polygons if "Body_00_SKIN" in me.materials[p.material_index].name for v in p.vertices}
    legs = [me.vertices[i] for i in skin if me.vertices[i].co.z < 0.93]
    zs = np.linspace(0.14, 0.93, 40)
    # 高さ40段で、左右の脚の中心を求める
    centers = leg_centers(legs, zs)
    # 腿から膝へはなだらかに細くする (膝の上をくびれさせない)
    prof_z = [0.15, 0.21, 0.30, 0.43, 0.49, 0.545, 0.59, 0.65, 0.74, 0.84, 0.93]
    wide = [1.0, 0.91, 0.94, 1.03, 1.04, 1.05, 1.07, 1.11, 1.13, 1.10, 1.0]
    deep = [1.0, 0.93, 0.95, 1.02, 1.02, 1.02, 1.04, 1.06, 1.08, 1.06, 1.0]
    gauss = lambda z, m, w: math.exp(-((z - m) / w) ** 2)
    # 中心からの距離を、高さごとの倍率で変える
    for v in me.vertices:
        z = v.co.z
        if v.index not in skin or not 0.14 < z < 0.93:
            continue
        s_ = 1 if v.co.x > 0 else -1
        cx = float(np.interp(z, zs, centers[s_][0]))
        cy = float(np.interp(z, zs, centers[s_][1]))
        dx, dy = v.co.x - cx, v.co.y - cy
        x = cx + dx * float(np.interp(z, prof_z, wide))
        y = cy + dy * float(np.interp(z, prof_z, deep))
        back = min(1.0, max(0.0, -dy / 0.03))
        front = min(1.0, max(0.0, dy / 0.03))
        # 前後に少し出して、ふくらはぎと膝の形を作る
        # ふくらはぎは後ろへ、膝は前へ少し出す
        y += -0.008 * gauss(z, 0.455, 0.085) * back + 0.004 * gauss(z, 0.585, 0.03) * front
        x += s_ * 0.003 * gauss(z, 0.45, 0.08) * (1 if dx * s_ > 0 else 0)
        v.co.x = s_ * max(x * s_, 0.003)
        v.co.y = y


BUST = 0.030          # 胸の前への盛り (m)。元絵のシルエットに合わせる


# ===== 胸の形 =====
# {
#   "責務": {"enlarge_bust": "服を着せる前に胸の前側を盛る"},
#   "処理": ["胸の範囲の頂点を滑らかな減衰で前へ出す"],
#   "引数": {"body": "体のメッシュ"},
#   "戻り値": []
# }
def enlarge_bust(body):
    """服を着せる前に胸の前側を盛る (飾りは後から面に沿って置かれるので追従する)。"""
    # {
    #   "責務": {"fall": "中心から離れるほど 0 になる重みを返す"},
    #   "処理": ["0..1 に切って (1-t^2)^2 を計算する"],
    #   "引数": {"t": "正規化した距離"},
    #   "戻り値": {"weight": "重み"}
    # }
    def fall(t):
        t = min(max(t, 0.0), 1.0)
        return (1 - t * t) ** 2

    # 胸の中心からの距離で重みを付けて、前へ出す
    for v in body.data.vertices:
        co = v.co
        if co.y <= 0.0 or abs(co.x) > 0.16:
            continue
        ex = (abs(co.x) - 0.052) / 0.078
        ez = (co.z - 1.255) / (0.062 if co.z < 1.255 else 0.10)
        k = fall(math.sqrt(ex * ex + ez * ez)) * min(co.y / 0.04, 1.0)
        co.y += BUST * k
        co.x += math.copysign(0.006 * k, co.x)
        co.z -= 0.006 * k


# ===== 後ろ髪の移植 =====
# {
#   "責務": {"load_back_hair": "別の土台の後ろ髪を頭の位置に合わせて読み込む"},
#   "処理": ["髪に移動を焼き込んで他を消す"],
#   "引数": {"head": "頭の骨の位置"},
#   "戻り値": {"hair": "髪のオブジェクト"}
# }
def load_back_hair(head):
    S = import_vrm("Sendagaya_Shino")
    sarm, hair = S["Armature"], S["Hair001"]
    shead = sarm.matrix_world @ sarm.data.bones["J_Bip_C_Head"].head_local
    # 世界座標の形にしてから、頭の位置の差だけ移動する
    mw = hair.matrix_world.copy()
    hair.parent = None
    hair.modifiers.clear()
    hair.matrix_world = Matrix.Identity(4)
    hair.data.transform(mw)
    hair.data.transform(Matrix.Translation(head - shead))
    for o in S["_all"]:
        try:
            if o != hair:
                bpy.data.objects.remove(o)
        except ReferenceError:
            pass
    return hair


# ===== 後ろ髪の整理 =====
# {
#   "責務": {"trim_back_hair": "後ろ髪の長い塊だけ残して細分化する"},
#   "処理": ["下まで伸びる後ろ側の塊を選ぶ", "他を消して長い辺を分割する"],
#   "引数": {"me": "髪のメッシュ", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def trim_back_hair(me, head):
    # 首より下まで伸びる後ろ側の塊だけ残し、長い辺を細分化する
    keep = set()
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        if min(p.z for p in co) - head.z < -0.12 and (min(p.y for p in co) + max(p.y for p in co)) / 2 < head.y - 0.005:
            keep |= set(c)
    # 残さない頂点を消して、縦に長い辺を分割する
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in keep], context="VERTS")
    long_e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.018]
    bmesh.ops.subdivide_edges(bm, edges=long_e, cuts=3, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()


# ===== 後ろ髪の波 =====
# {
#   "責務": {"wave_back_hair": "後ろ髪を伸ばして波打たせる"},
#   "処理": ["塊ごとに乱数で長さ・波・広がりを決める", "服より後ろを通す"],
#   "引数": {"me": "髪のメッシュ", "z_h": "頭の高さ"},
#   "戻り値": []
# }
def wave_back_hair(me, z_h):
    rnd = random.Random(11)
    z0 = z_h - 0.02                                   # ここより下を伸ばす
    for c in components(me):
        # 塊ごとに伸びる量と波を変える
        K, ph, amp = rnd.uniform(1.8, 2.45), rnd.uniform(0, 6.3), rnd.uniform(0.02, 0.045)
        jit = rnd.uniform(-0.035, 0.0)
        fan = rnd.uniform(0.3, 0.9)
        for i in c:
            v = me.vertices[i]
            d = v.co.z - z0
            # 基準の高さより下だけを伸ばして波打たせる
            if d >= 0:
                continue
            t = min(1.0, -d / 0.34)
            z = z0 + d * (1 + (K - 1) * min(1.0, t * 1.5))
            x = v.co.x * (1 + fan * t) + amp * math.sin(t * 9 + ph) * t
            # 服とスカートより後ろを通す
            ymax = float(np.interp(z, [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45],
                                   [-0.27, -0.29, -0.23, -0.15, -0.13, -0.12, -0.06]))
            y = min(v.co.y - 0.02 * t, ymax + jit * t + amp * 0.6 * math.sin(t * 7 + ph) * t)
            v.co = (x, y, z)


# ===== 後ろ髪の仕上げ =====
# {
#   "責務": {"finish_back_hair": "後ろ髪の材質と追従を設定する"},
#   "処理": ["藤色の材質にする", "頭の骨に付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "後ろ髪"},
#   "戻り値": []
# }
def finish_back_hair(arm, hair):
    me = hair.data
    img = new_img("back_hair_lav", paint_hair(get_px(tex_of(me.materials[0]))))
    m = toon("back_hair", img, shadow=(0.70, 0.56, 0.82), rim=0.3)
    for i in range(len(me.materials)):
        me.materials[i] = m
    if hair.name not in bpy.context.collection.all_objects:
        bpy.context.collection.objects.link(hair)
    hair.name = "back_hair"
    # 頭の骨だけに追従させる
    for g in list(hair.vertex_groups):
        hair.vertex_groups.remove(g)
    hair.vertex_groups.new(name="J_Bip_C_Head").add(range(len(me.vertices)), 1.0, "REPLACE")
    hair.parent = arm
    hair.modifiers.new("arm", "ARMATURE").object = arm


# ===== 後ろ髪一式 =====
# {
#   "責務": {"back_hair_object": "別の土台の後ろ髪を移植して腰まで伸ばす"},
#   "処理": ["読み込む", "長い塊を残す", "波打たせて仕上げる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "head": "頭の骨の位置"},
#   "戻り値": {"hair": "後ろ髪のオブジェクト"}
# }
def back_hair_object(arm, head):
    """Sendagaya_Shino の後ろ髪を移植して腰まで伸ばし、波打たせる"""
    hair = load_back_hair(head)
    trim_back_hair(hair.data, head)
    wave_back_hair(hair.data, head.z)
    finish_back_hair(arm, hair)
    return hair


# ===== ツインテールの判定 =====
# {
#   "責務": {"tail_side": "塊がツインテールかを判定する"},
#   "処理": ["下端の高さと左右の位置を調べる"],
#   "引数": {"me": "髪のメッシュ", "c": "塊の頂点番号", "zH": "髪の移植の高さ"},
#   "戻り値": {"side": "1 か -1。違えば 0"}
# }
def tail_side(me, c, zH):
    """塊 c がツインテールなら左右の符号、違えば 0。"""
    co = [me.vertices[i].co for i in c]
    zmin = min(p.z for p in co) - zH
    cx = (min(p.x for p in co) + max(p.x for p in co)) / 2
    if zmin < 1.385 and abs(cx) > 0.09:
        return 1 if cx > 0 else -1
    return 0


# ===== 塊の分類 =====
# {
#   "責務": {"classify_hair": "髪の塊をツインテールと猫耳に分ける"},
#   "処理": ["高さと左右位置で分類する"],
#   "引数": {"me": "髪のメッシュ", "zH": "移植の高さ"},
#   "戻り値": {"tails": "(塊, 符号) の一覧", "ears": "(頂点集合, 符号) の一覧"}
# }
def classify_hair(me, zH):
    tails, ears = [], []
    for c in components(me):
        co = [me.vertices[i].co for i in c]
        zmax = max(p.z for p in co) - zH
        cx = (min(p.x for p in co) + max(p.x for p in co)) / 2
        s = tail_side(me, c, zH)
        if s:
            tails.append((c, s))
        elif zmax > 1.6615:
            ears.append((set(c), 1 if cx > 0 else -1))
    return tails, ears


# ===== 猫耳 =====
# {
#   "責務": {"shape_cat_ears": "猫耳を濃色にして大きくする"},
#   "処理": ["耳の面の材質番号を変える", "根元を中心に拡大する"],
#   "引数": {"me": "髪のメッシュ", "ears": "猫耳の塊", "off": "髪の移植量"},
#   "戻り値": []
# }
def shape_cat_ears(me, ears, off):
    # 猫耳を濃色の材質にして根元を中心に大きくする
    zH = off.z
    inner = {v for p in me.polygons if p.material_index == 1 for v in p.vertices}
    earset = set()
    for c, s in ears:
        earset |= c
    for p in me.polygons:
        if p.material_index == 0 and p.vertices[0] in earset:
            p.material_index = 2
    # 左右それぞれ、根元を中心に 1.22 倍にする
    for s in (1, -1):
        vs = [i for i in earset | inner if me.vertices[i].co.x * s > 0]
        base = Vector((s * 0.07, off.y + 0.0, 1.61 + zH))
        for i in vs:
            v = me.vertices[i]
            v.co = base + (v.co - base) * 1.22 + Vector((s * 0.004, 0, 0.004))


# ===== 房の細分化 =====
# {
#   "責務": {"subdivide_tails": "ツインテールの長い辺を細分化する"},
#   "処理": ["塊ごとに辺を分割する"],
#   "引数": {"me": "髪のメッシュ", "tails": "ツインテールの塊"},
#   "戻り値": []
# }
def subdivide_tails(me, tails):
    # 長い辺を細分化して滑らかに曲がるようにする
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    groups = [list({f for i in c for f in bm.verts[i].link_faces}) for c, _ in tails]
    for faces in groups:
        edges = list({e for f in faces for e in f.edges})
        long_e = [e for e in edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.018]
        bmesh.ops.subdivide_edges(bm, edges=long_e, cuts=3, use_grid_fill=True)
    bm.verts.ensure_lookup_table()
    bm.to_mesh(me)
    bm.free()


# ===== ツインテールの点の移動 =====
# {
#   "責務": {"deform_tail_point": "ツインテールの1点を長く波打つ形に移す"},
#   "処理": ["結び目より下を伸ばして太らせ、波と広がりを足す"],
#   "引数": {"p": "元の座標", "s": "左右の符号", "zH": "移植の高さ", "K": "長さの倍率", "ph": "波の位相", "spread": "外への広がり", "back": "後ろへの流れ", "amp": "波の大きさ"},
#   "戻り値": {"point": "変形後の座標"}
# }
def deform_tail_point(p, s, zH, K, ph, spread, back, amp):
    tie = Vector((s * 0.095, -0.025, 1.60 + zH))             # 結び目
    d = p - tie
    if d.z > 0:
        return p.copy()
    # 結び目より下の点を、伸ばしながら外と後ろへ流して波打たせる
    t = min(1.0, -d.z / 0.29)
    z = tie.z + d.z * (1 + (K - 1) * min(1.0, t * 1.6)) + 0.16 * max(0.0, t - 0.8) ** 1.3
    fat = 1 + 0.85 * math.sin(min(t * 1.15, 1) * math.pi)
    x = tie.x + d.x * fat + s * (spread * t ** 1.3 + amp * math.sin(t * 8.5 + ph) * t + 0.11 * max(0.0,
            t - 0.72) ** 1.2)
    y = tie.y + d.y * fat - back * t + amp * 1.1 * math.sin(t * 7.0 + ph * 1.7) * t
    return Vector((x, y, z))


# ===== 房の複製 =====
# {
#   "責務": {"wave_tail_copies": "房を複製して別々の波で変形する"},
#   "処理": ["2つ複製する", "元と複製に乱数の形を当てる"],
#   "引数": {"bm": "髪の BMesh", "verts": "房の頂点", "s": "左右の符号", "zH": "移植の高さ", "rnd": "乱数"},
#   "戻り値": []
# }
def wave_tail_copies(bm, verts, s, zH, rnd):
    # 房を2つ複製し、それぞれ違う波で変形して束を重ねる
    faces = list({f for v in verts for f in v.link_faces})
    copies = []
    for extra in range(2):
        d = bmesh.ops.duplicate(bm, geom=faces)
        copies.append([g for g in d["geom"] if isinstance(g, bmesh.types.BMVert)])
    for k, vv in enumerate([verts] + copies):
        K = rnd.uniform(2.0, 3.0) + (0.3 if k else 0)
        ph = rnd.uniform(0, 1.6) + (0 if s > 0 else 0.4) + k * 1.3
        spread = rnd.uniform(0.08, 0.20) + k * 0.04
        back = rnd.uniform(-0.01, 0.07) + (0.04 if k == 1 else -0.015 if k == 2 else 0)
        amp = rnd.uniform(0.065, 0.10)
        for v in vv:
            v.co = deform_tail_point(v.co, s, zH, K, ph, spread, back, amp)


# ===== 全部の房 =====
# {
#   "責務": {"wave_tails": "全てのツインテールの房を変形して増やす"},
#   "処理": ["房を拾い直す", "房ごとに wave_tail_copies を呼ぶ"],
#   "引数": {"me": "髪のメッシュ", "zH": "移植の高さ"},
#   "戻り値": []
# }
def wave_tails(me, zH):
    # 細分化後にもう一度束を拾って変形・複製
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    tails = []
    for c in components(me):
        s = tail_side(me, c, zH)
        if s:
            tails.append(([bm.verts[i] for i in c], s))
    rnd = random.Random(3)
    for verts, s in tails:
        wave_tail_copies(bm, verts, s, zH, rnd)
    bm.to_mesh(me)
    bm.free()
    me.update()


# ===== 髪の形 =====
# {
#   "責務": {"shape_hair": "ツインテールと猫耳の形を作る"},
#   "処理": ["塊を分類する", "猫耳を整える", "房を細分化して波打たせる"],
#   "引数": {"hair": "髪", "off": "髪の移植量"},
#   "戻り値": []
# }
def shape_hair(hair, off):
    """ツインテールを長く波打たせて束を重ねる。猫耳は濃色にして少し大きくする"""
    me = hair.data
    tails, ears = classify_hair(me, off.z)
    shape_cat_ears(me, ears, off)
    subdivide_tails(me, tails)
    wave_tails(me, off.z)


# ===== 表面を探す道具 =====
# {
#   "責務": {"bvh_of": "条件に合う面の当たり判定木を作る"},
#   "処理": ["材質番号と頂点条件で面を選んで BVH にする"],
#   "引数": {"obj": "オブジェクト", "pred": "頂点座標の条件", "mats": "対象の材質番号の集合"},
#   "戻り値": {"tree": "BVHTree"}
# }
def bvh_of(obj, pred=None, mats=None):
    me = obj.data
    vs = [v.co.copy() for v in me.vertices]
    polys = []
    for p in me.polygons:
        if mats is not None and p.material_index not in mats:
            continue
        if pred and not all(pred(vs[i]) for i in p.vertices):
            continue
        polys.append(list(p.vertices))
    return BVHTree.FromPolygons(vs, polys)


# 中心軸へ向かって外からレイを飛ばす
# {
#   "責務": {"surface_radial": "中心軸から指定方位の表面の点を返す"},
#   "処理": ["外から中心へ光線を当てる"],
#   "引数": {"tree": "当たり判定木", "z": "高さ", "th": "方位角", "off_": "表面からの浮き"},
#   "戻り値": {"point": "表面の点", "d": "外向き"}
# }
def surface_radial(tree, z, th, off_=0.0):
    d = Vector((math.sin(th), math.cos(th), 0))
    hit = tree.ray_cast(Vector((0, 0, z)) + d * 0.6, -d)
    if hit[0] is None:
        return Vector((0, 0, z)) + d * 0.1, d
    return hit[0] + d * off_, d


# 胴に当たらなければ、体全体で探す
# {
#   "責務": {"surface_front": "正面から見た胴の表面の点を返す"},
#   "処理": ["胴に光線を当て、外れたら体全体に当てる"],
#   "引数": {"torso": "胴の服の判定", "anyb": "胴全体の判定", "x": "左右の位置", "z": "高さ", "off_": "浮き"},
#   "戻り値": {"point": "座標。当たらなければ None"}
# }
def surface_front(torso, anyb, x, z, off_=0.006):
    hit = torso.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
    if hit[0] is None:
        hit = anyb.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
    if hit[0] is None:
        return None
    return hit[0] + Vector((0, off_, 0))


# ===== 帯の位置 =====
# {
#   "責務": {"band_point": "胴に沿う帯の点を返す"},
#   "処理": ["表面の半径を基準の高さの半径で抑える"],
#   "引数": {"torso": "胴の服の判定", "z": "高さ", "th": "方位角", "o_": "浮き"},
#   "戻り値": {"point": "座標"}
# }
def band_point(torso, z, th, o_):
    """胴に沿う帯。スカート上端の張り出しを拾わないよう半径を抑える"""
    p, d = surface_radial(torso, z, th, 0.0)
    ref, _ = surface_radial(torso, 1.12, th, 0.0)
    r = min(Vector((p.x, p.y, 0)).length, Vector((ref.x, ref.y, 0)).length * 1.08)
    return Vector((0, 0, z)) + d * (r + o_)


# ===== 服の材質 =====
# {
#   "責務": {"dress_materials": "メイド服の部品の材質を用意する"},
#   "処理": ["白・水色・桃色・濃い桃色・青緑を登録する"],
#   "引数": {},
#   "戻り値": {"m": "色名 → 材質"}
# }
def dress_materials():
    return {"white": mat("white", (255, 250, 252), shadow=(0.62, 0.52, 0.80)),
            "blue": mat("blue", (158, 217, 242), shadow=(0.52, 0.55, 0.80), rim=0.1),
            "pink": mat("pink", (250, 134, 176), shadow=(0.62, 0.36, 0.62), rim=0.12),
            "hotpink": mat("hotpink", (240, 112, 154), shadow=(0.70, 0.40, 0.60), gloss=0.8),
            "aqua": mat("aqua", (120, 205, 228), gloss=0.6)}


# ===== コルセット =====
# {
#   "責務": {"dress_corset": "コルセット (腰帯) を作る"},
#   "処理": ["胴に沿う帯と上下の縁を作る", "ハートの飾りを置く"],
#   "引数": {"torso": "胴の服の判定", "anyb": "胴全体の判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_corset(torso, anyb, m):
    # コルセット (胸下〜腰)
    z0, z1 = 1.072, 1.19
    # 胴の周りに帯の面を張る
    nu, nv = 72, 7
    ring = []
    for i in range(nu):
        th = 2 * math.pi * i / nu
        for j in range(nv):
            z = z0 + (z1 - z0) * j / (nv - 1)
            ring.append(band_point(torso, z, th, 0.0065))
    mesh_obj("corset", ring, grid_faces(nu, nv, loop=True), m["blue"])
    # 上下の縁に白い線
    for z in (z0, z1):
        pts = [band_point(torso, z, 2 * math.pi * i / nu, 0.0064) for i in range(nu + 1)]
        tube("corset_edge", pts, 0.0017, m["white"], seg=8, cap=False, line=0)
    # 前に並ぶハートのボタン
    for sx in (-0.036, 0.036):
        for z in (1.155, 1.1):
            p = surface_front(torso, anyb, sx, z, 0.012)
            if p:
                heart("corset_btn", p, Vector((sx * 3, 1, 0)), 0.0105, m["hotpink"])


# ===== 肩ひも =====
# {
#   "責務": {"strap_path": "肩ひもの通り道を求める"},
#   "処理": ["胸下から肩まで表面をたどり肩の上の点を足す"],
#   "引数": {"torso": "胴の服の判定", "anyb": "胴全体の判定", "s": "左右の符号"},
#   "戻り値": {"pts": "点の一覧"}
# }
def strap_path(torso, anyb, s):
    # 胸下から肩の上を回る肩ひもの通り道
    pts = []
    # 前側は胴の表面に沿わせる
    for k in range(16):
        t = k / 15
        z = 1.185 + (1.365 - 1.185) * t
        x = s * (0.052 + 0.022 * t)
        p = surface_front(torso, anyb, x, z, 0.007)
        if p is None:
            continue
        pts.append(p)
    # 肩の上の高さを上からのレイで調べて、背中側へ回す2点を足す
    hit = anyb.ray_cast(Vector((s * 0.076, -0.005, 1.42)), Vector((0, 0, -1)))
    topz = hit[0].z if hit[0] else 1.4
    pts.append(Vector((s * 0.076, pts[-1].y * 0.55, min(topz, 1.41) + 0.004)))
    pts.append(Vector((s * 0.078, -0.005, min(topz, 1.41) + 0.006)))
    return pts


# ===== 肩ひものフリル =====
# {
#   "責務": {"strap_frill": "肩ひもの外側のフリルを作る"},
#   "処理": ["中ほどが広い幅のフリルを付ける"],
#   "引数": {"anyb": "胴全体の判定", "pts": "肩ひもの通り道", "s": "左右の符号"},
#   "戻り値": []
# }
def strap_frill(anyb, pts, s):
    path = [p + Vector((s * 0.011, -0.001, 0)) for p in pts]
    outd = []
    for i in range(len(path)):
        t = i / (len(path) - 1)
        w_ = 0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.05)) ** 0.6 if t < 0.95 else 0.3
        outd.append(Vector((s, 0.0, -0.1)).normalized() * w_)
    frill_taper("strap_frill", path, outd, [Vector((0, 1, 0))] * len(path), 0.026, 13, 0.006,
                mat("frill_w", (244, 236, 250), shadow=(0.62, 0.50, 0.82)), surf=anyb)


# 左右の帯とフリル
# {
#   "責務": {"dress_shoulder_straps": "左右の肩ひもを作る"},
#   "処理": ["帯とフリルを作る"],
#   "引数": {"torso": "胴の服の判定", "anyb": "胴全体の判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_shoulder_straps(torso, anyb, m):
    for s in (1, -1):
        pts = strap_path(torso, anyb, s)
        verts = []
        for i, p in enumerate(pts):
            for dx in (-0.011, 0, 0.011):
                verts.append(p + Vector((dx, 0.001 if dx == 0 else 0, 0)))
        mesh_obj("strap", verts, grid_faces(len(pts), 3), m["blue"])
        strap_frill(anyb, pts, s)


# ===== エプロンの土台 =====
# {
#   "責務": {"apron_point": "スカートの手前のエプロンの点を返す"},
#   "処理": ["正面から光線を当てて少し浮かせる"],
#   "引数": {"skirtb": "スカートの判定", "x": "左右の位置", "z": "高さ", "off_": "浮き"},
#   "戻り値": {"point": "座標"}
# }
def apron_point(skirtb, x, z, off_=0.014):
    hit = skirtb.ray_cast(Vector((x, 0.8, z)), Vector((0, -1, 0)))
    y = hit[0].y if hit[0] is not None else 0.1
    return Vector((x, y + off_, z))


# {
#   "責務": {"apron_half_width": "エプロンの高さごとの半幅を返す"},
#   "処理": ["上は広がり下は丸くすぼめる"],
#   "引数": {"t": "上端からの割合"},
#   "戻り値": {"base": "半幅"}
# }
def apron_half_width(t):
    base = 0.082 + 0.052 * math.sin(min(t * 1.3, 1) * math.pi / 2)
    if t > 0.55:
        base *= math.sqrt(max(0.0, 1 - ((t - 0.55) / 0.5) ** 2))
    return base


# {
#   "責務": {"apron_grid": "エプロンの格子点を作る"},
#   "処理": ["スカートの手前に点を置き縦方向の凸凹をならす"],
#   "引数": {"skirtb": "スカートの判定", "nu": "列数", "nv": "行数"},
#   "戻り値": {"grid": "点の二次元一覧"}
# }
def apron_grid(skirtb, nu, nv):
    ztop, zbot = 1.072, 0.80
    grid = [[None] * nv for _ in range(nu)]
    for i in range(nu):
        # 横は -1..1、縦は上から下へ。下の辺は中央を少し下げる
        q = i / (nu - 1) * 2 - 1
        for j in range(nv):
            t = j / (nv - 1)
            x = q * apron_half_width(t)
            z = ztop + (zbot - ztop) * t - 0.012 * (1 - q * q) * t
            grid[i][j] = apron_point(skirtb, x, z)
    # 縦方向に凸凹をならす
    for _ in range(3):
        for i in range(nu):
            for j in range(1, nv - 1):
                y = (grid[i][j - 1].y + grid[i][j + 1].y) / 2
                grid[i][j].y = max(grid[i][j].y, y)
    return grid


# ===== エプロンの縁 =====
# {
#   "責務": {"apron_trim": "エプロンの縁のフリルと線を作る"},
#   "処理": ["外周の点に沿って付ける"],
#   "引数": {"grid": "エプロンの格子点", "nu": "列数", "nv": "行数", "white": "白の材質"},
#   "戻り値": []
# }
def apron_trim(grid, nu, nv, white):
    # 左辺・下辺・右辺をつないだ線に、フリルとレースの線を付ける
    border = [grid[0][j] for j in range(1, nv)] + [grid[i][nv - 1] for i in range(1,
            nu)] + [grid[nu - 1][j] for j in range(nv - 2, 0, -1)]
    cen = Vector((0, 0, 0.99))
    outd = []
    for p in border:
        d = Vector((p.x, 0, (p.z - cen.z) * 0.9)).normalized()
        outd.append(d)
    frill("apron_frill", [p + Vector((0, 0.002, 0)) for p in border], outd, [Vector((0, 1, 0))] * len(border),
          0.04, 30, 0.009, white)
    tube("apron_line", [p + Vector((0, 0.004, 0)) for p in border], 0.0022, mat("lace", (232, 206, 232)),
         seg=6, line=0)


# ===== エプロン =====
# {
#   "責務": {"dress_apron": "エプロンを作る"},
#   "処理": ["布を作る", "縁飾りを付ける", "ハートを置く"],
#   "引数": {"skirtb": "スカートの判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_apron(skirtb, m):
    nu, nv = 25, 22
    grid = apron_grid(skirtb, nu, nv)
    verts = [grid[i][j] for i in range(nu) for j in range(nv)]
    mesh_obj("apron", verts, grid_faces(nu, nv), m["white"])
    apron_trim(grid, nu, nv, m["white"])
    p = apron_point(skirtb, 0.066, 1.012, 0.03)
    heart("apron_heart", p, Vector((0.25, 1, 0.05)), 0.033, m["hotpink"], roll=0.12)


# ===== 胸元 =====
# {
#   "責務": {"dress_chest_ribbon": "胸元の大きなリボンとボタンを作る"},
#   "処理": ["リボンを置く", "ハート形のボタンを並べる"],
#   "引数": {"torso": "胴の服の判定", "anyb": "胴全体の判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_chest_ribbon(torso, anyb, m):
    # 胸元の大きなリボンとボタン
    p = surface_front(torso, anyb, 0, 1.372, 0.02)
    bow("neck_bow", p, Vector((0, 1, 0.18)), 0.075, m["pink"], tail=1.05, heart_m=m["hotpink"])
    for z in (1.272, 1.235, 1.208):
        q = surface_front(torso, anyb, 0, z, 0.007)
        if q:
            heart("button", q, Vector((0, 1, 0)), 0.0065, m["aqua"])


# ===== 背中 =====
# {
#   "責務": {"dress_back_ribbon": "背中の大きなリボンを作る"},
#   "処理": ["背面の表面にリボンを置く"],
#   "引数": {"torso": "胴の服の判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_back_ribbon(torso, m):
    p, d = surface_radial(torso, 1.07, math.pi, 0.03)
    bow("back_bow", p, Vector((0, -1, 0)), 0.14, m["white"], tail=1.3)


# ===== スカートの裾を測る =====
# {
#   "責務": {"skirt_hem": "方位ごとのスカート裾の高さと半径を測る"},
#   "処理": ["扇形ごとに最下部を調べる", "前後の平均でならす"],
#   "引数": {"body": "体", "tops": "服の材質番号", "nseg": "方位の分割数"},
#   "戻り値": {"hem": "(高さ, 半径) の一覧"}
# }
def skirt_hem(body, tops, nseg):
    """方位ごとのスカート裾の (高さ, 半径) を測ってならす。"""
    # 服の面のうち、裾の高さ帯にある頂点
    me = body.data
    hv = [me.vertices[k].co for k in {k for p in me.polygons if p.material_index in tops for k in p.vertices}]
    hv = [c for c in hv if c.z < 0.95 and abs(c.x) < 0.45]
    hem = []
    # 方位ごとに、いちばん低い高さとその半径を取る
    for i in range(nseg):
        th = 2 * math.pi * i / nseg
        sec = [c for c in hv if abs(math.remainder(math.atan2(c.x, c.y) - th, 2 * math.pi)) < 0.3]
        zmin = min(c.z for c in sec)
        low = [c for c in sec if c.z < zmin + 0.035]
        hem.append((zmin, max(math.hypot(c.x, c.y) for c in low)))
    # 隣の方位と平均してならす
    for _ in range(4):
        hem = [tuple((hem[i - 1][k] + 2 * hem[i][k] + hem[(i + 1) % nseg][k]) / 4 for k in (0,
                1)) for i in range(nseg)]
    return hem


# ===== ペチコートの1列 =====
# {
#   "責務": {"petticoat_column": "ペチコートの縦1列の点を作る"},
#   "処理": ["腰から裾へ補間し表のスカートより内側に抑える"],
#   "引数": {"skirtb": "スカートの判定", "torso": "胴の服の判定", "th": "方位角", "r": "裾の半径", "zt": "上端の高さ", "zb": "下端の高さ", "nvp": "段数"},
#   "戻り値": {"column": "点の一覧"}
# }
def petticoat_column(skirtb, torso, th, r, zt, zb, nvp):
    # 腰から裾へ下る縦1列の点
    d = Vector((math.sin(th), math.cos(th), 0))
    rt = math.hypot(*surface_radial(torso, 1.085, th)[0].xy) * 0.96
    rb = r * 0.88
    wave = math.sin(th * 24)
    column = []
    for j in range(nvp):
        t = j / (nvp - 1)
        zc = zt + (zb - zt) * t
        rr = rt + (rb - rt) * t ** 1.15 + 0.006 * wave * t
        for dz in (-0.03, 0.0, 0.03):  # 表のスカートより必ず内側
            hit = skirtb.ray_cast(Vector((0, 0, zc + dz)), d)
            if hit[0] is not None and j > 0:
                rr = min(rr, max(math.hypot(hit[0].x, hit[0].y) - 0.014, rt * 0.9))
        column.append(d * rr + Vector((0, 0, zc)))
    return column


# ===== ペチコート =====
# {
#   "責務": {"dress_petticoat": "内側の白いペチコートと裾フリルを作る"},
#   "処理": ["裾を測る", "列を並べて面を張る", "下端にフリルを付ける"],
#   "引数": {"body": "体", "tops": "服の材質番号", "torso": "胴の服の判定", "skirtb": "スカートの判定", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_petticoat(body, tops, torso, skirtb, m):
    # 前開きから脚の付け根が見えないように、内側に白いペチコートを重ねる
    nseg = 96
    hem = skirt_hem(body, tops, nseg)
    zb = float(np.median([h[0] for h in hem])) + 0.03
    zt, nvp = 1.06, 10
    under, path, outd, nrm = [], [], [], []
    # 全周の列を並べながら、裾フリルの経路も集める
    for i, (z, r) in enumerate(hem):
        th = 2 * math.pi * i / nseg
        under += petticoat_column(skirtb, torso, th, r, zt, zb, nvp)
        d = Vector((math.sin(th), math.cos(th), 0))
        path.append(under[-1] + Vector((0, 0, 0.006)))
        outd.append(Vector((d.x * 0.45, d.y * 0.45, -0.9)).normalized())
        nrm.append(d)
    mesh_obj("petticoat", under, grid_faces(nseg, nvp, loop=True), m["white"])
    frill("petti", path, outd, nrm, 0.045, 48, 0.009, m["white"], loop=True)


# ===== ふくらみ袖 =====
# {
#   "責務": {"puff_sleeve": "片腕のふくらみ袖を作る"},
#   "処理": ["腕の太さを測る", "ひだのある袖とフリルを作る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "askin": "腕の肌の判定", "s": "左右の符号", "side": "R か L", "white": "白の材質"},
#   "戻り値": []
# }
def puff_sleeve(arm, askin, s, side, white):
    a = arm.data.bones[f"J_Bip_{side}_UpperArm"].head_local
    b = arm.data.bones[f"J_Bip_{side}_LowerArm"].head_local

    # {
    #   "責務": {"axis": "上腕の軸上の点を返す"},
    #   "処理": ["左右位置で肩と肘を補間する"],
    #   "引数": {"x": "中心からの距離"},
    #   "戻り値": {"point": "座標"}
    # }
    def axis(x):
        t = (x - abs(a.x)) / (abs(b.x) - abs(a.x))
        return Vector((s * x, a.y + (b.y - a.y) * t + 0.002, a.z + (b.z - a.z) * t - 0.002))

    n, nu_ = 48, 14
    # 腕の軸の周りの方向と、腕の太さを測る
    xa, xb = 0.172, 0.262
    dirs = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
    base_r = []                                                  # 腕の太さ
    for i in range(n):
        o_ = axis(0.20)
        hit = askin.ray_cast(o_, dirs[i], 0.09)
        base_r.append((hit[0] - o_).length if hit[0] else 0.033)
    r0 = sum(base_r) / n
    verts = []
    # 中ほどを膨らませ、細かいギャザーを付ける
    for i in range(n):
        for k in range(nu_):
            t = k / (nu_ - 1)
            puff = math.sin(math.pi * min(1.0, t * 1.02)) ** 0.7
            gather = 0.0022 * math.sin(i / n * 2 * math.pi * 12) * (1 - 0.6 * math.sin(math.pi * t))
            rr = r0 + 0.004 + 0.02 * puff + gather
            verts.append(axis(xa + (xb - xa) * t) + dirs[i] * rr)
    # 上腕の骨に付けて、口にフリルを足す
    g = f"J_Bip_{side}_UpperArm"
    mesh_obj("puff", verts, grid_faces(n, nu_, loop=True), white, group=g, arm=arm)
    path = [axis(xa) + d * (r0 + 0.003) for d in dirs]
    frill("puff_frill", path, [(d * 0.8 + Vector((-s * 0.7, 0, 0))).normalized() for d in dirs], dirs,
          0.019, 16, 0.0045, white, loop=True, group=g, arm=arm, per=8)


# ===== 左右の袖 =====
# {
#   "責務": {"dress_puff_sleeves": "左右の二の腕の袖を作る"},
#   "処理": ["腕の肌の判定を作り左右に袖を付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "body": "体", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_puff_sleeves(arm, body, m):
    # 二の腕のふくらみ袖 (肩は出す)
    askin = bvh_of(body, pred=lambda c: 0.12 < abs(c.x) < 0.34 and c.z > 1.25,
                   mats={i for i, mm in enumerate(body.data.materials) if "Body_00_SKIN" in mm.name})
    for s, side in ((1, "R"), (-1, "L")):
        puff_sleeve(arm, askin, s, side, m["white"])


# ===== 袖口 =====
# {
#   "責務": {"dress_cuff": "袖口の帯か手首のカフスを1つ作る"},
#   "処理": ["帯を作る", "フリルとハートを付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "s": "左右の符号", "side": "R か L", "x": "腕の位置", "rad": "半径", "group": "追従する骨の種類", "wid": "フリル幅", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_cuff(arm, s, side, x, rad, group, wid, m):
    g = f"J_Bip_{side}_{group}"
    a = arm.data.bones[g].head_local
    yc = a.y + (0.016 if x > 0.4 else 0.002)
    zc = a.z - 0.002
    n = 40
    ringdir = [Vector((0, math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))) for i in range(n)]
    flat = 1.0
    if x > 0.4:  # 手首は前後に広く上下に薄い
        yc, zc, rad, flat = a.y + 0.012, a.z + 0.001, 0.0263, 0.82
    # 輪の筒を作る
    x0, x1 = (x - 0.006, x + 0.014) if x < 0.4 else (x - 0.018, x + 0.027)
    verts = []
    for i in range(n):
        for xx in (x0, (x0 + x1) / 2, x1):
            verts.append(Vector((s * xx, yc, zc)) + Vector((0, ringdir[i].y, ringdir[i].z * flat)) * rad)
    mesh_obj("cuff", verts, grid_faces(n, 3, loop=True), m["blue"], group=g, arm=arm)
    # 手首は両端、袖口は片側にフリルを付け、ハートを置く
    for xx, sgn in (((x0, -1), (x1, 1)) if x > 0.4 else ((x1, 1),)):
        path = [Vector((s * xx, yc, zc)) + Vector((0, d.y, d.z * flat)) * (rad - 0.001) for d in ringdir]
        outd = [(d * 0.8 + Vector((s * sgn * 0.75, 0, 0))).normalized() for d in ringdir]
        frill("cuff_frill", path, outd, ringdir, wid if x > 0.4 else 0.018, 13, 0.0055, m["white"],
              loop=True, group=g, arm=arm, per=8)
    p = Vector((s * (x0 + x1) / 2, yc + rad + 0.004, zc))
    heart("cuff_heart", p, Vector((0, 1, 0)), 0.009, m["hotpink"], group=g, arm=arm)


# ===== 袖口とカフス =====
# {
#   "責務": {"dress_cuffs": "左右の袖口とカフスを作る"},
#   "処理": ["上腕と前腕の2か所ずつ作る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_cuffs(arm, m):
    # 袖口の帯・手首のカフス
    for s, side in ((1, "R"), (-1, "L")):
        for x, rad, group, wid in ((0.262, 0.038, "UpperArm", 0.018), (0.497, 0.027, "LowerArm", 0.022)):
            dress_cuff(arm, s, side, x, rad, group, wid, m)


# ===== ヘッドドレスの線 =====
# {
#   "責務": {"headdress_line": "ヘッドドレスを通す線を求める"},
#   "処理": ["髪の表面を耳から耳へたどってならす"],
#   "引数": {"hairb": "髪の判定", "head": "頭の骨の位置"},
#   "戻り値": {"pts": "点の一覧", "dirs": "頭の中心からの向き"}
# }
def headdress_line(hairb, head):
    # 頭の髪の上を耳から耳へ渡る線
    center = Vector((0, head.y + 0.005, head.z + 0.085))

    # {
    #   "責務": {"onhead": "頭の髪の表面の点を返す"},
    #   "処理": ["外から頭の中心へ光線を当てる"],
    #   "引数": {"th": "左右の角度", "y_off": "前後の傾き", "out": "表面からの浮き"},
    #   "戻り値": {"point": "座標", "d": "外向き"}
    # }
    def onhead(th, y_off, out=0.004):
        d = Vector((math.sin(th), y_off, math.cos(th))).normalized()
        hit = hairb.ray_cast(center + d * 0.5, -d)
        if hit[0] is None:
            return center + d * 0.13, d
        return hit[0] + d * out, d

    # 左右に37点を取り、何度もならす
    th = [math.radians(-74 + 148 * i / 36) for i in range(37)]
    band = [onhead(t, 0.25, 0.006) for t in th]
    pts = [b[0] for b in band]
    for _ in range(6):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1,
                len(pts) - 1)] + [pts[-1]]
    dirs = [(p - center).normalized() for p in pts]
    pts = [p + d * 0.004 for p, d in zip(pts, dirs)]
    return pts, dirs


# ===== ヘッドドレス =====
# {
#   "責務": {"dress_headdress": "ヘッドドレスを作る"},
#   "処理": ["通り道を求める", "外側と内側のフリルと帯を付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "髪", "head": "頭の骨の位置", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_headdress(arm, hair, head, m):
    hg = "J_Bip_C_Head"
    hairb = bvh_of(hair, pred=lambda c: abs(c.x) < 0.125 and c.z > head.z + 0.03, mats={0})
    pts, dirs = headdress_line(hairb, head)
    white = m["white"]
    # 外側と内側の2段のフリルと、青い帯
    frill("headdress", pts, [(d + Vector((0, -0.12, 0.1))).normalized() for d in dirs],
          [Vector((0, 1, 0))] * len(pts),
          0.042, 17, 0.009, white, group=hg, arm=arm)
    frill("headdress_in", [p + Vector((0, 0.006, 0)) for p in pts],
          [(d + Vector((0, 0.2, 0))).normalized() for d in dirs],
          [Vector((0, 1, 0))] * len(pts), 0.019, 22, 0.004, white, group=hg, arm=arm)
    tube("headband", [p + Vector((0, 0.011, 0)) for p in pts], 0.006, m["blue"], group=hg, arm=arm)


# ===== 交差ピン =====
# {
#   "責務": {"cross_pin": "×の形のピンを作る"},
#   "処理": ["2本の棒を髪より手前に置く"],
#   "引数": {"arm": "アーマチュアオブジェクト", "bhair": "髪の判定", "q": "中心"},
#   "戻り値": []
# }
def cross_pin(arm, bhair, q):
    # ×の形の2本の棒。髪の表面より手前に置く
    for a in (0.6, -0.6):
        d = Vector((math.cos(a), 0, math.sin(a))) * 0.018
        hb = []
        for t in (-1, -0.5, 0, 0.5, 1):
            pt = q + d * t
            h2 = bhair.ray_cast(Vector((pt.x, 0.6, pt.z)), Vector((0, -1, 0)))
            hb.append(Vector((pt.x, max(pt.y, (h2[0].y if h2[0] else pt.y) + 0.004), pt.z)))
        tube("pin_x", hb, 0.0033, mat("pin", (246, 150, 196), gloss=0.9), seg=8, group="J_Bip_C_Head",
             arm=arm)


# ===== 髪飾り =====
# {
#   "責務": {"dress_hairpins": "ハートと×の髪飾りを作る"},
#   "処理": ["髪の表面の位置にハートと×を置く"],
#   "引数": {"arm": "アーマチュアオブジェクト", "hair": "髪", "head": "頭の骨の位置", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_hairpins(arm, hair, head, m):
    # ヘアピン (ハート + ×)
    hg = "J_Bip_C_Head"
    bhair = bvh_of(hair, mats={0})
    # 左右の (位置, 大きさ, 材質, 傾き)
    for x, z, sz, m_, roll in ((0.070, 0.162, 0.021, mat("lilac", (214, 180, 246), gloss=0.9), 0.3),
                               (-0.076, 0.146, 0.022, m["hotpink"], -0.25)):
        hit = bhair.ray_cast(Vector((x, 0.6, head.z + z)), Vector((0, -1, 0)))
        p = (hit[0] if hit[0] else Vector((x, 0.1, head.z + z))) + Vector((0, 0.012, 0))
        nrm = Vector((x * 4, 1, 0.3))
        heart("pin_heart", p, nrm, sz, m_, roll=roll, group=hg, arm=arm)
        # ハートの下に交差ピンを置く
        q = p + Vector((0.004 if x > 0 else -0.004, -0.002, -0.027))
        cross_pin(arm, bhair, q)


# ===== 結び目のリボン =====
# {
#   "責務": {"dress_tie_ribbons": "ツインテールの付け根のリボンを作る"},
#   "処理": ["左右に蝶結びを置く"],
#   "引数": {"arm": "アーマチュアオブジェクト", "head": "頭の骨の位置", "off": "髪の移植量", "m": "材質の辞書"},
#   "戻り値": []
# }
def dress_tie_ribbons(arm, head, off, m):
    # ツインテールの付け根のリボン
    for s in (1, -1):
        p = Vector((s * 0.128, head.y + 0.012, 1.595 + off.z))
        bow("tie_bow", p, Vector((s * 0.55, 1, 0.1)), 0.068, m["pink"], tail=1.55, roll=-s * 0.35,
            group="J_Bip_C_Head", arm=arm)


# ===== 服の部品を順に作る =====
# {
#   "責務": {"dress": "メイド服の部品と頭の飾りを順に作る"},
#   "処理": ["材質と当たり判定を用意する", "胴の部品を作る", "スカートと袖の部品を作る", "頭の飾りを作る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "body": "体", "hair": "髪", "off": "髪の移植量", "head": "頭の骨の位置"},
#   "戻り値": []
# }
def dress(arm, body, hair, off, head):
    m = dress_materials()
    # 服の面と体の当たり判定を用意する
    tops = [i for i, mm in enumerate(body.data.materials) if "Tops" in mm.name]
    torso = bvh_of(body, pred=lambda c: abs(c.x) < 0.2, mats=set(tops))
    anyb = bvh_of(body, pred=lambda c: abs(c.x) < 0.2)
    # 胴の部品
    dress_corset(torso, anyb, m)
    dress_shoulder_straps(torso, anyb, m)
    skirtb = bvh_of(body, pred=lambda c: abs(c.x) < 0.45, mats=set(tops))
    dress_apron(skirtb, m)
    dress_chest_ribbon(torso, anyb, m)
    dress_back_ribbon(torso, m)
    # 裾、袖、頭の順
    dress_petticoat(body, tops, torso, skirtb, m)
    dress_puff_sleeves(arm, body, m)
    dress_cuffs(arm, m)
    dress_headdress(arm, hair, head, m)
    dress_hairpins(arm, hair, head, m)
    dress_tie_ribbons(arm, head, off, m)


# ===== 骨の操作 =====
# ---------------------------------------------------------------- ポーズ
# {
#   "責務": {"rot_world": "骨を世界座標の回転で回す"},
#   "処理": ["付け根を中心にした変換を掛けて更新する"],
#   "引数": {"arm": "アーマチュアオブジェクト", "name": "骨名", "q": "世界座標の回転"},
#   "戻り値": []
# }
def rot_world(arm, name, q):
    pb = arm.pose.bones[name]
    mw = arm.matrix_world
    # 骨の付け根を中心に回す
    pivot = mw @ pb.head
    M = Matrix.Translation(pivot) @ q.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    pb.matrix = mw.inverted() @ M @ mw @ pb.matrix
    bpy.context.view_layer.update()


# ===== 角度と位置 =====
# {
#   "責務": {"Q": "軸と角度から回転を作る"},
#   "処理": ["回転行列をクォータニオンにする"],
#   "引数": {"axis": "回転軸", "deg": "角度 (度)"},
#   "戻り値": {"q": "クォータニオン"}
# }
def Q(axis, deg):
    return Matrix.Rotation(math.radians(deg), 4, Vector(axis)).to_quaternion()


# {
#   "責務": {"pbhead": "ポーズ後の骨の付け根の世界座標を返す"},
#   "処理": ["アーマチュアの変換を掛ける"],
#   "引数": {"arm": "アーマチュアオブジェクト", "n": "骨名"},
#   "戻り値": {"point": "座標"}
# }
def pbhead(arm, n):
    return arm.matrix_world @ arm.pose.bones[n].head


# ===== 腕を曲げる =====
# {
#   "責務": {"ik": "手首が目標に来るように腕を曲げる"},
#   "処理": ["余弦定理で肘の位置を求める", "上腕と前腕を回す", "ひねりを前腕と手に配る"],
#   "引数": {"arm": "アーマチュアオブジェクト", "side": "R か L", "wrist": "手首の目標位置", "pole": "肘を向ける方向", "twist": "ひねり角 (度)"},
#   "戻り値": []
# }
def ik(arm, side, wrist, pole, twist):
    # S, E, W: 肩・肘・手首の位置
    u, l, h = (f"J_Bip_{side}_{n}" for n in ("UpperArm", "LowerArm", "Hand"))
    S, E, W = pbhead(arm, u), pbhead(arm, l), pbhead(arm, h)
    # 上腕と前腕の長さと、目標までの距離 (届かないときは伸ばしきる手前)
    a, b = (E - S).length, (W - E).length
    d = wrist - S
    L = min(d.length, a + b - 1e-4)
    d.normalize()
    # 余弦定理で肘の位置を決める。pole は肘の出る向き
    ca = (a * a + L * L - b * b) / (2 * a * L)
    p = pole - d * pole.dot(d)
    p.normalize()
    elbow = S + d * (a * ca) + p * (a * math.sqrt(max(0, 1 - ca * ca)))
    # 上腕、前腕の順に回す
    rot_world(arm, u, (E - S).rotation_difference(elbow - S))
    E, W = pbhead(arm, l), pbhead(arm, h)
    rot_world(arm, l, (W - E).rotation_difference(S + d * L - E))
    # ひねりは前腕と手に半分ずつ
    E, W = pbhead(arm, l), pbhead(arm, h)
    axis = (W - E).normalized()
    rot_world(arm, l, Q(axis, twist * 0.5))
    rot_world(arm, h, Q(axis, twist * 0.5))


# ===== 手の向き =====
# {
#   "責務": {"aim_hand": "指の向きと手のひらの向きで手を置く"},
#   "処理": ["目標との回転差を求める", "ひねりの6割を前腕に持たせ残りを手で合わせる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "side": "R か L", "fingers": "指の向き", "palm": "手のひらの向き"},
#   "戻り値": []
# }
def aim_hand(arm, side, fingers, palm):
    """手を「指の向き + 手のひらの向き」で置く。ひねりは前腕に6割持たせて手首がつぶれないようにする"""
    # {
    #   "責務": {"frame": "今の手の向きの座標系を返す"},
    #   "処理": ["中指方向と手のひらの法線を求める"],
    #   "引数": {},
    #   "戻り値": {"matrix": "向きの行列"}
    # }
    def frame():
        W = pbhead(arm, f"J_Bip_{side}_Hand")
        u, m, v = (pbhead(arm, f"J_Bip_{side}_{n}1") - W for n in ("Index", "Middle", "Little"))
        n = u.cross(v).normalized() * (1 if side == "R" else -1)
        return basis(m, n)

    # {
    #   "責務": {"basis": "指の向きと法線から直交座標系を作る"},
    #   "処理": ["法線を直交させて行列にする"],
    #   "引数": {"f": "指の向き", "n": "手のひらの向き"},
    #   "戻り値": {"matrix": "向きの行列"}
    # }
    def basis(f, n):
        x = f.normalized()
        y = (n - x * n.dot(x)).normalized()
        return Matrix((x, y, x.cross(y))).transposed()

    # 目標との差のうち、前腕の軸まわりのひねりを取り出す
    goal = basis(Vector(fingers), Vector(palm))
    q = (goal @ frame().inverted()).to_quaternion()
    axis = (pbhead(arm, f"J_Bip_{side}_Hand") - pbhead(arm, f"J_Bip_{side}_LowerArm")).normalized()
    tw = math.degrees(2 * math.atan2(Vector((q.x, q.y, q.z)).dot(axis), q.w))
    tw = (tw + 180) % 360 - 180
    # 前腕を6割回してから、残りを手で合わせる
    rot_world(arm, f"J_Bip_{side}_LowerArm", Q(axis, tw * 0.6))
    rot_world(arm, f"J_Bip_{side}_Hand", (goal @ frame().inverted()).to_quaternion())


# ===== 指を曲げる =====
# {
#   "責務": {"curl_fingers": "指を寄せて指定の角度だけ曲げる"},
#   "処理": ["手のひらの法線を求める", "各指を中指の向きへ寄せる", "関節ごとに曲げる"],
#   "引数": {"arm": "アーマチュアオブジェクト", "side": "R か L", "curls": "指名 → (付け根, 中, 先) の角度"},
#   "戻り値": []
# }
def curl_fingers(arm, side, curls):
    """指ごとの (付け根, 中, 先) の曲げ角。開きは中指へ寄せて揃える"""
    W = pbhead(arm, f"J_Bip_{side}_Hand")
    u, m, v = (pbhead(arm, f"J_Bip_{side}_{n}1") - W for n in ("Index", "Middle", "Little"))
    palm = u.cross(v).normalized() * (1 if side == "R" else -1)

    # {
    #   "責務": {"seg": "指の節の向きを返す"},
    #   "処理": ["関節から次の関節への単位ベクトルを求める"],
    #   "引数": {"f": "指名", "k": "節の番号 (1..3)"},
    #   "戻り値": {"direction": "単位ベクトル"}
    # }
    def seg(f, k):
        nxt = f"J_Bip_{side}_{f}{k + 1}" if k < 3 else f"J_Bip_{side}_{f}3_end"
        return (pbhead(arm, nxt) - pbhead(arm, f"J_Bip_{side}_{f}{k}")).normalized()

    # 中指の向きへ少し寄せてから、節ごとに手のひら側へ曲げる
    mid = seg("Middle", 1)
    for f, degs in curls.items():
        d = seg(f, 1)
        flat = d - palm * d.dot(palm)
        mflat = mid - palm * mid.dot(palm)
        rot_world(arm, f"J_Bip_{side}_{f}1", Quaternion().slerp(flat.rotation_difference(mflat), 0.45))
        for k, deg in enumerate(degs, 1):
            axis = seg(f, k).cross(palm).normalized()
            rot_world(arm, f"J_Bip_{side}_{f}{k}", Q(axis, deg))


# ===== 親指 =====
# {
#   "責務": {"touch_thumb": "親指の先を目標点へ寄せる"},
#   "処理": ["先の関節から順に CCD で回し上限で止める"],
#   "引数": {"arm": "アーマチュアオブジェクト", "side": "R か L", "target": "目標点", "amount": "寄せる強さ"},
#   "戻り値": []
# }
def touch_thumb(arm, side, target, amount=1.0):
    """親指の先を目標点へ寄せる (CCD)。曲げすぎないよう関節ごとに上限をかける"""
    limit = {1: 50.0, 2: 35.0, 3: 35.0}
    used = dict.fromkeys(limit, 0.0)
    # 先の節から順に少しずつ回し、上限を超えないようにする
    for _ in range(12):
        for k in (3, 2, 1):
            n = f"J_Bip_{side}_Thumb{k}"
            o = pbhead(arm, n)
            q = (pbhead(arm, f"J_Bip_{side}_Thumb3_end") - o).rotation_difference(target - o)
            step = min(math.degrees(q.angle) * 0.5 * amount, limit[k] - used[k])
            if step > 0.05:
                used[k] += step
                rot_world(arm, n, Q(q.axis, step))


# ===== ポーズ =====
# {
#   "責務": {"pose_right_hand": "右手で飴をつまむ形にする"},
#   "処理": ["腕と手を置き指を曲げて親指を寄せる"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_right_hand(arm):
    # 右手: 飴の棒を親指と人差し指でつまみ、中指〜小指は順に深く握る
    ik(arm, "R", Vector((0.232, 0.095, 1.308)), Vector((0.75, 0.35, -1)), 0)
    aim_hand(arm, "R", (-0.50, 0.15, 0.85), (-0.68, 0.73, 0.05))
    curl_fingers(arm, "R", {"Index": (30, 34, 22), "Middle": (50, 58, 38), "Ring": (62, 70, 45),
                            "Little": (70, 76, 48)})
    touch_thumb(arm, "R", pbhead(arm, "J_Bip_R_Index3_end").lerp(pbhead(arm, "J_Bip_R_Index3"), 0.35))


# {
#   "責務": {"pose_left_hand": "左手を下げて指を丸める"},
#   "処理": ["腕と手を置き指を曲げて親指を寄せる"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_left_hand(arm):
    # 左手: 下げた手は甲を見せ、手首を少し外へ返して指を人差し指から小指へ順に丸める
    ik(arm, "L", Vector((-0.30, 0.045, 0.935)), Vector((-0.8, -0.6, 0.1)), 0)
    aim_hand(arm, "L", (-0.62, 0.22, -0.75), (0.55, -0.72, -0.40))
    curl_fingers(arm, "L", {"Index": (8, 16, 12), "Middle": (20, 28, 18), "Ring": (30, 36, 24),
                            "Little": (26, 30, 20)})
    touch_thumb(arm, "L", pbhead(arm, "J_Bip_L_Index2"), 0.45)


# {
#   "責務": {"pose_head": "首と頭を傾ける"},
#   "処理": ["首と頭の骨を回す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_head(arm):
    rot_world(arm, "J_Bip_C_Neck", Q((0, 1, 0), 3))
    rot_world(arm, "J_Bip_C_Head", Q((0, 1, 0), 6))
    rot_world(arm, "J_Bip_C_Head", Q((0, 0, 1), 3))


# {
#   "責務": {"pose_legs": "脚を少し開く"},
#   "処理": ["左右の腿を回す"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose_legs(arm):
    for side, s in (("R", 1), ("L", -1)):
        rot_world(arm, f"J_Bip_{side}_UpperLeg", Q((0, 1, 0), s * 1.0))


# {
#   "責務": {"pose": "メイドの立ちポーズを付ける"},
#   "処理": ["右手・左手・頭・脚の順に付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def pose(arm):
    bpy.context.view_layer.update()
    pose_right_hand(arm)
    pose_left_hand(arm)
    pose_head(arm)
    pose_legs(arm)


# ===== 曲線 =====
# {
#   "責務": {"bez": "Catmull-Rom で点を通る曲線を作る"},
#   "処理": ["両端の仮の点を足す", "区間ごとに分割して補間する"],
#   "引数": {"pts": "通る点", "n": "区間ごとの分割数"},
#   "戻り値": {"out": "曲線上の点"}
# }
def bez(pts, n):
    """Catmull-Rom"""
    # 両端に延長した点を足して、端まで曲線にする
    P = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out = []
    for i in range(1, len(P) - 2):
        for k in range(n):
            t = k / n
            p0, p1, p2, p3 = P[i - 1:i + 3]
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return out


# ===== 小道具 =====
# {
#   "責務": {"prop_candy": "ハートの飴を作る"},
#   "処理": ["指先の間に棒とハートを置く"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def prop_candy(arm):
    # ハートのキャンディ (右手の親指と人差し指でつまむ)
    # 親指と人差し指の間を握る位置にする
    a = pbhead(arm, "J_Bip_R_Index3_end").lerp(pbhead(arm, "J_Bip_R_Index3"), 0.35)
    b = pbhead(arm, "J_Bip_R_Thumb3_end").lerp(pbhead(arm, "J_Bip_R_Thumb3"), 0.35)
    grip = (a + b) / 2
    # 棒と、その先のハートを2枚重ね
    d = Vector((-0.70, 0.14, 0.70)).normalized()               # 棒の向き
    tube("stick", [grip - d * 0.028, grip + d * 0.085], 0.0034, mat("stick", (250, 246, 250)), seg=10)
    c = grip + d * 0.122
    candy = mat("candy", (252, 150, 184), shadow=(0.75, 0.5, 0.7), gloss=1.0, rim=0.5)
    heart("candy", c, Vector((0, 1, 0)), 0.047, candy, depth=0.28, roll=0.45)
    heart("candy_in", c + Vector((0, 0.011, -0.002)), Vector((0, 1, 0)), 0.027,
          mat("candy2", (255, 188, 210), gloss=1.0), depth=0.25, roll=0.45)


# しっぽが通る点を曲線にする
# {
#   "責務": {"prop_tail": "しっぽとリボンを作る"},
#   "処理": ["曲線の管を作りリボンを付ける"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def prop_tail(arm):
    # しっぽ (腰の後ろから左手の先へ)
    pts = [Vector((0.0, -0.09, 1.02)), Vector((-0.02, -0.25, 0.98)), Vector((-0.13, -0.36, 0.80)),
           Vector((-0.33, -0.32, 0.64)), Vector((-0.45, -0.22, 0.68)), Vector((-0.48, -0.18, 0.86)),
           Vector((-0.41, -0.16, 0.96))]
    path = bez(pts, 12)
    # 先の方を細くして筒にする
    tm = mat("tail", (88, 66, 108), shadow=(0.6, 0.5, 0.7), rim=0.35)
    rad = [0.023 - 0.007 * max(0, (i / len(path) - 0.75) * 4) for i in range(len(path))]
    tube("tail", path, rad, tm, seg=16)
    # 2か所にリボンを付ける
    for k, sz in ((int(len(path) * 0.62), 0.062), (int(len(path) * 0.86), 0.05)):
        bow("tail_bow", path[k] + Vector((0, 0.028, 0)), Vector((0, 1, 0)), sz,
            mat("pink", (250, 134, 176), shadow=(0.62, 0.36, 0.62), rim=0.12), tail=1.3, roll=0.25)


# ===== 小物をまとめて =====
# {
#   "責務": {"props": "小物を作る"},
#   "処理": ["飴としっぽを作る"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def props(arm):
    prop_candy(arm)
    prop_tail(arm)


# ===== 撮影 =====
# ---------------------------------------------------------------- 撮影
# {
#   "責務": {"setup_render": "レンダリングの設定をする"},
#   "処理": ["Cycles の設定を入れる"],
#   "引数": {},
#   "戻り値": []
# }
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8 if QUICK else 32
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 48
    sc.cycles.filter_width = 1.3
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = True


# {
#   "責務": {"add_camera": "平行投影カメラを追加する"},
#   "処理": ["カメラを作ってシーンに設定する"],
#   "引数": {},
#   "戻り値": {"cam": "カメラデータ", "co": "カメラオブジェクト"}
# }
def add_camera():
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("cam", cam)
    bpy.context.scene.collection.objects.link(co)
    bpy.context.scene.camera = co
    return cam, co


# ===== 視点 =====
# {
#   "責務": {"camera_views": "撮影する視点の一覧を返す"},
#   "処理": ["視点名ごとの設定を作る"],
#   "引数": {"head": "頭の位置"},
#   "戻り値": {"views": "視点名 → (方位角, 画角, 注視点, 解像度)"}
# }
def camera_views(head):
    """視点名 → (方位角, 画角の大きさ, 注視点, 解像度)。"""
    return {
        "front": (0, 1.86, (0, 0, 0.885), (900, 1500)),
        "angle": (35, 1.86, (0, 0, 0.885), (900, 1500)),
        "side": (90, 1.86, (0, 0, 0.885), (900, 1500)),
        "back": (180, 1.86, (0, 0, 0.885), (900, 1500)),
        "face": (0, 0.44, (head.x * 0.5, 0, head.z + 0.045), (1100, 1100)),
        "chest": (25, 0.62, (0, 0, 1.15), (900, 900)),
    }


# ===== 1視点の撮影 =====
# {
#   "責務": {"render_view": "1つの視点を撮影して背景を敷く"},
#   "処理": ["カメラを置いて書き出す"],
#   "引数": {"cam": "カメラデータ", "co": "カメラオブジェクト", "name": "視点名", "view": "視点の設定"},
#   "戻り値": []
# }
def render_view(cam, co, name, view):
    sc = bpy.context.scene
    yaw, size, tgt, res = view
    y = math.radians(yaw)
    tgt = Vector(tgt)
    scale = 0.6 if QUICK else 1.0
    # カメラを注視点の周りに回して置く
    co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
    co.rotation_euler = (math.radians(90), 0, math.pi - y)
    cam.ortho_scale = size
    sc.render.resolution_x = int(res[0] * scale)
    sc.render.resolution_y = int(res[1] * scale)
    path = os.path.join(OUT, name + ".png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    background(path)


# ===== 撮影の実行 =====
# {
#   "責務": {"render": "指定された視点の画像を書き出す"},
#   "処理": ["設定とカメラを用意する", "視点ごとに撮影する"],
#   "引数": {"arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def render(arm):
    os.makedirs(OUT, exist_ok=True)
    setup_render()
    cam, co = add_camera()
    views = camera_views(pbhead(arm, "J_Bip_C_Head"))
    # --views= が無ければ chest 以外の全視点
    only = [a.split("=")[1].split(",") for a in ARGS if a.startswith("--views=")]
    only = only[0] if only else [v for v in views if v != "chest"]
    for name in only:
        render_view(cam, co, name, views[name])


# ===== 背景 =====
# {
#   "責務": {"background": "透明背景の画像に白と薄桃の枠を敷く"},
#   "処理": ["画像を背景と合成して同じ場所に保存する"],
#   "引数": {"path": "画像のパス"},
#   "戻り値": []
# }
def background(path):
    """透明背景の画像に白と薄桃の枠を敷く"""
    img = bpy.data.images.load(path)
    a = get_px(img)
    bpy.data.images.remove(img)
    h, w = a.shape[:2]
    # 白地の内側に薄桃の四角を描き、その上に元の画像を重ねる
    bg = np.ones((h, w, 3), np.float32)
    mx, my = int(w * 0.07), int(h * 0.05)
    bg[my:h - my, mx:w - mx] = (0.985, 0.875, 0.91)
    al = a[..., 3:4]
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = a[..., :3] * al + bg * (1 - al)
    im = bpy.data.images.new("bg", w, h, alpha=True)
    im.pixels.foreach_set(out[::-1].ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


if __name__ == "__main__":
    arm = build()
    render(arm)
    if not QUICK:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "maid.blend"), compress=True)
    print("DONE")
