"""メイド (girl_maid.py) の VRChat 向け軽量版を書き出す。Blender 版のファイルは一切変えない。

blender -b -t 1 --factory-startup --python-exit-code 1 --python export_vrc.py -- [--compare] [--cull-body]

  (既定)        output/vrc/maid_vrc.glb, .fbx, maid_vrc_atlas.png, maid_vrc_shade.png
  --cull-body   肌に密着する服 (ブラウス・帯・靴下) の下の素体面を消す。着せ替え不可になるので
                別ファイル (maid_vrc_cull.*)。付けなければ素体は全身の面を残す。
  --compare     元と軽量版を同じカメラで撮り output/vrc/cmp_*.png に並べる (左=元, 右=軽量)

作り方: 部品はすべて mb.loft の格子なので、ポリゴン削減ではなく格子の間引きで作り直す。
素体と頭だけ Decimate。厚み (Solidify) は胸元と襟のフリル以外で外す (Unity 側は両面表示にする)。輪郭線はシェーダーで出すので
面に含めない。メッシュ 1 個・材質 1 個 (色は 1 枚のアトラス)。骨は入っていない。

面数の上限は VRChat の性能ランク (PC Good/Medium/Poor = 三角形 70,000):
https://creators.vrchat.com/avatars/avatar-performance-ranking-system/
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import girl_maid as gm
import mmd_base as mb

OUT = os.path.join(HERE, "output", "vrc")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
LIMIT = 70000                     # PC の三角形上限
BODY_RATIO, HEAD_RATIO = 0.14, 0.23
TIGHT = ("Blouse", "Waist", "Sock")

LOW = False
GRID = {}                         # 名前 -> (断面の列, 周方向に閉じるか)
_loft, _body_build = mb.loft, mb.Body._build


# {
#   "責務": { "_record_loft": "mb.loft の代わりに部品の格子を記録する" },
#   "処理": ["元の loft で作る", "断面の座標と閉じ方を覚える"],
#   "引数": { "name": "部品名", "rings": "断面の列", "mat": "材質", "cap": "端をふさぐか", "closed": "周方向に閉じるか", "kw": "元の loft へ渡す残りの指定" },
#   "戻り値": { "ob": "作った部品" }
# }
def _record_loft(name, rings, mat=None, cap=True, closed=True, **kw):
    ob = _loft(name, rings, mat, cap, closed, **kw)
    GRID[ob.name] = ([[Vector(v) for v in r] for r in rings], closed, cap)
    return ob


# {
#   "責務": { "_decimate": "メッシュをポリゴン削減する" },
#   "処理": ["Decimate を追加して適用する"],
#   "引数": { "ob": "対象", "ratio": "残す割合" },
#   "戻り値": []
# }
def _decimate(ob, ratio):
    """モディファイアを使わず先に適用できるよう、bmesh ではなく演算子で間引く。"""
    mod = ob.modifiers.new("Low", "DECIMATE")
    mod.ratio = ratio
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)


# {
#   "責務": { "_low_body_build": "mb.Body._build の代わりに素体を作り軽量版では間引く" },
#   "処理": ["元の処理で作る", "軽量版なら間引く"],
#   "引数": { "self": "素体の生成中インスタンス" },
#   "戻り値": { "ob": "素体" }
# }
def _low_body_build(self):
    # 服を着せる前に素体を間引く (靴下は素体から切り出すので、面がずれず食い込まない)
    ob = _body_build(self)
    if LOW:
        _decimate(ob, BODY_RATIO)
    return ob


mb.loft = _record_loft
mb.Body._build = _low_body_build


# {
#   "責務": { "pick": "0..n-1 から m 個を等間隔に選ぶ" },
#   "処理": ["足りなければ全部返す", "開閉に応じて番号を計算する"],
#   "引数": { "n": "全体の数", "m": "選ぶ数", "closed": "輪になっているか" },
#   "戻り値": { "indices": "選んだ番号" }
# }
def pick(n, m, closed):
    """0..n-1 から m 個を等間隔に選ぶ。"""
    if m >= n:
        return list(range(n))
    if closed:
        return [round(i * n / m) % n for i in range(m)]
    return [round(i * (n - 1) / (m - 1)) for i in range(m)]


# {
#   "責務": { "_rows": "残す断面の番号を選ぶ" },
#   "処理": ["開いた列として pick する"],
#   "引数": { "R": "断面の数", "m": "残す数" },
#   "戻り値": { "indices": "断面の番号" }
# }
def _rows(R, m):
    return pick(R, m, False)


# {
#   "責務": { "_plan_hair": "髪の部品の間引き方を返す" },
#   "処理": ["房と髪の下地で数を決める"],
#   "引数": { "base": "部品名", "R": "断面の数", "n": "周の点数", "closed": "周方向に閉じるか" },
#   "戻り値": { "plan": "(断面番号, 周番号)。対象外は None" }
# }
def _plan_hair(base, R, n, closed):
    if base == "Strand":
        return _rows(R, max(9, round(R * 0.40))), pick(n, 8, closed)
    if base == "HairCap":
        return _rows(R, 12), pick(n, 40, closed)
    return None


# {
#   "責務": { "_plan_clothes": "服の部品の間引き方を返す" },
#   "処理": ["フリル・スカート・エプロン・身頃・腰帯・袖で数を決める"],
#   "引数": { "base": "部品名", "R": "断面の数", "n": "周の点数", "closed": "周方向に閉じるか" },
#   "戻り値": { "plan": "(断面番号, 周番号)。対象外は None" }
# }
def _plan_clothes(base, R, n, closed):
    if base == "Frill":                                   # 波 1 つを 10 -> 5 分割、幅方向 5 -> 2
        return _rows(R, R // 2 + 1), [0, 2, 5]
    if base in ("Skirt", "Petticoat"):
        return _rows(R, 10), pick(n, 96, closed)
    if base == "Apron":
        return _rows(R, 33), pick(n, 7, closed)
    if base == "Blouse":
        return _rows(R, 13), pick(n, 40, closed)
    if base == "Waist":
        return _rows(R, 4), pick(n, 40, closed)
    if base == "Puff":                                    # 14 本のしわを 1 本 3 点で残す
        return _rows(R, 10), pick(n, 42, closed)
    return None


# {
#   "責務": { "_plan_ornaments": "飾りの部品の間引き方を返す" },
#   "処理": ["キャンディ・ハート・リボンで数を決める"],
#   "引数": { "base": "部品名", "R": "断面の数", "n": "周の点数", "closed": "周方向に閉じるか" },
#   "戻り値": { "plan": "(断面番号, 周番号)。対象外は None" }
# }
def _plan_ornaments(base, R, n, closed):
    if base.startswith("Candy"):                          # 大きくて顔の横に来るので少し細かく
        return _rows(R, 5), pick(n, 28, closed)
    if base == "Heart":
        return _rows(R, 5), pick(n, 20, closed)
    if base == "Bow" and n == 24:                         # しわの影の面 (1,10,13,22) は残す
        return ([0, 2, 3, 5, 7, 8, 10, 13, 15],
                [0, 1, 2, 4, 6, 8, 10, 11, 12, 13, 14, 16, 18, 20, 22, 23])
    if base == "Ribbon":
        return _rows(R, max(8, round(R * 0.5))), [0, 3, 6]
    return None


# {
#   "責務": { "plan": "部品ごとの残す断面と周方向の番号を決める" },
#   "処理": ["髪・服・飾りの順に調べる", "該当が無ければ半分にする"],
#   "引数": { "base": "部品名", "R": "断面の数", "n": "周の点数", "closed": "周方向に閉じるか" },
#   "戻り値": { "plan": "(残す断面の番号, 残す周方向の番号)" }
# }
def plan(base, R, n, closed):
    """部品ごとの (残す断面の番号, 残す周方向の番号)。"""
    for rule in (_plan_hair, _plan_clothes, _plan_ornaments):
        found = rule(base, R, n, closed)
        if found:
            return found
    return _rows(R, max(4, round(R * 0.5))), pick(n, max(6, n // 2), closed)


# {
#   "責務": { "on_white": "厚みを残す胸元と襟のフリルか判定する" },
#   "処理": ["名前と頂点の範囲を調べる"],
#   "引数": { "ob": "部品", "b": "素体" },
#   "戻り値": { "keep": "厚みを残すか" }
# }
def on_white(ob, b):
    """胸元と襟のフリル。白地に白なので、厚みを外すと輪郭線が出ず見えなくなる。厚みを残す。"""
    vs = [v.co / b.k for v in ob.data.vertices]
    return (ob.name.startswith("Frill") and max(abs(v.x) for v in vs) < 0.07
            and all(0.97 < v.z < 1.25 for v in vs))


# {
#   "責務": { "outer_surface": "面を厚みの半分だけ外へ出す" },
#   "処理": ["法線が外向きになる符号で頂点を動かす"],
#   "引数": { "ob": "部品", "half": "厚みの半分" },
#   "戻り値": []
# }
def outer_surface(ob, half):
    """外す厚みの半分だけ外へ出し、胴の服の重なり順を元と同じに保つ。"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    moved = {v: v.co + v.normal * (half if v.normal.xy.dot(v.co.xy) >= 0 else -half) for v in bm.verts}
    for v, co in moved.items():
        v.co = co
    bm.to_mesh(ob.data)
    bm.free()


# {
#   "責務": { "_grid_faces": "間引いた格子の側面と材質番号を作る" },
#   "処理": ["隣り合う断面を四角面でつなぐ", "中央に当たる元の面の材質を引き継ぐ"],
#   "引数": { "I": "残す断面番号", "K": "残す周番号", "n": "元の周の点数", "closed": "周方向に閉じるか", "old": "元の面の材質番号" },
#   "戻り値": { "faces": "面の一覧", "fm": "面ごとの材質番号" }
# }
def _grid_faces(I, K, n, closed, old):
    nk = n if closed else n - 1
    m = len(K)
    faces, fm = [], []
    for a in range(len(I) - 1):
        for b in range(m if closed else m - 1):
            c = (b + 1) % m
            faces.append((a * m + b, a * m + c, (a + 1) * m + c, (a + 1) * m + b))
            i0 = (I[a] + I[a + 1]) // 2
            k1 = K[c] if K[c] > K[b] else K[c] + n
            k0 = ((K[b] + k1 - 1) // 2) % n
            fm.append(old[min(i0 * nk + min(k0, nk - 1), len(old) - 1)])
    return faces, fm


# {
#   "責務": { "_cap_ends": "ふたをする端の一覧を返す" },
#   "処理": ["筒は両端、髪の下地は終端だけにする"],
#   "引数": { "base": "部品名", "rings": "元の断面", "cap": "端をふさぐか", "closed": "周方向に閉じるか", "rows": "残す断面の数", "m": "周の点数" },
#   "戻り値": { "ends": "(開始番号, 中心点, 向きを返すか) の一覧" }
# }
def _cap_ends(base, rings, cap, closed, rows, m):
    n = len(rings[0])
    last = (rows - 1) * m
    if cap and closed:
        return [(0, sum(rings[0], Vector()) / n, True), (last, sum(rings[-1], Vector()) / n, False)]
    if base == "HairCap":
        return [(last, sum(rings[-1], Vector()) / n + Vector((0, 0, 0.001)), False)]
    return []


# {
#   "責務": { "_add_caps": "端のふたの三角面を足す" },
#   "処理": ["中心点を加える", "周の辺と中心で面を作る"],
#   "引数": { "verts": "頂点一覧 (追記する)", "faces": "面一覧 (追記する)", "fm": "材質番号一覧 (追記する)", "ends": "ふたの指定", "m": "周の点数" },
#   "戻り値": []
# }
def _add_caps(verts, faces, fm, ends, m):
    for start, center, rev in ends:
        j = len(verts)
        verts.append(center)
        for b in range(m):
            f = (start + b, start + (b + 1) % m, j)
            faces.append(f[::-1] if rev else f)
            fm.append(0)


# {
#   "責務": { "_build_mesh": "頂点と面の一覧からメッシュを作る" },
#   "処理": ["つぶれた面や重複を除いて面を作る", "頂点を結合し法線をそろえる", "材質を付ける"],
#   "引数": { "name": "メッシュ名", "verts": "頂点", "faces": "面", "fm": "面の材質番号", "mats": "材質" },
#   "戻り値": { "me": "作ったメッシュ" }
# }
def _build_mesh(name, verts, faces, fm, mats):
    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    for f, mi in zip(faces, fm):
        if len({bv[i] for i in f}) == len(f) and bm.faces.get([bv[i] for i in f]) is None:
            face = bm.faces.new([bv[i] for i in f])
            face.material_index, face.smooth = mi, True
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    return me


# {
#   "責務": { "rebuild": "記録した格子を間引いて部品のメッシュを作り直す" },
#   "処理": ["間引き方を決める", "側面を作る", "端をふさぐ", "メッシュを差し替える"],
#   "引数": { "ob": "作り直す部品" },
#   "戻り値": []
# }
def rebuild(ob):
    """記録した格子を間引いてメッシュを作り直す (面の材質は元の面から引き継ぐ)。"""
    rings, closed, cap = GRID[ob.name]
    base = ob.name.split(".")[0]
    n = len(rings[0])
    I, K = plan(base, len(rings), n, closed)
    mats = list(ob.data.materials)
    old = [p.material_index for p in ob.data.polygons]
    verts = [rings[i][k] for i in I for k in K]
    faces, fm = _grid_faces(I, K, n, closed, old)
    ends = _cap_ends(base, rings, cap, closed, len(I), len(K))
    _add_caps(verts, faces, fm, ends, len(K))
    ob.data = _build_mesh(ob.name + "_low", verts, faces, fm, mats)


# {
#   "責務": { "meshes": "シーン内のメッシュを返す" },
#   "処理": ["種類が MESH のものを集める"],
#   "引数": {},
#   "戻り値": { "objs": "メッシュの一覧" }
# }
def meshes():
    return [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]


# {
#   "責務": { "count_tris": "輪郭線を除く三角形数を数える" },
#   "処理": ["輪郭線を一時的に隠す", "適用後の形で数える", "表示を戻す"],
#   "引数": { "objs": "対象の一覧" },
#   "戻り値": { "total": "三角形数" }
# }
def count_tris(objs):
    """輪郭線を除き、モディファイア適用後の三角形数。"""
    mods = [o.modifiers["Outline"] for o in objs if "Outline" in o.modifiers]
    for m in mods:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    total = 0
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        total += len(me.loop_triangles)
        ev.to_mesh_clear()
    for m in mods:
        m.show_viewport = True
    return total


# {
#   "責務": { "_strip_thickness": "厚みを外して外した厚さを返す" },
#   "処理": ["白地のフリル以外の Thick を削除する"],
#   "引数": { "ob": "部品", "b": "素体" },
#   "戻り値": { "thick": "外した厚み (外さなければ 0)" }
# }
def _strip_thickness(ob, b):
    thick = 0.0
    if "Thick" in ob.modifiers and not on_white(ob, b):
        thick = ob.modifiers["Thick"].thickness
        ob.modifiers.remove(ob.modifiers["Thick"])
    return thick


# {
#   "責務": { "_lighten_head": "頭を軽量化する" },
#   "処理": ["輪郭線を外す", "間引く", "輪郭線を付け直す"],
#   "引数": { "head": "頭" },
#   "戻り値": []
# }
def _lighten_head(head):
    ob = head.obj
    outline = ob.modifiers.get("Outline")
    if outline:
        ob.modifiers.remove(outline)
        ob.data.materials.pop()
    _decimate(ob, HEAD_RATIO)
    mb.outline(ob, ob["line"])


# {
#   "責務": { "_lighten_part": "格子で作った部品を軽量化する" },
#   "処理": ["格子を間引いて作り直す", "胴の服は外した厚みの分だけ外へ出す"],
#   "引数": { "ob": "部品", "thick": "外した厚み" },
#   "戻り値": []
# }
def _lighten_part(ob, thick):
    rebuild(ob)
    if ob.name.split(".")[0] in ("Blouse", "Waist", "Skirt", "Petticoat", "Apron"):
        outer_surface(ob, thick / 2)


# {
#   "責務": { "_lighten_all": "全部品を軽量化する" },
#   "処理": ["見えない線を削除する", "厚みを外す", "頭と部品を間引く"],
#   "引数": { "b": "素体", "head": "頭" },
#   "戻り値": []
# }
def _lighten_all(b, head):
    for ob in meshes():
        if ob.name.split(".")[0] == "SkirtLine":          # 全面がスカートの内側で見えない
            bpy.data.objects.remove(ob)
            continue
        thick = _strip_thickness(ob, b)
        if ob == head.obj:
            _lighten_head(head)
        elif ob != b.obj and ob.name in GRID:
            _lighten_part(ob, thick)


# {
#   "責務": { "make": "メイドを作り必要なら軽量化する" },
#   "処理": ["格子の記録を初期化して作る", "スレッド数を固定する", "軽量化と素体面の削除をする"],
#   "引数": { "low": "軽量版か", "cull": "服の下の面を消すか" },
#   "戻り値": { "b": "素体", "head": "頭" }
# }
def make(low, cull=False):
    global LOW
    LOW = low
    GRID.clear()
    b, head = gm.make_maid()
    sc = bpy.context.scene
    sc.render.threads_mode, sc.render.threads = "FIXED", 1
    if not low:
        return b, head
    _lighten_all(b, head)
    if cull:
        cull_body(b)
    return b, head


# {
#   "責務": { "_tight_tree": "密着する服をまとめた当たり判定の木を作る" },
#   "処理": ["対象の服の頂点と面を1つに集める"],
#   "引数": {},
#   "戻り値": { "tree": "BVH 木" }
# }
def _tight_tree():
    verts, polys = [], []
    for o in meshes():
        if o.name.split(".")[0] in TIGHT:
            n = len(verts)
            verts += [v.co.copy() for v in o.data.vertices]
            polys += [[n + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


# {
#   "責務": { "cull_body": "密着した服の下の素体面を消す" },
#   "処理": ["法線の先に服がある頂点を探す", "周りも覆われた面だけ削除する"],
#   "引数": { "b": "素体" },
#   "戻り値": []
# }
def cull_body(b):
    """密着した服の下の素体面を消す。境目に穴が見えないよう、縁の1周分は残す。"""
    tree = _tight_tree()
    bm = bmesh.new()
    bm.from_mesh(b.obj.data)
    bm.normal_update()
    under = {v for v in bm.verts if tree.ray_cast(v.co, v.normal, 0.025 * b.k)[0] is not None}
    covered = {f for f in bm.faces if all(v in under for v in f.verts)}
    doomed = [f for f in covered if all(g in covered for v in f.verts for g in v.link_faces)]
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bm.to_mesh(b.obj.data)
    bm.free()


# ====================================================================
# 1 メッシュ・1 材質にまとめる
# ====================================================================
# {
#   "責務": { "Atlas": "色テクスチャと影テクスチャの中身と色見本の割り当てを持つ" },
#   "フィールド": { "size": "画像の一辺", "cell": "色見本の一辺", "atlas": "基本色の画素", "shade": "影色の画素", "swatch": "材質名から UV への割り当て" },
#   "処理": ["材質の色を見本に置く", "顔テクスチャを左上に写す", "画像ファイルに保存する"]
# }
class Atlas:
    # {
    #   "責務": { "__init__": "白紙のアトラスを用意する" },
    #   "処理": ["2枚の配列と割り当て表を作る"],
    #   "引数": { "self": "このアトラス" },
    #   "戻り値": []
    # }
    def __init__(self):
        self.size, self.cell = 2048, 128
        self.atlas = np.ones((self.size, self.size, 4), np.float32)
        self.shade = np.ones((self.size, self.size, 4), np.float32)
        self.swatch = {}

    # {
    #   "責務": { "color_uv": "単色材質の見本を置いて UV を返す" },
    #   "処理": ["初めての材質なら右半分に色を塗る", "見本の中央を返す"],
    #   "引数": { "self": "このアトラス", "mat": "材質" },
    #   "戻り値": { "xy": "見本の中央の UV" }
    # }
    def color_uv(self, mat):
        if mat.name not in self.swatch:
            size, cell = self.size, self.cell
            i = len(self.swatch)
            cx, cy = 1024 + (i % 8) * cell, (i // 8) * cell
            assert i < 8 * 16, "色が多すぎる"
            self.atlas[cy:cy + cell, cx:cx + cell, :3] = np.array(mat["base_rgb"], np.float32) / 255
            self.shade[cy:cy + cell, cx:cx + cell, :3] = np.array(mat["shadow_rgb"], np.float32) / 255
            self.swatch[mat.name] = ((cx + cell / 2) / size, (cy + cell / 2) / size)
        return self.swatch[mat.name]

    # {
    #   "責務": { "put_face": "顔テクスチャを左上に写し影色版も作る" },
    #   "処理": ["画素を読む", "基本色と影色の比を掛けて影を作る"],
    #   "引数": { "self": "このアトラス", "mat": "顔の材質", "tex": "画像テクスチャノード" },
    #   "戻り値": []
    # }
    def put_face(self, mat, tex):
        w, h = tex.image.size
        assert (w, h) == (1024, 1024)
        a = np.empty(w * h * 4, np.float32)
        tex.image.pixels.foreach_get(a)
        face = a.reshape(h, w, 4)[..., :3]
        self.atlas[1024:, :1024, :3] = face
        ratio = np.array(mat["shadow_rgb"], np.float32) / np.array(mat["base_rgb"], np.float32)
        self.shade[1024:, :1024, :3] = face * ratio

    # {
    #   "責務": { "save": "2枚の画像を PNG に保存する" },
    #   "処理": ["画像を作って画素を入れ保存する"],
    #   "引数": { "self": "このアトラス", "tag": "ファイル名の接尾辞" },
    #   "戻り値": { "images": "[基本色, 影色] の画像" }
    # }
    def save(self, tag):
        images = []
        for name, data in (("maid_vrc_atlas", self.atlas), ("maid_vrc_shade", self.shade)):
            img = bpy.data.images.new(name + tag, self.size, self.size, alpha=True)
            img.pixels.foreach_set(data.ravel())
            img.filepath_raw = os.path.join(OUT, name + tag + ".png")
            img.file_format = "PNG"
            img.save()
            images.append(img)
        return images


# {
#   "責務": { "_apply_modifiers": "輪郭線を外し他のモディファイアを適用する" },
#   "処理": ["Outline は削除する", "残りは適用する"],
#   "引数": { "o": "対象" },
#   "戻り値": []
# }
def _apply_modifiers(o):
    for mod in list(o.modifiers):
        if mod.name == "Outline":                     # 線はシェーダーで出すので書き出さない
            o.modifiers.remove(mod)
            o.data.materials.pop()
        else:
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)


# {
#   "責務": { "_remap_uv": "部品の UV をアトラス上の位置に書き換える" },
#   "処理": ["元の UV を控えて作り直す", "顔は左上へ縮小する", "単色は見本の中央へ集める"],
#   "引数": { "o": "対象", "sheet": "アトラス" },
#   "戻り値": []
# }
def _remap_uv(o, sheet):
    me = o.data
    mats = list(me.materials)
    src = me.uv_layers.active
    old = [tuple(d.uv) for d in src.data] if src else None
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        mat = mats[p.material_index]
        tex = next((x for x in mat.node_tree.nodes if x.type == "TEX_IMAGE"), None)
        if tex:
            sheet.put_face(mat, tex)
            for li in p.loop_indices:
                u, v = (min(max(c, 0.002), 0.998) for c in old[li])
                uv.data[li].uv = (u * 0.5, v * 0.5 + 0.5)
        else:
            xy = sheet.color_uv(mat)
            for li in p.loop_indices:
                uv.data[li].uv = xy


# {
#   "責務": { "_atlas_material": "アトラスを貼る共通材質を作る" },
#   "処理": ["つやを消した材質に画像をつなぐ"],
#   "引数": { "image": "基本色の画像" },
#   "戻り値": { "mat": "材質" }
# }
def _atlas_material(image):
    mat = bpy.data.materials.new("MaidVRC")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


# {
#   "責務": { "_join": "全部品を1つの材質にして結合する" },
#   "処理": ["材質を差し替える", "全部を選択して結合する", "名前を付ける"],
#   "引数": { "objs": "部品一覧", "mat": "共通材質" },
#   "戻り値": { "ob": "結合したオブジェクト" }
# }
def _join(objs, mat):
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(mat)
        for p in o.data.polygons:
            p.material_index = 0
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "MaidVRC"
    return ob


# {
#   "責務": { "merge_atlas": "全部品を1メッシュ・1材質にまとめる" },
#   "処理": ["モディファイアを適用して UV を移す", "画像を保存する", "共通材質で結合する"],
#   "引数": { "tag": "ファイル名の接尾辞" },
#   "戻り値": { "ob": "まとめたオブジェクト" }
# }
def merge_atlas(tag):
    """顔テクスチャ (左上 1024) と単色の色見本 (右半分) を 1 枚にし、全部品を結合する。"""
    sheet = Atlas()
    objs = meshes()
    for o in objs:
        _apply_modifiers(o)
        _remap_uv(o, sheet)
    images = sheet.save(tag)
    return _join(objs, _atlas_material(images[0]))


# {
#   "責務": { "export": "結合して GLB と FBX に書き出し上限を確かめる" },
#   "処理": ["結合する", "2形式で書き出す", "三角形数を表示して確認する"],
#   "引数": { "tag": "ファイル名の接尾辞" },
#   "戻り値": []
# }
def export(tag):
    ob = merge_atlas(tag)
    path = os.path.join(OUT, "maid_vrc" + tag)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format="GLB", use_selection=True)
    bpy.ops.export_scene.fbx(filepath=path + ".fbx", use_selection=True, path_mode="COPY",
                             embed_textures=True, apply_scale_options="FBX_SCALE_ALL",
                             mesh_smooth_type="FACE", add_leaf_bones=False)
    ob.data.calc_loop_triangles()
    n = len(ob.data.loop_triangles)
    print(f"VRC {path}.glb: 三角形 {n}, メッシュ 1, 材質 {len(ob.data.materials)}")
    assert n <= LIMIT, f"上限超え {n} > {LIMIT}"


# ====================================================================
# 見比べ
# ====================================================================
# {
#   "責務": { "shots": "指定の構図をまとめて撮る" },
#   "処理": ["サンプル数を下げる", "構図ごとに撮影する"],
#   "引数": { "prefix": "ファイル名の先頭", "frames": "構図名から撮影指定への辞書" },
#   "戻り値": []
# }
def shots(prefix, frames):
    bpy.context.scene.cycles.samples = 12
    for name, (view, size, target, frame) in frames.items():
        mb.shoot(os.path.join(OUT, f"{prefix}_{name}.png"), view, size, target=target, frame=frame)


# {
#   "責務": { "_compare_frames": "見比べ用の構図を作る" },
#   "処理": ["全身4方向と顔・腰の寄りを決める"],
#   "引数": { "b": "素体", "head": "頭" },
#   "戻り値": { "frames": "構図名から撮影指定への辞書" }
# }
def _compare_frames(b, head):
    lo, hi = mb.bounds()
    mid = Vector(((lo.x + hi.x) / 2, 0, (lo.z + hi.z) / 2))
    frames = {}
    for name, view in (("front", "front"), ("angle", 32), ("side", "side"), ("back", "back")):
        frames[name] = (view, (600, 900), mid, (hi.z - lo.z) * 1.08)
    frames["face"] = (8, (700, 700), head.center + Vector((0, 0, -0.012)), 0.45 * b.hk)
    frames["waist"] = (20, (700, 700), Vector((0, 0, 0.82 * b.k)), 0.55)
    return frames


# {
#   "責務": { "_print_part_tris": "部品の種類ごとの三角形数を多い順に表示する" },
#   "処理": ["コレクションと部品名で集計する", "表示する"],
#   "引数": {},
#   "戻り値": []
# }
def _print_part_tris():
    groups = {}
    for o in meshes():
        key = o.users_collection[0].name + "/" + o.name.split(".")[0]
        groups[key] = groups.get(key, 0) + count_tris([o])
    for key, v in sorted(groups.items(), key=lambda kv: -kv[1]):
        print("LOWPART", key, v)


# {
#   "責務": { "_side_by_side_all": "元と軽量版の画像を横に並べる" },
#   "処理": ["構図ごとに結合画像を作る"],
#   "引数": { "frames": "構図の辞書", "tag": "ファイル名の接尾辞" },
#   "戻り値": []
# }
def _side_by_side_all(frames, tag):
    for name in frames:
        mb.side_by_side([os.path.join(OUT, f"orig_{name}.png"), os.path.join(OUT, f"low{tag}_{name}.png")],
                        os.path.join(OUT, f"cmp{tag}_{name}.png"))


# {
#   "責務": { "main": "引数に従い軽量版を作って書き出す" },
#   "処理": ["比較指定なら元を撮る", "軽量版を作り三角形数を表示する", "比較画像を作る", "書き出す"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    os.makedirs(OUT, exist_ok=True)
    cull = "--cull-body" in ARGS
    tag = "_cull" if cull else ""
    frames = {}
    if "--compare" in ARGS:
        frames = _compare_frames(*make(False))
        print("ORIGINAL 三角形", count_tris(meshes()))
        shots("orig", frames)
    make(True, cull)
    print("LOW 三角形", count_tris(meshes()))
    _print_part_tris()
    if frames:
        shots("low" + tag, frames)
        _side_by_side_all(frames, tag)
    export(tag)


if __name__ == "__main__":
    main()
