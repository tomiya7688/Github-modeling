# ===== このファイルの地図 =====
# 関数・クラスの直前の JSON コメントを調べる道具。
# 流れ: 引数を読む -> check (ファイルごと) -> comment_above (宣言ごと)

# {
#   "責務": { "check_comments": "JSON風コメントの有無と形式、コード本体が変わっていないことを検査する" }
# }
# ===== 読み込み =====
import ast
import json
import sys
from pathlib import Path


# ===== コメントを取り出す =====
# {
#   "責務": { "comment_above": "宣言 (装飾子があればその上) の直前にあるコメント本文を取り出す" },
#   "処理": ["宣言の開始行から上へ '#' 行を集める", "最初の '{' から末尾までを本文にする"],
#   "引数": { "lines": "ソースの行一覧", "node": "関数またはクラスの構文木ノード" },
#   "戻り値": { "body": "コメント本文。無ければ空文字" }
# }
def comment_above(lines, node):
    i = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 2
    block = []
    while i >= 0 and lines[i].strip().startswith("#"):
        block.append(lines[i].strip()[1:])
        i -= 1
    text = "\n".join(reversed(block))
    return text[text.index("{"):] if "{" in text else ""


# ===== 1ファイルの検査 =====
# {
#   "責務": { "check": "1ファイルの宣言コメントを検査して問題の一覧を返す" },
#   "処理": ["全宣言を列挙する", "コメントをJSONとして読む", "必須キーを確かめる", "元ファイルがあれば構文木を比べる"],
#   "引数": { "path": "検査するファイル", "original": "編集前のファイル。無ければ None" },
#   "戻り値": { "problems": "問題を説明する文字列の一覧" }
# }
def check(path, original=None):
    source = path.read_text(encoding="utf-8")
    # 全ての関数とクラスの宣言を順に見る
    tree, lines, problems = ast.parse(source), source.splitlines(), []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        where = f"{path}:{node.lineno} {node.name}"
        try:
            data = json.loads(comment_above(lines, node))
        except ValueError:
            problems.append(f"{where}: コメントが無いか JSON として読めない")
            continue
        # 必須の項目と、責務のキーが宣言名と同じかを確かめる
        need = ["責務", "フィールド"] if isinstance(node, ast.ClassDef) else ["責務", "処理", "引数", "戻り値"]
        missing = [k for k in need if k not in data]
        if missing:
            problems.append(f"{where}: 不足 {missing}")
        elif node.name not in data["責務"]:
            problems.append(f"{where}: 責務のキーが宣言名と違う")
    # 元のファイルがあれば、構文木を比べてコードが変わっていないか調べる
    if original and original.exists() and ast.dump(ast.parse(original.read_text(encoding="utf-8"))) != ast.dump(tree):
        problems.append(f"{path}: コメント以外のコードが変わっている")
    return problems


# ===== 実行 =====
if __name__ == "__main__":
    # 使い方: python check_comments.py [--orig 編集前フォルダ] ファイル...
    args = sys.argv[1:]
    orig = None
    if args[:1] == ["--orig"]:
        orig, args = Path(args[1]), args[2:]
    # 指定された全ファイルを調べ、問題があれば終了コード 1
    found = [p for a in args for p in check(Path(a), orig / a if orig else None)]
    print("\n".join(found) if found else "OK")
    sys.exit(1 if found else 0)
