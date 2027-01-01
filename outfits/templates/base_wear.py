# ベースモデル用の服: 体に密着した半袖シャツと短パン (肌から 0.6mm)
import bmesh

NAME = "体操着 (密着シャツと短パン)"
SKIN_GAP = 0.0006   # 体の表面からの浮き (m)。下着 (0.1mm) より 0.5mm 外側にして重ならないようにする


# {
#   "責務": { "keep_faces": "肌の面のうち、服にする範囲だけを残す" },
#   "処理": ["高さと左右の境目で面を切る", "範囲外と肌以外の面を消す", "使わない頂点を消す"],
#   "引数": { "bm": "体の複製の BMesh", "skin": "肌の材質番号", "cuts": "切る高さの一覧", "inside": "面の中心を受けて範囲内かを返す関数", "sides": "左右に切る位置の一覧" },
#   "戻り値": []
# }
def keep_faces(bm, skin, cuts, inside, sides=()):
    for z in cuts:
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    for x in sides:
        for sx in (-x, x):
            geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx, 0, 0), plane_no=(1, 0, 0))
    drop = [f for f in bm.faces if f.material_index not in skin or not inside(f.calc_center_median())]
    bmesh.ops.delete(bm, context="FACES", geom=drop)
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])


# {
#   "責務": { "skin_layer": "体の表面をなぞる薄い服を1枚作る" },
#   "処理": ["体を複製する", "範囲を切り出す", "法線の向きに SKIN_GAP だけ浮かせる", "単色で塗って衣装に入れる"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)", "name": "部品名", "color": "色 (sRGB 0-255)", "cuts": "切る高さの一覧", "inside": "範囲内かを返す関数", "sides": "左右に切る位置の一覧" },
#   "戻り値": { "layer": "作った服" }
# }
def skin_layer(f, name, color, cuts, inside, sides=()):
    layer = f.body.copy()
    layer.data = f.body.data.copy()
    layer.name = "base_wear_" + name
    for m in [m for m in layer.modifiers if m.type != "ARMATURE"]:
        layer.modifiers.remove(m)
    skin = {i for i, m in enumerate(f.body.data.materials) if "SKIN" in m.name}
    bm = bmesh.new()
    bm.from_mesh(layer.data)
    keep_faces(bm, skin, cuts, inside, sides)
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * SKIN_GAP
    bm.to_mesh(layer.data)
    bm.free()
    layer.data.materials.clear()
    layer.data.materials.append(f.mat(color))
    for poly in layer.data.polygons:
        poly.material_index = 0
    layer["part"] = "body"
    f.adopt(layer)
    return layer


# {
#   "責務": { "build_shirt": "密着した半袖シャツを作る" },
#   "処理": ["腰から首の付け根までと、ひじ手前までの腕を切り出す"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_shirt(f):
    low, neck, top, arm = f.z(1.00), f.z(1.385), f.z(1.47), f.x(0.19)

    # {
    #   "責務": { "inside": "面の中心がシャツの範囲かを返す" },
    #   "処理": ["高さと腕の長さを調べる", "首を除く"],
    #   "引数": { "c": "面の中心" },
    #   "戻り値": { "result": "範囲内なら True" }
    # }
    def inside(c):
        return low <= c.z <= top and abs(c.x) <= arm and not (c.z > neck and abs(c.x) < 0.05)

    skin_layer(f, "shirt", (248, 248, 252), (low,), inside, (arm,))


# {
#   "責務": { "build_shorts": "密着した太もも中ほどの短パンを作る" },
#   "処理": ["太ももの中ほどから腰までを切り出す"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_shorts(f):
    low, high = f.z(0.66), f.z(1.00)

    # {
    #   "責務": { "inside": "面の中心が短パンの範囲かを返す" },
    #   "処理": ["高さを調べて手を除く"],
    #   "引数": { "c": "面の中心" },
    #   "戻り値": { "result": "範囲内なら True" }
    # }
    def inside(c):
        return low <= c.z <= high and abs(c.x) <= 0.23

    skin_layer(f, "shorts", (92, 104, 140), (low, high), inside)


# {
#   "責務": { "build": "シャツと短パンを順に作る" },
#   "処理": ["シャツを作る", "短パンを作る"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build(f):
    build_shirt(f)
    build_shorts(f)


build.skin_tight = True   # 体の面をなぞる服。outfits の押し出し処理をしない
