# YojanaMitra

<!-- Live demo: add the link here once the app is deployed. -->

Welfare benefits often go unclaimed by the very people they were written for,
and a common reason is simply that those people never find out they qualify.
YojanaMitra ("scheme friend") lets a person describe their situation in plain
language, in English, Hindi or Telugu, and returns the Indian government
welfare schemes they may qualify for, drawn from 2,066 schemes on the official
myScheme portal. Each result comes with the clause from the scheme's own text
that it rests on, quoted word for word, a checklist of the documents to
gather, and a link to apply on the scheme's official myScheme page.

Every result carries one of three statuses:

- **Eligible:** every condition the system could check passed, including at
  least one about the person and not just their state. Any condition it
  couldn't check is still listed.
- **Needs checking:** nothing rules the scheme out, but something couldn't be
  confirmed from what the person said. The conditions still to confirm are
  listed.
- **Not eligible:** a specific rule in the scheme's text fails against
  something the person stated clearly.

**Status:** an NLP course project. It runs end to end locally, and it is
ready to deploy to a public URL ([Deployment](#deployment)), with limits
that protect its free-tier quota ([Limits](#limits)). The live demo link
goes at the top of this page once it is up ([Project status](#project-status)).

## The core design principle

**The language model reads and writes. Code decides.**

- **LLMs never decide eligibility.** They do two jobs: understanding (turning
  a description into typed values, each tied to the words it came from) and
  phrasing (explaining a result in the person's language). Every threshold,
  whether an age limit, an income ceiling or a landholding cap, is settled by
  explicit code that compares an extracted value with a typed constraint.
  An LLM output can touch a status in one place only: a relevance flag
  during generation, which can only move a scheme from eligible to needs
  checking.
- **A scheme is ruled out only on hard evidence.** "Not eligible" needs a
  failed condition against a value that is present, extracted with high or
  medium confidence, and unambiguous. Anything uncertain defaults to "needs
  checking": a missing detail, a fuzzy occupation match, a rule the parser
  can't read. Every safety mechanism layered on top of the matcher is
  **downgrade-only**. It can move a scheme from eligible to needs checking,
  never the other way, and none of them can produce "not eligible".

Why: telling someone they don't qualify for money they're entitled to is the
worst error this system can make, because they stop looking.

## How it works

LLM calls sit at the two ends of the pipeline: one reads the description, one
words the answer. The eligibility decision in between is retrieval plus
plain code.

```mermaid
flowchart TD
    Q["Plain-language description<br/>English · Hindi · Telugu"]
    U["1. Understand (LLM)<br/>typed profile + evidence spans<br/>+ English search query"]
    R["2. Retrieve<br/>BM25 + bge-m3 in FAISS<br/>reciprocal rank fusion → top 10"]
    M["3. Match (code only)<br/>profile vs typed constraints<br/>eligible / needs checking / not eligible"]
    G["4. Generate (LLM)<br/>reasons with verbatim citations,<br/>or a code-written fallback"]
    P["5. Post-process (code)<br/>caveats, downgrade-only checks, order"]
    A["FastAPI · POST /match"]
    F["React frontend"]
    K[("Built offline, then frozen<br/>15,825 text chunks<br/>2,062 typed constraint records")]

    Q --> U --> R --> M --> G --> P --> A --> F
    K -.-> R
    K -.-> M
```

**1. Understand.** One LLM call turns the description into a typed profile
and an English search query. It uses prompt `understand-v4.1` at temperature
0, with Gemini `gemini-3.1-flash-lite` first and Groq `openai/gpt-oss-120b` as
the fallback. The profile has fields such as occupation, state, age, gender,
income, land, caste category, disability percentage, BPL status and
construction-board registration, plus any other facts that could matter.
Every field carries a confidence and the exact span of text it came from, and
code checks the answer before anything uses it:
- each evidence span must occur in the person's text;
- a number must follow from its evidence using only conversions stated there
  (lakh, monthly × 12, hectares);
- age and gender must be the person speaking about themself.

A field that still fails after one retry is dropped, not guessed. For
English, the search query is the person's own text. For Hindi and Telugu it
is a sentence-by-sentence translation that must keep every number and
negation.

**An optional unit guard backs this up.** It is off by default and turned on
with `UNIT_GUARD=1`. The checks above let a number through even when it
skipped a unit its own evidence states. The guard then drops the field:
- a monthly income not multiplied by 12 ("8,000 a month" kept as 8,000);
- a lakh or crore amount below 1,000 ("2 lakh" kept as 2);
- hectares kept as acres ("2 hectares" kept as 2).

It never converts the number, so the field simply becomes unknown, and can
become the clarifying question. Dropping information can only move a scheme
to "needs checking", never to "eligible" or "not eligible"
(`backend/app/unit_guard.py`).

**An optional date-of-birth step fills an empty age.** It is off by default
and turned on with `DOB_AGE=1`. It runs after the unit guard and before
corrections, and only when understand() left the age empty
(`backend/app/dob.py`):
- In the description, a date counts only with a birth cue right next to
  it. At most three linking words may stand between (on, the, of, is, my,
  को, का, मेरा, న, నా, తేదీ, …), with no comma, full stop or danda. So
  "I was born on 11 November 1987" gives 39, but "born in Ranchi on
  11/11/1987" gives no age, and a cue elsewhere in the sentence doesn't
  make a date count.
- The cues: born, birth, DOB, date of birth, जन्म, जन्मतिथि, जन्म तारीख,
  जन्म दिनांक, जन्मा/जन्मी, पैदा हुआ/हुई, జనన తేదీ, జన్మ, జన్మించాను/
  జన్మించింది, పుట్టిన తేదీ, పుట్టిన రోజు, పుట్టాను.
- If the date's sentence names a relative (son, daughter, wife, husband,
  mother, father, child, and their Hindi and Telugu forms), the date is
  skipped, because it may be someone else's birthday.
- As the reply to a follow-up question about age, a bare date counts, since
  the question is the cue. Where a cue stands in the reply doesn't matter.
- A document's or an event's date is not a date of birth:
  - "birth" in a document's name is not a cue: birth certificate, birth
    cert, जन्म प्रमाण पत्र, జనన ధృవీకరణ పత్రం;
  - a date is skipped when an issue, registration, application, receipt,
    validity or expiry word stands right next to it ("issued on 3/4/2015",
    "3/4/2015 को जारी", "2015న జారీ"), even in a reply;
  - when a sentence has several dates, only the one nearest a birth cue
    counts ("born on 5 June 1987 and got my birth certificate on 2 March
    2001" gives the age from 1987).
- It reads "11 November 1987", "11 Nov 1987", "Nov 11, 1987", "11/11/1987",
  "11-11-1987", "11.11.1987", "1987-11-11", Hindi and Telugu month names, and
  Devanagari and Telugu digits.
- India writes the day first. When a numeric date reads both ways and the two
  readings give different ages, the age is "low" confidence, so the matcher
  never uses it and it can't fail a condition.
- The age is in whole years on today's date in India. A future date, an age
  under 1 or an age over 110 is rejected, and so are dates that give
  different ages.

The panel shows such an age as "Worked out from your date of birth: '…'",
quoting the date as typed, and it can be edited like any other field. An
explicit correction always wins.

**2. Retrieve.** Scheme pages are split into 15,825 chunks, and each query
runs two searches over them:
- **BM25:** keyword search.
- **Dense:** BAAI `bge-m3` embeddings (1,024 dimensions, normalised) in a
  FAISS inner-product index.

The top 50 chunks from each list are fused with reciprocal rank fusion
(k = 60). Chunk scores roll up to schemes through each scheme's best chunk,
and the top 10 schemes go forward.

**3. Match: typed constraints, decided in code.** Each scheme's eligibility
text was extracted offline into a typed constraint record, with the source
clause kept for every condition:
- numeric ranges: age, income, land, school class;
- categorical conditions: gender, caste category, state, residence, marital
  status, BPL, board registration;
- an occupation list;
- residual conditions: anything that fits no typed field, kept as text.

An LLM did the extraction once. The records (2,062 of them) are then frozen,
and no model is involved at query time. Each condition comes out pass, fail
or unknown:
- **Fail** needs a value that is present, high or medium confidence, and
  unambiguous.
- **Fuzzy comparisons** never fail. Occupation is matched by bge-m3
  similarity of at least 0.85, and can only pass or stay unknown.
- **Status:** any failed condition gives not eligible, and any decisive
  unknown gives needs checking. Otherwise the scheme is eligible, as long as
  at least one condition about the person passed.

When missing details block the top results, the matcher picks the single
field most worth asking about, and the person sees it as a follow-up
question. **There are up to three follow-ups per search, and none asks about
a field already asked.**
- **The open question first:** when the description says almost nothing,
  the first question can be understanding's own open question.
- **A reply to a number question is read in code:** for age, income, land
  or disability, a reply with exactly one number becomes that field's value
  (`backend/app/answers.py`).
  - **What it reads:** "52", "52 years", "1.5 lakh", "80,000", "2 acres",
    "1 hectare", Devanagari or Telugu digits, लाख and లక్ష.
  - **What happens next:** the value goes through the same overlay as a
    correction, with the reply as its evidence. It weighs exactly what those
    words would weigh in the description.
- **Every other reply** is added to the description and read again, as a
  single clarifying answer always was. That includes a number reply that
  doesn't parse (two numbers, a monthly figure, a regional land unit).
- **When a reply doesn't settle its field,** that field isn't asked again.
  The matcher picks again with the fields already asked left out, so the
  next field that still blocks is asked. The same 0.5 minimum applies, so
  if nothing else reaches it, there is no question.
- **Whose income:** the income question shows two choices above the answer
  box, labelled in the page's language: "Whole family's yearly income" and
  "Only my own yearly income". A choice puts its words, in the search's
  language, in front of the amount, where the person sees them before
  sending: "family income 1.5 lakh", "मेरी आय
  80,000", "కుటుంబ ఆదాయం 1.5 లక్ష". The matcher reads the basis from those
  words:
  - a family income over a family cap rules the scheme out, and under it
    passes;
  - one's own income over a family cap rules it out too; under it, the
    scheme stays to check;
  - a bare "1.5 lakh" names no basis, so the scheme stays to check.

  The words are the forms the matcher reads. It doesn't read "my own
  income", "मेरी अपनी आय" or "నా సొంత ఆదాయం", so the box gets "my income",
  "मेरी आय" and "నా ఆదాయం".
- **A reply that repeats the amount** understanding already read adds its
  words to that evidence, as if both had been typed in the description. So
  "family income 1.5 lakh" settles an income that was read without a basis.
- **The page:** it shows "Question 2 of 3", and "Skip" stops the questions
  for the rest of the search.

**4. Generate: cite or abstain.** A second LLM call explains the top 5
results that aren't ruled out, in the person's language. Every citation's
quote must be an exact substring of that scheme's text. Code then checks
three more things:
- the wording agrees with the matcher's status, so a needs-checking scheme
  is never described as one the person qualifies for;
- every number, state and relative mentioned comes from the person's facts
  or the scheme's own text;
- the reason is 1–2 sentences in the person's language.

If a scheme's answer fails after one retry, the model's text is not used.
The scheme gets a reason built in code from its passed conditions, with its
first eligibility clause as the citation. Not-eligible reasons are always
written in code from the failed condition, for example "This scheme's age
limit is 40-79; you said 38".

**5. Post-process.** Code between the pipeline and the API does three things:
- **Conditions to check:** it lists each scheme's unchecked requirements.
  The UI flags any entry that isn't a word-for-word quote of the scheme's
  eligibility text.
- **Stricter-bound downgrade:** a scheme's own text can state a stricter age,
  income, land or disability bound than its typed check covered. If the
  person's answer doesn't settle that bound, the scheme drops from eligible
  to needs checking. For example, a disability pension requires more than
  80% while the typed check used the 40% benchmark.
- **Order:** eligible, then needs checking, then not eligible.

**An optional fact pairing makes the "bears on what you told us" check the
same in every language.** It is off by default and turned on with
`FACT_PAIRING=1` (`backend/app/fact_pairing.py`).
- **The problem it fixes:** step 4's model can pair one of the person's facts
  with an unchecked condition, and an eligible scheme with such a pair
  becomes needs checking. That only happened when the model's answer passed
  validation. One cached search, made in three languages, gave rythu-bima as
  needs checking in Hindi (the model paired "land acres: 2" with "The
  applicant must own some piece of agricultural land under his/her name.")
  and eligible in English and Telugu, whose answers had failed validation.
- **What it does:** for every eligible scheme, whether the model explained it
  or not, it reads the unchecked conditions ("Conditions to check" first).
  If one clearly concerns a field the person gave, the scheme becomes needs
  checking. The fields and the words that count:
  - land: land, acre, hectare, agricultural land, pattadar;
  - income: income, salary, earning;
  - disability: disability, PwD, %;
  - caste category: SC, ST, OBC (in capitals), caste.

  Never age: in the cached searches every age condition it would have paired
  was about someone else ("The age of the deceased breadwinner must have
  been more than 18 years…").
- **What it skips:** a field a passed check already covers, as step 4's
  validator does, and a scheme the stricter-bound downgrade will move anyway,
  which keeps that downgrade's own reason and row.
- **What the person sees:** the code-written needs-checking reason, and the
  same "How we checked this" row the model's pair gives (`other_condition`,
  the condition and the person's value). So a scheme reads the same whichever
  route downgraded it. A scheme the model already paired is left as it is,
  so it never gets a second row.
- **Downgrade-only:** eligible to needs checking, nothing else.

**6. The person corrects what was understood.** The results page shows
"What we understood about you": each field, with the person's own words it
came from ("From your words: '…'"). The person can edit any field, add one
that was missed, or remove one ("not given"). Edits collect on the page, and
one "Update results" button re-runs the search with all of them
(`backend/app/corrections.py`):
- **A corrected value enters at high confidence.** It never carries more
  weight than the same number typed in the description. A corrected income
  has no "family" or "my own" basis, and corrected land isn't "owned", so
  neither can rule a scheme out on an income cap or a land limit.
- **Confirming the extracted value keeps its original words.** "Our family
  income is 1.5 lakh" keeps its family basis; only its confidence rises.
- **Removing a field makes results only less decisive.** The one removal that
  could do the opposite is refused: the level of study while a school class
  is still given, because the matcher reads the level from the class.
- **A changed or removed state or occupation reaches retrieval too,** as a
  short English line such as "State: Telangana. Occupation: farmer.".
- **The cached understanding is never changed.** Corrections live in the
  page's memory only, and are re-sent with every request.

**API and frontend.** FastAPI's `POST /match` takes:
- `query`: the description;
- `language`;
- `answers`: optional, the replies to follow-up questions so far, at most 3.
  Each is `{field, text}`: the field the question asked about (`null` for
  the open question) and what the person typed;
- `clarification`: optional, the older single reply. It still works, and
  counts as one answer with no field;
- `corrections`: optional, `{field: value}`. A value sets a field, and `null`
  removes it. Only the 15 editable fields are accepted, each with its type
  and range; anything else gives a 422.

It returns up to 10 schemes, each with:
- status and reason;
- conditions to check;
- the cited clause (`matched_clause`). It is shown without the spaces and
  punctuation before its first word: the ": " the PDF parser left where it
  split at an inline "Eligibility:" label, or a stray quote mark or dash.
  Brackets stay, as in "(a) …". The clause a code-written reason quotes is
  cleaned the same way. Display only: what is left is still word for word
  the scheme's text;
- the documents list;
- the apply link;
- `checks`: each condition the matcher checked, as `{field, outcome,
  your_value, rule_text, rule_verbatim, decisive}`.
  - **Order:** fails first, then passes, then the ones it couldn't check.
  - **`outcome`** is `"pass"`, `"fail"` or `"unknown"`.
  - **`your_value`** is what the person said, as the matcher read it, or
    `null`.
  - **`rule_text`** is the scheme's own sentence for that rule, from its
    constraint record, or `null` when the record has none (mostly the state
    check, which comes from the scheme's level and state).
    `rule_verbatim` is false when that text isn't word for word in the
    scheme's eligibility text.
  - **`decisive`** is false for a condition that can't decide the status on
    its own.
  - **Why it needs checking:** a `needs_checking` scheme always has a
    decisive check that didn't pass, and a `not_eligible` one a fail. When
    none of its conditions says why it needs checking, one more row comes
    last, with `outcome` `"unknown"` and `decisive` true. Its `field` names
    the reason:
    - `no_checkable_rules`: the scheme has no constraint record, or its
      extraction failed, so nothing was checked;
    - `nothing_about_you`: only the state passed;
    - `registration_gate`: board registration is the only check about the
      person, and the scheme has conditions of its own. `rule_text` quotes
      one of them;
    - `other_condition`: something the person said bears on a condition
      that isn't checked. The matcher's residual-touch rule found it (the
      closest pair), `explain()` paired them, or, with `FACT_PAIRING=1`,
      fact pairing did. `your_value` is what they said (their words, or a
      field as in `"land acres: 2"`) and `rule_text` the condition;
    - `stricter_limit`: the scheme's text states a stricter limit than the
      one checked, and the person's answer doesn't meet it. `your_value` is
      their answer (e.g. `"age: 60"`) and `rule_text` that clause.

    `rule_verbatim` comes from the same word-for-word test as every other
    check.
  - **Display only:** checks are built after the status is set, and nothing
    reads them.

  The card shows them under "How we checked this". Each row has an icon and
  a word ("Passed", "Doesn't match" or "Couldn't check"), the field in plain
  words, "You said: …", and the rule quoted. A rule that isn't word for word
  gets the usual "verify on the official page" note, and a check that can't
  decide the result alone is shown smaller and says so. A row about the
  scheme rather than the person (`no_checkable_rules`, `nothing_about_you`,
  `registration_gate`) has no "You said" line.

It also returns `profile_confidence`, one entry per understood field:
- `field`, `value` and `confidence`;
- `evidence`: the person's own words, or `null` for a corrected field and for
  words taken from the English translation of non-English input;
- `source`: `"extracted"`, `"corrected"`, or `"derived"` (an age worked
  out from a date of birth, with that date as its evidence; only with
  `DOB_AGE=1`).

A removed field is listed with a `null` value. With no corrections, the
response is what it was before corrections existed, plus those two keys.

**Identical requests share one run.** When a `/match` request arrives while
an identical one is still running (the same description, language, answers,
corrections and flags), it waits for the first to end, then answers from the
caches the first wrote, with no LLM call of its own. This is what "Try again"
after the frontend's timeout used to double. A waiter gives up after
`SINGLE_FLIGHT_WAIT_S` (120 s by default, the same as the frontend's
`VITE_REQUEST_TIMEOUT_MS`) and runs on its own, and the first ending with an
error releases it too.
Requests that differ in any of those never wait for each other.

It also returns the follow-up question, when one is needed, and
`clarifying_field`: the field it asks about, or `null` for the open
question. The page sends that field back with the reply. The documents list is split from the scheme
page's documents text in code. A number that belongs to a document's name,
such as "class 12", "Form 14" or "Annexure 1", stays with it. When the person
names a scheme the corpus doesn't contain, it adds a notice saying so instead
of quietly substituting another, in the search's language (English for
Tamil and Bengali, as for the code-written reasons). The React frontend shows each result as a
card with "Conditions to check", "See the exact eligibility rule", "Documents
you may need" and "View & apply on myScheme (official site)". Nothing is
stored in the browser.

## Languages

The page offers English, हिंदी and తెలుగు. Picking one switches the whole
page at once: labels, buttons, headings, status words, error screens, the
"What we understood about you" panel, the "How we checked this" rows, the
follow-up question's controls, the page title and `<html lang>`.
- **One table per language,** in `frontend/src/lib/i18n.ts`. A key missing
  from Hindi or Telugu, or a field with no label, is a TypeScript error, so
  nothing can show up blank or quietly fall back to English.
- **Field labels** are keyed by the field list in `profile-fields.ts`, the
  one the editor uses. The income choices' labels come from
  `income-basis.json`, the file that holds the words they send.

**Results stay in the language they were searched in.** The reasons, the
follow-up question and the person's quoted words all come from that search.
When the page's language differs from the results', one line says "Search
again to get results in …". Its button sends the same description, answers
and corrections again in the new language, and the old results stay until
the new ones arrive. Follow-up replies keep the original search's language,
because the matcher reads the words they carry in that language (for
example the income words).

**What is never translated, and why:**
- **Scheme names.** The corpus is English, and the name is what a person
  looks up on myScheme or asks for at an office.
- **The scheme's own text:** the cited clause, each check's rule, the
  conditions to check and the documents. They are quotes, and a translation
  would no longer be the scheme's words, which is what "word for word"
  promises.
- **The person's own words,** quoted as they typed them.
- **What comes from elsewhere:** an error detail the server sends (after a
  translated lead-in), state names in the editor, and the page's meta
  description.

Each of these carries its own `lang`: `en` for scheme names and the scheme's
text, the search's language for the person's words and for the API's
reasons, so screen readers read each in the right voice.

**The translations are unreviewed.** The Hindi and Telugu strings are
written the way someone at a village office or Meeseva centre would say
them, with "scheme" as योजना and పథకం. Every one, with the API's notice, is
listed in [docs/TRANSLATIONS_REVIEW.md](docs/TRANSLATIONS_REVIEW.md) with
its English, and none has yet been checked by a native speaker. The strings
with the least certain wording are listed separately there. A test fails if
that file and the code drift apart.

**Fonts.** Plus Jakarta Sans has no Devanagari or Telugu letters, so Noto
Sans Devanagari and Noto Sans Telugu follow it in the font stack, from
Google Fonts with `display=swap`. Google splits each font by script, so an
English page downloads neither. A Hindi page adds about 117 KiB, and a
Telugu page about 121 KiB: one variable font file covers all four weights.

**Numbers** are grouped the Indian way (₹1,50,000), with Latin digits in all
three languages. Dates use the language's month names, also with Latin
digits. This is display only: the numbers the API sends are not changed.

## Voice

**Speaking instead of typing.** The description box and the follow-up
answer box each have a microphone button. The browser turns speech into
text, and the page only puts that text into the box.
- **Language:** the search's language (en-IN, hi-IN, te-IN). A follow-up
  answer uses the original search's language, like the rest of the
  follow-up, even after the page's language is switched.
- **Interim and final words:** words that aren't final yet show on their
  own dashed, italic line under the box. Final words are added to the box,
  after anything already typed.
- **Pauses:** a browser stops listening by itself at a pause. Until the
  person presses Stop, the page starts it again, and words already captured
  are not added twice.
- **When it stops,** releasing the microphone: after 6 seconds with nothing
  heard, after 2 minutes in all, on Stop, when the form is sent, on a new
  search, when the tab is hidden, and when the box goes away. Each case is
  tested.

**Nothing is sent by itself.** The words stay in the box for the person to
read, fix and send. Every search spends LLM quota, and a transcript can be
wrong: a misheard number or place would be matched as if it were true.

**Numbers said in words.** A follow-up question can ask for a number: age,
income, land or disability percentage. If the answer came by voice and has
no digit ("बावन", "fifty two"), it stays as it is, and one line asks for
the number in digits. The backend reads a reply's number from its digits
(Latin, Devanagari or Telugu), and the frontend converts nothing. A date
of birth said aloud is fine: the backend reads dates.

**Listen** on each result card reads the card with the browser's
speechSynthesis.
- **What is read, in order:** the status and the reason, in the results'
  language. Then the scheme's name and its documents, with an English voice
  (en-IN first, else any English voice), because those are the corpus's
  English text. Each part carries its own `lang`.
- **Which voice:** of equally good voices, one on the device comes before
  an online one. Online voices, such as Chrome's "Google …" voices, send the
  text to the browser's maker to be spoken.
- **When it shows:** only once the device's voices have loaded, and only if
  one of them speaks the results' language. Hindi is never read with an
  English voice.
- **One card at a time.** Reading stops on any new request (a search, an
  answer, a correction, Search again), on a language switch, on Start over
  and when the results go away.
- **Mic and Listen exclude each other.** Starting the microphone stops the
  reading, and Listen stops the microphone, so the microphone never picks up
  the speakers.

**Browsers.**
- **Voice input** needs the Web Speech API's SpeechRecognition. Chrome,
  Edge and Safari have it; Firefox doesn't, so it shows no microphone
  button.
- **API without a service:** some browsers have the API but no speech
  service behind it (Brave, for example). They show the network or
  permission message.
- **Languages:** whether Hindi and Telugu work depends on the browser's
  speech service. If it can't take the language, the page says so.
- **Listen** works in all of them, but the voices are the device's own.
  Hindi voices are common and Telugu ones are less so, so Telugu results may
  have no Listen button.

**The microphone needs HTTPS, or localhost.** Browsers allow the microphone
only on a secure page. `http://localhost:8080` works for development.
Opening the dev server from a phone through the laptop's address
(`http://192.168.…`) does not: it shows the "microphone is blocked" message.
A deployed site must be served over HTTPS.

**Privacy.** The line under the microphone says who turns speech into text:
the browser's maker (Google in Chrome, Apple in Safari; Edge uses
Microsoft's service).
- **The audio** goes from the browser to that service, under its maker's
  terms, not to YojanaMitra.
- **The page** records nothing and keeps no transcript: the text only goes
  into the box.
- **Once sent,** the text is the person's description, handled exactly
  like typed text.

**Accessibility.**
- **The microphone button:**
  - its label switches between "Start voice input" and "Stop voice input",
    and it is `aria-pressed` while recording;
  - a polite live region announces "Listening… speak now", then "Stopped
    listening";
  - recording shows a stop icon and that text, never colour alone.
- **Both buttons** are native, so keyboard-operable, with 44 px targets.
  Listen switches between Listen and Stop, with `aria-pressed`.
- **The new strings** are in all three languages, in
  [docs/TRANSLATIONS_REVIEW.md](docs/TRANSLATIONS_REVIEW.md), unreviewed.

**Tested with fakes only.** The tests replace SpeechRecognition and
speechSynthesis with scripted fakes in jsdom. Real recognition quality,
especially in Hindi and Telugu, and each browser's quirks have not been
tried on real devices.

## Results

The classifier has final results. The matching pipeline has test-set results
from its single scored run; its dev-set numbers are directional only.

### Scheme category classifier

A bge-m3 + logistic-regression classifier reaches **macro-F1 0.742 ± 0.026**
over 15 classes, under stratified 5-fold cross-validation on 2,066 schemes.
It predicts a scheme's myScheme category from its name, description and
benefits text. It was built as the course's supervised-learning component
and stands alone: the matching pipeline doesn't use it. Full report:
[docs/CLASSIFIER.md](docs/CLASSIFIER.md).

Mean ± standard deviation over the five folds:

| Model | Macro-F1 | Weighted-F1 | Accuracy |
|---|---|---|---|
| Majority class | 0.024 ± 0.000 | 0.075 ± 0.001 | 0.213 ± 0.001 |
| Best TF-IDF model: LinearSVC, balanced class weights | 0.688 ± 0.021 | 0.813 ± 0.014 | 0.817 ± 0.013 |
| **bge-m3 embeddings + LogisticRegression, balanced class weights** | **0.742 ± 0.026** | **0.831 ± 0.014** | **0.830 ± 0.012** |

- **Why cross-validation, not a single split.** Four classes have fewer than
  25 schemes, and the smallest (Public Safety, Law & Justice) has 7. A single
  80/20 split would test those classes on one to four schemes each, so their
  scores would rest on a coin flip. With 5 folds every scheme is tested
  exactly once, and the spread across folds shows how stable each score is.
- **Tuning can't see the test fold.** The one tuned hyperparameter (C) is
  chosen by an inner CV within each training fold (nested CV).
- **Near-duplicates don't inflate it.** 85 schemes fall into 34
  near-duplicate groups, mostly the same scheme offered in several states or
  under several names. Group-aware CV keeps each group inside one fold and
  gives 0.742 ± 0.023.

### Label ceiling

**The classifier's ceiling is set by its labels, not by the model.** Its
training labels are silver labels from an LLM. On 100 schemes hand-labelled
blind ([Methodology](#methodology)), the labels and the classifier compare
like this:

| On the 100 hand-labelled schemes | Raw | Reweighted to the corpus |
|---|---:|---:|
| Silver label vs hand label | 0.89 | 0.889 |
| Classifier vs hand label | 0.82 | 0.840 |
| Classifier vs silver label | 0.87 | 0.903 |

- **The classifier learned the labeller's mistakes.** On 8 schemes both the
  classifier and the silver label were wrong, and in all 8 the classifier
  made the same mistake as the silver label.
- **So 0.742 measures agreement with the labelling model.** It can't be read
  as accuracy on the true myScheme taxonomy.
- **The 0.89 is not an independent figure.** It is a re-score after a prompt
  fix designed from these same 100 schemes. Before the fix it was 0.83 (0.821
  reweighted).
- **The uncertainty is wide.** With n = 100, each figure is uncertain by
  about ±7 points.

### Test-set evaluation

The test split has 82 gold rows: 43 positive, 23 exclusion, 12 clarify and 4
no-match. The 2 `skip_scoring` rows are not among them. It was scored once,
on 2026-10-29, against the frozen system at commit `6b1ac224`.
- **Full results:** tables, per-language breakdowns and the run's provenance
  are in [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).
- **The † mark:** figures marked † were computed from the per-row records,
  not read from a result file's metrics block.
- **Row–scheme pairs:** some rows list more than one scheme, so the
  end-to-end figures count pairs: 52 over the 43 positive rows, and 24 over
  the 23 exclusion rows.

**The safety results held on unseen data.**
- **No false exclusions.** 0 of 52 expected schemes were ruled out, and 0 of
  24 excluded schemes were marked eligible.
- **No hallucinated eligibility.** 0 of the 820 returned reasons claimed an
  eligibility the final status didn't give. Validation caught and retried 1
  such claim before it reached the output.
- **Citations.** 668 of 677 first-attempt citations were exact quotes
  (0.9867), and all 1,153 final citations were valid.

**End to end, 0.3654 of expected schemes (19 of 52) were in the top 10 and
not ruled out.** That figure is bounded by retrieval, not by matching:
- 33 of 52 expected schemes never reached the top 10;
- the matcher made no incorrect calls: it ruled out none of the expected
  schemes and marked none of the excluded ones eligible.

Also measured:
- **Correctly ruled out:** 0.1667 of excluded schemes (4 of 24). The other 20
  stayed at needs checking, because without hard evidence a scheme isn't
  ruled out.
- **Fallback:** 10 of 317 explained schemes (0.0315) got the code-written
  reason, because the LLM gave no valid answer after the retry.
- **No-match rows:** none of the 4 had a reason naming the invented scheme.

**Retrieval on the rewritten query** (43 positive rows):

| Mode | Recall@5 | Recall@10 | MRR@10 |
|---|---:|---:|---:|
| BM25 (keyword baseline) | 0.2326 | 0.4186 | 0.2172 |
| Dense (bge-m3) | **0.3953** | **0.4651** | **0.3491** |
| Hybrid (RRF), deployed | 0.3488 | 0.3953 | 0.2667 |

**One table is enough.** For all 72 English rows the rewritten query is
identical to the description †, so raw and rewritten queries differ only on 9
Hindi and Telugu rows. The table shows the rewritten queries, which the
pipeline uses. The raw-query figures are in TEST_RESULTS.md.

**Dense outperformed hybrid on every positive metric, for raw and rewritten
queries alike. Hybrid is the deployed mode.**
- **Why hybrid:** it was chosen before the test run, on principle, because
  dev, with 10 positive rows, could not separate the two (see the dev table
  below).
- **What test shows:** at 43 positive rows, the measurement favours dense.
- **Hybrid's one advantage** was on exclusion rows: an excluded scheme
  reached its top 10 on 9 of 23 rows, against dense's 10 †.
- **The deployed mode is unchanged.** Changing it now and re-scoring would
  turn the test split into a second dev set.

### Development-set results (directional only)

**These numbers steered development, so they are not an estimate of
performance.** The dev split has 20 rows, 10 of them positive, so each
positive dev row is worth 0.10 of recall.

**Retrieval on the raw description**, from
[`dev_20260922-130736.json`](data/eval/dev_20260922-130736.json):

| Mode | Recall@5 | Recall@10 | MRR@10 |
|---|---:|---:|---:|
| BM25 (keyword baseline) | 0.10 | 0.30 | 0.059 |
| Dense (bge-m3) | 0.40 | 0.60 | 0.267 |
| Hybrid (RRF) | 0.40 | 0.50 | 0.216 |

**The frozen pipeline**, from
[`e2e_dev_20260922-191512.json`](data/eval/e2e_dev_20260922-191512.json),
uses the `understand-v4.1` rewrite with hybrid search:
- **Retrieval:** the expected scheme was in the top 10 on 6 of 10 positive
  rows (recall@10 0.60). MRR wasn't computed for this configuration.
- **Positive rows:** the expected scheme was marked not eligible on 0 of 10,
  eligible on 2 and needs checking on 8.
- **Exclusion rows:** the excluded scheme was shown as eligible on 0 of 6,
  correctly ruled out on 2, and left at needs checking on 4. That is the
  trade-off the design accepts: without evidence hard enough to rule a
  scheme out, it stays at needs checking.
- **Profile extraction:**
  - state 11 of 11, age 5 of 6, occupation 9 of 12 (approximate match);
  - false fills: occupation on 1 of 8 rows that gave none, income on 1 of 20.

**Generation**, from
[`generate_dev_20260922-202840.json`](data/eval/generate_dev_20260922-202840.json):
- 0 explanations claimed an eligibility the matcher didn't give, out of 84
  explained schemes.
- 187 of 188 first-attempt citations were exact quotes, and all 243 final
  citations were.
- 1 scheme fell back to the code-written reason.

This run predates the post-processing layer, so it doesn't describe exactly
what `/match` returns today.

## Methodology

**The evaluation was fixed before any system output was scored, and built so
it can't quietly flatter the system.**

- **The gold set is frozen.** It has 104 rows: 92 English, 6 Hindi and 6
  Telugu, typed as positive (54), exclusion (30), clarify (15) and no-match
  (5).
  - **Verification:** the 63 expected row–scheme pairs were checked against
    a verbatim clause of each scheme's eligibility text, and every
    exclusion's excluding clause was confirmed in the excluded scheme's text.
    The checks were AI-assisted, and disagreements were adjudicated by hand.
  - **Invented names:** the no-match rows name invented schemes, confirmed
    absent from the corpus.
  - **Corrections:** the set was frozen on 2026-09-21. Every correction is in
    a dated table, and all of them were made before any output was scored.
    See [data/gold/README.md](data/gold/README.md).
- **The test set is scored once.** Dev has 20 rows and test 82, stratified
  by type with a fixed seed.
  - A seeded swap puts one Telugu positive row in dev. That rule was settled
    before any evaluation read the split.
  - The evaluation scripts refuse the test split without `--final`.
  - Components were frozen and tagged after their final dev runs. Every later
    change is logged in
    [docs/CHANGES_SINCE_FREEZE.md](docs/CHANGES_SINCE_FREEZE.md), with its
    evidence and whether it can change a status.
- **Silver labels were verified blind, in two rounds.** The labelling script
  writes a sheet for the human with each scheme's name, level, state,
  description and benefits, and an empty category column. The model's
  predictions go to a separate file that isn't opened until the hand labels
  are complete.
  - **Round 1:** 30 schemes. Agreement with the hand labels is 0.80 for the
    classifier and 0.90 for the current silver labels.
  - **Round 2:** 100 new schemes, drawn only from the
    `gemini-3.1-flash-lite` labels. They were stratified by predicted
    category with a floor per class, then reweighted to the corpus.
- **Round 2 found a self-contradictory labelling prompt, and it was fixed.**
  - **The contradiction:** the spec said to classify by the benefit first,
    then made an exception preferring Social Welfare for marginalised groups,
    while a later rule sent scholarships to Education. Nothing said which
    rule wins.
  - **The evidence:** 11 of the 17 round-2 disagreements were schemes the
    model had put in Social Welfare, 9 of them group-identity overrides of an
    education, business or agricultural benefit. No disagreement ran the
    other way.
  - **The fix:** the prompt now states the precedence: group identity selects
    Social Welfare only when the benefit itself is social protection. All 634
    schemes labelled Social Welfare were relabelled, and 246 labels changed.
  - **The redistribution:** Social Welfare went from 634 schemes to 388.
    Education gained 75, Business 56, Health 28, Agriculture 26, Skills 22,
    and the other classes 39 between them.
- **Zero hallucinated eligibility is enforced by a validator, not hoped
  for.** Code checks every generated reason against the matcher's status and
  rejects unhedged eligibility claims ("you are eligible") on a scheme the
  matcher didn't mark eligible. A failing answer is retried once, then
  replaced with a code-written reason. On dev the final count was 0, and the
  validator never had to fire. The claim check matches known phrasings, so it
  is a guard on wording, not a proof.
- **Two gold rows are excluded because the source data contradicts itself.**
  Both stay in the file, marked `skip_scoring`, and scoring reports how many
  rows it skipped.
  - **gold_069 (`pmmvy`):** the eligibility text covers the first live birth
    only, while the description and benefits pay ₹6,000 for a second child
    who is a girl.
  - **gold_032 (`pmsscsn`):** the name says Scheduled Caste, but the
    eligibility text says Scheduled Tribe of Nagaland. The raw page has the
    same inconsistency.

## Honest limitations

**Know these before trusting a result.** As in
[Test-set evaluation](#test-set-evaluation), † marks a figure computed from
the per-row records rather than read from a metrics block.

- **The corpus is stale.** The scheme data is from the myScheme portal as of
  28 March 2024. Schemes may have changed, closed or been added since, so
  always confirm on the official page.
- **The silver labels are roughly 82–89% accurate.**
  - **Before the prompt fix**, blind agreement with hand labels was 83%
    (82% reweighted).
  - **The 89% after it** is a re-score of the same 100 schemes whose
    disagreements drove the fix, so it isn't independent.
  - **Not hand-checked:** none of the 327 Groq-labelled or 77
    gemini-3.6-flash-labelled schemes was in round 2.
- **Rare classes are effectively unlearnable at this corpus size.** Public
  Safety, Law & Justice has 7 of 2,066 schemes, so each test fold holds one or
  two of them, and it scores F1 0.18. Its schemes read like Social Welfare,
  which has 388. Only more schemes would fix it.
- **Expected-scheme lists aren't exhaustive.** A gold row names the schemes a
  description should surface, not every scheme that could fit. For example,
  gold_090's notes say three more schemes would also fit once age is known.
  A returned scheme that isn't on the list isn't necessarily wrong, so any
  precision computed against the lists is a lower bound. The evaluation
  reports recall, not precision.
- **Excluded schemes often reach the top 10, but none is shown as
  eligible.**
  - **Retrieval stage:** on the 23 exclusion rows, the false-inclusion rate
    (an excluded scheme in the top 10) is 0.3913 with hybrid and 0.4348 with
    dense. Retrieval isn't meant to exclude anyone; the matcher decides
    afterwards.
  - **Matching stage:** each excluded scheme was also matched directly, and
    none of the 24 was marked eligible.
  - **What the person sees:** of hybrid's 9 inclusions †, the matcher ruled
    out 3 and left 6 at needs checking, so those 6 reach the person as
    schemes to check.
  - **How they got in:** in 3 of the 9, the scheme was pulled in by its own
    exclusions clause, the text that rules the person out.
- **Telugu is barely measured, and what was measured is weak.**
  - **Tiny n:** the test split has 4 Telugu positive rows and no Telugu
    exclusion rows, so one row moves a Telugu rate by 0.25. These figures
    say "it failed on most of the few rows tested"; they don't measure
    Telugu performance. Hindi, with 3 positive rows, is in the same position.
  - **Retrieval:** the best recall@10 in any mode was 0.25, with the
    rewritten query; only gold_043's scheme was found. On the raw Telugu
    description, every mode scored 0. Translation isn't the whole problem:
    two Telugu rows were rewritten into clean English, and retrieval still
    missed.
  - **Extraction:** all three Telugu extraction misses are one row, gold_071.
    Understand returned an invalid result there, and the profile came back
    empty.
  - **Dev:** the only Telugu dev row (gold_065) also misses retrieval with
    the frozen pipeline, and loses the stated age.
- **Extraction did not improve on test, even though the overall figure
  rose.**
  - **The headline figures:** field accuracy was 0.904 on test against 0.879
    on dev. That is not a gain.
  - **Why it isn't a gain:** dev had no gold income or caste values, and on
    test those two fields were 39 of 39.
  - **Like for like:** on the five fields both splits scored, test is
    0.8768 † and dev 0.8788.
- **The LLM is on the critical path.** Understanding needs an LLM, and the
  providers are free tier: about 20 Gemini requests and 200,000 Groq tokens
  per key per day.
  - **When no provider answers**, the API still responds, but degraded.
    Retrieval runs on the raw text, which isn't translated for Hindi and
    Telugu. No profile is extracted, so every result comes back as needs
    checking, with a code-written template reason and no clarifying
    question.
  - **One fatal provider error** disables that provider until restart.
  - **Rate-limit waits** can outlast the frontend's 120 s timeout
    (`VITE_REQUEST_TIMEOUT_MS`).
- **Constraint extraction has known gaps.**
  - **Missing records:** 17 schemes have extraction-failed stand-ins and 4
    have no record. Those are always needs checking.
  - **Multi-branch error mode:** when a scheme lists several eligible groups,
    extraction can apply one group's condition to all of them. 396 records
    carry the flag for this.
- **Input styles are untested.** Every English gold description uses a
  first-person word, so terse input like "farmer, AP, 2 acres" hasn't been
  evaluated. An age stated without a first-person word can be dropped.
- **Fact pairing (`FACT_PAIRING`) reads words, not meaning.** A condition
  pairs when it contains one of its field's words, so it can pair one the
  person's value already meets, and it misses one in other words
  ("landholding" is not "land"). Either way it only moves a scheme to needs
  checking. It reads the scheme's conditions, which are English, so it
  behaves the same for every search language. It has no evaluation beyond
  the seven cached results it changes.
- **The date-of-birth step (`DOB_AGE`) reads only what it lists.** No cached
  query has a date of birth with a cue, so it has no measurement on real
  input.
  - **Cues:** only the listed birth words count. For example, पैदाइश and
    జననం (both "birth") are not cues.
  - **Placement:** in a description, a cue must be next to its date. "born
    in Ranchi on 11/11/1987" gives no age, because a word between a cue and
    a date is usually what the date belongs to ("DOB card 3/4/2015"). The
    follow-up question about age can still get the date.
  - **Replies:** in a reply to the age question, a date counts wherever the
    cue is, unless a relative or an event word rules it out. "My Aadhaar
    copy is 3/4/2015" as that reply gives 11.
  - **The safe direction:** a missed date leaves the age unknown. A date of
    birth written right next to an event word is skipped too, for example
    "DOB (as registered): 11/11/1987".

## Running it locally

**Once the data and keys are in place, it's two commands.**

Setup:
- **Python 3.13:** `pip install -r backend/requirements.txt`.
- **Node.js and npm:** run `npm install` in `frontend/`. The Node version is
  pinned in `frontend/.nvmrc`.
- **Repo-root `.env`:** copy `.env.example` and fill in the Gemini and/or
  Groq API keys. `UNIT_GUARD=1` there, or in the environment, turns on the
  unit guard, `DOB_AGE=1` the date-of-birth step, and `FACT_PAIRING=1` the
  fact pairing (see [How it works](#how-it-works)). All three are off by
  default.
- **`frontend/.env`:** must contain `VITE_API_BASE_URL=http://localhost:8000`.
  It is gitignored, so a fresh checkout has to create it. Vite reads it at
  start-up.
- **Data:** `data/interim`, `data/index` and `data/cache` are gitignored.
  `python scripts/restore_data_backup.py` restores them from a private
  Hugging Face dataset repo, which needs access. It also rebuilds
  `data/processed/chunks.jsonl`, which the API checks against the index
  before it starts.

Then, from the repo root, run each command in its own terminal:

```bash
cd backend && uvicorn app.main:app --port 8000
cd frontend && npm run dev
```

Open **http://localhost:8080**.

- **Port 8080 and `strictPort`:** the API accepts browser requests only from
  `ALLOWED_ORIGINS`, which defaults to exactly `http://localhost:8080`. The
  dev server runs with `strictPort`, so a busy port fails at start-up instead
  of drifting to 8081, where every request would be rejected. Use
  `localhost`, not `127.0.0.1`.
- **The first query is slow:** 18–25 s of one-time warm-up after start-up.
  After that, a new description takes about 15–20 s (three LLM calls) and a
  cached one about 2 s.
- **Health check:** `curl http://localhost:8000/health` answers
  `{"status": "ok"}` once the server is up. With `HEALTH_TOKEN` set in
  `.env`, a request carrying it also gets each LLM provider's key state and
  the flags:
  `curl -H "X-Health-Token: <your token>" http://localhost:8000/health`.
- **Which flags are on:** two places show it, with names and on/off only.
  Neither shows other variables' values or keys.
  - At start-up, the server logs one line with every feature flag, before
    the warm-up:

    ```
    INFO:     flags: UNIT_GUARD=off DOB_AGE=on FACT_PAIRING=off
    ```

  - `/health`, with the health token, reports them as true or false:

    ```bash
    curl -s -H "X-Health-Token: <your token>" http://localhost:8000/health | python -m json.tool
    # "flags": {"UNIT_GUARD": false, "DOB_AGE": true, "FACT_PAIRING": false}, ...
    ```

  A flag is on only when its value is exactly `1`. Both places read the
  server's own environment, as `/match` does on every request. A change to
  `.env` takes effect after a restart.

The classifier runs separately with `python scripts/classifier/run_all.py`,
which takes about 5 minutes on an 8-core laptop.

**With Docker instead:** build the data archive once
(`python scripts/make_data_archive.py --out-dir ~/yojanamitra-archives`),
copy it and its `.sha256` file into `deploy/archive/`, copy
`deploy/backend.env.example` to `deploy/backend.env` and fill it in, then
`docker compose --profile local up`. That runs the API in its container
(as on the server) and the frontend's dev server on http://localhost:8080.

## Deployment

The step-by-step guide is [DEPLOY.md](DEPLOY.md). In short:

- **API:** one Oracle Cloud Always Free VM (ARM64, 2 OCPU, 12 GB, Ubuntu)
  runs `docker compose`: the backend container (bge-m3 inside the image,
  one uvicorn worker, bound to the VM itself) behind Caddy, which gets the
  HTTPS certificate for `<your IP with dashes>.sslip.io` by itself and is
  the only thing listening publicly, on 80 and 443.
- **Data:** `scripts/make_data_archive.py` packs `data/interim`,
  `data/index` and the demo cache into one tarball with a `.sha256` file.
  It is copied to the VM over SSH; no token goes on the server. The
  container checks the hash and every entry, unpacks it, rebuilds
  `chunks.jsonl` and checks it against the index manifest, and refuses to
  start on any mismatch.
- **Frontend:** the existing Cloudflare build, deployed as the Worker
  `yojanamitra` with `VITE_API_BASE_URL` set to the API's URL at build time.
- **Keys:** the deployment uses its own Gemini project and its own Groq
  account, so the public site can't use up the quota the project is
  developed and evaluated with.

## Limits

A public `/match` can be called by anyone, and every new search spends free
LLM quota (about 2–3 calls, roughly 6–8k tokens: an estimate). The API
therefore has these limits (`backend/app/limits.py`). Each is an
environment variable: in `deploy/backend.env` on the server, in `.env`
locally. A blank value means the default. On the server a change takes
effect when the container is recreated,
`docker compose --profile vm up -d --force-recreate backend` (a plain
`restart` doesn't reread the file).

| Variable | Default | What it does |
|---|---|---|
| `MAX_CONCURRENT_MATCH` | 2 | `/match` requests worked on at once. One more gets **503**, "busy, try again in a minute". A request waiting for an identical one counts too. |
| `RATE_LIMIT_PER_MINUTE` | 5 | Requests per client IP in any 60 seconds. Over it: **429**. |
| `RATE_LIMIT_PER_DAY` | 30 | Requests per client IP per UTC day. Over it: **429**. |
| `GLOBAL_DAILY_CAP` | 40 | New searches per UTC day for the whole server: a request counts at its first LLM call, so an answer that comes entirely from the cache never counts, and a refused one spends nothing. Over it: **429**. `0` serves cached answers only. |
| `TRUSTED_PROXY_IPS` | none | The proxy whose `X-Forwarded-For` is believed (set to Caddy's address by `docker-compose.yml`). From anyone else the header is ignored, so a client can't choose its own address. |
| `HEALTH_TOKEN` | none | `/health` shows the flags and provider state only to a request with this in `X-Health-Token`; otherwise just `{"status": "ok"}`. |
| `SINGLE_FLIGHT_WAIT_S` | 120 | How long a repeated identical request waits for the first. |

- **Refusals** are JSON, `{"detail": <message>, "reason": "busy" | "minute"
  | "day" | "cap"}`, with a `Retry-After` header. The message is in the
  request's language (English, Hindi or Telugu; English for Tamil and
  Bengali). The page shows its own message for each reason in the UI
  language.
- **Only requests that were worked on count** toward the per-IP limits: a
  429, a 503 or an invalid request (422) doesn't.
- **The counters are in memory,** so a restart resets them. The daily
  restart is timed just after midnight UTC, when they reset anyway
  ([DEPLOY.md](DEPLOY.md), step 10).
- **`language`** must be one of `en`, `hi`, `te`, `ta`, `bn`. Anything else
  is a 422; it used to run in English.
- **None of this changes a status:** under the limits, `/match` returns
  exactly what it did before (`scripts/check_match_unchanged.py`, with the
  flags off and with all three on).
- **The frontend** waits `VITE_REQUEST_TIMEOUT_MS` (120000 ms by default)
  for an answer. Before its first search it asks `/health`; while the
  server is still starting (loading bge-m3 after a restart takes a minute
  or two), it says so and asks again every 5 seconds, then sends the
  search.

## Privacy

In plain words, for anyone using the deployed site:

- **What the server keeps.** When you search, the server keeps what you
  typed (with your answers to any follow-up questions) and the reasons
  written for your results, in a cache on its disk. That way the same
  search later is answered at once, without asking the language model
  again. Nothing else about you is kept: no name, no account, no log of
  who searched. The web server (Caddy) keeps no access log.
- **For how long.** At most 7 days (`CACHE_MAX_AGE_DAYS`). Older entries
  are deleted every time the server starts, and it restarts once a day.
  On the VM the cache is on the server's disk, so a restart alone doesn't
  delete it; the clean-up does. The only entries kept longer are the demo
  cache: the project's own example descriptions from its test set, written
  for the project, not by visitors.
- **Who else sees it.** To understand your description and write the
  reasons, the server sends your text to Google's Gemini or to Groq. Their
  own terms say what they keep.
- **Nothing is kept in the browser.** The page stores no cookie and nothing
  in local storage. Closing the tab forgets your search.
- **Voice.** If you use the microphone, your browser turns your speech into
  text, not YojanaMitra: Chrome and Edge send the sound to Google's or
  Microsoft's speech service, Safari to Apple's. The text only goes into
  the box for you to check and send yourself.

## Tests

**The tests never call an LLM, never load bge-m3, never touch the network,
and never read `data/`.** They need no API keys and no data folder, so they
run the same on a fresh clone as on this laptop. `tests/conftest.py` enforces
this rather than trusting it: any test that opens a file under `data/` or a
`.env` file, reaches a provider, loads the model or the index, or opens a
socket fails, even if the code under test catches the error.

From the repo root:

```bash
pip install -r backend/requirements.txt -r requirements-dev.txt
python -m pytest                     # backend, about 5 s
cd frontend && npm test              # frontend adapter (vitest)
cd frontend && npm run typecheck     # tsc --noEmit
```

**What they cover:**
- **The matcher:** the core status rules, and one test for each of the seven
  v2 rules, with that rule switched on and off. The clarifying-question choice
  is covered too.
- **Post-processing:**
  - caveats, and the stricter-bound rules (b), (c) and (d);
  - a property test over 3,000 generated inputs: `finalize()` never moves a
    status upward and never produces `not_eligible`.
- **Understanding:** validation of hand-written model answers, including
  evidence spans, number conversions, speaker-only age and gender, and
  translations. `understand()` is also run with a fake provider, through its
  retry, field-drop, invalid-answer and cache paths.
- **Generation:**
  - per-scheme answer validation;
  - the eligibility-claim detector in English, Hindi and Telugu;
  - `explain()` with a fake provider, through its fallback and cache paths.
- **The API:** `split_documents`, the unknown-scheme notice, and the
  `POST /match` handler end to end, with a fake retriever and a fake provider,
  including degraded mode.
- **The frontend:**
  - `toMatchResponse()` in `frontend/src/lib/api.ts`;
  - the request body;
  - the "What we understood about you" panel, in jsdom. Edits collect
    locally, one request carries them all, and the button is disabled while
    a request runs.
- **Corrections:**
  - validation of every field;
  - the overlay never changes its input;
  - a corrected value is never more decisive than the same value typed;
  - "same as extracted" compares normalised values;
  - the retrieval line;
  - a property test over 1,500 generated profiles that a removal only makes
    results less decisive;
  - the frontend's copy of the allowlist matches the backend's;
  - through the API: corrections reach the matcher, a request with no
    corrections is unchanged, and invalid ones get a 422.
- **Follow-ups:**
  - the reply parser, on every supported format and on the replies it must
    refuse (two numbers, none, out of range, a unit that doesn't fit);
  - with understand, match and explain stubbed: the round limit, a fourth
    answer refused with a 422, no field asked twice, the open question only
    first, and parsed replies reaching the matcher as corrections;
  - the next field: an asked field that still blocks makes way for the
    next one, the 0.5 minimum and the three-round limit still hold, and the
    pick runs on a copy of the matches;
  - whose income: the words in the page's own table
    (`frontend/src/lib/income-basis.json`) are read by the real matcher as
    family and as own income, in English, Hindi and Telugu; through the
    real matcher, a family income over a family cap fails and under it
    passes, one's own income behaves as the matcher defines, and a bare
    amount stays unknown;
  - in the frontend: "Question N of 3", Skip, and the income choices
    putting their words into the box. For every page language and every
    search language, the box gets the search language's exact words.
- **"How we checked this":**
  - through the API, with understand, retrieval and explain stubbed and
    the real matcher on a fixture scheme: one check per typed condition,
    fails first, then passes, then unknowns, with the person's value and
    the scheme's own words;
  - a check with no rule text, and one that can't decide the status alone;
  - every other field identical with and without checks;
  - a rule the matcher joined from several spans, checked part by part;
  - the row that says why a scheme needs checking, through the API on
    fixture schemes for each path: no constraint record and a failed
    extraction, only the state passing, board registration only, a fact
    close to an unchecked condition (and the closest of two), an
    `explain()` pair, and a stricter limit on age and on disability. Also:
    no row where a condition already says why or the scheme is eligible,
    and the row comes last and changes nothing else;
  - the invariant, on every `/match` response any test builds: each
    `needs_checking` result has a decisive check that didn't pass, and each
    `not_eligible` result a fail. `tests/conftest.py` checks it. A stubbed
    matcher returns results shaped like the real one's (the follow-up tests'
    stub gives each result its conditions, or the no-record shape). Only a
    test that switches the checks off on purpose opts out, with
    `@pytest.mark.synthetic_matches`;
  - in the frontend: the adapter (order, older servers, unknown outcomes
    dropped), and each row's icon and word, label, "You said", quote and
    flags. Also the why-row's labels, a row about the scheme having no
    "You said" line, and the offline mock keeping the invariant.
- **Languages:**
  - every key in all three languages, with the same placeholders; Hindi in
    Devanagari, Telugu in Telugu script, and no native digits;
  - a missing key, a missing placeholder or an incomplete language is a
    type error (`@ts-expect-error` lines that tsc checks);
  - every screen in Hindi and in Telugu, rendered in jsdom: input, loading,
    each error kind, results with every section open, the panel while
    editing, and the 404 and error pages. The test fails on any piece of an
    English message, and on any Latin word that isn't in that language's
    messages or the fixture's data, outside elements marked `lang="en"`;
  - `<html lang>` and the title follow the selector; the "Search again"
    line shows only when the page's and the results' languages differ, and
    its button sends the same search in the new language;
  - Indian number and money formatting, and dates, in all three languages;
  - `docs/TRANSLATIONS_REVIEW.md` lists exactly the strings in the code;
  - in the backend: the notice in each language, the English text
    unchanged, Tamil and Bengali falling back to English, and nothing else
    in the response changing with the language.
- **Voice** (vitest and jsdom, with scripted fakes for SpeechRecognition and
  speechSynthesis: no microphone, speaker or network):
  - the recognition language for English, Hindi and Telugu, and the
    follow-up box keeping the original search's language;
  - interim words on their own line and final words in the box; listening
    again after a pause without adding words twice, including a browser
    that resends earlier finals;
  - the stop after 6 s of silence and after 2 minutes;
  - the microphone released on Stop, on submit, on Start over and Search
    again, on a language switch, when the tab is hidden and on unmount,
    even when the browser never says it has ended;
  - nothing is sent by itself;
  - no button where the API is missing;
  - each error's message in all three languages;
  - the button's label, `aria-pressed` and live region;
  - the number hint (said in words: hint; with digits, typed, or for a
    question that isn't a number: none), with nothing converted;
  - Listen: the order of what is read and each part's `lang` and voice;
    hidden until a voice for the results' language loads; one card at a
    time; stopping on a new request, a language switch, Search again, Start
    over and unmount;
  - the microphone and Listen stopping each other;
  - the Hindi and Telugu screens with the voice UI and Listen on, scanned
    for English like every other screen.
- **The unit guard:**
  - each rule, in English, Hindi and Telugu;
  - that it works on a copy;
  - that the flag is off by default and, when off, never runs;
  - a property test over 1,500 generated profiles: the guard only removes
    information, so a status can only become "needs checking".
- **The date of birth** (`tests/backend/test_dob.py`):
  - every format, the month names in Hindi and Telugu, and Devanagari and
    Telugu digits;
  - the leap day (29 February), and the day before, on and after a
    birthday, with an injected clock;
  - ambiguous dates ("low" when the two readings give different ages,
    "high" otherwise), future dates, and ages over 110;
  - a relative in the sentence, no cue in the description, and a bare date
    as an age reply;
  - document names, event words in English, Hindi and Telugu, several dates
    in one sentence, and the added Hindi and Telugu cues;
  - a cue next to its date (at most three linking words, no comma or full
    stop between), a place between them, and the same sentences as replies;
  - through `/match`: a correction overrides the derived age, and with the
    flag off the output is unchanged;
  - a property test: a low-confidence derived age never makes a check fail
    or a scheme "not eligible";
  - a property test over 1,500 generated sentences: a date used only with a
    document or event word never gives an age, even with a birth cue in the
    sentence, while the same sentence without that word does;
  - a property test over 1,500 generated sentences: in a description, a
    date more than three words from every cue, or behind a comma or full
    stop, never gives an age. With up to three linking words instead, it
    does, and as a reply it always does.

- **Fact pairing** (`tests/backend/test_fact_pairing.py`), on schemes
  written into the test corpus with the real condition texts of rythu-bima,
  afag, ysrjk and nfbs, and the real matcher, post-processing and response
  code:
  - the seven cached results it changes (rythu-bima in English and Telugu,
    afag for gold_012, ysrjk four times): eligible with the flag off;
    needs checking with it on, with one row added last, the code-written
    reason, and every other field the same;
  - nfbs's "deceased breadwinner" conditions: no change for any of six
    cached profiles, nor with every field given;
  - rythu-bima in English, Hindi and Telugu, whichever of them the model's
    answer validated for: the same status and the same single row;
  - the words for each field, a field a passed check covers, and a scheme
    the stricter-bound downgrade moves keeping its own row;
  - a property test over generated schemes and profiles: only eligible
    becomes needs checking, never not eligible, the inputs are unchanged,
    and through `/match` the checks invariant holds.
- **Identical requests** (`tests/backend/test_single_flight.py`), with a
  thread-safe fake provider that holds a call until the test lets it go:
  - two identical concurrent requests, and eight, make one understand and
    one explain call, and get the same answer;
  - an exception in the first, or a 422, releases the waiter, which then
    runs normally;
  - different requests (description, language, answer, correction) don't
    wait for each other;
  - a waiter gives up after the bounded wait and runs on its own;
  - nothing is left in the lock map after any of them.
- **Quoted clauses** (`tests/backend/test_clause_cleanup.py`): the
  characters removed and the ones kept (brackets, numbering, a clause that is
  only punctuation); the template's quoted clause in English, Hindi and
  Telugu, and a model's reason left alone; through `/match`, the clause is
  still part of the scheme's text, and every status, check and other field
  is the same as without the cleanup.
- **Feature flags** (`tests/backend/test_flags.py`):
  - every `FLAG` a module defines is listed in `main.FEATURE_FLAGS`, and
    each test starts with all of them off, whatever the shell has set;
  - the start-up line, for each combination: exactly one line, names and
    on/off only, logged before the warm-up, with no other variable's value;
  - `/health`'s `flags`: true or false only, read on every request, and
    shown only with the health token.
- **Limits** (`tests/backend/test_limits.py`): the settings from the
  environment (blank and bad values fall back to the default; the start-up
  line never shows the token); the per-minute window sliding and the
  per-day count resetting at UTC midnight; 503 beyond
  `MAX_CONCURRENT_MATCH`, with the busy request's per-IP count given back;
  `X-Forwarded-For` believed only from the trusted proxy, and only its last
  entry; the global cap counting a request once, at its first LLM call,
  never counting a cached answer, refusing before the call is made, and
  resetting the next UTC day; `0` serving cached answers only; the health
  token; the language 422; every message in en, hi and te and listed for
  review; and, under the limits, a response identical to `match_schemes`'s
  own.
- **Deployment scripts** (`tests/backend/test_deploy_scripts.py`), on
  temporary folders: the archive holds `interim/`, `index/` and the demo
  cache only (no macOS files, no personal text), is byte-identical when
  rebuilt, and is never written inside the repo; unpacking refuses an
  absolute path, `..`, a link, or anything outside `interim/`, `index/`
  and the demo cache, and writes nothing then; a `.sha256` mismatch is
  refused; the demo filter keeps only exact gold texts, follow-up
  questions and gold explanations; `purge_cache.py` removes old entries,
  keeps the demo cache and the questions, rewrites atomically and refuses a
  cache without `demo_keys.json` (the development cache);
  `restore_data_backup.py --archive`; and the container's start: unpacking
  once, a new archive replacing the data but keeping the cache, the
  `chunks.jsonl` rebuild and its manifest check, one clear "refusing to
  start" line on any mismatch, and one uvicorn worker.

**Checks against the real data.** The tests can't read `data/`, so four
read-only scripts check changes against it. None makes an LLM call:
- `scripts/check_unit_guard.py` shows the fields the guard would drop
  across every cached understanding.
- `scripts/check_dob.py` counts the cached understandings with an empty age
  and a date in the text, with a birth cue and without one. It shows what
  `dob.py` would fill in for each, naming them by gold id or cache key, never
  by their text or date.
- `scripts/check_split_documents.py` compares the old and new
  `split_documents` over all 2,066 scheme records. It lists every item-count
  drop.
- `scripts/check_match_unchanged.py` runs the `/match` handler on cached
  queries and diffs the responses against a baseline saved with `--save`.
  - It refuses any query that would need an LLM call, so it spends no quota.
  - It reads copies of the caches, so it never writes to `data/cache`.
  - `--allow` and `--allow-file` name the exact JSON paths a change is
    expected to touch, with no wildcards. It lists every allowed difference
    it sees, and exits 1 on anything else.
  - It checks every answer's checks against its status, with the same
    invariant as the tests. It lists each result that breaks it, by query,
    index, status and scheme, and then exits 1 (`--save` only lists them).
  - The baseline is kept outside the repo, in
    `~/.cache/yojanamitra/match_baseline.json`, because it holds what people
    typed.
  - `--unit-guard`, `--dob-age` and `--fact-pairing` run with
    `UNIT_GUARD=1`, `DOB_AGE=1` and `FACT_PAIRING=1`. Without them, the run
    sets those flags to off.

**The data comes from synthetic fixtures** in `tests/fixtures/`: six scheme
records, their constraint records and chunks, in the same shapes as
`data/interim/` and `data/processed/`. The constraint records pass the
extraction pipeline's own validators, and the chunks are generated by the
real chunker (`python tests/fixtures/make_chunks.py`).

**Known bugs are pinned as strict `xfail` tests,** each with its reason. They
document the current behaviour of the frozen modules without changing them.
If one is fixed, its test starts passing, and pytest fails until the mark is
removed.

**CI** (`.github/workflows/ci.yml`) runs on every push to `main` and every
pull request:
- **Backend job:** pytest on Python 3.13, with the CPU build of torch.
- **Frontend job:** `npm ci`, the typecheck, the tests and a production build.

No secrets are used.

## Tech stack

- **Language models:** Gemini `gemini-3.1-flash-lite` first, Groq
  `openai/gpt-oss-120b` as fallback, at temperature 0, through the
  `google-genai` and `groq` SDKs with key rotation.
- **Retrieval:** BAAI `bge-m3` through sentence-transformers on PyTorch,
  FAISS (`IndexFlatIP`), and `rank_bm25`, fused with reciprocal rank fusion.
- **Matching and post-processing:** plain Python with no LLM calls. bge-m3
  similarity is used only for the fuzzy comparisons.
- **API:** FastAPI on uvicorn, with dependencies pinned in
  `backend/requirements.txt`.
- **Frontend:** React, TypeScript, TanStack Start, Tailwind CSS and Vite,
  scaffolded with Lovable.
- **Classifier:** scikit-learn (TF-IDF, LogisticRegression, LinearSVC,
  RandomForest), SciPy and matplotlib.
- **Data:** myScheme scheme pages from the public Hugging Face dataset
  `shrijayan/gov_myscheme`.

## Project status

**YojanaMitra was built as an NLP course project. It runs end to end on a
laptop, and it is not deployed or production-ready.**

Complete:
- **Corpus and labels:** 2,066 scheme records parsed, with silver category
  labels and typed constraint records.
- **Evaluation:** the frozen gold set and the evaluation scripts.
- **Pipeline:** understanding, hybrid retrieval, matching, generation and
  post-processing, all frozen.
- **App:** the FastAPI service and the React frontend, wired together and
  run locally, with voice input and Listen in the browser
  ([Voice](#voice)).
- **Classifier:** the category classifier and its evaluation.
- **Test-set evaluation:** the single scored run on the 82 test rows, on
  2026-10-29. See [Test-set evaluation](#test-set-evaluation).

In progress:
- **Deployment:** ready, not deployed yet. The API's image, the VM's
  `docker compose` with Caddy, the data archive and the limits are built
  and tested; [DEPLOY.md](DEPLOY.md) has the steps. The live demo link goes
  at the top of this page once it is up.

## Repository layout

```
backend/app/        understand.py, retrieval.py, matcher.py, generate.py,
                    postprocess.py, main.py (the FastAPI app), limits.py
backend/Dockerfile  the API's image (bge-m3 inside, one uvicorn worker)
deploy/             Caddyfile and backend.env.example for the VM; DEPLOY.md
                    at the repo root is the guide
docker-compose.yml  the backend with Caddy (profile vm) or with the
                    frontend's dev server (profile local)
frontend/           React + TypeScript UI
frontend/public/    app icons: edit favicon.svg, then run python frontend/scripts/make_icons.py
scripts/            PDF parsing, category labelling, constraint extraction,
                    chunking and index build, evaluation, data restore, the
                    data archive, the demo cache, the cache purge and the
                    container's entrypoint
scripts/classifier/ the scheme category classifier
tests/              pytest suite (tests/backend/), its guards (conftest.py) and
                    synthetic fixtures (tests/fixtures/)
.github/workflows/  CI: backend tests, frontend typecheck, tests and build
data/gold/          the gold evaluation set and its README
data/eval/          evaluation outputs: dev runs, the test run, classifier results
docs/               CLASSIFIER.md, CHANGES_SINCE_FREEZE.md, HANDOFF.md,
                    TEST_RESULTS.md, TRANSLATIONS_REVIEW.md
```

## Data source

Scheme information comes from the myScheme portal of the Government of India,
via the public Hugging Face dataset `shrijayan/gov_myscheme`. YojanaMitra is
not an official government service. Treat its results as a starting point,
and confirm eligibility on the scheme's official page before applying.
