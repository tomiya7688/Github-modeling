# ===== このファイルの地図 =====
# vr_body と vr_pose のテストと比較画像。
# 実行順: test (素体ごと) -> test_ui -> test_pose -> (--render の時) render, render_pose
# test      : _test_ratios, _test_height, _test_shape_keys, _test_fit, _test_fill_skin
# test_pose : _raw_penetration, _test_fixed_poses, _test_animation, _test_pose_after_resize
# render    : _render_compare, _render_views, _render_filled
# render_pose: _render_pose_sheet, _render_anim_sheet

# vr_body の検査と比較画像の出力 (Blender 上で実行する)。
# 体型調整、測定、UI、ポーズ時の突き抜けを確かめる。
"""vr_body の検査と比較画像。
  blender -b -t 2 --factory-startup --python-exit-code 1 --python test_vr_body.py -- [--render] [--all-bases]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
# ===== 読み込みと引数 =====
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import vr_body as vb  # noqa: E402
import vr_pose as vp  # noqa: E402

OUT = os.path.join(HERE, "output", "vr_body")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# ===== 形の控えと比較 =====
# {
#   "責務": {"snapshot": "全メッシュと骨の座標を控える"},
#   "処理": ["頂点・表情キー・骨の位置を辞書にする"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"d": "名前と座標の辞書"}
# }
def snapshot(arm):
    d = {}
    for o in vb.meshes(arm):
        n = len(o.data.vertices)
        d[o.name] = vb._coords(o.data.vertices, n).copy()
        if o.data.shape_keys:
            for i, k in enumerate(o.data.shape_keys.key_blocks):
                d[f"{o.name}/{i}"] = vb._coords(k.data, n).copy()
    d["bones"] = np.array([b.head_local[:] for b in arm.data.bones])
    return d


# {
#   "責務": {"max_diff": "2つの控えの最大差を返す"},
#   "処理": ["同じキーの座標差の最大を取る"],
#   "引数": {"a": "基準の控え", "b": "比べる控え"},
#   "戻り値": {"diff": "最大差"}
# }
def max_diff(a, b):
    return max(float(np.abs(a[k] - b[k]).max()) for k in a)


# ===== 体型の検査 =====
# {
#   "責務": {"test": "1つの素体の体型調整を検査する"},
#   "処理": ["読み込んで無変更を確かめる", "倍率・身長・表情・寸法合わせ・肌塗りを順に調べる"],
#   "引数": {"base": "素体名"},
#   "戻り値": []
# }
def test(base):
    arm = vb.load(base)
    s0, m0 = snapshot(arm), vb.measure(arm)
    print("BASE", base, m0)
    print("HOLES", base, vb.skin_holes(arm))
    vb.apply(arm)
    assert max_diff(s0, snapshot(arm)) < 2e-5, ("identity", max_diff(s0, snapshot(arm)))
    _test_ratios(arm, m0)
    _test_height(arm, m0)
    _test_shape_keys(arm, s0)
    _test_fit(arm, m0)
    _test_fill_skin(arm)


# ===== 倍率と身長 =====
# {
#   "責務": {"_test_ratios": "各倍率で寸法が増減することを確かめる"},
#   "処理": ["項目ごとに3つの値を適用して測る"],
#   "引数": {"arm": "対象のアーマチュア", "m0": "元の寸法"},
#   "戻り値": []
# }
def _test_ratios(arm, m0):
    for name in vb.RATIOS:
        for v in (0.8, 1.25, 2.5):
            vb.reset(arm)
            vb.apply(arm, **{name: v})
            s = snapshot(arm)
            assert all(np.isfinite(a).all() for a in s.values()), name
            m = vb.measure(arm)
            key = name
            assert (m[key] > m0[key]) == (v > 1), (name, v, m0[key], m[key])


# {
#   "責務": {"_test_height": "身長変更を確かめる"},
#   "処理": ["身長と周囲長と足元の高さを調べる"],
#   "引数": {"arm": "対象のアーマチュア", "m0": "元の寸法"},
#   "戻り値": []
# }
def _test_height(arm, m0):
    vb.reset(arm)
    for h in (100, 140, 180, 250):
        vb.apply(arm, height=h)
        m = vb.measure(arm)
        assert abs(m["height"] - h) < 0.3, (h, m["height"])
        for n in ("bust", "waist", "hip"):      # 身長は周囲長を変えない
            assert abs(m[n] - m0[n]) < 1.5, (h, n, m[n], m0[n])
        zmin = min(vb._coords(o.data.vertices, len(o.data.vertices))[:, 2].min() for o in vb.meshes(arm))
        assert abs(zmin) < 0.005, zmin


# ===== 表情キー =====
# {
#   "責務": {"_test_shape_keys": "表情キーが頭の倍率に従うことを確かめる"},
#   "処理": ["頭を拡大して差分の比を調べる", "元に戻ることを確かめる"],
#   "引数": {"arm": "対象のアーマチュア", "s0": "元の座標の控え"},
#   "戻り値": []
# }
def _test_shape_keys(arm, s0):
    # 表情キー: 個数そのまま、差分は頭の倍率どおり
    vb.reset(arm)
    face = next(o for o in vb.meshes(arm) if o.data.shape_keys)
    keys = len(face.data.shape_keys.key_blocks)
    vb.apply(arm, head=1.5)
    s = snapshot(arm)
    n = face.name
    d0 = max(np.abs(s0[f"{n}/{i}"] - s0[f"{n}/0"]).max() for i in range(keys))
    d1 = max(np.abs(s[f"{n}/{i}"] - s[f"{n}/0"]).max() for i in range(keys))
    assert keys >= 42 and abs(d1 / d0 - 1.5) < 0.02, (keys, d1 / d0)
    vb.reset(arm)
    assert max_diff(s0, snapshot(arm)) < 2e-5, "reset"


# ===== cm 指定と肌塗り =====
# {
#   "責務": {"_test_fit": "cm 指定の合わせ込みを確かめる"},
#   "処理": ["目標を作って fit し差を調べる"],
#   "引数": {"arm": "対象のアーマチュア", "m0": "元の寸法"},
#   "戻り値": []
# }
def _test_fit(arm, m0):
    goals = dict(height=158, underbust=m0["underbust"] + 3, bust=m0["bust"] + 8, waist=m0["waist"] - 3,
                 hip=m0["hip"] + 5, thigh_upper=m0["thigh_upper"] + 3, thigh_lower=m0["thigh_lower"] + 2,
                 shin=m0["shin"] + 1, head=m0["head"] - 1, shoulder=m0["shoulder"] + 1, foot=m0["foot"] + 1)
    res = vb.fit(arm, **goals)
    print("FIT", res)
    assert all(abs(a - g) <= 0.5 for a, g in res.values()), res


# {
#   "責務": {"_test_fill_skin": "肌塗りで透明部分が無くなることを確かめる"},
#   "処理": ["塗って割合を調べる"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": []
# }
def _test_fill_skin(arm):
    vb.reset(arm)
    vb.fill_skin(arm)
    assert max(vb.skin_holes(arm).values()) == 0, vb.skin_holes(arm)


# ===== UI =====
# {
#   "責務": {"test_ui": "体型 UI の操作を検査する"},
#   "処理": ["登録してプロパティとボタンを操作する", "解除する"],
#   "引数": {},
#   "戻り値": []
# }
def test_ui():
    vb.register()
    arm = vb.load()
    pr = bpy.context.scene.vrb
    # 値を変えると保存されること、測定→合わせ込み→戻すが効くこと
    pr.hip = 1.3
    assert abs(arm["vrb_params"]["hip"] - 1.3) < 1e-6
    bpy.ops.vrb.action(mode="measure")
    pr.t_waist += 4
    bpy.ops.vrb.action(mode="fit")
    assert abs(vb.measure(arm)["waist"] - pr.t_waist) < 0.6
    bpy.ops.vrb.action(mode="reset")
    assert pr.hip == 1.0
    vb.unregister()


# ===== ポーズ =====
# {
#   "責務": {"test_pose": "ポーズ時の突き抜けと追従を検査する"},
#   "処理": ["対策前を測る", "スカート設定後にポーズ・アニメ・体型変更を調べる"],
#   "引数": {"base": "素体名"},
#   "戻り値": []
# }
def test_pose(base):
    arm = vb.load(base)
    raw = _raw_penetration(arm)
    vp.clear_pose(arm)
    m0 = vb.measure(arm)
    chains = vp.setup_skirt(arm)
    if arm.get("vrb_skirt"):
        assert all(arm.data.bones[c[0]].parent.name == "J_Bip_C_Hips" for c in chains)
    assert vb.measure(arm) == m0, "setup_skirt が体型を変えた"
    _test_fixed_poses(arm, base, raw)
    _test_animation(arm, base)
    _test_pose_after_resize(arm, base)


# ===== 突き抜けの測定 =====
# {
#   "責務": {"_raw_penetration": "対策前の突き抜け点数を測る"},
#   "処理": ["全ポーズをスカートなしで付けて測る"],
#   "引数": {"arm": "対象のアーマチュア"},
#   "戻り値": {"raw": "ポーズ名と点数"}
# }
def _raw_penetration(arm):
    raw = {}
    for name in vp.POSES:
        vp.pose(arm, name, skirt=False)
        raw[name] = vp.penetration(arm)["count"]
    return raw


# ===== 固定ポーズ =====
# {
#   "責務": {"_test_fixed_poses": "対策後の突き抜けを確かめる"},
#   "処理": ["肌を隠して全ポーズを測る"],
#   "引数": {"arm": "対象のアーマチュア", "base": "素体名", "raw": "対策前の点数"},
#   "戻り値": []
# }
def _test_fixed_poses(arm, base, raw):
    n_hidden = vp.mask_body(arm)
    fixed = {}
    for name in vp.POSES:
        vp.pose(arm, name)
        fixed[name] = vp.penetration(arm)
    print("PEN", base, "hidden", n_hidden, {n: (raw[n], fixed[n]["count"],
                                                fixed[n]["max_mm"]) for n in fixed})
    assert fixed["stand"]["count"] <= 10, fixed["stand"]


# ===== アニメーション =====
# {
#   "責務": {"_test_animation": "アニメーション中の突き抜けを測る"},
#   "処理": ["3フレームおきに測って最悪を出す", "アニメとポーズを消す"],
#   "引数": {"arm": "対象のアーマチュア", "base": "素体名"},
#   "戻り値": []
# }
def _test_animation(arm, base):
    import time
    t = time.time()
    end = vp.animate(arm)
    worst = (0, 0)          # (突き抜け点数, フレーム)
    for f in range(1, end + 1, 3):
        bpy.context.scene.frame_set(f)
        worst = max(worst, (vp.penetration(arm)["count"], f))
    print("ANIM", base, "frames", end, "worst(count, frame)", worst, "sec", round(time.time() - t, 1))
    arm.animation_data_clear()
    vp.clear_pose(arm)


# ===== 体型変更との併用 =====
# {
#   "責務": {"_test_pose_after_resize": "骨を追加した後も体型変更できることを確かめる"},
#   "処理": ["肌の非表示を解く", "体型を変えて座標とポーズを調べる"],
#   "引数": {"arm": "対象のアーマチュア", "base": "素体名"},
#   "戻り値": []
# }
def _test_pose_after_resize(arm, base):
    vp.unmask_body(arm)
    assert not any("vrb_mask" in o.modifiers or o.vertex_groups.get("vrb_hide") for o in vb.meshes(arm))
    vb.apply(arm, hip=1.3, thigh_upper=1.3, height=170)      # 骨の追加後も体型変更が追従する
    s = snapshot(arm)
    assert all(np.isfinite(a).all() for a in s.values())
    vp.pose(arm, "sit")
    print("PEN_BIG", base, vp.penetration(arm))


# ===== 描画の準備 =====
# ---------------------------------------------------------------- 比較画像
# {
#   "責務": {"setup_scene": "比較画像用のシーンを用意する"},
#   "処理": ["レンダー設定・背景・カメラを作る", "骨表示用の球を隠す"],
#   "引数": {},
#   "戻り値": []
# }
def setup_scene():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.transparent_max_bounces = 32
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.view_settings.view_transform = "Standard"
    # 背景色と平行投影のカメラ
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.6, 1)
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("c", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    for o in sc.objects:          # 骨表示用の球は撮らない
        if o.name.startswith("Icosphere"):
            o.hide_render = True


# ===== 撮影 =====
# {
#   "責務": {"shot": "指定の向きから1枚レンダリングする"},
#   "処理": ["カメラを向きと高さに合わせて書き出す"],
#   "引数": {"path": "出力パス", "view": "向きの名前", "height": "写す高さ m", "res": "画像の大きさ"},
#   "戻り値": []
# }
def shot(path, view="front", height=1.9, res=(360, 700)):
    sc = bpy.context.scene
    ang = {"front": 180, "side": -90, "back": 0, "angle": 145, "above": 145}[view]
    a = math.radians(ang)
    el = math.radians(22 if view == "above" else 0)      # above は見下ろし
    co = sc.camera
    mid = height / 2 - 0.05
    co.location = (5 * math.sin(a), -5 * math.cos(a), mid + 5 * math.tan(el))
    co.rotation_euler = (math.radians(90) - el, 0, a)
    co.data.ortho_scale = height
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ===== 画像の結合 =====
# {
#   "責務": {"grid": "画像を格子状に並べて保存する"},
#   "処理": ["画像を読んで左上から順に配置する"],
#   "引数": {"out": "出力パス", "files": "画像パスの一覧", "cols": "列数"},
#   "戻り値": []
# }
def grid(out, files, cols):
    ims = []
    for f in files:
        i = bpy.data.images.load(f)
        w, h = i.size
        # 画像を読み込み、左上から順に格子へ並べる
        ims.append(np.array(i.pixels[:], np.float32).reshape(h, w, 4))
        bpy.data.images.remove(i)
    h, w = ims[0].shape[:2]
    rows = (len(ims) + cols - 1) // cols
    g = np.ones((rows * h, cols * w, 4), np.float32)
    for k, im in enumerate(ims):
        r, c = divmod(k, cols)
        g[(rows - 1 - r) * h:(rows - r) * h, c * w:(c + 1) * w] = im
    o = bpy.data.images.new("g", cols * w, rows * h, alpha=True)
    o.pixels.foreach_set(g.ravel())
    o.filepath_raw = out
    o.file_format = "PNG"
    o.save()


# ===== 体型の比較画像 =====
# {
#   "責務": {"render": "体型の比較画像を出力する"},
#   "処理": ["撮影関数を用意する", "項目比較・全方向・素体の画像を作る"],
#   "引数": {},
#   "戻り値": []
# }
def render():
    import tempfile
    os.makedirs(OUT, exist_ok=True)
    arm = vb.load()
    setup_scene()
    with tempfile.TemporaryDirectory() as tmp:
        # {
        #   "責務": {"one": "体型を適用して1枚撮る"},
        #   "処理": ["元に戻して適用し撮影する"],
        #   "引数": {"tag": "画像名", "view": "向き", "kw": "体型の指定"},
        #   "戻り値": {"f": "画像パス"}
        # }
        def one(tag, view="front", **kw):
            vb.reset(arm)
            vb.apply(arm, **kw)
            f = os.path.join(tmp, f"{tag}_{view}.png")
            shot(f, view)
            return f

        _render_compare(one)
        mix = dict(height=170, head=0.95, shoulder=1.1, underbust=1.1, bust=1.6, waist=0.95,
                   hip=1.15, thigh_upper=1.15, thigh_lower=1.1, shin=1.05, foot=1.1)
        _render_views(one, mix)
        _render_filled(one, arm, mix)


# ===== 項目ごとの比較 =====
# {
#   "責務": {"_render_compare": "項目ごとの小・標準・大の比較画像を作る"},
#   "処理": ["2ページに分けて並べる"],
#   "引数": {"one": "体型を指定して1枚撮り、パスを返す関数"},
#   "戻り値": []
# }
def _render_compare(one):
    cases = {"height": (140, 180), "head": (0.85, 1.2), "shoulder": (0.8, 1.3), "underbust": (0.85, 1.2),
             "bust": (0.3, 2.0), "waist": (0.8, 1.3), "hip": (0.85, 1.25), "thigh_upper": (0.8, 1.3),
             "thigh_lower": (0.8, 1.3), "shin": (0.75, 1.35), "foot": (0.8, 1.35)}
    side = {"underbust", "bust", "hip", "foot"}          # 横から見ないと違いが分からない項目
    std = {v: one("std", v) for v in ("front", "side")}
    names = list(cases)
    for page in range(2):
        files = []
        for n in names[page * 6:page * 6 + 6]:
            view = "side" if n in side else "front"
            files += [one(n + "_s", view, **{n: cases[n][0]}), std[view],
                      one(n + "_l", view, **{n: cases[n][1]})]
        # 1行 = 2項目 (小 / 標準 / 大)
        grid(os.path.join(OUT, f"compare{page + 1}.png"), files, 6)


# ===== 混合体型 =====
# {
#   "責務": {"_render_views": "標準と混合体型を4方向で並べる"},
#   "処理": ["撮って格子にする"],
#   "引数": {"one": "体型を指定して1枚撮り、パスを返す関数", "mix": "混合体型の指定"},
#   "戻り値": []
# }
def _render_views(one, mix):
    files = [one(t, v, **kw) for t, kw in (("std", {}), ("mix", mix)) for v in ("front", "angle", "side",
            "back")]
    grid(os.path.join(OUT, "views.png"), files, 4)


# ===== 肌塗り =====
# {
#   "責務": {"_render_filled": "肌を塗った素体の画像を作る"},
#   "処理": ["肌を一色にして前後を撮る"],
#   "引数": {"one": "体型を指定して1枚撮り、パスを返す関数", "arm": "対象のアーマチュア", "mix": "混合体型の指定"},
#   "戻り値": []
# }
def _render_filled(one, arm, mix):
    vb.reset(arm)
    vb.fill_skin(arm, plain=True)    # 素体確認 (肌色一色、服はそのまま)
    files = [one(t, v, **kw) for t, kw in (("p", {}), ("pm", mix)) for v in ("front", "back")]
    grid(os.path.join(OUT, "filled.png"), files, 4)


# ===== ポーズの比較画像 =====
# {
#   "責務": {"render_pose": "ポーズの比較画像を出力する"},
#   "処理": ["スカートと肌隠しを設定する", "ポーズ一覧とアニメの画像を作る"],
#   "引数": {},
#   "戻り値": []
# }
def render_pose():
    import tempfile
    os.makedirs(OUT, exist_ok=True)
    arm = vb.load()
    setup_scene()
    vp.setup_skirt(arm)
    vp.mask_body(arm)
    vp.cover_hips(arm)
    with tempfile.TemporaryDirectory() as tmp:
        # {
        #   "責務": {"one": "今の状態を1枚撮る"},
        #   "処理": ["撮影してパスを返す"],
        #   "引数": {"tag": "画像名", "view": "向き"},
        #   "戻り値": {"f": "画像パス"}
        # }
        def one(tag, view):
            f = os.path.join(tmp, tag + view + ".png")
            shot(f, view, 1.9, (420, 700))
            return f

        _render_pose_sheet(arm, one)
        _render_anim_sheet(arm, one)


# ===== ポーズ一覧 =====
# {
#   "責務": {"_render_pose_sheet": "ポーズ一覧の画像を作る"},
#   "処理": ["横・見下ろし・大きい体型の3段を撮って並べる"],
#   "引数": {"arm": "対象のアーマチュア", "one": "撮影する関数"},
#   "戻り値": []
# }
def _render_pose_sheet(arm, one):
    names = ["stand", "leg_front", "leg_side", "legs_open", "sit", "squat", "twist", "bend", "arms_up"]

    # {
    #   "責務": {"posed": "体型とポーズを付けて撮る"},
    #   "処理": ["元に戻して体型とポーズを適用する"],
    #   "引数": {"tag": "画像名の接頭辞", "view": "向き", "name": "ポーズ名", "kw": "体型の指定"},
    #   "戻り値": {"f": "画像パス"}
    # }
    def posed(tag, view, name, **kw):
        vp.clear_pose(arm)
        vb.reset(arm)
        vb.apply(arm, **kw)
        vp.pose(arm, name)
        return one(tag + name, view)

    # 1段目: 横から / 2段目: 見下ろし / 3段目: 腰と腿を大きくした場合
    files = [posed("a", "side", n) for n in names] + [posed("b", "above", n) for n in names]
    files += [posed("c", "above", n, hip=1.25, thigh_upper=1.3) for n in names]
    grid(os.path.join(OUT, "poses.png"), files, len(names))


# ===== アニメーション =====
# {
#   "責務": {"_render_anim_sheet": "アニメーションの画像を作る"},
#   "処理": ["最大16フレームを撮って並べる"],
#   "引数": {"arm": "対象のアーマチュア", "one": "撮影する関数"},
#   "戻り値": []
# }
def _render_anim_sheet(arm, one):
    vp.clear_pose(arm)
    vb.reset(arm)
    end = vp.animate(arm)
    files = []
    for f in range(1, end + 1, max(end // 16, 1))[:16]:
        bpy.context.scene.frame_set(f)
        files.append(one(f"f{f}_", "above"))
    grid(os.path.join(OUT, "anim.png"), files, 8)


# ===== 実行 =====
for b in (["Sendagaya_Shino", "Vita", "Vivi", "Victoria_Rubin", "HairSample_Female",
           "Darkness_Shibu", "Sendagaya_Shibu"] if "--all-bases" in ARGS else ["Sendagaya_Shino"]):
    test(b)
test_ui()
for b in (["Sendagaya_Shino", "Vita"] if "--all-bases" in ARGS else ["Sendagaya_Shino"]):
    test_pose(b)
print("TEST OK")
if "--render" in ARGS:
    render()
    render_pose()
    print("RENDER OK")
