"""
VoxCPM2: clones a voice from the sound alone and says it in the tone it is told, in Arabic and English.

Unlike OmniVoice it takes an instruction, "(angry tone)Text", so a tone works without a recording
of it. When there is one, the recording is what it imitates and no instruction is needed.
It has no speed setting: the tempo is changed afterwards, without changing the pitch.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from typing import Optional

import numpy as np

from .engine import DarijaTTS, GenerationParams, Pace

# How to ask for each tone. Short and plain works best.
INSTRUCTIONS = {
    "energetic": "energetic, excited, slightly fast",
    "happy": "happy, cheerful tone",
    "dramatic": "dramatic, tense, slow with suspense",
    "serious": "serious, firm tone",
    "calm": "calm, soft and relaxed",
    "sad": "sad, low energy, slow",
    "crying": "crying, sobbing voice",
    "angry": "angry, furious tone",
    "shouting": "shouting loudly",
    "sarcastic": "sarcastic, mocking tone",
    "curious": "curious, questioning tone",
    "nervous": "nervous, anxious, hesitant",
    "tired": "tired, sleepy, slow",
    "laughing": "laughing, amused",
    "surprised": "surprised, shocked tone",
    "slow": "speaking slowly",
    "fast": "speaking fast",
}
# OmniVoice's names for sounds -> the ones this model knows. The rest are dropped.
SOUNDS = {"[laughter]": "[laughing]", "[sigh]": "[sigh]"}


def _tempo(wav: np.ndarray, sr: int, speed: float) -> np.ndarray:
    """The same voice, faster or slower."""
    if abs(speed - 1) < 0.02:
        return wav
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                           "-filter:a", f"atempo={speed:.3f}", "-f", "f32le", "-"],
                          input=np.asarray(wav, dtype=np.float32).tobytes(), stdout=subprocess.PIPE, check=True)
    return np.frombuffer(done.stdout, dtype=np.float32)


class VoxTTS(DarijaTTS):
    main_first = False
    borrows_tones = False       # it can be asked for the exact tone instead

    def __init__(self, model):
        super().__init__(model, model.tts_model.sample_rate)

    @property
    def device(self) -> str:
        return str(self.model.tts_model.device)

    @classmethod
    def from_pretrained(cls, model: str) -> "VoxTTS":
        import torch
        if not hasattr(torch.jit, "script"):        # gone from the newest torch, where it is not needed
            torch.jit.script = lambda f: f
        from voxcpm import VoxCPM
        # Recordings are already clean (cleaning.py), and compiling costs more time than it saves here.
        return cls(VoxCPM.from_pretrained(model, load_denoiser=False, optimize=False))

    def _encode(self, audio: np.ndarray, words: str) -> str:
        import soundfile as sf
        file, path = tempfile.mkstemp(prefix="voice_", suffix=".wav")
        os.close(file)
        sf.write(path, audio, self.sampling_rate)
        return path

    def _say(self, text: str, prompt: str, pace: Pace, language: str, params: GenerationParams, style: Optional[str], recorded: bool) -> np.ndarray:
        text = re.sub(r"\[[^\]]*\]", lambda m: SOUNDS.get(m.group(), ""), text)
        text = re.sub(r"[()]", " ", text).strip()          # brackets are for the instruction
        if style and not recorded:
            text = f"({INSTRUCTIONS[style]}){text}"
        wav = self.model.generate(text=text, reference_wav_path=prompt, cfg_value=params.guidance_scale,
                                  inference_timesteps=max(6, round(params.num_step / 3)))
        return _tempo(wav, self.sampling_rate, params.speed)
