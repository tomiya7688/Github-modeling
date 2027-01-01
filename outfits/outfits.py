"""着せ替えの衣装セット。部品はコレクション "outfit_<キー>" にまとまり、体の骨に追従する。

    ctx = outfits.Ctx(vr_maid, arm, body, head)
    outfits.build_outfit("casual", ctx)                      # 作る (作成済みならそのまま返す)
    outfits.show("casual")                                   # ほかの衣装を隠す
    outfits.set_size(ctx, height=150, bust=1.2)              # vr_body の体型調整。服・柄・飾りも追従
    outfits.set_part("casual", ctx, "leg_L", pattern="check", color=(90,100,150))
    did = outfits.add_decor("casual", ctx, {"type": "star", "at": "chest", "side": "left"})

衣装はすべて templates/<キー>.py。置いた .py は自動で OUTFITS に加わる (docs/outfit_template.md)。
手作りのメッシュは outfits.fit_to_body(obj, ctx) で体に沿わせてウェイトを付ける。
"""

# ===== このファイルは入口。処理は責務ごとのファイルにあり、ここから読み込んで呼び出す =====
#   outfit_state.py        衣装の一覧などの共通の値。ほかの衣装ファイルが参照する。
#   outfit_context.py      素体の情報と、衣装を作る前後の下ごしらえ (姿勢を素に戻す、体型調整への登録)。
#   outfit_registry.py     templates/ の衣装を読み込んで一覧に登録する。
#   outfit_skirt_shape.py  スカートの形の判定と、組み立て時の丈・広がり・厚みの調整。ドロワーズの表示もここ。
#   outfit_build.py        衣装を組み立てる。
#   outfit_recolor.py      部位ごとの色柄と、飾りの追加・削除。
#   outfit_skirt.py        作った後のスカートの丈・広がり・厚みの変更。
#   outfit_cover.py        服の下に隠れる面を隠して突き抜けを防ぎ、衣装の表示を切り替える。
#   outfit_resize.py       体型を変えた時の追従と、服の合わせ直し。
#   outfit_base.py         素体に下着と服を着せる。

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]

import os
import sys

# 衣装のファイル同士は名前で読み込むので、このフォルダを先頭に置く
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ほかのファイルが outfits.T などの名前で使うので、部品もここから見えるようにする
import outfit_templates as T
import outfit_decor as D
import grounding

# 衣装の一覧などの共通の値。ほかの衣装ファイルが参照する。
from outfit_state import (ROOT, PREFIX, HEIGHT_RANGE, OUTFITS, _BUILDERS)
# 素体の情報と、衣装を作る前後の下ごしらえ (姿勢を素に戻す、体型調整への登録)。
from outfit_context import (Ctx, _ctx, _coll, _track, _plain, _restore, refresh_patterns)
# templates/ の衣装を読み込んで一覧に登録する。
from outfit_registry import (refresh)
# スカートの形の判定と、組み立て時の丈・広がり・厚みの調整。ドロワーズの表示もここ。
from outfit_skirt_shape import (is_fluffy, hide_drawers, _widen_skirt, _reshape_skirt, _adjust_skirt)
# 衣装を組み立てる。
from outfit_build import (_forget_dead_materials, _apply_parts_decor, build_outfit, combine)
# 部位ごとの色柄と、飾りの追加・削除。
from outfit_recolor import (list_parts, _edit, set_part, list_decor, add_decor, remove_decor)
# 作った後のスカートの丈・広がり・厚みの変更。
from outfit_skirt import (has_skirt, get_skirt, _rebuild_keeping, set_skirt, set_length)
# 服の下に隠れる面を隠して突き抜けを防ぎ、衣装の表示を切り替える。
from outfit_cover import (COVER, _cover_tree, update_cover, show)
# 体型を変えた時の追従と、服の合わせ直し。
from outfit_resize import (follow_underwear, set_size, _push_outside, fit_to_body)
# 素体に下着と服を着せる。
from outfit_base import (wear_base_inner, wear_base_outfit, hollow_under_inner, wear_base_set)

# 読み込んだ時点で templates を登録する
refresh()
