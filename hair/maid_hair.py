# ===== このファイルの地図 =====
# メイドの髪型の定義と、生成・切り替え。房を作る仕組みは hair_style.py。
# 流れ (メイドを作るとき): build -> meshes, graft_head_hair, bind_head_hair, attach
#                          finish -> settle, split_head_hair, place_pins
# 流れ (切り替え)        : set_style -> make (meshes, attach, settle, add_pony_ribbon) -> place_pins
# 定義: palette / CROWN, BANGS, FRAME, SIDES, BACK / tail_locks, pony_locks
#       twintail_definition, long_definition, bob_definition, ponytail_definition -> definition, style_of

# メイドの髪型 (ツインテール・ロング・ボブ・ポニーテール) の定義と、生成・色替え・切り替えのコード。
# 房を作る仕組みは hair_style.py を使う。
"""メイドの髪型の定義と、髪型の生成・切り替え。
作る仕組みは hair_style.py、考え方と GUI 向けの関数は docs/hair_guide.md。

- vr_maid.py は build() (服の前) と finish() (ポーズの後) を呼ぶ。V は vr_maid モジュール。
- GUI などは set_style(V, arm, key, ...) / make(V, arm, key, ...) を呼ぶ。髪型はコレクション "hair_<key>" に入る。
座標は頭の骨からの相対 (x, 前, 上)。+x は正面画像の左側。
房は 1 本ずつ別の島で、頂点グループ lock_<名前> を持つ (揺れ骨はここに付ける)。
"""
# 分けたフォルダのモジュールを読めるようにする
# ===== 読み込みと選択肢 =====
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import bpy, bmesh, colorsys, math, os, random, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hair_style
from hair_style import HEAD_BONE

# 髪型と色の名前、調整値の下限と上限
STYLES = {"twintail": "ツインテール", "long": "ロングストレート", "bob": "ボブ", "ponytail": "ポニーテール"}
DEFAULT_STYLE = "twintail"
# 色の名前 → 基準色 (sRGB)。color には名前か (r, g, b) を渡す。None は今のメイドの藤色
COLORS = {"lilac": None, "pink": (248, 190, 214), "blonde": (246, 220, 160), "brown": (150, 108, 92),
          "black": (84, 76, 100), "silver": (222, 222, 232), "blue": (168, 200, 246)}
LIMITS = {"length": (0.5, 1.3), "volume": (0.7, 1.4), "spread": (0.6, 1.4), "bang_length": (0.7, 1.15)}

# ===== 配色 =====
PALETTE = {
    # 根元 → 桃寄りの薄紫 → 毛先は青紫
    "stops": [0.0, 0.16, 0.42, 0.72, 1.0],
    "grad": [(224, 188, 244), (238, 202, 248), (232, 200, 250), (212, 198, 252), (192, 204, 252)],
    "dark": (182, 142, 224), "light": (253, 240, 255), "ring": (255, 242, 255),
    "shadow": (0.80, 0.66, 0.88), "shadow_back": (0.77, 0.64, 0.88),
}


# {
#   "責務": {"palette": "基準色に合わせて明暗の関係を保った髪の配色を作る"},
#   "処理": ["色名を RGB にする", "基準の藤色との差で各色を移す", "影の色を作る"],
#   "引数": {"color": "色の名前、(r, g, b)、None"},
#   "戻り値": {"palette": "配色の辞書"}
# }
def palette(color):
    """基準色に合わせて、明暗の関係を保ったまま色を移す。"""
    color = COLORS.get(color, color) if isinstance(color, str) else color
    if color is None:
        return PALETTE
    # 元の藤色と指定色の HSV の差と比を求める
    base = colorsys.rgb_to_hsv(*[c / 255 for c in (232, 200, 250)])
    target = colorsys.rgb_to_hsv(*[c / 255 for c in color])

    # {
    #   "責務": {"move": "配色の1色を基準色の側へ移す"},
    #   "処理": ["HSV で色相をずらし彩度と明度を比で掛ける"],
    #   "引数": {"c": "元の色"},
    #   "戻り値": {"rgb": "移した色"}
    # }
    def move(c):
        h, s, v = colorsys.rgb_to_hsv(*[x / 255 for x in c])
        h = (target[0] + h - base[0]) % 1.0
        s = min(1.0, s * target[1] / base[1])
        v = min(1.0, v * target[2] / base[2])
        return tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h, s, v))

    # 影の色は指定色から計算する
    top = max(color)
    shadow = tuple(0.56 + 0.30 * c / top for c in color)
    return {"stops": PALETTE["stops"], "grad": [move(c) for c in PALETTE["grad"]],
            "dark": move(PALETTE["dark"]),
            "light": move(PALETTE["light"]), "ring": move(PALETTE["ring"]), "shadow": shadow,
            "shadow_back": tuple(c * 0.97 for c in shadow)}


# ---------------------------------------------------------------- 髪型の定義
# 地肌の流れ: つむじから放射する束 (az: 0 = 前, 180 = 後ろ, 毛先の高さ)。横は耳の上で止める
# ===== つむじ・前髪・横の房の定義 =====
CROWN = {"radial": [(az, -32 if abs(az - 180) < 70 else -12 if abs(az - 180) < 100 else 8)
                    for az in range(48, 313, 15)],
         "twist": 7, "w": 0.047, "top": (-36, -13, 11, 35)}

# 前髪: (名前, 根元 x, [(x, z) ...], 幅, 浮き)。中央は交差させ、目の上は隙間を空ける
BANGS = [
        # 中央: 眉間へ落ちる束と、それを斜めに横切る束
        ("b_mid", 0.022, [(0.012, 0.165), (0.004, 0.122), (-0.004, 0.084), (-0.009, 0.050)], 0.022, 0.0075),
        ("b_cross", -0.020, [(-0.014, 0.168), (-0.004, 0.130), (0.009, 0.102), (0.019, 0.078)], 0.020,
         0.0100),
        ("b_mid2", -0.004, [(-0.012, 0.160), (-0.018, 0.122), (-0.017, 0.094), (-0.011, 0.074)], 0.016,
         0.0045),
        # +x 側: 外へ流れる束
        ("b_r1", 0.012, [(0.026, 0.166), (0.034, 0.128), (0.033, 0.104), (0.023, 0.083)], 0.028, 0.0050),
        ("b_r2", 0.028, [(0.047, 0.164), (0.058, 0.128), (0.058, 0.106), (0.049, 0.087)], 0.026, 0.0035),
        ("b_rw", 0.018, [(0.030, 0.155), (0.038, 0.118), (0.045, 0.098), (0.040, 0.083)], 0.006, 0.0095),
        ("b_r3", 0.044, [(0.068, 0.152), (0.079, 0.114), (0.080, 0.082), (0.070, 0.048)], 0.024, 0.0060),
        # 下に敷く束 (すき間を少しだけ埋める)
        ("b_u1", 0.022, [(0.024, 0.165), (0.027, 0.130), (0.024, 0.106), (0.012, 0.086)], 0.022, 0.0015),
        ("b_u2", -0.026, [(-0.026, 0.165), (-0.030, 0.130), (-0.026, 0.108), (-0.015, 0.090)], 0.022, 0.0015),
        ("b_u3", 0.040, [(0.055, 0.155), (0.069, 0.118), (0.068, 0.095), (0.060, 0.080)], 0.022, 0.0012),
        ("b_u4", -0.044, [(-0.058, 0.155), (-0.070, 0.116), (-0.070, 0.095), (-0.063, 0.078)], 0.022, 0.0012),
        # -x 側
        ("b_l1", -0.016, [(-0.030, 0.166), (-0.038, 0.128), (-0.037, 0.103), (-0.027, 0.084)], 0.029, 0.0050),
        ("b_l2", -0.034, [(-0.050, 0.163), (-0.061, 0.127), (-0.060, 0.102), (-0.053, 0.086)], 0.025, 0.0035),
        ("b_lw", -0.010, [(-0.026, 0.152), (-0.041, 0.116), (-0.048, 0.098), (-0.058, 0.078)], 0.006, 0.0095),
        ("b_l3", -0.048, [(-0.070, 0.150), (-0.080, 0.110), (-0.079, 0.078), (-0.069, 0.050)], 0.024, 0.0060),
]

# もみあげと横 (右側を書いて左右に写す)。("clear", x, y, z) は胸より手前へ
# ===== 顔まわり =====
FRAME = [
    {"name": "frame", "w": 0.028, "th": 0.009, "face": "head", "prof": (0.55, 0.4, 1.7),
     "pts": [(0.040, 0.066, 0.200), (0.083, 0.078, 0.140), (0.101, 0.066, 0.065), (0.101, 0.062, -0.002),
             (0.091, 0.068, -0.052), (0.068, 0.078, -0.082)]},
    {"name": "frame2", "w": 0.034, "th": 0.009, "face": "head", "prof": (0.55, 0.45, 1.5),
     "pts": [(0.060, 0.050, 0.195), (0.100, 0.052, 0.125), (0.110, 0.055, 0.045), (0.108, 0.056, -0.040),
             (0.122, 0.058, -0.100), (0.118, 0.062, -0.140)]},
]
SIDES = [
    {"name": "side", "w": 0.024, "th": 0.008, "prof": (0.6, 0.35, 1.3),
     "pts": [(0.075, 0.035, 0.175), (0.109, 0.040, 0.070), (0.112, 0.048, -0.020),
             ("clear", 0.106, 0.050, -0.095),
             ("clear", 0.130, 0.050, -0.170), ("clear", 0.122, 0.050, -0.240),
             ("clear", 0.140, 0.045, -0.290)]},
    {"name": "sidew", "w": 0.007, "th": 0.0035, "gap": 0.008, "prof": (0.6, 0.3, 1.5),
     "pts": [(0.085, 0.030, 0.150), (0.116, 0.035, 0.040), (0.106, 0.045, -0.060),
             ("clear", 0.140, 0.040, -0.125),
             ("clear", 0.160, 0.035, -0.200), ("clear", 0.150, 0.030, -0.265)]},
]

# ツインテールの毛先の大束 3 つ: (カール角。+ で外へ)
# ===== ツインテールの房 =====
TAIL_CURL = (70.0, -50.0, 80.0)
TAIL_GATHER = True
FLY = (2, 1.0, 1.15)         # 遊び毛の本数と、束からの離れ (最小, 最大)


# {
#   "責務": {"tail_locks": "ツインテール片側の房の一覧を作る"},
#   "処理": ["3つの大束の房を作る", "芯を足す", "細い遊び毛を足す"],
#   "引数": {"s": "左右の符号", "sk": "左右を表す文字"},
#   "戻り値": {"out": "房の設定の一覧"}
# }
def tail_locks(s, sk):
    """ツインテールの房: 3 つの大束 (波と毛先をそろえる) + 芯 + 少しの遊び毛。"""
    rnd = random.Random(21 if s > 0 else 37)
    out = []
    # 3組に分けて、長さ・波の位相・外はねを変える
    for i in range(12):                                     # 主な房
        g = i % 3
        ang = 2 * math.pi * i / 12 + rnd.uniform(-0.2, 0.2)
        rad = rnd.uniform(0.55, 1.05)
        length = [0.99, 0.90, 0.81][g] + rnd.uniform(-0.04, 0.02)
        ph = g * 0.75 + rnd.uniform(-0.25, 0.25) + (0.5 if s > 0 else 1.1)
        w = rnd.uniform(0.048, 0.072)
        flare = [0.07, -0.035, 0.045][g] + rnd.uniform(-0.015, 0.015)
        lk = {"name": "tail_%s%02d" % (sk, i), "ang": ang, "rad": rad, "len": length, "ph": ph,
              "amp": 0.036 + 0.004 * g, "w": w, "flare": flare, "curl": TAIL_CURL[g]}
        # 大束ごとに毛先が寄る先を決める
        if TAIL_GATHER:
            lk["to"] = (2 * math.pi * g / 3 + 0.3, 0.75)
        out.append(lk)
    # 内側の隙間を埋める太い芯
    for i in range(3):                                      # 芯
        out.append({"name": "core_%s%d" % (sk, i), "ang": 2.1 * i, "rad": 0.2, "len": 0.84 - 0.07 * i,
                    "ph": 0.5 * i, "amp": 0.020, "w": 0.062, "flare": 0.02})
    # 少し離れて流れる細い房
    for i in range(FLY[0]):                                 # 細い遊び毛 (根元と先は束につながる)
        ang = rnd.uniform(0, 6.3)
        out.append({"name": "fly_%s%d" % (sk, i), "ang": ang, "rad": rnd.uniform(FLY[1], FLY[2]),
                    "len": rnd.uniform(0.72, 1.0), "ph": rnd.uniform(0, 2.4), "amp": 0.042,
                    "w": rnd.uniform(0.007, 0.011), "flare": rnd.uniform(-0.05, 0.09)})
    return out


# ===== ポニーテールの房 =====
# {
#   "責務": {"pony_locks": "ポニーテールの房の一覧を作る"},
#   "処理": ["3つの大束に分けて18本作る"],
#   "引数": {"s": "左右の符号 (未使用)", "sk": "左右の文字 (未使用)"},
#   "戻り値": {"out": "房の設定の一覧"}
# }
def pony_locks(s, sk):
    rnd = random.Random(31)
    out = []
    for i in range(18):
        g = i % 3
        out.append({"name": "pony_%02d" % i, "ang": 2 * math.pi * i / 18 + rnd.uniform(-0.15, 0.15),
                    "rad": rnd.uniform(0.45, 1.0), "len": [1.0, 0.93, 0.86][g] + rnd.uniform(-0.03, 0.0),
                    "ph": g * 0.7 + rnd.uniform(-0.15, 0.15), "amp": 0.016, "w": rnd.uniform(0.046, 0.064),
                    "flare": [0.03, -0.02, 0.01][g], "to": (2 * math.pi * g / 3 + 0.3, 0.6)})
    return out


# ===== 後ろ髪と髪型の定義 =====
BACK = {"name": "back", "seed": 13, "n": 15, "half": 0.092, "end": -0.56, "spread": 0.95, "amp": 0.027,
        "flick": 0.6, "w": (0.050, 0.068), "thin": 0.55,
        "curl": (-25, -15, 12, 15, 25), "curl_from": 0.82, "prof": (0.5, 0.45, 2.1)}


# ===== ツインテール =====
# {
#   "責務": {"twintail_definition": "ツインテールの区分定義を作る"},
#   "処理": ["地肌・前髪・横髪・背中・左右の束を指定する"],
#   "引数": {},
#   "戻り値": {"definition": "区分名 → 定義の辞書"}
# }
def twintail_definition():
    return {"crown": CROWN, "bangs": BANGS, "strands": FRAME + SIDES, "sheets": [BACK], "bundles": [
        # 結び目で絞り、下で広がり、先でまとまる
        {"spine": [(0.116, -0.008, 0.176), (0.180, -0.032, 0.155), (0.222, -0.050, 0.050),
                   (0.205, -0.055, -0.090), (0.250, -0.068, -0.230), (0.312, -0.078, -0.360),
                   (0.292, -0.085, -0.480), (0.335, -0.075, -0.590)],
         "radius": [(0, 0.006), (0.1, 0.030), (0.35, 0.052), (0.6, 0.064), (0.82, 0.050), (1.0, 0.042)],
         "locks": tail_locks, "points": 22, "gather": 0.8, "curl_from": 0.80, "tip": 2.1}]}


# ===== ロング・ボブ・ポニーテール =====
# {
#   "責務": {"long_definition": "ロングストレートの区分定義を作る"},
#   "処理": ["背中の幕を長く直線的にする"],
#   "引数": {},
#   "戻り値": {"definition": "区分名 → 定義の辞書"}
# }
def long_definition():
    return {"crown": CROWN, "bangs": BANGS, "strands": FRAME + SIDES, "sheets": [
        dict(BACK, n=19, half=0.108, end=-0.60, spread=0.75, amp=0.004, flick=0.15, ripple=0.2, ragged=0.5,
             w=(0.052, 0.064), thin=0.75)]}


# {
#   "責務": {"bob_definition": "ボブの区分定義を作る"},
#   "処理": ["短い幕を指定する"],
#   "引数": {},
#   "戻り値": {"definition": "区分名 → 定義の辞書"}
# }
def bob_definition():
    return {"crown": CROWN, "bangs": BANGS, "strands": FRAME[:1],
            "curtain": {"az": list(range(62, 299, 13)), "end": -0.058, "w": 0.050}}


# {
#   "責務": {"ponytail_definition": "ポニーテールの区分定義を作る"},
#   "処理": ["引き上げる流れと後ろの束を指定する"],
#   "引数": {},
#   "戻り値": {"definition": "区分名 → 定義の辞書"}
# }
def ponytail_definition():
    return {"bangs": BANGS, "strands": FRAME,
            "pull": {"tie": 48, "w": 0.048,
                     "from": [(az, 36 if az < 50 or az > 310 else 14 if az < 100 or az > 260 else -24)
                              for az in range(0, 360, 14)]},
            "bundles": [{"mirror": False, "points": 15, "cycles": 1.2, "front": 0.1, "side": 0.0,
                         "spine": [(0.0, -0.092, 0.180), (0.0, -0.175, 0.200), (0.004, -0.220, 0.110),
                                   (0.020, -0.200, -0.030), (0.030, -0.215, -0.170), (0.050, -0.250, -0.300),
                                   (0.085, -0.265, -0.400)],
                         "radius": [(0, 0.010), (0.1, 0.048), (0.35, 0.078), (0.65, 0.070), (1.0, 0.036)],
                         "locks": pony_locks}]}


# ===== 定義の取り出し =====
# {
#   "責務": {"definition": "髪型 key の区分ごとの定義を返す"},
#   "処理": ["key に対応する関数を呼ぶ"],
#   "引数": {"key": "髪型の名前"},
#   "戻り値": {"definition": "区分名 → 定義の辞書"}
# }
def definition(key):
    """髪型 key の区分ごとの定義。"""
    builders = {"twintail": twintail_definition, "long": long_definition, "bob": bob_definition,
                "ponytail": ponytail_definition}
    return builders[key]()


# {
#   "責務": {"style_of": "髪型の定義に配色を加える"},
#   "処理": ["定義に palette を足す"],
#   "引数": {"key": "髪型の名前", "color": "色の指定"},
#   "戻り値": {"style": "Builder に渡す定義"}
# }
def style_of(key, color=None):
    return dict(definition(key), palette=palette(color))


# ===== 生成と取り付け =====
# ---------------------------------------------------------------- 生成
# {
#   "責務": {"clamp": "調整値を許容範囲に収める"},
#   "処理": ["LIMITS の範囲で切る"],
#   "引数": {"name": "調整値の名前", "v": "指定値"},
#   "戻り値": {"value": "範囲内の値"}
# }
def clamp(name, v):
    lo, hi = LIMITS[name]
    return min(max(float(v), lo), hi)


# {
#   "責務": {"meshes": "頭の髪と長い髪のオブジェクトを作る"},
#   "処理": ["Builder で房を組む", "材質を作ってメッシュにする"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト (未使用)", "face": "顔", "body": "体", "head": "頭の骨の位置", "key": "髪型の名前", "length": "長さの倍率", "volume": "ボリュームの倍率", "spread": "広がりの倍率", "bang_length": "前髪の長さの倍率", "color": "色の名前か (r, g, b)。None は藤色", "prefix": "名前の接頭辞"},
#   "戻り値": {"headhair": "頭の髪", "back_hair": "長い髪 (無い髪型は空)"}
# }
def meshes(V, arm, face, body, head, key, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None,
           prefix=""):
    """(頭の髪, 長い髪) のオブジェクトを作る (基本姿勢の座標)。長い髪が無い髪型は空のメッシュ。"""
    # 定義と倍率で房を組み立て、2つのメッシュにする
    b = hair_style.Builder(V, head, face, body, style_of(key, color), clamp("length", length),
                           clamp("volume", volume), clamp("spread", spread),
                           clamp("bang_length", bang_length))
    A, B = b.build()
    head_m, back_m = b.materials(prefix)
    return A.mesh(prefix + "maid_headhair", head_m), B.mesh(prefix + "back_hair", back_m)


# ===== 頭の骨への追従 =====
# {
#   "責務": {"attach": "髪を頭の骨に追従させる"},
#   "処理": ["lock_ 以外の頂点グループを外す", "頭の骨に付けてアーマチュアを足す"],
#   "引数": {"arm": "アーマチュアオブジェクト", "o": "髪のオブジェクト"},
#   "戻り値": []
# }
def attach(arm, o):
    """lock_ 以外の頂点グループを外し、頭の骨に付ける。"""
    for g in list(o.vertex_groups):
        if not g.name.startswith("lock_"):
            o.vertex_groups.remove(g)
    o.vertex_groups.new(name=HEAD_BONE).add(range(len(o.data.vertices)), 1.0, "REPLACE")
    o.parent = arm
    o.modifiers.new("arm", "ARMATURE").object = arm


# ===== 元の髪との結合 =====
# {
#   "責務": {"graft_head_hair": "元の髪の猫耳に頭の房を結合する"},
#   "処理": ["元の髪の面を消して材質を合わせる", "頭の房を join する"],
#   "引数": {"hair": "元の髪", "heads": "頭の房"},
#   "戻り値": []
# }
def graft_head_hair(hair, heads):
    """元の髪は猫耳だけ残して、頭の房を合流させる (服の飾りの位置決めが hair の材質 0 を使う)。"""
    head_m = heads.data.materials[0]
    # 元の髪から材質0の面を消し、残りの材質を新しい髪の材質にする
    bm = bmesh.new()
    bm.from_mesh(hair.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == 0], context="FACES")
    bm.to_mesh(hair.data)
    bm.free()
    hair.data.materials[0] = head_m
    if hair.data.uv_layers:
        hair.data.uv_layers[0].name = "UVMap"
    # 2つを選択して1つのオブジェクトに結合する
    for o in bpy.context.selected_objects:
        o.select_set(False)
    heads.select_set(True)
    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()


# ===== 付け直し =====
# {
#   "責務": {"bind_head_hair": "結合した頭の髪を頭の骨に付ける"},
#   "処理": ["房のグループ以外を外して頭の骨に全頂点を入れる"],
#   "引数": {"hair": "頭の髪"},
#   "戻り値": []
# }
def bind_head_hair(hair):
    # 房のグループは残し、全体を頭の骨に付ける
    for g in list(hair.vertex_groups):
        if not g.name.startswith("lock_"):
            hair.vertex_groups.remove(g)
    hair.vertex_groups.new(name=HEAD_BONE).add(range(len(hair.data.vertices)), 1.0, "REPLACE")


# ===== 最初の差し替え =====
# {
#   "責務": {"build": "元の髪を既定の髪型に差し替える"},
#   "処理": ["房を作る", "頭の房を結合して付ける", "長い髪を追従させる"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "hair": "猫耳を持つ元の髪", "face": "顔", "body": "体", "head": "頭の骨の位置"},
#   "戻り値": {"tails": "長い髪"}
# }
def build(V, arm, hair, face, body, head):
    """hair (猫耳を持つ元の髪) の髪の面を捨てて既定の髪型の頭の房を入れ、ツインテールと後ろ髪を返す。"""
    heads, tails = meshes(V, arm, face, body, head, DEFAULT_STYLE)
    graft_head_hair(hair, heads)
    bind_head_hair(hair)
    attach(arm, tails)
    return tails


# ===== ポーズ後に髪を垂らす =====
# {
#   "責務": {"settle": "ポーズ後の長い髪を垂らして輪郭線を細くする"},
#   "処理": ["頭の傾きの変化を求める", "首より下ほど傾きを打ち消す", "輪郭線を細くする"],
#   "引数": {"V": "vr_maid モジュール (未使用)", "arm": "アーマチュアオブジェクト", "objs": "髪の一覧"},
#   "戻り値": []
# }
def settle(V, arm, objs):
    """首より下の長い髪は頭の傾きを打ち消して垂らし、輪郭線を細くする。"""
    b = arm.data.bones[HEAD_BONE]
    mw = arm.matrix_world
    # D: 頭の骨の基本姿勢から今の姿勢への変換
    # 頭の傾きを求めて、首より下の点ほど打ち消す
    D = mw @ arm.pose.bones[HEAD_BONE].matrix @ b.matrix_local.inverted() @ mw.inverted()
    Di = D.inverted()
    z0 = (mw @ b.head_local).z
    for o in objs:
        for v in o.data.vertices:
            t = min(max((z0 - 0.02 - v.co.z) / 0.22, 0.0), 1.0)
            if t > 0:
                v.co = v.co.lerp(Di @ v.co, t * t * (3 - 2 * t))

    # 輪郭線を細くする
    for o in objs:
        mod = o.modifiers.get("outline")
        if mod:
            mod.thickness = 0.00065          # 髪の輪郭線は細め


# ===== 髪飾り =====
# {
#   "責務": {"remove_pins": "前の髪飾りを削除する"},
#   "処理": ["名前が pin_heart と pin_x の物を消す"],
#   "引数": {},
#   "戻り値": []
# }
def remove_pins():
    for o in list(bpy.data.objects):
        if o.name.startswith(("pin_heart", "pin_x")):
            bpy.data.objects.remove(o)


# 前からレイを飛ばして、髪の表面の前後位置を返す
# {
#   "責務": {"hair_surface_y": "指定位置の前髪の表面の奥行きを返す"},
#   "処理": ["正面から光線を当てる", "外れたら頭の少し前にする"],
#   "引数": {"bvh": "髪の判定", "head": "頭の骨の位置", "x": "左右の位置", "z": "高さ"},
#   "戻り値": {"y": "前後の位置"}
# }
def hair_surface_y(bvh, head, x, z):
    hit = bvh.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
    return hit[0].y if hit[0] else head.y + 0.09


# ===== 交差ピン =====
# {
#   "責務": {"add_cross_pin": "×の形の髪飾りを作る"},
#   "処理": ["髪の段差に沈まない直線の棒を2本作る"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "bvh": "髪の判定", "head": "頭の骨の位置", "q": "中心", "bar": "材質"},
#   "戻り値": []
# }
def add_cross_pin(V, arm, bvh, head, q, bar):
    # ×の形の2本の棒
    for i, ang in enumerate((0.5, -0.5)):
        d = Vector((math.cos(ang), 0, math.sin(ang))) * 0.023
        pts = [q + d * t for t in (-1, -0.5, 0, 0.5, 1)]
        ys = [hair_surface_y(bvh, head, pt.x, pt.z) for pt in pts]
        # 房の段差に沈まないよう、直線のまま全体を手前へ出す
        slope = (ys[-1] - ys[0]) / 4
        mid = max(y - slope * (j - 2) for j, y in enumerate(ys)) + 0.0055 + 0.002 * i
        pts = [Vector((pt.x, mid + slope * (j - 2), pt.z)) for j, pt in enumerate(pts)]
        V.tube("pin_x", pts, 0.0032, bar, seg=8, group=HEAD_BONE, arm=arm)


# ===== 髪飾りの置き直し =====
# {
#   "責務": {"place_pins": "ハートと×の髪飾りを前髪の表面に置き直す"},
#   "処理": ["古い物を消す", "材質を用意する", "ハートと×を置く"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "hair": "頭の髪"},
#   "戻り値": []
# }
def place_pins(V, arm, hair):
    """ハートと×の髪飾りを、前髪の表面に置き直す。"""
    mw = arm.matrix_world
    head = mw @ arm.data.bones[HEAD_BONE].head_local
    remove_pins()
    bvh = V.bvh_of(hair)
    V.MATS.setdefault("hotpink", V.mat("hotpink", (246, 110, 158), gloss=0.9))
    lilac, hot = V.mat("lilac", (214, 180, 246), gloss=0.9), V.MATS["hotpink"]
    bar_a = V.mat("pin", (246, 130, 184), gloss=0.9)
    bar_b = V.mat("pin_w", (255, 252, 255), shadow=(0.75, 0.66, 0.9), gloss=0.9)
    # 左右の (位置, 大きさ, 色, 傾き) ごとに置く
    for x, z, sz, m_, bar, roll in ((0.069, 0.154, 0.021, lilac, bar_a, 0.3),
                                    (-0.073, 0.136, 0.022, hot, bar_b, -0.25)):
        z += head.z
        ymax = max(hair_surface_y(bvh, head, x + dx, z + dz)
                   for dx in (-0.012, 0, 0.012) for dz in (-0.012, 0, 0.012))
        p = Vector((x, ymax + 0.008, z))
        V.heart("pin_heart", p, Vector((x * 4, 1, 0.25)), sz, m_, roll=roll, group=HEAD_BONE, arm=arm)
        add_cross_pin(V, arm, bvh, head, Vector((x * 1.04, 0, z - 0.029)), bar)


# ===== 頭の房と猫耳の分離 =====
# {
#   "責務": {"split_head_hair": "頭の房を猫耳から別オブジェクトに分ける"},
#   "処理": ["髪を複製する", "元は房を、複製は房以外を削除する"],
#   "引数": {"V": "vr_maid モジュール (未使用)", "hair": "猫耳と房が結合した髪"},
#   "戻り値": {"head": "頭の房"}
# }
def split_head_hair(V, hair):
    """join した頭の房を猫耳から分けて、切り替えられるオブジェクトにする。"""
    # 房の頂点グループの番号
    lock = {g.index for g in hair.vertex_groups if g.name.startswith("lock_")}
    # 複製して、片方からは房を、もう片方からは房以外を消す
    head = hair.copy()
    head.data = hair.data.copy()
    head.name = "maid_headhair"
    for c in hair.users_collection:
        c.objects.link(head)
    for o, drop_locks in ((hair, True), (head, False)):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        dl = bm.verts.layers.deform.verify()
        gone = [v for v in bm.verts if any(g in lock for g in v[dl].keys()) == drop_locks]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
    return head


# ===== コレクション =====
# {
#   "責務": {"collection": "髪型用のコレクションを取得または作成する"},
#   "処理": ["無ければ作ってシーンに入れる"],
#   "引数": {"key": "髪型の名前"},
#   "戻り値": {"c": "コレクション"}
# }
def collection(key):
    name = "hair_" + key
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


# {
#   "責務": {"move_to": "オブジェクトを指定のコレクションだけに所属させる"},
#   "処理": ["今の所属を外して移す"],
#   "引数": {"o": "オブジェクト", "c": "移動先"},
#   "戻り値": []
# }
def move_to(o, c):
    for old_c in list(o.users_collection):
        old_c.objects.unlink(o)
    c.objects.link(o)


# ===== ポーズ後の仕上げ =====
# {
#   "責務": {"finish": "ポーズ後の仕上げをして既定の髪型をまとめる"},
#   "処理": ["髪を垂らす", "頭の房を分ける", "コレクションへ移して髪飾りを置く"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト"},
#   "戻り値": []
# }
def finish(V, arm):
    """ポーズ後の仕上げ。既定の髪型をコレクション "hair_twintail" にまとめる。"""
    # lock_ の頂点グループを持つ物が髪
    objs = [o for o in bpy.data.objects
            if o.type == "MESH" and any(g.name.startswith("lock_") for g in o.vertex_groups)]
    settle(V, arm, objs)
    hair = next(o for o in objs if o.name != "back_hair")
    head = split_head_hair(V, hair)
    c = collection(DEFAULT_STYLE)
    for o in (head, bpy.data.objects["back_hair"]):
        move_to(o, c)
    place_pins(V, arm, head)


# ===== 髪型の作り直し =====
# ---------------------------------------------------------------- 切り替え (GUI 用)
# {
#   "責務": {"find_mesh": "指定の材質を持つメッシュを探す"},
#   "処理": ["材質名の一致する最初の物を返す"],
#   "引数": {"material_key": "材質名の一部"},
#   "戻り値": {"object": "オブジェクト"}
# }
def find_mesh(material_key):
    return next(o for o in bpy.data.objects
                if o.type == "MESH" and any(m and material_key in m.name for m in o.data.materials))


# {
#   "責務": {"remove_objects": "コレクション内の髪を削除する"},
#   "処理": ["オブジェクトと使われなくなったメッシュを消す"],
#   "引数": {"c": "コレクション"},
#   "戻り値": []
# }
def remove_objects(c):
    for o in list(c.objects):
        me = o.data
        bpy.data.objects.remove(o)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)


# ===== 結び目のリボン =====
# {
#   "責務": {"add_pony_ribbon": "ポニーテールの結び目のリボンを作る"},
#   "処理": ["蝶結びを作ってコレクションへ移す"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "head": "頭の骨の位置", "c": "髪型のコレクション"},
#   "戻り値": []
# }
def add_pony_ribbon(V, arm, head, c):
    # ポニーテールの結び目のリボン
    pink = V.MATS.setdefault("pink", V.mat("pink", (250, 134, 174)))
    before = set(bpy.data.objects)
    V.bow("pony_bow", head + Vector((0.0, -0.125, 0.190)), Vector((0, -1, 0.7)).normalized(), 0.085, pink,
          tail=1.3, group=HEAD_BONE, arm=arm)
    for o in set(bpy.data.objects) - before:
        move_to(o, c)


# ===== 髪型を作る =====
# {
#   "責務": {"make": "指定の髪型を作り直して専用コレクションに入れる"},
#   "処理": ["古い物を消す", "髪を作って付け輪郭線を足して垂らす", "ポニーテールはリボンも作る"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "key": "髪型の名前", "length": "長さの倍率", "volume": "ボリュームの倍率", "spread": "広がりの倍率", "bang_length": "前髪の長さの倍率", "color": "色の名前か (r, g, b)。None は藤色"},
#   "戻り値": {"c": "髪型のコレクション"}
# }
def make(V, arm, key=DEFAULT_STYLE, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None):
    """髪型 key を作り直してコレクション "hair_<key>" に入れ、そのコレクションを返す。表示の切り替えはしない。"""
    if key not in STYLES:
        raise KeyError(key)
    # 前に作った同じ髪型を消してから作る
    c = collection(key)
    remove_objects(c)
    head = arm.matrix_world @ arm.data.bones[HEAD_BONE].head_local
    objs = list(meshes(V, arm, find_mesh("Face_00_SKIN"), find_mesh("Body_00_SKIN"), head, key,
                       length, volume, spread, bang_length, color, prefix=key + "_"))
    # 骨に付けて輪郭線を付け、なじませてからコレクションに入れる
    for o in objs:
        attach(arm, o)
        V.add_outline(o, 0.0009)
    settle(V, arm, objs)
    for o in objs:
        move_to(o, c)
    if key == "ponytail":
        add_pony_ribbon(V, arm, head, c)
    return c


# ===== 髪型の切り替え =====
# {
#   "責務": {"set_style": "髪型を作り直して表示を切り替える"},
#   "処理": ["髪型を作る", "他を隠す", "リボンと髪飾りを合わせる"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュアオブジェクト", "key": "髪型の名前", "length": "長さの倍率", "volume": "ボリュームの倍率", "spread": "広がりの倍率", "bang_length": "前髪の長さの倍率", "color": "色の名前か (r, g, b)。None は藤色"},
#   "戻り値": {"c": "髪型のコレクション"}
# }
def set_style(V, arm, key=DEFAULT_STYLE, length=1.0, volume=1.0, spread=1.0, bang_length=1.0, color=None):
    """髪型を作り直して表示し、他の髪型を隠す。髪飾りと結び目のリボンも合わせる。"""
    c = make(V, arm, key, length, volume, spread, bang_length, color)
    # 他の髪型のコレクションを隠す
    for other in STYLES:
        col = bpy.data.collections.get("hair_" + other)
        if col:
            col.hide_viewport = col.hide_render = other != key
    for o in bpy.data.objects:
        if o.name.startswith("tie_bow"):                    # ツインテールの付け根のリボン
            o.hide_viewport = o.hide_render = key != "twintail"
    # 髪飾りを新しい前髪に合わせる
    place_pins(V, arm, next(o for o in c.objects if o.name.startswith(key + "_maid_headhair")))
    return c
