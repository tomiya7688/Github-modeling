# 参考画像プリセット: からし色のダッフルコート、赤いマフラー、紺のショートパンツ、虎の耳、ひまわりの髪飾り。
import os, sys
import bmesh
import bpy
from mathutils import Vector
import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _cute_parts as C
import _duffle_coat as D
import _duffle_acc as A
import _mark_fix as M

NAME = "ダッフルコートと赤いマフラー"
ORDER = 304
COAT_HEM, SHORTS_HEM = 0.915, 0.800      # コートと短パンの裾 (基準の体の m)


# {
#   "責務": {"crop_leg": "短パンの片脚を指定の高さで切り、裾の線を付け直す"},
#   "処理": ["裾の高さで面を切る", "下側を消す", "残った開口に緑の線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "脚のオブジェクト", "side": "R か L"},
#   "戻り値": []
# }
def crop_leg(f, ob, side):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=(0, 0, f.z(SHORTS_HEM)),
                           plane_no=(0, 0, 1), clear_inner=True)
    bm.to_mesh(ob.data)
    bm.free()
    w = lambda p: f.skirt_weights(p, 0.99, 0.15) if p.z > f.z(0.86) else f.weights_at(p, side)
    f.tube("shorts_piping", A._hem_loop(ob), 0.0022, f.mat(A.GREEN), w, closed=True, part="trim", line=0.0004)


# {
#   "責務": {"cover_front": "短パンの前を少し浮かせ、下の白い布が点になって出ないようにする"},
#   "処理": ["腰と脚が重なる高さの前側を外へ出す"],
#   "引数": {"f": "Fit", "objs": "短パンの布の列"},
#   "戻り値": []
# }
def cover_front(f, objs):
    for ob in objs:
        for v in ob.data.vertices:
            k = T.smooth01(1 - abs(v.co.z - f.z(0.885)) / f.z(0.050))
            if k > 0 and v.co.y > f.cy:
                v.co += Vector((v.co.x, v.co.y - f.cy, 0)).normalized() * (0.0045 * k)
        ob.data.update()


# {
#   "責務": {"shorts": "丈の短い紺のショートパンツを作る"},
#   "処理": ["共通の短パンを作る", "元の裾線を外す", "両脚を短く切る", "前の浮きを直す"],
#   "引数": {"f": "Fit"},
#   "戻り値": []
# }
def shorts(f):
    A.shorts(f)
    for o in M.named(f, "shorts_piping"):
        bpy.data.objects.remove(o)
    legs = {o["part"][-1]: o for o in M.named(f, "shorts_leg")}
    for side, ob in legs.items():
        crop_leg(f, ob, side)
    cover_front(f, M.named(f, "shorts_hip", "shorts_leg"))


# {
#   "責務": {"with_hem": "コートの裾の高さを一時的に上げて部品を作る"},
#   "処理": ["共通の裾の高さを差し替える", "部品を作る", "元へ戻す"],
#   "引数": {"make": "部品を作る関数", "args": "その引数"},
#   "戻り値": {"result": "部品を作る関数の戻り値"}
# }
def with_hem(make, *args):
    keep, D.HEM_Z = D.HEM_Z, COAT_HEM
    try:
        return make(*args)
    finally:
        D.HEM_Z = keep


# {
#   "責務": {"short_body": "腰までの丈の身頃を作る"},
#   "処理": ["裾を上げて身頃を作る"],
#   "引数": {"f": "Fit"},
#   "戻り値": {"ob": "身頃"}
# }
def short_body(f):
    return with_hem(D.body, f)


# {
#   "責務": {"short_back_seam": "短い身頃に合わせて背中の縫い目を通す"},
#   "処理": ["裾を上げて縫い目を作る"],
#   "引数": {"f": "Fit", "on": "身頃の Front"},
#   "戻り値": []
# }
def short_back_seam(f, on):
    with_hem(D.back_seam, f, on)


# {
#   "責務": {"coat": "ダッフルコートを部位ごとに組み立てる"},
#   "処理": ["身頃と袖", "前の飾り", "肩あてと袖口のベルト", "フード"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"on": "身頃の前面の Front"}
# }
def coat(f):
    body = short_body(f)
    on = D.Front(f, body)
    D.sleeves(f)
    D.placket(f, on)
    short_back_seam(f, on)
    D.toggles(f, on)
    D.pockets(f, on)
    D.shoulder_flaps(f, C.drape(f, C.pick(f, "body", "sleeve_R", "sleeve_L")))
    D.cuff_straps(f)
    D.hood(f, on)
    return on


# {
#   "責務": {"build": "ダッフルコートの衣装を組み立てる"},
#   "処理": ["ショートパンツ", "コート", "マフラー", "素足と短い靴下と靴", "耳と髪飾り"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    shorts(f)
    on = coat(f)
    A.muffler(f, on.tree)
    M.bare_legs(f, 0.82)
    T.socks(f, color=(246, 244, 240), top_z=0.13)
    T.shoes(f, color=(112, 78, 58), sole_color=(66, 46, 38), style="loafer", accent=(86, 58, 44), sole_h=0.022)
    A.ears(f)
    A.sunflower(f)
