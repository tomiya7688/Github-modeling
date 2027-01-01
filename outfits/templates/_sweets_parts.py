# 桃色スイーツメイドだけで使う部品: 大きい衿、胸の大きいリボン、前立てと両脇のフリル、腰の帯の2列ボタン。ファイル名が _ で始まるので一覧には出ない。
#
# 【このファイルの地図】桃色スイーツメイドの部品
#   大きい衿   … collar_half (幅は collar_width)
#   胸の前立て … placket_band、placket_frill
#   ボタン     … surface_buttons
#   胸のリボン … chest_ribbon が呼び口 (中で chest_put、ribbon_tail、ribbon_loop)
#   P は _preset_parts.py、F は _five_parts.py。
import math
import os
import sys

from mathutils import Vector

import outfit_templates as T

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import _preset_parts as P
import _five_parts as F


# ===== 大きい衿 =====

# {
#   "責務": {"collar_width": "大きい衿の、前の中心からの位置ごとの幅を返す"},
#   "処理": ["前の合わせ目を細くする", "前寄りに衿先の張り出しを足す"],
#   "引数": {"u": "0 が前の中心、1 が後ろの中心"},
#   "戻り値": {"w": "幅 (m)"}
# }
def collar_width(u):
    # 前の中心は細く、u=0.17 の辺りが一番広い
    base = 0.050 * (0.30 + 0.70 * T.smooth01(u / 0.12))
    return base + 0.036 * math.exp(-((u - 0.17) / 0.10) ** 2)


# {
#   "責務": {"collar_half": "襟ぐりから身頃の上へ寝かせた大きい衿を片側作る"},
#   "処理": ["襟ぐりから外下へ広げる", "身頃の外へ浮かせる", "布を張る", "外の縁と内側の白い線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃", "s": "左右", "rgb": "衿の色", "edge": "縁の色", "line": "内側の線の色"},
#   "戻り値": []
# }
def collar_half(f, body, s, rgb, edge, line):
    # 身頃の最後の n 頂点を襟ぐりとして使う
    n = T.N
    neck = [v.co.copy() for v in body.data.vertices][-n:]
    lay = T.layer(f, [body])
    center = sum(neck, Vector()) / n
    # 付け根から外へ 9 段、首の半周分の点で作る
    flap = []
    for k in range(9):
        t = k / 8
        row = []
        for a in range(n // 2 + 1):
            u = a / (n // 2)
            # 首の点から外と下へ、幅の分だけ伸ばす
            p = neck[(s * a) % n]
            out = Vector((p.x, p.y - center.y, 0)).normalized()
            q = p + (out + Vector((0, 0, -0.75))).normalized() * (collar_width(u) * t)
            # 前の中心は左右が重ならないように中心線で止める
            q.x = s * max(q.x * s, 0.0008)
            # 付け根は襟ぐりの点のままにして、縁がぎざぎざにならないようにする
            row.append(lay(q, 0.0042 + 0.0016 * t) if t else p + Vector((0, 0, 0.003)))
        flap.append(row)
    # 布を張り、首の帯、外周の縁、内側の線を付ける
    f.grid("bigcollar", flap, P.cloth(f, "cotton", rgb), "torso", 0.0007, loop=False, part="collar")
    f.tube("bigcollar_neckband", flap[0], 0.0028, f.mat(rgb), "torso", part="collar")
    rim = [r[0] for r in flap] + flap[-1][1:]
    f.tube("bigcollar_edge", [lay(p, 0.0062) for p in rim], 0.0013, f.mat(edge), "torso", part="collar", line=0.0003)
    f.tube("bigcollar_line", [lay(p, 0.0068) for p in flap[6]], 0.0012, f.mat(line), "torso", part="collar",
           line=0.0)


# ===== 前立て =====

# {
#   "責務": {"placket_band": "胸の中央に重ねる前立ての帯を作る"},
#   "処理": ["胸の前面に沿う点を高さ順に取る", "帯を張る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃", "z0": "下端の基準の高さ", "z1": "上端の基準の高さ", "half": "半幅", "rgb": "色"},
#   "戻り値": []
# }
def placket_band(f, body, z0, z1, half, rgb):
    # 29 段、横 5 点の帯を表面に沿わせる
    rows = []
    for k in range(29):
        z = f.z(z1 + (z0 - z1) * k / 28)
        rows.append([F.C_front(f, body, half * i / 2, z, 0.0042) for i in range(-2, 3)])
    f.grid("placket", rows, P.cloth(f, "cotton", rgb), "torso", 0.0006, loop=False, part="body")


# {
#   "責務": {"placket_frill": "前立ての片側に、胸の丸みに沿うフリルを付ける"},
#   "処理": ["付け根の点を取る", "胸の表面に沿う外向きを測る", "フリルと付け根の線を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body": "身頃", "s": "左右", "z0": "下端", "z1": "上端", "half": "前立ての半幅", "width": "丈", "look": "(布の種類, 色, 縁の色)"},
#   "戻り値": []
# }
def placket_frill(f, body, s, z0, z1, half, width, look):
    # 付け根の線と、そこから width 外の点を取り、その向きへフリルを開く
    zs = [f.z(z1 + (z0 - z1) * k / 24) for k in range(25)]
    path = [F.C_front(f, body, s * half, z, 0.0062) for z in zs]
    tips = [F.C_front(f, body, s * (half + width), z, 0.0085) for z in zs]
    outs = [(q - p).normalized() for p, q in zip(path, tips)]
    P.W.ruffle(f, "placketfrill_%d" % (s + 1), path, outs, [Vector((0, 1, 0))] * len(path), width, 11, look, "torso",
               depth=0.20, part="trim", lobe=0.12)
    # 付け根に縫い目を重ねる
    P.trim(f, "placket_seam", [p + Vector((0, 0.0012, 0)) for p in path], 0.0012, look[2], "torso", part="trim")


# ===== ボタン =====

# {
#   "責務": {"surface_buttons": "服の表面の指定の位置に丸ボタンを並べる"},
#   "処理": ["前面の点を求める", "面の向きに合わせてボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "部品名", "ob": "付ける先", "xs": "左右位置の列", "zs": "基準の高さの列", "r": "半径", "rgb": "色", "part": "部品の分類", "gap": "浮き"},
#   "戻り値": []
# }
def surface_buttons(f, name, ob, xs, zs, r, rgb, part, gap):
    # x と z の組み合わせ全部に置く
    for x in xs:
        for z in zs:
            p = F.C_front(f, ob, x, f.z(z), gap)
            f.button(name, p, Vector((p.x * 3, p.y - f.cy, 0)), r, f.mat(rgb, gloss=0.8), "torso", part=part)


# ===== 胸のリボン =====

# {
#   "責務": {"chest_put": "胸の布の重なりの一番外へ点を載せる関数を返す"},
#   "処理": ["身頃と衿と前立てとフリルをまとめる", "左右の近くも測って一番前を使う"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"put": "(左右位置, 高さ, 浮き) を受けて点を返す関数"}
# }
def chest_put(f):
    # 身頃、襟、前立てなどの一番外に沿う関数
    lay = T.layer(f, P.objs(f, "body", "collar", "trim"))

    # {
    #   "責務": {"put": "指定の左右位置と高さの前面の点を返す"},
    #   "処理": ["左右3か所を前から測る", "一番前の値に浮きを足す"],
    #   "引数": {"x": "左右位置", "z": "この体の高さ", "gap": "浮き"},
    #   "戻り値": {"p": "点"}
    # }
    def put(x, z, gap):
        # 左右に少しずらした 3 点のうち、一番手前を使う
        y = max(lay(Vector((x + d, 0.3, z)), 0.0).y for d in (-0.007, 0.0, 0.007))
        return Vector((x, y + gap, z))

    return put


# {
#   "責務": {"ribbon_loop": "胸のリボンの、先へ広がる輪を片側作る"},
#   "処理": ["結び目から外へ広がる帯を布の上に張る", "先の近くに白い線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "put": "布の上へ載せる関数", "s": "左右", "z": "結び目の高さ", "rgb": "色", "line": "線の色"},
#   "戻り値": []
# }
def ribbon_loop(f, put, s, z, rgb, line):
    rows = []
    # 結び目から先へ 13 段。先ほど幅が広い
    for k in range(13):
        u = k / 12
        half = 0.0055 + 0.0185 * u ** 0.8
        row = []
        for i in range(9):
            v = i / 4 - 1
            # 先の中央を少しへこませ、ふくらみを付ける
            x = s * (0.004 + 0.054 * u - 0.004 * (1 - v * v) * u ** 6)
            puff = 0.006 * math.sin(math.pi * u) + 0.0016 * math.cos(v * 4.5) * (1 - u * 0.6)
            row.append(put(x, z + 0.004 * u + v * half, 0.0085 + puff))
        rows.append(row)
    # 布を張り、先の近くに白線を引く
    f.grid("chestribbon_loop", rows, f.mat(rgb), "torso", 0.0008, loop=False, part="other")
    f.tube("chestribbon_line", [p + Vector((0, 0.0012, 0)) for p in rows[-2][1:-1]], 0.0011, f.mat(line), "torso",
           part="other", line=0.0)


# {
#   "責務": {"ribbon_tail": "胸のリボンの、下へ開いて垂れる幅広の帯を片側作る"},
#   "処理": ["下へ広がる帯を布の上に張る", "先を波形に切る", "先の近くに白い線を通す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "put": "布の上へ載せる関数", "s": "左右", "z": "結び目の高さ", "length": "垂れの長さ", "rgb": "色", "line": "線の色"},
#   "戻り値": []
# }
def ribbon_tail(f, put, s, z, length, rgb, line):
    rows = []
    # 上から下へ 19 段。下ほど開いて広くなる
    for k in range(19):
        t = k / 18
        half = 0.0050 + 0.0100 * t ** 0.7
        row = []
        for i in range(9):
            v = i / 4 - 1
            # 裾に波を付ける
            wave = 0.004 * math.cos(v * 3 * math.pi) * t ** 8
            x = s * (0.005 + 0.030 * t ** 1.1) + v * half
            row.append(put(x, z - length * t - wave, 0.0115 + 0.0012 * math.sin(v * 3 + t * 5) * t))
        rows.append(row)
    # 布を張り、裾の近くに白線を引く
    f.grid("chestribbon_tail", rows, f.mat(rgb), "torso", 0.0008, loop=False, part="other")
    f.tube("chestribbon_line", [p + Vector((0, 0.0012, 0)) for p in rows[-3][1:-1]], 0.0011, f.mat(line), "torso",
           part="other", line=0.0)


# {
#   "責務": {"chest_ribbon": "衿の合わせ目に、白い線の入った大きいリボンを結ぶ"},
#   "処理": ["左右の輪と垂れを作る", "結び目を巻く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "z": "結び目の基準の高さ", "rgb": "色", "line": "線の色"},
#   "戻り値": []
# }
def chest_ribbon(f, z, rgb, line):
    # 左右の垂れを先に、その上に輪を作る
    put, zk = chest_put(f), f.z(z)
    for s in (1, -1):
        ribbon_tail(f, put, s, zk - 0.004, 0.125, rgb, line)
        ribbon_loop(f, put, s, zk, rgb, line)
    # 最後に中央の結び目
    knot = P.place(put(0.0, zk, 0.010), (0, 1, 0))
    P.bow_knot(f, "chestribbon", knot, 0.046, f.mat(rgb), "torso", "other", False)
