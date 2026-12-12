"""Locate the HGSS dialogue textbox in a frame and read its text."""
import cv2
import numpy as np

from .atlas import norm_glyph

DESCENDERS = set('gjpqy,„')
SMALL_MARKS = {',', '.', '·', '‘', '’', "'"}


def find_textbox_bbox(frame):
    """Find the dialogue textbox: a large, wide, mostly-white component in
    the left 70% / lower 65% of the frame. Returns (x, y, w, h) or None."""
    h, w = frame.shape[:2]
    y_off = int(h * 0.35)
    region = frame[y_off:, :int(w * 0.70)]
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    white = (gray > 225).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(white)
    best = None
    for i in range(1, n):
        x, y, ww, hh, area = stats[i]
        if ww < w * 0.30 or hh < 20:
            continue
        if ww / hh < 4.0 or area / (ww * hh) < 0.80:
            continue
        if best is None or area > best[4]:
            best = (x, y, ww, hh, area)
    if best is None:
        return None
    x, y, ww, hh, _ = best
    mx, my = int(ww * 0.005), int(hh * 0.02)
    return (x + mx, y_off + y + my, ww - 2 * mx, hh - 2 * my)


def box_is_valid(gray_crop):
    """Cheap check that a cached bbox still shows a textbox."""
    return (gray_crop > 225).mean() > 0.55


def read_lines(inner, atlas_flat):
    """Read text lines from a textbox crop (BGR or grayscale) via glyph
    matching. With a color crop, only dark *achromatic* pixels count as text,
    which excludes colored UI such as the red blinking advance arrow."""
    if inner.ndim == 3:
        gray = cv2.cvtColor(inner, cv2.COLOR_BGR2GRAY)
        chroma = inner.max(axis=2).astype(np.int16) - inner.min(axis=2).astype(np.int16)
        text = ((gray < 150) & (chroma < 40)).astype(np.uint8)
        inner = gray
    else:
        text = (inner < 150).astype(np.uint8)
    text = cv2.morphologyEx(text, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    # remove UI artifacts taller than any glyph (scroll bars, borders)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(text)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_HEIGHT] > inner.shape[0] * 0.55:
            text[lab == i] = 0

    rows = text.sum(axis=1)
    min_h = inner.shape[0] * 0.10
    lines, in_l = [], False
    for y, v in enumerate(rows):
        if v > 2 and not in_l:
            y0, in_l = y, True
        elif v <= 2 and in_l:
            if y - y0 >= min_h:
                lines.append((y0, y))
            in_l = False
    if in_l and len(rows) - y0 >= min_h:
        lines.append((y0, len(rows)))

    out = []
    for y0, y1 in lines:
        band = text[y0:y1]
        bh = y1 - y0
        cols = band.sum(axis=0)
        glyphs, in_g = [], False
        for x, v in enumerate(cols):
            if v > 0 and not in_g:
                x0, in_g = x, True
            elif v == 0 and in_g:
                glyphs.append((x0, x))
                in_g = False
        if in_g:
            glyphs.append((x0, len(cols)))
        glyphs = [(a, b) for a, b in glyphs if (b - a) >= 2 or band[:, a:b].sum() > 3]

        kept = []
        for a, b in glyphs:
            g = band[:, a:b]
            ys = np.where(g.sum(axis=1) > 0)[0]
            gh = ys.max() - ys.min() + 1
            # full-height solid bars are UI artifacts, not glyphs
            if gh > bh * 0.92 and g[ys.min():ys.max() + 1].mean() > 0.85:
                continue
            kept.append((a, b))
        if not kept:
            continue

        bottoms = []
        for a, b in kept:
            ys = np.where(band[:, a:b].sum(axis=1) > 0)[0]
            bottoms.append(ys.max())
        baseline = float(np.median(bottoms))

        space_gap = bh * 0.30
        s, prev = '', None
        for x0, x1 in kept:
            if prev is not None and x0 - prev > space_gap:
                s += ' '
            g = band[:, x0:x1]
            ys = np.where(g.sum(axis=1) > 0)[0]
            descends = ys.max() > baseline + bh * 0.07
            bm = norm_glyph(g)
            best, bc = -1.0, '?'
            for ch, ref in atlas_flat:
                # descender glyphs only match descender chars and vice versa
                if descends != (ch in DESCENDERS):
                    continue
                union = np.logical_or(bm, ref).sum()
                iou = np.logical_and(bm, ref).sum() / union if union else 0.0
                if iou > best:
                    best, bc = iou, ch
            # nothing in the font matches: UI debris (e.g. mouse cursor)
            if best < 0.30:
                prev = x1
                continue
            # small marks share a shape; separate by vertical position
            if bc in SMALL_MARKS:
                center = (ys.min() + ys.max()) / 2 / bh
                if center < 0.45:
                    bc = '’'
                elif descends:
                    bc = ','
                else:
                    bc = '.'
            # i and ! are near mirror images; use vertical mass distribution
            if bc in ('i', '!'):
                ink = g.sum(axis=1).astype(float)
                mid = (ys.min() + ys.max() + 1) // 2
                bc = '!' if ink[:mid].sum() > ink[mid:].sum() else 'i'
            s += bc
            prev = x1
        out.append(s)
    return out
