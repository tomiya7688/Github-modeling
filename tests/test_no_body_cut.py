# ===== このファイルの地図 =====
# 衣装を着せ外ししても体の形が変わらないことを確かめる。
# 素体ごとに: check_base (全衣装を着せ外し) と check_adjust (丈と体型の調整)
# 道具: snapshot, same, remove

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits", "hair",
        "legacy", "tests")) if p not in _sys.path]
# 衣装を着せても素体のメッシュを削らないことを確かめるテスト。
# bases の素体ごとに、全衣装を着せる → 覆いを更新する → 外す を行い、体の頂点数・面数・座標が変わらないことを調べる。
# 実行: blender -b --factory-startup -t 2 --python-exit-code 1 --python test_no_body_cut.py -- [素体名 ...]
# ===== 読み込みと引数 =====
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import vr_maid as V
import outfits

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# ===== 道具 =====
# {
#   "責務": { "snapshot": "体の形を記録する" },
#   "処理": ["頂点数・面数・頂点座標を取り出す"],
#   "引数": { "body": "体のオブジェクト" },
#   "戻り値": { "snap": "頂点数, 面数, 座標の配列" }
# }
def snapshot(body):
    co = np.empty(len(body.data.vertices) * 3, np.float32)
    body.data.vertices.foreach_get("co", co)
    return len(body.data.vertices), len(body.data.polygons), co


# {
#   "責務": { "same": "2 つの記録が同じか調べる" },
#   "処理": ["数を比べてから座標を比べる"],
#   "引数": { "a": "記録", "b": "記録" },
#   "戻り値": { "ok": "同じなら True" }
# }
def same(a, b):
    return a[:2] == b[:2] and np.array_equal(a[2], b[2])


# {
#   "責務": { "remove": "衣装のコレクションと中身を消す (外す)" },
#   "処理": ["中の物を消す", "コレクションを消して覆いを更新する"],
#   "引数": { "coll": "衣装のコレクション" },
#   "戻り値": {}
# }
def remove(coll):
    for o in list(coll.objects):
        bpy.data.objects.remove(o)
    bpy.data.collections.remove(coll)
    outfits.update_cover()


# ===== 全衣装の着せ外し =====
# {
#   "責務": { "check_base": "1 つの素体で全衣装を着せ外しする" },
#   "処理": ["素体を読み込んで下着を着せる", "衣装ごとに着せて外し前後を比べる"],
#   "引数": { "name": "bases の素体名" },
#   "戻り値": { "fails": "失敗した衣装と理由の一覧" }
# }
def check_base(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    V.MATS.clear()
    parts = V.import_vrm(name)
    arm, body = parts["Armature"], parts["Body"]
    V.add_underwear(arm, body)
    fails = []
    # 衣装ごとに、着る前・着用中・外した後の形を比べる
    for key in outfits.OUTFITS:
        before = snapshot(body)
        try:
            coll = outfits.build_outfit(key, outfits.Ctx(V, arm, body))
            outfits.update_cover()
            worn = snapshot(body)
            bad = [o.name for o in coll.objects if any(abs(o.matrix_basis[i][j] - (i == j)) > 1e-6
                                                        for i in range(4) for j in range(4))]
            remove(coll)
        except Exception as e:
            fails.append((key, "例外 %r" % e))
            continue
        after = snapshot(body)
        print("BODY %s %s 着る前 v=%d f=%d / 着用 v=%d f=%d / 外した後 v=%d f=%d"
              % ((name, key) + before[:2] + worn[:2] + after[:2]), flush=True)
        if not (same(before, worn) and same(before, after)):
            fails.append((key, "体が変わった"))
        if key == "chara_black" and bad:
            fails.append((key, "移動した物がある %s" % bad[:3]))
    return fails


# ===== 丈と体型の調整 =====
# {
#   "責務": { "check_adjust": "chara_black のスカート丈と体型の調整で体の数が変わらないことを調べる" },
#   "処理": ["着せてスカート丈を変える", "身長を変える", "外して比べる"],
#   "引数": { "name": "bases の素体名" },
#   "戻り値": { "fails": "失敗の一覧" }
# }
def check_adjust(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    V.MATS.clear()
    parts = V.import_vrm(name)
    arm, body = parts["Armature"], parts["Body"]
    V.add_underwear(arm, body)
    ctx = outfits.Ctx(V, arm, body)
    # 丈を長くした場合と短くした場合の裾の高さを比べる
    before = snapshot(body)
    coll = outfits.build_outfit("chara_black", ctx)
    hem = lambda: min(v.co.z for o in coll.objects if o.get("part") in ("skirt",
            "hem") for v in o.data.vertices)
    fails = []
    base = hem()
    if not outfits.set_skirt("chara_black", ctx, length=0.9):
        fails.append(("set_skirt", "スカートが無い扱い"))
    coll = bpy.data.collections["outfit_chara_black"]
    long = hem()
    outfits.set_skirt("chara_black", ctx, length=0.15)
    short = hem()
    print("SKIRT %s 裾の高さ 元=%.3f 長=%.3f 短=%.3f" % (name, base, long, short), flush=True)
    if not long < base < short:
        fails.append(("set_skirt", "丈が変わらない"))
    # 身長を変えると服の上端も上がることを確かめる
    top = lambda: max(v.co.z for o in coll.objects for v in o.data.vertices)
    t0 = top()
    outfits.set_size(ctx, height=180)
    t1 = top()
    print("SIZE %s 衣装の上端 %.3f -> %.3f" % (name, t0, t1), flush=True)
    if not t1 > t0 + 0.02:
        fails.append(("set_size", "服が追従しない"))
    if len(body.data.vertices) != before[0] or len(body.data.polygons) != before[1]:
        fails.append(("set_size", "体の数が変わった"))
    return fails


# ===== 実行 =====
# 指定が無ければ bases の全素体を調べ、失敗があれば終了コード 1
names = ARGS or sorted(os.path.splitext(f)[0] for f in os.listdir(os.path.join(HERE,
        "bases")) if f.endswith(".vrm"))
FAILS = []
for n in names:
    FAILS += [(n,) + f for f in check_base(n) + check_adjust(n)]
print("衣装の数", len(outfits.OUTFITS))
for f in FAILS:
    print("NG", *f)
print("FAILS", len(FAILS))
sys.exit(1 if FAILS else 0)
