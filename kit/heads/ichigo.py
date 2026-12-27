"""いちごミルクの頭。設定は head_style.json の "ichigo"。"""

NAME = "いちごミルク"


# {
#   "責務": { "build": "いちごミルクの顔・髪・髪飾りを1組の頭にする" },
#   "処理": ["head_style で設定どおりに作る"],
#   "引数": { "f": "head_swap.HeadBuilder" },
#   "戻り値": []
# }
def build(f):
    import head_style
    head_style.build(f, "ichigo")
