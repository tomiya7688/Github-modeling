# ################################################################
# このファイルの目次 (上から順)
#
# 呼ばれる順:
#   outfits.build_outfit が Fit(...) を作る → templates/<キー>.py の build(f) が top / skirt / pants / dress / socks / shoes などを呼ぶ
#   Fit(...) の中: _measure_body (体の寸法) → _collect_surface (肌と下着の面) → _build_search (光線と近傍の検索用の木)
#   組み立て後に outfits.build_outfit が clear_under → tuck_under_outer → bridge_chest → sit_keys を呼ぶ
#   top: _top_body_ops → _torso_rows → _shoulder_rows → _top_hem → _sleeves → _collar → _placket
#   skirt: _skirt_dims → _skirt_radii → _skirt_rows → _skirt_cloth → 裾・帯・レースの順
#   pants: _pants_hip → _pants_belt → _pants_front → _pants_leg (左右)
#
# [共通の計算]
#   smooth01: 0〜1 に収めた値をなめらかな S 字の曲線に変換する
#   interp: 折れ線の対応表から x に対応する値を線形補間で求める
#   extras: 型の関数に parts= と decor= の引数を足す
#
# [布の塗り (画像に陰影・縫い目・柄を描く)]
#   _mix: 画像のマスクした所へ色を重ねる
#   shade_of: 布の色から紫寄りの影の色を作る
#   light_of: 布の色から照り用の明るい色を作る
#   _Layer: 塗っている布の画像の状態を持つ
#     .__init__: 地色で塗った画像の配列を用意する
#   _op_grad: 下から上へ濃くなる色を重ねる
#   _op_fold: くさび形の折り影と横の照りを描く
#   _op_wrinkle: 横向きの短いしわを描く
#   _op_vline: 縦の縫い目を描く
#   _op_hline: 横の縫い目を描く
#   _op_band: 指定の高さの帯を塗る
#   _op_pleat: ひだ 1 本ごとの陰影を描く
#   _op_rib: リブ編みの凹凸を描く
#   _op_motif: 地模様 (小花、十字、ひし形) を描く
#   _op_lace: 先を波形に切った透かしレースを描く
#   _op_gather: 付け根に寄るギャザーの影を描く
#   _op_noise: 織りのむらを付ける
#   _op_spot: 楕円のぼかしで色落ちや照りを付ける
#   paint: 陰影・折り目・縫い目・柄を描いた布の画像を作る
#
# [材質と体型の測定]
#   soft_steps: トゥーン材質に中間の影と明るい段を足す
#   _measure_body: 骨の位置からこの体の基準寸法を求める
#   _collect_surface: 肌の面と重み、下着の面を集める
#   _build_search: 部位ごとの当たり判定と近傍検索を作る
#
# [体型情報 Fit (面・材質・重み付けの道具)]
#   Fit: 素体の形とウェイトをまとめ、服を作る道具を提供する
#     .__init__: 素体と下着を調べて Fit を初期化する
#     .z: 基準の体の高さをこの体の高さへ読み替える
#     .x: 基準の体の左右位置を腕の長さに合わせて読み替える
#     .mat: 単色のトゥーン材質を返す
#     .cloth: 塗りを入れた布の材質を返す
#     .button: 厚みのある丸ボタンを作る
#     .weights_at: 指定位置の骨の重みを近くの肌から求める
#     .skirt_weights: スカート用の骨の重みを求める
#     .bind: 服にウェイトとアーマチュアを付ける
#     .adopt: オブジェクトを衣装のコレクションへ移す
#     .mesh: 頂点と面から服のメッシュを作る
#     .grid: 点の輪を積んだ面と UV を作る
#     .tube: 点列に沿った管を作る
#     .frill: 路に沿ったひだ付きのフリルを作る
#     ._ray: 指定方向でいちばん外側の面までの距離を測る
#     .section: 高さ z の体の断面を角度ごとの半径で返す
#     .around: 中心軸まわりの角度と半径から点を作る
#     .surface: 服の前面か背面の点を求める
#
# [組み立て後の直し (下着を避ける・座り姿勢)]
#   clear_under: 下着が突き抜ける所の布を外へふくらませる
#   sit_keys: 脚を曲げると裾が太ももに沿う表情キーを付ける
#
# [上着: 身頃]
#   _top_body_ops: 胴の布の塗り指示を作る
#   _gather: 布が寄る場所のしわの凹凸を返す
#   _torso_folds: 胴の断面の半径に垂れとしわを付ける
#   _torso_rows: 裾から脇の下までの胴の輪を作る
#   _shoulder_column: 肩の縦 1 列分の点を作る
#   _shoulder_rows: 脇の下から襟ぐりまでの肩の輪を足す
#   _top_hem: 上着の裾を仕上げる
#
# [上着: 袖]
#   _sleeve_cloth: 袖の布の材質を作る
#   _sleeve_sections: 腕に沿う袖の断面を測る
#   _sleeve_surface: 袖の表面の点を作る
#   _sleeve_puffband: 肩のふくらみを締めるバンドとレースを付ける
#   _cuff: 袖口のカフスを作る
#   _sleeve: 片側の袖を作る
#   _sleeves: 両袖を作る
#
# [上着: 襟・フード・前立て]
#   _stand_collar: 詰め襟を作る
#   _fold_collar_half: 丸襟か尖った襟の片側を作る
#   _rib_collar: リブの襟を作る
#   _hood: 背中に下がるフードを作る
#   _collar: 襟の種類に応じて襟を作る
#   _placket: 前立てと両脇のフリルを付ける
#
# [上着の入口]
#   top: シャツ・ブラウス・ジャケット・パーカーを作る
#
# [スカート]
#   _skirt_dims: スカートの丈・広がり・厚みを決める
#   _skirt_body_radii: 体の断面から、高さごとのスカートの半径を求める
#   _skirt_under_outer: 外に重ねる上着の下では、スカートを上着より内側にする
#   bridge_chest: 胸の左右のふくらみの間で、布が谷に張り付かずまっすぐ渡るようにする
#   tuck_under_outer: 出来上がったスカートのうち、外に重ねる上着に覆われる部分を内側へ入れる
#   _skirt_tuck_tops: 上着の裾を、短ければスカートの内側へ、長ければ外側へそろえる
#   _skirt_radii: 高さごとのスカートの半径を求め、裾を入れる上着を収める
#   _skirt_cloth: スカート本体の布の材質を作る
#   _skirt_tier: 裾の段を作る
#   _skirt_band: ウエストの帯を作る
#   _skirt_line: 裾の少し上のラインを付ける
#   _skirt_petticoat: 裾からのぞくレースを付ける
#   _skirt_rows: 本体と裾の段の輪を作る
#   skirt: プリーツ・フレア・タイトのスカートを作る
#
# [ズボン]
#   _pants_hip: ズボンの腰まわりを作る
#   _pants_belt: ウエストの帯・ベルト・バックル・ベルト通しを付ける
#   _pants_front: 前あき・ポケットの口・ボタンを付ける
#   _leg_sections: 脚の高さごとの断面を測る
#   _leg_surface: 脚の断面からズボンの表面の点を作る
#   _leg_wrinkles: ひざ裏と足首のたまりじわを付ける
#   _leg_cloth: 脚の布を塗って面にする
#   _cargo_pocket: 外ももの貼りポケットを付ける
#   _pants_cuff: 裾の折り返しを作る
#   _pants_leg: ズボンの片脚を作る
#   pants: 長ズボンやハーフパンツを作る
#
# [ワンピース]
#   dress: 上着とスカートを切り替えたワンピースを作る
#
# [靴下]
#   _sock: 片脚の靴下を肌の面から作る
#   socks: 肌に沿った靴下やタイツを作る
#
# [靴 (旧式の作り方)]
#   _shoe_shape: 片足の甲と底の形を作る
#   _shoe_shell: 甲と底を面にする
#   _shoe_welt: こばと底の溝を付ける
#   _sneaker_toe: スニーカーのつま先の切り替えを付ける
#   _sneaker_laces: スニーカーの靴ひもと蝶結びを付ける
#   _sneaker_side: スニーカーの片側の横ラインを付ける
#   _strap_ribbon: ストラップ靴の甲にリボンを付ける
#   _strap_details: ストラップ靴の甲の飾りを付ける
#   _loafer_details: ローファーの甲の飾りを付ける
#   _heel_seam: かかとの切り替えの縫い目を付ける
#   _shoe: 片足の靴を作る
#
# [靴の入口と靴下の飾り]
#   shoes: ローファー・ストラップ靴・スニーカーを作る
#   sock_trim: 靴下の口のレースとすねの編み上げを付ける
#   hem_ref: 丈の指定を基準の体での裾の高さに直す
#
# [小物の共通道具 (リボン・ひも・重ね着)]
#   bow: 立体のリボンを衣装の部品として足す
#   lacing: 服の前に編み上げひもとちょう結びを付ける
#   layer: 服の外側の点を返す関数を作る
#
# [帽子]
#   head_frame: 頭の中心と髪の外側までの距離を返す関数を作る
#   _beret: ベレー帽の本体・帯・つまみを作る
#   _straw_hat: 麦わら帽子の本体・帯・縁を作る
#   hat: ベレー帽か麦わら帽子を作る
#
# [かばん]
#   _bag_flap: かばんのふたとボタンを作る
#   _bag_strap: かばんの肩ひもを作る
#   bag: 腰の横に下げる肩かけかばんを作る
#
# [セーラー襟・ネクタイ・前開き]
#   sailor_collar: 前が V で後ろが四角いセーラー襟を付ける
#   necktie: ネクタイと結び目を作る
#   _cut_front: 上着の胸の面を V 字に削る
#   _lapels: 左右のラペルを作る
#   jacket_open: 上着の胸を V に開けてラペルとボタンを付ける
#
# [下駄]
#   geta: 下駄の台と歯と鼻緒を作る
#
# [一覧に出す組み合わせ]
#   plain_top: 半袖の無地 T シャツを作る
#   mini: 太もも丈のスカートを作る
# ################################################################
# 服の型 (上着・スカート・ズボン・ワンピース・靴下・靴・小物) を定義する。
# 布の塗り、体型を読む Fit、部位ごとの関数、組み合わせ表を持つ。
"""服の型 (テンプレート)。上着・スカート・ズボン・ワンピース・靴下・靴を、体型と骨に合わせて作る。
使い方は docs/outfit_template.md、見本は templates/my_outfit_example.py。下着の型はありません。

数値の高さ (hem_z など) は「基準の体 (床0 / ひざ0.585 / 脚の付け根0.97 / 肩1.378)」での m。
ほかの体型では骨の位置に合わせて読み替えるので、丈は身長に対する比になる。
色は sRGB (0-255) の 3 つ組。第 1 引数 f は Fit (outfits.build_outfit が作って渡す)。
どの型にも parts={部品名: {色, 柄}} と decor=[飾り, ...] を付けられる (outfit_decor.py)。
"""
# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d) for d in ("kit", "characters", "outfits",
    "hair", "legacy", "tests")) if p not in _sys.path]
import functools, hashlib
import bpy, bmesh, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

N = 72                      # 胴まわりの分割数
HANG = "outfit_Skirt_hang"  # 骨ではない目印: 体型調整で「腰から垂れる服」として扱う (vr_body._drape)
REF_Z = (0.0, 0.144, 0.585, 0.97, 1.063, 1.177, 1.306, 1.378, 1.421, 1.721)
REF_ARM_X = (0.0, 0.109, 0.328, 0.542, 0.642)


# 腰まわりでスカートが体から離れる量の上限 (m) と、裾に向けて広がり始める位置 (丈に対する割合)
SKIRT_MAX_EASE = 0.003
# 型が指定する体からのゆとりに掛ける倍率と、下に着た物をよける余白 (m)。現実の布は数 mm の世界
CLOTH_EASE_SCALE = 0.3
UNDER_MARGIN = 0.0008
# ウエストを背骨から胸の骨へ寄せる割合と、型が指定する裾の広がりに掛ける倍率
WAIST_LIFT = 0.40
SKIRT_FLARE_SCALE = 0.8
SKIRT_HIP = 0.22


# ================================================================ 共通の計算
# {
#   "責務": {"smooth01": "0〜1 に収めた値をなめらかな S 字の曲線に変換する"},
#   "処理": ["値を 0〜1 に切り詰める", "3t^2-2t^3 を計算する"],
#   "引数": {"t": "0〜1 の割合、または点の一覧"},
#   "戻り値": {"result": "0〜1 に収めた値をなめらかな S 字の曲線に変換した結果"}
# }
def smooth01(t):
    # 範囲外の割合が来ても曲線が折り返さないよう、先に切り詰める
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# {
#   "責務": {"interp": "折れ線の対応表から x に対応する値を線形補間で求める"},
#   "処理": ["x が入る区間を探す", "区間で線形補間する"],
#   "引数": {"x": "左右方向の位置", "xs": "入力側の点の列", "ys": "ひもの前後位置の列"},
#   "戻り値": {"result": "折れ線の対応表から x に対応する値を線形補間で求めた値"}
# }
def interp(x, xs, ys):
    i = 0
    # 区間の番号は最後の区間で止める。表の外の x は端の区間の傾きで外挿される
    while i < len(xs) - 2 and x > xs[i + 1]:
        i += 1
    return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])


# {
#   "責務": {"extras": "型の関数に parts= と decor= の引数を足す"},
#   "処理": ["元の関数を包んで返す"],
#   "引数": {"fn": "処理する関数"},
#   "戻り値": {"wrap": "引数を足した関数"}
# }
def extras(fn):
    """型に parts= / decor= を足す。実際に付けるのは全部の型を作り終えたあと。"""
    # {
    #   "責務": {"wrap": "部品の色柄と飾りの指定を Fit に積んでから型を呼ぶ"},
    #   "処理": ["parts と decor を Fit に足す", "元の型を呼ぶ"],
    #   "引数": {"f": "衣装を作る対象の体型情報 Fit", "a": "角度", "parts": "{部品名: 指定} の辞書", "decor": "飾り指定の列", "kw": "そのまま渡すキーワード引数"},
    #   "戻り値": {"result": "部品の色柄と飾りの指定を Fit に積んでから型を呼んだ結果"}
    # }
    @functools.wraps(fn)
    def wrap(f, *a, parts=None, decor=None, **kw):
        # 同じ部品名の指定は上書きせず、項目ごとに重ねる
        for k, v in (parts or {}).items():
            f.parts.setdefault(k, {}).update(v)
        # 呼び出し元の辞書を後で書き換えないように写しを積む
        f.decor.extend(dict(d) for d in (decor or []))
        return fn(f, *a, **kw)
    return wrap


# ================================================================ 布の塗り (画像に陰影・縫い目・柄を描く)
# ================================================================ 布の塗り
# 輪を積んだメッシュの UV (u = まわり 0..1, v = 輪の順 0..1) に、陰影・折り目・縫い目・柄を描く。
# {
#   "責務": {"_mix": "画像のマスクした所へ色を重ねる"},
#   "処理": ["マスクの割合で色を混ぜる"],
#   "引数": {"img": "画像", "mask": "画素ごとの重ねる割合", "rgb": "色 (sRGB 0-255)"},
#   "戻り値": []
# }
def _mix(img, mask, rgb):
    m = mask[..., None]
    # img は書き換える (戻り値なし)。rgb は 0-255 なのでここで 0-1 にそろえる
    img[..., :3] = img[..., :3] * (1 - m) + np.array(rgb, np.float32) / 255 * m


# {
#   "責務": {"shade_of": "布の色から紫寄りの影の色を作る"},
#   "処理": ["成分ごとに係数を掛ける"],
#   "引数": {"rgb": "色 (sRGB 0-255)", "k": "番号や係数"},
#   "戻り値": {"result": "布の色から紫寄りの影の色を作ったもの"}
# }
def shade_of(rgb, k=1.0):
    """影の色 (紫寄り)。"""
    # 係数が小さい成分ほど暗くなる。青を残すので影が紫に寄る。k=0 で元の色
    return tuple(c * (1 - k * (1 - m)) for c, m in zip(rgb, (0.74, 0.66, 0.84)))


# {
#   "責務": {"light_of": "布の色から照り用の明るい色を作る"},
#   "処理": ["明度で寄せる先を選ぶ", "色を混ぜる"],
#   "引数": {"rgb": "色 (sRGB 0-255)", "k": "番号や係数"},
#   "戻り値": {"result": "布の色から照り用の明るい色を作ったもの"}
# }
def light_of(rgb, k=1.0):
    # 見た目の明るさ (緑の重みが大きい) を 0-1 で求める
    lum = (rgb[0] * 0.3 + rgb[1] * 0.6 + rgb[2] * 0.1) / 255
    # 暗い布を白へ寄せると灰色に浮くので、紫がかった色へ控えめに寄せる
    to, a = ((168, 150, 206), 0.40) if lum < 0.35 else ((255, 255, 255), 0.55)
    return tuple(c + (t - c) * a * k for c, t in zip(rgb, to))


# {
#   "責務": {"_Layer": "塗っている布の画像の状態を持つ"},
#   "フィールド": {"H": "画像の高さ", "W": "画像の幅", "a": "RGBA の配列", "rgb": "地の色", "u": "画素の横の座標", "v": "画素の縦の座標"},
#   "処理": ["色配列と座標を保持する"]
# }
class _Layer:
    # {
    #   "責務": {"__init__": "地色で塗った画像の配列を用意する"},
    #   "処理": ["座標を作る", "地色で塗る"],
    #   "引数": {"self": "このインスタンス", "rgb": "色 (sRGB 0-255)", "size": "大きさ"},
    #   "戻り値": []
    # }
    def __init__(self, rgb, size):
        self.rgb = rgb
        self.W, self.H = size
        # 画素の中心を 0〜1 の座標にする (v は行、u は列)
        self.v, self.u = (np.mgrid[0:self.H, 0:self.W] + 0.5) / np.array([self.H, self.W])[:, None, None]
        self.a = np.ones((self.H, self.W, 4), np.float32)
        self.a[..., :3] = np.array(rgb, np.float32) / 255


# {
#   "責務": {"_op_grad": "下から上へ濃くなる色を重ねる"},
#   "処理": ["v の範囲で濃さを変えて色を混ぜる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_grad(L, arg):
    a = L.a
    v = L.v
    v0, v1, col, k = arg
    # v0 で 0、v1 で k の濃さ。指数 1.3 で立ち上がりを少し遅らせる
    _mix(a, np.clip((v - v0) / (v1 - v0), 0, 1) ** 1.3 * k, col)


# {
#   "責務": {"_op_fold": "くさび形の折り影と横の照りを描く"},
#   "処理": ["先から根元へ広がる幅を求める", "影と照りを重ねる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_fold(L, arg):
    du = lambda c: (L.u - c + 0.5) % 1.0 - 0.5          # u 方向の差 (継ぎ目をまたいで近い方)
    edge = lambda d, w: np.clip((w - d) * L.W * 0.8, 0, 1)  # 幅 w の境界をなめらかにする
    a = L.a
    v = L.v
    W = L.W
    uc, tip, base, w, slant, k = arg
    # t は先 (tip) で 0、根元 (base) で 1。inside は tip と base の間の画素だけを残す
    t = np.clip((v - tip) / (base - tip), 0, 1)
    inside = (v - tip) * (v - base) <= 0
    # slant の分だけ、折り目を根元と先で横にずらす
    d = du(uc) - slant * (t - 0.5)
    # 幅は先でほぼ 0、途中で最も太くなる
    wid = w * np.sin(np.clip(t * 0.92 + 0.04, 0, 1) * math.pi * 0.62) ** 0.8
    # 左の縁は硬く切り、右へ向かって薄くすることで折れた布の陰にする
    left = np.clip((d + wid * 0.6) * W * 0.8, 0, 1)
    soft = np.clip(1 - d / np.maximum(wid, 1e-5), 0, 1)
    # 影の本体と、そのすぐ左に置く細い照り
    _mix(a, inside * left * np.minimum(soft * 1.8, 1) * k, shade_of(L.rgb, 1.0))
    _mix(a, inside * edge(np.abs(d + wid * 0.95), wid * 0.32) * k * 0.9, light_of(L.rgb))


# {
#   "責務": {"_op_wrinkle": "横向きの短いしわを描く"},
#   "処理": ["中心から両端へ細くなる帯を作る", "上に影、下に照りを置く"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_wrinkle(L, arg):
    du = lambda c: (L.u - c + 0.5) % 1.0 - 0.5          # u 方向の差 (継ぎ目をまたいで近い方)
    a = L.a
    v = L.v
    uc, vc, lu, th, tilt, k = arg
    # 中心で 1、長さ lu の端で 0 になる太さの割合
    d = du(uc)
    t = np.clip(1 - (d / lu) ** 2, 0, 1)
    # tilt で線を斜めにする
    dv = v - vc - tilt * d
    # 影の半分の太さの照りを上に重ねると、布が盛り上がって見える
    _mix(a, ((dv > 0) & (dv < th * t)) * k, shade_of(L.rgb))
    _mix(a, ((dv <= 0) & (dv > -th * 0.5 * t)) * k, light_of(L.rgb))


# {
#   "責務": {"_op_vline": "縦の縫い目を描く"},
#   "処理": ["線を重ねる", "指定があれば点線を添える"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_vline(L, arg):
    du = lambda c: (L.u - c + 0.5) % 1.0 - 0.5          # u 方向の差 (継ぎ目をまたいで近い方)
    edge = lambda d, w: np.clip((w - d) * L.W * 0.8, 0, 1)  # 幅 w の境界をなめらかにする
    a = L.a
    v = L.v
    uc, w, col, stitch = arg
    d = np.abs(du(uc))
    # 縫い目の線。少し薄くして布になじませる
    _mix(a, edge(d, w) * 0.9, col)
    # 点線は線の左右に w の 3.2 倍離して置く。v の周期の 6 割だけ塗る
    if stitch:
        _mix(a, edge(np.abs(d - w * 3.2), w * 0.8) * ((v * 90) % 1 < 0.6), col)


# {
#   "責務": {"_op_hline": "横の縫い目を描く"},
#   "処理": ["指定の高さに線 (または点線) を重ねる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_hline(L, arg):
    a = L.a
    u = L.u
    v = L.v
    H = L.H
    vc, w, col, dash = arg
    # 線の縁を 1 画素ほどぼかしてギザつきを抑える
    m = np.clip((w - np.abs(v - vc)) * H * 0.8, 0, 1)
    # dash は u 一周の点線の数。0 なら実線
    _mix(a, m * (((u * dash) % 1 < 0.6) if dash else 1), col)


# {
#   "責務": {"_op_band": "指定の高さの帯を塗る"},
#   "処理": ["v の範囲を単色にする"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_band(L, arg):
    a = L.a
    v = L.v
    v0, v1, col = arg
    # 帯の境界はぼかさない
    _mix(a, ((v >= v0) & (v <= v1)).astype(float), col)


# {
#   "責務": {"_op_pleat": "ひだ 1 本ごとの陰影を描く"},
#   "処理": ["ひだ内の位置ごとに影・照り・折り目を重ねる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_pleat(L, arg):
    a = L.a
    u = L.u
    v = L.v
    n, k = arg
    # p はひだ 1 本の中の位置 (0〜1)
    p = (u * n) % 1
    # 上端はベルトの下なので、ひだの陰影を徐々に出す
    g = np.clip((v - 0.02) / 0.12, 0, 1)
    # 順に、折り返しへ向かう影、表側の照り、折り目の濃い線
    _mix(a, np.clip((p - 0.48) / 0.3, 0, 1) * (p < 0.965) * k * g, shade_of(L.rgb))
    _mix(a, ((p > 0.04) & (p < 0.22)) * k * 0.8 * g, light_of(L.rgb))
    _mix(a, ((p < 0.035) | (p > 0.975)) * g, shade_of(L.rgb, 1.5))


# {
#   "責務": {"_op_rib": "リブ編みの凹凸を描く"},
#   "処理": ["周期ごとに影と照りを重ねる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_rib(L, arg):
    a = L.a
    u = L.u
    n, k = arg
    # p はうね 1 本の中の位置 (0〜1)
    p = (u * n) % 1
    # うねの溝を影、山を照りにする
    _mix(a, (p < 0.38) * k, shade_of(L.rgb))
    _mix(a, ((p > 0.55) & (p < 0.75)) * k * 0.8, light_of(L.rgb))


# {
#   "責務": {"_op_motif": "地模様 (小花、十字、ひし形) を描く"},
#   "処理": ["格子を半分ずつずらして形のマスクを作る", "色を混ぜる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_motif(L, arg):
    a = L.a
    u = L.u
    v = L.v
    shape, nu, nv, v0, v1, col, k = arg
    # 段ごとに半個ずらし、柄が格子状に並ばないようにする
    row = np.floor(v * nv)
    x = ((u * nu + 0.5 * (row % 2)) % 1 - 0.5) / 0.26
    # 1 柄のマスの中心を原点にして、柄の大きさで割る
    y = ((v * nv) % 1 - 0.5) / 0.26
    # 花は角度で半径を 5 回波打たせ、中心は抜く
    if shape == "flower":
        r, t = np.hypot(x, y), np.arctan2(y, x)
        m = (r < 0.55 + 0.45 * np.abs(np.cos(t * 2.5))) & (r > 0.25)
    elif shape == "cross":
        # 十字は横棒を中心より少し上げる
        m = ((np.abs(x) < 0.22) & (y < 0.95) & (y > -0.95)) | (
            (np.abs(y - 0.3) < 0.2) & (np.abs(x) < 0.7))
    else:
        m = np.abs(x) + np.abs(y) < 0.8
    # 柄は v0〜v1 の高さだけに置く
    _mix(a, (m & (v >= v0) & (v <= v1)) * k, col)


# {
#   "責務": {"_op_lace": "先を波形に切った透かしレースを描く"},
#   "処理": ["波形の縁と穴を作る", "線を引いて外と穴を透明にする"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_lace(L, arg):
    a = L.a
    u = L.u
    v = L.v
    n, v0, col = arg
    # p は模様 1 つ分の中の位置 (0〜1)
    p = (u * n) % 1
    # 裾を模様ごとに丸く張り出させる (スカラップ)
    scal = 0.90 + 0.10 * np.sqrt(np.clip(1 - (2 * p - 1) ** 2, 0, 1))
    # 大きい穴の下に、模様の継ぎ目の小さい穴を 2 つ並べる
    hole = ((p - 0.5) / 0.16) ** 2 + ((v - 0.80) / 0.065) ** 2 < 1
    for dx in (0.0, 1.0):
        hole |= ((p - dx) / 0.09) ** 2 + ((v - 0.68) / 0.04) ** 2 < 1
    # 上の境の帯と、縁取りの帯
    _mix(a, ((v > v0) & (v < v0 + 0.05)).astype(float), col)
    _mix(a, ((v > scal - 0.06) & (v <= scal)).astype(float) * 0.8, col)
    # 縁より先と穴は透明にする
    a[..., 3] = np.where((v > scal) | hole, 0.0, a[..., 3])


# {
#   "責務": {"_op_gather": "付け根に寄るギャザーの影を描く"},
#   "処理": ["付け根ほど太い影と照りを重ねる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_gather(L, arg):
    a = L.a
    u = L.u
    v = L.v
    n, v0, v1, k = arg
    # sin でひだの間隔を不ぞろいにする
    p = (u * n + 0.17 * np.sin(u * n * 2.4)) % 1
    # v1 で 0、v0 で 1。ひだは v0 側ほど太くする
    t = np.clip((v1 - v) / (v1 - v0), 0, 1)
    _mix(a, (p < 0.30 * t) * k, shade_of(L.rgb))
    _mix(a, ((p > 0.55) & (p < 0.55 + 0.2 * t)) * k, light_of(L.rgb))


# {
#   "責務": {"_op_noise": "織りのむらを付ける"},
#   "処理": ["乱数の濃淡を掛ける"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_noise(L, arg):
    a = L.a
    W = L.W
    H = L.H
    k, seed = arg
    # seed を固定して、作り直しても同じ画像になるようにする
    rng = np.random.default_rng(seed)
    # 2 画素角の粒にする。乱数は明るさに掛ける
    g = rng.random((H // 2, W // 2)).repeat(2, 0).repeat(2, 1)
    a[..., :3] *= (1 + (g - 0.5) * k)[..., None]


# {
#   "責務": {"_op_spot": "楕円のぼかしで色落ちや照りを付ける"},
#   "処理": ["楕円の中心ほど強く色を混ぜる"],
#   "引数": {"L": "塗っている画像の状態 (色配列と座標)", "arg": "塗り指示の値"},
#   "戻り値": []
# }
def _op_spot(L, arg):
    du = lambda c: (L.u - c + 0.5) % 1.0 - 0.5          # u 方向の差 (継ぎ目をまたいで近い方)
    a = L.a
    v = L.v
    uc, vc, ru, rv, col, k = arg
    # 楕円の中心で 1、縁で 0 になる濃さ
    d = (du(uc) / ru) ** 2 + ((v - vc) / rv) ** 2
    _mix(a, np.clip(1 - d, 0, 1) * k, col)


# 塗りの種類名と、描く関数の対応
_OPS = {"grad": _op_grad, "fold": _op_fold, "wrinkle": _op_wrinkle, "vline": _op_vline,
        "hline": _op_hline, "band": _op_band, "pleat": _op_pleat, "rib": _op_rib,
        "motif": _op_motif, "lace": _op_lace, "gather": _op_gather, "noise": _op_noise,
        "spot": _op_spot}


# {
#   "責務": {"paint": "陰影・折り目・縫い目・柄を描いた布の画像を作る"},
#   "処理": ["同じ指定の画像があれば返す", "塗り指示を順に描く", "Blender の画像にして詰める"],
#   "引数": {"rgb": "色 (sRGB 0-255)", "ops": "塗り指示の列", "size": "大きさ"},
#   "戻り値": {"img": "画像"}
# }
def paint(rgb, ops, size=(512, 512)):
    """ops: (種類, 値...) の列。画像は Blender に詰めて使い回す。"""
    # 同じ地色・塗り指示・大きさなら同じ名前にして、画像を使い回す
    name = "cloth_" + hashlib.md5(repr((tuple(rgb), ops, size)).encode()).hexdigest()[:12]
    img = bpy.data.images.get(name)
    if img:
        return img
    L = _Layer(rgb, size)
    # 塗り指示は並んだ順に重ねる。知らない種類は無視する
    for op in ops:
        if op[0] in _OPS:
            _OPS[op[0]](L, op[1:])
    img = bpy.data.images.new(name, L.W, L.H, alpha=True)
    # 画素は 0〜1 の一次元配列で渡す。pack して .blend の中に保存する
    img.pixels.foreach_set(np.clip(L.a, 0, 1).astype(np.float32).ravel())
    img.pack()
    return img


# ================================================================ 材質と体型の測定
# {
#   "責務": {"soft_steps": "トゥーン材質に中間の影と明るい段を足す"},
#   "処理": ["法線の向きで段階の色を作る", "元の色に掛ける"],
#   "引数": {"m": "使う材質 (まとめて渡すときは材質の辞書)"},
#   "戻り値": []
# }
def soft_steps(m):
    """2 段のトゥーンに、横を向いた面の中間の影と、正面の明るい段を足す。"""
    nt = m.node_tree
    em = next(x for x in nt.nodes if x.type == "EMISSION")
    # 今のトゥーン材質が出力へ渡している色を取り出し、そこへ面の向きの陰を掛ける
    src = em.inputs["Color"].links[0].from_socket
    geo = next(x for x in nt.nodes if x.type == "NEW_GEOMETRY")
    # 面の法線と固定の光の向きの内積を明るさにする (光の位置には依存しない)
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    dot.inputs[1].default_value = (0.25, 0.92, 0.30)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "LINEAR"
    el = ramp.color_ramp.elements
    # 影から明るい側へ、紫がかった色から白へ。狭い幅の段で境目をはっきりさせる
    el[0].position, el[0].color = 0.16, (0.74, 0.70, 0.84, 1)
    el[1].position, el[1].color = 0.30, (0.86, 0.83, 0.92, 1)
    for pos, col in ((0.58, (0.90, 0.88, 0.95, 1)), (0.64, (1, 1, 1, 1))):
        e = el.new(pos)
        e.color = col
    nt.links.new(dot.outputs["Value"], ramp.inputs[0])
    # Mix ノードの入力 6, 7 と出力 2 は、色 (RGBA) 用の端子
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    nt.links.new(src, mul.inputs[6])
    nt.links.new(ramp.outputs["Color"], mul.inputs[7])
    nt.links.new(mul.outputs[2], em.inputs["Color"])


# {
#   "責務": {"_measure_body": "骨の位置からこの体の基準寸法を求める"},
#   "処理": ["足・胴・肩・首の高さを集める", "腕と脚の左右位置を求める", "胸・首・上腕の前後位置を覚える"],
#   "引数": {"self": "このインスタンス", "arm": "体の骨 (アーマチュア)"},
#   "戻り値": []
# }
def _measure_body(self, arm):
    # VRoid の骨は J_Bip_ で始まるので、後ろの名前だけで引けるようにする
    head = lambda n: arm.data.bones["J_Bip_" + n].head_local
    # 並び順は REF_Z と対応させる (interp で読み替えるため)
    h = [0.0, head("R_Foot").z, head("R_LowerLeg").z, head("R_UpperLeg").z, head("C_Spine").z,
         head("C_Chest").z,
         head("C_UpperChest").z, head("R_UpperArm").z, head("C_Neck").z]
    # 基準の体のウエスト (背骨の高さ) を、実際のくびれの高さへ上げる。低いと腰骨の上に巻いて寸胴に見える
    h[4] += WAIST_LIFT * (h[5] - h[4])
    # 首の上にも高さを読めるように 0.30 m 延長する
    self.zs = h + [h[-1] + 0.30]
    # 腕は左右対称なので右側だけ測る
    ax = [abs(head("R_" + n).x) for n in ("UpperArm", "LowerArm", "Hand")]
    self.arm_x = [0.0] + ax + [ax[-1] + 0.10]
    self.leg_x = [abs(head("R_" + n).x) for n in ("UpperLeg", "LowerLeg", "Foot")]
    # 胴の輪の中心は胸の骨より少し前に置く
    self.cy = head("C_Chest").y - 0.020
    self.neck_y = head("C_Neck").y
    self.arm_y = head("R_UpperArm").y


# {
#   "責務": {"_collect_surface": "肌の面と重み、下着の面を集める"},
#   "処理": ["肌の材質の面を選ぶ", "使う頂点の骨の重みを控える", "下着の頂点と面を足す"],
#   "引数": {"self": "このインスタンス", "body": "体か身頃のメッシュオブジェクト"},
#   "戻り値": {"verts": "頂点座標の列", "polys": "面の頂点番号の列"}
# }
def _collect_surface(self, body):
    me = body.data
    # 肌の面だけを使う。輪郭線用の材質 (_line) は除く
    skin = {i for i, m in enumerate(me.materials) if "SKIN" in m.name and "Body" in m.name
            and m.name[-5:] != "_line"}
    verts = [v.co.copy() for v in me.vertices]
    polys = [list(p.vertices) for p in me.polygons if p.material_index in skin]
    used = sorted({i for p in polys for i in p})
    names = [g.name for g in body.vertex_groups]
    # 頂点ごとの骨の重みも控える (服へ写すため)。輪郭線と隠し用の重みは除く
    self.wv = [(verts[i], {names[g.group]: g.weight for g in me.vertices[i].groups
                           if g.weight > 1e-4 and names[g.group] not in ("line_w", "vrb_cover")})
                               for i in used]
    # 下着も避ける対象に入れる (服の下から出ないように)
    under = bpy.data.collections.get("underwear")
    n_skin = len(verts)
    for o in (under.objects if under else []):
        if o.type != "MESH":
            continue
        # 下着の面は、体の頂点の後ろに番号をずらして足す
        b = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]

    self.under = verts[n_skin:]           # 細いひもも取りこぼさないように点でも持つ
    return verts, polys


# {
#   "責務": {"_build_search": "部位ごとの当たり判定と近傍検索を作る"},
#   "処理": ["胴・腕・脚の当たり判定を作る", "部位ごとの KD 木を作る"],
#   "引数": {"self": "このインスタンス", "polys": "面の頂点番号の列", "verts": "頂点座標の列"},
#   "戻り値": []
# }
def _build_search(self, polys, verts):
    # {
    #   "責務": {"tree": "条件を満たす面だけの当たり判定を作る"},
    #   "処理": ["全頂点が条件を満たす面を選ぶ", "BVH 木を作る"],
    #   "引数": {"pred": "条件を判定する関数"},
    #   "戻り値": {"result": "条件を満たす面だけの当たり判定を作ったもの"}
    # }
    def tree(pred):
        # 3 頂点すべてが条件に合う面だけで探索用の木を作る
        # 条件に合う面だけで木を作る
        ps = [p for p in polys if all(pred(verts[i]) for i in p)]
        return BVHTree.FromPolygons(verts, ps)

    # 順に、腕と胴を分ける x、胴に含める x の上限、腕の下端、脚の上端
    xa, xt, za, zl = self.x(0.09), self.x(0.175), self.z(1.2), self.z(1.0)
    zn = self.z(1.47)                     # 頭は入れない
    self.torso = tree(lambda c: abs(c.x) < xt and c.z < zn)
    self.arms = {s: tree(lambda c: c.x * s > xa and c.z > za) for s in (1, -1)}
    self.legs = {s: tree(lambda c: c.x * s > -0.004 and c.z < zl) for s in (1, -1)}
    self.kd = {}
    xs = self.x(0.135)
    # 肩より下の x で胴と腕を分ける。胴の重みに腕の骨が混ざらないようにする
    for key, pred in (("all", lambda c: True),
                      ("torso", lambda c: not (abs(c.x) > xs and c.z > za)),
                      ("arm", lambda c: abs(c.x) > xa and c.z > za),
                      ("R", lambda c: c.x > 0.0), ("L", lambda c: c.x < 0.0)):
        idx = [i for i, (co, _) in enumerate(self.wv) if pred(co)]
        # 点の番号は self.wv の番号をそのまま使う
        t = KDTree(len(idx))
        for i in idx:
            t.insert(self.wv[i][0], i)
        t.balance()
        self.kd[key] = t


# ================================================================ 体型情報 Fit (面・材質・重み付けの道具)
# {
#   "責務": {"Fit": "素体の形とウェイトをまとめ、服を作る道具を提供する"},
#   "フィールド": {"V": "材質などを作る補助モジュール", "arm": "体の骨", "arm_x": "肩から手先の左右位置", "arm_y": "上腕の前後位置", "arms": "腕の当たり判定", "body": "体のメッシュ", "coll": "服を入れるコレクション", "cy": "胸の前後中心", "decor": "飾りの指定", "flare": "裾の広がりの指定", "kd": "部位ごとの近傍検索", "leg_x": "脚の左右位置", "legs": "脚の当たり判定", "length": "スカート丈の指定", "mats": "作った材質の控え", "neck_y": "首の前後位置", "parts": "部品ごとの色柄の指定", "prefix": "オブジェクト名の接頭辞", "skirt_used": "型のスカートを作ったか", "thickness": "厚みの指定", "torso": "胴の当たり判定", "under": "下着の頂点", "wv": "肌の頂点と重み", "zs": "基準の高さの並び"},
#   "処理": ["体型を測る", "材質とメッシュとウェイトを作る", "体の断面や表面を調べる"]
# }
class Fit:
    """素体 (肌 + 今着ている下着) の形とウェイトをまとめたもの。服はこの外側に作る。"""

    # {
    #   "責務": {"__init__": "素体と下着を調べて Fit を初期化する"},
    #   "処理": ["寸法を測る", "肌と下着の面を集める", "当たり判定を作る"],
    #   "引数": {"self": "このインスタンス", "V": "材質や部品を作る補助モジュール", "arm": "体の骨 (アーマチュア)", "body": "体か身頃のメッシュオブジェクト", "coll": "衣装のコレクション", "prefix": "部品名"},
    #   "戻り値": []
    # }
    def __init__(self, V, arm, body, coll, prefix):
        # mats は作った材質の使い回し用
        self.V, self.arm, self.body, self.coll, self.prefix = V, arm, body, coll, prefix
        self.parts, self.decor, self.mats = {}, [], {}
        self.length = self.flare = self.thickness = None      # スカートの指定 (outfits.set_skirt)
        self.skirt_used = False
        _measure_body(self, arm)
# 体と下着の面を集める

        verts, polys = _collect_surface(self, body)
# 断面を測るための BVH と、重みを引くための KD 木を作る

        _build_search(self, polys, verts)

    # ---- 基準の体の寸法 → この体の寸法
    # {
    #   "責務": {"z": "基準の体の高さをこの体の高さへ読み替える"},
    #   "処理": ["対応表で補間する"],
    #   "引数": {"self": "このインスタンス", "ref": "基準の体での値"},
    #   "戻り値": {"result": "基準の体の高さをこの体の高さへ読み替えた値"}
    # }
    def z(self, ref):
        # 基準の体の高さを、この体の高さに読み替える
        return interp(ref, REF_Z, self.zs)

    # {
    #   "責務": {"x": "基準の体の左右位置を腕の長さに合わせて読み替える"},
    #   "処理": ["対応表で補間する"],
    #   "引数": {"self": "このインスタンス", "ref": "基準の体での値"},
    #   "戻り値": {"result": "基準の体の左右位置を腕の長さに合わせて読み替えた値"}
    # }
    def x(self, ref):
        """肩・腕に沿う左右位置"""
        # 基準の体の左右位置を、この体の腕に合わせて読み替える
        return interp(ref, REF_ARM_X, self.arm_x)

    # ---- 材質・メッシュ・ウェイト
    # {
    #   "責務": {"mat": "単色のトゥーン材質を返す"},
    #   "処理": ["色を整数に丸める", "無ければ作って覚える"],
    #   "引数": {"self": "このインスタンス", "rgb": "色 (sRGB 0-255)", "gloss": "つやの強さ", "shadow": "影の色の係数"},
    #   "戻り値": {"result": "単色のトゥーン材質を返した値"}
    # }
    def mat(self, rgb, gloss=0.0, shadow=(0.68, 0.58, 0.84)):
        # 色は整数の 0-255 に丸めて、わずかな誤差で材質が増えないようにする
        rgb = tuple(int(round(min(max(c, 0), 255))) for c in rgb)
        key = (tuple(rgb), gloss, shadow)
        # 影の色や照りが違えば別の材質にする
        if key not in self.mats:
            self.mats[key] = self.V.toon("%s_%02x%02x%02x" % (self.prefix, *rgb), color=self.V.lin(rgb),
                                         shadow=shadow, gloss=gloss)
        return self.mats[key]

    # {
    #   "責務": {"cloth": "塗りを入れた布の材質を返す"},
    #   "処理": ["画像を作る", "同名の材質が無ければ作る"],
    #   "引数": {"self": "このインスタンス", "rgb": "色 (sRGB 0-255)", "ops": "塗り指示の列", "gloss": "つやの強さ", "size": "大きさ"},
    #   "戻り値": {"m": "使う材質 (まとめて渡すときは材質の辞書)"}
    # }
    def cloth(self, rgb, ops=(), gloss=0.0, size=(512, 512)):
        """塗りの入った布の材質。"""
        img = paint(tuple(rgb), tuple(ops), size)
        # 画像と照りの強さが同じなら材質も使い回す
        name = "%s_%s_%d" % (self.prefix, img.name, int(gloss * 10))
        m = bpy.data.materials.get(name)
        if not m:
            m = self.V.toon(name, img, shadow=(0.76, 0.69, 0.86), gloss=gloss, lit_range=(-0.02, 0.22))
            soft_steps(m)
        return m

    # {
    #   "責務": {"button": "厚みのある丸ボタンを作る"},
    #   "処理": ["法線に垂直な 2 軸を作る", "輪を積んで面にする"],
    #   "引数": {"self": "このインスタンス", "name": "作る部品の名前の接頭辞", "p": "対象の位置", "n": "法線、または分割数", "r": "半径や距離", "m": "使う材質 (まとめて渡すときは材質の辞書)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "part": "部品名 (色・柄の指定に使う分類)", "hang": "腰から垂れる服の目印を付けるか"},
    #   "戻り値": {"result": "厚みのある丸ボタンを作ったもの"}
    # }
    def button(self, name, p, n, r, m, weights="torso", part="other", hang=False):
        """厚みのある丸ボタン。"""
        # 面の向き n に直交する 2 軸で 14 角の円を作る
        n = n.normalized()
        u = n.orthogonal().normalized()
        w = n.cross(u)
        ring = [u * math.cos(a) + w * math.sin(a) for a in (2 * math.pi * k / 14 for k in range(14))]
        # 外周から中央へ輪を 3 段重ねて、低い山の形にする。布に埋まらないよう外周は少し沈める
        return self.grid(name,
                         [[p + d * r - n * 0.001 for d in ring],
                          [p + d * r * 0.92 + n * r * 0.42 for d in ring],
                                [p + d * r * 0.55 + n * r * 0.55 for d in ring],
                                    [p + n * r * 0.45] * 14],
                         m, weights, 0.0004, part=part, hang=hang)

    # {
    #   "責務": {"weights_at": "指定位置の骨の重みを近くの肌から求める"},
    #   "処理": ["近い 4 点を混ぜる", "正規化する"],
    #   "引数": {"self": "このインスタンス", "p": "対象の位置", "part": "部品名 (色・柄の指定に使う分類)"},
    #   "戻り値": {"result": "指定位置の骨の重みを近くの肌から求めた値"}
    # }
    def weights_at(self, p, part="all"):
        acc = {}
        for _, i, d in self.kd[part].find_n(p, 4):
            # 近い 4 点を距離の 2 乗の逆数で混ぜる。1e-5 は距離 0 で割らないため
            k = 1.0 / (d * d + 1e-5)
            for n, w in self.wv[i][1].items():
                acc[n] = acc.get(n, 0.0) + w * k
        # 重みの合計を 1 にする
        total = sum(acc.values()) or 1.0
        return {n: w / total for n, w in acc.items()}

    # {
    #   "責務": {"skirt_weights": "スカート用の骨の重みを求める"},
    #   "処理": ["上は胴から取る", "下は太ももとすねへ分ける"],
    #   "引数": {"self": "このインスタンス", "p": "対象の位置", "top": "上着の胴のオブジェクト", "span": "移り変わる高さの幅"},
    #   "戻り値": {"result": "スカート用の骨の重みを求めた値"}
    # }
    def skirt_weights(self, p, top=0.99, span=0.17):
        """スカート用: 上は腰、下へ行くほど太ももに追従。左右は中央でなめらかに混ぜる (座っても裂けない)。"""
        zt = self.z(top)
        # 腰より上は胴の体の重みをそのまま使う
        if p.z > self.z(1.04):
            return self.weights_at(p, "torso")
        # s は下へ行くほど腰から脚へ渡す割合、r は右脚の割合 (体の中心をまたいでなめらかに分ける)
        s = smooth01((zt - p.z) / span)
        r = smooth01((p.x + 0.07) / 0.14)
        low = 0.9 * smooth01((self.zs[2] + 0.08 - p.z) / 0.22)      # ひざ下はすねに追従 (長い丈)
        w = {"J_Bip_C_Hips": 1 - s, "J_Bip_R_UpperLeg": s * r * (1 - low),
             "J_Bip_L_UpperLeg": s * (1 - r) * (1 - low)}
        if low:
            w["J_Bip_R_LowerLeg"], w["J_Bip_L_LowerLeg"] = s * r * low, s * (1 - r) * low
        return w

    # {
    #   "責務": {"bind": "服にウェイトとアーマチュアを付ける"},
    #   "処理": ["頂点グループを作る", "垂れる目印を付ける", "親を設定する"],
    #   "引数": {"self": "このインスタンス", "ob": "対象オブジェクト", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "hang": "腰から垂れる服の目印を付けるか"},
    #   "戻り値": {"ob": "対象オブジェクト"}
    # }
    def bind(self, ob, weights="all", hang=False):
        """weights: "all" / "torso" / "arm" / "R" / "L" (近い肌から) または 座標→{骨名: 重み} の関数"""
        fn = weights if callable(weights) else (lambda p: self.weights_at(p, weights))
        # 前の重みを消してから付け直す
        ob.vertex_groups.clear()
        groups = {}
        for v in ob.data.vertices:
            w = fn(v.co)
            total = sum(w.values()) or 1.0
            for n, x in w.items():
                # ごく小さい重みは捨てる
                if x / total < 0.005:
                    continue
                if n not in groups:
                    groups[n] = ob.vertex_groups.new(name=n)
                groups[n].add([v.index], x / total, "REPLACE")
        # 体型調整で使う目印の重み。z 1.02 より下ほど 1 に近づく (6cm でなめらかに切り替え)
        if hang:
            g = ob.vertex_groups.new(name=HANG)
            zt = self.z(1.02)
            for v in ob.data.vertices:
                g.add([v.index], smooth01((zt - v.co.z) / 0.06), "REPLACE")
        # modifier は作り直さず使い回す
        mod = ob.modifiers.get("arm") or ob.modifiers.new("arm", "ARMATURE")
        mod.object = self.arm
        ob.parent = self.arm
        return ob

    # {
    #   "責務": {"adopt": "オブジェクトを衣装のコレクションへ移す"},
    #   "処理": ["今の所属を外す", "衣装へ入れる"],
    #   "引数": {"self": "このインスタンス", "ob": "対象オブジェクト"},
    #   "戻り値": []
    # }
    def adopt(self, ob):
        # 作業用のコレクションから外して、衣装のコレクションへ移す
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        self.coll.objects.link(ob)

    # {
    #   "責務": {"mesh": "頂点と面から服のメッシュを作る"},
    #   "処理": ["UV を書く", "重なった点をまとめる", "材質とウェイトと輪郭線を付ける"],
    #   "引数": {"self": "このインスタンス", "name": "作る部品の名前の接頭辞", "verts": "頂点座標の列", "faces": "面の頂点番号の列", "m": "使う材質 (まとめて渡すときは材質の辞書)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "line": "輪郭線の太さ、または線を作る関数", "smooth": "なめらかに陰影を付けるか", "part": "部品名 (色・柄の指定に使う分類)", "hang": "腰から垂れる服の目印を付けるか", "uvs": "面ごとの UV"},
    #   "戻り値": {"ob": "対象オブジェクト"}
    # }
    def mesh(self, name, verts, faces, m, weights="all", line=0.0009, smooth=True, part="other",
             hang=False,
             uvs=None):
        me = bpy.data.meshes.new(name)
        # 存在しない頂点を指す面が混じると Blender が強制終了するので、作る前に捨てて知らせる
        broken = [f for f in faces if min(f) < 0 or max(f) >= len(verts)]
        if broken:
            print("壊れた面を捨てました: %s_%s (%d 枚)" % (self.prefix, name, len(broken)))
            faces = [f for f in faces if min(f) >= 0 and max(f) < len(verts)]
        me.from_pydata([tuple(v) for v in verts], [], faces)
        me.update()
        if uvs:                                  # 重なった点をまとめる前に UV を面の角に書いておく
            layer = me.uv_layers.new(name="outfit_uv")
            for p in me.polygons:
                table = uvs.get(frozenset(p.vertices))
                # UV は面の頂点の組で引く。指定の無い面は書かない
                for li in p.loop_indices:
                    if table:
                        layer.data[li].uv = table[me.loops[li].vertex_index]
        bm = bmesh.new()
        bm.from_mesh(me)
        # 重なった頂点をまとめ、面の裏表をそろえる
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        # 部品の目印と材質を付け、骨に追従させてから輪郭線を足す
        ob = bpy.data.objects.new("%s_%s" % (self.prefix, name), me)
        self.coll.objects.link(ob)
        ob["part"] = part
        me.materials.append(m)
        for p in me.polygons:
            p.use_smooth = smooth
        self.bind(ob, weights, hang)
        if line:
            self.V.add_outline(ob, line)
        return ob

    # {
    #   "責務": {"grid": "点の輪を積んだ面と UV を作る"},
    #   "処理": ["隣り合う輪を四角面でつなぐ", "mesh で組み立てる"],
    #   "引数": {"self": "このインスタンス", "name": "作る部品の名前の接頭辞", "rows": "輪 (点の列) の並び", "m": "使う材質 (まとめて渡すときは材質の辞書)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "line": "輪郭線の太さ、または線を作る関数", "loop": "輪を閉じるか", "part": "部品名 (色・柄の指定に使う分類)", "hang": "腰から垂れる服の目印を付けるか", "swap": "UV の u と v を入れ替えるか"},
    #   "戻り値": {"ob": "対象オブジェクト"}
    # }
    def grid(self, name, rows, m, weights="all", line=0.0009, loop=True, part="other", hang=False,
             swap=False):
        """rows: 輪 (点の列) を並べたもの。となり同士を面でつなぐ。UV は u = 輪の中、v = 輪の順 (swap で入れ替え)。"""
        n, k = len(rows[0]), len(rows)
        # faces の番号は、rows を 1 列につないだときの番号
        faces, uvs = [], {}
        for r in range(k - 1):
            # loop なら最後の点と最初の点も面でつなぐ
            for i in range(n if loop else n - 1):
                j = (i + 1) % n
                f = (r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i)
                faces.append(f)
                # u は回り、v は輪の順を 0〜1 にする。swap は u と v を入れ替える
                u0, u1 = i / (n if loop else n - 1), (i + 1) / (n if loop else n - 1)
                c = ((u0, r / (k - 1)), (u1, r / (k - 1)), (u1, (r + 1) / (k - 1)),
                     (u0, (r + 1) / (k - 1)))
                uvs[frozenset(f)] = {v: (b, a) if swap else (a, b) for v, (a, b) in zip(f, c)}
        ob = self.mesh(name, [p for row in rows for p in row], faces, m, weights, line, part=part,
                       hang=hang,
                       uvs=uvs)
        return ob

    # {
    #   "責務": {"tube": "点列に沿った管を作る"},
    #   "処理": ["断面の軸を引き継ぎながら円の輪を並べる"],
    #   "引数": {"self": "このインスタンス", "name": "作る部品の名前の接頭辞", "pts": "点の列", "r": "半径や距離", "m": "使う材質 (まとめて渡すときは材質の辞書)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "closed": "端をつないで一周させるか", "seg": "断面の分割数", "line": "輪郭線の太さ、または線を作る関数", "part": "部品名 (色・柄の指定に使う分類)", "hang": "腰から垂れる服の目印を付けるか"},
    #   "戻り値": {"result": "点列に沿った管を作ったもの"}
    # }
    def tube(self, name, pts, r, m, weights="all", closed=False, seg=8, line=0.0006, part="other",
             hang=False):
        # 閉じた管は、始点へ戻る向きも計算できるように 2 点足す
        pts = list(pts) + ([pts[0], pts[1]] if closed else [])
        rows, prev = [], None
        for i, p in enumerate(pts[:-1] if closed else pts):
            # 前の断面の向きを今の接線に直交させて使い、管がねじれないようにする
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            u = d.orthogonal() if prev is None else prev - d * prev.dot(d)
            u.normalize()
            prev = u
            w = d.cross(u)
            rows.append([p + (u * math.cos(a) + w * math.sin(a)) * r
                         for a in (2 * math.pi * k / seg for k in range(seg))])
        return self.grid(name, rows, m, weights, line, part=part, hang=hang)

    # {
    #   "責務": {"frill": "路に沿ったひだ付きのフリルを作る"},
    #   "処理": ["ひだの数を決める", "波打つ帯を作る", "レース指定なら布を塗る"],
    #   "引数": {"self": "このインスタンス", "name": "作る部品の名前の接頭辞", "path": "通る点の列", "outs": "外向きの列", "normals": "ひだが前後する向きの列", "width": "幅", "m": "使う材質 (まとめて渡すときは材質の辞書)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "closed": "端をつないで一周させるか", "pleats": "ひだの数", "part": "部品名 (色・柄の指定に使う分類)", "hang": "腰から垂れる服の目印を付けるか", "lace": "レースの色や材質"},
    #   "戻り値": {"ob": "対象オブジェクト"}
    # }
    def frill(self, name, path, outs, normals, width, m, weights="all", closed=True, pleats=None,
              part="trim",
              hang=False, lace=None):
        """path に沿ったフリル。outs: 広がる向き、normals: ひだが前後する向き。
        lace: 布の色を渡すと、ギャザーの影と透かしレースの先を描いた材質になる (m は使わない)。"""
        # 1 ひだの長さが約 2.2cm になる数にする
        length = sum((b - a).length for a, b in zip(path, path[1:] + ([path[0]] if closed else [])))
        pleats = pleats or max(8, int(length / 0.022))
        # per はひだ 1 本の分割数、nv は付け根から先までの段数
        per, nv = 8, 6
        n = pleats * per
        R = self.V.resample
        # 縁の線、外向き、法線を同じ点数に取り直して対応させる
        P, O, Nn = R(path, n, closed), R(outs, n, closed), R(normals, n, closed)
        rows = []
        for i in range(n):
            ph = 2 * math.pi * i / per
            # ひだごとの深さを少しずつ変えて、機械的にならないようにする
            vary = 1 + 0.22 * math.sin(ph / 3.7) + 0.12 * math.sin(ph / 1.9 + 1.0)
            row = []
            for j in range(nv):
                t = j / (nv - 1)
                # 先の方だけ、ひだの間を少し短くして波形の縁にする
                s = 1 - 0.10 * (1 - abs(math.sin(ph / 2))) * smooth01((t - 0.6) / 0.4)
                # 波は先へ行くほど大きくする
                wave = math.sin(ph) * vary * t ** 0.8 + 0.28 * math.sin(2 * ph + 0.6) * t * t
                row.append(P[i] + O[i].normalized() * (width * t * s) + Nn[i].normalized() * (
                    wave * width * 0.2))
            rows.append(row)
        if closed:
            rows.append(rows[0])
        # レース指定なら、材質をレース模様の画像に差し替える
        if lace:
            cnt = max(1, len(rows) // per)
            tile = max(1, round(cnt / 8))        # 画像 1 枚に 8 ひだ
            m = self.cloth(lace,
                           (("gather", 8, 0.0, 0.75, 0.9),
                            ("grad", 0.45, 0.0, shade_of(lace), 0.45),
                                  ("lace", 16, 0.56, shade_of(lace, 0.8))), size=(512, 256))
        # swap で UV の u をひだの並ぶ向きにする
        ob = self.grid(name, rows, m, weights, 0.0005, loop=False, part=part, hang=hang, swap=True)
        if lace:
            # 画像を模様の数だけ繰り返す
            layer = ob.data.uv_layers["outfit_uv"]
            for d in layer.data:
                d.uv.x *= tile
        return ob

    # ---- 体のまわりの測定
    # {
    #   "責務": {"_ray": "指定方向でいちばん外側の面までの距離を測る"},
    #   "処理": ["外側から中心へ光線を飛ばす"],
    #   "引数": {"tree": "当たり判定の BVH 木", "c": "中心点、色、または表面の情報", "d": "向き", "reach": "光線を出す距離"},
    #   "戻り値": {"result": "指定方向でいちばん外側の面までの距離を測る"}
    # }
    @staticmethod
    def _ray(tree, c, d, reach=0.45):
        """c から d 方向で、いちばん外側の面までの距離"""
        # c から d の向きの体の表面までの距離。外側から内へ向けて撃ち、いちばん外の面を取る
        h = tree.ray_cast(c + d * reach, -d, reach)
        return None if h[0] is None else (h[0] - c).dot(d)

    # {
    #   "責務": {"section": "高さ z の体の断面を角度ごとの半径で返す"},
    #   "処理": ["距離を測る", "下着まで広げる", "凸包の半径にする"],
    #   "引数": {"self": "このインスタンス", "trees": "当たり判定の列", "z": "高さ", "cy": "胴の前後中心", "n": "法線、または分割数", "default": "当たらない時の値"},
    #   "戻り値": {"out": "外向きの列、または点の列"}
    # }
    def section(self, trees, z, cy, n=N, default=0.02):
        """高さ z の断面の凸包を、中心 (0, cy) からの角度ごとの半径で返す (布は谷間に沈まない)。"""
        c = Vector((0, cy, z))
        pts = []
        for i in range(n):
            # th は 0 が +y、そこから +x の向きへ回る
            th = 2 * math.pi * i / n
            d = Vector((math.sin(th), math.cos(th), 0))
            # 当たらない向きは default の半径にする
            r = max((self._ray(t, c, d) or 0.0) for t in trees) or default
            pts.append((d.x * r, d.y * r))
        step = 2 * math.pi / n
        # 下着の点が飛び出す向きは、両隣の輪の点をその半径まで広げる (高さ ±1.2cm の点が対象)
        for v in self.under:
            if abs(v.z - z) < 0.012:
                a = math.atan2(v.x, v.y - cy) % (2 * math.pi)
                r = math.hypot(v.x, v.y - cy) + UNDER_MARGIN
                for i in (int(a / step) % n, (int(a / step) + 1) % n):
                    if r > math.hypot(*pts[i]):
                        pts[i] = (math.sin(i * step) * r, math.cos(i * step) * r)
        P = sorted(set(pts))

        # {
        #   "責務": {"half": "凸包の片側の点列を作る"},
        #   "処理": ["順に積んでへこむ点を除く"],
        #   "引数": {"seq": "座標順の点の列"},
        #   "戻り値": {"result": "凸包の片側の点列を作ったもの"}
        # }
        def half(seq):
            h = []
            for p in seq:
                # 凸包 (単調チェーン法)。へこみをまたいで布が張る形にする
                while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (
                    h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                    h.pop()
                h.append(p)
            return h[:-1]

        hull = half(P) + half(P[::-1])
        out = []
        # 各向きの線が凸包の辺と交わる所まで半径を広げる
        for i in range(n):
            th = 2 * math.pi * i / n
            dx, dy = math.sin(th), math.cos(th)
            best = math.hypot(*pts[i])
            for a, b in zip(hull, hull[1:] + hull[:1]):
                ex, ey = b[0] - a[0], b[1] - a[1]
                den = dx * ey - dy * ex
                # 辺と平行な向きは交点が無いので飛ばす
                if abs(den) < 1e-12:
                    continue
                t = (a[0] * ey - a[1] * ex) / den
                u = (a[0] * dy - a[1] * dx) / den
                if t > 0 and -1e-6 <= u <= 1 + 1e-6:
                    best = max(best, t)
            out.append(best)
        return out

    # {
    #   "責務": {"around": "中心軸まわりの角度と半径から点を作る"},
    #   "処理": ["座標に直す"],
    #   "引数": {"z": "高さ", "cy": "胴の前後中心", "th": "角度 (ラジアン)", "r": "半径や距離"},
    #   "戻り値": {"result": "中心軸まわりの角度と半径から点を作ったもの"}
    # }
    @staticmethod
    def around(z, cy, th, r):
        # 高さ z で、中心から角度 th、半径 r の点
        return Vector((math.sin(th) * r, cy + math.cos(th) * r, z))

    # {
    #   "責務": {"surface": "服の前面か背面の点を求める"},
    #   "処理": ["光線を飛ばす", "面から浮かせる"],
    #   "引数": {"self": "このインスタンス", "ob": "対象オブジェクト", "x": "左右方向の位置", "z": "高さ", "front": "前面か、または前の点を返す関数", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "服の前面か背面の点を求めた値"}
    # }
    def surface(self, ob, x, z, front=True, gap=0.003):
        """服 ob の前面 (front=False なら背面) の点。"""
        # x, z の位置の服の表面の点を、前 (front) か後ろから探す
        t = BVHTree.FromPolygons([v.co for v in ob.data.vertices],
                                 [list(p.vertices) for p in ob.data.polygons])
        # 前は +y 側から、後ろは -y 側から撃つ
        s = 1 if front else -1
        h = t.ray_cast(Vector((x, 0.7 * s, z)), Vector((0, -s, 0)))
        return None if h[0] is None else h[0] + Vector((0, gap * s, 0))


# ================================================================ 組み立て後の直し (下着を避ける・座り姿勢)
# ---------------------------------------------------------------- 下着が透けないように
# {
#   "責務": {"clear_under": "下着が突き抜ける所の布を外へふくらませる"},
#   "処理": ["不足する深さを求める", "周りの頂点を押し出す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "objs": "対象オブジェクトの列"},
#   "戻り値": []
# }
def clear_under(f, objs):
    """下着のひもや縁が出てくる所だけ、布を少し外へふくらませる。"""
    for ob in objs:
        # 胴と腰の部品だけを直す
        if ob.get("part") not in ("body", "hip"):
            continue
        me = ob.data
        co = [v.co.copy() for v in me.vertices]
        tree = BVHTree.FromPolygons(co, [list(p.vertices) for p in me.polygons])
        # 服の頂点を近くから引けるようにする
        kd = KDTree(len(co))
        for i, p in enumerate(co):
            kd.insert(p, i)
        # 重なる頂点が無ければ何もしない
        kd.balance()
        push = {}
        for u in f.under:
            # 下着の点から 1.2cm 以内の服の面を探す
            loc, nor, _, dist = tree.find_nearest(u, 0.012)
            if loc is None:
                continue
            # 法線は体の中心から外を向くようにそろえる
            if nor.x * loc.x + nor.y * (loc.y - f.cy) < 0:
                nor = -nor
            # 下着が面より外にある分 (と余白) だけ押し出す
            depth = (u - loc).dot(nor) + UNDER_MARGIN
            if depth <= 0:
                continue
            # 周りの頂点も一緒に押し、遠いほど弱くして段差を防ぐ。重なったら大きい方を取る
            for p, i, d in kd.find_range(loc, 0.016):
                k = depth * min(1.0, (0.016 - d) / 0.008)
                if k > push.get(i, (0, None))[0]:
                    push[i] = (k, nor.copy())
        for i, (k, nor) in push.items():
            me.vertices[i].co += nor * k
        me.update()


# ---------------------------------------------------------------- 座ったときの補正
# {
#   "責務": {"sit_keys": "脚を曲げると裾が太ももに沿う表情キーを付ける"},
#   "処理": ["太ももの半径を測る", "左右のキーを作る", "ドライバーを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "objs": "対象オブジェクトの列"},
#   "戻り値": []
# }
def sit_keys(f, objs):
    """腰から垂れる部分に、脚を曲げたら裾が太ももに沿って閉じる表情キー (左右) を付ける。"""
    # ひざから脚の付け根まで 9 段で、右脚の前後の太さを測る (測れない段は 6cm)
    zs = [f.zs[2] + (f.zs[3] - f.zs[2]) * i / 8 for i in range(9)]
    rad = []
    for z in zs:
        c = Vector((f.leg_x[0] * 0.75, -0.004, z))
        rad.append([f._ray(f.legs[1], c, Vector((0, s, 0)), 0.16) or 0.06 for s in (1, -1)])
    for ob in objs:
        # 腰から垂れる服の目印があり、まだシェイプキーの無い物だけを対象にする
        g = ob.vertex_groups.get(HANG)
        if not g or ob.data.shape_keys:
            continue
        # 脚の付け根より下が無い服は、座っても形を変えなくてよい
        low = [v for v in ob.data.vertices if v.co.z < f.zs[3] - 0.01]
        if not low:
            continue
        ob.shape_key_add(name="Basis", from_mix=False)
        for side in ("R", "L"):
            key = ob.shape_key_add(name="sit_" + side, from_mix=False)
            for v in low:
                co = v.co
                # その頂点の高さに一番近い測定段 (0〜8)
                i = min(max(int(round((co.z - zs[0]) / (zs[1] - zs[0]))), 0), 8)
                # 脚の前後の太さに、布の分の余裕を前 22mm、後ろ 16mm 足す
                front, back = rad[i][0] + 0.022, rad[i][1] + 0.016
                # 座ると脚が前へ出るので、布の前後位置を脚の太さの範囲に押し込む
                y = -0.004 + min(max(co.y + 0.004, -back), front)
                # r は右脚側の度合い (中心をまたいで左右になめらかに分ける)
                r = smooth01((co.x + 0.07) / 0.14)
                # 上の方ほど動かさず、下へ 22cm で満額にする
                w = smooth01((f.zs[3] - co.z) / 0.22) * (r if side == "R" else 1 - r)
                key.data[v.index].co = co + Vector((0, (y - co.y) * w, 0))
            # 太ももと腰の骨の角度差でシェイプキーを自動で動かすドライバー
            d = key.driver_add("value").driver
            var = d.variables.new()
            var.name, var.type = "a", "ROTATION_DIFF"
            for t, bone in zip(var.targets, ("J_Bip_%s_UpperLeg" % side, "J_Bip_C_Hips")):
                t.id, t.bone_target = f.arm, bone
            # 立ち姿勢の角度を基準にする
            rest = f.arm.data.bones["J_Bip_%s_UpperLeg" % side].matrix_local.to_quaternion(
                ).rotation_difference(
                f.arm.data.bones["J_Bip_C_Hips"].matrix_local.to_quaternion()).angle
            # 基準から 0.35 ラジアン (約 20 度) 曲がると効き始め、さらに 1.0 ラジアンで全開
            d.expression = "min(max((abs(a-%.4f)-0.35)/1.0, 0), 1)" % rest


# ================================================================ 上着: 身頃
# {
#   "責務": {"_top_body_ops": "胴の布の塗り指示を作る"},
#   "処理": ["陰影・折り目・しわ・縫い目を並べる", "地模様があれば足す"],
#   "引数": {"color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "motif": "地模様の色"},
#   "戻り値": {"body_ops": "胴の布の塗り指示"}
# }
def _top_body_ops(color, stitch, motif):
    # しわは形で作る。塗りの筋はテカリや傷に見えるので描かない
    # 縫い目は脇 (u=0.25, 0.75) が点線、その内側が実線。横線は裾の近く
    body_ops = [("grad", 0.55, 0.0, shade_of(color), 0.45),
                ("vline", 0.25, 0.0016, stitch, True), ("vline", 0.75, 0.0016, stitch, True),
                ("vline", 0.37, 0.0012, stitch, False), ("vline", 0.63, 0.0012, stitch, False),
                ("hline", 0.028, 0.003, stitch, 0), ("hline", 0.055, 0.0022, stitch, 110)]
    if motif:
        # 柄は陰影のすぐ上 (縫い目より下) に重ねる
        body_ops.insert(1, ("motif", "flower", 24, 16, 0.0, 0.9, tuple(motif), 0.55))
    return body_ops


# {
#   "責務": { "_gather": "布が寄る場所のしわの凹凸を返す" },
#   "処理": ["脇から斜め下へ走る筋を作る", "腰の上で横に寄る筋を作る"],
#   "引数": { "t": "裾を 0、脇の下を 1 とした高さ", "th": "胴を一周する角度 (0 が正面)" },
#   "戻り値": { "offset": "半径に足す凹凸 (m)" }
# }
def _gather(t, th):
    # th は体のまわりの角度、side は脇ほど 1
    side = abs(math.sin(th))
    # 脇の下の斜めのしわは t=0.88、胴の横じわは t=0.30 を中心にする
    armpit = math.exp(-((t - 0.88) / 0.14) ** 2) * side ** 3
    waist = math.exp(-((t - 0.30) / 0.14) ** 2) * (0.35 + 0.65 * side)
    slant = math.sin((t * 13 + side * 5.0) * 2.0)
    across = math.sin(t * 44 + 2.2 * math.sin(th * 3 + 0.7))
    # 戻り値は半径に足す量 (m)。数 mm の凹凸
    return 0.0030 * armpit * slant + 0.0028 * waist * across


# {
#   "責務": {"_torso_folds": "胴の断面の半径に垂れとしわを付ける"},
#   "処理": ["上の張り出しから布を下げる", "ならす", "横じわと裾だまりを足す"],
#   "引数": {"zs": "輪の高さの列", "R": "高さと角度ごとの半径", "drape": "胸の下で布が体に寄る強さ", "thin": "しわを立てない薄い服か", "loose": "ゆったりさの指定"},
#   "戻り値": {"R": "高さと角度ごとの半径"}
# }
def _torso_folds(zs, R, drape, thin, loose):
    # 上の段の半径から、下がる量の drape 倍までしか内側へ引けないようにする
    for j in range(len(zs) - 2, -1, -1):                # 上の張り出しから布が下がる
        dz = zs[j + 1] - zs[j]
        R[j] = [max(a, b - drape * dz) for a, b in zip(R[j], R[j + 1])]
    # 上下をならす。元の半径より 2mm を超えて内側には行かせない
    for _ in range(3):
        R = [[max(R[j][i] - 0.002,
                  (R[max(j - 1, 0)][i] + 2 * R[j][i] + R[min(j + 1, len(zs) - 1)][i]) / 4)
              for i in range(N)] for j in range(len(zs))]
    for j in range(16):                                 # 胴のしわ (外へだけ) と、ゆったりした服の裾だまり
        t = j / 16
        for i in range(N):
            th = 2 * math.pi * i / N
            side = abs(math.sin(th)) ** 1.5
            R[j][i] += 0.0035 * side * max(0.0, math.sin(t * 26 + 3 * math.cos(th * 2))) * (1 - t)
            if not thin:
                # 裾の上のたまり
                R[j][i] += (0.006 + drape * 0.004) * math.exp(-((t - 0.16) / 0.10) ** 2) * (
                    0.7 + 0.3 * math.sin(th * 7 + 2.0))
            R[j][i] += _gather(t, th)
            if loose:
                R[j][i] += 0.013 * math.exp(-((t - 0.17) / 0.11) ** 2) * (
                    0.75 + 0.25 * math.sin(th * 9 + 1.0))
    return R


# {
#   "責務": {"_torso_rows": "裾から脇の下までの胴の輪を作る"},
#   "処理": ["高さごとの断面を測る", "垂れとしわを付ける", "輪の点にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hem_z": "裾の高さ", "zy": "脇の下の高さ", "low": "低い位置の輪や境目の高さ", "ease": "体からのゆとり (m)", "cy": "胴の前後中心", "drape": "胸の下で布が体に寄る強さ", "thin": "しわを立てない薄い服か", "loose": "ゆったりさの指定"},
#   "戻り値": {"R": "高さと角度ごとの半径", "rows": "輪 (点の列) の並び"}
# }
def _torso_rows(f, hem_z, zy, low, ease, cy, drape, thin, loose):
    # 裾から脇の下まで 17 段
    zs = [hem_z + (zy - hem_z) * j / 16 for j in range(17)]
    # 低い段は胴だけでなく両脚も包む
    trees = lambda z: [f.torso] if z > low else [f.torso, f.legs[1], f.legs[-1]]
    R = [[r + ease for r in f.section(trees(z), z, cy)] for z in zs]
    R = _torso_folds(zs, R, drape, thin, loose)
    # 半径の表を 3 次元の点の輪にする
    rows = [[f.around(z, cy, 2 * math.pi * i / N, R[j][i]) for i in range(N)] for j, z in enumerate(zs)]
    return R, rows


# {
#   "責務": {"_shoulder_column": "肩の縦 1 列分の点を作る"},
#   "処理": ["襟ぐりの高さと半径に届く仰角を二分探索する", "体の外形に沿って点を取る", "ならす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "i": "番号", "R": "高さと角度ごとの半径", "c": "中心点、色、または表面の情報", "near": "近くの点", "ease": "体からのゆとり (m)", "neck": "襟ぐりの半径"},
#   "戻り値": {"col": "肩の縦 1 列の点"}
# }
def _shoulder_column(f, i, R, c, near, ease, neck):
    th = 2 * math.pi * i / N
    dh = Vector((math.sin(th), math.cos(th), 0))
    # 1 つ下の点の半径。光線が当たらないときに引き継ぐ
    prev = [R[-1][i]]

    # {
    #   "責務": {"at": "胸の中の一点から仰角の向きの肩の点を返す"},
    #   "処理": ["面と下着までの距離を測る", "ゆとりを足す"],
    #   "引数": {"phi": "仰角"},
    #   "戻り値": {"result": "胸の中の一点から仰角の向きの肩の点を返した値"}
    # }
    def at(phi):
        # phi は水平 (0) から真上へ向かう角度
        d = dh * math.cos(phi) + Vector((0, 0, math.sin(phi)))
        r = f._ray(f.torso, c, d)
        # 下に着た物の点がほぼ同じ向きにあれば、そこまで半径を広げる
        u = max((r_ for r_, d_ in near if d_.dot(d) > 0.995), default=0.0)
        r = prev[0] if r is None else max(r, u) + ease + 0.0015 * math.sin(max(phi, 0.0))
        return c + d * r, r

    # th=0 (前) が低く、後ろが高い
    zn = f.z(1.398 - 0.006 * math.cos(th))      # 襟ぐりの高さ (前を少し低く)
    lo, hi = 0.0, math.radians(89.5)
    # 二分探索で、襟ぐりの高さと首まわりの太さに達する角度を探す
    for _ in range(22):
        mid = (lo + hi) / 2
        p, _r = at(mid)
        if p.z < zn - 0.008 or (p.z < zn + 0.048 * math.sin(th) ** 2
                                and math.hypot(p.x, p.y - f.neck_y) > neck):
            lo = mid
        else:
            hi = mid
    raw = []
    # 脇の下から襟ぐりまでを 14 点に分ける
    for k in range(1, 15):
        p, prev[0] = at(lo * k / 14)
        raw.append(p)
    col = raw
    # 2 回ならしてでこぼこを取る
    for _ in range(2):
        col = [col[0]] + [(col[k - 1] + col[k] * 2 + col[k + 1]) / 4 for k in range(1, 13)] + [col[13]]
    # ならした結果が元より 1.2mm を超えて内側に入る点は元に戻す
    col = [a if (a - c).length >= (b - c).length - 0.0012 else b for a, b in zip(col, raw)]
    return col


# {
#   "責務": {"_shoulder_rows": "脇の下から襟ぐりまでの肩の輪を足す"},
#   "処理": ["首の太さから襟ぐりを決める", "角度ごとの縦列を作る", "輪にまとめる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cy": "胴の前後中心", "zy": "脇の下の高さ", "neck": "襟ぐりの半径", "R": "高さと角度ごとの半径", "ease": "体からのゆとり (m)", "rows": "輪 (点の列) の並び"},
#   "戻り値": {"neck": "襟ぐりの半径", "rows": "輪 (点の列) の並び"}
# }
def _shoulder_rows(f, cy, zy, neck, R, ease, rows):
    c = Vector((0, cy, zy))
    # 襟ぐりは首の太さから決める (neck は首が半径 0.028 m のときの値)。高さも首の付け根で止める
    zk = f.z(1.415)
    axis = Vector((0, f.neck_y, zk + 0.012))
    # 首の付け根の周り 16 方向の半径の中央値で首の太さを見る
    around = [f._ray(f.torso, axis, Vector((math.sin(a), math.cos(a), 0)), 0.09)
              for a in (i * math.pi / 8 for i in range(16))]
    around = sorted(r for r in around if r)
    neck = neck + max(0.0, (around[len(around) // 2] if around else 0.028) - 0.028)
    cols = []
    # 脇より上にある下着の点を、中心からの向きと距離で持っておく
    near = [((v - c).length + 0.004, (v - c).normalized()) for v in f.under if v.z > zy - 0.03]
    for i in range(N):
        col = _shoulder_column(f, i, R, c, near, ease, neck)
        cols.append(col)
    # 縦の列を輪の並びに組み替えて胴の続きに積む
    rows += [[cols[i][k] for i in range(N)] for k in range(14)]
    return neck, rows


# {
#   "責務": {"_top_hem": "上着の裾を仕上げる"},
#   "処理": ["リブ指定があればリブを作る", "無ければ細い縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cy": "胴の前後中心", "rows": "輪 (点の列) の並び", "hem_band": "裾と袖口のリブの色", "name": "作る部品の名前の接頭辞", "color": "主な色 (sRGB 0-255)"},
#   "戻り値": []
# }
def _top_hem(f, cy, rows, hem_band, name, color):
    # 裾の各点の外向き (水平)
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in rows[0]]
    if hem_band:
        rib = f.cloth(hem_band, (("rib", 56, 0.85), ("hline", 0.06, 0.012, shade_of(hem_band, 1.3), 0),
                                 ("hline", 0.93, 0.012, shade_of(hem_band, 1.3), 0)), size=(1024, 128))
        # 裾のリブは 4 段。gap で外への張り出し、dz で高さを決める
        lift = (0.0015, 0.006, 0.006, 0.002)
        f.grid(name + "_hemrib", [[p + o * g + Vector((0, 0, dz)) for p, o in zip(rows[0], out)]
                                  for g, dz in zip(lift, (-0.012, -0.004, 0.014, 0.022))], rib,
                                      "torso", 0.0007, part="hem")
    else:
        # 裾帯が無いときは縁に細い管を回して厚みを見せる
        f.tube(name + "_hem_edge", [p + o * 0.001 for p, o in zip(rows[0], out)], 0.0028,
               f.mat(shade_of(color, 0.5)),
               "torso", closed=True, part="body", line=0.0004)


# ================================================================ 上着: 袖
# {
#   "責務": {"_sleeve_cloth": "袖の布の材質を作る"},
#   "処理": ["陰影・縫い目・折り目・しわを並べる", "地模様があれば足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "motif": "地模様の色"},
#   "戻り値": {"sm": "袖の布の材質"}
# }
def _sleeve_cloth(f, color, stitch, motif):
    sleeve_ops = [("grad", 0.45, 1.0, shade_of(color), 0.35),
                  ("spot", 0.22, 0.25, 0.12, 0.25, light_of(color), 0.8),
                  ("vline", 0.75, 0.002, stitch, True), ("hline", 0.035, 0.004, stitch, 60),
                  ("fold", 0.70, 0.75, 0.05, 0.06, 0.08, 0.7),
                      ("fold", 0.38, 0.95, 0.66, 0.05, -0.06, 0.7),
                  ("fold", 0.08, 1.0, 0.70, 0.05, 0.06, 0.7)]
    # 袖の決まった位置に短いしわを置き、傾きを交互にする
    for k_, (vc, uc) in enumerate(((0.56, 0.06), (0.60, 0.00), (0.65, 0.09), (0.58, 0.52),
                                   (0.64, 0.48))):
        sleeve_ops.append(("wrinkle", uc, vc, 0.14, 0.016, 0.10 if k_ % 2 else -0.10, 0.8))
    if motif:
        sleeve_ops.insert(1, ("motif", "flower", 10, 16, 0.0, 0.95, tuple(motif), 0.55))
    sm = f.cloth(color, sleeve_ops)
    return sm


# {
#   "責務": {"_sleeve_sections": "腕に沿う袖の断面を測る"},
#   "処理": ["腕の軸に沿って腕の半径を測る", "ゆとりと袖口の絞りを決める"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "x0": "始まりの左右位置", "x1": "終わりの左右位置", "elbow": "ひじの左右位置", "wrist": "手首の左右位置", "s": "左右の向き (1 は右、-1 は左)", "ease": "体からのゆとり (m)", "sleeve_loose": "袖のふくらみ量"},
#   "戻り値": {"k": "番号や係数", "n": "法線、または分割数", "base": "ならす前の断面の半径の列", "srows": "袖の断面 (軸, 半径, ゆとり) の列"}
# }
def _sleeve_sections(f, x0, x1, elbow, wrist, s, ease, sleeve_loose):
    # n は袖の輪の分割数、k は肩から袖口への段数
    n, k = 48, 46
    srows, base = [], []
    for j in range(k):
        x = x0 + (x1 - x0) * j / (k - 1)
        # ひじから手首へ向かう割合。軸を少し前後・下へずらして腕の形に合わせる
        t = min(max((x - elbow) / (wrist - elbow), 0), 1)
        axis = Vector((s * x, f.arm_y + 0.001 + 0.016 * t, f.z(1.378) - 0.006 - 0.004 * t))
        # 肩から 10cm かけて袖のゆとりを効かせ始める
        t2 = smooth01((x - x0) / 0.10)
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = Vector((0, math.cos(a), math.sin(a)))
            # 腕の表面が取れない向きは、1 つ内側の段の半径を使う
            ring.append(f._ray(f.arms[s], axis, d, 0.075) or (base[-1][i] if base else 0.035))
        # 隣より凹んだ点を持ち上げる
        ring = [max(ring[i], (ring[i - 1] + ring[(i + 1) % n]) / 2) for i in range(n)]
        base.append(ring)
        # 肩寄りは袖のゆとりを半分にし、先へ行くほど全部効かせる
        extra = ease * 0.9 + sleeve_loose * t2 * (0.5 + 0.5 * smooth01((x - f.x(0.25)) / 0.22))
        if j >= k - 4 and sleeve_loose:      # 袖口は絞る
            extra = ease * 0.9 + sleeve_loose * 0.2
        srows.append((axis, ring, extra))
    return k, n, base, srows


# {
#   "責務": {"_sleeve_surface": "袖の表面の点を作る"},
#   "処理": ["半径をならす", "ひじと袖口のしわと肩のふくらみを足す", "下側をたるませる"],
#   "引数": {"srows": "袖の断面 (軸, 半径, ゆとり) の列", "base": "ならす前の断面の半径の列", "k": "番号や係数", "n": "法線、または分割数", "elbow": "ひじの左右位置", "sleeve": "袖丈 (0=なし、1=手首まで)", "x1": "終わりの左右位置", "sleeve_loose": "袖のふくらみ量", "x0": "始まりの左右位置", "puff": "肩のふくらみ (m)"},
#   "戻り値": {"prow": "面にする点の列"}
# }
def _sleeve_surface(srows, base, k, n, elbow, sleeve, x1, sleeve_loose, x0, puff):
    prow = []
    for j, (axis, ring, extra) in enumerate(srows):
        # 腕の長さ方向にならした半径
        smoothed = [(base[max(j - 1, 0)][i] + 2 * base[j][i] + base[min(j + 1, k - 1)][i]) / 4
                    for i in range(n)]
        x = abs(axis.x)
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            # ならしで腕より内側に入らないようにする
            r = max(smoothed[i], ring[i]) + extra
            # ひじのしわ、袖口の手前のだまり、肩のふくらみ
            r += 0.0038 * max(0.0,
                              math.sin((x - elbow) * 250 + 2.0 * math.cos(a))) * math.exp(
                -((x - elbow) / 0.035) ** 2)
            # 長袖だけ、袖口の手前に布のたまりを作る
            if sleeve > 0.6:
                g = math.exp(-((x - (x1 - 0.045)) / 0.022) ** 2)
                r += g * (0.0025 + sleeve_loose * 0.35) * (0.6 + 0.4 * math.sin(a * 9 + x * 60))
            # ふくらみは肩口から 9.5cm の範囲
            q = (x - x0) / 0.095
            if puff and 0 < q < 1:
                r += puff * math.sin(math.pi * q ** 0.8) ** 0.75 * (
                    1 + 0.16 * math.sin(a * 12) * (0.4 + 0.6 * q))
            # 布の重さで袖の下側がたるみ、ねじれたしわが寄る
            u_ = min(max((x - x0) / max(x1 - x0, 1e-3), 0.0), 1.0)
            body_ = math.sin(math.pi * min(u_ * 1.05, 1.0)) ** 0.7
            # 下向き (sin が負) の側ほど垂れる
            droop = max(0.0, -math.sin(a)) ** 1.5 * (0.003 + sleeve_loose * 0.55) * body_
            r += 0.0024 * max(0.0, math.sin(x * 120 + 2 * a)) ** 2 * body_
            row.append(axis + Vector((0, math.cos(a), math.sin(a))) * r + Vector((0, 0, -droop)))
        prow.append(row)
    return prow


# {
#   "責務": {"_sleeve_puffband": "肩のふくらみを締めるバンドとレースを付ける"},
#   "処理": ["バンドの位置の輪を選ぶ", "管にする", "フリル指定ならレースを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "k": "番号や係数", "srows": "袖の断面 (軸, 半径, ゆとり) の列", "x0": "始まりの左右位置", "prow": "面にする点の列", "name": "作る部品の名前の接頭辞", "cuff_color": "カフスや袖口の色", "color": "主な色 (sRGB 0-255)", "side": "左右などの側の指定", "frill": "フリルを付けるか", "s": "左右の向き (1 は右、-1 は左)", "frill_color": "フリルやレースの色"},
#   "戻り値": []
# }
def _sleeve_puffband(f, k, srows, x0, prow, name, cuff_color, color, side, frill, s, frill_color):
    # 肩口から 9.7cm の段にバンドを巻く
    at = min(range(k), key=lambda j: abs(abs(srows[j][0].x) - x0 - 0.097))
    ring = [p + (p - srows[at][0]).normalized() * 0.0025 for p in prow[at]]
    f.tube(name + "_puffband", ring, 0.0045, f.mat(cuff_color or shade_of(color, 0.6)), "arm",
           closed=True,
           part="sleeve_" + side)
    if frill:
        f.frill(name + "_pfrill", ring, [(p - srows[at][0]).normalized() * 0.4 + Vector((s, 0, 0))
                                          for p in ring], [p - srows[at][0] for p in ring], 0.018,
                None, "arm", lace=frill_color)


# {
#   "責務": {"_cuff": "袖口のカフスを作る"},
#   "処理": ["カフスの布を作る", "折り返しの輪を面にする", "縁の管とボタンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hem_band": "裾と袖口のリブの色", "cc": "使う色", "prow": "面にする点の列", "s": "左右の向き (1 は右、-1 は左)", "radial": "軸から外向きの単位ベクトルの列", "end": "端の輪の点", "name": "作る部品の名前の接頭辞", "side": "左右などの側の指定", "n": "法線、または分割数", "srows": "袖の断面 (軸, 半径, ゆとり) の列", "k": "番号や係数"},
#   "戻り値": []
# }
def _cuff(f, hem_band, cc, prow, s, radial, end, name, side, n, srows, k):
    if hem_band:
        # リブの帯か、上下に点線を入れた布のカフスにする
        cm_ = f.cloth(cc, (("rib", 28, 0.85),), size=(512, 128))
    else:
        cm_ = f.cloth(cc,
                      (("hline", 0.14, 0.012, shade_of(cc, 1.4), 40),
                       ("hline", 0.86, 0.012, shade_of(cc, 1.4), 40),
                           ("grad", 0.4, 0.0, shade_of(cc), 0.5)), size=(512, 128))
    # 袖の先 8 段を、少し外へ浮かせて重ねる
    part = prow[-8:]
    crow = [[p + d * g + Vector((s * dx, 0, 0)) for p, d in zip(row, radial)]
            for row, g, dx in [(part[0], 0.0006, 0)] + [(part[q], 0.0048, 0.004 if q == 7 else 0)
                                                        for q in range(8)] + [(end, 0.0004, 0.005)]]
    f.grid(name + "_cuff", crow, cm_, "arm", 0.0006, part="cuff_" + side)
    # カフスの上下の端に細い管を回して厚みを見せる
    for ring in (crow[1], crow[-2]):
        f.tube(name + "_cuffedge", ring, 0.0016, f.mat(shade_of(cc, 0.7)), "arm", closed=True,
               part="cuff_" + side, line=0.0003)
    if not hem_band:
        # ボタンを付ける輪の位置 (角度)
        a = math.radians(35 if s > 0 else 35)
        for q in (2, 5):
            p = part[q][int(a / (2 * math.pi) * n)]
            d = (p - srows[k - 8 + q][0]).normalized()
            f.button(name + "_cuffbtn", p + d * 0.0052, d, 0.0045,
                     f.mat((244, 214, 140), gloss=0.9), "arm")


# {
#   "責務": {"_sleeve": "片側の袖を作る"},
#   "処理": ["断面を測って面にする", "ふくらみのバンドを付ける", "カフスと袖口のフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "sleeve": "袖丈 (0=なし、1=手首まで)", "ease": "体からのゆとり (m)", "sleeve_loose": "袖のふくらみ量", "puff": "肩のふくらみ (m)", "name": "作る部品の名前の接頭辞", "sm": "袖の布の材質", "cuff_color": "カフスや袖口の色", "color": "主な色 (sRGB 0-255)", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色", "hem_band": "裾と袖口のリブの色"},
#   "戻り値": []
# }
def _sleeve(f, s, sleeve, ease, sleeve_loose, puff, name, sm, cuff_color, color, frill,
            frill_color, hem_band):
    side = "R" if s > 0 else "L"
    # sleeve は袖丈の割合。1.0 で手首の手前まで
    x0, x1 = f.x(0.112), f.x(0.130 + 0.390 * min(sleeve, 1.0))
    elbow, wrist = f.x(0.33), f.x(0.52)
    k, n, base, srows = _sleeve_sections(f, x0, x1, elbow, wrist, s, ease, sleeve_loose)
    prow = _sleeve_surface(srows, base, k, n, elbow, sleeve, x1, sleeve_loose, x0, puff)
    f.grid(name + "_sleeve", prow, sm, "arm", part="sleeve_" + side)
    end = prow[-1]
    # 袖口の中心から外向きの向き。カフスとフリルを広げる方向に使う
    ax = srows[-1][0]
    radial = [(p - ax).normalized() for p in end]
    if puff:                                  # ふくらみの下を締めるバンドとレース
        _sleeve_puffband(f, k, srows, x0, prow, name, cuff_color, color, side, frill, s, frill_color)
    # 裾帯の色があれば袖口も同じリブにする。短い袖にはカフスを付けない
    cc = hem_band or cuff_color
    if cc and sleeve > 0.6:                          # カフス (折り返しの厚み + 縁 + ボタン)
        _cuff(f, hem_band, cc, prow, s, radial, end, name, side, n, srows, k)
    if frill:
        f.frill(name + "_cfrill", [p.copy() for p in end],
                [d * 0.45 + Vector((s, 0, 0)) for d in radial],
                radial, 0.028, None, "arm", lace=frill_color)


# {
#   "責務": {"_sleeves": "両袖を作る"},
#   "処理": ["袖の布を作る", "左右の袖を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "motif": "地模様の色", "sleeve": "袖丈 (0=なし、1=手首まで)", "ease": "体からのゆとり (m)", "sleeve_loose": "袖のふくらみ量", "puff": "肩のふくらみ (m)", "name": "作る部品の名前の接頭辞", "cuff_color": "カフスや袖口の色", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色", "hem_band": "裾と袖口のリブの色"},
#   "戻り値": []
# }
def _sleeves(f, color, stitch, motif, sleeve, ease, sleeve_loose, puff, name, cuff_color, frill,
             frill_color,
             hem_band):
    sm = _sleeve_cloth(f, color, stitch, motif)
    # 左右の袖を同じ布で作る
    for s in (1, -1):
        _sleeve(f, s, sleeve, ease, sleeve_loose, puff, name, sm, cuff_color, color, frill,
                frill_color, hem_band)


# ================================================================ 上着: 襟・フード・前立て
# {
#   "責務": {"_stand_collar": "詰め襟を作る"},
#   "処理": ["首に沿って立ち上げる", "縁の管とフリルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "neckline": "襟ぐりの輪の点", "neck": "襟ぐりの半径", "name": "作る部品の名前の接頭辞", "cm": "襟の布の材質", "frill_color": "フリルやレースの色", "frill": "フリルを付けるか", "outd": "襟ぐりの外向きの列"},
#   "戻り値": []
# }
def _stand_collar(f, neckline, neck, name, cm, frill_color, frill, outd):
    up = []                                    # 首に沿って立ち上げる
    for p in neckline:
        d = Vector((p.x, p.y - f.neck_y, 0))
        # 首の軸から首の太さの 0.92 倍以内に寄せる
        r = min(d.length, neck * 0.92)
        up.append(Vector((0, f.neck_y, p.z + 0.024)) + d.normalized() * r)
    # 首に沿う中間の段
    mid = [a.lerp(b, 0.45) + Vector((0, 0, -0.002)) for a, b in zip(neckline, up)]
    f.grid(name + "_collar", [neckline, mid, up], cm, "torso", 0.0007, part="collar")
    f.tube(name + "_collar_edge", up, 0.0018, f.mat(frill_color), "torso", closed=True)
    if frill:
        f.frill(name + "_nfrill", [p.copy() for p in up],
                [o * 0.5 + Vector((0, 0, 1)) for o in outd], outd,
                0.009, f.mat(frill_color), "torso", pleats=26)


# {
#   "責務": {"_fold_collar_half": "丸襟か尖った襟の片側を作る"},
#   "処理": ["襟ぐりから外へ折った面を作る", "縁取りを付ける", "レースを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "collar": "襟の種類", "neckline": "襟ぐりの輪の点", "outd": "襟ぐりの外向きの列", "on_cloth": "点を布の外へ出す関数", "name": "作る部品の名前の接頭辞", "cm": "襟の布の材質", "cc": "使う色", "frill": "フリルを付けるか", "inner": "体の内側の基準点", "frill_color": "フリルやレースの色"},
#   "戻り値": []
# }
def _fold_collar_half(f, s, collar, neckline, outd, on_cloth, name, cm, cc, frill, inner, frill_color):
    # 前の中心から後ろの中心まで、片側の点の番号
    idx = [(s * k) % N for k in range(0, N // 2 + 1)]
    flap = []
    for t in (0.0, 0.34, 0.67, 1.0):
        row = []
        for a, i in enumerate(idx):
            u = a / (len(idx) - 1)           # 0 = 前の中心, 1 = 後ろの中心
            w = 0.052
            if collar == "peter":
                # 丸襟は前の中心を細くして丸い先にする
                w *= 0.45 + 0.55 * smooth01(u / 0.14)
            else:
                # シャツ襟は前寄りに尖った先を作る
                w *= 0.55 + 0.9 * math.exp(-((u - 0.09) / 0.07) ** 2)
            p = neckline[i]
            # 襟ぐりから外へ倒しつつ下げる
            q = p + (outd[i] + Vector((0, 0, -0.55))).normalized() * (w * t)
            # 折り返しが身頃にめり込まないように少し浮かせる
            row.append(on_cloth(q, 0.004 + 0.003 * t) if t else p + Vector((0, 0, 0.004)))
        flap.append(row)
    f.grid(name + "_collar", flap, cm, "torso", 0.0008, loop=False, part="collar")
    edge = [r[-1] for r in flap]
    f.tube(name + "_collar_pipe", [r[0] for r in flap] + edge[1:], 0.002, f.mat(shade_of(cc, 0.9)),
           "torso",
           part="collar", line=0.0004)
    # シャツ襟と違い、丸襟だけに裾のレースを付ける
    if frill and collar == "peter":
        nout = [(p - inner).normalized() for p in edge]
        # 縁から外向きと、下へ向かう向きを作ってレースにする
        f.frill(name + "_collar_lace", [p + o * 0.001 for p, o in zip(edge, nout)],
                [(b - a).normalized() for a, b in zip(flap[-2], edge)], nout, 0.011, None, "torso",
                closed=False, pleats=22, part="collar", lace=frill_color)


# {
#   "責務": {"_rib_collar": "リブの襟を作る"},
#   "処理": ["襟ぐりを少し立ち上げて面にする", "上の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hem_band": "裾と袖口のリブの色", "color": "主な色 (sRGB 0-255)", "neckline": "襟ぐりの輪の点", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def _rib_collar(f, hem_band, color, neckline, name):
    rb = hem_band or color
    # 首側へ少しすぼめて 1.2cm 立ち上げる
    up = [Vector((p.x * 0.96, f.neck_y + (p.y - f.neck_y) * 0.96, p.z + 0.012)) for p in neckline]
    f.grid(name + "_neckrib", [neckline, up], f.cloth(rb, (("rib", 60, 0.8),), size=(1024, 64)),
           "torso", 0.0006,
           part="collar")
    f.tube(name + "_neckedge", up, 0.003, f.mat(rb), "torso", closed=True, part="collar")


# {
#   "責務": {"_hood": "背中に下がるフードを作る"},
#   "処理": ["後ろ側の襟ぐりから垂らす", "布を塗って面にする", "縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "neckline": "襟ぐりの輪の点", "tree": "当たり判定の BVH 木", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "name": "作る部品の名前の接頭辞", "cm": "襟の布の材質"},
#   "戻り値": []
# }
def _hood(f, neckline, tree, color, stitch, name, cm):
    # 首の後ろ側の点だけを使う
    back = [i for i in range(N) if math.cos(2 * math.pi * i / N) < 0.35]
    hrows = []
    for t in [k / 10 for k in range(11)]:
        row = []
        for a, i in enumerate(back):
            u = a / (len(back) - 1) * 2 - 1
            p = neckline[i]
            # 中央ほど下へ長く垂らす
            drop = 0.165 * (1 - abs(u) ** 1.8)
            q = Vector((p.x * (1 + 1.5 * math.sin(t * math.pi * 0.7)), p.y - 0.02 * t, p.z - drop * t))
            # 背中との隙間。フードの中ほどを一番ふくらませる
            gap = 0.006 + 0.017 * math.sin(math.pi * t) * (1 - u * u)
            # 背中側から身頃に当て、めり込むなら後ろへ逃がす
            loc = tree.ray_cast(Vector((q.x, -0.7, q.z)), Vector((0, 1, 0)))
            if loc[0] is not None and t > 0.15:
                q.y = min(q.y, loc[0].y - gap)
            row.append(q)
        hrows.append(row)
    hm = f.cloth(color, (("grad", 0.0, 1.0, shade_of(color), 0.45), ("vline", 0.5, 0.003, stitch, True),
                         ("fold", 0.30, 0.0, 1.0, 0.04, 0.10, 0.8),
                             ("fold", 0.70, 0.0, 1.0, 0.04, -0.10, 0.8),
                         ("hline", 0.93, 0.006, stitch, 50)))
    f.grid(name + "_hood", hrows, hm, "torso", 0.0009, loop=False, part="hood")
    # 開口の縁をぐるりと管で縁取る
    f.tube(name + "_hood_edge",
           [hrows[0][0]] + [r[0] for r in hrows] + [r[-1] for r in hrows[::-1]], 0.004, cm,
           "torso", part="hood")


# {
#   "責務": {"_collar": "襟の種類に応じて襟を作る"},
#   "処理": ["布と当たり判定を用意する", "詰め襟・丸襟や尖った襟・リブ・フードを作り分ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "collar_color": "襟の色", "color": "主な色 (sRGB 0-255)", "neckline": "襟ぐりの輪の点", "body_ob": "胴のオブジェクト", "collar": "襟の種類", "neck": "襟ぐりの半径", "name": "作る部品の名前の接頭辞", "frill_color": "フリルやレースの色", "frill": "フリルを付けるか", "hem_band": "裾と袖口のリブの色", "stitch": "ステッチの色"},
#   "戻り値": []
# }
def _collar(f, collar_color, color, neckline, body_ob, collar, neck, name, frill_color, frill,
            hem_band, stitch):
    cc = collar_color or color
    cm = f.cloth(cc,
                 (("grad", 0.5, 0.0, shade_of(cc), 0.35),
                  ("hline", 0.82, 0.014, shade_of(cc, 1.4), 60)))
    ncen = sum(neckline, Vector()) / N
    # 襟を倒す外向き
    outd = [Vector((p.x, p.y - ncen.y, 0)).normalized() for p in neckline]
    tree = BVHTree.FromPolygons([v.co for v in body_ob.data.vertices],
                                [list(p.vertices) for p in body_ob.data.polygons])
    inner = Vector((0, f.neck_y, f.z(1.28)))

    # {
    #   "責務": {"on_cloth": "点が布にめり込まないように浮かせる"},
    #   "処理": ["最も近い面を探す", "足りなければ外へ出す"],
    #   "引数": {"p": "対象の位置", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "点が布にめり込まないように浮かせる"}
    # }
    def on_cloth(p, gap):
        loc, nor, _, _ = tree.find_nearest(p)
        # 法線は胴の内側の点から見て外向きにそろえる
        if nor.dot(loc - inner) < 0:
            nor = -nor
        # 面との隙間が足りない点だけを持ち上げる
        return loc + nor * gap if (p - loc).dot(nor) < gap else p

    if collar == "stand":
        _stand_collar(f, neckline, neck, name, cm, frill_color, frill, outd)
    elif collar in ("peter", "shirt"):
        # 左右の襟を別々に作って、首の帯でつなぐ
        for s in (1, -1):
            _fold_collar_half(f, s, collar, neckline, outd, on_cloth, name, cm, cc, frill, inner,
                              frill_color)
        f.tube(name + "_neckband", [p + Vector((0, 0, 0.004)) for p in neckline], 0.003, cm,
               "torso", closed=True,
               part="collar")
    # 立ち襟、折り襟、リブの 3 通り。フードはリブの上に足す
    else:
        _rib_collar(f, hem_band, color, neckline, name)
    if collar == "hood":
        _hood(f, neckline, tree, color, stitch, name, cm)


# {
#   "責務": {"_placket": "前立てと両脇のフリルを付ける"},
#   "処理": ["胸の面に沿う帯の点を取る", "面にする", "フリルを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "neckline": "襟ぐりの輪の点", "hem_z": "裾の高さ", "body_ob": "胴のオブジェクト", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "name": "作る部品の名前の接頭辞", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色"},
#   "戻り値": []
# }
def _placket(f, neckline, hem_z, body_ob, color, stitch, name, frill, frill_color):
    # 襟ぐりの下から裾の少し上まで
    zt, zb = neckline[0].z - 0.012, hem_z + 0.008
    prow = []
    for k in range(29):
        z = zt + (zb - zt) * k / 28
        # 中央を高く、端を低くした 5 点で前立ての厚みを出す
        row = [f.surface(body_ob, x, z, gap=g) for x,
               g in ((-0.0125, 0.0012), (-0.0115, 0.0035), (0.0, 0.0042),
                                                            (0.0115, 0.0035), (0.0125, 0.0012))]
        # 身頃に当たらない段は飛ばす
        if all(p is not None for p in row):
            prow.append(row)
    if len(prow) > 3:
        pm = f.cloth(color,
                     (("vline", 0.16, 0.012, stitch, False), ("vline", 0.84, 0.012, stitch, False),
                             ("hline", 0.5, 0.001, stitch, 0)), size=(128, 512))
        f.grid(name + "_placket", prow, pm, "torso", 0.0006, loop=False, part="body")
        if frill:                                 # 前立ての両脇のフリル
            # ウエストより上だけにフリルを付ける
            zf = f.z(1.13)
            for s in (1, -1):
                # 左右の端の列を使う
                path = [r[0 if s < 0 else 4] for r in prow if r[0].z > zf]
                if len(path) > 3:
                    f.frill(name + "_placket_frill", path, [Vector((s, 0.15, 0))] * len(path),
                            [Vector((0, 1, 0))] * len(path), 0.022, None, "torso", closed=False,
                                lace=frill_color)


# ================================================================ 上着の入口
# ================================================================ 上着
# {
#   "責務": {"top": "シャツ・ブラウス・ジャケット・パーカーを作る"},
#   "処理": ["胴を作る", "肩を作る", "裾と袖と襟と前立てを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "hem_z": "裾の高さ", "sleeve": "袖丈 (0=なし、1=手首まで)", "ease": "体からのゆとり (m)", "collar": "襟の種類", "neck": "襟ぐりの半径", "collar_color": "襟の色", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色", "cuff_color": "カフスや袖口の色", "hem_band": "裾と袖口のリブの色", "drape": "胸の下で布が体に寄る強さ", "sleeve_loose": "袖のふくらみ量", "name": "作る部品の名前の接頭辞", "puff": "肩のふくらみ (m)", "placket": "前立てを付けるか", "stitch": "ステッチの色", "motif": "地模様の色"},
#   "戻り値": {"body_ob": "胴のオブジェクト"}
# }
@extras
def top(f, color=(250, 248, 252), hem_z=0.98, sleeve=1.0, ease=0.010, collar="peter", neck=0.040,
        collar_color=None, frill=False, frill_color=(255, 255, 255), cuff_color=None, hem_band=None,
        drape=0.45, sleeve_loose=0.0, name="top", puff=0.0, placket=True, stitch=None, motif=None):
    """シャツ・ブラウス・ジャケット・パーカー。
    hem_z: 裾の高さ。sleeve: 袖丈 (0=なし, 0.35=半袖, 1=手首まで)。ease: ゆとり。neck: 襟ぐりの半径。
    collar: "none" / "stand" (詰め襟) / "peter" (丸襟) / "shirt" (尖った襟) / "hood"。
    drape: 胸の下で布が体に寄る強さ (小さいほどゆったり)。frill: 襟ぐりと袖口にフリル。
    hem_band: 裾と袖口のリブの色。puff: 肩のふくらみ (m)。placket: 前立て。stitch: ステッチの色。motif: 地模様の色。
    """
    # 縫い目の色は指定が無ければ地色の影
    stitch = tuple(stitch or shade_of(color, 1.3))
    body_ops = _top_body_ops(color, stitch, motif)
    m = f.cloth(color, body_ops, size=(1024, 512))
    # ゆとりの指定は倍率を掛ける前の値で、ゆったりした服かを判定する
    loose = ease > 0.018
    ease *= CLOTH_EASE_SCALE
    thin = name in ("shirt",)                           # 上着の下に着る物はしわを立てない
    # 高さは基準の体の値なので、この体の高さへ読み替える
    hem_z, zy, cy = f.z(hem_z), f.z(1.29), f.cy
    low = f.z(0.9)
    # ---- 胴 (裾 → 脇の下)
    R, rows = _torso_rows(f, hem_z, zy, low, ease, cy, drape, thin, loose)
    # ---- 肩 (脇の下 → 襟ぐり): 胸の中の一点から見た外形に沿わせる
    neck, rows = _shoulder_rows(f, cy, zy, neck, R, ease, rows)
    body_ob = f.grid(name + "_body", rows, m, "torso", part="body")
    neckline = rows[-1]
    _top_hem(f, cy, rows, hem_band, name, color)

    # ---- 袖
    if sleeve > 0:
        _sleeves(f, color, stitch, motif, sleeve, ease, sleeve_loose, puff, name, cuff_color,
                 frill, frill_color, hem_band)

    # ---- 襟
    _collar(f, collar_color, color, neckline, body_ob, collar, neck, name, frill_color, frill,
            hem_band, stitch)

    # フードの服には前立てを付けない
    if placket and collar != "hood":                    # 前立て
        _placket(f, neckline, hem_z, body_ob, color, stitch, name, frill, frill_color)
    return body_ob


# ================================================================ スカート
# {
#   "責務": {"_skirt_dims": "スカートの丈・広がり・厚みを決める"},
#   "処理": ["style からひだの数を決める", "丈の指定を反映する", "飾りと広がりを丈に合わせる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "style": "形の種類", "pleats": "ひだの数", "waist_z": "ウエストの高さ", "length": "丈", "petticoat": "裾からのぞくレースの長さ", "tier": "裾の段をギャザー重ねにするか", "hem_line": "裾の少し上のラインの色", "frill": "フリルを付けるか", "flare": "裾の広がり"},
#   "戻り値": {"pleats": "ひだの数", "top_z": "上端の高さ", "base_len": "指定前の丈", "length": "丈", "short": "短い丈で飾りを縮める係数", "petticoat": "裾からのぞくレースの長さ", "tier": "裾の段をギャザー重ねにするか", "hem_line": "裾の少し上のラインの色", "bottom": "裾の高さ", "flare": "裾の広がり", "thick": "布の厚み"}
# }
def _skirt_dims(f, style, pleats, waist_z, length, petticoat, tier, hem_line, frill, flare):
    if style == "pleats" and not pleats:
        pleats = 20
    if style in ("flare", "tight"):
        pleats = 0
    top_z = f.z(waist_z)
    base_len = length
    f.skirt_used = True
    # 丈の指定 (基準の体の高さ) があれば、腰の高さから裾までの長さに直す
    if f.length:                                 # 0 はあとで隠すだけなので元の丈で作る
        length = waist_z - hem_ref(f.length, waist_z)
    short = min(length / 0.25, 1.0)              # 極端に短い丈は腰の飾り (ペプラム) になるので飾りも縮める
    # ペチコートは丈の 2 割まで
    petticoat = min(petticoat, length * 0.2)
    tier = tier and length >= 0.2
    hem_line = hem_line if length >= 0.15 else None
    bottom = f.z(waist_z - length)
    if petticoat or frill:                       # 床より下に出さない
        bottom = max(bottom, petticoat + 0.012 if petticoat else 0.034)
    flare *= short * SKIRT_FLARE_SCALE
    if f.flare is not None:
        flare = f.flare
    if length > 0.52:                            # 長いほど最低限の広がり (脚の太さから。歩きで突き抜けない)
        # 片脚の太さを高さ 0.80 の所で測る
        c = Vector((f.leg_x[0], 0.0, f.z(0.80)))
        leg_r = f._ray(f.legs[1], c, Vector((0, 1, 0)), 0.16) or 0.06
        flare = max(flare, leg_r * 1.3 * min((length - 0.52) / 0.45, 1.0))
    flare = max(flare, 0.0)
    thick = 0.0022 if f.thickness is None else f.thickness      # 布の厚み (裾に小口が見える)
    return pleats, top_z, base_len, length, short, petticoat, tier, hem_line, bottom, flare, thick


# {
#   "責務": {"_skirt_body_radii": "体の断面から、高さごとのスカートの半径を求める"},
#   "処理": ["体の断面を測る", "下ほど狭くならないようにする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "zs": "輪の高さの列", "n": "分割数", "ease": "体からのゆとり (m)", "cy": "胴の前後中心"},
#   "戻り値": {"R": "高さと角度ごとの半径"}
# }
def _skirt_body_radii(f, zs, n, ease, cy):
    R = []
    # 断面を測る間だけ下着の点を外し、終わったら戻す
    under, f.under = f.under, []          # 下に着た物のふくらみは包まない
    for z in zs:
        trees = [f.torso, f.legs[1], f.legs[-1]] if z < f.z(1.0) else [f.torso]
        # 体に沿わせる。ゆとりを大きくするとウエストが太って見える
        r = [x + min(ease, SKIRT_MAX_EASE) for x in f.section(trees, z, cy, n=n, default=0.05)]
        if R:
            # 下へ行くほど細くならないようにする
            r = [max(a, b) for a, b in zip(r, R[-1])]
        R.append(r)
    f.under = under
    return R


# {
#   "責務": {"_skirt_under_outer": "外に重ねる上着の下では、スカートを上着より内側にする"},
#   "処理": ["裾が下まで届く上着を選ぶ", "方向ごとに上着の内側の半径を測って上限にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "R": "高さと角度ごとの半径", "zs": "輪の高さの列", "n": "分割数", "top_z": "上端の高さ", "cy": "胴の前後中心"},
#   "戻り値": []
# }
def _skirt_under_outer(f, R, zs, n, top_z, cy):
    # 裾がベルトより 3.5cm 以上低い上の服が対象
    outer = [o for o in f.coll.objects if o.get("part") == "body"
             and min(v.co.z for v in o.data.vertices) < top_z - 0.035]
    for o in outer:
        tree = BVHTree.FromPolygons([v.co for v in o.data.vertices],
                                    [list(p.vertices) for p in o.data.polygons])
        for j, z in enumerate(zs):
            for i in range(n):
                a = 2 * math.pi * i / n
                hit = f._ray(tree, Vector((0, cy, z)), Vector((math.sin(a), math.cos(a), 0)), 0.3)
                if hit:
                    # スカートは外側の服より 1cm 内側に収める
                    R[j][i] = min(R[j][i], hit - 0.010)


# {
#   "責務": {"bridge_chest": "胸の左右のふくらみの間で、布が谷に張り付かずまっすぐ渡るようにする"},
#   "処理": ["高さごとに左右の一番高い点を探す", "二つを結んだ線より奥の頂点を線まで出す"],
#   "引数": {"objs": "身頃のオブジェクトの列", "low": "対象の下端の高さ", "high": "対象の上端の高さ", "cy": "胴の前後中心"},
#   "戻り値": [],
#   "副作用": {"身頃のメッシュ": "胸の間の頂点が前へ出る。脇と袖は動かさない"}
# }
def bridge_chest(objs, low, high, cy):
    for o in objs:
        # 胸の前側の点だけを対象にする
        front = [v for v in o.data.vertices if low - 0.01 < v.co.z < high + 0.01 and v.co.y > cy + 0.03]
        moves = []
        for v in front:
            if not (low < v.co.z < high and abs(v.co.x) < 0.07):
                continue
            # 同じ高さの左右の胸の一番前の点を結ぶ線より奥にある点を、線まで引き出す
            near = [w.co for w in front if abs(w.co.z - v.co.z) < 0.008]
            left = max((w for w in near if -0.10 < w.x < -0.015), key=lambda w: w.y, default=None)
            right = max((w for w in near if 0.015 < w.x < 0.10), key=lambda w: w.y, default=None)
            if left is None or right is None or not left.x < v.co.x < right.x:
                continue
            line = left.y + (right.y - left.y) * (v.co.x - left.x) / (right.x - left.x)
            if line > v.co.y:
                # 帯の上下の端では 2.5cm かけて効果を弱める
                fade = smooth01(min(v.co.z - low, high - v.co.z) / 0.025)
                moves.append((v, v.co.y + (line - v.co.y) * fade))
        for v, y in moves:
            v.co.y = y
        o.data.update()


# {
#   "責務": {"tuck_under_outer": "出来上がったスカートのうち、外に重ねる上着に覆われる部分を内側へ入れる"},
#   "処理": ["裾が下まで届く上着を選ぶ", "中心軸から光線を出して上着の位置を測る", "上着より外の頂点を内へ戻す"],
#   "引数": {"objs": "衣装の全オブジェクト", "cy": "胴の前後中心"},
#   "戻り値": [],
#   "副作用": {"スカートのメッシュ": "上着の下の頂点が内へ動く"}
# }
def tuck_under_outer(objs, cy):
    skirts = [o for o in objs if o.type == "MESH" and o.get("part") in ("skirt", "hem")]
    if not skirts:
        return
    # スカート類の上端
    top = max(v.co.z for o in skirts for v in o.data.vertices)
    for outer in (o for o in objs if o.type == "MESH" and o.get("part") == "body"):
        if min(v.co.z for v in outer.data.vertices) > top - 0.035:   # 中へ入れる丈の短い上着
            continue
        tree = BVHTree.FromPolygons([v.co for v in outer.data.vertices],
                                    [list(p.vertices) for p in outer.data.polygons])
        for o in skirts:
            for v in o.data.vertices:
                # 同じ高さの体の中心軸から外向きに調べる
                origin = Vector((0, cy, v.co.z))
                out = v.co - origin
                if out.length < 0.01:
                    continue
                hit = tree.ray_cast(origin, out.normalized(), 0.4)[0]
                # 上の服より 4mm 内側まで引き込む
                if hit and out.length > (hit - origin).length - 0.004:
                    v.co = origin + out.normalized() * ((hit - origin).length - 0.004)
            o.data.update()


# {
#   "責務": {"_skirt_tuck_tops": "上着の裾を、短ければスカートの内側へ、長ければ外側へそろえる"},
#   "処理": ["裾の高さで中に入れる服か重ねる服かを決める", "はみ出す頂点か、もぐる頂点を動かす"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "R": "高さと角度ごとの半径", "zs": "輪の高さの列", "n": "分割数", "top_z": "上端の高さ", "cy": "胴の前後中心"},
#   "戻り値": [],
#   "副作用": {"上着のメッシュ": "ウエストより下の頂点の位置を変える"}
# }
def _skirt_tuck_tops(f, R, zs, n, top_z, cy):
    for o in [o for o in f.coll.objects if o.get("part") == "body"]:
        # 裾がベルトの近くで終わる服は、中へ入れる服とみなす
        tucked = min(v.co.z for v in o.data.vertices) >= top_z - 0.035
        for v in o.data.vertices:
            if v.co.z >= top_z - 0.004:
                continue
            j = min(range(len(zs)), key=lambda k: abs(zs[k] - v.co.z))
            x, y = v.co.x, v.co.y - cy
            r = math.hypot(x, y)
            # その高さ・向きのスカートの半径
            edge = R[j][int(math.atan2(x, y) % (2 * math.pi) / (2 * math.pi) * n) % n]
            if not tucked:          # 外に重ねる上着は動かさない (スカートの方を内側へ入れる)
                continue
            # スカートより 4mm 内側に収める
            want = min(r, edge - 0.004)
            if r > 0 and want > 0:
                v.co.x, v.co.y = x * want / r, cy + y * want / r


# {
#   "責務": {"_skirt_radii": "高さごとのスカートの半径を求め、裾を入れる上着を収める"},
#   "処理": ["体の断面から半径を作る", "上着の裾を内側か外側へそろえる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "length": "丈", "pleats": "ひだの数", "top_z": "上端の高さ", "bottom": "裾の高さ", "ease": "体からのゆとり (m)", "cy": "胴の前後中心"},
#   "戻り値": {"k": "番号や係数", "n": "法線、または分割数", "zs": "輪の高さの列", "R": "高さと角度ごとの半径", "top_r": "ウエストの半径の列"}
# }
def _skirt_radii(f, length, pleats, top_z, bottom, ease, cy):
    # 丈 1m あたり 80 段 (最低 10 段)
    k = max(10, int(length * 80))
    # ひだ 1 本に 10 点以上を取る
    n = max(192, pleats * 10)
    zs = [top_z + (bottom - top_z) * j / (k - 1) for j in range(k)]
    R = _skirt_body_radii(f, zs, n, ease, cy)
    _skirt_under_outer(f, R, zs, n, top_z, cy)
    _skirt_tuck_tops(f, R, zs, n, top_z, cy)
    return k, n, zs, R, R[0]


# {
#   "責務": {"_skirt_cloth": "スカート本体の布の材質を作る"},
#   "処理": ["ひだ・タイト・ギャザーの陰影を選ぶ", "格子と地模様を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "pleats": "ひだの数", "style": "形の種類", "plaid": "格子柄の色", "stretch_": "丈の変化に合わせた模様の伸び率", "motif": "地模様の色", "motif_shape": "地模様の形", "motif_rows": "地模様の (段数, 始まり, 終わり)"},
#   "戻り値": {"stitch": "ステッチの色", "m": "使う材質 (まとめて渡すときは材質の辞書)"}
# }
def _skirt_cloth(f, color, pleats, style, plaid, stretch_, motif, motif_shape, motif_rows):
    # 上を濃く、下を明るくする
    main = [("grad", 0.35, 0.0, shade_of(color), 0.55), ("grad", 0.45, 1.0, light_of(color), 0.22)]
    if pleats:
        main.append(("pleat", pleats, 0.85))
    elif style == "tight":
        main += [("vline", 0.25, 0.0016, shade_of(color, 1.4), True),
                 ("vline", 0.75, 0.0016, shade_of(color, 1.4), True),
                 ("vline", 0.5, 0.0016, shade_of(color, 1.4), False)]
        # タイトは横じわを少しだけ入れる
        main += [("wrinkle", u_, 0.22, 0.07, 0.015, t_, 0.6) for u_,
                 t_ in ((0.1, 0.3), (0.9, -0.3), (0.4, 0.2), (0.6, -0.2))]
    else:
        for i in range(13):
            # 折り目の位置を sin でずらして不ぞろいにする
            u = (i + 0.72) / 13 + 0.012 * math.sin(i * 2.3)
            main.append(("fold", round(u, 4), 0.06 + 0.12 * (i % 3), 1.0, 0.020 + 0.004 * (i % 2),
                         0.012 * ((i % 4) - 1.5), 0.85))
        main.append(("gather", 52, 0.0, 0.13, 0.8))
    if plaid:                                  # 格子柄 (太い帯と細い線)。間隔は実寸で一定
        # stretch_ で割り、丈が変わっても柄の実寸が変わらないようにする
        step = 0.165 / stretch_
        for i in range(int(0.9 / step) + 1):
            main.append(("hline", round(0.10 + i * step, 4), round(0.022 / stretch_, 4),
                         tuple(plaid), 0))
            main.append(("hline", round(0.10 + (i + 0.42) * step, 4), round(0.004 / stretch_, 4),
                         light_of(plaid), 0))
        for i in range(20):
            main.append(("vline", round((i + 0.4) / 20, 4), 0.006, tuple(plaid), False))
    if motif:
        main.append(("motif", motif_shape, 40 if motif_shape == "cross" else 16,
                     max(1, round(motif_rows[0] * stretch_)), motif_rows[1], motif_rows[2],
                         tuple(motif), 0.75))
    # 裾の縫い目 2 本
    stitch = shade_of(color, 1.5)
    main += [("hline", 0.015, 0.004, stitch, 0)]
    m = f.cloth(color, main + [("hline", 0.955, 0.004, light_of(color), 150)], size=(1024, 512))
    return stitch, m


# {
#   "責務": {"_skirt_tier": "裾の段を作る"},
#   "処理": ["段の布を塗る", "面にする", "重ねなら継ぎ目を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "tier": "裾の段をギャザー重ねにするか", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "pleats": "ひだの数", "motif": "地模様の色", "motif_shape": "地模様の形", "name": "作る部品の名前の接頭辞", "low": "低い位置の輪や境目の高さ", "w": "幅、または重みを返す関数"},
#   "戻り値": []
# }
def _skirt_tier(f, tier, color, stitch, pleats, motif, motif_shape, name, low, w):
    # 段スカートは裾の段にギャザーを入れ、そうでなければ明るいぼかし
    hem_ops = [("gather", 58, 0.0, 0.55, 0.85) if tier else ("grad", 0.0, 1.0, light_of(color), 0.2),
               ("hline", 0.80, 0.008, light_of(color), 130), ("hline", 0.90, 0.006, stitch, 0)]
    if pleats:
        hem_ops.insert(0, ("pleat", pleats, 0.85))
    # 十字の柄は裾の段には入れない
    if motif and motif_shape != "cross":
        hem_ops.append(("motif", motif_shape, 16, 4, 0.05, 0.75, tuple(motif), 0.75))
    if tier:
        hem_ops += [("fold", round((i + 0.3) / 29, 4), 0.1, 1.0, 0.008, 0.0, 0.8) for i in range(29)]
    f.grid(name + "_tier", low, f.cloth(color, hem_ops, size=(1024, 256)), w, part="hem", hang=True)
    if tier:
        f.tube(name + "_tierseam", low[0], 0.0028, f.mat(shade_of(color, 0.6)), w, closed=True,
               part="hem", hang=True,
               line=0.0004)


# {
#   "責務": {"_skirt_band": "ウエストの帯を作る"},
#   "処理": ["帯の布を塗る", "輪を面にする", "上下の縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "band_color": "帯の色", "top_z": "上端の高さ", "cy": "胴の前後中心", "top_r": "ウエストの半径の列", "n": "法線、または分割数", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def _skirt_band(f, band_color, top_z, cy, top_r, n, name):
    bc = tuple(band_color)
    bm_ = f.cloth(bc,
                  (("hline", 0.16, 0.02, light_of(bc), 110),
                   ("hline", 0.84, 0.02, light_of(bc), 110),
                       ("grad", 0.2, 1.0, shade_of(bc), 0.5)), size=(1024, 128))
    # ベルトは 4 段の輪で、中ほどを外へ張らせて厚みを出す
    zz = (top_z + 0.022, top_z + 0.016, top_z - 0.020, top_z - 0.026)
    band = [[f.around(z, cy, 2 * math.pi * i / N, top_r[i * n // N] + g) for i in range(N)]
            for z, g in zip(zz, (0.0035, 0.0062, 0.0075, 0.005))]
    f.grid(name + "_band", band, bm_, "torso", 0.0007, part="sash")
    for row in (band[0], band[-1]):
        f.tube(name + "_bandedge", row, 0.0018, f.mat(shade_of(bc, 0.6)), "torso", closed=True,
               part="sash", line=0.0004)


# {
#   "責務": {"_skirt_line": "裾の少し上のラインを付ける"},
#   "処理": ["裾の段の輪を外へずらして帯にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "cy": "胴の前後中心", "low": "低い位置の輪や境目の高さ", "name": "作る部品の名前の接頭辞", "hem_line": "裾の少し上のラインの色", "w": "幅、または重みを返す関数"},
#   "戻り値": []
# }
def _skirt_line(f, cy, low, name, hem_line, w):
    # {
    #   "責務": {"at": "裾の段の輪を外へずらした点列を返す"},
    #   "処理": ["中心軸から外へ押し出す"],
    #   "引数": {"j": "番号", "o_": "外へ出す距離"},
    #   "戻り値": {"result": "裾の段の輪を外へずらした点列を返した値"}
    # }
    def at(j, o_):
        # 指定の段を、外へ少し出した点の列
        return [p + Vector((p.x, p.y - cy, 0)).normalized() * o_ for p in low[j]]
    # 裾から少し上の 2 段の間に線を置く
    a, b = max(len(low) - 6, 0), max(len(low) - 4, 1)
    f.grid(name + "_line", [at(a, 0.0022), at(b, 0.0022)], f.mat(hem_line), w, 0, part="hemline",
           hang=True)


# {
#   "責務": {"_skirt_petticoat": "裾からのぞくレースを付ける"},
#   "処理": ["裾の内側にフリルを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "end": "端の輪の点", "out": "外向きの列、または点の列", "name": "作る部品の名前の接頭辞", "petticoat": "裾からのぞくレースの長さ", "w": "幅、または重みを返す関数", "frill_color": "フリルやレースの色"},
#   "戻り値": []
# }
def _skirt_petticoat(f, end, out, name, petticoat, w, frill_color):
    # 裾の少し内側・上から下へレースを垂らす
    inner = [Vector((p.x, p.y, p.z + 0.018)) - o * 0.006 for p, o in zip(end, out)]
    f.frill(name + "_petti", inner, [o * 0.12 + Vector((0, 0, -1)) for o in out], out,
            petticoat + 0.018, None, w,
            hang=True, pleats=44, lace=frill_color)


# {
#   "責務": {"_skirt_rows": "本体と裾の段の輪を作る"},
#   "処理": ["下ほど円に近づけて広げる", "ひだかギャザーの凹凸を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "k": "番号や係数", "zs": "輪の高さの列", "R": "高さと角度ごとの半径", "n": "法線、または分割数", "flare": "裾の広がり", "thick": "布の厚み", "pleats": "ひだの数", "short": "短い丈で飾りを縮める係数", "amp_k": "ギャザーの深さの係数", "cy": "胴の前後中心", "top_r": "ウエストの半径の列", "cut": "裾の段との境目の番号", "tier": "裾の段をギャザー重ねにするか"},
#   "戻り値": {"rows": "輪 (点の列) の並び", "low": "低い位置の輪や境目の高さ"}
# }
def _skirt_rows(f, k, zs, R, n, flare, thick, pleats, short, amp_k, cy, top_r, cut, tier):
    # {
    #   "責務": {"ring": "スカートの 1 段の輪の点を作る"},
    #   "処理": ["半径を広げる", "ひだかギャザーの凹凸を足す"],
    #   "引数": {"j": "番号", "over": "甲の上の点を返す関数", "gathers": "ギャザーの波の数"},
    #   "戻り値": {"row": "点の列"}
    # }
    def ring(j, over=0.0, gathers=13):
        # t は腰 (0) から裾 (1) への割合
        t = j / (k - 1)
        z = zs[j]
        avg = sum(R[j]) / n
        row = []
        for i in range(n):
            th = 2 * math.pi * i / n
            # k2 は輪を円へ近づける度合い (最大 45%)
            k2 = smooth01((t - SKIRT_HIP) * 2.2) * 0.45   # 腰は体に沿わせ、その下から円に近づける
            r = R[j][i] + (max(avg, R[j][i]) - R[j][i]) * k2 + flare * max(0.0,
                (t - SKIRT_HIP) / (1 - SKIRT_HIP)) ** 1.2 + over + thick
            dz = 0.0
            if pleats:                               # 片ひだ: 山で一気に出て、次の山まで奥へ入る
                p = (i * pleats / n) % 1
                # 片側だけ急に立ち上がるのこぎり波でひだの段差を作る
                saw = 1 - p / 0.9 if p < 0.9 else (p - 0.9) / 0.1
                i_ = int(i * pleats / n)
                # ひだごとの深さを少し変える
                deep = 1 + 0.28 * math.sin(i_ * 2.7) + 0.14 * math.sin(i_ * 5.3 + 1)
                r += (0.002 + 0.021 * t) * saw * deep * smooth01(t * 6)
                r += 0.008 * t * t * math.sin(th * 5 + 0.8) * short
                dz = -(0.005 * saw + 0.006 * math.sin(th * 5 + 0.8)) * t ** 2 * short
            else:
                # ひだの無いスカートは、揺らいだ波でドレープを作る
                ph = th * gathers + 1.6 * math.sin(th * 3 + 0.5)
                amp = (0.0025 + 0.017 * t ** 1.2) * smooth01(t * 4) * amp_k
                r += amp * (
                            (0.5 + 0.5 * math.sin(ph)) ** 1.4 + 0.25
                    * (0.5 + 0.5 * math.sin(th * gathers * 2.3)) * t)
                dz = -0.006 * t ** 2 * (0.5 + 0.5 * math.sin(ph))
            # ウエストの半径より内側には入れない
            row.append(f.around(z + dz, cy, th, max(r, top_r[i])))
        return row

    rows = [ring(j) for j in range(cut + 1)]
    # 裾の 74% より下は別の帯にする。段スカートは 2 段重ね、少し外へ出してひだを細かくする
    low = [ring(j, 0.0045 if tier else 0.0, 29 if tier else 13)
           for j in range(cut - (2 if tier else 0), k)]
    return rows, low


# ================================================================ スカート
# {
#   "責務": {"skirt": "プリーツ・フレア・タイトのスカートを作る"},
#   "処理": ["寸法を決める", "本体と裾の段を作る", "帯とレースと裏地を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "length": "丈", "waist_z": "ウエストの高さ", "ease": "体からのゆとり (m)", "flare": "裾の広がり", "pleats": "ひだの数", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色", "band_color": "帯の色", "hem_line": "裾の少し上のラインの色", "name": "作る部品の名前の接頭辞", "petticoat": "裾からのぞくレースの長さ", "tier": "裾の段をギャザー重ねにするか", "motif": "地模様の色", "motif_shape": "地模様の形", "motif_rows": "地模様の (段数, 始まり, 終わり)", "plaid": "格子柄の色", "style": "形の種類"},
#   "戻り値": {"rows": "輪 (点の列) の並び"}
# }
@extras
def skirt(f, color=(56, 48, 66), length=0.50, waist_z=1.05, ease=0.014, flare=0.09, pleats=0,
          frill=False,
          frill_color=(255, 255, 255), band_color=None, hem_line=None, name="skirt", petticoat=0.0,
              tier=False,
          motif=None, motif_shape="cross", motif_rows=(9, 0.70, 0.93), plaid=None, style=None):
    """style: "pleats" / "flare" / "tight" (省略時は pleats の有無で決まる)。
    f.length / f.flare / f.thickness (outfits.set_skirt) があれば丈・広がり・厚みはそちらを使う。
    length: ウエストから裾まで (0.50 でひざ丈)。flare: 裾の広がり。pleats: ひだの数 (0=ギャザー)。
    band_color: ウエストの帯。hem_line: 裾の少し上のラインの色。下 1/4 は別の部品 "hem" (裾の段)。
    petticoat: 裾からのぞく内側のレースの長さ (m)。tier: 裾の段をギャザーの重ねにする。motif: 裾の地模様の色。
    """
    # 丈の読み替えと、短い丈や petticoat の制限をまとめて決める
    pleats, top_z, base_len, length, short, petticoat, tier, hem_line, bottom, flare, thick = _skirt_dims(
        f, style, pleats, waist_z, length, petticoat, tier, hem_line, frill, flare)
    cy = f.cy
    k, n, zs, R, top_r = _skirt_radii(f, length, pleats, top_z, bottom, ease, cy)
    # 全体の 74% の段までが上の布
    cut = round(k * 0.74)
    amp_k = 0.12 if style == "tight" else (1.5 if style == "flare" else 1.0)
    stretch_ = max(length / max(base_len, 0.2), 0.5)     # 地模様は丈を変えても同じ大きさ

    rows, low = _skirt_rows(f, k, zs, R, n, flare, thick, pleats, short, amp_k, cy, top_r, cut, tier)
    w = lambda p: f.skirt_weights(p)
    stitch, m = _skirt_cloth(f, color, pleats, style, plaid, stretch_, motif, motif_shape, motif_rows)
    f.grid(name, rows, m, w, part="skirt", hang=True)
    _skirt_tier(f, tier, color, stitch, pleats, motif, motif_shape, name, low, w)
    # 裾の端の点と、その外向き
    # 裾の切り口に管を回して布の厚みを見せる
    end = low[-1]
    out = [Vector((p.x, p.y - cy, 0)).normalized() for p in end]
    f.tube(name + "_hemedge", [p + o * 0.0008 for p, o in zip(end, out)], 0.0022,
           f.mat(shade_of(color, 0.4)), w,
           closed=True, part="hem", hang=True, line=0.0004)
    if band_color:
        _skirt_band(f, band_color, top_z, cy, top_r, n, name)
    # 裾ライン、ペチコート、フリルは指定があるときだけ
    if hem_line:
        _skirt_line(f, cy, low, name, hem_line, w)
    if petticoat:
        _skirt_petticoat(f, end, out, name, petticoat, w, frill_color)
    if frill:
        f.frill(name + "_frill", [p + o * 0.0015 for p, o in zip(end, out)],
                [o * 0.3 + Vector((0, 0, -1)) for o in out], out, min(0.034, length * 0.4 + 0.008),
                    None, w, hang=True, pleats=52, lace=frill_color)
    return rows


# ================================================================ ズボン
# {
#   "責務": {"_pants_hip": "ズボンの腰まわりを作る"},
#   "処理": ["布を塗る", "断面を積む", "股をふさいで面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "stitch": "ステッチの色", "color": "主な色 (sRGB 0-255)", "waist_z": "ウエストの高さ", "ease": "体からのゆとり (m)", "cy": "胴の前後中心", "name": "作る部品の名前の接頭辞"},
#   "戻り値": {"top_z": "上端の高さ", "R": "高さと角度ごとの半径", "rows": "輪 (点の列) の並び", "w": "幅、または重みを返す関数"}
# }
def _pants_hip(f, stitch, color, waist_z, ease, cy, name):
    hip_ops = [("noise", 0.14, 3), ("vline", 0.0, 0.003, stitch, True),
               ("vline", 0.25, 0.002, stitch, True),
               ("vline", 0.5, 0.003, stitch, True), ("vline", 0.75, 0.002, stitch, True),
                   ("hline", 0.10, 0.005, stitch, 90),
               ("hline", 0.70, 0.004, stitch, 90), ("wrinkle", 0.09, 0.74, 0.08, 0.035, 1.2, 0.8),
               ("wrinkle", 0.91, 0.74, 0.08, 0.035, -1.2, 0.8),
                   ("wrinkle", 0.5, 0.80, 0.10, 0.03, 0.0, 0.7)]
    m = f.cloth(color, hip_ops)
    # 腰の帯は指定のウエストから股の少し上 (高さ 0.845) まで
    top_z, crotch = f.z(waist_z), f.z(0.845)
    zs = [top_z - (top_z - crotch) * j / 14 for j in range(15)]
    R = []
    for z in zs:
        r = [x + ease for x in f.section([f.torso, f.legs[1], f.legs[-1]], z, cy, default=0.05)]
        # 下の段が上の段より 4mm を超えて細くならないようにする
        R.append([max(a, b - 0.004) for a, b in zip(r, R[-1])] if R else r)
    rows = [[f.around(z, cy, 2 * math.pi * i / N, R[j][i]) for i in range(N)] for j, z in enumerate(zs)]
    # 股の下で前後左右をすぼめて閉じる
    rows.append([Vector((p.x * 0.8, cy + (p.y - cy) * 0.62, crotch - 0.035)) for p in rows[-1]])
    w = lambda p: f.skirt_weights(p, 0.99, 0.15)
    f.grid(name + "_hip", rows, m, w, part="hip")
    return top_z, R, rows, w


# {
#   "責務": {"_pants_belt": "ウエストの帯・ベルト・バックル・ベルト通しを付ける"},
#   "処理": ["帯と革ベルトの面を作る", "バックルを付ける", "ベルト通しを並べる"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "band_color": "帯の色", "color": "主な色 (sRGB 0-255)", "cy": "胴の前後中心", "R": "高さと角度ごとの半径", "top_z": "上端の高さ", "name": "作る部品の名前の接頭辞", "stitch": "ステッチの色"},
#   "戻り値": {"metal": "金具の材質"}
# }
def _pants_belt(f, band_color, color, cy, R, top_z, name, stitch):
    bc = tuple(band_color or shade_of(color, 0.6))
    band = [[f.around(z, cy, 2 * math.pi * i / N, R[0][i] + g) for i in range(N)]
            # 帯は 4 段の輪で厚みを出し、ベルトはその外側に重ねる
            for z, g in ((top_z + 0.012, 0.003), (top_z + 0.009, 0.0055), (top_z - 0.022, 0.0065),
                         (top_z - 0.025, 0.004))]
    f.grid(name + "_band", band,
           f.cloth(bc, (("hline", 0.18, 0.02, stitch, 110), ("hline", 0.82, 0.02, stitch, 110)),
                                         size=(1024, 128)), "torso", 0.0007, part="sash")
    leather, metal = f.mat((92, 64, 72), gloss=0.4), f.mat((232, 214, 150), gloss=0.9)
    zb = top_z - 0.0065
    belt = [[f.around(z, cy, 2 * math.pi * i / N, R[0][i] + g) for i in range(N)]
            for z, g in ((zb + 0.010, 0.0065), (zb + 0.008, 0.0090), (zb - 0.008, 0.0095),
                         (zb - 0.010, 0.0070))]
    f.grid(name + "_belt", belt, leather, "torso", 0.0006, part="strap")
    front = belt[1][0] + Vector((0, 0.003, -0.008))
    # バックルは四角の管
    ux, uz = Vector((0.017, 0, 0)), Vector((0, 0, 0.013))
    f.tube(name + "_buckle", [front + ux + uz, front - ux + uz, front - ux - uz, front + ux - uz],
           0.0028, metal, "torso",
           closed=True, part="strap")
    # 番号は輪の点 (N=72)。前後左右に 6 か所
    for i in (5, 13, 28, 44, 59, 67):                  # ベルト通し
        o = Vector((math.sin(2 * math.pi * i / N), math.cos(2 * math.pi * i / N), 0))
        p = belt[1][i] + o * 0.002
        f.tube(name + "_loop",
               [p + Vector((0, 0, 0.011)), p + o * 0.0015, p - Vector((0, 0, 0.024))], 0.0035,
            f.mat(bc),
               "torso", part="sash")
    return metal


# {
#   "責務": {"_pants_front": "前あき・ポケットの口・ボタンを付ける"},
#   "処理": ["腰の当たり判定を作る", "縫い目の管とボタンを置く"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "rows": "輪 (点の列) の並び", "stitch": "ステッチの色", "top_z": "上端の高さ", "name": "作る部品の名前の接頭辞", "w": "幅、または重みを返す関数", "metal": "金具の材質"},
#   "戻り値": []
# }
def _pants_front(f, rows, stitch, top_z, name, w, metal):
    # 腰の面の上に線を置くために、光線を当てる木を作る
    hip_tree = BVHTree.FromPolygons([p for r in rows for p in r],
                                    [(j * N + i, j * N + (i + 1) % N, (j + 1) * N + (i + 1) % N,
                                      (j + 1) * N + i)
                                     for j in range(len(rows) - 1) for i in range(N)])

    # {
    #   "責務": {"onhip": "ズボンの腰の前面の点を返す"},
    #   "処理": ["光線を飛ばす", "面から浮かせる"],
    #   "引数": {"x": "左右方向の位置", "z": "高さ", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "ズボンの腰の前面の点を返した値"}
    # }
    def onhip(x, z, gap=0.004):
        h = hip_tree.ray_cast(Vector((x, 0.7, z)), Vector((0, -1, 0)))
        # 腰の面に当たらなければ None
        return None if h[0] is None else h[0] + Vector((0, gap, 0))

    thread = f.mat(stitch)
    fly = [onhip(x, top_z - d) for x,
           d in ((0.016, 0.028), (0.016, 0.075), (0.012, 0.098), (0.001, 0.112))]
    f.tube(name + "_fly", [p for p in fly if p], 0.0013, thread, "torso", part="hip", line=0)
    for s in (1, -1):                                   # 前ポケットの口
        # 前中心から脇へ曲がるポケット口の線
        path = [onhip(s * (0.050 + 0.048 * t ** 1.6), top_z - 0.028 - 0.062 * t ** 0.7)
                for t in (k_ / 8 for k_ in range(9))]
        f.tube(name + "_pocketline", [p for p in path if p], 0.0016, thread, w, part="hip", line=0)
    p = onhip(0.0, top_z - 0.036)
    if p:
        f.button(name + "_waistbtn", p, Vector((0, 1, 0)), 0.007, metal, "torso", part="strap")


# {
#   "責務": {"_leg_sections": "脚の高さごとの断面を測る"},
#   "処理": ["高さごとの脚の中心を決める", "角度ごとの半径を測る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "k": "番号や係数", "hi": "上端の高さ", "lo": "下端の高さ", "knee": "ひざの高さ", "ankle": "足首の高さ", "s": "左右の向き (1 は右、-1 は左)", "n": "法線、または分割数"},
#   "戻り値": {"legrows": "脚の断面 (中心, 半径) の列"}
# }
def _leg_sections(f, k, hi, lo, knee, ankle, s, n):
    legrows = []
    for j in range(k):
        z = hi + (lo - hi) * j / (k - 1)
        # u は脚の付け根からひざ、u2 はひざから足首への割合
        u = min(max((f.zs[3] - z) / (f.zs[3] - knee), 0), 1)
        u2 = min(max((knee - z) / (knee - ankle), 0), 1)
        # 高さに合わせて脚の中心の x を骨の位置から求める
        lx = interp(z, f.zs[1:4], f.leg_x[::-1])
        # 下へ行くほど中心を少し後ろへずらす
        c = Vector((s * lx, 0.001 - 0.008 * u - 0.024 * u2, z))
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            # 当たらない向きは 3cm にする
            ring.append(f._ray(f.legs[s], c, d, 0.16) or 0.03)
        legrows.append((c, ring))
    return legrows


# {
#   "責務": {"_leg_surface": "脚の断面からズボンの表面の点を作る"},
#   "処理": ["半径にゆとりを足す", "ひざ下を落とす", "内またと股下を調整する"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "legrows": "脚の断面 (中心, 半径) の列", "k": "番号や係数", "n": "法線、または分割数", "loose": "ゆったりさの指定", "s": "左右の向き (1 は右、-1 は左)"},
#   "戻り値": {"out": "外向きの列、または点の列"}
# }
def _leg_surface(f, legrows, k, n, loose, s):
    out, running = [], None
    for j, (c, ring) in enumerate(legrows):
        z = c.z
        # 上下の段の太い方を取り、くびれをならす
        ring = [max(legrows[q][1][i] for q in range(max(j - 1, 0), min(j + 2, k))) for i in range(n)]
        mean = sum(ring) / n
        t = smooth01((f.z(0.80) - z) / 0.30)
        # 平均の太さへ寄せて筒に近づけ、下へ行くほど loose 分を足す
        r = [max(x, x + (mean - x) * 0.7) + 0.007 + loose * t for x in ring]
        if z < f.z(0.50):                        # ひざ下はすとんと落とす
            # ひざ下は太さが一度広がったら (上限まで) 細らせない
            running = max(running or 0.0, sum(r) / n - 0.004)
            floor = min(running, 0.052 + loose)
            r = [max(x, floor) for x in r]
        row = []
        for i in range(n):
            a = 2 * math.pi * i / n
            p = c + Vector((math.sin(a), math.cos(a), 0)) * r[i]
            if p.x * s < 0.0015 and z > f.z(0.5):     # 内またが反対の脚へ入らない
                p.x = s * 0.0015
            if p.x * s < 0.02:                        # 股の下は少し重ねて、脚を細くしても隙間が開かないように
                p.x -= s * 0.02 * smooth01((z - f.z(0.72)) / 0.08) * min(1.0, (0.02 - p.x * s) / 0.018)
            row.append(p)
        out.append(row)
    return out


# {
#   "責務": {"_leg_wrinkles": "ひざ裏と足首のたまりじわを付ける"},
#   "処理": ["高さと角度に応じて外へ押し出す"],
#   "引数": {"out": "外向きの列、または点の列", "legrows": "脚の断面 (中心, 半径) の列", "n": "法線、または分割数", "knee": "ひざの高さ", "s": "左右の向き (1 は右、-1 は左)", "lo": "下端の高さ"},
#   "戻り値": []
# }
def _leg_wrinkles(out, legrows, n, knee, s, lo):
    for j, row in enumerate(out):                  # ひざ裏と足首のたまりじわ (外へだけ)
        z = legrows[j][0].z
        for i, q in enumerate(row):
            a = 2 * math.pi * i / n
            d = Vector((math.sin(a), math.cos(a), 0))
            # ひざの周り (高さ ±4cm) の横じわ
            g = 0.003 * math.exp(-((z - knee) / 0.04) ** 2) * max(0.0,
                math.sin((z - knee) * 210 + 2.2 * math.cos(a) * s))
            # 裾の 4.5cm 上のたまりじわ
            g += 0.0045 * math.exp(-((z - lo - 0.045) / 0.035) ** 2) * max(0.0,
                math.sin((z - lo) * 190 + 2.5 * math.sin(a * 2)))
            out[j][i] = q + d * g


# {
#   "責務": {"_leg_cloth": "脚の布を塗って面にする"},
#   "処理": ["色落ちと縫い目を並べる", "しわの線を足す", "面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "hi": "上端の高さ", "knee": "ひざの高さ", "lo": "下端の高さ", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "name": "作る部品の名前の接頭辞", "out": "外向きの列、または点の列", "leg_w": "脚のウェイトを返す関数", "side": "左右などの側の指定"},
#   "戻り値": []
# }
def _leg_cloth(f, hi, knee, lo, color, stitch, name, out, leg_w, side):
    # ひざの高さを UV の v に直す
    vk = min(max((hi - knee) / (hi - lo), 0.1), 0.9)
    leg_ops = [("noise", 0.14, 4), ("spot", 0.02, 0.22, 0.13, 0.24, light_of(color), 0.4),
               ("spot", 0.5, 0.20, 0.10, 0.20, light_of(color), 0.22),
               ("vline", 0.25, 0.0025, stitch, True), ("vline", 0.75, 0.0025, stitch, True),
               ("vline", 0.0, 0.001, light_of(color), False), ("grad", 0.55, 1.0, shade_of(color), 0.35)]
    # ひざの周りに置くしわ (u, ひざからの v のずれ, 傾き)
    for q, (uc, dv, tilt) in enumerate(((0.06, -0.035, 0.09), (0.93, -0.005, -0.08), (0.04, 0.03, -0.06),
                                         (0.50, -0.02, 0.10), (0.48, 0.02, -0.09), (0.55, 0.05, 0.05))):
        leg_ops.append(("wrinkle", uc, round(vk + dv, 4), 0.13, 0.008, tilt, 0.5))
    for uc, vc, tilt in ((0.05, 0.88, -0.10), (0.92, 0.91, 0.08), (0.30, 0.93, 0.10),
                         (0.55, 0.89, -0.07), (0.70, 0.94, 0.06)):
        leg_ops.append(("wrinkle", uc, vc, 0.15, 0.009, tilt, 0.55))
    f.grid(name + "_leg", out, f.cloth(color, leg_ops), leg_w, part="leg_" + side)


# {
#   "責務": {"_cargo_pocket": "外ももの貼りポケットを付ける"},
#   "処理": ["脚の面の一部を浮かせる", "ふたとボタンを足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "n": "法線、または分割数", "s": "左右の向き (1 は右、-1 は左)", "legrows": "脚の断面 (中心, 半径) の列", "out": "外向きの列、または点の列", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "name": "作る部品の名前の接頭辞", "leg_w": "脚のウェイトを返す関数", "side": "左右などの側の指定", "metal": "金具の材質"},
#   "戻り値": []
# }
def _cargo_pocket(f, n, s, legrows, out, color, stitch, name, leg_w, side, metal):
    # 外側の向きは左右で反対の番号になる
    outer = int(n * (0.25 if s > 0 else 0.75))
    patch = []                                      # 外ももの貼りポケットとふた
    # 9〜18 段目の外側 11 点を少し浮かせてポケットにする
    for j in range(9, 19):
        c = legrows[j][0]
        patch.append([out[j][i % n] + (out[j][i % n] - c).normalized() * 0.006
                      for i in range(outer - 5, outer + 6)])
    pm = f.cloth(color,
                 (("noise", 0.14, 5), ("vline", 0.08, 0.008, stitch, False),
                  ("vline", 0.92, 0.008, stitch, False),
                         ("hline", 0.92, 0.008, stitch, 18),
                             ("fold", 0.5, 0.2, 1.0, 0.07, 0.0, 0.8)), size=(256, 256))
    f.grid(name + "_cargo", patch, pm, leg_w, 0.0008, loop=False, part="leg_" + side)
    # ポケットの上端に重ねるふた
    flap = [[p + (p - legrows[9][0]).normalized() * g + Vector((0, 0, dz)) for p in patch[0]]
            for g, dz in ((0.0, 0.016), (0.004, 0.006), (0.004, -0.014))]
    f.grid(name + "_cargoflap", flap,
           f.cloth(shade_of(color, 0.35), (("hline", 0.82, 0.02, stitch, 18),), size=(256, 128)),
           leg_w, 0.0008, loop=False, part="leg_" + side)
    p = flap[1][5]
    f.button(name + "_cargobtn", p, p - Vector((legrows[9][0].x, legrows[9][0].y, p.z)), 0.0055,
             metal, leg_w,
             part="leg_" + side)


# {
#   "責務": {"_pants_cuff": "裾の折り返しを作る"},
#   "処理": ["裾の輪を外へ重ねて面にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "out": "外向きの列、または点の列", "legrows": "脚の断面 (中心, 半径) の列", "cuff_color": "カフスや袖口の色", "name": "作る部品の名前の接頭辞", "stitch": "ステッチの色", "leg_w": "脚のウェイトを返す関数"},
#   "戻り値": []
# }
def _pants_cuff(f, out, legrows, cuff_color, name, stitch, leg_w):
    end, c = out[-1], legrows[-1][0]
    cc = tuple(cuff_color)
    # 裾の 4 段を外へ浮かせて折り返しにする
    roll = [[p + (p - c).normalized() * g for p in row]
            for row, g in ((out[-4], 0.001), (out[-4], 0.0045), (out[-3], 0.0058), (out[-2], 0.0058),
                           (end, 0.0045), (end, 0.001))]
    f.grid(name + "_hem", roll, f.cloth(cc, (("noise", 0.14, 6), ("hline", 0.22, 0.02, stitch, 90),
                                             ("grad", 0.5, 1.0, shade_of(cc), 0.6)), size=(512, 128)),
           leg_w, 0.0007, part="hem")


# {
#   "責務": {"_pants_leg": "ズボンの片脚を作る"},
#   "処理": ["断面を測る", "表面としわを作る", "塗る", "ポケットと折り返しを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "ankle_z": "裾の高さ", "loose": "ゆったりさの指定", "color": "主な色 (sRGB 0-255)", "stitch": "ステッチの色", "name": "作る部品の名前の接頭辞", "metal": "金具の材質", "cuff_color": "カフスや袖口の色"},
#   "戻り値": []
# }
def _pants_leg(f, s, ankle_z, loose, color, stitch, name, metal, cuff_color):
    n, k = 40, 40
    side = "R" if s > 0 else "L"
    hi, lo = f.z(0.93), f.z(ankle_z)
    knee, ankle = f.zs[2], f.zs[1]
    legrows = _leg_sections(f, k, hi, lo, knee, ankle, s, n)
    out = _leg_surface(f, legrows, k, n, loose, s)
    # 股の近くは腰と太ももに、それより下は同じ側の脚の骨に重みを付ける
    zc = f.z(0.86)
    leg_w = (lambda side: lambda p: f.skirt_weights(p, 0.99, 0.15) if p.z > zc else f.weights_at(p,
        side))(side)
    _leg_wrinkles(out, legrows, n, knee, s, lo)
    _leg_cloth(f, hi, knee, lo, color, stitch, name, out, leg_w, side)
    _cargo_pocket(f, n, s, legrows, out, color, stitch, name, leg_w, side, metal)
    if cuff_color:
        _pants_cuff(f, out, legrows, cuff_color, name, stitch, leg_w)


# ================================================================ ズボン
# {
#   "責務": {"pants": "長ズボンやハーフパンツを作る"},
#   "処理": ["腰と帯を作る", "前の飾りを付ける", "左右の脚を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "ankle_z": "裾の高さ", "waist_z": "ウエストの高さ", "ease": "体からのゆとり (m)", "loose": "ゆったりさの指定", "cuff_color": "カフスや袖口の色", "band_color": "帯の色", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
@extras
def pants(f, color=(92, 104, 140), ankle_z=0.11, waist_z=1.04, ease=0.012, loose=0.010, cuff_color=None,
          band_color=None, name="pants"):
    """ankle_z: 裾の高さ (0.11=足首, 0.6=ハーフ)。ease: 腰まわりのゆとり。loose: 脚の太さのゆとり。"""
    ease *= CLOTH_EASE_SCALE
    cy = f.cy - 0.004
    # 青の強い (デニムらしい) 地色かで糸の色を変える
    stitch = (226, 176, 116) if color[2] > color[0] + 20 else shade_of(color, 1.5)     # 紺の生地は山吹色の糸
    top_z, R, rows, w = _pants_hip(f, stitch, color, waist_z, ease, cy, name)
    metal = _pants_belt(f, band_color, color, cy, R, top_z, name, stitch)
    _pants_front(f, rows, stitch, top_z, name, w, metal)
    for s in (1, -1):
        _pants_leg(f, s, ankle_z, loose, color, stitch, name, metal, cuff_color)


# ================================================================ ワンピース
# ================================================================ ワンピース
# {
#   "責務": {"dress": "上着とスカートを切り替えたワンピースを作る"},
#   "処理": ["top を作る", "skirt を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "length": "丈", "sleeve": "袖丈 (0=なし、1=手首まで)", "ease": "体からのゆとり (m)", "flare": "裾の広がり", "pleats": "ひだの数", "collar": "襟の種類", "collar_color": "襟の色", "neck": "襟ぐりの半径", "frill": "フリルを付けるか", "frill_color": "フリルやレースの色", "cuff_color": "カフスや袖口の色", "sash_color": "腰帯の色", "sleeve_loose": "袖のふくらみ量", "name": "作る部品の名前の接頭辞", "puff": "肩のふくらみ (m)", "tier": "裾の段をギャザー重ねにするか", "petticoat": "裾からのぞくレースの長さ", "motif": "地模様の色", "stitch": "ステッチの色"},
#   "戻り値": {"t": "0〜1 の割合、または点の一覧"}
# }
@extras
def dress(f, color=(42, 36, 52), length=0.51, sleeve=1.0, ease=0.009, flare=0.11, pleats=0,
          collar="stand",
          collar_color=None, neck=0.036, frill=False, frill_color=(255, 255, 255), cuff_color=None,
          sash_color=None, sleeve_loose=0.0, name="dress", puff=0.0, tier=False, petticoat=0.0,
              motif=None, stitch=None):
    """上着 + スカートをウエストで切り替えたワンピース。引数の意味は top / skirt と同じ。"""
    t = top(f, color, hem_z=1.02, sleeve=sleeve, ease=ease, collar=collar, neck=neck,
            collar_color=collar_color,
            # 上半身は top を丈短めで作り、下は skirt をつなぐ
            frill=frill, frill_color=frill_color, cuff_color=cuff_color, drape=0.9,
                sleeve_loose=sleeve_loose,
            name=name, puff=puff, motif=motif, stitch=stitch)
    skirt(f, color, length, ease=ease + 0.008, flare=flare, pleats=pleats, frill=frill,
          frill_color=frill_color,
          band_color=sash_color or color, name=name + "_skirt", tier=tier, petticoat=petticoat,
              motif=motif)
    return t


# ================================================================ 靴下
# {
#   "責務": {"_sock": "片脚の靴下を肌の面から作る"},
#   "処理": ["体を複製して片脚の肌だけ残す", "はき口で切る", "膨らませて材質と輪郭線を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "side": "左右などの側の指定", "s": "左右の向き (1 は右、-1 は左)", "top_z": "上端の高さ", "xmax": "靴下に残す左右の範囲", "ease": "体からのゆとり (m)", "color": "主な色 (sRGB 0-255)", "band": "はき口の色、または帯の点の列"},
#   "戻り値": []
# }
def _sock(f, name, side, s, top_z, xmax, ease, color, band):
    # 素体の肌を複製して、必要な所だけ残して靴下にする
    ob = f.body.copy()
    ob.data = f.body.data.copy()
    ob.name = "%s_%s_%s" % (f.prefix, name, side)
    f.coll.objects.link(ob)
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
    # 肌以外の面と、反対の脚の面を消す
    skin = {i for i, m in enumerate(ob.data.materials) if "SKIN" in m.name and "Body" in m.name
            and m.name[-5:] != "_line"}
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.material_index not in skin
                                                  or x.calc_center_median().x * s < 0])
    # 履き口と、折り返しの帯の下端で面を切って境目をまっすぐにする
    for z in (top_z, top_z - 0.012):
        geom = list(bm.faces) + list(bm.edges) + list(bm.verts)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    bmesh.ops.delete(bm, context="FACES", geom=[x for x in bm.faces if x.calc_center_median().z > top_z
                                                  or abs(x.calc_center_median().x) > xmax])
    # どの面にも属さない頂点を掃除する
    bmesh.ops.delete(bm, context="VERTS", geom=[v for v in bm.verts if not v.link_faces])
    bm.normal_update()
    # 肌から法線の向きに少し浮かせる。法線は動かす前に写しておく
    for v, n in [(v, v.normal.copy()) for v in bm.verts]:
        v.co += n * ease
    for x in bm.faces:
        # 上から 1.2cm を帯の材質 (番号 1) にする
        x.material_index = 1 if x.calc_center_median().z > top_z - 0.012 else 0
    bm.to_mesh(ob.data)
    bm.free()
    # 材質を入れ替えると番号が失われるので、控えておいて戻す
    idx = [p.material_index for p in ob.data.polygons]
    ob.data.materials.clear()
    ob.data.materials.append(f.mat(color))
    ob.data.materials.append(f.mat(band or color))
    ob.data.polygons.foreach_set("material_index", idx)
    ob["part"] = "socks_" + side
    f.V.add_outline(ob, 0.0007)


# ================================================================ 靴下
# {
#   "責務": {"socks": "肌に沿った靴下やタイツを作る"},
#   "処理": ["左右の靴下を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "top_z": "上端の高さ", "band": "はき口の色、または帯の点の列", "ease": "体からのゆとり (m)", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
@extras
def socks(f, color=(255, 252, 255), top_z=0.30, band=None, ease=0.0012, name="socks"):
    """肌に沿った靴下・タイツ。top_z: はき口の高さ (0.20=短い, 0.50=ひざ下, 0.71=ひざ上)。band: はき口の色。"""
    # 左右の脚ごとに、肌を切り出して作る
    top_z, xmax = f.z(top_z), 3.2 * f.leg_x[0]
    for s, side in ((1, "R"), (-1, "L")):
        _sock(f, name, side, s, top_z, xmax, ease, color, band)


# ================================================================ 靴 (旧式の作り方)
# {
#   "責務": {"_shoe_shape": "片足の甲と底の形を作る"},
#   "処理": ["前後ごとの足の断面を測る", "ならす", "甲と底の輪を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "feet": "足の頂点", "s": "左右の向き (1 は右、-1 は左)", "style": "形の種類", "sole_h": "底の厚み"},
#   "戻り値": {"y0": "かかと側の端", "n": "法線、または分割数", "k": "番号や係数", "sole": "底の輪の列", "upper": "甲の輪の列"}
# }
def _shoe_shape(f, feet, s, style, sole_h):
    pts = [p for p in feet if p.x * s > 0]
    # 足首より下の点から、つま先とかかとの位置を決める
    low = [p for p in pts if p.z < f.z(0.10)]
    y0, y1 = min(p.y for p in low) - 0.008, max(p.y for p in low) + 0.016
    k, n = 24, 28
    sec = []
    for j in range(k):
        y = y0 + (y1 - y0) * j / (k - 1)
        # 型ごとの履き口の高さの上限
        zcap = f.z({"loafer": 0.092, "strap": 0.082, "sneaker": 0.125}[style])
        near = [p for p in pts if abs(p.y - y) < 0.014 and p.z < zcap + 0.01]
        if not near:
            # 近くに点が無い断面は、前後位置が近い 4 点で代用する
            near = sorted(pts, key=lambda p: abs(p.y - y))[:4]
        xa, xb = min(p.x for p in near), max(p.x for p in near)
        # [内側の x, 外側の x, 上の高さ, 下の高さ]
        sec.append([xa, xb, min(max(p.z for p in near), zcap), min(p.z for p in near)])
    for _ in range(2):
        # 断面を 2 回ならして、指の間などのへこみを埋める
        sec = [sec[0]] + [[min(sec[j][0], (sec[j - 1][0] + sec[j + 1][0]) / 2),
                           max(sec[j][1], (sec[j - 1][1] + sec[j + 1][1]) / 2),
                           max(sec[j][2], (sec[j - 1][2] + sec[j + 1][2]) / 2), sec[j][3]]
                               for j in range(1, k - 1)] + [sec[-1]]
    upper, sole = [], []
    for j, (xa, xb, zt, zb) in enumerate(sec):
        y = y0 + (y1 - y0) * j / (k - 1)
        e = min(j, k - 1 - j) / 3.0
        # 端の 3 段で幅を 55% まで絞る
        round_ = math.sqrt(max(0.0, 1 - (1 - min(e, 1.0)) ** 2)) * 0.45 + 0.55   # 前後の端を丸める
        cx = (xa + xb) / 2
        # 足の幅に 6.5mm の余裕。最低でも半幅 22mm
        hw = max((xb - xa) / 2 + 0.0065, 0.022) * round_
        floor = max(sole_h, zb - 0.010)            # かかとは素体の足裏に合わせて底を厚く
        h = max(zt + 0.008 - floor, 0.016)
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n
            ca, sa = math.cos(a), math.sin(a)
            # 指数を 1 より小さくして、断面を角の丸い四角に近づける
            x = cx + hw * math.copysign(abs(ca) ** 0.6, ca)
            z = floor + (h * abs(sa) ** 0.75 if sa >= 0 else -0.004 * abs(sa))
            ring.append(Vector((x, y, z)))
        upper.append(ring)
        sw = hw + 0.0035
        base = floor - 0.001
        # 底は甲より 3.5mm 外に出し、下の角を少し内へ入れる
        sole.append([Vector((cx + sw, y, base)), Vector((cx + sw, y, base * 0.4)),
                     Vector((cx + sw * 0.94, y, 0.0)),
                     Vector((cx - sw * 0.94, y, 0.0)), Vector((cx - sw, y, base * 0.4)),
                         Vector((cx - sw, y, base))])
    return y0, n, k, sole, upper


# {
#   "責務": {"_shoe_shell": "甲と底を面にする"},
#   "処理": ["端をふさいで grid にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "upper": "甲の輪の列", "color": "主な色 (sRGB 0-255)", "gloss": "つやの強さ", "side": "左右などの側の指定", "sole": "底の輪の列", "sole_color": "底の色"},
#   "戻り値": []
# }
def _shoe_shell(f, name, upper, color, gloss, side, sole, sole_color):
    for nm, rows, col, g, part in ((name, upper, color, gloss, "shoes_" + side),
                                   (name + "_sole", sole, sole_color, 0.0, "sole")):
        # 前後の端は、重心へ集めた輪を足してふさぐ
        a = sum(rows[0], Vector()) / len(rows[0])
        b = sum(rows[-1], Vector()) / len(rows[-1])
        f.grid(nm, [[a] * len(rows[0])] + rows + [[b] * len(rows[-1])], f.mat(col, gloss=g), side,
               part=part)


# {
#   "責務": {"_shoe_welt": "こばと底の溝を付ける"},
#   "処理": ["底の輪の縁に沿って管を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "sole_color": "底の色", "color": "主な色 (sRGB 0-255)", "sole": "底の輪の列", "name": "作る部品の名前の接頭辞", "side": "左右などの側の指定"},
#   "戻り値": {"welt": "こばの材質", "thread": "糸の材質", "metal": "金具の材質"}
# }
def _shoe_welt(f, sole_color, color, sole, name, side):
    welt = f.mat(light_of(sole_color, 0.7))
    thread = f.mat(light_of(color, 0.9) if sum(color) < 400 else shade_of(color, 1.0))
    metal = f.mat((236, 218, 156), gloss=0.9)
    # 底の外周の点。右側を前向きに、左側を逆順に並べて 1 周にする
    ringw = [r[0] for r in sole] + [r[5] for r in sole[::-1]]                 # こば (底の縁の盛り上がり)
    f.tube(name + "_welt", ringw, 0.0032, welt, side, closed=True, part="sole", line=0.0005)
    f.tube(name + "_tread", [r[1] for r in sole] + [r[4] for r in sole[::-1]], 0.0017,
           f.mat(shade_of(sole_color, 1.3)),
           side, closed=True, part="sole", line=0)
    return welt, thread, metal


# {
#   "責務": {"_sneaker_toe": "スニーカーのつま先の切り替えを付ける"},
#   "処理": ["弧の縫い目を作る"],
#   "引数": {"seam": "縫い目を作る関数", "over": "甲の上の点を返す関数", "cx": "左右の中心", "welt": "こばの材質"},
#   "戻り値": []
# }
def _sneaker_toe(seam, over, cx, welt):
    seam([over(cx + 0.026 * math.cos(a), 0.066 + 0.014 * math.sin(a))
          for a in (math.pi * i / 14 for i in range(15))],
         0.0022, welt)                                                   # つま先の切り替え


# {
#   "責務": {"_sneaker_laces": "スニーカーの靴ひもと蝶結びを付ける"},
#   "処理": ["交差するひもを作る", "結び目を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "seam": "縫い目を作る関数", "over": "甲の上の点を返す関数", "cx": "左右の中心", "ac": "ベルトやひもの材質", "across": "甲を横切る点列を返す関数", "name": "作る部品の名前の接頭辞", "side": "左右などの側の指定"},
#   "戻り値": []
# }
def _sneaker_laces(f, seam, over, cx, ac, across, name, side):
    ys = [0.002, 0.014, 0.026, 0.038, 0.050]
    for q, y in enumerate(ys[:-1]):                                      # 交差するひも
        for sx in (1, -1):
            # 左右から交互に、次の段へ斜めに渡す
            seam([over(cx + sx * 0.012 * (1 - 2 * t / 6), y + (ys[q + 1] - y) * t / 6, 0.0045)
                  for t in range(7)],
                 0.0019, ac)
    seam(across(0.052, 0.016, 0.0045), 0.0019, ac)
    knot = over(cx, 0.001, 0.008)
    if knot:
        for sx in (1, -1):                                               # ちょう結び
            # 結び目から両側へ輪と垂れ先を描く折れ線
            f.tube(name + "_lace", [knot + Vector(d) for d in ((0, 0, 0), (sx * 0.014, -0.004, 0.009),
                   (sx * 0.020, 0.006, 0.002), (0, 0.002, 0), (sx * 0.010, 0.016, -0.004),
                       (sx * 0.016, 0.026, -0.012))],
                   0.0019, ac, side, part="strap")


# {
#   "責務": {"_sneaker_side": "スニーカーの片側の横ラインを付ける"},
#   "処理": ["側面に当てた点を結ぶ"],
#   "引数": {"tree": "当たり判定の BVH 木", "cx": "左右の中心", "sx": "左右の向き", "sole_h": "底の厚み", "seam": "縫い目を作る関数", "ac": "ベルトやひもの材質"},
#   "戻り値": []
# }
def _sneaker_side(tree, cx, sx, sole_h, seam, ac):
    for dz in (0.0, 0.011):
        # 靴の側面へ外から光線を当てて線の位置を取る。つま先の方ほど少し高くする
        pts = []
        for t in range(11):
            y = -0.030 + 0.075 * t / 10
            h = tree.ray_cast(Vector((cx + sx * 0.2, y, sole_h + 0.012 + dz + 0.020 * (t / 10) ** 2)),
                              Vector((-sx, 0, 0)))
            if h[0] is not None:
                pts.append(h[0] + Vector((sx * 0.0015, 0, 0)))
        seam(pts, 0.0026, ac)


# {
#   "責務": {"_strap_ribbon": "ストラップ靴の甲にリボンを付ける"},
#   "処理": ["リボンを作る", "衣装に移してウェイトを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "over": "甲の上の点を返す関数", "cx": "左右の中心", "name": "作る部品の名前の接頭辞", "side": "左右などの側の指定", "ac": "ベルトやひもの材質"},
#   "戻り値": []
# }
def _strap_ribbon(f, over, cx, name, side, ac):
    p = over(cx, 0.050, 0.006)
    if p:                                                                # 甲のリボン
        # VRoid 用の道具でリボンを作り、後から衣装の部品として取り込む
        f.V.bow(name + "_bow_" + side, p, Vector((0, 0.45, 1)).normalized(), 0.024, ac, tail=0.0)
        for o in [o for o in bpy.data.objects if o.name.startswith(name + "_bow_" + side)]:
            f.adopt(o)
            o.name = f.prefix + "_" + o.name
            o["part"] = "strap"
            f.bind(o, side)
            # Armature を先頭へ移し、輪郭線より先に変形させる
            o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"_strap_details": "ストラップ靴の甲の飾りを付ける"},
#   "処理": ["ベルトとバックルを付ける", "リボンを付ける", "縫い目を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "across": "甲を横切る点列を返す関数", "ac": "ベルトやひもの材質", "side": "左右などの側の指定", "over": "甲の上の点を返す関数", "cx": "左右の中心", "s": "左右の向き (1 は右、-1 は左)", "buckle": "バックルを作る関数", "seam": "縫い目を作る関数"},
#   "戻り値": []
# }
def _strap_details(f, name, across, ac, side, over, cx, s, buckle, seam):
    # 甲とつま先寄りの 2 本のベルト
    for y, rad in ((0.028, 0.0052), (-0.004, 0.0038)):
        f.tube(name + "_strap", across(y, 0.036, 0.003), rad, ac, side, part="strap")
    p = over(cx + s * 0.022, 0.028, 0.008)
    if p:
        buckle(p, 0.0075, Vector((1, 0, 0)))
    _strap_ribbon(f, over, cx, name, side, ac)
    seam([over(cx + 0.028 * math.cos(a), 0.062 + 0.020 * math.sin(a))
          for a in (math.pi * i / 14 for i in range(15))])


# {
#   "責務": {"_loafer_details": "ローファーの甲の飾りを付ける"},
#   "処理": ["U 字の縫い目を作る", "ベルトとバックルを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "over": "甲の上の点を返す関数", "cx": "左右の中心", "seam": "縫い目を作る関数", "color": "主な色 (sRGB 0-255)", "name": "作る部品の名前の接頭辞", "across": "甲を横切る点列を返す関数", "ac": "ベルトやひもの材質", "side": "左右などの側の指定", "sole_color": "底の色", "buckle": "バックルを作る関数"},
#   "戻り値": []
# }
def _loafer_details(f, over, cx, seam, color, name, across, ac, side, sole_color, buckle):
    u_ = [over(cx + 0.022 * math.sin(a), 0.052 + 0.030 * math.cos(a)) for a in
          (math.pi * (i / 16 - 0.5) * 1.5 for i in range(17))]
    seam(u_, 0.0022, f.mat(shade_of(color, 1.2)))                        # U 字の甲の縫い目
    f.tube(name + "_strap", across(0.034, 0.036, 0.003), 0.0062, ac, side, part="strap")
    # ベルトの上に重ねる縫い目
    seam([p + Vector((0, 0.001, 0.006)) for p in across(0.034, 0.011, 0.003)], 0.0018,
         f.mat(shade_of(sole_color, 1.2)))
    p = over(cx, 0.034, 0.010)
    if p:
        buckle(p, 0.006, Vector((1, 0, 0)))


# {
#   "責務": {"_heel_seam": "かかとの切り替えの縫い目を付ける"},
#   "処理": ["側面に当てた点を結ぶ"],
#   "引数": {"y0": "かかと側の端", "tree": "当たり判定の BVH 木", "cx": "左右の中心", "s": "左右の向き (1 は右、-1 は左)", "sole_h": "底の厚み", "seam": "縫い目を作る関数"},
#   "戻り値": []
# }
def _heel_seam(y0, tree, cx, s, sole_h, seam):
    heel = []                                                                # かかとの切り替え
    for t in range(9):
        # かかとの後ろを回る線。横から内へ向けて面に当てる
        y = y0 + 0.030 - 0.002 * t
        h = tree.ray_cast(Vector((cx + s * 0.2, y0 + 0.030 - 0.0012 * t * t,
                                  sole_h + 0.004 + 0.0055 * t)),
                          Vector((-s, 0, 0)))
        if h[0] is not None:
            heel.append(h[0] + Vector((s * 0.0012, 0, 0)))
    seam(heel)


# {
#   "責務": {"_shoe": "片足の靴を作る"},
#   "処理": ["形を作って面にする", "こばと飾りを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "s": "左右の向き (1 は右、-1 は左)", "feet": "足の頂点", "style": "形の種類", "sole_h": "底の厚み", "name": "作る部品の名前の接頭辞", "color": "主な色 (sRGB 0-255)", "gloss": "つやの強さ", "sole_color": "底の色", "accent": "ベルトやひもの色"},
#   "戻り値": []
# }
def _shoe(f, s, feet, style, sole_h, name, color, gloss, sole_color, accent):
    side = "R" if s > 0 else "L"
    # 形を作ってから、型ごとの飾りを甲の面へ貼る
    y0, n, k, sole, upper = _shoe_shape(f, feet, s, style, sole_h)
    _shoe_shell(f, name, upper, color, gloss, side, sole, sole_color)
    ac = f.mat(accent or sole_color, gloss=gloss)
    tree = BVHTree.FromPolygons([p for r in upper for p in r],
                                [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n,
                                  (j + 1) * n + i)
                                 for j in range(k - 1) for i in range(n)])

    # {
    #   "責務": {"over": "靴の甲の上面の点を返す"},
    #   "処理": ["真上から光線を飛ばす"],
    #   "引数": {"x": "左右方向の位置", "y": "前後方向の位置", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "靴の甲の上面の点を返した値"}
    # }
    def over(x, y, gap=0.0025):
        # 真上から下へ光線を当て、甲の表面の点を取る
        h = tree.ray_cast(Vector((x, y, 0.4)), Vector((0, 0, -1)))
        return None if h[0] is None else h[0] + Vector((0, 0, gap))

    cx = s * (f.leg_x[2] + 0.001)
    welt, thread, metal = _shoe_welt(f, sole_color, color, sole, name, side)

    # {
    #   "責務": {"across": "甲を左右に横切る点列を返す"},
    #   "処理": ["左右の点を甲に載せる"],
    #   "引数": {"y": "前後方向の位置", "half": "半分の幅", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "甲を左右に横切る点列を返した値"}
    # }
    def across(y, half=0.034, gap=0.0025):
        path = [over(cx + half * (i / 8 - 1), y, gap) for i in range(17)]
        # 甲を横切る点列。当たらない点は除く
        return [p for p in path if p is not None]

    # {
    #   "責務": {"seam": "点列に沿って縫い目の管を作る"},
    #   "処理": ["当たった点を管にする"],
    #   "引数": {"pts": "点の列", "r": "半径や距離", "m_": "材質"},
    #   "戻り値": []
    # }
    def seam(pts, r=0.0012, m_=thread):
        # 点が少なすぎる線は作らない
        pts = [p for p in pts if p is not None]
        if len(pts) > 2:
            f.tube(name + "_seam", pts, r, m_, side, part="shoes_" + side, line=0)

    # {
    #   "責務": {"buckle": "四角いバックルを作る"},
    #   "処理": ["4 隅を閉じた管で結ぶ"],
    #   "引数": {"p": "対象の位置", "size": "大きさ", "axis": "回転や腕の軸"},
    #   "戻り値": []
    # }
    def buckle(p, size, axis):
        # 四角い金具を管で作る
        u, v_ = axis * size, Vector((0, size * 0.8, 0))
        f.tube(name + "_buckle", [p + u + v_, p - u + v_, p - u - v_, p + u - v_], size * 0.28,
               metal, side,
               closed=True, part="strap")

    if style == "sneaker":
        _sneaker_toe(seam, over, cx, welt)
        _sneaker_laces(f, seam, over, cx, ac, across, name, side)
        for sx in (1, -1):                                                   # 横のライン
            _sneaker_side(tree, cx, sx, sole_h, seam, ac)
    elif style == "strap":
        _strap_details(f, name, across, ac, side, over, cx, s, buckle, seam)
    else:
        _loafer_details(f, over, cx, seam, color, name, across, ac, side, sole_color, buckle)
    _heel_seam(y0, tree, cx, s, sole_h, seam)


# ================================================================ 靴の入口と靴下の飾り
# ================================================================ 靴
# {
#   "責務": {"shoes": "ローファー・ストラップ靴・スニーカーを作る"},
#   "処理": ["足の頂点を集める", "左右の靴を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)", "sole_color": "底の色", "style": "形の種類", "accent": "ベルトやひもの色", "sole_h": "底の厚み", "gloss": "つやの強さ", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
@extras
def shoes(f, color=(120, 80, 70), sole_color=(70, 48, 48), style="loafer", accent=None, sole_h=0.018,
          gloss=0.5, name="shoes"):
    """style: "loafer" (甲が浅い) / "strap" (甲にベルト) / "sneaker" (ひも靴, 足首まで)。
    sole_h: 底の厚み。accent: ベルトやひもの色。
    """
    import shoe_parts                       # shoe_parts はこのモジュールを読むので、ここで読み込む
    shoe_parts.build_pair(f, color, sole_color, style, accent, sole_h, gloss, name)


# ================================================================ 靴下の飾り
# {
#   "責務": {"sock_trim": "靴下の口のレースとすねの編み上げを付ける"},
#   "処理": ["靴下を探す", "レースとひもを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "lace": "レースの色や材質", "laceup": "編み上げひもの色", "top_z": "上端の高さ", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def sock_trim(f, lace=None, laceup=None, top_z=0.34, name="socks"):
    """靴下のはき口のレースと、すねの編み上げひも。socks の後に呼ぶ。"""
    z = f.z(top_z)
    for s, side in ((1, "R"), (-1, "L")):
        # 先に socks で作った靴下が無ければ何もしない
        ob = next((o for o in f.coll.objects if o.name == "%s_%s_%s" % (f.prefix, name, side)), None)
        if ob is None:
            continue
        tree = BVHTree.FromPolygons([v.co for v in ob.data.vertices],
                                    [list(p.vertices) for p in ob.data.polygons])
        near = [v.co for v in ob.data.vertices if v.co.z > z - 0.02]
        # 履き口の少し下までの点の重心を、脚の中心にする
        c = sum(near, Vector()) / len(near)

        # {
        #   "責務": {"at": "靴下の表面の点を返す"},
        #   "処理": ["脚の中心へ光線を飛ばす"],
        #   "引数": {"a": "角度", "zz": "高さ", "gap": "面から浮かせる距離 (m)"},
        #   "戻り値": {"result": "靴下の表面の点を返した値"}
        # }
        def at(a, zz, gap=0.0025):
            d = Vector((math.sin(a), math.cos(a), 0))
            # 角度 a の外側から中心へ向けて、靴下の表面を取る
            h = tree.ray_cast(Vector((c.x, c.y, zz)) + d * 0.09, -d, 0.09)
            return None if h[0] is None else h[0] + d * gap

        if lace:
            path = [at(2 * math.pi * i / 36, z - 0.004) for i in range(36)]
            path = [p for p in path if p is not None]
            outs = [Vector((p.x - c.x, p.y - c.y, 0)).normalized() for p in path]
            f.frill(name + "_lace", path, [o * 0.55 + Vector((0, 0, -1)) for o in outs], outs,
                    0.022, None, side,
                    pleats=18, part="socks_" + side, lace=lace)
            f.tube(name + "_lacetie", path, 0.0022, f.mat(shade_of(lace, 0.9)), side, closed=True,
                   part="socks_" + side)
        if laceup:
            m = f.mat(laceup)
            # 足首の上 (0.14) から履き口の下までを 7 区間に分ける
            zs = [f.z(0.14) + (z - 0.03 - f.z(0.14)) * i / 7 for i in range(8)]
            for sa in (1, -1):
                # 左右に交互に振って編み上げの折れ線にする
                pts = [at(sa * (-1) ** i * 0.36, zz) for i, zz in enumerate(zs)]
                pts = [p for p in pts if p is not None]
                # 折れ線を細かく刻んでから面へ貼り直し、脚にめり込まないようにする
                dense = [a.lerp(b, t / 5) for a, b in zip(pts, pts[1:]) for t in range(5)] + pts[-1:]
                dense = [at(math.atan2(p.x - c.x, p.y - c.y), p.z) or p for p in dense]
                f.tube(name + "_laceup", dense, 0.0016, m, side, part="socks_" + side, line=0)


# ================================================================ スカートの丈
# {
#   "責務": {"hem_ref": "丈の指定を基準の体での裾の高さに直す"},
#   "処理": ["0〜1 に切り詰めて線形に変える"],
#   "引数": {"v": "縦方向の割合やベクトル", "waist": "ウエストの高さ"},
#   "戻り値": {"result": "丈の指定を基準の体での裾の高さに直した値"}
# }
def hem_ref(v, waist=1.05):
    """丈 (0 〜 1) → 基準の体での裾の高さ。0 = ウエスト、1 = 床すれすれ。"""
    # v=0 でウエスト、1 で高さ 0.035 (ほぼ床) になるように読み替える
    return waist + (0.035 - waist) * min(max(float(v), 0.0), 1.0)


# ================================================================ 小物の共通道具 (リボン・ひも・重ね着)
# ================================================================ 小物 (どの体型でも骨と服の表面から位置を決める)
# {
#   "責務": {"bow": "立体のリボンを衣装の部品として足す"},
#   "処理": ["リボンを作る", "衣装に移してウェイトを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "name": "作る部品の名前の接頭辞", "at": "付ける場所、または点を返す関数", "width": "幅", "rgb": "色 (sRGB 0-255)", "normal": "正面の向き", "tail": "垂れの長さの比", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)", "part": "部品名 (色・柄の指定に使う分類)", "knot": "結び目の位置や色", "hang": "腰から垂れる服の目印を付けるか"},
#   "戻り値": []
# }
def bow(f, name, at, width, rgb, normal=(0, 1, 0.1), tail=1.2, weights="torso", part="other",
        knot=None, hang=False):
    """立体のリボンを衣装の部品として足す。"""
    # V.bow は戻り値を使わず、増えたオブジェクトを調べて取り込む
    before = set(bpy.data.objects)
    f.V.bow(name, at, Vector(normal).normalized(), width, f.mat(rgb), tail=tail,
            heart_m=f.mat(knot, gloss=0.8) if knot else None)
    for o in sorted(set(bpy.data.objects) - before, key=lambda o: o.name):
        f.adopt(o)
        o.name = f.prefix + "_" + o.name
        o["part"] = part
        f.bind(o, weights, hang=hang)
        # Armature を先頭へ移し、輪郭線より先に変形させる
        o.modifiers.move(o.modifiers.find("arm"), 0)


# {
#   "責務": {"lacing": "服の前に編み上げひもとちょう結びを付ける"},
#   "処理": ["交差するひもとはと目を作る", "下端を結ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ob": "対象オブジェクト", "z0": "下端の高さ", "z1": "上端の高さ", "half": "半分の幅", "rgb": "色 (sRGB 0-255)", "rows": "輪 (点の列) の並び", "gap": "面から浮かせる距離 (m)", "weights": "ウェイトの取り方 (部位名か座標から重みを返す関数)"},
#   "戻り値": []
# }
def lacing(f, ob, z0, z1, half, rgb, rows=4, gap=0.0045, weights="torso"):
    """前の編み上げひも (はと目つき) と下のちょう結び。"""
    m, metal = f.mat(rgb), f.mat((232, 214, 150), gloss=0.9)
    zs = [z0 + (z1 - z0) * i / rows for i in range(rows + 1)]
    for sx in (1, -1):
        for a, b in zip(zs, zs[1:]):
            # 外側の x から中央へ、次の段へ斜めに渡す。左右で X 字に交差する
            pts = [f.surface(ob, sx * half * (1 - 2 * t / 6), a + (b - a) * t / 6, gap=gap)
                   for t in range(7)]
            f.tube("lacing", [p for p in pts if p], 0.0022, m, weights, part="strap")
        for z in zs:
            p = f.surface(ob, sx * half, z, gap=gap)
            if p:
                f.button("eyelet", p, Vector((0, 1, 0)), 0.0038, metal, weights, part="strap")
    p = f.surface(ob, 0.0, z0, gap=gap + 0.004)
    if p:
        bow(f, "lacing_bow", p, 0.020, rgb, tail=1.9, part="strap", weights=weights)


# {
#   "責務": {"layer": "服の外側の点を返す関数を作る"},
#   "処理": ["服の面をまとめて当たり判定にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "対象オブジェクトの列"},
#   "戻り値": {"lay": "点を服の外へ載せる関数"}
# }
def layer(f, obs):
    """服の外側の点を探す関数を返す: lay(p, gap) は p にいちばん近い布の面から gap だけ外の点。"""
    # 対象の服をまとめて 1 つの面の木にする
    verts, polys = [], []
    for o in obs:
        b = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        polys += [[b + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(verts, polys)

    # {
    #   "責務": {"lay": "点を近くの布の外へ移す"},
    #   "処理": ["投影か最近点で面を探す", "外向きに浮かせる"],
    #   "引数": {"p": "対象の位置", "gap": "面から浮かせる距離 (m)"},
    #   "戻り値": {"result": "点を近くの布の外へ移した結果"}
    # }
    def lay(p, gap=0.006):
        loc = None
        if abs(p.y) >= 0.25:                     # y=±0.3 の指定は「前/後ろから投影」
            d = -1.0 if p.y > 0 else 1.0
            # 正面か背面から光線を当てる。外れたら一番近い面を使う
            loc, nor, _, _ = tree.ray_cast(Vector((p.x, -d * 0.7, p.z)), Vector((0, d, 0)))
        if loc is None:
            loc, nor, _, _ = tree.find_nearest(p)
        # 法線は胴の中心軸から見て外向きにそろえる
        out = loc - Vector((0, f.cy, min(loc.z, f.z(1.27))))
        if nor.dot(out) < 0:
            nor = -nor
        return loc + nor * gap

    return lay


# ================================================================ 帽子
# {
#   "責務": {"head_frame": "頭の中心と髪の外側までの距離を返す関数を作る"},
#   "処理": ["中心を決める", "髪と顔の当たり判定を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit"},
#   "戻り値": {"c": "中心点、色、または表面の情報", "radius": "距離を返す関数"}
# }
def head_frame(f):
    """頭の中心と、向き d (単位ベクトル) で髪の外側までの距離を返す関数。"""
    # 頭の骨の付け根より 8.5cm 上を頭の中心にする
    c = f.arm.data.bones["J_Bip_C_Head"].head_local + Vector((0, 0.0, 0.085))
    trees = []
    for o in bpy.data.objects:
        # 帽子が避けるのは髪と顔
        hair = any(x.name.startswith("hair_") for x in o.users_collection) or o.name.startswith("Hair")
        if o.type == "MESH" and (hair or o.name == "Face") and len(o.data.polygons):
            co = [v.co for v in o.data.vertices]
            trees.append(BVHTree.FromPolygons(co, [list(p.vertices) for p in o.data.polygons]))

    # {
    #   "責務": {"radius": "指定方向の髪の外側までの距離を返す"},
    #   "処理": ["光線を飛ばして一番外を取る"],
    #   "引数": {"d": "向き", "default": "当たらない時の値"},
    #   "戻り値": {"result": "指定方向の髪の外側までの距離を返した値"}
    # }
    def radius(d, default=0.115):
        hits = []
        for t in trees:                          # 髪が重なっている所は一番外を取る
            # 0.17m 外から中心へ向けて撃ち、残りの距離を半径にする (上限 0.15m)
            h = t.ray_cast(c + d * 0.17, -d, 0.17)
            if h[0] is not None:
                hits.append(0.17 - h[3])
        return min(max(hits), 0.15) if hits else default

    return c, radius


HEADW = {"J_Bip_C_Head": 1.0}


# {
#   "責務": {"_beret": "ベレー帽の本体・帯・つまみを作る"},
#   "処理": ["輪を積んで面にする", "帯と軸を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ring": "輪の点列", "R": "高さと角度ごとの半径", "H": "帽子の高さ", "name": "作る部品の名前の接頭辞", "m": "使う材質 (まとめて渡すときは材質の辞書)", "wt": "ウェイトを返す関数", "band": "はき口の色、または帯の点の列", "base": "ならす前の断面の半径の列", "up": "立ち上げた襟の点", "color": "主な色 (sRGB 0-255)"},
#   "戻り値": []
# }
def _beret(f, ring, R, H, name, m, wt, band, base, up, color):
    # 半径と高さの組で、横へ膨らんで上が閉じる形を作る
    rows = [ring(R * 0.94, 0), ring(R * 1.22, H * 0.30), ring(R * 1.22, H * 0.66),
            ring(R * 0.90, H * 0.98),
            ring(R * 0.45, H * 1.12), ring(0.004, H * 1.16)]
    f.grid(name, rows, m, wt, part="hat")
    f.tube(name + "_band", ring(R * 0.95, 0.004), 0.007, f.mat(band), wt, closed=True, part="hat")
    f.tube(name + "_stalk", [base + up * (H * 1.15), base + up * (H * 1.15 + 0.022)], 0.004,
           f.mat(color), wt,
           part="hat")


# {
#   "責務": {"_straw_hat": "麦わら帽子の本体・帯・縁を作る"},
#   "処理": ["輪を積んで面にする", "帯と縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "ring": "輪の点列", "R": "高さと角度ごとの半径", "H": "帽子の高さ", "name": "作る部品の名前の接頭辞", "m": "使う材質 (まとめて渡すときは材質の辞書)", "wt": "ウェイトを返す関数", "band": "はき口の色、または帯の点の列", "color": "主な色 (sRGB 0-255)"},
#   "戻り値": []
# }
def _straw_hat(f, ring, R, H, name, m, wt, band, color):
    # 広いつば (R の 1.85 倍) から山へつなぐ
    rows = [ring(R * 1.85, -0.018), ring(R * 1.45, -0.002), ring(R * 1.02, 0.004),
            ring(R * 0.96, H * 0.55),
            ring(R * 0.78, H * 0.95), ring(R * 0.4, H * 1.08), ring(0.004, H * 1.1)]
    f.grid(name, rows, m, wt, part="hat")
    f.grid(name + "_band", [ring(R * 1.035, 0.008), ring(R * 1.0, H * 0.40)], f.mat(band), wt,
           part="hat")
    f.tube(name + "_edge", rows[0], 0.004, f.mat(shade_of(color, 0.7)), wt, closed=True, part="hat")


# {
#   "責務": {"hat": "ベレー帽か麦わら帽子を作る"},
#   "処理": ["頭の大きさを測る", "形ごとに作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "style": "形の種類", "color": "主な色 (sRGB 0-255)", "band": "はき口の色、または帯の点の列", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def hat(f, style="beret", color=(52, 60, 96), band=(222, 190, 110), name="hat"):
    """帽子。style: "beret" / "straw" (つば広)。"""
    # ベレー、麦わらの順に共通の材質と基準を用意してから作り分ける
    c, radius = head_frame(f)
    n = 48
    # 麦わらは編み目の柄、他は折り影
    m = f.cloth(color, (("grad", 0.3, 0.0, shade_of(color), 0.6),) +
                ((("motif", "diamond", 90, 22, 0.0, 1.0, shade_of(color, 0.8), 0.6),)
                 if style == "straw" else
                 (("fold", 0.2, 0.0, 1.0, 0.03, 0.05, 0.6), ("fold", 0.7, 0.0, 1.0, 0.03, -0.05, 0.6))))
    # ベレーは横と後ろへ傾けてかぶる
    up = Vector((0.10 if style == "beret" else 0.0, -0.22 if style == "beret" else -0.12,
                 1)).normalized()
    u = Vector((1, 0, 0))
    u = (u - up * u.dot(up)).normalized()
    v = up.cross(u)
    dirs = [u * math.cos(a) + v * math.sin(a) for a in (2 * math.pi * i / n for i in range(n))]
    # 帽子の軸の周りの髪の高さを調べ、いちばん出ている所に合わせる
    top_ = max(radius((up + d * t).normalized()) for d in dirs[::6] for t in (0.0, 0.4))
    # かぶる位置 (輪の基準) の高さ
    base = c + up * (top_ * (0.66 if style == "beret" else 0.55))
    R = max(radius((base + d * 0.09 - c).normalized()) for d in dirs[::4]) * 0.80 + 0.006
    H = top_ - (base - c).dot(up) + 0.012

    # {
    #   "責務": {"ring": "帽子の傾きに沿った輪の点列を返す"},
    #   "処理": ["半径と高さでずらす"],
    #   "引数": {"r": "半径や距離", "h": "高さや当たった結果"},
    #   "戻り値": {"result": "帽子の傾きに沿った輪の点列を返した値"}
    # }
    def ring(r, h):
        # 帽子の軸を中心にした半径 r、高さ h の輪
        return [base + d * r + up * h for d in dirs]

    wt = lambda p: HEADW
    if style == "beret":
        _beret(f, ring, R, H, name, m, wt, band, base, up, color)
    else:
        _straw_hat(f, ring, R, H, name, m, wt, band, color)


# ================================================================ かばん
# {
#   "責務": {"_bag_flap": "かばんのふたとボタンを作る"},
#   "処理": ["外側の面にふたを重ねる", "ボタンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "side": "左右などの側の指定", "half": "半分の幅", "name": "作る部品の名前の接頭辞", "color": "主な色 (sRGB 0-255)", "wt": "ウェイトを返す関数"},
#   "戻り値": []
# }
def _bag_flap(f, c, side, half, name, color, wt):
    face = c + Vector((side * (half.x + 0.002), 0, 0))
    # 体の外側の面にふたを重ねる
    flap = [[face + Vector((side * g, t * 0.058, dz)) for t in (i / 4 - 1 for i in range(9))]
            for dz, g in ((0.056, -0.004), (0.040, 0.004), (-0.002, 0.004))]
    f.grid(name + "_flap", flap,
           f.cloth(shade_of(color, 0.6), (("hline", 0.86, 0.02, light_of(color), 30),),
                   size=(256, 128)),
           wt, 0.0007, loop=False, part="bag")
    f.button(name + "_btn", face + Vector((side * 0.006, 0, 0.004)), Vector((side, 0, 0)), 0.008,
             f.mat((236, 214, 150), gloss=0.9), wt, part="bag")


# {
#   "責務": {"_bag_strap": "かばんの肩ひもを作る"},
#   "処理": ["前後の点列を服の外へ載せる", "ならして管にする"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "c": "中心点、色、または表面の情報", "half": "半分の幅", "x": "左右方向の位置", "side": "左右などの側の指定", "z": "高さ", "lay": "点を服の外へ載せる関数", "name": "作る部品の名前の接頭辞", "color": "主な色 (sRGB 0-255)"},
#   "戻り値": []
# }
def _bag_strap(f, c, half, x, side, z, lay, name, color):
    halves = []
    # 前後から肩へ向かって上がる点列を作り、中ほどは服の表面に沿わせる
    for y in (1, -1):                                   # 肩ひも: 反対の肩へ斜めがけ
        pts = [c + Vector((0, y * 0.045, half.z))]
        for k in range(1, 15):
            # 肩の上は真上へ、そこから背や胸は服に沿わせる
            t = k / 14
            q = Vector((x * (1 - t) - side * 0.075 * t, f.cy + y * 0.16 * (1 - max(0, t - 0.8) * 4),
                        # t が大きくなるほど肩の高さ (1.385) へ近づける
                        z + half.z + (f.z(1.385) - z - half.z) * t))
            pts.append(lay(q, 0.009) if t > 0.12 else q)
        halves.append(pts)
    path = halves[0] + halves[1][::-1]
    for _ in range(2):
        # 2 回ならしてから管にする
        path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1,
            len(path) - 1)] + [path[-1]]
    f.tube(name + "_strap", path, 0.0062, f.mat(shade_of(color, 0.8)), "torso", part="bag")


# {
#   "責務": {"bag": "腰の横に下げる肩かけかばんを作る"},
#   "処理": ["位置を決める", "本体とふたと肩ひもを作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "over": "甲の上の点を返す関数", "color": "主な色 (sRGB 0-255)", "side": "左右などの側の指定", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def bag(f, over, color=(120, 80, 62), side=-1, name="bag"):
    """肩かけかばん。over: ひもを沿わせる服のオブジェクトの列。腰の横に下げる。"""
    lay = layer(f, over)
    z = f.z(0.93)
    sk = [v.co for o in f.coll.objects if o.get("part") in ("skirt", "hip", "leg_R", "leg_L",
        "hem", "body")
          for v in o.data.vertices if abs(v.co.z - z) < 0.04]
    # 腰まわりの服の一番外より 3cm 外にかばんを置く
    x = (max((p.x * side for p in sk), default=0.16) + 0.030) * side
    c = Vector((x, f.cy - 0.01, z))
    half = Vector((0.026, 0.062, 0.055))
    wt = lambda p: {"J_Bip_C_Hips": 1.0}
    rows = []
    # k は横の大きさの割合、dz は高さの割合。指数 0.5 で角の丸い箱にする
    for k, dz in ((0.6, -1.0), (0.95, -0.9), (1.0, -0.4), (1.0, 0.5), (0.92, 0.9), (0.5, 1.0)):
        rows.append([c + Vector((half.x * k * math.copysign(abs(math.cos(a)) ** 0.5, math.cos(a)),
                                 half.y * k * math.copysign(abs(math.sin(a)) ** 0.5, math.sin(a)),
                                     half.z * dz))
                     for a in (2 * math.pi * i / 24 for i in range(24))])
    ends = lambda r: [sum(r, Vector()) / len(r)] * len(r)
    m = f.cloth(color,
                (("grad", 0.6, 0.0, shade_of(color), 0.6),
                 ("hline", 0.55, 0.008, light_of(color), 90)))
    f.grid(name, [ends(rows[0])] + rows + [ends(rows[-1])], m, wt, part="bag")
    _bag_flap(f, c, side, half, name, color, wt)
    _bag_strap(f, c, half, x, side, z, lay, name, color)


# ================================================================ セーラー襟・ネクタイ・前開き
# {
#   "責務": {"sailor_collar": "前が V で後ろが四角いセーラー襟を付ける"},
#   "処理": ["輪郭点を決める", "服の外に面を作る", "縁を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body_ob": "胴のオブジェクト", "color": "主な色 (sRGB 0-255)", "line": "輪郭線の太さ、または線を作る関数", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def sailor_collar(f, body_ob, color=(46, 58, 104), line=(250, 250, 255), name="sailor"):
    """セーラー襟: 前は V、後ろは四角。白線 2 本。"""
    lay = layer(f, [body_ob])
    z = f.z
    nk = f.arm.data.bones["J_Bip_C_Neck"].head_local
    m = f.cloth(color, (("hline", 0.72, 0.022, line, 0), ("hline", 0.86, 0.016, line, 0),
                        ("grad", 0.45, 0.0, shade_of(color), 0.5)))
    s0 = z(1.375)
    for s in (1, -1):
        # (x, 前後の指定, z) の列。襟の内側と外側の輪郭
        inner = [(0.000, 0.3, z(1.245)), (0.018, 0.3, z(1.30)), (0.032, 0.3, z(1.35)),
                 (0.045, nk.y + 0.02, s0 + 0.02),
                 (0.040, nk.y - 0.06, z(1.39)), (0.000, -0.3, z(1.385))]
        outer = [(0.006, 0.3, z(1.222)), (0.062, 0.3, z(1.285)), (0.095, 0.3, z(1.345)),
                 (0.108, f.cy, s0 + 0.03),
                 (0.100, -0.3, z(1.245)), (0.000, -0.3, z(1.245))]
        # 輪郭を 25 点に取り直して、内外の点を対応させる
        dense = lambda pts: f.V.resample([Vector((s * x, y, zz)) for x, y, zz in pts], 25)
        a, b = dense(inner), dense(outer)
        # 内側から外側へ 9 列。外ほど服から少し浮かせる
        rows = [[lay(p.lerp(q, t), 0.005 + 0.004 * t) for p, q in zip(a, b)]
                for t in (i / 8 for i in range(9))]
        f.grid(name + "_collar", rows, m, "torso", 0.0008, loop=False, part="collar")
        f.tube(name + "_collar_pipe", rows[-1], 0.0018, f.mat(shade_of(color, 0.7)), "torso",
               part="collar", line=0.0003)


# {
#   "責務": {"necktie": "ネクタイと結び目を作る"},
#   "処理": ["帯の点を服の外へ載せる", "結び目を足す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "body_ob": "胴のオブジェクト", "z0": "下端の高さ", "length": "丈", "color": "主な色 (sRGB 0-255)", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def necktie(f, body_ob, z0, length, color=(150, 46, 66), name="tie"):
    lay = layer(f, [o for o in f.coll.objects if o.get("part") in ("body", "collar")] or [body_ob])
    rows = []
    for k in range(15):
        t = k / 14
        # 下へ行くほど幅を広げ、下の 14% で尖らせる
        w = 0.010 + 0.016 * t if t < 0.86 else max(0.024 * (1 - t) / 0.14, 0.001)
        rows.append([lay(Vector((dx * w, 0.3, z0 - length * t)), 0.011) for dx in (-1, -0.5, 0, 0.5, 1)])
    f.grid(name, rows, f.cloth(color, (("vline", 0.5, 0.004, shade_of(color), False),
                                       ("motif", "diamond", 4, 10, 0.0, 1.0, light_of(color),
                                        0.7)), size=(128, 512)),
           "torso", 0.0008, loop=False, part="other")
    f.tube(name + "_knot",
           [lay(Vector((dx, 0.3, z0 + 0.004)), 0.013) for dx in (-0.012, 0.0, 0.012)], 0.010,
           f.mat(color), "torso", part="other")


# {
#   "責務": {"_cut_front": "上着の胸の面を V 字に削る"},
#   "処理": ["範囲内の面を各オブジェクトから消す"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "obs": "対象オブジェクトの列", "zv": "V の下端の高さ", "half": "半分の幅"},
#   "戻り値": []
# }
def _cut_front(f, obs, zv, half):
    for o in obs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        gone = []
        for x in bm.faces:
            c = x.calc_center_median()
            # 前側の、zv より上で開き幅の内側にある面を消して V 字に開ける
            if c.y > f.cy and c.z > zv and abs(c.x) < half(c.z):
                gone.append(x)
        bmesh.ops.delete(bm, context="FACES", geom=gone)
        bm.to_mesh(o.data)
        bm.free()


# {
#   "責務": {"_lapels": "左右のラペルを作る"},
#   "処理": ["開きの縁に沿う面を作る", "縁の管を付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "zv": "V の下端の高さ", "half": "半分の幅", "lay": "点を服の外へ載せる関数", "m": "使う材質 (まとめて渡すときは材質の辞書)", "edge": "縁の色や点の列"},
#   "戻り値": []
# }
def _lapels(f, zv, half, lay, m, edge):
    for s in (1, -1):
        rows = []
        for k in range(17):
            t = k / 16
            zz = zv + (f.z(1.385) - zv) * t
            x0 = half(zz)
            # 襟の幅。下から広がり、t=0.78 で切れ込みを入れ、上端へ向けて細くする
            w = 0.006 + 0.030 * smooth01(t * 1.6) * (1 - 0.45 * math.exp(-((t - 0.78) / 0.05) ** 2)) \
                * (1 - 0.6 * max(0, t - 0.82) / 0.18)
            rows.append([lay(Vector((s * (x0 + w * q), 0.3, zz)), 0.006 + 0.003 * math.sin(q * math.pi))
                         for q in (0, 0.33, 0.66, 1)])
        f.grid("lapel", rows, m, "torso", 0.0008, loop=False, part="collar")
        f.tube("lapel_pipe", [r[-1] for r in rows], 0.0015, f.mat(edge), "torso", part="collar", line=0)


# {
#   "責務": {"jacket_open": "上着の胸を V に開けてラペルとボタンを付ける"},
#   "処理": ["胸を削る", "ラペルを作る", "ボタンを付ける"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "before": "作る前のオブジェクトの集合", "z_v": "V の下端の高さ", "half_top": "上端の開きの半幅", "lapel": "ラペルの色", "edge": "縁の色や点の列", "buttons": "ボタンの数"},
#   "戻り値": {"body_ob": "胴のオブジェクト"}
# }
def jacket_open(f, before, z_v, half_top, lapel=(52, 60, 96), edge=(222, 190, 110), buttons=2):
    """before より後に作った上着の胸を V に開け、襟 (ラペル) と打ち合わせのボタンを付ける。"""
    obs = [o for o in f.coll.objects if o not in before]
    # 開き幅は zv で 0、首元 (1.41) で half_top
    zv, zt = f.z(z_v), f.z(1.41)
    half = lambda zz: half_top * min(max((zz - zv) / (zt - zv), 0), 1)
    # 開き幅は高さで変わる関数にして、切る処理と襟で共用する
    # 先に身頃を切ってから、その切り口に沿って襟を付ける
    _cut_front(f, obs, zv, half)
    body_ob = next(o for o in obs if o.name.endswith("_body"))
    lay = layer(f, [body_ob])
    m = f.cloth(lapel,
                (("vline", 0.5, 0.002, light_of(lapel), False),
                 ("grad", 0.4, 1.0, shade_of(lapel), 0.4)),
                size=(256, 512))
    _lapels(f, zv, half, lay, m, edge)
    # 前合わせの横に金ボタンを並べる
    for k in range(buttons):
        p = f.surface(body_ob, 0.016, zv - 0.028 - 0.048 * k, gap=0.008)
        if p:
            f.button("jbutton", p, Vector((0, 1, 0)), 0.0085, f.mat(edge, gloss=0.9))
    return body_ob


# ================================================================ 下駄
# {
#   "責務": {"geta": "下駄の台と歯と鼻緒を作る"},
#   "処理": ["足を測る", "板と鼻緒を作る"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "wood": "木の色", "thong": "鼻緒の色", "name": "作る部品の名前の接頭辞"},
#   "戻り値": []
# }
def geta(f, wood=(196, 150, 104), thong=(206, 70, 96), name="geta"):
    """下駄。台と歯と鼻緒。"""
    feet = [co for co, _ in f.wv if co.z < f.z(0.10)]
    for s in (1, -1):
        side = "R" if s > 0 else "L"
        pts = [p for p in feet if p.x * s > 0]
        # 足の点から台の前後と左右の大きさを決める
        y0, y1 = min(p.y for p in pts) - 0.010, max(p.y for p in pts) + 0.012
        xa, xb = min(p.x for p in pts) - 0.006, max(p.x for p in pts) + 0.006
        cx, hw = (xa + xb) / 2, (xb - xa) / 2
        # 台の上面の高さ。足裏に合わせ、最低 16mm
        top_ = max(min(p.z for p in pts) - 0.003, 0.016)

        # {
        #   "責務": {"slab": "直方体の板を作る"},
        #   "処理": ["輪を並べて面にする", "平らな陰影にする"],
        #   "引数": {"nm": "名前", "ya": "前後の端", "yb": "前後のもう一方の端", "za": "下面の高さ", "zb": "下端の高さ", "w": "幅、または重みを返す関数", "part": "部品名 (色・柄の指定に使う分類)"},
        #   "戻り値": []
        # }
        def slab(nm, ya, yb, za, zb, w, part):
            # 四角い断面を前後に伸ばした箱
            ring = lambda y: [Vector((cx + w * i, y, zz)) for i,
                              zz in ((-1, zb), (1, zb), (1, za), (-1, za))]
            mid = lambda y: [Vector((cx, y, (za + zb) / 2))] * 4
            ob = f.grid(nm, [mid(ya), ring(ya), ring(yb), mid(yb)], f.mat(wood), side, 0.0008, part=part)
            for p in ob.data.polygons:
                # 木の角が丸く見えないように平らな面にする
                p.use_smooth = False

        slab("%s_%s" % (name, side), y0, y1, top_ - 0.011, top_, hw, "shoes_" + side)
        # 前寄りと後ろ寄りの 2 枚の歯
        for i, y in enumerate((y0 + 0.035, y1 - 0.045)):
            slab("%s_tooth%d_%s" % (name, i, side), y - 0.011, y + 0.011, 0.0, top_ - 0.010,
                 hw * 0.9, "sole")
        # つま先の高さより上に鼻緒を通す
        toe = max(p.z for p in pts if p.y > y1 - 0.075)
        post = Vector((cx - s * 0.006, y1 - 0.038, max(toe, top_) + 0.004))
        for e in (1, -1):
            mid = Vector((cx + e * hw * 0.55, y1 - 0.080, max(toe, top_) + 0.016))
            f.tube("%s_thong_%s" % (name, side),
                   [post, mid, Vector((cx + e * hw * 0.92, y0 + 0.085, top_ + 0.002))],
                   0.0052, f.mat(thong), side, part="strap")


# ================================================================ 一覧に出す組み合わせ
# ================================================================ 組み合わせ用の部品
# {
#   "責務": {"plain_top": "半袖の無地 T シャツを作る"},
#   "処理": ["top を呼ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "color": "主な色 (sRGB 0-255)"},
#   "戻り値": []
# }
def plain_top(f, color=(250, 249, 246)):
    # 袖の短い無地の上着
    top(f, color, hem_z=1.02, sleeve=0.40, ease=0.010, collar="none", neck=0.043, drape=0.5,
        placket=False,
        sleeve_loose=0.006)


# {
#   "責務": {"mini": "太もも丈のスカートを作る"},
#   "処理": ["帯の色を決める", "skirt を呼ぶ"],
#   "引数": {"f": "衣装を作る対象の体型情報 Fit", "style": "形の種類", "color": "主な色 (sRGB 0-255)", "length": "丈", "kw": "そのまま渡すキーワード引数"},
#   "戻り値": []
# }
def mini(f, style="pleats", color=(62, 70, 108), length=0.33, **kw):
    """太もも中ほどの丈のスカート。f.length があれば丈はそちら。"""
    kw.setdefault("band_color", shade_of(color, 0.7))
    # 型ごとに裾の広がりを変える。ひだはプリーツだけ
    skirt(f, color, length, style=style, flare={"pleats": 0.075, "flare": 0.10, "tight": 0.004}[style],
          pleats=18 if style == "pleats" else 0, **kw)


TOPS = {
    "plain": ("Tシャツ", plain_top),
    "blouse": ("丸襟ブラウス", lambda f, color=(250, 249, 253): top(f, color, hem_z=1.02, collar="peter",
        drape=0.75,
                                                             sleeve_loose=0.012,
                                                                 cuff_color=(232, 228, 244))),
    "hoodie": ("パーカー", lambda f, color=(196, 180, 236): top(f, color, hem_z=0.95, ease=0.026,
        collar="hood",
                                                           neck=0.047, drape=0.12, sleeve_loose=0.024,
                                                           hem_band=shade_of(color, 0.5))),
}
BOTTOMS = {
    "mini_pleats": ("ミニ (プリーツ)", lambda f, **kw: mini(f, "pleats", **kw)),
    "mini_flare": ("ミニ (フレア)", lambda f, **kw: mini(f, "flare", **kw)),
    "mini_tight": ("ミニ (タイト)", lambda f, **kw: mini(f, "tight", **kw)),
    "skirt": ("ひざ丈スカート", lambda f, color=(58, 50, 72): skirt(f, color, pleats=20)),
    "pants": ("長ズボン", lambda f, color=(92, 108, 156): pants(f, color)),
    "shorts": ("ハーフパンツ", lambda f, color=(92, 108, 156): pants(f, color, ankle_z=0.60)),
}
