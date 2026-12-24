"""
Delivery tags in a script, in the style of ElevenLabs: "[energetic] ... [pause] ... [laughs]".

A style tag switches to the clip the user recorded in that style. Without one, VoxCPM2 is asked
for the tone in words (vox.py). OmniVoice only copies the clip it is given, so there the style
gets the closest recorded tone, or just its tempo and loudness.

* Pauses:  [pause], [short pause], [long pause], [pause 2s]. Real silence.
* Tones:   [energetic], [sad], [angry]... and the ElevenLabs names for them. They last until the
           next one, [normal], or the end of the line. [slow] and [fast] change only the tempo.
* Sounds:  [laughs], [sighs], [gasps]. Sounds the model can make. With a clip of the user
           laughing, a sentence with a laugh in it is said that way too.

Any other tag is dropped, never read aloud.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Style:
    speed: float = 1.0
    gain: float = 1.0
    pauses: float = 1.0      # how much longer the pauses get


# A style with a recorded clip takes its tempo from the clip instead.
STYLES = {
    "energetic": Style(speed=1.1, gain=1.15, pauses=0.8),
    "happy": Style(speed=1.05, gain=1.05, pauses=0.9),
    "dramatic": Style(speed=0.88, pauses=1.6),
    "serious": Style(speed=0.95, pauses=1.2),
    "calm": Style(speed=0.93, gain=0.85, pauses=1.2),
    "sad": Style(speed=0.9, gain=0.85, pauses=1.3),
    "crying": Style(speed=0.88, gain=0.85, pauses=1.4),
    "angry": Style(speed=1.05, gain=1.2, pauses=0.8),
    "shouting": Style(speed=1.05, gain=1.35, pauses=0.8),
    "sarcastic": Style(speed=0.95, pauses=1.1),
    "curious": Style(),
    "nervous": Style(speed=1.08, gain=0.9, pauses=0.9),
    "tired": Style(speed=0.87, gain=0.8, pauses=1.4),
    "laughing": Style(speed=1.05),
    "surprised": Style(speed=1.05, gain=1.1),
    "slow": Style(speed=0.82),
    "fast": Style(speed=1.2, pauses=0.7),
}
TONES = tuple(s for s in STYLES if s not in ("slow", "fast"))      # the ones that can be recorded

# A tone that was not recorded borrows the closest one that was.
NEAREST = {"happy": "energetic", "energetic": "happy", "serious": "dramatic", "dramatic": "serious",
           "crying": "sad", "tired": "calm", "shouting": "energetic", "surprised": "energetic"}

# Said before the sentence when the tone has no recording at all.
TONE_SOUNDS = {"laughing": "[laughter]", "surprised": "[surprise-ah]"}

_SYNONYMS = {
    "energetic": "excited, excitedly, excitement, enthusiastic, upbeat, confident, loud, powerful, triumphant",
    "happy": "happily, cheerful, cheerfully, playful, playfully, optimistic, hopeful, content, proud, joyful",
    "dramatic": "suspense, suspenseful, mysterious, epic, tense, intense, reverent",
    "serious": "seriously, critical, firm, authoritative, professional, deadpan",
    "calm": "calmly, soft, softly, gentle, relaxed, warm, peaceful, thoughtful, reassuring, trusting, quiet, quietly, hushed",
    "sad": "sadly, sorrowful, disappointed, disappointment, let down, despair, vulnerable, bitter, emotional",
    "crying": "cries, tearful, sobbing",
    "angry": "angrily, mad, aggressive, frustrated, annoyed, irritated, impatient, disgusted, repelled, threatening",
    "shouting": "shouts, shout, yelling, yells, booming",
    "sarcastic": "sarcastically, smug, mischievous, mischievously, ironic, teasing",
    "curious": "intrigued, puzzled, confused, questioning",
    "nervous": "nervously, anxious, scared, fearful, jittery, stressed, frazzled, worried, threatened, cautious, hesitant",
    "tired": "bored, sleepy, exhausted",
    "laughing": "amused, joking, giggling, starts laughing, laughs harder",
    "surprised": "amazed, disbelief, startled, shocked",
    "slow": "slowly, drawn out", "fast": "quickly, rushed, speedy, snappy, hurried, busy",
}
_STYLE_OF = {word: style for style, words in _SYNONYMS.items() for word in [style, *words.split(", ")]}
_NORMAL = {"normal", "neutral", "reset"}

_PAUSES = {"pause": 0.7, "short pause": 0.35, "long pause": 1.4, "beat": 0.35, "silence": 1.0}
_TIMED_PAUSE = re.compile(r"(?:pause|silence)\s*:?\s*(\d+(?:\.\d+)?)\s*(?:s|sec|seconds?)?")
MAX_PAUSE = 5.0

# what people write -> the tag OmniVoice knows
_SOUNDS = {
    "laughter": "laughter", "laugh": "laughter", "laughs": "laughter",
    "chuckles": "laughter", "giggles": "laughter",
    "sigh": "sigh", "sighs": "sigh", "exhales": "sigh",
    "gasps": "surprise-ah", "gasp": "surprise-ah", "wow": "surprise-wa",
}
_NATIVE = re.compile(r"(?:confirmation-en|question-(?:en|ah|oh|ei|yi)|surprise-(?:ah|oh|wa|yo)|dissatisfaction-hnn)")

_TOKEN = re.compile(r"\[([^\[\]\n]{1,40})\]|(\s*\n\s*)")


@dataclass
class Section:
    text: str
    style: Optional[str] = None
    pause: float = 0.0       # silence after it
    language: Optional[str] = None      # when it is not the one of the script


def _pause_seconds(tag: str) -> Optional[float]:
    timed = _TIMED_PAUSE.fullmatch(tag)
    return min(float(timed[1]), MAX_PAUSE) if timed else _PAUSES.get(tag)


def _style(tag: str) -> Optional[str]:
    """The tone of a tag. In a longer one, like "nervous, trying to sound confident", the first
    word that names a tone counts."""
    found = [_STYLE_OF[w] for w in [tag, *re.split(r"[\s,]+", tag)] if w in _STYLE_OF]
    return next((s for s in found if s in TONES), found[0] if found else None)


def parse(text: str, line: float = 0.45, paragraph: float = 0.75) -> List[Section]:
    """Cut a script where the style changes or a pause is asked for. Sound tags stay in the text."""
    sections: List[Section] = []
    style: Optional[str] = None
    buf = ""

    def close(pause: float) -> None:
        nonlocal buf
        if re.search(r"\w", buf):
            sections.append(Section(buf.strip(), style, pause))
        elif sections:
            sections[-1].pause = max(sections[-1].pause, pause)
        buf = ""

    pos = 0
    for m in _TOKEN.finditer(text or ""):
        buf += text[pos:m.start()]
        pos = m.end()
        if m[2] is not None:                       # end of line: the style ends too
            # A tag alone on its line is for the line after it.
            alone = not re.search(r"\w", buf) and (not sections or sections[-1].style != style)
            close(paragraph if m[2].count("\n") > 1 else line)
            if not alone:
                style = None
            continue
        tag = re.sub(r"\s+", " ", m[1]).strip().lower()
        seconds = _pause_seconds(tag)
        if seconds is not None:
            close(seconds)
        elif tag in _NORMAL:
            close(0.0)
            style = None
        elif tag in _SOUNDS or _NATIVE.fullmatch(tag):
            buf += f" [{_SOUNDS.get(tag, tag)}] "
        elif _style(tag):
            close(0.0)
            style = _style(tag)
        else:
            buf += " "
    buf += (text or "")[pos:]
    close(0.0)
    if sections:
        sections[-1].pause = 0.0
    return sections
