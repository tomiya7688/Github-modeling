# ===== このファイルの地図 =====
# 複数のキャラが使う、髪と小物の共通部品。
# 配色・前髪・房の定義 : mix, palette, blunt_bangs, parted_bangs, side_lock,
#                        back_sheet, bob_curtain, tail_bundle, braid
# 組み立て             : build_hair -> build_layer (front_of_bundles) -> Hair
# 仕上げ               : clear_outfit (服の外へ出す), outline
# 小物                 : Deco (mat, spot, bow, line, 各種の髪飾り, tail)

# プリセットの子の髪型と髪飾りを作る部品。
# 前髪・横髪・背中・束・三つ編み・重ね色の定義と、リボン・ピン・花・星・角・尾などの小物。
# ===== 読み込みと定数 =====
"""chara_<名前>.py が使う。座標は hair_style.py と同じ (頭の骨からの x, 前, 上)。+x は正面画像の左側。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math
import random

from mathutils import Vector
from mathutils.bvhtree import BVHTree

import hair_style as HS
import maid_hair as MH

HEAD = "J_Bip_C_Head"

# ===== 配色 =====

# {
#   "責務": {"mix": "2 色を割合で混ぜる"},
#   "処理": ["成分ごとに補間する"],
#   "引数": {"a": "色", "b": "色", "t": "b の割合"},
#   "戻り値": {"rgb": "混ぜた色"}
# }
def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


# {
#   "責務": {"palette": "根元の色と毛先の色から髪の配色を作る"},
#   "処理": ["5 段の濃淡にする", "筋・光・影の色を作る"],
#   "引数": {"base": "根元の色", "tip": "毛先の色", "stops": "5 色を置く高さの割合 (省略時は既定)"},
#   "戻り値": {"palette": "hair_style の配色の辞書"}
# }
def palette(base, tip, stops=None):
    white = (255, 255, 255)
    # 毛先と根元の色から、影・濃淡・艶の色を計算する
    top = max(base)
    shadow = tuple(0.52 + 0.30 * c / top for c in base)
    return {"stops": stops or [0.0, 0.16, 0.42, 0.72, 1.0],
            "grad": [base, mix(base, white, 0.10), base, mix(base, tip, 0.45), tip],
            "dark": mix(base, (60, 30, 60), 0.30), "light": mix(base, white, 0.55),
            "ring": mix(base, white, 0.70),
            "shadow": shadow, "shadow_back": tuple(c * 0.96 for c in shadow)}


# ===== 前髪 =====
# ---------------------------------------------------------------- 前髪と横髪
# {
#   "責務": {"blunt_bangs": "そろえた重めの前髪を作る"},
#   "処理": ["横に並ぶ束を同じ高さで止める", "中央だけ少し割る"],
#   "引数": {"end": "毛先の高さ", "count": "束の数", "part": "中央の割れ目の幅"},
#   "戻り値": {"bangs": "前髪の定義"}
# }
def blunt_bangs(end=0.064, count=11, part=0.002):
    out = []
    # 左右に等間隔で房を並べ、中央に分け目の隙間を作る。外側の房ほど長くする
    for i in range(count):
        x = -0.070 + 0.140 * i / (count - 1)
        x += math.copysign(part, x) if x else 0.0
        low = end + 0.004 * (i % 3) - 3.0 * max(0.0, abs(x) - 0.045)
        pts = [(x * 0.62, 0.166), (x * 0.90, 0.130), (x, 0.098), (x * 0.96, low)]
        out.append(("b%02d" % i, x * 0.5, pts, 0.022, 0.0045 + 0.0025 * (i % 2)))
    return out


# {
#   "責務": {"parted_bangs": "束の間が空くやわらかい前髪を作る"},
#   "処理": ["既定の交差する前髪の下端を上下にずらす"],
#   "引数": {"drop": "下げる量 (m、負で上げる)"},
#   "戻り値": {"bangs": "前髪の定義"}
# }
def parted_bangs(drop=0.0):
    return [(n, rx, [(x, z - drop * max(0.0, (0.165 - z) / 0.08)) for x, z in pts], w, lift)
            for n, rx, pts, w, lift in MH.BANGS]

# maid_hair の前髪を元に、下の点ほど drop だけ下げる

# ===== 横の房と後ろ髪の定義 =====
# {
#   "責務": {"side_lock": "もみあげから垂れる横の房の定義を作る"},
#   "処理": ["長さに合わせて通る点を並べる", "波と毛先の向きを足す"],
#   "引数": {"name": "房の名前", "end": "毛先の高さ (負で下)", "x": "顔からの左右の位置", "wave": "波の大きさ", "w": "幅", "curl": "毛先を外へ曲げる量"},
#   "戻り値": {"strand": "strands の 1 件"}
# }
def side_lock(name, end, x=0.104, wave=0.0, w=0.030, curl=0.0):
    pts = [(0.042, 0.064, 0.200), (x * 0.82, 0.076, 0.140), (x * 0.98, 0.064, 0.060), (x, 0.062, 0.000)]
    # end の高さまで点を足していく。波と毛先の巻きを加え、あごより下は体の前に出す
    n = max(2, int((0.0 - end) / 0.06))
    for i in range(1, n + 1):
        t = i / n
        z = end * t
        sway = wave * math.sin(t * n * 1.6) + curl * max(0.0, t - 0.7) / 0.3
        p = (x - 0.006 + sway, 0.066, z)
        pts.append(("clear",) + p if z < -0.085 else p)
    return {"name": name, "w": w, "th": 0.009, "face": "head", "prof": (0.55, 0.4, 1.6), "gap": 0.018,
            "pts": pts}


# {
#   "責務": {"back_sheet": "背中へ流れる幕の定義を作る"},
#   "処理": ["長さ・広がり・波・毛先の曲げを指定する"],
#   "引数": {"end": "毛先の高さ", "spread": "広がり", "amp": "波の大きさ", "curl": "毛先の曲げ角の列", "n": "房の数", "name": "名前", "seed": "乱数の種"},
#   "戻り値": {"sheet": "sheets の 1 件"}
# }
def back_sheet(end, spread=0.9, amp=0.02, curl=(-12, -6, 6, 12), n=17, name="back", seed=13):
    return {"name": name, "seed": seed, "n": n, "half": 0.098, "end": end, "spread": spread, "amp": amp,
            "flick": 0.3, "ripple": 1.0, "ragged": 0.9, "w": (0.052, 0.068), "thin": 0.75, "curl": curl,
            "curl_from": 0.78, "prof": (0.55, 0.45, 2.2)}


# {
#   "責務": {"bob_curtain": "頭をぐるりと下る短い髪の定義を作る"},
#   "処理": ["後ろと横の方位に房を並べる"],
#   "引数": {"end": "毛先の高さ", "w": "房の幅"},
#   "戻り値": {"curtain": "curtain の定義"}
# }
def bob_curtain(end, w=0.050):
    return {"az": list(range(62, 299, 12)), "end": end, "w": w}


# ===== 束の定義 =====
# ---------------------------------------------------------------- 束
# {
#   "責務": {"tail_bundle": "結んだ束の定義を作る"},
#   "処理": ["芯の点と太さから束を作り、房の一覧を返す関数を付ける"],
#   "引数": {"spine": "芯の通る点", "radius": "位置と太さの組", "name": "名前", "mirror": "左右に写すか", "amp": "波の大きさ", "cycles": "波の回数", "count": "房の数"},
#   "戻り値": {"bundle": "bundles の 1 件"}
# }
def tail_bundle(spine, radius, name="tail", mirror=True, amp=0.016, cycles=1.5, count=14):
    # {
    #   "責務": {"locks": "束の房の一覧を返す"},
    #   "処理": ["3 つの大束に分けて角度と長さを散らす"],
    #   "引数": {"s": "左右の符号", "sk": "左右の文字"},
    #   "戻り値": {"out": "房の設定の一覧"}
    # }
    def locks(s, sk):
        # 長さ3段階の房を、3つの大束に分けて返す
        rnd = random.Random(31 if s > 0 else 47)
        out = []
        for i in range(count):
            g = i % 3
            out.append({"name": "%s_%s%02d" % (name, sk, i),
                        "ang": 2 * math.pi * i / count + rnd.uniform(-.15, .15),
                        "rad": rnd.uniform(0.4, 1.0), "len": [1.0, 0.92, 0.84][g] + rnd.uniform(-0.03, 0.0),
                        "ph": g * 0.7 + rnd.uniform(-0.2, 0.2), "amp": amp, "w": rnd.uniform(0.040, 0.060),
                        "flare": [0.03, -0.02, 0.012][g], "to": (2 * math.pi * g / 3 + 0.3, 0.6)})
        return out

    return {"spine": spine, "radius": radius, "locks": locks, "mirror": mirror, "points": 24,
            "cycles": cycles,
            "side": 0.1, "front": 0.6, "tip": 1.9}


# ===== 三つ編み =====
# {
#   "責務": {"braid": "通る点に沿う三つ編みを 1 本足す"},
#   "処理": ["通り道の曲線を作る", "3 本の束を位相をずらして絡める"],
#   "引数": {"B": "髪の組み立て役", "way": "通る点 (世界座標)", "name": "名前", "size": "太さの倍率"},
#   "戻り値": []
# }
def braid(B, way, name, size=1.0):
    # 道筋の長さを積算する
    path = B.V.bez(way, 24)
    lens = [0.0]
    for a, b in zip(path, path[1:]):
        lens.append(lens[-1] + (b - a).length)
    for k in range(3):
        # 3本の束を位相をずらして作る
        ctrl, j = [], 0
        for i in range(60):
            u = lens[-1] * i / 59
            while j < len(lens) - 2 and lens[j + 1] < u:
                # 長さ u の位置と、進行方向・外向きを求める
                j += 1
            p = path[j].lerp(path[j + 1], (u - lens[j]) / max(lens[j + 1] - lens[j], 1e-9))
            T = (path[j + 1] - path[j]).normalized()
            N = B.radial(p, 0)
            N = (N - T * N.dot(T)).normalized()
            # 横と奥行きに振って編み目にする
            ph = u / 0.048 * 2 * math.pi + k * 2 * math.pi / 3
            ctrl.append(p + T.cross(N).normalized() * (0.010 * size * math.sin(ph)) + N * (0.005 * math.sin(2 * ph)))
        # 毛先は細くする
        B.A.add("%s%d" % (name, k), ctrl, 0.016 * size, 0.012 * size, B.radial,
                lambda t: 0.9 - 0.4 * max(0.0, (t - 0.9) / 0.1), samples=2, cup=0.05)


# ===== 髪の入れ物 =====
# ---------------------------------------------------------------- 組み立て
# {
#   "責務": {"Hair": "作った髪のオブジェクトと当たりをまとめる"},
#   "フィールド": {"B": "組み立て役", "objs": "髪のオブジェクトの列", "back": "長く垂れる髪の列"},
#   "処理": ["参照を保持する"]
# }
class Hair:
    # {
    #   "責務": {"__init__": "髪の参照を保持する"},
    #   "処理": ["引数を入れる"],
    #   "引数": {"B": "組み立て役", "objs": "髪のオブジェクトの列", "back": "長く垂れる髪の列"},
    #   "戻り値": []
    # }
    def __init__(self, B, objs, back):
        self.B, self.objs, self.back = B, objs, back


# ===== 髪の組み立て =====
# {
#   "責務": {"front_of_bundles": "後ろ髪の色を分けるとき、束は前の髪の色にする"},
#   "処理": ["2 つ目の材質を足す", "背中の幕ではない房の面に割り当てる"],
#   "引数": {"o": "長い髪のオブジェクト", "head_m": "前の髪の材質"},
#   "戻り値": []
# }
def front_of_bundles(o, head_m):
    o.data.materials.append(head_m)
    # 束ではない房の面だけ、前の髪の材質にする
    sheet = {g.index for g in o.vertex_groups if g.name.startswith(("lock_back", "lock_inner"))}
    for p in o.data.polygons:
        if not any(g.group in sheet for g in o.data.vertices[p.vertices[0]].groups):
            p.material_index = 1


# {
#   "責務": {"build_layer": "1 つの配色の髪の層を作る"},
#   "処理": ["区分の房を作る", "三つ編みを足す", "材質を作って頭に付ける"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "face": "顔", "body": "体", "head": "頭の位置", "style": "髪型の定義", "tag": "名前の接尾辞"},
#   "戻り値": {"B": "組み立て役", "A": "頭の髪", "L": "長い髪"}
# }
def build_layer(V, arm, face, body, head, style, tag):
    # 通常の組み立て。cap が False なら前髪と横の房だけ
    B = HS.Builder(V, head, face, body, style)
    B.build() if style.get("cap", True) else (B.bangs(), B.strands())
    # 指定があれば、うなじと三つ編みを足す
    if style.get("nape"):
        import chara_black as CB
        CB.nape(B)
    for name, way, size in style.get("braids", []):
        for s, k in ((1, "r"), (-1, "l")):
            braid(B, [B.on_dome(s * az, el, pad) for az, el, pad in way], name + k, size)
    # 材質を作る。後ろ髪だけ別の色にする指定に対応する
    head_m, back_m = B.materials("h%s_" % tag)
    if "back_palette" in style:
        back_m = HS.Builder(V, head, face, body, dict(style,
                                                      palette=style["back_palette"])).materials("hb%s_" % tag)[1]
    # 2つのメッシュにして頭の骨に付ける
    objs = [B.A.mesh("Hair_head%s" % tag, head_m), B.B.mesh("Hair_back%s" % tag, back_m)]
    if "back_palette" in style:
        front_of_bundles(objs[1], head_m)
    for o in objs:
        MH.attach(arm, o)
    return B, objs[0], objs[1]


# ===== 本体と重ね色 =====
# {
#   "責務": {"build_hair": "本体の髪と重ね色の房を作る"},
#   "処理": ["本体を作る", "overlay があれば別の色の房を重ねる"],
#   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "face": "顔", "body": "体", "head": "頭の位置", "style": "髪型の定義", "cfg": "設定"},
#   "戻り値": {"hair": "Hair"}
# }
def build_hair(V, arm, face, body, head, style, cfg):
    # 設定の色から配色を作る
    base = palette(tuple(cfg["hair"]), tuple(cfg["hair_tip"]), cfg.get("stops"))
    style = dict(style, palette=base)
    if "hair_back" in cfg:
        style["back_palette"] = palette(tuple(cfg["hair_back"]), tuple(cfg["hair_back"]))
    # 本体を作る
    B, A, L = build_layer(V, arm, face, body, head, style, "")
    objs, back = [A, L], [L]
    # overlay があれば、筋の色でもう一層を重ねる
    if "overlay" in style:
        over = dict(style["overlay"], palette=palette(tuple(cfg["streak"]), tuple(cfg["streak"])), cap=False)
        over.pop("back_palette", None)
        _, A2, L2 = build_layer(V, arm, face, body, head, over, "2")
        objs += [A2, L2]
    return Hair(B, objs, back)


# ===== 服との干渉 =====
# {
#   "責務": {"clear_outfit": "背中の髪を服の外へ出す"},
#   "処理": ["服と体の当たりを作る", "背中の幕の頂点だけ後ろへ押し出す"],
#   "引数": {"hair": "Hair", "head": "頭の位置", "body": "体", "dress": "衣装のオブジェクトの列"},
#   "戻り値": []
# }
def clear_outfit(hair, head, body, dress):
    # 帽子以外の服と体を、避ける表面にする
    import chara_black as CB
    vs, fs = CB.collect_surfaces(body, [o for o in dress if o.get("part") not in ("hat",)])
    tree = BVHTree.FromPolygons(vs, fs)
    z0 = head.z - 0.07
    # 後ろ髪の束の、首より下の頂点だけを調べる
    for o in hair.back:
        groups = {g.index for g in o.vertex_groups if g.name.startswith(("lock_back", "lock_inner"))}
        for v in o.data.vertices:
            if v.co.z > z0 or not any(g.group in groups for g in v.groups):
                continue
            # 後ろからレイを飛ばして服の背面を探し、内側に入った頂点を外へ出す
            ys = []
            for dz in (-0.02, 0.0, 0.02):
                h = tree.ray_cast(Vector((v.co.x, -1.0, v.co.z + dz)), Vector((0, 1, 0)))
                if h[0] is not None and h[0].y < 0.05:
                    ys.append(h[0].y)
            if ys:
                limit = min(ys) - 0.016 + 0.12 * (v.co.y + 0.14)
                if v.co.y > limit:
                    v.co.y += (limit - v.co.y) * min(1.0, (z0 - v.co.z) / 0.06)


# ===== 輪郭線 =====
# {
#   "責務": {"outline": "髪に細い輪郭線を付ける"},
#   "処理": ["面のある髪に輪郭線を足す"],
#   "引数": {"V": "vr_maid モジュール", "hair": "Hair"},
#   "戻り値": []
# }
def outline(V, hair):
    for o in hair.objs:
        if o.data.polygons:
            V.add_outline(o, 0.0008)

# ===== 小物を付ける道具 =====

# ---------------------------------------------------------------- 小物
# {
#   "責務": {"Deco": "頭や腰に小物を付ける道具"},
#   "フィールド": {"V": "vr_maid モジュール", "arm": "アーマチュア", "head": "頭の位置", "hair": "Hair", "cfg": "設定", "mats": "色ごとの材質"},
#   "処理": ["髪の表面を基準に小物を置く"]
# }
class Deco:
    # {
    #   "責務": {"__init__": "参照と髪の当たりを用意する"},
    #   "処理": ["引数を保持して頭の髪の当たりを作る"],
    #   "引数": {"V": "vr_maid モジュール", "arm": "アーマチュア", "head": "頭の位置", "hair": "Hair", "cfg": "設定"},
    #   "戻り値": []
    # }
    def __init__(self, V, arm, head, hair, cfg):
        self.V, self.arm, self.head, self.hair, self.cfg, self.mats = V, arm, head, hair, cfg, {}
        # 前髪側の表面を、飾りを置く位置の計算に使う
        self.bvh = V.bvh_of(hair.objs[0])

    # ===== 材質と位置 =====
    # {
    #   "責務": {"mat": "単色の材質を返す"},
    #   "処理": ["無ければ作って覚える"],
    #   "引数": {"self": "このインスタンス", "rgb": "色"},
    #   "戻り値": {"material": "材質"}
    # }
    def mat(self, rgb):
        rgb = tuple(rgb)
        # 同じ色の材質は使い回す
        if rgb not in self.mats:
            self.mats[rgb] = self.V.toon("deco_%02x%02x%02x" % rgb, color=self.V.lin(rgb),
                                         shadow=(0.72, 0.62, 0.82))
        return self.mats[rgb]

    # {
    #   "責務": {"spot": "正面から見た位置の髪の表面の点と向きを返す"},
    #   "処理": ["前から光線を当てる", "少し浮かせる"],
    #   "引数": {"self": "このインスタンス", "x": "左右", "z": "頭の骨からの高さ", "gap": "浮き"},
    #   "戻り値": {"p": "位置", "n": "外向き"}
    # }
    def spot(self, x, z, gap=0.006):
        # 髪の表面の前後位置を調べ、少し外に置く
        y = MH.hair_surface_y(self.bvh, self.head, x, self.head.z + z)
        n = Vector((x * 6, 1, (z - 0.085) * 4)).normalized()
        return Vector((x, y + gap, self.head.z + z)), n

    # ===== リボン・線・髪留め =====
    # {
    #   "責務": {"bow": "頭にリボンを付ける"},
    #   "処理": ["位置と向きからリボンを作る"],
    #   "引数": {"self": "このインスタンス", "p": "位置", "n": "向き", "w": "幅", "rgb": "色", "tail": "垂れの長さ", "roll": "傾き"},
    #   "戻り値": []
    # }
    def bow(self, p, n, w, rgb, tail=0.0, roll=0.0):
        self.V.bow("deco_bow", p, n.normalized(), w, self.mat(rgb), tail=tail, roll=roll, group=HEAD,
                   arm=self.arm)

    # {
    #   "責務": {"line": "点列に沿う丸い線を作る"},
    #   "処理": ["筒を作って骨に付ける"],
    #   "引数": {"self": "このインスタンス", "pts": "点の列", "r": "半径か半径の列", "rgb": "色", "bone": "付ける骨"},
    #   "戻り値": []
    # }
    def line(self, pts, r, rgb, bone=HEAD):
        self.V.tube("deco_line", pts, r, self.mat(rgb), seg=10, group=bone, arm=self.arm, line=0.0005)

    # {
    #   "責務": {"cross_pin": "交差した 2 本の髪留めを付ける"},
    #   "処理": ["髪の表面に斜めの棒を 2 本置く"],
    #   "引数": {"self": "このインスタンス", "x": "左右", "z": "高さ", "rgb": "色", "size": "長さの半分"},
    #   "戻り値": []
    # }
    def cross_pin(self, x, z, rgb, size=0.016):
        # 2本の棒を上下逆の傾きで置いて交差させる
        for k in (1, -1):
            a, _ = self.spot(x - size, z - size * k * 0.7)
            b, _ = self.spot(x + size, z + size * k * 0.7)
            self.line([a, a.lerp(b, 0.5) + Vector((0, 0.003, 0)), b], 0.0022, rgb)

    # {
    #   "責務": {"bar_pin": "横向きの髪留めを並べる"},
    #   "処理": ["少し斜めの棒を本数分置く"],
    #   "引数": {"self": "このインスタンス", "x": "左右", "z": "高さ", "colors": "1 本ごとの色"},
    #   "戻り値": []
    # }
    def bar_pin(self, x, z, colors):
        # 色の数だけ、少しずつ下へずらして棒を置く
        for i, rgb in enumerate(colors):
            pts = [self.spot(x + d, z - 0.007 * i + d * 0.25)[0] for d in (-0.018, 0.0, 0.018)]
            self.line(pts, 0.0022, rgb)

    # ===== 平たい形の飾り =====
    # {
    #   "責務": {"disc": "平たい多角形の飾りを作る"},
    #   "処理": ["向きに垂直な面に頂点を並べて厚みを付ける"],
    #   "引数": {"self": "このインスタンス", "p": "中心", "n": "向き", "radii": "周の点ごとの半径", "rgb": "色", "phase": "回転"},
    #   "戻り値": []
    # }
    def disc(self, p, n, radii, rgb, phase=math.pi / 2):
        rx, up, nn = self.V.frame_of(n)
        k = len(radii)
        # 周の点を並べ、表と裏の中心点との三角形で厚みを付ける
        ring = [p + rx * (r * math.cos(phase + 2 * math.pi * i / k)) + up * (r * math.sin(phase + 2 * math.pi * i / k))
                for i, r in enumerate(radii)]
        verts = ring + [p + nn * 0.004, p - nn * 0.002]
        faces = [(i, (i + 1) % k, k) for i in range(k)] + [((i + 1) % k, i, k + 1) for i in range(k)]
        self.V.mesh_obj("deco_disc", verts, faces, self.mat(rgb), smooth=False, group=HEAD, arm=self.arm,
                        line=0.0006)

    # {
    #   "責務": {"flower": "花の髪飾りを付ける"},
    #   "処理": ["花びらの円盤を並べる", "中心を重ねる"],
    #   "引数": {"self": "このインスタンス", "p": "中心", "n": "向き", "r": "半径", "petal": "花びらの色", "core": "中心の色", "count": "花びらの数"},
    #   "戻り値": []
    # }
    def flower(self, p, n, r, petal, core, count=5):
        rx, up, nn = self.V.frame_of(n)
        # 花びらを円に並べて、中央を重ねる
        for i in range(count):
            a = 2 * math.pi * i / count + 0.3
            self.disc(p + (rx * math.cos(a) + up * math.sin(a)) * r * 0.62, n, [r * 0.45] * 8, petal)
        self.disc(p + nn * 0.004, n, [r * 0.36] * 10, core)

    # {
    #   "責務": {"star": "星の髪飾りを付ける"},
    #   "処理": ["長短の半径を交互にした円盤を置く"],
    #   "引数": {"self": "このインスタンス", "p": "中心", "n": "向き", "r": "半径", "rgb": "色"},
    #   "戻り値": []
    # }
    def star(self, p, n, r, rgb):
        self.disc(p, n, [r if i % 2 == 0 else r * 0.45 for i in range(10)], rgb)

    # {
    #   "責務": {"moon": "三日月の髪飾りを付ける"},
    #   "処理": ["弧に沿う太さの変わる線を置く"],
    #   "引数": {"self": "このインスタンス", "p": "中心", "n": "向き", "r": "半径", "rgb": "色"},
    #   "戻り値": []
    # }
    def moon(self, p, n, r, rgb):
        rx, up, _ = self.V.frame_of(n)
        # 弧に沿って、中央が太く両端が細い線にする
        angles = [math.radians(60 + 24 * i) for i in range(11)]
        pts = [p + (rx * math.cos(a) + up * math.sin(a)) * r for a in angles]
        self.line(pts, [0.0006 + r * 0.30 * math.sin(math.pi * i / 10) for i in range(11)], rgb)

    # ===== 角と尾 =====
    # {
    #   "責務": {"horn": "黒い小さな角を付ける"},
    #   "処理": ["頭の上の点から先細りの筒を伸ばす"],
    #   "引数": {"self": "このインスタンス", "az": "方位角", "el": "仰角", "rgb": "色"},
    #   "戻り値": []
    # }
    def horn(self, az, el, rgb):
        p = self.hair.B.on_dome(az, el, 0.008)
        d = self.hair.B.radial(p, 0)
        self.line([p, p + d * 0.022, p + d * 0.036 + Vector((0, -0.008, 0.008))], [0.013, 0.008, 0.001], rgb)

    # {
    #   "責務": {"tail": "腰から後ろへ伸びる尾を付ける"},
    #   "処理": ["腰の後ろから上へ曲がる曲線に筒を通す"],
    #   "引数": {"self": "このインスタンス", "rgb": "色", "r": "太さ", "side": "左右の寄り"},
    #   "戻り値": []
    # }
    def tail(self, rgb, r=0.020, side=1):
        # 腰の後ろから横へ曲がって立ち上がる点列に、先細りの筒を通す
        way = [Vector(p) for p in ((0, -0.08, 0.90), (0.06 * side, -0.24, 0.78), (0.20 * side, -0.30, 0.76),
                                   (0.30 * side, -0.27, 0.88), (0.31 * side, -0.24, 1.02))]
        pts = self.V.bez(way, 8)
        self.line(pts, [r * (1 - 0.5 * i / (len(pts) - 1)) for i in range(len(pts))], rgb, "J_Bip_C_Hips")
