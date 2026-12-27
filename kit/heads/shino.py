"""シノの顔の頭。"""

NAME = "シノ"


# {
#   "責務": { "build": "シノの顔・髪・耳を1組の頭にする" },
#   "処理": ["土台の素体から頭を取り出す"],
#   "引数": { "f": "head_swap.HeadBuilder" },
#   "戻り値": []
# }
def build(f):
    f.use_base("Sendagaya_Shino")
