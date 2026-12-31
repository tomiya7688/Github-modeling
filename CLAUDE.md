# このリポジトリの作業ルール
- コードには日本語の JSON風コメントを必ず付ける: `.claude/rules/comment-rules.md`
- 保存前に `python3 tools/check_comments.py <変更した .py>` が OK であること。
- 調査系のサブエージェントは Haiku を使う。
- 参考画像・依頼者のドット絵とその派生物は公開しない。
- 関数は部位・処理ごとに分ける。上位の関数は中身の関数を呼ぶだけにする (.claude/rules/comment-rules.md)

## 開発の進め方 (効率化。古い手順より優先)
- このリポジトリを直接編集する。平置きの作業フォルダとの二重管理と変換はしない。
- 非公開の物 (参考画像・ドット絵・おばけ) は data_transfar に置き、ここには入れない。
- 反映前の確認は `tests/smoke.py` (数分)。`check_comments.py` と smoke が両方成功した時だけ `&&` でコミットする。
  `blender -b models/base_v2.blend --python-exit-code 1 --python tests/smoke.py -- out.png`
- `tests/test_dressup.py` (全項目は1時間以上) は、関係する `--stage=` だけを流す。
- 並行作業は、触るファイルが重ならない時だけにする。終わらない調整を繰り返さず、残件は docs/TODO.md に書く。
