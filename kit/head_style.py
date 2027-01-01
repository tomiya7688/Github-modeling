"""可愛い頭を head_style.json の設定から作る。heads/<key>.py の build(f) が build(f, key) を呼ぶ。

土台の顔の形は変えない (口だけ少し小さくできる)。違いは素体・髪型・色・表情・髪飾りで作る。
"""

# ===== このファイルの地図 =====
# 呼ばれる順:
#   build → build_base (土台と髪) → color_hair → color_face → set_face → decorate
# [1] 設定と部品の取り出し
#   config: 頭の設定ファイルを読む
#   part: 頭のコレクションから部品を返す
# [2] 髪の土台を作る
#   keep_back_hair: 頭の肌の部品を後ろ髪だけ、または後ろ髪以外にする
#   take_base_hair: 顔とは別の素体から髪だけを取り出す
#   crown_with_tips: 地肌の房の毛先を下げて段違いにした定義を返す
#   trim_cap: 頭皮の殻の、横に出る平らな下端を切る
#   make_maid_hair: maid_hair の髪型を顔に合わせて作る
#   build_base: 顔の素体と髪を組み合わせて頭を作る
# [3] 色と表情
#   color_hair: 素体の髪と後ろ髪と結び紐の色を塗る
#   color_face: 瞳・まつ毛・眉・頬を塗る
#   set_face: 控えめな表情と少し小さい口にする
# [4] 飾りと全体の組み立て
#   decorate: 髪飾りを作って頭に付ける
#   build: 設定の頭を1組作る
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
import json
import os

import bmesh
import bpy

import head_ornaments
import head_paint
import head_swap
import maid_hair
import vr_maid as V

ROOT = os.path.dirname(os.path.abspath(__file__))


# ===== 設定と部品の取り出し =====

# {
#   "責務": { "config": "頭の設定ファイルを読む" },
#   "処理": ["head_style.json を読み込む"],
#   "引数": {},
#   "戻り値": { "config": "設定の辞書" }
# }
def config():
    # 呼ぶたびに読むので、編集した設定がすぐ反映される
    with open(os.path.join(ROOT, "head_style.json"), encoding="utf-8") as f:
        return json.load(f)


# {
#   "責務": { "part": "頭のコレクションから部品を返す" },
#   "処理": ["名前で引く"],
#   "引数": { "f": "HeadBuilder", "name": "部品名" },
#   "戻り値": { "ob": "部品" }
# }
def part(f, name):
    # 部品の名前は head_<キー>_<部品名>
    return f.coll.objects[f"{head_swap.PREFIX}{f.key}_{name}"]


# ===== 髪の土台を作る =====

# {
#   "責務": { "keep_back_hair": "頭の肌の部品を後ろ髪だけ、または後ろ髪以外にする" },
#   "処理": ["材質で面を選んで残りを消す"],
#   "引数": { "ob": "頭の肌の部品", "back": "True なら後ろ髪を残す" },
#   "戻り値": []
# }
def keep_back_hair(ob, back):
    names = [m.name for m in ob.data.materials]
    # back の指定に合わせて、後ろ髪の材質の面だけ、またはそれ以外だけを残す
    keep = {p.index for p in ob.data.polygons if ("HairBack" in names[p.material_index]) == back}
    head_swap.keep_faces(ob.data, keep)


# {
#   "責務": { "take_base_hair": "顔とは別の素体から髪だけを取り出す" },
#   "処理": ["素体の頭を作る", "顔を消して後ろ髪だけ残す", "名前を退避する"],
#   "引数": { "f": "HeadBuilder", "base": "髪を使う素体名" },
#   "戻り値": []
# }
def take_base_hair(f, base):
    f.use_base(base)
    # 別の素体からは髪だけを使うので、顔は消す
    bpy.data.objects.remove(part(f, "face"))
    skull = part(f, "skull")
    # 頭の肌ごと取り込むと二重になるので、後ろ髪の面だけを残す
    keep_back_hair(skull, True)
    skull.name = f"{head_swap.PREFIX}{f.key}_backhair"
    # 後で本命の素体の部品と名前が重ならないようにする
    part(f, "hair").name = f"{head_swap.PREFIX}{f.key}_fronthair"


# {
#   "責務": { "crown_with_tips": "地肌の房の毛先を下げて段違いにした定義を返す" },
#   "処理": ["横から後ろの房の毛先の角度を下げる", "1本おきにさらに下げる"],
#   "引数": { "crown": "maid_hair.CROWN", "tips": "from_az・drop・stagger (度) を持つ設定" },
#   "戻り値": { "crown": "新しい定義" }
# }
def crown_with_tips(crown, tips):
    # 後ろ側の房だけを対象に、毛先を 1 つおきに段違いにして長くする
    radial = [(az, end - tips["drop"] - tips["stagger"] * (i % 2) if abs(az - 180) <= 180 - tips["from_az"] else end)
              for i, (az, end) in enumerate(crown["radial"])]
    return dict(crown, radial=radial)


# {
#   "責務": { "trim_cap": "頭皮の殻の、横に出る平らな下端を切る" },
#   "処理": ["殻の頂点のうち横で低いものを消す"],
#   "引数": { "ob": "maid の頭の髪", "head": "頭の骨の位置", "trim": "height と back (m) を持つ設定" },
#   "戻り値": []
# }
def trim_cap(ob, head, trim):
    # lock_cap は地肌を覆う房の区分け
    group = ob.vertex_groups.get("lock_cap")
    if not group:
        return
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    weights = bm.verts.layers.deform.verify()
    # 頭の骨より後ろ寄りでない低い頂点を削る
    low = [v for v in bm.verts if group.index in v[weights]
           and v.co.z < head.z + trim["height"] and v.co.y > head.y - trim["back"]]
    bmesh.ops.delete(bm, geom=low, context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": { "make_maid_hair": "maid_hair の髪型を顔に合わせて作る" },
#   "処理": ["地肌の毛先の定義を差し替える", "房を作る", "定義を戻す", "殻の下端を切って頭の部品に加える"],
#   "引数": { "f": "HeadBuilder", "hair": "style と color を持つ設定", "fix": "耳の周りを整える設定" },
#   "戻り値": []
# }
def make_maid_hair(f, hair, fix):
    # maid_hair の定義は共有されているので、例外が出ても元に戻す
    head = head_swap.bone_world(f.arm, head_swap.CFG["head_bone"])
    # 耳を出したまま使うと地肌の房の毛先が横一直線に見えるので、作る間だけ定義を差し替える
    original = maid_hair.CROWN
    maid_hair.CROWN = crown_with_tips(original, fix["crown_tips"])
    try:
        # メイドの髪の作り方で、指定の髪型と色の房を作る
        meshes = maid_hair.meshes(
            V, f.arm, part(f, "face"), f.body, head, hair["style"], color=tuple(hair["color"]),
            volume=hair.get("volume", 1.0), length=hair.get("length", 1.0), prefix=f.key + "_")
    finally:
        maid_hair.CROWN = original
    for ob in meshes:
        # 刈り込みで空になった部品は捨てる
        if ob.data.vertices:
            trim_cap(ob, head, fix["cap_trim"])
            f.adopt(ob)
        else:
            bpy.data.objects.remove(ob)


# {
#   "責務": { "build_base": "顔の素体と髪を組み合わせて頭を作る" },
#   "処理": ["別の素体の髪があれば先に取る", "顔の素体を取り出す", "使わない髪を消す", "maid の髪型を作る"],
#   "引数": { "f": "HeadBuilder", "spec": "頭の設定", "fix": "耳の周りを整える設定" },
#   "戻り値": []
# }
def build_base(f, spec, fix):
    hair = spec["hair"]
    # 髪だけ別の素体を指定できる。髪型の指定があれば髪は自分で作る
    other = hair.get("base", spec["base"])
    replaced = "style" in hair or other != spec["base"]
    if "style" not in hair and replaced:
        # 別の素体の髪を先に取り込み、後から本命の素体の顔を付ける
        take_base_hair(f, other)
    f.use_base(spec["base"])
    if replaced:
        # 差し替える髪があるときは、本命の素体の前髪と後ろ髪を外す
        bpy.data.objects.remove(part(f, "hair"))
        keep_back_hair(part(f, "skull"), False)
    if "style" in hair:
        # 髪型の指定がある頭は、ここで房を作る
        make_maid_hair(f, hair, fix)


# ===== 色と表情 =====

# {
#   "責務": { "color_hair": "素体の髪と後ろ髪と結び紐の色を塗る" },
#   "処理": ["髪の材質を部品から集める", "結び紐の材質は差し色にする"],
#   "引数": { "f": "HeadBuilder", "spec": "頭の設定", "accents": "素体ごとの結び紐の材質名" },
#   "戻り値": []
# }
def color_hair(f, spec, accents):
    hair = spec["hair"]
    if "colors" not in hair:
        return
    # アクセント色の材質名は、髪を取った素体ごとに違う
    accent = accents.get(hair.get("base", spec["base"]))
    # 輪郭線を除いた髪の材質を、重複なく集める
    materials = {m for ob in f.coll.objects for m in ob.data.materials
                 if m and "_HAIR" in m.name and "_line" not in m.name}
    for m in materials:
        # アクセントの房だけは、別の色を塗る
        if accent and accent in m.name and "accent" in hair:
            head_paint.paint_hair(m, {"colors": hair["accent"]})
        else:
            head_paint.paint_hair(m, hair)


# {
#   "責務": { "color_face": "瞳・まつ毛・眉・頬を塗る" },
#   "処理": ["瞳を塗る", "まつ毛と目の線を塗る", "眉を塗る", "頬の赤みを足す"],
#   "引数": { "face": "顔の部品", "spec": "頭の設定" },
#   "戻り値": []
# }
def color_face(face, spec):
    for m in face.data.materials:
        # 素体の材質名で部位を見分けて、瞳・まつ毛と目の線・眉を塗り分ける
        if "EyeIris" in m.name:
            head_paint.paint_iris(m, spec["iris"])
        elif "Eyelash" in m.name or "Eyeline" in m.name:
            head_paint.paint_line(m, spec["lash"])
        elif "Brow" in m.name:
            head_paint.paint_line(m, spec["brow"])
    # 頬の赤みは指定がある頭だけ
    if "blush" in spec:
        head_paint.paint_blush(face, spec["blush"])


# {
#   "責務": { "set_face": "控えめな表情と少し小さい口にする" },
#   "処理": ["口を縮める", "表情キーの値を入れる"],
#   "引数": { "face": "顔の部品", "spec": "頭の設定", "keys": "表情名と表情キー名の対応" },
#   "戻り値": []
# }
def set_face(face, spec, keys):
    # lift=0 は輪郭とあごを変えないため
    V.shape_mouth(face, shrink=spec.get("mouth_shrink", 0.0), lift=0.0)
    # 設定の表情名を素体の形状キー名に変換して、強さを入れる
    for name, value in spec.get("expression", {}).items():
        face.data.shape_keys.key_blocks[keys[name]].value = value


# ===== 飾りと全体の組み立て =====

# {
#   "責務": { "decorate": "髪飾りを作って頭に付ける" },
#   "処理": ["今の部品の表面に飾りを作る", "頭の1組に入れる"],
#   "引数": { "f": "HeadBuilder", "specs": "髪飾りの設定の一覧" },
#   "戻り値": []
# }
def decorate(f, specs):
    head = head_swap.bone_world(f.arm, head_swap.CFG["head_bone"])
    # 飾りは今ある部品の形を見て置くので、作ったものを後から頭に取り込む
    for ob in head_ornaments.build_ornaments(list(f.coll.objects), head, specs):
        f.adopt(ob)


# {
#   "責務": { "build": "設定の頭を1組作る" },
#   "処理": ["素体と髪を組む", "髪を塗る", "顔を塗る", "表情を付ける", "髪飾りを付ける"],
#   "引数": { "f": "head_swap.HeadBuilder", "key": "head_style.json の頭のキー" },
#   "戻り値": []
# }
def build(f, key):
    cfg = config()
    spec = cfg["heads"][key]
    # 土台 → 髪の色 → 顔の色と表情 → 飾り の順に作る
    build_base(f, spec, cfg["maid_fix"])
    color_hair(f, spec, cfg["accent_materials"])
    face = part(f, "face")
    color_face(face, spec)
    set_face(face, spec, cfg["shape_keys"])
    decorate(f, spec["ornaments"])
