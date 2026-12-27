"""素体 (mmd_base.Body / hq_body.HQBody) に骨を入れる (Blender 5.3)。

    import mmd_base as mb, rig
    b = mb.Body(height=1.45, pose=mb.A_POSE)          # hq_body.HQBody でも同じ
    head = mb.Head(b, mb.face_texture("F"))           # 髪や服もここまでに作る
    arm = rig.add_rig(b, scheme="mmd", ik=True)       # 骨 + 素体と全メッシュのウェイト
    rig.wear(arm, b, "maid")                          # 着替え (作って着せてウェイトを付ける)
    rig.bend(arm, "forearm.L", (0, -1, 0), 90)        # 論理名で曲げる (命名方式に依らない)

主な関数::

    add_rig(body, scheme="blender"|"mmd"|"vrchat", ik=False, objects=None,
            preserve_volume=False, hints=None)        # hints: {名前の接頭辞: 論理ボーン名}
    bind(arm, body, objects, hints=None)             # 後から足した服・髪・小物
    wear(arm, body, outfit)                          # mb.wear + bind
    set_scheme(arm, scheme)                          # 名前と腰まわりの親子を切り替える
    add_leg_ik(arm) / remove_leg_ik(arm)
    bone(arm, 論理名) / bend(arm, 論理名, 向き, 度) / twist(arm, 論理名, 度) / reset_pose(arm)
    set_arm_pose(arm, "T" | "A")                     # 腕を T ポーズ / A ポーズに
    joints(body) / body_weights(body)

論理名は scheme="blender" の名前 (hips, spine, chest, neck, head, shoulder.L, upper_arm.L,
forearm.L, hand.L, thumb.01.L, f_index.01.L, thigh.L, shin.L, foot.L, toe.L …)。
L はキャラ自身の左 (+X)。服のウェイトは素体からの転写で、体型・ポーズに追従する。
アドオンとして入れると 3Dビュー > サイドバー(N) > MMD に「骨を入れる」が出る。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.append(HERE)
import mmd_base as mb

bl_info = {"name": "MMD Rig", "author": "Claude", "version": (1, 0, 0), "blender": (5, 0, 0),
           "location": "3Dビュー > サイドバー(N) > MMD", "category": "Rigging"}

SCHEMES = ("blender", "mmd", "vrchat")
SIDES = (("L", 1), ("R", -1))
FINGERS = ("thumb", "f_index", "f_middle", "f_ring", "f_pinky")

# 論理名 -> (MMD, VRChat/Unity Humanoid)。"{s}" を含まない中央の骨
_CENTER = {"root": ("全ての親", "Root"), "center": ("センター", "Center"),
           "hips": ("下半身", "Hips"), "spine": ("上半身", "Spine"), "chest": ("上半身2", "Chest"),
           "neck": ("首", "Neck"), "head": ("頭", "Head")}
# 左右のある骨: 論理名の幹 -> (MMD の 左/右 に続く名前, Unity の Left/Right に続く名前)
_SIDE = {"shoulder": ("肩", "Shoulder"), "upper_arm": ("腕", "UpperArm"),
         "forearm": ("ひじ", "LowerArm"), "hand": ("手首", "Hand"), "thigh": ("足", "UpperLeg"),
         "shin": ("ひざ", "LowerLeg"), "foot": ("足首", "Foot"), "toe": ("つま先", "Toes"),
         "foot_ik": ("足ＩＫ", "FootIK")}
for _f, _jp, _en in zip(FINGERS, ("親指", "人指", "中指", "薬指", "小指"),
                        ("Thumb", "Index", "Middle", "Ring", "Little")):
    for _i, _seg in enumerate(("Proximal", "Intermediate", "Distal")):
        _num = "０１２３"[_i if _f == "thumb" else _i + 1]
        _SIDE[f"{_f}.0{_i + 1}"] = (_jp + _num, _en + _seg)


# {
# "責務": {"bone_name": "論理名を命名方式ごとの骨名にする"},
# "処理": ["blender はそのまま返す", "中央の骨は表から引く", "左右の骨は左右の接頭辞と幹の名前を組み合わせる"],
# "引数": {"logical": "論理名", "scheme": "命名方式"},
# "戻り値": {"name": "骨名"}
# }
def bone_name(logical, scheme="blender"):
    """論理名を各命名方式の名前にする。"""
    if scheme == "blender":
        return logical
    i = SCHEMES.index(scheme) - 1
    if logical in _CENTER:
        return _CENTER[logical][i]
    stem, s = logical.rsplit(".", 1)
    return (("左" if s == "L" else "右") if i == 0 else ("Left" if s == "L" else "Right")) + _SIDE[stem][i]


# {
# "責務": {"_smooth": "値を 0..1 のなめらかな曲線にする"},
# "処理": ["範囲を切り詰めて 3次の曲線にする"],
# "引数": {"x": "値または配列"},
# "戻り値": {"y": "0..1"}
# }
def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


# {
# "責務": {"_step": "0 を中心になだらかに切り替わる値を作る"},
# "処理": ["幅で割ってなめらかにする"],
# "引数": {"x": "値", "width": "切り替わる幅"},
# "戻り値": {"y": "0..1"}
# }
def _step(x, width):
    """x=0 を中心に幅 width でなだらかに 0 -> 1。"""
    return _smooth(x / width + 0.5)


# {
# "責務": {"_is_hq": "素体が高品質版かを調べる"},
# "処理": ["部位属性の有無を見る"],
# "引数": {"body": "素体"},
# "戻り値": {"hq": "HQ なら True"}
# }
def _is_hq(body):
    return "hq_part" in body.obj.data.attributes


# {
# "責務": {"body_of": "素体オブジェクトから Body か HQBody を復元する"},
# "処理": ["属性で種類を見分けて復元する"],
# "引数": {"obj": "素体オブジェクト"},
# "戻り値": {"body": "素体"}
# }
def body_of(obj):
    """素体オブジェクトから Body / HQBody を復元する。"""
    if "hq_part" in obj.data.attributes:
        import hq_body
        return hq_body.HQBody.from_object(obj)
    return mb.Body.from_object(obj)


# ====================================================================
# 関節の位置 (素体の寸法から計算)
# ====================================================================
# HQ の指の節: (指の長さ上の位置, 曲がりの倍率)
_HQ_FINGER_STEPS = ((0.14, 0.55), (0.34, 0), (0.42, 0.35), (0.50, 0.40), (0.63, 0),
                    (0.70, 0.35), (0.77, 0.40), (0.90, 0), (0.965, 0))
# HQ の親指: (位置, 指先方向, 親指側, 手のひら側) の重み
_HQ_THUMB_STEPS = ((0.22, 0.62, 0.72, 0.22), (0.45, 0.72, 0.62, 0.28), (0.55, 0.80, 0.52, 0.30),
                   (0.65, 0.86, 0.40, 0.30), (0.88, 0.92, 0.28, 0.26), (0.96, 0.92, 0.28, 0.26))


# {
# "責務": {"_path_at": "(位置, 点) の列を位置で補間する"},
# "処理": ["成分ごとに線形補間する"],
# "引数": {"path": "(位置, 点) の列", "s": "位置"},
# "戻り値": {"v": "点"}
# }
def _path_at(path, s):
    return Vector([float(np.interp(s, [p[0] for p in path], [p[1][j] for p in path])) for j in range(3)])


# {
# "責務": {"_hq_finger": "HQ 素体の指1本の4点を求める"},
# "処理": ["節ごとに曲げながら点を進める", "付け根・第2関節・第1関節・指先を取り出す"],
# "引数": {"pt": "手の局所座標を点にする関数", "frame": "手の基準", "k": "倍率", "vc": "親指側の位置", "length": "指の長さ", "curl": "曲げ量"},
# "戻り値": {"pts": "4点"}
# }
def _hq_finger(pt, frame, k, vc, length, curl):
    _, d, n, t = frame
    pos, ang, s0 = pt(0.052, vc), 0.0, 0.0
    path = [(0.0, pos)]
    for s, bend_ in _HQ_FINGER_STEPS:
        ang += curl * bend_
        pos = pos + (d * math.cos(ang) + n * math.sin(ang)) * (length * (s - s0) * k)
        s0 = s
        path.append((s, pos + t * (vc * 0.18 * s * k)))
    return [path[0][1], _path_at(path, 0.44), _path_at(path, 0.72), path[-1][1]]


# {
# "責務": {"_hq_thumb": "HQ 素体の親指の4点を求める"},
# "処理": ["向きを変えながら点を進める", "4点を取り出す"],
# "引数": {"pt": "手の局所座標を点にする関数", "frame": "手の基準", "k": "倍率", "curl": "曲げ量"},
# "戻り値": {"pts": "4点"}
# }
def _hq_thumb(pt, frame, k, curl):
    _, d, n, t = frame
    pos, s0 = pt(0.026, 0.020), 0.0
    path = [pos]
    for s, a_d, a_t, a_n in _HQ_THUMB_STEPS:
        axis = (d * a_d + t * a_t + n * (a_n * (0.5 + 2 * curl))).normalized()
        pos = pos + axis * (0.040 * (s - s0) * k)
        s0 = s
        path.append(pos)
    return [path[0], path[2], path[4], path[6]]


# {
# "責務": {"_hq_finger_points": "HQ 素体の全指の点を求める"},
# "処理": ["4指を順に求める", "親指を求める"],
# "引数": {"pt": "手の局所座標を点にする関数", "frame": "手の基準", "k": "倍率", "curl": "曲げ量"},
# "戻り値": {"out": "指名ごとの4点"}
# }
def _hq_finger_points(pt, frame, k, curl):
    out = {}
    base_v = [0.0228, 0.0116, 0.0, -0.0116, -0.0222]
    for i, (length, c) in enumerate(((0.041, 0.8), (0.046, 1.0), (0.044, 1.15), (0.035, 1.3))):
        vc = (base_v[i] + base_v[i + 1]) / 2
        out[FINGERS[i + 1]] = _hq_finger(pt, frame, k, vc, length, curl * c)
    out["thumb"] = _hq_thumb(pt, frame, k, curl)
    return out


# {
# "責務": {"_basic_finger": "基本素体の指1本の4点を求める"},
# "処理": ["3関節を順に曲げながら点を進める"],
# "引数": {"pt": "手の局所座標を点にする関数", "frame": "手の基準", "k": "倍率", "curl": "曲げ量", "v": "親指側の位置", "length": "指の長さ", "c": "曲がりの倍率"},
# "戻り値": {"pts": "4点"}
# }
def _basic_finger(pt, frame, k, curl, v, length, c):
    _, d, n, t = frame
    pos, ang = pt(0.050, v), 0.0
    pts = [pos]
    for j, seg in enumerate((0.45, 0.32, 0.23)):
        ang += curl * c * (0.55 if j == 0 else 0.75)
        pos = pos + (d * math.cos(ang) + n * math.sin(ang) + t * (v * 3.0)) * (length * seg * k)
        pts.append(pos)
    return pts


# {
# "責務": {"_basic_finger_points": "基本素体の全指の点を求める"},
# "処理": ["4指を順に求める", "親指を求める"],
# "引数": {"pt": "手の局所座標を点にする関数", "frame": "手の基準", "k": "倍率", "curl": "曲げ量"},
# "戻り値": {"out": "指名ごとの4点"}
# }
def _basic_finger_points(pt, frame, k, curl):
    out = {}
    for name, v, length, c in (("f_index", 0.0165, 0.050, 0.8), ("f_middle", 0.0055, 0.057, 1.0),
                               ("f_ring", -0.0057, 0.054, 1.15), ("f_pinky", -0.0165, 0.043, 1.3)):
        out[name] = _basic_finger(pt, frame, k, curl, v, length, c)
    out["thumb"] = [pt(0.008, 0.012), pt(0.026, 0.028, 0.004),
                    pt(0.045, 0.036, 0.008 + curl * 0.01), pt(0.060, 0.038, 0.012 + curl * 0.022)]
    return out


# {
# "責務": {"_finger_points": "指ごとの4点 (付け根から指先) を求める"},
# "処理": ["手の基準を取る", "素体の種類に応じた式で求める"],
# "引数": {"body": "素体", "side": "左右"},
# "戻り値": {"out": "指名ごとの4点"}
# }
def _finger_points(body, side):
    """指ごとの 4 点 (付け根, 第2関節, 第1関節, 指先)。素体の手の作り方と同じ式を使う。"""
    k = body.k
    frame = body.hand_frame(side)
    wrist, d, n, t = frame
    curl = body.pose["R" if side < 0 else "L"].get("curl", 0.25)

    # {
    # "責務": {"pt": "手の局所座標を点にする"},
    # "処理": ["手首から3方向へ移動する"],
    # "引数": {"u": "指先方向", "v": "親指側", "w": "手のひら側"},
    # "戻り値": {"point": "点"}
    # }
    def pt(u, v, w=0.0):
        return wrist + (d * u + t * v + n * w) * k

    points = _hq_finger_points if _is_hq(body) else _basic_finger_points
    return points(pt, frame, k, curl)


# {
# "責務": {"_leg_at": "脚の断面表の1列を高さで補間する"},
# "処理": ["上下を反転して補間する"],
# "引数": {"body": "素体", "z": "高さ", "col": "列番号"},
# "戻り値": {"v": "値"}
# }
def _leg_at(body, z, col):
    zs = [t[0] for t in body.leg][::-1]
    return float(np.interp(z, zs, [t[col] for t in body.leg][::-1]))


# {
# "責務": {"_center_joints": "中心軸の関節 (根元から頭) を作る"},
# "処理": ["腰・胸・首・頭の位置を決める", "親子の順に並べる"],
# "引数": {"body": "素体"},
# "戻り値": {"out": "{論理名: (根元, 先, 親)}"}
# }
def _center_joints(body):
    p, k = body.p, body.k
    waist, chest, neck, head = p(0, 0.008, 0.915), p(0, 0.008, 1.030), p(0, 0.010, 1.188), p(0, 0.008, 1.262)
    top = Vector((0, head.y, body.chin_z + body.head_h * 0.92))
    return {"root": (Vector((0, 0, 0)), Vector((0, 0, 0.12 * k)), None),
            "center": (p(0, 0.008, 0.62), p(0, 0.008, 0.74), "root"),
            "hips": (p(0, 0.008, 0.835), waist, "center"),
            "spine": (waist, chest, "hips"),
            "chest": (chest, neck, "spine"),
            "neck": (neck, head, "chest"),
            "head": (head, top, "neck")}


# {
# "責務": {"_add_arm_joints": "片側の肩・腕・手の関節を足す"},
# "処理": ["肩", "上腕", "前腕", "手の順に足す"],
# "引数": {"out": "関節表", "body": "素体", "s": "L か R", "side": "左右", "fingers": "指の点"},
# "戻り値": []
# }
def _add_arm_joints(out, body, s, side, fingers):
    S, E, W = (body.arm_point(side, t)[0] for t in (0, 1, 2))
    out[f"shoulder.{s}"] = (body.p(side * 0.020, 0.008, 1.168), S, "chest")
    out[f"upper_arm.{s}"] = (S, E, f"shoulder.{s}")
    out[f"forearm.{s}"] = (E, W, f"upper_arm.{s}")
    out[f"hand.{s}"] = (W, fingers["f_middle"][0], f"forearm.{s}")


# {
# "責務": {"_add_finger_joints": "片手の指の関節を足す"},
# "処理": ["指ごとに3節を親子で繋ぐ"],
# "引数": {"out": "関節表", "s": "L か R", "fingers": "指の点"},
# "戻り値": []
# }
def _add_finger_joints(out, s, fingers):
    for f in FINGERS:
        parent = f"hand.{s}"
        for i in range(3):
            name = f"{f}.0{i + 1}.{s}"
            out[name] = (fingers[f][i], fingers[f][i + 1], parent)
            parent = name


# {
# "責務": {"_add_leg_joints": "片脚の関節を足す"},
# "処理": ["股・ひざ・足首の位置を決める", "つま先の位置を足の倍率で決める", "親子の順に足す"],
# "引数": {"out": "関節表", "body": "素体", "s": "L か R", "side": "左右"},
# "戻り値": []
# }
def _add_leg_joints(out, body, s, side):
    p, F = body.p, body.params.foot
    hip = p(side * _leg_at(body, 0.795, 1), _leg_at(body, 0.795, 2), 0.795)
    # ひざはわずかに前 (IK の曲がる向き)
    knee = p(side * _leg_at(body, 0.445, 1), _leg_at(body, 0.445, 2) - 0.004, 0.445)
    ankle = p(side * body.leg_x, _leg_at(body, 0.085, 2), 0.078)
    ball = p(side * body.leg_x, 0.012 + (-0.062 - 0.012) * F, 0.016 * F)
    tip = p(side * body.leg_x, 0.012 + (-0.104 - 0.012) * F, 0.014 * F)
    out[f"thigh.{s}"] = (hip, knee, "hips")
    out[f"shin.{s}"] = (knee, ankle, f"thigh.{s}")
    out[f"foot.{s}"] = (ankle, ball, f"shin.{s}")
    out[f"toe.{s}"] = (ball, tip, f"foot.{s}")


# {
# "責務": {"joints": "全関節の位置と親子を返す"},
# "処理": ["中心軸", "左右の腕・指・脚の順に足す"],
# "引数": {"body": "素体"},
# "戻り値": {"out": "{論理名: (根元, 先, 親)}"}
# }
def joints(body):
    """関節の位置。{論理名: (根元, 先, 親の論理名)} を親が先の順で返す (素体ローカル座標)。"""
    out = _center_joints(body)
    for s, side in SIDES:
        fingers = _finger_points(body, side)
        _add_arm_joints(out, body, s, side, fingers)
        _add_finger_joints(out, s, fingers)
        _add_leg_joints(out, body, s, side)
    return out


DEFORM = [n for n in (["hips", "spine", "chest", "neck", "head"] + [
    f"{stem}.{s}" for s, _ in SIDES for stem in _SIDE if stem != "foot_ik"])]
IDX = {n: i for i, n in enumerate(DEFORM)}


# ====================================================================
# 素体のウェイト
# ====================================================================
# {
# "責務": {"_coords": "頂点座標を指定の座標系の配列にする"},
# "処理": ["座標を一括で読む", "行列を掛ける"],
# "引数": {"obj": "対象", "to_local": "変換先への行列"},
# "戻り値": {"co": "(頂点数, 3)"}
# }
def _coords(obj, to_local):
    n = len(obj.data.vertices)
    co = np.empty(n * 3)
    obj.data.vertices.foreach_get("co", co)
    M = np.array(to_local @ obj.matrix_world)
    return co.reshape(n, 3) @ M[:3, :3].T + M[:3, 3]


# {
# "責務": {"_seg_dist": "点群と線分の距離を求める"},
# "処理": ["線分上の最寄り点を求めて距離を測る"],
# "引数": {"P": "点群", "a": "始点", "b": "終点"},
# "戻り値": ["距離", "線分上の割合"]
# }
def _seg_dist(P, a, b):
    """点群 P と線分 ab の (距離, 線分上の割合)。"""
    a, b = np.array(a), np.array(b)
    ab = b - a
    t = np.clip((P - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * ab, axis=1), t


# {
# "責務": {"_unit": "ベクトルを単位長の配列にする"},
# "処理": ["正規化して配列にする"],
# "引数": {"v": "ベクトル"},
# "戻り値": {"a": "単位ベクトル"}
# }
def _unit(v):
    return np.array(v.normalized())


# {
# "責務": {"_torso_distance": "胴の表面からの距離 (外が正) を求める"},
# "処理": ["高さごとの断面を補間する", "楕円との差と上下のはみ出しを合わせる"],
# "引数": {"body": "素体", "x": "X", "y": "Y", "z": "Z"},
# "戻り値": {"d": "距離"}
# }
def _torso_distance(body, x, y, z):
    zt = [t[0] for t in body.torso]
    half, front, back = (np.interp(z, zt, [t[i] for t in body.torso]) for i in (1, 2, 3))
    depth = np.where(y < 0, front, back)
    d_torso = (np.hypot(x / half, y / depth) - 1) * np.minimum(half, depth)
    return np.hypot(np.maximum(d_torso, 0), np.maximum(np.maximum(zt[0] - z, z - 1.215), 0)) \
        + np.minimum(d_torso, 0) * ((z > zt[0]) & (z < 1.215))


# {
# "責務": {"_leg_distance": "脚の表面からの距離を求める"},
# "処理": ["高さごとの脚の中心と半幅を補間する", "軸からの距離を測る"],
# "引数": {"body": "素体", "x": "X", "y": "Y", "z": "Z"},
# "戻り値": {"d": "距離"}
# }
def _leg_distance(body, x, y, z):
    lz = [t[0] for t in body.leg][::-1]
    zc = np.clip(z, lz[0], lz[-1])
    lx, ly, rx = (np.interp(zc, lz, [t[i] for t in body.leg][::-1]) for i in (1, 2, 3))
    return np.hypot(np.hypot(np.abs(x) - lx, y - ly) - rx, np.maximum(z - lz[-1], 0))


# {
# "責務": {"_arm_distance": "腕と手の表面からの距離を求める"},
# "処理": ["腕を4区間に分けて距離を測る", "手の区間も比べる"],
# "引数": {"body": "素体", "P": "頂点", "side": "左右", "Wr": "手首"},
# "戻り値": {"d_arm": "距離"}
# }
def _arm_distance(body, P, side, Wr):
    k = body.k
    hand_d = body.hand_frame(side)[1]
    d_arm = np.full(len(P), 9.0)
    for t0, t1 in ((0.10, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0)):
        a, b = body.arm_point(side, t0)[0], body.arm_point(side, t1)[0]
        d, t = _seg_dist(P, a, b)
        r0, r1 = body.arm_radius(t0), body.arm_radius(t1)
        d_arm = np.minimum(d_arm, (d - r0 - (r1 - r0) * t) / k)
    d, _ = _seg_dist(P, Wr, Wr + hand_d * (0.10 * k))
    return np.minimum(d_arm, d / k - 0.036)


# {
# "責務": {"_arm_membership": "各頂点が片腕に属する割合を求める"},
# "処理": ["胴脚より腕に近いほど大きくする", "肩の付け根側と反対側を除く"],
# "引数": {"body": "素体", "J": "関節", "P": "頂点", "x": "X", "side": "左右", "s": "L か R", "d_body": "胴と脚への距離"},
# "戻り値": {"a_w": "割合"}
# }
def _arm_membership(body, J, P, x, side, s, d_body):
    S, E, Wr = (J[f"{b}.{s}"][0] for b in ("upper_arm", "forearm", "hand"))
    d_arm = _arm_distance(body, P, side, Wr)
    up = _unit(E - S)
    u = (P - np.array(S)) @ up / body.k
    member = _step(d_body - d_arm, 0.016)
    a_w = member * _step(u - 0.004, 0.070)
    a_w *= (x * side > 0)
    return a_w


# {
# "責務": {"_arm_weights": "腕の割合を上腕・前腕・手に分ける"},
# "処理": ["ひじと手首の面で切り替える"],
# "引数": {"body": "素体", "J": "関節", "P": "頂点", "W": "ウェイト (書き込む)", "side": "左右", "s": "L か R", "a_w": "腕の割合"},
# "戻り値": {"hand_w": "手の分"}
# }
def _arm_weights(body, J, P, W, side, s, a_w):
    S, E, Wr = (J[f"{b}.{s}"][0] for b in ("upper_arm", "forearm", "hand"))
    hand_d = body.hand_frame(side)[1]
    elbow = _unit((E - S).normalized() + (Wr - E).normalized())
    fe = _step((P - np.array(E)) @ elbow / body.k, 2.2 * body.arm_radius(1.0) / body.k)
    fw = _step((P - np.array(Wr)) @ _unit((Wr - E).normalized() + hand_d) / body.k, 0.022)
    W[:, IDX[f"upper_arm.{s}"]] = a_w * (1 - fe)
    W[:, IDX[f"forearm.{s}"]] = a_w * fe * (1 - fw)
    return a_w * fe * fw


# {
# "責務": {"_chain_distances": "各頂点と指の鎖の距離・位置を求める"},
# "処理": ["指ごとに3節への距離を測る", "最も近い節の根元からの道のりを記録する"],
# "引数": {"P": "頂点", "chains": "指ごとの4点", "k": "倍率"},
# "戻り値": ["距離 (頂点, 指)", "道のり (頂点, 指)", "節の累積長 (指, 節)"]
# }
def _chain_distances(P, chains, k):
    n = len(P)
    dist = np.full((n, 5), 9.0)
    along = np.zeros((n, 5))
    cum = np.zeros((5, 3))
    for fi, f in enumerate(FINGERS):
        pts = chains[f]
        total = 0.0
        for i in range(3):
            a, b = np.array(pts[i]), np.array(pts[i + 1])
            L = np.linalg.norm(b - a)
            ax = (b - a) / L
            t = (P - a) @ ax
            lo = -9.0 if i == 0 else 0.0
            hi = 9.0 if i == 2 else L
            tc = np.clip(t, 0 if i else -0.0, L)
            d = np.linalg.norm(P - a - tc[:, None] * ax, axis=1) / k
            better = d < dist[:, fi]
            dist[better, fi] = d[better]
            along[better, fi] = (total + np.clip(t, lo, hi)[better]) / k
            total += L
            cum[fi, i] = total / k
    return dist, along, cum


# {
# "責務": {"_finger_weights": "手の分を最寄りの指の3節と手のひらに配る"},
# "処理": ["最寄りの指を選ぶ", "道のりで節を切り替える", "残りを手の骨にする"],
# "引数": {"body": "素体", "P": "頂点", "W": "ウェイト (書き込む)", "side": "左右", "s": "L か R", "hand_w": "手の分"},
# "戻り値": []
# }
def _finger_weights(body, P, W, side, s, hand_w):
    dist, along, cum = _chain_distances(P, _finger_points(body, side), body.k)
    best = np.argmin(dist, axis=1)
    for fi, f in enumerate(FINGERS):
        sel = (best == fi) & (dist[:, fi] < 0.017)
        s_ = along[:, fi]
        g0 = _step(s_ - 0.001, 0.010) * sel
        g1 = _step(s_ - cum[fi, 0], 0.009)
        g2 = _step(s_ - cum[fi, 1], 0.008)
        share = hand_w * g0
        W[:, IDX[f"{f}.01.{s}"]] += share * (1 - g1)
        W[:, IDX[f"{f}.02.{s}"]] += share * g1 * (1 - g2)
        W[:, IDX[f"{f}.03.{s}"]] += share * g1 * g2
        hand_w = hand_w - share
    W[:, IDX[f"hand.{s}"]] = hand_w


# {
# "責務": {"_leg_share": "腰ではなく脚に従う割合を求める"},
# "処理": ["股から腰骨の外側への斜めの線で切る", "股の中央と腕を除く"],
# "引数": {"x": "X", "y": "Y", "z": "Z", "rest": "腕以外の割合"},
# "戻り値": {"leg": "割合"}
# }
def _leg_share(x, y, z, rest):
    ax_ = np.abs(x)
    # おしり側は腰に残す
    line = 0.762 + 0.45 * np.minimum(ax_, 0.12) - 0.018 * _step(y - 0.02, 0.05)
    leg = _step(line - z, 0.125)
    leg *= 1 - (1 - _smooth(ax_ / 0.040)) * _step(z - 0.715, 0.06)
    leg *= rest
    return leg


# {
# "責務": {"_leg_weights": "脚の分を腿・脛・足・つま先に分ける"},
# "処理": ["左右を分ける", "ひざ・足首・指の付け根で切り替える"],
# "引数": {"body": "素体", "J": "関節", "W": "ウェイト (書き込む)", "x": "X", "y": "Y", "z": "Z", "leg": "脚の割合"},
# "戻り値": []
# }
def _leg_weights(body, J, W, x, y, z, leg):
    lz = [t[0] for t in body.leg][::-1]
    left = _step(x, 0.022)
    knee_w = 2.4 * float(np.interp(0.445, lz, [t[3] for t in body.leg][::-1]))
    fk = _step(0.445 - z, knee_w)
    fa = _step(0.088 - z, 0.034)
    ball_y = J["toe.L"][0].y / body.k
    ft = _step(ball_y - y, 0.022) * (z < 0.07)
    for s, _ in SIDES:
        lw = leg * (left if s == "L" else 1 - left)
        W[:, IDX[f"thigh.{s}"]] = lw * (1 - fk)
        W[:, IDX[f"shin.{s}"]] = lw * fk * (1 - fa)
        W[:, IDX[f"foot.{s}"]] = lw * fk * fa * (1 - ft)
        W[:, IDX[f"toe.{s}"]] = lw * fk * fa * ft


# {
# "責務": {"_trunk_weights": "残りを腰・背骨・胸・首・頭・肩に分ける"},
# "処理": ["高さで腰・背骨を分ける", "首と頭を分ける", "上胸の外側を肩にする"],
# "引数": {"W": "ウェイト (書き込む)", "x": "X", "z": "Z", "t": "胴体の割合"},
# "戻り値": []
# }
def _trunk_weights(W, x, z, t):
    ax_ = np.abs(x)
    s1 = _step(z - 0.918, 0.085)
    s2 = _step(z - 1.035, 0.085)
    s3 = _step(z - 1.200, 0.032) * (1 - _step(ax_ - 0.042, 0.022))
    s4 = _step(z - 1.262, 0.028) * (ax_ < 0.06)
    W[:, IDX["hips"]] = t * (1 - s1)
    W[:, IDX["spine"]] = t * s1 * (1 - s2)
    up_ = t * s1 * s2
    W[:, IDX["neck"]] = up_ * s3 * (1 - s4)
    W[:, IDX["head"]] = up_ * s3 * s4
    upper = up_ * (1 - s3)
    clav = _smooth((ax_ - 0.035) / 0.055) * _step(z - 1.140, 0.065) * 0.85
    for s, side in SIDES:
        W[:, IDX[f"shoulder.{s}"]] = upper * clav * (x * side > 0)
    W[:, IDX["chest"]] = upper * (1 - clav)


# {
# "責務": {"body_weights": "素体の頂点ごとのウェイトを作る"},
# "処理": ["胴と脚への距離を測る", "左右の腕と指", "脚", "胴・首・頭の順に配る", "ならして4本に制限する"],
# "引数": {"body": "素体"},
# "戻り値": {"W": "(頂点数, 骨数)"}
# }
def body_weights(body):
    """素体の頂点ごとのウェイト (頂点数 x len(DEFORM))。合計 1、影響は最大 4 本。"""
    obj = body.obj
    P = _coords(obj, obj.matrix_world.inverted())
    x, y, z = (P / body.k).T                    # 基準単位
    W = np.zeros((len(P), len(DEFORM)))
    J = joints(body)
    d_body = np.minimum(_torso_distance(body, x, y, z), _leg_distance(body, x, y, z))

    arm = {}
    for s, side in SIDES:
        arm[s] = _arm_membership(body, J, P, x, side, s, d_body)
        hand_w = _arm_weights(body, J, P, W, side, s, arm[s])
        _finger_weights(body, P, W, side, s, hand_w)

    rest = 1 - np.clip(arm["L"] + arm["R"], 0, 1)
    leg = _leg_share(x, y, z, rest)
    _leg_weights(body, J, W, x, y, z, leg)
    _trunk_weights(W, x, z, np.clip(rest - leg, 0, 1))

    W = _relax(obj, W, z, np.abs(x))
    return _limit(W)


# {
# "責務": {"_relax": "面の繋がりに沿ってウェイトをならす"},
# "処理": ["指はならさない", "付け根まわりは多く繰り返す"],
# "引数": {"obj": "素体", "W": "ウェイト", "z": "Z", "ax_": "|X|"},
# "戻り値": {"W": "ならしたウェイト"}
# }
def _relax(obj, W, z, ax_):
    """面のつながりに沿ってウェイトをならす (指はならさない)。付け根まわりは多めに。"""
    edges = np.empty(len(obj.data.edges) * 2, int)
    obj.data.edges.foreach_get("vertices", edges)
    a, b = edges.reshape(-1, 2).T
    n = len(W)
    val = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
    hand = [i for name, i in IDX.items() if name.startswith(("hand", "thumb", "f_"))]
    lam = 0.5 * (1 - _smooth(W[:, hand].sum(1) * 2))
    root = ((z > 0.70) & (z < 0.90) & (ax_ < 0.16)) | ((z > 1.06) & (z < 1.22) & (ax_ > 0.06)
                                                        & (ax_ < 0.19))
    for it in range(60):
        acc = np.zeros_like(W)
        np.add.at(acc, a, W[b])
        np.add.at(acc, b, W[a])
        step = lam * (1.0 if it < 8 else root)
        W = W + step[:, None] * (acc / np.maximum(val, 1)[:, None] - W)
    return W


# {
# "責務": {"_limit": "影響する骨を制限して合計を1にする"},
# "処理": ["小さい値を切る", "上位 count 本を残す", "正規化する"],
# "引数": {"W": "ウェイト", "count": "最大の本数"},
# "戻り値": {"W": "整えたウェイト"}
# }
def _limit(W, count=4):
    """影響する骨を count 本までにして合計を 1 にする。"""
    W = np.where(W < 0.004, 0.0, W)
    if W.shape[1] > count:
        cut = -np.sort(-W, axis=1)[:, count - 1:count]
        W = np.where(W < cut, 0.0, W)
    total = W.sum(1, keepdims=True)
    empty = total[:, 0] <= 0
    W[empty, IDX["hips"]] = 1.0
    total[empty] = 1.0
    return W / total


# ====================================================================
# 服・髪・小物
# ====================================================================
# {
# "責務": {"_Source": "素体の面とウェイトを保持して転写する"},
# "フィールド": {"W": "素体のウェイト", "verts": "素体の頂点", "polys": "素体の面", "all": "全面の (BVH, 面)", "_arm": "左右の腕だけの (BVH, 面) の控え"}
# }
class _Source:
    """素体の面とウェイト。一番近い面の点から重心座標で転写する。"""
    # {
    # "責務": {"__init__": "素体の面の検索木を作る"},
    # "処理": ["頂点と面を読む", "BVH を作る"],
    # "引数": {"body": "素体", "W": "ウェイト"},
    # "戻り値": []
    # }
    def __init__(self, body, W):
        self.W = W
        P = _coords(body.obj, body.obj.matrix_world.inverted())
        self.verts = [Vector(v) for v in P]
        self.polys = [list(p.vertices) for p in body.obj.data.polygons]
        self.all = (BVHTree.FromPolygons(self.verts, self.polys), self.polys)
        self._arm = {}

    # {
    # "責務": {"arm": "片腕の面だけの検索木を返す"},
    # "処理": ["腕と手のウェイトが強い面を選ぶ", "初回だけ作って控える"],
    # "引数": {"s": "L か R"},
    # "戻り値": {"tree": "(BVH, 面)"}
    # }
    def arm(self, s):
        if s not in self._arm:
            cols = [i for n, i in IDX.items() if n.endswith("." + s) and not n.startswith(
                ("thigh", "shin", "foot", "toe", "shoulder"))]
            strong = self.W[:, cols].sum(1) > 0.5
            polys = [p for p in self.polys if all(strong[i] for i in p)]
            self._arm[s] = (BVHTree.FromPolygons(self.verts, polys), polys)
        return self._arm[s]

    # {
    # "責務": {"at": "指定の点のウェイトを素体から転写する"},
    # "処理": ["最寄りの面の点を求める", "重心座標で混ぜる"],
    # "引数": {"points": "点の列", "tree": "使う (BVH, 面)"},
    # "戻り値": ["ウェイト", "距離"]
    # }
    def at(self, points, tree=None):
        bvh, polys = tree or self.all
        out, dist = np.zeros((len(points), self.W.shape[1])), np.zeros(len(points))
        for j, p in enumerate(points):
            loc, _, f, d = bvh.find_nearest(Vector(p))
            ids = polys[f]
            w = poly_3d_calc([self.verts[i] for i in ids], loc)
            out[j] = np.array(w) @ self.W[ids]
            dist[j] = d
        return out, dist


# {
# "責務": {"_components": "メッシュを連結部品に分ける"},
# "処理": ["辺で繋がる頂点をまとめる"],
# "引数": {"obj": "対象"},
# "戻り値": {"comps": "部品ごとの頂点番号"}
# }
def _components(obj):
    """連結部品ごとの頂点番号。"""
    parent = list(range(len(obj.data.vertices)))

    # {
    # "責務": {"find": "頂点の属する代表を返す"},
    # "処理": ["親をたどりながら経路を縮める"],
    # "引数": {"i": "頂点番号"},
    # "戻り値": {"root": "代表の番号"}
    # }
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in obj.data.edges:
        a, b = (find(i) for i in e.vertices)
        if a != b:
            parent[a] = b
    out = {}
    for i in range(len(parent)):
        out.setdefault(find(i), []).append(i)
    return [np.array(v) for v in out.values()]


# {
# "責務": {"_torso_by_height": "高さだけで胴の骨に配る"},
# "処理": ["腰・背骨・胸を切り替える"],
# "引数": {"z": "基準の高さ"},
# "戻り値": {"W": "ウェイト"}
# }
def _torso_by_height(z):
    W = np.zeros((len(z), len(DEFORM)))
    s1, s2 = _step(z - 0.918, 0.085), _step(z - 1.035, 0.085)
    W[:, IDX["hips"]] = 1 - s1
    W[:, IDX["spine"]] = s1 * (1 - s2)
    W[:, IDX["chest"]] = s1 * s2
    return W


# {
# "責務": {"_skirt": "広がる裾のウェイトを作る"},
# "処理": ["高さと前後で腿の割合を決める", "左右の腿に配り残りは胴"],
# "引数": {"Q": "基準座標の頂点"},
# "戻り値": {"W": "ウェイト"}
# }
def _skirt(Q):
    """広がる裾: 腰と両腿を左右になだらかに配り、脚の間で裂けないようにする。

    裾は腿より外にあるので、腿にそのまま従わせると座ったときにめくれ上がる。
    腰と腿を半々ほどにすると腿の上に掛かる形になる。
    """
    x, y, z = Q.T
    rear = _step(y - 0.01, 0.14)
    share = _smooth((0.895 - z) / 0.14) * (0.53 - 0.18 * rear)
    left = _step(x, 0.10)
    W = _torso_by_height(z) * (1 - share)[:, None]
    W[:, IDX["thigh.L"]] += share * left
    W[:, IDX["thigh.R"]] += share * (1 - left)
    return W


# {
# "責務": {"_hair": "髪のウェイトを作る"},
# "処理": ["あごより上は頭", "下は胴へ移す"],
# "引数": {"Q": "基準座標の頂点"},
# "戻り値": {"W": "ウェイト"}
# }
def _hair(Q):
    """髪: あごより上は頭、下へ垂れる分は胴へ移す (腕や脚には付けない)。"""
    z = Q[:, 2]
    head = _smooth((z - 1.02) / 0.23)[:, None]
    W = _torso_by_height(z) * (1 - head)
    W[:, IDX["head"]] += head[:, 0]
    return W


# {
# "責務": {"_is_hair": "髪のオブジェクトかを調べる"},
# "処理": ["名前とコレクション名に Hair があるか見る"],
# "引数": {"obj": "対象"},
# "戻り値": {"hairy": "髪なら True"}
# }
def _is_hair(obj):
    return any("Hair" in c.name for c in obj.users_collection) or "Hair" in obj.name


# {
# "責務": {"_is_head_part": "部品が頭に固定する物かを調べる"},
# "処理": ["全体があごより上か、頭の近くの小さな飾りなら真"],
# "引数": {"body": "素体", "p": "頂点", "q": "基準座標の頂点", "c": "中心", "hairy": "髪か"},
# "戻り値": {"head": "頭に固定するなら True"}
# }
def _is_head_part(body, p, q, c, hairy):
    k = body.k
    size = np.linalg.norm(q.max(0) - q.min(0))
    high = c[2] > body.chin_z + 0.04 * k and abs(c[0]) < 0.25 * k and not hairy and size < 0.2
    return p[:, 2].min() > body.chin_z - 0.035 * k or high


# {
# "責務": {"_side_of_arm": "部品の中心がどちらの腕の近くかを調べる"},
# "処理": ["左右の腕の線分との距離を測る"],
# "引数": {"body": "素体", "c": "中心"},
# "戻り値": {"s": "L か R。腕でなければ None"}
# }
def _side_of_arm(body, c):
    side_of = None
    for s, side in SIDES:
        pts = [body.arm_point(side, t)[0] for t in (0.25, 1.0, 2.0)]
        if min(_seg_dist(c[None], a, b)[0][0] for a, b in zip(pts, pts[1:])) < 0.022 * body.k:
            side_of = s
    return side_of


# {
# "責務": {"_nearby_weights": "近くの固定済み部品のウェイトを探す"},
# "処理": ["固定済みの点との最短距離を求める", "素体より近ければそのウェイトを返す"],
# "引数": {"p": "間引いた頂点", "pool": "固定済みの (点, ウェイト)", "limit": "素体までの距離", "k": "倍率"},
# "戻り値": {"w": "ウェイト。無ければ None"}
# }
def _nearby_weights(p, pool, limit, k):
    PP = np.concatenate([a for a, _ in pool])
    d2 = ((p[:, None] - PP[None, ::3]) ** 2).sum(2)
    i, j = np.unravel_index(np.argmin(d2), d2.shape)
    if math.sqrt(d2[i, j]) / k < limit:
        return np.concatenate([w for _, w in pool])[::3][j]
    return None


# {
# "責務": {"_is_skirt": "部品が広がる裾かを調べる"},
# "処理": ["腕でなく、腰の中心にあって幅が広く体から離れているか見る"],
# "引数": {"side_of": "腕の側", "cq": "基準座標の中心", "q": "基準座標の頂点", "dist": "素体までの距離"},
# "戻り値": {"skirt": "裾なら True"}
# }
def _is_skirt(side_of, cq, q, dist):
    return (not side_of and abs(cq[0]) < 0.07 and 0.55 < cq[2] < 0.95 and np.ptp(q[:, 0]) > 0.22
            and dist.max() > 0.035)


# {
# "責務": {"_cloth_weights": "服と小物の部品のウェイトを形と距離で決める"},
# "処理": ["素体までの距離を測る", "離れた飾りは近くの部品に合わせる", "裾・小物・離れた物・密着する服で分ける"],
# "引数": {"body": "素体", "src": "転写元", "p": "頂点", "q": "基準座標の頂点", "pool": "固定済みの (点, ウェイト)"},
# "戻り値": {"w": "ウェイト"}
# }
def _cloth_weights(body, src, p, q, pool):
    k = body.k
    c = p.mean(0)
    size = np.linalg.norm(q.max(0) - q.min(0))
    side_of = _side_of_arm(body, c)
    tree = src.arm(side_of) if side_of else None
    step = max(1, len(p) // 300)
    dist = src.at(p[::step], tree)[1] / k
    if size < 0.2 and dist.min() > 0.028 and pool:     # 体から離れた飾り: 付いている物に従う
        near_other = _nearby_weights(p[::step], pool, dist.min(), k)
        if near_other is not None:
            return near_other
    if _is_skirt(side_of, c / k, q, dist):
        return _skirt(q)
    if size < 0.14:                                    # 小物は1点の値で固める
        return src.at(c[None], tree)[0][0]
    if dist.mean() > 0.045:                            # 大きく離れた物は付け根の値で固める
        near = p[::step][np.argmin(dist)]
        return src.at(near[None], tree)[0][0]
    return src.at(p, tree)[0]


# {
# "責務": {"_pin_weights": "部品を1本の骨に固定する"},
# "処理": ["全頂点を指定の骨だけにする"],
# "引数": {"W": "ウェイト (書き込む)", "comp": "頂点番号", "bone_": "論理名"},
# "戻り値": []
# }
def _pin_weights(W, comp, bone_):
    W[comp] = 0.0
    W[comp, IDX[bone_]] = 1.0


# {
# "責務": {"_kind_weights": "部品の種類に応じたウェイトを書き込む"},
# "処理": ["指定の骨があれば固定する", "頭の物は頭に固定する", "髪は髪の規則", "それ以外は服の規則", "固定済みとして控える"],
# "引数": {"obj": "対象", "body": "素体", "src": "転写元", "hint": "固定する骨 (省略可)", "comps": "部品の一覧", "W": "ウェイト (書き込む)", "pool": "固定済みの (点, ウェイト)"},
# "戻り値": []
# }
def _kind_weights(obj, body, src, hint, comps, W, pool):
    """obj の部品 comps のウェイトを W に書き込む。pool は固定済みの (点, ウェイト)。"""
    P = _coords(obj, body.obj.matrix_world.inverted())
    Q = P / body.k
    hairy = not hint and _is_hair(obj)
    for comp in comps:
        p, q = P[comp], Q[comp]
        if hint:
            _pin_weights(W, comp, hint)
        elif _is_head_part(body, p, q, p.mean(0), hairy):
            _pin_weights(W, comp, "head")
        elif hairy:
            W[comp] = _hair(q)
        else:
            W[comp] = _cloth_weights(body, src, p, q, pool)
        pool.append((p, W[comp]))


# {
# "責務": {"_weigh": "複数の服や小物にウェイトを付ける"},
# "処理": ["部品に分ける", "大きい部品から順に決める", "頂点グループと変形を設定する"],
# "引数": {"arm": "アーマチュア", "body": "素体", "src": "転写元", "objects": "対象", "hints": "固定指定", "preserve": "体積維持"},
# "戻り値": []
# }
def _weigh(arm, body, src, objects, hints, preserve):
    """objects をまとめて処理する。大きい部品から決め、小さい飾りは近くの部品に合わせる。"""
    objs = [o for o in objects if o.type == "MESH" and o != body.obj and o.data.vertices]
    to_local = body.obj.matrix_world.inverted()
    jobs, out, pool = [], [], []
    for n, ob in enumerate(objs):
        P = _coords(ob, to_local)
        out.append(np.zeros((len(P), len(DEFORM))))
        for comp in _components(ob):
            jobs.append((-float(np.linalg.norm(np.ptp(P[comp], axis=0))), n, len(jobs), comp))
    for _, n, _, comp in sorted(jobs, key=lambda j: j[:3]):
        _kind_weights(objs[n], body, src, _hint_for(objs[n], hints), [comp], out[n], pool)
    for ob, W in zip(objs, out):
        _apply(arm, ob, _limit(W), preserve)


# {
# "責務": {"_write_vertex_groups": "ウェイトを頂点グループに書く"},
# "処理": ["既存のグループを消す", "同じ値の頂点をまとめて追加する"],
# "引数": {"obj": "対象", "W": "ウェイト", "scheme": "命名方式"},
# "戻り値": []
# }
def _write_vertex_groups(obj, W, scheme):
    obj.vertex_groups.clear()
    for i, name in enumerate(DEFORM):
        col = np.round(W[:, i], 5)
        used = np.nonzero(col)[0]
        if not len(used):
            continue
        g = obj.vertex_groups.new(name=bone_name(name, scheme))
        for v in np.unique(col[used]):
            g.add(np.nonzero(col == v)[0].tolist(), float(v), "REPLACE")


# {
# "責務": {"_add_armature_modifier": "アーマチュア変形を付ける"},
# "処理": ["無ければ追加する", "輪郭線より前に並べる"],
# "引数": {"arm": "アーマチュア", "obj": "対象", "preserve": "体積維持"},
# "戻り値": []
# }
def _add_armature_modifier(arm, obj, preserve):
    mod = next((m for m in obj.modifiers if m.type == "ARMATURE"), None)
    mod = mod or obj.modifiers.new("Rig", "ARMATURE")
    mod.object = arm
    mod.use_deform_preserve_volume = preserve
    line = obj.modifiers.find("Outline")
    if line >= 0 and obj.modifiers.find(mod.name) > line:     # 輪郭線は変形の後
        obj.modifiers.move(obj.modifiers.find(mod.name), line)


# {
# "責務": {"_parent_to": "見た目の位置を保ってアーマチュアの子にする"},
# "処理": ["親を設定して元のワールド行列を戻す"],
# "引数": {"arm": "アーマチュア", "obj": "対象"},
# "戻り値": []
# }
def _parent_to(arm, obj):
    if obj.parent != arm:
        M = obj.matrix_world.copy()
        obj.parent = arm
        obj.matrix_parent_inverse = arm.matrix_world.inverted()
        obj.matrix_world = M


# {
# "責務": {"_apply": "ウェイト・変形・親子を設定する"},
# "処理": ["頂点グループを書く", "変形を付ける", "子にする"],
# "引数": {"arm": "アーマチュア", "obj": "対象", "W": "ウェイト", "preserve": "体積維持"},
# "戻り値": []
# }
def _apply(arm, obj, W, preserve):
    _write_vertex_groups(obj, W, arm["scheme"])
    _add_armature_modifier(arm, obj, preserve)
    _parent_to(arm, obj)


# {
# "責務": {"_hint_for": "固定する骨の指定を返す"},
# "処理": ["オブジェクトの属性を優先し、無ければ名前で引く"],
# "引数": {"obj": "対象", "hints": "名前ごとの指定"},
# "戻り値": {"bone": "論理名か None"}
# }
def _hint_for(obj, hints):
    if "rig_bone" in obj:
        return obj["rig_bone"]
    base = obj.name.split(".")[0]
    return (hints or {}).get(base)


# {
# "責務": {"bind": "服・髪・小物にウェイトを付ける"},
# "処理": ["素体のウェイトを作る", "転写と規則で付ける"],
# "引数": {"arm": "アーマチュア", "body": "素体", "objects": "対象", "hints": "固定指定", "preserve_volume": "体積維持 (省略時は骨の設定)"},
# "戻り値": []
# }
def bind(arm, body, objects, hints=None, preserve_volume=None):
    """服・髪・小物にウェイトを付ける (素体からの転写と規則)。

    hints: {オブジェクト名 (.001 を除く): 論理ボーン名} で1本の骨に固定する。
    ob["rig_bone"] = "hand.R" でも指定できる。
    """
    preserve = bool(arm.get("preserve", 0)) if preserve_volume is None else preserve_volume
    bpy.context.view_layer.update()
    _weigh(arm, body, _Source(body, body_weights(body)), objects, hints, preserve)


# ====================================================================
# 骨を作る
# ====================================================================
# {
# "責務": {"_edit": "編集モードで骨を操作する"},
# "処理": ["対象を選んで編集モードに入る", "関数を呼ぶ", "元に戻す"],
# "引数": {"arm": "アーマチュア", "fn": "EditBones を受ける関数"},
# "戻り値": []
# }
def _edit(arm, fn):
    view = bpy.context.view_layer
    old = view.objects.active
    if old and old.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    view.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn(arm.data.edit_bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view.objects.active = old or arm


# {
# "責務": {"_new_armature": "空のアーマチュアを素体の位置に作る"},
# "処理": ["作ってシーンに置く", "命名方式などを記録する"],
# "引数": {"body": "素体", "preserve_volume": "体積維持", "name": "名前"},
# "戻り値": {"arm": "アーマチュア"}
# }
def _new_armature(body, preserve_volume, name):
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.update()
    arm.matrix_world = body.obj.matrix_world.copy()
    arm["scheme"], arm["preserve"] = "blender", int(preserve_volume)
    arm["mmd_rig_body"] = body.obj.name
    return arm


# {
# "責務": {"_make_bones": "関節表から骨を作る"},
# "処理": ["位置とロールを設定する", "親子と接続を設定する", "変形しない骨を指定する"],
# "引数": {"eb": "EditBones", "J": "関節表"},
# "戻り値": []
# }
def _make_bones(eb, J):
    for bname, (head, tail, parent) in J.items():
        b = eb.new(bname)
        b.head, b.tail = head, tail
        b.align_roll(Vector((0, 0, 1)) if bname.startswith(("foot", "toe")) else Vector((0, -1, 0)))
        if parent:
            b.parent = eb[parent]
            b.use_connect = (b.head - eb[parent].tail).length < 1e-6 and not bname.startswith(
                ("thumb", "f_"))
        b.use_deform = bname not in ("root", "center")


# {
# "責務": {"add_rig": "素体に骨を入れてウェイトを付ける"},
# "処理": ["骨を作る", "素体のウェイトを付ける", "服や小物に付ける", "命名方式と IK を設定する"],
# "引数": {"body": "素体", "scheme": "命名方式", "ik": "足の IK", "objects": "対象 (省略時は全メッシュ)", "preserve_volume": "体積維持", "hints": "固定指定", "corrective": "しわのならし", "name": "名前"},
# "戻り値": {"arm": "アーマチュア"}
# }
def add_rig(body, scheme="blender", ik=False, objects=None, preserve_volume=False, hints=None,
            corrective=True, name="Rig"):
    """素体に骨を入れ、素体と objects (省略時はシーンの全メッシュ) にウェイトを付ける。

    preserve_volume: デュアルクォータニオン変形 (Blender 専用)。腕上げで肩がふくらむので既定は切。
    """
    if scheme not in SCHEMES:
        raise ValueError(f"scheme は {SCHEMES} のいずれか")
    J = joints(body)
    arm = _new_armature(body, preserve_volume, name)
    _edit(arm, lambda eb: _make_bones(eb, J))
    arm.data.display_type = "OCTAHEDRAL"
    arm.show_in_front = True
    bpy.context.view_layer.update()
    W = body_weights(body)
    _apply(arm, body.obj, W, preserve_volume)
    if corrective:
        _corrective(body.obj)
    if objects is None:
        objects = [o for o in bpy.context.scene.collection.all_objects if o.type == "MESH"]
    _weigh(arm, body, _Source(body, W), objects, hints, preserve_volume)
    set_scheme(arm, scheme)
    if ik:
        add_leg_ik(arm)
    return arm


# {
# "責務": {"_corrective": "曲げた所のしわをならす変形を付ける"},
# "処理": ["Corrective Smooth を足して輪郭線より前に置く"],
# "引数": {"obj": "素体"},
# "戻り値": []
# }
def _corrective(obj):
    """曲げた所 (脚の付け根・ひじ) のしわをならす。Blender 専用で、書き出しには入らない。"""
    m = obj.modifiers.new("RigSmooth", "CORRECTIVE_SMOOTH")
    m.factor, m.iterations, m.scale = 0.6, 16, 1.0
    m.smooth_type = "LENGTH_WEIGHTED"
    m.use_pin_boundary = False
    line = obj.modifiers.find("Outline")
    if line >= 0:
        obj.modifiers.move(obj.modifiers.find(m.name), line)


# {
# "責務": {"_rename_bones": "骨と頂点グループの名前を付け替える"},
# "処理": ["対応表を作る", "対象メッシュのグループを控える", "骨とグループを改名する"],
# "引数": {"arm": "アーマチュア", "J": "関節表", "old": "今の命名方式", "scheme": "新しい命名方式"},
# "戻り値": []
# }
def _rename_bones(arm, J, old, scheme):
    logical = [n for n in J if bone_name(n, old) in arm.data.bones]
    ren = {bone_name(n, old): bone_name(n, scheme) for n in logical}
    meshes = [o for o in bpy.data.objects
              if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]
    groups = [(g, ren.get(g.name, g.name)) for o in meshes for g in o.vertex_groups]
    for old_name, new_name in ren.items():
        arm.data.bones[old_name].name = new_name
    for g, new_name in groups:
        if g.name != new_name:
            g.name = new_name


# {
# "責務": {"_get_or_add": "骨を返し、無ければ変形しない骨として作る"},
# "処理": ["存在を確かめて作る"],
# "引数": {"eb": "EditBones", "J": "関節表", "n": "論理名", "scheme": "命名方式"},
# "戻り値": {"bone": "EditBone"}
# }
def _get_or_add(eb, J, n, scheme):
    name = bone_name(n, scheme)
    if name not in eb:
        b = eb.new(name)
        b.head, b.tail = J[n][0], J[n][1]
        b.align_roll(Vector((0, -1, 0)))
        b.use_deform = False
    return eb[name]


# {
# "責務": {"_fix_hips": "命名方式に合わせて腰まわりの親子と向きを直す"},
# "処理": ["根元の骨を足すか消す", "下半身の向きと背骨の親を決める"],
# "引数": {"eb": "EditBones", "J": "関節表", "scheme": "命名方式"},
# "戻り値": []
# }
def _fix_hips(eb, J, scheme):
    hips, spine = eb[bone_name("hips", scheme)], eb[bone_name("spine", scheme)]
    spine.use_connect = False
    waist, low = J["spine"][0], J["hips"][0]
    if scheme == "vrchat":
        hips.parent = None
        for n in ("center", "root"):
            if bone_name(n, scheme) in eb:
                eb.remove(eb[bone_name(n, scheme)])
    else:
        _get_or_add(eb, J, "center", scheme).parent = _get_or_add(eb, J, "root", scheme)
        hips.parent = _get_or_add(eb, J, "center", scheme)
    if scheme == "mmd":                      # 下半身は腰から下向き
        hips.head, hips.tail = waist, low
        spine.parent = _get_or_add(eb, J, "center", scheme)
    else:
        hips.head, hips.tail = low, waist
        spine.parent = hips
        spine.use_connect = True
    hips.align_roll(Vector((0, -1, 0)))


# {
# "責務": {"set_scheme": "命名方式を切り替える"},
# "処理": ["IK とポーズを外す", "改名する", "腰まわりを直す", "IK を戻す"],
# "引数": {"arm": "アーマチュア", "scheme": "命名方式"},
# "戻り値": []
# }
def set_scheme(arm, scheme):
    """命名方式を切り替える。頂点グループ名と腰まわりの親子も合わせる。

    mmd: 全ての親→センター→下半身(下向き)/上半身、 vrchat: Hips が根元 (Root/Center なし)、
    blender: root→center→hips→spine。ポーズは消してから呼ぶ。
    """
    if scheme not in SCHEMES:
        raise ValueError(f"scheme は {SCHEMES} のいずれか")
    had_ik = any(c.type == "IK" for pb in arm.pose.bones for c in pb.constraints)
    remove_leg_ik(arm)
    reset_pose(arm)
    old = arm["scheme"]
    J = joints(body_of(bpy.data.objects[arm["mmd_rig_body"]]))
    _rename_bones(arm, J, old, scheme)
    arm["scheme"] = scheme
    _edit(arm, lambda eb: _fix_hips(eb, J, scheme))
    if had_ik:
        add_leg_ik(arm)


# {
# "責務": {"_make_ik_bones": "足 IK の目標の骨を作る"},
# "処理": ["足の骨と同じ位置に置き根元の子にする"],
# "引数": {"eb": "EditBones", "scheme": "命名方式"},
# "戻り値": []
# }
def _make_ik_bones(eb, scheme):
    for s, _ in SIDES:
        foot = eb[bone_name(f"foot.{s}", scheme)]
        ik_name = bone_name(f"foot_ik.{s}", scheme)
        b = eb.get(ik_name) or eb.new(ik_name)
        b.head, b.tail, b.roll = foot.head, foot.tail, foot.roll
        b.parent = eb.get(bone_name("root", scheme))
        b.use_deform = False


# {
# "責務": {"_add_ik_constraints": "脛に IK、足首に回転コピーを付ける"},
# "処理": ["左右それぞれに拘束を足す"],
# "引数": {"arm": "アーマチュア", "scheme": "命名方式"},
# "戻り値": []
# }
def _add_ik_constraints(arm, scheme):
    for s, _ in SIDES:
        shin = arm.pose.bones[bone_name(f"shin.{s}", scheme)]
        foot = arm.pose.bones[bone_name(f"foot.{s}", scheme)]
        c = shin.constraints.new("IK")
        c.target, c.subtarget, c.chain_count = arm, bone_name(f"foot_ik.{s}", scheme), 2
        r = foot.constraints.new("COPY_ROTATION")
        r.target, r.subtarget = arm, bone_name(f"foot_ik.{s}", scheme)


# {
# "責務": {"add_leg_ik": "足の IK を付ける"},
# "処理": ["目標の骨を作る", "拘束を足す"],
# "引数": {"arm": "アーマチュア"},
# "戻り値": []
# }
def add_leg_ik(arm):
    """足の IK (ひざ-足の2本)。足首の向きは IK の骨に従う。"""
    scheme = arm["scheme"]
    _edit(arm, lambda eb: _make_ik_bones(eb, scheme))
    _add_ik_constraints(arm, scheme)


# {
# "責務": {"remove_leg_ik": "足の IK を外す"},
# "処理": ["拘束を消す", "IK の骨を消す"],
# "引数": {"arm": "アーマチュア"},
# "戻り値": []
# }
def remove_leg_ik(arm):
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            if c.type in ("IK", "COPY_ROTATION"):
                pb.constraints.remove(c)
    names = [bone_name(f"foot_ik.{s}", arm["scheme"]) for s, _ in SIDES]
    if any(n in arm.data.bones for n in names):
        _edit(arm, lambda eb: [eb.remove(eb[n]) for n in names if n in eb])


# {
# "責務": {"wear": "衣装を着せてウェイトを付ける"},
# "処理": ["着せる", "ウェイトを付ける"],
# "引数": {"arm": "アーマチュア", "body": "素体", "outfit": "衣装名"},
# "戻り値": {"col": "衣装のコレクション"}
# }
def wear(arm, body, outfit):
    """mb.wear で着せて、服にウェイトを付ける。何度呼んでもよい。"""
    col = mb.wear(body, outfit)
    bind(arm, body, list(col.objects))
    return col


# ====================================================================
# ポーズ
# ====================================================================
# {
# "責務": {"bone": "論理名のポーズボーンを返す"},
# "処理": ["命名方式の名前に変えて引く"],
# "引数": {"arm": "アーマチュア", "logical": "論理名"},
# "戻り値": {"pb": "ポーズボーン"}
# }
def bone(arm, logical):
    return arm.pose.bones[bone_name(logical, arm["scheme"])]


# {
# "責務": {"rotate": "骨を根元中心に軸まわりで回す"},
# "処理": ["回転行列を作って掛ける"],
# "引数": {"arm": "アーマチュア", "logical": "論理名", "axis": "回転軸", "degrees": "角度"},
# "戻り値": []
# }
def rotate(arm, logical, axis, degrees):
    """骨の根元を中心に、アーマチュア座標の axis まわりに回す。親から順に呼ぶ。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    h = pb.head.copy()
    R = Matrix.Rotation(math.radians(degrees), 4, Vector(axis).normalized())
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()


# {
# "責務": {"bend": "骨の先を指定の向きへ曲げる"},
# "処理": ["回転軸を求めて回す"],
# "引数": {"arm": "アーマチュア", "logical": "論理名", "toward": "向き", "degrees": "角度"},
# "戻り値": []
# }
def bend(arm, logical, toward, degrees):
    """骨の先を toward の向きへ degrees 度曲げる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    d = (pb.tail - pb.head).normalized()
    axis = d.cross(Vector(toward).normalized())
    if axis.length > 1e-5:
        rotate(arm, logical, axis, degrees)


# {
# "責務": {"twist": "骨を軸まわりにひねる"},
# "処理": ["骨の向きを軸にして回す"],
# "引数": {"arm": "アーマチュア", "logical": "論理名", "degrees": "角度"},
# "戻り値": []
# }
def twist(arm, logical, degrees):
    """骨の軸まわりにひねる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    rotate(arm, logical, pb.tail - pb.head, degrees)


# {
# "責務": {"reset_pose": "全ポーズを初期に戻す"},
# "処理": ["各骨の変形を単位行列にする"],
# "引数": {"arm": "アーマチュア"},
# "戻り値": []
# }
def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


# {
# "責務": {"_match_twist": "骨の軸まわりのひねりを目標の手のひらの向きに合わせる"},
# "処理": ["現在の向きを求める", "軸に垂直な成分の角度差だけ回す"],
# "引数": {"arm": "アーマチュア", "logical": "論理名", "d": "骨の向き", "start": "レスト時の向き", "goal": "目標の向き"},
# "戻り値": []
# }
def _match_twist(arm, logical, d, start, goal):
    pb = bone(arm, logical)
    delta = pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted()
    now = delta @ Vector(start)
    now, want = (v - d * v.dot(d) for v in (now, Vector(goal)))
    if now.length > 1e-5 and want.length > 1e-5:
        angle = math.atan2(now.cross(want).dot(d), now.dot(want))
        if abs(angle) > 1e-4:
            rotate(arm, logical, d, math.degrees(angle))


# {
# "責務": {"_aim": "骨を指定の向きへ向ける"},
# "処理": ["向きの差だけ回す", "指定があればひねりを合わせる"],
# "引数": {"arm": "アーマチュア", "logical": "論理名", "direction": "向き", "start": "レスト時の手のひら", "goal": "目標の手のひら"},
# "戻り値": []
# }
def _aim(arm, logical, direction, start=None, goal=None):
    """骨を direction へ向ける。start/goal (レスト時と目標の手のひらの向き) があればひねりも合わせる。"""
    bpy.context.view_layer.update()
    pb = bone(arm, logical)
    d = Vector(direction).normalized()
    q = (pb.tail - pb.head).normalized().rotation_difference(d)
    if q.angle > 1e-5:
        rotate(arm, logical, q.axis, math.degrees(q.angle))
    if start is not None:
        _match_twist(arm, logical, d, start, goal)


# {
# "責務": {"_reset_arms": "肩から手までのポーズを初期に戻す"},
# "処理": ["左右の4本を単位行列にする"],
# "引数": {"arm": "アーマチュア"},
# "戻り値": []
# }
def _reset_arms(arm):
    for s, _ in SIDES:
        for stem in ("shoulder", "upper_arm", "forearm", "hand"):
            bone(arm, f"{stem}.{s}").matrix_basis = Matrix.Identity(4)


# {
# "責務": {"_hand_offset": "手の骨と指の向きのずれを返す"},
# "処理": ["レストの手の骨の向きを取る"],
# "引数": {"arm": "アーマチュア", "s": "L か R"},
# "戻り値": {"v": "単位ベクトル"}
# }
def _hand_offset(arm, s):
    rest = arm.data.bones[bone_name(f"hand.{s}", arm["scheme"])]
    return (rest.tail_local - rest.head_local).normalized()


# {
# "責務": {"_pose_t": "片腕を T ポーズにする"},
# "処理": ["上腕と前腕を水平にする", "手のひらを下にする"],
# "引数": {"arm": "アーマチュア", "body": "素体", "s": "L か R", "side": "左右"},
# "戻り値": []
# }
def _pose_t(arm, body, s, side):
    _, hand_dir, palm, _ = body.hand_frame(side)
    offset = _hand_offset(arm, s)
    out = Vector((side, 0, 0))
    _aim(arm, f"upper_arm.{s}", out)
    _aim(arm, f"forearm.{s}", out)
    _aim(arm, f"hand.{s}", hand_dir.rotation_difference(out) @ offset, palm, (0, 0, -1))


# {
# "責務": {"_pose_a": "片腕を A ポーズにする"},
# "処理": ["mb.A_POSE の向きに上腕・前腕・手を合わせる"],
# "引数": {"arm": "アーマチュア", "body": "素体", "s": "L か R", "side": "左右"},
# "戻り値": []
# }
def _pose_a(arm, body, s, side):
    _, hand_dir, palm, _ = body.hand_frame(side)
    offset = _hand_offset(arm, s)
    h = mb.A_POSE["L" if side > 0 else "R"]
    sh, el, wr = (Vector(v) for v in h["arm"])
    _aim(arm, f"upper_arm.{s}", el - sh)
    _aim(arm, f"forearm.{s}", wr - el)
    want = Vector(h["hand_dir"]).normalized()
    _aim(arm, f"hand.{s}", hand_dir.rotation_difference(want) @ offset, palm, h["palm"])


# {
# "責務": {"set_arm_pose": "腕を T か A のポーズにする"},
# "処理": ["腕のポーズを戻す", "左右の腕を向ける"],
# "引数": {"arm": "アーマチュア", "style": "\"T\" か \"A\""},
# "戻り値": []
# }
def set_arm_pose(arm, style="T"):
    """腕を T ポーズ (水平・手のひら下) か A ポーズ (mb.A_POSE) にする。腕以外は変えない。

    ポーズとして付けるので、レストポーズと頂点は素体を作ったときのまま。
    """
    if style not in ("T", "A"):
        raise ValueError('style は "T" か "A"')
    body = body_of(bpy.data.objects[arm["mmd_rig_body"]])
    _reset_arms(arm)
    pose = _pose_t if style == "T" else _pose_a
    for s, side in SIDES:
        pose(arm, body, s, side)
    bpy.context.view_layer.update()


# ====================================================================
# Blender の画面
# ====================================================================


# {
# "責務": {"_unrigged_meshes": "骨の対象にするメッシュを集める"},
# "処理": ["骨の無いメッシュと対象の素体を選び、他の素体は除く"],
# "引数": {"context": "Blender の文脈", "ob": "素体"},
# "戻り値": {"meshes": "対象の一覧"}
# }
def _unrigged_meshes(context, ob):
    return [o for o in context.scene.objects if o.type == "MESH"
            and (o == ob or not any(m.type == "ARMATURE" for m in o.modifiers))
            and (o == ob or "mmd_body" not in o)]


# {
# "責務": {"MMD_OT_add_rig": "選んだ素体に骨を入れる操作"},
# "フィールド": {"bl_idname": "操作の識別子", "bl_label": "表示名", "bl_options": "操作の性質", "scheme": "ボーン名の方式", "ik": "足の IK"}
# }
class MMD_OT_add_rig(bpy.types.Operator):
    """選んだ素体に骨を入れ、服や髪にもウェイトを付ける"""
    bl_idname = "mmd.add_rig"
    bl_label = "骨を入れる"
    bl_options = {"REGISTER", "UNDO"}
    scheme: bpy.props.EnumProperty(name="ボーン名", items=[
        ("blender", "Blender (.L/.R)", ""), ("mmd", "MMD (日本語)", ""),
        ("vrchat", "VRChat / Unity", "")])
    ik: bpy.props.BoolProperty(name="足の IK", default=False)

    # {
    # "責務": {"poll": "素体があるときだけ使えるようにする"},
    # "処理": ["モードと素体を確かめる"],
    # "引数": {"context": "Blender の文脈"},
    # "戻り値": {"ok": "使えるなら True"}
    # }
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and mb._active_body(context) is not None

    # {
    # "責務": {"execute": "素体に骨を入れる"},
    # "処理": ["骨があれば中止する", "対象のメッシュを集めて骨を入れる"],
    # "引数": {"context": "Blender の文脈"},
    # "戻り値": {"result": "完了か中止の状態"}
    # }
    def execute(self, context):
        ob = mb._active_body(context)
        if any(m.type == "ARMATURE" for m in ob.modifiers):
            self.report({"ERROR"}, "この素体には骨が入っています")
            return {"CANCELLED"}
        add_rig(body_of(ob), self.scheme, self.ik, objects=_unrigged_meshes(context, ob))
        return {"FINISHED"}

    # {
    # "責務": {"invoke": "設定の入力画面を出す"},
    # "処理": ["ダイアログを開く"],
    # "引数": {"context": "Blender の文脈", "event": "起動イベント"},
    # "戻り値": {"result": "入力待ち状態"}
    # }
    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


# {
# "責務": {"MMD_OT_arm_pose": "腕のポーズを変える操作"},
# "フィールド": {"bl_idname": "操作の識別子", "bl_label": "表示名", "bl_options": "操作の性質", "style": "T か A"}
# }
class MMD_OT_arm_pose(bpy.types.Operator):
    """腕を T ポーズ / A ポーズにする"""
    bl_idname = "mmd.arm_pose"
    bl_label = "腕のポーズ"
    bl_options = {"REGISTER", "UNDO"}
    style: bpy.props.EnumProperty(name="ポーズ", items=[("T", "T ポーズ", ""), ("A", "A ポーズ", "")])

    # {
    # "責務": {"poll": "骨があるときだけ使えるようにする"},
    # "処理": ["モードと骨を確かめる"],
    # "引数": {"context": "Blender の文脈"},
    # "戻り値": {"ok": "使えるなら True"}
    # }
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active_rig(context) is not None

    # {
    # "責務": {"execute": "腕のポーズを変える"},
    # "処理": ["set_arm_pose を呼ぶ"],
    # "引数": {"context": "Blender の文脈"},
    # "戻り値": {"result": "完了状態"}
    # }
    def execute(self, context):
        set_arm_pose(_active_rig(context), self.style)
        return {"FINISHED"}


# {
# "責務": {"_active_rig": "操作対象のアーマチュアを探す"},
# "処理": ["選択中から親をたどり、無ければシーン内を使う"],
# "引数": {"context": "Blender の文脈"},
# "戻り値": {"ob": "アーマチュア。無ければ None"}
# }
def _active_rig(context):
    ob = context.active_object
    while ob and "mmd_rig_body" not in ob:
        ob = ob.parent
    return ob or next((o for o in context.scene.objects if "mmd_rig_body" in o), None)


# {
# "責務": {"MMD_PT_rig": "サイドバーの「MMD 骨」パネル"},
# "フィールド": {"bl_label": "見出し", "bl_space_type": "表示する画面", "bl_region_type": "表示する領域", "bl_category": "タブ名"}
# }
class MMD_PT_rig(bpy.types.Panel):
    bl_label = "MMD 骨"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD"

    # {
    # "責務": {"draw": "パネルの中身を描く"},
    # "処理": ["骨を入れるボタンとポーズのボタンを置く"],
    # "引数": {"context": "Blender の文脈"},
    # "戻り値": []
    # }
    def draw(self, context):
        self.layout.operator("mmd.add_rig")
        row = self.layout.row()
        row.operator("mmd.arm_pose", text="T ポーズ").style = "T"
        row.operator("mmd.arm_pose", text="A ポーズ").style = "A"


_CLASSES = (MMD_OT_add_rig, MMD_OT_arm_pose, MMD_PT_rig)


# {
# "責務": {"register": "アドオンのクラスを登録する"},
# "処理": ["順に登録する"],
# "引数": {},
# "戻り値": []
# }
def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)


# {
# "責務": {"unregister": "アドオンのクラスの登録を外す"},
# "処理": ["逆順に外す"],
# "引数": {},
# "戻り値": []
# }
def unregister():
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
