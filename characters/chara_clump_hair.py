# ===== このファイルの地図 =====
# 稜線と溝のある平たい大きな束で髪を作る部品。
# 呼ばれる順:
#   back_clumps -> back_clump -> clump
#   side_clumps -> side_clump -> side_out -> clump
#   clump -> blade (blade_frames, blade_ring, blade_faces) と split_tips (細い毛先)
#   メッシュ化のときは painted_mesh (tone_material) が塗り分ける

# 幅の広い大きな束でまとまった面に見せる髪の部品 (school_long・longdress・和風メイドで使う)。
# 房の断面は稜線と溝のある平たい三角形にして面の角で光を折り、溝と片面は暗い色で塗り分け、毛先は分ける。
# chara_flow_hair の曲線と波を使う。
"""座標は hair_style と同じ (x, 前, 上)。+x は正面画像の左側。style["extra"] から呼ぶ。"""
# ===== 読み込みと断面の形 =====
import functools
import random

from mathutils import Vector

import chara_flow_hair as F
import hair_style as HS

# 断面の輪 (横位置 -1〜1, 厚み方向の高さ)。前半が表で、片寄った稜線と溝を持つ。後半は裏
# 房の断面の10点。(幅方向 -1..1, 厚み方向)。中央の稜線と両側の溝がある
SECTION = [(1.0, 0.0), (0.62, 0.50), (0.18, 1.25), (-0.20, 0.78), (-0.31, 0.12), (-0.42, 0.66),
           (-0.72, 0.58), (-1.0, 0.0), (-0.40, -0.30), (0.40, -0.30)]
RING = len(SECTION)
# 断面の辺ごとの塗り (辺の番号: 色の倍率)。3・4 は溝、0 は片端の影の面。載っていない辺は髪の色のまま
# 断面の何番目の面を、どの暗さで塗るか
TONES = {3: "line", 4: "line", 0: "shade"}
TINTS = {"shade": (0.88, 0.85, 0.90), "line": (0.70, 0.65, 0.72)}
# これより細い房は溝と塗り分けを付けない
# この幅より細い房には溝を付けない
GROOVE_MIN = 0.018


# ===== 塗り分け =====
# {
#   "責務": {"tone_material": "元の髪の画像を暗くした材質を作る"},
#   "処理": ["同じ画像に色を掛けたトゥーン材質を作る"],
#   "引数": {"V": "vr_maid モジュール", "base": "元の髪の材質", "tone": "TINTS のキー"},
#   "戻り値": {"material": "材質"}
# }
def tone_material(V, base, tone):
    return V.toon("%s_%s" % (base.name, tone), V.tex_of(base), tint=TINTS[tone], shadow=(0.82, 0.74, 0.84),
                  rim=0.18, lit_range=(-0.1, 0.35))


# {
#   "責務": {"painted_mesh": "房をメッシュにして、刃の面の折り目と塗り分けを付ける"},
#   "処理": ["元の手順でメッシュにする", "暗い材質を足す", "刃の面を平らな陰影にして辺ごとの材質を割り当てる"],
#   "引数": {"locks": "hair_style.Locks", "name": "名前", "material": "髪の材質"},
#   "戻り値": {"o": "オブジェクト"}
# }
def painted_mesh(locks, name, material):
    o = HS.Locks.mesh(locks, name, material)
    # 通常のメッシュを作ってから、暗い材質を追加する
    order = list(TINTS)
    for tone in order:
        o.data.materials.append(tone_material(locks.V, material, tone))
    # 記録しておいた面だけ平らな陰影にして、暗い材質を割り当てる
    for index, tone in locks.tones.items():
        face = o.data.polygons[index]
        face.use_smooth = False
        if tone:
            face.material_index = 1 + order.index(tone)
    return o


# ===== 断面の輪 =====
# {
#   "責務": {"blade_ring": "平たい三角形の断面の輪を1つ置く"},
#   "処理": ["断面の形を幅と厚みに合わせて並べ、両端を少し頭側へ回す"],
#   "引数": {"locks": "hair_style.Locks", "center": "中心", "S": "幅方向", "N": "表の向き", "size": "(半分の幅, 厚み, 回り込み, 左右反転の符号, 溝の深さの割合)", "var": "筋のパターン番号"},
#   "戻り値": []
# }
def blade_ring(locks, center, S, N, size, var):
    w, th, cup, flip, groove = size
    for u, h in SECTION:
        # 根元と毛先は溝を浅くして、平らな1枚にまとめる
        if 0.0 < h < 0.3:
            h = 0.85 - (0.85 - h) * groove
        x = u * flip
        locks._vert(center + S * (x * w) + N * (h * th - cup * w * u * u), var, x)
# ===== 房の向き =====


# {
#   "責務": {"blade_frames": "房の芯の各点の幅方向と表の向きを返す"},
#   "処理": ["進行方向と表の向きから幅方向を作る", "ねじれないよう前の点と向きをそろえる"],
#   "引数": {"path": "芯の点", "out": "表の向きを返す関数"},
#   "戻り値": {"frames": "(位置の割合, 点, 幅方向, 表の向き) の列 (両端を除く)"}
# }
def blade_frames(path, out):
    # 芯に沿った長さを積算する
    lens = [0.0]
    for a, b in zip(path, path[1:]):
        lens.append(lens[-1] + (b - a).length)
    frames, prev = [], None
    # 各点で、進行方向 T に直交する表の向き N と幅方向 S を作る
    for i in range(1, len(path) - 1):
        t = lens[i] / lens[-1]
        T = (path[i + 1] - path[i - 1]).normalized()
        N = out(path[i], t)
        N = (N - T * N.dot(T)).normalized()
        S = T.cross(N).normalized()
        # 幅方向が急に裏返らないように、前の点と向きをそろえる
        if prev is not None and S.dot(prev) < 0:
            S, N = -S, -N
        prev = S
        frames.append((t, path[i], S, N))
    return frames


# ===== 面 =====
# {
#   "責務": {"blade_faces": "刃の面を張って塗り分けを記録する"},
#   "処理": ["根元と毛先の点を足して面を張る", "溝のある区間だけ辺ごとの塗りを記録する"],
#   "引数": {"locks": "hair_style.Locks", "path": "芯の点", "base": "最初の頂点番号", "grooves": "輪ごとの溝の深さの割合", "var": "筋のパターン番号"},
#   "戻り値": []
# }
def blade_faces(locks, path, base, grooves, var):
    r0 = len(locks.verts)
    # 根元と毛先を閉じる頂点を足す
    locks._vert(path[0], var, 0)
    locks._vert(path[-1], var, 0)
    m, first = len(grooves), len(locks.faces)
    # 隣り合う輪を四角の面でつなぎ、溝が十分深い所だけ塗り分けを記録する
    for i in range(m - 1):
        for j in range(RING):
            a, b = base + i * RING + j, base + i * RING + (j + 1) % RING
            locks.faces.append((a, b, b + RING, a + RING))
            locks.tones[first + i * RING + j] = TONES.get(j) if grooves[i] > 0.45 else None
    # 両端を三角の面でふさぐ
    for j in range(RING):
        locks.faces.append((r0, base + (j + 1) % RING, base + j))
        last = base + (m - 1) * RING
        locks.faces.append((r0 + 1, last + j, last + (j + 1) % RING))


# ===== 房1本 =====
# {
#   "責務": {"blade": "稜線と溝のある平たい房を1本足す"},
#   "処理": ["塗り分けの記録と仕上げを入れ物に用意する", "芯の位置ごとに断面の輪を置く", "面を張って名前を記録する"],
#   "引数": {"locks": "hair_style.Locks", "name": "房の名前", "ctrl": "通る点", "width": "最大の幅", "thick": "稜線の高さ", "out": "表の向きを返す関数", "profile": "幅の割合を返す関数", "samples": "区間ごとの分割数", "cup": "両端の回り込み量"},
#   "戻り値": []
# }
def blade(locks, name, ctrl, width, thick, out, profile, samples=6, cup=0.08):
    # この房の集まりでは、メッシュ化を塗り分け付きに差し替える
    if not hasattr(locks, "tones"):
        locks.tones = {}
        locks.mesh = functools.partial(painted_mesh, locks)
    # 芯の曲線を作り、名前から裏表の向きを決める
    path = locks.V.bez(ctrl, samples)
    base, var = len(locks.verts), locks.rnd.randrange(4)
    flip = 1 if sum(map(ord, name)) % 3 else -1
    grooves = []
    # 各点の太さに合わせた輪を置く。根元と毛先の近くは溝を消す
    for t, p, S, N in blade_frames(path, out):
        k = max(profile(t), 0.02)
        g = HS.smooth((t - 0.10) / 0.18) * HS.smooth((0.93 - t) / 0.15) if width >= GROOVE_MIN else 0.0
        blade_ring(locks, p, S, N, (width * k / 2, thick * min(1.0, k * 1.6), cup, flip, g), var)
        grooves.append(g)
    blade_faces(locks, path, base, grooves, var)
    locks.groups.append((name, base, len(locks.verts)))


# ===== 毛先の分かれ =====
# {
#   "責務": {"split_tips": "房の先から分かれる細い毛先を足す"},
#   "処理": ["房の途中の端から出て外へ離れる点を作る", "細い刃として足す"],
#   "引数": {"locks": "hair_style.Locks", "name": "元の房の名前", "path": "元の房の芯の点", "width": "元の房の幅", "out": "表の向きを返す関数", "count": "毛先の数"},
#   "戻り値": []
# }
def split_tips(locks, name, path, width, out, count=2):
    # 名前を乱数の種にして、毎回同じ形にする
    rnd = random.Random(name)
    frames = blade_frames(path, out)
    for k in range(count):
        # 左右交互に、分かれ始める位置と離れる量を選ぶ
        side = 1 if k % 2 == 0 else -1
        start = rnd.uniform(0.52, 0.66)
        far, reach = rnd.uniform(0.25, 0.60) * width, rnd.uniform(0.82, 1.0)
        pts = []
        # 分かれる区間だけ、元の房から横へ少しずつ離れる点を作る
        for t, p, S, N in frames:
            if start <= t <= reach:
                f = (t - start) / (reach - start)
                pts.append(p + S * (side * (width * 0.22 + far * f * f)) - N * (0.002 * (1 - f)))
        # 点が十分あるときだけ、間引いて細い房にする
        if len(pts) > 6:
            pts = pts[::4] + [pts[-1]]
            fine = width * rnd.uniform(0.26, 0.40)
            blade(locks, "%s_s%d" % (name, k), pts, fine, fine * 0.16, out, HS.prof(0.35, 0.3, 1.7), 4)


# ===== 大きな束 =====
# {
#   "責務": {"clump": "幅を保って先だけ細くなる大きな束を1枚足す"},
#   "処理": ["通る点を等間隔に取り直して波と巻きを付ける", "幅に合った厚みの刃の房を追加する", "毛先を分ける"],
#   "引数": {"B": "髪の組み立て役", "locks": "B.A か B.B", "name": "名前", "ctrl": "通る点", "w": "幅", "out": "表の向きを返す関数", "wave": "(大きさ, 回数, 位相)", "coil": "(半径, 回数, 始まり, 向き) か None", "tip": "先細りの指数 (大きいほど先だけ細い)"},
#   "戻り値": {"points": "房の芯の点"}
# }
def clump(B, locks, name, ctrl, w, out, wave=(0.0, 1.0, 0.0), coil=None, tip=3.2):
    # 点を増やして波や巻きを付け、本体と毛先を作る
    pts = F.shape(B, F.resample(B, ctrl, 36), wave, coil)
    blade(locks, name, pts, w, max(0.004, min(0.011, w * 0.15)), out, HS.prof(0.42, 0.34, tip), 3)
    split_tips(locks, name, locks.V.bez(pts, 3), w, out)
    return pts


# ===== 後ろの束 =====
# {
#   "責務": {"back_clump": "背中の大きな束を1枚足す"},
#   "処理": ["服の外を通る背中の道筋を作る", "毛先を横へ流す", "束を足し、指定があれば遊び毛を1本添える"],
#   "引数": {"B": "髪の組み立て役", "name": "名前 (back で始めると服の外へ押し出される)", "st": "{u, end, w, spread, depth, wave, coil, drift, tip, wisp} の設定"},
#   "戻り値": []
# }
def back_clump(B, name, st):
    ctrl = F.back_path(B, st["u"], st["end"], st["spread"], st["depth"])
    # 下の方ほど横へ流す
    for k, p in enumerate(ctrl):
        f = max(0.0, k / (len(ctrl) - 1) - 0.4) / 0.6
        p.x += st.get("drift", 0.0) * f ** 2
    pts = clump(B, B.B, name, ctrl, st["w"], F.outward(B, 0.12, st["u"] * 3), st["wave"], st.get("coil"),
                st.get("tip", 3.2))
    # 指定があれば後れ毛を足す
    if st.get("wisp"):
        F.wisps(B, B.B, name, pts, st["w"] * 0.6, 1, st["wisp"])


# ===== 束を並べる =====
# {
#   "責務": {"back_clumps": "背中の大きな束を並べる"},
#   "処理": ["定義の順に1枚ずつ足す"],
#   "引数": {"B": "髪の組み立て役", "items": "back_clump の設定の一覧"},
#   "戻り値": []
# }
def back_clumps(B, items):
    for i, st in enumerate(items):
        back_clump(B, "back_clump%02d" % i, st)


# ===== 顔の横の束 =====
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
    # "clear" の点は体の前に出し、他は頭からの相対位置。s で左右を反転する
    ctrl = [B.clear_front(s * p[1], p[2], p[3], 0.022) if p[0] == "clear" else B.P(s * p[0], p[1], p[2])
            for p in st["pts"]]
    amp, cycles, phase = st.get("wave", (0.0, 1.0, 0.0))
    coil = st.get("coil")
    # 巻きの指定にも左右の向きを入れる。波の位相は左右でずらす
    coil = coil and coil[:3] + (s,)
    name = "%s_%s" % (st["name"], "r" if s > 0 else "l")
    clump(B, B.A, name, ctrl, st["w"], side_out(st.get("face", (0.35, 1.0, 0.1)), s),
          (amp, cycles, phase + (s < 0) * 1.1), coil, st.get("tip", 3.0))


# ===== 左右に並べる =====
# {
#   "責務": {"side_clumps": "顔の横の大きな束を左右に作る"},
#   "処理": ["定義ごとに左右へ写して足す (side があれば片側だけ)"],
#   "引数": {"B": "髪の組み立て役", "items": "side_clump の設定の一覧"},
#   "戻り値": []
# }
def side_clumps(B, items):
    for st in items:
        # side の指定があればその側だけ作る
        for s in (1, -1):
            if st.get("side", s) == s:
                side_clump(B, st, s)
