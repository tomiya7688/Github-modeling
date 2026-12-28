# 幅の広い大きな束でまとまった面に見せる髪の部品 (school_long・longdress で使う)。
# chara_flow_hair の曲線と波を使い、房の幅を保ったまま先だけ細くする。
"""座標は hair_style と同じ (x, 前, 上)。+x は正面画像の左側。style["extra"] から呼ぶ。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair", "legacy", "tests")) if p not in _sys.path]
from mathutils import Vector

import chara_flow_hair as F
import hair_style as HS


# {
#   "責務": {"clump": "幅を保って先だけ細くなる大きな束を1枚足す"},
#   "処理": ["通る点を等間隔に取り直して波と巻きを付ける", "幅に合った厚みで房を追加する"],
#   "引数": {"B": "髪の組み立て役", "locks": "B.A か B.B", "name": "名前", "ctrl": "通る点", "w": "幅", "out": "表の向きを返す関数", "wave": "(大きさ, 回数, 位相)", "coil": "(半径, 回数, 始まり, 向き) か None", "tip": "先細りの指数 (大きいほど先だけ細い)"},
#   "戻り値": {"points": "房の芯の点"}
# }
def clump(B, locks, name, ctrl, w, out, wave=(0.0, 1.0, 0.0), coil=None, tip=3.2):
    pts = F.shape(B, F.resample(B, ctrl, 36), wave, coil)
    thick = max(0.004, min(0.011, w * 0.14))
    locks.add(name, pts, w, thick, out, HS.prof(0.42, 0.34, tip), 3, cup=0.20)
    return pts


# {
#   "責務": {"back_clump": "背中の大きな束を1枚足す"},
#   "処理": ["服の外を通る背中の道筋を作る", "毛先を横へ流す", "束を足し、指定があれば遊び毛を1本添える"],
#   "引数": {"B": "髪の組み立て役", "name": "名前 (back で始めると服の外へ押し出される)", "st": "{u, end, w, spread, depth, wave, coil, drift, tip, wisp} の設定"},
#   "戻り値": []
# }
def back_clump(B, name, st):
    ctrl = F.back_path(B, st["u"], st["end"], st["spread"], st["depth"])
    for k, p in enumerate(ctrl):
        f = max(0.0, k / (len(ctrl) - 1) - 0.4) / 0.6
        p.x += st.get("drift", 0.0) * f ** 2
    pts = clump(B, B.B, name, ctrl, st["w"], F.outward(B, 0.12, st["u"] * 3), st["wave"], st.get("coil"),
                st.get("tip", 3.2))
    if st.get("wisp"):
        F.wisps(B, B.B, name, pts, st["w"] * 0.6, 1, st["wisp"])


# {
#   "責務": {"back_clumps": "背中の大きな束を並べる"},
#   "処理": ["定義の順に1枚ずつ足す"],
#   "引数": {"B": "髪の組み立て役", "items": "back_clump の設定の一覧"},
#   "戻り値": []
# }
def back_clumps(B, items):
    for i, st in enumerate(items):
        back_clump(B, "back_clump%02d" % i, st)


# {
#   "責務": {"side_out": "顔の横の束の表の向きを返す関数を作る"},
#   "処理": ["指定の向きを左右に合わせて返す関数を作る"],
#   "引数": {"face": "(横, 前, 上) の向き", "s": "左右の符号"},
#   "戻り値": {"out": "(p, t) を受けて向きを返す関数"}
# }
def side_out(face, s):
    direction = Vector((s * face[0], face[1], face[2])).normalized()

    # {
    #   "責務": {"out": "房の表の向きを返す"},
    #   "処理": ["固定の向きを返す"],
    #   "引数": {"p": "点 (未使用)", "t": "根元からの割合 (未使用)"},
    #   "戻り値": {"direction": "向き"}
    # }
    def out(p, t):
        return direction

    return out


# {
#   "責務": {"side_clump": "顔の横の大きな束を片側に1枚足す"},
#   "処理": ["clear の点は体の手前に出す", "束を足す"],
#   "引数": {"B": "髪の組み立て役", "st": "{name, w, pts, face, wave, coil, tip} の設定", "s": "左右の符号"},
#   "戻り値": []
# }
def side_clump(B, st, s):
    ctrl = [B.clear_front(s * p[1], p[2], p[3], 0.022) if p[0] == "clear" else B.P(s * p[0], p[1], p[2])
            for p in st["pts"]]
    amp, cycles, phase = st.get("wave", (0.0, 1.0, 0.0))
    coil = st.get("coil")
    coil = coil and coil[:3] + (s,)
    name = "%s_%s" % (st["name"], "r" if s > 0 else "l")
    clump(B, B.A, name, ctrl, st["w"], side_out(st.get("face", (0.35, 1.0, 0.1)), s),
          (amp, cycles, phase + (s < 0) * 1.1), coil, st.get("tip", 3.0))


# {
#   "責務": {"side_clumps": "顔の横の大きな束を左右に作る"},
#   "処理": ["定義ごとに左右へ写して足す (side があれば片側だけ)"],
#   "引数": {"B": "髪の組み立て役", "items": "side_clump の設定の一覧"},
#   "戻り値": []
# }
def side_clumps(B, items):
    for st in items:
        for s in (1, -1):
            if st.get("side", s) == s:
                side_clump(B, st, s)
