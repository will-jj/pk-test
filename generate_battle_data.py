"""Generate battle data for the site from a Battle Tower VOD.

Reads the game's dialogue textbox frame-by-frame (glyph template matching
against the HGSS font atlas), segments battles, and infers opponent sets from
the trainer's roster narrowed by observed moves.

Usage:
  python generate_battle_data.py VIDEO.mp4 --url https://youtu.be/XXXX
  python generate_battle_data.py VIDEO.mp4 --url ... --offset 600 --dry-run

The video timestamps are relative to the clip; pass --offset if the clip does
not start at 0s of the published VOD. Battles are merged into
src/data/battleData.json (existing timestamps are kept, duplicates skipped).
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from pkocr.atlas import load_atlas  # noqa: E402
from pkocr.battle_parser import (BattleParser, battle_log_markdown,  # noqa: E402
                                 load_sets, load_trainers, to_battle_data,
                                 video_id_from_url)
from pkocr.video_scan import scan_video  # noqa: E402

BATTLE_DATA = os.path.join(os.path.dirname(__file__), 'battleData.json')
LOGS_DIR = os.path.join(os.path.dirname(__file__), 'logs')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video', nargs='?', help='video file (download with yt-dlp)')
    ap.add_argument('--url', required=True, help='public video URL for timestamp links')
    ap.add_argument('--from-scan', metavar='FILE',
                    help='re-parse a previously written --scan-log file instead '
                         'of scanning a video (fast; no OCR)')
    ap.add_argument('--start', type=float, default=0.0,
                    help='seek to this position (seconds) in a full VOD before '
                         'scanning; timestamps stay absolute')
    ap.add_argument('--offset', type=float, default=0.0,
                    help='seconds to add to timestamps when the file is a clip '
                         'cut from the published VOD (not needed with --start)')
    ap.add_argument('--out', default=BATTLE_DATA, help='battleData.json to update')
    ap.add_argument('--logs-dir', default=LOGS_DIR, help='directory for battle log pages')
    ap.add_argument('--dry-run', action='store_true', help='print result, do not write')
    ap.add_argument('--scan-log', help='also write every recognized text line to this file')
    args = ap.parse_args()

    parser = BattleParser(load_sets(), load_trainers())
    if args.from_scan:
        with open(args.from_scan, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'\s*([\d.]+)s\s\s(.*)', line.rstrip('\n'))
                if m:
                    parser.feed(float(m.group(1)) + args.offset, m.group(2))
    else:
        if not args.video:
            ap.error('a video file is required unless --from-scan is used')
        atlas = load_atlas()
        log = open(args.scan_log, 'w', encoding='utf-8') if args.scan_log else None
        for sec, text in scan_video(args.video, atlas, start=args.start):
            if log:
                log.write(f'{sec:9.2f}s  {text}\n')
            parser.feed(sec + args.offset, text)
        if log:
            log.close()

    raw_battles = parser.finish()
    battles = to_battle_data(raw_battles, parser, args.url)
    print(f'{len(battles)} battles parsed', file=sys.stderr)
    for sec, msg in parser.warnings:
        m, s = int(sec) // 60, int(sec) % 60
        print(f'WARNING @ {m}:{s:02d} ({int(sec)}s): {msg}', file=sys.stderr)

    if args.dry_run:
        json.dump(battles, sys.stdout, indent=2, ensure_ascii=False)
        print()
        for raw in raw_battles[:1]:
            print('--- sample log page ---', file=sys.stderr)
            print(battle_log_markdown(raw, args.url), file=sys.stderr)
        return

    # battle log pages: logs/<video id>/t<seconds>.md
    log_dir = os.path.join(args.logs_dir, video_id_from_url(args.url))
    os.makedirs(log_dir, exist_ok=True)
    for raw in raw_battles:
        path = os.path.join(log_dir, f"t{int(raw['sec'])}.md")
        with open(path, 'w', encoding='utf-8') as f:
            f.write(battle_log_markdown(raw, args.url))
    print(f'{len(raw_battles)} log pages written to {os.path.relpath(log_dir)}',
          file=sys.stderr)

    existing = []
    if os.path.exists(args.out):
        with open(args.out, encoding='utf-8') as f:
            existing = json.load(f)
    known = {b['timestamp'] for b in existing}
    added = [b for b in battles if b['timestamp'] not in known]
    existing.extend(added)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print(f'{len(added)} new battles written to {os.path.relpath(args.out)} '
          f'({len(existing)} total)', file=sys.stderr)


if __name__ == '__main__':
    main()
