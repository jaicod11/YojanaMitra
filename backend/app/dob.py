"""Date of birth: an age worked out in code when understand() left it empty.

understand-v4.1 (frozen) extracts an age only when the person states one, so
"I was born on 11 November 1987" leaves age null and every age condition
unknown. This module reads such a date and works out the age.

Where a date counts:
- **In the description** (apply), only with a birth cue in the same
  sentence: born, birth (birthday, date of birth), DOB / D.O.B., जन्म
  (जन्मतिथि, जन्मदिन), జన్మ, పుట్టిన or పుట్టాను. Never when that sentence
  names a relative (son, daughter, wife, husband, mother, father, child, and
  the like, in English, Hindi and Telugu): it may be someone else's
  birthday. If the sentences that qualify give different ages, none is used.
- **As the reply to a follow-up question about age** (from_reply, called by
  app/answers.py): a bare date counts, because the question is the cue. A
  relative in the reply still rules it out.

Formats: "11 November 1987", "11 Nov 1987", "11th Nov, 1987", "Nov 11, 1987",
"11/11/1987", "11-11-1987", "11.11.1987", "1987-11-11", Hindi and Telugu
month names (नवंबर, నవంబర్, ...), and Devanagari and Telugu digits. The year
must have four digits.

A numeric date such as 05/06/1987 reads day first (5 June, as India writes
it) or month first (6 May). When both readings are real dates that give
different ages, the day-first age is used at confidence "low". The matcher
never uses a low-confidence value, so that age check stays unknown and can
never fail. Otherwise the confidence is "high".

The age is in whole years on today's date in India (UTC+5:30, Asia/Kolkata's
offset, which has no daylight saving). A 29 February birthday counts from 1
March in other years. A date in the future, or an age outside 1-110, is
rejected. CLOCK gives today's date; tests replace it.

The evidence is the exact span of the person's text from the cue to the date
(or the other way round), or the date alone when a reply has no cue, so it is
grounded in what they wrote. main.py reports the field's source as "derived".

Off by default: main.py runs it only when DOB_AGE is "1" (CLAUDE.md rule 2),
after understand() and the unit guard and before the answers and
corrections, so an explicit correction always wins. apply() runs only when
the age is null. A filled age can change a status, from unknown age checks to
passes or fails; with low confidence it can't. Each fill is logged with its
confidence, never the date or the age.
"""
import copy
import logging
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

FLAG = "DOB_AGE"
IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")
MIN_AGE, MAX_AGE = 1, 110

log = logging.getLogger("yojanamitra.dob")


def today_in_india(now=None):
    """Today's date in India. now is an aware datetime (default: the current time)."""
    return (now or datetime.now(timezone.utc)).astimezone(IST).date()


CLOCK = today_in_india


def enabled():
    """True only when DOB_AGE is exactly "1"."""
    return os.getenv(FLAG, "").strip() == "1"


# Devanagari and Telugu digits, one character for one, so a position in the
# translated text is the same position in the person's text.
_DIGITS = str.maketrans("०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯", "01234567890123456789")

# Word edges that also work in Devanagari and Telugu, whose vowel signs \w
# doesn't match. _START/_END: no letter, digit or Indic character next to it;
# _ALPHA_*: no letter or Indic character (a digit may touch: "11Nov1987").
_INDIC = "ऀ-ॿఀ-౿"
_START, _END = rf"(?<![\w{_INDIC}])", rf"(?![\w{_INDIC}])"
_ALPHA_START, _ALPHA_END = rf"(?<![A-Za-z{_INDIC}])", rf"(?![A-Za-z{_INDIC}])"

MONTHS = {
    1: ("january", "jan", "जनवरी", "జనవరి"),
    2: ("february", "feb", "फरवरी", "फ़रवरी", "फ़रवरी", "ఫిబ్రవరి"),
    3: ("march", "mar", "मार्च", "మార్చి", "మార్చ్"),
    4: ("april", "apr", "अप्रैल", "अप्रेल", "ఏప్రిల్"),
    5: ("may", "मई", "మే"),
    6: ("june", "jun", "जून", "జూన్"),
    7: ("july", "jul", "जुलाई", "జూలై", "జులై"),
    8: ("august", "aug", "अगस्त", "ఆగస్టు", "ఆగస్ట్", "ఆగష్టు"),
    9: ("september", "sept", "sep", "सितंबर", "सितम्बर", "సెప్టెంబర్", "సెప్టెంబరు"),
    10: ("october", "oct", "अक्टूबर", "अक्तूबर", "అక్టోబర్", "అక్టోబరు"),
    11: ("november", "nov", "नवंबर", "नवम्बर", "నవంబర్", "నవంబరు"),
    12: ("december", "dec", "दिसंबर", "दिसम्बर", "డిసెంబర్", "డిసెంబరు"),
}
_MONTH_NUMBER = {name: number for number, names in MONTHS.items() for name in names}
_MONTH = (_ALPHA_START + "(?P<mon>" + "|".join(sorted(map(re.escape, _MONTH_NUMBER), key=len, reverse=True))
          + ")" + _ALPHA_END + r"\.?")
_DAY = r"(?P<d>\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?P<y>\d{4})(?!\d)"
_NO_DIGIT_BEFORE = r"(?<!\d)(?<!\d[./-])"            # not inside a longer run of numbers
_NO_DIGIT_AFTER = r"(?!\d)(?![./-]\d)"

# (kind, pattern). kind "dmy"/"mdy": a month name; "numeric": day and month
# in either order; "iso": year first.
_DATE_PATTERNS = [
    ("dmy", re.compile(_NO_DIGIT_BEFORE + _DAY + r"(?:\s*of)?[\s,./-]*" + _MONTH + r"[\s,./-]*" + _YEAR, re.I)),
    ("mdy", re.compile(_MONTH + r"\s*" + _DAY + r"(?:\s*,\s*|\s+)" + _YEAR, re.I)),
    ("numeric", re.compile(_NO_DIGIT_BEFORE + r"(?P<a>\d{1,2})(?P<sep>[/.-])(?P<b>\d{1,2})(?P=sep)(?P<y>\d{4})"
                           + _NO_DIGIT_AFTER)),
    ("iso", re.compile(_NO_DIGIT_BEFORE + r"(?P<y>\d{4})(?P<sep>[/.-])(?P<m>\d{1,2})(?P=sep)(?P<d>\d{1,2})"
                       + _NO_DIGIT_AFTER)),
]

_CUE = re.compile(r"\bdate\s+of\s+birth\b|\bborn\b|\bbirth\w*|\bd\.?o\.?b\b\.?|" + _START + r"(?:जन्म|జన్మ|పుట్టిన|పుట్టాను)", re.I)

# Someone else's birthday. Telugu words take their endings directly
# (కొడుకుది, భార్యకు), so they match from the start of a word.
_RELATIVE = re.compile(
    r"\b(?:sons?|daughters?|wife|wives|husbands?|mothers?|fathers?|moms?|mums?|dads?|parents?|child|children|kids?"
    r"|bab(?:y|ies)|brothers?|sisters?|grand(?:son|daughter|child|children|mother|father|parent)s?|in-laws?)\b"
    "|" + _START + "(?:बेटा|बेटे|बेटी|बेटियाँ|बेटियां|बेटियों|बेटों|पुत्र|पुत्री|पुत्रों|पत्नी|पति|माँ|मां|माता|मम्मी|पिता|पिताजी"
    "|पापा|बच्चा|बच्चे|बच्ची|बच्चों|संतान|भाई|बहन|दादा|दादी|नाना|नानी|पोता|पोती|सास|ससुर)" + _END
    + "|" + _START + "(?:కొడుక|కుమారు|కుమార్తె|కూతుర|భార్య|భర్త|అమ్మ|తల్లి|నాన్న|తండ్రి|పిల్ల|అబ్బాయి|మనవ|అన్నయ్య"
    "|అక్క|తమ్ము|చెల్లె)|" + _START + "అన్న" + _END,
    re.I)

# A sentence ends at . ! ? followed by a space or the end, and at । ॥ or a
# new line; never inside a date or a cue ("Nov. 11", "D.O.B. 11/11/1987").
_BOUNDARY = re.compile(r"[.!?](?=\s|$)|[।॥\n]")


@dataclass(frozen=True)
class Reading:
    """A date of birth read from the person's text."""
    age: int
    confidence: str              # "high", or "low" for a day/month order that changes the age
    born: date
    evidence: str                # the exact span of their text: the date, with its cue if there is one


def age_on(born, today):
    """Whole years from born to today; a 29 February birthday counts from 1 March."""
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def _valid(year, month, day, today):
    """The date and its age, or None: not a real date, in the future, or an age outside 1-110."""
    try:
        born = date(year, month, day)
    except ValueError:
        return None
    if born > today:
        return None
    age = age_on(born, today)
    return (born, age) if MIN_AGE <= age <= MAX_AGE else None


def _readings(kind, m, today):
    """(born, age, confidence) for one date match, or None."""
    y = int(m.group("y"))
    if kind in ("dmy", "mdy"):
        options = [(y, _MONTH_NUMBER[m.group("mon").lower()], int(m.group("d")))]
    elif kind == "iso":
        options = [(y, int(m.group("m")), int(m.group("d")))]
    else:                                               # day first, as India writes it
        a, b = int(m.group("a")), int(m.group("b"))
        options = [(y, b, a)] + ([(y, a, b)] if a != b else [])
    valid = [v for v in (_valid(*o, today) for o in options) if v]
    if not valid:
        return None
    (born, age), ages = valid[0], {a for _, a in valid}
    return born, age, "low" if len(ages) > 1 else "high"


def _dates(text):
    """[(start, end, kind, match)] for every date, leftmost first, no overlaps."""
    found = sorted(((m.start(), m.end(), kind, m) for kind, rx in _DATE_PATTERNS for m in rx.finditer(text)),
                   key=lambda d: (d[0], -d[1]))
    kept = []
    for d in found:
        if not kept or d[0] >= kept[-1][1]:
            kept.append(d)
    return kept


def candidates(text, today=None):
    """Every date in text, leftmost first, as {"cue", "relative", "reading"}:
    whether its sentence has a birth cue, whether it names a relative, and
    the Reading (None when it isn't a valid date of birth: not a real date,
    in the future, or an age outside 1-110). The reading's evidence includes
    the nearest cue in the sentence, if any. scripts/check_dob.py reports
    these."""
    if not isinstance(text, str) or not text.strip():
        return []
    today = today or CLOCK()
    plain = text.translate(_DIGITS)
    dates = _dates(plain)
    cues = [(m.start(), m.end()) for m in _CUE.finditer(plain)]
    protected = [(s, e) for s, e, _, _ in dates] + cues
    bounds = [m.start() for m in _BOUNDARY.finditer(plain) if not any(s <= m.start() < e for s, e in protected)]
    out = []
    for start, end, kind, m in dates:
        left = max((b + 1 for b in bounds if b < start), default=0)
        right = min((b for b in bounds if b >= end), default=len(plain))
        near = [c for c in cues if c[0] >= left and c[1] <= right]
        reading, span = _readings(kind, m, today), (start, end)
        if near:
            cue = min(near, key=lambda c: max(c[0] - end, start - c[1], 0))     # the gap between them
            span = (min(start, cue[0]), max(end, cue[1]))
        out.append({"cue": bool(near), "relative": bool(_RELATIVE.search(plain, left, right)),
                    "reading": reading and Reading(reading[1], reading[2], reading[0],
                                                   text[span[0]:span[1]].strip())})
    return out


def _find(text, today, cue_required):
    """The Reading for the person's own date of birth in text, or None."""
    found = [c["reading"] for c in candidates(text, today)
             if c["reading"] and not c["relative"] and (c["cue"] or not cue_required)]
    if not found or len({r.age for r in found}) > 1:
        return None                                     # none, or dates that disagree: no age
    return found[0]


def from_description(text, today=None):
    """The person's own date of birth in a description: a date with a birth
    cue in its sentence and no relative there. None when there is none, or
    when the dates that count give different ages."""
    return _find(text, today, cue_required=True)


def from_reply(text, today=None):
    """A reply to a follow-up question about age: the question is the cue,
    so a bare date counts. None when there is no date, a relative is named,
    or the dates give different ages."""
    return _find(text, today, cue_required=False)


def apply(understood, text, today=None):
    """(a copy of understood with the age filled in, the Reading), or
    (understood itself, None) when the age is already given or no date in the
    text counts. The input is never changed: understand() hands out dicts its
    cache still holds."""
    if ((understood.get("profile") or {}).get("age")) is not None:
        return understood, None
    reading = from_description(text, today)
    if reading is None:
        return understood, None
    out = copy.deepcopy(understood)
    out.setdefault("profile", {})["age"] = reading.age
    out.setdefault("confidence", {})["age"] = reading.confidence
    out.setdefault("evidence", {})["age"] = reading.evidence
    if isinstance(out.get("evidence_en"), dict):
        out["evidence_en"].pop("age", None)
    log.info("dob: age worked out from a date of birth (%s confidence)", reading.confidence)
    return out, reading
