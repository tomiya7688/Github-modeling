# ===== このファイルの地図 =====
# 呼ばれる順:
#   dressup_ui と vr_body が load を呼ぶ
# [1] 設定ファイルの読み込み
#   load: UTF-8 の JSON 設定を読み、必須項目があることを確かめる

# 分けたフォルダのモジュールを読めるようにする
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [p for p in (_os.path.join(_REPO, d)
                             for d in ("kit", "characters", "outfits", "hair", "legacy", "tests"))
                 if p not in _sys.path]
# blender-kit の設定ファイル (JSON) を読み込む共通モジュール。
# 読めないときは、どのファイルのどこが悪いかを示すエラーにする。
import json


# ===== 設定ファイルの読み込み =====

# {
#   "責務": { "load": "UTF-8 の JSON 設定を読み、必須項目があることを確かめる" },
#   "処理": ["ファイルを読む", "無い場合と壊れている場合は場所を示してエラーにする", "必須項目の不足を調べる"],
#   "引数": { "path": "設定ファイルのパス", "required": "必須の項目名の一覧" },
#   "戻り値": { "data": "読み込んだ辞書" }
# }
def load(path, required=()):
    # 失敗の原因を、利用者が直せる日本語のエラーにして伝える
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise RuntimeError(f"設定ファイルがありません: {path}") from None
    except UnicodeDecodeError as e:
        raise RuntimeError(f"設定ファイルが UTF-8 ではありません: {path} ({e.start} バイト目)") from None
    except json.JSONDecodeError as e:
        raise RuntimeError(f"設定ファイルが壊れています: {path} の {e.lineno} 行 {e.colno} 文字目 ({e.msg})") from None
    # 読めても必須の項目が欠けていれば、使う前に止める
    missing = [k for k in required if k not in data]
    if missing:
        raise RuntimeError(f"設定ファイルに項目がありません: {path}: {', '.join(missing)}")
    return data
