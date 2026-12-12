#!/usr/bin/env bash
# Regenerate battleData.json and logs/ from the saved scan logs (no video
# re-scan needed). Run from the repo root on the data-creation branch.
set -euo pipefail
cd "$(dirname "$0")"

rm -f battleData.json
rm -rf logs

while read -r name id start; do
  [[ "$name" =~ ^#|^$ ]] && continue
  python generate_battle_data.py --from-scan "vods/${name}_scan.txt" \
    --url "https://www.youtube.com/watch?v=${id}"
done < vods.tsv

echo "done: $(python -c "import json; print(len(json.load(open('battleData.json'))))") battles"
