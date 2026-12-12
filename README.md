# PK Frontier — battle data generation

Tooling that generates the website's battle data (`battleData.json`) from
Battle Tower VODs. It reads the game's dialogue textbox frame-by-frame using
glyph template matching against the HGSS bitmap font (no ML, no training),
segments battles, and infers opponent sets from the trainer's roster narrowed
by the moves observed on screen.

The website itself lives on the `main` branch; this branch only produces its
input data.

## How it works

```
VOD (mp4) ──frame stream──▶ textbox detection ──▶ glyph OCR (font atlas)
      ──▶ battle state machine ──▶ roster ∩ observed moves ──▶ battleData.json
```

- **Textbox detection** — the dialogue box is found as a large, wide, white
  region in the game area; its position is cached and re-detected when lost,
  so overlay/layout changes between videos are handled automatically.
- **Glyph OCR** — every frame is hashed cheaply; full recognition only runs
  when the text changes and is stable for 2 frames (handles very fast text
  speed). Glyphs are matched by IoU against `data/glyph_atlas.json`, with
  baseline-aware rules for lookalikes (`R/p`, `S/g`, `i/!`, `,/.’`).
- **Battle parsing** — `You are challenged by <Class> <Name>!` starts a
  battle (timestamp), `… sent out <SPECIES>!` adds team members, and
  `The foe's <SPECIES> used <Move>!` narrows the candidate sets from the
  trainer's roster (`data/trainers-en.json`) against `data/setData.json`.
  When moves don't uniquely identify a set, all remaining candidates are
  listed — same convention as manually curated data.

## Usage

Open the repo in the dev container (`.devcontainer/`) — it provides Python,
OpenCV, ffmpeg, yt-dlp and Node (yt-dlp's JS runtime). Or install manually:

```bash
pip install -r requirements.txt
```

```bash
# download a VOD (video stream only; audio is not needed)
yt-dlp -f "bv*[height<=1080][ext=mp4]" -o vod.mp4 "https://youtu.be/XXXX"

# preview without writing
python generate_battle_data.py vod.mp4 --url "https://youtu.be/XXXX" --dry-run

# merge into battleData.json (duplicate timestamps are skipped)
python generate_battle_data.py vod.mp4 --url "https://youtu.be/XXXX"
```

To scan only part of a full VOD (e.g. the tower section of a mixed video),
pass `--start <seconds>`; scanning seeks there and timestamps stay absolute.
For a file that is itself a clip cut from a VOD, pass `--offset <seconds>`
(the clip's start position in the published video) instead.
`--scan-log scan.txt` records every recognized text line for debugging.

For the full streak: `./download_vods.sh` fetches every VOD listed in
`vods.tsv`, then `./process_vods.sh` runs the generator over each in order.

Scanning runs at roughly 2.5× realtime per core.

## Data files

| File | Role |
|---|---|
| `battleData.json` | Output: one entry per battle (trainer, timestamp link, `log` page reference, team with candidate sets) |
| `logs/<video id>/t<sec>.md` | Output: per-battle text log; every line links to its moment in the VOD |
| `data/setData.json` | All Battle Tower sets (moves, item, nature, EVs) |
| `data/trainers-en.json` | Trainer rosters: which sets each trainer can use |
| `data/glyph_atlas.json` | HGSS font glyph templates used by the OCR |
| `data/hgss-font-sheet.png` | Font sheet the atlas is built from |

Each `battleData.json` entry carries `"log": "logs/<video id>/t<sec>"` so the
site's battle table can render a battle-log link column alongside the
timestamp link.

## Rebuilding the glyph atlas

Only needed if the atlas format or labeling changes:

```bash
python build_atlas.py
```

The sheet is the "Game Text" rip from
[The Spriters Resource](https://www.spriters-resource.com/ds_dsi/pokemonheartgoldsoulsilver/asset/27044/);
`build_atlas.py` parses the white dialogue-font panel and labels the glyphs.
