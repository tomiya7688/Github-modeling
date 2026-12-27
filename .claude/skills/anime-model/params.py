"""部位別の調整値を変えた素体を並べて描き、閉じていることを確かめる。

    blender -b -t 2 --factory-startup --python-exit-code 1 --python .claude/skills/anime-model/params.py -- <出力フォルダ>

params.png: 上段=正面, 下段=後ろ。左から 標準 / 肩 / 胸(アンダー小・トップ大) / くびれ / 腰と尻 / 腿 / 脛と足 / 頭と身長
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path[:0] = [str(Path(str(HERE.parents[2])) / d) for d in ("tools", "legacy", "kit", "characters", "hair")]
import gen_base as gb  # noqa: E402

spec = importlib.util.spec_from_file_location("cmp", HERE / "compare.py")
cmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cmp)

CASES = [{}, {"shoulder": 1.25}, {"under": 0.88, "top": 1.22}, {"waist": 0.8}, {"pelvis": 1.15, "hip": 1.25},
         {"thigh_top": 1.3, "thigh_knee": 1.2}, {"shin": 1.3, "foot": 1.3}, {"head": 1.15, "height": 1.45}]


def main():
    out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    base = {k: getattr(gb.P, k) for k in (*gb.P.PARTS, "height", "girth", "head")}
    views = {"body_front": gb.VIEWS["body_front"], "body_back": gb.VIEWS["body_back"]}
    with tempfile.TemporaryDirectory() as tmp:
        for i, case in enumerate(CASES):
            for k, v in {**base, **case}.items():
                setattr(gb.P, k, v)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            body, *_ = gb.build()
            print("CASE", case)
            gb.check(body)
            gb.render(tmp, str(i), base["height"], views=views, samples=6)  # 画角は固定して大きさを比べる
        cmp.stack([[Path(tmp) / f"{i}_{v}.png" for i in range(len(CASES))] for v in views], out / "params.png")


main()
