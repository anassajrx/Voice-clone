"""Voices: the ones shipped in ``voices/`` and the ones the user saves.

A voice is a short clip plus the exact words said in it. User voices live in a folder of
their own (Google Drive on Colab), as ``<id>.wav`` + ``<id>.json``, so they survive restarts.

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

BUILT_IN_DIR = Path(__file__).resolve().parent / "voices"
_ID = re.compile(r"mine_[0-9a-f]{12}")


@dataclass
class Speaker:
    speaker_id: str
    name: str
    gender: str
    tag: str
    reference_text: str
    audio_path: str
    mine: bool = False

    def to_public(self) -> dict:
        """What the web UI needs (the audio is served separately)."""
        d = asdict(self)
        del d["audio_path"]
        return d


# Arabic names of VoiceTut's Egyptian voices.
_EGYPTIAN = {
    "Ahmed": "أحمد", "Ali": "علي", "Hassan": "حسن", "Karim": "كريم", "Mahmoud": "محمود",
    "Mohammed": "محمد", "Mostafa": "مصطفى", "Ramy": "رامي", "Shaker": "شاكر", "Tareq": "طارق",
    "Yehia": "يحيى", "Youssef": "يوسف", "Hadeer": "هدير", "Hanan": "حنان", "Mariam": "مريم",
    "Rana": "رنا", "Sarah": "سارة", "Yasmin": "ياسمين", "Yara": "يارا",
}


class SpeakerRegistry:
    def __init__(self, user_dir: str, extra_voices: Optional[str] = None):
        self.user_dir = Path(user_dir)
        built_in = json.loads((BUILT_IN_DIR / "voices.json").read_text(encoding="utf-8"))
        self._built_in = [Speaker(audio_path=str(BUILT_IN_DIR / f"{v['speaker_id']}.wav"), **v) for v in built_in]
        if extra_voices:
            folder = Path(extra_voices).parent
            for v in json.loads(Path(extra_voices).read_text(encoding="utf-8")):
                self._built_in.append(Speaker(
                    v["speaker_id"], _EGYPTIAN.get(v["speaker_name"], v["speaker_name"]), v["gender"], "مصري",
                    v["reference_text"], str(folder / os.path.basename(v["audio_path"]))))

    def _mine(self) -> List[Speaker]:
        if not self.user_dir.is_dir():
            return []
        out = []
        for meta in sorted(self.user_dir.glob("mine_*.json"), key=os.path.getmtime):
            wav = meta.with_suffix(".wav")
            if wav.exists():
                v = json.loads(meta.read_text(encoding="utf-8"))
                out.append(Speaker(meta.stem, v["name"], v["gender"], "صوتي", v["reference_text"], str(wav), mine=True))
        return out

    def all(self) -> List[Speaker]:
        """The user's voices first, then the built-in ones."""
        return self._mine() + self._built_in

    def get(self, speaker_id: str) -> Speaker:
        for s in self.all():
            if s.speaker_id == speaker_id:
                return s
        raise KeyError(speaker_id)

    def save(self, name: str, gender: str, wav_path: str, reference_text: str) -> Speaker:
        self.user_dir.mkdir(parents=True, exist_ok=True)
        speaker_id = f"mine_{uuid.uuid4().hex[:12]}"
        shutil.copyfile(wav_path, self.user_dir / f"{speaker_id}.wav")
        # The json is written last: a voice without it is ignored.
        (self.user_dir / f"{speaker_id}.json").write_text(json.dumps(
            {"name": name, "gender": gender, "reference_text": reference_text}, ensure_ascii=False), encoding="utf-8")
        return self.get(speaker_id)

    def delete(self, speaker_id: str) -> None:
        """Take one of the user's voices off the list. Its files move to ``removed/``, so a
        mistake (or a visitor on the public link) cannot destroy a recording."""
        if not _ID.fullmatch(speaker_id) or not (self.user_dir / f"{speaker_id}.json").exists():
            raise KeyError(speaker_id)
        (self.user_dir / "removed").mkdir(exist_ok=True)
        for suffix in (".json", ".wav"):
            path = self.user_dir / f"{speaker_id}{suffix}"
            if path.exists():
                path.rename(self.user_dir / "removed" / path.name)
