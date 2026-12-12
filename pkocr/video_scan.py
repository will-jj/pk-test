"""Stream a video frame-by-frame, yielding each distinct stable textbox text."""
import sys

import cv2
import numpy as np

from .reader import find_textbox_bbox, box_is_valid, read_lines


def scan_video(path, atlas_flat, progress=True, start=0.0):
    """Yield (seconds, text) for every distinct textbox text in the video.

    `start` seeks before scanning (seconds). Yielded times are the decoder's
    absolute position in the file, so for a full VOD they equal the published
    video's time regardless of where scanning started.

    Every frame is examined; full glyph recognition runs when the textbox
    content changes and is stable for 2 frames, and additionally for
    single-frame candidates that read as a complete sentence — so messages
    that flash by in one frame (fast text speed, battle animations off) are
    still captured, while partial scroll renders are rejected.
    """
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise SystemExit(f'cannot open video: {path}')
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    if start > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
    bbox = None
    last_mask, last_text = None, None
    pending = None  # (mask, seconds, crop) awaiting a confirming frame
    idx = -1
    TERMINAL = ('.', '!', '?', '…')

    def same(a, b):
        # tolerate compression-noise flicker: a real text change moves
        # hundreds of pixels, noise moves a handful
        if a is None or b is None or a.shape != b.shape:
            return False
        return int(np.count_nonzero(a != b)) < max(16, a.size // 4000)

    def salvage(cand):
        """OCR a candidate that was visible for only a single frame; accept
        it only when it reads as a complete message (handles messages that
        flash by in one frame with battle animations off)."""
        text = ' '.join(read_lines(cand[2], atlas_flat))
        if text and text != last_text and text.rstrip().endswith(TERMINAL):
            return text
        return None

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        # decoder's actual frame time: robust against variable-framerate
        # recordings, unlike idx / nominal_fps
        msec = cap.get(cv2.CAP_PROP_POS_MSEC)
        sec = msec / 1000.0 if msec > 0 else start + idx / fps
        if progress and idx % 18000 == 0 and idx:
            print(f'  ... {sec / 60:.1f} min scanned', file=sys.stderr)
        crop = None
        if bbox is not None:
            x, y, w, h = bbox
            crop = frame[y:y + h, x:x + w]
            if not box_is_valid(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)):
                bbox, crop = None, None
        if bbox is None:
            bbox = find_textbox_bbox(frame)
            if bbox is None:
                if pending is not None:
                    text = salvage(pending)
                    if text:
                        yield (pending[1], text)
                last_mask, last_text, pending = None, None, None
                continue
            x, y, w, h = bbox
            crop = frame[y:y + h, x:x + w]

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        chroma = crop.max(axis=2).astype(np.int16) - crop.min(axis=2).astype(np.int16)
        mask = ((gray < 150) & (chroma < 40)).astype(np.uint8)
        if same(mask, last_mask):
            pending = None
            continue
        if pending is not None and same(mask, pending[0]):
            last_mask = mask
            text = ' '.join(read_lines(crop, atlas_flat))
            if text and text != last_text:
                last_text = text
                yield (pending[1], text)
            pending = None
        else:
            if pending is not None:
                # candidate replaced after one frame: keep it if complete
                text = salvage(pending)
                if text:
                    last_text = text
                    yield (pending[1], text)
            pending = (mask, sec, crop.copy())
    cap.release()
