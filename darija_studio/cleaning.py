"""
Clean a home recording before it is cloned: the model copies everything it hears in a clip, so
a laptop's fan, hum or hiss would end up in every voice over.

1. A low cut removes rumble and desk thumps.
2. DPDFNet (Apache-2.0) removes the noise around and behind the voice, at full 48 kHz quality.
3. The level is brought to where the model works best.

It runs on the CPU, on the studio's own machine: the recording is not sent anywhere.
"""

from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger("darija_studio")

MODEL = "dpdfnet8_48khz_hr"
LEVEL = 0.1             # RMS of the speech


def available() -> bool:
    try:
        import dpdfnet  # noqa: F401
        return True
    except ImportError:
        return False


def warm_up() -> None:
    """Download the model now, not at the first recording."""
    import dpdfnet
    dpdfnet.download(MODEL, quiet=True)


def _low_cut(audio: np.ndarray, sr: int, hz: float = 75.0) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt
    return sosfiltfilt(butter(2, hz, "highpass", fs=sr, output="sos"), audio).astype(np.float32)


def level(audio: np.ndarray, sr: int, gain: float = 1.0) -> np.ndarray:
    """Bring the speech in `audio` to LEVEL * gain, without clipping. Silence does not count."""
    frame = sr // 50
    if len(audio) < 2 * frame:
        return audio
    rms = np.sqrt((audio[:len(audio) // frame * frame].reshape(-1, frame) ** 2).mean(axis=1))
    speech = rms[rms > rms.max() * 0.1]
    if not len(speech):
        return audio
    gain = min(LEVEL * gain / float(np.sqrt((speech ** 2).mean())), 0.97 / float(np.abs(audio).max()))
    return (audio * gain).astype(np.float32)


def clean(audio: np.ndarray, sr: int) -> np.ndarray:
    """Mono float audio in, same rate and length out."""
    import dpdfnet
    out = np.asarray(dpdfnet.enhance(_low_cut(audio, sr), sr, model=MODEL), dtype=np.float32)
    out = np.pad(out, (0, max(0, len(audio) - len(out))))[:len(audio)]
    return level(out, sr)


def clean_file(source: str, target: str) -> None:
    import soundfile as sf
    audio, sr = sf.read(source, dtype="float32", always_2d=True)
    sf.write(target, clean(audio.mean(axis=1), sr), sr, subtype="PCM_16")
