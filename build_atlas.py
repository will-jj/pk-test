"""One-time tool: build the glyph atlas from the ripped HGSS font sheet.

Sheet: data/hgss-font-sheet.png
(https://www.spriters-resource.com/ds_dsi/pokemonheartgoldsoulsilver/asset/27044/,
"Game Text" ripped by Jackster). The white dialogue-font panel is parsed on a
16px grid; glyph rows are labeled with their known character sequences.
"""
import os
import sys

import cv2

sys.path.insert(0, os.path.dirname(__file__))
from pkocr.atlas import norm_glyph, save_atlas, DATA_DIR  # noqa: E402

SHEET = os.path.join(DATA_DIR, 'hgss-font-sheet.png')
TEXTBOX_GLYPHS = os.path.join(DATA_DIR, 'glyphs_textbox')

# (y0, y1) bands within the white panel and how to label their glyph groups
ROW0 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklm"
ROW1 = "nopqrstuvwxyz"              # first 13 groups of the accents row
ROW1_EXTRA = {44: 'é'}              # accented glyphs we need, by group index
ROW2 = {22: '!', 23: '?', 24: ',', 25: '.', 26: '.', 27: '.', 28: '.',
        29: '·', 30: '/', 31: '‘', 32: '’', 39: '«', 40: '»', 41: '(',
        42: ')', 43: '♂', 44: '♀', 45: '+', 46: '-', 47: '*', 48: '#',
        49: '=', 50: '&', 51: '~', 52: ':', 53: ';'}


def glyph_groups(band):
    cols = band.sum(axis=0)
    out, in_g = [], False
    for x, v in enumerate(cols):
        if v > 0 and not in_g:
            x0, in_g = x, True
        elif v == 0 and in_g:
            out.append((x0, x))
            in_g = False
    if in_g:
        out.append((x0, len(cols)))
    return [(a, b) for a, b in out if a >= 8]  # drop the panel border bar


def add_textbox_glyphs(atlas):
    """Add glyphs cropped from actual textbox renders (data/glyphs_textbox,
    filenames are character codepoints). Rendering: core gray 82, shadow 163,
    white background. Each glyph is added core-only and core+shadow, since
    video binarization may capture either depending on encoding brightness."""
    if not os.path.isdir(TEXTBOX_GLYPHS):
        return 0
    n = 0
    for name in sorted(os.listdir(TEXTBOX_GLYPHS)):
        stem = os.path.splitext(name)[0].split(' ')[0]
        if not stem.isdigit():
            continue
        ch = chr(int(stem))
        if ch == ' ':
            continue
        img = cv2.imread(os.path.join(TEXTBOX_GLYPHS, name))
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        for thresh in (150, 200):
            mask = (gray < thresh).astype('uint8')
            if mask.sum():
                atlas.setdefault(ch, []).append(norm_glyph(mask))
                n += 1
    return n


def main():
    img = cv2.imread(SHEET)
    if img is None:
        sys.exit(f'font sheet not found: {SHEET}')
    panel = cv2.cvtColor(img[190:360, 13:808], cv2.COLOR_BGR2GRAY)
    atlas = {}

    def add(ch, band, x0, x1):
        atlas.setdefault(ch, []).append(norm_glyph(band[:, x0:x1]))

    band = (panel[3:16] < 150).astype('uint8')
    groups = glyph_groups(band)
    assert len(groups) == len(ROW0), f'row0: {len(groups)} groups'
    for ch, (x0, x1) in zip(ROW0, groups):
        add(ch, band, x0, x1)

    band = (panel[16:33] < 150).astype('uint8')
    groups = glyph_groups(band)
    for ch, (x0, x1) in zip(ROW1, groups[:len(ROW1)]):
        add(ch, band, x0, x1)
    for idx, ch in ROW1_EXTRA.items():
        x0, x1 = groups[idx]
        add(ch, band, x0, x1)

    band = (panel[33:50] < 150).astype('uint8')
    groups = glyph_groups(band)
    for idx, ch in ROW2.items():
        x0, x1 = groups[idx]
        add(ch, band, x0, x1)

    save_atlas(atlas)
    extra = add_textbox_glyphs(atlas)
    save_atlas(atlas)
    print(f'atlas written: {len(atlas)} characters '
          f'({extra} textbox-render references added)')


if __name__ == '__main__':
    main()
