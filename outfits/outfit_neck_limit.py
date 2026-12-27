# 襟ぐりの深さの下限。胸の谷間が出ない位置より下げない。
# 襟ぐりや身頃の上端の高さを決める処理は、必ず neck_bottom を通す。
NECK_FLOOR = 1.31       # 襟ぐりの下限の高さ (基準の体の m)


# {
#   "責務": {"neck_bottom": "襟ぐりをどこまで下げられるかを決める (胸の谷間が出ない位置が下限)"},
#   "処理": ["下限の高さをこの体に読み替える", "指定の深さが下限を超えるなら下限にする"],
#   "引数": {"f": "体型情報 Fit (z で基準の高さを読み替える)", "top": "今の襟ぐりの中央の高さ", "depth_cm": "下げたい深さ cm"},
#   "戻り値": {"bottom": "使ってよい高さ", "max_cm": "下げられる最大の深さ cm", "over": "指定が下限を超えていたら True"}
# }
def neck_bottom(f, top, depth_cm):
    floor = f.z(NECK_FLOOR)
    max_cm = max((top - floor) * 100, 0.0)
    over = depth_cm > max_cm + 0.01
    return top - min(depth_cm, max_cm) / 100, max_cm, over
