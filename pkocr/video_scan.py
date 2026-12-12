"""Stream a video frame-by-frame, yielding each distinct stable textbox text."""
import sys

import cv2
import numpy as np

from .reader import find_textbox_bbox, box_is_valid, read_lines


def scan_video(path, atlas_flat, progress=True):
    """Yield (seconds, text) for every distinct textbox text in the video.

    Every frame is examined (fast hash of the binarized textbox); full glyph
    recognition only runs when the text changes and is stable for 2 frames,
    which copes with very fast text-speed settings.
    """
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise SystemExit(f'cannot open video: {path}')
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    bbox = None
    last_hash, last_text = None, None
    pending = None  # (hash, frame_idx) awaiting a second identical frame
    idx = -1
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if progress and idx % 18000 == 0 and idx:
            print(f'  ... {idx / fps / 60:.1f} min scanned', file=sys.stderr)
        crop = None
        if bbox is not None:
            x, y, w, h = bbox
            crop = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
            if not box_is_valid(crop):
                bbox, crop = None, None
        if bbox is None:
            bbox = find_textbox_bbox(frame)
            if bbox is None:
                last_hash = None
                continue
            x, y, w, h = bbox
            crop = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)

        hsh = hash(np.packbits(crop < 150).tobytes())
        if hsh == last_hash:
            pending = None
            continue
        if pending and pending[0] == hsh:
            last_hash = hsh
            text = ' '.join(read_lines(crop, atlas_flat))
            if text and text != last_text:
                last_text = text
                yield (pending[1] / fps, text)
            pending = None
        else:
            pending = (hsh, idx)
    cap.release()
