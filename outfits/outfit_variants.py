# 部品の初期値違い (jewelry.json、variants.json) の日本語の項目を、部品の内部の名前に読み替える。
# json に新しい品を足すだけなら、このファイルは変えなくてよい。

# 品の表示名 → 部品のキー。保存した衣装がキーで参照するので変えない。ここに無い品は表示名がそのままキーになる
KEYS = {
    "腕輪": "bracelet",
    "足輪": "anklet",
    "鎖の腕輪": "chain_bracelet",
    "鎖の足輪": "chain_anklet",
    "髪のボンボン": "pom_hair",
    "首のチョーカー": "neck_choker",
    "足用チョーカー (フリル)": "leg_choker",
    "カチューシャ": "katyusha",
    "はちまき": "hachimaki",
    "腰の飾り帯": "waist_band",
    "大きいリボン": "ribbon_big",
    "髪のリボン": "ribbon_hair",
    "ニーハイ": "knee_socks",
    "短めプリーツスカート": "skirt_mini_pleats",
    "ロングスカート": "skirt_long",
    "ハーフパンツ": "shorts",
}
# 「作り」→ 元になる部品のキー
BASE = {
    "帯": "band",
    "鎖": "chain",
    "ボンボン": "pom",
    "リボン": "ribbon",
    "靴下": "socks",
    "スカート": "skirt",
    "ズボン": "pants",
}
# 「調整」の名前 → 部品の調整値の名前
PARAM = {
    "巻く所": "region",
    "幅": "width",
    "厚み": "thick",
    "浮き": "gap",
    "光沢": "gloss",
    "一周の長さ": "loop",
    "輪の大きさ": "link",
    "金具": "metal",
    "縁飾り": "trim",
    "頭用": "head_mode",
    "開き": "open",
    "切る位置": "cut",
    "大きさ": "size",
    "垂れの長さ": "tail",
    "はき口の高さ": "top",
    "丈": "length",
    "ひだの数": "pleats",
    "広がり": "flare",
    "裾の高さ": "ankle",
}
# 置き場所の対象
TARGET = {
    "体": "body",
    "頭": "head",
}


# {
#   "責務": {"to_variant": "日本語の1品を部品の別設定の形にする"},
#   "処理": ["キーと元の部品を決める", "調整値と色と置き場所の名前を読み替える"],
#   "引数": {"name": "表示名", "item": "json の1品"},
#   "戻り値": {"data": "outfit_editor の _add_variant に渡す辞書"}
# }
def to_variant(name, item):
    data = {"key": KEYS.get(name, name), "name": name, "base": BASE.get(item["作り"], item["作り"])}
    # 指定のある項目だけを渡す (無い項目は元の部品のままになる)
    for label, field in (("分類", "category"), ("色", "color"), ("色2", "color2")):
        if label in item:
            data[field] = item[label]
    if "調整" in item:
        data["params"] = {PARAM.get(label, label): value for label, value in item["調整"].items()}
    if "置き場所" in item:
        place = item["置き場所"]
        data["anchor"] = {"target": TARGET[place["対象"]], "ref": place["位置"], "normal": place["向き"]}
    return data
