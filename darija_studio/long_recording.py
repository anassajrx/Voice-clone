"""
One long recording of a text that is read aloud, cut into its sentences for training.

The reader stops between sentences. The recording is cut at those stops, Whisper writes down
each piece, and the pieces are matched to the lines of the text, in order. Whisper does not write
Darija well, so its words only serve to find which line a piece is: the words kept are the ones
of the text. A line that was skipped or misread is left out, and one read twice is kept once.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

from .normalization import strip_diacritics

TEXT = Path(__file__).resolve().parent / "data" / "training_text.txt"
RATE = 48000
STOP = 0.5              # seconds of silence that end a piece
SAME = 0.55             # how alike what is heard and the line must be (1 = identical)
LONGEST = 20.0

Piece = Tuple[float, float]


def read_text(path: Path = TEXT) -> List[str]:
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def load(path: str) -> np.ndarray:
    """Any audio or video file, as mono at RATE."""
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode or not done.stdout:
        raise ValueError(f"This file could not be read as audio: {Path(path).name}")
    return np.frombuffer(done.stdout, dtype=np.float32)


def pieces(audio: np.ndarray) -> List[Piece]:
    """(start, end) in seconds of what is said between two stops."""
    step = RATE // 50
    n = len(audio) // step
    if not n:
        return []
    db = 20 * np.log10(np.sqrt((audio[:n * step].reshape(n, step) ** 2).mean(axis=1)) + 1e-7)
    # Between the room and the voice, wherever they are in this recording.
    floor, voice = np.percentile(db, 5), np.percentile(db, 90)
    loud = np.flatnonzero(db > max(voice - 32, floor + 0.35 * (voice - floor)))
    if not len(loud):
        return []
    runs = np.split(loud, np.flatnonzero(np.diff(loud) > STOP * 50) + 1)
    return [(r[0] / 50, (r[-1] + 1) / 50) for r in runs if len(r) >= 10]      # shorter: a click


def _letters(text: str) -> str:
    text = strip_diacritics(text).lower()
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"[\W_]", "", text)


def match(heard: Sequence[str], spans: Sequence[Piece], lines: Sequence[str]) -> List[Tuple[int, int, int, int, float]]:
    """Which pieces are which lines: [(first piece, last, first line, last, likeness)], in order.
    A line can take several pieces (a stop inside it), and a piece several lines (no stop between them)."""
    from rapidfuzz.fuzz import ratio
    heard, wanted = [_letters(h) for h in heard], [_letters(line) for line in lines]
    n, m = len(heard), len(lines)
    best = np.zeros((n + 1, m + 1))
    back: dict = {}
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best[i, j], back[i, j] = max((best[i - 1, j], (i - 1, j, 0.0)), (best[i, j - 1], (i, j - 1, 0.0)))
            for k, g in [(k, 1) for k in range(1, 6)] + [(1, 2), (1, 3)]:
                if k > i or g > j or spans[i - 1][1] - spans[i - k][0] > LONGEST:
                    continue
                line = "".join(wanted[j - g:j])
                like = ratio("".join(heard[i - k:i]), line) / 100
                if like < SAME:
                    continue
                score = best[i - k, j - g] + (like - SAME + 0.05) * len(line)
                if score > best[i, j]:
                    best[i, j], back[i, j] = score, (i - k, j - g, like)
    out = []
    i, j = n, m
    while i and j:
        pi, pj, like = back[i, j]
        if like:
            out.append((pi, i - 1, pj, j - 1, like))
        i, j = pi, pj
    return out[::-1]


def whisper(audios: List[np.ndarray]) -> List[str]:
    """What is said in each piece (16 kHz)."""
    import torch
    from transformers import pipeline
    cuda = torch.cuda.is_available()
    asr = pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0 if cuda else -1,
                   dtype=torch.float16 if cuda else torch.float32)
    texts = [out["text"] for out in asr([{"raw": a, "sampling_rate": 16000} for a in audios],
                                        batch_size=8 if cuda else 1, generate_kwargs={"task": "transcribe"})]
    del asr
    if cuda:
        torch.cuda.empty_cache()
    return texts


def cut(path: str, lines: Sequence[str], clean: Optional[Callable] = None, hear: Callable = whisper) -> List[dict]:
    """The sentences found in the recording: [{line, lines, text, audio, seconds, language_id}]."""
    from scipy.signal import resample_poly
    audio = load(path)
    spans = [(a, b) for a, b in pieces(audio)]
    # Whisper takes 30 seconds at most. A longer piece is speech without a stop, or music.
    spans = [s for s in spans if s[1] - s[0] <= 29]
    if not spans:
        return []
    at = lambda a, b: audio[max(0, int((a - 0.1) * RATE)):int((b + 0.15) * RATE)]
    heard = hear([resample_poly(at(a, b), 1, 3).astype(np.float32) for a, b in spans])
    rows = []
    for first, last, low, high, like in match(heard, spans, lines):
        start, end = spans[first][0], spans[last][1]
        text = " ".join(lines[low:high + 1])
        rows.append({"line": low, "lines": high - low + 1, "text": text, "seconds": round(end - start, 2),
                     "language_id": "ary" if re.search("[\u0621-\u064a]", text) else "en",
                     "likeness": round(like, 2), "audio": at(start, end)})
    # A sentence said much faster or slower than the others holds words that are not in its text, or lacks some.
    for language in ("ary", "en"):
        same = [r for r in rows if r["language_id"] == language]
        if len(same) >= 5:
            pace = lambda r: len(_letters(r["text"])) / r["seconds"]
            usual = float(np.median([pace(r) for r in same]))
            rows = [r for r in rows if r["language_id"] != language or 0.55 < pace(r) / usual < 1.7]
    rows = [r for r in rows if 1 <= r["seconds"] <= LONGEST]
    for r in rows:
        r["audio"] = clean(r["audio"], RATE) if clean else r["audio"]
    return rows
