"""Glyph atlas: load/save and glyph normalization shared by the pipeline."""
import json
import os

import cv2
import numpy as np

CANVAS = 48
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
ATLAS_PATH = os.path.join(DATA_DIR, 'glyph_atlas.json')


def norm_glyph(binary):
    """Normalize a binary glyph crop onto a fixed canvas (top-left anchored,
    aspect preserved) so glyphs from any render scale can be compared."""
    ys = np.where(binary.sum(axis=1) > 0)[0]
    xs = np.where(binary.sum(axis=0) > 0)[0]
    g = binary[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    canvas = np.zeros((CANVAS, CANVAS), np.uint8)
    gh, gw = g.shape
    s = min((CANVAS - 2) / gh, (CANVAS - 2) / gw)
    resized = cv2.resize(g * 255, (max(1, int(gw * s)), max(1, int(gh * s))),
                         interpolation=cv2.INTER_AREA)
    b = (resized > 127).astype(np.uint8)
    canvas[:b.shape[0], :b.shape[1]] = b
    return canvas


def save_atlas(atlas, path=ATLAS_PATH):
    """Serialize {char: [bitmap, ...]} to JSON ('0'/'1' row strings)."""
    data = {
        ch: [[''.join(map(str, row)) for row in bm] for bm in bms]
        for ch, bms in atlas.items()
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)


def load_atlas(path=ATLAS_PATH):
    """Load atlas as a flat list of (char, bitmap) for matching."""
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    flat = []
    for ch, bms in data.items():
        for bm in bms:
            flat.append((ch, np.array([[int(c) for c in row] for row in bm], np.uint8)))
    return flat
