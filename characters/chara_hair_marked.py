# ===== このファイルの地図 =====
# 結び目へ引き寄せる髪や、まとまった束ね髪などの部品。
#   install            : 組み立ての後に style["extra"] を実行できるようにする
#   twin_tails         : gather (引き寄せ) -> clump_tail (毛束) -> part_cover (分け目)
#   loose_back         : 下ろした後ろ髪
#   unit / tie_spot    : 向きと飾り位置の計算

# 指摘を受けた子 (witch・school_long・ribbon・longdress・mint) の髪の共通部品。
# chara_hairkit の髪型に、流れのある房 (chara_flow_hair) と左右の結び髪を足す。
# ===== 読み込み =====
"""座標は hair_style と同じ (x, 前, 上)。+x は正面画像の左側。chara_<名前>.py は install() を呼び、style["extra"] に部品を並べる。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math
import random

from mathutils import Vector

import chara_flow_hair as F
import hair_style as HS


# ===== 組み立ての拡張 =====
# {
#   "責務": {"install": "髪型の定義の extra を組み立ての最後に実行できるようにする"},
#   "処理": ["Builder.build を包み、style の extra の部品を順に呼ぶ"],
#   "引数": {},
#   "戻り値": [],
#   "副作用": {"hair_style.Builder.build": "このプロセス内で差し替える"}
# }
def install():
    original = HS.Builder.build

    # {
    #   "責務": {"build": "元の組み立ての後に extra の部品を足す"},
    #   "処理": ["元の build を呼ぶ", "extra を順に呼ぶ"],
    #   "引数": {"self": "Builder"},
    #   "戻り値": {"locks": "元の build の戻り値"}
    # }
    def build(self):
        result = original(self)
        for part in self.style.get("extra", ()):
            part(self)
        return result

    HS.Builder.build = build

# ===== 向きの計算 =====

# {
#   "責務": {"unit": "方位角と仰角を単位ベクトルにする"},
#   "処理": ["角度から成分を計算する"],
#   "引数": {"az": "方位角 (度)。0 が前", "el": "仰角 (度)。90 が頭頂"},
#   "戻り値": {"direction": "単位ベクトル"}
# }
def unit(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))

# ===== 結び目へ引き寄せる房 =====

# {
#   "責務": {"gather": "片側の生え際と分け目から結び目へ引き寄せる房を作る"},
#   "処理": ["生え際と分け目の点を並べる", "頭の丸みをたどって結び目まで房を通す"],
#   "引数": {"B": "髪の組み立て役", "tie": "右側の結び目の (方位角, 仰角)", "s": "左右の符号"},
#   "戻り値": []
# }
def gather(B, tie, s):
    # 生え際 (前 → 後ろ) と頭頂の分け目
    starts = [(az, 36 if az < 50 else 16 if az < 100 else -24) for az in range(12, 193, 12)]
    starts += [(2, 62), (4, 84), (178, 66), (180, 40), (180, 10)]
    # 目標は結び目の向き
    target = unit(s * tie[0], tie[1])
    for i, (az, el) in enumerate(starts):
        # 生え際の向きから結び目の向きへ球面上で6点を取る
        first = unit(s * az, el)
        pts = []
        for k in range(6):
            d = first.slerp(target, k / 5)
            # 房どうしが重ならないように、浮かせ量を3段階に変える
            pad = 0.003 + 0.0028 * (i % 3) + (0.004 if 0 < k < 5 else 0.0)
            pts.append(B.on_dome(math.degrees(math.atan2(d.x, d.y)), math.degrees(math.asin(d.z)), pad))
        name = "gather%s%02d" % ("r" if s > 0 else "l", i)
        B.A.add(name, pts, 0.040, 0.007, B.radial, HS.prof(0.35, 0.45, 2.4), 8, cup=0.25)

# ===== 分け目 =====

# {
#   "責務": {"part_cover": "分け目の下に敷く房で地肌の見えを塞ぐ"},
#   "処理": ["中心線に低い房を通す", "分け目の左右で、額の上から後頭部まで低い房を通す"],
#   "引数": {"B": "髪の組み立て役"},
#   "戻り値": []
# }
def part_cover(B):
    # 中心線: 額の上から頭頂を越えて後頭部の下まで 1 本で塞ぐ
    way = [(0, 40), (0, 64), (0, 86), (180, 70), (180, 44), (180, 8), (180, -16)]
    pts = [B.on_dome(az, el, 0.0035) for az, el in way]
    B.A.add("part_mid", pts, 0.056, 0.005, B.radial, HS.prof(0.45, 0.5, 2.8), 8, cup=0.2)
    # 中心線の左右にも2本ずつ敷く
    for s, sk in ((1, "r"), (-1, "l")):
        for i, x in enumerate((8, 24)):
            way = [(x, 34), (x, 58), (x * 1.6, 82), (180 - x * 1.6, 72), (180 - x, 44), (180 - x, 10)]
            pts = [B.on_dome(s * az, el, 0.004 + 0.001 * i) for az, el in way]
            B.A.add("part%d_%s" % (i, sk), pts, 0.044, 0.005, B.radial, HS.prof(0.5, 0.45, 2.6), 8, cup=0.2)

# ===== まとまった束ね髪 =====

# {
#   "責務": {"clump_tail": "太めの房がまとまった束ね髪を1つ作る"},
#   "処理": ["芯の曲線を作る", "房を角度と長さを散らして回す", "数本にだけ細い毛を添える"],
#   "引数": {"B": "髪の組み立て役", "spec": "chara_flow_hair.tail と同じ定義", "s": "左右の符号", "name": "名前"},
#   "戻り値": []
# }
def clump_tail(B, spec, s, name):
    rnd = random.Random(21 if s > 0 else 37)
    spine = F.resample(B, [B.P(s * x, y, z) for x, y, z in spec["spine"]], 30)
    # 束の芯を作る
    for i in range(spec["n"]):
        g = i % 3
        # 先頭の3本は芯 (中の隙間を埋める)
        # 中心寄りの房と外側の房で、長さと巻きを変えて配る
        rad = 0.2 if i < 3 else rnd.uniform(0.55, 1.0)
        length = [1.0, 0.92, 0.83][g] + rnd.uniform(-0.04, 0.0)
        ctrl = F.tail_lock_path(spine, spec, 2 * math.pi * i / spec["n"] + rnd.uniform(-0.2, 0.2), rad,
                                length)
        coil = (spec["coil"] * rnd.uniform(0.7, 1.3), rnd.uniform(0.8, 1.3), 0.74, s if g else -s)
        wave = (spec["amp"] * rnd.uniform(0.7, 1.2), rnd.uniform(1.3, 1.7), g * 0.9 + rnd.uniform(-0.3, 0.3))
        w = spec["w"] * rnd.uniform(0.8, 1.15) * (1.3 if i < 3 else 1.0)
        pts = F.ribbon_lock(B, B.B, "%s%02d" % (name, i), ctrl, w, wave, coil, (0.25, 0.42, 1.8))
        # 4本に1本は後れ毛を足す
        if i % 4 == 3:
            F.wisps(B, B.B, "%s%02d" % (name, i), pts, w, 1, 0.025)

# ===== 左右の束 =====

# {
#   "責務": {"twin_tails": "左右の結び目と毛束を作る"},
#   "処理": ["必要なら生え際を引き寄せる", "結び目から毛束を作る", "引き寄せた時は分け目を塞ぐ"],
#   "引数": {"B": "髪の組み立て役", "spec": "{spine, radius, n, w, coil, amp, twist, tie, pull} の定義 (右側)"},
#   "戻り値": []
# }
def twin_tails(B, spec):
    for s, sk in ((1, "r"), (-1, "l")):
        # pull が指定されていれば、頭の髪を結び目へ引き寄せ、分け目も敷く
        if spec.get("pull", True):
            gather(B, spec["tie"], s)
        clump_tail(B, spec, s, "tail" + sk)
    if spec.get("pull", True):
        part_cover(B)

# ===== 下ろした後ろ髪 =====

# {
#   "責務": {"loose_back": "背中へ自然に下りる髪を層に分けて作る"},
#   "処理": ["層ごとに房を並べる"],
#   "引数": {"B": "髪の組み立て役", "layers": "chara_flow_hair.back_layer の定義の一覧"},
#   "戻り値": []
# }
def loose_back(B, layers):
    for i, spec in enumerate(layers):
        F.back_layer(B, "back%d_" % i, spec, 41 + i)

# ===== 飾りの位置 =====

# {
#   "責務": {"tie_spot": "結び目の飾りを置く位置と向きを返す"},
#   "処理": ["頭の外形の少し外の点と外向きを求める"],
#   "引数": {"B": "髪の組み立て役", "tie": "右側の結び目の (方位角, 仰角)", "s": "左右の符号", "pad": "浮き"},
#   "戻り値": {"p": "位置", "n": "向き"}
# }
def tie_spot(B, tie, s, pad=0.032):
    p = B.on_dome(s * tie[0], tie[1], pad)
    return p, Vector((s * 0.55, 0.75, 0.3)).normalized()
