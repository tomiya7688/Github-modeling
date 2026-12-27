# このリポジトリの作業ルール
- コードには日本語の JSON風コメントを必ず付ける: `.claude/rules/comment-rules.md`
- 保存前に `python3 tools/check_comments.py <変更した .py>` が OK であること。
- 調査系のサブエージェントは Haiku を使う。
- 参考画像・依頼者のドット絵とその派生物は公開しない。
- 関数は部位・処理ごとに分ける。上位の関数は中身の関数を呼ぶだけにする (.claude/rules/comment-rules.md)
