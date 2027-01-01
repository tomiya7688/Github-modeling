# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   操作 (add_item など) → rebuild → outfits.build_outfit → build_design
#   build_design: _build_base → 体の部品 → 形の直し → 点と縁の部品 → _hand_over → 重ね順の直し
#
# [部品一覧の読み込み]
#   _load_module: 部品ファイルを読み込む
#   _add_variant: json の別設定を部品として足す
#   refresh_parts: outfit_parts/ を読み直して部品一覧を作る
#
# [設計の保存と取り出し]
#   design: 作成中の設計を返す
#   _store: 設計をシーンに記録する
#   _sync: 衣装側で変えた色柄・飾り・長さを設計へ写す
#   _item: ID の部品指定を返す
#   _new_id: 空いている部品 ID を返す
#
# [組み立ての道具]
#   _temp_fit: 別のコレクションに作るための Fit の写しを返す
#   _adopt_temp: 写しで作った部品を衣装へ移して片付ける
#   element_name: 衣装の接頭辞を除いた要素名を返す
#   _group_match: オブジェクトが分類の指定に当たるか調べる
#   _run_source: 別の衣装の型を実行して指定の部分を取り出す
#
# [土台の衣装と形の変形]
#   _build_base: 元にする衣装を作り、消す指定の分類を除く
#   _side_groups: 左右に分かれた部品を側ごとにまとめる
#   _limits: 体を覆う布が小さくなったり大きくずれたりしないように指定を丸める
#   _transform: 服の形の部品を移動・回転・拡大する
#   _mirror_copy: 部品の左右反転した写しを作る
#
# [部品を置く]
#   _context: 部品を作る関数に渡す情報をまとめる
#   _surface: 部品を置ける面を作る
#   head_weights: 頭に付ける部品の重みを返す
#   _bind_point: 置いた部品に真下の面の重みを付ける
#   _build_point: 表面の点に置く部品を作る
#   _build_body: 服の形の部品を作る
#   _build_borrow: ほかの衣装から取り出した部分を作る
#   _paint: 部品の色と柄を差し替える
#
# [設計全体の組み立て]
#   _build_item: 部品1件を種類に応じて作る
#   _stage: 部品を作る順番の段を返す
#   _edit_elements: 衣装の要素ごとの移動・拡大・削除・色を適用する
#   build_design: 設計どおりの衣装を作る (保存した衣装の build もこれ)
#   _hand_over: 色柄・飾り・長さ・裏地の指定を衣装の共通の仕組みへ渡す
#
# [作り直しと編集操作]
#   _register_draft: 作成中の衣装を組み立てられるように登録する
#   rebuild: 作成中の衣装を作り直して表示する
#   warnings: 直前の組み立ての警告を返す
#   show_draft: 作成中の衣装を着せて表示する
#   new_design: 設計を新しくする
#   set_design: 部品以外の指定 (形の直し、丈、長さ、裏地、消す分類) を変える
#   set_element: 衣装の要素を動かす・拡大する・消す・塗る
#
# [画面の位置から面を探す]
#   pick_targets: クリックや3Dカーソルで当てる対象のメッシュを集める
#   _base_coords: 面の3頂点の素の体型での座標を返す
#   surface_hit: 今の体型の点や光線を、素の体型の点と法線に直す
#   _anchor_at: 素の体型の点から置き場所の記録を作る
#   _anchor_for: 今の体型の3Dの点を置き場所の記録にする
#
# [部品の追加・変更・削除]
#   fix_layers: 衣装全体 (元の飾りも含む) の重ね順を直して数える
#   add_item: 部品を足して作り直す
#   update_item: 部品の指定を変えて作り直す
#   duplicate_item: 部品を複製する
#   remove_item: 部品を消す
#
# [保存と読み込み]
#   editor_data: 衣装キーがエディタで保存した物なら設計を返す
#   _key_for: 保存名からファイルのキーを決める
#   save: 作成中の衣装を名前を付けて templates/ に保存する
#   load: 衣装を読み込んで編集を始める
# ################################################################
# 衣装エディタの本体。部品一覧の読み込み、設計 (どの部品をどこに) の編集、組み立て、保存と再読込を行う。
# 画面は outfit_editor_ui.py。部品は outfit_parts/ に置く。
"""衣装を部品から作る。

    import outfit_editor as E
    E.new_design(ctx, base="maid")                      # 元の衣装 (省略可) から始める
    i = E.add_item(ctx, "heart", point=(0.05, 0.13, 1.2))  # 今の体の表面の点に置く
    E.update_item(ctx, i, scale=1.5, rot=20, mirror=True)
    E.set_design(ctx, shape={"neck": {"style": "v", "depth": 3}})
    E.save(ctx, "私の衣装")                               # templates/<キー>.py と .json
    E.load(ctx, "custom_1")

部品は outfit_parts/*.py (PARTS の一覧) と *.json (既存の部品の別設定) を置くと増える。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import copy
import glob
import importlib.util
import json
import math
import os
import re
import sys
import traceback
import types

import bpy
from mathutils import Vector
from mathutils.geometry import barycentric_transform

ROOT = os.path.dirname(os.path.abspath(__file__))
for _d in (ROOT, os.path.join(ROOT, "templates"), os.path.join(ROOT, "outfit_parts")):
    if _d not in sys.path:
        sys.path.append(_d)

import layers
import lining
import outfits as O
import outfit_decor as D
from outfit_variants import to_variant
import outfit_place as P
import outfit_shape as S
from outfit_neck_limit import neck_bottom

DRAFT = "custom_draft"          # 作成中の衣装のキー
DRAFT_NAME = "作成中の衣装"
PART_DIR = os.path.join(ROOT, "outfit_parts")
TEMPLATE_DIR = os.path.join(ROOT, "templates")
COVER = ("body", "skirt", "hem", "hip", "leg_R", "leg_L")      # 体を覆う布。小さくしたり大きく動かしたりさせない
EDGE_WORDS = ("edge", "pipe", "stitch")                         # 柄を付けない縁の部品
PARTS = {}


# ================================================================ 部品一覧の読み込み
# ---------------------------------------------------------------- 部品の一覧
# {
#   "責務": {"_load_module": "部品ファイルを読み込む"},
#   "処理": ["パスからモジュールを作る"],
#   "引数": {"path": "py ファイル"},
#   "戻り値": {"mod": "モジュール"}
# }
def _load_module(path):
    spec = importlib.util.spec_from_file_location("oe_part_" + os.path.basename(path)[:-3], path)
    # ファイル名ごとに別のモジュール名で読み込む
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# {
#   "責務": {"_add_variant": "json の別設定を部品として足す"},
#   "処理": ["元の部品を写して名前や値を上書きする"],
#   "引数": {"data": "json の1件 (key, name, base, params, color, color2, category)"},
#   "戻り値": []
# }
def _add_variant(data):
    # 元の部品の設定を写し、値と名前などだけを差し替える
    part = dict(PARTS[data["base"]], base=data["base"])
    part["params"] = dict(part.get("params", {}))
    for k, v in data.get("params", {}).items():
        label, _, lo, hi = part["params"][k]
        part["params"][k] = (label, v, lo, hi)
    part.update({k: data[k] for k in ("key", "name", "category", "color", "color2", "anchor")
                 if k in data})
    PARTS[part["key"]] = part


# {
#   "責務": {"refresh_parts": "outfit_parts/ を読み直して部品一覧を作る"},
#   "処理": ["py の PARTS を登録する", "json の別設定を登録する", "壊れたファイルは飛ばす"],
#   "引数": {},
#   "戻り値": {"PARTS": "{キー: 部品}"}
# }
def refresh_parts():
    PARTS.clear()
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    # 部品の .py を読む。_ で始まるファイルは部品にしない
    for path in sorted(glob.glob(os.path.join(PART_DIR, "*.py"))):
        if os.path.basename(path).startswith("_"):
            continue
        # 1 ファイルが壊れていても、残りの部品は読み込む
        try:
            for part in _load_module(path).PARTS:
                PARTS[part["key"]] = part
        except Exception:
            print("OUTFIT PART ERROR", path)
            traceback.print_exc()
    sys.dont_write_bytecode = old
    # 別設定は元の部品が全部そろってから足す
    for path in sorted(glob.glob(os.path.join(PART_DIR, "*.json"))):
        # "_" で始まる json は、部品の .py が自分で読む設定なので別設定として扱わない
        if os.path.basename(path).startswith("_"):
            continue
        # 1 ファイルに複数の別設定を並べて書ける
        try:
            with open(path, encoding="utf-8") as fh:
                # 項目の名前が品の表示名。"_" で始まる項目は説明
                for name, item in json.load(fh).items():
                    if not name.startswith("_"):
                        _add_variant(to_variant(name, item))
        except Exception:
            print("OUTFIT PART ERROR", path)
            traceback.print_exc()
    return PARTS


# ================================================================ 設計の保存と取り出し
# ---------------------------------------------------------------- 設計の記録
# {
#   "責務": {"design": "作成中の設計を返す"},
#   "処理": ["シーンの記録を読む"],
#   "引数": {},
#   "戻り値": {"design": "設計の辞書"}
# }
def design():
    text = bpy.context.scene.get("oe_design")
    # 保存が無ければ空の設計
    return json.loads(text) if text else {"name": DRAFT_NAME, "base": "", "items": [], "base_hide": []}


# {
#   "責務": {"_store": "設計をシーンに記録する"},
#   "処理": ["json にして書く"],
#   "引数": {"d": "設計の辞書"},
#   "戻り値": []
# }
def _store(d):
    # 設計は JSON 文字列にしてシーンに保存する (blend と一緒に残る)
    # 日本語はそのまま保存する
    bpy.context.scene["oe_design"] = json.dumps(d, ensure_ascii=False)


# {
#   "責務": {"_sync": "衣装側で変えた色柄・飾り・長さを設計へ写す"},
#   "処理": ["作成中の衣装のコレクションの記録を読む"],
#   "引数": {"d": "設計の辞書"},
#   "戻り値": {"d": "写した後の設計"}
# }
def _sync(d):
    # 作成中の衣装に後から加えた指定を、設計へ取り込む
    coll = bpy.data.collections.get(O.PREFIX + DRAFT)
    if coll and len(coll.objects):
        for k in ("parts", "decor", "adjust", "skirt"):
            if k in coll:
                d[k] = json.loads(coll[k])
    return d


# {
#   "責務": {"_item": "ID の部品指定を返す"},
#   "処理": ["一覧から探す"],
#   "引数": {"d": "設計", "iid": "部品の ID"},
#   "戻り値": {"item": "部品の指定"},
#   "エラー": {"KeyError": "ID が無い"}
# }
def _item(d, iid):
    # ID が一致する部品を探す
    for it in d["items"]:
        if it["id"] == iid:
            return it
    raise KeyError("その部品はありません: %s" % iid)


# {
#   "責務": {"_new_id": "空いている部品 ID を返す"},
#   "処理": ["番号を順に調べる"],
#   "引数": {"d": "設計"},
#   "戻り値": {"iid": "ID"}
# }
def _new_id(d):
    # 使われていない p 番号を探す
    used = {it["id"] for it in d["items"]}
    n = 1
    while "p%d" % n in used:
        n += 1
    return "p%d" % n


# ================================================================ 組み立ての道具
# ---------------------------------------------------------------- 組み立て
# {
#   "責務": {"_temp_fit": "別のコレクションに作るための Fit の写しを返す"},
#   "処理": ["体の測定はそのまま、入れ物と指定だけ分ける"],
#   "引数": {"f": "Fit", "prefix": "部品名の接頭辞"},
#   "戻り値": {"g": "写した Fit"}
# }
def _temp_fit(f, prefix):
    # Fit の写しを作り、作る物を一時コレクションに入れる。丈などの指定は引き継がない
    g = copy.copy(f)
    g.coll = bpy.data.collections.new("oe_tmp")
    bpy.context.scene.collection.children.link(g.coll)
    g.prefix, g.parts, g.decor = prefix, {}, []
    g.length = g.flare = g.thickness = None
    return g


# {
#   "責務": {"_adopt_temp": "写しで作った部品を衣装へ移して片付ける"},
#   "処理": ["残す部品を移して印を付ける", "他は消す"],
#   "引数": {"f": "Fit", "g": "写した Fit", "keep": "残すか判定する関数", "iid": "部品の ID"},
#   "戻り値": {"objs": "移したオブジェクト"}
# }
def _adopt_temp(f, g, keep, iid):
    out = []
    # 条件に合う物だけを衣装へ移して部品 ID を付け、残りは消す
    for o in list(g.coll.objects):
        if keep(o):
            f.adopt(o)
            o["oe_id"] = iid
            out.append(o)
        else:
            bpy.data.objects.remove(o)
    bpy.data.collections.remove(g.coll)
    return out


# {
#   "責務": {"element_name": "衣装の接頭辞を除いた要素名を返す"},
#   "処理": ["接頭辞を外す"],
#   "引数": {"o": "オブジェクト", "prefix": "衣装の接頭辞"},
#   "戻り値": {"name": "要素名"}
# }
def element_name(o, prefix):
    # 組み立て時の接頭辞を除いた名前を返す
    return o.name[len(prefix) + 1:] if o.name.startswith(prefix + "_") else o.name


# {
#   "責務": {"_group_match": "オブジェクトが分類の指定に当たるか調べる"},
#   "処理": ["部品の分類か名前の語で照らす"],
#   "引数": {"o": "オブジェクト", "words": "分類名や名前の語の列"},
#   "戻り値": {"hit": "当たれば True"}
# }
def _group_match(o, words):
    # 部品名かオブジェクト名に、指定の語が含まれるかを調べる
    part, name = o.get("part", "other"), o.name
    return any(D.part_matches(part, w) or ("_" + w) in name for w in words)


# {
#   "責務": {"_run_source": "別の衣装の型を実行して指定の部分を取り出す"},
#   "処理": ["写しに型を実行する", "型の色柄と飾りを当てる", "指定の分類だけ衣装へ移す"],
#   "引数": {"f": "Fit", "src": "衣装のキー", "words": "取り出す分類 (空なら全部)", "prefix": "接頭辞", "iid": "部品の ID"},
#   "戻り値": {"objs": "取り出したオブジェクト"},
#   "エラー": {"KeyError": "衣装が無いか、作成中の衣装を元にした"}
# }
def _run_source(f, src, words, prefix, iid):
    # 自分自身や無い衣装は元にできない
    if src == DRAFT or src not in O._BUILDERS:
        raise KeyError("元にできない衣装です: %s" % src)
    # 元の衣装を一時的に組み立て、色柄と飾りも付けてから必要な部分だけ取り出す
    g = _temp_fit(f, prefix)
    O._BUILDERS[src](g)
    for part, spec in g.parts.items():
        for o in g.coll.objects:
            if D.part_matches(o.get("part", "other"), part):
                D.apply_part(g, o, spec)
    for i, spec in enumerate(g.decor):
        D.add(g, spec, "%s_%d" % (iid, i))
    return _adopt_temp(f, g, lambda o: not words or _group_match(o, words), iid)


# ================================================================ 土台の衣装と形の変形
# {
#   "責務": {"_build_base": "元にする衣装を作り、消す指定の分類を除く"},
#   "処理": ["型を同じ Fit で実行する", "消す分類を除く"],
#   "引数": {"f": "Fit", "d": "設計"},
#   "戻り値": [],
#   "エラー": {"KeyError": "元にできない衣装"}
# }
def _build_base(f, d):
    src = d.get("base")
    if not src:
        return
    # 元の衣装を土台として作り、隠す指定の要素は消す
    if src == DRAFT or src not in O._BUILDERS:
        raise KeyError("元にできない衣装です: %s" % src)
    before = set(f.coll.objects)
    O._BUILDERS[src](f)
    hide = d.get("base_hide", [])
    for o in [o for o in f.coll.objects if o not in before]:
        if hide and _group_match(o, hide):
            bpy.data.objects.remove(o)


# {
#   "責務": {"_side_groups": "左右に分かれた部品を側ごとにまとめる"},
#   "処理": ["全頂点が片側にあるかで分ける"],
#   "引数": {"objs": "オブジェクトの列"},
#   "戻り値": {"groups": "(側, オブジェクトの列) の列"}
# }
def _side_groups(objs):
    # 右側だけ、左側だけ、中央をまたぐ物に分ける
    groups = {1: [], -1: [], 0: []}
    for o in objs:
        xs = [v.co.x for v in o.data.vertices]
        if xs:
            groups[1 if min(xs) > 0 else -1 if max(xs) < 0 else 0].append(o)
    return [(s, g) for s, g in groups.items() if g]


# {
#   "責務": {"_limits": "体を覆う布が小さくなったり大きくずれたりしないように指定を丸める"},
#   "処理": ["覆う布なら拡大と移動の範囲を狭める", "身頃の下げ幅は襟ぐりの下限を通す", "丸めたら警告する"],
#   "引数": {"f": "Fit", "objs": "オブジェクトの列", "item": "部品の指定", "warn": "警告の列"},
#   "戻り値": {"v": "(move, scale, width, height)"}
# }
def _limits(f, objs, item, warn):
    # 移動は cm、倍率は 1 が元の大きさ
    move, s = list(item.get("move", (0, 0, 0))), item.get("scale", 1.0)
    w, h = item.get("width", 1.0), item.get("height", 1.0)
    if not any(o.get("part", "other") in COVER for o in objs):
        return move, s, w, h
    # 体を覆う布は移動を ±4cm に制限する
    safe = [min(max(x, -4.0), 4.0) for x in move]
    bodies = [v.co.z for o in objs if o.get("part") == "body" for v in o.data.vertices
              if abs(v.co.x) < 0.012 and v.co.y > f.cy + 0.02]
    # 下へ動かす場合は、襟ぐりの下限も超えないようにする
    if bodies and safe[2] < 0:
        bottom, _, _ = neck_bottom(f, max(bodies), -safe[2])
        safe[2] = bottom - max(bodies)
        safe[2] *= 100
    new = (safe, max(s, 1.0), max(w, 1.0), max(h, 0.95))
    # 制限で値が変わったら知らせる
    if any(abs(a - b) > 0.01 for a, b in zip(safe, move)) or new[1:] != (s, w, h):
        warn.append("体を覆う布は、小さくする・大きく動かすことはできません (移動 ±4cm、拡大と幅は 1 以上、丈は 0.95 以上)")
    return new


# {
#   "責務": {"_transform": "服の形の部品を移動・回転・拡大する"},
#   "処理": ["側ごとの中心と上端を基準にする", "幅と丈と拡大を掛ける", "縦の軸で回して移動する"],
#   "引数": {"f": "Fit", "objs": "オブジェクトの列", "item": "指定 (move は 右, 前, 上 cm)", "warn": "警告の列"},
#   "戻り値": []
# }
def _transform(f, objs, item, warn):
    if not objs:
        return
    move, s, w, h = _limits(f, objs, item, warn)
    a = math.radians(item.get("rot", 0.0))
    # 何も指定が無ければ形を変えない
    if (list(move), s, w, h, a) == ([0, 0, 0], 1.0, 1.0, 1.0, 0.0):
        return
    for side, group in _side_groups(objs):
        # 左右別々に中心を求め、横の移動と回転は左右対称にする
        pts = [v.co for o in group for v in o.data.vertices]
        c = sum(pts, Vector()) / len(pts)
        pivot = Vector((c.x, c.y, max(p.z for p in pts)))       # 丈は上端を固定して伸ばす
        # 右側は指定どおり、左側は横の移動と回転を反転する
        shift = Vector((move[0] * (side or 1), move[1], move[2])) / 100
        b = a * (side or 1)
        for o in group:
            # 上端を原点にして拡大し、回転してから移動する
            for v in o.data.vertices:
                d = v.co - pivot
                d = Vector((d.x * w * s, d.y * w * s, d.z * h * s))
                if b:
                    d.x, d.y = d.x * math.cos(b) - d.y * math.sin(b), d.x * math.sin(
                        b) + d.y * math.cos(b)
                v.co = pivot + d + shift


# {
#   "責務": {"_mirror_copy": "部品の左右反転した写しを作る"},
#   "処理": ["メッシュを複製して x を反転し面の向きを戻す", "左右の骨の重みと分類を入れ替える"],
#   "引数": {"f": "Fit", "objs": "オブジェクトの列"},
#   "戻り値": {"copies": "写しの列"}
# }
def _mirror_copy(f, objs):
    # 名前の _R_ と _L_ を入れ替える
    swap = lambda n: n.replace("_R_", "_*_").replace("_L_", "_R_").replace("_*_", "_L_")
    out = []
    for o in objs:
        c = o.copy()
        c.data = o.data.copy()
        c.name = o.name + "_mirror"
        f.coll.objects.link(c)
        # x を裏返すと面の向きが反転するので、法線も反転する
        for v in c.data.vertices:
            v.co.x = -v.co.x
        c.data.flip_normals()
        # 一度仮の名前にしてから、左右の骨の重みを入れ替える
        names = [g.name for g in c.vertex_groups]
        for g in c.vertex_groups:
            g.name = "tmp%d" % g.index
        for g, name in zip(c.vertex_groups, names):
            g.name = swap(name)
        part = c.get("part", "other")
        if part[-2:] in ("_R", "_L"):
            # 部品名の左右も入れ替える
            c["part"] = part[:-2] + {"_R": "_L", "_L": "_R"}[part[-2:]]
        out.append(c)
    return out


# ================================================================ 部品を置く
# {
#   "責務": {"_context": "部品を作る関数に渡す情報をまとめる"},
#   "処理": ["既定値に部品の指定を重ねる"],
#   "引数": {"f": "作る先の Fit", "base": "衣装本体の Fit (縁や面を調べる先)", "part": "部品の定義", "item": "部品の指定"},
#   "戻り値": {"c": "f, base, p (数値), color, color2, item, place を持つ入れ物"}
# }
def _context(f, base, part, item):
    # 部品の既定値に、指定値を範囲内へ切り詰めて上書きする
    p = {k: v[1] for k, v in part.get("params", {}).items()}
    for k, v in item.get("params", {}).items():
        if k in p:
            _, _, lo, hi = part["params"][k]
            p[k] = min(max(v, lo), hi)
    # 部品を作る関数へ渡す情報をまとめる
    color = tuple(item.get("color") or part.get("color") or (238, 132, 172))
    color2 = tuple(item.get("color2") or part.get("color2") or (255, 255, 255))
    return types.SimpleNamespace(f=f, base=base, p=p, color=color, color2=color2, place=None, item=item)


# {
#   "責務": {"_surface": "部品を置ける面を作る"},
#   "処理": ["体と衣装の部品 (点で置いた物を除く) を集める", "頭に置くなら顔と髪も足す"],
#   "引数": {"f": "Fit", "target": "body か head"},
#   "戻り値": {"surf": "Surface"}
# }
def _surface(f, target):
    objs = [f.body] + [o for o in f.coll.objects if o.type == "MESH" and not o.get("oe_point")]
    # 頭に置く場合は顔と髪も対象に含める
    if target == "head":
        objs += [o for o in bpy.data.objects if o.type == "MESH" and o not in objs and (
            o.name == "Face" or o.name.startswith("Hair")
            or any(c.name.startswith("hair_") and not c.hide_render for c in o.users_collection))]
    return P.Surface(objs, f.body)


# {
#   "責務": {"head_weights": "頭に付ける部品の重みを返す"},
#   "処理": ["頭の骨だけにする"],
#   "引数": {"q": "点"},
#   "戻り値": {"w": "{骨名: 重み}"}
# }
def head_weights(q):
    # 頭に置く物は頭の骨だけに追従させる
    return {P.HEAD_BONE: 1.0}


# {
#   "責務": {"_bind_point": "置いた部品に真下の面の重みを付ける"},
#   "処理": ["沿わせる部品は頂点ごと、立体の飾りは置いた点の重みにして形を保つ"],
#   "引数": {"f": "Fit", "objs": "部品のオブジェクト", "surf": "面", "place": "置き場所", "conform": "面に沿わせるか", "target": "body か head"},
#   "戻り値": []
# }
def _bind_point(f, objs, surf, place, conform, target):
    # 沿わせない部品は、置いた点の重みを全体に使って形を保つ
    root = surf.weights(place.origin)
    for o in objs:
        o["oe_point"] = True
        if target == "head":
            fn = head_weights
        else:
            fn = surf.weights if conform else (lambda q: root)
        f.bind(o, fn)
        o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"_build_point": "表面の点に置く部品を作る"},
#   "処理": ["置き場所を読む", "局所座標で作る (左右対称なら反対側も)", "重みを付ける"],
#   "引数": {"f": "Fit", "part": "部品の定義", "item": "部品の指定", "surfs": "面の控え"},
#   "戻り値": []
# }
def _build_point(f, part, item, surfs):
    # 位置の指定が無ければ部品の既定の場所を使う
    anchor = item.get("anchor") or part["anchor"]
    item = dict(item, anchor=item.get("anchor"))
    target = anchor["target"]
    if target not in surfs:
        surfs[target] = _surface(f, target)
    surf, conform = surfs[target], part.get("conform", True)
    # 左右対称の指定なら、反転した側も作る
    for flip in (False, True) if item.get("mirror") else (False,):
        p, n = P.anchor_point(f, anchor, flip)
        hit = surf.outer(p, n, P.REACH if item.get("anchor") else 0.2)        # 既定の場所は遠くから探す
        # 一時コレクションに作ってから衣装へ移し、骨に追従させる
        g = _temp_fit(f, "%s_oe%s%s" % (f.prefix, item["id"], "m" if flip else ""))
        c = _context(g, f, part, item)
        c.anchor = dict(anchor, ref=[-anchor["ref"][0]] + anchor["ref"][1:]) if flip else anchor
        c.place = P.Place(surf, hit if hit is not None else p, n, item, conform, flip)
        if part.get("anchor2"):                             # 紐などの終点
            q, m = P.anchor_point(f, item.get("anchor2") or part["anchor2"], flip)
            end = surf.outer(q, m, P.REACH if item.get("anchor2") else 0.2)
            c.end = (end if end is not None else q, m)
        part["build"](c)
        _bind_point(f, _adopt_temp(f, g, lambda o: True, item["id"]), surf, c.place, conform, target)


# {
#   "責務": {"_build_body": "服の形の部品を作る"},
#   "処理": ["写しに作って必要な分類だけ移す", "移動・回転・拡大する", "左右対称の写しを作る"],
#   "引数": {"f": "Fit", "part": "部品の定義", "item": "部品の指定", "warn": "警告の列"},
#   "戻り値": []
# }
def _build_body(f, part, item, warn):
    # 体に着る部品を作り、残す要素だけを取り出す
    g = _temp_fit(f, "%s_oe%s" % (f.prefix, item["id"]))
    c = _context(g, f, part, item)
    part["build"](c)
    keep = part.get("keep", ())
    objs = _adopt_temp(f, g, lambda o: not keep or _group_match(o, keep), item["id"])
    # 部品の後処理、形の指定、左右反転の順にかける
    if part.get("after"):
        part["after"](c, objs)
    _transform(f, objs, item, warn)
    if item.get("mirror"):
        for o in _mirror_copy(f, objs):
            o["oe_id"] = item["id"]


# {
#   "責務": {"_build_borrow": "ほかの衣装から取り出した部分を作る"},
#   "処理": ["元の型から分類を取り出す", "移動・回転・拡大する", "左右対称の写しを作る"],
#   "引数": {"f": "Fit", "item": "部品の指定 (source, group)", "warn": "警告の列"},
#   "戻り値": []
# }
def _build_borrow(f, item, warn):
    # 他の衣装の一部を借りて作る
    words = [item["group"]] if item.get("group") else []
    objs = _run_source(f, item["source"], words, "%s_oe%s" % (f.prefix, item["id"]), item["id"])
    _transform(f, objs, item, warn)
    if item.get("mirror"):
        for o in _mirror_copy(f, objs):
            o["oe_id"] = item["id"]


# {
#   "責務": {"_paint": "部品の色と柄を差し替える"},
#   "処理": ["縁以外の部品に当てる"],
#   "引数": {"f": "Fit", "item": "部品の指定"},
#   "戻り値": []
# }
def _paint(f, item):
    pattern = item.get("pattern") or "plain"
    borrowed = item["part"] == "borrow"
    if pattern == "plain" and not (borrowed and item.get("color")):
        # 無地は部品の色のままにする。借りた部品の色指定だけは塗る
        return
    spec = {"pattern": pattern, "color": item.get("color") or PARTS.get(item["part"], {}).get("color"),
            "color2": item.get("color2") or (255, 255, 255), "scale": item.get("pattern_scale", 3.0)}
    # 縁の部品には柄を付けない
    for o in f.coll.objects:
        if o.get("oe_id") == item["id"] and not any(w in o.name for w in EDGE_WORDS):
            D.apply_part(f, o, spec)


# ================================================================ 設計全体の組み立て
# {
#   "責務": {"_build_item": "部品1件を種類に応じて作る"},
#   "処理": ["取り出し・点や縁・服の形で分ける", "色柄を当てる"],
#   "引数": {"f": "Fit", "item": "部品の指定", "surfs": "面の控え", "warn": "警告の列"},
#   "戻り値": [],
#   "エラー": {"KeyError": "知らない部品"}
# }
def _build_item(f, item, surfs, warn):
    if item["part"] == "borrow":
        _build_borrow(f, item, warn)
    else:
        part = PARTS[item["part"]]
        # 部品の種類で作り方を分ける
        if part["kind"] == "point":
            _build_point(f, part, item, surfs)
        else:
            _build_body(f, part, item, warn)
    key = PARTS[item["part"]].get("base", item["part"]) if item["part"] in PARTS else ""
    # 重ね順の目印を付けてから柄を塗る
    layers.tag_item([o for o in f.coll.objects if o.get("oe_id") == item["id"]], key,
                    item.get("layer", 0))
    _paint(f, item)


# {
#   "責務": {"_stage": "部品を作る順番の段を返す"},
#   "処理": ["服の形と取り出しは先、縁と点の部品は形の直しの後"],
#   "引数": {"item": "部品の指定"},
#   "戻り値": {"stage": "0 = 形の直しの前、1 = 後"}
# }
def _stage(item):
    # 点と縁の部品は後の段階にする
    return 1 if PARTS.get(item["part"], {}).get("kind") in ("point", "edge") else 0


# {
#   "責務": {"_edit_elements": "衣装の要素ごとの移動・拡大・削除・色を適用する"},
#   "処理": ["名前で要素を探す", "消すか、変形して色を変える"],
#   "引数": {"f": "Fit", "elements": "{要素名: 指定}", "warn": "警告の列"},
#   "戻り値": []
# }
def _edit_elements(f, elements, warn):
    if not elements:
        return
    for o in list(f.coll.objects):
        spec = elements.get(element_name(o, f.prefix))
        if not spec:
            continue
        # 要素ごとの指定: 消すか、移動や色を変える
        if spec.get("hide"):
            bpy.data.objects.remove(o)
            continue
        _transform(f, [o], spec, warn)
        if spec.get("color"):
            D.apply_part(f, o, {"color": spec["color"]})


# {
#   "責務": {"build_design": "設計どおりの衣装を作る (保存した衣装の build もこれ)"},
#   "処理": ["元の衣装と服の形の部品を作る", "形を直す", "要素ごとの指定を当てる", "縁と点の部品を作る", "色柄・飾り・長さ・裏地を渡す"],
#   "引数": {"f": "Fit", "d": "設計"},
#   "戻り値": {"warn": "下限で止めた事などの警告の列"}
# }
def build_design(f, d):
    if not PARTS:
        refresh_parts()
    warn, surfs = [], {}
    # 土台の衣装を作る
    _build_base(f, d)
    # 面に置く部品と縁の部品は、体の部品の後に作る
    items = sorted(d.get("items", []), key=_stage)
    for stage in (0, 1):
        for item in [it for it in items if _stage(it) == stage]:
            try:
                _build_item(f, item, surfs, warn)
            except Exception as e:               # 1 件壊れても他は作る
                warn.append("部品 %s を作れません: %s" % (item["id"], e))
                traceback.print_exc()
        if stage == 0:
            # 体の部品を作った直後に形の直しをかけ、その上に置く部品が沿うようにする
            S.apply(f, d.get("shape", {}), warn)
            if d.get("shape", {}).get("neck", {}).get("style") == "closed":
                _build_item(f, {"id": "neck", "part": "collar_stand"}, surfs, warn)
            _edit_elements(f, d.get("elements", {}), warn)
    # 作り終えたら、色柄・飾り・丈の指定を引き継ぐ
    _hand_over(f, d)
    # 重ね順の突き抜けを直し、服の厚みを付ける
    layers.enforce(f.arm, f.coll.objects)
    layers.thicken(f.coll.objects, d.get("thickness_mm", 0.0))
    f.coll["oe_warnings"] = json.dumps(warn, ensure_ascii=False)
    return warn


# {
#   "責務": {"_hand_over": "色柄・飾り・長さ・裏地の指定を衣装の共通の仕組みへ渡す"},
#   "処理": ["色柄と飾りは Fit へ、長さは衣装の記録へ", "裏地を付ける"],
#   "引数": {"f": "Fit", "d": "設計"},
#   "戻り値": []
# }
def _hand_over(f, d):
    if "parts" in d:
        # 設計に控えた指定を Fit とコレクションへ戻す
        f.parts = dict(d["parts"])
    if "decor" in d:
        f.decor = list(d["decor"].values())
    if d.get("adjust") and "adjust" not in f.coll:
        f.coll["adjust"] = json.dumps(d["adjust"])
    f.coll["du_lining"] = bool(d.get("lining"))
    lining.set_lining(f.coll, bool(d.get("lining")), f.cy)


# ================================================================ 作り直しと編集操作
# ---------------------------------------------------------------- 作成中の衣装
# {
#   "責務": {"_register_draft": "作成中の衣装を組み立てられるように登録する"},
#   "処理": ["outfits の表に足す"],
#   "引数": {},
#   "戻り値": []
# }
def _register_draft():
    O.OUTFITS[DRAFT] = DRAFT_NAME
    # 作成中の衣装を、通常の衣装一覧に登録する
    O._BUILDERS[DRAFT] = lambda f: build_design(f, design())


# {
#   "責務": {"rebuild": "作成中の衣装を作り直して表示する"},
#   "処理": ["丈と長さの記録を衣装へ書く", "作り直す", "この衣装だけ表示する", "設計へ写し戻す"],
#   "引数": {"ctx": "outfits.Ctx", "d": "設計"},
#   "戻り値": {"coll": "衣装のコレクション"}
# }
def rebuild(ctx, d):
    _store(d)
    _register_draft()
    coll = O._coll(DRAFT, create=True)
    # 長さやスカートの指定は組み立て中に読むので、先に入れる
    for k in ("adjust", "skirt"):
        coll[k] = json.dumps(d.get(k, {}))
    coll = O.build_outfit(DRAFT, ctx, rebuild=True)
    show_draft(ctx.arm)
    # 組み立て後の指定を設計に取り込み直す
    _store(_sync(d))
    return coll


# {
#   "責務": {"warnings": "直前の組み立ての警告を返す"},
#   "処理": ["衣装の記録を読む"],
#   "引数": {},
#   "戻り値": {"warn": "文の列"}
# }
def warnings():
    coll = bpy.data.collections.get(O.PREFIX + DRAFT)
    # 組み立てで出た注意の一覧
    return json.loads(coll.get("oe_warnings", "[]")) if coll else []


# {
#   "責務": {"show_draft": "作成中の衣装を着せて表示する"},
#   "処理": ["着せ替えの準備済みなら枠の選択を合わせる", "他は衣装だけ表示する"],
#   "引数": {"arm": "体の骨"},
#   "戻り値": []
# }
def show_draft(arm):
    du = sys.modules.get("dressup_ui")
    # GUI があればそれを通して切り替える
    if du and arm.get("du_ready"):
        du.set_outfit(arm, DRAFT)
    else:
        O.show(DRAFT)


# {
#   "責務": {"new_design": "設計を新しくする"},
#   "処理": ["前の記録を消す", "元の衣装を記録して作る"],
#   "引数": {"ctx": "outfits.Ctx", "base": "元にする衣装のキー (空なら何も無し)", "hide": "元から消す分類の列"},
#   "戻り値": {"d": "設計"}
# }
def new_design(ctx, base="", hide=()):
    refresh_parts()
    coll = bpy.data.collections.get(O.PREFIX + DRAFT)
    if coll:
        # 前の下書きの指定と物を消してから、空の設計で作る
        for k in ("parts", "decor", "adjust", "skirt"):
            coll.pop(k, None)
        for o in list(coll.objects):
            bpy.data.objects.remove(o)
    rebuild(ctx, {"name": DRAFT_NAME, "base": base, "items": [], "base_hide": list(hide)})
    return design()


# {
#   "責務": {"set_design": "部品以外の指定 (形の直し、丈、長さ、裏地、消す分類) を変える"},
#   "処理": ["指定を差し替えて作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "changes": "shape / skirt / adjust / lining / base_hide の値"},
#   "戻り値": {"warn": "警告の列"}
# }
def set_design(ctx, **changes):
    d = _sync(design())
    # 指定した項目だけを置き換えて作り直す
    d.update(changes)
    rebuild(ctx, d)
    return warnings()


# {
#   "責務": {"set_element": "衣装の要素を動かす・拡大する・消す・塗る"},
#   "処理": ["指定を重ねる (None なら元に戻す)", "作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "name": "要素名", "spec": "指定の辞書。None で元に戻す"},
#   "戻り値": {"warn": "警告の列"}
# }
def set_element(ctx, name, spec):
    d = _sync(design())
    # spec が None なら、その要素の指定を取り消す
    elements = d.setdefault("elements", {})
    if spec is None:
        elements.pop(name, None)
    else:
        elements[name] = dict(elements.get(name, {}), **spec)
    rebuild(ctx, d)
    return warnings()


# ================================================================ 画面の位置から面を探す
# ---------------------------------------------------------------- クリックした点
# {
#   "責務": {"pick_targets": "クリックや3Dカーソルで当てる対象のメッシュを集める"},
#   "処理": ["見えている体・顔・髪・衣装を集め、点の部品は除く"],
#   "引数": {},
#   "戻り値": {"objs": "メッシュの列"}
# }
def pick_targets():
    out = []
    # 画面に見えている体・顔・髪・衣装を、クリックの対象にする
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.hide_get() or o.hide_viewport or o.get("oe_point"):
            continue
        # 隠しているコレクションの物は除く
        # 隠れているコレクションは対象外
        colls = o.users_collection
        if any(c.hide_viewport for c in colls):
            continue
        if o.name in ("Body", "Face") or o.name.startswith("Hair") or any(
                c.name.startswith(("outfit_", "hair_")) for c in colls):
            out.append(o)
    return out


# {
#   "責務": {"_base_coords": "面の3頂点の素の体型での座標を返す"},
#   "処理": ["vrb_base があれば使う"],
#   "引数": {"o": "メッシュ", "ids": "頂点番号"},
#   "戻り値": {"co": "3点"}
# }
def _base_coords(o, ids):
    # 基準の座標の属性があればそれを使う
    at = o.data.attributes.get("vrb_base")
    return [Vector(at.data[i].vector) if at else o.matrix_world @ o.data.vertices[i].co for i in ids]
# 体型調整中は、基準の体の座標 (vrb_base) を使う


# {
#   "責務": {"surface_hit": "今の体型の点や光線を、素の体型の点と法線に直す"},
#   "処理": ["光線か最寄りで面を探す", "同じ面の素の座標へ重心座標で移す", "首より上と髪は頭にする"],
#   "引数": {"point": "3D の点 (最寄りの面を使う)", "ray": "(始点, 向き)"},
#   "戻り値": {"hit": "(素の点, 素の法線, body か head)。当たらなければ None"}
# }
def surface_hit(point=None, ray=None):
    body = bpy.data.objects["Body"]
    surf = P.Surface(pick_targets(), body)
    if surf.tree is None:
        return None
    # 光線があればその先を、無ければ点に一番近い面を探す
    if ray:
        loc, _, idx, _ = surf.tree.ray_cast(Vector(ray[0]), Vector(ray[1]).normalized())
    else:
        loc, _, idx, _ = surf.tree.find_nearest(Vector(point))
    if loc is None:
        return None
    o, ids = surf.src[idx]
    # 今の形で当たった点を、基準の形の同じ三角形上の点へ写す
    now = [surf.co[i] for i in surf.tris[idx]]
    base = _base_coords(o, ids)
    p = barycentric_transform(loc, *now, *base)
    n = (base[1] - base[0]).cross(base[2] - base[0]).normalized()
    want = -Vector(ray[1]) if ray else Vector(point) - loc
    # 法線は、見ている側 (または指定点の側) を向ける
    if want.length > 1e-6 and (now[1] - now[0]).cross(now[2] - now[0]).dot(want) < 0:
        n = -n
    # 髪や顔、首より上は頭の座標で記録する
    hair = o.name.startswith("Hair") or o.name == "Face" or any(c.name.startswith("hair_")
        for c in o.users_collection)
    neck = body.parent.data.bones["J_Bip_C_Head"].head_local.z
    return p, n, "head" if hair or now[0].z > neck else "body"


# {
#   "責務": {"_anchor_at": "素の体型の点から置き場所の記録を作る"},
#   "処理": ["素の体型で寸法を測って変換する"],
#   "引数": {"ctx": "outfits.Ctx", "hit": "(点, 法線, body か head)"},
#   "戻り値": {"anchor": "記録"}
# }
def _anchor_at(ctx, hit):
    ctx = O._ctx(ctx)
    # 記録は基準の体型で行うので、一度体型を戻す
    saved = O._plain(ctx.arm)
    try:
        f = O.T.Fit(ctx.V, ctx.arm, ctx.body, O._coll(DRAFT, create=True), DRAFT)
        return P.anchor_from_base(f, *hit)
    finally:
        O._restore(ctx.arm, saved)


# {
#   "責務": {"_anchor_for": "今の体型の3Dの点を置き場所の記録にする"},
#   "処理": ["面を探して記録に直す"],
#   "引数": {"ctx": "outfits.Ctx", "point": "点"},
#   "戻り値": {"anchor": "記録"},
#   "エラー": {"ValueError": "近くに面が無い"}
# }
def _anchor_for(ctx, point):
    # 点に一番近い面を記録する
    hit = surface_hit(point)
    if hit is None:
        raise ValueError("その位置には面がありません")
    return _anchor_at(ctx, hit)


# ================================================================ 部品の追加・変更・削除
# ---------------------------------------------------------------- 重ね順
# {
#   "責務": {"fix_layers": "衣装全体 (元の飾りも含む) の重ね順を直して数える"},
#   "処理": ["重ね順を直す", "突き抜けと厚みを数える"],
#   "引数": {"arm": "体の骨", "key": "衣装のキー"},
#   "戻り値": {"moved": "動かした頂点数", "violations": "層ごとの突き抜け", "thickness": "二重面と厚みの数"}
# }
def fix_layers(arm, key=DRAFT):
    # 突き抜けを直してから、残りの数と厚みを返す
    objs = bpy.data.collections[O.PREFIX + key].objects
    moved = layers.enforce(arm, objs)
    return moved, layers.violations(arm, objs), layers.thickness_report(objs)


# ---------------------------------------------------------------- 部品の編集
# {
#   "責務": {"add_item": "部品を足して作り直す"},
#   "処理": ["置き場所を記録する", "指定を足す", "作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "key": "部品のキー (borrow は source と group を指定)", "point": "今の体の表面の点", "ray": "(始点, 向き)", "spec": "色や拡大などの指定"},
#   "戻り値": {"iid": "部品の ID"},
#   "エラー": {"KeyError": "知らない部品", "ValueError": "点の近くに面が無い"}
# }
def add_item(ctx, key, point=None, ray=None, point2=None, **spec):
    if not PARTS:
        refresh_parts()
    if key != "borrow" and key not in PARTS:
        raise KeyError("部品がありません: %s" % key)
    d = _sync(design())
    item = dict(spec, id=_new_id(d), part=key)
    # 点に置く部品は、クリック位置を anchor として記録する
    if (point is not None or ray is not None) and key != "borrow" and PARTS[key]["kind"] == "point":
        hit = surface_hit(point, ray)
        # 点に置く部品は、面が見つからなければエラー
        # 面の上の位置を、体型に左右されない記録にする
        if hit is None:
            raise ValueError("その位置には面がありません")
        item["anchor"] = _anchor_at(ctx, hit)
    if point2 is not None:
        item["anchor2"] = _anchor_for(ctx, point2)
    d["items"].append(item)
    rebuild(ctx, d)
    return item["id"]


# {
#   "責務": {"update_item": "部品の指定を変えて作り直す"},
#   "処理": ["指定を重ねる", "点の指定があれば置き直す", "作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "iid": "部品の ID", "point": "置き直す点", "ray": "置き直す光線", "spec": "変える指定"},
#   "戻り値": [],
#   "エラー": {"ValueError": "置き直す点の近くに面が無い"}
# }
def update_item(ctx, iid, point=None, ray=None, point2=None, **spec):
    # 終点のある部品 (ひもなど) の 2 点目
    d = _sync(design())
    item = _item(d, iid)
    # 指定した項目だけを部品の指定に上書きする
    item.update(spec)
    if point2 is not None:
        item["anchor2"] = _anchor_for(ctx, point2)
    if point is not None or ray is not None:
        hit = surface_hit(point, ray)
        if hit is None:
            raise ValueError("その位置には面がありません")
        item["anchor"] = _anchor_at(ctx, hit)
        item["move"] = [0, 0, 0]
    rebuild(ctx, d)
# 置き直したら、それまでの移動量は消す


# {
#   "責務": {"duplicate_item": "部品を複製する"},
#   "処理": ["指定を写して少しずらす", "作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "iid": "部品の ID"},
#   "戻り値": {"iid": "複製の ID"}
# }
def duplicate_item(ctx, iid):
    d = _sync(design())
    item = copy.deepcopy(_item(d, iid))
    item["id"] = _new_id(d)
    move = list(item.get("move", (0, 0, 0)))
    # 複製は横へ 3cm ずらす
    move[0] += 3.0
    item["move"] = move
    d["items"].append(item)
    rebuild(ctx, d)
    return item["id"]


# {
#   "責務": {"remove_item": "部品を消す"},
#   "処理": ["指定を除いて作り直す"],
#   "引数": {"ctx": "outfits.Ctx", "iid": "部品の ID"},
#   "戻り値": []
# }
def remove_item(ctx, iid):
    d = _sync(design())
    # 一覧から外して作り直す
    d["items"].remove(_item(d, iid))
    rebuild(ctx, d)


# ================================================================ 保存と読み込み
# ---------------------------------------------------------------- 保存と再読込
# {
#   "責務": {"editor_data": "衣装キーがエディタで保存した物なら設計を返す"},
#   "処理": ["templates の json を読む"],
#   "引数": {"key": "衣装のキー"},
#   "戻り値": {"data": "設計。違えば None"}
# }
def editor_data(key):
    path = os.path.join(TEMPLATE_DIR, key + ".json")
    # 同名の json が無ければ、エディタの衣装ではない
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data if data.get("editor") else None


# {
#   "責務": {"_key_for": "保存名からファイルのキーを決める"},
#   "処理": ["同じ名前の保存があれば上書きする", "英数字の名前はそのまま、他は通し番号にする", "他の衣装とは重ねない"],
#   "引数": {"name": "衣装の名前"},
#   "戻り値": {"key": "キー"}
# }
def _key_for(name):
    for path in glob.glob(os.path.join(TEMPLATE_DIR, "*.json")):
        key = os.path.basename(path)[:-5]
        data = editor_data(key)
        if data and data.get("name") == name:
            return key
    # 新しい名前は英数字のファイル名にし、使えなければ custom_N にする
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_").lower()
    if slug and slug != DRAFT and not os.path.exists(os.path.join(TEMPLATE_DIR, slug + ".py")):
        return slug
    n = 1
    while os.path.exists(os.path.join(TEMPLATE_DIR, "custom_%d.py" % n)):
        n += 1
    return "custom_%d" % n


STUB = '''# 衣装エディタで保存した衣装。中身は同じ名前の .json。
import json
import os

import outfit_editor

NAME = %r
ORDER = 500


# {
#   "責務": {"build": "保存した設計どおりに衣装を作る"},
#   "処理": ["json を読んで組み立てる"],
#   "引数": {"f": "体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    with open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", encoding="utf-8") as fh:
        outfit_editor.build_design(f, json.load(fh))
'''


# {
#   "責務": {"save": "作成中の衣装を名前を付けて templates/ に保存する"},
#   "処理": ["衣装側の指定を写す", "元が自分自身なら拒む", "json と読み込み用の py を書く", "一覧を読み直す"],
#   "引数": {"name": "衣装の名前"},
#   "戻り値": {"key": "保存したキー"},
#   "エラー": {"ValueError": "名前が空か、保存先を元にしている"}
# }
def save(name):
    name = name.strip()
    if not name:
        raise ValueError("名前を入力してください")
    d = _sync(design())
    key = _key_for(name)
    # 元にした衣装を上書きすると、自分を土台にして壊れるので止める
    if d.get("base") == key or any(it.get("source") == key for it in d["items"]):
        raise ValueError("元にした衣装と同じ名前では保存できません。別の名前にしてください")
    data = dict(d, editor=1, name=name)
    # 設計の JSON と、読み込み用の .py を書き出す
    with open(os.path.join(TEMPLATE_DIR, key + ".json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(TEMPLATE_DIR, key + ".py"), "w", encoding="utf-8") as fh:
        fh.write(STUB % name)
    O.refresh()
    _register_draft()
    stale = bpy.data.collections.get(O.PREFIX + key)
    if stale:                                   # 上書きした時は古い組み立てを捨てる
        for o in list(stale.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(stale)
    _store(data)
    return key


# {
#   "責務": {"load": "衣装を読み込んで編集を始める"},
#   "処理": ["エディタの保存ならその設計を使う", "他の衣装はそれを元にする"],
#   "引数": {"ctx": "outfits.Ctx", "key": "衣装のキー"},
#   "戻り値": {"d": "設計"}
# }
def load(ctx, key):
    O.refresh()
    refresh_parts()
    data = editor_data(key)
    # エディタ製でない衣装は、土台にして新しい設計を始める
    if data is None:
        return new_design(ctx, base=key)
    rebuild(ctx, data)
    return design()
