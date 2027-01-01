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
from functools import lru_cache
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
    "omni": ("OmniVoice", "k2-fsa/OmniVoice"),
    "vox": ("VoxCPM2", "openbmb/VoxCPM2"),
    "berrah": ("Berrah", "kuln4/berrah"),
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
_ARABIC = re.compile("[\u0621-\u064a]")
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


# Seconds of voice the model gets to imitate. The two long readings of a cloned voice fit whole:
# cut to their first sentences, the English words inside Darija came out wrong.
MAX_REFERENCE = 40.0
Strength = Tuple[float, float, float]
FULL: Strength = (1.0, 1.0, 1.0)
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


def _drop_strays(wav: np.ndarray, sr: int) -> np.ndarray:
    """Without a click or a breath left alone at an end, more than a second away from the speech."""
    step = sr // 50
    n = len(wav) // step
    if not n:
        return wav
    peaks = np.abs(wav[:n * step]).reshape(n, step).max(axis=1)
    loud = np.flatnonzero(peaks > 0.03 * max(peaks.max(), 1e-6))
    runs = np.split(loud, np.flatnonzero(np.diff(loud) > 50) + 1)
    while len(runs) > 1 and runs[-1][-1] - runs[-1][0] < 35:
        runs.pop()
    while len(runs) > 1 and runs[0][-1] - runs[0][0] < 35:
        runs.pop(0)
    return wav[max(0, runs[0][0] - 10) * step:(runs[-1][-1] + 10) * step]


def _tight(wav: np.ndarray, sr: int) -> np.ndarray:
    """Without the long silences: a model that hears them speaks slowly and stops between words."""
    from omnivoice.utils.audio import remove_silence
    out = np.asarray(remove_silence(_drop_strays(wav, sr)[None], sr, mid_sil=200, lead_sil=100, trail_sil=200), dtype=np.float32).reshape(-1)
    return out if len(out) > sr // 2 else wav


# --------------------------------------------------------------------------- tempo
# OmniVoice has to be told how long the audio will be. Its own guess uses one tempo for the whole
# reference, but written Darija leaves its vowels out, so a letter of it goes by at another speed
# than an English one. With both languages in the reference, everything came out slow.
_LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z'’. -]*")
_SPELLED = re.compile(r"(?:[A-Z]\.){2,}")       # "A.I.", as the normalizer writes "AI"
LETTER_SECONDS = 0.24                           # one letter said by its name
ARABIC_PACE = 1.5                               # letters of Darija per second, against English ones


@lru_cache(maxsize=1)
def _estimator():
    from omnivoice.utils.duration import RuleDurationEstimator
    return RuleDurationEstimator()


def _weights(text: str) -> Tuple[float, float, int]:
    """How much there is to say in `text`: Arabic letters, English ones, and letters said by name."""
    text = re.sub(r"\[[^\]]*\]", " ", text)
    named = sum(len(m.group()) // 2 for m in _SPELLED.finditer(text))
    text = _SPELLED.sub(" ", text)
    weigh = _estimator().calculate_total_weight
    english = weigh(" ".join(_LATIN_RUN.findall(text)))
    return weigh(_LATIN_RUN.sub(" ", text)), english, named


@dataclass
class Pace:
    """How fast the voice speaks each language, in letters (weighted) per second."""
    arabic: float
    english: float

    @classmethod
    def of(cls, clips: List[Tuple[str, float]]) -> "Pace":
        """From the words and the seconds of each clip."""
        rates: Dict[str, List[float]] = {"ar": [], "en": []}
        for words, seconds in clips:
            arabic, english, _ = _weights(words)
            rates["ar" if arabic >= english else "en"].append((arabic + english) / max(seconds, 0.5))
        ar, en = (sum(r) / len(r) if r else None for r in (rates["ar"], rates["en"]))
        ar = ar or en * ARABIC_PACE
        # Outside these, the words do not match the recording.
        return cls(float(np.clip(ar, 10, 30)), float(np.clip(en or ar / ARABIC_PACE, 7, 20)))

    def seconds(self, text: str) -> float:
        arabic, english, named = _weights(text)
        sounds = len(re.findall(r"\[[^\]]*\]", text))
        return max(0.8, arabic / self.arabic + english / self.english + named * LETTER_SECONDS + sounds * 0.8 + 0.2)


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


def _by_language(section: Section) -> List[Section]:
    """Cut a mixed text where it goes from Darija to a whole sentence, or a clause of 4 words or
    more, in English. English words inside a Darija sentence stay in it."""
    def language_of(text: str, least: int) -> Optional[str]:
        words = re.sub(r"\[[^\]]*\]", " ", text)
        if _ARABIC.search(words):
            return "ary"
        return "en" if len(re.findall(r"[A-Za-z][A-Za-z'’]*", words)) >= least else None     # None: goes with its neighbour

    units = []
    for sentence in re.findall(r".+?(?:[.!?؟…]+\s+|\n+|\Z)", section.text, re.S):
        if language_of(sentence, 3) == "ary":
            units += [(language_of(c, 4) or "ary", c) for c in re.findall(r".+?(?:[،,;؛]\s+|\Z)", sentence, re.S)]
        else:
            units.append((language_of(sentence, 3), sentence))
    runs: List[List] = []
    for language, text in units:
        if runs and (language is None or runs[-1][0] in (language, None)):
            runs[-1] = [language or runs[-1][0], runs[-1][1] + text]
        else:
            runs.append([language, text])
    out = [replace(section, text=text, pause=0.0) for _, text in runs]
    for part, (language, _) in zip(out, runs):
        part.language = language or "ary"
    if out:
        out[-1].pause = section.pause
    return out


def load_model(repo: str, adapter: Optional[str] = None, strength: Strength = FULL) -> "DarijaTTS":
    """The engine that runs `repo`, with the model loaded, and the user's trained `adapter` on top.
    `strength`: how much of the training to use, for Darija, Darija with English words, and English."""
    if repo in (MODELS["vox"][1], MODELS["berrah"][1]):          # Berrah is VoxCPM2, trained further on Darija
        from .vox import VoxTTS
        return VoxTTS.from_pretrained(repo)
    return DarijaTTS.from_pretrained(repo, adapter, strength)


class DarijaTTS:
    """OmniVoice."""

    borrows_tones = True        # a tone that was not recorded is read with the closest one that was
    max_reference = MAX_REFERENCE
    max_chars = 220             # longest piece of text said in one go
    main_first = True           # a tone clip is a few seconds: hearing the main clip before it keeps the voice

    def __init__(self, model, sampling_rate: Optional[int] = None):
        self.model = model
        self.sampling_rate = sampling_rate or model.sampling_rate
        self.normalizer = ArabicNormalizer()
        self._prompts: Dict[tuple, object] = {}
        self._trained: list = []            # the layers of the user's training, and their full strength
        self._replaced: list = []           # (weights in use, before the training, after it)
        self._share = 1.0
        self.strength: Strength = FULL

    @classmethod
    def from_pretrained(cls, model: str, adapter: Optional[str] = None, strength: Strength = FULL) -> "DarijaTTS":
        """Load `model` (HF repo or folder), with the user's trained LoRA `adapter` on top if given."""
        import torch
        from omnivoice import OmniVoice

        cuda = torch.cuda.is_available()
        log.info("Loading %s", model)
        net = OmniVoice.from_pretrained(model, device_map="cuda:0" if cuda else "cpu",
                                        dtype=torch.float16 if cuda else torch.float32)
        if adapter:
            from omnivoice.utils.lora import load_lora_adapter
            # Not merged into the model, so that each sentence can use as much of it as suits its language.
            load_lora_adapter(net, str(adapter), merge=False)
            net.eval()
            engine = cls(net)
            engine._trained = [(m, dict(m.scaling)) for m in net.modules() if isinstance(getattr(m, "scaling", None), dict)]
            # The layers that take in and give out the sound are not add-ons: training replaces them whole.
            for m in net.modules():
                if hasattr(m, "modules_to_save") and hasattr(m, "original_module"):
                    for mine in m.modules_to_save.values():
                        engine._replaced += [(new.data, old.data.clone().to(new), new.data.clone())
                                             for new, old in zip(mine.parameters(), m.original_module.parameters())]
            engine.strength = strength
            # It was trained on single sentences, a few seconds each: far from that, it loses its way.
            engine.max_reference, engine.max_chars = 20.0, 110
            return engine
        return cls(net)

    @property
    def device(self) -> str:
        return str(self.model.device)

    def _prompt(self, *clips: Clip, tempo: int = 0):
        """The voice to imitate, from one clip or several in a row, and its pace
        (from the last `tempo` clips only, if given). Kept, so a long text does not
        prepare it again for every piece."""
        budget = self.max_reference / len(clips)
        key = tuple((c.path, os.path.getmtime(c.path), c.text) for c in clips) + (tempo,)
        if key not in self._prompts:
            if len(self._prompts) >= 16:
                self._prompts.pop(next(iter(self._prompts)))
            sr = self.sampling_rate
            audio, words, spoken = [], [], []
            for clip in clips:
                end, text = clip.upto(budget)
                wav = _read(clip.path, sr)
                wav = _tight(np.asarray(level(wav[:int(end * sr)] if end else wav, sr), dtype=np.float32), sr)
                spoken.append((text, len(wav) / sr))
                audio += [wav, np.zeros(sr // 5, dtype=np.float32)]
                words.append(text if text.rstrip().endswith((".", "!", "?", "؟")) else text.rstrip() + ".")
            self._prompts[key] = self._encode(np.concatenate(audio[:-1]), " ".join(words)), Pace.of(spoken[-tempo:])
        return self._prompts[key]

    def _use_training(self, text: str, language: str) -> None:
        darija, mixed, english = self.strength
        share = english if language == "en" else mixed if _ENGLISH.search(text) or _SPELLED.search(text) else darija
        if share == self._share:
            return
        self._share = share
        for used, before, after in self._replaced:
            used.copy_(before + (after - before) * share)
        for layer, full in self._trained:
            for name, value in full.items():
                layer.scaling[name] = value * share

    def _encode(self, audio: np.ndarray, words: str):
        return self.model.create_voice_clone_prompt((audio, self.sampling_rate), words)

    def _say(self, text: str, prompt, pace: Pace, language: str, params: GenerationParams,
             style: Optional[str], recorded: bool) -> np.ndarray:
        """One piece of audio. `recorded`: the voice in `prompt` already has the tone `style`."""
        speed = 1.0 if recorded else STYLES.get(style, Style()).speed      # a recorded clip has its own tempo
        self._use_training(text, language)
        seconds = params.duration or pace.seconds(text) / (params.speed * speed)
        return self.model.generate(text=text, language=language, voice_clone_prompt=prompt,
                                   **replace(params, speed=1.0, duration=seconds).as_kwargs())[0]

    def stream(self, text: str, *, voice: Speaker, language: str = "ary", normalize: bool = True,
               params: Optional[GenerationParams] = None) -> Iterator[np.ndarray]:
        """Yield the audio piece by piece, each with the pause that follows it."""
        params = params or GenerationParams()
        sections = [part for section in parse(text) for part in _with_sounds(section, voice)]
        # English words inside Darija: the model hears the voice speak both languages, and says each
        # word in its own. Cutting the sentence and reading the English apart sounds worse: the cuts
        # are heard, and one or two words alone are too short to be said well.
        # A whole sentence in English is another matter: read after a Darija recording it gets a Darija
        # accent, so it is read as English, after the English one.
        asked = language if any(_ARABIC.search(s.text) for s in sections) else "en"
        if asked == "ary":
            sections = [part for section in sections for part in _by_language(section)]
        mixed = any(_ENGLISH.search(s.text) and _ARABIC.search(s.text) for s in sections)
        for i, section in enumerate(sections):
            language = "en" if asked == "en" or section.language == "en" else "ary"
            clip, recorded = voice.clip(language, section.style, borrow=self.borrows_tones)
            english = voice.other_language(section.style if recorded else None) if mixed and language == "ary" else None
            clips = [clip, english] if english and english is not clip else [clip]
            if recorded and self.main_first:
                main = voice.clip(language)[0]
                prompt, pace = self._prompt(main, *clips[::-1], tempo=len(clips))
            else:
                prompt, pace = self._prompt(*clips)
            style = STYLES.get(section.style, Style())
            sound = TONE_SOUNDS.get(section.style)
            if sound and sound not in section.text and not recorded:
                section.text = f"{sound} {section.text}"
            end = section.pause or (STYLE_GAP if i + 1 < len(sections) else 0.0)
            chunks = plan_chunks(section.text, max_chars=self.max_chars, last_pause=end)
            for n, (chunk, pause) in enumerate(chunks):
                if n + 1 < len(chunks):              # the last pause is the one the writer asked for
                    pause *= style.pauses
                if normalize:
                    chunk = self.normalizer.normalize(chunk, language=language)
                if not re.search(r"\w", chunk):
                    continue
                wav = self._say(chunk, prompt, pace, language, params, section.style, recorded)
                yield with_pause(_smooth(wav, self.sampling_rate, style.gain), self.sampling_rate, pause)

    def synthesize(self, text: str, **kw) -> np.ndarray:
        pieces = list(self.stream(text, **kw))
        return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
