# 服の下に隠れる面を隠して突き抜けを防ぎ、衣装の表示を切り替える。
# このファイルにあるもの: _cover_tree, update_cover, show
import bpy
from mathutils.bvhtree import BVHTree
import outfit_templates as T
from outfit_state import PREFIX


# ---------------------------------------------------------------- 服の下に隠れる下着と肌を消す
COVER = "vrb_cover"


# ================================================================ 服の下に隠れる肌と下着を消す
# {
#   "責務": {"_cover_tree": "下の体を隠せる服の当たり判定を作る"},
#   "処理": ["透けず垂れない布を集める"],
#   "引数": {},
#   "戻り値": {"result": "下の体を隠せる服の当たり判定を作ったもの"}
# }
def _cover_tree():
    """表示中の服のうち、体に沿っていて中が覗けない布。垂れる布 (スカート、前掛け) と透けるレースは数えない。"""
    verts, polys = [], []
    for c in bpy.data.collections:
        # 隠している衣装は数えない
        if not c.name.startswith(PREFIX) or c.hide_render:
            continue
        for o in c.objects:
            # 垂れる服や透けるレース類は、下を隠す根拠にしない
            if (o.type != "MESH" or o.hide_render or o.vertex_groups.get(T.HANG)
                    or o.get("part") in ("trim", "skirt", "hem", "hemline", "apron", "decor")
                    or "frill" in o.name or "lace" in o.name or "tamoto" in o.name):
                continue
            b = len(verts)
            verts += [v.co.copy() for v in o.data.vertices]
            polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys) if polys else None


# {
#   "責務": {"update_cover": "服に覆われた体と下着を隠す"},
#   "処理": ["覆いを判定する", "縁を残す", "Mask を設定する"],
#   "引数": {"margin": "覆いの縁から残す頂点の段数"},
#   "戻り値": []
# }
def update_cover(margin=2):
    """体と下着のうち、外の服に完全に覆われた所だけを Mask で隠す。服の表示・丈・体型を変えたら呼ぶ。
    覆いの無い所は必ず表示される。margin: 覆いの縁から内側へ残す頂点の段数 (襟ぐりや裾から覗いても穴が見えない)。"""
    tree = _cover_tree()
    under = bpy.data.collections.get("underwear")
    # 下着と体の両方を対象にする
    targets = [o for o in (under.objects if under else []) if o.type == "MESH"]
    body = bpy.data.objects.get("Body")
    for o in targets + ([body] if body else []):
        me = o.data
        n = len(me.vertices)
        hit = [False] * n
        # 体と下着の頂点ごとに、服に隠れるかを調べる
        if tree:
            normals = [v.normal.copy() for v in me.vertices]
            for i, v in enumerate(me.vertices):
                # 頂点の法線と、その周り 4 方向のすべてが服に当たれば隠れていると判定する
                d = normals[i]
                u = d.orthogonal().normalized()
                w = d.cross(u)
                start = v.co - d * 0.006                  # 少し突き抜けていても拾う
                hit[i] = all(tree.ray_cast(start, r.normalized(), 0.075)[0] is not None
                             for r in (d, d + u * 0.8, d - u * 0.8, d + w * 0.8, d - w * 0.8))
            # 隣り合う頂点の一覧
            near = [set() for _ in range(n)]
            for e in me.edges:
                a, b = e.vertices
                near[a].add(b)
                near[b].add(a)
            # 隠す範囲を margin 段だけ内側へ縮め、服の端で肌が欠けて見えないようにする
            for _ in range(margin):
                hit = [h and all(hit[j] for j in near[i]) for i, h in enumerate(hit)]
        g = o.vertex_groups.get(COVER)
        if g:
            o.vertex_groups.remove(g)
        g = o.vertex_groups.new(name=COVER)
        g.add([i for i, h in enumerate(hit) if h], 1.0, "REPLACE")
        # マスクは他の modifier より前にかける
        mod = o.modifiers.get("cover_mask") or o.modifiers.new("cover_mask", "MASK")
        mod.vertex_group, mod.invert_vertex_group = COVER, True
        o.modifiers.move(o.modifiers.find("cover_mask"), 0)


# ================================================================ 表示の切り替えと色柄・飾りの編集
# {
#   "責務": {"show": "指定の衣装だけを表示する"},
#   "処理": ["他を隠す", "覆いを更新する"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": []
# }
def show(key):
    """衣装 key だけを表示する。"""
    for c in bpy.data.collections:
        if c.name.startswith(PREFIX):
            # 指定した衣装以外を隠す
            c.hide_viewport = c.hide_render = c.name != PREFIX + key
    update_cover()
