# 服の作り方 (テンプレート)

対象は外から見える服・靴下・靴です (下着の型はありません)。

## 1. 自分の服を作る

1. `outfits/templates/my_outfit_example.py` を同じ `outfits/templates/` の中にコピーする (例: `outfits/templates/my_dress.py`)。
2. `NAME` (一覧に出る名前) と、色や数値を書き換える。
3. 保存して開き直す (または `outfits.refresh()`)。ファイル名が衣装のキーになり、一覧と GUI に自動で出る。

書き間違えたファイルはエラーを表示して飛ばします。他の衣装には影響しません。

## 2. 型と引数

`build(f)` の中で次の関数を組み合わせます (`import outfit_templates as T`)。
高さは「基準の体での m」(ひざ 0.585、脚の付け根 0.97、肩 1.378)。体型や身長が違っても同じ比になります。

| 関数 | 主な引数 |
|---|---|
| `T.top` 上着 | `color`, `hem_z` 裾, `sleeve` 袖丈 0〜1, `ease` ゆとり, `collar` = none/stand/peter/shirt/hood, `neck`, `frill`, `cuff_color`, `hem_band`, `drape`, `sleeve_loose` |
| `T.skirt` スカート | `color`, `length` 丈 (0.50 でひざ丈), `flare` 広がり, `pleats` ひだ, `frill`, `band_color`, `hem_line` |
| `T.pants` ズボン | `color`, `ankle_z` 裾 (0.11 足首 / 0.6 ハーフ), `ease`, `loose`, `cuff_color`, `band_color` |
| `T.dress` ワンピース | `top` と `skirt` の引数、`sash_color` |
| `T.socks` 靴下 | `color`, `top_z` はき口 (0.2〜0.71), `band` |
| `T.shoes` 靴 | `color`, `sole_color`, `style` = loafer/strap/sneaker, `accent`, `sole_h` |

## 3. 部品ごとの色と柄

どの型にも `parts={部品名: {...}}` を付けられます。

```python
parts={"body": {"color": (188,222,246), "pattern": "stripe", "color2": (255,255,255), "scale": 2.4},
       "sleeve": {"color": (255,255,255), "pattern": "dot", "color2": (188,222,246), "scale": 3},
       "leg_L": {"color": (92,104,148), "pattern": "image", "image": "my_pattern.png", "scale": 8}}
```

- `pattern`: `plain` 無地 / `stripe` / `check` / `dot` 水玉 / `heart` / `flower` / `line` 無地+ライン / `image` 画像
- `scale`: 柄 1 マスの実寸 (cm)。身長や体型を変えても大きさは変わりません。`angle`: 向き (度)
- 部品名: `body sleeve_R/L collar cuff_R/L sash skirt hem hemline apron hip leg_R/L socks_R/L shoes_R/L sole strap hood trim other`
  (`"sleeve"` のように書くと左右両方)

## 4. 飾り

```python
decor=[{"type": "button", "at": "chest", "count": 4, "color": (72,84,132), "spacing": 0.035},
       {"type": "ribbon", "at": "sock", "side": "both", "size": 0.018},
       {"type": "lace", "at": "hem", "color": (255,255,255)}]
```

- `type`: `ribbon` リボン / `frill` / `lace` レース縁 / `button` / `heart` / `star` / `pocket` / `tag` 名札 / `belt`
- `at`: `chest` 胸 / `collar` 襟 / `waist` 腰 / `hip` 腰の横 / `back` 背中 / `shoulder` 肩 / `hem` 裾 / `cuff` 袖口 / `sock` / `shoe`
- `side`: `center` / `left` / `right` / `both` (左右はキャラから見て)。`count` 数、`size` 大きさ (m)、`color`、`spacing`、`color2`
- `frill` `lace` `belt` は一周します。

## 5. 手で作ったメッシュを着せる

素の体型・T ポーズの体に合わせてモデリングし、

```python
outfits.fit_to_body(obj, ctx, key="my_item", ease=0.006, weights="torso")
# weights: all / torso / arm / R / L / skirt
```

体にめり込んだ頂点を外へ出し、ウェイトを移して、骨と体型調整に追従させます。

## 6. GUI・スクリプトから呼ぶ関数 (`outfits`)

| 関数 | 内容 |
|---|---|
| `OUTFITS`, `refresh()` | 衣装の {キー: 名前} |
| `Ctx(V, arm, body, head, hair, off)` | V は vr_maid モジュール (省略可)。hair/off は maid を作るときだけ |
| `build_outfit(key, ctx, rebuild=False)` / `show(key)` | 作る / それだけ表示 |
| `list_parts(key)` / `set_part(key, ctx, part, **spec)` | 部品一覧 / 色・柄の変更 |
| `list_decor(key)` / `add_decor(key, ctx, spec)` / `remove_decor(key, ctx, id)` | 飾りの一覧 / 追加 / 削除 |
| `fit_to_body(obj, ctx, ...)` | 手作りメッシュ |
| `set_size(ctx, height=..., bust=..., ...)` | 体型調整 (身長 130〜210 cm)。服・柄・飾りも追従 |
| `refresh_patterns(arm)` | `vr_body.apply` を直接呼んだあとに柄を実寸へ戻す |

体型は `vr_body.apply` でなく `set_size` を使ってください (先に下着の縁取りを骨に付け、柄も貼り直します)。
