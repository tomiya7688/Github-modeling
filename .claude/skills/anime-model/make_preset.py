"""目標の VRM 1体から、顔・頭の要約値 (断面と曲線) だけを取り出して face_presets.json に書く。

    python3 -I .claude/skills/anime-model/make_preset.py
頂点と画像は書き出さない。頭の断面は平均用より細かく取る。
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path[:0] = [str(Path(str(ROOT)) / d) for d in ("tools", "legacy", "kit", "characters", "hair")]
import analyze_vrm as av  # noqa: E402

TARGETS = {"face1": "Victoria_Rubin", "face4": "Sendagaya_Shino"}
av.HEAD_T = [0, .008, .016, .025, .035, .045, .055, .07, .085, .1, .115, .13, .145, .16, .18, .2, .22, .24, .26, .28,
             .3, .32, .35, .38, .41, .45, .5, .56, .63, .70, .77, .84, .9, .95, .98]
av.FRONT_S = [0, .06, .12, .19, .26, .33, .4, .47, .54, .61, .68, .74, .8, .85, .89, .92, .945, .965, .985, 1.0]
KEYS = ("height_m", "head_h", "chin_u", "head_axis_f", "head_rad", "face_halfw", "face_front", "skull_back", "nose_t",
        "eye_cx", "eye_t", "eye_w", "eye_h", "eye_loop", "eye_loop_depth", "iris_cx", "iris_t", "iris_vis_w",
        "iris_vis_h", "ear_box", "line_cx", "line_halfw", "line_top", "line_bot", "brow_cx", "brow_halfw",
        "brow_top", "brow_bot", "mouth_w", "mouth_t")

out = {"HEAD_T": av.HEAD_T, "FRONT_S": av.FRONT_S, "targets": {}}
for tag, name in TARGETS.items():
    r = av.measure(ROOT / "bases" / f"{name}.vrm")
    d = {}
    for k in KEYS:
        a = np.array(r[k], float)
        if k in ("head_rad", "face_front", "skull_back"):
            a = av.fill_nan(a)
        elif a.ndim == 1 and np.isnan(a).any():
            i, bad = np.arange(len(a)), np.isnan(a)
            a[bad] = np.interp(i[bad], i[~bad], a[~bad])
        d[k] = np.round(a, 5).tolist()
    out["targets"][tag] = d
(ROOT / "legacy" / "face_presets.json").write_text(json.dumps(out), encoding="utf-8")
print("face_presets.json", list(out["targets"]))
