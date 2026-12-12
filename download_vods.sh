#!/usr/bin/env bash
# Download the full Battle Tower VODs listed in vods.tsv (in streak order)
# into vods/. Mixed videos (Battle Subway / Factory first) are downloaded in
# full too; process_vods.sh seeks to the tower section with --start, keeping
# every timestamp link frame-exact.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p vods

FORMAT='bv*[height<=1080][ext=mp4]'

while read -r name id start; do
  [[ "$name" =~ ^#|^$ ]] && continue
  out="vods/${name}_${id}.mp4"
  url="https://www.youtube.com/watch?v=${id}"

  if [[ -f "$out" ]]; then
    echo ">> $out already exists, skipping"
  else
    yt-dlp -f "$FORMAT" -o "$out" "$url"
  fi
done < vods.tsv

echo "all downloads done - run ./process_vods.sh"
