# 衣装の一覧などの共通の値。ほかの衣装ファイルが参照する。
import os


ROOT = os.path.dirname(os.path.abspath(__file__))   # outfits フォルダ


PREFIX = "outfit_"


HEIGHT_RANGE = (130.0, 210.0)       # cm


OUTFITS = {}


_BUILDERS = {}
