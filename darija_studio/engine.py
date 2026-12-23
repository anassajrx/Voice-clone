"""
Speech engine: OmniVoice, plus Darija text normalization, voices and streaming.

Long text is split at sentences and pauses, and each piece is generated on its own, so
``stream`` can hand over audio as soon as the first piece is ready.

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

from .normalization import ArabicNormalizer

log = logging.getLogger("darija_studio")

LANGUAGES = ("ary", "arb", "en")        # Darija, Fusha, English

# The models the studio offers: id -> (name in the UI, Hugging Face repo). The first is the default.
MODELS = {
    "lahgtna": ("Lahgtna", "oddadmix/lahgtna-omnivoice-v2"),
    "kore": ("Darija Kore", "ai-ssam/darija-omnivoice-kore-v1"),
}


@dataclass
class GenerationParams:
    """Generation knobs exposed to users."""
    num_step: int = 32              # diffusion steps: quality <-> speed
    guidance_scale: float = 2.0     # classifier-free guidance strength
    speed: float = 1.0              # >1 faster, <1 slower
    duration: Optional[float] = None
    t_shift: float = 0.1
    denoise: bool = True
    postprocess_output: bool = True
    layer_penalty_factor: float = 5.0
    position_temperature: float = 5.0
    class_temperature: float = 0.0

    def as_kwargs(self) -> dict:
        return {
            "num_step": int(self.num_step),
            "guidance_scale": float(self.guidance_scale),
            "speed": float(self.speed),
            "duration": self.duration,
            "t_shift": float(self.t_shift),
            "denoise": bool(self.denoise),
            "postprocess_output": bool(self.postprocess_output),
            "layer_penalty_factor": float(self.layer_penalty_factor),
            "position_temperature": float(self.position_temperature),
            "class_temperature": float(self.class_temperature),
        }


# --------------------------------------------------------------------------- chunk planning
# Silence (seconds) inserted where the writer asked for a pause, or where a chunk is cut.
PAUSES = {"paragraph": 0.75, "line": 0.45, "ellipsis": 0.5, "sentence": 0.2, "clause": 0.1, "word": 0.0}
_HARD_BREAK = re.compile(r"(\n[ \t]*\n\s*)|([ \t]*\n\s*)|(\s*(?:\.{2,}|…)\s*)")
_SENT_END = re.compile(r"(?<=[.!?؟])\s+")
_CLAUSE_END = re.compile(r"(?<=[،,;؛:])\s+")


def _split_long(seg: str, budget: int) -> List[Tuple[str, float]]:
    """Break one paragraph-piece into units no longer than `budget` characters:
    sentences first, then clauses, then words. Each unit carries the pause after it."""
    units: List[Tuple[str, float]] = []
    for sent in (s for s in _SENT_END.split(seg) if s.strip()):
        if len(sent) <= budget:
            units.append((sent, PAUSES["sentence"]))
            continue
        for clause in (c for c in _CLAUSE_END.split(sent) if c.strip()):
            if len(clause) <= budget:
                units.append((clause, PAUSES["clause"]))
                continue
            buf = ""
            for word in clause.split():
                if buf and len(buf) + 1 + len(word) > budget:
                    units.append((buf, PAUSES["word"]))
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
            if buf:
                units.append((buf, PAUSES["clause"]))
    return units


def _is_fragment(seg: str, min_chars: int) -> bool:
    """Too short to synthesize alone: unfinished bits ("فاا", "كل ده") and very short lines."""
    if len(seg) < 8:
        return True
    return len(seg) < min_chars and not seg.rstrip().endswith((".", "!", "?", "؟"))


def _join(a: str, b: str) -> str:
    a = a.rstrip("،, ")
    return f"{a} {b}" if a.endswith((".", "!", "?", "؟")) else f"{a.rstrip('.')}، {b}"


def plan_chunks(text: str, first_max: int = 110, max_chars: int = 220,
                min_chars: int = 25) -> List[Tuple[str, float]]:
    """Plan synthesis chunks by character budget, honouring the writer's pauses.

    * Blank lines, line breaks and ellipses ("...", "…") are pauses: they end a chunk and
      become real silence instead of being read as text.
    * Inside a paragraph, sentences are packed together up to the budget (`first_max` for
      the first chunk, so streaming starts fast, then `max_chars`), cutting at sentence,
      then clause, then word boundaries only when needed.
    * Fragments shorter than `min_chars` (e.g. "فاا...") are merged into the next chunk
      with a comma, because tiny generations sound unnatural.

    Returns ``[(chunk_text, pause_seconds_after), ...]``; the last pause is 0.
    """
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    # 1) cut at hard breaks
    pieces: List[List] = []
    pos = 0
    for m in _HARD_BREAK.finditer(text):
        seg = text[pos:m.start()].strip()
        kind = "paragraph" if m.group(1) else "line" if m.group(2) else "ellipsis"
        if seg:
            pieces.append([seg, PAUSES[kind]])
        elif pieces:
            pieces[-1][1] = max(pieces[-1][1], PAUSES[kind])
        pos = m.end()
    if text[pos:].strip():
        pieces.append([text[pos:].strip(), 0.0])
    # 2) merge tiny fragments forward (or backward for a trailing one)
    merged: List[List] = []
    for seg, pause in pieces:
        if merged and _is_fragment(merged[-1][0], min_chars):
            seg = _join(merged.pop()[0], seg)
        merged.append([seg, pause])
    if len(merged) > 1 and _is_fragment(merged[-1][0], min_chars):
        last = merged.pop()
        merged[-1] = [_join(merged[-1][0], last[0]), last[1]]
    # 3) pack each piece into budget-sized chunks
    chunks: List[Tuple[str, float]] = []
    for seg, pause in merged:
        budget = first_max if not chunks else max_chars
        if len(seg) <= budget:
            chunks.append((seg, pause))
            continue
        buf, buf_pause = "", 0.0
        for unit, unit_pause in _split_long(seg, budget):
            budget = first_max if not chunks else max_chars
            if buf and len(buf) + 1 + len(unit) > budget:
                chunks.append((buf, buf_pause))
                buf = unit
            else:
                buf = f"{buf} {unit}".strip()
            buf_pause = unit_pause
        if buf:
            chunks.append((buf, pause))
    if chunks:
        chunks[-1] = (chunks[-1][0], 0.0)
    return chunks


def with_pause(wav: np.ndarray, sr: int, pause: float) -> np.ndarray:
    if pause <= 0:
        return wav
    return np.concatenate([np.asarray(wav, dtype=np.float32), np.zeros(int(sr * pause), dtype=np.float32)])


class DarijaTTS:
    def __init__(self, model):
        self.model = model
        self.sampling_rate = model.sampling_rate
        self.normalizer = ArabicNormalizer()
        self._prompts: Dict[tuple, object] = {}

    @classmethod
    def from_pretrained(cls, model: str, adapter: Optional[str] = None) -> "DarijaTTS":
        """Load `model` (HF repo or folder), with the user's trained LoRA `adapter` on top if given."""
        import torch
        from omnivoice import OmniVoice

        cuda = torch.cuda.is_available()
        log.info("Loading %s", model)
        net = OmniVoice.from_pretrained(model, device_map="cuda:0" if cuda else "cpu",
                                        dtype=torch.float16 if cuda else torch.float32)
        if adapter:
            from omnivoice.utils.lora import load_lora_adapter
            net = load_lora_adapter(net, str(adapter))
        return cls(net)

    def _prompt(self, ref_audio: str, ref_text: str):
        """The encoded voice clip. Kept, so a long text does not encode it again for every piece."""
        key = (ref_audio, os.path.getmtime(ref_audio), ref_text)
        if key not in self._prompts:
            if len(self._prompts) >= 16:
                self._prompts.pop(next(iter(self._prompts)))
            self._prompts[key] = self.model.create_voice_clone_prompt(ref_audio, ref_text)
        return self._prompts[key]

    def stream(self, text: str, *, ref_audio: str, ref_text: str, language: str = "ary",
               normalize: bool = True, params: Optional[GenerationParams] = None) -> Iterator[np.ndarray]:
        """Yield the audio piece by piece, each with the pause that follows it."""
        prompt = self._prompt(ref_audio, ref_text)
        for chunk, pause in plan_chunks(text):
            if normalize:
                chunk = self.normalizer.normalize(chunk, language=language)
            if not re.search(r"\w", chunk):          # e.g. a line with only a dropped [tag]
                continue
            wav = self.model.generate(text=chunk, language=language, voice_clone_prompt=prompt,
                                      **(params or GenerationParams()).as_kwargs())[0]
            yield with_pause(wav, self.sampling_rate, pause)

    def transcribe(self, path: str) -> str:
        """Write down what a clip says (Whisper, loaded on first use)."""
        import soundfile as sf
        if self.model._asr_pipe is None:
            self.model.load_asr_model()
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        return self.model.transcribe((audio.mean(axis=1), sr)).strip()

    def synthesize(self, text: str, **kw) -> np.ndarray:
        pieces = list(self.stream(text, **kw))
        return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
