"""
Delivery tags in a script, in the style of ElevenLabs: "[energetic] ... [pause] ... [laughs]".

OmniVoice has no emotion control when it clones a voice: it copies the delivery of the clip it
is given. So a style tag switches to the clip the user recorded in that style. A voice without
one only gets the style's tempo and loudness.

* Pauses:  [pause], [short pause], [long pause], [pause 2s]. Real silence.
* Styles:  [energetic], [dramatic], [calm] and their synonyms. They last until the next style
           tag, [normal], or the end of the line. [slow] and [fast] change only the tempo.
* Sounds:  [laughs], [sighs], [surprised]... Sounds the model can make.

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


# A style with a recorded clip takes its tempo and energy from the clip instead.
STYLES = {
    "energetic": Style(speed=1.1, gain=1.15, pauses=0.8),
    "dramatic": Style(speed=0.88, pauses=1.6),
    "calm": Style(speed=0.93, gain=0.85, pauses=1.2),
    "slow": Style(speed=0.82),
    "fast": Style(speed=1.2, pauses=0.7),
}

_SYNONYMS = {
    "energetic": "excited playful happy enthusiastic cheerful upbeat confident loud",
    "dramatic": "serious intense suspense suspenseful mysterious epic tense",
    "calm": "soft softly gentle relaxed warm sad thoughtful reassuring",
    "slow": "slowly", "fast": "quickly rushed",
}
_STYLE_OF = {word: style for style, words in _SYNONYMS.items() for word in [style, *words.split()]}
_NORMAL = {"normal", "neutral", "reset"}

_PAUSES = {"pause": 0.7, "short pause": 0.35, "long pause": 1.4, "beat": 0.35, "silence": 1.0}
_TIMED_PAUSE = re.compile(r"(?:pause|silence)\s*:?\s*(\d+(?:\.\d+)?)\s*(?:s|sec|seconds?)?")
MAX_PAUSE = 5.0

# what people write -> the tag OmniVoice knows
_SOUNDS = {
    "laughter": "laughter", "laugh": "laughter", "laughs": "laughter", "laughing": "laughter",
    "chuckles": "laughter", "giggles": "laughter",
    "sigh": "sigh", "sighs": "sigh", "exhales": "sigh",
    "surprised": "surprise-ah", "gasps": "surprise-ah", "wow": "surprise-wa",
    "curious": "question-ah", "annoyed": "dissatisfaction-hnn",
}
_NATIVE = re.compile(r"(?:confirmation-en|question-(?:en|ah|oh|ei|yi)|surprise-(?:ah|oh|wa|yo)|dissatisfaction-hnn)")

TAG = re.compile(r"\[([^\[\]\n]{1,40})\]")
_TOKEN = re.compile(r"\[([^\[\]\n]{1,40})\]|(\s*\n\s*)")


@dataclass
class Section:
    text: str
    style: Optional[str] = None
    pause: float = 0.0       # silence after it


def _pause_seconds(tag: str) -> Optional[float]:
    timed = _TIMED_PAUSE.fullmatch(tag)
    return min(float(timed[1]), MAX_PAUSE) if timed else _PAUSES.get(tag)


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
        elif tag in _STYLE_OF or tag in _NORMAL:
            close(0.0)
            style = _STYLE_OF.get(tag)
        elif tag in _SOUNDS or _NATIVE.fullmatch(tag):
            buf += f" [{_SOUNDS.get(tag, tag)}] "
        else:
            buf += " "
    buf += (text or "")[pos:]
    close(0.0)
    if sections:
        sections[-1].pause = 0.0
    return sections
