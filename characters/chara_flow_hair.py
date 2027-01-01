# ===== このファイルの地図 =====
# 流れる髪を房で組み立てる部品。chara_*.py の style()["extra"] から呼ぶ。
# 土台   : resample / frame_at / shape (波と巻き) / outward
# 房     : ribbon_lock, wisps (後れ毛)
# 部位別 : bangs, crown_strands, back_layer (back_path), front_locks,
#          tail (tail_radius, tail_lock_path), bun

# 流れのある髪の共通部品 (cardigan_cat・rain_gothic・frill_twin で使う)。
# 房の芯を曲線にして S 字の波と先の巻きを足し、太い房の脇に細い毛を重ねて平らで直線的に見えないようにする。
# ===== 読み込みと定数 =====
"""座標は hair_style と同じ (x, 前, 上)。+x は正面画像の左側。chara_preset_hair の style["extra"] から呼ぶ。"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
import math
import random

import numpy as np
from mathutils import Matrix, Vector

import hair_style as HS

# 背中の髪が服の外を通るための高さと奥行き (世界座標)
# 背中の髪が通る位置。高さ BACK_Z ごとの前後位置 BACK_Y
BACK_Z = [0.6, 0.75, 0.9, 1.05, 1.15, 1.32, 1.45]
BACK_Y = [-0.25, -0.27, -0.235, -0.16, -0.135, -0.128, -0.10]


# ===== 曲線の土台 =====
# {
#   "責務": {"resample": "通る点をなめらかな曲線にして長さが等間隔の点に取り直す"},
#   "処理": ["曲線を作る", "累積長に沿って等間隔に補間する"],
#   "引数": {"B": "髪の組み立て役", "ctrl": "通る点", "n": "取り直す点の数"},
#   "戻り値": {"points": "点の列"}
# }
def resample(B, ctrl, n):
    # 曲線を作り、累積の長さに沿って等間隔に取り直す
    path = B.V.bez(ctrl, 12)
    lens = np.cumsum([0.0] + [(b - a).length for a, b in zip(path, path[1:])])
    cols = [np.interp(np.linspace(0, lens[-1], n), lens, [p[k] for p in path]) for k in range(3)]
    return [Vector(v) for v in zip(*cols)]


# ===== 点ごとの向き =====
# {
#   "責務": {"frame_at": "曲線上の点の横と外の向きを返す"},
#   "処理": ["進行方向を求める", "体の軸から外へ向かう向きと直交する横向きを作る"],
#   "引数": {"B": "髪の組み立て役", "pts": "点の列", "i": "番号"},
#   "戻り値": ["横の向き", "外の向き"]
# }
def frame_at(B, pts, i):
    # 進行方向 t に直交する、頭から外向きの out と横向きを作る
    t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
    out = Vector((pts[i].x, pts[i].y - B.head.y, 0.02))
    out = (out - t * out.dot(t)).normalized()
    return t.cross(out).normalized(), out


# ===== 波と巻き =====
# {
#   "責務": {"shape": "芯の曲線に S 字の波と先の巻きを足す"},
#   "処理": ["先へ行くほど大きくなる波を横と外へ足す", "巻き始めより先をらせんにする"],
#   "引数": {"B": "髪の組み立て役", "pts": "点の列", "wave": "(大きさ, 回数, 位相)", "coil": "(半径, 回数, 始まり, 向き) か None"},
#   "戻り値": {"points": "形を付けた点の列"}
# }
def shape(B, pts, wave=(0.0, 1.0, 0.0), coil=None):
    amp, cycles, phase = wave
    out = []
    for i, p in enumerate(pts):
        t = i / (len(pts) - 1)
        side, front = frame_at(B, pts, i)
        # 波は根元で弱く、先へ行くほど強くする
        k = amp * min(1.0, t * 1.8)
        a = t * 2 * math.pi * cycles + phase
        q = p + side * (math.sin(a) * k) + front * (math.cos(a) * k * 0.45)
        # coil があれば、指定の割合より先を渦巻きにする
        if coil and t > coil[2]:
            radius, turns, start, way = coil
            f = (t - start) / (1 - start)
            b = way * f * turns * 2 * math.pi
            r = radius * min(1.0, f * 2.5) * (1.0 - 0.3 * f)
            q += side * ((math.cos(b) - 1.0) * r) + front * (math.sin(b) * r)
        out.append(q)
    return out


# ===== 房の表の向き =====
# {
#   "責務": {"outward": "房の表の向きを返す関数を作る"},
#   "処理": ["頭の高さでは頭の外向き、下では体の軸の外向きにする", "長さに沿って少しひねる"],
#   "引数": {"B": "髪の組み立て役", "twist": "ひねりの角度 (ラジアン)", "phase": "ひねりの開始角"},
#   "戻り値": {"out": "(p, t) を受けて向きを返す関数"}
# }
def outward(B, twist, phase):
    # {
    #   "責務": {"out": "房の上の点の表の向きを返す"},
    #   "処理": ["高さで向きを選びひねりを掛ける"],
    #   "引数": {"p": "点", "t": "根元からの割合"},
    #   "戻り値": {"direction": "向き"}
    # }
    def out(p, t):
        # あごより下では頭中心の向きから体の向きへ切り替え、ひねりを足す
        low = HS.smooth((B.head.z + 0.06 - p.z) / 0.08)
        n = B.radial(p, t).lerp(Vector((p.x * 1.5, p.y - B.head.y, 0.05)).normalized(), low)
        return Matrix.Rotation(twist * math.sin(t * 5.0 + phase), 3, "Z") @ n

    return out


# ===== 基本の房 =====
# {
#   "責務": {"ribbon_lock": "先の細い丸みのある房を1本足す"},
#   "処理": ["長さに合った点数に取り直して形を付ける", "房を追加する"],
#   "引数": {"B": "髪の組み立て役", "locks": "B.A か B.B", "name": "名前", "ctrl": "通る点", "w": "幅", "wave": "波", "coil": "巻き", "prof": "幅の変化"},
#   "戻り値": {"points": "房の芯の点"}
# }
def ribbon_lock(B, locks, name, ctrl, w, wave=(0.0, 1.0, 0.0), coil=None, prof=(0.45, 0.35, 1.6)):
    n = 40 if coil else 22
    # 巻く房は点を増やす。名前から決まる位相で、房ごとにひねりを変える
    pts = shape(B, resample(B, ctrl, n), wave, coil)
    seed = sum(map(ord, name))
    locks.add(name, pts, w, max(0.0022, min(0.010, w * 0.30)), outward(B, 0.28, seed % 7), HS.prof(*prof), 3,
              cup=0.32)
    return pts


# ===== 後れ毛 =====
# {
#   "責務": {"wisps": "房の脇に細い毛を重ねる"},
#   "処理": ["芯の点を横へずらし先で離す", "細い房として追加する"],
#   "引数": {"B": "髪の組み立て役", "locks": "B.A か B.B", "name": "名前", "pts": "元の房の芯", "w": "元の房の幅", "count": "本数", "spread": "毛先の離れ"},
#   "戻り値": []
# }
def wisps(B, locks, name, pts, w, count=2, spread=0.020):
    rnd = random.Random(sum(map(ord, name)))
    for k in range(count):
        # 左右交互に、少し離れた細い毛を作る。長さも房ごとに変える
        s = 1 if k % 2 == 0 else -1
        off, far, ph = s * w * rnd.uniform(0.30, 0.62), s * spread * rnd.uniform(0.3, 1.3), rnd.uniform(0,
                6.3)
        cut = rnd.randint(len(pts) * 3 // 4, len(pts))
        new = []
        # 元の房の点から横と手前へずらして点列にする
        for i, p in enumerate(pts[:cut]):
            t = i / (cut - 1)
            side, front = frame_at(B, pts, i)
            new.append(p + side * (off * min(1.0, t * 3) + far * t ** 2 + 0.004 * math.sin(t * 9 + ph) * t)
                       + front * (0.0025 + 0.006 * math.sin(t * 4 + ph) * t))
        fine = w * rnd.uniform(0.16, 0.24)
        locks.add("%s_w%d" % (name, k), new, fine, max(0.0016, fine * 0.4), outward(B, 0.2, ph),
                  HS.prof(0.5, 0.35, 1.8), 2, cup=0.25)


# ===== 前髪 =====
# {
#   "責務": {"bangs": "額の曲面に沿う弧を描いた前髪と細い毛を作る"},
#   "処理": ["額の前を通る点を作る", "太い房を足し脇に細い毛を重ねる"],
#   "引数": {"B": "髪の組み立て役", "items": "(名前, 根元x, [(x, z)...], 幅, 浮き) の一覧"},
#   "戻り値": []
# }
def bangs(B, items):
    for name, rx, pts, w, lift in items:
        # 生え際から毛先まで曲線を作って房にする
        ctrl = [B.front(rx, 0.188, -0.008)] + [B.front(x, z, lift) for x, z in pts]
        path = resample(B, ctrl, 18)
        B.A.add(name, path, w * 1.3, max(0.0028, w * 0.24), B.facing, HS.prof(0.35, 0.45, 1.5), 3, cup=0.30)
        x, z = pts[-1]
        # 毛先の少し横に、細い毛を1本添える
        for k, (dx, dz) in enumerate(((w * 0.45, 0.008),)):
            fine = [B.front(rx + dx * 0.3, 0.186, -0.006)]
            fine += [B.front(px + dx * (i + 1) / len(pts), pz + (dz if i == len(pts) - 1 else 0),
                             lift + 0.0025)
                     for i, (px, pz) in enumerate(pts)]
            B.A.add("%s_w%d" % (name, k), resample(B, fine, 16), 0.0045, 0.0018, B.facing,
                    HS.prof(0.4, 0.35, 1.6), 2, cup=0.2)


# ===== 頭頂の細い毛 =====
# {
#   "責務": {"crown_strands": "頭の丸みに沿う細い毛を地肌の房の上に重ねる"},
#   "処理": ["つむじから放射する細い房を足す"],
#   "引数": {"B": "髪の組み立て役", "count": "本数"},
#   "戻り値": []
# }
def crown_strands(B, count=18):
    rnd = random.Random(3)
    # 乱数を固定して、方位を均等に振りつつ少しばらつかせる
    for i in range(count):
        az = 55 + 250 * i / (count - 1) + rnd.uniform(-4, 4)
        tw = rnd.uniform(4, 14) * (1 if az < 180 else -1)
        end = rnd.uniform(-22, 6)
        # 頭頂から下へ、途中でひねりながら4点を通す
        pts = [B.on_dome(az - tw, 86, 0.002), B.on_dome(az - tw * 0.2, 58, 0.0085),
               B.on_dome(az + tw * 0.4, 30, 0.010),
               B.on_dome(az + tw, end, 0.007)]
        B.A.add("fine_crown%02d" % i, resample(B, pts, 16), rnd.uniform(0.006, 0.012), 0.0024, B.radial,
                HS.prof(0.25, 0.5, 2.0), 2, cup=0.2)


# ===== 後ろ髪の通り道 =====
# {
#   "責務": {"back_path": "背中の房1本の通る点を作る"},
#   "処理": ["頭の後ろから始める", "服の外の奥行きを通して下へ流し広げる"],
#   "引数": {"B": "髪の組み立て役", "u": "横位置 (-1〜1)", "end": "毛先の高さ", "spread": "広がり", "depth": "追加の奥行き"},
#   "戻り値": {"ctrl": "通る点"}
# }
def back_path(B, u, end, spread, depth):
    x0 = u * 0.098
    # 頭の丸みに沿う2点から始める
    ctrl = [B.P(x0 * 0.4, B.dome_y(x0 * 0.4, 0.19, -1, 0.004), 0.19),
            B.P(x0, B.dome_y(x0, 0.085, -1, 0.006 + depth * 0.4), 0.085)]
    # その下は毛先の高さまで7分割し、広がりながら背中に沿わせる
    for k in range(1, 8):
        t = k / 7
        z = 0.01 + (end - 0.01) * t
        wz = B.head.z + z
        y = float(np.interp(wz, BACK_Z, BACK_Y)) - depth + 0.035 * u * u * t
        ctrl.append(Vector((x0 * (1 + spread * t), min(y, B.head.y - 0.070 - depth), wz)))
    return ctrl


# ===== 後ろ髪の1層 =====
# {
#   "責務": {"back_layer": "背中の髪の1層を作る"},
#   "処理": ["横に並ぶ房の長さと波をずらす", "必要なら細い毛を重ねる"],
#   "引数": {"B": "髪の組み立て役", "name": "名前", "spec": "{n, w, end, spread, depth, amp, cycles, coil, wisps, half, drift} の設定 (drift は毛先が風で +x へ流れる量)", "seed": "乱数の種"},
#   "戻り値": []
# }
def back_layer(B, name, spec, seed):
    rnd = random.Random(seed)
    n = spec["n"]
    # 横位置 u を -1..1 に並べ、長さは3本ごとに変える
    for i in range(n):
        u = (i / (n - 1) * 2 - 1) * spec.get("half", 1.0) + rnd.uniform(-0.04, 0.04)
        g = i % 3
        end = spec["end"] - 0.05 * (g == 0) + 0.07 * (g == 2) + rnd.uniform(-0.025, 0.025)
        ctrl = back_path(B, u, end, spec["spread"] + rnd.uniform(-0.12, 0.12), spec["depth"] + 0.008 * g)
        ctrl[-1].x += rnd.uniform(-0.03, 0.03) + u * 0.02
        # 風: 下の点ほど横へ流し、少し持ち上げる
        # 下の点ほど影響を大きくする
        for k, p in enumerate(ctrl):
            f = max(0.0, k / (len(ctrl) - 1) - 0.25) ** 1.6
            p.x += spec.get("drift", 0.0) * f * rnd.uniform(0.8, 1.2)
            p.z += spec.get("drift", 0.0) * f * 0.35
        # 波と巻きは房ごとに少しずつ変える
        wave = (spec["amp"] * rnd.uniform(0.7, 1.25), spec["cycles"] * rnd.uniform(0.85, 1.15),
                u * 2.4 + g * 0.7)
        coil = None
        if spec.get("coil"):
            coil = (spec["coil"] * rnd.uniform(0.7, 1.2), rnd.uniform(0.7, 1.1), 0.80, 1 if u > 0 else -1)
        # 房を足し、3本に1本は後れ毛も付ける
        w = spec["w"] * rnd.uniform(0.82, 1.12)
        pts = ribbon_lock(B, B.B, "%s%02d" % (name, i), ctrl, w, wave, coil, (0.55, 0.40, 1.9))
        if spec.get("wisps") and i % 3 == 0:
            wisps(B, B.B, "%s%02d" % (name, i), pts, w, 1, 0.03)


# ===== 顔の横の房 =====
# {
#   "責務": {"front_locks": "顔の横から胸へ流れる房を左右に作る"},
#   "処理": ["右側の定義を左右に写す", "体の手前を通る点を作る", "房と細い毛を足す"],
#   "引数": {"B": "髪の組み立て役", "items": "{name, w, pts, wave, coil, wisps, side} の一覧。pts の (\"clear\", x, y, z) は体の手前"},
#   "戻り値": []
# }
def front_locks(B, items):
    # 左右それぞれ作る。side の指定があれば片側だけ
    for st in items:
        for s, sk in ((1, "r"), (-1, "l")):
            if st.get("side", s) != s:
                continue
            # "clear" の点は体の前に出し、他は頭からの相対位置
            ctrl = [B.clear_front(s * p[1], p[2], p[3], 0.022) if p[0] == "clear" else B.P(s * p[0], p[1],
                    p[2])
                    for p in st["pts"]]
            amp, cycles, phase = st.get("wave", (0.0, 1.0, 0.0))
            coil = st.get("coil")
            coil = coil and coil[:3] + (s,)
            name = "%s_%s" % (st["name"], sk)
            # 左右で波の位相をずらし、後れ毛を添える
            pts = ribbon_lock(B, B.A, name, ctrl, st["w"], (amp, cycles, phase + (s < 0) * 1.7), coil)
            wisps(B, B.A, name, pts, st["w"], st.get("wisps", 2) - 1, 0.018)


# ===== 束ね髪 =====
# {
#   "責務": {"tail_radius": "束の根元から先までの太さを返す"},
#   "処理": ["位置と太さの組を直線で補間する"],
#   "引数": {"spec": "束の定義", "t": "根元からの割合"},
#   "戻り値": {"r": "半径"}
# }
def tail_radius(spec, t):
    ts, rs = zip(*spec["radius"])
    return float(np.interp(t, ts, rs))


# {
#   "責務": {"tail_lock_path": "束の中の房1本の通る点を作る"},
#   "処理": ["芯のまわりをゆるくねじりながら回る点を作る", "長さの分だけ切る"],
#   "引数": {"spine": "芯の点列", "spec": "束の定義", "ang": "束の中の角度", "rad": "束の中の半径の割合", "length": "長さの割合"},
#   "戻り値": {"ctrl": "通る点"}
# }
def tail_lock_path(spine, spec, ang, rad, length):
    n = len(spine) - 1
    ctrl = []
    for k in range(13):
        # 束の芯の上の点と、それに直交する2方向を求める
        t = length * k / 12
        i = min(int(t * n), n - 1)
        c = spine[i].lerp(spine[i + 1], t * n - i)
        d = (spine[i + 1] - spine[i]).normalized()
        e1 = d.cross(Vector((0, 1, 0))).normalized()
        e2 = d.cross(e1).normalized()
        # 芯の周りを回りながら、位置に応じた太さだけ離れた点を置く
        a = ang + t * spec.get("twist", 2.0)
        r = tail_radius(spec, t) * rad
        ctrl.append(c + e1 * (math.cos(a) * r) + e2 * (math.sin(a) * r * 0.65))
    return ctrl


# ===== 束ね髪の組み立て =====
# {
#   "責務": {"tail": "毛先の巻いた束ね髪を1つ作る"},
#   "処理": ["芯の曲線を作る", "太い房と細い房を角度と長さを散らして回す", "細い毛を重ねる"],
#   "引数": {"B": "髪の組み立て役", "spec": "{spine, radius, n, w, coil, amp, twist} の設定 (右側)", "s": "左右の符号", "name": "名前"},
#   "戻り値": []
# }
def tail(B, spec, s, name):
    # 左右で乱数を変え、束の芯を作る
    rnd = random.Random(21 if s > 0 else 37)
    spine = resample(B, [B.P(s * x, y, z) for x, y, z in spec["spine"]], 30)
    n = spec["n"]
    # 長さ3段階の房を芯の周りに配る
    for i in range(n):
        g = i % 3
        length = [1.0, 0.91, 0.80][g] + rnd.uniform(-0.04, 0.0)
        ctrl = tail_lock_path(spine, spec, 2 * math.pi * i / n + rnd.uniform(-0.2, 0.2),
                              rnd.uniform(0.45, 1.0), length)
        # 毛先の巻きと波も房ごとに変える
        coil = (spec["coil"] * rnd.uniform(0.7, 1.3), rnd.uniform(0.8, 1.4), 0.76, s if g else -s)
        wave = (spec["amp"] * rnd.uniform(0.6, 1.3), rnd.uniform(1.2, 1.9), g * 0.9 + rnd.uniform(-0.3, 0.3))
        w = spec["w"] * rnd.uniform(0.65, 1.2)
        pts = ribbon_lock(B, B.B, "%s%02d" % (name, i), ctrl, w, wave, coil, (0.20, 0.42, 1.8))
        # 1本おきに後れ毛
        if i % 2 == 0:
            wisps(B, B.B, "%s%02d" % (name, i), pts, w, 2, 0.035)


# ===== お団子 =====
# {
#   "責務": {"bun": "渦を巻いたお団子を作る"},
#   "処理": ["向きの面に傾きの違う輪の房を重ねる", "はみ出る細い毛を足す"],
#   "引数": {"B": "髪の組み立て役", "center": "頭の骨からの相対位置", "radius": "半径"},
#   "戻り値": []
# }
def bun(B, center, radius):
    # 中心と、お団子が向く軸、それに直交する2方向
    rnd = random.Random(9)
    c = B.P(*center)
    axis = Vector((c.x, c.y - B.head.y, 0.03)).normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    # 18本の太い房と8本の細い毛を、向きと傾きを変えながら巻き付ける
    for i in range(26):
        fine = i >= 18
        lat = rnd.uniform(-0.15, 1.0) if not fine else rnd.uniform(0.0, 0.9)
        r = radius * math.sqrt(max(0.12, 1 - lat * lat)) * (rnd.uniform(1.05, 1.3) if fine else 1.0)
        tilt = Matrix.Rotation(rnd.uniform(-0.5, 0.5), 3, u) @ Matrix.Rotation(rnd.uniform(-0.5, 0.5), 3, v)
        a0, sweep = rnd.uniform(0, 6.3), rnd.uniform(4.0, 6.0)
        pts = [c + tilt @ (axis * (lat * radius * 0.75) + (u * math.cos(a) + v * math.sin(a)) * r)
               for a in (a0 + sweep * k / 11 for k in range(12))]
        w = 0.0035 if fine else 0.019

        # {
        #   "責務": {"out": "お団子の房の表の向きを返す"},
        #   "処理": ["お団子の中心からの向きにする"],
        #   "引数": {"p": "点", "t": "割合 (未使用)"},
        #   "戻り値": {"direction": "向き"}
        # }
        def out(p, t):
            return (p - c + axis * 0.004).normalized()

        B.A.add("bun%02d" % i, pts, w, w * 0.45, out, HS.prof(0.35, 0.5, 2.0), 3, cup=0.35)
