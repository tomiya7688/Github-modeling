# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
# ベースモデル (骨・表情・体型調整つきの着衣素体(素体は全裸で、下着の処理は服側に移動)) を作る。
# 使い方: blender -b --python base_model.py -- 出力.blend
import math
import os
import sys

import bmesh
import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MAID_FACE"] = "1"   # 顔の形は土台のまま使う

import outfits   # noqa: E402
import vr_body   # noqa: E402
import vr_maid as V   # noqa: E402

# 体と髪の土台 (腰まわりの肌が欠けていないもの) と、顔の土台
BASE = "HairSample_Female"
FACE_OWNER = "Victoria_Rubin"
# 腰の輪郭の目標 (高さ m, 中心からの半幅 m)。ウエストから太ももまでをなめらかにつなぐ
HIP_CURVE = ((0.62, 0.118), (0.70, 0.127), (0.80, 0.134), (0.88, 0.132), (0.95, 0.124),
             (1.00, 0.116), (1.07, 0.103), (1.12, 0.096))


# {
#   "責務": { "skin_slots": "体の材質のうち肌の番号を返す" },
#   "処理": ["材質の名前に SKIN を含むものを集める"],
#   "引数": { "body": "体のメッシュ" },
#   "戻り値": { "slots": "肌の材質番号の集合" }
# }
def skin_slots(body):
    return {i for i, m in enumerate(body.data.materials) if "SKIN" in m.name}


# {
#   "責務": { "half_widths": "高さごとの肌の横幅の半分を測る" },
#   "処理": ["肌の面の辺を集める", "各高さの水平面と交わる点を求める", "一番外の左右位置を取る"],
#   "引数": { "body": "体のメッシュ", "heights": "測る高さの一覧" },
#   "戻り値": { "widths": "高さごとの半幅 (m)" }
# }
def half_widths(body, heights):
    skin = skin_slots(body)
    co = [v.co for v in body.data.vertices]
    edges = [(co[a], co[b]) for f in body.data.polygons if f.material_index in skin for a, b in f.edge_keys]
    widths = []
    for z in heights:
        cuts = [abs(a.x + (b.x - a.x) * (z - a.z) / (b.z - a.z))
                for a, b in edges if (a.z - z) * (b.z - z) <= 0 and a.z != b.z]
        widths.append(max((x for x in cuts if x < 0.25), default=0.0))
    return widths


# {
#   "責務": { "smooth_hips": "ウエストから太ももまでの輪郭を、角のない曲線に整える" },
#   "処理": ["今の半幅を測る", "目標の曲線との差を求める", "外側の頂点ほど大きく内へ寄せる"],
#   "引数": { "body": "体のメッシュ" },
#   "戻り値": [],
#   "副作用": { "体のメッシュ": "腰まわりの頂点の位置が変わる" }
# }
def smooth_hips(body):
    heights = np.arange(0.62, 1.121, 0.01)
    now = np.array(half_widths(body, heights))
    knots = [z for z, _ in HIP_CURVE]
    want = np.interp(heights, knots, [w for _, w in HIP_CURVE])
    # 折れ目が残らないように目標の曲線をならす。両端は今の形につなぐ
    kernel = np.ones(11) / 11
    want = np.convolve(np.pad(want, 5, mode="edge"), kernel, mode="valid")
    blend = np.clip(np.minimum(heights - 0.62, 1.12 - heights) / 0.05, 0.0, 1.0)
    shift = (now - want) * blend
    shift = np.convolve(np.pad(shift, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    for v in body.data.vertices:
        if not 0.62 < v.co.z < 1.12 or abs(v.co.x) >= 0.25:
            continue
        width = max(float(np.interp(v.co.z, heights, now)), 0.01)
        part = min(max((abs(v.co.x) / width - 0.3) / 0.7, 0.0), 1.0)   # 内ももは動かさない
        move = float(np.interp(v.co.z, heights, shift)) * part
        if v.co.x:
            v.co.x -= math.copysign(move, v.co.x)


# {
#   "責務": { "load_base": "土台の VRoid モデルを体型調整できる状態で読み込む" },
#   "処理": ["vr_body で体を読み込む", "顔を差し替える", "腰の輪郭を整える", "体と髪を取り出す"],
#   "引数": {},
#   "戻り値": ["骨 (Armature)", "顔", "体", "髪"]
# }
def load_base():
    arm = vr_body.load(BASE)
    parts = {o.name.split(".")[0]: o for o in vr_body.meshes(arm)}
    hair = next(o for n, o in parts.items() if n.startswith("Hair"))
    face = V.swap_face(arm, parts["Face"], FACE_OWNER)
    smooth_hips(parts["Body"])
    vr_body._remember(arm)   # 差し替えた顔も体型調整の対象にする
    return arm, face, parts["Body"], hair


# {
#   "責務": { "remove_original_clothes": "土台に付いている元の服と靴の面を外す" },
#   "処理": ["服と靴のマテリアルを持つ面を探して削除する"],
#   "引数": { "body": "体のメッシュ" },
#   "戻り値": []
# }
def remove_original_clothes(body):
    drop = {i for i, m in enumerate(body.data.materials) if "Tops" in m.name or "Shoes" in m.name}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context="FACES")
    bm.to_mesh(body.data)
    bm.free()


# {
#   "責務": { "toon_material": "マテリアル1つをアニメ調の塗りに置き換える" },
#   "処理": ["名前から肌・目・まつ毛などを判別して塗り方を選ぶ"],
#   "引数": { "m": "元のマテリアル" },
#   "戻り値": { "material": "置き換え後のマテリアル" }
# }
def toon_material(m):
    n, img = m.name, V.tex_of(m)
    if "SKIN" in n:
        return V.toon(n, img, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    if any(k in n for k in ("EyeIris", "Brow", "Eyelash", "Eyeline", "Highlight", "Extra")):
        return V.toon(n, img, ao=0, alpha="BLEND", shadow=(1, 1, 1))
    if "Hair" in n or "HAIR" in n:
        return V.toon(n, img, shadow=(0.72, 0.66, 0.8), rim=0.2)
    return V.toon(n, img, ao=0, shadow=(1, 1, 1), cull=True)


# {
#   "責務": { "paint_model": "顔・体・髪の全マテリアルをアニメ調にする" },
#   "処理": ["各メッシュのマテリアルを順に置き換える"],
#   "引数": { "objects": "対象のメッシュ一覧" },
#   "戻り値": []
# }
def paint_model(objects):
    for o in objects:
        for i, m in enumerate(o.data.materials):
            o.data.materials[i] = toon_material(m)


# {
#   "責務": { "main": "ベースモデルを組み立てて保存する" },
#   "処理": ["読み込む", "元の服を外す", "塗る", "服を着せる", "輪郭線を付ける", "保存する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm, face, body, hair = load_base()
    remove_original_clothes(body)
    vr_body.fill_skin(arm, plain=True)
    paint_model([face, body, hair])
    # 下着と服は服側 (outfits) で着せる
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    outfits.wear_base_set(outfits.Ctx(V, arm, body, head))
    V.add_outline(body, 0.00105)
    V.add_outline(hair, 0.0009)
    bpy.ops.wm.save_as_mainfile(filepath=out)


if __name__ == "__main__":
    main()
