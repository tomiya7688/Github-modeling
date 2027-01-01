# ===== このファイルの地図 =====
# 土台の VRoid モデルから服なしの人物を作り、下着と服を着せて blend に保存する。
# 呼ばれる順: main
#   -> load_base (読み込み・顔の差し替え・腰の整形)
#      -> smooth_hips -> half_widths -> skin_slots
#   -> remove_original_clothes (元の服と靴を外す)
#   -> paint_model -> toon_material (アニメ調の塗り)
#   -> outfits.wear_base_set (下着と服を着せる。中身は outfits 側)

# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みの準備と定数 =====
# どこから実行しても各フォルダの中身を import できるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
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

# 土台にする体と、顔を借りるモデル
# 体と髪の土台 (腰まわりの肌が欠けていないもの) と、顔の土台
BASE = "HairSample_Female"
FACE_OWNER = "Victoria_Rubin"
# 腰の輪郭の目標 (高さ m, 中心からの半幅 m)。ウエストから太ももまでをなめらかにつなぐ
# 腰まわりの目標の輪郭。(高さ m, 中心からの横幅の半分 m) の組
HIP_CURVE = ((0.62, 0.118), (0.70, 0.127), (0.80, 0.134), (0.88, 0.132), (0.95, 0.124),
             (1.00, 0.116), (1.07, 0.103), (1.12, 0.096))


# ===== 腰の輪郭を整える =====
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
    # 肌の面の辺だけを集める
    edges = [(co[a], co[b]) for f in body.data.polygons if f.material_index in skin for a, b in f.edge_keys]
    widths = []
    # 指定の高さの水平面と交わる辺から、交点の x を求める
    for z in heights:
        cuts = [abs(a.x + (b.x - a.x) * (z - a.z) / (b.z - a.z))
                for a, b in edges if (a.z - z) * (b.z - z) <= 0 and a.z != b.z]
        # 0.25m より外は腕や手なので幅に数えない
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
    # 今の横幅を 1cm 刻みで測り、目標の曲線を同じ高さで読み取る
    heights = np.arange(0.62, 1.121, 0.01)
    now = np.array(half_widths(body, heights))
    knots = [z for z, _ in HIP_CURVE]
    want = np.interp(heights, knots, [w for _, w in HIP_CURVE])
    # 折れ目が残らないように目標の曲線をならす。両端は今の形につなぐ
    kernel = np.ones(11) / 11
    want = np.convolve(np.pad(want, 5, mode="edge"), kernel, mode="valid")
    # 上下の端 5cm は効き目を弱めて、周りの形になじませる
    blend = np.clip(np.minimum(heights - 0.62, 1.12 - heights) / 0.05, 0.0, 1.0)
    shift = (now - want) * blend
    # ずらす量もならして段差を防ぐ
    shift = np.convolve(np.pad(shift, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    # 腰の範囲の頂点だけを、中心線の方へ寄せるか外へ出す
    for v in body.data.vertices:
        if not 0.62 < v.co.z < 1.12 or abs(v.co.x) >= 0.25:
            continue
        width = max(float(np.interp(v.co.z, heights, now)), 0.01)
        part = min(max((abs(v.co.x) / width - 0.3) / 0.7, 0.0), 1.0)   # 内ももは動かさない
        move = float(np.interp(v.co.z, heights, shift)) * part
        # 中心線上の頂点は左右どちらにも動かさない
        if v.co.x:
            v.co.x -= math.copysign(move, v.co.x)


# ===== 土台の読み込み =====
# {
#   "責務": { "load_base": "土台の VRoid モデルを体型調整できる状態で読み込む" },
#   "処理": ["vr_body で体を読み込む", "顔を差し替える", "腰の輪郭を整える", "体と髪を取り出す"],
#   "引数": {},
#   "戻り値": ["骨 (Armature)", "顔", "体", "髪"]
# }
def load_base():
    arm = vr_body.load(BASE)
    # 部品を名前で引けるようにする (".001" などの番号は落とす)
    parts = {o.name.split(".")[0]: o for o in vr_body.meshes(arm)}
    hair = next(o for n, o in parts.items() if n.startswith("Hair"))
    face = V.swap_face(arm, parts["Face"], FACE_OWNER)
    smooth_hips(parts["Body"])
    vr_body._remember(arm)   # 差し替えた顔も体型調整の対象にする
    return arm, face, parts["Body"], hair


# ===== 元の服を外す =====
# {
#   "責務": { "remove_original_clothes": "土台に付いている元の服と靴の面を外す" },
#   "処理": ["服と靴のマテリアルを持つ面を探して削除する"],
#   "引数": { "body": "体のメッシュ" },
#   "戻り値": []
# }
def remove_original_clothes(body):
    drop = {i for i, m in enumerate(body.data.materials) if "Tops" in m.name or "Shoes" in m.name}
    # 材質名に Tops か Shoes が入る面を消す
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in drop], context="FACES")
    bm.to_mesh(body.data)
    bm.free()


# ===== 塗り =====
# {
#   "責務": { "toon_material": "マテリアル1つをアニメ調の塗りに置き換える" },
#   "処理": ["名前から肌・目・まつ毛などを判別して塗り方を選ぶ"],
#   "引数": { "m": "元のマテリアル" },
#   "戻り値": { "material": "置き換え後のマテリアル" }
# }
def toon_material(m):
    n, img = m.name, V.tex_of(m)
    # 肌は影を薄くする
    if "SKIN" in n:
        return V.toon(n, img, shadow=(0.97, 0.86, 0.86), lit_range=(-0.75, -0.35))
    # 目と眉は重ね描きなので半透明で影なし
    if any(k in n for k in ("EyeIris", "Brow", "Eyelash", "Eyeline", "Highlight", "Extra")):
        return V.toon(n, img, ao=0, alpha="BLEND", shadow=(1, 1, 1))
    # 髪は紫寄りの影と縁の光を付ける
    if "Hair" in n or "HAIR" in n:
        return V.toon(n, img, shadow=(0.72, 0.66, 0.8), rim=0.2)
    # それ以外は影なしで裏面を描かない
    return V.toon(n, img, ao=0, shadow=(1, 1, 1), cull=True)


# {
#   "責務": { "paint_model": "顔・体・髪の全マテリアルをアニメ調にする" },
#   "処理": ["各メッシュのマテリアルを順に置き換える"],
#   "引数": { "objects": "対象のメッシュ一覧" },
#   "戻り値": []
# }
def paint_model(objects):
    # すべての材質をその場で置き換える
    for o in objects:
        for i, m in enumerate(o.data.materials):
            o.data.materials[i] = toon_material(m)


# ===== 組み立てて保存する =====
# {
#   "責務": { "main": "ベースモデルを組み立てて保存する" },
#   "処理": ["読み込む", "元の服を外す", "塗る", "服を着せる", "輪郭線を付ける", "保存する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    # "--" の後ろの引数が保存先
    out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # 読み込んで、元の服を外し、服の下にあった肌を埋めて塗る
    arm, face, body, hair = load_base()
    remove_original_clothes(body)
    vr_body.fill_skin(arm, plain=True)
    paint_model([face, body, hair])
    # 下着と服は服側 (outfits) で着せる
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    # 下着と服を着せる
    outfits.wear_base_set(outfits.Ctx(V, arm, body, head))
    # 口を kit/mouth.json の大きさにする
    import mouth
    mouth.refresh(arm)
    # 体と髪に輪郭線を付けて保存する
    V.add_outline(body, 0.00105)
    V.add_outline(hair, 0.0009)
    bpy.ops.wm.save_as_mainfile(filepath=out)


if __name__ == "__main__":
    main()
