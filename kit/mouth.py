# 口の横幅と縦幅を変える。数値は mouth.json。何度呼んでも、元の形からの大きさになる。
#
# ===== このファイルの地図 =====
# config / get: 設定と今の値を読む
# refresh: 顔のメッシュすべてに今の値を反映する
#   _scale_face: 1つの顔の全表情キーを、口の周りだけ縮める
import json
import math
import os

import bpy
import numpy as np

import vr_body

HERE = os.path.dirname(os.path.abspath(__file__))
# 値を保存する骨格の属性名と、元の形を控える顔の属性名
SAVE_KEY = "du_mouth"
FULL_KEY = "du_mouth_full"


# {
#   "責務": {"config": "口の設定を読む"}, "処理": ["mouth.json を読む"],
#   "引数": {}, "戻り値": {"cfg": "設定の辞書"}
# }
def config():
    with open(os.path.join(HERE, "mouth.json"), encoding="utf-8") as f:
        return json.load(f)


# {
#   "責務": {"get": "今の口の大きさを返す"},
#   "処理": ["骨格に保存した値を、設定の初期値に重ねる"],
#   "引数": {"arm": "アーマチュア"},
#   "戻り値": {"size": "{横幅, 縦幅}"}
# }
def get(arm):
    return {**config()["初期値"], **json.loads(arm.get(SAVE_KEY, "{}"))}


# {
#   "責務": {"refresh": "口の大きさを顔に反映する"},
#   "処理": ["値を保存する", "口の材質を持つ顔を探して縮める", "体型の調整を使っていれば形を作り直す"],
#   "引数": {"arm": "アーマチュア", "changes": "変える値 (横幅, 縦幅)。省略すれば今の値"},
#   "戻り値": {"count": "反映した顔の数"}
# }
def refresh(arm, **changes):
    cfg = config()
    size = {**get(arm), **changes}
    # 画面で変えた時だけ保存する。保存が無ければ、いつも設定の初期値を使う
    if changes:
        arm[SAVE_KEY] = json.dumps(size, ensure_ascii=False)
    word = cfg["口の材質名に含む文字"]
    # 隠している頭の顔にも反映して、切り替えても同じ大きさになるようにする
    faces = [o for o in bpy.data.objects
             if o.type == "MESH" and any(m and word in m.name for m in o.data.materials)]
    for face in faces:
        _scale_face(face, cfg, size["横幅"], size["縦幅"])
    if faces and arm.get("vrb"):
        vr_body.apply(arm)
    return len(faces)


# {
#   "責務": {"_scale_face": "1つの顔の口の周りを縮める"},
#   "処理": ["元の形を控える", "口の中心と効く強さを基準の形から求める", "全表情キーを中心へ向けて縮める"],
#   "引数": {"face": "顔のオブジェクト", "cfg": "設定", "width": "横の倍率", "height": "縦の倍率"},
#   "戻り値": []
# }
def _scale_face(face, cfg, width, height):
    me = face.data
    # 元の形は最初の1回だけ控える。次からはここから計算するので、縮め方が重ならない
    if not face.get(FULL_KEY):
        face[FULL_KEY] = me.copy()
    full = face[FULL_KEY]
    n = len(me.vertices)
    # 頭が作り直されて頂点の数が変わった時は、控え直す
    if len(full.vertices) != n:
        face[FULL_KEY] = full = me.copy()

    # {
    #   "責務": {"read": "控えから頂点の位置を読む"},
    #   "処理": ["体型調整の控えがあればそれを、無ければ表情キーか頂点を読む"],
    #   "引数": {"attr": "控えの属性名", "points": "表情キーか頂点の並び"},
    #   "戻り値": {"co": "(頂点数, 3) の配列"}
    # }
    def read(attr, points):
        saved = full.attributes.get(attr)
        co = np.empty(n * 3, dtype=np.float32)
        if saved:
            saved.data.foreach_get("vector", co)
        else:
            points.foreach_get("co", co)
        return co.reshape(-1, 3)

    keys = full.shape_keys.key_blocks if full.shape_keys else []
    base = read("vrb_base", keys[0].data if keys else full.vertices)
    word = cfg["口の材質名に含む文字"]
    mouth = sorted({v for p in full.polygons if word in full.materials[p.material_index].name for v in p.vertices})
    cx, cz = float(np.median(base[mouth, 0])), float(np.median(base[mouth, 2]))
    # 後頭部まで動かないように、口の前面を基準に奥行きでも絞る
    middle = (np.abs(base[:, 0]) < 0.01) & (np.abs(base[:, 2] - cz) < 0.006)
    front = float(base[middle, 1].max()) if middle.any() else float(base[mouth, 1].max())
    rx, rz = cfg["口の周りの半径"]["横"], cfg["口の周りの半径"]["縦"]
    r2 = ((base[:, 0] - cx) / rx) ** 2 + ((base[:, 2] - cz) / rz) ** 2
    depth = cfg["奥行き"]
    near = np.exp(-r2 * r2) * np.clip((base[:, 1] - front + depth["前面から"]) / depth["なじませる幅"], 0.0, 1.0)

    # {
    #   "責務": {"squeeze": "位置を口の中心へ向けて縮める"},
    #   "処理": ["横と縦をそれぞれの倍率で、効く強さに応じて動かす"],
    #   "引数": {"co": "(頂点数, 3) の配列"},
    #   "戻り値": {"out": "1列の配列"}
    # }
    def squeeze(co):
        out = co.copy()
        out[:, 0] += (co[:, 0] - cx) * (width - 1.0) * near
        out[:, 2] += (co[:, 2] - cz) * (height - 1.0) * near
        return out.ravel()

    # 表情キーがあればキーごと、無ければ頂点だけを書き換える
    names = [("vrb_base", me.vertices, keys[0].data if keys else full.vertices)]
    if keys:
        now = me.shape_keys.key_blocks
        names += [("vrb_key%d" % i, now[k.name].data, k.data) for i, k in enumerate(keys) if k.name in now]
    for attr, target, source in names:
        co = squeeze(read(attr, source))
        target.foreach_set("co", co)
        # 体型調整はこの控えから作り直すので、控えにも同じ形を入れる
        if me.attributes.get(attr):
            me.attributes[attr].data.foreach_set("vector", co)
    me.update()
