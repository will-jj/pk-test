#!/usr/bin/env bash
# Run the generator over every downloaded VOD from vods.tsv, in streak order.
# Battles merge into battleData.json; log pages land in logs/<video id>/.
# A video is skipped when logs/<video id>/ already exists (set FORCE=1 to
# reprocess; delete the video's old battleData.json entries first).
set -euo pipefail
cd "$(dirname "$0")"

to_seconds() {
  IFS=: read -r h m s <<< "$1"
  echo $((10#$h * 3600 + 10#$m * 60 + 10#$s))
}

# require all downloads before starting the (long) processing runs
missing=0
while read -r name id start; do
  [[ "$name" =~ ^#|^$ ]] && continue
  file="vods/${name}_${id}.mp4"
  if [[ ! -f "$file" ]]; then
    echo "missing: $file"
    missing=1
  fi
done < vods.tsv
if [[ "$missing" == "1" ]]; then
  echo "some VODs are not downloaded yet - run ./download_vods.sh first"
  exit 1
fi

while read -r name id start; do
  [[ "$name" =~ ^#|^$ ]] && continue
  file="vods/${name}_${id}.mp4"
  url="https://www.youtube.com/watch?v=${id}"

  if [[ -d "logs/$id" && "${FORCE:-0}" != "1" ]]; then
    echo ">> $name: logs/$id exists, skipping (FORCE=1 to reprocess)"
    continue
  fi

  seek=0
  [[ "$start" != "-" ]] && seek="$(to_seconds "$start")"
  echo ">> $name: processing $file (start ${seek}s)"
  python generate_battle_data.py "$file" --url "$url" --start "$seek" \
    --scan-log "vods/${name}_scan.txt"
done < vods.tsv

echo "done: $(python -c "import json; print(len(json.load(open('battleData.json'))))") battles in battleData.json"
