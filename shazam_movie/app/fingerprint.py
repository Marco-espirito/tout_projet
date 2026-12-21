from pathlib import Path

import cv2
import numpy as np


HASH_SIZE = 16


def fingerprint(frame: np.ndarray) -> np.ndarray:
    """Return a compact, brightness-resistant perceptual hash."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (HASH_SIZE, HASH_SIZE), interpolation=cv2.INTER_AREA)
    normalized = resized.astype(np.float32)
    normalized -= normalized.mean()
    scale = normalized.std()
    if scale > 1e-6:
        normalized /= scale
    return normalized.reshape(-1)


def sample_video(path: Path, every_seconds: float = 1.0, limit: int | None = None):
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"Impossible d'ouvrir la vidéo : {path}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(fps * every_seconds))
    frame_number = 0
    emitted = 0

    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_number % step == 0:
                yield frame_number / fps, fingerprint(frame)
                emitted += 1
                if limit is not None and emitted >= limit:
                    break
            frame_number += 1
    finally:
        capture.release()

