"""骨を入れた素体とメイド服のポーズ確認画像を output/rig/ に出す。

blender -b --factory-startup --python-exit-code 1 --python render_rig.py
    [-- --only pop_body,pop_maid,hq_body,hq_maid --poses t,a,arms,sit,walk,twist --out DIR --blend DIR]
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import mmd_base as mb
import rig

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# {
#   "責務": { "opt": "コマンド引数の値を読む" },
#   "処理": ["指定があれば次の値を返す"],
#   "引数": { "name": "引数名", "default": "省略時の値" },
#   "戻り値": { "value": "引数の値" }
# }
def opt(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


OUT = opt("--out", os.path.join(HERE, "output", "rig"))
V = Vector
DOWN, UP, FWD, BACK = (0, 0, -1), (0, 0, 1), (0, -1, 0), (0, 1, 0)


# {
#   "責務": { "pose_arms": "腕を上げるポーズを付ける" },
#   "処理": ["肩と上腕を上げる", "左ひじを曲げる"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def pose_arms(a):
    for s, x in rig.SIDES:
        rig.bend(a, f"shoulder.{s}", UP, 12)
        rig.bend(a, f"upper_arm.{s}", UP, 95 if s == "L" else 130)
    rig.bend(a, "forearm.L", UP, 45)


# {
#   "責務": { "_sit_leg": "座りの片脚を曲げる" },
#   "処理": ["ももを前へ、すねを下へ向ける"],
#   "引数": { "a": "アーマチュア", "s": "左右" },
#   "戻り値": []
# }
def _sit_leg(a, s):
    rig.bend(a, f"thigh.{s}", FWD, 88)
    rig.bend(a, f"shin.{s}", DOWN, 90)


# {
#   "責務": { "_sit_arm": "座りの片腕を曲げる" },
#   "処理": ["腕を少し前に出しひじを曲げる"],
#   "引数": { "a": "アーマチュア", "s": "左右" },
#   "戻り値": []
# }
def _sit_arm(a, s):
    rig.bend(a, f"upper_arm.{s}", FWD, 18)
    rig.bend(a, f"forearm.{s}", FWD, 45)


# {
#   "責務": { "pose_sit": "座りポーズを付ける" },
#   "処理": ["左右の脚と腕を曲げる"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def pose_sit(a):
    for s, x in rig.SIDES:
        _sit_leg(a, s)
        _sit_arm(a, s)


# {
#   "責務": { "_walk_legs": "歩きの脚を曲げる" },
#   "処理": ["左を前、右を後ろにする"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def _walk_legs(a):
    rig.bend(a, "thigh.L", FWD, 32)
    rig.bend(a, "shin.L", BACK, 14)
    rig.bend(a, "thigh.R", BACK, 22)
    rig.bend(a, "shin.R", BACK, 40)
    rig.bend(a, "toe.R", UP, 25)


# {
#   "責務": { "_walk_arms": "歩きの腕を振る" },
#   "処理": ["脚と逆に腕を振る"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def _walk_arms(a):
    rig.bend(a, "upper_arm.L", BACK, 28)
    rig.bend(a, "upper_arm.R", FWD, 34)
    rig.bend(a, "forearm.L", FWD, 20)
    rig.bend(a, "forearm.R", FWD, 45)


# {
#   "責務": { "pose_walk": "歩きポーズを付ける" },
#   "処理": ["脚を曲げる", "腕を振る"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def pose_walk(a):
    _walk_legs(a)
    _walk_arms(a)


# {
#   "責務": { "_twist_torso": "胴と首をひねる" },
#   "処理": ["背骨と胸をひねり首と頭を戻す"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def _twist_torso(a):
    rig.twist(a, "spine", 22)
    rig.twist(a, "chest", 22)
    rig.twist(a, "neck", -18)
    rig.twist(a, "head", -20)


# {
#   "責務": { "_twist_arms": "ひねりポーズの腕を付ける" },
#   "処理": ["左腕を前で曲げてひねる", "右腕を後ろへ引く"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def _twist_arms(a):
    rig.bend(a, "upper_arm.L", FWD, 40)
    rig.bend(a, "forearm.L", UP, 100)
    rig.twist(a, "forearm.L", 60)
    rig.bend(a, "upper_arm.R", BACK, 25)


# {
#   "責務": { "_curl_left_fingers": "左手の指を握る" },
#   "処理": ["親指以外の全関節を曲げる"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def _curl_left_fingers(a):
    for f in rig.FINGERS[1:]:
        for i in (1, 2, 3):
            rig.bend(a, f"{f}.0{i}.L", FWD, 30)


# {
#   "責務": { "pose_twist": "体をひねるポーズを付ける" },
#   "処理": ["胴をひねる", "腕を付ける", "指を握る"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def pose_twist(a):
    _twist_torso(a)
    _twist_arms(a)
    _curl_left_fingers(a)


# {
#   "責務": { "pose_t": "T ポーズにする" },
#   "処理": ["腕を T にする"],
#   "引数": { "a": "アーマチュア" },
#   "戻り値": []
# }
def pose_t(a):
    rig.set_arm_pose(a, "T")


POSES = {"t": pose_t, "a": None, "arms": pose_arms, "sit": pose_sit, "walk": pose_walk, "twist": pose_twist}
VIEWS = {"t": ("front", 40), "a": ("front", 40), "arms": ("front", 145), "sit": (35, 90), "walk": (35, 90),
         "twist": ("front", 35)}


# {
#   "責務": { "_build_bare": "服の無い素体と顔を作る" },
#   "処理": ["素体を選んで作る", "顔と輪郭線を付ける"],
#   "引数": { "kind": "pop_body か hq_body" },
#   "戻り値": { "b": "素体" }
# }
def _build_bare(kind):
    mb.reset()
    if kind == "hq_body":
        import hq_body
        b = hq_body.HQBody(pose=mb.A_POSE)
    else:
        b = mb.Body(pose=mb.A_POSE)
    mb.Head(b, mb.face_texture("F", highlight=None, mouth="smile", hair_shadow=False, blush=0))
    mb.outline_all()
    return b


# {
#   "責務": { "_build_dressed": "メイド服の素体を作る" },
#   "処理": ["種類に応じた女の子を作る"],
#   "引数": { "kind": "pop_maid か hq_maid" },
#   "戻り値": { "b": "素体" }
# }
def _build_dressed(kind):
    if kind == "pop_maid":
        import girl_maid
        b, _ = girl_maid.make_maid(pose=mb.A_POSE)
    else:
        import hq_girl
        hq_girl.POSE = mb.A_POSE
        b = hq_girl.build()[0]
    return b


# {
#   "責務": { "_remove_candy": "キャンディを消す" },
#   "処理": ["棒と飴の部品を削除する"],
#   "引数": {},
#   "戻り値": []
# }
def _remove_candy():
    for ob in list(bpy.context.scene.collection.all_objects):     # A ポーズではキャンディを持たない
        if ob.name.startswith(("Stick", "Candy")):
            bpy.data.objects.remove(ob)


# {
#   "責務": { "build": "撮影用の素体と骨を作る" },
#   "処理": ["種類に応じて作る", "キャンディを消す", "描画設定をする", "骨を入れる"],
#   "引数": { "kind": "pop_body / pop_maid / hq_body / hq_maid" },
#   "戻り値": { "b": "素体", "a": "アーマチュア" }
# }
def build(kind):
    """(素体, アーマチュア) を作る。kind: pop_body / pop_maid / hq_body / hq_maid。"""
    b = _build_bare(kind) if kind.endswith("body") else _build_dressed(kind)
    _remove_candy()
    sc = bpy.context.scene
    sc.cycles.samples = 8
    sc.render.threads_mode, sc.render.threads = "FIXED", 1
    return b, rig.add_rig(b)


# {
#   "責務": { "posed_bounds": "ポーズ後の全体の範囲を返す" },
#   "処理": ["表示中メッシュの境界箱を集める"],
#   "引数": {},
#   "戻り値": { "lo": "最小の角", "hi": "最大の角" }
# }
def posed_bounds():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in bpy.context.scene.collection.all_objects:
        if o.type == "MESH" and not o.hide_render and not all(c.hide_render for c in o.users_collection):
            ev = o.evaluated_get(dg)
            pts += [ev.matrix_world @ V(c) for c in ev.bound_box]
    return (V([min(p[i] for p in pts) for i in range(3)]),
            V([max(p[i] for p in pts) for i in range(3)]))


# {
#   "責務": { "_render_pose": "1つのポーズを2方向から撮って並べる" },
#   "処理": ["ポーズを付ける", "範囲に合わせて撮る", "並べて途中の画像を消す"],
#   "引数": { "kind": "素体の種類", "a": "アーマチュア", "name": "ポーズ名" },
#   "戻り値": []
# }
def _render_pose(kind, a, name):
    rig.reset_pose(a)
    if POSES[name]:
        POSES[name](a)
    lo, hi = posed_bounds()
    target = (lo + hi) / 2
    frame = max(hi.z - lo.z, max(hi.x - lo.x, hi.y - lo.y) * 1.5) * 1.04
    paths = []
    for i, view in enumerate(VIEWS[name]):
        paths.append(os.path.join(OUT, f"_{kind}_{i}.png"))
        mb.shoot(paths[-1], view, (500, 750), target=target, frame=frame, elev=6)
    mb.side_by_side(paths, os.path.join(OUT, f"{kind}_{name}.png"))
    for p in paths:
        os.remove(p)


# {
#   "責務": { "_save_blend": "指定があれば素の姿勢で blend を保存する" },
#   "処理": ["ポーズを戻して保存する"],
#   "引数": { "kind": "素体の種類", "a": "アーマチュア" },
#   "戻り値": []
# }
def _save_blend(kind, a):
    if opt("--blend", None):
        rig.reset_pose(a)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(opt("--blend", None), kind + ".blend"))


# {
#   "責務": { "main": "種類とポーズの組を順に撮る" },
#   "処理": ["素体を作る", "ポーズごとに撮る", "必要なら保存する"],
#   "引数": {},
#   "戻り値": []
# }
def main():
    os.makedirs(OUT, exist_ok=True)
    names = opt("--poses", ",".join(POSES)).split(",")
    for kind in opt("--only", "pop_body,pop_maid,hq_body,hq_maid").split(","):
        b, a = build(kind)
        for name in names:
            _render_pose(kind, a, name)
        _save_blend(kind, a)


if __name__ == "__main__":
    main()
