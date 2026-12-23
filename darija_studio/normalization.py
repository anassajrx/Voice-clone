"""
Text normalization for Darija Studio (Moroccan Darija, Fusha, English).

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly), which targets Egyptian Arabic.
Changed here: Moroccan and Fusha number words, clock, months, currency and phone numbers,
and [tags] written for other voice tools are dropped instead of being read aloud.

Languages: "ary" (Darija), "arb" (Fusha), "en". In Arabic text, a number next to English
words is read in English ("3 tasks" -> "three tasks").
"""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_NAMES_CSV = os.path.join(_HERE, "data", "names_en_ar.csv")

# --------------------------------------------------------------------------- diacritics
# Tanween, harakat, shadda, sukun (U+064B..U+0652) + superscript alef (U+0670).
# Diacritics written by the user are passed to the model untouched: they are how a
# mispronounced word gets fixed in place (e.g. "مْخطط" vs "مُخطط").
DIACRITICS = "ً-ْٰ"
_DIACRITICS_RE = re.compile(f"[{DIACRITICS}]")
_DOUBLED_MARK_RE = re.compile(f"([{DIACRITICS}])\\1+")


def strip_diacritics(text: str) -> str:
    """Remove Arabic diacritics (harakat, tanween, shadda, sukun)."""
    return _DIACRITICS_RE.sub("", text)


# --------------------------------------------------------------------------- digits
ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
ASCII_DIGITS = "0123456789"
_AR2ASCII = {ord(a): d for a, d in zip(ARABIC_INDIC, ASCII_DIGITS)}

# --------------------------------------------------------------------------- Darija number words
_ONES = ["", "واحد", "جوج", "تلاتة", "ربعة", "خمسة", "ستة", "سبعة", "تمنية", "تسعود"]
_TEENS = ["عشرة", "حضاش", "طناش", "تلطاش", "ربعطاش", "خمسطاش", "سطاش", "سبعطاش", "تمنطاش", "تسعطاش"]
_TENS = ["", "عشرة", "عشرين", "تلاتين", "ربعين", "خمسين", "ستين", "سبعين", "تمانين", "تسعين"]
_HUNDREDS = ["", "مية", "ميتين", "تلتمية", "ربعمية", "خمسمية", "ستمية", "سبعمية", "تمنمية", "تسعمية"]
_THOUSANDS = ["", "ألف", "ألفين", "تلتالاف", "ربعالاف", "خمسالاف", "ستالاف", "سبعالاف", "تمنالاف", "تسعالاف", "عشرالاف"]
_BIG = [(1_000_000_000, "مليار"), (1_000_000, "مليون")]


def _darija_below_1000(n: int) -> str:
    parts: List[str] = []
    h, rem = divmod(n, 100)
    if h:
        parts.append(_HUNDREDS[h])
    if 0 < rem < 10:
        parts.append(_ONES[rem])
    elif 10 <= rem < 20:
        parts.append(_TEENS[rem - 10])
    elif rem:
        t, o = divmod(rem, 10)
        # 22 is "tnin w 3echrin", not "jouj w 3echrin"
        parts.append((("تنين" if o == 2 else _ONES[o]) + " و" if o else "") + _TENS[t])
    return " و".join(parts)


def number_to_darija_words(n: int) -> str:
    """2026 -> 'ألفين وستة وعشرين'."""
    if n == 0:
        return "صفر"
    words: List[str] = []
    for value, name in _BIG:
        count, n = divmod(n, value)
        if count == 1:
            words.append(name)
        elif count:
            words.append(f"{number_to_darija_words(count)} د ال{name}")
    count, n = divmod(n, 1000)
    if 0 < count <= 10:
        words.append(_THOUSANDS[count])
    elif count:
        words.append(_darija_below_1000(count) + " ألف")
    if n:
        words.append(_darija_below_1000(n))
    return " و".join(words)


# --------------------------------------------------------------------------- Fusha number words
_F_ONES = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
           "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر"]
_F_TENS = ["", "", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
_F_HUNDREDS = ["", "مئة", "مئتان", "ثلاثمئة", "أربعمئة", "خمسمئة", "ستمئة", "سبعمئة", "ثمانمئة", "تسعمئة"]
_F_SCALES = [(1_000_000_000, "مليار", "ملياران", "مليارات"), (1_000_000, "مليون", "مليونان", "ملايين"),
             (1_000, "ألف", "ألفان", "آلاف")]


def _fusha_below_1000(n: int) -> str:
    parts: List[str] = []
    h, rem = divmod(n, 100)
    if h:
        parts.append(_F_HUNDREDS[h])
    if 0 < rem < 20:
        parts.append(_F_ONES[rem])
    elif rem:
        t, o = divmod(rem, 10)
        parts.append((_F_ONES[o] + " و" if o else "") + _F_TENS[t])
    return " و".join(parts)


def number_to_fusha_words(n: int) -> str:
    """2026 -> 'ألفان وستة وعشرون'."""
    if n == 0:
        return "صفر"
    words: List[str] = []
    for value, one, two, few in _F_SCALES:
        count, n = divmod(n, value)
        if count == 1:
            words.append(one)
        elif count == 2:
            words.append(two)
        elif count:
            words.append(f"{number_to_fusha_words(count)} {few if count <= 10 else one}")
    if n:
        words.append(_fusha_below_1000(n))
    return " و".join(words)


# --------------------------------------------------------------------------- English number words
_EN_SMALL = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
             "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_EN_SCALES = [(1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand")]
_EN_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
           "nine": "ninth", "twelve": "twelfth"}


def _en_below_1000(n: int) -> str:
    parts = []
    h, rem = divmod(n, 100)
    if h:
        parts.append(_EN_SMALL[h] + " hundred")
    if rem:
        if rem < 20:
            parts.append(_EN_SMALL[rem])
        else:
            t, o = divmod(rem, 10)
            parts.append(_EN_TENS[t] + ("-" + _EN_SMALL[o] if o else ""))
    return " ".join(parts)


def number_to_english_words(n: int) -> str:
    """Convert a non-negative integer to English words: 1250 -> 'one thousand two hundred fifty'."""
    if n == 0:
        return "zero"
    if n < 0:
        return "minus " + number_to_english_words(-n)
    words = []
    for value, name in _EN_SCALES:
        if n >= value:
            count, n = divmod(n, value)
            words.append(_en_below_1000(count) + " " + name)
    if n:
        words.append(_en_below_1000(n))
    return " ".join(words)


def english_ordinal(n: int) -> str:
    words = number_to_english_words(n)
    head, sep, last = words.rpartition(" ") if " " in words else ("", "", words)
    stem, dash, unit = last.rpartition("-") if "-" in last else ("", "", last)
    if unit in _EN_ORD:
        unit = _EN_ORD[unit]
    elif unit.endswith("y"):
        unit = unit[:-1] + "ieth"
    else:
        unit += "th"
    last = stem + dash + unit
    return (head + sep + last) if head else last


def english_year(y: int) -> str:
    if 2000 <= y < 2010:
        return number_to_english_words(y)
    hi, lo = divmod(y, 100)
    if 1000 <= y < 10000 and lo:
        return f"{number_to_english_words(hi)} {'oh ' + _EN_SMALL[lo] if lo < 10 else number_to_english_words(lo)}"
    return number_to_english_words(y)


# --------------------------------------------------------------------------- language-dispatched readers
def say_number(n: int, lang: str) -> str:
    if n < 0:
        return ("minus " if lang == "en" else "ناقص ") + say_number(-n, lang)
    return {"en": number_to_english_words, "arb": number_to_fusha_words}.get(lang, number_to_darija_words)(n)


def say_decimal(num_str: str, lang: str) -> str:
    """'3.5' -> 'تلاتة فاصلة خمسة' / 'three point five' (fraction read digit by digit)."""
    whole, dot, frac = num_str.partition(".")
    words = say_number(int(whole or "0"), lang)
    if dot:
        words += (" point " if lang == "en" else " فاصلة ") + " ".join(say_number(int(d), lang) for d in frac)
    return words


# --------------------------------------------------------------------------- time
_HOUR = ["الطناش", "الوحدة", "الجوج", "التلاتة", "الربعة", "الخمسة", "الستة", "السبعة", "التمنية", "التسعود", "العشرة", "الحضاش"]
_MINUTES = {5: "وقسم", 10: "وقسمين", 15: "وربع", 20: "وتلت", 30: "ونص",
            40: "قل تلت", 45: "قل ربع", 50: "قل قسمين", 55: "قل قسم"}
_F_HOUR = ["الثانية عشرة", "الواحدة", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة", "العاشرة", "الحادية عشرة"]
_F_MINUTES = {15: "والربع", 20: "والثلث", 30: "والنصف", 40: "إلا ثلثا", 45: "إلا ربعا"}


def _say_time(h: int, mn: int, lang: str) -> str:
    """Darija: 3:30 -> 'التلاتة ونص', 7:45 -> 'التمنية قل ربع', 5:10 -> 'الخمسة وقسمين'."""
    if lang == "en":
        hour = number_to_english_words(h % 12 or 12)
        if mn == 0:
            return f"{hour} o'clock"
        return f"{hour} {'oh ' + _EN_SMALL[mn] if mn < 10 else number_to_english_words(mn)}"
    hours, fractions = (_F_HOUR, _F_MINUTES) if lang == "arb" else (_HOUR, _MINUTES)
    if mn == 0:
        return hours[h % 12]
    if mn in fractions:
        # "quarter to" and the like name the next hour
        return f"{hours[(h + (mn >= 40)) % 12]} {fractions[mn]}"
    return f"{hours[h % 12]} و{say_number(mn, lang)} دقيقة"


# --------------------------------------------------------------------------- phone numbers
def _say_phone_number(raw: str, lang: str) -> str:
    """Moroccan way, two digits at a time: 0612345678 -> 'صفر ستة، طناش، ربعة وتلاتين، ...'.
    English reads digit by digit."""
    digits = re.sub(r"\D", "", raw)
    plus = raw.strip().startswith("+")
    if lang == "en":
        return ("plus " if plus else "") + " ".join(_EN_SMALL[int(d)] for d in digits)
    groups: List[str] = []
    if plus:                                       # +212 6 12 34 56 78
        code = 3 if digits.startswith("212") else 2
        groups.append("زائد " + say_number(int(digits[:code]), lang))
        digits = digits[code:]
        if len(digits) % 2:
            groups.append(say_number(int(digits[0]), lang))
            digits = digits[1:]
    for i in range(0, len(digits), 2):
        pair = digits[i:i + 2]
        zero = "صفر " if len(pair) == 2 and pair[0] == "0" else ""
        groups.append(zero + say_number(int(pair), lang))
    return "، ".join(groups)


# --------------------------------------------------------------------------- abbreviations & units
# Expanded wherever they appear as whole tokens.
ABBREVIATIONS: Dict[str, str] = {
    "د.": "دكتور",
    "ذ.": "أستاذ",
    "إلخ": "إلى آخره",
    "الخ": "إلى آخره",
}
LATIN_ABBREVIATIONS: Dict[str, tuple] = {           # (Arabic context, English context)
    "Dr.": ("دكتور", "doctor"),
    "Mr.": ("السي", "mister"),
    "Mrs.": ("مدام", "missus"),
    "Eng.": ("مهندس", "engineer"),
    "etc.": ("إلى آخره", "et cetera"),
    "e.g.": ("مثلا", "for example"),
    "i.e.": ("يعني", "that is"),
    "vs.": ("ضد", "versus"),
}
# Units: expanded ONLY right after a number ("12 كم" -> "12 كيلومتر"; "كم كبير" stays as is).
UNITS: Dict[str, tuple] = {                          # (Arabic, English)
    "كجم": ("كيلوغرام", "kilograms"), "كج": ("كيلو", "kilos"), "كم": ("كيلومتر", "kilometers"),
    "سم": ("سنتيمتر", "centimeters"), "مم": ("ميليمتر", "millimeters"), "مل": ("ميليلتر", "milliliters"),
    "kg": ("كيلوغرام", "kilograms"), "km": ("كيلومتر", "kilometers"), "cm": ("سنتيمتر", "centimeters"),
    "mm": ("ميليمتر", "millimeters"), "ml": ("ميليلتر", "milliliters"), "GB": ("جيغا", "gigabytes"),
    "MB": ("ميغا", "megabytes"),
}
# am / pm markers: only right after a time or an hour number.
DAY_PART: Dict[str, tuple] = {"ص": ("د الصباح", "a m"), "م": ("د العشية", "p m"),
                              "am": ("د الصباح", "a m"), "pm": ("د العشية", "p m")}
DAY_PART_FUSHA = {"د الصباح": "صباحا", "د العشية": "مساء"}

# --------------------------------------------------------------------------- currencies
CURRENCY: Dict[str, tuple] = {                       # (Arabic, English)
    "درهم": ("درهم", "dirhams"), "MAD": ("درهم", "dirhams"), "DH": ("درهم", "dirhams"), "dh": ("درهم", "dirhams"),
    "Dh": ("درهم", "dirhams"), "د.م": ("درهم", "dirhams"), "AED": ("درهم", "dirhams"),
    "$": ("دولار", "dollars"), "USD": ("دولار", "dollars"), "€": ("أورو", "euros"), "EUR": ("أورو", "euros"),
    "£": ("باوند", "pounds"), "SAR": ("ريال", "riyals"),
}

# --------------------------------------------------------------------------- months
MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "ماي", 6: "يونيو",
          7: "يوليوز", 8: "غشت", 9: "شتنبر", 10: "أكتوبر", 11: "نونبر", 12: "دجنبر"}
MONTHS_EN = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
             7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"}

# --------------------------------------------------------------------------- symbols
SYMBOL_WORDS = {"@": ("آت", "at"), "&": ("و", "and"), "+": ("زائد", "plus"),
                "=": ("يساوي", "equals"), "#": ("هاشتاغ", "hashtag")}

AR_LETTERS = "ء-ي"
WORD_RE = re.compile(f"[A-Za-z]+|[{AR_LETTERS}]+")
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
HANDLE_RE = re.compile(r"(?<!\w)@(\w+)")
DOMAIN_RE = re.compile(r"\b([A-Za-z0-9-]+)\.(com|net|org|io|ai|ma|co|me|dev|app|edu|gov)\b", re.I)
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b")
PHONE_RE = re.compile(r"(?<![\d+])(\+\d[\d\s-]{7,}\d|0[\d\s-]{7,}\d)(?!\d)")
PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
NUMBER_RE = re.compile(r"(?<![\w@])(\d+(?:\.\d+)?)(?![\w@])")
# Sounds the model can make. Any other [tag] (e.g. ElevenLabs' [energetic]) is dropped.
SOUND_TAGS = {"laughter", "sigh", "confirmation-en", "question-en", "question-ah", "question-oh", "question-ei",
              "question-yi", "surprise-ah", "surprise-oh", "surprise-wa", "surprise-yo", "dissatisfaction-hnn"}
TAG_RE = re.compile(r"\[([A-Za-z][A-Za-z ,'-]*)\]")
ELLIPSIS_RE = re.compile(r"\s*(?:\.{2,}|…)\s*")


def context_language(text: str, start: int, end: int, default: str = "ary") -> str:
    """Language of the words around text[start:end]: the word right after it counts most
    (units/currencies: '250 درهم' vs '250 dollars'), then the word before, then the next ones."""
    after = WORD_RE.findall(text[end:end + 60])[:2]
    before = WORD_RE.findall(text[max(0, start - 60):start])[-2:][::-1]
    nearest = after[:1] + before[:1] + after[1:] + before[1:]      # closest words first
    score = 0
    for weight, word in zip((4, 2, 1, 1), nearest):         # a number takes its noun's language
        score += weight if word[0].isascii() else -weight
    if score == 0:
        return default
    return "en" if score > 0 else default


@dataclass
class NormalizerConfig:
    names_csv: Optional[str] = DEFAULT_NAMES_CSV
    keep_diacritics: bool = True       # pass user diacritics through (False strips them)
    transliterate_names: bool = True   # map English names -> Arabic for correct pronunciation
    expand_numbers: bool = True
    expand_dates_times: bool = True
    expand_currency: bool = True
    expand_contacts: bool = True       # email / url / @handle / phone
    expand_abbreviations: bool = True
    keep_latin: bool = True            # leave other English words for code-switching


class ArabicNormalizer:
    """
    Normalize Darija, Fusha or English text (also mixed) for speech.

        norm = ArabicNormalizer()
        norm("عندي meeting مع 3:30 وخاصني 250 درهم")
        norm("The meeting is at 3:30 and costs 250 dollars", language="en")

    Numbers are read in the language of the words around them, so code-switched text
    reads naturally: "عندي 3 tasks" -> English "three", "عندي 3 مشاريع" -> Arabic "تلاتة".

    Diacritics typed by the user are kept, so a mispronounced word can be fixed in place:
        norm("هادشي مْزيان")
    """

    def __init__(self, config: Optional[NormalizerConfig] = None, **kwargs):
        self.cfg = config or NormalizerConfig(**kwargs)
        self._names: Dict[str, str] = {}
        if self.cfg.transliterate_names and self.cfg.names_csv:
            self._load_names(self.cfg.names_csv)

    # ---------------------------------------------------------------- names
    def _load_names(self, path: str) -> None:
        if not os.path.exists(path):
            return
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                en = (row.get("english") or "").strip()
                ar = (row.get("arabic") or "").strip()
                if en and ar:
                    self._names[en.lower()] = ar

    def add_names(self, mapping: Dict[str, str]) -> None:
        """Add/override English-name -> Arabic-form entries (e.g. {'Ziad': 'زياد'})."""
        self._names.update({k.strip().lower(): v.strip() for k, v in mapping.items()})

    def transliterate_names(self, text: str) -> str:
        """Replace known English names (whole word, case-insensitive) with Arabic forms."""
        return re.sub(r"[A-Za-z]+", lambda m: self._names.get(m.group(0).lower(), m.group(0)), text)

    # ---------------------------------------------------------------- atomic steps
    def normalize_orthography(self, text: str) -> str:
        text = text.translate(_AR2ASCII)                  # arabic-indic -> ascii digits
        text = TAG_RE.sub(lambda m: m.group(0) if m.group(1) in SOUND_TAGS else " ", text)
        text = text.replace("ـ", "")                      # tatweel
        if self.cfg.keep_diacritics:
            text = _DOUBLED_MARK_RE.sub(r"\1", text)      # "مَََ" -> "مَ"
        else:
            text = strip_diacritics(text)
        # line breaks and ellipses are pauses, not text: a comma gives a natural short pause
        text = re.sub(r"([^\s.!?؟،,؛;:])[ \t]*\n+\s*", r"\1، ", text)
        text = ELLIPSIS_RE.sub("، ", text)
        text = re.sub(r"([!?؟])\1+", r"\1", text)         # "!!!" -> "!"
        text = re.sub(r"\s+", " ", text)
        return re.sub(r"^[،,\s]+", "", text).strip()

    def expand_abbreviations(self, text: str, lang: str = "ary") -> str:
        # Whole tokens only, never inside a word ("م" must NOT fire inside "محمد").
        # Diacritics count as part of a word, so "مَ" never fires either.
        AR = AR_LETTERS + DIACRITICS
        edge_l, edge_r = rf"(?<![A-Za-z{AR}])", rf"(?![A-Za-z{AR}])"
        for abbr, full in sorted(ABBREVIATIONS.items(), key=lambda x: -len(x[0])):
            text = re.sub(edge_l + re.escape(abbr) + edge_r, " " + full + " ", text)
        for abbr, (ar, en) in LATIN_ABBREVIATIONS.items():
            text = re.sub(edge_l + re.escape(abbr) + edge_r,
                          lambda m: " " + (en if lang == "en" else ar) + " ", text)
        return text

    def expand_units(self, text: str, lang: str = "ary") -> str:
        """Units and am/pm, only right after a number/time: '12 كم' -> '12 كيلومتر', 'كم كبير' unchanged."""
        AR = AR_LETTERS + DIACRITICS
        for unit, (ar, en) in sorted(UNITS.items(), key=lambda x: -len(x[0])):
            text = re.sub(rf"(\d+(?:\.\d+)?)\s*{re.escape(unit)}(?![A-Za-z{AR}])",
                          lambda m: f"{m.group(1)} {self._pick(text, m, lang, ar, en)}", text)
        for mark, (ar, en) in DAY_PART.items():
            text = re.sub(rf"(\b\d{{1,2}}(?::\d{{2}})?)\s*{re.escape(mark)}(?![A-Za-z{AR}])",
                          lambda m: f"{m.group(1)} {self._pick(text, m, lang, DAY_PART_FUSHA[ar] if lang == 'arb' else ar, en)}", text)
        return text

    def expand_contacts(self, text: str, lang: str = "ary") -> str:
        text = URL_RE.sub(lambda m: self._say_url(m.group(0)), text)
        text = EMAIL_RE.sub(lambda m: self._say_email(m.group(0)), text)
        text = DOMAIN_RE.sub(lambda m: f" {m.group(1)} dot {m.group(2)} ", text)   # "gmail.com" -> "gmail dot com"
        text = HANDLE_RE.sub(lambda m: (" at " if lang == "en" else " آت ") + m.group(1) + " ", text)
        text = PHONE_RE.sub(lambda m: f" {_say_phone_number(m.group(1), self._lang(text, m, lang))} ", text)
        return text

    def expand_dates_times(self, text: str, lang: str = "ary") -> str:
        def _date(m):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y = y + 2000 if y < 100 else y
            if self._lang(text, m, lang) == "en":
                return f"{MONTHS_EN.get(mo, number_to_english_words(mo))} {english_ordinal(d)}, {english_year(y)}"
            return f"{say_number(d, lang)} {MONTHS.get(mo) or say_number(mo, lang)} {say_number(y, lang)}"

        def _time(m):
            h, mn = int(m.group(1)), int(m.group(2))
            return _say_time(h, mn, self._lang(text, m, lang))

        text = DATE_RE.sub(_date, text)
        return TIME_RE.sub(_time, text)

    def expand_currency(self, text: str, lang: str = "ary") -> str:
        # "250 درهم" / "250 MAD" / "$50" / "50$"
        for sym, (ar, en) in sorted(CURRENCY.items(), key=lambda x: -len(x[0])):
            esym = re.escape(sym)
            rb = r"\b" if sym[-1].isalnum() else ""
            for pat in (rf"(\d+(?:\.\d+)?)\s*{esym}{rb}", rf"{esym}\s*(\d+(?:\.\d+)?)"):
                def repl(m, ar=ar, en=en, src=text):
                    l = self._lang(src, m, lang)
                    return say_decimal(m.group(1), l) + " " + (en if l == "en" else ar)
                text = re.sub(pat, repl, text)
        return text

    def expand_numbers(self, text: str, lang: str = "ary") -> str:
        text = PERCENT_RE.sub(lambda m: say_decimal(m.group(1), self._lang(text, m, lang)) +
                              (" percent" if self._lang(text, m, lang) == "en" else (" في المئة" if lang == "arb" else " فالمية")), text)
        return NUMBER_RE.sub(lambda m: say_decimal(m.group(1), self._lang(text, m, lang)), text)

    def expand_symbols(self, text: str, lang: str = "ary") -> str:
        for sym, (ar, en) in SYMBOL_WORDS.items():
            text = text.replace(sym, f" {en if lang == 'en' else ar} ")
        return text

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _lang(text: str, m: re.Match, lang: str) -> str:
        """English-only text reads everything in English; otherwise follow the context."""
        return "en" if lang == "en" else context_language(text, m.start(), m.end(), lang)

    def _pick(self, text, m, lang, ar, en):
        return en if self._lang(text, m, lang) == "en" else ar

    def _say_email(self, s: str) -> str:
        local, _, domain = s.partition("@")
        spell = lambda x: x.replace(".", " dot ").replace("-", " ").replace("_", " ")
        return f" {spell(local)} at {spell(domain)} "

    def _say_url(self, s: str) -> str:
        s = re.sub(r"^https?://", "", s).rstrip("/").replace("www.", "")
        return " " + s.replace(".", " dot ").replace("/", " slash ") + " "

    # ---------------------------------------------------------------- pipeline
    def normalize(self, text: str, language: str = "ary") -> str:
        """Normalize `text`. `language`: 'ary' (Darija), 'arb' (Fusha), or 'en' (read everything in English)."""
        if not text:
            return ""
        lang = language if language in ("en", "arb") else "ary"
        text = self.normalize_orthography(text)
        if self.cfg.expand_abbreviations:
            text = self.expand_abbreviations(text, lang)
            text = self.expand_units(text, lang)
        if self.cfg.expand_contacts:
            text = self.expand_contacts(text, lang)
        if self.cfg.expand_dates_times:
            text = self.expand_dates_times(text, lang)
        if self.cfg.expand_currency:
            text = self.expand_currency(text, lang)
        if self.cfg.expand_numbers:
            text = self.expand_numbers(text, lang)
        text = self.expand_symbols(text, lang)
        if self.cfg.transliterate_names and lang != "en":   # English names -> Arabic (e.g. Ahmed -> أحمد)
            text = self.transliterate_names(text)
        text = re.sub(r"\s+", " ", text)
        return re.sub(r" ([.،,!?؟؛;:])", r"\1", text).strip()

    __call__ = normalize
