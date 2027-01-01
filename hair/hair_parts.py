# 前髪と横髪の型を parts.json から読む。後ろ髪は maid_hair.py の型。
#
# ===== このファイルの地図 =====
# BANGS / FRAME / SIDES: 房の定義 (maid_hair とキャラ側が使う形)
# bangs: 前髪の型を作る / sides: 横髪の型を作る / auto_side: 後ろ髪に合う横髪
import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts.json"), encoding="utf-8") as _f:
    CFG = json.load(_f)
# 後ろ髪の型のおすすめに任せる時の名前
AUTO = "おまかせ"


# {
#   "責務": {"_strand": "横の房の設定を、房を作る側の形にする"},
#   "処理": ["キー名と「体の前」の点を置き換える"],
#   "引数": {"item": "parts.json の1房"},
#   "戻り値": {"strand": "name, w, th, prof, pts の辞書"}
# }
def _strand(item):
    pts = [("clear", *p["体の前"]) if isinstance(p, dict) else tuple(p) for p in item["点"]]
    strand = {"name": item["名前"], "w": item["幅"], "th": item["厚み"], "prof": tuple(item["太り方"]), "pts": pts}
    if item.get("顔に沿う"):
        strand["face"] = "head"
    if "体とのすき間" in item:
        strand["gap"] = item["体とのすき間"]
    return strand


BANGS = [(b["名前"], b["根元の左右"], [tuple(p) for p in b["点"]], b["幅"], b["浮き"]) for b in CFG["前髪の房"]]
FRAME = [_strand(i) for i in CFG["顔まわりの房"]]
SIDES = [_strand(i) for i in CFG["長い横の房"]]


# {
#   "責務": {"bangs": "前髪の型を作る"},
#   "処理": ["標準の房を、型の数値で流す・開ける・切りそろえる"],
#   "引数": {"name": "型の名前", "base": "元にする房の一覧"},
#   "戻り値": {"locks": "房の一覧"}
# }
def bangs(name, base):
    rule = CFG["前髪"][name]
    out = []
    for lock, rx, pts, w, lift in base:
        n = len(pts)
        # 房がどちら側にあるかは、根元の左右で決める
        side = 1.0 if rx >= 0 else -1.0
        top, end = pts[0][1], pts[-1][1]
        new = []
        for i, (x, z) in enumerate(pts):
            t = i / (n - 1)
            x += rule.get("横へ流す", 0.0) * t * t
            # 分け目は、毛先ほど根元の側へ寄せて中央を空ける
            if "中央を開ける" in rule:
                x += (side * (abs(x) + rule["中央を開ける"]) - x) * t
            # 毛先をそろえる型は、根元を動かさずに高さの縮尺を合わせる
            if "毛先の高さ" in rule and top > end:
                z = top + (z - top) * (top - rule["毛先の高さ"]) / (top - end)
            new.append((x, z))
        out.append((lock, rx, new, w, lift))
    return out


# {
#   "責務": {"sides": "横髪の型を作る"},
#   "処理": ["型に書かれた房の一覧を集める (名前:数 は先頭からその数)"],
#   "引数": {"name": "型の名前", "frame": "顔まわりの房", "long": "長い横の房"},
#   "戻り値": {"strands": "房の一覧"}
# }
def sides(name, frame, long):
    lists = {"顔まわりの房": frame, "長い横の房": long}
    out = []
    for item in CFG["横髪"][name]:
        key, _, count = item.partition(":")
        out += lists[key][:int(count)] if count else lists[key]
    return out


# {
#   "責務": {"choose": "髪型の定義の前髪と横髪を、選んだ型に差し替える"},
#   "処理": ["指定が無い・おまかせ なら後ろ髪の型のまま"],
#   "引数": {"style": "髪型の定義", "front": "前髪の型", "side": "横髪の型", "lists": "(前髪, 顔まわり, 長い横) の房"},
#   "戻り値": {"style": "差し替えた定義"}
# }
def choose(style, front, side, lists):
    base, frame, long = lists
    if front and front != AUTO:
        style["bangs"] = bangs(front, base)
    if side and side != AUTO:
        style["strands"] = sides(side, frame, long)
    return style
