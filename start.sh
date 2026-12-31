#!/bin/sh
# 着せ替えアプリの起動 (Linux / macOS)。使い方: ./start.sh [モデル.blend]
here=$(dirname "$0")
"${BLENDER:-blender}" "${1:-$here/models/base_v2.blend}" --python "$here/kit/start.py"
