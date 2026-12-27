# ベースモデル (骨・表情・体型調整つきの着衣素体) を作る。
# 使い方: blender -b --python base_model.py -- 出力.blend
import os
import sys

import bmesh
import bpy

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ["MAID_FACE"] = "1"   # 顔の形は土台のまま使う

import outfits   # noqa: E402
import vr_body   # noqa: E402
import vr_maid as V   # noqa: E402

BASE = "Victoria_Rubin"


# {
#   "責務": { "load_base": "土台の VRoid モデルを体型調整できる状態で読み込む" },
#   "処理": ["vr_body で読み込む", "体と顔を取り出す"],
#   "引数": {},
#   "戻り値": ["骨 (Armature)", "顔", "体", "髪"]
# }
def load_base():
    arm = vr_body.load(BASE)
    parts = {o.name.split(".")[0]: o for o in vr_body.meshes(arm)}
    hair = next(o for n, o in parts.items() if n.startswith("Hair"))
    return arm, parts["Face"], parts["Body"], hair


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
#   "責務": { "merge_inner": "無地の下着を体のメッシュに結合して、体の一部にする" },
#   "処理": ["ブラとショーツ以外の下着部品を外す", "残りを体に結合する", "体型調整の基準を取り直す"],
#   "引数": { "arm": "骨", "body": "体のメッシュ", "under": "下着のコレクション" },
#   "戻り値": []
# }
def merge_inner(arm, body, under):
    # ドロワーズと飾りは服の下で突き抜けるので使わない
    keep = [o for o in under.objects if o.name in ("panties", "bra", "bra_strap", "bra_strap.001")]
    for o in [o for o in under.objects if o not in keep]:
        bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in keep + [body]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    bpy.data.collections.remove(under)
    outfits._track(arm, [body])


# {
#   "責務": { "dress_base": "下着と体操着を着せる" },
#   "処理": ["下着を作る", "体操着の衣装を作る", "下着を体に結合する"],
#   "引数": { "arm": "骨", "body": "体のメッシュ", "hair": "髪のメッシュ" },
#   "戻り値": []
# }
def dress_base(arm, body, hair):
    under = V.add_underwear(arm, body)
    head = arm.matrix_world @ arm.data.bones["J_Bip_C_Head"].head_local
    outfits.build_outfit("base_wear", outfits.Ctx(V, arm, body, head, hair, None))
    merge_inner(arm, body, under)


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
    dress_base(arm, body, hair)
    V.add_outline(body, 0.00105)
    V.add_outline(hair, 0.0009)
    bpy.ops.wm.save_as_mainfile(filepath=out)


if __name__ == "__main__":
    main()
