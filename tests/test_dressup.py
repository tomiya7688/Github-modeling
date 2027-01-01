# ===== このファイルの地図 =====
# dressup_ui.py の確認テスト。main が STAGES の順に実行し、最後に失敗を表示する。
# 道具  : check, coords, visible_meshes, tree_of, body_samples, outfit_tree, covered, poke, stretch
# 状態  : check_state (check_inner), check_head
# 画像  : shot, sheet, _render_sheets
# 項目  : switch, inner, random, strip, skirt, adjust, lining, size, color, toggle, head, edit, generic
#         各項目は _test_<名前> (generic は generic 関数)。対応表は _stage_table

# dressup_ui.py の動作確認テスト (Blender 上で実行する)。
# 切り替え、インナー、体型、服の編集を通し、表示の重複や突き抜けを調べる。
"""dressup_ui.py の確認。
実行: blender -b output/vr_maid_1/maid.blend -t 2 --python-exit-code 1 --python test_dressup.py -- [--render=出力フォルダ]
登録・オペレータ・衣装×髪型の全組合せ・体型の最小/最大・身長 130/158/180/210・服の編集を通し、
表示の重複や残りオブジェクトが無いことと、肌や下着が服を突き抜ける割合を調べる。
区切って実行: --stage=switch,inner,... (項目名は STAGES)、--outfits=maid,... (skirt, size, toggle, edit の対象)
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
# ===== 読み込みと引数 =====
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import dressup_ui as du

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = next((a.split("=", 1)[1] for a in ARGS if a.startswith("--render=")), "")
# テストで作る服の名前、指定された項目と衣装、失敗と測定値の記録先
KEY = "zz_dressup_test"
ONLY = [x for a in ARGS if a.startswith("--stage=") for x in a.split("=", 1)[1].split(",") if x]
OUTFITS = [x for a in ARGS if a.startswith("--outfits=") for x in a.split("=", 1)[1].split(",") if x]
STAGES = ("switch", "inner", "random", "strip", "skirt", "adjust", "lining", "size", "color", "toggle",
          "head", "edit", "generic")
FAILS = []
REPORT = []


# ===== 共通の道具 =====
# {
#   "責務": {"check": "条件を確かめ、失敗を記録する"},
#   "処理": ["偽なら FAILS に追加して表示する"],
#   "引数": {"ok": "確かめる条件", "msg": "失敗時の内容"},
#   "戻り値": []
# }
def check(ok, msg):
    if not ok:
        FAILS.append(msg)
        print("NG", msg, flush=True)


# {
#   "責務": {"coords": "オブジェクトの頂点座標を返す"},
#   "処理": ["vr_body の _coords で取り出す"],
#   "引数": {"o": "メッシュオブジェクト"},
#   "戻り値": {"co": "(N,3) の配列"}
# }
def coords(o):
    # ===== 描かれる物と体の点 =====
    return du.vb()._coords(o.data.vertices, len(o.data.vertices)).astype(float)


# {
#   "責務": {"visible_meshes": "描画されるメッシュを列挙する"},
#   "処理": ["自身と所属コレクションが非表示でないものを集める"],
#   "引数": {},
#   "戻り値": {"objects": "メッシュの一覧"}
# }
def visible_meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render
            and not any(c.hide_render for c in o.users_collection)]


# 全オブジェクトの頂点番号をずらしながら、1つの木にまとめる
# ---------------------------------------------------------------- 突き抜け
# {
#   "責務": {"tree_of": "複数メッシュから BVH 木を作る"},
#   "処理": ["頂点と面を連結する"],
#   "引数": {"objs": "オブジェクトの一覧"},
#   "戻り値": {"tree": "BVH 木。面が無ければ None"}
# }
def tree_of(objs):
    V, P = [], []
    for o in objs:
        b = len(V)
        V += [v.co.copy() for v in o.data.vertices]
        P += [[b + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(V, P) if P else None


# {
#   "責務": {"body_samples": "突き抜けを調べる肌とインナーの点を集める"},
#   "処理": ["腕と頭を除く肌を取る", "型で作っていないインナーの面を加える"],
#   "引数": {},
#   "戻り値": {"out": "(名前, 頂点座標, 法線) の一覧"}
# }
def body_samples():
    """(名前, 頂点座標, 法線): 腕と頭を除く肌と、インナーの面。"""
    arm = du.find_arm()
    inf = du.vb()._info(arm)
    out = []
    # 肌は頂点グループ 1〜3 の重みが小さい点だけを使う (腕と頭を除く)
    body = bpy.data.objects["Body"]
    w = inf["w"]["Body"]
    ids = inf["skin"]["Body"][1]
    ids = ids[(w[ids, 1] + w[ids, 2] + w[ids, 3]) < 0.3]
    nor = np.array([v.vector[:] for v in body.data.vertex_normals])
    out.append(("skin", coords(body)[ids], nor[ids]))
    # 今選んでいるインナーの面も足す
    for slot, item in du.find_arm()["du_inner"].items():
        for o in du.inner_objects(slot, item):
            if o.name.startswith(("bra", "panties", "drawers",
                                  "inner_")) and "_" not in o.name.replace("inner_", ""):
                out.append(("inner", coords(o), np.array([v.vector[:] for v in o.data.vertex_normals])))
    return out


# ===== 服の突き抜けと伸び =====
# {
#   "責務": {"outfit_tree": "今着ている服の BVH 木を作る"},
#   "処理": ["飾り以外の表示中の部品をまとめる"],
#   "引数": {},
#   "戻り値": {"tree": "BVH 木"}
# }
def outfit_tree():
    return tree_of([o for o in du.shown_objects(du.find_arm()) if not o.hide_render and "decor_id" not in o
                    and len(o.data.polygons)])


# {
#   "責務": {"covered": "各点が服に覆われているか調べる"},
#   "処理": ["法線方向にレイを飛ばす"],
#   "引数": {"tree": "服の BVH 木", "P": "点の座標", "N": "点の法線"},
#   "戻り値": {"mask": "覆われていれば True"}
# }
def covered(tree, P, N):
    return np.array([tree.ray_cast(Vector(p + n * 1e-4), Vector(n), 0.08)[0] is not None for p,
                     n in zip(P, N)])


# {
#   "責務": {"poke": "服の外へ突き抜けた点の割合を求める"},
#   "処理": ["覆われていた点のうち外に出て内側に服がある点を数える"],
#   "引数": {"tree": "服の BVH 木", "P": "点の座標", "N": "点の法線", "mask": "素の体型で覆われていた点"},
#   "戻り値": {"rate": "割合"}
# }
def poke(tree, P, N, mask):
    """素の体型で服に覆われていた点のうち、今は服の外へ出ている割合。"""
    bad = 0
    for p, n, m in zip(P, N, mask):
        # 以前は覆われていて、今は外に服が無く、内側に服がある点を数える
        if m and tree.ray_cast(Vector(p + n * 1e-4), Vector(n), 0.08)[0] is None \
                and tree.ray_cast(Vector(p), Vector(-n), 0.03)[0] is not None:
            bad += 1
    return bad / max(int(mask.sum()), 1)


# {
#   "責務": {"stretch": "服の辺の伸びの偏りを求める"},
#   "処理": ["辺ごとの伸び率の99%点を中央値で割り、最大を取る"],
#   "引数": {"before": "部品ごとの (辺, 元の長さ)"},
#   "戻り値": {"out": "偏りの大きさ"}
# }
def stretch(before):
    """服の辺の伸び縮み (99% 点 / 中央値)。大きいほど一部だけ伸びて崩れている。"""
    # 辺ごとの長さの比を取り、99% 点を中央値で割る
    out = 1.0
    for o, (e, l0) in before.items():
        co = coords(o)
        r = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1) / l0
        out = max(out, float(np.percentile(r, 99) / np.median(r)))
    return out


# ===== 服の辺の記録 =====
# {
#   "責務": {"edge_data": "衣装の辺と元の長さを記録する"},
#   "処理": ["表示中の飾り以外の部品から辺を集める"],
#   "引数": {"key": "衣装キー"},
#   "戻り値": {"out": "部品ごとの (辺, 長さ)"}
# }
def edge_data(key):
    out = {}
    for o in du.outfit_root(key).objects:
        if o.hide_render:
            continue
        if o.type != "MESH" or "decor_id" in o or not len(o.data.edges):
            continue
        e = np.array([x.vertices[:] for x in o.data.edges])
        co = coords(o)
        l0 = np.linalg.norm(co[e[:, 0]] - co[e[:, 1]], axis=1)
        out[o] = (e[l0 > 1e-4], l0[l0 > 1e-4])
    return out


# ===== 体型の組 =====
# {
#   "責務": {"sizes": "試す体型の組を順に返す"},
#   "処理": ["身長4種と全項目の最小・最大を作る"],
#   "引数": {},
#   "戻り値": {"size": "(名前, 体型の指定) を順に生成"}
# }
def sizes():
    for h in (130.0, 158.0, 180.0, 210.0):
        yield f"h{h:.0f}", {"height": h}
    lim = {k: v for k, v in du.LIMITS.items() if k != "height"}
    yield "min", {"height": 130.0, **{k: v[0] for k, v in lim.items()}}
    yield "max", {"height": 210.0, **{k: v[1] for k, v in lim.items()}}


# ===== 状態の検査 =====
# ---------------------------------------------------------------- 表示の検査
# {
#   "責務": {"check_inner": "インナー2枠が空でなく表示されることを確かめる"},
#   "処理": ["コレクションと枠ごとの品の表示を調べる"],
#   "引数": {"tag": "失敗時に示す状況名"},
#   "戻り値": []
# }
def check_inner(tag):
    """インナーの 2 枠はどちらも空にならず、表示と描画の両方に出ていること。"""
    arm = du.find_arm()
    inner = bpy.data.collections.get("underwear")
    check(bool(inner) and not inner.hide_render and not inner.hide_viewport, f"{tag}: インナーが隠れている")
    for slot, item in arm["du_inner"].items():
        objs = du.inner_objects(slot, item)
        check(any(not o.hide_render and not o.hide_viewport and len(o.data.polygons) for o in objs),
              f"{tag}: インナー枠 {slot} が空 ({item})")


# {
#   "責務": {"check_state": "表示状態が壊れていないことを確かめる"},
#   "処理": ["髪・衣装・所属コレクション・インナー・座標を調べる"],
#   "引数": {"tag": "失敗時に示す状況名"},
#   "戻り値": []
# }
def check_state(tag):
    arm = du.find_arm()
    shown = [k for k in du._built("hair_") if not bpy.data.collections["hair_" + k].hide_render]
    check(len(shown) == 1, f"{tag}: 表示中の髪が {shown}")
    # 表示中の髪は1つだけ
    for o in visible_meshes():
        for c in o.users_collection:
            # 見えている衣装の部品は、その枠で選んでいるものに限る
            if c.name.startswith("outfit_"):
                slot = du.slot_of(o)
                check(du.worn(arm, slot) and du.pick(arm, slot) == c.name[7:], f"{tag}: 選んでいない {o.name} が表示")
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            # どのメッシュもコレクションは1つ
            check(len(o.users_collection) == 1, f"{tag}: {o.name} が {len(o.users_collection)} 個のコレクションにある")
    check_inner(tag)
    loose = [o.name for o in bpy.context.scene.collection.objects
             if o.type == "MESH" and o.name.split(".")[0] not in ("Body", "Face", "Jawline", "Lashes")]
    # コレクションの外に部品が残っていないか
    check(not loose, f"{tag}: コレクション外に残った部品 {loose[:8]}")
    for o in visible_meshes():
        check(len(o.data.vertices) == 0 or np.isfinite(coords(o)).all(), f"{tag}: {o.name} の座標が壊れている")
# 頂点座標に NaN や無限大が無いか


# ===== 頭の追従の検査 =====
# {
#   "責務": {"check_head": "髪と髪飾りが頭の位置に付いていることを確かめる"},
#   "処理": ["元の位置から期待座標を計算して比べる"],
#   "引数": {"tag": "失敗時に示す状況名", "arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def check_head(tag, arm):
    """髪と髪飾り (頭の骨だけに付く物) が、頭の骨との位置関係を保っていること。"""
    head = arm.data.bones["J_Bip_C_Head"]
    now, was = np.array(head.head_local), np.array(head["vrb_head"])
    params = arm["vrb_params"]
    scale = params["head"] * np.array([1.0, 1.0, params["head_len"]])      # 頭の長さは縦だけに掛かる
    for o in visible_meshes():
        if "headhair" in o.name or o.name.startswith(("Hair", "pin_")):
            want = now + (du.vb()._get(o.data, "vrb_base") - was) * scale
            d = np.abs(coords(o) - want).max()
            check(d < 2e-3, f"{tag}: {o.name} が頭から {d * 100:.1f}cm ずれる")


# ===== 画像の出力 =====
# {
#   "責務": {"shot": "正面寄りから1枚レンダリングする"},
#   "処理": ["レンダー設定と背景とカメラを用意する", "画像を書き出す"],
#   "引数": {"path": "出力パス", "height": "写す高さ m", "yaw": "カメラの向き (度)", "res": "画像の大きさ"},
#   "戻り値": []
# }
def shot(path, height, yaw=12, res=(380, 760)):
    sc = bpy.context.scene
    # 少ないサンプルの Cycles で描く
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 48
    sc.render.threads_mode, sc.render.threads = "FIXED", 2
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = False
    sc.world = sc.world or bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.75, 0.68, 0.72, 1)
    # 平行投影のカメラを用意して、指定の向きに置く
    co = bpy.data.objects.get("du_cam")
    if not co:
        cam = bpy.data.cameras.new("du_cam")
        cam.type = "ORTHO"
        co = bpy.data.objects.new("du_cam", cam)
        sc.collection.objects.link(co)
    sc.camera = co
    y = math.radians(yaw)
    tgt = Vector((0, 0, height / 2 + 0.02))
    co.location = tgt + Vector((math.sin(y), math.cos(y), 0)) * 4
    co.rotation_euler = (math.radians(90), 0, math.pi - y)
    co.data.ortho_scale = height + 0.14
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# 読み込んだ画像を横につなぎ、元のファイルは消す
# {
#   "責務": {"sheet": "複数の画像を横に並べて1枚にする"},
#   "処理": ["画素を連結して保存する", "元の画像ファイルを消す"],
#   "引数": {"paths": "元画像のパス一覧", "out": "出力パス"},
#   "戻り値": []
# }
def sheet(paths, out):
    imgs = [bpy.data.images.load(p) for p in paths]
    arr = []
    for im in imgs:
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
        im.pixels.foreach_get(a)
        arr.append(a.reshape(im.size[1], im.size[0], 4))
        bpy.data.images.remove(im)
    a = np.hstack(arr)
    im = bpy.data.images.new("sheet", a.shape[1], a.shape[0], alpha=True)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw, im.file_format = out, "PNG"
    im.save()
    bpy.data.images.remove(im)
    for p in paths:
        os.remove(p)


# ===== 骨の無い素体 =====
# {
#   "責務": {"generic": "骨も衣装も無い素体で部品・色柄・小物・インナー枠を確かめる"},
#   "処理": ["球を素体にして準備する", "各操作を実行して結果を確かめる"],
#   "引数": {},
#   "戻り値": []
# }
def generic():
    """骨も衣装も無い素体 (ただの球) でも、同じ操作で部品・色柄・小物・インナー枠が使えること。"""
    # 球だけのシーンを作る
    bpy.ops.wm.read_homefile(use_empty=True)
    du.register()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3)
    bpy.context.object.name = "Body"
    check(bpy.ops.dressup.setup() == {"FINISHED"}, "汎用: setup")
    # 帽子は部品、短パンはインナーとして登録する
    for name, kind in (("hat", None), ("shorts", "lower")):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=0.1)
        bpy.context.object.name = name
        if kind:
            check(bpy.ops.dressup.edit(what="inner_add", arg=kind) == {"FINISHED"}, "汎用: インナー追加")
        else:
            check(bpy.ops.dressup.edit(what="add_part") == {"FINISHED"}, "汎用: 部品追加")
    # 色柄と小物を適用して、部品が3つになることを確かめる
    p = bpy.context.scene.dressup
    bpy.ops.object.select_all(action="DESELECT")
    hat = bpy.data.objects["hat"]
    hat.select_set(True)
    p.pattern = "check"
    check(bpy.ops.dressup.edit(what="paint") == {"FINISHED"}, "汎用: 色柄")
    for kind in ("ribbon", "heart"):
        check(bpy.ops.dressup.edit(what="accessory", arg=kind) == {"FINISHED"}, f"汎用: {kind}")
    check(len(du.parts_collections()) == 3, "汎用: 部品の数")
    bpy.ops.dressup.edit(what="part_toggle", arg="parts_hat")
    check(bpy.data.collections["parts_hat"].hide_render, "汎用: 外せない")
    shorts = du.inner_objects("lower", bpy.context.scene["du_inner"]["lower"])
    check(shorts and not shorts[0].hide_render, "汎用: インナー枠が空")
    try:
        du.set_inner(bpy.context.scene, "lower", "none")
        check(False, "汎用: インナー枠を空にできる")
    except ValueError:
        pass


# ===== 衣装と髪の切り替え =====
# {
#   "責務": {"_test_switching": "衣装と髪型の切り替えを確かめる"},
#   "処理": ["一度すべて作る", "全組合せを切り替えてオブジェクト数が変わらないことを調べる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "outfits": "衣装キーの一覧", "hairs": "髪型キーの一覧"},
#   "戻り値": []
# }
def _test_switching(arm, p, outfits, hairs):
    # 一度すべて作ってから、切り替えを繰り返してもオブジェクトが増えないこと
    for k in outfits:
        p.outfit = k
        check(all(du.pick(arm, s) == k for s in du.SLOTS if s != "under"), f"衣装 {k} に切り替わらない")
        check_state(k)
    for h in hairs:
        p.hair = h
        check(du.current("hair_") == h, f"髪型 {h} に切り替わらない")
        check_state(h)
    count = len(bpy.data.objects)
    for k in outfits:
        # 全組合せを切り替える
        p.outfit = k
        for h in hairs:
            p.hair = h
            check_state(f"{k}+{h}")
    for k in outfits:
        p.outfit = k
    check(len(bpy.data.objects) == count, f"切り替えでオブジェクトが増えた {count} -> {len(bpy.data.objects)}")
    print("COMBOS", len(outfits), "x", len(hairs), "objects", count, flush=True)


# ===== インナーの差し替え =====
# {
#   "責務": {"_test_inner_swap": "インナー枠の全品の差し替えを確かめる"},
#   "処理": ["品ごとに差し替えて身長を変える"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_inner_swap(arm, p):
    for slot in du.INNER_SLOTS:
        for item in du.inner_catalog(slot):
            du.set_inner(arm, slot, item)
            check(arm["du_inner"][slot] == item, f"インナー {slot} {item}")
            check_state(f"inner {slot} {item}")
            for h in (130, 210):
                p.height = h
                check_state(f"inner {item} {h}")
            bpy.ops.dressup.reset(what="size")


# ===== でたらめな操作 =====
# {
#   "責務": {"_random_op": "でたらめな操作を1つ実行する"},
#   "処理": ["乱数で操作の種類と対象を選ぶ"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "rnd": "乱数生成器", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _random_op(arm, p, rnd, outfits):
    r = rnd.randrange(7)
    if r == 0:
        setattr(p, "s_" + rnd.choice(list(du.SLOTS)), rnd.choice(outfits))
    elif r == 1:
        setattr(p, "w_" + rnd.choice(list(du.SLOTS)), rnd.random() < 0.5)
    elif r == 2:
        slot = rnd.choice(list(du.INNER_SLOTS))
        du.set_inner(arm, slot, rnd.choice(list(du.inner_catalog(slot))))
    elif r == 3:
        g = du.groups(arm)
        if g:
            bpy.ops.dressup.edit(what="toggle", arg=rnd.choice(g))
    elif r == 4:
        p.outfit = rnd.choice(outfits)
    elif r == 5:
        p.height = rnd.choice((130, 158, 210))
    else:
        bpy.ops.dressup.reset(what=rnd.choice(("parts", "size")))


# {
#   "責務": {"_test_random": "でたらめな操作を繰り返して壊れないことを確かめる"},
#   "処理": ["150回操作して毎回状態を調べる", "オブジェクト数を比べる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "rnd": "乱数生成器", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_random(arm, p, rnd, outfits):
    n = len(bpy.data.objects)
    for i in range(150):
        _random_op(arm, p, rnd, outfits)
        check_state(f"random {i}")
    check(len(bpy.data.objects) == n, f"混ぜ合わせでオブジェクトが増えた {n} -> {len(bpy.data.objects)}")


# ===== 全部外す =====
# {
#   "責務": {"_test_strip": "全部外してもインナーが残ることを確かめる"},
#   "処理": ["全枠を外す", "インナーを空にする操作が拒まれることを確かめる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_strip(arm, p):
    for slot in du.SLOTS:
        setattr(p, "w_" + slot, False)
    check_state("全部外す")
    for slot in du.INNER_SLOTS:
        try:
            du.set_inner(arm, slot, "none")
            check(False, "インナー枠を空にできてしまう")
        except ValueError:
            pass
        du.set_inner(arm, slot, "default")
    check_state("空にする操作の後")
    bpy.ops.dressup.reset(what="parts")
    bpy.ops.dressup.reset(what="size")
    p.outfit = "maid"


# ===== スカートの調整 =====
# {
#   "責務": {"_test_skirt": "スカートの丈・広がり・厚みの調整を確かめる"},
#   "処理": ["スカートのある衣装で値を変えて状態を調べる"],
#   "引数": {"p": "画面のプロパティ", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_skirt(p, outfits):
    for k in outfits:
        p.outfit = k
        if not du.kit_module("outfits").has_skirt(k):
            continue
        for length in (0.0, 0.05, 0.3, 1.0, 0.5):
            p.sk_length = length
            check_state(f"{k} 丈 {length}")
        p.sk_flare, p.sk_thickness = 0.2, 0.01
        check_state(f"{k} 広がりと厚み")
        for h in (130, 210):
            p.height = h
            check_state(f"{k} スカート調整 {h}")
        bpy.ops.dressup.reset(what="size")


# ===== 裏地 =====
# {
#   "責務": {"_test_lining": "スカートの裏地の付け外しを確かめる"},
#   "処理": ["標準は付いていないことを確かめる", "付けて、体型変更と作り直しの後も残ることを調べる", "外して元の数に戻ることを調べる"],
#   "引数": {"p": "画面のプロパティ", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_lining(p, outfits):
    # {
    #   "責務": {"linings": "衣装に付いている裏地を返す"},
    #   "処理": ["印のあるオブジェクトを集める"],
    #   "引数": {"k": "衣装キー"},
    #   "戻り値": {"objects": "裏地の一覧"}
    # }
    def linings(k):
        return [o for o in du.outfit_root(k).objects if o.get("lining")]

    # スカートのある衣装を集める
    skirts = []
    for k in outfits:
        p.outfit = k
        if du.kit_module("outfits").has_skirt(k):
            skirts.append(k)
    for k in skirts[:3]:          # 作り直しに時間がかかるので 3 着で確かめる
        p.outfit = k
        n = len(bpy.data.objects)
        check(not p.sk_lining and not linings(k), f"{k}: 裏地が標準で付いている")
        p.sk_lining = True
        check(p.sk_lining and linings(k), f"{k}: 裏地が付かない")
        p.height = 130
        check(linings(k) and not any(o.hide_render for o in linings(k)), f"{k}: 体型変更で裏地が消えた")
        p.sk_length = 0.3
        check(p.sk_lining and linings(k), f"{k}: 作り直しで裏地が消えた")
        check_state(f"{k} 裏地")
        p.sk_lining = False
        check(not linings(k), f"{k}: 裏地が外れない")
        p.sk_length = 0.5
        bpy.ops.dressup.reset(what="size")
        check_state(f"{k} 裏地なし {len(bpy.data.objects) - n}")


# ===== 長さと高さの調整 =====
# {
#   "責務": {"_check_lengths": "部位の布の長さが指定の cm になっていることを確かめる"},
#   "処理": ["部位ごとに測って比べる"],
#   "引数": {"arm": "対象のアーマチュア", "coll": "衣装のコレクション", "want": "{部位: cm}", "tag": "失敗時に示す状況名"},
#   "戻り値": []
# }
def _check_lengths(arm, coll, want, tag):
    ga = du.kit_module("garment_adjust", True)
    for g, v in want.items():
        got = ga.measure(arm, coll, g)
        check(abs(got - v) < 1.0, f"{tag}: {g} の長さ {got:.1f}cm (指定 {v:.1f}cm)")


# {
#   "責務": {"_snapshot": "衣装の部品の座標を控える"},
#   "処理": ["メッシュごとに座標を取る"],
#   "引数": {"coll": "衣装のコレクション"},
#   "戻り値": {"co": "{部品名: 座標}"}
# }
def _snapshot(coll):
    return {o.name: coords(o) for o in coll.objects if o.type == "MESH"}


# {
#   "責務": {"_same": "座標が控えと同じか確かめる"},
#   "処理": ["部品ごとに最大の差を比べる"],
#   "引数": {"coll": "衣装のコレクション", "snap": "控え", "tag": "失敗時に示す状況名"},
#   "戻り値": []
# }
def _same(coll, snap, tag):
    now = _snapshot(coll)
    bad = [n for n, c in snap.items() if n not in now or len(now[n]) != len(c) or np.abs(now[n] - c).max() > 1e-4]
    check(not bad, f"{tag}: 形が違う部品 {bad[:4]}")


# 指定していない長さが、胸を大きくしても変わらないこと
# {
#   "責務": {"_test_adjust_values": "長さと高さを指定し、累積せず体型を変えても実寸が保たれることを確かめる"},
#   "処理": ["作った時の実寸を控える", "指定して測る", "体型と身長を変えて測る", "往復と指定し直しで形が同じか調べる", "元に戻す"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "k": "衣装キー"},
#   "戻り値": []
# }
def _test_adjust_values(arm, p, k):
    ga = du.kit_module("garment_adjust", True)
    p.outfit = k
    coll = du.outfit_root(k)
    base = _snapshot(coll)
    groups = [g for g in ("sleeve_L", "sleeve_R", "body") if g in ga.groups(coll)]
    natural = {g: ga.measure(arm, coll, g) for g in ga.groups(coll) if ga.measure(arm, coll, g) is not None}
    # 長さを指定して、その後に体型を変えても実寸が同じこと
    du.set_size(arm, bust=1.35)
    _check_lengths(arm, coll, {g: natural[g] for g in groups}, f"{k} 胸を大きく (指定なし)")
    du.reset_size(arm)
    _same(coll, base, f"{k} 体型を戻す")
    want = {g: natural[g] * f for g, f in zip(groups, (1.3, 0.7, 1.15))}
    for g, v in want.items():
        setattr(p, "al_" + g, v)
    _check_lengths(arm, coll, want, f"{k} 長さを指定")
    set_shape = _snapshot(coll)
    for g, v in want.items():
        du.set_adjust(arm, g, length=v)
    _same(coll, set_shape, f"{k} 同じ値を入れ直す")
    for tag, size in (("胸", {"bust": 1.35}), ("身長180", {"height": 180}), ("身長145", {"height": 145})):
        du.set_size(arm, **size)
        _check_lengths(arm, coll, want, f"{k} {tag}")
        du.reset_size(arm)
    _same(coll, set_shape, f"{k} 体型を往復")
    # 衣装を作り直しても指定が残ること
    du.ensure_outfit(arm, k, rebuild=True)
    du.apply_visibility(arm)
    _check_lengths(arm, coll, want, f"{k} 作り直し")
    bpy.ops.dressup.reset(what="adjust")
    base = _snapshot(coll)                  # 作り直した服の形を基準にする
    for g, v in want.items():
        du.set_adjust(arm, g, length=v)
    # 高さの指定は体型を変えても保たれること
    p.ah_skirt = p.ah_body = 3.0
    check_state(f"{k} 高さ")
    du.set_size(arm, height=150)
    check(abs(p.ah_body - 3.0) < 1e-4 and abs(getattr(p, "al_" + groups[0]) - want[groups[0]]) < 0.01,
          f"{k}: 体型を変えると指定値が変わった")
    du.reset_size(arm)
    bpy.ops.dressup.reset(what="adjust")
    _same(coll, base, f"{k} 長さと高さを元に戻す")


# ===== 裾の縁の追従 =====
# {
#   "責務": {"_test_hem_follows": "スカートの長さを変えると裾の縁が布の下端に付いていくことを確かめる"},
#   "処理": ["長さを変える", "裾の縁の下端と、スカートと段の下端を比べる", "元に戻す"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "k": "衣装キー"},
#   "戻り値": []
# }
def _test_hem_follows(arm, p, k):
    p.outfit = k
    coll = du.outfit_root(k)
    cloth = [o for o in coll.objects if o.get("part") == "skirt" or o.name.endswith("_tier")]
    edges = [o for o in coll.objects if "hemedge" in o.name]
    if not cloth or not edges:
        return
    natural = du.get_adjust(arm, "skirt", "length")
    for rate in (0.6, 1.4):
        du.set_adjust(arm, "skirt", length=natural * rate)
        low = [min(coords(o)[:, 2].min() for o in objs) for objs in (cloth, edges)]
        check(abs(low[0] - low[1]) < 0.02, f"{k} 長さ {rate}: 裾の縁が離れた (布 {low[0]:.3f} 縁 {low[1]:.3f})")
        bpy.ops.dressup.reset(what="adjust")


# ===== 調整の項目 =====
# {
#   "責務": {"_test_adjust": "部位ごとの長さと高さを代表の衣装で確かめる"},
#   "処理": ["両袖と身頃がある衣装を含む2着で値を調べる", "段のあるスカートで裾の追従を調べる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_adjust(arm, p, outfits):
    for k in [k for k in ("maid", "casual") if k in outfits]:
        _test_adjust_values(arm, p, k)
    for k in [k for k in ("blouse_skirt", "white") if k in outfits]:
        _test_hem_follows(arm, p, k)


# ===== 体型ごとの検査 =====
# {
#   "責務": {"_test_one_outfit_size": "1つの衣装を全体型で調べる"},
#   "処理": ["素の体型の覆いと辺を記録する", "体型ごとに突き抜け・足元・頭を調べる"],
#   "引数": {"arm": "対象のアーマチュア", "k": "衣装キー"},
#   "戻り値": []
# }
def _test_one_outfit_size(arm, k):
    bpy.ops.dressup.reset(what="size")
    # 標準の体型で、服に覆われている点を覚えておく
    tree = outfit_tree()
    cov = [covered(tree, P, N) for _, P, N in body_samples()]
    edges = edge_data(k)
    p0 = {n: poke(tree, P, N, m) for (n, P, N), m in zip(body_samples(), cov)}
    # 体型ごとに、突き抜け・伸び・足元の高さ・頭の追従を調べる
    for tag, size in sizes():
        du.set_size(arm, **{**{n: 1.0 for n in du.vb().RATIOS}, **size})
        check_state(f"{k} {tag}")
        tree, worst = outfit_tree(), {}
        for (n, P, N), m in zip(body_samples(), cov):
            worst[n] = max(worst.get(n, 0), poke(tree, P, N, m))
        REPORT.append((k, tag, worst["skin"], worst.get("inner", 0), stretch(edges)))
        print("SIZE %-18s %-5s skin %.3f inner %.3f stretch %.2f" % REPORT[-1], flush=True)
        floor = min(coords(o)[:, 2].min() for o in visible_meshes()
                    if "shoes" in o.name or "geta" in o.name or o.name == "Body")
        check(-0.03 < floor < 0.04, f"{k} {tag}: 足元が床からずれた {floor:.3f}")
        check_head(f"{k} {tag}", arm)


# ===== 体型を戻す =====
# {
#   "責務": {"_test_restored": "体型を戻すと元の形になることを確かめる"},
#   "処理": ["基準の座標と比べる"],
#   "引数": {"base": "部品名と元の座標"},
#   "戻り値": []
# }
def _test_restored(base):
    for o in visible_meshes():
        if o.name in base and len(base[o.name]) == len(o.data.vertices):
            d = np.abs(coords(o) - base[o.name]).max()
            check(d < 1e-4, f"元に戻すで {o.name} が {d:.5f} ずれる")


# ===== 体型の項目 =====
# {
#   "責務": {"_test_body_size": "全衣装の体型変更を確かめる"},
#   "処理": ["衣装ごとに全体型を調べる", "元に戻ることを確かめる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "outfits": "衣装キーの一覧", "hairs": "髪型キーの一覧", "base": "部品名と元の座標"},
#   "戻り値": []
# }
def _test_body_size(arm, p, outfits, hairs, base):
    p.hair = hairs[0]
    for k in outfits:
        p.outfit = k
        _test_one_outfit_size(arm, k)
    bpy.ops.dressup.reset(what="size")
    _test_restored(base)


# ===== 髪と色の項目 =====
# {
#   "責務": {"_test_hair_color": "髪の調整と色の変更を確かめる"},
#   "処理": ["髪の各値と色を変えて元に戻す"],
#   "引数": {"p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_hair_color(p):
    p.outfit = "maid"
    p.height = 180
    for n, v in (("h_length", 1.3), ("h_volume", 1.4), ("h_spread", 0.6), ("h_bang_length", 0.7)):
        setattr(p, n, v)
        check_state(n)
    p.hair_color = "blonde"
    p.hair_hue = 0.2
    p.outfit_hue = -0.2
    bpy.ops.dressup.reset(what="hair")
    bpy.ops.dressup.reset(what="color")
    bpy.ops.dressup.reset(what="size")


# ===== 付け外しの項目 =====
# {
#   "責務": {"_test_toggle": "部品と小物の付け外しを確かめる"},
#   "処理": ["部品を外して状態を調べ、戻す"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_toggle(arm, p, outfits):
    for k in outfits:
        p.outfit = k
        for g in du.groups(arm):
            bpy.ops.dressup.edit(what="toggle", arg=g)
        check_state(k + " 部品を外した")
        bpy.ops.dressup.reset(what="parts")
    for name, _, _ in du.COMMON_PARTS:
        if bpy.data.collections.get("du_" + name):
            setattr(p, "c_" + name, False)
    bpy.ops.dressup.reset(what="parts")


# ===== 頭の付け替え =====
# {
#   "責務": {"_test_head": "全部の頭の付け替えと元に戻すことを確かめる"},
#   "処理": ["頭ごとに付け替え、身長と髪を変えて状態を調べる", "元の頭に戻して表示が元どおりか比べる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_head(arm, p):
    # 髪は作り直すと部品名が変わるので、作り直した状態を基準にする
    bpy.ops.dressup.reset(what="hair")
    shown = {o.name for o in visible_meshes()}
    for key in du.head_catalog():
        if key == du.ORIGINAL_HEAD:
            continue
        p.head_swap = key
        check(du.current_head(arm) == key, f"頭 {key} に切り替わらない")
        check_state(f"head {key}")
        for h in (130, 210):
            p.height = h
            check_state(f"head {key} {h}")
        p.h_length = 1.2
        check_state(f"head {key} 髪の作り直し")
        check(not any(o.name.startswith("headhair") or o.name == "Face" for o in visible_meshes()),
              f"head {key}: 元の頭が表示されている")
        bpy.ops.dressup.reset(what="head")
        bpy.ops.dressup.reset(what="hair")
        bpy.ops.dressup.reset(what="size")
        check(du.current_head(arm) == du.ORIGINAL_HEAD, f"head {key}: 元に戻らない")
        now = {o.name for o in visible_meshes()}
        check(now == shown, f"head {key}: 戻した後の表示が違う {sorted(now ^ shown)[:8]}")


# ===== 服の編集 =====
# {
#   "責務": {"_test_patterns": "衣装の全部品に柄を適用する"},
#   "処理": ["枠ごとの部品に柄を付ける"],
#   "引数": {"p": "画面のプロパティ", "k": "衣装キー"},
#   "戻り値": []
# }
def _test_patterns(p, k):
    for slot in du.SLOTS:
        p.edit_slot = slot
        for part in du.parts_of(k, slot):
            p.part, p.pattern = part, "check"
            check(bpy.ops.dressup.edit(what="pattern") == {"FINISHED"}, f"{k} {part} 柄")
    p.edit_slot = "top"
    check_state(k + " 柄")


# 3種類の飾りを足し、体型を変えた後に削除して元の数に戻ること
# {
#   "責務": {"_test_decor": "飾りの追加と削除を確かめる"},
#   "処理": ["3種の飾りを足して身長を変える", "消してオブジェクトが残らないことを確かめる"],
#   "引数": {"p": "画面のプロパティ", "k": "衣装キー"},
#   "戻り値": []
# }
def _test_decor(p, k):
    n = len(bpy.data.objects)
    for t, at in (("ribbon", "waist"), ("frill", "hem"), ("star", "chest")):
        p.d_type, p.d_at = t, at
        check(bpy.ops.dressup.edit(what="add") == {"FINISHED"}, f"{k} 飾り {t}")
    added = list(du.kit_module("outfits").list_decor(k))[-3:]
    check_state(k + " 飾り")
    for size in (130, 210, 180):
        p.height = size
        check_state(f"{k} 飾り {size}")
    for did in added:
        bpy.ops.dressup.edit(what="remove", arg=did)
    check(len(bpy.data.objects) == n, f"{k}: 飾りを消しても残る {n} -> {len(bpy.data.objects)}")


# 上下の組を変えて作り、作り直しで数が増えないこと
# {
#   "責務": {"_test_make": "「服を作る」と作り直しを確かめる"},
#   "処理": ["上下の形を変えて作る", "作り直してオブジェクト数を比べる"],
#   "引数": {"p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_make(p):
    p.m_key = KEY
    for top, bottom in (("dress", "skirt"), ("shirt", "skirt"), ("shirt", "pants")):
        p.m_top, p.m_bottom = top, bottom
        check(bpy.ops.dressup.edit(what="make") == {"FINISHED"}, f"服を作る {top} {bottom}")
        check_state(f"make {top} {bottom}")
    n = len(bpy.data.objects)
    p.m_length = 0.7
    bpy.ops.dressup.edit(what="make")
    check(len(bpy.data.objects) == n, f"作り直しでオブジェクトが残る {n} -> {len(bpy.data.objects)}")
    bpy.ops.dressup.reset(what="size")


# ===== 編集の項目 =====
# {
#   "責務": {"_test_edit": "服の編集を全衣装で確かめる"},
#   "処理": ["柄と飾りを調べる", "服作成を調べる"],
#   "引数": {"p": "画面のプロパティ", "outfits": "衣装キーの一覧"},
#   "戻り値": []
# }
def _test_edit(p, outfits):
    p.height = 180
    for k in outfits:
        p.outfit = k
        _test_patterns(p, k)
        _test_decor(p, k)
    _test_make(p)


# ===== 比較画像 =====
# {
#   "責務": {"_render_combos": "衣装と髪の組の比較画像を作る"},
#   "処理": ["組ごとに撮って並べる"],
#   "引数": {"p": "画面のプロパティ", "combos": "(衣装, 髪型) の一覧"},
#   "戻り値": []
# }
def _render_combos(p, combos):
    paths = []
    for i, (k, h) in enumerate(combos):
        p.outfit, p.hair = k, h
        paths.append(os.path.join(RENDER, f"_c{i}.png"))
        shot(paths[-1], 1.75)
    sheet(paths, os.path.join(RENDER, "combos.png"))


# {
#   "責務": {"_render_heights": "身長ごとの比較画像を作る"},
#   "処理": ["組ごとに4つの身長で撮って並べる"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "combos": "(衣装, 髪型) の一覧"},
#   "戻り値": []
# }
def _render_heights(arm, p, combos):
    for k, h in combos:
        p.outfit, p.hair = k, h
        paths = []
        for height in (130, 158, 180, 210):
            du.set_size(arm, height=height)
            paths.append(os.path.join(RENDER, f"_h{height}.png"))
            shot(paths[-1], 2.2)
        sheet(paths, os.path.join(RENDER, f"height_{k}.png"))


# {
#   "責務": {"_render_sheets": "確認用の画像一式を出力する"},
#   "処理": ["編集前の blend を開き直して準備する", "組の画像と身長の画像を作る"],
#   "引数": {},
#   "戻り値": []
# }
def _render_sheets():
    os.makedirs(RENDER, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=BLEND)    # 編集前の状態で撮る
    bpy.ops.dressup.setup()
    arm, p = du.find_arm(), bpy.context.scene.dressup
    combos = (("maid", "twintail"), ("blouse_skirt", "long"), ("black_dress", "bob"), ("casual", "ponytail"))
    combos = [c for c in combos if c[0] in du.catalog("outfit_")]
    _render_combos(p, combos)
    _render_heights(arm, p, combos)


# ===== 項目の実行 =====
# {
#   "責務": {"_build_all": "全部の衣装と髪型を一度作る"},
#   "処理": ["衣装と髪型を順に切り替えて、最初の状態に戻す"],
#   "引数": {"p": "画面のプロパティ", "outfits": "衣装キーの一覧", "hairs": "髪型キーの一覧"},
#   "戻り値": []
# }
def _build_all(p, outfits, hairs):
    first, hair = p.outfit, p.hair
    for k in outfits:
        p.outfit = k
    for h in hairs:
        p.hair = h
    p.outfit, p.hair = first, hair


# 項目名と呼び出しの対応
# {
#   "責務": {"_stage_table": "項目名と呼び出しの対応を作る"},
#   "処理": ["項目ごとのテストを引数付きの呼び出しにする"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ", "outfits": "衣装キーの一覧", "picked": "体型と編集で調べる衣装", "hairs": "髪型キーの一覧", "base": "部品名と元の座標"},
#   "戻り値": {"table": "{項目名: 関数}"}
# }
def _stage_table(arm, p, outfits, picked, hairs, base):
    import random
    return {
        "switch": lambda: _test_switching(arm, p, outfits, hairs),
        "inner": lambda: _test_inner_swap(arm, p),
        # 上・下・靴下・靴とインナー枠の混ぜ合わせ。乱数の種を固定して毎回同じ順にする
        "random": lambda: _test_random(arm, p, random.Random(1), outfits),
        "strip": lambda: _test_strip(arm, p),
        "skirt": lambda: _test_skirt(p, picked),
        "adjust": lambda: _test_adjust(arm, p, outfits),
        "lining": lambda: _test_lining(p, outfits),
        "size": lambda: _test_body_size(arm, p, picked, hairs, base),
        "color": lambda: _test_hair_color(p),
        "toggle": lambda: _test_toggle(arm, p, picked),
        "head": lambda: _test_head_from_default(arm, p),
        "edit": lambda: _test_edit(p, picked),
    }


# {
#   "責務": {"_test_head_from_default": "標準の衣装にしてから頭の付け替えを確かめる"},
#   "処理": ["衣装を標準にする", "頭のテストを呼ぶ"],
#   "引数": {"arm": "対象のアーマチュア", "p": "画面のプロパティ"},
#   "戻り値": []
# }
def _test_head_from_default(arm, p):
    p.outfit = du.DEFAULT_OUTFIT
    _test_head(arm, p)


# 知らない項目名は失敗にする
# {
#   "責務": {"main": "テスト全体、または指定した項目を順に実行する"},
#   "処理": ["登録と準備を確かめる", "途中の項目から始める時は衣装と髪を先に作る", "項目ごとのテストを呼んで時間を出す", "汎用素体を調べて失敗を表示する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    unknown = [x for x in ONLY if x not in STAGES]
    check(not unknown, f"知らない項目 {unknown}")
    stages = [x for x in STAGES if not ONLY or x in ONLY]
    # 登録と準備は2回ずつ呼んで、繰り返しても壊れないことを見る
    du.register()
    du.register()                                   # 2 回実行しても登録し直せる
    check(bpy.ops.dressup.setup() == {"FINISHED"}, "setup")
    check(bpy.ops.dressup.setup() == {"FINISHED"}, "setup 2 回目")
    arm = du.find_arm()
    p = bpy.context.scene.dressup
    check_state("準備後")
    # 比較の基準を控える
    outfits = [k for k in du.catalog("outfit_") if k != KEY]
    hairs = list(du.catalog("hair_"))
    base = {o.name: coords(o) for o in visible_meshes()}          # 元に戻せたかを比べる基準
    picked = [k for k in outfits if not OUTFITS or k in OUTFITS]
    print("OUTFITS", ",".join(outfits), flush=True)
    # 切り替えの項目を飛ばす時も、混ぜ合わせの前に全部作っておく
    if "switch" not in stages and "random" in stages:
        _build_all(p, outfits, hairs)
    table = _stage_table(arm, p, outfits, picked, hairs, base)
    # 指定された項目を順に実行し、時間と失敗数を表示する
    for name in stages:
        if name in table:
            began, before = time.time(), len(FAILS)
            table[name]()
            print(f"STAGE {name} {time.time() - began:.0f}s NG {len(FAILS) - before}", flush=True)
    if RENDER:
        _render_sheets()
    if "generic" in stages:
        generic()
    _print_fails()


# {
#   "責務": {"_print_fails": "失敗の件数と内容を表示する"},
#   "処理": ["全件を出す"],
#   "引数": {},
#   "戻り値": []
# }
def _print_fails():
    print("FAILS", len(FAILS))
    for f in FAILS:
        print("  ", f)


# ===== 実行と後片付け =====
BLEND = bpy.data.filepath
try:
    main()
finally:
    # 並行して走る他の区切りの分を消さないよう、服を作る項目を実行した時だけ消す
    path = os.path.join(HERE, "outfits", "templates", KEY + ".py")
    if (not ONLY or "edit" in ONLY) and os.path.isfile(path):
        os.remove(path)
if FAILS:
    sys.exit(1)
print("TEST OK")
