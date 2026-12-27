"""ヴィクトリアの顔の頭。"""

NAME = "ヴィクトリア"


# {
#   "責務": { "build": "ヴィクトリアの顔・髪・耳を1組の頭にする" },
#   "処理": ["土台の素体から頭を取り出す"],
#   "引数": { "f": "head_swap.HeadBuilder" },
#   "戻り値": []
# }
def build(f):
    f.use_base("Victoria_Rubin")
