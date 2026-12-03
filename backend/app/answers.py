"""Follow-up answers: the person's replies to up to three follow-up questions.

POST /match takes `answers`, a list of {field, text}: the field the question
asked about (null for understand()'s own question, and for the legacy
`clarification`), and what the person typed. Because the field is known, a
bare reply like "52" or "1.5 lakh" can be read as that field.

split() sorts the answers into two kinds:
- **A numeric field with exactly one number,** read in code, becomes a
  correction (app/corrections.py). The fields are age, annual_income_inr,
  land_acres and disability_percent. The correction's evidence is the answer
  text, and main.py applies it with the person's explicit corrections through
  the same corrections.apply(): one overlay, the same confirmation and refusal
  rules, and an explicit correction wins. The answer text is the person's own
  words, so a correction from it weighs exactly what those words would weigh
  in the description: "1.5 lakh" names no income basis, "we own 2 acres"
  says owned.
- **A date of birth replying to the age question,** when DOB_AGE is on
  (app/dob.py): the question is the cue, so a bare date ("11/11/1987") is
  read as an age. It enters as a correction too, with the date's span as its
  evidence, at the confidence dob.py gives it ("low" when the day/month order
  changes the age). main.py reports it as "derived", not "corrected".
- **Everything else** is appended to the description, as a clarification
  always was, and read again by understand(). That covers every other field,
  understand()'s own question, and a reply that doesn't parse: no number,
  more than one, a unit that doesn't fit the field, a monthly or daily income,
  a regional land unit, or a value outside the field's range.

What a number may carry, per field:
- **age, disability_percent:** a bare number ("52", "52 years", "80%"). A
  money or land unit makes the reply unreadable as that field, and so does a
  percentage, for age.
- **annual_income_inr:** a number, times lakh (लाख, లక్ష), crore or thousand
  when the reply says so ("1.5 lakh", "80,000"). A monthly, weekly or daily
  figure is left to understand(), which converts only what is stated. A land
  unit or a percentage makes the reply unreadable.
- **land_acres:** acres, or hectares (×2.471). Bigha, guntha, kanal and the
  like vary by region, so understand() leaves them null and so does this. A
  money unit or a percentage makes the reply unreadable.

Digits in any script are read (Devanagari ५२, Telugu ౫౨), as understand()
reads them, and so are English number words.
"""
import re

from app import corrections
from app import dob
from app import understand as u

MAX_ANSWERS = 3
NUMERIC_FIELDS = ("age", "annual_income_inr", "land_acres", "disability_percent")
HECTARE_TO_ACRES = 2.471

# Income that isn't per year: understand() converts what is stated; this code doesn't guess.
_NOT_YEARLY = re.compile(u._MONTH.pattern + r"|\bp\.\s?m\.|\b(?:day|daily|week|weekly)\b|रोज़|रोज|हफ़्त|हफ्त|రోజు|వారం",
                         re.I)
_REGIONAL_LAND = re.compile(r"bigha|biswa|guntha|gunta|kanal|marla|\bcents?\b|बीघा|बिस्वा|गुंठा|కుంట|సెంట", re.I)
# Units that belong to another field: "5 acres" is not an age or a disability.
_ACRES = re.compile(r"\bacres?\b|एकड़|ఎకరా", re.I)
_PERCENT = re.compile(r"%|\bper\s?cent\b|प्रतिशत|శాతం", re.I)


def parse(field, text):
    """The value a reply gives a numeric field, or None when it can't be read
    with confidence."""
    if field not in NUMERIC_FIELDS or not isinstance(text, str):
        return None
    numbers = u._numbers(text)
    if len(numbers) != 1:
        return None
    number = numbers[0]
    units = [name for name, (rx, _) in u._UNITS.items() if rx.search(text)]
    hectares = bool(u._HECTARE.search(text))
    land = hectares or bool(_ACRES.search(text))
    percent = bool(_PERCENT.search(text))

    if field == "annual_income_inr":
        if land or percent or len(units) > 1 or _NOT_YEARLY.search(text):
            return None
        value = number * (u._UNITS[units[0]][1] if units else 1)
    elif field == "land_acres":
        if units or percent or _REGIONAL_LAND.search(text):
            return None
        value = number * HECTARE_TO_ACRES if hectares else number
    elif field == "age":
        if units or land or percent:
            return None
        value = number
    else:                                   # disability_percent: "80", "80%"
        if units or land:
            return None
        value = number

    if abs(value - round(value)) < 1e-6:    # 1.1 lakh is 110000, not 110000.00000000001
        value = round(value)
    try:
        return corrections.validate({field: value})[field]
    except ValueError:
        return None                         # out of range, or a fraction for a whole-number field


def split(answers, dates=False):
    """(corrections, evidence, texts, derived) from a request's answers, in
    order.

    corrections: {field: value} for each numeric answer that parsed.
    evidence: {field: the answer text} for those corrections; for an age read
    from a date, the date's span in it.
    texts: every other answer's text, to append to the description.
    derived: {field: confidence} for the corrections read from a date of
    birth. Only with dates=True (main.py passes dob.enabled()); otherwise a
    date reply is just another text, as it always was."""
    found, evidence, texts, derived = {}, {}, [], {}
    for answer in answers:
        field, text = answer.get("field"), answer["text"].strip()
        value = parse(field, text)
        if value is not None:
            found[field], evidence[field] = value, text
            derived.pop(field, None)
        elif dates and field == "age" and (reading := dob.from_reply(text)):
            found[field], evidence[field], derived[field] = reading.age, reading.evidence, reading.confidence
        else:
            texts.append(text)
    return found, evidence, texts, derived
