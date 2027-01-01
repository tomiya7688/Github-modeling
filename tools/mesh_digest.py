# ===== このファイルの地図 =====
# 開いている .blend のメッシュの要約 (digest) をファイルに書き出す道具。

# {
#   "責務": { "mesh_digest": "開いている .blend の形状を要約し、分割前後で同じモデルかを比べる" }
# }
# 使い方: blender -b model.blend --python tools/mesh_digest.py -- 出力.txt   (2つの出力を diff する)
# ===== 読み込み =====
import sys

import bpy


# ===== 要約を作る =====
# {
#   "責務": { "digest": "全メッシュの名前・頂点数・面数・座標の合計・マテリアル名を行にする" },
#   "処理": ["オブジェクトを名前順に並べる", "メッシュごとに数値を丸めて1行にする"],
#   "引数": {},
#   "戻り値": { "lines": "オブジェクトごとの要約の一覧" }
# }
def digest():
    lines = []
    # 名前順に並べて、実行ごとに順番が変わらないようにする
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        if o.type != "MESH":
            continue
        co = [o.matrix_world @ v.co for v in o.data.vertices]
        total = [round(sum(c[i] for c in co), 3) for i in range(3)]
        mats = [m.name for m in o.data.materials if m]
        lines.append(f"{o.name} v={len(co)} f={len(o.data.polygons)} sum={total} mat={mats} hide={o.hide_render}")
    return lines


# ===== 実行 =====
if __name__ == "__main__":
    out = sys.argv[sys.argv.index("--") + 1]
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(digest()) + "\n")
