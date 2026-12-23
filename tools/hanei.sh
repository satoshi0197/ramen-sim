#!/bin/bash
# 手元で直した内容を GitHub に上げる（上がると、ページが自動で出し直される）
# 使い方: tools/hanei.sh "何を直したか"
set -e
cd "$(dirname "$0")/.."
git add -A
if git diff --cached --quiet; then echo "変わった所はありません"; exit 0; fi
git commit -m "${1:-シミュレーターを更新}"
git pull --rebase --quiet
git push
echo "上げました。1〜2分でページに出ます。"
