"""
Speech engines: VoxCPM2 (vox.py) and OmniVoice, plus Darija text normalization, tags, voices and streaming.

Long text is split at tags, sentences and pauses, and each piece is generated on its own, so
``stream`` can hand over audio as soon as the first piece is ready.

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, replace
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

from .normalization import ArabicNormalizer, strip_diacritics
from .cleaning import level
from .speakers import Clip, Speaker
from .tags import STYLES, TONE_SOUNDS, Section, Style, parse

log = logging.getLogger("darija_studio")

LANGUAGES = ("ary", "en")        # Darija (with English words in it), English

# The models the studio offers: id -> (name in the UI, Hugging Face repo). The first is the default.
# Models trained further on a few Moroccan voices pull every clone towards those voices, so the
# first two are the ones made to clone anyone. Lahgtna is there for its Darija accent.
MODELS = {
    "vox": ("VoxCPM2", "openbmb/VoxCPM2"),
    "omni": ("OmniVoice", "k2-fsa/OmniVoice"),
    "lahgtna": ("Lahgtna", "oddadmix/lahgtna-omnivoice-v2"),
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
_ENGLISH = re.compile(r"(?<![\[A-Za-z-])[A-Za-z]{2,}(?![^\[\]]*\])")      # not inside a [tag]
_HARD_BREAK = re.compile(r"(\n[ \t]*\n\s*)|([ \t]*\n\s*)|(\s*(?:\.{2,}|…)\s*)")
_SENT_END = re.compile(r"(?<=[.!?؟])\s+")
_CLAUSE_END = re.compile(r"(?<=[،,;؛:])\s+")


def _len(text: str) -> int:
    """Length as spoken: tashkeel takes no time."""
    return len(strip_diacritics(text))


def _split_long(seg: str, budget: int) -> List[Tuple[str, float]]:
    """Break one paragraph-piece into units no longer than `budget` characters:
    sentences first, then clauses, then words. Each unit carries the pause after it."""
    units: List[Tuple[str, float]] = []
    for sent in (s for s in _SENT_END.split(seg) if s.strip()):
        if _len(sent) <= budget:
            units.append((sent, PAUSES["sentence"]))
            continue
        for clause in (c for c in _CLAUSE_END.split(sent) if c.strip()):
            if _len(clause) <= budget:
                units.append((clause, PAUSES["clause"]))
                continue
            buf = ""
            for word in clause.split():
                if buf and _len(buf) + 1 + _len(word) > budget:
                    units.append((buf, PAUSES["word"]))
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
            if buf:
                units.append((buf, PAUSES["clause"]))
    return units


def _is_fragment(seg: str, min_chars: int) -> bool:
    """Too short to synthesize alone: unfinished bits ("فاا", "كل ده") and very short lines."""
    if _len(seg) < 8:
        return True
    return _len(seg) < min_chars and not seg.rstrip().endswith((".", "!", "?", "؟"))


def _join(a: str, b: str) -> str:
    a = a.rstrip("،, ")
    return f"{a} {b}" if a.endswith((".", "!", "?", "؟")) else f"{a.rstrip('.')}، {b}"


def plan_chunks(text: str, first_max: int = 110, max_chars: int = 220,
                min_chars: int = 25, last_pause: float = 0.0) -> List[Tuple[str, float]]:
    """Plan synthesis chunks by character budget, honouring the writer's pauses.

    * Blank lines, line breaks and ellipses ("...", "…") are pauses: they end a chunk and
      become real silence instead of being read as text.
    * Inside a paragraph, sentences are packed together up to the budget (`first_max` for
      the first chunk, so streaming starts fast, then `max_chars`), cutting at sentence,
      then clause, then word boundaries only when needed.
    * Fragments shorter than `min_chars` (e.g. "فاا...") are merged into the next chunk
      with a comma, because tiny generations sound unnatural.

    Returns ``[(chunk_text, pause_seconds_after), ...]``; the last pause is `last_pause`.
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
        if _len(seg) <= budget:
            chunks.append((seg, pause))
            continue
        buf, buf_pause = "", 0.0
        for unit, unit_pause in _split_long(seg, budget):
            budget = first_max if not chunks else max_chars
            if buf and _len(buf) + 1 + _len(unit) > budget:
                chunks.append((buf, buf_pause))
                buf = unit
            else:
                buf = f"{buf} {unit}".strip()
            buf_pause = unit_pause
        if buf:
            chunks.append((buf, pause))
    if chunks:
        chunks[-1] = (chunks[-1][0], last_pause)
    return chunks


def with_pause(wav: np.ndarray, sr: int, pause: float) -> np.ndarray:
    if pause <= 0:
        return wav
    return np.concatenate([np.asarray(wav, dtype=np.float32), np.zeros(int(sr * pause), dtype=np.float32)])


MAX_REFERENCE = 20.0    # seconds of voice the model gets to imitate; more does not make it closer
STYLE_GAP = 0.15        # silence where the tone changes inside a line, like taking a breath


def _read(path: str, sr: int) -> np.ndarray:
    """A clip as mono at `sr`."""
    import soundfile as sf
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    audio = audio.mean(axis=1)
    if rate != sr:
        import torch
        import torchaudio
        audio = torchaudio.functional.resample(torch.from_numpy(audio), rate, sr).numpy()
    return audio


def transcribe(path: str) -> str:
    """Write down what a clip says (Whisper, loaded for the occasion: the GPU has no room to keep it)."""
    import torch
    from transformers import pipeline
    cuda = torch.cuda.is_available()
    asr = pipeline("automatic-speech-recognition", "openai/whisper-large-v3-turbo", device=0 if cuda else -1,
                   dtype=torch.float16 if cuda else torch.float32)
    text = asr({"raw": _read(path, 16000), "sampling_rate": 16000})["text"].strip()
    del asr
    if cuda:
        torch.cuda.empty_cache()
    return text


def _smooth(wav: np.ndarray, sr: int, gain: float) -> np.ndarray:
    """Make a piece fit the ones around it: same loudness, soft edges. Clips recorded in
    different tones are never equally loud, and that is what makes a change of tone jump."""
    wav = np.array(level(np.asarray(wav, dtype=np.float32), sr, gain))
    n = min(sr // 100, len(wav) // 4)
    fade = np.linspace(0, 1, n, dtype=np.float32)
    wav[:n] *= fade
    wav[len(wav) - n:] *= fade[::-1]
    return wav


def _with_sounds(section: Section, voice: Speaker) -> List[Section]:
    """Give a sentence with a laugh to the clip of the user laughing, if there is one."""
    def style_of(text: str) -> Optional[str]:
        return "laughing" if "[laughter]" in text else None

    if section.style or not style_of(section.text) or not {"laughing", "laughing_en"} & set(voice.clips):
        return [section]
    out: List[Section] = []
    for sentence in _SENT_END.split(section.text):
        style = style_of(sentence)
        alone = not re.search(r"\w", re.sub(r"\[[^\]]*\]", "", sentence))
        if out and (alone or out[-1].style == style):       # a laugh after a sentence belongs to it
            out[-1].text += " " + sentence
            out[-1].style = out[-1].style or style
        else:
            out.append(Section(sentence, style))
    out[-1].pause = section.pause
    return out


def load_model(repo: str, adapter: Optional[str] = None) -> "DarijaTTS":
    """The engine that runs `repo`, with the model loaded."""
    if repo == MODELS["vox"][1]:
        from .vox import VoxTTS
        return VoxTTS.from_pretrained(repo)
    return DarijaTTS.from_pretrained(repo, adapter)


class DarijaTTS:
    """OmniVoice."""

    borrows_tones = True        # a tone that was not recorded is read with the closest one that was

    def __init__(self, model, sampling_rate: Optional[int] = None):
        self.model = model
        self.sampling_rate = sampling_rate or model.sampling_rate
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

    @property
    def device(self) -> str:
        return str(self.model.device)

    def _prompt(self, *clips: Clip):
        """The voice to imitate, from one clip or several in a row. Kept, so a long text does not
        prepare it again for every piece."""
        budget = MAX_REFERENCE / len(clips)
        key = tuple((c.path, os.path.getmtime(c.path), c.text) for c in clips)
        if key not in self._prompts:
            if len(self._prompts) >= 16:
                self._prompts.pop(next(iter(self._prompts)))
            sr = self.sampling_rate
            audio, words = [], []
            for clip in clips:
                end, text = clip.upto(budget)
                wav = _read(clip.path, sr)
                audio += [level(wav[:int(end * sr)] if end else wav, sr), np.zeros(sr // 4, dtype=np.float32)]
                words.append(text if text.rstrip().endswith((".", "!", "?", "؟")) else text.rstrip() + ".")
            self._prompts[key] = self._encode(np.concatenate(audio[:-1]), " ".join(words))
        return self._prompts[key]

    def _encode(self, audio: np.ndarray, words: str):
        return self.model.create_voice_clone_prompt((audio, self.sampling_rate), words)

    def _say(self, text: str, prompt, language: str, params: GenerationParams, style: Optional[str], recorded: bool) -> np.ndarray:
        """One piece of audio. `recorded`: the voice in `prompt` already has the tone `style`."""
        speed = 1.0 if recorded else STYLES.get(style, Style()).speed      # a recorded clip has its own tempo
        return self.model.generate(text=text, language=language, voice_clone_prompt=prompt,
                                   **replace(params, speed=params.speed * speed).as_kwargs())[0]

    def stream(self, text: str, *, voice: Speaker, language: str = "ary", normalize: bool = True,
               params: Optional[GenerationParams] = None) -> Iterator[np.ndarray]:
        """Yield the audio piece by piece, each with the pause that follows it."""
        params = params or GenerationParams()
        sections = [part for section in parse(text) for part in _with_sounds(section, voice)]
        # English words inside Darija: the model hears the voice speak both languages, and says each
        # word in its own. Cutting the sentence and reading the English apart sounds worse: the cuts
        # are heard, and one or two words alone are too short to be said well.
        mixed = language == "ary" and any(_ENGLISH.search(section.text) for section in sections)
        for i, section in enumerate(sections):
            clip, recorded = voice.clip(language, section.style, borrow=self.borrows_tones)
            english = voice.other_language(section.style if recorded else None) if mixed else None
            prompt = self._prompt(*([clip, english] if english and english is not clip else [clip]))
            style = STYLES.get(section.style, Style())
            sound = TONE_SOUNDS.get(section.style)
            if sound and sound not in section.text and not recorded:
                section.text = f"{sound} {section.text}"
            end = section.pause or (STYLE_GAP if i + 1 < len(sections) else 0.0)
            chunks = plan_chunks(section.text, last_pause=end)
            for n, (chunk, pause) in enumerate(chunks):
                if n + 1 < len(chunks):              # the last pause is the one the writer asked for
                    pause *= style.pauses
                if normalize:
                    chunk = self.normalizer.normalize(chunk, language=language)
                if not re.search(r"\w", chunk):
                    continue
                wav = self._say(chunk, prompt, language, params, section.style, recorded)
                yield with_pause(_smooth(wav, self.sampling_rate, style.gain), self.sampling_rate, pause)

    def synthesize(self, text: str, **kw) -> np.ndarray:
        pieces = list(self.stream(text, **kw))
        return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
