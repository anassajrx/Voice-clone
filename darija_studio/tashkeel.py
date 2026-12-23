"""
Automatic tashkeel (short vowels) for Darija, written by a free Gemini model.

Two free ways to reach it, tried in this order:
* Colab's own ``google.colab.ai``: no key, nothing to set up.
* A free key from https://aistudio.google.com/apikey, given as GEMINI_API_KEY.

The model only gets to add marks. Its answer is compared with the original word by word, and
any word whose letters changed is ignored, so it can never rewrite the script.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from typing import Callable, Dict, List, Optional

from .normalization import AR_LETTERS, DIACRITICS, strip_diacritics

log = logging.getLogger("darija_studio")

Ask = Callable[[str], str]

_WORD = re.compile(f"[{AR_LETTERS}{DIACRITICS}]+")
_MARK = re.compile(f"[{DIACRITICS}]")

PROMPT = """You add tashkeel to scripts in Moroccan Darija, for a text-to-speech voice.

Mark every Arabic word the way it is said in Casablanca, NOT as in Standard Arabic:
- No case endings and no tanween (except words really said with it, like شُكْراً).
- Darija drops many short vowels: put a sukun on every letter that has no vowel after it, including the first letter of a word (كْتَبْ, بْزَّافْ, مْزْيَانْ, دْيَالْ, غَادِي).
- Always write the shadda where a letter is doubled (كُلّْشِي, دَابَا, بَدَّلْ).
- Verbs with كا/كي/غا/ما...ش follow the spoken form (كَنْخَدْمُو, كَيْبْغِي, مَا عْرَفْتْشْ).
- When a word has two readings, choose the one that fits the sentence.

Do not change, add, remove or reorder any letter, word, number, punctuation, line break, English word or [tag]. Add only the marks. Answer with the text alone, no comments.

Text:
"""


def colab_ai() -> Optional[Ask]:
    """Gemini through Colab. Call this from a notebook cell: that is where Colab gives access."""
    try:
        from google.colab import ai
        ai.generate_text("Answer with: ok")      # also keeps the access for the server's threads
        return ai.generate_text
    except Exception as e:                       # not on Colab, or no access for this account
        log.warning("Colab AI is not available: %s", e)
        return None


def gemini(key: str, model: str = "gemini-flash-latest") -> Ask:
    """Gemini with the user's own free key."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def ask(prompt: str) -> str:
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}})
        req = urllib.request.Request(url, body.encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
        with urllib.request.urlopen(req, timeout=60) as r:
            parts = json.load(r)["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)

    return ask


def merge(original: str, marked: str) -> str:
    """`original` with the marks of `marked`, for every word whose letters are the same.
    Words the user marked by hand stay as they are."""
    out: List[str] = []
    pos = at = 0
    new = _WORD.findall(marked)
    bare = [strip_diacritics(w) for w in new]
    for m in _WORD.finditer(original):
        word = m[0]
        out.append(original[pos:m.start()])
        pos = m.end()
        plain = strip_diacritics(word)
        # a few words of slack, in case the model dropped or split one
        hit = next((i for i in range(at, min(at + 6, len(bare))) if bare[i] == plain), None)
        if hit is not None:
            at = hit + 1
            if not _MARK.search(word):
                word = new[hit]
        out.append(word)
    return "".join(out) + original[pos:]


class Tashkeel:
    def __init__(self, *sources: Optional[Ask]):
        self.sources = [s for s in sources if s]
        self._done: Dict[str, str] = {}

    @property
    def available(self) -> bool:
        return bool(self.sources)

    def __call__(self, text: str) -> str:
        """Add the marks. Raises RuntimeError if no source answers."""
        if all(_MARK.search(w) for w in _WORD.findall(text)):      # nothing left to mark
            return text
        if text not in self._done:
            self._done[text] = merge(text, self._ask(text))
            if len(self._done) > 200:
                self._done.pop(next(iter(self._done)))
        return self._done[text]

    def _ask(self, text: str) -> str:
        for ask in self.sources:
            try:
                answer = ask(PROMPT + text)
                if answer and _MARK.search(answer):
                    return answer
            except Exception as e:
                log.warning("Tashkeel source failed: %s", e)
        raise RuntimeError("no tashkeel")
