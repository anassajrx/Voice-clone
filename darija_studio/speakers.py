"""Voices: the ones shipped in ``voices/`` and the ones the user saves.

A voice is a set of short clips, each with the exact words said in it:

* ``ary`` and ``en``: the voice speaking Darija and English. Each language is read with its own
  clip, so English comes out with the accent the person has in English.
* One per tone of ``tags.TONES`` and language (``angry``, ``angry_en``): optional, used by the
  tags of the same name.

User voices live in a folder of their own (Google Drive on Colab), as ``<id>.json`` plus one
wav per clip, so they survive restarts.

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .tags import NEAREST, TONES

BUILT_IN_DIR = Path(__file__).resolve().parent / "voices"
LANGUAGE_CLIPS = ("ary", "en")
CLIPS = LANGUAGE_CLIPS + tuple(tone + suffix for tone in TONES for suffix in ("", "_en"))
_ID = re.compile(r"mine_[0-9a-f]{12}")


@dataclass
class Clip:
    path: str
    text: str
    parts: Tuple[Tuple[float, str], ...] = ()     # its sentences: (second where each one ends, words)

    def upto(self, seconds: float) -> Tuple[Optional[float], str]:
        """The first sentences that fit in `seconds`: (where to cut, their words). At least one."""
        fits = [p for p in self.parts if p[0] <= seconds] or list(self.parts[:1])
        if not fits or len(fits) == len(self.parts):
            return None, self.text
        return fits[-1][0], " ".join(words for _, words in fits)


@dataclass
class Speaker:
    speaker_id: str
    name: str
    gender: str
    clips: Dict[str, Clip]
    mine: bool = False

    def clip(self, language: str, style: Optional[str] = None, borrow: bool = True) -> Tuple[Clip, bool]:
        """The clip to imitate, and whether it was recorded in `style` (or, to `borrow`, the closest tone)."""
        for tone in (style, NEAREST.get(style) if borrow else None):
            keys = (f"{tone}_en", tone) if language == "en" else (tone, f"{tone}_en")
            for key in keys:
                if key in self.clips:
                    return self.clips[key], True
        for key in (language, *LANGUAGE_CLIPS):
            if key in self.clips:
                return self.clips[key], False
        raise KeyError(self.speaker_id)

    def other_language(self, style: Optional[str] = None) -> Optional[Clip]:
        """The voice speaking English, in the same tone if it was recorded."""
        for key in (f"{style}_en", f"{NEAREST.get(style)}_en", "en"):
            if key in self.clips:
                return self.clips[key]
        return None

    @property
    def main(self) -> Clip:
        return self.clip("ary")[0]

    def to_public(self) -> dict:
        """What the web UI needs (the audio is served separately)."""
        return {"speaker_id": self.speaker_id, "name": self.name, "gender": self.gender,
                "clips": [k for k in CLIPS if k in self.clips], "mine": self.mine}


class SpeakerRegistry:
    def __init__(self, user_dir: str):
        self.user_dir = Path(user_dir)
        built_in = json.loads((BUILT_IN_DIR / "voices.json").read_text(encoding="utf-8"))
        self._built_in = [Speaker(v["speaker_id"], v["name"], v["gender"], {
            v["language"]: Clip(str(BUILT_IN_DIR / f"{v['speaker_id']}.wav"), v["text"])}) for v in built_in]

    def _mine(self) -> List[Speaker]:
        if not self.user_dir.is_dir():
            return []
        out = []
        for meta in sorted(self.user_dir.glob("mine_*.json"), key=os.path.getmtime, reverse=True):
            v = json.loads(meta.read_text(encoding="utf-8"))
            if "clips" in v:
                parts = v.get("parts", {})
                clips = {k: Clip(str(self.user_dir / f"{meta.stem}.{k}.wav"), text,
                                 tuple((float(end), words) for end, words in parts.get(k, ())))
                         for k, text in v["clips"].items()}
            else:                       # saved by the first version of the studio: one Darija clip
                clips = {"ary": Clip(str(meta.with_suffix(".wav")), v["reference_text"])}
            clips = {k: c for k, c in clips.items() if os.path.exists(c.path)}
            if any(k in clips for k in LANGUAGE_CLIPS):
                out.append(Speaker(meta.stem, v["name"], v["gender"], clips, mine=True))
        return out

    def all(self) -> List[Speaker]:
        """The user's voices first, newest first, then the built-in ones."""
        return self._mine() + self._built_in

    def get(self, speaker_id: str) -> Speaker:
        for s in self.all():
            if s.speaker_id == speaker_id:
                return s
        raise KeyError(speaker_id)

    def save(self, name: str, gender: str, clips: Dict[str, Clip]) -> Speaker:
        self.user_dir.mkdir(parents=True, exist_ok=True)
        speaker_id = f"mine_{uuid.uuid4().hex[:12]}"
        for key, clip in clips.items():
            shutil.copyfile(clip.path, self.user_dir / f"{speaker_id}.{key}.wav")
        # The json is written last: a voice without it is ignored.
        (self.user_dir / f"{speaker_id}.json").write_text(json.dumps(
            {"name": name, "gender": gender, "clips": {k: c.text for k, c in clips.items()},
             "parts": {k: c.parts for k, c in clips.items() if c.parts}},
            ensure_ascii=False), encoding="utf-8")
        return self.get(speaker_id)

    def delete(self, speaker_id: str) -> None:
        """Take one of the user's voices off the list. Its files move to ``removed/``, so a
        mistake (or a visitor on the public link) cannot destroy a recording."""
        if not _ID.fullmatch(speaker_id) or not (self.user_dir / f"{speaker_id}.json").exists():
            raise KeyError(speaker_id)
        (self.user_dir / "removed").mkdir(exist_ok=True)
        for path in list(self.user_dir.glob(f"{speaker_id}.*")):
            path.rename(self.user_dir / "removed" / path.name)
