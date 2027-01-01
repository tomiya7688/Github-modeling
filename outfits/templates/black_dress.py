# ===== このファイルの地図 =====
# 作る物: 黒の長袖ワンピース (フリル、編み上げ、リボン)、靴下、靴
# 呼ばれ方: outfits.py がこのファイルを読み込んで build(f) を呼ぶ
# 関数: build(f) の 1 つだけ。中の順番は
#   1 ワンピース本体 → 2 胸と腰帯の編み上げ・ボタン → 3 首元とスカートのリボン → 4 靴下と靴

# 衣装の型: 黒の長袖ワンピース。outfits.py が読み込んで build(f) を呼ぶ。
"""黒の長袖ワンピース。"""
import math
import outfit_templates as T
from mathutils import Vector
NAME = "黒の長袖ワンピース"
ORDER = 2                                        # 一覧に並べる順


# ===== 衣装を組み立てる =====
# {
#   "責務": {"build": "黒の長袖ワンピースを作る"},
#   "処理": ["ワンピースを作る", "編み上げとリボンを付ける", "靴下と靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": []
# }
def build(f):
    # 使う色: 本体の黒、白 (フリル)、薄紫 (帯や飾り)
    black, white, lav = (58, 50, 74), (248, 244, 252), (178, 150, 222)
    # ワンピース本体。長さ・そで・フリル・段の切り替え・中のペチコートまで dress にまかせる
    top = T.dress(f, black, length=0.51, sleeve=1.0, collar="stand", frill=True, frill_color=white, sash_color=lav,
                  flare=0.11, sleeve_loose=0.008, puff=0.020, cuff_color=lav, tier=True, petticoat=0.040,
                  motif=(150, 128, 196), stitch=(150, 128, 196))
    # --- 胸の編み上げとボタン ---
    T.lacing(f, top, f.z(1.095), f.z(1.21), 0.021, lav, rows=4, gap=0.0065)
    # 胸の 2 つの高さで服の表面の点を調べ、取れた所にボタンを付ける
    for z in (1.262, 1.295):
        p = f.surface(top, 0.0, f.z(z), gap=0.009)
        if p:
            f.button("button", p, Vector((0, 1, 0.1)), 0.0065, f.mat((214, 190, 246), gloss=0.8))
    # --- 腰帯の編み上げ ---
    sash = f.coll.objects[f.prefix + "_dress_skirt_band"]   # 腰帯の編み上げ
    T.lacing(f, sash, f.z(1.034), f.z(1.064), 0.030, (52, 40, 66), rows=2, gap=0.004)
    # --- 首元のリボン ---
    p = f.surface(top, 0.0, f.z(1.335), gap=0.012)
    if p:
        T.bow(f, "neck_bow", p, 0.040, lav, tail=2.0, knot=(214, 190, 246))
    # --- スカートの小さいリボン ---
    # 段のオブジェクトを名前で取り出し、その一番高い所 (zmax) を切り替え線とする
    skirt = f.coll.objects[f.prefix + "_dress_skirt_tier"]
    zmax = max(v.co.z for v in skirt.data.vertices)
    for a in (-0.62, 0.62):                              # 段の切り替えに小さいリボン
        # a は正面からの角度。左右に 1 つずつ
        d = Vector((math.sin(a), math.cos(a), 0))
        # 切り替え線に近くて角度が a の頂点を集め、その中で一番外側の点の少し外に付ける
        near = [v.co for v in skirt.data.vertices if v.co.z > zmax - 0.012
                and abs(math.atan2(v.co.x, v.co.y - f.cy) - a) < 0.07]
        if near:
            p = max(near, key=lambda q: math.hypot(q.x, q.y - f.cy)) + d * 0.008
            T.bow(f, "skirt_bow", p, 0.030, lav, normal=d, tail=1.6, weights=f.skirt_weights, hang=True)
    # --- 靴下と靴 ---
    # 靴下 → 靴下の飾り (レースと編み上げ) → ストラップ靴
    T.socks(f, (52, 44, 66), top_z=0.52, band=(84, 72, 104))
    T.sock_trim(f, lace=(228, 218, 246), laceup=lav, top_z=0.52)
    T.shoes(f, color=(48, 40, 58), sole_color=(34, 30, 42), style="strap", accent=(128, 102, 168), gloss=0.8,
            sole_h=0.028)
