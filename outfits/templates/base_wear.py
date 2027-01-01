# ===== このファイルの地図 =====
# 作る物: 体に密着した半袖シャツと短パン (体操着)
# 呼ばれる順:
#   build
#     build_shirt → skin_layer → keep_faces
#     build_shorts → skin_layer → keep_faces
# 関数の役割:
#   keep_faces   … 体の面を境目で切り、服にする面だけ残す
#   skin_layer   … 体を複製し、少し浮かせて色を塗り、服 1 枚にする
#   build_shirt  … シャツの範囲 (高さと腕の長さ) を決める
#   build_shorts … 短パンの範囲を決める
#   build        … シャツ、短パンの順に作る

# ベースモデル用の服: 体に密着した半袖シャツと短パン (肌から 0.6mm)
import bmesh

NAME = "体操着 (密着シャツと短パン)"
SKIN_GAP = 0.0006   # 体の表面からの浮き (m)。下着 (0.1mm) より 0.5mm 外側にして重ならないようにする


# ===== 服の面を切り出す共通の処理 =====
# {
#   "責務": { "keep_faces": "肌の面のうち、服にする範囲だけを残す" },
#   "処理": ["高さと左右の境目で面を切る", "範囲外と肌以外の面を消す", "使わない頂点を消す"],
#   "引数": { "bm": "体の複製の BMesh", "skin": "肌の材質番号", "cuts": "切る高さの一覧", "inside": "面の中心を受けて範囲内かを返す関数", "sides": "左右に切る位置の一覧" },
#   "戻り値": []
# }
def keep_faces(bm, skin, cuts, inside, sides=()):
    # 指定の高さごとに水平に切る。服の端がまっすぐになるよう、先に面を分けておく
    for z in cuts:
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    # sides は左右の切り口 (そで口)。中心から +x と -x の両側で縦に切る
    for x in sides:
        for sx in (-x, x):
            geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(sx, 0, 0), plane_no=(1, 0, 0))
    # 肌の材質でない面と、範囲の外の面を消す
    drop = [f for f in bm.faces if f.material_index not in skin or not inside(f.calc_center_median())]
    bmesh.ops.delete(bm, context="FACES", geom=drop)
    # 面が消えて宙に残った頂点も消す
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])


# {
#   "責務": { "skin_layer": "体の表面をなぞる薄い服を1枚作る" },
#   "処理": ["体を複製する", "範囲を切り出す", "法線の向きに SKIN_GAP だけ浮かせる", "単色で塗って衣装に入れる"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)", "name": "部品名", "color": "色 (sRGB 0-255)", "cuts": "切る高さの一覧", "inside": "範囲内かを返す関数", "sides": "左右に切る位置の一覧" },
#   "戻り値": { "layer": "作った服" }
# }
def skin_layer(f, name, color, cuts, inside, sides=()):
    # 体の形をそのまま使うので、体のオブジェクトをメッシュごと複製する
    layer = f.body.copy()
    layer.data = f.body.data.copy()
    layer.name = "base_wear_" + name
    # アーマチュア以外のモディファイアは外す (骨に合わせて動く設定だけ残す)
    for m in [m for m in layer.modifiers if m.type != "ARMATURE"]:
        layer.modifiers.remove(m)
    # 名前に SKIN を含む材質の番号を「肌」とみなして、範囲を切り出す
    skin = {i for i, m in enumerate(f.body.data.materials) if "SKIN" in m.name}
    bm = bmesh.new()
    bm.from_mesh(layer.data)
    keep_faces(bm, skin, cuts, inside, sides)
    # 法線 (面の外向き) に SKIN_GAP だけ動かして、肌から浮かせる
    bm.normal_update()
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * SKIN_GAP
    bm.to_mesh(layer.data)
    bm.free()
    # 材質は 1 色にまとめる。全部の面を 0 番の材質にする
    layer.data.materials.clear()
    layer.data.materials.append(f.mat(color))
    for poly in layer.data.polygons:
        poly.material_index = 0
    # 部品の種類を記録して、衣装の一式に入れる
    layer["part"] = "body"
    f.adopt(layer)
    return layer


# ===== 上: 半袖シャツ =====
# {
#   "責務": { "build_shirt": "密着した半袖シャツを作る" },
#   "処理": ["腰から首の付け根までと、ひじ手前までの腕を切り出す"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_shirt(f):
    # 境目: 裾 low、首まわり neck、上端 top、そでの先 arm (基準の体の値をこの体に読み替える)
    low, neck, top, arm = f.z(1.00), f.z(1.385), f.z(1.47), f.x(0.19)

    # 首の付け根より上で中心に近い面 (首) は服にしない
    # {
    #   "責務": { "inside": "面の中心がシャツの範囲かを返す" },
    #   "処理": ["高さと腕の長さを調べる", "首を除く"],
    #   "引数": { "c": "面の中心" },
    #   "戻り値": { "result": "範囲内なら True" }
    # }
    def inside(c):
        return low <= c.z <= top and abs(c.x) <= arm and not (c.z > neck and abs(c.x) < 0.05)

    # 高さは裾の low で切り、腕は arm の位置で切る
    skin_layer(f, "shirt", (248, 248, 252), (low,), inside, (arm,))


# ===== 下: 短パン =====
# {
#   "責務": { "build_shorts": "密着した太もも中ほどの短パンを作る" },
#   "処理": ["太ももの中ほどから腰までを切り出す"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build_shorts(f):
    # low = 太ももの中ほど、high = 腰
    low, high = f.z(0.66), f.z(1.00)

    # abs(x) の上限で、腰の横に下りている手の面を除く
    # {
    #   "責務": { "inside": "面の中心が短パンの範囲かを返す" },
    #   "処理": ["高さを調べて手を除く"],
    #   "引数": { "c": "面の中心" },
    #   "戻り値": { "result": "範囲内なら True" }
    # }
    def inside(c):
        return low <= c.z <= high and abs(c.x) <= 0.23

    # 上下の 2 か所で切る
    skin_layer(f, "shorts", (92, 104, 140), (low, high), inside)


# ===== 組み立て =====
# {
#   "責務": { "build": "シャツと短パンを順に作る" },
#   "処理": ["シャツを作る", "短パンを作る"],
#   "引数": { "f": "衣装の採寸と部品置き場 (outfit_templates.Fit)" },
#   "戻り値": []
# }
def build(f):
    # 上、下の順
    build_shirt(f)
    build_shorts(f)


build.skin_tight = True   # 体の面をなぞる服。outfits の押し出し処理をしない
