"""Other open models, to hear next to the studio's own with the same voice and the same text.

* ``Higgs``: Higgs Audio v3 (Boson AI), 100+ languages, with emotions written in the text.
* ``Habibi``: Habibi-TTS (F5-TTS for Arabic dialects), its Moroccan model, and HADRA, the same
  one trained further on Darija.
"""

from __future__ import annotations

import os
import re
import tempfile
from typing import Optional

import numpy as np
import soundfile as sf
import torch

from .engine import _smooth, plan_chunks, with_pause
from .normalization import ArabicNormalizer
from .speakers import Speaker
from .tags import parse

RATE = 24000
HIGGS = ("multimodalart/higgs-audio-v3-tts-4b-transformers", "30f01593ee6a12efa586c92455afe4b76e45095d")
HABIBI = ("SWivid/Habibi-TTS", "Specialized/MAR/model_100000.safetensors", "Specialized/MAR/vocab.txt")
HADRA = ("Jip7e/habibi-tts-doda-darija", "model_ema.safetensors", "vocab.txt")

# The studio's tones, as Higgs writes them.
HIGGS_TONES = {
    "energetic": "<|emotion:enthusiasm|><|prosody:expressive_high|>",
    "happy": "<|emotion:elation|>", "dramatic": "<|emotion:awe|><|prosody:speed_slow|>",
    "serious": "<|emotion:determination|>", "calm": "<|emotion:contentment|><|prosody:expressive_low|>",
    "sad": "<|emotion:sadness|>", "crying": "<|emotion:sadness|><|sfx:crying|>",
    "angry": "<|emotion:anger|>", "shouting": "<|style:shouting|>", "sarcastic": "<|emotion:amusement|>",
    "curious": "<|emotion:confusion|>", "nervous": "<|emotion:fear|>", "tired": "<|prosody:expressive_low|><|prosody:speed_slow|>",
    "laughing": "<|emotion:amusement|><|sfx:laughter|>", "surprised": "<|emotion:surprise|>",
    "slow": "<|prosody:speed_slow|>", "fast": "<|prosody:speed_fast|>",
}
HIGGS_SOUNDS = {"[laughter]": "<|sfx:laughter|>هههه", "[sigh]": "<|sfx:sigh|>"}


def reference(voice: Speaker, seconds: float):
    """The start of the voice's Darija recording, at most about `seconds` long, and its words."""
    clip = voice.main
    audio, rate = sf.read(clip.path, dtype="float32", always_2d=True)
    cut, words = clip.upto(seconds)
    return audio[: int(cut * rate) if cut else None].mean(axis=1), rate, words


class _Model:
    max_chars = 220
    seconds = 11.0          # how much of the recording the model listens to

    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.normalizer = ArabicNormalizer()

    def synthesize(self, text: str, voice: Speaker) -> np.ndarray:
        self._listen(*reference(voice, self.seconds))
        out = []
        for section in parse(text):
            for chunk, pause in plan_chunks(section.text, max_chars=self.max_chars, last_pause=section.pause):
                chunk = self._write(self.normalizer.normalize(chunk, language="ary"), section.style)
                if any(c.isalnum() for c in chunk):
                    out.append(with_pause(_smooth(self._say(chunk), RATE, 1.0), RATE, pause))
        if not out:
            raise ValueError("There is nothing to read in this text")
        return np.concatenate(out)


class Higgs(_Model):
    seconds = 20.0

    def __init__(self, repo: str = HIGGS[0], revision: Optional[str] = HIGGS[1]):
        from transformers import AutoModelForCausalLM, AutoTokenizer

        super().__init__()
        self.tokenizer = AutoTokenizer.from_pretrained(repo, revision=revision)
        # Straight to the GPU: the free Colab does not have the memory to hold it twice.
        self.model = AutoModelForCausalLM.from_pretrained(
            repo, revision=revision, trust_remote_code=True, dtype=torch.bfloat16,
            device_map={"": self.device}).eval()

    def _listen(self, audio, rate, words):
        self.codes, self.words = self.model._encode_reference(torch.from_numpy(audio), rate), words

    def _write(self, text, style):
        for tag, sound in HIGGS_SOUNDS.items():
            text = text.replace(tag, sound)
        return HIGGS_TONES.get(style, "") + text

    def _say(self, text):
        # 25 steps are one second. The limit stops a take that never ends.
        limit = 150 + 4 * len(text)
        return self.model.generate_speech(text, self.tokenizer, reference_codes=self.codes, reference_text=self.words,
                                          temperature=0.7, top_p=0.95, max_new_tokens=limit).numpy()


class Habibi(_Model):
    max_chars = 160

    def __init__(self, repo: str, weights: str, vocab: str, steps: int = 32):
        from f5_tts.infer.utils_infer import load_model, load_vocoder
        from f5_tts.model import DiT
        from huggingface_hub import hf_hub_download

        super().__init__()
        self.steps = steps
        self.model = load_model(DiT, dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4),
                                hf_hub_download(repo, weights), vocab_file=hf_hub_download(repo, vocab), device=self.device)
        self.vocoder = load_vocoder("vocos", device=self.device)

    def _listen(self, audio, rate, words):
        self.reference = os.path.join(tempfile.mkdtemp(), "reference.wav")
        sf.write(self.reference, audio, rate)
        self.words = words.strip() + " "

    def _write(self, text, style):
        return re.sub(r"\[[^\]]*\]", " ", text).strip()      # it has no tones or sounds

    def _say(self, text):
        from f5_tts.infer.utils_infer import infer_process

        audio, _, _ = infer_process(self.reference, self.words, text, self.model, self.vocoder, nfe_step=self.steps,
                                    cfg_strength=2.0, sway_sampling_coef=-1.0, show_info=lambda *_: None, device=self.device)
        return np.asarray(audio, dtype=np.float32)
