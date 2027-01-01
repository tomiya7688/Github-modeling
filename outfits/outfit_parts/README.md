# 部品の足し方 (outfit_parts/)

このフォルダにファイルを足すだけで、衣装エディタの部品一覧に出ます (「部品一覧を更新」または再起動)。
名前が `_` で始まるファイルは部品として読みません。

## Python の部品 (`xxx.py`)

```python
from _oe_common import *          # part, CHEST / WAIST / SKIRT / HAIR, sheet, flat, tube_uv, cloth_of, heart_outline ...

def my_part(c):                   # 作る関数。引数は1つ
    r = c.p["size"] / 200         # 調整値
    flat(c, "name", ellipse(0, 0, r, r), c.color)

PARTS = [
    part("key", "表示名", "分類", my_part, "point",
         {"size": ("大きさ cm", 3.0, 0.5, 10.0)},          # 調整値 {名前: (表示名, 既定, 最小, 最大)}
         color=(250, 214, 100), color2=(255, 255, 255), anchor=CHEST),
]
```

- kind: `point` = 好きな点に置く / `body` = 体に合わせて作る服 / `edge` = 服の縁に沿う。
- `c` の中身: `c.f` (outfit_templates.Fit。grid / tube / frill / button / mat が使える), `c.p` (調整値), `c.color`, `c.color2`,
  `c.item` (置いた指定), `c.base` (衣装本体の Fit), `c.anchor` (置き場所の記録),
  `c.place` (kind=point のみ。`c.place.put(u, v, w)` = 右・上・浮き (m) → 世界座標。移動・回転・大きさ・面への沿わせ込み。
  `c.place.origin / n / u / v`, `c.place.surf` は下の面)。
- 任意の指定: `anchor` (既定の置き場所 `{"target": "body"/"head", "ref": [x,y,z], "normal": [..]}`)、
  `anchor2` (終点。`c.end` に (点, 法線))、`conform=False` (面に沿わせず平面のまま)。
- 布は1枚の面で作ること (厚み付けをしない)。面からの浮きは 0.5〜1mm。
- 重ね順は `layers.json` の `items` にキーを書くと指定できる (書かなければ分類 `part=` から決まる)。

## 名前や色を一覧表に分ける (`_xxx.json`)

このフォルダの部品は、名前・分類・色・調整の範囲を `_xxx.json` に、作る処理を `xxx.py` に分けています。
色や名前を変えるだけなら `_xxx.json` だけを直せば済みます。

- 項目の名前がそのまま画面の表示名。`作り` が `.py` の `BUILDERS` の名前。
- `置き方` は `体` (省略時) / `点` / `縁`。`置き場所`・`終点` は `胸` `腰` `スカート` `髪` か、`{"対象": "体", "位置": [...], "向き": [...]}`。
- `調整` は `[表示名, 初めの値, 最小, 最大]`。日本語の項目名と `c.p` の名前の対応は `.py` の `PARAM_KEYS`。
- 同じ調整を何度も使う時は `_共通の調整` に組を作り、`調整の組` で呼ぶ。`初めの値` で違う所だけ変える。
- `.py` 側は `PARTS = parts_from_settings("xxx", BUILDERS, PARAM_KEYS)`。

## 初期値だけ違う部品 (`xxx.json`、名前が `_` で始まらないもの)

```json
{
  "_説明": "ファイルの説明",

  "新しい品の名前": {
    "分類": "髪飾り",
    "作り": "帯",
    "調整": {"場所": 4, "幅": 2.4},
    "色": [96, 130, 220],
    "置き場所": {"対象": "頭", "位置": [0, 0.1, 0.12], "向き": [0, 1, 0]}
  }
}
```

項目の名前がそのまま表示名です。`作り`・`調整` に書ける日本語名は `outfits/outfit_variants.py` にあります。
